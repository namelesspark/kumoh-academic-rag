"""질문 주소 두 개. POST /api/v1/chat은 완성된 답 하나를, POST /api/v1/chat/stream은 조각 전송을 돌려준다.

두 주소 모두 검색과 관련성 검사를 먼저 한다. 근거가 있고 AI가 설정돼 있을 때만 AI를 부른다.
AI가 꺼져 있거나 보류인 질문은 기존 주소가 기다림 없이 지금 답을 그대로 돌려준다.
외국어 화면의 질문과 앞 질문이 딸린 질문은 검색 앞에 AI를 먼저 불러 검색할 글을 정한다(`localized_events`).

로그인한 가상 학생이 자기 기록을 물으면(`_record_result`) 이 과정을 모두 건너뛰고 기록에서 센 숫자로 답한다.
학적 정보는 AI에 보내지 않는다. 학교 식당의 식단이나 위치·시간을 물어도(`_menu_result`) 읽어 둔 식단으로 바로 답한다.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable
from contextlib import aclosing
from functools import partial

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from starlette.responses import StreamingResponse

from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.error import ErrorResponse
from app.services.ai_chat import (
    ERROR_EVENT, NOTICE_TEXT, Event, chat_events, format_event, is_foreign_question, static_events,
)
from app.services.campus_menus import MenuFeed, get_menu_feed
from app.services.chat_stub import build_stub_chat_result
from app.services.menu_answer import build_menu_answer
from app.services.menu_questions import read_menu_question
from app.services.record_answer import build_record_answer
from app.services.record_questions import RecordQuestion, read_question
from app.services.record_sorter import Sorting, carry_on, decide, follow_up, is_long, needs_second_look, worth_asking
from app.services.student_record import is_student


router = APIRouter()

# 자동 생성 설명서(OpenAPI 문서)에 400 응답이 있다고 알리는 선언.
# 실제로 400을 만드는 일은 main.py의 예외 처리 함수(핸들러)가 한다.
BAD_REQUEST = {400: {"model": ErrorResponse, "description": "요청 형식 오류. 고정 문구 하나만 반환한다."}}
STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
# 스트림 하나가 열려 있을 수 있는 최대 초. AI 전체 제한(90초)보다 조금 길게 잡는다.
STREAM_TIMEOUT = 95.0


async def _wait_for_disconnect(receive) -> None:
    while (await receive())["type"] != "http.disconnect":
        pass


async def run_until_disconnect(receive, work: Awaitable, *, timeout: float | None = None) -> tuple[bool, object]:
    """일을 돌리다가 브라우저가 연결을 끊거나 `timeout`초가 지나면 그 일을 취소한다.

    두 주소가 함께 쓴다. 일을 취소하면 그 안의 AI 호출 생성기가 위쪽 응답을 닫고 동시 호출
    자리를 돌려준다. 끝까지 돌았으면 (True, 결과)를, 취소했으면 (False, None)을 돌려준다.
    일이 낸 예외는 그대로 올린다.
    """

    job = asyncio.ensure_future(work)
    watcher = asyncio.ensure_future(_wait_for_disconnect(receive))
    try:
        await asyncio.wait((job, watcher), timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
    finally:
        job.cancel()
        watcher.cancel()
        await asyncio.gather(job, watcher, return_exceptions=True)
    if job.cancelled():
        return False, None
    return True, job.result()


class EventStreamResponse(StreamingResponse):
    """조각 전송 응답. 브라우저가 연결을 끊으면 이벤트 생성기를 닫아 위쪽 요청도 취소한다.

    Starlette의 StreamingResponse는 끊김을 알아도 생성기를 닫지 않는다. 생성기가 위쪽
    응답과 동시 호출 자리를 쥐고 있으므로 여기서 직접 닫는다.
    """

    media_type = "text/event-stream"

    def __init__(self, content: AsyncIterator[bytes]) -> None:
        super().__init__(content, media_type=self.media_type, headers=STREAM_HEADERS)

    async def _stream(self, send) -> None:
        try:
            async for chunk in self.body_iterator:
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
            await send({"type": "http.response.body", "body": b"", "more_body": False})
        except OSError:
            return  # 끊긴 연결에 보내려 한 경우

    async def __call__(self, scope, receive, send) -> None:
        await send({"type": "http.response.start", "status": self.status_code, "headers": self.raw_headers})
        try:
            # 천천히 받는 연결이 보내기 대기에서 자리를 오래 붙잡지 않게 전체 시간을 둔다.
            await run_until_disconnect(receive, self._stream(send), timeout=STREAM_TIMEOUT)
        finally:
            await self.body_iterator.aclose()
        if self.background is not None:
            await self.background()


async def encode_events(events: AsyncIterator[Event], *, lang: str = "ko") -> AsyncIterator[bytes]:
    async with aclosing(events):
        try:
            async for name, data in events:
                yield format_event(name, data)
        except Exception:
            error = {"en": "Could not receive the answer.", "zh": "未能收到回答。", "hi": "जवाब नहीं मिल सका।"}.get(lang)
            yield format_event("error", {**ERROR_EVENT, "message": error} if error else ERROR_EVENT)


def _stub(request: ChatRequest) -> dict:
    """검색 없이 만드는 임시 응답."""

    return build_stub_chat_result(message=request.message, session_id=request.session_id, use_academic_data=request.use_academic_data, lang=request.lang)


def _search(request: ChatRequest, state, *, query: str | None = None) -> tuple[dict, bool]:
    """(지금의 응답, 검색을 거쳤는지). 검색이 없으면 임시 응답(스텁)이다."""

    chat_retrieval = state.chat_retrieval
    if chat_retrieval is not None:
        options = {"lang": request.lang} if request.lang != "ko" else {}
        if query is not None and is_foreign_question(request.message):
            options["translated"] = True
        result = chat_retrieval.build_result(
            request.message if query is None else query, request.session_id,
            relaxed=getattr(state, "ai_chat", None) is not None, **options
        )
    else:
        result = _stub(request)
    if request.lang != "ko" and getattr(state, "ai_chat", None) is None and is_foreign_question(request.message):
        result["answer"] += {
            "en": " Asking in Korean helps find regulations more accurately.",
            "zh": " 使用韩语提问能更准确地查找规章。",
            "hi": " कोरियाई में पूछने पर नियम ज़्यादा सटीक मिलते हैं।",
        }[request.lang]
    return result, chat_retrieval is not None


async def _ready_result(request: ChatRequest, state, feed: MenuFeed, receive) -> dict | None:
    """규정을 찾지 않고 바로 만들 수 있는 답. 로그인한 가상 학생이 자기 기록을 물었으면 기록으로, 식단을 물었으면 식단으로 답한다.

    기록을 물었는지는 낱말표가 먼저 본다. 낱말표가 놓쳤거나, 길게 적었거나, 여러 가지를 말한 글만 AI에게 나누게 한다. AI가 없거나 늦으면 낱말표대로 간다.
    기다리는 동안 브라우저가 연결을 끊으면 그 호출을 바로 멈춰 자리를 돌려준다.
    """

    signed_in = request.use_academic_data and is_student(request.student_id)
    if signed_in and (carried := carry_on(request.message, request.previous_questions)) is not None:
        return _record_answer(request, state, carried.asked[0].question, carried)
    question = read_question(request.message, request.previous_questions) if signed_in else None
    if question is None and (menu := await _menu_result(request, feed)) is not None:
        return menu
    ai, sorting = getattr(state, "ai_chat", None), None
    if signed_in and ai is not None and (worth_asking(request.message) if question is None else needs_second_look(request.message)):
        listed = question is not None
        here, said = await run_until_disconnect(receive, ai.sort_record(request.message, request.previous_questions, own=listed and not is_long(request.message)))
        if not here:
            return _stub(request)  # 읽을 사람이 없는 답이다. 규정을 찾거나 AI를 또 부르지 않는다.
        if said is not None:
            sorting = decide(question, said, request.message)
            question = sorting.asked[0].question if sorting is not None else None
        if listed and question is None:
            return await _menu_result(request, feed)  # 「내 성적 망했는데 오늘 학식 뭐야?」: 낱말표가 기록으로 잘못 읽어 식단을 아직 보지 않았다.
    return _record_answer(request, state, question, follow_up(question, sorting, request.message, request.previous_questions)) if question is not None else None


def _record_answer(request: ChatRequest, state, question: RecordQuestion, sorting: Sorting | None = None) -> dict:
    retrieval = state.chat_retrieval
    return build_record_answer(
        question, request.message, request.student_id, request.session_id, lang=request.lang,
        find_article=partial(retrieval.find_article, lang=request.lang) if retrieval is not None else None, sorting=sorting,
        **_format_options(request),
    )


async def _menu_result(request: ChatRequest, feed: MenuFeed) -> dict | None:
    """학교 식당의 식단이나 위치·시간을 물었으면 읽어 둔 식단으로 만든 답을, 아니면 None을 돌려준다."""

    question = read_menu_question(request.message, request.previous_questions)
    if question is None:
        return None
    return build_menu_answer(
        question, await feed.read(), request.session_id, lang=request.lang,
        followed=question != read_menu_question(request.message), **_format_options(request),
    )


def _format_options(request: ChatRequest) -> dict:
    """서식 답을 고른 요청만 `markdown=True`를 넘긴다. 고르지 않은 요청은 예전과 똑같은 인자로 부른다."""

    return {"markdown": True} if request.answer_format == "markdown" else {}


def _asks_before_search(request: ChatRequest, state) -> bool:
    """검색 앞에 AI를 먼저 부를 요청인지. AI나 검색이 없으면 앞 질문을 쓰지 않고 예전 흐름으로 간다."""

    return (
        (request.lang != "ko" or bool(request.previous_questions))
        and getattr(state, "ai_chat", None) is not None and state.chat_retrieval is not None
    )


def _localized_events(request: ChatRequest, state) -> AsyncIterator[Event]:
    previous = {"previous": request.previous_questions} if request.previous_questions else {}
    return state.ai_chat.localized_events(
        request.message, request.mode,
        lambda query: _search(request, state, query=query)[0], lang=request.lang, **_format_options(request), **previous,
    )


async def _localized_complete(request: ChatRequest, state) -> dict:
    body = {"answer": "", "answered": False, "personalized": False}
    async with aclosing(_localized_events(request, state)) as events:
        async for name, data in events:
            if name == "meta":
                body.update(data)
            elif name == "answer":
                body["answer"] = data["text"] if data["replace"] else body["answer"] + data["text"]
            elif name == "notice":
                body["notice"] = data["text"]
            elif name == "done":
                body.update(data)
    if not body["answered"]:
        body["citations"] = []
    return body


def _json_response(body: dict):
    notice = body.pop("notice", None)
    guided = body.pop("guided", None)
    understood = body.pop("understood_question", None)
    record = body.pop("record", None)
    content = ChatResponse.model_validate(body).model_dump(mode="json")
    if notice is not None:
        content["notice"] = notice
    if guided is True:
        content["guided"] = True
    if understood is not None:
        content["understood_question"] = understood
    if record is not None:
        content["record"] = record
    return JSONResponse(content)


@router.post("/chat", response_model=ChatResponse, responses=BAD_REQUEST)
async def post_chat(request: ChatRequest, http_request: Request, feed: MenuFeed = Depends(get_menu_feed)):
    """질문을 받아 완성된 답 하나를 돌려준다.

    요청 본문이 ChatRequest 검증을 통과하지 못하면 여기 들어오지 않고 main.py의 핸들러가
    400을 돌려준다. 응답은 여섯 필드이고, AI 답을 만들지 못해 조문 원문으로 대체했을 때만
    `notice` 필드를 더한다. 이어 묻는 질문을 고쳐 썼을 때만 `understood_question` 필드를 더한다.
    로그인한 학생의 기록으로 답했을 때만 `record` 필드를 더한다.
    """

    state = http_request.app.state
    if (ready := await _ready_result(request, state, feed, http_request.receive)) is not None:
        return _json_response(ready)
    if _asks_before_search(request, state):
        finished, body = await run_until_disconnect(http_request.receive, _localized_complete(request, state))
        if not finished:
            body = _search(request, state)[0]
        return _json_response(body)
    result, searched = _search(request, state)
    ai = getattr(state, "ai_chat", None)
    if ai is None or not searched:
        return result

    # 브라우저가 끊으면 AI 호출을 취소해 자리를 돌려준다. 끊김을 알 수 없는 연결은 AI의
    # 전체 90초 제한이 상한이다. 끊긴 연결에 보낼 응답은 아무도 읽지 않지만, 서버가 응답
    # 하나를 끝내야 하므로 조문 원문과 안내를 담는다.
    finished, body = await run_until_disconnect(
        http_request.receive, ai.complete(result, request.message, request.mode, **_format_options(request))
    )
    if not finished:
        body = dict(result)
        if result["answered"]:
            body["notice"] = NOTICE_TEXT
    notice = body.pop("notice", None)
    guided = body.pop("guided", None)
    if notice is None and guided is not True:
        return body
    content = ChatResponse.model_validate(body).model_dump(mode="json")
    if notice is not None:
        content["notice"] = notice
    if guided is True:
        content["guided"] = True
    return JSONResponse(content)


@router.post(
    "/chat/stream",
    # 응답 클래스는 처리 함수가 직접 만들어 돌려준다. 장식자에 스트림 응답 클래스를 지정하면
    # 일부 FastAPI 버전의 설명서(OpenAPI) 생성이 깨지므로, 미디어 형식은 responses로만 알린다.
    response_model=None,
    responses={
        200: {
            "description": "meta·thinking·answer·notice·done·error 이벤트의 조각 전송",
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        },
        **BAD_REQUEST,
    },
)
async def post_chat_stream(request: ChatRequest, http_request: Request, feed: MenuFeed = Depends(get_menu_feed)):
    """질문을 받아 답을 조각 전송(SSE, Server-Sent Events)으로 흘려보낸다."""

    state = http_request.app.state
    ready = await _ready_result(request, state, feed, http_request.receive)
    if ready is not None:
        return EventStreamResponse(encode_events(static_events(ready, notice=False, lang=request.lang), lang=request.lang))
    if _asks_before_search(request, state):
        return EventStreamResponse(encode_events(_localized_events(request, state), lang=request.lang))
    result, searched = _search(request, state)
    events = chat_events(
        result, request.message, request.mode, getattr(state, "ai_chat", None), searched=searched, lang=request.lang,
        **_format_options(request),
    )
    return EventStreamResponse(encode_events(events, lang=request.lang))

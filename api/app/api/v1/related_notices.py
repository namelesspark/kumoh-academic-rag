"""POST /api/v1/notices/related — 질문과 제목이 맞는 학교 공지를 돌려주는 주소(공지 찾아 주기).

채팅 답과 따로 둔 까닭은 셋이다. 답을 만드는 길에 공지 목록 읽기가 끼어 답이 늦어지면 안 되고,
이 주소를 모르는 화면(앱)의 답이 달라지면 안 되며, 공지는 답의 근거가 아니다. 화면은 답을 받는 동안
이 주소를 따로 부르고, 받은 공지를 답 아래에 제목·날짜·부서·링크로만 보여 준다.

공지 목록에는 본문이 없으므로 여기서도 제목만 본다(`services/notice_search.py`). 질문은 본문(JSON)으로
받는다. 주소에 실으면 접속 기록에 남기 때문이다. 질문은 기록(log)에 적지 않는다.
"""

import asyncio

from fastapi import APIRouter, Depends

from app.schemas.campus_notices import RelatedNotice, RelatedNoticesRequest, RelatedNoticesResponse
from app.schemas.error import ErrorResponse
from app.services.campus_notices import NoticeFeed, NoticeSnapshot, get_notice_feed
from app.services.notice_search import related_notices


router = APIRouter()

BAD_REQUEST = {400: {"model": ErrorResponse, "description": "요청 형식 오류. 고정 문구 하나만 반환한다."}}

# 목록 읽기를 기다리는 최대 초. 목록은 보통 서버가 이미 가지고 있어 바로 나온다. 다시 읽을 때가 됐는데
# 읽기가 늦으면(올려 둔 목록이 오래됐고 학교 사이트에 닿지 않을 때) 기다리지 않고 가진 목록으로 고른다.
READ_BUDGET_SECONDS = 1.5

# 기다리지 않고 두고 온 읽기. 끝날 때까지 붙잡아 둔다(붙잡지 않으면 도중에 치워질 수 있다).
_reading: set[asyncio.Task] = set()


async def read_snapshot(feed: NoticeFeed) -> NoticeSnapshot:
    """공지 목록을 `READ_BUDGET_SECONDS` 안에 받는다. 늦거나 실패하면 지금 가진 목록을 쓴다."""

    task = asyncio.ensure_future(feed.read())
    done, _ = await asyncio.wait({task}, timeout=READ_BUDGET_SECONDS)
    if not done:
        # 읽기는 끝까지 돌게 둔다. 다음 요청이 그 결과를 쓴다.
        _reading.add(task)
        task.add_done_callback(_finished)
        return feed.cached()
    if task.exception() is not None:
        return feed.cached()
    return task.result()


def _finished(task: asyncio.Task) -> None:
    _reading.discard(task)
    if not task.cancelled():
        task.exception()  # 꺼내 두지 않으면 "꺼내지 않은 예외" 경고가 남는다.


@router.post("/notices/related", response_model=RelatedNoticesResponse, responses=BAD_REQUEST)
async def post_related_notices(
    request: RelatedNoticesRequest,
    feed: NoticeFeed = Depends(get_notice_feed),
) -> RelatedNoticesResponse:
    """질문과 제목이 맞는 공지를 `{"status", "fetched_at", "notices"}` 모양으로 돌려준다.

    맞는 공지가 없거나 목록이 없어도 오류가 아니다. `notices`를 비워 200으로 답한다.
    """

    snapshot = await read_snapshot(feed)
    titles = {board.key: board.title for board in feed.boards}
    found = related_notices(request.question, snapshot.notices)
    return RelatedNoticesResponse(
        status=snapshot.status,
        fetched_at=snapshot.fetched_at,
        notices=[
            RelatedNotice(
                id=notice.id, title=notice.title, url=notice.url, board=titles.get(notice.board, notice.board),
                writer=notice.writer, posted_on=notice.posted_on,
            )
            for notice in found
        ],
    )

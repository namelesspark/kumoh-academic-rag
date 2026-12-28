"""POST /chat 주소로 오가는 요청과 응답이 어떤 필드를 갖는지 정한 틀(모델).

명세 문서(API_SPEC.md)에 있는 예시는 중괄호와 따옴표로 값을 적는 텍스트 형식(JSON,
JavaScript Object Notation)이다. 이 파일은 그 예시를 값 검사 라이브러리(pydantic) v2
모델로 옮긴 것이다. 필드 이름과 타입은 명세와 1:1로 맞춘다. 명세에 글로만 적힌 규칙은
값 검사 함수(validator)로 강제한다. 규칙은 두 가지다. 공백만 있는 메시지는 거부한다.
대화 한 묶음을 가리키는 식별값(세션 ID)은 세계 어디서나 겹치지 않게 만든 128비트
식별자 형식(UUID, Universally Unique Identifier)이어야 한다.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


MAX_PREVIOUS_QUESTIONS = 3  # 이어 묻기에 쓰는 앞 질문 수. 가장 가까운 질문부터 센다.
MAX_PREVIOUS_CHARS = 200  # 앞 질문 하나에서 쓰는 글자 수
MAX_STUDENT_ID_CHARS = 20


# ---------------------------------------------------------------------------
# 요청
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    """요청을 보내는 쪽(클라이언트)이 담아 보내는 본문."""

    lang: str = "ko"

    @field_validator("lang", mode="before")
    @classmethod
    def _language(cls, value: object) -> str:
        return value if isinstance(value, str) and value in ("ko", "en", "zh", "hi") else "ko"

    # 답의 서식. "markdown"이면 AI가 목록과 굵은 글씨를 쓴다(Markdown을 그리는 화면용).
    # 생략하거나 다른 값이면 오류 없이 "plain"으로 처리해, 답을 글자 그대로 보이는 화면은 지금처럼 문장만 받는다.
    answer_format: str = "plain"

    @field_validator("answer_format", mode="before")
    @classmethod
    def _answer_format(cls, value: object) -> str:
        return "markdown" if isinstance(value, str) and value == "markdown" else "plain"

    message: str = Field(
        ...,
        description="사용자 질문. 공백만으로는 받지 않는다.",
    )

    # 같은 대화에서 먼저 한 질문들(오래된 것부터). 서버는 대화를 기억하지 않으므로 화면이 질문마다 보낸다.
    # 생략하거나 모양이 다르면 오류 없이 빈 목록으로 처리해, 이 값을 모르는 화면(앱)은 지금처럼 질문 하나로 답한다.
    previous_questions: list[str] = Field(
        default_factory=list,
        description="이어 묻기에 쓰는 앞 질문. 가장 가까운 3개만 쓰고, 하나에 200자까지만 본다.",
    )

    @field_validator("previous_questions", mode="before")
    @classmethod
    def _previous_questions(cls, value: object) -> list[str]:
        if not isinstance(value, list):
            return []
        questions = [item.strip()[:MAX_PREVIOUS_CHARS] for item in value if isinstance(item, str) and item.strip()]
        return questions[-MAX_PREVIOUS_QUESTIONS:]

    session_id: str | None = Field(
        default=None,
        description="대화 세션 ID(UUID 문자열). 없으면 서버가 발급한다.",
    )

    use_academic_data: bool = Field(
        default=False,
        strict=True,
        description="학적 연동 동의 여부. 요청마다 받는다. true이고 student_id가 있을 때만 그 학생의 기록으로 답할 수 있다.",
    )

    # 로그인한 가상 학생의 고정 ID(POST /demo-login이 돌려준 student.id).
    # 생략하거나 모양이 다르면 오류 없이 없는 것으로 보아, 이 값을 모르는 화면(앱)은 지금처럼 규정으로 답한다.
    student_id: str | None = Field(
        default=None,
        description="로그인한 가상 학생의 고정 ID. use_academic_data가 true일 때만 쓴다.",
    )

    @field_validator("student_id", mode="before")
    @classmethod
    def _student_id(cls, value: object) -> str | None:
        return value if isinstance(value, str) and len(value) <= MAX_STUDENT_ID_CHARS else None

    mode: Literal["fast", "deep"] = Field(
        default="fast",
        description=(
            "AI 답변 방식. fast는 생각 과정 없이 바로 답하고, deep은 생각 과정을 거친다. "
            "다른 값은 400이다."
        ),
    )

    @field_validator("message")
    @classmethod
    def _message_not_blank(cls, value: str) -> str:
        """빈 문자열이나 공백·개행만 있는 문자열을 거부한다.

        타입은 str로 이미 맞았으므로 여기서는 내용만 본다. 실패하면 pydantic이
        RequestValidationError를 올리고, main.py의 예외 처리 함수(핸들러)가 그것을
        400 응답으로 바꾼다.
        """

        if not value.strip():
            raise ValueError("message must not be blank")

        return value

    @field_validator("session_id")
    @classmethod
    def _session_id_is_uuid(cls, value: str | None) -> str | None:
        """UUID 형식인지 검사만 하고, 문자열은 받은 그대로 돌려준다.

        타입을 `uuid.UUID`로 두지 않은 이유: 그렇게 두면 pydantic이 값을 소문자·하이픈
        표기로 통일해 버린다(정규화). 그러면 클라이언트가 보낸 표기(예: 대문자)가 응답에서
        바뀐다. 명세의 약속(계약)은 "제공하면 그대로 반환"이므로 str로 받고 검증만 한다.
        """

        if value is None:
            return None

        try:
            uuid.UUID(value)
        except (ValueError, AttributeError, TypeError) as exc:
            raise ValueError("session_id must be a UUID string") from exc

        return value


# ---------------------------------------------------------------------------
# 응답
# ---------------------------------------------------------------------------


class Citation(BaseModel):
    """답변 근거 하나. 명세의 citations 배열 원소."""

    # 조·항·목 경로. 규정 원문을 조문 단위로 쪼개 읽는 코드(core의 파서)가 만드는
    # article_path 형식과 같다. 예: "제30조(전과) ①"
    article_path: str

    # 조가 놓인 장과 절. 예: "제13장 제2절 계절수업". 제목이 같은 조가 어디 이야기인지 알려 준다.
    # 장·절이 없는 문서의 조에는 이 필드가 없다.
    section: str | None = Field(default=None, exclude_if=lambda value: value is None)

    # 규정 문서 이름. 예: "학사운영규정"
    document: str

    # 시행일. JSON에서는 "YYYY-MM-DD" 문자열로 나간다.
    effective_date: date

    # 인용한 원문 일부.
    snippet: str

    # 원문 링크. 아직 공개 웹 주소(URL, Uniform Resource Locator)가 없는 문서도 있어 null을 허용한다.
    source_url: str | None = None

    # 인용한 조문의 기준이 누구부터 적용되는지. 규정 뒤의 부칙을 우리 말로 적은 글이고 요청한 언어로 나간다.
    # 붙일 글이 없는 인용에는 이 필드가 없다(services/applies_to.py).
    applies_to: list[str] = Field(default_factory=list, exclude_if=lambda notes: not notes)


class LatencyMs(BaseModel):
    """단계별로 걸린 시간을 1000분의 1초 단위(ms, 밀리초)로 적는다.

    평가 지표 수집용이다. 지금의 임시 구현(스텁)에서는 전부 0이다.
    """

    retrieval: int = 0
    generation: int = 0
    total: int = 0


class ChatResponse(BaseModel):
    """서버가 돌려주는 본문.

    성공이든 답변 불가든 여섯 필드를 항상 모두 포함한다. 기본값을 두지 않아
    주소와 처리 함수를 이어 주는 코드(라우터)가 하나라도 빼먹으면 서버 쪽에서 바로
    오류가 난다.
    """

    session_id: str
    answer: str
    citations: list[Citation]
    answered: bool
    personalized: bool
    latency_ms: LatencyMs

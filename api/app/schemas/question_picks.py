"""GET /api/v1/question-picks 응답에 어떤 필드가 들어가는지 정한 틀(모델)."""

from typing import Literal

from app.schemas.graduation_demo import ResponseModel


class QuestionPick(ResponseModel):
    """지금 물어볼 만한 질문 하나."""

    id: str              # 언어가 바뀌어도 같은 짧은 이름. 예: "retake"
    question: str        # 질문 칸에 그대로 적을 글. 학생의 숫자는 넣지 않는다.
    # 고른 까닭. 학생의 숫자가 들어 있어, 화면은 이 글을 보내지도 남기지도 않는다. 로그인하지 않았으면 null이다.
    reason: str | None
    source: Literal["record", "rule"]   # 내 기록으로 답하는 질문인지, 규정에서 찾는 질문인지


class QuestionPicksResponse(ResponseModel):
    picks: list[QuestionPick]

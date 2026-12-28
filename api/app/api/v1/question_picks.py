"""GET /api/v1/question-picks. 지금 물어볼 만한 질문을 급한 것부터 돌려준다.

로그인한 가상 학생이면 학적 기록을 보고 고르고, student_id가 없으면(로그인하지 않은 사람) 누구에게나 맞는 규정 질문을 준다.
고르는 일은 서버의 규칙(app/services/question_picks.py)이 한다. AI를 부르지 않는다.
"""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Response

from app.api.v1.demo_login import NO_STORE
from app.schemas.error import ErrorResponse
from app.schemas.question_picks import QuestionPicksResponse
from app.services.biskit_recommendations import KST
from app.services.graduation_rules import UNKNOWN_STUDENT_MESSAGE
from app.services.localize import LangQuery
from app.services.question_picks import recommend
from app.services.student_record import is_student


router = APIRouter()


@router.get(
    "/question-picks",
    response_model=QuestionPicksResponse,
    responses={
        400: {"model": ErrorResponse, "description": "lang이 정한 값 밖일 때. 고정 문구 하나만 반환한다."},
        404: {"model": ErrorResponse, "description": "없는 가상 학생. 고정 문구 하나만 반환한다."},
    },
)
async def read_question_picks(response: Response, student_id: str | None = None, lang: LangQuery = "ko") -> QuestionPicksResponse:
    """질문과 고른 까닭. lang은 글의 언어만 바꾸고, 무엇을 고르는지는 바꾸지 않는다."""

    if student_id is not None and not is_student(student_id):
        raise HTTPException(status_code=404, detail=UNKNOWN_STUDENT_MESSAGE, headers=NO_STORE)
    # 까닭에 학생의 숫자가 있어 보관하지 않게 한다.
    response.headers["Cache-Control"] = NO_STORE["Cache-Control"]
    return QuestionPicksResponse(picks=recommend(student_id, datetime.now(KST).date(), lang))

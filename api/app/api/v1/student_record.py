"""GET /api/v1/student-record. 로그인한 가상 학생의 학적 기록 하나를 돌려준다.

로그인(POST /demo-login)이 돌려준 가상 학생 ID를 그대로 받는다. 졸업 요건 진단(GET /graduation-demo)와 같은 방식이고, 쿠키나 토큰은 없다.
가상 학생의 꾸민 기록만 있다. 실제 학생의 학번이나 성적은 받지도 돌려주지도 않는다.
"""

from fastapi import APIRouter, HTTPException, Response

from app.api.v1.demo_login import NO_STORE
from app.schemas.error import ErrorResponse
from app.schemas.student_record import StudentRecordResponse
from app.services.graduation_rules import UNKNOWN_STUDENT_MESSAGE
from app.services.localize import LangQuery
from app.services.student_record import build_student_record, is_student


router = APIRouter()


@router.get(
    "/student-record",
    response_model=StudentRecordResponse,
    # 400을 실제로 만드는 일은 main.py의 예외 처리 함수(핸들러)가 한다.
    responses={
        400: {"model": ErrorResponse, "description": "학생 ID가 없거나 lang이 정한 값 밖일 때. 고정 문구 하나만 반환한다."},
        404: {"model": ErrorResponse, "description": "없는 가상 학생. 고정 문구 하나만 반환한다."},
    },
)
async def read_student_record(student_id: str, response: Response, lang: LangQuery = "ko") -> StudentRecordResponse:
    """학기별 성적, 평점평균, 학사경고, 졸업 요건 여섯 축, 부족한 것과 채우는 법.

    lang은 글의 언어다(ko·en·zh·hi, 빠지면 ko). 숫자와 판정은 언어와 상관없이 같다.
    """

    if not is_student(student_id):
        # 받은 값을 문구에 넣지 않는다. 다른 학생으로 바꿔 답하지도 않는다.
        raise HTTPException(status_code=404, detail=UNKNOWN_STUDENT_MESSAGE, headers=NO_STORE)
    # 성적이 담긴 응답을 브라우저나 중간 서버가 보관하지 않게 한다.
    response.headers["Cache-Control"] = NO_STORE["Cache-Control"]
    return build_student_record(student_id, lang)

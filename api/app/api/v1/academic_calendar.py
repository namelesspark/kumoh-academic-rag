"""공개 학사일정 조회 주소를 등록한다.

?lang=ko|en|zh|hi로 일정 이름(audience)과 출처 이름의 언어를 고를 수 있다(빠지면 ko, 그 밖의 값은 400). 날짜와 주소는 그대로다.
"""

from typing import Annotated

from fastapi import APIRouter, Path

from app.schemas.academic_calendar import AcademicCalendarResponse
from app.services.academic_calendar import get_academic_calendar_events
from app.services.localize import LangQuery


router = APIRouter()


@router.get("/academic-calendar/{year}/{term}", response_model=AcademicCalendarResponse)
async def get_academic_calendar(
    year: Annotated[str, Path(pattern=r"^[0-9]{4}$")],
    term: Annotated[str, Path(pattern=r"^[12]$")],
    lang: LangQuery = "ko",
) -> AcademicCalendarResponse:
    return AcademicCalendarResponse(events=get_academic_calendar_events(int(year), int(term), lang))

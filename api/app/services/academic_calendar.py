"""학년도와 학기에 해당하는 학부 수강신청 일정을 찾는다."""

from datetime import date
from operator import attrgetter

from app.schemas.academic_calendar import AcademicCalendarEvent
from app.schemas.campus_guide import GuideSource
from app.services.localize import Lang, Phrasebook


_SOURCE = GuideSource(
    title="학사일정",
    url="https://www.kumoh.ac.kr/ko/schedule_reg.do",
    checked_on=date(2026, 11, 13),
)

ACADEMIC_CALENDAR: dict[tuple[int, int], tuple[AcademicCalendarEvent, ...]] = {
    (2027, 1): (
        AcademicCalendarEvent(
            audience="1·4학년",
            starts_on=date(2027, 2, 11),
            ends_on=date(2027, 2, 12),
            sources=[_SOURCE],
        ),
        AcademicCalendarEvent(
            audience="2·3학년",
            starts_on=date(2027, 2, 15),
            ends_on=date(2027, 2, 16),
            sources=[_SOURCE],
        ),
        AcademicCalendarEvent(
            audience="신입생·편입생",
            starts_on=date(2027, 2, 17),
            ends_on=date(2027, 2, 17),
            sources=[_SOURCE],
        ),
        AcademicCalendarEvent(
            audience="전체 학년 (타학부·타학년 수강신청)",
            starts_on=date(2027, 2, 18),
            ends_on=date(2027, 2, 18),
            sources=[_SOURCE],
        ),
    ),
}


# 대상과 출처 이름의 영어·중국어(#116 화면 언어 설정). 팀이 옮긴 글이다. 화면은 대상 글에 「수강신청」에 해당하는 말
# (course registration, 选课)이 있으면 수강신청 색으로 칠하므로, 그 말을 옮긴 글에도 남긴다.
CALENDAR_WORDS = Phrasebook({
    "1·4학년": ("Years 1 and 4", "1·4年级"),
    "2·3학년": ("Years 2 and 3", "2·3年级"),
    "신입생·편입생": ("Freshmen and transfer students", "新生·插班生"),
    "전체 학년 (타학부·타학년 수강신청)": (
        "All years (course registration for other schools and years)", "全体年级（跨学部·跨年级选课）",
    ),
    _SOURCE.title: ("Academic calendar", "学年日程"),
})


def _localize(event: AcademicCalendarEvent, lang: Lang) -> AcademicCalendarEvent:
    return event.model_copy(update={
        "audience": CALENDAR_WORDS(event.audience, lang),
        "sources": [source.model_copy(update={"title": CALENDAR_WORDS(source.title, lang)}) for source in event.sources],
    })


def get_academic_calendar_events(year: int, term: int, lang: Lang = "ko") -> list[AcademicCalendarEvent]:
    events = sorted(ACADEMIC_CALENDAR.get((year, term), ()), key=attrgetter("starts_on"))
    return events if lang == "ko" else [_localize(event, lang) for event in events]

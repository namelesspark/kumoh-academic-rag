"""학년도와 학기에 해당하는 학부 학사일정을 찾는다.

날짜와 이름은 학교 홈페이지 「학사일정」 목록(`_SOURCE`의 주소)에서 옮겨 적었다. 학교가 목록을 고치면 여기도 사람이 고친다.

- 한 학기에 담는 범위: 앞 학기의 방학이 시작한 날부터 이 학기의 방학이 시작하는 날까지 시작하는 일정이다.
  2027학년도 1학기는 2026-12-22(겨울방학 시작)부터 2027-06-21(여름방학 시작)까지다. 그래서 겨울 계절수업, 휴학·복학 신청,
  졸업유예 신청처럼 개강 전에 하는 일도 이 학기에 들어 있다.
- 2027학년도 2학기는 학교가 아직 9월 말까지만 올려 넣지 않았다. 넣을 때는 화면이 여는 학기(`chat.js`의 `calendarScope`)도
  날짜에 따라 바뀌게 해야 한다.
- 이름(`audience`)은 달력에서 읽기 쉽게 팀이 다듬었다. 「1학기 수강신청(1, 4학년)」은 「수강신청 (1·4학년)」으로,
  하루짜리 「동계 방학」은 「겨울방학 시작」으로 적었다. 「2026학년도 전기」는 2027년 2월 졸업, 「후기」는 2027년 8월 졸업이다.
- 학교 목록의 「공휴일 지정 보강 기간」은 시작이 2027-06-08인데 끝이 2026-06-11로 적혀 있다. 해를 잘못 적은 것으로 보고
  2027-06-11로 옮겼다.
- `kind`는 달력 막대의 색을 고르는 갈래다. 수강신청과 관계있는 일은 `enroll`, 시험은 `exam`, 방학과 기념일은 `holiday`,
  등록금은 `register`, 나머지는 `neutral`이다.
"""

from datetime import date
from operator import attrgetter
import re

from app.schemas.academic_calendar import AcademicCalendarEvent, CalendarKind
from app.schemas.campus_guide import GuideSource
from app.services.localize import Lang, Phrasebook


_SOURCE = GuideSource(
    title="학사일정",
    url="https://www.kumoh.ac.kr/ko/schedule_reg.do",
    checked_on=date(2027, 1, 2),
)


def _event(name: str, starts_on: str, ends_on: str | None = None, kind: CalendarKind = "neutral") -> AcademicCalendarEvent:
    return AcademicCalendarEvent(
        audience=name,
        kind=kind,
        starts_on=date.fromisoformat(starts_on),
        ends_on=date.fromisoformat(ends_on or starts_on),
        sources=[_SOURCE],
    )


ACADEMIC_CALENDAR: dict[tuple[int, int], tuple[AcademicCalendarEvent, ...]] = {
    (2027, 1): (
        _event("겨울방학 시작", "2026-12-22", kind="holiday"),
        _event("겨울 계절수업", "2026-12-23", "2027-01-14"),
        _event("성적 열람 및 정정", "2026-12-29", "2026-12-31"),
        _event("성적 확정", "2027-01-05"),
        _event("재입학 신청", "2027-01-05", "2027-01-08"),
        _event("조기졸업 신청", "2027-01-11", "2027-01-15"),
        _event("졸업유예 신청 (학사학위취득유예)", "2027-01-11", "2027-01-15"),
        _event("복학 신청 (1차)", "2027-01-11", "2027-01-19"),
        _event("휴학 신청 (1차)", "2027-01-11", "2027-01-19"),
        _event("복수전공·부전공 이수자 확정", "2027-01-20"),
        _event("전공배정·전과 확정", "2027-01-20"),
        _event("수강꾸러미 수강신청", "2027-01-20", "2027-01-22", "enroll"),
        _event("수강신청 지도", "2027-01-25", "2027-02-03", "enroll"),
        _event("복학 신청 (2차)", "2027-01-25", "2027-02-10"),
        _event("휴학 신청 (2차)", "2027-01-25", "2027-02-10"),
        _event("2026학년도 전기 졸업사정", "2027-02-01"),
        _event("복학 신청 마감", "2027-02-10"),
        _event("수강신청 (1·4학년)", "2027-02-11", "2027-02-12", "enroll"),
        _event("휴학 신청 (3차)", "2027-02-11", "2027-03-25"),
        _event("수강신청 (2·3학년)", "2027-02-15", "2027-02-16", "enroll"),
        _event("수강신청 (신입생·편입생)", "2027-02-17", kind="enroll"),
        _event("수강신청 (전체 학년, 타학부·타학년 과목)", "2027-02-18", kind="enroll"),
        _event("2026학년도 전기 학위수여식", "2027-02-19"),
        _event("등록금 납부", "2027-02-22", "2027-02-25", "register"),
        _event("입학식", "2027-02-26"),
        _event("1학기 개시일", "2027-03-01"),
        _event("개강", "2027-03-02"),
        _event("수강신청 확인·변경", "2027-03-02", "2027-03-08", "enroll"),
        _event("2026학년도 후기 졸업예비사정", "2027-03-04", "2027-03-25"),
        _event("휴학 신청 마감", "2027-03-25"),
        _event("수업일수 1/4선 (수강 확정)", "2027-03-26"),
        _event("외부기관 학점 인정 신청 (군 복무 중 취득 학점 등)", "2027-04-01", "2027-04-05"),
        _event("수업일수 1/3선", "2027-04-05"),
        _event("수업일수 1/2선", "2027-04-22"),
        _event("2학기 전공배정 신청", "2027-05-04", "2027-05-07"),
        _event("졸업 전공시험", "2027-05-07", kind="exam"),
        _event("공학교육인증·복수·부·연계·융합전공 이수포기 신청", "2027-05-10", "2027-05-14"),
        _event("수업일수 2/3선", "2027-05-12"),
        _event("2학기 전과 신청", "2027-05-18", "2027-05-20"),
        _event("대동제", "2027-05-18", "2027-05-20"),
        _event("개교기념일", "2027-05-22", kind="holiday"),
        _event("수업일수 3/4선", "2027-05-24"),
        _event("강의평가", "2027-06-01", "2027-06-21"),
        _event("2학기 복수전공·부전공 이수 신청", "2027-06-07", "2027-06-11"),
        _event("공휴일 지정 보강 기간", "2027-06-08", "2027-06-11"),
        _event("2026학년도 후기 졸업예정자 졸업논문 심사결과 제출", "2027-06-09", "2027-06-11"),
        _event("기말시험", "2027-06-14", "2027-06-18", "exam"),
        _event("성적 입력", "2027-06-14", "2027-06-25"),
        _event("여름방학 시작", "2027-06-21", kind="holiday"),
    ),
}


# 일정 이름과 출처 이름의 영어·중국어(#116 화면 언어 설정). 팀이 옮긴 글이다. 힌디어는 같은 열쇠로 hindi.py에 있다.
# 「2026학년도 전기」「후기」는 다른 나라 학생이 알기 어려워 졸업하는 달(2027년 2월, 8월)로 옮겼다.
CALENDAR_WORDS = Phrasebook({
    "겨울방학 시작": ("Winter break begins", "寒假开始"),
    "겨울 계절수업": ("Winter session classes", "冬季季节学期授课"),
    "성적 열람 및 정정": ("Grade viewing and correction", "成绩查询及更正"),
    "성적 확정": ("Grades finalized", "成绩确定"),
    "재입학 신청": ("Readmission application", "重新入学申请"),
    "조기졸업 신청": ("Early graduation application", "提前毕业申请"),
    "졸업유예 신청 (학사학위취득유예)": (
        "Graduation deferral application (deferring the bachelor's degree)", "延期毕业申请（学士学位取得延期）",
    ),
    "복학 신청 (1차)": ("Application to return from leave (round 1)", "复学申请（第1次）"),
    "휴학 신청 (1차)": ("Leave of absence application (round 1)", "休学申请（第1次）"),
    "복수전공·부전공 이수자 확정": ("Double major and minor students confirmed", "双专业·辅修修读者确定"),
    "전공배정·전과 확정": ("Major assignment and major change confirmed", "专业分配·转专业确定"),
    "수강꾸러미 수강신청": ("Course basket pre-registration", "选课篮预选课"),
    "수강신청 지도": ("Course registration advising", "选课指导"),
    "복학 신청 (2차)": ("Application to return from leave (round 2)", "复学申请（第2次）"),
    "휴학 신청 (2차)": ("Leave of absence application (round 2)", "休学申请（第2次）"),
    "2026학년도 전기 졸업사정": ("Graduation review for February 2027 graduates", "2027年2月毕业生毕业审定"),
    "복학 신청 마감": ("Deadline to apply to return from leave", "复学申请截止"),
    "수강신청 (1·4학년)": ("Course registration (years 1 and 4)", "选课（1·4年级）"),
    "휴학 신청 (3차)": ("Leave of absence application (round 3)", "休学申请（第3次）"),
    "수강신청 (2·3학년)": ("Course registration (years 2 and 3)", "选课（2·3年级）"),
    "수강신청 (신입생·편입생)": ("Course registration (freshmen and transfer students)", "选课（新生·插班生）"),
    "수강신청 (전체 학년, 타학부·타학년 과목)": (
        "Course registration (all years, courses of other schools and years)", "选课（全体年级，跨学部·跨年级课程）",
    ),
    "2026학년도 전기 학위수여식": ("Degree conferral ceremony (February 2027)", "学位授予仪式（2027年2月）"),
    "등록금 납부": ("Tuition payment", "缴纳学费"),
    "입학식": ("Entrance ceremony", "入学典礼"),
    "1학기 개시일": ("Semester 1 officially begins", "第1学期开始日"),
    "개강": ("Classes begin", "开课"),
    "수강신청 확인·변경": ("Course registration check and change", "选课确认·变更"),
    "2026학년도 후기 졸업예비사정": (
        "Preliminary graduation review for August 2027 graduates", "2027年8月毕业生毕业预审",
    ),
    "휴학 신청 마감": ("Deadline to apply for a leave of absence", "休学申请截止"),
    "수업일수 1/4선 (수강 확정)": ("One quarter of class days (course enrollment fixed)", "上课天数1/4线（选课确定）"),
    "외부기관 학점 인정 신청 (군 복무 중 취득 학점 등)": (
        "Application to recognize credits from outside institutions (such as credits earned during military service)",
        "校外机构学分认定申请（服兵役期间取得的学分等）",
    ),
    "수업일수 1/3선": ("One third of class days", "上课天数1/3线"),
    "수업일수 1/2선": ("Half of class days", "上课天数1/2线"),
    "2학기 전공배정 신청": ("Major assignment application for semester 2", "第2学期专业分配申请"),
    "졸업 전공시험": ("Graduation major exam", "毕业专业考试"),
    "공학교육인증·복수·부·연계·융합전공 이수포기 신청": (
        "Application to drop engineering accreditation, a double major, a minor, or a linked or convergence major",
        "放弃修读工程教育认证·双专业·辅修·联合·融合专业申请",
    ),
    "수업일수 2/3선": ("Two thirds of class days", "上课天数2/3线"),
    "2학기 전과 신청": ("Major change application for semester 2", "第2学期转专业申请"),
    "대동제": ("Daedongje (campus festival)", "大同祭（校园庆典）"),
    "개교기념일": ("University foundation day", "建校纪念日"),
    "수업일수 3/4선": ("Three quarters of class days", "上课天数3/4线"),
    "강의평가": ("Course evaluation", "课程评价"),
    "2학기 복수전공·부전공 이수 신청": ("Double major and minor application for semester 2", "第2学期双专业·辅修申请"),
    "공휴일 지정 보강 기간": ("Make-up classes for public holidays", "公休日补课期间"),
    "2026학년도 후기 졸업예정자 졸업논문 심사결과 제출": (
        "Thesis review results due for August 2027 graduates", "2027年8月毕业预定者毕业论文审查结果提交",
    ),
    "기말시험": ("Final exams", "期末考试"),
    "성적 입력": ("Grade entry", "成绩录入"),
    "여름방학 시작": ("Summer break begins", "暑假开始"),
    _SOURCE.title: ("Academic calendar", "学年日程"),
})

_REGISTRATION_GRADES = re.compile(r"수강신청 \(([1-9](?:·[1-9])*)학년\)")


def registration_grades(event: AcademicCalendarEvent) -> tuple[str, ...]:
    """「수강신청 (1·4학년)」처럼 학년을 정해 둔 수강신청 일정이면 그 학년들, 아니면 빈 튜플."""

    found = _REGISTRATION_GRADES.fullmatch(event.audience)
    return tuple(found[1].split("·")) if found else ()


def _localize(event: AcademicCalendarEvent, lang: Lang) -> AcademicCalendarEvent:
    return event.model_copy(update={
        "audience": CALENDAR_WORDS(event.audience, lang),
        "sources": [source.model_copy(update={"title": CALENDAR_WORDS(source.title, lang)}) for source in event.sources],
    })


def get_academic_calendar_events(year: int, term: int, lang: Lang = "ko") -> list[AcademicCalendarEvent]:
    events = sorted(ACADEMIC_CALENDAR.get((year, term), ()), key=attrgetter("starts_on"))
    return events if lang == "ko" else [_localize(event, lang) for event in events]

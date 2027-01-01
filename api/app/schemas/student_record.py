"""로그인한 가상 학생의 학적 기록(GET /api/v1/student-record)과, 그 기록으로 만든 채팅 답에 딸려 가는 값의 형식.

글은 모두 요청한 화면 언어로 적혀 있다. 숫자를 그리는 화면은 earned·required·ratio를, 글로 보이는 화면은 `_text`가 붙은 값을 쓴다.
progress_text는 「38/70학점」처럼 얻은 값과 필요한 값을 한 번에 적은 글이고, missing_text는 「32학점」처럼 모자란 양만 적은 글이다.
"""

from typing import Literal

from app.schemas.graduation_demo import GraduationBasis, ResponseModel


CourseKind = Literal[
    "major_required", "major_elective", "general_required", "general_basic", "general_foundation",
    "msc", "general_elective", "free_elective",
]
ActionKey = Literal["biskit", "department_notices", "counseling_center"]
RecordTopic = Literal["graduation", "credits", "required_courses", "extracurricular", "grades", "warning"]


class RecordProfile(ResponseModel):
    id: str
    label: str
    scenario: str
    department: str
    admission_year: int
    admission_type: str
    track: str
    standing: str    # 마친 자리. 예: 2학년 2학기까지 이수
    next_term: str   # 예: 2027학년도 1학기
    is_fictional: Literal[True]


class RecordSummary(ResponseModel):
    earned_credits: int
    required_credits: int
    gpa: str
    required_gpa: str
    gpa_scale: str   # 만점. 4.50


class RecordCourse(ResponseModel):
    # 골라 들은 과목(교양선택·일반선택)은 code가 null이고 name이 구분 이름이다. 과목 이름을 지어내지 않는다.
    code: str | None
    name: str
    kind: CourseKind
    kind_label: str
    credits: int
    grade: str
    retake: bool     # 앞에 들은 같은 과목을 다시 들은 기록
    replaced: bool   # 뒤에 재수강해서 취소된 성적


class RecordTerm(ResponseModel):
    id: str          # 2026-2
    label: str
    credits_taken: int
    credits_earned: int   # F와 재수강으로 취소된 과목을 뺀 학점. 모두 더하면 총 취득 학점이다.
    gpa: str         # 그 학기에 신청한 과목 전부의 평점평균. 나중에 재수강으로 취소된 성적도 넣는다.
    warned: bool     # 이 학기 성적으로 학사경고를 받았는지
    courses: list[RecordCourse]


class WarnedTerm(ResponseModel):
    id: str
    label: str
    gpa: str


class RecordWarning(ResponseModel):
    """학사경고. current는 마지막 학기 성적으로 받은 상태, past는 앞서 받았지만 마지막 학기는 아닌 상태다."""

    status: Literal["current", "past", "none"]
    headline: str
    total: int           # 통산 횟수
    consecutive: int     # 마지막 학기까지 이어서 받은 횟수
    terms: list[WarnedTerm]
    threshold: str       # 이 값 미만이면 학사경고. 1.75
    dismissal_total: int  # 통산 이 횟수가 되면 제적
    credit_cap: int | None    # 연속 2회면 다음 학기에 제한될 수 있는 최대 학점
    steps: list[str]     # 규정에 따라 생기는 일과 해야 할 일
    basis: list[GraduationBasis]


class RecordAxis(ResponseModel):
    """방사형 그래프의 축 하나. ratio는 0~1이고, 모자란 요건은 절대로 1이 되지 않는다(셋째 자리에서 내림)."""

    key: str
    label: str
    earned: int | float
    required: int | float
    unit: str            # 학점·과목·회·점. 평점평균은 빈 글이다.
    required_text: str
    progress_text: str
    ratio: float
    short: bool


class RecordPart(ResponseModel):
    """요건을 이루는 세부 항목. missing_text가 null이면 채운 항목이다. ratio는 축과 같은 뜻이라 화면이 같은 막대를 그린다."""

    key: str
    label: str
    progress_text: str
    ratio: float
    missing_text: str | None = None


class RecordCourseToTake(ResponseModel):
    """들어야 할 과목. status는 졸업 요건 진단의 과목 상태와 같은 말이다."""

    code: str
    name: str
    credits: int
    planned: str         # 편성표의 학년·학기
    status: Literal["retake", "behind", "upcoming", "open"]
    next_term: bool      # 다음 학기에 열리는 과목이고 선수과목도 마쳐서 바로 신청할 수 있는지


class RecordShortage(ResponseModel):
    """부족한 요건 하나: 얼마나 모자라고(missing_text) 무엇으로 채우는지(how)."""

    key: str             # 축의 key. 축이 없는 졸업논문은 thesis다.
    label: str
    progress_text: str | None = None  # 양이 없는 요건(졸업논문)은 null이다. missing_text도 같다.
    missing_text: str | None = None
    how: str
    parts: list[RecordPart] = []
    courses: list[RecordCourseToTake] = []
    action: ActionKey | None = None   # 바로 갈 곳. actions에서 같은 key를 찾는다.


class RecordUnchecked(ResponseModel):
    """이 기록으로 판정하지 않은 요건. 채웠다고도 모자라다고도 말하지 않는다."""

    key: str
    label: str
    reason: str


class RecordAction(ResponseModel):
    """바로 갈 수 있는 공식 페이지. 주소는 공식 출처 목록(api/docs/OFFICIAL_SOURCES.md)에 적은 것만 쓴다."""

    key: ActionKey
    label: str
    url: str


class StudentRecordResponse(ResponseModel):
    profile: RecordProfile
    headline: str
    summary: RecordSummary
    axes: list[RecordAxis]
    shortages: list[RecordShortage]
    met: list[str]       # 이미 채운 요건의 이름
    unchecked: list[RecordUnchecked]
    warning: RecordWarning
    terms: list[RecordTerm]
    actions: list[RecordAction]
    basis: list[GraduationBasis]


class ChatRecord(ResponseModel):
    """기록으로 만든 채팅 답의 `record` 값. 답 글에 이미 적힌 내용을 카드와 버튼으로 그릴 때 쓴다."""

    student_id: str
    topic: RecordTopic
    headline: str
    shortages: list[RecordShortage]
    unchecked: list[RecordUnchecked]
    actions: list[RecordAction]
    basis: list[GraduationBasis]

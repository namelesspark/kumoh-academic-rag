"""졸업 요건 진단 화면에 건네는 응답 형식."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, PositiveInt


class ResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DemoStudent(ResponseModel):
    id: str
    label: str
    scenario: str
    is_fictional: Literal[True]


class DemoStudentsResponse(ResponseModel):
    students: list[DemoStudent]


class GraduationProfile(ResponseModel):
    # 목록에 올린 가상 학생의 고정 ID. 목록에 없는 기록을 판정하면 null이다.
    id: str | None = None
    label: str
    department: str
    admission_year: int
    admission_type: str
    track: str
    is_fictional: Literal[True]


class GraduationBasis(ResponseModel):
    applied_rule: str
    source_title: str | None = None
    source_url: str | None = None
    checked_on: date | None = None


class GraduationDetail(ResponseModel):
    id: str
    label: str
    status: Literal["met", "short", "needs_check"]
    current: str | None = None
    required: str | None = None
    shortfall: str | None = None
    reason: str | None = None
    basis: GraduationBasis


class GraduationItem(GraduationDetail):
    details: list[GraduationDetail]


class BiskitProgram(ResponseModel):
    title: str
    audience: str
    eligibility: Literal["eligible", "needs_check"]
    apply_until: date
    deadline_status: Literal["open", "needs_check"]
    event_on: date | None
    mileage_status: Literal["published", "announced", "undisclosed"]
    mileage_points: int | None
    notice_url: str | None
    application_url: str | None
    login_required: bool


class BiskitRecommendations(ResponseModel):
    shortfall_points: PositiveInt
    listed_on: date
    evaluated_at: datetime
    portal_url: str
    programs: list[BiskitProgram]


class CourseRow(ResponseModel):
    """교육과정표의 한 과목과 그 학생의 이수 상태.

    done은 이수, retake는 마지막 성적이 F라 다시 들어야 하는 과목, behind는 편성 학기가 지났는데 듣지 않은 과목,
    upcoming은 편성 학기가 아직 오지 않은 과목, open은 골라 듣는 과목 가운데 아직 이수하지 않은 과목이다(들었지만 F인 과목도 여기에 든다).
    """

    code: str
    name: str
    credits: int
    planned: str
    status: Literal["done", "retake", "behind", "upcoming", "open"]
    taken: str | None = None
    grade: str | None = None
    prerequisite: str | None = None
    prerequisite_met: bool | None = None


class CourseSection(ResponseModel):
    id: str
    label: str
    done: int
    total: int
    courses: list[CourseRow]
    basis: GraduationBasis


class MajorPath(ResponseModel):
    """전공 이수요건을 채우는 길 하나. 선택필수가 없는 길은 choice 값이 null이고 courses가 비어 있다."""

    id: str
    label: str
    status: Literal["met", "short"]
    credits_earned: int
    credits_required: int
    choice_done: int | None = None
    choice_required: int | None = None
    courses: list[CourseRow]
    basis: GraduationBasis


class TermCourse(ResponseModel):
    # 교육과정표에 없는 과목(교양선택)은 code가 null이다. replaced는 재수강으로 취소된 성적이다.
    code: str | None
    name: str
    credits: int
    grade: str
    replaced: bool


class TermRecord(ResponseModel):
    label: str
    credits_earned: int
    courses: list[TermCourse]


class CourseSummary(ResponseModel):
    standing: str
    next_term: str
    earned_credits: int
    required_credits: int
    gpa: str | None
    behind: int
    retake: int


class CourseDiagnosis(ResponseModel):
    summary: CourseSummary
    sections: list[CourseSection]
    paths: list[MajorPath]
    terms: list[TermRecord]


class GraduationDemoResponse(ResponseModel):
    profile: GraduationProfile
    items: list[GraduationItem]
    biskit_recommendations: BiskitRecommendations | None = None
    # 과목별 이수 내역이 있는 가상 학생만 가진다. 학점 합계만 있는 학생은 null이다.
    courses: CourseDiagnosis | None = None

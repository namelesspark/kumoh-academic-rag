"""가상 이수 기록을 졸업 기준과 비교한다."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Literal, Mapping, TypeVar

from fastapi import HTTPException

from app.schemas.graduation_demo import (
    DemoStudent,
    DemoStudentsResponse,
    GraduationBasis,
    GraduationDemoResponse,
    GraduationDetail,
    GraduationItem,
    GraduationProfile,
)
from app.services import curriculum_ce
from app.services.biskit_recommendations import KST, recommend_biskit
from app.services.course_diagnosis import COURSE_HISTORIES, COURSE_SCENARIOS, WORDS as COURSE_WORDS, details_short, diagnose, student_label
from app.services.localize import Lang, LangQuery, Phrasebook, amount, course_ref, pick, shortfall as short_text, with_list


GROUPS = (
    ("total_credits", "학점", (
        ("credits_total", "총학점"),
        ("general_required", "교양필수"),
        ("general_elective", "교양선택"),
        ("msc", "수학·기초과학 영역(MSC)"),
        ("major", "전공"),
    )),
    ("major_required", "전공필수", (
        ("required_courses", "전공필수 과목"),
        ("thesis", "졸업논문·과제"),
    )),
    ("extracurricular", "비교과", (
        ("career_education", "취업진로교육"),
        ("counseling", "진로상담"),
        ("mileage", "마일리지"),
    )),
)
Period = TypeVar("Period", str, int)

# 화면 언어가 영어·중국어일 때 쓰는 이름과 문장(#116). 한국어 원문이 열쇠이고, 모두 팀이 옮긴 글이다.
# 학과·입학 유형·트랙 이름과 가상 학생 설명은 과목별 진단(course_diagnosis.py)의 표와 같은 말을 쓴다.
WORDS = Phrasebook({
    **COURSE_WORDS.entries(),
    "교양필수": ("Required general education", "通识必修"),
    "수학·기초과학 영역(MSC)": ("Math and basic science (MSC)", "数学与基础科学 (MSC)"),
    "전공": ("Major", "专业"),
    "전공필수 과목": ("Required major courses", "专业必修课程"),
    "졸업논문·과제": ("Graduation thesis or project", "毕业论文或毕业设计"),
    "비교과": ("Extracurricular", "非学科活动"),
    "취업진로교육": ("Career education", "就业与职业教育"),
    "진로상담": ("Career counseling", "职业咨询"),
    "마일리지": ("Mileage", "里程"),
    "적용 기준 확인이 필요합니다.": ("The applicable rule needs to be checked.", "需要确认适用标准。"),
    "이수 기록 확인이 필요합니다.": ("The course record needs to be checked.", "需要确认修读记录。"),
    "2025-03-01 기준 잔여 학기 기록 확인이 필요합니다.": (
        "The number of semesters left as of 2025-03-01 needs to be checked.", "需要确认截至2025-03-01的剩余学期记录。",
    ),
    "잔여 8학기 이상에 적용할 기준 확인이 필요합니다.": (
        "The rule for 8 or more semesters left needs to be checked.", "需要确认剩余8个及以上学期适用的标准。",
    ),
    "적용 대상 전공·입학연도·입학 유형·트랙을 확인해 주세요.": (
        "Please check the major, admission year, admission type and track this rule applies to.",
        "请确认适用的专业、入学年份、入学类型和方向。",
    ),
    "합격": ("Pass", "通过"),
    "미충족": ("Not met", "未满足"),
    "요건 없음": ("Not required", "无要求"),
    "졸업논문 또는 졸업과제 합격 필요": ("Pass a graduation thesis or project", "需通过毕业论文或毕业设计"),
    # 가상 학생의 이수 상황(로그인 화면의 시연 계정 설명과 같은 말이다).
    "졸업 요건에 가까움": ("Nearly done", "接近毕业要求"),
    "학점이 많이 남음": ("Many credits left", "剩余学分较多"),
    "비교과 점수 부족": ("Few activities", "非学科积分不足"),
})


@dataclass(frozen=True)
class Cohort:
    department: str = "컴퓨터공학전공"
    admission_year: int = 2023
    admission_type: str = "일반 신입학"
    track: str = "주전공 단일"

    @property
    def label(self) -> str:
        return f"{self.department} {self.admission_year}학년도 {self.admission_type}·{self.track} 기준"

    def label_in(self, lang: Lang) -> str:
        """화면 언어로 쓴 적용 기준 이름. 한국어는 label과 같다."""
        department, admission_type, track = (WORDS(value, lang) for value in (self.department, self.admission_type, self.track))
        return pick(
            lang, self.label,
            f"Rules for {department} ({self.admission_year} entrants · {admission_type} · {track})",
            f"{department} {self.admission_year}学年 {admission_type}·{track} 标准",
            f"{department} के नियम ({self.admission_year} में प्रवेश · {admission_type} · {track})",
        )


@dataclass(frozen=True)
class GraduationRules:
    cohort: Cohort
    credit_minima: Mapping[str, int | None]
    required_courses: Mapping[str, str] | None
    course_aliases: Mapping[str, str]
    thesis_required: bool | None
    education_semesters: frozenset[str] | None
    counseling_years: frozenset[int] | None
    mileage_per_semester: int | None
    basis: Mapping[str, GraduationBasis] = field(default_factory=dict)


@dataclass(frozen=True)
class CourseAttempt:
    code: str
    # 가상 기록은 인정된 성적을 pass로, 낙제를 F로 표시한다.
    grade: Literal["pass", "F"]
    credits: int
    semester: tuple[int, int]  # (연도, 학기)


@dataclass(frozen=True)
class CompletionRecord:
    label: str
    cohort: Cohort
    # 총학점과 전공학점은 major_attempts에 넣은 과목의 학점을 빼고 입력한다.
    credits: Mapping[str, int | None] = field(default_factory=dict)
    major_attempts: tuple[CourseAttempt, ...] | None = None
    thesis_passed: bool | None = None
    education_semesters: tuple[str, ...] | None = None
    counseling_years: tuple[int, ...] | None = None
    mileage: int | None = None  # 이미 승인된 점수
    remaining_semesters_2025_03_01: int | None = None
    enrollment_status: str | None = None
    student_id: str | None = None  # 목록에 올린 가상 학생만 가진다.


def _passing_courses(
    attempts: tuple[CourseAttempt, ...] | None, aliases: Mapping[str, str],
) -> dict[str, int] | None:
    if attempts is None:
        return None

    latest: dict[str, CourseAttempt] = {}
    for attempt in attempts:
        code = aliases.get(attempt.code, attempt.code)
        previous = latest.get(code)
        # 같은 학기에 기록이 여러 개면 뒤에 적힌 기록을 사용한다.
        if previous is None or attempt.semester >= previous.semester:
            latest[code] = attempt
    return {code: attempt.credits for code, attempt in latest.items() if attempt.grade == "pass"}


def _count(current: int | None, required: int | None, unit: str, lang: Lang = "ko") -> dict:
    return _count_with_shortfall(current, required, unit, lang)[0]


def _count_with_shortfall(
    current: int | None, required: int | None, unit: str, lang: Lang = "ko",
) -> tuple[dict, int | None]:
    display = {
        "current": None if current is None else amount(current, unit, lang),
        "required": None if required is None else amount(required, unit, lang),
    }
    if required is None:
        return dict(display, status="needs_check", reason=WORDS("적용 기준 확인이 필요합니다.", lang)), None
    if current is None:
        return dict(display, status="needs_check", reason=WORDS("이수 기록 확인이 필요합니다.", lang)), None
    if current < required:
        shortfall = required - current
        return dict(display, status="short", shortfall=short_text(amount(shortfall, unit, lang), lang)), shortfall
    return dict(display, status="met"), 0


def _course_name(code: str, name: str, lang: Lang) -> str:
    # 교육과정표에 있는 과목이면 그 표의 영어·중국어 이름을, 없으면 받은 이름을 그대로 쓴다.
    return curriculum_ce.course_name(code, lang) if lang != "ko" and code in curriculum_ce.COURSE_NAMES else name


def _course_result(passing: dict[str, int] | None, required: Mapping[str, str] | None, lang: Lang = "ko") -> dict:
    if passing is None or required is None:
        return _count(None, None if required is None else len(required), "과목", lang)

    missing = [course_ref(_course_name(code, name, lang), code, lang) for code, name in required.items() if code not in passing]
    result = _count(len(required) - len(missing), len(required), "과목", lang)
    if missing:
        result["shortfall"] = with_list(result["shortfall"], missing, lang)
    return result


def _thesis_result(passed: bool | None, required: bool | None, lang: Lang = "ko") -> dict:
    result = _count(
        None if passed is None else int(passed),
        None if required is None else int(required),
        "",
        lang,
    )
    result["current"] = WORDS({True: "합격", False: "미충족", None: None}[passed], lang)
    result["required"] = WORDS({True: "합격", False: "요건 없음", None: None}[required], lang)
    if result["status"] == "short":
        result["shortfall"] = WORDS("졸업논문 또는 졸업과제 합격 필요", lang)
    return result


def _periods(completed: tuple[Period, ...] | None, required: frozenset[Period] | None, lang: Lang = "ko") -> dict:
    if completed is None or required is None:
        return _count(None, None if required is None else len(required), "회", lang)
    return _count(len(required.intersection(completed)), len(required), "회", lang)


def _mileage(rules: GraduationRules, record: CompletionRecord, lang: Lang = "ko") -> tuple[dict, int | None]:
    semesters = record.remaining_semesters_2025_03_01
    rate = rules.mileage_per_semester
    if semesters is None:
        reason = WORDS("2025-03-01 기준 잔여 학기 기록 확인이 필요합니다.", lang)
        return dict(_count(record.mileage, None, "점", lang), reason=reason), None
    if semesters >= 8:
        reason = WORDS("잔여 8학기 이상에 적용할 기준 확인이 필요합니다.", lang)
        return dict(_count(record.mileage, None, "점", lang), reason=reason), None
    required = rate * semesters if rate is not None and semesters >= 0 else None
    return _count_with_shortfall(record.mileage, required, "점", lang)


def _evaluate_details(rules: GraduationRules, record: CompletionRecord, lang: Lang = "ko") -> dict[str, dict]:
    passing = _passing_courses(record.major_attempts, rules.course_aliases)
    course_credits = None if passing is None else sum(passing.values())
    credits = dict(record.credits)
    for key in ("credits_total", "major"):
        baseline = credits.get(key)
        credits[key] = baseline + course_credits if baseline is not None and course_credits is not None else None

    results = {
        key: _count(credits.get(key), rules.credit_minima.get(key), "학점", lang)
        for key, _ in GROUPS[0][2]
    }
    results.update(
        required_courses=_course_result(passing, rules.required_courses, lang),
        thesis=_thesis_result(record.thesis_passed, rules.thesis_required, lang),
        career_education=_periods(record.education_semesters, rules.education_semesters, lang),
        counseling=_periods(record.counseling_years, rules.counseling_years, lang),
    )
    return results


def _summarize(details: list[GraduationDetail], lang: Lang = "ko") -> dict:
    short_count = sum(detail.status == "short" for detail in details)
    if short_count:
        return dict(status="short", shortfall=details_short(short_count, lang))
    reason = next((detail.reason for detail in details if detail.status == "needs_check"), None)
    if reason is not None:
        return dict(status="needs_check", reason=reason)
    return dict(status="met")


def basis_in(basis: GraduationBasis, lang: Lang) -> GraduationBasis:
    """근거 한 줄의 적용 기준과 출처 이름을 화면 언어로 옮긴다. 주소와 확인일은 그대로다."""
    if lang == "ko":
        return basis
    return basis.model_copy(update={
        "applied_rule": BASIS_WORDS(basis.applied_rule, lang), "source_title": BASIS_WORDS(basis.source_title, lang),
    })


def evaluate_graduation(
    rules: GraduationRules, record: CompletionRecord, *, evaluated_at: datetime | None = None, lang: Lang = "ko",
) -> GraduationDemoResponse:
    """같은 기준과 기록, 판정 시각에 같은 결과를 돌려준다. lang은 글의 언어만 바꾸고 판정은 바꾸지 않는다."""
    basis = GraduationBasis(applied_rule=rules.cohort.label_in(lang))
    out_of_scope = dict(status="needs_check", reason=WORDS("적용 대상 전공·입학연도·입학 유형·트랙을 확인해 주세요.", lang))
    results = {}
    recommendations = None
    if record.cohort == rules.cohort:
        results = _evaluate_details(rules, record, lang)
        results["mileage"], shortfall_points = _mileage(rules, record, lang)
        if evaluated_at is not None:
            recommendations = recommend_biskit(shortfall_points, record.enrollment_status, evaluated_at)
    items = []
    for group_id, label, entries in GROUPS:
        details = [
            GraduationDetail(
                id=key, label=WORDS(detail_label, lang),
                basis=basis_in(rules.basis[key], lang) if key in rules.basis else basis,
                **results.get(key, out_of_scope),
            )
            for key, detail_label in entries
        ]
        items.append(GraduationItem(
            id=group_id, label=WORDS(label, lang), basis=basis, details=details, **_summarize(details, lang),
        ))
    cohort = record.cohort
    return GraduationDemoResponse(
        profile=GraduationProfile(
            id=record.student_id, label=student_label(record.label, lang), department=WORDS(cohort.department, lang),
            admission_year=cohort.admission_year, admission_type=WORDS(cohort.admission_type, lang),
            track=WORDS(cohort.track, lang), is_fictional=True,
        ),
        items=items,
        biskit_recommendations=recommendations,
    )


DEMO_COHORT = Cohort()
DEMO_STUDY_YEARS = 4
GUIDE_BASIS = GraduationBasis(
    applied_rule=f"{DEMO_COHORT.label} (Type B)",
    source_title="컴퓨터공학전공 2026학년도 2학기 수강지도 안내 6–10쪽",
    source_url="https://cs.kumoh.ac.kr/ce/sub0501.do?articleNo=571213&attachNo=166666&mode=download#page=6",
)
MILEAGE_BASIS = GraduationBasis(
    applied_rule=f"{DEMO_COHORT.label} (2025-03-01 잔여 학기 경과조치)",
    source_title="BISKIT 경과조치 공지",
    source_url="https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?articleNo=507677&mode=view",
)
# 위 두 근거의 영어·중국어. 출처 이름은 학교 문서를 가리키는 짧은 이름이라 팀이 옮겼고, 주소는 그대로다.
BASIS_WORDS = Phrasebook({
    GUIDE_BASIS.applied_rule: (f"{DEMO_COHORT.label_in('en')} (Type B)", f"{DEMO_COHORT.label_in('zh')} (Type B)"),
    GUIDE_BASIS.source_title: (
        "Computer Engineering course advising guide, 2026 semester 2, pp. 6–10",
        "计算机工程专业 2026学年第2学期选课指导 第6–10页",
    ),
    MILEAGE_BASIS.applied_rule: (
        f"{DEMO_COHORT.label_in('en')} (transitional rule by semesters left on 2025-03-01)",
        f"{DEMO_COHORT.label_in('zh')}（按2025-03-01剩余学期的过渡措施）",
    ),
    MILEAGE_BASIS.source_title: ("BISKIT transitional rule notice", "BISKIT 过渡措施公告"),
})
DEMO_RULES = GraduationRules(
    cohort=DEMO_COHORT,
    credit_minima={
        "credits_total": 130, "general_required": 4, "general_elective": 16,
        "msc": 16, "major": 75,
    },
    required_courses=None,
    course_aliases={"CD0062": "GA3006"},
    thesis_required=True,
    education_semesters=frozenset(
        f"{DEMO_COHORT.admission_year + year_offset}-{semester}"
        for year_offset in range(DEMO_STUDY_YEARS)
        for semester in (1, 2)
    ),
    counseling_years=frozenset(range(1, DEMO_STUDY_YEARS + 1)),
    mileage_per_semester=125,
    basis={
        **dict.fromkeys((
            "credits_total", "general_required", "general_elective", "msc", "major",
            "thesis", "career_education", "counseling",
        ), GUIDE_BASIS),
        "mileage": MILEAGE_BASIS,
    },
)
DEMO_RECORD = CompletionRecord(
    label="가상 학생 D02",
    cohort=DEMO_COHORT,
    credits={"credits_total": 130, "general_required": 4, "general_elective": 16, "msc": 16, "major": 75},
    major_attempts=(),
    thesis_passed=True,
    education_semesters=tuple(sorted(DEMO_RULES.education_semesters)),
    counseling_years=(1, 2, 3),
    mileage=480,
    remaining_semesters_2025_03_01=4,
    enrollment_status="undergraduate",
    student_id="demo-d02",
)
# 아래 두 명은 같은 기준에 이수 내역만 다르다. 기준표 문서의 회귀 사례 D03·D04와는 다른 기록이다.
DEMO_D03_RECORD = replace(
    DEMO_RECORD,
    student_id="demo-d03",
    label="가상 학생 D03",
    credits={"credits_total": 84, "general_required": 4, "general_elective": 16, "msc": 16, "major": 45},
    thesis_passed=False,
    counseling_years=(1, 2, 3, 4),
    mileage=500,
)
DEMO_D04_RECORD = replace(
    DEMO_RECORD,
    student_id="demo-d04",
    label="가상 학생 D04",
    counseling_years=(1, 2, 3, 4),
    mileage=380,
)
DEMO_SCENARIOS = {
    "demo-d02": "졸업 요건에 가까움",
    "demo-d03": "학점이 많이 남음",
    "demo-d04": "비교과 점수 부족",
}
DEFAULT_DEMO_STUDENT_ID = "demo-d02"
UNKNOWN_STUDENT_MESSAGE = "가상 학생을 찾을 수 없습니다."


def demo_records() -> tuple[CompletionRecord, ...]:
    # 부를 때마다 모듈 값을 읽는다. 테스트가 DEMO_RECORD를 바꿔 끼우면 그 기록을 쓴다.
    return (DEMO_RECORD, DEMO_D03_RECORD, DEMO_D04_RECORD)


async def get_demo_students(lang: Lang = "ko") -> DemoStudentsResponse:
    """가상 학생 목록. lang을 주면 이름표와 설명을 그 언어로 적는다(id는 그대로다)."""
    return DemoStudentsResponse(students=[
        DemoStudent(
            id=record.student_id, label=student_label(record.label, lang),
            scenario=WORDS(DEMO_SCENARIOS[record.student_id], lang), is_fictional=True,
        )
        for record in demo_records()
    ] + [
        # 과목별 이수 내역이 있는 가상 학생(course_diagnosis.py).
        DemoStudent(
            id=history.student_id, label=student_label(history.label, lang),
            scenario=WORDS(COURSE_SCENARIOS[history.student_id], lang), is_fictional=True,
        )
        for history in COURSE_HISTORIES
    ])


async def get_graduation_demo(student_id: str = DEFAULT_DEMO_STUDENT_ID, lang: LangQuery = "ko") -> GraduationDemoResponse:
    """고른 가상 학생을 판정한다. 서버는 누가 무엇을 골랐는지 저장하지 않는다.

    lang은 결과 글의 언어다(ko·en·zh·hi, 빠지면 ko). 판정 값은 언어와 상관없이 같다.
    """
    history = next((history for history in COURSE_HISTORIES if history.student_id == student_id), None)
    if history is not None:
        # 과목별 이수 내역이 있는 학생은 교육과정표와 과목 단위로 견준다.
        return diagnose(history, lang)
    record = next((record for record in demo_records() if record.student_id == student_id), None)
    if record is None:
        # 받은 값을 문구에 넣지 않는다. 다른 학생으로 바꿔 답하지도 않는다.
        raise HTTPException(status_code=404, detail=UNKNOWN_STUDENT_MESSAGE)
    return evaluate_graduation(DEMO_RULES, record, evaluated_at=datetime.now(KST), lang=lang)

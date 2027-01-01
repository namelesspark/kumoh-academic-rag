"""로그인한 가상 학생의 학적 기록을 만든다. 숫자는 모두 여기서 센다. AI는 숫자를 만들지 않는다.

가계부와 같다. 영수증(demo_transcripts.py의 과목별 성적)을 더해 합계를 내고, 합계를 예산(졸업 요건)과 견주어 모자란 곳과 채우는 법을 적는다.

- 필수 과목과 전공 이수요건은 졸업 요건 진단(course_diagnosis.py)의 판정을 그대로 쓴다. 두 화면의 숫자가 어긋나지 않는다.
- 전체 평점평균은 인정한 성적만으로 계산한다. 학기별 평점평균은 그 학기에 신청한 과목을 모두 세고, 나중에 재수강으로 취소된 성적도 넣는다.
  이미 받은 학사경고는 성적이 올라도 취소되지 않기 때문이다(학사운영 규정 제178조 ②).
- 판정할 근거가 기록이나 저장소에 없는 요건은 「판정하지 않은 요건」으로 따로 적는다. 채웠다고도 모자라다고도 말하지 않는다.
"""

import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.schemas.graduation_demo import CourseRow, GraduationBasis, MajorPath
from app.schemas.student_record import (
    RecordAction,
    RecordAxis,
    RecordCourse,
    RecordCourseToTake,
    RecordPart,
    RecordProfile,
    RecordShortage,
    RecordSummary,
    RecordTerm,
    RecordTopic,
    RecordUnchecked,
    RecordWarning,
    StudentRecordResponse,
    WarnedTerm,
)
from app.services import curriculum_ce as curriculum, curriculum_ce_2023 as former, elective_courses as electives, graduation_rules
from app.services.biskit_recommendations import PORTAL_URL
from app.services.course_diagnosis import (
    COURSE_HISTORIES,
    COURSE_SCENARIOS,
    TOTAL_MAJOR_CREDITS,
    CourseHistory,
    average_text,
    diagnose,
    grade_average,
    planned_label,
    position_after,
    recognize,
    standing_label,
    student_label,
    term_after,
    term_label,
)
from app.services.demo_transcripts import APPROVED_MILEAGE, TRANSCRIPTS
from app.services.graduation_rules import CompletionRecord
from app.services.localize import UNITS, Lang, amount, course_ref, pick
from app.services.record_phrases import LABELS, listed, say, sentences


Term = tuple[int, int]  # (연도, 학기)

# 학칙(2026-12-28 개정본)과 학사운영 규정(2026-12-24 개정본)에서 조 번호와 숫자만 옮겼다. 2027-01-01에 다시 견줬다.
REQUIRED_GPA = Decimal("2.00")   # 학칙 제64조. 전 학년 평점평균
GPA_SCALE = "4.50"               # 학칙 제56조
WARNING_GPA = Decimal("1.75")    # 학칙 제57조 ①. 한 학기 평점평균이 이 값 미만이면 학사경고
CAPPED_AFTER = 2                 # 학칙 제57조 ②. 연속 이 횟수면 다음 학기 수강신청 학점을 제한할 수 있다
CREDIT_CAP = 15                  # 〃
DISMISSAL_TOTAL = 4              # 학칙 제41조 5호. 통산 이 횟수면 제적
TERM_CREDITS = 18                # 학칙 제53조 ①. 정규학기에 들을 수 있는 학점(제2항의 추가 3학점은 조건이 있어 세지 않는다)
MILEAGE_SINCE_2025 = 1000        # 학사운영 규정 제195조 ① 7호. 2025학년도 입학자부터(2024학년도 이전은 잔여 학기마다 125점)
STUDY_TERMS = 8                  # 학사과정 4년

REGULATIONS_CHECKED_ON = date(2027, 1, 1)
ACADEMIC_REGULATIONS_URL = "https://www.kumoh.ac.kr/ko/sub01_04.do?mode=view&articleNo=512974"
AFFAIRS_REGULATIONS_URL = "https://www.kumoh.ac.kr/ko/sub01_04.do?mode=view&articleNo=469801"

# 바로 갈 곳. 열어 보고 공식 출처 목록(api/docs/OFFICIAL_SOURCES.md)에 적은 주소만 쓴다.
ACTIONS = {
    "biskit": ("BISKIT에서 비교과 찾기", PORTAL_URL),
    "department_notices": ("컴퓨터공학전공 공지 보기", "https://cs.kumoh.ac.kr/ce/sub0501.do"),
    "counseling_center": ("학생상담센터 열기", "https://consult.kumoh.ac.kr/"),
}
KIND_NAMES = {
    "major_required": "전공필수", "major_elective": "전공선택", "general_required": "교양필수", "msc": "MSC",
    "general_basic": "기초교양", "general_foundation": "학문기초", "general_elective": "교양선택", "free_elective": "일반선택",
}
_LISTED_KINDS = {
    **{course.code: {"전필": "major_required", "전선": "major_elective"}[course.kind] for course in curriculum.MAJOR_COURSES},
    **{course.code: "general_basic" for course in curriculum.GENERAL_BASIC},
    **{course.code: "general_foundation" for course in curriculum.GENERAL_FOUNDATION},
}


# ---------------------------------------------------------------------------
# 성적표에서 세기
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Attempt:
    """성적표 한 줄. 이름·구분·학점은 교육과정표에서 찾아 채웠다."""

    term: Term
    code: str | None
    kind: str
    credits: int
    grade: str
    former: bool     # 2023·2024학년도의 종전 과목인지
    retake: bool     # 앞에 들은 같은 과목을 다시 들은 기록
    replaced: bool   # 뒤에 재수강해서 취소된 성적
    elective: str | None = None   # 골라 들은 과목의 코드(elective_courses.py). 이름을 적는 데만 쓴다

    @property
    def listed_code(self) -> str | None:
        return self.code or self.elective

    def name(self, lang: Lang) -> str:
        if self.elective:
            return electives.course_name(self.elective, lang)
        if self.code is None:
            return LABELS(KIND_NAMES[self.kind], lang)  # 어떤 과목인지 적지 않은 기록은 구분만 적는다.
        return former.course_name(self.code, lang) if self.former else curriculum.course_name(self.code, lang)

    def reference(self, lang: Lang) -> str:
        code = self.listed_code
        return self.name(lang) if code is None else course_ref(self.name(lang), code, lang)


def same_course(code: str | None) -> str | None:
    """같은 과목이면 같은 값. 종전 과목 코드는 지금 코드로 바꾼다."""
    return former.SAME_COURSE.get(code, code)


@dataclass(frozen=True)
class Progress:
    """성적표에서 센 값."""

    attempts: tuple[Attempt, ...]
    terms: tuple[Term, ...]

    def of(self, term: Term) -> tuple[Attempt, ...]:
        return tuple(attempt for attempt in self.attempts if attempt.term == term)

    @property
    def recognized(self) -> tuple[Attempt, ...]:
        """재수강으로 취소되지 않은 기록. 평점평균은 이 기록으로 계산한다."""
        return tuple(attempt for attempt in self.attempts if not attempt.replaced)

    @property
    def passed(self) -> tuple[Attempt, ...]:
        return tuple(attempt for attempt in self.recognized if attempt.grade != "F")

    @property
    def failed(self) -> tuple[Attempt, ...]:
        """F로 남은 과목."""
        return tuple(attempt for attempt in self.recognized if attempt.grade == "F")

    @property
    def credits(self) -> Counter:
        """이수구분마다 인정한 학점."""
        counted = Counter()
        for attempt in self.passed:
            counted[attempt.kind] += attempt.credits
        return counted

    @property
    def average(self) -> Decimal:
        return grade_average((attempt.grade, attempt.credits) for attempt in self.recognized)

    def term_average(self, term: Term) -> Decimal:
        return grade_average((attempt.grade, attempt.credits) for attempt in self.of(term))

    @property
    def warned(self) -> tuple[Term, ...]:
        """학사경고를 받은 학기. 졸업소요학점을 넘겼거나 졸업 최종학기인 학생은 빼야 하지만(학칙 제57조 ① 단서),
        가상 학생 가운데 그런 학기에 기준보다 낮은 성적을 받은 사람은 없다(테스트가 확인한다)."""
        return tuple(term for term in self.terms if self.term_average(term) < WARNING_GPA)

    @property
    def streak(self) -> int:
        """마지막 학기까지 이어서 받은 학사경고 횟수."""
        warned, count = set(self.warned), 0
        for term in reversed(self.terms):
            if term not in warned:
                break
            count += 1
        return count

    @property
    def next_term(self) -> Term:
        return term_after(self.terms[-1])

    @property
    def terms_left(self) -> int:
        """4년(여덟 학기) 가운데 남은 학기."""
        return max(0, STUDY_TERMS - len(self.terms))

    def can_take_next(self, code: str) -> bool:
        """다음 학기에 열리는 과목이고, 편성 학년이 되었고, 선수과목을 마쳤는지."""
        course = curriculum.COURSES[code]
        prerequisite = curriculum.PREREQUISITES.get(code)
        return (
            course.semester == self.next_term[1]
            and (course.year, course.semester) <= position_after(len(self.terms) + 1)
            and (prerequisite is None or prerequisite in {same_course(attempt.code) for attempt in self.passed})
        )


def read_progress(student_id: str) -> Progress:
    """성적표를 읽어 과목 정보를 채우고, 재수강으로 취소된 기록을 표시한다."""
    entries = TRANSCRIPTS[student_id]
    is_former = student_id in {record.student_id for record in graduation_rules.demo_records()}
    _, replaced = recognize(entries, lambda entry: same_course(entry.code))
    attempts, seen = [], set()
    for index, entry in enumerate(entries):
        course = former.COURSES.get(entry.code) if is_former else None
        if entry.code is None:
            kind, credits = entry.kind, entry.credits
        elif course is not None:
            kind, credits = course.kind, course.credits
        else:
            kind, credits = _LISTED_KINDS[entry.code], curriculum.COURSES[entry.code].credits
        key = same_course(entry.code)
        attempts.append(Attempt(
            entry.term, entry.code, kind, credits, entry.grade, former=course is not None,
            retake=key is not None and key in seen, replaced=index in replaced, elective=entry.elective,
        ))
        seen.add(key)
    return Progress(tuple(attempts), tuple(sorted({entry.term for entry in entries})))


# ---------------------------------------------------------------------------
# 요건 견주기
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Requirement:
    """요건 하나의 얻은 값과 필요한 값. 평점평균만 소수(반올림하지 않은 값)이고 단위가 없다."""

    key: str
    label: str
    earned: int | Decimal
    required: int | Decimal
    unit: str

    @property
    def short(self) -> bool:
        return self.earned < self.required

    def needed(self, lang: Lang) -> str:
        return str(self.required) if isinstance(self.required, Decimal) else amount(self.required, self.unit, lang)

    def progress(self, lang: Lang) -> str:
        """「38/70학점」. 단위는 한 번만 적는다."""
        earned = average_text(self.earned) if isinstance(self.earned, Decimal) else f"{self.earned:,}"
        return f"{earned}/{self.needed(lang)}"

    def missing(self, lang: Lang) -> str:
        if isinstance(self.required, Decimal):
            return str(self.required - Decimal(average_text(self.earned)))
        return amount(self.required - self.earned, self.unit, lang)

    @property
    def ratio(self) -> float:
        """막대와 그래프의 길이(0~1). 내림이라 모자란 요건은 1이 되지 않는다."""
        return min(1.0, math.floor(self.earned / self.required * 1000) / 1000)

    def axis(self, lang: Lang) -> RecordAxis:
        number = (lambda value: float(average_text(value))) if self.unit == "" else (lambda value: value)
        return RecordAxis(
            key=self.key, label=LABELS(self.label, lang), earned=number(self.earned), required=number(self.required),
            unit=unit_name(self.unit, lang), required_text=self.needed(lang), progress_text=self.progress(lang),
            ratio=self.ratio, short=self.short,
        )

    def part(self, lang: Lang, label: str | None = None) -> RecordPart:
        """label은 이미 화면 언어로 고른 이름이 있을 때만 준다."""
        return RecordPart(
            key=self.key, label=label or LABELS(self.label, lang), progress_text=self.progress(lang), ratio=self.ratio,
            missing_text=self.missing(lang) if self.short else None,
        )

    def shortage(self, lang: Lang, how: Iterable[str | None], **extra) -> RecordShortage:
        return RecordShortage(
            key=self.key, label=LABELS(self.label, lang), progress_text=self.progress(lang), missing_text=self.missing(lang),
            how=sentences(how, lang), **extra,
        )


def unit_name(unit: str, lang: Lang) -> str:
    if not unit:
        return unit
    _, many, zh, hi = UNITS[unit]
    return pick(lang, unit, many, zh, hi)


def _gpa(progress: Progress) -> Requirement:
    return Requirement("gpa", "평점평균", progress.average, REQUIRED_GPA, "")


def retake_effect(progress: Progress, lang: Lang) -> str | None:
    """F로 남은 과목을 다시 들어 C+를 받으면 평점평균이 얼마가 되는지. F가 없으면 None."""
    if not progress.failed:
        return None
    retaken = grade_average(("C+" if attempt.grade == "F" else attempt.grade, attempt.credits) for attempt in progress.recognized)
    return say(
        "F를 받은 {courses}에서 {grade}를 받으면 전체 평점평균이 {after}까지 오릅니다(다른 성적이 그대로일 때).", lang,
        courses=listed((attempt.reference(lang) for attempt in progress.failed), lang), grade="C+", after=average_text(retaken),
    )


def _gpa_shortage(progress: Progress, gpa: Requirement, lang: Lang) -> RecordShortage:
    return gpa.shortage(lang, [
        say("졸업하려면 전 학년 평점평균이 {required} 이상이어야 합니다.", lang, required=str(REQUIRED_GPA)),
        retake_effect(progress, lang),
    ])


def _credits_shortage(progress: Progress, total: Requirement, areas: Sequence[Requirement], lang: Lang) -> RecordShortage:
    """총학점이 모자랄 때: 영역이 정해진 몫과 자유롭게 채울 몫, 앞으로 필요한 학기 수."""
    missing = total.required - total.earned
    fixed = [area for area in areas if area.short]
    rest = missing - sum(area.required - area.earned for area in fixed)
    how = []
    if fixed and rest > 0:
        how.append(say(
            "이 가운데 {parts}은 영역이 정해져 있고, 나머지 {rest}은 일반선택 등 어떤 과목으로 채워도 됩니다.", lang,
            parts=listed((
                say("{label} {missing}", lang, label=LABELS(area.label, lang), missing=area.missing(lang)) for area in fixed
            ), lang), rest=amount(rest, "학점", lang),
        ))
    needed = math.ceil(missing / TERM_CREDITS)
    how.append(say(
        "정규학기에 최대 {limit}씩 들으면 적어도 {semesters}가 더 필요합니다.", lang,
        limit=amount(TERM_CREDITS, "학점", lang), semesters=amount(needed, "학기", lang),
    ))
    if progress.streak >= CAPPED_AFTER:
        capped = 1 + math.ceil(max(0, missing - CREDIT_CAP) / TERM_CREDITS)
        if capped > needed:
            how.append(say(
                "학사경고로 다음 학기가 {cap}으로 제한되면 적어도 {semesters}가 더 필요합니다.", lang,
                cap=amount(CREDIT_CAP, "학점", lang), semesters=amount(capped, "학기", lang),
            ))
    return total.shortage(lang, how, parts=[area.part(lang) for area in areas])


def _mileage_shortage(progress: Progress, mileage: Requirement, lang: Lang, standard: str | None = None) -> RecordShortage:
    """standard는 필요한 점수가 어떻게 정해졌는지 적은 문장이다."""
    left = progress.terms_left
    missing = mileage.required - mileage.earned
    return mileage.shortage(lang, [
        say("BISKIT에서 비교과 프로그램을 이수하거나 자기주도활동을 인정받아 채웁니다.", lang),
        say(
            "남은 {semesters} 동안 학기마다 {points}씩 모으면 됩니다.", lang,
            semesters=amount(left, "학기", lang), points=amount(math.ceil(missing / left), "점", lang),
        ) if left > 1 else None,
        say("비교과 기준을 채우지 못하면 졸업이 아니라 수료로 처리됩니다.", lang),
        standard,
    ], action="biskit")


def _to_take(row: CourseRow, progress: Progress) -> RecordCourseToTake:
    return RecordCourseToTake(
        code=row.code, name=row.name, credits=row.credits, planned=row.planned, status=row.status,
        next_term=progress.can_take_next(row.code),
    )


def take_first(courses: Iterable[RecordCourseToTake], progress: Progress, lang: Lang) -> str | None:
    """다음 학기에 바로 신청할 수 있는 과목을 적은 문장. 없으면 None."""
    now = [course_ref(course.name, course.code, lang) for course in courses if course.next_term]
    if not now:
        return None
    return say(
        "다음 학기({term})에는 {courses}부터 신청하세요.", lang, term=term_label(progress.next_term, lang), courses=listed(now, lang),
    )


def courses_left(courses: Iterable[RecordCourseToTake], lang: Lang) -> str:
    return say("남은 필수 과목은 {courses}입니다.", lang, courses=listed((course_ref(course.name, course.code, lang) for course in courses), lang))


def register_first(courses: Iterable[RecordCourseToTake], lang: Lang) -> str | None:
    """미뤄 둔 필수 과목을 먼저 신청하라는 규정(학사운영 규정 제142조 ②). 그런 과목이 없으면 None."""
    if not any(course.status in ("retake", "behind") for course in courses):
        return None
    return say("듣지 않았거나 F를 받은 필수 과목은 수강신청에서 먼저 신청해야 합니다.", lang)


@dataclass(frozen=True)
class Assessment:
    """요건을 견준 결과. 축은 늘 여섯 개다."""

    requirements: tuple[Requirement, ...]
    shortages: tuple[RecordShortage, ...]
    met: tuple[str, ...]        # 축이 없는 요건(졸업논문) 가운데 채운 것의 이름
    unchecked: tuple[RecordUnchecked, ...]


def article_name(article: str, lang: Lang) -> str:
    """57은 제57조, 178-2는 제178조의2."""
    number, _, branch = article.partition("-")
    return say("제{number}조의{branch}" if branch else "제{number}조", lang, number=number, branch=branch)


def topic_basis(student_id: str, topic: RecordTopic, lang: Lang) -> list[GraduationBasis]:
    """묻는 내용마다 판정에 실제로 쓴 근거만 고른다. 졸업(graduation)의 근거가 학적 기록 전체의 근거다."""

    def regulation(name: str, url: str, articles: Sequence[str], applied_rule: str = "학사 공통 기준") -> GraduationBasis:
        numbers = listed((article_name(article, lang) for article in articles), lang)
        return GraduationBasis(
            applied_rule=LABELS(applied_rule, lang), source_title=f"{LABELS(name, lang)} {numbers}",
            source_url=url, checked_on=REGULATIONS_CHECKED_ON,
        )

    def academic(*articles: str) -> GraduationBasis:
        return regulation("국립금오공과대학교 학칙", ACADEMIC_REGULATIONS_URL, articles)

    def affairs(*articles: str, **options: str) -> GraduationBasis:
        return regulation("국립금오공과대학교 학사운영 규정", AFFAIRS_REGULATIONS_URL, articles, **options)

    if any(record.student_id == student_id for record in graduation_rules.demo_records()):
        standard = graduation_rules.basis_in(graduation_rules.GUIDE_BASIS, lang)
        extracurricular = [graduation_rules.basis_in(graduation_rules.MILEAGE_BASIS, lang), affairs("195")]
    else:
        standard = curriculum.basis("403·404·406·408·409", lang)
        extracurricular = [affairs("195", applied_rule="2025학년도 이후 입학자 기준")]
    return {
        "graduation": [standard, *extracurricular, academic("53", "56", "64")],
        "credits": [standard, academic("53", "64")],
        "required_courses": [standard, affairs("142", "165", "177")],
        "extracurricular": extracurricular,
        "grades": [academic("56", "64")],
        "warning": [academic("41", "57"), affairs("178", "178-2")],
    }[topic]


# --- 2023학년도 입학자(D02~D04): graduation_rules.py의 기준과 기록 ---


def career_areas(student_id: str) -> tuple[Requirement, Requirement] | None:
    """취업진로교육과 진로상담. 횟수가 기록에 없는 학생(2025학년도 이후 입학)은 None."""
    record = next((item for item in graduation_rules.demo_records() if item.student_id == student_id), None)
    return None if record is None else _career_areas(record)


def _career_areas(record: CompletionRecord) -> tuple[Requirement, Requirement]:
    rules = graduation_rules.DEMO_RULES
    return (
        Requirement("career_education", "취업진로교육", len(rules.education_semesters.intersection(record.education_semesters)),
                    len(rules.education_semesters), "회"),
        Requirement("counseling", "진로상담", len(rules.counseling_years.intersection(record.counseling_years)),
                    len(rules.counseling_years), "회"),
    )


def _assess_2023(record: CompletionRecord, progress: Progress, lang: Lang) -> Assessment:
    rules, credits = graduation_rules.DEMO_RULES, progress.credits
    minima = rules.credit_minima
    total = Requirement("total_credits", "총학점", sum(credits.values()), minima["credits_total"], "학점")
    major = Requirement("major", "전공", credits["major_required"] + credits["major_elective"], minima["major"], "학점")
    general_areas = [
        Requirement(key, label, credits[key], minima[key], "학점")
        for key, label in (("general_required", "교양필수"), ("msc", "MSC"), ("general_elective", "교양선택"))
    ]
    # 한 영역에서 넘친 학점이 다른 영역을 채우지 않는다.
    general = Requirement(
        "general", "교양·MSC", sum(min(area.earned, area.required) for area in general_areas),
        sum(area.required for area in general_areas), "학점",
    )
    areas = _career_areas(record)
    career = Requirement(
        "career", "취업진로", sum(area.earned for area in areas), sum(area.required for area in areas), "회",
    )
    mileage = Requirement(
        "extracurricular", "비교과 마일리지", record.mileage,
        rules.mileage_per_semester * record.remaining_semesters_2025_03_01, "점",
    )
    gpa = _gpa(progress)

    shortages = []
    if total.short:
        shortages.append(_credits_shortage(progress, total, [major, general], lang))
    if major.short:
        taken = {same_course(attempt.code) for attempt in progress.passed}
        courses = [
            RecordCourseToTake(
                code=course.code, name=curriculum.course_name(course.code, lang), credits=course.credits,
                planned=planned_label(course.year, course.semester, lang), status="open", next_term=progress.can_take_next(course.code),
            )
            for course in curriculum.MAJOR_COURSES if course.kind == "전필" and course.code not in taken
        ]
        shortages.append(major.shortage(lang, [
            say(
                "아직 듣지 않은 전공 과목 가운데 {courses}부터 확인하세요. 2026학년도 편성표에 전공필수로 표시된 과목입니다.", lang,
                courses=listed((course_ref(course.name, course.code, lang) for course in courses), lang),
            ) if courses else None,
        ], courses=courses, action="department_notices"))
    if general.short:
        shortages.append(general.shortage(lang, [
            say("{label}: {text}", lang, label=LABELS(area.label, lang), text=say(
                "{missing} 남았습니다({progress}).", lang, missing=area.missing(lang), progress=area.progress(lang),
            ))
            for area in general_areas if area.short
        ], parts=[area.part(lang) for area in general_areas]))
    if career.short:
        years = sorted(rules.counseling_years.difference(record.counseling_years))
        semesters = sorted(rules.education_semesters.difference(record.education_semesters))
        shortages.append(career.shortage(lang, [
            say("{years} 진로상담 기록이 없습니다.", lang, years=listed((say("{year}학년", lang, year=year) for year in years), lang)) if years else None,
            say(
                "취업진로교육 기록이 없는 학기: {terms}.", lang,
                terms=listed((term_label(tuple(map(int, term.split("-"))), lang) for term in semesters), lang),
            ) if semesters else None,
            say("신청 방법은 학과에 확인하세요.", lang),
        ], parts=[area.part(lang) for area in areas]))
    if mileage.short:
        shortages.append(_mileage_shortage(progress, mileage, lang, say(
            "2024학년도까지 입학한 학생의 기준은 2025년 3월 1일에 남아 있던 {semesters}에 학기마다 {points}입니다.", lang,
            semesters=amount(record.remaining_semesters_2025_03_01, "학기", lang), points=amount(rules.mileage_per_semester, "점", lang),
        )))
    if gpa.short:
        shortages.append(_gpa_shortage(progress, gpa, lang))
    met = []
    if record.thesis_passed:
        met.append("졸업논문")
    elif rules.thesis_required:
        shortages.append(RecordShortage(
            key="thesis", label=LABELS("졸업논문", lang), action="department_notices",
            how=say("졸업논문이나 졸업과제에 합격해야 합니다. 심사 일정은 학과 공지에서 확인하세요.", lang),
        ))
    return Assessment(
        requirements=(total, major, general, career, mileage, gpa), shortages=tuple(shortages), met=tuple(met),
        unchecked=(
            RecordUnchecked(
                key="required_courses", label=LABELS("전공필수 과목", lang),
                reason=say("2023학년도 입학자의 전공필수 전체 목록을 확인하지 못해 판정하지 않았습니다. 학과에 확인하세요.", lang),
            ),
            RecordUnchecked(
                key="volunteering", label=LABELS("사회봉사1", lang),
                reason=say("학사운영 규정 제195조에 있지만 2023학년도 입학자에게 적용되는지 확인하지 못했습니다. 학과에 확인하세요.", lang),
            ),
        ),
    )


# --- 2025학년도 이후 입학자(D05~D08): course_diagnosis.py의 판정 ---


def _major_2025(earned: int, basic: int, paths: Sequence[MajorPath]) -> Requirement:
    """전공 요건. 기본전공 40학점을 채우고, 총 전공 70학점과 심화전공 둘 가운데 하나를 더 채워야 한다.

    졸업 요건 진단(course_diagnosis.py)과 같은 결론을 내려고 그 판정(paths)을 그대로 쓴다. 전에는 총 전공 70학점만 보아서, 심화전공으로 채운
    학생에게 부족하다고 하고 기본전공이 모자란 학생에게 채웠다고 했다(2027-01-01에 찾음).
    """
    met = [path.id for path in paths if path.status == "met"]
    if met and basic < curriculum.BASIC_MAJOR_CREDITS:
        return Requirement("major", "기본전공", basic, curriculum.BASIC_MAJOR_CREDITS, "학점")
    # 심화전공으로 채웠으면 그 길에 필요한 전공 학점(기본전공까지 더해 64 또는 67)과 견준다.
    needed = [curriculum.TRACKS[name].major_credits for name in met if name in curriculum.TRACKS]
    return Requirement("major", "전공", earned, min([TOTAL_MAJOR_CREDITS, *needed]), "학점")


def _assess_2025(history: CourseHistory, progress: Progress, lang: Lang) -> Assessment:
    diagnosis = diagnose(history, lang).courses
    credits = progress.credits
    basic, foundation, required_major = diagnosis.sections
    earned_codes = {attempt.code: attempt.credits for attempt in progress.passed if attempt.code}
    core_major = sum(
        credit for code, credit in earned_codes.items()
        if any(code in (*module.required, *module.elective) for module in curriculum.BASIC_MAJOR)
    )
    total = Requirement("total_credits", "총학점", sum(credits.values()), curriculum.GRADUATION_CREDITS, "학점")
    major_credits = credits["major_required"] + credits["major_elective"]
    major = _major_2025(major_credits, core_major, diagnosis.paths)
    required = Requirement("major_required", "전공필수", required_major.done, required_major.total, "과목")
    general_areas = [
        Requirement(key, label, credits[key], minimum, "학점")
        for key, label, minimum in (
            ("general_basic", "기초교양", curriculum.GENERAL_BASIC_CREDITS),
            ("general_foundation", "학문기초", curriculum.GENERAL_FOUNDATION_CREDITS),
            ("general_elective", "교양선택", curriculum.GENERAL_ELECTIVE_CREDITS),
        )
    ]
    general = Requirement(
        "general", "교양", sum(min(area.earned, area.required) for area in general_areas),
        sum(area.required for area in general_areas), "학점",
    )
    mileage = Requirement("extracurricular", "비교과 마일리지", APPROVED_MILEAGE[history.student_id], MILEAGE_SINCE_2025, "점")
    gpa = _gpa(progress)

    shortages = []
    if total.short:
        shortages.append(_credits_shortage(progress, total, [major, general], lang))
    if major.short:
        shortages.append(major.shortage(lang, [say(
            "총 전공 {total}을 채우거나 심화전공 하나를 채우면 됩니다. 어느 쪽이든 기본전공 {basic}이 함께 필요합니다.", lang,
            total=amount(TOTAL_MAJOR_CREDITS, "학점", lang), basic=amount(curriculum.BASIC_MAJOR_CREDITS, "학점", lang),
        )], parts=[
            Requirement("basic_major", "기본전공", core_major, curriculum.BASIC_MAJOR_CREDITS, "학점").part(lang),
            Requirement("total_major", "총 전공", major_credits, TOTAL_MAJOR_CREDITS, "학점").part(lang),
            *(
                Requirement(path.id, "심화전공", path.credits_earned, path.credits_required, "학점").part(lang, path.label)
                for path in diagnosis.paths if path.id != "total_major"
            ),
        ]))
    if required.short:
        courses = [_to_take(row, progress) for row in required_major.courses if row.status != "done"]
        shortages.append(required.shortage(lang, [
            courses_left(courses, lang),
            take_first(courses, progress, lang),
            register_first(courses, lang),
        ], courses=courses, action="department_notices"))
    if general.short:
        courses = [_to_take(row, progress) for row in (*basic.courses, *foundation.courses) if row.status != "done"]
        elective = general_areas[-1]
        shortages.append(general.shortage(lang, [
            courses_left(courses, lang) if courses else None,
            take_first(courses, progress, lang),
            say("교양선택은 {credits}을 더 고르면 됩니다.", lang, credits=elective.missing(lang)) if elective.short else None,
        ], parts=[area.part(lang) for area in general_areas], courses=courses))
    if mileage.short:
        shortages.append(_mileage_shortage(progress, mileage, lang))
    if gpa.short:
        shortages.append(_gpa_shortage(progress, gpa, lang))
    ask = say("이 기록에 결과가 없습니다. 학과에 확인하세요.", lang)
    return Assessment(
        requirements=(total, major, required, general, mileage, gpa), shortages=tuple(shortages), met=(),
        unchecked=tuple(
            RecordUnchecked(key=key, label=LABELS(label, lang), reason=ask)
            for key, label in (("thesis", "졸업논문"), ("career", "취업진로교육·진로상담"), ("volunteering", "사회봉사1"))
        ),
    )


# ---------------------------------------------------------------------------
# 학사경고
# ---------------------------------------------------------------------------


def credit_cap(progress: Progress, lang: Lang) -> str | None:
    """연속 학사경고로 다음 학기 수강신청 학점이 제한될 수 있다는 문장. 해당하지 않으면 None."""
    if progress.streak < CAPPED_AFTER:
        return None
    return say(
        "학사경고가 연속 {streak}회라서 다음 학기({term}) 수강신청이 최대 {cap}으로 제한될 수 있습니다.", lang,
        streak=progress.streak, term=term_label(progress.next_term, lang), cap=amount(CREDIT_CAP, "학점", lang),
    )


def _warning(student_id: str, progress: Progress, lang: Lang) -> RecordWarning:
    warned, streak = progress.warned, progress.streak
    status = "current" if streak else "past" if warned else "none"
    left = DISMISSAL_TOTAL - len(warned)
    steps = []
    if status == "current":
        steps.append(say("성적 확정일부터 수강신청 전날까지 학생상담센터(학생회관 202호)나 AX교수학습센터에서 한 번 이상 상담받아야 합니다.", lang))
    if limited := credit_cap(progress, lang):
        steps.append(limited)
    if warned:
        steps.append(sentences([
            say("학사경고를 {left}회 더 받으면 통산 {limit}회가 되어 제적됩니다.", lang, left=left, limit=DISMISSAL_TOTAL),
            say("한 학기 평점평균이 {threshold} 이상이면 학사경고가 늘지 않습니다.", lang, threshold=str(WARNING_GPA)),
        ], lang))
        steps.append(say("재수강으로 성적을 올려도 이미 받은 학사경고는 취소되지 않습니다.", lang))
    return RecordWarning(
        status=status,
        headline={
            "current": say("지금 학사경고 상태입니다. 통산 {total}회, 연속 {streak}회입니다.", lang, total=len(warned), streak=streak),
            "past": say("지금은 학사경고 상태가 아닙니다. 앞서 통산 {total}회 받았습니다.", lang, total=len(warned)),
            "none": say("학사경고를 받은 학기가 없습니다.", lang),
        }[status],
        total=len(warned), consecutive=streak,
        terms=[
            WarnedTerm(id=term_id(term), label=term_label(term, lang), gpa=average_text(progress.term_average(term)))
            for term in warned
        ],
        threshold=str(WARNING_GPA), dismissal_total=DISMISSAL_TOTAL,
        credit_cap=CREDIT_CAP if streak >= CAPPED_AFTER else None, steps=steps,
        basis=topic_basis(student_id, "warning", lang),
    )


def term_id(term: Term) -> str:
    return f"{term[0]}-{term[1]}"


# ---------------------------------------------------------------------------
# 응답
# ---------------------------------------------------------------------------


def is_student(student_id: str | None) -> bool:
    """로그인할 수 있는 가상 학생의 고정 ID인지."""
    return student_id in TRANSCRIPTS


def make_action(key: str, lang: Lang) -> RecordAction:
    label, url = ACTIONS[key]
    return RecordAction(key=key, label=LABELS(label, lang), url=url)


def build_student_record(student_id: str, lang: Lang = "ko") -> StudentRecordResponse:
    """같은 학생에는 늘 같은 값을 돌려준다. lang은 글의 언어만 바꾸고 숫자와 판정은 바꾸지 않는다."""
    progress = read_progress(student_id)
    record = next((item for item in graduation_rules.demo_records() if item.student_id == student_id), None)
    if record is not None:
        result, cohort, label = _assess_2023(record, progress, lang), record.cohort, record.label
        scenario = graduation_rules.DEMO_SCENARIOS[student_id]
    else:
        cohort = next(history for history in COURSE_HISTORIES if history.student_id == student_id)
        result, label, scenario = _assess_2025(cohort, progress, lang), cohort.label, COURSE_SCENARIOS[student_id]
    words = graduation_rules.WORDS

    total, *_, gpa = result.requirements
    warning = _warning(student_id, progress, lang)
    if result.shortages:
        headline = say(
            "졸업까지 {count}가지가 부족합니다: {list}.", lang, count=len(result.shortages),
            list=listed((
                item.label if item.missing_text is None
                else say("{label} {missing}", lang, label=item.label, missing=item.missing_text)
                for item in result.shortages
            ), lang),
        )
    else:
        headline = say("확인한 졸업 요건을 모두 채웠습니다.", lang)
    actions = [item.action for item in result.shortages if item.action]
    if warning.status == "current":
        actions.append("counseling_center")

    terms = []
    for term in progress.terms:
        attempts = progress.of(term)
        terms.append(RecordTerm(
            id=term_id(term), label=term_label(term, lang),
            credits_taken=sum(attempt.credits for attempt in attempts),
            credits_earned=sum(attempt.credits for attempt in attempts if attempt.grade != "F" and not attempt.replaced),
            gpa=average_text(progress.term_average(term)), warned=term in progress.warned,
            courses=[
                RecordCourse(
                    code=attempt.listed_code, name=attempt.name(lang), kind=attempt.kind,
                    kind_label=LABELS(KIND_NAMES[attempt.kind], lang),
                    credits=attempt.credits, grade=attempt.grade, retake=attempt.retake, replaced=attempt.replaced,
                )
                for attempt in attempts
            ],
        ))
    return StudentRecordResponse(
        profile=RecordProfile(
            id=student_id, label=student_label(label, lang), scenario=words(scenario, lang),
            department=words(cohort.department, lang), admission_year=cohort.admission_year,
            admission_type=words(cohort.admission_type, lang), track=words(cohort.track, lang),
            standing=standing_label(position_after(len(progress.terms)), lang), next_term=term_label(progress.next_term, lang),
            is_fictional=True,
        ),
        headline=headline,
        summary=RecordSummary(
            earned_credits=total.earned, required_credits=total.required, gpa=average_text(gpa.earned),
            required_gpa=str(REQUIRED_GPA), gpa_scale=GPA_SCALE,
        ),
        axes=[requirement.axis(lang) for requirement in result.requirements],
        shortages=list(result.shortages),
        met=[
            *(LABELS(requirement.label, lang) for requirement in result.requirements if not requirement.short),
            *(LABELS(name, lang) for name in result.met),
        ],
        unchecked=list(result.unchecked),
        warning=warning,
        terms=terms,
        actions=[make_action(key, lang) for key in dict.fromkeys(actions)],
        basis=topic_basis(student_id, "graduation", lang),
    )

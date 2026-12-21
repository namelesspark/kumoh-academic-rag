"""과목별 가상 이수 내역을 교육과정표와 견주어 졸업까지 남은 것을 과목 단위로 보여 준다.

학점 합계만 견주는 graduation_rules.py와 달리 여기서는 「어느 과목이 남았는지」를 답한다. 장보기 목록에서 산 것을 하나씩
지워 가는 것과 같다. 목록(교육과정표)은 curriculum_ce.py에 있고, 여기서는 지우는 일만 한다.

재수강은 같은 과목의 가장 늦은 학기 성적 하나만 인정한다. 마지막 성적이 F면 앞선 합격도 취소된 것으로 본다(graduation_rules.py와 같은 규칙).
평점평균은 인정한 성적만으로 계산하고 소수 둘째 자리까지 반올림한다. 졸업논문·비교과처럼 교육과정표에 없는 요건은 판정하지 않는다.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.schemas.graduation_demo import (
    CourseDiagnosis,
    CourseRow,
    CourseSection,
    CourseSummary,
    GraduationBasis,
    GraduationDemoResponse,
    GraduationDetail,
    GraduationItem,
    GraduationProfile,
    MajorPath,
    TermCourse,
    TermRecord,
)
from app.services import curriculum_ce as curriculum
from app.services.curriculum_ce import Course


# 성적 등급의 평점(4.5 만점). 학칙 제56조의 값이다(2026-12-22에 실제 사이트가 보여 준 근거 조문과 아홉 등급을 대조했다).
GRADE_POINTS = {
    "A+": Decimal("4.5"), "A0": Decimal("4.0"), "B+": Decimal("3.5"), "B0": Decimal("3.0"),
    "C+": Decimal("2.5"), "C0": Decimal("2.0"), "D+": Decimal("1.5"), "D0": Decimal("1.0"), "F": Decimal("0"),
}
ELECTIVE_NAME = "교양선택"
TOTAL_MAJOR_CREDITS = 70
OTHER_REASON = "졸업논문·비교과 등은 이 진단에 넣지 않았습니다."


@dataclass(frozen=True)
class Taken:
    """한 학기에 들은 한 과목. 교육과정표에 없는 교양선택은 code 없이 학점만 적는다."""

    term: tuple[int, int]  # (연도, 학기)
    code: str | None
    grade: str
    credits: int | None = None


@dataclass(frozen=True)
class CourseHistory:
    student_id: str
    label: str
    admission_year: int
    taken: tuple[Taken, ...]
    department: str = "컴퓨터공학전공"
    admission_type: str = "일반 신입학"
    track: str = "주전공 단일"


def _term_label(term: tuple[int, int]) -> str:
    return f"{term[0]}학년도 {term[1]}학기"


def _credits(entry: Taken) -> int:
    return curriculum.COURSES[entry.code].credits if entry.code else entry.credits


def _recognized(history: CourseHistory) -> tuple[dict[str, Taken], set[int]]:
    """과목마다 인정하는 성적 하나와, 재수강으로 취소된 기록의 자리(taken의 순번)."""
    latest: dict[str, tuple[int, Taken]] = {}
    replaced: set[int] = set()
    for index, entry in enumerate(history.taken):
        if entry.code is None:
            continue
        previous = latest.get(entry.code)
        # 같은 학기에 기록이 여러 개면 뒤에 적힌 기록을 쓴다.
        if previous is None or entry.term >= previous[1].term:
            if previous is not None:
                replaced.add(previous[0])
            latest[entry.code] = (index, entry)
        else:
            replaced.add(index)
    return {code: entry for code, (_, entry) in latest.items()}, replaced


def _position(history: CourseHistory) -> tuple[int, int]:
    """마친 학기 수로 본 지금 자리 (학년, 학기). 한 학기도 마치지 않았으면 (0, 0)."""
    terms = len({entry.term for entry in history.taken})
    return ((terms + 1) // 2, 2 - terms % 2) if terms else (0, 0)


def _row(course: Course, recognized: dict[str, Taken], position: tuple[int, int], *, optional: bool = False) -> CourseRow:
    entry = recognized.get(course.code)
    passed = entry is not None and entry.grade != "F"
    if passed:
        status = "done"
    elif optional:
        status = "open"
    elif entry is not None:
        status = "retake"
    else:
        status = "behind" if (course.year, course.semester) <= position else "upcoming"
    prerequisite = curriculum.PREREQUISITES.get(course.code)
    required = curriculum.COURSES[prerequisite] if prerequisite and not passed else None
    return CourseRow(
        code=course.code, name=course.name, credits=course.credits,
        planned=f"{course.year}학년 {course.semester}학기", status=status,
        taken=None if entry is None else _term_label(entry.term),
        grade=None if entry is None else entry.grade,
        prerequisite=None if required is None else f"{required.name}({required.code})",
        prerequisite_met=None if required is None else (
            required.code in recognized and recognized[required.code].grade != "F"
        ),
    )


def _earned(codes, recognized: dict[str, Taken]) -> int:
    return sum(
        curriculum.COURSES[code].credits for code in dict.fromkeys(codes)
        if code in recognized and recognized[code].grade != "F"
    )


def _detail(key: str, label: str, current: int, required: int, unit: str, basis: GraduationBasis, missing=()) -> GraduationDetail:
    shortfall = None
    if current < required:
        shortfall = f"{required - current}{unit} 부족"
        if missing:
            shortfall += f" ({', '.join(missing)})"
    return GraduationDetail(
        id=key, label=label, status="met" if current >= required else "short",
        current=f"{current}{unit}", required=f"{required}{unit}", shortfall=shortfall, basis=basis,
    )


def _group(key: str, label: str, details: list[GraduationDetail], basis: GraduationBasis) -> GraduationItem:
    short = sum(detail.status == "short" for detail in details)
    return GraduationItem(
        id=key, label=label, basis=basis, details=details,
        status="short" if short else "met", shortfall=f"세부 {short}건 부족" if short else None,
    )


def diagnose(history: CourseHistory) -> GraduationDemoResponse:
    """같은 이수 내역에는 늘 같은 결과를 돌려준다."""
    recognized, replaced = _recognized(history)
    position = _position(history)
    pages = curriculum.PAGES
    applied = GraduationBasis(applied_rule=curriculum.APPLIES_TO)

    # 필수 과목 묶음 셋.
    required_majors = tuple(curriculum.COURSES[code] for module in curriculum.BASIC_MAJOR for code in module.required)
    groups = (
        ("general_basic", "기초교양 필수", curriculum.GENERAL_BASIC, pages["general"]),
        ("general_foundation", "학문기초 필수", curriculum.GENERAL_FOUNDATION, pages["general"]),
        ("major_required", "전공필수", tuple(sorted(required_majors, key=lambda c: (c.year, c.semester, c.code))), pages["basic_major"]),
    )
    sections = []
    for key, label, courses, page in groups:
        rows = [_row(course, recognized, position) for course in courses]
        sections.append(CourseSection(
            id=key, label=label, done=sum(row.status == "done" for row in rows), total=len(rows),
            courses=rows, basis=curriculum.basis(page),
        ))
    required_rows = [row for section in sections for row in section.courses]

    # 학점.
    elective = sum(entry.credits for entry in history.taken if entry.code is None and entry.grade != "F")
    major_codes = [course.code for course in curriculum.MAJOR_COURSES]
    basic_codes = [code for module in curriculum.BASIC_MAJOR for code in (*module.required, *module.elective)]
    basic_credits = _earned(basic_codes, recognized)
    # 기본전공은 40학점과 필수 열 과목을 모두 채워야 한다. 전공 이수요건의 어느 길이든 기본전공과 함께 채워야 한다(403쪽).
    basic_met = basic_credits >= curriculum.BASIC_MAJOR_CREDITS and all(row.status == "done" for row in sections[2].courses)
    major = _earned(major_codes, recognized)
    total = _earned(recognized, recognized) + elective
    requirement = curriculum.basis(pages["requirements"])
    credit_details = [
        _detail("credits_total", "총학점", total, curriculum.GRADUATION_CREDITS, "학점", requirement),
        _detail("general_basic", "기초교양", _earned([c.code for c in curriculum.GENERAL_BASIC], recognized),
                curriculum.GENERAL_BASIC_CREDITS, "학점", requirement),
        _detail("general_foundation", "학문기초", _earned([c.code for c in curriculum.GENERAL_FOUNDATION], recognized),
                curriculum.GENERAL_FOUNDATION_CREDITS, "학점", requirement),
        _detail("general_elective", "교양선택", elective, curriculum.GENERAL_ELECTIVE_CREDITS, "학점", requirement),
        _detail("basic_major", "기본전공", basic_credits, curriculum.BASIC_MAJOR_CREDITS, "학점", requirement),
    ]
    course_details = [
        _detail(
            f"{section.id}_courses", f"{section.label} 과목", section.done, section.total, "과목", section.basis,
            missing=[f"{row.name}({row.code})" for row in section.courses if row.status != "done"],
        )
        for section in sections
    ]

    # 전공 이수요건을 채우는 길. 기본전공과 함께 셋 가운데 하나를 채우면 된다.
    paths = [MajorPath(
        id="total_major", label=f"총 전공 {TOTAL_MAJOR_CREDITS}학점",
        status="met" if major >= TOTAL_MAJOR_CREDITS else "short",
        credits_earned=major, credits_required=TOTAL_MAJOR_CREDITS, courses=[], basis=requirement,
    )]
    for track in curriculum.TRACKS.values():
        rows = [_row(curriculum.COURSES[code], recognized, position, optional=True) for code in track.choice]
        choice_done = sum(row.status == "done" for row in rows)
        earned = _earned((*track.choice, *track.elective), recognized)
        paths.append(MajorPath(
            id=track.id, label=track.label,
            status="met" if earned >= track.credits and choice_done >= track.choice_courses else "short",
            credits_earned=earned, credits_required=track.credits,
            choice_done=choice_done, choice_required=track.choice_courses, courses=rows,
            basis=curriculum.basis(pages["tracks"]),
        ))
    path_details = []
    for path in paths:
        detail = _detail(path.id, path.label, path.credits_earned, path.credits_required, "학점", path.basis)
        if path.choice_required is not None:
            lacking = path.choice_required - path.choice_done
            note = f"선택필수 {path.choice_done}/{path.choice_required}과목"
            detail = detail.model_copy(update={
                "status": path.status,
                "shortfall": ", ".join(filter(None, [detail.shortfall, f"선택필수 {lacking}과목 부족" if lacking > 0 else None])) or None,
                "reason": note,
            })
        path_details.append(detail)
    any_path = any(path.status == "met" for path in paths)
    path_shortfall = None
    if not any_path:
        path_shortfall = "세 가지 가운데 하나를 채워야 합니다."
    elif not basic_met:
        path_shortfall = "기본전공(40학점, 필수 10과목)을 함께 채워야 합니다."
    path_group = GraduationItem(
        id="major_paths", label="전공 이수요건(기본전공과 함께 하나)", basis=requirement, details=path_details,
        status="met" if any_path and basic_met else "short", shortfall=path_shortfall,
    )
    other = GraduationDetail(
        id="thesis_extracurricular", label="졸업논문·비교과", status="needs_check", reason=OTHER_REASON, basis=applied,
    )

    # 학기별 이수 내역.
    terms = []
    for term in sorted({entry.term for entry in history.taken}):
        rows = [
            TermCourse(
                code=entry.code, name=curriculum.COURSES[entry.code].name if entry.code else ELECTIVE_NAME,
                credits=_credits(entry), grade=entry.grade, replaced=index in replaced,
            )
            for index, entry in enumerate(history.taken) if entry.term == term
        ]
        terms.append(TermRecord(
            label=_term_label(term),
            credits_earned=sum(row.credits for row in rows if row.grade != "F" and not row.replaced),
            courses=rows,
        ))

    counted = [entry for index, entry in enumerate(history.taken) if index not in replaced]
    weight = sum(_credits(entry) for entry in counted)
    gpa = None if not weight else str(
        (sum(GRADE_POINTS[entry.grade] * _credits(entry) for entry in counted) / weight).quantize(Decimal("0.01"), ROUND_HALF_UP)
    )
    last = max((entry.term for entry in history.taken), default=None)
    next_term = None if last is None else ((last[0], 2) if last[1] == 1 else (last[0] + 1, 1))
    summary = CourseSummary(
        standing="이수 내역 없음" if last is None else f"{position[0]}학년 {position[1]}학기까지 이수",
        next_term="" if next_term is None else _term_label(next_term),
        earned_credits=total, required_credits=curriculum.GRADUATION_CREDITS, gpa=gpa,
        behind=sum(row.status == "behind" for row in required_rows),
        retake=sum(row.status == "retake" for row in required_rows),
    )
    return GraduationDemoResponse(
        profile=GraduationProfile(
            id=history.student_id, label=history.label, department=history.department,
            admission_year=history.admission_year, admission_type=history.admission_type,
            track=history.track, is_fictional=True,
        ),
        items=[
            _group("total_credits", "학점", credit_details, requirement),
            _group("course_requirements", "필수 과목", course_details, applied),
            path_group,
            GraduationItem(id="other", label="그 밖의 요건", status="needs_check", reason=OTHER_REASON, basis=applied, details=[other]),
        ],
        courses=CourseDiagnosis(summary=summary, sections=sections, paths=paths, terms=terms),
    )


def _term(year: int, semester: int, *rows: tuple) -> tuple[Taken, ...]:
    """한 학기의 기록. ("GA3006", "B+")는 교육과정표의 과목, (3, "A0")는 교양선택 3학점이다."""
    return tuple(
        Taken((year, semester), None, grade, credits=first) if isinstance(first, int) else Taken((year, semester), first, grade)
        for first, grade in rows
    )


# 가상 학생 셋. 모두 2025학년도에 입학해 2026학년도 2학기까지 네 학기를 마쳤다. 실제 학생의 기록이 아니다.
D05 = CourseHistory("demo-d05", "가상 학생 D05", 2025, (
    *_term(2025, 1, ("LA0299", "A0"), ("LA0366", "B+"), ("LA0500", "A0"), ("LA0514", "B+"), (3, "A0"), (3, "B+")),
    *_term(2025, 2, ("LA0365", "B+"), ("LA0515", "A0"), ("LA0513", "B0"), ("GA3001", "A0"), ("GA3044", "A+"), ("GA3002", "A0")),
    *_term(2026, 1, ("GA3005", "A0"), ("GA3006", "B+"), ("GA3010", "A0"), ("GA3007", "B+"), ("GA3008", "A0"), (3, "B+")),
    *_term(2026, 2, ("GA3011", "A0"), ("GA3012", "B+"), ("GA3015", "B0"), ("GA3013", "A0"), ("GA3017", "B+"), (3, "A0")),
))
# 확률및통계는 재수강으로 F를 지웠고, 자료구조는 F로 남아 다시 들어야 한다.
D06 = CourseHistory("demo-d06", "가상 학생 D06", 2025, (
    *_term(2025, 1, ("LA0299", "B0"), ("LA0366", "C+"), ("LA0500", "C0"), ("LA0514", "D+"), (3, "B0"), (3, "C+")),
    *_term(2025, 2, ("LA0365", "C+"), ("LA0515", "F"), ("LA0513", "C0"), ("GA3001", "C+"), ("GA3044", "B0"), ("GA3002", "B0")),
    *_term(2026, 1, ("GA3005", "C+"), ("GA3006", "F"), ("GA3010", "C0"), ("GA3008", "B0"), ("LA0515", "C+"), (3, "B0")),
    *_term(2026, 2, ("GA3011", "C+"), ("GA3012", "C0"), ("GA3015", "D+"), ("GA3016", "B0"), ("GA3018", "C+"), (3, "B+")),
))
# 성적은 좋지만 편성 학기에 듣지 않은 필수 과목이 여럿 남았다.
D07 = CourseHistory("demo-d07", "가상 학생 D07", 2025, (
    *_term(2025, 1, ("LA0299", "A0"), ("LA0500", "B+"), (3, "A0"), (3, "A0"), (2, "B+")),
    *_term(2025, 2, ("LA0365", "B+"), ("LA0515", "B0"), ("GA3001", "B+"), ("GA3002", "A0"), ("GA3003", "A0"), ("GA3004", "A0")),
    *_term(2026, 1, ("GA3005", "B+"), ("GA3006", "A0"), ("GA3007", "A0"), ("GA3008", "A0"), ("GA3009", "B+"), ("LA0514", "B0")),
    *_term(2026, 2, ("GA3011", "B+"), ("GA3017", "A0"), ("GA3018", "A0"), ("GA3013", "B+"), ("GA3014", "A0"), (3, "A0")),
))
COURSE_HISTORIES: tuple[CourseHistory, ...] = (D05, D06, D07)
COURSE_SCENARIOS = {
    "demo-d05": "2학년 · 계획대로",
    "demo-d06": "2학년 · 재수강 필요",
    "demo-d07": "2학년 · 필수 밀림",
}

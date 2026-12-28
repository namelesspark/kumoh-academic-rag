"""과목별 가상 이수 내역을 교육과정표와 견주어 졸업까지 남은 것을 과목 단위로 보여 준다.

학점 합계만 견주는 graduation_rules.py와 달리 여기서는 「어느 과목이 남았는지」를 답한다. 장보기 목록에서 산 것을 하나씩
지워 가는 것과 같다. 목록(교육과정표)은 curriculum_ce.py에 있고, 여기서는 지우는 일만 한다.

재수강은 같은 과목의 가장 늦은 학기 성적 하나만 인정한다. 마지막 성적이 F면 앞선 합격도 취소된 것으로 본다(graduation_rules.py와 같은 규칙).
평점평균은 인정한 성적만으로 계산하고 소수 둘째 자리까지 반올림한다. 졸업논문·비교과처럼 교육과정표에 없는 요건은 판정하지 않는다.
"""

import re
from collections.abc import Callable, Iterable, Sequence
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
from app.services import elective_courses as electives
from app.services.curriculum_ce import Course
from app.services.localize import Lang, Phrasebook, amount, course_ref, pick, shortfall as short_text, with_list


# 성적 등급의 평점(4.5 만점). 학칙 제56조의 값이다(2026-12-22에 실제 사이트가 보여 준 근거 조문과 아홉 등급을 대조했다).
GRADE_POINTS = {
    "A+": Decimal("4.5"), "A0": Decimal("4.0"), "B+": Decimal("3.5"), "B0": Decimal("3.0"),
    "C+": Decimal("2.5"), "C0": Decimal("2.0"), "D+": Decimal("1.5"), "D0": Decimal("1.0"), "F": Decimal("0"),
}
ELECTIVE_NAME = "교양선택"
TOTAL_MAJOR_CREDITS = 70
OTHER_REASON = "졸업논문과 비교과는 이 표에서 판정하지 않습니다. 비교과 점수는 학적 정보에서 따로 셉니다."

# 화면 언어가 영어·중국어일 때 쓰는 이름과 문장(#116). 한국어 원문이 열쇠이고, 모두 팀이 옮긴 글이다. 힌디어는 hindi.py에 있다.
# 과목 이름은 curriculum_ce.py의 COURSE_NAMES에, 심화전공 이름은 TRACK_NAMES에 있다.
WORDS = Phrasebook({
    ELECTIVE_NAME: ("General education elective", "通识选修"),
    OTHER_REASON: (
        "This table does not check the graduation thesis or extracurricular requirements. "
        "Extracurricular mileage is counted separately in the student record.",
        "本表不判定毕业论文和非学科活动。非学科里程在学籍信息中另行计算。",
    ),
    "학점": ("Credits", "学分"),
    "필수 과목": ("Required courses", "必修课程"),
    "그 밖의 요건": ("Other requirements", "其他要求"),
    "기초교양 필수": ("Required basic general education", "基础通识必修"),
    "학문기초 필수": ("Required academic foundations", "学科基础必修"),
    "전공필수": ("Required major", "专业必修"),
    "총학점": ("Total credits", "总学分"),
    "기초교양": ("Basic general education", "基础通识"),
    "학문기초": ("Academic foundations", "学科基础"),
    "교양선택": ("General education electives", "通识选修"),
    "기본전공": ("Core major", "基本专业"),
    "전공 이수요건(기본전공과 함께 하나)": ("Major requirement (one of these, plus the core major)", "专业修读要求（基本专业之外再满足一项）"),
    "세 가지 가운데 하나를 채워야 합니다.": ("One of the three must be met.", "三项中须满足一项。"),
    "기본전공(40학점, 필수 10과목)을 함께 채워야 합니다.": (
        "The core major (40 credits, 10 required courses) must also be met.", "还须同时满足基本专业（40学分，10门必修课）。",
    ),
    "졸업논문·비교과": ("Graduation thesis and extracurricular", "毕业论文与非学科活动"),
    "이수 내역 없음": ("No courses taken yet", "暂无修读记录"),
    "컴퓨터공학전공": ("Computer Engineering", "计算机工程专业"),
    "일반 신입학": ("Regular freshman admission", "普通新生入学"),
    "주전공 단일": ("Single major", "单一主修"),
    # 가상 학생의 이수 상황(로그인 화면의 시연 계정 설명과 같은 말이다).
    "2학년 · 계획대로": ("Year 2 · on track", "大二 · 按计划"),
    "2학년 · 재수강 필요": ("Year 2 · retake", "大二 · 需重修"),
    "2학년 · 필수 밀림": ("Year 2 · behind", "大二 · 必修滞后"),
    "2학년 · 학사경고": ("Year 2 · warning", "大二 · 学业警告"),
})


def student_label(label: str, lang: Lang) -> str:
    """가상 학생 이름표. 「가상 학생 D07」 꼴만 옮기고, 다른 꼴은 그대로 둔다."""
    match = re.fullmatch(r"가상 학생 (\S+)", label)
    if lang == "ko" or match is None:
        return label
    return pick(lang, label, f"Fictional student {match[1]}", f"虚拟学生 {match[1]}", f"काल्पनिक छात्र {match[1]}")


@dataclass(frozen=True)
class Taken:
    """한 학기에 들은 한 과목. 교육과정표에 없는 교양선택은 code 없이 학점만 적는다.

    elective는 교양선택으로 들은 과목의 코드(elective_courses.py)다. 화면에 이름을 적는 데만 쓰고 판정에는 쓰지 않는다.
    """

    term: tuple[int, int]  # (연도, 학기)
    code: str | None
    grade: str
    credits: int | None = None
    elective: str | None = None


@dataclass(frozen=True)
class CourseHistory:
    student_id: str
    label: str
    admission_year: int
    taken: tuple[Taken, ...]
    department: str = "컴퓨터공학전공"
    admission_type: str = "일반 신입학"
    track: str = "주전공 단일"


def term_label(term: tuple[int, int], lang: Lang = "ko") -> str:
    year, semester = term
    return pick(
        lang, f"{year}학년도 {semester}학기", f"Academic year {year}, semester {semester}", f"{year}学年 第{semester}学期",
        f"शैक्षणिक वर्ष {year}, सेमेस्टर {semester}",
    )


def term_after(term: tuple[int, int]) -> tuple[int, int]:
    """다음 정규학기. 계절수업은 세지 않는다."""
    year, semester = term
    return (year, 2) if semester == 1 else (year + 1, 1)


def planned_label(year: int, semester: int, lang: Lang) -> str:
    return pick(
        lang, f"{year}학년 {semester}학기", f"Year {year}, semester {semester}", f"{year}年级 第{semester}学期", f"वर्ष {year}, सेमेस्टर {semester}",
    )


def _name(code: str, lang: Lang) -> str:
    return curriculum.course_name(code, lang)


def _taken_name(entry: Taken, lang: Lang) -> str:
    """이수 내역에 적는 과목 이름. 어떤 과목인지 적지 않은 교양선택은 구분만 적는다."""
    if entry.code:
        return _name(entry.code, lang)
    return electives.course_name(entry.elective, lang) if entry.elective else WORDS(ELECTIVE_NAME, lang)


def _credits(entry: Taken) -> int:
    return curriculum.COURSES[entry.code].credits if entry.code else entry.credits


def recognize(entries: Sequence, key: Callable[[object], str | None]) -> tuple[dict[str, int], set[int]]:
    """과목마다 인정하는 기록의 자리(순번)와, 재수강으로 취소된 기록의 자리.

    key는 같은 과목이면 같은 값을 돌려주는 함수다. None을 돌려준 기록은 재수강을 따지지 않고 그대로 인정한다.
    """
    latest: dict[str, int] = {}
    replaced: set[int] = set()
    for index, entry in enumerate(entries):
        course = key(entry)
        if course is None:
            continue
        previous = latest.get(course)
        # 같은 학기에 기록이 여러 개면 뒤에 적힌 기록을 쓴다.
        if previous is None or entry.term >= entries[previous].term:
            if previous is not None:
                replaced.add(previous)
            latest[course] = index
        else:
            replaced.add(index)
    return latest, replaced


def grade_average(graded: Iterable[tuple[str, int]]) -> Decimal | None:
    """(성적, 학점)들의 평점평균. 신청 학점에 평점을 곱한 합을 신청 학점의 합으로 나눈다(학칙 제56조). 반올림하지 않은 값이다."""
    graded = tuple(graded)
    weight = sum(credits for _, credits in graded)
    return sum(GRADE_POINTS[grade] * credits for grade, credits in graded) / weight if weight else None


def average_text(average: Decimal | None) -> str | None:
    """화면에 보이는 평점평균. 소수 둘째 자리까지 반올림한다."""
    return None if average is None else str(average.quantize(Decimal("0.01"), ROUND_HALF_UP))


def _recognized(history: CourseHistory) -> tuple[dict[str, Taken], set[int]]:
    """과목마다 인정하는 성적 하나와, 재수강으로 취소된 기록의 자리(taken의 순번)."""
    latest, replaced = recognize(history.taken, lambda entry: entry.code)
    return {code: history.taken[index] for code, index in latest.items()}, replaced


def position_after(terms: int) -> tuple[int, int]:
    """마친 학기 수로 본 지금 자리 (학년, 학기). 한 학기도 마치지 않았으면 (0, 0)."""
    return ((terms + 1) // 2, 2 - terms % 2) if terms else (0, 0)


def standing_label(position: tuple[int, int], lang: Lang) -> str:
    """마친 자리를 적은 글. 예: 2학년 2학기까지 이수."""
    year, semester = position
    return pick(
        lang, f"{year}학년 {semester}학기까지 이수",
        f"Completed through year {year}, semester {semester}", f"已修完{year}年级 第{semester}学期",
        f"वर्ष {year}, सेमेस्टर {semester} तक पूरा",
    )


def _position(history: CourseHistory) -> tuple[int, int]:
    return position_after(len({entry.term for entry in history.taken}))


def _row(
    course: Course, recognized: dict[str, Taken], position: tuple[int, int], *, optional: bool = False, lang: Lang = "ko",
) -> CourseRow:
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
        code=course.code, name=_name(course.code, lang), credits=course.credits,
        planned=planned_label(course.year, course.semester, lang), status=status,
        taken=None if entry is None else term_label(entry.term, lang),
        grade=None if entry is None else entry.grade,
        prerequisite=None if required is None else course_ref(_name(required.code, lang), required.code, lang),
        prerequisite_met=None if required is None else (
            required.code in recognized and recognized[required.code].grade != "F"
        ),
    )


def _earned(codes, recognized: dict[str, Taken]) -> int:
    return sum(
        curriculum.COURSES[code].credits for code in dict.fromkeys(codes)
        if code in recognized and recognized[code].grade != "F"
    )


def _detail(
    key: str, label: str, current: int, required: int, unit: str, basis: GraduationBasis, missing=(), lang: Lang = "ko",
) -> GraduationDetail:
    shortfall = None
    if current < required:
        shortfall = short_text(amount(required - current, unit, lang), lang)
        if missing:
            shortfall = with_list(shortfall, list(missing), lang)
    return GraduationDetail(
        id=key, label=label, status="met" if current >= required else "short",
        current=amount(current, unit, lang), required=amount(required, unit, lang), shortfall=shortfall, basis=basis,
    )


def details_short(count: int, lang: Lang) -> str:
    """묶음 줄의 부족 표시. 세부 항목 몇 건이 모자란지 적는다."""
    return pick(lang, f"세부 {count}건 부족", f"{count} item{'' if count == 1 else 's'} short", f"{count}项未满足", f"{count} {'शर्त' if count == 1 else 'शर्तें'} पूरी नहीं")


def _group(key: str, label: str, details: list[GraduationDetail], basis: GraduationBasis, lang: Lang) -> GraduationItem:
    short = sum(detail.status == "short" for detail in details)
    return GraduationItem(
        id=key, label=WORDS(label, lang), basis=basis, details=details,
        status="short" if short else "met", shortfall=details_short(short, lang) if short else None,
    )


def diagnose(history: CourseHistory, lang: Lang = "ko") -> GraduationDemoResponse:
    """같은 이수 내역에는 늘 같은 결과를 돌려준다. lang은 글의 언어만 바꾸고 판정은 바꾸지 않는다."""
    recognized, replaced = _recognized(history)
    position = _position(history)
    pages = curriculum.PAGES
    applied = GraduationBasis(applied_rule=curriculum.applies_to(lang))

    # 필수 과목 묶음 셋.
    required_majors = tuple(curriculum.COURSES[code] for module in curriculum.BASIC_MAJOR for code in module.required)
    groups = (
        ("general_basic", "기초교양 필수", curriculum.GENERAL_BASIC, pages["general"]),
        ("general_foundation", "학문기초 필수", curriculum.GENERAL_FOUNDATION, pages["general"]),
        ("major_required", "전공필수", tuple(sorted(required_majors, key=lambda c: (c.year, c.semester, c.code))), pages["basic_major"]),
    )
    sections = []
    for key, label, courses, page in groups:
        rows = [_row(course, recognized, position, lang=lang) for course in courses]
        sections.append(CourseSection(
            id=key, label=WORDS(label, lang), done=sum(row.status == "done" for row in rows), total=len(rows),
            courses=rows, basis=curriculum.basis(page, lang),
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
    requirement = curriculum.basis(pages["requirements"], lang)
    credit_details = [
        _detail(key, WORDS(label, lang), earned, minimum, "학점", requirement, lang=lang)
        for key, label, earned, minimum in (
            ("credits_total", "총학점", total, curriculum.GRADUATION_CREDITS),
            ("general_basic", "기초교양", _earned([c.code for c in curriculum.GENERAL_BASIC], recognized),
             curriculum.GENERAL_BASIC_CREDITS),
            ("general_foundation", "학문기초", _earned([c.code for c in curriculum.GENERAL_FOUNDATION], recognized),
             curriculum.GENERAL_FOUNDATION_CREDITS),
            ("general_elective", "교양선택", elective, curriculum.GENERAL_ELECTIVE_CREDITS),
            ("basic_major", "기본전공", basic_credits, curriculum.BASIC_MAJOR_CREDITS),
        )
    ]
    course_details = [
        _detail(
            f"{section.id}_courses",
            pick(lang, f"{section.label} 과목", f"{section.label} courses", f"{section.label}课程", f"{section.label}: कोर्स"),
            section.done, section.total, "과목", section.basis,
            missing=[course_ref(row.name, row.code, lang) for row in section.courses if row.status != "done"], lang=lang,
        )
        for section in sections
    ]

    # 전공 이수요건을 채우는 길. 기본전공과 함께 셋 가운데 하나를 채우면 된다.
    paths = [MajorPath(
        id="total_major",
        label=pick(lang, f"총 전공 {TOTAL_MAJOR_CREDITS}학점", f"{TOTAL_MAJOR_CREDITS} major credits in total",
                   f"专业总学分{TOTAL_MAJOR_CREDITS}", f"मेजर के कुल {TOTAL_MAJOR_CREDITS} क्रेडिट"),
        status="met" if major >= TOTAL_MAJOR_CREDITS else "short",
        credits_earned=major, credits_required=TOTAL_MAJOR_CREDITS, courses=[], basis=requirement,
    )]
    for track in curriculum.TRACKS.values():
        rows = [_row(curriculum.COURSES[code], recognized, position, optional=True, lang=lang) for code in track.choice]
        choice_done = sum(row.status == "done" for row in rows)
        earned = _earned((*track.choice, *track.elective), recognized)
        paths.append(MajorPath(
            id=track.id, label=curriculum.track_label(track, lang),
            status="met" if earned >= track.credits and choice_done >= track.choice_courses else "short",
            credits_earned=earned, credits_required=track.credits,
            choice_done=choice_done, choice_required=track.choice_courses, courses=rows,
            basis=curriculum.basis(pages["tracks"], lang),
        ))
    path_details = []
    for path in paths:
        detail = _detail(path.id, path.label, path.credits_earned, path.credits_required, "학점", path.basis, lang=lang)
        if path.choice_required is not None:
            lacking = path.choice_required - path.choice_done
            done, need = path.choice_done, path.choice_required
            note = pick(
                lang, f"선택필수 {done}/{need}과목", f"Required electives {done}/{need}", f"限选课 {done}/{need}门",
                f"अनिवार्य ऐच्छिक {done}/{need} कोर्स",
            )
            lack = pick(
                lang, f"선택필수 {lacking}과목 부족",
                f"{lacking} required elective{'' if lacking == 1 else 's'} short", f"限选课还差{lacking}门",
                f"अनिवार्य ऐच्छिक {lacking} कोर्स कम",
            )
            detail = detail.model_copy(update={
                "status": path.status,
                "shortfall": pick(lang, ", ", ", ", "，").join(filter(None, [detail.shortfall, lack if lacking > 0 else None])) or None,
                "reason": note,
            })
        path_details.append(detail)
    any_path = any(path.status == "met" for path in paths)
    path_shortfall = None
    if not any_path:
        path_shortfall = WORDS("세 가지 가운데 하나를 채워야 합니다.", lang)
    elif not basic_met:
        path_shortfall = WORDS("기본전공(40학점, 필수 10과목)을 함께 채워야 합니다.", lang)
    path_group = GraduationItem(
        id="major_paths", label=WORDS("전공 이수요건(기본전공과 함께 하나)", lang), basis=requirement, details=path_details,
        status="met" if any_path and basic_met else "short", shortfall=path_shortfall,
    )
    other = GraduationDetail(
        id="thesis_extracurricular", label=WORDS("졸업논문·비교과", lang), status="needs_check",
        reason=WORDS(OTHER_REASON, lang), basis=applied,
    )

    # 학기별 이수 내역.
    terms = []
    for term in sorted({entry.term for entry in history.taken}):
        rows = [
            TermCourse(
                code=entry.code or entry.elective, name=_taken_name(entry, lang),
                credits=_credits(entry), grade=entry.grade, replaced=index in replaced,
            )
            for index, entry in enumerate(history.taken) if entry.term == term
        ]
        terms.append(TermRecord(
            label=term_label(term, lang),
            credits_earned=sum(row.credits for row in rows if row.grade != "F" and not row.replaced),
            courses=rows,
        ))

    gpa = average_text(grade_average(
        (entry.grade, _credits(entry)) for index, entry in enumerate(history.taken) if index not in replaced
    ))
    last = max((entry.term for entry in history.taken), default=None)
    next_term = None if last is None else term_after(last)
    summary = CourseSummary(
        standing=WORDS("이수 내역 없음", lang) if last is None else standing_label(position, lang),
        next_term="" if next_term is None else term_label(next_term, lang),
        earned_credits=total, required_credits=curriculum.GRADUATION_CREDITS, gpa=gpa,
        behind=sum(row.status == "behind" for row in required_rows),
        retake=sum(row.status == "retake" for row in required_rows),
    )
    return GraduationDemoResponse(
        profile=GraduationProfile(
            id=history.student_id, label=student_label(history.label, lang), department=WORDS(history.department, lang),
            admission_year=history.admission_year, admission_type=WORDS(history.admission_type, lang),
            track=WORDS(history.track, lang), is_fictional=True,
        ),
        items=[
            _group("total_credits", "학점", credit_details, requirement, lang),
            _group("course_requirements", "필수 과목", course_details, applied, lang),
            path_group,
            GraduationItem(
                id="other", label=WORDS("그 밖의 요건", lang), status="needs_check", reason=WORDS(OTHER_REASON, lang),
                basis=applied, details=[other],
            ),
        ],
        courses=CourseDiagnosis(summary=summary, sections=sections, paths=paths, terms=terms),
    )


def _term(year: int, semester: int, *rows: tuple) -> tuple[Taken, ...]:
    """한 학기의 기록. ("GA3006", "B+")는 교육과정표의 과목, ("LA0200", "A0")는 골라 들은 교양선택(elective_courses.py)이다."""
    return tuple(
        Taken((year, semester), None, grade, credits=electives.ELECTIVES[code].credits, elective=code)
        if code in electives.ELECTIVES else Taken((year, semester), code, grade)
        for code, grade in rows
    )


# 가상 학생 넷. 모두 2025학년도에 입학해 2026학년도 2학기까지 네 학기를 마쳤다. 실제 학생의 기록이 아니다.
D05 = CourseHistory("demo-d05", "가상 학생 D05", 2025, (
    *_term(2025, 1, ("LA0299", "A0"), ("LA0366", "B+"), ("LA0500", "A0"), ("LA0514", "B+"), ("LA0200", "A0"), ("LA0370", "B+")),
    *_term(2025, 2, ("LA0365", "B+"), ("LA0515", "A0"), ("LA0513", "B0"), ("GA3001", "A0"), ("GA3044", "A+"), ("GA3002", "A0")),
    *_term(2026, 1, ("GA3005", "A0"), ("GA3006", "B+"), ("GA3010", "A0"), ("GA3007", "B+"), ("GA3008", "A0"), ("LA0371", "B+")),
    *_term(2026, 2, ("GA3011", "A0"), ("GA3012", "B+"), ("GA3015", "B0"), ("GA3013", "A0"), ("GA3017", "B+"), ("LA0204", "A0")),
))
# 확률및통계는 재수강으로 F를 지웠고, 자료구조는 F로 남아 다시 들어야 한다.
D06 = CourseHistory("demo-d06", "가상 학생 D06", 2025, (
    *_term(2025, 1, ("LA0299", "B0"), ("LA0366", "C+"), ("LA0500", "C0"), ("LA0514", "D+"), ("LA0183", "B0"), ("LA0277", "C+")),
    *_term(2025, 2, ("LA0365", "C+"), ("LA0515", "F"), ("LA0513", "C0"), ("GA3001", "C+"), ("GA3044", "B0"), ("GA3002", "B0")),
    *_term(2026, 1, ("GA3005", "C+"), ("GA3006", "F"), ("GA3010", "C0"), ("GA3008", "B0"), ("LA0515", "C+"), ("LA0332", "B0")),
    *_term(2026, 2, ("GA3011", "C+"), ("GA3012", "C0"), ("GA3015", "D+"), ("GA3016", "B0"), ("GA3018", "C+"), ("LA0326", "B+")),
))
# 성적은 좋지만 편성 학기에 듣지 않은 필수 과목이 여럿 남았다.
D07 = CourseHistory("demo-d07", "가상 학생 D07", 2025, (
    *_term(2025, 1, ("LA0299", "A0"), ("LA0500", "B+"), ("LA0275", "A0"), ("LA0322", "A0"), ("LA0425", "B+")),
    *_term(2025, 2, ("LA0365", "B+"), ("LA0515", "B0"), ("GA3001", "B+"), ("GA3002", "A0"), ("GA3003", "A0"), ("GA3004", "A0")),
    *_term(2026, 1, ("GA3005", "B+"), ("GA3006", "A0"), ("GA3007", "A0"), ("GA3008", "A0"), ("GA3009", "B+"), ("LA0514", "B0")),
    *_term(2026, 2, ("GA3011", "B+"), ("GA3017", "A0"), ("GA3018", "A0"), ("GA3013", "B+"), ("GA3014", "A0"), ("LA0289", "A0")),
))
# 3·4번째 학기의 평점평균이 모두 1.50이라 연속 2회 학사경고를 받았다(기준은 1.75 미만, 학칙 제57조). 선형대수학은 재수강으로
# F를 지웠고, 자료구조와 인공지능은 F로 남아 다시 들어야 한다. 학사경고는 student_record.py가 성적에서 계산한다.
D08 = CourseHistory("demo-d08", "가상 학생 D08", 2025, (
    *_term(2025, 1, ("LA0299", "C+"), ("LA0366", "C0"), ("LA0500", "D+"), ("LA0514", "C0"), ("LA0271", "B0"), ("LA0262", "C+")),
    *_term(2025, 2, ("LA0365", "C+"), ("LA0515", "C0"), ("LA0513", "F"), ("GA3001", "C0"), ("GA3044", "C+"), ("GA3002", "C+")),
    *_term(2026, 1, ("GA3005", "D+"), ("GA3006", "F"), ("GA3010", "D0"), ("GA3007", "C0"), ("GA3008", "C+"), ("LA0428", "C0")),
    *_term(2026, 2, ("LA0513", "C0"), ("GA3011", "C0"), ("GA3012", "F"), ("GA3015", "D0"), ("LA0377", "C+")),
))
COURSE_HISTORIES: tuple[CourseHistory, ...] = (D05, D06, D07, D08)
COURSE_SCENARIOS = {
    "demo-d05": "2학년 · 계획대로",
    "demo-d06": "2학년 · 재수강 필요",
    "demo-d07": "2학년 · 필수 밀림",
    "demo-d08": "2학년 · 학사경고",
}

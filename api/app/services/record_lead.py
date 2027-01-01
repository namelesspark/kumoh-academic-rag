"""콕 집어 물은 것에 먼저 답하는 첫 문단. 「몇 퍼센트 왔어?」에는 퍼센트를, 「제일 못 받은 과목은?」에는 그 과목을 먼저 말한다.

주제의 보통 답(record_answer.py)은 그 아래에 그대로 붙는다. 상담 창구에서 물은 것부터 한마디로 답하고 나서 성적표를 펴 보이는 것과 같다.
무엇을 물었는지는 record_asks.py가 읽는다. 숫자는 모두 성적표에서 센 값이고 AI를 부르지 않는다.
"""

from __future__ import annotations

import functools
import math
import re
from collections.abc import Callable, Sequence
from decimal import ROUND_CEILING, Decimal
from typing import TYPE_CHECKING

from app.services import curriculum_ce as curriculum
from app.services.course_diagnosis import GRADE_POINTS, average_text, planned_label, term_label
from app.services.course_words import find_courses
from app.services.localize import amount, course_ref
from app.services.record_asks import added_credits, asks, spread_over, target_gpa, term_load, terms_allowed
from app.services.record_phrases import LABELS
from app.services.record_questions import (
    RecordQuestion, asked_grades, asks_gpa_only, asks_mark, grades_below, names_area, names_both_areas, names_both_majors, names_credits, names_major_parts, names_taken, named_grades, periods, school_year, years_back,
)
from app.services.record_parts import leaves_out
from app.services.record_scope import MAJOR_KINDS, absent, area_kinds, asked_area, average_of, counted as _counted, period, period_label, received, scope, span, within
from app.services.student_record import (
    CAPPED_AFTER, CREDIT_CAP, DISMISSAL_TOTAL, GPA_SCALE, KIND_NAMES, REQUIRED_GPA, STUDY_TERMS, TERM_CREDITS, WARNING_GPA, Attempt, credit_cap, grade_average, same_course, take_first,
)

if TYPE_CHECKING:
    from app.services.record_answer import Desk

MOST_NAMED = 5        # 잘 받은 과목, 못 받은 과목을 한 번에 적는 수
RETAKE_BEST = "A0"    # 재수강으로 받을 수 있는 가장 높은 성적(학사운영 규정 제165조 ⑤)
RETAKABLE = ("F", "D0", "D+", "C0", "C+")
Lead = list  # 문단(str)과 목록(list[Row])


def _scoped(write: Callable[..., Lead]) -> Callable[..., Lead]:
    """물은 범위(3학년, 일반선택 같은 것)의 과목이 하나도 없으면 그 말만 한다. 전체의 값을 물은 범위의 값처럼 내지 않는다."""
    @functools.wraps(write)
    def told(desk: Desk, *rest: bool) -> Lead:
        return [gone] if (gone := absent(desk)) else write(desk, *rest)
    return told


def _credits(desk: Desk, count: int) -> str:
    return amount(count, "학점", desk.lang)


def _floor_percent(earned: int, required: int) -> int:
    """내림이라 다 채우지 않았으면 100이 되지 않는다."""
    return min(100, earned * 100 // required)


# ---------------------------------------------------------------------------
# 학점
# ---------------------------------------------------------------------------


def _percent(desk: Desk) -> Lead:
    focus = desk.question.focus
    if focus == "basic_major":
        from app.services.record_answer import basic_major_percent
        return [desk.say("채운 비율: {list}.", list=told)] if (told := basic_major_percent(desk)) else []
    keys = ("extracurricular",) if desk.question.topic == "extracurricular" else ("major_required",) if desk.question.topic == "required_courses" else ("major", "general") if names_both_areas(desk.message) else (focus,) if focus in ("major", "general") else ()
    if keys:  # 「교양이랑 전공 각각 몇 퍼센트 찼어?」
        axes = [desk.axis(key) for key in keys]
        return [desk.say("채운 비율: {list}.", list=desk.listed(f"{axis.label} {min(_floor_percent(int(axis.earned), int(axis.required)), 100)}%({axis.progress_text})" for axis in axes))] if all(axes) else []
    axis = desk.axis("total_credits")
    return [desk.say("졸업 학점으로 보면 {percent}%를 채웠습니다({progress}).", percent=_floor_percent(int(axis.earned), int(axis.required)), progress=axis.progress_text)]


@_scoped
def _earned(desk: Desk) -> Lead:
    """「지금까지 몇 학점 들었어?」, 「1학년 때 몇 학점 들었어?」, 「지난 학기 몇 학점?」"""
    progress, when = desk.progress, span(desk)
    counts, area = asked_area(desk) or (area_kinds(None), None)
    if when:
        terms, label = when
        tried = [attempt for attempt in progress.attempts if attempt.term in terms and counts(attempt)]
        # 재수강으로 취소된 기록도 그 학기에 들은 것이지만, 이수한 학점으로는 다시 들은 학기에 한 번만 센다.
        taken = sum(attempt.credits for attempt in progress.passed if attempt.term in terms and counts(attempt))
        whole = sum(attempt.credits for attempt in tried)
        return [desk.join(
            desk.say("{term}에 이수한 {label} 학점은 {credits}입니다.", term=label, label=area, credits=_credits(desk, taken)) if area
            else desk.say("{term}에 이수한 학점은 {credits}입니다.", term=label, credits=_credits(desk, taken)),
            desk.say("F를 받은 과목이나 나중에 재수강한 과목까지 세면 {credits}을 들었습니다.", credits=_credits(desk, whole)) if whole != taken else None,
        )]
    def every(counts: Callable[[Attempt], bool]) -> str:
        return _credits(desk, sum(attempt.credits for attempt in progress.passed if counts(attempt)))

    whole = desk.say("지금까지 이수한 학점은 모두 {credits}입니다. F를 받은 과목은 세지 않았습니다.", credits=every(area_kinds(None)))
    if area:
        return [desk.join(whole if "total_too" in asks(desk.message) else None, desk.say("지금까지 이수한 {label} 학점은 {credits}입니다.", label=area, credits=every(counts)))]
    return [whole]


def _credits_by_term(desk: Desk) -> Lead:
    from app.services.record_answer import Row
    progress = desk.progress
    return [
        desk.say("학기마다 이수한 학점은 다음과 같습니다."),
        [Row(_credits(desk, sum(item.credits for item in progress.passed if item.term == term)), term_label(term, desk.lang)) for term in progress.terms],
    ]


def _most_credits(desk: Desk) -> Lead:
    """「한 학기에 제일 많이 들은 게 몇 학점이야?」"""
    loads = {term: sum(attempt.credits for attempt in desk.progress.attempts if attempt.term == term) for term in desk.progress.terms}

    def told(template: str, credits: int) -> str:
        return desk.say(template, credits=_credits(desk, credits), terms=desk.listed(term_label(term, desk.lang) for term, load in loads.items() if load == credits))

    found, most = asks(desk.message), told("한 학기에 가장 많이 들은 것은 {credits}입니다({terms}).", max(loads.values()))
    if "least" not in found:
        return [most]
    least = told("가장 적게 들은 것은 {credits}입니다({terms}).", min(loads.values()))
    return [desk.join(most, least) if "heavy" in found else desk.join(least, most)]


def _besides_named(desk: Desk) -> Lead:
    """「비교과 말고 졸업하려면 뭐 남았어?」 빼 달라고 한 그 요건만 뺀다. 상담을 뺐는데 비교과 마일리지까지 빼면 다 채운 것으로 읽힌다."""
    others = [item for item in desk.record.shortages if item.key not in leaves_out(desk.message)]
    return [desk.say("그 밖에 모자란 요건: {list}.", list=desk.listed(map(desk.named, others))) if others else desk.say("그 밖에 확인한 요건은 모두 채웠습니다.")]


def _each_area(desk: Desk) -> Lead:
    """「전공이랑 교양 각각 몇 학점 들었어?」"""
    passed = desk.progress.passed
    parts = [(desk.axis(area).label, area_kinds(area)) for area in ("major", "general")] + [(LABELS("일반선택", desk.lang), lambda attempt: attempt.kind == "free_elective")]
    return [desk.say("지금까지 이수한 학점: {list}.", list=desk.listed(
        f"{label} {_credits(desk, part)}" for label, kinds in parts if (part := sum(attempt.credits for attempt in passed if kinds(attempt)))))]


def _credit_limit(desk: Desk) -> Lead:
    """「다음 학기에 최대 몇 학점 신청할 수 있어?」 학칙 제53조. 연속 학사경고로 줄어들 수 있으면 그것부터 말한다."""
    usual, limit = desk.say("정규학기에 신청할 수 있는 학점은 최대 {limit}입니다.", limit=_credits(desk, TERM_CREDITS)), credit_cap(desk.progress, desk.lang)
    return [desk.join(limit, usual) if limit else desk.join(usual, desk.say(
        "직전 학기 평점평균이 4.30 이상이거나 직전 학기에 {limit}보다 적게 신청한 경우 등에는 3학점까지 더 신청할 수 있습니다.", limit=_credits(desk, TERM_CREDITS)))]


def _average_load(desk: Desk) -> Lead:
    """「내가 한 학기에 평균 몇 학점씩 들었어?」"""
    total, count = sum(attempt.credits for attempt in desk.progress.passed), len(desk.progress.terms)
    return [desk.say("{semesters} 동안 {total}을 이수해서, 한 학기에 평균 {average}학점입니다.", semesters=amount(count, "학기", desk.lang),
                     total=_credits(desk, total), average=f"{total / count:.1f}".removesuffix(".0"))]


def _attended(desk: Desk) -> Lead:
    terms = desk.progress.terms
    return [desk.say("지금까지 {count}를 다녔습니다({first}부터 {last}까지).", count=amount(len(terms), "학기", desk.lang),
                     first=term_label(terms[0], desk.lang), last=term_label(terms[-1], desk.lang))]


def _missing(desk: Desk) -> int:
    """물은 영역(전체·전공·교양·기본전공)에서 남은 학점."""
    from app.services.record_answer import basic_major_credits
    if desk.question.focus == "basic_major":
        return basic_major_credits(desk)
    axis = desk.axis(desk.question.focus if desk.question.focus in ("major", "general") else "total_credits")
    return max(0, int(axis.required) - int(axis.earned))


def _per_term(desk: Desk) -> Lead:
    """「남은 학점을 두 학기로 나누면 한 학기에 얼마씩이야?」"""
    missing, count = _missing(desk), spread_over(desk.message) or desk.progress.terms_left
    if not missing or not count:
        return []
    each = math.ceil(missing / count)
    return [desk.join(
        desk.say("남은 {missing}을 {semesters}로 나누면 한 학기에 {each}씩입니다.", missing=_credits(desk, missing), semesters=amount(count, "학기", desk.lang), each=_credits(desk, each)),
        desk.say("한 학기에 들을 수 있는 {limit}을 넘어서, 그 안에는 채울 수 없습니다.", limit=_credits(desk, TERM_CREDITS)) if each > TERM_CREDITS
        else credit_cap(desk.progress, desk.lang) if each > CREDIT_CAP else None,
    )]


def _as_courses(desk: Desk) -> Lead:
    missing = _missing(desk)
    return [desk.say("남은 {missing}은 3학점 과목으로 치면 {count}입니다.", missing=_credits(desk, missing), count=desk.counted(math.ceil(missing / 3)))] if missing else []


def _share(desk: Desk) -> Lead:
    """「내 학점에서 전공이 반은 넘어?」"""
    passed = desk.progress.passed
    total = sum(attempt.credits for attempt in passed)
    whole = desk.question.focus not in ("major", "general")
    counted = [(desk.axis(area).label, area_kinds(area)) for area in (("major", "general") if whole else (desk.question.focus,))]
    if whole:
        counted.append((LABELS("일반선택", desk.lang), lambda attempt: attempt.kind == "free_elective"))
    parts = [
        desk.say("{label} {credits}({percent}%)", label=label, credits=_credits(desk, part), percent=part * 100 // total)
        for label, kinds in counted if (part := sum(attempt.credits for attempt in passed if kinds(attempt)))
    ]
    return [desk.say("이수한 {total} 가운데: {list}.", total=_credits(desk, total), list=desk.listed(parts))]


def _plus(desk: Desk) -> Lead:
    more, axis = added_credits(desk.message), desk.axis("total_credits")
    after, required = int(axis.earned) + more, int(axis.required)
    if not axis.short:
        return []  # 이미 다 채웠으면 아래의 보통 답이 그렇게 말한다.
    return [desk.say(
        "{more}을 모두 이수하면 {total}이 되고, 졸업까지 {left}이 남습니다." if after < required else "{more}을 모두 이수하면 {total}이 되어 졸업 학점을 채웁니다.",
        more=_credits(desk, more), total=_credits(desk, after), left=_credits(desk, max(0, required - after)),
    )]


def _excess(desk: Desk) -> Lead:
    key = desk.question.focus if desk.question.focus in ("major", "general") else "total_credits"
    axis, counts = desk.axis(key), area_kinds(desk.question.focus)
    over = sum(attempt.credits for attempt in desk.progress.passed if counts(attempt)) - int(axis.required)
    if over > 0:
        return [desk.say("{label}: 기준 {required}보다 {over} 더 들었습니다.", label=axis.label, required=axis.required_text, over=_credits(desk, over))]
    return [desk.say("{label}: 기준 {required}을 넘겨 들은 학점은 없습니다.", label=axis.label, required=axis.required_text)]


def _pace(desk: Desk) -> Lead:
    """4년에 고르게 나누었을 때보다 빠른지 느린지. 다른 학생의 기록은 보지 않는다."""
    done, axis = len(desk.progress.terms), desk.axis("total_credits")
    peers = desk.say("다른 학생의 기록은 볼 수 없습니다.") if "peers" in asks(desk.message) else None
    if not axis.short or done >= STUDY_TERMS:
        return [peers] if peers else []
    expected, earned = curriculum.GRADUATION_CREDITS * done // STUDY_TERMS, int(axis.earned)
    template = (
        "4년에 고르게 나누면 지금까지 {expected}이고, 실제로는 {earned}이라 {gap} 적습니다." if earned < expected
        else "4년에 고르게 나누면 지금까지 {expected}이고, 실제로는 {earned}이라 {gap} 많습니다." if earned > expected
        else "4년에 고르게 나누면 지금까지 {expected}이고, 실제로도 {earned}입니다."
    )
    return [desk.join(peers, desk.say(template, expected=_credits(desk, expected), earned=_credits(desk, earned), gap=_credits(desk, abs(expected - earned))))]


def _terms_left(desk: Desk) -> Lead:
    """「몇 학기 더 다녀야 해?」, 「제때 졸업할 수 있어?」"""
    axis, lang = desk.axis("total_credits"), desk.lang
    if not axis.short:
        others = desk.besides_credits()
        return [desk.join(desk.say("졸업 학점은 다 채워서 학점 때문에 더 다녀야 할 학기는 없습니다."), others)]
    missing, load = int(axis.required) - int(axis.earned), term_load(desk.message)
    if load is not None and load < TERM_CREDITS:
        count, left = math.ceil(missing / load), desk.progress.terms_left
        return [desk.join(
            desk.say("한 학기에 {load}씩 들으면 남은 {missing}을 채우는 데 {semesters}가 걸립니다.", load=_credits(desk, load), missing=_credits(desk, missing), semesters=amount(count, "학기", lang)),
            desk.say("학점만 보면 4년 안에 졸업할 수 있습니다.") if count <= left else desk.say("4년 안에 졸업하기는 어렵습니다.") if left else None,
        )]
    needed, left = math.ceil(missing / TERM_CREDITS), desk.progress.terms_left
    # 학사경고로 다음 학기에 15학점까지만 들을 수 있을 때. 그래서 한 학기가 더 필요하면 「4년 안에 졸업할 수 있다」고 하지 않는다.
    asked = terms_allowed(desk.message)
    capped = 1 + math.ceil(max(0, missing - CREDIT_CAP) / TERM_CREDITS) if desk.progress.streak >= CAPPED_AFTER else needed
    return [desk.join(
        desk.say("남은 {missing}을 채우려면 적어도 {semesters}를 더 다녀야 합니다(한 학기 최대 {limit}).", missing=_credits(desk, missing),
                 semesters=amount(needed, "학기", lang), limit=_credits(desk, TERM_CREDITS)),
        desk.say("학사경고로 다음 학기가 {cap}으로 제한되면 적어도 {semesters}가 더 필요합니다.", cap=_credits(desk, CREDIT_CAP), semesters=amount(capped, "학기", lang))
        if capped > needed else None,
        desk.say("{semesters} 안에는 남은 학점을 다 채울 수 없습니다." if needed > asked else "학점만 보면 {semesters} 안에 채울 수 있습니다.", semesters=amount(asked, "학기", lang)) if asked
        else desk.say("학점만 보면 4년 안에 졸업할 수 있습니다.") if capped <= left
        else desk.say("4년 안에 졸업하기는 어렵습니다.") if left and needed > left else None,
    )]


# ---------------------------------------------------------------------------
# 졸업 요건
# ---------------------------------------------------------------------------


def _biggest(desk: Desk) -> Lead:
    """얼마나 남았는지를 비율로 견주어 가장 많이 남은 요건."""
    short = [axis for axis in desk.record.axes if axis.short and axis.key != "gpa" and desk.shortage(axis.key) is not None]
    if not short:
        return []
    most = min(short, key=lambda axis: axis.ratio)
    return [*_first_step(desk), desk.say("가장 많이 남은 요건: {label}, {missing} 부족({progress}).", label=most.label, missing=desk.shortage(most.key).missing_text, progress=most.progress_text)]


def _first_step(desk: Desk) -> Lead:
    """「졸업하려면 가장 먼저 뭐부터 해야 해?」 필수 과목은 열리는 학기가 정해져 있어서, 다음 학기에 신청할 것이 있으면 그것부터 말한다."""
    shortage = desk.shortage("major_required") if "first" in asks(desk.message) else None
    first = take_first(shortage.courses, desk.progress, desk.lang) if shortage else None
    return [first] if first else []


def _met(desk: Desk) -> Lead:
    met = [desk.say("{label} {progress}", label=axis.label, progress=axis.progress_text) for axis in desk.record.axes if not axis.short]
    met += [name for name in desk.record.met if all(name != axis.label for axis in desk.record.axes)]
    return [desk.say("이미 채운 요건: {list}.", list=desk.listed(met)) if met else desk.say("아직 다 채운 요건은 없습니다.")]


def _besides_credits(desk: Desk) -> Lead:
    return [desk.besides_credits() or desk.say("학점 말고 모자란 요건은 없습니다.")]


def _both_majors(desk: Desk) -> Lead:
    """「기본전공이랑 심화전공 중 어디가 더 뒤처졌어?」 기본전공을 먼저 적고, 심화전공 답을 잇는다."""
    from app.services.record_answer import basic_major_state
    state = basic_major_state(desk)
    return [desk.join(state, desk.say("기본전공은 어떤 심화전공을 고르든 꼭 채워야 합니다."))] if state else []


def _required_of_year(desk: Desk) -> Lead:
    year, found = school_year(desk.message), asks(desk.message)
    if "not_taken" in found and "required" not in found and desk.asks_major():
        return _not_taken(desk)  # 「2학년 전공 중에 안 들은 거」는 전공선택까지 물은 것이다.
    if desk.axis("major_required") is None:
        return []
    passed = {same_course(attempt.code) for attempt in desk.progress.passed if attempt.code}
    left = [course.code for course in curriculum.MAJOR_COURSES if course.kind == "전필" and course.year == year and course.code not in passed]
    label = desk.say("{year}학년", year=year)
    return [
        desk.say("{term} 전공필수 가운데 남은 과목: {courses}.", term=label, courses=desk.listed(map(desk.course_name, left))) if left
        else desk.say("{term} 전공필수는 모두 이수했습니다.", term=label)
    ]


def _not_taken(desk: Desk) -> Lead:
    """「내가 안 듣고 넘어간 2학년 전공 뭐 있어?」 편성표에 있는 전공 과목 가운데 이수하지 않은 것."""
    year = school_year(desk.message)
    passed = {same_course(attempt.code) for attempt in desk.progress.passed if attempt.code}
    left = [course.code for course in curriculum.MAJOR_COURSES if course.code not in passed and (year is None or course.year == year)]
    names = desk.listed(curriculum.course_name(code, desk.lang) for code in left)
    if year is None:
        return [desk.say("2026학년도 편성표의 전공 과목 가운데 이수하지 않은 과목: {courses}.", courses=names)]
    label = desk.say("{year}학년", year=year)
    return [
        desk.say("2026학년도 편성표의 {term} 전공 과목 가운데 이수하지 않은 과목: {courses}.", term=label, courses=names) if left
        else desk.say("2026학년도 편성표의 {term} 전공 과목은 모두 이수했습니다.", term=label)
    ]


def _required_general(desk: Desk) -> Lead:
    """「교양필수는 다 들은 거지?」"""
    general = desk.shortage("general")
    if general is None or desk.axis("major_required") is None:
        return [desk.credits_of("general")]  # 필수 교양의 목록을 따로 확인하지 못한 입학연도는 학점으로 답한다.
    if not general.courses:
        return [desk.join(desk.say("필수 교양은 모두 이수했습니다."), general.how)]
    return [desk.say("필수 교양 가운데 남은 과목: {courses}.", courses=desk.planned(general.courses))]


def _required_taken(desk: Desk) -> Lead:
    """「내가 이미 들은 전공필수 알려줘」"""
    taken = [item.name(desk.lang) for item in desk.progress.passed if item.kind == "major_required" and item.listed_code]
    return [desk.say("이수한 전공필수 과목: {courses}.", courses=desk.listed(taken))] if taken else []


def _behind(desk: Desk) -> Lead:
    """「밀린 전공필수 있어?」 편성 학기가 지났는데 이수하지 않은(F를 받은 것도) 필수 과목."""
    if desk.axis("major_required") is None:
        return []

    def told(key: str, label: str) -> str | None:
        item = desk.shortage(key)
        late = [course for course in (item.courses if item else []) if course.status in ("behind", "retake")]
        if late:
            return desk.say("편성 학기가 지났는데 아직 이수하지 않은 {label} 과목은 {count}입니다: {courses}.", label=label, count=desk.counted(len(late)), courses=desk.planned(late))
        return desk.say("편성 학기가 지났는데 아직 이수하지 않은 {label} 과목은 없습니다.", label=label) if key == "major_required" else None

    return [desk.join(told("major_required", LABELS("전공필수", desk.lang)), None if desk.asks_major() else told("general", LABELS("필수 교양", desk.lang)))]


# ---------------------------------------------------------------------------
# 성적
# ---------------------------------------------------------------------------


@_scoped
def _extreme(desk: Desk, best: bool) -> Lead:
    """성적이 가장 좋은(나쁜) 과목. 첫 문장에 이름을 대고, 그다음으로 좋은(나쁜) 과목까지 구분과 학기를 붙여 적는다."""
    from app.services.record_answer import Row
    graded, label = received(desk)
    if not graded:
        return []
    lang = desk.lang
    # 같은 성적이면 전공을 먼저, 그다음은 요즘 들은 과목을 먼저 적는다.
    ranked = sorted(graded, key=lambda item: (item.kind not in MAJOR_KINDS, tuple(-value for value in item.term)))
    ranked.sort(key=lambda item: GRADE_POINTS[item.grade], reverse=best)
    top = [item for item in ranked if item.grade == ranked[0].grade]
    names = desk.listed(item.name(lang) for item in top[:MOST_NAMED])
    scope = desk.say("{term} 과목 가운데", term=label) if label else None
    if len(top) > MOST_NAMED:
        template = "성적이 가장 좋은 과목은 {grade}를 받은 {count}이고, 그 가운데 몇 개는 {courses}입니다." if best else "성적이 가장 낮은 과목은 {grade}를 받은 {count}이고, 그 가운데 몇 개는 {courses}입니다."
    else:
        template = "성적이 가장 좋은 과목은 {courses}입니다({grade})." if best else "성적이 가장 낮은 과목은 {courses}입니다({grade})."
    return [
        desk.join(scope, desk.say(template, courses=names, grade=ranked[0].grade, count=amount(len(top), "과목", lang)), _taken_again(desk, top)),
        [
            Row(desk.listed((item.grade, LABELS(KIND_NAMES[item.kind], lang), _credits(desk, item.credits), term_label(item.term, lang))), item.name(lang))
            for item in ranked[:MOST_NAMED]
        ],
    ]


def _taken_again(desk: Desk, attempts: Sequence[Attempt]) -> str | None:
    again = [item.name(desk.lang) for item in attempts if item.replaced]
    return desk.say("이 가운데 다시 이수한 과목: {courses}.", courses=desk.listed(again)) if again else None


def _term_averages(desk: Desk) -> tuple[dict[tuple[int, int], Decimal], str | None]:
    """학기마다의 평점평균과, 전공이나 교양만 물었을 때 그렇게 세었다고 알리는 말. 그 영역의 과목을 듣지 않은 학기는 뺀다."""
    counts, area = asked_area(desk) or (area_kinds(None), None)
    found = {term: average_of(desk, [term], counts) for term in desk.progress.terms}
    return {term: value[0] for term, value in found.items() if value}, desk.say("{label} 과목만 세면", label=area) if area else None


def _extreme_term(desk: Desk, best: bool) -> str:
    shown, _ = _term_averages(desk)
    edge = (max if best else min)(shown.values())
    # 화면에 보이는 두 자리 값이 같은 학기는 모두 적는다.
    return desk.say(
        "평점평균이 가장 높은 학기는 {term}, {gpa}입니다." if best else "평점평균이 가장 낮은 학기는 {term}, {gpa}입니다.",
        term=desk.listed(term_label(term, desk.lang) for term, gpa in shown.items() if gpa == edge), gpa=str(edge),
    )


@_scoped
def _extreme_term_lead(desk: Desk, best: bool) -> Lead:
    """「가장 성적이 좋았던 학기는 언제고, 그때 뭘 들었어?」"""
    shown, counted = _term_averages(desk)
    said = desk.join(counted, _extreme_term(desk, best))
    if "failed" in asks(desk.message):  # 「성적 제일 망한 학기 언제야? 그때 F도 떴었나」
        term = (max if best else min)(shown, key=shown.get)
        return [desk.join(said, *_every_failed(desk, [item for item in desk.progress.attempts if item.term == term and item.grade == "F"], term_label(term, desk.lang)))]
    if not names_taken(desk.message) and (counted or "courses" not in asks(desk.message)):
        return [said]  # 「전공 과목 평점이 제일 높은 학기」의 과목은 이름을 물은 말이 아니다.
    term = (max if best else min)(shown, key=shown.get)
    names = desk.listed(item.name(desk.lang) for item in desk.progress.passed if item.term == term)
    return [desk.join(said, desk.say("{term}에 이수한 과목: {courses}.", term=term_label(term, desk.lang), courses=names))]


def _summary(desk: Desk) -> Lead:
    """「내 상황을 세 줄로 요약해 줘」 평점과 학사경고를 먼저 적는다. 학점과 모자란 요건은 졸업 답이 잇는다."""
    return [desk.join(
        desk.say("전체 평점평균은 {gpa}입니다({scale} 만점).", gpa=average_text(desk.progress.average), scale=GPA_SCALE),
        desk.record.warning.headline,
    )]


def _higher_or_lower(desk: Desk, later: str, high: Decimal, earlier: str, low: Decimal) -> str:
    """「2학년 2학기 평점평균은 3.50이고, 2학년 1학기 3.34보다 0.16 높습니다.」"""
    return desk.say(
        "{later} 평점평균은 {gpa}이고, {earlier} {before}보다 {gap} 높습니다." if high > low else "{later} 평점평균은 {gpa}이고, {earlier} {before}보다 {gap} 낮습니다." if high < low
        else "{later} 평점평균은 {gpa}이고, {earlier}에도 같았습니다.",
        later=later, earlier=earlier, gpa=str(high), before=str(low), gap=str(abs(high - low)),
    )


@_scoped
def _trend(desk: Desk) -> Lead:
    lang, (shown, counted) = desk.lang, _term_averages(desk)
    if len(shown) < 2:
        return _area_average(desk)
    away = desk.say("휴학한 기간은 이 기록에 없어서 학기 순서대로 견줍니다.") if "away" in asks(desk.message) else None
    terms, values = list(shown), list(shown.values())
    change = values[-1] - values[-2]
    if desk.question.focus == "latest":  # 「저번 학기랑 그 전 학기 평점 알려 줘. 오른 거야?」
        return [desk.join(counted, _higher_or_lower(desk, term_label(terms[-1], lang), values[-1], term_label(terms[-2], lang), values[-2]))]
    # 전공만 세면 그 과목을 듣지 않은 학기가 빠지므로 「마지막 학기」라고 하지 않고 학기 이름을 댄다.
    last = _higher_or_lower(desk, term_label(terms[-1], lang), values[-1], term_label(terms[-2], lang), values[-2]) if counted else desk.say(
        "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기보다 {gap} 높습니다." if change > 0
        else "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기보다 {gap} 낮습니다." if change < 0 else "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기와 같습니다.",
        gpa=str(values[-1]), gap=str(abs(change)),
    )
    drops = [(values[index] - values[index - 1], index) for index in range(1, len(values))]
    fall, where = min(drops)
    return [desk.join(
        away, counted, last, _extreme_term(desk, True), _extreme_term(desk, False),
        desk.say("가장 크게 떨어진 학기는 {term}입니다({before} → {after}).", term=term_label(terms[where], lang), before=str(values[where - 1]), after=str(values[where]))
        if fall < 0 else desk.say("앞 학기보다 떨어진 학기는 없습니다."),
    )]


def _compare_periods(desk: Desk) -> Lead:
    """「2학년 2학기 평점이 1학기보다 떨어졌어?」, 「1학년 때보다 2학년 때 나아졌어?」 나중 것을 앞의 것과 견준다."""
    asked = sorted(set(periods(desk.message)), key=lambda item: (item[0], item[1] or 0))
    if len(asked) < 2:
        return _compare_with_now(desk)
    counts, area = asked_area(desk) or (area_kinds(None), None)
    found = [(period_label(desk, *item), average_of(desk, terms[0], counts) if (terms := period(desk, *item)) else None) for item in (asked[0], asked[-1])]
    if all(value for _, value in found):
        (earlier, low), (later, high) = found
        return [desk.join(desk.say("{label} 과목만 세면", label=area) if area else None, _higher_or_lower(desk, later, high[0], earlier, low[0]))]
    # 한쪽이 기록에 없으면 견주지 못한다고 밝히고, 있는 쪽의 값만 적는다.
    return [desk.join(*(
        desk.say("{label} 과목은 이 기록에 없습니다.", label=desk.join(label, area)) if not value and area else desk.say("{term}에 들은 과목이 이 기록에 없습니다.", term=label) if not value
        else desk.say("{label} 과목만 세면 평점평균은 {gpa}입니다({credits}).", label=desk.join(label, area), gpa=str(value[0]), credits=_credits(desk, value[1])) if area
        else desk.say("{term} 평점평균은 {gpa}입니다.", term=label, gpa=str(value[0]))
        for label, value in sorted(found, key=lambda item: item[1] is not None)
    ))]


def _compare_with_now(desk: Desk) -> Lead:
    """「1학년 때랑 지금이랑 평점 비교해 줘」 지금은 기록의 마지막 학기다."""
    asked, (shown, counted) = span(desk), _term_averages(desk)
    before = average_of(desk, asked[0], (asked_area(desk) or (area_kinds(None), None))[0]) if asked else None
    if not before or not shown:
        return []
    last = max(shown)
    return [desk.join(counted, _higher_or_lower(desk, term_label(last, desk.lang), shown[last], asked[1], before[0]))]


def _compare_areas(desk: Desk) -> Lead:
    """「교양 성적이 전공보다 높은 편이야?」"""
    averages = []
    for area in ("major", "general"):
        graded = [(item.grade, item.credits) for item in desk.progress.recognized if area_kinds(area)(item)]
        if not graded:
            return []
        averages.append(desk.say("{label} {gpa}", label=desk.axis(area).label, gpa=average_text(grade_average(graded))))
    return [desk.say("영역별 평점평균: {list}.", list=desk.listed(averages))]


def area_average(desk: Desk) -> str | None:
    """「1학년 전공 과목만 세면 평점평균은 2.81입니다(8학점).」"""
    terms, counts, label = scope(desk)
    found = average_of(desk, terms, counts) if label else None
    if not found:
        return None
    said = dict(label=label, gpa=str(found[0]), credits=_credits(desk, found[1]))
    failed = sum(item.credits for item in _counted(desk, terms) if item.grade == "F" and counts(item))
    # 이수한 학점(26학점)과 평점에 들어간 학점(32학점)이 나란히 나오면 어느 쪽이 맞는지 알 수 없다. 다른 까닭을 함께 적는다.
    return desk.say("{label} 과목만 세면 평점평균은 {gpa}입니다(F를 받은 {failed}까지 {credits}으로 계산).", failed=_credits(desk, failed), **said) if failed \
        else desk.say("{label} 과목만 세면 평점평균은 {gpa}입니다({credits}).", **said)


@_scoped
def _area_average(desk: Desk) -> Lead:
    return [said] if (said := area_average(desk)) else []


@_scoped
def _span_average(desk: Desk) -> Lead:
    """「작년 평점 얼마야?」"""
    terms, when = span(desk)
    found = average_of(desk, terms, area_kinds(None))
    return [desk.say("{term} 평점평균은 {gpa}입니다.", term=when, gpa=str(found[0]))] if found else []


def _compare_courses(desk: Desk) -> Lead:
    """「컴퓨터구조랑 네트워크 둘 중 뭐가 더 높아?」 둘 다 성적이 있을 때만 견준다."""
    codes = find_courses(desk.message)[0]
    graded = [item for item in desk.progress.recognized if same_course(item.listed_code) in codes]
    if len(graded) < 2:
        return []
    best = max(graded, key=lambda item: GRADE_POINTS[item.grade])
    top = [item for item in graded if item.grade == best.grade]
    names = desk.listed(item.name(desk.lang) for item in top)
    return [desk.say("{courses} 성적이 {grade}로 같습니다.", courses=names, grade=best.grade) if len(top) == len(graded)
            else desk.say("성적이 더 높은 과목은 {courses}입니다({grade}).", courses=names, grade=best.grade)]


@_scoped
def _grade_count(desk: Desk) -> Lead:
    """「B0 몇 개야?」의 수. 과목 이름은 아래 문단이 적는다. F는 다시 이수한 것을 가려야 해서 `_failed`가 센다."""
    several = [grades for grades in named_grades(desk.message) if grades != ("F",)]
    grades = asked_grades(desk.message) or grades_below(desk.message)
    if len(several) > 1:
        return [desk.join(*(text for grades in several for text in _one_grade_count(desk, grades)))]  # 「A 몇 개 받았고 B는 몇 개야?」
    return _one_grade_count(desk, several[0] if several and grades == ("F",) else grades)


def _one_grade_count(desk: Desk, grades: tuple[str, ...]) -> Lead:
    if not grades or grades == ("F",):
        return []
    graded, label = received(desk)
    count = sum(item.grade in grades for item in graded)
    name = grades[0][0] if len(grades) == 2 and grades[0][0] == grades[1][0] else desk.listed(grades)
    return [_counted_grade(desk, name, count, label) if count else graded_courses(desk, name, [], label)]


def _counted_grade(desk: Desk, grade: str, count: int, label: str | None) -> str:
    return desk.join(
        desk.say("{term} 과목 가운데", term=label) if label else None,
        desk.say("{grade} 성적을 받은 과목은 모두 {count}입니다.", grade=grade, count=desk.counted(count)),
    )


def _terms_reaching(desk: Desk) -> Lead:
    """「평점 4.0 찍은 학기 있긴 했나」"""
    goal, (shown, counted) = target_gpa(desk.message), _term_averages(desk)
    found = [desk.say("{term} {gpa}", term=term_label(term, desk.lang), gpa=str(gpa)) for term, gpa in shown.items() if gpa >= goal]
    if found:
        return [desk.join(counted, desk.say("평점평균이 {goal} 이상인 학기: {terms}.", goal=str(goal), terms=desk.listed(found)))]
    return [desk.join(counted, desk.say("평점평균이 {goal} 이상인 학기는 없습니다.", goal=str(goal)), _extreme_term(desk, True) if shown else None)]


def _reachable(goal: Decimal, kept: Sequence[Attempt], again: Sequence[Attempt], ahead: int) -> tuple[Decimal, Decimal, bool]:
    """남은 학점에서 받아야 하는 평균, 모두 가장 좋은 성적을 받았을 때의 평점평균, 그래서 목표에 닿는지.

    kept는 그대로 남는 성적이고, again은 남은 학점 안에서 다시 들어야 하는 F다. F는 다시 들으면 취소되고, 재수강은 A0까지만 받는다.
    """
    weight, points = sum(item.credits for item in kept), sum(GRADE_POINTS[item.grade] * item.credits for item in kept)
    retaken = sum(item.credits for item in again)
    best = points + Decimal(GPA_SCALE) * (ahead - retaken) + GRADE_POINTS[RETAKE_BEST] * retaken
    need = ((goal * (weight + ahead) - points) / ahead).quantize(Decimal("0.01"), ROUND_CEILING)
    return need, best / (weight + ahead), best >= goal * (weight + ahead)


@_scoped
def _target_in_area(desk: Desk) -> Lead:
    """「전공 평점 3.8 넘어?」 물은 영역의 과목만 센다."""
    goal, (counts, area) = target_gpa(desk.message), asked_area(desk)
    now = average_of(desk, None, counts)
    if not now:
        return []
    said = desk.say("{label} 과목만 세면 평점평균은 {gpa}입니다({credits}).", label=area, gpa=str(now[0]), credits=_credits(desk, now[1]))
    if now[0] >= goal:
        return [desk.join(said, desk.say("{goal} 이상입니다.", goal=str(goal)))]
    below = desk.say("{goal}에는 못 미칩니다.", goal=str(goal))
    key = "major" if area == LABELS("전공", desk.lang) else "general" if area == desk.axis("general").label else None
    axis = desk.axis(key) if key else None
    if axis is None or not axis.short:
        return [desk.join(said, below)]
    ahead, recognized = int(axis.required) - int(axis.earned), [item for item in desk.progress.recognized if counts(item)]
    need, most, reached = _reachable(goal, *_split_failed(recognized, ahead), ahead)
    left = desk.say("남은 {label} {credits}에서 평균 {need} 이상을 받으면 {goal} 이상이 됩니다." if reached else "남은 {label} {credits}에서 모두 A+를 받아도 {most}입니다.",
                    label=area, credits=_credits(desk, ahead), need=str(need), goal=str(goal), most=average_text(most))
    return [desk.join(said, below, left)]


def _split_failed(recognized: Sequence[Attempt], ahead: int) -> tuple[list[Attempt], list[Attempt]]:
    """그대로 남는 성적과, 꼭 다시 들어야 하는 F(전공필수처럼 다른 과목으로 바꿀 수 없는 과목)를 나눈다."""
    again = [item for item in recognized if item.grade == "F" and item.kind == "major_required"]
    if sum(item.credits for item in again) > ahead:
        again = []
    return [item for item in recognized if item not in again], again


def _target(desk: Desk) -> Lead:
    """「3.5 넘기려면 얼마나 받아야 해?」 남은 졸업 학점에서 받아야 하는 평균을 센다."""
    if asked_area(desk):
        return _target_in_area(desk)
    goal, progress = target_gpa(desk.message), desk.progress
    now = progress.average
    if not asks(desk.message) & {"raise", "overall"} and (when := span(desk)) and (found := average_of(desk, when[0], area_kinds(None))):
        # 「직전 학기 성적이 3.0은 넘어야 된대. 나 저번 학기 넘었어?」에는 그 학기의 평점으로 답한다.
        return [desk.join(desk.say("{term} 평점평균은 {gpa}입니다.", term=when[1], gpa=str(found[0])), desk.say("{goal} 이상입니다." if found[0] >= goal else "{goal}에는 못 미칩니다.", goal=str(goal)))]
    if Decimal(average_text(now)) >= goal:
        return [desk.say("전체 평점평균 {gpa}, 이미 {goal} 이상입니다.", gpa=average_text(now), goal=str(goal))]
    axis = desk.axis("total_credits")
    ahead = int(axis.required) - int(axis.earned) if axis.short else TERM_CREDITS
    basis = (
        desk.say("졸업까지 남은 {credits}을 모두 들었을 때로 계산했습니다.", credits=_credits(desk, ahead)) if axis.short
        else desk.say("졸업 학점은 다 채웠으므로 한 학기({credits})를 더 듣는다고 보고 계산했습니다.", credits=_credits(desk, ahead))
    )
    # 「3.5 넘어?」에는 넘지 않는다는 말부터 한다. 「3.5 넘기려면?」에는 바로 받아야 할 평균을 말한다.
    short = None if "raise" in asks(desk.message) else desk.say("전체 평점평균은 {gpa}이고, {goal}에는 못 미칩니다.", gpa=average_text(now), goal=str(goal))
    kept, again = _split_failed(progress.recognized, ahead)
    need, most, reached = _reachable(goal, kept, again, ahead)
    if again:
        basis = desk.join(basis, desk.say("F를 받은 필수 과목은 그 안에서 다시 듣고 재수강 성적은 {grade}까지로 보았습니다: {courses}.",
                                          courses=desk.listed(item.name(desk.lang) for item in again), grade=RETAKE_BEST))
    if not reached:
        return [desk.join(short, desk.say("지금 {gpa}에서 {goal}까지 올리기는 어렵습니다. 남은 과목에서 모두 A+를 받아도 {most}입니다.", gpa=average_text(now), goal=str(goal), most=average_text(most)), basis)]
    return [desk.join(short, desk.say("지금 {gpa}에서 {goal}까지 올리려면 앞으로 듣는 과목에서 평균 {need} 이상을 받아야 합니다.", gpa=average_text(now), goal=str(goal), need=str(need)), basis)]


def _when_taken(desk: Desk) -> Lead:
    """「운영체제를 내가 몇 학년 때 들었더라?」"""
    codes, progress = find_courses(desk.message)[0], desk.progress
    taken = [attempt for attempt in progress.attempts if same_course(attempt.listed_code) in codes]
    return [desk.join(*(
        desk.say("{course}: {when}에 들었습니다.", course=attempt.name(desk.lang), when=planned_label(
            progress.terms.index(attempt.term) // 2 + 1, progress.terms.index(attempt.term) % 2 + 1, desk.lang,
        )) for attempt in taken
    ))] if taken else []


def _effect(desk: Desk) -> Lead:
    """「자료구조 때문에 평점이 얼마나 깎였어?」 그 과목을 빼고 센 평점평균과 견준다."""
    codes, progress = find_courses(desk.message)[0], desk.progress
    named = [attempt for attempt in progress.recognized if same_course(attempt.listed_code) in codes]
    rest = [(attempt.grade, attempt.credits) for attempt in progress.recognized if attempt not in named]
    if not named or not rest:
        return []
    return [desk.say(
        "{course} 성적을 빼고 계산하면 전체 평점평균은 {after}입니다(지금은 {gpa}).", course=desk.listed(item.name(desk.lang) for item in named),
        after=average_text(grade_average(rest)), gpa=average_text(progress.average),
    )]


@_scoped
def _failed(desk: Desk) -> Lead:
    """「F 뜬 거 있어?」, 「F로 날린 학점이 몇이야?」, 「지금까지 F 몇 번 받았어?」"""
    if "with_d" in asks(desk.message):  # 「D나 F 받은 과목」에는 D도 함께 적는다
        found, label = received(desk)
        low = [course_ref(item.name(desk.lang), item.grade, desk.lang) for item in found if item.grade in ("D+", "D0", "F")]
        return [graded_courses(desk, desk.listed(("D", "F")), low, label)]
    found, label = within(desk, desk.progress.attempts)
    every = [item for item in found if item.grade == "F"]
    if label or every and "how_many" in asks(desk.message) and not names_credits(desk.message) and not desk.asks_left():
        return _every_failed(desk, every, label)
    left = desk.progress.failed
    if all(attempt.grade != "F" for attempt in desk.progress.attempts):
        return [desk.say("F를 받은 기록이 없습니다.")]
    if not left:
        return [desk.say("F로 남은 과목은 없습니다.")]
    return [desk.say("F로 남은 과목은 {courses}이고, 모두 {credits}입니다.", courses=desk.listed(item.name(desk.lang) for item in left), credits=_credits(desk, sum(item.credits for item in left)))]


def _every_failed(desk: Desk, failed: Sequence[Attempt], label: str | None) -> Lead:
    """「1학년 때 F 받은 거 있어?」, 「F 총 몇 번 받았어?」 다시 들어서 취소된 F도 그때 받은 것이라 함께 적는다."""
    return [desk.join(
        _counted_grade(desk, "F", len(failed), label) if failed and "how_many" in asks(desk.message) else None,
        graded_courses(desk, "F", [item.name(desk.lang) for item in failed], label), _taken_again(desk, failed),
    )]


def graded_courses(desk: Desk, grade: str, names: Sequence[str], label: str | None) -> str:
    """「1학년 전공 과목 가운데 B+ 성적을 받은 과목: …」. 범위를 묻지 않았으면 범위를 적지 않는다."""
    if label:
        return desk.say("{label} 과목 가운데 {grade} 성적을 받은 과목: {courses}." if names else "{label} 과목 가운데 {grade} 성적을 받은 과목은 없습니다.",
                        label=label, grade=grade, courses=desk.listed(names))
    return desk.say("{grade} 성적을 받은 과목: {courses}." if names else "{grade} 성적을 받은 과목은 없습니다.", grade=grade, courses=desk.listed(names))


def _retaken(desk: Desk) -> Lead:
    again = [attempt for attempt in desk.progress.attempts if attempt.retake]
    if not again:
        return [desk.say("재수강한 과목은 없습니다.")]
    return [desk.say("재수강한 과목은 {count}입니다: {courses}.", count=desk.counted(len(again)), courses=desk.listed(course_ref(item.name(desk.lang), item.grade, desk.lang) for item in again))]


def _course_gain(desk: Desk) -> Lead:
    """「컴퓨터구조 재수강하면 평점 몇까지 올라가?」 물은 성적(없으면 재수강으로 받을 수 있는 가장 높은 A0)을 받았을 때의 평점평균."""
    codes, progress = find_courses(desk.message)[0], desk.progress
    low = [item for item in progress.recognized if same_course(item.listed_code) in codes and item.grade in RETAKABLE]
    grade = next((grade for grade in asked_grades(desk.message) if GRADE_POINTS[grade] <= GRADE_POINTS[RETAKE_BEST] and all(GRADE_POINTS[grade] > GRADE_POINTS[item.grade] for item in low)), RETAKE_BEST)
    if not low:
        return []
    after = grade_average((grade if item in low else item.grade, item.credits) for item in progress.recognized)
    return [desk.say("{courses} 과목을 다시 들어 {grade}를 받으면 전체 평점평균이 {gpa}에서 {after}까지 오릅니다.", courses=desk.listed(item.name(desk.lang) for item in low),
                     grade=grade, gpa=average_text(progress.average), after=average_text(after))]


def _whole_needed(desk: Desk) -> Lead:
    """「졸업하려면 총 몇 학점 필요해?」, 「졸업하려면 교양은 총 몇 학점이야?」"""
    if desk.question.focus in ("major", "general"):
        axis = desk.axis(desk.question.focus)
        return [desk.say("졸업하려면 {label} {required}을 이수해야 합니다.", label=axis.label, required=_credits(desk, int(axis.required)))]
    return [desk.say("졸업하려면 모두 {required}을 이수해야 합니다.", required=_credits(desk, int(desk.axis("total_credits").required)))]


def _gpa_needed(desk: Desk) -> Lead:
    """「졸업할 때 평점 최소 얼마 넘어야 돼?」"""
    return [desk.say("졸업하려면 전체 평점평균이 {minimum} 이상이어야 합니다.", minimum=str(REQUIRED_GPA))]


def _warning_line(desk: Desk) -> Lead:
    """「평점 몇 점 밑이면 학고야?」"""
    return [desk.say("한 학기 평점평균이 {threshold} 미만이면 학사경고를 받습니다.", threshold=str(WARNING_GPA))]


def _retake_ok(desk: Desk) -> Lead:
    """「B0랑 C+ 받은 과목 재수강 되나요?」 글에 적은 성적마다 되는지부터 말한다."""
    return [desk.join(*(
        desk.say("{grade} 성적을 받은 과목은 재수강할 수 있습니다." if grades[0] in RETAKABLE else "{grade} 성적을 받은 과목은 재수강할 수 없습니다.", grade=grades[0] if len(grades) == 1 else grades[0][0])
        for grades in named_grades(desk.message) or filter(None, [asked_grades(desk.message)])
    ))] if named_grades(desk.message) or asked_grades(desk.message) else []


@_scoped
def _pick_retake(desk: Desk) -> Lead:
    """재수강할 수 있는 과목의 수와, 다시 들었을 때 평점이 가장 많이 오르는 과목."""
    progress, lang = desk.progress, desk.lang
    found, label = within(desk, progress.recognized)
    low, among = [attempt for attempt in found if attempt.grade in RETAKABLE], desk.say("{term} 과목 가운데", term=label) if label else None
    if not low:
        return [desk.join(among, desk.say("재수강할 수 있는 과목(C+ 이하)은 없습니다."))]

    def after(attempt: Attempt) -> Decimal:
        return grade_average((RETAKE_BEST if item is attempt else item.grade, item.credits) for item in progress.recognized)

    best = max(after(attempt) for attempt in low)
    names = [attempt.name(lang) for attempt in low if after(attempt) == best]
    return [desk.join(
        among, desk.say("재수강할 수 있는 과목은 {count}입니다.", count=desk.counted(len(low))),
        desk.say("평점을 가장 많이 올릴 수 있는 과목: {courses}.", courses=desk.listed(names[:MOST_NAMED])),
        desk.say("한 과목을 다시 들어 {grade}를 받으면 전체 평점평균이 {gpa}에서 {after}까지 오릅니다.", grade=RETAKE_BEST, gpa=average_text(progress.average), after=average_text(best)),
    )]


# ---------------------------------------------------------------------------
# 학사경고와 비교과
# ---------------------------------------------------------------------------


def _one_more_warning(desk: Desk) -> Lead:
    count, lang = len(desk.progress.warned), desk.lang
    return [desk.join(
        desk.say("한 번 더 받으면 제적됩니다.") if count + 1 >= DISMISSAL_TOTAL else desk.say("한 번 더 받아도 바로 제적되지는 않습니다."),
        desk.say("학사경고가 통산 {limit}번이면 제적이고, 지금은 {count}번입니다.", limit=DISMISSAL_TOTAL, count=count),
    )]


def _until_dismissal(desk: Desk) -> Lead:
    """「제적까지 몇 번 남았어?」"""
    left = DISMISSAL_TOTAL - len(desk.progress.warned)
    return [desk.say("학사경고를 {left}회 더 받으면 통산 {limit}회가 되어 제적됩니다.", left=left, limit=DISMISSAL_TOTAL)] if left > 0 else []


def _avoid_warning(desk: Desk) -> Lead:
    """「학고 안 맞으려면 몇 점 받아야 해?」"""
    return [desk.say("한 학기 평점평균이 {threshold} 이상이면 그 학기에는 학사경고를 받지 않습니다.", threshold=str(WARNING_GPA))]


def _mileage_per_term(desk: Desk) -> Lead:
    """「비교과 한 학기에 몇 점씩 모아야 해?」"""
    axis, left = desk.axis("extracurricular"), desk.progress.terms_left
    if desk.question.focus is not None or not axis.short or not left:
        return []
    missing = int(axis.required) - int(axis.earned)
    return [desk.say("남은 {semesters} 동안 학기마다 {points}씩 모으면 됩니다.", semesters=amount(left, "학기", desk.lang), points=amount(math.ceil(missing / left), "점", desk.lang))]


def _points(desk: Desk) -> Lead:
    """「나 마일리지 몇 점이야?」, 「작년에 한 활동 점수 들어갔어?」"""
    if desk.question.focus is not None:
        return []
    found = asks(desk.message)
    return [desk.join(
        desk.say("지금까지 기록된 비교과 마일리지는 {points}입니다.", points=amount(int(desk.axis("extracurricular").earned), "점", desk.lang)),
        desk.say("활동마다 몇 점이 반영됐는지는 이 기록에 없으니 BISKIT에서 확인하세요.") if found & {"recorded", "date", "activities"} or years_back(desk.message) is not None else None,
    )]


def _no_major_parts(desk: Desk) -> Lead:
    """기본전공을 나누어 보지 않는 입학연도의 학생이 기본전공 과목을 물었을 때."""
    from app.services.record_answer import basic_major_state, major_parts_note
    return [major_parts_note(desk)] if basic_major_state(desk) is None else []


def _no_dates(desk: Desk) -> Lead:
    return [desk.say("이 기록에는 상담한 날짜가 없고 횟수만 있습니다.")] if desk.question.focus == "counseling" and desk.axis("career") else []


# ---------------------------------------------------------------------------
# 고르기
# ---------------------------------------------------------------------------


_LEFT_OUT = re.compile(r"말고|빼고|제외|\b(?:except|besides|other than)\b|除了|के अलावा", re.IGNORECASE)
_AGAIN = re.compile(r"재수강|다시|재이수|\bre-?tak|\bagain\b|重修|再修|रीटेक|री-टेक|दोबारा|फिर से", re.IGNORECASE)


def turn(question: RecordQuestion, message: str) -> RecordQuestion:
    """콕 집어 물은 것이 다른 주제의 일이면 주제를 바꾼다. 「평균 깎아먹은 과목이 뭐야?」는 들을 과목이 아니라 성적 이야기다."""
    if question.focus == "advice":
        return question
    found, topic, codes = asks(message), question.topic, find_courses(message)[0]
    named = bool(codes)
    if topic == "required_courses" and question.focus is None and len(codes) > 1 and "compare" in found:
        return RecordQuestion("grades")
    if topic == "required_courses" and named and "course_gain" in found:
        return RecordQuestion("grades", "course")
    if topic == "required_courses" and question.focus == "retake" and not named and "how_many" in found and any(grades != ("F",) for grades in named_grades(message)) and not _AGAIN.search(message):
        return RecordQuestion("grades")  # 「A 몇 개 받았고 F는 몇 개야?」
    if topic == "required_courses" and question.focus == "retake" and not named and grades_below(message) and not _AGAIN.search(message) and (
        periods(message) or years_back(message) is not None or "last_term" in found or names_area(message)
    ):
        return RecordQuestion("grades")  # 「1학년 때 C+ 이하 받은 과목」: 다시 들을 과목이 아니라 그때의 성적을 물었다.
    if topic in ("graduation", "credits") and "attended" in found or "summary" in found and not named and question.focus in (None, "advisor"):
        return RecordQuestion("graduation")
    if topic == "extracurricular" and ("met" in found or question.focus is None and "extracurricular" in leaves_out(message)):
        return RecordQuestion("graduation")
    if topic == "credits" and asks_gpa_only(message):
        return RecordQuestion("grades")
    if topic == "credits" and question.focus is None and "excess" in found and names_area(message):
        return RecordQuestion("credits", names_area(message))
    if topic == "credits" and question.focus in ("major", "general") and added_credits(message) is not None and names_area(message) is None:
        return RecordQuestion("credits")
    if topic == "graduation" and question.focus is None and "biggest" in found and names_both_areas(message) or topic == "grades" and not named and "most_credits" in found:
        return RecordQuestion("credits")
    if topic == "required_courses" and question.focus == "retake" and "taken_twice" in found or topic == "grades" and not named and "taken_twice" in found:
        return RecordQuestion("required_courses", "retake")
    if topic == "grades" and not named and "earned" in found and "courses" not in found and names_credits(message) and not asks_mark(message):
        return RecordQuestion("credits", names_area(message))  # 「내가 들은 전공 학점은 몇 학점이야?」
    if topic == "grades" and not named and len(periods(message)) > 1:
        return RecordQuestion("grades")
    studied = topic in ("grades", "credits", "required_courses") and question.focus not in ("retake", "basic_major", "advanced_major")
    if studied and not named and found & {"best", "worst"} and (topic == "grades" or "worst" in found or "biggest" not in found) and "if" not in found:
        if topic == "grades" and question.focus and (question.focus == "taken" or len(question.focus) == 2) and names_taken(message) and "term" not in found:
            return question  # 「2학년 때 들은 전공 뭐 있었지? 거기서 제일 못 본 거는」: 들은 과목도 모두 적는다.
        return RecordQuestion("grades", question.focus if question.focus == "latest" else None)
    if target_gpa(message) and topic in ("credits", "graduation") and "reach" in found:
        return RecordQuestion("grades")
    if topic == "required_courses" and "terms_left" in found and "courses" not in found:
        return RecordQuestion("graduation")
    if topic == "credits" and "besides_credits" in found:
        return RecordQuestion("graduation")
    if topic == "credits" and question.focus in ("major", "general") and names_both_areas(message):
        return RecordQuestion("credits")
    if topic == "credits" and names_both_majors(message):
        return RecordQuestion("credits", "advanced_major")
    return question


def lead(desk: Desk) -> Lead:
    """답의 맨 앞에 놓을 문단들. 콕 집어 물은 것이 없으면 빈 목록이다."""
    found, topic, focus = asks(desk.message), desk.question.topic, desk.question.focus
    named = bool(find_courses(desk.message)[0])
    plans: list[tuple[bool, Callable[[Desk], Lead]]] = []
    if topic in ("graduation", "credits") and focus not in ("thesis", "volunteering"):
        whole = focus is None
        each = topic == "credits" and whole and "took" in found and "share" not in found and names_both_areas(desk.message) and not desk.asks_left()
        plans = [
            ("attended" in found, _attended),
            (topic == "graduation" and "summary" in found and not desk.asks_left(), _summary),
            (topic == "credits" and (whole or focus in ("major", "general")) and "whole_needed" in found, _whole_needed),
            (topic == "credits" and "limit" in found and not found & {"most_credits", "took"}, _credit_limit),
            (each, _each_area),
            (added_credits(desk.message) is not None and whole, _plus),
            (topic == "credits" and "most_credits" in found, _most_credits),
            (topic == "credits" and "share" in found and focus in (None, "major", "general"), _share),
            (topic == "credits" and "average_load" in found and not desk.asks_left(), _average_load),
            (topic == "credits" and "per_term" in found and "average_load" not in found and "most_credits" not in found and (desk.asks_left() or spread_over(desk.message) is not None), _per_term),
            (topic == "credits" and "as_courses" in found and focus != "advanced_major", _as_courses),
            ("besides_credits" in found and topic == "graduation", _besides_credits),
            (topic == "graduation" and bool(leaves_out(desk.message)), _besides_named),
            (bool(found & {"pace", "peers"}) and whole, _pace),
            ("percent" in found and "share" not in found and (whole or topic == "credits" and focus in ("major", "general", "basic_major")), _percent),
            ("credits_by_term" in found and "most_credits" not in found and ("per_term" not in found or "took" in found and not desk.asks_left()), _credits_by_term),
            ("earned" in found and "whole_needed" not in found and not each and topic == "credits" and focus not in ("basic_major", "advanced_major") and not found & {"credits_by_term", "excess", "most_credits", "share", "per_term", "as_courses", "average_load"} and added_credits(desk.message) is None and not desk.asks_left(), _earned),
            ("excess" in found and topic == "credits" and "most_credits" not in found, _excess),
            ("terms_left" in found and not found & {"if", "attended"}, _terms_left),
            ("biggest" in found and topic == "graduation" and "attended" not in found, _biggest),
            ("first" in found and "biggest" not in found and topic == "graduation" and whole, _first_step),
            ("met" in found and topic == "graduation", _met),
            ("not_taken" in found and focus == "major", _not_taken),
            ("failed" in found and "if" not in found, _failed),
            (names_both_majors(desk.message) and focus == "advanced_major", _both_majors),
        ]
    elif topic == "required_courses":
        plans = [
            (focus == "next_term" and "limit" in found, _credit_limit),
            (focus == "next_term" and "lift_gpa" in found, _pick_retake),
            (focus == "retake" and "how_many" in found and bool(grades_below(desk.message)), _grade_count),
            (focus == "retake" and "retake_ok" in found and not named, _retake_ok),
            (focus is None and "percent" in found, _percent),
            (focus is None and "general_required" in found, _required_general),
            (focus is None and "required_taken" in found and not _LEFT_OUT.search(desk.message), _required_taken),
            (focus is None and "behind" in found, _behind),
            ("failed" in found and "taken_twice" in found and all(attempt.grade != "F" for attempt in desk.progress.attempts), _failed),
            (bool(found & {"retaken", "taken_twice"}), _retaken),
            ("failed" in found and focus == "retake" and "if" not in found and "taken_twice" not in found, _failed),
            (focus is None and names_major_parts(desk.message), _no_major_parts),
            (bool(found & {"pick_retake", "course_gain"}) and focus == "retake" and not found & {"failed", "retaken", "taken_twice"} and not grades_below(desk.message), _pick_retake),
            (focus is None and school_year(desk.message) is not None, _required_of_year),
        ]
    elif topic == "grades":
        in_term, goal = "term" in found, target_gpa(desk.message)
        areas = names_both_areas(desk.message) and "taken" != focus
        asked_periods = len(periods(desk.message))
        # 「2학년 1학기 평점 몇이고 2학기는 몇이야」처럼 견주라고 하지 않았어도 두 값을 한 문장에 적는다.
        compared = asked_periods > 1 and bool(found & {"compare", "trend"}) or asked_periods == 2 and "value" in found and not named and target_gpa(desk.message) is None or asked_periods == 1 and "now" in found and "compare" in found
        plans = [
            ("gpa_needed" in found and goal is None and focus is None, _gpa_needed),
            (goal is not None and in_term, _terms_reaching),
            (goal is not None and not in_term and "reach" in found and str(goal) != GPA_SCALE, _target),
            (compared, _compare_periods),
            (areas, _compare_areas),
            ("compare" in found and named, _compare_courses),
            ("how_many" in found and not named, _grade_count),
            (named and "course_gain" in found, _course_gain),
            ("when_taken" in found and named, _when_taken),
            ("effect" in found and named, _effect),
            # 「2학년 때 성적이 확 떨어졌는데 그때 평점이 얼마였어?」에는 그 학년의 평점을 답한다.
            ("trend" in found and not named and not compared and not (len(periods(desk.message)) == 1 and "value" in found), _trend),
            (in_term and goal is None and "trend" not in found and "best" in found, lambda desk: _extreme_term_lead(desk, True)),
            (in_term and goal is None and "trend" not in found and "worst" in found, lambda desk: _extreme_term_lead(desk, False)),
            ("best" in found and "gpa_needed" not in found and not in_term and not named and not areas and not compared and "trend" not in found, lambda desk: _extreme(desk, True)),
            ("worst" in found and "gpa_needed" not in found and not in_term and not named and not areas and not compared and "trend" not in found, lambda desk: _extreme(desk, False)),
            ("not_taken" in found and focus in ("taken", "y1", "y2", "y3", "y4"), _not_taken),
            ("retaken" in found and not named, _retaken),
            ("failed" in found and (not named or "no_f_left" in found) and "if" not in found and not (in_term and found & {"best", "worst"}), _failed),
        ]
    elif topic == "warning":
        plans = [("one_more" in found, _one_more_warning), ("until_dismissal" in found and "one_more" not in found, _until_dismissal), ("avoid_warning" in found and "one_more" not in found, _avoid_warning), ("warning_line" in found and not found & {"avoid_warning", "one_more"}, _warning_line)]
    elif topic == "extracurricular":
        each_term = "per_term" in found and "points" in found
        plans = [
            (each_term, _mileage_per_term), ("percent" in found and focus is None, _percent),
            (bool(found & {"recorded", "points", "activities"}) and not each_term and not ("points" in found and desk.asks_left()), _points), ("date" in found, _no_dates),
        ]
    told: Lead = []
    for wanted, write in plans:
        told.extend(block for block in (write(desk) if wanted else ()) if block not in told)
    return told or _plain_average(desk, named)


def _plain_average(desk: Desk, named: bool) -> Lead:
    """성적을 물으면서 영역이나 작년만 좁혔을 때. 전체 평점평균보다 먼저 그 범위의 평점평균을 말한다."""
    topic, focus, message = desk.question.topic, desk.question.focus, desk.message
    if topic != "grades" or named or focus in ("course", "taken") or asked_grades(message) or grades_below(message) or names_taken(message):
        return []
    return _area_average(desk) if asked_area(desk) else _span_average(desk) if focus is None and span(desk) and "overall" not in asks(message) else []

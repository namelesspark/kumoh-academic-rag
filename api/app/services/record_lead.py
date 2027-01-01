"""콕 집어 물은 것에 먼저 답하는 첫 문단. 「몇 퍼센트 왔어?」에는 퍼센트를, 「제일 못 받은 과목은?」에는 그 과목을 먼저 말한다.

주제의 보통 답(record_answer.py)은 그 아래에 그대로 붙는다. 상담 창구에서 물은 것부터 한마디로 답하고 나서 성적표를 펴 보이는 것과 같다.
무엇을 물었는지는 record_asks.py가 읽는다. 숫자는 모두 성적표에서 센 값이고 AI를 부르지 않는다.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from decimal import ROUND_CEILING, Decimal
from typing import TYPE_CHECKING

from app.services import curriculum_ce as curriculum
from app.services.course_diagnosis import GRADE_POINTS, average_text, planned_label, term_label
from app.services.course_words import find_courses
from app.services.localize import amount, course_ref
from app.services.record_asks import added_credits, asks, grades_below, target_gpa
from app.services.record_phrases import LABELS
from app.services.record_questions import RecordQuestion, names_both_areas, names_both_majors, school_year
from app.services.student_record import (
    DISMISSAL_TOTAL, GPA_SCALE, KIND_NAMES, STUDY_TERMS, TERM_CREDITS, Attempt, grade_average, same_course,
)

if TYPE_CHECKING:
    from app.services.record_answer import Desk

MOST_NAMED = 5        # 잘 받은 과목, 못 받은 과목을 한 번에 적는 수
RETAKE_BEST = "A0"    # 재수강으로 받을 수 있는 가장 높은 성적(학사운영 규정 제165조 ⑤)
RETAKABLE = ("F", "D0", "D+", "C0", "C+")
MAJOR_KINDS = ("major_required", "major_elective")
Lead = list  # 문단(str)과 목록(list[Row])


def _credits(desk: Desk, count: int) -> str:
    return amount(count, "학점", desk.lang)


def _floor_percent(earned: int, required: int) -> int:
    """내림이라 다 채우지 않았으면 100이 되지 않는다."""
    return min(100, earned * 100 // required)


# ---------------------------------------------------------------------------
# 학점
# ---------------------------------------------------------------------------


def _percent(desk: Desk) -> Lead:
    axis = desk.axis("total_credits")
    return [desk.say("졸업 학점으로 보면 {percent}%를 채웠습니다({progress}).", percent=_floor_percent(int(axis.earned), int(axis.required)), progress=axis.progress_text)]


def _area_kinds(area: str | None) -> Callable[[Attempt], bool]:
    if area in ("major", "basic_major", "advanced_major"):
        return lambda attempt: attempt.kind in MAJOR_KINDS
    if area == "general":
        return lambda attempt: attempt.kind not in (*MAJOR_KINDS, "free_elective")
    return lambda attempt: True


def _earned(desk: Desk) -> Lead:
    """「지금까지 몇 학점 들었어?」, 「1학년 때 몇 학점 들었어?」, 「지난 학기 몇 학점?」"""
    progress, year = desk.progress, school_year(desk.message)
    counts = _area_kinds(desk.question.focus)
    if year is None and "last_term" in asks(desk.message):
        last = progress.terms[-1]
        taken = sum(attempt.credits for attempt in progress.passed if attempt.term == last and counts(attempt))
        return [desk.say("{term}에 이수한 학점은 {credits}입니다.", term=term_label(last, desk.lang), credits=_credits(desk, taken))]
    if year is not None and len(progress.terms) > (year - 1) * 2:
        terms = progress.terms[(year - 1) * 2:year * 2]
        taken = sum(attempt.credits for attempt in progress.passed if attempt.term in terms and counts(attempt))
        return [desk.say("{term}에 이수한 학점은 {credits}입니다.", term=desk.say("{year}학년", year=year), credits=_credits(desk, taken))]
    total = sum(attempt.credits for attempt in progress.passed if counts(attempt))
    if desk.question.focus in ("major", "general"):
        label = desk.axis(desk.question.focus).label
        return [desk.say("지금까지 이수한 {label} 학점은 {credits}입니다.", label=label, credits=_credits(desk, total))]
    return [desk.say("지금까지 이수한 학점은 모두 {credits}입니다. F를 받은 과목은 세지 않았습니다.", credits=_credits(desk, total))]


def _credits_by_term(desk: Desk) -> Lead:
    from app.services.record_answer import Row
    progress = desk.progress
    return [
        desk.say("학기마다 이수한 학점은 다음과 같습니다."),
        [Row(_credits(desk, sum(item.credits for item in progress.passed if item.term == term)), term_label(term, desk.lang)) for term in progress.terms],
    ]


def _plus(desk: Desk) -> Lead:
    more, axis = added_credits(desk.message), desk.axis("total_credits")
    after, required = int(axis.earned) + more, int(axis.required)
    return [desk.say(
        "{more}을 모두 이수하면 {total}이 되고, 졸업까지 {left}이 남습니다." if after < required else "{more}을 모두 이수하면 {total}이 되어 졸업 학점을 채웁니다.",
        more=_credits(desk, more), total=_credits(desk, after), left=_credits(desk, max(0, required - after)),
    )]


def _excess(desk: Desk) -> Lead:
    key = desk.question.focus if desk.question.focus in ("major", "general") else "total_credits"
    axis, counts = desk.axis(key), _area_kinds(desk.question.focus)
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
    missing = int(axis.required) - int(axis.earned)
    needed, left = math.ceil(missing / TERM_CREDITS), desk.progress.terms_left
    return [desk.join(
        desk.say("남은 {missing}을 채우려면 적어도 {semesters}를 더 다녀야 합니다(한 학기 최대 {limit}).", missing=_credits(desk, missing),
                 semesters=amount(needed, "학기", lang), limit=_credits(desk, TERM_CREDITS)),
        desk.say("학점만 보면 4년 안에 졸업할 수 있습니다.") if needed <= left
        else desk.say("4년 안에 졸업하기는 어렵습니다.") if left else None,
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
    return [desk.say("가장 많이 남은 요건: {label}, {missing} 부족({progress}).", label=most.label, missing=desk.shortage(most.key).missing_text, progress=most.progress_text)]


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
    year = school_year(desk.message)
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


# ---------------------------------------------------------------------------
# 성적
# ---------------------------------------------------------------------------


def _in_scope(desk: Desk) -> tuple[list[Attempt], str | None]:
    """물은 범위(지난 학기, 2학년, 전공)의 과목과 그 범위를 부르는 말. 전체면 이름이 없다."""
    progress, focus, year = desk.progress, desk.question.focus or "", school_year(desk.message)
    terms, label = progress.terms, None
    if focus == "latest":
        terms, label = progress.terms[-1:], term_label(progress.terms[-1], desk.lang)
    elif year is not None and len(progress.terms) > (year - 1) * 2:
        terms, label = progress.terms[(year - 1) * 2:year * 2], desk.say("{year}학년", year=year)
    graded = [attempt for attempt in progress.recognized if attempt.term in terms and attempt.listed_code]
    if desk.asks_major():
        graded, label = [attempt for attempt in graded if attempt.kind in MAJOR_KINDS], desk.join(label, LABELS("전공", desk.lang))
    return graded, label


def _extreme(desk: Desk, best: bool) -> Lead:
    """성적이 가장 좋은(나쁜) 과목. 첫 문장에 이름을 대고, 그다음으로 좋은(나쁜) 과목까지 구분과 학기를 붙여 적는다."""
    from app.services.record_answer import Row
    graded, label = _in_scope(desk)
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
        desk.join(scope, desk.say(template, courses=names, grade=ranked[0].grade, count=amount(len(top), "과목", lang))),
        [
            Row(desk.listed((item.grade, LABELS(KIND_NAMES[item.kind], lang), _credits(desk, item.credits), term_label(item.term, lang))), item.name(lang))
            for item in ranked[:MOST_NAMED]
        ],
    ]


def _extreme_term(desk: Desk, best: bool) -> str:
    progress = desk.progress
    term = (max if best else min)(progress.terms, key=progress.term_average)
    return desk.say(
        "평점평균이 가장 높은 학기는 {term}, {gpa}입니다." if best else "평점평균이 가장 낮은 학기는 {term}, {gpa}입니다.",
        term=term_label(term, desk.lang), gpa=average_text(progress.term_average(term)),
    )


def _trend(desk: Desk) -> Lead:
    progress, lang = desk.progress, desk.lang
    if len(progress.terms) < 2:
        return []
    values = [Decimal(average_text(progress.term_average(term))) for term in progress.terms]
    change = values[-1] - values[-2]
    last = desk.say(
        "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기보다 {gap} 높습니다." if change > 0
        else "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기보다 {gap} 낮습니다." if change < 0 else "마지막 학기 평점평균은 {gpa}이고, 바로 앞 학기와 같습니다.",
        gpa=str(values[-1]), gap=str(abs(change)),
    )
    drops = [(values[index] - values[index - 1], index) for index in range(1, len(values))]
    fall, where = min(drops)
    return [desk.join(
        last, _extreme_term(desk, True), _extreme_term(desk, False),
        desk.say("가장 크게 떨어진 학기는 {term}입니다({before} → {after}).", term=term_label(progress.terms[where], lang), before=str(values[where - 1]), after=str(values[where]))
        if fall < 0 else desk.say("앞 학기보다 떨어진 학기는 없습니다."),
    )]


def _target(desk: Desk) -> Lead:
    """「3.5 넘기려면 얼마나 받아야 해?」 남은 졸업 학점에서 받아야 하는 평균을 센다."""
    goal, progress = target_gpa(desk.message), desk.progress
    counted = [(attempt.grade, attempt.credits) for attempt in progress.recognized]
    now, weight = progress.average, sum(credits for _, credits in counted)
    if Decimal(average_text(now)) >= goal:
        return [desk.say("전체 평점평균 {gpa}, 이미 {goal} 이상입니다.", gpa=average_text(now), goal=str(goal))]
    axis = desk.axis("total_credits")
    ahead = int(axis.required) - int(axis.earned) if axis.short else TERM_CREDITS
    basis = (
        desk.say("졸업까지 남은 {credits}을 모두 들었을 때로 계산했습니다.", credits=_credits(desk, ahead)) if axis.short
        else desk.say("졸업 학점은 다 채웠으므로 한 학기({credits})를 더 듣는다고 보고 계산했습니다.", credits=_credits(desk, ahead))
    )
    need = ((goal * (weight + ahead) - now * weight) / ahead).quantize(Decimal("0.01"), ROUND_CEILING)
    if need > Decimal(GPA_SCALE):
        most = average_text((now * weight + Decimal(GPA_SCALE) * ahead) / (weight + ahead))
        return [desk.join(desk.say("지금 {gpa}에서 {goal}까지 올리기는 어렵습니다. 남은 과목에서 모두 A+를 받아도 {most}입니다.", gpa=average_text(now), goal=str(goal), most=most), basis)]
    return [desk.join(desk.say("지금 {gpa}에서 {goal}까지 올리려면 앞으로 듣는 과목에서 평균 {need} 이상을 받아야 합니다.", gpa=average_text(now), goal=str(goal), need=str(need)), basis)]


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


def _failed(desk: Desk) -> Lead:
    """「F 뜬 거 있어?」, 「F로 날린 학점이 몇이야?」"""
    if "with_d" in asks(desk.message):  # 「D나 F 받은 과목」에는 D도 함께 적는다
        low = [item for item in desk.progress.recognized if item.listed_code and item.grade in ("D+", "D0", "F")]
        grades = desk.listed(("D", "F"))
        return [
            desk.say("{grade} 성적을 받은 과목: {courses}.", grade=grades, courses=desk.listed(course_ref(item.name(desk.lang), item.grade, desk.lang) for item in low)) if low
            else desk.say("{grade} 성적을 받은 과목은 없습니다.", grade=grades)
        ]
    left = desk.progress.failed
    if not left:
        return [desk.say("F로 남은 과목은 없습니다.")]
    return [desk.say("F로 남은 과목은 {courses}이고, 모두 {credits}입니다.", courses=desk.listed(item.name(desk.lang) for item in left), credits=_credits(desk, sum(item.credits for item in left)))]


def _retaken(desk: Desk) -> Lead:
    again = [attempt for attempt in desk.progress.attempts if attempt.retake]
    if not again:
        return [desk.say("재수강한 과목은 없습니다.")]
    return [desk.say("재수강한 과목은 {count}입니다: {courses}.", count=desk.counted(len(again)), courses=desk.listed(course_ref(item.name(desk.lang), item.grade, desk.lang) for item in again))]


def _pick_retake(desk: Desk) -> Lead:
    """재수강할 수 있는 과목의 수와, 다시 들었을 때 평점이 가장 많이 오르는 과목."""
    progress, lang = desk.progress, desk.lang
    low = [attempt for attempt in progress.recognized if attempt.listed_code and attempt.grade in RETAKABLE]
    if not low:
        return [desk.say("재수강할 수 있는 과목(C+ 이하)은 없습니다.")]

    def after(attempt: Attempt) -> Decimal:
        return grade_average((RETAKE_BEST if item is attempt else item.grade, item.credits) for item in progress.recognized)

    best = max(after(attempt) for attempt in low)
    names = [attempt.name(lang) for attempt in low if after(attempt) == best]
    return [desk.join(
        desk.say("재수강할 수 있는 과목은 {count}입니다.", count=desk.counted(len(low))),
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


def _recorded(desk: Desk) -> Lead:
    if desk.question.focus is not None:
        return []
    return [desk.say("지금까지 기록된 비교과 마일리지는 {points}입니다. 활동마다 반영됐는지는 이 기록에 없으니 BISKIT에서 확인하세요.",
                     points=amount(int(desk.axis("extracurricular").earned), "점", desk.lang))]


def _no_dates(desk: Desk) -> Lead:
    return [desk.say("이 기록에는 상담한 날짜가 없고 횟수만 있습니다.")] if desk.question.focus == "counseling" else []


# ---------------------------------------------------------------------------
# 고르기
# ---------------------------------------------------------------------------


def turn(question: RecordQuestion, message: str) -> RecordQuestion:
    """콕 집어 물은 것이 다른 주제의 일이면 주제를 바꾼다. 「평균 깎아먹은 과목이 뭐야?」는 들을 과목이 아니라 성적 이야기다."""
    found, topic, named = asks(message), question.topic, bool(find_courses(message)[0])
    studied = topic in ("grades", "credits", "required_courses") and question.focus not in ("retake", "basic_major", "advanced_major")
    if studied and not named and found & {"best", "worst"} and (topic == "grades" or "worst" in found or "biggest" not in found) and "if" not in found:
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
        plans = [
            (added_credits(desk.message) is not None and whole, _plus),
            ("besides_credits" in found and topic == "graduation", _besides_credits),
            ("percent" in found and whole, _percent),
            ("credits_by_term" in found, _credits_by_term),
            ("earned" in found and topic == "credits" and focus not in ("basic_major", "advanced_major") and not found & {"credits_by_term", "excess"} and added_credits(desk.message) is None and not desk.asks_left(), _earned),
            ("excess" in found and topic == "credits", _excess),
            ("terms_left" in found and "if" not in found, _terms_left),
            (bool(found & {"pace", "peers"}) and whole and "percent" not in found, _pace),
            ("biggest" in found and topic == "graduation", _biggest),
            ("met" in found and topic == "graduation", _met),
            ("not_taken" in found and focus == "major", _not_taken),
            ("failed" in found and "if" not in found, _failed),
            (names_both_majors(desk.message) and focus == "advanced_major", _both_majors),
        ]
    elif topic == "required_courses":
        plans = [
            ("failed" in found and focus == "retake" and "if" not in found, _failed),
            ("retaken" in found, _retaken),
            ("pick_retake" in found and focus == "retake" and not found & {"failed", "retaken"} and not grades_below(desk.message), _pick_retake),
            (focus is None and school_year(desk.message) is not None, _required_of_year),
        ]
    elif topic == "grades":
        in_term = "term" in found
        plans = [
            (target_gpa(desk.message) is not None and "reach" in found and str(target_gpa(desk.message)) != GPA_SCALE, _target),
            ("when_taken" in found and named, _when_taken),
            ("effect" in found and named, _effect),
            ("trend" in found and not named, _trend),
            (in_term and "trend" not in found and "best" in found, lambda desk: [_extreme_term(desk, True)]),
            (in_term and "trend" not in found and "worst" in found, lambda desk: [_extreme_term(desk, False)]),
            ("best" in found and not in_term and not named and "trend" not in found, lambda desk: _extreme(desk, True)),
            ("worst" in found and not in_term and not named and "trend" not in found, lambda desk: _extreme(desk, False)),
            ("not_taken" in found and focus == "taken", _not_taken),
            ("retaken" in found and not named, _retaken),
            ("failed" in found and not named and "if" not in found, _failed),
        ]
    elif topic == "warning":
        plans = [("one_more" in found, _one_more_warning)]
    elif topic == "extracurricular":
        plans = [("recorded" in found, _recorded), ("date" in found, _no_dates)]
    return [block for wanted, write in plans if wanted for block in write(desk)]

"""질문이 가리키는 범위. 「1학년 때 들은 전공 중에」의 1학년과 전공을 성적표의 학기와 이수구분으로 바꾼다.

장부에서 몇 월 어느 항목을 볼지 먼저 정하고 나서 더하는 것과 같다. 첫 문장을 만드는 record_lead.py와 그 아래를 쓰는 record_answer.py가
같은 범위를 보아야 위아래 숫자가 어긋나지 않는다. 그래서 범위는 이 파일 한곳에서만 정한다.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import TYPE_CHECKING

from app.services.course_diagnosis import average_text, planned_label, term_label
from app.services.record_asks import asks
from app.services.record_phrases import LABELS
from app.services.record_questions import periods, term_of_year, years_back
from app.services.student_record import KIND_NAMES, Attempt, grade_average

if TYPE_CHECKING:
    from app.services.record_answer import Desk

MAJOR_KINDS = ("major_required", "major_elective")
MSC_KINDS = ("msc", "general_foundation")  # 2025학년도 교육과정은 MSC를 학문기초라고 부른다
Terms = list[tuple[int, int]]
Counts = Callable[[Attempt], bool]


def span(desk: Desk) -> tuple[Terms, str] | None:
    """글에 적힌 때(지난 학기, 2학년, 1학년 2학기, 작년)의 학기들과 그때를 부르는 말. 적지 않았거나 기록에 없는 때면 None이다."""
    terms, lang, asked = desk.progress.terms, desk.lang, periods(desk.message)
    if len(asked) == 1:
        return period(desk, *asked[0])
    if "last_term" in asks(desk.message) or desk.question.focus == "latest":
        return terms[-1:], term_label(terms[-1], lang)
    if (back := years_back(desk.message)) is not None:
        year, semester = terms[-1][0] - back, term_of_year(desk.message)
        if chosen := [term for term in terms if term[0] == year and semester in (None, term[1])]:
            return chosen, desk.say("{year}학년도", year=year) if semester is None else term_label(chosen[0], lang)
    return None


def period(desk: Desk, year: int, semester: int | None) -> tuple[Terms, str] | None:
    terms = desk.progress.terms[(year - 1) * 2:year * 2]
    if semester is not None:
        terms = terms[semester - 1:semester]
    return (terms, period_label(desk, year, semester)) if terms else None


def period_label(desk: Desk, year: int, semester: int | None) -> str:
    return desk.say("{year}학년", year=year) if semester is None else planned_label(year, semester, desk.lang)


def area_kinds(area: str | None) -> Counts:
    if area in ("major", "basic_major", "advanced_major"):
        return lambda attempt: attempt.kind in MAJOR_KINDS
    if area == "general":
        return lambda attempt: attempt.kind not in (*MAJOR_KINDS, "free_elective")
    return lambda attempt: True


def asked_area(desk: Desk) -> tuple[Counts, str] | None:
    """전공, 교양, 수학·과학, 일반선택 가운데 하나만 물었으면 그 과목을 고르는 조건과 이름."""
    if desk.asks_free_elective():
        return lambda attempt: attempt.kind == "free_elective", LABELS("일반선택", desk.lang)
    if desk.asks_msc():
        name = next((KIND_NAMES[attempt.kind] for attempt in desk.progress.attempts if attempt.kind in MSC_KINDS), "MSC")
        return lambda attempt: attempt.kind in MSC_KINDS, LABELS(name, desk.lang)
    focus = desk.question.focus
    if focus == "major" or focus != "general" and desk.asks_major():
        return area_kinds("major"), LABELS("전공", desk.lang)
    if focus == "general" or desk.asks_general():
        return area_kinds("general"), desk.axis("general").label
    return None


def scope(desk: Desk) -> tuple[Terms | None, Counts, str | None]:
    """물은 범위의 학기들, 과목을 고르는 조건, 그 범위를 부르는 말(「1학년 전공」). 때를 적지 않았으면 학기가 None이고, 전체면 이름이 없다."""
    terms, when = span(desk) or (None, None)
    counts, area = asked_area(desk) or (area_kinds(None), None)
    return terms, counts, desk.join(when, area) or None


def absent(desk: Desk) -> str | None:
    """물은 때나 영역의 과목이 기록에 하나도 없으면 그렇다고 알리는 문장. 이 말을 빼면 전체의 값이 물은 범위의 값처럼 읽힌다."""
    asked = periods(desk.message)
    if len(asked) == 1 and period(desk, *asked[0]) is None:
        return desk.say("{term}에 들은 과목이 이 기록에 없습니다.", term=period_label(desk, *asked[0]))
    if not asked and (back := years_back(desk.message)) and span(desk) is None:
        return desk.say("{term}에 들은 과목이 이 기록에 없습니다.", term=desk.say("{year}학년도", year=desk.progress.terms[-1][0] - back))
    terms, counts, label = scope(desk)
    if label is None or any((terms is None or item.term in terms) and counts(item) for item in desk.progress.attempts):
        return None
    return desk.say("{label} 과목은 이 기록에 없습니다.", label=label)


def received(desk: Desk) -> tuple[list[Attempt], str | None]:
    """물은 범위에서 받은 성적. 때를 물었으면 나중에 재수강으로 취소된 성적도 그때 받은 것이라 함께 센다."""
    return within(desk, desk.progress.recognized if span(desk) is None else desk.progress.attempts)


def within(desk: Desk, attempts: Iterable[Attempt]) -> tuple[list[Attempt], str | None]:
    """물은 범위에 드는 과목. 이름을 아는 과목만 고른다."""
    terms, counts, label = scope(desk)
    return [item for item in attempts if item.listed_code and (terms is None or item.term in terms) and counts(item)], label


def counted(desk: Desk, terms: Terms | None) -> list[Attempt]:
    """평점에 넣는 과목. F도 들어간다."""
    return desk.progress.recognized if terms is None else [item for item in desk.progress.attempts if item.term in terms]


def average_of(desk: Desk, terms: Terms | None, counts: Counts) -> tuple[Decimal, int] | None:
    """그 범위의 평점평균(화면에 보이는 두 자리)과 학점. 학기를 정했으면 그 학기에 받은 성적을, 아니면 재수강으로 취소되지 않은 성적을 센다."""
    graded = [(item.grade, item.credits) for item in counted(desk, terms) if counts(item)]
    return (Decimal(average_text(grade_average(graded))), sum(credits for _, credits in graded)) if graded else None

"""로그인한 가상 학생이 자기 기록을 물었을 때의 채팅 답을 만든다. AI를 부르지 않는다. 숫자는 모두 student_record.py가 센 값이다.

상담 창구에서 성적표를 펴 놓고 하는 말과 순서가 같다. 첫 문단에서 무엇이 얼마나 모자란지 말하고, 다음에 무엇으로 채우는지 적는다.
갈 곳(BISKIT, 학과 공지, 학생상담센터)은 글에 주소를 적지 않고 `record.actions`로 따로 준다. 화면이 버튼으로 그린다.

글은 모두 record_phrases.py에 있다. 이 파일은 어떤 문장을 어떤 순서로 쓸지만 정한다.
"""

import re
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from app.schemas.student_record import (
    ChatRecord, RecordAxis, RecordCourseToTake, RecordShortage, RecordTerm, RecordUnchecked, StudentRecordResponse,
)
from app.services.chat_stub import ZERO_LATENCY
from app.services.course_diagnosis import average_text, planned_label, term_label
from app.services.localize import Lang, amount, course_ref
from app.services.record_phrases import LABELS, listed, say, sentences
from app.services.record_questions import RecordQuestion
from app.services.student_record import (
    GPA_SCALE, REQUIRED_GPA, WARNING_GPA, Attempt, Progress, build_student_record, career_areas, credit_cap, make_action,
    read_progress, register_first, retake_effect, take_first, topic_basis,
)


# 인용할 조문: (문서 이름의 끝, 조 번호, 조 제목, 항). 색인에 없는 조문은 빼고 답한다.
Article = tuple[str, str, str, str]
_CREDITS: Article = ("학칙", "제64조", "졸업학점", "")
_REQUIREMENTS: Article = ("학사운영 규정", "제195조", "졸업요건", "")
_GRADES: Article = ("학칙", "제56조", "성적평가", "")
_WARNING: Article = ("학칙", "제57조", "학사경고", "")
_WARNING_KEPT: Article = ("학사운영 규정", "제178조", "학사경고", "")
_COUNSELING: Article = ("학사운영 규정", "제178조의2", "학사경고자 지도", "")
_DISMISSAL: Article = ("학칙", "제41조", "제적", "")
_REGISTRATION: Article = ("학사운영 규정", "제142조", "수강신청과목", "")
_RETAKE_CANCELS: Article = ("학사운영 규정", "제177조", "성적의 취소", "")
_RETAKE_LIMIT: Article = ("학사운영 규정", "제165조", "성적의 평가", "⑤")

# 골라 들은 과목. F를 받아도 같은 과목을 꼭 다시 들어야 하는 것은 아니다.
_CHOSEN_KINDS = ("major_elective", "general_elective", "free_elective")
_RETAKABLE = ("D0", "D+", "C0", "C+")  # 재수강할 수 있는 성적(학사운영 규정 제142조 ⑤). 낮은 성적부터 적는다. F는 따로 적는다.


# ---------------------------------------------------------------------------
# 답의 짜임
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Row:
    """목록 한 줄. label은 앞에 굵게 적는 이름이고, 없으면 문장만 적는다."""

    text: str
    label: str = ""


Block = str | list[Row] | None  # 문단, 목록, 쓸 것이 없으면 None


@dataclass(frozen=True)
class Reply:
    """답 하나. blocks의 첫 문단이 결론이다. 나머지 값은 화면이 카드와 버튼으로 그린다."""

    blocks: list[Block]
    shortages: list[RecordShortage] = field(default_factory=list)
    unchecked: list[RecordUnchecked] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    articles: list[Article] = field(default_factory=list)


def render(blocks: Iterable[Block], *, markdown: bool, lang: Lang) -> str:
    """Markdown을 그리는 화면에는 목록 기호와 굵은 글씨를, 글자를 그대로 보이는 화면(앱)에는 「· 」 줄을 준다."""
    parts = []
    for block in blocks:
        if not block:
            continue
        if isinstance(block, str):
            parts.append(block)
            continue
        lines = []
        for row in block:
            label = f"**{row.label}**" if markdown and row.label else row.label
            text = say("{label}: {text}", lang, label=label, text=row.text) if label and row.text else label or row.text
            lines.append(f"- {text}" if markdown else f"· {text}")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# 답을 쓰는 데 필요한 것
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Desk:
    """학적 기록, 성적표에서 센 값, 질문을 한자리에 펴 놓은 책상."""

    record: StudentRecordResponse
    progress: Progress
    question: RecordQuestion
    message: str
    lang: Lang

    def say(self, template: str, **slots: object) -> str:
        return say(template, self.lang, **slots)

    def listed(self, items: Iterable[str]) -> str:
        return listed(items, self.lang)

    def join(self, *parts: str | None) -> str:
        return sentences(parts, self.lang)

    def axis(self, key: str) -> RecordAxis | None:
        return next((axis for axis in self.record.axes if axis.key == key), None)

    def shortage(self, key: str) -> RecordShortage | None:
        return next((item for item in self.record.shortages if item.key == key), None)

    def shortages(self, *keys: str) -> list[RecordShortage]:
        return [item for item in self.record.shortages if item.key in keys]

    def unchecked(self, *keys: str) -> list[RecordUnchecked]:
        return [item for item in self.record.unchecked if item.key in keys]

    def state(self, key: str) -> str:
        """「32학점 남았습니다(38/70학점).」 또는 「모두 채웠습니다(75/75학점).」"""
        axis, item = self.axis(key), self.shortage(key)
        if item is None:
            return self.say("모두 채웠습니다({progress}).", progress=axis.progress_text)
        return self.say("{missing} 남았습니다({progress}).", missing=item.missing_text, progress=axis.progress_text)

    def credits_of(self, key: str) -> str:
        """「전공 학점은 32학점 남았습니다(38/70학점).」 목록이 아니라 문단으로 쓸 때."""
        axis, item = self.axis(key), self.shortage(key)
        if item is None:
            return self.say("{label} 학점은 모두 채웠습니다({progress}).", label=axis.label, progress=axis.progress_text)
        return self.say(
            "{label} 학점은 {missing} 남았습니다({progress}).", label=axis.label, missing=item.missing_text, progress=axis.progress_text,
        )

    def area(self, key: str) -> Row:
        item = self.shortage(key)
        return Row(self.join(self.state(key), item.how if item else None), self.axis(key).label)

    def total(self) -> str:
        """졸업까지 남은 학점 한 문장."""
        axis, item = self.axis("total_credits"), self.shortage("total_credits")
        if item is None:
            return self.say("졸업에 필요한 {required}을 모두 채웠습니다.", required=axis.required_text)
        return self.say("졸업까지 {missing}이 남았습니다({progress}).", missing=item.missing_text, progress=axis.progress_text)

    def named(self, item: RecordShortage) -> str:
        """「전공필수 3과목」. 양이 없는 요건(졸업논문)은 이름만 쓴다."""
        return item.label if item.missing_text is None else self.say("{label} {missing}", label=item.label, missing=item.missing_text)

    def besides_credits(self) -> str | None:
        """학점을 물은 사람에게 학점 말고 모자란 요건도 한 줄로 알린다."""
        others = [item for item in self.record.shortages if item.key not in ("total_credits", "major", "general")]
        return self.say("학점 말고도 남은 요건: {list}.", list=self.listed(map(self.named, others))) if others else None

    def not_checked(self, items: list[RecordUnchecked]) -> str | None:
        if not items:
            return None
        return self.say("이 기록만으로 판정하지 않은 요건: {list}. 학과에 확인하세요.", list=self.listed(item.label for item in items))

    def warned_now(self) -> str | None:
        return self.record.warning.headline if self.record.warning.status == "current" else None

    def planned(self, courses: Iterable[RecordCourseToTake]) -> str:
        """「자료구조(GA3006, 2학년 1학기)」처럼 편성 학기까지 적은 과목들."""
        return self.listed(course_ref(course.name, f"{course.code}, {course.planned}", self.lang) for course in courses)


# ---------------------------------------------------------------------------
# 주제마다의 답
# ---------------------------------------------------------------------------


def _graduation(desk: Desk) -> Reply:
    """나 졸업할 수 있어?, 졸업까지 뭐가 부족해?"""
    record, warned = desk.record, desk.warned_now()
    rows = [
        Row(item.how, desk.say("{label} {progress}", label=item.label, progress=item.progress_text) if item.progress_text else item.label)
        for item in record.shortages
    ]
    return Reply(
        [
            record.headline, rows, warned,
            desk.say("이미 채운 요건: {list}.", list=desk.listed(record.met)) if record.met else None,
            desk.not_checked(record.unchecked),
        ],
        shortages=record.shortages, unchecked=record.unchecked, actions=[action.key for action in record.actions],
        articles=[_CREDITS, _REQUIREMENTS, *([_WARNING] if warned else [])],
    )


def _credits(desk: Desk) -> Reply:
    """나 졸업학점 얼마나 남았어?, 전공은 몇 학점 더 들어야 해?"""
    area = desk.question.focus
    if area is None:
        total = desk.shortage("total_credits")
        blocks = [desk.total(), total.how if total else None, [desk.area("major"), desk.area("general")], desk.besides_credits()]
    else:
        item = desk.shortage(area)
        blocks = [
            desk.credits_of(area),
            item.how if item else None,
            [
                Row(
                    desk.say("{progress}, {missing} 부족", progress=part.progress_text, missing=part.missing_text) if part.missing_text
                    else desk.say("모두 채웠습니다({progress}).", progress=part.progress_text), part.label,
                )
                for part in item.parts
            ] if item else None,
            desk.total(),
        ]
    # 답에 이름이 나온 요건의 갈 곳만 준다.
    mentioned = desk.record.shortages if area is None else desk.shortages(area, *(["major_required"] if area == "major" else []))
    return Reply(
        blocks, shortages=desk.shortages("total_credits", "major", "general") if area is None else desk.shortages(area),
        actions=list(dict.fromkeys(item.action for item in mentioned if item.action)), articles=[_CREDITS],
    )


def _required_courses(desk: Desk) -> Reply:
    """전공필수 뭐 남았어?"""
    if desk.question.focus == "retake":
        return _retake(desk)
    if desk.question.focus == "next_term":
        return _next_term(desk)
    axis, unchecked = desk.axis("major_required"), desk.unchecked("required_courses")
    if axis is None:
        # 전공필수 전체 목록을 확인하지 못한 입학연도. 전공 학점과, 판정하지 않은 까닭을 함께 적는다. 모자란 쪽을 먼저 적는다.
        major = desk.shortage("major")
        credits = [desk.credits_of("major"), major.how if major else None]
        reasons = [desk.say("{label}: {text}", label=item.label, text=item.reason) for item in unchecked]
        return Reply(
            [*credits, *reasons] if major else [*reasons, *credits],
            shortages=desk.shortages("major"), unchecked=unchecked, actions=["department_notices"], articles=[_REGISTRATION],
        )
    major, general = desk.shortage("major_required"), desk.shortage("general")
    courses, basics = major.courses if major else [], general.courses if general else []
    rows = [
        Row(desk.planned(group), desk.say(name))
        for name, status in (("재수강", "retake"), ("편성 학기가 지난 과목", "behind"), ("앞으로 들을 과목", "upcoming"))
        if (group := [course for course in courses if course.status == status])
    ]
    if basics:
        rows.append(Row(desk.planned(basics), LABELS("필수 교양", desk.lang)))
    left = [*courses, *basics]
    return Reply(
        [
            desk.say("전공필수는 {missing}이 남았습니다({progress}).", missing=major.missing_text, progress=axis.progress_text)
            if major else desk.say("전공필수 {required}을 모두 이수했습니다.", required=axis.required_text),
            rows, desk.join(take_first(left, desk.progress, desk.lang), register_first(left, desk.lang)),
        ],
        shortages=[*desk.shortages("major_required"), *([general] if basics else [])],
        actions=["department_notices"], articles=[_REGISTRATION],
    )


def _retake(desk: Desk) -> Reply:
    """재수강해야 하는 과목 있어?, 내가 F 받은 과목 뭐야?"""
    progress, lang = desk.progress, desk.lang
    must = [attempt for attempt in progress.failed if attempt.kind not in _CHOSEN_KINDS]
    may = [attempt for attempt in progress.failed if attempt.kind in _CHOSEN_KINDS]
    cleared = [attempt for attempt in progress.attempts if attempt.grade == "F" and attempt.replaced]
    low = [
        Row(desk.listed(names), grade) for grade in _RETAKABLE
        if (names := [attempt.name(lang) for attempt in progress.recognized if attempt.listed_code and attempt.grade == grade])
    ]
    to_take = [
        course for item in desk.shortages("major_required", "general") for course in item.courses if course.status == "retake"
    ]

    def names(attempts: list[Attempt]) -> str:
        return desk.listed(attempt.reference(lang) for attempt in attempts)

    return Reply(
        [
            desk.say("다시 들어야 하는 필수 과목은 {courses}입니다.", courses=names(must)) if must
            else desk.say("다시 들어야 하는 필수 과목은 없습니다."),
            take_first(to_take, progress, lang),
            _failed(desk, may),
            desk.say("F를 받았던 과목은 모두 다시 이수했습니다: {courses}.", courses=names(cleared))
            if cleared and not progress.failed else None,
            desk.join(
                desk.say("재수강은 종전 성적이 C+ 이하인 과목만 할 수 있고, 성적은 A0까지 받을 수 있습니다."),
                desk.say("C+ 이하인 과목은 다음과 같습니다.") if low else None,
            ),
            low,
        ],
        shortages=desk.shortages("major_required") if must else [], actions=["department_notices"] if must else [],
        articles=[_REGISTRATION, _RETAKE_CANCELS, _RETAKE_LIMIT],
    )


def _next_term(desk: Desk) -> Reply:
    """다음 학기에 뭐 들어야 해?"""
    progress, lang = desk.progress, desk.lang
    shortages = desk.shortages("major_required", "general", "major")
    courses = [course for item in shortages for course in item.courses]
    total = desk.shortage("total_credits")
    unchecked = desk.unchecked("required_courses")
    if courses:
        first = take_first(courses, progress, lang) or desk.say(
            "다음 학기({term})에 바로 신청할 수 있는 남은 필수 과목이 없습니다.", term=term_label(progress.next_term, lang),
        )
        blocks = [first, credit_cap(progress, lang), desk.join(desk.total(), total.how if total else None)]
        mentioned = shortages
    else:
        blocks = [desk.total(), total.how if total else None, desk.besides_credits()]
        mentioned = desk.record.shortages
    return Reply(
        [*blocks, *(desk.say("{label}: {text}", label=item.label, text=item.reason) for item in unchecked)],
        shortages=[*desk.shortages("total_credits"), *shortages], unchecked=unchecked,
        actions=list(dict.fromkeys([
            *(item.action for item in mentioned if item.action), *(["department_notices"] if unchecked else []),
        ])),
        articles=[_REGISTRATION],
    )


def _extracurricular(desk: Desk) -> Reply:
    """비교과 얼마나 부족해?, 비교과 뭐 들어야 해?"""
    if desk.question.focus is not None:
        return _career(desk)
    axis, mileage = desk.axis("extracurricular"), desk.shortage("extracurricular")
    unchecked = desk.unchecked("career")
    return Reply(
        [
            desk.say("비교과 마일리지가 {missing} 부족합니다({progress}).", missing=mileage.missing_text, progress=axis.progress_text)
            if mileage else desk.say("비교과 마일리지 {required}을 모두 채웠습니다.", required=axis.required_text),
            mileage.how if mileage else None,
            [desk.area("career")] if desk.axis("career") else None,
            desk.not_checked(unchecked),
        ],
        shortages=desk.shortages("extracurricular", "career"), unchecked=unchecked, actions=["biskit"], articles=[_REQUIREMENTS],
    )


ADVISOR_COUNSELING_SINCE = 2026  # 지도교수 상담 2회가 졸업 요건이 된 입학 연도(학사운영 규정 제76차 개정 부칙). applies_to.py에도 있다.


def _career(desk: Desk) -> Reply:
    """나 진로상담 몇 번 했어?, 지도교수 상담 다 받았어?, 취업진로교육 몇 번 남았어? 물은 것을 먼저 적는다."""
    profile, areas, shortage = desk.record.profile, career_areas(desk.record.profile.id), desk.shortage("career")
    advisor = None
    if profile.admission_year < ADVISOR_COUNSELING_SINCE:
        advisor = desk.join(
            desk.say(
                "지도교수 상담 2회는 {since}학년도 신입생부터 졸업 요건입니다. {year}학년도에 입학한 학생에게는 적용되지 않습니다.",
                since=ADVISOR_COUNSELING_SINCE, year=profile.admission_year,
            ),
            desk.say("지도교수 상담을 몇 번 받았는지는 이 기록에 없습니다."),
        )
    if areas is None:
        counts: list[Block] = [desk.say("진로상담과 취업진로교육을 몇 번 했는지는 이 기록에 없습니다. 학과에 확인하세요.")]
    else:
        education, counseling = areas
        said = {
            "counseling": desk.say("진로상담은 {missing} 부족합니다({progress}).", missing=counseling.missing(desk.lang), progress=counseling.progress(desk.lang))
            if counseling.short else desk.say("진로상담은 {required}를 모두 채웠습니다.", required=counseling.needed(desk.lang)),
            "career_education": desk.say("취업진로교육은 {missing} 부족합니다({progress}).", missing=education.missing(desk.lang), progress=education.progress(desk.lang))
            if education.short else desk.say("취업진로교육은 {required}를 모두 채웠습니다.", required=education.needed(desk.lang)),
        }
        first = "career_education" if desk.question.focus == "career_education" else "counseling"
        counts = [said.pop(first), *said.values(), shortage.how if shortage else None]
    return Reply(
        [advisor, *counts] if desk.question.focus == "advisor" and advisor else [*counts, advisor],
        shortages=desk.shortages("career"), unchecked=desk.unchecked("career"), articles=[_REQUIREMENTS],
    )


def _grades(desk: Desk) -> Reply:
    """내 성적 알려줘, 지난 학기 평점은?, 내 자료구조 성적 뭐야?"""
    progress, lang = desk.progress, desk.lang
    gpa = desk.shortage("gpa")
    overall = desk.join(
        desk.say("전체 평점평균은 {gpa}입니다({scale} 만점).", gpa=desk.record.summary.gpa, scale=GPA_SCALE),
        desk.say("졸업 기준 {required}보다 {missing} 낮습니다.", required=str(REQUIRED_GPA), missing=gpa.missing_text) if gpa
        else desk.say("졸업 기준({required} 이상)을 채웠습니다.", required=str(REQUIRED_GPA)),
    )
    reply = dict(
        shortages=desk.shortages("gpa"), actions=["counseling_center"] if desk.warned_now() else [], articles=[_GRADES, _CREDITS],
    )
    if asked := _asked_courses(desk):
        return Reply(
            [
                desk.join(
                    *(
                        desk.say("{course} 성적은 {grade}입니다({term}).", course=attempt.reference(lang), grade=attempt.grade,
                                 term=term_label(attempt.term, lang))
                        for attempt in asked if not attempt.replaced
                    ),
                    desk.say("재수강하면 종전 성적을 취소할 수 있습니다.") if any(attempt in progress.failed for attempt in asked) else None,
                ),
                [
                    Row(_grade(attempt.grade, attempt.credits, attempt.retake, attempt.replaced, lang),
                        desk.say("{course}, {term}", course=attempt.name(lang), term=term_label(attempt.term, lang)))
                    for attempt in asked if attempt.replaced
                ],
                overall,
            ],
            **reply,
        )
    if desk.question.focus:
        term = _asked_term(desk)
        if isinstance(term, RecordTerm):
            return Reply(
                [
                    desk.join(
                        desk.say("{term} 평점평균은 {gpa}입니다.", term=term.label, gpa=term.gpa),
                        desk.say("기준 {threshold}보다 낮아 학사경고를 받은 학기입니다.", threshold=str(WARNING_GPA)) if term.warned else None,
                    ),
                    [Row(_grade(course.grade, course.credits, course.retake, course.replaced, lang), course.name) for course in term.courses],
                    overall,
                ],
                **reply,
            )
        return Reply([desk.say("{term}에 들은 과목이 이 기록에 없습니다.", term=term), overall, _by_term(desk)], **reply)
    return Reply(
        [
            overall, _by_term(desk), retake_effect(progress, lang) if gpa else _failed(desk, progress.failed), desk.warned_now(),
        ],
        **reply,
    )


def _failed(desk: Desk, attempts: Sequence[Attempt]) -> str | None:
    """F로 남은 과목을 적은 문장. 없으면 None."""
    if not attempts:
        return None
    return desk.join(
        desk.say("F로 남은 과목: {courses}.", courses=desk.listed(attempt.reference(desk.lang) for attempt in attempts)),
        desk.say("재수강하면 종전 성적을 취소할 수 있습니다."),
    )


def _by_term(desk: Desk) -> list[Row]:
    return [
        Row(desk.say(
            "{value} ({credits}) · 학사경고" if term.warned else "{value} ({credits})",
            value=term.gpa, credits=amount(term.credits_taken, "학점", desk.lang),
        ), term.label)
        for term in desk.record.terms
    ]


def _grade(grade: str, credits: int, retake: bool, replaced: bool, lang: Lang) -> str:
    """「B+ (3학점)」. 재수강한 기록과 재수강으로 취소된 기록은 표시를 붙인다."""
    template = "{value} ({credits}) · 재수강으로 취소됨" if replaced else "{value} ({credits}) · 재수강" if retake else "{value} ({credits})"
    return say(template, lang, value=grade, credits=amount(credits, "학점", lang))


def _mentions(message: str, name: str) -> bool:
    """질문에 과목 이름이 나오는지. 띄어쓰기와 대소문자는 가리지 않고, 괄호 안(부기명)은 없어도 된다.

    앞 글자가 영문자면 다른 낱말의 끝이라 세지 않는다. 「basic programming」에서 「C Programming」을 찾지 않기 위해서다.
    """
    letters = "".join(re.sub(r"\(.*?\)|（.*?）", "", name).split())
    return re.search(r"(?<![A-Za-z])" + r"\s*".join(map(re.escape, letters)), message, re.IGNORECASE) is not None


def _asked_courses(desk: Desk) -> list[Attempt]:
    """질문에 이름이 나온 과목의 성적."""
    return [
        attempt for attempt in desk.progress.attempts
        if attempt.listed_code and any(_mentions(desk.message, attempt.name(lang)) for lang in {"ko", desk.lang})
    ]


def _asked_term(desk: Desk) -> RecordTerm | str:
    """물은 학기의 기록. 기록에 없는 학기면 그 학기를 부르는 글을 돌려준다."""
    focus, terms = desk.question.focus, desk.record.terms
    if focus == "latest":
        return terms[-1]
    if focus.startswith("y"):
        year, semester = map(int, focus[1:].split("-"))
        index = (year - 1) * 2 + semester - 1
        return terms[index] if index < len(terms) else planned_label(year, semester, desk.lang)
    found = next((term for term in terms if term.id == focus), None)
    return found or term_label(tuple(map(int, focus.split("-"))), desk.lang)


def _warning(desk: Desk) -> Reply:
    """나 학사경고야?, 학사경고 받았는데 어떻게 해야 해?"""
    warning, progress, lang = desk.record.warning, desk.progress, desk.lang
    if warning.status == "none":
        lowest = min(progress.terms, key=progress.term_average)
        blocks: list[Block] = [warning.headline, desk.say(
            "학기별 평점평균이 모두 기준 {threshold} 이상입니다. 가장 낮은 학기는 {term}, {gpa}입니다.",
            threshold=warning.threshold, term=term_label(lowest, lang), gpa=average_text(progress.term_average(lowest)),
        )]
        articles = [_WARNING]
    else:
        blocks = [
            warning.headline,
            desk.say(
                "받은 학기: {terms}. 한 학기 평점평균이 {threshold} 미만이면 받습니다.", threshold=warning.threshold,
                terms=desk.listed(desk.say("{term} {gpa}", term=term.label, gpa=term.gpa) for term in warning.terms),
            ),
            [Row(step) for step in warning.steps],
        ]
        articles = [_WARNING, *([_COUNSELING] if warning.status == "current" else []), _WARNING_KEPT, _DISMISSAL]
    return Reply(blocks, actions=["counseling_center"] if warning.status == "current" else [], articles=articles)


TOPICS: dict[str, Callable[[Desk], Reply]] = {
    "graduation": _graduation, "credits": _credits, "required_courses": _required_courses,
    "extracurricular": _extracurricular, "grades": _grades, "warning": _warning,
}


# ---------------------------------------------------------------------------
# 응답
# ---------------------------------------------------------------------------


def build_record_answer(
    question: RecordQuestion, message: str, student_id: str, session_id: str | None, *, lang: Lang = "ko", markdown: bool = False,
    find_article: Callable[..., dict | None] | None = None,
) -> dict:
    """채팅 응답 하나. 여섯 필드는 규정 답과 같고 `record`만 더 있다. find_article이 없으면(색인이 없으면) 인용은 빈 목록이다."""
    desk = Desk(build_student_record(student_id, lang), read_progress(student_id), question, message, lang)
    reply = TOPICS[question.topic](desk)
    citations = [find_article(*article) for article in reply.articles] if find_article is not None else []
    return {
        "session_id": session_id or str(uuid.uuid4()),
        "answer": render(reply.blocks, markdown=markdown, lang=lang),
        "citations": [citation for citation in citations if citation is not None],
        "answered": True,
        "personalized": True,
        "latency_ms": ZERO_LATENCY,
        "record": ChatRecord(
            student_id=student_id, topic=question.topic, headline=reply.blocks[0], shortages=reply.shortages, unchecked=reply.unchecked,
            actions=[make_action(key, lang) for key in reply.actions], basis=topic_basis(student_id, question.topic, lang),
        ).model_dump(mode="json"),
    }

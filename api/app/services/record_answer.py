"""로그인한 가상 학생이 자기 기록을 물었을 때의 채팅 답을 만든다. AI를 부르지 않는다. 숫자는 모두 student_record.py가 센 값이다.

상담 창구에서 성적표를 펴 놓고 하는 말과 순서가 같다. 첫 문단에서 무엇이 얼마나 모자란지 말하고, 다음에 무엇으로 채우는지 적는다.
갈 곳(BISKIT, 학과 공지, 학생상담센터)은 글에 주소를 적지 않고 `record.actions`로 따로 준다. 화면이 버튼으로 그린다.

글은 모두 record_phrases.py에 있다. 이 파일은 어떤 문장을 어떤 순서로 쓸지만 정한다.
"""

import re
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace

from app.schemas.graduation_demo import MajorPath
from app.schemas.student_record import (
    ChatRecord, RecordAxis, RecordCourseToTake, RecordShortage, RecordTerm, RecordUnchecked, StudentRecordResponse,
)
from app.services import curriculum_ce as curriculum, curriculum_ce_2023 as former, elective_courses as electives
from app.services.chat_stub import ZERO_LATENCY
from app.services.advice_words import guess_advice
from app.services.course_advice import advise
from app.services.course_fields import field_grades
from app.services.course_diagnosis import COURSE_HISTORIES, TOTAL_MAJOR_CREDITS, average_text, diagnose, planned_label, term_label
from app.services.course_words import find_courses
from app.services.localize import Lang, amount, course_ref
from app.services.record_asks import asks
from app.services.record_lead import area_average, graded_courses, lead, turn
from app.services.record_phrases import LABELS, listed, say, sentences
from app.services.record_parts import leaves_out, parts
from app.services.record_questions import RecordQuestion, asked_grades, grades_below, named_grades, names_free_elective, names_taken, periods
from app.services.record_scope import absent, area_kinds, asked_area, received, scope, span
from app.services.record_sorter import Asked, Sorting
from app.services.student_record import (
    GPA_SCALE, REQUIRED_GPA, WARNING_GPA, Attempt, Progress, Requirement, build_student_record, career_areas, credit_cap, grade_average, make_action,
    read_progress, register_first, retake_effect, same_course, take_first, topic_basis,
)


# 인용할 조문: (문서 이름의 끝, 조 번호, 조 제목, 항). 색인에 없는 조문은 빼고 답한다.
Article = tuple[str, str, str, str]
_CREDITS: Article = ("학칙", "제64조", "졸업학점", "")
_CREDIT_LIMIT: Article = ("학칙", "제53조", "학기당 이수학점", "")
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
    lead: str | None = None   # blocks보다 먼저 적을 문단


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
    kind: str = ""   # 과목 추천을 물은 글에서 AI가 고른 갈래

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

    def counted(self, count: int) -> str:
        """「3과목」. 중국어는 앞뒤 문장에 이미 课가 있어서 단위만 붙인다(3门)."""
        return f"{count}门" if self.lang == "zh" else amount(count, "과목", self.lang)

    def course_name(self, code: str) -> str:
        """「운영체제(GA3020)」. 편성표에 없는 과목은 종전 과목표나 골라 들은 과목의 표에서 이름을 찾는다."""
        for table in (curriculum, former, electives):
            if code in (table.ELECTIVES if table is electives else table.COURSES):
                return course_ref(table.course_name(code, self.lang), code, self.lang)
        raise KeyError(code)

    def asks_major(self) -> bool:
        """「전공 과목 중에 뭘 제일 잘 받았어?」처럼 전공만 물었는지."""
        return bool(_MAJOR_ASKED.search(self.message)) and not _GENERAL_ASKED.search(self.message) and not _KIND_ASKED.search(self.message)

    def asks_general(self) -> bool:
        """교양만 물었는지."""
        return bool(_GENERAL_ASKED.search(self.message)) and not _MAJOR_ASKED.search(self.message)

    def asks_msc(self) -> bool:
        """수학·과학 기초 과목을 물었는지."""
        return bool(_MSC_ASKED.search(find_courses(self.message)[1]))

    def asks_free_elective(self) -> bool:
        return names_free_elective(self.message)

    def asks_left(self) -> bool:
        """「몇 학점 남았어?」처럼 얻은 것이 아니라 남은 것을 물었는지."""
        return bool(_LEFT_ASKED.search(self.message))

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
    if desk.question.focus is not None:
        return _one_requirement(desk)
    record, warned, out = desk.record, desk.warned_now(), leaves_out(desk.message)
    rows = [
        Row(item.how, desk.say("{label} {progress}", label=item.label, progress=item.progress_text) if item.progress_text else item.label)
        for item in record.shortages if item.key not in out
    ]
    return Reply(
        [
            None if out else record.headline, rows, warned,  # 빼 달라고 한 것이 있으면 나머지를 record_lead.py가 첫 문장에 적는다.
            desk.say("이미 채운 요건: {list}.", list=desk.listed(record.met)) if record.met else None,
            desk.not_checked(record.unchecked),
        ],
        shortages=record.shortages, unchecked=record.unchecked, actions=[action.key for action in record.actions],
        articles=[_CREDITS, _REQUIREMENTS, *([_WARNING] if warned else [])],
    )


def _one_requirement(desk: Desk) -> Reply:
    """졸업논문 통과됐어?, 나 사회봉사 했어? 물은 요건을 먼저 말하고, 그 밖에 모자란 것을 이어 적는다."""
    key, record = desk.question.focus, desk.record
    label = LABELS({"thesis": "졸업논문", "volunteering": "사회봉사1"}[key], desk.lang)
    shortage, unchecked = desk.shortage(key), desk.unchecked(key)
    if unchecked:
        # 「나 봉사 한 걸로 돼 있어?」에는 기록에 있는지부터 말한다. 적용되는 요건인지는 그다음이다.
        unknown = desk.say("사회봉사1을 했는지는 이 기록에 없습니다.") if key == "volunteering" and desk.record.profile.admission_year < 2025 else None
        first = desk.join(unknown, desk.say("{label}: {text}", label=label, text=unchecked[0].reason))
    elif shortage:
        first = desk.join(desk.say("{label} 요건이 아직 남았습니다.", label=label), shortage.how)
    else:
        first = desk.say("{label} 요건은 채웠습니다.", label=label)
    others = [item for item in record.shortages if item.key != key]
    return Reply(
        [first, desk.say("그 밖에 모자란 요건: {list}.", list=desk.listed(map(desk.named, others))) if others
         else desk.say("그 밖에 확인한 요건은 모두 채웠습니다.")],
        shortages=desk.shortages(key), unchecked=unchecked, actions=["department_notices"] if shortage or unchecked else [],
        articles=[_REQUIREMENTS],
    )


def _basic_major(desk: Desk) -> tuple[Requirement, set[str]] | None:
    """기본전공에서 얻은 학점과 이수한 과목. 기본전공을 나누어 보지 않는 입학연도면 None."""
    if not any(item.student_id == desk.record.profile.id for item in COURSE_HISTORIES):
        return None
    passed = {attempt.code for attempt in desk.progress.passed if attempt.code}
    codes = [code for module in curriculum.BASIC_MAJOR for code in (*module.required, *module.elective)]
    return Requirement("basic_major", "기본전공", sum(curriculum.COURSES[code].credits for code in codes if code in passed),
                       curriculum.BASIC_MAJOR_CREDITS, "학점"), passed


def basic_major_state(desk: Desk) -> str | None:
    """「기본전공은 14학점 부족합니다(26/40학점).」"""
    if (counted := _basic_major(desk)) is None:
        return None
    basic = counted[0]
    return (
        desk.say("기본전공은 {missing} 부족합니다({progress}).", missing=basic.missing(desk.lang), progress=basic.progress(desk.lang)) if basic.short
        else desk.say("기본전공 {required}은 채웠습니다.", required=basic.needed(desk.lang))
    )


def basic_major_percent(desk: Desk) -> str | None:
    """「기본전공 65%(26/40학점)」. 나누어 보지 않는 입학연도면 None이다."""
    if (counted := _basic_major(desk)) is None:
        return None
    basic = counted[0]
    return f"{LABELS('기본전공', desk.lang)} {min(basic.earned * 100 // basic.required, 100)}%({basic.progress(desk.lang)})"


def basic_major_credits(desk: Desk) -> int:
    """기본전공에서 남은 학점. 나누어 보지 않는 입학연도면 0이다."""
    counted = _basic_major(desk)
    return 0 if counted is None else max(0, counted[0].required - counted[0].earned)


def major_parts_note(desk: Desk) -> str:
    return desk.say("기본전공과 심화전공으로 나누어 보는 기준은 2025학년도 이후 입학자의 것입니다. {year}학년도 입학자는 전공 학점 전체로 봅니다.",
                    year=desk.record.profile.admission_year)


def _major_part(desk: Desk) -> Reply:
    """기본전공 얼마나 남았어?, 심화전공 어디까지 했어? 졸업 요건 진단(course_diagnosis.py)이 센 값을 그대로 쓴다."""
    lang, history = desk.lang, next((item for item in COURSE_HISTORIES if item.student_id == desk.record.profile.id), None)
    if history is None:
        major = desk.shortage("major")
        return Reply(
            [
                major_parts_note(desk),
                desk.credits_of("major"), major.how if major else None,
            ],
            shortages=desk.shortages("major"), actions=["department_notices"] if major else [], articles=[_CREDITS],
        )
    passed = {attempt.code for attempt in desk.progress.passed if attempt.code}
    result = diagnose(history, lang).courses

    def names(codes: Iterable[str]) -> str:
        return desk.listed(curriculum.course_name(code, lang) for code in codes)

    def listing(label: str, codes: Iterable[str]) -> Row | None:
        return Row(names(codes), desk.say(label)) if (codes := list(codes)) else None

    rule = desk.say(
        "총 전공 {total}을 채우거나 심화전공 하나를 채우면 됩니다. 어느 쪽이든 기본전공 {basic}이 함께 필요합니다.",
        total=amount(TOTAL_MAJOR_CREDITS, "학점", lang), basic=amount(curriculum.BASIC_MAJOR_CREDITS, "학점", lang),
    )
    if desk.question.focus == "basic_major":
        required = [code for module in curriculum.BASIC_MAJOR for code in module.required]
        chosen = [code for module in curriculum.BASIC_MAJOR for code in module.elective]
        basic, _ = _basic_major(desk)
        left, first = [code for code in required if code not in passed], basic_major_state(desk)
        rows = [
            listing("들은 과목", (code for code in (*required, *chosen) if code in passed)),
            listing("꼭 들어야 하는데 남은 과목", left),
            listing("골라 들을 수 있는 과목", (code for code in chosen if code not in passed)) if basic.short else None,
        ]
        return Reply(
            [
                desk.join(first, desk.say("꼭 들어야 하는 {count} 가운데 {left}이 남았습니다.", count=desk.counted(len(required)), left=desk.counted(len(left))) if left else None),
                [row for row in rows if row], rule,
            ],
            shortages=desk.shortages("major", "major_required"), actions=["department_notices"] if left else [], articles=[_CREDITS],
        )
    def track_name(path: MajorPath) -> str:
        """문장 가운데에 넣을 트랙 이름. 영어와 힌디어의 이름표는 「Advanced major: System Software」라 앞부분을 뗀다."""
        return path.label.split(": ", 1)[-1]

    tracks = [path for path in result.paths if path.id in curriculum.TRACKS]
    nearest = min(tracks, key=lambda path: (
        path.status != "met", path.credits_required - path.credits_earned, path.choice_required - path.choice_done, -path.credits_earned / path.credits_required,
    ))
    done = [path for path in tracks if path.status == "met"]
    rows = []
    for path in tracks:
        track = curriculum.TRACKS[path.id]
        rows.append(Row(
            desk.join(
                desk.say("{progress}, 선택필수 {choice}.", progress=f"{path.credits_earned}/{amount(path.credits_required, '학점', lang)}",
                         choice=f"{path.choice_done}/{desk.counted(path.choice_required)}"),
                desk.say("들은 과목: {courses}.", courses=names(taken))
                if (taken := [code for code in dict.fromkeys((*track.choice, *track.elective)) if code in passed]) else None,
                desk.say("아직 듣지 않은 선택필수: {courses}.", courses=names(code for code in track.choice if code not in passed))
                if path.choice_done < path.choice_required else None,
            ), path.label,
        ))
    found, first = asks(desk.message), None
    if "how_many" in found and "courses" in found and not desk.asks_left():
        first = desk.say("들은 심화전공 과목 수: {list}.", list=desk.listed(
            f"{track_name(path)} {desk.counted(sum(code in passed for code in dict.fromkeys((*curriculum.TRACKS[path.id].choice, *curriculum.TRACKS[path.id].elective))))}" for path in tracks))
    elif desk.asks_left() and not done:
        first = desk.say("심화전공마다 남은 학점: {list}.", list=desk.listed(
            f"{track_name(path)} {amount(max(0, path.credits_required - path.credits_earned), '학점', lang)}" for path in tracks))
    return Reply(
        [
            desk.say("채운 심화전공: {list}.", list=desk.listed(map(track_name, done))) if done
            else desk.say("아직 다 채운 심화전공은 없습니다. 가장 가까운 것은 {label}입니다({progress}).", label=track_name(nearest),
                          progress=f"{nearest.credits_earned}/{amount(nearest.credits_required, '학점', lang)}"),
            rows, rule,
        ],
        shortages=desk.shortages("major"), articles=[_CREDITS], lead=first,
    )


def _credits(desk: Desk) -> Reply:
    """나 졸업학점 얼마나 남았어?, 전공은 몇 학점 더 들어야 해?"""
    area = desk.question.focus
    if area in ("basic_major", "advanced_major"):
        return _major_part(desk)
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
    if desk.question.focus == "advice":
        return Reply(advise(desk, Row), actions=["department_notices"], articles=[_REGISTRATION])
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
            _with_grades(desk),
            desk.say("다시 들어야 하는 필수 과목은 {courses}입니다.", courses=names(must)) if must
            else desk.say("다시 들어야 하는 필수 과목은 없습니다."),
            take_first(to_take, progress, lang),
            _failed(desk, may),
            desk.say("F를 받았던 과목은 모두 다시 이수했습니다: {courses}.", courses=names(cleared))
            if cleared and not progress.failed else None,
            desk.join(
                desk.say("재수강은 종전 성적이 C+ 이하인 과목만 할 수 있고, 성적은 A0까지 받을 수 있습니다."),
                desk.say("C+ 이하인 과목은 다음과 같습니다.") if low else None if progress.failed else desk.say("재수강할 수 있는 과목(C+ 이하)은 없습니다."),
            ),
            low,
            desk.say("이 과목들은 이미 이수한 것으로 세므로, 졸업하려고 꼭 다시 들을 필요는 없습니다.") if low else None,
            retake_effect(progress, lang) if desk.shortage("gpa") else None,
        ],
        shortages=desk.shortages("major_required") if must else [], actions=["department_notices"] if must else [],
        articles=[_REGISTRATION, _RETAKE_CANCELS, _RETAKE_LIMIT],
    )


def _with_grades(desk: Desk) -> str | None:
    """「D 받은 과목 있어?」처럼 성적을 콕 집어 물으면 그 성적을 받은 과목부터 적는다."""
    several = [grades for grades in named_grades(desk.message) if grades != ("F",)]
    if len(several) > 1:
        return desk.join(*(_with_these(desk, grades) for grades in several))  # 「D+하고 B0 받은 과목」
    return _with_these(desk, asked_grades(desk.message) or (grades_below(desk.message) if desk.question.topic == "grades" else ()))


def _with_these(desk: Desk, grades: tuple[str, ...]) -> str | None:
    if not grades or grades == ("F",) or _named_codes(desk):
        return None
    attempts, label = received(desk)
    name = grades[0][0] if len(grades) == 2 and grades[0][0] == grades[1][0] else desk.listed(grades)
    found = [
        course_ref(attempt.name(desk.lang), attempt.grade, desk.lang) if len(grades) > 1 else attempt.name(desk.lang)
        for attempt in attempts if attempt.grade in grades
    ]
    return graded_courses(desk, name, found, label)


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
        major = desk.shortage("major")
        blocks = [
            desk.say("다음 학기({term})에는 전공 과목부터 신청하세요. {label} {missing}이 남았습니다.", term=term_label(progress.next_term, lang), label=major.label, missing=major.missing_text)
            if major else None if total else desk.say("졸업 학점은 다 채워서, 학점 때문에 다음 학기에 꼭 들어야 할 과목은 없습니다."),
            desk.total() if total else None, total.how if total else None, desk.besides_credits(),
        ]
        mentioned = desk.record.shortages
    return Reply(
        [*blocks, *(desk.say("{label}: {text}", label=item.label, text=item.reason) for item in unchecked)],
        shortages=[*desk.shortages("total_credits"), *shortages], unchecked=unchecked,
        actions=list(dict.fromkeys([
            *(item.action for item in mentioned if item.action), *(["department_notices"] if unchecked else []),
        ])),
        articles=[_CREDIT_LIMIT, _REGISTRATION] if "limit" in asks(desk.message) else [_REGISTRATION],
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


def _advisor(desk: Desk) -> str | None:
    """지도교수 상담 2회가 이 학생의 졸업 요건인지. 2026학년도부터 입학한 학생이면 None이다."""
    year = desk.record.profile.admission_year
    return None if year >= ADVISOR_COUNSELING_SINCE else desk.join(
        desk.say("지도교수 상담 2회는 {since}학년도 신입생부터 졸업 요건입니다. {year}학년도에 입학한 학생에게는 적용되지 않습니다.", since=ADVISOR_COUNSELING_SINCE, year=year),
        desk.say("지도교수 상담을 몇 번 받았는지는 이 기록에 없습니다."),
    )


def _career(desk: Desk) -> Reply:
    """나 진로상담 몇 번 했어?, 지도교수 상담 다 받았어?, 취업진로교육 몇 번 남았어? 물은 것을 먼저 적는다."""
    areas, shortage, advisor = career_areas(desk.record.profile.id), desk.shortage("career"), _advisor(desk)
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
    # 학사경고를 받은 학생은 졸업 요건과 따로 수강신청 전에 상담받아야 한다. 「나 상담 받아야 해?」에 이것부터 말한다.
    warned = desk.warned_now() is not None and desk.question.focus != "career_education"
    urgent = desk.join(desk.warned_now(), desk.say("성적 확정일부터 수강신청 전날까지 학생상담센터(학생회관 202호)나 AX교수학습센터에서 한 번 이상 상담받아야 합니다.")) if warned else None
    return Reply(
        [
            *([advisor, urgent, *counts] if desk.question.focus == "advisor" and advisor else [urgent, *counts, advisor]),
        ],
        shortages=desk.shortages("career"), unchecked=desk.unchecked("career"), actions=["counseling_center"] if warned else [],
        articles=[*([_COUNSELING] if warned else []), _REQUIREMENTS],
    )


def _grades(desk: Desk) -> Reply:
    """내 성적 알려줘, 지난 학기 평점은?, 내 자료구조 성적 뭐야?"""
    if _named_codes(desk) and (
        desk.question.focus == "course" or desk.question.focus is None and {same_course(attempt.listed_code) for attempt in _asked_courses(desk)} != set(_named_codes(desk))
    ):
        return _course(desk)  # 듣지 않은 과목이 섞여 있으면 과목마다 답한다.
    if desk.question.focus is None and len(periods(desk.message)) < 2 and "overall" not in asks(desk.message) and (when := span(desk)) and len(when[0]) == 1:
        desk = replace(desk, question=RecordQuestion("grades", "%d-%d" % when[0][0]))  # 「작년 2학기 과목들 성적 쫙」에는 그 학기의 과목마다 성적을 적는다.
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
    if desk.question.focus == "course" and not _named_codes(desk):
        # 표에 없는 과목 이름을 댔다. 비슷한 과목을 지레짐작하지 않고 들은 과목을 모두 보여 준다.
        return replace(_taken(replace(desk, question=RecordQuestion("grades", "taken"))), lead=desk.say(
            "물으신 과목을 컴퓨터공학전공 교육과정표에서 찾지 못했습니다. 지금까지 이수한 과목을 모두 적으니 여기서 확인하세요."))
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
    if desk.question.focus == "taken" or desk.question.focus in _SCHOOL_YEARS or desk.question.focus and names_taken(desk.message) and span(desk):
        return _taken(desk)
    if desk.question.focus == "major":
        whole = replace(desk, message="")  # 때를 물었으면(「1학년 때 전공 평점」) 그때의 값 다음에 지금까지의 값도 적는다.
        return Reply([area_average(desk), area_average(whole) if span(desk) else None, overall, _by_term(desk)], **reply)
    if desk.question.focus and desk.question.focus != "course":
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
            _with_grades(desk), overall, _by_term(desk), retake_effect(progress, lang) if gpa else _failed(desk, progress.failed), desk.warned_now(),
        ],
        **reply,
    )


_SCHOOL_YEARS = ("y1", "y2", "y3", "y4")
_MAJOR_ASKED = re.compile(r"(?<!공학)(?<!공학\s)전공(?!생|자)|전필|\bmajor\b|专业|मेजर", re.IGNORECASE)
_KIND_ASKED = re.compile(r"(?:전공)?\s*필수\s*(?:였|이었|인지|인가)|선택\s*(?:이었|였|인지|인가)|required|elective|必修|选修|अनिवार्य", re.IGNORECASE)
_LEFT_ASKED = re.compile(r"남|부족|모자|더\s*(?:들|따|채|필요|모|쌓)|채워야|들어야|이수해야|수강해야|따야|\b(?:left|remain\w*|need|short|more|missing)\b|还|差|剩|缺|需|बाक[ीि]|बच|और|कम|चाहिए", re.IGNORECASE)
_GRADE_WORDS = re.compile(r"성적|학점|점수|평점|grade|gpa|mark|成绩|绩点|分数|ग्रेड|नंबर|अंक|जीपीए", re.IGNORECASE)
_MSC_ASKED = re.compile(r"(?<![a-z])msc(?![a-z])|(?<![가-힣])수학\s*(?:과목|수업|쪽|계열|관련|성적|점수|평점)|\bmath\w* (?:course|class|grade|gpa)|数学(?:课|类|方面)|गणित (?:के|की|वाले)|수학\s*[·,/과와및]?\s*(?:기초)?\s*과학|기초\s*과학|학문\s*기초|\bmath\w* (?:and|&) science|数学(?:和|与|、)?(?:基础)?科学|गणित और विज्ञान", re.IGNORECASE)
_GENERAL_ASKED = re.compile(r"교양|교필|교선|general education|gen ?ed|liberal arts|通识|教养|सामान्य शिक्षा|लिबरल आर्ट्स", re.IGNORECASE)


def _taken(desk: Desk) -> Reply:
    """나 지금까지 뭐 들었어?, 1학년 때 들은 전공이 뭐야? 이수한 과목을 학기마다 한 줄로 적는다."""
    progress, lang, focus = desk.progress, desk.lang, desk.question.focus
    terms, label = span(desk) or (progress.terms if focus == "taken" else [], desk.say("{year}학년", year=focus[1]) if focus != "taken" else None)
    counts, area = asked_area(desk) or (area_kinds(None), None)

    def asked(attempt: Attempt) -> bool:
        return attempt.term in terms and counts(attempt)

    passed = [attempt for attempt in progress.passed if asked(attempt)]
    if not passed:
        return Reply([absent(desk) or desk.say("{term}에 들은 과목이 이 기록에 없습니다.", term=desk.join(label, area))], articles=[_GRADES])
    failed = [attempt for attempt in progress.failed if asked(attempt) and attempt.listed_code]
    again = [attempt for attempt in progress.attempts if attempt.replaced and asked(attempt)] if label else []
    graded = _GRADE_WORDS.search(desk.message) is not None
    average = None
    if graded and label and not area:
        average = desk.say("{term} 평점평균은 {gpa}입니다.", term=label, gpa=average_text(
            grade_average((item.grade, item.credits) for item in progress.attempts if item.term in terms)))
    return Reply(
        [
            _with_grades(desk), average or (area_average(desk) if graded and area else None),
            desk.say("이수한 {label} 과목은 {count}, {credits}입니다.", label=scope(desk)[2], count=amount(len(passed), "과목", lang), credits=amount(sum(item.credits for item in passed), "학점", lang)) if area
            else desk.say("{term}에 이수한 과목은 {count}, {credits}입니다." if label else "이수한 과목은 {count}, {credits}입니다.", term=label, count=amount(len(passed), "과목", lang), credits=amount(sum(item.credits for item in passed), "학점", lang)),
            [
                Row(desk.listed(names), term_label(term, lang))
                for term in terms if (names := [f"{item.name(lang)} {item.grade}" if graded else item.name(lang) for item in passed if item.term == term])
            ],
            desk.say("그때 들었지만 나중에 재수강한 과목: {courses}.", courses=desk.listed(item.name(lang) for item in again)) if again else None,
            desk.say("F를 받아 이수한 것으로 세지 않은 과목: {courses}.", courses=desk.listed(item.name(lang) for item in failed)) if failed else None,
        ],
        articles=[_GRADES],
    )


_MOST_COURSES = 6  # 한 번에 답할 과목 수
_KIND_LABELS = {"전필": "전공필수", "전선": "전공선택", "교필": "필수 교양"}


def _course(desk: Desk) -> Reply:
    """나 운영체제 들었어?, 자료구조 다시 들어야 해?, 알고리즘 들으려면 뭐 먼저 들어야 해? 과목마다 한 문단으로 답한다."""
    progress, lang = desk.progress, desk.lang
    passed = {same_course(attempt.code) for attempt in progress.passed if attempt.code}
    former_rules = desk.record.profile.admission_year < 2025
    blocks: list[Block] = []
    for code in _named_codes(desk)[:_MOST_COURSES]:
        taken = [attempt for attempt in progress.attempts if same_course(attempt.code or attempt.elective) == code]
        listed_course = curriculum.COURSES.get(code)
        must = listed_course is not None and listed_course.kind != "전선" and not former_rules
        if taken:
            last = taken[-1]
            blocks.append(desk.join(
                desk.say("{course} 성적은 {grade}입니다({term}).", course=last.reference(lang), grade=last.grade, term=term_label(last.term, lang)),
                desk.say("재수강한 성적이고, 처음 성적은 {grade}였습니다({term}).", grade=taken[0].grade, term=term_label(taken[0].term, lang))
                if len(taken) > 1 else None,
                _taken_note(desk, last, must),
                *(_listing(desk, code) if listed_course is not None and _FACT_ASKED.search(desk.message) else ()),
                *(_before(desk, code, passed) if listed_course is not None and _PREREQUISITE.search(desk.message) else ()),
            ))
            continue
        name = desk.course_name(code)
        facts, term = [desk.say("{course}: 들은 기록이 없습니다.", course=name)], term_label(progress.next_term, lang)
        opens, reason = _open_next(desk, code, passed) if listed_course is not None else (False, None)
        if listed_course is not None and (asked_next := _NEXT_ASKED.search(desk.message)):
            # 「다음 학기에 들을 수 있어?」에는 된다, 안 된다부터 말하고 까닭을 잇는다.
            facts = [
                desk.say("{course}: 다음 학기({term})에 들을 수 있습니다.", course=name, term=term) if opens
                else desk.say("{course}: 다음 학기({term})에는 권하지 않습니다.", course=name, term=term),
                *_before(desk, code, passed), reason,
            ]
        if listed_course is not None:
            kind, planned = LABELS(_KIND_LABELS[listed_course.kind], lang), planned_label(listed_course.year, listed_course.semester, lang)
            facts.extend(_listing(desk, code)) if former_rules else facts.append(
                desk.say("{kind} 과목이라 졸업하려면 들어야 합니다({planned} 편성).", kind=kind, planned=planned) if must
                else desk.say("{kind} 과목이라 꼭 들어야 하는 것은 아닙니다({planned} 편성).", kind=kind, planned=planned)
            )
            if not asked_next:
                facts.extend(_before(desk, code, passed))
                if opens:
                    facts.append(desk.say("다음 학기({term})에 들을 수 있습니다.", term=term))
        blocks.append(desk.join(*facts))
    graded = any(same_course(attempt.listed_code) in _named_codes(desk) for attempt in progress.attempts)
    return Reply(blocks, articles=[_REGISTRATION] if _RETAKE_ASKED.search(desk.message) else [_GRADES] if graded else [])


def _listing(desk: Desk, code: str) -> list[str]:
    """편성표에 적힌 이수구분과 학년·학기."""
    course = curriculum.COURSES[code]
    return [desk.say("2026학년도 편성표에는 {kind}, {planned} 과목으로 나옵니다.", kind=LABELS(_KIND_LABELS[course.kind], desk.lang),
                     planned=planned_label(course.year, course.semester, desk.lang))]


def _before(desk: Desk, code: str, passed: set[str]) -> list[str]:
    """먼저 들어야 하는 과목과, 이 학생이 그 과목을 마쳤는지."""
    before = curriculum.PREREQUISITES.get(code)
    if before is not None:
        return [desk.say(
            "먼저 들어야 하는 과목은 {course}이고, 이미 이수했습니다." if before in passed else "먼저 들어야 하는 과목은 {course}이고, 아직 이수하지 않았습니다.",
            course=desk.course_name(before),
        )]
    return [desk.say("선수과목표에 먼저 들어야 한다고 적힌 과목은 없습니다.")] if _PREREQUISITE.search(desk.message) else []


def _open_next(desk: Desk, code: str, passed: set[str]) -> tuple[bool, str | None]:
    """다음 학기에 들을 수 있는지와, 들을 수 없는 까닭. 선수과목이 까닭이면 `_before`가 이미 적으므로 None이다."""
    progress, course = desk.progress, curriculum.COURSES[code]
    if progress.can_take_next(code):
        return True, None
    if course.semester != progress.next_term[1]:
        return False, desk.say("편성표에서 {semester}학기에 여는 과목입니다.", semester=course.semester)
    if curriculum.PREREQUISITES.get(code, code) not in {*passed, code}:
        return False, None
    return False, desk.say("편성표에서 {year}학년 과목이라 아직 이릅니다.", year=course.year)


_FACT_ASKED = re.compile(r"필수|전필|몇\s*학년|required|mandatory|which year|必修|几年级|अनिवार्य", re.IGNORECASE)
_NEXT_ASKED = re.compile(r"다음\s*(?:번\s*)?학기|담\s*학기|내년|next (?:semester|term|year|sem)|下(?:个|一)?学期|明年|अगले", re.IGNORECASE)
_PREREQUISITE = re.compile(r"먼저|선수|선이수|prerequisite|first|before|先修|先学|पहले", re.IGNORECASE)
_RETAKE_ASKED = re.compile(r"재수강|다시|re-?tak|again|重修|再修|दोबारा|रीटेक|फिर", re.IGNORECASE)


def _taken_note(desk: Desk, attempt: Attempt, must: bool) -> str | None:
    """들은 과목의 성적이 무엇을 뜻하는지. F면 다시 들어야 하는지, C+ 이하면 재수강할 수 있는지를 말한다."""
    if attempt.grade == "F":
        return desk.say("F라서 이수한 것으로 세지 않습니다. 졸업하려면 다시 들어야 합니다.") if must else desk.say("F라서 이수한 것으로 세지 않습니다.")
    if attempt.grade in _RETAKABLE:
        return desk.say("이미 이수한 과목이라 졸업하려고 꼭 다시 들을 필요는 없습니다. C+ 이하라서 원하면 재수강할 수 있습니다.")
    return desk.say("이미 이수한 과목이고, C+보다 높아서 재수강할 수 없습니다.") if _RETAKE_ASKED.search(desk.message) else desk.say("이미 이수한 과목입니다.")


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


def _asked_courses(desk: Desk) -> list[Attempt]:
    """질문에 이름이 나온 과목의 성적."""
    codes = _named_codes(desk)
    return [attempt for attempt in desk.progress.attempts if same_course(attempt.listed_code) in codes]


# 「알고리즘」, 「캡스톤」처럼 이름 하나가 뜻하는 두 과목.
_PAIRS = (("GA3019", "GA3042"), ("GA3033", "GA3039"))


def _named_codes(desk: Desk) -> list[str]:
    """질문에 나온 과목의 코드. 번호 없이 「알고리즘」이라고만 물었고 하나만 들었으면 들은 것만 남긴다."""
    codes, taken = list(find_courses(desk.message)[0]), {same_course(attempt.listed_code) for attempt in desk.progress.attempts}
    for pair in _PAIRS:
        if set(pair) <= set(codes) and len(taken.intersection(pair)) == 1:
            codes = [code for code in codes if code not in pair or code in taken]
    return codes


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


# 함께 물은 것마다 아래 목록에 「어떻게 채우는지」를 적을 졸업 요건. 없는 것은 첫 문단으로 답이 끝난다.
_PART_AXES = {
    ("extracurricular", None): "extracurricular", ("extracurricular", "advisor"): "career", ("extracurricular", "counseling"): "career", ("extracurricular", "career_education"): "career",
    ("graduation", "thesis"): "thesis", ("graduation", "volunteering"): "volunteering", ("credits", None): "total_credits", ("credits", "major"): "major", ("credits", "general"): "general",
    ("credits", "basic_major"): "major", ("credits", "advanced_major"): "major", ("required_courses", None): "major_required", ("grades", None): "gpa", ("grades", "major"): "gpa",
}


_PART_LISTS = ("retake", "next_term", "basic_major", "advanced_major", "taken", "latest")


def _wants_list(question: RecordQuestion, words: str) -> bool:
    """어느 과목, 어느 학기인지, 무엇을 해야 하는지가 답이라서 목록까지 적을 물음인지."""
    return (
        question.focus in _PART_LISTS or question.topic == "grades" and bool(question.focus) and question.focus[-1].isdigit()
        or question.topic == "warning" or question == RecordQuestion("required_courses") or question == RecordQuestion("grades") and bool(asks(words) & {"per_term", "by_term"})
    )


def _part(own: Desk, reply: Reply) -> list[Block]:
    """물은 것 하나의 답. 첫 문단으로 답이 끝나는 물음은 그 문단만, 과목이나 할 일을 물은 것은 목록까지 적는다."""
    question, desk = own.question, own
    if question.focus == "advisor" and (told := _advisor(desk)):
        return [told]
    if question == RecordQuestion("required_courses") and reply.unchecked:
        # 전공필수 목록을 확인하지 못한 입학연도. 그 까닭과, 그래도 먼저 확인할 과목을 적는다.
        major = desk.shortage("major")
        return [
            *(block for block in lead(own) if isinstance(block, str)),
            desk.join(*(desk.say("{label}: {text}", label=item.label, text=item.reason) for item in reply.unchecked)), major.how if major else None,
        ]
    blocks = [block for block in reply.blocks if block]
    if question.focus == "counseling" and desk.warned_now():
        blocks = blocks[1:]  # 학사경고를 받은 학생이 받아야 하는 상담은 아래에 따로 적는다.
    texts = [block for block in blocks if isinstance(block, str)]
    # 취업진로 12회는 취업진로교육 8회와 진로상담 4회를 합친 수다. 하나만 물었어도 모자란 쪽이 있으면 둘 다 적는다.
    told = desk.join(*texts[:2]) if question.focus in ("career_education", "counseling") and desk.shortage("career") else texts[0] if texts else None
    if len(texts) > 1 and texts[0] == major_parts_note(desk):
        told = desk.join(*texts[:2])  # 나누어 보지 않는 입학연도에는 전공 학점 전체가 몇인지까지 적는다.
    said = [desk.join(*dict.fromkeys(text for text in (*lead(own), reply.lead, told) if isinstance(text, str)))]
    if question.focus == "advice":
        # 권한 과목, 먼저 재수강할 과목, 밀린 전공필수까지 적는다. 첫 목록만 적으면 F를 받은 학생에게 새 과목만 권하게 된다.
        return [*said, *(block for block in blocks if block != texts[0])] if texts else blocks
    if question.focus == "next_term":
        said.append(credit_cap(desk.progress, desk.lang))
    if _wants_list(question, own.message) and (rows := next((block for block in blocks if not isinstance(block, str)), None)):
        at = blocks.index(rows)  # 목록이 무엇인지 적은 바로 앞 문장까지 함께 적는다.
        said.extend(block for block in blocks[max(at - 1, 0):at + 1] if not isinstance(block, str) or block not in (said[0] or ""))
        if question.topic == "grades" and re.fullmatch(r"taken|y\d", question.focus or ""):
            said.extend(block for block in blocks[at + 1:at + 2] if isinstance(block, str))  # F를 받아 목록에서 빠진 과목
    return said


def _together(desk: Desk, asked: Sequence[Asked]) -> Reply:
    """「비교과 다 채웠는지, 지도교수 상담 받았는지, 졸업 요건 채웠는지」 물은 차례대로 하나에 한 문단씩 답하고, 모자란 것을 채우는 방법을 목록으로 잇는다.

    하나를 답할 때는 그것을 물은 말만 본다. 글 전체를 보면 「통식 학점」의 「통식」을 재수강 과목의 범위로 읽는 것처럼 서로 섞인다.
    """
    first: list[Block] = []
    actions, articles, asked_words = [], [], asked
    asked = [turn(item.question, item.words) for item in asked_words]
    for question, item in zip(asked, asked_words):
        own = replace(desk, question=question, message=item.words, kind=item.kind)
        reply = TOPICS[question.topic](own)
        blocks = _part(own, reply)
        if question.focus == "course" and blocks and blocks[0] not in first:
            first.append(blocks.pop(0))  # 「이산수학이랑 자료구조 재수강 돼?」: 두 과목의 답이 같은 문장이어도 과목마다 적는다.
        first.extend(_without_told(first, blocks, desk.lang))
        actions.extend(key for key in reply.actions if key != "biskit" or question.topic != "credits")  # 학점만 물은 자리에서는 비교과 사이트로 보내지 않는다.
        articles.extend(reply.articles)
    whole = RecordQuestion("graduation") in asked
    keys = {_PART_AXES.get((question.topic, question.focus)) for question in asked}
    told = " ".join(block for block in first if isinstance(block, str))
    missing = [item for item in desk.record.shortages if whole or item.key in keys]
    rows = [
        Row(item.how, desk.say("{label} {progress}", label=item.label, progress=item.progress_text) if item.progress_text else item.label)
        for item in missing if item.how and item.how not in told
    ]
    counseling = _career(replace(desk, question=RecordQuestion("extracurricular", "counseling"))).blocks[0] if "career" in keys and desk.warned_now() else None
    return Reply(
        [
            *first, rows, *_without_told(first, [counseling], desk.lang),
            desk.say("이미 채운 요건: {list}.", list=desk.listed(desk.record.met)) if whole and desk.record.met else None,
            desk.not_checked(desk.record.unchecked) if whole else None,
        ],
        shortages=missing, unchecked=desk.record.unchecked if whole else [item for item in desk.record.unchecked if item.key in keys],
        actions=list(dict.fromkeys(actions)), articles=list(dict.fromkeys(articles)),
    )


_ONLY_THAT = re.compile(r"(?<=[가-힣])만\s*(?:더\s*)?(?:남|하면|채우면|내면|받으면|들으면|부족|모자)|\bonly (?:thing|one)\b|\bone (?:still )?(?:left|missing)\b|只(?:差|剩)|就(?:差|剩)|(?:बस|सिर्फ़?) .*बाक[ीि]", re.IGNORECASE)


def _besides(desk: Desk, asked: Iterable[Asked], blocks: Sequence[Block], reply: Reply) -> str | None:
    """「비교과만 하면 졸업할 수 있어?」처럼 그것만 남은 줄 아는 글이면, 답에 없는 모자란 요건을 알려 준다. 졸업을 통틀어 물었으면 이미 모두 적었다."""
    asked = tuple(asked)
    if not _ONLY_THAT.search(desk.message) or any(item.question == RecordQuestion("graduation") or item.question.focus == "advice" for item in asked):
        return None
    told = " ".join(block for block in blocks if isinstance(block, str))
    others = [item for item in desk.record.shortages if item not in reply.shortages and not (item.progress_text and item.progress_text in told)]
    return desk.say("그 밖에 모자란 요건: {list}.", list=desk.listed(map(desk.named, others))) if others else None


def _still_short(desk: Desk, done: Iterable[RecordQuestion], blocks: Sequence[Block], reply: Reply) -> str | None:
    """「총학점은 충분한데 전필 남았어?」 이미 채웠다고 적은 요건이 기록에는 모자라면 알려 준다. 답에서 이미 말한 요건은 빼고 적는다."""
    keys = {_PART_AXES.get((question.topic, question.focus)) for question in done if question.focus != "advisor"}
    told = " ".join(block for block in blocks if isinstance(block, str))
    short = [item for item in desk.record.shortages if item.key in keys and item not in reply.shortages and not (item.progress_text and item.progress_text in told)]
    return desk.say("참고로 이 요건은 기록에 아직 남아 있습니다: {list}.", list=desk.listed(map(desk.named, short))) if short else None


def _by_word_lists(question: RecordQuestion, message: str) -> tuple[Asked, ...]:
    """AI가 나누어 주지 못했을 때(AI가 꺼져 있거나 늦을 때) 낱말표로 나눈 것. 여럿이면 어느 말이 어느 물음의 것인지 모르므로 물음마다 보통 답만 한다."""
    found = parts(message)
    if len(found) > 1:
        return tuple(Asked(item) for item in found)
    if found:  # 「비교과는 됐고 교양만」: 여럿을 말했지만 하나만 물었다.
        return (Asked(found[0], message),)
    return (Asked(question, message),)


_SENTENCE_END = re.compile(r"(?<=[.।])\s+|(?<=。)\s*")


def _without_told(first: Sequence[Block], blocks: Iterable[Block], lang: Lang) -> Iterable[Block]:
    """첫머리에서 이미 한 문장을 뺀 나머지 문단."""
    told = {text for block in first if isinstance(block, str) for text in _SENTENCE_END.split(block) if text}
    for block in blocks:
        if block in first:
            continue
        if isinstance(block, str) and any(text in told for text in _SENTENCE_END.split(block)):
            block = sentences([text for text in _SENTENCE_END.split(block) if text and text not in told], lang)
        if block:
            yield block


def _by_field_if_not_taken(item: Asked, student_id: str) -> Asked:
    """「networks vs databases」의 두 과목을 아직 다 듣지 않았으면 견줄 성적이 없다. 그 과목이 든 분야로 견준다."""
    if item.kind != "compare" or item.question.focus != "course" or (named := guess_advice(item.words, "compare")).kind != "compare":
        return item
    graded = {same_course(attempt.code) for attempt in read_progress(student_id).attempts}
    taken = {curriculum.COURSES[code].name.rstrip("0123456789") for code in find_courses(item.words)[0] if code in graded}
    counted = {grade.field for grade in field_grades(read_progress(student_id))}   # 분야도 견줄 수 없으면 과목마다 아는 것을 말한다.
    return item if len(taken) > 1 or len(counted & set(named.names)) < 2 else replace(item, question=RecordQuestion("required_courses", "advice"))


def build_record_answer(
    question: RecordQuestion, message: str, student_id: str, session_id: str | None, *, lang: Lang = "ko", markdown: bool = False,
    find_article: Callable[..., dict | None] | None = None, sorting: Sorting | None = None,
) -> dict:
    """채팅 응답 하나. 여섯 필드는 규정 답과 같고 `record`만 더 있다. find_article이 없으면(색인이 없으면) 인용은 빈 목록이다.

    sorting은 AI가 나눈 것이다(`record_sorter.py`). 없으면 낱말표로 읽는다.
    """
    asked = sorting.asked if sorting is not None else _by_word_lists(question, message)
    asked = tuple(_by_field_if_not_taken(item, student_id) for item in asked)
    together, whole = len(asked) > 1, message
    if not together:
        message = asked[0].words
    question = RecordQuestion("graduation") if together else turn(asked[0].question, message)
    desk = Desk(build_student_record(student_id, lang), read_progress(student_id), question, message, lang, "" if together else asked[0].kind)
    reply = _together(desk, asked) if together else TOPICS[question.topic](desk)
    # 콕 집어 물은 것의 답을 맨 앞에 놓는다. 거기서 한 말은 아래 문단에 다시 적지 않는다.
    first = [] if together or question.focus == "advice" else [*lead(desk), *([reply.lead] if reply.lead else [])]
    blocks = [block for block in (*first, *_without_told(first, reply.blocks, lang)) if block]
    if sorting is not None:
        if short := _besides(replace(desk, message=whole), [replace(item, question=turn(item.question, item.words)) for item in asked], blocks, reply) or _still_short(desk, sorting.done, blocks, reply):
            # 물은 것의 답 바로 다음, 채우는 방법을 적은 목록보다 앞에 놓는다.
            blocks.insert(next((at for at, block in enumerate(blocks) if at and not isinstance(block, str)), 1), short)
        if sorting.more:
            blocks.append(desk.say("한 번에 여덟 가지까지 답합니다. 나머지는 따로 보내 주세요."))
        if sorting.rules:
            blocks.append(desk.say("함께 물으신 다른 것은 이 답에 넣지 못했습니다. 그 물음만 따로 보내 주세요."))
    citations = [find_article(*article) for article in reply.articles] if find_article is not None else []
    return {
        "session_id": session_id or str(uuid.uuid4()),
        "answer": render(blocks, markdown=markdown, lang=lang),
        "citations": [citation for citation in citations if citation is not None],
        "answered": True,
        "personalized": True,
        "latency_ms": ZERO_LATENCY,
        "record": ChatRecord(
            student_id=student_id, topic=question.topic, headline=blocks[0], shortages=reply.shortages, unchecked=reply.unchecked,
            actions=[make_action(key, lang) for key in reply.actions], basis=[
                *([curriculum.basis("406·417", lang)] if question.focus == "course" else []), *topic_basis(student_id, question.topic, lang),
            ],
        ).model_dump(mode="json"),
    }

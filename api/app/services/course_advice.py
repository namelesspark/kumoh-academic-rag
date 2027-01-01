"""「나 뭐 잘해?」, 「내 성적에 맞는 과목 추천해 줘」, 「백엔드 하고 싶은데 뭐 들어야 해?」에 학생의 성적표로 답한다. AI를 부르지 않는다.

운동 코치가 기록지를 보고 잘하는 종목과 그다음 훈련을 짚어 주는 것과 같다. 잘하는 분야를 평점으로 세고, 그 분야에서 아직 듣지 않은 과목을 들을 수 있는 차례로 적는다.
과목을 묶은 분야와 하고 싶은 일마다 고른 과목은 학교가 아니라 팀이 정했다(course_fields.py). 답에도 그렇게 적는다.
"""

from collections.abc import Iterable, Sequence
from decimal import Decimal

from app.services import curriculum_ce as curriculum
from app.services.advice_words import guess_advice
from app.services.course_diagnosis import COURSE_HISTORIES, average_text, planned_label, position_after, term_label
from app.services.course_fields import CAREER_PAGE, FIELD_OF, FIELDS, GOALS, FieldGrade, courses_to_follow, field_grades, practice_grades, taken_once
from app.services.localize import course_ref
from app.services.record_phrases import LABELS
from app.services.student_record import REQUIRED_GPA, Attempt, credit_cap, register_first, same_course, take_first


# ---------------------------------------------------------------------------
# 답
# ---------------------------------------------------------------------------
SHOWN = 6  # 한 줄에 적을 과목 수. 더 있으면 「외 2과목」을 붙인다.
CLOSE = Decimal("0.1")  # 평점평균의 차이가 이보다 작으면 거의 같다고 적는다.
LOW = ("F", "D0", "D+", "C0", "C+")  # 재수강할 수 있는 성적(학사운영 규정 제142조 ⑤)


def _field(desk, item: FieldGrade) -> str:
    """「프로그래밍(4.00, 3과목)」"""
    return desk.say("{field}({gpa}, {count})", field=LABELS(FIELDS[item.field].name, desk.lang), gpa=item.average, count=desk.counted(len(item.attempts)))


def _field_rows(desk, grades: Iterable[FieldGrade], row) -> list:
    return [
        row(desk.say("평점평균 {gpa}. {courses}", gpa=item.average, courses=desk.listed(f"{attempt.name(desk.lang)} {attempt.grade}" for attempt in item.attempts)),
            LABELS(FIELDS[item.field].name, desk.lang))
        for item in grades
    ]


def _follow_rows(desk, codes: Iterable[str], row) -> list:
    """아직 듣지 않은 과목을 다음 학기, 그 뒤, 먼저 들을 과목이 있는 것으로 나누어 적는다."""
    found, lang = courses_to_follow(desk.progress, codes), desk.lang
    now = [item for item in found if item.next_term]
    wait = [item for item in found if item.waits_for]
    later = [item for item in found if item not in now and item not in wait]

    def name(item, note: str) -> str:
        return course_ref(curriculum.course_name(item.course.code, lang), note, lang)

    rows = [
        row(_some(desk, [name(item, item.course.code) for item in now]) if now else desk.say("없음"), desk.say("다음 학기({term})에 들을 수 있는 과목", term=term_label(desk.progress.next_term, lang))) if found else None,
        row(_some(desk, [name(item, planned_label(item.course.year, item.course.semester, lang)) for item in later]), desk.say("그 뒤에 들을 과목(괄호는 편성표의 학년과 학기)")) if later else None,
        row(_some(desk, [
            desk.say("{course}({before}부터)", course=curriculum.course_name(item.course.code, lang), before=curriculum.course_name(item.waits_for, lang)) for item in wait
        ]), desk.say("먼저 들을 과목이 있는 것")) if wait else None,
    ]
    return [item for item in rows if item]


def _some(desk, names: list[str]) -> str:
    """앞의 몇 개를 적고, 더 있으면 몇 과목이 더 있는지 적는다."""
    more = len(names) - SHOWN
    return desk.say("{courses} 외 {count}과목", courses=desk.listed(names[:SHOWN]), count=more) if more > 0 else desk.listed(names)


def _again(desk, codes: Iterable[str], fields: Iterable[str]) -> str | None:
    """그 분야의 과목 가운데 재수강할 수 있는 낮은 성적과, 그중 다음 학기에 열리는 것."""
    low = [attempt for attempt in desk.progress.recognized if same_course(attempt.code) in set(codes) and attempt.grade in LOW]
    return desk.join(
        desk.say(
            "{fields} 분야에서 재수강할 수 있는 과목(C+ 이하): {courses}.",
            fields=desk.listed(LABELS(FIELDS[field].name, desk.lang) for field in fields), courses=desk.listed(f"{item.name(desk.lang)} {item.grade}" for item in low),
        ),
        _opens_next(desk, low),
    ) if low else None


def _again_one(desk, code: str) -> str | None:
    low = next((item for item in desk.progress.recognized if same_course(item.code) == code and item.grade in LOW and item.grade != "F"), None)
    if not low:
        return None
    course = curriculum.COURSES[code]
    soon = course.semester == desk.progress.next_term[1]
    return desk.say("{course} 과목은 C+ 이하라서 다음 학기({term})에 재수강할 수도 있습니다." if soon else "{course} 과목은 C+ 이하라서 재수강할 수도 있습니다. 다음 학기({term})에는 열리지 않습니다.",
                    course=low.name(desk.lang), term=term_label(desk.progress.next_term, desk.lang))


def _opens_next(desk, low: Iterable[Attempt]) -> str:
    """재수강할 과목 가운데 다음 학기에 열리는 것. 2학기 과목은 1학기에 다시 들을 수 없다."""
    now = [item.name(desk.lang) for item in low if (course := curriculum.COURSES.get(same_course(item.code))) and course.semester == desk.progress.next_term[1]]
    term = term_label(desk.progress.next_term, desk.lang)
    return desk.say("편성표에서 다음 학기({term})에 열리는 것: {courses}.", term=term, courses=_some(desk, now)) if now else desk.say("편성표에서 다음 학기({term})에 열리는 것은 없습니다.", term=term)


def _low_gpa(desk) -> bool:
    return desk.progress.average < REQUIRED_GPA


def _retake_first(desk, *, listing: bool = True) -> str | None:
    """평점평균이 졸업 기준보다 낮은 학생에게는 새 과목보다 재수강이 먼저다."""
    if not _low_gpa(desk):
        return None
    low = sorted((item for item in desk.progress.recognized if item.grade in LOW), key=lambda item: (LOW.index(item.grade), not item.kind.startswith("major")))
    return desk.join(
        desk.say("평점평균 {gpa}점은 졸업 기준 {required}점보다 낮습니다. 새 과목보다 재수강을 먼저 생각해 보세요.", gpa=average_text(desk.progress.average), required=REQUIRED_GPA),
        _opens_next(desk, low) if listing and low else None,
    )


def _enough_credits(desk) -> str | None:
    """총학점을 이미 채운 학생에게 과목을 더 들으라는 말로 읽히지 않게 한다."""
    total = desk.axis("total_credits")
    if not total or total.short:
        return None
    return desk.join(
        desk.say("졸업에 필요한 총학점 {credits}학점은 이미 채웠습니다. 과목은 더 듣고 싶을 때 참고하세요.", credits=total.required),
        desk.say("이 기록에서 확인된 남은 요건: {list}.", list=desk.listed(map(desk.named, desk.record.shortages))) if desk.record.shortages else None,
        desk.not_checked(desk.record.unchecked),
    )


def _few(desk, names) -> str | None:
    """이름을 댄 분야 가운데 한 과목만 들었거나 하나도 듣지 않은 것."""
    once = taken_once(desk.progress)
    none = [LABELS(FIELDS[name].name, desk.lang) for name in names if name not in once]
    return desk.join(
        *(desk.say("{field} 분야에서 들은 과목은 {course} 하나이고, 성적은 {grade}입니다.", field=LABELS(FIELDS[name].name, desk.lang), course=once[name].name(desk.lang), grade=once[name].grade) for name in names if name in once),
        desk.say("{fields} 분야에서 들은 과목은 아직 없습니다.", fields=desk.listed(none)) if none else None,
    ) or None


def _taken_once(desk) -> str | None:
    """한 과목만 들어 견주지 않은 분야. 적지 않으면 F를 받은 분야가 「가장 낮은 분야」에서 말없이 빠진다."""
    once = taken_once(desk.progress)
    return desk.say("한 과목만 들은 분야는 견주지 않았습니다: {fields}.", fields=desk.listed(
        course_ref(LABELS(FIELDS[field].name, desk.lang), f"{attempt.name(desk.lang)} {attempt.grade}", desk.lang) for field, attempt in once.items()
    )) if once else None


def _gap(desk, high: Decimal, low: Decimal) -> str | None:
    """차이가 아주 작으면 잘하고 못하고를 말할 만하지 않다."""
    return desk.say("차이({gap})는 아주 작습니다.", gap=high - low) if 0 < high - low < CLOSE else None


def _beside_all(desk, gpa: Decimal) -> str:
    """그 분야의 평점이 전체 평점보다 높은지 낮은지. 숫자 하나만으로는 잘하는 편인지 모른다."""
    whole = Decimal(average_text(desk.progress.average))
    return desk.say("전체 평점평균 {gpa}보다 높습니다." if gpa > whole else "전체 평점평균 {gpa}보다 낮습니다." if gpa < whole else "전체 평점평균과 같습니다.", gpa=average_text(desk.progress.average))


def _required_first(desk, *, brief: bool = False) -> str | None:
    """밀린 전공필수가 있으면 그것이 먼저다. F를 받은 것, 다음 학기에 열리는 것, 나중에 열리는 것의 차례로 한 번씩만 적는다.

    한 분야나 한 가지 일을 물은 답(brief)에는 밀린 과목의 이름까지만 적는다. 연속 학사경고로 신청 학점이 줄 수 있으면 함께 적는다."""
    courses = [course for item in desk.shortages("major_required") for course in item.courses]
    general = [course for item in desk.shortages("general") for course in item.courses if course.next_term or course.status in ("retake", "behind")]   # 디지털문해력처럼 이름이 정해진 필수 교양
    again = [course for course in courses if course.next_term and course.status == "retake"]
    first = [course for course in courses if course.next_term and course.status != "retake"]
    late = [course for course in courses if not course.next_term and course.status in ("retake", "behind")]

    def names(items) -> str:
        return desk.listed(course_ref(course.name, course.code, desk.lang) for course in items)

    major = desk.shortage("major")
    unsure = major.courses if major and desk.unchecked("required_courses") else []   # 전공필수 목록을 확인하지 못한 입학연도
    return desk.join(
        desk.say("가장 먼저 다시 들을 과목은 F를 받은 전공필수 {courses}입니다.", courses=names(again)) if again else None,
        desk.say("그다음은 다음 학기에 열리는 전공필수 {courses}입니다.", courses=names(first)) if again and first
        else desk.join(desk.say("전공필수가 먼저입니다."), take_first(first, desk.progress, desk.lang)) if first else None,
        desk.say("편성 학기가 지났는데 아직 이수하지 않은 전공필수: {courses}.", courses=desk.listed(course.name for course in late) if brief else desk.planned(late)) if late else None,
        desk.say("아직 이수하지 않은 필수 교양: {courses}.", courses=desk.listed(course.name for course in general) if brief else desk.planned(general)) if general else None,
        None if brief else register_first([*courses, *general], desk.lang),
        desk.say("아직 듣지 않은 과목 가운데 2026학년도 편성표에 전공필수로 표시된 것은 {courses}입니다.", courses=names(unsure)) if unsure else None,
        desk.say("{year}학년도 입학생에게도 모두 필수인지는 학과에 확인하세요.", year=desk.record.profile.admission_year) if unsure else None,
        credit_cap(desk.progress, desk.lang),
    ) or None


def _track_note(desk, goals: Iterable[str]) -> str | None:
    """책자가 그 일을 어느 심화전공의 진로로 적었는지. 심화전공을 나누어 보지 않는 입학연도에는 적지 않는다."""
    if not any(item.student_id == desk.record.profile.id for item in COURSE_HISTORIES):
        return None
    goal = next((GOALS[name] for name in goals if GOALS[name].career), None)
    return desk.say(
        "교육과정 책자({page}쪽)는 {career} 진로를 {track}에 적어 두었습니다.", page=CAREER_PAGE, career=LABELS(goal.career, desk.lang),
        track=curriculum.track_label(curriculum.TRACKS[goal.track], desk.lang).split(": ", 1)[-1],
    ) if goal else None


def _open(desk, codes: Iterable[str]) -> tuple[list[str], list[str]]:
    """(아직 듣지 않은 과목의 코드, 권하지 않고 뺀 과목의 코드). 3학년이나 4학년이 될 학생에게 1학년 과목은 권하지 않는다. 졸업에 꼭 필요한 과목은 빼지 않는다."""
    needed = {course.code for item in desk.shortages("major_required", "general") for course in item.courses}
    senior = position_after(len(desk.progress.terms) + 1)[0] > 2
    kept: list[str] = []
    skipped: list[str] = []
    for step in courses_to_follow(desk.progress, codes):
        (kept if step.next_term or step.course.year > 1 or not senior or step.course.code in needed else skipped).append(step.course.code)
    return kept, skipped


def _suggest(desk, intro: str | None, codes: Sequence[str], skipped: Iterable[str], row) -> list:
    """과목을 권하는 문단들. 졸업에 필요한 총학점을 이미 채웠는지부터 적는다."""
    skipped = [
        course_ref(curriculum.course_name(code, desk.lang), planned_label(curriculum.COURSES[code].year, curriculum.COURSES[code].semester, desk.lang), desk.lang)
        for code in dict.fromkeys(skipped) if code not in codes
    ]
    return [
        _enough_credits(desk), intro, _follow_rows(desk, codes, row),
        desk.say("1학년 과목이라 권하지 않은 것: {courses}.", courses=desk.listed(skipped)) if skipped else None,
    ]


def _names(desk, fields: Iterable[str]) -> str:
    return desk.listed(LABELS(FIELDS[field].name, desk.lang) for field in fields)


def _following(desk, grades: list[FieldGrade], row) -> list:
    """성적이 좋은 분야부터 보아 이어서 들을 과목. 권할 과목이 둘보다 적거나 다음 학기에 들을 것이 없으면 다음 분야까지 본다. 가장 낮은 분야까지 내려가지는 않는다."""
    chosen: list[str] = []
    fields: list[str] = []
    skipped: list[str] = []
    for item in [item for item in grades if item.average > grades[-1].average] or grades:
        codes, left_out = _open(desk, FIELDS[item.field].codes)
        if codes:
            chosen, skipped, fields = [*chosen, *codes], [*skipped, *left_out], [*fields, item.field]
        if len(chosen) > 1 and any(map(desk.progress.can_take_next, chosen)):
            break
    if not chosen:
        return []
    return _suggest(desk, desk.join(
        desk.say("성적이 좋은 분야부터 차례로 보아, 들을 과목이 남은 분야를 골랐습니다.") if fields != [grades[0].field] else None,
        desk.say("{fields} 분야에서 이어서 들을 과목입니다.", fields=_names(desk, fields)),
    ), chosen, skipped, row)


def _in_fields(desk, groups: Iterable[Iterable[str]], row) -> list:
    """고른 분야에서 이어서 들을 과목. 남은 과목이 없으면 없다고 적고 다음 분야를 본다."""
    empty: list[str] = []
    for group in map(tuple, groups):
        codes, skipped = _open(desk, [code for field in group for code in FIELDS[field].codes])
        none = desk.say("{fields} 분야에서 더 들을 과목은 없습니다.", fields=_names(desk, empty)) if empty else None
        if codes:
            return _suggest(desk, desk.join(none, desk.say("{fields} 분야에서 이어서 들을 과목입니다.", fields=_names(desk, group))), codes, skipped, row)
        empty.extend(group)
    return [desk.say("{fields} 분야에서 더 들을 과목은 없습니다.", fields=_names(desk, empty))]


def _same_side(desk, by_hand: bool, grades: list[FieldGrade], row) -> list:
    """설계·실습이 든 과목이나 이론만 있는 과목 가운데 이어서 들을 것."""
    codes, skipped = _open(desk, [course.code for course in curriculum.MAJOR_COURSES if any(curriculum.hours(course.code)[1:]) == by_hand])
    intro = desk.say("설계·실습이 든 과목 가운데 이어서 들을 것입니다.") if by_hand else desk.say("이론만 있는 과목 가운데 이어서 들을 것입니다.")
    return _suggest(desk, intro, codes, skipped, row) if codes else _following(desk, grades, row) if grades else []


def _careers(desk, grades: list[FieldGrade]) -> tuple[str | None, tuple[str, ...]]:
    """「내 적성에 맞는 진로가 뭐야?」 (책자가 적은 진로와 이어지는 분야 가운데 평점이 가장 높은 것, 그 분야들). 평점이 같으면 모두 적는다."""
    linked = [item for item in grades if FIELDS[item.field].careers]
    top = [item for item in linked if item.average == linked[0].average]
    if not top:
        return None, ()
    return desk.join(
        desk.say(
            "책자({page}쪽)의 진로와 이어지는 분야 가운데 성적이 가장 좋은 것은 {fields}입니다. 가까운 진로: {careers}. 성적만 보고 고른 것이니 참고만 하세요.",
            fields=desk.listed(_field(desk, item) for item in top), page=CAREER_PAGE,
            careers=desk.listed(dict.fromkeys(LABELS(name, desk.lang) for item in top for name in FIELDS[item.field].careers)),
        ),
        _beside_all(desk, top[0].average) if top[0].average < Decimal(average_text(desk.progress.average)) else None,
    ), tuple(item.field for item in top)


MOST_NAMED = 5   # 한 번에 답할 과목 이름의 수


def _after(desk, codes: list[str], grades: list[FieldGrade], row) -> list:
    """「자료구조 들었는데 다음에 뭐 들어?」 여럿을 말했으면 과목마다 적고, 이어서 들을 과목은 한 목록으로 묶는다."""
    lang, term = desk.lang, term_label(desk.progress.next_term, desk.lang)
    passed = {same_course(attempt.code): attempt for attempt in desk.progress.passed if attempt.code}
    seen = {same_course(attempt.code): attempt for attempt in desk.progress.attempts if attempt.code}
    first: list[str] = []
    opened: list[str] = []
    plain: list[str] = []
    told: list[str | None] = []
    for code in codes:
        name = seen[code].name(lang) if code in seen else curriculum.course_name(code, lang)   # 이름이 바뀐 과목은 성적표에 적힌 이름으로 부른다.
        before = curriculum.PREREQUISITES.get(code)
        after = [later for later, needs in curriculum.PREREQUISITES.items() if needs == code]
        failed = code in seen and code not in passed
        if code in passed:
            told.append(desk.say("{course} 성적은 {grade}입니다.", course=name, grade=passed[code].grade))
        elif failed:
            first.append(code)
            soon = curriculum.COURSES[code].semester == desk.progress.next_term[1]
            told.append(desk.say(
                "{course} 성적은 F라서 이수한 것으로 세지 않습니다. 다음 학기({term})에 열리니 그 과목부터 다시 들으세요." if soon else "{course} 성적은 F라서 이수한 것으로 세지 않습니다. 다시 들어야 하는데, 다음 학기({term})에는 열리지 않습니다.",
                course=name, term=term,
            ))
        elif before and before not in passed:
            first.extend((before, code))
            told.append(desk.say(
                "기록에는 아직 {course} 과목을 이수한 것으로 나오지 않습니다. 이 과목은 {before} 과목을 먼저 이수해야 들을 수 있으니 {before} 과목부터 들으세요.", course=name, before=curriculum.course_name(before, lang),
            ))
        else:
            first.append(code)
            told.append(
                desk.say("기록에는 아직 {course} 과목을 이수한 것으로 나오지 않습니다. 그 과목부터 들으세요.", course=name) if curriculum.COURSES[code].semester == desk.progress.next_term[1]
                else desk.say("기록에는 아직 {course} 과목을 이수한 것으로 나오지 않습니다. 이 과목은 다음 학기({term})에 열리지 않습니다.", course=name, term=term)
            )
        done, left = [item for item in after if item in passed], [item for item in after if item not in passed]
        told.extend((
            desk.say("{course} 과목을 먼저 이수해야 들을 수 있는 {next} 과목도 이미 이수했습니다.", course=name, next=desk.listed(map(desk.course_name, done))) if done else None,
            (desk.say("{next} 과목은 {course} 과목을 먼저 이수해야 하는데, 그 조건은 이미 채웠습니다.", course=name, next=desk.listed(map(desk.course_name, left))) if code in passed
             else desk.say("{next} 과목은 {course} 과목을 먼저 이수해야 들을 수 있습니다.", course=name, next=desk.listed(map(desk.course_name, left)))) if left else None,
        ))
        opened.extend(left)
        if not after:
            plain.append(name)
    fields = list(dict.fromkeys(FIELD_OF[code] for code in codes if code in FIELD_OF))
    kept, skipped = _open(desk, [code for field in fields for code in FIELDS[field].codes])
    follow = list(dict.fromkeys((*first, *opened, *kept)))
    intro = desk.say("{fields} 분야에서 이어서 들을 과목입니다.", fields=_names(desk, fields)) if fields else desk.say("이어서 들을 과목입니다.")
    return [
        desk.join(*told, desk.say("{course} 과목을 먼저 이수해야 들을 수 있는 과목은 책자에 없습니다.", course=desk.listed(plain)) if plain else None),
        desk.join(*(_again_one(desk, code) for code in codes)) or None,
        *(_suggest(desk, intro, follow, skipped, row) if follow else [
            desk.say("{fields} 분야에서 더 들을 과목은 없습니다.", fields=_names(desk, fields)) if fields else None, *(_following(desk, grades, row) if grades else []),
        ]),
    ]


def advise(desk, row) -> list:
    """답의 문단들. 첫 문단이 결론이다. row는 목록 한 줄을 만드는 것이다(record_answer.Row)."""
    asked = guess_advice(desk.message, desk.kind)
    made_by = desk.say("분야는 학교가 정한 것이 아니라 아이오가 과목 이름과 책자의 해설을 보고 나누었습니다.")
    grades = field_grades(desk.progress)
    if asked.kind == "goal":
        codes = list(dict.fromkeys(code for name in asked.names for code in GOALS[name].codes))
        goal = desk.listed(LABELS(GOALS[name].name, desk.lang) for name in asked.names)
        taken = [attempt for attempt in desk.progress.recognized if same_course(attempt.code) in codes and attempt.grade != "F"]
        low = [attempt for attempt in taken if attempt.grade in LOW]
        left = _follow_rows(desk, codes, row)
        return [
            desk.join(
                desk.say("아직 더 들을 과목이 있습니다.") if left and asked.enough else None,
                desk.say("{goal}에 도움이 되는 {count}과목 가운데 {taken}과목을 이수했습니다.", goal=goal, count=len(codes), taken=len(taken)) if taken
                else desk.say("{goal}에 도움이 되는 과목은 {count}개이고, 아직 이수한 과목은 없습니다.", goal=goal, count=len(codes)),
                desk.say("이어서 들을 과목입니다.") if left else desk.say("여기서 더 들을 과목은 없습니다."),
            ),
            left, _retake_first(desk, listing=False), _enough_credits(desk) if left else None, desk.join(
                desk.say("이수한 과목: {courses}.", courses=desk.listed(f"{item.name(desk.lang)} {item.grade}" for item in taken)),
                *((desk.say("C+ 이하인 과목은 재수강할 수 있습니다."), _opens_next(desk, low)) if low else ()),
            ) if taken else None,
            _required_first(desk, brief=True), _track_note(desk, asked.names), desk.say("과목은 아이오가 책자의 교과목 해설을 보고 골랐습니다."),
        ]
    named_courses = [code for code in dict.fromkeys(map(same_course, asked.names)) if code in curriculum.COURSES] if asked.kind == "after" else []
    if named_courses:
        rest = [curriculum.course_name(code, desk.lang) for code in named_courses[MOST_NAMED:]]
        return [*_after(desk, named_courses[:MOST_NAMED], grades, row), desk.say("한 번에 {count}과목까지만 봅니다. 따로 물어보세요: {courses}.", count=MOST_NAMED, courses=desk.listed(rest)) if rest else None, _retake_first(desk, listing=False), _required_first(desk, brief=True), made_by]
    if asked.kind == "practice":
        lecture, practice = practice_grades(desk.progress)
        if lecture is None or practice is None:
            return [desk.say("이론 과목과 설계·실습 과목을 견줄 만큼 들은 전공 과목이 아직 적습니다."), _field_rows(desk, grades, row), *(_following(desk, grades, row) if asked.courses and grades else [])]
        pair = dict(lecture=lecture.average, practice=practice.average)
        return [
            desk.join(
                desk.say("설계·실습이 든 과목과 이론만 있는 과목의 평점평균이 {gpa}로 같습니다.", gpa=lecture.average) if lecture.average == practice.average
                else desk.say("설계·실습이 든 과목의 평점평균이 더 높습니다({practice}). 이론만 있는 과목은 {lecture}입니다.", **pair) if practice.average > lecture.average
                else desk.say("이론만 있는 과목의 평점평균이 더 높습니다({lecture}). 설계·실습이 든 과목은 {practice}입니다.", **pair),
                _gap(desk, max(pair.values()), min(pair.values())),
            ),
            [
                row(desk.listed(f"{attempt.name(desk.lang)} {attempt.grade}" for attempt in side.attempts), desk.say(label))
                for label, side in (("설계·실습이 든 과목", practice), ("이론만 있는 과목", lecture))
            ],
            *([
                *(_following(desk, grades, row) if lecture.average == practice.average and grades else _same_side(desk, practice.average > lecture.average, grades, row)),
                _retake_first(desk, listing=False), _required_first(desk, brief=True),
            ] if asked.courses else []),
            desk.say("이론과 설계·실습은 책자(406쪽)의 과목별 시간표로 나누었습니다. 전공 과목만 견주고 수학과 교양은 세지 않았습니다. 이름이 바뀐 전공 과목은 지금의 과목으로 보고, 시간표가 없는 과목은 뺐습니다."),
        ]
    if not grades:
        return [desk.say("잘하는 분야를 가릴 만큼 들은 과목이 아직 적습니다. 한 분야에서 두 과목은 들어야 견줍니다."), _required_first(desk)]
    if asked.kind == "compare":
        named = [item for item in grades if item.field in asked.names]
        few = _few(desk, [name for name in asked.names if name not in {item.field for item in named}])

        def courses(*groups: Iterable[str]) -> list:
            return [*_in_fields(desk, groups, row), _retake_first(desk, listing=False), _required_first(desk, brief=True)] if asked.courses else []

        if len(named) < 2:
            return [desk.join(desk.say("아직 견주기 어렵습니다. 한 분야에서 두 과목은 들어야 평점을 견줍니다."), few), _field_rows(desk, named, row), *courses(asked.names), made_by]
        top = [item for item in named if item.average == named[0].average]
        return [
            desk.join(desk.say("평점이 더 높은 분야는 {field}입니다.", field=_field(desk, named[0])) if len(top) == 1 else desk.say("{fields} 분야의 평점이 같습니다.", fields=desk.listed(_field(desk, item) for item in top)),
                      _gap(desk, named[0].average, named[1].average), few),
            _field_rows(desk, named, row), *courses([item.field for item in top], *([item.field] for item in named if item not in top)), made_by,
        ]
    if asked.kind == "field":
        codes, name = FIELDS[asked.names[0]].codes, LABELS(FIELDS[asked.names[0]].name, desk.lang)
        item = next((item for item in grades if item.field == asked.names[0]), None)
        left = _follow_rows(desk, codes, row)
        return [
            desk.join(desk.say("{field} 분야의 평점평균은 {gpa}입니다.", field=name, gpa=item.average), _beside_all(desk, item.average)) if item else _few(desk, asked.names),
            _field_rows(desk, [item], row) if item else None, _again(desk, codes, asked.names[:1]),
            desk.say("{fields} 분야에서 이어서 들을 과목입니다.", fields=name) if left else desk.say("{fields} 분야에서 더 들을 과목은 없습니다.", fields=name), left, _retake_first(desk, listing=False), _enough_credits(desk) if left else None, _required_first(desk, brief=True), made_by,
        ]
    if asked.without and (rest := [item for item in grades if item.field not in asked.without]):
        grades, left_out = rest, desk.say("{fields} 분야는 빼고 견주었습니다.", fields=desk.listed(LABELS(FIELDS[name].name, desk.lang) for name in asked.without))
    else:
        left_out = None
    best = [item for item in grades if item.average == grades[0].average]
    worst = [item for item in grades if item.average == grades[-1].average < grades[0].average]
    high = desk.say("성적이 가장 좋은 분야는 {fields}입니다.", fields=desk.listed(_field(desk, item) for item in best))
    low = desk.say("가장 낮은 분야는 {fields}입니다.", fields=desk.listed(_field(desk, item) for item in worst)) if worst else None
    once = _taken_once(desk)
    if asked.kind == "weakness" and worst:
        codes = [code for item in worst for code in FIELDS[item.field].codes]
        left = [] if _low_gpa(desk) else _follow_rows(desk, codes, row)   # 평점이 졸업 기준보다 낮으면 못하는 분야의 새 과목을 권하지 않는다.
        return [
            desk.join(low, high, left_out, once), None if asked.courses else _field_rows(desk, grades, row),
            _again(desk, codes, [item.field for item in worst]), _retake_first(desk, listing=False),
            desk.say("{fields} 분야에서 이어서 들을 과목입니다.", fields=desk.listed(LABELS(FIELDS[item.field].name, desk.lang) for item in worst)) if left else None, left,
            _enough_credits(desk) if left else None, _required_first(desk), made_by,
        ]
    instead = {
        "goal": desk.say("말씀하신 일에 맞춰 골라 둔 과목 목록은 아직 없습니다. 아래 과목은 그 일과 관계없이 성적만 보고 골랐습니다."),
        "after": desk.say("말씀하신 과목은 컴퓨터공학전공 과목 목록에서 찾지 못했습니다. 대신 성적을 보고 답합니다."),
    }.get(asked.unnamed or asked.kind if asked.kind == "after" else asked.unnamed)
    career, near = _careers(desk, grades) if asked.careers else (None, ())
    if career:
        # 물은 것은 진로다. 진로부터 적고, 그 진로와 이어지는 분야의 과목을 권한다.
        return [career, desk.join(high, low, once), _retake_first(desk), *_in_fields(desk, [near], row), _required_first(desk, brief=True), made_by]
    return [
        desk.join(instead, high, low, left_out, once), *([] if asked.courses else [_field_rows(desk, grades, row)]),
        _retake_first(desk), *_following(desk, grades, row), _required_first(desk), made_by,
    ]

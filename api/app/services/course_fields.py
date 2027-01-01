"""과목을 분야로 묶고, 분야마다 성적을 세어 이어서 들을 과목을 고른다.

서점에서 지금까지 산 책을 서가별로 세어 보고, 가장 많이 읽은 서가의 다음 권을 권하는 것과 같다.
분야는 학교가 나눈 것이 아니라 팀이 과목 이름과 책자의 교과목 해설(418~431쪽)을 보고 묶은 것이다. 답에도 그렇게 적는다.
성적은 재수강으로 취소되지 않은 기록만 센다. 들을 수 있는지는 편성 학기, 학년, 선수과목으로 따진다(Progress.can_take_next).
"""

from dataclasses import dataclass
from decimal import Decimal

from app.services import curriculum_ce as curriculum
from app.services.course_diagnosis import average_text
from app.services.student_record import Attempt, Progress, grade_average, same_course


@dataclass(frozen=True)
class Field:
    """과목을 묶은 분야. name은 이름표(record_phrases.LABELS)의 열쇠다."""

    name: str
    codes: tuple[str, ...]
    careers: tuple[str, ...] = ()   # 책자(408쪽)가 적은 진로 가운데 이 분야의 과목과 가까운 것. 팀이 이었다


@dataclass(frozen=True)
class Goal:
    """하고 싶은 일과 그에 도움이 되는 전공 과목. career는 책자(408쪽)가 적은 진로의 이름이고, 책자에 없는 일이면 None이다."""

    name: str
    codes: tuple[str, ...]
    career: str | None = None
    track: str | None = None   # 그 진로가 적힌 심화전공


FIELDS: dict[str, Field] = {
    "programming": Field("프로그래밍·알고리즘", ("GA3002", "GA3003", "GA3004", "GA3005", "GA3010", "GA3006", "GA3019", "GA3042")),
    "web_app": Field("웹·앱", ("GA3007", "GA3008", "GA3017", "GA3018", "GA3027", "GA3035"), ("프론트엔드개발자", "애플리케이션개발자", "서버개발자")),
    "math": Field("수학", ("LA0500", "LA0513", "LA0514", "LA0515", "GA3043")),
    "system": Field("시스템·네트워크", ("GA3001", "GA3009", "GA3013", "GA3014", "GA3015", "GA3020", "GA3021", "GA3022", "GA3029", "GA3030", "GA3034", "GA3040", "GA3041"), ("서버개발자", "클라우드개발자", "임베디드개발자")),
    "ai_media": Field("인공지능·그래픽", ("GA3012", "GA3016", "GA3023", "GA3024", "GA3025", "GA3031", "GA3032", "GA3036", "GA3037", "GA3038"), ("인공지능개발자", "데이터사이언티스트", "게임개발자", "가상현실개발자")),
    "project": Field("프로젝트", ("GA3011", "GA3026", "GA3028", "GA3033", "GA3039")),
}

# 과목은 책자의 교과목 해설(418~431쪽)을 보고 팀이 골랐다. 진로 이름과 심화전공은 책자(408쪽)의 표 그대로다.
CAREER_PAGE = "408"
GOALS: dict[str, Goal] = {
    "server": Goal("백엔드·서버 개발", ("GA3005", "GA3007", "GA3013", "GA3017", "GA3020", "GA3021", "GA3041"), "서버개발자", "system_software"),
    "cloud": Goal("클라우드 개발", ("GA3013", "GA3017", "GA3020", "GA3021", "GA3030", "GA3041"), "클라우드개발자", "system_software"),
    "embedded": Goal("임베디드 개발", ("GA3002", "GA3009", "GA3013", "GA3014", "GA3015", "GA3020", "GA3029", "GA3040"), "임베디드개발자", "system_software"),
    "frontend": Goal("프론트엔드·웹 개발", ("GA3008", "GA3017", "GA3018", "GA3027"), "프론트엔드개발자", "application_software"),
    "app": Goal("앱 개발", ("GA3005", "GA3007", "GA3018", "GA3027", "GA3035"), "애플리케이션개발자", "application_software"),
    "game": Goal("게임 개발", ("GA3010", "GA3018", "GA3019", "GA3031", "GA3038"), "게임개발자", "application_software"),
    "vr": Goal("가상현실 개발", ("GA3010", "GA3018", "GA3031", "GA3038"), "가상현실개발자", "application_software"),
    "ai": Goal("인공지능 개발", ("LA0513", "LA0515", "GA3004", "GA3012", "GA3025", "GA3032", "GA3036", "GA3037", "GA3043"), "인공지능개발자", "application_software"),
    "data": Goal("데이터 분석", ("LA0513", "LA0515", "GA3004", "GA3007", "GA3012", "GA3024", "GA3025"), "데이터사이언티스트", "application_software"),
    "security": Goal("보안", ("GA3013", "GA3020", "GA3021", "GA3022", "GA3040")),
    "fullstack": Goal("풀스택 개발", ("GA3005", "GA3007", "GA3008", "GA3013", "GA3017", "GA3018", "GA3020", "GA3021", "GA3026", "GA3027", "GA3041")),   # 백엔드와 프론트엔드의 과목에 소프트웨어공학을 더한 것
}
FIELD_OF = {code: name for name, field in FIELDS.items() for code in field.codes}
ENOUGH = 2  # 과목 하나의 성적으로는 그 분야를 잘한다고 말하지 않는다.


@dataclass(frozen=True)
class FieldGrade:
    """한 분야에서 들은 과목과 그 평점평균(화면에 보이는 두 자리)."""

    field: str
    attempts: tuple[Attempt, ...]
    average: Decimal


def _average(attempts) -> Decimal:
    return Decimal(average_text(grade_average((attempt.grade, attempt.credits) for attempt in attempts)))


def field_grades(progress: Progress) -> list[FieldGrade]:
    """과목을 둘 이상 들은 분야를 평점이 높은 차례로. 평점이 같으면 더 많이 들은 분야가 앞이다."""
    grouped: dict[str, list[Attempt]] = {}
    for attempt in progress.recognized:
        if field := FIELD_OF.get(same_course(attempt.code)):
            grouped.setdefault(field, []).append(attempt)
    found = [FieldGrade(field, tuple(attempts), _average(attempts)) for field, attempts in grouped.items() if len(attempts) >= ENOUGH]
    return sorted(found, key=lambda item: (-item.average, -len(item.attempts), list(FIELDS).index(item.field)))


def taken_once(progress: Progress) -> dict[str, Attempt]:
    """과목을 하나만 들어 견주지 않는 분야와 그 과목. 「가장 낮은 분야」를 말할 때 F 하나가 숨지 않게 함께 적는다."""
    grouped: dict[str, list[Attempt]] = {}
    for attempt in progress.recognized:
        if field := FIELD_OF.get(same_course(attempt.code)):
            grouped.setdefault(field, []).append(attempt)
    return {field: attempts[0] for field, attempts in grouped.items() if len(attempts) < ENOUGH}


def practice_grades(progress: Progress) -> tuple[FieldGrade | None, FieldGrade | None]:
    """이론만 있는 전공 과목과 설계·실습 시간이 있는 전공 과목의 평점. 둘 미만을 들었으면 그쪽은 None이다."""
    sides: tuple[list[Attempt], list[Attempt]] = ([], [])
    for attempt in progress.recognized:
        if (code := same_course(attempt.code)) in curriculum.COURSES and attempt.kind.startswith("major"):
            sides[any(curriculum.hours(code)[1:])].append(attempt)
    lecture, practice = (FieldGrade(name, tuple(side), _average(side)) if len(side) >= ENOUGH else None for name, side in zip(("lecture", "practice"), sides))
    return lecture, practice


@dataclass(frozen=True)
class NextCourse:
    """이어서 들을 과목. 선수과목을 아직 못 마쳤으면 waits_for에 그 과목 코드가 있다."""

    course: curriculum.Course
    next_term: bool
    waits_for: str | None


def courses_to_follow(progress: Progress, codes) -> list[NextCourse]:
    """아직 이수하지 않은 과목을 다음 학기에 들을 수 있는 것부터, 그다음은 편성 학년과 학기 차례로."""
    passed = {same_course(attempt.code) for attempt in progress.passed}
    found = []
    for code in codes:
        if code in passed or code not in curriculum.COURSES:
            continue
        before = curriculum.PREREQUISITES.get(code)
        found.append(NextCourse(curriculum.COURSES[code], progress.can_take_next(code), before if before and before not in passed else None))
    return sorted(found, key=lambda item: (not item.next_term, item.waits_for is not None, item.course.year, item.course.semester, item.course.code))

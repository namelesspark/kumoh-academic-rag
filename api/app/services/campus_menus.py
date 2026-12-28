"""학교 식당 여섯 곳의 한 주 식단을 읽어, 지도의 학생회관과 생활관에 보여 줄 모양으로 바꾼다.

하는 일은 넷이다.

1. 읽기: 학교가 공개한 식단 쪽 여섯 장(학생회관의 정찬식당·일품식당·분식당, 생활관의 푸름관·오름관 1동·
   오름관 3동 식당)에서 한 주의 식단표를 읽는다. 주는 늘 월요일로 정해 묻는다. 그냥 열면 일요일에는 다음 주
   식단이 나와서 그날 식단을 볼 수 없다(2026-12-27 확인).
2. 나누기: 칸에 적힌 줄을 음식과 음식이 아닌 말(배식 시간, 값, 행사 이름, 「미운영」)로 나눈다. 글을 보태거나
   짐작하지 않는다. 식단표의 모양이 아는 것과 다르면 그 쪽은 쓰지 않고, 화면은 학교 식단 쪽의 주소로 안내한다.
3. 아껴 읽기: 하루 안에 읽은 식단이 있으면 학교 사이트에 묻지 않고, 한 번 물은 뒤 30분 동안은 다시 묻지 않는다.
   읽은 지 하루가 넘은 식단은 그 주가 끝날 때까지 "이전 식단"이라고 밝히고 돌려준다.
4. 대신 읽은 식단 쓰기: 운영 서버는 해외에 있어 학교 사이트에 연결되지 않는다. 공지와 같은 방법으로, 한국에
   있는 컴퓨터가 이 파일의 읽기 코드로 식단을 읽어 저장소의 `notice-data` 브랜치에 올려 두고
   (`api/scripts/publish_campus_notices.py`) 서버는 그 파일을 먼저 본다. 올려 둔 파일도 직접 읽은 것과 같은
   규칙으로 다시 확인하고, 하나라도 맞지 않으면 통째로 버린다.

돼지고기 표시: 식단 쪽은 「*로 표시된 항목은 돈육이 포함된 메뉴입니다.」라고 적는다. 그런데 2026-12-27에 읽은
생활관 두 식당의 식단에는 돼지고기로 보이는 음식이 있어도 `*`가 하나도 없었다. 그래서 `*`가 없다는 것을
"돼지고기가 없다"로 바꿔 말하지 않는다(`PORK_UNMARKED`).

학교 사이트를 읽는 조건(2026-12-27 확인): https://www.kumoh.ac.kr/robots.txt 와 https://dorm.kumoh.ac.kr/robots.txt 는
파일 내려받기 주소와 입학 질의 게시판만 막는다. 식단 쪽은 막지 않는다. 요청마다 밝히는 이름, 제한 시간,
크기 제한은 공지를 읽을 때와 같다(`campus_notices.py`).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser

from app.schemas.campus_guide import GuideSource
from app.schemas.campus_menus import DAYS_IN_WEEK, Meal, MenuDay, MenuPlace, MenuWeek, NextWeekMenu
from app.services.building_names import place_in_building
# 학교 사이트에 요청을 보내는 규칙은 공지와 하나로 둔다. 이름·제한 시간을 고치면 식단에도 그대로 쓰인다.
from app.services.campus_notices import (
    MAX_CLOCK_SKEW_SECONDS, MAX_PAGE_BYTES, NoticeFetchError, _clean, _fetch_text,
)
from app.services.localize import Lang, Phrasebook


log = logging.getLogger(__name__)

KST = timezone(timedelta(hours=9))
ONE_WEEK = timedelta(days=DAYS_IN_WEEK)


# ---------------------------------------------------------------------------
# 식당 여섯 곳 (공식 페이지에서 확인한 것만)
# ---------------------------------------------------------------------------

CHECKED_ON = date(2026, 12, 27)


@dataclass(frozen=True)
class Cafeteria:
    """식당 한 곳. 식단 말고는 모두 사람이 공식 페이지와 대조해 적은 값이다."""

    id: str
    # 지도 자료의 건물 이름.
    building: str
    name: str
    room: str
    hours: str
    source: GuideSource


def _menu_page(title: str, url: str) -> GuideSource:
    return GuideSource(title=title, url=url, checked_on=CHECKED_ON)


# 자리를 대조한 쪽(2026-12-27):
# - 정찬 B106, 일품 B104, 분식 B101: 복지시설 안내 https://www.kumoh.ac.kr/ko/sub04_03_05_01.do
# - 푸름관 식당: 생활관 누리집의 관리동 안내 https://dorm.kumoh.ac.kr/dorm/sub020110.do 「푸름관식당(1층)」
# - 오름관 1동 식당: 오름관 1동 안내 https://dorm.kumoh.ac.kr/dorm/sub020107.do 「식당(정문 건너편 1층)」
# - 오름관 3동 식당: 오름관 3동 안내 https://dorm.kumoh.ac.kr/dorm/sub020109.do. 몇 층인지 적혀 있지 않아 적지 않는다.
#
# 운영 시간은 각 식단 쪽의 아래에 적힌 그대로다. 다른 공식 쪽과는 조금씩 다르다(2026-12-27).
# - 복지시설 안내: 정찬 11:30~14:00, 일품 석식 16:00~18:00.
# - 생활협동조합 운영시간 https://kitcoop.kumoh.ac.kr/kitcoop/sub0210.do: 학기 중은 식단 쪽과 같고 방학 정찬은 11:40~14:00.
# - 생활관 공동시설 이용안내 https://dorm.kumoh.ac.kr/dorm/sub0203.do: 오름관 1동 주말 중식 ~13:30, 석식 ~18:30.
# 오름관 3동의 방학 시간은 어디에도 없다. 그날의 실제 배식 시간은 학교가 식단표 칸에 적으면 끼니의 `note`로 나간다.
_PUREUM_AND_OREUM_1_HOURS = (
    "2학기: 중식 11:30~13:30(주말 12:00~13:00), 석식 17:00~19:00(주말 17:00~18:00). 방학: 중식 12:00~13:00, 석식 17:00~18:00"
)
_OREUM_3_HOURS = "2학기: 중식 11:30~13:30(주말 12:00~13:30), 석식 17:00~19:00(주말 17:00~18:30)"

CAFETERIAS: tuple[Cafeteria, ...] = (
    Cafeteria(
        id="union-set-meal", building="학생회관", name="정찬식당", room="학생회관 B106", hours="중식 11:30~13:30",
        source=_menu_page("정찬식당 식단", "https://www.kumoh.ac.kr/ko/restaurant02.do"),
    ),
    Cafeteria(
        id="union-a-la-carte", building="학생회관", name="일품식당", room="학생회관 B104",
        hours="중식 11:00~14:00, 석식 16:00~18:30",
        source=_menu_page("일품식당 식단", "https://www.kumoh.ac.kr/ko/restaurant01.do"),
    ),
    Cafeteria(
        id="union-snack-bar", building="학생회관", name="분식당", room="학생회관 B101",
        hours="중식 11:00~14:00, 석식 16:00~18:30",
        source=_menu_page("분식당 식단", "https://www.kumoh.ac.kr/ko/restaurant04.do"),
    ),
    Cafeteria(
        id="dorm-pureum", building="생활관", name="푸름관 식당", room="생활관(관리동) 1층", hours=_PUREUM_AND_OREUM_1_HOURS,
        source=_menu_page("푸름관 식단", "https://dorm.kumoh.ac.kr/dorm/restaurant_menu01.do"),
    ),
    Cafeteria(
        id="dorm-oreum-1", building="생활관", name="오름관 1동 식당", room="오름관 1동 1층",
        hours=_PUREUM_AND_OREUM_1_HOURS,
        source=_menu_page("오름관 1동 식단", "https://dorm.kumoh.ac.kr/dorm/restaurant_menu02.do"),
    ),
    Cafeteria(
        id="dorm-oreum-3", building="생활관", name="오름관 3동 식당", room="오름관 3동", hours=_OREUM_3_HOURS,
        source=_menu_page("오름관 3동 식단", "https://dorm.kumoh.ac.kr/dorm/restaurant_menu03.do"),
    ),
)


def menu_address(place: Cafeteria, monday: date) -> str:
    """정한 주의 식단을 묻는 주소. 식단 쪽의 「이전 주」·「다음 주」 단추가 보내는 것과 같은 모양이다."""

    return f"{place.source.url}?mode=menuList&srDt={monday.isoformat()}"


# ---------------------------------------------------------------------------
# 식단표 읽기
# ---------------------------------------------------------------------------

WEEKDAYS = "월화수목금토일"
NO_MENU = "등록된 메뉴가 없"
NOTE_JOINER = " · "

MAX_NAME_CHARS = 30
MAX_LINE_CHARS = 100
MAX_NOTE_CHARS = 400
MAX_LINES_PER_CELL = 40
MAX_MEALS_PER_DAY = 12

_WEEK = re.compile(r"(\d{4})\.(\d{2})\.(\d{2}) ?~ ?(\d{4})\.(\d{2})\.(\d{2})")
_DAY_HEAD = re.compile(rf"([{WEEKDAYS}]) ?\((\d{{2}})\.(\d{{2}})\)")


class MenuFetchError(Exception):
    """받은 것이 아는 모양의 식단표가 아니거나, 올려 둔 식단 파일을 쓸 수 없다. 글은 쪽의 내용을 담지 않는다."""


@dataclass
class _Cell:
    """식단표의 칸 하나."""

    span: int
    name: str = ""
    lines: list[str] = field(default_factory=lambda: [""])


# 칸 안에서 줄을 새로 시작하는 태그.
_LINE_TAGS = frozenset({"p", "li", "ul", "ol", "br", "div"})


class _MenuPage(HTMLParser):
    """식단 쪽에서 표 밖의 글과, 표마다의 머리글·줄·칸을 모은다.

    칸 하나는 이렇게 생겼다(2026-12-27 학교 사이트, 여섯 쪽이 모두 같다).
        <td><p>중식</p><ul class="s-dot"><li>[정식: 6000원]</li><li>11:00~13:30</li><li>음식</li>…</ul></td>
    등록된 식단이 없는 주에는 <tr> 없이 `<td colspan="7">등록된 메뉴가 없습니다.</td>` 하나만 온다.
    칸 안의 글은 하나도 버리지 않는다. 목록보다 앞에 온 첫 <p>가 끼니 이름이고 나머지는 모두 줄이다.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.outside: list[str] = []
        self.tables: list[tuple[list[str], list[list[_Cell]]]] = []
        self._heads: list[str] | None = None
        self._rows: list[list[_Cell]] = []
        self._cell: _Cell | None = None
        self._in_body = self._in_head = self._in_list = self._in_name = self._skipping = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skipping = True
        elif tag == "table":
            self._heads, self._rows, self._cell = [], [], None
            self._in_body = self._in_head = False
        elif self._heads is None:
            return
        elif tag == "th" and not self._in_body:
            self._heads.append("")
            self._in_head = True
        elif tag == "tbody":
            self._in_body = True
        elif tag == "tr" and self._in_body:
            self._rows.append([])
            self._cell = None
        elif tag == "td" and self._in_body:
            if not self._rows:
                self._rows.append([])
            span = dict(attrs).get("colspan") or "1"
            self._cell = _Cell(span=int(span) if span.isdecimal() else 0)
            self._rows[-1].append(self._cell)
            self._in_list = self._in_name = False
        elif self._cell is not None and tag in _LINE_TAGS:
            empty = not (self._cell.name + "".join(self._cell.lines)).strip()
            self._in_list = self._in_list or tag in ("ul", "ol", "li")
            self._in_name = tag == "p" and empty and not self._in_list
            self._cell.lines.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skipping = False
        elif self._heads is None:
            return
        elif tag == "table":
            self.tables.append((self._heads, self._rows))
            self._heads, self._cell = None, None
        elif tag == "tbody":
            self._in_body, self._cell = False, None
        elif tag == "th":
            self._in_head = False
        elif tag == "td":
            self._cell = None
        elif self._cell is not None and tag in _LINE_TAGS:
            self._in_name = False
            self._cell.lines.append("")

    def handle_data(self, data: str) -> None:
        if self._skipping:
            return
        if self._heads is None:
            self.outside.append(data)
        elif self._in_head:
            self._heads[-1] += data
        elif self._cell is not None and self._in_name:
            self._cell.name += data
        elif self._cell is not None:
            self._cell.lines[-1] += data


def _shown_monday(outside: str, heads: list[tuple[str, int, int]]) -> date:
    """식단표가 다루는 주의 월요일.

    머리글에는 해가 없다(「금(01.01)」). 해는 쪽에 적힌 주(「2026.12.28 ~ 2027.01.03」)에서 읽고, 그 주의 일곱
    날이 머리글의 요일·날짜와 모두 같을 때만 받는다. 오늘 날짜로 해를 짐작하지 않는다.
    """

    found = set()
    for numbers in _WEEK.findall(outside):
        try:
            first, last = date(*map(int, numbers[:3])), date(*map(int, numbers[3:]))
        except ValueError:
            continue
        days = [first + timedelta(days=number) for number in range(DAYS_IN_WEEK)]
        if first.weekday() == 0 and last == days[-1] and heads == [
            (WEEKDAYS[day.weekday()], day.month, day.day) for day in days
        ]:
            found.add(first)
    if len(found) != 1:
        raise MenuFetchError("week and day heads disagree")

    return found.pop()


def parse_menu_page(page: str) -> tuple[date, tuple[MenuDay, ...]]:
    """식단 쪽(HTML)에서 그 주의 월요일과 날마다의 식단을 꺼낸다. 등록된 식단이 없으면 날이 하나도 없다.

    모양이 하나라도 다르면 `MenuFetchError`를 올린다. 어느 날의 음식인지 모르는 식단은 보여 주지 않는다.
    """

    parser = _MenuPage()
    parser.feed(page)
    parser.close()

    menus = []
    for heads, rows in parser.tables:
        matched = [_DAY_HEAD.fullmatch(_clean(head)) for head in heads]
        if len(matched) == DAYS_IN_WEEK and all(matched):
            menus.append(([(head[1], int(head[2]), int(head[3])) for head in matched], rows))
    if len(menus) != 1:
        raise MenuFetchError("no menu table")
    heads, rows = menus[0]
    monday = _shown_monday(_clean(" ".join(parser.outside)), heads)

    rows = [row for row in rows if row]
    if len(rows) == 1 and len(rows[0]) == 1 and NO_MENU in " ".join([rows[0][0].name, *rows[0][0].lines]):
        return monday, ()
    if not rows or any(len(row) != DAYS_IN_WEEK or any(cell.span != 1 for cell in row) for row in rows):
        raise MenuFetchError("unknown menu rows")

    days = []
    for number in range(DAYS_IN_WEEK):
        meals = [meal for row in rows for meal in _meals_in(row[number])]
        if len(meals) > MAX_MEALS_PER_DAY:
            raise MenuFetchError("too many meals")
        days.append(MenuDay(date=monday + timedelta(days=number), meals=meals))

    return monday, tuple(days) if any(day.meals for day in days) else ()


# ---------------------------------------------------------------------------
# 칸에 적힌 줄을 음식과 말로 나누기
# ---------------------------------------------------------------------------

MEAL_TIMES = ("조식", "중식", "석식")

# 칸에 음식 대신 적히는 휴일 이름(띄어쓰기를 뺀 꼴)과 그 영어·중국어. 2026-12-25의 정찬식당 칸에는 「크리스마스」만 있었다.
HOLIDAYS: dict[str, tuple[str, str]] = {
    "신정": ("New Year's Day", "元旦"),
    "새해": ("New Year's Day", "元旦"),
    "설날": ("Lunar New Year", "春节"),
    "설연휴": ("Lunar New Year holiday", "春节假期"),
    "설날연휴": ("Lunar New Year holiday", "春节假期"),
    "삼일절": ("Independence Movement Day", "三一节"),
    "어린이날": ("Children's Day", "儿童节"),
    "부처님오신날": ("Buddha's Birthday", "佛诞日"),
    "석가탄신일": ("Buddha's Birthday", "佛诞日"),
    "근로자의날": ("Labor Day", "劳动节"),
    "노동절": ("Labor Day", "劳动节"),
    "현충일": ("Memorial Day", "显忠日"),
    "제헌절": ("Constitution Day", "制宪节"),
    "광복절": ("Liberation Day", "光复节"),
    "추석": ("Chuseok", "中秋节"),
    "추석연휴": ("Chuseok holiday", "中秋节假期"),
    "개천절": ("National Foundation Day", "开天节"),
    "한글날": ("Hangeul Day", "韩文日"),
    "성탄절": ("Christmas Day", "圣诞节"),
    "크리스마스": ("Christmas Day", "圣诞节"),
    "공휴일": ("Public holiday", "公休日"),
    "대체공휴일": ("Substitute holiday", "替代公休日"),
    "임시공휴일": ("Temporary public holiday", "临时公休日"),
    "개교기념일": ("University anniversary", "校庆日"),
}

_TIME_RANGE = re.compile(r"(\d{1,2}:\d{2}) ?[~∼～〜–—-] ?(\d{1,2}:\d{2})")
# 배식 시간 줄에서 시각 곁에 올 수 있는 낱말. 다른 낱말이 있으면 「음식(11:00~14:00)」 같은 음식 줄로 본다.
_TIME_WORDS = frozenset({"배식", "시간", "배식시간", "운영시간", "이용시간", "이용가능시간", *MEAL_TIMES,
                         *(f"{meal}시간" for meal in MEAL_TIMES)})
_PRICE = re.compile(r"(?:(정식|가격|식대) ?:? ?)?(\d[\d,]*) ?원")
_CLOSED = re.compile(r"미 ?(?:운영|제공|실시)|(?:운영|제공|배식) ?(?:안 ?함|하지 ?않|없음|중단|중지)|휴무|휴업|휴점|휴관")
# 운영하지 않는다는 말뿐이고 까닭은 없는 줄(띄어쓰기와 기호를 뺀 꼴). `closed`와 같은 말이라 `note`에 되풀이하지 않는다.
_ONLY_CLOSED = re.compile(r"(?:식당|식사|배식|조식|중식|석식)*(?:미운영|미제공|미실시|휴무|휴업|휴점|휴관|운영안함)")


def _spaced_time(found: re.Match[str]) -> str:
    """시각은 `11:00~13:30` 꼴로 맞추고, 앞뒤 글자와 붙어 있으면 한 칸 띄운다(「배식시간12:00~13:00」)."""

    text, start, end = found.string, found.start(), found.end()
    before = " " if start and text[start - 1].isalnum() else ""
    after = " " if end < len(text) and text[end].isalnum() else ""
    return f"{before}{found[1]}~{found[2]}{after}"


def serving_times(meal: Meal) -> list[tuple[str, str]]:
    """끼니에 딸린 말에 적힌 시간들. 글자로 견줄 수 있게 「9:00」은 「09:00」으로 맞춘다."""

    return [(start.zfill(5), end.zfill(5)) for start, end in _TIME_RANGE.findall(meal.note or "")]


def _note_text(text: str) -> str:
    """음식이 아닌 말의 띄어쓰기와 숫자 모양만 맞춘다. 낱말은 바꾸지 않는다."""

    price = _PRICE.fullmatch(text)
    if price:
        won = f"{int(price[2].replace(',', '')):,}원"
        return f"{price[1]} {won}" if price[1] else won
    return re.sub(r"(?<=식당)(?=운영$)", " ", _TIME_RANGE.sub(_spaced_time, text))


def _as_note(line: str, name: str) -> str | None:
    """음식이 아닌 줄이면 그 말을, 음식이면 `None`을 돌려준다."""

    if line.startswith("[") and line.endswith("]"):
        return _note_text(line[1:-1].strip())
    if line.startswith(":"):
        return _note_text(line[1:].strip())
    if _CLOSED.search(line) or _PRICE.fullmatch(line) or line.replace(" ", "") in HOLIDAYS:
        return _note_text(line)
    # 「동계방학중식」처럼 끼니 이름으로 끝나는 줄은 그 끼니의 제목이다.
    if name in MEAL_TIMES and line.endswith(name):
        return line
    if _TIME_RANGE.search(line) and _TIME_WORDS.issuperset(re.findall(r"\w+", _TIME_RANGE.sub(" ", line))):
        return _note_text(line)
    return None


def _closes(line: str, name: str) -> bool:
    """이 끼니를 운영하지 않는다는 줄인지. 다른 끼니만 말하는 줄(중식 칸의 「석식 미운영」)은 아니다."""

    if not _CLOSED.search(line):
        return False
    mentioned = [meal for meal in MEAL_TIMES if meal in line]
    return not mentioned or name in mentioned


def _meals_in(cell: _Cell) -> list[Meal]:
    """칸 하나의 끼니. 빈 칸이면 없다.

    - 운영하지 않는다는 줄이 있고 다른 말이 하나를 넘지 않으면 `closed`다. 남은 말(「방학잘보내세요」)은 `note`에 둔다.
    - 배식 시간 같은 말이 음식 뒤에 다시 나오면 거기서 끼니를 나눈다. 일품식당 칸은 음식, 「16:30~18:30」, 음식의
      차례라서 뒤의 음식만 그 시간의 것이다.
    - 「11:00~11:40」 다음 줄의 「:일품식당운영」은 앞줄에 이어진 말이다.
    """

    name = _clean(cell.name)
    # 글자가 없는 줄은 빈 줄이거나 「______」 같은 구분선이다.
    lines = [line for line in map(_clean, cell.lines) if any(ch.isalnum() for ch in line)]
    if not lines:
        return []
    if not name or len(name) > MAX_NAME_CHARS:
        raise MenuFetchError("meal without a name")
    if len(lines) > MAX_LINES_PER_CELL or any(len(line) > MAX_LINE_CHARS for line in lines):
        raise MenuFetchError("menu cell too long")

    notes = [_as_note(line, name) for line in lines]
    if any(_closes(line, name) for line in lines) and notes.count(None) <= 1:
        said = [note or line for line, note in zip(lines, notes)
                if not _ONLY_CLOSED.fullmatch(re.sub(r"\W", "", note or line))]
        return [Meal(name=name, note=NOTE_JOINER.join(said) or None, closed=True, items=[])]

    parts: list[tuple[list[str], list[str]]] = [([], [])]
    for line, note in zip(lines, notes):
        said, items = parts[-1]
        if note is None:
            items.append(line)
        elif items:
            parts.append(([note], []))
        elif said and line.startswith(":"):
            said[-1] = f"{said[-1]} {note}"
        else:
            said.append(note)
    if len(parts) > 1 and not parts[-1][1]:
        # 음식이 뒤따르지 않는 끝의 말은 앞의 음식에 딸린 말이다.
        parts[-2][0].extend(parts.pop()[0])

    return [Meal(name=name, note=NOTE_JOINER.join(said) or None, closed=False, items=items) for said, items in parts]


# ---------------------------------------------------------------------------
# 학교 사이트에 묻기
# ---------------------------------------------------------------------------

Fetch = Callable[[str], Awaitable[str]]
Pause = Callable[[float], Awaitable[None]]

# 쪽과 쪽 사이, 그리고 오류를 받고 다시 묻기 전에 쉬는 시간. 식단을 올리는 쪽만 쉰다(`pause`를 준다).
PAGE_PAUSE_SECONDS = 1.0
RETRY_PAUSE_SECONDS = 3.0
# 한 번에 여러 쪽을 읽는 데 쓰는 시간. 넘으면 남은 식당은 다음 차례에 읽는다.
READ_BUDGET_SECONDS = 20.0


async def fetch_menu_page(url: str) -> str:
    """식단 쪽 하나를 받아 글자로 돌려준다."""

    return await _fetch_text(url, "text/html", MAX_PAGE_BYTES)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def korean_date(moment: datetime) -> date:
    """그 순간의 한국 날짜."""

    return moment.astimezone(KST).date()


def monday_of(day: date) -> date:
    """그날이 든 주의 월요일."""

    return day - timedelta(days=day.weekday())


@dataclass(frozen=True)
class WeekMenu:
    """한 식당의 한 주 식단. `days`가 비었으면 학교가 그 주의 식단을 등록하지 않은 것이다."""

    monday: date
    # 학교 사이트에서 읽은 시각.
    fetched_at: datetime
    days: tuple[MenuDay, ...]


# 식당 id → 월요일 → 그 주의 식단.
Weeks = Mapping[str, Mapping[date, WeekMenu]]


@dataclass
class MenuReading:
    """식단 쪽을 한 차례 읽은 결과."""

    weeks: dict[str, dict[date, WeekMenu]] = field(default_factory=dict)
    # 이번 주 식단을 읽지 못한 식당 id → 까닭. 까닭에는 쪽의 글이 들어가지 않는다.
    failed: dict[str, str] = field(default_factory=dict)


async def _read_week(place: Cafeteria, monday: date, fetch: Fetch, now: Callable[[], datetime], pause: Pause | None) -> WeekMenu:
    """한 식당의 한 주를 읽는다. 사이트가 오류로 답하면 한 번만 더 묻는다. 같은 쪽이 바로 다시 열리는 일이 있다."""

    address = menu_address(place, monday)
    try:
        page = await fetch(address)
    except NoticeFetchError:
        if pause is not None:
            await pause(RETRY_PAUSE_SECONDS)
        page = await fetch(address)
    try:
        shown, days = parse_menu_page(page)
    except MenuFetchError:
        raise
    except Exception as error:  # noqa: BLE001 - 깨진 HTML 하나 때문에 나머지 식당까지 읽지 못하면 안 된다
        raise MenuFetchError(f"unreadable page ({type(error).__name__})") from None
    if shown != monday:
        raise MenuFetchError("another week")

    return WeekMenu(monday=monday, fetched_at=now().astimezone(timezone.utc).replace(microsecond=0), days=days)


async def read_menus(
    places: Sequence[Cafeteria],
    today: date,
    *,
    fetch: Fetch = fetch_menu_page,
    now: Callable[[], datetime] = _utc_now,
    clock: Callable[[], float] = time.monotonic,
    next_week: bool = False,
    pause: Pause | None = None,
    budget_seconds: float = READ_BUDGET_SECONDS,
) -> MenuReading:
    """식당마다 오늘이 든 주의 식단을 하나씩 차례로 읽는다. `next_week`면 다음 주도 읽는다.

    한 쪽이 이상해도 나머지 식당은 읽는다. 다만 사이트에 아예 닿지 않으면 거기서 멈춘다. 닿지 않는 사이트에
    요청을 거듭 보내지 않고, 화면에서 기다리는 사람을 오래 붙잡지 않기 위해서다. 예외는 올리지 않는다.
    """

    this_monday = monday_of(today)
    mondays = (this_monday, this_monday + ONE_WEEK) if next_week else (this_monday,)
    reading = MenuReading()
    started = clock()
    asked = False
    stopped: str | None = None

    for place in places:
        for monday in mondays:
            if stopped is None and clock() - started >= budget_seconds:
                stopped = "out of time"
            if stopped is not None:
                if monday == this_monday:
                    reading.failed[place.id] = stopped
                break
            if asked and pause is not None:
                await pause(PAGE_PAUSE_SECONDS)
            asked = True
            try:
                week = await _read_week(place, monday, fetch, now, pause)
            except (MenuFetchError, NoticeFetchError) as error:
                reason = str(error)
            except Exception as error:  # noqa: BLE001 - 네트워크 오류는 종류가 많고, 어느 것이든 "닿지 않음"이다
                reason = stopped = type(error).__name__
            else:
                reading.weeks.setdefault(place.id, {})[monday] = week
                continue
            log.warning("식단 쪽을 읽지 못했습니다: %s %s (%s)", place.id, monday, reason)
            if monday == this_monday:
                reading.failed[place.id] = reason
            break

    return reading


def places_to_read(
    weeks: Weeks, today: date, now: datetime, max_age_seconds: float, places: Sequence[Cafeteria] = CAFETERIAS,
) -> list[Cafeteria]:
    """다시 읽을 식당. 오늘이 든 주의 식단이 없거나, 읽은 지 정한 시간이 지난 곳이다."""

    monday = monday_of(today)
    due = []
    for place in places:
        held = weeks.get(place.id, {}).get(monday)
        if held is None or not -MAX_CLOCK_SKEW_SECONDS <= (now - held.fetched_at).total_seconds() < max_age_seconds:
            due.append(place)

    return due


def usable_weeks(weeks: Weeks, today: date) -> dict[str, dict[date, WeekMenu]]:
    """이번 주와 다음 주만 남긴다. 다음 주는 식단이 있을 때만 남긴다(아직 등록 전인 것과 없는 것은 다르다)."""

    this_monday = monday_of(today)
    kept = {}
    for place_id, by_monday in weeks.items():
        usable = {monday: week for monday, week in by_monday.items()
                  if monday == this_monday or (monday == this_monday + ONE_WEEK and week.days)}
        if usable:
            kept[place_id] = usable

    return kept


def add_reading(weeks: Weeks, reading: MenuReading, today: date) -> dict[str, dict[date, WeekMenu]]:
    """가지고 있던 식단에 새로 읽은 것을 덮어쓴다. 이번에 읽지 못한 식당과 주는 가지고 있던 것이 그대로 남는다."""

    merged = {place_id: dict(by_monday) for place_id, by_monday in weeks.items()}
    for place_id, by_monday in reading.weeks.items():
        merged.setdefault(place_id, {}).update(by_monday)

    return usable_weeks(merged, today)


# ---------------------------------------------------------------------------
# 대신 읽어 올려 둔 식단
# ---------------------------------------------------------------------------

# 한국에 있는 컴퓨터가 올려 두는 식단의 주소. 공지 목록과 같은 브랜치의 다른 파일이다.
RELAY_URL = "https://raw.githubusercontent.com/namelesspark/kumoh-academic-rag/notice-data/campus-menus.json"
RELAY_VERSION = 1
MAX_RELAY_BYTES = 300_000
# 한 식당에 두는 주의 수(이번 주와 다음 주).
MAX_WEEKS_PER_PLACE = 2


def relay_payload(weeks: Weeks) -> dict:
    """올려 둘 식단의 모양. 식당의 이름·자리·시간은 넣지 않는다. 그것은 서버가 자기 표에서 붙인다."""

    return {
        "version": RELAY_VERSION,
        "places": [
            {
                "id": place_id,
                "weeks": [
                    {
                        "from": week.monday.isoformat(),
                        "fetched_at": week.fetched_at.astimezone(timezone.utc).isoformat(timespec="seconds"),
                        "days": [day.model_dump(mode="json") for day in week.days],
                    }
                    for week in sorted(by_monday.values(), key=lambda week: week.monday)
                ],
            }
            for place_id, by_monday in sorted(weeks.items())
        ],
    }


def _fields(value: object, *names: str) -> list:
    """정한 이름의 값만 들어 있는 묶음에서 값을 차례로 꺼낸다. 하나라도 빠지거나 남으면 받지 않는다."""

    if not isinstance(value, dict) or set(value) != set(names):
        raise MenuFetchError("relay menu fields")

    return [value[name] for name in names]


def _iso_date(value: object) -> date:
    """`2026-12-28` 꼴의 날짜만 받는다."""

    found = date.fromisoformat(value) if isinstance(value, str) else None
    if found is None or found.isoformat() != value:
        raise MenuFetchError("relay menu date")

    return found


def _relay_meal(value: object) -> Meal:
    """올려 둔 끼니 하나. 직접 읽을 때 만드는 글과 모양이 다르면 받지 않는다."""

    name, note, closed, items = _fields(value, "name", "note", "closed", "items")
    if not isinstance(name, str) or not isinstance(closed, bool) or not isinstance(items, list):
        raise MenuFetchError("relay meal")
    limits = [(name, MAX_NAME_CHARS), *((item, MAX_LINE_CHARS) for item in items)]
    if note is not None:
        limits.append((note, MAX_NOTE_CHARS))
    if len(items) > MAX_LINES_PER_CELL or any(
        not isinstance(text, str) or not text or len(text) > limit or text != _clean(text) for text, limit in limits
    ):
        raise MenuFetchError("relay meal text")

    return Meal(name=name, note=note, closed=closed, items=items)


def _relay_week(value: object) -> WeekMenu:
    start, read_at, days = _fields(value, "from", "fetched_at", "days")
    monday = _iso_date(start)
    fetched_at = datetime.fromisoformat(read_at) if isinstance(read_at, str) else None
    if fetched_at is None or fetched_at.tzinfo is None:
        raise MenuFetchError("relay menu time")
    if monday.weekday() != 0 or not isinstance(days, list) or len(days) not in (0, DAYS_IN_WEEK):
        raise MenuFetchError("relay menu week")

    found = []
    for number, day in enumerate(days):
        when, meals = _fields(day, "date", "meals")
        if _iso_date(when) != monday + timedelta(days=number):
            raise MenuFetchError("relay menu date")
        if not isinstance(meals, list) or len(meals) > MAX_MEALS_PER_DAY:
            raise MenuFetchError("relay menu meals")
        found.append(MenuDay(date=_iso_date(when), meals=[_relay_meal(meal) for meal in meals]))

    return WeekMenu(monday=monday, fetched_at=fetched_at, days=tuple(found))


def parse_relay_menus(text: str, places: Sequence[Cafeteria] = CAFETERIAS) -> dict[str, dict[date, WeekMenu]]:
    """올려 둔 식단(JSON 글자)을 확인해 꺼낸다. 하나라도 맞지 않으면 통째로 버린다."""

    known = {place.id for place in places}
    weeks: dict[str, dict[date, WeekMenu]] = {}
    try:
        version, listed = _fields(json.loads(text), "version", "places")
        # `True == 1`이라 종류까지 본다.
        if type(version) is not int or version != RELAY_VERSION:
            raise MenuFetchError("relay menu version")
        if not isinstance(listed, list) or not listed:
            raise MenuFetchError("relay menu places")
        for item in listed:
            place_id, found = _fields(item, "id", "weeks")
            if not isinstance(place_id, str) or place_id not in known or place_id in weeks:
                raise MenuFetchError("relay menu places")
            if not isinstance(found, list) or not 0 < len(found) <= MAX_WEEKS_PER_PLACE:
                raise MenuFetchError("relay menu weeks")
            weeks[place_id] = {week.monday: week for week in map(_relay_week, found)}
            if len(weeks[place_id]) != len(found):
                raise MenuFetchError("relay menu weeks")
    except MenuFetchError:
        raise
    except (ValueError, TypeError, OverflowError, RecursionError) as error:
        # JSON이 아니거나 날짜·모델 확인에서 걸린 경우다. 어느 것이든 "쓸 수 없는 파일"이다.
        raise MenuFetchError(f"relay menu unreadable ({type(error).__name__})") from None

    return weeks


async def fetch_relay_text() -> str:
    """올려 둔 식단을 받아 글자로 돌려준다."""

    return await _fetch_text(RELAY_URL, "application/json, text/plain", MAX_RELAY_BYTES)


# ---------------------------------------------------------------------------
# 읽어 둔 식단
# ---------------------------------------------------------------------------

# 이 시간 안에 읽은 식단은 지금 식단으로 친다. 식단은 주마다 바뀌고, 올리는 쪽은 세 시간마다 새로 읽는다.
LIVE_SECONDS = 24 * 60 * 60
# 올려 둔 식단을 다시 받는 간격.
RELAY_FRESH_SECONDS = 10 * 60
# 학교 사이트에 직접 물은 뒤 다시 묻기까지의 간격. 운영 서버에서는 늘 닿지 않으므로 넉넉히 둔다.
RETRY_SECONDS = 30 * 60

RelayFetch = Callable[[], Awaitable[str]]


@dataclass(frozen=True)
class MenuSnapshot:
    """지금 돌려줄 식단."""

    status: str
    fetched_at: datetime | None
    today: date
    weeks: Weeks


def _last_read(weeks: Weeks) -> datetime | None:
    return max((week.fetched_at for by_monday in weeks.values() for week in by_monday.values()), default=None)


class MenuFeed:
    """식단을 읽어 두었다가 돌려준다. 서버 하나에 하나만 둔다."""

    def __init__(
        self,
        fetch: Fetch | None = None,
        *,
        places: Sequence[Cafeteria] = CAFETERIAS,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = _utc_now,
        relay: RelayFetch | None = None,
    ) -> None:
        self._fetch = fetch or fetch_menu_page
        self._places = tuple(places)
        self._clock = clock
        self._now = now
        self._relay = relay
        # 올려 둔 식단과 직접 읽은 식단. 같은 주가 둘 다 있으면 나중에 읽은 쪽을 쓴다.
        self._relayed: Weeks = {}
        self._direct: Weeks = {}
        self._relay_tried_at: float | None = None
        self._tried_at: float | None = None
        self._lock: asyncio.Lock | None = None

    async def read(self) -> MenuSnapshot:
        """식단을 돌려준다. 오류를 올리지 않는다.

        올려 둔 식단을 먼저 보고, 하루 안에 읽은 이번 주 식단이 없는 식당만 학교 사이트에 직접 묻는다.
        """

        if self._relay_due() or self._direct_due():
            if self._lock is None:
                self._lock = asyncio.Lock()
            async with self._lock:
                if self._relay_due():
                    await self._refresh_relay()
                if self._direct_due():
                    await self._read_school()

        return self._snapshot()

    def _relay_due(self) -> bool:
        if self._relay is None:
            return False

        return self._relay_tried_at is None or self._clock() - self._relay_tried_at >= RELAY_FRESH_SECONDS

    def _missing(self) -> list[Cafeteria]:
        now = self._now()
        today = korean_date(now)
        return places_to_read(self._weeks(today), today, now, LIVE_SECONDS, self._places)

    def _direct_due(self) -> bool:
        if self._tried_at is not None and self._clock() - self._tried_at < RETRY_SECONDS:
            return False

        return bool(self._missing())

    async def _refresh_relay(self) -> None:
        """올려 둔 식단을 다시 받는다. 받지 못하거나 맞지 않으면 앞서 받은 것을 그대로 둔다."""

        self._relay_tried_at = self._clock()
        try:
            found = parse_relay_menus(await self._relay(), self._places)
            if (_last_read(found) - self._now()).total_seconds() > MAX_CLOCK_SKEW_SECONDS:
                raise MenuFetchError("relay menu from the future")
        except Exception as error:  # noqa: BLE001 - 어느 오류든 "이번에는 못 받음"이다
            log.warning("올려 둔 식단을 읽지 못했습니다 (%s)", type(error).__name__)
            return

        # 더 오래된 파일로 되돌아가지 않는다.
        held = _last_read(self._relayed)
        if held is None or _last_read(found) >= held:
            self._relayed = found

    async def _read_school(self) -> None:
        """이번 주 식단이 없는 식당을 학교 사이트에서 직접 읽는다. 다음 주는 묻지 않아 기다리는 시간을 줄인다."""

        self._tried_at = self._clock()
        today = korean_date(self._now())
        reading = await read_menus(self._missing(), today, fetch=self._fetch, now=self._now, clock=self._clock)
        self._direct = add_reading(self._direct, reading, today)

    def _weeks(self, today: date) -> dict[str, dict[date, WeekMenu]]:
        merged = {place_id: dict(by_monday) for place_id, by_monday in self._relayed.items()}
        for place_id, by_monday in self._direct.items():
            held = merged.setdefault(place_id, {})
            for monday, week in by_monday.items():
                if monday not in held or held[monday].fetched_at < week.fetched_at:
                    held[monday] = week

        return usable_weeks(merged, today)

    def _snapshot(self) -> MenuSnapshot:
        now = self._now()
        today = korean_date(now)
        weeks = self._weeks(today)
        found = [week for by_monday in weeks.values() for week in by_monday.values()]
        if not found:
            return MenuSnapshot(status="unavailable", fetched_at=None, today=today, weeks={})

        # 읽은 시각은 이번 주 식단의 것이다. 이번 주가 하나도 없을 때만 다음 주 식단의 시각을 쓴다.
        current = [week for week in found if week.monday == monday_of(today)] or found
        fetched_at = min(week.fetched_at for week in current)
        status = "live" if (now - fetched_at).total_seconds() < LIVE_SECONDS else "stale"
        return MenuSnapshot(status=status, fetched_at=fetched_at, today=today, weeks=weeks)


_FEED = MenuFeed(relay=fetch_relay_text)


async def get_menu_feed() -> MenuFeed:
    """식단을 건네는 공급 함수. 테스트는 이 자리에 가짜 전송을 쓰는 식단을 끼워 넣는다."""

    return _FEED


# ---------------------------------------------------------------------------
# 영어·중국어 (#116 화면 언어 설정)
# ---------------------------------------------------------------------------

PORK_MARK = "*"
PORK_MARKED = "* 돼지고기가 든 메뉴"
PORK_UNMARKED = "돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님)"

# 식당 이름과 시간, 끼니 이름, 식단표에서 본 말의 번역. 팀이 옮겼다. 음식 이름은 옮기지 않는다.
# `{time}`과 `{won}` 자리에는 식단표의 배식 시간과 값이 그대로 들어간다. 표에 없는 말은 한국어 그대로 나간다.
MENU_WORDS = Phrasebook({
    # 식당 이름과 출처 이름
    "정찬식당": ("Set-meal restaurant", "正餐餐厅"),
    "일품식당": ("À la carte restaurant", "单品餐厅"),
    "분식당": ("Snack bar", "小吃店"),
    "푸름관 식당": ("Pureum Hall cafeteria", "蔚蓝馆食堂"),
    "오름관 1동 식당": ("Oreum Hall 1 cafeteria", "攀升馆1栋食堂"),
    "오름관 3동 식당": ("Oreum Hall 3 cafeteria", "攀升馆3栋食堂"),
    "정찬식당 식단": ("Set-meal restaurant menu", "正餐餐厅菜单"),
    "일품식당 식단": ("À la carte restaurant menu", "单品餐厅菜单"),
    "분식당 식단": ("Snack bar menu", "小吃店菜单"),
    "푸름관 식단": ("Pureum Hall menu", "蔚蓝馆菜单"),
    "오름관 1동 식단": ("Oreum Hall 1 menu", "攀升馆1栋菜单"),
    "오름관 3동 식단": ("Oreum Hall 3 menu", "攀升馆3栋菜单"),
    # 운영 시간
    "중식 11:30~13:30": ("Lunch 11:30~13:30", "午餐 11:30~13:30"),
    "중식 11:00~14:00, 석식 16:00~18:30": ("Lunch 11:00~14:00, dinner 16:00~18:30", "午餐 11:00~14:00，晚餐 16:00~18:30"),
    _PUREUM_AND_OREUM_1_HOURS: (
        "Semester 2: lunch 11:30~13:30 (weekends 12:00~13:00), dinner 17:00~19:00 (weekends 17:00~18:00). "
        "Vacation: lunch 12:00~13:00, dinner 17:00~18:00",
        "第2学期：午餐 11:30~13:30（周末 12:00~13:00），晚餐 17:00~19:00（周末 17:00~18:00）。假期：午餐 12:00~13:00，晚餐 17:00~18:00",
    ),
    _OREUM_3_HOURS: (
        "Semester 2: lunch 11:30~13:30 (weekends 12:00~13:30), dinner 17:00~19:00 (weekends 17:00~18:30)",
        "第2学期：午餐 11:30~13:30（周末 12:00~13:30），晚餐 17:00~19:00（周末 17:00~18:30）",
    ),
    # 끼니와 차림의 이름
    "조식": ("Breakfast", "早餐"),
    "중식": ("Lunch", "午餐"),
    "석식": ("Dinner", "晚餐"),
    "일품요리": ("À la carte", "单品菜"),
    # 끼니에 딸린 말
    "배식시간 {time}": ("Served {time}", "供餐时间 {time}"),
    "{time} 정찬식당 운영": ("{time} at the set-meal restaurant", "{time} 正餐餐厅供餐"),
    "{time} 일품식당 운영": ("{time} at the à la carte restaurant", "{time} 单品餐厅供餐"),
    "{time} 분식당 운영": ("{time} at the snack bar", "{time} 小吃店供餐"),
    "정식 {won}원": ("Set meal {won} won", "套餐 {won}韩元"),
    "{won}원": ("{won} won", "{won}韩元"),
    "방학중식": ("Vacation lunch", "假期午餐"),
    "방학석식": ("Vacation dinner", "假期晚餐"),
    "동계방학중식": ("Winter vacation lunch", "寒假午餐"),
    "동계방학석식": ("Winter vacation dinner", "寒假晚餐"),
    "하계방학중식": ("Summer vacation lunch", "暑假午餐"),
    "하계방학석식": ("Summer vacation dinner", "暑假晚餐"),
    **HOLIDAYS,
    # 돼지고기 표시
    PORK_MARKED: ("* contains pork", "* 含猪肉"),
    PORK_UNMARKED: ("No pork marks on this menu (it may still contain pork)", "此菜单没有猪肉标记（不代表不含猪肉）"),
})
_WON = re.compile(r"\d[\d,]*(?=원)")


def _localize_note_part(text: str, lang: Lang) -> str:
    """끼니에 딸린 말 한 토막. 시각과 값을 빼고 표에서 찾은 뒤 다시 채운다. 표에 없으면 학교의 글 그대로다."""

    values = {}
    form = text
    for key, pattern in (("time", _TIME_RANGE), ("won", _WON)):
        found = pattern.search(form)
        if found:
            values[key] = found[0]
            form = f"{form[:found.start()]}{{{key}}}{form[found.end():]}"
    for wanted in (form, form.replace(" ", "")):
        if wanted in MENU_WORDS:
            return MENU_WORDS(wanted, lang).format(**values)

    return text


def localize_note(note: str | None, lang: Lang) -> str | None:
    if note is None or lang == "ko":
        return note

    return NOTE_JOINER.join(_localize_note_part(part, lang) for part in note.split(NOTE_JOINER))


def localize_days(days: Sequence[MenuDay], lang: Lang) -> list[MenuDay]:
    """끼니의 이름과 말만 옮긴다. 음식 이름은 학교가 적은 한국어 그대로다."""

    if lang == "ko":
        return list(days)

    return [
        day.model_copy(update={"meals": [
            meal.model_copy(update={"name": MENU_WORDS(meal.name, lang), "note": localize_note(meal.note, lang)})
            for meal in day.meals
        ]})
        for day in days
    ]


def _pork_note(weeks: Sequence[WeekMenu]) -> str | None:
    dishes = [item for week in weeks for day in week.days for meal in day.meals for item in meal.items]
    if not dishes:
        return None

    return PORK_MARKED if any(PORK_MARK in dish for dish in dishes) else PORK_UNMARKED


def _menu_week(monday: date) -> MenuWeek:
    return MenuWeek(monday=monday, sunday=monday + timedelta(days=DAYS_IN_WEEK - 1))


def menu_places(snapshot: MenuSnapshot, lang: Lang, places: Sequence[Cafeteria] = CAFETERIAS) -> list[MenuPlace]:
    """식당 여섯 곳을 응답 모양으로 바꾼다. 식단이 없는 식당도 이름·자리·시간·주소는 싣는다."""

    this_monday = monday_of(snapshot.today)
    listed = []
    for place in places:
        by_monday = snapshot.weeks.get(place.id, {})
        current, following = by_monday.get(this_monday), by_monday.get(this_monday + ONE_WEEK)
        listed.append(MenuPlace(
            id=place.id,
            building=place.building,
            name=MENU_WORDS(place.name, lang),
            room=place_in_building(place.room, lang),
            hours=MENU_WORDS(place.hours, lang),
            source=place.source.model_copy(update={"title": MENU_WORDS(place.source.title, lang)}),
            week=None if current is None else _menu_week(this_monday),
            days=[] if current is None else localize_days(current.days, lang),
            next_week=None if following is None else NextWeekMenu(
                week=_menu_week(following.monday), days=localize_days(following.days, lang)),
            pork_note=MENU_WORDS(_pork_note([week for week in (current, following) if week is not None]), lang),
        ))

    return listed

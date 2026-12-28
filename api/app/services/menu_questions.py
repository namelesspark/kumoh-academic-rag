"""채팅 질문이 학교 식당의 식단이나 식당의 위치·시간을 묻는지 가려낸다. AI를 부르지 않고 글자만 본다.

걸음은 셋이다(낱말은 menu_words.py의 표에 있다).
1. 질문에서 날·식당·끼니와, 무엇을 묻는지 알려 주는 말을 떼어 낸다.
2. 남은 글이 아는 말로만 되어 있는지 본다. 모르는 말이 있으면 다른 일을 묻는 글일 때가 많다
   (「학식 카드 돼?」, 「보건소 점심시간 언제야?」, 「내일 휴강이야?」). 그런 글은 어느 날 어느 식당의 음식이나 시간을
   물었는지가 뚜렷할 때만 식단 질문으로 본다(「룸메가 그러는데 오늘 푸름관에 닭갈비 나온대」).
3. 아는 말뿐이면 식당·메뉴·끼니·음식 가운데 무엇을 말했는지로 정한다. 말한 것이 적을수록 까다롭게 본다.

앞 질문이 식단을 물은 것이면 「내일은?」, 「기숙사는?」, 「몇 시까지 해?」처럼 바뀐 것만 말한 짧은 글도 이어서 읽는다.
앞 답을 보고 한 말(「헐」, 「별로네」)과 인사는 먼저 뗀다. 그 말만 보낸 글은 이야기를 끊지 않는다.

사정을 함께 적은 글(「내일 시험인데 아침밥 뭐 나와?」)은 마디로 나눈다. 묻는 마디로 정하고, 거기에 없는 날·끼니·식당은 사정에서 가져온다.
날수(「시험 2일 남았는데」), 지난 일의 날(「토요일에 이사했는데」), 마감일(「금요일까지 과제인데」)은 가져오지 않는다.
사정에 적힌 것이 다른 일이면(「전과하고 싶은데 언제 해?」) 무엇을 묻는지 말하지 않은 글은 앞의 식단이 아니라 그 일을 물은 것이다.
「점심에도 돼?」처럼 끼니를 때로 쓴 글도 다른 일을 물은 뒤에는 그렇다.

식단 질문이 아니면 None이다. 그러면 답은 지금까지와 똑같이 규정 검색에서 나온다. 헷갈리는 글은 그쪽으로 보낸다.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from app.services import menu_words as w
from app.services.menu_words import DORM, UNION, Day, MealTime


MAX_QUESTION_CHARS = 200  # 이보다 긴 글은 사정을 적은 상담이다. 규정 검색으로 보낸다. 앞 질문도 서버가 이 길이까지 받는다(schemas/chat.py).
EVERYWHERE = (*UNION, *DORM)

_Turn = Literal["", "other", "hours"]  # 앞에서 다른 일을 물었는지. hours는 그 일의 때를 물은 것이다(「행정실 몇 시까지 해?」, 「상담 언제 돼?」).
_BLANK = "|"  # 떼어 낸 자리. 글자 수만큼 채워 뒤 글자의 자리가 바뀌지 않게 한다.
# 낱자(ㅋㅋ)는 `plain`을 지나면 \u1100대의 글자가 된다.
_KOREAN = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff]")
_WHAT_AT_THE_END = re.compile(r"\|(?:은|는|이|가)? \|+[가-힣]{0,3}$")  # 떼어 낸 말(식당)과 물음말이 잇닿아 끝난 글
_WITHOUT_SPACES = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff\u4e00-\u9fff]")  # 낱말을 붙여 쓰는 글자


@dataclass(frozen=True)
class MenuQuestion:
    """식단을 묻는 질문. places가 비면 여섯 곳 모두, days가 비면 오늘, meal이 None이면 모든 끼니다."""

    places: tuple[str, ...] = ()
    days: tuple[Day, ...] = ()
    meal: MealTime | None = None
    info: bool = False  # 음식이 아니라 식당의 위치나 시간을 물었는지
    hours: bool = False  # 음식을 물으면서 시간도 물었는지(「저녁 뭐고 몇 시까지 해?」)


# ---------------------------------------------------------------------------
# 떼어 내기
# ---------------------------------------------------------------------------


def _blank(pattern: re.Pattern, text: str) -> str:
    return pattern.sub(lambda match: _BLANK * len(match[0]), text)


def _is_left_out(text: str, match: re.Match) -> bool:
    """「푸름관 말고」, 「not today」처럼 묻지 않는다고 한 것인지."""
    return bool(w.LEFT_OUT_BEFORE.search(text[:match.start()]) or w.LEFT_OUT_AFTER.match(text[match.end():].lstrip()))


def _left_out(text: str, found: Sequence[tuple[re.Match, tuple]]) -> set[int]:
    """빼 달라고 한 식당·날·끼니가 적힌 자리들. 「일품이랑 분식 빼고」처럼 나란히 말한 것은 함께 뺀다."""
    spans = sorted((match.start(), match.end(), each) for match, each in found)
    before = {start for start, _, _ in spans if w.LEFT_OUT_BEFORE.search(text[:start])}
    after = {start for start, end, _ in spans if w.LEFT_OUT_AFTER.match(text[end:].lstrip())}
    joined = [(a[0], b[0], text[a[1]:b[0]], len(a[2]) == 1) for a, b in zip(spans, spans[1:])]
    for first, second, between, _ in joined:
        if first in before and w.BETWEEN.fullmatch(between):
            before.add(second)
    for first, second, between, is_one in reversed(joined):
        # 쉼표만 있던 자리는 빈칸이 되어 있다. 「학식 분식 말고」의 학식처럼 묶음을 말한 것은 뺀 것이 아니다.
        if second in after and (w.BETWEEN.fullmatch(between) or not between.strip() and is_one):
            after.add(first)
    return before | after


def _take_days(text: str) -> tuple[list[Day], str, bool]:
    """날을 말한 차례대로 떼어 낸다. 셋째 값은 달력에 없는 날(13월 40일)을 말했는지다."""
    found: list[tuple[re.Match, tuple[Day, ...]]] = []
    rest, impossible = text, False
    for pattern, read in w.DAYS:
        for match in pattern.finditer(rest):
            days = read(match)
            if days is None:
                impossible = True
            else:
                found.append((match, days))
        rest = _blank(pattern, rest)
    said: list[Day] = []
    began = False  # 「월요일부터 금요일」, 「between monday and friday」의 앞날을 지났는지
    not_asked = _left_out(text, found)
    for match, days in sorted(found, key=lambda each: each[0].start()):
        if match.start() in not_asked or not days:
            continue
        before, after = rest[:match.start()], text[match.end():].lstrip()
        until = began or w.UNTIL_AFTER.match(after) or w.UNTIL_BEFORE.search(before)
        said += [replace(days[0], until=True), *days[1:]] if until else days
        began = bool(w.FROM_AFTER.match(after) or w.FROM_BEFORE.search(before))
    return said, rest, impossible


def _with_week(days: list[Day]) -> list[Day]:
    """「next week monday」, 「다음 주 학식 월요일 거」: 따로 말한 주를 요일에 붙인다."""
    weeks = {day.week for day in days if day.kind == "week" and day.week is not None}
    loose = [day for day in days if day.week is None and day.kind in ("weekday", "weekend", "week")]
    if len(weeks) != 1 or not loose:
        return days
    week = weeks.pop()
    return [replace(day, week=week) if day in loose else day for day in days if day.kind != "week" or day.week is None]


@dataclass(frozen=True)
class _Reading:
    """글 하나에서 떼어 낸 것."""

    whole: str
    is_other: bool  # 아는 말뿐이어도 식단 질문일 수 없는 글인지(이미 먹었다는 말, 달력에 없는 날, 학교 밖 식당)
    days: tuple[Day, ...]
    in_season: bool  # 「방학 때」, 「공휴일에」처럼 날을 짚지 않은 때를 말했는지
    said: tuple[str, ...]  # 말한 식당
    left_out: tuple[str, ...]  # 빼 달라고 한 식당
    names: frozenset[w.Name]  # 식당을 어떻게 불렀는지
    meals: tuple[MealTime, ...]
    meal_named: bool  # 끼니의 이름(점심)을 말했는지, 하루의 때(저녁에)만 말했는지
    signs: frozenset[w.Sign]
    dong: str | None  # 건물 이름 없이 말한 동 번호
    rest: str  # 떼어 낸 자리를 |로 채운 나머지 글

    def has(self, *signs: w.Sign) -> bool:
        return not self.signs.isdisjoint(signs)

    @property
    def cafeteria(self) -> bool:
        return self.has("cafeteria", "menu_table") or "cafeteria" in self.names

    @property
    def is_dated(self) -> bool:
        """어느 날이나 끼니의 일인지 말했는지."""
        return bool(self.days or self.meals)

    @property
    def asks_food(self) -> bool:
        return self.has("menu_table", "menu", "served")

    @property
    def asks_when(self) -> bool:
        return self.has("clock", "open", "when")

    @property
    def is_info(self) -> bool:
        if self.asks_food or self.has("dish", "taste") or w.FOOD_AND_HOURS.search(self.whole):
            return False
        runs = (self.cafeteria or self.meal_named and self.has("now")) and w.RUNS.search(self.whole) is not None
        return self.asks_when or self.has("where") or runs and not self.has("what", "food")

    @property
    def asks_hours_too(self) -> bool:
        return not self.is_info and (self.asks_when and w.HOURS.search(self.whole) or w.FOOD_AND_HOURS.search(self.whole)) is not None

    @property
    def names_food(self) -> bool:
        """식당이나 음식을 말했거나 끼니를 먹을 것으로 말한 글인지(「점심 뭐야?」, 「오늘 점심 알려줘」, 「점심 몇 시까지야?」).

        「점심은?」, 「점심에도 돼?」는 아니다. 앞에서 말한 다른 일을 이어 물은 글일 수 있다.
        """
        if self.said or self.cafeteria or self.has(*w.ANCHORS) or self.has("what", "serve", "eat", "hungry"):
            return True
        if w.MEAL_AS_FOOD.search(self.whole):
            return True
        if w.MEAL_AS_TIME.search(self.whole):
            return False
        return w.REQUEST.search(self.whole) is not None or self.meal_named and self.has("when", "where")

    def is_known(self, words: frozenset[str]) -> bool:
        return _is_known(self.rest, words)


def _read(message: str) -> _Reading:
    return _take_apart(w.plain(message))


def _take_apart(whole: str) -> _Reading:
    days, rest, is_other = _take_days(whole)
    is_other = is_other or w.NEVER.search(whole) is not None
    in_season = w.SOME_TIME in days
    if set(days) != {w.SOME_TIME}:
        days = _with_week([day for day in days if day != w.SOME_TIME])  # 「방학인데 내일 학식 뭐야?」
    names: set[w.Name] = set()
    places: list[tuple[re.Match, tuple[str, ...]]] = []
    for pattern, ids, name in w.PLACES:
        for match in pattern.finditer(rest):
            numbers = [number for number in "13" if number in "".join(filter(None, match.groupdict().values()))]
            places.append((match, tuple(f"dorm-oreum-{number}" for number in numbers) or ids))
            names.add(name)
        rest = _blank(pattern, rest)
    not_asked = _left_out(whole, places)
    said: list[str] = []
    left_out: list[str] = []
    for match, here in places:
        if match.start() in not_asked:
            left_out += here
        elif len(here) == 1 or not set(here) & set(said):  # 「학관 분식당」은 분식당 하나다.
            said += here
    dong = w.DONG.search(rest)
    rest = _blank(w.DONG, rest)
    named: set[int] = set()  # 때(저녁에)가 아니라 끼니의 이름(점심)을 말한 자리
    meals: list[tuple[re.Match, tuple[MealTime]]] = []
    for name, part, meal in w.MEALS:
        for pattern in (name, part):
            for match in pattern.finditer(rest):
                meals.append((match, (meal,)))
                named |= {match.start()} if pattern is name else set()
            rest = _blank(pattern, rest)
    not_asked = _left_out(whole, meals)
    asked_meals = [(match.start(), meal) for match, (meal,) in meals if match.start() not in not_asked]
    for pattern in (w.SEE_WHERE, w.OTHER_PLACES, w.EVERYTHING):
        rest = _blank(pattern, rest)
    signs: set[w.Sign] = set()
    for sign, pattern in w.SIGNS.items():
        if match := pattern.search(rest):
            signs.add(sign)
            rest = _blank(pattern, rest)
            if sign == "cafeteria" and not said and _is_left_out(whole, match):
                is_other = True  # 「학교 식당 말고 먹을 데 있어?」
    if w.PLACE_TO_EAT.search(whole):
        signs.add("eat")
    if "restaurant" in signs:
        if said or signs & {"campus", "menu"}:
            signs.add("cafeteria")
        else:
            is_other = True
    return _Reading(
        whole, is_other, tuple(dict.fromkeys(days)), in_season, tuple(said), tuple(left_out), frozenset(names), tuple(dict.fromkeys(meal for _, meal in asked_meals)),
        any(start in named for start, _ in asked_meals), frozenset(signs), dong and (dong[1] or dong[2]), rest,
    )


# ---------------------------------------------------------------------------
# 모르는 말
# ---------------------------------------------------------------------------


def _is_made_of(word: str, known: frozenset[str], attached: bool) -> bool:
    """붙여 쓴 낱말이 아는 말로만 되어 있는지. attached는 떼어 낸 말의 바로 뒤에 붙어 있는지다.

    한국어 한 글자짜리 말은 토씨로만 쓴다. 토씨는 아는 말의 뒤에만 온다. 그러지 않으면 「대여」, 「수업」이 아는 글자로 쪼개진다.
    """
    reached = {0}
    for end in range(1, len(word) + 1):
        for start in range(max(0, end - w.LONGEST_WORD), end):
            if start not in reached:
                continue
            piece = word[start:end]
            if piece in w.ENDINGS and (start > 0 or attached) or piece in known and (len(piece) > 1 or not _KOREAN.match(piece)):
                reached.add(end)
                break
    return len(word) in reached


def _is_known(text: str, known: frozenset[str]) -> bool:
    for word in re.sub(r"\d", "", text).split():
        for match in re.finditer(r"[^|]+", word):
            piece = match[0]
            if piece not in known and not (_WITHOUT_SPACES.search(piece) and _is_made_of(piece, known, match.start() > 0)):
                return False
    return True


# ---------------------------------------------------------------------------
# 읽기
# ---------------------------------------------------------------------------


def _is_clear(r: _Reading) -> bool:
    """모르는 말이 섞였어도 어느 날(끼니) 어느 식당의 음식이나 시간을 물은 것이 뚜렷한 글인지."""
    if not (r.is_dated or r.has("now")) or w.OTHER_BUSINESS.search(r.whole):
        return False
    if r.cafeteria:
        # 「개강 첫날 학식 뭐야?」는 되고 「오늘 학식 앱 이름 뭐야?」는 안 된다.
        return r.asks_food or r.meal_named or r.asks_when or r.has("dish", "food", "serve", "eat", "which_day") or r.has("what") and _WHAT_AT_THE_END.search(r.rest) is not None
    if r.said:
        return r.asks_food or r.has("dish", "food") or (r.meal_named or r.has("eat")) and r.has("what", "serve")
    return r.has("menu") and (bool(r.meals) or r.has("food"))


def _stands_alone(r: _Reading) -> bool:
    """앞 질문 없이도 식단이나 식당을 묻는 글인지."""
    asks_what = r.has("what", "where", "which_day")
    anchored = (
        r.cafeteria or r.meal_named or r.has(*w.ANCHORS) or r.has("eat", "hungry") and asks_what
        or bool(r.said) and r.has("what") and (bool(r.days) or r.has("serve") and r.is_dated)
        or "hall" in r.names and bool(r.days) and w.SHOW.search(r.whole) is not None
    )
    if r.is_other or not anchored or not (r.is_known(w.COMMON | w.SETTING) or _is_clear(r)):
        return False
    if w.STATEMENT.search(r.whole) and not (r.asks_food or asks_what or r.asks_when):
        return False
    if not (r.cafeteria or r.asks_food or r.has("serve")) and w.NEVER_ALONE.search(r.whole) and not (r.said and r.has("when")):
        return False
    if w.ALLOWED.search(r.whole) and not (r.days or r.asks_food or asks_what or r.asks_when or r.has("now") or r.meals and (r.said or r.cafeteria)):
        return False
    if not r.is_dated:
        if r.has("taste") and not (r.has("what") or r.asks_food):
            return False  # 「학식 맛있어?」
        if _asks_meaning(r):
            return False  # 「학식이 뭐야?」, 「what is bibimbap」
    if r.cafeteria or r.has("served") or r.has("eat", "hungry") and asks_what:
        return True
    if r.has("menu"):
        return r.is_dated or bool(r.said) or r.has("dish") or not (r.has("where") or r.asks_when or w.APP_MENU.search(r.whole))
    if r.has("open") and "building" in r.names and (not r.meal_named or w.MEAL_AS_TIME.search(r.whole) or w.MEAL_OR_TIME.search(r.whole)):
        return False  # 「학생회관 점심에 열어?」는 건물을 물은 것이다. 「기숙사 조식 몇 시에 열어?」는 식당을 물었다.
    if r.meal_named:
        return True
    if r.has("dish", "food"):
        return _asks_for_food(r)
    return r.is_known(w.LINKS) or r.is_dated and (r.has("serve") or w.SHOW.search(r.whole) is not None)


def _asks_for_food(r: _Reading) -> bool:
    """음식만 말하고 식당이나 메뉴는 말하지 않은 글(「내일 돈까스 나와?」, 「기숙사 밥」)이 식단을 묻는 글인지."""
    if r.is_dated or r.has("which_day", "clock", "open", "when", "now"):
        return True
    if r.has("where"):
        return not w.SOUGHT_ANYWHERE.search(r.whole)
    if r.has("food") and (r.has("what") or r.said and r.has("serve")):
        return True
    placed = bool(r.said) or r.has("campus")
    if placed and w.YES_OR_NO.search(r.whole):
        return False
    return r.is_known(w.LINKS) and (placed or r.has("dish") or not r.rest.strip(_BLANK))


def _asks_meaning(r: _Reading) -> bool:
    text = r.whole
    for pattern in (*(pattern for pattern, *_ in w.PLACES), *(w.SIGNS[sign] for sign in ("cafeteria", "restaurant", "dish", "food"))):
        text = _blank(pattern, text)
    return w.MEANING.search(text) is not None


def _continues(r: _Reading, before: MenuQuestion) -> bool:
    """앞의 식단 질문에 이어 바뀐 것만 말한 글인지. 모르는 말이 섞여 있으면 다른 이야기로 본다."""
    about_food = r.cafeteria or r.has(*w.ANCHORS)
    has_what = r.has("what") and w.THERE_IS.search(r.whole)
    recalls = bool(r.days) and w.RECALLED.search(r.whole)  # 「what was friday again?」
    asks = about_food or has_what or recalls or r.asks_when or r.has("where", "serve", "eat") or w.WHOLE_DAY.search(r.whole)
    if r.is_other or not r.is_known(w.COMMON if asks else w.LINKS):
        return False
    if not about_food:
        if r.in_season or r.has("campus", "which_day") or w.NEVER_ALONE.search(r.whole):
            return False  # 「방학은 언제야?」, 「학교 어디야?」, 「내일 뭐 해?」
        if r.said and (r.asks_when or r.has("where")) and not before.info:
            return False  # 「기숙사 언제 닫아?」는 식당이 아니라 건물을 물은 것이다.
    return bool(
        asks or r.said or r.left_out or r.dong or r.is_dated
        or any(pattern.search(r.whole) for pattern in (w.BARE_NUMBER, w.OTHER_PLACES, w.EVERYTHING))
    )


def _question(r: _Reading, before: MenuQuestion | None) -> MenuQuestion:
    """말하지 않은 것은 앞 질문의 것을 쓴다. 다만 혼자서도 뜻이 통하고 날까지 말한 글은 끼니를 물려받지 않는다.

    「오늘 아침 메뉴 뭐야」 다음의 「오늘 학식 뭐야?」는 아침만 물은 것이 아니다. 「학생식당 어디야?」는 날도 물려받지 않는다.
    """
    days, meal = r.days, r.meals[0] if len(r.meals) == 1 else None
    if w.WAS.search(r.whole):
        again = w.RECALLED.search(r.whole) is not None or before is not None and any(day.kind == "week" for day in before.days)
        change = {"week": 0} if again else {"past": True}
        days = tuple(replace(day, **change) if day.kind == "weekday" and day.week is None and not day.later else day for day in days)
    if not days and r.has("dish") and r.has("when", "which_day"):
        days = (w.THIS_WEEK, w.NEXT_WEEK)  # 「돈까스 언제 나와?」
    if r.has("now") and (not days or set(days) == {w.SOME_TIME}):  # 「방학인데 학식 아직 하나요?」
        days = (Day("offset", 0),)
    if any(day.kind == "next" for day in days):
        days = _day_after(before.days if before else ())
    said, dong = r.said, r.dong
    if before is None:
        return MenuQuestion(_places(said or (DORM if dong else ()), r.left_out), days, meal, r.is_info, r.asks_hours_too)
    if not dong and (bare := w.BARE_NUMBER.search(r.whole)):
        dong = bare[1]
    whole_day = w.WHOLE_DAY.search(r.whole) is not None
    # 「전체 다 보여줘」, 「모든 식당」은 여섯 곳 모두이고 「이번 주 전체」는 앞에서 물은 식당의 한 주다.
    everything = w.EVERYTHING.search(r.whole) is not None and not said and not whole_day and (r.cafeteria or not days)
    if dong and not said:
        said = (f"dorm-oreum-{dong}",) if dong in "13" and set(before.places) & set(DORM) else DORM
    if not said and not r.left_out and w.OTHER_PLACES.search(r.whole):  # 뺄 곳을 말했으면(「학식은 질렸는데 다른 데는?」) 그곳만 뺀다.
        said = tuple(each for each in EVERYWHERE if each not in before.places)
    only_place = bool(r.said) and r.is_info and r.has("where") and not r.asks_when
    # 기숙사 식단 다음의 「학교 식당은?」은 기숙사를 다시 물은 것이 아니다.
    whole_school = r.cafeteria and r.has("campus") and set(before.places) <= set(DORM)
    return MenuQuestion(
        places=() if everything else _places(said, r.left_out) or (() if whole_school else before.places),
        days=days or (() if only_place else before.days),
        meal=meal if r.meals or everything or whole_day or only_place or days and _stands_alone(r) else before.meal,
        info=r.is_info or before.info and not (r.asks_food or r.has("dish", "food", "what", "serve", "eat", "taste")),
        hours=r.asks_hours_too,
    )


def _day_after(days: Sequence[Day]) -> tuple[Day, ...]:
    """「그다음 날은?」: 앞에서 물은 마지막 날(없으면 오늘)의 다음 날. 한 주를 물었으면 그 한 주 그대로다."""
    last = days[-1] if days else Day("offset")
    return tuple(days) if last.kind in ("week", "weekend") else (replace(last, until=False, later=last.later + 1),)


def _places(said: Sequence[str], left_out: Sequence[str]) -> tuple[str, ...]:
    """여섯 곳의 차례대로. 「푸름관 말고」처럼 뺄 곳만 말했으면 나머지 모두다."""
    if not said and not left_out:
        return ()
    return tuple(each for each in EVERYWHERE if each in (said or EVERYWHERE) and each not in left_out) or tuple(dict.fromkeys(said))


def _is_about_menu(r: _Reading, before: MenuQuestion | None) -> bool:
    return _stands_alone(r) or before is not None and _continues(r, before)


# ---------------------------------------------------------------------------
# 사정을 함께 적은 글
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Clause:
    """「내일 시험인데 아침밥 뭐 나와?」의 「내일 시험인데」와 「아침밥 뭐 나와?」. 앞의 것은 사정이고 뒤의 것은 물음이다."""

    asks: bool  # 묻거나 부탁하는 마디인지
    read: _Reading

    @property
    def is_listed(self) -> bool:
        """「월요일, 화요일 학식 뭐야?」의 월요일처럼 사정이 아니라 묻는 것을 늘어놓은 마디인지."""
        text = self.read.whole
        if w.JOINED.search(text):
            return True
        return not (self.read.in_season or self.read.has("eat", "taste", "hungry") or w.TELLS.search(text) or w.UNWANTED.search(text)) and self.read.is_known(w.LINKS)

    @property
    def has_other_business(self) -> bool:
        return w.OTHER_BUSINESS.search(_blank(w.CHAT, self.read.whole)) is not None

    @property
    def is_over(self) -> bool:
        """이미 먹었거나 거른 끼니, 지난날을 적은 마디인지(「어제 저녁 굶었는데」)."""
        return w.EATEN.search(self.read.whole) is not None or any(day.number < 0 or day.later < 0 or (day.week or 0) < 0 for day in self.read.days)

    @property
    def is_not_asked(self) -> bool:
        """지난 일이거나 거를 끼니만 적은 마디인지(「내일 아침은 안 먹을 건데」)."""
        return self.is_over or w.SKIPPED.search(self.read.whole) is not None and not (self.read.said or self.read.cafeteria)


def _clauses(message: str) -> list[_Clause]:
    texts = [each.strip() for each in w.CLAUSE.split(message + " ") if each and each.strip()]
    asked = message.replace("？", "?")
    return [_Clause(w.ASKS.search(w.plain(each)) is not None or f"{each}?" in asked, _read(each)) for each in texts]


def _stays(r: _Reading) -> bool:
    """식단을 묻는 사이에 한 말이거나 먹는 이야기뿐인지(「맛있어?」, 「얼마야?」, 「고마워」, 「점심은 먹었고」)."""
    return not r.in_season and _take_apart(_blank(w.UNWANTED, _blank(w.CHAT, r.whole))).is_known(w.COMMON | w.SETTING)


def _next(message: str, before: MenuQuestion | None, turn: _Turn) -> MenuQuestion | None:
    """질문 하나를 본다. before는 앞의 식단 질문이고, turn은 그 뒤에 다른 일을 물었는지다."""
    whole, clauses = _read(message), _clauses(message)
    asking = [each for each in clauses if each.asks or each.is_listed]
    if not any(each.asks for each in clauses):  # 「시험 끝났다, 오늘 학식」: 식단을 말한 마지막 마디가 물음이다.
        about_menu = [each for each in clauses if _is_about_menu(each.read, before)]
        asking += [each for each in about_menu[-1:] if each not in asking]
    telling = [each for each in clauses if each not in asking] if asking else []
    asked = _with_told_time(_joined(asking), telling) if telling else whole
    if any(each.is_not_asked for each in telling):  # 「어제 푸름관 갔는데 점심에도 돼?」의 푸름관은 묻는 것이 아니다.
        whole = _joined([each for each in clauses if each in asking or not each.is_not_asked])
    if any(each.has_other_business for each in clauses) or not (all(_stays(each.read) for each in telling) or w.THEN.search(asked.whole)):
        before = None  # 「전과하고 싶은데 언제 해?」는 전과를 물었다. 「오늘은 됐고 내일은?」은 앞의 식단 질문에 이어진다.
    if _is_about_menu(whole, before):
        base = asked if _is_about_menu(asked, before) else whole
    else:
        # 모르는 말은 사정에만 있어야 한다.
        if not telling or any(each.has_other_business and not w.REMARK.search(each.read.whole) for each in telling):
            return None
        if not all(_is_about_menu(_with_told_time(each.read, telling), before) for each in asking if each.asks or len(asking) == 1):
            return None
        base = asked
    if _means_something_else(base, asking, telling, turn):
        return None
    return _question(_with_told(base, asked, telling), before)


def _joined(clauses: Sequence[_Clause]) -> _Reading:
    return clauses[0].read if len(clauses) == 1 else _read(", ".join(each.read.whole for each in clauses))


def _with_told_time(asked: _Reading, telling: Sequence[_Clause]) -> _Reading:
    """「6시에 끝나는데 저녁 돼?」, 「7시 반에 끝나는데 그때도 식당 열어?」의 시각은 식당의 시간을 묻는다는 표시다."""
    if asked.has("what") or not w.AVAILABLE.search(asked.whole):
        return asked
    return replace(asked, signs=asked.signs.union(*(each.read.signs & {"clock", "open", "when", "now"} for each in telling)))


def _means_something_else(asked: _Reading, asking: Sequence[_Clause], telling: Sequence[_Clause], turn: _Turn) -> bool:
    """끼니만 말한 글이 식단이 아니라 앞에서 말한 다른 일을 이어 물은 것인지.

    「점심에도 해?」, 「저녁까지 가능해?」의 끼니는 때다. 다른 일을 말한 뒤이면 그 일을 물은 것이다.
    「점심은?」, 「내일 점심은?」은 다른 일이 언제인지를 물은 뒤이거나 같은 글에 다른 일을 적었을 때만 그렇게 본다. 「오늘 점심은?」, 「내일 점심」은 밥이다.
    """
    if asked.names_food:
        return False
    if w.MEAL_AS_TIME.search(asked.whole) or w.MEAL_TOO.search(asked.whole):
        return bool(turn) or not all(_stays(each.read) for each in telling)
    if any(each.has_other_business for each in telling):
        return not asked.days or w.AVAILABLE.search(asked.whole) is not None
    if turn != "hours" or set(asked.days) == {Day("offset")}:
        return False
    return not asked.days or any(each.asks for each in asking) or w.CARRIED_ON.search(asked.whole) is not None


def _days_told(told: _Reading, asked: _Reading) -> list[Day]:
    """사정에 적힌 날 가운데 묻는 날이기도 한 것. 지난 일의 날, 마감일, 시험이나 과제를 앞둔 저녁에 말한 그날은 아니다."""
    text = told.whole
    days = [day for day in told.days if day != w.SOME_TIME]
    if not days or days[0].until or w.DUE.search(text):  # 「금요일까지 과제인데」. 「월요일부터 금요일까지 학교 가는데」는 아니다.
        return []
    if w.WENT.search(text) and not w.PLANNED.search(text):
        days = [day for day in days if day.kind == "offset"]
    if w.PREPARED.search(text) and not w.IS_DONE.search(text) and not w.THAT_DAY.search(asked.whole):
        days = [] if asked.meals == ("dinner",) else [day for day in days if day.kind != "week"]
    return days


def _with_told(base: _Reading, asked: _Reading, telling: Sequence[_Clause]) -> _Reading:
    """묻는 마디가 말하지 않은 날·끼니·식당을 사정에서 가져온다. 「내일 시험인데 아침밥 뭐 나와?」의 내일은 아침밥의 날이기도 하다.

    지난 일을 적은 마디(「어제 저녁 굶었는데」)와 싫다고 한 식당(「분식은 질렸는데」)은 묻는 것이 아니다.
    """
    if not telling:
        return base
    days: list[Day] = []
    meals: list[MealTime] = []
    places: list[str] = []
    for told in (each.read for each in telling if not each.is_over):
        days += _days_told(told, asked)
        if not told.is_other and not w.SKIPPED.search(told.whole) and (told.has("eat") or told.is_known(w.COMMON | w.SETTING) or w.THEN.search(asked.whole)):
            meals += told.meals  # 「저녁에 약속 있는데 학식 뭐야?」는 저녁만 물은 것이 아니다.
        places += () if w.UNWANTED.search(told.whole) and not w.STAYING.search(told.whole) else told.said
    said, left_out = asked.said, asked.left_out
    if w.OTHER_PLACES.search(asked.whole):
        left_out += tuple(place for each in telling for place in each.read.said)  # 「학식은 질렸는데 다른 데는 뭐 나와?」
    elif not left_out and set(places) <= set(said or places):
        said = tuple(places) or said  # 「오름관 1동 사는데 기숙사 저녁 뭐야?」는 오름관 1동을 물었다.
    return replace(base, days=asked.days or tuple(dict.fromkeys(days)), meals=asked.meals or tuple(dict.fromkeys(meals)), said=said, left_out=left_out)


# ---------------------------------------------------------------------------
# 앞 질문과 함께 읽기
# ---------------------------------------------------------------------------


def read_menu_question(message: str, previous: Sequence[str] = ()) -> MenuQuestion | None:
    """식단이나 식당을 묻는 질문이면 무엇을 물었는지를, 아니면 None을 돌려준다. previous는 앞 질문들(오래된 것부터)이다."""
    before: MenuQuestion | None = None
    turn: _Turn = ""
    found = None
    for text in (*previous, message):
        if len(text) > MAX_QUESTION_CHARS:
            found, before, turn = None, None, "other"
            continue
        asked = w.without_first_words(text)  # 「헐」, 「고마워」뿐인 글은 빈 글이 된다. 앞의 이야기가 그대로 이어진다.
        found = _after_exclamation(asked, before) if before else None
        if found is None and asked:
            found = _next(asked, before, turn)
        if found is not None:
            before, turn = found, ""
        elif asked and not _keeps_topic(reading := _read(asked)):
            before, turn = None, _turned_to(asked, reading) or turn
    return found


def _is_exclamation(r: _Reading) -> bool:
    """앞 답을 보고 내뱉은 짧은 말인지(「돌았다」, 「oof」). 묻거나 사정을 말하거나 제 이야기를 꺼낸 글은 아니다."""
    is_short = len(r.whole.split()) <= 4 and len(r.whole) <= 24
    of_something = w.STATE.search(r.whole) and not (r.cafeteria or r.has("menu", "dish", "food", "taste"))  # 「약국 닫았네 내일은?」
    return is_short and not (r.is_dated or r.said or of_something or any(pattern.search(r.whole) for pattern in (w.ASKS, w.OWN_MATTER, w.OTHER_BUSINESS)))


def _after_exclamation(message: str, before: MenuQuestion) -> MenuQuestion | None:
    """「돌았다 내일은?」, 「oof, and dinner?」: 짧은 말을 내뱉고 날·끼니·식당을 말한 글은 앞의 식단 질문에 이어진다."""
    first = w.EXCLAMATION.match(message)
    if first is None or not _is_exclamation(_read(first[0])):
        return None
    whole, asked = _read(message), _read(message[first.end():])
    if (whole.days, whole.meals, whole.said) != (asked.days, asked.meals, asked.said):  # 「다음 주 월요일은?」의 다음, 「12.30 학식은?」의 12는 날의 앞부분이다.
        return None
    return _next(message[first.end():], before, "") if asked.is_dated or asked.said or w.OTHER_PLACES.search(asked.whole) else None


def _keeps_topic(r: _Reading) -> bool:
    """식단 질문은 아니지만 앞의 식단 이야기에서 벗어나지도 않은 글인지. 「기숙사 언제 닫아?」, 「지금 몇 시야?」는 다른 이야기다."""
    about_building = r.said and (r.asks_when or r.has("where"))
    return _stays(r) and not (about_building or r.has("campus", "which_day") or w.NEVER_ALONE.search(_blank(w.CHAT, r.whole)))


def _turned_to(message: str, r: _Reading) -> _Turn:
    """식단이 아닌 어떤 일을 물었는지. 묻지도 않았으면 빈 글이다."""
    if not (w.OTHER_BUSINESS.search(r.whole) or w.ASKS.search(r.whole) or "?" in message or "？" in message):
        return ""
    runs = w.RUNS.search(r.whole) and not w.ASKS.search(r.whole)  # 「행정실 토요일에도 해?」. 「휴학은 어떻게 해?」는 아니다.
    return "hours" if r.has("open", "clock", "when") or w.HOURS.search(r.whole) or w.BOOKED.search(r.whole) or runs else "other"

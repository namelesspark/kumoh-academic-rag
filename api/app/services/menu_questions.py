"""채팅 질문이 학교 식당의 식단이나 식당의 위치·시간을 묻는지 가려낸다. AI를 부르지 않고 글자만 본다.

걸음은 셋이다(낱말은 menu_words.py의 표에 있다).
1. 질문에서 날·식당·끼니와, 무엇을 묻는지 알려 주는 말을 떼어 낸다.
2. 남은 글이 아는 말로만 되어 있는지 본다. 모르는 말이 있으면 다른 일을 묻는 글일 때가 많다
   (「학식 카드 돼?」, 「보건소 점심시간 언제야?」, 「내일 휴강이야?」). 그런 글은 어느 날 어느 식당의 음식이나 시간을
   물었는지가 뚜렷할 때만 식단 질문으로 본다(「룸메가 그러는데 오늘 푸름관에 닭갈비 나온대」).
3. 아는 말뿐이면 식당·메뉴·끼니·음식 가운데 무엇을 말했는지로 정한다. 말한 것이 적을수록 까다롭게 본다.

앞 질문이 식단을 물은 것이면 「내일은?」, 「기숙사는?」, 「몇 시까지 해?」처럼 바뀐 것만 말한 짧은 글도 이어서 읽는다.
식단 질문이 아니면 None이다. 그러면 답은 지금까지와 똑같이 규정 검색에서 나온다. 헷갈리는 글은 그쪽으로 보낸다.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.services import menu_words as w
from app.services.menu_words import DORM, UNION, Day, MealTime


MAX_QUESTION_CHARS = 200  # 이보다 긴 글은 사정을 적은 상담이다. 규정 검색으로 보낸다. 앞 질문도 서버가 이 길이까지 받는다(schemas/chat.py).
EVERYWHERE = (*UNION, *DORM)

_BLANK = "|"  # 떼어 낸 자리. 글자 수만큼 채워 뒤 글자의 자리가 바뀌지 않게 한다.
# 낱자(ㅋㅋ)는 `plain`을 지나면 \u1100대의 글자가 된다.
_KOREAN = re.compile(r"[\uac00-\ud7a3\u1100-\u11ff]")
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


def _left_out(text: str, places: Sequence[tuple[re.Match, tuple[str, ...]]]) -> set[int]:
    """빼 달라고 한 식당이 적힌 자리들. 「일품이랑 분식 빼고」처럼 나란히 말한 것은 함께 뺀다."""
    spans = sorted((match.start(), match.end(), ids) for match, ids in places)
    before = {start for start, _, _ in spans if w.LEFT_OUT_BEFORE.search(text[:start])}
    after = {start for start, end, _ in spans if w.LEFT_OUT_AFTER.match(text[end:].lstrip())}
    joined = [(a[0], b[0], text[a[1]:b[0]], a[2]) for a, b in zip(spans, spans[1:])]
    for first, second, between, _ in joined:
        if first in before and w.BETWEEN.fullmatch(between):
            before.add(second)
    for first, second, between, ids in reversed(joined):
        # 쉼표만 있던 자리는 빈칸이 되어 있다. 「학식 분식 말고」의 학식처럼 묶음을 말한 것은 뺀 것이 아니다.
        if second in after and (w.BETWEEN.fullmatch(between) or not between.strip() and len(ids) == 1):
            after.add(first)
    return before | after


def _take_days(text: str) -> tuple[list[Day], str] | None:
    """날을 말한 차례대로 떼어 낸다. 달력에 없는 날(13월 40일)이 있으면 None."""
    found: list[tuple[re.Match, tuple[Day, ...]]] = []
    rest = text
    for pattern, read in w.DAYS:
        for match in pattern.finditer(rest):
            days = read(match)
            if days is None:
                return None
            found.append((match, days))
        rest = _blank(pattern, rest)
    said: list[Day] = []
    began = False  # 「월요일부터 금요일」, 「between monday and friday」의 앞날을 지났는지
    for match, days in sorted(found, key=lambda each: each[0].start()):
        if _is_left_out(text, match):
            continue
        before, after = text[:match.start()], text[match.end():].lstrip()
        until = began or w.UNTIL_AFTER.match(after) or w.UNTIL_BEFORE.search(before)
        said += [replace(days[0], until=True), *days[1:]] if until else days
        began = bool(w.FROM_AFTER.match(after) or w.FROM_BEFORE.search(before))
    return said, rest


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
        return self.asks_when or self.has("where") or self.cafeteria and not self.has("what", "food") and w.RUNS.search(self.whole) is not None

    @property
    def asks_hours_too(self) -> bool:
        return not self.is_info and (self.asks_when and w.HOURS.search(self.whole) or w.FOOD_AND_HOURS.search(self.whole)) is not None

    @property
    def names_only_a_meal(self) -> bool:
        """「오늘 저녁까지 돼?」, 「점심은?」처럼 끼니 말고는 식당도 음식도 말하지 않은 글인지. 「점심 몇 시까지야?」는 밥의 시간을 물었다."""
        if w.MEAL_AS_FOOD.search(self.whole) or self.has("when") and self.meal_named and not w.MEAL_AS_TIME.search(self.whole):
            return False
        return not (self.said or self.cafeteria or self.has(*w.ANCHORS) or self.has("what", "serve", "eat", "hungry"))

    def is_known(self, words: frozenset[str]) -> bool:
        return _is_known(self.rest, words)


def _read(message: str) -> _Reading | None:
    whole = w.plain(message)
    dated = _take_days(whole)
    if dated is None or w.NEVER.search(whole):
        return None
    days, rest = dated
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
    meals: list[MealTime] = []
    meal_named = False
    for named, part, meal in w.MEALS:
        for pattern in (named, part):
            if any(not _is_left_out(whole, match) for match in pattern.finditer(rest)):
                meals.append(meal)
                meal_named = meal_named or pattern is named
            rest = _blank(pattern, rest)
    for pattern in (w.SEE_WHERE, w.OTHER_PLACES, w.EVERYTHING):
        rest = _blank(pattern, rest)
    signs: set[w.Sign] = set()
    for sign, pattern in w.SIGNS.items():
        if match := pattern.search(rest):
            signs.add(sign)
            rest = _blank(pattern, rest)
            if sign == "cafeteria" and not said and _is_left_out(whole, match):
                return None  # 「학교 식당 말고 먹을 데 있어?」
    if "restaurant" in signs:
        if not (said or signs & {"campus", "menu"}):
            return None
        signs.add("cafeteria")
    return _Reading(
        whole, tuple(dict.fromkeys(days)), in_season, tuple(said), tuple(left_out), frozenset(names), tuple(dict.fromkeys(meals)), meal_named, frozenset(signs),
        dong and (dong[1] or dong[2]), rest,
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
        return r.asks_food or r.meal_named or r.asks_when or r.has("dish", "food", "serve", "eat", "which_day")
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
    if not anchored or not (r.is_known(w.COMMON | w.SETTING) or _is_clear(r)):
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
    asks = about_food or has_what or r.asks_when or r.has("where", "serve", "eat") or w.WHOLE_DAY.search(r.whole)
    if not r.is_known(w.COMMON if asks else w.LINKS):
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

    「오늘 아침 메뉴 뭐야」 다음의 「오늘 학식 뭐야?」는 아침만 물은 것이 아니다. 자리만 물은 글은 날과 끼니를 물려받지 않는다.
    """
    days, meal = r.days, r.meals[0] if len(r.meals) == 1 else None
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
    if not said and w.OTHER_PLACES.search(r.whole):
        said = tuple(each for each in EVERYWHERE if each not in before.places)
    only_place = r.is_info and r.has("where") and not r.asks_when
    return MenuQuestion(
        places=() if everything else _places(said, r.left_out) or before.places,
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


def _next(message: str, before: MenuQuestion | None, turned: bool = False) -> MenuQuestion | None:
    """질문 하나를 본다. before는 바로 앞 질문의 결과이고, turned는 앞에서 식단이 아닌 일을 물었는지다."""
    reading = _read(message)
    if turned and reading is not None and reading.names_only_a_meal:
        return None  # 「행정실 몇 시까지 해?」 다음의 「점심에도 해?」는 행정실을 물은 것이다.
    if reading is not None and _is_about_menu(reading, before):
        return _question(_without_circumstances(message, reading, before), before)
    return _after_remark(message, before)


def _is_about_menu(r: _Reading, before: MenuQuestion | None) -> bool:
    return _stands_alone(r) or before is not None and _continues(r, before)


def _clauses(message: str) -> list[str]:
    return [each.strip() for each in w.CLAUSE.split(message + " ") if each and each.strip()]


def _asks(clause: str, message: str) -> bool:
    return w.ASKS.search(w.plain(clause)) is not None or f"{clause}?" in message.replace("？", "?")


def _without_circumstances(message: str, whole: _Reading, before: MenuQuestion | None) -> _Reading:
    """사정에서 말한 날·끼니·식당이 묻는 것에 섞이지 않게 한다. 「매일 돈까스만 먹어서 질렸어, 오늘 학식 뭐야?」는 오늘을 물었다.

    묻는 마디가 말하지 않은 것만 사정에서 가져온다. 「내일 시험인데 아침밥 뭐 나와?」의 내일이 그렇다.
    지난 일을 적은 마디(「어제 저녁 굶었는데」)에서는 날도 끼니도 가져오지 않는다.
    """
    clauses = _clauses(message)
    telling = [clause for clause in clauses if not _asks(clause, message) and not _is_listed(clause)]
    asking = [clause for clause in clauses if clause not in telling]
    if not telling or not any(_asks(clause, message) for clause in asking):
        return whole
    asked, told = _read(", ".join(asking)), _read(", ".join(telling))
    ahead = _read(", ".join(clause for clause in telling if not w.PAST.search(w.plain(clause))))
    if asked is None or told is None or ahead is None:
        return whole
    said, left_out = asked.said, asked.left_out
    if w.OTHER_PLACES.search(asked.whole):
        left_out += told.said  # 「학식은 질렸는데 다른 데는 뭐 나와?」
    elif not left_out and set(told.said) <= set(said or told.said):
        said = told.said or said  # 「오름관 1동 사는데 기숙사 저녁 뭐야?」는 오름관 1동을 물었다.
    base = whole
    if _is_about_menu(asked, before):
        # 「7시 반에 끝나는데 그때도 식당 열어?」의 시각은 식당의 시간을 묻는다는 표시다.
        base = asked if asked.has("what") else replace(asked, signs=asked.signs | told.signs & {"clock", "open", "when", "now"})
    return replace(base, days=asked.days or ahead.days, meals=asked.meals or ahead.meals, said=said, left_out=left_out)


def _is_listed(clause: str) -> bool:
    """「월요일, 화요일 학식 뭐야?」의 월요일처럼 사정이 아니라 묻는 것을 늘어놓은 마디인지."""
    reading = _read(clause)
    return reading is not None and (w.JOINED.search(reading.whole) is not None or not reading.has("eat", "taste", "hungry") and reading.is_known(w.LINKS))


def _after_remark(message: str, before: MenuQuestion | None) -> MenuQuestion | None:
    """「시험 끝나고 배고픈데 저녁 뭐 나와?」처럼 사정을 함께 적은 글. 식단을 물은 마디가 있고 나머지가 사정뿐일 때만 읽는다."""
    clauses = _clauses(message)
    elsewhere = w.OTHER_BUSINESS.search(w.plain(message)) is not None  # 식단이 아닌 일을 적었거나, 앞에서 식단을 묻지도 않았는데 모르는 말이 있는지
    if elsewhere:
        before = None  # 「식당에 물건 놓고 왔는데 어디로 가?」는 앞의 식단 질문에 이어진 말이 아니다.
    asked: _Reading | None = None
    days: tuple[Day, ...] = ()
    for clause in clauses:
        reading = _read(clause)
        if reading is not None and _is_about_menu(reading, before):
            asked = reading
            continue
        text = w.plain(clause)
        if _asks(clause, message) or not w.REMARK.search(text) and w.OTHER_BUSINESS.search(text):
            return None
        elsewhere = elsewhere or before is None and (reading is None or not reading.is_known(w.COMMON | w.SETTING))
        if reading is not None:
            days = days or reading.days
    if asked is None or len(clauses) < 2 or elsewhere and asked.names_only_a_meal:
        return None  # 「등록금 아직 못 냈는데 오늘 저녁까지 가능해?」는 등록금을 물은 것이다.
    # 「내일 시험인데 아침밥 뭐 나와?」의 내일은 아침밥의 날이기도 하다. 지난날은 아니다.
    coming = tuple(day for day in days if day.number >= 0 and day.later >= 0 and day != w.SOME_TIME)
    return _question(asked if asked.days else replace(asked, days=coming), before)


def read_menu_question(message: str, previous: Sequence[str] = ()) -> MenuQuestion | None:
    """식단이나 식당을 묻는 질문이면 무엇을 물었는지를, 아니면 None을 돌려준다. previous는 앞 질문들(오래된 것부터)이다."""
    found, turned = None, False
    for text in (*previous, message):
        found = _next(text, found, turned) if len(text) <= MAX_QUESTION_CHARS else None
        turned = found is None and (turned or _turns_away(text))
    return found


def _turns_away(message: str) -> bool:
    """식단이 아닌 일을 물은 글인지. 식단 질문으로 알아보지 못했어도 밥 이야기(「밥 괜찮아?」)이면 아니다."""
    text = w.plain(message)
    if w.OTHER_BUSINESS.search(text):
        return True
    reading = _read(message)
    if reading is not None and (reading.cafeteria or reading.has(*w.ANCHORS, "eat", "hungry")):
        return False
    return "?" in message or "？" in message or w.ASKS.search(text) is not None

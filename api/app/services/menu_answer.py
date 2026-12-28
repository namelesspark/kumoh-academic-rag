"""식당의 식단이나 위치·시간을 물은 질문(menu_questions.py)의 채팅 답을 쓴다. AI를 부르지 않는다.

식단은 campus_menus.py가 읽어 둔 것을 그대로 옮긴다. 음식 이름을 하나라도 지어내면 안 되고, 옮겨 적기만 하면 되는 일이라 AI를 기다릴 까닭도 없다.

- 식단을 물으면: 어느 날의 식단인지 → 식당마다 자리와 끼니 → 음식이 없는 식당과 그 까닭 → 돼지고기 표시와 읽은 시각
- 위치나 시간을 물으면: 그날 여는 식당의 자리와 시간 → 음식이 없는 식당과 그 까닭 → 늘 적혀 있는 운영 시간

음식이 없는 까닭은 여럿이고 뜻이 서로 다르다(`State`). 「식단이 없습니다」로 뭉뚱그리면 학교가 올리지 않은 것을 쉬는 날로 오해한다.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from app.schemas.campus_menus import DAYS_IN_WEEK, Meal, MenuPlace
from app.services.campus_menus import (
    CAFETERIAS, CHECKED_ON, KST, MENU_WORDS, ONE_WEEK, PORK_MARK, PORK_MARKED, PORK_UNMARKED, WEEKDAYS, MenuSnapshot, menu_places,
    monday_of, serving_times,
)
from app.services.chat_stub import ZERO_LATENCY
from app.services.localize import Lang, Phrasebook
from app.services.menu_questions import DORM, MAX_QUESTION_CHARS, UNION, Day, MealTime, MenuQuestion
from app.services.record_answer import Block, Row, render
from app.services.record_phrases import listed


ONE_DAY = timedelta(days=1)
_WEEKDAY_NAMES = zip(
    WEEKDAYS, "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(), "星期一 星期二 星期三 星期四 星期五 星期六 星期日".split(),
)
_MONTH_NAMES = "January February March April May June July August September October November December".split()

# 답의 글. 한국어 원문이 열쇠이고 영어·중국어는 팀이 옮겼다. 힌디어는 hindi.py에 있다. {자리}는 `_Desk.say`가 채운다.
MENU_SENTENCES = Phrasebook({
    # --- 날짜와 시각 ---
    **{f"{ko}요일": (en, zh) for ko, en, zh in _WEEKDAY_NAMES},
    **{f"{number}월": (en, f"{number}月") for number, en in enumerate(_MONTH_NAMES, 1)},
    "{month} {day}일": ("{month} {day}", "{month}{day}日"),
    "{date} {weekday}": ("{weekday}, {date}", "{date}{weekday}"),
    "{date} {clock}": ("{date}, {clock} (KST)", "{date} {clock}（韩国时间）"),
    "오늘({date})": ("today ({date})", "今天（{date}）"),
    "내일({date})": ("tomorrow ({date})", "明天（{date}）"),
    "모레({date})": ("the day after tomorrow ({date})", "后天（{date}）"),
    "어제({date})": ("yesterday ({date})", "昨天（{date}）"),
    "{first} ~ {last}": ("{first} to {last}", "{first}至{last}"),
    "아침": ("breakfast", "早餐"),
    "점심": ("lunch", "午餐"),
    "저녁": ("dinner", "晚餐"),
    "{days} {meal}": ("{days} at {meal}", "{days}{meal}"),
    "{days} {meal}에": ("{days} at {meal}", "{days}{meal}"),
    # --- 첫 문장. {when}과 {at}은 `_Desk.when`이 채운다 ---
    "{when} 식단입니다.": ("Here is the menu for {when}:", "{when}的菜单："),
    "{at} 운영하는 식당과 배식 시간입니다.": ("Open {at}, with serving times:", "{at}营业的食堂和供餐时间："),
    "{at} 운영하는 식당: {places}.": ("Open {at}: {places}.", "{at}营业的食堂：{places}。"),
    "식당의 자리와 운영 시간입니다(학교 누리집 {checked} 확인).": (
        "Where the cafeterias are and when they are open (checked on the university website on {checked}):",
        "食堂的位置和营业时间（{checked}核对学校网站）：",
    ),
    # --- 음식이 없는 까닭 ---
    "운영하지 않습니다.": ("Closed.", "不营业。"),
    "운영하지 않습니다({note}).": ("Closed ({note}).", "不营业（{note}）。"),
    "{at} 운영하지 않는 식당: {places}.": ("Closed {at}: {places}.", "{at}不营业的食堂：{places}。"),
    "식단이 없습니다.": ("No menu.", "没有菜单。"),
    "{when} 식단이 없는 식당: {places}.": ("No menu for {when}: {places}.", "{when}没有菜单的食堂：{places}。"),
    "학교가 이번 주 식단을 올리지 않았습니다.": ("The university has not posted a menu for this week.", "学校还没有发布本周的菜单。"),
    "학교가 이번 주 식단을 올리지 않은 식당: {places}.": (
        "The university has not posted this week's menu for: {places}.", "学校还没有发布本周菜单的食堂：{places}。",
    ),
    "식단을 불러오지 못했습니다.": ("The menu could not be loaded.", "未能加载菜单。"),
    "식단을 불러오지 못한 식당: {places}.": ("The menu could not be loaded for: {places}.", "未能加载菜单的食堂：{places}。"),
    "다음 주 식단은 아직 확인할 수 없습니다.": ("Next week's menu is not available yet.", "下周的菜单还看不到。"),
    "다음 주 식단을 아직 확인할 수 없는 식당: {places}.": (
        "Next week's menu is not available yet for: {places}.", "还看不到下周菜单的食堂：{places}。",
    ),
    "이번 주와 다음 주 식단만 확인할 수 있습니다.": (
        "Only this week's and next week's menus can be checked.", "只能查看本周和下周的菜单。",
    ),
    # --- 끝 줄 ---
    "{label}: {text}": ("{label}: {text}", "{label}：{text}"),
    "학교 식단 페이지 {time} 기준": ("From the university menu pages as of {time}", "学校菜单页面，截至{time}"),
    "하루 넘게 새로 읽지 못함": ("not refreshed for more than a day", "已超过一天未更新"),
    "음식 이름은 학교가 적은 한국어 그대로": ("dish names are in Korean, as the university wrote them", "菜名为学校公布的韩文"),
    # --- 무엇으로 이해했는지(understood) ---
    "학교 식당": ("campus cafeterias", "校内食堂"),
    "학생 식당": ("student cafeterias", "学生食堂"),
    "기숙사 식당": ("dorm cafeterias", "宿舍食堂"),
    "식단": ("menu", "菜单"),
    "위치와 시간": ("location and hours", "位置和时间"),
})

MEAL_WORDS: dict[MealTime, str] = {"breakfast": "아침", "lunch": "점심", "dinner": "저녁"}
RELATIVE_DAYS = {-1: "어제({date})", 0: "오늘({date})", 1: "내일({date})", 2: "모레({date})"}

# 한 식당의 하루. open에만 음식이 있고, 나머지는 음식이 없는 까닭이다.
# closed 학교가 쉰다고 적음 / blank 그날 칸이 비었거나, 물은 끼니가 없거나, 「크리스마스」 같은 말만 있음 / unposted 학교가 이번 주 식단을 올리지 않음 /
# next 다음 주 식단이 아직 없음(학교가 올리기 전이거나 우리가 읽기 전) / unread 이번 주 식단을 읽지 못함
State = Literal["open", "closed", "blank", "unposted", "next", "unread"]
# 까닭마다의 글: (식당 하나의 하루에 적는 글, 같은 까닭의 식당을 묶어 적는 글). 묶은 글은 이 차례로 나간다.
REASONS: dict[State, tuple[str, str]] = {
    "closed": ("운영하지 않습니다.", "{at} 운영하지 않는 식당: {places}."),
    "blank": ("식단이 없습니다.", "{when} 식단이 없는 식당: {places}."),
    "unposted": ("학교가 이번 주 식단을 올리지 않았습니다.", "학교가 이번 주 식단을 올리지 않은 식당: {places}."),
    "next": ("다음 주 식단은 아직 확인할 수 없습니다.", "다음 주 식단을 아직 확인할 수 없는 식당: {places}."),
    "unread": ("식단을 불러오지 못했습니다.", "식단을 불러오지 못한 식당: {places}."),
}


# ---------------------------------------------------------------------------
# 어느 날, 어느 끼니인지
# ---------------------------------------------------------------------------


def _nearest(today: date, month: int | None, number: int) -> date | None:
    """「1월 2일」, 「30일」이 가리키는 날. 해(와 달)를 말하지 않았으므로 오늘과 가장 가까운 날로 읽는다."""
    if month is None:
        months = [(today.year + (today.month + step - 1) // 12, (today.month + step - 1) % 12 + 1) for step in (-1, 0, 1)]
    else:
        months = [(today.year + step, month) for step in (-1, 0, 1)]
    found = []
    for year, each in months:
        try:
            found.append(date(year, each, number))
        except ValueError:
            continue  # 2월 30일
    return min(found, key=lambda day: abs(day - today), default=None)


def asked_dates(days: Sequence[Day], today: date) -> list[date]:
    """질문이 가리킨 날들(이른 날부터). 말하지 않았으면 오늘이고, 달력에 없는 날이면 빈 목록이다.

    「이번 주」와 「주말」은 오늘부터 센다. 지난 끼니는 볼 까닭이 없다.
    """
    if not days:
        return [today]
    found: list[date] = []
    week = None
    for day in days:
        week = week if day.week is None else day.week  # 「다음 주 월요일이랑 수요일」의 수요일도 다음 주다
        monday = monday_of(today) + ONE_WEEK * (week or 0)
        start = found[-1] if day.until and found else today
        if day.kind in ("week", "weekend"):
            last = monday + ONE_WEEK - ONE_DAY
            first = max(today, monday if day.kind == "week" else last - ONE_DAY)
        else:
            if day.kind == "offset":
                last = today + ONE_DAY * day.number
            elif day.kind == "date":
                last = _nearest(today, day.month, day.number)
            elif any(each.weekday() == day.number for each in found) and week is None and not day.until:
                continue  # 「1월 5일 화요일」의 화요일은 앞에 말한 그날이다
            elif week is None or day.until:
                ahead = (day.number - start.weekday()) % DAYS_IN_WEEK
                last = start + ONE_DAY * (ahead - DAYS_IN_WEEK if day.past and ahead else ahead)  # 그날부터 세어 처음 오는(지나온) 그 요일
            else:
                last = monday + ONE_DAY * day.number
            last = last and last + ONE_DAY * day.later
            first = start if day.until else last
        if last is not None:
            found += [first + ONE_DAY * step for step in range((last - first).days + 1)]
    return sorted(set(found))


# 끼니의 이름에 든 말. 「동계방학중식」도 중식이다.
_NAMED: dict[MealTime, tuple[str, ...]] = {"breakfast": ("조식", "아침"), "lunch": ("중식", "점심"), "dinner": ("석식", "저녁")}


def _is_at(meal: Meal, when: MealTime, same_day: Sequence[Meal]) -> bool:
    """그 끼니에 먹는 것인지. 「일품요리」처럼 이름에 끼니가 없으면 배식 시간을 본다.

    시간도 없으면 점심인지 저녁인지 알 수 없으므로 둘 다로 본다. 다만 같은 이름의 저녁 것이 따로 적혀 있으면 점심이다.
    """
    named = [each for each, words in _NAMED.items() if any(word in meal.name for word in words)]
    if named:
        return when in named
    times = serving_times(meal)
    if times:
        return any(
            {"breakfast": start < "10:00", "lunch": start < "15:00" and end > "11:00", "dinner": end > "16:00"}[when] for start, end in times
        )
    evening = any(
        other.name == meal.name and (at := serving_times(other)) and all(start >= "15:00" for start, _ in at) for other in same_day
    )
    return when == "lunch" or (when == "dinner" and not evening)


# ---------------------------------------------------------------------------
# 답을 쓰는 데 필요한 것
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Served:
    """한 식당의 하루. meals는 화면 언어로 옮긴 끼니다."""

    state: State
    meals: tuple[Meal, ...] = ()

    def why(self) -> str | None:
        """음식이 없는 날에 학교가 적어 둔 말(「신정」). 없으면 None."""
        return next((meal.note for meal in self.meals if meal.note), None) if self.state != "open" else None


@dataclass(frozen=True)
class AskedPlace:
    """물은 식당 한 곳(화면 언어로 옮긴 것)과 물은 날들의 식단."""

    place: MenuPlace
    by_day: dict[date, Served]

    def states(self) -> set[State]:
        return {served.state for served in self.by_day.values()}

    def is_unsure(self) -> bool:
        """여는지 쉬는지 학교가 아무 말도 적지 않은 날이 있는지. 그런 식당에는 늘 적혀 있는 운영 시간을 알려 준다."""
        return any(not served.meals for served in self.by_day.values())


def _served(korean: MenuPlace, shown: MenuPlace, day: date, meal: MealTime | None, today: date) -> Served:
    """끼니를 고를 때는 학교가 적은 한국어를 보고, 답에는 옮긴 것을 쓴다."""
    if day < monday_of(today) + ONE_WEEK:
        if korean.week is None:
            return Served("unread")
        if not korean.days:
            return Served("unposted")
        written, translated = korean.days, shown.days
    elif korean.next_week is None:
        return Served("next")
    else:
        written, translated = korean.next_week.days, shown.next_week.days
    every, out = written[day.weekday()].meals, translated[day.weekday()].meals
    if not every:
        return Served("blank")
    if all(each.closed for each in every):
        return Served("closed", tuple(out))  # 종일 쉬는 날은 어느 끼니를 물었든 쉬는 날이다
    meals = tuple(each_out for each, each_out in zip(every, out) if meal is None or _is_at(each, meal, every))
    if any(each.items for each in meals):
        return Served("open", meals)
    return Served("closed" if meals and all(each.closed for each in meals) else "blank", meals)


def _runs(by_day: Iterable[tuple[date, list]]) -> list[tuple[list[date], list]]:
    """이어진 날의 내용이 똑같으면 한 덩이로 묶는다."""
    runs: list[tuple[list[date], list]] = []
    for day, content in by_day:
        if runs and runs[-1][1] == content and runs[-1][0][-1] + ONE_DAY == day:
            runs[-1][0].append(day)
        else:
            runs.append(([day], content))
    return runs


@dataclass(frozen=True)
class _Desk:
    """질문과, 물은 식당들의 물은 날 식단을 한자리에 펴 놓은 책상."""

    question: MenuQuestion
    snapshot: MenuSnapshot
    days: list[date]
    places: list[AskedPlace]
    lang: Lang
    markdown: bool

    def say(self, template: str, **slots: object) -> str:
        return MENU_SENTENCES(template, self.lang).format(**slots)

    def listed(self, items: Iterable[str]) -> str:
        return listed(items, self.lang)

    # --- 날짜 ---

    def date_text(self, day: date) -> str:
        return self.say("{month} {day}일", month=self.say(f"{day.month}월"), day=day.day)

    def day_text(self, day: date) -> str:
        """「12월 28일 월요일」"""
        return self.say("{date} {weekday}", date=self.date_text(day), weekday=self.say(f"{WEEKDAYS[day.weekday()]}요일"))

    def span(self, texts: Sequence[str], days: Sequence[date]) -> str:
        """「12월 28일 ~ 1월 3일」. 이어지지 않은 날이면 하나씩 적는다."""
        if len(days) > 1 and days[-1] - days[0] == ONE_DAY * (len(days) - 1):
            return self.say("{first} ~ {last}", first=texts[0], last=texts[-1])
        return self.listed(texts)

    def days_text(self, days: Sequence[date]) -> str:
        """「오늘(12월 28일 월요일)」, 「12월 28일 월요일 ~ 1월 3일 일요일」, 「12월 28일 월요일, 12월 30일 수요일」"""
        name = RELATIVE_DAYS.get((days[0] - self.snapshot.today).days) if len(days) == 1 else None
        return self.say(name, date=self.day_text(days[0])) if name else self.span([*map(self.day_text, days)], days)

    def when(self, days: Sequence[date]) -> dict[str, str]:
        """글에 넣을 때. when은 「오늘 저녁 식단」, at은 「오늘 저녁에 운영하는」의 앞부분이다. 끼니를 묻지 않았으면 둘 다 날뿐이다."""
        text = self.days_text(days)
        templates = {"when": "{days} {meal}", "at": "{days} {meal}에"}
        return {slot: self.say(template, days=text, meal=self.meal_text()) if self.question.meal else text for slot, template in templates.items()}

    # --- 식당과 끼니 ---

    def meal_text(self) -> str | None:
        return self.say(MEAL_WORDS[self.question.meal]) if self.question.meal else None

    def written(self, text: str) -> str:
        """학교가 적은 글. 서식 답에서는 돼지고기 표시(*)가 기울임 기호로 읽히지 않게 한다."""
        return re.sub(r"([\\`*_\[\]$])", r"\\\1", text) if self.markdown else text

    def bracketed(self, text: str, note: str | None, *, gap: str = " ") -> str:
        if note is None:
            return text
        return f"{text}（{self.written(note)}）" if self.lang == "zh" else f"{text}{gap}({self.written(note)})"

    def closed(self, note: str | None) -> str:
        return self.say("운영하지 않습니다({note}).", note=self.written(note)) if note else self.say("운영하지 않습니다.")

    def lines_of(self, served: Served) -> list[Row]:
        """하루의 끼니마다 한 줄. 끼니가 없거나 종일 쉬는 날은 까닭 한 줄이다."""
        if served.state == "closed":
            return [Row(self.closed(served.why()))]
        if not served.meals:
            return [Row(self.say(REASONS[served.state][0]))]
        rows = []
        for meal in served.meals:
            dishes = self.listed(map(self.written, meal.items))
            # 끼니에는 음식이나 말이 하나는 있다. 음식 없이 말만 있으면 그 말을 적는다.
            text = self.closed(meal.note) if meal.closed else self.bracketed(dishes, meal.note) if dishes else self.written(meal.note)
            rows.append(Row(text, self.written(meal.name)))
        return rows

    def rows_of(self, asked: AskedPlace) -> list[Row]:
        """식당 하나의 목록. 여러 날을 물었으면 줄마다 날짜를 적는다."""
        runs = _runs((day, self.lines_of(served)) for day, served in asked.by_day.items())
        if len(self.days) == 1:
            return runs[0][1]
        rows = []
        for days, lines in runs:
            when = self.span([*map(self.day_text, days)], days)
            rows += [Row(line.text, f"{when} · {line.label}" if line.label else when) for line in lines]
        return rows

    def grouped(self, places: Sequence[AskedPlace], state: State, template: str) -> list[str]:
        """사정이 같은 식당을 날마다 한 줄로 묶는다. 「오늘(12월 28일 월요일) 운영하지 않는 식당: 정찬식당, 분식당.」"""
        gap = "" if self.lang == "ko" else " "
        by_day = ((day, [
            self.bracketed(each.place.name, each.by_day[day].why(), gap=gap) for each in places if each.by_day[day].state == state
        ]) for day in self.days)
        lines = [self.say(template, **self.when(days), places=self.listed(names)) for days, names in _runs(by_day) if names]
        return list(dict.fromkeys(lines))

    def reasons(self, places: Sequence[AskedPlace]) -> list[str]:
        """음식이 없는 식당들을 까닭마다 묶어 적는다. 여섯 곳을 모두 불러오지 못했을 때처럼 까닭이 하나뿐이면 이름을 늘어놓지 않는다."""
        states = set().union(*(each.states() for each in places))
        if len(places) == len(CAFETERIAS) and len(states) == 1 and (only := states.pop()) in ("unposted", "next", "unread"):
            return [self.say(REASONS[only][0])]
        return [line for state, (_, template) in REASONS.items() for line in self.grouped(places, state, template)]

    def usual_hours(self, places: Sequence[AskedPlace]) -> list[Block]:
        """늘 적혀 있는 자리와 시간. 사람이 학교 누리집과 대조한 날을 함께 적는다."""
        if not places:
            return []
        return [
            self.say("식당의 자리와 운영 시간입니다(학교 누리집 {checked} 확인).", checked=CHECKED_ON.isoformat()),
            [Row(f"{each.place.room} · {each.place.hours}", each.place.name) for each in places],
        ]

    # --- 끝 줄 ---

    def pork(self, shown: Sequence[AskedPlace]) -> str:
        """돼지고기 표시를 읽는 법. 표시를 하지 않는 식당은 이름을 적는다. 뭉뚱그리면 돼지고기가 없는 줄 안다."""
        marked, unmarked = MENU_WORDS(PORK_MARKED, self.lang), MENU_WORDS(PORK_UNMARKED, self.lang)
        parts = []
        if any(PORK_MARK in item for each in shown for served in each.by_day.values() for meal in served.meals for item in meal.items):
            parts.append(self.written(marked))
        names = [each.place.name for each in shown if each.place.pork_note == unmarked]
        if names:
            parts.append(self.say("{label}: {text}", label=unmarked, text=self.listed(names)))
        return " · ".join(parts)

    def read_at(self, *, dishes: bool = False) -> str | None:
        """식단을 읽은 시각. 외국어 답에 음식이 나왔으면 이름이 한국어인 까닭도 적는다."""
        if self.snapshot.fetched_at is None:
            return None
        at = self.snapshot.fetched_at.astimezone(KST)
        parts = [self.say("학교 식단 페이지 {time} 기준", time=self.say("{date} {clock}", date=self.date_text(at), clock=f"{at:%H:%M}"))]
        if self.snapshot.status == "stale":
            parts.append(self.say("하루 넘게 새로 읽지 못함"))
        if dishes and self.lang != "ko":
            parts.append(self.say("음식 이름은 학교가 적은 한국어 그대로"))
        return " · ".join(parts)


# ---------------------------------------------------------------------------
# 답
# ---------------------------------------------------------------------------


def _menu(desk: _Desk) -> list[Block]:
    """오늘 학식 메뉴 알려줘, 이번 주 푸름관 저녁"""
    shown = [each for each in desk.places if "open" in each.states()]
    hidden = [each for each in desk.places if each not in shown]
    blocks: list[Block] = []
    if shown:
        blocks.append(desk.say("{when} 식단입니다.", **desk.when(desk.days)))
    for each in shown:
        name = f"**{each.place.name}**" if desk.markdown else each.place.name
        blocks += [f"{name} · {each.place.room}", desk.rows_of(each)]
    blocks += desk.reasons(hidden)
    # 알려 줄 음식이 하나도 없으면 자리와 시간이라도 알려 준다. 다음 주 식단은 곧 올라올 것이라 뺀다.
    timed = [each for each in hidden if not shown and each.is_unsure() and "next" not in each.states()]
    if desk.question.hours:
        timed = [each for each in desk.places if each in shown or each.is_unsure()]
    return [*blocks, *desk.usual_hours(timed), desk.pork(shown), desk.read_at(dishes=bool(shown))]


def _where_and_when(desk: _Desk) -> list[Block]:
    """학생식당 어디야?, 기숙사 식당 몇 시까지 해?, 토요일에 학식 열어?"""
    if not desk.days or not (desk.question.days or desk.question.meal):
        # 날을 짚지 않았으면 늘 적혀 있는 시간이 답이다. 오늘 쉬는 식당만 먼저 알린다.
        resting = desk.grouped(desk.places, "closed", REASONS["closed"][1])
        return [*resting, *desk.usual_hours(desk.places), desk.read_at() if resting else None]
    timed: list[AskedPlace] = []
    if len(desk.days) > 1:
        blocks: list[Block] = [*desk.grouped(desk.places, "open", "{at} 운영하는 식당: {places}.")]
    elif timed := [each for each in desk.places if each.states() == {"open"}]:
        rows = [Row(_times(desk, each), each.place.name) for each in timed]
        blocks = [desk.say("{at} 운영하는 식당과 배식 시간입니다.", **desk.when(desk.days)), rows]
    else:
        blocks = []
    rest = [each for each in desk.places if each not in timed]
    usual = rest
    if any("open" in each.states() for each in desk.places):
        # 그날의 시간을 모르는 식당에만 늘 적혀 있는 시간을 알려 준다. 여는 곳이 하나도 없으면 어디에 있고 언제 여는 곳인지 모두 알려 준다.
        usual = [each for each in rest if "open" in each.states() or each.is_unsure() and each.states() != {"blank"}]
    return [*blocks, *desk.reasons(rest), *desk.usual_hours(usual), desk.read_at()]


def _times(desk: _Desk, asked: AskedPlace) -> str:
    """물은 날 하루의 자리와 시간. 시간이 적히지 않은 끼니가 있으면 늘 적혀 있는 운영 시간을 함께 적는다.

    그날 쉬는 끼니가 있으면 밝힌다. 늘 적혀 있는 시간에는 그 끼니의 시간도 들어 있다.
    """
    served = asked.by_day[desk.days[0]].meals
    meals, resting = [meal for meal in served if not meal.closed], [meal for meal in served if meal.closed]
    timed = [desk.bracketed(desk.written(meal.name), meal.note) for meal in meals if serving_times(meal)]
    usual = asked.place.hours if len(timed) < len(meals) else None
    closed = resting and desk.say(
        "{label}: {text}", label=desk.listed(dict.fromkeys(desk.written(meal.name) for meal in resting)),
        text=desk.closed(next((meal.note for meal in resting if meal.note), None)),
    )
    return " · ".join(filter(None, [asked.place.room, usual, desk.listed(timed), closed]))


def _understood(desk: _Desk) -> str:
    """「12월 29일 · 기숙사 식당 · 저녁 · 식단」: 앞 질문에서 채워 읽은 글을 무엇으로 이해했는지.

    화면은 이 줄을 답 위에 보여 주고, 다음 질문을 보낼 때 학생이 쓴 글(「내일은?」) 대신 앞 질문으로 함께 보낸다.
    그래서 `read_menu_question`이 이 줄을 다시 읽으면 같은 질문이 나와야 한다(test_menu_answer.py가 견준다).
    """
    asked = desk.question
    named = {(): "학교 식당", UNION: "학생 식당", DORM: "기숙사 식당"}.get(asked.places)
    return " · ".join(filter(None, [
        desk.span([*map(desk.date_text, desk.days)], desk.days) if asked.days else None,
        desk.say(named) if named else desk.listed(each.place.name for each in desk.places),
        desk.meal_text(),
        desk.say("위치와 시간" if asked.info else "식단"),
    ]))


def build_menu_answer(
    question: MenuQuestion, snapshot: MenuSnapshot, session_id: str | None, *, lang: Lang = "ko", markdown: bool = False, followed: bool = False,
) -> dict:
    """채팅 응답 하나. 여섯 필드는 규정 답과 같다. 근거가 규정이 아니라서 인용은 없고, 어디서 언제 읽은 것인지 글에 적는다.

    followed는 앞 질문에서 채워 읽은 글(「내일은?」)인지다. 그러면 무엇으로 이해했는지를 `understood_question`에 더한다.
    """
    today = snapshot.today
    asked = asked_dates(question.days, today)
    days = [day for day in asked if monday_of(day) in (monday_of(today), monday_of(today) + ONE_WEEK)]
    places = [
        AskedPlace(shown, {day: _served(korean, shown, day, question.meal, today) for day in days})
        for korean, shown in zip(menu_places(snapshot, "ko"), menu_places(snapshot, lang)) if not question.places or shown.id in question.places
    ]
    desk = _Desk(question, snapshot, days, places, lang, markdown)
    blocks = _where_and_when(desk) if question.info else _menu(desk) if days else []
    in_reach = bool(days) and len(days) == len(asked)
    if not in_reach:
        blocks.append(desk.say("이번 주와 다음 주 식단만 확인할 수 있습니다."))
    understood = _understood(desk) if followed and in_reach else ""
    return {
        "session_id": session_id or str(uuid.uuid4()),
        "answer": render(blocks, markdown=markdown, lang=lang),
        "citations": [],
        "answered": True,
        "personalized": False,
        "latency_ms": ZERO_LATENCY,
        # 「오늘이랑 다음 주」에 식당까지 여럿이면 길어서 다시 읽지 못한다. 그런 줄은 보내지 않는다.
        **({"understood_question": understood} if 0 < len(understood) <= MAX_QUESTION_CHARS else {}),
    }

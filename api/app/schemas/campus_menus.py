"""GET /campus-map/menus 응답에 어떤 필드가 들어가는지 정한 틀(모델).

학교 식당 여섯 곳의 한 주 식단이다. 학생회관 식당 셋(정찬·일품·분식)과 생활관 식당 셋(푸름관·오름관 1동·
오름관 3동)은 식단이 서로 달라 한 곳씩 따로 싣는다.

- `places`: 식당 여섯 곳. 식단을 읽지 못한 식당도 빠지지 않는다. 이름·자리·운영 시간과 학교 식단 쪽의
  주소는 늘 있으므로, 화면은 식단이 없을 때 그 주소로 안내한다.
- `week`와 `days`: 오늘이 든 주(월요일~일요일)와 그 주의 날마다의 식단. 식단을 읽지 못했으면 `week`가 비고
  (`null`), 읽었는데 학교가 등록한 식단이 없으면 `week`만 있고 `days`가 빈 목록이다.
- `next_week`: 학교가 다음 주 식단을 벌써 등록했을 때만 있다. 일요일 저녁에 월요일 식단을 볼 수 있다.

음식 이름(`items`)은 학교 식단표에 적힌 한국어 그대로다. 이름 앞의 `*`는 학교가 붙인 돼지고기 표시다.
"""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.campus_guide import GuideSource


# 식단 쪽의 주소는 이 둘 가운데 하나로 시작해야 한다(학교 누리집, 생활관 누리집).
OFFICIAL_MENU_PREFIXES = ("https://www.kumoh.ac.kr/", "https://dorm.kumoh.ac.kr/")
DAYS_IN_WEEK = 7


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")

    return value


class Meal(BaseModel):
    """하루 식단의 한 끼. 식단표의 칸 하나가 배식 시간에 따라 둘로 나뉘면 같은 이름으로 둘이 된다.

    학교가 쉬는 날의 이름만 적은 칸(예: 「크리스마스」)은 음식 없이 `note`만 있다. 학교가 운영하지 않는다고
    적지 않았으므로 `closed`로 바꾸지 않는다.
    """

    model_config = ConfigDict(extra="forbid")

    # 식단표가 적은 끼니나 차림의 이름. 예: "중식", "일품요리"
    name: str

    # 음식이 아닌 말. 배식 시간, 값, 행사 이름 따위다. 여럿이면 " · "로 잇는다. 예: "정식 6,000원 · 11:00~13:30"
    note: str | None = None

    # 학교가 이 끼니를 운영하지 않는다고 적었는지. 그러면 음식은 없다.
    closed: bool = False

    # 음식 이름. 학교가 적은 차례 그대로다.
    items: list[str]

    _check_name = field_validator("name")(_not_blank)

    @field_validator("note")
    @classmethod
    def _note_not_blank(cls, value: str | None) -> str | None:
        return value if value is None else _not_blank(value)

    @field_validator("items")
    @classmethod
    def _items_not_blank(cls, value: list[str]) -> list[str]:
        return [_not_blank(item) for item in value]

    @model_validator(mode="after")
    def _says_something(self) -> "Meal":
        if self.closed and self.items:
            raise ValueError("a closed meal has no dishes")
        if not (self.closed or self.items or self.note):
            raise ValueError("a meal needs dishes, a note, or a closed mark")

        return self


class MenuDay(BaseModel):
    """하루의 식단. 칸이 비어 있던 날은 `meals`가 빈 목록이다."""

    model_config = ConfigDict(extra="forbid")

    date: dt.date
    meals: list[Meal]


class MenuWeek(BaseModel):
    """식단표 한 장이 다루는 주. JSON에서는 `from`(월요일)과 `to`(일요일)로 나간다."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    monday: dt.date = Field(alias="from")
    sunday: dt.date = Field(alias="to")

    @model_validator(mode="after")
    def _is_one_week(self) -> "MenuWeek":
        if self.monday.weekday() != 0 or self.sunday - self.monday != dt.timedelta(days=DAYS_IN_WEEK - 1):
            raise ValueError("a menu week runs from Monday to Sunday")

        return self


def _check_days(week: MenuWeek, days: list[MenuDay]) -> None:
    """날짜 일곱 개가 그 주의 월요일부터 일요일까지 차례대로인지 본다."""

    if [day.date for day in days] != [week.monday + dt.timedelta(days=number) for number in range(DAYS_IN_WEEK)]:
        raise ValueError("days must be the seven dates of the week in order")


class NextWeekMenu(BaseModel):
    """다음 주 식단. `week`와 `days`의 모양은 이번 주와 같다."""

    model_config = ConfigDict(extra="forbid")

    week: MenuWeek
    days: list[MenuDay]

    @model_validator(mode="after")
    def _days_fit_the_week(self) -> "NextWeekMenu":
        _check_days(self.week, self.days)
        return self


class MenuPlace(BaseModel):
    """식당 한 곳과 그 식단."""

    model_config = ConfigDict(extra="forbid")

    # 코드와 화면이 식당을 가리킬 때 쓰는 고정 이름. 예: "union-set-meal"
    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")

    # 지도 자료의 건물 이름. 화면이 건물을 찾는 열쇠라서 어느 언어로 받아도 한국어 그대로다.
    building: str

    # 식당 이름. 예: "정찬식당"
    name: str

    # 식당이 있는 자리. 예: "학생회관 B106"
    room: str

    # 학교 식단 쪽이 적은 운영 시간. 날마다 다른 시간은 끼니의 `note`에 있다.
    hours: str

    # 이 식당의 학교 식단 쪽. `checked_on`은 사람이 운영 시간을 이 쪽과 대조한 날이다.
    source: GuideSource

    # 오늘이 든 주. 식단을 읽지 못했으면 비운다.
    week: MenuWeek | None

    # 그 주의 날마다의 식단. 학교가 등록한 식단이 없으면 빈 목록이다.
    days: list[MenuDay]

    # 학교가 다음 주 식단을 등록했으면 그 식단. 아니면 비운다.
    next_week: NextWeekMenu | None

    # 돼지고기 표시(`*`)를 읽는 법. 표시가 하나도 없는 식단이면 표시가 없다고 밝힌다. 식단이 없으면 비운다.
    pork_note: str | None

    _check_text = field_validator("building", "name", "room", "hours")(_not_blank)

    @field_validator("source")
    @classmethod
    def _source_is_official(cls, value: GuideSource) -> GuideSource:
        if not value.url.startswith(OFFICIAL_MENU_PREFIXES):
            raise ValueError("menu page must be an official kumoh.ac.kr address")

        return value

    @model_validator(mode="after")
    def _days_fit_the_week(self) -> "MenuPlace":
        if self.week is None:
            if self.days:
                raise ValueError("days need the week they belong to")
        elif self.days:
            _check_days(self.week, self.days)

        return self


class CampusMenusResponse(BaseModel):
    """서버가 돌려주는 본문."""

    model_config = ConfigDict(extra="forbid")

    # live: 실린 이번 주 식단이 모두 하루 안에 읽은 것. stale: 읽은 지 하루가 넘은 식단이 있음.
    # unavailable: 보여 줄 식단이 하나도 없음. 읽지 못한 식당이 몇 곳 있는 것은 그 식당의 `week`로 안다.
    status: Literal["live", "stale", "unavailable"]

    # 실린 이번 주 식단을 학교 사이트에서 읽은 시각. 식당마다 다르면 가장 오래된 시각이다. 식단이 없으면 비운다.
    fetched_at: dt.datetime | None

    # 서버가 "오늘"로 본 날짜(한국 시간). `week`는 이 날이 든 주다.
    today: dt.date

    places: list[MenuPlace]

    @model_validator(mode="after")
    def _unavailable_is_empty(self) -> "CampusMenusResponse":
        has_menu = any(place.week is not None or place.next_week is not None for place in self.places)
        if self.status == "unavailable" and (has_menu or self.fetched_at is not None):
            raise ValueError("unavailable means no menu and no fetch time")
        if self.status != "unavailable" and not (has_menu and self.fetched_at is not None):
            raise ValueError("a served menu needs the time it was fetched")

        return self

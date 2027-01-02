"""학사일정 조회 응답에 담는 항목을 정의한다."""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.campus_guide import GuideSource


# 달력에서 막대와 점의 색을 고르는 갈래. 화면(`chat.css`의 `data-kind`)과 같은 다섯 가지다.
CalendarKind = Literal["enroll", "exam", "holiday", "register", "neutral"]


class AcademicCalendarEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audience: str
    kind: CalendarKind = "neutral"
    starts_on: date
    ends_on: date
    sources: list[GuideSource] = Field(min_length=1)

    @model_validator(mode="after")
    def check_date_order(self) -> Self:
        if self.ends_on < self.starts_on:
            raise ValueError("ends_on must be on or after starts_on")
        return self


class AcademicCalendarResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[AcademicCalendarEvent]

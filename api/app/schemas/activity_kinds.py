"""GET /activity-kinds 응답에 어떤 필드가 들어가는지 정한 틀(모델).

비교과 활동의 갈래마다 볼 곳 두 가지를 담는다. 담당 부서의 누리집(확인한 곳만)과, 제목이 그 갈래에 맞는 학교 공지다.
학생이 어떤 갈래를 골랐는지는 이 응답에도 요청에도 없다. 고르는 일은 학생의 브라우저 안에서만 한다.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.schemas.campus_notices import OFFICIAL_NOTICE_PREFIX


class ActivityOffice(BaseModel):
    """갈래를 맡은 학교 부서와 그 누리집. 분야 갈래에서는 그 분야를 가르치는 학과다."""

    model_config = ConfigDict(extra="forbid")

    label: str
    url: str
    # 누리집을 열어 부서 이름을 확인한 날.
    checked_on: date

    @field_validator("url")
    @classmethod
    def _url_is_school(cls, value: str) -> str:
        host = value.removeprefix("https://").split("/", 1)[0]
        if not value.startswith("https://") or not host.endswith(".kumoh.ac.kr") or any(ch.isspace() for ch in value):
            raise ValueError("office url must be a kumoh.ac.kr address")

        return value


class ActivityNotice(BaseModel):
    """갈래에 맞는 학교 공지 하나. 제목과 글쓴이는 학교 게시판에 적힌 그대로다."""

    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    url: str
    board: str
    writer: str
    posted_on: date

    @field_validator("url")
    @classmethod
    def _url_is_official(cls, value: str) -> str:
        if not value.startswith(OFFICIAL_NOTICE_PREFIX) or any(ch.isspace() for ch in value):
            raise ValueError("notice url must be an official kumoh.ac.kr address")

        return value


class ActivityKind(BaseModel):
    """비교과 활동의 갈래 하나."""

    model_config = ConfigDict(extra="forbid")

    # 화면이 학생의 선택을 기억할 때 쓰는 짧은 이름. 언어가 바뀌어도 같다. 예: "major"
    key: str
    # 화면이 두 묶음으로 나눠 보인다. purpose는 목적(진로 탐색, 봉사 등), field는 분야(반도체, 자동차 등)다.
    group: Literal["purpose", "field"]
    label: str
    # 담당 부서의 누리집을 확인하지 못했으면 비운다.
    office: ActivityOffice | None
    # 새것부터. 맞는 공지가 없으면 빈 목록이다.
    notices: list[ActivityNotice]


class ActivityKindsResponse(BaseModel):
    """GET /activity-kinds 응답 본문."""

    model_config = ConfigDict(extra="forbid")

    # 공지 목록의 상태. 뜻은 `CampusNoticesResponse.status`와 같다. 갈래와 부서는 공지가 없어도 늘 나간다.
    status: Literal["ok", "stale", "unavailable"]
    # 그 목록을 학교 사이트에서 읽은 시각. 목록이 없으면 비운다.
    fetched_at: datetime | None
    kinds: list[ActivityKind]

    @model_validator(mode="after")
    def _unavailable_is_empty(self) -> "ActivityKindsResponse":
        if self.status == "unavailable" and (self.fetched_at is not None or any(kind.notices for kind in self.kinds)):
            raise ValueError("unavailable means no notices and no fetch time")
        if self.status != "unavailable" and self.fetched_at is None:
            raise ValueError("a served list needs the time it was fetched")

        return self

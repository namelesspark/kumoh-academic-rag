"""GET /campus-map/notices 응답에 어떤 필드가 들어가는지 정한 틀(모델).

캠퍼스 지도는 학교 공지 게시판의 공지를, 그 공지를 올린 부서가 있는 건물 위에 보여 준다.
응답은 세 묶음이다.

- `boards`: 읽어 온 학교 공지 게시판(이름과 주소).
- `pins`: 지도 건물 이름 하나와, 그 건물에 있는 부서가 올린 공지들. 공지마다 부서 이름과 호실,
  그리고 그 부서가 그 건물에 있다는 것을 확인한 공식 페이지(출처)가 붙는다.
- `unpinned`: 올린 부서의 위치를 확인하지 못한 공지들. 화면은 이 공지를 건물에 올리지 않는다.

공지의 제목·분류·작성 부서·날짜는 학교 게시판 목록에 적힌 글자 그대로다. 본문은 가져오지 않는다.
건물에 붙었다는 것은 "올린 부서가 그 건물에 있다"는 뜻이지, 행사가 그 건물에서 열린다는 뜻이 아니다.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.campus_guide import GuideSource


# 학교 공지 주소는 이 머리로 시작해야 한다. 게시판 목록에서 읽은 값으로 다른 사이트 주소를 만들지 않는다.
OFFICIAL_NOTICE_PREFIX = "https://www.kumoh.ac.kr/"


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")

    return value


class NoticeBoard(BaseModel):
    """학교 공지 게시판 하나."""

    model_config = ConfigDict(extra="forbid")

    # 응답 안에서 게시판을 가리키는 짧은 이름. 공지의 `board`가 이 값을 쓴다.
    key: str

    # 학교 사이트의 게시판 이름. 예: "학사안내"
    title: str

    # 게시판 목록 주소.
    url: str

    _check_text = field_validator("key", "title")(_not_blank)

    @field_validator("url")
    @classmethod
    def _url_is_official(cls, value: str) -> str:
        if not value.startswith(OFFICIAL_NOTICE_PREFIX) or any(ch.isspace() for ch in value):
            raise ValueError("board url must be an official kumoh.ac.kr address")

        return value


class NoticeOffice(BaseModel):
    """공지를 올린 부서와 그 부서의 자리."""

    model_config = ConfigDict(extra="forbid")

    # 부서 이름. 공식 페이지가 적은 이름이다. 예: "교무처 학사관리팀"
    label: str

    # 공식 페이지가 적은 자리. 예: "본관 303호"
    room: str

    # 이 부서가 이 자리에 있다는 것을 확인한 공식 페이지. 하나 이상이어야 한다.
    sources: list[GuideSource] = Field(min_length=1)

    _check_text = field_validator("label", "room")(_not_blank)


class CampusNotice(BaseModel):
    """학교 공지 게시판 목록의 한 줄."""

    model_config = ConfigDict(extra="forbid")

    # "게시판 이름표-글 번호". 응답 안에서 겹치지 않는다. 예: "academic-581375"
    id: str

    # 게시판 목록에 적힌 제목 그대로.
    title: str

    # 학교 사이트의 공지 주소. 게시판 주소에 글 번호만 붙여 만든다.
    url: str

    # 이 공지를 읽어 온 게시판의 `key`.
    board: str

    # 게시판이 붙인 분류. 예: "수업". 없으면 비운다.
    category: str | None = None

    # 게시판에 적힌 작성 부서. 예: "교무과"
    writer: str

    # 등록일.
    posted_on: date

    # 게시판이 맨 위에 고정해 둔 공지인지.
    sticky: bool

    # 올린 부서의 자리. 확인하지 못했으면 비운다.
    office: NoticeOffice | None = None

    _check_text = field_validator("id", "title", "board", "writer")(_not_blank)

    @field_validator("category")
    @classmethod
    def _category_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("must not be blank; use null when the board gives no category")

        return value

    @field_validator("url")
    @classmethod
    def _url_is_official(cls, value: str) -> str:
        if not value.startswith(OFFICIAL_NOTICE_PREFIX) or any(ch.isspace() for ch in value):
            raise ValueError("notice url must be an official kumoh.ac.kr address")

        return value


class RelatedNoticesRequest(BaseModel):
    """POST /notices/related 요청 본문."""

    # 학생의 질문. 공백만으로는 받지 않는다. 서버는 앞의 500자만 본다.
    question: str = Field(..., max_length=2000)

    @field_validator("question")
    @classmethod
    def _question_not_blank(cls, value: str) -> str:
        return _not_blank(value)


class RelatedNotice(BaseModel):
    """질문과 제목이 맞는 공지 하나. 화면이 제목·날짜·부서·링크로 보여 준다."""

    model_config = ConfigDict(extra="forbid")

    # "게시판 이름표-글 번호". 예: "academic-581375"
    id: str

    # 게시판 목록에 적힌 제목 그대로.
    title: str

    # 학교 사이트의 공지 주소.
    url: str

    # 공지가 실린 게시판의 이름. 예: "학사안내"
    board: str

    # 게시판에 적힌 작성 부서.
    writer: str

    # 등록일.
    posted_on: date

    _check_text = field_validator("id", "title", "board", "writer")(_not_blank)

    @field_validator("url")
    @classmethod
    def _url_is_official(cls, value: str) -> str:
        if not value.startswith(OFFICIAL_NOTICE_PREFIX) or any(ch.isspace() for ch in value):
            raise ValueError("notice url must be an official kumoh.ac.kr address")

        return value


class RelatedNoticesResponse(BaseModel):
    """POST /notices/related 응답 본문."""

    model_config = ConfigDict(extra="forbid")

    # 고를 때 쓴 목록의 상태. 뜻은 `CampusNoticesResponse.status`와 같다.
    status: Literal["ok", "stale", "unavailable"]

    # 그 목록을 학교 사이트에서 읽은 시각. 목록이 없으면 비운다.
    fetched_at: datetime | None

    # 질문과 제목이 맞는 공지. 없으면 빈 목록이다.
    notices: list[RelatedNotice]

    @model_validator(mode="after")
    def _unavailable_is_empty(self) -> "RelatedNoticesResponse":
        if self.status == "unavailable" and (self.notices or self.fetched_at is not None):
            raise ValueError("unavailable means no notices and no fetch time")
        if self.status != "unavailable" and self.fetched_at is None:
            raise ValueError("a served list needs the time it was fetched")

        return self


class CampusNoticePin(BaseModel):
    """지도의 건물 하나와, 그 건물에 있는 부서가 올린 공지들."""

    model_config = ConfigDict(extra="forbid")

    # 지도 자료에 적힌 건물 이름.
    building: str

    # 이 건물에 붙은 공지. 하나 이상이고, 모두 부서의 자리(`office`)가 있어야 한다.
    notices: list[CampusNotice] = Field(min_length=1)

    _check_text = field_validator("building")(_not_blank)

    @field_validator("notices")
    @classmethod
    def _every_notice_has_an_office(cls, value: list[CampusNotice]) -> list[CampusNotice]:
        if any(notice.office is None for notice in value):
            raise ValueError("a pinned notice needs the office that places it")

        return value


class CampusNoticesResponse(BaseModel):
    """서버가 돌려주는 본문."""

    model_config = ConfigDict(extra="forbid")

    # ok: 방금 또는 얼마 전에 읽은 목록. stale: 학교 사이트에 닿지 못해 그전에 읽어 둔 목록.
    # unavailable: 보여 줄 목록이 없음.
    status: Literal["ok", "stale", "unavailable"]

    # 목록을 학교 사이트에서 읽은 시각. 게시판마다 다르면 가장 오래된 시각이다. 목록이 없으면 비운다.
    fetched_at: datetime | None

    boards: list[NoticeBoard]
    pins: list[CampusNoticePin]
    unpinned: list[CampusNotice]

    @field_validator("unpinned")
    @classmethod
    def _unpinned_has_no_office(cls, value: list[CampusNotice]) -> list[CampusNotice]:
        if any(notice.office is not None for notice in value):
            raise ValueError("an unpinned notice must not carry an office")

        return value

    @model_validator(mode="after")
    def _unavailable_is_empty(self) -> "CampusNoticesResponse":
        has_notices = bool(self.pins or self.unpinned)
        if self.status == "unavailable" and (has_notices or self.fetched_at is not None):
            raise ValueError("unavailable means no notices and no fetch time")
        if self.status != "unavailable" and self.fetched_at is None:
            raise ValueError("a served list needs the time it was fetched")

        return self

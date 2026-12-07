"""GET /campus-map 응답에 어떤 필드가 들어가는지 정한 틀(모델).

캠퍼스 지도는 건물 위에 말풍선을 띄운다. 말풍선에는 캠퍼스 안내(`campus_guide`)의 장소 가운데
그 건물에 있다고 자료가 직접 적은 것만 넣는다. 그래서 응답은 두 묶음이다.

- `pins`: 지도 자료의 건물 이름 하나와, 그 건물에 붙은 장소들. 장소는 캠퍼스 안내와 같은 틀이라
  출처(제목·주소·확인일)가 그대로 따라온다.
- `unpinned`: 지도 자료에서 자리를 찾지 못한 장소들. 화면은 이 장소를 지도에 올리지 않는다.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.campus_guide import CampusPlace


class CampusMapPin(BaseModel):
    """지도의 건물 하나와 그 건물에 붙은 장소들."""

    model_config = ConfigDict(extra="forbid")

    # 지도 자료(OpenStreetMap)에 적힌 건물 이름. 화면이 이 이름으로 건물 윤곽을 찾는다.
    building: str

    # 이 건물에 붙은 장소. 하나 이상이어야 말풍선을 띄운다.
    places: list[CampusPlace] = Field(min_length=1)

    @field_validator("building")
    @classmethod
    def _building_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("building must not be blank")

        return value


class CampusMapResponse(BaseModel):
    """서버가 돌려주는 본문."""

    model_config = ConfigDict(extra="forbid")

    pins: list[CampusMapPin]
    unpinned: list[CampusPlace]

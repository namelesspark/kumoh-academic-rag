"""GET /api/v1/campus-map — 캠퍼스 지도의 건물 말풍선에 넣을 장소를 돌려주는 주소.

새 자료를 만들지 않는다. 캠퍼스 안내(`/campus-guide`)와 같은 장소 목록을 받아, 지도 자료의 건물
이름에 붙일 수 있는 것만 건물별로 묶는다. 붙이는 규칙은 `services/campus_map.py`에 있다.
지도의 윤곽 자료(건물·길·땅 높이)는 이 주소가 아니라 `/chat-assets/campus-map-data.json` 파일로 나간다.

?lang=ko|en|zh|hi로 글의 언어를 고를 수 있다(빠지면 ko, 그 밖의 값은 400). 장소는 한국어 이름으로 건물에 붙인 뒤에 옮기므로
어느 언어로 물어도 같은 장소가 같은 건물에 붙는다. 건물 이름은 지도 자료 파일의 이름 표(names)로 옮긴다.
"""

from fastapi import APIRouter, Depends

from app.schemas.campus_guide import CampusPlace
from app.schemas.campus_map import CampusMapResponse
from app.services.building_names import building_name
from app.services.campus_guide import get_campus_places, localize_place
from app.services.campus_map import get_map_building_names, pin_places
from app.services.localize import LangQuery


router = APIRouter()


@router.get("/campus-map", response_model=CampusMapResponse)
async def get_campus_map(
    places: list[CampusPlace] = Depends(get_campus_places),
    building_names: frozenset[str] = Depends(get_map_building_names),
    lang: LangQuery = "ko",
) -> CampusMapResponse:
    """장소를 `{"pins": [...], "unpinned": [...]}` 모양으로 돌려준다.

    받은 장소를 먼저 `CampusPlace`로 검사한다. 공급 함수가 출처 없는 항목이나 정해 두지 않은
    필드를 건네면 이 줄에서 오류가 나고, 잘못된 안내가 말풍선으로 나가지 않는다.

    `async def`인 이유는 campus_guide.py와 같다. 요청 처리 중 대기가 생기면 안 된다.
    """

    checked = [CampusPlace.model_validate(place) for place in places]
    pins, unpinned = pin_places(checked, building_names)
    if lang != "ko":
        pins = [
            pin.model_copy(update={
                "building": building_name(pin.building, lang), "places": [localize_place(place, lang) for place in pin.places],
            })
            for pin in pins
        ]
        unpinned = [localize_place(place, lang) for place in unpinned]
    return CampusMapResponse(pins=pins, unpinned=unpinned)

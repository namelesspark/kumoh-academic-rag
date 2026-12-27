"""GET /api/v1/campus-map/menus — 학생회관과 생활관 식당 여섯 곳의 한 주 식단을 돌려주는 주소.

학교 식단 쪽을 읽어 둔 것(`services/campus_menus.py`)에서 식단을 받아 식당마다 싣는다. 공지(`/campus-map/notices`)처럼
학교 사이트에 닿아야 하는 값이라 늦거나 없을 수 있어 장소 안내(`/campus-map`)와 주소를 나눴다. 식단을 받지 못해도
식당 여섯 곳과 학교 식단 쪽의 주소는 늘 나간다.

?lang=ko|en|zh|hi로 글의 언어를 고를 수 있다(빠지면 ko, 그 밖의 값은 400). 식당 이름·자리·운영 시간, 끼니 이름과
끼니에 딸린 말, 출처 이름을 옮긴다. 음식 이름은 학교가 적은 한국어 그대로이고, `building`은 화면이 지도의 건물을
찾는 열쇠라 어느 언어에서나 한국어 이름이다.

운영 서버는 해외에 있어 학교 사이트에 연결되지 않는다. 그래서 한국에 있는 컴퓨터가 대신 읽어 저장소의
`notice-data` 브랜치에 올려 둔 식단을 먼저 쓴다.
"""

from fastapi import APIRouter, Depends

from app.schemas.campus_menus import CampusMenusResponse
from app.services.campus_menus import MenuFeed, get_menu_feed, menu_places
from app.services.localize import LangQuery


router = APIRouter()


@router.get("/campus-map/menus", response_model=CampusMenusResponse)
async def get_campus_menus(feed: MenuFeed = Depends(get_menu_feed), lang: LangQuery = "ko") -> CampusMenusResponse:
    """식단을 `{"status", "fetched_at", "today", "places"}` 모양으로 돌려준다.

    학교 사이트에 닿지 못해도 오류를 내지 않는다. 그전에 읽어 둔 식단이 있으면 `status`를 "stale"로,
    하나도 없으면 "unavailable"로 적어 200으로 답한다.
    """

    snapshot = await feed.read()
    return CampusMenusResponse(
        status=snapshot.status,
        fetched_at=snapshot.fetched_at,
        today=snapshot.today,
        places=menu_places(snapshot, lang),
    )

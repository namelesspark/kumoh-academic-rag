"""GET /api/v1/campus-map/notices — 캠퍼스 지도의 건물에 올릴 학교 공지를 돌려주는 주소.

학교 공지 게시판 목록을 읽어 둔 것(`services/campus_notices.py`)에서 공지를 받아, 올린 부서의
자리를 확인해 둔 공지만 건물별로 묶는다. 장소 안내(`/campus-map`)와 주소를 나눈 까닭은 둘의
성격이 달라서다. 장소 안내는 코드에 적어 둔 값이라 늘 바로 나가고, 공지는 학교 사이트에 닿아야
하므로 늦거나 없을 수 있다. 공지를 받지 못해도 지도와 장소 안내는 그대로 보여야 한다.

?lang=ko|en|zh|hi로 글의 언어를 고를 수 있다(빠지면 ko, 그 밖의 값은 400). 게시판 이름, 건물 이름, 부서 이름·자리,
부서 자리의 출처 이름만 옮기고, 공지 제목·분류·글쓴이는 학교가 쓴 한국어 그대로 둔다.

운영 서버는 해외에 있어 학교 사이트에 연결되지 않는다. 그래서 한국에 있는 컴퓨터가 대신 읽어 저장소의
`notice-data` 브랜치에 올려 둔 목록을 먼저 쓴다(`services/campus_notices.py`의 넷째 항목).
"""

from fastapi import APIRouter, Depends

from app.schemas.campus_notices import CampusNoticesResponse, NoticeBoard
from app.services.campus_map import get_map_building_names
from app.services.campus_notices import NOTICE_WORDS, NoticeFeed, get_notice_feed, localize_pins, pin_notices
from app.services.localize import LangQuery


router = APIRouter()


@router.get("/campus-map/notices", response_model=CampusNoticesResponse)
async def get_campus_notices(
    feed: NoticeFeed = Depends(get_notice_feed),
    building_names: frozenset[str] = Depends(get_map_building_names),
    lang: LangQuery = "ko",
) -> CampusNoticesResponse:
    """공지를 `{"status", "fetched_at", "boards", "pins", "unpinned"}` 모양으로 돌려준다.

    학교 사이트에 닿지 못해도 오류를 내지 않는다. 그전에 읽어 둔 목록이 있으면 `status`를
    "stale"로, 없으면 "unavailable"로 적어 200으로 답한다. 화면이 이 값을 보고 안내를 바꾼다.
    """

    snapshot = await feed.read()
    pins, unpinned = pin_notices(snapshot.notices, building_names)
    return CampusNoticesResponse(
        status=snapshot.status,
        fetched_at=snapshot.fetched_at,
        boards=[NoticeBoard(key=board.key, title=NOTICE_WORDS(board.title, lang), url=board.url) for board in feed.boards],
        pins=localize_pins(pins, lang),
        unpinned=unpinned,
    )

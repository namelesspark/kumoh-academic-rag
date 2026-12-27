"""GET /api/v1/activity-kinds — 비교과 활동의 갈래마다 볼 곳을 돌려주는 주소.

비교과 추천 화면과 학적 정보의 「비교과 성향」이 쓴다. 늘 모든 갈래를 돌려주고, 학생이 고른 갈래는 받지 않는다.
학생의 선택은 그 학생의 브라우저에만 남는다(`services/activity_kinds.py`).

?lang=ko|en|zh|hi로 글의 언어를 고른다(빠지면 ko, 그 밖의 값은 400). 공지 제목과 글쓴이는 학교가 쓴 한국어 그대로다.
"""

from datetime import datetime

from fastapi import APIRouter, Depends

from app.api.v1.related_notices import read_snapshot
from app.schemas.activity_kinds import ActivityKindsResponse
from app.services.activity_kinds import activity_kinds
from app.services.biskit_recommendations import KST
from app.services.campus_notices import NoticeFeed, get_notice_feed
from app.services.localize import LangQuery


router = APIRouter()


@router.get("/activity-kinds", response_model=ActivityKindsResponse)
async def get_activity_kinds(
    feed: NoticeFeed = Depends(get_notice_feed), lang: LangQuery = "ko",
) -> ActivityKindsResponse:
    """갈래를 `{"status", "fetched_at", "kinds"}` 모양으로 돌려준다.

    공지 목록을 받지 못해도 오류가 아니다. 갈래와 담당 부서는 그대로 주고 공지만 비워 200으로 답한다.
    """

    snapshot = await read_snapshot(feed)
    return ActivityKindsResponse(
        status=snapshot.status,
        fetched_at=snapshot.fetched_at,
        kinds=activity_kinds(
            snapshot.notices, {board.key: board.title for board in feed.boards}, lang, today=datetime.now(KST).date()),
    )

"""학교 공지 게시판의 목록을 읽어, 공지를 올린 부서가 있는 건물에 붙인다.

하는 일은 셋이다.

1. 읽기: 학교 사이트의 공지 게시판 세 곳(학사안내·행사안내·일반소식)의 첫 쪽을 읽는다. 목록에 적힌
   제목·분류·작성 부서·등록일·글 번호만 꺼내고, 공지 본문과 첨부 파일은 읽지 않는다.
2. 아껴 읽기: 한 번 읽은 목록은 30분 동안 다시 읽지 않는다. 방문자가 아무리 많아도 학교 사이트로
   가는 요청은 30분에 게시판마다 한 번이다. 읽기에 실패하면 5분 동안 다시 시도하지 않고, 그전에
   읽어 둔 목록이 있으면 그것을 "이전 목록"이라고 밝히고 돌려준다.
3. 붙이기: 공지를 올린 부서가 어느 건물에 있는지 공식 페이지에서 확인해 둔 표(`OFFICE_RULES`)에
   맞는 공지만 그 건물에 붙인다. 표에 없는 부서의 공지는 건물에 올리지 않는다(`unpinned`).

붙이는 기준은 게시판에 적힌 글자와 표의 글자가 같은지뿐이다. 제목이나 부서 이름의 뜻으로 건물을
짐작하지 않는다. 건물에 붙었다는 것은 "올린 부서가 그 건물에 있다"는 뜻이지, 행사가 그 건물에서
열린다는 뜻이 아니다.

학교 사이트를 읽는 조건(2026-12-08 확인):
- https://www.kumoh.ac.kr/robots.txt 는 모든 방문자에게 파일 내려받기 주소와 입학 질의 게시판만
  막는다. 공지 목록 주소는 막지 않는다. (GPTBot 등 일부 수집기는 이름을 적어 전부 막았다.)
- 이 서버는 요청마다 자기 이름과 저장소 주소를 밝힌다(`USER_AGENT`). 브라우저인 척하지 않는다.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from app.schemas.campus_guide import GuideSource
from app.schemas.campus_notices import CampusNotice, CampusNoticePin, NoticeOffice


log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 게시판
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Board:
    """학교 공지 게시판 하나."""

    key: str
    title: str
    url: str

    # 이 분류의 공지만 쓴다. `None`이면 모두 쓴다.
    only_categories: frozenset[str] | None = None


# 행사안내 게시판은 "교내행사"와 "교외행사"로 나뉜다. 교외행사는 다른 기관의 행사를 대신 알리는
# 글이라 캠퍼스의 건물과 이어지지 않으므로 읽지 않는다.
BOARDS: tuple[Board, ...] = (
    Board("academic", "학사안내", "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do"),
    Board("event", "행사안내", "https://www.kumoh.ac.kr/ko/sub06_01_01_02.do",
          only_categories=frozenset({"교내행사"})),
    Board("general", "일반소식", "https://www.kumoh.ac.kr/ko/sub06_01_01_03.do"),
)

# 게시판 하나에서 쓰는 공지 수. 게시판 첫 쪽은 고정 공지 열 개 안팎과 최근 글 열 개를 보여 준다.
MAX_NOTICES_PER_BOARD = 20


# ---------------------------------------------------------------------------
# 목록 읽기
# ---------------------------------------------------------------------------

MAX_TITLE_CHARS = 300
MAX_WRITER_CHARS = 60
MAX_CATEGORY_CHARS = 40
_ARTICLE_NUMBER = re.compile(r"[0-9]{1,12}")
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_CELLS = ("number", "category", "title", "writer", "date")


class _BoardRows(HTMLParser):
    """게시판 목록 표에서 줄마다 칸의 글자와 제목 링크를 모은다.

    표의 한 줄은 이렇게 생겼다(2026-12-08 학교 사이트).
        <tr class="notice">                         ← 맨 위 고정 공지에만 notice가 붙는다
          <td class="category">[수업]</td>
          <td class="title left"><a href="?mode=view&articleNo=581375&…" title="공지 제목">…</a></td>
          <td class="writer">교무과</td>
          <td class="date">2026-11-03</td>
        </tr>
    제목은 링크의 `title` 속성에서 읽는다. 링크 안쪽 글자에는 "공지" 표시와 모바일용 정보가 섞여 있다.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict] = []
        self._in_body = False
        self._row: dict | None = None
        self._cell: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "tbody":
            self._in_body = True
        elif tag == "tr" and self._in_body:
            self._row = {"sticky": "notice" in classes, "href": None, "link_title": None,
                         **{name: [] for name in _CELLS}}
            self._cell = None
        elif tag == "td" and self._row is not None:
            self._cell = next((name for name in _CELLS if name in classes), None)
        elif tag == "a" and self._row is not None and self._cell == "title" and self._row["href"] is None:
            self._row["href"] = attributes.get("href")
            self._row["link_title"] = attributes.get("title")

    def handle_endtag(self, tag: str) -> None:
        if tag == "td":
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
            self._cell = None
        elif tag == "tbody":
            self._in_body = False
            self._row = None
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._row is not None and self._cell in ("category", "writer", "date"):
            self._row[self._cell].append(data)


def _clean(value: str) -> str:
    """보이지 않는 제어 글자를 빼고, 이어진 공백을 한 칸으로 줄인다."""

    return " ".join("".join(ch if ch.isprintable() else " " for ch in value).split())


def _notice_from_row(row: dict, board: Board) -> CampusNotice | None:
    """표의 한 줄을 공지로 바꾼다. 값이 하나라도 이상하면 그 줄은 버린다(고쳐 쓰지 않는다)."""

    article = parse_qs(urlsplit(row["href"] or "").query).get("articleNo", [""])[0]
    title = _clean(row["link_title"] or "")
    writer = _clean("".join(row["writer"]))
    category = _clean("".join(row["category"]))
    if category.startswith("[") and category.endswith("]"):
        category = category[1:-1].strip()
    posted = _DATE.fullmatch(_clean("".join(row["date"])))
    if not (_ARTICLE_NUMBER.fullmatch(article) and title and writer and posted):
        return None
    if len(title) > MAX_TITLE_CHARS or len(writer) > MAX_WRITER_CHARS or len(category) > MAX_CATEGORY_CHARS:
        return None
    try:
        posted_on = date(int(posted.group(1)), int(posted.group(2)), int(posted.group(3)))
    except ValueError:
        return None

    # 주소는 게시판 주소에 숫자로 확인한 글 번호만 붙여 만든다. 목록에 적힌 링크를 그대로 쓰지 않는다.
    return CampusNotice(
        id=f"{board.key}-{article}",
        title=title,
        url=f"{board.url}?mode=view&articleNo={article}",
        board=board.key,
        category=category or None,
        writer=writer,
        posted_on=posted_on,
        sticky=bool(row["sticky"]),
    )


def parse_board(page: str, board: Board) -> list[CampusNotice]:
    """게시판 목록 쪽(HTML)에서 공지를 꺼낸다. 순서는 게시판에 보이는 순서다."""

    parser = _BoardRows()
    parser.feed(page)
    parser.close()

    notices: list[CampusNotice] = []
    seen: set[str] = set()
    for row in parser.rows:
        notice = _notice_from_row(row, board)
        if notice is None or notice.id in seen:
            continue
        seen.add(notice.id)
        notices.append(notice)

    return notices


# ---------------------------------------------------------------------------
# 부서의 자리 (공식 페이지에서 확인한 것만)
# ---------------------------------------------------------------------------

# 아래 표의 사실은 2026-12-08에 각 공식 페이지를 열어 본문과 대조했다. 다시 대조하면 날짜를 바꾼다.
CHECKED_ON = date(2026, 12, 8)


def _source(title: str, url: str) -> GuideSource:
    """`CHECKED_ON`에 대조한 출처 하나. `title`은 그 페이지를 가리키는 짧은 이름이다."""

    return GuideSource(title=title, url=url, checked_on=CHECKED_ON)


# "학사 관련 담당부서 전화번호" 표. 부서명과 위치(예: 교무처 학사관리팀 / 본관 303호)를 함께 적는다.
ACADEMIC_CONTACTS = _source("학사 관련 담당부서 전화번호", "https://www.kumoh.ac.kr/ko/sub02_03_03_01.do")
# 기구표. 어느 과 아래에 어느 팀이 있는지 적는다(교무처 → 교무과 → 학사관리팀 등).
ORG_CHART = _source("기구표", "https://www.kumoh.ac.kr/ko/sub01_03_02.do")
# 학생처 소개의 "위치 및 연락처". 학생상담센터 : 학생회관 202호.
STUDENT_AFFAIRS = _source("학생처 소개", "https://www.kumoh.ac.kr/ko/sub01_03_02_01.do")
# 입학처 사이트 바닥글의 주소. "경북 구미시 대학로 61 본관 301호".
ADMISSIONS_SITE = _source("입학안내 사이트", "https://iphak.kumoh.ac.kr/ipsi/index.do")
# 국제교류교육원 사이트 바닥글의 주소. "국제교육관 103호 국제교류교육원".
INTERNATIONAL_SITE = _source("국제교류교육원 사이트", "https://iplec.kumoh.ac.kr/iplec/index.do")
# 학교 공식 캠퍼스 맵. 건물마다 들어 있는 부서를 적는다(국제교육관 — 국제교류교육원,
# 생활관(관리동) — 푸름관·오름관 행정실).
OFFICIAL_CAMPUS_MAP = _source("캠퍼스 맵", "https://www.kumoh.ac.kr/ko/campusMap.do")


@dataclass(frozen=True)
class OfficeRule:
    """"이런 공지는 이 부서가 올렸고, 그 부서는 이 건물에 있다"는 확인된 사실 하나.

    조건은 게시판에 적힌 글자와 글자까지 같아야 맞는다. 적지 않은 조건(`None`)은 보지 않는다.
    """

    # 지도 자료의 건물 이름.
    building: str
    office: NoticeOffice

    # 게시판의 작성 부서.
    writer: str | None = None
    # 게시판(`Board.key`).
    board: str | None = None
    # 게시판이 붙인 분류.
    category: str | None = None
    # 제목의 첫머리. 학교 공지는 올린 부서를 "[학생상담센터] …"처럼 제목 앞에 적기도 한다.
    title_prefix: str | None = None

    def __post_init__(self) -> None:
        if self.writer is None and self.title_prefix is None:
            raise ValueError("an office rule needs a writer or a title prefix")

    def matches(self, notice: CampusNotice) -> bool:
        return (
            (self.writer is None or notice.writer == self.writer)
            and (self.board is None or notice.board == self.board)
            and (self.category is None or notice.category == self.category)
            and (self.title_prefix is None or notice.title.startswith(self.title_prefix))
        )


# 위에서부터 보고 처음 맞는 규칙을 쓴다. 제목 첫머리로 부서를 밝힌 공지가 먼저다.
#
# 넣지 않은 부서와 그 까닭(2026-12-08):
# - 학생과: 아래 팀이 본관(학생지원팀)과 학생회관(학생복지팀·학생상담센터)에 나뉘어 있다. 그래서
#   학사안내 게시판의 "장학" 분류(공식 표가 장학업무를 학생지원팀 일로 적는다)와, 제목이
#   "[학생상담센터]"로 시작하는 공지만 붙인다. 그 밖의 학생과 공지는 붙이지 않는다.
# - 교무과: 공식 표에 자리가 적힌 팀은 학사관리팀뿐이다. 학사안내 게시판의 교무과 공지(수업·학적·
#   성적·졸업)는 공식 표가 학사관리팀 일로 적은 것이라 그 팀의 자리에 붙인다. 다른 게시판의
#   교무과 공지는 붙이지 않는다.
# - 총무과, 취업지원본부, AX교수학습센터, AX정보화본부, 대학원학사지원실, 사회봉사센터, RC교육과 등:
#   지금 부서 이름으로 자리를 적은 공식 페이지를 찾지 못했다. 옛 이름의 자리로 짐작하지 않는다.
# - 평생교육원: 신평동 캠퍼스에 있어 이 지도(양호동 캠퍼스)에 없다.
OFFICE_RULES: tuple[OfficeRule, ...] = (
    OfficeRule(
        building="학생회관",
        office=NoticeOffice(label="학생상담센터", room="학생회관 202호", sources=[STUDENT_AFFAIRS]),
        title_prefix="[학생상담센터]",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="교무처 학사관리팀", room="본관 303호", sources=[ACADEMIC_CONTACTS, ORG_CHART]),
        writer="교무과",
        board="academic",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="학생처 학생지원팀", room="본관 101호", sources=[ACADEMIC_CONTACTS, ORG_CHART]),
        writer="학생과",
        board="academic",
        category="장학",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="사무국 시설안전과", room="본관 403호", sources=[ACADEMIC_CONTACTS]),
        writer="시설안전과",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="입학처", room="본관 301호", sources=[ADMISSIONS_SITE, ORG_CHART]),
        writer="입학과",
    ),
    OfficeRule(
        building="국제교육관",
        office=NoticeOffice(label="국제교류교육원", room="국제교육관 103호",
                            sources=[INTERNATIONAL_SITE, OFFICIAL_CAMPUS_MAP]),
        writer="국제교류교육원",
    ),
    # 지도 자료(OpenStreetMap)는 이 건물을 "관리동"이라고 적고, 학교 캠퍼스 맵은 "생활관(관리동)"이라고
    # 적는다. 캠퍼스 맵의 좌표가 지도 자료의 "관리동" 윤곽에서 5 m 떨어져 있다.
    OfficeRule(
        building="관리동",
        office=NoticeOffice(label="생활관 행정실", room="생활관(관리동)", sources=[OFFICIAL_CAMPUS_MAP, ORG_CHART]),
        writer="생활관",
    ),
)


def office_for(notice: CampusNotice, rules: Sequence[OfficeRule] = OFFICE_RULES) -> OfficeRule | None:
    """공지 하나에 맞는 첫 규칙을 돌려준다. 없으면 `None`이다."""

    return next((rule for rule in rules if rule.matches(notice)), None)


def pin_notices(
    notices: Iterable[CampusNotice],
    building_names: Collection[str],
    rules: Sequence[OfficeRule] = OFFICE_RULES,
) -> tuple[list[CampusNoticePin], list[CampusNotice]]:
    """공지를 건물별 묶음과 붙이지 못한 공지로 나눈다.

    묶음은 공지가 많은 건물부터 놓고, 묶음 안과 붙이지 못한 공지는 받은 순서를 따른다.
    규칙이 가리키는 건물이 지도에 없으면 그 공지도 붙이지 않는다.
    """

    grouped: dict[str, list[CampusNotice]] = {}
    unpinned: list[CampusNotice] = []
    for notice in notices:
        rule = office_for(notice, rules)
        if rule is None or rule.building not in building_names:
            unpinned.append(notice.model_copy(update={"office": None}))
        else:
            grouped.setdefault(rule.building, []).append(notice.model_copy(update={"office": rule.office}))

    pins = [CampusNoticePin(building=building, notices=found) for building, found in grouped.items()]
    pins.sort(key=lambda pin: -len(pin.notices))
    return pins, unpinned


# ---------------------------------------------------------------------------
# 학교 사이트에 요청 보내기
# ---------------------------------------------------------------------------

# 요청마다 밝히는 이름. 학교 담당자가 이 요청이 어디서 오는지 알고 연락하거나 막을 수 있게 한다.
USER_AGENT = "kumoh-academic-rag campus notice map (+https://github.com/namelesspark/kumoh-academic-rag)"
MAX_PAGE_BYTES = 1_500_000
CONNECT_TIMEOUT_SECONDS = 5.0
READ_TIMEOUT_SECONDS = 8.0


class NoticeFetchError(Exception):
    """게시판 쪽을 받지 못했거나, 받은 것이 게시판 목록이 아니다."""


async def fetch_board_page(url: str) -> str:
    """게시판 목록 쪽 하나를 받아 글자로 돌려준다. 다른 주소로 넘기는 응답은 따라가지 않는다."""

    import httpx  # 실제 전송에서만 불러온다. 테스트는 이 함수 자리에 가짜를 끼운다.

    timeout = httpx.Timeout(READ_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html", "Accept-Language": "ko"}
    body = bytearray()
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers=headers) as client:
        async with client.stream("GET", url) as reply:
            if reply.status_code != 200:
                raise NoticeFetchError(f"status {reply.status_code}")
            async for chunk in reply.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_PAGE_BYTES:
                    raise NoticeFetchError("page too large")

    return body.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# 읽어 둔 목록
# ---------------------------------------------------------------------------

FRESH_SECONDS = 30 * 60
RETRY_SECONDS = 5 * 60
KEEP_SECONDS = 24 * 60 * 60

Fetch = Callable[[str], Awaitable[str]]


@dataclass
class _Shelf:
    """게시판 하나에서 읽어 둔 것."""

    notices: list[CampusNotice] = field(default_factory=list)
    # 마지막으로 읽기에 성공한 때(`clock` 기준)와 그 시각.
    read_at: float | None = None
    read_time: datetime | None = None
    # 마지막으로 읽기를 시도한 때와, 그 시도가 실패했는지.
    tried_at: float | None = None
    failed: bool = False


@dataclass(frozen=True)
class NoticeSnapshot:
    """지금 돌려줄 공지 목록."""

    status: str
    fetched_at: datetime | None
    notices: tuple[CampusNotice, ...]


class NoticeFeed:
    """게시판 목록을 읽어 두었다가 돌려준다. 서버 하나에 하나만 둔다."""

    def __init__(
        self,
        fetch: Fetch | None = None,
        *,
        boards: Sequence[Board] = BOARDS,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._fetch = fetch or fetch_board_page
        self._boards = tuple(boards)
        self._clock = clock
        self._now = now
        self._shelves = {board.key: _Shelf() for board in self._boards}
        self._lock: asyncio.Lock | None = None

    @property
    def boards(self) -> tuple[Board, ...]:
        return self._boards

    def _due(self, board: Board) -> bool:
        shelf = self._shelves[board.key]
        current = self._clock()
        if shelf.read_at is not None and current - shelf.read_at < FRESH_SECONDS:
            return False
        if shelf.tried_at is not None and current - shelf.tried_at < RETRY_SECONDS:
            return False

        return True

    async def _refresh(self, board: Board) -> bool:
        """게시판 하나를 다시 읽는다. 성공했는지를 돌려준다. 실패해도 예외를 올리지 않는다."""

        shelf = self._shelves[board.key]
        shelf.tried_at = self._clock()
        try:
            notices = parse_board(await self._fetch(board.url), board)
            if not notices:
                # 차단 안내 쪽이나 바뀐 화면처럼, 받긴 했지만 목록이 아닌 경우다.
                raise NoticeFetchError("no notice rows")
        except Exception as error:  # noqa: BLE001 - 네트워크 오류는 종류가 많고, 어느 것이든 "못 읽음"이다
            shelf.failed = True
            log.warning("학교 공지 게시판을 읽지 못했습니다: %s (%s)", board.key, type(error).__name__)
            return False

        wanted = [notice for notice in notices
                  if board.only_categories is None or notice.category in board.only_categories]
        shelf.notices = wanted[:MAX_NOTICES_PER_BOARD]
        shelf.read_at = self._clock()
        shelf.read_time = self._now()
        shelf.failed = False
        return True

    async def read(self) -> NoticeSnapshot:
        """공지 목록을 돌려준다. 다시 읽을 때가 된 게시판이 있으면 먼저 읽는다.

        게시판은 하나씩 차례로 읽는다. 하나가 실패하면 이번에는 나머지를 읽지 않는다. 학교 사이트에
        닿지 않을 때 방문자를 오래 기다리게 하지 않고, 사이트에도 요청을 거듭 보내지 않기 위해서다.
        """

        if any(self._due(board) for board in self._boards):
            if self._lock is None:
                self._lock = asyncio.Lock()
            async with self._lock:
                reachable = True
                for board in self._boards:
                    if not self._due(board):
                        continue
                    if reachable:
                        reachable = await self._refresh(board)
                    else:
                        shelf = self._shelves[board.key]
                        shelf.tried_at = self._clock()
                        shelf.failed = True

        return self._snapshot()

    def _snapshot(self) -> NoticeSnapshot:
        current = self._clock()
        usable = [
            shelf for shelf in self._shelves.values()
            if shelf.read_at is not None and current - shelf.read_at < KEEP_SECONDS
        ]
        if not usable:
            return NoticeSnapshot(status="unavailable", fetched_at=None, notices=())

        complete = len(usable) == len(self._shelves) and not any(shelf.failed for shelf in usable)
        notices = [notice for shelf in usable for notice in shelf.notices]
        # 새 공지부터. 같은 날짜끼리는 게시판 순서와 게시판 안의 순서를 그대로 둔다.
        notices.sort(key=lambda notice: notice.posted_on, reverse=True)
        return NoticeSnapshot(
            status="ok" if complete else "stale",
            fetched_at=min(shelf.read_time for shelf in usable),
            notices=tuple(notices),
        )


_FEED = NoticeFeed()


async def get_notice_feed() -> NoticeFeed:
    """공지 목록을 건네는 공급 함수. 테스트는 이 자리에 가짜 전송을 쓰는 목록을 끼워 넣는다."""

    return _FEED

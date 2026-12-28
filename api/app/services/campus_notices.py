"""학교 공지 게시판의 목록을 읽어, 공지를 올린 부서가 있는 건물에 붙인다.

하는 일은 셋이다.

1. 읽기: 학교 사이트의 공지 게시판 세 곳(학사안내·행사안내·일반소식)의 첫 쪽을 읽는다. 목록에 적힌
   제목·분류·작성 부서·등록일·글 번호만 꺼내고, 공지 본문과 첨부 파일은 읽지 않는다.
2. 아껴 읽기: 한 번 읽은 목록은 30분 동안 다시 읽지 않는다. 방문자가 아무리 많아도 학교 사이트로
   가는 요청은 30분에 게시판마다 한 번이다. 읽기에 실패하면 5분 동안 다시 시도하지 않고, 그전에
   읽어 둔 목록이 있으면 그것을 "이전 목록"이라고 밝히고 돌려준다.
3. 붙이기: 공지를 올린 부서가 어느 건물에 있는지 공식 페이지에서 확인해 둔 표(`OFFICE_RULES`)에
   맞는 공지만 그 건물에 붙인다. 표에 없는 부서의 공지는 건물에 올리지 않는다(`unpinned`).

4. 대신 읽은 목록 쓰기(2026-12-09): 운영 서버는 해외에 있어 학교 사이트에 연결되지 않는다
   (싱가포르의 서버와 미국의 GitHub Actions 실행기 모두 연결 단계에서 시간 초과). 그래서 한국에 있는
   컴퓨터가 이 파일의 읽기 코드로 게시판을 읽어 저장소의 `notice-data` 브랜치에 목록을 올려 두고
   (`api/scripts/publish_campus_notices.py`), 서버는 그 목록을 먼저 본다. 올려 둔 목록이 두 시간 안에
   읽은 것이면 그대로 쓰고 학교 사이트에는 요청하지 않는다. 더 오래됐으면 학교 사이트를 직접 읽어 보고,
   그것도 안 되면 올려 둔 목록을 "이전 목록"이라고 밝히고 돌려준다. 올려 둔 목록도 직접 읽은 것과 같은
   규칙으로 다시 확인하고, 하나라도 맞지 않으면 통째로 버린다.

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
import json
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
from app.services.building_names import building_name, place_in_building
from app.services.localize import Lang, Phrasebook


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

# 아래 표의 사실은 각 공식 페이지를 열어 본문과 대조한 것이다. 처음 대조한 날이 `CHECKED_ON`이고,
# 2026-12-27에 새로 대조한 페이지에는 `ADDED_ON`을 적는다. 다시 대조하면 그 출처의 날짜만 바꾼다.
CHECKED_ON = date(2026, 12, 8)
ADDED_ON = date(2026, 12, 27)


def _source(title: str, url: str, checked_on: date = CHECKED_ON) -> GuideSource:
    """대조한 출처 하나. `title`은 그 페이지를 가리키는 짧은 이름이다."""

    return GuideSource(title=title, url=url, checked_on=checked_on)


# "학사 관련 담당부서 전화번호" 표. 부서명과 위치(예: 교무처 학사관리팀 / 본관 303호)를 함께 적는다.
ACADEMIC_CONTACTS = _source("학사 관련 담당부서 전화번호", "https://www.kumoh.ac.kr/ko/sub02_03_03_01.do")
# 기구표. 어느 과 아래에 어느 팀이 있는지 적는다(교무처 → 교무과 → 학사관리팀 등).
ORG_CHART = _source("기구표", "https://www.kumoh.ac.kr/ko/sub01_03_02.do")
# 교무처 소개. 교무처(학사관리팀,교수인사팀,교무팀) : 대학본관 303호.
ACADEMIC_AFFAIRS = _source("교무처 소개", "https://www.kumoh.ac.kr/ko/sub01_03_01_01.do", ADDED_ON)
# 학생처 소개의 "위치 및 연락처". 학생지원팀 : 본관 101호, 학생복지팀 : 학생회관 101호,
# 학생상담센터 : 학생회관 202호, 장애학생지원센터 : 학생회관 202-8호.
STUDENT_AFFAIRS = _source("학생처 소개", "https://www.kumoh.ac.kr/ko/sub01_03_02_01.do", ADDED_ON)
# 기획협력처 소개. 본관 601호.
PLANNING_OFFICE = _source("기획협력처 소개", "https://www.kumoh.ac.kr/ko/sub01_03_03_01.do", ADDED_ON)
# 사무국 소개. 총무과(총무팀) : 대학본관 502호, 총무과(예비군연대) : 디지털관 222호.
ADMINISTRATION = _source("사무국 소개", "https://www.kumoh.ac.kr/ko/sub01_03_04_01.do", ADDED_ON)
# 미래교육혁신본부 소개. 교육혁신과 : 공동실험실습관 201호, 공학교육혁신센터 : 공동실험실습관 313호,
# AX교수학습센터 : 공동실험실습관 201호, 벤처창업관 318호.
EDUCATION_INNOVATION = _source("미래교육혁신본부 소개", "https://www.kumoh.ac.kr/ko/sub01_03_06_01.do", ADDED_ON)
# 대학원 학사지원실의 자리. 본관 201호.
GRADUATE_OFFICE = _source("대학원 학사지원실 안내", "https://cam.kumoh.ac.kr/cam/sub010502.do", ADDED_ON)
# 사회봉사센터가 자기 자리를 적은 공지. 사회봉사센터(본관 101호).
VOLUNTEER_NOTICE = _source(
    "사회봉사센터 공지", "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo=573141", ADDED_ON)
# 복지시설 안내의 생활협동조합 사무실. 학생회관 102호.
CO_OP = _source("생활협동조합 안내", "https://www.kumoh.ac.kr/ko/sub04_03_05_03.do", ADDED_ON)
# 교내 전화번호. AX정보화본부의 번호가 "학사 관련 담당부서 전화번호" 표의 정보전산원(도서관 4층)과 같다.
CAMPUS_PHONES = _source("교내 전화번호", "https://www.kumoh.ac.kr/ko/campusTel.do", ADDED_ON)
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
    # 제목에 이 가운데 하나라도 있어야 한다. 한 과의 팀들이 다른 건물에 나뉘어 있을 때, 공식 페이지가 어느 팀의
    # 일이라고 적은 낱말로 팀을 가린다. 이것만으로는 규칙을 만들 수 없다(작성 부서나 제목 첫머리가 함께 있어야 한다).
    title_words: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.writer is None and self.title_prefix is None:
            raise ValueError("an office rule needs a writer or a title prefix")

    def matches(self, notice: CampusNotice) -> bool:
        return (
            (self.writer is None or notice.writer == self.writer)
            and (self.board is None or notice.board == self.board)
            and (self.category is None or notice.category == self.category)
            and (self.title_prefix is None or notice.title.startswith(self.title_prefix))
            and (not self.title_words or any(word in notice.title for word in self.title_words))
        )


# 위에서부터 보고 처음 맞는 규칙을 쓴다. 제목 첫머리로 부서를 밝힌 공지가 먼저다.
#
# 팀이 두 건물에 나뉜 과:
# - 학생과: 학생지원팀은 본관 101호, 학생복지팀은 학생회관 101호다. 학생처 소개가 학생복지팀 일로 적은 낱말
#   (학생식당, 보험, 의료지원실, 생활협동조합 등)이 제목에 있으면 학생회관에, 나머지는 학생처가 첫 줄에 적은
#   본관 101호에 붙인다.
# - 총무과: 예비군연대만 디지털관 222호이고 나머지는 본관 502호다.
#
# 넣지 않은 부서와 그 까닭(2026-12-27):
# - 취업지원본부, 기술창업팀, 앵커사업단: 교내 전화번호, 부서 소개, 공지 본문, 학생역량관리시스템에서 자리를
#   찾지 못했다. 이름의 뜻으로 건물을 짐작하지 않는다.
# - 평생교육원: 신평동 캠퍼스에 있어 이 지도(양호동 캠퍼스)에 없다.
OFFICE_RULES: tuple[OfficeRule, ...] = (
    OfficeRule(
        building="학생회관",
        office=NoticeOffice(label="학생상담센터", room="학생회관 202호", sources=[STUDENT_AFFAIRS]),
        title_prefix="[학생상담센터]",
    ),
    OfficeRule(
        building="학생회관",
        office=NoticeOffice(label="장애학생지원센터", room="학생회관 202-8호", sources=[STUDENT_AFFAIRS]),
        writer="장애학생지원센터",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="교무처 학사관리팀", room="본관 303호", sources=[ACADEMIC_CONTACTS, ORG_CHART]),
        writer="교무과",
        board="academic",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="교무처 교무과", room="본관 303호", sources=[ACADEMIC_AFFAIRS, ORG_CHART]),
        writer="교무과",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="학생처 학생지원팀", room="본관 101호", sources=[ACADEMIC_CONTACTS, ORG_CHART]),
        writer="학생과",
        board="academic",
        category="장학",
    ),
    # 게시판에 "[학생성공과]"라고 적힌 장학 공지. 장학업무의 자리는 공식 표가 학생지원팀(본관 101호)으로 적는다.
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="학생처 학생지원팀", room="본관 101호", sources=[ACADEMIC_CONTACTS, ORG_CHART]),
        writer="[학생성공과]",
        board="academic",
        category="장학",
    ),
    OfficeRule(
        building="학생회관",
        office=NoticeOffice(label="학생처 학생복지팀", room="학생회관 101호", sources=[STUDENT_AFFAIRS]),
        writer="학생과",
        title_words=("학생식당", "보험", "의료지원", "후생복지", "생활협동조합", "생협"),
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="학생처 학생과", room="본관 101호", sources=[STUDENT_AFFAIRS, ORG_CHART]),
        writer="학생과",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="사회봉사센터", room="본관 101호", sources=[VOLUNTEER_NOTICE]),
        writer="사회봉사센터",
    ),
    OfficeRule(
        building="디지털관",
        office=NoticeOffice(label="사무국 총무과 예비군연대", room="디지털관 222호", sources=[ADMINISTRATION]),
        writer="총무과",
        title_words=("예비군",),
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="사무국 총무과", room="본관 502호", sources=[ADMINISTRATION]),
        writer="총무과",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="기획협력처 기획협력과", room="본관 601호", sources=[PLANNING_OFFICE]),
        writer="기획협력과",
    ),
    OfficeRule(
        building="본관",
        office=NoticeOffice(label="대학원학사지원실", room="본관 201호", sources=[GRADUATE_OFFICE]),
        writer="대학원학사지원실",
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
    # OpenStreetMap은 이 건물을 "관리동"이라고 적고, 학교 캠퍼스 맵은 "생활관(관리동)"이라고 적는다. 캠퍼스 맵의
    # 좌표가 그 윤곽에서 5 m 떨어져 있다. 지도에는 "생활관"으로 적는다(campus_map.py의 설명).
    OfficeRule(
        building="생활관",
        office=NoticeOffice(label="생활관 행정실", room="생활관(관리동)", sources=[OFFICIAL_CAMPUS_MAP, ORG_CHART]),
        writer="생활관",
    ),
    OfficeRule(
        building="학생회관",
        office=NoticeOffice(label="소비자생활협동조합", room="학생회관 102호", sources=[CO_OP]),
        writer="(사)국립금오공과대학교소비자생활협동조합",
    ),
    # 자리가 두 곳(공동실험실습관 201호, 벤처창업관 318호)이다. 학교 캠퍼스 맵이 이 센터의 전화번호를 벤처창업관의
    # 교수학습개발센터에 적고 있어 그쪽에 붙인다.
    OfficeRule(
        building="벤처창업관",
        office=NoticeOffice(label="AX교수학습센터", room="벤처창업관 318호",
                            sources=[EDUCATION_INNOVATION, OFFICIAL_CAMPUS_MAP]),
        writer="AX교수학습센터",
    ),
    OfficeRule(
        building="공동실험실습관",
        office=NoticeOffice(label="공학교육혁신센터", room="공동실험실습관 313호", sources=[EDUCATION_INNOVATION]),
        writer="공학교육혁신센터",
    ),
    OfficeRule(
        building="공동실험실습관",
        office=NoticeOffice(label="교육혁신과", room="공동실험실습관 201호", sources=[EDUCATION_INNOVATION]),
        writer="교육혁신과",
    ),
    OfficeRule(
        building="도서관",
        office=NoticeOffice(label="AX정보화본부", room="도서관 4층", sources=[CAMPUS_PHONES, ACADEMIC_CONTACTS]),
        writer="AX정보화본부",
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
# 영어·중국어 (#116 화면 언어 설정)
# ---------------------------------------------------------------------------

# 게시판 이름, 부서 이름과 자리, 부서 자리를 확인한 출처 이름만 옮긴다. 모두 팀이 옮긴 글이다.
# 공지 제목·분류·글쓴이는 학교가 게시판에 쓴 글이라 옮기지 않는다(화면이 한국어 표시를 붙인다).
NOTICE_WORDS = Phrasebook({
    # 게시판
    "학사안내": ("Academic notices", "学务公告"),
    "행사안내": ("Events", "活动公告"),
    "일반소식": ("General news", "一般消息"),
    # 부서
    "학생상담센터": ("Student Counseling Center", "学生咨询中心"),
    "교무처 학사관리팀": ("Office of Academic Affairs · Academic Management Team", "教务处 学务管理组"),
    "교무처 교무과": ("Office of Academic Affairs · Academic Affairs Division", "教务处 教务科"),
    "학생처 학생지원팀": ("Office of Student Affairs · Student Support Team", "学生处 学生支援组"),
    "학생처 학생복지팀": ("Office of Student Affairs · Student Welfare Team", "学生处 学生福利组"),
    "학생처 학생과": ("Office of Student Affairs · Student Affairs Division", "学生处 学生科"),
    "장애학생지원센터": ("Support Center for Students with Disabilities", "残障学生支援中心"),
    "사회봉사센터": ("Community Service Center", "社会服务中心"),
    "사무국 총무과": ("Administration Bureau · General Affairs Division", "事务局 总务科"),
    "사무국 총무과 예비군연대": ("Administration Bureau · Reserve Forces Regiment", "事务局 总务科 预备军联队"),
    "기획협력처 기획협력과": ("Office of Planning and Cooperation · Planning and Cooperation Division", "企划合作处 企划合作科"),
    "대학원학사지원실": ("Graduate School Academic Support Office", "研究生院学务支援室"),
    "소비자생활협동조합": ("Consumer Co-op", "消费者生活协同组合"),
    "AX교수학습센터": ("AX Center for Teaching and Learning", "AX 教学学习中心"),
    "공학교육혁신센터": ("Innovation Center for Engineering Education", "工程教育创新中心"),
    "교육혁신과": ("Educational Innovation Division", "教育创新科"),
    "AX정보화본부": ("AX Information Services Center", "AX 信息化本部"),
    "사무국 시설안전과": ("Administration Bureau · Facilities and Safety Division", "事务局 设施安全科"),
    "입학처": ("Office of Admissions", "招生处"),
    "국제교류교육원": ("Institute of International Exchange and Education", "国际交流教育院"),
    "생활관 행정실": ("Dormitory Administration Office", "宿舍行政室"),
    # 출처
    ACADEMIC_CONTACTS.title: ("Academic affairs contacts", "学务相关部门电话"),
    ORG_CHART.title: ("Organization chart", "组织机构图"),
    ACADEMIC_AFFAIRS.title: ("About the Office of Academic Affairs", "教务处介绍"),
    STUDENT_AFFAIRS.title: ("About the Office of Student Affairs", "学生处介绍"),
    PLANNING_OFFICE.title: ("About the Office of Planning and Cooperation", "企划合作处介绍"),
    ADMINISTRATION.title: ("About the Administration Bureau", "事务局介绍"),
    EDUCATION_INNOVATION.title: ("About the Future Education Innovation Headquarters", "未来教育创新本部介绍"),
    GRADUATE_OFFICE.title: ("Graduate School Academic Support Office", "研究生院学务支援室介绍"),
    VOLUNTEER_NOTICE.title: ("Community Service Center notice", "社会服务中心公告"),
    CO_OP.title: ("Consumer Co-op", "生活协同组合介绍"),
    CAMPUS_PHONES.title: ("Campus phone numbers", "校内电话"),
    ADMISSIONS_SITE.title: ("Admissions website", "招生网站"),
    INTERNATIONAL_SITE.title: ("Institute of International Exchange and Education website", "国际交流教育院网站"),
    OFFICIAL_CAMPUS_MAP.title: ("Campus map", "校园地图"),
})


def localize_office(office: NoticeOffice | None, lang: Lang) -> NoticeOffice | None:
    """부서 이름·자리·출처 이름을 화면 언어로 옮긴다. 자리는 건물 이름 표(building_names.py)로 옮긴다."""

    if office is None or lang == "ko":
        return office
    return office.model_copy(update={
        "label": NOTICE_WORDS(office.label, lang),
        "room": place_in_building(office.room, lang),
        "sources": [source.model_copy(update={"title": NOTICE_WORDS(source.title, lang)}) for source in office.sources],
    })


def localize_pins(pins: list[CampusNoticePin], lang: Lang) -> list[CampusNoticePin]:
    """건물 이름과 공지마다의 부서를 옮긴다. 공지 제목·분류·글쓴이는 그대로다."""

    if lang == "ko":
        return pins
    return [
        pin.model_copy(update={
            "building": building_name(pin.building, lang),
            "notices": [notice.model_copy(update={"office": localize_office(notice.office, lang)}) for notice in pin.notices],
        })
        for pin in pins
    ]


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


async def _fetch_text(url: str, accept: str, max_bytes: int) -> str:
    """주소 하나를 받아 글자로 돌려준다. 다른 주소로 넘기는 응답은 따라가지 않고, 정한 크기를 넘으면 버린다."""

    import httpx  # 실제 전송에서만 불러온다. 테스트는 전송 함수 자리에 가짜를 끼운다.

    timeout = httpx.Timeout(READ_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS)
    headers = {"User-Agent": USER_AGENT, "Accept": accept, "Accept-Language": "ko"}
    body = bytearray()
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers=headers) as client:
        async with client.stream("GET", url) as reply:
            if reply.status_code != 200:
                raise NoticeFetchError(f"status {reply.status_code}")
            async for chunk in reply.aiter_bytes():
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise NoticeFetchError("page too large")

    return body.decode("utf-8", errors="replace")


async def fetch_board_page(url: str) -> str:
    """게시판 목록 쪽 하나를 받아 글자로 돌려준다."""

    return await _fetch_text(url, "text/html", MAX_PAGE_BYTES)


# ---------------------------------------------------------------------------
# 대신 읽어 올려 둔 목록
# ---------------------------------------------------------------------------

# 한국에 있는 컴퓨터가 올려 두는 목록의 주소. 이 저장소의 `notice-data` 브랜치에 있는 파일 하나다.
RELAY_URL = "https://raw.githubusercontent.com/namelesspark/kumoh-academic-rag/notice-data/campus-notices.json"
RELAY_VERSION = 1
MAX_RELAY_BYTES = 300_000
# 학교 사이트에서 읽은 지 이 시간이 안 된 목록은 방금 읽은 것으로 친다. 올리는 쪽은 30분마다 읽고,
# 바뀐 것이 없어도 한 시간에 한 번은 읽은 시각을 새로 올린다. 한 번 거른 것까지는 봐준다.
RELAY_OK_SECONDS = 2 * 60 * 60
# 올려 둔 목록은 5분에 한 번만 다시 받는다. 받지 못했을 때도 5분을 기다린다.
RELAY_FRESH_SECONDS = 5 * 60
# 올린 컴퓨터와 서버의 시계 차이로 읽은 시각이 조금 앞설 수 있다. 이보다 더 앞선 목록은 믿지 않는다.
MAX_CLOCK_SKEW_SECONDS = 5 * 60

_RELAY_KEYS = frozenset({"version", "fetched_at", "notices"})
_RELAY_NOTICE_KEYS = frozenset({"id", "title", "url", "board", "category", "writer", "posted_on", "sticky"})


@dataclass(frozen=True)
class RelayList:
    """대신 읽어 올려 둔 목록 하나."""

    # 올린 컴퓨터가 학교 사이트에서 읽은 시각.
    fetched_at: datetime
    notices: tuple[CampusNotice, ...]


def relay_payload(notices: Iterable[CampusNotice], fetched_at: datetime) -> dict:
    """올려 둘 목록의 모양. 부서의 자리(`office`)는 넣지 않는다. 자리는 서버가 자기 표로 붙인다."""

    return {
        "version": RELAY_VERSION,
        "fetched_at": fetched_at.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "notices": [notice.model_dump(mode="json", exclude={"office"}) for notice in notices],
    }


def _relay_notice(item: object, boards: dict[str, Board]) -> CampusNotice:
    """올려 둔 목록의 한 줄을 공지로 바꾼다. 직접 읽을 때 만드는 값과 글자 하나라도 다르면 받지 않는다."""

    if not isinstance(item, dict) or set(item) != _RELAY_NOTICE_KEYS:
        raise NoticeFetchError("relay notice fields")
    board = boards.get(item["board"]) if isinstance(item["board"], str) else None
    title, writer, category, sticky = item["title"], item["writer"], item["category"], item["sticky"]
    if board is None or not isinstance(item["id"], str) or not isinstance(item["posted_on"], str):
        raise NoticeFetchError("relay notice board")
    article = item["id"].removeprefix(f"{board.key}-")
    # 주소는 여기서 다시 만든 것과 같아야 한다. 올려 둔 글자로 다른 주소를 만들 수 없다.
    if not _ARTICLE_NUMBER.fullmatch(article) or item["url"] != f"{board.url}?mode=view&articleNo={article}":
        raise NoticeFetchError("relay notice address")
    if not (isinstance(title, str) and isinstance(writer, str) and isinstance(sticky, bool)):
        raise NoticeFetchError("relay notice text")
    if category is not None and not isinstance(category, str):
        raise NoticeFetchError("relay notice text")
    texts = (title, writer) if category is None else (title, writer, category)
    if any(not value or value != _clean(value) for value in texts):
        raise NoticeFetchError("relay notice text")
    if len(title) > MAX_TITLE_CHARS or len(writer) > MAX_WRITER_CHARS or len(category or "") > MAX_CATEGORY_CHARS:
        raise NoticeFetchError("relay notice text")
    if board.only_categories is not None and category not in board.only_categories:
        raise NoticeFetchError("relay notice category")
    if not _DATE.fullmatch(item["posted_on"]):
        raise NoticeFetchError("relay notice date")

    return CampusNotice(
        id=item["id"], title=title, url=item["url"], board=board.key, category=category, writer=writer,
        posted_on=date.fromisoformat(item["posted_on"]), sticky=sticky,
    )


def parse_relay_list(text: str, boards: Sequence[Board] = BOARDS) -> RelayList:
    """올려 둔 목록(JSON 글자)을 확인해 공지로 바꾼다. 하나라도 맞지 않으면 통째로 버린다."""

    try:
        found = json.loads(text)
        if not isinstance(found, dict) or set(found) != _RELAY_KEYS:
            raise NoticeFetchError("relay list fields")
        # `True == 1`이라 종류까지 본다.
        if type(found["version"]) is not int or found["version"] != RELAY_VERSION:
            raise NoticeFetchError("relay list version")
        items = found["notices"]
        if not isinstance(found["fetched_at"], str) or not isinstance(items, list):
            raise NoticeFetchError("relay list fields")
        fetched_at = datetime.fromisoformat(found["fetched_at"])
        if fetched_at.tzinfo is None:
            raise NoticeFetchError("relay list time")
        if not 0 < len(items) <= MAX_NOTICES_PER_BOARD * len(boards):
            raise NoticeFetchError("relay list size")
        by_key = {board.key: board for board in boards}
        notices = tuple(_relay_notice(item, by_key) for item in items)
    except NoticeFetchError:
        raise
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        # JSON이 아니거나 날짜·모델 확인에서 걸린 경우다. 어느 것이든 "쓸 수 없는 목록"이다.
        raise NoticeFetchError(f"relay list unreadable ({type(error).__name__})") from None

    if len({notice.id for notice in notices}) != len(notices):
        raise NoticeFetchError("relay list duplicates")
    for board in boards:
        if sum(1 for notice in notices if notice.board == board.key) > MAX_NOTICES_PER_BOARD:
            raise NoticeFetchError("relay list size")

    return RelayList(fetched_at=fetched_at, notices=notices)


async def fetch_relay_text() -> str:
    """올려 둔 목록을 받아 글자로 돌려준다."""

    return await _fetch_text(RELAY_URL, "application/json, text/plain", MAX_RELAY_BYTES)


# ---------------------------------------------------------------------------
# 읽어 둔 목록
# ---------------------------------------------------------------------------

FRESH_SECONDS = 30 * 60
RETRY_SECONDS = 5 * 60
KEEP_SECONDS = 24 * 60 * 60

Fetch = Callable[[str], Awaitable[str]]
RelayFetch = Callable[[], Awaitable[str]]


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
    """게시판 목록을 읽어 두었다가 돌려준다. 서버 하나에 하나만 둔다.

    `relay`를 주면 대신 읽어 올려 둔 목록을 먼저 본다. 주지 않으면 학교 사이트만 읽는다
    (목록을 올리는 쪽이 이렇게 쓴다).
    """

    def __init__(
        self,
        fetch: Fetch | None = None,
        *,
        boards: Sequence[Board] = BOARDS,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        relay: RelayFetch | None = None,
    ) -> None:
        self._fetch = fetch or fetch_board_page
        self._boards = tuple(boards)
        self._clock = clock
        self._now = now
        self._shelves = {board.key: _Shelf() for board in self._boards}
        self._lock: asyncio.Lock | None = None
        self._relay = relay
        self._relayed: RelayList | None = None
        self._relay_tried_at: float | None = None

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

    def _relay_due(self) -> bool:
        return self._relay_tried_at is None or self._clock() - self._relay_tried_at >= RELAY_FRESH_SECONDS

    async def _refresh_relay(self) -> None:
        """올려 둔 목록을 다시 받는다. 받지 못하거나 맞지 않으면 앞서 받은 목록을 그대로 둔다."""

        self._relay_tried_at = self._clock()
        try:
            found = parse_relay_list(await self._relay(), self._boards)
            if (found.fetched_at - self._now()).total_seconds() > MAX_CLOCK_SKEW_SECONDS:
                raise NoticeFetchError("relay list from the future")
        except Exception as error:  # noqa: BLE001 - 어느 오류든 "이번에는 못 받음"이다
            log.warning("올려 둔 공지 목록을 읽지 못했습니다 (%s)", type(error).__name__)
            return

        # 더 오래된 목록으로 되돌아가지 않는다.
        if self._relayed is None or found.fetched_at > self._relayed.fetched_at:
            self._relayed = found
            log.info("올려 둔 공지 목록을 받았습니다: 공지 %d건", len(found.notices))

    def _relay_age(self) -> float | None:
        """올려 둔 목록이 학교 사이트에서 읽힌 지 몇 초 지났는지. 목록이 없으면 `None`."""

        if self._relayed is None:
            return None

        return (self._now() - self._relayed.fetched_at).total_seconds()

    def _relay_snapshot(self, status: str) -> NoticeSnapshot:
        notices = sorted(self._relayed.notices, key=lambda notice: notice.posted_on, reverse=True)
        return NoticeSnapshot(status=status, fetched_at=self._relayed.fetched_at, notices=tuple(notices))

    async def read(self) -> NoticeSnapshot:
        """공지 목록을 돌려준다.

        대신 읽어 올려 둔 목록이 있고 두 시간 안에 읽은 것이면 그것을 돌려주고 학교 사이트에는 요청하지
        않는다. 아니면 학교 사이트를 직접 읽는다. 직접 읽은 것이 온전하지 않으면, 직접 읽어 둔 것과
        올려 둔 목록 중 더 나중에 읽은 쪽을 "이전 목록"으로 돌려준다.
        """

        if self._relay is None:
            return await self._read_boards()

        if self._relay_due():
            if self._lock is None:
                self._lock = asyncio.Lock()
            async with self._lock:
                if self._relay_due():
                    await self._refresh_relay()

        age = self._relay_age()
        if age is not None and age < RELAY_OK_SECONDS:
            return self._relay_snapshot("ok")

        return self._newer(await self._read_boards())

    def cached(self) -> NoticeSnapshot:
        """지금 가지고 있는 목록을 돌려준다. 어디에도 요청하지 않는다.

        `read`가 늦을 때 기다리지 않고 쓸 목록이다(공지 찾아 주기). 고르는 기준은 `read`와 같다.
        """

        age = self._relay_age()
        if age is not None and age < RELAY_OK_SECONDS:
            return self._relay_snapshot("ok")

        return self._newer(self._snapshot())

    def _newer(self, direct: NoticeSnapshot) -> NoticeSnapshot:
        """직접 읽은 목록이 온전하지 않으면, 그것과 올려 둔 목록 중 더 나중에 읽은 쪽을 돌려준다."""

        age = self._relay_age()
        if direct.status == "ok" or age is None or age >= KEEP_SECONDS:
            return direct
        if direct.fetched_at is not None and direct.fetched_at >= self._relayed.fetched_at:
            return direct

        return self._relay_snapshot("stale")

    async def _read_boards(self) -> NoticeSnapshot:
        """학교 사이트에서 직접 읽은 목록을 돌려준다. 다시 읽을 때가 된 게시판이 있으면 먼저 읽는다.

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


_FEED = NoticeFeed(relay=fetch_relay_text)


async def get_notice_feed() -> NoticeFeed:
    """공지 목록을 건네는 공급 함수. 테스트는 이 자리에 가짜 전송을 쓰는 목록을 끼워 넣는다."""

    return _FEED

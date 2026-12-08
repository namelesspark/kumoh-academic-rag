"""학교 공지를 건물에 붙이는 주소(GET /api/v1/campus-map/notices)를 확인하는 테스트.

여기서는 다섯 가지를 본다.

- 게시판 목록 쪽(HTML)에서 제목·분류·작성 부서·등록일·글 번호만 꺼내고, 이상한 줄은 버린다.
- 공지 주소는 게시판 주소에 숫자 글 번호만 붙여 만든다. 목록에 적힌 링크를 그대로 쓰지 않는다.
- 올린 부서의 자리를 확인해 둔 공지만 건물에 붙고, 나머지는 `unpinned`로 나간다.
- 학교 사이트는 30분에 게시판마다 한 번만 읽고, 실패하면 5분 동안 다시 시도하지 않는다.
  실패했을 때는 그전에 읽어 둔 목록을 "stale"로, 없으면 "unavailable"로 돌려준다.
- 테스트는 학교 사이트에 요청을 보내지 않는다. 전송 자리에 가짜 함수를 끼운다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_campus_notices.py -v

"가상"이 붙은 제목·부서·건물은 모두 지어낸 것이다. 실제 공지 문구는 테스트에 넣지 않는다.
"""

import logging
import pathlib
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

# import 경로를 잡는다. 저장소 루트에서 실행해도 아래 import들이 되게 한다.
TESTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from pydantic import ValidationError

from asgi_harness import call_app
from app.main import app
from app.schemas.campus_guide import GuideSource
from app.schemas.campus_notices import (
    CampusNotice,
    CampusNoticePin,
    CampusNoticesResponse,
    NoticeBoard,
    NoticeOffice,
)
from app.services.campus_map import MAP_BUILDING_NAMES, get_map_building_names
from app.services.campus_notices import (
    BOARDS,
    FRESH_SECONDS,
    KEEP_SECONDS,
    MAX_NOTICES_PER_BOARD,
    OFFICE_RULES,
    RETRY_SECONDS,
    USER_AGENT,
    Board,
    NoticeFeed,
    OfficeRule,
    get_notice_feed,
    office_for,
    parse_board,
    pin_notices,
)


NOTICES = "/api/v1/campus-map/notices"
BOARD = Board("moon", "가상 달 기지 소식", "https://www.kumoh.ac.kr/ko/moon_board.do")
START = datetime(2099, 1, 1, 3, 0, tzinfo=timezone.utc)
FICTIONAL_SOURCE = GuideSource(
    title="가상 달 기지 부서 안내", url="https://example.invalid/moon-base/offices", checked_on=date(2099, 1, 1)
)


def row(article, title, writer="가상 교무과", posted="2099-01-01", category="[가상분류]", sticky=False, href=None):
    """학교 게시판 목록 표의 한 줄과 같은 모양의 HTML. 값은 모두 지어낸 것이다."""

    link = href if href is not None else f"?mode=view&amp;articleNo={article}&amp;article.offset=0&amp;articleLimit=10"
    return f"""
<tr class="{'notice ' if sticky else ''}">
  <td class="number">{'' if sticky else article}</td>
  <td class="category">
    {category}
  </td>
  <td class="title left">
    <a href="{link}" rel="tooltip" title="{title}">
      <span class="title-wrapper"><span class="mobile-icon-notice">공지</span> 화면에만 보이는 글자 </span>
      <span class="mobile-info"><span>모바일 작성자</span><span>모바일 날짜</span></span>
    </a>
  </td>
  <td class="file"></td>
  <td class="writer">
    {writer}
  </td>
  <td class="date">{posted}</td>
  <td class="hit">123</td>
</tr>"""


def page(*rows):
    """게시판 목록 쪽 전체. 주석 처리된 옛 표와 표 밖의 글자가 섞여 있다."""

    return f"""<!doctype html><html><head><title>가상 게시판</title></head><body>
<p>표 밖의 글자 <a href="?mode=view&amp;articleNo=999" title="표 밖 링크">표 밖 링크</a></p>
<!-- <table><tbody><tr><td class="title"><a href="?articleNo=998" title="주석 속 공지">x</a></td></tr></tbody></table> -->
<table><caption class="hide">가상 게시판</caption>
<thead><tr><th scope="col" class="title">제목</th><th scope="col" class="writer">작성자</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></body></html>"""


def notice(article, title="가상 공지", writer="가상 교무과", board="moon", category="가상분류",
           posted=date(2099, 1, 1), sticky=False):
    return CampusNotice(
        id=f"{board}-{article}", title=title, url=f"https://www.kumoh.ac.kr/ko/moon_board.do?mode=view&articleNo={article}",
        board=board, category=category, writer=writer, posted_on=posted, sticky=sticky,
    )


def office(label="가상 관제실", room="가상 분화구관 1층"):
    return NoticeOffice(label=label, room=room, sources=[FICTIONAL_SOURCE])


SERVICE_LOG = logging.getLogger("app.services.campus_notices")


def setUpModule():
    """읽기 실패를 일부러 만드는 테스트가 많다. 그 경고가 테스트 출력에 섞이지 않게 꺼 둔다."""

    SERVICE_LOG.disabled = True


def tearDownModule():
    SERVICE_LOG.disabled = False


def run(coro):
    """대기 없이 끝나는 코루틴을 한 번에 돌린다. 중간에 멈추면 실패다(asgi_harness와 같은 방식)."""

    try:
        coro.send(None)
    except StopIteration as done:
        return done.value
    coro.close()
    raise AssertionError("가짜 전송을 쓰는 읽기는 대기 없이 끝나야 한다")


class FakeSite:
    """학교 사이트 자리에 끼우는 가짜. 주소별로 돌려줄 쪽을 정해 두고, 받은 요청을 적어 둔다."""

    def __init__(self, pages):
        self.pages = dict(pages)
        self.requests = []

    async def fetch(self, url):
        self.requests.append(url)
        answer = self.pages[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


class Clock:
    """손으로 돌리는 시계."""

    def __init__(self):
        self.seconds = 1000.0

    def __call__(self):
        return self.seconds

    def now(self):
        return START + timedelta(seconds=self.seconds - 1000.0)

    def advance(self, seconds):
        self.seconds += seconds


class ParseBoardTest(unittest.TestCase):
    def test_rows_become_notices_with_the_text_the_board_shows(self):
        html = page(
            row(101, "가상 수강신청 안내 &amp; 유의사항", sticky=True, category="[가상수업]"),
            row(102, "가상 &lt;b&gt;굵은&lt;/b&gt; 제목", writer="가상 학생과", posted="2098-12-31", category=""),
        )

        notices = parse_board(html, BOARD)

        self.assertEqual(
            [found.model_dump(mode="json") for found in notices],
            [
                {
                    "id": "moon-101", "title": "가상 수강신청 안내 & 유의사항",
                    "url": "https://www.kumoh.ac.kr/ko/moon_board.do?mode=view&articleNo=101",
                    "board": "moon", "category": "가상수업", "writer": "가상 교무과",
                    "posted_on": "2099-01-01", "sticky": True, "office": None,
                },
                {
                    # 제목 속 꺾쇠는 글자로 남는다. 태그가 되지 않는다.
                    "id": "moon-102", "title": "가상 <b>굵은</b> 제목",
                    "url": "https://www.kumoh.ac.kr/ko/moon_board.do?mode=view&articleNo=102",
                    "board": "moon", "category": None, "writer": "가상 학생과",
                    "posted_on": "2098-12-31", "sticky": False, "office": None,
                },
            ],
        )

    def test_title_comes_from_the_link_title_not_from_the_text_inside_the_link(self):
        (found,) = parse_board(page(row(7, "가상 제목")), BOARD)

        self.assertEqual(found.title, "가상 제목")
        self.assertNotIn("화면에만", found.title)
        self.assertEqual(found.writer, "가상 교무과")

    def test_address_is_built_from_the_board_address_and_the_digits_only(self):
        """목록의 링크가 다른 사이트를 가리켜도, 나가는 주소는 게시판 주소 + 글 번호다."""

        html = page(row(0, "가상 바깥 링크", href="https://example.invalid/steal?articleNo=55&amp;next=//example.invalid"))

        (found,) = parse_board(html, BOARD)

        self.assertEqual(found.url, "https://www.kumoh.ac.kr/ko/moon_board.do?mode=view&articleNo=55")
        self.assertEqual(found.id, "moon-55")

    def test_odd_rows_are_dropped_not_repaired(self):
        cases = {
            "글 번호 없음": row(0, "가상 공지", href="?mode=view"),
            "글 번호가 숫자가 아님": row(0, "가상 공지", href="?articleNo=12abc"),
            "글 번호에 주소가 섞임": row(0, "가상 공지", href="?articleNo=1%26mode%3Ddownload"),
            "제목 없음": row(1, ""),
            "제목이 공백뿐": row(1, "   "),
            "작성 부서 없음": row(1, "가상 공지", writer=""),
            "날짜 모양이 다름": row(1, "가상 공지", posted="2099.01.01"),
            "없는 날짜": row(1, "가상 공지", posted="2099-02-30"),
            "제목이 너무 김": row(1, "가" * 301),
            "작성 부서가 너무 김": row(1, "가상 공지", writer="가" * 61),
        }
        for name, bad in cases.items():
            with self.subTest(name):
                found = parse_board(page(bad, row(2, "가상 멀쩡한 공지")), BOARD)
                self.assertEqual([each.id for each in found], ["moon-2"])

    def test_duplicates_comments_and_text_outside_the_table_are_ignored(self):
        html = page(row(5, "가상 첫 공지"), row(5, "가상 같은 번호"), row(6, "가상 둘째 공지"))

        found = parse_board(html, BOARD)

        self.assertEqual([(each.id, each.title) for each in found], [("moon-5", "가상 첫 공지"), ("moon-6", "가상 둘째 공지")])

    def test_control_characters_and_runs_of_spaces_are_flattened(self):
        (found,) = parse_board(page(row(9, "가상\x00 제목​  두 칸", writer="가상\n\t교무과")), BOARD)

        self.assertEqual(found.title, "가상 제목 두 칸")
        self.assertEqual(found.writer, "가상 교무과")

    def test_a_page_that_is_not_a_board_gives_nothing(self):
        for text in ("", "- 가상 차단 안내 (CODE-WF)<br><br>", "<html><body><p>점검 중</p></body></html>", "<table><tbody><tr>"):
            with self.subTest(text[:12]):
                self.assertEqual(parse_board(text, BOARD), [])


class OfficeRuleTest(unittest.TestCase):
    RULES = (
        OfficeRule(building="가상 온실", office=office("가상 상담소", "가상 온실 2층"), title_prefix="[가상 상담소]"),
        OfficeRule(building="가상 분화구관", office=office(), writer="가상 교무과", board="moon"),
        OfficeRule(building="가상 분화구관", office=office("가상 장학팀", "가상 분화구관 3층"),
                   writer="가상 학생과", board="moon", category="가상장학"),
        OfficeRule(building="지도에 없는 건물", office=office("가상 창고", "가상 창고"), writer="가상 창고지기"),
    )
    BUILDINGS = frozenset({"가상 분화구관", "가상 온실"})

    def test_only_exact_text_matches(self):
        cases = [
            (notice(1), "가상 관제실"),
            (notice(2, writer="가상 교무과 "), None),            # 끝에 공백
            (notice(3, writer="가상 교무과장"), None),           # 이름이 이어짐
            (notice(4, board="mars"), None),                     # 다른 게시판
            (notice(5, writer="가상 학생과", category="가상장학"), "가상 장학팀"),
            (notice(6, writer="가상 학생과", category="가상장학금"), None),
            (notice(7, writer="가상 학생과", category=None), None),
            (notice(8, title="[가상 상담소] 가상 검사 안내", writer="가상 학생과"), "가상 상담소"),
            (notice(9, title="가상 검사 안내 [가상 상담소]", writer="가상 학생과"), None),   # 첫머리가 아님
            (notice(10, title="[가상 상담소] 가상 안내"), "가상 상담소"),                  # 제목 규칙이 먼저다
        ]
        for each, expected in cases:
            with self.subTest(each.id):
                rule = office_for(each, self.RULES)
                self.assertEqual(rule.office.label if rule else None, expected)

    def test_notices_are_grouped_by_building_and_the_rest_stay_off_the_map(self):
        notices = [
            notice(1, title="[가상 상담소] 가상 검사 안내", writer="가상 학생과"),
            notice(2),
            notice(3, writer="가상 모르는 부서"),
            notice(4, writer="가상 학생과", category="가상장학"),
            notice(5, writer="가상 창고지기"),
        ]

        pins, unpinned = pin_notices(notices, self.BUILDINGS, self.RULES)

        # 공지가 많은 건물이 먼저고, 묶음 안은 받은 순서다.
        self.assertEqual([(pin.building, [each.id for each in pin.notices]) for pin in pins],
                         [("가상 분화구관", ["moon-2", "moon-4"]), ("가상 온실", ["moon-1"])])
        self.assertEqual([each.office.label for each in pins[0].notices], ["가상 관제실", "가상 장학팀"])
        self.assertEqual(pins[1].notices[0].office.room, "가상 온실 2층")
        # 모르는 부서와, 규칙은 있지만 지도에 없는 건물의 공지는 붙지 않는다.
        self.assertEqual([each.id for each in unpinned], ["moon-3", "moon-5"])
        self.assertTrue(all(each.office is None for each in unpinned))

    def test_a_rule_must_name_a_writer_or_a_title_prefix(self):
        with self.assertRaises(ValueError):
            OfficeRule(building="가상 온실", office=office(), board="moon", category="가상분류")

    def test_real_rules_point_at_map_buildings_and_carry_checked_sources(self):
        self.assertTrue(OFFICE_RULES)
        board_keys = {board.key for board in BOARDS}
        for rule in OFFICE_RULES:
            with self.subTest(rule.office.label):
                self.assertIn(rule.building, MAP_BUILDING_NAMES)
                self.assertTrue(rule.board is None or rule.board in board_keys)
                self.assertTrue(rule.office.sources)
                for source in rule.office.sources:
                    self.assertTrue(source.title.strip())
                    self.assertTrue(source.url.startswith("https://"))
                    self.assertIn(".kumoh.ac.kr/", source.url)
                    self.assertIsInstance(source.checked_on, date)
        # 팀이 두 건물에 나뉜 학생과는 부서 이름만으로 붙이지 않는다.
        self.assertIsNone(office_for(notice(1, writer="학생과", board="general", category="대학본부")))
        self.assertEqual(office_for(notice(2, writer="학생과", board="academic", category="장학")).office.room, "본관 101호")
        # 교무과는 학사안내 게시판에서만 학사관리팀 자리에 붙는다.
        self.assertEqual(office_for(notice(3, writer="교무과", board="academic")).office.room, "본관 303호")
        self.assertIsNone(office_for(notice(4, writer="교무과", board="general")))
        # 자리를 확인하지 못한 부서는 붙지 않는다.
        for writer in ("총무과", "취업지원본부", "AX교수학습센터", "평생교육원"):
            self.assertIsNone(office_for(notice(5, writer=writer, board="general")), writer)


class NoticeFeedTest(unittest.TestCase):
    FIRST = Board("first", "가상 첫 게시판", "https://www.kumoh.ac.kr/ko/first.do")
    SECOND = Board("second", "가상 둘째 게시판", "https://www.kumoh.ac.kr/ko/second.do",
                   only_categories=frozenset({"가상교내"}))

    def feed(self, pages):
        self.clock = Clock()
        self.site = FakeSite(pages)
        return NoticeFeed(self.site.fetch, boards=(self.FIRST, self.SECOND), clock=self.clock, now=self.clock.now)

    def pages(self):
        return {
            self.FIRST.url: page(row(1, "가상 오래된 공지", posted="2098-12-01", sticky=True), row(2, "가상 새 공지", posted="2099-01-03")),
            self.SECOND.url: page(
                row(3, "가상 교내 행사", posted="2099-01-02", category="[가상교내]"),
                row(4, "가상 교외 행사", posted="2099-01-05", category="[가상교외]"),
            ),
        }

    def test_first_read_asks_each_board_once_and_sorts_newest_first(self):
        feed = self.feed(self.pages())

        snapshot = run(feed.read())

        self.assertEqual(self.site.requests, [self.FIRST.url, self.SECOND.url])
        self.assertEqual(snapshot.status, "ok")
        self.assertEqual(snapshot.fetched_at, START)
        # 둘째 게시판은 정해 둔 분류만 쓴다. 새 공지가 먼저다.
        self.assertEqual([each.id for each in snapshot.notices], ["first-2", "second-3", "first-1"])

    def test_boards_are_read_again_only_after_thirty_minutes(self):
        feed = self.feed(self.pages())
        run(feed.read())

        for _ in range(50):
            self.clock.advance((FRESH_SECONDS - 1) / 50)
            run(feed.read())
        self.assertEqual(len(self.site.requests), 2)

        self.clock.advance(2)
        snapshot = run(feed.read())
        self.assertEqual(len(self.site.requests), 4)
        self.assertEqual(snapshot.status, "ok")
        self.assertEqual(snapshot.fetched_at, START + timedelta(seconds=FRESH_SECONDS + 1))

    def test_when_the_site_cannot_be_reached_nothing_is_served_and_it_waits_before_retrying(self):
        feed = self.feed({self.FIRST.url: ConnectionError("가상 연결 실패"), self.SECOND.url: page(row(3, "가상", category="[가상교내]"))})

        snapshot = run(feed.read())

        self.assertEqual((snapshot.status, snapshot.fetched_at, snapshot.notices), ("unavailable", None, ()))
        # 첫 게시판이 실패하면 이번에는 둘째 게시판을 읽지 않는다.
        self.assertEqual(self.site.requests, [self.FIRST.url])

        self.clock.advance(RETRY_SECONDS - 1)
        run(feed.read())
        self.assertEqual(len(self.site.requests), 1)

        self.clock.advance(2)
        self.site.pages[self.FIRST.url] = page(row(1, "가상 돌아온 공지"))
        snapshot = run(feed.read())
        self.assertEqual(self.site.requests, [self.FIRST.url, self.FIRST.url, self.SECOND.url])
        self.assertEqual(snapshot.status, "ok")
        self.assertEqual([each.id for each in snapshot.notices], ["first-1", "second-3"])

    def test_after_a_failure_the_earlier_list_is_served_as_stale_until_a_day_passes(self):
        feed = self.feed(self.pages())
        run(feed.read())
        self.clock.advance(FRESH_SECONDS + 1)
        self.site.pages[self.FIRST.url] = TimeoutError("가상 시간 초과")

        snapshot = run(feed.read())

        self.assertEqual(snapshot.status, "stale")
        self.assertEqual(snapshot.fetched_at, START)
        self.assertEqual([each.id for each in snapshot.notices], ["first-2", "second-3", "first-1"])

        self.clock.advance(KEEP_SECONDS)
        snapshot = run(feed.read())
        self.assertEqual((snapshot.status, snapshot.fetched_at, snapshot.notices), ("unavailable", None, ()))

    def test_one_board_failing_keeps_the_other_boards_fresh_copy_and_says_stale(self):
        feed = self.feed(self.pages())
        run(feed.read())
        self.clock.advance(FRESH_SECONDS + 1)
        self.site.pages[self.SECOND.url] = page()   # 줄이 하나도 없는 쪽(차단 안내, 바뀐 화면)

        snapshot = run(feed.read())

        self.assertEqual(snapshot.status, "stale")
        # 읽은 시각은 가장 오래된 게시판의 것이다.
        self.assertEqual(snapshot.fetched_at, START)
        self.assertEqual([each.id for each in snapshot.notices], ["first-2", "second-3", "first-1"])

    def test_a_failure_is_logged_with_the_board_and_the_kind_of_error_only(self):
        """기록에는 게시판 이름표와 오류 종류만 남긴다. 오류 문구나 받은 쪽의 내용은 적지 않는다."""

        SERVICE_LOG.disabled = False
        self.addCleanup(setattr, SERVICE_LOG, "disabled", True)
        feed = self.feed({self.FIRST.url: ConnectionError("가상 오류 문구 https://example.invalid/secret"),
                          self.SECOND.url: page()})

        with self.assertLogs(SERVICE_LOG, level="WARNING") as logs:
            run(feed.read())

        self.assertEqual(len(logs.output), 1)
        self.assertIn("first", logs.output[0])
        self.assertIn("ConnectionError", logs.output[0])
        self.assertNotIn("example.invalid", logs.output[0])
        self.assertNotIn("가상 오류 문구", logs.output[0])

    def test_each_board_is_capped(self):
        many = page(*(row(number, f"가상 공지 {number}") for number in range(1, MAX_NOTICES_PER_BOARD + 6)))
        feed = self.feed({self.FIRST.url: many, self.SECOND.url: page(row(900, "가상", category="[가상교내]"))})

        snapshot = run(feed.read())

        self.assertEqual(sum(each.board == "first" for each in snapshot.notices), MAX_NOTICES_PER_BOARD)

    def test_real_boards_are_official_list_pages_and_the_server_names_itself(self):
        self.assertEqual([board.title for board in BOARDS], ["학사안내", "행사안내", "일반소식"])
        for board in BOARDS:
            self.assertRegex(board.url, r"^https://www\.kumoh\.ac\.kr/ko/sub06_01_01_0[123]\.do$")
        self.assertEqual(BOARDS[1].only_categories, frozenset({"교내행사"}))
        # 브라우저인 척하지 않고, 어디서 온 요청인지 밝힌다.
        self.assertNotIn("Mozilla", USER_AGENT)
        self.assertIn("https://github.com/namelesspark/kumoh-academic-rag", USER_AGENT)


class CampusNoticesEndpointTest(unittest.TestCase):
    def use(self, pages, buildings=("본관", "학생회관")):
        clock = Clock()
        site = FakeSite(pages)
        feed = NoticeFeed(site.fetch, clock=clock, now=clock.now)

        async def provide_feed():
            return feed

        async def provide_buildings():
            return frozenset(buildings)

        app.dependency_overrides[get_notice_feed] = provide_feed
        app.dependency_overrides[get_map_building_names] = provide_buildings
        self.addCleanup(app.dependency_overrides.pop, get_notice_feed, None)
        self.addCleanup(app.dependency_overrides.pop, get_map_building_names, None)
        return site

    def real_pages(self):
        """실제 게시판 주소에, 실제 부서 이름과 지어낸 제목을 넣은 쪽."""

        academic, event, general = (board.url for board in BOARDS)
        return {
            academic: page(
                row(11, "가상 수강신청 안내", writer="교무과", posted="2099-01-04", category="[수업]", sticky=True),
                row(12, "가상 장학생 선발 안내", writer="학생과", posted="2099-01-03", category="[장학]"),
                row(13, "가상 대학원 안내", writer="대학원학사지원실", posted="2099-01-02", category="[대학원]"),
            ),
            event: page(
                row(21, "[학생상담센터] 가상 심리검사 안내", writer="학생과", posted="2099-01-05", category="[교내행사]"),
                row(22, "가상 다른 기관 행사", writer="총무과", posted="2099-01-06", category="[교외행사]"),
            ),
            general: page(row(31, "가상 공사 안내", writer="시설안전과", posted="2099-01-01", category="[대학본부]")),
        }

    def test_notices_come_back_under_the_building_of_the_office_that_posted_them(self):
        site = self.use(self.real_pages())

        resp = call_app(app, "GET", NOTICES)

        self.assertEqual(resp.status, 200)
        self.assertTrue(resp.headers.get("content-type", "").startswith("application/json"))
        body = resp.json()
        self.assertEqual(set(body), {"status", "fetched_at", "boards", "pins", "unpinned"})
        self.assertEqual(body["status"], "ok")
        self.assertEqual(datetime.fromisoformat(body["fetched_at"]), START)
        self.assertEqual(body["boards"], [{"key": board.key, "title": board.title, "url": board.url} for board in BOARDS])
        self.assertEqual(site.requests, [board.url for board in BOARDS])
        self.assertEqual(
            [(pin["building"], [(each["id"], each["office"]["label"], each["office"]["room"]) for each in pin["notices"]])
             for pin in body["pins"]],
            [
                ("본관", [("academic-11", "교무처 학사관리팀", "본관 303호"),
                          ("academic-12", "학생처 학생지원팀", "본관 101호"),
                          ("general-31", "사무국 시설안전과", "본관 403호")]),
                ("학생회관", [("event-21", "학생상담센터", "학생회관 202호")]),
            ],
        )
        first = body["pins"][0]["notices"][0]
        self.assertEqual(
            {key: first[key] for key in ("title", "url", "board", "category", "writer", "posted_on", "sticky")},
            {"title": "가상 수강신청 안내", "url": f"{BOARDS[0].url}?mode=view&articleNo=11", "board": "academic",
             "category": "수업", "writer": "교무과", "posted_on": "2099-01-04", "sticky": True},
        )
        for pin in body["pins"]:
            for each in pin["notices"]:
                for source in each["office"]["sources"]:
                    self.assertTrue(source["url"].startswith("https://"))
                    self.assertRegex(source["checked_on"], r"^\d{4}-\d{2}-\d{2}$")
        # 자리를 확인하지 못한 부서의 공지는 건물 없이 나간다. 교외행사는 아예 읽지 않는다.
        self.assertEqual([(each["id"], each["office"]) for each in body["unpinned"]], [("academic-13", None)])

    def test_a_rule_whose_building_is_not_on_the_map_does_not_pin(self):
        self.use(self.real_pages(), buildings=("학생회관",))

        body = call_app(app, "GET", NOTICES).json()

        self.assertEqual([pin["building"] for pin in body["pins"]], ["학생회관"])
        self.assertEqual([each["id"] for each in body["unpinned"]], ["academic-11", "academic-12", "academic-13", "general-31"])

    def test_when_the_site_cannot_be_reached_the_answer_is_still_200_and_empty(self):
        self.use({board.url: OSError("가상 연결 실패") for board in BOARDS})

        resp = call_app(app, "GET", NOTICES)

        self.assertEqual(resp.status, 200)
        self.assertEqual(
            resp.json(),
            {"status": "unavailable", "fetched_at": None, "pins": [], "unpinned": [],
             "boards": [{"key": board.key, "title": board.title, "url": board.url} for board in BOARDS]},
        )

    def test_only_get_is_allowed(self):
        self.use(self.real_pages())
        for method in ("POST", "PUT", "DELETE"):
            with self.subTest(method=method):
                self.assertEqual(call_app(app, method, NOTICES).status, 405)

    def test_the_places_address_does_not_carry_notices(self):
        """장소 안내 주소(`/campus-map`)의 모양은 그대로다. 공지는 이 주소로만 나간다."""

        self.use(self.real_pages())

        self.assertEqual(set(call_app(app, "GET", "/api/v1/campus-map").json()), {"pins", "unpinned"})


class CampusNoticesSchemaTest(unittest.TestCase):
    def test_a_pinned_notice_needs_an_office_and_an_unpinned_one_must_not_have_it(self):
        placed = notice(1).model_copy(update={"office": office()})
        board = NoticeBoard(key="moon", title="가상 게시판", url="https://www.kumoh.ac.kr/ko/moon_board.do")

        CampusNoticesResponse(status="ok", fetched_at=START, boards=[board],
                              pins=[CampusNoticePin(building="가상 분화구관", notices=[placed])], unpinned=[notice(2)])
        with self.assertRaises(ValidationError):
            CampusNoticePin(building="가상 분화구관", notices=[notice(1)])
        with self.assertRaises(ValidationError):
            CampusNoticePin(building="가상 분화구관", notices=[])
        with self.assertRaises(ValidationError):
            CampusNoticePin(building=" ", notices=[placed])
        with self.assertRaises(ValidationError):
            CampusNoticesResponse(status="ok", fetched_at=START, boards=[board], pins=[], unpinned=[placed])

    def test_addresses_must_be_official_and_fields_are_fixed(self):
        good = notice(1).model_dump()
        for url in ("https://example.invalid/notice", "http://www.kumoh.ac.kr/ko/a.do", "javascript:alert(1)",
                    "https://www.kumoh.ac.kr.example.invalid/", "https://www.kumoh.ac.kr/ko/a.do?x=1 2"):
            with self.subTest(url):
                with self.assertRaises(ValidationError):
                    CampusNotice(**{**good, "url": url})
                with self.assertRaises(ValidationError):
                    NoticeBoard(key="moon", title="가상 게시판", url=url)
        with self.assertRaises(ValidationError):
            CampusNotice(**{**good, "body": "가상 본문"})
        with self.assertRaises(ValidationError):
            CampusNotice(**{**good, "category": " "})
        with self.assertRaises(ValidationError):
            NoticeOffice(label="가상 관제실", room="가상 분화구관 1층", sources=[])

    def test_unavailable_means_empty_and_a_served_list_needs_its_time(self):
        with self.assertRaises(ValidationError):
            CampusNoticesResponse(status="unavailable", fetched_at=None, boards=[], pins=[], unpinned=[notice(1)])
        with self.assertRaises(ValidationError):
            CampusNoticesResponse(status="unavailable", fetched_at=START, boards=[], pins=[], unpinned=[])
        with self.assertRaises(ValidationError):
            CampusNoticesResponse(status="stale", fetched_at=None, boards=[], pins=[], unpinned=[notice(1)])
        with self.assertRaises(ValidationError):
            CampusNoticesResponse(status="fresh", fetched_at=START, boards=[], pins=[], unpinned=[])


if __name__ == "__main__":
    unittest.main()

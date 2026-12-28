"""식당 식단을 돌려주는 주소(GET /api/v1/campus-map/menus)를 확인하는 테스트.

여기서는 여섯 가지를 본다.

- 식단 쪽(HTML)에서 한 주의 날마다의 끼니를 꺼낸다. 해는 쪽에 적힌 주에서 읽고, 모양이 다르면 그 쪽을 쓰지 않는다.
- 칸에 적힌 줄을 음식과 음식이 아닌 말로 나눈다. 글을 보태거나 버리지 않는다.
- 학교 사이트에는 하나씩 차례로 묻고, 오류 답에는 한 번만 더 묻고, 닿지 않으면 멈춘다.
- 대신 읽어 올려 둔 식단(`notice-data` 브랜치의 파일)은 하나라도 맞지 않으면 통째로 버린다.
- 하루 안에 읽은 식단이 있으면 학교 사이트에 묻지 않는다. 하루가 넘은 식단은 그 주가 끝날 때까지 "stale"로 준다.
- 식단을 읽지 못해도 식당 여섯 곳과 학교 식단 쪽의 주소는 나간다. 음식 이름은 어느 언어에서나 한국어 그대로다.

테스트는 학교 사이트에도 GitHub에도 요청을 보내지 않는다. 전송 자리에 가짜 함수를 끼운다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_campus_menus.py -v

"가상"이 붙은 음식·식당은 모두 지어낸 것이다. 실제 식단과 학교 쪽의 HTML은 테스트에 넣지 않는다.
"""

import copy
import json
import logging
import pathlib
import re
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

TESTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from pydantic import ValidationError

from asgi_harness import call_app
from app.main import VALIDATION_ERROR_MESSAGE, app
from app.schemas.campus_guide import GuideSource
from app.schemas.campus_menus import CampusMenusResponse, Meal, MenuDay, MenuPlace, MenuWeek
from app.services import campus_menus as menus
from app.services.building_names import building_name, place_in_building
from app.services.campus_map import MAP_BUILDING_NAMES
from app.services.campus_notices import MAX_CLOCK_SKEW_SECONDS, NoticeFetchError
from test_campus_notices import START, Clock, run


MENUS = "/api/v1/campus-map/menus"
HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
# START(2099-01-01 12:00 KST, 목요일)가 든 주. 해가 바뀌는 주다.
MONDAY = date(2098, 12, 29)
NEXT_MONDAY = MONDAY + timedelta(days=7)
HOUR = 60 * 60


def cafeteria(place_id, name="가상 달식당"):
    return menus.Cafeteria(
        id=place_id, building="가상관", name=name, room="가상관 1층", hours="가상 중식 12:00~13:00",
        source=GuideSource(title=f"{name} 식단", url=f"https://www.kumoh.ac.kr/ko/{place_id}.do", checked_on=date(2099, 1, 1)),
    )


MOON, STAR, SUN = cafeteria("moon"), cafeteria("star", "가상 별식당"), cafeteria("sun", "가상 해식당")


# ---------------------------------------------------------------------------
# 학교 식단 쪽과 같은 모양의 HTML. 값은 모두 지어낸 것이다.
# ---------------------------------------------------------------------------

def cell(name="", *lines):
    items = "".join(f"\n\t<li>{line}</li>\n" for line in lines)
    return f'<td>\n <p>{name}</p>\n <ul class="s-dot">{items}</ul>\n</td>'


def heads(monday):
    days = [monday + timedelta(days=number) for number in range(7)]
    return [f"{menus.WEEKDAYS[day.weekday()]}({day:%m.%d})" for day in days]


def menu_page(monday, *rows, week=None, head=None, body=None):
    """식단 쪽 전체. 줄(`rows`)을 주지 않으면 식단이 등록되지 않은 주의 쪽이다(학교 쪽처럼 <tr>이 없다)."""

    shown = week if week is not None else f"{monday:%Y.%m.%d}\n ~\n {monday + timedelta(days=6):%Y.%m.%d}"
    if body is None:
        body = "".join(f"<tr>{''.join(row)}</tr>" for row in rows) or '<td colspan="7">등록된 메뉴가 없습니다.</td></tr>'
    columns = "".join(f'<th scope="col">\n {text}\n</th>' for text in (heads(monday) if head is None else head))
    return f"""<!doctype html><html><head><title>가상 식단</title>
<script>var old = "2000.01.03 ~ 2000.01.09"; document.write("<table><td>가상 스크립트 음식</td></table>");</script></head><body>
<form name="searchForm"><input type="text" value=""></form>
<table class="other"><thead><tr><th scope="col">가상 다른 표</th></tr></thead><tbody><tr><td>가상 표 음식</td></tr></tbody></table>
<div class="menu-tab-box"><div><a href="#" id="date_prev"></a><p>
 {shown}
</p><a href="#" id="date_next"></a></div></div>
<!-- <table><thead><tr><th>월(01.01)</th></tr></thead><tbody><tr><td><p>중식</p><ul><li>가상 주석 음식</li></ul></td></tr></tbody></table> -->
<p>*로 표시된 항목은 돈육이 포함된 메뉴입니다.</p>
<table class="smu-table tb-w150"><caption>식당 메뉴 표</caption><colgroup><col width="14%"></colgroup>
<thead><tr>{columns}</tr></thead>
<tbody>{body}</tbody></table>
<p>※ 식단은 사정에 따라 메뉴가 변경될 수 있습니다.</p></body></html>"""


def every_day(name, *lines):
    return [cell(name, *lines) for _ in range(7)]


def lunch_page(monday, *dishes):
    return menu_page(monday, every_day("중식", *(dishes or ("가상 달죽",))))


def in_cell(name, *lines):
    """월요일 칸에 그 줄들만 적힌 쪽을 읽어, 월요일의 끼니를 (이름, 말, 운영 안 함, 음식)으로 돌려준다."""

    # 화요일 칸은 채워 둔다. 표 전체가 비면 식단이 없는 주가 된다.
    row = [cell(name, *lines), cell("중식", "가상 달죽"), *[cell() for _ in range(5)]]
    _, days = menus.parse_menu_page(menu_page(MONDAY, row))
    return [(meal.name, meal.note, meal.closed, meal.items) for meal in days[0].meals]


def meal(*items, name="중식", note=None, closed=False):
    return Meal(name=name, note=note, closed=closed, items=list(items))


def week_menu(monday, *dishes, fetched_at=START, note=None):
    """한 주 내내 같은 중식. 음식을 주지 않으면 등록된 식단이 없는 주다."""

    days = tuple(MenuDay(date=monday + timedelta(days=number), meals=[meal(*dishes, note=note)]) for number in range(7) if dishes)
    return menus.WeekMenu(monday=monday, fetched_at=fetched_at, days=days)


def held(**weeks):
    """식당 id → 월요일 → 식단. `held(moon=[…])`처럼 쓴다."""

    return {place_id: {week.monday: week for week in found} for place_id, found in weeks.items()}


def relay_text(weeks):
    return json.dumps(menus.relay_payload(weeks), ensure_ascii=False)


class FakeSchool:
    """학교 식단 쪽 자리에 끼우는 가짜. 주소마다 돌려줄 쪽이나 오류를 차례로 두고, 받은 요청을 적어 둔다."""

    def __init__(self):
        self.answers = {}
        self.requests = []

    def put(self, place, monday, *answers):
        self.answers[menus.menu_address(place, monday)] = list(answers)

    async def fetch(self, url):
        self.requests.append(url)
        answers = self.answers[url]
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeRelay:
    """올려 둔 파일 자리에 끼우는 가짜."""

    def __init__(self, answer):
        self.answer = answer
        self.asked = 0

    async def fetch(self):
        self.asked += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


SERVICE_LOG = logging.getLogger("app.services.campus_menus")


def setUpModule():
    """읽기 실패를 일부러 만드는 테스트가 많다. 그 경고가 테스트 출력에 섞이지 않게 꺼 둔다."""

    SERVICE_LOG.disabled = True


def tearDownModule():
    SERVICE_LOG.disabled = False


class MenuPageTest(unittest.TestCase):
    def test_each_column_becomes_the_day_named_in_its_head_and_rows_keep_their_order(self):
        lunches = [cell("중식", f"가상 점심 {number}") for number in range(7)]
        dinners = [cell("석식", f"가상 저녁 {number}") for number in range(7)]

        monday, days = menus.parse_menu_page(menu_page(MONDAY, lunches, dinners))

        self.assertEqual(monday, MONDAY)
        # 해가 바뀌는 주다. 머리글에는 해가 없으므로 쪽에 적힌 주에서 읽는다.
        self.assertEqual([day.date.isoformat() for day in days], [
            "2098-12-29", "2098-12-30", "2098-12-31", "2099-01-01", "2099-01-02", "2099-01-03", "2099-01-04"])
        for number, day in enumerate(days):
            self.assertEqual([(found.name, found.items) for found in day.meals],
                             [("중식", [f"가상 점심 {number}"]), ("석식", [f"가상 저녁 {number}"])])

    def test_blank_cells_leave_the_day_without_that_meal(self):
        row = [cell("중식", "가상 달죽"), cell("중식"), cell(), "<td></td>", cell("중식", " ", "______"), cell(), cell()]

        _, days = menus.parse_menu_page(menu_page(MONDAY, row))

        self.assertEqual([len(day.meals) for day in days], [1, 0, 0, 0, 0, 0, 0])

    def test_a_week_without_a_registered_menu_has_no_days(self):
        self.assertEqual(menus.parse_menu_page(menu_page(MONDAY)), (MONDAY, ()))
        # 표는 있는데 칸이 모두 빈 주도 같다.
        self.assertEqual(menus.parse_menu_page(menu_page(MONDAY, [cell() for _ in range(7)])), (MONDAY, ()))

    def test_scripts_comments_and_other_tables_are_not_read(self):
        _, days = menus.parse_menu_page(lunch_page(MONDAY, "가상 달죽"))

        self.assertEqual({item for day in days for found in day.meals for item in found.items}, {"가상 달죽"})

    def test_every_word_in_a_cell_is_kept(self):
        # 목록 밖의 글, 줄바꿈, 강조 태그, 닫지 않은 태그가 섞여도 글이 사라지거나 두 음식이 한 줄로 붙지 않는다.
        odd = "<td><p>중식<ul><li><b>가상</b> 달죽<br>가상 별김치<li>가상 해국 &amp; 밥</ul>가상 덧붙인 글<p>가상 끝 글</p></td>"

        _, days = menus.parse_menu_page(menu_page(MONDAY, [odd, *[cell() for _ in range(6)]]))

        self.assertEqual([found.model_dump() for found in days[0].meals], [{
            "name": "중식", "note": None, "closed": False,
            "items": ["가상 달죽", "가상 별김치", "가상 해국 & 밥", "가상 덧붙인 글", "가상 끝 글"],
        }])

    def test_only_the_first_paragraph_before_the_list_is_the_name(self):
        two = "<td><p>중식</p><p>11:00~13:30</p><ul><li>가상 달죽</li></ul></td>"

        _, days = menus.parse_menu_page(menu_page(MONDAY, [two, *[cell() for _ in range(6)]]))

        self.assertEqual([(found.name, found.note, found.items) for found in days[0].meals], [("중식", "11:00~13:30", ["가상 달죽"])])

    def test_a_page_of_another_shape_is_refused(self):
        lunch = every_day("중식", "가상 달죽")
        monday_text = f"{MONDAY:%Y.%m.%d} ~ {MONDAY + timedelta(days=6):%Y.%m.%d}"
        refused = {
            "표가 없음": "<html><body>가상 점검 안내</body></html>",
            "빈 글": "",
            "칸이 여섯": menu_page(MONDAY, lunch[:6]),
            "칸이 여덟": menu_page(MONDAY, [*lunch, cell("중식", "가상 달죽")]),
            "두 날을 묶은 칸": menu_page(MONDAY, [*lunch[:6], '<td colspan="2"><p>중식</p></td>']),
            "여섯 칸과 두 칸짜리 하나": menu_page(MONDAY, [*lunch[:5], lunch[0].replace("<td>", '<td colspan="2">')]),
            "모르는 알림 줄": menu_page(MONDAY, body='<tr><td colspan="7">가상 알림</td></tr>'),
            "줄이 없는 표": menu_page(MONDAY, body=" "),
            "머리글이 여섯": menu_page(MONDAY, lunch, head=heads(MONDAY)[:6]),
            "머리글이 다른 주": menu_page(MONDAY, lunch, head=heads(NEXT_MONDAY)),
            "요일이 어긋난 머리글": menu_page(MONDAY, lunch, head=[heads(MONDAY)[0].replace("월", "화"), *heads(MONDAY)[1:]]),
            "일요일에 시작하는 주": menu_page(MONDAY - timedelta(days=1), lunch),
            "주가 적히지 않음": menu_page(MONDAY, lunch, week="가상 이번 주"),
            "끝나는 날이 다른 주": menu_page(MONDAY, lunch, week=monday_text.replace("01.04", "01.05")),
            "해가 다른 주": menu_page(MONDAY, lunch, week=monday_text.replace("2098", "2097").replace("2099", "2098")),
            "없는 날짜": menu_page(MONDAY, lunch, week="2098.13.45 ~ 2099.01.04"),
            "식단표가 둘": menu_page(MONDAY, lunch) + menu_page(MONDAY, lunch),
            "이름 없는 끼니": menu_page(MONDAY, [cell("", "가상 달죽"), *lunch[1:]]),
            # 목록 안의 <p>는 음식이지 끼니 이름이 아니다.
            "이름 대신 음식이 먼저": menu_page(MONDAY, [cell("", "<p>가상 달죽</p>", "가상 별김치"), *lunch[1:]]),
            "너무 긴 줄": menu_page(MONDAY, [cell("중식", "가" * (menus.MAX_LINE_CHARS + 1)), *lunch[1:]]),
            "너무 많은 줄": menu_page(MONDAY, [cell("중식", *["가상"] * (menus.MAX_LINES_PER_CELL + 1)), *lunch[1:]]),
            "너무 많은 끼니": menu_page(MONDAY, *[lunch] * (menus.MAX_MEALS_PER_DAY + 1)),
        }
        for reason, page in refused.items():
            with self.subTest(reason=reason):
                with self.assertRaises(menus.MenuFetchError) as caught:
                    menus.parse_menu_page(page)
                # 기록에 남는 까닭에는 쪽의 글이 섞이지 않는다.
                self.assertIsNone(HANGUL.search(str(caught.exception)))


class MenuLineTest(unittest.TestCase):
    """칸의 줄을 음식과 말로 나누기. 줄의 꼴은 2026-12-27에 본 학교 식단표를 따랐고 음식은 지어낸 것이다."""

    def test_times_prices_and_titles_become_the_note_and_the_rest_are_dishes(self):
        cases = (
            (["가상 달죽", "가상 별김치"], None, ["가상 달죽", "가상 별김치"]),
            (["[정식: 6000원]", "11:00~13:30", "가상 달죽"], "정식 6,000원 · 11:00~13:30", ["가상 달죽"]),
            (["[배식시간12:00~13:00]", "가상 달죽"], "배식시간 12:00~13:00", ["가상 달죽"]),
            (["동계방학중식", "[12:00 - 13:00]", "가상 달죽"], "동계방학중식 · 12:00~13:00", ["가상 달죽"]),
            (["중식시간 : 12:00∼13:00", "가상 달죽"], "중식시간 : 12:00~13:00", ["가상 달죽"]),
            (["6,500 원", "가상 달죽"], "6,500원", ["가상 달죽"]),
            (["11:00~11:40", ":일품식당운영", "11:40~13:30", ":정찬식당운영", "__________", "[가상 특식 500식 한정]", "*가상 달죽"],
             "11:00~11:40 일품식당 운영 · 11:40~13:30 정찬식당 운영 · 가상 특식 500식 한정", ["*가상 달죽"]),
            # 음식 뒤에 온 말은 뒤따르는 음식이 없으면 앞의 음식에 딸린 말이다.
            (["가상 달죽", "[가상 늦으면 없음]"], "가상 늦으면 없음", ["가상 달죽"]),
        )
        for lines, note, items in cases:
            with self.subTest(lines=lines):
                self.assertEqual(in_cell("중식", *lines), [("중식", note, False, items)])

    def test_a_time_between_dishes_starts_a_new_meal_of_the_same_name(self):
        self.assertEqual(in_cell("일품요리", "가상 달덮밥", "16:30~18:30", "가상 별덮밥"), [
            ("일품요리", None, False, ["가상 달덮밥"]),
            ("일품요리", "16:30~18:30", False, ["가상 별덮밥"]),
        ])
        # 두 시간이 이어서 먼저 나오면 둘 다 뒤의 음식에 딸린 말이다.
        self.assertEqual(in_cell("일품요리", "11:00~14:00", "16:00~18:30", "가상 달덮밥", "가상 별덮밥"), [
            ("일품요리", "11:00~14:00 · 16:00~18:30", False, ["가상 달덮밥", "가상 별덮밥"]),
        ])

    def test_lines_that_only_look_like_notes_stay_dishes(self):
        for line in ("가상 라면(11:00~14:00)", "가상 정식 6000원", "중식 가상볶음", "가상 돈까스정식", "가상 (매운맛)", "가상 1/2 샐러드"):
            with self.subTest(line=line):
                self.assertEqual(in_cell("중식", line), [("중식", None, False, [line])])
        # 끼니 이름으로 끝나는 줄을 제목으로 보는 것은 조식·중식·석식뿐이다.
        self.assertEqual(in_cell("일품요리", "가상 달빛 일품요리"), [("일품요리", None, False, ["가상 달빛 일품요리"])])

    def test_a_meal_the_school_does_not_serve_is_closed_and_keeps_only_the_reason(self):
        cases = (
            (["미운영"], None),
            (["식당미운영"], None),
            (["식사미제공"], None),
            (["◆ 휴무 ◆"], None),
            (["방학잘보내세요", "[중식 미제공]"], "방학잘보내세요"),
            (["공휴일 휴무"], "공휴일 휴무"),
            (["[가상 공사로 미운영]"], "가상 공사로 미운영"),
        )
        for lines, note in cases:
            with self.subTest(lines=lines):
                self.assertEqual(in_cell("중식", *lines), [("중식", note, True, [])])

    def test_a_closed_line_about_another_meal_or_beside_a_full_menu_is_only_a_note(self):
        self.assertEqual(in_cell("중식", "가상 달죽", "석식 미운영"), [("중식", "석식 미운영", False, ["가상 달죽"])])
        self.assertEqual(in_cell("중식", "가상 달죽", "가상 별김치", "미운영"), [("중식", "미운영", False, ["가상 달죽", "가상 별김치"])])

    def test_a_holiday_name_alone_is_a_note_and_not_a_dish(self):
        # 학교는 쉬는 날이라고만 적었다. 운영하지 않는다고 바꿔 말하지 않는다.
        for line in ("크리스마스", "설날 연휴", "부처님 오신 날"):
            with self.subTest(line=line):
                self.assertEqual(in_cell("중식", line), [("중식", line, False, [])])
        self.assertTrue(all(name == name.replace(" ", "") for name in menus.HOLIDAYS))


class ReadMenusTest(unittest.TestCase):
    def setUp(self):
        self.school = FakeSchool()
        self.clock = Clock()
        self.pauses = []
        for place in (MOON, STAR, SUN):
            self.school.put(place, MONDAY, lunch_page(MONDAY, f"{place.name} 음식"))
            self.school.put(place, NEXT_MONDAY, menu_page(NEXT_MONDAY))

    def read(self, places=(MOON, STAR, SUN), today=START.date(), **options):
        return run(menus.read_menus(places, today, fetch=self.school.fetch, now=self.clock.now, clock=self.clock, **options))

    async def pause(self, seconds):
        self.pauses.append(seconds)

    def test_each_cafeteria_is_asked_for_the_monday_of_the_week_that_holds_the_day(self):
        for number in range(7):
            self.school.requests.clear()

            reading = self.read([MOON], MONDAY + timedelta(days=number))

            self.assertEqual(self.school.requests, ["https://www.kumoh.ac.kr/ko/moon.do?mode=menuList&srDt=2098-12-29"])
            self.assertEqual(reading.weeks, held(moon=[week_menu(MONDAY, "가상 달식당 음식")]))
            self.assertEqual(reading.failed, {})

    def test_the_next_week_is_read_only_when_asked_and_an_unregistered_week_has_no_days(self):
        reading = self.read([MOON], next_week=True)

        self.assertEqual(self.school.requests, [menus.menu_address(MOON, MONDAY), menus.menu_address(MOON, NEXT_MONDAY)])
        self.assertEqual(reading.weeks["moon"][NEXT_MONDAY].days, ())

    def test_an_error_answer_is_asked_again_once_and_then_given_up(self):
        self.school.put(MOON, MONDAY, NoticeFetchError("status 500"), lunch_page(MONDAY))
        self.school.put(STAR, MONDAY, NoticeFetchError("status 500"))

        reading = self.read()

        self.assertEqual([url.split("?")[0].rsplit("/", 1)[1] for url in self.school.requests],
                         ["moon.do", "moon.do", "star.do", "star.do", "sun.do"])
        self.assertEqual(set(reading.weeks), {"moon", "sun"})
        self.assertEqual(reading.failed, {"star": "status 500"})

    def test_when_the_site_cannot_be_reached_the_rest_are_not_asked(self):
        self.school.put(STAR, MONDAY, ConnectionError("가상 연결 실패"))

        reading = self.read()

        self.assertEqual(len(self.school.requests), 2)
        self.assertEqual(set(reading.weeks), {"moon"})
        self.assertEqual(reading.failed, {"star": "ConnectionError", "sun": "ConnectionError"})

    def test_an_odd_page_is_not_used_and_does_not_stop_the_others(self):
        self.school.put(MOON, MONDAY, "<html>가상 점검 안내</html>")
        self.school.put(STAR, MONDAY, lunch_page(NEXT_MONDAY))

        reading = self.read()

        self.assertEqual(len(self.school.requests), 3)
        self.assertEqual(set(reading.weeks), {"sun"})
        self.assertEqual(reading.failed, {"moon": "no menu table", "star": "another week"})

    def test_a_failed_next_week_keeps_the_week_that_was_read(self):
        self.school.put(MOON, NEXT_MONDAY, NoticeFetchError("status 500"))

        reading = self.read(next_week=True)

        self.assertEqual(set(reading.weeks["moon"]), {MONDAY})
        self.assertEqual(set(reading.weeks["star"]), {MONDAY, NEXT_MONDAY})
        self.assertEqual(reading.failed, {})

    def test_it_pauses_between_pages_and_before_asking_again_only_when_told_to(self):
        self.school.put(STAR, MONDAY, NoticeFetchError("status 500"), lunch_page(MONDAY))

        self.read(pause=self.pause)

        self.assertEqual(self.pauses, [menus.PAGE_PAUSE_SECONDS, menus.RETRY_PAUSE_SECONDS, menus.PAGE_PAUSE_SECONDS])

    def test_it_stops_asking_when_the_time_is_used_up(self):
        async def slow(url):
            self.clock.advance(15)
            return await self.school.fetch(url)

        reading = run(menus.read_menus((MOON, STAR, SUN), START.date(), fetch=slow, now=self.clock.now, clock=self.clock,
                                       budget_seconds=20))

        self.assertEqual(set(reading.weeks), {"moon", "star"})
        self.assertEqual(reading.failed, {"sun": "out of time"})

    def test_a_failure_is_logged_with_the_cafeteria_and_the_kind_of_error_only(self):
        self.school.put(MOON, MONDAY, "<html>가상 점검 안내</html>")
        self.school.put(STAR, MONDAY, ConnectionError("가상 비밀 주소"))
        SERVICE_LOG.disabled = False
        self.addCleanup(setattr, SERVICE_LOG, "disabled", True)

        with self.assertLogs(SERVICE_LOG, "WARNING") as logged:
            self.read()

        text = "\n".join(logged.output)
        self.assertIn("moon 2098-12-29 (no menu table)", text)
        self.assertIn("star 2098-12-29 (ConnectionError)", text)
        self.assertNotIn("가상", text)

    def test_only_cafeterias_without_a_recent_week_are_due(self):
        weeks = held(moon=[week_menu(MONDAY, "가상 달죽")], star=[week_menu(MONDAY, "가상 별죽", fetched_at=START - timedelta(hours=4))],
                     sun=[week_menu(NEXT_MONDAY, "가상 해죽")])

        def due(now, today=START.date()):
            return [place.id for place in menus.places_to_read(weeks, today, now, 3 * HOUR, (MOON, STAR, SUN))]

        self.assertEqual(due(START), ["star", "sun"])
        self.assertEqual(due(START + timedelta(hours=3)), ["moon", "star", "sun"])
        # 주가 바뀌면 다음 주 식단을 미리 읽어 둔 곳은 묻지 않는다.
        self.assertEqual(due(START, today=NEXT_MONDAY), ["moon", "star"])
        # 읽은 시각이 한참 앞서 있으면 믿지 않고 다시 읽는다.
        self.assertEqual(due(START - timedelta(seconds=MAX_CLOCK_SKEW_SECONDS + 1)), ["moon", "star", "sun"])

    def test_a_new_reading_replaces_only_what_was_read_and_drops_finished_weeks(self):
        before = held(
            moon=[week_menu(MONDAY - timedelta(days=7), "가상 지난 음식"), week_menu(MONDAY, "가상 옛 음식"), week_menu(NEXT_MONDAY, "가상 다음 음식")],
            star=[week_menu(MONDAY, "가상 별죽"), week_menu(NEXT_MONDAY, "가상 내린 음식")],
            sun=[week_menu(MONDAY - timedelta(days=7), "가상 지난 음식")],
        )
        reading = menus.MenuReading(weeks=held(
            moon=[week_menu(MONDAY, "가상 새 음식")],
            star=[week_menu(MONDAY), week_menu(NEXT_MONDAY)],
        ))

        self.assertEqual(menus.add_reading(before, reading, START.date()), held(
            moon=[week_menu(MONDAY, "가상 새 음식"), week_menu(NEXT_MONDAY, "가상 다음 음식")],
            # 이번 주에 식단이 없다는 것은 남기고, 학교가 내린 다음 주 식단은 뺀다.
            star=[week_menu(MONDAY)],
        ))


class RelayMenusTest(unittest.TestCase):
    def setUp(self):
        self.places = (MOON, STAR)
        self.weeks = held(
            moon=[week_menu(MONDAY, "가상 달죽", "*가상 별찜", note="정식 6,000원 · 11:00~13:30"), week_menu(NEXT_MONDAY, "가상 다음 음식")],
            star=[week_menu(MONDAY)],
        )
        self.payload = menus.relay_payload(self.weeks)

    def parse(self, payload):
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        return menus.parse_relay_menus(text, self.places)

    def test_menus_go_out_and_come_back_the_same_without_the_cafeteria_facts(self):
        self.assertEqual(self.parse(self.payload), self.weeks)
        text = json.dumps(self.payload, ensure_ascii=False)
        for fact in (MOON.name, MOON.room, MOON.hours, MOON.source.url):
            self.assertNotIn(fact, text)
        self.assertEqual(self.payload["places"][1], {
            "id": "star", "weeks": [{"from": "2098-12-29", "fetched_at": "2099-01-01T03:00:00+00:00", "days": []}]})

    def test_anything_that_is_not_the_agreed_shape_is_refused_as_a_whole(self):
        def changed(change):
            payload = copy.deepcopy(self.payload)
            change(payload, payload["places"][0]["weeks"][0], payload["places"][0]["weeks"][0]["days"][0]["meals"][0])
            return payload

        def put(target, key, value):
            target[key] = value

        refused = {
            "JSON이 아님": "가상 깨진 글자",
            "목록": "[]",
            "다른 판": changed(lambda top, week, dish: put(top, "version", 2)),
            "참값을 판으로": changed(lambda top, week, dish: put(top, "version", True)),
            "모르는 필드": changed(lambda top, week, dish: put(top, "extra", 1)),
            "식당 없음": changed(lambda top, week, dish: put(top, "places", [])),
            "모르는 식당": changed(lambda top, week, dish: put(top["places"][0], "id", "가상 다른 식당")),
            "같은 식당 둘": changed(lambda top, week, dish: put(top["places"][1], "id", "moon")),
            "주가 없음": changed(lambda top, week, dish: put(top["places"][0], "weeks", [])),
            "같은 주 둘": changed(lambda top, week, dish: put(top["places"][0], "weeks", [week, week])),
            "주가 셋": changed(lambda top, week, dish: put(top["places"][0], "weeks", [week, week, week])),
            "화요일에 시작하는 주": changed(lambda top, week, dish: put(week, "from", "2098-12-30")),
            "다른 꼴의 날짜": changed(lambda top, week, dish: put(week, "from", "20981229")),
            "시간대 없는 시각": changed(lambda top, week, dish: put(week, "fetched_at", "2099-01-01T03:00:00")),
            "숫자로 적은 시각": changed(lambda top, week, dish: put(week, "fetched_at", 1)),
            "날이 여섯": changed(lambda top, week, dish: week["days"].pop()),
            "날의 차례가 바뀜": changed(lambda top, week, dish: week["days"].reverse()),
            "글이 아닌 음식": changed(lambda top, week, dish: put(dish, "items", [1])),
            "빈 음식": changed(lambda top, week, dish: put(dish, "items", [""])),
            "공백이 남은 음식": changed(lambda top, week, dish: put(dish, "items", ["가상  달죽"])),
            "너무 긴 음식": changed(lambda top, week, dish: put(dish, "items", ["가" * (menus.MAX_LINE_CHARS + 1)])),
            "너무 많은 음식": changed(lambda top, week, dish: put(dish, "items", ["가상"] * (menus.MAX_LINES_PER_CELL + 1))),
            "음식이 있는데 운영 안 함": changed(lambda top, week, dish: put(dish, "closed", True)),
            "숫자로 적은 운영 여부": changed(lambda top, week, dish: put(dish, "closed", 0)),
            "빈 말": changed(lambda top, week, dish: put(dish, "note", "")),
            "이름 없는 끼니": changed(lambda top, week, dish: put(dish, "name", None)),
            "필드가 빠진 끼니": changed(lambda top, week, dish: dish.pop("note")),
        }
        for reason, payload in refused.items():
            with self.subTest(reason=reason):
                with self.assertRaises(menus.MenuFetchError) as caught:
                    self.parse(payload)
                self.assertIsNone(HANGUL.search(str(caught.exception)))

    def test_the_relay_address_is_the_menu_file_on_the_data_branch_of_this_repository(self):
        asked = []

        async def fetch_text(*arguments):
            asked.append(arguments)
            return "가상 답"

        original = menus._fetch_text
        menus._fetch_text = fetch_text
        self.addCleanup(setattr, menus, "_fetch_text", original)

        self.assertEqual(run(menus.fetch_relay_text()), "가상 답")
        run(menus.fetch_menu_page("https://dorm.kumoh.ac.kr/가상"))

        self.assertEqual(asked, [
            ("https://raw.githubusercontent.com/namelesspark/kumoh-academic-rag/notice-data/campus-menus.json",
             "application/json, text/plain", menus.MAX_RELAY_BYTES),
            ("https://dorm.kumoh.ac.kr/가상", "text/html", menus.MAX_PAGE_BYTES),
        ])


class MenuFeedTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.school = FakeSchool()
        self.places = (MOON, STAR)
        for place in self.places:
            self.school.put(place, MONDAY, ConnectionError("가상 연결 실패"))
            self.school.put(place, NEXT_MONDAY, ConnectionError("가상 연결 실패"))

    def feed(self, relay=None):
        return menus.MenuFeed(self.school.fetch, places=self.places, clock=self.clock, now=self.clock.now,
                              relay=None if relay is None else relay.fetch)

    def dishes(self, snapshot):
        return {(place_id, monday): [item for found in week.days[0].meals for item in found.items] if week.days else []
                for place_id, by_monday in snapshot.weeks.items() for monday, week in by_monday.items()}

    def test_uploaded_menus_read_within_a_day_are_served_and_the_school_is_not_asked(self):
        relay = FakeRelay(relay_text(held(moon=[week_menu(MONDAY, "가상 달죽"), week_menu(NEXT_MONDAY, "가상 다음 음식")], star=[week_menu(MONDAY)])))
        feed = self.feed(relay)

        snapshot = run(feed.read())

        self.assertEqual((snapshot.status, snapshot.fetched_at, snapshot.today), ("live", START, date(2099, 1, 1)))
        self.assertEqual(self.dishes(snapshot), {("moon", MONDAY): ["가상 달죽"], ("moon", NEXT_MONDAY): ["가상 다음 음식"], ("star", MONDAY): []})
        self.assertEqual(self.school.requests, [])

        # 10분이 지나야 올려 둔 파일을 다시 받는다.
        self.clock.advance(menus.RELAY_FRESH_SECONDS - 1)
        run(feed.read())
        self.assertEqual(relay.asked, 1)
        self.clock.advance(1)
        run(feed.read())
        self.assertEqual(relay.asked, 2)

    def test_after_a_day_the_school_is_tried_and_the_old_menus_are_marked_stale_until_the_week_ends(self):
        feed = self.feed(FakeRelay(relay_text(held(moon=[week_menu(MONDAY, "가상 달죽")], star=[week_menu(MONDAY, "가상 별죽")]))))
        run(feed.read())

        self.clock.advance(menus.LIVE_SECONDS)
        snapshot = run(feed.read())
        self.assertEqual((snapshot.status, snapshot.fetched_at), ("stale", START))
        self.assertEqual(len(snapshot.weeks), 2)
        # 닿지 않으면 한 곳만 묻고 멈춘다. 30분 안에는 다시 묻지 않는다.
        self.assertEqual(len(self.school.requests), 1)
        self.clock.advance(menus.RETRY_SECONDS - 1)
        run(feed.read())
        self.assertEqual(len(self.school.requests), 1)
        self.clock.advance(1)
        run(feed.read())
        self.assertEqual(len(self.school.requests), 2)

        # 2099-01-05 00:00 KST. 주가 끝난 식단은 보여 주지 않는다.
        self.clock.seconds = 1000.0 + (datetime(2099, 1, 4, 15, tzinfo=timezone.utc) - START).total_seconds()
        snapshot = run(feed.read())
        self.assertEqual((snapshot.status, snapshot.fetched_at, dict(snapshot.weeks)), ("unavailable", None, {}))
        self.assertEqual(snapshot.today, NEXT_MONDAY)

    def test_on_monday_the_week_read_ahead_becomes_the_week_of_today(self):
        sunday = datetime(2099, 1, 4, 14, tzinfo=timezone.utc)
        relay = FakeRelay(relay_text(held(
            moon=[week_menu(MONDAY, "가상 달죽", fetched_at=sunday), week_menu(NEXT_MONDAY, "가상 다음 음식", fetched_at=sunday)],
            star=[week_menu(MONDAY, "가상 별죽", fetched_at=sunday), week_menu(NEXT_MONDAY, "가상 다음 별죽", fetched_at=sunday)],
        )))
        self.clock.seconds = 1000.0 + (sunday - START).total_seconds()
        feed = self.feed(relay)
        self.assertEqual(run(feed.read()).today, date(2099, 1, 4))

        self.clock.advance(HOUR)
        snapshot = run(feed.read())

        self.assertEqual((snapshot.status, snapshot.today), ("live", NEXT_MONDAY))
        self.assertEqual(self.dishes(snapshot), {("moon", NEXT_MONDAY): ["가상 다음 음식"], ("star", NEXT_MONDAY): ["가상 다음 별죽"]})
        self.assertEqual(self.school.requests, [])

    def test_without_an_upload_the_school_is_read_directly_and_kept_for_a_day(self):
        self.school.put(MOON, MONDAY, lunch_page(MONDAY, "가상 달죽"))
        self.school.put(STAR, MONDAY, NoticeFetchError("status 500"))
        feed = self.feed(FakeRelay(NoticeFetchError("status 404")))

        # 한 곳을 읽지 못했어도 나머지는 방금 읽은 식단이다. 못 읽은 곳은 식단이 없는 것으로 드러난다.
        snapshot = run(feed.read())
        self.assertEqual((snapshot.status, self.dishes(snapshot)), ("live", {("moon", MONDAY): ["가상 달죽"]}))

        # 다음 차례에는 읽지 못한 곳만 다시 묻는다.
        self.school.requests.clear()
        self.school.put(STAR, MONDAY, lunch_page(MONDAY, "가상 별죽"))
        self.clock.advance(menus.RETRY_SECONDS)
        snapshot = run(feed.read())
        self.assertEqual(self.school.requests, [menus.menu_address(STAR, MONDAY)])
        self.assertEqual((snapshot.status, snapshot.fetched_at), ("live", START))
        self.assertEqual(set(self.dishes(snapshot)), {("moon", MONDAY), ("star", MONDAY)})

        self.school.requests.clear()
        self.clock.advance(menus.LIVE_SECONDS - menus.RETRY_SECONDS - 1)
        run(feed.read())
        self.assertEqual(self.school.requests, [])

    def test_the_later_reading_of_the_same_week_wins(self):
        self.school.put(MOON, MONDAY, lunch_page(MONDAY, "가상 직접 읽은 음식"))
        self.school.put(STAR, MONDAY, lunch_page(MONDAY, "가상 직접 읽은 음식"))
        relay = FakeRelay(relay_text(held(moon=[week_menu(MONDAY, "가상 어제 음식", fetched_at=START - timedelta(days=1))])))
        feed = self.feed(relay)

        self.assertEqual(set(map(tuple, self.dishes(run(feed.read())).values())), {("가상 직접 읽은 음식",)})

        self.clock.advance(HOUR)
        relay.answer = relay_text(held(moon=[week_menu(MONDAY, "가상 새로 올린 음식", fetched_at=self.clock.now())]))
        found = self.dishes(run(feed.read()))
        self.assertEqual(found[("moon", MONDAY)], ["가상 새로 올린 음식"])
        self.assertEqual(found[("star", MONDAY)], ["가상 직접 읽은 음식"])

    def test_a_broken_older_or_future_upload_does_not_replace_the_one_already_held(self):
        good = held(moon=[week_menu(MONDAY, "가상 달죽")], star=[week_menu(MONDAY, "가상 별죽")])
        relay = FakeRelay(relay_text(good))
        feed = self.feed(relay)
        run(feed.read())
        future = START + timedelta(seconds=menus.RELAY_FRESH_SECONDS * 3 + MAX_CLOCK_SKEW_SECONDS + 1)

        for answer in (
            "가상 깨진 글자",
            relay_text(held(moon=[week_menu(MONDAY, "가상 옛 음식", fetched_at=START - timedelta(hours=1))])),
            relay_text(held(moon=[week_menu(MONDAY, "가상 앞선 음식", fetched_at=future)])),
        ):
            with self.subTest(answer=answer[:20]):
                relay.answer = answer
                self.clock.advance(menus.RELAY_FRESH_SECONDS)
                snapshot = run(feed.read())
                self.assertEqual((snapshot.status, snapshot.weeks), ("live", good))

    def test_one_menu_older_than_a_day_makes_the_whole_answer_stale(self):
        old = START - timedelta(days=1)
        snapshot = run(self.feed(FakeRelay(relay_text(held(
            moon=[week_menu(MONDAY, "가상 달죽", fetched_at=old)], star=[week_menu(MONDAY, "가상 별죽")])))).read())

        self.assertEqual((snapshot.status, snapshot.fetched_at), ("stale", old))
        # 다음 주 식단을 읽은 시각은 셈에 넣지 않는다.
        snapshot = run(self.feed(FakeRelay(relay_text(held(
            moon=[week_menu(MONDAY, "가상 달죽"), week_menu(NEXT_MONDAY, "가상 다음 음식", fetched_at=old)], star=[week_menu(MONDAY)])))).read())
        self.assertEqual((snapshot.status, snapshot.fetched_at), ("live", START))

    def test_a_week_the_school_took_down_disappears_with_the_next_upload(self):
        relay = FakeRelay(relay_text(held(moon=[week_menu(MONDAY, "가상 달죽"), week_menu(NEXT_MONDAY, "가상 내린 음식")], star=[week_menu(MONDAY)])))
        feed = self.feed(relay)
        self.assertIn(("moon", NEXT_MONDAY), self.dishes(run(feed.read())))

        self.clock.advance(HOUR)
        relay.answer = relay_text(held(moon=[week_menu(MONDAY, "가상 달죽", fetched_at=self.clock.now())], star=[week_menu(MONDAY)]))

        self.assertNotIn(("moon", NEXT_MONDAY), self.dishes(run(feed.read())))


class CampusMenusEndpointTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        note = "정식 6,000원 · 11:00~11:40 일품식당 운영 · 11:40~13:30 정찬식당 운영"
        self.relay = FakeRelay(relay_text({
            "union-set-meal": {MONDAY: week_menu(MONDAY, "*가상 달찜", "가상 별김치", note=note)},
            "union-a-la-carte": {MONDAY: menus.WeekMenu(monday=MONDAY, fetched_at=START - timedelta(hours=1), days=tuple(
                MenuDay(date=MONDAY + timedelta(days=number), meals=found) for number, found in enumerate((
                    [meal(name="일품요리", closed=True)],
                    [meal(note="크리스마스")],
                    [meal("가상 달죽", note="동계방학중식 · 배식시간 12:00~13:00")],
                    [meal("가상 달죽", name="조식"), meal("가상 별죽", name="석식", note="16:30~18:30")],
                    [], [], [],
                ))))},
            "dorm-pureum": {MONDAY: week_menu(MONDAY, "가상 해죽"), NEXT_MONDAY: week_menu(NEXT_MONDAY, "가상 다음 해죽")},
            "dorm-oreum-3": {MONDAY: week_menu(MONDAY)},
        }))
        feed = menus.MenuFeed(self.refuse, clock=self.clock, now=self.clock.now, relay=self.relay.fetch)

        async def provide_feed():
            return feed

        app.dependency_overrides[menus.get_menu_feed] = provide_feed
        self.addCleanup(app.dependency_overrides.pop, menus.get_menu_feed, None)

    async def refuse(self, url):
        raise ConnectionError("가상 연결 실패")

    def ask(self, query=None, method="GET"):
        async def asgi(scope, receive, send):
            await app({**scope, "query_string": (query or "").encode("ascii")}, receive, send)

        return call_app(asgi, method, MENUS)

    def test_six_cafeterias_come_back_each_with_its_own_menu(self):
        reply = self.ask()
        body = reply.json()

        self.assertEqual(reply.status, 200)
        self.assertEqual(list(body), ["status", "fetched_at", "today", "places"])
        # 읽은 시각은 가장 먼저 읽은 일품식당의 것이다.
        self.assertEqual((body["status"], body["fetched_at"], body["today"]), ("live", "2099-01-01T02:00:00Z", "2099-01-01"))
        self.assertEqual([(place["id"], place["building"]) for place in body["places"]], [
            ("union-set-meal", "학생회관"), ("union-a-la-carte", "학생회관"), ("union-snack-bar", "학생회관"),
            ("dorm-pureum", "생활관"), ("dorm-oreum-1", "생활관"), ("dorm-oreum-3", "생활관"),
        ])

        first = dict(body["places"][0])
        self.assertEqual(first.pop("days")[3], {"date": "2099-01-01", "meals": [{
            "name": "중식", "note": "정식 6,000원 · 11:00~11:40 일품식당 운영 · 11:40~13:30 정찬식당 운영", "closed": False,
            "items": ["*가상 달찜", "가상 별김치"],
        }]})
        self.assertEqual(first, {
            "id": "union-set-meal", "building": "학생회관", "name": "정찬식당", "room": "학생회관 B106", "hours": "중식 11:30~13:30",
            "source": {"title": "정찬식당 식단", "url": "https://www.kumoh.ac.kr/ko/restaurant02.do", "checked_on": "2026-12-27"},
            "week": {"from": "2098-12-29", "to": "2099-01-04"}, "next_week": None, "pork_note": "* 돼지고기가 든 메뉴",
        })

    def test_unread_unregistered_and_next_week_look_different(self):
        places = {place["id"]: place for place in self.ask().json()["places"]}

        # 읽지 못한 곳: 주가 비고, 학교 식단 쪽의 주소는 남는다.
        unread = places["union-snack-bar"]
        self.assertEqual((unread["week"], unread["days"], unread["next_week"], unread["pork_note"]), (None, [], None, None))
        self.assertEqual(unread["source"]["url"], "https://www.kumoh.ac.kr/ko/restaurant04.do")
        # 읽었는데 학교가 등록하지 않은 곳: 주만 있다.
        empty = places["dorm-oreum-3"]
        self.assertEqual((empty["week"], empty["days"], empty["pork_note"]), ({"from": "2098-12-29", "to": "2099-01-04"}, [], None))
        # 다음 주가 벌써 등록된 곳.
        ahead = places["dorm-pureum"]["next_week"]
        self.assertEqual(ahead["week"], {"from": "2099-01-05", "to": "2099-01-11"})
        self.assertEqual(ahead["days"][0], {"date": "2099-01-05", "meals": [{"name": "중식", "note": None, "closed": False, "items": ["가상 다음 해죽"]}]})

    def test_a_menu_without_marks_says_so_instead_of_saying_there_is_no_pork(self):
        notes = {lang: {place["id"]: place["pork_note"] for place in self.ask(f"lang={lang}").json()["places"]} for lang in ("ko", "en", "zh", "hi")}

        self.assertEqual([notes[lang]["union-set-meal"] for lang in ("ko", "en", "zh", "hi")], ["* 돼지고기가 든 메뉴", "* contains pork", "* 含猪肉", "* सूअर के मांस वाला व्यंजन"])
        self.assertEqual([notes[lang]["dorm-pureum"] for lang in ("ko", "en", "zh", "hi")], [
            "돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님)",
            "No pork marks on this menu (it may still contain pork)",
            "此菜单没有猪肉标记（不代表不含猪肉）",
            "इस मेन्यू में सूअर के मांस का निशान नहीं लगाया जाता (फिर भी किसी व्यंजन में वह हो सकता है)",
        ])

    def test_other_languages_change_only_the_words_and_keep_dishes_and_the_building_key(self):
        korean = self.ask().body
        self.assertEqual(self.ask("lang=ko").body, korean)

        def compare(before, after, path=""):
            self.assertIs(type(after), type(before), path)
            if isinstance(before, dict):
                self.assertEqual(list(after), list(before), path)
                for key in before:
                    compare(before[key], after[key], f"{path}.{key}")
            elif isinstance(before, list):
                self.assertEqual(len(after), len(before), path)
                for number, pair in enumerate(zip(before, after)):
                    compare(*pair, f"{path}[{number}]")
            elif isinstance(before, str) and HANGUL.search(before) and not re.search(r"\.building$|\.items\[\d+\]$", path):
                self.assertIsNone(HANGUL.search(after), f"{path} {after}")
            else:
                self.assertEqual(after, before, path)

        for lang in ("en", "zh", "hi"):
            with self.subTest(lang=lang):
                compare(json.loads(korean), self.ask(f"lang={lang}").json())

        meals = [found for day in self.ask("lang=en").json()["places"][1]["days"] for found in day["meals"]]
        self.assertEqual([(found["name"], found["note"]) for found in meals], [
            ("À la carte", None), ("Lunch", "Christmas Day"), ("Lunch", "Winter vacation lunch · Served 12:00~13:00"),
            ("Breakfast", None), ("Dinner", "16:30~18:30"),
        ])
        self.assertEqual(self.ask("lang=zh").json()["places"][0]["days"][0]["meals"][0]["note"],
                         "套餐 6,000韩元 · 11:00~11:40 单品餐厅供餐 · 11:40~13:30 正餐餐厅供餐")

    def test_words_the_team_did_not_translate_stay_as_the_school_wrote_them(self):
        for text in ("가상 특식 500식 한정", "{가상} 12:00~13:00", "가상 정식 6,000원"):
            self.assertEqual(menus.localize_note(text, "en"), text)
        self.assertEqual(menus.localize_note("설날 연휴 · 가상 안내 · 5,000원", "zh"), "春节假期 · 가상 안내 · 5,000韩元")
        self.assertIsNone(menus.localize_note(None, "en"))

    def test_when_nothing_could_be_read_the_cafeterias_and_links_still_come_back(self):
        self.relay.answer = NoticeFetchError("status 404")

        reply = self.ask()
        body = reply.json()

        self.assertEqual(reply.status, 200)
        self.assertEqual((body["status"], body["fetched_at"], body["today"]), ("unavailable", None, "2099-01-01"))
        self.assertEqual([place["source"]["url"] for place in body["places"]], [place.source.url for place in menus.CAFETERIAS])
        self.assertTrue(all((place["week"], place["days"], place["next_week"]) == (None, [], None) for place in body["places"]))

    def test_other_languages_and_methods_are_refused(self):
        for query in ("lang=fr", "lang=EN", "lang=", "lang=en,zh"):
            with self.subTest(query=query):
                reply = self.ask(query)
                self.assertEqual((reply.status, reply.json()), (400, {"detail": VALIDATION_ERROR_MESSAGE}))
        self.assertEqual(self.ask(method="POST").status, 405)


class CafeteriaTableTest(unittest.TestCase):
    def test_real_cafeterias_stand_on_map_buildings_and_link_to_their_own_official_page(self):
        self.assertEqual(len({place.id for place in menus.CAFETERIAS}), 6)
        self.assertLessEqual({place.building for place in menus.CAFETERIAS}, MAP_BUILDING_NAMES)
        self.assertEqual([place.source.url for place in menus.CAFETERIAS], [
            "https://www.kumoh.ac.kr/ko/restaurant02.do", "https://www.kumoh.ac.kr/ko/restaurant01.do",
            "https://www.kumoh.ac.kr/ko/restaurant04.do", "https://dorm.kumoh.ac.kr/dorm/restaurant_menu01.do",
            "https://dorm.kumoh.ac.kr/dorm/restaurant_menu02.do", "https://dorm.kumoh.ac.kr/dorm/restaurant_menu03.do",
        ])

    def test_dormitory_names_use_the_building_names_of_the_map(self):
        for place_id, hall in (("dorm-oreum-1", "오름관 1동"), ("dorm-oreum-3", "오름관 3동")):
            (place,) = [place for place in menus.CAFETERIAS if place.id == place_id]
            for lang in ("ko", "en", "zh", "hi"):
                for text in (place.name, place.source.title):
                    self.assertTrue(menus.MENU_WORDS(text, lang).startswith(building_name(hall, lang)))
                self.assertTrue(place_in_building(place.room, lang).startswith(building_name(hall, lang)))

    def test_the_pureum_cafeteria_is_found_by_the_name_students_use(self):
        """지도와 공지는 이 건물을 「생활관」이라고 부른다. 학교 문서의 이름 「관리동」은 괄호에 남긴다."""
        (place,) = [place for place in menus.CAFETERIAS if place.id == "dorm-pureum"]
        self.assertEqual({lang: place_in_building(place.room, lang) for lang in ("ko", "en", "zh", "hi")}, {
            "ko": "생활관(관리동) 1층", "en": "Dormitory (Dormitory Admin Bldg.), Floor 1", "zh": "学生宿舍（宿舍管理楼）1层",
            "hi": "छात्रावास (छात्रावास प्रशासन भवन), मंज़िल 1",
        })

    def test_serving_times_are_read_out_of_the_note(self):
        """채팅은 이 시간으로 「일품요리」처럼 이름에 끼니가 없는 것이 점심인지 저녁인지 가른다."""
        for note, expected in (
            (None, []), ("신정", []), ("정식 6,000원 · 11:00~13:30", [("11:00", "13:30")]), ("배식시간 17:00~18:00", [("17:00", "18:00")]),
            ("11:00~14:00 · 16:00~18:30", [("11:00", "14:00"), ("16:00", "18:30")]),
        ):
            with self.subTest(note=note):
                self.assertEqual(menus.serving_times(meal("가상 달죽", note=note)), expected)

    def test_every_word_of_the_table_has_an_english_and_a_chinese_form(self):
        for place in menus.menu_places(menus.MenuSnapshot("unavailable", None, START.date(), {}), "ko"):
            for text in (place.name, place.hours, place.source.title):
                self.assertIn(text, menus.MENU_WORDS)
        for text, (english, chinese) in menus.MENU_WORDS.entries().items():
            with self.subTest(text=text):
                self.assertIsNone(HANGUL.search(english + chinese))
                # 시각과 값의 자리는 세 언어에서 같다.
                slots = re.findall(r"\{\w+\}", text)
                self.assertEqual((re.findall(r"\{\w+\}", english), re.findall(r"\{\w+\}", chinese)), (slots, slots))
                times = sorted(re.findall(r"\d+:\d+~\d+:\d+", text))
                self.assertEqual((sorted(re.findall(r"\d+:\d+~\d+:\d+", english)), sorted(re.findall(r"\d+:\d+~\d+:\d+", chinese))), (times, times))


class CampusMenusSchemaTest(unittest.TestCase):
    def place(self, **changes):
        facts = menus.CAFETERIAS[0]
        return MenuPlace(**{
            "id": facts.id, "building": facts.building, "name": facts.name, "room": facts.room, "hours": facts.hours,
            "source": facts.source, "week": None, "days": [], "next_week": None, "pork_note": None, **changes,
        })

    def test_a_meal_says_something_and_a_closed_meal_has_no_dishes(self):
        for fields in ({"items": []}, {"items": ["가상 달죽"], "closed": True}, {"items": [" "]}, {"items": ["가상 달죽"], "note": " "},
                       {"items": ["가상 달죽"], "name": ""}, {"items": ["가상 달죽"], "extra": 1}):
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                Meal(**{"name": "중식", **fields})

    def test_days_belong_to_a_week_from_monday_to_sunday(self):
        week = MenuWeek(monday=MONDAY, sunday=MONDAY + timedelta(days=6))
        days = list(week_menu(MONDAY, "가상 달죽").days)
        self.assertEqual(week.model_dump(mode="json", by_alias=True), {"from": "2098-12-29", "to": "2099-01-04"})
        self.assertEqual(len(self.place(week=week, days=days).days), 7)

        for start, end in ((MONDAY, MONDAY + timedelta(days=5)), (MONDAY + timedelta(days=1), MONDAY + timedelta(days=7))):
            with self.assertRaises(ValidationError):
                MenuWeek(monday=start, sunday=end)
        for changes in ({"days": days}, {"week": week, "days": days[:6]}, {"week": week, "days": days[::-1]}):
            with self.assertRaises(ValidationError):
                self.place(**changes)

    def test_the_menu_page_must_be_an_official_address(self):
        with self.assertRaises(ValidationError):
            self.place(source=GuideSource(title="가상", url="https://example.invalid/menu", checked_on=date(2099, 1, 1)))

    def test_unavailable_means_no_menu_and_a_served_menu_needs_its_time(self):
        week = MenuWeek(monday=MONDAY, sunday=MONDAY + timedelta(days=6))
        for status, fetched_at, place in (
            ("unavailable", START, self.place()), ("unavailable", None, self.place(week=week)),
            ("live", None, self.place(week=week)), ("stale", START, self.place()), ("ok", START, self.place(week=week)),
        ):
            with self.subTest(status=status), self.assertRaises(ValidationError):
                CampusMenusResponse(status=status, fetched_at=fetched_at, today=START.date(), places=[place])


if __name__ == "__main__":
    unittest.main()

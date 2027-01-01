"""화면 언어(#116)에 맞춰 서버가 영어·중국어·힌디어 글을 주는지 확인한다.

화면이 한국어가 아닐 때 졸업 요건 진단, 시연 학생 이름, 캠퍼스 지도·장소 안내, 공지 지도의 부서, 학사 일정 대상에
한국어가 남지 않아야 한다(2026-12-22 요청). 서버 주소마다 `?lang=ko|en|zh|hi`를 받는다.

여기서는 여섯 가지를 본다.

- 주소마다 en·zh·hi 응답에 한글이 없다. 학교가 쓴 글(공지 제목·분류·글쓴이, BISKIT 프로그램 제목·대상)만 예외다.
- lang을 빼거나 ko로 주면 응답이 바이트까지 같다. 한국어 글자 자체는 기존 테스트들이 지킨다.
- 언어가 달라도 id·숫자·상태·주소·날짜는 같고, 한국어 글이 있던 자리에서만 글이 바뀐다.
- 네 값 밖의 lang(대문자, 지역 붙은 값, 빈 값 등)은 400과 고정 문구다.
- 건물 이름 표는 지도 자료 파일 하나뿐이고, 과목 이름 표는 교육과정 과목 표와 맞는다.
- 출처 문서(api/docs/OFFICIAL_SOURCES.md)의 이름 목록이 두 표와 글자까지 같고, 학교 이름과 팀이 옮긴 이름을 나눠 적는다.

공지 지도는 가짜 게시판으로 돌린다. 공지 제목은 모두 지어낸 「가상」 제목이다.

실행(저장소 루트):
    python -B -m unittest discover -s api/tests -p test_screen_language.py
"""

import json
import pathlib
import re
import sys
import unittest

TESTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from asgi_harness import call_app
from app.main import VALIDATION_ERROR_MESSAGE, app
from app.services import curriculum_ce_2023
from app.services.academic_calendar import ACADEMIC_CALENDAR, CALENDAR_WORDS
from app.services.building_names import BUILDING_NAMES, MAP_DATA_FILE, building_name, place_in_building
from app.services.campus_guide import CAMPUS_PLACES, localize_place
from app.services.campus_map import MAP_BUILDING_NAMES, get_map_building_names
from app.services.campus_notices import BOARDS, NOTICE_WORDS, OFFICE_RULES, NoticeFeed, get_notice_feed, localize_office
from app.services.curriculum_ce import COURSE_NAMES, COURSES, TEAM_ENGLISH_NAMES, course_name
from app.services.demo_login import DEMO_ACCOUNTS
from test_campus_notices import START, Clock, FakeSite, page, row

HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
LANGS = ("en", "zh", "hi")
BAD_REQUEST = {"detail": VALIDATION_ERROR_MESSAGE}
# 네 값 밖의 lang. 대소문자와 지역 표기를 받지 않는 것도 약속이다(화면은 ko·en·zh·hi만 보낸다).
REFUSED_LANGS = ("fr", "ar", "EN", "Zh", "HI", "ko-KR", "zh-Hans", "hi-IN", "", "en,zh")

# 학교가 쓴 글이라 옮기지 않는 자리. 경로의 [n]은 아무 번호나 된다.
SCHOOL_TEXT = (
    re.compile(r"^\.(pins\[\d+\]\.notices|unpinned)\[\d+\]\.(title|category|writer)$"),
    re.compile(r"^\.biskit_recommendations\.programs\[\d+\]\.(title|audience)$"),
)


def with_query(target):
    """주소의 ? 뒤를 ASGI 요청의 query_string으로 넣어 주는 앱. call_app은 쿼리를 넘기지 않는다."""

    path, _, query = target.partition("?")

    async def asgi(scope, receive, send):
        await app({**scope, "query_string": query.encode("ascii")}, receive, send)

    return asgi, path


def request(method, target, **kwargs):
    asgi, path = with_query(target)
    return call_app(asgi, method, path, **kwargs)


def strings(value, path=""):
    """(경로, 글) 쌍을 모두 꺼낸다. 경로는 `.pins[0].building` 꼴이다."""

    if isinstance(value, dict):
        for key, child in value.items():
            yield from strings(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from strings(child, f"{path}[{index}]")
    elif isinstance(value, str):
        yield path, value


# 졸업 요건 진단의 BISKIT 추천은 요청 시각(evaluated_at)을 담는다. 두 번 부르면 시각만 다르므로 비교에서 뺀다.
EVALUATED_AT = re.compile(rb'"evaluated_at":"[^"]*"')


def steady(raw):
    return EVALUATED_AT.sub(b'"evaluated_at":"-"', raw)


def korean_left(body):
    return [(path, text) for path, text in strings(body)
            if HANGUL.search(text) and not any(rule.match(path) for rule in SCHOOL_TEXT)]


def same_shape(test, korean, other, path=""):
    """구조·숫자·참거짓이 같고, 한글이 없던 글(id·상태·주소·날짜·과목 코드)은 글자까지 같은지 본다."""

    test.assertIs(type(other), type(korean), path)
    if path.endswith(".evaluated_at"):
        return
    if isinstance(korean, dict):
        test.assertEqual(list(other), list(korean), path)
        for key in korean:
            same_shape(test, korean[key], other[key], f"{path}.{key}")
    elif isinstance(korean, list):
        test.assertEqual(len(other), len(korean), path)
        for index, (left, right) in enumerate(zip(korean, other)):
            same_shape(test, left, right, f"{path}[{index}]")
    elif not (isinstance(korean, str) and HANGUL.search(korean)):
        test.assertEqual(other, korean, path)


def login_body(student_number):
    password = {number: secret for number, secret, _ in DEMO_ACCOUNTS}[student_number]
    return {"student_number": student_number, "password": password}


class FictionalNotices:
    """공지 지도 주소에 가짜 게시판을 끼운다. 부서는 실제 이름이고 제목은 지어낸 것이다."""

    def install(self, test):
        academic, event, general = (board.url for board in BOARDS)
        pages = {
            academic: page(
                row(11, "가상 수강 안내", writer="교무과", posted="2099-01-04", category="[수업]", sticky=True),
                row(12, "가상 장학 안내", writer="학생과", posted="2099-01-03", category="[장학]"),
                row(13, "가상 취업 안내", writer="취업지원본부", posted="2099-01-02", category="[수업]"),
            ),
            event: page(row(21, "[학생상담센터] 가상 검사 안내", writer="학생과", posted="2099-01-05", category="[교내행사]")),
            general: page(row(31, "가상 공사 안내", writer="시설안전과", posted="2099-01-01", category="[대학본부]")),
        }
        clock = Clock()
        feed = NoticeFeed(FakeSite(pages).fetch, clock=clock, now=clock.now)

        async def provide_feed():
            return feed

        app.dependency_overrides[get_notice_feed] = provide_feed
        test.addCleanup(app.dependency_overrides.pop, get_notice_feed, None)


# (방법, 주소, 본문). 졸업 요건 진단·학적 기록·로그인은 시연 학생 모두를 본다.
STUDENT_IDS = tuple(student_id for _, _, student_id in DEMO_ACCOUNTS)
ENDPOINTS = (
    ("GET", "/api/v1/demo-students", None),
    *(("GET", f"/api/v1/graduation-demo?student_id={student_id}", None) for student_id in STUDENT_IDS),
    *(("GET", f"/api/v1/student-record?student_id={student_id}", None) for student_id in STUDENT_IDS),
    *(("POST", "/api/v1/demo-login", login_body(number)) for number, _, _ in DEMO_ACCOUNTS),
    ("GET", "/api/v1/campus-guide", None),
    ("GET", "/api/v1/campus-map", None),
    ("GET", "/api/v1/campus-map/notices", None),
    *(("GET", f"/api/v1/academic-calendar/{year}/{term}", None) for year, term in ACADEMIC_CALENDAR),
)


def in_lang(target, lang):
    return f"{target}{'&' if '?' in target else '?'}lang={lang}"


class ScreenLanguageEndpointTest(unittest.TestCase):
    def setUp(self):
        FictionalNotices().install(self)

    def call(self, method, target, body):
        return request(method, target, json_body=body) if body is not None else request(method, target)

    def test_english_and_chinese_answers_have_no_korean_except_school_text(self):
        for method, target, body in ENDPOINTS:
            for lang in LANGS:
                with self.subTest(target=target, body=body and body["student_number"], lang=lang):
                    resp = self.call(method, in_lang(target, lang), body)
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(korean_left(resp.json()), [])

    def test_the_notice_map_keeps_school_text_and_still_has_some(self):
        """예외 자리가 실제로 쓰이는지도 본다. 공지가 하나도 없으면 위 검사가 헛돈다."""

        for lang in LANGS:
            body = request("GET", in_lang("/api/v1/campus-map/notices", lang)).json()
            titles = [notice["title"] for pin in body["pins"] for notice in pin["notices"]]
            self.assertIn("가상 수강 안내", titles, lang)
            self.assertTrue(all(HANGUL.search(title) for title in titles), lang)

    def test_no_lang_and_korean_give_the_same_bytes(self):
        for method, target, body in ENDPOINTS:
            with self.subTest(target=target, body=body and body["student_number"]):
                plain = self.call(method, target, body)
                korean = self.call(method, in_lang(target, "ko"), body)
                self.assertEqual(plain.status, 200)
                self.assertEqual(korean.status, 200)
                self.assertEqual(steady(korean.body), steady(plain.body))

    def test_other_languages_change_only_the_korean_text(self):
        for method, target, body in ENDPOINTS:
            korean = self.call(method, target, body).json()
            for lang in LANGS:
                with self.subTest(target=target, body=body and body["student_number"], lang=lang):
                    other = self.call(method, in_lang(target, lang), body).json()
                    same_shape(self, korean, other)

    def test_unknown_lang_is_a_bad_request_with_the_fixed_message(self):
        for method, target, body in ENDPOINTS:
            for lang in REFUSED_LANGS:
                with self.subTest(target=target, lang=lang):
                    resp = self.call(method, in_lang(target, lang), body)
                    self.assertEqual(resp.status, 400)
                    self.assertEqual(resp.json(), BAD_REQUEST)
                    self.assertNotIn("set-cookie", resp.headers)

    def test_login_failures_keep_the_same_message_in_every_language(self):
        """로그인 실패 문구는 언어와 상관없이 같다. 화면은 이 문구를 보여 주지 않고 자기 번역을 쓴다."""

        refused = {"student_number": "20990002", "password": "가상 틀린 비밀번호"}
        expected = request("POST", "/api/v1/demo-login", json_body=refused)
        for lang in LANGS:
            resp = request("POST", in_lang("/api/v1/demo-login", lang), json_body=refused)
            self.assertEqual((resp.status, resp.json()), (expected.status, expected.json()), lang)

    def test_spot_checks_of_the_agreed_wording(self):
        """화면 사전과 맞춘 낱말 몇 개. 표 전체는 위 검사들이 본다."""

        students = {lang: {each["id"]: each for each in request("GET", f"/api/v1/demo-students?lang={lang}").json()["students"]}
                    for lang in LANGS}
        self.assertEqual(students["en"]["demo-d07"]["label"], "Fictional student D07")
        self.assertEqual(students["zh"]["demo-d07"]["label"], "虚拟学生 D07")
        self.assertEqual(students["hi"]["demo-d07"]["label"], "काल्पनिक छात्र D07")

        d07 = {lang: request("GET", f"/api/v1/graduation-demo?student_id=demo-d07&lang={lang}").json() for lang in LANGS}
        self.assertEqual(d07["en"]["profile"]["department"], "Computer Engineering")
        self.assertEqual(d07["zh"]["profile"]["department"], "计算机工程专业")
        self.assertEqual(d07["hi"]["profile"]["department"], "कंप्यूटर इंजीनियरिंग")
        en_courses = {row["code"]: row["name"] for section in d07["en"]["courses"]["sections"] for row in section["courses"]}
        self.assertEqual(en_courses.get("GA3006"), "Data Structure")

        pins = {lang: {pin["building"] for pin in request("GET", f"/api/v1/campus-map?lang={lang}").json()["pins"]}
                for lang in LANGS}
        self.assertIn("Student Union", pins["en"])
        self.assertIn("学生会馆", pins["zh"])
        self.assertIn("छात्र केंद्र", pins["hi"])

        calendar = request("GET", "/api/v1/academic-calendar/2027/1?lang=en").json()["events"]
        self.assertIn("Course registration (freshmen and transfer students)", [event["audience"] for event in calendar])


class BuildingNameTableTest(unittest.TestCase):
    """건물 이름 표는 지도 자료 파일 하나다. 화면과 서버가 같은 표를 쓴다."""

    def setUp(self):
        self.data = json.loads(MAP_DATA_FILE.read_text(encoding="utf-8"))

    def test_the_server_reads_the_file_the_page_downloads(self):
        served = TESTS_DIR.parent / "app" / "chat_web" / "assets" / "campus-map-data.json"
        self.assertEqual(MAP_DATA_FILE.resolve(), served.resolve())
        self.assertEqual(BUILDING_NAMES, {ko: (entry["en"], entry["zh"], entry["hi"]) for ko, entry in self.data["names"].items()})

    def test_every_building_on_the_map_has_a_name_in_every_language(self):
        drawn = {building["name"] for building in self.data["buildings"] if building["name"]}
        self.assertEqual(drawn - set(BUILDING_NAMES), set())
        self.assertEqual(set(MAP_BUILDING_NAMES) - set(BUILDING_NAMES), set())
        # 지도에 없는 이름은 부서 자리 「생활관(관리동)」의 관리동 하나뿐이다.
        self.assertEqual(set(BUILDING_NAMES) - drawn - set(MAP_BUILDING_NAMES), {"관리동"})
        for ko, entry in self.data["names"].items():
            with self.subTest(building=ko):
                self.assertEqual(set(entry), set(LANGS))
                for text in entry.values():
                    self.assertTrue(text.strip())
                    self.assertEqual(text, text.strip())
                    self.assertIsNone(HANGUL.search(text))

    def test_names_do_not_collide_so_the_page_can_find_the_building_back(self):
        """화면은 받은 이름으로 건물을 되찾는다. 두 건물이 한 이름을 쓰면 말풍선이 엉뚱한 건물에 붙는다."""

        for column, lang in enumerate(LANGS):
            names = [entry[column] for entry in BUILDING_NAMES.values()]
            self.assertEqual(len(names), len(set(names)), lang)
            self.assertEqual(set(names) & set(BUILDING_NAMES), set(), lang)

    def test_rooms_and_parts_follow_the_building_name(self):
        cases = {
            "학생회관 202호": ("Student Union, Room 202", "学生会馆 202室", "छात्र केंद्र, कमरा 202"),
            "본관 303호": ("Main Office, Room 303", "本馆 303室", "मुख्य भवन, कमरा 303"),
            "학생회관 B104": ("Student Union, Room B104", "学生会馆 B104室", "छात्र केंद्र, कमरा B104"),
            "학생회관 202-8호": ("Student Union, Room 202-8", "学生会馆 202-8室", "छात्र केंद्र, कमरा 202-8"),
            "도서관 4층": ("Library, Floor 4", "图书馆 4层", "पुस्तकालय, मंज़िल 4"),
            "생활관(관리동)": ("Dormitory (Dormitory Admin Bldg.)", "学生宿舍（宿舍管理楼）", "छात्रावास (छात्रावास प्रशासन भवन)"),
            "도서관": ("Library", "图书馆", "पुस्तकालय"),
        }
        for text, (en, zh, hi) in cases.items():
            with self.subTest(text=text):
                self.assertEqual(place_in_building(text, "en"), en)
                self.assertEqual(place_in_building(text, "zh"), zh)
                self.assertEqual(place_in_building(text, "hi"), hi)
                self.assertEqual(place_in_building(text, "ko"), text)
        # 표에 없는 건물과 다른 꼴의 글은 손대지 않는다.
        for text in ("가상 분화구관 1층", "가상관 101호", "학생회관 지하", "도서관 1·2층 복사실"):
            for lang in LANGS:
                self.assertEqual(place_in_building(text, lang), text)
        for lang in LANGS:
            self.assertEqual(building_name("가상관", lang), "가상관")


class ServerWordTablesTest(unittest.TestCase):
    """서버 번역 표가 실제 글과 맞물리는지 본다. 열쇠가 원문과 한 글자라도 다르면 번역이 조용히 빠진다."""

    def test_course_names_match_the_curriculum_table(self):
        self.assertEqual(set(COURSE_NAMES), set(COURSES))
        for code, (ko, en, zh) in COURSE_NAMES.items():
            with self.subTest(code=code):
                self.assertEqual(ko, COURSES[code].name)
                self.assertEqual(course_name(code, "ko"), COURSES[code].name)
                # 과목 이름은 힌디어로 옮기지 않는다. 수강신청 화면에서 찾을 수 있게 영어 이름을 쓴다.
                self.assertEqual((course_name(code, "en"), course_name(code, "zh"), course_name(code, "hi")), (en, zh, en))
                for text in (en, zh):
                    self.assertTrue(text.strip())
                    self.assertIsNone(HANGUL.search(text))
        # 팀이 지은 영어 이름은 교양 과목(LA)뿐이다. 전공 과목 영어는 교육과정 책자의 영문명이다.
        self.assertTrue(TEAM_ENGLISH_NAMES)
        self.assertTrue(all(code.startswith("LA") for code in TEAM_ENGLISH_NAMES))
        self.assertEqual({code for code in COURSES if code.startswith("LA")}, set(TEAM_ENGLISH_NAMES))

    def test_every_place_and_office_text_has_a_translation(self):
        for place in CAMPUS_PLACES:
            for lang in LANGS:
                with self.subTest(place=place.id, lang=lang):
                    self.assertEqual(korean_left(localize_place(place, lang).model_dump(mode="json")), [])
        for rule in OFFICE_RULES:
            for lang in LANGS:
                with self.subTest(office=rule.office.label, lang=lang):
                    self.assertEqual(korean_left(localize_office(rule.office, lang).model_dump(mode="json")), [])
        for board in BOARDS:
            self.assertIn(board.title, NOTICE_WORDS)

    def test_calendar_words_cover_every_event(self):
        for events in ACADEMIC_CALENDAR.values():
            for event in events:
                self.assertIn(event.audience, CALENDAR_WORDS)
                for source in event.sources:
                    self.assertIn(source.title, CALENDAR_WORDS)


SOURCES_DOC = TESTS_DIR.parent / "docs" / "OFFICIAL_SOURCES.md"
NAME_LINE = re.compile(r"^- (?P<ko>.+) — (?P<en>.+) · (?P<zh>.+) · (?P<hi>.+)$")


class NameSourceDocTest(unittest.TestCase):
    """출처 문서의 「화면 언어의 이름」이 건물 이름 표와 과목 이름 표와 맞는다. 어느 이름이 학교 것인지 문서가 밝힌다."""

    @classmethod
    def setUpClass(cls):
        text = SOURCES_DOC.read_text(encoding="utf-8")
        start = text.index("### 캠퍼스 건물 이름의 영어·중국어·힌디어")
        cls.buildings = text[start:text.index("### 과목 이름의 영어·중국어·힌디어")]
        cls.courses = text[text.index("### 과목 이름의 영어·중국어·힌디어"):text.index("## 쓸 때 주의할 점")]
        cls.official, _, cls.team = cls.buildings.partition("아래는 영문 캠퍼스 맵에 없는 건물이다.")

    @staticmethod
    def name_lines(text):
        return [NAME_LINE.match(line).groups() for line in text.splitlines() if line.startswith("- ")]

    def test_the_building_list_is_the_names_file_letter_for_letter(self):
        listed = self.name_lines(self.official) + self.name_lines(self.team)
        self.assertEqual(listed, [(ko, *names) for ko, names in BUILDING_NAMES.items()])

    def test_the_list_says_which_english_names_are_the_schools(self):
        # 학교 영어 이름은 영문 누리집 캠퍼스 맵의 17개이고, 나머지 영어와 중국어·힌디어 전부는 팀이 옮겼다.
        self.assertEqual(len(self.name_lines(self.official)), 17)
        self.assertIn("영문 누리집 캠퍼스 맵", self.official)
        self.assertIn("중국어와 힌디어는 팀이 옮겼다.", self.official)
        self.assertIn("영어와 중국어, 힌디어 모두 팀이 옮겼다.", self.team)
        self.assertIn("중국어와 힌디어 이름은 모두 팀이 옮겼다.", self.team)

    def test_the_course_list_names_every_team_english_course(self):
        self.assertIn("418~431쪽", self.courses)
        for code in TEAM_ENGLISH_NAMES:
            ko, en, _zh = COURSE_NAMES[code]
            with self.subTest(code=code):
                self.assertIn(f"{ko}({code}) {en}", self.courses)
        # 2023학년도 입학 가상 학생이 들은 종전 과목 가운데 팀이 옮긴 영어 이름.
        for code in curriculum_ce_2023.TEAM_ENGLISH_NAMES:
            course = curriculum_ce_2023.COURSES[code]
            with self.subTest(code=code):
                self.assertIn(f"{course.name}({code}) {course.en}", self.courses)
        self.assertIn("중국어 과목 이름은 모두 팀이 옮겼다.", self.courses)
        self.assertIn("힌디어 화면의 과목 이름은 영어 이름 그대로다.", self.courses)


if __name__ == "__main__":
    unittest.main()

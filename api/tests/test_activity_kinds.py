"""비교과 활동의 갈래마다 볼 곳을 돌려주는 주소(GET /api/v1/activity-kinds)를 확인하는 테스트.

- 갈래의 차례와 이름, 담당 부서의 누리집 주소, 세 언어.
- 공지를 고르는 규칙: 갈래의 낱말이 있고, 사람을 모으는 글이고, 비교과가 아닌 일(장학·수강 등)이 아니고, 두 달 안에 올라온 것.
- 학생이 무엇을 골랐는지는 받지 않는다. 공지를 받지 못해도 200이고 갈래와 부서는 그대로 나간다.

테스트는 학교 사이트에도 GitHub에도 요청을 보내지 않는다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_activity_kinds.py -v

"가상"이 붙은 제목·부서는 모두 지어낸 것이다. 실제 공지 문구는 테스트에 넣지 않는다.
"""

import pathlib
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

TESTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from pydantic import ValidationError

from asgi_harness import call_app
from app.api.v1 import activity_kinds as endpoint
from app.main import app
from app.schemas.activity_kinds import ActivityKindsResponse, ActivityOffice
from app.schemas.campus_notices import CampusNotice
from app.services import activity_kinds as service
from app.services.campus_notices import BOARDS, NoticeSnapshot, get_notice_feed


PATH = "/api/v1/activity-kinds"
TODAY = date(2099, 3, 10)
FETCHED = datetime(2099, 3, 10, 3, 0, tzinfo=timezone.utc)
PURPOSES = ["major", "career", "mind", "learning", "startup", "global", "volunteer"]
FIELDS = ["chip", "car", "robot", "vision", "ai", "energy", "material", "bio", "build", "defense"]
ORDER = [*PURPOSES, *FIELDS]


def notice(number, title, posted=TODAY, board="event", writer="가상 부서"):
    return CampusNotice(
        id=f"{board}-{number}", title=title,
        url=f"https://www.kumoh.ac.kr/ko/sub06_01_01_02.do?mode=view&articleNo={number}",
        board=board, category=None, writer=writer, posted_on=posted, sticky=False,
    )


def picked(key, *notices):
    kind = next(kind for kind in service.KINDS if kind.key == key)
    return [int(found.id.rsplit("-", 1)[1]) for found in service.notices_for(kind, notices, TODAY)]


class PickingTest(unittest.TestCase):
    def test_a_title_needs_a_word_of_the_kind_and_a_word_that_invites(self):
        self.assertEqual(picked("mind", notice(1, "가상 심리 검사 해석 특강 안내")), [1])
        self.assertEqual(picked("mind", notice(1, "가상 상담실 운영 시간 변경")), [])
        self.assertEqual(picked("mind", notice(1, "가상 체육 대회 참가 모집")), [])

    def test_spaces_and_letter_case_do_not_matter(self):
        self.assertEqual(picked("career", notice(1, "가상 현장 실습 참가 신청")), [1])
        self.assertEqual(picked("global", notice(1, "가상 TOEIC 강좌 신청")), [1])

    def test_words_of_other_business_are_left_out(self):
        for number, title in enumerate((
            "가상 창업 휴학 신청 안내", "가상 봉사 장학생 모집", "가상 취업자 수강 신청 안내", "가상 인공지능 대학원 신입생 모집",
            "가상 로봇 융합전공 학부생 모집",
        ), 1):
            with self.subTest(title=title):
                for kind in service.KINDS:
                    self.assertEqual(picked(kind.key, notice(number, title)), [])

    def test_a_startup_contest_is_not_a_major_contest(self):
        self.assertEqual(picked("major", notice(1, "가상 창업경진대회 모집"), notice(2, "가상 설계 경진대회 모집")), [2])
        self.assertEqual(picked("startup", notice(1, "가상 창업경진대회 모집"), notice(2, "가상 설계 경진대회 모집")), [1])

    def test_newest_first_three_at_most_and_nothing_older_than_two_months(self):
        rows = [notice(number, "가상 창업 캠프 모집", TODAY - timedelta(days=days))
                for number, days in ((1, 30), (2, 1), (3, 10), (4, 0), (5, service.MAX_AGE_DAYS + 1))]
        self.assertEqual(picked("startup", *rows), [4, 2, 3])
        self.assertEqual(picked("startup", notice(6, "가상 창업 캠프 모집", TODAY - timedelta(days=service.MAX_AGE_DAYS))), [6])
        self.assertEqual(picked("startup", rows[-1]), [])

    def test_a_field_finds_its_own_notices(self):
        """분야마다 제목 하나씩. 지어낸 제목이다."""

        titles = {
            "chip": "가상 반도체 공정 교육 신청", "car": "가상 자율주행 자작차 대회 참가", "robot": "가상 로봇 경진대회 모집",
            "vision": "가상 머신 비전 특강 안내", "ai": "가상 AI 활용 공모전 접수", "energy": "가상 이차전지 캠프 모집",
            "material": "가상 고분자 신소재 특강", "bio": "가상 의료기기 설계 교육 신청", "build": "가상 건축 설계 공모전", "defense": "가상 방위산업 설명회 개최",
        }
        self.assertEqual(list(titles), FIELDS)
        for key, title in titles.items():
            with self.subTest(key=key):
                self.assertEqual([other for other in FIELDS if picked(other, notice(1, title))], [key])

    def test_words_inside_other_words_do_not_make_a_field(self):
        """띄어쓰기를 없애고 견주므로, 다른 말에 숨은 낱말에 걸리지 않아야 한다. 지어낸 제목이다."""

        for number, title in enumerate((
            "가상 비전공자 대상 글쓰기 특강 신청", "가상 대학 비전 공모", "가상 무료로 보는 영화제 참가 모집", "가상 접수 소식 안내 프로그램",
            "가상 관광학과 교류 캠프 모집", "가상 본사 소재 기업 설명회", "가상 지방 산업 단지 설명회", "가상 전국 방문 봉사단 모집",
            "Virtual training camp 모집", "Question and answer 특강", "가상 자동차 등록 신청 안내", "가상 화학물질 안전 교육 신청",
            "가상 개인정보보호 교육 참여", "가상 에너지 절약 실천 공모", "가상 교내 건축물 점검 교육",
        ), 1):
            with self.subTest(title=title):
                self.assertEqual([key for key in FIELDS if picked(key, notice(number, title))], [])

    def test_gathering_students_for_a_class_is_not_course_registration(self):
        self.assertEqual(picked("chip", notice(1, "가상 반도체 교육 수강생 모집")), [1])
        self.assertEqual(picked("chip", notice(1, "가상 반도체 과목 수강 신청 안내")), [])

    def test_same_day_notices_keep_the_order_of_the_board(self):
        self.assertEqual(picked("volunteer", notice(9, "가상 봉사 모집"), notice(3, "가상 헌혈 참여")), [9, 3])


class TableTest(unittest.TestCase):
    def test_the_three_kinds_the_owner_named_come_first(self):
        self.assertEqual([kind.key for kind in service.KINDS], ORDER)
        self.assertEqual([kind.label for kind in service.KINDS[:3]], ["전공 역량", "진로 탐색", "심리 안정"])

    def test_the_four_fields_named_in_the_feedback_lead_the_second_group(self):
        self.assertEqual([kind.key for kind in service.KINDS if kind.group == "purpose"], PURPOSES)
        fields = [kind for kind in service.KINDS if kind.group == "field"]
        self.assertEqual([kind.key for kind in fields], FIELDS)
        self.assertEqual([kind.label for kind in fields[:4]], ["반도체", "자동차·모빌리티", "로보틱스", "비전·영상"])

    def test_every_field_has_a_department_to_visit(self):
        """분야의 이름이 제목에 든 공지는 드물다. 맞는 공지가 없어도 갈 곳이 있어야 한다."""

        for kind in service.KINDS:
            if kind.group == "field":
                with self.subTest(key=kind.key):
                    name, url = kind.office
                    self.assertRegex(name, "(전공|학과|학부)$")
                    self.assertRegex(url, r"^https://[a-z]+\.kumoh\.ac\.kr/[a-z]+/[a-z0-9_]+\.do$")

    def test_every_name_has_every_translation(self):
        for kind in service.KINDS:
            for text in (kind.label, *([kind.office[0]] if kind.office else [])):
                with self.subTest(text=text):
                    self.assertIn(text, service.WORDS)
                    for lang in ("en", "zh", "hi"):
                        self.assertNotEqual(service.WORDS(text, lang), text)

    def test_words_are_written_the_way_titles_are_compared(self):
        """제목은 띄어쓰기를 없앤 소문자로 견준다. 표의 낱말이 그 꼴이 아니면 영영 맞지 않는다."""

        words = [word for kind in service.KINDS for word in (*kind.words, *kind.not_words)]
        for word in (*words, *service.INVITING_WORDS, *service.OTHER_BUSINESS_WORDS):
            self.assertEqual(word, service._plain(word))

    def test_an_office_must_be_a_school_address(self):
        ActivityOffice(label="가상 센터", url="https://test.kumoh.ac.kr/", checked_on=TODAY)
        for url in ("http://consult.kumoh.ac.kr/", "https://kumoh.example.com/", "https://evilkumoh.ac.kr/", "https://a.kumoh.ac.kr/ b"):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                ActivityOffice(label="가상 센터", url=url, checked_on=TODAY)


class FakeFeed:
    boards = BOARDS

    def __init__(self, snapshot):
        self.snapshot = snapshot

    async def read(self):
        return self.snapshot

    def cached(self):
        return self.snapshot


class EndpointTest(unittest.TestCase):
    def use(self, *notices, status="ok"):
        fetched = None if status == "unavailable" else FETCHED
        feed = FakeFeed(NoticeSnapshot(status=status, fetched_at=fetched, notices=tuple(notices)))

        async def provide():
            return feed

        app.dependency_overrides[get_notice_feed] = provide
        self.addCleanup(app.dependency_overrides.pop, get_notice_feed, None)

    def get(self, query=""):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2099, 3, 10, 12, 0, tzinfo=tz)

        async def with_query(scope, receive, send):
            await app({**scope, "query_string": query.encode("ascii")}, receive, send)

        with patch.object(endpoint, "datetime", Clock):
            return call_app(with_query, "GET", PATH, allow_wait=True)

    def test_every_kind_comes_back_with_its_office_and_notices(self):
        self.use(notice(7, "가상 집단 상담 프로그램 신청", board="academic", writer="가상 상담실"))
        resp = self.get()
        self.assertEqual(resp.status, 200)
        body = resp.json()
        self.assertEqual((body["status"], body["fetched_at"]), ("ok", "2099-03-10T03:00:00Z"))
        self.assertEqual([kind["key"] for kind in body["kinds"]], ORDER)
        mind = body["kinds"][2]
        self.assertEqual(mind, {
            "key": "mind", "group": "purpose", "label": "심리 안정",
            "office": {"label": "학생상담센터", "url": "https://consult.kumoh.ac.kr/", "checked_on": "2026-12-28"},
            "notices": [{
                "id": "academic-7", "title": "가상 집단 상담 프로그램 신청",
                "url": "https://www.kumoh.ac.kr/ko/sub06_01_01_02.do?mode=view&articleNo=7",
                "board": "학사안내", "writer": "가상 상담실", "posted_on": "2099-03-10",
            }],
        })
        # 담당 부서의 누리집을 확인하지 못한 갈래는 비운다. 짐작한 주소를 넣지 않는다.
        self.assertIsNone(body["kinds"][1]["office"])
        self.assertEqual(body["kinds"][7], {
            "key": "chip", "group": "field", "label": "반도체",
            "office": {"label": "반도체시스템전공", "url": "https://see.kumoh.ac.kr/see/index.do", "checked_on": "2026-12-28"}, "notices": [],
        })

    def test_names_follow_the_language_and_titles_stay_korean(self):
        self.use(notice(7, "가상 집단 상담 프로그램 신청", writer="가상 상담실"))
        for lang, label, board in (("en", "Mental well-being", "Events"), ("zh", "心理健康", "活动公告"), ("hi", "मानसिक स्वास्थ्य", "कार्यक्रम")):
            with self.subTest(lang=lang):
                mind = self.get(f"lang={lang}").json()["kinds"][2]
                self.assertEqual((mind["label"], mind["notices"][0]["board"]), (label, board))
                self.assertEqual((mind["notices"][0]["title"], mind["notices"][0]["writer"]), ("가상 집단 상담 프로그램 신청", "가상 상담실"))
        self.assertEqual(self.get("lang=fr").status, 400)

    def test_without_a_list_the_kinds_and_offices_still_come_back(self):
        self.use(status="unavailable")
        resp = self.get()
        self.assertEqual(resp.status, 200)
        body = resp.json()
        self.assertEqual((body["status"], body["fetched_at"]), ("unavailable", None))
        self.assertEqual([kind["key"] for kind in body["kinds"]], ORDER)
        self.assertTrue(all(kind["notices"] == [] for kind in body["kinds"]))
        self.assertEqual([kind["key"] for kind in body["kinds"] if kind["office"] is None], ["career", "startup", "volunteer"])

    def test_the_choice_of_a_student_has_no_place_in_the_address(self):
        """고른 갈래는 브라우저에만 남는다. 주소가 받는 값은 언어 하나뿐이다."""

        operation = app.openapi()["paths"][PATH]["get"]
        self.assertEqual([parameter["name"] for parameter in operation["parameters"]], ["lang"])
        self.assertNotIn("requestBody", operation)

    def test_unavailable_cannot_carry_notices(self):
        with self.assertRaises(ValidationError):
            ActivityKindsResponse(status="unavailable", fetched_at=FETCHED, kinds=[])
        with self.assertRaises(ValidationError):
            ActivityKindsResponse(status="ok", fetched_at=None, kinds=[])


if __name__ == "__main__":
    unittest.main()

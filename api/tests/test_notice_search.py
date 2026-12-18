"""질문과 제목이 맞는 학교 공지를 찾아 주는 기능(POST /api/v1/notices/related)을 확인하는 테스트.

여기서는 네 가지를 본다.

- 고르는 규칙(`services/notice_search.py`): 주제 낱말, 띄어쓰기와 조사, 같은 뜻의 다른 말, 사람을 가리키는 말,
  다른 뜻의 낱말, 넓은 말, 표에 없는 긴 낱말, 영어·중국어 질문, 순서와 건수.
- 맞는 공지가 없으면 아무것도 돌려주지 않는다. 인사말, 흔한 말만 있는 질문, 주제가 다른 질문이 그렇다.
- 주소: 질문은 본문(JSON)으로만 받고, 맞는 공지가 없거나 목록이 없어도 200이다. 목록 읽기가 늦으면
  기다리지 않고 가지고 있던 목록으로 고른다.
- `NoticeFeed.cached()`는 어디에도 요청하지 않고 `read()`와 같은 기준으로 목록을 고른다.

테스트는 학교 사이트에도 GitHub에도 요청을 보내지 않는다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_notice_search.py -v

"가상"이 붙은 제목·부서는 모두 지어낸 것이다. 실제 공지 문구는 테스트에 넣지 않는다.
"""

import asyncio
import json
import logging
import pathlib
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

TESTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from pydantic import ValidationError

from asgi_harness import call_app
from app.api.v1 import related_notices as related_api
from app.main import VALIDATION_ERROR_MESSAGE, app
from app.schemas.campus_notices import CampusNotice, RelatedNotice, RelatedNoticesRequest, RelatedNoticesResponse
from app.services import notice_search
from app.services.campus_notices import (
    BOARDS,
    RELAY_OK_SECONDS,
    Board,
    NoticeFeed,
    NoticeSnapshot,
    get_notice_feed,
    relay_payload,
)
from app.services.notice_search import (
    AUDIENCES,
    FOREIGN_TOPICS,
    MAX_QUESTION_CHARS,
    MAX_RELATED,
    TOPICS,
    related_notices,
)


RELATED = "/api/v1/notices/related"
START = datetime(2099, 1, 1, 3, 0, tzinfo=timezone.utc)
SERVICE_LOG = logging.getLogger("app.services.campus_notices")


def setUpModule():
    """읽기 실패를 일부러 만드는 테스트가 있다. 그 경고가 테스트 출력에 섞이지 않게 꺼 둔다."""

    SERVICE_LOG.disabled = True


def tearDownModule():
    SERVICE_LOG.disabled = False


def notice(number, title, posted=date(2099, 1, 1), board="academic", writer="가상 교무과"):
    return CampusNotice(
        id=f"{board}-{number}", title=title,
        url=f"https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo={number}",
        board=board, category=None, writer=writer, posted_on=posted, sticky=False,
    )


def numbers(question, *notices, **options):
    """고른 공지의 글 번호. 순서도 본다."""

    return [int(found.id.rsplit("-", 1)[1]) for found in related_notices(question, notices, **options)]


class TopicWordTest(unittest.TestCase):
    def test_a_topic_word_finds_the_notice_whose_title_has_it(self):
        leave = notice(1, "가상 2099학년도 1학기 휴학 및 복학 신청 안내")
        other = notice(2, "가상 2099학년도 1학기 등록금 납부 안내")

        self.assertEqual(numbers("휴학 신청 언제까지야?", leave, other), [1])
        self.assertEqual(numbers("등록금은 언제 내?", leave, other), [2])

    def test_particles_and_endings_on_the_question_word_do_not_matter(self):
        leave = notice(1, "가상 휴학 신청 안내")

        for question in ("휴학은 어떻게 해?", "휴학하려면 뭐가 필요해?", "휴학을 하고 싶어요", "군휴학 서류"):
            with self.subTest(question=question):
                self.assertEqual(numbers(question, leave), [1])

    def test_spacing_differences_between_the_question_and_the_title_do_not_matter(self):
        joined = notice(1, "가상 1학기 수강신청 안내")
        spaced = notice(2, "가상 2학기 수강 신청 안내")

        self.assertEqual(sorted(numbers("수강 신청 기간", joined, spaced)), [1, 2])
        self.assertEqual(sorted(numbers("수강신청 기간", joined, spaced)), [1, 2])

    def test_a_students_word_finds_the_word_the_school_uses(self):
        dorm = notice(1, "가상 생활관 입사 안내")
        bus = notice(2, "가상 통학버스 운행 시간표 안내")
        work = notice(3, "가상 국가근로장학생 모집")

        self.assertEqual(numbers("기숙사 신청 언제 해?", dorm, bus, work), [1])
        self.assertEqual(numbers("셔틀 어디서 타?", dorm, bus, work), [2])
        self.assertEqual(numbers("근로 하고 싶어", dorm, bus, work), [3])

    def test_a_two_letter_word_is_found_only_at_the_start_of_a_question_word(self):
        back = notice(1, "가상 복학 신청 안내")

        self.assertEqual(numbers("복학 언제 해?", back), [1])
        self.assertEqual(numbers("반복학습 프로그램 있어?", back), [])

    def test_a_word_for_people_is_not_the_topic(self):
        # "복학생 대상 …"은 복학 공지가 아니고, "복학생"이 든 질문도 복학을 묻는 것이 아니다.
        back = notice(1, "가상 복학 신청 안내")
        people = notice(2, "가상 복학생 대상 적응 프로그램 안내")
        alumni = notice(3, "가상 졸업생 대상 평생교육 안내")
        ceremony = notice(4, "가상 졸업식 안내")

        self.assertEqual(numbers("복학 신청 기간", back, people), [1])
        self.assertEqual(numbers("복학생은 뭘 해야 해?", back, people), [])
        self.assertEqual(numbers("졸업 언제 해?", alumni, ceremony), [4])

    def test_a_word_with_another_meaning_is_not_the_topic(self):
        change = notice(1, "가상 전과(부) 신청 안내")
        grades = notice(2, "가상 전과목 성적 공시 안내")

        self.assertEqual(numbers("전과 신청 언제 해?", change, grades), [1])
        self.assertEqual(numbers("전과목 평균은 어디서 봐?", change), [])

    def test_a_word_that_hides_inside_other_words_must_be_a_whole_title_word(self):
        # "성적"은 성적장학생·성적표 속에도 있다. 제목의 낱말과 통째로 같을 때만 성적 공지다.
        scholarship = notice(1, "가상 성적우수장학생 선발 결과 안내")
        grades = notice(2, "가상 1학기 성적 확인 및 이의신청 안내")

        self.assertEqual(numbers("성적 언제 나와?", scholarship, grades), [2])
        self.assertEqual(numbers("성적 언제 나와?", scholarship), [])
        self.assertEqual(numbers("성적장학금 받으려면?", scholarship, grades), [1])

    def test_the_wide_word_is_used_only_when_no_notice_has_the_exact_one(self):
        basket = notice(1, "가상 수강꾸러미 신청 안내")
        register = notice(2, "가상 수강신청 안내")

        self.assertEqual(numbers("수강꾸러미 언제 담아?", basket, register), [1])
        self.assertEqual(numbers("수강꾸러미 언제 담아?", register), [2])

    def test_every_topic_names_title_words_and_foreign_phrases_point_at_topics(self):
        for key, needles in TOPICS.items():
            with self.subTest(key=key):
                self.assertGreaterEqual(len(key), 2)
                self.assertEqual(key, key.strip().casefold())
                self.assertTrue(needles)
                self.assertTrue(any(not needle.startswith("~") for needle in needles), "넓은 말만 있으면 안 된다")
                for needle in needles:
                    self.assertGreaterEqual(len(needle.lstrip("~^=")), 2)
        for phrase, key in FOREIGN_TOPICS:
            with self.subTest(phrase=phrase):
                self.assertIn(key, TOPICS)
                self.assertEqual(phrase, phrase.casefold())
        for needles in AUDIENCES.values():
            self.assertTrue(needles)


class LongWordTest(unittest.TestCase):
    def test_a_long_word_outside_the_table_matches_at_the_edge_of_a_title_word(self):
        moving = notice(1, "가상 전입신고 지원금 안내")
        contest = notice(2, "가상 창업아이디어 경진대회 참가자 모집")

        self.assertEqual(numbers("전입신고 하면 혜택 있어?", moving, contest), [1])
        self.assertEqual(numbers("경진대회 나가고 싶어", moving, contest), [2])

    def test_two_spaced_words_are_also_tried_joined(self):
        rule = notice(1, "가상 유학생 관리지침 개정 안내")

        self.assertEqual(numbers("유학생 관리 지침", rule), [1])

    def test_short_words_and_common_words_do_not_match(self):
        program = notice(1, "가상 프로그램 참여 신청 안내")
        fee = notice(2, "가상 납부 안내")

        for question in ("프로그램 신청 방법", "신청 기간 알려줘", "납부 어디서 해?", "안내 좀 해줘", "신청기간이 언제야"):
            with self.subTest(question=question):
                self.assertEqual(numbers(question, program, fee), [])

    def test_a_word_for_who_it_is_for_does_not_pick_a_notice_by_itself(self):
        freshmen = notice(1, "가상 신입생 오리엔테이션 안내")

        self.assertEqual(numbers("신입생인데 뭐부터 해야 해?", freshmen), [])
        self.assertEqual(numbers("오리엔테이션 언제야?", freshmen), [1])


class NothingToShowTest(unittest.TestCase):
    NOTICES = (
        notice(1, "가상 휴학 및 복학 신청 안내"),
        notice(2, "가상 생활관 입사 안내"),
        notice(3, "가상 국가장학금 신청 안내"),
    )

    def test_greetings_and_questions_on_other_things_show_nothing(self):
        for question in ("안녕", "고마워", "너는 누구야?", "오늘 날씨 어때?", "점심 메뉴 추천", "학사경고 기준이 뭐야?",
                         "재수강은 몇 번까지 돼?", "What is the weather today?", "你好"):
            with self.subTest(question=question):
                self.assertEqual(numbers(question, *self.NOTICES), [])

    def test_blank_questions_and_an_empty_list_show_nothing(self):
        self.assertEqual(numbers("", *self.NOTICES), [])
        self.assertEqual(numbers("   \n", *self.NOTICES), [])
        self.assertEqual(numbers("?!…", *self.NOTICES), [])
        self.assertEqual(numbers("휴학 신청"), [])

    def test_only_the_start_of_a_very_long_question_is_read(self):
        padding = "가" * MAX_QUESTION_CHARS

        self.assertEqual(numbers("휴학 " + padding, *self.NOTICES), [1])
        self.assertEqual(numbers(padding + " 휴학", *self.NOTICES), [])


class OrderTest(unittest.TestCase):
    def test_at_most_three_come_back_newest_first(self):
        found = [notice(day, f"가상 장학금 안내 {day}", posted=date(2099, 1, day)) for day in (3, 1, 5, 2, 4)]

        self.assertEqual(MAX_RELATED, 3)
        self.assertEqual(numbers("장학금 신청하고 싶어", *found), [5, 4, 3])
        self.assertEqual(numbers("장학금 신청하고 싶어", *found, limit=1), [5])

    def test_a_notice_that_matches_more_of_the_question_wins_alone(self):
        both = notice(1, "가상 계절학기 수강신청 안내", posted=date(2099, 1, 1))
        one = notice(2, "가상 1학기 수강신청 안내", posted=date(2099, 1, 9))

        self.assertEqual(numbers("계절학기 수강신청 언제야?", both, one), [1])
        self.assertEqual(numbers("수강신청 언제야?", both, one), [2, 1])

    def test_the_exact_long_word_wins_over_the_topic_inside_it(self):
        review = notice(1, "가상 졸업예정자 졸업사정 결과 확인 안내", posted=date(2099, 1, 1))
        ceremony = notice(2, "가상 학위수여식 안내", posted=date(2099, 1, 9))

        self.assertEqual(numbers("졸업사정 결과 확인", review, ceremony), [1])
        self.assertEqual(numbers("졸업사정 결과 확인", ceremony), [2])

    def test_a_topic_from_the_table_goes_before_a_long_word_only_match(self):
        leave = notice(1, "가상 휴학 연장 신청 안내", posted=date(2099, 1, 1))
        term = notice(2, "가상 연장학기 등록 안내", posted=date(2099, 1, 9))

        self.assertEqual(numbers("휴학 연장학기 문의", leave, term), [1])

    def test_who_it_is_for_and_shared_words_set_the_order_inside_the_kept_ones(self):
        everyone = notice(1, "가상 생활관 입사 안내", posted=date(2099, 1, 9))
        freshmen = notice(2, "가상 신입생 생활관 선발 공고", posted=date(2099, 1, 1))
        letter = notice(3, "가상 장학금 추천서 제출 안내", posted=date(2099, 1, 1))
        result = notice(4, "가상 장학금 선발 결과 안내", posted=date(2099, 1, 9))

        self.assertEqual(numbers("신입생 기숙사 선발 공고 있어?", everyone, freshmen), [2, 1])
        self.assertEqual(numbers("기숙사 언제 들어가?", everyone, freshmen), [1, 2])
        # 질문과 같은 낱말("추천서")이 제목에 있는 공지가 더 새 공지보다 앞에 온다.
        self.assertEqual(numbers("장학금 받으려면 추천서 필요해?", letter, result), [3, 4])
        # 붙여 읽은 두 낱말("장학금추천서")까지 맞는 공지가 있으면 그 공지만 남는다.
        self.assertEqual(numbers("장학금 추천서를 내야 해", letter, result), [3])

    def test_a_title_that_names_the_topic_goes_before_one_matched_by_a_wider_word(self):
        workers = notice(1, "가상 근로장학생 모집", posted=date(2099, 1, 9))
        grant = notice(2, "가상 장학금 시행 안내", posted=date(2099, 1, 1))

        # 둘 다 「장학」으로 맞지만, 물은 낱말이 제목에 그대로 있는 공지가 더 새 공지보다 앞이다.
        self.assertEqual(numbers("장학금 어떻게 받아?", workers, grant), [2, 1])
        # 외국어 질문에는 제목과 겹치는 낱말이 없으므로 이 순서가 없으면 새 공지가 앞에 온다.
        self.assertEqual(numbers("How do I apply for a scholarship?", workers, grant), [2, 1])
        self.assertEqual(numbers("怎么申请奖学金？", workers, grant), [2, 1])
        # 주제 낱말이 어느 제목에도 그대로 없으면 새 공지부터다.
        self.assertEqual(numbers("근로 하고 싶어", workers, notice(3, "가상 국가근로 안내")), [1, 3])

    def test_the_given_list_is_not_changed_and_the_notices_come_back_as_they_were(self):
        found = [notice(1, "가상 휴학 안내"), notice(2, "가상 복학 안내")]
        before = list(found)

        picked = related_notices("휴학 문의", found)

        self.assertEqual(found, before)
        self.assertIs(picked[0], found[0])


class ForeignQuestionTest(unittest.TestCase):
    NOTICES = (
        notice(1, "가상 휴학 및 복학 신청 안내"),
        notice(2, "가상 생활관 입사 안내"),
        notice(3, "가상 통학버스 운행 안내"),
        notice(4, "가상 국가장학금 신청 안내"),
    )

    def test_english_and_chinese_questions_are_matched_through_the_korean_word(self):
        for question, expected in (
            ("How do I apply for a leave of absence?", [1]),
            ("When is the dormitory application?", [2]),
            ("Where is the shuttle bus stop?", [3]),
            ("scholarship application", [4]),
            ("休学申请什么时候开始?", [1]),
            ("宿舍申请", [2]),
            ("奖学金怎么申请", [4]),
        ):
            with self.subTest(question=question):
                self.assertEqual(numbers(question, *self.NOTICES), expected)

    def test_an_english_phrase_is_matched_from_the_start_of_a_word_only(self):
        self.assertEqual(numbers("Is there a random question?", *self.NOTICES), [])  # "dorm" in "random"
        self.assertEqual(numbers("Tell me a joke", *self.NOTICES), [])

    def test_full_width_letters_and_capitals_read_the_same(self):
        test = notice(1, "가상 교내 TOEIC 모의시험 안내")

        for question in ("토익 시험 할인돼?", "TOEIC 할인", "ＴＯＥＩＣ 일정"):
            with self.subTest(question=question):
                self.assertEqual(numbers(question, test), [1])


class FakeFeed:
    """공지 목록 자리에 끼우는 가짜. `read`를 멈춰 둘 수 있고, 불린 횟수를 센다."""

    boards = BOARDS

    def __init__(self, snapshot, held=None, gate=None, error=None):
        # gate(asyncio.Event)를 주면 그것이 열릴 때까지 `read`가 끝나지 않는다.
        self.snapshot, self.held, self.gate, self.error = snapshot, held, gate, error
        self.reads = self.cached_reads = self.finished_reads = 0

    async def read(self):
        self.reads += 1
        if self.gate is not None:
            await self.gate.wait()
        self.finished_reads += 1
        if self.error is not None:
            raise self.error
        return self.snapshot

    def cached(self):
        self.cached_reads += 1
        return self.held if self.held is not None else self.snapshot


def snapshot(*notices, status="ok"):
    return NoticeSnapshot(status=status, fetched_at=START, notices=tuple(notices))


NOTHING = NoticeSnapshot(status="unavailable", fetched_at=None, notices=())


class RelatedNoticesEndpointTest(unittest.TestCase):
    NOTICES = (
        notice(11, "가상 휴학 및 복학 신청 안내", posted=date(2099, 1, 4), writer="가상 학사팀"),
        notice(21, "가상 생활관 입사 안내", posted=date(2099, 1, 3), board="general", writer="가상 생활관"),
        notice(31, "가상 창업 특강 안내", posted=date(2099, 1, 2), board="event", writer="가상 창업팀"),
    )

    def use(self, feed):
        async def provide():
            return feed

        app.dependency_overrides[get_notice_feed] = provide
        self.addCleanup(app.dependency_overrides.pop, get_notice_feed, None)
        return feed

    def ask(self, question):
        return call_app(app, "POST", RELATED, json_body={"question": question}, allow_wait=True)

    def test_matching_notices_come_back_with_title_board_name_writer_date_and_address(self):
        self.use(FakeFeed(snapshot(*self.NOTICES)))

        resp = self.ask("휴학 신청 언제까지야?")

        self.assertEqual(resp.status, 200)
        self.assertTrue(resp.headers.get("content-type", "").startswith("application/json"))
        self.assertEqual(resp.json(), {
            "status": "ok",
            "fetched_at": "2099-01-01T03:00:00Z",
            "notices": [{
                "id": "academic-11", "title": "가상 휴학 및 복학 신청 안내",
                "url": "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo=11",
                "board": "학사안내", "writer": "가상 학사팀", "posted_on": "2099-01-04",
            }],
        })

    def test_each_board_is_named_by_its_title(self):
        self.use(FakeFeed(snapshot(*self.NOTICES)))
        titles = {board.key: board.title for board in BOARDS}

        self.assertEqual(self.ask("기숙사 신청").json()["notices"][0]["board"], titles["general"])
        self.assertEqual(self.ask("창업 특강 듣고 싶어").json()["notices"][0]["board"], titles["event"])

    def test_no_match_is_an_empty_list_not_an_error(self):
        self.use(FakeFeed(snapshot(*self.NOTICES)))

        resp = self.ask("오늘 날씨 어때?")

        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.json(), {"status": "ok", "fetched_at": "2099-01-01T03:00:00Z", "notices": []})

    def test_an_older_list_is_still_searched_and_says_stale(self):
        self.use(FakeFeed(snapshot(*self.NOTICES, status="stale")))

        body = self.ask("휴학 신청").json()

        self.assertEqual(body["status"], "stale")
        self.assertEqual([found["id"] for found in body["notices"]], ["academic-11"])

    def test_without_a_list_the_answer_is_still_200_and_empty(self):
        self.use(FakeFeed(NOTHING))

        resp = self.ask("휴학 신청")

        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.json(), {"status": "unavailable", "fetched_at": None, "notices": []})

    def test_a_slow_read_is_not_waited_for_and_the_list_already_held_is_used(self):
        async def scenario():
            feed = FakeFeed(snapshot(), held=snapshot(*self.NOTICES, status="stale"), gate=asyncio.Event())
            with patch.object(related_api, "READ_BUDGET_SECONDS", 0.01):
                # 읽기를 끝까지 기다리는 코드라면 여기서 멈춘다. 멈춘 채 두지 않고 5초 뒤 실패로 끝낸다.
                body = await asyncio.wait_for(
                    related_api.post_related_notices(RelatedNoticesRequest(question="휴학 신청"), feed), timeout=5
                )
            waiting = (feed.reads, feed.finished_reads, feed.cached_reads, len(related_api._reading))
            # 두고 온 읽기는 끊기지 않고 끝까지 돈다. 다음 요청이 그 결과를 쓴다.
            feed.gate.set()
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            return body, waiting, (feed.finished_reads, len(related_api._reading))

        body, waiting, after = asyncio.run(scenario())

        self.assertEqual(body.status, "stale")
        self.assertEqual([found.id for found in body.notices], ["academic-11"])
        self.assertEqual(waiting, (1, 0, 1, 1))
        self.assertEqual(after, (1, 0))

    def test_a_read_that_fails_falls_back_to_the_list_already_held(self):
        feed = self.use(FakeFeed(NOTHING, held=snapshot(*self.NOTICES), error=RuntimeError("가상 읽기 실패")))

        resp = self.ask("기숙사 신청")

        self.assertEqual(resp.status, 200)
        self.assertEqual([found["id"] for found in resp.json()["notices"]], ["general-21"])
        self.assertEqual((feed.reads, feed.cached_reads), (1, 1))

    def test_the_question_must_be_text_in_the_body(self):
        feed = self.use(FakeFeed(snapshot(*self.NOTICES)))

        for body in ({}, {"question": ""}, {"question": "   "}, {"question": 7}, {"question": None},
                     {"question": "가" * 2001}, ["휴학"], "휴학"):
            with self.subTest(body=body):
                resp = call_app(app, "POST", RELATED, json_body=body, allow_wait=True)
                self.assertEqual(resp.status, 400)
                self.assertEqual(resp.json(), {"detail": VALIDATION_ERROR_MESSAGE})
        broken = call_app(app, "POST", RELATED, raw_body=b"{question", headers={"content-type": "application/json"},
                          allow_wait=True)
        self.assertEqual(broken.status, 400)
        self.assertEqual(feed.reads, 0)

    def test_only_post_is_allowed_so_the_question_never_rides_in_the_address(self):
        self.use(FakeFeed(snapshot(*self.NOTICES)))

        for method in ("GET", "PUT", "DELETE"):
            with self.subTest(method=method):
                self.assertEqual(call_app(app, method, RELATED, allow_wait=True).status, 405)
        methods = [route.methods for route in app.routes if getattr(route, "path", None) == RELATED]
        self.assertEqual(methods, [{"POST"}])

    def test_the_question_is_not_written_to_the_log(self):
        self.use(FakeFeed(snapshot(*self.NOTICES)))

        with self.assertNoLogs("app", level="DEBUG"):
            self.assertEqual(self.ask("휴학 신청 가상비밀낱말").status, 200)
        source = pathlib.Path(related_api.__file__).read_text(encoding="utf-8") + \
            pathlib.Path(notice_search.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import logging", source)
        self.assertNotIn("print(", source)

    def test_the_search_does_not_call_the_model_or_the_network(self):
        # 공지 제목은 답을 쓰는 모델에게 가지 않는다. 고르는 코드는 표준 라이브러리와 공지 자료 모양만 쓴다.
        source = pathlib.Path(notice_search.__file__).read_text(encoding="utf-8")
        imports = [line for line in source.splitlines() if line.startswith(("import ", "from "))]

        self.assertEqual(imports, [
            "from __future__ import annotations", "import re", "from collections.abc import Iterable, Sequence",
            "from dataclasses import dataclass", "from unicodedata import normalize",
            "from app.schemas.campus_notices import CampusNotice",
        ])


class RelatedNoticesSchemaTest(unittest.TestCase):
    def found(self, **changes):
        fields = {"id": "academic-1", "title": "가상 공지", "url": "https://www.kumoh.ac.kr/ko/sub.do?articleNo=1",
                  "board": "학사안내", "writer": "가상 교무과", "posted_on": date(2099, 1, 1)}
        return RelatedNotice(**{**fields, **changes})

    def test_addresses_must_be_official_and_fields_are_fixed(self):
        self.found()
        for changes in ({"url": "https://example.invalid/notice"}, {"url": "http://www.kumoh.ac.kr/ko/sub.do"},
                        {"url": "https://www.kumoh.ac.kr/ko/sub.do ?a=1"}, {"title": " "}, {"writer": ""},
                        {"board": ""}, {"body": "가상 본문"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValidationError):
                    self.found(**changes)

    def test_unavailable_means_empty_and_a_served_list_needs_its_time(self):
        RelatedNoticesResponse(status="unavailable", fetched_at=None, notices=[])
        RelatedNoticesResponse(status="ok", fetched_at=START, notices=[self.found()])
        with self.assertRaises(ValidationError):
            RelatedNoticesResponse(status="unavailable", fetched_at=None, notices=[self.found()])
        with self.assertRaises(ValidationError):
            RelatedNoticesResponse(status="unavailable", fetched_at=START, notices=[])
        with self.assertRaises(ValidationError):
            RelatedNoticesResponse(status="ok", fetched_at=None, notices=[])
        with self.assertRaises(ValidationError):
            RelatedNoticesResponse(status="fresh", fetched_at=START, notices=[])

    def test_the_question_is_kept_as_typed_but_blank_or_too_long_is_refused(self):
        self.assertEqual(RelatedNoticesRequest(question="  휴학 신청  ").question, "  휴학 신청  ")
        for question in ("", " \n\t", "가" * 2001):
            with self.subTest(length=len(question)):
                with self.assertRaises(ValidationError):
                    RelatedNoticesRequest(question=question)


class Clock:
    def __init__(self):
        self.seconds = 1000.0

    def __call__(self):
        return self.seconds

    def now(self):
        return START + timedelta(seconds=self.seconds - 1000.0)


class CachedListTest(unittest.TestCase):
    """`NoticeFeed.cached()`는 요청 없이, `read()`가 방금 돌려준 것과 같은 목록을 돌려준다."""

    FIRST = Board("first", "가상 첫 게시판", "https://www.kumoh.ac.kr/ko/first_board.do")

    def feed(self, relay_text=None):
        self.clock = Clock()
        self.requests = []

        async def site(url):
            self.requests.append(url)
            raise OSError("가상 연결 실패")

        async def relay():
            self.requests.append("relay")
            if relay_text is None:
                raise OSError("가상 연결 실패")
            return relay_text

        return NoticeFeed(site, boards=(self.FIRST,), clock=self.clock, now=self.clock.now, relay=relay)

    def uploaded(self, read_at):
        found = CampusNotice(
            id="first-7", title="가상 올려 둔 공지", url=f"{self.FIRST.url}?mode=view&articleNo=7", board="first",
            category=None, writer="가상 교무과", posted_on=date(2099, 1, 1), sticky=False,
        )
        return json.dumps(relay_payload((found,), read_at), ensure_ascii=False)

    def run_read(self, feed):
        return asyncio.run(feed.read())

    def test_before_anything_is_read_there_is_nothing_and_nothing_is_requested(self):
        feed = self.feed()

        held = feed.cached()

        self.assertEqual((held.status, held.fetched_at, held.notices), ("unavailable", None, ()))
        self.assertEqual(self.requests, [])

    def test_after_a_read_the_same_list_comes_back_without_a_request(self):
        read_at = START - timedelta(seconds=60)
        feed = self.feed(self.uploaded(read_at))
        served = self.run_read(feed)
        asked = list(self.requests)

        held = feed.cached()

        self.assertEqual(served.status, "ok")
        self.assertEqual(held, served)
        self.assertEqual(self.requests, asked)

    def test_an_uploaded_list_older_than_two_hours_is_held_as_stale(self):
        read_at = START - timedelta(seconds=RELAY_OK_SECONDS + 60)
        feed = self.feed(self.uploaded(read_at))
        served = self.run_read(feed)
        asked = list(self.requests)

        held = feed.cached()

        self.assertEqual(served.status, "stale")
        self.assertEqual((held.status, held.fetched_at), ("stale", read_at))
        self.assertEqual([found.id for found in held.notices], ["first-7"])
        self.assertEqual(self.requests, asked)


if __name__ == "__main__":
    unittest.main()

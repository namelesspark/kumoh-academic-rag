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


def focus(question, title):
    """제목 하나가 질문의 주제를 얼마나 바로 다루는지(2, 1, 0)."""

    read = notice_search._read(question)
    asked = frozenset(notice_search._GROUP_OF[key] for key in read.topics)
    return notice_search._focus(read, notice_search._title(title), asked)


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

    def test_the_hangul_middle_dot_splits_words_like_the_other_dots(self):
        for dot in ("·", "ㆍ", "・", "/", ","):
            with self.subTest(dot=dot):
                both = notice(1, f"가상 2099학년도 1학기 휴학{dot}복학 신청 안내")
                self.assertEqual(numbers("복학 신청은 언제 해?", both), [1])
                self.assertEqual(numbers("휴학 신청은 언제 해?", both), [1])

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

    def test_questions_about_food_show_only_notices_about_cafeterias(self):
        """식단은 채팅이 답한다. 기숙사 저녁을 물은 답에 입사 안내가 붙지 않게 한다."""
        closing = notice(4, "가상 생활관 식당 운영 시간 변경 안내")
        for question in ("내일 기숙사 저녁 뭐야?", "what's for dinner at the dorm", "明天宿舍晚饭是什么？", "कल हॉस्टल का डिनर क्या है", "12월 29일 · 기숙사 식당 · 저녁 · 식단"):
            with self.subTest(question=question):
                self.assertEqual(numbers(question, *self.NOTICES), [])
                self.assertEqual(numbers(question, *self.NOTICES, closing), [4])
        self.assertIn(2, numbers("기숙사 입사 신청 언제야?", *self.NOTICES, closing))  # 다른 질문은 전과 같다.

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
        # 「연장학기」 속의 「장학」은 장학금이 아니다.
        self.assertEqual(numbers("장학금 신청하고 싶어", term), [])
        self.assertEqual(numbers("장학금 신청하고 싶어", term, notice(3, "가상 장학금 신청 안내")), [3])

    def test_who_it_is_for_and_shared_words_set_the_order_inside_the_kept_ones(self):
        everyone = notice(1, "가상 생활관생 선발 안내", posted=date(2099, 1, 9))
        freshmen = notice(2, "가상 신입생 생활관 선발 공고", posted=date(2099, 1, 1))
        letter = notice(3, "가상 장학금 추천서 제출 안내", posted=date(2099, 1, 1))
        result = notice(4, "가상 장학금 선발 결과 안내", posted=date(2099, 1, 9))

        self.assertEqual(numbers("신입생 기숙사 선발 공고 있어?", everyone, freshmen), [2, 1])
        self.assertEqual(numbers("기숙사 언제 들어가?", everyone, freshmen), [1, 2])
        # 질문과 같은 낱말("추천서")이 제목에 있는 공지가 더 새 공지보다 앞에 온다.
        self.assertEqual(numbers("장학금 받으려면 추천서 필요해?", letter, result), [3, 4])
        # 붙여 읽은 두 낱말("장학금추천서")까지 맞는 공지가 있으면 그 공지만 남는다.
        self.assertEqual(numbers("장학금 추천서를 내야 해", letter, result), [3])

    def test_a_title_that_names_the_topic_goes_before_one_matched_by_another_word(self):
        hall = notice(1, "가상 생활관생 선발 안내", posted=date(2099, 1, 9))
        dorm = notice(2, "가상 기숙사생 선발 안내", posted=date(2099, 1, 1))

        # 둘 다 기숙사 공지다. 물은 낱말이 제목에 그대로 있는 공지가 더 새 공지보다 앞이다.
        self.assertEqual(numbers("기숙사 언제 들어가?", hall, dorm), [2, 1])
        self.assertEqual(numbers("생활관 언제 들어가?", hall, dorm), [1, 2])
        # 주제 낱말이 어느 제목에도 그대로 없으면 새 공지부터다.
        workers = notice(3, "가상 근로장학생 모집", posted=date(2099, 1, 9))
        self.assertEqual(numbers("근로 하고 싶어", workers, notice(4, "가상 국가근로 안내")), [3, 4])

    def test_the_given_list_is_not_changed_and_the_notices_come_back_as_they_were(self):
        found = [notice(1, "가상 휴학 안내"), notice(2, "가상 복학 안내")]
        before = list(found)

        picked = related_notices("휴학 문의", found)

        self.assertEqual(found, before)
        self.assertIs(picked[0], found[0])


class FocusOrderTest(unittest.TestCase):
    """남은 공지 가운데 질문의 주제를 바로 다루는 공지가 앞에 온다. 고르는 공지는 바뀌지 않는다."""

    SELECTION = notice(1, "가상 2099-1학기 생활관생 선발 안내(재학생, 복학생)", posted=date(2099, 1, 1))
    CAFETERIA = notice(2, "가상 생활관(가상관) 식당 근로장학생 추가 모집", posted=date(2099, 1, 9))

    def test_a_notice_about_another_matter_goes_after_the_ones_about_the_topic(self):
        # 기숙사를 물었다. 식당 근로장학생 모집은 더 새 공지여도 선발 안내 뒤다. 빠지지는 않는다.
        self.assertEqual(numbers("기숙사 신청 언제 해?", self.CAFETERIA, self.SELECTION), [1, 2])
        self.assertEqual(numbers("When is the dormitory application?", self.CAFETERIA, self.SELECTION), [1, 2])
        self.assertEqual(numbers("宿舍申请", self.CAFETERIA, self.SELECTION), [1, 2])
        self.assertEqual(numbers("기숙사 신청 언제 해?", self.CAFETERIA), [2])

        bus = notice(3, "가상 통학버스 동계 계절학기 및 방학 기간 운행 안내", posted=date(2099, 1, 9))
        course = notice(4, "가상 겨울 계절수업 개설과목 및 수강신청 안내", posted=date(2099, 1, 1))
        self.assertEqual(numbers("계절학기 듣고 싶어요", bus, course), [4, 3])
        self.assertEqual(numbers("통학버스 방학에도 다녀?", bus, course), [3])

    def test_the_same_notice_is_about_the_topic_when_that_topic_is_asked(self):
        # 근로장학을 물으면 식당 근로장학생 모집이 바로 그 공지다. 생활관이라는 말이 있다고 뒤로 가지 않는다.
        older = notice(3, "가상 방학 중 근로장학생 선발 알림", posted=date(2099, 1, 1))

        self.assertEqual(numbers("근로장학생 하고 싶어", self.CAFETERIA, older), [2, 3])
        self.assertEqual(focus("근로장학생 하고 싶어", self.CAFETERIA.title), 2)
        self.assertEqual(focus("기숙사 신청 언제 해?", self.CAFETERIA.title), 0)

    def test_work_study_is_another_matter_for_a_scholarship_question(self):
        workers = notice(1, "가상 국가근로장학금 근로장학생 선발 안내", posted=date(2099, 1, 9))
        grant = notice(2, "가상 교내 성적장학생 선발 안내", posted=date(2099, 1, 1))

        # 「근로장학생」에도 「장학」이 들어 있지만, 장학금을 물은 사람에게는 다른 일이다.
        self.assertEqual(numbers("장학금 신청하고 싶어", workers, grant), [2, 1])
        self.assertEqual(numbers("How do I apply for a scholarship?", workers, grant), [2, 1])
        self.assertEqual(numbers("怎么申请奖学金？", workers, grant), [2, 1])
        # 반대로 근로장학을 물으면 근로장학 공지만 남는다.
        self.assertEqual(numbers("국가근로 신청", workers, grant), [1])

    def test_topics_one_notice_handles_together_are_not_another_matter(self):
        both = notice(1, "가상 2099학년도 1학기 휴학·복학 신청(1차) 안내", posted=date(2099, 1, 9))
        leave = notice(2, "가상 2098학년도 2학기 휴학 신청 안내", posted=date(2099, 1, 1))
        carried = notice(3, "가상 군입대 휴학자 등록금 이월 안내", posted=date(2099, 1, 20))

        # 휴학과 복학은 한 공지가 같이 다룬다. 등록금은 다른 일이다.
        self.assertEqual(numbers("휴학 신청 언제까지야?", carried, both, leave), [1, 2, 3])
        self.assertEqual(focus("휴학 신청 언제까지야?", both.title), 2)
        self.assertEqual(focus("계절학기 듣고 싶어요", "가상 겨울 계절수업 정원 외 수강신청 안내"), 2)

    def test_an_event_word_is_not_another_matter(self):
        talk = notice(1, "가상 장애대학생 자기표현 향상 및 취업 특강 프로그램 운영 안내", posted=date(2099, 1, 1))
        absent = notice(2, "가상 겨울계절수업 조기취업자 출석인정신청 안내", posted=date(2099, 1, 9))

        self.assertEqual(numbers("취업 준비 어떻게 해?", absent, talk), [1, 2])
        self.assertEqual(focus("취업 준비 어떻게 해?", talk.title), 2)
        self.assertEqual(focus("취업 준비 어떻게 해?", absent.title), 0)
        self.assertEqual(focus("창업 지원 받고 싶어", "가상 해양 창업 아이디어 공모전 모집 공고"), 1)
        # 다른 주제에 「신청」이 붙은 낱말은 하는 일이 아니라 그 주제다.
        self.assertEqual(focus("계절학기 듣고 싶어요", "가상 겨울계절수업 공결신청 방법 안내"), 0)

    def test_the_topic_followed_by_what_is_done_goes_first(self):
        researchers = notice(3, "가상 연구자생활관 입주자 신청 안내(9차)", posted=date(2099, 1, 9))
        parcels = notice(4, "가상 교내 택배방(생활관 관리동) 우편함 이용 안내", posted=date(2099, 1, 8))

        # 질문의 「신청」, 「생활관」이 제목에 그대로 있어도, 주제 바로 뒤에 하는 일이 오는 공지가 먼저다.
        self.assertEqual(numbers("기숙사 신청 언제 해?", researchers, self.SELECTION), [1, 3])
        self.assertEqual(numbers("생활관 신청 방법 알려줘", parcels, researchers, self.SELECTION), [1, 3, 4])
        for title, expected in (
            ("가상 생활관생 선발 안내", 2), ("가상 생활관 2차 신청 안내", 2), ("가상 생활관 입사 안내", 1),
            ("가상 2099학년도 1학기 생활관", 2), ("가상 생활관 및 기숙사 신청 안내", 2),
        ):
            with self.subTest(title=title):
                self.assertEqual(focus("기숙사 신청 언제 해?", title), expected)
        # 「및」은 끼어든 말이 아니다(「성적 확인」까지가 주제 낱말이고, 그 뒤가 「및 이의신청」이다).
        self.assertEqual(focus("성적 언제 나와?", "가상 1학기 성적 확인 및 이의신청 기간 안내"), 2)
        # 질문에 있는 낱말은 끼어든 말로 세지 않는다.
        self.assertEqual(focus("기숙사 입사 언제야?", "가상 생활관 입사 안내"), 2)
        self.assertEqual(focus("장학금 신청하고 싶어", "가상 국가장학금 2차 신청 안내"), 2)

    def test_a_topic_word_that_only_says_who_it_is_for_is_not_the_topic(self):
        visit = notice(1, "가상 희망 장학생 대상 기업탐방 프로그램 참여자 모집", posted=date(2099, 1, 9))
        grant = notice(2, "가상 희망 장학생 선발 안내", posted=date(2099, 1, 1))

        # 「장학생 대상」은 장학금 공지가 아니라 장학생이 볼 공지다. 더 새 공지여도 선발 안내 뒤다.
        self.assertEqual(numbers("장학금 신청하고 싶어", visit, grant), [2, 1])
        self.assertEqual(focus("장학금 신청하고 싶어", visit.title), 1)
        self.assertEqual(focus("장학금 신청하고 싶어", "가상 국가장학금 대상자 확인 안내"), 2)
        # 질문이 「대상」을 물었으면 건너뛰고 그 뒤를 본다.
        self.assertEqual(focus("장학금 대상 누구야?", "가상 장학금 대상 확인 안내"), 2)

    def test_what_is_done_may_carry_a_short_word_in_front(self):
        for word, expected in (
            ("신청", True), ("신청기간", True), ("선발관련", True), ("분할납부", True), ("입사신청", True),
            ("출석인정신청", False), ("입주자", False), ("식당", False), ("근로장학생", False),
        ):
            with self.subTest(word=word):
                self.assertEqual(notice_search._is_act(word), expected)

        split = notice(1, "가상 2학기 등록금 분할납부 4차분 등록기간 변경 안내", posted=date(2099, 1, 9))
        support = notice(2, "가상 하반기 가상군 대학생 등록금 지원사업 안내", posted=date(2099, 1, 1))
        self.assertEqual(numbers("등록금 언제 내?", support, split), [1, 2])

    def test_who_it_is_for_goes_before_directness_but_not_before_another_matter(self):
        guide = notice(3, "가상 대학원 생활관 오리엔테이션 일정 안내", posted=date(2099, 1, 1))
        graduates = notice(4, "가상 대학원 생활관 식당 근로장학생 모집", posted=date(2099, 1, 9))

        self.assertEqual(numbers("대학원생도 기숙사 돼?", self.SELECTION, guide), [3, 1])
        self.assertEqual(numbers("대학원생도 기숙사 돼?", graduates, self.SELECTION), [1, 4])

    def test_a_question_matched_by_a_long_word_only_keeps_the_plain_order(self):
        old = notice(1, "가상 구미시 전입신고 혜택 안내", posted=date(2099, 1, 1))
        new = notice(2, "가상 장학금 받는 전입신고 방법", posted=date(2099, 1, 9))

        self.assertEqual(numbers("전입신고 어떻게 해?", old, new), [2, 1])
        self.assertEqual(focus("전입신고 어떻게 해?", new.title), 1)

    def test_two_asked_things_take_turns(self):
        grants = [notice(day, f"가상 장학금 신청 안내 {day}", posted=date(2099, 1, day)) for day in (5, 6, 7)]
        mileage = notice(1, "가상 비교과 마일리지 적용 여부 확인 안내", posted=date(2099, 1, 1))

        # 둘 다 다루는 공지가 없으면 한쪽이 칸을 다 차지하지 않는다.
        self.assertEqual(numbers("마일리지 장학금", *grants, mileage), [7, 1, 6])
        self.assertEqual(numbers("장학금 신청", *grants, mileage), [7, 6, 5])
        # 둘 다 다루는 공지가 있으면 그 공지만 남는다.
        both = notice(9, "가상 비교과 마일리지 장학금 신청 안내", posted=date(2099, 1, 2))
        self.assertEqual(numbers("마일리지 장학금", *grants, mileage, both), [9])

    def test_the_groups_fit_the_topic_table(self):
        listed = [key for keys in (*notice_search._TOGETHER, notice_search._EVENTS) for key in keys]
        self.assertEqual(sorted(set(listed)), sorted(listed))
        self.assertLessEqual(set(listed), set(TOPICS))

        def words(key):
            return tuple(word.lstrip("^") for word in TOPICS[key] if not word.startswith(("~", "=")))

        # 한 주제의 말이 다른 주제의 말 속에 들어 있으면 두 주제는 한 묶음이어야 한다. 아니면 긴 말이 든 제목마다
        # 다른 주제도 다룬다고 본다. 일부러 가른 것은 장학과 근로장학뿐이다.
        apart = {
            (TOPICS[inner], TOPICS[outer])
            for inner in TOPICS for outer in TOPICS
            if notice_search._GROUP_OF[inner] != notice_search._GROUP_OF[outer]
            and any(a in b for a in words(inner) for b in words(outer))
        }
        scholarship, work = TOPICS["장학"], {TOPICS["근로장학"], TOPICS["국가근로"], TOPICS["교내근로"]}
        self.assertEqual(apart, {(scholarship, needles) for needles in work})
        self.assertEqual(notice_search._GROUP_OF["장학금"], notice_search._GROUP_OF["국가장학금"])
        self.assertEqual(notice_search._GROUP_OF["군휴학"], notice_search._GROUP_OF["복학"])
        self.assertLess(notice_search._GROUP_OF["특강"], 0)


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
            "from dataclasses import dataclass", "from itertools import islice, zip_longest",
            "from unicodedata import normalize",
            "from app.schemas.campus_notices import CampusNotice",
            "from app.services.hindi import one_spelling",
            "from app.services.menu_questions import read_menu_question",  # 이 코드도 낱말만 본다.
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

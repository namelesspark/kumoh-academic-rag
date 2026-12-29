"""검색 후보를 답으로 쓸지 가리는 판정을 가상 규정으로 확인한다.

판정은 검색기가 낸 후보를 다시 읽어, 질문의 핵심 낱말이 본문에 모두 있는 조각만
남긴다. 여기서는 낱말 고르기, 조각 판정, 앱 응답을 차례로 본다. 모든 문장은 지어낸
것이고 서버는 띄우지 않는다.
"""

import unittest
from datetime import date
from time import perf_counter
from types import SimpleNamespace
from unicodedata import normalize
from unittest import mock

from api.demo_regulation import DOCUMENT_TITLE, EFFECTIVE_DATE, SOURCE
from api.regulation_app import (
    build_regulations_retrieval,
    create_regulation_app,
    create_regulations_app,
)
from api.tests.asgi_harness import call_app
from core.tests.retrieval_cases import (
    MAX_CHARS,
    Q_ARTICLE_12,
    Q_ARTICLE_12_2,
    Q_ARTICLE_112,
    Q_PARTICLE,
    Q_SPLIT_SECOND,
    Q_TIE,
    SPLIT_TITLE,
)

from app.services.chat_relevance import (
    SYNONYMS,
    cleaned_search,
    core_words,
    drops_a_course,
    is_ai_candidate,
    is_supported,
    keep_season,
    keep_supported,
    search_query,
    title_hints,
)
from app.services.chat_stub import UNANSWERABLE_TEXT
from kumoh_rag_core.chunking import chunk_articles
from kumoh_rag_core.retrieval import BM25Retriever


CHAT = "/api/v1/chat"
LEAVE_QUESTION = "휴학은 몇 학기까지 할 수 있나요?"
GRADUATION_QUESTION = "졸업하려면 몇 학점을 이수해야 하나요?"
# 가상 규정에 없는 주제이거나 핵심 낱말이 모자라 보류해야 하는 질문 (이슈 #76)
HELD_QUESTIONS = (
    LEAVE_QUESTION,
    "휴학은 며칠 동안 할 수 있나요",
    "등록금은 언제까지 내나요",
    "졸업 학점은 몇 학점인가요?",
    "별빛 열람실 휴학",
    "누가 내주나요",
)
# 가상 구름 도서관 규정에서 계속 답해야 하는 질문과 인용할 조문
KEPT_DEMO_QUESTIONS = (
    ("달빛열람증을 누가 내주나요", "제3조(달빛 열람)", Q_PARTICLE),
    ("누가 달빛열람증을 내주나요", "제3조(달빛 열람)", Q_PARTICLE),
    ("달빛열람증은 누가 내주나요?", "제3조(달빛 열람)", Q_PARTICLE),
    ("달빛열람증 누가 내주는지 알려 주세요", "제3조(달빛 열람)", Q_PARTICLE),
    ("모래 시계", "제30조(모래 시계)", Q_TIE),
    (
        "보름날에 별빛 열람실은 언제까지 여나요",
        "제12조의2(별빛 열람 연장)",
        Q_ARTICLE_12_2,
    ),
    ("별빛열람실은 보름날에 언제까지 여나요", "제12조의2(별빛 열람 연장)", Q_ARTICLE_12_2),
    ("제12조", "제12조(별빛 열람)", Q_ARTICLE_12),
    ("제12조의2", "제12조의2(별빛 열람 연장)", Q_ARTICLE_12_2),
    ("제112조", "제112조(바람 열람)", Q_ARTICLE_112),
    ("무지개책은 며칠 동안 빌리나요", f"{SPLIT_TITLE} ②", Q_SPLIT_SECOND),
)

OBSERVATORY_BOOKING = "제1조(망원경 예약) 가상의 달무리 망원경은 사흘 전에 예약한다."
OBSERVATORY_MAP = "제2조(별지도 대여) 가상의 별지도는 이레 동안 빌린다."
OBSERVATORY_LATE = "제3조(관측 연장) 가상의 관측실은 그믐날에 새벽까지 연다."
WOODSHOP_PLANE = "제1조(대패 사용) 가상의 은여울 대패는 목공지기가 내어 준다."
OBSERVATORY = {
    "source": (
        "가상 달무리 천문대 규정\n\n"
        f"{OBSERVATORY_BOOKING}\n{OBSERVATORY_MAP}\n{OBSERVATORY_LATE}\n"
    ),
    "document_title": "가상 달무리 천문대 규정",
    "effective_date": date(2099, 3, 4),
    "source_url": "https://example.invalid/regulations/observatory",
}
WOODSHOP = {
    "source": f"가상 은여울 목공방 규정\n\n{WOODSHOP_PLANE}\n",
    "document_title": "가상 은여울 목공방 규정",
    "effective_date": date(2098, 11, 20),
    "source_url": "https://example.invalid/regulations/woodshop",
}
LANTERN_ARTICLE = "제1조(반딧불 등대) 가상의 반딧불등은 등대지기가 켠다."


def chunk(text, article_path):
    return SimpleNamespace(text=text, article_path=article_path)


def demo_chunks():
    return chunk_articles(SOURCE, max_chars=MAX_CHARS)


def create_demo_app():
    return create_regulation_app(
        SOURCE,
        document_title=DOCUMENT_TITLE,
        effective_date=EFFECTIVE_DATE,
        source_url=None,
        max_chars=MAX_CHARS,
    )


class CoreWordTests(unittest.TestCase):
    def test_particles_asking_words_and_article_numbers_are_left_out(self):
        cases = (
            (LEAVE_QUESTION, ("휴학", "학기")),
            ("달빛열람증을 누가 내주나요", ("달빛열람증",)),
            ("졸업 학점은 몇 학점인가요?", ("졸업", "학점")),
            ("등록금은 언제까지 내나요", ("등록금",)),
            ("가상의 달빛열람증", ("가상", "달빛열람증")),
            ("제1조 망원경", ("망원경",)),
            ("달빛열람증 누가 내주는지 알려 주세요", ("달빛열람증",)),
            ("어떤 서류가 필요해요?", ("서류",)),
            # 전각 글자와 대문자는 같은 글자로 본다.
            ("ＡＢ열람증", ("ab열람증",)),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(core_words(line), expected)

    def test_question_without_topic_word_has_no_core_words(self):
        for line in ("누가 내주나요", "제12조의2", "제12조는 무엇인가요", "몇 수 할", ""):
            with self.subTest(line=line):
                self.assertEqual(core_words(line), ())

    def test_particle_is_kept_when_only_one_letter_would_remain(self):
        # '학과'의 '과', '지도'의 '도'를 조사로 떼면 낱말이 사라진다.
        self.assertEqual(core_words("학과 지도"), ("학과", "지도"))
        # '예약하나요'는 어미 '하나요'를 떼고 '예약'을 남긴다 (이슈 #113).
        self.assertEqual(
            core_words("망원경은 며칠 전에 예약하나요"), ("망원경", "전에", "예약")
        )

    def test_repeated_word_is_listed_once(self):
        self.assertEqual(core_words("휴학은 휴학이 휴학"), ("휴학",))

    def test_predicate_endings_after_a_topic_are_removed(self):
        cases = (
            (GRADUATION_QUESTION, ("졸업", "학점", "이수")),
            ("휴학 신청은 언제까지 해야 하나요", ("휴학", "신청")),
            ("한 학기에 최대 몇 학점까지 수강신청할 수 있나요", ("학기", "최대", "학점", "수강신청")),
            ("조기졸업할 수 있나요?", ("조기졸업",)),
            ("복학은 언제 신청하나요", ("복학", "신청")),
            ("휴학이 승인되려면", ("휴학", "승인")),
            ("졸업하면 학위가 나오나요", ("졸업", "학위")),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(core_words(line), expected)

    def test_a_polite_ending_leaves_the_noun_it_was_attached_to(self):
        cases = (
            ("별빛 훈련을 몇 번 해야 졸업돼요?", ("별빛", "훈련", "졸업")),
            ("2097년에 입학했는데 유학생이에요", ("2097년", "입학", "유학생")),
            ("구름 시험을 네 번 놓치면 제적인가요?", ("구름", "시험", "놓치면", "제적")),
            ("달빛 강좌가 폐강될까요", ("달빛", "강좌", "폐강")),
            ("그러면 졸업되요?", ("그러면", "졸업")), ("별빛 시험이 면제될까", ("별빛", "시험", "면제")), ("이거 재수강이죠?", ("이거", "재수강")),
            ("저는 신입생이예요", ("저는", "신입생")), ("별빛 성적은 절대평가입니까", ("별빛", "성적", "절대평가")), ("저도 졸업생예요", ("저도", "졸업생")),
            ("별빛 결석이지요", ("별빛", "결석")), ("다음에 휴학하죠", ("다음", "휴학")), ("별빛 학기에 복학할까요", ("별빛", "학기", "복학")),
            ("여름에 휴학할까", ("여름", "휴학")), ("별빛 자퇴되죠", ("별빛", "자퇴")), ("가을에 복학해요", ("가을", "복학")),
            # 무엇을 묻는지 말해 주지 않는 말은 예전처럼 통째로 버린다.
            ("별빛 훈련은 어떻게 신청해요?", ("별빛", "훈련")), ("별빛 훈련은 뭐예요?", ("별빛", "훈련")), ("별빛 훈련이 필요해요?", ("별빛", "훈련")),
            ("별빛 훈련도 가능할까요?", ("별빛", "훈련")), ("별빛 훈련은 어떻게 해야돼요?", ("별빛", "훈련")), ("별빛 책이에요", ("별빛",)),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(core_words(line), expected)
        for noun in (
            "졸업", "조기졸업", "수료", "휴학", "복학", "자퇴", "제적", "퇴학", "유급", "전과", "편입", "재입학", "재수강", "학사경고", "결석", "공결", "유학생", "편입생",
            "휴학생", "복학생", "신입생", "졸업생", "복수전공", "부전공", "폐강", "환불", "면제", "유예", "상대평가", "절대평가",
        ):
            with self.subTest(noun=noun):
                self.assertEqual(core_words(f"별빛 {noun}인가요?"), ("별빛", noun))

    def test_ending_only_words_and_one_letter_stems_follow_old_rules(self):
        # 어미뿐인 낱말은 버린다.
        for line in ("해야 하나요", "되나요 있나요 없나요", "하려면 되면"):
            with self.subTest(line=line):
                self.assertEqual(core_words(line), ())
        # 한 글자만 남는 낱말은 그대로 두고 기존 규칙을 따른다.
        self.assertEqual(core_words("역할 분할"), ("역할", "분할"))


class SearchQueryTests(unittest.TestCase):
    def test_endings_are_not_passed_to_the_retriever(self):
        query = search_query(GRADUATION_QUESTION)

        self.assertEqual(query, "졸업 학점 이수 졸업학점")
        for noise in ("하려면", "해야", "하나요", "나요", "려면", "몇", "?"):
            with self.subTest(noise=noise):
                self.assertNotIn(noise, query)

    def test_article_numbers_are_kept_for_number_priority(self):
        cases = (
            ("제12조", "제12조"),
            ("제12조의2", "제12조의2"),
            ("제12조는 무엇인가요", "제12조"),
            ("제1조 대패", "제1조 대패"),
            ("제３조 달빛열람증을 누가 내주나요", "제3조 달빛열람증"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(search_query(question), expected)

    def test_each_line_is_cleaned_alone_and_empty_lines_drop(self):
        self.assertEqual(
            search_query("어떤 서류가 필요해요?\n\n달빛열람증"), "서류\n달빛열람증"
        )
        for question in ("누가 내주나요", "", "\n"):
            with self.subTest(question=question):
                self.assertEqual(search_query(question), "")

    def test_cleaned_search_passes_the_cleaned_query_and_keeps_hits(self):
        queries = []
        hits = [object()]

        def search(query, *, title_hints):
            queries.append((query, title_hints))
            return hits

        self.assertIs(cleaned_search(search)(GRADUATION_QUESTION), hits)
        self.assertIs(cleaned_search(search)("졸업은 언제 하나요"), hits)
        self.assertEqual(queries, [("졸업 학점 이수 졸업학점", ()), ("졸업", ("시기", "기간"))])

    def test_app_judges_support_with_the_original_question(self):
        # 검색기는 정리한 질의만 받고, 근거 판정은 원래 질문의 핵심 낱말로 한다.
        retriever_queries = []
        retriever = BM25Retriever(demo_chunks())

        def recording(query, **options):
            retriever_queries.append(query)
            return retriever.retrieve(query, **options)

        search = keep_supported(cleaned_search(recording))
        hits = search("달빛열람증을 누가 내주나요")

        self.assertEqual(retriever_queries, ["달빛열람증"])
        self.assertEqual(hits[0].chunk.article_path, "제3조(달빛 열람)")
        self.assertEqual(search("달빛열람증 휴학"), [])


class TitleHintTests(unittest.TestCase):
    def test_hints_follow_the_kind_of_question(self):
        for question, expected in (
            ("휴학 신청은 언제까지 해요?", ("시기", "기간")),
            ("휴학은 어떻게 신청해?", ("절차", "방법", "제출")),
            ("복수전공 신청 자격이 뭐야?", ("자격", "대상", "요건")),
            ("전과는 언제 어떻게 해?", ("시기", "기간", "절차", "방법", "제출")),
            ("성적이 틀렸는데 고칠 수 있어?", ("정정",)),
            ("학적부 이름이 잘못됐어", ("정정",)),
            # 「이상」은 「3.0 이상」의 말이기도 해서 넣지 않는다.
            ("성적이 이상해", ("정정",)),
            ("평점 3.0 이상이면 돼?", ()),
            ("휴학은 몇 학기까지 할 수 있나요?", ()),
        ):
            with self.subTest(question=question):
                self.assertEqual(title_hints(question), expected)

    def test_casual_endings_are_removed_like_polite_ones(self):
        for question, expected in (
            ("전과 할 수 있어?", ("전과",)),
            ("자퇴하고 싶어요", ("자퇴",)),
            ("출석 인정돼?", ("출석", "인정")),
            # '-한'은 떼지 않는다. 떼면 '재학연한'이 '재학연'이 된다.
            ("재학연한 제한", ("재학연한", "제한")),
        ):
            with self.subTest(question=question):
                self.assertEqual(core_words(question), expected)


class SynonymTests(unittest.TestCase):
    # 본문에는 동의어 '계절수업'만 있고 원래 낱말 '계절학기'는 없는 가상 조문.
    SEASON_CLASS = chunk("제7조(가상 계절수업) 가상의 별빛 계절수업은 여름밤에 연다.", "제7조(가상 계절수업)")

    def test_table_entries_are_reachable_and_directed(self):
        self.assertEqual(SYNONYMS["계절학기"], ("계절수업",))
        self.assertNotIn("계절수업", SYNONYMS)
        for word, synonyms in SYNONYMS.items():
            with self.subTest(word=word):
                # 핵심 낱말로 뽑히지 않는 낱말을 적으면 표가 영영 쓰이지 않는다.
                self.assertEqual(core_words(f"{word}은 어떻게 하나요"), (word,))
                self.assertNotIn(word, synonyms)
                self.assertTrue(synonyms)

    def test_student_words_reach_regulation_words(self):
        for question, expected in (
            ("군대 가려고 하는데 휴학 돼?", "군입대"),
            ("커닝하면 어떻게 돼?", "부정행위"),
            ("등록금 환불돼?", "반환"),
            ("예비군 가면 결석이야?", "공결"),
            ("이중전공 학점 몇이야?", "복수전공"),
            ("조졸하려면 학점 몇이어야 돼?", "조기졸업"),
            ("졸유는 몇 학기까지 돼?", "학사학위취득유예"),
            ("사봉 안 해도 돼?", "사회봉사"),
            ("제2전공 신청돼?", "복수전공"),
            ("다전공은 어떻게 해?", "복수전공"),
        ):
            with self.subTest(question=question):
                self.assertIn(expected, search_query(question).split())

    def test_synonyms_follow_the_original_words_once(self):
        cases = (
            ("계절학기 학점", "계절학기 학점 계절수업"),
            ("계절학기 계절수업", "계절학기 계절수업"),
            ("계절학기는 계절학기", "계절학기 계절수업"),
            ("제3조 계절학기", "제3조 계절학기 계절수업"),
            ("계절학기\n계절학기 학점", "계절학기 계절수업\n계절학기 학점 계절수업"),
            # 방향이 있어 '계절수업'은 '계절학기'로 넓히지 않는다.
            ("계절수업 학점", "계절수업 학점"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(search_query(question), expected)

    def test_two_words_written_apart_are_looked_up_as_one(self):
        for question, expected in (
            ("수강 취소는 언제까지 할 수 있어?", "수강 취소 변경 수강신청"),
            # 영어·중국어·힌디어 질문은 AI가 이런 검색어로 바꾼다.
            ("수강신청 취소", "수강신청 취소 변경"),
            ("수강 정정 언제 해?", "수강 정정 수강신청 변경"),
            ("과목 취소 기한", "과목 취소 기한 변경 수강신청"),
            ("강의 취소 돼?", "강의 취소 변경 수강신청"),
            ("수업 취소는 언제까지야?", "수업 취소 변경 수강신청"),
            ("졸업 시험 과목", "졸업 시험 과목 졸업전공시험"),
            # 붙인 말이 표에 없거나 차례가 다르면 그대로다.
            ("취소 수강", "취소 수강"),
            ("이의 제기와 장학금 신청", "이의 제기 장학금 신청"),
            ("별빛 취소", "별빛 취소"),
        ):
            with self.subTest(question=question):
                self.assertEqual(search_query(question), expected)

    def test_a_course_in_both_majors_is_looked_up_by_the_word_the_rules_use(self):
        for question in (
            "복수전공이랑 주전공 겹치는 과목 몇 학점까지 인정돼?", "복전 중복학점 최대 몇 학점?", "부전공 과목이 주전공이랑 같으면 또 들어야 해?",
            "복수 전공에 같은 과목이 있어요", "이중전공 과목이 겹쳐요", "복수전공 이중 인정되는 학점이 얼마예요?", "복전이랑 주전공에 똑같은 수업이 있어",
            "주전공에서 들은 과목이 복수전공에도 있으면 또 들어야 해?", "복수전공 과목이 주전공 과목이랑 똑같은데 어떻게 해?",
        ):
            with self.subTest(question=question):
                self.assertIn("동일", search_query(question).split())
        for question in (
            # 겹친 학점이 졸업학점에 들어가는지는 다른 항에 있다.
            "복수전공 중복 인정 학점은 졸업학점에 들어가?", "같은 학과 안에서 복수전공할 수 있어?", "친구랑 같이 복수전공 신청하려면?",
            "학부 전공 시험 시간이 겹치면 어떻게 해?", "복수전공 신청은 언제 해?", "복수전공 학점 못 채울 것 같아요", "복수전공 못 할 거 같으면 어떻게 해?", "복수전공이 나은 듯 같아요",
        ):
            with self.subTest(question=question):
                self.assertNotIn("동일", search_query(question).split())

    def test_who_may_take_a_second_major_is_searched_by_the_title_the_rules_use(self):
        for question in (
            "복수전공 몇 학년부터 할 수 있어?", "복전 몇 학년 때 신청해?", "부전공은 몇 학년에 해요?", "복수전공은 몇 학년이 신청해?", "2학년도 복수전공 돼?", "복수전공 2학년부터야?",
            "2학년때도 부전공 신청돼?", "복수전공 3학년 때부터 하는 거야?", "3학년에도 복수전공 할 수 있어?", "4학년인데 복수전공 해도 돼?", "3학년인데 복수전공 신청 할 수 있어?",
            "2학년인데 이중전공 가능해?", "1학년인데 부전공 돼?", "2학년인데 복전 되나요?", "복수전공 언제부터 할 수 있어?", "제2전공 언제부터 신청해?", "다전공 언제부터 가능해?",
            "복수전공은 언제부터 지원해?", "부전공은 누가 할 수 있어?", "복수전공은 누가 신청해?",
            "복수전공은 몇 학기부터 신청해?", "복전 몇 학기 다녀야 신청할 수 있어?", "부전공은 몇 학기를 이수해야 지원돼?", "복수전공 몇 학기 마쳐야 할 수 있어?",
        ):
            with self.subTest(question=question):
                self.assertIn("지원자격", search_query(question).split())
        for question in (
            "복수전공 43학점은 언제부터 적용돼?", "2094학년도 복수전공 학점 알려줘", "복수전공 4학년 때 몇 학점까지 들어?", "4학년인데 복수전공 포기할 수 있어?",
            "몇 학년부터 수강신청해?", "학부 전공은 몇 학년부터 들어?", "복수전공하면 몇 학기 더 다녀야 해?", "복수전공은 몇 학기 다녀야 졸업해?", "몇 학기부터 전과 신청해?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("지원자격", search_query(question).split())

    def test_how_second_major_students_are_chosen_is_searched_by_the_title_the_rules_use(self):
        for question in (
            "복수전공 컷 있어?", "복전 커트라인 알려줘", "복수전공 합격 기준", "복수전공 선발 기준", "복수전공 경쟁률 높아?", "부전공은 몇 명 뽑아?", "복전 붙으려면 뭐가 필요해?", "복전 붙을 수 있을까?", "복수전공 떨어지면 어떡해?",
            "부전공도 떨어져?", "복전 떨어질 수도 있어?", "복수전공 정원 초과되면 어떻게 돼?", "제2전공 정원을 넘으면 어떻게 돼?", "복수전공 지원자가 많으면 어떻게 해?", "복전 신청자가 정원보다 많으면?", "복수전공 신청할 때 성적 봐?",
            "복수전공 지원하려면 평점 몇이야?", "복수전공은 평점 보고 신청받아?", "성적이 좋아야 복수전공 지원돼?", "복수전공 성적 몇 점 넘어야 돼?", "부전공 평점 몇 이상이어야 해?", "부전공 평점 제한 있어?",
        ):
            with self.subTest(question=question):
                self.assertLessEqual({"선발절차", "지원자격"}, set(search_query(question).split()))
        for question in ("복수전공 신청하면 성적표에 나와?", "복수전공 졸업하려면 평점 몇 이상이어야 해?", "복수전공 몇 학점 이상 들어야 해?", "복수전공 신청은 언제 해?", "장학생 선발 기준", "지원자가 정원보다 많으면?"):
            with self.subTest(question=question):
                self.assertNotIn("선발절차", search_query(question).split())

    def test_how_much_credit_a_transfer_student_brings_is_searched_by_the_word_for_a_limit(self):
        for question in (
            "편입학하면 가상대학 학점 몇 %까지 인정해줌?", "편입생인데 가상대학 학점 몇 학점까지 인정해주나요?", "편입하면 졸업학점의 절반까지 인정해줘?", "편입 전 학점 얼마나 인정돼?",
            "편입했는데 전에 들은 거 최대 몇 학점까지 돼요?", "편입하면 인정받는 학점 한도가 있어?", "편입하면 학점 몇 프로까지 가져가?",
            "편입하면서 학점 최대로 인정받고 싶어", "편입하면 학점 오십 퍼센트까지 인정되나?", "편입하면 학점 오십 프로까지 인정되나?", "편입하면 학점 50%까지 인정돼?",
        ):
            with self.subTest(question=question):
                self.assertLessEqual({"졸업학점의", "이내"}, set(search_query(question).split()))
        for question in (
            # 전공학점의 한도와, 편입한 뒤 졸업까지 들을 학점은 다른 항에 있다.
            "편입하면 전공은 몇 학점까지 인정돼?", "편입생은 졸업까지 몇 학점 들어야 해?", "편입하면 몇 학점 들어야 해?", "편입생은 졸업까지 학점 얼마나 남아?", "편입생도 휴학 돼?", "편입은 몇 학년으로 해?",
            # 한도를 묻지 않은 말
            "편입했는데 학점 인정 신청은 어디서 해?", "편입했는데 별빛 프로그램 학점은 어떻게 돼?",
            "재입학하면 학점 몇 학점까지 인정돼?", "교환학생 학점 최대 몇 학점까지 인정돼?",
        ):
            with self.subTest(question=question):
                self.assertFalse({"졸업학점의", "이내"} & set(search_query(question).split()))

    def test_synonyms_of_synonyms_are_not_added(self):
        table = {"별빛학기": ("달빛수업",), "달빛수업": ("햇빛강좌",)}
        with mock.patch.dict(SYNONYMS, table, clear=True):
            self.assertEqual(search_query("별빛학기"), "별빛학기 달빛수업")
            self.assertEqual(search_query("달빛수업"), "달빛수업 햇빛강좌")
            self.assertFalse(is_ai_candidate("별빛학기", chunk("가상의 햇빛강좌", "제1조")))
            self.assertTrue(is_ai_candidate("별빛학기", chunk("가상의 달빛수업", "제1조")))

    def test_ai_candidate_accepts_a_synonym_but_strict_check_does_not(self):
        self.assertTrue(is_ai_candidate("계절학기", self.SEASON_CLASS))
        self.assertTrue(is_ai_candidate("계절학기에 몇 학점까지 들을 수 있나요", self.SEASON_CLASS))
        self.assertFalse(is_supported("계절학기", self.SEASON_CLASS))
        self.assertFalse(keep_supported(lambda query: [SimpleNamespace(chunk=self.SEASON_CLASS)])("계절학기"))
        cheating = chunk("가상의 부정행위는 보름날에 알린다.", "제1조")
        self.assertTrue(is_ai_candidate("커닝", cheating))
        with mock.patch.dict(SYNONYMS, {}, clear=True):
            self.assertFalse(is_ai_candidate("커닝", cheating))

    def test_missed_question_form_query(self):
        # 코어 쪽 테스트가 이 리터럴을 쓴다.
        self.assertEqual(
            search_query("계절학기에 몇 학점까지 들을 수 있나요"), "계절학기 학점 들을 계절수업"
        )
        self.assertEqual(
            search_query("계절학기는 몇 학점까지 들을 수 있나요"), "계절학기 학점 들을 계절수업"
        )

    def test_the_entrance_year_is_not_searched(self):
        # 규정 글에서 그 숫자는 개정한 날짜와만 겹친다.
        for said in (
            "97학번 ", "97 학번 ", "2097학번인데 ", "97학번인데요 ", "97학번이고 ", "97학번이라서 ", "97학번이면 ", "97학번이야. ", "97학번이거든요 ", "97학번이었는데 ", "97학번이에요. ", "97학번입니다. ", "97학번은 ", "97학번부터 ", "97학번까지만 ",
        ):
            with self.subTest(said=said):
                self.assertEqual(search_query(f"{said}별빛 열람증 발급"), search_query("별빛 열람증 발급"))
        for question, words in (
            ("2097년에 입학했는데 별빛 열람증 발급", "입학 별빛 열람증 발급"), ("2097학년도 입학자 별빛 열람증", "입학자 별빛 열람증"), ("97년도 입학 별빛 열람증", "입학 별빛 열람증"),
            # 그 말뿐이면 그대로 찾고, 입학한 해가 아닌 해와 그냥 학번은 남긴다.
            ("97학번", "97학번"), ("2097년 별빛 열람증", "2097년 별빛 열람증"), ("학번 별빛 열람증", "학번 별빛 열람증"), ("97학번이수표 발급", "이수표 발급"),
        ):
            with self.subTest(question=question):
                self.assertEqual(search_query(question), words)


class DroppingTests(unittest.TestCase):
    """학생이 신청한 과목을 빼는 일을 규정은 수강신청 '변경'이라고 적는다. 여러 말투를 알아보고 그 말로 찾는지 본다."""

    ASKED = (
        "수강 취소는 언제까지 할 수 있어?", "수강취소 언제까지 돼?", "수강신청 취소 기한", "수강신청한 과목 취소할 수 있어?",
        "수강신청한 거 취소하려면?", "수강 철회 기간", "수강포기 하고 싶어", "과목을 하나 취소하고 싶어", "강좌 취소 기간",
        "교과목 취소 기한", "듣던 과목 빼고 싶은데 언제까지 돼?", "수업 하나 빼도 돼?", "신청한 강의 뺄 수 있어?",
        "과목 빼려면 어떻게 해?", "수업 그만 듣고 싶은데 어떡해?", "드랍 언제까지야?", "드롭하고 싶어",
        # 힌디어 질문을 AI가 이렇게 옮긴 적이 있다.
        "과정 취소 마감일",
        # 몇 과목인지, 언제인지가 끼어든 말
        "과목 두 개만 취소 돼?", "수업을 중간에 그만두고 싶어", "과목 3개 포기 돼?", "수업 중도 포기 돼?",
        "신청한 과목들 전부 취소 돼?", "신청한 과목 중에서 하나 취소 돼?", "수강신청한 거 취소 언제까지야?",
        # 까닭을 함께 적은 말
        "이 수업 저랑 안 맞아서 취소하려고요", "한 번도 안 간 수업이 있는데 지금이라도 뺄 수 있어?", "수강신청했는데 취소하려면?",
        # 「취소돼?」는 취소할 수 있느냐는 말일 때가 많다.
        "수강신청한 과목 취소돼?", "마음에 안 들면 수강 취소 되나요?", "등록금 냈는데 수강 취소 어떻게 해?",
        "수업을 뺄 수 있는 기간이 언제야?", "수업 빼는 시기 알려줘", "과목 빼는 방법",
    )
    NOT_ASKED = (
        # 학교가 지우는 일
        "수강신청이 취소되는 경우가 뭐야?",
        # '빼고'가 '말고'라는 뜻
        "교양 과목 빼고 전공 몇 학점 들어야 해?", "재수강한 과목 빼고 평점 계산해?",
        "과목 성적 취소할 수 있어?", "수업 빠지면 결석이야?", "복수전공 포기하고 싶어", "휴학 취소할 수 있어?",
        "석사과정 포기하고 싶어", "연계과정 취소하면 어떻게 돼?", "수강료는 얼마야?", "박사 과정 포기하고 싶어",
        # 사이에 적힌 다른 일을 취소하는 말
        "수업이 어려워서 복수전공 포기하고 싶어", "수업 끝나고 도서관 예약 취소하려면?", "수업을 듣고 있어. 가입 신청 취소하려면?",
        "강의실 대여 취소하려면?", "강의평가 취소할 수 있어?", "수업료 낸 거 취소하면 어떻게 돼?",
        # 교수가 수업을 한 번 쉬는 일
        "교수님이 수업을 취소하셨어", "이번 주 수업 취소하면 보강은 언제 해?", "휴강이면 수업 취소야?",
        # 그날 수업에 빠지는 일
        "예비군 때문에 수업 빼도 돼?", "생리통으로 수업을 빼려면?", "면접이라 수업 빼고 싶어", "예비군이면 수업빼도 돼?", "이 수업 하루 빼도 돼?",
        "수업 듣다가 며칠 빼도 돼?", "수업은 몇 번까지 빼도 돼?", "수업 빼는 거 결석이야?",
        # 학교가 취소하는 일
        "부정행위하면 과목 취소돼?", "재수강하면 전에 들은 과목 취소되나요?", "폐강되면 과목 취소돼?", "등록금 안 내면 수강신청 취소돼?",
        "휴학하면 신청한 과목 취소돼?", "시간이 겹치면 수강 취소돼?", "학점을 초과하면 과목 취소되나요?", "커닝 걸리면 그 과목 취소될까?",
        "결석이 많으면 수강 취소된대", "과목을 중복 신청하면 수강 취소됐어?",
        # 돈을 돌려받는 일과 졸업에 모자라지 않는지
        "수강 취소하면 등록금 환불돼?", "과목 취소하면 돈 돌려받아?", "수강 취소하면 등록금은 어떻게 돼?", "수강료 낸 거 취소하면 어떻게 돼?",
        "이 과목 빼도 졸업할 수 있어?",
    )

    def test_the_words_of_the_rules_are_added_to_the_search(self):
        for question in self.ASKED:
            with self.subTest(question=question):
                self.assertTrue(drops_a_course(question))
                self.assertLessEqual({"수강신청", "변경", "취소"}, set(search_query(question).split()))
                self.assertTrue(is_ai_candidate(question, chunk("가상의 수강신청 변경은 보름날에 한다.", "제1조")))

    def test_other_questions_keep_their_search_words(self):
        for question in self.NOT_ASKED:
            with self.subTest(question=question):
                self.assertFalse(drops_a_course(question))
                self.assertNotIn("변경", search_query(question).split())

    def test_the_article_on_changing_goes_ahead_of_the_one_on_deleting(self):
        self.assertIn("절차", title_hints("수강 취소는 언제까지 할 수 있어?"))
        for question in ("수강신청 언제야?", "수강신청이 취소되는 경우가 뭐야?", "계절학기 수강 취소는 언제까지야?"):
            with self.subTest(question=question):
                self.assertNotIn("절차", title_hints(question))

    def test_a_long_run_of_small_words_is_read_at_once(self):
        # 같은 글자를 두 가지로 읽는 규칙이면 하나 늘 때마다 걸리는 시간이 두 배가 된다. 질문 하나가 서버를 멈춘다.
        for head in ("수업 ", "수강신청한 과목 "):
            for run in ("1", "중도", "도중에", "한 개 ", "두세 "):
                with self.subTest(head=head, run=run):
                    started = perf_counter()
                    self.assertFalse(drops_a_course(f"{head}{run * 25}끝"))
                    self.assertLess(perf_counter() - started, 0.5)

    def test_a_season_question_is_searched_the_same_but_not_told_the_other_word(self):
        # 계절학기에는 규정도 「수강 취소」라고 적는다. AI에게 「수강신청 변경」이라고 알려 주면 보통 학기의 조문으로 답한다.
        for season in ("계절학기", "계절수업", "여름학기", "겨울 수업", "하계 계절학기", "동계학기"):
            with self.subTest(season=season):
                question = f"{season} 수강 취소는 언제까지야?"
                self.assertFalse(drops_a_course(question))
                self.assertIn("변경", search_query(question).split())


class SeasonWordTests(unittest.TestCase):
    """계절수업 절은 등록금을 수강료라고, 결석 이야기를 출석으로, 다시 듣는 일을 재수강이라고 적는다."""

    def test_only_questions_about_the_season_get_the_words(self):
        for term, questions in (
            ("출석", ("결석하면 어떻게 돼?", "하루 빠지면?", "한 번 빠져도 돼?", "이틀 빠질 것 같아", "한 번 빠졌어", "빠진 날이 있어", "하루 빼먹으면?")),
            # 성적 등급을 대고 물으면 어느 학기든 이 말이 붙는다(`test_letter_grades.py`).
            ("재수강", ("떨어진 과목 다시 들을 수 있어?", "다시 듣고 싶어", "다시 수강해도 돼?")),
        ):
            for question in questions:
                for season, added in (("계절학기", True), ("겨울방학에 듣는 수업", True), ("이번 학기", False), ("여름방학", False)):
                    with self.subTest(question=question, season=season):
                        self.assertEqual(term in search_query(f"{season} {question}").split(), added)
        self.assertNotIn("출석", search_query("계절학기 언제 시작해?"))

    def test_a_foreign_question_keeps_the_season_its_search_words_lost(self):
        for question in (
            "Can I retake it in the Summer  Session?", "winter semester fee", "a seasonal course", "summer classes",
            "之前的课能在暑期学期重修吗", "寒假的课怎么退", "冬季学期", "季节学期", "暑假修的课",
            "समर सेमेस्टर की फ़ीस", "विंटर क्लास", "सीज़नल सेमेस्टर", "ग्रीष्मकालीन सत्र", "समर में कितने क्रेडिट",
        ):
            for written in (question, normalize("NFC", question), normalize("NFD", question)):
                with self.subTest(question=written):
                    self.assertEqual(keep_season(written, "재수강"), "계절학기 재수강")
                    # 검색어에 이미 있으면 그대로 둔다.
                    for words in ("계절수업 재수강", "여름학기 재수강", "겨울 재수강", "하계 재수강", "동계 재수강"):
                        self.assertEqual(keep_season(written, words), words)
        for question in (
            "Can I retake it?", "Is the library open in summer?", "summer vacation", "a winter internship", "midsummer sessions",
            "可以重修吗", "暑假图书馆开门吗", "冬天很冷", "क्या मैं दोबारा ले सकता हूँ?", "समर कैंप", "समर में लाइब्रेरी",
        ):
            with self.subTest(question=question):
                self.assertEqual(keep_season(question, "재수강"), "재수강")

    def test_the_season_is_searched_by_the_word_the_rules_use_however_it_is_written(self):
        seasonal = chunk("가상의 계절수업은 달빛 아래에서 한다.", "제1조")
        for question in (
            "여름계절학기 언제야?", "동계계절학기 언제야?", "여름계절 신청돼?", "겨울계절로 가상 학점 채워도 돼?", "계절 듣고 싶어",
            "하계학기에는 언제 시작해?", "겨울 수업 언제야?", "여름방학에 듣는 과목은?", "계절학기며칠듣다취소하면 얼마돌려받아요",
            "여름방학 때 들을 수 있어?", "겨울방학에 들어도 돼?", "여름방학 수강 돼?", "겨울방학 때 강의 있어?", "여름방학 학점 몇이야?",
        ):
            with self.subTest(question=question):
                self.assertIn("계절수업", search_query(question).split())
                self.assertTrue(is_ai_candidate(question, seasonal))
        for question in (
            "이번 학기 언제야?", "여름방학 언제야?", "겨울에 신청돼?",
            # 방학에 「들어가는」 날과, 방학에 하지만 계절학기가 아닌 일
            "여름방학 언제 들어가?", "여름방학은 언제부터 들어가요?", "겨울방학 들어가기 전에 신청돼?", "겨울방학 들어간 뒤에 신청돼?", "여름방학 들어갈 때 신청돼?", "겨울방학 들어갔는데 신청돼?",
            "겨울방학 때 수강신청 놓치면?", "겨울방학에 수강 신청하는 거야?", "여름방학에 학점교류 가도 돼?", "겨울방학에 학점 교류 신청돼?", "겨울방학에 강의실 쓸 수 있어?", "여름방학에 강의평가 해?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("계절수업", search_query(question).split())
                self.assertFalse(is_ai_candidate(question, seasonal))

    def test_only_questions_about_money_in_the_season_get_the_word(self):
        for question, added in (
            ("계절학기 등록금 얼마야?", True), ("여름학기 들으려면 돈 얼마 내?", True), ("겨울 수업 학비", True),
            # '얼마'는 학점을 물을 때도 쓰고, 학기의 등록금은 그대로 등록금이다.
            ("계절학기 학점 얼마나 들을 수 있어?", False), ("등록금 얼마야?", False), ("여름 방학에 등록금 내?", False),
        ):
            with self.subTest(question=question):
                self.assertEqual("수강료" in search_query(question).split(), added)


class SupportTests(unittest.TestCase):
    def test_every_core_word_must_be_in_the_chunk(self):
        late = chunk(Q_ARTICLE_12_2, "제12조의2(별빛 열람 연장)")
        self.assertTrue(is_supported("보름날에 별빛 열람실은 언제까지 여나요", late))
        self.assertFalse(is_supported("별빛 열람실 휴학", late))
        self.assertFalse(is_supported(LEAVE_QUESTION, late))

    def test_spacing_in_the_chunk_does_not_matter(self):
        tie = chunk(Q_TIE, "제30조(모래 시계)")
        for query in ("모래시계", "모래 시계", "시계 모래"):
            with self.subTest(query=query):
                self.assertTrue(is_supported(query, tie))

    def test_paragraph_chunk_counts_its_article_title(self):
        second = chunk(f"{SPLIT_TITLE}\n{Q_SPLIT_SECOND}", f"{SPLIT_TITLE} ②")
        self.assertTrue(is_supported("구름 대출 무지개책", second))

    def test_number_only_question_needs_the_same_article_number(self):
        twelve = chunk(Q_ARTICLE_12, "제12조(별빛 열람)")
        twelve_two = chunk(Q_ARTICLE_12_2, "제12조의2(별빛 열람 연장)")
        self.assertTrue(is_supported("제12조", twelve))
        self.assertFalse(is_supported("제12조", twelve_two))
        self.assertTrue(is_supported("제12조의2", twelve_two))
        self.assertFalse(is_supported("제12조의2", twelve))
        self.assertTrue(is_supported("제12조는 무엇인가요", twelve))

    def test_number_beside_missing_topic_is_not_supported(self):
        twelve = chunk(Q_ARTICLE_12, "제12조(별빛 열람)")
        self.assertFalse(is_supported("제12조 휴학", twelve))
        self.assertTrue(is_supported("제12조 별빛", twelve))

    def test_question_without_core_word_or_number_is_not_supported(self):
        first = chunk(Q_PARTICLE, "제3조(달빛 열람)")
        for query in ("누가 내주나요", "", "\n"):
            with self.subTest(query=query):
                self.assertFalse(is_supported(query, first))

    def test_each_line_of_a_photo_query_is_judged_alone(self):
        # 사진 질문은 질문과 판독문을 줄바꿈으로 잇는다. 한 줄만 통과해도 받는다.
        first = chunk(Q_PARTICLE, "제3조(달빛 열람)")
        self.assertTrue(is_supported("어떤 서류가 필요해요?\n달빛열람증", first))
        self.assertFalse(is_supported("어떤 서류가 필요해요? 달빛열람증", first))
        self.assertFalse(is_supported("어떤 서류가 필요해요?\n얼룩말 풍금", first))


class SupportedSearchTests(unittest.TestCase):
    def test_leave_question_reaches_an_unrelated_article_without_the_check(self):
        # 원인 확인: 검색기만 쓰면 조사 '까지'가 겹친 제12조의2가 1위로 나온다.
        retriever = BM25Retriever(demo_chunks())

        hits = retriever.retrieve(LEAVE_QUESTION)

        self.assertTrue(hits)
        self.assertEqual(hits[0].chunk.article_path, "제12조의2(별빛 열람 연장)")
        self.assertEqual(keep_supported(retriever.retrieve)(LEAVE_QUESTION), [])

    def test_first_supported_candidate_is_kept_in_rank_order(self):
        unrelated = SimpleNamespace(chunk=chunk(Q_ARTICLE_12_2, "제12조의2(별빛 열람 연장)"))
        first = SimpleNamespace(chunk=chunk(Q_TIE, "제30조(모래 시계)"))
        second = SimpleNamespace(chunk=chunk(Q_TIE, "제30조(모래 시계)"))
        queries = []

        def search(query):
            queries.append(query)
            return [unrelated, first, second]

        kept = keep_supported(search)("모래시계를 언제까지 뒤집나요")

        self.assertEqual(queries, ["모래시계를 언제까지 뒤집나요"])
        self.assertEqual(len(kept), 2)
        self.assertIs(kept[0], first)
        self.assertIs(kept[1], second)

    def test_photo_query_keeps_the_article_matching_the_recognized_line(self):
        search = keep_supported(BM25Retriever(demo_chunks()).retrieve)

        hits = search("어떤 서류가 필요해요?\n달빛열람증")

        self.assertTrue(hits)
        self.assertEqual(hits[0].chunk.article_path, "제3조(달빛 열람)")


class AppAnswerTests(unittest.TestCase):
    def ask(self, app, question):
        response = call_app(app, "POST", CHAT, json_body={"message": question})
        self.assertEqual(response.status, 200)
        return response.json()

    def assert_held(self, app, question):
        body = self.ask(app, question)
        self.assertIs(body["answered"], False)
        self.assertEqual(body["answer"], UNANSWERABLE_TEXT)
        self.assertEqual(body["citations"], [])

    def assert_cited(self, app, question, document, article_path, snippet):
        body = self.ask(app, question)
        self.assertIs(body["answered"], True)
        self.assertEqual(body["answer"], snippet)
        self.assertEqual(body["citations"], [{
            "article_path": article_path,
            "document": document["document_title"],
            "effective_date": document["effective_date"].isoformat(),
            "snippet": snippet,
            "source_url": document["source_url"],
        }])

    def test_demo_app_holds_questions_outside_the_regulation(self):
        app = create_demo_app()
        for question in HELD_QUESTIONS:
            with self.subTest(question=question):
                self.assert_held(app, question)

    def test_demo_app_keeps_answering_reworded_questions(self):
        app = create_demo_app()
        document = {
            "document_title": DOCUMENT_TITLE,
            "effective_date": EFFECTIVE_DATE,
            "source_url": None,
        }
        for question, article_path, snippet in KEPT_DEMO_QUESTIONS:
            with self.subTest(question=question):
                self.assert_cited(app, question, document, article_path, snippet)

    def test_multi_document_app_holds_questions_outside_the_regulations(self):
        app = create_regulations_app([OBSERVATORY, WOODSHOP])
        for question in (*HELD_QUESTIONS, "달무리 망원경 휴학"):
            with self.subTest(question=question):
                self.assert_held(app, question)

    def test_multi_document_app_keeps_answering_from_each_document(self):
        app = create_regulations_app([OBSERVATORY, WOODSHOP])
        cases = (
            ("망원경은 며칠 전에 예약하나요", OBSERVATORY, "제1조(망원경 예약)", OBSERVATORY_BOOKING),
            ("별지도를 며칠 동안 빌리나요", OBSERVATORY, "제2조(별지도 대여)", OBSERVATORY_MAP),
            (
                "그믐날에 관측실은 언제까지 여나요",
                OBSERVATORY,
                "제3조(관측 연장)",
                OBSERVATORY_LATE,
            ),
            ("대패는 누가 내어 주나요", WOODSHOP, "제1조(대패 사용)", WOODSHOP_PLANE),
            ("제1조 대패", WOODSHOP, "제1조(대패 사용)", WOODSHOP_PLANE),
        )
        for question, document, article_path, snippet in cases:
            with self.subTest(question=question):
                self.assert_cited(app, question, document, article_path, snippet)

    def test_apps_send_only_the_cleaned_query_to_the_retriever(self):
        original = BM25Retriever.retrieve
        queries = []

        def recording(retriever, query, top_k=5, **options):
            queries.append(query)
            return original(retriever, query, top_k, **options)

        with mock.patch.object(BM25Retriever, "retrieve", recording):
            demo = create_demo_app()
            several = create_regulations_app([OBSERVATORY, WOODSHOP])
            built = build_regulations_retrieval([OBSERVATORY, WOODSHOP])
            for app in (demo, several):
                with self.subTest(app=app):
                    queries.clear()
                    self.assert_held(app, GRADUATION_QUESTION)
                    self.assertEqual(queries, ["졸업 학점 이수 졸업학점"])
            queries.clear()
            relaxed = built.chat_retrieval.build_result(
                "망원경은 며칠 전에 예약해야 하나요", None, relaxed=True
            )

        self.assertEqual(queries, ["망원경 전에 예약"])
        self.assertEqual(
            [c["article_path"] for c in relaxed["citations"]][:1], ["제1조(망원경 예약)"]
        )

    LEAVE = {
        "source": "\n".join((
            "제1조(휴학시기) 가상의 휴학은 별빛 기간에 한다. 달빛휴학원을 낸다.",
            "제2조(구름신청 취소) 가상의 휴학을 한 사람의 구름 신청은 지운다. "
            + "종이배와 종이학을 접어 창가에 둔다. " * 12,
            "제3조(등대 놀이) 종을 울린다.",
            "제4조(달빛 놀이) 가상의 달빛 신청은 밤에, 별빛 신청은 새벽에 한다.",
        )),
        "document_title": "가상 구름 휴학 규정",
        "effective_date": date(2099, 7, 8),
        "source_url": None,
    }

    def test_without_ai_only_the_first_candidate_is_quoted(self):
        # 질문의 낱말이 우연히 다 든 제2조가 아래 순위에 있어도, 1위가 판정을 통과하지 못하면 보류한다.
        question = "휴학 신청은 언제까지 해요?"
        retrieval = build_regulations_retrieval([self.LEAVE]).chat_retrieval
        ranked = [hit.chunk.article_path for hit in retrieval.raw_search(question)]
        self.assertEqual(ranked[0], "제1조(휴학시기)")
        self.assertIn("제2조(구름신청 취소)", ranked)
        self.assertEqual(retrieval.build_result(question, None)["citations"], [])
        # AI가 켜진 채팅은 두 조를 모두 받아 스스로 고른다.
        relaxed = retrieval.build_result(question, None, relaxed=True)
        self.assertEqual([c["article_path"] for c in relaxed["citations"]], ranked)

    def test_photo_lines_are_still_judged_in_rank_order(self):
        retrieval = build_regulations_retrieval([self.LEAVE]).chat_retrieval
        # 첫 줄은 규정에 없는 '접수증' 때문에 통과하지 못하고, 둘째 줄(판독문)은 2위 조문에 맞는다.
        query = "휴학시기 접수증은 언제 내요?\n종이학"
        ranked = [hit.chunk.article_path for hit in retrieval.raw_search(query)]
        self.assertEqual(ranked[:2], ["제1조(휴학시기)", "제2조(구름신청 취소)"])
        cited = [c["article_path"] for c in retrieval.build_result(query, None)["citations"]]
        self.assertEqual(cited, ["제2조(구름신청 취소)"])

    def test_long_article_leaves_room_for_other_articles(self):
        marks = "①②③④⑤⑥"
        source = "\n".join((
            "제1조(별빛 장부)",
            *(f"{mark} 가상의 별빛 장부를 {mark} 칸에 적는다. 장부는 별빛 아래 둔다." for mark in marks),
            "제2조(달빛 기록) 가상의 별빛 장부는 달빛 아래에서도 본다. " + "종이배를 접는다. " * 6,
            "제3조(구름 놀이) 종을 울린다.",
        ))
        document = {**self.LEAVE, "source": source}
        retrieval = build_regulations_retrieval([document], max_chars=60).chat_retrieval
        result = retrieval.build_result("별빛 장부는 어떻게 적나요", None, relaxed=True)
        paths = [c["article_path"] for c in result["citations"]]
        self.assertEqual(sum(path.startswith("제1조") for path in paths), 2)
        self.assertIn("제2조(달빛 기록)", paths)

    def test_article_asked_by_number_reaches_the_ai_with_all_its_paragraphs(self):
        source = "\n".join((
            "제1조(별빛 장부)",
            *(f"{mark} 가상의 별빛 장부를 {mark} 칸에 적는다. 장부는 별빛 아래 둔다." for mark in "①②③④"),
            "제2조(달빛 기록) 가상의 규정 내용은 달빛 아래에서 본다.",
            "제3조(구름 놀이) 종을 울린다.",
        ))
        retrieval = build_regulations_retrieval(
            [{**self.LEAVE, "source": source}], max_chars=40
        ).chat_retrieval
        # '규정', '내용'은 제1조 본문에 없는 말이다.
        for question in ("제1조 알려줘", "제1조 내용 알려줘", "가상 규정 제1조 설명해줘"):
            with self.subTest(question=question):
                result = retrieval.build_result(question, None, relaxed=True)
                paths = [c["article_path"] for c in result["citations"]]
                self.assertEqual(sum(path.startswith("제1조") for path in paths), 4)
                self.assertTrue(paths[0].startswith("제1조"))

    def test_single_chunk_app_answers_its_topic_and_holds_the_rest(self):
        document = {
            "document_title": "가상 반딧불 등대 규정",
            "effective_date": date(2099, 5, 6),
            "source_url": None,
        }
        app = create_regulation_app(LANTERN_ARTICLE, **document)

        self.assert_cited(app, "반딧불등", document, "제1조(반딧불 등대)", LANTERN_ARTICLE)
        self.assert_cited(
            app, "반딧불등은 누가 켜나요", document, "제1조(반딧불 등대)", LANTERN_ARTICLE
        )
        # 조각이 하나면 검색기는 한 낱말만 겹쳐도 후보를 낸다.
        self.assert_held(app, "등대지기는 휴학을 하나요")


if __name__ == "__main__":
    unittest.main()

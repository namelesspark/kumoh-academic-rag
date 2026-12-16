"""검색 후보를 답으로 쓸지 가리는 판정을 가상 규정으로 확인한다.

판정은 검색기가 낸 후보를 다시 읽어, 질문의 핵심 낱말이 본문에 모두 있는 조각만
남긴다. 여기서는 낱말 고르기, 조각 판정, 앱 응답을 차례로 본다. 모든 문장은 지어낸
것이고 서버는 띄우지 않는다.
"""

import unittest
from datetime import date
from types import SimpleNamespace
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
    is_ai_candidate,
    is_supported,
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

        self.assertEqual(query, "졸업 학점 이수")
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
        self.assertEqual(queries, [("졸업 학점 이수", ()), ("졸업", ("시기", "기간"))])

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
        with mock.patch.dict(SYNONYMS, {}, clear=True):
            self.assertFalse(is_ai_candidate("계절학기", self.SEASON_CLASS))

    def test_missed_question_form_query(self):
        # 코어 쪽 테스트가 이 리터럴을 쓴다.
        self.assertEqual(
            search_query("계절학기에 몇 학점까지 들을 수 있나요"), "계절학기 학점 들을 계절수업"
        )
        self.assertEqual(
            search_query("계절학기는 몇 학점까지 들을 수 있나요"), "계절학기 학점 들을 계절수업"
        )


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
                    self.assertEqual(queries, ["졸업 학점 이수"])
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

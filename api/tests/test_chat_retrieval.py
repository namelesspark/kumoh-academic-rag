"""가상 규정 검색 결과가 채팅 인용으로 전달되는지 확인한다."""

import ast
import sys
import unittest
from datetime import date
from pathlib import Path

from api.tests.asgi_harness import call_app
from core.tests.retrieval_cases import CASES, MAX_CHARS, MISMATCH_QUERY, SOURCE

API_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(API_DIR), str(API_DIR.parent / "core" / "src")]

from app.main import create_app
from app.services.chat_retrieval import AI_CANDIDATE_LIMIT, ChatRetrieval
from app.services.chat_stub import (
    ANSWERED_TEXT,
    FICTIONAL_CITATION,
    FICTIONAL_QUESTION,
    UNANSWERABLE_TEXT,
)
from kumoh_rag_core.chunking import chunk_articles
from kumoh_rag_core.retrieval import BM25Retriever


CHAT = "/api/v1/chat"
DOCUMENT = "가상 구름 도서관 규정"
EFFECTIVE_DATE = date(2099, 2, 3)
SOURCE_URL = "https://example.invalid/regulations/cloud-library"


class ChatRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        retriever = BM25Retriever(chunk_articles(SOURCE, max_chars=MAX_CHARS))
        cls.retrieval = ChatRetrieval(
            search=retriever.retrieve,
            source=SOURCE,
            document_title=DOCUMENT,
            effective_date=EFFECTIVE_DATE,
            source_url=SOURCE_URL,
        )

    def post_chat(self, app, question):
        response = call_app(app, "POST", CHAT, json_body={"message": question})
        self.assertEqual(response.status, 200)
        return response.json()

    def test_top_ranked_article_cites_verbatim_source_and_metadata(self):
        app = create_app(chat_retrieval=self.retrieval)

        for case in CASES:
            with self.subTest(case=case.name):
                body = self.post_chat(app, case.query)

                self.assertTrue(body["answered"])
                self.assertFalse(body["personalized"])
                expected_citation = {
                    "article_path": case.article_path,
                    "document": DOCUMENT,
                    "effective_date": EFFECTIVE_DATE.isoformat(),
                    "snippet": case.quote,
                    "source_url": SOURCE_URL,
                }
                self.assertEqual(body["citations"], [expected_citation])

    def test_no_match_returns_existing_department_guidance(self):
        app = create_app(chat_retrieval=self.retrieval)

        for question in (MISMATCH_QUERY, "가상의 날씨"):
            with self.subTest(question=question):
                body = self.post_chat(app, question)

                self.assertFalse(body["answered"])
                self.assertEqual(body["citations"], [])
                self.assertEqual(body["answer"], UNANSWERABLE_TEXT)

    def test_retrieval_and_default_apps_keep_separate_configuration(self):
        search_app = create_app(chat_retrieval=self.retrieval)
        default_app = create_app()
        stub_citation = {
            **FICTIONAL_CITATION,
            "effective_date": FICTIONAL_CITATION["effective_date"].isoformat(),
        }

        for request_number in range(2):
            with self.subTest(request_number=request_number):
                default = self.post_chat(default_app, FICTIONAL_QUESTION)
                search = self.post_chat(search_app, FICTIONAL_QUESTION)

                self.assertTrue(default["answered"])
                self.assertEqual(default["answer"], ANSWERED_TEXT)
                self.assertEqual(default["citations"], [stub_citation])
                self.assertFalse(search["answered"])
                self.assertEqual(search["answer"], UNANSWERABLE_TEXT)
                self.assertEqual(search["citations"], [])

    def test_api_source_does_not_import_core(self):
        app_dir = API_DIR / "app"
        for path in sorted(app_dir.rglob("*.py")):
            with self.subTest(path=path.relative_to(app_dir)):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                modules = []
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        modules.extend(alias.name for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        modules.append(node.module)

                for module in modules:
                    self.assertNotEqual(module.split(".", 1)[0], "kumoh_rag_core")


class RelaxedRetrievalTests(unittest.TestCase):
    def retrieval(self, texts, sections=()):
        from types import SimpleNamespace
        from app.services.chat_relevance import keep_supported
        documents = []
        hits = []
        for index, text in enumerate(texts):
            chunk = SimpleNamespace(text=text, start=0, end=len(text), article_path=f"제{index + 1}조", headings=sections[index] if sections else (), student_words=())
            document = dict(source=text, document_title=f"가상 문서 {index}", effective_date=date(2099, 1, index + 1), source_url=f"https://example.invalid/{index}")
            documents.append(document)
            chunk.document = document
            hits.append(SimpleNamespace(chunk=chunk))
        search = lambda query: hits
        return ChatRetrieval(search=keep_supported(search), raw_search=search, document_for_chunk=lambda chunk: chunk.document, **documents[0])

    def test_examples_stems_and_article_numbers(self):
        from types import SimpleNamespace
        from app.services.chat_relevance import is_ai_candidate
        for query, text in (("별빛 열람실은 언제 열어?", "별빛 열람실은 자정에 연다"),
                            ("무지개책은 며칠 동안 빌려?", "무지개책은 사흘 동안 빌린다")):
            retrieval = self.retrieval([text])
            self.assertFalse(retrieval.build_result(query, None)["answered"])
            self.assertTrue(retrieval.build_result(query, None, relaxed=True)["answered"])
        for query, text, expected in (("연장해", "연장은 가능하다", True), ("열어", "열람실", False),
                                      ("제1조", "가상", True), ("제2조", "가상", False),
                                      ("없는말\n연장해", "연장 가능", True)):
            self.assertEqual(is_ai_candidate(query, SimpleNamespace(text=text, article_path="제1조", student_words=())), expected)

    def test_rank_budget_and_document_metadata(self):
        for lengths, count in (((1000, 1000, 1000, 10), 3), ((1000, 1000, 1001, 10), 2),
                               ((3001, 10, 10, 10), 1), ((1600, 1500, 10, 10), 1)):
            texts = ["가상" + "나" * (length - 2) for length in lengths]
            body = self.retrieval(texts).build_result("가상", None, relaxed=True)
            self.assertEqual(len(body["citations"]), count)
            self.assertEqual(body["answer"], texts[0])
            for index, citation in enumerate(body["citations"]):
                self.assertEqual(citation["snippet"], texts[index])
                self.assertEqual(citation["document"], f"가상 문서 {index}")
                self.assertEqual(citation["effective_date"], date(2099, 1, index + 1))
                self.assertEqual(citation["source_url"], f"https://example.invalid/{index}")

    def test_fifth_candidate_is_sent_and_sixth_is_not(self):
        # 가짜 검색 함수가 순위를 정한다. 제목 가산과 무관하게 넘긴 순서 그대로다.
        self.assertEqual(AI_CANDIDATE_LIMIT, 5)
        texts = [f"가상 후보 {rank}위" for rank in range(1, 7)]
        retrieval = self.retrieval(texts)

        relaxed = retrieval.build_result("가상", None, relaxed=True)
        strict = retrieval.build_result("가상", None)

        self.assertEqual([c["snippet"] for c in relaxed["citations"]], texts[:5])
        self.assertEqual([c["article_path"] for c in relaxed["citations"]][-1], "제5조")
        self.assertEqual([c["snippet"] for c in strict["citations"]], texts[:1])

    def test_the_article_that_holds_the_answer_is_always_there(self):
        """한 번에 몇 학점까지 듣는지 적은 조가 밀려나 있으면 따로 찾아 맨 앞에 두고, 이미 와 있으면 아무것도 바꾸지 않는다."""
        from types import SimpleNamespace
        season, other = ("제2장 가상", "제2절 계절수업"), ("제2장 가상", "제1절 정규학기")
        text = "가상 계절수업의 학점은 졸업에 든다"

        def hit(path, headings=season):
            return SimpleNamespace(chunk=SimpleNamespace(text=text, start=0, end=len(text), article_path=path, headings=headings))

        a, b, c, d, e = (hit(f"제{number}조(놀이)") for number in range(1, 6))
        out, limit, same_name = hit("제20조(놀이)", other), hit("제9조(수강학점) ①"), hit("제30조(수강학점)", other)
        asked = "졸업까지 12학점 남았는데 여름 계절로 채우면 졸업돼?"
        for question, found, apart, wanted in (
            (asked, [a, b, c, d, out], [same_name, limit], [limit, a, b, c, d]),
            (asked, [a, b, c, d, e, out, limit], [limit], [limit, a, b, c, d]),
            (asked, [a, b], [limit], [limit, a, b]),
            # 다섯째 자리에 있다가 계절수업이 아닌 조에 밀려나도 다시 넣는다.
            (asked, [a, b, c, d, limit, out], [limit], [limit, a, b, c, d]),
            (asked, [a, b, limit, c, d, out], None, [a, b, limit, c, out]),
            (asked, [a, b, c, d, out], [same_name, a], [a, b, c, d, out]),
            (asked, [a, b, c, d, out], [], [a, b, c, d, out]),
            # 붙여 쓴 질문은 띄워서 본다. 붙은 채로는 「열두 학점」이 몇 학점인지 읽지 못한다.
            ("졸업까지열두학점남았는데계절로채우면졸업돼?", [a, b, c, d, out], [limit], [limit, a, b, c, d]),
            ("졸업까지 3학점 남았는데 여름 계절로 채우면 졸업돼?", [a, b, c, d, out], None, [a, b, c, d, out]),
            ("계절수업은 언제 해?", [a, b, c, d, out], None, [a, b, c, d, out]),
        ):
            with self.subTest(question=question, wanted=[each.chunk.article_path for each in wanted]):
                searched = []

                def search(query):
                    searched.append(query)
                    return apart if query == "계절수업 수강학점" else found

                document = dict(source=text, document_title="가상 문서", effective_date=date(2099, 1, 1), source_url="https://example.invalid/1")
                retrieval = ChatRetrieval(search=lambda query: self.fail("엄격한 검색은 쓰지 않는다"), raw_search=search, document_for_chunk=lambda chunk: document, **document)
                result = retrieval.build_result(question, None, relaxed=True)
                self.assertEqual([citation["article_path"] for citation in result["citations"]], [each.chunk.article_path for each in wanted])
                self.assertEqual(searched[1:], [] if apart is None else ["계절수업 수강학점"])

    def test_the_order_stays_when_the_text_alone_brings_both_halves_of_the_answer(self):
        """계절수업으로 졸업할 수 있는지 물었을 때 조문의 글만으로 두 조가 다 오면 그 차례를 쓴다. 하나라도 빠지면 학생의 말까지 보태 찾는다."""
        from types import SimpleNamespace
        season, other = ("제2장 가상", "제2절 계절수업"), ("제2장 가상", "제1절 정규학기")
        text = "가상 계절수업의 학점은 졸업에 든다"

        def hit(path, headings=season):
            return SimpleNamespace(chunk=SimpleNamespace(text=text, start=0, end=len(text), article_path=path, headings=headings))

        a, b, c, d = (hit(f"제{number}조(놀이)") for number in range(1, 5))
        who, counted, same_name, limit = hit("제7조(수강대상자) ②"), hit("제8조(성적인정)"), hit("제30조(성적인정)", other), hit("제9조(수강학점)")
        asked, spoken = "졸업까지 3학점 남았는데 여름 계절로 채우면 졸업돼?", [counted, who, b]
        for question, in_the_text, wanted in (
            (asked, [a, who, counted], [a, who, counted]),
            ("방학에 3학점 들으면 졸업돼?", [a, who, counted], [a, who, counted]),
            # 붙여 쓴 질문은 띄워서 찾는다.
            ("졸업까지3학점남았는데여름계절로채우면졸업돼?", [a, who, counted], [a, who, counted]),
            # 두 조가 다 오지 않았다. 계절수업이 아닌 절의 조나 다섯 자리 밖의 조는 온 것이 아니다.
            *((asked, missing, spoken) for missing in ([], [a, who], [a, counted], [a, who, same_name], [a, b, c, d, who, counted])),
            # 많이 모자란 학생에게 꼭 있어야 하는 조는 그 뒤에 따로 넣는다.
            ("졸업까지 12학점 남았는데 여름 계절로 채우면 졸업돼?", [a, who, counted], [limit, a, who, counted]),
            # 졸업을 묻지 않은 질문은 늘 학생의 말까지 보탠다.
            ("계절학기 몇 학점까지 들을 수 있어?", None, spoken), ("졸업하려면 몇 학점 들어야 해?", None, spoken),
        ):
            with self.subTest(question=question, wanted=[each.chunk.article_path for each in wanted]):
                searched = []

                def text_search(query):
                    self.assertIsNotNone(in_the_text, "조문의 글만으로 찾지 않는다")
                    searched.append(query)
                    return in_the_text

                document = dict(source=text, document_title="가상 문서", effective_date=date(2099, 1, 1), source_url="https://example.invalid/1")
                retrieval = ChatRetrieval(
                    search=lambda query: self.fail("엄격한 검색은 쓰지 않는다"), document_for_chunk=lambda chunk: document,
                    raw_search=lambda query: [limit] if query == "계절수업 수강학점" else spoken, text_search=text_search, **document,
                )
                found = [citation["article_path"] for citation in retrieval.build_result(question, None, relaxed=True)["citations"]]
                self.assertEqual(found, [each.chunk.article_path for each in wanted])
                if question.startswith("졸업까지3"):
                    self.assertTrue(searched[0].startswith("졸업까지 3학점 남았는데 "), searched)
                # 외국어 질문을 옮긴 글은 늘 학생의 말까지 보탠다. 꼭 있어야 하는 조는 똑같이 넣는다.
                searched.clear()
                found = [citation["article_path"] for citation in retrieval.build_result(question, None, relaxed=True, translated=True)["citations"]]
                self.assertEqual(found, [each.chunk.article_path for each in ([limit] if "12학점" in question else []) + spoken])
                self.assertEqual(searched, [])

    def test_the_last_seat_goes_to_an_article_outside_the_seasonal_section(self):
        season, other = ("제2장 가상", "제2절 계절 수업"), ("제1장 가상", "제1절 수강신청")
        for sections, expected in (
            ([season] * 7 + [other, other], [1, 2, 3, 4, 8]),
            # 다른 절의 조가 이미 있거나, 더 없거나, 자리가 남으면 순위 그대로다.
            ([season, other] + [season] * 5 + [other], [1, 2, 3, 4, 5]),
            ([season] * 7, [1, 2, 3, 4, 5]),
            ([season] * 3 + [other], [1, 2, 3, 4]),
            # 계절수업이 아닌 절은 다섯 자리를 다 채워도 그대로 둔다. 장의 이름은 보지 않는다.
            ([other] * 6 + [season], [1, 2, 3, 4, 5]),
            ([("제2장 시간제등록 및 계절수업", "제1절 시간제등록")] * 6 + [()], [1, 2, 3, 4, 5]),
        ):
            with self.subTest(sections=sections):
                texts = [f"가상 후보 {rank}위" for rank in range(1, len(sections) + 1)]
                retrieval = self.retrieval(texts, sections)
                body = retrieval.build_result("가상", None, relaxed=True)
                self.assertEqual([c["snippet"] for c in body["citations"]], [texts[rank - 1] for rank in expected])
                self.assertEqual([c["snippet"] for c in retrieval.build_result("가상", None)["citations"]], texts[:1])

    def test_budget_drops_the_lowest_ranks_among_five(self):
        cases = (
            ((700, 700, 700, 700, 700, 10), 4),
            ((600, 600, 600, 600, 600, 10), 5),
            ((2000, 900, 200, 10, 10, 10), 2),
            ((3500, 10, 10, 10, 10, 10), 1),
        )
        for lengths, count in cases:
            with self.subTest(lengths=lengths):
                texts = ["가상" + "나" * (length - 2) for length in lengths]
                body = self.retrieval(texts).build_result("가상", None, relaxed=True)
                self.assertEqual([c["snippet"] for c in body["citations"]], texts[:count])
                self.assertEqual(body["answer"], texts[0])

"""조가 놓인 장·절의 이름을 잃지 않고, 계절수업과 대학원의 조를 그 이름으로 가리는지 확인한다.

장과 절은 서랍장의 이름표와 같다. 「신청 및 변경」이라는 종이는 어느 서랍에 들어 있는지 알아야 무슨
신청인지 안다. 모든 입력은 가상의 규정 문장이다.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kumoh_rag_core.chunking import chunk_articles
from kumoh_rag_core.parsing import parse_articles
from kumoh_rag_core.retrieval import BM25Retriever

NEWLINES = ("\n", "\r\n")
SCHOOL = """제1장 총칙
제1조(목적) 가상 종이학교의 놀이를 정한다.
제2장 수업
제1절 놀이 신청
제2조(놀이 신청 시기) 학생은 매 학기 정한 날에 놀이를 신청한다.
제3조(놀이 신청 변경) 놀이를 바꾸려는 학생은 변경 기간에 신청한다. 취소도 같다.
제2절 성적
제4조(성적 평가) 성적은 별 다섯 개로 적는다. 별 하나는 낙제다.
제3장 공개놀이․시간제등록 및 계절수업
제1절 공개놀이
제5조(공개놀이 신청) 마을 사람은 누구나 신청할 수 있다.
제2절 계절수업
제6조(신청 및 변경) 놀이 신청의 취소는 수업일수의 절반까지 할 수 있다.
제7조(놀이비) 놀이비를 내지 않으면 신청이 취소된다.
제4장 대학원
제1절 대학원 놀이
제8조(성적 평가) 별 세 개 이상이어야 한다.
"""


def names(source):
    return [(article.article_path.split("(")[0], article.headings) for article in parse_articles(source)]


class SectionNamesTests(unittest.TestCase):
    def test_every_article_keeps_the_chapter_and_section_it_sits_in(self):
        for newline in NEWLINES:
            with self.subTest(newline=newline):
                self.assertEqual(names(SCHOOL.replace("\n", newline)), [
                    ("제1조", ("제1장 총칙",)),
                    ("제2조", ("제2장 수업", "제1절 놀이 신청")),
                    ("제3조", ("제2장 수업", "제1절 놀이 신청")),
                    ("제4조", ("제2장 수업", "제2절 성적")),
                    ("제5조", ("제3장 공개놀이․시간제등록 및 계절수업", "제1절 공개놀이")),
                    ("제6조", ("제3장 공개놀이․시간제등록 및 계절수업", "제2절 계절수업")),
                    ("제7조", ("제3장 공개놀이․시간제등록 및 계절수업", "제2절 계절수업")),
                    ("제8조", ("제4장 대학원", "제1절 대학원 놀이")),
                ])

    def test_articles_outside_any_chapter_have_no_name(self):
        article = "제1조(별) 별을 접는다."
        for source in (
            article,
            f"가상의 전문이다.\n{article}",
            f"제1장 밤하늘\n제9조(달) 달을 접는다.\n부칙\n{article}",
            f"제1장 밤하늘\n제1절 별\n부 칙 <2099.1.1.>\n{article}",
        ):
            with self.subTest(source=source):
                self.assertEqual(names(source)[-1], ("제1조", ()))

    def test_a_new_chapter_closes_the_section_before_it(self):
        self.assertEqual(names("제1장 밤\n제1절 별\n제1조(별) 접는다.\n제2장 낮\n제2조(해) 접는다.")[-1], ("제2조", ("제2장 낮",)))

    def test_a_chapter_or_section_added_between_two_others_is_read_too(self):
        source = "제1장 밤\n제1절 별\n제1조(별) 접는다.\n제1절의2 달\n제2조(달) 접는다.\n제1장의2 낮 <신설 2099.1.1.>\n제3조(해) 접는다."
        self.assertEqual(names(source), [("제1조", ("제1장 밤", "제1절 별")), ("제2조", ("제1장 밤", "제1절의2 달")), ("제3조", ("제1장의2 낮",))])

    def test_a_section_without_a_chapter_is_kept(self):
        self.assertEqual(names("제1절 별\n제1조(별) 접는다.\n제2절 달\n제2조(달) 접는다."),
                         [("제1조", ("제1절 별",)), ("제2조", ("제2절 달",))])

    def test_revision_marks_and_extra_spaces_are_not_part_of_the_name(self):
        for line in (
            "제2절 별 놀이 <개정 2099.1.1.>", "제2절  별\t놀이 <신설 2099.1.1.> <개정 2100.1.1., 2101.1.1.>",
            "  제2절 별 놀이 (개정 2099. 1. 1.)  ", "제2절 별 놀이<2099.1.1.>",
        ):
            with self.subTest(line=line):
                self.assertEqual(names(f"제1장 밤\n{line}\n제1조(별) 접는다."), [("제1조", ("제1장 밤", "제2절 별 놀이"))])
        # 숫자로 된 날짜가 없는 괄호는 이름이다.
        self.assertEqual(names("제1장 밤(별과 달)\n제1조(별) 접는다."), [("제1조", ("제1장 밤(별과 달)",))])

    def test_removed_articles_and_sentences_do_not_move_the_place(self):
        for line in ("제2조 삭제 <2099.1.1.>", "제3조 삭제", "제2절에 따른다.", "제2절 의 규정에 따른다.", "제3장 에 따른 놀이는 제외한다."):
            with self.subTest(line=line):
                source = f"제1장 밤\n제1절 별\n제1조(별) 접는다.\n{line}\n제4조(달) 접는다."
                self.assertEqual(names(source)[-1], ("제4조", ("제1장 밤", "제1절 별")))

    def test_every_node_of_an_article_has_the_same_name(self):
        (article,) = parse_articles("제1장 밤\n제1조(별)\n① 접는다.\n1. 종이\n② 붙인다.")
        first, second = article.children
        for node in (article, first, *first.children, second):
            with self.subTest(path=node.article_path):
                self.assertEqual(node.headings, ("제1장 밤",))

    def test_chunks_carry_the_name_beside_the_untouched_original_text(self):
        source = "제1장 밤\r\n제2절 별 놀이\r\n제1조(별) 별을 접는다.\r\n① 종이를 고른다.\r\n② 풀을 붙인다.\r\n제3절 달\r\n제2조(달) 달을 접는다."
        for limit in (1, 20, 1000):
            with self.subTest(limit=limit):
                chunks = chunk_articles(source, max_chars=limit)
                self.assertEqual({(chunk.article_path[:3], chunk.headings) for chunk in chunks},
                                 {("제1조", ("제1장 밤", "제2절 별 놀이")), ("제2조", ("제1장 밤", "제3절 달"))})
                for chunk in chunks:
                    # 위치와 글은 원문 그대로다. 이름은 글에 섞지 않는다.
                    original = source[chunk.start:chunk.end]
                    self.assertTrue(chunk.text.endswith(original))
                    self.assertNotIn("절", chunk.text)
                    self.assertNotIn("밤", chunk.text)


class SectionNameSearchTests(unittest.TestCase):
    def setUp(self):
        self.search = BM25Retriever(chunk_articles(SCHOOL))

    def paths(self, query, top_k=3, **options):
        return [hit.chunk.article_path.split("(")[0] for hit in self.search.retrieve(query, top_k, **options)]

    def test_a_seasonal_or_graduate_article_is_known_by_the_name_of_its_section(self):
        # 제7조의 글에는 「계절수업」이, 제8조의 글에는 「대학원」이 없다.
        self.assertNotIn("계절", self.search._chunks[6].text)
        self.assertNotIn("대학원", self.search._chunks[7].text)
        self.assertEqual(self.paths("계절수업 놀이비", 1), ["제7조"])
        self.assertEqual(self.paths("대학원 성적 평가", 1), ["제8조"])

    def test_an_ordinary_question_gets_the_ordinary_article_first(self):
        # 계절수업 절과 대학원 절의 조는 글이 짧거나 낱말이 더 겹쳐도 앞서지 않는다.
        for query, expected in (
            ("놀이 신청 취소", "제3조"), ("놀이 신청 변경 취소", "제3조"),
            ("성적 평가는 별 몇 개", "제4조"), ("성적 평가 별 세 개 이상", "제4조"),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.paths(query, 1), [expected])

    def test_the_other_place_stays_among_the_candidates(self):
        self.assertIn("제6조", self.paths("놀이 신청 취소 수업일수", 5))

    def test_a_seasonal_question_gets_the_articles_of_that_section(self):
        for word in ("계절학기", "계절 학기", "계절수업", "계절 수업", "여름학기", "겨울 학기", "여름 계절학기", "계절",
                     "하계학기", "동계 계절수업", "하계 학기", "여름 수업", "겨울수업"):
            with self.subTest(word=word):
                self.assertEqual(self.paths(f"{word} 신청 취소는 언제까지", 2), ["제6조", "제7조"])
                # 어느 말로 부르든 순위와 점수가 모두 같다.
                self.assertEqual(self.search.retrieve(f"{word} 신청 취소는 언제까지", 9),
                                 self.search.retrieve("계절학기 신청 취소는 언제까지", 9))

    def test_a_vacation_alone_is_not_a_season(self):
        # 방학에 듣는 수업인지는 질문을 다듬는 쪽(api)이 가려 「계절수업」을 붙여 보낸다.
        for word in ("여름방학", "겨울 방학", "하계휴가", "동계", "여름방학 들어", "겨울방학에 듣는 과목"):
            with self.subTest(word=word):
                self.assertEqual(self.paths(f"{word} 놀이 신청 취소", 1), ["제3조"])
                self.assertEqual(self.paths(f"{word} 놀이 신청 취소 계절수업", 1), ["제6조"])

    def test_an_article_elsewhere_that_names_the_season_goes_ahead_of_its_neighbours(self):
        source = """제1장 수업
제1조(세 번) 벌점은 세 번까지 받는다.
제2조(기록) 한 번 받은 벌점은 계절수업에서 별을 모아도 지우지 않는다.
제3조(날짜) 계절수업의 날짜는 따로 정한다.
제2장 계절수업
제4조(놀이) 하루에 두 번 논다.
"""
        retriever = BM25Retriever(chunk_articles(source, 200))
        found = lambda query: [hit.chunk.article_path.split("(")[0] for hit in retriever.retrieve(query, 5)]
        self.assertEqual(found("벌점"), ["제1조", "제2조"])
        # 계절수업을 적었어도 나머지 낱말이 걸리지 않은 제3조는 나오지 않는다.
        self.assertEqual(found("계절학기 벌점"), ["제4조", "제2조", "제1조"])

    def test_a_graduate_question_gets_the_graduate_article_ahead_of_its_twin(self):
        source = """제1장 학사
제1조(별의 수) 별은 열 개를 모은다.
제2조(달) 달은 하나다.
제2장 대학원
제3조(별의 수) 별은 열 개를 모은다.
제4조(해) 해는 하나다.
"""
        retriever = BM25Retriever(chunk_articles(source))
        found = lambda query: [hit.chunk.article_path.split("(")[0] for hit in retriever.retrieve(query, 5)]
        self.assertEqual(found("별은 몇 개"), ["제1조", "제3조"])
        # 석사와 박사는 글에도 장의 이름에도 없는 말이다. 나머지 낱말이 걸리지 않은 제4조는 나오지 않는다.
        for word in ("석사", "박사과정"):
            with self.subTest(word=word):
                self.assertEqual(found(f"{word} 별은 몇 개"), ["제3조", "제1조"])

    def test_a_graduate_article_that_only_says_graduate_school_does_not_go_ahead(self):
        source = """제1장 학사
제1조(달의 이름) 달이 지는 날에 달의 이름을 지운다.
제2장 대학원
제2조(가상대학원위원회) 가상의 대학원위원회를 둔다. 과정은 둘이다.
제3조(별의 수) 별은 열 개를 모은다.
"""
        retriever = BM25Retriever(chunk_articles(source))
        plain = BM25Retriever(chunk_articles(source))
        plain._graduate = [False] * 3
        for word in ("대학원", "대학원생", "석사과정"):
            with self.subTest(word=word):
                score = {hit.chunk.start: hit.score for hit in retriever.retrieve(f"{word} 달의 이름")}
                base = {hit.chunk.start: hit.score for hit in plain.retrieve(f"{word} 달의 이름")}
                self.assertEqual(len(base), 2)
                # 대학원이라는 말만 맞은 제2조는 앞당기지도 낮추지도 않는다.
                self.assertEqual(score, base)

    def test_a_seasonal_question_about_graduate_school_still_gets_the_season_first(self):
        source = """제1장 대학원
제1조(대학원) 가상의 대학원을 둔다.
제2조(대학원의 달) 가상의 대학원은 달을 센다.
제2장 계절수업
제3조(놀이) 하루에 두 번 논다.
제4조(놀이비) 놀이비를 낸다.
"""
        retriever = BM25Retriever(chunk_articles(source))
        found = [hit.chunk.article_path.split("(")[0] for hit in retriever.retrieve("대학원 계절학기", 3)]
        self.assertEqual(found, ["제3조", "제4조", "제1조"])

    def test_a_seasonal_word_alone_lists_that_section(self):
        self.assertEqual(self.paths("계절학기", 2), ["제6조", "제7조"])

    def test_a_document_without_a_seasonal_section_searches_the_word_itself(self):
        search = BM25Retriever(chunk_articles("제1조(별) 계절학기 별을 접는다.\n제2조(달) 달을 접는다."))
        self.assertEqual([hit.chunk.article_path for hit in search.retrieve("계절학기 놀이")], ["제1조(별)"])
        search = BM25Retriever(chunk_articles("제1조(별) 별을 접는다.\n제2조(달) 달을 접는다."))
        self.assertEqual(search.retrieve("계절학기 놀이"), [])

    def test_the_names_are_not_counted_as_words_of_the_articles(self):
        # 세면 이름이 「휴학」인 절의 짧은 조들이 한꺼번에 올라와, 휴학을 자세히 적은 다른 절의 조를 밀어낸다.
        articles = [f"제{n}조({title}) 정한 날에 한다." for n, title in enumerate(("시기", "절차", "변경", "제한", "취소"), 2)]
        named = "제1장 별\n제1조(별놀이) 별놀이는 한 해에 두 번까지 하고 처음 온 사람은 하지 못한다.\n제2장 별놀이\n" + "\n".join(articles)
        unnamed = named.replace("제1장 별\n", "").replace("제2장 별놀이\n", "")
        for query in ("별놀이", "별놀이 시기", "별놀이 두 번"):
            with self.subTest(query=query):
                hits = [[(hit.chunk.article_path, hit.score) for hit in BM25Retriever(chunk_articles(source)).retrieve(query)] for source in (named, unnamed)]
                self.assertEqual(hits[0], hits[1])
        self.assertEqual([hit.chunk.article_path for hit in BM25Retriever(chunk_articles(named)).retrieve("별놀이")], ["제1조(별놀이)"])

    def test_the_name_of_the_outer_chapter_does_not_mark_the_other_sections(self):
        # 제3장의 이름에는 「계절수업」이 있지만 공개놀이 절의 제5조는 계절수업의 조가 아니다.
        self.assertEqual(self.paths("계절수업", 8), ["제6조", "제7조"])
        self.assertEqual(self.paths("공개놀이 신청", 1), ["제5조"])
        self.assertEqual(self.search._seasonal, [False] * 5 + [True, True, False])

    def test_an_article_number_in_the_question_still_comes_first(self):
        self.assertEqual(self.paths("제6조 놀이 신청", 1), ["제6조"])
        self.assertEqual(self.paths("계절학기 제2조", 1), ["제2조"])


if __name__ == "__main__":
    unittest.main()

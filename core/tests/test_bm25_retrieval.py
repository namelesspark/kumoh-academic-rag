import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kumoh_rag_core.chunking import chunk_articles
from kumoh_rag_core.retrieval import BM25Retriever


class BM25RetrievalTests(unittest.TestCase):
    def test_four_topic_queries_find_expected_articles_in_top_five(self):
        titles = (
            "졸업학점", "이수학점 등", "휴학", "복학",
            "수강신청 변경절차", "계절수업", "수강학점",
        )
        # API에서 동의어를 덧붙인 검색어도 코어에는 리터럴로 전달한다.
        for query, expected in (
            ("졸업 학점 몇 점 필요한가요", "제1조(졸업학점)"),
            ("한 학기 수강학점 최대 몇 점", "제7조(수강학점)"),
            ("수강신청 변경절차 알려 주세요", "제5조(수강신청 변경절차)"),
            ("계절학기 신청 계절수업", "제6조(계절수업)"),
        ):
            with self.subTest(query=query):
                source = "\n".join([
                    *(f"제{number}조({title}) " + "가상 종이학교의 별빛 활동을 정한다. " * 50
                      for number, title in enumerate(titles, start=1)),
                    # 본문에 질문 낱말 하나씩만 나오는 짧은 조문들이 제목이 맞는 긴 조문과 겨룬다.
                    *(f"제{number}조(가상 기록) {word} 안내를 정한다."
                      for number, word in enumerate(query.split() * 2, start=8)),
                ])
                chunks = chunk_articles(source)
                retriever = BM25Retriever(chunks)
                paths = [result.chunk.article_path for result in retriever.retrieve(query)]
                self.assertIn(expected, paths)
                self.assertLessEqual(len(paths), 5)

    def test_exact_title_bonus_removes_spaces_and_three_suffixes(self):
        for title in ("이 수 학 점", "이수학점 등", "이수학점 및 신청", "이수학점에 관한 절차"):
            with self.subTest(title=title):
                source = f"제1조({title}) 가상 별빛 학점을 정한다.\n제2조(구름 놀이) 종을 접는다."
                retriever = BM25Retriever(chunk_articles(source))
                for query in ("이수학점", "이수 학점"):
                    with self.subTest(query=query):
                        boosted = retriever.retrieve(query)
                        baseline = BM25Retriever(chunk_articles(source))
                        baseline._exact_titles = [""] * len(baseline._chunks)
                        original = baseline.retrieve(query)
                        self.assertEqual(boosted[0].chunk, original[0].chunk)
                        # 후보가 하나라 가산 전 최고점은 기존 제목 가산을 빼서 구한다.
                        raw = BM25Retriever(chunk_articles(source))
                        raw._exact_titles = [""] * len(raw._chunks)
                        raw._title_units = [set()] * len(raw._chunks)
                        raw_score = raw.retrieve(query)[0].score
                        self.assertAlmostEqual(boosted[0].score - original[0].score, 0.25 * raw_score)

    def test_separated_words_and_partial_titles_receive_no_exact_bonus(self):
        source = "제1조(졸업학점) 가상 졸업 학점을 정한다.\n제2조(구름 놀이) 종을 접는다."
        retriever = BM25Retriever(chunk_articles(source))
        baseline = BM25Retriever(chunk_articles(source))
        baseline._exact_titles = [""] * len(baseline._chunks)
        for query in ("졸업 필요 학점", "졸업학점표", "졸업 학점표"):
            with self.subTest(query=query):
                self.assertEqual(retriever.retrieve(query), baseline.retrieve(query))

    def test_title_is_compared_with_every_candidate_not_only_the_first_ones(self):
        source = "\n".join([
            *(f"제{number}조(가상 기록) 졸업 학점 안내를 정한다." for number in range(1, 46)),
            "제46조(졸업학점) " + "별빛 종이 구름 모형을 접는다. " * 50,
            "제47조(구름 놀이) 모형 종을 울린다.",
        ])
        chunks = chunk_articles(source)
        untitled = BM25Retriever(chunks)
        untitled._exact_titles = [""] * len(chunks)
        untitled._title_units = [set()] * len(chunks)
        original = untitled.retrieve("졸업 학점", top_k=len(chunks))
        target = "제46조(졸업학점)"
        original_rank = next(result.rank for result in original if result.chunk.article_path == target)
        self.assertGreater(original_rank, 40)
        results = BM25Retriever(chunks).retrieve("졸업 학점")
        self.assertIn(target, [result.chunk.article_path for result in results])

    def test_common_word_titles_do_not_push_out_the_topic(self):
        # '신청 및 선발절차'는 '신청'으로 줄어 질문 낱말과 같아진다. 예전에는 이 일치 하나로
        # 최고점의 두 배를 더 받아, 주제가 전혀 다른 네 조가 휴학 조문을 밀어냈다.
        source = "\n".join([
            "제1조(휴학시기) 가상의 휴학하려는 사람은 별빛 기간에 휴학원을 낸다.",
            *(f"제{number}조(신청 및 선발절차) 가상의 구름전공을 신청하는 사람은 종이배를 접는다."
              for number in range(2, 6)),
            "제6조(구름 놀이) 종을 접는다.",
        ])
        results = BM25Retriever(chunk_articles(source)).retrieve("휴학 신청")
        self.assertEqual(results[0].chunk.article_path, "제1조(휴학시기)")

    def test_title_hints_lift_only_titles_that_share_the_topic(self):
        source = "\n".join((
            "제1조(휴학구분) 가상의 휴학은 별빛휴학과 구름휴학으로 나눈다.",
            "제2조(휴학시기) 가상의 휴학은 별빛 기간에 한다. 종이배를 함께 접는다.",
            "제3조(배정시기) 가상의 휴학 자리는 달빛 아래에서 정한다.",
            "제4조(구름 놀이) 종을 접는다.",
        ))
        retriever = BM25Retriever(chunk_articles(source))
        plain = {r.chunk.article_path: r.score for r in retriever.retrieve("휴학")}
        hinted = retriever.retrieve("휴학", title_hints=("시기", "기간"))
        self.assertNotEqual(max(plain, key=plain.get), "제2조(휴학시기)")
        self.assertEqual(hinted[0].chunk.article_path, "제2조(휴학시기)")
        scores = {r.chunk.article_path: r.score for r in hinted}
        for path in ("제1조(휴학구분)", "제3조(배정시기)"):
            self.assertEqual(scores[path], plain[path])

    def test_one_article_takes_at_most_the_given_number_of_places(self):
        long_article = "\n".join((
            "제1조(별빛 장부)",
            *(f"{mark} 가상의 별빛 장부를 {mark} 칸에 적는다." for mark in "①②③④"),
        ))
        other = "제2조(달빛 기록) 가상의 별빛 장부는 달빛 아래에서도 본다. " + "종이배를 접는다. " * 5
        chunks = chunk_articles(f"{long_article}\n{other}\n제3조(구름 놀이) 종을 울린다.", max_chars=20)
        retriever = BM25Retriever(chunks)
        free = [r.chunk.article_path for r in retriever.retrieve("별빛 장부", top_k=3)]
        self.assertTrue(all(path.startswith("제1조") for path in free))
        kept = retriever.retrieve("별빛 장부", top_k=3, per_article=2)
        self.assertEqual([r.chunk.article_path.startswith("제1조") for r in kept], [True, True, False])
        self.assertEqual([r.rank for r in kept], [1, 2, 3])

    def test_article_asked_by_number_is_not_limited(self):
        source = "\n".join((
            "제1조(별빛 장부)",
            *(f"{mark} 가상의 별빛 장부를 {mark} 칸에 적는다." for mark in "①②③④"),
            "제2조(달빛 기록) 가상의 별빛 장부는 달빛 아래에서도 본다.",
        ))
        results = BM25Retriever(chunk_articles(source, max_chars=20)).retrieve("제1조 별빛 장부", per_article=2)
        self.assertEqual([r.chunk.article_path.startswith("제1조") for r in results], [True] * 4 + [False])

    # 쪽수를 자세히 적은 긴 제1항과, 곁가지를 짧게 적은 나머지 항. 모두 '별빛 장부'를 적는다.
    LEDGER = "\n".join((
        "제1조(가상 규칙) ① 가상의 별빛 장부는 별지기가 달마다 적으며, 그 쪽수는 다음 각 호와 같다. 구름 낀 밤에는 이튿날 적는다.",
        "1. 가상의 봄에는 일곱 쪽을 적는다. 봄에 비가 오면 세 쪽을 더 적는다.",
        "2. 가상의 가을에는 아홉 쪽을 적는다. 가을에 달이 밝으면 두 쪽을 더 적는다.",
        "② 별빛 장부의 종이는 흰색이다.",
        "③ 모자란 쪽수는 다음 별빛 장부 쪽수에 더한다.",
        "④ 별빛 장부를 장부함에 넣는다.",
    ))

    def ranked_with_ledger(self, words, query, **options):
        others = (f"제{n}조(가상 {word}) 별빛 장부 쪽수를 {word}에도 적는다. 종이배를 접어 띄운다." for n, word in enumerate(words, start=2))
        chunks = chunk_articles("\n".join((self.LEDGER, *others)), max_chars=120)
        results = BM25Retriever(chunks).retrieve(query, top_k=20, **options)
        return [r.chunk.article_path.split("(")[0] + r.chunk.article_path.split(")")[1] for r in results]

    def test_first_article_leads_with_the_paragraph_that_holds_the_question(self):
        query = "별빛 장부 쪽수"
        # 점수로는 짧은 제3항이 앞선다. 똑같이 담았으면 앞의 항이 먼저고, 밀려난 항이 이 조의 다음 자리에 선다.
        self.assertEqual(self.ranked_with_ledger(("나무",), query)[:3], ["제1조 ③", "제2조", "제1조"])
        self.assertEqual(self.ranked_with_ledger(("나무",), query, per_article=2), ["제1조", "제2조", "제1조 ③"])
        # 질문의 말을 더 담은 항이 있으면 뒤에 있어도 그 항이 먼저다.
        self.assertEqual(self.ranked_with_ledger(("나무",), "별빛 장부함", per_article=2)[0], "제1조 ④")
        # 담은 말의 수가 같으면 다른 조에 드문 말을 담은 항이 먼저다. 쪽수는 어느 조에나 있고 흰색은 제2항에만 있다.
        self.assertEqual(self.ranked_with_ledger(("나무", "바위"), "별빛 장부 쪽수 흰색", per_article=2)[0], "제1조 ②")

    def test_first_article_is_left_alone_when_its_second_paragraph_is_far_behind(self):
        words = ("나무", "바위", "시내", "들판")
        query = "별빛 장부 쪽수"
        self.assertEqual(self.ranked_with_ledger(words, query).index("제1조"), 5)
        self.assertEqual(self.ranked_with_ledger(words, query, per_article=2)[0], "제1조 ③")
        self.assertEqual(self.ranked_with_ledger(words[:3], query, per_article=2)[0], "제1조")

    def test_article_asked_by_number_also_leads_with_that_paragraph(self):
        query = "제1조 별빛 장부 쪽수"
        self.assertEqual(self.ranked_with_ledger((), query)[0], "제1조 ③")
        # 번호로 짚은 조는 항을 모두 싣는다. 항이 많아 뒤가 잘려도 제1항은 남는다.
        self.assertEqual(self.ranked_with_ledger((), query, per_article=2), ["제1조", "제1조 ③", "제1조 ④", "제1조 ②"])

    def test_an_article_with_two_paragraphs_is_ordered_the_same_way(self):
        lines = self.LEDGER.splitlines()
        results = BM25Retriever(chunk_articles("\n".join((*lines[:3], lines[4].replace("③", "②"))), max_chars=120))
        ranked = [[r.chunk.article_path for r in results.retrieve("별빛 장부 쪽수", top_k=5, per_article=n)] for n in (None, 2)]
        self.assertEqual(ranked, [["제1조(가상 규칙) ②", "제1조(가상 규칙)"], ["제1조(가상 규칙)", "제1조(가상 규칙) ②"]])

    def test_same_article_name_in_two_documents_counts_as_two_articles(self):
        documents = (
            "제1조(별빛 장부) 가상의 별빛 장부를 적는다.\n",
            "제1조(별빛 장부) 가상의 별빛 장부를 달빛 아래에서 적는다.\n제2조(구름 놀이) 종을 울린다.",
        )
        chunks = [chunk for source in documents for chunk in chunk_articles(source)]
        results = BM25Retriever(chunks).retrieve("별빛 장부", per_article=1)
        self.assertEqual([r.chunk for r in results], [chunks[0], chunks[1]])

    def test_per_article_below_one_is_rejected(self):
        with self.assertRaises(ValueError):
            BM25Retriever([]).retrieve("별빛", per_article=0)

    def test_title_coverage_beats_long_articles_with_frequent_topic_words(self):
        source = "\n".join((
            "제1조(가상 절차) " + "졸업 학점 이수 신청 확인 " * 30,
            "제2조(졸업학점) 가상 종이학교는 별빛 활동을 마친다.",
            "제3조(가상 기록) " + "졸업 학점 기록 보관 " * 25,
        ))
        results = BM25Retriever(chunk_articles(source)).retrieve("졸업 학점")
        self.assertEqual(results[0].chunk.article_path, "제2조(졸업학점)")
        self.assertEqual(len(results), 3)

    def test_a_question_about_graduate_school_lifts_only_the_graduate_article(self):
        source = "\n".join((
            "제1조(이수학점) 대학원 종이학교는 별빛 학점을 정한다.",
            "제2조(이수학점) 학사과정 종이학교는 별빛 학점을 정한다.",
            "제3조(구름 놀이) 구름 모형을 접는다.",
        ))
        retriever = BM25Retriever(chunk_articles(source))
        ordinary = retriever.retrieve("학점")
        self.assertEqual(ordinary[0].chunk.article_path, "제2조(이수학점)")
        unmarked = BM25Retriever(chunk_articles(source))
        unmarked._graduate = [False] * len(unmarked._chunks)
        for qualifier in ("대학원", "대학원생", "석사", "박사"):
            with self.subTest(qualifier=qualifier):
                explicit = {hit.chunk.start: hit.score for hit in retriever.retrieve("학점 " + qualifier)}
                baseline = {hit.chunk.start: hit.score for hit in unmarked.retrieve("학점 " + qualifier)}
                # 점수를 낮추지 않고 조금 더한다. 다른 조의 점수는 그대로다.
                self.assertGreater(explicit.pop(0), baseline.pop(0))
                self.assertEqual(explicit, baseline)
        self.assertEqual(retriever.retrieve("제1조 학점")[0].chunk.start, 0)

    def test_split_graduate_body_ignores_prepended_heading(self):
        source = "\n".join((
            "제1조(이수학점)",
            "① 대학원 종이학교는 별빛 학점을 정한다.",
            "② 학사과정 종이학교는 별빛 학점을 정한다.",
            "제2조(구름 놀이) 구름 모형을 접는다.",
        ))
        chunks = chunk_articles(source, max_chars=40)
        retriever = BM25Retriever(chunks)
        results = retriever.retrieve("학점")
        self.assertTrue(results[0].chunk.article_path.endswith("②"))
        graduate = next(result for result in results if result.chunk.article_path.endswith("①"))
        self.assertGreater(results[0].score, graduate.score)

    def test_later_graduate_mention_does_not_change_first_sentence_scope(self):
        source = "\n".join((
            "제1조(별빛 활동) 학사과정 종이학교의 학점이다. 대학원은 따로 정한다.",
            "제2조(구름 놀이) 구름 모형을 접는다.",
        ))
        retriever = BM25Retriever(chunk_articles(source))
        self.assertFalse(retriever._graduate[0])

    def test_graduate_title_is_detected_without_graduate_word_in_body(self):
        source = "제1조(대학원 이수학점) 종이학교는 별빛 학점을 정한다."
        retriever = BM25Retriever(chunk_articles(source))
        self.assertTrue(retriever._graduate[0])

    def assert_first_result(self, source, results, path, citation):
        self.assertTrue(results)
        first = results[0]
        self.assertEqual(first.rank, 1)
        self.assertGreater(first.score, 0)
        self.assertEqual(first.chunk.article_path, path)
        self.assertEqual(source[first.chunk.start:first.chunk.end], citation)

    def test_particles_match_through_character_bigrams(self):
        path = "제1조(종이 달 학교의 휴학)"
        citation = f"{path} 휴학 신청 때 별빛 도장을 받는다."
        source = f"{citation}\r\n\t제2조(구름 종) 모형 종을 울린다.\r\n"

        results = BM25Retriever(chunk_articles(source)).retrieve("휴학을 신청하려면?")

        self.assert_first_result(source, results, path, citation)

    def test_article_number_prioritizes_its_path_over_similar_numbers_and_citations(self):
        path = "제12조(별빛 상자)"
        branched_path = "제12조의2(달빛 상자)"
        other_path = "제112조(구름 상자)"
        citation = f"{path} 종이 별을 넣는다."
        branched_citation = f"{branched_path} 종이 달을 넣는다."
        other_citation = f"{other_path} 제12조의2 제12조를 참고해 종이 구름을 넣는다."
        reference_path = "제8조(밤하늘 지도)"
        cross_reference = f"{reference_path} 제12조 제12조 제12조를 펼친다."
        source = "\n".join((cross_reference, other_citation, branched_citation, citation))
        retriever = BM25Retriever(chunk_articles(source))

        for query, expected_path, expected_citation in (
            ("제12조", path, citation),
            ("제12조의2", branched_path, branched_citation),
            ("제112조", other_path, other_citation),
            ("제１２조의２", branched_path, branched_citation),
        ):
            with self.subTest(query=query):
                results = retriever.retrieve(query)
                self.assert_first_result(source, results, expected_path, expected_citation)

        results = retriever.retrieve("제12조")
        scores_by_path = {result.chunk.article_path: result.score for result in results}
        self.assertGreater(scores_by_path[reference_path], scores_by_path[path])

    def test_split_paragraph_matches_its_body_and_cites_only_the_paragraph(self):
        title = "제4조(종이 달 공방)"
        first = "① 반달은 은빛 상자에 둔다."
        second = "② 보름달은 별빛 서랍에 둔다."
        source = f"{title}\r\n\t{first}\r\n  {second}\r\n"
        chunks = chunk_articles(source, max_chars=len(title) + len(second))

        results = BM25Retriever(chunks).retrieve("보름달을")

        self.assert_first_result(source, results, f"{title} ②", second)
        self.assertIs(results[0].chunk, chunks[1])

    def test_no_overlapping_terms_returns_no_results(self):
        chunks = chunk_articles("제1조(종이 별) 별빛 상자를 연다.")
        retriever = BM25Retriever(chunks)

        self.assertEqual(retriever.retrieve("잠수함"), [])
        self.assertEqual(retriever.retrieve(" \t\n"), [])
        self.assertEqual(BM25Retriever([]).retrieve("종이"), [])

    def test_only_common_words_returns_no_results(self):
        source = "제1조(종이 별) 가상의 별빛 상자를 연다.\n제2조(구름 종) 가상의 모형 종을 울린다."
        retriever = BM25Retriever(chunk_articles(source))

        self.assertEqual(retriever.retrieve("가상의 날씨"), [])

    def test_only_common_character_bigrams_returns_no_results(self):
        source = "제1조(종이 별) 별빛상자를 연다.\n제2조(구름 종) 별빛종을 울린다."
        retriever = BM25Retriever(chunk_articles(source))

        self.assertEqual(retriever.retrieve("별빛깔"), [])

    def test_article_number_matches_even_when_shared_by_all_paragraphs(self):
        title = "제4조(종이 달 공방)"
        first = "① 반달은 은빛 상자에 둔다."
        second = "② 만월은 별빛 서랍에 둔다."
        source = f"{title}\n{first}\n{second}\n"
        chunks = chunk_articles(source, max_chars=len(title) + len(second))

        self.assertEqual(len(chunks), 2)
        results = BM25Retriever(chunks).retrieve("제4조")

        self.assert_first_result(source, results, f"{title} ①", first)

    def test_single_chunk_matches_shared_terms(self):
        path = "제1조(종이 별)"
        source = f"{path} 가상의 별빛 상자를 연다."
        chunks = chunk_articles(source)

        self.assertEqual(len(chunks), 1)
        results = BM25Retriever(chunks).retrieve("가상의 날씨")

        self.assert_first_result(source, results, path, source)

    def test_tied_scores_use_source_order_even_with_reversed_input(self):
        citation = "제1조(별빛 우체국) 종이 별을 봉투에 담는다."
        source = f"{citation}\n{citation}\n제2조(구름 종) 모형 종을 울린다.\n"
        first, second, unrelated = chunk_articles(source)
        retriever = BM25Retriever([second, first, unrelated])

        results = retriever.retrieve("봉투")

        self.assertEqual([result.rank for result in results], [1, 2])
        self.assertIs(results[0].chunk, first)
        self.assertIs(results[1].chunk, second)
        self.assertEqual(results[0].score, results[1].score)
        self.assertEqual(retriever.retrieve("봉투", top_k=1), results[:1])

    def test_nonpositive_top_k_is_rejected_even_without_query_or_chunks(self):
        retriever = BM25Retriever([])
        for top_k in (0, -1):
            with self.subTest(top_k=top_k):
                with self.assertRaises(ValueError):
                    retriever.retrieve("", top_k=top_k)


if __name__ == "__main__":
    unittest.main()

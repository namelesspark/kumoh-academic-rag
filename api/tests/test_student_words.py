"""조마다 적어 둔 학생이 쓰는 말(`app/services/student_words.py`)을 네트워크 없이 확인한다.

말이 붙는 규칙은 지어낸 규정과 지어낸 목록으로 본다. 실제 목록(`STUDENT_WORDS`)은 규정 글 없이 확인할 수 있는 것만 본다.
적는 꼴이 맞는지, 되풀이해 적은 말이나 찾는 데 쓰이지 못하는 말이 없는지다. 규정에 자리가 있는지는 규정이 있는 곳에서
`api/scripts/eval_retrieval.py`가 알려 준다.
"""

import json
import re
import unittest
from datetime import date
from unittest import mock

from api.regulation_app import build_regulations_retrieval, create_regulation_app
from api.tests.asgi_harness import call_app

from app.services.ai_chat import build_messages
from app.services.chat_relevance import core_words, short_word_pairs
from app.services.student_words import STUDENT_WORDS, rules_for_graduates, with_student_words, without_a_place, words_by_place
from kumoh_rag_core.chunking import chunk_articles


LAMP = "제1조(반딧불 등대) 가상의 반딧불등은 등대지기가 켠다."
BOAT = "제2조(종이배 띄우기) ① 종이배는 보름날에 띄운다.\n② 가상의 별지기는 노를 젓는다. 종이배는 별빛 아래 둔다."
MAP = "제3조(별지도 대여) 별지도는 사흘 동안 빌린다."
TITLE = "가상 별빛 규정"
RULES = {
    "source": f"{LAMP}\n{BOAT}\n{MAP}\n",
    "document_title": TITLE,
    "effective_date": date(2099, 5, 6),
    "source_url": "https://example.invalid/regulations/starlight",
}
WORDS = {"별빛 규정": """
제1조(반딧불 등대): 산책로 불 언제 켜짐 / 밤길이 너무 어두움 /
    호숫가 컴컴함
제2조(종이배 띄우기): 물놀이 날짜
제3조(별지도 대여): 길 못 찾겠음
"""}
DARK = "밤길이 너무 어두운데 어떡해요?"


def words(table=WORDS):
    return mock.patch.dict(STUDENT_WORDS, table, clear=True)


def found(question, document=RULES, **options):
    """질문 하나에 AI가 받는 조들."""

    result = build_regulations_retrieval([document], **options).chat_retrieval.build_result(question, None, relaxed=True)
    return [citation["article_path"] for citation in result["citations"]]


class AttachingTests(unittest.TestCase):
    def test_a_question_in_student_words_finds_the_article_that_never_says_them(self):
        with words({}):
            self.assertEqual(found(DARK), [])
        with words():
            self.assertEqual(found(DARK), ["제1조(반딧불 등대)"])
            # 줄을 바꿔 적은 말도 따로 센다.
            self.assertEqual(found("호숫가 너무 컴컴한데요"), ["제1조(반딧불 등대)"])

    def test_the_article_that_says_the_words_itself_is_still_found_first(self):
        with words():
            self.assertEqual(found("별지도는 며칠 동안 빌려요?")[0], "제3조(별지도 대여)")

    def test_words_wait_for_the_same_document_number_and_title(self):
        for document in (
            {**RULES, "document_title": "가상 별빛 지침"},
            {**RULES, "source": RULES["source"].replace("제1조(반딧불 등대)", "제4조(반딧불 등대)")},
            {**RULES, "source": RULES["source"].replace("제1조(반딧불 등대)", "제1조(반딧불 창고)")},
        ):
            with self.subTest(title=document["document_title"]), words():
                self.assertEqual(found(DARK, document), [])
        with words():
            # 빈칸만 다른 제목과 앞에 학교 이름이 붙은 문서 이름은 같은 것으로 본다.
            spaced = RULES["source"].replace("제1조(반딧불 등대)", "제1조(반딧불등대)")
            self.assertEqual(found(DARK, {**RULES, "source": spaced}), ["제1조(반딧불등대)"])

    def test_entries_without_a_place_are_named(self):
        with words():
            self.assertEqual(without_a_place(chunk_articles(RULES["source"]), TITLE), [])
            moved = RULES["source"].replace("제1조(반딧불 등대)", "제4조(반딧불 등대)")
            self.assertEqual(without_a_place(chunk_articles(moved), TITLE), ["제1조(반딧불등대)"])
            self.assertEqual(without_a_place(chunk_articles(moved), "가상 별빛 지침"), [])

    def test_a_long_article_takes_the_words_in_the_paragraph_that_answers(self):
        pieces = chunk_articles(RULES["source"], max_chars=60)
        self.assertEqual(
            [piece.article_path for piece in pieces if piece.article_path.startswith("제2조")],
            ["제2조(종이배 띄우기)", "제2조(종이배 띄우기) ②"],
        )
        with words({"별빛 규정": "제2조(종이배 띄우기) ②: 어깨가 뻐근함 / 팔 힘 부족"}):
            attached = {piece.article_path: piece.student_words for piece in with_student_words(pieces, TITLE) if piece.student_words}
            self.assertEqual(list(attached), ["제2조(종이배 띄우기) ②"])
            self.assertEqual(found("어깨 뻐근함", max_chars=60), ["제2조(종이배 띄우기) ②"])

    def test_pieces_with_the_same_name_do_not_repeat_the_words(self):
        # 같은 이름의 조각이 여럿이면 맨 앞에만 붙인다. 모두 붙이면 한 조가 AI에 가는 자리를 다 채운다.
        doubled = [*chunk_articles(LAMP), *chunk_articles(LAMP)]
        with words():
            self.assertEqual([bool(piece.student_words) for piece in with_student_words(doubled, TITLE)], [True, False])

    def test_one_letter_words_are_kept_joined(self):
        with words():
            self.assertEqual(words_by_place(TITLE)["제3조(별지도대여)"], ("길 못 찾겠음 길못 못찾겠음",))

    def test_a_question_that_says_a_whole_phrase_finds_its_article_first(self):
        # 말을 보태면 그 말로 물었을 때 그 조가 맨 앞에 온다. 제목이 질문과 더 닮은 조가 여럿 있어도 그렇다.
        rules = {**RULES, "source": "\n".join((
            "제1조(별빛 신청 시기) 가상의 별빛 신청은 보름날에 한다.",
            "제2조(별빛 신청 방법) 가상의 별빛 신청은 종이배에 적는다.",
            "제3조(별빛 신청 취소) 가상의 별빛 신청은 구름에 적어 거둔다.",
            "제4조(하루에 켜는 등) 가상의 반딧불등은 하루에 일곱 개를 넘지 않는다.",
            "제5조(구름 놀이) 종을 접는다.",
        ))}
        with words({"별빛 규정": "제4조(하루에 켜는 등): 별빛 신청 한도"}):
            self.assertEqual(found("별빛 신청 한도 알려줘", rules)[0], "제4조(하루에 켜는 등)")
            # 질문의 낱말을 검색기에 넘기지 않으면 제목이 닮은 조가 앞선다.
            with mock.patch("app.services.chat_relevance.asked_words", return_value=()):
                self.assertNotEqual(found("별빛 신청 한도 알려줘", rules)[0], "제4조(하루에 켜는 등)")
        # 줄임말로 적어 둔 말도 긴 이름으로 물으면 맞춰 본다. 거꾸로도 같다.
        for listed, asked in (("졸논 별빛 신청", "졸업논문 별빛 신청 알려줘"), ("융합전공 별빛 신청", "융전 별빛 신청 알려줘")):
            with self.subTest(listed=listed), words({"별빛 규정": f"제4조(하루에 켜는 등): {listed}"}):
                self.assertEqual(found(asked, rules)[0], "제4조(하루에 켜는 등)")


class GraduateTests(unittest.TestCase):
    """대학원생의 질문에는 학부의 전과와 졸업을 적은 조를 쓰지 않는다."""

    def test_which_articles_are_left_out_and_which_lose_their_words(self):
        titles = (
            ("제1절 등록", "등불 값"), ("제2절 대학 학사운영", "등불 수", "전과", "졸업학점", "조기졸업", "달빛 졸업의무", "미리 켜기", "함께 졸업"), ("제3절 대학원 학사운영", "전과 및 전공변경", "큰 등불"),
            ("제2장 전과", "옮기기"), ("제3장 졸업", "끄기", "대학원 졸업"), ("제4장 별빛", "졸업 등불"),
        )
        texts, lines, number = {"미리 켜기": "대학원의 등불을 미리 켠다.", "함께 졸업": "학·석사 연계 등불을 켠다.", "대학원 졸업": "대학원의 등불을 끈다."}, ["제1장 별빛 졸업"], 0
        for place, *names in titles:
            lines.append(place)
            for name in names:
                number += 1; lines.append(f"제{number}조({name}) {texts.get(name, '등불을 켠다.')}")
        names = [name for _, *group in titles for name in group]
        with words({"별빛 규정": "\n".join(f"제{n}조({name}): 반짝이는 말" for n, name in enumerate(names, 1))}):
            pieces = with_student_words(chunk_articles("\n".join(lines)), TITLE)
        self.assertTrue(len(pieces) == len(names) and all(piece.student_words for piece in pieces))
        kept = {names[int(piece.article_path[1:piece.article_path.index("조")]) - 1]: bool(piece.student_words) for piece in rules_for_graduates(pieces)}
        self.assertEqual(kept, {
            "등불 값": True, "등불 수": False, "달빛 졸업의무": False, "미리 켜기": True, "함께 졸업": False, "전과 및 전공변경": True, "큰 등불": True, "대학원 졸업": True, "졸업 등불": True,
        })

    def test_the_question_decides_which_rules_are_searched(self):
        rules = {**RULES, "source": "\n".join((
            "제1절 대학 학사운영", "제1조(등불 수) 등불은 일곱 개를 켠다.", "제2조(조기졸업) 등불 다섯 개를 켜면 조기졸업을 한다.",
            "제2절 대학원 학사운영", "제3조(큰 등불 수) 대학원 등불은 아홉 개를 켠다.", "제4조(종이배) 종이배를 띄운다.",
        ))}
        with words({"별빛 규정": "제1조(등불 수): 반짝이 켜는 수"}):
            for question, first in (
                ("반짝이 켜는 수?", "제1조(등불 수)"), ("석사과정인데 등불 반짝이 켜는 수?", "제3조(큰 등불 수)"),
                # 「학·석사 연계과정」은 학부생이 신청한다.
                ("학·석사인데 반짝이 켜는 수?", "제1조(등불 수)"), ("학부·석사 연계인데 반짝이 켜는 수?", "제1조(등불 수)"), ("학석사인데 반짝이 켜는 수?", "제1조(등불 수)"),
                ("석사 조기졸업 등불 수?", "제3조(큰 등불 수)"), ("대학원 합격했는데 조기졸업 등불 수?", "제2조(조기졸업)"),
            ):
                with self.subTest(question):
                    self.assertEqual(found(question, rules)[0], first)
            for question, counted in (("토목과 3학년이고 대학원도 생각하는데 반짝이 켜는 수?", True), ("대학원 가려는데 반짝이 켜는 수?", True), ("대학원생인데 반짝이 켜는 수?", False)):
                with self.subTest(question):
                    self.assertEqual("제1조(등불 수)" in found(question, rules), counted)
            self.assertNotIn("제2조(조기졸업)", found("석사 조기졸업 등불 수?", rules))

    def test_an_undergraduate_who_also_talks_about_graduate_school_gets_the_article_for_undergraduates_first(self):
        rules = {**RULES, "source": "\n".join((
            "제1절 대학 학사운영", "제1조(등불 켜기) 등불 켜기를 마치면 종이배를 받고 별빛 노래를 부른다.",
            "제2절 대학원 학사운영", "제2조(등불 켜기) 대학원 등불 켜기를 마친다.", "제3조(종이비행기) 종이비행기를 날린다.",
        ))}
        with words({}):
            orders = [found(question, rules)[:2] for question in ("3학년인데 대학원 생각도 있어요. 등불 켜기 별빛 노래 종이배?", "대학원 생각도 있어요. 등불 켜기 별빛 노래 종이배?")]
        self.assertEqual(orders, [["제1조(등불 켜기)", "제2조(등불 켜기)"], ["제2조(등불 켜기)", "제1조(등불 켜기)"]])


class NeverShownTests(unittest.TestCase):
    """이 말은 우리가 지어 적은 것이다. 규정처럼 보이면 안 되므로 AI가 읽는 글과 화면 어디에도 나가지 않아야 한다."""

    MARKS = ("산책로", "어두움", "호숫가", "컴컴")

    def test_a_season_that_finishes_school_keeps_the_order_of_the_text_itself(self):
        """계절수업으로 졸업할 수 있는지의 답은 두 조에 나뉘어 있다. 조문의 글만으로 둘 다 오면 학생의 말 때문에 차례가 바뀌지 않는다."""
        source = (
            "제1장 가상 수업\n제1절 계절수업\n"
            "제1조(놀이) 계절수업이 없는 날에는 종이배를 띄운다.\n"
            "제2조(수강대상자) 휴학 중에 계절수업으로 졸업요건을 채운 별지기는 한 학기를 더 다닌다.\n"
            "제3조(성적인정) 계절수업에서 딴 학점은 졸업에 필요한 학점에 넣는다.\n"
        )
        season, spoken = {**RULES, "source": source}, {"별빛 규정": "제1조(놀이): 모자란 학점 계절로 채우면 졸업 / 계절 듣는데 심심"}
        finishing, playing = "계절로 모자란 학점 채우면 졸업돼?", "계절 듣는데 심심해"
        with words({}):
            order = found(finishing, season)
            self.assertLessEqual({"제2조(수강대상자)", "제3조(성적인정)"}, set(order))
            self.assertNotEqual(order[0], "제1조(놀이)")
            # 말씨에서 짐작한 낱말(졸업요건)도 조문의 글만으로 찾을 때는 쓰지 않는다.
            retrieval = build_regulations_retrieval([{**season, "source": source.replace("없는 날에는", "3학점인 날에는")}]).chat_retrieval
            first = [search("3학점 비는데 계절로 되나")[0].chunk.article_path for search in (retrieval.raw_search, retrieval.text_search)]
            self.assertEqual(first, ["제2조(수강대상자)", "제1조(놀이)"])
        with words(spoken):
            self.assertEqual(found(finishing, season), order)
            # 졸업을 묻지 않은 질문에서는 적어 둔 말이 그 조를 앞에 둔다.
            self.assertEqual(found(playing, season)[0], "제1조(놀이)")
            # 답의 한쪽이 없는 규정에서는 졸업을 물어도 그렇다.
            self.assertEqual(found(finishing, {**season, "source": source.replace("(성적인정)", "(성적)")})[0], "제1조(놀이)")

    def test_the_ai_and_the_screen_only_get_the_regulation(self):
        with words():
            result = build_regulations_retrieval([RULES]).chat_retrieval.build_result(DARK, None, relaxed=True)
        self.assertEqual([citation["snippet"] for citation in result["citations"]], [LAMP])
        shown = json.dumps(result, ensure_ascii=False, default=str)
        sent = "\n".join(message["content"] for message in build_messages(result, DARK))
        self.assertIn(LAMP, sent)
        for mark in self.MARKS:
            with self.subTest(mark=mark):
                self.assertNotIn(mark, shown)
                self.assertNotIn(mark, sent)

    def test_without_ai_the_article_is_held_even_when_its_words_match(self):
        # AI가 꺼져 있으면 조문을 그대로 보인다. 이때는 질문의 낱말이 본문에 있는 조만 쓴다.
        with words():
            app = create_regulation_app(**RULES)
            with_ai = app.state.chat_retrieval.build_result(DARK, None, relaxed=True)
            self.assertEqual([citation["article_path"] for citation in with_ai["citations"]], ["제1조(반딧불 등대)"])
            for question, answered in ((DARK, False), ("별지도 대여", True)):
                with self.subTest(question=question):
                    body = call_app(app, "POST", "/api/v1/chat", json_body={"message": question}).json()
                    self.assertEqual(body["answered"], answered)
                    for mark in self.MARKS:
                        self.assertNotIn(mark, json.dumps(body, ensure_ascii=False))


class ListTests(unittest.TestCase):
    """실제 목록이 적는 꼴을 지키는지 본다. 꼴이 틀리면 오류 없이 그 조의 말만 빠지므로 여기서 잡는다."""

    PLACE = re.compile(r"제\d+조(?:의\d+)?\([^:/\n]+\)(?: [①-⑳])?")

    def entries(self):
        for document, text in STUDENT_WORDS.items():
            for entry in re.split(r"\n(?=\S)", text.strip()):
                place, colon, phrases = entry.partition(":")
                yield document, place, colon, [" ".join(phrase.split()) for phrase in phrases.split("/")]

    def test_every_entry_names_an_article_and_every_phrase_can_be_searched(self):
        seen = set()
        for document, place, colon, phrases in self.entries():
            with self.subTest(document=document, place=place):
                self.assertRegex(place, self.PLACE.pattern + r"\Z")
                self.assertEqual(colon, ":")
                self.assertNotIn((document, place), seen)
                seen.add((document, place))
                self.assertEqual(len(set(phrases)), len(phrases))
                for phrase in phrases:
                    # 찾을 낱말이 없는 말은 적어도 쓰이지 않는다. 빈칸으로 끝난 「/」도 여기서 걸린다.
                    self.assertTrue(core_words(phrase) or short_word_pairs(phrase), phrase)
        # 읽는 함수가 놓친 조가 없다.
        self.assertEqual(sum(len(words_by_place(document)) for document in STUDENT_WORDS), len(seen))

    def test_phrases_stay_short(self):
        # 긴 문장은 규정의 글이나 질문 한 줄을 통째로 옮긴 것이다. 낱말 몇 개면 찾는 데 넉넉하다.
        for document, place, _, phrases in self.entries():
            for phrase in phrases:
                with self.subTest(document=document, place=place, phrase=phrase):
                    self.assertLessEqual(len(phrase), 30)


if __name__ == "__main__":
    unittest.main()

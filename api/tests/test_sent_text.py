"""AI에게 보내는 글에서 조문이 놓이는 차례와, 규정의 낱말을 풀어 주는 한 줄을 확인한다.

규정은 과목을 빼는 일을 「수강신청 변경」이라고, 휴학생까지 아우르는 말로 「재적생」이라고 적는다. 풀이가 없으면 모델은
맞는 조문을 받고도 보류하거나 거꾸로 답했다. 규정과 질문은 모두 가상이고, 위쪽 AI 서버는 가짜 전송으로 대신한다.
"""

import re
import unittest

from api.tests.test_ai_chat import RESULT, SETTINGS, FakeTransport, answer_text, delta, sse
from api.tests.asgi_harness import run_without_sockets

from app.services import ai_chat


NOTE = ai_chat._DROPPING_NOTE + "\n\n"
ASKED = "수강 취소는 언제까지 할 수 있어?"
OTHER = "가상 달빛 열람은 언제까지 할 수 있어?"
CHANGE, DELETE = "제4조(수강신청 변경절차)", "제5조(수강신청 취소 및 삭제)"


def found(*paths, **extra):
    return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "article_path": path} for path in paths]}


def user_text(result, message, **options):
    return ai_chat.build_messages(result, message, **options)[1]["content"]


class ArticleOrderTests(unittest.TestCase):
    def sent(self, *articles):
        base = RESULT["citations"][0]
        citations = [{**base, "document": document, "article_path": path} for document, path in articles]
        text = user_text({**RESULT, "citations": citations}, OTHER)
        return re.findall(r"규정명: (.+)\n조 번호: (.+)\n", text), citations

    def test_articles_go_in_the_order_of_the_rules_not_of_the_search(self):
        ranked = [("가상 규정", path) for path in ("제10조(달)", "제9조의10(비)", "제9조의2(별)", "제9조(해)", "제2조(눈)")]
        sent, _ = self.sent(*ranked)
        self.assertEqual([path for _, path in sent], ["제2조(눈)", "제9조(해)", "제9조의2(별)", "제9조의10(비)", "제10조(달)"])

    def test_articles_of_one_document_stay_together(self):
        ranked = [("가상 학칙", "제3조(달)"), ("가상 규정", "제5조(별)"), ("가상 학칙", "제1조(해)"), ("가상 규정", "제4조(비)")]
        sent, citations = self.sent(*ranked)
        self.assertEqual(sent, [("가상 규정", "제4조(비)"), ("가상 규정", "제5조(별)"), ("가상 학칙", "제1조(해)"), ("가상 학칙", "제3조(달)")])
        # 근거 카드로 가는 목록은 검색 순위 그대로 둔다.
        self.assertEqual([citation["article_path"] for citation in citations], [path for _, path in ranked])

    def test_paragraphs_of_one_article_stay_in_order(self):
        sent, _ = self.sent(*[("가상 규정", f"제7조(달) {mark}") for mark in ("③", "①", "②")])
        self.assertEqual([path[-1] for _, path in sent], ["①", "②", "③"])


class DroppingNoteTests(unittest.TestCase):
    def test_the_note_names_the_word_the_rules_use(self):
        self.assertIn("「수강신청 변경」이라고 적는다", ai_chat._DROPPING_NOTE)
        # 규정의 조 번호나 날짜를 적어 두면 개정될 때 틀린 말이 된다.
        self.assertNotRegex(ai_chat._DROPPING_NOTE, r"\d")

    def test_the_note_sits_right_before_the_answer_format_and_changes_nothing_else(self):
        for markdown in (False, True):
            with self.subTest(markdown=markdown):
                sent = user_text(found(DELETE, CHANGE), ASKED, markdown=markdown)
                self.assertTrue(sent.endswith(f"</질문>\n\n{NOTE}{ai_chat.answer_format('ko', markdown=markdown)}"))
                self.assertEqual(sent.replace(NOTE, "").replace(ASKED, OTHER), user_text(found(DELETE, CHANGE), OTHER, markdown=markdown))
                # 지침은 어느 질문에나 같다.
                self.assertEqual(
                    ai_chat.build_messages(found(CHANGE), ASKED, markdown=markdown)[0],
                    ai_chat.build_messages(RESULT, OTHER, markdown=markdown)[0],
                )

    def test_no_note_when_the_article_is_not_there_or_the_question_is_about_the_season(self):
        for result, message in (
            (found(DELETE), ASKED),
            (found(CHANGE), OTHER),
            (found(CHANGE), "계절학기 수강 취소는 언제까지 할 수 있어?"),
            (found(CHANGE), "수강신청이 취소되는 경우가 뭐야?"),
        ):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._DROPPING_NOTE, user_text(result, message))

    def test_a_foreign_question_is_judged_by_its_korean_search_words(self):
        for lang, message in (("en", "fictional: drop it?"), ("zh", "虚构：退课？"), ("hi", "काल्पनिक: छोड़ना?")):
            with self.subTest(lang=lang):
                sent = user_text(found(CHANGE, search_words="수강 취소 기한"), message, lang=lang)
                self.assertTrue(sent.endswith(NOTE + ai_chat.answer_format(lang)))
                for words in ("계절학기 수강 취소", "가상 달빛"):
                    self.assertNotIn(NOTE, user_text(found(CHANGE, search_words=words), message, lang=lang))
                self.assertNotIn(NOTE, user_text(found(CHANGE), message, lang=lang))

    def test_an_answer_that_copies_the_note_loses_that_sentence(self):
        answer = "제4조에 따르면 변경기간에 합니다."
        transport = FakeTransport([sse(delta(content=f"{ai_chat._DROPPING_NOTE} {answer}"))])
        chat = ai_chat.AiChat(SETTINGS, transport=transport)

        async def collect():
            return [event async for event in chat.events(found(CHANGE), ASKED, "fast")]

        events = run_without_sockets(collect())
        self.assertEqual(answer_text(events), answer)


class EnrolledNoteTests(unittest.TestCase):
    note = ai_chat._ENROLLED_NOTE + "\n\n"

    @staticmethod
    def found(snippet="가상의 겨울놀이는 재적생으로서 원하는 자가 한다.", **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "snippet": snippet}]}

    def test_the_note_is_sent_when_a_student_on_leave_asks_and_the_article_says_enrolled(self):
        for message in ("휴학생도 가상 겨울놀이 돼?", "휴학 중인데 가상 겨울놀이 해도 돼?", "복학 전에 가상 겨울놀이 먼저 해도 돼?"):
            with self.subTest(message=message):
                sent = user_text(self.found(), message)
                self.assertTrue(sent.endswith(f"</질문>\n\n{self.note}{ai_chat.answer_format('ko', markdown=False)}"))
        self.assertNotRegex(ai_chat._ENROLLED_NOTE, r"\d")

    def test_no_note_without_the_word_in_the_question_or_in_the_article(self):
        for result, message in (
            (self.found(), "가상 겨울놀이 해도 돼?"),
            (self.found("가상의 겨울놀이는 재학생이 한다."), "휴학생도 가상 겨울놀이 돼?"),
            (self.found("가상의 재적생 변동 보고서를 낸다."), "휴학생도 가상 겨울놀이 돼?"),
        ):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._ENROLLED_NOTE, user_text(result, message))

    def test_a_foreign_question_is_judged_by_its_korean_search_words(self):
        for lang, message in (("en", "fictional: on leave?"), ("zh", "虚构：休学？"), ("hi", "काल्पनिक: छुट्टी?")):
            with self.subTest(lang=lang):
                self.assertIn(self.note, user_text(self.found(search_words="휴학 중 가상 겨울놀이"), message, lang=lang))
                self.assertNotIn(self.note, user_text(self.found(search_words="가상 겨울놀이"), message, lang=lang))

    def test_both_notes_can_be_sent_together(self):
        result = found(CHANGE)
        result["citations"].append({**RESULT["citations"][0], "snippet": "가상의 겨울놀이는 재적생으로서 원하는 자가 한다."})
        self.assertIn(f"</질문>\n\n{NOTE}{self.note}답 형식:", user_text(result, "휴학생인데 수강 취소는 언제까지 할 수 있어?"))


if __name__ == "__main__":
    unittest.main()

"""학교를 언제까지 다닐 수 있는지 물으면, 서버가 조문의 햇수로 셈해서 AI에게 함께 보내는 한 줄을 확인한다.

규정은 재학연한을 「수업 연한의 2배」라고만 적는다. 셈을 맡기면 모델은 두 배를 잘못 세었다. 규정과 질문은 모두 가상이고, 위쪽 AI 서버는
가짜 전송으로 대신한다.
"""

import unittest

from api.tests.asgi_harness import run_without_sockets
from api.tests.test_ai_chat import RESULT, SETTINGS, FakeTransport, answer_text, delta, sse
from api.tests.test_sent_text import OTHER, user_text

from app.services import ai_chat


class LongestStayNoteTests(unittest.TestCase):
    note = ai_chat._STAY_NOTE + "\n\n"

    @staticmethod
    def found(snippet="가상 학생이 다닐 수 있는 재학연한은 수업 연한의 2배까지로 정한다.", **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "snippet": snippet}]}

    def test_the_note_is_sent_when_the_question_is_how_long_one_may_stay(self):
        for message in ("몇 년까지 학교 다닐 수 있어?", "석사는 최대 몇 년까지 다닐 수 있어?", "초과학기 몇 번까지 돼?", "재학 연한이 뭐야?", "휴학 빼고 몇 년까지 다닐 수 있어?", "4년제는 몇 년 차에 쫓겨나?", "버틸 수 있는 햇수가 몇 년이야?"):
            for markdown in (False, True):
                with self.subTest(message=message, markdown=markdown):
                    sent = user_text(self.found(), message, markdown=markdown)
                    self.assertTrue(sent.endswith(f"</질문>\n\n{self.note}{ai_chat.answer_format('ko', markdown=markdown)}"))
        self.assertIn(self.note, user_text(self.found("재학연한은 수업연한의 2배를 넘지 못한다."), "복수전공하면 몇 학기까지 더 다닐 수 있어?"))

    def test_the_years_are_counted_from_the_article_not_written_in_the_code(self):
        # 햇수를 코드에 적어 두면 규정이 바뀔 때 틀린 말이 된다. 학사과정과 전공의 햇수만 두 배로 센다.
        self.assertNotRegex(ai_chat._STAY_NOTE, r"\d")
        result = self.found()
        result["citations"].append({**RESULT["citations"][0], "snippet": (
            "① 학사과정의 수업연한은 6년으로 한다. 다만, 가상학부 별빛전공(이하 “별빛전공”이라 한다)의 수업 연한은 7년으로 한다. ② 석사과정의 수업연한은 3년으로 한다."
        )})
        counted = "학사과정의 재학연한은 6년의 두 배인 12년(24학기), 별빛전공의 재학연한은 7년의 두 배인 14년(28학기)이다. "
        self.assertIn(f"</질문>\n\n{counted}{self.note}답 형식", user_text(result, "몇 년까지 학교 다닐 수 있어?"))
        extra = " 수업 연한을 넘겨 다니는 초과학기는 학사과정 12학기, 별빛전공 14학기까지다.\n\n"
        self.assertIn(f"</질문>\n\n{counted}{ai_chat._STAY_NOTE}{extra}답 형식", user_text(result, "초과학기 몇 번까지 돼?"))

    def test_a_foreign_student_is_told_the_longer_years(self):
        # 외국인은 더 다닐 수 있다고 다른 항에 적혀 있다. 셈한 햇수만 보내면 외국인 학생에게도 같은 햇수로 답했다.
        result = self.found("재학연한은 수업 연한의 2배까지로 정한다.\n③ 외국인 및 가상 학생은 재학연한을 3년을 연장할 수 있다.")
        result["citations"].append({**RESULT["citations"][0], "snippet": "① 학사과정의 수업연한은 6년으로 한다. 다만, 별빛전공의 수업 연한은 7년으로 한다."})
        longer = " 외국인 학생은 학사과정이 15년, 별빛전공이 17년까지다. 위의 햇수에 3년을 더한 것이다."
        for message in ("외국인인데 학교 몇 년까지 다닐 수 있어?", "유학생은 최대 몇 년까지 다닐 수 있어?"):
            with self.subTest(message=message):
                self.assertIn(f"{ai_chat._STAY_NOTE}{longer}\n\n", user_text(result, message))
        self.assertIn(longer, user_text({**result, "search_words": "재학연한", "translated": "학교를 몇 년까지 다닐 수 있나요?\n재학연한"}, "As an international student, how long?", lang="en"))
        self.assertNotIn("외국인 학생은", user_text(result, "몇 년까지 학교 다닐 수 있어?"))
        plain = self.found()
        plain["citations"].append(result["citations"][1])
        self.assertNotIn("외국인 학생은", user_text(plain, "외국인인데 학교 몇 년까지 다닐 수 있어?"))

    def test_the_translated_question_is_read_when_the_search_words_lose_it(self):
        # 검색어가 「유학생 졸업 기간」뿐이면 무엇을 물었는지 알 수 없어 풀이 없이 답했다(2027-01-01 실제 모델).
        for asked, words, goes in (
            ("유학생이 휴학을 빼고 몇 년까지 다닐 수 있나요?", "유학생 졸업 기간", True), ("유학생은 언제 졸업하나요?", "최대 몇 년까지 다닐 수", True), ("유학생은 언제 졸업하나요?", "유학생 졸업 기간", False),
        ):
            with self.subTest(asked=asked, words=words):
                self.assertIs(self.note in user_text(self.found(search_words=words, translated=f"{asked}\n{words}"), "fictional: ?", lang="hi"), goes)

    def test_an_answer_that_repeats_the_counted_years_keeps_them(self):
        # 지침을 베낀 문장은 지우지만, 조문에서 셈한 햇수는 그대로 옮겨 적어도 정상 답이다.
        result = self.found()
        result["citations"].append({**RESULT["citations"][0], "snippet": "학사과정의 수업연한은 6년으로 한다."})
        answer = "제4조에 따르면 다음과 같습니다.\n\n- 학사과정의 재학연한은 6년의 두 배인 12년(24학기)\n- 대학원과정은 조문에 적힌 햇수가 그대로 재학연한이다."
        chat = ai_chat.AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=answer))]))

        async def collect():
            return [event async for event in chat.events(result, "몇 년까지 학교 다닐 수 있어?", "fast", markdown=True)]

        self.assertEqual(answer_text(run_without_sockets(collect())), answer)

    def test_no_note_for_another_question_or_when_the_article_does_not_double(self):
        for result, message in (
            (self.found(), OTHER),
            (self.found(), "휴학은 최대 몇 년까지 할 수 있어?"),
            (self.found("가상 학사과정의 재학연한은 여덟 해로 한다."), "몇 년까지 학교 다닐 수 있어?"),
        ):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._STAY_NOTE, user_text(result, message))

    def test_a_foreign_question_is_judged_by_its_korean_search_words(self):
        for lang, message in (("en", "fictional: how long?"), ("zh", "虚构：多久？"), ("hi", "काल्पनिक: कब तक?")):
            with self.subTest(lang=lang):
                self.assertIn(self.note, user_text(self.found(search_words="최대 재적 기간"), message, lang=lang))
                self.assertNotIn(self.note, user_text(self.found(search_words="가상 겨울놀이"), message, lang=lang))


if __name__ == "__main__":
    unittest.main()

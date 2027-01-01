"""AI에게 보내는 글에서 조문이 놓이는 차례와, 규정의 낱말을 풀어 주는 한 줄을 확인한다.

규정은 과목을 빼는 일을 「수강신청 변경」이라고, 휴학생까지 아우르는 말로 「재적생」이라고 적는다. 풀이가 없으면 모델은
맞는 조문을 받고도 보류하거나 거꾸로 답했다. 규정과 질문은 모두 가상이고, 위쪽 AI 서버는 가짜 전송으로 대신한다.
"""

import re
import unittest
from unittest.mock import patch

from api.tests.test_ai_chat import RESULT, SETTINGS, FakeTransport, answer_text, delta, sse
from api.tests.asgi_harness import run_without_sockets

from app.services import ai_chat
from app.services.applies_to import AiNotes


NOTE = ai_chat._DROPPING_NOTE + "\n\n"
REMOVED = ai_chat._REMOVED_NOTE + "\n\n"
ASKED = "수강 취소는 언제까지 할 수 있어?"
OTHER = "가상 달빛 열람은 언제까지 할 수 있어?"
CHANGE, DELETE = "제4조(수강신청 변경절차)", "제5조(수강신청 취소 및 삭제)"


def found(*paths, **extra):
    return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "article_path": path} for path in paths]}


def user_text(result, message, **options):
    return ai_chat.build_messages(result, message, **options)[1]["content"]


class ArticleOrderTests(unittest.TestCase):
    def test_articles_go_in_the_order_of_the_search(self):
        # 조 번호 순서로 고쳐 놓으면 순위가 그대로인 질문에도 다른 글이 가서, 멀쩡하던 답이 바뀐다.
        ranked = [("가상 학칙", "제10조(달)"), ("가상 규정", "제9조의2(별)"), ("가상 학칙", "제2조(눈)"), ("가상 규정", "제9조(해) ②"), ("가상 규정", "제9조(해) ①")]
        base = RESULT["citations"][0]
        citations = [{**base, "document": document, "article_path": path} for document, path in ranked]
        text = user_text({**RESULT, "citations": citations}, OTHER)
        self.assertEqual(re.findall(r"규정명: (.+)\n조 번호: (.+)\n", text), ranked)


class DroppingNoteTests(unittest.TestCase):
    def test_the_note_names_the_word_the_rules_use(self):
        self.assertIn("「수강신청 변경」이라고 적는다", ai_chat._DROPPING_NOTE)
        # 규정의 조 번호나 날짜를 적어 두면 개정될 때 틀린 말이 된다.
        self.assertNotRegex(ai_chat._DROPPING_NOTE + ai_chat._REMOVED_NOTE, r"\d")

    def test_the_note_sits_right_before_the_answer_format_and_changes_nothing_else(self):
        for markdown in (False, True):
            with self.subTest(markdown=markdown):
                sent = user_text(found(DELETE, CHANGE), ASKED, markdown=markdown)
                self.assertTrue(sent.endswith(f"</질문>\n\n{REMOVED}{NOTE}{ai_chat.answer_format('ko', markdown=markdown)}"))
                self.assertEqual(sent.replace(REMOVED + NOTE, "").replace(ASKED, OTHER), user_text(found(DELETE, CHANGE), OTHER, markdown=markdown))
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
                self.assertNotIn(ai_chat._REMOVED_NOTE, user_text(result, message))

    def test_what_the_school_removes_is_told_apart_only_when_that_article_goes_along(self):
        self.assertIn(REMOVED + NOTE, user_text(found(CHANGE, DELETE), "수강신청한 과목 취소할 수 있어?"))
        self.assertIn(REMOVED + NOTE, user_text(found(CHANGE, DELETE, search_words="수강 취소"), "fictional: drop it?", lang="en"))
        self.assertNotIn(ai_chat._REMOVED_NOTE, user_text(found(CHANGE), ASKED))
        for message in (OTHER, "계절학기 수강 취소는 언제까지 할 수 있어?", "수강신청이 취소되는 경우가 뭐야?"):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._REMOVED_NOTE, user_text(found(CHANGE, DELETE), message))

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


class ExtraSemesterNoteTests(unittest.TestCase):
    meaning = "수업연한(4년, 건축학은 5년)을 초과한 학생, 곧 9학기째(건축학은 11학기째)부터 더 다니는 학생"
    architect = "수업연한(5년)을 초과한 학생, 곧 11학기째부터 더 다니는 학생"
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 별빛 지원금은 수업연한을 초과한 학생에게 주지 않는다."}]}

    def assert_note(self, note, result, message, **options):
        text = user_text(result, message, **options)
        for sent in (ai_chat._EXTRA_NOTE, ai_chat._EXTRA_AID_NOTE):
            self.assertEqual(text.count(sent), int(sent == note), message)

    def test_a_question_about_aid_gets_the_word_the_article_uses(self):
        for message in ("초과학기인데 가상 별빛 장학금 돼?", "가상 별빛 장학금은 초과 학기에도 나와?", "초과학기인데가상별빛장학금돼?", "초과학기입니다.\n가상 별빛 장학금 되나요?"):
            with self.subTest(message=message):
                self.assert_note(ai_chat._EXTRA_AID_NOTE, self.result, message)
        self.assertIn(f"</질문>\n\n{ai_chat._EXTRA_AID_NOTE}\n\n답 형식:", user_text(self.result, "초과학기인데 가상 별빛 장학금 돼?"))
        self.assert_note(ai_chat._EXTRA_AID_NOTE, {**self.result, "search_words": "초과학기 장학금"}, "fictional: extra semester?", lang="en")

    def test_any_other_question_with_the_word_gets_only_its_meaning(self):
        # 장학금 규정의 말을 다른 질문에 붙이면 모델이 그 질문에도 장학금 이야기로 답한다.
        for result, message in ((self.result, "초과학기에 가상 휴학 돼?"), (RESULT, "초과 학기인데 가상 달빛 열람 돼?"), (RESULT, "초과학기인데 가상 별빛 장학금 돼?")):
            with self.subTest(message=message):
                self.assert_note(ai_chat._EXTRA_NOTE, result, message)
        self.assert_note(ai_chat._EXTRA_NOTE, {**self.result, "search_words": "초과학기 휴학"}, "fictional: leave in an extra semester?", lang="en")

    def test_no_note_without_the_word(self):
        for message in ("가상 별빛 장학금 돼?", "9학기인데 가상 별빛 장학금 돼?", "학점 초과하면 가상 별빛 장학금 돼?"):
            with self.subTest(message=message):
                self.assert_note(None, self.result, message)
        # 「초과학기」의 풀이에는 학기 수를 적지 않는다. 수업연한은 전공마다 다르다.
        self.assertNotRegex(ai_chat._EXTRA_NOTE + ai_chat._EXTRA_AID_NOTE, r"\d")

    def test_the_listed_student_is_explained_to_a_question_about_aid(self):
        # 그 학생이 누구인지 모르는 모델은 「9학기 등록하면 장학금 못 받아?」에 학점만 채우면 된다고 답했다.
        listed = "1. 수업연한을 초과한 학생 <개정 2000.1.1.>\n2. 수업연한을 초과한 학생을 도운 학생\n3. 수업연한을 초과한 학생"
        explained = f"1. {self.meaning} <개정 2000.1.1.>\n2. 수업연한을 초과한 학생을 도운 학생\n3. {self.meaning}"
        result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": listed}]}
        for message in ("9학기 등록하면 가상 별빛 장학금 못 받아?", "가상 별빛 장학금 몇 학기까지 줘?", "9학기등록하면가상장학금못받아", "9학기째인데 국장 나와?", "성장금 몇 학기까지 줘?", "건축공학인데 9학기에도 가상 장학금 줘?"):
            with self.subTest(message=message):
                self.assertIn(explained, user_text(result, message))
        # 건축학 학생에게 4년제의 학기까지 적으면 그 학기로 답했다.
        for message in ("건축학전공인데 가상 별빛 장학금 몇 학기까지 줘?", "건축과 가상 장학금 몇 학기까지 줘?"):
            with self.subTest(message=message):
                self.assertIn(explained.replace(self.meaning, self.architect), user_text(result, message))
        # 졸업을 유예한 학생은 늘 수업연한을 넘긴다. 적지 않으면 「수업연한을 초과하지 않았다면 가능합니다」라고 답했다.
        for message, who in (("졸업유예 중인데 가상 별빛 장학금 돼?", self.meaning), ("졸업 미루면 가상 별빛 장학금 못 받아?", self.meaning), ("건축학인데 졸유하면 가상 장학금 끝이야?", self.architect)):
            with self.subTest(message=message):
                self.assertIn(explained.replace(self.meaning, f"{who}과 졸업을 유예한 학생"), user_text(result, message))
        # 미루기 전이나 미루지 않는 학생에게 이 말을 적으면, 지금 학기의 장학금까지 받을 수 없다고 답했다.
        for message in ("6학기째인데 졸업유예하려고 해요. 이번 학기 가상 장학금은 받을 수 있나요?", "졸업유예 신청하면 이미 받은 가상 장학금은?", "졸업유예 말고 그냥 한 학기 더 다녀도 가상 장학금 돼?"):
            with self.subTest(message=message):
                self.assertNotIn("졸업을 유예한 학생", user_text(result, message))
        translated = {**result, "search_words": "장학금 자격", "translated": "9학기째인데 장학금을 받을 수 있나요?\n장학금 자격"}
        self.assertIn(explained, user_text(translated, "fictional: my 9th semester?", lang="en"))
        self.assertEqual(result["citations"][0]["snippet"], listed)

    def test_the_words_of_the_rule_stay_when_the_years_may_differ_or_aid_is_not_asked(self):
        listed = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "1. 수업연한을 초과한 학생"}]}
        for message in ("9학기째인데 가상 휴학 돼?", "가상 학과 국장님 언제 만나?", "가상 사무국장 어디 있어?", "편입생인데 가상 별빛 장학금 돼?", "대학원생도 가상 별빛 장학금 줘?", "석사 가상 별빛 장학금", "박사과정 가상 별빛 장학금"):
            with self.subTest(message=message):
                self.assertNotIn(self.meaning, user_text(listed, message))
        self.assertNotIn(self.meaning, user_text({**listed, "translated": "편입생이 장학금을 받을 수 있나요?\n장학금 편입"}, "fictional: transfer student?", lang="en"))
        # 문장 가운데에 쓰인 말까지 바꾸면 문장이 깨진다.
        self.assertNotIn(self.meaning, user_text(self.result, "가상 별빛 장학금 몇 학기까지 줘?"))


class LeastCreditsTests(unittest.TestCase):
    """장학생에서 빼는 기준을 「N학점 미만」으로 적은 문장. 모델은 「다만」을 봐주는 예외로 읽어, 더 적게 들어도 된다고 거꾸로 답했다."""

    article = (
        "다음 학생에게는 가상 달빛 지원금을 주지 않는다.\n1. 별빛 시간을 채우지 못한 학생. 다만, 5학기 이상(가상별빛은 8학기) 이수한 학생은 7학점 미만으로 한다.\n"
        "2. 달빛 모임에 오지 않은 학생"
    )
    rest = "다음 학생에게는 가상 달빛 지원금을 주지 않는다.\n1. 별빛 시간을 채우지 못한 학생.\n2. 달빛 모임에 오지 않은 학생\n"
    split = "몇 학점을 취득해야 하는지는 지금 몇 학기째인지에 따라 다르다.\n- {}: 장학금별 지급기준에 정한 학점을 취득해야 한다. 몇 학점인지는 장학금마다 다르다.\n- {}: 7학점 이상 취득해야 한다."
    stated = rest + split.format("5학기째(3학년 1학기)까지, 가상별빛은 8학기째(4학년 2학기)까지", "6학기째(3학년 2학기), 가상별빛은 9학기째(5학년 1학기)")

    def result(self, snippet=article, **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "snippet": snippet}]}

    def test_a_question_about_aid_gets_how_many_credits_are_needed(self):
        # 빼는 학생을 늘어놓은 자리에 두면 모델은 5학기 이상 이수한 학생을 뺀다고 읽었다. 그래서 맨 뒤에 적는다. 몇 학기를 이수했는지가 아니라 지금 몇 학기째인지로 갈라 적는다.
        for message in ("가상 장학금 받으려면 몇 학점 들어야 해?", "가상 장학금 못 받는 경우는?", "가상장학금몇학점들어야돼", "국장 받으려면 몇 학점이야?", "성장금 받으려면 몇 학점이야?"):
            with self.subTest(message=message):
                sent = user_text(self.result(), message)
                self.assertIn(f"{self.stated}\n</조문>", sent)
                self.assertNotIn("미만으로 한다", sent)
        translated = self.result(search_words="장학금 학점", translated="장학금을 받으려면 몇 학점을 들어야 하나요?\n장학금 학점")
        self.assertIn(self.stated, user_text(translated, "fictional: credits?", lang="en"))

    def test_only_what_was_asked_makes_it_a_question_about_aid(self):
        # 모델은 등록금이 줄어드는지 물은 질문의 찾는 말에 「등록금 감면」을 적는다. 그 말까지 보니 장학금마다 다르다고 답했다(2027-01-01 실제 모델).
        whole = self.result(self.article.replace("가상별빛", "건축학"))
        for asked, about in (
            ("1학년이 9학점만 들으면 등록금을 반으로 내나요?", False), ("4학년이 9학점만 들으면 등록금이 저렴해지나요?", False), ("12학점을 들으면 등록금을 덜 내나요?", False),
            ("1학년이 등록금 감면을 받으려면 몇 학점을 들어야 하나요?", True), ("12학점을 들었는데 장학금을 받을 수 있나요?", True),
        ):
            with self.subTest(asked=asked):
                sent = user_text({**whole, "search_words": "등록금 감면 기준", "translated": f"{asked}\n등록금 감면 기준"}, "fictional: nine credits, half the fee?", lang="en")
                self.assertIs("미만으로 한다" in sent, not about)
                self.assertIs("이것을 먼저 답한다" in sent or ai_chat._NO_SEMESTER_NOTE in sent, about)

    def test_a_freshman_is_in_the_first_year(self):
        note = "이 학생이 몇 학점을 취득해야 하는지는 장학금마다 다르다(제3조)."
        for message, goes in (("신입생인데 9학점만 들으면 가상 장학금 돼?", True), ("새내기인데 가상 장학금 받으려면 몇 학점이야?", True), ("신입생 때 12학점 들었는데 가상 장학금 받으려면 몇 학점이야?", False), ("신입생 때 놀다가 막학기인데 9학점이면 가상 장학금 돼?", False)):
            with self.subTest(message=message):
                self.assertIs(note in user_text(self.result(self.article.replace("가상별빛", "건축학")), message), goes)

    def test_an_article_without_another_major_names_none(self):
        sent = user_text(self.result(self.article.replace("(가상별빛은 8학기)", "")), "가상 장학금 받으려면 몇 학점 들어야 해?")
        self.assertIn(self.rest + self.split.format("5학기째(3학년 1학기)까지", "6학기째(3학년 2학기)") + "\n</조문>", sent)

    def test_both_rows_go_before_graduation_is_put_off(self):
        # 졸업을 미루기 전의 장학금이면 몇 학기째인지 모른다. 마지막 학기의 줄만 보내면 그 학점으로 답한다.
        rows = self.split.format("5학기째(3학년 1학기)까지", "6학기째(3학년 2학기)")
        for message, goes in (("졸업유예 신청하려는데 이번 학기 가상 장학금은 몇 학점 들어야 해?", True), ("졸업 미루려고 하는데 지금 받는 가상 장학금은 몇 학점 들어야 해?", True), ("졸업유예 중인데 가상 장학금 받으려면 몇 학점이야?", False)):
            with self.subTest(message=message):
                self.assertIs(rows in user_text(self.result(self.article.replace("(가상별빛은 8학기)", "")), message), goes)

    def test_a_student_with_other_years_gets_the_words_of_the_rule_or_only_their_own(self):
        # 편입생과 대학원생은 몇 학기째인지로 풀 수 없고, 건축학 학생에게는 건축학의 학기만 적는다.
        whole = self.article.replace("가상별빛", "건축학")
        for message, tail in (
            ("편입생인데 가상 장학금 받으려면 몇 학점이야?", "학기당 최저이수학점은 장학금마다 다르지만, 5학기 이상(건축학은 8학기 이상) 이수한 학생은 7학점이다."),
            ("대학원생인데 가상 장학금 받으려면 몇 학점이야?", "학기당 최저이수학점은 장학금마다 다르지만, 5학기 이상(건축학은 8학기 이상) 이수한 학생은 7학점이다."),
            ("건축학전공인데 가상 장학금 받으려면 몇 학점이야?", self.split.format("건축학 8학기째(4학년 2학기)까지", "건축학 9학기째(5학년 1학기)")),
            ("건축공학인데 가상 장학금 받으려면 몇 학점이야?", self.split.format("5학기째(3학년 1학기)까지, 건축학은 8학기째(4학년 2학기)까지", "6학기째(3학년 2학기), 건축학은 9학기째(5학년 1학기)")),
        ):
            with self.subTest(message=message):
                self.assertIn(f"{self.rest}{tail}\n</조문>", user_text(self.result(whole), message))
        single = whole.replace("(건축학은 8학기)", "")
        self.assertIn("장학금마다 다르지만, 5학기 이상 이수한 학생은 7학점이다.", user_text(self.result(single), "편입생인데 가상 장학금 받으려면 몇 학점이야?"))

    def test_credits_without_the_semester_are_answered_in_two_cases(self):
        # 몇 학기째인지 모르고 8학점과만 견주어 「12학점이면 유지됩니다」라고 답했다.
        note = ai_chat._NO_SEMESTER_NOTE
        for message in ("이번에 12학점 들었는데 가상 장학금 돼?", "9학점만 들으면 가상 장학금 잘려?", "12학점 들으면 국장 나와?"):
            with self.subTest(message=message):
                self.assertEqual(user_text(self.result(), message).count(note), 1)
        for message in (
            "3학년인데 12학점 들으면 가상 장학금 돼?", "7학기째인데 9학점이면 가상 장학금 돼?", "막학기라 6학점만 들었는데 가상 장학금 돼?", "졸업반인데 9학점이면 가상 장학금 돼?", "신입생인데 12학점이면 가상 장학금 돼?",
            "편입생인데 12학점이면 가상 장학금 돼?", "가상 장학금 받으려면 몇 학점이야?", "12학점 들었는데 가상 휴학 돼?", "한 학기 더 다니면서 9학점 들으면 가상 장학금 돼?",
            "재수강하는 과목도 가상 장학금 12학점에 포함돼?", "계절학기 학점도 가상 장학금 15학점에 합산돼?", "재수강도 가상 장학금 12학점으로 쳐 줘?",  # 어느 학점이 들어가는지 물었다.
        ):
            with self.subTest(message=message):
                self.assertNotIn(note, user_text(self.result(), message))
        self.assertNotIn(note, user_text(self.result("가상 달빛 지원금은 보름에 준다."), "이번에 12학점 들었는데 가상 장학금 돼?"))
        for translated, goes in (("12학점을 들었는데 장학금을 받을 수 있나요?", True), ("4학년이고 12학점을 들었는데 장학금을 받을 수 있나요?", False)):
            with self.subTest(translated=translated):
                result = self.result(search_words="장학금 학점", translated=f"{translated}\n장학금 학점")
                self.assertIs(note in user_text(result, "fictional: twelve credits?", lang="en"), goes)

    def test_a_student_who_names_the_semester_gets_its_row_and_the_comparison(self):
        # 줄을 모두 보내면 건축학 3학년에게 5학년의 8학점을 댔고, 견주어 주지 않으면 「8학기 11학점 성적장학 되는지」에 확인할 수 없다고 답했다(2027-01-01 실제 모델).
        fixed = self.split.split("\n")[2]
        # 학점이 장학금마다 다른 학기에는 학기 수를 적지 않는다. 적으면 그 수를 읽어 「9학점 이상 취득해야 한다」고 답하기도 했다.
        first, then = "몇 학점을 취득해야 하는지는 장학금별 지급기준에 정한다. 장학금마다 다르다.", fixed.format("6학기째(3학년 2학기), 건축학은 9학기째(5학년 1학기)")
        varies = "이 학생이 몇 학점을 취득해야 하는지는 장학금마다 다르다(제3조). 말한 학점으로 되는지는 그 장학금의 지급기준을 보아야 안다. 이것을 먼저 답한다."
        unnamed = "이 학생이 몇 학점을 취득해야 하는지는 장학금마다 다르다(제3조). 그 수는 이 조문들이 아니라 그 장학금의 지급기준에 있다. 이것을 먼저 답한다."
        over = "은 장학생이 될 수 없다. 수업연한을 다 채우고 더 다니는 「수업연한을 초과한 학생」이라, 몇 학점을 들어도 장학생 선정 대상에서 제외한다(제3조). 이것을 먼저 답한다."
        result = self.result(self.article.replace("가상별빛", "건축학"))
        for message, row, note in (
            ("2학년인데 12학점 들으면 가상 장학금 돼?", first, varies), ("2학년 1학기인데 9학점이면 가상 장학금 잘려?", first, varies), ("2학년인데 12학점 들으면 가상 등록금 감면돼?", first, varies), ("4학기째고 8학점인데 가상 장학금 돼?", first, varies),
            ("2학년인데 가상 장학금 받으려면 몇 학점이야?", first, unnamed), ("2학년 되는데 가상 장학금 안 끊기게 최대한 적게 들으려면?", first, unnamed), ("1학년인데 과목 하나 빼면 가상 장학금 못 받아?", first, unnamed), ("2학년인데 가상 장학금 언제 나와?", first, ""),
            ("2학년인데 학점 4.3이면 가상 장학금 나와?", first, ""), ("2학년인데 평점 몇이면 과목 줄여도 가상 장학금 나와?", first, ""),  # 평점을 물은 것이다.
            ("막학기라 한 과목만 들어도 가상 장학금 돼?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 이것을 먼저 답한다."), ("6학기째인데 12학점에서 9학점으로 줄이면 가상 장학금 어때?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 이것을 먼저 답한다."),
            ("막학기 가상 장학금은 언제 들어와?", then, ""),
            ("3학년 2학기인데 9학점이면 가상 장학금 돼?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 9학점은 그보다 적지 않다. 이것을 먼저 답한다."),
            ("6학기 7학점 가상 장학 되는지", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 7학점은 그보다 적지 않다. 이것을 먼저 답한다."),
            ("5학기 다녔고 이번에 6학점이면 가상 장학금 돼?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 6학점은 그보다 적다. 이것을 먼저 답한다."),
            ("막학기라 남은 6학점만 신청했어 가상 장학금 나올까?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 6학점은 그보다 적다. 이것을 먼저 답한다."),
            ("건축학 3학년인데 10학점이면 가상 장학금 돼?", first, varies),
            ("건축학 9학기째인데 6학점이면 가상 장학금 돼?", fixed.format("건축학 9학기째(5학년 1학기)"), "9학기째는 7학점 이상 취득해야 한다(제3조). 질문한 6학점은 그보다 적다. 이것을 먼저 답한다."),
            ("7학기째인데 12학점이면 가상 장학금 돼?", "", f"7학기째 학생{over}"), ("6학기를 다 다녔는데 가상 장학금 또 돼?", "", f"7학기째 학생{over}"), ("졸업유예하면 가상 장학금 끝이야?", "", f"졸업을 유예한 학생{over}"), ("졸업 미룬 학생도 가상 장학금 줘?", "", f"졸업을 유예한 학생{over}"),
            ("졸업유예하고 12학점 들으면 가상 장학금 줘?", "", f"졸업을 유예한 학생{over}"),
        ):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertIn(self.rest + (f"{row}\n" if row else "") + "</조문>", sent)
                self.assertIn(f"</질문>\n\n{note}\n\n답 형식:" if note else "</질문>\n\n답 형식:", sent)
                if note:
                    with patch.object(ai_chat, "is_open_case", return_value=True):
                        self.assertFalse(ai_chat._leaves_it_open(result, message))
        translated = {**result, "search_words": "장학금", "translated": "7학기째에 12학점을 신청했는데 장학금을 받을 수 있나요?\n장학금"}
        self.assertIn(f"7학기째 학생{over}", user_text(translated, "fictional: 12 credits?", lang="zh"))
        for message, row, note in (
            ("2학년인데 4학점 과목 세 개 들으면 가상 장학금 돼?", first, varies), ("4학년인데 9학기째예요. 가상 장학금 돼?", "", f"9학기째 학생{over}"),
            ("3학년이고 6학기째인데 12학점 들으면 가상 장학금 돼?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 12학점은 그보다 적지 않다. 이것을 먼저 답한다."), ("졸업유예 안 하고 7학기째 다니는데 가상 장학금 돼?", "", f"7학기째 학생{over}"),
            ("5학기째인데 이번에 9학점만 들으면 다음 학기 가상 장학금 돼?", then, "다음 학기는 6학기째다. 6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 9학점은 그보다 적지 않다. 이것을 먼저 답한다."),
            # 4학기째에 딴 학점으로 받는 5학기째의 장학금은 장학금마다 다르다.
            ("4학기째인데 9학점 들으면 다음 학기 가상 장학금 돼?", first, varies), ("4학기를 마쳤는데 9학점 들었어요. 가상 장학금 돼?", first, varies), ("2학년을 마쳤는데 9학점 들었어요. 가상 장학금 돼?", first, varies), ("2학년 2학기를 마쳤는데 9학점 들었어요. 가상 장학금 돼?", first, varies),
            ("3학년 1학기를 마쳤는데 6학점 들었어요. 가상 장학금 돼?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 6학점은 그보다 적다. 이것을 먼저 답한다."),
            ("6학기째인데 다음 학기 가상 장학금 돼?", "", f"7학기째 학생{over}"), ("3학년 다 마쳤는데 가상 장학금 돼?", "", f"7학기째 학생{over}"), ("졸업유예 중인데 이번 학기 가상 장학금 돼?", "", f"졸업을 유예한 학생{over}"),
            # 졸업을 미루지 않는다고 했다.
            *((f"{said} 3학년 2학기에 9학점만 들으면 가상 장학금 돼?", then, "6학기째는 7학점 이상 취득해야 한다(제3조). 질문한 9학점은 그보다 적지 않다. 이것을 먼저 답한다.")
              for said in ("졸업 유예 안 하고", "졸업유예 말고", "졸업유예 없이", "졸업유예하지 않고", "졸업유예 대신", "졸업을 미루지 않고", "졸업 안 미루고")),
        ):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertIn(self.rest + (f"{row}\n" if row else "") + "</조문>", sent)
                self.assertIn(f"</질문>\n\n{note}\n\n답 형식:", sent)

    def test_credits_that_may_not_be_all_the_student_takes_are_not_compared(self):
        # 「8학기째인데 3학점 세 과목 들으면 장학금 받을 수 있어?」에 3학점은 8학점보다 적다고 적어 보냈다. 모두 9학점이다.
        rule = "</질문>\n\n6학기째는 7학점 이상 취득해야 한다(제3조). 이것을 먼저 답한다.\n\n"
        result = self.result(self.article.replace("가상별빛", "건축학"))
        for message in (
            *(f"6학기째인데 3학점 {several} 들으면 가상 장학금 돼?" for several in ("세 과목", "과목 세 개", "두 개", "강의 4개", "과목 둘", "과목 여러 개", "과목을 한두 개", "두 가지")),
            "6학기째인데 재수강 3학점, 전공 3학점, 교양 3학점 들으면 가상 장학금 돼?", "6학기째인데 3학점씩 들으면 가상 장학금 돼?", "6학기째인데3학점두과목들으면가상장학금돼?", "6학기째인데 전공이랑 교양 각각 3학점 들으면 가상 장학금 돼?",
            # 듣지 않을 학점이거나 견줄 기준을 말했다.
            *(f"6학기째인데 3학점 {lost} 가상 장학금 못 받아?" for lost in ("F 받으면", "에프 나오면", "날리면", "날려서")),
            "6학기째인데 7학점 못 채우면 가상 장학금 못 받아?", "6학기째인데 7학점이 안 되면 가상 장학금 못 받아?", "6학기째인데 7학점 미만이면 가상 장학금 못 받아?", "6학기째인데 6학점 이하면 가상 장학금 못 받아?",
            "6학기째인데 6학점이 모자라요. 가상 장학금 돼?", "6학기째인데 6학점 부족해요. 가상 장학금 돼?",  # 그만큼 듣는다는 뜻인지 알 수 없다.
        ):
            with self.subTest(message=message):
                self.assertIn(rule, user_text(result, message))
        # 빼는 학점을 듣는 학점으로 읽고 「3학점만 취득하면 제외됩니다」라고 답했다.
        for lost in ("취소하면", "드랍해도", "드롭하면", "빼면", "뺐는데", "뺀 뒤에도", "포기하면", "철회하면"):
            with self.subTest(lost=lost):
                self.assertIn("6학기째는 7학점 이상 취득해야 한다(제3조). 과목을 빼고 나서 취득한 학점이 그보다 적으면 장학생에서 빠진다. 이것을 먼저 답한다.", user_text(result, f"6학기째인데 3학점 {lost} 가상 장학금 못 받아?"))
        for written in ("fictional: two 3-credit courses?", "fictional: two 3 credit courses?", "fictional: 2 classes, 3 credits?", "虚构：两门3学分的课？", "काल्पनिक: दो 3 क्रेडिट कोर्स?"):
            with self.subTest(written=written):
                translated = {**result, "search_words": "장학금", "translated": "6학기째에 3학점 과목을 들으면 장학금을 받을 수 있나요?\n장학금"}
                self.assertIn(rule, user_text(translated, written, lang="en"))
        translated = {**result, "search_words": "장학금 6학점 취소", "translated": "6학기째에 수업을 하나 빼고 6학점만 들으면 장학금을 받을 수 있나요?\n장학금 6학점 취소"}
        self.assertIn("질문한 6학점은 그보다 적다.", user_text(translated, "fictional: drop one and keep 6 credits?", lang="en"))  # 찾는 말에 적힌 「취소」
        for message in ("6학기째라 6학점인데 가상 장학금 포기해야 해?", "6학기째인데 6학점만 들으면 가상 국장 취소돼?", "6학기째인데 6학점 한 과목만 들으면 가상 장학금 돼?", "6학기째라 남은 졸업학점이 6학점뿐이에요. 6학점만 신청해도 가상 장학금 돼?", "6학기째인데 6학점이 부족해서 6학점만 들어요. 가상 장학금 돼?", "6학기째인데 6학점밖에 안 돼요. 가상 장학금 돼?", "6학기째인데 6학점밖에 못 들어요. 가상 장학금 돼?", "6학기째인데 남은 6학점만 들으면 가상 장학금 돼?", "6학기째인데 졸업까지 6학점 남았어요. 가상 장학금 돼?",
                        *(f"6학기째인데 6학점이 모자라서 6학점 수업을 {take} 가상 장학금 돼?".replace("6학점 수업", "그만큼") for take in ("신청하면", "듣는데", "들으면", "들었는데", "들어도", "들을 건데", "수강하면", "이수하면")),
                        "6학기째인데 2개 학기 전부터 6학점이에요. 가상 장학금 돼?"):
            with self.subTest(message=message):
                self.assertIn("질문한 6학점은 그보다 적다.", user_text(result, message))
        for asked in ("6학기째에 6학점을 들으면 장학금을 받을 수 있나요?", "6학기째에 학점 6개만 들으면 장학금을 받을 수 있나요?", "6학기째에 과목 6개를 들으면 장학금을 받을 수 있나요?"):  # 모델은 학점을 개수나 과목으로 옮기기도 한다.
            with self.subTest(asked=asked):
                self.assertIn("질문한 6학점은 그보다 적다.", user_text({**result, "search_words": "장학금", "translated": f"{asked}\n장학금"}, "fictional: only 6 credits of classes?", lang="en"))

    def test_aid_for_one_more_semester_without_putting_graduation_off(self):
        # 「졸유 말고 그냥 한학기 더 등록하려는데 그때도 성적장학 대상에 들어가?」에 등록금만 내면 된다는 답이 섞였다.
        result, note = self.result(), "졸업을 미루지 않아도, 수업연한을 다 채우고 더 다니는 학기에는 「수업연한을 초과한 학생」이라 장학생 선정 대상에서 제외한다(제3조). 이것을 먼저 답한다."
        for message, goes in (
            ("졸유 말고 그냥 한 학기 더 등록하려는데 그때도 가상 장학금 돼?", True), ("졸업유예 안 하고 한 학기 더 다니면 가상 장학금 나와?", True),
            ("졸업유예하고 한 학기 더 다니면 가상 장학금 나와?", False), ("한 학기 더 다니면 가상 장학금 나와?", False), ("졸업유예 안 하면 가상 장학금 나와?", False), ("졸업유예 안 하고 6학기째인데 다음 학기 가상 장학금 나와?", False),
            ("졸업유예하려고 하는데 다음 학기 가상 장학금 나와?", False), ("졸업유예 안 하고 5학기째인데 다음 학기 가상 장학금 나와?", False),
            ("졸업유예 할지 한 학기 더 다닐지 고민인데 이번 학기 가상 장학금 조건이 뭐야?", False),
        ):
            with self.subTest(message=message):
                self.assertIs(f"</질문>\n\n{note}\n\n" in user_text(result, message), goes)

    def test_the_aid_of_this_semester_before_graduation_is_put_off(self):
        # 「4학년 2학기인데 졸업유예 신청하면 이번 학기 국가장학금 취소되나요?」에 8학기째는 수업연한을 이미 넘겼다며 빠진다고 답했다.
        result, note = self.result(), "졸업유예를 신청하면 이번 학기의 장학금이 어떻게 되는지는 조문에 적혀 있지 않다. 이것을 먼저 답한다. 졸업을 미룬 뒤의 학기에는 「수업연한을 초과한 학생」이라 장학생 선정 대상에서 제외한다(제3조)."
        for message, goes in (
            *((f"3학년 2학기인데 졸업유예 신청하면 이번 학기 가상 장학금 {what}?", True) for what in ("취소돼", "영향 있어", "끊겨", "유지돼", "그대로 나와", "계속 나와", "문제 없어")),
            ("3학년 2학기인데 졸업유예 신청하려고 해. 이번 학기 가상 장학금 받을 수 있어?", False), ("졸업유예하면 다음 학기 가상 장학금 끊겨?", False), ("졸업유예하고 계속 가상 장학금 받을 수 있어?", False), ("졸업유예 중인데 이번 학기 가상 장학금 끊겨?", False),
            ("졸업유예하면 지금 받고 있는 가상 장학금은 끊겨?", True), ("졸업유예하려는데 가상 장학금은 그대로 나와?", True), ("졸업유예하면 가상 장학금 취소돼?", True),
            ("졸업유예 말고 다니면 이번 학기 가상 장학금 유지돼?", False), ("3학년 2학기인데 이번 학기 가상 장학금 취소돼?", False), ("졸업유예 신청하면 이미 받은 가상 장학금 취소돼?", False),
        ):
            with self.subTest(message=message):
                self.assertIs(f"</질문>\n\n{note}\n\n" in user_text(result, message), goes)

    def test_a_fact_repeated_from_the_note_stays_in_the_answer(self):
        # 「졸업유예하면 이번 학기 장학금은 그대로 유지되죠?」에 조문에 적혀 있지 않다고 맞게 쓴 문장을, 베낀 지침으로 보고 지웠다. 답하는 법을 이르는 문장은 지운다.
        unwritten = "졸업유예를 신청하면 이번 학기의 장학금이 어떻게 되는지는 조문에 적혀 있지 않다."
        either = "5학기째의 장학금은 장학금마다 정한 학점이 다르고, 6학기째의 장학금은 7학점 이상 취득해야 한다(제3조)."
        left, used_up = "휴학할 수 있는 기간이 남았으면 위원회의 심의 없이 그 안에서 휴학원을 다시 내면 된다.", "그 기간을 다 썼으면 위원회의 심의를 받는다."
        rule, leave = "제3조에 따르면 가상 장학생은 달빛으로 정합니다.", MoreLeaveNoteTests.result
        for result, message, lang, written, shown in (
            (self.result(), "졸업유예하면 이번 학기 가상 장학금은 그대로 나와?", "ko", f"{unwritten} {rule}", f"{unwritten} {rule}"),
            (self.result(), "5학기째인데 9학점 들으면 가상 장학금 돼?", "ko", f"{either} {rule} 몇 학기째의 장학금인지에 따라 다르므로 두 경우를 나누어 답한다.", f"{either} {rule}"),
            (leave, "휴학 더 할 수 있어?", "ko", f"제3조에 따르면 가능합니다. {left} {used_up}", f"제3조에 따르면 가능합니다. {left} {used_up}"),
            (leave, "fictional: more leave?", "en", f"According to Article 3 (제3조), yes. {left}", "According to Article 3 (제3조), yes."),
        ):
            with self.subTest(message=message):
                if lang == "en":
                    result = {**result, "search_words": "휴학 연장", "translated": "휴학을 더 할 수 있나요?\n휴학 연장"}
                chat = ai_chat.AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=written))]))

                async def collect(chat=chat, result=result, message=message, lang=lang):
                    return [event async for event in chat.events(result, message, "fast", lang=lang)]

                self.assertEqual(answer_text(run_without_sockets(collect())), shown)

    def test_credits_are_not_judged_while_the_semester_of_the_aid_is_open(self):
        # 이번 학기의 장학금인지 다음 학기의 장학금인지에 따라 다르다. 두 줄만 보내면 「7학기 등록했는데 9학점 듣고 있어요. 장학금 짤리나요?」에 조건을 채우지 못해 제외된다고 답했다(세 번 모두).
        result = self.result(self.article.replace("가상별빛", "건축학"))
        either = "{}학기째의 장학금은 장학금마다 정한 학점이 다르고, {}학기째의 장학금은 7학점 이상 취득해야 한다(제3조).{} 몇 학기째의 장학금인지에 따라 다르므로 두 경우를 나누어 답한다."
        note = either.format(5, 6, " 질문한 9학점은 7학점보다 적지 않다.")
        for message, expected in (
            ("건축학 8학기째인데 9학점 들으면 가상 장학금 돼?", either.format(8, 9, " 질문한 9학점은 7학점보다 적지 않다.")), ("5학기째인데 6학점 들으면 가상 장학금 돼?", either.format(5, 6, " 질문한 6학점은 7학점보다 적다.")),
            ("5학기째인데 7학점 들으면 가상 장학금 돼?", either.format(5, 6, " 질문한 7학점은 7학점보다 적지 않다.")),
            # 모두 몇 학점을 듣는지 모른다.
            ("5학기째인데 3학점 과목 두 개 들으면 가상 장학금 돼?", either.format(5, 6, "")), ("5학기째인데 졸업에 6학점 모자라. 가상 장학금 돼?", either.format(5, 6, "")), ("5학기째인데 졸업학점이 6학점 부족해. 가상 장학금 돼?", either.format(5, 6, "")),
        ):
            with self.subTest(message=message):
                self.assertIn(f"</질문>\n\n{expected}\n\n", user_text(result, message))
        for message, goes in (
            ("5학기 등록했는데 9학점 듣고 있어요. 가상 장학금 짤려?", True), ("3학년 1학기에 9학점 들었는데 가상 장학금 못 받아?", True), ("3학년인데 9학점 들으면 가상 장학금 돼?", True),
            ("5학기째인데 가상 장학금 돼?", False), ("4학기째인데 9학점 들으면 가상 장학금 돼?", False), ("6학기째인데 9학점 들으면 가상 장학금 돼?", False), ("건축학 5학기째인데 9학점 들으면 가상 장학금 돼?", False), ("9학점 들으면 가상 장학금 돼?", False),
            ("5학기째인데 편입생이고 9학점 들어요. 가상 장학금 돼?", False),
            # 「때」는 지나간 학기를 말할 때가 많지만, 그 학기에 하면 어떤지 물을 때도 쓴다.
            ("3학년 1학기 때 9학점만 들으면 가상 장학금 돼?", True), ("3학년 때 9학점만 수강하면 가상 장학금 돼?", True), ("5학기 때 9학점만 신청하면 가상 장학금 돼?", True), ("5학기째 때 9학점만 신청하면 가상 장학금 돼?", True),
            *((f"{when} 때 9학점 {said} 가상 장학금 돼?", False) for when in ("3학년 1학기", "3학년", "5학기") for said in ("들었으면", "받았으면", "수강했으면", "들었는데", "들었어요. 이번에 하면")),
        ):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertIs(f"</질문>\n\n{note}\n\n" in sent, goes)
                self.assertIs("두 경우를 나누어 답한다" in sent, goes)
        translated = {**result, "search_words": "장학금", "translated": "3학년 1학기에 9학점만 신청하면 장학금을 받을 수 있나요?\n장학금"}
        self.assertIn(note, user_text(translated, "fictional: only nine credits in my third year?", lang="en"))

    def test_aid_that_another_rule_decides_gets_no_note(self):
        # 밖에서 주는 장학금은 주는 곳이 따로 정할 수 있는데, 9학기째면 어느 장학금도 받을 수 없다고 적어 보냈다.
        result = self.result(self.article.replace("가상별빛", "건축학"))
        for what in ("외부", "교외", "민간", "사설", "지자체", "재단", "기탁", "근로"):
            for message, who in ((f"7학기째 등록하면 가상 {what} 장학금도 못 받아?", "7학기째 학생"), (f"졸업유예하면 가상 {what} 장학금도 못 받아?", "졸업을 유예한 학생")):
                with self.subTest(message=message):
                    self.assertIn(
                        f"{who}은 「수업연한을 초과한 학생」이라 이 규정의 장학생에서는 제외한다(제3조). 다른 법규가 있거나 장학금을 주는 곳이 따로 정한 장학금은 그 기준을 따른다. 두 가지를 다 답한다.",
                        user_text(result, message),
                    )
            with self.subTest(what=what):
                self.assertIn("초과학기에 다니는 학생은 「수업연한을 초과한 학생」이라 이 규정의 장학생에서는 제외한다(제3조). 다른 법규가", user_text(result, f"초과학기인데 가상 {what} 장학금은 받을 수 있어?"))
            for message in (f"2학년인데 12학점 들으면 가상 {what} 장학금 돼?", f"이번에 12학점 들었는데 가상 {what} 장학금 돼?", f"가상 {what} 장학금 돼?", f"5학기째인데 12학점 들으면 가상 {what} 장학금 돼?"):
                with self.subTest(message=message):
                    sent = user_text(result, message)
                    self.assertNotIn("이것을 먼저 답한다", sent)
                    self.assertNotIn(ai_chat._NO_SEMESTER_NOTE, sent)
                    self.assertNotIn("두 경우를 나누어 답한다", sent)
                    self.assertNotIn("두 가지를 다 답한다", sent)
        self.assertNotIn("초과학기에 다니는 학생은", user_text(result, "초과학기인데 가상 장학금은 받을 수 있어?"))  # 이 말의 뜻을 풀어 주는 글이 따로 간다.
        self.assertIn("「수업연한을 초과한 학생」이라 이 규정의 장학생에서는 제외한다", user_text({**result, "search_words": "장학금", "translated": "7학기째 학생도 교외 장학금을 받을 수 있나요?\n장학금"}, "fictional: a grant from outside?", lang="en"))
        self.assertNotIn(ai_chat._NO_SEMESTER_NOTE, user_text(result, "이번에 12학점 들었는데 징계 받았어요. 가상 장학금 돼?"))
        for message in (
            "징계 받았는데 2학년이고 12학점 들었어요. 가상 장학금 돼?", "정학 당했는데 2학년이고 12학점 들었어요. 가상 장학금 돼?", "근신 중인데 2학년이고 12학점 들었어요. 가상 장학금 돼?", "2학년인데 12학점 들었어요. 이미 받은 가상 장학금 어떻게 돼?",
            "2학년인데 9학점으로 줄이면 가상 장학금 돌려줘야 해?", "2학년인데 9학점으로 줄이면 가상 장학금 반환해?", "2학년인데 9학점으로 줄이면 가상 장학금 뱉어내?", "2학년이고 12학점 들었는데 가상 장학금 언제 들어와?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("이것을 먼저 답한다", user_text(result, message))

    def test_dropping_a_course_is_answered_by_the_credits_that_are_left(self):
        # 과목을 빼는 일의 풀이를 보내면 학교가 지우는 과목의 차례로 답하고, 아무것도 보내지 않으면 휴학하면 수강신청이 취소된다는 항으로 답했다(2027-01-01 실제 모델).
        note = "과목을 빼는 일만으로 장학생에서 빠진다고는 적혀 있지 않다. 과목을 빼고 나서 취득한 학점이 그 장학금의 지급기준에 정한 학점보다 적을 때 빠진다(제3조). 이것을 먼저 답한다."
        changing = {**RESULT["citations"][0], "article_path": f"제4조({ai_chat._DROPPING_TITLE})", "snippet": "가상 과목은 달빛 기간에 바꾼다."}
        result = {**self.result(), "citations": [*self.result()["citations"], changing]}
        for message, goes in (
            ("과목 하나 빼면 가상 장학금 못 받아?", True), ("한 과목 덜 들으면 가상 장학금 안 나와?", True), ("수업 빼먹으면 가상 장학금 못 받아?", False), ("수업 하루 빼면 가상 장학금 못 받아?", False), ("수강 철회하면 가상 장학금 끊겨?", True), ("가상 장학금 받는 중인데 과목 드랍하면 장학금에 문제 생겨?", True), ("과목하나포기하면가상장학금못받아?", True),
            ("과목 하나 뺐는데 가상 장학금 언제 나와?", False), ("과목 빼고 휴학하면 가상 장학금 못 받아?", False), ("과목 하나 빼려면 어떻게 해? 가상 장학금 받는 중이야", False), ("가상 장학금 못 받아?", False),
            ("1학년인데 과목 하나 빼면 가상 장학금 못 받아?", False), ("과목 하나 빼서 12학점이면 가상 장학금 못 받아?", False),  # 학기나 학점을 말하면 그것과 견준 글이 간다.
        ):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertIs(note in sent, goes)
                self.assertNotIn(ai_chat._DROPPING_NOTE, sent)
                if goes:
                    with patch.object(ai_chat, "is_open_case", return_value=True):
                        self.assertFalse(ai_chat._leaves_it_open(result, message))
        self.assertIn(ai_chat._DROPPING_NOTE, user_text(result, "과목 하나 빼려면 언제까지 해야 해?"))
        self.assertNotIn(note, user_text({**result, "citations": [changing]}, "과목 하나 빼면 가상 장학금 못 받아?"))
        translated = {**result, "search_words": "수강신청 변경 장학금", "translated": "과목 하나를 취소하면 장학금을 받지 못하나요?\n수강신청 변경 장학금"}
        self.assertIn(note, user_text(translated, "fictional: drop one class?", lang="en"))

    def test_credits_lost_in_the_translation_are_read_from_the_question(self):
        # 「only registered for 7 credits so far …」가 「등록금 감면을 받으려면 최소 몇 학점을 들어야 하나요?」로 옮겨져, 등록금의 절반을 낸다고 답했다(2027-01-01 실제 모델).
        result = {**self.result(self.article.replace("가상별빛", "건축학")), "search_words": "장학금 학점"}
        asked, second = {"translated": "가상 장학금을 받으려면 최소 몇 학점을 들어야 하나요?\n장학금 학점"}, {"translated": "3학년 2학기인데 가상 장학금을 받을 수 있나요?\n장학금 학점"}
        for written in ("fictional: only 9 credits so far?", "fictional 9 more credits?", "虚构 9个学分 够吗？", "काल्पनिक 9 क्रेडिट?"):
            with self.subTest(written=written):
                self.assertIn(ai_chat._NO_SEMESTER_NOTE, user_text({**result, **asked}, written, lang="en"))
                self.assertIn("질문한 9학점은 그보다 적지 않다.", user_text({**result, **second}, written, lang="en"))
        self.assertNotIn(ai_chat._NO_SEMESTER_NOTE, user_text({**result, **asked}, "fictional: how many credits?", lang="en"))

    def test_credits_without_the_semester_are_not_left_open(self):
        article = f"{self.article}\n그 밖에 부득이한 사유가 있는 학생의 장학금은 심의를 거쳐 정한다."
        with patch.object(ai_chat, "is_open_case", return_value=True):  # 견주면 답이 나오는 질문은 열어 두지 않는다.
            self.assertFalse(ai_chat._leaves_it_open(self.result(article), "이번에 12학점 들었는데 가상 장학금 돼?"))
            self.assertFalse(ai_chat._leaves_it_open(self.result(article), "한 학기 더 다니면 가상 장학금 돼?"))
            self.assertTrue(ai_chat._leaves_it_open(self.result(article), "가상 장학금 돼?"))

    def test_a_fifth_year_is_over_the_years_only_for_a_four_year_major(self):
        note = "5년째 다니는 학생은 4년제 전공이면 「수업연한을 초과한 학생」이라 장학생 선정 대상에서 제외한다. 건축학전공이면 아직 수업연한 안이다(제3조). 이것을 먼저 답한다."
        result = self.result(self.article.replace("가상별빛", "건축학"))
        for message, goes in (
            ("5년째 다니는데 가상 장학금 돼?", True), ("5학년인데 가상 장학금 받아?", True), ("건축학 5년째인데 가상 장학금 돼?", False), ("건축학 5학년인데 가상 장학금 돼?", False),
            *((f"{away} 5년째 다니는데 가상 장학금 돼?", False) for away in ("군대 다녀와서", "군복무하고", "전역하고", "제대하고", "입대했다가", "교환학생 갔다가", "복학해서", "1년 쉬고", "일 년 쉬는 바람에", "좀 쉬었다가", "1년 쉰 뒤", "유학 갔다가", "워킹홀리데이 갔다가", "잠깐 떠났다 돌아와서")),
            ("5년째 다니는데 4학년이에요. 가상 장학금 돼?", False), ("유학생인데 5년째예요. 가상 장학금 돼?", True), ("휴학해서 5년째 다니는데 가상 장학금 돼?", False), ("5년째 다니는데 가상 휴학 돼?", False),
        ):
            with self.subTest(message=message):
                self.assertIs(note in user_text(result, message), goes)
        self.assertNotIn("5년째 다니는 학생은", user_text(self.result(self.article.replace("(가상별빛은 8학기)", "")), "5년째 다니는데 가상 장학금 돼?"))

    def test_an_unclear_semester_is_not_compared(self):
        result = self.result(self.article.replace("가상별빛", "건축학"))
        for message in (
            "3학년인데 12학점 들으면 가상 장학금 돼?",  # 5학기째면 장학금마다 다르고, 6학기째면 정해져 있다.
            # 5학기째에 딴 학점은 학점이 정해진 다음 학기의 장학금에 쓰인다. 「4학년 1학기에 9학점 들었는데 장학금 못 받나요?」에 장학금마다 다르다고만 적어 보냈다.
            "5학기째인데 9학점 들으면 가상 장학금 돼?", "3학년 1학기에 9학점 들었는데 가상 장학금 못 받아?", "건축학 4학년인데 10학점이면 가상 장학금 돼?",
            # 학생 둘의 학기가 섞였다.
            "친구는 7학기째인데 저는 2학년이에요. 12학점 들으면 가상 장학금 돼?",
            # 졸업을 미루기 전의 장학금이다. 미룬 뒤의 일로 읽으면 지금 학기의 장학금까지 받을 수 없다고 답한다.
            "6학기째인데 졸업유예하려고 해요. 이번 학기 가상 장학금은 받을 수 있나요?", "졸업유예 신청하면 이미 나온 가상 장학금은?", "졸업 미루려고 하는데 지금 3학년 2학기 가상 장학금은 나와?",
            "졸업유예하면 받은 가상 장학금은 어떻게 돼?",
            "1학년 때 9학점 들었는데 가상 장학금 못 받아?", "1학년 2학기 때 9학점 들었는데 가상 장학금 못 받아?", "6학기까지 9학점씩 들으면 가상 장학금 돼?", "2학년인데 9학점이면 가상 별빛 동아리 돼?", "휴학 3학기 했고 2학년인데 12학점이면 가상 장학금 돼?", "2학년이었다가 3학년 되는데 9학점이면 가상 장학금 돼?", "가상 장학금은 몇 학기까지 나와? 6학기 넘게 다니면?",
            "편입해서 2학년인데 9학점이면 가상 장학금 돼?", "2학년인데 재수강도 가상 장학금 9학점에 포함돼?", "2학년인데 9학점이면 가상 휴학 돼?", "2학기에 9학점이면 가상 장학금 돼?",
        ):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertNotIn("이것을 먼저 답한다", sent)
                self.assertNotIn(self.rest + "</조문>", sent)

    def test_the_semester_is_read_from_the_students_own_words(self):
        for said, terms in (
            ("7학기째인데", (7, 7)), ("4학년 1학기인데", (7, 7)), ("3학년 5학기째인데", (5, 5)), ("3학년 6학기째인데", (6, 6)), ("4학년 9학기째인데", (9, 9)), ("3학년인데", (5, 6)), ("새내기인데", (1, 2)),
            ("7학기 다 다녔는데", (8, 8)), ("4학년 1학기 마쳤는데", (8, 8)), ("3학년 마쳤는데", (7, 7)),
            *((f"4학년까지 {all_of_it}마쳤는데", (9, 9)) for all_of_it in ("", "다 ", "모두 ", "전부 ", "꽉 ")), *((f"8학기까지 {all_of_it}채웠는데", (9, 9)) for all_of_it in ("", "다 ", "모두 ", "전부 ", "꽉 ")),
            # 학년과 학기가 맞지 않는다. 편입했거나 다른 학생의 학기다.
            ("4학년 3학기인데", None), ("4학년인데 6학기째인데", None), ("3학년인데 4학기째인데", None), ("3학년인데 7학기째인데", None),
            # 지금 몇 학기째인지를 말한 것이 아니다.
            *((f"7학기{words}", None) for words in ("까지 다니면", " 이상 다니면", " 이하로 다니면", " 이내에 끝내면", " 안에 끝내면", "부터는", " 남았는데", " 넘게 다니면", " 초과하면")),
            *((f"3학년{words}", None) for words in ("까지 다니면", " 이상이면", " 이하면", "부터는")), ("2024학년 1학기에는", None), ("2024학년에는", None), ("2026학기에는", None),
        ):
            with self.subTest(said=said):
                self.assertEqual(ai_chat._semester_now(f"{said} 가상 장학금 돼?"), terms)

    def test_other_questions_and_other_articles_stay_as_they_are(self):
        self.assertIn(self.article, user_text(self.result(), "새내기인데 가상 휴학 돼?"))
        for snippet in ("다만, 5학기 이상 이수한 학생은 7학점 이상으로 한다.", "다만, 가상 학생은 7학점 미만으로 한다.", "5학기 이상 이수한 학생은 7학점 미만으로 신청한다."):
            with self.subTest(snippet=snippet):
                self.assertIn(f"{snippet}\n</조문>", user_text(self.result(snippet), "가상 장학금 받으려면 몇 학점 들어야 해?"))

    def test_the_card_keeps_the_words_of_the_rule(self):
        result = self.result()
        user_text(result, "가상 장학금 받으려면 몇 학점 들어야 해?")
        self.assertEqual(result["citations"][0]["snippet"], self.article)

    def test_credits_named_for_aid_are_compared_and_not_left_open(self):
        # 8학점이 기준이라고 쓴 뒤에도 「7학점이 해당하는지는 적혀 있지 않습니다」를 붙이곤 했다.
        rules = ai_chat.OPEN_CASE_FORMATS["ko"]
        named, unnamed = "막학기라 남은 6학점만 신청했어 가상 장학금 나올까?", "이사 때문에 수업을 빠졌는데 가상 장학금 나올까?"
        article = f"{self.article}\n그 밖에 부득이한 사유가 있는 학생의 장학금은 심의를 거쳐 정한다."
        self.assertNotIn(rules, user_text(self.result(article), named))
        self.assertIn(rules, user_text(self.result(article), unnamed))
        self.assertIn(rules, user_text(self.result(article.replace("미만으로 한다", "이상으로 한다")), named))


class ShortNameNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 자율전공학부로 들어온 학생은 달빛 심사를 받지 않는다."}]}

    def test_the_short_name_is_explained_when_the_article_has_the_full_name(self):
        for message in ("자전으로 들어왔는데 가상 달빛 심사 받아?", "가상 자전인데 달빛 심사 봐야 돼?", "자전도 가상 달빛 심사 있어?", "자전 학생은 가상 달빛 심사 안 받아?"):
            with self.subTest(message=message):
                self.assertEqual(user_text(self.result, message).count(ai_chat._SHORT_NAME_NOTE), 1)
        for result, message in ((RESULT, "자전인데 가상 달빛 심사 받아?"), (self.result, "가상 달빛 자전거 심사 받아?"), (self.result, "공자전 가상 달빛 심사 받아?"), (self.result, "가상 달빛 심사 받아?")):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._SHORT_NAME_NOTE, user_text(result, message))

    def test_skipping_the_orientation_is_not_said_to_cancel_the_admission(self):
        # 입학 허가를 취소하는 일은 바로 앞의 항에 적힌 등록금의 일이다. 모델은 둘을 이어 답했다.
        rule = {**RESULT, "citations": [{**RESULT["citations"][0], "article_path": "제9조(가상 신입생)", "snippet": "① 등록금을 내지 않으면 가상 입학 허가를 취소할 수 있다.\n② 가상 신입생은 오리엔테이션에 참석하여야 한다."}]}
        note = ai_chat._ORIENTATION_NOTE.format(place="제9조 제2항")
        skips = (
            "안 가면 어떻게 돼?", "안가면 어떻게 돼?", "안 간 사람은 어떻게 돼?", "안 갈 건데 괜찮아?", "못 가면 어떻게 돼?", "못 간 사람은 어떻게 돼?", "못 갈 것 같아 어떡해", "빠지면 어떻게 돼?", "빠진 사람은 어떻게 돼?",
            "빠질 것 같아", "빠져도 돼?", "빠졌는데 괜찮아?", "불참하면 어떻게 돼?", "불이익 있어?", "꼭 가?", "필참이야?", "필수야?", "의무야?", "무조건 가?", "\n반드시 가?", "참석 안 하면?", "참석을 못 하면?", "참석해야 해?",
            "참가하지 않으면?",
        )
        for message in (*(f"신입생 오티 {how}" for how in skips), "오티 안 가면 어떻게 돼?", "신입생인데요.\n오티 안 가면 어떻게 돼?", "새내기 ot 안 가면 어떻게 돼?", "오리엔테이션 꼭 가야 돼?", "신생 설명회에 참석하지 않으면 어떻게 되나요?", "신입생 설명회 꼭 가야 돼?"):
            with self.subTest(message=message):
                self.assertIn(f"</질문>\n\n{note}\n\n", user_text(rule, message))
        # 외국어 질문은 옮긴 질문만 본다. 둘째 줄은 찾는 말이다.
        self.assertIn(note, user_text({**rule, "translated": "신입생 오리엔테이션을 빠지면 어떻게 되나요?\n→ 신입생 오리엔테이션 결석"}, "What if I skip the orientation?"))
        self.assertNotIn(note, user_text({**rule, "translated": "신입생은 언제 등록하나요?\n→ 신입생 오리엔테이션 불참"}, "When do freshmen register?"))
        for result, message in (
            (RESULT, "신입생 오티 안 가면 어떻게 돼?"),  # 그 항이 함께 가지 않는다.
            *((rule, message) for message in (
                "신입생 오티 언제야?", "신입생 등록금 꼭 내야 돼?", "전공 오리엔테이션 꼭 가야 돼?", "학과 배정 오리엔테이션 꼭 가야 돼?", "수업 오티 안 가도 돼?", "강의 오티 안 가도 돼?", "교양 오티 안 가도 돼?",
                "과목 오티 안 가도 돼?", "첫 주 오티 빠져도 돼?", "동아리 오티 안 가도 돼?", "오티 안 가면 결석이야?", "오티 안 가면 출석 점수 깎여?", "오티티 보느라 안 가도 돼?", "오티스 승강기 꼭 타야 돼?", "초코오티 꼭 먹어야 돼?",
                # 신입생의 오리엔테이션이 아니거나, 등록금까지 내지 않아 입학 허가의 취소가 답인 질문
                *(f"{what} 오리엔테이션 안 가면 어떻게 돼?" for what in (
                    "기숙사", "생활관", "현장실습", "인턴", "계절학기", "공학인증", "교환학생", "대학원", "석사", "박사", "재입학", "복학생", "근로장학", "튜터", "멘토링", "봉사단", "캠프", "특강", "학생회",
                )),
                *(f"신입생 오티 안 가고 {unpaid} 어떻게 돼?" for unpaid in ("등록금도 안 내면", "등록금도 못 내면", "학비도 못 내면", "수업료를 못 내면", "돈도 안 내면", "안 낸 돈이 있으면", "납부도 안 냈으면", "미납이면", "학적부도 안 쓰면")),
                "OTP 꼭 있어야 돼?", "NOT 꼭 써야 돼?", "장학금 설명회 꼭 가야 돼?",
            )),
        ):
            with self.subTest(message=message):
                self.assertNotIn("오리엔테이션에 참석해야 한다(", user_text(result, message))

    def test_a_student_who_leaves_before_being_placed_is_told_it_happens_after_the_return(self):
        returned = {**RESULT["citations"][0], "article_path": "제9조(달빛 학과의 배정)", "snippet": "① 휴학으로 학적이 변동된 자는 복학 후 가상 달빛 학과에 배정한다."}
        later = ai_chat._PLACED_AFTER_RETURN_NOTE.format(place="제9조 제1항")
        by_article = {**self.result, "citations": [*self.result["citations"], returned]}
        own = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 자율전공학부의 전공배정은 달빛 모임이 정한다."}, returned]}
        for result, note in ((by_article, ai_chat._PLACED_BY_ARTICLE_NOTE), (own, ai_chat._PLACED_NOTE)):
            for why in ("군대 가면", "입대하면", "휴학하면", "쉬고 오면", "한 학기 쉴 건데", "전역하고", "복학하면", "군 복무 마치고"):
                with self.subTest(note=note[40:60], why=why):
                    self.assertIn(f"</질문>\n\n{note}{later}\n\n", user_text(result, f"자전인데 {why} 전공 선택은 언제 해?"))
            with self.subTest("휴학을 말하지 않았다"):
                self.assertIn(f"</질문>\n\n{note}\n\n", user_text(result, "자전인데 전공 선택은 언제 해?"))
        # 그 일을 적은 조가 함께 가지 않으면 잇지 않는다. 배정하는 때를 적은 조가 가면 그것을 알려 준다.
        timed = {**returned, "article_path": "제8조(달빛 배정)", "snippet": "가상 달빛 배정은 첫해 끝에 한다."}
        when = ai_chat._PLACED_WHEN_NOTE.format(place="제8조")
        other = {**by_article, "citations": [*self.result["citations"], timed]}
        for asked, more in (("군대 가면 전공 선택은 언제 해?", when), ("전공 선택 시기 알려줘", when), ("전공은 몇 학년 때 골라?", when), ("전공 몇 학기에 정해?", when), ("전공은 몇 월에 골라?", when), ("전공 어떻게 골라?", "")):
            with self.subTest(asked):
                self.assertIn(f"</질문>\n\n{ai_chat._PLACED_BY_ARTICLE_NOTE}{more}\n\n", user_text(other, f"자전인데 {asked}"))
        both = {**by_article, "citations": [*self.result["citations"], timed, returned]}
        self.assertIn(f"{ai_chat._PLACED_BY_ARTICLE_NOTE}{later}\n\n", user_text(both, "자전인데 군대 가면 전공 선택은 언제 해?"))  # 쉬는 학생에게는 복학한 뒤의 일만 알린다.
        self.assertIn(f"{ai_chat._PLACED_BY_ARTICLE_NOTE}{when}\n\n", user_text(both, "자전인데 전공 선택은 언제 해?"))

    def test_a_question_about_being_placed_in_a_major_is_not_answered_with_the_change_of_major(self):
        placing = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 자율전공학부의 전공배정은 달빛 모임이 정한다."}]}
        by_article = {**self.result, "citations": [*self.result["citations"], {**RESULT["citations"][0], "article_path": "제9조(달빛 학과의 배정)", "snippet": "가상 쉬던 학생은 돌아온 뒤에 자리를 정한다."}]}
        for result, message, note, other in (
            (placing, "자전인데 원하는 전공 떨어지면 아무 과로나 보내나요?", ai_chat._PLACED_NOTE, ai_chat._SHORT_NAME_NOTE),
            (placing, "자전도 가상 달빛 심사 있어?", ai_chat._SHORT_NAME_NOTE, ai_chat._PLACED_NOTE),  # 배정을 묻지 않았다.
            (self.result, "자전인데 원하는 전공 떨어지면 아무 과로나 보내나요?", ai_chat._SHORT_NAME_NOTE, ai_chat._PLACED_NOTE),  # 배정을 적은 조문이 없다.
            # 그 학부의 배정을 적은 항은 없고 배정의 다른 조만 있다. 위의 풀이를 보내니 전과를 적은 항으로 답을 지어냈다.
            (by_article, "자전인데 한 학기 다니고 군대 가면 전공 선택은 언제 해?", ai_chat._PLACED_BY_ARTICLE_NOTE, ai_chat._SHORT_NAME_NOTE),
            (by_article, "자전도 가상 달빛 심사 있어?", ai_chat._SHORT_NAME_NOTE, ai_chat._PLACED_BY_ARTICLE_NOTE),
            (placing, "자전인데 한 학기 다니고 군대 가면 전공 선택은 언제 해?", ai_chat._PLACED_NOTE, ai_chat._PLACED_BY_ARTICLE_NOTE),
            # 「전공 배정」이라고 스스로 말한 질문. 지도교수의 배정은 다른 일이다.
            (placing, "자전인데 전공 배정 어떻게 돼?", ai_chat._PLACED_NOTE, ai_chat._SHORT_NAME_NOTE),
            (placing, "자전인데 학과배정 어떻게 돼?", ai_chat._PLACED_NOTE, ai_chat._SHORT_NAME_NOTE),
            (placing, "자전인데 지도교수 배정 어떻게 돼?", ai_chat._SHORT_NAME_NOTE, ai_chat._PLACED_NOTE),
            (placing, "자전인데 전과 배정 결과 어떻게 돼?", ai_chat._SHORT_NAME_NOTE, ai_chat._PLACED_NOTE),
        ):
            with self.subTest(message=message, note=note):
                sent = user_text(result, message)
                self.assertIn(f"</질문>\n\n{note}\n\n", sent)
                self.assertNotIn(other, sent)


class MisreadNoteTests(unittest.TestCase):
    """조문을 받고도 잘못 읽는다고 확인한 일마다 풀이가 붙는 질문과 붙지 않는 질문."""

    @staticmethod
    def sent(snippet="가상 달빛의 규칙이다.", path="제7조(가상 달빛)"):
        return {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": snippet, "article_path": path}]}

    def check(self, note, result, messages, others, translated):
        for message in messages:
            with self.subTest(message=message):
                self.assertEqual(user_text(result, message).count(note), 1)
        for message in others:
            with self.subTest(message=message):
                self.assertNotIn(note, user_text(result, message))
        self.assertNotIn(note, user_text(self.sent(), messages[0]))  # 풀이할 조문이 함께 가지 않으면 붙이지 않는다.
        for lang in ("en", "zh", "hi"):  # 외국어 질문은 옮긴 한국어로 알아본다.
            with self.subTest(lang=lang):
                self.assertIn(note, user_text({**result, "search_words": "가상 달빛", "translated": f"{translated}\n가상 달빛"}, "fictional: ?", lang=lang))

    def test_a_count_of_absences_does_not_decide_by_itself(self):
        self.check(
            ai_chat._TIMES_MISSED_NOTE, self.sent("가상 달빛 시험은 수업의 5분의 3 이상을 출석한 학생이 본다."),
            ("이번에 세 번 빠졌는데 F야?", "수업 네 번 빠졌는데 괜찮아?", "3번 결석했는데 시험 볼 수 있어?", "결석 총 5번인데 F야?", "두 번 정도 수업 못 갔는데 F야?", "교양수업두번안갔는데괜찮아?", "두 번째 빠지는 건데 F야?", "세 번 빠졌는데 전과목 F야?", "수업 다섯 번 빠졌는데 기말 보게 해 줘? 수강 취소는 돼?", "휴학생인데 계절학기 결석 세 번 하면 F야?"),
            (
                "결석하면 F야?", "지각 세 번이면 결석 한 번이야?", "조퇴 두 번 하면 결석 한 번이야?",
                "교수님이 수업을 두 번 빠지셨는데 보강 안 해줘도 돼?", "교수님이 세 번 안 오셨는데 괜찮아?", "강사님이 두 번 휴강했는데 괜찮아?",  # 빠진 사람이 교수다.
                "시험 한 번 빠졌는데 F야?", "두 번째 시험을 빠졌는데 F야?", "세 번 이상 수강하면 F야?", "기말을 빠졌어요. 한 번 더 볼 수 있어요?",
                # 횟수로 정해지는 일과 점수의 일
                "생리 때문에 한 달에 두 번 빠져도 돼?", "세 번 빠졌는데 공결돼?", "두 번 빠졌는데 병결 처리돼?", "네 번 빠졌는데 출석으로 인정돼?", "예비군 때문에 두 번 빠졌어", "민방위로 한 번 빠졌는데 괜찮아?",
                "수업 한 번 빠지면 몇 점이야?", "한 번 빠지면 점수 얼마야?", "한 번 결석하면 감점이야?", "두 번 빠지면 얼마나 깎여?",
                # 결석은 사정으로만 말했다.
                "세 번 결석했어요. 휴학할 수 있어요?",
                *(f"세 번 결석했는데 {asked}?" for asked in ("휴학할 수 있어", "복학 신청돼", "자퇴하면 돼", "재수강해야 해", "수강취소돼", "수강 신청돼", "수강 변경돼", "수강 포기돼", "수강 정정돼", "수강 철회돼", "드롭돼", "드랍돼", "전과돼", "장학금 못 받아", "계절학기 돼")),
            ),
            "수업을 네 번 빠졌는데 괜찮나요?",
        )

    def test_the_share_that_may_be_missed_is_counted_by_the_server(self):
        # 조문은 출석한 비율을 적는데, 모델은 「결석이 4분의 3을 넘으면 F」라고 뒤집어 읽기도 했다.
        result = self.sent("가상 까닭 없이 달빛 시간의 5분의 3 미만 출석한 자의 성적은 F등급으로 처리한다.")
        note = "조문의 「5분의 3」은 빠진 비율이 아니라 출석한 비율이다. 정당한 절차 없이 빠진 시간이 수업 시간의 5분의 2보다 많으면 F등급이다. 5분의 2까지는 이 조항으로 F등급이 되지 않는다."
        for message in ("결석 얼마나 하면 에프야?", "몇 번까지 빠져도 돼?", "수업 얼마나 빠지면 F 나와?", "자체휴강 몇 번까지 돼?", "최대 몇 번 결석할 수 있어?", "교수님이 그러는데 몇 번 빠지면 F예요?", "몇 주 안 나가면 F야?", "결석몇번까지괜찮아", "안 나간 게 3분의 1쯤인데 살아남을 수 있어?", "수업 절반 안 갔는데 학점 나와?", "30% 빠졌는데 F야?"):
            with self.subTest(message=message):
                self.assertEqual(user_text(result, message).count(note), 1)
        # 모두 몇 번인지 말했으면 몇 번까지인지도 셈한다. 나누어떨어지지 않으면 내린다.
        for message, told in (
            ("안 나간 게 2분의 1쯤인데 살아남을 수 있어?", "(2분의 1)은 5분의 2보다 많다"), ("결석이 3분의 1이면 F야?", "(3분의 1)은 5분의 2보다 적다"), ("수업 절반 안 갔는데 학점 나와?", "(절반)은 5분의 2보다 많다"), ("30% 빠졌는데 F야?", "(30%)은 5분의 2보다 적다"),
            ("결석 40%까지 괜찮아?", "(40%)까지는 이 조항으로 F등급이 되지 않는다"), ("5분의 2 넘게 빠지면 F야?", "(5분의 2)을 넘으면 F등급이다"), ("출석 80%고 20% 결석인데 F야?", "(20%)은 5분의 2보다 적다"), ("3분의 1밖에 안 나갔어. F야?", "(3분의 2)은 5분의 2보다 많다"),
        ):
            with self.subTest(message=message):
                self.assertIn(f"F등급이 되지 않는다. 질문한 학생이 빠진 비율{told}. 이것을 먼저 답한다.\n\n", user_text(result, message))
                with patch.object(ai_chat, "is_open_case", return_value=True):  # 견준 일은 조문이 정한 일이다.
                    self.assertFalse(ai_chat._leaves_it_open(result, message))
        # 공결을 받을 수 있는 까닭을 댔으면 견주지 않는다. 「입원해서 3분의 1 빠졌는데 F 받나요?」에 비율만 견주어 F라고 적어 보냈다.
        for why in (
            "입원해서", "수술 받느라", "병원 다니느라", "진단서 있는데", "아파서", "아픈 바람에", "다쳐서", "다친 바람에", "병이 나서", "병결로", "질병으로", "부상으로", "확진돼서", "격리돼서", "조기취업해서", "취직해서", "입사해서", "인턴 하느라",
            "공결 냈는데", "출석 인정 신청했는데", "장례 치르느라", "할머니가 돌아가셔서", "예비군 가느라", "동원 가느라", "출산해서", "결혼해서", "면접 보느라", "대회 나가느라", "학회 가느라", "학교 행사로", "봉사 가느라", "실습 가느라",
        ):
            with self.subTest(why=why):
                text = user_text(result, f"{why} 3분의 2 빠졌는데 F야?")
                self.assertNotIn("질문한 학생이 빠진 비율", text)
                with patch.object(ai_chat, "is_open_case", return_value=True):
                    self.assertTrue(ai_chat._leaves_it_open(result, f"{why} 3분의 2 빠졌는데 F야?"))
        self.assertIn("질문한 학생이 빠진 비율(3분의 2)은 5분의 2보다 많다", user_text(result, "늦잠 자서 3분의 2 빠졌는데 F야?"))
        with patch.object(ai_chat, "is_open_case", return_value=True):
            self.assertTrue(ai_chat._leaves_it_open(result, "몇 번까지 빠져도 돼?"))
        # 옮긴 글에는 까닭이 자주 빠진다. 그래서 학생이 쓴 글에서도 찾는다.
        for written in (
            "fictional: I was hospitalized.", "Hospitalized, fictional.", "fictional: I had surgery.", "fictional: I was sick.", "fictional: I was ill.", "fictional: an illness.", "fictional: I got injured.", "fictional: I have a medical note.", "fictional: my doctor said so.",
            "fictional: I went to a funeral.", "fictional: I got a job.", "fictional: I am an intern.", "fictional: my internship kept me busy.", "虚构：我住院了。", "虚构：我做了手术。", "虚构：我生病了。", "虚构：我受伤了。", "虚构：我在实习。", "虚构：我就业了。",
            "काल्पनिक: अस्पताल में था।", "काल्पनिक: बीमार था।", "काल्पनिक: ऑपरेशन हुआ।", "काल्पनिक: चोट लगी।", "काल्पनिक: डॉक्टर ने कहा।", "काल्पनिक: नौकरी मिली।", "काल्पनिक: इंटर्न हूँ।",
        ):
            with self.subTest(written=written):
                sent = user_text({**result, "search_words": "결석 학점", "translated": "결석률 30%로 F학점을 받나요?\n결석 학점"}, written, lang="en")
                self.assertIn("F등급이다.", sent)
                self.assertNotIn("질문한 학생이 빠진 비율", sent)
                with patch.object(ai_chat, "is_open_case", return_value=True):
                    self.assertTrue(ai_chat._leaves_it_open({**result, "search_words": "결석 학점", "translated": "결석률 30%로 F학점을 받나요?\n결석 학점"}, written))
        only_translated = {**result, "search_words": "결석 학점", "translated": "대회 참가로 결석률이 30%이면 F학점을 받나요?\n결석 학점"}
        self.assertNotIn("질문한 학생이 빠진 비율", user_text(only_translated, "虚构：参加比赛。", lang="zh"))
        with patch.object(ai_chat, "is_open_case", return_value=True):
            self.assertTrue(ai_chat._leaves_it_open(only_translated, "虚构：参加比赛。"))
        for written in ("fictional: I still missed 30%.", "fictional: I am an international student.", "fictional: a hospitality class.", "fictional: I am a doctoral student.", "fictional: a doctorate class.", "fictional: my skill class.", "fictional: a Jobs biography class."):
            with self.subTest(written=written):
                self.assertIn("질문한 학생이 빠진 비율", user_text({**result, "search_words": "결석 학점", "translated": "결석률 30%로 F학점을 받나요?\n결석 학점"}, written, lang="en"))
        # 옮긴 글의 둘째 줄에는 묻지 않은 「출석 인정」이 들기도 한다. 무엇을 물었는지는 첫 줄로 본다.
        asked = {"search_words": "출석 인정 횟수", "translated": "총 30회 중 최대 몇 회까지 결석하면 F인가요?\n출석 인정 횟수"}
        self.assertIn("수업이 모두 30회이면 12회까지 빠질 수 있다.", user_text({**result, **asked}, "fictional: 30 meetings", lang="en"))
        for message, told in (
            ("총 30번인데 최대 몇 번까지 빠져도 돼?", " 수업이 모두 30번이면 12번까지 빠질 수 있다."), ("수업이 전부 28회인데 몇 번까지 빠져도 돼?", " 수업이 모두 28회이면 11회까지 빠질 수 있다."),
            ("45시간 수업인데 몇 시간까지 빠져도 F 안 나와?", " 수업이 모두 45시간이면 18시간까지 빠질 수 있다."), ("총 15주인데 몇 번 빠지면 F야?", " 수업이 모두 15주이면 6주까지 빠질 수 있다."),
            ("30명 수업인데 몇 번까지 빠져도 돼?", ""), ("가상 과목이 총 3개인데 몇 번까지 빠져도 돼?", ""), ("최대 몇 번까지 빠져도 돼?", ""),
        ):
            with self.subTest(message=message):
                self.assertIn(f"F등급이 되지 않는다.{told}\n\n", user_text(result, message))
        for message in ("세 번 빠졌는데 F야?", "생리로 몇 번까지 빠져도 돼?", "공결은 최대 며칠까지 빠져도 돼?", "조퇴 몇 번 하면 결석이야?", "시험 몇 번 빠지면 F야?", "교수님이 몇 번이나 안 오셨는데 괜찮아?", "결석하면 공결 어떻게 해?", "장학금 얼마나 받아?",
                        "시험 절반 이상 틀렸는데 결석은 없어. 학점 나와?", "학생 절반이 빠졌는데 휴강이야?", "정원 50% 넘게 빠지면 폐강돼?", "과제가 30% 반영인데 빠지면 F야?"):
            with self.subTest(message=message):
                self.assertNotIn("빠진 비율이 아니라", user_text(result, message))
        self.assertNotIn("빠진 비율이 아니라", user_text(self.sent(), "결석 얼마나 하면 에프야?"))
        with patch.object(ai_chat, "is_open_case", return_value=True):  # 출석해야 하는 비율을 적은 조문이 없으면 견준 것이 없다.
            self.assertTrue(ai_chat._leaves_it_open(self.sent(), "늦잠 자서 3분의 2 빠졌는데 F야?"))
        # 외국어로 답할 때는 조문의 분수를 %로 적으므로 풀이도 같게 적는다.
        asked = {**result, "search_words": "결석", "translated": "수업을 얼마나 빠지면 F인가요?\n결석"}
        self.assertIn(note.replace("5분의 3", "60%").replace("5분의 2", "40%"), user_text(asked, "fictional: ?", lang="en"))

    def test_the_rule_does_not_say_whether_it_counts_for_each_child(self):
        self.check(
            ai_chat._ANOTHER_CHILD_NOTE, self.sent(path="제7조(가상 휴학기간)"),
            ("둘째가 태어났는데 육아휴학 또 돼?", "아이가 둘인데 육아휴학 얼마나 돼?", "애 하나 더 낳으면 출산휴학 또 할 수 있어?",
             "쌍둥이인데 육아휴학 두 배로 줘?", "둘째도 육아휴학 줘?", "작은애 낳았는데 휴학 한 번 더 돼?", "아이 둘은 육아휴학 따로 줘?", "아이 둘은 육아휴학 별도야?", "아이 둘은 육아휴학 별개야?", "작은애 낳으면 육휴 새로 줘?", "아이 둘은 육아휴학 각각이야?",
             *(f"쌍둥이인데 육아휴학 {many} 학기{ask}?" for many, ask in (*((many, " 돼") for many in ("두", "세", "네", "다섯", "여섯", "일곱", "여덟", "8")), *(("여덟", ask) for ask in ("까지 돼", "씩 돼", " 되나요", " 가능해", " 할래", " 써도 돼", " 쓸 수 있어", " 쉴 수 있어")))),
             "자녀마다 육아휴학 줘?", "자녀마다 돌봄 휴학을 각각 해도 돼?",
             "아이 둘 육아휴학 합쳐서야?", "아이 둘 육아휴학 통틀어서야?", "아이 둘 육아휴학 총합이야?", "아이 둘 육아휴학 전부 얼마큼이야?", "아이 둘 육아휴학 최대가 얼마큼이야?", "아이 둘은 육아휴학 몇 학기야?", "아이 둘은 육아휴학 한도가 있어?",
             "육아휴학 아이 수만큼이야?", "육아휴학은 아이 한 명당이야?", "육아휴학은 아이 셋마다 있어?", "큰애 때 육아휴학 다 썼는데 작은애는?", "아이 둘이면 육아휴학 얼마 동안이야?", "넷째 낳으면 육아휴학 다시 줘?", "육아휴학은 아이별로 줘?", "첫째 때 남은 육아휴학을 둘째 때 써도 돼?", "첫째 육아휴학을 둘째한테 이어서 써?", "큰애 키우느라 쉬었는데 막내 때문에 또 쉴 수 있어?",
             "큰애 때 육아휴학 다 써 버렸는데 막내는?", "둘째 육휴 또 돼?", "둘째 임신했는데 휴학 또 돼?", "둘째 출산하는데 휴학 또 돼?", "둘째 낳았는데 육아휴학 한 번 더?",
             *(f"작은애 낳으면 육아휴학 {how}?" for how in ("또 되나요", "다시 쉬나요", "또 쉴까요", "또 쓰나요", "더 쓸까요", "다시 써", "또 주나요", "더 줘", "더 받아", "또 낼까요", "또 할 수 있어", "또 가능해", "다시 신청해", "몇 년이야"))),
            (
                "육아휴학 얼마나 돼?", "쌍둥이 형제인데 둘 다 휴학 몇 학기까지 돼?", "둘째 주에 휴학 신청돼?", "동생이 둘인데 휴학 얼마나 돼?",
                "둘째 임신했는데 휴학 신청 언제까지 해?", "아이가 둘인데 육아휴학 서류 뭐야?", "둘째 육아휴학 증빙 뭐 내?", "둘째 출산 증명 필요해?", "둘째 육아휴학은 어디에 내?",
                "둘째 출산했는데 공결 며칠이야?", "둘째 출산하면 출석은?", "둘째 육아휴학 중에 등록금 내?", "둘째 육아휴학하면 장학금은?",
                # 아이마다 따로 세는지를 물은 것이 아니다.
                "둘째도 낳는데 공결 돼?", "둘째도 출산하면 출석 돼?", "둘째도 육아휴학하면 등록금 내?", "둘째도 육아휴학하면 장학금 돼?", "둘째도 낳는데 육아휴학 끝내고 복학돼?", "둘째도 낳으면 육아휴학 비자는?", "육아휴학 신청서에 아이 둘 이름 다 써야 돼?",
                *(f"둘째 낳고 쉬는 중인데 {asked} 최대 얼마야?" for asked in ("재학연한", "재학 연한", "졸업", "재수강", "성적", "전공", "학점", "수강 인원", "수업", "시험", "논문", "교수님")),
            ),
            "둘째를 낳으면 육아휴학을 또 할 수 있나요?",
        )

    def test_graduating_in_august_is_not_the_next_february(self):
        self.check(
            ai_chat._LATE_NOTE, self.sent(path="제7조(가상 후기졸업)"),
            ("8월에 졸업할 수 있어?", "여름에 학점 채우면 언제 졸업해?", "졸업을 가을에 해도 돼?", "2월 졸업이랑 뭐가 달라?", "팔월에 졸업할 수 있어?", "8월에 학위 나와?", "코스모스 졸업이 뭐야?", "후기에 졸업해도 돼?"),
            ("겨울 계절학기로 채우면 2월에 졸업돼?", "졸업 요건이 뭐야?", "졸업 심사가 12월이야?", "8월에 뭐 해?",
             "8월에 본 토익 성적을 졸업할 때 써도 돼?", "8월에 졸업하는데 학위기 대신 받아 줘?", "여름에 고등학교를 졸업하는데 입학돼?", "2월에 졸업하고 8월에 입대하면?", "2월에 졸업 못 하면 등록금 얼마야?", "8월에 졸업한 선배인데 도서관 써도 돼?",
             "여름에 졸업논문 써도 돼?", "8월에 졸업 심사 받아?", "8월에 학술지에 실리면 졸업돼?", "여름에 고교 졸업하는데 입학돼?", "2월에 졸업하고 8월에 입영하면?", "여름에 학회 가면 졸업에 도움 돼?", "동계에 채우면 2월에 졸업해?"),
            "여름 계절학기로 채우면 언제 졸업하나요?",
        )

    TRANSFER = "총장은 매 학기 가상 달빛 전에 전과(아래에서는 “전과”라고 적는다.)를 어떻게 하는지 정하여 공고한다."
    # 전과를 말했지만 이미 전과한 뒤의 일이거나 다른 일을 물은 질문. 학년의 풀이도 때의 풀이도 붙지 않는다.
    ABOUT_ANOTHER = (
        "전과 조건 알려줘", "3학년인데 전과하면 1학년부터 다시 다닐 수 있어?", "3학년인데 전과하면 1학년부터 다닐 수 있어?", "전과해서 몇 학년으로 들어가?", "전과하려는데 몇 학년 과정을 들어?", "전과하려는데 몇 학기 더 다녀?", "전과하면 몇 학년으로 들어가?", "전과하면 몇 학기 더 다녀야 해?", "전과했는데 몇 학년이야?", "전과한 4학년인데 뭐가 돼?",
        "전과하고 한 학기 다니면 돌아갈 수 있어?", "전과되면 1학년도 돼?", "전과 뒤에는 1학년도 돼?", "전과 후에는 언제 돼?", "2학년인데 과를 옮기면 뭐가 가능해?", "과를 바꾸고 나서 2학년도 돼?", "2학년 때 과를 옮겼는데 돼?", "전과 신청해서 과를 옮겼는데 2학년도 돼?",
        "2학년 때 과를 옮긴 사람도 돼?", "2학년 때 과를 바꿨는데 돼?", "2학년 때 과를 바꾼 사람도 돼?",
        *(f"2학년인데 전과 {asked} 돼?" for asked in (
            "필수", "전필", "과목", "수업", "강의", "졸업", "재학연한", "재학 기간", "등록금", "학비", "장학금", "휴학", "복학", "계절", "수강", "교환학생", "인턴", "실습",
            "학점", "성적", "평점", "면접", "심사", "경쟁률", "합격", "떨어지면", "낙방하면", "서류", "어디서", "어떻게", "어떡하면", "방법", "누구한테", "얼마나", "몇 명", "정원", "인원", "다시", "또", "취소", "포기", "결과", "발표", "공고", "공지", "모집",
        )),
        "전과는 2학년 때가 쉬울 수 있어?", "전과는 2학년 때가 쉬워지는 게 돼?", "전과는 2학년 때가 쉬운 거 돼?", "2학년인데 전과하는 게 나을 수 있어?", "2학년인데 전과가 나은 거 돼?", "2학년인데 전과가 나아 돼?", "2학년인데 전과가 유리해 돼?", "2학년인데 전과가 불리해 돼?",
        "전과목 몇 학년부터 들어?", "전과정 몇 학년부터야?", "전과자도 몇 학년부터 돼?", "전과 같이 몇 학년부터 돼?", "전과 달리 몇 학년부터 돼?", "전과 달라진 게 몇 학년부터 돼?", "전과 다르게 몇 학년부터 돼?", "전과 똑같이 몇 학년부터 돼?", "전과 비슷하게 몇 학년부터 돼?", "이전과 몇 학년부터 돼?",
        "석사인데 전과 몇 학년부터 돼?", "복수전공이랑 전과 중에 2학년도 되는 거 있어?", "전과하고 싶어요. 복수전공은 몇 학년부터 돼요?", "전과 말고 휴학은 몇 학기까지 돼?",
        "2학년 전과 이야기야.", "전과 21학년도 돼?", "나 지금 몇 학년인데 전과 그거 뭐야?", "나 지금 몇 학년이고 전과 그거 뭐야?", "전과하는 사람은 몇 학기 동안 배워?", "전과는 몇 학기 안에 끝나?", "전과까지 몇 학기 남았어?", "전과하려는데 몇 학기 걸려?",
    )

    def test_the_year_for_a_transfer_is_not_in_the_rules(self):
        # 모델은 「학년 제한 없이 할 수 있습니다」라고 단정하거나, 학교가 공고하는 때를 신청하는 때로 답했다.
        note = ai_chat._TRANSFER_YEAR_NOTE.format(when="매 학기 가상 달빛 전")
        self.check(
            note, self.sent(self.TRANSFER, "제7조(가상 전과시기)"),
            ("전과는 몇 학년부터 할 수 있어?", "전과는 어느 학년부터 가능해?", "전과는 어떤 학년부터 돼?", "전과하려면 몇 학기 다녀야 돼?", "전과에 학년 제한 있어?", "전과는 학년 상관없어?", "전과는 학년 무관이야?",
             "전과 2학년부터 돼?", "신입생도 전과돼?", "새내기도 전과돼?", "저학년도 전과돼?", "고학년도 전과돼?", "한 학기만 다니고 전과돼?", "두 학기를 다닌 뒤에 전과돼?", "3학기 다녔는데 전과돼?",
             "세 학기 마치고 전과돼?", "네 학기 마친 다음에 전과돼?", "2개 학기를 마쳤는데 전과돼?", "한 학기 마쳐야 전과돼?", "1학기만 끝났는데 전과돼?", "첫 학기 마치고 전과돼?", "한 학기 후에 전과돼?", "한 학기 뒤에 전과돼?", "한 학기 지나면 전과돼?", "한 학기 지난 뒤에 전과돼?", "한 학기가 지났는데 전과돼?", "1년이 지났는데 전과돼?", "두 학기 이수하고 전과돼?",
             "일 년 다니고 전과돼?", "1년만 다닌 학생도 전과돼?", "한 년을 다녔는데 전과돼?", "2년 마치고 전과돼?", "1년을 마친 후 전과돼?", "1년 마쳤는데 전과돼?", "1년 마쳐야 전과돼?", "1년 끝나고 전과돼?",
             "1학년도 전과 가능해?", "내 학년에도 전과 가능해?", "제 학년에도 전과돼요?", "지금 학년에도 전과돼?", "최종 학년도 전과돼?", "막학기인데 전과돼?", "마지막 학년인데 전과돼?", "마지막 학기에도 전과돼?", "마지막 해에도 전과돼?", "졸업반도 전과돼?", "졸업 학년도 전과돼?", "졸업 예정자도 전과돼?", "졸업 전에 전과돼?", "4학년은 전과 제한 있어?", "4학년인데 전과할 수 있어?", "4학년인데 전과할 수 없어?", "2학년인데 전과되나요?", "2학년인데 전과될까?", "2학년인데 전과할까?", "2학년인데 전과 신청해도 괜찮아?", "2학년은 전과 못 해?", "2학년은 전과 못 하나요?",
             "전과하고 싶은데 3학년이면 늦었나요?", "4학년도 전과 신청 받아줘?", "3학년인데 전과하면 안 돼?", "3학년인데 전과하면 안 되나요?", "3학년인데 전과하면 안 될까?", "3학년인데 과를 옮기면 안 돼?", "3학년인데 과를 옮기면 안 되나요?", "3학년인데 과를 옮기면 안 될까?", "3학년인데 과를 바꾸면 안 돼?",
             "2학년입니다. 전과 가능한가요?", "전과하고 싶어요. 몇 학년부터 돼요?", "과를 옮기고 싶은데 몇 학년부터 돼?", "과를 바꾸고 싶은데 몇 학년부터 돼?", "전과는몇학년부터돼?", "전과한다면 몇 학년부터 돼?",
             "1학년 또는 2학년도 전과돼?", "전과는 몇 학년까지 가능해? 학점 많이 따면 못 해?",
             "4학년이라서 전과 못 하나요? 학점만 따면 되나요?", "성적이 낮아요. 4학년도 과를 옮길 수 있어요?", "성적이 낮은데, 4학년도 전과돼?", "성적이 낮아요! 4학년도 과를 옮길 수 있어요?", "경쟁률이 높다는데 전과는 몇 학년부터 돼?"),
            (*self.ABOUT_ANOTHER, "전과 언제 신청해?"),
            "전과를 몇 학년부터 할 수 있나요?",
        )
        # 규정이 바뀌어 학년이나 학기 수가 적히면 「적혀 있지 않다」는 틀린 말이 된다.
        for rule in ("가상 달빛은 전과할 때 2학년부터 한다.", "전과는 2개 학기를 다닌 뒤에 한다.", "전과는 2 학기를 다닌 뒤에 한다."):
            with self.subTest(rule=rule):
                result = self.sent(self.TRANSFER)
                result["citations"].append({**result["citations"][0], "snippet": rule})
                self.assertNotIn("규정에 적혀 있지 않습니다", user_text(result, "전과는 몇 학년부터 할 수 있어?"))
        # 전과를 적지 않은 조문의 학년은 세지 않는다.
        result = self.sent(self.TRANSFER)
        result["citations"].append({**result["citations"][0], "snippet": "가상 별빛은 1학년 말에 정한다."})
        self.assertIn(note, user_text(result, "전과는 몇 학년부터 할 수 있어?"))

    def test_a_department_that_cannot_exchange_students_is_told_so_first(self):
        # 이 학과의 학생에게 공고를 보라고만 답하면 전과가 되는 것처럼 읽힌다. 어느 학과인지와 예외는 함께 가는 조문에서 읽는다.
        rule = "③ 가상학과, IT융합학과(가상 전형), 글로컬융합학부(가상 전담) 및 자율전공학부는 다른 학과(전공)와 상호 전과할 수 없다. <신설 2000.1.1.>"
        into = "④ 제3항에도 불구하고 취업 또는 창업으로 인하여 7년간 휴학 후에도 가상 달빛을 이수하기 곤란한 경우에는, 허가를 받아 IT융합학과로 전과할 수 있다."
        once = "④ 제9조에도 불구하고 자율전공학부로 입학한 학생은 전공 선택 후 1회에 한하여 가상 학과의 전과심사 없이 전과를 허가할 수 있다."
        base = RESULT["citations"][0]
        when = {**base, "article_path": "제5조(가상 전과시기)", "snippet": self.TRANSFER}
        barred = {**base, "article_path": "제7조(가상 신청자격)", "snippet": rule}
        exception = {**base, "article_path": "제7조(가상 신청자격)", "snippet": f"{rule}\n{into}"}
        chosen = {**base, "article_path": "제8조(가상 전과허가)", "snippet": once}
        def sent(message, *citations, **extra):
            return user_text({**RESULT, **extra, "citations": list(citations)}, message, lang="en" if extra else "ko")

        def told(name):
            return f"{name}는 다른 학과와 서로 전과할 수 없다고 적혀 있다(제7조 제3항). 언제, 몇 학년에 전과하는지보다 이것을 먼저 답한다."

        notices = ("전과를 몇 학년에 할 수 있는지", "학교가 전과를 공고하는 때이지")
        for message, name in (
            ("글로컬융합학부 2학년인데 전과 가능해요?", "글로컬융합학부"), ("글로컬인데 전과 언제 신청해?", "글로컬융합학부"), ("IT융합학과는 몇 학년부터 전과할 수 있어요?", "IT융합학과"),
            ("아이티융합인데 전과 언제 신청해?", "IT융합학과"), ("기계공학과인데 IT융합학과로 전과하고 싶어", "IT융합학과"), ("글로컬에서 IT융합학과로 전과돼?", "IT융합학과·글로컬융합학부"),
        ):
            with self.subTest(message=message):
                text = sent(message, when, barred)
                self.assertIn(told(name), text)
                for notice in notices:
                    self.assertNotIn(notice, text)
        self.assertIn(told("글로컬융합학부"), sent("fictional: glocal?", when, barred, search_words="전과", translated="글로컬융합학부인데 전과할 수 있나요?\n전과"))
        # 모델은 학과의 이름을 다르게 옮기기도 한다. 그때는 학생이 쓴 글에서 알아본다.
        for written, name in (("School of Glocal Convergence", "글로컬융합학부"), ("Department of IT Convergence", "IT융합학과"), ("IT融合学科", "IT융합학과"), ("ग्लोकल", "글로컬융합학부")):
            with self.subTest(written=written):
                text = sent(f"fictional: {written}?", when, barred, search_words="전과", translated="융합대학 2학년인데 전과할 수 있나요?\n전과")
                self.assertIn(told(name), text)
                for notice in notices:
                    self.assertNotIn(notice, text)
        with patch.object(ai_chat, "is_open_case", return_value=True):  # 조문이 안 된다고 적었으므로 열어 두지 않는다.
            self.assertFalse(ai_chat._leaves_it_open({**RESULT, "citations": [when, barred]}, "글로컬융합학부인데 전과돼?"))
            self.assertTrue(ai_chat._leaves_it_open({**RESULT, "citations": [when, barred]}, "기계공학과인데 전과돼?"))
        # 예외는 적은 조문이 함께 갈 때만 적고, 취업이나 창업을 말한 학생에게는 예외부터 적는다.
        opened = "취업이나 창업으로 7년 휴학한 뒤에도 원래 학과의 과목을 이수하기 어려운 학생은 총장의 허가를 받아 IT융합학과로 전과할 수 있다(제7조 제4항)."
        self.assertIn(f"{told('IT융합학과')} 예외는 하나다. {opened}", sent("IT융합학과로 전과돼?", when, exception))
        self.assertIn(f"</질문>\n\n{opened} 그 밖에는 IT융합학과와 다른 학과가 서로 전과할 수 없다(제7조 제3항).", sent("창업해서 쉬었는데 IT융합학과로 전과돼?", when, exception))
        self.assertNotIn("예외는 하나다", sent("글로컬융합학부인데 전과돼?", when, exception))
        self.assertNotIn("전공을 골랐는지에 따라", sent("IT융합학과로 전과돼?", when, exception, chosen))  # 자율전공학부의 예외는 그 학부를 말한 학생에게만 적는다.
        # 자율전공학부는 전공을 고른 뒤에 한 번 옮길 수 있다. 그 조문이 없으면 안 된다고만 적게 되므로 붙이지 않는다.
        split = (
            "자율전공학부 학생은 전공을 고르기 전에는 다른 학과와 서로 전과할 수 없다(제7조 제3항). 전공을 고른 뒤에는 한 번만, 전과심사 없이 전과를 허가받을 수 있다(제8조 제4항). "
            "전공을 골랐는지에 따라 나누어 답한다."
        )
        for message in ("자율전공학부 1학년인데 전과 가능한가요?", "자전인데 전과돼?", "자율전공으로 들어와서 전공 골랐는데 전과 한 번 돼?"):
            with self.subTest(message=message):
                self.assertIn(split, sent(message, when, barred, chosen))
                self.assertNotIn("서로 전과할 수 없다", sent(message, when, barred))
        # 그 학부로 옮기려는 학생에게는 전공을 고른 뒤의 예외가 맞지 않는다.
        for message in ("기계공학과에서 자율전공학부로 전과할 수 있어?", "자전으로 전과돼?", "자율전공에 전과하고 싶은데 돼?"):
            for citations in ((when, barred, chosen), (when, barred)):
                with self.subTest(message=message, citations=len(citations)):
                    text = sent(message, *citations)
                    self.assertIn(told("자율전공학부"), text)
                    self.assertNotIn("전공을 골랐는지에 따라", text)
        for message in ("자율전공학부로 입학했는데 전과돼?", "자전으로 들어왔는데 전과돼?", "자율전공에 다니는데 전과돼?", "자율전공에 재학 중인데 전과돼?", "자율전공에 있는데 전과돼?", "자율전공에 소속돼 있는데 전과돼?", "자율전공에서 기계공학과로 전과돼?"):
            with self.subTest(message=message):
                self.assertIn(split, sent(message, when, barred, chosen))
        text = sent("자율전공학부는 전과 언제 신청해?", when, barred, chosen)  # 신청하는 때의 답은 이 학생에게도 쓸모가 있다.
        self.assertIn(split, text)
        self.assertIn(notices[1], text)
        # 그 학과를 말하지 않았거나, 전과를 묻지 않았거나, 적은 조문이 없다.
        for message, citations in (
            ("기계공학과인데 전과돼?", (when, exception, chosen)), ("글로컬융합학부인데 휴학돼?", (when, exception, chosen)), ("자율전공학부인데 휴학돼?", (when, exception, chosen)), ("글로컬융합학부인데 전과돼?", (when, chosen)),
        ):
            with self.subTest(message=message):
                self.assertNotIn("서로 전과할 수 없다", sent(message, *citations))

    def test_a_graduate_student_is_told_that_the_series_is_not_written(self):
        # 조문에 없는 것을 짐작해 그 학과로는 옮길 수 없다고 잘라 말했다.
        for rule in ("① 별빛과정의 학생은 동일 계열 내에서 전공을 바꾼다.", "① 별빛과정의 학생은 동일계열내에서 전공을 바꾼다."):
            self.check(
                ai_chat._SAME_SERIES_NOTE.format(place="제7조 제1항"), self.sent(rule),
                ("석사 2학기인데 별빛공학과로 전과할 수 있나요?", "대학원에서 과 바꿀 수 있어?", "석사과정중인데별빛공학과로전과할수있을까요?"),
                ("석사 2학기인데 휴학 돼요?", "석사 갈 때 전공 바꾸면 안 되나?", "별빛공학과인데 전과돼?"),
                "저는 별빛공학 석사 2학기입니다. 달빛공학과로 옮길 수 있나요?",
            )
        self.assertNotIn("같은 계열인지는", user_text(self.sent("별빛과정의 학생은 동일 계열의 달빛을 본다."), "석사 2학기인데 별빛공학과로 전과할 수 있나요?"))

    def test_a_department_left_out_of_another_major_is_told_so_first(self):
        # 몇 학기를 마쳐야 하는지로 답하라는 풀이만 보내면 할 수 있는 것처럼 답한다.
        base = RESULT["citations"][0]
        able = {**base, "article_path": "제4조(가상 지원자격)", "snippet": "가상 전공은 9학기를 마친 학생이 지원한다."}
        double = {**base, "article_path": "제5조(가상 범위)", "snippet": "복수전공을 이수할 수 있는 학과는 가상의 모든 학과로 한다. 다만, IT융합학과는 제외한다."}
        minor = {**base, "article_path": "제6조(가상 범위)", "snippet": "① 부전공을 이수할 수 있는 학과는 가상의 모든 학과로 한다. 다만, IT융합학과는 제외한다."}
        first = "언제부터인지보다 이것을 먼저 답한다."
        for message, note in (
            ("IT융합학과인데 복수전공 언제부터 돼?", f"IT융합학과 학생은 복수전공을 할 수 없다고 적혀 있다(제5조). {first}"),
            ("아이티융합학과인데 부전공 몇 학년부터 돼?", f"IT융합학과 학생은 부전공을 할 수 없다고 적혀 있다(제6조 제1항). {first}"),
            ("IT융합학과는 복수전공이랑 부전공 언제부터 돼?", f"IT융합학과 학생은 복수전공을 할 수 없다고 적혀 있다(제5조), 부전공을 할 수 없다고 적혀 있다(제6조 제1항). {first}"),
        ):
            with self.subTest(message=message):
                text = user_text({**RESULT, "citations": [able, double, minor]}, message)
                self.assertIn(note, text)
                self.assertNotIn(ai_chat._FROM_WHEN_NOTE, text)
        for message, citations in (
            ("복수전공 언제부터 돼?", [able, double, minor]), ("IT융합학과 말고 다른 과인데 복수전공 언제부터 돼?", [able, double, minor]), ("IT융합학과 아닌데 복수전공 언제부터 돼?", [able, double, minor]),
        ):
            with self.subTest(message=message):
                text = user_text({**RESULT, "citations": citations}, message)
                self.assertNotIn("할 수 없다고 적혀 있다", text)
                self.assertIn(ai_chat._FROM_WHEN_NOTE, text)
        # 모델이 학과의 이름을 다르게 옮겨도 학생이 쓴 글에서 알아본다.
        asked = {"search_words": "복수전공 지원자격", "translated": "아이티 컨버전스학과인데 복수전공은 언제부터 할 수 있나요?\n복수전공 지원자격"}
        for written in ("Department of IT Convergence", "IT融合学科"):
            with self.subTest(written=written):
                text = user_text({**RESULT, **asked, "citations": [able, double, minor]}, f"fictional: {written}?", lang="en")
                self.assertIn(f"IT융합학과 학생은 복수전공을 할 수 없다고 적혀 있다(제5조). {first}", text)
        # 빼는 조문이 함께 가지 않으면 안 된다고 적지 않고, 몇 학기인지로 답하라고도 하지 않는다.
        text = user_text({**RESULT, "citations": [able]}, "IT융합학과인데 복수전공 언제부터 돼?")
        self.assertNotIn("할 수 없다고 적혀 있다", text)
        self.assertNotIn(ai_chat._FROM_WHEN_NOTE, text)

    def test_what_the_rules_never_name_is_not_answered_with_another_number(self):
        unwritten = (
            "에 관한 것은 조문에 적혀 있지 않다. 졸업요건에 그 말이 없다고 해서 필요 없다고 답하지 않고, 조문의 다른 숫자를 그 답처럼 쓰지 않는다. "
            "규정에서 찾지 못했다고 답한다."
        )
        for message, name in (
            ("휴학하면 비자로 얼마나 있을 수 있어요?", "비자"), ("토픽 4급이 없으면 졸업 못 해요?", "토픽"), ("TOPIK 몇 급이 필요해요?", "TOPIK"), ("한국어능력시험 몇 급이 있어야 졸업해요?", "한국어능력시험"), ("휴학하면 비자 취소돼요?", "비자"), ("체류 기간은 얼마나 남아요?", "체류 기간"),
        ):
            with self.subTest(message=message):
                self.assertEqual(user_text(self.sent(), message).count(f"「{name}」{unwritten}"), 1)
                self.assertNotIn(unwritten, user_text(self.sent(f"가상 {name.lower()}은 달빛으로 정한다."), message))  # 조문에 적히면 붙이지 않는다.
        for message in ("비자 때문에 재학증명서가 필요해요", "비자 연장하려는데 어떤 서류를 내야 해요?", "토픽 공부하려고 휴학하면 안 돼요?", "토픽 준비 때문에 휴학돼요?", "비자를 새로 받았어요. 휴학은 어떻게 해요?", "가상 달빛은 몇 급이 필요해요?"):
            with self.subTest(message=message):
                self.assertNotIn(unwritten, user_text(self.sent(), message))
        # 비자는 처지로만 말하고 규정의 일을 물었다. 「외국인인데 비자 만료 전에 휴학 신청 언제까지 해야 돼요?」에 규정에서 찾지 못했다고 답하라고 적어 보냈다.
        for message in (
            "외국인인데 비자 만료 전에 휴학 신청 언제까지 해야 돼요?", "비자 발급이 늦어서 개강 후에 입국했는데 수강신청 언제까지 할 수 있어요?", "비자가 곧 만료되는데 휴학 신청은 언제까지인가요?", "비자가 D-2인데 휴학은 몇 학기까지 할 수 있나요?",
            "비자가 6월에 끊겨요. 등록은 언제까지 해요?", "비자가 만료되니까 졸업을 언제 할 수 있는지 알려 주세요", "비자가 얼마 안 남았거든요. 시험은 언제예요?", "비자는 연장했지만 장학금은 못 받나요?", "체류 기간이 끝나가는데 자퇴는 어떻게 해요?", "비자가 얼마 안 남았어요.\n\n휴학 신청은 언제까지 해요?", "비자 발급이 늦어져 수업을 빠졌을 때 결석으로 처리되는 게 취소되나요?",
            # 비자를 가졌다고만 했다. 「휴학을 몇 학기까지 할 수 있나요?」에 규정에서 찾지 못했다고 답했다.
            *(f"D-2 비자{holds} 학생은 휴학을 몇 학기까지 할 수 있나요?" for holds in ("를 가진", "를 가지고 있는", "를 소지한", " 소지한", "를 보유한", "가 있는", "로 온", "로 다니는", "로 공부하는")),
        ):
            with self.subTest(message=message):
                self.assertNotIn(unwritten, user_text(self.sent(), message))
        for message in (
            "비자가 D-2인데 휴학하면 얼마나 더 있을 수 있어요?", "비자가 만료되는데 휴학하면 출국해야 돼요?", "비자가 얼마 안 남았는데 휴학하면 한국에 머물러도 돼요?", "휴학하려는데 비자 연장돼요?", "비자가 끊기는데 휴학하면 비자 다시 받아야 돼요?",
            "D-2 비자를 가진 학생이 휴학하면 어떻게 되나요?", "D-2 비자를 가진 학생이 자퇴를 하면 어떻게 되나요?", "D-2 비자를 가진 학생이 휴학하면 비자가 취소되나요?", "D-2 비자 소지자가 휴학하면 한국에 얼마나 더 있을 수 있나요?",
            "비자가 만료되는데 어떡해요?", "휴학 신청은 했는데 비자가 어떻게 돼요?", "휴학 신청은 했어요. 비자는 연장돼요?",
        ):
            with self.subTest(message=message):
                self.assertIn(f"「비자」{unwritten}", user_text(self.sent(), message))
        # 대출도 규정에 없다. 등록금을 나누어 내는 법이나 감면으로 답하곤 했다.
        for message in (
            # 등록 기간이나 납부를 미루는 일도 규정에 없다. 등록금을 나누어 내는 항으로 답했다.
            "등록금 대출받으면 등록 기간 연장 가능해?", "등록금 대출받으면 납부 연장돼?", "학자금 대출 연장 가능해?",
            "새내기인데 등록금 대출 받을 수 있어?", "등록금 대출 어떻게 신청해?", "학자금대출 언제부터 돼?", "학비 대출 한도 알려줘", "2학년이에요.\n학자금 대출 되나요?", "학자금 대출 조건이 뭐예요?ㅠㅠ", "3학년인데 학자금 대출 가능해요?", "수업료 대출은 어디서 하나요",
        ):
            with self.subTest(message=message):
                self.assertEqual(user_text(self.sent(), message).count(ai_chat._LOAN_NOTE), 1)
                self.assertNotIn(ai_chat._LOAN_NOTE, user_text(self.sent("가상 대출은 달빛으로 정한다."), message))
        for message in (
            # 장학금이나 등록 기간의 조문으로 답할 일이다. 「학자금 대출 말고 장학금은 어떻게 신청해요?」에 장학금의 조문으로 답하지 말라고 적어 보냈다.
            "학자금 대출 말고 장학금은 어떻게 신청해?", "학자금 대출 외에 신청할 수 있는 장학금은 뭐가 있어?", "학자금 대출 받으면 국장 못 받아?", "학자금 대출 받은 상태에서 장학금도 받을 수 있어?", "학자금 대출 받으면 장학금 못 받아?",
            "등록금 대출받으면 등록 기한 지나도 돼?",
            "학자금 대출 받았는데 장학금도 받을 수 있어?", "학자금 대출 받고 등록금 내도 돼?", "학자금 대출 때문에 등록을 늦게 해도 돼?", "도서관 책 대출 언제까지 돼?", "노트북 대출 돼?", "등록금 언제 내?",
            "학자금 대출 안 되면 등록금 분할납부 돼?", "학자금 대출 못 받으면 등록금 나눠 내도 돼?", "학자금 대출 못 받으면 감면되나요?", "학자금 대출 신청하려면 재학증명서는 어디서 떼?", "휴학하면 학자금 대출 못 받아?", "자퇴하면 학자금 대출 어떻게 돼?",
            "학자금 대출 신청했는데 등록은 언제까지 해?", "학자금 대출 가능한데. 등록은 언제까지야?", "학자금 대출 되는데 등록금은 언제까지 내?", "학자금 대출 받으려고 성적표 떼면 돼?", "학자금 대출 신청했으면 등록은 안 해도 돼?", "학자금 대출 때문에 성적표가 필요한데 어디서 떼?", "학자금 대출 받으려고 하는데 등록은 어떻게 해?", "학자금 대출 받을 건데요. 등록금은 언제까지 내요?", "학자금 대출 돼요?\n그리고 등록은 언제까지예요?", "학자금 대출이 늦게 나오면 어떻게 해?",
            "학자금 대출 못 갚으면 졸업 안 돼?", "학자금 대출 상환은 언제부터 해?", "등록금을 학자금 대출로 냈어요. 환불은 어떻게 돼요?",
        ):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._LOAN_NOTE, user_text(self.sent(), message))
        for lines, goes in (("등록금으로 학생 대출을 받을 수 있나요?\n등록금 납부", 1), ("등록금은 언제 내나요?\n학자금 대출 신청", 0)):  # 옮긴 질문은 첫 줄로 가린다.
            with self.subTest(lines=lines):
                self.assertEqual(user_text({**self.sent(), "search_words": "등록금", "translated": lines}, "fictional: loan?", lang="en").count(ai_chat._LOAN_NOTE), goes)
        asked = {**self.sent(), "search_words": "졸업요건", "translated": "졸업하려면 토픽 몇 급이 필요한가요?\n졸업요건"}
        self.assertIn(f"「토픽」{unwritten}", user_text(asked, "虚构：topik几级？", lang="zh"))

    def test_the_price_of_a_certificate_is_not_in_the_rules(self):
        self.check(
            "증명서의 수수료는 조문에 이름이 적힌 다른 규칙을 따른다.", self.sent("가상 증명서의 수수료는 달빛 규칙을 따른다.", "제7조(가상 수수료)"),
            ("성적증명서 한 장에 얼마야?", "재학증명서 무료야?", "졸업증명서 뽑는 데 돈 들어?", "증명서 발급 비용이 궁금해", "증명서 수수료 어떻게 돼?", "영문 증명서는 얼마예요?"),
            ("증명서 발급 얼마나 걸려?", "졸업하고 얼마 뒤에 증명서 나와?", "졸업하고 얼마나 지나야 증명서 떼?", "휴학하면 재학증명서 얼마 동안 못 떼?", "성적증명서에 평점 얼마로 나와?", "성적이 얼마나 좋아야 증명서 줘?", "증명서 냈는데 돈 돌려받아?", "증명서 어디서 떼?", "수강신청 얼마나 남았어?"),
            "성적증명서는 한 장에 얼마인가요?",
        )
        # 금액이 적힌 조문이 함께 가면 붙이지 않는다.
        self.assertNotIn("이름이 적힌 다른 규칙", user_text(self.sent("가상 증명서의 수수료는 한 통에 700원이다.", "제7조(가상 수수료)"), "증명서 한 통에 얼마야?"))

    def test_how_long_one_may_attend_is_not_a_time_limit_for_coming_back(self):
        self.check(
            "재입학하는 기한이 아니다.", self.sent("가상 달빛은 별빛의 두 배로 한다.", "제7조(재학연한)"),
            ("자퇴했다가 재입학하려면 몇 년 안에 와야 돼?", "재입학은 언제까지 할 수 있어?", "제적되고 3년 지났는데 재입학돼?", "자퇴하고 몇 년 이내에 다시 들어와야 해?"),
            ("재입학하면 몇 년까지 다닐 수 있어?", "재입학 어떻게 신청해?", "학교 최대 몇 년까지 다녀?", "휴학은 몇 학기 안에 돌아와야 해?"),
            "자퇴한 뒤 몇 년 안에 재입학해야 하나요?",
        )

    def test_the_rule_for_the_bachelors_thesis_is_not_sent_for_a_graduate_one(self):
        # 그 조를 쓰지 말라고 풀이로 적어도 박사과정 학생에게 학부의 기한을 답했다. 그래서 보내지 않는다.
        base, rule, unwritten = RESULT["citations"][0], "가상 논문은 달이 두 번 뜨기 전에 낸다.", "학위논문을 언제까지 내야 하는지는 조문에 적혀 있지 않다."
        thesis = {**base, "article_path": "제7조(졸업논문)", "snippet": rule}
        both = {**RESULT, "citations": [thesis, {**base, "article_path": "제8조(가상 학위)", "snippet": "가상 학위는 달빛으로 정한다."}]}
        for message, asks_when in (
            ("박사 수료는 했는데 학위논문은 몇 년 안에 내야 해?", True), ("석사 논문 언제까지 내?", True), ("대학원 졸업논문 기한 있어?", True), ("논문 기한이 석사도 같아?", True),
            ("석사 졸업하려면 논문 꼭 써야 돼?", False), ("석사 수료하고 논문만 남았는데 등록해야 해?", False),
        ):
            with self.subTest(message=message):
                text = user_text(both, message)
                self.assertNotIn(rule, text)
                self.assertIn("가상 학위는 달빛으로 정한다.", text)
                self.assertEqual(unwritten in text, asks_when)
        for message in (
            # 대학원은 앞으로의 계획이거나 다른 사람의 일이다. 「대학원 진학할 건데 학부 졸업논문 꼭 써야 해요?」에 졸업논문의 조를 모두 빼고 보냈다.
            "대학원 진학할 건데 학부 졸업논문 꼭 써야 해?", "대학원 갈 건데 졸업논문 대신 시험 봐도 돼?", "대학원 붙었는데 졸업논문 언제까지 내?", "석사 진학 예정인데 졸업논문 언제까지 내?", "졸업논문 지도교수님이 대학원 오라고 하시는데 언제까지 내?",
            "대학원 연구실에 들어가고 싶은데 졸업논문 언제까지 내?", "대학원 면접 준비하는데 논문 언제까지 내?", "석사 과정 지원하려는데 논문 언제까지 내?", "학부생인데 대학원 논문처럼 언제까지 내?",
        ):
            with self.subTest(message=message):
                text = user_text(both, message)
                self.assertIn(rule, text)
                self.assertNotIn(unwritten, text)
        for message in ("대학원생인데 졸업논문 언제까지 내?", "석사 2년차인데 졸업논문 언제까지 내?", "석사 졸업논문 준비는 언제까지 해?", "대학원 입학하면 학위논문 언제까지 내?", "박사 수료하고 논문 준비 중인데 몇 년 안에 내?", "학부 때 논문 안 썼는데 석사 논문은 언제까지 내?"):
            with self.subTest(message=message):
                text = user_text(both, message)
                self.assertNotIn(rule, text)
                self.assertIn(unwritten, text)
        for message in ("졸업논문 언제까지 내?", "학석사 연계인데 졸업논문 안 써도 돼?", "학·석사 연계인데 졸업논문 안 써도 돼?", "석사 휴학 몇 학기까지 돼?"):
            with self.subTest(message=message):
                text = user_text(both, message)
                self.assertIn(rule, text)
                self.assertNotIn(unwritten, text)
        # 학사과정의 졸업논문은 규정에서 한 장이다. 제목에 졸업논문이 없어도 그 장의 조는 보내지 않는다.
        for section in ("제9장 제1절 졸업논문", "제9장 제2절 졸업전공시험"):
            chapter = {**both, "citations": [{**thesis, "article_path": "제7조(가상 대체)", "section": section}, both["citations"][1]]}
            for message, goes in (("석사인데 논문 대신 시험으로 졸업돼?", False), ("논문 대신 시험으로 졸업돼?", True), ("학석사 연계인데 논문 대신 시험으로 졸업돼?", True)):
                with self.subTest(section=section, message=message):
                    self.assertIs(rule in user_text(chapter, message), goes)
        for lang in ("en", "zh", "hi"):
            with self.subTest(lang=lang):
                asked = {"search_words": "가상 달빛", "translated": "박사과정을 수료했는데 학위논문은 언제까지 내야 하나요?\n가상 달빛"}
                self.assertNotIn(rule, user_text({**both, **asked}, "fictional: ?", lang=lang))
                self.assertIn(unwritten, user_text({**both, **asked}, "fictional: ?", lang=lang))
                # 찾은 것이 그 조뿐이면 보낼 조문이 없어지므로 그대로 둔다.
                self.assertIn(rule, user_text({**RESULT, **asked, "citations": [thesis]}, "fictional: ?", lang=lang))

    def test_the_most_a_professor_may_cancel_does_not_say_when_to_make_up_a_class(self):
        # 한 조에 보강의 계획을 내라는 항과 휴강의 한도를 적은 항이 나란해서, 한도를 넘지 않으면 보강하지 않아도 된다고 답했다.
        plan, limit = "① 가상 달빛에는 휴강 및 보강 계획을 별빛에 적어 승인을 받아야 한다.", "② 가상 사정으로 하는 휴강은 과목별 수업시간의 {}을 초과할 수 없다."
        for written, share in (("¼", "4분의 1"), ("7분의 2", "7분의 2")):
            result = self.sent(f"{plan}\n{limit.format(written)}", "제9조(가상 휴강)")
            note = (
                "교수의 사정으로 휴강하면 얼마를 휴강하든 휴강과 보강의 계획을 미리 내서 총장의 승인을 받아야 한다(제9조 제1항). 이것을 먼저 답한다. "
                f"수업 시간의 {share}은 휴강할 수 있는 한도이지 보강하지 않아도 되는 한도가 아니다(제9조 제2항).\n\n"
            )
            for message in (
                "교수님이 수업을 두 번 빠지셨는데 보강 안 해줘도 돼?", "휴강하면 보강해?", "수업이 취소되면 보강 안 해?", "강사님이 아파서 쉬었는데 보강 있나요?", "결강한 수업도 보강해?", "선생님이 눈 수술 때문에 휴강하셨는데 보강해?",
            ):
                with self.subTest(written=written, message=message):
                    self.assertIn(note, user_text(result, message))
            self.assertIn("보강하지 않아도 되는 한도가 아니다", user_text({**result, "search_words": "보강", "translated": "교수님이 휴강했는데 보강하나요?\n보강"}, "fictional: cancelled?", lang="en"))
        for message in (
            "대체공휴일이라 휴강인데 보강해?", "눈이 와서 휴강하면 보강해?", "비 때문에 휴강했는데 보강해?", "태풍으로 휴강하면 보강해?", "축제라 휴강인데 보강해?",  # 교수의 사정이 아니다.
            "교수님이 보강 언제 하신대?", "교수님이 보강하시는데 안 가면 결석이야?", "휴강한 수업 보강 날짜가 겹쳐요", "교수님은 몇 번까지 휴강하고 보강 안 해도 돼?", "휴강은 얼마나 할 수 있고 보강은?", "휴강 너무 많이 하시는데 괜찮아?", "수업 쉬면 보강해?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("보강하지 않아도 되는 한도", user_text(result, message))
        for snippet in (plan, limit.format("¼")):  # 두 항이 모두 함께 갈 때만이다.
            with self.subTest(snippet=snippet):
                self.assertNotIn("보강하지 않아도 되는 한도", user_text(self.sent(snippet), "휴강하면 보강해?"))

    def test_tuition_paid_before_a_leave_is_not_in_the_rules(self):
        self.check(
            "조문은 휴학하기 전에 등록금을 내지 않은 학생의 일만 적었다.", self.sent("가상 복학생 중 휴학 전 등록금 미납자는 달빛까지 낸다."),
            ("등록금 내고 휴학하면 복학할 때 또 내야 해?", "이미 등록금 냈는데 휴학하고 복학하면 그대로 넘어가?", "휴학 전에 낸 등록금 낸 걸로 복학할 때 안 내도 돼?", "학비 다 냈는데 휴학했어요. 복학하면 다시 내요?",
             "등록금 다 내고 3주 다니다 쉬게 됐는데 내년에 돌아올 때 또 내야 돼?", "돈 다 내놓고 군대 갔다 왔더니 등록금이 올랐어요. 복학할 때 오른 만큼 더 뱉어내요?", "등록금 내고 입대했는데 복학할 때 그 등록금 유효해?", "등록금 냈는데 휴학했어. 복학하면 인상된 만큼 더 내?"),
            ("등록금 안 내고 휴학했는데 복학할 때 또 내?", "등록금 냈는데 휴학하면 돌려받아?", "휴학하면 낸 등록금 환불돼?", "등록금 내고 휴학하면 장학금 그대로야? 복학하면?", "복학하면 등록금 얼마 내?", "휴학 때 계절 들어서 학점 다 채웠는데 복학하면 등록금 또 내?",
             "등록금 냈는데 군대 갔다가 복학했어. 수강신청 다시 해?", "등록금 냈는데 군대 가면 어떻게 돼?", "돈 다 냈는데 군대 갔다가 복학하면 밥값 또 내?"),
            "등록금을 내고 휴학했는데 복학할 때 다시 내야 하나요?",
        )

    def test_an_answer_that_repeats_the_missing_year_keeps_it(self):
        # 지침을 베낀 문장은 지우지만, 규정에 학년이 없다는 문장은 그대로 옮겨 적어도 맞는 답이다. 외국어 답에 섞인 한국어 문장은 지운다.
        result = {**self.sent(self.TRANSFER), "search_words": "전과시기", "translated": "전과는 몇 학년부터 할 수 있나요?\n전과시기"}
        year, how = ai_chat._TRANSFER_YEAR_NOTE.format(when="매 학기 가상 달빛 전").split(". ")
        for lang, question, written, shown in (
            ("ko", "전과는 몇 학년부터 할 수 있어?", f"{year}. 가상 공고를 봅니다. {how}", f"{year}. 가상 공고를 봅니다."),
            ("en", "fictional: ?", f"According to Article 7 (제7조), see the notice. {year}.", "According to Article 7 (제7조), see the notice."),
        ):
            with self.subTest(lang=lang):
                self.assertIn(f"{year}. {how}", user_text(result, question, lang=lang))
                chat = ai_chat.AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=written))]))

                async def collect():
                    return [event async for event in chat.events(result, question, "fast", lang=lang)]

                self.assertEqual(answer_text(run_without_sockets(collect())), shown)

    def test_a_refusal_about_the_missing_year_becomes_the_answer(self):
        # 모델이 「…근거를 찾지 못했어요」라고 끝맺으면 답 전체가 가려졌다. 이 질문에는 규정에 없다는 것이 곧 답이다.
        told = "전과를 몇 학년에 할 수 있는지, 몇 학기를 마쳐야 하는지는 규정에 적혀 있지 않습니다. 제7조의2에 따르면 학교가 매 학기 가상 달빛 전에 전과를 공고하므로, 그 공고에서 확인해야 합니다."
        refusal, year = "규정 문서에서 근거를 찾지 못했어요.", "전과는 몇 학년부터 할 수 있어?"
        for lang, question, written, shown in (
            ("ko", year, refusal, told),
            ("ko", year, f"제7조에 따르면 가상 별빛은 {refusal} 가상 공고를 봅니다.", told),
            ("ko", year, f"제7조에 따르면 가상 달빛 전에 공고합니다. 가상 별빛은 {refusal}", told),
            ("ko", "4학년인데 전과할 수 있어?", "4학년이 되는지는 조문에 적혀 있지 않습니다.", told),  # 적혀 있지 않다는 말뿐인 답도 가려졌다.
            ("ko", year, ai_chat._TRANSFER_YEAR_NOTE.format(when="매 학기 가상 달빛 전"), told),  # 지침을 통째로 베끼면 첫 문장만 남는다.
            ("ko", year, "제7조에 따르면 가상 공고를 봅니다.", "제7조에 따르면 가상 공고를 봅니다."),
            ("ko", "전과 언제 신청해?", refusal, ai_chat.refusal_text()),
            ("ko", "전과 조건 알려줘", refusal, ai_chat.refusal_text()),
            ("en", year, ai_chat.FOREIGN_REFUSALS["en"], ai_chat.refusal_text("en")),  # 영어 화면에서 한국어로 물어도 한국어 글을 넣지 않는다.
        ):
            with self.subTest(lang=lang, question=question, written=written):
                result = self.sent(self.TRANSFER + " 부득이한 사유가 있으면 총장이 따로 정한다.", "제3장 가상 > 제7조의2(가상 전과시기)")
                if lang == "en":
                    result.update(search_words="전과시기", translated="전과는 몇 학년부터 할 수 있나요?\n전과시기")
                chat = ai_chat.AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=written))]))

                async def collect():
                    return [event async for event in chat.events(result, question, "fast", lang=lang)]

                events = run_without_sockets(collect())
                self.assertEqual(answer_text(events), shown)
                self.assertEqual(events[-1][1].get("answered", True), shown != ai_chat.refusal_text(lang))

    def test_the_time_of_the_notice_is_not_the_time_to_apply(self):
        self.check(
            ai_chat._TRANSFER_WHEN_NOTE.format(when="매 학기 가상 달빛 전"), self.sent(self.TRANSFER, "제7조(가상 전과시기)"),
            ("전과 언제 신청해?", "전과 서류 언제까지 내?", "성적이 낮은데 전과하면 불리해? 전과는 언제 해?", "성적이 낮은데, 전과 언제 신청해?", *(f"전과하면 졸업이 늦어져? {word} 언제야?" for word in ("신청은", "지원은", "접수는", "기간은", "시기는", "날짜는", "그럼 신청은", "그러면 신청은", "근데 신청은", "그런데 신청은", "혹시 신청은")),
             "전과하면 졸업이 늦어져? 언제 신청해?", "아무 때나 전과돼?", "전과 시기가 있어?", "전과 신청 기간 알려줘", "전과 기간이 어떻게 되나요?", "전과 기간은 어떻게 돼?", "전과 신청 기간 어떻게 돼?", "전과 시기가 어떻게 돼?", "전과 시기는 어떻게 돼?", "전과 신청 날짜 알려줘", "전과 신청 며칠까지야?", "전과는 몇 월에 해?", "과 바꾸는 거 언제 신청해?"),
            (*self.ABOUT_ANOTHER, "전과는 몇 학년부터 할 수 있어?", "2학년인데 언제 전과할 수 있어?", "언제 신청해?", "전과하면 졸업이 늦어져? 달빛 신청은 언제야?", "전과하면 졸업이 늦어져? 신청은 어디서 언제 해?"),
            "전과는 언제 신청할 수 있나요?",
        )
        # 학년이 적힌 조문이 함께 가도, 때를 물은 답은 그대로다.
        result = self.sent(self.TRANSFER)
        result["citations"].append({**result["citations"][0], "snippet": "가상 달빛은 전과할 때 2학년부터 한다."})
        self.assertIn("학교가 전과를 공고하는 때이지", user_text(result, "전과 언제 신청해?"))
        # 공고하는 때를 적은 조문이 없으면 그 때를 지어내지 않는다.
        for rule in ("전과는 매 학기 가상 달빛 전에 한다.", "총장은 매 학기 가상 달빛 전에 별빛을 공고한다.", "총장은 전과의 시행을 공고한다."):
            with self.subTest(rule=rule):
                self.assertNotIn("학교가 전과를 공고하는 때이지", user_text(self.sent(rule), "전과 언제 신청해?"))

    def test_credits_for_work_have_a_name_in_the_rules(self):
        self.check(
            ai_chat._WORK_CREDIT_NOTE, self.sent(path="제7조(가상 현장실습)"),
            ("회사에서 일하면서 학점 받을 수 있어?", "방학에 회사 가서 일 배우고 학점도 받을 수 있어?", "인턴 하면 학점 줘?"),
            ("현장실습 신청 어떻게 해?", "학점 몇 점 받아야 해?", "회사에서 7년 일하다 입학했는데 학점 인정돼?", "해외 인턴 하면 학점 줘?", "회사에서 일하는데 계절학기 몇 학점까지 돼?"),
            "회사에서 일하면서 학점을 받을 수 있나요?",
        )

    def test_moving_up_a_year_asks_for_the_year_before(self):
        # 조문은 학년을 마치는 학점만 적는다. 모자라면 다음 학년이 되지 못하는지는 적지 않았다.
        note = (
            "{0}학년이 되기 전에 마치는 학년은 제{1}학년이고, 그 수료학점으로 답한다. 제{0}학년의 수료학점은 {0}학년을 마칠 때의 학점이다. "
            "조문은 학년을 마치는 학점만 적었다. 그 학점이 모자라면 {0}학년이 될 수 없다고 적지 않는다."
        )
        self.check(
            note.format(3, 2), self.sent(path="제7조(가상 학년 수료)"),
            ("3학년 올라가려면 몇 학점 필요해?", "3학년으로 올라가려고 하는데 학점 얼마나 따야 해?", "3학년으로 진급하려면 몇 학점이야?", "3학년에 승급하려면 몇 학점이야?", "3학년이 되려면 몇 학점이야?", "3 학년 되려는데 몇 학점이야?", "3학년 올라갈 수 있는 학점이 얼마야?", "3학년 되는 데 몇 학점 필요해?",
             "3학년 진급 학점 얼마야?", "3학년 승급 학점 얼마야?", "3학년 진급 조건이 몇 학점이야?", "3학년 진급 기준 몇 학점이야?",
             *(f"학점 얼마나 {how}?" for how in ("따야 3학년 돼", "따야 3학년이 되나요", "따면 3학년 올라가", "따면 3학년으로 진급해", "따면 3학년에 승급해", "따면 3학년 될까", "이수해야 3학년 됨"))),
            ("3학년 마치려면 몇 학점 필요해?", "3학년인데 몇 학점 들어야 해?", "내년에 3학년 되는데 몇 학점까지 들어?", "학점 안 보고 3학년도 되나요?", "1학년 되려면 몇 학점이야?", "3학년 되려면 전공학점 몇 학점 필요해?", "3학년 되려면 교양 학점 몇 학점이야?", "3학년 되려면 전필 몇 학점이야?", "3학년 올라가려면 뭐 해야 해?", "3학년 올라가려면 몇 학점이야? 졸업은?", "6학년 되려면 몇 학점이야?",
             # 한 학기에 몇 학점까지 신청할 수 있는지를 물었다.
             "복학하면 3학년 되는데 몇 학점까지 들을 수 있어?", "이번에 복학하면 3학년 되는데 몇 학점 신청돼요?", "내년이면 3학년 되는데 최대 몇 학점 가능해요?", "3학년 되려는데 이번 학기 몇 학점이야?", "방학이 지나면 3학년 되는데 학점은 얼마나 들어?",
             "학점 몇 점까지 들어야 3학년 돼? 한도는?"),
            "3학년이 되려면 몇 학점이 필요한가요?",
        )
        self.assertIn(note.format(4, 3), user_text(self.sent(path="제7조(가상 학년 수료)"), "4학년 되려면 몇 학점이야?"))

    def test_the_credits_for_each_year_are_read_from_the_table(self):
        # 표의 칸이 한 줄에 하나씩 놓여 있어서, 모델은 풀이를 받고도 다른 학년의 칸을 적었다. 값은 표에서 읽으므로 규정이 바뀌면 따라 바뀐다.
        head = "가상 표\n졸업학점\n학년별 수료학점\n제1학년\n제2학년\n제3학년\n제4학년\n"
        table = f"{head}70\n11\n22\n33\n-\n80\n12\n24\n36\n48\n90\n13\n24\n39\n52\n"
        for snippet, message, values in (
            (f"{table}2. 가상 별빛", "2학년 되려면 몇 학점이야?", "졸업학점이 70학점이면 11학점, 80학점이면 12학점, 90학점이면 13학점이다. "),
            (f"{table}2. 가상 별빛", "3학년 되려면 몇 학점이야?", "졸업학점이 70학점이면 22학점, 80·90학점이면 24학점이다. "),  # 값이 같으면 묶는다.
            (table.rstrip(), "4학년 되려면 몇 학점이야?", "졸업학점이 80학점이면 36학점, 90학점이면 39학점이다. "),  # 그 학년이 없는 학과는 뺀다.
            (table.replace("70\n", "170\n"), "2학년 되려면 몇 학점이야?", "졸업학점이 170학점이면 11학점, 80학점이면 12학점, 90학점이면 13학점이다. "),
            # 표에 없는 학년이거나, 칸의 수가 맞지 않거나, 표가 없으면 값을 적지 않는다.
            (table, "5학년 되려면 몇 학점이야?", ""), (f"{head}70\n11\n22\n33\n80\n12\n24\n36\n48\n", "3학년 되려면 몇 학점이야?", ""), (f"{head}가상 별빛", "3학년 되려면 몇 학점이야?", ""),
            (f"{head}80\n12\n24\n36\n-\n", "4학년 되려면 몇 학점이야?", ""),
        ):
            year = int(message[0])
            with self.subTest(message=message, values=values):
                note = f"</질문>\n\n{year}학년이 되기 전에 마치는 학년은 제{year - 1}학년이고, 그 수료학점으로 답한다. {values}제{year}학년의 수료학점은 {year}학년을 마칠 때의 학점이다. 조문은"
                result = self.sent(snippet, path="제7조(가상 학년 수료)")
                self.assertIn(note, user_text({**result, "citations": [*self.sent()["citations"], *result["citations"]]}, message))

    def test_a_student_who_names_the_total_for_graduation_gets_that_row(self):
        # 졸업학점을 처지로만 말했는데 「졸업」이 있다고 풀이를 떼면, 3학년이 되는 학점으로 3학년을 마치는 학점을 답했다(2027-01-01 실제 모델).
        table = "가상 표\n졸업학점\n학년별 수료학점\n제1학년\n제2학년\n제3학년\n제4학년\n110\n11\n22\n33\n-\n120\n12\n24\n36\n48\n130\n13\n26\n39\n52\n"
        result = self.sent(table.rstrip(), path="제7조(가상 학년 수료)")
        for message, year, value in (
            ("3학년 되려면 학점 얼마나 모아야 해? 우리 과는 130 채워야 졸업이래", 3, "졸업학점이 130학점이면 26학점이다. "),
            ("11학점밖에 못 땄어요. 졸업이 120학점인 과인데 2학년 못 되는 건가요?", 2, "졸업학점이 120학점이면 12학점이고, 질문한 11학점은 그보다 적다. "),
            ("졸업이 130학점인 과인데 15학점 듣고 12학점 또 들었어요. 3학년 되려면 몇 학점이야?", 3, "졸업학점이 130학점이면 26학점이다. "),  # 딴 학점이 둘이면 견주지 않는다.
            ("졸업이 130학점인 과인데 지금까지 26학점이에요. 3학년 못 올라가나요?", 3, "졸업학점이 130학점이면 26학점이고, 질문한 26학점은 그보다 적지 않다. "),
            ("26학점 땄는데 3학년 못 되나요?", 3, "졸업학점이 110학점이면 22학점, 120학점이면 24학점, 130학점이면 26학점이다. "),  # 견줄 학점이 셋이면 견주지 않는다.
            ("졸업학점이 110인 과인데 3학년 되려면 몇 학점이야?", 3, "졸업학점이 110학점이면 22학점이다. "),
            ("120학점 졸업인데 4학년 못 올라가는 학점이 몇 학점이야?", 4, "졸업학점이 120학점이면 36학점이다. "),
            ("졸업 140학점인 과인데 3학년 되려면 몇 학점이야?", 3, "졸업학점이 110학점이면 22학점, 120학점이면 24학점, 130학점이면 26학점이다. "),  # 표에 없으면 모두 적는다.
        ):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertIn(f"</질문>\n\n{year}학년이 되기 전에 마치는 학년은 제{year - 1}학년이고, 그 수료학점으로 답한다. {value}제{year}학년의", sent)
                # 학점을 대고 물었으면, 모자란 학생이 그 학년이 될 수 있는지는 적지 않았다는 말까지 답에 적게 한다.
                self.assertIs("될 수 있는지는 적지 않았다. 이것도 답에 적는다.\n\n" in sent, "땄" in message or "지금까지" in message)
        for message in (
            "3학년 되려면 몇 학점이야? 졸업하려면 120학점 맞아? 졸업은 언제 해?", "3학년 되려면 몇 학점이고 졸업은 몇 학점이야?", "120학점 들었는데 졸업돼?", "졸업까지 15학점 남았는데 4학년 되려면 몇 학점이야?", "졸업이 120학점인데 3학년 때 몇 학점 들어?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("되기 전에 마치는 학년", user_text(result, message))

    def test_tuition_already_paid_is_read_from_the_students_own_words(self):
        # 옮긴 글은 「등록금 환불」이나 「복학할 때 등록금」으로 줄어, 이미 냈다는 말이 사라진다.
        result = {**self.sent("가상 2. 휴학 전 등록금 미납자는 가상으로 낸다.", path="제7조(가상 등록금)"), "search_words": "휴학 등록금 환불", "translated": "휴학 중 등록금 환불은 어떻게 하나요?\n휴학 등록금 환불"}
        for lang, message in (
            ("zh", "这学期学费已经交了，可家里出事得休学。等我以后回来，这笔钱还算数吗？"), ("zh", "我已经交了学费，但是要休学，复学的时候还要再交吗？"), ("en", "I already paid my tuition but I need to take a leave. Do I pay again when I come back?"),
            ("en", "My tuition fee is paid. If I take a semester off, is it still good when I return?"), ("hi", "मैंने फ़ीस भर दी है लेकिन छुट्टी लेनी है। लौटने पर फिर से देनी होगी?"),
        ):
            with self.subTest(message=message):
                sent = user_text(result, message, lang=lang)
                self.assertIn("이미 낸 등록금을 복학할 때 쓸 수 있는지는 적혀 있지 않다. 다시 내야 한다거나 안 내도 된다고 단정하지 않는다.", sent)
                self.assertNotIn("그 조 번호와 함께 답한다", sent)
        # 한국어로 물으면 조 번호와 함께 답하라고 적는다. 적지 않으면 확인할 수 없다고만 답하곤 했다.
        self.assertIn(
            "다시 내야 한다거나 안 내도 된다고 단정하지 않고, 적혀 있지 않다는 것을 그 조 번호와 함께 답한다.",
            user_text(self.sent("가상 2. 휴학 전 등록금 미납자는 가상으로 낸다.", path="제7조(가상 등록금)"), "가상 등록금을 낸 뒤에 휴학하면 돌아올 때 또 내야 하나요?"),
        )
        for lang, message in (
            ("zh", "学费已经交了，休学的话可以退吗？等我回来再交可以吗？"), ("zh", "我要休学，复学的时候学费多少？"), ("en", "I paid my tuition. Can I get a refund if I take a leave and come back later?"), ("en", "I paid my tuition. Where is the library?"),
            ("en", "Do I pay tuition when I come back from leave?"), ("hi", "फ़ीस कब भरनी है?"),
        ):
            with self.subTest(message=message):
                self.assertNotIn("이미 낸 등록금을 복학할 때", user_text(result, message, lang=lang))

    def test_work_abroad_is_not_called_the_field_practice(self):
        # 외국 회사에서 한 인턴을 「현장실습」이라고 풀이하면 해외인턴십의 조를 받고도 현장실습의 조로 답했다.
        result = self.sent(path="제7조(가상 현장실습)")
        asked = "오사카 회사에서 여름 인턴을 하는 학생이 학점으로 인정받을 수 있나요?\n인턴십 학점 인정"
        self.assertNotIn(ai_chat._WORK_CREDIT_NOTE, user_text({**result, "search_words": "인턴십 학점 인정", "translated": asked}, "fictional: Osaka?", lang="en"))
        self.assertIn(ai_chat._WORK_CREDIT_NOTE, user_text({**result, "search_words": "인턴십 학점 인정", "translated": asked.replace("오사카 ", "")}, "fictional: here?", lang="en"))

    def test_the_table_of_years_is_sent_as_sentences(self):
        # 칸이 한 줄에 하나씩이라, 맞는 학점을 풀이로 받고도 윗줄의 학점을 답했다(2027-01-01 실제 모델, 세 번 모두).
        table = "가상 표 앞\n제1학년\n제2학년\n제3학년\n110\n11\n22\n-\n120\n12\n24\n36"
        rows = ("졸업학점이 110학점인 전공: 제1학년 11학점, 제2학년 22학점\n", "졸업학점이 120학점인 전공: 제1학년 12학점, 제2학년 24학점, 제3학년 36학점\n")
        result = self.sent(table, path="제7조(가상 학년 수료)")
        both, one, other = (user_text(result, message) for message in ("3학년 되려면 몇 학점이야?", "졸업이 120학점인 과인데 3학년 되려면 몇 학점이야?", "3학년 학점은 몇 학점이야?"))
        self.assertIn("가상 표 앞\n" + "".join(rows), both)
        self.assertIn("가상 표 앞\n" + rows[1], one)
        self.assertNotIn(rows[0], one)
        self.assertIn(table, other)  # 다른 것을 물으면 원문 그대로 보낸다.
        for sent in (both, one):
            self.assertNotIn("제1학년\n", sent)
        broken = self.sent(table + "\n48", path="제7조(가상 학년 수료)")  # 칸이 모자라거나 남으면 풀지 않는다.
        self.assertIn(table + "\n48", user_text(broken, "3학년 되려면 몇 학점이야?"))

    def test_only_the_students_own_wedding_is_written_as_a_reason(self):
        self.check(
            ai_chat._FAMILY_WEDDING_NOTE, self.sent("본인이 결혼하는 경우 달빛 출석으로 한다. 총장이 부득이하다고 본 일도 같다."),
            ("누나 결혼식 때문에 빠지는데 공결 돼?", "형 결혼식인데 공결 되나요?", "사촌 형 결혼식이라 수업 빠져야 하는데 어떻게 해?", "친한 친구가 이번 주 토요일에 결혼해서 빠지면 공결이야?",
             "여동생이 이번 토요일에 달빛마을에서 식을 올리는데 공결 돼?", "오빠 장가가는 날 빠지면 공결이야?", "언니 시집가는 날 빠지면 공결이야?", "동기 결혼식 때문에 빠져도 돼?", "조카 결혼식 때문에 빠져도 돼?", "동창 결혼식 때문에 빠져도 돼?", "룸메 결혼식 때문에 빠져도 돼?", "제가 누나 결혼식에 가야 하는데 공결 돼?",
             *(f"누나 결혼식 때문에 {asked}?" for asked in ("결석이면", "출석은", "하루 빠지면", "빠질 건데", "빠졌는데", "빠진 날은", "빠져도 돼", "수업은", "강의는", "시험은", "못 가는데", "못 갔는데", "못 간 날은", "못 갈 것 같아", "못 나가면", "안 가면", "하루 쉬면", "하루 쉴까", "휴가 돼", "며칠 돼", "어떡해", "어떻게 해"))),
            ("제 결혼식이라 수업 빠지는데 공결 돼요?", "내 결혼식에 누나가 오는데 공결 돼?", *(f"부모님이 잡은 {whose} 결혼식 날짜가 평일인데 공결 돼?" for whose in ("내", "제", "저의", "나의", "본인", "본인의")), "누나가 결혼해서 돈이 없는데 등록금 나눠 낼 수 있어?", "동생이 결혼하는데 증명서 몇 통까지 돼?", "동생보다 내가 먼저 결혼하는데 공결 돼?", "동생보다 내가 곧 결혼하는데 공결 돼?", "결혼하면 공결 며칠이야?", "대형 결혼식장 알바 때문에 빠지면 공결이야?",
             "형보다 제가 먼저 결혼하는데 공결 돼?", "내가 곧 결혼하는데 누나도 와. 공결 돼?", "친구가 결혼한다고 휴학했대", "누나 결혼식 때문에 휴학하면 수업은 어떻게 돼?", "부모님 결혼 기념일에 빠져도 돼?", "누나 결혼으로 생긴 가족이 돌아가셨는데 공결 돼?", "누나 결혼 뒤에 매형 장례도 공결 돼?",
             # 그 사람과 결혼하는 학생 본인의 결혼이다.
             "다음 달에 남자친구랑 결혼하는데 수업 빠지면 공결 돼?", "여자친구와 결혼해서 빠지는데 공결 돼?", "남자 친구가 결혼식을 평일에 올리재요. 공결 돼?", "여자 친구와 결혼하는데 공결 돼?", "올해 오빠랑 결혼하는데 며칠 빠질 수 있어?", "동기하고 결혼해서 빠지면 공결이야?",
             "선배와 결혼하는데 공결 돼?", "부모님 모시고 결혼식 올리는데 공결 돼?", "친구들 초대해서 결혼식 올리는데 공결 돼?", "저희 결혼 때문에 형이 와요. 공결 돼?", "동생보다 저도 결혼이 빨라요. 저도 결혼하는데 공결 돼?"),
            "제 언니가 다음 달에 결혼하는데 공결이 되나요?",
        )
        # 총장이 인정하는 길을 적은 조문이 없으면, 그 길을 말하는 풀이도 붙이지 않는다.
        self.assertNotIn(ai_chat._FAMILY_WEDDING_NOTE, user_text(self.sent("본인이 결혼하는 경우 달빛 출석으로 한다."), "누나 결혼식 때문에 빠지는데 공결 돼?"))

    def test_the_students_own_wedding_is_not_left_open(self):
        # 「적혀 있지 않다고 답하라」는 글이 함께 가면, 7일까지 공결이라고 쓴 뒤에 그 결혼이 해당하는지는 적혀 있지 않다고 덧붙였다.
        ruled = self.sent("본인이 결혼하는 경우 달빛 출석으로 한다. 총장이 부득이하다고 본 일도 같다.")
        with patch.object(ai_chat, "is_open_case", return_value=True):
            for message in ("다음 달에 남자친구랑 결혼하는데 공결 돼?", "저 결혼해요. 공결 돼요?", "제가 이번에 결혼하게 됐는데 공결 돼요?", "오빠와 결혼하는데 공결 돼?", "올봄에 결혼합니다. 공결 돼요?"):
                with self.subTest(message=message):
                    self.assertFalse(ai_chat._leaves_it_open(ruled, message))
                    self.assertTrue(ai_chat._leaves_it_open(self.sent(), message))  # 그렇게 적은 조문이 함께 갈 때만이다.
            for message in (
                "결혼 준비하느라 빠지면 공결이야?", "누나가 결혼하는데 공결 돼?", "저희 형 결혼식에 가야 하는데 공결 돼?", "친구랑 결혼식 가야 하는데 공결 돼?", "부모님 결혼 기념일에 빠져도 돼?", "감기 걸렸는데 공결 돼?",
            ):
                with self.subTest(message=message):
                    self.assertTrue(ai_chat._leaves_it_open(ruled, message))
            self.assertFalse(ai_chat._leaves_it_open({**ruled, "search_words": "공결", "translated": "남자친구와 결혼합니다. 공결이 되나요?\n공결"}, "fictional: marrying?"))
            # 옮긴 글에는 누구의 결혼인지가 빠지곤 하므로 학생이 쓴 글에서도 찾는다.
            lost = {**ruled, "search_words": "결혼 공결", "translated": "결혼식 때문에 공결을 받을 수 있나요?\n결혼 공결"}
            for message in (
                "FICTIONAL: I'm marrying my boyfriend", "fictional: I am getting married", "fictional: we're finally getting married", "fictional: I will be married on Friday", "fictional: off for my own wedding", "fictional: our wedding",
                "虚构：下个月我要和男朋友结婚", "虚构：我下个月结婚", "虚构：我们五月结婚", "虚构：我的婚礼", "虚构：我马上要办婚礼", "काल्पनिक: मेरी शादी है", "काल्पनिक: मैं अगले महीने शादी कर रही हूँ",
            ):
                with self.subTest(message=message):
                    self.assertFalse(ai_chat._leaves_it_open(lost, message))
            for message in (
                "fictional: my sister is getting married", "fictional: I'm attending my brother's wedding", "fictional: my cousin is married and I am absent", "虚构：我哥哥要结婚", "虚构：我的朋友下个月结婚", "虚构：我要参加朋友的婚礼",
                "काल्पनिक: मेरी बहन की शादी है", "काल्पनिक: मैं अपने भाई की शादी में जा रहा हूँ",
            ):
                with self.subTest(message=message):
                    self.assertTrue(ai_chat._leaves_it_open(lost, message))

    def test_credits_from_another_university_are_not_held_to_the_seasons_limit(self):
        # 이 학교 계절수업의 한도를 대고, 다른 대학에서 듣는 학점은 인정되지 않는다고 답했다.
        base = RESULT["citations"][0]
        season = {**base, "article_path": "제4조(가상 계절 학점)", "snippet": "가상 계절수업에서 취득할 수 있는 학점은 7학점까지로 한다."}
        other = {**base, "article_path": "제9조(가상 학점인정)", "snippet": "학생이 국내외의 다른 대학에서 취득한 학점은 졸업에 필요한 학점의 5분의 2까지 인정할 수 있다."}
        note = (
            "한 번에 7학점까지라는 한도(제4조)는 이 학교에서 여는 계절수업의 것이다. 다른 대학에서 들은 학점은 졸업에 필요한 학점의 5분의 2까지 인정할 수 있다고 적은 조(제9조)로 답한다."
        )
        both = {**RESULT, "citations": [season, other]}
        for message in ("다른 대학교 계절학기에서 9학점 들어도 인정돼?", "타대 계절학기 3학점 들으면 우리 학교에서 인정돼?", "집 근처 대학 여름학기 학점 인정돼?", "타대 겨울학기 학점 가져올 수 있어?"):
            with self.subTest(message=message):
                self.assertEqual(user_text(both, message).count(note), 1)
                for found in ([season], [other], []):  # 한도를 적은 조와 인정하는 조가 다 있을 때만이다.
                    self.assertNotIn("이 학교에서 여는 계절수업", user_text({**RESULT, "citations": [*found, base]}, message))
        for message in (
            "계절학기 9학점 들을 수 있어?", "타대생도 계절학기 학점 들을 수 있어?", "다른 대학 학생인데 계절학기 몇 학점까지 돼?", "다른 학교 다니는 친구가 우리 학교 계절학기 들으면 몇 학점까지 돼?", "다른 대학에서 들은 학점 인정돼?",
            "다른 학교 계절학기 수강료는 얼마야?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("이 학교에서 여는 계절수업", user_text(both, message))
        asked = {**both, "search_words": "계절학기 학점", "translated": "다른 대학의 여름학기에서 학점을 들으면 인정되나요?\n계절학기 학점"}
        self.assertIn(note.replace("5분의 2", "40%"), user_text(asked, "fictional: credits elsewhere?", lang="en"))

    def test_a_year_of_every_grade_is_not_the_last_year(self):
        # 외국어로 답할 때 「전 학년 성적」을 지난 학년의 성적으로 옮겼다.
        result = self.sent("가상 달빛은 전 학년 성적 별점이 9.9 이상이면 준다.")
        for lang in ("en", "zh", "hi"):
            with self.subTest(lang=lang):
                self.assertIn("가상 달빛은 모든 학년 성적 별점이 9.9 이상이면 준다.", user_text({**result, "search_words": "가상 달빛"}, "fictional: ?", lang=lang))
        self.assertIn("가상 달빛은 전 학년 성적 별점이 9.9 이상이면 준다.", user_text(result, "달빛은 누가 받아?"))

    def test_a_thing_the_rules_never_name_is_told(self):
        for message, thing in (
            ("사물함 한 학기 더 쓰고 싶은데 연장 어디서 해?", "사물함"), ("시험 기간이라 열람실 자리 연장할 수 있어?", "열람실"), ("와이파이가 안 되는데 신고하면 고쳐 줘?", "와이파이"), ("주차 기간 연장돼?", "주차"), ("졸업앨범 취소돼?", "졸업앨범"), ("군대 가느라 휴학하는데 사물함 연장돼?", "사물함"), ("복학하는데 기숙사는 언제 신청해?", "기숙사"), *((f"휴학 중인데 동아리방 {how}?", "동아리방") for how in ("계속 써도 돼", "신청돼", "연장돼", "예약돼", "사용해도 돼", "이용해도 돼", "쓰면 안 돼", "쓸 수 있어", "빌리면 안 돼", "빌려도 돼", "들어가도 돼", "들어갈 수 있어")), ("열람실자리연장몇번까지돼", "열람실"), ("알바때문에동아리방사용연장돼", "동아리방"),
        ):
            note = f"「{thing}」의 일을 정한 조문은 없다. 다른 일의 조문으로 답하지 않는다.\n\n"
            with self.subTest(message=message):
                self.assertTrue(user_text(self.sent(), message).endswith(f"</질문>\n\n{note}{ai_chat.answer_format('ko')}"))
                self.assertNotIn(note, user_text(self.sent(f"가상 {thing}의 규칙이다."), message))  # 그것을 적은 조문이 있으면 붙이지 않는다.
        for message in ("기숙사에 살다가 아파서 수업에 빠졌어", "기숙사 살면서 휴학 신청해도 돼?", "기숙사 살면서 복학 신청해도 돼?", "기숙사 살면서 입대 신청하고 휴학해도 돼?", "기숙사 나와서 입대하고 휴학 신청해도 돼?", "복학하면 기숙사 근처에 살아야 해?", "동아리방에서 싸웠는데 어떡해?", "동아리방에서 싸움 나면?", "기숙사에서 폭력 쓰면?", "기숙사에서 폭행하면 퇴학이야?", "사물함 털면 퇴학이야?", "8주차에 뭐 해?", "세 주차에 신청해?", "학과방문 신청돼?", "가상 달빛 연장돼?",
                        "주차별 달빛 어디서 봐?", "주차마다 달빛 있어?", "퀴즈는 주차마다 있어?", "기숙사에서 온라인 강의 들어도 돼?", "자취방으로 주소 바꾸려면?", "기숙사로 옮겼는데 학적 고쳐야 해?", "기숙사에서 술 마시면 징계야?", "주차 위반하면 정학이야?"):
            with self.subTest(message=message):
                self.assertNotIn("일을 정한 조문은 없다", user_text(self.sent(), message))
        asked = {**self.sent(), "search_words": "사물함 연장", "translated": "사물함을 한 학기 더 쓸 수 있나요?\n사물함 연장"}
        self.assertIn("「사물함」의 일을 정한 조문은 없다", user_text(asked, "fictional: locker?", lang="en"))

    def test_a_thing_told_only_as_the_situation_is_left_alone(self):
        """시설은 사정으로만 말하고 다른 일을 물었으면, 그 일의 조문으로 답해야 한다."""

        for message in ("기숙사 사는데 교환학생 가도 돼?", "기숙사 살다가 교환학생 가도 돼?", "기숙사 살다 교환학생 가도 돼?", "기숙사 살면서 교환학생 가도 돼?", "기숙사 살면 교환학생 못 가?", "기숙사 살며 교환학생 가도 돼?",
                        "기숙사 살고 교환학생 가도 돼?", "기숙사 살지만 교환학생 가도 돼?", "기숙사 사니까 교환학생 못 가?", "기숙사 떨어져서 교환학생 가도 돼?", "기숙사 살거든 교환학생 가도 돼?", "기숙사 살거든요 교환학생 가도 돼요?",
                        "기숙사 때문에 교환학생 못 가?", "기숙사 구하느라 교환학생 못 가?", "기숙사 살아요. 교환학생 갈 수 있어요?", "기숙사 살면서 학교는 몇 년까지 다닐 수 있어?", "룸메이트가 외국인인데 한국어 배우는 데 있어?",
                        "기숙사 사는데 할머니 생신에 외출돼?", "기숙사 사는데 해외 봉사 돼?", "기숙사 사는데 하숙 돼?", "기숙사 사는데 하계 봉사 돼?", "기숙사 사는데 방학 언제야?",
                        "열람실에서 부정행위하면?", "열람실에서 커닝하면?", "열람실에서 컨닝하면?", "기숙사에서 술 마시면 처벌받아?", "기숙사비도 학비야?", "프린터로 뽑은 논문 돼?", "졸업앨범 안 사면 학위 못 받아?",
                        "기숙사생 휴학 신청 언제야?", "기숙사생 복학 신청 언제야?",
                        *(f"기숙사생 {matter} 있어?" for matter in (
                            "휴학", "복학", "결석", "공결", "출석", "빠지면", "빠졌을 때", "시험", "졸업", "등록금", "장학금", "수강", "수업", "강의", "과목", "학점", "성적", "전과", "전공", "자퇴", "제적", "퇴학", "입학", "계절", "과제", "증명서", "학적", "주소",
                            "징계", "정학", "싸움", "폭력", "쉬면", "부정행위", "커닝", "처벌", "학비", "논문", "학위",
                        ))):
            with self.subTest(message=message):
                self.assertNotIn("일을 정한 조문은 없다", user_text(self.sent(), message))
        for message in ("기숙사에서 교환학생 방 따로 있어?", "기숙사 서류 어디에 내?", "셔틀은 어디서 가상역까지 가?", "기숙사 방은 사감께서 가상 카드로 열어?", "사물함은 여기서 가상 카드로 열어?",
                        "기숙사 사는데 언제 나가?", "기숙사 붙었는데 다음 신청은 언젠가요?", "사물함 쓰는데 어디 연장해?", "택배 왔는데 어떻게 받아?", "택배 왔는데 누구한테 맡겨?", "프린터 멈췄는데 누가 고쳐 줘?", "프린터 멈췄는데 뭐 하면 돼?",
                        "프린터 멈췄는데 뭘 고치면 돼?", "헬스장 끊었는데 얼마 환불돼?", "셔틀 놓쳤는데 왜 안 알려 줘?", "셔틀 놓쳤는데 몇 시에 또 있어?", "와이파이가 끊겨서 그러는데 신고해?", "사물함 받았는데 그런 말씀 없었어", "기숙사 붙었는데 이번 방 있나?",
                        "기숙사 붙었는데 지금 취소돼?", "기숙사 떨어졌는데 다시 신청돼?", "사물함 쓰는데 늦으면 안 돼?", "식권 샀는데 따로 말해?", "와이파이 쓰는데 자꾸 끊겨", "체육관 갔는데 오늘 못 써?", "체육관 갔는데 어제 다쳤어", "체육관 갔는데 다쳐",
                        "주차 등록했는데 된 거야?", "열람실 갔는데 될까?", "열람실 갔는데 됐어", "열람실 갔는데 되나?", "룸메이트가 시끄러운데 바꾸면 돼?", "룸메이트가 시끄러운데 바꿔 달라고 할 수 있어?", "룸메이트가 시끄러운데 바꿀 수도 있어?",
                        "체육관 갔는데 한 시까지 이용해?", "체육관 갔는데 했어", "우산 잃어버렸는데 더 빌리고 싶어", "우산 잃어버렸는데 빌려 주면 안 돼?", "우산 잃어버렸는데 빌려 주세요", "우산 잃어버렸는데 빌리는 것 없어?", "열람실 갔는데 예약 변경돼?",
                        "열람실 갔는데 사용 시간 남은 거 있어?", "주차 위반했는데 벌금 면제돼?", "식권 샀는데 돈 돌려받아?", "사물함 받았는데 쓸 수 있어?", "사물함 받았는데 써도 돼?", "사물함 받았는데 썼어", "사물함 받았는데 쓰면 돼?",
                        "동아리방 받았는데 들어가도 돼?", "동아리방 받았는데 들어갈 수는 있어?", "기숙사 늦었는데 쫓겨나?", "기숙사 늦었는데 나갈 수 있어?", "프린터 토너 떨어졌는데 갈아 줘", "기숙사 붙었는데 기간 얼마야?",
                        "헬스장 가는데 요금 내면 돼?", "기숙사 나오는데 식비 환불돼?", "열람실 갔는데 자리 있어?", "사물함 받았는데 열쇠 줘", "사물함 받았는데 비밀번호 알려 줘", "졸업앨범 나왔는데 사면 얼마야?", "택배 왔는데 맡길 데 있어?", "기숙사 붙었는데 기숙사 언제 들어가?"):
            with self.subTest(message=message):
                self.assertIn("일을 정한 조문은 없다", user_text(self.sent(), message))
        # 옮긴 질문만 보고, 아랫줄의 검색어는 보지 않는다.
        self.assertIn("「기숙사」의 일을 정한 조문은 없다", user_text({**self.sent(), "search_words": "기숙사 와이파이 고장", "translated": "기숙사 와이파이가 안 되는데 어디에 말하나요?\n기숙사 와이파이 고장"}, "fictional: ?", lang="en"))


class MoreLeaveNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 별빛 쉼은 휴학기간이 만료된 이후로도 달빛 모임이 정하면 늘린다."}]}
    note = ai_chat._MORE_LEAVE_NOTE + "\n\n"

    def test_a_plain_question_about_more_leave_gets_both_ways(self):
        for message in (
            "휴학 연장 신청 어떻게 해?", "휴학 더 하고 싶은데 어떻게 해?", "작년에 쉬었는데 올해 또 쉬려면 어떻게 해?", "두 학기 쉬고 이어서 두 학기 또 내려면 어떻게 해?", "휴학을 늘리려면 무엇을 내?",
            "휴학 연달아 하려면 어떻게 해?", "휴학 계속하려면 어떻게 해?", "휴학 중인데 다음 학기에도 휴학하려면 어떻게 해?",
            "군대 갔다 왔는데 휴학 더 하려면 어떻게 해?", "전역했는데 휴학 연장 어떻게 해?",  # 군대에 다녀온 학생이 묻는 것은 일반휴학이다.
        ):
            with self.subTest(message=message):
                self.assertTrue(user_text(self.result, message).endswith(f"</질문>\n\n{self.note}{ai_chat.answer_format('ko')}"))
        # 외국어 질문은 옮긴 두 줄로 알아본다. 검색어만으로는 더 쉬려는 것인지 알 수 없다.
        for lang, message in (("en", "fictional: longer?"), ("zh", "虚构：再休？"), ("hi", "काल्पनिक: और?")):
            with self.subTest(lang=lang):
                asked = {"search_words": "휴학 기간", "translated": "1년 쉬었는데 한 학기 더 쉴 수 있나요?\n휴학 기간"}
                self.assertIn(self.note, user_text({**self.result, **asked}, message, lang=lang))
                self.assertNotIn(self.note, user_text({**self.result, **asked, "translated": "얼마나 쉴 수 있나요?\n휴학 기간"}, message, lang=lang))
        # 학기 수는 적지 않는다. 규정이 바뀌면 틀린 말이 된다.
        self.assertNotRegex(ai_chat._MORE_LEAVE_NOTE, r"\d")

    def test_no_note_for_a_graduate_student_or_another_kind_of_leave(self):
        # 그 예외는 학부의 일반휴학에만 있다. 붙이면 대학원생에게도 심의를 받으면 된다고 답한다.
        for message in ("대학원생인데 휴학 연장 어떻게 해?", "석사과정 휴학 더 하려면?", "육아휴학 연장 어떻게 해?", "애 키우느라 쉬는데 더 쉬려면 어떻게 해?", "창업휴학 연장 신청",
                        "다쳐서 휴학 더 하고 싶은데 어떻게 해?", "우울증 때문에 휴학 더 해야 할 것 같아", "아기 낳고 휴학 더 하려면 어떻게 해?", "전역이 늦어져서 휴학 연장해야 하는데 어떻게 해?", "장애가 있는데 휴학 더 하려면 어떻게 해?"):
            with self.subTest(message=message):
                self.assertNotIn(self.note, user_text(self.result, message))
        # 옮긴 글에 과정이 빠져도 질문의 글에서 알아본다. 검색어에 빠진 육아는 옮긴 질문에서 알아본다.
        for lang, message, asked in (
            ("en", "I'm a Master's student. Longer leave?", "휴학을 더 할 수 있나요?"), ("zh", "我是硕士生，可以再休学吗？", "휴학을 더 할 수 있나요?"), ("en", "fictional: longer?", "육아휴학을 더 할 수 있나요?"),
        ):
            with self.subTest(message=message, asked=asked):
                result = {**self.result, "search_words": "휴학 연장", "translated": f"{asked}\n휴학 연장"}
                self.assertNotIn(self.note, user_text(result, message, lang=lang))

    def test_no_note_when_the_article_or_the_topic_is_another(self):
        for result, message in (
            (RESULT, "휴학 연장 신청 어떻게 해?"), (self.result, "휴학 신청 어떻게 해?"), (self.result, "가상 달빛 열람 연장 어떻게 해?"),
            (self.result, "더 쉬운 가상 과목 알려줘"),
            # 더 하려는 것이 휴학이 아니다.
            *((self.result, message) for message in (
                "휴학하면 재학연한 늘어나?", "휴학 신청 기간 연장돼?", "휴학 더 빨리 신청할 수 있어?", "휴학하려면 서류 추가로 내야 해?", "휴학 중에 알바 더 할 수 있어?", "추가 학기 다니는 중인데 휴학 돼?",
                "휴학하면 기숙사 연장돼?", "휴학하면 가상 도서 대출 연장돼?", "휴학 기간이 끝났는데 계속 복학 절차를 밟지 않으면 어떻게 돼?", "휴학 중에 계절학기 또 들어도 돼?",
                "1년 휴학하고 돌아오는데 학비 또 내야 돼요?", "휴학하고 돌아오면 수업료를 또 내요?",
            )),
        ):
            with self.subTest(message=message):
                self.assertNotIn(self.note, user_text(result, message))

    def test_no_note_when_an_open_question_gives_a_reason(self):
        # 이때는 단정하지 말라는 지침이 간다. 풀이까지 붙이면 그 사유는 안 된다고 잘라 말하는 답이 되살아난다.
        for asked, plain, words in (("가상 달빛 놀이 하려고 휴학 더 해도 돼?", "휴학 더 해도 돼?", ()), ("fictional: longer to play?", "fictional: longer?", ("달빛놀이 휴학 연장", "휴학 추가 연장 가능 여부"))):
            for open_case, message, given, expected in ((True, asked, 0, False), (True, plain, 1, True), (False, asked, 0, True)):
                with self.subTest(message=message, open_case=open_case), patch.object(ai_chat, "is_open_case", return_value=open_case):
                    result = {**self.result, "search_words": words[given], "translated": f"더 쉴 수 있나요?\n{words[given]}"} if words else self.result
                    self.assertEqual(self.note in user_text(result, message, lang="en" if words else "ko"), expected)


class NeededLeaveNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 별빛 쉼은 요양이 필요한 동안이다."}]}
    note = "증빙자료를 붙"  # 두 풀이에 다 있고 일반휴학의 풀이에는 없는 말
    illness, service = (meaning.format(proof="증빙자료", papers="증빙자료") for _, meaning in ai_chat._NEEDED_LEAVES)

    def test_a_student_who_is_ill_or_still_serving_learns_how_long_that_leave_lasts(self):
        # 이 풀이가 없으면 일반휴학에만 있는 예외를 질병휴학의 규칙으로 바꿔 답한다. 물은 휴학만 적어야 다른 휴학의 이야기를 섞지 않는다.
        for kinds, messages in (
            (self.illness, ("다쳐서 휴학 더 하고 싶은데 어떻게 해?", "이병 때문에 휴학 더 하려면 어떻게 해?", "이 병 땜에 휴학 더 하려면 어떻게 해?", "이병 땜에 휴학 더 하려면 어떻게 해?", "이병 치료하려고 휴학 더 하려면 어떻게 해?", "우울증 때문에 휴학 더 해야 할 것 같아", "질병휴학 1년 했는데 더 할 수 있어?", "공황장애 때문에 휴학 더 하려면 어떻게 해?", "치료가 길어져서 휴학 기간을 넘기게 생겼어", "의사 선생님이 더 쉬래서 휴학 연장하고 싶어", "주치의가 더 쉬래서 휴학 연장하고 싶어", "치료 때문에 휴학 기간을 넘겨야 해", "치료 때문에 휴학 기간 넘길 것 같아")),
            (self.service, ("군휴학 연장 어떻게 해?", "전역이 늦어져서 휴학 연장해야 하는데 어떻게 해?", "공익 가는데 휴학 연장 어떻게 해?", "사회복무요원인데 휴학 더 하려면?", "상근인데 휴학 계속 이어서 해야 돼?", "군 생활 중인데 휴학 연장돼?", "아직 이병인데 휴학 연장 어떻게 해?", "일병인데 휴학 더 하려면?", "상병이라 휴학 연장해야 하는데 어떻게 해?", "병장인데 휴학 연장 어떻게 해?", "이병 때 휴학 연장 어떻게 해?", "병장이라 휴학 연장 어떻게 해?", "병장 때 휴학 연장 어떻게 해?",
                            "군인인데 휴학 연장 어떻게 해?", *(f"{what} 늦어져서 휴학 연장 어떻게 해?" for what in ("입대가", "입영이", "영장이", "제대가")), "병역 때문에 휴학 연장 어떻게 해?")),
            (f"{self.illness} {self.service}", ("군대에서 다쳐서 휴학 더 해야 하는데 어떻게 해?",)),
        ):
            for message in messages:
                with self.subTest(message=message):
                    self.assertTrue(user_text(self.result, message).endswith(f"</질문>\n\n{kinds}\n\n{ai_chat.answer_format('ko')}"))
        for lang, message in (("en", "fictional: still ill"), ("zh", "虚构：还在生病"), ("hi", "काल्पनिक: अभी भी बीमार")):
            with self.subTest(lang=lang):
                asked = {"search_words": "질병휴학 연장", "translated": "아직 아픈데 휴학을 더 할 수 있나요?\n질병휴학 연장"}
                self.assertIn(self.note, user_text({**self.result, **asked}, message, lang=lang))
        # 학기 수는 적지 않는다. 규정이 바뀌면 틀린 말이 된다.
        self.assertNotRegex(f"{self.illness}{self.service}", r"\d")
        self.assertIn("전역이 늦어지면", self.service)  # 이 말이 없으면 「전역이 늦어져서」를 일반휴학의 예외로 답했다.

    def test_neither_before_nor_after_the_service_is_it_the_leave_for_service(self):
        # 「군대 가기 전에 한 학기 더 쉬고 싶은데 돼요?」에 의무 복무를 마칠 때까지 쉴 수 있다고 적어 보냈다. 이때 더 하는 것은 일반휴학이다.
        for message in (
            "군대 가기 전에 한 학기 더 쉬고 싶은데 돼?", "군대 가기 전까지 휴학 더 하려면 어떻게 해?", "입대 전에 휴학 더 해도 돼?", "입영 전인데 휴학 더 해도 돼?", "전역 후 여행 가려고 휴학 더 하고 싶어", "전역 뒤에 휴학 더 하려면 어떻게 해?", "전역하고 휴학 더 하고 싶어",
            "전역하면 휴학 더 할 수 있어?", "제대한 다음에 휴학 더 해도 돼?", "소집해제 후 휴학 더 해도 돼?", "군 제대가 5월인데 내년까지 휴학 더 할 수 있어?", "군 복무를 마치고 휴학 더 하고 싶어", "군 복무를 3월에 마쳤는데 휴학 더 돼?", "5월에 전역하는데 내년까지 휴학 연장돼?", "5월에 제대하는데 내년까지 휴학 연장돼?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("군입대휴학이고", user_text(self.result, message))
                self.assertIn(ai_chat._MORE_LEAVE_NOTE, user_text({**self.result, "citations": MoreLeaveNoteTests.result["citations"]}, message))
        # 더 쉬려는 질문이 아니면 군대의 말을 그대로 둔다.
        for message, kept in (
            ("전역하면 바로 복학할 수 있어?", True), ("전역하면 휴학 더 할 수 있어?", False),
            # 「My military discharge is in May. Can I extend my leave until next year?」를 옮긴 글. 군입대휴학으로 내년까지 쉴 수 있다고 답했다.
            ("병역 의무를 마친 5월에 다음 해까지 휴학을 연장할 수 있나요?", False), ("병역 의무를 마치고 휴학 더 할 수 있나요?", False), ("병역 의무 마쳤는데 휴학 더 할 수 있나요?", False), ("병역 의무를 3월에 마쳤을 때 휴학을 더 할 수 있나요?", False), ("병역 의무를 3월에 마치면 휴학을 더 할 수 있나요?", False),
            *((f"전역이 {late} 병역 의무를 5월에 마치면 휴학을 더 할 수 있나요?", True) for late in ("늦어져", "미뤄져", "미루어져", "미뤘는데", "연기돼", "밀려", "밀렸는데", "길어져")), ("병역 의무를 마칠 때까지 휴학을 연장할 수 있나요?", True),
        ):
            with self.subTest(message=message):
                self.assertIs(re.search("전역|병역", ai_chat._leave_text(message, message)) is not None, kept)
        for message in ("5월에 전역하려다 늦어졌는데 내년까지 휴학 연장돼?", "내년 5월에 전역인데 휴학 연장돼?", "전역이 내년 5월인데 휴학 연장돼?", "전역이 5월로 미뤄졌는데 내년까지 휴학 연장돼?", "전역이 늦어져서 5월인데 내년까지 휴학 연장돼?", "입대가 연기됐는데 휴학 연장 어떻게 해?", "복무 중인데 휴학 연장 어떻게 해?", "제대가 밀려서 5월인데 내년까지 휴학 연장돼?"):
            with self.subTest(message=message):
                self.assertIn(self.service, user_text(self.result, message))

    def test_a_relative_or_a_friend_who_is_ill_is_not_the_student(self):
        for who in ("조카가", "이모가", "고모가", "삼촌이", "외숙모가", "사촌이", "손주가", "손자가", "손녀가", "친구가", "여자친구도", "여친이", "남친이", "애인이", "장인께서", "장모님께서"):
            with self.subTest(who=who):
                self.assertNotIn("질병휴학이고", user_text(self.result, f"{who} 많이 아파서 휴학 더 하려면 어떻게 해?"))
        for message in ("친구랑 놀다가 다쳐서 휴학 더 하려면 어떻게 해?", "제가 아파서 휴학 더 하려면 어떻게 해?"):
            with self.subTest(message=message):
                self.assertIn(self.illness, user_text(self.result, message))

    def test_the_certificate_is_read_from_the_article_and_compared_with_the_one_in_the_question(self):
        # 2주 진단서로는 질병휴학을 할 수 없는데, 풀이를 받은 모델은 증빙자료를 내면 된다고 답했다. 주수는 조문에서 읽는다.
        proof = {**RESULT["citations"][0], "article_path": "제9조(가상 절차)", "snippet": "1. 가상 달빛 쉼: 별빛\n2. 질병휴학: 7주 이상의 진단서 <개정 2000.1.1.>"}
        result = {**self.result, "citations": [*self.result["citations"], proof]}
        told = ai_chat._NEEDED_LEAVES[0][1].format(proof="7주 이상의 진단서")
        for message in ("다쳐서 휴학 더 하고 싶은데 어떻게 해?", "수술한 지 3주 됐는데 진단서 내면 휴학 더 돼?", "진단서를 3주 뒤에 준대요. 아픈데 휴학 더 돼?", "아파서 7주 진단 나왔는데 휴학 더 돼?", "아파서 전치 9주인데 휴학 더 돼?", "진단서는 3주짜리랑 9주짜리가 있어요. 휴학 더 돼?", "진단서는 2주짜리랑 12주짜리가 있어요. 휴학 더 돼?"):
            with self.subTest(message=message):
                self.assertTrue(user_text(result, message).endswith(f"</질문>\n\n{told}\n\n{ai_chat.answer_format('ko')}"))
        short = "질문한 3주 진단서는 조문의 7주보다 짧아서 질병휴학에 쓸 수 없다. 이때는 일반휴학이 남아 있어야 더 쉴 수 있다."
        for message in ("발목 다쳐서 3주 진단 나왔는데 휴학 더 돼?", "진단서가 3주짜리예요. 휴학 더 돼?", "아픈데 진단이 3주 나왔어요. 휴학 더 돼?", "다쳐서 전치 3주인데 휴학 더 돼?", "전치 3주 나왔는데 휴학 더 돼?", "일반휴학 다 썼는데 아파서 3주 진단 나왔어요. 휴학 더 돼?"):
            with self.subTest(message=message):
                self.assertIn(f"{told} {short} {ai_chat._LEAVE_BOARD_NOTE}\n\n", user_text(result, message))
        self.assertIn(f"{self.service}\n\n", user_text(result, "군휴학 중인데 3주짜리 훈련이 남아서 휴학 더 하려면 어떻게 해?"))  # 진단서의 주수가 아니다.
        self.assertNotIn("짧아서", user_text(self.result, "발목 다쳐서 3주 진단 나왔는데 휴학 더 돼?"))  # 몇 주가 필요한지 적은 조문이 없다.
        self.assertNotIn("짧아서", user_text(result, "발목 다쳤는데 진단서를 3주 안에 내면 휴학 더 돼?"))  # 내는 때이지 진단서의 주수가 아니다.

    def test_a_certificate_that_is_too_short_settles_the_first_leave_too(self):
        # 「Can I take sick leave with a two-week medical certificate?」에 4주 이상이 필요하다고 쓴 뒤, 2주짜리도 되는지는 적혀 있지 않다고 스무 번 모두 덧붙였다.
        proof = {**RESULT["citations"][0], "article_path": "제9조(가상 절차)", "snippet": "1. 가상 달빛 쉼: 별빛\n2. 질병휴학: 7주 이상의 진단서 <개정 2000.1.1.>"}
        result = {**self.result, "citations": [*self.result["citations"], proof]}
        short = "질문한 3주 진단서는 조문의 7주보다 짧아서 질병휴학에 쓸 수 없다. 이것을 먼저 답한다."
        for message in (
            "3주 진단 나왔는데 휴학 돼?", "3주 안정이 필요하대요. 휴학 돼?", "3주 진단서로 질병휴학 할 수 있어?", "진단서가 3주짜리인데 휴학 돼?", "전치 3주인데 휴학 가능?", "3주치의 소견서면 질병휴학돼?", "3주 분량의 진단서로 휴학돼?", "진단서가 3주분밖에 없는데 휴학돼?", "3주분 진단서로 휴학돼?", "3주간의 진단서로 휴학돼?", "3주짜리 진단서밖에 없는데 휴학할 방법 있어?", "3주 동안의 진단서로 쉴 수 있어?", "진단서 3주만 있어도 쉬는 거 돼?",
        ):
            with self.subTest(message=message):
                self.assertTrue(user_text(result, message).endswith(f"</질문>\n\n{short}\n\n{ai_chat.answer_format('ko')}"))
        asked = {"search_words": "질병휴학 진단서", "translated": "3주 분량의 진단서를 가지고 질병휴학을 신청할 수 있나요?\n질병휴학 진단서"}
        self.assertIn(short, user_text({**result, **asked}, "fictional: a three-week note?", lang="en"))
        second = {"search_words": "3주 진단서", "translated": "질병휴학은 어떻게 신청하나요?\n3주 진단서"}  # 찾는 말에만 있는 주수는 학생이 댄 것이 아니다.
        self.assertNotIn("짧아서", user_text({**result, **second}, "fictional: how?", lang="en"))
        for message in (
            "9주 진단서로 휴학 돼?", "진단서 몇 주짜리 있어야 휴학 돼?", "진단서를 3주 뒤에 준대요. 휴학 돼?", "진단서를 3주 안에 내면 휴학 돼?", "진단서가 나오는 데 3주 걸린대요. 휴학 돼?", "진단서는 3주 걸린대요. 휴학 돼?", "진단서는 3주짜리랑 9주짜리가 있어요. 휴학 돼?",
            "3주 진단서 두 장 내면 휴학 돼?", "3주 진단서인데 새로 떼면 휴학 돼?", "3주 진단서로 공결 돼?", "3주 진단서인데 휴학 안 하고 공결로 돼?", "3주 진단서 냈는데 시험 못 보면 휴학해야 돼?", "3주 진단서로 휴학했는데 괜찮아?", "3주 진단서 내고 휴학 중인데 연락 안 와도 돼?", "3주 진단서인데 일반휴학 돼?", "3주 진단서인데 휴학 말고 다른 방법 있어?",
            "3주 동안 진단서 없이 쉬면 휴학이야?", "3주 진단 받았는데 진단서는 없어. 휴학돼?", "엄마가 3주 진단 받으셔서 간병하려고 휴학하면 돼?", "3주 진단서로 군휴학 돼?", "대학원생인데 3주 진단서로 휴학 돼?", "3주 진단서로 병원비 돌려받아?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("짧아서", user_text(result, message))
        self.assertNotIn("짧아서", user_text(self.result, "3주 진단서로 휴학 돼?"))  # 몇 주가 필요한지 적은 조문이 없다.
        # 「딱 4주」는 「4주 이상」이 아니라고 답하곤 했다. 딱 그만큼이라고 하고 그래도 되는지 물었을 때만 적는다. 다른 질문에는 적지 않아도 바르게 답했다.
        enough = "질문한 7주 진단서는 조문의 「7주 이상」에 들어서 질병휴학에 쓸 수 있다. 이것을 먼저 답한다."
        for message, sent in (
            *((message, True) for message in ("진단서가 딱 7주인데 휴학돼요?", "정확히 7주 진단서로 휴학 돼?", "진단서 정확하게 7주 나왔어요. 휴학 가능한가요?", "진단서가 마침 7주인데 쉴 수 있어?")),
            *((message, False) for message in (
                "7주 진단서로 휴학 돼?", "진단서가 딱 9주인데 휴학돼요?", "진단서가 딱 3주인데 휴학돼요?", "진단서가 딱 7주가 안 되는데 휴학돼요?", "진단서가 딱 7주 안 돼요. 휴학 가능해요?", "진단서가 딱 7주여야 휴학 돼?", "진단서가 딱 7주인데 휴학은 언제까지 신청해?",
                "어머니 진단서가 딱 7주인데 휴학돼요?", "진단서가 딱 7주인데 공결돼요?", "진단서가 딱 7주인데 일반휴학 돼요?", "진단서가 7주 미만이면 휴학 안 돼?",
            )),
        ):
            with self.subTest(message=message):
                self.assertEqual(enough in user_text(result, message), sent)
        with patch.object(ai_chat, "is_open_case", return_value=True):  # 조문이 주수를 적었으니 정해진 일이다.
            self.assertFalse(ai_chat._leaves_it_open(result, "3주 진단서로 휴학 돼?"))
            self.assertTrue(ai_chat._leaves_it_open(result, "9주 진단서로 휴학 돼?"))
        # 지침을 베낀 문장은 지우지만, 진단서가 짧다는 문장은 그대로 옮겨 적어도 맞는 답이다.
        answer = "제9조에 따르면 질병휴학에는 7주 이상의 진단서가 필요합니다.\n\n- 질문한 3주 진단서는 조문의 7주보다 짧아서 질병휴학에 쓸 수 없다."
        chat = ai_chat.AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=answer))]))

        async def collect():
            return [event async for event in chat.events(result, "3주 진단서로 휴학 돼?", "fast", markdown=True)]

        self.assertEqual(answer_text(run_without_sockets(collect())), answer)

    def test_a_new_student_is_called_by_the_word_of_the_articles(self):
        # 「새내기 장학금」이라고 보내니 그런 이름의 장학금은 없다고 답을 미뤘다. 조문은 신입생이라고 적었다.
        for message, sent in (("새내기 장학금 뭐뭐 있어?", "신입생 장학금 뭐뭐 있어?"), ("새내기인데 새내기 행사 알려 줘", "신입생인데 신입생 행사 알려 줘"), ("신입생 장학금 뭐뭐 있어?", "신입생 장학금 뭐뭐 있어?")):
            with self.subTest(message=message):
                text = user_text(RESULT, message)
                self.assertIn(f"<질문>\n{sent}\n</질문>", text)
                self.assertNotIn("새내기", text)

    def test_the_certificate_for_an_absence_is_not_the_one_for_a_leave(self):
        # 「2주 진단서면 수업 빠진 거 공결돼?」에 휴학원의 조를 함께 보내니, 4주 이상의 진단서가 필요하다고 답했다.
        proof = {**RESULT["citations"][0], "article_path": "제9조(가상 절차)", "snippet": "2. 질병휴학: 7주 이상의 진단서"}
        excused = {**RESULT["citations"][0], "article_path": "제8조(가상 공결)", "snippet": "가상 별빛 진료를 받은 날은 달빛으로 본다."}
        by_text = {**excused, "article_path": "제8조(가상 출석)", "snippet": "가상 별빛 진료를 받은 날은 공결로 본다."}
        for citations, message, sent in (
            *(([excused, proof], message, False) for message in (
                "3주 진단서면 수업 빠진 거 공결돼?", "3주 진단서로 공결 돼?", "아팠어요.\n결석한 날 진단서 내면 돼요?", "진단서 내면 결석 처리 안 돼?", "진단서로 출석 인정돼?", "아파서 수업 못 갔는데 진단서 내면 돼?", "수업을 빠졌어요.\n진단서는 몇 주짜리여야 돼요?", "입원해서 학교 2주 쉬었는데 결석이야?",
            )),
            ([by_text, proof], "3주 진단서면 수업 빠진 거 공결돼?", False),
            *(([excused, proof], message, True) for message in ("3주 진단서로 휴학 돼?", "결석이 많아서 휴학하려는데 진단서 내야 돼?", "진단서 내고 쉬면 결석이야?", "진단서 내고 쉴 건데 결석이야?", "결석이 많아요.\n휴학하려면 진단서 내야 돼요?", "진단서는 몇 주짜리여야 돼?")),
            ([proof], "진단서 내면 결석 처리 안 돼?", True),  # 공결의 조가 없으면 그대로 보낸다. 모두 빼면 보낼 조가 없다.
        ):
            with self.subTest(message=message, articles=[citation["article_path"] for citation in citations]):
                text = user_text({**RESULT, "citations": citations}, message)
                self.assertEqual("질병휴학: 7주" in text, sent)
        for lines, sent in (("결석할 때 내는 진단서는 몇 주여야 하나요?\n질병휴학 진단서", False), ("질병휴학의 진단서는 몇 주여야 하나요?\n공결 진단서", True)):  # 옮긴 질문은 첫 줄로 가린다.
            with self.subTest(lines=lines):
                text = user_text({**RESULT, "citations": [excused, proof], "search_words": "진단서", "translated": lines}, "fictional: how many weeks?", lang="en")
                self.assertEqual("질병휴학: 7주" in text, sent)

    def test_how_long_an_ill_student_may_rest_is_said_first(self):
        # 일반휴학에만 있는 학기 수로 답했다. 더 쉬겠다는 말이 없어도, 병으로 얼마나 쉴 수 있는지 물었으면 그 답부터 적게 한다.
        proof = {**RESULT["citations"][0], "article_path": "제9조(가상 절차)", "snippet": "2. 질병휴학: 7주 이상의 진단서"}
        for result, papers in ((self.result, "증빙자료"), ({**self.result, "citations": [*self.result["citations"], proof]}, "7주 이상의 진단서")):
            told = ai_chat._ILLNESS_LENGTH_NOTE.format(proof=papers)
            self.assertIn("이것을 먼저 답한다", told)
            for message in ("우울증으로 휴학하면 얼마나 쉴 수 있어요?", "병 때문에 학교를 쉬는 건 길어야 몇 학기까지인가요?", "질병휴학 최대 몇 학기야?"):
                with self.subTest(message=message, papers=papers):
                    self.assertTrue(user_text(result, message).endswith(f"</질문>\n\n{told}\n\n{ai_chat.answer_format('ko')}"))
        asked = {"search_words": "질병휴학 기간", "translated": "질병휴학은 최대 얼마나 할 수 있나요?\n질병휴학 기간"}
        self.assertIn(ai_chat._ILLNESS_LENGTH_NOTE.format(proof="증빙자료"), user_text({**self.result, **asked}, "fictional: how long?", lang="en"))
        for message in ("휴학은 최대 몇 학기야?", "아파서 휴학하면 등록금 얼마나 내?", "엄마가 아프셔서 휴학하는데 최대 몇 학기 쉴 수 있어?"):
            with self.subTest(message=message):
                self.assertNotIn("몇 학기까지로 정해져 있지 않고", user_text(self.result, message))
        self.assertIn(self.illness, user_text(self.result, "아파서 두 학기 쉬었는데 몇 학기 더 쉴 수 있어?"))  # 더 쉬려는 학생에게는 앞의 풀이가 간다.

    def test_a_student_who_is_well_again_asks_about_the_general_leave(self):
        # 「병은 다 나았는데」라고 적어도 병이라는 글자만 보고 진단서를 다시 내라고 답했다.
        result = {**self.result, "citations": [{**self.result["citations"][0], "snippet": f"{ai_chat._NEEDED_TERM}한 동안. {ai_chat._LEAVE_USED_UP}"}]}
        for well in (
            "병은 다 나았는데", "허리 수술한 건 이제 다 나았어요.", "아팠는데 이제 몸은 괜찮아졌어요.", "병원에서 완치됐대요.", "우울증은 회복했는데", "아파서 쉬었는데 건강해졌어요.",
        ):
            with self.subTest(well=well):
                sent = user_text(result, f"{well} 휴학 한 학기 더 하려면 어떻게 해?")
                self.assertNotIn(self.note, sent)
                self.assertIn(ai_chat._MORE_LEAVE_NOTE, sent)
        for ill in (
            "아직 병이 다 안 나았는데", "병이 나으면 복학할 건데", "다 나은 줄 알았는데 또 아파서", "병이 다 나았다가 재발해서", "병이 회복될 때까지", "수술하고 회복이 늦어서", "병이 덜 나았는데", "다 나았는데 다시 아파서",
        ):
            with self.subTest(ill=ill):
                self.assertIn(self.illness, user_text(result, f"{ill} 휴학 한 학기 더 하려면 어떻게 해?"))
        for lang, message, well in (
            ("en", "I recovered from my illness. Would it be okay if I rest one more semester?", True), ("en", "I'm better now. One more semester off?", True), ("zh", "病已经好了，可以再休学一个学期吗？", True), ("hi", "मेरी तबीयत अब ठीक है। एक और सेमेस्टर?", True),
            ("en", "I have not fully recovered. One more semester?", False), ("en", "Until I am fully recovered, one more semester?", False), ("zh", "病还没好，可以再休学一个学期吗？", False), ("hi", "बीमारी अभी तक ठीक नहीं हुई। एक और सेमेस्टर?", False),
        ):
            with self.subTest(message=message):
                for words in ("휴학 연장", "질병 휴학 연장"):
                    asked = {"search_words": words, "translated": f"질병으로 휴학했는데 한 학기 더 휴학할 수 있나요?\n{words}"}
                    self.assertIs(self.note in user_text({**result, **asked}, message, lang=lang), not well)
                    self.assertIs(ai_chat._MORE_LEAVE_NOTE in user_text({**result, **asked}, message, lang=lang), well)
                    if well:  # 찾는 말에 남은 병을 쉬려는 까닭으로 보지 않는다.
                        with patch.object(ai_chat, "is_open_case", return_value=True):
                            self.assertIn(ai_chat._MORE_LEAVE_NOTE, user_text({**result, **asked}, message, lang=lang))

    def test_the_papers_for_service_are_named_when_the_article_names_them(self):
        papers = {**RESULT["citations"][0], "article_path": "제9조(가상 절차)", "snippet": "2. 질병휴학: 7주 이상의 진단서\n3. 군입대휴학: 가상 달빛증 또는 별빛증 <개정 2000.1.1.>\n4. 가상 쉼: 구름증"}
        result = {**self.result, "citations": [*self.result["citations"], papers]}
        for message in ("전역이 늦어져서 휴학 연장해야 하는데 어떻게 해?", "아직 군대에 있는데 학교에서 복학하래요"):
            with self.subTest(message=message):
                self.assertIn("휴학원에는 가상 달빛증 또는 별빛증를 붙인다. 이것을 먼저 답한다.\n\n", user_text(result, message))
                self.assertIn("휴학원에는 증빙자료를 붙인다. 이것을 먼저 답한다.\n\n", user_text(self.result, message))

    def test_an_ill_student_who_has_used_up_the_general_leave_learns_both_ways(self):
        for message in ("일반휴학 다 썼는데 아파서 더 쉬려면 어떻게 해?", "휴학 6학기 다 썼는데 다쳐서 더 쉬려면 어떻게 해?", "아파서 6학기 다 쉬었는데 더 쉬려면 어떻게 해?", "여섯 학기를 이미 다 채웠는데 아파서 더 쉬려면 어떻게 해?"):
            with self.subTest(message=message):
                self.assertIn(f"{self.illness} {ai_chat._ILL_AND_USED_UP_NOTE}\n\n", user_text(self.result, message))
        for message in ("아파서 한 학기 쉬었는데 더 쉬려면 어떻게 해?", "일반휴학 다 썼는데 전역이 늦어져서 더 쉬려면 어떻게 해?"):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._LEAVE_BOARD_NOTE, user_text(self.result, message))
                self.assertNotIn(ai_chat._ILL_AND_USED_UP_NOTE, user_text(self.result, message))

    def test_serving_on_by_choice_is_not_the_leave_for_service(self):
        # 가리지 않으면 「전문하사 지원해서 전역이 늦어졌는데 휴학 연장되나요?」에 늘어난 만큼 휴학을 더 하라고 답했다.
        barred = {**self.result, "citations": [{**RESULT["citations"][0], "snippet": f"1. 가상 군입대휴학(가상 달빛, {ai_chat._CAREER_TERM}): 별빛 동안\n2. 요양이 필요한 동안"}]}
        for message in ("전문하사 지원해서 전역이 늦어졌는데 휴학 연장되나요?", "직업군인으로 바꿨는데 휴학 계속할 수 있어?", "임기제 부사관인데 군휴학 연장돼?", "장교로 더 있기로 했는데 휴학 연장돼?", "군대에 말뚝 박았는데 휴학 더 돼?", "장기 복무 하려고 휴학 더 하고 싶어"):
            with self.subTest(message=message):
                self.assertTrue(user_text(barred, message).endswith(f"</질문>\n\n{ai_chat._CAREER_NOTE} {ai_chat._LEAVE_BOARD_NOTE}\n\n{ai_chat.answer_format('ko')}"))
                self.assertNotIn(self.note, user_text(self.result, message))  # 직업 군인을 뺀다고 적은 조문이 없으면 아무 풀이도 붙이지 않는다.
                self.assertNotIn("직업 군인은 뺀다", user_text(self.result, message))
        # 장교와 부사관도 의무로 복무하는 동안은 군입대휴학이다. 아무 글도 보내지 않으니 직업 군인이라 안 된다고 답했다.
        for message in ("장교로 의무복무 중인데 휴학 더 할 수 있어?", "부사관으로 의무 복무 4년인데 군휴학 연장돼?"):
            with self.subTest(message=message):
                self.assertIn(self.service, user_text(barred, message))
                self.assertNotIn(ai_chat._CAREER_NOTE, user_text(barred, message))
        for message in ("장교 의무복무 끝나고 더 남기로 했는데 휴학 연장돼?", "부사관 의무복무를 마치고 더 있는데 휴학 연장돼?", "장교 의무복무 다 했는데 더 남으면 휴학 연장돼?", "부사관 의무복무 후에 더 남는데 휴학 연장돼?", "부사관 의무 복무 이후에 더 남는데 휴학 연장돼?", "의무복무 마친 부사관인데 휴학 연장돼?", "부사관 의무복무 뒤에 더 남는데 휴학 연장돼?"):
            with self.subTest(message=message):
                self.assertIn(ai_chat._CAREER_NOTE, user_text(barred, message))
        for message in ("전역이 늦어져서 휴학 연장해야 하는데 어떻게 해?", "가상장교육관 공사 때문에 전역이 늦어졌는데 휴학 연장돼?"):
            with self.subTest(message=message):
                self.assertIn(self.service, user_text(barred, message))

    def test_a_student_who_put_off_graduating_gets_no_note_about_more_leave(self):
        # 조문은 졸업을 미룬 학생이 휴학원을 낼 수 없다고 적는다. 휴학을 더 하는 길을 보내면 할 수 있다고 답한다.
        result = {**self.result, "citations": [{**self.result["citations"][0], "snippet": f"{ai_chat._NEEDED_TERM}한 동안. {ai_chat._LEAVE_USED_UP}"}]}
        for message in ("졸업유예생인데 휴학 한 번 더 하려면 어떻게 해?", "졸유 중인데 아파서 휴학 더 하려면 어떻게 해?", "유예했는데 군휴학 연장 어떻게 해?"):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertNotIn(ai_chat._MORE_LEAVE_NOTE, sent)
                self.assertNotIn(self.note, sent)
                self.assertNotIn("휴학원을 낼 수 없다고", sent)  # 그렇게 적은 조문이 함께 갈 때만 적는다.
        barred = {**RESULT["citations"][0], "article_path": "제9조(가상 휴학원) ①-②", "snippet": "① 가상 달빛\n② 휴학원을 제출할 수 없다. 가상 별빛과 학사학위취득유예자"}
        told = "졸업을 미룬 학생(학사학위취득유예자)은 휴학원을 낼 수 없다고 적혀 있다(제9조 제2항). 이것을 먼저 답한다.\n\n"
        for message in ("졸업유예 중에 휴학할 수 있어?", "졸업유예생인데 휴학 한 번 더 돼?", "졸유 상태에서 한 학기 쉬어도 돼?", "졸업유예했는데 아파서 휴학하려면 어떻게 해?"):
            with self.subTest(message=message):
                self.assertIn(told, user_text({**RESULT, "citations": [barred]}, message))
        for message in (
            "졸업유예 말고 휴학하면 돼?", "휴학 중인데 졸업유예 신청돼?", "졸업유예하고 휴학했는데 언제 졸업해?", "졸업유예 대신 휴학해도 돼?", "휴학할 수 있어?", "졸업유예하면 등록금 내?", "졸업유예 중인데 쉬운 과목 들어도 돼?",
            "졸업유예생 말고 휴학생도 등록금 내?", "졸업유예했는데 예전에 휴학했던 학기도 세?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("휴학원을 낼 수 없다고", user_text({**RESULT, "citations": [barred]}, message))

    def test_the_paragraph_on_the_board_goes_only_when_the_question_asks_about_it(self):
        # 위원회의 심의는 일반휴학에만 있다. 그 항이 함께 가면 병이나 군복무로 쉬는 학생에게도 심의부터 받으라고 답한다.
        board = f"가상 {ai_chat._LEAVE_BOARD}의 달빛 심의"
        cards = [
            {**RESULT["citations"][0], "article_path": f"제{n}조(가상 모임)", "snippet": snippet} for n, snippet in (
                (6, f"요양이 필요한 동안. {ai_chat._LEAVE_BOARD}"),  # 기간을 적은 항은 뺄 수 없다.
                (7, f"제7조(가상 모임) ① 별빛 쉼을 늘리는 절차\n② {board} 7\n1. 달빛 심의 7의 호\n③ 별빛 쉼의 끝\n"), (8, f"{board} 8\n② 달빛 심의 8의 모임"),
            )
        ]
        result = {**self.result, "citations": [*self.result["citations"], *cards]}
        for message, goes in (
            ("다쳐서 휴학 더 하고 싶은데 어떻게 해?", False), ("전역이 늦어져서 휴학 연장해야 하는데 어떻게 해?", False), ("아직 군대에 있는데 복학하래요", False),
            ("다쳐서 휴학 더 하려면 심의 받아야 해?", True), ("군휴학 연장하려면 위원회에 나가야 해?", True), ("휴학 더 하고 싶은데 어떻게 해?", True), ("육아휴학 연장 어떻게 해?", True),
            ("일반휴학 다 썼는데 다쳐서 휴학 더 하고 싶어. 어떻게 해?", True),  # 두 길 가운데 하나가 심의다.
        ):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertEqual([word in sent for word in ("달빛 심의 7", "7의 호", "달빛 심의 8", "8의 모임", "제8조(가상 모임)")], [goes] * 5)
                for kept in ("요양이 필요한 동안이다.", "제6조(가상 모임)", "① 별빛 쉼을 늘리는 절차\n", "③ 별빛 쉼의 끝"):
                    self.assertIn(kept, sent)
        self.assertEqual([citation["snippet"] for citation in result["citations"][1:]], [card["snippet"] for card in cards])  # 화면의 근거 카드는 그대로다.
        for message, asked in (("다쳐서 휴학 더 하려면 심의 받아야 해?", True), ("다쳐서 휴학 더 하고 싶은데 어떻게 해?", False)):
            with self.subTest(message=message):
                self.assertIs(ai_chat._LEAVE_BOARD_NOTE in user_text(result, message), asked)

    def test_a_student_still_in_service_who_is_told_to_return_learns_the_same(self):
        for message in ("아직 군대에 있는데 학교에서 복학하래요", "상병인데 휴학 기간 끝났다고 문자 왔어요"):
            with self.subTest(message=message):
                self.assertIn(f"\n\n{self.service}\n\n", user_text(self.result, message))
        for message in ("전역하고 나서 복학 신청하라는 연락이 왔어요", "휴학 기간 끝났다고 문자 왔어요"):
            with self.subTest(message=message):
                self.assertNotIn(self.note, user_text(self.result, message))

    def test_a_student_on_leave_for_a_child_learns_how_long_that_leave_lasts(self):
        # 이 휴학에는 심의로 늘리는 길이 없다. 풀이가 없으면 심의를 받으라고 답한다. 학기 수는 조문에서 읽으므로 규정이 바뀌면 따라 바뀐다.
        def kept(term, title="제5조(가상 쉼)"):
            return {**RESULT["citations"][0], "article_path": title, "snippet": f"3. 가상 별빛 쉼: 12학기\n4. 임신‧출산‧육아(가상 나이의 자녀): {term}\n5. 가상 달빛 쉼"}

        board = {**RESULT["citations"][0], "article_path": "제7조(가상 모임)", "snippet": f"제7조(가상 모임) ① 별빛 쉼을 늘리는 절차\n② {ai_chat._LEAVE_BOARD}의 달빛 심의"}
        for term in ("9학기", "11학기"):
            result, note = {**RESULT, "citations": [kept(term), board]}, ai_chat._CHILD_LEAVE_NOTE.format(term)
            self.assertEqual(note.count(term), 3)
            for message in (
                "육아휴학 연장 어떻게 해?", "육아휴학 다 썼는데 더 하려면 어떻게 해?", "육휴 연장 어떻게 해?", "출산휴학 늘리려면 어떻게 해?", "임신해서 쉬는데 더 쉬려면 어떻게 해?", "아이 낳고 쉬는데 더 쉬려면 어떻게 해?",
                "애 키우느라 쉬는데 더 쉬려면 어떻게 해?", "애기 때문에 휴학 더 하려면 어떻게 해?", "딸 때문에 휴학 더 하려면 어떻게 해?", "아들 때문에 휴학 더 하려면 어떻게 해?",
                *(f"{child} 어려서 휴학 더 하려면 어떻게 해?" for child in ("애 아직", "아이가", "아이는")), "아이를 돌보느라 휴학 더 하려면 어떻게 해?", "혼자 키우느라 쉬는데 더 쉬려면 어떻게 해?", "자녀가 어려서 휴학 더 하려면 어떻게 해?",
            ):
                with self.subTest(term=term, message=message):
                    sent = user_text(result, message)
                    self.assertTrue(sent.endswith(f"</질문>\n\n{note}\n\n{ai_chat.answer_format('ko')}"))
                    self.assertIn("① 별빛 쉼을 늘리는 절차", sent)
                    self.assertNotIn("달빛 심의", sent)
        for lang, message in (("en", "fictional: longer for my child"), ("zh", "虚构：育儿"), ("hi", "काल्पनिक: बच्चा")):
            with self.subTest(lang=lang):
                self.assertIn(note, user_text({**result, "search_words": "육아휴학 연장", "translated": "육아휴학을 더 할 수 있나요?\n육아휴학 연장"}, message, lang=lang))
        # 아이의 나이를 말했으면 조문에 적힌 아이인지부터 답하게 한다. 학생의 학년은 아이의 나이가 아니다.
        aged = f"육아휴학은 조문에 적힌 아이(가상 나이의 자녀)를 돌볼 때만 할 수 있다. 질문한 아이가 거기에 드는지부터 답한다. {note}\n\n"
        for asked in ("초등학교 4학년 아이 키우느라 육아휴학 중인데 더 하려면 어떻게 해?", "아이가 이제 3학년인데 육아휴학 연장 어떻게 해?", "초등학생 아이 때문에 육아휴학 연장 어떻게 해?", "중학생 아들 때문에 육아휴학 연장 어떻게 해?", "초3 아이 돌보느라 육아휴학 연장 어떻게 해?"):
            with self.subTest(message=asked):
                self.assertIn(f"</질문>\n\n{aged}", user_text(result, asked))
        for asked in ("4학년인데 육아휴학 연장 어떻게 해?", "저는 3학년이고 아이 때문에 육아휴학 연장 어떻게 해?", "딸이 7살인데 육아휴학 연장 어떻게 해?"):
            with self.subTest(message=asked):
                self.assertTrue(user_text(result, asked).endswith(f"</질문>\n\n{note}\n\n{ai_chat.answer_format('ko')}"))
        # 조문이 학년으로 적었고 질문에도 학년이 있으면 서버가 견준다. 조건만 적어 보냈더니 모델은 일곱 살 아이도 안 된다고 답했다.
        graded = {**RESULT, "citations": [{**kept("9학기"), "snippet": "4. 임신‧출산‧육아(초등 5학년 이하의 자녀): 9학기"}, board]}
        nine, age = ai_chat._CHILD_LEAVE_NOTE.format("9학기"), "초등 5학년 이하의 자녀"
        for child in (
            "초등학교 6학년 아이", "초6 딸", "초 6학년 딸", "아이가 이제 6학년인데", "중학생 아들", "아들이 중학교 가는데", "고2 딸", "딸이 12살인데",
            "13살 딸", "13살 먹은 딸", "중학교 1학년 아들", "고등학교 2학년 딸", "중학교 다니는 아들", "중학교 1학년 아들이 아픈데",
        ):
            with self.subTest(child=child):
                text = user_text(graded, f"{child} 때문에 육아휴학 연장 어떻게 해?")
                self.assertIn(f"</질문>\n\n{ai_chat._CHILD_TOO_OLD_NOTE.format(age)} {ai_chat._LEAVE_BOARD_NOTE}\n\n", text)
                self.assertNotIn(nine, text)
                self.assertIn("달빛 심의", text)
        for child in (
            "초등학교 5학년 아이", "초1 아들", "아이가 2학년인데", "딸이 7살인데", "중학생 아들 말고 초등 1학년 딸",
            "올해 초 6월에 낳은 아이", "딸 키우는 6학년인데 아이", "19살인데 아이", "고등학교 마치고 낳은 아이",  # 학생의 나이와 학년, 달
        ):
            with self.subTest(child=child):
                self.assertTrue(user_text(graded, f"{child} 때문에 육아휴학 연장 어떻게 해?").endswith(f"</질문>\n\n{nine}\n\n{ai_chat.answer_format('ko')}"))
        self.assertIn(f"{ai_chat._CHILD_AGE_NOTE.format(age)} {nine}", user_text(graded, "초등학생 아이 때문에 육아휴학 연장 어떻게 해?"))
        # 아직 그 학년이 아닌 아이를 벌써 큰 아이로 읽고 더 쉴 수 없다고 적어 보냈다.
        for child in (
            "아이가 곧 초등학교 6학년이 되는데", "내년에 초등학교 6학년 되는 아이", "아이가 내년에 초등학교 6학년인데", "내후년에 초등학교 6학년인 아이", "다음 달에 초등학교 6학년인 아이", "초등학교 6학년 올라가는 아이", "초등학교 6학년이 될 아이", "초등학교 6학년 예정인 아이",
        ):
            with self.subTest(child=child):
                text = user_text(graded, f"{child} 때문에 육아휴학 연장 어떻게 해?")
                self.assertIn(f"</질문>\n\n{ai_chat._CHILD_AGE_NOTE.format(age)} {nine}\n\n", text)
                self.assertNotIn("보다 커서", text)
        # 아픈 사람이 아이인지 학생인지
        for asked in ("아기가 아파서 휴학 더 하려면 어떻게 해?", "딸이 많이 아파서 휴학 더 하려면 어떻게 해?", "애가 입원해서 휴학 더 하려면 어떻게 해?"):
            with self.subTest(message=asked):
                self.assertIn(f"</질문>\n\n{ai_chat._CHILD_IS_ILL_NOTE.format(' 조문에 적힌 아이(가상 나이의 자녀)일 때만 할 수 있다.')} {note}\n\n", user_text(result, asked))
        for asked in ("아이 낳고 아파서 휴학 더 하려면 어떻게 해?", "아이를 돌보다 다쳐서 휴학 더 하려면 어떻게 해?"):
            with self.subTest(message=asked):
                self.assertNotIn("아픈 아이를 돌보려고", user_text(result, asked))
        # 아이의 일이 아닌데 글자만 같은 말. 이 풀이가 붙으면 자격증을 따려는 학생에게 육아휴학을 답하고, 심의를 적은 항까지 뺀다.
        for asked in ("자격증 딸 때까지 휴학 더 하려면 어떻게 해?", "영어 실력 키우려고 휴학 더 하려면 어떻게 해?", "가게를 키우느라 휴학 더 하려면 어떻게 해?", "취업 준비하느라 애를 먹어서 휴학 더 하려면 어떻게 해?", "발목이 다 낳을 때까지 휴학 더 하려면 어떻게 해?", "병이 낳지 않아서 휴학 더 하려면 어떻게 해?", "아이디어 공모전 때문에 휴학 더 하려면 어떻게 해?", "면허를 딸 거라 휴학 더 하려면 어떻게 해?"):
            with self.subTest(message=asked):
                self.assertNotIn("육아휴학이고", user_text(result, asked))
                self.assertIn("달빛 심의", user_text(result, asked))
        for asked in ("육아휴학 더 하려면 심의 받아야 해?", "육아휴학 연장하려면 위원회에 나가야 해?"):
            with self.subTest(message=asked):
                self.assertIn(f"{note} {ai_chat._LEAVE_BOARD_NOTE}\n\n", user_text(result, asked))
                self.assertIn("달빛 심의", user_text(result, asked))
        # 대학원생과 일반휴학을 물은 학생, 더 쉬려는 것이 아닌 질문, 자녀마다 따로 세는지 물은 질문에는 붙이지 않는다.
        for message in ("대학원생인데 육아휴학 연장 어떻게 해?", "육아휴학 끝나고 일반휴학 더 하려면 어떻게 해?", "육아휴학 끝나고 일반 휴학 더 하려면 어떻게 해?", "육아휴학 신청 어떻게 해?", "둘째 때문에 육아휴학 또 하려면 어떻게 해?"):
            with self.subTest(message=message):
                self.assertNotIn("육아휴학이고", user_text(result, message))
        self.assertNotIn("육아휴학이고", user_text({**result, "translated": "육아휴학을 더 할 수 있나요?\n육아휴학 연장", "search_words": "육아휴학 연장"}, "I'm a Master's student. Longer?", lang="en"))
        # 그 기간을 적은 조문이 함께 가지 않으면 학기 수를 알 수 없다.
        for citations in ([board], [kept("가상 별빛이 뜨는 동안"), board]):
            with self.subTest(citations=len(citations)):
                self.assertNotIn("육아휴학이고", user_text({**RESULT, "citations": citations}, "육아휴학 연장 어떻게 해?"))
        with patch.object(ai_chat, "is_open_case", return_value=True):  # 규정이 정한 일이라 열어 두지 않는다.
            self.assertFalse(ai_chat._leaves_it_open(result, "육아휴학 한 학기 더 돼?"))

    def test_each_word_for_an_illness_means_the_leave_for_illness(self):
        for why in ("질병으로", "진단서 받아서", "병원에 다녀서", "입원해서", "수술해서", "치료하느라", "요양하려고", "재활하느라", "회복이 늦어서", "아파서", "아프니까", "아픈데", "다쳐서", "다친 뒤에", "다쳤는데",
                    "팔이 부러져서", "팔이 부러졌는데", "부러진 팔로", "부상으로", "골절이라서", "사고가 나서", "의사 선생님이 말려서", "주치의가 말려서", "디스크라서", "우울해서", "공황이 와서", "병이 나서", "병을 고치려고", "병에 걸려서",
                    "암이 도져서", "암을 고치려고", "암에 걸려서", "몸이 안 좋아서", "수면장애라서", "전치 9주라서"):
            with self.subTest(why=why):
                self.assertIn(f"\n\n{self.illness}\n\n", user_text(self.result, f"{why} 휴학 더 하려면 어떻게 해?"))
        for why in (*(f"병원 {work} 하려고" for work in ("일", "알바", "아르바이트", "근무", "취업 준비", "실습", "인턴", "봉사")), "요양병원에서 일하려고", "재활용 공모전에 나가려고", "옷을 사고팔려고", "영어 전치사 공부하려고"):
            with self.subTest(why=why):
                self.assertNotIn(self.note, user_text(self.result, f"{why} 휴학 더 하려면 어떻게 해?"))

    def test_the_rule_decides_the_matter_so_the_answer_need_not_leave_it_open(self):
        # 단정하지 말라는 지침이 함께 가면 「골절이 사유인지는 적혀 있지 않습니다」를 붙인다.
        for message, is_open in (("골절됐는데 휴학 한 학기 더 돼?", False), ("군휴학 연장돼?", False), ("가상 보름달 때문에 휴학 한 학기 더 돼?", True)):
            with self.subTest(message=message), patch.object(ai_chat, "is_open_case", return_value=True):
                self.assertIs(ai_chat._leaves_it_open(self.result, message), is_open)

    def test_no_note_for_another_leave_or_another_question(self):
        for message in ("휴학 더 하고 싶은데 어떻게 해?", "다쳐서 휴학하고 싶은데 어떻게 해?", "군대 갔다 왔는데 휴학 더 하려면 어떻게 해?", "육아휴학 연장 어떻게 해?", "석사과정인데 아파서 휴학 더 하려면?",
                        "장애가 있는데 휴학 더 하려면 어떻게 해?", "다쳐서 휴학했는데 기숙사 연장돼?", "질병휴학 하려면 서류 추가로 내야 해?", "공익사업 일 때문에 휴학 더 하려면 어떻게 해?", *(f"{who} 군대 가서 제가 가게를 봐야 하는데 휴학 더 돼?" for who in ("동생이", "형이", "오빠가", "남친이", "아들이", "친구가", "남편이")), *(f"동생이 {what} 제가 가게를 봐야 하는데 휴학 더 돼?" for what in ("입대해서", "군 복무 중이라", "전역할 때까지", "제대할 때까지")), "남자 친구 전역까지 휴학 더 하고 싶어"):
            with self.subTest(message=message):
                self.assertNotIn(self.note, user_text(self.result, message))
        self.assertNotIn(self.note, user_text(RESULT, "다쳐서 휴학 더 하고 싶은데 어떻게 해?"))  # 그 기간을 적은 조문이 없다.

    def test_words_that_only_look_like_illness_or_service_are_a_general_leave(self):
        # 가족이 아파서 쉬는 휴학은 질병휴학이 아니다. 「제대로」, 「편입대학」, 「수영장」, 「사고 싶어서」도 병이나 군복무가 아니다.
        result = {**self.result, "citations": [{**self.result["citations"][0], "snippet": f"{ai_chat._NEEDED_TERM}한 동안. {ai_chat._LEAVE_USED_UP}"}]}
        for message in ("엄마가 많이 아프셔서 휴학 더 하려면 어떻게 해?", "할머니 간병 때문에 휴학 더 하고 싶은데 어떻게 해?", "아버지 수술 때문에 병원에 있느라 휴학 더 하려면 어떻게 해?", "제대로 쉬고 싶어서 휴학 더 하려면 어떻게 해?", "편입대학 준비하려고 휴학 더 하려면 어떻게 해?",
                        "수영장 알바하려고 휴학 더 하려면 어떻게 해?", "노트북 사고 싶어서 휴학 더 하고 일하려면 어떻게 해?", "공익광고 공모전 때문에 휴학 더 하려면 어떻게 해?", "질병휴학 말고 일반휴학 더 하려면 어떻게 해?", "이병헌 팬이라 촬영장 따라가려고 휴학 더 하려면 어떻게 해?", *(f"공익{what} 일 때문에 휴학 더 하려면 어떻게 해?" for what in ("재단", "법인", "단체", "활동", "캠페인")), "금은보화병이라는 책을 쓰려고 휴학 더 하려면 어떻게 해?"):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertNotIn(self.note, sent)
                self.assertIn(ai_chat._MORE_LEAVE_NOTE, sent)
        sent = user_text(result, "아이가 아파서 휴학 더 하려면 어떻게 해?")  # 육아휴학일 수 있다.
        self.assertNotIn(ai_chat._MORE_LEAVE_NOTE, sent)
        self.assertNotIn(self.note, sent)


class LeaveCountNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 별빛 휴학은 통산하여 보름달 여섯 번을 넘지 못한다."}]}
    note = ai_chat._HOW_MANY_LEAVES_NOTE + "\n\n"

    def test_a_question_about_the_number_of_leaves_learns_what_the_rule_counts(self):
        for message in ("휴학 몇 번까지 할 수 있어?", "휴학 횟수 제한 있어?", "휴학 두 번 해도 돼?", "몇 번까지 휴학할 수 있어?", "학교 쉬는 거 몇 번까지 돼?", "휴학몇번까지가능?",
                        "휴학은 한 번만 돼?", "휴학 여섯 번 가능?", "졸업할 때까지 휴학 몇 번 할 수 있어?", "20학번인데 휴학 몇 번까지 돼?", "군대 갔다 왔는데 일반휴학 몇 번까지 돼?", "군휴학 빼고 휴학 몇 번까지 돼?", "공익사업 하려고 휴학 몇 번까지 돼?"):
            with self.subTest(message=message):
                self.assertTrue(user_text(self.result, message).endswith(f"</질문>\n\n{self.note}{ai_chat.answer_format('ko')}"))
        for lang, message in (("en", "fictional: how many?"), ("zh", "虚构：几次？"), ("hi", "काल्पनिक: कितनी बार?")):
            with self.subTest(lang=lang):
                asked = {"search_words": "휴학 횟수", "translated": "휴학은 몇 번까지 할 수 있나요?\n휴학 횟수"}
                self.assertIn(self.note, user_text({**self.result, **asked}, message, lang=lang))
        # 학기 수는 적지 않는다. 규정이 바뀌면 틀린 말이 된다.
        self.assertNotRegex(ai_chat._HOW_MANY_LEAVES_NOTE, r"\d")

    def test_no_note_when_something_else_is_counted(self):
        for message in ("휴학 몇 학기까지 돼?", "한 학기에 수업 몇 번 쉴 수 있어?", "휴학하고 재수강 몇 번까지 돼?", "휴학하면 등록금 몇 번에 나눠 내?", "군휴학 몇 번 할 수 있어?", "가상 달빛 열람 몇 번까지 돼?",
                        "군대 때문에 휴학 몇 번까지 돼?", "수술 때문에 휴학 두 번째인데 또 돼?", "휴학하면 재입학 몇 번까지 돼?", "학고 두번 휴학가능?", "휴학 두 번 하면 장학금 못 받아?", "두 번째 휴학은 언제까지 신청해?"):
            with self.subTest(message=message):
                self.assertNotIn(self.note, user_text(self.result, message))
        self.assertNotIn(self.note, user_text(RESULT, "휴학 몇 번까지 할 수 있어?"))  # 통산 한도를 적은 조문이 없다.


class GeneralLeaveNameTests(unittest.TestCase):
    article = "가상 쉼은 제28조제1항제1호에 따라 휴학기간이 만료된 이후로도 달빛 모임이 정하면 늘린다."
    named = article.replace("제1호에", "제1호(일반휴학)에")

    def result(self, snippet=article, **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "snippet": snippet}]}

    def test_the_article_names_the_leave_when_the_question_is_about_another(self):
        for message in ("육아휴학 다 썼는데 더 돼?", "석사과정인데 휴학 연장돼?", "창업휴학 연장"):
            with self.subTest(message=message):
                self.assertIn(self.named, user_text(self.result(), message))

    def test_a_foreign_answer_gets_the_name_in_stronger_words(self):
        # 이름만 적으면 영어와 중국어 답은 육아휴학도 더 늘릴 수 있다고 거꾸로 읽었다.
        named = self.article.replace("제1호에 따라 ", "제1호(일반휴학만 해당)에 따라 일반휴학의 ")
        for lang, message, asked in (("en", "fictional: longer?", "육아휴학을 더 할 수 있나요?"), ("en", "I'm a master's student", "휴학을 더 할 수 있나요?"), ("zh", "我是硕士生", "휴학을 더 할 수 있나요?")):
            with self.subTest(message=message, asked=asked):
                self.assertIn(named, user_text(self.result(search_words="휴학 연장", translated=f"{asked}\n휴학 연장"), message, lang=lang))
        self.assertIn(self.article, user_text(self.result(search_words="휴학 연장", translated="휴학을 더 할 수 있나요?\n휴학 연장"), "fictional: longer?", lang="en"))

    def test_other_questions_and_articles_stay_as_they_are(self):
        self.assertIn(self.article, user_text(self.result(), "휴학 더 하고 싶은데 어떻게 해?"))
        for snippet in ("가상 쉼은 제28조제1항제1호에 따른다.", "가상 쉼은 제28조제1항제2호에 따라 휴학기간이 만료된 이후로도 늘린다."):
            with self.subTest(snippet=snippet):
                self.assertIn(snippet, user_text(self.result(snippet), "육아휴학 다 썼는데 더 돼?"))


class EnrolledNoteTests(unittest.TestCase):
    note = ai_chat._ENROLLED_NOTE + "\n\n"

    @staticmethod
    def found(snippet="가상의 겨울놀이는 재적생으로서 원하는 자가 한다.", **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "snippet": snippet}]}

    def test_the_note_is_sent_when_a_student_on_leave_asks_and_the_article_says_enrolled(self):
        for message in (
            "휴학생도 가상 겨울놀이 돼?", "휴학 중인데 가상 겨울놀이 해도 돼?", "복학 전에 가상 겨울놀이 먼저 해도 돼?",
            # 풀어 쓴 말도 휴학으로 읽는다. 붙여 써도 같다.
            "학교 쉬고 있는데 가상 겨울놀이 해도 돼?", "이번 학기 쉬는데 가상 겨울놀이 돼?", "학교쉬고있는데가상겨울놀이해도돼?",
        ):
            with self.subTest(message=message):
                sent = user_text(self.found(), message)
                self.assertTrue(sent.endswith(f"</질문>\n\n{self.note}{ai_chat.answer_format('ko', markdown=False)}"))
        self.assertNotRegex(ai_chat._ENROLLED_NOTE, r"\d")

    def test_no_note_without_the_word_in_the_question_or_in_the_article(self):
        for result, message in (
            (self.found(), "가상 겨울놀이 해도 돼?"),
            (self.found(), "학교 쉬는 시간에 가상 겨울놀이 해도 돼?"),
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
                # 검색어 줄에서 빠진 말은 옮긴 질문 줄에서 읽는다.
                both = {"search_words": "가상 겨울놀이", "translated": "복학하기 전에 가상 겨울놀이를 할 수 있나요?\n가상 겨울놀이"}
                self.assertIn(self.note, user_text(self.found(**both), message, lang=lang))

    def test_the_letters_inside_another_word_are_not_about_leave(self):
        # 「중복학점」과 「반복학습」에는 「복학」이라는 글자가 들어 있다. 그 질문에 휴학생의 자격을 답했다.
        for message in ("가상 겨울놀이도 중복학점 인정돼?", "반복학습하려고 가상 겨울놀이 또 해도 돼?", "반복학점 때문에 가상 겨울놀이 해도 돼?", "중복학기에 가상 겨울놀이 돼?"):
            with self.subTest(message=message):
                self.assertNotIn(self.note, user_text(self.found(), message))
                self.assertNotIn(self.note, user_text(self.found(search_words=message), "fictional: twice?", lang="en"))
        for message in ("일반복학하면 가상 겨울놀이 돼?", "제대하고 바로 복학인데 가상 겨울놀이 돼?", "휴복학 사이에 가상 겨울놀이 돼?", "중복학점 때문에 휴학 중에 가상 겨울놀이 해도 돼?"):
            with self.subTest(message=message):
                self.assertIn(self.note, user_text(self.found(), message))

    def test_both_notes_can_be_sent_together(self):
        result = found(CHANGE)
        result["citations"].append({**RESULT["citations"][0], "snippet": "가상의 겨울놀이는 재적생으로서 원하는 자가 한다."})
        self.assertIn(f"</질문>\n\n{NOTE}{self.note}답 형식:", user_text(result, "휴학생인데 수강 취소는 언제까지 할 수 있어?"))


class CreditNoteTests(unittest.TestCase):
    """교양과 전공이 몇 학점인지, 복수전공 지원자를 몇 점부터 뽑는지, 언제부터 지원할 수 있는지 물은 질문에 붙이는 한 줄을 확인한다."""

    NOTES = {"전공": ai_chat._MAJOR_CREDITS_NOTE, "교양": ai_chat._GENERAL_CREDITS_NOTE, "선발": ai_chat._SELECTION_NOTE, "언제부터": ai_chat._FROM_WHEN_NOTE}
    MAJOR = ("제4조(전공과목의 이수) ②", "가상 전공과목은 별표에서 정한 최소 학점 이상을 듣는다.")
    GENERAL = ("제5조(교양과목의 이수)", "가상 학생은 학문기초 교과목을 모두 이수하고, 그 밖의 교양을 77학점 이상 듣는다. 다만, 별빛학과는 예외로 한다.")
    CHOSEN = ("제6조(신청 및 선발절차)", "지원자가 정원을 넘으면 가상 점수로 뽑는다.")
    ELIGIBLE = ("제7조(지원 자격)", "가상 복수전공 지원자격은 77개 학기 이상 이수자로 한다.")

    @staticmethod
    def found(*articles, **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "article_path": path, "snippet": snippet} for path, snippet in articles]}

    def sent(self, result, message, **options):
        text = user_text(result, message, **options).split("</질문>\n\n")[1]
        return [name for name, note in self.NOTES.items() if f"{note}\n\n" in text]

    def test_each_note_goes_with_its_own_question(self):
        every = self.found(self.MAJOR, self.GENERAL, self.CHOSEN, self.ELIGIBLE)
        for expected, messages in (
            (["전공"], ("전공 몇 학점 들어야 해?", "달빛공학과 전공학점 얼마나 채워야 돼?", "졸업하려면 전공 몇 학점 들어야 해?", "전공 이수학점", "졸업학점 중에 전공은 몇 학점이야?")),
            (["교양"], ("교양 몇 학점 들어야 해?", "달빛공학전공인데 졸업하려면 교양 몇 학점 필요해?", "교양 필요 학점")),
            (["전공", "교양"], ("전공이랑 교양 각각 몇 학점 들어야 해?", "졸업하려면 교양 전공 몇 학점씩 들어야 해?")),
            (["선발"], ("복수전공 신청하려면 평점 몇 이상이어야 해?", "복전 컷 몇 점이야?", "부전공 지원자가 많으면 어떻게 뽑아?")),
            (["언제부터"], ("복수전공 언제부터 신청해?", "이중전공은 몇 학년부터 할 수 있어?", "연계전공 언제부터 들을 수 있어?", "전공을 하나 더 하고 싶은데 언제부터 돼?", "복수전공은몇학기부터신청해?", "부전공 2학년부터야?")),
            ([], (OTHER, "졸업하려면 뭐 해야 돼?", "총 몇 학점 들어야 해?", "전공필수 안 들으면 졸업 못 해?", "교양필수 안 들으면 졸업 못 해?", "복수전공 몇 학점 들어야 해?",
                  "한 학기에 전공 몇 학점 들어야 해?", "복수전공 신청 언제 해?", "복수전공은 누가 신청해?", "전공 배정은 언제부터 돼?", "복수전공 졸업하려면 평점 몇 이상?", "달빛 동아리 지원자가 많으면 어떻게 뽑아?",
                  "부전공 신청할 때 평점 어떻게 계산해?")),
        ):
            for message in messages:
                for markdown in (False, True):
                    with self.subTest(message=message, markdown=markdown):
                        self.assertEqual(self.sent(every, message, markdown=markdown), expected)

    def test_no_note_without_the_article_it_explains(self):
        plain = ("제5조(교양과목의 이수)", "가상 학생은 교양을 77학점 이상 듣는다.")
        for articles, message in (((self.GENERAL, self.CHOSEN), "전공 몇 학점 들어야 해?"), ((self.MAJOR, self.CHOSEN, plain), "교양 몇 학점 들어야 해?"),
                                  ((self.MAJOR, self.GENERAL), "복전 컷 몇 점이야?"), ((self.MAJOR, self.GENERAL, self.CHOSEN), "복수전공 언제부터 신청해?")):
            with self.subTest(message=message):
                self.assertEqual(self.sent(self.found(*articles), message), [])

    def test_the_notes_hold_no_number_from_the_rules(self):
        # 규정의 숫자를 적어 두면 개정될 때 틀린 말이 된다.
        for name, note in self.NOTES.items():
            with self.subTest(name=name):
                self.assertNotRegex(note, r"\d")

    def test_a_foreign_question_is_judged_by_its_korean_search_words(self):
        every = self.found(self.MAJOR, self.GENERAL, self.CHOSEN)
        for lang, message in (("en", "fictional: how many?"), ("zh", "虚构：多少？"), ("hi", "काल्पनिक: कितने?")):
            for words, expected in (("졸업 전공 학점", ["전공"]), ("졸업 교양 학점", ["교양"]), ("전공 학점 교양 학점 졸업 요건", ["전공", "교양"]), ("복수전공 신청 평점", ["선발"]), ("가상 달빛", [])):
                with self.subTest(lang=lang, words=words):
                    self.assertEqual(self.sent({**every, "search_words": words}, message, lang=lang), expected)
            # 언제부터인지 묻는 말은 검색어 줄에서 빠지곤 한다. 옮긴 질문 줄에서 읽는다.
            translated = {"search_words": "복수전공 신청 시기", "translated": "복수전공은 언제부터 신청할 수 있나요?\n복수전공 신청 시기"}
            self.assertEqual(self.sent({**self.found(self.CHOSEN, self.ELIGIBLE), **translated}, message, lang=lang), ["언제부터"])


class SeasonCreditsNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 계절수업에서 취득할 수 있는 학점은 5학점까지로 한다."}]}

    def test_more_credits_than_the_article_allows_are_compared_by_the_server(self):
        for message, count in (("겨울 계절학기에 8학점 들어도 돼?", 8), ("여름방학에 6학점 들을 수 있어?", 6), ("계절학기12학점가능?", 12)):
            with self.subTest(message=message):
                note = f"물은 {count}학점은 한 번의 계절수업에서 딸 수 있는 5학점보다 많다.\n\n"
                self.assertTrue(user_text(self.result, message).endswith(f"</질문>\n\n{note}{ai_chat.answer_format('ko')}"))
        asked = {"search_words": "계절학기 학점", "translated": "겨울 계절학기에 8학점을 들을 수 있나요?\n계절학기 학점"}
        self.assertIn("물은 8학점은", user_text({**self.result, **asked}, "fictional: eight in winter?", lang="en"))
        # 옮긴 한국어에 학점이 없으면 원래 질문에서 읽는다.
        bare = {**self.result, "search_words": "계절학기 학점", "translated": "계절학기에는 몇 학점까지 들을 수 있나요?\n계절학기 학점"}
        for lang, message in (("en", "Can I take 8 credits in the fictional winter session?"), ("zh", "虚构寒假学期能选8个学分吗？"), ("hi", "काल्पनिक विंटर सेमेस्टर में 8 क्रेडिट?"),
                              ("en", "I'm a first-year. May I take an 8-credit load this fictional winter?"), ("zh", "虚构：我是一年级，今年寒假可以修8学分吗？")):
            with self.subTest(lang=lang):
                self.assertIn("물은 8학점은", user_text(bare, message, lang=lang))
        for lang, message in (
            ("en", "Can I take 8 credits over both fictional sessions?"), ("en", "I am 8 credits short, can I take them in the fictional summer session?"),
            ("zh", "虚构：暑假和寒假一共能选8学分吗？"), ("hi", "काल्पनिक: समर और विंटर मिलाकर 8 क्रेडिट?"), ("en", "Can I take 5 credits in the fictional session?"),
            ("en", "I took 8 credits. Can I join the fictional summer session?"), ("en", "Do I need 8 credits for the fictional summer session?"), ("zh", "虚构：我上学期修了8学分，寒假能上课吗？"), ("hi", "काल्पनिक: इस सेमेस्टर में 8 क्रेडिट लिए, समर सेमेस्टर?"),
        ):
            with self.subTest(lang=lang, message=message):
                self.assertNotIn("물은 ", user_text(bare, message, lang=lang))

    def test_nothing_is_compared_when_it_is_not_clear_what_was_asked(self):
        for message in (
            "계절학기에 5학점 들어도 돼?", "계절학기에 3학점만 들어도 돼?",  # 한도 안이면 적지 않는다.
            "다음 학기에 8학점 들어도 돼?", "계절학기 8학점 듣고 봄에 12학점 들어도 돼?", "계절학기 들으면 봄에 18학점 못 들어?", "계절학기에 8학점짜리 과목 있어?",
            "방학 때 가상 현장실습 8학점 돼?", "계절학기에 가상 사회봉사 포함해서 7학점 들어도 돼?",  # 한도에 들지 않는 과목이다.
            "여름 겨울 계절학기 합쳐서 10학점 들을 수 있어?", "계절 두 번 들으면 10학점 되는 거지?", "1년 동안 계절학기로 10학점까지 돼?",
            "계절학기로 8학점 채워서 졸업할 수 있어?", "타대 계절학기 8학점 들으면 학점 인정돼?", "다른 대학교 계절학기에서 8학점 들어도 돼?",  # 다른 대학의 계절학기에는 이 한도가 적혀 있지 않다.
            # 이미 들었거나 정규학기에 듣는 학점이다. 견주면 들을 수 있는 계절학기를 못 듣는다고 답하게 된다.
            "이번 학기에 8학점만 들었는데 계절학기 들을 수 있어?", "8학점 들었는데 계절학기도 돼?", "계절학기 신청하려면 8학점 들어야 해?", "지금 8학점 신청했는데 겨울방학에 수업 더 들을 수 있어?", "계절학기 학점도 8학점 기준에 들어가?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("물은 ", user_text(self.result, message))
        self.assertNotIn("물은 ", user_text(RESULT, "겨울 계절학기에 8학점 들어도 돼?"))  # 한도를 적은 조문이 없다.

    def test_a_compared_question_is_not_called_open(self):
        # 까닭을 대고 물으면 「적혀 있지 않으면 단정하지 말라」는 글이 간다. 한도와 견주어 적은 질문에는 보내지 않는다.
        citation = self.result["citations"][0]
        result = {**self.result, "citations": [{**citation, "snippet": f"{citation['snippet']} 부득이한 사유가 있으면 가상 학장이 따로 정한다."}]}
        for message, is_open in (("가상 여행 때문에 계절학기에 8학점 들어도 돼?", False), ("가상 여행 때문에 계절학기에 4학점 들어도 돼?", True)):
            with self.subTest(message=message):
                self.assertTrue(ai_chat.is_open_case(message, result["citations"]))
                system, user = (sent["content"] for sent in ai_chat.build_messages(result, message))
                self.assertEqual(system != ai_chat.SYSTEM_PROMPT, is_open)
                self.assertEqual(user.endswith(ai_chat.OPEN_CASE_FORMATS["ko"]), is_open)
                self.assertEqual("물은 8학점은" in user, not is_open)


class SeasonMarkTests(unittest.TestCase):
    """휴학생이 물으면, 재적생이 들을 수 있다고 적은 계절수업의 조문에는 그 말 바로 뒤에 휴학생도 든다고 적어 보낸다."""

    MARKED = "① 겨울놀이는 본교 재적생(휴학생 포함)으로서 원하는 자가 한다.\n② 가상 재적생으로 보는 때는 따로 정한다."
    SEASON = {
        **RESULT["citations"][0],
        "section": "제9장 가상 운영 제2절 계절수업",
        "article_path": "제3조(가상 겨울놀이)",
        "snippet": "제3조(가상 겨울놀이) " + MARKED.replace("(휴학생 포함)", ""),
    }
    ON_LEAVE = "휴학생도 가상 겨울놀이 돼?"

    def found(self, *others, **changed):
        return {**RESULT, "citations": [{**self.SEASON, **changed}, *others]}

    def test_the_article_itself_says_that_a_student_on_leave_is_enrolled(self):
        for message in (self.ON_LEAVE, "복학 전에 가상 겨울놀이 먼저 해도 돼?", "휴학 중인데 가상 겨울놀이는 언제 해?"):
            for markdown in (False, True):
                with self.subTest(message=message, markdown=markdown):
                    result = self.found()
                    sent = ai_chat.build_messages(result, message, markdown=markdown)
                    self.assertIn(self.MARKED, sent[1]["content"])
                    # 그 말 말고는 아무것도 달라지지 않는다. 답 형식 위의 풀이도 그대로 간다.
                    with patch.object(ai_chat, "_mark_enrolled", lambda citation, snippet: snippet):
                        plain = ai_chat.build_messages(result, message, markdown=markdown)
                    sent[1]["content"] = sent[1]["content"].replace("(휴학생 포함)", "")
                    self.assertEqual(sent, plain)
                    self.assertIn(f"</질문>\n\n{ai_chat._ENROLLED_NOTE}\n\n답 형식:", sent[1]["content"])
                    # 화면의 근거 카드는 이 조문을 쓴다. 원문 그대로여야 한다.
                    self.assertEqual(result, self.found())

    def test_nothing_is_written_when_it_would_not_be_true_or_was_not_asked(self):
        snippet = self.SEASON["snippet"]
        for changed, message in (
            ({}, "가상 겨울놀이 해도 돼?"),
            ({"section": "제9장 가상 운영 제3절 가상 견학"}, self.ON_LEAVE),
            ({"section": None}, self.ON_LEAVE),
            ({"snippet": "가상 겨울놀이는 재학생이 한다."}, self.ON_LEAVE),
            # 규정이 바뀌어 휴학생을 빼면 그 말은 규정과 어긋난다.
            ({"snippet": f"{snippet} 다만, 휴학생은 제외한다."}, self.ON_LEAVE),
            ({"snippet": f"{snippet}\n③ 휴학 중인 자는 신청할 수 없다."}, self.ON_LEAVE),
            ({"snippet": f"{snippet}\n③ 휴학생은 수강할 수 없다."}, self.ON_LEAVE),
        ):
            with self.subTest(changed=changed, message=message):
                self.assertNotIn("휴학생 포함", user_text(self.found(**changed), message))

    def test_only_the_season_article_is_marked(self):
        other = {**RESULT["citations"][0], "snippet": "가상의 별빛견학은 재적생으로서 원하는 자가 한다."}
        sent = user_text(self.found(other), self.ON_LEAVE)
        self.assertIn(self.MARKED, sent)
        self.assertIn(other["snippet"], sent)

    def test_a_foreign_question_is_judged_by_its_korean_search_words(self):
        for lang, message in (("en", "fictional: on leave?"), ("zh", "虚构：休学？"), ("hi", "काल्पनिक: छुट्टी?")):
            with self.subTest(lang=lang):
                self.assertIn(self.MARKED, user_text({**self.found(), "search_words": "휴학 중 가상 겨울놀이"}, message, lang=lang))
                self.assertNotIn("휴학생 포함", user_text({**self.found(), "search_words": "가상 겨울놀이"}, message, lang=lang))


class ExtraFeeNoteTests(unittest.TestCase):
    """학기를 더 다니는 학생이 낼 등록금을, 신청한 학점과 조문의 줄을 견주어 적은 한 줄을 확인한다. 조문의 값은 모두 지어낸 것이다."""

    FEE = (
        "제5조(가상 등록금) ④",
        "④ 11학기 이상(가상건축학전공은 13학기) 등록을 하고자 하는 자는 다음과 같이 낸다.\n1. 2학점부터 5학점까지는 당해 학기 등록금의 9분의 2\n2. 6학점부터 8학점까지는 당해 학기 등록금의 7분의 3\n3. 9학점 이상은 당해 학기 등록금의 전액",
    )

    @classmethod
    def found(cls, *articles, **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "article_path": path, "snippet": snippet} for path, snippet in articles or (cls.FEE,)]}

    def test_the_share_is_read_from_the_row_the_credits_fall_in(self):
        # 「9학기째, 5학점만 남았는데 전액 내야 해?」에 여섯 번 가운데 네 번 전액이라고 답했다(2027-01-01 실제 모델). 값은 조문에서 읽는다.
        for message, term, credits, share in (
            ("11학기째인데 5학점만 들으면 등록금 얼마야?", 11, 5, "9분의 2"), ("11학기째인데 6학점 신청하면 등록금 얼마 내?", 11, 6, "7분의 3"), ("12학기째고 8학점만 남았는데 학비 전액 내야 해?", 12, 8, "7분의 3"),
            ("11학기째인데 9학점 들으면 등록금 다 내?", 11, 9, "전액"), ("11학기인데 15학점 들으면 수업료 얼마야?", 11, 15, "전액"), ("13학기째 가상건축학전공인데 2학점이면 등록금 얼마야?", 13, 2, "9분의 2"),
            ("11학기째에 3학점 넣으면 9분의 2만 내면 돼?", 11, 3, "9분의 2"),
        ):
            with self.subTest(message=message):
                note = f"{term}학기째는 신청한 학점에 따라 낸다. {credits}학점을 신청하면 등록금의 {share}이다(제5조 제4항). 이것을 먼저 답한다.\n\n"
                self.assertIn(note, user_text(self.found(), message))
        asked = self.found(search_words="11학기 등록금", translated="이번이 11학기이고 5학점만 남았는데 등록금을 전액 내야 하나요?\n11학기 등록금")
        self.assertIn("5학점을 신청하면 등록금의 2/9이다", user_text(asked, "fictional: my 11th semester, full tuition?", lang="hi"))  # 외국어 답에는 분수를 이렇게 보낸다.

    def test_only_the_row_for_the_asked_credits_is_sent(self):
        # 모든 줄을 보내면 풀이를 받고도 「9학점부터 9학점까지는 2분의 1」로 시작하거나, 건축학전공 학생에게 3분의 1이라고 답했다.
        rows = self.FEE[1].split("\n")
        for message, kept in (
            ("11학기째인데 5학점만 들으면 등록금 얼마야?", rows[1:2]), ("11학기째인데 15학점 들으면 등록금 얼마야?", rows[3:]), ("가상건축학전공 11학기째인데 5학점만 넣으면 등록금 얼마야?", []), ("11학기째인데 등록금 얼마야?", rows[1:]),
        ):
            with self.subTest(message=message):
                sent = user_text(self.found(), message)
                self.assertIn(rows[0], sent)
                self.assertEqual([row for row in rows[1:] if row in sent], kept)

    def test_without_the_credits_the_least_and_the_most_are_told(self):
        # 이 글이 없으면 「9학기 등록금 전액 내나요?」에 네 번 모두 전액이라고 답하고, 「10학기째」를 10학점으로 읽었다(2027-01-01 실제 모델). 네 줄은 다 보낸다.
        rows = self.FEE[1].split("\n")[1:]
        for message, term in (
            *((f"11학기째인데 {asked}", 11) for asked in (
                "등록금 얼마야?", "등록금 전액 내나요?", "등록금 전부 내?", "등록금 다 내야 돼?", "학비 다 낸다던데 맞아?", "등록금 반만 내?", "등록금 반값이야?", "등록금 절반이야?", "학비 9분의 2야?", "학비 줄어들어?", "등록금 줄여 줘?",
                "등록금 깎아줘?", "등록금 덜 내?", "학비 적게 나와?", "등록금 비싸져?", "등록금 싸져?", "등록금이 더 싼가요?", "등록금이 저렴해요?", "등록금이 감면되나요?", "등록금 할인돼?", "등록금 똑같아?", "등록금 그대로야?",
            )),
            ("10학기를 다 다녔는데 졸업을 못 했어. 학비 얼마나 내?", 11), ("12학기째 등록금 얼마야?", 12), ("가상건축학 13학기째 등록금 얼마야?", 13),
        ):
            with self.subTest(message=message):
                sent = user_text(self.found(), message)
                self.assertIn(f"{term}학기째 등록금은 신청한 학점에 따라 9분의 2부터 전액까지 다릅니다(제5조 제4항). 이것을 먼저 답한다.\n\n", sent)
                self.assertEqual([row for row in rows if row in sent], rows)
        asked = self.found(search_words="등록금", translated="이번이 11학기인데 등록금을 전액 내야 하나요?\n등록금")
        self.assertIn("신청한 학점에 따라 2/9부터 전액까지 다릅니다", user_text(asked, "fictional: full tuition?", lang="en"))
        # 과목이 여럿이거나 학점을 여러 번 말했으면 모두 몇 학점인지 알 수 없다. 「9학기째인데 3학점 과목 네 개 들으면」에 등록금의 6분의 1이라고 적어 보냈다.
        for message in ("11학기째인데 3학점 과목 네 개 들으면 등록금 전액 내?", "11학기인데 3학점 두 개 들으면 등록금 얼마야?", "11학기째인데 재수강 3학점이랑 전공 3학점 들으면 등록금 얼마야?", "11학기째인데 3학점 취소하면 등록금 얼마야?",
                        *(f"11학기째인데 {first} 3학점 남{link} {then} 3학점만 들으면 등록금 얼마야?" for first, link, then in (("졸업까지", "았고", "이번에"), ("교양", "았는데", "전공"), ("전공", "았는데", "교양"), ("전공", "았는데", "재수강으로"), ("전공", "았는데", "한 과목")))):
            with self.subTest(message=message):
                sent = user_text(self.found(), message)
                self.assertIn("11학기째 등록금은 신청한 학점에 따라 9분의 2부터 전액까지 다릅니다(제5조 제4항). 이것을 먼저 답한다.\n\n", sent)
                self.assertEqual([row for row in rows if row in sent], rows)
        for message in (
            "11학기째인데 3학점 한 과목만 들으면 등록금 얼마야?", "10학기를 다 다녔는데 3학점이 모자라서 한 학기 더 다녀야 해요. 3학점만 들어도 등록금 다 내?", "11학기째인데 3학점 남았어요. 3학점만 들으면 등록금 얼마야?", "11학기째인데 3학점 더 남아서 3학점만 들으면 등록금 얼마야?",
        ):
            with self.subTest(message=message):
                self.assertIn("3학점을 신청하면 등록금의 9분의 2이다", user_text(self.found(), message))
        for lost in (rows[:2], rows[2:]):  # 얼마부터 얼마까지인지 조문에서 읽지 못하면 적지 않는다.
            with self.subTest(lost=lost):
                self.assertNotIn("이것을 먼저 답한다", user_text(self.found((self.FEE[0], "\n".join((self.FEE[1].split("\n")[0], *lost)))), "11학기째인데 등록금 얼마야?"))

    def test_a_friend_with_the_same_semester_changes_nothing(self):
        self.assertIn("11학기째 등록금은 신청한 학점에 따라", user_text(self.found(), "친구랑 쉬었다가 이제 11학기째예요. 등록금 얼마야?"))

    def test_the_rows_are_found_without_the_dates_of_the_amendments(self):
        # 부칙 쪽지가 붙으면 개정 날짜를 지우고 보낸다. 날짜까지 견주니 네 줄이 모두 빠져, 모델이 학점마다 얼마인지를 지어냈다(2027-01-01 실제 모델).
        head, *rows = self.FEE[1].split("\n")
        dated = self.found((self.FEE[0], "\n".join([head, *(f"{row} <개정 2099.1.2.>" for row in rows)])))
        undated = lambda citations, *rest: AiNotes([citation["snippet"].replace(" <개정 2099.1.2.>", "") for citation in citations])
        for message, kept in (("11학기째인데 등록금 얼마야?", rows), ("11학기째인데 5학점만 들으면 등록금 얼마야?", rows[:1])):
            with self.subTest(message=message):
                self.assertEqual([row for row in rows if f"{row} <개정" in user_text(dated, message)], kept)
                with patch.object(ai_chat, "ai_notes", undated):
                    self.assertEqual([row for row in rows if row in user_text(dated, message)], kept)

    def test_a_copied_fee_is_kept_in_the_answer(self):
        # 모델이 이 글을 첫 문장으로 옮겨 적었는데, 베낀 지침으로 보아 지워서 목록만 남았다(2027-01-01 실제 모델).
        for message, told in (
            ("11학기째인데 등록금 다 내야 돼?", "11학기째 등록금은 신청한 학점에 따라 9분의 2부터 전액까지 다릅니다(제5조 제4항)."),
            ("11학기째인데 5학점만 들으면 등록금 얼마야?", "11학기째는 신청한 학점에 따라 낸다. 5학점을 신청하면 등록금의 9분의 2이다(제5조 제4항)."),
            ("가상건축학전공 11학기째인데 등록금 얼마야?", "가상건축학전공은 13학기째부터 학점에 따라 낸다. 그 전에는 몇 학점을 들어도 등록금의 전액을 낸다(제5조 제4항)."),
            ("막학기인데 5학점만 들으면 등록금 다 내요?", f"{self.BOTH} 5학점을 신청하면 등록금의 9분의 2이다."),
        ):
            articles = (self.FULL, self.FEE) if told.startswith(self.BOTH) else (self.FEE,)
            answer = f"{told}\n\n- 가상 고지서를 보고 냅니다."
            chat = ai_chat.AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=answer))]))

            async def collect(chat=chat, message=message, articles=articles):
                return [event async for event in chat.events(self.found(*articles), message, "fast", markdown=True)]

            with self.subTest(message=message):
                self.assertIn(told, user_text(self.found(*articles), message))
                self.assertEqual(answer_text(run_without_sockets(collect())), answer)

    def test_the_semester_and_the_credits_are_read_from_the_students_own_words(self):
        # 「학점 5단위 남았을 때」처럼 옮긴 글에서는 학점을 읽지 못한다.
        for lang, message in (
            ("en", "this will be my 11th semester, only 5 credits left. do i still pay full tuition?"), ("en", "It's my 11th term and I have 5 more credits. Full tuition?"), ("zh", "这是我的第11个学期，只剩5个学分，还要交全额学费吗？"), ("hi", "यह मेरा 11वाँ सेमेस्टर है, 5 क्रेडिट बचे हैं। पूरी फ़ीस देनी होगी?"),
        ):
            with self.subTest(message=message):
                asked = self.found(search_words="등록금 감면", translated="졸업까지 학점이 조금 남았을 때 등록금을 전액 내야 하나요?\n등록금 감면")
                self.assertIn("11학기째는 신청한 학점에 따라 낸다. 5학점을 신청하면 등록금의 2/9이다", user_text(asked, message, lang=lang))
        asked = self.found(search_words="등록금 감면", translated="등록금을 전액 내야 하나요?\n등록금 감면")
        self.assertNotIn("이것을 먼저 답한다", user_text(asked, "fictional: 5 credits, room 11, full tuition?", lang="en"))

    def test_a_student_within_the_years_is_not_sent_the_fee_by_credits(self):
        # 2학년이 「8학점만 수강하면 등록금 감면은 포기해야 할까요?」라고 묻자 등록금의 2분의 1만 내면 된다고 답했다(2027-01-01 실제 모델).
        full = ("제5조(가상 등록금) ③", "③ 10학기 이하(가상건축학전공은 12학기)에 등록하는 자는 수강신청 학점 수에 관계없이 가상 전액을 낸다.")
        for message, goes in (
            ("2학년인데 5학점만 들으면 등록금 줄어?", False), ("10학기째인데 5학점만 들으면 등록금 얼마야?", False), ("가상건축학 12학기째인데 5학점이면 등록금 얼마야?", False),
            ("5학점만 들으면 등록금 줄어?", True), ("10학기에서 11학기로 넘어가면 등록금 줄어?", True),
        ):
            with self.subTest(message=message):
                sent = user_text(self.found(full, self.FEE), message)
                self.assertIs(self.FEE[1].split("\n")[0] in sent, goes)
                self.assertIn(full[1], sent)
        for message in ("11학기째인데 5학점만 들으면 등록금 줄어?", "가상건축학 13학기째인데 5학점이면 등록금 얼마야?", "10학기를 다 다녔는데 5학점이 모자라요. 등록금 다 내?", "11학기째인데 등록금 얼마야?", "11학기에 5학점만 들으면 등록금 조금 내던데 장학금으로 메꿔짐?", "2학년인데 11학기째부터는 등록금 얼마야?", "11학기째인데 10학기까지는 전액 냈어. 등록금 얼마야?"):
            # 거꾸로, 학점에 따라 내는 학기의 학생에게는 전액을 낸다는 항을 보내지 않는다. 보내면 9학기에 3학점을 듣는 학생에게 전액을 내야 한다고 답했다.
            with self.subTest(message=message):
                sent = user_text(self.found(full, self.FEE), message)
                self.assertIn(self.FEE[1].split("\n")[0], sent)
                self.assertNotIn(full[1], sent)
        self.assertIn("13학기째는 신청한 학점에 따라 낸다. 5학점을 신청하면 등록금의 9분의 2이다", user_text(self.found(full, self.FEE), "가상건축학 13학기째인데 5학점이면 등록금 얼마야?"))
        self.assertIn(self.FEE[1], user_text(self.found(), "2학년인데 5학점만 들으면 등록금 줄어?"))  # 보낼 조문이 이것뿐이면 맞지 않아도 빼지 않는다.
        self.assertIn("11학기째는 신청한 학점에 따라 낸다. 5학점을 신청하면 등록금의 9분의 2이다", user_text(self.found(full, self.FEE), "10학기를 다 다녔는데 5학점이 모자라요. 등록금 다 내?"))

    FULL = ("제5조(가상 등록금) ③", "③ 10학기 이하(가상건축학전공은 12학기)에 등록하는 자는 수강신청 학점 수에 관계없이 가상 전액을 낸다.")
    DEFERRED = ("제5조(가상 등록금) ⑨", "⑨ 가상학위취득유예자는 등록금의 5분의 1 해당액을 낸다.")
    OTHER = ("제6조(가상 고지)", "가상 고지서는 달빛 모임이 보낸다.")

    def goes(self, message, *articles, **extra):
        """보낸 글에 어느 항이 들었는지 돌려준다."""

        sent = user_text(self.found(*articles, **extra), message)
        return [name for name, article in (("전액", self.FULL), ("학점", self.FEE), ("유예", self.DEFERRED), ("고지", self.OTHER)) if article[1].split("\n")[0] in sent]

    def test_the_fee_is_read_for_the_semester_that_was_asked(self):
        # 「지금 8학기째인데 다음 학기 등록금은 얼마야?」에 지금 학기의 일로 보고 전액이라고 답했다(2027-01-01 실제 모델).
        for message, term in (
            ("10학기째인데 다음 학기 등록금 얼마야?", 11), ("10학기째인데 담학기 등록금 얼마야?", 11), ("10학기째인데 한 학기 더 다니면 등록금 얼마야?", 11), ("10학기째인데 1학기 더 들으면 등록금 얼마야?", 11),
            ("5학년 2학기인데 졸업 못 하면 등록금 얼마 내?", 11), ("10학기째인데 졸업이 안 되면 등록금 얼마야?", 11), ("10학기째인데 초과학기 다니면 등록금 얼마야?", 11), ("10학기째인데 더 다니면 등록금 얼마야?", 11),
            ("10학기를 다 다녔는데 다음 학기 등록금 얼마야?", 11), ("11학기째인데 다음 학기 등록금 얼마야?", 11), ("가상건축학전공 12학기째인데 다음 학기 등록금 얼마야?", 13),
            # 「4학년 다 마쳤는데 6학점 모자라요. 등록금 얼마예요?」를 아직 4학년인 학생으로 읽고 전액이라는 항만 보냈다.
            ("5학년 다 마쳤는데 학점이 모자라요. 등록금 얼마야?", 11), ("5학년을 마친 뒤에 더 다니면 등록금 얼마야?", 11), ("5학년 2학기까지 다녔는데 학점이 모자라요. 등록금 얼마야?", 11), ("5학년까지 다 다녔는데 학점이 모자라요. 등록금 얼마야?", 11), ("10학기까지 마쳤는데 학점이 모자라요. 등록금 얼마야?", 11), ("5학년 2학기를 끝냈는데 학점이 모자라요. 등록금 얼마야?", 11),
            ("5학년 꽉 채웠는데 학점이 모자라요. 등록금 얼마야?", 11), ("10학기 이수했는데 학점이 모자라요. 등록금 얼마야?", 11), ("10학기를 이수하고 더 다니면 등록금 얼마야?", 11), ("10학기 이수 완료했는데 등록금 얼마야?", 11),
            ("5학년인데 11학기째예요. 등록금 얼마야?", 11), ("10학기째인데 졸업할 수 없으면 등록금 얼마야?", 11), ("5학년 2학기 다닌 다음 학기 등록금 얼마야?", 11),
        ):
            with self.subTest(message=message):
                self.assertEqual(self.goes(message, self.FULL, self.FEE), ["학점"])
                self.assertIn(f"{term}학기째 등록금은 신청한 학점에 따라", user_text(self.found(self.FULL, self.FEE), message))
        for message in (
            "9학기를 다 다녔는데 다음 학기 등록금 얼마야?", "3학년인데 다음 학기 등록금 얼마야?", "9학기째인데 한 학기 더 다니면 등록금 얼마야?", "가상건축학전공 10학기째인데 다음 학기 등록금 얼마야?",
            "가상건축학전공 11학기를 다 다녔는데 다음 학기 등록금 얼마야?", "신입생인데 5학점만 들으면 등록금 반만 내?",
            "5학년 끝나기 전에 등록금 얼마야?", "5학년 끝나가는데 등록금 얼마야?", "5학년 마치려면 등록금 얼마야?", "5학년 이수학점만 들으면 등록금 얼마야?", "10학기를 이수하고 있는데 등록금 얼마야?", "5학년 이수 중인데 등록금 얼마야?",
            "10학기째인데 5학점 남아서 5학점만 들으면 등록금 얼마야?", "9학기째인데 학점이 모자라요. 등록금 얼마야?", "졸업유예 안 하고 10학기째 등록금 얼마야?", "새내기 등록금 얼마야?", "신입생인데 다음 학기 등록금 얼마야?", "3학년 6학기째예요. 등록금 얼마야?",
        ):
            with self.subTest(message=message):
                self.assertEqual(self.goes(message, self.FULL, self.FEE), ["전액"])
        for message in (
            "3학년인데 초과학기 다니면 등록금 얼마야?", "9학기째인데 졸업 못 하면 등록금 얼마야?", "5학년인데 다음 학기 등록금 얼마야?", "9학기에서 11학기로 넘어가면 등록금 얼마야?", "신입생 때 등록금 얼마였어?",
            # 마지막 학년인데 학점이 모자라거나 졸업이 늦어졌다. 지금 학기를 물었는지 그 뒤를 물었는지 알 수 없다.
            "10학기째인데 학점이 모자라요. 등록금 얼마야?", "5학년인데 졸업학점이 부족해요. 등록금 얼마야?", "5학년인데 부족한 학점이 많아요. 등록금 얼마야?", "5학년인데 학점을 못 채웠어요. 등록금 얼마야?", "5학년인데 학점을 못 땄어요. 등록금 얼마야?",
            "5학년인데 졸업이 늦어져요. 등록금 얼마야?", "5학년인데 졸업이 한 학기 밀렸어요. 등록금 얼마야?", "5학년인데 추가로 다니면 등록금 얼마야?", "5학년인데 졸업할 수 없습니다. 등록금은 얼마인가요?", *(f"{who} 11학기째인데 저는 2학년이에요. 등록금 얼마야?" for who in ("친구는", "선배는", "동기는", "룸메는")),
            "등록금은 9학기 째까지 전액이야?", "11학기째인데 10학기까지랑 등록금 내는 법이 달라?",
        ):
            with self.subTest(message=message):  # 몇 학기째의 일인지 하나로 정할 수 없으면 두 항을 모두 보낸다.
                self.assertEqual(self.goes(message, self.FULL, self.FEE), ["전액", "학점"])
                self.assertNotIn("이것을 먼저 답한다", user_text(self.found(self.FULL, self.FEE), message))

    def test_a_semester_is_told_from_something_done_in_it(self):
        # 중국어 「大一下学期只上两门课，学费可以打折吗？」를 「1학년 2학기 때 과목이 두 개뿐이면」으로 옮기면 지난 일로 읽어 두 항을 모두 보냈고, 9학기째부터의 값을 답했다(2027-01-01 실제 모델).
        for message in ("2학년 1학기 때 과목이 두 개뿐이면 등록금 줄어?", "2학년 때 과목이 두 개면 등록금 줄어?", "새내기 때 한 과목이면 등록금 줄어?", "3학기 때 5학점이면 등록금 줄어?", "2학년 때 5학점만 신청하면 등록금 줄어?", "2학년 때 과목이 적으면 등록금 줄어?"):
            with self.subTest(message=message):
                self.assertEqual(self.goes(message, self.FULL, self.FEE), ["전액"])
        for done in ("들은 과목이", "F 받은 과목이", "C+ 맞은 과목이", "이수한 과목이", "수강한 과목이", "딴 학점이", "낸 돈이", "망친 과목이", "들었던 과목이", "좋아했던 과목이", "받았던 점수가", "못 들은 과목이", "못들은 과목이", "교양 못 들은 과목이"):
            with self.subTest(done=done):  # 그때 한 일을 말했을 뿐, 지금 몇 학년인지는 말하지 않았다.
                self.assertEqual(self.goes(f"2학년 때 {done} 많으면 등록금 얼마야?", self.FULL, self.FEE), ["전액", "학점"])
        for border in ("놀다가", "놀았는데", "좋은데", "초반인데", "많던데", "좋았지만"):
            with self.subTest(border=border):  # 앞마디에서 지난 일을 말하고 뒷마디에서 지금의 일을 물었다.
                self.assertEqual(self.goes(f"2학년 때 {border} 지금 5학점이면 등록금 얼마야?", self.FULL, self.FEE), ["전액", "학점"])
        for message in ("2학년 때 5학점 들었으면 등록금 얼마야?", "2학년 때 그 별 과목을 너무나 힘들게 배워서 지금은 5학점이면 등록금 얼마야?"):
            with self.subTest(message=message):
                self.assertEqual(self.goes(message, self.FULL, self.FEE), ["전액", "학점"])

    def test_a_student_who_fills_the_credits_in_a_seasonal_class_gets_no_row_by_credits(self):
        # 「4학년인데 3학점이 모자라요. 계절학기로 채우려는데 등록금은 얼마예요?」에 9학기째부터 학점에 따라 내는 항으로, 계절수업의 수강료가 등록금의 6분의 1이라고 답했다.
        for season in ("계절학기로", "방학에", "여름에", "겨울에", "동계 학기로", "하계 학기로"):
            with self.subTest(season=season):
                self.assertEqual(self.goes(f"5학년인데 3학점이 모자라요. {season} 채우려는데 등록금은 얼마야?", self.FULL, self.FEE), ["전액"])
        self.assertEqual(self.goes("5학년인데 3학점이 모자라요. 계절학기 말고 한 학기 더 다니면 등록금은 얼마야?", self.FULL, self.FEE), ["전액", "학점"])
        # 다닐 학기를 다 마치고 계절학기만 듣는 학생은 정규 학기에 등록하지 않는다. 수강료를 적은 조가 함께 갈 때만 두 항을 뺀다.
        season = ("제9조(가상 수강료)", "① 가상 계절수업의 수강료는 학점당 가상 구슬로 낸다.")
        for message, articles, kept in (
            ("10학기 다 다녔는데 3학점 모자라요. 계절학기로 들으면 등록금 얼마야?", (self.FULL, self.FEE, season), []), ("5학년까지 다 마쳤는데 여름 계절학기 들으려고요. 등록금 또 내야 해?", (self.FEE, season, self.OTHER), ["고지"]),
            ("10학기 다 다녔는데 3학점 모자라요. 계절학기로 들으면 등록금 얼마야?", (self.FEE, self.OTHER), ["학점", "고지"]), ("10학기 다 다녔는데 3학점 모자라요. 등록금 얼마야?", (self.FEE, season), ["학점"]),
            ("10학기 다 다녔는데 3학점 모자라요. 계절학기 말고 한 학기 더 다니면 등록금 얼마야?", (self.FULL, self.FEE, season), ["학점"]), ("10학기 다 다녔는데 계절학기 말고 정규로 더 다니면 등록금 얼마야?", (self.FEE, season), ["학점"]), ("10학기 다 다녔고 계절학기 듣는데 다음 학기 등록금 얼마야?", (self.FEE, season), ["학점"]),
            ("5학년인데 3학점이 모자라요. 계절학기로 들으면 등록금 얼마야?", (self.FULL, self.FEE, season), ["전액"]), ("10학기 다 다녔는데 계절학기로 졸업하는 게 더 싸요?", (self.FEE, season), ["학점"]),
        ):
            with self.subTest(message=message, articles=[path for path, _ in articles]):
                self.assertEqual(self.goes(message, *articles), kept)

    def test_a_fee_that_does_not_fit_is_left_out_even_alone(self):
        # 「How much is the tuition for a sophomore?」에 학점에 따라 내는 항만 찾아져, 세 번 모두 1학점부터 3학점까지는 6분의 1이라고 답했다(2027-01-01 실제 모델).
        for message, articles, kept in (
            ("2학년 등록금 얼마야?", (self.FEE, self.OTHER), ["고지"]), ("11학기째 등록금 얼마야?", (self.FULL, self.OTHER), ["고지"]), ("2학년 등록금 얼마야?", (self.FULL, self.OTHER), ["전액", "고지"]),
            ("가상건축학전공 12학기째 등록금 얼마야?", (self.FULL, self.OTHER), ["전액", "고지"]), ("가상건축학전공 13학기째 등록금 얼마야?", (self.FULL, self.OTHER), ["고지"]),
            ("가상건축학전공 12학기째 등록금 얼마야?", (self.FEE, self.OTHER), ["고지"]), ("10학기째 등록금 얼마야?", (self.FULL, self.OTHER), ["전액", "고지"]), ("등록금 얼마야?", (self.FEE, self.OTHER), ["학점", "고지"]),
            ("11학기째 등록금 얼마야?", (self.FULL,), ["전액"]), ("2학년 등록금 얼마야?", (self.DEFERRED, self.OTHER), ["유예", "고지"]),
            # 계절학기와 값을 견준 질문에는 몇 학기째부터 학점에 따라 내는지도 답이다.
            ("9학기 다녔는데 계절학기로 졸업하는 게 한 학기 더 다니는 것보다 싸요?", (self.FEE, self.OTHER), ["학점", "고지"]),
        ):
            with self.subTest(message=message, articles=[path for path, _ in articles]):
                self.assertEqual(self.goes(message, *articles), kept)
        asked = {"search_words": "2학년 등록금", "translated": "2학년의 등록금은 얼마인가요?\n2학년 등록금"}
        self.assertEqual(self.goes("fictional: tuition for a sophomore?", self.FEE, self.OTHER, **asked), ["고지"])
        both = ("제5조(가상 등록금)", f"{self.FULL[1]}\n{self.FEE[1]}")  # 두 항이 한 조각에 있으면 맞는 항도 그 안에 있으므로 빼지 않는다.
        self.assertEqual(self.goes("2학년 등록금 얼마야?", both, self.OTHER), ["전액", "학점", "고지"])

    BOTH = (
        "등록금은 10학기째까지(가상건축학전공은 12학기째까지) 몇 학점을 들어도 전액을 낸다(제5조 제3항). "
        "11학기째(가상건축학전공은 13학기째)부터는 신청한 학점에 따라 낸다(제5조 제4항)."
    )
    NOT_KNOWN = " 몇 학기째인지 모르므로 두 경우를 한 문장씩 모두 답한다.\n\n"

    def test_both_cases_are_told_when_the_semester_is_not_known(self):
        # 「졸업까지 6학점 남았는데 등록금 다 내요?」에 3분의 1만 내면 된다고만 답하고, 「막학기인데 6학점만 들으면 등록금 반만 내나요?」에는 전액이라고만 답했다(2027-01-01 실제 모델).
        rows = self.FEE[1].split("\n")[1:]
        for message in (
            "막학기인데 등록금 다 내야 돼요?", "막 학기 등록금 얼마예요?", "마지막 학기 학비 얼마나 나와?", "마지막학기에 두 과목만 들어도 등록금 감면받을 수 있나요?", "끝학기인데 등록금 반만 내?", "졸업학기 등록금 얼마야?", "졸업 학기 등록금 얼마야?", "졸업까지 얼마 안 남았는데 등록금 다 내?", "졸업 예정인데 등록금 다 내?", "졸업예정인데 등록금 다 내?",
            "학점 적게 들으면 등록금 줄어요?", "과목 하나만 들으면 등록금 얼마야?", "다음 학기에 학점 조금만 들으면 등록금 덜 내?", "2학점 과목 세 개 들으면 등록금 얼마야?", "막학기에 재수강 하나만 들으면 등록금 다 내야 돼요?",
        ):
            with self.subTest(message=message):
                sent = user_text(self.found(self.FULL, self.FEE), message)
                self.assertIn(self.BOTH + self.NOT_KNOWN, sent)
                self.assertEqual([row for row in rows if row in sent], rows)
                for alone in (self.FULL, self.FEE):  # 한 항만 가면 다른 경우를 알려 줄 조문이 없다.
                    self.assertNotIn("두 경우를 한 문장씩", user_text(self.found(alone, self.OTHER), message))
        for message, credits, share, kept in (
            ("막학기인데 5학점만 들으면 등록금 반만 내나요?", 5, "9분의 2", rows[:1]), ("졸업까지 6학점 남았는데 등록금 다 내요?", 6, "7분의 3", rows[1:2]), ("15학점 들으면 등록금 전액이에요?", 15, "전액", rows[2:]),
            ("신입생 때 놀다가 지금 막학기인데 8학점이면 등록금 반만 내요?", 8, "7분의 3", rows[1:2]), ("5학년인데 5학점이 모자라요. 등록금 다 내요?", 5, "9분의 2", rows[:1]),  # 지어낸 규정은 5학년까지 전액이다.
        ):
            with self.subTest(message=message):
                sent = user_text(self.found(self.FULL, self.FEE), message)
                self.assertIn(f"{self.BOTH} {credits}학점을 신청하면 등록금의 {share}이다.{self.NOT_KNOWN}", sent)
                self.assertEqual([row for row in rows if row in sent], kept)
                self.assertIn(self.FULL[1], sent)
        architect = user_text(self.found(self.FULL, self.FEE), "가상건축학전공 막학기인데 5학점이면 등록금 얼마야?")
        self.assertIn(f"등록금은 12학기째까지 몇 학점을 들어도 전액을 낸다(제5조 제3항). 13학기째부터는 신청한 학점에 따라 낸다(제5조 제4항). 5학점을 신청하면 등록금의 9분의 2이다.{self.NOT_KNOWN}", architect)
        abroad = self.found(self.FULL, self.FEE, search_words="등록금", translated="이번이 마지막 학기인데 5학점만 들으면 등록금을 전액 내야 하나요?\n등록금")
        self.assertIn("5학점을 신청하면 등록금의 2/9이다. 몇 학기째인지 모르므로", user_text(abroad, "fictional: last semester, 5 credits, full tuition?", lang="en"))
        # 첫 학점이 하나뿐이고 드는 줄이 없으면 얼마인지는 적지 않는다.
        self.assertIn(self.BOTH + self.NOT_KNOWN, user_text(self.found(self.FULL, self.FEE), "막학기인데 1학점만 들으면 등록금 얼마야?"))

    def test_both_cases_are_not_told_of_another_matter(self):
        for message in (
            # 몇 학기째인지 말했거나 한 학기를 더 다닌다
            "2학년인데 5학점만 들으면 등록금 줄어?", "4학년 2학기에 5학점만 들으면 등록금 반만 내?", "11학기째인데 5학점만 들으면 등록금 얼마야?", "10학기까지는 학점 적게 들어도 등록금 전액이에요?", "10학기에서 11학기로 넘어가면 학점에 따라 등록금 줄어?", "4학년 2학기인데 5학점이 모자라요. 등록금 다 내요?",
            "초과학기에 5학점 들으면 등록금 반만 내요?", "추가 학기에 5학점 들으면 등록금 반만 내요?", "5학점 때문에 더 다니면 등록금 다 내요?", "한 학기 더 해야 하는데 5학점이면 등록금 얼마예요?", "1년 더 해야 하는데 5학점이면 등록금 얼마예요?", "1년더 해야 하는데 5학점이면 등록금 얼마예요?", "졸업 못 하면 등록금 다 내요? 5학점 모자라요",
            # 다른 돈, 다른 학생, 등록금을 덜 내는 다른 까닭
            "막학기에 계절로 5학점 들으면 등록금 얼마예요?", "막학기에 졸업유예하면 등록금 얼마예요?", "막학기에 휴학하면 등록금 얼마예요?", "복수전공 막학기 등록금 얼마예요?", "대학원 마지막 학기 등록금 얼마예요?", "편입생인데 막학기 등록금 다 내요?", "막학기 등록금 분납하면 얼마씩 내요?", "막학기 등록금 분할하면 얼마씩 내요?", "막학기에 장학금 받으면 등록금 얼마예요?",
            "형편이 어려운데 막학기 등록금 깎아줘요?", "장애가 있는데 5학점만 들으면 등록금 반만 내요?", "막학기에 성적이 좋으면 등록금 깎아줘요?",
            # 학점이 성적을 뜻하거나, 감면받을 자격을 물었거나, 얼마인지 묻지 않았다
            "학점 낮으면 등록금 다 내요?", "학점이 낮으면 등록금 얼마예요?", "학점이 높으면 등록금 덜 내요?", "학점 안 좋으면 등록금 전액 내요?", "학점이 안좋으면 등록금 전액 내요?", "학점이 나쁘면 등록금 다 내요?",
            "5학점 들으면 등록금 감면 얼마나 돼요?", "5학점 들으면 등록금 할인 얼마나 돼요?", "몇 학점 들어야 등록금 혜택이 얼마예요?", "14학점이면 등록금 전액 후보예요?", "5학점 들으면 등록금 반값 대상이에요?",
            "막학기 등록금 어디서 내요?", "막학기인데 5학점 들으면 얼마나 바빠요?", "등록금 얼마예요?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("두 경우를 한 문장씩", user_text(self.found(self.FULL, self.FEE), message))
        # 옮긴 글에서 빠진 학기는 학생이 쓴 글에서 읽는다.
        for message, told in (("fictional: it is my 11th semester, last one, full tuition?", False), ("fictional: it is my last semester, full tuition?", True)):
            asked = self.found(self.FULL, self.FEE, search_words="등록금", translated="마지막 학기인데 등록금을 전액 내야 하나요?\n등록금")
            with self.subTest(message=message):
                self.assertIs("두 경우를 한 문장씩" in user_text(asked, message, lang="en"), told)

    def test_both_cases_are_settled_by_the_articles(self):
        # 조문이 두 경우를 모두 정했다. 적혀 있지 않은 일을 다루는 지침을 함께 보내지 않는다.
        with patch.object(ai_chat, "is_open_case", lambda *args: True):
            self.assertFalse(ai_chat._leaves_it_open(self.found(self.FULL, self.FEE), "학점 적게 들으면 등록금 줄어요?"))
            self.assertTrue(ai_chat._leaves_it_open(self.found(self.FEE), "학점 적게 들으면 등록금 줄어요?"))
            # 한쪽 항을 빼고 보내는 질문이면, 빼기 전의 조문을 받아도 두 경우를 적은 질문으로 보지 않는다. 지침을 보냈는지 두 번 묻는데 답이 달랐다.
            self.assertTrue(ai_chat._leaves_it_open(self.found(self.FULL, self.FEE), "D+ 과목을 재수강하면 등록금 얼마 더 내요?"))

    def test_a_plain_retake_is_not_sent_the_fee_by_credits(self):
        # 「F맞은 전필 다시 들으면 등록금 따로 얼마 더 내야돼?」에 9학기째부터 학점에 따라 내는 값을, 재수강하면 더 내는 돈이라고 답했다(2027-01-01 실제 모델, 세 번 모두).
        for again in ("F 맞은 별 과목 다시 들으면", "D+ 과목을 재수강하면", "그 과목 다시 들을 때", "별 과목 다시 들어도", "F 나온 과목 다시 듣는데"):
            with self.subTest(again=again):
                self.assertEqual(self.goes(f"{again} 등록금 얼마 더 내야 돼?", self.FULL, self.FEE, self.OTHER), ["전액", "고지"])
                self.assertEqual(self.goes(f"{again} 등록금 얼마 더 내야 돼?", self.FEE, self.OTHER), ["학점", "고지"])  # 맞는 항이 없으면 빼지 않는다.
        for longer in (
            "재수강 때문에 졸업이 늦어지면", "재수강하려고 1학기 더 하면", "재수강하려고 학기 더 다니면", "F 하나 재수강하려고 한 학기 다니면", "재수강하느라 더 다니면", "재수강하느라 더 다녀야 하면", "재수강하느라 더 다닐 때", "마지막 과목을 재수강하면",
            "막학기에 재수강하면", "막 학기에 재수강하면", "재수강으로 5학년까지 다니면", "재수강으로 5 학년까지 가면", "5년째인데 재수강하면", "6년 차인데 재수강하면", "재수강 때문에 1년 더 걸리면", "재수강 때문에 1년더 걸리면", "재수강 하나만 남은 상태면", "남은 F 과목 다시 들으면", "재수강이 남았으면", "재수강할 게 남아서", "재수강하려고 초과로 다니면", "재수강하려고 추가 학기를 다니면", "계절수업에서 재수강하면", "방학에 재수강하면", "여름에 재수강하면", "겨울에 재수강하면",
        ):
            with self.subTest(longer=longer):  # 그 일로 학교를 더 다니는지 알 수 없으면 두 항을 모두 보낸다.
                self.assertEqual(self.goes(f"{longer} 등록금 얼마 더 내야 돼?", self.FULL, self.FEE), ["전액", "학점"])
        self.assertEqual(self.goes("11학기째인데 재수강하면 등록금 얼마야?", self.FULL, self.FEE), ["학점"])
        self.assertEqual(self.goes("5학년인데 다음 학기에 재수강하면 등록금 얼마야?", self.FULL, self.FEE), ["전액", "학점"])
        # 쉰 학기가 있거나 학기를 둘 말하면 몇 학기째인지 정하지 못한다. 그래도 학점에 따라 내는 학기를 말했으면 그 항을 빼지 않는다.
        for message, kept in (
            ("1년 쉬고 11학기째인데 F 맞은 과목 재수강하면 등록금 더 내?", ["전액", "학점"]), ("11학기째인데 9학기째에 F 받은 과목 재수강하면 등록금 얼마야?", ["전액", "학점"]),
            ("1년 쉬고 10학기째인데 F 맞은 과목 재수강하면 등록금 더 내?", ["전액"]), ("3학기째에 F 받은 과목을 9학기째에 재수강하면 등록금 얼마야?", ["전액"]),
            ("2025년에 F 맞은 과목 재수강하면 등록금 얼마야?", ["전액"]),
        ):
            with self.subTest(message=message):
                self.assertEqual(self.goes(message, self.FULL, self.FEE), kept)
        # 다시 들을 과목만 듣는 학생은 학점에 따라 내는 학기일 수 있다. 「재수강 3학점만 들으면 등록금 얼마예요?」에 전액이라는 항만 보냈다.
        for few in ("재수강 5학점만 하면", "F 맞은 한 과목만 다시 들으면", "재수강 하나만 들으면", "재수강 두 개만 하면", "필수만 다시 들으면", "전필만 다시 들으면", "교필만 다시 들으면", "재수강만 하면", "F 맞은 거만 다시 들으면", "F 맞은 것만 다시 들으면",
                    "재수강으로 5학점 들으면", "재수강으로 5학점을 들으면", "재수강하는 과목 5학점으로 듣는데", "재수강 5학점들으면"):
            with self.subTest(few=few):
                self.assertEqual(self.goes(f"{few} 등록금 얼마야?", self.FULL, self.FEE), ["전액", "학점"])
                self.assertIn("두 경우를 한 문장씩", user_text(self.found(self.FULL, self.FEE), f"{few} 등록금 얼마야?"))
        for fifth in ("5년째 다니는데 F 하나 재수강하면", "6년 차인데 하나 다시 들으면"):
            with self.subTest(fifth=fifth):  # 「5년째 다니는데 F 하나 재수강하면 등록금 얼마예요?」에 10학점 이상의 줄을 골라 전액이라고 답했다(네 번 모두).
                self.assertIn("두 경우를 한 문장씩", user_text(self.found(self.FULL, self.FEE), f"{fifth} 등록금 얼마야?"))
        for extra in ("F 맞은 5학점짜리 다시 들으면 등록금 더 내?", "재수강할 때 등록금만 더 내면 돼?", "재수강하면 학점마다 등록금 더 내?"):
            with self.subTest(extra=extra):
                self.assertEqual(self.goes(extra, self.FULL, self.FEE), ["전액"])
        for other in ("하나만 물어볼게요. 등록금 얼마예요?", "재수강 때문에 졸업이 늦어지면 등록금 얼마예요?", "재수강 하나만 하면 등록금 감면 얼마나 돼요?"):
            with self.subTest(other=other):  # 듣는 과목이 적다고 말하지 않았거나, 감면받을 자격을 물었다.
                self.assertNotIn("두 경우를 한 문장씩", user_text(self.found(self.FULL, self.FEE), other))
        # 다음 학기가 어느 쪽인지 알 수 없는 학생에게도 두 항을 모두 보낸다.
        sixth, seventh = ((title, text.replace("10학기 이하", "6학기 이하").replace("11학기 이상", "7학기 이상")) for title, text in (self.FULL, self.FEE))
        sent = user_text(self.found(sixth, seventh), "3학년인데 다음 학기에 재수강하면 등록금 얼마야?")
        self.assertIn(sixth[1], sent)
        self.assertIn(seventh[1].split("\n")[0], sent)
        self.assertEqual(self.goes("등록금 얼마 더 내야 돼?", self.FULL, self.FEE), ["전액", "학점"])

    def test_the_fee_of_a_postponed_graduation_goes_only_to_those_who_postpone(self):
        # 졸업유예는 졸업할 수 있는 학생의 일이다. 「7학기째인데 한 학기 더 다니면 등록금 얼마야?」에 세 번 모두 등록금의 8분의 1이라고 답했다(2027-01-01 실제 모델).
        for message, kept in (
            ("10학기째인데 졸업 못 하면 등록금 얼마야?", ["학점", "고지"]), ("막학기인데 졸업을 못 하면 다음 학기 등록금 얼마야?", ["전액", "학점", "고지"]), ("졸업이 안 되면 등록금 얼마야?", ["전액", "학점", "고지"]),
            ("9학기째인데 한 학기 더 다니면 등록금 얼마야?", ["전액", "고지"]), ("2학년 등록금 얼마야?", ["전액", "고지"]),
            ("10학기째인데 졸업유예하면 등록금 얼마야?", ["학점", "유예", "고지"]), ("9학기째인데 졸업유예하면 등록금 얼마야?", ["전액", "학점", "유예", "고지"]), ("졸업유예 등록금 얼마야?", ["전액", "학점", "유예", "고지"]),
            ("취업이 안 돼서 졸업 못 하고 졸업유예하면 등록금 얼마야?", ["전액", "학점", "유예", "고지"]), ("11학기째 등록금 얼마야?", ["학점", "유예", "고지"]), ("등록금 얼마야?", ["전액", "학점", "유예", "고지"]),
        ):
            with self.subTest(message=message):
                self.assertEqual(self.goes(message, self.FULL, self.FEE, self.DEFERRED, self.OTHER), kept)
        for left in (  # 들을 과목이 남은 학생은 졸업을 미루는 학생이 아니다. 한 과목 남은 학생에게 등록금의 8분의 1이라고 답했다(세 번 모두).
            "졸업까지 한 과목 남았는데 휴학했다가 들으면", "졸업까지 5학점이 모자라는데", "졸업까지 학점 부족해서", "졸업에 전필이 아직 남았는데", "졸업에 교필 남은 학생인데", "졸업에 과목이 남았는데", "졸업에 학점이 모자라는데", "졸업에 전공 남았는데", "졸업에 교양 남았는데", "졸업까지 딱 하나 남았는데",
            "졸업까지 남은 학점은 다섯인데", "졸업까지 남은 과목은 하나예요.", "졸업까지 남은 전공이 있어요.", "졸업까지 남은 교양이 있어요.", "졸업까지 아직 남았어 5학점", "졸업하려면 한 과목 더 들어야 해요.", "졸업하려면 딱 한 과목 들어야 하는데", "졸업까지 두 과목만 들으면 되는데", "졸업 전에 5학점만 들으면", "졸업전 한과목만 들으면",
        ):
            with self.subTest(left=left):
                self.assertNotIn("유예", self.goes(f"{left} 등록금 얼마야?", self.FULL, self.FEE, self.DEFERRED, self.OTHER))
        for put_off in (  # 요건을 다 채웠거나 졸업을 미룬다고 말했으면 빼지 않는다.
            "남은 학점 없이 졸업만 하면 되는데", "학점은 안 남았는데 남은 과목도 안 남았고", "남은 과목도 안남고", "남은 과목까지 다 들었는데 학교에 남으면", "모자란 학점을 다 채웠는데 학교에 남으면", "남은 과목까지 다채우고 학교에 남으면",
            "한 과목 남았지만 한 학기 미루면", "한 과목 남았지만 한 학기 미뤄서", "한 과목 남았지만 한 학기 미룬 상태면", "한 과목 남았지만 연기하면", "한 과목 남았지만 한 학기 늦추면", "한 과목 남았지만 한 학기 늦춰서", "한 과목 남았지만 졸업유예하면",
            "졸업하고 나서", "졸업까지 얼마 안 걸리는데", "과목을 바꿔서 남는 게 있는데", "졸업하려면 몇 과목 듣고",
        ):
            with self.subTest(put_off=put_off):
                self.assertIn("유예", self.goes(f"{put_off} 등록금 얼마야?", self.FULL, self.FEE, self.DEFERRED, self.OTHER))
        self.assertEqual(self.goes("졸업 못 하면 등록금 얼마야?", self.DEFERRED), ["유예"])

    def test_the_five_year_major_pays_in_full_for_two_more_semesters(self):
        # 괄호 안의 학기를 보지 않고, 건축학전공 학생에게도 학점만큼만 내면 된다고 답했다.
        for message in ("가상건축학전공 11학기째인데 5학점만 넣으면 등록금 얼마야?", "건축인데 12학기째 3학점이면 학비 줄어?", "건축학과 11학기째는 등록금 얼마야?"):
            with self.subTest(message=message):
                note = "가상건축학전공은 13학기째부터 학점에 따라 낸다. 그 전에는 몇 학점을 들어도 등록금의 전액을 낸다(제5조 제4항). 이것을 먼저 답한다.\n\n"
                self.assertIn(note, user_text(self.found(), message))

    def test_a_student_who_says_not_architecture_is_not_taken_for_one(self):
        # 「건축학과 아니고 5학년 1학기인데 등록금 어떻게 돼요?」에 건축학전공의 학기로 보고 전액이라고 답했다(2027-01-01 실제 모델).
        for message in ("건축학과 아니고 11학기째인데 등록금 얼마야?", "건축학전공은 아닌데 11학기째 등록금 얼마야?", "건축학과 학생이 아닌데 11학기째 등록금 얼마야?", "건축 말고 11학기째 등록금 얼마야?", "건축공학과 11학기째 등록금 얼마야?"):
            with self.subTest(message=message):
                self.assertIn("11학기째 등록금은 신청한 학점에 따라 9분의 2부터 전액까지 다릅니다", user_text(self.found(), message))
        for message in ("건축인데 11학기째 등록금 전액 아니야?", "건축학과인데 11학기째 등록금 전액이 아닌가요?"):
            with self.subTest(message=message):
                self.assertIn("가상건축학전공은 13학기째부터 학점에 따라 낸다.", user_text(self.found(), message))

    def test_nothing_is_compared_when_it_is_not_clear_what_was_asked(self):
        for message in (
            "11학기째인데 등록금 안 내면 어떻게 돼?", "11학기째인데 등록금 어디서 내?", "11학기째인데 등록금 카드로 내도 돼?", "11학기째인데 등록금 대출 돼?", "11학기째 등록금 납부 기간 놓쳤어", "10학기째인데 등록금 얼마야?", "11학기째인데 기숙사비 얼마야?",
            "국가유공자 자녀인데 11학기째 등록금 다 내야 돼?", "동생도 같은 학교라 형제 감면받는데 11학기째 등록금 얼마야?", "11학기째인데 집안 형편이 어려우면 등록금 깎아줘?", "11학기째인데 성적 좋으면 등록금 덜 내?",
            "5학점만 들으면 등록금 얼마야?", "10학기째인데 5학점만 들으면 등록금 얼마야?", "11학기째인데 12학점 남았고 5학점만 들으면 등록금 얼마야?", "11학기째인데 1학점만 들으면 등록금 얼마야?", "11학기째인데 5학점만 들어도 돼?",
            "11학기 아니면 12학기에 5학점 들으면 등록금 얼마야?", "졸업유예하고 11학기째 5학점이면 등록금 얼마야?", "11학기째 계절학기 5학점 등록금 얼마야?", "대학원 11학기째 5학점 등록금 얼마야?", "11학기째 5학점인데 장학금으로 등록금 내?",
            "11학기째 5학점인데 등록금 언제 내?", "11학기째 5학점인데 등록금 환불돼?", "11학기째 5학점인데 등록금 나눠 내도 돼?", "11학기째 5학점인데 휴학하면 등록금 내?", "복수전공 11학기째 5학점 등록금 얼마야?",
        ):
            with self.subTest(message=message):
                self.assertNotIn("이것을 먼저 답한다", user_text(self.found(), message))
        for article in (("제5조(가상 등록금) ④", "④ 가상으로 더 다니는 학생은 별점만큼 낸다."), ("제5조(가상 등록금) ④", "④ 11학기 이상(가상건축학전공은 13학기) 등록을 하고자 하는 자는 별점만큼 낸다.")):
            with self.subTest(article=article[1][:20]):  # 조문에서 줄을 읽지 못하면 적지 않는다.
                self.assertNotIn("이것을 먼저 답한다", user_text(self.found(article), "11학기째인데 5학점만 들으면 등록금 얼마야?"))

    def test_a_compared_question_is_not_called_open(self):
        with patch.object(ai_chat, "is_open_case", return_value=True):
            self.assertFalse(ai_chat._leaves_it_open(self.found(), "11학기째인데 5학점만 들으면 등록금 얼마야?"))
            self.assertFalse(ai_chat._leaves_it_open(self.found(), "11학기째인데 등록금 얼마야?"))
            self.assertTrue(ai_chat._leaves_it_open(self.found(), "11학기째인데 등록금 안 내면 어떻게 돼?"))
            # 정해진 학기를 아직 다니는 학생은 몇 학점을 들어도 전액을 낸다. 「편입해서 4학기째인데 3학점만 들으면 등록금 깎여요?」에 그 사정은 적혀 있지 않다고 답했다(2027-01-01 실제 모델).
            for message, opened in (
                ("편입해서 4학기째인데 3학점만 들으면 등록금 깎여요?", False), ("2학년인데 5학점만 들으면 등록금 줄어?", False), ("가상건축학전공 12학기째인데 등록금 다 내?", False), ("9학기째인데 다음 학기 등록금 얼마야?", False),
                ("국가유공자 자녀인데 2학년 등록금 깎여요?", True), ("2학년인데 등록금 언제 내?", True), ("2학년인데 등록금 카드로 내도 돼?", True), ("2학년인데 기숙사비 깎여요?", True), ("등록금 깎여요?", True),
                ("10학기째인데 다음 학기 등록금 얼마야?", True), ("가상건축학전공 13학기째인데 등록금 다 내?", True), ("2학년인데 장학금 받으면 등록금 깎여요?", True),
            ):
                with self.subTest(message=message):
                    self.assertIs(ai_chat._leaves_it_open(self.found(self.FULL), message), opened)
            self.assertTrue(ai_chat._leaves_it_open(self.found(self.OTHER), "2학년인데 5학점만 들으면 등록금 줄어?"))


class SeasonNoteTests(unittest.TestCase):
    """계절수업으로 남은 학점을 채워 졸업하려는 질문에, 한 학기를 더 다녀야 하는 학생이 누구인지 적은 한 줄을 확인한다."""

    LEAVE = ("제3조(가상 겨울놀이)", "제3조(가상 겨울놀이) ① 가상 계절수업은 원하는 학생이 듣는다.\n② 휴학생이 계절수업 가상 별점으로 요건을 채워도 복학하고 한 학기를 다녀야 졸업할 수 있다.")
    COUNTED = ("제7조의2(가상 별점) ③", "③ 가상 계절수업에서 모은 별점은 졸업소요학점에 포함한다.")
    EARLIER = ("제9조(가상 조기졸업)", "제9조(가상 조기졸업) ① 가상 77학기 이상 등록하고 평점평균이 9.90 이상인 학생은 조기졸업할 수 있다.\n② 가상 신청은 달이 뜰 때 한다.")
    ASKED = "4학년인데 계절학기로 남은 학점 채우면 졸업돼?"

    @staticmethod
    def found(*articles, **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "article_path": path, "snippet": snippet} for path, snippet in articles]}

    def with_season(self, *articles, **extra):
        """계절수업의 절에 있는 조가 함께 갈 때"""

        result = self.found(*articles, **extra)
        result["citations"][0]["section"] = "제9장 가상 운영 제2절 계절수업"  # 하나만 있으면 된다.
        return result

    @staticmethod
    def note(leave="제3조 제2항", counted="(제7조의2 제3항)", registering=False):
        return (
            f"계절수업으로 졸업요건을 채우고도 한 학기를 더 이수해야 하는 학생은 휴학 중에 들은 학생뿐이다({leave}). "
            f"재학 중에 들은 학생은 계절수업의 학점으로 졸업요건을 채우면 졸업할 수 있다{counted}."
            f"{f' {ai_chat._NOT_REGISTERING_NOTE}' if registering else ''}\n\n"
        )

    @staticmethod
    def left(leave="제3조 제2항", early="", skipping=False):
        credits_alone = (
            f"계절수업으로 졸업에 필요한 학점을 다 채워도 등록한 학기 수와 평점평균까지 기준에 맞아야 조기졸업할 수 있다({early})."
            if early else "등록한 학기 수가 모자라는 학생은 계절수업으로 졸업에 필요한 학점을 다 채워도 졸업할 수 없다."
        )
        credits_alone += " 등록하지 않은 학기는 등록한 학기 수에 들지 않는다." if skipping else ""
        return f"{credits_alone} 복학한 뒤 한 학기를 더 이수하라는 규칙은 휴학 중에 계절수업을 들은 학생에게만 적용된다({leave}).\n\n"

    def test_the_note_says_whose_rule_it_is_right_before_the_answer_format(self):
        for message in (self.ASKED, "막학기인데 여름 계절로 3학점 메꾸면 끝이야?", "계절수업으로 채우면 한 학기 더 안 다녀도 돼?", "8학기째인데 과목 하나 비어. 계절로 채워도 돼?"):
            for markdown in (False, True):
                with self.subTest(message=message, markdown=markdown):
                    result = self.found(self.LEAVE, self.COUNTED)
                    sent = ai_chat.build_messages(result, message, markdown=markdown)
                    self.assertTrue(sent[1]["content"].endswith(f"</질문>\n\n{self.note()}{ai_chat.answer_format('ko', markdown=markdown)}"))
                    # 이 한 줄 말고는 아무것도 달라지지 않는다. 화면의 근거 카드가 쓰는 조문도 그대로다.
                    with patch.object(ai_chat, "_season_note", lambda result, message: ""):
                        plain = ai_chat.build_messages(result, message, markdown=markdown)
                    self.assertEqual([sent[0], sent[1]["content"].replace(self.note(), "")], [plain[0], plain[1]["content"]])
                    self.assertEqual(result, self.found(self.LEAVE, self.COUNTED))

    def test_a_student_who_cannot_graduate_yet_is_not_told_when_the_august_one_is(self):
        """아직 졸업할 수 없는 학생에게 후기졸업의 뜻까지 적어 보내면, 졸업할 수 있는지는 보지 않고 8월에 졸업한다고 답했다(2027-01-01 실제 모델)."""

        late = ("제8조(가상 후기졸업)", "제8조(가상 후기졸업) 가상 별점을 다 모은 학생은 후기에 졸업할 수 있다.")
        result = self.found(self.LEAVE, self.COUNTED, late)
        for message in ("8학기째인데 여름 계절로 채우면 8월에 졸업돼?", "작년에 복학해서 4학년 2학기 다니는데 여름 계절로 3학점 채우면 8월에 졸업돼?", "8월에 졸업할 수 있어?"):
            with self.subTest(message=message):
                self.assertIn(ai_chat._LATE_NOTE, user_text(result, message))
        # 계절수업으로 채우는 일을 묻지 않았으면 휴학을 말했어도 뜻을 적는다.
        for message in ("휴학을 한 학기만 해서 꼬였어. 이번 학기에 다 들으면 여름에 졸업해?", "석사 4학기째인데 8월에 졸업할 수 있어?"):
            with self.subTest(message=message):
                self.assertIn(ai_chat._LATE_NOTE, user_text(self.found(late), message))
        for message in (
            "휴학 중인데 여름 계절로 채우면 8월에 졸업돼?", "취준하느라 휴학했는데 여름에 6학점 몰아 듣고 8월에 졸업돼?",
            "4학년 1학기인데 여름 계절로 학점 다 채우면 8월에 졸업돼?", "여름 계절로 채워도 2학점이 비는데 8월에 졸업돼?",
        ):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._LATE_NOTE, user_text(result, message))
        for asked, sent in (("fictional: I will be done after this semester", 1), ("fictional: I am in the first semester of my fourth year", 0)):
            with self.subTest(asked=asked):
                # 조기졸업의 조가 함께 가면 풀이에 「졸업할 수 없다」는 말이 없다. 그때도 학기가 남았는지는 학생의 말에서 본다.
                for articles in (result, self.found(self.LEAVE, self.COUNTED, self.EARLIER, late)):
                    text = user_text({**articles, "search_words": "계절학기 졸업", "translated": "여름 계절학기로 채우면 8월에 졸업 가능 여부"}, asked, lang="en")
                    self.assertEqual(text.count(ai_chat._LATE_NOTE), sent)

    def test_comparing_the_costs_gets_how_each_is_set_and_no_winner(self):
        """두 조를 함께 보내기만 하면 어느 쪽이 싸다고 근거 없이 잘라 말했다(2027-01-01 실제 모델)."""

        fee = ("제8조(가상 놀이값)", "제8조(가상 놀이값) ① 가상 계절수업의 수강료는 학점당 가상 구슬로 낸다.\n② 가상 구슬은 달이 뜰 때 돌려준다.")
        extra = ("제5조(가상 등록금) ④", "④ 가상으로 더 다니는 학생은 다음과 같이 낸다.\n1. 별점이 적으면 가상 등록금의 9분의 8")
        both = (
            "초과학기의 등록금은 신청한 학점에 따라 다르다(제5조 제4항). 계절수업에는 학점마다 수강료를 내고, 그 금액은 총장이 학기마다 공고한다(제8조 제1항). "
            "어느 쪽이 싼지는 공고된 금액을 보아야 안다. 금액이 조문에 없어도 두 값이 어떻게 정해지는지 적은 조문으로 답한다.\n\n"
        )
        for message in ("3학점 남았는데 초과학기랑 계절 중에 뭐가 더 싸?", "계절로 졸업하는 게 9학기 등록보다 돈 덜 들어?"):
            with self.subTest(message=message):
                sent = user_text(self.found(self.LEAVE, self.COUNTED, fee, extra), message)
                self.assertIn(both, sent)
                self.assertNotIn(self.note(registering=True), sent)
        self.assertIn(both, user_text(self.found(fee, extra, translated="계절이랑 초과학기 중에 뭐가 더 싸?", search_words="계절학기 수강료 초과학기 등록금"), "fictional: which is cheaper?"))
        # 학점에 따라 달라지는 것이 몇 학기째부터인지 적은 조문이면 그 학기를 적는다. 적지 않으면 7학기를 다닌 학생에게도 학점만큼만 낸다고 답했다.
        since = ("제5조(가상 등록금) ④", "④ 11학기 이상(가상별빛은 13학기) 등록을 하고자 하는 자는 다음과 같이 낸다.\n1. 별점이 적으면 가상 등록금의 9분의 8")
        told = "등록금이 신청한 학점에 따라 달라지는 것은 11학기(가상별빛은 13학기)째부터다(제5조 제4항). 그 전의 학기는 몇 학점을 들어도 전액을 낸다. "
        rest, lacking = both[both.index("계절수업에는"):], "등록한 학기 수가 모자라는 학생은 계절수업으로 졸업에 필요한 학점을 다 채워도 졸업할 수 없다. 이것을 먼저 답한다. "
        again = "휴학 중에 계절수업으로 학점을 채운 학생은 복학해서 한 학기를 더 이수해야 졸업한다({}). 그 학기의 등록금은 계절수업을 들어도 낸다. "
        for message, citations, note in (
            ("3학점 남았는데 초과학기랑 계절 중에 뭐가 더 싸?", (fee, since), f"{told}{rest}"),
            ("7학기 다녔는데 계절로 졸업하는 게 한 학기 더 다니는 것보다 싸?", (fee, since), f"{lacking}{told}{rest}"),
            ("휴학 중인데 계절로 졸업하는 게 초과학기 다니는 것보다 싸?", (self.LEAVE, fee, since), f"{told}{again.format("제3조 제2항")}{rest}"),
            ("휴학 중인데 계절로 졸업하는 게 초과학기 다니는 것보다 싸?", (fee, since), f"{told}{rest}"),
        ):
            with self.subTest(message=message, citations=len(citations)):
                self.assertIn(note, user_text(self.found(*citations), message))
        # 더 다니는 학기의 등록금을 적은 조가 없으면 그 문장만 빠진다.
        self.assertIn(f"</질문>\n\n{ai_chat._EXTRA_NOTE}\n\n{both[both.index('계절수업에는'):]}", user_text(self.found(fee), "초과학기랑 계절 중에 뭐가 더 싸?"))
        for result, message in (
            (self.found(extra), "초과학기랑 계절 중에 뭐가 더 싸?"), (self.found(fee, extra), "계절학기 비싸?"), (self.found(fee, extra), "초과학기 비싸?"),
            (self.found(self.LEAVE, self.COUNTED, fee), self.ASKED),
        ):
            with self.subTest(message=message):
                self.assertNotIn("어느 쪽이 싼지", user_text(result, message))

    def test_the_meaning_of_an_extra_semester_is_left_out_when_the_season_note_goes(self):
        """「초과학기는 … 계절학기가 아니다」를 함께 보내면, 계절수업으로 끝낼 수 있는 9학기째 학생에게 한 학기를 더 다니라고 답했다(2027-01-01 실제 모델)."""

        result = self.found(self.LEAVE, self.COUNTED)
        for message in ("9학기째 다니는 초과학기생인데 2학점 남았어. 겨울 계절로 채우면 졸업돼?", "초과학기는 피하고 싶은데 계절로 채워서 졸업해도 돼?"):
            with self.subTest(message=message):
                sent = user_text(result, message)
                self.assertIn(self.note(), sent)
                self.assertNotIn(ai_chat._EXTRA_NOTE, sent)

    def test_who_is_on_leave_now(self):
        """휴학을 말한 학생이 지금 휴학 중인지 읽는다. 빈자리(`_`)에 들어갈 말은 `/`로 나눈다."""
        for expected, template, words in (
            (True, "작년에 복학했다가 _", "휴학 중인데/휴학중/휴학 상태인데/휴학생인데/휴학생이고/휴학생이에요/휴학생예요/휴학생입니다/휴학생이라/휴학생임/지금 휴학이고/현재 휴학이고/지금은 휴학이고"),
            (True, "휴학했고 복학_", "하면/할 건데/해야 하는데/하려고/ 안 하고/ 못 하고/ 예정/ 전/ 신청만 했고/ 시/ 때/은 내년/을 앞두고/도 아직/인데/이고/이라/이에요"),
            (True, "작년에 복학했다가 또 쉬었고 _", "복학 예정이야/복학하기 전이야/복학 전에 들으려고"),
            (True, "I came back once but now I am _", "on leave/on a leave"),
            (False, "복학했고 휴학 _", "중에 들었어/중이었을 때 들었어/중이던 때 들었어/중였을 때 들었어/중이 아니야/중은 아니야/중 아니야/상태에서 들었어/상태가 아니야"),
            (False, "휴학했는데 _", "돌아와서 다녀/돌아왔어/돌아온 학생이야/군대 다녀와서 다녀/군대 다녀왔어/군대 다녀온 학생이야/군대 갔다 와서 다녀/군대 갔다 왔어/군대 갔다 온 학생이야"),
            (False, "휴학_", "했었어/했다가 들었어/ 끝났어/ 한 적 있어/ 한 번도 못 해 봤어/은 한 적 없어/을 한 적 없어/도 한 적 없어/ 안 했어/ 안 하고 들어/ 없이 다녔어/생 아니야/중 아니야/ 상태 아니야/ 상태가 아니야/은 아니야/이 아니야/ 마치고 다녀/ 마쳤어"),
            (False, "휴학했고 _ 복학이라 지금 다녀", "작년 3월/지난 학기/올해"), (False, "_ from my leave", "I'm back/I’m back"),
            (False, "I _ from my leave", "came back/got back/am back/have been back/will be back/am now back/returned"),
            (False, "I _", "never took a leave/am not on leave/am no longer on leave/am not on a leave"),
            (False, "我休学后_", "复学了/返校了/回来了/回到学校了"), (False, "我_休学", "没/没有/从未/从没"), (False, "छुट्टी के बाद _ आया", "लौट/वापस"),
        ):
            for word in words.split("/"):
                message = template.replace("_", word)
                with self.subTest(message=message):
                    self.assertIs(ai_chat._on_leave_now({"search_words": "휴학"}, message), expected)
        # 휴학을 말하지 않은 질문은 읽지 않는다.
        self.assertFalse(ai_chat._on_leave_now({}, "4학년인데 계절학기로 채우면 졸업돼?"))

    def test_the_places_are_read_from_the_articles_that_go_along(self):
        # 조 번호를 코드에 적어 두면 규정이 바뀔 때 틀린 말이 된다.
        moved = ("제88조의4(가상 겨울놀이)", self.LEAVE[1].replace("제3조", "제88조의4").replace("②", "⑤"))
        unnumbered = ("제9조(가상 별점)", "가상 계절수업에서 모은 별점은 졸업소요학점에 포함한다.")
        one_line = (self.LEAVE[0], self.LEAVE[1].replace("\n", " ") + " ③ 가상 별점은 달에 적는다.")
        titled = ("제7조의2(가상 별점) ③", unnumbered[1])
        for articles, note in (
            ((one_line, titled), self.note()),
            ((moved, self.COUNTED), self.note("제88조의4 제5항")),
            ((unnumbered, self.LEAVE), self.note(counted="(제9조)")),
            ((self.LEAVE,), self.note(counted="")),
            # 포함하지 않는다고 바뀌면 그 조는 근거로 대지 않는다.
            ((self.LEAVE, ("제9조(가상 별점)", "가상 계절수업에서 모은 별점은 졸업소요학점에 포함하지 않는다.")), self.note(counted="")),
        ):
            with self.subTest(articles=articles):
                self.assertIn(f"</질문>\n\n{note}답 형식", user_text(self.found(*articles), self.ASKED))

    def test_the_note_sits_between_the_word_notes_and_the_counted_years(self):
        enrolled = (self.LEAVE[0], self.LEAVE[1].replace("원하는 학생이", "가상 재적생으로서 원하는 학생이"))
        longest = ("제8조(가상 연한)", "가상 학생이 다닐 수 있는 재학연한은 수업 연한의 2배까지로 정한다.")
        text = user_text(self.found(enrolled, self.COUNTED, longest), "복학하고 졸업하려면 몇 년까지 다닐 수 있어?")
        self.assertIn(f"</질문>\n\n{ai_chat._ENROLLED_NOTE}\n\n{self.note()}{ai_chat._STAY_NOTE}\n\n답 형식", text)

    def test_a_question_about_registering_again_is_told_that_a_graduate_does_not(self):
        # 등록금의 조만 읽으면, 계절학기로 졸업할 학생에게도 다음 학기 등록금을 내라고 답한다.
        self.assertIn("졸업하는 학생은 다음 학기에 등록하지 않", ai_chat._NOT_REGISTERING_NOTE)
        tuition = ("제6조(등록금)", "제6조(등록금) ③ 가상 66학기 이하 등록하는 학생은 가상 별점을 모두 낸다.")
        for lang, message, words in (
            ("ko", "계절학기로 채우면 다음 학기 등록 안 해도 돼?", ""), ("ko", "4학년인데 계절로 채우고 졸업하면 등록금 더 안 내지?", ""),
            ("en", "fictional: can I graduate and not register again?", "가상 계절수업"), ("en", "fictional: graduate without enrolling?", "가상 계절수업"),
            ("en", "FICTIONAL: GRADUATE, NO MORE TUITION?", "가상 계절수업"), ("en", "fictional: can I graduate?", "계절수업 등록"),
            ("zh", "虚构：毕业就不用注册了吧？", "가상 계절수업"), ("zh", "虚构：毕业就不用报到了吧？", "가상 계절수업"), ("zh", "虚构：毕业就不用交学费了吧？", "가상 계절수업"),
            ("hi", "काल्पनिक: स्नातक के बाद रजिस्ट्रेशन?", "가상 계절수업"), ("hi", "काल्पनिक: स्नातक के बाद फीस?", "가상 계절수업"), ("hi", "काल्पनिक: स्नातक के बाद फ़ीस?", "가상 계절수업"),
        ):
            with self.subTest(message=message, words=words):
                text = user_text(self.found(self.LEAVE, self.COUNTED, search_words=words), message, lang=lang)
                self.assertEqual(text.count(self.note(registering=True)), 1)
        for articles, message, note in (
            # 남은 과목을 다음 정규학기에 듣는 학생은 그 학기에 등록한다. 등록금을 물었으면 졸업의 글도 맞지 않는다.
            ((self.LEAVE, self.COUNTED, tuition), "계절로 3학점 채우고 남은 3학점은 2학기에 들으려는데 등록금 다 내야 해?", ""),
            ((self.LEAVE, self.COUNTED, tuition), "계절로 3학점 채우고 남은 3학점은 2학기에 들으려는데 졸업돼?", self.note()),
            ((self.LEAVE, self.COUNTED, tuition), self.ASKED, self.note(registering=True)),  # 말하지 않아도 등록금의 조가 함께 가면 그 조로 답한다.
            ((self.LEAVE, self.COUNTED, ("제6조(가상 등록금 돌려주기)", tuition[1])), self.ASKED, self.note()),
            ((self.LEAVE, self.COUNTED), self.ASKED, self.note()),
            ((self.LEAVE, self.COUNTED, tuition), "7학기째인데 계절로 채우고 졸업하면 등록금 안 내도 돼?", self.left(skipping=True)),
        ):
            with self.subTest(articles=articles, message=message):
                text = user_text(self.found(*articles), message)
                self.assertIn(f"</질문>\n\n{note}답 형식", text)
                self.assertEqual(ai_chat._NOT_REGISTERING_NOTE in text, ai_chat._NOT_REGISTERING_NOTE in note)
        # 앞 질문에 이어 물어 고쳐 쓴 말에 등록금이 빠졌어도, 학생이 적은 말에 있으면 등록금을 물은 것이다.
        later = self.found(self.LEAVE, self.COUNTED, tuition, search_words="가상 계절수업 졸업")
        self.assertNotIn("재학 중에 들은 학생은", user_text(later, "계절로 3학점 채우고 남은 3학점은 2학기에 들으려는데 등록금 다 내야 해?"))
        for articles, message in (((self.LEAVE, self.COUNTED, tuition), "계절학기 등록 언제 해?"), ((self.COUNTED, tuition), "계절학기로 채우면 다음 학기 등록 안 해도 돼?")):
            with self.subTest(articles=articles, message=message):
                self.assertNotIn(ai_chat._NOT_REGISTERING_NOTE, user_text(self.found(*articles), message))


    def test_a_student_who_will_not_register_is_told_that_it_does_not_count(self):
        # 이 문장이 없으면 「이번이 8학기째」라는 학생에게 이미 여덟 학기를 채웠다고 답한다.
        for lang, message, words in (
            ("ko", "8학기째인데 들을 과목이 없어요. 계절로 채우면 되는데 등록해야 해?", ""), ("ko", "7학기째인데 계절로 채우면 8학기 등록 안 해도 졸업돼?", ""), ("ko", "막학기 등록 없이 계절로 채우고 졸업돼?", ""),
            ("en", "fictional: nothing left to take in my last semester. must I register to graduate?", "가상 계절수업 졸업"), ("zh", "虚构：第七学期，不注册能毕业吗？", "가상 계절수업 졸업"),
            ("en", "fictional: seventh semester. can I skip paying and graduate?", "가상 계절수업 등록 없이 졸업"),
        ):
            with self.subTest(message=message):
                self.assertIn(self.left(skipping=True), user_text(self.found(self.LEAVE, self.COUNTED, search_words=words), message, lang=lang))
        for message in ("7학기째인데 계절로 채우면 졸업돼?", "4학년 1학기인데 계절로 다 채우면 바로 졸업돼요?"):
            with self.subTest(message=message):
                self.assertIn(self.left(), user_text(self.found(self.LEAVE, self.COUNTED), message))
        self.assertIn(self.left(early="제9조 제1항", skipping=True), user_text(self.found(self.LEAVE, self.COUNTED, self.EARLIER), "조기졸업하려고 하는데 계절로 채우면 8학기 등록 안 하고 졸업돼?"))

    def test_a_student_on_leave_now_is_told_that_they_register_again(self):
        # 휴학 중에 들은 학생은 복학하고 한 학기를 더 다녀야 한다. 「다음 학기에 등록하지 않는다」를 함께 보내면 거꾸로 읽는다.
        self.assertIn("등록금도 낸다", ai_chat._REGISTERING_AGAIN_NOTE)
        for lang, message, words in (
            ("ko", "휴학 중인데 계절로 채우면 다음 학기 등록 안 하고 졸업돼?", ""), ("ko", "휴학생인데 겨울 계절로 채우면 등록금 안 내고 졸업돼?", ""), ("ko", "지금은 휴학했고 계절로 채우면 등록 없이 졸업돼?", ""),
            ("ko", "휴학 상태로 계절만 듣고 등록 안 하고 졸업할래", ""), ("ko", "내년에 휴학하고 계절로 채우면 등록금 안 내도 졸업돼?", ""), ("ko", "복학 안 하고 계절로 채워서 등록금 없이 졸업돼?", ""),
            ("ko", "예전에 복학했다가 지금 휴학 중인데 계절로 채우면 등록 안 해도 졸업돼?", ""), ("ko", "복학하면 바로 졸업돼? 계절로 채우고 등록금 안 내려고", ""),
            ("en", "fictional: I'm on leave. Can I graduate without registering?", "휴학 가상 계절수업"), ("en", "fictional: I came back once and now I am on a leave. Graduate without registering?", "휴학 가상 계절수업"),
            ("zh", "虚构：我在休学，不注册能毕业吗？", "휴학 가상 계절수업"), ("hi", "काल्पनिक: मैं छुट्टी पर हूँ, बिना रजिस्ट्रेशन स्नातक?", "휴학 가상 계절수업"),
        ):
            with self.subTest(message=message):
                text = user_text(self.found(self.LEAVE, self.COUNTED, search_words=words), message, lang=lang)
                self.assertIn(f"{self.note().rstrip()} {ai_chat._REGISTERING_AGAIN_NOTE}\n\n답 형식" if lang == "ko" else f"{self.note().rstrip()} {ai_chat._REGISTERING_AGAIN_NOTE}\n\n", text)
                self.assertNotIn(ai_chat._NOT_REGISTERING_NOTE, text)
        # 등록을 말하지 않았으면 보내지 않는다.
        self.assertNotIn(ai_chat._REGISTERING_AGAIN_NOTE, user_text(self.found(self.LEAVE, self.COUNTED), "휴학 중인데 계절로 채우면 졸업돼?"))
        for lang, message, words in (
            ("ko", "작년 9월 복학인데 계절로 채우면 등록 안 해도 졸업돼?", ""), ("ko", "휴학 갔다 왔고 계절로 채우면 등록금 안 내고 졸업돼?", ""), ("ko", "휴학했다가 돌아왔는데 계절로 채우면 등록 안 해도 졸업돼?", ""), ("ko", "군휴학 다녀와서 계절로 채우면 등록 없이 졸업돼?", ""),
            ("ko", "휴학했었고 계절로 채우면 등록금 안 내고 졸업돼?", ""), ("ko", "휴학 끝나고 계절로 채우면 등록 안 하고 졸업돼?", ""), ("ko", "휴학은 한 적 없고 계절로 채우면 등록 안 해도 졸업돼?", ""), ("ko", "휴학 한 번도 안 했는데 계절로 채우면 등록금 내고 졸업해?", ""),
            ("ko", "휴학 안 했어요. 계절로 채우면 등록 안 하고 졸업돼?", ""), ("ko", "휴학 없이 다녔고 계절로 채우면 등록 안 해도 졸업돼?", ""), ("ko", "휴학생 아니고 재학생인데 계절로 채우면 등록금 안 내고 졸업돼?", ""), ("ko", "휴학 중에 들은 게 있고 지금은 복학했어요. 계절로 채우면 등록 안 하고 졸업돼?", ""),
            ("en", "fictional: I came back from leave. Graduate without registering?", "휴학 가상 계절수업"), ("en", "fictional: I returned last year. Graduate without registering?", "휴학 가상 계절수업"), ("en", "fictional: I'm not on leave. Graduate without registering?", "휴학 가상 계절수업"),
            ("en", "fictional: I never took a leave. Graduate without registering?", "휴학 가상 계절수업"), ("en", "fictional: I am back now. Graduate without registering?", "휴학 가상 계절수업"), ("en", "fictional: I'm no longer on leave. Graduate, no tuition?", "휴학 가상 계절수업"),
            ("zh", "虚构：我去年复学了，不注册能毕业吗？", "휴학 가상 계절수업"), ("zh", "虚构：我已经返校了，不注册能毕业吗？", "휴학 가상 계절수업"), ("zh", "虚构：我回来上学了，不注册能毕业吗？", "휴학 가상 계절수업"), ("zh", "虚构：我没休学过，不注册能毕业吗？", "휴학 가상 계절수업"), ("zh", "虚构：我从未休学，不注册能毕业吗？", "휴학 가상 계절수업"),
            ("hi", "काल्पनिक: मैं लौट आया हूँ, बिना रजिस्ट्रेशन स्नातक?", "휴학 가상 계절수업"), ("hi", "काल्पनिक: मैं वापस आ गया हूँ, बिना रजिस्ट्रेशन स्नातक?", "휴학 가상 계절수업"),
        ):
            with self.subTest(message=message):
                self.assertIn(self.note(registering=True), user_text(self.found(self.LEAVE, self.COUNTED, search_words=words), message, lang=lang))

    def test_the_five_year_major_is_told_how_many_semesters_it_takes(self):
        # 같은 항에 여러 학기 수가 나란히 있어서, 모델은 조기졸업의 학기 수를 이 전공의 것으로 읽었다.
        review = ("제8조(가상 졸업사정)", "제8조(가상 졸업사정) ① 가상 졸업은 44학기 이상 등록을 필한 학생이 한다. 다만, 건축학전공은 55학기 이상 등록을 필한 학생, 33학기 이상 등록을 필한 가상 학생으로 한다.")
        sentence = "건축학전공은 55학기 이상 등록해야 졸업할 수 있다(제8조 제1항). "
        for message in ("건축학전공인데 4년 다녔고 계절로 채우면 졸업돼?", "건축학과 4학년인데 계절로 채우면 졸업돼?"):
            with self.subTest(message=message):
                self.assertIn(f"</질문>\n\n{sentence}{self.left()}답 형식", user_text(self.found(self.LEAVE, self.COUNTED, review), message))
                self.assertIn(f"</질문>\n\n{self.left()}답 형식", user_text(self.found(self.LEAVE, self.COUNTED), message))
        asked = self.found(self.LEAVE, self.COUNTED, review, search_words="건축학전공 가상 계절수업 졸업")  # 외국어 질문의 전공 이름은 검색어에서 읽는다.
        self.assertIn(f"{sentence}{self.left()}", user_text(asked, "fictional: architecture, seventh semester. can I graduate after the summer class?", lang="en"))
        for message in ("7학기째인데 계절로 채우면 졸업돼?", "건축공학전공 7학기째인데 계절로 채우면 졸업돼?"):
            with self.subTest(message=message):
                self.assertIn(f"</질문>\n\n{self.left()}답 형식", user_text(self.found(self.LEAVE, self.COUNTED, review), message))

    def test_a_student_who_names_only_the_total_is_told_that_credits_are_not_all(self):
        # 이 문장이 없으면 「130학점을 채우면 졸업 요건이 완료된다」고 답했다. 들은 학점도 말한 질문에 붙이면, 두 수를 견주어 아직 모자란다고 답했다.
        more = ai_chat._NOT_ONLY_CREDITS_NOTE
        self.assertIn("학점 말고도", more)
        for lang, message, words, registering in (
            ("ko", "계절학기로 130학점 딱 맞추면 바로 졸업이죠?", "", False), ("ko", "계절로 160학점 채우면 등록금 안 내고 졸업돼?", "", True),
            ("en", "fictional: 130 credits with a summer class. Is that all I need to graduate?", "계절수업 130학점 졸업", False), ("zh", "虚构：暑期修满130学分就能毕业吗？", "계절수업 졸업", False), ("hi", "काल्पनिक: समर क्लास से 130 क्रेडिट, स्नातक?", "계절수업 졸업", False),
        ):
            for markdown in (False, True):
                with self.subTest(message=message, markdown=markdown):
                    sent = user_text(self.found(self.LEAVE, self.COUNTED, search_words=words), message, lang=lang, markdown=markdown)
                    self.assertTrue(sent.endswith(f"\n\n{self.note(registering=registering).rstrip()} {more}\n\n{ai_chat.answer_format(lang, markdown=markdown)}"))
        for message in (
            "총 140학점 필요한데 135학점 이수했고 계절로 채우면 졸업돼?", "127/130인데 계절로 채우면 졸업돼?", "지금 127학점인데 계절로 채우면 졸업돼?", "계절로 채우면 졸업돼?",
            "7학기째인데 계절로 130학점 채우면 졸업돼?", "계절 들어도 130학점이 안 채워지면 졸업은 어떡해?",
        ):
            with self.subTest(message=message):
                self.assertNotIn(more, user_text(self.found(self.LEAVE, self.COUNTED), message))

    def test_a_student_who_stays_short_of_credits_is_told_to_register(self):
        # 「계절수업으로 채우면 졸업할 수 있다」고만 적어 보내면, 다 듣고도 학점이 모자란 학생에게 등록하지 않아도 된다고 답한다.
        self.assertIn("모자라는 학생은 졸업할 수 없다", ai_chat._STILL_SHORT_NOTE)
        self.assertIn("다음 학기에 등록해", ai_chat._STILL_SHORT_NOTE)
        tuition = ("제6조(등록금)", "제6조(등록금) ③ 가상 66학기 이하 등록하는 학생은 가상 별점을 모두 낸다.")
        note = f"{ai_chat._STILL_SHORT_NOTE} 복학한 뒤 한 학기를 더 이수하라는 규칙은 휴학 중에 계절수업을 들은 학생에게만 적용된다(제3조 제2항).\n\n"
        for lang, message, words in (
            ("ko", "계절학기 들어도 졸업까지 별빛 학점이 모자라요. 다음 학기 등록해야 해?", ""), ("ko", "계절 들어도 학점 안 채워지면 어떡해?", ""),
            ("en", "fictional: even after the summer class I'll still be 2 credits short.", "가상 계절수업"), ("zh", "虚构：上完季节学期还差2学分", "가상 계절수업"),
            ("hi", "काल्पनिक: समर क्लास के बाद भी 2 क्रेडिट कम हैं।", "가상 계절수업"),
        ):
            for articles in ((self.LEAVE, self.COUNTED), (self.LEAVE, self.COUNTED, tuition)):
                for markdown in (False, True):
                    with self.subTest(message=message, articles=articles, markdown=markdown):
                        result = self.found(*articles, search_words=words)
                        sent = user_text(result, message, lang=lang, markdown=markdown)
                        self.assertTrue(sent.endswith(f"\n\n{note}{ai_chat.answer_format(lang, markdown=markdown)}"))
                        self.assertNotIn(ai_chat._NOT_REGISTERING_NOTE, sent)
        for articles, message, words, wanted in (
            # 등록할 학기가 남았다는 말이 먼저다. 학점보다 학기가 더 많이 남았다.
            ((self.LEAVE, self.COUNTED), "7학기째인데 계절 들어도 학점이 모자라요. 졸업돼?", "", self.left()),
            ((self.LEAVE, self.COUNTED), "계절 들었는데도 모자라요. 겨울 계절 또 들으면 졸업돼?", "", self.note()),
            # 외국어 질문의 검색어는 우리가 만든 말이라 학생이 모자란다고 한 것이 아니다.
            ((self.LEAVE, self.COUNTED), "fictional: can I graduate?", "계절수업 들어도 학점 모자라면", self.note()),
        ):
            with self.subTest(message=message, words=words):
                self.assertIn(f"</질문>\n\n{wanted}", user_text(self.found(*articles, search_words=words), message, lang="en" if words else "ko"))
        self.assertNotIn(ai_chat._STILL_SHORT_NOTE, user_text(self.found(self.COUNTED), "계절 들어도 학점 안 채워지면 어떡해?"))

    def test_a_student_who_lacks_more_than_one_season_gives_is_told_so(self):
        # 재학생은 졸업할 수 있다고만 적어 보내면, 모델은 모자란 학점과 한도를 견주지 않고 졸업할 수 있다고 답한다. 한도는 함께 가는 조에서 읽는다.
        def note(most="9", place="제5조", leave="제3조 제2항"):
            return (
                f"한 번의 계절수업에서 딸 수 있는 학점은 {most}학점까지다({place}). 그보다 많은 학점이 모자라는 학생은 계절수업을 듣고도 졸업할 수 없다. 다음 학기에 등록해 남은 학점을 채운다. "
                f"복학한 뒤 한 학기를 더 이수하라는 규칙은 휴학 중에 계절수업을 들은 학생에게만 적용된다({leave}).\n\n"
            )

        most = ("제5조(가상 한도)", "제5조(가상 한도) 가상 계절수업에서 취득하는 별점은 9학점까지로 한다. 다만, 가상 달놀이는 88학점까지로 한다.")
        for lang, message, words in (
            ("ko", "졸업까지 12학점 남았는데 여름 계절 들으면 끝나?", ""), ("ko", "학점이 12학점 비는데 추가 등록 안 하고 계절로 채워도 돼?", ""),
            ("en", "fictional: I'm 12 credits short. Can I graduate?", "가상 계절수업"), ("zh", "虚构：还差12学分，能毕业吗？", "가상 계절수업"), ("hi", "काल्पनिक: 12 क्रेडिट कम हैं, स्नातक हो जाऊँगा?", "가상 계절수업"),
        ):
            for markdown in (False, True):
                with self.subTest(message=message, markdown=markdown):
                    result = self.found(self.LEAVE, self.COUNTED, most, search_words=words)
                    sent = user_text(result, message, lang=lang, markdown=markdown)
                    self.assertTrue(sent.endswith(f"\n\n{note()}{ai_chat.answer_format(lang, markdown=markdown)}"))
        moved = ("제88조의4(가상 한도) ②", "② 가상 계절수업에서 취득한 별점은 모두 11학점까지만 센다.")
        tuition = ("제6조(등록금)", "제6조(등록금) ③ 가상 66학기 이하 등록하는 학생은 가상 별점을 모두 낸다.")
        for articles, message, wanted in (
            ((self.LEAVE, moved), "졸업까지 12학점 남았는데 여름 계절 들으면 끝나?", note("11", "제88조의4 제2항")),
            ((most, tuition, self.LEAVE), "졸업까지 12학점 남았는데 계절 들으면 등록금 안 내도 돼?", note()),
            ((self.LEAVE, self.COUNTED, most), "졸업까지 9학점 남았는데 여름 계절 들으면 끝나?", self.note()),
            ((self.LEAVE, self.COUNTED, most), "졸업까지 12학점 남았는데 여름이랑 겨울 계절 들으면 끝나?", self.note()),
            ((self.LEAVE, self.COUNTED), "졸업까지 6학점 남았는데 여름 계절 들으면 끝나?", self.note()),
            # 등록할 학기가 남았거나 다 듣고도 모자란다고 말했으면 그 말이 먼저다.
            ((self.LEAVE, self.COUNTED, most), "7학기째이고 졸업까지 12학점 남았는데 계절 들으면 끝나?", self.left()),
            ((self.LEAVE, self.COUNTED, most), "졸업까지 12학점 남았는데 계절 들어도 3학점이 모자라. 어떡해?", f"{ai_chat._STILL_SHORT_NOTE} 복학한 뒤"),
            ((self.LEAVE, self.COUNTED, most), "계절 들어도 12학점이 모자라. 졸업은 어떡해?", f"{ai_chat._STILL_SHORT_NOTE} 복학한 뒤"),
        ):
            with self.subTest(articles=articles, message=message):
                self.assertIn(f"</질문>\n\n{wanted}", user_text(self.found(*articles), message))
        # 한도를 적은 조가 함께 가지 않으면 아무 글도 보내지 않는다. 재학생은 채우면 졸업한다고만 보내니 12학점을 다 채워 졸업할 수 있다고 답했다.
        for articles in ((self.LEAVE, self.COUNTED), (self.LEAVE, self.COUNTED, ("제5조(가상 한도)", "가상 정규학기에서 취득하는 별점은 9학점까지로 한다."))):
            for message in ("졸업까지 12학점 남았는데 여름 계절 들으면 끝나?", "졸업까지 7학점 남았는데 여름 계절 들으면 끝나?", "졸업까지 12학점 남았는데 8학점은 가을에 듣고 나머지는 계절 들으면 끝나?"):
                with self.subTest(articles=articles, message=message):
                    self.assertNotIn("계절수업", user_text(self.found(*articles), message).split("</질문>")[1])
        for articles, message, words in (
            ((self.COUNTED, most), "졸업까지 12학점 남았는데 여름 계절 들으면 끝나?", ""),
            # 외국어 질문의 검색어는 우리가 만든 말이라 학생이 모자란다고 한 것이 아니다.
            ((self.LEAVE, self.COUNTED, most), "fictional: can I graduate?", "졸업까지 12학점 부족 계절수업"),
        ):
            with self.subTest(message=message, words=words):
                self.assertNotIn("한 번의 계절수업에서", user_text(self.found(*articles, search_words=words), message, lang="en" if words else "ko"))

    def test_a_student_who_fills_up_by_retaking_a_passed_course_is_told_that_credits_do_not_grow(self):
        # 재수강하면 앞서 딴 학점이 취소된다. 재학생은 채우면 졸업할 수 있다고만 적어 보내면, 재수강으로도 학점이 채워진다고 답한다.
        cancelled = ("제7조의2(가상 별점) ④", "④ 가상 재수강하였을 경우 그 이전에 취득한 학점 및 별점은 달이 질 때 취소한다.")
        self.assertIn("늘지 않는다", ai_chat._RETAKEN_CREDITS_NOTE)

        def note(place="제7조의2 제4항", leave=" 복학한 뒤 한 학기를 더 이수하라는 규칙은 휴학 중에 계절수업을 들은 학생에게만 적용된다(제3조 제2항)."):
            return f"{ai_chat._RETAKEN_CREDITS_NOTE}({place}). 모자란 학점은 아직 학점을 따지 못한 과목으로 채운다.{leave}\n\n"

        for lang, message, words in (
            ("ko", "127학점인데 여름 계절에 C 받은 3학점짜리 재수강하면 졸업돼?", ""), ("ko", "3학점 모자란데 이미 들은 과목 계절로 다시 들으면 졸업돼?", ""),
            ("en", "fictional: I'm 3 credits short. Can I retake a class I got a C in this summer and graduate?", "가상 계절수업"), ("zh", "虚构：还差3学分，暑期重修一门拿过C的课能毕业吗？", "가상 계절수업"),
            ("hi", "काल्पनिक: 3 क्रेडिट कम हैं, समर में C वाला कोर्स दोबारा करके ग्रेजुएट हो जाऊँगा?", "가상 계절수업"),
        ):
            for markdown in (False, True):
                with self.subTest(message=message, markdown=markdown):
                    sent = user_text(self.found(self.LEAVE, self.COUNTED, cancelled, search_words=words), message, lang=lang, markdown=markdown)
                    self.assertTrue(sent.endswith(f"\n\n{note()}{ai_chat.answer_format(lang, markdown=markdown)}"))
        most = ("제5조(가상 한도)", "제5조(가상 한도) 가상 계절수업에서 취득하는 별점은 9학점까지로 한다.")
        moved = ("제88조의4(가상 별점)", "가상 재수강하였을 경우 그 이전에 취득한 학점은 취소하지 아니할 수 없다.")
        retaking = "3학점 모자란데 C 받은 과목 계절에 재수강하면 졸업돼?"
        for articles, message, wanted in (
            ((self.LEAVE, moved), retaking, note("제88조의4")),
            # 그 규칙이 함께 가지 않으면 아무 글도 보내지 않는다. 재학생은 채우면 졸업할 수 있다는 글은 이 학생에게 틀린 말이다.
            ((self.LEAVE, self.COUNTED), retaking, "답 형식"),
            ((self.LEAVE, self.COUNTED, ("제9조(가상 별점)", "가상 재수강하였을 경우 그 이전에 취득한 학점도 함께 센다.")), retaking, "답 형식"),
            # F를 받은 과목은 재수강하면 학점이 는다.
            ((self.LEAVE, self.COUNTED, cancelled), "3학점 모자란데 F 받은 과목 계절에 재수강하면 졸업돼?", self.note()),
            # 등록할 학기가 남았거나 한 번에 딸 수 있는 것보다 많이 모자란다고 말했으면 그 말이 먼저다.
            ((self.LEAVE, self.COUNTED, cancelled), "7학기째이고 3학점 모자란데 C 받은 과목 계절에 재수강하면 졸업돼?", self.left()),
            ((self.LEAVE, most, cancelled), "12학점 모자란데 C 받은 과목 계절에 재수강하면 졸업돼?", "한 번의 계절수업에서"),
        ):
            with self.subTest(articles=articles, message=message):
                self.assertIn(f"</질문>\n\n{wanted}", user_text(self.found(*articles), message))
        self.assertIn(f"</질문>\n\n{note(leave='')}", user_text(self.with_season(self.COUNTED, cancelled), retaking))
        # 외국어 질문의 검색어는 우리가 만든 말이라 학생이 재수강한다고 한 것이 아니다.
        self.assertIn(f"</질문>\n\n{self.note()}", user_text(self.found(self.LEAVE, self.COUNTED, cancelled, search_words=f"계절수업 {retaking}"), "fictional: can I graduate?", lang="en"))

    def test_a_student_with_more_credits_than_needed_is_not_told_that_they_lack_some(self):
        # 「졸업은 130학점인데 지금 142학점」을 12학점이 모자란다고 읽고 졸업할 수 없다는 글을 보냈다.
        most = ("제5조(가상 한도)", "제5조(가상 한도) 가상 계절수업에서 취득하는 별점은 9학점까지로 한다.")
        for lang, message, words in (
            ("ko", "졸업은 130학점인데 지금 142학점이고 필수 하나만 남았어요. 여름 계절로 들으면 졸업돼요?", ""), ("ko", "이미 142학점인데 130학점이면 되잖아요. 계절로 필수 하나 들으면 졸업이죠?", ""),
            ("en", "fictional: I need 130 credits and I'm at 142. Can I take the last required class in summer and graduate?", "가상 계절수업"), ("zh", "虚构：毕业要130学分，我现在有142学分，暑期修完必修课能毕业吗？", "가상 계절수업"),
            ("hi", "काल्पनिक: 130 क्रेडिट चाहिए और मेरे पास 142 हैं, समर में एक कोर्स करके ग्रेजुएट हो जाऊँगा?", "가상 계절수업"),
        ):
            with self.subTest(message=message):
                self.assertIn(f"\n\n{self.note()}", user_text(self.found(self.LEAVE, self.COUNTED, most, search_words=words), message, lang=lang))
        # 어느 쪽이 들은 학점인지 모르면 졸업할 수 없다고 하지 않고 한도만 함께 적는다.
        sentences = f"{self.note().rstrip()} 한 번의 계절수업에서 딸 수 있는 학점은 9학점까지다(제5조)."
        self.assertIn(f"</질문>\n\n{sentences}\n\n답 형식", user_text(self.found(self.LEAVE, self.COUNTED, most), "학점이 142랑 130인데 계절로 필수 하나 들으면 졸업돼?"))

    def test_a_student_who_says_they_are_taking_time_off_is_not_taken_for_an_enrolled_one(self):
        # 휴학이라는 말이 없어도 휴학생이다. 휴학생의 규칙이 함께 가지 않으면, 재학생은 졸업할 수 있다는 말만 남아 거꾸로 답한다.
        for resting in ("쉬는 중인데", "쉬는중인데", "쉬고 있는데", "쉬고있는데", "쉬는 동안", "쉬는 학기인데", "쉬면서 일하는데"):
            with self.subTest(resting=resting):
                message = f"지금 학교 {resting} 계절로 3학점 채우면 졸업돼?"
                self.assertIn("</질문>\n\n답 형식", user_text(self.with_season(self.COUNTED), message))
                self.assertIn(f"</질문>\n\n{self.note()}", user_text(self.found(self.LEAVE, self.COUNTED), message))
        self.assertIsNone(ai_chat._RESTING.search("한 학기도 쉬지 않고 다녔는데"))

    def test_two_numbers_that_disagree_only_bring_the_most_a_season_gives(self):
        # 「친구는 12학점, 저는 3학점 남았는데」를 12학점 모자란 학생으로 읽으면, 졸업할 수 있는 학생에게 못 한다고 답한다.
        most = ("제5조(가상 한도)", "제5조(가상 한도) 가상 계절수업에서 취득하는 별점은 9학점까지로 한다.")
        for message, registering in (("친구는 12학점 남았고 저는 3학점 남았는데 여름 계절 들으면 졸업돼?", False), ("친구는 12학점 남았고 저는 3학점 남았는데 계절 들으면 다음 학기 등록 안 해도 돼?", True)):
            with self.subTest(message=message):
                sentences = f"{self.note().rstrip()} 한 번의 계절수업에서 딸 수 있는 학점은 9학점까지다(제5조)."
                self.assertIn(f"</질문>\n\n{sentences}{f' {ai_chat._NOT_REGISTERING_NOTE}' if registering else ''}\n\n답 형식", user_text(self.found(self.LEAVE, self.COUNTED, most), message))

    def test_a_student_with_semesters_left_is_told_that_the_credits_are_not_enough(self):
        # 재학생은 졸업할 수 있다고만 적어 보내면, 7학기째인 학생이나 3학년에게도 바로 졸업한다고 답한다.
        for lang, message, words in (
            ("ko", "7학기째인데 계절학기로 남은 학점 채우면 졸업돼?", ""), ("ko", "계절로 채워서 한 학기 먼저 졸업하고 싶어", ""), ("ko", "2학년인데 계절학기로 다 채우면 졸업돼?", ""),
            ("en", "fictional: 7th semester, can I graduate?", "가상 계절수업"), ("zh", "虚构：我大三，能毕业吗？", "가상 계절수업"),
            ("hi", "काल्पनिक: मैं छठे सेमेस्टर में हूँ, स्नातक हो जाऊँगा?", "가상 계절수업"), ("en", "fictional: is it enough?", "7학기 계절수업 졸업"),
        ):
            for markdown in (False, True):
                with self.subTest(message=message, markdown=markdown):
                    result = self.found(self.LEAVE, self.COUNTED, search_words=words)
                    sent = user_text(result, message, lang=lang, markdown=markdown)
                    with patch.object(ai_chat, "_season_note", lambda result, message: ""):
                        plain = user_text(result, message, lang=lang, markdown=markdown)
                    self.assertEqual(sent.count(self.left()), 1)
                    self.assertEqual(sent.replace(self.left(), ""), plain)
        moved = ("제88조의4(가상 겨울놀이)", self.LEAVE[1].replace("제3조", "제88조의4").replace("②", "⑤"))
        self.assertIn(self.left("제88조의4 제5항"), user_text(self.found(moved), "7학기째인데 계절로 채우면 졸업돼?"))
        for articles, message in (((self.COUNTED,), "7학기째인데 계절로 채우면 졸업돼?"), ((self.LEAVE, self.COUNTED), "7학기째인데 계절학기 몇 학점까지 들어?")):
            with self.subTest(articles=articles, message=message):
                self.assertNotIn("등록한 학기 수가", user_text(self.found(*articles), message))

    def test_the_grade_average_is_named_when_the_rule_for_graduating_early_goes_along(self):
        # 조기졸업에는 등록한 학기 말고 평점도 있어야 한다. 그 조가 함께 가지 않으면 평점을 말하지 않는다.
        path, snippet = self.EARLIER
        for articles, message, words, note in (
            ((self.LEAVE, self.COUNTED, self.EARLIER), "조기졸업하고 싶은데 계절학기로 학점만 채우면 돼?", "", self.left(early="제9조 제1항")),
            ((self.LEAVE, ("제44조의3(가상 조기졸업)", snippet.replace("제9조", "제44조의3").replace("①", "④"))), "계절로 채워서 한 학기 먼저 졸업할래", "", self.left(early="제44조의3 제4항")),
            ((self.LEAVE, self.EARLIER), "fictional: can I finish early?", "가상 계절수업 졸업", self.left(early="제9조 제1항")),
            ((self.LEAVE, (path, snippet.replace("평점평균이 9.90 이상인", "가상 별점을 모은"))), "조기졸업하고 싶은데 계절학기로 학점만 채우면 돼?", "", self.left()),
            ((self.LEAVE, (path, snippet.replace("가상 77학기 이상 등록하고 ", ""))), "조기졸업하고 싶은데 계절학기로 학점만 채우면 돼?", "", self.left()),
            ((self.LEAVE, (path, "제9조(가상 조기졸업) 가상 77학기 이상 등록하고 평점평균이 9.90 이상인 조기졸업 희망자는 신청서를 낸다.")), "조기졸업하고 싶은데 계절학기로 학점만 채우면 돼?", "", self.left()),
            ((self.LEAVE, self.COUNTED, self.EARLIER), self.ASKED, "", self.note()),
            # 두 과정을 이어 하는 학생의 평점은 같은 조의 다른 항에 있어서, 조까지만 적는다.
            ((self.LEAVE, self.EARLIER), "학·석사연계과정인데 계절로 채우면 조기졸업돼?", "", self.left(early="제9조")),
            ((self.LEAVE, self.EARLIER), "학석사 연계인데 계절로 채우면 조기졸업돼?", "", self.left(early="제9조")),
            ((self.LEAVE, self.EARLIER), "연계과정 학생인데 계절로 채우면 조기졸업돼?", "", self.left(early="제9조")),
            ((self.LEAVE, self.EARLIER), "fictional: can I finish my degree early?", "학사 석사 연계과정 졸업", self.left(early="제9조")),
        ):
            with self.subTest(articles=articles, message=message):
                self.assertIn(f"</질문>\n\n{note}", user_text(self.found(*articles, search_words=words), message, lang="en" if words else "ko"))

    def test_each_sentence_goes_with_its_own_article_when_the_rule_for_students_on_leave_does_not(self):
        # 휴학생의 규칙은 물은 말이 조금만 달라도 다섯 조문에서 밀려난다. 나머지 문장까지 함께 빠지면, 모델은 등록금의 조를 읽고 또 등록하라고 답한다.
        with_season = self.with_season
        tuition = ("제6조(등록금)", "제6조(등록금) ③ 가상 66학기 이하 등록하는 학생은 가상 별점을 모두 낸다.")
        most = ("제5조(가상 한도)", "제5조(가상 한도) 가상 계절수업에서 취득하는 별점은 9학점까지로 한다.")
        opened = ("제4조(가상 과목)", "제4조(가상 과목) 가상 과목은 달이 뜨면 연다.")
        enrolled = "재학 중에 들은 학생은 계절수업의 학점으로 졸업요건을 채우면 졸업할 수 있다(제7조의2 제3항)."
        lacking = "그보다 많은 학점이 모자라는 학생은 계절수업을 듣고도 졸업할 수 없다. 다음 학기에 등록해 남은 학점을 채운다."
        for articles, message, words, note in (
            ((self.COUNTED,), self.ASKED, "", enrolled),
            ((self.COUNTED, tuition), self.ASKED, "", f"{enrolled} {ai_chat._NOT_REGISTERING_NOTE}"),
            ((self.COUNTED,), "계절학기로 채우면 다음 학기 등록 안 해도 돼?", "", f"{enrolled} {ai_chat._NOT_REGISTERING_NOTE}"),
            # 등록을 함께 말했으면, 때를 물었어도 남은 학기를 물은 것이다.
            ((self.COUNTED,), "여름 계절로 채우면 9학기 등록은 언제 해?", "", f"{enrolled} {ai_chat._NOT_REGISTERING_NOTE}"),
            ((self.COUNTED,), "7학기째인데 계절로 채우면 졸업돼?", "", "등록한 학기 수가 모자라는 학생은 계절수업으로 졸업에 필요한 학점을 다 채워도 졸업할 수 없다."),
            ((opened, self.EARLIER), "조기졸업하고 싶은데 계절학기로 학점만 채우면 돼?", "", "계절수업으로 졸업에 필요한 학점을 다 채워도 등록한 학기 수와 평점평균까지 기준에 맞아야 조기졸업할 수 있다(제9조 제1항)."),
            ((opened,), "계절 들어도 학점 안 채워지면 어떡해?", "", ai_chat._STILL_SHORT_NOTE),
            ((self.COUNTED, most), "졸업까지 12학점 남았는데 여름 계절 들으면 끝나?", "", f"한 번의 계절수업에서 딸 수 있는 학점은 9학점까지다(제5조). {lacking}"),
            ((self.COUNTED, most), "학점 열두 개 모자란데 여름 계절 들으면 졸업돼?", "", f"한 번의 계절수업에서 딸 수 있는 학점은 9학점까지다(제5조). {lacking}"),
            ((self.COUNTED,), "fictional: can I graduate with it?", "가상 계절수업", enrolled),
            ((self.COUNTED,), "虚构：能毕业吗？", "가상 계절수업", enrolled),
            ((self.COUNTED,), "काल्पनिक: स्नातक हो जाऊँगा?", "가상 계절수업", enrolled),
        ):
            with self.subTest(articles=articles, message=message):
                self.assertIn(f"</질문>\n\n{note}\n\n답 형식", user_text(with_season(*articles, search_words=words), message))
        path, snippet = self.LEAVE
        for found, articles, message, words in (
            # 휴학한 학생에게는 한 학기를 더 다니라는 규칙까지 있어야 맞는 말이다.
            (with_season, (self.COUNTED,), "휴학 중인데 계절학기로 채우면 졸업돼?", ""),
            (with_season, (self.COUNTED,), "fictional: can I graduate with it?", "휴학 가상 계절수업"),
            (with_season, (self.COUNTED,), "졸업 전에 듣는 계절학기인데 취소하면 환불돼?", ""),
            (with_season, (opened,), self.ASKED, ""),
            # 학점이 어떻게 되는지 적은 조가 없으면 등록금 이야기만 남는다.
            (with_season, (opened,), "계절학기로 채우면 다음 학기 등록 안 해도 돼?", ""),
            (with_season, (opened, tuition), self.ASKED, ""),
            (self.found, (self.COUNTED,), self.ASKED, ""),  # 계절수업의 조가 하나도 없으면 계절수업을 물은 것이 아니다.
            # 규정이 바뀌어 휴학생의 규칙이 다른 말이 되면, 재학생의 문장도 맞는지 알 수 없다.
            (with_season, ((path, snippet.replace("한 학기", "두 학기")), self.COUNTED), self.ASKED, ""),
            (with_season, ((path, snippet.replace("휴학생이", "가상 학생이")), self.COUNTED), self.ASKED, ""),
        ):
            with self.subTest(articles=articles, message=message, words=words):
                result = found(*articles, search_words=words)
                with patch.object(ai_chat, "_season_note", lambda result, message: ""):
                    plain = user_text(result, message)
                self.assertEqual(user_text(result, message), plain)

    def test_no_note_for_another_question_or_without_the_rule(self):
        path, snippet = self.LEAVE
        for articles, message in (
            ((self.LEAVE, self.COUNTED), "계절학기 몇 학점까지 들을 수 있어?"),
            ((self.LEAVE, self.COUNTED), "계절학기 하나 더 들을 수 있어?"),
            ((self.LEAVE, self.COUNTED), "8학기째인데 계절학기 환불 돼?"),
            ((self.COUNTED,), self.ASKED),
            (((path, snippet.replace("한 학기", "두 학기")), self.COUNTED), self.ASKED),  # 규정이 바뀌면 풀이가 틀린 말이 된다.
            (((path, snippet.replace("휴학생이", "가상 학생이")), self.COUNTED), self.ASKED),
        ):
            with self.subTest(articles=articles, message=message):
                self.assertNotIn("학생뿐이다", user_text(self.found(*articles), message))

    def test_a_foreign_question_is_judged_by_itself_and_by_its_korean_search_words(self):
        for lang, finishing, other in (
            ("en", "fictional: can I graduate with it?", "fictional: how many?"), ("zh", "虚构：能毕业吗？", "虚构：多少？"), ("hi", "काल्पनिक: स्नातक हो जाऊँगा?", "काल्पनिक: कितने?"),
        ):
            for message, words, sent in ((finishing, "가상 계절수업", True), (other, "계절학기 졸업 학점", True), (other, "계절학기 학점", False)):
                with self.subTest(lang=lang, message=message, words=words):
                    text = user_text(self.found(self.LEAVE, self.COUNTED, search_words=words), message, lang=lang)
                    self.assertEqual(self.note() in text, sent)

    def test_an_answer_that_repeats_the_note_keeps_it(self):
        # 지침을 베낀 문장은 지우지만, 이 풀이는 그대로 옮겨 적어도 정상 답이다.
        for message, note in (
            (self.ASKED, self.note()), ("7학기째인데 계절학기로 남은 학점 채우면 졸업돼?", self.left()), ("계절학기로 채우면 다음 학기 등록 안 해도 돼?", self.note(registering=True)),
        ):
            answer = "제3조에 따르면 다음과 같습니다.\n\n- " + note.strip().replace(". ", ".\n- ")
            chat = ai_chat.AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=answer))]))

            async def collect(chat=chat, message=message):
                return [event async for event in chat.events(self.found(self.LEAVE, self.COUNTED), message, "fast", markdown=True)]

            with self.subTest(message=message):
                self.assertEqual(answer_text(run_without_sockets(collect())), answer)


class ConditionWordsTests(unittest.TestCase):
    """풀이를 붙일지 가르는 말을 하나씩 본다. 말 하나가 빠지면 그 말을 쓴 학생에게만 풀이가 엉뚱하게 붙어서, 다른 시험으로는 알아채기 어렵다."""

    def check(self, *rows):
        for read, goes, sentence, words in rows:
            for word in words.split("|"):
                with self.subTest(sentence=sentence.format(word)):
                    self.assertIs(bool(read(sentence.format(word))), goes)

    def test_which_semester_the_student_means(self):
        finished = ai_chat._finished_a_term
        self.check(
            (finished, True, "4학년 {} 6학점이 모자라요.", "다닌 뒤|모두 다녔는데|전부 다녔는데|꽉 채웠는데|이수한 뒤|이수했는데|이수하였는데|이수하고 보니|이수 완료했는데|마치고 나니|마친 뒤|마쳤는데|끝나서|끝났는데|끝낸 뒤|끝냈는데|채우고 나니|채운 뒤"),
            (finished, False, "4학년 {} 등록금 얼마예요?", "끝나 갈 때|끝나감|끝나가는데|마치기 전에|마치려면|이수하고 있는데|이수 중인데"),
            (ai_chat._BEYOND_YEARS.search, True, "{} 등록금 얼마예요?", "추가 학기|초과 학기|더 다녀도|더 다닐 건데|더 다니면|더 등록하면|졸업을 못 하면|졸업은 못 하면|졸업도 못 하면|졸업이 안 되면|졸업이 안 돼서|졸업 안 하면|졸업 안 해서|졸업할 수 없으면"),
            (ai_chat._CANNOT_GRADUATE.search, True, "{} 등록금 얼마예요?", "졸업을 못 하면|졸업은 못 하면|졸업도 못 하면|졸업이 안 되면|졸업이 안 돼서|졸업하지 못하면|졸업할 수 없으면"),
            (ai_chat._SHORT_OF_CREDITS.search, True, "4학년인데 {} 등록금 얼마예요?", "학점이 모자라요.|학점이 부족해요.|학점을 못 채웠어요.|학점을 못 따서|학점을 못 땄어요.|학점을 못 딴 상태예요.|모자란 학점이 있어요.|부족한 학점이 있어요.|졸업이 늦어져요.|졸업이 밀려서|졸업이 밀리면|졸업이 밀렸어요.|추가로 다니면"),
            (ai_chat._moving_up, False, "3학년 되려면 {} 몇 학점 필요해요?", "전공학점|교양 학점|기초 학점|전필 학점|전선 학점|교필 학점"), (ai_chat._moving_up, True, "3학년 되려면 {} 몇 학점 필요해요?", "모두|최소"),
            (ai_chat._AWAY_FROM_SCHOOL.search, True, "{} 5년째예요.", "돌아온 뒤|돌아오고|돌아와서|돌아왔는데"),
        )

    def test_who_puts_off_graduating(self):
        self.check(
            (ai_chat._NOT_PUTTING_OFF.search, True, "{} 장학금 돼요?", "졸유 안 하고|졸업유예 안 할 건데|졸업유예 안 해요.|졸업유예하지 않고|졸업유예하지 말고|졸업유예 말고|졸업유예 대신|졸업유예 아니고|졸업유예 없이|졸업유예 빼고|졸업유예 취소하면|졸업을 미루지 않고|졸업을 미루지 말고|졸업 안 미루고|졸업 안 미뤄요.|졸업 안 미룰 건데|졸업 안 미룬 상태예요."),
            (ai_chat._BEFORE_PUTTING_OFF.search, True, "졸업유예하려는데 {}", "이번 학기 장학금 돼요?|지금 4학년이에요.|지금 8학기째예요.|지금 장학금은요?|지금 받는 장학금은요?|이미 나온 장학금은요?|받은 장학금은요?|받던 장학금은요?|장학금 받고 있어요.|장학금 돌려줘요?|장학금 반환해요?|장학금 뱉어내요?|장학금 취소돼요?|장학금은 그대로예요?"),
            (ai_chat._PUT_OFF_ALREADY.search, True, "{} 이번 학기 장학금 돼요?", "졸업유예 중인데|졸유 중인데|졸업유예 상태인데|졸업유예했는데|졸업유예생인데|졸업유예된 학생인데"),
        )

    def test_how_many_credits_are_taken(self):
        several = ai_chat._SEVERAL_COURSES.search
        self.check(
            (several, True, "3학점 {} 들으면 장학금 돼요?", "한두 과목|두 과목|세 과목|서너 과목|네 과목|다섯 과목|여섯 과목|일곱 과목|2과목|9과목|두 개|두 강의|두 강좌|두 가지|과목 둘|과목을 셋|과목 넷|강의 둘|강좌 둘|여러 과목|각각|3학점씩"),
            (several, False, "이번에 {} 6학점 들으면 장학금 돼요?", "모두 개설된|2개월 전에|2개년 계획으로|2개 학기 전부터|2026 강의계획서대로|한 과목만"),
            (several, True, "fictional: {} of 3 credits?", "two courses|three courses|four courses|five courses|six courses|seven courses|2 courses|two classes|two subjects|two big 3-credit courses|2 big courses"),
            (several, False, "fictional: {}?", "only 4 credits of classes|one course"),
            (several, True, "काल्पनिक: {}?", "दो कोर्स|तीन कोर्स|चार कोर्स|पाँच कोर्स|पांच कोर्स|2 कोर्स|दो विषय|दो क्लास|दो सब्जेक्ट"),
            (several, True, "虚构：{}门课？", "两|二|三|四|五|六|七|2"),
            (ai_chat._CREDITS_LOST.search, True, "3학점 {} 장학금 못 받아요?", "취소하면|드랍하면|드롭하면|빼면|뺐는데|뺀 뒤|포기하면|철회하면|F 받으면|에프 받으면|날리면|날려서|날렸는데|미만이면|이하면|못 채우면|못 따면|못 들으면|안 채우면|안 되면|안 돼도"),
            (ai_chat._CREDITS_LOST.search, False, "3학점 {} 장학금 돼요?", "PDF로 신청했는데|full로 들으면|밖에 못 들으면|밖에 안 되는데"),
            (ai_chat._SAID_AGAIN.search, True, "{} 들으면 얼마예요?", "3학점이 모자라서 3학점만|3학점 부족해서 3학점만|3학점 남았는데 3학점만|3학점 남은 상태라 3학점만|3학점 더 남아서 3학점만|3학점뿐이라 3학점만"),
            (ai_chat._SAID_AGAIN.search, False, "{} 들으면 얼마예요?", "13학점 남아서 3학점만|3학점 남아서 13학점만|3학점 부족하고 계절로 3학점만|교양 3학점 남아서 전공 3학점만|전공 3학점 남아서 교양 3학점만|3학점 남아서 과목당 3학점만|3학점 남아서 재수강 3학점만|3학점 남았는데 6학점만"),
            (ai_chat._AID_BY_ANOTHER_RULE.search, True, "장학금 언제 {}?", "나와요|나오나요|들어와요|입금돼요|지급돼요"),
        )

    def test_whose_leave_it_is(self):
        self.check(
            (ai_chat._NOT_IN_SERVICE.search, True, "군휴학 중인데 {} 더 쉬고 싶어요.", "군대 가기 전에|입대하기 전에|입대 하기 전에|입대 전에|입대 전까지|입대 전부터|입대 전이라|입대 전인데|입영 전에|복무 전에|전역 후|전역 뒤|전역하고|전역하면|전역한 다음|전역한 뒤|전역한 후|제대 후|소집해제 후|소집 해제 후|전역이 5월인데 내년까지|제대가 5월인데 내년까지"),
            (ai_chat._NOT_IN_SERVICE.search, False, "전역이 {} 내년까지 더 쉬고 싶어요.", "늦어져서 5월인데|미뤄져서 5월인데|미루어져서 5월인데|연기돼서 5월인데|밀려서 5월인데|밀렸어요 5월인데"),
            (ai_chat._CARING.search, True, "조카가 {} 더 쉬고 싶어요.", "아프다고 해서|아파서|아픈 바람에|편찮아서|입원해서|수술해서|쓰러져서|다치는 바람에|다쳐서|다쳤는데|다친 뒤로|투병 중이라|치료 중이라"),
            (ai_chat._NOT_YET_THAT_OLD.search, True, "아이가 {}", "내년에 3학년이에요.|내후년에 3학년이에요.|곧 3학년이에요.|다음 달에 3학년이에요.|다음 학기에 3학년이에요.|다음 해에 3학년이에요.|3학년 올라가요.|3학년 올라갈 나이예요.|3학년 되는 나이예요.|3학년이 될 거예요.|3학년이 돼요.|3학년이 됩니다.|3학년 예정이에요."),
        )

    def test_which_child_is_too_old(self):
        self.check(
            (lambda said: ai_chat._CHILD_YEAR.search(said)["older"], True, "{} 때문에 더 쉬고 싶어요.",
             "중학생 아들|고등학생 딸|중학생인 아들|중학생이 된 아들|중학교 다니는 아들|고등학교 2학년 딸|13살 딸|13살 먹은 딸|중1 아들|고2 딸|아들이 중학교 가는데|딸이 고등학교 가는데|딸이 중2인데|딸이 고2인데|딸이 13살인데"),
        )

        for said in ("쌍둥이 낳고 2 딸 키우느라", "딸이 중 30일은 아파서"):
            with self.subTest(said=said):
                self.assertIsNone(ai_chat._CHILD_YEAR.search(said))

    def test_what_is_only_the_reason_of_the_question(self):
        self.check(
            (ai_chat._EXCUSED.search, True, "{} 3분의 1 빠졌어요.", "아프다고|아파서|아픈 바람에|아팠는데|다치는 바람에|다쳐서|다친 뒤로|다쳤는데|병이 나서|병가 내고|병을 앓아서|병결로|예비군 때문에|공결로|출석 인정 받고|결석 인정 받고|입대 때문에|전역 때문에"),
            (ai_chat._EXCUSED.search, False, "{} 3분의 1 빠졌어요.", "늦잠 자서|알바 때문에|여행 가느라"),
            (ai_chat._ASKS_LOAN.search, False, "학자금 대출 {} 되나요?", "받는데 수강 취소|받는데, 수강 취소|받는데요 수강 취소|받는데.. 수강 취소|받으려고 일찍 신청해도|받았어요 수강 취소|늦었어요 이제|신청했어요 이제|받고 나서 신청해도|하고 나서 신청해도|받아서 내도|있어서 이제 신청해도|신청해서 내도|있었어요 이제|때문에 서류 내도|땜에 서류 내도|갚는 중에 신청해도|상환 중에 신청해도|늦게 나오면 나중에 신청해도"),
            (ai_chat._ASKS_LOAN.search, False, "학자금 대출 안 되면 {} 되나요?", "분할 납부|나눠 내도|나누어 내도|감면|증명서 발급|휴학|복학|자퇴|제적|환불|반환|돌려받게|장학금|국장|등록 기간 지나도|등록 기한 지나도"),
            (ai_chat._ASKS_LOAN.search, True, "학자금 대출 안 되면 {} 되나요?", "납부 연장|등록 기간 연장|등록기한연장"),
            (ai_chat._ASKS_LOAN.search, True, "{}", "학자금 대출 되나요?|등록금 대출 받을 수 있어요?"),
            (ai_chat._ASKS_TO_STAY.search, True, "비자가 끝나는데 휴학하면 {}?", "더 있을 수 있어요|한국에 머물러도 돼요|한국에 머무를 수 있어요|출국해야 돼요|추방돼요|불법이에요"),
            (ai_chat._visa_aside, True, "비자가 {} 휴학은 언제까지예요?", "만료되는데|만료되는데, 이번 학기|늦어서|안 나와서|어려워서|연장하여서|연장해서|안 받아서|끝나니까|만료 전에|끝나거든요.|끝나지만|끝났다.|끝나요."),
            (ai_chat._visa_aside, True, "체류 기간이 끝나는데 {} 언제예요?", "휴학은|복학은|자퇴는|등록은|수강은|신청은|졸업은|장학금은|시험은|출석은|결석은|전과는|학점은|재입학은|증명서는"),
            (ai_chat._INTO_THE_OPEN_MAJOR.search, False, "자율전공으로 {} 전과돼요?", "입학했는데|들어왔는데|들어온 학생인데|들어와서|들어오면"),
        )

    def test_whose_thesis_it_is(self):
        graduate = ai_chat._asks_graduate_thesis
        self.check(
            (graduate, False, "대학원 {} 논문은 언제까지 내요?", "진학하는데|합격했는데|붙었는데|붙은 뒤에|붙으면|입학하는데|지원하는데|준비하는데|예정인데|갈 건데|갔으면 하는데|가려는데|가고 싶은데|가기 전에|가는데|가면|가서|오라는데|오면 좋겠다는데"),
            (graduate, False, "{} 진학하는데 논문은 언제까지 내요?", "대학원|석사|박사|석박|석사과정으로 바로|내년에 바로 대학원"),
            (graduate, False, "{} 졸업논문은 언제까지 내요?", "대학원 연구실에 들어가고 싶은데|학부생인데 대학원처럼"),
            (graduate, True, "{} 언제까지 내요?", "대학원 진학했는데 학위논문은|대학원 진학했는데 석사논문은|대학원 진학했는데 박사 논문은|대학원 진학했는데 대학원 논문은|대학원 수료하고 지원하는 논문은|대학원 졸업 준비하는데 논문은|대학원졸업 준비하는데 논문은|대학원 수료 준비하는데 논문은|대학원수료 준비하는데 논문은|석사과정 논문 준비하는데"),
            (graduate, True, "{} 졸업논문은 언제까지 내요?", "대학원생인데|저는 대학원생인데|저는대학원생인데|대학원생이고 이번에 처음 쓰는|석사생이고 이번에 처음 쓰는|박사생이고 이번에 처음 쓰는|석사 논문 쓰는 중인데|대학원 졸업하려면|석사 학위 받으려면|박사 과정인데|대학원 수료했는데|대학원 재학 중인데|대학원 다니는데|석사 2년차 과정인데|석사 3학기 재학 중인데|학부 때 논문 안 쓴 석사과정인데"),
        )


if __name__ == "__main__":
    unittest.main()

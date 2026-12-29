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


NOTE = ai_chat._DROPPING_NOTE + "\n\n"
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


class ExtraSemesterNoteTests(unittest.TestCase):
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
        # 학기 수는 적지 않는다. 수업연한은 전공마다 다르고, 규정이 바뀌면 틀린 말이 된다.
        self.assertNotRegex(ai_chat._EXTRA_NOTE + ai_chat._EXTRA_AID_NOTE, r"\d")


class MoreLeaveNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 별빛 쉼은 휴학기간이 만료된 이후에도 달빛 모임이 정하면 늘린다."}]}
    note = ai_chat._MORE_LEAVE_NOTE + "\n\n"

    def test_a_plain_question_about_more_leave_gets_both_ways(self):
        for message in ("휴학 연장 신청 어떻게 해?", "휴학 더 하고 싶은데 어떻게 해?", "작년에 쉬었는데 올해 또 쉬려면 어떻게 해?", "휴학을 늘리려면 무엇을 내?"):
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
        for message in ("대학원생인데 휴학 연장 어떻게 해?", "석사과정 휴학 더 하려면?", "육아휴학 연장 어떻게 해?", "애 키우느라 쉬는데 더 쉬려면 어떻게 해?", "창업휴학 연장 신청"):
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


class LeaveCountNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 별빛 휴학은 통산하여 보름달 여섯 번을 넘지 못한다."}]}
    note = ai_chat._HOW_MANY_LEAVES_NOTE + "\n\n"

    def test_a_question_about_the_number_of_leaves_learns_what_the_rule_counts(self):
        for message in ("휴학 몇 번까지 할 수 있어?", "휴학 횟수 제한 있어?", "휴학 두 번 해도 돼?", "몇 번까지 휴학할 수 있어?", "학교 쉬는 거 몇 번까지 돼?", "휴학몇번까지가능?"):
            with self.subTest(message=message):
                self.assertTrue(user_text(self.result, message).endswith(f"</질문>\n\n{self.note}{ai_chat.answer_format('ko')}"))
        for lang, message in (("en", "fictional: how many?"), ("zh", "虚构：几次？"), ("hi", "काल्पनिक: कितनी बार?")):
            with self.subTest(lang=lang):
                asked = {"search_words": "휴학 횟수", "translated": "휴학은 몇 번까지 할 수 있나요?\n휴학 횟수"}
                self.assertIn(self.note, user_text({**self.result, **asked}, message, lang=lang))
        # 학기 수는 적지 않는다. 규정이 바뀌면 틀린 말이 된다.
        self.assertNotRegex(ai_chat._HOW_MANY_LEAVES_NOTE, r"\d")

    def test_no_note_when_something_else_is_counted(self):
        for message in ("휴학 몇 학기까지 돼?", "한 학기에 수업 몇 번 쉴 수 있어?", "휴학하고 재수강 몇 번까지 돼?", "휴학하면 등록금 몇 번에 나눠 내?", "군휴학 몇 번 할 수 있어?", "가상 달빛 열람 몇 번까지 돼?"):
            with self.subTest(message=message):
                self.assertNotIn(self.note, user_text(self.result, message))
        self.assertNotIn(self.note, user_text(RESULT, "휴학 몇 번까지 할 수 있어?"))  # 통산 한도를 적은 조문이 없다.


class GeneralLeaveNameTests(unittest.TestCase):
    article = "가상 쉼은 제28조제1항제1호에 따라 휴학기간이 만료된 이후에도 달빛 모임이 정하면 늘린다."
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
        for snippet in ("가상 쉼은 제28조제1항제1호에 따른다.", "가상 쉼은 제28조제1항제2호에 따라 휴학기간이 만료된 이후에도 늘린다."):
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
        ):
            with self.subTest(lang=lang, message=message):
                self.assertNotIn("물은 ", user_text(bare, message, lang=lang))

    def test_nothing_is_compared_when_it_is_not_clear_what_was_asked(self):
        for message in (
            "계절학기에 5학점 들어도 돼?", "계절학기에 3학점만 들어도 돼?",  # 한도 안이면 적지 않는다.
            "다음 학기에 8학점 들어도 돼?", "계절학기 8학점 듣고 봄에 12학점 들어도 돼?", "계절학기 들으면 봄에 18학점 못 들어?", "계절학기에 8학점짜리 과목 있어?",
            "방학 때 가상 현장실습 8학점 돼?", "계절학기에 가상 사회봉사 포함해서 7학점 들어도 돼?",  # 한도에 들지 않는 과목이다.
            "여름 겨울 계절학기 합쳐서 10학점 들을 수 있어?", "계절 두 번 들으면 10학점 되는 거지?", "1년 동안 계절학기로 10학점까지 돼?",
            "계절학기로 8학점 채워서 졸업할 수 있어?",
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


if __name__ == "__main__":
    unittest.main()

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
    """교양과 전공이 몇 학점인지, 복수전공 지원자를 몇 점부터 뽑는지 물은 질문에 붙이는 한 줄을 확인한다."""

    NOTES = {"전공": ai_chat._MAJOR_CREDITS_NOTE, "교양": ai_chat._GENERAL_CREDITS_NOTE, "선발": ai_chat._SELECTION_NOTE}
    MAJOR = ("제4조(전공과목의 이수) ②", "가상 전공과목은 별표에서 정한 최소 학점 이상을 듣는다.")
    GENERAL = ("제5조(교양과목의 이수)", "가상 학생은 학문기초 교과목을 모두 이수하고, 그 밖의 교양을 77학점 이상 듣는다. 다만, 별빛학과는 예외로 한다.")
    CHOSEN = ("제6조(신청 및 선발절차)", "지원자가 정원을 넘으면 가상 점수로 뽑는다.")

    @staticmethod
    def found(*articles, **extra):
        return {**RESULT, **extra, "citations": [{**RESULT["citations"][0], "article_path": path, "snippet": snippet} for path, snippet in articles]}

    def sent(self, result, message, **options):
        text = user_text(result, message, **options).split("</질문>\n\n")[1]
        return [name for name, note in self.NOTES.items() if f"{note}\n\n" in text]

    def test_each_note_goes_with_its_own_question(self):
        every = self.found(self.MAJOR, self.GENERAL, self.CHOSEN)
        for expected, messages in (
            (["전공"], ("전공 몇 학점 들어야 해?", "달빛공학과 전공학점 얼마나 채워야 돼?", "졸업하려면 전공 몇 학점 들어야 해?", "전공 이수학점", "졸업학점 중에 전공은 몇 학점이야?")),
            (["교양"], ("교양 몇 학점 들어야 해?", "달빛공학전공인데 졸업하려면 교양 몇 학점 필요해?", "교양 필요 학점")),
            (["전공", "교양"], ("전공이랑 교양 각각 몇 학점 들어야 해?", "졸업하려면 교양 전공 몇 학점씩 들어야 해?")),
            (["선발"], ("복수전공 신청하려면 평점 몇 이상이어야 해?", "복전 컷 몇 점이야?", "부전공 지원자가 많으면 어떻게 뽑아?")),
            ([], (OTHER, "졸업하려면 뭐 해야 돼?", "총 몇 학점 들어야 해?", "전공필수 안 들으면 졸업 못 해?", "교양필수 안 들으면 졸업 못 해?", "복수전공 몇 학점 들어야 해?",
                  "한 학기에 전공 몇 학점 들어야 해?", "복수전공 언제부터 신청해?", "복수전공 졸업하려면 평점 몇 이상?", "달빛 동아리 지원자가 많으면 어떻게 뽑아?",
                  "부전공 신청할 때 평점 어떻게 계산해?")),
        ):
            for message in messages:
                for markdown in (False, True):
                    with self.subTest(message=message, markdown=markdown):
                        self.assertEqual(self.sent(every, message, markdown=markdown), expected)

    def test_no_note_without_the_article_it_explains(self):
        plain = ("제5조(교양과목의 이수)", "가상 학생은 교양을 77학점 이상 듣는다.")
        for articles, message in (((self.GENERAL, self.CHOSEN), "전공 몇 학점 들어야 해?"), ((self.MAJOR, self.CHOSEN, plain), "교양 몇 학점 들어야 해?"),
                                  ((self.MAJOR, self.GENERAL), "복전 컷 몇 점이야?")):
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


if __name__ == "__main__":
    unittest.main()

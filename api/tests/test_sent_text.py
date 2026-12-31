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


class ShortNameNoteTests(unittest.TestCase):
    result = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 자율전공학부로 들어온 학생은 달빛 심사를 받지 않는다."}]}

    def test_the_short_name_is_explained_when_the_article_has_the_full_name(self):
        for message in ("자전으로 들어왔는데 가상 달빛 심사 받아?", "가상 자전인데 달빛 심사 봐야 돼?", "자전도 가상 달빛 심사 있어?", "자전 학생은 가상 달빛 심사 안 받아?"):
            with self.subTest(message=message):
                self.assertEqual(user_text(self.result, message).count(ai_chat._SHORT_NAME_NOTE), 1)
        for result, message in ((RESULT, "자전인데 가상 달빛 심사 받아?"), (self.result, "가상 달빛 자전거 심사 받아?"), (self.result, "공자전 가상 달빛 심사 받아?"), (self.result, "가상 달빛 심사 받아?")):
            with self.subTest(message=message):
                self.assertNotIn(ai_chat._SHORT_NAME_NOTE, user_text(result, message))

    def test_a_question_about_being_placed_in_a_major_is_not_answered_with_the_change_of_major(self):
        placing = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "가상 자율전공학부의 전공배정은 달빛 모임이 정한다."}]}
        for result, message, note, other in (
            (placing, "자전인데 원하는 전공 떨어지면 아무 과로나 보내나요?", ai_chat._PLACED_NOTE, ai_chat._SHORT_NAME_NOTE),
            (placing, "자전도 가상 달빛 심사 있어?", ai_chat._SHORT_NAME_NOTE, ai_chat._PLACED_NOTE),  # 배정을 묻지 않았다.
            (self.result, "자전인데 원하는 전공 떨어지면 아무 과로나 보내나요?", ai_chat._SHORT_NAME_NOTE, ai_chat._PLACED_NOTE),  # 배정을 적은 조문이 없다.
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
                "결석하면 F야?", "지각 세 번이면 결석 한 번이야?", "시험 한 번 빠졌는데 F야?", "두 번째 시험을 빠졌는데 F야?", "세 번 이상 수강하면 F야?", "기말을 빠졌어요. 한 번 더 볼 수 있어요?",
                # 횟수로 정해지는 일과 점수의 일
                "생리 때문에 한 달에 두 번 빠져도 돼?", "세 번 빠졌는데 공결돼?", "두 번 빠졌는데 병결 처리돼?", "네 번 빠졌는데 출석으로 인정돼?", "예비군 때문에 두 번 빠졌어", "민방위로 한 번 빠졌는데 괜찮아?",
                "수업 한 번 빠지면 몇 점이야?", "한 번 빠지면 점수 얼마야?", "한 번 결석하면 감점이야?", "두 번 빠지면 얼마나 깎여?",
                # 결석은 사정으로만 말했다.
                "세 번 결석했어요. 휴학할 수 있어요?",
                *(f"세 번 결석했는데 {asked}?" for asked in ("휴학할 수 있어", "복학 신청돼", "자퇴하면 돼", "재수강해야 해", "수강취소돼", "수강 신청돼", "수강 변경돼", "수강 포기돼", "수강 정정돼", "수강 철회돼", "드롭돼", "드랍돼", "전과돼", "장학금 못 받아", "계절학기 돼")),
            ),
            "수업을 네 번 빠졌는데 괜찮나요?",
        )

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
        note = "{}학년이 되는 데 필요한 학점은 제{}학년의 수료학점이다. 제{}학년의 수료학점은 {}학년을 마칠 때의 학점이다."
        self.check(
            note.format(3, 2, 3, 3), self.sent(path="제7조(가상 학년 수료)"),
            ("3학년 올라가려면 몇 학점 필요해?", "3학년으로 올라가려고 하는데 학점 얼마나 따야 해?", "3학년으로 진급하려면 몇 학점이야?", "3학년에 승급하려면 몇 학점이야?", "3학년이 되려면 몇 학점이야?", "3 학년 되려는데 몇 학점이야?", "3학년 올라갈 수 있는 학점이 얼마야?", "3학년 되는 데 몇 학점 필요해?",
             "3학년 진급 학점 얼마야?", "3학년 승급 학점 얼마야?", "3학년 진급 조건이 몇 학점이야?", "3학년 진급 기준 몇 학점이야?",
             *(f"학점 얼마나 {how}?" for how in ("따야 3학년 돼", "따야 3학년이 되나요", "따면 3학년 올라가", "따면 3학년으로 진급해", "따면 3학년에 승급해", "따면 3학년 될까", "이수해야 3학년 됨"))),
            ("3학년 마치려면 몇 학점 필요해?", "3학년인데 몇 학점 들어야 해?", "내년에 3학년 되는데 몇 학점까지 들어?", "학점 안 보고 3학년도 되나요?", "1학년 되려면 몇 학점이야?", "3학년 올라가려면 뭐 해야 해?", "3학년 올라가려면 몇 학점이야? 졸업은?", "6학년 되려면 몇 학점이야?"),
            "3학년이 되려면 몇 학점이 필요한가요?",
        )
        self.assertIn(note.format(4, 3, 4, 4), user_text(self.sent(path="제7조(가상 학년 수료)"), "4학년 되려면 몇 학점이야?"))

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
                note = f"</질문>\n\n{year}학년이 되는 데 필요한 학점은 제{year - 1}학년의 수료학점이다. {values}제{year}학년의 수료학점은 {year}학년을 마칠 때의 학점이다.\n\n"
                result = self.sent(snippet, path="제7조(가상 학년 수료)")
                self.assertIn(note, user_text({**result, "citations": [*self.sent()["citations"], *result["citations"]]}, message))

    def test_only_the_students_own_wedding_is_written_as_a_reason(self):
        self.check(
            ai_chat._FAMILY_WEDDING_NOTE, self.sent("본인이 결혼하는 경우 달빛 출석으로 한다. 총장이 부득이하다고 본 일도 같다."),
            ("누나 결혼식 때문에 빠지는데 공결 돼?", "형 결혼식인데 공결 되나요?", "사촌 형 결혼식이라 수업 빠져야 하는데 어떻게 해?", "친한 친구가 이번 주 토요일에 결혼해서 빠지면 공결이야?",
             "여동생이 이번 토요일에 달빛마을에서 식을 올리는데 공결 돼?", "오빠 장가가는 날 빠지면 공결이야?", "언니 시집가는 날 빠지면 공결이야?", "동기 결혼식 때문에 빠져도 돼?", "조카 결혼식 때문에 빠져도 돼?", "동창 결혼식 때문에 빠져도 돼?", "룸메 결혼식 때문에 빠져도 돼?", "제가 누나 결혼식에 가야 하는데 공결 돼?",
             *(f"누나 결혼식 때문에 {asked}?" for asked in ("결석이면", "출석은", "하루 빠지면", "빠질 건데", "빠졌는데", "빠진 날은", "빠져도 돼", "수업은", "강의는", "시험은", "못 가는데", "못 갔는데", "못 간 날은", "못 갈 것 같아", "못 나가면", "안 가면", "하루 쉬면", "하루 쉴까", "휴가 돼", "며칠 돼", "어떡해", "어떻게 해"))),
            ("제 결혼식이라 수업 빠지는데 공결 돼요?", "내 결혼식에 누나가 오는데 공결 돼?", *(f"부모님이 잡은 {whose} 결혼식 날짜가 평일인데 공결 돼?" for whose in ("내", "제", "저의", "나의", "본인", "본인의")), "누나가 결혼해서 돈이 없는데 등록금 나눠 낼 수 있어?", "동생이 결혼하는데 증명서 몇 통까지 돼?", "동생보다 내가 먼저 결혼하는데 공결 돼?", "동생보다 내가 곧 결혼하는데 공결 돼?", "결혼하면 공결 며칠이야?", "대형 결혼식장 알바 때문에 빠지면 공결이야?",
             "형보다 제가 먼저 결혼하는데 공결 돼?", "내가 곧 결혼하는데 누나도 와. 공결 돼?", "친구가 결혼한다고 휴학했대", "누나 결혼식 때문에 휴학하면 수업은 어떻게 돼?", "부모님 결혼 기념일에 빠져도 돼?", "누나 결혼으로 생긴 가족이 돌아가셨는데 공결 돼?", "누나 결혼 뒤에 매형 장례도 공결 돼?"),
            "제 언니가 다음 달에 결혼하는데 공결이 되나요?",
        )
        # 총장이 인정하는 길을 적은 조문이 없으면, 그 길을 말하는 풀이도 붙이지 않는다.
        self.assertNotIn(ai_chat._FAMILY_WEDDING_NOTE, user_text(self.sent("본인이 결혼하는 경우 달빛 출석으로 한다."), "누나 결혼식 때문에 빠지는데 공결 돼?"))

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
            "휴학 연장 신청 어떻게 해?", "휴학 더 하고 싶은데 어떻게 해?", "작년에 쉬었는데 올해 또 쉬려면 어떻게 해?", "휴학을 늘리려면 무엇을 내?",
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
    illness, service = (meaning for _, meaning in ai_chat._NEEDED_LEAVES)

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
                "애 키우느라 쉬는데 더 쉬려면 어떻게 해?", "아기가 아파서 휴학 더 하려면 어떻게 해?", "애기 때문에 휴학 더 하려면 어떻게 해?", "딸 때문에 휴학 더 하려면 어떻게 해?", "아들 때문에 휴학 더 하려면 어떻게 해?",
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
                    "암이 도져서", "암을 고치려고", "암에 걸려서", "몸이 안 좋아서", "수면장애라서"):
            with self.subTest(why=why):
                self.assertIn(f"\n\n{self.illness}\n\n", user_text(self.result, f"{why} 휴학 더 하려면 어떻게 해?"))
        for why in (*(f"병원 {work} 하려고" for work in ("일", "알바", "아르바이트", "근무", "취업 준비", "실습", "인턴", "봉사")), "요양병원에서 일하려고", "재활용 공모전에 나가려고", "옷을 사고팔려고"):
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
            "계절학기로 8학점 채워서 졸업할 수 있어?",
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


if __name__ == "__main__":
    unittest.main()

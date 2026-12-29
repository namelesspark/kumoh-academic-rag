"""서식 답(요청의 `answer_format:"markdown"`)을 네트워크 없이 확인한다.

웹 화면은 답의 Markdown을 그리므로 목록과 굵은 글씨를 쓰는 지침으로 묻는다. 답을 글자 그대로 보이는
화면(앱)은 이 값을 보내지 않으며, 그때 보내는 지침과 돌려주는 답은 한 글자도 바뀌지 않아야 한다.
위쪽 AI 서버는 `test_ai_chat`의 가짜 전송으로 대신한다. 질문·조문·답·키는 모두 가상이다.
"""

import unittest

from api.tests.asgi_harness import call_app, run_without_sockets
from api.tests.test_ai_chat import QUESTION, RESULT, SETTINGS, FakeTransport, answer_text, delta, sse
from api.tests.test_chat_stream import CHAT, CITATION, SIX_FIELDS, joined_answer, regulation_app, stream
from api.tests.test_chat_stream import QUESTION as ROUTE_QUESTION

from app.schemas.chat import ChatRequest
from app.services import ai_chat
from app.services.ai_chat import AiChat
from app.services.chat_stub import refusal_text


INTRO = "제3조에 따르면 가상 달빛열람증은 다음 조건을 모두 채워야 받습니다."
LIST_ANSWER = (
    f"{INTRO}\n\n"
    "- 가상 별지기 면담 **2회** 이상\n"
    "- 가상 구름 학점 **12학점** 이상\n"
    "- 가상 달빛 서약서 제출\n"
    "- 가상 열람 수칙 교육 이수\n"
    "- 가상 연체 기록 없음"
)
NUMBERED_ANSWER = (
    "제3조에 따르면 가상 달빛열람증은 다음 순서로 받습니다.\n\n"
    "1. 가상 신청서 제출\n2. 가상 별지기 면담\n3. 가상 서약서 서명\n4. 가상 열람증 수령"
)
GRADUATE_QUESTION = "가상 학기당 최대 학점은?"


def chunks(text: str, size: int = 7) -> bytes:
    return sse(*(delta(content=text[start:start + size]) for start in range(0, len(text), size)))


def collect(chat, *, mode="fast", result=RESULT, question=QUESTION, **options):
    async def run():
        return [event async for event in chat.events(result, question, mode, **options)]

    return run_without_sockets(run())


def sent_messages(transport, call=0):
    return transport.calls[call]["body"]["messages"]


class PromptTests(unittest.TestCase):
    def test_only_rules_six_and_nine_differ_from_the_plain_prompt(self):
        plain, rich = ai_chat.SYSTEM_PROMPT.split("\n"), ai_chat.MARKDOWN_SYSTEM_PROMPT.split("\n")
        self.assertEqual(len(plain), len(rich))
        changed = [(old, new) for old, new in zip(plain, rich) if old != new]
        self.assertEqual([old[:3] for old, _ in changed], ["6. ", "9. "])
        self.assertEqual([new for _, new in changed], [ai_chat.MARKDOWN_RULES[6], ai_chat.MARKDOWN_RULES[9]])

    def test_rules_ask_for_lists_and_bold_and_forbid_what_the_screen_should_not_get(self):
        six, nine = ai_chat.MARKDOWN_RULES[6], ai_chat.MARKDOWN_RULES[9]
        for part in ('"- " 목록', '"1. " 번호 목록', "**굵게**", "제목(#), 표, 코드 블록, 링크, 목록 안의 목록은 쓰지 않습니다", "$…$"):
            with self.subTest(part=part):
                self.assertIn(part, six)
        for part in ("첫 줄", "근거 조 번호", "쉼표로 늘어놓지 말고", "목록으로 나누어", "3문장 이내", "조문을 통째로 옮기지 않고"):
            with self.subTest(part=part):
                self.assertIn(part, nine)
        # 일반 답 지침의 「마크다운을 쓰지 말라」는 줄은 서식 답 지침에 남지 않는다.
        self.assertNotIn("쓰지 말고 평범한 문장으로", ai_chat.MARKDOWN_SYSTEM_PROMPT)
        self.assertNotIn("글자 그대로 보여 줍니다", ai_chat.MARKDOWN_SYSTEM_PROMPT)

    def test_messages_without_the_choice_are_exactly_the_old_ones(self):
        for lang in ("ko", "en", "zh", "hi"):
            with self.subTest(lang=lang):
                self.assertEqual(
                    ai_chat.build_messages(RESULT, QUESTION, lang=lang, markdown=False),
                    ai_chat.build_messages(RESULT, QUESTION, lang=lang),
                )
        system, user = ai_chat.build_messages(RESULT, QUESTION)
        self.assertEqual(system["content"], ai_chat.SYSTEM_PROMPT)
        self.assertEqual(user["content"].splitlines()[-1], ai_chat.ANSWER_FORMAT)

    def test_markdown_messages_follow_the_language(self):
        system, user = ai_chat.build_messages(RESULT, QUESTION, markdown=True)
        self.assertEqual(system["content"], ai_chat.MARKDOWN_SYSTEM_PROMPT)
        self.assertEqual(user["content"].splitlines()[-1], ai_chat.MARKDOWN_ANSWER_FORMAT)
        self.assertIn("「- 」 목록", ai_chat.MARKDOWN_ANSWER_FORMAT)
        for lang, language in (("en", "영어"), ("zh", "중국어"), ("hi", "힌디어")):
            with self.subTest(lang=lang):
                system, user = ai_chat.build_messages(RESULT, QUESTION, lang=lang, markdown=True)
                self.assertEqual(system["content"], ai_chat.language_prompt(ai_chat.MARKDOWN_SYSTEM_PROMPT, lang))
                self.assertTrue(system["content"].startswith(ai_chat.IDENTITY_LINES[lang]))
                self.assertIn(f"1. {language}로 답합니다.", system["content"])
                self.assertIn(ai_chat.MARKDOWN_RULES[6], system["content"])
                self.assertEqual(user["content"].splitlines()[-1], ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS[lang])
        self.assertIn("in English", ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS["en"])
        self.assertIn('"- " bullets', ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS["en"])
        self.assertTrue(ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS["zh"].startswith("回答格式："))
        self.assertIn("「- 」列表", ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS["zh"])
        self.assertIn("हिंदी में", ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS["hi"])
        self.assertIn('"- " वाली सूची', ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS["hi"])

    def test_guidance_messages_ignore_the_choice(self):
        held = {**RESULT, "answered": False, "citations": []}
        for lang in ("ko", "en", "zh", "hi"):
            with self.subTest(lang=lang):
                self.assertEqual(
                    ai_chat.build_messages(held, QUESTION, lang=lang, markdown=True),
                    ai_chat.build_messages(held, QUESTION, lang=lang),
                )
        self.assertIn("마크다운을 쓰지 않는다", ai_chat.build_messages(held, QUESTION, markdown=True)[0]["content"])

    def test_prompt_without_the_two_rule_lines_is_rejected(self):
        for prompt in ("가상 지침", "가상 지침\n6. 가상 규칙", "가상 지침\n6. 가상\n6. 가상 둘\n9. 가상"):
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                ai_chat.markdown_prompt(prompt)


class FinishMarkdownTests(unittest.TestCase):
    def test_list_answers_come_back_untouched(self):
        for answer in (LIST_ANSWER, LIST_ANSWER + "\n", NUMBERED_ANSWER, " \t" + LIST_ANSWER, INTRO):
            with self.subTest(answer=answer):
                self.assertEqual(ai_chat.finish_markdown(answer, QUESTION), answer)

    def test_plain_finisher_would_cut_a_numbered_list(self):
        # 일반 답 다듬기는 목록 번호 「1.」을 문장 끝으로 세어 세 「문장」 뒤를 버린다. 그래서 서식 답은 따로 다듬는다.
        self.assertNotEqual(ai_chat.finish_answer(NUMBERED_ANSWER, QUESTION), NUMBERED_ANSWER)
        self.assertNotIn("4. 가상 열람증 수령", ai_chat.finish_answer(NUMBERED_ANSWER, QUESTION))

    def test_three_sentences_outside_lists_remain_and_every_item_stays(self):
        first, items = "제1조에 따르면 가상 하나입니다. 가상 둘입니다. 가상 셋입니다.", "\n\n- 가상 항목 하나\n- 가상 항목 둘"
        self.assertEqual(ai_chat.finish_markdown(f"{first} 가상 넷입니다.{items}", QUESTION), first + items)
        # 목록 뒤의 글은 따로 센다. 앞의 문장과 함께 세니, 요건을 나열한 뒤에 적은 졸업학점 문단이 통째로 빠졌다.
        after = ["가상 졸업학점은 130학점입니다.", "별지기는 160학점입니다.", "달지기는 120학점입니다.", "해지기는 110학점입니다."]
        for gap in (" ", "\n", "\n\n"):
            with self.subTest(gap=gap):
                answer = f"{first}{items}\n\n{gap.join(after)}"
                self.assertEqual(ai_chat.finish_markdown(answer, QUESTION), answer)
                self.assertEqual(ai_chat.finish_markdown(f"{answer}{gap}가상 덧말입니다.", QUESTION), answer)
        # 목록이 둘로 나뉘어도 다시 세지 않는다.
        split = f"{first}{items}\n\n{after[0]} {after[1]}{items}\n\n{after[2]} {after[3]}"
        self.assertEqual(ai_chat.finish_markdown(f"{split} 가상 덧말입니다.", QUESTION), split)

    def test_unasked_graduate_lines_are_removed_only_when_not_asked(self):
        answer = (
            "제5조에 따르면 가상 학기당 학점은 다음과 같습니다.\n\n"
            "- 학사과정: **18학점**\n- 대학원 기준은 조문에서 확인할 수 없음\n- 계절학기: 6학점\n\n"
            "대학원 기준은 조문에 명시되어 있지 않습니다."
        )
        self.assertEqual(
            ai_chat.finish_markdown(answer, GRADUATE_QUESTION),
            "제5조에 따르면 가상 학기당 학점은 다음과 같습니다.\n\n- 학사과정: **18학점**\n- 계절학기: 6학점",
        )
        asked = "가상 대학원 학기당 최대 학점은?"
        self.assertEqual(ai_chat.finish_markdown(answer, asked), answer)
        # 근거 부족 표현이 없는 대학원 항목은 남긴다.
        kept = "제5조에 따르면 가상 기준은 다음과 같습니다.\n\n- 학사과정: 18학점\n- 대학원: 9학점"
        self.assertEqual(ai_chat.finish_markdown(kept, GRADUATE_QUESTION), kept)

    def test_refusal_phrase_is_removed_from_items_and_sentences(self):
        refusal = ai_chat.REFUSAL_PREFIX
        cases = (
            (f"제3조에 따르면 별지기가 내줍니다.\n\n- 가상 면담 2회\n- {refusal}.", "제3조에 따르면 별지기가 내줍니다.\n\n- 가상 면담 2회"),
            (f"제3조에 따르면 별지기가 내줍니다. {refusal}.\n\n- 가상 면담 2회", "제3조에 따르면 별지기가 내줍니다.\n\n- 가상 면담 2회"),
            (f"제3조에 따르면 별지기가 내줍니다.\n\n- 가상 면담 2회 {refusal}", "제3조에 따르면 별지기가 내줍니다.\n\n- 가상 면담 2회"),
            (f"{refusal}.\n\n- {refusal}.\n1. {refusal}", ""),
        )
        for answer, expected in cases:
            with self.subTest(answer=answer):
                self.assertEqual(ai_chat.finish_markdown(answer, QUESTION), expected)

    def test_structure_lines_are_capped(self):
        items = [f"- 가상 항목 {number}" for number in range(1, ai_chat.MAX_STRUCTURE_LINES + 7)]
        answer = INTRO + "\n\n" + "\n".join(items)
        self.assertEqual(
            ai_chat.finish_markdown(answer, QUESTION),
            INTRO + "\n\n" + "\n".join(items[:ai_chat.MAX_STRUCTURE_LINES]),
        )
        self.assertEqual(ai_chat.MAX_STRUCTURE_LINES, 24)

    def test_list_without_marks_is_kept_whole(self):
        # 모델이 졸업요건 아홉 개를 「- 」 없이 줄만 바꿔 적으면, 항목을 문장으로 세어 두 개에서 잘렸다.
        items = ["가상 평점 2.0 이상인 자", "**가상 논문**에 합격한 자", "가상 봉사 3시간. 다만, 별지기는 제외 가상 봉사는 2098학년도부터 적용됩니다.",
                 "가상 면담 2회", "가상 시험에 합격한 자(2098학년도부터 적용됩니다.)"]
        expected = INTRO + "\n\n" + "\n".join(f"- {item}" for item in items)
        for gap in ("\n", "\n\n", "\n \n  "):
            with self.subTest(gap=gap):
                self.assertEqual(ai_chat.finish_markdown(INTRO + "\n\n" + gap.join(items), QUESTION), expected)
        # 항목으로 보므로 보류 문구를 지우는 일과 줄 수의 상한도 목록과 같다.
        self.assertEqual(ai_chat.finish_markdown(expected.replace("- ", "") + f"\n{ai_chat.REFUSAL_PREFIX}", QUESTION), expected)
        three = [INTRO, "가상 평점 2.0 이상인 자", "가상 논문에 합격한 자", "가상 면담 2회"]
        self.assertEqual(ai_chat.finish_markdown("\n".join(three), QUESTION), "\n- ".join(three))
        many = [f"가상 항목 {number}" for number in range(ai_chat.MAX_STRUCTURE_LINES + 6)]
        self.assertEqual(ai_chat.finish_markdown("\n".join([INTRO, *many]), QUESTION).count("\n"), ai_chat.MAX_STRUCTURE_LINES)

    def test_list_whose_items_end_with_a_period_is_kept_whole(self):
        # 항목마다 마침표를 찍은 목록도 문장으로 세어, 등급 비율 네 줄 가운데 마지막 줄이 빠졌다.
        items = ["가상 A는 30%까지입니다.", "**가상 B는 40%까지입니다.**", "가상 C는 (별도 기준에 따릅니다.)", "가상 D는 30% 이상입니다."]
        marked = f"{INTRO}\n\n" + "\n".join(f"- {item}" for item in items)
        for gap in ("\n", "\n\n"):
            with self.subTest(gap=gap):
                self.assertEqual(ai_chat.finish_markdown(f"{INTRO}\n\n{gap.join(items)}", QUESTION), marked)
        # 한 항목에 덧붙인 문장이 있어도 목록이다. 맨 끝의 여러 문장짜리 줄은 항목이 아니라 맺는 말이다.
        longer = [items[0], "가상 B는 40%까지입니다. 다만 별지기는 제외합니다.", *items[2:]]
        closing = "가상 덧말입니다. 가상 풀이입니다."
        self.assertEqual(
            ai_chat.finish_markdown("\n\n".join([INTRO, *longer, closing]), QUESTION),
            f"{INTRO}\n\n" + "\n".join(f"- {item}" for item in longer) + f"\n\n{closing}",
        )

    def test_lines_that_are_not_a_list_get_no_marks(self):
        pair = "가상 하나입니다. 가상 둘입니다."
        paragraphs = "\n\n".join([INTRO, pair, "가상 셋입니다.", pair, "가상 넷입니다."])
        self.assertEqual(ai_chat.finish_markdown(paragraphs, QUESTION), f"{INTRO}\n\n{pair}")
        for answer in (
            INTRO + "\n\n가상 평점 2.0 이상인 자\n가상 논문에 합격한 자",  # 두 줄은 세 문장 안에 든다
            INTRO + "\n\n가상 하나입니다.\n가상 둘입니다.",
            INTRO + f"\n\n가상 하나입니다.\n가상 둘입니다.\n{pair}",  # 맺는 말을 빼면 두 줄이다
            paragraphs,  # 한 문장짜리 줄이 절반을 넘지 않는다
            INTRO + "\n\n- 가상 항목\n\n가상 덧말\n가상 풀이\n가상 보기",  # 표시가 있는 목록 뒤에 온 줄은 항목이 아니다
            INTRO + "\n\n<질문>\n가상 훈련은 몇 번이야?\n</질문>",  # 받은 질문을 되풀이한 답
            *(INTRO + f"\n\n{opened}\n가상 = 1\n{closed}" for opened, closed in (("$$", "$$"), ("\\[", "\\]"), ("```", "```"))),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(ai_chat._with_item_marks(answer), answer)

    def test_period_is_added_before_an_article_number_and_decimals_are_not_ends(self):
        answer = "가상 평점은 1.75다 제38조의2에 따른다.\n\n- 가상 항목 1.5배. 가상 덧말. 가상 둘. 가상 셋. 가상 넷.\n- 가상 항목 둘"
        self.assertEqual(
            ai_chat.finish_markdown(answer, QUESTION),
            "가상 평점은 1.75다. 제38조의2에 따른다.\n\n- 가상 항목 1.5배. 가상 덧말. 가상 둘. 가상 셋. 가상 넷.\n- 가상 항목 둘",
        )

    def test_table_rows_and_other_list_marks_are_kept_whole(self):
        answer = (
            "제3조에 따르면 가상 기준은 다음과 같습니다.\n\n"
            "| 구분 | 기준 |\n| --- | --- |\n| 가상 신입 | 6학기. 가상 연장. 가상 예외. 가상 넷. |\n\n"
            "* 가상 별표 항목. 가상 덧말. 가상 둘. 가상 셋.\n+ 가상 더하기 항목\n1) 가상 괄호 번호 항목\n  - 가상 들여쓴 항목"
        )
        self.assertEqual(ai_chat.finish_markdown(answer, QUESTION), answer)

    def test_blank_lines_left_by_removed_lines_are_collapsed(self):
        answer = "제3조에 따르면 가상 답입니다.\n\n대학원 기준은 조문에서 확인할 수 없습니다.\n\n- 가상 항목\n\n"
        self.assertEqual(ai_chat.finish_markdown(answer, QUESTION), "제3조에 따르면 가상 답입니다.\n\n- 가상 항목")


class CutMarkerTests(unittest.TestCase):
    def test_marker_line_with_only_format_marks_is_cut_from_its_start(self):
        cases = (
            ("가상 답입니다.\n\n- 가상 항목\n\n**근거:** 가상 조문", "가상 답입니다.\n\n- 가상 항목"),
            ("가상 답입니다.\n- 가상 항목\n- 근거: 가상 조문", "가상 답입니다.\n- 가상 항목"),
            ("가상 답입니다.\n> 규정명: 가상 규정", "가상 답입니다."),
            ("가상 답입니다.\n### 근거: 가상 조문", "가상 답입니다."),
            ("가상 문장 중간 근거: 이후도 문장입니다.", "가상 문장 중간"),
            ("**근거:** 가상 조문", "**근거:** 가상 조문"),
            ("가상 답입니다.", "가상 답입니다."),
        )
        for answer, expected in cases:
            with self.subTest(answer=answer):
                self.assertEqual(ai_chat._cut_markers(answer, markdown=True), expected)

    def test_plain_answers_are_cut_as_before(self):
        self.assertEqual(ai_chat._cut_markers("가상 답입니다.\n\n**근거:** 가상 조문"), "가상 답입니다.\n\n**")
        self.assertEqual(ai_chat._cut_markers("가상 답입니다. 근거: 가상 조문"), "가상 답입니다.")
        self.assertEqual(ai_chat._cut_markers("근거: 가상 조문"), "근거: 가상 조문")


class EventTests(unittest.TestCase):
    def test_request_carries_the_markdown_prompt_only_when_asked(self):
        for options, system, last in (
            ({}, ai_chat.SYSTEM_PROMPT, ai_chat.ANSWER_FORMAT),
            ({"markdown": False}, ai_chat.SYSTEM_PROMPT, ai_chat.ANSWER_FORMAT),
            ({"markdown": True}, ai_chat.MARKDOWN_SYSTEM_PROMPT, ai_chat.MARKDOWN_ANSWER_FORMAT),
        ):
            with self.subTest(options=options):
                transport = FakeTransport([chunks(LIST_ANSWER)])
                collect(AiChat(SETTINGS, transport=transport), **options)
                sent_system, sent_user = sent_messages(transport)
                self.assertEqual(sent_system["content"], system)
                self.assertEqual(sent_user["content"].splitlines()[-1], last)
                self.assertEqual(transport.calls[0]["body"]["reasoning_effort"], "none")

    def test_list_answer_streams_without_replacement_and_matches_json(self):
        for answer in (LIST_ANSWER, NUMBERED_ANSWER):
            with self.subTest(answer=answer):
                chat = AiChat(SETTINGS, transport=FakeTransport([chunks(answer)]))
                events = collect(chat, markdown=True)
                self.assertEqual([data for name, data in events if name == "answer" and data["replace"]], [])
                self.assertEqual(answer_text(events), answer)
                self.assertEqual(events[0][1]["citations"][0]["snippet"], RESULT["citations"][0]["snippet"])
                self.assertNotIn("notice", [name for name, _ in events])
                self.assertNotIn("answered", events[-1][1])
                body = run_without_sockets(chat.complete(RESULT, QUESTION, "fast", markdown=True))
                self.assertEqual(body["answer"], answer)
                self.assertIs(body["answered"], True)
                self.assertEqual(body["citations"], RESULT["citations"])

    def test_same_stream_without_the_choice_is_still_finished_as_plain_sentences(self):
        chat = AiChat(SETTINGS, transport=FakeTransport([chunks(NUMBERED_ANSWER)]))
        plain = answer_text(collect(chat))
        self.assertEqual(plain, ai_chat.finish_answer(NUMBERED_ANSWER, QUESTION))
        self.assertNotEqual(plain, NUMBERED_ANSWER)
        self.assertEqual(run_without_sockets(chat.complete(RESULT, QUESTION, "fast"))["answer"], plain)

    def test_note_copied_with_its_line_starts_a_new_sentence(self):
        note = "부칙에 따라 가상 훈련 3회는 2098학년도 신입생부터 적용됩니다. 그 전에 입학한 학생은 2회입니다."
        for line in ("제3조에 따르면 가상 훈련을 3회 이수한 자", "제3조에 따르면 가상 별지기는 제외", "제3조에 따르면 가상 훈련 이수 여부", "제3조에 따르면 가상 훈련 3회를 이수"):
            for options in ({}, {"markdown": True}):
                with self.subTest(line=line, options=options):
                    # 마침표를 넣어 네 문장이 되어도 마지막 문장까지 남는다.
                    chat = AiChat(SETTINGS, transport=FakeTransport([chunks(f"{line} {note} 가상 덧말입니다.")]))
                    self.assertEqual(answer_text(collect(chat, **options)), f"{line}. {note} 가상 덧말입니다.")
        answer = "제3조에 따르면 2097학년도 입학자는 부칙에 따라 2회입니다. 다만, 부칙에 따라 가상 지원자 부칙에 따라 적습니다."
        self.assertEqual(answer_text(collect(AiChat(SETTINGS, transport=FakeTransport([chunks(answer)])))), answer)

    def test_basis_line_is_never_sent_so_nothing_is_replaced(self):
        # 근거 줄은 서식 기호(**)까지 화면에 나간 적이 없으므로 답을 바꿔 보낼 것도 없다.
        chat = AiChat(SETTINGS, transport=FakeTransport([chunks(LIST_ANSWER + "\n\n**근거:** 가상 구름 도서관 규정 제3조")]))
        events = collect(chat, markdown=True)
        sent = [data for name, data in events if name == "answer"]
        self.assertEqual([data for data in sent if data["replace"]], [])
        self.assertEqual("".join(data["text"] for data in sent), LIST_ANSWER)
        self.assertEqual(events[-1][0], "done")
        self.assertNotIn("answered", events[-1][1])
        self.assertEqual(run_without_sockets(chat.complete(RESULT, QUESTION, "fast", markdown=True))["answer"], LIST_ANSWER)

    def test_trailing_refusal_is_never_sent_so_nothing_is_replaced(self):
        # 끝에 붙은 보류 문구는 화면에 나간 적이 없으므로 답을 바꿔 보낼 것도 없다.
        chat = AiChat(SETTINGS, transport=FakeTransport([chunks(LIST_ANSWER + f"\n\n{ai_chat.REFUSAL_PREFIX}.")]))
        events = collect(chat, markdown=True)
        sent = [data for name, data in events if name == "answer"]
        self.assertEqual([data for data in sent if data["replace"]], [])
        self.assertEqual("".join(data["text"] for data in sent), LIST_ANSWER)
        self.assertEqual(events[-1][0], "done")
        self.assertNotIn("answered", events[-1][1])
        self.assertEqual(run_without_sockets(chat.complete(RESULT, QUESTION, "fast", markdown=True))["answer"], LIST_ANSWER)

    def test_answer_that_starts_with_refusal_or_keeps_no_article_number_is_held(self):
        for answer in (
            f"{ai_chat.REFUSAL_PREFIX}.\n\n- 가상 항목",
            f"가상 답입니다.\n\n- 가상 항목\n- {ai_chat.REFUSAL_PREFIX}.",
        ):
            with self.subTest(answer=answer):
                chat = AiChat(SETTINGS, transport=FakeTransport([chunks(answer)]))
                events = collect(chat, markdown=True)
                self.assertEqual(answer_text(events), refusal_text("ko"))
                self.assertIs(events[-1][1]["answered"], False)
                body = run_without_sockets(chat.complete(RESULT, QUESTION, "fast", markdown=True))
                self.assertEqual(body["answer"], refusal_text("ko"))
                self.assertEqual(body["citations"], [])

    def test_failure_still_falls_back_to_the_article_with_notice(self):
        chat = AiChat(SETTINGS, transport=FakeTransport(error=OSError()))
        events = collect(chat, markdown=True)
        self.assertEqual(answer_text(events), RESULT["answer"])
        self.assertEqual([data for name, data in events if name == "notice"], [{"text": ai_chat.NOTICE_TEXT}])

    def test_localized_events_pass_the_choice_to_the_answer_call(self):
        for options, system in (
            ({}, ai_chat.language_prompt(ai_chat.SYSTEM_PROMPT, "en")),
            ({"markdown": True}, ai_chat.language_prompt(ai_chat.MARKDOWN_SYSTEM_PROMPT, "en")),
        ):
            with self.subTest(options=options):
                transport = FakeTransport([chunks(LIST_ANSWER)])
                chat = AiChat(SETTINGS, transport=transport)

                async def run():
                    return [event async for event in chat.localized_events(QUESTION, "fast", lambda query: RESULT, lang="en", **options)]

                events = run_without_sockets(run())
                self.assertEqual(len(transport.calls), 1)  # 한국어 질문은 검색어로 바꾸지 않는다.
                self.assertEqual(sent_messages(transport)[0]["content"], system)
                if options:
                    self.assertEqual(answer_text(events), LIST_ANSWER)
                self.assertEqual(chat.available_slots, 4)


class RequestAndRouteTests(unittest.TestCase):
    def test_answer_format_defaults_to_plain_and_other_values_are_not_errors(self):
        self.assertEqual(ChatRequest(message="가상 질문").answer_format, "plain")
        self.assertEqual(ChatRequest(message="가상 질문", answer_format="markdown").answer_format, "markdown")
        for value in ("plain", "MARKDOWN", "markdown ", "html", "", 7, None, True, ["markdown"], {"markdown": True}):
            with self.subTest(value=value):
                self.assertEqual(ChatRequest(message="가상 질문", answer_format=value).answer_format, "plain")

    def test_both_routes_send_the_markdown_prompt_only_when_requested(self):
        cases = (
            ({}, ai_chat.SYSTEM_PROMPT),
            ({"answer_format": "plain"}, ai_chat.SYSTEM_PROMPT),
            ({"answer_format": "html"}, ai_chat.SYSTEM_PROMPT),
            ({"answer_format": 7}, ai_chat.SYSTEM_PROMPT),
            ({"answer_format": None}, ai_chat.SYSTEM_PROMPT),
            ({"answer_format": "markdown"}, ai_chat.MARKDOWN_SYSTEM_PROMPT),
        )
        for extra, system in cases:
            with self.subTest(route="stream", extra=extra):
                transport = FakeTransport([chunks(LIST_ANSWER)])
                response, events = stream(regulation_app(transport), {"message": ROUTE_QUESTION, **extra})
                self.assertEqual(response.status, 200)
                self.assertEqual(sent_messages(transport)[0]["content"], system)
                self.assertEqual(events[0][1]["citations"], [CITATION])
            with self.subTest(route="json", extra=extra):
                transport = FakeTransport([chunks(LIST_ANSWER)])
                response = call_app(regulation_app(transport), "POST", CHAT, json_body={"message": ROUTE_QUESTION, **extra}, allow_wait=True)
                self.assertEqual(response.status, 200)
                self.assertEqual(sent_messages(transport)[0]["content"], system)
                self.assertEqual(set(response.json()), SIX_FIELDS)

    def test_markdown_request_gets_the_list_intact_on_both_routes(self):
        body = {"message": ROUTE_QUESTION, "answer_format": "markdown"}
        _, events = stream(regulation_app(FakeTransport([chunks(LIST_ANSWER)])), body)
        self.assertEqual(joined_answer(events), LIST_ANSWER)
        self.assertEqual([name for name, _ in events], ["meta", *["answer"] * (len(events) - 2), "done"])
        response = call_app(regulation_app(FakeTransport([chunks(LIST_ANSWER)])), "POST", CHAT, json_body=body, allow_wait=True)
        self.assertEqual(response.json()["answer"], LIST_ANSWER)
        self.assertEqual(response.json()["citations"], [CITATION])

    def test_foreign_language_routes_pass_the_choice_too(self):
        for lang in ("en", "zh", "hi"):
            expected = ai_chat.language_prompt(ai_chat.MARKDOWN_SYSTEM_PROMPT, lang)
            body = {"message": ROUTE_QUESTION, "lang": lang, "answer_format": "markdown"}
            with self.subTest(route="stream", lang=lang):
                transport = FakeTransport([chunks(LIST_ANSWER)])
                _, events = stream(regulation_app(transport), body)
                system, user = sent_messages(transport)
                self.assertEqual(system["content"], expected)
                self.assertEqual(user["content"].splitlines()[-1], ai_chat.MARKDOWN_FOREIGN_ANSWER_FORMATS[lang])
                self.assertEqual(joined_answer(events), LIST_ANSWER)
            with self.subTest(route="json", lang=lang):
                transport = FakeTransport([chunks(LIST_ANSWER)])
                response = call_app(regulation_app(transport), "POST", CHAT, json_body=body, allow_wait=True)
                self.assertEqual(sent_messages(transport)[0]["content"], expected)
                self.assertEqual(response.json()["answer"], LIST_ANSWER)
            with self.subTest(route="stream without the choice", lang=lang):
                transport = FakeTransport([chunks(LIST_ANSWER)])
                stream(regulation_app(transport), {"message": ROUTE_QUESTION, "lang": lang})
                self.assertEqual(sent_messages(transport)[0]["content"], ai_chat.language_prompt(ai_chat.SYSTEM_PROMPT, lang))


if __name__ == "__main__":
    unittest.main()

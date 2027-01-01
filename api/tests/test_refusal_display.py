"""보류 문구가 화면에 떴다가 사라지거나 문장을 끊지 않는지 네트워크 없이 확인한다.

실제 화면에서 두 가지가 보였다. 모델이 보류 문구 뒤에 지침 문장을 따라 적어 그 글이 잠깐 떴다가 고정 보류
문구로 바뀌었고, 「…제한 사항은 규정 문서에서 근거를 찾지 못했어요.」에서 문구만 지워 「…제한 사항은」으로
끝나는 답이 남았다. 위쪽 AI 서버는 `test_ai_chat`의 가짜 전송으로 대신한다. 질문·조문·답은 모두 가상이다.
"""

import unittest
from unittest.mock import patch

from api.tests.asgi_harness import run_without_sockets
from api.tests.test_ai_chat import QUESTION, RESULT, SETTINGS, FakeTransport, answer_text, delta, sse

from app.services import ai_chat
from app.services.ai_chat import AiChat, ShownText
from app.services.chat_stub import refusal_text


PHRASE = ai_chat.REFUSAL_PREFIX
# 모델이 보류 문구 뒤에 따라 적은 지침 문장(규칙 4의 나머지).
COPIED_RULE = ai_chat.SYSTEM_PROMPT.split(PHRASE + ".")[1].split("\n")[0]
EVIDENCE = "제3조에 따르면 가상 달빛열람증은 별지기가 내줍니다."
TOPIC = "가상 달빛열람증을 다시 받을 수 있는 횟수는 규정 문서에서 근거를 찾지 못했어요."
HELD = {**RESULT, "answer": ai_chat.UNANSWERABLE_TEXT, "answered": False, "citations": []}


def pieces(text: str, size: int) -> bytes:
    return sse(*(delta(content=text[start:start + size]) for start in range(0, len(text), size)))


def run(text: str, *, size: int = 3, result=RESULT, lang: str = "ko", markdown: bool = False):
    """(조각 전송의 이벤트, JSON 응답). 같은 글을 `size` 글자씩 잘라 보낸다."""

    options = {"lang": lang, "markdown": markdown}

    async def both():
        chat = AiChat(SETTINGS, transport=FakeTransport([pieces(text, size)]))
        events = [event async for event in chat.events(result, QUESTION, "fast", **options)]
        chat = AiChat(SETTINGS, transport=FakeTransport([pieces(text, size)]))
        return events, await chat.complete(result, QUESTION, "fast", **options)

    return run_without_sockets(both())


def screens(events) -> list[str]:
    """화면이 조각을 받을 때마다 보여 주는 글을 차례로 돌려준다."""

    text, seen = "", []
    for name, data in events:
        if name == "answer":
            text = data["text"] if data["replace"] else text + data["text"]
            seen.append(text)
    return seen


class ShownTextTests(unittest.TestCase):
    def feed(self, parts, lang="ko"):
        shown = ShownText(lang)
        return [shown.feed(part) for part in parts], shown.shown

    def test_plain_text_passes_through_and_only_trailing_blanks_wait_for_the_next_piece(self):
        sent, shown = self.feed(["제3조에 ", "따르면 ", "별지기가", " 내줍니다.\n"])
        self.assertEqual(sent, ["제3조에", " 따르면", " 별지기가", " 내줍니다."])
        self.assertEqual(shown, "제3조에 따르면 별지기가 내줍니다.")

    def test_nothing_is_shown_from_where_the_phrase_starts(self):
        sent, shown = self.feed(["제3조에 따르면 내줍니다. 규정 문", "서에서 근거를 찾지 못했", "어요. 뒤에 온 글"])
        self.assertEqual(sent, ["제3조에 따르면 내줍니다.", "", ""])
        self.assertEqual(shown, "제3조에 따르면 내줍니다.")

    def test_a_word_that_only_begins_like_the_phrase_is_released_with_the_next_piece(self):
        sent, shown = self.feed(["가상 구름 도서관 규정", " 제3조에 따르면", " 가상 규", "칙입니다."])
        self.assertEqual(sent, ["가상 구름 도서관", " 규정 제3조에 따르면", " 가상", " 규칙입니다."])
        self.assertEqual(shown, "가상 구름 도서관 규정 제3조에 따르면 가상 규칙입니다.")

    def test_nothing_is_shown_from_a_basis_mark(self):
        for mark in ai_chat.BASIS_MARKS:
            with self.subTest(mark=mark):
                sent, shown = self.feed(["제3조에 따르면 내줍니다. " + mark[:1], mark[1:] + " 가상 규정 제3조"])
                self.assertEqual(sent, ["제3조에 따르면 내줍니다.", ""])
                self.assertEqual(shown, "제3조에 따르면 내줍니다.")

    def test_marks_at_the_start_of_a_line_wait_for_the_text_after_them(self):
        sent, shown = self.feed(["제3조 안내입니다.\n\n- ", "**", "첫째**", " 항목\n", "> ", "덧붙임"])
        self.assertEqual(sent, ["제3조 안내입니다.", "", "\n\n- **첫째**", " 항목", "", "\n> 덧붙임"])
        self.assertEqual(shown, "제3조 안내입니다.\n\n- **첫째** 항목\n> 덧붙임")

    def test_a_basis_line_with_marks_before_it_is_not_shown_at_all(self):
        for line in ("**근거:** 가상 규정 제3조", "- 근거: 가상 규정 제3조", "### 규정명: 가상 규정"):
            with self.subTest(line=line):
                parts = ["제3조에 따르면 내줍니다.\n\n" + line[:2], line[2:]]
                self.assertEqual(self.feed(parts), (["제3조에 따르면 내줍니다.", ""], "제3조에 따르면 내줍니다."))

    def test_one_character_at_a_time_never_shows_part_of_the_phrase(self):
        text = f"{EVIDENCE} {PHRASE}.{COPIED_RULE}"
        shown = ShownText()
        for character in text:
            shown.feed(character)
            self.assertTrue(EVIDENCE.startswith(shown.shown), shown.shown)
        self.assertEqual(shown.shown, EVIDENCE)

    def test_a_wrong_ending_is_put_right_before_it_is_shown(self):
        sent, shown = self.feed(["제3조의 절차를 따", "른습", "니다. 가상", " 별지기도 따", "라야 합니다."])
        self.assertEqual(sent, ["제3조의 절차를", "", " 따릅니다. 가상", " 별지기도", " 따라야 합니다."])
        self.assertEqual(shown, "제3조의 절차를 따릅니다. 가상 별지기도 따라야 합니다.")

    def test_foreign_phrase_is_held_in_any_letter_case_and_only_for_that_language(self):
        for lang, phrase in ai_chat.FOREIGN_REFUSALS.items():
            for written in (phrase, phrase.upper()):
                with self.subTest(lang=lang, written=written):
                    self.assertEqual(self.feed([written[:9], written[9:], " More."], lang), (["", "", ""], ""))
        english = ai_chat.FOREIGN_REFUSALS["en"]
        self.assertEqual(self.feed([english], "ko")[1], english)
        self.assertEqual(self.feed([PHRASE + "."], "en")[1], "")


class BasisLineTests(unittest.TestCase):
    def test_basis_line_after_an_answer_never_reaches_the_screen(self):
        cases = (
            (False, " 근거: 가상 규정 제3조"),
            (False, "\n규정명: 가상 규정"),
            (True, "\n\n**근거:** 가상 규정 제3조"),
            (True, "\n- 근거: 가상 규정 제3조"),
        )
        for markdown, tail in cases:
            for size in (1, 3, 400):
                with self.subTest(markdown=markdown, tail=tail, size=size):
                    events, body = run(EVIDENCE + tail, size=size, markdown=markdown)
                    seen = screens(events)
                    self.assertTrue(all(EVIDENCE.startswith(text) for text in seen), seen)
                    self.assertEqual(seen[-1], EVIDENCE)
                    self.assertFalse(any(data["replace"] for name, data in events if name == "answer"))
                    self.assertEqual(body["answer"], EVIDENCE)
                    self.assertIs(body["answered"], True)

    def test_answer_that_is_only_a_basis_line_arrives_whole_at_the_end(self):
        # 앞부분이 비면 원문을 둔다. 붙들고 있던 글을 끝에서 한 번에 보낸다.
        events, body = run("근거: 가상 규정 제3조", size=2)
        self.assertEqual(screens(events), ["근거: 가상 규정 제3조"])
        self.assertFalse(any(data["replace"] for name, data in events if name == "answer"))
        self.assertEqual(body["answer"], "근거: 가상 규정 제3조")

    def test_marks_left_at_the_end_of_an_answer_are_still_delivered(self):
        events, body = run(EVIDENCE + "\n\n---", size=2, markdown=True)
        self.assertEqual(screens(events)[-1], body["answer"])
        self.assertTrue(body["answer"].startswith(EVIDENCE))
        self.assertFalse(any(data["replace"] for name, data in events if name == "answer"))


class WrongEndingTests(unittest.TestCase):
    def test_wrong_ending_never_reaches_the_screen(self):
        # 모델은 조문의 「절차를 따른다」를 「따른습니다」로 고쳐 적곤 했다.
        written = "제3조에 따르면 가상 열람증은 가상 절차를 따른습니다. 따라서 별지기가 따른 길을 따릅니다."
        right = written.replace("따른습니다", "따릅니다")
        for result, markdown in ((RESULT, False), (RESULT, True), (HELD, False)):
            for size in (1, 2, 3, 400):
                with self.subTest(answered=result["answered"], markdown=markdown, size=size):
                    events, body = run(written, size=size, result=result, markdown=markdown)
                    seen = screens(events)
                    self.assertTrue(all(right.startswith(text) for text in seen), seen)
                    self.assertEqual((seen[-1], body["answer"]), (right, right))
                    self.assertFalse(any(data["replace"] for name, data in events if name == "answer"))


class CopiedRuleTests(unittest.TestCase):
    def test_copied_rule_after_the_phrase_never_reaches_the_screen(self):
        for markdown in (False, True):
            for size in (1, 2, 5, 400):
                with self.subTest(markdown=markdown, size=size):
                    events, body = run(f"{PHRASE}.{COPIED_RULE}", size=size, markdown=markdown)
                    self.assertEqual(screens(events), [refusal_text("ko")])
                    self.assertIs(events[-1][1]["answered"], False)
                    self.assertEqual(body["answer"], refusal_text("ko"))
                    self.assertIs(body["answered"], False)
                    self.assertEqual(body["citations"], [])

    def test_foreign_phrase_followed_by_more_text_shows_only_the_fixed_refusal(self):
        for lang, phrase in ai_chat.FOREIGN_REFUSALS.items():
            with self.subTest(lang=lang):
                events, body = run(f"{phrase} If any article fits the question, answer with it.", lang=lang, markdown=True)
                self.assertEqual(screens(events), [refusal_text(lang)])
                self.assertEqual(body["answer"], refusal_text(lang))
                self.assertIs(body["answered"], False)

    def test_guidance_answer_that_starts_with_the_phrase_shows_only_the_fixed_refusal(self):
        events, body = run(f"{PHRASE}. 구체적인 낱말로 다시 물어 주세요.", result=HELD)
        self.assertEqual(screens(events), [refusal_text("ko")])
        self.assertIs(events[-1][1]["answered"], False)
        self.assertNotIn("guided", body)

    def test_phrase_after_an_answer_is_dropped_without_flashing(self):
        for markdown in (False, True):
            for size in (1, 4, 400):
                with self.subTest(markdown=markdown, size=size):
                    events, body = run(f"{EVIDENCE} {PHRASE}.{COPIED_RULE}", size=size, markdown=markdown)
                    seen = screens(events)
                    for text in seen:
                        self.assertTrue(EVIDENCE.startswith(text), text)
                    self.assertEqual(seen[-1], EVIDENCE)
                    self.assertEqual(body["answer"], EVIDENCE)
                    self.assertIs(body["answered"], True)


class TopicSentenceTests(unittest.TestCase):
    def test_sentence_that_names_what_was_not_found_is_kept_whole(self):
        plain = f"{EVIDENCE} {TOPIC}"
        listed = f"{EVIDENCE}\n\n- 가상 별지기 면담 **2회** 이상\n- {TOPIC}"
        for text, markdown in ((plain, False), (plain, True), (listed, True)):
            for size in (1, 6, 400):
                with self.subTest(text=text, markdown=markdown, size=size):
                    events, body = run(text, size=size, markdown=markdown)
                    seen = screens(events)
                    # 화면의 글은 늘 최종 답의 앞부분이다. 떴다가 사라지는 글이 없다.
                    for shown in seen:
                        self.assertTrue(text.startswith(shown), shown)
                    self.assertEqual(seen[-1], text)
                    self.assertEqual([data for name, data in events if name == "answer" and data["replace"]], [])
                    self.assertEqual(body["answer"], text)
                    self.assertIs(body["answered"], True)
                    self.assertEqual(body["citations"], RESULT["citations"])

    def test_no_answer_ends_where_the_phrase_was_cut_out(self):
        cut = TOPIC.split(PHRASE)[0].rstrip()
        for text, markdown in ((f"{EVIDENCE} {TOPIC}", False), (f"{EVIDENCE}\n\n- {TOPIC}", True)):
            with self.subTest(markdown=markdown):
                _, body = run(text, markdown=markdown)
                self.assertFalse(body["answer"].endswith(cut), body["answer"])

    def test_article_number_inside_the_refusing_sentence_is_not_evidence(self):
        # 조 번호가 보류 문장 안에만 있으면 근거를 댄 답이 아니다. 조문 상자를 붙이지 않고 보류한다.
        for text in (f"제3조에 따르면 {TOPIC}", f"- 제3조에 따르면 {TOPIC}", TOPIC):
            for markdown in (False, True):
                with self.subTest(text=text, markdown=markdown):
                    events, body = run(text, markdown=markdown)
                    self.assertEqual(screens(events)[-1], refusal_text("ko"))
                    self.assertIs(events[-1][1]["answered"], False)
                    self.assertIs(body["answered"], False)
                    self.assertEqual(body["citations"], [])

    def test_joining_word_before_the_phrase_goes_with_it(self):
        for joiner in ("다만", "그러나", "다만,"):
            for text, markdown, expected in (
                (f"{EVIDENCE} {joiner} {PHRASE}.", False, EVIDENCE),
                (f"{EVIDENCE}\n\n- 가상 면담 2회\n- {joiner} {PHRASE}.", True, f"{EVIDENCE}\n\n- 가상 면담 2회"),
            ):
                with self.subTest(joiner=joiner, markdown=markdown):
                    _, body = run(text, markdown=markdown)
                    self.assertEqual(body["answer"], expected)
                    self.assertIs(body["answered"], True)

    def test_phrase_stuck_to_a_finished_sentence_or_a_foreign_one_is_still_only_removed(self):
        cases = (
            ("ko", "제3조에 따르면 별지기가 내줍니다 " + PHRASE + ".", "제3조에 따르면 별지기가 내줍니다"),
            ("ko", "제3조에 따르면 별지기가 내줘요 " + PHRASE, "제3조에 따르면 별지기가 내줘요"),
            ("en", "According to Article 3 (제3조), the keeper issues it " + PHRASE + ".",
             "According to Article 3 (제3조), the keeper issues it"),
        )
        for lang, text, expected in cases:
            with self.subTest(text=text):
                _, body = run(text, lang=lang)
                self.assertEqual(body["answer"], expected)
                self.assertIs(body["answered"], True)

    def test_guidance_keeps_a_topic_sentence_and_drops_a_bare_phrase(self):
        topic = "그 내용은 규정 문서에서 근거를 찾지 못했어요. 학사지원실에 확인해 보세요."
        for text, expected in ((topic, topic), (f"안녕하세요! {PHRASE}. 졸업 요건을 물어보세요.", "안녕하세요! 졸업 요건을 물어보세요.")):
            with self.subTest(text=text):
                events, body = run(text, result=HELD)
                self.assertEqual(answer_text(events), expected)
                self.assertEqual(body["answer"], expected)
                self.assertIs(body["guided"], True)


class CopiedInstructionTests(unittest.TestCase):
    """지침을 그대로 옮겨 적은 문장은 보류 문구가 없어도 답에 남지 않는다."""

    def rules(self, prompt):
        # 지침의 번호 규칙 줄에서 문장을 뽑는다. 따옴표 속 예문과 보류 문구가 든 문장은 뺀다.
        found = []
        for line in prompt.split("\n"):
            if line[:1].isdigit():
                for sentence in line.split(". ", 1)[1].split(". "):
                    if len(sentence) >= 20 and PHRASE not in sentence and '"' not in sentence:
                        found.append(sentence.rstrip(".") + ".")
        return found

    def test_every_long_rule_sentence_is_dropped_from_a_plain_and_a_formatted_answer(self):
        for markdown, prompt in ((False, ai_chat.SYSTEM_PROMPT), (True, ai_chat.MARKDOWN_SYSTEM_PROMPT)):
            rules = self.rules(prompt)
            self.assertGreaterEqual(len(rules), 8)
            for rule in rules:
                with self.subTest(markdown=markdown, rule=rule):
                    _, body = run(f"{EVIDENCE} {rule}", markdown=markdown)
                    self.assertEqual(body["answer"], EVIDENCE)
                    self.assertIs(body["answered"], True)

    def test_copied_rule_in_a_list_item_takes_the_item_with_it(self):
        text = f"{EVIDENCE}\n\n- 가상 별지기 면담 **2회** 이상\n-{COPIED_RULE}\n- 가상 서약서 제출"
        events, body = run(text, markdown=True)
        expected = f"{EVIDENCE}\n\n- 가상 별지기 면담 **2회** 이상\n- 가상 서약서 제출"
        self.assertEqual(body["answer"], expected)
        self.assertEqual(screens(events)[-1], expected)

    def test_answer_that_is_nothing_but_copied_rules_is_held(self):
        for result in (RESULT, HELD):
            with self.subTest(guided=result is HELD):
                prompt = ai_chat.GUIDANCE_PROMPT if result is HELD else ai_chat.SYSTEM_PROMPT
                copied = prompt.split("\n")[-1]
                events, body = run(copied, result=result)
                self.assertEqual(screens(events)[-1], refusal_text("ko"))
                self.assertIs(body["answered"], False)
                self.assertNotIn("guided", body)

    def test_answer_format_line_copied_from_the_user_message_is_dropped(self):
        for markdown, line in ((False, ai_chat.ANSWER_FORMAT), (True, ai_chat.MARKDOWN_ANSWER_FORMAT)):
            copied = line.split(". ")[-1] if not markdown else line.split(". ", 1)[1]
            with self.subTest(markdown=markdown):
                self.assertGreaterEqual(len("".join(copied.split())), ai_chat.MIN_ECHO_CHARS)
                _, body = run(f"{EVIDENCE} {copied}", markdown=markdown)
                self.assertEqual(body["answer"], EVIDENCE)

    def test_self_introduction_articles_and_short_sentences_are_not_taken_for_copies(self):
        # 이름 소개(지침 첫 줄), 조문 인용, 지침의 짧은 토막과 같은 문장은 정상 답이다.
        identity = ai_chat.IDENTITY_LINES["ko"]
        events, body = run(f"{identity} 졸업 요건을 물어보세요.", result=HELD)
        self.assertEqual(body["answer"], f"{identity} 졸업 요건을 물어보세요.")
        self.assertIs(body["guided"], True)
        quoted = f"제3조에 따르면 {RESULT['citations'][0]['snippet'].strip()}"
        self.assertEqual(run(quoted)[1]["answer"], ai_chat.finish_answer(quoted, QUESTION))
        short = "한국어로 답합니다."
        self.assertLess(len("".join(short.split())), ai_chat.MIN_ECHO_CHARS)
        self.assertEqual(run(f"{EVIDENCE} {short}")[1]["answer"], f"{EVIDENCE} {short}")

    def test_foreign_rule_lines_are_dropped_from_a_foreign_answer(self):
        for lang in ai_chat.FOREIGN_REFUSALS:
            added = ai_chat.language_prompt(ai_chat.SYSTEM_PROMPT, lang).split("\n")[-1]
            sentence = added.split(". ")[0].rstrip(".") + "."
            evidence = "According to Article 3 (제3조), the keeper issues it."
            with self.subTest(lang=lang):
                self.assertGreaterEqual(len("".join(sentence.split())), ai_chat.MIN_ECHO_CHARS)
                _, body = run(f"{evidence} {sentence}", lang=lang)
                self.assertEqual(body["answer"], evidence)

    def test_a_copy_that_speaks_more_politely_is_still_a_copy(self):
        def source(rule):
            return ai_chat.echo_source([{"content": f"이름 소개\n{rule}"}, {"content": "</질문>"}])

        rule, copied = (f"{asked} 사정이 달빛 조문에 없으면 그 조문의 조건을 쓴다." for asked in ("질문한", "질문하신"))
        self.assertEqual(ai_chat.without_echo(f"{EVIDENCE}\n- {copied}", source(rule)), EVIDENCE)
        self.assertEqual(ai_chat.without_echo(f"{EVIDENCE}\n{copied}", source(copied)), EVIDENCE)
        for answer in ("질문하신 사정은 달빛 조문에 적혀 있지 않습니다.", "질문하신 사정이 달빛 조문에 없습니다."):
            self.assertEqual(ai_chat.without_echo(f"{EVIDENCE}\n- {answer}", source(rule)), f"{EVIDENCE}\n- {answer}")
        # 답 예로 적어 둔 문장은 높여 적어도 정상 답이다.
        with patch.object(ai_chat, "_ECHO_ALLOWED", ai_chat._squeezed(rule)):
            self.assertEqual(ai_chat.without_echo(f"{EVIDENCE}\n{copied}", source(rule)), f"{EVIDENCE}\n{copied}")

    def test_text_without_copies_is_returned_untouched(self):
        source = ai_chat.echo_source(ai_chat.build_messages(RESULT, QUESTION))
        for text in (EVIDENCE, f"  {EVIDENCE}\n\n- 가상 면담 2회\n", f"{EVIDENCE} {TOPIC}"):
            with self.subTest(text=text):
                self.assertIs(ai_chat.without_echo(text, source), text)


class HelperTests(unittest.TestCase):
    def test_beside_refusal_leaves_out_only_the_sentences_with_the_phrase(self):
        text = f"{EVIDENCE} {TOPIC}\n- 가상 면담 2회. 그 밖의 조건은 {PHRASE}."
        self.assertEqual(ai_chat.beside_refusal(text), f"{EVIDENCE}\n- 가상 면담 2회.")
        self.assertEqual(ai_chat.beside_refusal(EVIDENCE), EVIDENCE)

    def test_strip_refusal_keeps_line_breaks_and_text_without_the_phrase(self):
        text = f"첫 줄입니다.\n{PHRASE}.\n\n끝 줄입니다.\n"
        self.assertEqual(ai_chat.strip_refusal(text), "첫 줄입니다.\n\n\n끝 줄입니다.\n")
        self.assertEqual(ai_chat.strip_refusal(EVIDENCE), EVIDENCE)


if __name__ == "__main__":
    unittest.main()

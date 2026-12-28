"""영어·중국어·힌디어 일반 답의 보류를 네트워크 없이 확인한다.

조문은 찾았지만 그 조문이 질문에 답하지 못할 때, 실제 모델은 한국어 보류 문구를 반쯤 옮겨 적었다
(「规定文档에서 근거를 찾지 못했어요」). 서버가 그 글을 보류로 알아보지 못해 무관한 조문 상자가 답에 붙었다.
여기서는 모델을 부르지 않는다. 지침이 그 언어의 보류 문장을 주는지, 서버가 그 문장과 조 번호 없는 답을
보류로 바꾸는지만 본다. 위쪽 AI 서버는 `test_ai_chat`의 가짜 전송으로 대신한다. 질문·조문·답은 모두 가상이다.
"""

import unittest

from api.tests.asgi_harness import run_without_sockets
from api.tests.test_ai_chat import QUESTION, RESULT, SETTINGS, FakeTransport, answer_text, delta, sse

from app.services import ai_chat
from app.services.ai_chat import AiChat, hold_foreign
from app.services.chat_stub import refusal_text


PHRASES = ai_chat.FOREIGN_REFUSALS
FOREIGN = {"en": "who hands out the fictional moon permit?", "zh": "虚构的月光阅览证由谁发放？", "hi": "काल्पनिक चाँदनी कार्ड कौन देता है?"}
# 조 번호를 밝힌 가상 답. 서식 답에서도 그대로 남는 한 문장이다.
ANSWERS = {
    "en": "According to Article 3 (제3조), the fictional keeper hands it out.",
    "zh": "根据第3条（제3조），由虚构的管理员发放。",
    "hi": "अनुच्छेद 3 (제3조) के अनुसार, इसे काल्पनिक प्रबंधक देता है।",
}


def both(parts, lang, *, markdown=False, question=None):
    """같은 가짜 답으로 (조각 전송 이벤트, JSON 본문)을 얻는다."""

    stream = sse(*(delta(content=part) for part in parts))
    question = question or FOREIGN.get(lang, QUESTION)
    options = {"lang": lang, "markdown": markdown}

    async def run():
        source = AiChat(SETTINGS, transport=FakeTransport([stream]))
        events = [event async for event in source.events(RESULT, question, "fast", **options)]
        body = await AiChat(SETTINGS, transport=FakeTransport([stream])).complete(RESULT, question, "fast", **options)
        return events, body

    return run_without_sockets(run())


class HoldPhraseTests(unittest.TestCase):
    def test_phrase_is_the_first_sentence_of_the_fixed_refusal_shown_on_screen(self):
        self.assertEqual(sorted(PHRASES), ["en", "hi", "zh"])
        for lang, phrase in PHRASES.items():
            with self.subTest(lang=lang):
                self.assertTrue(refusal_text(lang).startswith(phrase))
                self.assertNotEqual(refusal_text(lang), phrase)
                self.assertFalse(any(ai_chat.is_hangul(c) for c in phrase))

    def test_article_answer_prompts_tell_the_phrase_of_the_language_and_never_the_korean_one(self):
        for prompt in (ai_chat.SYSTEM_PROMPT, ai_chat.MARKDOWN_SYSTEM_PROMPT):
            korean = prompt.split("\n")
            rule = [line for line in korean if line.startswith("4. ")]
            self.assertEqual(len(rule), 1)
            self.assertIn(f"정확히 이 문장만 씁니다: {ai_chat.REFUSAL_PREFIX}. ", rule[0])
            for lang, name in (("en", "영어"), ("zh", "중국어"), ("hi", "힌디어")):
                with self.subTest(lang=lang, markdown=prompt is ai_chat.MARKDOWN_SYSTEM_PROMPT):
                    sent = ai_chat.language_prompt(prompt, lang).split("\n")
                    self.assertNotIn(ai_chat.REFUSAL_PREFIX, "\n".join(sent))
                    # 첫 줄, 규칙 1, 규칙 4의 보류 문장, 끝에 더한 두 줄만 한국어 지침과 다르다.
                    expected = list(korean)
                    expected[0] = ai_chat.IDENTITY_LINES[lang]
                    expected[expected.index("1. 한국어로 답합니다.")] = f"1. {name}로 답합니다."
                    expected[expected.index(rule[0])] = rule[0].replace(f"{ai_chat.REFUSAL_PREFIX}.", PHRASES[lang])
                    self.assertEqual(sent[:-2], expected)
                    self.assertIn(f"정확히 이 문장만 씁니다: {PHRASES[lang]} 질문에 맞는 조문이", "\n".join(sent))
                    # 보류 문구는 규칙 4 한 곳에만 있다. 끝줄에 되풀이하면 모델이 답할 수 있는 질문도 보류했다.
                    self.assertEqual("\n".join(sent).count(PHRASES[lang]), 1)
                    self.assertEqual(
                        sent[-2], f"답은 {name}로 쓴다. 조문 번호(제N조)와 문서명은 한국어 원문 표기를 괄호로 남긴다. 숫자 기준은 그대로 쓴다.",
                    )
                    self.assertNotIn("보류할 때는", "\n".join(sent))

    def test_korean_prompts_keep_the_korean_phrase(self):
        for prompt in (ai_chat.SYSTEM_PROMPT, ai_chat.MARKDOWN_SYSTEM_PROMPT, ai_chat.GUIDANCE_PROMPT):
            self.assertIs(ai_chat.language_prompt(prompt, "ko"), prompt)
        for prompt in (ai_chat.SYSTEM_PROMPT, ai_chat.MARKDOWN_SYSTEM_PROMPT):
            self.assertEqual(prompt.count(ai_chat.REFUSAL_PREFIX), 1)
            for phrase in PHRASES.values():
                self.assertNotIn(phrase, prompt)

    def test_prompt_without_the_korean_phrase_stops_instead_of_sending_a_half_changed_prompt(self):
        broken = ai_chat.SYSTEM_PROMPT.replace(ai_chat.REFUSAL_PREFIX, "가상 문구")
        with self.assertRaises(ValueError):
            ai_chat.language_prompt(broken, "en")
        # 안내 지침에는 보류 문구가 없다. 바꿀 것이 없어도 멈추지 않는다.
        self.assertNotIn(ai_chat.REFUSAL_PREFIX, ai_chat.GUIDANCE_PROMPT)
        ai_chat.language_prompt(ai_chat.GUIDANCE_PROMPT, "en", guidance=True)


class HoldForeignTests(unittest.TestCase):
    HOLD = ai_chat.REFUSAL_PREFIX + "."

    def test_text_without_the_phrase_and_korean_requests_come_back_untouched(self):
        for lang, answer in ANSWERS.items():
            self.assertIs(hold_foreign(answer, lang), answer)
        for lang in ("ko", "de", ""):
            text = " ".join(PHRASES.values())
            self.assertIs(hold_foreign(text, lang), text)
        # 다른 언어의 문구는 바꾸지 않는다.
        self.assertIs(hold_foreign(PHRASES["zh"], "en"), PHRASES["zh"])
        self.assertIs(hold_foreign(PHRASES["en"], "zh"), PHRASES["en"])
        self.assertIs(hold_foreign(PHRASES["en"], "hi"), PHRASES["en"])
        self.assertIs(hold_foreign(PHRASES["hi"], "en"), PHRASES["hi"])

    def test_phrase_alone_becomes_the_korean_hold_phrase(self):
        for lang, phrase in PHRASES.items():
            bare = phrase.rstrip(".。।")
            self.assertNotEqual(bare, phrase)
            for text in (phrase, bare, phrase.upper(), f"  {phrase}\n"):
                with self.subTest(lang=lang, text=text):
                    self.assertEqual(hold_foreign(text, lang).strip(), self.HOLD)

    def test_whole_sentence_with_the_phrase_is_replaced_so_no_lead_in_is_left(self):
        # 모델은 답 형식에 끌려 보류 문구 앞에 조 번호를 붙였다. 문구만 지우면 「根据 제141조（제141조），」가 남는다.
        self.assertEqual(hold_foreign("根据 제141조（제141조），现有规章文件中未找到相关内容。", "zh"), self.HOLD)
        self.assertEqual(
            hold_foreign("According to Article 141 (제141조), this information could not be found in the available regulations.", "en"),
            self.HOLD,
        )
        self.assertEqual(hold_foreign("अनुच्छेद 141 (제141조) के अनुसार, यह जानकारी उपलब्ध नियमों में नहीं मिली।", "hi"), self.HOLD)
        # 힌디어로 답하던 모델은 문구의 첫 낱말 「यह(이)」를 「कोई(어떤)」로 바꿔 적었다.
        self.assertEqual(hold_foreign("अनुच्छेद 88 (제88조) के अनुसार, काल्पनिक दफ़्तर से जुड़ी कोई जानकारी उपलब्ध नियमों में नहीं मिली।", "hi"), self.HOLD)

    def test_hindi_answer_that_opens_with_its_own_words_for_nothing_found_is_a_hold(self):
        for text in (
            "अनुच्छेद 147 (제147조) के अनुसार, काल्पनिक समयसीमा से संबंधित कोई जानकारी उपलब्ध नहीं है।",
            "काल्पनिक दफ़्तर की जानकारी नियमों में नहीं मिलती।",
            "अनुच्छेद 88 (제88조) के अनुसार, काल्पनिक दफ़्तर की कोई जानकारी शैक्षणिक नियमावली (가상 학칙) में नहीं मिली।",
            "इस बारे में जानकारी नहीं दी गई है",
            "अनुच्छेद 147 (제147조) के अनुसार, काल्पनिक समय इस नियमावली में निर्धारित नहीं है।",
            "अनुच्छेद 147 (제147조) के अनुसार, काल्पनिक ईमेल यहाँ उपलब्ध नियमों में नहीं मिली।",
            "काल्पनिक समयसीमा शैक्षणिक नियमावली (가상 학칙) में उपलब्ध नहीं है।",
        ):
            with self.subTest(text=text):
                self.assertEqual(hold_foreign(text, "hi"), self.HOLD)
                self.assertIs(hold_foreign(text, "en"), text)
                # 제 말로 적은 뒤에 정해 둔 문구를 한 번 더 적기도 했다.
                self.assertEqual(hold_foreign(f"{text.rstrip('।')}। {PHRASES['hi']}", "hi"), self.HOLD * 2)
        # 조문으로 답한 뒤에 덧붙인 말이면 답을 그대로 둔다. 무엇을 찾지 못했는지 학생이 알 수 있다.
        for text in (
            "अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक सीमा 2.5 अंक है। फ़ीस की जानकारी उपलब्ध नहीं है।",
            "अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक सीमा 2.5 अंक है।\n\n- फ़ीस की जानकारी उपलब्ध नहीं है।",
            "अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक बार की सीमा नियमों में निर्धारित नहीं है। हर बार 2 अंक कटते हैं।",
            "अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक आवेदन की प्रक्रिया नियमों में नहीं मिली।\n\n- पात्रता 2 सेमेस्टर के बाद मिलती है।",
            "अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक छुट्टी मान्य नहीं है।",
        ):
            with self.subTest(text=text):
                self.assertIs(hold_foreign(text, "hi"), text)

    def test_other_sentences_lines_and_decimals_are_kept(self):
        answer = (
            "According to Article 3 (제3조), the fictional limit is 2.5 points. "
            f"{PHRASES['en']}\n\n- fictional item one\n- {PHRASES['en']}\n"
        )
        self.assertEqual(
            hold_foreign(answer, "en"),
            f"According to Article 3 (제3조), the fictional limit is 2.5 points.{self.HOLD}\n\n- fictional item one\n{self.HOLD}\n",
        )
        answer = f"根据第3条（제3条），虚构上限为2.5分。{PHRASES['zh']}其余照旧。"
        self.assertEqual(hold_foreign(answer, "zh"), f"根据第3条（제3条），虚构上限为2.5分。{self.HOLD}其余照旧。")
        answer = f"अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक सीमा 2.5 अंक है। {PHRASES['hi']} बाकी वैसा ही है।"
        self.assertEqual(hold_foreign(answer, "hi"), f"अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक सीमा 2.5 अंक है।{self.HOLD} बाकी वैसा ही है।")


class ForeignHoldJudgmentTests(unittest.TestCase):
    def assert_held(self, parts, lang, markdown):
        events, body = both(parts, lang, markdown=markdown)
        self.assertEqual(events[0][0], "meta")
        self.assertEqual(events[-2], ("answer", {"text": refusal_text(lang), "replace": True}))
        self.assertIs(events[-1][1]["answered"], False)
        self.assertNotIn("guided", events[-1][1])
        self.assertNotIn("notice", [name for name, _ in events])
        self.assertEqual(body["answer"], refusal_text(lang))
        self.assertIs(body["answered"], False)
        self.assertEqual(body["citations"], [])
        self.assertNotIn("notice", body)

    def assert_kept(self, parts, lang, markdown, expected):
        events, body = both(parts, lang, markdown=markdown)
        self.assertEqual(answer_text(events), expected)
        self.assertNotIn("answered", events[-1][1])
        self.assertEqual(body["answer"], expected)
        self.assertIs(body["answered"], True)
        self.assertEqual(body["citations"], RESULT["citations"])

    def test_phrase_of_the_language_becomes_the_fixed_refusal_without_citations(self):
        for lang, phrase in PHRASES.items():
            cases = (
                (phrase,),
                (phrase[:9], phrase[9:]),
                (phrase.rstrip(".。।"),),
                (phrase + " ", "Please ask the fictional office."),
            )
            for markdown in (False, True):
                for parts in cases:
                    with self.subTest(lang=lang, markdown=markdown, parts=parts):
                        self.assert_held(parts, lang, markdown)

    def test_phrase_after_an_article_number_lead_in_is_held_too(self):
        cases = (
            ("zh", "根据 제141조（제141조），现有规章文件中未找到相关内容。"),
            ("en", "According to Article 141 (제141조), this information could not be found in the available regulations."),
            ("hi", "अनुच्छेद 141 (제141조) के अनुसार, यह जानकारी उपलब्ध नियमों में नहीं मिली।"),
        )
        for lang, answer in cases:
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown):
                    self.assert_held((answer,), lang, markdown)

    def test_refusal_in_the_models_own_words_is_held_when_it_names_no_article(self):
        # 실제 모델이 고치기 전 지침에 쓴 글. 조 번호가 없어 근거를 대지 못한 답이다.
        cases = (
            ("zh", "规定文档에서 근거를 찾지 못했어요."),
            ("en", "I could not find the basis in the regulation document."),
            ("en", "The fictional regulations do not say how to join a club."),
            ("zh", "在提供的条款中找不到关于虚构社团的规定。"),
            ("hi", "काल्पनिक नियमों में क्लब के बारे में कुछ नहीं लिखा है।"),
        )
        for lang, answer in cases:
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown, answer=answer):
                    self.assert_held((answer,), lang, markdown)

    def test_answer_that_names_an_article_stays_and_keeps_its_citations(self):
        for lang, answer in ANSWERS.items():
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown):
                    events, _ = both((answer,), lang, markdown=markdown)
                    self.assertEqual([data for name, data in events if name == "answer"], [{"text": answer, "replace": False}])
                    self.assert_kept((answer,), lang, markdown, answer)
        # 한국어 표기만 남긴 조 번호, 두 표기를 섞은 조 번호, 여럿을 묶은 조 번호도 근거다.
        for lang, answer in (
            ("en", "The fictional keeper hands it out under 제3조."),
            ("zh", "根据第3조의2(가상 열람)的规定，由虚构的管理员发放。"),
            ("zh", "根据第 3 條，由虚构的管理员发放。"),
            ("en", "Under Articles 3 and 4, the fictional keeper hands it out."),
            ("hi", "इसे काल्पनिक प्रबंधक 제3조 के तहत देता है।"),
            ("hi", "अनुच्छेद ३ के अनुसार, इसे काल्पनिक प्रबंधक देता है।"),
            ("hi", "अनुच्छेदों 3 और 4 के अनुसार, इसे काल्पनिक प्रबंधक देता है।"),
            ("hi", "धारा 3 के अनुसार, इसे काल्पनिक प्रबंधक देता है।"),
        ):
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown, answer=answer):
                    self.assert_kept((answer,), lang, markdown, answer)

    def test_article_number_shapes_of_foreign_answers_do_not_change_the_korean_judgment(self):
        # 넓힌 조 번호 모양은 한국어가 아닌 답에만 쓴다. 한국어 답에서 보류 문구 뒤에 남은 글은 전과 같은 식으로 본다.
        for mark in ("제3조", "Article 3", "第3条"):
            self.assertTrue(ai_chat._EVIDENCE.search(mark) and ai_chat._FOREIGN_EVIDENCE.search(mark))
        for mark in ("第3조의2", "第 3 條", "Articles 3", "अनुच्छेद 3", "अनुच्छेद ३", "अनुच्छेदों 3", "धारा 3"):
            self.assertIsNone(ai_chat._EVIDENCE.search(mark))
            self.assertTrue(ai_chat._FOREIGN_EVIDENCE.search(mark))
        for text in ("3 credits", "2.5", "the fictional article", "条", "Article", "3 क्रेडिट", "अनुच्छेद", "नियमों की धारा"):
            self.assertIsNone(ai_chat._FOREIGN_EVIDENCE.search(text))
        mixed = f"가상 문서 第3조의2에는 그런 내용이 없습니다. {ai_chat.REFUSAL_PREFIX}."
        self.assert_held((mixed,), "ko", False)

    def test_phrase_added_after_a_real_answer_is_removed_and_the_answer_stays(self):
        for lang, answer in ANSWERS.items():
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown):
                    gap = "" if lang == "zh" else " "
                    self.assert_kept((answer + gap, PHRASES[lang]), lang, markdown, answer)
        listed = f"{ANSWERS['en']}\n\n- fictional item one\n- {PHRASES['en']}"
        self.assert_kept((listed,), "en", True, f"{ANSWERS['en']}\n\n- fictional item one")

    def test_korean_phrase_from_the_model_still_holds_a_foreign_answer(self):
        for lang in PHRASES:
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown):
                    self.assert_held((ai_chat.REFUSAL_PREFIX + ".",), lang, markdown)

    def test_korean_judgment_is_unchanged(self):
        # 한국어 답은 조 번호가 없어도 그대로 보인다. 다른 언어의 보류 문장도 한국어 요청에서는 보류 표시가 아니다.
        for markdown in (False, True):
            for answer in ("가상의 별지기가 내줍니다.", *PHRASES.values()):
                with self.subTest(markdown=markdown, answer=answer):
                    events, body = both((answer,), "ko", markdown=markdown)
                    self.assertEqual(answer_text(events), answer)
                    self.assertNotIn("answered", events[-1][1])
                    self.assertIs(body["answered"], True)
                    self.assertEqual(body["citations"], RESULT["citations"])
            self.assert_held((ai_chat.REFUSAL_PREFIX + ".",), "ko", markdown)

    def test_guidance_answers_are_not_judged_by_article_numbers(self):
        held = {**RESULT, "answered": False, "citations": []}
        for lang, reply in (("en", "Hello! Ask me about graduation."), ("zh", "你好！可以问我毕业要求。"), ("hi", "नमस्ते! ग्रेजुएशन के बारे में पूछिए।")):
            with self.subTest(lang=lang):
                stream = sse(delta(content=reply))

                async def run():
                    chat = AiChat(SETTINGS, transport=FakeTransport([stream]))
                    return [event async for event in chat.events(held, FOREIGN[lang], "fast", lang=lang)]

                events = run_without_sockets(run())
                self.assertEqual(answer_text(events), reply)
                self.assertIs(events[-1][1]["guided"], True)


class SameNumberTests(unittest.TestCase):
    """외국어 답은 조 번호를 두 표기로 나란히 적는다. 괄호 안의 번호가 옆 조의 것이면 앞 번호에 맞춘다."""

    def test_the_number_in_brackets_follows_the_number_before_it(self):
        for lang, answer in ANSWERS.items():
            with self.subTest(lang=lang):
                wrong = answer.replace("제3조", "제4조")
                self.assertNotEqual(wrong, answer)
                events, body = both((wrong,), lang)
                self.assertEqual((answer_text(events), body["answer"]), (answer, answer))

    def test_a_title_beside_the_number_does_not_matter(self):
        self.assertEqual(ai_chat.same_numbers("第3条（제4조 달빛 열람），虚构。", RESULT["citations"]), "第3条（제3조 달빛 열람），虚构。")

    def test_other_writings_are_left_alone(self):
        for answer in (
            # 앞 번호가 보낸 조문의 것이 아니면 어느 쪽이 맞는지 알 수 없다.
            "根据第9条（제3조），由虚构的管理员发放。",
            # 가지 번호가 붙은 조와, 번호가 나란하지 않은 글
            "According to Article 3 (제4조의2), the fictional keeper hands it out.",
            # 두 조를 나란히 적은 괄호. 첫 번호는 바로 앞의 번호와 짝이 아니다.
            "根据第5条和第3条（제5조、제3조），由虚构的管理员发放。",
            "According to Articles 5 and Article 3 (제5조(달), 제3조(별)), the fictional keeper hands it out.",
            "According to Article 3 (제3조) and Article 5 (제5조), the fictional keeper hands it out.",
            "제3조(제4조)",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(ai_chat.same_numbers(answer, RESULT["citations"]), answer)


if __name__ == "__main__":
    unittest.main()

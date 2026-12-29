"""조문이 정하지 않은 것을 된다거나 안 된다고 단정하지 않게 하는 지침과 판정을 네트워크 없이 확인한다.

휴학 연장처럼 「사유가 있으면 위원회가 심의한다」고만 적힌 일을 물으면, 실제 모델은 조문에 없는 사유를
「안 됩니다」라고 잘라 말했다. 이런 질문에만 지침을 더 보내, 조문의 조건을 쓰고 나머지는 적혀 있지 않다고 밝히게 한다.
여기서는 모델을 부르지 않는다. 그런 질문에만 지침이 붙는지, 그렇게 쓴 답이 화면까지 그대로 가는지,
적혀 있지 않다는 말뿐인 답이 보류로 바뀌는지만 본다. 질문·조문·답은 모두 가상이다.
"""

import re
import unittest

from api.tests.asgi_harness import run_without_sockets
from api.tests.test_ai_chat import RESULT, SETTINGS, CallsTransport, FakeTransport, answer_text, delta, sse

from app.services import ai_chat, open_case
from app.services.ai_chat import AiChat, says_nothing
from app.services.chat_stub import refusal_text


LANGS = ("ko", "en", "zh", "hi")
QUESTIONS = {
    "ko": "가상 이삿날이라 달빛열람증을 더 오래 쓸 수 있나요",
    "en": "Can I keep the fictional moon permit longer because I am moving?",
    "zh": "因为搬家，虚构的月光阅览证可以延长吗？",
    "hi": "क्या घर बदलने की वजह से काल्पनिक चाँदनी कार्ड बढ़ सकता है?",
}
# 넓은 조건이 있는 조문을 찾은 결과
BROAD = {**RESULT, "citations": [{**RESULT["citations"][0], "snippet": "제3조(가상 열람증) 부득이한 사유가 있으면 별지기 모임의 심의를 거쳐 열람증을 늘릴 수 있다."}]}
# 지침이 바라는 답. 조문의 조건과 정하는 곳을 쓰고, 질문한 사정은 적혀 있지 않다고 밝힌다.
OPEN_ANSWERS = {
    "ko": (
        "제3조에 따르면 부득이한 사유가 있으면 별지기 모임의 심의를 거쳐 달빛열람증을 늘릴 수 있습니다. "
        "이삿날이 그 사유에 해당하는지는 제3조에 적혀 있지 않고, 별지기 모임이 정합니다."
    ),
    "en": (
        "According to Article 3 (제3조), the fictional permit may be extended for unavoidable reasons after review by the keepers' committee. "
        "Article 3 does not specify whether moving house qualifies; the keepers' committee decides."
    ),
    "zh": "根据第3条（제3조），有不得已事由时，经管理员委员会审议可以延长虚构的阅览证。搬家是否属于该事由，第3条没有写明，由管理员委员会决定。",
    "hi": (
        "अनुच्छेद 3 (제3조) के अनुसार, अपरिहार्य कारण होने पर काल्पनिक समिति की समीक्षा के बाद कार्ड बढ़ सकता है। "
        "घर बदलना ऐसा कारण है या नहीं, यह अनुच्छेद 3 में नहीं लिखा है और समिति तय करती है।"
    ),
}
# 조문의 내용은 없이 적혀 있지 않다고만 한 답. 조 번호가 있어도 보류와 같다.
NOTHING = {
    "ko": (
        "가상 별지기의 전화번호는 제3조에 적혀 있지 않습니다.",
        "가상 별지기의 전화번호에 대한 내용은 제3조와 제12조의2에 명시되어 있지 않습니다. 다른 조문에서도 확인할 수 없습니다.",
        "제3조에 따르면 가상 구름 도서관 규정에는 별지기 전화번호에 대한 정보가 없습니다.",
        "별지기의 전화번호는 제3조에서 다루고 있지 않습니다. 이를 정한 조문도 가상 규정에 없습니다.",
        "제3조는 별지기의 전화번호를 정하고 있지 않습니다.",
        "가상 별지기의 전화번호는 제3조, 제5조에 나와 있지 않습니다.", "제3조에 따르면, 별지기의 전화번호는 적혀 있지 않습니다.",
    ),
    "en": ("According to Article 3 (제3조), the keeper's phone number is not specified in the fictional regulations.",
           "Article 3 (제3조) does not mention the keeper's phone number.",
           "There is no information about the keeper's phone number in Article 3 (제3조).",
           "Articles 3 and 5 (제3조, 제5조) do not state the keeper's phone number."),
    "zh": ("根据第3条（제3조），规章文件中未找到关于虚构管理员电话的内容。", "第3条（제3조）没有写明虚构管理员的电话，因此无法确认。", "第3条（제3조）中没有相关规定。",
           "关于虚构管理员的电话，第3条（제3조）未提及。", "根据第3条（제3조）和第5条（제5조），管理员的电话没有写明。"),
    "hi": ("अनुच्छेद 3 (제3조) के अनुसार, काल्पनिक प्रबंधक के फ़ोन नंबर का उल्लेख नहीं है।", "अनुच्छेद 3 (제3조) में यह नहीं लिखा है।",
           "काल्पनिक प्रबंधक के फ़ोन नंबर के बारे में अनुच्छेद 3 (제3조) में नहीं लिखा है।"),
}
# 보류로 바꾸면 안 되는 답. 적혀 있지 않다는 말 옆에 조문의 내용이나 정하는 곳이 있거나, 「…지 않습니다」가 조문의 내용 그 자체다.
WITH_CONTENT = {
    "ko": (
        "제3조에 따르면 달빛열람증 요금은 가상 요금표를 따르며, 얼마인지는 적혀 있지 않습니다.",
        "제3조에 따르면 달빛열람증 요금은 가상 요금표를 따릅니다. 얼마인지는 제3조에 적혀 있지 않습니다.",
        "제3조에 따르면 별지기 모임의 심의를 거쳐 늘릴 수 있으며, 이삿날이 해당하는지는 적혀 있지 않습니다.",
        "제3조에 따르면 별지기의 승인을 받아야 하는데, 이삿날이 해당하는지는 적혀 있지 않습니다.",
        "제3조는 별지기가 정한다고 적었을 뿐 이삿날이 해당하는지는 적혀 있지 않습니다.",
        "이삿날이 그 사유에 해당하는지는 제3조에 적혀 있지 않고, 별지기 모임이 정합니다.",
        "제3조에 따르면 달빛열람증은 보름날에만 쓸 수 있습니다.",
        "제3조에 따르면 흐린 날은 열람 기간에 포함되지 않습니다.",
        "제3조에 따르면 열람증을 돌려주지 않으면 별자리표를 확인할 수 없습니다.",
        "제3조에는 별지기 모임의 심의를 거쳐 늘린다는 조건 외에 이사에 관한 내용은 없습니다.",
        "제3조에서 정한 조건은 별지기 모임의 확인으로, 이삿날이 해당하는지는 적혀 있지 않습니다.",
        "제3조는 별지기에게 맡겼을 뿐, 이사에 대해서는 규정하고 있지 않습니다.",
        "제3조에 따르면 별지기가 늘려 줍니다만, 이삿날이 해당하는지는 적혀 있지 않습니다.",
        "제3조에 따르면 요금은 ｢가상 요금 규칙｣에서 정하기 때문에 무료인지는 적혀 있지 않습니다.",
        "열람증은 한 번에 보름까지인데 이삿날이 해당하는지는 제3조에 적혀 있지 않습니다.", "별지기의 승인이 필요한데 이삿날은 제3조에 적혀 있지 않습니다.",
        "비 오는 날은 쉬는 반면 이삿날은 제3조에 적혀 있지 않습니다.", "제3조에 적힌 사유 네 가지 가운데 이삿날은 명시되어 있지 않습니다.",
        "별지기가 볼 일이어서 이삿날이 해당하는지는 제3조에 적혀 있지 않습니다.", "비 오는 날은 쉬는데 이삿날에 대해서, 제3조에는 적혀 있지 않습니다.",
        "제3조에 따르면 별도의 성적 기준은 없습니다.",
        "제3조에 따르면 다시 빌린 기록은 별빛 장부에 기재되지 않습니다.", "제3조에 따르면 늦게 낸 기록은 열람증명서에 나와 있지 않습니다.",
    ),
    "en": ("Article 3 (제3조) says the fee follows the fictional price list. It does not specify the amount.",
           "Whether moving qualifies is not specified in Article 3 (제3조), and the keepers' committee decides.",
           "According to Article 3 (제3조), moon permits are not provided on cloudy days.",
           "According to Article 3 (제3조), cloudy days are not included in the reading period.",
           "Article 3 (제3조) does not specify whether moving qualifies; this is left to the keepers.",
           "Article 3 (제3조) refers to the fictional price list and does not state whether it is free.",
           "According to Article 3 (제3조), a form that does not state the reason is not accepted.",
           "According to Article 3 (제3조), late returns that are not mentioned in the list count as ordinary ones.",
           "Article 3 (제3조) names rain as a reason whereas moving is not mentioned.", "Article 3 (제3조) covers rainy days – moving is not mentioned.",
           "Under Article 3 (제3조) a rainy day gives you 5 days, moving is not mentioned."),
    "zh": ("根据第3条（제3조），费用按照虚构价目表收取。金额没有写明。", "第3条（제3조）没有写明搬家是否属于该事由，由管理员委员会决定。",
           "根据第3条（제3조），阴天不包含在阅览期限内。", "根据第3条（제3조），经审议后可以延长，但没有写明搬家是否符合。",
           "第3条（제3조）没有写明搬家是否符合，要看管理员的审议结果。", "根据第3条（제3조），没有写明理由的申请书不予受理。",
           "第3条（제3조）列出的是雨天而没有写明搬家。", "根据第3条（제3조）雨天算作五天假，没有写明搬家。"),
    "hi": ("अनुच्छेद 3 (제3조) के अनुसार, शुल्क काल्पनिक सूची के अनुसार लिया जाता है। राशि का उल्लेख नहीं है।",
           "अनुच्छेद 3 (제3조) के अनुसार, बादल वाले दिन काल्पनिक कार्ड उपलब्ध नहीं है।",
           "अनुच्छेद 3 (제3조) के अनुसार, कारण होने पर प्रबंधक कार्ड बढ़ाते हैं, पर घर बदलने का उल्लेख नहीं है।",
           "अनुच्छेद 3 (제3조) के अनुसार शुल्क अलग सूची से लगता है और राशि का उल्लेख नहीं है।",
           "अनुच्छेद 3 (제3조) के अनुसार प्रबंधक की अनुमति से कार्ड बढ़ सकता है लेकिन घर बदलने के बारे में नहीं लिखा है।"),
}


def both(answer, lang="ko", *, markdown=False, size=7, result=BROAD):
    """같은 가짜 답으로 (조각 전송 이벤트, JSON 본문)을 얻는다."""

    stream = sse(*(delta(content=answer[start:start + size]) for start in range(0, len(answer), size)))
    options = {"lang": lang, "markdown": markdown}

    async def run():
        source = AiChat(SETTINGS, transport=FakeTransport([stream]))
        events = [event async for event in source.events(result, QUESTIONS[lang], "fast", **options)]
        body = await AiChat(SETTINGS, transport=FakeTransport([stream])).complete(result, QUESTIONS[lang], "fast", **options)
        return events, body

    return run_without_sockets(run())


def rule(prompt, number):
    """규칙 하나의 글. 줄로 나눈 규칙이면 딸린 줄까지 모은다."""

    found = re.search(rf"^{number}\. .*?(?=^[0-9]\. |^\n|\Z)", prompt, re.MULTILINE | re.DOTALL)
    return found.group(0) if found else ""


class PromptTests(unittest.TestCase):
    def test_usual_prompts_say_nothing_about_open_cases(self):
        for prompt in (ai_chat.SYSTEM_PROMPT, ai_chat.MARKDOWN_SYSTEM_PROMPT):
            for text in ("△△", "○○", "제N조에 적혀 있지 않", open_case.OPEN_CASE_FIRST_LINE):
                self.assertNotIn(text, prompt)

    def test_open_case_prompt_only_adds_to_rule_two_and_to_the_first_line_rule(self):
        for name, prompt in (("일반", ai_chat.SYSTEM_PROMPT), ("서식", ai_chat.MARKDOWN_SYSTEM_PROMPT)):
            opened = open_case.open_case_prompt(prompt)
            with self.subTest(name=name):
                self.assertEqual(rule(opened, 2), rule(prompt, 2).rstrip("\n") + open_case.OPEN_CASE_RULES + "\n")
                self.assertEqual(opened.replace(open_case.OPEN_CASE_RULES, "").replace(open_case.OPEN_CASE_FIRST_LINE, ""), prompt)
        self.assertIn(
            "한 문장으로 씁니다. 해당하는지 조문에 적혀 있지 않은 경우에는 첫 줄에 된다거나 안 된다가 아니라 조문에 적힌 조건을 씁니다. 조건·경우",
            rule(open_case.open_case_prompt(ai_chat.MARKDOWN_SYSTEM_PROMPT), 9),
        )
        self.assertEqual(rule(open_case.open_case_prompt(ai_chat.SYSTEM_PROMPT), 9), rule(ai_chat.SYSTEM_PROMPT, 9))

    def test_prompt_without_exactly_one_rule_two_is_refused(self):
        for prompt in ("1. 가상 규칙", "2. 가상 규칙\n2. 가상 규칙"):
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                open_case.open_case_prompt(prompt)

    def test_added_rules_tell_apart_what_the_article_says_and_what_it_leaves_open(self):
        for part in (
            "조문에 적힌 조건으로 답이 나오면 된다거나 안 된다고 분명히 씁니다.",
            "해당한다거나 해당할 수 있다거나 해당하지 않는다고 짐작하지 않습니다", "△△이 해당하는지는 적혀 있지 않다고 합니다",
            "누가 정하는지는 조문에 그 이름이 적혀 있을 때만 씁니다", "끝에 「기타 …」를 두었으면", "△△이 목록에 없다는 까닭으로",
            "다른 규칙을 따른다고만 적었으면", "그 규칙의 내용은 짐작하지 않습니다", "규칙 4의 문장만 씁니다",
        ):
            with self.subTest(part=part):
                self.assertIn(part, open_case.OPEN_CASE_RULES)

    def test_examples_use_blank_places_instead_of_real_words_or_article_numbers(self):
        # 보기에 실제 낱말(이사, 자전거)을 넣었더니 그 낱말이 다른 질문의 답에 새어 나왔다.
        self.assertIsNone(re.search(r"제[0-9]+조", open_case.OPEN_CASE_RULES))
        examples = [text for text in open_case.ANSWER_EXAMPLES if text.startswith("제N조")]
        self.assertGreaterEqual(len(examples), 4)
        for example in examples:
            with self.subTest(example=example):
                self.assertTrue("△△" in example or "○○" in example)
                self.assertIn("적혀 있지 않", example)
                self.assertTrue(example.endswith("니다."))


class OpenCaseTests(unittest.TestCase):
    """예, 아니요로 답할 것을 물었고 찾은 조문에 넓은 조건이 있을 때만 지침과 답 형식 줄에 글을 더한다."""

    def sent(self, result, question, lang, markdown=False):
        system, user = (message["content"] for message in ai_chat.build_messages(result, question, lang=lang, markdown=markdown))
        return system, user

    def test_open_case_gets_the_rules_and_one_more_sentence_on_the_last_line(self):
        for lang in LANGS:
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown):
                    system, user = self.sent(BROAD, QUESTIONS[lang], lang, markdown)
                    prompt = open_case.open_case_prompt(ai_chat.MARKDOWN_SYSTEM_PROMPT if markdown else ai_chat.SYSTEM_PROMPT)
                    self.assertEqual(system, ai_chat.language_prompt(prompt, lang))
                    self.assertEqual(user.split("\n")[-1], ai_chat.answer_format(lang, markdown=markdown) + open_case.OPEN_CASE_FORMATS[lang])
        self.assertEqual(set(open_case.OPEN_CASE_FORMATS), set(LANGS))
        for lang, text in open_case.OPEN_CASE_FORMATS.items():
            with self.subTest(lang=lang):
                self.assertNotIn("\n", text)
                self.assertIsNone(re.search(r"제[0-9]+조", text))

    def test_other_questions_and_closed_articles_get_exactly_the_usual_text(self):
        asks_other = {
            "ko": "가상 달빛열람증은 언제까지 늘릴 수 있나요", "en": "When can I extend the fictional permit?",
            "zh": "虚构的月光阅览证什么时候可以延长？", "hi": "काल्पनिक चाँदनी कार्ड कब बढ़ सकता है?",
        }
        for lang in LANGS:
            for markdown in (False, True):
                prompt = ai_chat.language_prompt(ai_chat.MARKDOWN_SYSTEM_PROMPT if markdown else ai_chat.SYSTEM_PROMPT, lang)
                for name, result, question in (
                    ("다른 것을 물음", BROAD, asks_other[lang]), ("조문이 분명함", RESULT, QUESTIONS[lang]),
                ):
                    with self.subTest(lang=lang, markdown=markdown, name=name):
                        system, user = self.sent(result, question, lang, markdown)
                        self.assertEqual(system, prompt)
                        self.assertEqual(user.split("\n")[-1], ai_chat.answer_format(lang, markdown=markdown))

    def test_guidance_without_articles_never_gets_them(self):
        held = {**BROAD, "answered": False, "citations": []}
        for lang in LANGS:
            with self.subTest(lang=lang):
                system, user = self.sent(held, QUESTIONS[lang], lang)
                self.assertNotIn("△△", system)
                self.assertNotIn(open_case.OPEN_CASE_FORMATS[lang].strip(), user)

    def test_question_is_judged_in_the_language_it_is_written_in(self):
        # 화면이 한국어여도 영어로 물을 수 있다. 질문을 쓴 언어로 본다.
        for lang in LANGS:
            for asked, question in QUESTIONS.items():
                with self.subTest(lang=lang, asked=asked):
                    self.assertIn(open_case.OPEN_CASE_RULES, self.sent(BROAD, question, lang)[0])

    def test_follow_up_is_judged_by_the_question_as_understood(self):
        # 이어 묻는 글은 되는지를 묻는 말이 빠져 있다. 앞 질문과 합쳐 이해한 질문을 본다.
        short, full = "이삿날이면요?", "이삿날이면 가상 달빛열람증을 더 오래 쓸 수 있나요?"
        transport = CallsTransport(sse(delta(content=full)), sse(delta(content=OPEN_ANSWERS["ko"])))

        async def run():
            chat = AiChat(SETTINGS, transport=transport)
            return [event async for event in chat.localized_events(
                short, "fast", lambda query: dict(BROAD), lang="ko", previous=[QUESTIONS["ko"]])]

        events = run_without_sockets(run())
        self.assertFalse(open_case.asks_whether(short))
        self.assertIn(open_case.OPEN_CASE_RULES, transport.calls[-1]["messages"][0]["content"])
        self.assertTrue(transport.calls[-1]["messages"][1]["content"].endswith(open_case.OPEN_CASE_FORMATS["ko"]))
        self.assertEqual(answer_text(events), OPEN_ANSWERS["ko"])

    def test_which_articles_leave_it_open(self):
        broad = (
            "기타 별지기가 필요하다고 보는 경우", "그 밖에 별지기가 정하는 사유", "부득이한 사정이 있으면", "불가피하게 늦은 때", "정당한 이유 없이 늦은 때", "특별한 사유가 있을 때",
            "별지기 모임의 심의를 거쳐", "별지기의 심사를 거쳐", "별지기가 인정하는 경우", "비바람 등의 사유로 쉬는 날", "열람을 이어 가기 곤란한 경우",
            "요금은 ｢가상 요금 규칙｣을 따른다.", "요금은 「가상 요금 규칙」에 따른다.",
        )
        closed = (
            "열람은 세 번을 넘을 수 없다.", "제3조에 따라 별지기가 내준다.", "열람증은 보름날에만 쓴다. 기타 악기는 별지기가 맡는다.", "별빛 논문심사에 합격하여야 한다.",
            "별빛 사정은 다음 각 호의 사항을 심사하여야 한다.", "",
        )
        for want, snippets in ((True, broad), (False, closed)):
            for snippet in snippets:
                with self.subTest(snippet=snippet):
                    self.assertIs(open_case.leaves_open([{"snippet": "가상 조문"}, {"snippet": snippet}]), want)
        self.assertIs(open_case.leaves_open([]), False)
        self.assertIs(ai_chat.is_open_case(QUESTIONS["ko"], []), False)

    def test_question_about_something_the_articles_never_mention(self):
        # 규정에 없는 일인데 「연장」, 「기간」 때문에 조문이 찾아졌다. 전처럼 AI가 스스로 보류하게 둔다.
        found = [{**RESULT["citations"][0], "snippet": "제3조(열람증 연장) 부득이한 사유가 있으면 별지기 모임의 심의를 거쳐 열람증 기간을 연장할 수 있다."}]
        for want, questions in (
            (True, ("이삿날인데 열람증 연장돼?", "이사 때문에 달빛 열람증 기간 연장 신청 가능해?", "별지기가 없어도 돼?")),
            (False, ("이사 때문에 자전거 대여 기간 연장돼?", "더 연장할 수 있어?", "학생도 신청할 수 있어?", "람증도 돼?")),
        ):
            for question in questions:
                with self.subTest(question=question):
                    self.assertTrue(open_case.asks_whether(question))
                    self.assertIs(ai_chat.is_open_case(question, found), want)
        for lang in ("en", "zh", "hi"):
            with self.subTest(lang=lang):
                self.assertTrue(ai_chat.is_open_case(QUESTIONS[lang], found, "열람증 연장 이사"))
                self.assertFalse(ai_chat.is_open_case(QUESTIONS[lang], found, "자전거 대여 연장"))
                self.assertTrue(ai_chat.is_open_case(QUESTIONS[lang], found))  # 검색어를 모르면 전처럼 고른다.
                for words, want in (("열람증 연장", True), ("자전거 연장", False)):
                    system = ai_chat.build_messages({**BROAD, "citations": found, "search_words": words}, QUESTIONS[lang], lang=lang)[0]["content"]
                    self.assertIs(open_case.OPEN_CASE_RULES in system, want)

    def test_a_question_written_without_spaces_is_read_like_the_spaced_one(self):
        # 한 덩어리로 보면 첫 두 글자(「이사」)만 견주게 되어, 휴학을 물은 줄 모르고 지침을 빠뜨렸다.
        found = [{**RESULT["citations"][0], "snippet": "제7조(별빛 휴학) 부득이한 사유가 있으면 별지기 모임의 심의를 거쳐 휴학 기간을 늘릴 수 있다."}]
        for spaced, joined, want in (
            ("이사 때문에 휴학 더 할 수 있어?", "이사때문에휴학더할수있어?", True), ("이사 때문에 휴학 돼?", "이사때문에 휴학돼?", True),
            ("이사 때문에 등록금 환불 돼?", "이사때문에등록금환불돼?", False), ("휴학 2번 할 수 있어?", "휴학2번할수있어?", False),
        ):
            with self.subTest(joined=joined):
                self.assertIs(ai_chat.is_open_case(spaced, found), want)
                self.assertIs(ai_chat.is_open_case(joined, found), want)
                system, user = (message["content"] for message in ai_chat.build_messages({**BROAD, "citations": found}, joined))
                self.assertIs(open_case.OPEN_CASE_RULES in system, want)
                self.assertIn(f"<질문>\n{joined}\n</질문>", user)  # AI에게는 학생이 쓴 그대로 보낸다.

    def test_everyday_wording_is_read_as_the_word_of_the_rule(self):
        # 「쉬는 걸로 처리」에는 「휴학」이라는 글자가 없어서, 휴학을 물은 줄 모르고 지침을 빠뜨렸다.
        found = [{**RESULT["citations"][0], "snippet": "제7조(별빛 휴학) 부득이한 사유가 있으면 별지기 모임의 심의를 거쳐 휴학 기간을 늘릴 수 있다."}]
        self.assertTrue(ai_chat.is_open_case("이사 때문에 이번 학기 그냥 쉬어도 돼?", found))
        self.assertTrue(ai_chat.is_open_case("안녕하세요\n이사 때문에 이번 학기 그냥 쉬어도 돼?", found))  # 줄마다 본다.
        self.assertFalse(ai_chat.is_open_case("이사 때문에 학교 쉬는 시간에 나가도 돼?", found))

    def test_words_found_in_many_articles_count_only_with_a_reason(self):
        # 「수업」은 여러 조문에 나와서, 규정에 없는 일을 물어도 어느 조문이든 찾아진다.
        found = [{"snippet": "제4조(별빛 수업) 부득이한 사유가 있으면 별지기의 허가를 받아 같은 학기의 수업 과목을 바꿀 수 있다."}]
        for message, words, want in (
            ("별지기 자식인데 수업 들어도 돼?", "", True), ("이웃 자식인데 수업 들어도 돼?", "", False), ("같은 과목 또 들어도 돼?", "", False),
            ("예배 때문에 수업 빠져도 돼?", "", True), ("이사하느라 수업 못 갔는데 봐줘?", "", True), ("이사 때문에 자전거 못 빌렸는데 봐줘?", "", False),
            ("Can I join the class?", "수업", False), ("Can I skip a class because of my move?", "수업 결석", True),
            ("可以听课吗？", "수업", False), ("因为搬家可以不去上课吗？", "수업 결석", True),
            ("क्या मैं कक्षा में बैठ सकता हूँ?", "수업", False), ("घर बदलने की वजह से कक्षा छोड़ सकता हूँ?", "수업 결석", True),
        ):
            with self.subTest(message=message):
                lang = ai_chat.question_language(message)
                self.assertTrue(open_case.asks_whether(message, lang))
                self.assertIs(ai_chat.is_open_case(message, found, words), want)


class ComparesANumberTests(unittest.TestCase):
    """숫자를 대고 물은 질문은 조문의 숫자와 견주면 답이 나온다. 이런 질문이 받는 글은 전과 같다."""

    def test_question_with_a_number_to_compare(self):
        for lang, questions in {
            "ko": ("가상 요금을 5번으로 나눠 낼 수 있어?", "네 번 늦으면 제적이야?", "열람증을 세 학기 쓸 수 있어?", "한 번 더 빌려도 돼?", "4명이 신청했는데 열려?", "7학점 들을 수 있어?", "가상 방학이 3분의 2 지났는데 돼?",
                   "보름 지났는데 돼?", "10일 쓸 수 있어?", "열흘까지 돼?", "2주짜리 열람증으로 돼?", "2년 쉴 수 있어?", "평점이 2.5인데 돼?", "성적이 3점대인데 돼?"),
            "en": ("Can I pay in 5 installments?", "Can I extend it twice?", "Can I take 2 years off?", "Can I get 10 days off?", "Is it fine with a 2.5?"),
            "zh": ("可以分5次交吗？", "可以休两年吗？", "妻子生孩子可以请10天假吗？"),
            "hi": ("क्या मैं 5 बार में दे सकता हूँ?", "क्या मैं दो साल रुक सकता हूँ?"),
        }.items():
            for question in questions:
                with self.subTest(question=question):
                    self.assertTrue(open_case.compares_a_number(question, lang))
                    self.assertTrue(open_case.asks_whether(question, lang))
                    self.assertFalse(ai_chat.is_open_case(question, BROAD["citations"]))

    def test_question_without_a_number_to_compare(self):
        for lang, questions in {
            "ko": (
                "3학년인데 열람증 늘릴 수 있어?", "2학기에 더 쓸 수 있어?", "2030년 입학생인데 돼?", "두 번째 신청도 돼?", "3일 쉬었는데 인정돼?", "이틀 못 갔는데 인정돼?",
                # 까닭을 함께 적었다. 그 까닭이 조문에 있는지를 따져야 한다.
                "이사 때문에 두 달 뒤에 신청해도 돼?", "이삿날이라 세 번 늦었는데 돼?", "이사하느라 2주 뒤에 내도 돼?", "비가 와서 두 번 늦었는데 돼?", "비 피해로 한 달 뒤에 내도 돼?", "네 번 늦으면 결석 한 번이야?",
            ),
            "en": ("I am a second year student, can I extend it?", "Can I extend it twice because I am moving?", "I missed three classes, is it excused?", "Can I extend it?"),
            "zh": ("四年级可以延长吗？", "因为搬家可以延长两次吗？", "可以延长吗？"),
            "hi": ("क्या घर बदलने की वजह से दो बार बढ़ सकता है?", "क्या यह बढ़ सकता है?"),
        }.items():
            for question in questions:
                with self.subTest(question=question):
                    self.assertFalse(open_case.compares_a_number(question, lang))
                    self.assertTrue(open_case.asks_whether(question, lang))

    def test_unknown_language_is_read_as_korean(self):
        self.assertTrue(open_case.compares_a_number("5번으로 나눠 낼 수 있어?", "xx"))


class AsksWhetherTests(unittest.TestCase):
    """질문이 예, 아니요로 답하는 것인지 말투로 가린다."""

    def check(self, lang, yes, no):
        for want, questions in ((True, yes), (False, no)):
            for question in questions:
                with self.subTest(question=question):
                    self.assertIs(open_case.asks_whether(question, lang), want)
                    self.assertEqual(ai_chat.question_language(question) if question.strip() else lang, lang)

    def test_korean_endings_that_ask_yes_or_no(self):
        self.check("ko", (
            "이삿날에도 돼", "이삿날에도 되나요?", "이삿날이면 안 될까요?", "이런 것도 되는 거야?", "이런 것도 되는 거야", "연장 가능한가요?", "연장 가능하나요", "연장 가능?",
            "더 쓸 수 있어?", "더 쓸 수 있는 건가요?", "늦어도 괜찮나요?", "늦어도 인정?", "늦어도 인정돼", "열람으로 인정해 주시나요?", "출석으로 처리해 줘?",
            "이사도 사유인가요?", "이사도 사유가 되는가요", "이사한 날도 출석이야?", "이사한 날도 공결인가요ㅠㅠ", "이사하면 면제예요?", "이삿날인데 면제?", "열람증은 무료?",
            "늦게 내도 받아 주시나요?", "더 늘려 주나요?", "안 해 줘?", "인정되지 않을까요?", "출석 맞나요?", "될 것 같아?", "연장 ㄱㄴ?", "쉬는 날 있어?", "그날은 못 봐?",
            "규칙이 다른 거 맞지?", "이거 맞음?", "이사하면 늦어도 되나", "안내 꼭 받아야 해", "안내 꼭 받아야 하나", "네 번 늦으면 F?", "세 번 늦으면 제적?", "별빛 사본은 더 비싸?", "열람증 안 돌려주면 못 내?",
            "이것도 공결이죠?", "네 번 늦으면 제적이죠?", "이거 공결임?", "이사도 인정해 줌?", "늦으면 결석 잡혀?", "이거 맞나", "늘릴 수 있는 방법 없나요", "되살릴 방법 있을까요", "어떻게 안 될까요", "이거 되는지 아세요?",
        ), ())

    def test_korean_question_beside_a_greeting_a_request_or_a_story(self):
        self.check("ko", (
            "연장될지 궁금해요", "연장되는지 알려 주세요", "연장이 되는지 문의드립니다", "연장 가능 여부 문의", "연장 가능한지 답변 부탁드려요", "무료인지 궁금해서요", "연장되는 건지 모르겠어요",
            "연장 되나요? 감사합니다.", "연장 되나요 3학년입니다", "뭐 하나만 여쭤볼게요. 연장 되나요?", "안녕하세요 연장하려고 하는데 될까요 감사합니다", "연장할 수 있을까 해서 글 남깁니다",
            "얼마 전에 이사해서 늦었는데 돼?", "며칠 이사하느라 못 갔는데 봐 줘?", "며칠 늦게 내도 돼?", "뭔가 증빙이 있으면 돼?", "얼마 전에 이사했어요. 연장 되나요?", "연장 되나요? 되면 서류는 뭐 내요?",
            "누구나 쓸 수 있어?", "누가 대신 받아 줘도 되나요?", "언제든 쓸 수 있나요?", "어떤 이유로든 연장돼?", "연장하고 싶습니다", "이사하느라 연장하려는데요", "열람증 다시 쓰고 싶어요",
        ), ())

    def test_korean_questions_about_something_else(self):
        self.check("ko", (), (
            "언제 돼?", "몇 번까지 돼?", "얼마까지 받을 수 있어?", "최대 며칠까지 쓸 수 있나요?", "어떻게 하면 돼?", "어케 해?", "누가 정하면 돼?", "뭘 내야 돼?", "뭐가 필요해?", "별자리가 뭔가요?", "별지기가 못 오면 누가 대신해?", "어떠한 서류가 필요한가요?",
            "연장 사유", "연장 사유?", "연장 횟수?", "연장 요건?", "연장 서류?", "연장 절차?", "연장 가능 횟수?", "열람증 종류는?", "출석 일수", "학점인정", "학점인정은?", "연장?", "편입생은요?",
            "연장 조건을 알고 싶어요", "연장 절차를 문의하고 싶습니다", "연장 절차에 대해 여쭤봐도 될까요?", "규칙 정리해 줘", "규칙 알려 줄 수 있어?", "규칙 안내 부탁드려도 될까요?", "별지기 추천해줘",
            "안녕하세요? 연장 서류 알려 주세요.", "질문 하나 해도 될까요? 연장 서류가 궁금합니다.", "연장하고 싶어요. 필요한 서류 알려 주세요.", "다음 달에 이사 가요. 연장 절차 알려 주세요.",
            "연장 신청은 언제죠?", "몇 번이죠?", "연장 신청 언제임?", "어디서 함?", "연장하는 방법은?", "연장 자격 알 수 있을까요?", "별지기 전화번호 아세요?",
            "이사했어요.", "고마워", "", "   ",
        ))

    def test_english(self):
        self.check("en", (
            "Can I extend it when my friend moves in?", "Is it free?", "Are movers excused?", "Possible to extend it?", "is moving excused", "Must I submit a form?", "Moving counts as a reason?",
            "Hi, does moving count as a reason?", "When I move, is my absence excused?", "What if I move, can I extend it?", "My brother moved, will I be excused?", "Is there a way to extend it?",
            "I want to know if I can extend it.", "Please tell me whether moving counts.", "Can it be extended? Thanks!", "Are there exceptions for new members?",
        ), (
            "When can I extend it?", "By when can I apply?", "Under what conditions can I extend it?", "If I move, how can I extend it?", "Can you explain the rules?", "Can you tell me the rules?", "May I know the rules?",
            "Could you tell me what is the limit?", "Do you know when is the deadline?", "Tell me the papers I need if I move.", "I am a new member. Please tell me the rules.", "Hello! What is the limit?", "Hello", "moving rules?", "Is there a moon garden?",
        ))

    def test_chinese(self):
        self.check("zh", (
            "搬家可以延长吗？", "搬家可以延长嘛", "能不能延长？", "能否延长？", "搬家可以延长？", "搬家是不是可以延长？", "请假需不需要证明？", "我搬家几天没去，算请假吗？", "没有什么特别的理由也可以延长吗？",
        ), (
            "什么时候可以延长吗？", "可以延长几次？", "怎么延长？", "能告诉我延长的条件吗？", "可以介绍一下规则吗？", "可以延长的期限？", "延长的条件",
        ))

    def test_hindi(self):
        self.check("hi", (
            "क्या मैं इसे बढ़ा सकता हूँ?", "यह मान्य है?", "क्या मुझे किसी और का कार्ड मिल सकता है?", "घर बदलने पर कार्ड बढ़ जाएगा?", "कार्ड बढ़ सकता है", "क्या शुल्क किस्तों में दे सकते हैं?",
        ), (
            "कब बढ़ सकता है?", "कार्ड के लिए क्या-क्या ज़रूरी है?", "कार्ड के लिए क्या दस्तावेज़ चाहिए?", "देर होने पर क्या होगा?", "क्या आप मुझे नियम बता सकते हैं?", "नियम क्या है?", "कार्ड के नियम", "दोनों कार्डों में क्या अंतर है?",
        ))

    def test_unknown_language_is_read_as_korean(self):
        self.assertTrue(open_case.asks_whether("이삿날에도 돼?", "xx"))


class OpenAnswerTests(unittest.TestCase):
    def check_kept(self, answer, lang):
        """답이 전송 중에도 끝에서도 바뀌지 않고, 답한 것으로 끝나는지 본다."""

        for markdown in (False, True):
            with self.subTest(lang=lang, markdown=markdown, answer=answer):
                events, body = both(answer, lang, markdown=markdown)
                self.assertEqual(answer_text(events), answer)
                self.assertFalse(any(name == "answer" and data["replace"] for name, data in events))
                self.assertNotIn("answered", events[-1][1])
                self.assertEqual(body["answer"], answer)
                self.assertIs(body["answered"], True)
                self.assertEqual(body["citations"], BROAD["citations"])

    def test_answer_that_states_the_condition_and_what_is_not_written_reaches_the_screen_as_it_is(self):
        for lang, answer in OPEN_ANSWERS.items():
            self.check_kept(answer, lang)

    def test_answer_that_also_tells_what_the_article_says_stays(self):
        for lang, answers in WITH_CONTENT.items():
            for answer in answers:
                self.check_kept(answer, lang)

    def test_answer_with_nothing_but_not_written_is_held_without_articles(self):
        for lang, answers in NOTHING.items():
            for answer in answers:
                for markdown in (False, True):
                    with self.subTest(lang=lang, markdown=markdown, answer=answer):
                        events, body = both(answer, lang, markdown=markdown)
                        self.assertEqual(events[-2], ("answer", {"text": refusal_text(lang), "replace": True}))
                        self.assertIs(events[-1][1]["answered"], False)
                        self.assertNotIn("guided", events[-1][1])
                        self.assertEqual(body["answer"], refusal_text(lang))
                        self.assertIs(body["answered"], False)
                        self.assertEqual(body["citations"], [])

    def test_no_such_limit_is_an_answer_when_a_limit_was_asked_about(self):
        # 「제한 있어?」에는 「제한은 적혀 있지 않습니다」가 곧 답이다. 보류로 바꾸지 않는다.
        question, answer = "가상 달빛열람증 횟수 제한 있어?", "달빛열람증의 횟수 제한은 제3조에 적혀 있지 않습니다."
        self.assertTrue(ai_chat.is_open_case(question, BROAD["citations"]))
        self.assertTrue(says_nothing(answer))

        async def run():
            chat = AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=answer))]))
            return [event async for event in chat.events(BROAD, question, "fast")]

        events = run_without_sockets(run())
        self.assertEqual(answer_text(events), answer)
        self.assertNotIn("answered", events[-1][1])
        for asked in ("상담 꼭 받아야 해?", "Is there a minimum grade?", "Do I have to meet the keeper?", "有次数限制吗？", "क्या कोई सीमा है?"):
            with self.subTest(asked=asked):
                self.assertTrue(open_case.asks_for_a_limit(asked))
        for asked in QUESTIONS.values():
            with self.subTest(asked=asked):
                self.assertFalse(open_case.asks_for_a_limit(asked))

    def test_the_same_answer_to_other_questions_is_left_as_before(self):
        # 지침을 더 보내지 않은 질문의 답은 판정도 전과 같다.
        for lang, answers in NOTHING.items():
            with self.subTest(lang=lang):
                events, body = both(answers[0], lang, result=RESULT)
                self.assertEqual(answer_text(events), answers[0])
                self.assertIs(body["answered"], True)
                self.assertEqual(body["citations"], RESULT["citations"])


class TaughtSentenceTests(unittest.TestCase):
    """지침을 옮겨 적은 문장은 답에서 지우지만, 답의 예로 준 문장은 지우지 않는다."""

    KEPT = {
        "ko": (
            "제3조에 따르면 이삿날은 목록에 적혀 있지 않지만, 별지기가 부득이하다고 인정하면 처리됩니다. 인정하는지는 총장이 정합니다.",
            "제3조에 따르면 정당한 사유가 있으면 다시 신청할 수 있습니다. 정당한 사유가 없으면 다시 신청하지 못합니다.",
        ),
        "zh": ("根据第3条（제3조），由管理员委员会审议后可以延长。条文没有写明所问的情况是否符合条件。",),
        "hi": ("अनुच्छेद 3 (제3조) के अनुसार समिति तय करती है। अनुच्छेदों में नहीं लिखा कि पूछा गया मामला मान्य है या नहीं।",),
    }

    def test_example_sentences_stay_in_the_answer(self):
        sent = open_case.OPEN_CASE_RULES + "\n" + "\n".join(open_case.OPEN_CASE_FORMATS.values())
        for example in open_case.ANSWER_EXAMPLES:
            with self.subTest(example=example):
                self.assertIn(example, sent)  # 지침의 글을 고치면 이 목록도 함께 고쳐야 한다.
        for lang, answers in self.KEPT.items():
            for answer in answers:
                with self.subTest(lang=lang, answer=answer):
                    events, body = both(answer, lang)
                    self.assertEqual(answer_text(events), answer)
                    self.assertEqual(body["answer"], answer)

    def test_the_added_instructions_never_show_up_in_the_answer(self):
        # 모델이 받은 글의 끝줄이나 규칙을 답 뒤에 되풀이해도 화면에는 답만 남는다.
        for lang in LANGS:
            for copied in (open_case.OPEN_CASE_FORMATS[lang].strip(), "조문의 조건을 쓴 뒤 △△이 해당하는지는 적혀 있지 않다고 합니다."):
                with self.subTest(lang=lang, copied=copied):
                    events, body = both(OPEN_ANSWERS[lang] + " " + copied, lang)
                    self.assertEqual(answer_text(events), OPEN_ANSWERS[lang])
                    self.assertEqual(body["answer"], OPEN_ANSWERS[lang])


class BlankArticleTests(unittest.TestCase):
    """지침의 예에 쓴 자리표시 조 번호(제N조)가 화면에 나가지 않는다."""

    CASES = {
        "ko": (
            ("제3조에 따르면 별지기 모임이 심의합니다. 이삿날이 그 사유인지는 제N조에 적혀 있지 않고, 별지기 모임이 정합니다.",
             "제3조에 따르면 별지기 모임이 심의합니다. 이삿날이 그 사유인지는 해당 조에 적혀 있지 않고, 별지기 모임이 정합니다."),
            ("제3조에 따르면 별지기 모임이 정합니다. 이삿날은 제 N조에 적혀 있지 않습니다.", "제3조에 따르면 별지기 모임이 정합니다. 이삿날은 해당 조에 적혀 있지 않습니다."),
            ("제3조에 따르면 별지기 모임이 정합니다. 이삿날은 제 N 조에 적혀 있지 않습니다.", "제3조에 따르면 별지기 모임이 정합니다. 이삿날은 해당 조에 적혀 있지 않습니다."),
            ("제3조에 따르면 별지기 모임이 정합니다. 이삿날은 제**N**조에 적혀 있지 않습니다.", "제3조에 따르면 별지기 모임이 정합니다. 이삿날은 해당 조에 적혀 있지 않습니다."),
            ("제3조에 따르면 별지기 모임이 정합니다. △△이 해당하는지는 제3조에 적혀 있지 않고, ○○위원회가 정합니다.",
             "제3조에 따르면 별지기 모임이 정합니다. 그 사정이 해당하는지는 제3조에 적혀 있지 않고, 해당 위원회가 정합니다."),
        ),
        "en": (
            ("According to Article 3 (제3조), the keepers review it. Article N does not specify whether moving qualifies, and Article N (제N조) leaves it open.",
             "According to Article 3 (제3조), the keepers review it. That article does not specify whether moving qualifies, and that article leaves it open."),
            ("According to Article 3 (제3조), the keepers review it. Moving is not in Article N, so they decide.", "According to Article 3 (제3조), the keepers review it. Moving is not in that article, so they decide."),
            ("According to Article 3 (제3조), the keepers review it. It is not written in article N.", "According to Article 3 (제3조), the keepers review it. It is not written in that article."),
            ("According to Article 3 (제3조), the keepers review it. **Article N** does not say more.", "According to Article 3 (제3조), the keepers review it. **That article** does not say more."),
            ("According to Article 3 (제N조), the keepers review it.", "According to Article 3, the keepers review it."),
            ("According to Article 3 (제3조), the keepers review it. Article N’s list says no more.", "According to Article 3 (제3조), the keepers review it. That article’s list says no more."),
            ("According to Article 3 (제3조), the keepers review it. Article N（제N조） says no more.", "According to Article 3 (제3조), the keepers review it. That article says no more."),
            ("According to Article 3 (제3조), the keepers review it. Article **N** says no more.", "According to Article 3 (제3조), the keepers review it. That article says no more."),
            ("According to Article 3 (제3조), the keepers review it. See \"ARTICLE N\".", "According to Article 3 (제3조), the keepers review it. See \"that article\"."),
        ),
        "zh": (
            ("根据第3条（제3조），由管理员委员会审议。第N条没有写明搬家是否符合。", "根据第3条（제3조），由管理员委员会审议。该条没有写明搬家是否符合。"),
            ("根据第3条（제3조），由管理员委员会审议。第 N 条（제N조）没有写明搬家是否符合。", "根据第3条（제3조），由管理员委员会审议。该条没有写明搬家是否符合。"),
            ("根据第3条（제3조），由管理员委员会审议。第3条（제 N조）没有写明搬家是否符合。", "根据第3条（제3조），由管理员委员会审议。第3条没有写明搬家是否符合。"),
            ("根据第3条（제3조），由管理员委员会审议。第**N**条没有写明搬家是否符合。", "根据第3条（제3조），由管理员委员会审议。该条没有写明搬家是否符合。"),
        ),
        "hi": (
            ("अनुच्छेद 3 (제3조) के अनुसार समिति तय करती है। अनुच्छेद N में यह नहीं लिखा है कि घर बदलना मान्य है।",
             "अनुच्छेद 3 (제3조) के अनुसार समिति तय करती है। उस अनुच्छेद में यह नहीं लिखा है कि घर बदलना मान्य है।"),
            ("अनुच्छेद 3 (제3조) के अनुसार समिति तय करती है। धारा N (제N조) में यह नहीं लिखा है।", "अनुच्छेद 3 (제3조) के अनुसार समिति तय करती है। उस अनुच्छेद में यह नहीं लिखा है।"),
        ),
    }

    def test_blank_number_becomes_that_article_and_never_shows_up_while_streaming(self):
        for lang, cases in self.CASES.items():
            for raw, clean in cases:
                for markdown in (False, True):
                    for size in (1, 7, 400):
                        with self.subTest(lang=lang, markdown=markdown, size=size, raw=raw):
                            if "**" in raw and not markdown:
                                continue  # 서식 없는 답은 굵은 글씨 표시를 따로 지운다.
                            events, body = both(raw, lang, markdown=markdown, size=size)
                            self.assertEqual(answer_text(events), clean)
                            self.assertFalse(any(name == "answer" and data["replace"] for name, data in events))
                            self.assertEqual(body["answer"], clean)
                            self.assertIs(body["answered"], True)

    def test_ordinary_words_that_start_alike_are_shown_at_once(self):
        shown = ai_chat.ShownText("en", blanks=True)
        self.assertEqual(shown.feed("Article 3 is an article not about fees. "), "Article 3 is an article not about fees.")
        shown = ai_chat.ShownText("en", blanks=True)
        self.assertEqual(shown.feed("The articles note that the keepers decide. "), "The articles note that the keepers decide.")
        for text in ("제3조, 제Nn조, Article Name", "Article Nine is not here.", "제3조의 **달빛** 열람증"):
            with self.subTest(text=text):
                self.assertEqual(ai_chat.fill_blank_article(text), text)

    def test_answers_to_other_questions_keep_such_marks(self):
        # 지침을 더 보내지 않은 질문의 답에 든 ○○은 자리표시가 아니다. 붙들지도 바꾸지도 않는다.
        answer = "제3조에 따르면 신청서에는 「○○ 모임」처럼 이름을 적습니다. △△ 표시는 그대로 둡니다."
        for size in (1, 7):
            with self.subTest(size=size):
                events, body = both(answer, size=size, result=RESULT)
                self.assertEqual(answer_text(events), answer)
                self.assertEqual(body["answer"], answer)
                self.assertIn("○○ 모임", "".join(data["text"] for name, data in events[:-2] if name == "answer"))  # 끝까지 붙들지 않는다.
        self.assertEqual(ai_chat.ShownText().feed("○○ 모임"), "○○ 모임")
        self.assertEqual(ai_chat.ShownText(blanks=True).feed("○○ 모임"), "")


class SaysNothingTests(unittest.TestCase):
    def test_list_items_are_judged_like_sentences(self):
        self.assertTrue(says_nothing("- 전화번호는 **제3조**에 적혀 있지 않습니다.\n- 주소는 나와 있지 않습니다."))
        self.assertFalse(says_nothing("- 전화번호는 제3조에 적혀 있지 않습니다.\n- 달빛열람증은 별지기가 내줍니다."))
        self.assertFalse(says_nothing("전화번호는 제3조에 적혀 있지 않습니다.\n\n- 별지기는 보름날에 나옵니다."))

    def test_empty_text_and_ordinary_refusing_words_are_not_nothing(self):
        for text in ("", " \n", "달빛열람증은 빌려줄 수 없습니다.", "제3조에 따르면 방학에는 쓸 수 없습니다.", "가상 도서관에는 정해진 요일이 있습니다."):
            with self.subTest(text=text):
                self.assertFalse(says_nothing(text))

    def test_unknown_language_is_judged_like_korean(self):
        self.assertTrue(says_nothing(NOTHING["ko"][0], "xx"))


if __name__ == "__main__":
    unittest.main()

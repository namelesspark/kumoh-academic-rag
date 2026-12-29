"""「누구부터 적용되는지」 쪽지(`app/services/applies_to.py`)를 네트워크 없이 확인한다.

쪽지가 붙는 규칙은 지어낸 규정과 지어낸 쪽지로 본다. 실제 목록(`SCOPES`)은 규정 글 없이 확인할 수 있는 것만 본다.
네 언어의 숫자가 같은지, 질문을 알맞게 고르는지, 쪽지 글에 화면에 나가면 어색한 말이 없는지다.
"""

import re
import unittest
from dataclasses import replace
from datetime import date
from unittest import mock

from api.regulation_app import create_regulations_app
from api.tests.asgi_harness import call_app
from api.tests.test_ai_chat import SETTINGS, FakeTransport, delta, sse
from api.tests.test_chat_stream import CHAT, joined_answer, stream

from app.services import ai_chat, applies_to
from app.services.ai_chat import AiChat
from app.services.applies_to import (
    EXCEPTION_INSTRUCTION, INSTRUCTION, LIST_INSTRUCTION, SCOPES, SOURCE_WORDS, AiNotes, Rewrite, Scope, admission_years, ai_notes, card_notes,
    out_of_date,
)


BADGE = "제3조(별지기 자격) ① 별지기는 다음 각 호를 채워야 한다.\n1. 별빛 훈련 7회\n2. 구름 시험 합격\n3. 혜성 봉사 3시간"
REVIEW = "제4조(별지기 심사) 심사에서는 별빛 훈련과 구름 시험을 본다."
RULES = {
    "source": f"가상 별빛 학사운영 규정\n\n{BADGE}\n{REVIEW}\n",
    "document_title": "가상 별빛 학사운영 규정",
    "effective_date": date(2099, 4, 5),
    "source_url": "https://example.invalid/regulations/starlight",
}
# 조 번호와 내용이 같아도 다른 문서면 쪽지를 붙이지 않는다.
OTHER = {**RULES, "document_title": "가상 별빛 학칙"}
_NAMES = r"훈련|시험|봉사"
TRAINING = Scope(
    places=(("제3조", ("별빛 훈련", "7회")), ("제4조", ("별빛 훈련",))),
    names=r"훈련", others=_NAMES, whole=r"별지기", listing=r"자격전부",
    since=2098, earlier=Rewrite(r"7회", "2회", "{years}학년도 입학자는 2회입니다."),
    transfer=Rewrite(r"7회", "4회", "편입생의 별빛 훈련 4회는 2098학년도 신입생부터 적용됩니다."),
    ko="별빛 훈련 7회(편입생 4회)는 2098학년도 신입생부터 적용됩니다. 그 전에 입학한 학생은 2회입니다(먼저 했으면 1회).",
    en="The 7 starlight trainings apply to new students from 2098.",
    zh="星光训练7次自2098学年新生起适用。", hi="7 तारा प्रशिक्षण 2098 के नए छात्रों से लागू हैं।",
)
# AI에는 괄호 속 말을 빼고 적는다.
AI_NOTE = f"{SOURCE_WORDS} 별빛 훈련 7회는 2098학년도 신입생부터 적용됩니다. 그 전에 입학한 학생은 2회입니다."
NOTED_BADGE = BADGE.replace("훈련 7회", f"훈련 7회 {AI_NOTE}")
# 질문한 학생이 새 기준을 따르면 첫 문장만 적는다.
NEW_NOTE = f"{SOURCE_WORDS} 별빛 훈련 7회는 2098학년도 신입생부터 적용됩니다."
NEW_BADGE = BADGE.replace("훈련 7회", f"훈련 7회 {NEW_NOTE}")
# 질문에 2097년에 입학했다고 적혀 있으면 그 줄을 그해의 기준으로 고쳐 적는다.
COHORT_NOTE = f"{SOURCE_WORDS} 2097학년도 입학자는 2회입니다."
COHORT_BADGE = BADGE.replace("훈련 7회", f"훈련 2회 {COHORT_NOTE}")
TRANSFER_BADGE = BADGE.replace("훈련 7회", f"훈련 4회 {SOURCE_WORDS} {TRAINING.transfer.note}")
SERVICE = Scope(
    places=(("제3조", ("혜성 봉사", "3시간")),), names=r"봉사", others=_NAMES, until=2097,
    ko="2097학년도까지 입학한 학생은 혜성 봉사를 마친 것으로 봅니다.", en="Students admitted by 2097 are treated as done.",
    zh="2097学年及以前入学者视为已完成。", hi="2097 तक प्रवेश लेने वालों का यह पूरा माना जाता है।",
)


# 입학 연도로 나뉘는 기준을 하나 더 둔다. 줄을 통째로 바꾼다.
WATCH = replace(
    TRAINING, names=r"봉사", places=SERVICE.places, transfer=None, ko="혜성 봉사 3시간은 2099학년도 신입생부터 적용됩니다.",
    since=2099, earlier=Rewrite(r".+", "‘혜성 봉사’는", "{years}학년도 입학자에게는 적용되지 않습니다."),
)
WATCH_LINE = f"3. ‘혜성 봉사’는 {SOURCE_WORDS} {{}}학년도 입학자에게는 적용되지 않습니다."


def citation(snippet=BADGE, path="제3조(별지기 자격)", document=RULES["document_title"], **more):
    return {"article_path": path, "document": document, "effective_date": date(2099, 4, 5), "snippet": snippet, "source_url": None, **more}


def numbers(text):
    return re.findall(r"\d+(?:,\d{3})*", text)


def result_of(*citations):
    return {"answered": True, "citations": list(citations)}


class FictionalScopes(unittest.TestCase):
    """실제 목록 대신 지어낸 쪽지 두 개를 끼운다."""

    def setUp(self):
        patch = mock.patch.object(applies_to, "SCOPES", (TRAINING, SERVICE))
        patch.start()
        self.addCleanup(patch.stop)


class CardNoteTests(FictionalScopes):
    def notes(self, *, source=RULES["source"], question="", lang="ko", **more):
        return card_notes(citation(**more), source, question, lang)

    def test_note_follows_the_article_the_document_and_the_words_of_the_line(self):
        self.assertEqual(self.notes(), [TRAINING.ko])
        self.assertEqual(self.notes(document="가상 별빛 학칙"), [])
        self.assertEqual(self.notes(path="제30조(별지기 자격)"), [])
        self.assertEqual(self.notes(path="제3조의2(별지기 자격)"), [])
        # 말이 조각 안에 모두 있어도 한 줄에 함께 있지 않으면 다른 기준의 숫자다.
        self.assertEqual(self.notes(snippet="제3조(별지기 자격)\n1. 별빛 훈련 5회\n2. 구름 시험 7회"), [])
        # 띄어쓰기만 다른 글에는 붙는다.
        self.assertEqual(self.notes(snippet="제3조(별지기 자격)\n1. 별빛훈련 7 회"), [TRAINING.ko])

    def test_note_disappears_when_the_regulation_changes_the_number(self):
        changed = RULES["source"].replace("훈련 7회", "훈련 9회")
        self.assertEqual(self.notes(source=changed, snippet=BADGE.replace("훈련 7회", "훈련 9회")), [])
        # 숫자가 적히지 않은 제4조에도 옛 숫자를 말하는 쪽지가 남지 않는다.
        review = {"snippet": REVIEW, "path": "제4조(별지기 심사)"}
        self.assertEqual(self.notes(**review), [TRAINING.ko])
        self.assertEqual(self.notes(source=changed, **review), [])

    def test_rare_note_needs_a_question_that_names_it(self):
        self.assertEqual(self.notes(question="별지기 자격이 뭐야?"), [TRAINING.ko])
        self.assertEqual(self.notes(question="별빛 훈련이랑 혜성 봉사 꼭 해야 해?"), [TRAINING.ko, SERVICE.ko])

    def test_asked_note_comes_first(self):
        self.assertEqual(self.notes(question="혜성 봉사 꼭 해야 해?"), [SERVICE.ko, TRAINING.ko])

    def test_notes_come_in_the_language_of_the_screen(self):
        for lang, text in (("ko", TRAINING.ko), ("en", TRAINING.en), ("zh", TRAINING.zh), ("hi", TRAINING.hi)):
            with self.subTest(lang=lang):
                self.assertEqual(self.notes(lang=lang), [text])


class AiTextTests(FictionalScopes):
    """AI에 보내는 글. 물은 기준의 줄 끝에만 쪽지를 적는다."""

    def noted(self, question, *citations):
        return ai_notes(citations or (citation(applies_to=[TRAINING.ko]),), question, question)

    def test_note_is_written_at_the_end_of_the_asked_line_only(self):
        for question in ("별빛 훈련 몇 번 해야 해?", "별지기가 되려면 뭐 해야 돼?", "훈련이랑 시험 다 해야 돼?"):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question), AiNotes([NOTED_BADGE], instruction=INSTRUCTION))

    def test_question_about_another_criterion_leaves_the_article_untouched(self):
        for question in ("구름 시험은 어떻게 봐?", "혜성 봉사 몇 시간이야?", "도서관 언제 열어?"):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question), AiNotes([BADGE]))

    def test_citation_without_a_note_on_the_card_gets_none_in_the_ai_text(self):
        self.assertEqual(self.noted("별빛 훈련 몇 번 해야 해?", citation()), AiNotes([BADGE]))

    def test_same_note_is_written_once_at_the_article_that_holds_the_number(self):
        review = citation(REVIEW, "제4조(별지기 심사)", applies_to=[TRAINING.ko])
        badge = citation(applies_to=[TRAINING.ko])
        for order in ((review, badge), (badge, review)):
            snippets = self.noted("별빛 훈련 몇 번 해야 해?", *order).snippets
            self.assertEqual([AI_NOTE in snippet for snippet in snippets], [item is badge for item in order])
        self.assertEqual(self.noted("별빛 훈련 몇 번 해야 해?", review).snippets, [f"{REVIEW} {AI_NOTE}"])

    def test_amendment_dates_leave_the_ai_text_only_when_a_note_is_written(self):
        # 모델이 「<신설 2098. 1. 2.>」를 누구부터인지로 읽어, 쪽지가 없는 기준에도 「2098학년도부터」를 지어 붙였다.
        dates = ("<신설 2098. 1. 2.>", " <개정 2097.5.6.,\n2098.1.2.>", "<2096.7.8.>", " <단서신설 2095.3.4., 개정 2096.7.8.>")
        dated = BADGE.replace("7회", "7회" + dates[0]).replace("합격", "합격" + dates[1]) + dates[2]
        cards = (citation(dated, applies_to=[TRAINING.ko]), citation("제5조(관측소) <별표 1>의 관측소를 쓴다." + dates[3], "제5조(관측소)"))
        # 날짜가 없는 꺾쇠(<별표 1>)는 남긴다.
        self.assertEqual(self.noted("별빛 훈련 몇 번 해야 해?", *cards).snippets, [NOTED_BADGE, "제5조(관측소) <별표 1>의 관측소를 쓴다."])
        self.assertEqual(self.noted("구름 시험은 어떻게 봐?", *cards).snippets, [card["snippet"] for card in cards])
        # 언제 바뀌었는지 물으면 날짜가 답이다.
        for question in ("별빛 훈련은 언제 신설됐어?", "별지기 자격이 언제 바뀌었어?"):
            with self.subTest(question=question):
                snippet = self.noted(question, *cards).snippets[0]
                self.assertIn(AI_NOTE, snippet)
                self.assertIn(dates[0], snippet)

    def test_line_is_rewritten_for_the_admission_year_in_the_question(self):
        # 쪽지만 보내면 모델이 「24학번」과 「2025학년도 입학자부터」를 견주지 못하고 조문의 숫자로 답했다.
        for question, years in (
            ("2097년에 입학했는데 별빛 훈련 몇 번 해야 해?", "2097"), ("2096학번이랑 2097학번 별빛 훈련 몇 번 해야 해?", "2096·2097"),
        ):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question), AiNotes([COHORT_BADGE.replace("2097", years)], INSTRUCTION))
        for question in (
            "2096년 입학이랑 2098년 입학이랑 별빛 훈련이 달라?",  # 새 기준을 따르는 해와 따르지 않는 해
            "신입생인데 별빛 훈련 2097학번이랑 똑같아?",  # 견줄 상대의 학번
            "2097학번 유학생인데 별빛 훈련 몇 번 해야 해?",  # 기준이 따로 있을 수 있는 학생
        ):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question), AiNotes([NOTED_BADGE], instruction=INSTRUCTION))
        # 그 학생들에게만 정한 기준이면 입학 연도로 말할 수 있다.
        with mock.patch.object(applies_to, "SCOPES", (replace(TRAINING, only_if="유학생"),)):
            self.assertEqual(self.noted("2097학번 유학생인데 별빛 훈련 몇 번 해야 해?").snippets, [COHORT_BADGE])

    def test_rewritten_line_stays_in_a_comparison_when_it_also_tells_the_new_rule(self):
        # 모든 줄에 쪽지만 적으니 「25학번이랑 26학번 졸업요건 차이」에 25학번도 지도교수 상담을 받아야 한다고 답했다.
        both = "{years}학년도 입학자는 2회입니다. 2098학년도 신입생부터 7회입니다."
        with mock.patch.object(applies_to, "SCOPES", (replace(TRAINING, earlier=Rewrite(r"7회", "2회", both)),)):
            for question, years in (
                ("신입생인데 별빛 훈련 2097학번이랑 똑같아?", "2097"), ("2097학번이랑 2098학번 별빛 훈련 차이 알려줘", "2097"),
                ("2096, 2097, 2099학번 별빛 훈련 몇 회야?", "2096·2097"),
            ):
                with self.subTest(question=question):
                    line = BADGE.replace("훈련 7회", f"훈련 2회 {SOURCE_WORDS} {both.format(years=years)}")
                    self.assertEqual(self.noted(question), AiNotes([line], INSTRUCTION))

    def test_student_under_the_new_rule_is_not_told_the_rule_for_earlier_students(self):
        # 앞선 학생의 기준까지 적으면 모델이 25학번의 답에도 「남아 있던 학기마다 125점」을 끼워 넣었다.
        for question in (
            "2098년에 입학했는데 별빛 훈련 몇 번 해야 해?", "2099학번 별지기 자격 전부 알려줘", "신입생인데 별빛 훈련 2098학번이랑 똑같아?",
            "2098학번이랑 2099학번 별빛 훈련이 달라?",
        ):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question), AiNotes([NEW_BADGE], instruction=INSTRUCTION))

    def test_transfer_student_is_told_only_the_number_for_transfer_students(self):
        # 1,000점과 500점을 함께 보내니 모델이 편입생에게 1,000점이라고 답하기도 했다. 편입생의 학번은 편입한 해가 아닐 수 있어 보지 않는다.
        for question in ("편입생인데 별빛 훈련 몇 번 해야 해?", "2097학번 편입생인데 별빛 훈련 몇 번 해야 해?"):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question), AiNotes([TRANSFER_BADGE], instruction=INSTRUCTION))
        # 편입생이라는 말은 받은 질문에만, 또는 한국어 검색어에만 있기도 하다.
        for words, message in (
            ("별빛 훈련 횟수", "I am a transfer student. How many star trainings?"),
            ("별빛 훈련 횟수", "我是编入生，要参加几次星光训练？"),
            ("별빛 훈련 횟수", "我是插班生，要参加几次星光训练？"),
            ("별빛 훈련 횟수", "मैं ट्रांसफर छात्र हूँ, कितने तारा प्रशिक्षण?"),
            ("편입생 별빛 훈련 횟수", "I came from another college. How many star trainings?"),
        ):
            with self.subTest(words=words, message=message):
                self.assertEqual(ai_notes([citation(applies_to=[TRAINING.ko])], words, message).snippets, [TRANSFER_BADGE])
        # 편입생의 숫자가 따로 없는 기준에는, 학번을 말했어도 쪽지를 그대로 적는다.
        with mock.patch.object(applies_to, "SCOPES", (replace(TRAINING, transfer=None),)):
            for question in ("편입생인데 별빛 훈련 몇 번 해야 해?", "2097학번 편입생인데 별빛 훈련 몇 번 해야 해?"):
                with self.subTest(question=question):
                    self.assertEqual(self.noted(question).snippets, [NOTED_BADGE])
        # 유학생에게만 정한 기준은 편입한 유학생에게도 입학한 해로 나뉜다.
        with mock.patch.object(applies_to, "SCOPES", (replace(TRAINING, transfer=None, only_if="유학생"),)):
            noted = self.noted("2097학번으로 편입한 유학생인데 별빛 훈련 몇 번 해야 해?")
            self.assertEqual(noted, AiNotes([COHORT_BADGE], instruction=INSTRUCTION))

    def test_note_about_students_of_another_time_is_not_sent(self):
        # 2019학년도까지의 학생을 말하는 쪽지를 보내니, 모델이 23학번의 답에 「2023학년도까지 입학한 학생은」이라고 해를 바꾸어 적었다.
        card = citation(applies_to=[SERVICE.ko])
        for question in ("혜성 봉사 몇 시간이야?", "2097학번인데 혜성 봉사 몇 시간이야?", "2097학번이랑 2099학번 혜성 봉사 몇 시간이야?"):
            with self.subTest(question=question):
                self.assertIn(f"혜성 봉사 3시간 {SOURCE_WORDS} {SERVICE.ko}", self.noted(question, card).snippets[0])
        self.assertEqual(self.noted("2098학번인데 혜성 봉사 몇 시간이야?", card), AiNotes([BADGE]))

    def test_note_that_does_not_depend_on_the_year_is_sent_whole(self):
        # 신청한 학기로 나뉘는 복수전공처럼 입학 연도로 나뉘지 않는 기준이다. 입학 연도를 말했어도 두 문장을 모두 적고, 다른 줄은 고치지 않는다.
        service = replace(SERVICE, until=0, ko="혜성 봉사 3시간은 2099년에 신청하는 학생부터 적용됩니다. 그 전에 신청한 학생은 2시간입니다.")
        card = citation(applies_to=[service.ko, TRAINING.ko])
        expected = AiNotes([BADGE.replace("봉사 3시간", f"봉사 3시간 {SOURCE_WORDS} {service.ko}")], instruction=INSTRUCTION)
        with mock.patch.object(applies_to, "SCOPES", (service, TRAINING)):
            for question in ("혜성 봉사 몇 시간이야?", "2097학번인데 혜성 봉사 몇 시간이야?", "2099학번인데 혜성 봉사 몇 시간이야?"):
                with self.subTest(question=question):
                    self.assertEqual(self.noted(question, card), expected)

    def test_other_lines_do_not_keep_a_rule_that_the_student_does_not_follow(self):
        # 마일리지만 물은 22학번에게 모델이 다른 요건까지 늘어놓으며 「지도교수 상담 2회」를 적은 일이 있다. 물은 기준에만 지시를 적는다.
        card = citation(applies_to=[TRAINING.ko, WATCH.ko])
        with mock.patch.object(applies_to, "SCOPES", (TRAINING, WATCH)):
            for year, badge in ((2097, COHORT_BADGE), (2098, NEW_BADGE)):
                with self.subTest(year=year):
                    expected = badge.replace("3. 혜성 봉사 3시간", WATCH_LINE.format(year))
                    self.assertEqual(self.noted(f"{year}학번인데 별빛 훈련 몇 번 해야 해?", card), AiNotes([expected], INSTRUCTION))
            # 두 기준을 모두 따르는 학생이면, 묻지 않은 줄은 맞는 줄이므로 건드리지 않는다.
            self.assertEqual(self.noted("2099학번인데 별빛 훈련 몇 번 해야 해?", card), AiNotes([NEW_BADGE], INSTRUCTION))
            for question in (
                "2097학번인데 구름 시험 봐야 해?",  # 입학 연도로 나뉘는 기준을 묻지 않았다
                "2097학번 박사과정인데 별빛 훈련 몇 번 해야 해?",  # 목록은 모두 학부생의 기준이다
            ):
                with self.subTest(question=question):
                    self.assertEqual(self.noted(question, card), AiNotes([BADGE]))
            # 기준이 따로 있을 수 있는 학생의 다른 줄은 건드리지 않는다.
            self.assertEqual(self.noted("2097학번 유학생인데 별빛 훈련 몇 번 해야 해?", card).snippets, [NOTED_BADGE])
            # 물은 기준이 찾은 조문에 없어도 맞지 않는 줄은 고친다. 개정 날짜도 함께 빠진다.
            only_watch = citation("별지기 <개정 2098. 2. 7.>\n3. 혜성 봉사 3시간", applies_to=[WATCH.ko])
            self.assertEqual(
                self.noted("2097학번인데 별빛 훈련 몇 번 해야 해?", only_watch), AiNotes(["별지기\n" + WATCH_LINE.format(2097)]),
            )
        # 특정한 학생에게만 정한 기준은 물었을 때만 고친다. 그 기준만 물었으면 다른 줄을 고치지 않는다.
        for scopes in ((TRAINING, replace(WATCH, only_if="유학생")), (replace(TRAINING, only_if="훈련"), WATCH)):
            with mock.patch.object(applies_to, "SCOPES", scopes):
                self.assertEqual(self.noted("2097학번인데 별빛 훈련 몇 번 해야 해?", card).snippets, [COHORT_BADGE])

    def test_rewriting_keeps_the_line_number_and_works_without_the_number(self):
        # 줄을 통째로 바꾸어도 몇 호인지는 남긴다. 모델이 「제1항 제3호에 따르면」이라고 적기 때문이다.
        with mock.patch.object(applies_to, "SCOPES", (TRAINING, WATCH)):
            question = "{}학번인데 별지기 자격이 뭐야?"
            card = citation(applies_to=[TRAINING.ko, WATCH.ko])
            self.assertEqual(
                self.noted(question.format(2097), card),
                AiNotes([COHORT_BADGE.replace("3. 혜성 봉사 3시간", WATCH_LINE.format(2097))], INSTRUCTION),
            )
            # 2098년에 입학한 학생은 훈련은 새 기준, 봉사는 옛 기준이다.
            noted = self.noted(question.format(2098), card)
            self.assertEqual(noted.snippets, [NEW_BADGE.replace("3. 혜성 봉사 3시간", WATCH_LINE.format(2098))])
        # 숫자가 적히지 않은 조문만 찾았으면 그 줄은 그대로 두고 쪽지만 적는다.
        review = citation(REVIEW, "제4조(별지기 심사)", applies_to=[TRAINING.ko])
        self.assertEqual(self.noted("2097학번인데 별빛 훈련 몇 번 해야 해?", review).snippets, [f"{REVIEW} {COHORT_NOTE}"])

    def test_new_rule_tied_to_another_one_is_untied(self):
        # 조문이 두 전공의 43학점을 한데 묶어 적어, 모델이 전부터 43학점이던 전공에도 「2027학년도 신청자부터」를 붙였다.
        untie = replace(TRAINING, always=Rewrite(r" 및 별빛 훈련은 각각", "은"))
        tied = BADGE.replace("별빛 훈련 7회", "달빛 훈련 및 별빛 훈련은 각각 7회")
        with mock.patch.object(applies_to, "SCOPES", (untie, SERVICE)):
            card = citation(tied, applies_to=[TRAINING.ko])
            for question, note in (("별빛 훈련 몇 번 해야 해?", AI_NOTE), ("2099학번인데 별빛 훈련 몇 번 해야 해?", NEW_NOTE)):
                with self.subTest(question=question):
                    expected = tied.replace("달빛 훈련 및 별빛 훈련은 각각 7회", f"달빛 훈련은 7회 {note}")
                    self.assertEqual(self.noted(question, card), AiNotes([expected], INSTRUCTION))
            # 묻지 않았으면 그대로 둔다. 묶은 말이 없는 조문에는 쪽지만 적는다.
            self.assertEqual(self.noted("구름 시험 봐야 해?", card), AiNotes([tied]))
            self.assertEqual(self.noted("별빛 훈련 몇 번 해야 해?").snippets, [NOTED_BADGE])
            # 질문한 학생에게 맞춘 줄이 있으면 그것을 쓴다.
            self.assertEqual(self.noted("2097학번인데 별빛 훈련 몇 번 해야 해?").snippets, [COHORT_BADGE])
            self.assertEqual(self.noted("편입생인데 별빛 훈련 몇 번 해야 해?").snippets, [TRANSFER_BADGE])

    def test_exceptions_on_the_asked_line_are_asked_for_too(self):
        # 쪽지만 옮기고 같은 줄의 「외국인 학생은 제외」를 빠뜨린 답이 많았다. 물은 줄에 「다만」이 있을 때만 한마디를 더 적는다.
        order = f"{INSTRUCTION} {EXCEPTION_INSTRUCTION}"
        card = citation(BADGE.replace("훈련 7회", "훈련 7회. 다만, 유성 학생은 제외"), applies_to=[TRAINING.ko, WATCH.ko])
        with mock.patch.object(applies_to, "SCOPES", (TRAINING, WATCH)):
            for question in ("별빛 훈련 몇 번 해야 해?", "2097학번인데 별빛 훈련 몇 번 해야 해?", "2099학번인데 별빛 훈련 몇 번 해야 해?"):
                with self.subTest(question=question):
                    noted = self.noted(question, card)
                    self.assertIn("다만, 유성 학생은 제외 부칙에 따라", noted.snippets[0])
                    self.assertEqual(noted.instruction, order)
            # 두 기준을 함께 물어도 한 번만 적는다.
            self.assertEqual(self.noted("별빛 훈련이랑 혜성 봉사 꼭 해야 해?", card).instruction, order)
            # 묻지 않은 줄에 있으면 적지 않는다.
            self.assertEqual(self.noted("혜성 봉사 몇 시간이야?", card).instruction, INSTRUCTION)

    def test_question_for_the_whole_list_gets_every_note(self):
        # 다른 기준을 함께 말했어도, 목록을 통째로 달라고 했으면 모두 물은 것이다.
        self.assertEqual(self.noted("별지기 구름 시험 봐야 해?").snippets, [BADGE])
        self.assertEqual(self.noted("별지기 자격 전부 알려줘, 구름 시험도").snippets, [NOTED_BADGE])

    def test_question_for_the_whole_list_asks_for_what_stands_before_the_list(self):
        # 답이 1호부터 시작해 목록 앞의 수업연한과 졸업학점이 빠지곤 했다. 조문에 그 말이 있고 통째로 물었을 때만 적는다.
        card = citation(BADGE.replace("별지기는", "졸업학점을 채운 별지기는"), applies_to=[TRAINING.ko])
        for question in ("별지기 자격 전부 알려줘", "2097학번인데 별지기 자격 전부 알려줘"):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question, card).instruction, f"{INSTRUCTION} {LIST_INSTRUCTION}")
                self.assertEqual(self.noted(question).instruction, INSTRUCTION)
        # 외국어 질문은 검색어가 목록을 달라는 말이어도 적지 않는다. 적으니 모델이 수업연한과 졸업학점의 숫자를 지어냈다.
        self.assertEqual(ai_notes([card], "별지기 자격 전부 알려줘", "List every requirement.").instruction, INSTRUCTION)
        # 기준을 묻지 않은 졸업 질문에까지 적으니, 견주어 달라는 질문에도 목록만 늘어놓았다.
        for question in ("별지기 자격이 2097학번이랑 달라?", "별지기 훈련 몇 회야?"):
            with self.subTest(question=question):
                self.assertEqual(self.noted(question, card).instruction, INSTRUCTION)

    def test_message_gains_only_the_note_and_one_line_before_the_answer_format(self):
        question = "별빛 훈련 몇 번 해야 해?"
        for lang in ("ko", "en", "zh", "hi"):
            for markdown in (False, True):
                with self.subTest(lang=lang, markdown=markdown):
                    options = {"lang": lang, "markdown": markdown}
                    plain = ai_chat.build_messages(result_of(citation()), question, **options)
                    # 카드의 쪽지는 화면 언어로 붙지만, AI에는 조문과 같은 한국어로 적는다.
                    noted = ai_chat.build_messages(result_of(citation(applies_to=[TRAINING.text(lang)])), question, **options)
                    self.assertEqual(noted[0], plain[0])
                    expected = plain[1]["content"].replace("훈련 7회", f"훈련 7회 {AI_NOTE}")
                    head, format_line = expected.rsplit("\n", 1)
                    self.assertEqual(noted[1]["content"], f"{head}\n{INSTRUCTION}\n{format_line}")

    def test_foreign_question_is_judged_by_its_korean_search_words(self):
        asked = {**result_of(citation(applies_to=[TRAINING.en])), "search_words": "별빛 훈련 횟수"}
        other = {**asked, "search_words": "구름 시험 과목"}
        self.assertIn(AI_NOTE, ai_chat.build_messages(asked, "How many trainings?", lang="en")[1]["content"])
        self.assertNotIn(AI_NOTE, ai_chat.build_messages(other, "Which exam?", lang="en")[1]["content"])
        # 검색어에 입학 연도가 빠져도 받은 질문에서 읽는다.
        for lang, question in (
            ("en", "I entered in 2097. How many trainings?"),
            ("hi", "मैंने 2097 में प्रवेश लिया। कितने प्रशिक्षण?"),
            ("zh", "我是2097级，要训练几次？"),
        ):
            with self.subTest(lang=lang):
                self.assertIn(COHORT_BADGE, ai_chat.build_messages(asked, question, lang=lang)[1]["content"])
        # 모델이 검색어를 잘못 옮겨 기준의 이름이 빠져도 받은 질문에 있으면 물은 것이다. 꼭 있어야 하는 말도 둘 다에서 찾는다.
        with mock.patch.object(applies_to, "SCOPES", (replace(TRAINING, names=r"훈련|trainings", only_if="starlight"),)):
            self.assertIn(AI_NOTE, ai_chat.build_messages(other, "How many starlight trainings?", lang="en")[1]["content"])
            self.assertNotIn(AI_NOTE, ai_chat.build_messages(asked, "How many trainings?", lang="en")[1]["content"])
        # 유학생처럼 기준이 따로 있을 수 있는 학생인지도 받은 질문에서 본다.
        for lang, question in (
            ("en", "I'm an international student who entered in 2097. How many trainings?"),
            ("zh", "我是2097级的外国留学生，要训练几次？"),
            ("hi", "मैं विदेशी छात्र हूँ, 2097 में प्रवेश लिया। कितने प्रशिक्षण?"),
        ):
            with self.subTest(lang=lang):
                self.assertEqual(admission_years(question), ([2097], False))
                sent = ai_chat.build_messages(asked, question, lang=lang)[1]["content"]
                self.assertIn(NOTED_BADGE, sent)

    def test_added_instruction_is_removed_when_the_model_copies_it(self):
        messages = ai_chat.build_messages(result_of(citation(applies_to=[TRAINING.ko])), "별빛 훈련 몇 번 해야 해?")
        answer = f"제3조에 따르면 별빛 훈련은 7회입니다. {INSTRUCTION}"
        self.assertEqual(ai_chat.without_echo(answer, ai_chat.echo_source(messages)), "제3조에 따르면 별빛 훈련은 7회입니다.")

    def test_rule_for_the_year_survives_when_the_model_copies_it(self):
        # 질문 뒤에 적은 글을 답에 그대로 옮기면 지침을 따라 적은 것으로 보아 지운다. 그해의 기준은 조문 안에 있어 지워지지 않는다.
        messages = ai_chat.build_messages(result_of(citation(applies_to=[TRAINING.ko])), "2097학번인데 별빛 훈련 몇 번 해야 해?")
        self.assertIn(COHORT_BADGE, messages[1]["content"])
        self.assertIn(f"</질문>\n\n{INSTRUCTION}\n", messages[1]["content"])
        answer = f"제3조에 따르면 다음과 같습니다.\n\n- {COHORT_NOTE}"
        self.assertEqual(ai_chat.without_echo(answer, ai_chat.echo_source(messages)), answer)


class RouteTests(FictionalScopes):
    """두 질문 주소가 쪽지를 근거에 담아 보내는지."""

    def ask(self, question, *, document=RULES, transport=None, **more):
        application = create_regulations_app([document])
        if transport is not None:
            application.state.ai_chat = AiChat(SETTINGS, transport=transport)
        body = {"message": question, **more}
        whole = call_app(application, "POST", CHAT, json_body=body, allow_wait=True)
        self.assertEqual(whole.status, 200)
        return whole.json(), stream(application, body)[1]

    def test_card_carries_the_note_even_when_the_ai_is_off(self):
        body, events = self.ask("별빛 훈련")
        self.assertEqual(body["answer"], BADGE)  # 답은 지금처럼 조문 그대로다.
        self.assertEqual(body["citations"][0]["applies_to"], [TRAINING.ko])
        self.assertEqual(events[0][1]["citations"], body["citations"])
        body, _ = self.ask("별빛 훈련", lang="en")
        self.assertEqual(body["citations"][0]["applies_to"], [TRAINING.en])

    def test_article_without_a_note_keeps_the_old_five_fields(self):
        body, events = self.ask("별빛 훈련", document=OTHER)
        old = {"article_path", "document", "effective_date", "snippet", "source_url"}
        self.assertEqual(set(body["citations"][0]), old)
        self.assertEqual(set(events[0][1]["citations"][0]), old)

    def test_photo_question_answer_carries_the_note(self):
        for document, notes in ((RULES, [TRAINING.ko]), (OTHER, None)):
            with self.subTest(document=document["document_title"]):
                response = call_app(create_regulations_app([document]), "POST", "/api/v1/photo-question", json_body={
                    "question": "별빛 훈련", "recognized_text": "",
                })
                body = response.json()
                self.assertEqual((body["kind"], body["answer"]), ("regulation", BADGE))
                self.assertEqual(body.get("applies_to"), notes)

    def test_article_found_by_its_number_gets_the_note_in_the_language_of_the_screen(self):
        # 로그인한 학생의 기록으로 답할 때는 번호를 아는 조문을 꺼내 근거로 붙인다(record_answer.py).
        retrieval = create_regulations_app([RULES]).state.chat_retrieval
        for options, text in (({}, TRAINING.ko), ({"lang": "zh"}, TRAINING.zh)):
            with self.subTest(options=options):
                found = retrieval.find_article("학사운영 규정", "제3조", "별지기 자격", **options)
                self.assertEqual(found["applies_to"], [text])

    def test_ai_reads_the_note_and_the_screen_gets_the_plain_article(self):
        answer = "제3조에 따르면 별빛 훈련은 7회이고, 2098학년도 신입생부터 적용됩니다."
        transport = FakeTransport([sse(delta(content=answer))])
        body, events = self.ask("별빛 훈련 몇 번 해야 해?", transport=transport)
        self.assertEqual(body["answer"], answer)
        self.assertEqual(joined_answer(events), answer)
        self.assertEqual(body["citations"][0]["snippet"], BADGE)
        sent = transport.calls[0]["body"]["messages"][1]["content"]
        self.assertIn(NOTED_BADGE, sent)


class AdmissionYearTests(unittest.TestCase):
    """질문에서 입학 연도를 읽는다. 입학한 해가 아닌 연도와 「24학번부터」 같은 말은 읽지 않는다."""

    def test_year_of_one_student(self):
        for question, year in (
            ("24학번 졸업요건 전부 알려줘", 2024), ("2024 학번이에요", 2024), ("99학번도 졸업돼?", 1999),
            ("2024년에 입학했는데 뭐가 필요해?", 2024), ("24년도에 입학했어요", 2024), ("2024학년도 입학생 졸업요건", 2024),
            ("2024년 3월에 입학했어요", 2024), ("2024년도 2학기에 입학했는데", 2024), ("2023년에 들어왔는데", 2023),
            ("2025학년도 신입생인데", 2025), ("입학 연도는 2024년이야", 2024), ("24학번이고 2024년에 입학했어", 2024),
            ("24학번인데 2025학년도 입학자부터라는 1,000점 채워야 해?", 2024),
            ("I entered in 2024. Is it required?", 2024), ("I was admitted to Kumoh in March 2023", 2023),
            ("我是2024级学生", 2024), ("2024年3月入学的学生", 2024),
            ("제 학번은 24예요", 2024), ("학번 24 마일리지 몇 점이야?", 2024), ("24학번 43학점 들어야 해?", 2024),
            ("24학번 12월에 복학하는데 졸업돼?", 2024),
            ("2023년에 컴공 입학했는데 몇 점 채워야 해?", 2023), ("24학번 졸업요건이랑 졸업학점 알려줘", 2024),
            ("24학번 봉사시간이랑 마일리지 따로야?", 2024), ("24학번이랑 같이 졸업해", 2024),
            ("I started in 2024. Do I need it?", 2024), ("I started university in 2024", 2024), ("I'm a 2024 student", 2024),
            ("मैंने 2024 में प्रवेश लिया", 2024), ("मेरा एडमिशन 2023 में हुआ था", 2023), ("मैंने २०२४ में दाख\u093cिला लिया", 2024),
        ):
            with self.subTest(question=question):
                self.assertEqual(admission_years(question), ([year], False))

    def test_year_of_someone_else_is_marked(self):
        for question in (
            "신입생인데 졸업요건 24학번이랑 똑같아?", "신입생 졸업요건이 24학번하고 뭐가 달라?", "24학번과 졸업 기준이 다른가요?",
            "내년에 입학하는데 24학번 졸업요건이랑 같아요?", "2024년 입학생보다 졸업 기준이 달라진 게 뭐야?", "新生的毕业要求和24级一样吗？",
        ):
            with self.subTest(question=question):
                self.assertEqual(admission_years(question), ([2024], True))

    def test_every_written_year_is_read(self):
        for question, years in (
            ("23학번이랑 26학번 졸업요건 차이", [2023, 2026]), ("23,24학번 상담 받아야 해?", [2023, 2024]), ("20~24학번 마일리지", [2020, 2024]),
            ("저는 26학번이고 형은 24학번인데 졸업요건이 달라요?", [2024, 2026]),
        ):
            with self.subTest(question=question):
                self.assertEqual(admission_years(question)[0], years)

    def test_other_years_are_not_an_admission_year(self):
        for question in (
            "24학번부터는?", "24학번까지는?",
            "2025학년도 입학자부터 바뀌었어?", "2025학년도 이전 입학자는?", "2026학년도 신입생부터야?",
            "2026년 2학기에 복수전공을 신청했는데", "2024학년도 1학기에 휴학했는데 졸업돼?", "4학년 2학기인데 졸업돼?", "제24조 입학 규정",
            "3월 24일 입학식", "학칙 제32조에 따라 입학한 외국인", "20241234학번", "졸업 조건이 뭐야?",
            "students admitted from 2025", "class of 2024 requirements", "2024年以后入学", "2年级学生", "2025 के बाद प्रवेश",
            "Do students admitted in 2025 or later need it?", "2024级以后需要吗？", "2024级及以前", "24학번 밑으로는?", "학번 43학점",
            "I started my leave in 2024", "2024년에 휴학했는데 졸업돼?", "제 학번은 20241234예요",
        ):
            with self.subTest(question=question):
                self.assertEqual(admission_years(question)[0], [])


class RealListTests(unittest.TestCase):
    """실제 목록. 규정 글이 저장소에 없으므로 글과 맞는지는 `eval_retrieval.py`가 본다."""

    # 질문이 물은 기준. 순서는 SCOPES와 같다.
    NAMES = ("인공지능공학", "마일리지", "지도교수 상담", "취업진로교육", "외국인 교양", "전공 배정")

    def test_question_picks_the_criterion_it_asks_about(self):
        for question, expected in (
            ("인공지능공학전공 복수전공하면 몇 학점 들어야 해?", {"인공지능공학"}),
            ("AI 쪽 복전 학점 알려줘", {"인공지능공학"}),
            ("복수전공은 몇 학점 들어야 해?", {"인공지능공학"}),
            ("컴퓨터공학부 복수전공 몇 학점이야?", {"인공지능공학"}),
            ("컴퓨터공학부 소프트웨어전공 복수전공 몇 학점이야?", set()),
            ("인공지능공학전공인데 경영 복수전공하면 몇 학점 들어야 해?", set()),
            ("챗지피티 같은 인공지능으로 과제 내면 부정행위야?", set()),
            ("인공지능공학전공 43학점은 언제부터야?", {"인공지능공학"}),
            ("복수전공 신청은 언제 해?", set()),
            ("컴퓨터공학부 복수전공은 어떻게 신청해?", set()),
            ("컴퓨터공학부 복수전공 학점 전공별로 알려줘", {"인공지능공학"}),
            ("복수전공 학점 알려줘", {"인공지능공학"}),
            ("컴퓨터공학부 세 전공 복수전공 기준 다 알려줘", {"인공지능공학"}),
            ("컴공 복전 43학점인 거 2027년부터야?", {"인공지능공학"}),
            ("컴퓨터공학전공 복수전공 43학점은 언제부터 적용됐어?", {"인공지능공학"}),
            ("2027년부터 복수전공 43학점으로 오른다던데 컴공도 그래?", {"인공지능공학"}),
            ("컴퓨터공학전공 복수전공 43학점 맞아?", set()),
            ("소프트웨어전공 복수전공은 2027년에 신청해도 50학점이야?", set()),
            ("39학점 들으면 복수전공 끝이야?", {"인공지능공학"}),
            ("기계공학전공 복수전공 학점 알려줘", set()),
            ("인공지능공학전공 복수전공 하려면 뭐 해야 해?", {"인공지능공학"}),
            ("복수전공 졸업 조건 알려줘", {"인공지능공학", "마일리지", "지도교수 상담"}),
            ("컴퓨터공학전공을 복수전공하려면 몇 학점이야?", set()),
            ("기계공학과 복수전공 학점은?", set()),
            ("소웨 복전 이수학점", set()),
            ("이중전공은 몇 학점이야?", {"인공지능공학"}),
            ("인공지능공학을 제2전공으로 하면 몇 학점이야?", {"인공지능공학"}),
            ("졸업 조건이 뭐야?", {"마일리지", "지도교수 상담"}),
            ("졸업 기준 알려줘", {"마일리지", "지도교수 상담"}),
            ("23학번인데 졸업하려면 뭐가 필요해?", {"마일리지", "지도교수 상담"}),
            ("비교과 마일리지 몇 점 있어야 졸업해?", {"마일리지"}),
            ("졸업하려면 지도교수 상담 몇 번 받아야 해?", {"지도교수 상담"}),
            ("지도교수님 면담 안 하면 졸업 못 해?", {"지도교수 상담"}),
            ("취업진로상담 안 하면 졸업 못 하나?", set()),
            ("졸업하려면 취업진로교육 들어야 해?", {"취업진로교육"}),
            ("졸업하려면 사회봉사 꼭 해야 해?", set()),
            # 목록을 통째로 달라고 했으면 다른 기준을 함께 말했어도 모두 물은 것이다.
            ("24학번 졸업요건 학점 포함해서 다 알려줘", {"마일리지", "지도교수 상담"}),
            ("24학번 졸업 학점이랑 요건 알려줘", {"마일리지", "지도교수 상담"}),
            ("25학번 졸업요건 정리해줘 학점, 마일리지, 봉사 등등", {"마일리지", "지도교수 상담"}),
            ("졸업하려면 학점 말고 또 뭐가 필요해?", {"마일리지", "지도교수 상담"}),
            ("졸업요건에 사회봉사 포함돼?", set()),
            ("공학교육인증을 받으면 졸업 요건이 어떻게 달라져?", set()),
            ("졸업요건 중에 토익 있어?", set()),
            ("졸업 기준 학점 알려줘", set()),
            ("토익 졸업 기준 알려줘", set()),
            ("영어 점수 졸업 요건 뭐야?", set()),
            ("졸업 요건에 토픽 점수도 있어?", set()),
            ("졸업하려면 제2외국어도 해야 해?", set()),
            ("캡스톤디자인 졸업 필수야?", set()),
            ("24학번 졸업요건 한국어로 알려줘", {"마일리지", "지도교수 상담"}),
            ("졸업작품 기준 알려줘", set()),
            ("사회봉사 졸업 기준이 뭐야?", set()),
            ("23학번 마일리지 졸업 기준 알려줘", {"마일리지"}),
            ("학점이랑 졸업요건 알려줘", {"마일리지", "지도교수 상담"}),
            ("졸업요건이랑 졸업학점 알려줘", {"마일리지", "지도교수 상담"}),
            ("졸업하려면 평점 조건이 뭐야?", set()),
            ("학점 말고 졸업에 뭐가 더 필요해?", {"마일리지", "지도교수 상담"}),
            ("조기졸업 조건 알려줘", set()),
            ("졸업논문 말고 다른 걸로 대체하려면 뭐 해야 해?", set()),
            ("졸업논문 제출 기준이랑 조건 알려줘", set()),
            ("졸업하려면 평점 몇 넘어야 해?", set()),
            ("졸업논문 지도교수 배정은 어떻게 해?", set()),
            ("대학원 졸업하려면 뭐가 필요해?", set()),
            ("24학번 석사인데 지도교수 상담 해야 졸업해?", set()),
            ("박사 학위 받으려면 조건이 뭐야?", set()),
            ("대학원 갈 건데 졸업하려면 지도교수 상담 2번 해야 돼?", {"지도교수 상담"}),
            ("학석사연계과정 졸업 요건 알려줘", {"마일리지", "지도교수 상담"}),
            ("학․석사 연계과정인데 졸업 조건이 뭐야?", {"마일리지", "지도교수 상담"}),
            ("외국인 유학생은 교양 몇 학점 들어야 해?", {"외국인 교양"}),
            ("외국인 유학생은 전공 몇 학점 들어야 해?", set()),
            ("교양필수랑 교양선택이 뭐가 달라?", set()),
            ("외국인 학생은 어떻게 입학해?", set()),
            ("재외국민 전형으로 입학했는데 교양 몇 학점 들어야 해?", set()),
            ("한국어 과목 몇 학점 들어야 해?", {"외국인 교양"}),
            ("한국어 교양 과목 학점", {"외국인 교양"}),
            ("전공 배정은 언제 해?", {"전공 배정"}),
            ("기숙사 방 배정 언제 나와?", set()),
            ("지도교수님 배정은 언제 돼?", set()),
            ("전공 지도교수 배정은 언제 돼?", set()),
            ("휴학은 몇 학기까지 돼?", set()),
        ):
            with self.subTest(question=question):
                picked = {name for name, scope in zip(self.NAMES, SCOPES, strict=True) if scope.is_asked(question)}
                self.assertEqual(picked, expected)

    def test_which_question_asks_for_the_whole_list(self):
        # 이런 질문에만 목록 앞의 수업연한과 졸업학점도 쓰라고 적는다. 다른 졸업 질문에 적으니 물은 것 대신 목록을 늘어놓았다.
        for question, whole in (
            ("24학번 졸업요건 전부 알려줘", True), ("졸업요건 뭐뭐 있어?", True), ("저 26학번인데 졸업요건이 어떻게 되나요?", True),
            ("졸업 조건은 어떻게 돼요?", True), ("전공이 IT융합학과인데 졸업 요건이 궁금해서 그래", True),
            ("24학번인데 졸업요건이 26학번이랑 달라?", False), ("신입생 졸업요건이 22학번하고 뭐가 달라?", False), ("졸업요건 뭐가 바뀌었어?", False),
            ("졸업 요건이 어떻게 달라져?", False), ("졸업요건 궁금한 게 있어요", False), ("졸업 요건 다 채웠는데 다음 학기에도 다닐 수 있어?", False),
            ("토익 졸업 요건이 어떻게 되나요?", False),
        ):
            with self.subTest(question=question):
                found = re.search(applies_to._GRADUATION_LIST, applies_to._squeezed(question))
                self.assertEqual(found is not None, whole)
        # 알려 달라는 말 없이 통째로 물은 말
        for question, whole in (
            ("졸업 조건", True), ("26학번 졸업요건?", True), ("졸업하려면 뭐 해야 돼?", True), ("졸업에 뭐가 필요해?", True), ("졸업할 때 뭐 필요해요", True), ("졸업하려면 꼭 해야 하는 게 뭐야?", True),
            ("졸업하려면 어떤 조건이 있어?", True), ("졸업하려면 어떤 학위를 받아야 해?", False),
            ("조기졸업 조건", False), ("졸업하려면 비교과 뭐 해야 돼?", False), ("졸업하려면 상담 꼭 해야 해?", False), ("졸업하려면 학점 말고 뭐 해야 돼?", False), ("졸업은 언제 해?", False),
            ("졸업요건이 바뀌었어?", False), ("졸업 후에 뭐 해?", False),
        ):
            with self.subTest(question=question):
                self.assertEqual(re.search(applies_to._SHORT_GRADUATION_LIST, applies_to._squeezed(question)) is not None, whole)
        for given, pattern in (("listing", applies_to._GRADUATION_LIST), ("short_listing", applies_to._SHORT_GRADUATION_LIST)):
            self.assertEqual([name for name, scope in zip(self.NAMES, SCOPES, strict=True) if getattr(scope, given) == pattern], ["마일리지", "지도교수 상담"])

    def test_short_question_for_the_whole_list_is_read_from_the_message(self):
        # 모델은 외국어 질문을 「졸업 요건」 넉 자로 옮길 때가 많다. 검색어에서 찾으면 마일리지만 물은 질문도 목록을 통째로 물은 것이 된다.
        mileage = SCOPES[self.NAMES.index("마일리지")]
        card = citation("가상 졸업학점을 얻은 학생\n7. 가상 비교과 마일리지 점수의 합이 1,000점(편입생 500점) 넘기", "제195조(가상)", applies_to=[mileage.ko])
        self.assertEqual(ai_notes([card], "졸업 조건", "졸업 조건").instruction, f"{INSTRUCTION} {LIST_INSTRUCTION}")
        self.assertEqual(ai_notes([card], "졸업 조건", "How many mileage points do I need?").instruction, INSTRUCTION)

    def test_comparison_keeps_the_new_rule_of_the_real_list(self):
        # 줄은 지어냈다. 마일리지는 고친 줄에 새 기준이 남지 않으므로 고치지 않고, 지도교수 상담은 고친 줄에도 남는다.
        mileage, counseling = (SCOPES[self.NAMES.index(name)] for name in ("마일리지", "지도교수 상담"))
        rows = ["7. 가상 비교과 마일리지 점수의 합이 1,000점(편입생 500점) 넘기", "9. 가상 지도교수 상담 2회"]
        card = citation("\n".join(["가상 조문", *rows]), "제195조(가상)", applies_to=[mileage.ko, counseling.ko])
        plain = applies_to._IN_BRACKETS.sub("", mileage.ko)
        for question, first, years in (
            ("신입생인데 졸업요건 24학번이랑 똑같아?", plain, "2024"), ("24학번인데 졸업요건이 26학번이랑 달라?", plain, "2024"),
            ("25학번이랑 26학번 졸업요건 차이 알려줘", plain.partition(". ")[0] + ".", "2025"),
        ):
            with self.subTest(question=question):
                self.assertEqual(ai_notes([card], question, question).snippets[0].split("\n")[1:], [
                    f"{rows[0]} {SOURCE_WORDS} {first}", f"9. ‘지도교수 상담’은 {SOURCE_WORDS} {counseling.earlier.note.format(years=years)}",
                ])

    def test_foreign_question_picks_the_criterion_named_in_either_text(self):
        # 앞은 모델이 만든 한국어 검색어, 뒤는 받은 질문이다. 검색어에는 「里程」이 「학점」으로, 「유학생」이 빠진 채로 오기도 한다.
        for words, question, expected in (
            ("비전공 학점 졸업 요건", "我是2023级，毕业需要多少非学科里程？", {"마일리지"}),
            ("졸업 요건 학점", "मैंने 2023 में प्रवेश लिया, क्या ग्रेजुएशन के लिए 1000 माइलेज पॉइंट ज़रूरी हैं?", {"마일리지"}),
            ("졸업 학점", "Do I need mileage points to graduate?", {"마일리지"}),
            ("졸업 학점", "How many credits do I need to graduate?", set()),
            ("졸업 요건 지도교수 확인", "क्या ग्रेजुएशन के लिए सलाहकार प्रोफ़ेसर से परामर्श ज़रूरी है?", {"지도교수 상담"}),
            ("졸업 요건 지도교수 확인", "क्या ग्रेजुएशन के लिए एडवाइज़र से काउंसलिंग ज़रूरी है?", {"지도교수 상담"}),
            ("졸업 요건 지도교수 확인", "Is advisor counseling required for graduation?", {"지도교수 상담"}),
            ("졸업 요건 지도교수 확인", "毕业需要接受几次指导教授咨询？", {"지도교수 상담"}),
            ("졸업 요건 취업 확인", "क्या ग्रेजुएशन के लिए करियर सलाहकार से परामर्श ज़रूरी है?", set()),
            ("졸업 요건 취업 확인", "Is career counseling required for graduation?", set()),
            ("한국어 필수 학점", "韩国语课要修几学分？", {"외국인 교양"}),
            ("한국어 필수 학점", "How many Korean class credits do I need?", {"외국인 교양"}),
            ("한국어 필수 학점", "कोरियाई भाषा की कक्षा के कितने क्रेडिट चाहिए?", {"외국인 교양"}),
            ("졸업 요건 한국어 수강", "我是2020年入学的留学生，毕业必须修韩语课吗？", {"외국인 교양"}),
            ("TOPIK 졸업 요건", "Is TOPIK required for graduation?", set()),
            ("졸업 요건 토피크", "क्या ग्रेजुएशन के लिए टोपिक ज़रूरी है?", set()),
            ("졸업 요건", "Do I need mileage points to graduate?", {"마일리지"}), ("졸업 요건", "毕业需要里程吗？", {"마일리지"}),
            ("졸업 요건", "Is advisor counseling required for graduation?", {"지도교수 상담"}),
            ("졸업 요건", "What do I need to graduate?", {"마일리지", "지도교수 상담"}),
        ):
            with self.subTest(question=question):
                picked = {name for name, scope in zip(self.NAMES, SCOPES, strict=True) if scope.is_asked(words, question)}
                self.assertEqual(picked, expected)

    def test_four_languages_say_the_same_numbers(self):
        # 달은 영어로 March라 숫자가 없다. 한 자리 수까지 견주려고 「3월」을 뺀다.
        for name, scope in zip(self.NAMES, SCOPES, strict=True):
            korean = sorted(numbers(re.sub(r"3월", "", scope.ko)))
            for lang in ("en", "zh", "hi"):
                with self.subTest(name=name, lang=lang):
                    self.assertEqual(sorted(numbers(re.sub(r"3月", "", scope.text(lang)))), korean)

    def test_texts_read_as_plain_sentences(self):
        for name, scope in zip(self.NAMES, SCOPES, strict=True):
            with self.subTest(name=name):
                self.assertTrue(scope.ko.endswith("니다."))
                # 조 안의 번호는 답에 옮기면 읽는 사람이 모른다.
                for text in (scope.ko, *(rewrite.note for rewrite in (scope.earlier, scope.transfer, scope.always) if rewrite)):
                    self.assertNotRegex(text, r"제?\d+[조항호]|부칙|신설|개정")
                for text in (scope.en, scope.hi):
                    self.assertNotRegex(text, r"[가-힣]")
                self.assertNotRegex(scope.zh, r"[가-힣]")

    def test_numbers_that_the_article_holds_are_part_of_the_words_that_must_match(self):
        # 조문의 숫자가 바뀌면 쪽지가 저절로 빠져야 한다. 부칙에만 있는 숫자는 조문에서 확인할 수 없으므로 여기 적어 둔다.
        only_in_addenda = {
            "인공지능공학": {"2027", "1"}, "마일리지": {"2025", "3", "1", "125", "4"}, "지도교수 상담": {"2026"},
            "취업진로교육": {"2019", "3"}, "외국인 교양": {"2021", "2020"}, "전공 배정": {"2025"},
        }
        for name, scope in zip(self.NAMES, SCOPES, strict=True):
            with self.subTest(name=name):
                marks = set(numbers(" ".join(scope.places[0][1])))
                self.assertEqual(set(numbers(scope.ko)) - marks, only_in_addenda[name])

    def test_rule_for_earlier_students_agrees_with_the_note(self):
        with_year = {name: scope for name, scope in zip(self.NAMES, SCOPES, strict=True) if scope.since or scope.earlier}
        self.assertEqual(set(with_year), {"마일리지", "지도교수 상담", "외국인 교양"})
        self.assertEqual([name for name, scope in zip(self.NAMES, SCOPES, strict=True) if scope.transfer], ["마일리지"])
        # 몇 학년도까지 입학한 학생의 쪽지인지는 글에도 같은 해로 적혀 있다.
        until = {name: scope.until for name, scope in zip(self.NAMES, SCOPES, strict=True) if scope.until}
        self.assertEqual(until, {"취업진로교육": 2019, "전공 배정": 2025})
        for name, year in until.items():
            self.assertTrue(SCOPES[self.NAMES.index(name)].ko.startswith(f"{year}학년도"))
        for name, scope in with_year.items():
            with self.subTest(name=name):
                self.assertRegex(applies_to._FIRST_SENTENCE.match(scope.ko).group(), f"{scope.since}학년도 (?:입학자|신입생)부터 적용됩니다\\.$")
                self.assertRegex(scope.earlier.note, r"^\{years\}학년도")
                # 그 전에 입학한 학생에게도 1,000점이 필요할 수 있다(5년제인 건축학전공의 2024학년도 입학자).
                self.assertNotIn("아니", scope.earlier.note)
                for rewrite in filter(None, (scope.earlier, scope.transfer)):
                    self.assertTrue(rewrite.note.endswith("니다."))
                    self.assertLessEqual(set(numbers(rewrite.new + rewrite.note)), set(numbers(scope.ko)))
                    # 바꿀 말이 자리를 찾는 말 안에 있어야, 쪽지가 붙은 줄은 언제나 고쳐진다.
                    self.assertRegex(" ".join(scope.places[0][1]), rewrite.old)

    def test_rewritten_line_does_not_keep_the_number_that_is_not_the_students(self):
        # 새 숫자가 줄에 남으면 모델이 그 숫자로 답했다. 마일리지는 쪽지에 「1,000점 대신」이라고만 적어도 그랬다. 줄은 지어냈다.
        mileage = "7. 가상 비교과 마일리지 점수의 합이 1,000점(편입생 500점) 넘기"
        # 두 점수를 더한다는 말은 남긴다. 빼니 자기주도 마일리지만으로 125점을 채워야 하는 것처럼 답했다.
        per_semester = "7. 가상 비교과 마일리지 점수의 합이 2025년 3월 1일에 남아 있던 학기마다 125점 넘기"
        for name, kind, question, row, expected in (
            ("마일리지", "earlier", "2024학번인데 마일리지 몇 점이야?", mileage, per_semester),
            ("마일리지", "earlier", "2024학번인데 마일리지 몇 점이야?", mileage.replace("점(", "점 ("), per_semester),
            ("마일리지", "transfer", "편입생은 마일리지 몇 점이야?", mileage, "7. 가상 비교과 마일리지 점수의 합이 500점(편입생 기준) 넘기"),
            ("지도교수 상담", "earlier", "2024학번인데 지도교수 상담 몇 번이야?", "9. 가상 지도교수 상담 2회", "9. ‘지도교수 상담’은"),
            ("외국인 교양", "earlier", "2020학번 유학생인데 교양 몇 학점이야?", "1. 교양은 가상교양(한국어교과) 18학점을 포함하여 20학점", "1. 교양은 20학점"),
        ):
            with self.subTest(name=name, question=question, row=row):
                scope = SCOPES[self.NAMES.index(name)]
                card = citation(f"가상 조문\n{row}", f"{scope.places[0][0]}(가상)", applies_to=[scope.ko])
                sent = ai_notes([card], question, question).snippets[0]
                note = getattr(scope, kind).note.format(years=question[:4])
                self.assertEqual(sent, f"가상 조문\n{expected} {SOURCE_WORDS} {note}")
                self.assertNotIn("1,000", sent)

    def test_majors_tied_in_one_rule_are_written_apart(self):
        # 줄은 지어냈다. 숫자가 그대로인 두 전공에는 신청한 때와 상관없다고 적고, 새 기준의 전공은 맨 뒤에 신청한 때별 학점으로 적는다.
        scope, any_time = SCOPES[self.NAMES.index("인공지능공학")], "신청한 때와 상관없이 "
        head, tail = "2. 복수전공은 39학점. 다만, 가상학부 별빛전공", "가상학부 구름전공 복수전공은 {}50학점 이상"
        tied = f"{head} 및 가상학부 인공지능공학전공의 복수전공은 각각 43학점 이상, {tail.format('')} 이수하여야 한다."
        apart = f"{head}의 복수전공은 {any_time}43학점 이상, {tail.format(any_time)}, {SOURCE_WORDS} {scope.always.note}"
        for question in ("가상학부 복수전공 몇 학점이야?", "인공지능공학전공 복수전공 몇 학점이야?"):
            # 조문의 말이 바뀌어 풀지 못하는 줄에는 쪽지만 이어 적는다.
            for row, expected in ((tied, apart), (tied.replace("각각", "모두"), f"{tied.replace('각각', '모두')} {SOURCE_WORDS} {scope.always.note}")):
                with self.subTest(question=question, row=row):
                    card = citation(f"가상 조문\n{row}", "제56조(가상)", applies_to=[scope.ko])
                    self.assertEqual(ai_notes([card], question, question).snippets, [f"가상 조문\n{expected}"])
        # 카드의 쪽지와 AI에 보내는 쪽지는 말만 다르고 숫자는 같다.
        self.assertEqual(set(numbers(scope.always.note)), set(numbers(scope.ko)))
        self.assertTrue(scope.always.note.endswith("한다."))
        self.assertEqual([name for name, other in zip(self.NAMES, SCOPES, strict=True) if other.always], ["인공지능공학"])

    def test_out_of_date_names_the_notes_whose_line_is_gone(self):
        self.assertEqual(len(out_of_date("가상 규정")), len(SCOPES))
        row = "9. 가상 지도교수 상담 2회"
        self.assertNotIn("제195조(지도교수 상담, 2회)", out_of_date(row))
        self.assertIn("제195조(지도교수 상담, 2회)", out_of_date(row.replace("2회", "3회")))


if __name__ == "__main__":
    unittest.main()

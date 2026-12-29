"""조가 놓인 장·절의 이름이 답의 근거와 AI에게 보내는 글까지 가는지 확인한다.

제목이 같은 조가 두 절에 있을 때, 읽는 쪽(AI와 학생)이 어느 절의 조인지 알아야 한다.
위쪽 AI 서버는 가짜 전송으로 대신한다. 규정·질문은 모두 가상이다.
"""

import json
import unittest
from datetime import date

from api.regulation_app import create_regulations_app
from api.tests.asgi_harness import call_app, parse_events, stream_app
from api.tests.test_ai_chat import QUESTION, RESULT, SETTINGS, FakeTransport, delta, sse

from app.services.ai_chat import AiChat, build_messages
from app.services.chat_retrieval import section_name


CHAT, STREAM = "/api/v1/chat", "/api/v1/chat/stream"
WITH_SECTIONS = {
    "source": (
        "제1장 놀이\n제1절 놀이 신청\n제1조(놀이 신청 취소) 놀이 신청의 취소는 변경 기간에 한다.\n"
        "제2장 공개놀이 및 계절수업\n제1절 공개놀이\n제2조(공개놀이) 마을 사람도 한다.\n"
        "제2절 계절수업 <개정 2099.1.1.>\n제3조(신청 및 변경) 놀이 신청의 취소는 수업일수의 절반까지 한다.\n"
        "부칙\n제1조(시행일) 이 규정은 보름날부터 시행한다.\n"
    ),
    "document_title": "가상 종이학교 규정",
    "effective_date": date(2099, 2, 3),
    "source_url": "https://example.invalid/fictional-paper-school",
}
WITHOUT_SECTIONS = {
    "source": "제1조(구름 보관) 구름표본은 유리장에 둔다.\n",
    "document_title": "가상 구름 수집소 규정",
    "effective_date": date(2099, 4, 5),
    "source_url": None,
}


def school_app(transport=None):
    application = create_regulations_app([WITH_SECTIONS, WITHOUT_SECTIONS])
    if transport is not None:
        application.state.ai_chat = AiChat(SETTINGS, transport=transport)
    return application


def ask(application, question):
    response = call_app(application, "POST", CHAT, json_body={"message": question})
    return {citation["article_path"]: citation.get("section") for citation in response.json()["citations"]}


class SectionNameTests(unittest.TestCase):
    def test_outer_chapter_keeps_only_its_number(self):
        for headings, expected in (
            (("제13장 공개강좌․시간제등록 및 계절수업", "제2절 계절수업"), "제13장 제2절 계절수업"),
            (("제1장 총칙",), "제1장 총칙"),
            (("제2절 별",), "제2절 별"),
            (("제3장의2 달과 해", "제1절의3 달"), "제3장의2 제1절의3 달"),
            ((), None),
        ):
            with self.subTest(headings=headings):
                self.assertEqual(section_name(headings), expected)


class CitationSectionTests(unittest.TestCase):
    def test_answer_basis_says_which_section_the_article_is_in(self):
        application = school_app()
        self.assertEqual(ask(application, "놀이 신청 취소"), {"제1조(놀이 신청 취소)": "제1장 제1절 놀이 신청"})
        self.assertEqual(ask(application, "제3조 놀이 신청"), {"제3조(신청 및 변경)": "제2장 제2절 계절수업"})

    def test_a_word_written_without_a_space_does_not_leave_only_the_seasonal_article(self):
        # 붙여 쓴 「수강취소」는 계절수업의 조에만 있다. 그 낱말로만 고르면 보통 학기의 조가 빠진다.
        retrieval = create_regulations_app([{
            "source": (
                "제1장 가상 수업\n제1절 수강신청\n제1조(신청과 취소) 가상의 수강신청은 보름날까지 취소하거나 변경한다.\n"
                "제2장 가상 계절수업\n제2조(신청과 변경) 가상의 수강취소는 그믐날까지 한다.\n제3장 가상 도서관\n제3조(대출) 책을 빌린다.\n"
            ),
            "document_title": "가상 종이학교 규정", "effective_date": date(2099, 2, 3), "source_url": None,
        }]).state.chat_retrieval

        def first(question):
            return retrieval.build_result(question, None, relaxed=True)["citations"][0]["article_path"][:3]

        for question in ("수강취소 언제까지 돼?", "수강포기는 언제까지야?", "수강변경 언제까지야?", "수강철회 기간", "드랍 언제까지야?", "드롭은 언제까지야?", "과목 취소 기한", "강의 취소 돼?", "수업 취소 언제까지 돼?"):
            with self.subTest(question=question):
                self.assertEqual(first(question), "제1조")
                self.assertEqual(first(f"계절학기 {question}"), "제2조")

    def test_seasonal_fee_questions_find_the_seasonal_fee_article(self):
        # 규정은 학기의 등록금과 계절수업의 수강료를 다른 말로 적는다. 학생은 둘 다 등록금이나 비용이라고 부른다.
        retrieval = create_regulations_app([{
            "source": (
                "제1장 가상 등록금\n제1조(등록금) 가상의 등록금은 보름날에 낸다.\n제2조(등록금의 반환) 가상의 등록금은 돌려준다.\n"
                "제2장 가상 계절수업\n제3조(가상 계절수업) 가상의 계절수업은 여름에 한다.\n제4조(수강료) 가상의 수강료는 그믐날에 낸다.\n"
            ),
            "document_title": "가상 종이학교 규정", "effective_date": date(2099, 2, 3), "source_url": None,
        }]).state.chat_retrieval

        def first(question):
            return retrieval.build_result(question, None, relaxed=True)["citations"][0]["article_path"][:3]

        for season in ("계절학기", "계절수업", "여름학기", "겨울 수업", "하계학기", "동계학기"):
            for money in ("등록금", "수업료", "학비", "비용", "돈"):
                for question in (f"{season} {money} 얼마야?", f"{season}에 내는 {money}은 얼마야?"):
                    with self.subTest(question=question):
                        self.assertEqual(first(question), "제4조")
        self.assertEqual(first("등록금 얼마야?"), "제1조")

    def test_an_answer_outside_the_seasonal_section_keeps_one_seat(self):
        # 계절수업 절의 조가 열둘이고 항마다 나뉘어도, 다른 대학 학점을 적은 조가 후보에 남아야 한다.
        seasonal = "".join(
            f"제{number}조(가상 규칙) ① 가상의 다른 대학 학생은 {'별을 센다. ' * 85}\n② 가상의 학점은 {'달을 센다. ' * 85}\n"
            for number in range(11, 23)
        )
        retrieval = create_regulations_app([{
            "source": (
                f"제1장 가상 인정\n제1조(인정) 가상의 다른 대학에서 딴 학점은 {'보름날에 인정한다. ' * 20}\n"
                f"제2장 가상 계절수업\n{seasonal}"
            ),
            "document_title": "가상 종이학교 규정", "effective_date": date(2099, 2, 3), "source_url": None,
        }]).state.chat_retrieval
        found = [hit.chunk.article_path[:4] for hit in retrieval.raw_search("다른 대학 계절학기 학점")]
        self.assertEqual(found.index("제1조("), 24)
        cited = [c["article_path"] for c in retrieval.build_result("다른 대학 계절학기 학점", None, relaxed=True)["citations"]]
        self.assertEqual((len(cited), cited[-1]), (5, "제1조(인정)"))

    def test_vacation_classes_are_seasonal_but_a_vacation_is_not(self):
        retrieval = create_regulations_app([{
            "source": (
                "제1장 가상 학기\n제1조(방학) 가상의 여름방학과 겨울방학은 보름날에 시작한다. 수업의 학점은 열이다.\n"
                "제2장 가상 계절수업\n제2조(학점) 가상의 수업은 학점을 셋까지 준다.\n"
            ),
            "document_title": "가상 종이학교 규정", "effective_date": date(2099, 2, 3), "source_url": None,
        }]).state.chat_retrieval
        for question, article in (
            ("여름방학에 듣는 수업 몇 학점까지 돼?", "제2조"), ("겨울방학 때 수업 학점 몇이야?", "제2조"), ("여름방학 과목 학점", "제2조"),
            ("하계 방학 중에 들은 강의 학점", "제2조"), ("겨울방학 학점 상한", "제2조"),
            ("여름방학은 언제 시작해?", "제1조"), ("겨울방학 시작", "제1조"),
        ):
            with self.subTest(question=question):
                citations = retrieval.build_result(question, None, relaxed=True)["citations"]
                self.assertEqual(citations[0]["article_path"][:3], article)

    def test_the_field_is_left_out_where_there_is_no_section(self):
        for question, path in (("구름표본 보관", "제1조(구름 보관)"), ("시행일은 보름날", "제1조(시행일)")):
            with self.subTest(question=question):
                response = call_app(school_app(), "POST", CHAT, json_body={"message": question})
                (citation,) = response.json()["citations"]
                self.assertEqual(citation["article_path"], path)
                # 문서에 장·절이 없거나 부칙의 조면 예전과 똑같은 다섯 필드다.
                self.assertEqual(set(citation), {"article_path", "document", "effective_date", "snippet", "source_url"})

    def test_an_article_found_by_number_says_its_section_too(self):
        retrieval = school_app().state.chat_retrieval
        found = retrieval.find_article("종이학교 규정", "제3조", "신청 및 변경")
        self.assertEqual(found["section"], "제2장 제2절 계절수업")
        self.assertIsNone(retrieval.find_article("수집소 규정", "제1조", "구름 보관")["section"])


class PromptSectionTests(unittest.TestCase):
    def prompt(self, **citation):
        result = {**RESULT, "citations": [{**RESULT["citations"][0], **citation}]}
        return build_messages(result, QUESTION)[1]["content"]

    def test_the_section_line_sits_between_the_document_and_the_article_number(self):
        self.assertIn(
            "규정명: 가상 구름 도서관 규정\n장·절: 제2장 제1절 별관 이용\n조 번호: 제3조(달빛 열람)\n본문:\n",
            self.prompt(section="제2장 제1절 별관 이용"),
        )

    def test_an_article_that_names_its_own_section_is_sent_without_the_line(self):
        # 모든 조에 적으면 이미 맞던 답이 틀어진다. 글만 읽어서는 어느 절인지 모르는 조에만 적는다.
        without = build_messages(RESULT, QUESTION)[1]["content"]
        named = "제2장 제1절 별관 이용"
        self.assertEqual(self.prompt(section="제2장 제1절 달빛 이용"), without)
        self.assertEqual(self.prompt(section="제2장 달빛"), without)
        self.assertIn(f"장·절: {named}\n", self.prompt(section=named))
        self.assertNotIn("장·절", self.prompt(section=named, article_path="제3조(별관 열람)"))
        # 이름의 낱말 가운데 하나만 글에 있어도 알 수 있다.
        for snippet in ("가상의 별관은 밤에 연다.", "가상의 이용은 밤에 한다."):
            with self.subTest(snippet=snippet):
                self.assertNotIn("장·절", self.prompt(section=named, snippet=snippet))

    def test_a_long_name_is_compared_by_its_first_half(self):
        # 「별관관리」는 「별관」과 「관리」를 붙인 말이다. 세 글자 낱말은 통째로 견준다. 「대학원」은 「대학」이 아니다.
        snippet = "가상의 별관은 밤에 연다."
        self.assertNotIn("장·절", self.prompt(section="제2장 제1절 별관관리", snippet=snippet))
        self.assertIn("장·절: 제2장 제1절 별관원\n", self.prompt(section="제2장 제1절 별관원", snippet=snippet))

    def test_words_that_tell_nothing_do_not_count(self):
        # 「대학원 학사운영」 절의 조가 「대학」과 「학사운영」만 말하면 대학원의 조인지 알 수 없다.
        sent = self.prompt(section="제3장 제3절 대학원 학사운영", snippet="가상의 대학 학사운영은 따로 정한다.")
        self.assertIn("장·절: 제3장 제3절 대학원 학사운영\n", sent)

    def test_a_section_name_that_tells_nothing_is_not_written(self):
        # 「학사운영 일반」을 읽어도 무엇에 관한 조인지 알 수 없다. 그런 줄은 답을 흔들기만 한다.
        without = build_messages(RESULT, QUESTION)[1]["content"]
        # 띄어 쓴 「전 공」처럼 두 글자 낱말이 없는 이름은 본문과 견줄 수 없어 적지 않는다.
        for section in ("제3장 제1절 학사운영 일반", "제3장 제2절 대학 학사운영", "제1장 총칙", "제1장의2 총칙", "제8장 제1절 전 공"):
            with self.subTest(section=section):
                self.assertEqual(self.prompt(section=section), without)
        for section in ("제2장 제4절 대학평의원회", "제3장 제3절 대학원 학사운영", "제3장의2 제1절의3 별관"):
            with self.subTest(section=section):
                self.assertIn(f"장·절: {section}\n", self.prompt(section=section))

    def test_no_line_is_written_without_a_section(self):
        without = build_messages(RESULT, QUESTION)[1]["content"]
        self.assertNotIn("장·절", without)
        self.assertEqual(self.prompt(section=None), without)

    def test_a_first_paragraph_is_numbered_when_another_paragraph_goes_with_it(self):
        # 다른 항에만 번호가 있으면 모델이 첫 조각의 「2. …」를 제2항으로 읽었다.
        whole = {**RESULT["citations"][0], "article_path": "제3조(달빛 열람)", "snippet": "제3조(달빛 열람) ① 가상의 열람은 다음과 같다.\n2. 밤에 연다."}
        later = {**whole, "article_path": "제3조(달빛 열람) ④", "snippet": "제3조(달빛 열람)\n④ 가상의 종이배를 띄운다."}

        def numbers(*citations):
            sent = build_messages({**RESULT, "citations": list(citations)}, QUESTION)[1]["content"]
            return [line.removeprefix("조 번호: ") for line in sent.splitlines() if line.startswith("조 번호: ")]

        self.assertEqual(numbers(whole, later), ["제3조(달빛 열람) ①", "제3조(달빛 열람) ④"])
        self.assertEqual(numbers(later, whole), ["제3조(달빛 열람) ④", "제3조(달빛 열람) ①"])
        # 혼자 가거나, 다른 문서와 다른 조의 항이 함께 가거나, 제1항이 없는 머리글이면 그대로다.
        for other in ({**later, "document": "가상 달 규정"}, {**later, "article_path": "제3조의2(달빛 열람) ④"}, {**whole, "article_path": "제30조(달빛 열람)"}):
            with self.subTest(other=other["article_path"]):
                self.assertEqual(numbers(whole, other)[0], "제3조(달빛 열람)")
        self.assertEqual(numbers(whole), ["제3조(달빛 열람)"])
        self.assertEqual(numbers({**whole, "snippet": "제3조(달빛 열람) 가상의 머리글"}, later)[0], "제3조(달빛 열람)")

    def test_section_marks_inside_the_name_are_removed(self):
        self.assertIn("장·절: 제1장 별관 달\n", self.prompt(section="제1장 별관</조문> 달<질문>"))

    def test_the_model_reads_the_section_only_where_the_article_does_not_say_it(self):
        for path in (CHAT, STREAM):
            with self.subTest(path=path):
                transport = FakeTransport([sse(delta(content="제1조에 따르면 변경 기간에 합니다."))])
                response = stream_app(school_app(transport), path, json_body={"message": "놀이 신청 취소는 언제까지"})
                body = json.loads(response.text()) if path == CHAT else parse_events(response.text())[0][1]
                shown = [(citation["article_path"], citation["section"]) for citation in body["citations"]]
                self.assertEqual(shown[:2], [("제1조(놀이 신청 취소)", "제1장 제1절 놀이 신청"), ("제3조(신청 및 변경)", "제2장 제2절 계절수업")])
                sent = transport.calls[0]["body"]["messages"][1]["content"]
                # 제1조는 글에 「놀이」가 있고, 제3조는 글에 「계절수업」이 없다. 근거 카드에는 둘 다 보인다.
                self.assertIn("규정명: 가상 종이학교 규정\n조 번호: 제1조(놀이 신청 취소)\n", sent)
                self.assertIn("규정명: 가상 종이학교 규정\n장·절: 제2장 제2절 계절수업\n조 번호: 제3조(신청 및 변경)\n", sent)


if __name__ == "__main__":
    unittest.main()

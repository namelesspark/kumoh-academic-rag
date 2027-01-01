"""학생에게 권할 질문(GET /api/v1/question-picks)이 학적 기록에 맞고, 권한 질문에 정말 답이 나오는지 확인한다.

접수 담당이 엉뚱한 창구로 보내지 않는지 보는 일이다. 기록 질문은 네 언어에서 모두 내 기록으로 답해야 하고,
규정 질문은 내 기록 답으로 새지 않아야 한다. 모든 학생과 기록은 가상이다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_question_picks
"""

import json
import re
import sys
import unittest
from datetime import date
from pathlib import Path
from typing import get_args

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.tests.asgi_harness import call_app
from app.main import VALIDATION_ERROR_MESSAGE, create_app
from app.services.academic_calendar import ACADEMIC_CALENDAR
from app.services.demo_login import DEMO_ACCOUNTS
from app.services.graduation_rules import UNKNOWN_STUDENT_MESSAGE
from app.services.localize import Lang
from app.services.question_picks import FOR_GUESTS, PICK_WORDS, QUESTIONS, recommend
from app.services.record_answer import build_record_answer
from app.services.record_questions import read_question
from app.services.student_record import build_student_record


STUDENT_IDS = tuple(account[2] for account in DEMO_ACCOUNTS)
LANGS = get_args(Lang)
HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
TODAY = date(2026, 12, 28)
# 기록 질문이 돌려줘야 할 답의 주제.
TOPICS = {
    "warning": "warning", "retake": "required_courses", "gpa": "grades", "required": "required_courses", "credits": "credits",
    "next_term": "required_courses", "strength": "required_courses", "mileage": "extracurricular", "graduation": "graduation", "grades": "grades",
}
# 학생마다 권할 질문과 까닭. 성적표와 졸업 요건 진단을 보고 손으로 적었다.
EXPECTED = {
    "demo-d02": [("mileage", "비교과 마일리지 20점 부족"), ("graduation", "졸업까지 2가지 남음"), ("grades", "지난 학기 평점평균 2.97")],
    "demo-d03": [("credits", "졸업까지 46학점"), ("tuition", "다음이 9학기째"), ("thesis", "졸업논문 남음"), ("graduation", "졸업까지 3가지 남음"), ("grades", "지난 학기 평점평균 2.75")],
    "demo-d04": [("mileage", "비교과 마일리지 120점 부족"), ("graduation", "졸업까지 1가지 남음"), ("grades", "지난 학기 평점평균 3.29")],
    "demo-d05": [("next_term", "2월 15일 수강신청 시작"), ("strength", "프로그래밍·알고리즘 평점평균 3.88"), ("mileage", "비교과 마일리지 480점 부족"), ("double_major", "밀린 과목 없음"), ("graduation", "졸업까지 5가지 남음"), ("grades", "지난 학기 평점평균 3.67")],
    "demo-d06": [("retake", "F로 남은 필수 과목 1개"), ("next_term", "2월 15일 수강신청 시작"), ("strength", "웹·앱 평점평균 2.75"), ("mileage", "비교과 마일리지 690점 부족"), ("graduation", "졸업까지 5가지 남음"), ("grades", "지난 학기 평점평균 2.50")],
    "demo-d07": [("required", "밀린 전공필수 3과목"), ("next_term", "2월 15일 수강신청 시작"), ("strength", "웹·앱 평점평균 4.00"), ("mileage", "비교과 마일리지 360점 부족"), ("graduation", "졸업까지 5가지 남음"), ("grades", "지난 학기 평점평균 3.83")],
    "demo-d08": [("warning", "학사경고 2회 연속"), ("retake", "F로 남은 필수 과목 2개"), ("gpa", "졸업 기준보다 0.13 낮은 평점평균"), ("next_term", "2월 15일 수강신청 시작"), ("strength", "웹·앱 평점평균 2.25"),
                 ("mileage", "비교과 마일리지 880점 부족"), ("graduation", "졸업까지 6가지 남음"), ("grades", "지난 학기 평점평균 1.50")],
}


class RecommendTest(unittest.TestCase):
    def test_every_student_gets_the_questions_their_record_calls_for(self):
        self.assertEqual(set(EXPECTED), set(STUDENT_IDS))
        for student_id, expected in EXPECTED.items():
            with self.subTest(student=student_id):
                self.assertEqual([(item.id, item.reason) for item in recommend(student_id, TODAY)], expected)
                self.assertGreaterEqual(len(expected), 3)

    def test_the_language_changes_the_words_and_never_the_choice(self):
        for student_id in (None, *STUDENT_IDS):
            korean = recommend(student_id, TODAY)
            for lang in LANGS[1:]:
                with self.subTest(student=student_id, lang=lang):
                    picks = recommend(student_id, TODAY, lang)
                    self.assertEqual([(item.id, item.source) for item in picks], [(item.id, item.source) for item in korean])
                    for item in picks:
                        self.assertIsNone(HANGUL.search(item.question + (item.reason or "")), item)
                        self.assertNotIn("{", item.question + (item.reason or ""))

    def test_a_question_about_the_record_is_answered_from_the_record_in_every_language(self):
        for student_id in STUDENT_IDS:
            for lang in LANGS:
                for item in recommend(student_id, TODAY, lang):
                    if item.source != "record":
                        continue
                    with self.subTest(student=student_id, lang=lang, question=item.question):
                        asked = read_question(item.question)
                        self.assertIsNotNone(asked)
                        self.assertEqual(asked.topic, TOPICS[item.id])
                        answer = build_record_answer(asked, item.question, student_id, None, lang=lang)
                        self.assertTrue(answer["answered"] and answer["answer"].strip())
                        self.assertEqual(answer["record"]["topic"], TOPICS[item.id])

    def test_a_question_about_the_rules_never_turns_into_a_record_answer(self):
        # 앞에 내 기록을 물었더라도 규정 질문은 규정에서 찾는다.
        for key, question in QUESTIONS.items():
            if question.source != "rule":
                continue
            for lang in LANGS:
                text = PICK_WORDS(question.text, lang)
                with self.subTest(question=text):
                    self.assertIsNone(read_question(text))
                    self.assertIsNone(read_question(text, [PICK_WORDS(QUESTIONS["graduation"].text, lang)]))

    def test_questions_hold_no_personal_numbers(self):
        # 규정 질문은 AI로 가고 이어 묻기는 앞 질문도 함께 보낸다. 「9학기 이상」은 규정에 적힌 말이다.
        for key, question in QUESTIONS.items():
            with self.subTest(question=question.text):
                self.assertEqual(re.findall(r"\d+", question.text), ["9"] if key == "tuition" else [])
                self.assertLessEqual(len(question.text), 40)

    def test_a_guest_gets_questions_that_fit_anyone_without_a_reason(self):
        picks = recommend(None, TODAY)
        self.assertEqual([item.id for item in picks], list(FOR_GUESTS))
        self.assertEqual({item.source for item in picks}, {"rule"})
        self.assertEqual({item.reason for item in picks}, {None})

    def test_the_registration_date_shows_only_while_it_helps(self):
        def tag(day, student="demo-d05"):
            return next(item.reason for item in recommend(student, day) if item.id == "next_term")

        self.assertEqual(tag(date(2026, 12, 16)), "졸업까지 4학기")
        self.assertEqual(tag(date(2026, 12, 17)), "2월 15일 수강신청 시작")
        self.assertEqual(tag(date(2027, 2, 14)), "2월 15일 수강신청 시작")
        self.assertEqual(tag(date(2027, 2, 15)), "2월 16일까지 수강신청")
        self.assertEqual(tag(date(2027, 2, 16)), "2월 16일까지 수강신청")
        self.assertEqual(tag(date(2027, 2, 17)), "졸업까지 4학기")
        # 날짜는 학사 일정표의 것이다. 지어내지 않는다.
        third = next(event for event in ACADEMIC_CALENDAR[(2027, 1)] if event.audience == "수강신청 (2·3학년)")
        self.assertEqual((third.starts_on, third.ends_on), (date(2027, 2, 15), date(2027, 2, 16)))

    def test_students_past_the_fourth_year_get_no_registration_date(self):
        # 9학기째 학생이 어느 날 신청하는지는 일정표에 없다.
        for student_id in ("demo-d02", "demo-d03", "demo-d04"):
            self.assertNotIn("next_term", [item.id for item in recommend(student_id, TODAY)])

    def test_the_numbers_are_the_ones_on_the_record_screen(self):
        for student_id in STUDENT_IDS:
            record = build_student_record(student_id)
            reasons = {item.id: item.reason for item in recommend(student_id, TODAY)}
            short = {item.key: item for item in record.shortages}
            with self.subTest(student=student_id):
                if "mileage" in reasons:
                    self.assertIn(short["extracurricular"].missing_text, reasons["mileage"])
                if "credits" in reasons:
                    self.assertIn(short["total_credits"].missing_text, reasons["credits"])
                if "graduation" in reasons:
                    self.assertIn(f"{len(record.shortages)}가지", reasons["graduation"])
                self.assertEqual("warning" in reasons, record.warning.status == "current")


class EndpointTest(unittest.TestCase):
    def get(self, query):
        app = create_app()

        async def with_query(scope, receive, send):
            await app({**scope, "query_string": query}, receive, send)

        return call_app(with_query, "GET", "/api/v1/question-picks")

    def test_it_answers_students_and_guests_and_is_never_kept(self):
        for query, count in ((b"student_id=demo-d08", 8), (b"student_id=demo-d08&lang=hi", 8), (b"", 3), (b"lang=en", 3)):
            with self.subTest(query=query):
                response = self.get(query)
                self.assertEqual((response.status, response.headers["cache-control"]), (200, "no-store"))
                picks = response.json()["picks"]
                self.assertEqual(len(picks), count)
                self.assertEqual({tuple(item) for item in picks}, {("id", "question", "reason", "source")})

    def test_an_unknown_student_or_language_gets_a_fixed_message(self):
        unknown = self.get(b"student_id=20261234")
        self.assertEqual((unknown.status, unknown.json()), (404, {"detail": UNKNOWN_STUDENT_MESSAGE}))
        wrong = self.get(b"student_id=demo-d08&lang=ja")
        self.assertEqual((wrong.status, wrong.json()), (400, {"detail": VALIDATION_ERROR_MESSAGE}))


if __name__ == "__main__":
    unittest.main()

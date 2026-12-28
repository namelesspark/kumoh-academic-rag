"""과목별 졸업 진단이 손으로 계산한 답과 같은지 확인한다.

채점 기준표를 들고 답안지를 다시 채점해 보는 것과 같다. 작은 가상 이수 내역을 만들어 규칙을 하나씩 확인하고,
목록에 올린 가상 학생 넷(D05~D08)의 결과는 값을 적어 두어 기록이 실수로 바뀌면 알아차리게 한다.
기대값은 교육과정표와 성적을 보고 손으로 계산해 적었다. 모든 기록은 가상이고 실제 학생과 관계가 없다.
"""

import random
import sys
import unittest
from datetime import date
from itertools import permutations
from pathlib import Path

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.tests.asgi_harness import call_app
from app.main import create_app
from app.schemas import graduation_demo as schema
from app.schemas.graduation_demo import GraduationDemoResponse
from app.services import curriculum_ce as curriculum
from app.services.course_diagnosis import (
    COURSE_HISTORIES,
    COURSE_SCENARIOS,
    D05,
    D06,
    D07,
    D08,
    CourseHistory,
    Taken,
    diagnose,
)
from app.services.demo_login import DEMO_ACCOUNTS, match_demo_account
from app.services.elective_courses import ELECTIVES


SCOPE = "컴퓨터공학전공 2025학년도 이후 입학자 기준"
SOURCE_TITLE = "2026학년도 교육과정 운영기준 및 편성표 · 컴퓨터공학전공"
SOURCE_URL = "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?articleNo=573575&mode=view"
OTHER_REASON = "졸업논문과 비교과는 이 표에서 판정하지 않습니다. 비교과 점수는 학적 정보에서 따로 셉니다."
NO_PATH = "세 가지 가운데 하나를 채워야 합니다."
NEED_BASIC = "기본전공(40학점, 필수 10과목)을 함께 채워야 합니다."
# 응답의 묶음과 세부 항목: (묶음 id, 이름, 세부 항목 id).
LAYOUT = (
    ("total_credits", "학점",
     ("credits_total", "general_basic", "general_foundation", "general_elective", "basic_major")),
    ("course_requirements", "필수 과목",
     ("general_basic_courses", "general_foundation_courses", "major_required_courses")),
    ("major_paths", "전공 이수요건(기본전공과 함께 하나)", ("total_major", "system_software", "application_software")),
    ("other", "그 밖의 요건", ("thesis_extracurricular",)),
)
# 필수 과목 묶음과 그 안의 과목 순서.
SECTIONS = (
    ("general_basic", "기초교양 필수", ("LA0299", "LA0366", "LA0365")),
    ("general_foundation", "학문기초 필수", ("LA0500", "LA0514", "LA0515", "LA0513")),
    ("major_required", "전공필수",
     ("GA3001", "GA3044", "GA3005", "GA3006", "GA3011", "GA3012", "GA3015", "GA3020", "GA3028", "GA3033")),
)
# 필수 과목의 편성 학기 (학년, 학기).
PLANNED = {
    "LA0299": (1, 1), "LA0366": (1, 1), "LA0500": (1, 1), "LA0514": (1, 1),
    "LA0365": (1, 2), "LA0515": (1, 2), "LA0513": (1, 2), "GA3001": (1, 2), "GA3044": (1, 2),
    "GA3005": (2, 1), "GA3006": (2, 1), "GA3011": (2, 2), "GA3012": (2, 2), "GA3015": (2, 2),
    "GA3020": (3, 1), "GA3028": (3, 2), "GA3033": (4, 1),
}
GENERAL_REQUIRED = SECTIONS[0][2] + SECTIONS[1][2]   # 일곱 과목 20학점
MAJOR_REQUIRED = SECTIONS[2][2]                      # 열 과목 29학점
# 기본전공 과목 가운데 3학점인 열일곱 과목(51학점). 2학점인 컴퓨터공학입문(GA3044)만 뺐다.
BASIC_THREE = (
    "GA3001", "GA3002", "GA3003", "GA3004", "GA3005", "GA3006", "GA3009", "GA3010", "GA3011",
    "GA3012", "GA3015", "GA3016", "GA3020", "GA3028", "GA3033", "GA3039", "GA3043",
)
# 기본전공의 선택 과목 여덟(24학점)과, 기본전공을 채우는 묶음 하나: 전공필수 열 과목 29학점 + 선택 네 과목 12학점 = 41학점.
BASIC_ELECTIVE = ("GA3002", "GA3003", "GA3004", "GA3010", "GA3039", "GA3009", "GA3016", "GA3043")
BASIC_MAJOR_MET = (*MAJOR_REQUIRED, *BASIC_ELECTIVE[:4])
SYSTEM_CHOICE = ("GA3007", "GA3013", "GA3014", "GA3019", "GA3021")
APPLICATION_CHOICE = ("GA3008", "GA3007", "GA3019", "GA3026", "GA3027")
# 한쪽 심화전공에만 있는 선택 과목.
SYSTEM_ONLY = ("GA3022", "GA3029", "GA3030", "GA3034", "GA3040", "GA3041")
APPLICATION_ONLY = ("GA3018", "GA3023", "GA3024", "GA3025", "GA3031", "GA3032", "GA3036", "GA3037", "GA3038")
# 심화전공 하나를 딱 채우는 묶음: 선택필수 셋 + 선택 다섯 = 24학점, 선택필수 넷 + 선택 다섯 = 27학점.
SYSTEM_TRACK = ("GA3007", "GA3013", "GA3014", *SYSTEM_ONLY[:5])
APPLICATION_TRACK = ("GA3008", "GA3007", "GA3026", "GA3027", *APPLICATION_ONLY[:5])
GRADES = ("A+", "A0", "B+", "B0", "C+", "C0", "D+", "D0", "F")

ENDPOINT = "/api/v1/graduation-demo"
STUDENTS_ENDPOINT = "/api/v1/demo-students"
LOGIN_ENDPOINT = "/api/v1/demo-login"
STUDENTS = [
    {"id": "demo-d02", "label": "가상 학생 D02", "scenario": "졸업 요건에 가까움", "is_fictional": True},
    {"id": "demo-d03", "label": "가상 학생 D03", "scenario": "학점이 많이 남음", "is_fictional": True},
    {"id": "demo-d04", "label": "가상 학생 D04", "scenario": "비교과 점수 부족", "is_fictional": True},
    {"id": "demo-d05", "label": "가상 학생 D05", "scenario": "2학년 · 계획대로", "is_fictional": True},
    {"id": "demo-d06", "label": "가상 학생 D06", "scenario": "2학년 · 재수강 필요", "is_fictional": True},
    {"id": "demo-d07", "label": "가상 학생 D07", "scenario": "2학년 · 필수 밀림", "is_fictional": True},
    {"id": "demo-d08", "label": "가상 학생 D08", "scenario": "2학년 · 학사경고", "is_fictional": True},
]
COURSE_STUDENT_NUMBERS = {
    "20990005": "demo-d05", "20990006": "demo-d06", "20990007": "demo-d07", "20990008": "demo-d08",
}


def took(year, semester, code, grade="A0"):
    return Taken((year, semester), code, grade)


def elective(year, semester, credits, grade="A0"):
    """교육과정표에 없는 교양선택. 코드 없이 학점만 적는다."""
    return Taken((year, semester), None, grade, credits=credits)


def passing(*codes, term=(2025, 1)):
    return tuple(Taken(term, code, "A0") for code in codes)


def history(*taken):
    return CourseHistory("demo-t01", "가상 학생 T01", 2025, tuple(taken))


def run(*taken):
    return diagnose(history(*taken))


def terms_only(count):
    """과목 없이 교양선택 3학점씩만 들은 count개 학기. 2025학년도 1학기부터 차례로 채운다."""
    return tuple(elective(2025 + index // 2, 1 + index % 2, 3) for index in range(count))


def complete_history():
    """교육과정표의 모든 과목을 편성 학기에 A0로 이수하고 교양선택 19학점을 채운 가상 기록."""
    taken = [took(2024 + course.year, course.semester, course.code) for course in curriculum.COURSES.values()]
    return history(*taken, *[elective(2025, 1, 3)] * 5, *[elective(2025, 2, 2)] * 2)


def required_rows(result):
    return {row.code: row for section in result.courses.sections for row in section.courses}


def all_rows(result):
    rows = [row for section in result.courses.sections for row in section.courses]
    return rows + [row for path in result.courses.paths for row in path.courses]


def items(result):
    return {item.id: item for item in result.items}


def details(result):
    return {detail.id: detail for item in result.items for detail in item.details}


def paths(result):
    return {path.id: path for path in result.courses.paths}


def term_rows(result):
    return [(term.label, row.code, row.grade, row.replaced) for term in result.courses.terms for row in term.courses]


def summary(result):
    values = result.courses.summary
    return values.earned_credits, values.gpa, values.behind, values.retake


def amount(detail):
    return detail.status, detail.current, detail.required, detail.shortfall


class RetakeTest(unittest.TestCase):
    def test_later_pass_replaces_an_earlier_fail(self):
        result = run(took(2025, 2, "GA3006", "F"), took(2026, 1, "GA3006", "B+"))

        row = required_rows(result)["GA3006"]
        self.assertEqual((row.status, row.taken, row.grade), ("done", "2026학년도 1학기", "B+"))
        self.assertEqual(term_rows(result), [
            ("2025학년도 2학기", "GA3006", "F", True),
            ("2026학년도 1학기", "GA3006", "B+", False),
        ])
        self.assertEqual([term.credits_earned for term in result.courses.terms], [0, 3])
        # 취소된 F는 평점평균에도 넣지 않는다. 두 학기를 마친 자리라 1학년 필수 과목 아홉이 미이수다.
        self.assertEqual(summary(result), (3, "3.50", 9, 0))

    def test_later_fail_cancels_an_earlier_pass(self):
        result = run(took(2025, 2, "GA3006", "A0"), took(2026, 1, "GA3006", "F"))

        row = required_rows(result)["GA3006"]
        self.assertEqual((row.status, row.taken, row.grade), ("retake", "2026학년도 1학기", "F"))
        self.assertEqual(term_rows(result), [
            ("2025학년도 2학기", "GA3006", "A0", True),
            ("2026학년도 1학기", "GA3006", "F", False),
        ])
        # 앞선 A0의 3학점도 인정하지 않는다.
        self.assertEqual([term.credits_earned for term in result.courses.terms], [0, 0])
        # 두 학기를 마친 자리라 1학년 과목 아홉은 미이수이고, 자료구조는 거기에 넣지 않고 재수강으로 센다.
        self.assertEqual(summary(result), (0, "0.00", 9, 1))
        self.assertIn("자료구조(GA3006)", details(result)["major_required_courses"].shortfall)

    def test_entry_order_does_not_matter_across_terms(self):
        for first_grade, second_grade in (("F", "B+"), ("A0", "F")):
            first, second = took(2025, 2, "GA3006", first_grade), took(2026, 1, "GA3006", second_grade)
            with self.subTest(grades=(first_grade, second_grade)):
                self.assertEqual(run(second, first), run(first, second))

    def test_same_term_later_entry_wins(self):
        passed_last = run(took(2025, 1, "GA3006", "F"), took(2025, 1, "GA3006", "A0"))
        failed_last = run(took(2025, 1, "GA3006", "A0"), took(2025, 1, "GA3006", "F"))

        row = required_rows(passed_last)["GA3006"]
        self.assertEqual((row.status, row.grade), ("done", "A0"))
        self.assertEqual(term_rows(passed_last), [
            ("2025학년도 1학기", "GA3006", "F", True), ("2025학년도 1학기", "GA3006", "A0", False),
        ])
        self.assertEqual(summary(passed_last)[:2], (3, "4.00"))

        row = required_rows(failed_last)["GA3006"]
        self.assertEqual((row.status, row.grade), ("retake", "F"))
        self.assertEqual(term_rows(failed_last), [
            ("2025학년도 1학기", "GA3006", "A0", True), ("2025학년도 1학기", "GA3006", "F", False),
        ])
        self.assertEqual(summary(failed_last)[:2], (0, "0.00"))
        # 같은 학기의 기록 둘은 한 학기로 센다.
        self.assertEqual(passed_last.courses.summary.standing, "1학년 1학기까지 이수")

    def test_three_attempts_keep_only_the_latest_in_any_order(self):
        attempts = (took(2025, 1, "GA3001", "F"), took(2025, 2, "GA3001", "C0"), took(2026, 1, "GA3001", "A0"))
        for order in permutations(attempts):
            with self.subTest(order=[entry.term for entry in order]):
                result = run(*order)
                row = required_rows(result)["GA3001"]
                self.assertEqual((row.status, row.taken, row.grade), ("done", "2026학년도 1학기", "A0"))
                self.assertEqual(term_rows(result), [
                    ("2025학년도 1학기", "GA3001", "F", True),
                    ("2025학년도 2학기", "GA3001", "C0", True),
                    ("2026학년도 1학기", "GA3001", "A0", False),
                ])
                self.assertEqual(summary(result)[:2], (3, "4.00"))

    def test_retake_of_one_course_leaves_other_courses_alone(self):
        result = run(
            took(2025, 1, "GA3001", "F"), took(2025, 1, "GA3002", "B0"),
            took(2025, 2, "GA3001", "A0"), took(2025, 2, "GA3003", "F"),
        )
        self.assertEqual([row[1:] for row in term_rows(result) if row[3]], [("GA3001", "F", True)])
        self.assertEqual([term.credits_earned for term in result.courses.terms], [3, 3])
        # B0 3학점, A0 3학점, F 3학점: (9 + 12 + 0) / 9 = 2.33
        self.assertEqual(summary(result)[:2], (6, "2.33"))

    def test_repeated_elective_credits_are_separate_courses(self):
        result = run(elective(2025, 1, 3), elective(2025, 1, 3), elective(2025, 2, 3, "B0"))
        self.assertFalse(any(row[3] for row in term_rows(result)))
        self.assertEqual(summary(result)[0], 9)
        self.assertEqual(details(result)["general_elective"].current, "9학점")


class GpaTest(unittest.TestCase):
    def gpa(self, *taken):
        return run(*taken).courses.summary.gpa

    def test_each_grade_alone_gives_its_grade_point(self):
        points = ("4.50", "4.00", "3.50", "3.00", "2.50", "2.00", "1.50", "1.00", "0.00")
        for grade, expected in zip(GRADES, points, strict=True):
            with self.subTest(grade=grade):
                self.assertEqual(self.gpa(took(2025, 1, "GA3001", grade)), expected)
                self.assertEqual(self.gpa(elective(2025, 1, 2, grade)), expected)

    def test_empty_history_has_no_gpa(self):
        self.assertIsNone(self.gpa())

    def test_credits_weigh_the_average(self):
        # 3학점 A+와 2학점 C0: (13.5 + 4) / 5 = 3.50. 학점을 따지지 않고 평균하면 3.25다.
        self.assertEqual(self.gpa(took(2025, 1, "GA3001", "A+"), took(2025, 1, "GA3044", "C0")), "3.50")

    def test_final_fail_counts_in_the_average(self):
        self.assertEqual(self.gpa(took(2025, 1, "GA3001", "A0"), took(2025, 1, "GA3002", "F")), "2.00")
        self.assertEqual(self.gpa(elective(2025, 1, 3, "A0"), elective(2025, 1, 3, "F")), "2.00")

    def test_exact_half_rounds_up(self):
        # 3학점 A0, 3학점 B0, 2학점 C0: (12 + 9 + 4) / 8 = 3.125. 반올림하면 3.13이고, 짝수 쪽으로 맞추면 3.12가 된다.
        self.assertEqual(self.gpa(
            took(2025, 1, "GA3001", "A0"), took(2025, 1, "GA3002", "B0"), took(2025, 1, "GA3044", "C0"),
        ), "3.13")
        # 3학점 B0, 3학점 C0, 2학점 B0: (9 + 6 + 6) / 8 = 2.625 → 2.63
        self.assertEqual(self.gpa(
            took(2025, 1, "GA3001", "B0"), took(2025, 1, "GA3002", "C0"), took(2025, 1, "GA3044", "B0"),
        ), "2.63")
        # 교양선택만으로도 같다.
        self.assertEqual(self.gpa(elective(2025, 1, 3, "A0"), elective(2025, 1, 3, "B0"), elective(2025, 1, 2, "C0")), "3.13")

    def test_repeating_decimals_round_to_two_places(self):
        for grades, expected in (
            (("A+", "B+", "B0"), "3.67"),   # 33 / 9 = 3.666…
            (("A0", "A0", "B+"), "3.83"),   # 34.5 / 9 = 3.833…
            (("D0", "F", "F"), "0.33"),     # 3 / 9 = 0.333…
        ):
            with self.subTest(grades=grades):
                taken = [took(2025, 1, code, grade) for code, grade in zip(("GA3001", "GA3002", "GA3003"), grades)]
                self.assertEqual(self.gpa(*taken), expected)

    def test_replaced_attempts_are_left_out_and_electives_are_counted(self):
        # 교양선택 3학점 A+와 재수강한 C0 3학점: (13.5 + 6) / 6 = 3.25. 취소된 F까지 넣으면 2.17이 된다.
        self.assertEqual(self.gpa(
            elective(2025, 1, 3, "A+"), took(2025, 1, "GA3001", "F"), took(2025, 2, "GA3001", "C0"),
        ), "3.25")


class PositionTest(unittest.TestCase):
    def test_standing_and_next_term_follow_the_number_of_terms(self):
        for count, standing, next_term in (
            (0, "이수 내역 없음", ""),
            (1, "1학년 1학기까지 이수", "2025학년도 2학기"),
            (2, "1학년 2학기까지 이수", "2026학년도 1학기"),
            (3, "2학년 1학기까지 이수", "2026학년도 2학기"),
            (4, "2학년 2학기까지 이수", "2027학년도 1학기"),
            (8, "4학년 2학기까지 이수", "2029학년도 1학기"),
        ):
            with self.subTest(terms=count):
                values = run(*terms_only(count)).courses.summary
                self.assertEqual((values.standing, values.next_term), (standing, next_term))
                self.assertEqual(values.required_credits, 130)

    def test_untaken_required_courses_turn_behind_once_their_term_has_passed(self):
        positions = ((0, 0), (1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (3, 2), (4, 1), (4, 2))
        behind_counts = (0, 4, 9, 11, 14, 15, 16, 17, 17)
        for count, position in enumerate(positions):
            with self.subTest(terms=count):
                result = run(*terms_only(count))
                expected = {code: "behind" if planned <= position else "upcoming" for code, planned in PLANNED.items()}
                self.assertEqual({code: row.status for code, row in required_rows(result).items()}, expected)
                self.assertEqual(result.courses.summary.behind, behind_counts[count])
                self.assertEqual(result.courses.summary.retake, 0)
                self.assertTrue(all(row.taken is None and row.grade is None for row in required_rows(result).values()))

    def test_boundary_between_behind_and_upcoming(self):
        # 한 학기를 마치면 1학년 1학기 과목은 미이수, 1학년 2학기 과목은 예정이다.
        rows = required_rows(run(*terms_only(1)))
        self.assertEqual((rows["LA0299"].status, rows["LA0365"].status, rows["GA3001"].status), ("behind", "upcoming", "upcoming"))
        # 세 학기를 마치면 2학년 1학기 과목까지 미이수다.
        rows = required_rows(run(*terms_only(3)))
        self.assertEqual((rows["GA3005"].status, rows["GA3011"].status), ("behind", "upcoming"))
        # 네 학기를 마치면 2학년 2학기 과목까지 미이수이고 3학년 1학기 과목은 예정이다.
        rows = required_rows(run(*terms_only(4)))
        self.assertEqual((rows["GA3011"].status, rows["GA3020"].status), ("behind", "upcoming"))

    def test_position_counts_distinct_terms_not_entries_or_calendar_years(self):
        # 한 학기에 여러 과목을 들어도 한 학기다. F만 받은 학기도 다닌 학기로 센다.
        one = run(took(2025, 1, "GA3001", "F"), took(2025, 1, "GA3002", "F"), elective(2025, 1, 3, "F"))
        self.assertEqual(one.courses.summary.standing, "1학년 1학기까지 이수")
        two = run(took(2025, 1, "LA0299", "F"), took(2025, 2, "LA0299", "F"))
        self.assertEqual(two.courses.summary.standing, "1학년 2학기까지 이수")
        self.assertEqual(required_rows(two)["LA0299"].status, "retake")
        # 한 해를 쉬어도 다닌 학기 수로 자리를 정하고, 다음 학기는 마지막 학기의 다음이다.
        gap = run(elective(2025, 1, 3), elective(2026, 2, 3)).courses.summary
        self.assertEqual((gap.standing, gap.next_term), ("1학년 2학기까지 이수", "2027학년도 1학기"))

    def test_taken_required_course_is_done_or_retake_whatever_the_position(self):
        # 편성 학기(3학년 1학기)보다 먼저 들어도 이수다.
        early = required_rows(run(took(2025, 1, "GA3020", "B0")))["GA3020"]
        self.assertEqual((early.status, early.taken, early.grade), ("done", "2025학년도 1학기", "B0"))
        # F로 남은 과목은 편성 학기가 오지 않았어도 예정이 아니라 재수강이다.
        failed = run(took(2025, 1, "GA3020", "F"))
        self.assertEqual(required_rows(failed)["GA3020"].status, "retake")
        self.assertEqual(summary(failed)[2:], (4, 1))


class PrerequisiteTest(unittest.TestCase):
    TEXT = "소프트웨어프로젝트(GA3011)"   # 창의설계프로젝트1(GA3033)의 선수과목

    def design(self, *taken):
        row = required_rows(run(*taken))["GA3033"]
        return row.status, row.prerequisite, row.prerequisite_met

    def test_untaken_course_shows_its_prerequisite_and_whether_it_is_met(self):
        self.assertEqual(self.design(), ("upcoming", self.TEXT, False))
        self.assertEqual(self.design(took(2025, 1, "GA3011", "B0")), ("upcoming", self.TEXT, True))
        self.assertEqual(self.design(took(2025, 1, "GA3011", "F")), ("upcoming", self.TEXT, False))

    def test_prerequisite_follows_the_retake_rule(self):
        self.assertEqual(self.design(took(2025, 1, "GA3011", "F"), took(2025, 2, "GA3011", "D0")), ("upcoming", self.TEXT, True))
        self.assertEqual(self.design(took(2025, 1, "GA3011", "A0"), took(2025, 2, "GA3011", "F")), ("upcoming", self.TEXT, False))

    def test_passed_course_hides_its_prerequisite(self):
        # 선수과목 기록이 없어도 이미 이수한 과목에는 적지 않는다.
        self.assertEqual(self.design(took(2025, 1, "GA3033", "A0")), ("done", None, None))
        self.assertEqual(self.design(took(2025, 1, "GA3011"), took(2025, 2, "GA3033", "C0")), ("done", None, None))

    def test_failed_course_keeps_showing_its_prerequisite(self):
        self.assertEqual(self.design(took(2025, 1, "GA3011"), took(2025, 2, "GA3033", "F")), ("retake", self.TEXT, True))
        self.assertEqual(self.design(took(2025, 2, "GA3033", "F")), ("retake", self.TEXT, False))

    def test_track_choice_rows_carry_the_prerequisite_too(self):
        text = "자료구조(GA3006)"   # 알고리즘1(GA3019)의 선수과목
        for taken, expected in (
            ((), ("open", text, False)),
            ((took(2025, 1, "GA3006", "C+"),), ("open", text, True)),
            ((took(2025, 1, "GA3006", "F"),), ("open", text, False)),
            ((took(2025, 1, "GA3006"), took(2025, 2, "GA3019", "F")), ("open", text, True)),
            ((took(2025, 1, "GA3006"), took(2025, 2, "GA3019", "B0")), ("done", None, None)),
        ):
            with self.subTest(taken=[(entry.code, entry.grade) for entry in taken]):
                for path in run(*taken).courses.paths[1:]:
                    row = next(row for row in path.courses if row.code == "GA3019")
                    self.assertEqual((row.status, row.prerequisite, row.prerequisite_met), expected, path.id)

    def test_only_courses_in_the_prerequisite_table_show_one(self):
        for sample in (history(), D05, D06, D07, D08, complete_history()):
            with self.subTest(student=sample.label, entries=len(sample.taken)):
                for row in all_rows(diagnose(sample)):
                    listed = row.code in curriculum.PREREQUISITES and row.status != "done"
                    self.assertEqual(row.prerequisite is not None, listed, row.code)
                    self.assertEqual(row.prerequisite_met is not None, listed, row.code)


class ElectiveCreditTest(unittest.TestCase):
    def test_elective_credits_count_in_totals_but_not_as_courses(self):
        result = run(elective(2025, 1, 3, "A0"), elective(2025, 1, 2, "B+"), took(2025, 1, "LA0299", "A0"))

        self.assertEqual(result.courses.summary.earned_credits, 7)
        self.assertEqual(amount(details(result)["credits_total"]), ("short", "7학점", "130학점", "123학점 부족"))
        self.assertEqual(amount(details(result)["general_elective"]), ("short", "5학점", "19학점", "14학점 부족"))
        self.assertEqual(details(result)["general_basic"].current, "2학점")
        # 교양선택은 전공 학점에도, 과목 줄에도 들어가지 않는다.
        self.assertEqual(details(result)["basic_major"].current, "0학점")
        self.assertEqual([path.credits_earned for path in result.courses.paths], [0, 0, 0])
        self.assertEqual([(section.done, section.total) for section in result.courses.sections], [(1, 3), (0, 4), (0, 10)])
        self.assertTrue(all(row.code for row in all_rows(result)))
        # 학기별 내역에는 「교양선택」이라는 이름으로 적힌다.
        term, = result.courses.terms
        self.assertEqual((term.label, term.credits_earned), ("2025학년도 1학기", 7))
        self.assertEqual([row.model_dump() for row in term.courses], [
            {"code": None, "name": "교양선택", "credits": 3, "grade": "A0", "replaced": False},
            {"code": None, "name": "교양선택", "credits": 2, "grade": "B+", "replaced": False},
            {"code": "LA0299", "name": "글쓰기와발표", "credits": 2, "grade": "A0", "replaced": False},
        ])

    def test_failed_elective_earns_nothing(self):
        result = run(elective(2025, 1, 3, "F"), elective(2025, 1, 3, "A0"))
        self.assertEqual(summary(result)[:2], (3, "2.00"))
        self.assertEqual(details(result)["general_elective"].current, "3학점")
        self.assertEqual(result.courses.terms[0].credits_earned, 3)

    def test_nineteen_elective_credits_meet_the_requirement(self):
        for credits, expected in (
            (18, ("short", "18학점", "19학점", "1학점 부족")),
            (19, ("met", "19학점", "19학점", None)),
            (22, ("met", "22학점", "19학점", None)),
        ):
            with self.subTest(credits=credits):
                result = run(*[elective(2025, 1, 3)] * (credits // 3), *[elective(2025, 2, 1)] * (credits % 3))
                self.assertEqual(amount(details(result)["general_elective"]), expected)


class CreditAndCourseGroupTest(unittest.TestCase):
    def test_items_and_details_come_in_a_fixed_order(self):
        for sample in (history(), D05, D06, D07, D08, complete_history()):
            with self.subTest(student=sample.label, entries=len(sample.taken)):
                result = diagnose(sample)
                self.assertEqual(
                    tuple((item.id, item.label, tuple(detail.id for detail in item.details)) for item in result.items),
                    LAYOUT,
                )
                self.assertEqual([path.id for path in result.courses.paths], list(LAYOUT[2][2]))

    def test_ids_inside_items_are_never_reused(self):
        # 묶음의 id와 세부 항목의 id가 겹치면 화면이 id로 줄을 찾을 때 엉뚱한 줄을 집는다.
        for sample in (history(), D05, D06, D07, D08, complete_history()):
            with self.subTest(student=sample.label, entries=len(sample.taken)):
                result = diagnose(sample)
                ids = [item.id for item in result.items] + [detail.id for item in result.items for detail in item.details]
                self.assertEqual(len(ids), 4 + 12)
                self.assertEqual(sorted(ids), sorted(set(ids)))

    def test_empty_history_lists_every_shortfall(self):
        result = run()
        rows, groups = details(result), items(result)

        self.assertEqual(summary(result), (0, None, 0, 0))
        self.assertEqual(result.courses.terms, [])
        self.assertEqual(amount(rows["credits_total"]), ("short", "0학점", "130학점", "130학점 부족"))
        self.assertEqual(amount(rows["general_basic"]), ("short", "0학점", "8학점", "8학점 부족"))
        self.assertEqual(amount(rows["general_foundation"]), ("short", "0학점", "12학점", "12학점 부족"))
        self.assertEqual(amount(rows["general_elective"]), ("short", "0학점", "19학점", "19학점 부족"))
        self.assertEqual(amount(rows["basic_major"]), ("short", "0학점", "40학점", "40학점 부족"))
        self.assertEqual((groups["total_credits"].status, groups["total_credits"].shortfall), ("short", "세부 5건 부족"))

        self.assertEqual(amount(rows["general_basic_courses"]), (
            "short", "0과목", "3과목", "3과목 부족 (글쓰기와발표(LA0299), 디지털문해력(LA0366), 글로벌커뮤니케이션(LA0365))",
        ))
        self.assertEqual(amount(rows["general_foundation_courses"]), (
            "short", "0과목", "4과목", "4과목 부족 (대학수학1(LA0500), 이산수학(LA0514), 확률및통계(LA0515), 선형대수학(LA0513))",
        ))
        self.assertEqual(amount(rows["major_required_courses"]), (
            "short", "0과목", "10과목",
            "10과목 부족 (디지털공학(GA3001), 컴퓨터공학입문(GA3044), 자바프로그래밍(GA3005), 자료구조(GA3006), "
            "소프트웨어프로젝트(GA3011), 인공지능(GA3012), 컴퓨터구조(GA3015), 운영체제(GA3020), "
            "오픈소스프로젝트(GA3028), 창의설계프로젝트1(종합설계)(GA3033))",
        ))
        self.assertEqual([rows[key].label for key in LAYOUT[1][2]], ["기초교양 필수 과목", "학문기초 필수 과목", "전공필수 과목"])
        self.assertEqual(
            (groups["course_requirements"].status, groups["course_requirements"].shortfall), ("short", "세부 3건 부족"),
        )

        self.assertEqual(amount(rows["total_major"]), ("short", "0학점", "70학점", "70학점 부족"))
        self.assertEqual(amount(rows["system_software"]), ("short", "0학점", "24학점", "24학점 부족, 선택필수 3과목 부족"))
        self.assertEqual(amount(rows["application_software"]), ("short", "0학점", "27학점", "27학점 부족, 선택필수 4과목 부족"))
        self.assertEqual((groups["major_paths"].status, groups["major_paths"].shortfall), ("short", NO_PATH))
        self.assertEqual([rows[key].label for key in LAYOUT[0][2]], ["총학점", "기초교양", "학문기초", "교양선택", "기본전공"])

    def test_complete_history_meets_everything_except_other(self):
        result = diagnose(complete_history())

        values = result.courses.summary
        self.assertEqual((values.standing, values.next_term), ("4학년 2학기까지 이수", "2029학년도 1학기"))
        # 교양 필수 20 + 전공 131 + 교양선택 19 = 170학점.
        self.assertEqual(summary(result), (170, "4.00", 0, 0))
        self.assertEqual([item.status for item in result.items], ["met", "met", "met", "needs_check"])
        self.assertEqual([item.shortfall for item in result.items], [None, None, None, None])
        for key, detail in details(result).items():
            if key != "thesis_extracurricular":
                self.assertEqual((detail.status, detail.shortfall), ("met", None), key)
        self.assertEqual(details(result)["basic_major"].current, "53학점")
        self.assertEqual([(section.done, section.total) for section in result.courses.sections], [(3, 3), (4, 4), (10, 10)])
        self.assertEqual({row.status for row in all_rows(result)}, {"done"})
        self.assertEqual(
            [(path.status, path.credits_earned, path.choice_done) for path in result.courses.paths],
            [("met", 131, None), ("met", 45, 5), ("met", 54, 5)],
        )

    def test_total_credits_are_met_at_130(self):
        # 교양 필수 20학점 + 3학점 전공 서른 과목 90학점 = 110학점. 나머지를 교양선택으로 채운다.
        majors = [course.code for course in curriculum.MAJOR_COURSES if course.credits == 3][:30]
        for extra, expected, group in (
            (19, ("short", "129학점", "130학점", "1학점 부족"), ("short", "세부 1건 부족")),
            (20, ("met", "130학점", "130학점", None), ("met", None)),
        ):
            with self.subTest(elective=extra):
                result = run(*passing(*GENERAL_REQUIRED, *majors), elective(2025, 1, extra))
                self.assertEqual(amount(details(result)["credits_total"]), expected)
                self.assertEqual((items(result)["total_credits"].status, items(result)["total_credits"].shortfall), group)

    def test_basic_major_counts_only_basic_major_courses(self):
        # 전공필수 열 과목 29학점 + 기본전공 선택 세 과목 9학점 = 38학점.
        short = run(*passing(*MAJOR_REQUIRED, "GA3002", "GA3003", "GA3004"))
        self.assertEqual(amount(details(short)["basic_major"]), ("short", "38학점", "40학점", "2학점 부족"))
        # 심화전공 과목을 더 들어도 기본전공 학점은 늘지 않는다.
        still_short = run(*passing(*MAJOR_REQUIRED, "GA3002", "GA3003", "GA3004", *SYSTEM_CHOICE))
        self.assertEqual(details(still_short)["basic_major"].current, "38학점")
        self.assertEqual(paths(still_short)["total_major"].credits_earned, 53)
        met = run(*passing(*MAJOR_REQUIRED, "GA3002", "GA3003", "GA3004", "GA3010"))
        self.assertEqual(amount(details(met)["basic_major"]), ("met", "41학점", "40학점", None))

    def test_general_required_credits_and_courses(self):
        result = run(*passing("LA0299", "LA0500", "LA0514"), took(2025, 1, "LA0366", "F"))
        rows = details(result)
        self.assertEqual(amount(rows["general_basic"]), ("short", "2학점", "8학점", "6학점 부족"))
        self.assertEqual(amount(rows["general_foundation"]), ("short", "6학점", "12학점", "6학점 부족"))
        self.assertEqual(amount(rows["general_basic_courses"]), (
            "short", "1과목", "3과목", "2과목 부족 (디지털문해력(LA0366), 글로벌커뮤니케이션(LA0365))",
        ))
        self.assertEqual(amount(rows["general_foundation_courses"]), (
            "short", "2과목", "4과목", "2과목 부족 (확률및통계(LA0515), 선형대수학(LA0513))",
        ))

        result = run(*passing(*GENERAL_REQUIRED))
        rows = details(result)
        self.assertEqual(amount(rows["general_basic"]), ("met", "8학점", "8학점", None))
        self.assertEqual(amount(rows["general_foundation"]), ("met", "12학점", "12학점", None))
        self.assertEqual(amount(rows["general_basic_courses"]), ("met", "3과목", "3과목", None))
        self.assertEqual(amount(rows["general_foundation_courses"]), ("met", "4과목", "4과목", None))
        group = items(result)["course_requirements"]
        self.assertEqual((group.status, group.shortfall), ("short", "세부 1건 부족"))

    def test_sections_list_required_courses_in_table_order(self):
        result = diagnose(D07)
        self.assertEqual(
            tuple((section.id, section.label, tuple(row.code for row in section.courses)) for section in result.courses.sections),
            SECTIONS,
        )
        for section in result.courses.sections:
            self.assertEqual(section.total, len(section.courses))
            self.assertEqual(section.done, sum(row.status == "done" for row in section.courses))
            for row in section.courses:
                course = curriculum.COURSES[row.code]
                year, semester = PLANNED[row.code]
                self.assertEqual((row.name, row.credits, row.planned), (course.name, course.credits, f"{year}학년 {semester}학기"))
        first = result.courses.sections[0].courses[0]
        self.assertEqual(first.model_dump(), {
            "code": "LA0299", "name": "글쓰기와발표", "credits": 2, "planned": "1학년 1학기", "status": "done",
            "taken": "2025학년도 1학기", "grade": "A0", "prerequisite": None, "prerequisite_met": None,
        })

    def test_other_requirements_always_need_a_check(self):
        # 모든 과목을 이수한 기록에도 졸업논문·비교과는 판정하지 않았다고 적는다.
        for sample in (history(), D05, complete_history()):
            with self.subTest(student=sample.label, entries=len(sample.taken)):
                other = diagnose(sample).items[-1]
                self.assertEqual(
                    other.model_dump(exclude={"basis", "details"}),
                    {"id": "other", "label": "그 밖의 요건", "status": "needs_check", "current": None,
                     "required": None, "shortfall": None, "reason": OTHER_REASON},
                )
                detail, = other.details
                self.assertEqual(
                    detail.model_dump(exclude={"basis"}),
                    {"id": "thesis_extracurricular", "label": "졸업논문·비교과", "status": "needs_check", "current": None,
                     "required": None, "shortfall": None, "reason": OTHER_REASON},
                )

    def test_every_basis_names_the_scope_and_its_page(self):
        result = diagnose(D06)
        pages = {
            "total_credits": "403", "course_requirements": None, "major_paths": "403", "other": None,
            "thesis_extracurricular": None,
            **dict.fromkeys(LAYOUT[0][2], "403"),
            "general_basic_courses": "404", "general_foundation_courses": "404", "major_required_courses": "408",
            "total_major": "403", "system_software": "409", "application_software": "409",
        }
        found = [(item.id, item.basis) for item in result.items]
        found += [(detail.id, detail.basis) for item in result.items for detail in item.details]
        found += [(f"{section.id}_courses", section.basis) for section in result.courses.sections]
        found += [(path.id, path.basis) for path in result.courses.paths]
        self.assertEqual(len(found), 4 + 12 + 3 + 3)
        for key, basis in found:
            with self.subTest(key=key):
                self.assertEqual(basis.applied_rule, SCOPE)
                if pages[key] is None:
                    self.assertEqual((basis.source_title, basis.source_url, basis.checked_on), (None, None, None))
                else:
                    self.assertEqual(
                        (basis.source_title, basis.source_url, basis.checked_on),
                        (f"{SOURCE_TITLE} {pages[key]}쪽", SOURCE_URL, date(2026, 11, 13)),
                    )

    def test_profile_copies_the_history_and_is_marked_fictional(self):
        result = diagnose(CourseHistory("demo-t09", "가상 학생 T09", 2025, ()))
        self.assertEqual(result.profile.model_dump(), {
            "id": "demo-t09", "label": "가상 학생 T09", "department": "컴퓨터공학전공", "admission_year": 2025,
            "admission_type": "일반 신입학", "track": "주전공 단일", "is_fictional": True,
        })
        self.assertIsNone(result.biskit_recommendations)


class MajorPathTest(unittest.TestCase):
    def path(self, result, key):
        path, detail = paths(result)[key], details(result)[key]
        # 길과 세부 항목은 같은 판정을 두 군데에 적은 것이다.
        self.assertEqual(
            (detail.status, detail.current, detail.required, detail.label),
            (path.status, f"{path.credits_earned}학점", f"{path.credits_required}학점", path.label),
        )
        return path.status, path.credits_earned, path.choice_done, detail.shortfall, detail.reason

    def group(self, result):
        item = items(result)["major_paths"]
        return item.status, item.shortfall

    def test_total_major_path_is_met_at_70_credits(self):
        # 3학점 전공 스물세 과목은 69학점이다. 2학점인 컴퓨터공학입문을 더하면 71학점이 된다.
        codes = (*BASIC_THREE, *APPLICATION_ONLY[:6])
        short = run(*passing(*codes))
        self.assertEqual(self.path(short, "total_major"), ("short", 69, None, "1학점 부족", None))
        self.assertEqual(self.group(short), ("short", NO_PATH))

        met = run(*passing(*codes, "GA3044"))
        self.assertEqual(self.path(met, "total_major"), ("met", 71, None, None, None))
        # 심화전공은 어느 쪽도 채우지 못했지만 한 길을 채웠고, 기본전공 과목 열여덟(53학점)도 모두 들었으므로 요건은 충족이다.
        self.assertEqual(self.path(met, "system_software"), ("short", 0, 0, "24학점 부족, 선택필수 3과목 부족", "선택필수 0/3과목"))
        self.assertEqual(self.path(met, "application_software"), ("short", 18, 0, "9학점 부족, 선택필수 4과목 부족", "선택필수 0/4과목"))
        self.assertEqual(details(met)["basic_major"].current, "53학점")
        self.assertEqual(self.group(met), ("met", None))
        path = paths(met)["total_major"]
        self.assertEqual(
            (path.label, path.credits_required, path.choice_required, path.courses), ("총 전공 70학점", 70, None, []),
        )

    def test_system_software_path_needs_24_credits_and_three_choice_courses(self):
        # 선택필수 세 과목 9학점 + 선택 다섯 과목 15학점 = 24학점.
        result = run(*passing(*SYSTEM_TRACK))
        self.assertEqual(self.path(result, "system_software"), ("met", 24, 3, None, "선택필수 3/3과목"))
        self.assertEqual(self.path(result, "total_major"), ("short", 24, None, "46학점 부족", None))
        # 데이터베이스(GA3007)는 응용소프트웨어의 선택필수이기도 하다.
        self.assertEqual(self.path(result, "application_software"), ("short", 3, 1, "24학점 부족, 선택필수 3과목 부족", "선택필수 1/4과목"))
        # 길 하나는 채웠지만 기본전공 과목이 없어 묶음은 부족이다(MajorRequirementGroupTest).
        self.assertEqual(self.group(result), ("short", NEED_BASIC))
        path = paths(result)["system_software"]
        self.assertEqual((path.label, path.credits_required, path.choice_required), ("시스템소프트웨어 심화전공", 24, 3))

    def test_track_with_enough_credits_but_too_few_choice_courses_stays_short(self):
        # 선택필수 두 과목 6학점 + 선택 여섯 과목 18학점 = 24학점. 학점은 찼지만 선택필수가 한 과목 모자란다.
        result = run(*passing("GA3013", "GA3014", *SYSTEM_ONLY))
        self.assertEqual(self.path(result, "system_software"), ("short", 24, 2, "선택필수 1과목 부족", "선택필수 2/3과목"))
        self.assertEqual(self.group(result), ("short", NO_PATH))
        # 선택 과목을 더 들어 학점이 넘쳐도 그대로다.
        more = run(*passing("GA3013", "GA3014", *SYSTEM_ONLY, "GA3017", "GA3035", "GA3042"))
        self.assertEqual(self.path(more, "system_software"), ("short", 33, 2, "선택필수 1과목 부족", "선택필수 2/3과목"))
        # 선택필수 한 과목을 더 들으면 충족이다.
        met = run(*passing("GA3013", "GA3014", "GA3021", *SYSTEM_ONLY))
        self.assertEqual(self.path(met, "system_software"), ("met", 27, 3, None, "선택필수 3/3과목"))

    def test_track_with_enough_choice_courses_but_too_few_credits_stays_short(self):
        result = run(*passing("GA3007", "GA3013", "GA3014", *SYSTEM_ONLY[:4]))
        self.assertEqual(self.path(result, "system_software"), ("short", 21, 3, "3학점 부족", "선택필수 3/3과목"))
        both = run(*passing("GA3013", "GA3014", SYSTEM_ONLY[0]))
        self.assertEqual(self.path(both, "system_software"), ("short", 9, 2, "15학점 부족, 선택필수 1과목 부족", "선택필수 2/3과목"))

    def test_application_software_path_needs_27_credits_and_four_choice_courses(self):
        # 선택필수 네 과목 12학점 + 선택 다섯 과목 15학점 = 27학점.
        met = run(*passing(*APPLICATION_TRACK))
        self.assertEqual(self.path(met, "application_software"), ("met", 27, 4, None, "선택필수 4/4과목"))
        # 데이터베이스(GA3007)와 소프트웨어공학(GA3026)은 시스템소프트웨어 과목이기도 하다.
        self.assertEqual(self.path(met, "system_software"), ("short", 6, 1, "18학점 부족, 선택필수 2과목 부족", "선택필수 1/3과목"))
        self.assertEqual(self.group(met), ("short", NEED_BASIC))
        path = paths(met)["application_software"]
        self.assertEqual((path.label, path.credits_required, path.choice_required), ("응용소프트웨어 심화전공", 27, 4))

        # 선택필수 세 과목 9학점 + 선택 여섯 과목 18학점 = 27학점. 선택필수가 한 과목 모자란다.
        few_choice = run(*passing("GA3008", "GA3026", "GA3027", *APPLICATION_ONLY[:6]))
        self.assertEqual(self.path(few_choice, "application_software"), ("short", 27, 3, "선택필수 1과목 부족", "선택필수 3/4과목"))
        self.assertEqual(self.group(few_choice), ("short", NO_PATH))
        few_credits = run(*passing("GA3008", "GA3007", "GA3026", "GA3027", *APPLICATION_ONLY[:4]))
        self.assertEqual(self.path(few_credits, "application_software"), ("short", 24, 4, "3학점 부족", "선택필수 4/4과목"))

    def test_failed_choice_course_does_not_count_until_it_is_passed(self):
        taken = (*passing("GA3007", "GA3013", *SYSTEM_ONLY), took(2025, 2, "GA3014", "F"))
        failed = run(*taken)
        self.assertEqual(self.path(failed, "system_software"), ("short", 24, 2, "선택필수 1과목 부족", "선택필수 2/3과목"))

        passed = run(*taken, took(2026, 1, "GA3014", "C0"))
        self.assertEqual(self.path(passed, "system_software"), ("met", 27, 3, None, "선택필수 3/3과목"))

    def test_failed_choice_course_stays_open_and_shows_its_grade(self):
        # 골라 듣는 과목은 들었지만 F여도 「재수강 필요」로 적지 않는다. open으로 두고 들은 학기와 성적 F를 그대로 보인다.
        for taken, term_label in (
            ((took(2025, 2, "GA3007", "F"),), "2025학년도 2학기"),
            # 이수했던 과목을 다시 들어 F를 받아도 같다.
            ((took(2025, 1, "GA3007", "B0"), took(2026, 1, "GA3007", "F")), "2026학년도 1학기"),
        ):
            with self.subTest(attempts=len(taken)):
                result = run(*taken)
                # 데이터베이스(GA3007)는 두 심화전공 모두의 선택필수다.
                for path in result.courses.paths[1:]:
                    row = next(row for row in path.courses if row.code == "GA3007")
                    self.assertEqual((row.status, row.taken, row.grade), ("open", term_label, "F"), path.id)
                    self.assertEqual((path.credits_earned, path.choice_done), (0, 0), path.id)
                # 필수 과목이 아니므로 요약의 재수강 필요 수에는 넣지 않는다.
                self.assertEqual(result.courses.summary.retake, 0)
                self.assertNotIn("retake", {row.status for row in all_rows(result)})

    def test_choice_rows_are_done_or_open_in_table_order(self):
        for taken in ((), terms_only(8)):
            result = run(*taken)
            self.assertEqual([row.code for row in paths(result)["system_software"].courses], list(SYSTEM_CHOICE))
            self.assertEqual([row.code for row in paths(result)["application_software"].courses], list(APPLICATION_CHOICE))
            # 편성 학기가 지나도 골라 듣는 과목은 미이수로 적지 않는다.
            self.assertEqual({row.status for path in result.courses.paths for row in path.courses}, {"open"})
        result = run(*passing("GA3007", "GA3019"))
        self.assertEqual(
            [row.status for row in paths(result)["system_software"].courses], ["done", "open", "open", "done", "open"],
        )
        self.assertEqual(
            [row.status for row in paths(result)["application_software"].courses], ["open", "done", "done", "open", "open"],
        )

    def test_shared_courses_count_for_both_tracks_and_other_courses_for_neither(self):
        # 데이터베이스·알고리즘1은 양쪽의 선택필수, 웹서버프로그래밍은 양쪽의 선택,
        # 컴퓨터네트워크는 시스템의 선택필수이자 응용의 선택, 소프트웨어공학은 그 반대다.
        shared = ("GA3007", "GA3019", "GA3017", "GA3021", "GA3026")
        result = run(*passing(*shared))
        self.assertEqual(self.path(result, "system_software")[:3], ("short", 15, 3))
        self.assertEqual(self.path(result, "application_software")[:3], ("short", 15, 3))
        # 기본전공 과목과 교양은 심화전공 학점이 아니다.
        result = run(*passing(*shared, "GA3002", "GA3044", "LA0299"), elective(2025, 1, 3))
        self.assertEqual(self.path(result, "system_software")[:3], ("short", 15, 3))
        self.assertEqual(self.path(result, "application_software")[:3], ("short", 15, 3))
        self.assertEqual(self.path(result, "total_major")[:2], ("short", 20))


class MajorRequirementGroupTest(unittest.TestCase):
    """전공 이수요건 묶음은 기본전공(40학점과 전공필수 열 과목)과 길 하나를 함께 채워야 충족이다.

    길마다의 판정은 그 길의 학점과 선택필수만 본다. 묶음의 판정만 기본전공을 함께 본다.
    """

    def group(self, *taken):
        result = run(*taken)
        item = items(result)["major_paths"]
        return item.status, item.shortfall, [path.status for path in result.courses.paths]

    def test_track_met_without_basic_major_is_short(self):
        # 심화전공의 학점과 선택필수는 채웠지만 기본전공 과목은 하나도 듣지 않았다.
        self.assertEqual(self.group(*passing(*SYSTEM_TRACK)), ("short", NEED_BASIC, ["short", "met", "short"]))
        self.assertEqual(self.group(*passing(*APPLICATION_TRACK)), ("short", NEED_BASIC, ["short", "short", "met"]))
        # 길의 세부 항목은 그대로 충족이고, 기본전공이 모자란 것은 학점 묶음에도 적힌다.
        rows = details(run(*passing(*SYSTEM_TRACK)))
        self.assertEqual(amount(rows["system_software"]), ("met", "24학점", "24학점", None))
        self.assertEqual(amount(rows["basic_major"]), ("short", "0학점", "40학점", "40학점 부족"))

    def test_basic_major_credits_without_every_required_course_is_short(self):
        # 전공필수 아홉 과목 27학점(컴퓨터공학입문만 빠짐) + 기본전공 선택 다섯 과목 15학점 = 42학점.
        nine = tuple(code for code in MAJOR_REQUIRED if code != "GA3044")
        taken = passing(*nine, *BASIC_ELECTIVE[:5], *SYSTEM_TRACK)
        rows = details(run(*taken))
        self.assertEqual(amount(rows["basic_major"]), ("met", "42학점", "40학점", None))
        self.assertEqual(amount(rows["major_required_courses"]), ("short", "9과목", "10과목", "1과목 부족 (컴퓨터공학입문(GA3044))"))
        self.assertEqual(self.group(*taken), ("short", NEED_BASIC, ["short", "met", "short"]))
        # 빠진 한 과목을 이수하면 충족이다.
        self.assertEqual(self.group(*taken, took(2025, 2, "GA3044", "D0")), ("met", None, ["short", "met", "short"]))

    def test_required_course_left_at_f_keeps_the_group_short(self):
        # 전공필수 열 과목을 모두 들었지만 자료구조가 F다. 기본전공 학점은 26 + 15 = 41학점으로 40학점을 넘는다.
        nine = tuple(code for code in MAJOR_REQUIRED if code != "GA3006")
        taken = (*passing(*nine, *BASIC_ELECTIVE[:5], *SYSTEM_TRACK), took(2025, 1, "GA3006", "F"))
        result = run(*taken)
        self.assertEqual(amount(details(result)["basic_major"]), ("met", "41학점", "40학점", None))
        self.assertEqual(required_rows(result)["GA3006"].status, "retake")
        self.assertEqual(self.group(*taken), ("short", NEED_BASIC, ["short", "met", "short"]))
        # 재수강으로 F를 지우면 충족이다.
        retaken = (*taken, took(2025, 2, "GA3006", "C0"))
        self.assertEqual(self.group(*retaken), ("met", None, ["short", "met", "short"]))
        # 이수했던 전공필수를 다시 들어 F를 받으면 다시 부족이다. 기본전공 학점은 그래도 41학점이다.
        failed_again = (*retaken, took(2026, 1, "GA3001", "F"))
        self.assertEqual(details(run(*failed_again))["basic_major"].current, "41학점")
        self.assertEqual(self.group(*failed_again), ("short", NEED_BASIC, ["short", "met", "short"]))

    def test_every_required_course_without_40_basic_major_credits_is_short(self):
        # 전공필수 열 과목 29학점 + 기본전공 선택 세 과목 9학점 = 38학점. 필수는 다 채웠지만 2학점 모자란다.
        taken = passing(*MAJOR_REQUIRED, *BASIC_ELECTIVE[:3], *SYSTEM_TRACK)
        rows = details(run(*taken))
        self.assertEqual(amount(rows["basic_major"]), ("short", "38학점", "40학점", "2학점 부족"))
        self.assertEqual(amount(rows["major_required_courses"]), ("met", "10과목", "10과목", None))
        self.assertEqual(self.group(*taken), ("short", NEED_BASIC, ["short", "met", "short"]))
        # 심화전공 과목을 더 들어 총 전공이 38 + 33 = 71학점이 되어도 기본전공은 38학점 그대로라 부족이다.
        more_track = (*taken, *passing(SYSTEM_ONLY[5], "GA3017", "GA3035"))
        self.assertEqual(paths(run(*more_track))["total_major"].credits_earned, 71)
        self.assertEqual(self.group(*more_track), ("short", NEED_BASIC, ["met", "met", "short"]))
        # 기본전공 선택 한 과목을 더 들으면 41학점이 되어 충족이다.
        self.assertEqual(self.group(*taken, *passing(BASIC_ELECTIVE[3])), ("met", None, ["short", "met", "short"]))

    def test_each_path_meets_the_group_together_with_basic_major(self):
        basic = passing(*BASIC_MAJOR_MET)
        self.assertEqual(amount(details(run(*basic))["basic_major"]), ("met", "41학점", "40학점", None))
        # 기본전공 41 + 시스템소프트웨어 24 = 65학점.
        self.assertEqual(self.group(*basic, *passing(*SYSTEM_TRACK)), ("met", None, ["short", "met", "short"]))
        # 기본전공 41 + 응용소프트웨어 27 = 68학점.
        self.assertEqual(self.group(*basic, *passing(*APPLICATION_TRACK)), ("met", None, ["short", "short", "met"]))
        # 기본전공 41 + 선택필수가 아닌 전공선택 열 과목 30 = 71학점. 심화전공은 선택필수가 없어 둘 다 부족이다.
        others = passing(*APPLICATION_ONLY, SYSTEM_ONLY[0])
        self.assertEqual(self.group(*basic, *others), ("met", None, ["met", "short", "short"]))

    def test_basic_major_alone_does_not_meet_the_group(self):
        # 기본전공은 채웠지만 어느 길도 채우지 못했다. 이때는 길을 채우라는 문구가 나온다.
        self.assertEqual(self.group(*passing(*BASIC_MAJOR_MET)), ("short", NO_PATH, ["short", "short", "short"]))
        # 기본전공 과목 열여덟을 모두 들어도 53학점이라 총 전공 70학점에 못 미친다.
        everything_basic = passing(*MAJOR_REQUIRED, *BASIC_ELECTIVE)
        self.assertEqual(paths(run(*everything_basic))["total_major"].credits_earned, 53)
        self.assertEqual(self.group(*everything_basic), ("short", NO_PATH, ["short", "short", "short"]))
        # 기본전공도 길도 못 채웠을 때 역시 같은 문구다.
        self.assertEqual(self.group(), ("short", NO_PATH, ["short", "short", "short"]))
        self.assertEqual(self.group(*passing(*SYSTEM_TRACK[:-1])), ("short", NO_PATH, ["short", "short", "short"]))


class OutputContractTest(unittest.TestCase):
    SAMPLES = (history(), D05, D06, D07, D08, complete_history())

    def test_same_history_gives_equal_results(self):
        for sample in self.SAMPLES:
            with self.subTest(student=sample.label, entries=len(sample.taken)):
                taken = sample.taken
                first, second = diagnose(sample), diagnose(sample)
                self.assertEqual(first, second)
                self.assertEqual(first.model_dump_json(), second.model_dump_json())
                # 따로 만든 같은 내용의 기록도 같은 결과를 낸다. 넣은 기록은 바뀌지 않는다.
                copy = CourseHistory(sample.student_id, sample.label, sample.admission_year, tuple(sample.taken))
                self.assertEqual(diagnose(copy), first)
                self.assertIs(sample.taken, taken)
                self.assertEqual(sample, copy)

    def test_result_validates_under_the_strict_schema(self):
        for sample in self.SAMPLES:
            with self.subTest(student=sample.label, entries=len(sample.taken)):
                result = diagnose(sample)
                self.assertIsInstance(result, GraduationDemoResponse)
                self.assertEqual(GraduationDemoResponse.model_validate(result.model_dump(mode="json")), result)
                self.assertEqual(GraduationDemoResponse.model_validate_json(result.model_dump_json()), result)

    def test_new_models_forbid_unknown_fields(self):
        for name in ("CourseRow", "CourseSection", "MajorPath", "TermCourse", "TermRecord", "CourseSummary", "CourseDiagnosis"):
            with self.subTest(model=name):
                self.assertEqual(getattr(schema, name).model_config.get("extra"), "forbid")

    def test_unknown_fields_are_rejected_at_every_level(self):
        body = diagnose(D06).model_dump(mode="json")
        GraduationDemoResponse.model_validate(body)
        places = {
            "응답": lambda data: data,
            "과목별 진단": lambda data: data["courses"],
            "요약": lambda data: data["courses"]["summary"],
            "필수 과목 묶음": lambda data: data["courses"]["sections"][0],
            "필수 과목 줄": lambda data: data["courses"]["sections"][0]["courses"][0],
            "묶음의 근거": lambda data: data["courses"]["sections"][0]["basis"],
            "전공 이수요건": lambda data: data["courses"]["paths"][0],
            "선택필수 줄": lambda data: data["courses"]["paths"][1]["courses"][0],
            "학기": lambda data: data["courses"]["terms"][0],
            "학기의 과목": lambda data: data["courses"]["terms"][0]["courses"][0],
        }
        for name, find in places.items():
            with self.subTest(place=name):
                changed = diagnose(D06).model_dump(mode="json")
                find(changed)["memo"] = "가상 메모"
                with self.assertRaises(ValidationError):
                    GraduationDemoResponse.model_validate(changed)

    def test_unknown_status_values_are_rejected(self):
        for place, value in (
            (lambda data: data["courses"]["sections"][0]["courses"][0], "passed"),
            (lambda data: data["courses"]["paths"][1]["courses"][0], "behind!"),
            # 전공 이수요건의 길은 충족과 부족 둘뿐이다.
            (lambda data: data["courses"]["paths"][0], "needs_check"),
        ):
            changed = diagnose(D06).model_dump(mode="json")
            place(changed)["status"] = value
            with self.subTest(status=value), self.assertRaises(ValidationError):
                GraduationDemoResponse.model_validate(changed)

    def test_statuses_stay_inside_their_lists(self):
        for sample in self.SAMPLES:
            result = diagnose(sample)
            for section in result.courses.sections:
                self.assertLessEqual({row.status for row in section.courses}, {"done", "retake", "behind", "upcoming"})
            for path in result.courses.paths:
                self.assertLessEqual({row.status for row in path.courses}, {"done", "open"})


# 아래는 같은 규칙을 다른 길로 다시 계산한 답안지다. 진단 코드의 함수를 쓰지 않는다.
TENFOLD_POINTS = dict(zip(GRADES, (45, 40, 35, 30, 25, 20, 15, 10, 0), strict=True))   # 평점의 열 배
TERM_ORDER = ((0, 0), *((year, semester) for year in range(1, 9) for semester in (1, 2)))


def recalculated(sample):
    def credits(entry):
        return entry.credits if entry.code is None else curriculum.COURSES[entry.code].credits

    last = {}
    for index, entry in enumerate(sample.taken):
        if entry.code is not None:
            last[entry.code] = max(last.get(entry.code, ((0, 0), -1)), (entry.term, index))
    kept = [entry for index, entry in enumerate(sample.taken) if entry.code is None or last[entry.code][1] == index]
    passed = {entry.code for entry in kept if entry.code and entry.grade != "F"}
    failed = {entry.code for entry in kept if entry.code and entry.grade == "F"}
    weight = sum(credits(entry) for entry in kept)
    tenfold = sum(TENFOLD_POINTS[entry.grade] * credits(entry) for entry in kept)
    # 평점평균의 백 배를 정수로 반올림한다: (10 × tenfold / weight) + 1/2 의 내림.
    cents = (20 * tenfold + weight) // (2 * weight) if weight else None
    position = TERM_ORDER[len({entry.term for entry in sample.taken})]
    tracks = {}
    for track in curriculum.TRACKS.values():
        pool = sum(curriculum.COURSES[code].credits for code in passed & {*track.choice, *track.elective})
        choice = len(passed & set(track.choice))
        tracks[track.id] = ("met" if pool >= track.credits and choice >= track.choice_courses else "short", choice)
    major = sum(course.credits for course in curriculum.MAJOR_COURSES if course.code in passed)
    # 전공 이수요건 묶음: 기본전공(기본전공 과목 40학점과 전공필수 열 과목)과 길 하나를 함께 채워야 한다.
    basic_pool = {code for module in curriculum.BASIC_MAJOR for code in (*module.required, *module.elective)}
    basic = sum(curriculum.COURSES[code].credits for code in passed & basic_pool) >= 40 and passed >= set(MAJOR_REQUIRED)
    any_path = major >= 70 or "met" in {status for status, _ in tracks.values()}
    return {
        "earned": sum(credits(entry) for entry in kept if entry.grade != "F"),
        "gpa": None if cents is None else f"{cents // 100}.{cents % 100:02d}",
        "behind": sum(code not in passed | failed and planned <= position for code, planned in PLANNED.items()),
        "retake": sum(code in failed for code in PLANNED),
        "done": sum(code in passed for code in PLANNED),
        "replaced": len(sample.taken) - len(kept),
        "major": major,
        "tracks": tracks,
        "group": ("met", None) if any_path and basic else ("short", NEED_BASIC if any_path else NO_PATH),
    }


def random_history(rng):
    """재수강과 같은 학기 중복이 자주 나오도록 좁은 과목 묶음 안에서 고른 가상 기록.

    묶음은 넷 가운데 하나다: 아무 과목 열다섯, 시스템소프트웨어 과목, 응용소프트웨어 과목, 전공 과목 전체.
    전공 과목 전체에서 고를 때는 한 학기에 여러 과목을 넣어 전공 70학점을 넘는 기록도 나오게 한다.
    열에 넷은 기본전공 과목을 먼저 모두 이수해 둔다. 그래야 전공 이수요건 묶음이 충족인 기록도 나온다.
    """
    pools = (
        (rng.sample(sorted(curriculum.COURSES), 15), 1),
        *(([*track.choice, *track.elective], 1) for track in curriculum.TRACKS.values()),
        ([course.code for course in curriculum.MAJOR_COURSES], 8),
    )
    pool, least = rng.choice(pools)
    taken = []
    if rng.random() < 0.4:
        taken += passing(*MAJOR_REQUIRED, *BASIC_ELECTIVE, term=(2024, 2))
    for index in range(rng.randint(0, 8)):
        term = (2025 + index // 2, 1 + index % 2)
        for _ in range(rng.randint(least, least + 6)):
            grade = "F" if rng.random() < 0.2 else rng.choice(GRADES)
            if rng.random() < 0.2:
                taken.append(Taken(term, None, grade, credits=rng.randint(1, 3)))
            else:
                taken.append(Taken(term, rng.choice(pool), grade))
    if rng.random() < 0.5:
        rng.shuffle(taken)
    return history(*taken)


class RecalculationTest(unittest.TestCase):
    def check(self, sample):
        result, expected = diagnose(sample), recalculated(sample)
        values = result.courses.summary
        self.assertEqual((values.earned_credits, values.gpa, values.behind, values.retake),
                         (expected["earned"], expected["gpa"], expected["behind"], expected["retake"]))
        self.assertEqual(sum(row[3] for row in term_rows(result)), expected["replaced"])
        self.assertEqual(len(term_rows(result)), len(sample.taken))
        # 학기별 취득 학점을 모두 더하면 총 취득 학점이다.
        self.assertEqual(sum(term.credits_earned for term in result.courses.terms), expected["earned"])
        self.assertEqual(details(result)["credits_total"].current, f"{expected['earned']}학점")
        self.assertEqual(sum(section.done for section in result.courses.sections), expected["done"])
        major, *tracks = result.courses.paths
        self.assertEqual((major.credits_earned, major.status),
                         (expected["major"], "met" if expected["major"] >= 70 else "short"))
        self.assertEqual({path.id: (path.status, path.choice_done) for path in tracks}, expected["tracks"])
        group = items(result)["major_paths"]
        self.assertEqual((group.status, group.shortfall), expected["group"])
        self.assertEqual(GraduationDemoResponse.model_validate(result.model_dump(mode="json")), result)

    def test_recalculation_agrees_on_hand_built_and_listed_histories(self):
        for sample in (history(), D05, D06, D07, D08, complete_history()):
            with self.subTest(student=sample.label, entries=len(sample.taken)):
                self.check(sample)

    def test_recalculation_agrees_on_three_hundred_generated_histories(self):
        rng = random.Random(20261222)
        seen = {
            "replaced": 0, "retake": 0, "behind": 0, "track_met": 0, "track_short": 0, "major_met": 0,
            "group_met": 0, "need_basic": 0, "no_path": 0,
        }
        for number in range(300):
            sample = random_history(rng)
            with self.subTest(number=number):
                self.check(sample)
            expected = recalculated(sample)
            seen["replaced"] += expected["replaced"] > 0
            seen["retake"] += expected["retake"] > 0
            seen["behind"] += expected["behind"] > 0
            statuses = {status for status, _ in expected["tracks"].values()}
            seen["track_met"] += "met" in statuses
            seen["track_short"] += "short" in statuses
            seen["major_met"] += expected["major"] >= 70
            seen["group_met"] += expected["group"] == ("met", None)
            seen["need_basic"] += expected["group"] == ("short", NEED_BASIC)
            seen["no_path"] += expected["group"] == ("short", NO_PATH)
        # 만든 기록에 재수강·F·미이수·심화전공 충족·전공 이수요건의 세 경우가 실제로 섞여 있어야 견줄 거리가 있다.
        self.assertTrue(all(count >= 5 for count in seen.values()), seen)


# 목록에 올린 가상 학생 넷의 결과. 성적표를 보고 손으로 계산했다.
# summary는 (자리, 다음 학기, 취득 학점, 평점평균, 미이수 필수, 재수강 필요)다.
LISTED = {
    "demo-d05": {
        # 평점×학점 261.5 / 70학점 = 3.7357…
        "summary": ("2학년 2학기까지 이수", "2027학년도 1학기", 70, "3.74", 0, 0),
        "not_done": {"GA3020": "upcoming", "GA3028": "upcoming", "GA3033": "upcoming"},
        "replaced": [],
        "term_credits": [17, 17, 18, 18],
        "credits": ("70학점", "8학점", "12학점", "12학점", "26학점"),
        "paths": [(38, None), (9, 2), (9, 2)],
    },
    "demo-d06": {
        # 취소된 F(확률및통계)를 빼고 160.5 / 67학점 = 2.3955…
        "summary": ("2학년 2학기까지 이수", "2027학년도 1학기", 64, "2.40", 0, 1),
        "not_done": {"GA3006": "retake", "GA3020": "upcoming", "GA3028": "upcoming", "GA3033": "upcoming"},
        "replaced": [("2025학년도 2학기", "LA0515", "F", True)],
        "term_credits": [17, 14, 15, 18],
        "credits": ("64학점", "8학점", "12학점", "12학점", "26학점"),
        "paths": [(32, None), (0, 0), (6, 1)],
    },
    "demo-d07": {
        # 250.5 / 67학점 = 3.7388…
        "summary": ("2학년 2학기까지 이수", "2027학년도 1학기", 67, "3.74", 5, 0),
        "not_done": {
            "LA0366": "behind", "LA0513": "behind", "GA3044": "behind", "GA3012": "behind", "GA3015": "behind",
            "GA3020": "upcoming", "GA3028": "upcoming", "GA3033": "upcoming",
        },
        "replaced": [],
        "term_credits": [13, 18, 18, 18],
        "credits": ("67학점", "5학점", "9학점", "11학점", "24학점"),
        "paths": [(42, None), (12, 3), (12, 2)],
    },
    "demo-d08": {
        # 취소된 F(선형대수학)를 빼고 119.5 / 64학점 = 1.8671…
        "summary": ("2학년 2학기까지 이수", "2027학년도 1학기", 58, "1.87", 0, 2),
        "not_done": {
            "GA3006": "retake", "GA3012": "retake", "GA3020": "upcoming", "GA3028": "upcoming", "GA3033": "upcoming",
        },
        "replaced": [("2025학년도 2학기", "LA0513", "F", True)],
        "term_credits": [17, 14, 15, 12],
        "credits": ("58학점", "8학점", "12학점", "12학점", "20학점"),
        "paths": [(26, None), (3, 1), (6, 2)],
    },
}
LISTED_TERMS = [(2025, 1), (2025, 2), (2026, 1), (2026, 2)]


class ListedStudentTest(unittest.TestCase):
    def test_four_fictional_students_are_listed_in_order(self):
        self.assertEqual(COURSE_HISTORIES, (D05, D06, D07, D08))
        self.assertEqual([sample.student_id for sample in COURSE_HISTORIES], list(LISTED))
        self.assertEqual(list(COURSE_SCENARIOS), list(LISTED))
        self.assertEqual(
            [(sample.label, COURSE_SCENARIOS[sample.student_id]) for sample in COURSE_HISTORIES],
            [(student["label"], student["scenario"]) for student in STUDENTS[3:]],
        )
        for sample in COURSE_HISTORIES:
            with self.subTest(student_id=sample.student_id):
                # 사람 이름이나 학번처럼 보이지 않는 고정 표기만 쓴다.
                self.assertRegex(sample.student_id, r"^demo-d0[5-8]$")
                self.assertRegex(sample.label, r"^가상 학생 D0[5-8]$")
                self.assertEqual(
                    (sample.admission_year, sample.department, sample.admission_type, sample.track),
                    (2025, "컴퓨터공학전공", "일반 신입학", "주전공 단일"),
                )

    def test_records_use_only_known_courses_grades_and_four_terms(self):
        for sample in COURSE_HISTORIES:
            with self.subTest(student_id=sample.student_id):
                self.assertEqual(sorted({entry.term for entry in sample.taken}), LISTED_TERMS)
                for entry in sample.taken:
                    self.assertIn(entry.grade, GRADES)
                    if entry.code is None:
                        self.assertEqual((entry.credits, "general_elective"), (ELECTIVES[entry.elective].credits, ELECTIVES[entry.elective].kind))
                    else:
                        self.assertIn(entry.code, curriculum.COURSES)
                        self.assertIsNone(entry.credits)
                # 한 학기에 같은 과목을 두 번 적지 않았다.
                coded = [(entry.term, entry.code) for entry in sample.taken if entry.code]
                self.assertEqual(len(coded), len(set(coded)))
                # 선수과목을 이수하기 전에 뒤의 과목을 들은 기록은 없다.
                passed_in = {entry.code: entry.term for entry in sample.taken if entry.code and entry.grade != "F"}
                for entry in sample.taken:
                    required = curriculum.PREREQUISITES.get(entry.code)
                    if required is not None:
                        self.assertLess(passed_in.get(required, (9999, 9)), entry.term, entry.code)

    def test_key_outputs_stay_as_calculated_by_hand(self):
        for sample in COURSE_HISTORIES:
            expected = LISTED[sample.student_id]
            with self.subTest(student_id=sample.student_id):
                result = diagnose(sample)
                values = result.courses.summary
                self.assertEqual(
                    (values.standing, values.next_term, values.earned_credits, values.gpa, values.behind, values.retake),
                    expected["summary"],
                )
                self.assertEqual(values.required_credits, 130)
                self.assertEqual(
                    {code: row.status for code, row in required_rows(result).items() if row.status != "done"},
                    expected["not_done"],
                )
                self.assertEqual([row for row in term_rows(result) if row[3]], expected["replaced"])
                self.assertEqual([term.label for term in result.courses.terms],
                                 [f"{year}학년도 {semester}학기" for year, semester in LISTED_TERMS])
                self.assertEqual([term.credits_earned for term in result.courses.terms], expected["term_credits"])
                self.assertEqual(sum(expected["term_credits"]), expected["summary"][2])
                self.assertEqual(tuple(details(result)[key].current for key in LAYOUT[0][2]), expected["credits"])
                self.assertEqual([(path.credits_earned, path.choice_done) for path in result.courses.paths], expected["paths"])
                # 2학년을 마친 학생이라 어느 길도 아직 채우지 못했다.
                self.assertEqual([item.status for item in result.items], ["short", "short", "short", "needs_check"])
                self.assertIsNone(result.biskit_recommendations)
                self.assertEqual(result.profile.id, sample.student_id)
                self.assertIs(result.profile.is_fictional, True)

    def test_scenarios_describe_what_the_diagnosis_shows(self):
        on_track, retake, behind, warned = (diagnose(sample).courses.summary for sample in COURSE_HISTORIES)
        # 「계획대로」: 밀린 필수도 재수강도 없다.
        self.assertEqual((on_track.behind, on_track.retake), (0, 0))
        # 「재수강 필요」: 자료구조가 F로 남았고, 확률및통계는 재수강으로 F를 지웠다.
        self.assertEqual((retake.behind, retake.retake), (0, 1))
        rows = required_rows(diagnose(D06))
        self.assertEqual((rows["GA3006"].status, rows["GA3006"].taken, rows["GA3006"].grade), ("retake", "2026학년도 1학기", "F"))
        self.assertEqual((rows["LA0515"].status, rows["LA0515"].taken, rows["LA0515"].grade), ("done", "2026학년도 1학기", "C+"))
        # 「필수 밀림」: 성적은 좋지만 편성 학기에 듣지 않은 필수 과목이 다섯이다.
        self.assertEqual((behind.behind, behind.retake), (5, 0))
        self.assertGreater(float(behind.gpa), 3.5)
        # 「학사경고」: 전공필수 둘이 F로 남았고 평점평균이 졸업 기준(2.00)보다 낮다. 경고 횟수는 test_student_record.py가 확인한다.
        self.assertEqual((warned.behind, warned.retake), (0, 2))
        self.assertLess(float(warned.gpa), 2.0)

    def test_prerequisite_notes_for_the_listed_students(self):
        for sample, met in ((D05, True), (D06, False), (D07, True), (D08, False)):
            with self.subTest(student_id=sample.student_id):
                result = diagnose(sample)
                # 넷 다 소프트웨어프로젝트를 이수해 창의설계프로젝트1의 선수과목은 채웠다.
                design = required_rows(result)["GA3033"]
                self.assertEqual((design.prerequisite, design.prerequisite_met), ("소프트웨어프로젝트(GA3011)", True))
                # 알고리즘1의 선수과목인 자료구조는 D06과 D08이 F로 남았다.
                for path in result.courses.paths[1:]:
                    algorithm = next(row for row in path.courses if row.code == "GA3019")
                    self.assertEqual(
                        (algorithm.status, algorithm.prerequisite, algorithm.prerequisite_met), ("open", "자료구조(GA3006)", met),
                    )


def get(app, target):
    """`?` 뒤의 조회 조건을 앱에 건넨다. 공용 테스트 도구는 조회 조건을 비워서 보내기 때문이다."""
    path, _, query = target.partition("?")

    async def with_query(scope, receive, send):
        await app({**scope, "query_string": query.encode("ascii")}, receive, send)

    return call_app(with_query, "GET", path)


class CourseDiagnosisAddressTest(unittest.TestCase):
    """서버를 띄우지 않고 졸업 요건 진단 주소가 과목별 진단을 싣는지 확인한다."""

    ROW_FIELDS = {"code", "name", "credits", "planned", "status", "taken", "grade", "prerequisite", "prerequisite_met"}
    BASIS_FIELDS = {"applied_rule", "source_title", "source_url", "checked_on"}

    def setUp(self):
        self.app = create_app()

    def test_student_list_has_seven_fictional_students_in_order(self):
        response = call_app(self.app, "GET", STUDENTS_ENDPOINT)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json(), {"students": STUDENTS})
        self.assertEqual([student["id"] for student in STUDENTS], [f"demo-d0{number}" for number in range(2, 9)])

    def test_course_students_get_the_diagnosis(self):
        for sample in COURSE_HISTORIES:
            with self.subTest(student_id=sample.student_id):
                response = get(self.app, f"{ENDPOINT}?student_id={sample.student_id}")
                self.assertEqual(response.status, 200)
                body = response.json()
                self.assertEqual(set(body), {"profile", "items", "biskit_recommendations", "courses"})
                self.assertEqual(body, diagnose(sample).model_dump(mode="json"))
                self.assertEqual(body["profile"]["id"], sample.student_id)
                self.assertIs(body["profile"]["is_fictional"], True)
                self.assertIsNone(body["biskit_recommendations"])
                self.assertEqual(set(body["courses"]), {"summary", "sections", "paths", "terms"})
                self.assertEqual(
                    tuple(body["courses"]["summary"][key] for key in ("earned_credits", "gpa", "behind", "retake")),
                    LISTED[sample.student_id]["summary"][2:],
                )
                # 판정 시각을 쓰지 않으므로 다시 물어도 글자 하나 다르지 않다.
                self.assertEqual(get(self.app, f"{ENDPOINT}?student_id={sample.student_id}").body, response.body)
                self.assertNotIn("set-cookie", response.headers)

    def test_course_fields_reach_the_screen_under_fixed_names(self):
        courses = get(self.app, f"{ENDPOINT}?student_id=demo-d06").json()["courses"]

        self.assertEqual(set(courses["summary"]),
                         {"standing", "next_term", "earned_credits", "required_credits", "gpa", "behind", "retake"})
        self.assertEqual(len(courses["sections"]), 3)
        for section in courses["sections"]:
            self.assertEqual(set(section), {"id", "label", "done", "total", "courses", "basis"})
            self.assertEqual(set(section["basis"]), self.BASIS_FIELDS)
            self.assertEqual(section["basis"]["checked_on"], "2026-11-13")
            for row in section["courses"]:
                self.assertEqual(set(row), self.ROW_FIELDS)
        self.assertEqual(len(courses["paths"]), 3)
        for path in courses["paths"]:
            self.assertEqual(set(path), {
                "id", "label", "status", "credits_earned", "credits_required", "choice_done", "choice_required",
                "courses", "basis",
            })
            for row in path["courses"]:
                self.assertEqual(set(row), self.ROW_FIELDS)
        self.assertEqual((courses["paths"][0]["choice_done"], courses["paths"][0]["choice_required"]), (None, None))
        self.assertEqual(len(courses["terms"]), 4)
        for term in courses["terms"]:
            self.assertEqual(set(term), {"label", "credits_earned", "courses"})
            for row in term["courses"]:
                self.assertEqual(set(row), {"code", "name", "credits", "grade", "replaced"})
        # 평점평균은 숫자가 아니라 소수 둘째 자리까지 적은 글자다.
        self.assertEqual(courses["summary"]["gpa"], "2.40")
        retaken = [row for term in courses["terms"] for row in term["courses"] if row["replaced"]]
        self.assertEqual(retaken, [{"code": "LA0515", "name": "확률및통계", "credits": 3, "grade": "F", "replaced": True}])
        # 골라 들은 교양도 학교 책자에 있는 과목 이름으로 적힌다. 「교양선택」이라고만 적힌 줄은 없다.
        rows = [row for term in courses["terms"] for row in term["courses"]]
        self.assertEqual([row["name"] for row in rows if row["code"] in ELECTIVES], ["한국의역사", "기술과사회", "문학과인생", "공학윤리"])
        self.assertNotIn(None, [row["code"] for row in rows])

    def test_totals_only_students_have_null_courses(self):
        for target in (ENDPOINT, *(f"{ENDPOINT}?student_id={student['id']}" for student in STUDENTS[:3])):
            with self.subTest(target=target):
                response = get(self.app, target)
                self.assertEqual(response.status, 200)
                body = response.json()
                self.assertEqual(set(body), {"profile", "items", "biskit_recommendations", "courses"})
                self.assertIsNone(body["courses"])
                # 학점 합계만 견주던 묶음 셋은 그대로다.
                self.assertEqual([item["id"] for item in body["items"]], ["total_credits", "major_required", "extracurricular"])
        self.assertEqual(get(self.app, ENDPOINT).json()["profile"]["id"], "demo-d02")

    def test_no_id_is_a_group_for_one_student_and_a_detail_for_another(self):
        # 학점 합계 학생과 과목별 진단 학생의 응답을 한 화면이 그린다. 같은 id가 한쪽에서는 묶음, 다른 쪽에서는 세부 항목이면 안 된다.
        groups, rows = set(), set()
        for student in STUDENTS:
            body = get(self.app, f"{ENDPOINT}?student_id={student['id']}").json()
            ids = [item["id"] for item in body["items"]]
            detail_ids = [detail["id"] for item in body["items"] for detail in item["details"]]
            with self.subTest(student_id=student["id"]):
                self.assertEqual(sorted(ids + detail_ids), sorted(set(ids + detail_ids)))
            groups.update(ids)
            rows.update(detail_ids)
        self.assertEqual(sorted(groups & rows), [])
        self.assertEqual(groups, {"total_credits", "major_required", "extracurricular", "course_requirements", "major_paths", "other"})

    def test_unknown_student_id_is_still_404(self):
        for value in ("demo-d09", "demo-d01", "DEMO-D05", "demo-d05%20", "demo-d5", "d05", "20990005"):
            with self.subTest(student_id=value):
                response = get(self.app, f"{ENDPOINT}?student_id={value}")
                self.assertEqual(response.status, 404)
                self.assertEqual(response.json(), {"detail": "가상 학생을 찾을 수 없습니다."})
                self.assertNotIn("courses", response.text())
                self.assertNotIn("set-cookie", response.headers)

    def test_openapi_describes_the_courses_field(self):
        document = call_app(self.app, "GET", "/openapi.json").json()
        schemas = document["components"]["schemas"]
        self.assertIn("courses", schemas["GraduationDemoResponse"]["properties"])
        for name in ("CourseDiagnosis", "CourseSummary", "CourseSection", "CourseRow", "MajorPath", "TermRecord", "TermCourse"):
            self.assertIn(name, schemas)
        self.assertEqual(
            set(schemas["CourseRow"]["properties"]["status"]["enum"]), {"done", "retake", "behind", "upcoming", "open"},
        )


def course_accounts():
    """과목별 진단 학생 넷의 시연 계정. 비밀번호는 여기에 다시 적지 않고 계정 표에서 읽는다."""
    return [account for account in DEMO_ACCOUNTS if account[2] in COURSE_SCENARIOS]


class CourseStudentLoginTest(unittest.TestCase):
    """과목별 진단 학생의 시연 계정으로 로그인하면 과목별 진단 학생이 나오는지 확인한다.

    실패 문구에 비밀번호가 찍히지 않도록 학생 id만 이름표로 쓰고, 값은 참·거짓으로만 견준다.
    """

    LOGIN_FAILED = {"detail": "학번 또는 비밀번호가 맞지 않아요"}

    def setUp(self):
        self.app = create_app()

    def login(self, student_number, password):
        return call_app(self.app, "POST", LOGIN_ENDPOINT,
                        json_body={"student_number": student_number, "password": password})

    def assert_rejected(self, response):
        self.assertEqual(response.status, 401)
        self.assertEqual(response.json(), self.LOGIN_FAILED)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("set-cookie", response.headers)

    def test_seven_accounts_pair_each_number_with_its_student(self):
        self.assertEqual([account[2] for account in DEMO_ACCOUNTS], [student["id"] for student in STUDENTS])
        self.assertEqual({number: student_id for number, _, student_id in course_accounts()}, COURSE_STUDENT_NUMBERS)
        for field in (0, 1, 2):
            self.assertEqual(len({account[field] for account in DEMO_ACCOUNTS}), 7)
        _, first_password, first_id = DEMO_ACCOUNTS[0]
        for number, password, student_id in DEMO_ACCOUNTS:
            with self.subTest(student_id=student_id):
                # 학번은 입학연도가 없는 2099로 시작하는 여덟 자리이고 끝자리가 학생 번호다.
                self.assertRegex(number, r"^2099000[2-8]$")
                self.assertEqual(number[-1], student_id[-1])
                # 비밀번호의 꼴은 먼저 있던 계정과 같다. 학생 id가 들어간 자리만 다르다.
                self.assertTrue(password == first_password.replace(first_id, student_id))

    def test_each_new_account_logs_in_as_its_student(self):
        listed = {student["id"]: student for student in call_app(self.app, "GET", STUDENTS_ENDPOINT).json()["students"]}
        self.assertEqual(len(course_accounts()), 4)
        for number, password, student_id in course_accounts():
            with self.subTest(student_id=student_id):
                self.assertTrue(match_demo_account(number, password) == student_id)
                response = self.login(number, password)
                self.assertEqual(response.status, 200)
                body = response.json()
                self.assertEqual(body, {"student": listed[student_id]})
                self.assertEqual(body["student"]["scenario"], COURSE_SCENARIOS[student_id])
                self.assertIs(body["student"]["is_fictional"], True)
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertNotIn("set-cookie", response.headers)
                # 받은 학번과 비밀번호를 응답에 되돌려 적지 않는다.
                self.assertFalse(password in response.text())
                self.assertFalse(number in response.text())
                # 로그인으로 받은 id로 졸업 요건 진단을 물으면 과목별 진단이 온다.
                checked = get(self.app, f"{ENDPOINT}?student_id={body['student']['id']}").json()
                self.assertEqual(checked["profile"]["label"], body["student"]["label"])
                self.assertIsNotNone(checked["courses"])

    def test_new_accounts_reject_every_other_password(self):
        for number, password, student_id in course_accounts():
            with self.subTest(student_id=student_id):
                for _, other_password, other_id in DEMO_ACCOUNTS:
                    if other_id != student_id:
                        self.assert_rejected(self.login(number, other_password))
                        self.assertIsNone(match_demo_account(number, other_password))
                # 서버는 공백을 떼거나 대소문자를 맞추지 않는다. 학생 id는 학번이 아니다.
                for wrong_number, wrong_password in (
                    (number, password.upper()), (number, password + " "), (number + " ", password),
                    (number, ""), (student_id, password), (password, number),
                ):
                    self.assert_rejected(self.login(wrong_number, wrong_password))
        # 목록에 없는 다음 번호는 어느 비밀번호로도 들어가지 못한다.
        for _, password, _ in DEMO_ACCOUNTS:
            self.assert_rejected(self.login("20990009", password))

    def test_openapi_shows_no_demo_password(self):
        text = call_app(self.app, "GET", "/openapi.json").text()
        self.assertFalse(any(password in text for _, password, _ in DEMO_ACCOUNTS))


if __name__ == "__main__":
    unittest.main()

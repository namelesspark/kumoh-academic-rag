"""가상 학생의 학적 기록(GET /api/v1/student-record)이 성적표와 졸업 요건 진단에 맞는지 확인한다.

가계부 검산과 같다. 성적표의 과목을 테스트가 따로 더해 보고, 서버가 적은 합계·평점평균·학사경고와 견준다. 같은 학생의
졸업 요건 진단(GET /api/v1/graduation-demo)와도 숫자가 같아야 한다. 모든 기록은 가상이고 실제 학생과 관계가 없다.
"""

import json
import random
import re
import string
import sys
import unittest
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import get_args
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.tests.asgi_harness import call_app
from app.main import VALIDATION_ERROR_MESSAGE, create_app
from app.schemas.student_record import StudentRecordResponse
from app.services import curriculum_ce as curriculum, curriculum_ce_2023 as former, graduation_rules, student_record
from app.services.campus_guide import CAMPUS_PLACES, localize_place
from app.services.campus_notices import OFFICE_RULES, localize_office
from app.services.course_diagnosis import COURSE_HISTORIES, diagnose
from app.services.demo_login import DEMO_ACCOUNTS
from app.services.demo_transcripts import APPROVED_MILEAGE, TRANSCRIPTS, Enrollment
from app.services.elective_courses import CHANGED_COURSES, ELECTIVES
from app.services.hindi import HINDI
from app.services.localize import Lang
from app.services.record_phrases import LABELS, SENTENCES
from app.services.student_record import ACTIONS, Attempt, Progress, build_student_record, read_progress, same_course


ENDPOINT = "/api/v1/student-record"
STUDENT_IDS = tuple(account[2] for account in DEMO_ACCOUNTS)
LANGS = get_args(Lang)
HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
# 학칙 제56조의 등급과 평점. 서버 코드의 표를 쓰지 않고 따로 적어 견준다.
POINTS = {grade: Decimal(point) for grade, point in {
    "A+": "4.5", "A0": "4.0", "B+": "3.5", "B0": "3.0", "C+": "2.5", "C0": "2.0", "D+": "1.5", "D0": "1.0", "F": "0",
}.items()}
# 축마다 「얻은 값/필요한 값」. 성적표를 보고 손으로 셌다. *는 모자란 요건이다.
AXES = {
    "demo-d02": {
        "total_credits": "130/130학점", "major": "75/75학점", "general": "36/36학점", "career": "11/12회*",
        "extracurricular": "480/500점*", "gpa": "3.06/2.00",
    },
    "demo-d03": {
        "total_credits": "84/130학점*", "major": "45/75학점*", "general": "36/36학점", "career": "12/12회",
        "extracurricular": "500/500점", "gpa": "2.43/2.00",
    },
    "demo-d04": {
        "total_credits": "130/130학점", "major": "75/75학점", "general": "36/36학점", "career": "12/12회",
        "extracurricular": "380/500점*", "gpa": "3.44/2.00",
    },
    "demo-d05": {
        "total_credits": "70/130학점*", "major": "38/70학점*", "major_required": "7/10과목*", "general": "32/39학점*",
        "extracurricular": "520/1,000점*", "gpa": "3.74/2.00",
    },
    "demo-d06": {
        "total_credits": "64/130학점*", "major": "32/70학점*", "major_required": "6/10과목*", "general": "32/39학점*",
        "extracurricular": "310/1,000점*", "gpa": "2.40/2.00",
    },
    "demo-d07": {
        "total_credits": "67/130학점*", "major": "42/70학점*", "major_required": "4/10과목*", "general": "25/39학점*",
        "extracurricular": "640/1,000점*", "gpa": "3.74/2.00",
    },
    "demo-d08": {
        "total_credits": "58/130학점*", "major": "26/70학점*", "major_required": "5/10과목*", "general": "32/39학점*",
        "extracurricular": "120/1,000점*", "gpa": "1.87/2.00*",
    },
}


def average(rows):
    """[(성적, 학점)]의 평점평균. 신청 학점에 평점을 곱한 합 ÷ 신청 학점의 합."""
    rows = list(rows)
    return sum(POINTS[grade] * credits for grade, credits in rows) / sum(credits for _, credits in rows)


def two_places(value):
    return str(value.quantize(Decimal("0.01"), ROUND_HALF_UP))


def get(app, target):
    """`?` 뒤의 조회 조건을 앱에 건넨다. 공용 테스트 도구는 조회 조건을 비워서 보내기 때문이다."""
    path, _, query = target.partition("?")

    async def with_query(scope, receive, send):
        await app({**scope, "query_string": query.encode("ascii")}, receive, send)

    return call_app(with_query, "GET", path)


def without_text(value):
    """언어에 따라 달라지는 글을 뺀 뼈대. 숫자·id·참거짓·주소·목록의 길이와 순서만 남는다."""
    texts = {
        "label", "scenario", "department", "admission_type", "track", "standing", "next_term", "headline", "name", "kind_label",
        "unit", "required_text", "progress_text", "missing_text", "how", "planned", "reason", "applied_rule", "source_title",
    }
    if isinstance(value, dict):
        return {
            key: (item if item is None or isinstance(item, bool) else "글") if key in texts else without_text(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [without_text(item) for item in value]
    return value


class TranscriptTest(unittest.TestCase):
    """성적표가 학교 규칙에 맞고, 이미 있던 졸업 요건 진단의 합계와 같은지."""

    def test_every_account_has_one_transcript(self):
        self.assertEqual(tuple(TRANSCRIPTS), STUDENT_IDS)
        self.assertEqual(set(APPROVED_MILEAGE), {history.student_id for history in COURSE_HISTORIES})

    def test_transcripts_follow_the_school_rules(self):
        for student_id in STUDENT_IDS:
            progress = read_progress(student_id)
            with self.subTest(student_id=student_id):
                first_year = progress.terms[0][0]
                # 첫 학기부터 빠진 학기 없이 이어진다.
                self.assertEqual(
                    list(progress.terms), [(first_year + index // 2, index % 2 + 1) for index in range(len(progress.terms))],
                )
                for term in progress.terms:
                    rows = progress.of(term)
                    # 학칙 제53조: 정규학기에 1~18학점.
                    self.assertTrue(1 <= sum(row.credits for row in rows) <= 18, term)
                    codes = [same_course(row.code) for row in rows if row.code]
                    self.assertEqual(len(codes), len(set(codes)), term)
                previous = {}
                for row in progress.attempts:
                    self.assertIn(row.grade, POINTS)
                    if row.code is None:
                        # 골라 들은 과목은 학교 책자에 있는 것만, 그 과목을 여는 학기에 들었다.
                        chosen = ELECTIVES[row.elective]
                        self.assertEqual((row.kind, row.credits), (chosen.kind, chosen.credits), row)
                        self.assertIn(row.term[1], chosen.semesters, row)
                        self.assertFalse(row.term[0] < 2025 and row.elective in CHANGED_COURSES, row)
                        self.assertFalse(row.retake or row.replaced)
                        continue
                    self.assertIsNone(row.elective)
                    course = same_course(row.code)
                    before = previous.get(course)
                    self.assertEqual(row.retake, before is not None, row)
                    if before is not None:
                        # 학사운영 규정 제142조 ⑤: C+ 이하만 재수강한다. 제165조 ⑤: 재수강 성적은 A까지다.
                        self.assertLessEqual(POINTS[before.grade], POINTS["C+"], row)
                        self.assertNotEqual(row.grade, "A+", row)
                    required = curriculum.PREREQUISITES.get(course)
                    if required is not None:
                        self.assertNotEqual(previous[required].grade, "F", row)
                        self.assertLess(previous[required].term, row.term, row)
                    previous[course] = row
                    planned = former.COURSES[row.code] if row.former else curriculum.COURSES[row.code]
                    position = ((row.term[0] - first_year) + 1, row.term[1])
                    self.assertLessEqual((planned.year, planned.semester), position, row)

    def test_chosen_courses_are_named_once_and_all_come_from_the_table(self):
        used = set()
        for student_id in STUDENT_IDS:
            with self.subTest(student_id=student_id):
                chosen = [row.elective for row in read_progress(student_id).attempts if row.code is None]
                self.assertEqual(len(chosen), len(set(chosen)))
                used.update(chosen)
                # 화면에는 코드와 이름이 함께 간다. 「교양선택」이라고만 적힌 줄은 없다.
                for lang in LANGS:
                    rows = [row for term in build_student_record(student_id, lang).terms for row in term.courses if row.code in ELECTIVES]
                    names = {"ko": "name", "en": "en", "zh": "zh", "hi": "en"}  # 과목 이름은 힌디어로 옮기지 않는다
                    self.assertEqual(
                        [(row.code, row.name) for row in rows],
                        [(code, getattr(ELECTIVES[code], names[lang])) for code in chosen],
                    )
        # 쓰지 않는 과목을 표에 남겨 두지 않는다. 교육과정표의 과목과 코드가 겹치지 않는다.
        self.assertEqual(used, set(ELECTIVES))
        self.assertFalse(set(ELECTIVES) & (set(curriculum.COURSES) | set(former.COURSES)))
        for course in ELECTIVES.values():
            self.assertNotRegex(course.en + course.zh, HANGUL)
        self.assertEqual(len({course.name for course in ELECTIVES.values()}), len(ELECTIVES))

    def test_2023_transcripts_add_up_to_the_graduation_check(self):
        records = {record.student_id: record for record in graduation_rules.demo_records()}
        self.assertEqual(tuple(records), STUDENT_IDS[:3])
        for student_id, record in records.items():
            with self.subTest(student_id=student_id):
                credits = read_progress(student_id).credits
                self.assertEqual({
                    "credits_total": sum(credits.values()), "general_required": credits["general_required"],
                    "general_elective": credits["general_elective"], "msc": credits["msc"],
                    "major": credits["major_required"] + credits["major_elective"],
                }, record.credits)

    def test_2025_transcripts_are_the_diagnosed_histories(self):
        for history in COURSE_HISTORIES:
            with self.subTest(student_id=history.student_id):
                self.assertEqual(
                    [(entry.term, entry.code, entry.grade) for entry in TRANSCRIPTS[history.student_id]],
                    [(entry.term, entry.code, entry.grade) for entry in history.taken],
                )
                record, diagnosis = build_student_record(history.student_id), diagnose(history).courses
                self.assertEqual(record.summary.earned_credits, diagnosis.summary.earned_credits)
                self.assertEqual(record.summary.required_credits, diagnosis.summary.required_credits)
                self.assertEqual(record.summary.gpa, diagnosis.summary.gpa)
                self.assertEqual((record.profile.standing, record.profile.next_term), (diagnosis.summary.standing, diagnosis.summary.next_term))
                self.assertEqual([term.credits_earned for term in record.terms], [term.credits_earned for term in diagnosis.terms])
                self.assertEqual(
                    [[(row.code, row.grade, row.replaced) for row in term.courses] for term in record.terms],
                    [[(row.code, row.grade, row.replaced) for row in term.courses] for term in diagnosis.terms],
                )
                axes = {axis.key: axis for axis in record.axes}
                total_major, *tracks = diagnosis.paths
                self.assertEqual((axes["major"].earned, axes["major"].required), (total_major.credits_earned, total_major.credits_required))
                self.assertEqual((axes["major_required"].earned, axes["major_required"].required),
                                 (diagnosis.sections[2].done, diagnosis.sections[2].total))
                # 심화전공을 다 채운 학생은 총 전공이 모자라도 전공 이수요건을 채운 것이다. 목록에는 그런 학생이 없다.
                self.assertNotIn("met", [track.status for track in tracks])

    def test_former_courses_pair_with_the_current_table(self):
        self.assertLessEqual(former.TEAM_ENGLISH_NAMES, set(former.COURSES))
        for code, course in former.COURSES.items():
            with self.subTest(code=code):
                self.assertEqual(course.code, code)
                self.assertIsNone(HANGUL.search(course.en + course.zh))
                self.assertFalse(course.en.isspace() or course.zh.isspace() or not course.en or not course.zh)
        for old, new in former.SAME_COURSE.items():
            with self.subTest(old=old):
                self.assertIn(old, former.COURSES)
                self.assertIn(new, curriculum.COURSES)
                if former.COURSES[old].name == curriculum.COURSES[new].name:
                    # 이름이 같은 과목은 영어·중국어 이름도 같다.
                    for lang in ("en", "zh", "hi"):
                        self.assertEqual(former.course_name(old, lang), curriculum.course_name(new, lang))
        # 코드도 이름도 같은 교양·MSC 과목도 마찬가지다. LA0365는 같은 코드로 이름이 바뀐 과목이라 다르다.
        shared = {code for code in former.COURSES if code in curriculum.COURSES}
        self.assertEqual({code for code in shared if former.COURSES[code].name != curriculum.COURSES[code].name}, {"LA0365"})
        for code in shared - {"LA0365"}:
            self.assertEqual([former.course_name(code, lang) for lang in LANGS], [curriculum.course_name(code, lang) for lang in LANGS])


class RecordTest(unittest.TestCase):
    """응답의 숫자와 글."""

    @classmethod
    def setUpClass(cls):
        cls.records = {
            student_id: {lang: build_student_record(student_id, lang).model_dump(mode="json") for lang in LANGS}
            for student_id in STUDENT_IDS
        }

    def test_averages_and_credits_are_recomputed_from_the_rows(self):
        for student_id in STUDENT_IDS:
            record = self.records[student_id]["ko"]
            with self.subTest(student_id=student_id):
                rows = [row for term in record["terms"] for row in term["courses"]]
                counted = [row for row in rows if not row["replaced"]]
                self.assertEqual(record["summary"]["gpa"], two_places(average((row["grade"], row["credits"]) for row in counted)))
                self.assertEqual(record["summary"]["earned_credits"], sum(row["credits"] for row in counted if row["grade"] != "F"))
                self.assertEqual(sum(term["credits_earned"] for term in record["terms"]), record["summary"]["earned_credits"])
                for term in record["terms"]:
                    # 학기 평점평균은 나중에 재수강으로 취소된 성적까지 넣는다. 그 학기에 받은 성적 그대로다.
                    exact = average((row["grade"], row["credits"]) for row in term["courses"])
                    self.assertEqual(term["gpa"], two_places(exact))
                    self.assertEqual(term["credits_taken"], sum(row["credits"] for row in term["courses"]))
                    self.assertIs(term["warned"], exact < Decimal("1.75"))
        # 손으로 계산한 값. D08은 119.5 / 64 = 1.8671…이고, D03은 재수강으로 취소된 F 12학점을 빼고 204 / 84 = 2.4285…다.
        self.assertEqual(self.records["demo-d08"]["ko"]["summary"]["gpa"], "1.87")
        self.assertEqual([term["gpa"] for term in self.records["demo-d08"]["ko"]["terms"]], ["2.24", "1.88", "1.50", "1.50"])
        self.assertEqual(self.records["demo-d03"]["ko"]["summary"]["gpa"], "2.43")

    def test_six_axes_show_the_hand_counted_values(self):
        for student_id in STUDENT_IDS:
            record = self.records[student_id]["ko"]
            with self.subTest(student_id=student_id):
                self.assertEqual({
                    axis["key"]: axis["progress_text"] + ("*" if axis["short"] else "") for axis in record["axes"]
                }, AXES[student_id])
                self.assertEqual([axis["key"] for axis in record["axes"]], list(AXES[student_id]))
                for axis in record["axes"]:
                    self.assertIs(axis["short"], axis["earned"] < axis["required"], axis)
                    # 내림이라 모자란 요건이 꽉 찬 것처럼 그려지지 않는다.
                    self.assertIs(axis["short"], axis["ratio"] < 1, axis)
                    self.assertTrue(0 <= axis["ratio"] <= 1)
                    # 평점평균은 화면에 적은 값(소수 둘째 자리)이 아니라 반올림하지 않은 값으로 잰다.
                    self.assertAlmostEqual(axis["ratio"], min(1, axis["earned"] / axis["required"]), delta=0.003)
                    self.assertTrue(axis["progress_text"].endswith("/" + axis["required_text"]))
                    self.assertTrue(axis["required_text"].endswith(axis["unit"]))

    def test_shortages_met_and_unchecked_cover_every_requirement_once(self):
        for student_id in STUDENT_IDS:
            record = self.records[student_id]["ko"]
            with self.subTest(student_id=student_id):
                axes = {axis["key"]: axis for axis in record["axes"]}
                short = [item["key"] for item in record["shortages"]]
                self.assertEqual([key for key in short if key != "thesis"], [key for key, axis in axes.items() if axis["short"]])
                for item in record["shortages"]:
                    self.assertTrue(item["how"], item["key"])
                    if item["key"] == "thesis":
                        self.assertEqual((item["progress_text"], item["missing_text"]), (None, None))
                    else:
                        axis = axes[item["key"]]
                        self.assertEqual((item["label"], item["progress_text"]), (axis["label"], axis["progress_text"]))
                        missing = Decimal(str(axis["required"])) - Decimal(str(axis["earned"]))
                        self.assertEqual(item["missing_text"], f"{missing:,}{axis['unit']}")
                met = [axis["label"] for axis in record["axes"] if not axis["short"]]
                thesis = {"demo-d02": True, "demo-d03": False, "demo-d04": True}.get(student_id)
                self.assertEqual(record["met"], met + (["졸업논문"] if thesis else []))
                self.assertEqual("thesis" in short, thesis is False)
                unchecked = [item["key"] for item in record["unchecked"]]
                self.assertEqual(unchecked, ["required_courses", "volunteering"] if thesis is not None else ["thesis", "career", "volunteering"])
                self.assertEqual(set(unchecked) & (set(short) | {axis["key"] for axis in record["axes"]}), set())
                # 첫 줄이 모자란 요건을 모두, 얼마나 모자란지까지 적는다.
                self.assertTrue(record["headline"].startswith(f"졸업까지 {len(short)}가지가 부족합니다: "))
                for item in record["shortages"]:
                    self.assertIn(" ".join(filter(None, (item["label"], item["missing_text"]))), record["headline"])

    def test_actions_are_the_verified_pages_of_the_shortages(self):
        for student_id in STUDENT_IDS:
            record = self.records[student_id]["ko"]
            with self.subTest(student_id=student_id):
                wanted = [item["action"] for item in record["shortages"] if item["action"]]
                wanted += ["counseling_center"] if record["warning"]["status"] == "current" else []
                self.assertEqual([action["key"] for action in record["actions"]], list(dict.fromkeys(wanted)))
                for action in record["actions"]:
                    self.assertEqual((action["label"], action["url"]), ACTIONS[action["key"]])
                for item in record["shortages"]:
                    self.assertEqual(item["action"], {
                        "extracurricular": "biskit", "major_required": "department_notices", "thesis": "department_notices",
                    }.get(item["key"], "department_notices" if item["key"] == "major" and item["courses"] else None))
        self.assertTrue(all(url.startswith("https://") and "kumoh.ac.kr/" in url for _, url in ACTIONS.values()))

    def test_course_lists_say_what_can_be_taken_next_term(self):
        def courses(student_id, key):
            item = next(item for item in self.records[student_id]["ko"]["shortages"] if item["key"] == key)
            return {course["code"]: (course["status"], course["next_term"]) for course in item["courses"]}

        # 다음 학기는 1학기다. 1학기에 열리고, 편성 학년이 되었고, 선수과목을 마친 과목만 바로 신청할 수 있다.
        self.assertEqual(courses("demo-d05", "major_required"), {
            "GA3020": ("upcoming", True), "GA3028": ("upcoming", False), "GA3033": ("upcoming", False),
        })
        self.assertEqual(courses("demo-d06", "major_required"), {
            "GA3006": ("retake", True), "GA3020": ("upcoming", True), "GA3028": ("upcoming", False), "GA3033": ("upcoming", False),
        })
        self.assertEqual(courses("demo-d07", "major_required"), {
            "GA3044": ("behind", False), "GA3012": ("behind", False), "GA3015": ("behind", False),
            "GA3020": ("upcoming", True), "GA3028": ("upcoming", False), "GA3033": ("upcoming", False),
        })
        self.assertEqual(courses("demo-d07", "general"), {"LA0366": ("behind", True), "LA0513": ("behind", False)})
        self.assertEqual(courses("demo-d08", "major_required"), {
            "GA3006": ("retake", True), "GA3012": ("retake", False), "GA3020": ("upcoming", True),
            "GA3028": ("upcoming", False), "GA3033": ("upcoming", False),
        })
        # 2023학년도 입학자는 전공필수 전체 목록을 확인하지 못해 상태를 매기지 않는다(open).
        self.assertEqual(courses("demo-d03", "major"), {
            "GA3012": ("open", False), "GA3028": ("open", False), "GA3033": ("open", True),
        })

    def test_how_sentences_carry_the_numbers_calculated_by_hand(self):
        def how(student_id, key):
            return next(item["how"] for item in self.records[student_id]["ko"]["shortages"] if item["key"] == key)

        # 72학점 = 전공 44 + 교양 7 + 자유롭게 21. 18학점씩 4학기, 다음 학기가 15학점이면 15 + 18×4 = 87이라 5학기.
        self.assertEqual(how("demo-d08", "total_credits"), (
            "이 가운데 전공 44학점, 교양 7학점은 영역이 정해져 있고, 나머지 21학점은 일반선택 등 어떤 과목으로 채워도 됩니다. "
            "정규학기에 최대 18학점씩 들으면 적어도 4학기가 더 필요합니다. "
            "학사경고로 다음 학기가 15학점으로 제한되면 적어도 5학기가 더 필요합니다."
        ))
        # 46학점 = 전공 30 + 자유롭게 16. 18학점씩 3학기.
        self.assertIn("전공 30학점은 영역이 정해져 있고, 나머지 16학점은", how("demo-d03", "total_credits"))
        self.assertIn("적어도 3학기가", how("demo-d03", "total_credits"))
        self.assertNotIn("학사경고", how("demo-d03", "total_credits"))
        # 880점 ÷ 남은 4학기 = 220점, 690 ÷ 4 = 172.5 → 173점.
        self.assertIn("남은 4학기 동안 학기마다 220점씩", how("demo-d08", "extracurricular"))
        self.assertIn("학기마다 173점씩", how("demo-d06", "extracurricular"))
        # 여덟 학기를 마친 학생에게는 남은 학기로 나눈 값을 적지 않는다. 대신 기준이 어떻게 정해졌는지 적는다.
        self.assertNotIn("씩 모으면", how("demo-d02", "extracurricular"))
        self.assertIn("남아 있던 4학기에 학기마다 125점", how("demo-d02", "extracurricular"))
        # F 두 과목(6학점)이 C+가 되면 (119.5 + 15) / 64 = 2.1015…
        self.assertIn("전체 평점평균이 2.10까지 오릅니다", how("demo-d08", "gpa"))
        self.assertIn("남은 필수 과목은 디지털문해력(LA0366), 선형대수학(LA0513)입니다.", how("demo-d07", "general"))
        self.assertIn("교양선택은 8학점을 더 고르면 됩니다.", how("demo-d07", "general"))

    def test_prerequisites_are_checked_before_saying_next_term(self):
        def progress(code, grade):
            # 3학년까지 여섯 학기를 마쳤으므로 다음은 4학년 1학기다.
            terms = tuple((2030 + index // 2, index % 2 + 1) for index in range(6))
            return Progress((
                Attempt(terms[-1], code, "major_required", 3, grade, former=False, retake=False, replaced=False),
            ), terms)

        # 창의설계프로젝트1(GA3033)은 소프트웨어프로젝트(GA3011)를 마쳐야 듣는다. 종전 과목 어드벤처디자인(CD0086)도 같은 과목이다.
        self.assertTrue(progress("GA3011", "D0").can_take_next("GA3033"))
        self.assertTrue(progress("CD0086", "B0").can_take_next("GA3033"))
        self.assertFalse(progress("GA3011", "F").can_take_next("GA3033"))
        self.assertFalse(progress("GA3012", "A0").can_take_next("GA3033"))

    def test_credits_beyond_one_area_do_not_fill_another(self):
        def general(student_id, transcript):
            with patch.dict(TRANSCRIPTS, {student_id: transcript}):
                record = build_student_record(student_id)
            total, area = (next(axis for axis in record.axes if axis.key == key) for key in ("total_credits", "general"))
            short = next(item for item in record.shortages if item.key == "general")
            return total.progress_text, area.progress_text, [part.missing_text for part in short.parts]

        extra = (Enrollment((2026, 2), "B0", kind="general_elective", credits=3),) * 6
        # D07은 교양이 25/39학점이고 교양선택 8학점이 모자란다. 18학점을 더 들어도 8학점만 세고, 총학점에는 모두 더한다.
        self.assertEqual(general("demo-d07", TRANSCRIPTS["demo-d07"] + extra), ("85/130학점", "33/39학점", ["3학점", "3학점", None]))
        # D03의 교양필수 한 과목(LA0299, 2학점)을 빼면 교양선택을 아무리 더 들어도 그 2학점은 남는다. 84 - 2 + 18 = 100학점.
        without = tuple(entry for entry in TRANSCRIPTS["demo-d03"] if entry.code != "LA0299")
        self.assertEqual(general("demo-d03", without + extra), ("100/130학점", "34/36학점", ["2학점", None, None]))

    def test_major_follows_the_same_paths_as_the_diagnosis(self):
        # 전공은 기본전공 40학점과, 총 전공 70학점·심화전공 둘 가운데 하나를 채우면 된다. 전에는 총 전공 70학점만 보아 진단과 거꾸로 말했다(2027-01-01).
        cohort = next(history for history in COURSE_HISTORIES if history.student_id == "demo-d05")
        majors = {course.code for course in curriculum.MAJOR_COURSES}
        others = tuple(entry for entry in TRANSCRIPTS["demo-d05"] if entry.code not in majors)
        required = [course.code for course in curriculum.MAJOR_COURSES if course.kind == "전필"]
        chosen = [code for module in curriculum.BASIC_MAJOR for code in module.elective if code not in required]
        track = curriculum.TRACKS["system_software"]

        def pick(codes, least, taken=()):
            """앞에서부터 least학점이 될 때까지 고른다."""
            picked = list(taken)
            for code in codes:
                if sum(curriculum.COURSES[each].credits for each in picked) >= least:
                    break
                if code not in picked:
                    picked.append(code)
            return picked

        def judged(codes):
            rows = others + tuple(Enrollment((2026, 2), "B0", code) for code in codes)
            history = replace(cohort, taken=rows)
            with patch.dict(TRANSCRIPTS, {"demo-d05": rows}), patch.object(student_record, "COURSE_HISTORIES", (history,)):
                record = build_student_record("demo-d05")
            axes = {axis.key: axis for axis in record.axes}
            met = next(item for item in diagnose(history).items if item.id == "major_paths").status == "met"
            return axes["major"], axes["major_required"], met

        basic, advanced = pick(chosen, 40, required), pick(track.elective, track.credits, track.choice[:track.choice_courses])
        # 심화전공으로 채운 학생: 70학점이 안 되어도 채운 것이다.
        major, _, met = judged(basic + advanced)
        self.assertTrue(met)
        self.assertFalse(major.short)
        self.assertEqual(major.required, track.major_credits)
        self.assertLess(major.earned, 70)
        # 전공을 70학점 넘게 들었어도 기본전공이 모자라면 모자란 것이다. 무엇이 모자란지 이름으로 말한다.
        electives_only = [code for code in majors if code not in {each for module in curriculum.BASIC_MAJOR for each in (*module.required, *module.elective)}]
        major, _, met = judged(sorted(electives_only))
        self.assertFalse(met)
        self.assertGreaterEqual(sum(curriculum.COURSES[code].credits for code in electives_only), 70)
        self.assertEqual((major.label, major.short, major.required), ("기본전공", True, curriculum.BASIC_MAJOR_CREDITS))
        # 아무렇게나 들은 학생 300명에서도 두 판정이 같다. 전공필수는 학적 정보에서 따로 보므로 둘을 함께 견준다.
        dice, results = random.Random(7), set()
        for _ in range(300):
            share = dice.random()
            codes = [course.code for course in curriculum.MAJOR_COURSES if dice.random() < (1 if course.kind == "전필" and share > 0.3 else share)]
            major, needed, met = judged(codes)
            self.assertEqual(not major.short and not needed.short, met, codes)
            results.add(met)
        self.assertEqual(results, {True, False})

    def test_parts_carry_the_length_of_their_bar(self):
        # 화면은 세부 항목에도 큰 항목과 같은 막대를 그린다(2027-01-01). 모자란 항목의 막대는 끝까지 차지 않고, 채운 항목은 꼭 1이다.
        seen = 0
        for student_id in TRANSCRIPTS:
            for item in build_student_record(student_id).shortages:
                for part in item.parts:
                    seen += 1
                    with self.subTest(student_id=student_id, part=part.label):
                        done, needed = (float(number.replace(",", "")) for number in re.match(r"([\d.,]+)/([\d.,]+)", part.progress_text).groups())
                        self.assertAlmostEqual(part.ratio, min(1.0, done / needed), delta=0.001)
                        self.assertEqual(part.ratio == 1.0, part.missing_text is None)
        self.assertGreater(seen, 10)
        career = next(item for item in build_student_record("demo-d02").shortages if item.key == "career")
        self.assertEqual([(part.progress_text, part.ratio, part.missing_text) for part in career.parts], [("8/8회", 1.0, None), ("3/4회", 0.75, "1회")])

    def test_nothing_short_says_so(self):
        done = replace(graduation_rules.DEMO_RECORD, mileage=500, counseling_years=(1, 2, 3, 4))
        with patch.object(graduation_rules, "DEMO_RECORD", done):
            record = build_student_record("demo-d02")
        self.assertEqual(record.headline, "확인한 졸업 요건을 모두 채웠습니다.")
        self.assertEqual((record.shortages, record.actions), ([], []))
        self.assertEqual(len(record.met), 7)
        # 판정하지 않은 요건은 채웠다고 하지 않는다.
        self.assertEqual([item.key for item in record.unchecked], ["required_courses", "volunteering"])

    def test_basis_names_only_what_was_used(self):
        for student_id in STUDENT_IDS:
            record = self.records[student_id]["ko"]
            with self.subTest(student_id=student_id):
                for source in record["basis"] + record["warning"]["basis"]:
                    self.assertTrue(source["source_url"].startswith("https://"))
                    self.assertTrue(source["applied_rule"] and source["source_title"])
                self.assertEqual([source["source_title"] for source in record["warning"]["basis"]], [
                    "국립금오공과대학교 학칙 제41조, 제57조", "국립금오공과대학교 학사운영 규정 제178조, 제178조의2",
                ])
                self.assertIn("국립금오공과대학교 학칙 제53조, 제56조, 제64조", [source["source_title"] for source in record["basis"]])

    def test_other_languages_change_only_the_text(self):
        for student_id in STUDENT_IDS:
            korean = without_text(self.records[student_id]["ko"])
            for lang in ("en", "zh", "hi"):
                with self.subTest(student_id=student_id, lang=lang):
                    record = self.records[student_id][lang]
                    self.assertIsNone(HANGUL.search(json.dumps(record, ensure_ascii=False)))
                    translated = without_text(record)
                    # met과 steps는 글의 목록이라 개수만 같다.
                    for body in (korean, translated):
                        self.assertTrue(all(isinstance(text, str) and text for text in body["met"] + body["warning"]["steps"]))
                    self.assertEqual(len(translated.pop("met")), len(korean["met"]))
                    self.assertEqual(len(translated["warning"].pop("steps")), len(korean["warning"]["steps"]))
                    expected = json.loads(json.dumps(korean))
                    del expected["met"], expected["warning"]["steps"]
                    self.assertEqual(translated, expected)


class WarningTest(unittest.TestCase):
    """학사경고. 한 학기 평점평균 1.75 미만, 연속 2회면 15학점 제한, 통산 4회면 제적(학칙 제57조·제41조)."""

    def warning(self, student_id):
        return build_student_record(student_id).warning

    def test_one_student_is_on_warning_and_one_was(self):
        current = self.warning("demo-d08")
        self.assertEqual((current.status, current.total, current.consecutive, current.credit_cap), ("current", 2, 2, 15))
        self.assertEqual([(term.id, term.gpa) for term in current.terms], [("2026-1", "1.50"), ("2026-2", "1.50")])
        self.assertEqual((current.threshold, current.dismissal_total), ("1.75", 4))
        self.assertEqual(current.headline, "지금 학사경고 상태입니다. 통산 2회, 연속 2회입니다.")
        self.assertEqual(len(current.steps), 4)
        self.assertIn("한 번 이상 상담받아야 합니다", current.steps[0])
        self.assertIn("다음 학기(2027학년도 1학기) 수강신청이 최대 15학점으로 제한될 수 있습니다", current.steps[1])
        self.assertIn("2회 더 받으면 통산 4회가 되어 제적됩니다", current.steps[2])
        self.assertIn("취소되지 않습니다", current.steps[3])

        past = self.warning("demo-d03")
        self.assertEqual((past.status, past.total, past.consecutive, past.credit_cap), ("past", 1, 0, None))
        self.assertEqual([(term.id, term.gpa) for term in past.terms], [("2024-2", "1.38")])
        # 지금 경고 상태가 아니면 상담과 학점 제한은 적지 않는다.
        self.assertEqual(len(past.steps), 2)
        self.assertIn("3회 더 받으면", past.steps[0])

        for student_id in set(STUDENT_IDS) - {"demo-d08", "demo-d03"}:
            with self.subTest(student_id=student_id):
                none = self.warning(student_id)
                self.assertEqual((none.status, none.total, none.consecutive, none.terms, none.steps), ("none", 0, 0, [], []))

    def test_the_second_counseling_center_has_one_name_everywhere(self):
        # 학사운영 규정 제178조의2가 정한 상담처다. 이름이 2026-12-24 개정(제81차)에서 바뀌었다. 내 기록, 지도의 장소 안내,
        # 공지 지도의 부서가 다른 이름을 쓰면 학생은 서로 다른 곳으로 안다.
        names = {
            "ko": "AX교수학습센터", "en": "AX Center for Teaching and Learning", "zh": "AX 教学学习中心", "hi": "AX शिक्षण-अधिगम केंद्र",
        }
        self.assertEqual(set(names), set(LANGS))
        building = next(place for place in CAMPUS_PLACES if place.id == "venture-hall")
        office = next(rule.office for rule in OFFICE_RULES if rule.writer == names["ko"])
        for lang, name in names.items():
            with self.subTest(lang=lang):
                self.assertIn(name, build_student_record("demo-d08", lang).warning.steps[0])
                self.assertIn(name, localize_place(building, lang).purpose)
                self.assertEqual(localize_office(office, lang).label, name)

    def test_no_warned_term_falls_under_the_exemption(self):
        # 졸업소요학점을 넘긴 학생과 졸업 최종학기 학생은 제외한다(제57조 ① 단서). 그런 학기에 경고를 매긴 기록이 없어야 한다.
        for student_id in STUDENT_IDS:
            progress = read_progress(student_id)
            for term in progress.warned:
                with self.subTest(student_id=student_id, term=term):
                    earned = sum(row.credits for row in progress.passed if row.term < term)
                    self.assertLess(earned, 130)
                    self.assertLess(progress.terms.index(term) + 1, student_record.STUDY_TERMS)

    def test_boundary_and_streak(self):
        def progress(*grades_by_term):
            terms = tuple((2030 + index // 2, index % 2 + 1) for index in range(len(grades_by_term)))
            return Progress(tuple(
                Attempt(term, None, "free_elective", 3, grade, former=False, retake=False, replaced=False)
                for term, grades in zip(terms, grades_by_term) for grade in grades
            ), terms)

        # C0과 D+의 평균은 정확히 1.75다. 미만이 아니므로 경고가 아니다.
        self.assertEqual(progress(("C0", "D+")).warned, ())
        self.assertEqual(progress(("D+", "D+", "C0")).warned, ((2030, 1),))
        low, good = ("D0",), ("B0",)
        for terms, total, streak in (
            ((good, good), 0, 0), ((low, good), 1, 0), ((good, low), 1, 1), ((low, good, low), 2, 1),
            ((low, low), 2, 2), ((low, low, good), 2, 0), ((low, low, low), 3, 3),
        ):
            with self.subTest(terms=terms):
                self.assertEqual((len(progress(*terms).warned), progress(*terms).streak), (total, streak))


class PhraseTableTest(unittest.TestCase):
    """언어를 더할 때 자리({courses} 같은 것)를 빠뜨리면 화면에 오류가 난다. 표만 보고 먼저 걸러 낸다."""

    @staticmethod
    def slots(text):
        return sorted(name for _, name, _, _ in string.Formatter().parse(text) if name is not None)

    def test_every_language_has_the_same_slots(self):
        for table in (LABELS, SENTENCES):
            for korean, (english, chinese) in table.entries().items():
                translations = (english, chinese, HINDI[korean])
                with self.subTest(korean=korean):
                    self.assertEqual(len(translations), len(LANGS) - 1)
                    for text in translations:
                        self.assertEqual(self.slots(text), self.slots(korean))
                        self.assertIsNone(HANGUL.search(text))

    def test_korean_sentences_avoid_particles_after_free_names(self):
        # 「자료구조은」 같은 말이 나오지 않게, 끝 글자를 모르는 자리 뒤에 받침에 따라 바뀌는 조사를 두지 않는다.
        # {semesters}는 「4학기」처럼 단위로 끝나고 {parts}는 「7학점」으로 끝나서 괜찮다.
        free = re.compile(r"\{(?:course|courses|list|label|term|terms|years)\}\)?(?:은|는|이|가|을|를|과|와|으로|로)(?![가-힣])")
        for korean in SENTENCES.entries():
            with self.subTest(korean=korean):
                self.assertIsNone(free.search(korean))


class RecordAddressTest(unittest.TestCase):
    """주소로 물었을 때의 응답. 서버를 띄우지 않는다."""

    def setUp(self):
        self.app = create_app()

    def test_each_student_id_returns_that_record(self):
        for student_id in STUDENT_IDS:
            for lang in LANGS:
                with self.subTest(student_id=student_id, lang=lang):
                    response = get(self.app, f"{ENDPOINT}?student_id={student_id}&lang={lang}")
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.json(), build_student_record(student_id, lang).model_dump(mode="json"))
                    self.assertEqual(response.json()["profile"]["id"], student_id)
                    self.assertIs(response.json()["profile"]["is_fictional"], True)
                    self.assertEqual(response.headers["cache-control"], "no-store")
                    self.assertNotIn("set-cookie", response.headers)
                    StudentRecordResponse.model_validate(response.json())
            # lang을 빼면 한국어다.
            self.assertEqual(get(self.app, f"{ENDPOINT}?student_id={student_id}").body,
                             get(self.app, f"{ENDPOINT}?student_id={student_id}&lang=ko").body)

    def test_label_and_scenario_match_the_student_list(self):
        for lang in LANGS:
            students = get(self.app, f"/api/v1/demo-students?lang={lang}").json()["students"]
            for student in students:
                with self.subTest(student_id=student["id"], lang=lang):
                    profile = get(self.app, f"{ENDPOINT}?student_id={student['id']}&lang={lang}").json()["profile"]
                    self.assertEqual({key: profile[key] for key in student}, student)

    def test_unknown_students_get_one_fixed_404(self):
        for value in ("demo-d01", "demo-d09", "DEMO-D05", "demo-d05%20", "20990008", ""):
            with self.subTest(student_id=value):
                response = get(self.app, f"{ENDPOINT}?student_id={value}")
                self.assertEqual(response.status, 404)
                self.assertEqual(response.json(), {"detail": "가상 학생을 찾을 수 없습니다."})
                self.assertEqual(response.headers["cache-control"], "no-store")

    def test_missing_id_and_other_languages_get_the_fixed_400(self):
        # 졸업 요건 진단과 달리 기본 학생이 없다. 로그인하지 않은 화면이 남의 성적을 보지 않게 한다.
        for target in (ENDPOINT, f"{ENDPOINT}?lang=ko", f"{ENDPOINT}?student_id=demo-d05&lang=ja"):
            with self.subTest(target=target):
                response = get(self.app, target)
                self.assertEqual(response.status, 400)
                self.assertEqual(response.json(), {"detail": VALIDATION_ERROR_MESSAGE})

    def test_openapi_lists_the_address(self):
        document = call_app(self.app, "GET", "/openapi.json").json()
        self.assertEqual(set(document["paths"][ENDPOINT]["get"]["responses"]), {"200", "400", "404"})


class SpecTest(unittest.TestCase):
    """API 명세(api/docs/API_SPEC.md)의 예시가 실제 응답과 같은지. 「…」은 줄여 적은 자리다."""

    @classmethod
    def setUpClass(cls):
        cls.text = (Path(__file__).resolve().parents[1] / "docs" / "API_SPEC.md").read_text(encoding="utf-8")

    def section(self, title, until):
        start = self.text.index(title)
        return self.text[start:self.text.index(until, start + len(title))]

    def assert_example(self, example, actual, path=""):
        if isinstance(example, dict):
            self.assertEqual(list(example), list(actual), path)
            for key, value in example.items():
                self.assert_example(value, actual[key], f"{path}.{key}")
        elif isinstance(example, list):
            # 예시는 목록의 일부만 보인다. 예시의 항목은 실제 목록에 있어야 한다.
            for item in example:
                errors = []
                for candidate in actual:
                    try:
                        self.assert_example(item, candidate, f"{path}[]")
                        break
                    except AssertionError as error:
                        errors.append(str(error))
                else:
                    self.fail(f"{path}: 실제 응답에 없는 예시 {item!r} ({errors[:1]})")
        elif isinstance(example, str) and "…" in example:
            self.assertRegex(actual, "^" + ".*".join(map(re.escape, example.split("…"))) + "$", path)
        else:
            self.assertEqual(example, actual, path)

    def test_the_record_example_is_a_real_response(self):
        section = self.section("## GET /student-record", "\n## ")
        example = json.loads(re.search(r"```json\n(.*?)```", section, re.DOTALL).group(1))
        self.assert_example(example, build_student_record("demo-d08").model_dump(mode="json"))

    def test_the_chat_example_is_a_real_response(self):
        section = self.section("### 내 기록으로 답하기", "\n### ")
        example = json.loads(re.search(r"```json\n(.*?)```", section, re.DOTALL).group(1))
        response = call_app(create_app(), "POST", "/api/v1/chat", json_body={
            "message": "나 졸업학점 얼마나 남았어?", "use_academic_data": True, "student_id": "demo-d02",
        }).json()
        # 가상 앱에는 학칙 색인이 없어 인용이 비어 있고, 대화 번호는 요청마다 다르다.
        self.assertEqual(set(example.pop("citations")[0]), {"article_path", "document", "effective_date", "snippet", "source_url"})
        self.assertEqual((response.pop("citations"), example.pop("session_id")), ([], "uuid"))
        response.pop("session_id")
        self.assert_example(example, response)
        for topic in ("graduation", "credits", "required_courses", "extracurricular", "grades", "warning"):
            self.assertIn(f"| `{topic}` |", section)

    def test_every_link_is_the_page_named_in_the_source_list(self):
        sources = (Path(__file__).resolve().parents[1] / "docs" / "OFFICIAL_SOURCES.md").read_text(encoding="utf-8")
        rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in sources.splitlines() if line.startswith("| ")]
        address = {row[0]: row[3] for row in rows if len(row) == 7}
        for link, name in (
            (ACTIONS["biskit"][1], "국립금오공과대학교 학생역량관리시스템(BISKIT)"),
            (ACTIONS["department_notices"][1], "컴퓨터공학전공 공지사항"),
            (ACTIONS["counseling_center"][1], "학생상담센터"),
            (student_record.ACADEMIC_REGULATIONS_URL, "국립금오공과대학교 학칙 (규정집 게시글 512974)"),
            (student_record.AFFAIRS_REGULATIONS_URL, "국립금오공과대학교 학사운영 규정 (규정집 게시글 469801)"),
        ):
            with self.subTest(name=name):
                self.assertEqual(address[name], link)
        self.assertEqual(len(ACTIONS), 3)

    def test_every_account_is_listed_where_accounts_are_listed(self):
        login, students = self.section("## POST /demo-login", "\n## "), self.section("## GET /demo-students", "\n## ")
        for number, password, student_id in DEMO_ACCOUNTS:
            with self.subTest(student_id=student_id):
                self.assertIn(f"| `{number}` | `{password}` | `{student_id}` |", login)
                self.assertIn(f'"id": "{student_id}"', students)
        example = json.loads(re.search(r"```json\n(.*?)```", students, re.DOTALL).group(1))
        self.assertEqual(example, get(create_app(), "/api/v1/demo-students").json())


if __name__ == "__main__":
    unittest.main()

"""옮겨 적은 컴퓨터공학전공 교육과정표가 책자에 찍힌 합계와 맞는지 다시 센다.

영수증의 품목을 하나씩 다시 더해 맨 아래 합계와 견주는 것과 같다. 아래 숫자는 「2026학년도 교육과정 운영기준 및
편성표」 컴퓨터공학전공 장(2025학년도 이후 입학자)에 찍힌 값이고, 쪽 번호는 책자에 찍힌 번호다.

과목 하나의 학점·구분·학기·코드가 바뀌면 검사가 실패한다는 것도 확인한다. 실제 표는 건드리지 않고, 한 군데만 바꾼
표를 새로 만들어 같은 검사에 넣어 본다.
"""

import sys
import unittest
from dataclasses import FrozenInstanceError, dataclass, replace
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.graduation_demo import GraduationBasis
from app.services import curriculum_ce as curriculum
from app.services.curriculum_ce import Course, Module, Track


# 406쪽 전공교육과정 편성표의 합계. 값은 (과목 수, 학점)이다.
MAJOR_TOTAL = (44, 131)
KIND_TOTALS = {"전필": (10, 29), "전선": (34, 102)}
# 학기별 소계. 1학년 1학기에는 전공 과목이 없어 줄이 없다.
TERM_SUBTOTALS = {
    (1, 2): (5, 14), (2, 1): (7, 21), (2, 2): (8, 24), (3, 1): (7, 21),
    (3, 2): (7, 21), (4, 1): (6, 18), (4, 2): (4, 12),
}
# 404쪽 교양 필수과목: 기초교양과 학문기초.
GENERAL_BASIC_TOTAL = (3, 8)
GENERAL_FOUNDATION_TOTAL = (4, 12)
# 403쪽 이수기준표.
REQUIREMENTS = {
    "GRADUATION_CREDITS": 130, "GENERAL_BASIC_CREDITS": 8, "GENERAL_FOUNDATION_CREDITS": 12,
    "GENERAL_ELECTIVE_CREDITS": 19, "BASIC_MAJOR_CREDITS": 40, "BASIC_MAJOR_REQUIRED_CREDITS": 29,
}
# 409쪽 심화전공: (이수학점, 선택필수로 들어야 하는 과목 수, 그 학점, 기본전공과 합친 학점).
TRACK_NUMBERS = {"system_software": (24, 3, 9, 64), "application_software": (27, 4, 12, 67)}
CHOICE_POOL = 5  # 선택필수는 다섯 과목 가운데 고른다.
# 417쪽 선수과목표: 과목 → 먼저 이수해야 하는 과목.
PREREQUISITES = {"GA3040": "GA3020", "GA3033": "GA3011", "GA3019": "GA3006"}
PREREQUISITE_NAMES = {
    ("커널및시스템프로그래밍", "운영체제"),
    ("창의설계프로젝트1(종합설계)", "소프트웨어프로젝트"),
    ("알고리즘1", "자료구조"),
}
PAGES = {
    "requirements": "403", "general": "404", "major_table": "406", "basic_major": "408",
    "tracks": "409", "prerequisites": "417",
}
APPLIES_TO = "컴퓨터공학전공 2025학년도 이후 입학자 기준"
SOURCE_TITLE = "2026학년도 교육과정 운영기준 및 편성표 · 컴퓨터공학전공"
OFFICIAL_URL = "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?articleNo=573575&mode=view"

# 옮겨 적은 날(2026-12-22)의 과목 자리: (학년, 학기, 구분) → 과목 코드.
# 합계는 두 과목을 맞바꾼 표를 잡지 못한다. 그런 변경까지 알아차리려고 자리를 따로 적어 둔다.
PLACEMENT = {
    (1, 1, "교필"): "LA0299 LA0366 LA0500 LA0514",
    (1, 2, "교필"): "LA0365 LA0513 LA0515",
    (1, 2, "전필"): "GA3001 GA3044",
    (1, 2, "전선"): "GA3002 GA3003 GA3004",
    (2, 1, "전필"): "GA3005 GA3006",
    (2, 1, "전선"): "GA3007 GA3008 GA3009 GA3010 GA3043",
    (2, 2, "전필"): "GA3011 GA3012 GA3015",
    (2, 2, "전선"): "GA3013 GA3014 GA3016 GA3017 GA3018",
    (3, 1, "전필"): "GA3020",
    (3, 1, "전선"): "GA3019 GA3021 GA3022 GA3023 GA3024 GA3025",
    (3, 2, "전필"): "GA3028",
    (3, 2, "전선"): "GA3026 GA3027 GA3029 GA3030 GA3031 GA3032",
    (4, 1, "전필"): "GA3033",
    (4, 1, "전선"): "GA3034 GA3035 GA3036 GA3037 GA3038",
    (4, 2, "전선"): "GA3039 GA3040 GA3041 GA3042",
}
# 3학점이 아닌 과목은 둘뿐이다.
OTHER_CREDITS = {"GA3044": 2, "LA0299": 2}
# 같은 날의 묶음별 과목. 기본전공(408쪽)은 모듈 이름 → (필수, 선택), 심화전공(409쪽)은 id → (선택필수, 선택)이다.
# 두 심화전공에 함께 나오는 과목을 한쪽에서만 바꾸면 합계로는 알 수 없어서 적어 둔다.
MODULE_COURSES = {
    "컴퓨터기초": ("GA3005 GA3006 GA3044", "GA3002 GA3003 GA3004 GA3010"),
    "프로젝트": ("GA3011 GA3028 GA3033", "GA3039"),
    "시스템기초": ("GA3001 GA3015 GA3020", ""),
    "컴퓨터응용": ("GA3012", "GA3009 GA3016 GA3043"),
}
TRACK_COURSES = {
    "system_software": (
        "GA3007 GA3013 GA3014 GA3019 GA3021",
        "GA3017 GA3022 GA3026 GA3029 GA3030 GA3034 GA3035 GA3040 GA3041 GA3042",
    ),
    "application_software": (
        "GA3007 GA3008 GA3019 GA3026 GA3027",
        "GA3017 GA3018 GA3021 GA3023 GA3024 GA3025 GA3031 GA3032 GA3035 GA3036 GA3037 GA3038 GA3042",
    ),
}
ALL_TERMS = tuple((year, semester) for year in (1, 2, 3, 4) for semester in (1, 2))
UNUSED_CODE = "GA3099"  # 표에 없는 코드


@dataclass(frozen=True)
class Table:
    """검사에 넣는 표 한 벌. 기본값은 실제 표다."""

    major: tuple[Course, ...] = curriculum.MAJOR_COURSES
    basic: tuple[Course, ...] = curriculum.GENERAL_BASIC
    foundation: tuple[Course, ...] = curriculum.GENERAL_FOUNDATION
    modules: tuple[Module, ...] = curriculum.BASIC_MAJOR
    tracks: tuple[Track, ...] = tuple(curriculum.TRACKS.values())
    prerequisites: tuple[tuple[str, str], ...] = tuple(curriculum.PREREQUISITES.items())

    @property
    def courses(self) -> tuple[Course, ...]:
        return (*self.major, *self.basic, *self.foundation)


REAL = Table()


def changed(table: Table, group: str, target: str, /, **values) -> Table:
    """group 묶음에서 코드가 target인 과목의 값만 바꾼 새 표."""
    courses = tuple(
        replace(course, **values) if course.code == target else course for course in getattr(table, group)
    )
    return replace(table, **{group: courses})


def count_and_credits(courses) -> tuple[int, int]:
    return len(courses), sum(course.credits for course in courses)


def grouped(courses, key) -> dict:
    """과목을 key로 묶어 묶음마다 (과목 수, 학점)을 다시 센다."""
    groups = {}
    for course in courses:
        groups.setdefault(key(course), []).append(course)
    return {name: count_and_credits(members) for name, members in groups.items()}


def credits_of(codes, major: dict[str, Course]) -> int:
    return sum(major[code].credits for code in codes if code in major)


def term(course: Course) -> tuple[int, int]:
    return course.year, course.semester


def joined(codes) -> str:
    return " ".join(sorted(codes))


class TableChecks:
    """표 한 벌을 책자의 숫자와 견주는 검사. 실제 표에도, 한 군데 바꾼 표에도 똑같이 쓴다."""

    def check_major_table(self, table):
        self.assertEqual(count_and_credits(table.major), MAJOR_TOTAL)
        self.assertEqual(grouped(table.major, lambda course: course.kind), KIND_TOTALS)
        self.assertEqual(grouped(table.major, term), TERM_SUBTOTALS)

    def check_general_table(self, table):
        self.assertEqual(count_and_credits(table.basic), GENERAL_BASIC_TOTAL)
        self.assertEqual(count_and_credits(table.foundation), GENERAL_FOUNDATION_TOTAL)
        self.assertEqual({course.kind for course in (*table.basic, *table.foundation)}, {"교필"})

    def check_listed_once(self, table):
        for field in ("code", "name"):
            values = [getattr(course, field) for course in table.courses]
            self.assertEqual(sorted(values), sorted(set(values)), field)
            self.assertTrue(all(value and value == value.strip() for value in values), field)

    def check_references(self, table):
        major = {course.code for course in table.major}
        referenced = {code for module in table.modules for code in (*module.required, *module.elective)}
        referenced |= {code for track in table.tracks for code in (*track.choice, *track.elective)}
        # 기본전공·심화전공 표가 가리키는 코드는 모두 편성표에 있다.
        self.assertEqual(sorted(referenced - major), [])
        # 거꾸로, 편성표의 전공 과목은 빠짐없이 기본전공이나 심화전공 표에 다시 나온다.
        self.assertEqual(sorted(major - referenced), [])
        known = {course.code for course in table.courses}
        for pair in table.prerequisites:
            self.assertEqual(sorted(set(pair) - known), [])

    def check_basic_major(self, table):
        major = {course.code: course for course in table.major}
        required = [code for module in table.modules for code in module.required]
        elective = [code for module in table.modules for code in module.elective]
        pool = required + elective
        self.assertEqual(len(pool), len(set(pool)))
        # 408쪽 기본전공의 필수 열 과목이 406쪽의 전공필수 열 과목과 같다.
        self.assertEqual(sorted(required), sorted(code for code, course in major.items() if course.kind == "전필"))
        self.assertEqual(
            (len(required), credits_of(required, major)),
            (KIND_TOTALS["전필"][0], REQUIREMENTS["BASIC_MAJOR_REQUIRED_CREDITS"]),
        )
        self.assertEqual({major[code].kind for code in elective if code in major}, {"전선"})
        # 필수 29학점에 선택 과목을 더하면 기본전공 40학점을 채울 수 있다.
        self.assertGreaterEqual(credits_of(pool, major), REQUIREMENTS["BASIC_MAJOR_CREDITS"])
        labels = [module.label for module in table.modules]
        self.assertEqual(len(labels), len(set(labels)))

    def check_tracks(self, table):
        major = {course.code: course for course in table.major}
        basic_pool = {code for module in table.modules for code in (*module.required, *module.elective)}
        self.assertEqual([track.id for track in table.tracks], list(TRACK_NUMBERS))
        for track in table.tracks:
            pool = (*track.choice, *track.elective)
            self.assertEqual(
                (track.credits, track.choice_courses, track.choice_credits, track.major_credits),
                TRACK_NUMBERS[track.id], track.id,
            )
            self.assertEqual(len(track.choice), CHOICE_POOL, track.id)
            self.assertEqual(len(pool), len(set(pool)), track.id)
            # 심화전공 과목은 기본전공 과목과 겹치지 않는다.
            self.assertEqual(sorted(basic_pool.intersection(pool)), [], track.id)
            self.assertEqual({major[code].kind for code in pool if code in major}, {"전선"}, track.id)
            # 선택필수는 모두 3학점이라 「세 과목 9학점」과 「네 과목 12학점」이 서로 맞는다.
            self.assertEqual({major[code].credits for code in track.choice if code in major}, {3}, track.id)
            self.assertEqual(track.choice_credits, 3 * track.choice_courses, track.id)
            self.assertEqual(track.major_credits, REQUIREMENTS["BASIC_MAJOR_CREDITS"] + track.credits, track.id)
            # 요건을 채울 만큼 과목이 있다.
            self.assertGreaterEqual(credits_of(pool, major), track.credits, track.id)

    def check_prerequisites(self, table):
        self.assertEqual(dict(table.prerequisites), PREREQUISITES)
        by_code = {course.code: course for course in table.courses}
        pairs = [(by_code[course], by_code[required]) for course, required in table.prerequisites
                 if course in by_code and required in by_code]
        self.assertEqual({(course.name, required.name) for course, required in pairs}, PREREQUISITE_NAMES)
        for course, required in pairs:
            # 먼저 들어야 하는 과목이 편성표에서 더 앞 학기에 있다.
            self.assertLess(term(required), term(course), course.code)

    def check_placement(self, table):
        placed = {}
        for course in table.courses:
            placed.setdefault((course.year, course.semester, course.kind), []).append(course.code)
        self.assertEqual({key: joined(codes) for key, codes in placed.items()}, PLACEMENT)
        self.assertEqual({course.code: course.credits for course in table.courses if course.credits != 3}, OTHER_CREDITS)

    def check_membership(self, table):
        self.assertEqual(
            {module.label: (joined(module.required), joined(module.elective)) for module in table.modules},
            MODULE_COURSES,
        )
        self.assertEqual(
            {track.id: (joined(track.choice), joined(track.elective)) for track in table.tracks}, TRACK_COURSES,
        )

    def check_booklet(self, table):
        """책자에 찍힌 숫자와 표끼리의 대응만 본다. 따로 적어 둔 자리표는 쓰지 않는다."""
        self.check_major_table(table)
        self.check_general_table(table)
        self.check_listed_once(table)
        self.check_references(table)
        self.check_basic_major(table)
        self.check_tracks(table)
        self.check_prerequisites(table)

    def assert_caught(self, check, table):
        with self.assertRaises(AssertionError):
            check(table)


class CurriculumTableTest(TableChecks, unittest.TestCase):
    def test_major_table_adds_up_to_44_courses_and_131_credits(self):
        self.check_major_table(REAL)
        self.assertNotIn((1, 1), {term(course) for course in REAL.major})
        self.assertEqual({course.kind for course in REAL.major}, {"전필", "전선"})

    def test_lecture_design_and_lab_hours_add_up_to_the_table_on_page_406(self):
        # (학년, 학기) → 과목 수, 이론, 설계, 실습. 책자의 「소계」 줄이다.
        printed = {
            (1, 2): (5, 12, 1, 2), (2, 1): (7, 20, 1, 0), (2, 2): (8, 20, 4, 0), (3, 1): (7, 20, 1, 0),
            (3, 2): (7, 16, 4, 2), (4, 1): (6, 13, 5, 0), (4, 2): (4, 8, 4, 0),
        }
        for (year, semester), total in printed.items():
            found = [curriculum.hours(course.code) for course in curriculum.MAJOR_COURSES if (course.year, course.semester) == (year, semester)]
            self.assertEqual((len(found), *map(sum, zip(*found))), total, (year, semester))
        for kind, total in {"전필": (19, 10, 0), "전선": (90, 10, 4)}.items():
            found = [curriculum.hours(course.code) for course in curriculum.MAJOR_COURSES if course.kind == kind]
            self.assertEqual(tuple(map(sum, zip(*found))), total, kind)

    def test_general_required_courses_add_up_to_8_and_12_credits(self):
        self.check_general_table(REAL)

    def test_requirement_numbers_match_page_403(self):
        self.assertEqual({name: getattr(curriculum, name) for name in REQUIREMENTS}, REQUIREMENTS)
        # 이수기준표의 학점이 과목표에서 다시 센 학점과 같다.
        self.assertEqual(curriculum.GENERAL_BASIC_CREDITS, count_and_credits(REAL.basic)[1])
        self.assertEqual(curriculum.GENERAL_FOUNDATION_CREDITS, count_and_credits(REAL.foundation)[1])
        self.assertEqual(curriculum.BASIC_MAJOR_REQUIRED_CREDITS, grouped(REAL.major, lambda course: course.kind)["전필"][1])
        general = curriculum.GENERAL_BASIC_CREDITS + curriculum.GENERAL_FOUNDATION_CREDITS + curriculum.GENERAL_ELECTIVE_CREDITS
        self.assertLessEqual(general + curriculum.BASIC_MAJOR_CREDITS, curriculum.GRADUATION_CREDITS)

    def test_no_course_is_listed_twice(self):
        self.check_listed_once(REAL)
        # 코드로 찾는 표도 과목을 하나도 잃지 않았다. 같은 코드가 둘이면 뒤의 것이 앞의 것을 덮어쓴다.
        self.assertEqual(len(curriculum.COURSES), len(REAL.courses))
        self.assertEqual(len(REAL.courses), 51)
        self.assertEqual(curriculum.COURSES, {course.code: course for course in REAL.courses})
        for course in REAL.major:
            self.assertRegex(course.code, r"^GA30[0-9]{2}$")
        for course in (*REAL.basic, *REAL.foundation):
            self.assertRegex(course.code, r"^LA0[0-9]{3}$")

    def test_every_module_track_and_prerequisite_code_is_in_the_table(self):
        self.check_references(REAL)
        for module in curriculum.BASIC_MAJOR:
            for code in (*module.required, *module.elective):
                self.assertIn(code, curriculum.COURSES)
        for track in curriculum.TRACKS.values():
            for code in (*track.choice, *track.elective):
                self.assertIn(code, curriculum.COURSES)
        for code, required in curriculum.PREREQUISITES.items():
            self.assertIn(code, curriculum.COURSES)
            self.assertIn(required, curriculum.COURSES)

    def test_basic_major_required_codes_are_the_ten_required_major_courses(self):
        self.check_basic_major(REAL)
        required = {code for module in curriculum.BASIC_MAJOR for code in module.required}
        self.assertEqual(len(required), 10)
        self.assertEqual(required, {course.code for course in curriculum.MAJOR_COURSES if course.kind == "전필"})

    def test_track_numbers_and_pools_match_page_409(self):
        self.check_tracks(REAL)
        self.assertEqual({key: track.id for key, track in curriculum.TRACKS.items()}, {key: key for key in TRACK_NUMBERS})
        basic_pool = {code for module in curriculum.BASIC_MAJOR for code in (*module.required, *module.elective)}
        for track in curriculum.TRACKS.values():
            self.assertFalse(basic_pool & {*track.choice, *track.elective}, track.id)
            self.assertTrue(track.label.endswith("심화전공"), track.id)

    def test_prerequisites_are_the_three_pairs_on_page_417(self):
        self.check_prerequisites(REAL)

    def test_each_course_sits_in_its_term_and_kind(self):
        self.check_placement(REAL)

    def test_module_and_track_lists_stay_as_transcribed(self):
        self.check_membership(REAL)
        self.assertEqual([module.label for module in curriculum.BASIC_MAJOR], list(MODULE_COURSES))

    def test_basis_carries_scope_page_and_official_url(self):
        self.assertEqual(curriculum.PAGES, PAGES)
        for name, page in PAGES.items():
            with self.subTest(name=name):
                # 쪽 번호는 컴퓨터공학전공 장(402~417쪽) 안에 있다.
                self.assertTrue(402 <= int(page) <= 417)
                basis = curriculum.basis(page)
                self.assertIsInstance(basis, GraduationBasis)
                self.assertEqual(basis.applied_rule, APPLIES_TO)
                self.assertEqual(basis.source_title, f"{SOURCE_TITLE} {page}쪽")
                self.assertEqual(basis.source_url, OFFICIAL_URL)
                self.assertEqual(basis.checked_on, date(2026, 11, 13))
        self.assertTrue(OFFICIAL_URL.startswith("https://www.kumoh.ac.kr/"))

    def test_course_rows_cannot_be_edited_in_place(self):
        with self.assertRaises(FrozenInstanceError):
            curriculum.COURSES["GA3006"].credits = 4
        self.assertEqual(curriculum.COURSES["GA3006"].credits, 3)


class ChangedTableTest(TableChecks, unittest.TestCase):
    """한 군데만 바꾼 표를 검사가 잡아내는지 본다."""

    def test_unchanged_table_passes_every_check(self):
        self.check_booklet(REAL)
        self.check_placement(REAL)
        self.check_membership(REAL)
        self.assertEqual(changed(REAL, "major", UNUSED_CODE, credits=9), REAL)

    def test_any_single_credit_change_breaks_a_total(self):
        for group, check in (
            ("major", self.check_major_table), ("basic", self.check_general_table),
            ("foundation", self.check_general_table),
        ):
            for course in getattr(REAL, group):
                for credits in (course.credits - 1, course.credits + 1):
                    with self.subTest(code=course.code, credits=credits):
                        self.assert_caught(check, changed(REAL, group, course.code, credits=credits))

    def test_any_single_kind_change_breaks_a_total(self):
        for course in REAL.major:
            kind = "전선" if course.kind == "전필" else "전필"
            with self.subTest(code=course.code, kind=kind):
                self.assert_caught(self.check_major_table, changed(REAL, "major", course.code, kind=kind))
        for group in ("basic", "foundation"):
            for course in getattr(REAL, group):
                with self.subTest(code=course.code):
                    self.assert_caught(self.check_general_table, changed(REAL, group, course.code, kind="전선"))

    def test_any_single_term_move_breaks_a_subtotal(self):
        for course in REAL.major:
            for year, semester in ALL_TERMS:
                if (year, semester) == term(course):
                    continue
                with self.subTest(code=course.code, year=year, semester=semester):
                    moved = changed(REAL, "major", course.code, year=year, semester=semester)
                    self.assert_caught(self.check_major_table, moved)

    def test_any_major_code_change_breaks_a_cross_reference(self):
        self.assertNotIn(UNUSED_CODE, curriculum.COURSES)
        for course in REAL.major:
            with self.subTest(code=course.code):
                self.assert_caught(self.check_references, changed(REAL, "major", course.code, code=UNUSED_CODE))

    def test_general_course_term_and_code_changes_are_caught_by_placement(self):
        # 교양 필수의 학기와 코드는 책자의 합계에 걸리지 않는다. 자리표가 잡는다.
        for group in ("basic", "foundation"):
            for course in getattr(REAL, group):
                with self.subTest(code=course.code):
                    moved = changed(REAL, group, course.code, semester=3 - course.semester)
                    self.check_general_table(moved)
                    self.assert_caught(self.check_placement, moved)
                    self.assert_caught(self.check_placement, changed(REAL, group, course.code, code="LA0999"))

    def test_swaps_that_keep_every_total_are_caught_by_placement(self):
        # 운영체제(3학년 1학기)와 오픈소스프로젝트(3학년 2학기)의 학기를 맞바꾼다. 둘 다 전공필수 3학점이다.
        swapped = changed(changed(REAL, "major", "GA3020", semester=2), "major", "GA3028", semester=1)
        self.check_booklet(swapped)
        self.assert_caught(self.check_placement, swapped)
        # 디지털공학(3학점)과 컴퓨터공학입문(2학점)의 학점을 맞바꾼다. 같은 학기의 전공필수다.
        swapped = changed(changed(REAL, "major", "GA3001", credits=2), "major", "GA3044", credits=3)
        self.check_major_table(swapped)
        self.assert_caught(self.check_placement, swapped)
        # 전공필수 하나와 전공선택 하나의 구분을 맞바꾸면 합계는 같아도 기본전공의 필수 열과 어긋난다.
        swapped = changed(changed(REAL, "major", "GA3012", kind="전선"), "major", "GA3016", kind="전필")
        self.check_major_table(swapped)
        self.assert_caught(self.check_basic_major, swapped)
        self.assert_caught(self.check_placement, swapped)

    def test_added_dropped_or_repeated_rows_are_caught(self):
        first = REAL.major[0]
        self.assert_caught(self.check_major_table, replace(REAL, major=(*REAL.major, first)))
        self.assert_caught(self.check_listed_once, replace(REAL, major=(*REAL.major, first)))
        self.assert_caught(self.check_major_table, replace(REAL, major=REAL.major[1:]))
        self.assert_caught(self.check_references, replace(REAL, major=REAL.major[1:]))
        self.assert_caught(self.check_general_table, replace(REAL, basic=REAL.basic[:-1]))
        self.assert_caught(self.check_general_table, replace(REAL, foundation=(*REAL.foundation, REAL.basic[0])))
        # 이름만 같은 과목을 다른 코드로 한 번 더 적어도 잡는다.
        again = replace(first, code=UNUSED_CODE)
        self.assert_caught(self.check_listed_once, replace(REAL, major=(*REAL.major, again)))

    def test_changed_basic_major_modules_are_caught(self):
        applied = REAL.modules[3]
        self.assertEqual((applied.required, applied.elective[0]), (("GA3012",), "GA3009"))
        # 필수와 선택을 한 과목씩 맞바꾼다.
        swapped = replace(applied, required=("GA3009",), elective=("GA3012", *applied.elective[1:]))
        self.assert_caught(self.check_basic_major, replace(REAL, modules=(*REAL.modules[:3], swapped)))
        # 필수 과목 하나를 빠뜨린다.
        dropped = replace(applied, required=())
        self.assert_caught(self.check_basic_major, replace(REAL, modules=(*REAL.modules[:3], dropped)))
        # 같은 과목을 두 모듈에 적는다.
        repeated = replace(applied, elective=(*applied.elective, "GA3002"))
        self.assert_caught(self.check_basic_major, replace(REAL, modules=(*REAL.modules[:3], repeated)))
        # 표에 없는 코드를 적는다.
        unknown = replace(applied, elective=(*applied.elective, UNUSED_CODE))
        self.assert_caught(self.check_references, replace(REAL, modules=(*REAL.modules[:3], unknown)))

    def test_changed_tracks_are_caught(self):
        system, application = REAL.tracks
        for name, track in (
            ("이수학점", replace(system, credits=21)),
            ("선택필수 과목 수", replace(system, choice_courses=2)),
            ("선택필수 학점", replace(system, choice_credits=12)),
            ("합친 학점", replace(system, major_credits=67)),
            ("선택필수 과목이 넷", replace(system, choice=system.choice[:-1])),
            ("선택필수와 선택에 같은 과목", replace(system, elective=(*system.elective, system.choice[0]))),
            ("기본전공 과목", replace(system, elective=(*system.elective, "GA3002"))),
        ):
            with self.subTest(change=name):
                self.assert_caught(self.check_tracks, replace(REAL, tracks=(track, application)))
        self.assert_caught(self.check_tracks, replace(REAL, tracks=(application, system)))
        self.assert_caught(self.check_tracks, replace(REAL, tracks=(system, replace(application, choice_courses=3))))
        unknown = replace(application, elective=(*application.elective, UNUSED_CODE))
        self.assert_caught(self.check_references, replace(REAL, tracks=(system, unknown)))

    def test_moving_a_shared_course_inside_one_track_is_caught_by_membership(self):
        system, application = REAL.tracks
        # 웹서버프로그래밍(GA3017)은 두 심화전공의 선택 과목이다. 시스템소프트웨어 쪽에서만 다른 전공선택으로 바꾼다.
        self.assertIn("GA3017", system.elective)
        self.assertIn("GA3017", application.elective)
        elective = tuple("GA3018" if code == "GA3017" else code for code in system.elective)
        swapped = replace(REAL, tracks=(replace(system, elective=elective), application))
        self.check_booklet(swapped)
        self.assert_caught(self.check_membership, swapped)
        # 선택필수 한 과목을 선택으로 내리고 선택 한 과목을 선택필수로 올려도 합계는 그대로다.
        lowered = replace(
            system, choice=(*system.choice[:-1], system.elective[0]), elective=(system.choice[-1], *system.elective[1:]),
        )
        swapped = replace(REAL, tracks=(lowered, application))
        self.check_booklet(swapped)
        self.assert_caught(self.check_membership, swapped)
        # 기본전공의 선택 과목을 다른 모듈로 옮긴다.
        basics, project, system_basics, applied = REAL.modules
        moved = (
            replace(basics, elective=basics.elective[:-1]), project, system_basics,
            replace(applied, elective=(*applied.elective, basics.elective[-1])),
        )
        self.check_booklet(replace(REAL, modules=moved))
        self.assert_caught(self.check_membership, replace(REAL, modules=moved))

    def test_changed_prerequisites_are_caught(self):
        pairs = REAL.prerequisites
        for name, changed_pairs in (
            ("한 쌍을 뺌", pairs[1:]),
            ("앞뒤를 바꿈", ((pairs[0][1], pairs[0][0]), *pairs[1:])),
            ("다른 과목을 가리킴", ((pairs[0][0], "GA3015"), *pairs[1:])),
            ("한 쌍을 더함", (*pairs, ("GA3042", "GA3019"))),
        ):
            with self.subTest(change=name):
                self.assert_caught(self.check_prerequisites, replace(REAL, prerequisites=changed_pairs))
        unknown = ((pairs[0][0], UNUSED_CODE), *pairs[1:])
        self.assert_caught(self.check_references, replace(REAL, prerequisites=unknown))


if __name__ == "__main__":
    unittest.main()

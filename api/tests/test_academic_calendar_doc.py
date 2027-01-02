"""명세 문서와 출처 문서에 적은 2027학년도 1학기 학사일정 예시가 학교 목록에서 옮긴 값과 같은지 확인한다.

조회 주소를 만드는 쪽과 문서를 쓰는 쪽은 같은 표를 보고 따로 일한다. 문서의
날짜가 한 글자라도 어긋나면 화면을 만드는 사람이 틀린 날짜를 믿게 된다. 이 테스트는
명세가 예로 드는 세 건을 아래 `EXPECTED_EVENTS`에 옮겨 두고, 문서에서 읽은 값과 글자 그대로 견준다.
처음(이슈 #49)에는 수강신청 네 건만 있었고, 2027-01-02에 학교 목록의 49줄을 45건으로 옮겼다.

문서 검사는 명세 문서와 출처 문서만 읽고 링크는 열지 않는다. 맨 아래 `DocsMatchTheServerTests`만 앱의 일정 목록을 불러와,
명세 문서, 출처 문서, README에 적은 건수와 명세의 예시 세 건이 서버가 돌려주는 값과 같은지 본다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_academic_calendar_doc -v
"""

import json
import re
import sys
import unittest
from datetime import date
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
# 이 파일만 돌려도 맨 아래 검사가 앱(app)을 찾도록 api 폴더를 찾는 길에 넣는다.
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

DOCS = API_ROOT / "docs"
SPEC_DOC = DOCS / "API_SPEC.md"
SOURCES_DOC = DOCS / "OFFICIAL_SOURCES.md"

SECTION_HEADING = "## GET /academic-calendar/{year}/{term}"
SOURCE_TITLE = "학사일정"
SOURCE_URL = "https://www.kumoh.ac.kr/ko/schedule_reg.do"
CHECKED_ON = "2027-01-02"
# 한 학기에 담는 범위: 앞 학기 방학이 시작한 날부터 이 학기 방학이 시작하는 날까지.
TERM_WINDOW = ("2026-12-22", "2027-06-21")

# 명세가 예로 드는 세 건. (이름, 갈래, 시작일, 종료일) 순서다. 학교 목록에서 옮긴 값이다.
AGREED_TABLE = (
    ("겨울 계절수업", "neutral", "2026-12-23", "2027-01-14"),
    ("1·4학년 수강신청", "enroll", "2027-02-11", "2027-02-12"),
    ("기말시험", "exam", "2027-06-14", "2027-06-18"),
)
EXPECTED_EVENTS = [
    {
        "audience": audience,
        "kind": kind,
        "starts_on": starts_on,
        "ends_on": ends_on,
        "sources": [{"title": SOURCE_TITLE, "url": SOURCE_URL, "checked_on": CHECKED_ON}],
    }
    for audience, kind, starts_on, ends_on in AGREED_TABLE
]

# 일정이 없어 빈 목록을 돌려주는 학기와, 400을 돌려주는 잘못된 주소의 예.
EMPTY_TERMS = ("2027/2", "2026/1")
BAD_PATHS = ("abcd/1", "20270/1", "2027/0", "2027/3")
BAD_REQUEST_TEXT = "요청 형식이 올바르지 않습니다."
# 시각에 대해 명세가 말하는 유일한 문장.
NO_TIME_SENTENCE = "공식 목록에 시각이 없어 응답에도 시각을 넣지 않는다."

SOURCE_COLUMNS = ("문서명", "발행·적용 학년도", "입학연도별 판정 범위", "주소", "확인일", "응답 확인", "내용 확인")

_JSON_BLOCK = re.compile(r"^```json\n(.*?)\n```$", re.MULTILINE | re.DOTALL)


def read_text(path: Path) -> str:
    # 윈도우에서 내려받으면 줄 끝이 CRLF일 수 있어 LF로 맞춘다.
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def calendar_section(spec: str) -> str:
    """명세에서 학사 일정 구역만 잘라 낸다. 다음 구분선(`---`) 앞에서 끝난다."""

    if spec.count(SECTION_HEADING + "\n") != 1:
        raise AssertionError(f"명세에 '{SECTION_HEADING}' 구역이 한 번만 있어야 합니다.")
    body = spec.split(SECTION_HEADING + "\n", 1)[1]
    return body.split("\n---\n", 1)[0]


def source_rows(text: str) -> list[dict[str, str]]:
    """출처 문서의 표를 읽어 줄마다 `{머리글: 칸}`으로 돌려준다."""

    lines = [line for line in text.splitlines() if line.startswith("|")]
    if len(lines) < 3:
        raise AssertionError("머리글·구분선·내용이 있는 표를 찾지 못했습니다.")
    header, _separator, *body = [
        [cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines
    ]
    if tuple(header) != SOURCE_COLUMNS:
        raise AssertionError(f"출처 표의 머리글이 다릅니다: {header}")
    for row in body:
        if len(row) != len(header):
            raise AssertionError(f"칸 수가 머리글과 다른 줄이 있습니다: {row[0]}")
    return [dict(zip(header, row)) for row in body]


class SpecExampleTests(unittest.TestCase):
    """명세의 응답 예시가 학교 목록에서 옮긴 세 건과 글자 그대로 같다."""

    @classmethod
    def setUpClass(cls):
        cls.section = calendar_section(read_text(SPEC_DOC))
        cls.examples = [json.loads(block) for block in _JSON_BLOCK.findall(cls.section)]

    def test_section_has_the_full_example_and_the_empty_example(self):
        self.assertEqual(len(self.examples), 2, "응답 예시는 세 건짜리와 빈 목록 두 개입니다.")
        for example in self.examples:
            self.assertEqual(list(example), ["events"])

    def test_full_example_matches_the_agreed_table(self):
        # 이름·갈래·날짜·출처·확인일과 순서, 필드 이름까지 한 번에 견준다.
        self.assertEqual(self.examples[0]["events"], EXPECTED_EVENTS)

    def test_full_example_dates_are_ordered_and_inside_the_term_window(self):
        # 연도나 달을 잘못 옮기면 학기 범위를 벗어나거나 요일이 어긋나 여기서 걸린다. 수강신청과 시험은 평일에만 있다.
        events = self.examples[0]["events"]
        starts = [date.fromisoformat(event["starts_on"]) for event in events]
        self.assertEqual(starts, sorted(starts))
        for event, start in zip(events, starts):
            end = date.fromisoformat(event["ends_on"])
            with self.subTest(audience=event["audience"]):
                self.assertLessEqual(start, end)
                self.assertTrue(TERM_WINDOW[0] <= event["starts_on"] <= TERM_WINDOW[1], event["starts_on"])
                if event["kind"] in ("enroll", "exam"):
                    for day in (start, end):
                        self.assertLess(day.weekday(), 5, f"{day}는 주말입니다.")

    def test_example_sources_are_https_with_a_real_checked_date(self):
        for event in self.examples[0]["events"]:
            with self.subTest(audience=event["audience"]):
                self.assertEqual(len(event["sources"]), 1)
                source = event["sources"][0]
                self.assertTrue(source["url"].startswith("https://"))
                self.assertEqual(date.fromisoformat(source["checked_on"]).isoformat(), CHECKED_ON)

    def test_empty_list_is_documented_for_terms_without_events(self):
        self.assertEqual(self.examples[1], {"events": []})
        for term in EMPTY_TERMS:
            with self.subTest(term=term):
                self.assertIn(f"`{term}`", self.section)
        self.assertIn("빈 목록", self.section)

    def test_bad_year_or_term_is_documented_as_400(self):
        self.assertIn("`400`", self.section)
        for path in BAD_PATHS:
            with self.subTest(path=path):
                self.assertIn(f"`{path}`", self.section)
        # 구역은 고정 문구를 다시 적지 않고 에러 구역을 가리킨다. 그 문구가 명세에 있어야 한다.
        self.assertIn("(#에러)", self.section)
        self.assertIn(BAD_REQUEST_TEXT, read_text(SPEC_DOC))

    def test_post_is_documented_as_405(self):
        self.assertIn("`405`", self.section)

    def test_section_states_the_path_and_that_times_are_left_out(self):
        self.assertIn("`/api/v1/academic-calendar/2027/1`", self.section)
        self.assertIn(NO_TIME_SENTENCE, self.section)
        # 공식 목록에는 날짜만 있다. 출처에서 시각을 확인하라는 식의 안내가 덧붙으면
        # '시각'이 이 문장 밖에도 나오므로 여기서 걸린다.
        self.assertEqual(self.section.count("시각"), NO_TIME_SENTENCE.count("시각"))
        # 예시에 시각이 섞여 들어가지 않았다.
        self.assertIsNone(re.search(r"[0-9]{2}:[0-9]{2}", self.section))


class SourceTableTests(unittest.TestCase):
    """출처 표에 학사일정 주소 줄이 한 번만 있고 칸 값이 합의와 같다."""

    @classmethod
    def setUpClass(cls):
        cls.text = read_text(SOURCES_DOC)
        cls.matches = [row for row in source_rows(cls.text) if row["주소"] == SOURCE_URL]

    def test_calendar_address_has_exactly_one_row(self):
        self.assertEqual(len(self.matches), 1)

    def test_address_is_written_only_in_the_address_column(self):
        # 문서 전체에서 한 번이면 주소 칸의 그 한 번뿐이다.
        self.assertEqual(self.text.count(SOURCE_URL), 1)

    def test_row_cells_match_the_agreement(self):
        row = self.matches[0]
        self.assertEqual(row["문서명"], SOURCE_TITLE)
        self.assertEqual(row["발행·적용 학년도"], "2027학년도 1학기")
        self.assertTrue(row["입학연도별 판정 범위"].startswith("확정하지 않음"), row["입학연도별 판정 범위"])
        self.assertEqual(row["확인일"], CHECKED_ON)
        for column in ("응답 확인", "내용 확인"):
            self.assertTrue(row[column], column)

    def test_row_title_matches_the_source_title_in_the_spec_example(self):
        # 응답의 출처 이름과 출처 표의 문서명이 같아야 사람이 표에서 그 줄을 찾는다.
        section = calendar_section(read_text(SPEC_DOC))
        example = json.loads(_JSON_BLOCK.findall(section)[0])
        titles = {source["title"] for event in example["events"] for source in event["sources"]}
        self.assertEqual(titles, {self.matches[0]["문서명"]})


class DocsMatchTheServerTests(unittest.TestCase):
    """문서에 적은 건수와 예시가 서버가 돌려주는 일정과 같다."""

    @classmethod
    def setUpClass(cls):
        from app.services.academic_calendar import get_academic_calendar_events

        cls.events = [event.model_dump(mode="json") for event in get_academic_calendar_events(2027, 1)]

    def test_the_spec_example_is_part_of_the_server_answer_in_the_same_field_order(self):
        section = calendar_section(read_text(SPEC_DOC))
        example = json.loads(_JSON_BLOCK.findall(section)[0])["events"]
        by_name = {event["audience"]: event for event in self.events}
        for event in example:
            with self.subTest(audience=event["audience"]):
                # json.dumps는 필드 순서까지 글자로 남긴다.
                self.assertEqual(json.dumps(event, ensure_ascii=False), json.dumps(by_name[event["audience"]], ensure_ascii=False))

    def test_the_count_written_in_the_documents_is_the_server_count(self):
        count = f"{len(self.events)}건"
        readme = read_text(DOCS.parents[1] / "README.md")
        for name, text, times in (
            ("API_SPEC", calendar_section(read_text(SPEC_DOC)), 2),
            ("OFFICIAL_SOURCES", read_text(SOURCES_DOC), 1),
            ("README", readme, 1),
        ):
            with self.subTest(document=name):
                self.assertEqual(text.count(count), times)
                # 다른 건수(옛 49건 같은 것)가 학사일정 글에 남아 있지 않다.
                lines = [line for line in text.splitlines() if "학사일정" in line or "학사 일정" in line]
                self.assertEqual(sorted(set(re.findall(r"(?<![0-9])[0-9]+건", "\n".join(lines)))), sorted({count} | ({"100건"} if name == "OFFICIAL_SOURCES" else set())))


if __name__ == "__main__":
    unittest.main()

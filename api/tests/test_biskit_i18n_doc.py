"""설계 문서가 BISKIT 추천 카드의 세 언어 규칙(#257)을 적었는지 확인한다.

화면(`chat.js`)과 문서는 같은 이슈를 보고 따로 고친다. 문서에 카드가 「한국어로 남는 문구」로 남아 있거나 날짜 예시가
틀리면, 화면을 고치는 사람이 번역을 빼거나 학사일정과 다른 날짜 꼴을 쓸 수 있다.
이 테스트는 두 절만 읽는다.

- BISKIT 카드 절 아래 `### 세 언어 표시 (#257)`부터 다음 `##`·`###`·`####` 제목 앞까지: 문구 표, 날짜 예시, 규칙 문장
- `### 이번에 옮기지 않아 한국어로 남는 문구`부터 다음 `##`·`###`·`####` 제목 앞까지: BISKIT 줄이 없고, 날짜 표기 예외에
  BISKIT 카드가 있고, 사진 행사 카드 줄은 내용 그대로 남았는지

`####`에서도 멈춰, 규칙을 바로 아래 다른 절로 옮기면 실패한다(교차 검토 지적).

표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다. 구현 파일은 읽지 않으므로 화면 작업과 상관없이 돈다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_biskit_i18n_doc
"""

import re
import unittest
from pathlib import Path

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"
CARD_HEADING = "### 세 언어 표시 (#257)"
LEFTOVER_HEADING = "### 이번에 옮기지 않아 한국어로 남는 문구"

TABLE_HEADER = ("한국어", "English", "中文")
TABLE_HEADER_LINES = "| 한국어 | English | 中文 |\n|---|---|---|\n"
# 이슈 #257 문구 표. 화면과 문서가 같은 표를 따른다.
TABLE = (
    ("내 BISKIT {current}/{required}점 · {shortfall}점 부족", "My BISKIT {current}/{required} pts · {shortfall} pts short", "我的 BISKIT {current}/{required}分 · 差{shortfall}分"),
    ("BISKIT 추천 · {shortfall}점 부족", "BISKIT picks · {shortfall} pts short", "BISKIT 推荐 · 差{shortfall}分"),
    ("목록 확인 {date}", "List checked {date}", "列表确认于{date}"),
    ("접수 상태와 정원은 공식 페이지에서 확인", "Check the official page for status and capacity", "报名状态和名额请在官方页面确认"),
    ("신청 {date}까지", "Apply by {date}", "{date}前报名"),
    ("신청 마감 확인 필요", "Check the deadline", "需确认报名截止"),
    ("행사 {date}", "Event {date}", "活动 {date}"),
    ("대상 확인 필요", "Check eligibility", "需确认对象"),
    ("마감 시각 확인 필요", "Check closing time", "需确认截止时间"),
    ("마일리지 {points}점", "Mileage {points} pts", "里程 {points}分"),
    ("공식 공지 보기", "View official notice", "查看官方公告"),
    ("공식 공지 확인 필요", "Check the official notice", "需确认官方公告"),
    ("신청 페이지 열기", "Open application page", "打开报名页面"),
    ("BISKIT 로그인 필요", "BISKIT login required", "需登录 BISKIT"),
    ("BISKIT 로그인 후 프로그램명으로 검색", "Log in to BISKIT and search by program name", "登录 BISKIT 后按项目名称搜索"),
    ("지금 신청할 수 있는 프로그램을 확인하지 못했어요", "We couldn't find programs open for application right now", "暂未找到可报名的项目"),
    ("BISKIT 열기", "Open BISKIT", "打开 BISKIT"),
    ("교내 비교과 시스템(새 탭 안내)", "campus extracurricular system", "校内课外活动系统"),
)

# 규칙마다 꼭 있어야 하는 문장. 낱말만 찾으면 뜻을 뒤집거나 범위를 좁힌 문장도 통과하므로 문장 그대로 본다.
RULES = {
    "번역 범위": (
        "카드 구조·숨김 규칙·형식 오류 처리는 위와 같고, 화면이 직접 만드는 글자만 화면 언어(한국어·English·中文)를 따른다.",
        "한국어 화면은 달력에 없는 날짜와 1000년 이전 연도를 빼면 이전과 글자 하나까지 같다.",
        "연도를 넣는 날짜는 연도를 숫자로 적어 앞자리 0을 떼므로, 가상 행사일 `0099-11-13`은 `행사 99년 11월 13일`로 나온다.",
    ),
    "사진 카드와 다른 날짜 처리": (
        "사진 행사 카드는 이번 범위가 아니어서 출력이 바뀌지 않는다.",
        "사진 카드는 예전 날짜 함수 `dateNode()`를 그대로 써서 가상 `2026-02-30`을 연도까지 붙여 `2026년 2월 30일`로 적고, BISKIT 카드는 같은 값을 받은 글자 그대로 적는다.",
    ),
    "날짜 끼우기": (
        "문장 틀의 `{date}` 자리에 `<time>` 요소를 끼운다.",
        "한국어 어순으로 조각을 이어 붙이지 않는다.",
        "`<time datetime>`에는 받은 날짜 값(ISO 형식)을 그대로 넣는다.",
        "표기는 학사일정 패널과 같다.",
    ),
    "날짜 예시": (
        "가상 마감일 `2026-11-26`은 `11월 26일` · `November 26` · `11月26日`로 적는다.",
        "연도를 넣는 가상 목록 확인일 `2026-11-13`은 `2026년 11월 13일` · `November 13 2026` · `2026年11月13日`로 적는다.",
    ),
    "달력에 없는 날짜": (
        "날짜는 세계 표준시(UTC)로 읽었다가 다시 글자로 바꾼 값이 받은 값과 같을 때만 날짜로 표시한다.",
        "`2026-02-30`처럼 달력에 없거나 해석할 수 없는 날짜는 `<time>` 없이 받은 글자대로 보여 준다.",
    ),
    "서버 값 보존": (
        "서버가 준 프로그램 제목·대상·순서는 번역하지 않고 그대로 둔다.",
        "주소는 받은 그대로 `href`에 넣고, `%2F`가 든 가상 주소도 풀지 않는다.",
        "마크업처럼 보이는 제목은 글자로만 나온다.",
        "추천을 따로 더 요청하지 않는다.",
    ),
    "누락값과 확인 안내": (
        "대상·행사일·목록 확인일이 빠지면 그 조각을 구분점과 함께 뺀다.",
        "공개(`published`)가 아니거나 값이 잘못된 마일리지는 줄을 만들지 않는다.",
        "마감일이 없으면 마감 확인 안내를, 공지 주소가 없거나 위험하면 공지 확인 안내를 그 언어로 적는다.",
        "위험한 신청·BISKIT 주소는 링크를 숨긴다.",
        "추천 응답이 잘못돼도 졸업 표는 나온다.",
    ),
    # 화면 언어 설정(#116, 2026-12-22)부터 화면에 있는 결과는 언어를 바꾸면 다시 받아 그린다. 예전에는 「그때 언어로 남는다」였다.
    "이미 그린 카드": (
        "졸업 요건 진단 결과를 새로 그릴 때의 화면 언어를 따른다.",
        "화면에 있는 졸업 요건 진단 결과는 언어를 바꾸면 그 언어로 다시 받아 카드까지 같은 자리에 다시 그린다(#116, 아래 「화면 언어 설정」).",
    ),
}

DATE_ITEM = (
    "날짜 표기: 학사 일정 패널, 캠퍼스 장소 상세의 출처 확인일, BISKIT 추천 카드(#257, 위 「세 언어 표시」) 밖에서는 "
    "`2026년 11월 26일`처럼 한국어 날짜 꼴로 쓴다."
)
PHOTO_ITEM_PREFIX = "사진 행사 카드와 읽은 글자 칸:"
# 첫머리만 보면 뒤를 「번역한다」로 바꿔도 통과하므로 줄 전체를 본다(교차 검토 지적).
PHOTO_ITEM = (
    f"{PHOTO_ITEM_PREFIX} 확인 단서, 행사일·공식 신청 마감, 마감 불일치 안내, 「사진에서 읽은 글자」·「고쳐서 다시 묻기」 등"
)


def visible_text(text):
    """HTML 주석(`<!-- … -->`)을 걷어 낸 글. 닫히지 않은 주석은 문서 끝까지 숨은 것으로 본다."""
    return re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.DOTALL)


def section(text, heading, stop_levels):
    """제목 줄부터 다음 제목(`#` 개수가 `stop_levels` 안) 앞까지. 제목은 줄 맨 앞에 정확히 한 번 있어야 한다."""
    starts = [m.start() for m in re.finditer(r"^" + re.escape(heading) + r"[ \t]*$", text, re.MULTILINE)]
    if len(starts) != 1:
        raise ValueError(f"{heading!r} 제목이 한 번 있어야 하는데 {len(starts)}번 있다.")
    body = starts[0] + len(heading)
    following = re.search(r"^#{" + stop_levels + r"} ", text[body:], re.MULTILINE)
    end = len(text) if following is None else body + following.start()
    return text[starts[0]:end]


CHAPTER_HEADING = "## 졸업 요건 진단 아래 BISKIT 추천 카드"


def card_section(text):
    return section(text, CARD_HEADING, "2,4")


def card_in_chapter(text):
    """세 언어 절이 BISKIT 카드 장(다음 `##` 제목 앞까지) 안에 있는지. 절을 다른 장으로 옮기면 거짓이다(교차 검토 지적)."""
    return re.search(r"^" + re.escape(CARD_HEADING) + r"[ \t]*$", section(text, CHAPTER_HEADING, "2"), re.MULTILINE) is not None


def leftover_section(text):
    return section(text, LEFTOVER_HEADING, "2,4")


def table_rows(text):
    """`| a | b | c |` 줄의 칸들. 구분 줄(`|---|`)은 뺀다."""
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|") and line.endswith("|") and not re.fullmatch(r"\|[\s:|-]+\|", line):
            rows.append(tuple(cell.strip() for cell in line[1:-1].split("|")))
    return rows


def table_block(text):
    """머리글·구분 줄부터 `|`로 시작하는 줄이 끊기지 않고 이어지는 데까지. 빈 줄 뒤 행은 GitHub 표 밖이라 넣지 않는다(교차 검토 지적).

    머리글과 구분 줄이 붙어 있지 않으면 빈 글을 돌려준다.
    """
    start = text.find(TABLE_HEADER_LINES)
    if start < 0:
        return ""
    block = []
    for line in text[start:].splitlines():
        if not line.startswith("|"):
            break
        block.append(line)
    return "\n".join(block)


def sentences(text):
    """표·제목 줄을 빼고, 빈 줄로 나눈 덩어리마다 줄을 합쳐 마침표 뒤 공백으로 나눈 문장들.

    목록 표시 `- `와 앞머리 `**이름** — `는 뗀다. 규칙 문장과 통째로 같은지 보려고 쓴다.
    """
    kept = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(("|", "#")))
    found = []
    for block in re.split(r"\n[ \t]*\n", kept):
        joined = re.sub(r"[ \t]*\n[ \t]*", " ", block.strip())
        for part in re.split(r"(?<=\.)\s+", joined):
            part = re.sub(r"^- ", "", part.strip())
            part = re.sub(r"^\*\*[^*]+\*\* — ", "", part)
            if part:
                found.append(part)
    return found


def list_items(text):
    """맨 앞 `- ` 목록 항목들. 들여 쓴 이어지는 줄은 공백 하나로 합친다."""
    items = []
    for line in text.splitlines():
        if line.startswith("- "):
            items.append(line[2:].strip())
        elif items and line.startswith((" ", "\t")) and line.strip():
            items[-1] += " " + line.strip()
        elif not line.strip():
            continue
        else:
            items.append(None)  # 목록 밖 글줄. 다음 줄이 앞 항목에 붙지 않게 끊는다.
    return [item for item in items if item is not None]


def card_problems(text):
    """카드 절에서 빠졌거나 두 번 이상 적힌 문구 표 줄과 규칙 문장."""
    part = card_section(text)
    rows = table_rows(table_block(part))
    problems = []
    if rows.count(TABLE_HEADER) != 1:
        problems.append("표 머리글")
    # 구분 줄이 빠지면 GitHub에서 표로 보이지 않는다. 머리글 바로 다음 줄에 있는지 본다(교차 검토 지적).
    if part.count(TABLE_HEADER_LINES) != 1:
        problems.append("표 구분 줄")
    problems += [f"표: {row[0]}" for row in TABLE if rows.count(row) != 1]
    found = sentences(part)
    problems += [s for group in RULES.values() for s in group if found.count(s) != 1]
    return problems


def leftover_problems(text):
    """「한국어로 남는 문구」 절의 문제: BISKIT 줄이 남았거나, 날짜 예외가 틀렸거나, 사진 카드 줄이 빠졌다."""
    part = leftover_section(text)
    items = list_items(part)
    problems = []
    # 목록 기호(`-`·`+`·`*`)나 글줄 모양과 상관없이, 날짜 표기 예외 줄을 뺀 절 글에 BISKIT이 남으면 옛 줄이 돌아온 것이다(교차 검토 지적).
    if "BISKIT" in part.replace(DATE_ITEM, "", 1):
        problems.append("BISKIT 미번역 줄")
    if items.count(DATE_ITEM) != 1:
        problems.append("날짜 표기 예외")
    if items.count(PHOTO_ITEM) != 1:
        problems.append("사진 행사 카드 줄")
    return problems


class HelperTest(unittest.TestCase):
    """도우미 동작을 가상 문서로 확인한다."""

    def test_sections_stop_at_any_following_heading(self):
        for find, heading in ((card_section, CARD_HEADING), (leftover_section, LEFTOVER_HEADING)):
            for mark in ("##", "###", "####"):
                with self.subTest(heading=heading, mark=mark):
                    self.assertNotIn("뒤쪽", find(f"{heading}\n- 앞쪽\n{mark} 다른 절\n- 뒤쪽\n"))

    def test_missing_or_duplicate_heading_fails(self):
        with self.assertRaises(ValueError):
            card_section("## 다른 장\n")
        with self.assertRaises(ValueError):
            leftover_section(f"{LEFTOVER_HEADING}\n{LEFTOVER_HEADING}\n")

    def test_table_block_stops_at_blank_line(self):
        doc = f"글\n{TABLE_HEADER_LINES}| 가 | 나 | 다 |\n\n| 라 | 마 | 바 |\n"
        self.assertEqual(table_rows(table_block(doc)), [TABLE_HEADER, ("가", "나", "다")])
        self.assertEqual(table_block("| 한국어 | English | 中文 |\n\n|---|---|---|\n"), "")

    def test_table_rows_skip_separator(self):
        self.assertEqual(table_rows("| 가 | 나 |\n|---|---|\n| 다 | 라 |\n"), [("가", "나"), ("다", "라")])

    def test_sentences_strip_label_and_skip_table(self):
        doc = "| 가. | 나. |\n\n- **이름** — 첫 문장.\n  둘째 문장.\n  - 안쪽 문장."
        self.assertEqual(sentences(doc), ["첫 문장.", "둘째 문장.", "안쪽 문장."])

    def test_list_items_join_wrapped_lines(self):
        self.assertEqual(list_items("글\n- 가 나\n  다\n- 라\n"), ["가 나 다", "라"])

    def test_hidden_line_is_not_counted(self):
        doc = visible_text(f"{LEFTOVER_HEADING}\n<!-- - BISKIT 추천 카드: 가 -->\n- 끝\n")
        self.assertEqual(list_items(leftover_section(doc)), ["끝"])


class BiskitI18nDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = visible_text(UI_NOTES.read_text(encoding="utf-8"))

    def test_card_section_has_table_and_rules(self):
        self.assertEqual(card_problems(self.text), [])
        self.assertIn("(#257)", card_section(self.text))

    def test_card_section_sits_in_biskit_chapter(self):
        self.assertTrue(card_in_chapter(self.text))
        # 교차 검토 재현: 세 언어 절 전체를 다음 장 제목 바로 아래로 옮긴다. 옮길 자리는 실제 문서에서 BISKIT 장 바로 뒤의 `##` 제목이다.
        moved_part = card_section(self.text)
        chapter = section(self.text, CHAPTER_HEADING, "2")
        rest = self.text[self.text.index(chapter) + len(chapter):]
        next_heading = re.match(r"[^\n]*\n", rest).group(0)
        moved = self.replaced(moved_part, "", next_heading, next_heading + "\n" + moved_part)
        self.assertFalse(card_in_chapter(moved))

    def test_leftover_section_moved_biskit_out(self):
        self.assertEqual(leftover_problems(self.text), [])

    def replaced(self, old, new, *more):
        """실제 문서에서 `old`를 한 번만 `new`로 바꾼 가상 문서. 뒤에 (old, new) 쌍을 더 줄 수 있다. 파일은 건드리지 않는다."""
        text = self.text
        pairs = (old, new, *more)
        for i in range(0, len(pairs), 2):
            self.assertEqual(text.count(pairs[i]), 1, pairs[i])
            text = text.replace(pairs[i], pairs[i + 1], 1)
        return text

    def test_rules_moved_to_another_heading_fail(self):
        # 교차 검토 재현: 규칙을 줄 맨 앞 `####` 제목의 다른 절로 옮기면 그 규칙만 빠진 것으로 잡힌다.
        deadline = RULES["날짜 예시"][0]
        last = "화면에 있는 졸업 요건 진단 결과는 언어를 바꾸면 그 언어로 다시 받아 카드까지 같은 자리에 다시 그린다(#116, 아래 「화면 언어 설정」).\n"
        moved_card = self.replaced(f"  - {deadline}\n", "", last, f"{last}\n#### 다른 규칙\n\n- {deadline}\n")
        self.assertEqual(card_problems(moved_card), [deadline])
        browser = "### 브라우저에서 따로 볼 것"
        moved_date = self.replaced(f"- {DATE_ITEM}\n", "", browser, f"#### 다른 규칙\n\n- {DATE_ITEM}\n\n{browser}")
        self.assertEqual(leftover_problems(moved_date), ["날짜 표기 예외"])

    def test_broken_card_docs_fail(self):
        cases = {
            "영어 날짜에 쉼표": self.replaced("`11월 26일` · `November 26` ·", "`11월 26일` · `November 26, 2026` ·"),
            "중국어 목록 확인일 틀림": self.replaced("`November 13 2026` · `2026年11月13日`", "`November 13 2026` · `11月13日`"),
            "달력에 없는 날짜 규칙 지움": self.replaced(
                "`2026-02-30`처럼 달력에 없거나 해석할 수 없는 날짜는", "해석할 수 없는 날짜는"
            ),
            "표의 영어 칸 바뀜": self.replaced("| BISKIT 열기 | Open BISKIT |", "| BISKIT 열기 | BISKIT 열기 |"),
            "이미 그린 카드 문장 지움": self.replaced("화면에 있는 졸업 요건 진단 결과는 언어를 바꾸면 그 언어로 다시 받아 카드까지 같은 자리에 다시 그린다(#116, 아래 「화면 언어 설정」).", ""),
            "이미 그린 카드를 옛 규칙으로 되돌림": self.replaced("화면에 있는 졸업 요건 진단 결과는 언어를 바꾸면 그 언어로 다시 받아 카드까지 같은 자리에 다시 그린다(#116, 아래 「화면 언어 설정」).", "이미 그린 카드는 다른 말풍선처럼 그때 언어로 남는다."),
            "번역 범위 문장 지움": self.replaced(f"{RULES['번역 범위'][0]}\n", ""),
            "표 구분 줄 지움": self.replaced(TABLE_HEADER_LINES, "| 한국어 | English | 中文 |\n"),
            "구분 줄 아래 빈 줄": self.replaced(TABLE_HEADER_LINES, TABLE_HEADER_LINES + "\n"),
            "학사일정 표기 기준 지움": self.replaced(" 표기는 학사일정 패널과 같다.", ""),
            "1000년 이전 연도 예시 지움": self.replaced(f"{RULES['번역 범위'][2]}\n", ""),
            "사진 카드 날짜 차이 지움": self.replaced("BISKIT 카드는 같은 값을 받은 글자 그대로 적는다.", "BISKIT 카드도 같다."),
        }
        for name, edited in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(card_problems(edited), [])

    def test_broken_leftover_docs_fail(self):
        photo_line = next(line for line in self.text.splitlines() if line.startswith(f"- {PHOTO_ITEM_PREFIX}"))
        cases = {
            "BISKIT 미번역 줄 남음": self.replaced(
                photo_line, "- BISKIT 추천 카드: 「BISKIT 추천 · n점 부족」, 신청·행사 날짜 줄, 마일리지\n" + photo_line
            ),
            "BISKIT 미번역 줄이 + 목록으로 남음": self.replaced(
                photo_line, "+ BISKIT 추천 카드: 「BISKIT 추천 · n점 부족」, 신청·행사 날짜 줄, 마일리지\n" + photo_line
            ),
            "사진 카드 줄 빠짐": self.replaced(photo_line + "\n", ""),
            "사진 카드 줄을 번역한다고 바꿈": self.replaced(photo_line, f"- {PHOTO_ITEM_PREFIX} 영어와 중국어로 번역한다."),
            "날짜 예외에 BISKIT 없음": self.replaced(", BISKIT 추천 카드(#257, 위 「세 언어 표시」) 밖에서는", " 밖에서는"),
        }
        for name, edited in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(leftover_problems(edited), [])


if __name__ == "__main__":
    unittest.main()

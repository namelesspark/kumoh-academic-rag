"""설계 문서 「펜으로 입력 (2026-12-22)」 장과 「손글씨 창 (2027-01-01)」 장이 코드와 같은지, 옛 필기 패드 장이 남지 않았는지 본다.

저장소 소유자 지적(2026-12-22)으로 웹 화면의 펜 버튼과 필기 패드(#134~#194)를 없앴다. 태블릿 펜 글씨는 기기가
질문 칸(진짜 textarea)에서 바로 글자로 바꾼다. 옛 패드 장의 문장을 글자 그대로 보던 검사 네 개
(test_handwriting_pressure_doc.py, test_handwriting_pressure_doc_lines.py, test_handwriting_timeout_doc.py,
test_handwriting_undo_doc.py)는 볼 문장이 없어져 이 검사로 바꿨다.

- 장 제목은 한 번이고, 옛 패드 장 제목은 제목 줄로 남지 않는다. 옛 장의 규칙 문장(압력·되돌리기·시간 제한·실패 초점·캔버스 touch-action)도
  문서 어디에도 없다.
- 장이 적은 가이드 문장은 chat.js 가이드 첫 단계(질문 입력) 설명의 마지막 문장과 같고, 영어·중국어 사전에 그 설명이 있다.
- 장이 적은 질문 칸 태그는 index.html의 태그와 같다.
- 장이 적은 touch-action 자리는 CSS 다섯 파일에서 touch-action을 선언한 선택자 전부와 같다.
- 손글씨 창 장이 적은 숫자(읽기까지 쉬는 시간, 기다리는 한도, 창 너비와 종이 높이, 그림의 여백·굵기·긴 변)는 handwriting.js의 값과 같다.
- API_SPEC.md의 손글씨 주소 절은 웹 화면의 손글씨 창이 그 주소를 부른다고 적는다.

표준 라이브러리만 쓰고 파일을 글자로만 읽는다. 절 경계는 줄 맨 앞 `#`·`##` 제목이다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_pen_input_doc
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_NOTES = ROOT / "web" / "docs" / "UI_NOTES.md"
API_SPEC = ROOT / "api" / "docs" / "API_SPEC.md"
CHAT_WEB = ROOT / "api" / "app" / "chat_web"
CSS_FILES = ("chat.css", "composer.css", "campus-map.css", "student.css", "handwriting.css")

HEADING = "## 펜으로 입력 (2026-12-22)"
OLD_HEADING = "## 손글씨 입력 필기 패드 (#134)"
QUOTE = (
    "원문은 「그리고 손글씨 입력 옵션을 내가 저렇게 만들어달라고 했나? 그냥 저기 채팅 치는 딱 저 자리에 갤럭시탭이나 이런 모바일로 "
    "들어갔을 때, 그 펜으로 썼을 때 인식되는 텍스트를 만들어달라고 했던 것 같은데.」다."
)
NOT_VERIFIED = "실제 태블릿(iPad, 갤럭시 탭, 안드로이드 14 기기)에서는 확인하지 않았다."
TOUCH_LINE = "CSS 전체에서 `touch-action`은"
# 없앤 패드 장의 규칙 문장. 옛 문서 검사가 글자 그대로 보던 문장이다. 패드가 없으니 문서 어디에도 다시 적히면 안 된다.
OLD_RULES = (
    "압력만 바뀐 신호는 마지막 잉크의 중심이 그 잉크를 기록할 때의 칸 안에 있을 때만 굵기를 갱신하고, 칸 밖이면 압력 값만 기억한다.",
    "되돌리기는 마지막 획 하나와 그 획에 연결된 진행 중 포인터만 지운다.",
    "시간 제한 30초는 PNG 만들기(`toBlob`)부터 업로드와 응답 본문 받기까지 한 번에 잰다.",
    "실패했을 때 초점이 패드 밖에 있으면 그 초점을 옮기지 않고 질문 칸의 글과 선택 범위도 그대로 둔다.",
    "`touch-action: none`은 캔버스에만 준다.",
)
SPEC_HEADING = "## POST /handwriting"
SPEC_SENTENCE = "웹 화면은 2027-01-01부터 손글씨 창에서 이 주소를 부른다."
WINDOW_HEADING = "## 손글씨 창 (2027-01-01)"
HEADING_LINE = re.compile(r"#{1,2}(?=[ \t]|$)")


def read(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def flatten(text):
    return re.sub(r"\s+", " ", text).strip()


def section(text, heading):
    """`heading` 줄 다음부터 다음 `#`·`##` 제목 앞까지. 제목 줄이 한 번 있지 않으면 None."""
    lines = text.split("\n")
    starts = [index for index, line in enumerate(lines) if line == heading]
    if len(starts) != 1:
        return None
    end = next((i for i in range(starts[0] + 1, len(lines)) if HEADING_LINE.match(lines[i])), len(lines))
    return "\n".join(lines[starts[0] + 1 : end])


def guide_step(script):
    """chat.js 가이드 첫 단계(질문 입력)의 설명 글과 그 마지막 문장."""
    match = re.search(r'^\s*\{ target: \["\.composer-row"\], title: "질문 입력", text: "([^"]+)" \},$', script, re.M)
    if not match:
        raise AssertionError("chat.js에서 가이드 첫 단계(질문 입력) 줄을 찾지 못했다")
    text = match.group(1)
    return text, re.split(r"(?<=\.) ", text)[-1]


def textarea_tag(html):
    tags = re.findall(r'<textarea id="question"[^>]*>', html)
    if len(tags) != 1:
        raise AssertionError(f"index.html의 질문 칸 태그가 {len(tags)}개다")
    return tags[0]


def touch_selectors(sheets):
    """주석을 뺀 CSS에서 touch-action을 선언한 선택자. @media 안 규칙도 센다."""
    found = []
    for css in sheets:
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(r"(?<![\w-])touch-action\s*:", body):
                found.extend(" ".join(part.split()) for part in selectors.split(","))
    return sorted(found)


def problems(notes, script, html, sheets, spec):
    """문서가 코드와 어긋나거나 옛 패드 장이 남은 점들. 없으면 빈 목록."""
    found = []
    if any(line == OLD_HEADING for line in notes.split("\n")):
        found.append("옛 필기 패드 장 제목이 남아 있다")
    flat = flatten(notes)
    for rule in OLD_RULES:
        if rule in flat:
            found.append(f"옛 패드 규칙 문장이 남아 있다 — {rule[:20]}")
    chapter = section(notes, HEADING)
    if chapter is None:
        return found + ["「펜으로 입력」 장 제목이 한 번 있지 않다"]
    words = flatten(chapter)
    for sentence in (QUOTE, NOT_VERIFIED):
        if words.count(sentence) != 1:
            found.append(f"장에 꼭 있을 문장이 한 번 있지 않다 — {sentence[:20]}")

    step, last = guide_step(script)
    quoted = re.findall(r"「([^」]+)」", chapter)
    if quoted.count(last) != 1:
        found.append("장의 가이드 문장이 chat.js 가이드 첫 단계의 마지막 문장과 다르다")
    dictionary = script[: script.index("let uiLang")]
    if dictionary.count(f'"{step}":') != 2:
        found.append("가이드 첫 단계 설명이 영어·중국어 사전에 하나씩 있지 않다")

    written = re.findall(r"`(<textarea [^`]*>)`", chapter)
    if written != [textarea_tag(html)]:
        found.append("장에 적은 질문 칸 태그가 index.html과 다르다")

    lines = [line for line in chapter.split("\n") if TOUCH_LINE in line]
    listed = sorted(re.findall(r"\(`([^`]+)`\)", lines[0])) if len(lines) == 1 else None
    if listed != touch_selectors(sheets):
        found.append("장에 적은 touch-action 자리가 CSS와 다르다")

    spec_part = section(spec, SPEC_HEADING)
    if spec_part is None or flatten(spec_part).count(SPEC_SENTENCE) != 1:
        found.append("API_SPEC.md의 손글씨 주소 절이 손글씨 창이 부른다고 적지 않는다")
    return found


def window_numbers(script):
    """handwriting.js의 값을 손글씨 창 장이 적는 글귀로 바꾼다."""
    def value(name):
        found = re.findall(rf"\b{name} = ([\d_.]+)", script)
        if len(found) != 1:
            raise AssertionError(f"handwriting.js의 {name}이 {len(found)}번 있다")
        return float(found[0].replace("_", ""))

    return [f"{value('restMs') / 1000:g}초 쉬면", f"{value('waitMs') / 1000:g}초까지 기다린다", f"너비는 {value('wide'):g}px까지", f"종이 높이는 {value('paperHeight'):g}px",
            f"{value('paperLeast'):g}px까지 줄어든다", f"둘레에 {value('margin'):g}px", f"굵기 {value('line'):g}px", f"긴 변은 {value('longest'):,.0f}px"]


def window_problems(notes, script):
    chapter = section(notes, WINDOW_HEADING)
    if chapter is None:
        return ["「손글씨 창」 장 제목이 한 번 있지 않다"]
    words = flatten(chapter)
    return [f"장에 한 번 있어야 할 숫자가 다르다 — {phrase}" for phrase in window_numbers(script) if words.count(phrase) != 1]


class HandwritingWindowDocTest(unittest.TestCase):
    def test_numbers_match_the_script_and_a_changed_number_fails(self):
        notes, script = read(UI_NOTES), read(CHAT_WEB / "assets" / "handwriting.js")
        self.assertEqual(window_problems(notes, script), [])
        for phrase in window_numbers(script):
            with self.subTest(phrase=phrase):
                changed = re.sub(r"\d", lambda digit: str((int(digit.group()) + 1) % 10), phrase, count=1)
                self.assertTrue(window_problems(notes.replace(phrase, changed), script))
        self.assertTrue(window_problems(notes.replace(WINDOW_HEADING, "## 다른 장"), script))


class PenInputDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes = read(UI_NOTES)
        cls.script = read(CHAT_WEB / "assets" / "chat.js")
        cls.html = read(CHAT_WEB / "index.html")
        cls.sheets = [read(CHAT_WEB / "assets" / name) for name in CSS_FILES]
        cls.spec = read(API_SPEC)

    def check(self, notes=None, script=None, html=None, sheets=None, spec=None):
        return problems(notes or self.notes, script or self.script, html or self.html, sheets or self.sheets, spec or self.spec)

    def test_chapter_matches_the_code(self):
        self.assertEqual(self.check(), [])

    def test_guide_sentence_and_touch_places_are_the_expected_ones(self):
        # 검사가 빈 값끼리 같다고 통과하지 않도록 지금 값을 직접 적는다.
        _, last = guide_step(self.script)
        self.assertEqual(last, "펜 입력을 지원하는 태블릿에서는 입력 칸에 펜으로 바로 써도 글자로 바뀌어요.")
        self.assertEqual(touch_selectors(self.sheets), [".campus-map-canvas", ".hand-head", ".hand-paper", ".page-scroll-thumb", ".pet"])
        self.assertEqual(textarea_tag(self.html), '<textarea id="question" rows="1" enterkeyhint="send" placeholder="질문하기">')

    def test_reviving_the_old_pad_chapter_or_its_rules_fails(self):
        for name, notes in {
            "옛 장 제목": self.notes + f"\n{OLD_HEADING}\n\n- 가상 문장.\n",
            "옛 압력 규칙": self.notes + f"\n- {OLD_RULES[0]}\n",
            "옛 시간 제한 문장(줄바꿈)": self.notes + "\n- " + OLD_RULES[2].replace(" 업로드와", "\n  업로드와") + "\n",
        }.items():
            with self.subTest(case=name):
                self.assertTrue(self.check(notes=notes))

    def test_changed_guide_sentence_fails_on_either_side(self):
        _, last = guide_step(self.script)
        changed = last.replace("바로 써도", "써도", 1)
        # 같은 문장이 가이드 모드 장에도 있으므로 이 장 안에서만 바꾼다.
        at = self.notes.index(HEADING)
        self.assertEqual(self.notes[at:].count(last), 1)
        self.assertTrue(self.check(notes=self.notes[:at] + self.notes[at:].replace(last, changed, 1)))
        # 코드만 바꿔도 실패한다. 단계 글과 영어·중국어 사전의 열쇠가 함께 바뀐다.
        self.assertTrue(self.check(script=self.script.replace(last, changed)))

    def test_changed_textarea_or_touch_action_fails(self):
        tag = textarea_tag(self.html)
        self.assertTrue(self.check(html=self.html.replace(tag, tag.replace(">", " readonly>"), 1)))
        # 입력 줄에 touch-action을 주면 문서의 다섯 곳 목록과 달라져 실패한다.
        sheets = [self.sheets[0] + "\n.composer-row { touch-action: manipulation; }\n", *self.sheets[1:]]
        self.assertTrue(self.check(sheets=sheets))

    def test_missing_quote_or_unverified_note_fails(self):
        for sentence in (QUOTE, NOT_VERIFIED):
            with self.subTest(sentence=sentence[:20]):
                self.assertEqual(flatten(self.notes).count(sentence), 1)
                lines = self.notes.split("\n")
                at = next(i for i, line in enumerate(lines) if sentence[:15] in line)
                cut = "\n".join(lines[:at] + lines[at + 1:])
                self.assertTrue(self.check(notes=cut))

    def test_spec_without_the_web_note_fails(self):
        self.assertTrue(self.check(spec=self.spec.replace(SPEC_SENTENCE, "웹 화면은 이 주소를 부르지 않는다.", 1)))


if __name__ == "__main__":
    unittest.main()

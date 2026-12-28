"""질문 추천 규칙 절의 숫자와 문장이 question-picks.js와 어긋나지 않는지 본다.

표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md`와 `question-picks.js` 두 파일만 읽는다.
절 경계는 줄 맨 앞 `## ` 제목만 본다. HTML 주석과 코드 블록 안 글은 규칙이 아니므로 걷어 내고 읽는다.
숫자가 든 규칙 줄은 낱말만 찾지 않고 줄 전체로 비교한다. 숫자는 코드 상수에서 채운다.
2026-12-28에 + 메뉴(#137)를 없애고 이 자리에 질문 추천을 두었다. 옛 메뉴의 절이 되살아나면 실패한다.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_NOTES = ROOT / "web" / "docs" / "UI_NOTES.md"
SCRIPT = ROOT / "api" / "app" / "chat_web" / "assets" / "question-picks.js"

SECTION_HEADING = "## 질문 추천 규칙"
OLD_HEADINGS = ("## 빠른 실행 링 예약 규칙 (#137)", "## + 메뉴 규칙 (#137)")

# 숫자가 든 규칙 줄. {값}에 코드 상수의 숫자를 넣어 줄 전체로 비교한다. 줄마다 있어야 하는 하위 절이 정해져 있다.
NUMBER_RULES = {
    "most": ("### 고르기", "- 한 번에 보이는 질문 {value}개: 서버가 급한 것부터 준 차례대로 앞에서 고른다. 값은 `most`다."),
    "waitMs": ("### 고르기", "- 서버를 기다리는 한도 {value}ms: 이 시간이 지나면 「추천 질문을 가져오지 못했어요」와 「다시 시도」를 보인다. 값은 `waitMs`다."),
    "gap": ("### 자리", "- 입력 줄과의 간격 {value}px: 목록과 입력 줄 사이를 띄운다. 값은 `gap`이다."),
    "edge": ("### 자리", "- 화면 가장자리 간격 {value}px: 목록을 보이는 칸 안으로 민다. 값은 `edge`다."),
}
# 숫자가 없는 규칙 줄. 뜻을 뒤집거나 다른 하위 절로 옮기면 실패하게 줄 전체로 비교한다.
PLAIN_RULES = {
    "### 고르기": (
        "- 질문을 고르는 것은 언어 모델이 아니라 서버의 규칙이다. 학생의 기록을 AI가 도는 컴퓨터로 보내지 않으려는 작업자의 판단이고, 화면 글에도 AI가 골랐다고 적지 않는다.",
        "- 질문 위의 작은 글은 고른 까닭이다(예: 「학사경고 2회 연속」). 학생의 숫자는 여기에만 있고, 질문 칸에 적히거나 저장되지 않는다.",
    ),
    "### 고른 뒤": (
        "- 고른 질문은 질문 칸에 적히기만 한다. 보내기는 학생이 누른다.",
        "- 칸에 쓰던 글이 있으면 버리지 않고 목록 끝에 「쓰던 질문」으로 남겨, 누르면 그대로 돌아온다.",
        "- 학생이 바뀌면(로그인, 로그아웃) 적어 준 질문을 칸에서 지운다. 학생이 직접 쓰거나 고친 글은 지우지 않는다.",
    ),
    "### 자리": (
        "- 닫힌 목록은 `hidden`이라 질문 칸 위에 아무것도 남기지 않는다. 열린 동안 질문 칸을 누르면(펜 포함) 목록만 닫히고 누름은 질문 칸에 그대로 간다.",
        "- 버튼의 왼쪽·위쪽 좌표가 열었을 때보다 1px 넘게 움직이면 닫고, 제자리면 자리만 다시 잡는다.",
    ),
    "### 닫기와 초점": (
        "- Esc로 닫으면 초점이 버튼으로 돌아오고 `aria-expanded`는 `false`가 된다. 문서의 다른 Esc 처리기로 올리지 않는다.",
        "- Tab은 막지 않고, 초점을 버튼에 먼저 돌려 둔 뒤 닫는다.",
        "- 바깥을 누르면 목록만 닫고 누른 자리의 기본 동작은 막지 않는다.",
    ),
}


def visible_lines(text):
    """HTML 주석과 코드 블록을 걷어 낸 줄들. 코드 블록 안의 `<!--`는 주석을 열지 않는다."""
    lines, fenced, commented = [], False, False
    for raw in text.split("\n"):
        if not commented and raw.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        line, rest = "", raw
        while rest:
            if commented:
                end = rest.find("-->")
                if end < 0:
                    rest = ""
                else:
                    commented, rest = False, rest[end + 3:]
            else:
                start = rest.find("<!--")
                if start < 0:
                    line, rest = line + rest, ""
                else:
                    line, commented, rest = line + rest[:start], True, rest[start + 4:]
        lines.append(line.rstrip())
    return lines


def sections(lines, heading):
    """줄 맨 앞 `## 제목`으로 시작해 다음 `#`·`##` 제목 앞에서 끝나는 절들(같은 제목이 여럿이면 모두)."""
    found, current = [], None
    for line in lines:
        if re.match(r"#{1,2}(?=[ \t]|$)", line):
            if current is not None:
                found.append(current)
            current = [] if line.strip() == heading else None
        elif current is not None:
            current.append(line)
    if current is not None:
        found.append(current)
    return found


def subsection(section, heading):
    """절 안에서 `### 제목` 아래, 다음 `#`~`####` 제목 앞까지의 줄들."""
    out, inside = [], False
    for line in section:
        if re.match(r"#{1,4}(?=[ \t]|$)", line):
            inside = line.strip() == heading
        elif inside:
            out.append(line)
    return out


def constants(script):
    """question-picks.js의 `const most = 4, edge = 8, gap = 8, waitMs = 6000;` 줄에서 읽은 숫자."""
    match = re.search(r"^\s*const most = (\d+), edge = (\d+), gap = (\d+), waitMs = (\d+);$", script, re.M)
    if not match:
        raise AssertionError("question-picks.js에서 most·edge·gap·waitMs 선언 줄을 찾지 못했다")
    return dict(zip(("most", "edge", "gap", "waitMs"), map(int, match.groups())))


def problems(doc, script):
    """문서의 질문 추천 절이 스크립트와 어긋나는 점들. 없으면 빈 목록."""
    found = []
    lines = visible_lines(doc)
    found += [f"옛 절이 남아 있다: {heading}" for heading in OLD_HEADINGS if sections(lines, heading)]
    matched = sections(lines, SECTION_HEADING)
    if len(matched) != 1:
        return found + [f"질문 추천 절이 {len(matched)}번 있다"]
    section = matched[0]
    values = constants(script)
    for name, (heading, rule) in NUMBER_RULES.items():
        line = rule.format(value=values[name])
        if subsection(section, heading).count(line) != 1 or section.count(line) != 1:
            found.append(f"{heading}: {name} 줄이 한 번 있지 않다")
    for heading, rules in PLAIN_RULES.items():
        part = subsection(section, heading)
        for rule in rules:
            if part.count(rule) != 1 or section.count(rule) != 1:
                found.append(f"{heading}: 규칙 줄이 한 번 있지 않다 — {rule[:24]}")
    return found


class QuestionPicksDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = UI_NOTES.read_text(encoding="utf-8")
        cls.script = SCRIPT.read_text(encoding="utf-8")

    def test_section_matches_script(self):
        self.assertEqual(problems(self.doc, self.script), [])
        self.assertEqual(constants(self.script), {"most": 4, "edge": 8, "gap": 8, "waitMs": 6000})

    def test_changed_number_fails(self):
        # 문서의 숫자 하나만 바꿔도, 코드의 숫자 하나만 바꿔도 잡는다.
        for old, new in (("보이는 질문 4개", "보이는 질문 5개"), ("한도 6000ms", "한도 5000ms"), ("입력 줄과의 간격 8px", "입력 줄과의 간격 6px"),
                         ("- 화면 가장자리 간격 8px: 목록을", "- 화면 가장자리 간격 12px: 목록을")):
            with self.subTest(doc=new):
                self.assertEqual(self.doc.count(old), 1)
                self.assertTrue(problems(self.doc.replace(old, new), self.script))
        for old, new in (("const most = 4,", "const most = 3,"), ("waitMs = 6000;", "waitMs = 900;"), ("gap = 8,", "gap = 4,"), (" edge = 8,", " edge = 16,")):
            with self.subTest(script=new):
                self.assertEqual(self.script.count(old), 1)
                self.assertTrue(problems(self.doc, self.script.replace(old, new)))

    def test_removed_moved_or_hidden_rule_fails(self):
        rule = PLAIN_RULES["### 고른 뒤"][0]
        self.assertEqual(self.doc.count(rule), 1)
        cases = {
            "줄 삭제": self.doc.replace(rule + "\n", "", 1),
            "뜻 뒤집기": self.doc.replace("적히기만 한다. 보내기는 학생이 누른다.", "적히고 바로 보내진다.", 1),
            "AI가 고른다고 적음": self.doc.replace("언어 모델이 아니라 서버의 규칙이다.", "언어 모델이다.", 1),
            "주석으로 감춤": self.doc.replace(rule, f"<!-- {rule} -->", 1),
            "다른 하위 절로 옮김": self.doc.replace(rule + "\n", "", 1).replace("### 목록의 움직임\n\n", f"### 목록의 움직임\n\n{rule}\n", 1),
            "코드 블록에 넣음": self.doc.replace(rule, f"```\n{rule}\n```", 1),
            "절 두 번": self.doc + f"\n{SECTION_HEADING}\n\n### 고르기\n",
            "옛 절 되살림": self.doc + f"\n{OLD_HEADINGS[1]}\n\n- 순서\n",
        }
        for name, doc in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(doc, self.doc)
                self.assertTrue(problems(doc, self.script))


if __name__ == "__main__":
    unittest.main()

"""+ 메뉴 규칙 절(#137)의 숫자와 항목 순서가 quick-actions.js와 같은지 본다.

2026-12-21에 방울이 펼쳐지던 링을 메뉴로 다시 만들면서 링의 회차·타이머 규칙을 보던 검사(test_quick_ring_doc.py)를 이 검사로 바꿨다.
표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md`와 `quick-actions.js` 두 파일만 읽는다.
절 경계는 줄 맨 앞 `## ` 제목만 본다. HTML 주석과 코드 블록 안 글은 규칙이 아니므로 걷어 내고 읽는다.
숫자가 든 규칙 줄은 낱말만 찾지 않고 줄 전체로 비교한다. 숫자는 코드 상수에서 채운다.
2026-12-22에 손글씨 항목을 펜 버튼·필기 패드와 함께 뺐다. 메뉴는 네 항목이고, 규칙 줄에 손글씨나 펜 버튼이 되살아나면 실패한다.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_NOTES = ROOT / "web" / "docs" / "UI_NOTES.md"
SCRIPT = ROOT / "api" / "app" / "chat_web" / "assets" / "quick-actions.js"

SECTION_HEADING = "## + 메뉴 규칙 (#137)"
OLD_HEADING = "## 빠른 실행 링 예약 규칙 (#137)"

# 숫자가 든 규칙 줄. {값}에 코드 상수의 숫자를 넣어 줄 전체로 비교한다. 줄마다 있어야 하는 하위 절이 정해져 있다.
NUMBER_RULES = {
    "waitMs": ("### 항목", "- 홈을 기다리는 한도 {value}ms: 이 시간이 지나도록 홈 화면이 적용되지 않으면 누르지 않는다. 값은 `waitMs`다."),
    "gap": ("### 자리", "- + 버튼과의 간격 {value}px: 메뉴와 + 버튼 사이를 띄운다. 값은 `gap`이다."),
    "edge": ("### 자리", "- 화면 가장자리 간격 {value}px: 메뉴를 보이는 칸 안으로 민다. 값은 `edge`다."),
}
# 숫자가 없는 규칙 줄. 뜻을 뒤집거나 다른 하위 절로 옮기면 실패하게 줄 전체로 비교한다.
PLAIN_RULES = {
    "### 항목": (
        "- 대상 버튼이 없거나 숨어 있으면 항목을 숨기고, 잠겨 있으면 항목도 잠근다. 구분선은 앞뒤 묶음에 보이는 항목이 모두 있을 때만 보인다.",
        "- 이 메뉴가 켜진 입력 줄에서는 클립 버튼을 줄에 두지 않는다. 스크립트가 돌지 않은 화면에서는 클립 버튼이 줄에 그대로 보인다.",
    ),
    "### 자리": (
        "- 닫힌 메뉴는 `hidden`이라 질문 칸 위에 아무것도 남기지 않는다. 열린 동안 질문 칸을 누르면(펜 포함) 메뉴만 닫히고 누름은 질문 칸에 그대로 간다.",
        "- + 버튼의 왼쪽·위쪽 좌표가 열었을 때보다 1px 넘게 움직이면 닫고, 제자리면 자리만 다시 잡는다.",
    ),
    "### 닫기와 초점": (
        "- Esc로 닫으면 초점이 + 버튼으로 돌아오고 `aria-expanded`는 `false`가 된다. 문서의 다른 Esc 처리기로 올리지 않는다.",
        "- Tab은 막지 않고, 초점을 + 버튼에 먼저 돌려 둔 뒤 닫는다.",
        "- 바깥을 누르면 메뉴만 닫고 누른 자리의 기본 동작은 막지 않는다.",
    ),
    "### 메뉴의 움직임": (
        "- 메뉴는 전환 없이 바로 열고 닫는다. 동작 줄이기 설정에 따라 달라지는 것이 없다.",
    ),
}
ORDER_RULE = "- 순서는 {names}이다. 항목마다 아이콘과 이름을 함께 적는다."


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
    """quick-actions.js의 `const edge = 8, gap = 8, waitMs = 1500;` 줄에서 읽은 숫자."""
    match = re.search(r"^\s*const edge = (\d+), gap = (\d+), waitMs = (\d+);$", script, re.M)
    if not match:
        raise AssertionError("quick-actions.js에서 edge·gap·waitMs 선언 줄을 찾지 못했다")
    return {"edge": int(match.group(1)), "gap": int(match.group(2)), "waitMs": int(match.group(3))}


def menu_names(script):
    """스크립트의 항목 순서대로 한국어 이름. 묶음이 바뀌는 자리에 「구분선」을 넣는다."""
    ko = re.search(r"^\s*ko: \{(.*)\},$", script, re.M)
    if not ko:
        raise AssertionError("quick-actions.js에서 한국어 사전 줄을 찾지 못했다")
    words = dict(re.findall(r'(\w+): "([^"]*)"', ko.group(1)))
    items = re.findall(r'^\s*\{ id: "(\w+)", group: "(\w+)",', script, re.M)
    names, last = [], None
    for name, group in items:
        if last is not None and group != last:
            names.append("구분선")
        names.append(words[name])
        last = group
    return names


def problems(doc, script):
    """문서의 + 메뉴 절이 스크립트와 어긋나는 점들. 없으면 빈 목록."""
    found = []
    lines = visible_lines(doc)
    if sections(lines, OLD_HEADING):
        found.append("옛 링 절이 남아 있다")
    matched = sections(lines, SECTION_HEADING)
    if len(matched) != 1:
        return found + [f"+ 메뉴 절이 {len(matched)}번 있다"]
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
    order = ORDER_RULE.format(names=", ".join(menu_names(script)))
    if subsection(section, "### 항목").count(order) != 1:
        found.append("### 항목: 순서 줄이 스크립트의 순서와 다르다")
    # 손글씨 항목은 2026-12-22에 펜 버튼·필기 패드와 함께 뺐다. 절 안 규칙 줄(첫 문단의 내력 설명은 빼고)에 다시 적히면 안 된다.
    rules = [line for line in section if line.startswith(("- ", "  "))]
    if any("손글씨" in line or "handwriting" in line or "펜 버튼" in line for line in rules):
        found.append("규칙 줄에 없앤 손글씨 항목이나 펜 버튼이 남아 있다")
    return found


class QuickMenuDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = UI_NOTES.read_text(encoding="utf-8")
        cls.script = SCRIPT.read_text(encoding="utf-8")

    def test_section_matches_script(self):
        self.assertEqual(problems(self.doc, self.script), [])

    def test_script_has_four_items_in_two_groups(self):
        # 2026-12-22에 손글씨 항목을 뺐다. 첨부 묶음은 사진 첨부 하나이고, 구분선 뒤에 학사 기능 셋이 온다.
        self.assertEqual(menu_names(self.script), ["사진 첨부", "구분선", "졸업 요건 진단", "비교과 추천", "학사 일정"])
        self.assertNotIn("handwriting", self.script)
        self.assertNotIn("손글씨", self.script)
        self.assertEqual(constants(self.script), {"edge": 8, "gap": 8, "waitMs": 1500})

    def test_changed_number_fails(self):
        # 문서의 숫자 하나만 바꿔도, 코드의 숫자 하나만 바꿔도 잡는다.
        for old, new in (("한도 1500ms", "한도 1200ms"), ("간격 8px: 메뉴와", "간격 6px: 메뉴와"), ("가장자리 간격 8px", "가장자리 간격 12px")):
            with self.subTest(doc=new):
                self.assertEqual(self.doc.count(old), 1)
                self.assertTrue(problems(self.doc.replace(old, new), self.script))
        for old, new in (("waitMs = 1500;", "waitMs = 900;"), ("gap = 8,", "gap = 4,"), ("const edge = 8,", "const edge = 16,")):
            with self.subTest(script=new):
                self.assertEqual(self.script.count(old), 1)
                self.assertTrue(problems(self.doc, self.script.replace(old, new)))

    def test_changed_order_fails(self):
        swapped = self.doc.replace("사진 첨부, 구분선, 졸업 요건 진단, 비교과 추천", "사진 첨부, 구분선, 비교과 추천, 졸업 요건 진단", 1)
        self.assertNotEqual(swapped, self.doc)
        self.assertTrue(problems(swapped, self.script))
        # 없앤 손글씨 항목을 순서 줄에 되살려도 실패한다.
        revived = self.doc.replace("사진 첨부, 구분선, 졸업 요건 진단", "사진 첨부, 손글씨 입력, 구분선, 졸업 요건 진단", 1)
        self.assertNotEqual(revived, self.doc)
        self.assertTrue(problems(revived, self.script))

    def test_revived_pen_button_rule_fails(self):
        # 펜 버튼을 대신 누른다는 옛 규칙 줄을 되살리면 실패한다.
        rule = PLAIN_RULES["### 항목"][1]
        self.assertEqual(self.doc.count(rule), 1)
        revived = self.doc.replace(rule, rule.replace("클립 버튼을", "클립·펜 버튼을", 1), 1)
        self.assertNotEqual(revived, self.doc)
        self.assertTrue(problems(revived, self.script))
        added = self.doc.replace(rule, rule + "\n- 손글씨 입력은 펜 버튼(`#handwriting-button`)을 대신 누른다.", 1)
        self.assertTrue(problems(added, self.script))

    def test_removed_moved_or_hidden_rule_fails(self):
        rule = PLAIN_RULES["### 닫기와 초점"][0]
        self.assertEqual(self.doc.count(rule), 1)
        cases = {
            "줄 삭제": self.doc.replace(rule + "\n", "", 1),
            "뜻 뒤집기": self.doc.replace("`aria-expanded`는 `false`가 된다. 문서의 다른", "`aria-expanded`는 `true`로 남는다. 문서의 다른", 1),
            "주석으로 감춤": self.doc.replace(rule, f"<!-- {rule} -->", 1),
            "다른 하위 절로 옮김": self.doc.replace(rule + "\n", "", 1).replace("### 메뉴의 움직임\n\n", f"### 메뉴의 움직임\n\n{rule}\n", 1),
            "코드 블록에 넣음": self.doc.replace(rule, f"```\n{rule}\n```", 1),
            "절 두 번": self.doc + f"\n{SECTION_HEADING}\n\n### 항목\n",
            "옛 절 되살림": self.doc + f"\n{OLD_HEADING}\n\n- 회차\n",
        }
        for name, doc in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(doc, self.doc)
                self.assertTrue(problems(doc, self.script))


if __name__ == "__main__":
    unittest.main()

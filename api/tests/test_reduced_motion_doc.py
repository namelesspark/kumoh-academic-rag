"""`## 접근성` 안 「동작 줄이기 설정 변경」 절(#221)이 합의한 규칙 줄 세 개를 지키는지 본다.
빠른 실행 링을 넣은 적용 대상 문장(#227)도 줄 전체로 비교해, 대상 하나만 빠져도 실패하게 한다.
첫 화면↔채팅 전환 규칙 다섯 줄(#239)도 같은 절에 한 번씩 있어야 하며, 기존 세 줄과 같은 변형 검사를 받는다.
규칙 줄과 적용 대상 문장은 문서 원문 전체에서도 한 번만 나와야 한다. 숨김 판정을 거치지 않고 글머리를 뺀 본문을 세므로
글머리를 바꾸거나 인용·목록·주석·코드 블록에 남긴 복사본도 실패한다(#239 교차 검토).
오판은 엄격한 쪽으로만 나게 한다. 중복은 숨은 글까지 세고, 있는지 볼 때는 애매한 펜스를 숨은 쪽으로 친다.

표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다. 스크립트의 실제 등록 모양은 웹 테스트가 따로 본다.
`## 접근성` 절은 줄 맨 앞 `#`·`##` 제목에서 끝나고, 하위 절은 줄 맨 앞 `#`~`####` 제목에서 끝난다.
문단 바로 아래 `=`·`-`만 있는 줄(밑줄 제목)도 두 절을 모두 닫는다. 빈 줄 뒤 `---`는 구분선이라 닫지 않는다.
규칙 줄을 `####`나 밑줄 제목 아래로 옮기면 다른 절로 옮긴 것으로 보고 누락으로 친다.
HTML 주석과 코드 블록 안 글은 규칙이 아니라 예문이므로 걷어 내고 읽는다. 코드 블록 안의 `<!--`는 주석을 열지 않는다(#230).
`visible_lines()`는 펜스와 주석을 줄 단위로 따진다. 목록·인용 표시 뒤나 깊이 들여쓴 펜스도 블록으로 보고(#239),
그 밖의 목록·인용문 구조는 해석하지 않는다.
줄 앞 공백 1~3칸은 화면 모양을 바꾸지 않으므로 걷어 내고 비교한다. 들여쓴 제목도 절 경계로 잡는다.
`discover -s api/tests`에서 모듈 경로가 달라지므로 도우미는 다른 테스트 모듈에서 가져오지 않는다.
빠른 실행 링·답변 모드 절의 `### 동작 줄이기`는 제목 줄 전체를 비교하므로 이 절로 잘못 잡지 않는다.
"""

import re
import unittest
from pathlib import Path

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"

PARENT_HEADING = "## 접근성"
SECTION_HEADING = "### 동작 줄이기 설정 변경"
PARENT_BOUNDARY = re.compile(r"#{1,2}(?=[ \t]|$)")
SECTION_BOUNDARY = re.compile(r"#{1,4}(?=[ \t]|$)")
FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})")
# 펜스 앞에 올 수 있는 목록 표시(`-`·`*`·`+`·`1.`·`1)`)와 인용 표시(`>`). 블록을 닫는 줄의 들여쓰기 한도를 정할 때 쓴다.
CONTAINER = re.compile(r"(?: {0,3}(?:>[ ]?|(?:[-*+]|\d{1,9}[.)])[ ]+))*")
QUOTE_MARK = re.compile(r" {0,3}>[ ]?")
LEADING_SPACES = re.compile(r"^ {1,3}(?! )")
# 밑줄 제목(setext): 문단 줄 바로 아래 `=`나 `-`만 있는 줄이 윗줄들을 1·2단계 제목으로 만든다.
SETEXT_UNDERLINE = re.compile(r"=+|-+")
NOT_PARAGRAPH = re.compile(r"$|#{1,6}(?:[ \t]|$)|>|(?:[-*+]|\d{1,9}[.)])(?:[ \t]|$)| {4}|\t")
# 낱말만 보면 「한 번만」을 「여러 번」으로 바꿔도 통과하므로 줄 전체를 비교한다.
BASE_RULE_LINES = (
    "- 첫 표시에는 미디어 쿼리(화면 조건 객체)의 현재 `matches` 값을 그대로 적용한다.",
    "- 화면을 연 뒤 설정을 켜면 진행 중인 전환과 걸어 둔 예약을 즉시 정리하고 최종 모양을 보여 준다.",
    "- 바뀜 처리기는 `addEventListener`가 함수면 그것으로, 아니면 옛 방식 `addListener`로 한 번만 등록하고, 둘 다 없으면 등록을 건너뛴다.",
)
# 첫 화면↔채팅 전환 규칙(#239): 양방향 즉시 완료, 마무리 함수 먼저, 초점, 늦은 콜백, 다시 꺼도 재생 안 함.
CHAT_VIEW_RULE_LINES = (
    "- 첫 화면↔채팅 전환(`setChatView`) 도중 설정을 켜면 들어가기와 돌아오기 모두 전환 Promise를 기다리지 않고 "
    "목적지 화면을 그리며 `data-chat-direction`을 지운다.",
    "- 처리기는 최신 요청의 마무리 함수(`apply` 실행과 방향 속성 제거)를 먼저 동기로 실행한 뒤 `skipTransition()`을 부르고, "
    "보관한 전환 객체와 마무리 함수 쌍을 비운다.",
    "- 입력창의 초점은 그대로 두고, 숨겨지는 대화 목록에 초점이 있었으면 서랍의 `inert`를 푼 뒤 입력창으로 한 번만 옮긴다.",
    "- 늦게 온 DOM 콜백과 `ready`·`updateCallbackDone`·`finished`의 완료나 거부는 화면 순번(`screenSequence`)과 "
    "적용 여부로 걸러 화면·초점·다음 전환의 방향 속성을 바꾸지 않는다.",
    "- 설정을 다시 꺼도 중단한 전환은 재생하지 않는다.",
)
RULE_LINES = BASE_RULE_LINES + CHAT_VIEW_RULE_LINES

# 채팅 화면 전환을 설명하는 #88 절의 안내 줄. 위 규칙 절과 이어 준다.
CHAT_VIEW_HEADING = "## 채팅 화면과 가운데 축 (#88)"
CHAT_VIEW_LINK_LINE = "전환 도중 설정을 켤 때 첫 화면↔채팅 전환을 끝내는 순서는 「접근성」의 `### 동작 줄이기 설정 변경`에 적는다."

# 적용 대상 문장(#227). 대상 하나를 빼도 걸리도록 줄 전체를 비교한다.
TARGET_LINE = (
    "화면을 연 채로 운영체제의 동작 줄이기(`prefers-reduced-motion`)를 켜는 경우를 다룬다. "
    "기능 패널, 깊이 생각 반짝임, 전송 아이콘, 캠퍼스 배경, 답변 모드 선택 표시, 빠른 실행 링이 같은 규칙을 따른다. "
    "빠른 실행 링의 단계별 정리는 「빠른 실행 링 예약 규칙」 절의 `### 동작 줄이기`에 적는다."
)


def visible_lines(text):
    """HTML 주석과 코드 블록을 걷어 낸 줄 목록. 닫히지 않은 주석·코드 블록은 문서 끝까지 숨은 것으로 본다.

    한 줄씩 읽으며 펜스 상태와 주석 상태를 함께 따진다(#230). 코드 블록 안의 `<!--`는 예문이라 주석을 열지 않고,
    주석 안의 펜스 모양 줄은 블록을 열지 않는다. 펜스는 주석 밖에서 시작하는 줄에서만 연다.
    목록·인용 표시 뒤나 네 칸 이상 들여쓴 펜스도 여는 줄로 본다(#239). 목록 안 코드일 수 있어 애매하면 숨은 쪽을 고른다.
    여는 펜스와 같은 글자로만 된 줄(길이는 같거나 길게)이 블록을 닫는다. 닫는 줄의 들여쓰기는
    「여는 펜스까지의 폭」과 세 칸 중 큰 값까지 허용해, 마크다운보다 일찍 닫지 않는다.
    인용(`>`) 안에서 연 블록은 닫는 줄의 `>`를 같은 수만큼 걷어 내고 보며, `>`가 빠진 줄에서 인용과 함께 닫힌다.
    블록 안의 「```text」 줄이나 허용 폭보다 깊이 들여쓴 펜스 줄은 글로 본다.
    여러 줄 주석은 여는 표식 앞 글과 닫는 표식 뒤 글을 한 줄로 잇는다.
    """
    lines = []
    fence = None
    in_comment = False
    pending = ""
    for raw in text.splitlines():
        if fence is not None:
            marker, quotes, allowed = fence
            # 인용 안에서 연 블록은 닫는 줄도 같은 수의 `>`를 먼저 걷어 낸다.
            body = raw
            quote_ended = False
            for _ in range(quotes):
                mark = QUOTE_MARK.match(body)
                if not mark:
                    quote_ended = True
                    break
                body = body[mark.end() :]
            if not quote_ended:
                closing = re.fullmatch(rf" {{0,{allowed}}}(`{{3,}}|~{{3,}})[ \t]*", body)
                if closing and closing.group(1)[0] == marker[0] and len(closing.group(1)) >= len(marker):
                    fence = None
                continue
            # 교차 검토 재현(#239): `>`가 빠진 줄(빈 줄 포함)에서 인용이 끝나면 그 안의 코드 블록도 닫힌다.
            fence = None
        if not in_comment:
            # 교차 검토 재현(#239): 목록·인용 표시 뒤나 네 칸 이상 들여쓴 펜스도 여는 줄로 본다.
            # 목록 안 코드 블록일 수 있으므로, 애매하면 숨은 쪽(규칙 누락)으로 판정해 엄격하게 실패한다.
            prefix = CONTAINER.match(raw).group(0)
            opened = FENCE.match(raw, len(prefix))
            if opened:
                quotes = prefix.count(">")
                indent = len(QUOTE_MARK.sub("", prefix)) + opened.start(1) - len(prefix)
                # 닫는 줄의 들여쓰기 한도. 마크다운이 허용하는 폭보다 넓지 않게 잡아 일찍 닫지 않는다.
                fence = (opened.group(1), quotes, max(indent, 3))
                continue
        out = pending if in_comment else ""
        rest = raw
        while True:
            if in_comment:
                end = rest.find("-->")
                if end < 0:
                    break
                rest = rest[end + 3 :]
                in_comment = False
            start = rest.find("<!--")
            if start < 0:
                out += rest
                break
            out += rest[:start]
            rest = rest[start + 4 :]
            in_comment = True
        if in_comment:
            pending = out
            continue
        pending = ""
        lines.append(shown(out))
    if in_comment and pending:
        lines.append(shown(pending))
    return lines


def shown(line):
    """화면에 보이는 모양으로 줄을 맞춘다.

    줄 끝 공백은 보이지 않는다. 줄 앞 공백 1~3칸도 제목·목록·문단 모양을 바꾸지 않으므로 걷어 낸다(#239 교차 검토).
    탭이나 네 칸 이상 들여쓰기는 코드 블록이 될 수 있어 그대로 둔다.
    """
    return LEADING_SPACES.sub("", line.rstrip(" \t"), count=1)


def block_after(lines, heading, boundary):
    """`heading` 줄 다음부터 `boundary` 제목 앞(없으면 끝)까지의 줄 목록. 제목이 한 번이 아니면 None."""
    starts = [index for index, line in enumerate(lines) if line == heading]
    if len(starts) != 1:
        return None
    start = starts[0]
    for index in range(start + 1, len(lines)):
        if boundary.match(lines[index]):
            return lines[start + 1 : index]
        # 교차 검토 재현(#239): `Example` 아래 `-------`는 밑줄 제목이라 절을 닫는다. 제목은 바로 위 문단 전체다.
        if SETEXT_UNDERLINE.fullmatch(lines[index]) and is_paragraph(lines[index - 1]) and index - 1 > start:
            first = index - 1
            while first - 1 > start and is_paragraph(lines[first - 1]):
                first -= 1
            return lines[start + 1 : first]
    return lines[start + 1 :]


def is_paragraph(line):
    """빈 줄·`#` 제목·인용·목록·들여쓴 코드가 아닌 문단 줄인지. 밑줄 제목은 문단 아래에만 붙는다."""
    return not NOT_PARAGRAPH.match(line) and not SETEXT_UNDERLINE.fullmatch(line)


def reduced_motion_doc_problems(notes):
    """상위 절·하위 절이 없거나 두 번이거나, 규칙 줄이 빠지거나 겹치거나 다른 절로 가면 문제를 돌려준다."""
    lines = visible_lines(notes)
    parent = block_after(lines, PARENT_HEADING, PARENT_BOUNDARY)
    if parent is None:
        return [f"{PARENT_HEADING!r} 제목이 문서에 한 번 있어야 한다."]
    if lines.count(SECTION_HEADING) != 1:
        return [f"{SECTION_HEADING!r} 제목이 문서에 한 번 있어야 한다."]
    section = block_after(parent, SECTION_HEADING, SECTION_BOUNDARY)
    if section is None:
        return [f"{SECTION_HEADING!r} 절이 {PARENT_HEADING!r} 안에 있어야 한다."]
    problems = [f"{SECTION_HEADING!r}에 규칙 줄 {rule!r}이(가) 한 번 있어야 한다." for rule in RULE_LINES if section.count(rule) != 1]
    if section.count(TARGET_LINE) != 1:
        problems.append(f"{SECTION_HEADING!r}에 적용 대상 문장이 한 번 있어야 한다.")
    # 교차 검토 재현(#239): 절 안의 원문을 두고 같은 줄을 다른 절에 복사해도 보이는 규칙이 두 번이 된다.
    # 글머리를 바꾸거나 인용·목록·코드로 감싸도 같은 글이 남는다. 숨김 여부를 따지다 놓치지 않도록(#239 교차 검토)
    # 숨은 글까지 포함한 원문 전체에서 글머리를 뺀 본문을 센다. 주석·코드 블록 속 복사본도 중복으로 친다.
    for line in (*RULE_LINES, TARGET_LINE):
        body = line[2:] if line.startswith("- ") else line
        if notes.count(body) > 1:
            problems.append(f"문서 전체에 {line[:30]!r}… 글이 한 번만 있어야 한다.")
    return problems


class ReducedMotionDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes = UI_NOTES.read_text(encoding="utf-8")

    def replaced(self, old, new):
        """`old`가 문서에 정확히 한 번 있는지 확인하고 바꾼 문서를 돌려준다."""
        self.assertEqual(self.notes.count(old), 1, old)
        return self.notes.replace(old, new, 1)

    def section_text(self):
        """하위 절 제목 줄부터 다음 `##` 제목 앞까지의 원문."""
        start = self.notes.index(f"{SECTION_HEADING}\n")
        end = self.notes.index("\n## ", start)
        return self.notes[start : end + 1]

    def test_section_follows_agreed_rules(self):
        self.assertEqual(reduced_motion_doc_problems(self.notes), [])

    def test_rule_moved_under_level_four_heading_fails(self):
        # 교차 검토 재현: 규칙 한 줄을 잘라 같은 절 끝에 새로 단 `#### 별도 규칙` 아래에 붙인다.
        for rule in RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            moved = removed.replace(
                "\n## 시연 화면 검증 기록", f"\n#### 별도 규칙\n\n{rule}\n\n## 시연 화면 검증 기록", 1
            )
            with self.subTest(rule=rule):
                self.assertNotEqual(moved, removed)
                self.assertTrue(reduced_motion_doc_problems(moved))

    def test_missing_or_duplicated_rule_fails(self):
        for rule in RULE_LINES:
            with self.subTest(removed=rule):
                self.assertTrue(reduced_motion_doc_problems(self.replaced(f"{rule}\n", "")))
            with self.subTest(duplicated=rule):
                self.assertTrue(reduced_motion_doc_problems(self.replaced(f"{rule}\n", f"{rule}\n{rule}\n")))
            with self.subTest(duplicated_with_trailing_space=rule):
                self.assertTrue(reduced_motion_doc_problems(self.replaced(f"{rule}\n", f"{rule}\n{rule} \n")))

    def test_flipped_rule_fails(self):
        flips = {
            "현재 `matches` 값을 그대로": "처음 `matches` 값을 무시하고",
            "즉시 정리하고": "끝날 때까지 기다리고",
            "한 번만 등록하고": "바뀔 때마다 다시 등록하고",
            "아니면 옛 방식 `addListener`로": "아니면 등록하지 않고",
            # 첫 화면↔채팅 전환(#239)
            "들어가기와 돌아오기 모두": "들어가기에서만",
            "전환 Promise를 기다리지 않고": "전환 Promise를 기다린 뒤",
            # 순서를 거꾸로 하면 늦은 콜백이 오기 전까지 옛 화면이 한 프레임 남는다.
            "마무리 함수(`apply` 실행과 방향 속성 제거)를 먼저 동기로 실행한 뒤 `skipTransition()`을 부르고": (
                "`skipTransition()`을 먼저 부른 뒤 마무리 함수(`apply` 실행과 방향 속성 제거)를 실행하고"
            ),
            "입력창의 초점은 그대로 두고": "입력창의 초점은 목록 버튼으로 옮기고",
            "`inert`를 푼 뒤 입력창으로 한 번만 옮긴다": "`inert`를 풀기 전에 입력창으로 옮긴다",
            "방향 속성을 바꾸지 않는다": "방향 속성을 다시 붙인다",
            "중단한 전환은 재생하지 않는다": "중단한 전환을 처음부터 재생한다",
        }
        for old, new in flips.items():
            with self.subTest(flip=old):
                self.assertTrue(reduced_motion_doc_problems(self.replaced(old, new)))

    def test_missing_renamed_or_duplicated_heading_fails(self):
        cases = {
            "하위 절 제목 삭제": self.replaced(f"{SECTION_HEADING}\n", ""),
            # 다른 절에 이미 있는 `### 동작 줄이기`로 줄여도 이 절로 치지 않는다.
            "다른 절 제목과 같은 이름": self.replaced(f"{SECTION_HEADING}\n", "### 동작 줄이기\n"),
            "하위 절 제목 중복": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{SECTION_HEADING}\n"),
            "상위 절 제목 삭제": self.replaced(f"{PARENT_HEADING}\n", "## 접근 방식\n"),
            "상위 절 제목 중복": self.replaced(f"{PARENT_HEADING}\n", f"{PARENT_HEADING}\n\n{PARENT_HEADING}\n"),
            "절 통째 삭제": self.replaced(self.section_text(), ""),
        }
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertTrue(reduced_motion_doc_problems(modified))

    def test_section_moved_out_of_accessibility_fails(self):
        section = self.section_text()
        removed = self.replaced(section, "")
        cases = {
            "다른 상위 절 끼움": self.replaced(f"{SECTION_HEADING}\n", f"## 다른 절\n\n{SECTION_HEADING}\n"),
            "문서 끝으로 이동": f"{removed.rstrip()}\n\n{section}",
            "빠른 실행 링 절로 이동": removed.replace(
                "## 빠른 실행 링 예약 규칙 (#137)\n", f"## 빠른 실행 링 예약 규칙 (#137)\n\n{section}\n", 1
            ),
        }
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertTrue(reduced_motion_doc_problems(modified))

    def test_rule_moved_to_other_section_fails(self):
        # 규칙 줄을 같은 단계 다른 절이나 다른 절의 `### 동작 줄이기` 아래로 옮긴다.
        # 첫 화면↔채팅 전환 규칙(#239)은 채팅 화면 전환을 설명하는 #88 절로 옮겨도 실패해야 한다.
        targets = (
            "## 시연 화면 검증 기록 (2026-11-14)\n",
            "## 빠른 실행 링 예약 규칙 (#137)\n",
            "## 답변 모드 선택 표시 시간 규칙\n",
            "## 채팅 화면과 가운데 축 (#88)\n",
        )
        for rule in RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            for target in targets:
                self.assertEqual(removed.count(target), 1, target)
                moved = removed.replace(target, f"{target}\n{rule}\n", 1)
                with self.subTest(rule=rule, target=target):
                    self.assertTrue(reduced_motion_doc_problems(moved))
            # `## 접근성` 안이지만 같은 단계의 다른 `###` 절로 옮긴다.
            with self.subTest(rule=rule, target="같은 단계 새 절"):
                moved = removed.replace("\n## 시연 화면 검증 기록", f"\n### 덧붙임\n\n{rule}\n\n## 시연 화면 검증 기록", 1)
                self.assertNotEqual(moved, removed)
                self.assertTrue(reduced_motion_doc_problems(moved))

    def test_rules_only_in_comment_or_code_block_fail(self):
        section = self.section_text()
        body = section[len(f"{SECTION_HEADING}\n") :]
        cases = {
            "절 전체 주석": self.replaced(section, f"<!--\n{section}-->\n"),
            "본문 주석": self.replaced(body, f"<!--\n{body}-->\n"),
            "닫히지 않은 주석": self.replaced(body, f"<!--\n{body}"),
            "본문 코드 블록": self.replaced(body, f"```text\n{body}```\n"),
            "물결 코드 블록": self.replaced(body, f"~~~\n{body}~~~\n"),
            "닫히지 않은 코드 블록": self.replaced(body, f"```\n{body}"),
        }
        for rule in RULE_LINES:
            cases[f"한 줄 주석 {rule[:12]}"] = self.replaced(f"{rule}\n", f"<!-- {rule} -->\n")
            cases[f"한 줄 코드 블록 {rule[:12]}"] = self.replaced(f"{rule}\n", f"```\n{rule}\n```\n")
            # 교차 검토 재현(#227): 블록 안 「```text」 줄은 블록을 닫지 않는다.
            cases[f"블록 안 여는 펜스 모양 줄 {rule[:12]}"] = self.replaced(f"{rule}\n", f"```text\n```text\n{rule}\n```\n")
            # 교차 검토 재현(#227): 네 칸 들여쓴 펜스 줄은 블록을 닫지 않는다.
            cases[f"블록 안 들여쓴 펜스 줄 {rule[:12]}"] = self.replaced(f"{rule}\n", f"```text\n    ```\n{rule}\n```\n")
        cases["적용 대상 문장 블록 안 여는 펜스 모양 줄"] = self.replaced(
            f"{TARGET_LINE}\n", f"```text\n```text\n{TARGET_LINE}\n```\n"
        )
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertTrue(reduced_motion_doc_problems(modified))

    def test_target_line_without_quick_ring_fails(self):
        # 교차 검토 재현(#227): 적용 대상에서 빠른 실행 링을 빼고, 링 안내 문장까지 지운다.
        reverted = TARGET_LINE.replace(", 빠른 실행 링이 같은", "가 같은").split(" 빠른 실행 링의 단계별")[0]
        self.assertNotIn("빠른 실행 링", reverted)
        cases = {
            "링만 뺌": self.replaced(", 빠른 실행 링이 같은 규칙을", "가 같은 규칙을"),
            "#221 문장으로 되돌림": self.replaced(f"{TARGET_LINE}\n", f"{reverted}\n"),
            "문장 삭제": self.replaced(f"{TARGET_LINE}\n", ""),
            "문장 중복": self.replaced(f"{TARGET_LINE}\n", f"{TARGET_LINE}\n{TARGET_LINE}\n"),
            "주석": self.replaced(f"{TARGET_LINE}\n", f"<!-- {TARGET_LINE} -->\n"),
            "링 절로 이동": self.replaced(f"{TARGET_LINE}\n", "").replace(
                "## 빠른 실행 링 예약 규칙 (#137)\n", f"## 빠른 실행 링 예약 규칙 (#137)\n\n{TARGET_LINE}\n", 1
            ),
        }
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertTrue(reduced_motion_doc_problems(modified))

    def test_rule_copied_to_other_section_fails(self):
        # 교차 검토 재현(#239): 원문은 제자리에 두고 같은 줄을 다른 절에 한 줄 더 복사한다.
        targets = (
            "## 채팅 화면과 가운데 축 (#88)\n",
            "## 시연 화면 검증 기록 (2026-11-14)\n",
            "## 빠른 실행 링 예약 규칙 (#137)\n",
        )
        for line in (*RULE_LINES, TARGET_LINE):
            for target in targets:
                copied = self.replaced(target, f"{target}\n{line}\n")
                with self.subTest(line=line[:20], target=target.strip()):
                    self.assertTrue(reduced_motion_doc_problems(copied))
                with self.subTest(line=line[:20], target=target.strip(), case="끝 공백"):
                    self.assertTrue(reduced_motion_doc_problems(self.replaced(target, f"{target}\n{line} \n")))
        # 주석·코드 블록 안 복사본도 숨김 판정을 거치지 않고 원문에서 세므로 중복으로 친다(#239 교차 검토).
        for line in RULE_LINES:
            for wrapped in (f"<!-- {line} -->\n", f"```text\n{line}\n```\n", f"> ```text\n> {line}\n> ```\n"):
                hidden = self.replaced(targets[0], f"{targets[0]}\n{wrapped}")
                with self.subTest(line=line[:20], hidden=wrapped[:4]):
                    self.assertTrue(reduced_motion_doc_problems(hidden))

    def test_copy_after_quoted_fence_fails(self):
        # 교차 검토 재현(#239): 문서 끝에 `> ```text`, `> Example`을 넣고 빈 줄 뒤 `>` 없이 원문을 복사한다.
        for line in (*RULE_LINES, TARGET_LINE):
            copied = f"{self.notes.rstrip()}\n\n> ```text\n> Example\n\n{line}\n"
            with self.subTest(line=line[:20]):
                self.assertTrue(reduced_motion_doc_problems(copied))

    def test_quoted_fence_closes_with_quote(self):
        # 인용이 빈 줄에서 끝나면 그 안의 코드 블록도 닫히므로, 뒤의 실제 규칙은 계속 보인다.
        example = "> ```text\n> <!-- 예문\n\n"
        modified = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{example}")
        self.assertEqual(reduced_motion_doc_problems(modified), [])

    def test_rule_only_in_indented_fence_inside_list_fails(self):
        # 교차 검토 재현(#239): `- Example`, 빈 줄, 네 칸 들여쓴 펜스 사이에 원문을 넣으면 목록 안 코드 예시로만 보인다.
        for rule in RULE_LINES:
            wrapped = f"- Example\n\n    ```text\n  {rule}\n    ```\n"
            with self.subTest(rule=rule[:20]):
                self.assertTrue(reduced_motion_doc_problems(self.replaced(f"{rule}\n", wrapped)))

    def test_indented_copy_still_counts_as_duplicate(self):
        # 교차 검토 재현(#239): #88 제목 아래 빈 줄 다음에 `-` 앞 공백을 넣어 복사해도 화면에는 같은 항목이 두 번 보인다.
        target = "## 채팅 화면과 가운데 축 (#88)\n"
        for line in (*RULE_LINES, TARGET_LINE):
            for indent in (" ", "  ", "   "):
                copied = self.replaced(target, f"{target}\n{indent}{line}\n")
                with self.subTest(line=line[:20], indent=len(indent)):
                    self.assertTrue(reduced_motion_doc_problems(copied))
        # 빈 줄 뒤 네 칸 들여쓰기는 코드 예시지만 같은 글이 화면에 보이므로 복사본으로 친다.
        for line in RULE_LINES:
            with self.subTest(line=line[:20], indent=4):
                self.assertTrue(reduced_motion_doc_problems(self.replaced(target, f"{target}\n    {line}\n")))

    def test_copy_with_other_list_marker_fails(self):
        # 교차 검토 재현(#239): 원문을 둔 채 #88 절에 글머리만 바꿔 복사해도 같은 항목이 두 번 보인다.
        target = "## 채팅 화면과 가운데 축 (#88)\n"
        for rule in RULE_LINES:
            for marker in ("* ", "+ ", "1. ", "2) ", "> - "):
                copied = self.replaced(target, f"{target}\n{marker}{rule[2:]}\n")
                with self.subTest(rule=rule[:20], marker=marker):
                    self.assertTrue(reduced_motion_doc_problems(copied))

    def test_rule_moved_under_setext_heading_fails(self):
        # 교차 검토 재현(#239): 규칙을 지우고 다음 `##` 직전에 `Example`과 밑줄을 달아 그 아래로 옮긴다.
        for rule in RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            for underline in ("-------", "=======", "-"):
                moved = removed.replace(
                    "\n## 시연 화면 검증 기록", f"\nExample\n{underline}\n\n{rule}\n\n## 시연 화면 검증 기록", 1
                )
                with self.subTest(rule=rule[:20], underline=underline):
                    self.assertNotEqual(moved, removed)
                    self.assertTrue(reduced_motion_doc_problems(moved))
        # 적용 대상 문장 바로 아래 밑줄을 달면 그 문단 전체가 제목이 되므로 절 본문에서 빠진다.
        with self.subTest(case="적용 대상 문단을 제목으로"):
            self.assertTrue(reduced_motion_doc_problems(self.replaced(f"{TARGET_LINE}\n", f"{TARGET_LINE}\n---\n")))

    def test_thematic_break_after_blank_line_keeps_section(self):
        # 빈 줄 뒤 `---`는 밑줄 제목이 아니라 구분선이라 절을 닫지 않는다.
        modified = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n---\n")
        self.assertEqual(reduced_motion_doc_problems(modified), [])

    def test_rule_only_in_code_block_inside_list_fails(self):
        # 교차 검토 재현(#239): 원문을 목록 항목 안 코드 예시로만 바꾸면 규칙이 아니라 예문으로 보인다.
        for rule in RULE_LINES:
            cases = {
                "목록 안 백틱": f"- ```text\n  {rule}\n  ```\n",
                "목록 안 물결": f"* ~~~\n  {rule}\n  ~~~\n",
                "번호 목록 안": f"1. ```\n   {rule}\n   ```\n",
                "인용 안": f"> ```\n> {rule}\n> ```\n",
            }
            for case, wrapped in cases.items():
                with self.subTest(rule=rule[:20], case=case):
                    self.assertTrue(reduced_motion_doc_problems(self.replaced(f"{rule}\n", wrapped)))

    def test_code_block_inside_list_closes_before_rules(self):
        # 목록 안 코드 예시가 제대로 닫히면 뒤의 실제 규칙은 계속 보인다.
        example = "- 예시:\n  ```text\n  <!-- 예문\n  ```\n\n"
        modified = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{example}")
        self.assertEqual(reduced_motion_doc_problems(modified), [])

    def test_rule_moved_under_indented_heading_fails(self):
        # 교차 검토 재현(#239): 규칙을 지우고 다음 `##` 직전에 공백으로 들여쓴 새 제목을 달아 그 아래로 옮긴다.
        for rule in RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            for heading in (" ### 예시", "  ### 예시", "   #### 예시"):
                moved = removed.replace(
                    "\n## 시연 화면 검증 기록", f"\n{heading}\n\n{rule}\n\n## 시연 화면 검증 기록", 1
                )
                with self.subTest(rule=rule[:20], heading=heading):
                    self.assertNotEqual(moved, removed)
                    self.assertTrue(reduced_motion_doc_problems(moved))

    def test_indented_section_heading_still_found(self):
        # 같은 이유로 하위 절 제목을 공백 세 칸 이하로 들여써도 화면에는 같은 제목이므로 맞는 문서로 본다.
        for indent in (" ", "   "):
            modified = self.replaced(f"{SECTION_HEADING}\n", f"{indent}{SECTION_HEADING}\n")
            with self.subTest(indent=len(indent)):
                self.assertEqual(reduced_motion_doc_problems(modified), [])

    def test_chat_view_section_links_to_rules(self):
        # 채팅 화면 전환 설명(#88)에서 #239 규칙 절로 가는 안내 줄이 보이는 글로 한 번 있어야 한다.
        def problems(notes):
            lines = visible_lines(notes)
            section = block_after(lines, CHAT_VIEW_HEADING, PARENT_BOUNDARY)
            return section is None or section.count(CHAT_VIEW_LINK_LINE) != 1

        self.assertFalse(problems(self.notes))
        cases = {
            "삭제": self.replaced(f"{CHAT_VIEW_LINK_LINE}\n", ""),
            "중복": self.replaced(f"{CHAT_VIEW_LINK_LINE}\n", f"{CHAT_VIEW_LINK_LINE}\n{CHAT_VIEW_LINK_LINE}\n"),
            "주석": self.replaced(f"{CHAT_VIEW_LINK_LINE}\n", f"<!-- {CHAT_VIEW_LINK_LINE} -->\n"),
            "코드 블록": self.replaced(f"{CHAT_VIEW_LINK_LINE}\n", f"```\n{CHAT_VIEW_LINK_LINE}\n```\n"),
        }
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertTrue(problems(modified))

    def test_heading_inside_code_block_does_not_close_section(self):
        # 코드 블록 안 `## ` 예문은 제목이 아니므로 절을 닫지 않는다.
        example = "```text\n## 예문 제목\n```\n"
        modified = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{example}")
        self.assertEqual(reduced_motion_doc_problems(modified), [])

    def test_comment_marker_inside_code_block_is_example(self):
        # 교차 검토 재현(#230): 예전에는 블록 안 `<!--`부터 문서 끝까지 숨어 맞는 문서도 실패했다.
        examples = {
            "백틱": "```html\n<!-- 여는 표식만 있는 예문\n```\n",
            "물결": "~~~html\n<!-- 여는 표식만 있는 예문\n~~~\n",
        }
        for fence, example in examples.items():
            cases = {
                "상위 절 앞": self.replaced(f"{PARENT_HEADING}\n", f"{example}\n{PARENT_HEADING}\n"),
                "하위 절 안": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{example}"),
            }
            for case, modified in cases.items():
                with self.subTest(fence=fence, case=case):
                    self.assertEqual(reduced_motion_doc_problems(modified), [])

    def test_fence_like_line_inside_comment_does_not_open_block(self):
        # 주석 안 펜스 모양 줄이 블록을 열면 주석이 끝난 뒤의 실제 규칙까지 숨는다.
        for fence in ("```", "~~~"):
            cases = {
                "펜스 줄만": f"<!--\n{fence}\n-->\n",
                "펜스 줄과 메모": f"<!-- 메모\n{fence}text\n예문\n-->\n",
            }
            for case, comment in cases.items():
                modified = self.replaced(f"{SECTION_HEADING}\n", f"{comment}\n{SECTION_HEADING}\n")
                with self.subTest(fence=fence, case=case):
                    self.assertEqual(reduced_motion_doc_problems(modified), [])

    def test_rule_still_hidden_around_code_block_example(self):
        # 블록 안 예문을 보이게 고쳐도 블록 밖 주석과 주석 안 펜스 뒤 규칙은 계속 숨는다.
        for rule in RULE_LINES:
            cases = {
                "예문 블록 뒤 한 줄 주석": f"```html\n<!--\n```\n<!-- {rule} -->\n",
                "예문 블록 뒤 닫히지 않은 주석": f"~~~\n<!--\n~~~\n<!--\n{rule}\n",
                "주석 안 펜스 뒤 규칙": f"<!--\n```\n{rule}\n-->\n",
                "주석 뒤 닫히지 않은 코드 블록": f"<!--\n~~~\n-->\n```\n{rule}\n",
            }
            for case, wrapped in cases.items():
                with self.subTest(rule=rule[:12], case=case):
                    self.assertTrue(reduced_motion_doc_problems(self.replaced(f"{rule}\n", wrapped)))


if __name__ == "__main__":
    unittest.main()

"""`## 접근성` 안 「동작 줄이기 설정 변경」 절(#221)이 합의한 규칙 줄을 지키는지 본다.

지키는 글: 기존 규칙 세 줄(#221), 빠른 실행 링을 넣은 적용 대상 문장(#227), 첫 화면↔채팅 전환 규칙 다섯 줄(#239).
#88 절에서 이 절로 가는 안내 줄(#239)도 따로 본다. 표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다.

접근을 바꾼 이유(#239 교차 검토): 예전 검사기는 마크다운이 화면에 그리는 모양을 줄 단위로 흉내 냈다.
주석·코드 블록(펜스)·목록·인용이 맞물리는 경우마다 화면과 판정이 어긋나 같은 종류의 빈틈이 되풀이됐다.
프로젝트와 표준 라이브러리에는 마크다운 해석기가 없으므로, 흉내 내기를 그만두고 애매한 모양 자체를 막는다.
비유하면 위조지폐를 하나하나 감별하는 대신, 정해진 규격의 종이만 받는 것이다.

1. 문서 전체: 줄은 마크다운처럼 `\\n`·`\\r`에서만 나누고, U+2028 같은 다른 구분 문자는 쓰지 않는다.
   HTML 주석은 줄 맨 앞 `<!--`로 시작해 `-->`로 끝나는 줄에서 닫는 모양(한 줄이든 여러 줄이든)만 쓴다.
   마크다운도 이 모양은 그 줄들만 숨기므로 판정이 어긋나지 않는다. 들여쓰거나 목록 안에서 연 주석, 글 중간의 주석,
   `-->` 뒤에 글이 남는 주석, 닫히지 않은 주석, 줄 맨 앞 HTML 태그는 막는다.
   코드 블록 펜스(```·~~~ 줄)는 줄 맨 앞에서만 열고 닫으며, 여는 줄의 꼬리표에 `·~를 넣지 않고, 끝까지 닫는다.
   그러면 「코드 블록·줄 전체 주석이 아닌 줄」이 곧 화면에 보이는 줄이 된다.
2. `## 접근성` 구역(다음 `#`·`##` 제목 앞까지): 빈 줄, 1번 모양의 주석과 코드 블록(예문), `###`~`######` 소제목,
   `- ` 목록 줄, 기호로 시작하지 않는 문단 줄만 둔다. 들여쓴 줄·인용·`*`·번호 목록·표·밑줄 제목·구분선·HTML 태그는 막는다.
   제목은 들여쓰기·인용 `>`·글머리를 뗀 뒤 찾는다. 마크다운은 공백 세 칸까지 들여쓴 제목도 제목으로 보며(#239),
   목록·인용 안 제목까지 세면 절이 짧아지는 쪽(실패 쪽)으로만 틀린다.
   목록 줄 바로 아래 문단 줄도 막는다(앞 항목에 이어 붙어 규칙 뜻이 바뀐다).
   하위 절은 다음 제목에서 끝나며, 규칙 줄은 그 안에 보이는 줄로 글자 그대로 한 번씩 있어야 한다.
3. 중복: 주석 줄을 뺀 원문(코드 블록 포함)을 정규화한 뒤 규칙 본문을 센다. 정규화는 링크 주소·제목 지우기
   (괄호 깊이를 세는 스캐너), 참조 이름 지우기, 문자 참조 풀기, 태그 지우기, 한글 음절만 남기기 순서다.
   한글만 비교하므로 영문·기호로 된 숨은 조각(주소, 태그, 강조 기호, 글머리, 인용 표시)은 하나씩 따지지 않아도 빠진다.
   글머리를 바꾸거나 링크를 걸거나 인용 여러 줄로 나누거나 태그로 쪼개거나 코드 블록에 넣은 복사본도 중복으로 친다.
   지우는 단계 없이 한글만 남긴 정규화로도 따로 세어 큰 쪽을 쓴다. `- ](…)`처럼 링크 모양이지만 보이는 글을
   지우기가 잘못 지워도 복사본을 놓치지 않는다(#239). 주석 안의 복사본은 보이지 않으므로 세지 않는다.

판정이 틀리면 늘 엄격한 쪽(실패)으로 틀리게 했다. 코드 블록 안의 `<!--`·`## `은 예문이라 막지 않는다(#230).
`discover -s api/tests`에서 모듈 경로가 달라지므로 도우미는 다른 테스트 모듈에서 가져오지 않는다.
빠른 실행 링·답변 모드 절의 `### 동작 줄이기`는 제목 줄 전체를 비교하므로 이 절로 잘못 잡지 않는다.
"""

import html
import re
import unittest
from pathlib import Path

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"

PARENT_HEADING = "## 접근성"
SECTION_HEADING = "### 동작 줄이기 설정 변경"

# 줄 종류. 코드 블록(펜스 줄 포함)과 줄 전체 주석은 화면에 보이는 글로 치지 않는다.
TEXT, FENCE, COMMENT = "text", "fence", "comment"

HEADING = re.compile(r"#{1,6}(?:[ \t]|$)")
# 제목을 찾을 때 떼어 낼 앞부분(들여쓰기·인용 `>`·글머리). 교차 검토 재현(#239): ` ## Example`처럼 공백 세 칸까지 들여쓴
# 제목도 마크다운은 제목으로 본다. 목록·인용 안 제목까지 경계로 세면 절이 짧아지는 쪽(실패 쪽)으로만 틀린다.
HEADING_PREFIX = re.compile(r"(?:[ \t]*(?:>|[-*+](?=[ \t])|\d{1,9}[.)](?=[ \t])))*[ \t]*")
PARENT_END = re.compile(r"#{1,2}(?:[ \t]|$)")
SUBHEADING = re.compile(r"#{3,6} \S.*")
# 줄 맨 앞 펜스. 꼬리표에 ` 나 ~ 가 있으면 마크다운이 펜스로 보지 않을 수 있어 막는다.
FENCE_OPEN = re.compile(r"(`{3,}|~{3,})[^`~]*")
# 들여쓰기·목록·인용 표시 뒤의 펜스. 목록 안 코드 블록인지 애매하므로 문서 어디서든 막는다.
FENCE_LIKE = re.compile(r"[ \t]*(?:(?:>|[-*+]|\d{1,9}[.)])[ \t]*)*(?:`{3,}|~{3,})")
# 줄 맨 앞 HTML 태그. `<details>`·`<script>`처럼 뒤 글을 접거나 숨길 수 있다.
HTML_LINE = re.compile(r"[ \t]*(?:(?:>|[-*+]|\d{1,9}[.)])[ \t]*)*<[A-Za-z/!?]")
# 구역 안에서 허용하는 목록 줄과 문단 줄.
LIST_ITEM = re.compile(r"- (?![ \t>#<|]|[-*+](?:[ \t]|$)|\d{1,9}[.)](?:[ \t]|$)|`{3}|~{3})\S")
PARAGRAPH = re.compile(r"(?![ \t>#<|=~*_+-]|\d{1,9}[.)](?:[ \t]|$)|`{3})\S")
INLINE_FORBIDDEN = re.compile(r"<[A-Za-z/!?]|\|")
# 마크다운의 줄 끝은 `\r\n`·`\r`·`\n`뿐이다. 다른 줄·문단 구분 문자는 판정이 어긋나므로 막는다.
# 보이지 않는 문자를 소스에 직접 넣지 않도록 코드값으로 만든다.
LINE_BREAK = re.compile(r"\r\n|\r|\n")
SEPARATORS = tuple(map(chr, (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029)))
OTHER_SEPARATOR = re.compile("[" + "".join(SEPARATORS) + "]")
ZERO_WIDTH_SPACE = chr(0x200B)
# 정규화에 쓰는 표현. 참조 이름 `][이름]`과 태그는 화면에 보이지 않는다. 링크 주소는 `strip_link_targets()`가 지운다.
REFERENCE_LABEL = re.compile(r"\]\[(?:\\.|[^\]\\\n])*\]")
INLINE_TAG = re.compile(r"<[^<>\n]*>")
# 한글 음절(가~힣). 보이지 않는 문자를 소스에 넣지 않도록 코드값으로 만든다.
HANGUL_FIRST, HANGUL_LAST = chr(0xAC00), chr(0xD7A3)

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

# 적용 대상 문장(#227). 대상 하나를 빼도 걸리도록 줄 전체를 비교한다.
TARGET_LINE = (
    "화면을 연 채로 운영체제의 동작 줄이기(`prefers-reduced-motion`)를 켜는 경우를 다룬다. "
    "기능 패널, 깊이 생각 반짝임, 전송 아이콘, 캠퍼스 배경, 답변 모드 선택 표시, 빠른 실행 링이 같은 규칙을 따른다. "
    "빠른 실행 링의 단계별 정리는 「빠른 실행 링 예약 규칙」 절의 `### 동작 줄이기`에 적는다."
)

# 채팅 화면 전환을 설명하는 #88 절의 안내 줄. 위 규칙 절과 이어 준다.
CHAT_VIEW_HEADING = "## 채팅 화면과 가운데 축 (#88)"
CHAT_VIEW_LINK_LINE = "전환 도중 설정을 켤 때 첫 화면↔채팅 전환을 끝내는 순서는 「접근성」의 `### 동작 줄이기 설정 변경`에 적는다."


def scan(notes):
    """문서 전체 규칙(1번)을 본다. `(줄 종류, 줄 끝 공백을 뗀 줄)` 목록과 문제 목록을 돌려준다."""
    items, problems = [], []
    fence = None
    comment_start = None
    # 교차 검토 재현(#239): `str.splitlines()`는 U+2028 같은 문자에서도 줄을 나누지만 마크다운은 `\n`·`\r`에서만 나눈다.
    for number, raw in enumerate(LINE_BREAK.split(notes), 1):
        if OTHER_SEPARATOR.search(raw):
            problems.append(f"{number}번째 줄: 마크다운이 줄 끝으로 보지 않는 구분 문자를 쓰지 않는다.")
        line = raw.rstrip(" \t")
        if comment_start is not None:
            # 여러 줄 주석 안은 펜스 모양 줄까지 모두 숨은 줄이다. `-->`가 든 줄에서 닫힌다.
            items.append((COMMENT, line))
            if "-->" in line:
                comment_start = None
                if not line.endswith("-->"):
                    problems.append(f"{number}번째 줄: 주석을 닫는 `-->` 뒤에 글을 두지 않는다.")
            continue
        if fence is not None:
            char, size = fence
            if re.fullmatch(rf"{re.escape(char)}{{{size},}}", line):
                fence = None
            elif re.fullmatch(rf"[ \t]+{re.escape(char)}{{{size},}}", line):
                problems.append(f"{number}번째 줄: 코드 블록을 닫는 펜스는 줄 맨 앞에 둔다.")
            items.append((FENCE, line))
            continue
        # 교차 검토 재현(#239): 줄 맨 앞 `<!--`로 시작해 `-->`로 끝나는 줄에서 닫히는 주석은 한 줄이든 여러 줄이든
        # 예전처럼 허용하고, 그 줄들만 숨은 줄로 친다. 마크다운도 이 모양은 그 줄들만 HTML 블록으로 숨긴다.
        if line.startswith("<!--"):
            items.append((COMMENT, line))
            if "-->" not in line[2:]:
                comment_start = number
            elif not line.endswith("-->"):
                problems.append(f"{number}번째 줄: 주석을 닫는 `-->` 뒤에 글을 두지 않는다.")
            continue
        if "<!--" in line or "-->" in line:
            problems.append(f"{number}번째 줄: HTML 주석은 줄 맨 앞 `<!--`로 시작하는 주석으로만 쓴다.")
        if HTML_LINE.match(line):
            problems.append(f"{number}번째 줄: 줄 맨 앞에 HTML 태그를 두지 않는다.")
        opened = FENCE_OPEN.fullmatch(line)
        if opened:
            fence = (opened.group(1)[0], len(opened.group(1)))
            items.append((FENCE, line))
            continue
        if FENCE_LIKE.match(line):
            problems.append(f"{number}번째 줄: 코드 블록 펜스는 줄 맨 앞에서만 연다.")
        items.append((TEXT, line))
    if fence is not None:
        problems.append("닫히지 않은 코드 블록이 있다.")
    if comment_start is not None:
        problems.append(f"{comment_start}번째 줄에서 연 주석이 닫히지 않았다.")
    return items, problems


def strip_link_targets(text):
    """`](주소 "제목")`의 주소·제목을 지우고 `]`만 남긴다.

    교차 검토 재현(#239): 정규식은 괄호를 정해진 겹까지만 짝지어 `a_(b(c))` 같은 주소를 놓쳤다.
    여기서는 앞에서부터 읽으며 괄호 깊이를 세고, 따옴표 제목과 `<…>` 주소, `\\` 탈출 문자는 통째로 건너뛴다.
    빈 줄을 만나거나 끝까지 괄호가 닫히지 않으면 링크가 아니므로 그대로 둔다.
    """
    out, index = [], 0
    while True:
        start = text.find("](", index)
        if start < 0:
            out.append(text[index:])
            return "".join(out)
        out.append(text[index : start + 1])
        cursor, depth = start + 2, 1
        if text.startswith("<", cursor):
            close = text.find(">", cursor)
            if close >= 0 and "\n" not in text[cursor:close]:
                cursor = close + 1
        while cursor < len(text) and depth:
            char = text[cursor]
            if text.startswith("\n\n", cursor):
                break
            if char == "\\":
                cursor += 2
                continue
            if char in "\"'":
                close = text.find(char, cursor + 1)
                if close >= 0 and "\n\n" not in text[cursor:close]:
                    cursor = close + 1
                    continue
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            cursor += 1
        if depth:
            out.append("(")
            index = start + 2
        else:
            index = cursor


def normalized(text):
    """화면에 같은 글로 보이는 변형을 한 모양으로 맞춘다(3번).

    교차 검토가 되풀이된 원인(#239): 보이지 않는 조각(링크 주소, 태그, 참조 이름, 강조 기호, 글머리)을 정규식으로
    하나씩 지우면 다루지 못한 모양마다 복사본을 놓쳤다. 그래서 한글 음절만 남겨 비교한다. 영문·숫자·기호로 된
    숨은 조각은 따로 따지지 않아도 빠진다. 한글이 들어갈 수 있는 숨은 조각(링크 주소·제목, 참조 이름, 태그 속성)만
    먼저 걷어 내고, 문자 참조는 풀어서 `&#49444;` 같은 한글 참조도 같은 글자로 센다.
    """
    text = INLINE_TAG.sub("", html.unescape(REFERENCE_LABEL.sub("]", strip_link_targets(text))))
    return "".join(char for char in text if HANGUL_FIRST <= char <= HANGUL_LAST)


def plain(text):
    """지우는 단계 없이 문자 참조만 풀고 한글 음절만 남긴다."""
    return "".join(char for char in html.unescape(text) if HANGUL_FIRST <= char <= HANGUL_LAST)


def body_of(line):
    return line[2:] if line.startswith("- ") else line


def heading_part(line):
    return line[HEADING_PREFIX.match(line).end() :]


def duplicate_problems(items, lines):
    """주석 줄은 화면에 보이지 않으므로 빼고, 나머지(코드 블록 포함) 원문에서 본문을 센다.

    교차 검토 재현(#239): `- ](설정을 …)`처럼 링크가 아닌데 링크 모양인 글을 지우면 보이는 복사본을 놓친다.
    그래서 지우는 정규화(`normalized`)와 지우지 않는 정규화(`plain`)로 각각 세고 큰 쪽을 쓴다.
    지우기는 복사본을 더 찾는 데만 쓰이고, 덜 찾게 만들지는 못한다.
    """
    text = "\n".join(line for kind, line in items if kind != COMMENT)
    flats = [(normalize, normalize(text)) for normalize in (normalized, plain)]
    return [
        f"문서 전체에 {line[:30]!r}… 글이 한 번만 있어야 한다."
        for line in lines
        if max(flat.count(normalize(body_of(line))) for normalize, flat in flats) > 1
    ]


def block_from(items, heading):
    """보이는 `heading` 줄 다음부터 다음 보이는 `#`·`##` 제목 앞까지. 제목이 한 번이 아니면 None."""
    starts = [index for index, (kind, line) in enumerate(items) if kind == TEXT and heading_part(line) == heading]
    if len(starts) != 1:
        return None
    start = starts[0]
    end = next(
        (
            index
            for index in range(start + 1, len(items))
            if items[index][0] == TEXT and PARENT_END.match(heading_part(items[index][1]))
        ),
        len(items),
    )
    return items[start + 1 : end]


def shape_problems(region):
    """`## 접근성` 구역의 줄 모양(2번)을 본다."""
    problems = []
    previous = ""
    for kind, line in region:
        # 교차 검토 재현(#239): 줄 맨 앞에서 짝을 맞춘 코드 블록(1번)은 애매하지 않으므로 예문으로 건너뛴다.
        if kind != TEXT or not line or LIST_ITEM.match(line):
            pass
        elif HEADING.match(line):
            if not SUBHEADING.fullmatch(line):
                problems.append(f"{PARENT_HEADING!r} 구역의 소제목 모양이 아니다: {line[:20]!r}")
        elif PARAGRAPH.match(line):
            if LIST_ITEM.match(previous):
                problems.append(f"목록 줄 바로 아래 문단 줄은 앞 항목에 붙는다: {line[:20]!r}")
        else:
            problems.append(f"{PARENT_HEADING!r} 구역에 허용하지 않는 줄 모양: {line[:20]!r}")
        if kind == TEXT and INLINE_FORBIDDEN.search(line):
            problems.append(f"{PARENT_HEADING!r} 구역에는 HTML 태그나 표 기호를 쓰지 않는다: {line[:20]!r}")
        # 주석과 코드 블록은 앞 목록을 닫는다. 그 뒤 문단 줄은 앞 항목에 붙지 않는다.
        previous = line if kind == TEXT else ""
    return problems


def reduced_motion_doc_problems(notes):
    """문서 규칙을 어기거나, 제목이 없거나 두 번이거나, 규칙 줄이 빠지거나 겹치거나 다른 절로 가면 문제를 돌려준다."""
    items, problems = scan(notes)
    region = block_from(items, PARENT_HEADING)
    if region is None:
        return problems + [f"{PARENT_HEADING!r} 제목이 문서에 한 번 있어야 한다."]
    if sum(1 for kind, line in items if kind == TEXT and heading_part(line) == SECTION_HEADING) != 1:
        return problems + [f"{SECTION_HEADING!r} 제목이 문서에 한 번 있어야 한다."]
    problems += shape_problems(region)
    starts = [index for index, (kind, line) in enumerate(region) if kind == TEXT and heading_part(line) == SECTION_HEADING]
    if not starts:
        return problems + [f"{SECTION_HEADING!r} 절이 {PARENT_HEADING!r} 안에 있어야 한다."]
    start = starts[0]
    end = next(
        (
            index
            for index in range(start + 1, len(region))
            if region[index][0] == TEXT and HEADING.match(heading_part(region[index][1]))
        ),
        len(region),
    )
    section = [line for kind, line in region[start + 1 : end] if kind == TEXT]
    problems += [f"{SECTION_HEADING!r}에 규칙 줄 {rule!r}이(가) 한 번 있어야 한다." for rule in RULE_LINES if section.count(rule) != 1]
    if section.count(TARGET_LINE) != 1:
        problems.append(f"{SECTION_HEADING!r}에 적용 대상 문장이 한 번 있어야 한다.")
    return problems + duplicate_problems(items, (*RULE_LINES, TARGET_LINE))


def chat_view_link_problems(notes):
    """#88 절에 안내 줄이 보이는 줄로 한 번 있고, 문서 전체에서도 한 번인지 본다."""
    items, problems = scan(notes)
    block = block_from(items, CHAT_VIEW_HEADING)
    if block is None:
        return problems + [f"{CHAT_VIEW_HEADING!r} 제목이 문서에 한 번 있어야 한다."]
    if [line for kind, line in block if kind == TEXT].count(CHAT_VIEW_LINK_LINE) != 1:
        problems.append(f"{CHAT_VIEW_HEADING!r}에 안내 줄이 한 번 있어야 한다.")
    return problems + duplicate_problems(items, (CHAT_VIEW_LINK_LINE,))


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

    def before_parent(self, text):
        return self.replaced(f"{PARENT_HEADING}\n", f"{text}\n{PARENT_HEADING}\n")

    def assert_all_fail(self, cases):
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertTrue(reduced_motion_doc_problems(modified))

    def assert_all_pass(self, cases):
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertEqual(reduced_motion_doc_problems(modified), [])

    # --- 맞는 문서 ---------------------------------------------------------------------------

    def test_section_follows_agreed_rules(self):
        self.assertEqual(reduced_motion_doc_problems(self.notes), [])

    def test_chat_view_section_links_to_rules(self):
        self.assertEqual(chat_view_link_problems(self.notes), [])

    def test_code_block_example_is_allowed(self):
        # 코드 블록 안의 `<!--`·`## ` 예문은 문서를 숨기지 않으므로 막지 않는다(#230).
        # 최신 교차 검토 재현: 하위 절 제목 아래 빈 줄 뒤 `text` 코드 블록에 `## 예문 제목`을 넣어도 실제 규칙을 확인한다.
        cases = {}
        for fence in ("```", "~~~"):
            example = f"{fence}html\n<!-- 여는 표식만 있는 예문\n## 예문 제목\n{fence}\n"
            cases[f"상위 절 앞 {fence}"] = self.before_parent(example)
            cases[f"문서 끝 {fence}"] = f"{self.notes.rstrip()}\n\n{example}"
            cases[f"하위 절 안 {fence}"] = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{example}")
        cases["하위 절 안 제목 예문"] = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n```text\n## 예문 제목\n```\n")
        cases["규칙 줄 바로 뒤 예문"] = self.replaced(f"{RULE_LINES[0]}\n", f"{RULE_LINES[0]}\n```text\n예문\n```\n")
        self.assert_all_pass(cases)

    def test_whole_line_comment_is_allowed(self):
        # 최신 교차 검토 재현: 규칙과 상관없는 줄 전체 주석은 그 줄만 숨기므로 예전처럼 통과해야 한다.
        self.assert_all_pass(
            {
                "상위 절 앞": self.before_parent("<!-- Example -->\n"),
                "상위 절 바로 앞 빈 줄 없이": self.replaced(f"{PARENT_HEADING}\n", f"<!-- Example -->\n{PARENT_HEADING}\n"),
                "하위 절 안": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n<!-- 메모 -->\n"),
                "규칙 줄 사이": self.replaced(f"{RULE_LINES[0]}\n", f"{RULE_LINES[0]}\n<!-- 메모 -->\n"),
                "문서 끝": f"{self.notes.rstrip()}\n\n<!-- 메모 -->\n",
                "펜스 모양 글이 든 주석": self.before_parent("<!-- ``` -->\n"),
                # 최신 교차 검토 재현: 예전 검사기처럼 여러 줄 주석도 건너뛴다.
                "상위 절 앞 여러 줄 주석": self.before_parent("<!--\nExample\n-->\n"),
                "여는 줄에 글이 든 여러 줄 주석": self.before_parent("<!-- 메모\nExample\n-->\n"),
                "펜스 줄이 든 여러 줄 주석": self.before_parent("<!--\n```\n## 예문 제목\n-->\n"),
                "하위 절 안 여러 줄 주석": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n<!--\n메모\n-->\n"),
                "규칙 줄 사이 여러 줄 주석": self.replaced(f"{RULE_LINES[0]}\n", f"{RULE_LINES[0]}\n<!--\n메모\n-->\n"),
            }
        )

    def test_copy_in_comment_is_not_duplicate(self):
        # 주석은 화면에 보이지 않으므로, 그 안의 복사본은 중복이 아니다. 주석 줄은 비교 전에 뺀다.
        targets = ("## 채팅 화면과 가운데 축 (#88)\n", "## 시연 화면 검증 기록 (2026-11-14)\n")
        cases = {}
        for target in targets:
            for line in (*RULE_LINES, TARGET_LINE):
                cases[f"한 줄 {target.strip()[:12]} {line[:12]}"] = self.replaced(target, f"{target}\n<!-- {line} -->\n")
                cases[f"여러 줄 {target.strip()[:12]} {line[:12]}"] = self.replaced(target, f"{target}\n<!--\n{line}\n-->\n")
        self.assert_all_pass(cases)

    # --- 규칙 줄 삭제·중복·뜻 바꿈 ----------------------------------------------------------

    def test_missing_or_duplicated_rule_fails(self):
        for rule in RULE_LINES:
            self.assert_all_fail(
                {
                    f"삭제 {rule[:12]}": self.replaced(f"{rule}\n", ""),
                    f"중복 {rule[:12]}": self.replaced(f"{rule}\n", f"{rule}\n{rule}\n"),
                    f"끝 공백 중복 {rule[:12]}": self.replaced(f"{rule}\n", f"{rule}\n{rule} \n"),
                }
            )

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
        self.assert_all_fail({old: self.replaced(old, new) for old, new in flips.items()})

    def test_continuation_under_rule_fails(self):
        # 목록 줄 바로 아래 문단 줄은 화면에서 앞 항목에 이어 붙어 규칙 뜻을 바꾼다.
        for rule in RULE_LINES:
            self.assert_all_fail({rule[:12]: self.replaced(f"{rule}\n", f"{rule}\n하지만 예외로 다시 재생한다.\n")})

    # --- 제목과 절 위치 -----------------------------------------------------------------------

    def test_missing_renamed_or_duplicated_heading_fails(self):
        self.assert_all_fail(
            {
                "하위 절 제목 삭제": self.replaced(f"{SECTION_HEADING}\n", ""),
                # 다른 절에 이미 있는 `### 동작 줄이기`로 줄여도 이 절로 치지 않는다.
                "다른 절 제목과 같은 이름": self.replaced(f"{SECTION_HEADING}\n", "### 동작 줄이기\n"),
                "하위 절 제목 중복": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{SECTION_HEADING}\n"),
                "하위 절 제목 들여씀": self.replaced(f"{SECTION_HEADING}\n", f" {SECTION_HEADING}\n"),
                "하위 절 제목 주석": self.replaced(f"{SECTION_HEADING}\n", f"<!-- {SECTION_HEADING} -->\n"),
                "상위 절 제목 삭제": self.replaced(f"{PARENT_HEADING}\n", "## 접근 방식\n"),
                "상위 절 제목 중복": self.replaced(f"{PARENT_HEADING}\n", f"{PARENT_HEADING}\n\n{PARENT_HEADING}\n"),
                # 들여쓰거나 인용 안에 둔 같은 제목도 화면에서는 제목이다.
                "다른 절에 들여쓴 상위 절 제목": self.replaced(
                    "## 시연 화면 검증 기록 (2026-11-14)\n", f"## 시연 화면 검증 기록 (2026-11-14)\n\n {PARENT_HEADING}\n"
                ),
                "다른 절에 인용 하위 절 제목": self.replaced(
                    "## 시연 화면 검증 기록 (2026-11-14)\n", f"## 시연 화면 검증 기록 (2026-11-14)\n\n> {SECTION_HEADING}\n"
                ),
                "절 통째 삭제": self.replaced(self.section_text(), ""),
            }
        )

    def test_section_moved_out_of_accessibility_fails(self):
        section = self.section_text()
        removed = self.replaced(section, "")
        self.assert_all_fail(
            {
                "다른 상위 절 끼움": self.replaced(f"{SECTION_HEADING}\n", f"## 다른 절\n\n{SECTION_HEADING}\n"),
                "문서 끝으로 이동": f"{removed.rstrip()}\n\n{section}",
                "빠른 실행 링 절로 이동": removed.replace(
                    "## 빠른 실행 링 예약 규칙 (#137)\n", f"## 빠른 실행 링 예약 규칙 (#137)\n\n{section}\n", 1
                ),
            }
        )

    def test_rule_moved_to_other_section_fails(self):
        # 다른 `##` 절, 같은 구역의 새 소제목·들여쓴 제목·밑줄 제목 아래로 옮긴다(이전 교차 검토 재현 포함).
        targets = (
            "## 시연 화면 검증 기록 (2026-11-14)\n",
            "## 빠른 실행 링 예약 규칙 (#137)\n",
            "## 답변 모드 선택 표시 시간 규칙\n",
            "## 채팅 화면과 가운데 축 (#88)\n",
        )
        tails = ("#### 별도 규칙", "### 덧붙임", " ### 예시", "   #### 예시", "Example\n-------", "Example\n=======", "Example\n-")
        for rule in (*RULE_LINES, TARGET_LINE):
            removed = self.replaced(f"{rule}\n", "")
            cases = {}
            for target in targets:
                self.assertEqual(removed.count(target), 1, target)
                cases[f"{target.strip()} {rule[:12]}"] = removed.replace(target, f"{target}\n{rule}\n", 1)
            for tail in tails:
                cases[f"{tail!r} {rule[:12]}"] = removed.replace(
                    "\n## 시연 화면 검증 기록", f"\n{tail}\n\n{rule}\n\n## 시연 화면 검증 기록", 1
                )
            self.assert_all_fail(cases)
        # 적용 대상 문장 바로 아래 밑줄을 달면 그 문단 전체가 제목이 된다.
        self.assert_all_fail({"적용 대상 문단을 제목으로": self.replaced(f"{TARGET_LINE}\n", f"{TARGET_LINE}\n---\n")})

    # --- 다른 곳에 남긴 복사본 ------------------------------------------------------------------

    def test_copy_elsewhere_fails(self):
        # 원문은 제자리에 두고 다른 절에 같은 글을 하나 더 남긴다. 화면에 같은 글이 두 번 보이는 변형을 모두 막는다.
        targets = ("## 채팅 화면과 가운데 축 (#88)\n", "## 시연 화면 검증 기록 (2026-11-14)\n")
        for line in (*RULE_LINES, TARGET_LINE):
            body = body_of(line)
            middle = body.index(" ")
            head, tail = body[:middle], body[middle:]
            variants = {
                "그대로": line,
                "끝 공백": f"{line} ",
                "한 칸 들여씀": f" {line}",
                "세 칸 들여씀": f"   {line}",
                "네 칸 들여씀": f"    {line}",
                "별표 글머리": f"* {body}",
                "더하기 글머리": f"+ {body}",
                "번호 글머리": f"1. {body}",
                "괄호 번호 글머리": f"2) {body}",
                "인용 목록": f"> - {body}",
                "굵게": f"- **{body}**",
                "줄 바꿈": f"- {head}\n {tail}",
                # 교차 검토 재현: 인용 목록을 두 줄로 나눠 둘째 줄 앞에도 `>`를 둔다.
                "인용 이어진 줄": f"> - {head}\n>  {tail}",
                "인용 이어진 줄 붙임": f"> - {head}\n>{tail.lstrip()}",
                # 교차 검토 재현: 복사본 중간에 빈 주석을 끼운다.
                "주석으로 쪼갬": f"- {head} <!-- -->{tail}",
                "태그로 쪼갬": f"- {head} <span></span>{tail}",
                "보이지 않는 문자": f"- {head} {ZERO_WIDTH_SPACE}{tail.lstrip()}",
                "문자 참조": f"- &#{ord(body[0])};{body[1:]}",
                # 최신 교차 검토 재현: 첫 단어에 링크를 건다. 주소 글자는 화면에 보이지 않는다.
                "링크": f"- [{head}](https://example.invalid/){tail}",
                "제목 든 링크": f'- [{head}](https://example.invalid/ "제목"){tail}',
                "괄호 든 링크": f"- [{head}](https://example.invalid/a_(b)){tail}",
                "참조 링크": f"- [{head}][참조]{tail}",
                # 최신 교차 검토 재현: 주소 안 괄호가 두 겹 이상이다.
                "두 겹 괄호 링크": f"- [{head}](https://example.invalid/a_(b(c))){tail}",
                "세 겹 괄호 링크": f"- [{head}](https://example.invalid/a_(b(c(d)))){tail}",
                "꺾쇠 주소 링크": f"- [{head}](<https://example.invalid/a(b>){tail}",
                "한글 주소 링크": f"- [{head}](https://example.invalid/설명){tail}",
                "괄호 든 따옴표 제목": f'- [{head}](https://example.invalid/ "가)나"){tail}',
                "괄호 제목": f"- [{head}](https://example.invalid/ (제목)){tail}",
                "여러 줄 제목": f'- [{head}](https://example.invalid/ "제목\n이어짐"){tail}',
                "탈출 문자 든 주소": f"- [{head}](https://example.invalid/a\\)b){tail}",
                # 최신 교차 검토 재현: 여는 대괄호 없이 `](…)` 모양 안에 보이는 글을 넣는다.
                "여는 대괄호 없는 링크 모양": f"- ]({body})",
                "꺾쇠로 감싼 글": f"- <{body}>",
                "대괄호 뒤 괄호 글": f"- 참고] ({body})",
                "코드 블록": f"```text\n{line}\n```",
                "인용 코드 블록": f"> ```text\n> {line}\n> ```",
                # 교차 검토 재현: 인용 안 펜스 뒤 빈 줄 다음에 `>` 없이 복사한다.
                "인용 펜스 뒤": f"> ```text\n> Example\n\n{line}",
            }
            cases = {}
            for target in targets:
                for name, variant in variants.items():
                    cases[f"{target.strip()[:12]} {name} {line[:12]}"] = self.replaced(target, f"{target}\n{variant}\n")
            self.assert_all_fail(cases)

    # --- 숨긴 규칙 ----------------------------------------------------------------------------

    def test_rules_only_hidden_fail(self):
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
            wrappers = {
                "줄 전체 주석": f"<!-- {rule} -->\n",
                "한 줄 코드 블록": f"```\n{rule}\n```\n",
                "블록 안 여는 펜스 모양 줄": f"```text\n```text\n{rule}\n```\n",
                "블록 안 들여쓴 펜스 줄": f"```text\n    ```\n{rule}\n```\n",
                "예문 블록 뒤 줄 전체 주석": f"```html\n<!--\n```\n<!-- {rule} -->\n",
                "주석 안 펜스 뒤": f"<!--\n```\n{rule}\n-->\n",
                "주석 뒤에 붙인 규칙": f"<!-- 메모 --> {rule}\n",
                "목록 안 코드 블록": f"- ```text\n  {rule}\n  ```\n",
                "번호 목록 안 코드 블록": f"1. ```\n   {rule}\n   ```\n",
                "인용 안 코드 블록": f"> ```\n> {rule}\n> ```\n",
                # 교차 검토 재현: 목록 아래 네 칸 들여쓴 펜스.
                "목록 아래 네 칸 펜스": f"- Example\n\n    ```text\n  {rule}\n    ```\n",
                # 교차 검토 재현: 한 칸 들여쓴 펜스가 목록 밖에서 새 코드 블록을 연다.
                "한 칸 들여쓴 펜스": f"- ```text\n  Example\n ```\n{rule}\n",
                "접는 HTML 블록": f"<details>\n\n{rule}\n\n</details>\n",
                "스크립트 블록": f"<script>\n{rule}\n</script>\n",
            }
            for name, wrapped in wrappers.items():
                cases[f"{name} {rule[:12]}"] = self.replaced(f"{rule}\n", wrapped)
        self.assert_all_fail(cases)

    # --- 구역과 문서 전체의 허용하지 않는 모양 ---------------------------------------------------

    def test_disallowed_shape_in_region_fails(self):
        # 화면과 판정이 어긋날 수 있는 모양은 이 구역에서 막는다. 줄 맨 앞에서 짝을 맞춘 코드 블록과 주석은 허용한다.
        snippets = {
            "글 중간 주석": "메모 <!-- 숨김 --> 글\n",
            "주석 뒤 글": "<!-- 숨김 --> 글\n",
            "여러 줄 주석 닫는 줄 뒤 글": "<!--\n숨김\n--> 글\n",
            "구분선": "---\n",
            "밑줄 제목": "Example\n-------\n",
            "들여쓴 제목": " ### 예시\n",
            "인용": "> 인용\n",
            "별표 목록": "* 별표 목록\n",
            "번호 목록": "1. 번호 목록\n",
            "표": "| 칸 |\n",
            "HTML 태그": "<details>\n",
            "글 속 HTML 태그": "메모 <span hidden>숨김</span>\n",
            "들여쓴 문단": "  들여쓴 문단\n",
            "탭 문단": "\t탭 문단\n",
            "띄어 쓰지 않은 제목 모양": "###붙여 쓴 제목\n",
        }
        self.assert_all_fail(
            {name: self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{snippet}") for name, snippet in snippets.items()}
        )

    def test_hidden_markup_anywhere_fails(self):
        # 구역 밖이라도 뒤 글 전체를 숨기거나 판정을 어긋나게 할 수 있는 모양은 문서 어디서든 막는다.
        self.assert_all_fail(
            {
                "상위 절 앞 닫히지 않은 주석": self.before_parent("<!-- 메모\n"),
                "문서 끝 닫히지 않은 여러 줄 주석": f"{self.notes.rstrip()}\n\n<!--\n메모\n",
                "상위 절 앞 주석 뒤 글": self.before_parent("<!-- 메모 --> 글\n"),
                "상위 절 앞 여러 줄 주석 닫는 줄 뒤 글": self.before_parent("<!--\n메모\n--> 글\n"),
                "상위 절 앞 들여쓴 주석": self.before_parent("  <!--\n메모\n-->\n"),
                "상위 절 앞 목록 안 주석": self.before_parent("- <!--\n메모\n-->\n"),
                "상위 절 앞 들여쓴 펜스": self.before_parent("  ```\n예문\n  ```\n"),
                "상위 절 앞 목록 안 펜스": self.before_parent("- ```text\n  Example\n ```\n"),
                "꼬리표에 백틱": self.before_parent("```a`b\n예문\n```\n"),
                "들여쓴 닫는 펜스": self.before_parent("```\n예문\n  ```\n```\n"),
                "문서 앞 HTML 블록": f"<details>\n\n{self.notes}",
                "문서 끝 닫히지 않은 코드 블록": f"{self.notes.rstrip()}\n\n```\n예문\n",
            }
        )

    def test_unicode_line_separator_fails(self):
        # 교차 검토 재현: `## 접근성` 앞에 `~~~text` U+2028 `~~~` 한 줄, 다음 `##` 제목 뒤에 `Example` U+2028 `~~~`와
        # `~~~`를 둔다. 마크다운은 접근성 절 전체를 코드 블록에 넣지만 예전 검사기는 U+2028을 줄 끝으로 읽었다.
        line_separator = chr(0x2028)
        heading = "## 시연 화면 검증 기록 (2026-11-14)\n"
        reproduced = self.replaced(f"{PARENT_HEADING}\n", f"~~~text{line_separator}~~~\n{PARENT_HEADING}\n").replace(
            heading, f"{heading}Example{line_separator}~~~\n~~~\n", 1
        )
        cases = {"재현": reproduced}
        for separator in SEPARATORS:
            cases[f"구분 문자 {ord(separator):04X}"] = self.replaced(
                f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n메모{separator}### 숨은 제목\n"
            )
            cases[f"구역 밖 구분 문자 {ord(separator):04X}"] = self.before_parent(f"메모{separator}예문\n")
        self.assert_all_fail(cases)

    def test_crlf_document_still_passes(self):
        # 윈도 줄 끝(`\r\n`)과 옛 맥 줄 끝(`\r`)은 마크다운도 줄 끝으로 본다.
        for newline in ("\r\n", "\r"):
            with self.subTest(newline=repr(newline)):
                self.assertEqual(reduced_motion_doc_problems(self.notes.replace("\n", newline)), [])

    # --- #88 안내 줄 ----------------------------------------------------------------------------

    def test_chat_view_link_missing_or_hidden_fails(self):
        link = CHAT_VIEW_LINK_LINE
        head, tail = link.split(" ", 1)
        cases = {
            "삭제": self.replaced(f"{link}\n", ""),
            "중복": self.replaced(f"{link}\n", f"{link}\n{link}\n"),
            "주석": self.replaced(f"{link}\n", f"<!-- {link} -->\n"),
            "코드 블록": self.replaced(f"{link}\n", f"```\n{link}\n```\n"),
            "다른 절에 복사": self.replaced(
                "## 시연 화면 검증 기록 (2026-11-14)\n", f"## 시연 화면 검증 기록 (2026-11-14)\n\n* {link}\n"
            ),
            "다른 절에 링크 건 복사": self.replaced(
                "## 시연 화면 검증 기록 (2026-11-14)\n",
                f"## 시연 화면 검증 기록 (2026-11-14)\n\n[{head}](https://example.invalid/) {tail}\n",
            ),
            "다른 절에 링크 모양 복사": self.replaced(
                "## 시연 화면 검증 기록 (2026-11-14)\n", f"## 시연 화면 검증 기록 (2026-11-14)\n\n- ]({link})\n"
            ),
        }
        # 최신 교차 검토 재현: 안내 줄 바로 위에 빈 줄로 구분한 ` ## Example`을 넣으면 안내가 새 절로 넘어간다.
        for heading in (" ## Example", "   ## Example", "> ## Example", "- ## Example", "# Example"):
            cases[f"안내 줄 위 {heading!r}"] = self.replaced(f"{link}\n", f"\n{heading}\n\n{link}\n")
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertTrue(chat_view_link_problems(modified))


if __name__ == "__main__":
    unittest.main()

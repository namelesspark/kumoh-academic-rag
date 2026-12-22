"""설계 문서가 첫 화면 정리(#260) 규칙을 적었고 옛 배치 문장을 지웠는지 확인한다.

저장소 소유자의 2026-12-05 피드백 1단계다. 로그인 맨 위 한 줄 머리글(학교 이름은 h1이 아님), 소개 배지의 노란 점 제거,
44px 테마 버튼과 메뉴 안에서만 보이는 테마 이름, 현재 값을 읽는 aria-label, 두 바닥의 전폭과 캐러셀 1072px 상한을 본다.
화면을 고치는 사람이 옛 문장(사진 위 오른쪽 위 알약, 480px 이하에서만 숨기는 테마 글자)을 보고 예전 배치로 되돌리지 않게 한다.

옛 규칙은 금지 낱말 목록으로 막지 않는다. 같은 뜻을 다른 낱말로 쓸 방법은 끝이 없어서, 교차 검토에서 세 번 연달아
「우상단」「480px를 넘지 않을 때」「480px를 초과하는 화면에서만」 같은 표현이 빠져나갔다. 대신 주제 문장 허용 목록을 쓴다.
출입 명단과 같다. 테마 버튼을 화면 폭과 함께 말하는 문장, 로그인 언어 버튼을 말하는 문장은 아래 명단에 글자 그대로 있어야 한다.
명단에 없는 주제 문장은 무슨 낱말을 썼든 실패다. 이런 문장을 새로 쓰면 명단도 함께 고친다.

표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다. 화면 코드는 읽지 않는다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_landing_stage1_doc
"""

import re
import unittest
from pathlib import Path

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"
CHAPTER_HEADING = "## 첫 화면 정리 — 로그인 머리글·테마 버튼·전폭 바닥 (#260)"

# 절(`###`)마다 문장 그대로 한 번씩 있어야 하는 규칙. 낱말만 찾으면 뜻을 뒤집거나 범위를 좁힌 문장도 통과한다.
RULES = {
    "### 로그인 머리글": (
        "로그인 화면 맨 위에 메인 `.masthead`와 같은 머리글 띠를 둔다.",
        "왼쪽은 학교 이름 자리로 메인 `.brand`와 같은 모양이고, 오른쪽은 언어·테마 버튼 묶음 `.login-lang`이다.",
        "로그인 머리글의 학교 이름은 제목 태그(`h1`)가 아니다.",
        # 제목 그림이 보이면 chat.css가 대체 제목 h1을 숨긴다(교차 검토 지적). 그림과 h1이 화면 제목을 나눠 맡는 조건까지 본다.
        "화면 제목은 소개의 제목 그림(`.title-lettering`)이다.",
        "제목 그림이 보이면 대체 제목 `h1`(`.title-fallback`)은 CSS가 숨긴다.",
        "제목 그림을 받지 못했거나 중국어 화면처럼 그림이 없는 언어에서는 대체 제목 `h1`이 화면 제목이다.",
        "로그인 머리글은 320px 화면에서도 한 줄이다(`flex-wrap: nowrap`).",
        # 채팅 화면에서 로그인을 열면 data-view="chat"이 남아 학교 이름과 바닥이 숨던 결함(교차 검토 지적)을 막는 규칙.
        "채팅 화면용 규칙(`body[data-view=\"chat\"]`)은 로그인 화면에 걸지 않는다.",
        "채팅 화면에서 로그인 화면으로 돌아와도 로그인 머리글의 학교 이름과 로그인 바닥은 그대로 보인다.",
        "`chat.js`의 메인 전용 선택자(`.brand` 클릭, `.masthead` 전환)는 `#main-screen` 안으로 좁혀 로그인 머리글을 먼저 잡지 않는다.",
    ),
    "### 소개 배지": (
        "소개 배지(`.intro-badge`) 옆 노란 점을 지웠다.",
        "`.intro-badge::before` 규칙은 없다.",
    ),
    "### 테마 버튼": (
        # 2026-12-20(저장소 소유자 요청): 원형에서 모서리 14px 정사각으로 바꿨다.
        "두 테마 버튼(`#login-theme-button`, `#theme-button`)은 평소 SVG 아이콘 하나만 보이는 44×44px 정사각 버튼이다.",
        "모서리는 머리글 띠의 다른 버튼과 같이 14px로 둥글다(저장소 소유자 요청, 2026-12-20: 전에는 원형이었다).",
        "시스템·라이트·다크 이름은 버튼을 눌러 연 메뉴 안에서만 보인다.",
        "화면 폭과 상관없이 버튼 안에는 이름 글자가 없다.",
        "버튼의 `aria-label`은 지금처럼 현재 값을 ko·en·zh로 읽는다.",
        "언어 버튼은 바꾸지 않았다.",
    ),
    "### 바닥 폭": (
        "두 바닥(`#login-site-footer`, `#main-site-footer`)은 화면 폭 전체를 채우고 가로 스크롤을 만들지 않는다.",
        "바닥 안의 캐러셀만 `max-width: 1072px`로 가운데에 둔다.",
        # 두 바닥은 같은 학교 색 띠다(저장소 소유자 2026-12-07 피드백: 바닥이 흰색 일색이면 안 된다). 예전에는 화면마다 바탕이 달랐다.
        # 2026-12-22: 바닥 띠도 머리글 띠와 같은 기울기다(저장소 소유자 요청).
        "두 바닥은 머리글 띠와 같은 불투명 남색 → 파랑 기울기를 깐다.",
        "내용이 짧아도 바닥 아래에 남색 띠가 남지 않는다.",
        "채팅 화면에서 바닥을 숨기는 기존 동작은 그대로다.",
    ),
}

# 다른 장에 남은 옛 위치를 새 배치로 고쳤는지 보는 문장. 문서 전체(줄을 합친 글)에서 본다.
UPDATED_ELSEWHERE = (
    "테마 버튼은 화면 폭과 상관없이 44px 정사각 아이콘 버튼이다(#260, 아래 「첫 화면 정리」).",
    "로그인 머리글 띠 오른쪽 `.login-lang` 첫 자리(`#login-lang-button`)에 버튼을 둔다.",
    # 메인 언어·테마 버튼은 2026-12-20부터 메인 머리글 안에 있다(저장소 소유자 요청, index.html의 `#main-display-settings`).
    # 그 전에는 질문 입력 폼 안에 있었다.
    "**메인 설정 버튼 자리** — 메인 화면의 언어·테마 버튼(`#lang-button`, `#theme-button`)은 메인 머리글 `.masthead-actions` 안 "
    "`#main-display-settings` 묶음(이름 「화면 설정」)에 있다(저장소 소유자 요청, 2026-12-20: 전에는 질문 입력 폼 안에 있었다).",
    "메인 머리글 띠 안 `#main-display-settings` 첫 자리(`#lang-button`)",
    # 새 대화(#reset)는 두 화면에서 같은 자리에 있다(2026-12-10). 960px 이하의 채팅 화면과 680px 이하의 모든 화면에서 chat.css가 숨긴다.
    "새 대화는 960px 이하의 채팅 화면과 680px 이하의 모든 화면에서 숨는다.",
    "680px 이하 첫 화면 상단은 로고·화면 설정·학생 이름·로그아웃을 한 줄로 놓고 이름은 말줄임한다(사용법은 2026-12-22부터 머리글 밖 구석).",
    "채팅 화면에서는 새 대화(`#reset`)를 숨기고 대화 목록·홈 버튼을 둔다(위 「메인 설정 버튼 자리」).",
    "두 바닥(`#login-site-footer`, `#main-site-footer`)은 화면 폭 전체를 채우고 화면 아래에 사진 틈이나 남색 띠를 남기지 않는다(#260, 위 「첫 화면 정리」).",
)

# 예전 배치 문장의 조각. 문서 어디에도 남으면 안 된다. 주제 문장 명단이 놓치는 문장(언어 버튼 낱말이 없는 위치 문장, 바닥 바탕)도 여기서 본다.
OLD_FRAGMENTS = (
    "로그인 화면 오른쪽 위",
    "오른쪽 위 알약",
    "오른쪽 위 언어 알약",
    "사진 위 알약(언어 버튼",
    "로그인 화면 사진 위 알약",
    "테마 버튼은 아이콘과 꺾쇠만 보이고 이름은 낭독기용으로 둔다",
    "390px에서 테마 버튼과 언어 버튼의 겹침",
    "`main.layout` 안의 `#main-site-footer`까지 판을 이어",
    "바닥은 판 위에 말풍선과 같은 반투명 면",
    "말풍선·카드·패널·바닥·상태 줄",
    # 제목 그림이 보이는 동안 h1은 숨는다. h1만 화면 제목이라는 옛 설명.
    "화면 제목은 소개의 `h1` 하나다",
    # 메인 언어 버튼이 머리글 버튼 묶음의 첫 자리라고 한 옛 설명. 지금은 머리글 안 화면 설정 묶음의 첫 자리다.
    "머리글 `.masthead-actions` 첫 자리(`#lang-button`)",
    "언어·테마 알약을 두면 로고 자리",
    "언어·테마·로그아웃 버튼이 한 줄에 서기 빠듯하다",
    "머리글과 로그인 화면의 언어 메뉴는 아래로 열린다",
    "언어 이름이 보이는 지구본 알약·로그인",
    # 2026-12-20에 머리글로 옮기기 전의 자리와 모양.
    "머리글이 아니라 질문 입력 폼(`#composer`) 안",
    "메인 질문 입력 폼 안 `#main-display-settings`",
    "질문 입력 폼 안 언어·테마 알약",
    "질문 입력 폼 안 언어·테마 버튼이 입력 안내 줄과 겹치지 않는지",
    "44px 원형 아이콘 버튼",
    "44×44px 원형 버튼",
    "새 대화는 960px 이하의 채팅 화면에서만 숨는다",
    # 새 대화(#reset)는 채팅 화면에서 숨는다(교차 검토 지적). 채팅 머리글에 새 대화가 함께 선다는 옛 설명.
    "로그인 상자·새 대화를 함께 두기 때문이다",
    "로그인(또는 학생 이름·로그아웃)·새 대화가 한 줄에 서기 빠듯하다",
    # 조건 없이 680px 이하 상단에 새 대화를 둔다는 옛 설명. 「첫 화면」 조건이 붙어야 한다(교차 검토 지적).
    "680px 이하 상단은 로고·학생 이름·로그아웃·새 대화",
    # 바닥 바탕이 화면마다 다르다는 옛 설명과 라이트 로고 받침(2026-12-07에 없앰).
    "로그인 바닥은 따로 정한 반투명 면",
    "그림에 남색 받침을 깔고",
    "로고 받침 모양",
)

# 주제 문장 판정. 테마 「조작부」를 말하면서 화면 폭·기기 조건을 붙인 문장, 그리고 로그인 언어 조작부를 말하는 문장이다.
# 「테마 색」「네 테마 상태」처럼 색 체계를 말하는 문장은 조작부가 아니라 대상이 아니다.
THEME_CONTROL = re.compile(r"테마\s*(?:버튼|이름|글자|알약|선택|토글|스위치|메뉴|전환)|언어·테마|theme-button")
WIDTH_CONDITION = re.compile(
    r"\d+\s*px|폭|좁은|넓은|@media|데스크톱|모바일|태블릿|desktop|mobile|화면에서만|화면에서는|화면일",
    re.IGNORECASE,
)
LANG_CONTROL = re.compile(r"언어\s*(?:버튼|알약|선택|메뉴)|언어·테마|lang-pill|login-lang|lang-button|지구본")
LOGIN_WORD = re.compile(r"로그인|login")

# 허용 명단. 위 판정에 걸리는 지금 문서의 문장 전부를 글자 그대로 적었다. 줄바꿈은 공백 하나로 합친 모양이다.
ALLOWED_TOPIC_SENTENCES = frozenset({
    # 「밝은 색과 다크 모드」 장
    "로그인 언어·테마 버튼은 사진 위가 아니라 로그인 머리글 띠 안에 있다(#260, 아래 「첫 화면 정리」).",
    "**로그인 설정 묶음** — 언어·테마 버튼을 담은 `.login-lang` 묶음은 로그인 머리글 띠 오른쪽에 있다(#260).",
    "테마 버튼은 화면 폭과 상관없이 44px 정사각 아이콘 버튼이다(#260, 아래 「첫 화면 정리」).",
    "로그인 머리글 띠 안의 언어·테마 버튼은 위 「로그인 설정 묶음」의 남색 면을 쓴다(#260).",
    "브라우저에서 아직 보지 못한 항목: 사진 네 장 위 실제 글자·제목 그림 가독성, "
    "음각·양각 그림자의 실제 깊이감, 320·390px 로그인 머리글이 학교 이름과 언어·테마 버튼을 한 줄에 담는지(통합 브랜치에서 확인), "
    "시스템 설정을 바꿀 때의 즉시 전환.",
    # 「첫 화면 정리」 장
    "왼쪽은 학교 이름 자리로 메인 `.brand`와 같은 모양이고, 오른쪽은 언어·테마 버튼 묶음 `.login-lang`이다.",
    "두 테마 버튼(`#login-theme-button`, `#theme-button`)은 평소 SVG 아이콘 하나만 보이는 44×44px 정사각 버튼이다.",
    "통합 뒤 320·390·1440px 라이트·다크에서 머리글 한 줄, 아이콘만 보이는 테마 버튼, "
    "바닥이 화면 양 끝에 닿는지와 바닥 아래 띠가 없는지를 확인해 PR에 적는다.",
    # 「캠퍼스 사진 배경」 장의 일시정지 버튼 자리
    "로그인 화면에서는 머리글 띠 안 언어·테마 버튼 바로 아래다(#260).",
    # 「화면 언어 설정」 장
    "메인 머리글 띠 안 `#main-display-settings` 첫 자리(`#lang-button`)와 로그인 머리글 띠 오른쪽 `.login-lang` 첫 자리"
    "(`#login-lang-button`)에 버튼을 둔다.",
    "로그인 머리글의 언어 메뉴는 버튼 위에 자리가 없어 아래로 열린다.",
    "로그인 머리글의 언어 버튼은 480px 이하 화면에서도 현재 언어 이름을 보인다.",
    "360·390px 첫 화면 머리글에 언어·테마 버튼과 로그인(또는 로그아웃)이 한 줄에 들어가는지, 구석의 사용법 버튼이 제목 글씨와 겹치지 않는지",
    "320·390px 로그인 머리글에서 학교 이름과 언어·테마 버튼이 한 줄에 서는지, 메뉴가 버튼 아래로 열리는지",
    # 「공용 선택 메뉴 Tab 닫기 규칙」 장
    "적용 대상: 답변 모드, 테마, 머리글 언어, 로그인 언어 메뉴가 모두 이 규칙을 따른다.",
    # 「모서리와 사선」 장. 머리글의 언어·테마 메뉴는 둥근 값을 그대로 둔다(px는 화면 폭이 아니라 모서리 값이다).
    "머리글: 버튼(`.band-button`, 14px), 머리글 버튼의 이름표(8px), 시연 계정 안내(8px), 언어·테마 버튼이 연 메뉴(판 14px, 항목 10px).",
    "로그인 화면과 메인 화면 머리글의 요소 59개씩, 그리고 언어·테마 메뉴의 계산된 모서리 값이 바꾸기 전과 같았다.",
})


def visible_text(text):
    """HTML 주석(`<!-- … -->`)을 걷어 낸 글. 닫히지 않은 주석은 문서 끝까지 숨은 것으로 본다."""
    return re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.DOTALL)


def joined(text):
    """여러 줄로 이어진 항목의 줄바꿈과 들여쓰기를 공백 하나로 합친다."""
    return re.sub(r"[ \t]*\n[ \t]*", " ", text)


def chapter(text):
    """장 제목 줄부터 다음 `##` 제목 앞(없으면 끝)까지. 제목은 줄 맨 앞에 정확히 한 번 있어야 한다."""
    starts = [m.start() for m in re.finditer(r"^" + re.escape(CHAPTER_HEADING) + r"[ \t]*$", text, re.MULTILINE)]
    if len(starts) != 1:
        raise ValueError(f"{CHAPTER_HEADING!r} 제목이 한 번 있어야 하는데 {len(starts)}번 있다.")
    body = starts[0] + len(CHAPTER_HEADING)
    following = re.search(r"^## ", text[body:], re.MULTILINE)
    end = len(text) if following is None else body + following.start()
    return text[starts[0]:end]


def subsections(chapter_text):
    """장 안의 `###` 절 제목 → 절 본문(제목 줄 제외). `####` 아래 글은 그 절에 넣지 않는다."""
    parts = {}
    for match in re.finditer(r"^(### [^\n]+?)[ \t]*\n(.*?)(?=^#{2,4} |\Z)", chapter_text, re.MULTILINE | re.DOTALL):
        if match.group(1) in parts:
            raise ValueError(f"{match.group(1)!r} 절이 두 번 있다.")
        parts[match.group(1)] = match.group(2)
    return parts


ITEM_START = re.compile(r"(?:[-*]|\d+\.)\s+")


def blocks(text):
    """문단 단위로 묶은 글. 빈 줄·제목·표 줄·코드 울타리에서 끊고, 목록 항목은 새 묶음으로 시작한다.

    제목 줄은 규칙 문장이 아니라 버린다. 표 줄과 코드 울타리 안의 줄은 한 줄씩 따로 둔다.
    예전에는 목록 표시로만 나눠 표·제목·다음 문단이 앞 항목 문장에 붙었다.
    """
    found, current, fenced = [], [], False

    def flush():
        if current:
            found.append(" ".join(current))
            current.clear()

    for raw in text.split("\n"):
        line = raw.strip()
        if line.startswith("```"):
            flush()
            fenced = not fenced
        elif fenced or line.startswith("|"):
            flush()
            if line:
                found.append(line)
        elif not line or re.match(r"#{1,6}\s", line):
            flush()
        elif ITEM_START.match(line):
            flush()
            current.append(ITEM_START.sub("", line, count=1))
        else:
            current.append(line)
    flush()
    return found


def sentences(text):
    """문단을 마침표 뒤 공백에서 나눈 문장들. 목록 표시는 뗀다."""
    return [part for block in blocks(text) for part in re.split(r"(?<=[.?!])\s+", block.strip()) if part]


def missing_rules(text):
    """규칙 문장 가운데 제 절 안에 문장 그대로 한 번씩 있지 않은 것들."""
    parts = subsections(chapter(text))
    missing = []
    for heading, rule_sentences in RULES.items():
        found = sentences(parts.get(heading, ""))
        missing.extend(s for s in rule_sentences if found.count(s) != 1)
    return missing


def is_topic(sentence):
    """테마 조작부를 화면 폭과 함께 말하거나, 로그인 언어 조작부를 말하는 문장인가."""
    theme = THEME_CONTROL.search(sentence) and WIDTH_CONDITION.search(sentence)
    lang = LANG_CONTROL.search(sentence) and LOGIN_WORD.search(sentence)
    return bool(theme or lang)


def unlisted_topic_sentences(text):
    """허용 명단에 없는 주제 문장들. 낱말을 어떻게 바꿨든 명단에 글자 그대로 없으면 걸린다."""
    return [s for s in sentences(text) if is_topic(s) and s not in ALLOWED_TOPIC_SENTENCES]


def leftover_old_sentences(text):
    """문서 전체에 남은 옛 배치. 옛 문장 조각과 명단 밖 주제 문장을 합친다."""
    whole = joined(text)
    return [fragment for fragment in OLD_FRAGMENTS if fragment in whole] + unlisted_topic_sentences(text)


class HelperTest(unittest.TestCase):
    """도우미 동작을 가상 문서로 확인한다."""

    def test_chapter_stops_at_next_chapter(self):
        doc = f"## 위\n- 가\n{CHAPTER_HEADING}\n### 절\n- 나\n## 다음 장\n- 다\n"
        self.assertEqual(chapter(doc), f"{CHAPTER_HEADING}\n### 절\n- 나\n")

    def test_missing_or_duplicate_chapter_fails(self):
        with self.assertRaises(ValueError):
            chapter("## 다른 장\n- 가\n")
        with self.assertRaises(ValueError):
            chapter(f"{CHAPTER_HEADING}\n{CHAPTER_HEADING}\n")

    def test_subsection_stops_at_lower_heading(self):
        parts = subsections("### 가\n- 하나.\n#### 아래\n- 둘.\n### 나\n- 셋.\n")
        self.assertEqual(sentences(parts["### 가"]), ["하나."])
        self.assertEqual(sentences(parts["### 나"]), ["셋."])

    def test_sentences_split_items_and_wrapped_lines(self):
        self.assertEqual(sentences("- 가 나.\n  다 라. 마.\n- 바."), ["가 나.", "다 라.", "마.", "바."])

    def test_headings_tables_and_blank_lines_end_a_sentence(self):
        doc = "- 가 나\n\n| 표 | 칸 |\n## 제목\n다 라.\n  - 안쪽 항목.\n```\n코드 줄\n```\n"
        self.assertEqual(sentences(doc), ["가 나", "| 표 | 칸 |", "다 라.", "안쪽 항목.", "코드 줄"])

    def test_hidden_rule_is_not_counted(self):
        self.assertEqual(visible_text("앞 <!-- 숨김 -->뒤"), "앞 뒤")
        self.assertEqual(visible_text("앞 <!-- 닫지 않은 주석\n규칙."), "앞 ")

    def test_topic_judgement(self):
        self.assertTrue(is_topic("480px 초과에서만 테마 버튼에 이름을 보인다."))
        self.assertTrue(is_topic("로그인 화면에는 언어 선택 알약을 둔다."))
        # 색 체계로서의 테마, 로그인과 상관없는 언어 버튼, 답변 모드 버튼의 폭 규칙은 대상이 아니다.
        self.assertFalse(is_topic("로그인 카드는 테마 색의 유리이고 흐림은 최대 1.5px이다."))
        self.assertFalse(is_topic("언어 버튼은 현재 언어 이름(#116)을 남기고 지구본만 뺀다."))
        self.assertFalse(is_topic("480px 이하에서는 버튼 글자(`.mode-pill-label`)를 숨기고 아이콘과 꺾쇠만 남긴다."))


class LandingStage1DocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = visible_text(UI_NOTES.read_text(encoding="utf-8"))

    def test_each_rule_sentence_is_in_its_section_once(self):
        self.assertEqual(missing_rules(self.text), [])

    def test_other_chapters_point_to_new_layout(self):
        whole = joined(self.text)
        for sentence in UPDATED_ELSEWHERE:
            with self.subTest(sentence=sentence[:24]):
                self.assertEqual(whole.count(sentence), 1)

    def test_old_layout_is_gone(self):
        self.assertEqual(leftover_old_sentences(self.text), [])

    def test_every_allowed_sentence_is_a_topic_sentence_in_the_doc(self):
        # 명단을 잘못 옮겨 적었거나, 문서에서 지운 문장이 명단에 남았는지 본다.
        found = set(sentences(self.text))
        for sentence in sorted(ALLOWED_TOPIC_SENTENCES):
            with self.subTest(sentence=sentence[:24]):
                self.assertTrue(is_topic(sentence))
                self.assertIn(sentence, found)

    def test_removing_or_moving_a_rule_fails(self):
        # 실제 문서를 메모리에서만 바꿔, 규칙 문장 하나를 지우거나 고치거나 다른 절로 옮기면 잡히는지 본다.
        badge = RULES["### 소개 배지"][1]
        cases = {
            "캐러셀 상한 문장 지움": self.text.replace(RULES["### 바닥 폭"][1], "", 1),
            "h1 아님 문장 지움": self.text.replace(RULES["### 로그인 머리글"][2], "", 1),
            "메뉴 안 이름을 좁은 화면으로 좁힘": self.text.replace(
                RULES["### 테마 버튼"][1], "480px 이하에서만 " + RULES["### 테마 버튼"][1], 1),
            "44px를 40px로 바꿈": self.text.replace("44×44px 정사각 버튼", "40×40px 정사각 버튼", 1),
            "배지 문장을 바닥 절로 옮김": self.text.replace(badge, "", 1).replace(
                "### 바닥 폭\n", f"### 바닥 폭\n\n- {badge}\n", 1),
        }
        for name, edited in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(edited, self.text)
                self.assertNotEqual(missing_rules(edited), [])

    def test_old_fragment_put_back_fails(self):
        # 줄이 나뉘어 들어와도 잡는다.
        edited = self.text + "\n- 테마 버튼은 아이콘과 꺾쇠만 보이고\n  이름은 낭독기용으로 둔다.\n- 로그인 화면 오른쪽 위에 알약을 둔다.\n"
        found = leftover_old_sentences(edited)
        self.assertIn("테마 버튼은 아이콘과 꺾쇠만 보이고 이름은 낭독기용으로 둔다", found)
        self.assertIn("로그인 화면 오른쪽 위", found)

    def test_all_review_reproductions_fail(self):
        # 교차 검토 세 차례의 재현 문장. 문서 끝에 붙이든 테마 버튼 절에 넣든 모두 명단 밖 주제 문장으로 걸려야 한다.
        reproductions = (
            # 1차
            "480px 이하에서만 테마 버튼의 이름 글자를 숨긴다.",
            # 2차
            "로그인 소개 사진의 우상단에 언어 선택 알약을 둔다.",
            "테마 버튼 이름은 화면 폭이 480px를 넘지 않을 때만 숨긴다.",
            # 3차: 숨김 대신 표시로, 「머리글」을 넣어서
            "480px를 초과하는 화면에서만 테마 버튼에 이름을 표시한다.",
            "로그인 머리글 대신 소개 사진의 우상단에 언어 선택 알약을 둔다.",
            # 같은 뜻의 다른 표현
            "좁은 화면에서는 테마 이름을 감춘다.",
            "테마 버튼 글자는 680px 미만에서 가린다.",
            "언어 버튼은 로그인 화면 오른쪽 상단, 소개 문구 위에 띄운다.",
            "테마 이름은 데스크톱에서만 보인다.",
            "로그인 머리글에는 언어 버튼을 두지 않는다.",
        )
        for sentence in reproductions:
            for where in ("문서 끝", "테마 버튼 절"):
                with self.subTest(sentence=sentence, where=where):
                    if where == "문서 끝":
                        edited = f"{self.text.rstrip()}\n\n- {sentence}\n"
                    else:
                        edited = self.text.replace("### 테마 버튼\n", f"### 테마 버튼\n\n- {sentence}\n", 1)
                    self.assertNotEqual(edited, self.text)
                    self.assertIn(sentence, leftover_old_sentences(edited))

    def test_changing_an_allowed_sentence_fails(self):
        # 명단에 있는 문장 끝에 조건을 덧붙이면 글자가 달라져 걸린다.
        allowed = "테마 버튼은 화면 폭과 상관없이 44px 정사각 아이콘 버튼이다(#260, 아래 「첫 화면 정리」)."
        changed = allowed.replace("버튼이다(", "버튼이고 480px 초과에서는 이름을 보인다(", 1)
        edited = self.text.replace(allowed, changed, 1)
        self.assertNotEqual(edited, self.text)
        self.assertIn(changed, leftover_old_sentences(edited))


if __name__ == "__main__":
    unittest.main()

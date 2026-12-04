"""설계 문서가 첫 화면 정리(#260) 규칙을 적었고 옛 배치 문장을 지웠는지 확인한다.

저장소 소유자의 2026-12-05 피드백 1단계다. 로그인 맨 위 한 줄 머리글(학교 이름은 h1이 아님), 소개 배지의 노란 점 제거,
44px 원형 테마 버튼과 메뉴 안에서만 보이는 테마 이름, 현재 값을 읽는 aria-label, 두 바닥의 전폭과 캐러셀 1072px 상한을 본다.
화면을 고치는 사람이 옛 문장(사진 위 오른쪽 위 알약, 480px 이하에서만 숨기는 테마 글자)을 보고 예전 배치로 되돌리지 않게 한다.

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
        "화면 제목은 소개의 `h1` 하나다.",
        "로그인 머리글은 320px 화면에서도 한 줄이다(`flex-wrap: nowrap`).",
        "`chat.js`의 메인 전용 선택자(`.brand` 클릭, `.masthead` 전환)는 `#main-screen` 안으로 좁혀 로그인 머리글을 먼저 잡지 않는다.",
    ),
    "### 소개 배지": (
        "소개 배지(`.intro-badge`) 옆 노란 점을 지웠다.",
        "`.intro-badge::before` 규칙은 없다.",
    ),
    "### 테마 버튼": (
        "두 테마 버튼(`#login-theme-button`, `#theme-button`)은 평소 SVG 아이콘 하나만 보이는 44×44px 원형 버튼이다.",
        "시스템·라이트·다크 이름은 버튼을 눌러 연 메뉴 안에서만 보인다.",
        "화면 폭과 상관없이 버튼 안에는 이름 글자가 없다.",
        "버튼의 `aria-label`은 지금처럼 현재 값을 ko·en·zh로 읽는다.",
        "언어 버튼은 바꾸지 않았다.",
    ),
    "### 바닥 폭": (
        "두 바닥(`#login-site-footer`, `#main-site-footer`)은 화면 폭 전체를 채우고 가로 스크롤을 만들지 않는다.",
        "바닥 안의 캐러셀만 `max-width: 1072px`로 가운데에 둔다.",
        "메인 바닥은 불투명 면을 깔고, 로그인 바닥은 따로 정한 반투명 면을 쓴다.",
        "내용이 짧아도 바닥 아래에 남색 띠가 남지 않는다.",
        "채팅 화면에서 바닥을 숨기는 기존 동작은 그대로다.",
    ),
}

# 다른 장에 남은 옛 위치를 새 배치로 고쳤는지 보는 문장. 문서 전체(줄을 합친 글)에서 본다.
UPDATED_ELSEWHERE = (
    "테마 버튼은 화면 폭과 상관없이 44px 원형 아이콘 버튼이다(#260, 아래 「첫 화면 정리」).",
    "로그인 머리글 띠 오른쪽 `.login-lang` 첫 자리(`#login-lang-button`)에 알약 버튼을 둔다.",
    "두 바닥(`#login-site-footer`, `#main-site-footer`)은 화면 폭 전체를 채우고 화면 아래에 사진 틈이나 남색 띠를 남기지 않는다(#260, 위 「첫 화면 정리」).",
)

# 예전 배치 문장. 문서 어디에도 남으면 안 된다.
OLD_SENTENCES = (
    "로그인 화면 오른쪽 위",
    "오른쪽 위 알약",
    "오른쪽 위 언어 알약",
    "사진 위 알약(언어 버튼",
    "로그인 화면 사진 위 알약",
    "테마 버튼은 아이콘과 꺾쇠만 보이고 이름은 낭독기용으로 둔다",
    "390px에서 테마 버튼과 언어 버튼의 겹침",
    "`main.layout` 안의 `#main-site-footer`까지 판을 이어",
    # 바닥 바탕은 메인 불투명·로그인 반투명으로 나뉜다(교차 검토 지적). 두 바닥이 말풍선 면을 함께 쓴다는 옛 설명.
    "바닥은 판 위에 말풍선과 같은 반투명 면",
    "말풍선·카드·패널·바닥·상태 줄",
)

# 옛 규칙 두 가지는 고정 문구만으로는 못 잡는다(교차 검토 지적: 낱말을 바꿔 넣으면 통과했다). 그래서 문장 단위로 본다.
# 1) 테마 이름을 화면 폭에 따라 숨긴다: 한 문장에 「테마」, 폭을 가리키는 말, 가리는 동사가 함께 있다.
#    폭은 숫자 px 전부를 본다. 「480px를 넘지 않을 때」처럼 이하·미만을 쓰지 않아도 잡기 위해서다.
THEME_WORD = re.compile(r"테마")
WIDTH_LIMIT = re.compile(r"\d+\s*px|좁은\s*화면|화면\s*폭|max-width|min-width|@media")
# 「가리키다」를 잡지 않게 「가리」 대신 「가린」·「가려」만 본다. 「빼면」은 480px 머리글 문장의 공간 계산에 쓰여 넣지 않는다.
HIDE_VERB = re.compile(r"숨|감추|감춘|감췄|감출|감춰|가린|가려|보이지\s*않|안\s*보이|display:\s*none")
# 2) 로그인 언어 버튼을 머리글 밖(사진·소개 영역·오른쪽 위)에 둔다: 한 문장에 언어 버튼과 그 자리가 있고 「머리글」이 없다.
LANG_WORD = re.compile(r"언어|lang", re.IGNORECASE)
OUTSIDE_PLACE = re.compile(
    r"오른쪽\s*위|오른쪽\s*상단|우상단|우측\s*상단|위\s*오른쪽|사진\s*위|사진의|소개\s*(?:영역|사진)|top-right",
    re.IGNORECASE,
)
HEADER_WORD = re.compile(r"머리글|masthead")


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


def sentences(section):
    """목록 항목과 마침표 뒤 공백으로 나눈 문장들. 목록 표시 `- `는 뗀다."""
    found = []
    for item in re.split(r"^- ", section, flags=re.MULTILINE):
        for part in re.split(r"(?<=\.)\s+", joined(item).strip()):
            if part:
                found.append(part)
    return found


def missing_rules(text):
    """규칙 문장 가운데 제 절 안에 문장 그대로 한 번씩 있지 않은 것들."""
    parts = subsections(chapter(text))
    missing = []
    for heading, rule_sentences in RULES.items():
        found = sentences(parts.get(heading, ""))
        missing.extend(s for s in rule_sentences if found.count(s) != 1)
    return missing


def width_limited_theme_hiding(text):
    """테마 글자를 화면 폭에 따라 숨긴다고 읽히는 문장들. 문서 전체를 문장으로 나눠 본다."""
    return [
        s for s in sentences(text)
        if THEME_WORD.search(s) and WIDTH_LIMIT.search(s) and HIDE_VERB.search(s)
    ]


def language_outside_header(text):
    """로그인 언어 버튼을 머리글 밖(사진 위·오른쪽 위 등)에 둔다고 읽히는 문장들."""
    return [
        s for s in sentences(text)
        if LANG_WORD.search(s) and OUTSIDE_PLACE.search(s) and not HEADER_WORD.search(s)
    ]


def leftover_old_sentences(text):
    """문서 전체에 남은 옛 배치 문장. 고정 문구와 문장 단위 판정 두 가지를 합친다."""
    whole = joined(text)
    fixed = [sentence for sentence in OLD_SENTENCES if sentence in whole]
    return fixed + width_limited_theme_hiding(text) + language_outside_header(text)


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

    def test_hidden_rule_is_not_counted(self):
        self.assertEqual(visible_text("앞 <!-- 숨김 -->뒤"), "앞 뒤")
        self.assertEqual(visible_text("앞 <!-- 닫지 않은 주석\n규칙."), "앞 ")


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

    def test_old_sentences_are_gone(self):
        self.assertEqual(leftover_old_sentences(self.text), [])

    def test_removing_or_moving_a_rule_fails(self):
        # 실제 문서를 메모리에서만 바꿔, 규칙 문장 하나를 지우거나 고치거나 다른 절로 옮기면 잡히는지 본다.
        badge = RULES["### 소개 배지"][1]
        cases = {
            "캐러셀 상한 문장 지움": self.text.replace(RULES["### 바닥 폭"][1], "", 1),
            "h1 아님 문장 지움": self.text.replace(RULES["### 로그인 머리글"][2], "", 1),
            "메뉴 안 이름을 좁은 화면으로 좁힘": self.text.replace(
                RULES["### 테마 버튼"][1], "480px 이하에서만 " + RULES["### 테마 버튼"][1], 1),
            "44px를 40px로 바꿈": self.text.replace("44×44px 원형 버튼", "40×40px 원형 버튼", 1),
            "배지 문장을 바닥 절로 옮김": self.text.replace(badge, "", 1).replace(
                "### 바닥 폭\n", f"### 바닥 폭\n\n- {badge}\n", 1),
        }
        for name, edited in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(edited, self.text)
                self.assertNotEqual(missing_rules(edited), [])

    def test_old_sentence_put_back_fails(self):
        # 줄이 나뉘어 들어와도 잡는다.
        edited = self.text + "\n- 테마 버튼은 아이콘과 꺾쇠만 보이고\n  이름은 낭독기용으로 둔다.\n- 로그인 화면 오른쪽 위에 알약을 둔다.\n"
        # 첫 문장은 고정 문구와 폭 조건 패턴에 함께 걸릴 수 있어 개수 대신 잡힌 문구를 본다.
        found = leftover_old_sentences(edited)
        self.assertIn("테마 버튼은 아이콘과 꺾쇠만 보이고 이름은 낭독기용으로 둔다", found)
        self.assertIn("로그인 화면 오른쪽 위", found)

    def test_reworded_width_limited_theme_hiding_fails(self):
        # 교차 검토 재현: 고정 문구에 없는 낱말로 옛 규칙을 다시 넣으면 필수·옛 문장 검사 모두 통과했다.
        reworded = (
            "480px 이하에서만 테마 버튼의 이름 글자를 숨긴다.",
            "좁은 화면에서는 테마 이름을 감춘다.",
            "테마 버튼 글자는 680px 미만에서 가린다.",
        )
        for sentence in reworded:
            with self.subTest(sentence=sentence):
                edited = self.text.replace("### 테마 버튼\n", f"### 테마 버튼\n\n- {sentence}\n", 1)
                self.assertNotEqual(edited, self.text)
                self.assertIn(sentence, leftover_old_sentences(edited))

    def test_reviewer_paraphrases_appended_at_end_fail(self):
        # 교차 검토 재현: 문서 끝에 목록 항목으로 붙이면 두 검사 모두 빈 목록을 돌려줬다.
        paraphrases = (
            "로그인 소개 사진의 우상단에 언어 선택 알약을 둔다.",
            "테마 버튼 이름은 화면 폭이 480px를 넘지 않을 때만 숨긴다.",
            "언어 버튼은 로그인 화면 오른쪽 상단, 소개 문구 위에 띄운다.",
            "테마 이름은 좁은 화면에서는 보이지 않는다.",
        )
        for sentence in paraphrases:
            with self.subTest(sentence=sentence):
                edited = f"{self.text.rstrip()}\n\n- {sentence}\n"
                self.assertIn(sentence, leftover_old_sentences(edited))

    def test_new_layout_sentences_are_not_old(self):
        # 머리글 안 자리를 말하거나 폭과 상관없다는 문장은 옛 규칙이 아니다.
        allowed = (
            "- 로그인 언어·테마 버튼은 사진 위가 아니라 로그인 머리글 띠 안에 있다.\n"
            "- 알림은 960px 이하에서 버튼과 같은 오른쪽 위 자리에 뜬다.\n"
            "- 320px 로그인 채팅 머리글은 대화 목록·홈 버튼을 빼면 약 196px라 언어·테마·로그아웃 버튼이 한 줄에 서기 빠듯하다.\n"
        )
        self.assertEqual(language_outside_header(allowed), [])
        self.assertEqual(width_limited_theme_hiding(allowed), [])

    def test_width_rule_ignores_other_buttons(self):
        # 답변 모드 버튼의 480px 숨김 규칙이나 테마 없는 문장은 걸리지 않는다.
        self.assertEqual(width_limited_theme_hiding("- 480px 이하에서는 버튼 글자를 숨기고 아이콘과 꺾쇠만 남긴다.\n"), [])
        self.assertEqual(width_limited_theme_hiding("- 테마 버튼은 화면 폭과 상관없이 44px 원형 아이콘 버튼이다.\n"), [])


if __name__ == "__main__":
    unittest.main()

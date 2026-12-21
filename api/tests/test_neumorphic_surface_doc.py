"""설계 문서 「음양각 면 (#264)」 장의 값과 규칙이 chat.css 선언과 같은지 확인한다.

저장소 소유자의 2026-12-05 결정(「이런 음양각 디자인이 웹사이트에도 나타나야 해.」)을 적은 장이다.
- 표의 면 색과 그림자 값은 chat.css 세 이름표 블록(라이트, 직접 고른 다크, 시스템 다크)의 선언 값과 글자 그대로 같다.
- 규칙 절이 이름을 적은 선택자는 실제로 그 그림자 변수를 쓴다.
- 글자 입력칸과 입력 줄, 답변 모드 버튼은 문서에 적은 선을 그대로 선언한다.
- 문서가 없다고 적은 유리 면 변수는 chat.css에 없다. 배경 흐림은 문서가 적은 한 곳(큰 판 뒤의 유리 판)에만 있다.

대비 계산과 그림자를 쓰는 선택자 전체 목록은 `api/tests/web/landing_design.test.mjs`가 본다.
값은 브라우저가 계산한 값이 아니라 선언 값이다. 표준 라이브러리만 쓴다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_neumorphic_surface_doc
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_NOTES = ROOT / "web" / "docs" / "UI_NOTES.md"
CHAT_CSS = ROOT / "api" / "app" / "chat_web" / "assets" / "chat.css"
HEADING = "## 음양각 면 (#264)"
TOKENS = ("--relief-surface", "--emboss", "--emboss-low", "--deboss", "--plate")
# 규칙 절이 이름을 적은 선택자와 그 선택자가 쓰는 그림자 변수.
SHADOWS = {
    ".card": "--emboss", ".feature-panel": "--emboss", ".reply": "--emboss",
    ".attach-button": "--emboss-low", ".conversation-item": "--emboss-low",
    ".question": "--deboss", ".evidence": "--deboss",
    ".login-card": "--plate", "#conversation-sidebar": "--plate", ".quicklink-card": "--plate",
}
# 그림자만으로 경계를 삼지 않는 곳과 그 선.
BORDERS = {
    "textarea": "1px solid var(--edge)",
    "#login-form input": "1.5px solid var(--input-edge)",
    ".composer-row": "1.5px solid var(--composer-edge)",
    ".mode-pill": "1.5px solid var(--edge-strong)",
}


def read(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def css_rules():
    """주석을 뺀 chat.css에서 (선택자 목록, {속성: [값, ...]})를 차례로 돌려준다. @media 안의 규칙도 함께 나온다."""
    text = re.sub(r"/\*.*?\*/", "", read(CHAT_CSS), flags=re.S)
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
        declarations = {}
        for line in body.split(";"):
            name, colon, value = line.partition(":")
            if colon:
                declarations.setdefault(name.strip(), []).append(value.strip())
        yield [" ".join(part.split()) for part in selectors.split(",")], declarations


def declared(selector, name):
    return [value for selectors, declarations in css_rules() if selector in selectors for value in declarations.get(name, [])]


def theme_blocks():
    """면 색을 선언한 세 블록: 라이트(:root), 직접 고른 다크, 시스템 다크."""
    blocks = {}
    for selectors, declarations in css_rules():
        if "--relief-surface" in declarations:
            blocks[selectors[-1]] = {name: values[-1] for name, values in declarations.items()}
    return blocks


class NeumorphicSurfaceDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        notes = read(UI_NOTES)
        assert notes.count(HEADING + "\n") == 1, "「음양각 면」 장은 하나다"
        cls.chapter = notes.split(HEADING + "\n", 1)[1].split("\n## ", 1)[0]
        cls.css = re.sub(r"/\*.*?\*/", "", read(CHAT_CSS), flags=re.S)

    def test_table_values_equal_the_three_theme_blocks(self):
        rows = re.findall(r"^\| `(--[\w-]+)` \| [^|]+ \| `([^`]+)` \| `([^`]+)` \|$", self.chapter, flags=re.M)
        self.assertEqual(tuple(name for name, _, _ in rows), TOKENS)
        blocks = theme_blocks()
        self.assertEqual(set(blocks), {":root", ':root[data-theme="dark"]', ":root:not([data-theme])"})
        for name, light, dark in rows:
            self.assertEqual(blocks[":root"][name], light, name)
            self.assertEqual(blocks[':root[data-theme="dark"]'][name], dark, name)
            self.assertEqual(blocks[":root:not([data-theme])"][name], dark, name)

    def test_named_selectors_use_the_shadow_the_chapter_says(self):
        for selector, token in SHADOWS.items():
            with self.subTest(selector=selector):
                self.assertIn(f"`{selector}`", self.chapter)
                self.assertIn(f"`{token}`", self.chapter)
                shadows = declared(selector, "box-shadow")
                self.assertTrue(any(f"var({token})" in value for value in shadows), shadows)
                self.assertIn("var(--relief-surface)" if selector != ".question" else "var(--tint)", declared(selector, "background"))

    def test_cut_surfaces_split_the_shadow_between_the_face_and_a_shadow_layer(self):
        # 저장소 소유자 요청(2026-12-21): 입력 줄과 채팅 화면 대화 영역의 귀를 사선으로 잘랐다. 네모난 box-shadow는 잘린 귀를 따라가지 못해
        # 바깥 그림자를 같은 모양의 그림자 층(filter: drop-shadow)이 그린다. 수치는 표의 box-shadow 값과 같다.
        for name in (".composer::before", "--emboss-low-cast", "--plate-bevel", "--plate-cast"):
            self.assertIn(f"`{name}`", self.chapter)
        self.assertEqual(declared(".composer-row", "box-shadow"), [])
        self.assertEqual(declared(".composer::before", "filter"), ["var(--emboss-low-cast)"])
        self.assertEqual(declared('body[data-view="home"] .composer-row', "box-shadow"), ["var(--plate-bevel)"])
        self.assertIn("var(--plate-bevel)", declared('body[data-view="chat"] .chat', "box-shadow"))
        self.assertEqual(declared('body[data-view="chat"] .layout::after', "filter"), ["var(--plate-cast) drop-shadow(0 18px 40px var(--shadow-panel))"])

        def cast(value):
            return re.findall(r"drop-shadow\(([^()]*\([^()]*\)[^()]*)\)", value)

        blocks = theme_blocks()
        self.assertEqual(len(blocks), 3)
        for selector, block in blocks.items():
            with self.subTest(block=selector):
                self.assertEqual(", ".join([block["--plate-bevel"], *cast(block["--plate-cast"])]), block["--plate"])
                self.assertEqual(", ".join(cast(block["--emboss-low-cast"])), block["--emboss-low"])

    def test_text_fields_keep_their_declared_border(self):
        for selector, border in BORDERS.items():
            with self.subTest(selector=selector):
                self.assertIn(f"`{selector}`", self.chapter)
                self.assertIn(f"`{border}`", self.chapter)
                self.assertIn(border, declared(selector, "border"))
        # 필기 칸(.handwriting-well)은 2026-12-22에 필기 패드와 함께 없앴다. 문서의 선 목록과 chat.css 어디에도 남지 않는다.
        self.assertNotIn(".handwriting-well", self.chapter)
        self.assertNotIn("handwriting", self.css)
        # 그 밖의 버튼과 카드는 투명한 선 자리만 남긴다.
        self.assertIn("`1px solid transparent`", self.chapter)
        for selector in (".card", ".feature-panel", ".attach-button"):
            self.assertEqual(declared(selector, "border")[-1], "1px solid transparent", selector)

    def test_glass_variables_are_gone_and_blur_is_only_on_the_glass_plate(self):
        intro = self.chapter.split("\n### ", 1)[0]
        removed = re.findall(r"`(--(?:main|glass|panel)-[\w-]+)`", intro)
        self.assertEqual(len(removed), 10, removed)
        for name in removed:
            self.assertNotIn(name, self.css, name)
        # 저장소 소유자 요청(2026-12-20): 큰 판만 뒤 배경이 비치는 유리 판으로 되돌렸다. 흐림과 그 대체 블록은 유리 판(.layout::before)에만 있다.
        self.assertIn("`backdrop-filter`는 큰 판 뒤의 유리 판(`.layout::before`)에만 쓰고, `@supports not` 대체 블록도 그 유리 판 하나만 바꾼다"
                      "(2026-12-20, 아래 「머리글 버튼과 유리 판」).", self.chapter)
        self.assertNotIn("대체 블록은 없다", self.chapter)
        blurred = {selector for selectors, declarations in css_rules() for selector in selectors
                   if any(name.endswith("backdrop-filter") for name in declarations)}
        # 둘째 선택자는 CPU로 그리는 브라우저에서 같은 유리 판의 흐림을 끄는 규칙이다.
        self.assertEqual(blurred, {".layout::before", 'html[data-render="software"] .layout::before'})
        self.assertEqual(self.css.count("@supports not"), 1)
        fallback = self.css.split("@supports not", 1)[1].split("{", 1)[1].split("}", 1)[0]
        self.assertEqual(" ".join(fallback.split()), ".layout::before { background: var(--glass-plate-solid);")
        self.assertEqual(declared(".layout::before", "background"), ["var(--glass-plate)", "var(--glass-plate-solid)", "var(--glass-plate-solid)"])
        for name in ("--glass-plate", "--glass-plate-solid", "--glass-blur"):
            self.assertIn(f"`{name}`", read(UI_NOTES))
            self.assertIn(name + ":", self.css)
        # 띠와 띠 안 버튼이 쓰는 두 값은 남아 있다. 문서도 그 이름으로 적는다.
        for name, quoted in (("--glass-pill", "`--glass-pill`"), ("--glass-edge", "`inset 0 1px 0 var(--glass-edge)`")):
            self.assertIn(quoted, self.chapter)
            self.assertIn(name + ":", self.css)
        self.assertIn("inset 0 1px 0 var(--glass-edge)", declared(".site-footer", "box-shadow"))


if __name__ == "__main__":
    unittest.main()

"""브라우저 채팅 화면과 화면에 필요한 파일을 서버가 제공하는지 확인함."""

import json
import re
import sys
from hashlib import sha256
from html import escape, unescape
from html.parser import HTMLParser
import unittest
from pathlib import Path
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from app import main as web_main
from app.main import app, CHAT_WEB_DIR, create_app, fingerprint_chat_assets
from asgi_harness import call_app


class Page(HTMLParser):
    """문서의 요소를 순서대로 모으고 부모와 자식을 이어 둔다 (표준 라이브러리 html.parser)."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.open = []  # 아직 닫히지 않은 요소

    def _add(self, tag, attrs):
        node = {
            "tag": tag,
            "attrs": dict(attrs),
            "parent": self.open[-1] if self.open else None,
            "children": [],
            "text": "",
        }
        if node["parent"] is not None:
            node["parent"]["children"].append(node)
        self.elements.append(node)
        return node

    def handle_starttag(self, tag, attrs):
        node = self._add(tag, attrs)
        if tag not in self.VOID:
            self.open.append(node)

    def handle_startendtag(self, tag, attrs):
        # <path .../>처럼 스스로 닫는 요소는 열린 목록에 넣지 않는다.
        self._add(tag, attrs)

    def handle_endtag(self, tag):
        for position in range(len(self.open) - 1, -1, -1):
            if self.open[position]["tag"] == tag:
                del self.open[position:]
                return

    def handle_data(self, data):
        if self.open:
            self.open[-1]["text"] += data


def parse_page(html):
    page = Page()
    page.feed(html)
    page.close()
    return page


def read_index():
    return (CHAT_WEB_DIR / "index.html").read_text(encoding="utf-8")


def by_id(page, name):
    """id가 `name`인 요소 하나를 돌려준다. 없거나 둘 이상이면 실패한다."""
    found = [node for node in page.elements if node["attrs"].get("id") == name]
    if len(found) != 1:
        raise AssertionError(f'id="{name}"인 요소가 {len(found)}개입니다')
    return found[0]


def by_class(page, name):
    """class에 `name`이 든 요소 하나를 돌려준다. 없거나 둘 이상이면 실패한다."""
    found = [node for node in page.elements if name in (node["attrs"].get("class") or "").split()]
    if len(found) != 1:
        raise AssertionError(f'class="{name}"인 요소가 {len(found)}개입니다')
    return found[0]


def child_ids(node):
    return [child["attrs"].get("id") for child in node["children"]]


def next_sibling(node):
    siblings = node["parent"]["children"]
    at = [child is node for child in siblings].index(True)
    return siblings[at + 1] if at + 1 < len(siblings) else None


def image_addresses(page):
    return [node["attrs"].get("src") for node in page.elements if node["tag"] == "img"]


# 이슈 #88의 이름 표에 적힌 새 요소. 화면(`index.html`)과 스크립트(`chat.js`)가 함께 지킨다.
NEW_IDS = (
    "conversation-toggle", "home-button", "conversation-sidebar", "new-conversation",
    "conversation-close", "conversation-list", "clear-conversations", "conversation-backdrop",
    "main-title", "main-greeting", "conversation-toast", "conversation-toast-open",
    "conversation-toast-close", "conversation-announce",
)
NEW_BUTTON_IDS = (
    "conversation-toggle", "home-button", "new-conversation", "conversation-close",
    "clear-conversations", "conversation-toast-open", "conversation-toast-close",
)
MAIN_LETTERING = "/chat-assets/main-lettering.png"
LIGHT_LOGO = "/chat-assets/kumoh-signature-light.png"
# 바탕이 투명한 원래 로고(검정·회색 글자). 라이트의 밝은 로그인 카드에 받침 판 없이 올린다.
ORIGINAL_LOGO = "/chat-assets/kumoh-signature.png"
TITLE_LETTERING = "/chat-assets/title-lettering.png"
# 이슈 #122: 제목 글자 그림의 언어별 주소. (그림 기본 주소, 속성 이름, 언어별 주소) 순서다.
# 중국어 그림은 2026-12-22에 글꼴(ZCOOL KuaiLe) 지문을 고정하고 더했다(저장소 소유자가 글꼴을 고름).
# 로그인 화면 머리글의 서비스 이름 글씨(2026-12-10). 서비스 이름은 화면에서 이 그림 한 곳에만 적는다.
BRAND_LETTERING = "/chat-assets/brand-lettering.png"
LANGUAGE_LETTERINGS = (
    (BRAND_LETTERING, "data-lettering-en", "/chat-assets/brand-lettering-en.png"),
    (TITLE_LETTERING, "data-lettering-en", "/chat-assets/title-lettering-en.png"),
    (MAIN_LETTERING, "data-lettering-en", "/chat-assets/main-lettering-en.png"),
    (BRAND_LETTERING, "data-lettering-zh", "/chat-assets/brand-lettering-zh.png"),
    (TITLE_LETTERING, "data-lettering-zh", "/chat-assets/title-lettering-zh.png"),
    (MAIN_LETTERING, "data-lettering-zh", "/chat-assets/main-lettering-zh.png"),
)
LANGUAGE_LETTERING_NAMES = tuple(address.rsplit("/", 1)[1] for _, _, address in LANGUAGE_LETTERINGS)
# 이슈 #107의 교내 주요 사이트. (보이는 이름, 주소) 순서다.
CAMPUS_SITES = (
    ("학교 홈페이지", "https://www.kumoh.ac.kr/ko/index.do"),
    ("포털(Onekit)", "https://onekit.kumoh.ac.kr/"),
    ("BISKIT", "https://biskit.kumoh.ac.kr/"),
)
# 바닥 띠 카드의 사이트 로고(2026-12-22). 원본과 어두운 카드용 밝은 판이 한 쌍이다. 도서관 로고만 SVG다.
SITE_LOGO_MEDIA_TYPES = {
    "site-onekit.png": "image/png", "site-onekit-light.png": "image/png",
    "site-biskit.png": "image/png", "site-biskit-light.png": "image/png",
    "site-library.svg": "image/svg+xml", "site-library-light.svg": "image/svg+xml",
}
# 저장소 소유자 결정(2026-12-10): 시연을 설명하는 문구는 화면에 두지 않는다. 실제 서비스처럼 보여야 한다.
RETIRED_DEMO_COPY = (
    "교내 대회 출품작 · 가상 학생 데이터로 동작하는 시연입니다", "가상 학생 데이터입니다",
    "시연 계정으로 이수 내역을 확인해 보세요.", "시연 계정 · 누르면 채워집니다", "국립금오공과대학교 학사 안내",
)
# 실제 학번과 비밀번호를 받지 않는 서비스라, 학생을 지키는 이 안내만 남긴다.
LOGIN_SAFETY = "시연 전용 계정입니다. 실제 학번이나 비밀번호를 입력하지 마세요."
# 이슈 #91의 테크모 칸 배치. 화면 담당과 함께 쓰는 값이라 글자 하나까지 같아야 한다.
TECHMO_LAYOUT_TEXT = ('{"version":1,"cell":192,"columns":8,"motions":[{"name":"idle","frames":8},'
                      '{"name":"guide","frames":6},{"name":"celebrate","frames":8},'
                      '{"name":"quiet","frames":4},{"name":"drag","frames":6}]}')


class TestChatWeb(unittest.TestCase):
    def test_root_serves_the_demo(self):
        response = call_app(app, "GET", "/", allow_wait=True)

        self.assertEqual(response.status, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/html"))
        self.assertIn("frame-ancestors 'none'", response.headers["content-security-policy"])
        self.assertIn('lang="ko"', response.text())
        # 시연을 설명하던 문구는 없고, 실제 비밀번호를 넣지 말라는 안내는 남아 있다.
        self.assertIn(LOGIN_SAFETY, response.text())
        for gone in RETIRED_DEMO_COPY:
            self.assertNotIn(gone, response.text())
        self.assertIn('id="demo-login"', response.text())
        self.assertIn('id="demo-logout"', response.text())
        class PasswordFields(HTMLParser):
            def __init__(self):
                super().__init__()
                self.form_id = None
                self.fields = []

            def handle_starttag(self, tag, attrs):
                attributes = dict(attrs)
                if tag == "form":
                    self.form_id = attributes.get("id")
                if tag == "input" and attributes.get("type") == "password":
                    self.fields.append((self.form_id, attributes.get("autocomplete")))

            def handle_endtag(self, tag):
                if tag == "form":
                    self.form_id = None

        password_fields = PasswordFields()
        password_fields.feed(response.text())
        self.assertEqual(password_fields.fields, [("login-form", "off")])
        self.assertEqual(response.headers['cache-control'], 'no-cache')
        for name in ('chat.css', 'chat.js'):
            digest = sha256((CHAT_WEB_DIR / 'assets' / name).read_bytes()).hexdigest()
            self.assertIn(f'/chat-assets/{name}?v={digest}', response.text())

            async def versioned_request(scope, receive, send):
                scope['query_string'] = f'v={digest}'.encode('ascii')
                await app(scope, receive, send)

            asset = call_app(versioned_request, 'GET', f'/chat-assets/{name}', allow_wait=True)
            self.assertEqual(asset.status, 200)
            self.assertEqual(asset.headers['cache-control'], 'no-cache')

    def test_composer_keeps_one_input_row_and_a_hidden_file_input(self):
        # 색과 배치는 화면 테스트가 본다. 여기서는 index.html의 구조만 확인한다.
        class Composer(HTMLParser):
            """질문 입력 폼 안의 요소를 (부모 class, 태그, 속성) 순서대로 모은다."""

            VOID = {"input", "img", "br", "hr", "meta", "link"}

            def __init__(self):
                super().__init__()
                self.stack = []  # 폼 안에서 열려 있는 요소의 (태그, class)
                self.inside = False
                self.found = []

            def handle_starttag(self, tag, attrs):
                attributes = dict(attrs)
                if tag == "form" and attributes.get("id") == "composer":
                    self.inside = True
                    return
                if not self.inside:
                    return
                parent = self.stack[-1][1] if self.stack else "composer"
                self.found.append((parent, tag, attributes))
                if tag not in self.VOID:
                    self.stack.append((tag, attributes.get("class", tag)))

            def handle_endtag(self, tag):
                if not self.inside:
                    return
                if tag == "form":
                    self.inside = False
                elif self.stack and self.stack[-1][0] == tag:
                    self.stack.pop()

        composer = Composer()
        composer.feed((CHAT_WEB_DIR / "index.html").read_text(encoding="utf-8"))
        composer.close()

        def ids(parent):
            return [attributes.get("id") for owner, _, attributes in composer.found if owner == parent]

        by_id = {attributes["id"]: (owner, tag, attributes) for owner, tag, attributes in composer.found if "id" in attributes}

        # 밝은 상자 한 줄: 사진 버튼, 입력창, 답변 모드, 보내기. 질문 추천 버튼은 question-picks.js가 맨 앞에, 손글씨 버튼은 handwriting.js가 사진 버튼 다음에 넣는다.
        # 태블릿 펜 글씨는 기기가 질문 칸(진짜 textarea)에서 바로 글자로 바꾼다.
        self.assertEqual(ids("composer-row"), ["photo-attach", "question", "ai-mode-button", "send"])
        _, tag, question = by_id["question"]
        self.assertEqual(tag, "textarea")
        self.assertEqual(question, {"id": "question", "rows": "1", "enterkeyhint": "send", "placeholder": "질문하기"})
        page_ids = {node["attrs"].get("id") for node in parse_page(read_index()).elements}
        self.assertEqual(sorted(name for name in page_ids if name and name.startswith("handwriting")), [])
        # 상자 아래 묶음: 첨부 제거, 알림, 안내문 한 문단.
        self.assertEqual(ids("composer-meta"), ["photo-clear", "photo-note", "photo-hint"])
        # 화면 설정(언어·테마)은 메인 머리글로 옮겼다(저장소 소유자 요청, 2026-12-20). 폼에는 입력 줄과 사진 안내 묶음만 남는다.
        self.assertEqual(
            [(tag, attributes.get("class") or attributes.get("id")) for owner, tag, attributes in composer.found if owner == "composer"],
            [("label", "sr-only"), ("div", "composer-row"), ("input", "photo-file"), ("div", "composer-meta")],
        )
        self.assertNotIn("main-display-settings", by_id)

        _, tag, attach = by_id["photo-attach"]
        self.assertEqual((tag, attach.get("type"), attach.get("class")), ("button", "button", "attach-button"))
        self.assertEqual(attach.get("aria-label"), "사진 첨부")
        self.assertEqual(attach.get("aria-describedby"), "photo-hint")
        self.assertNotIn("data-action", attach)
        # 아이콘은 버튼 안에 직접 그린 선 그림 하나다. 그림 파일은 쓰지 않는다.
        self.assertEqual([tag for owner, tag, _ in composer.found if owner == "attach-button"], ["svg"])
        self.assertNotIn("img", [tag for _, tag, _ in composer.found])

        _, tag, mode = by_id["ai-mode-button"]
        self.assertEqual((tag, mode.get("type")), ("button", "button"))
        self.assertIn("mode-pill", mode.get("class", "").split())
        self.assertEqual(mode.get("data-mode"), "fast")
        self.assertEqual(mode.get("aria-haspopup"), "menu")
        self.assertEqual(mode.get("aria-expanded"), "false")
        self.assertEqual(mode.get("aria-label"), "답변 모드: 빠르게")
        mode_node = next(node for node in parse_page(read_index()).elements if node["attrs"].get("id") == "ai-mode-button")
        icons = [node for node in mode_node["children"] if node["tag"] == "svg"]
        self.assertEqual(len(icons), 3)
        self.assertEqual(
            {node["attrs"].get("data-icon") for node in icons if node["attrs"].get("data-icon")},
            {"fast", "deep"},
        )
        self.assertTrue(all(node["attrs"].get("aria-hidden") == "true" for node in icons))

        _, tag, file_input = by_id["photo-file"]
        self.assertEqual((tag, file_input.get("type"), file_input.get("accept")), ("input", "file", "image/jpeg,image/png"))
        self.assertIn("hidden", file_input)
        self.assertEqual(file_input.get("aria-describedby"), "photo-hint")

        self.assertEqual(by_id["photo-hint"][2].get("class"), "composer-hint")
        # 안내문은 화면에 늘 숨어 있다. 같은 글이 가이드 모드(사용법 안내)의 사진 단계에 나온다(저장소 소유자 결정, 2026-12-07·12-08).
        self.assertIn("hidden", by_id["photo-hint"][2])
        self.assertNotIn("data-guide", by_id["photo-hint"][2])
        self.assertEqual([attributes.get("for") for _, tag, attributes in composer.found if tag == "label"], ["question"])
        self.assertEqual([tag for _, tag, _ in composer.found].count("p"), 2)
        for _, _, attributes in composer.found:
            self.assertNotIn("style", attributes)
            self.assertNotIn("attach-row", attributes.get("class", ""))

    def test_example_question_row_is_gone(self):
        # 서버가 내려 주는 첫 화면을 읽는다. 예시 질문 줄(#topics)은 이슈 #88에서 없앴다.
        html = call_app(app, "GET", "/", allow_wait=True).text()
        page = parse_page(html)

        for node in page.elements:
            self.assertNotIn(node["attrs"].get("id"), ("topics", "topics-label"))
            self.assertNotIn("topics", (node["attrs"].get("class") or "").split())
            self.assertNotIn("data-question", node["attrs"])
            self.assertNotEqual(node["attrs"].get("aria-labelledby"), "topics-label")
        for gone in ("예시 질문", "답변과 근거 조문", "근거를 찾지 못한 경우", "topics"):
            self.assertNotIn(gone, html)
        # 가상 규정의 질문 글도 화면에 남지 않는다. 서버의 가상 규정 검색은 따로 검사한다.
        for gone in ("달빛열람증", "얼룩말 풍금"):
            self.assertNotIn(gone, html)

    def test_masthead_starts_with_the_hidden_drawer_and_home_buttons(self):
        page = parse_page(read_index())
        inner = by_id(page, "conversation-toggle")["parent"]
        self.assertIn("masthead-inner", inner["attrs"].get("class", "").split())
        self.assertIs(inner["parent"]["parent"], by_id(page, "main-screen"))
        self.assertEqual([(child["tag"], child["attrs"].get("id") or child["attrs"].get("class"))
                          for child in inner["children"]],
                         [("button", "conversation-toggle"), ("h1", "brand"),
                          ("button", "home-button"), ("div", "masthead-actions")])

        toggle = by_id(page, "conversation-toggle")
        self.assertEqual(toggle["attrs"].get("aria-label"), "대화 목록")
        self.assertEqual(toggle["attrs"].get("aria-controls"), "conversation-sidebar")
        self.assertEqual(toggle["attrs"].get("aria-expanded"), "false")
        self.assertIn("hidden", toggle["attrs"])
        # 아이콘은 버튼 안에 직접 그린 선 그림 하나다. 이름은 aria-label이 준다.
        self.assertEqual([child["tag"] for child in toggle["children"]], ["svg"])
        self.assertEqual(toggle["children"][0]["attrs"].get("aria-hidden"), "true")
        self.assertEqual(toggle["text"].strip(), "")

        # 머리글 버튼(저장소 소유자 요청, 2026-12-20)은 직접 그린 선 아이콘 하나와 이름 글자(.band-label)를 담는다.
        # 좁은 화면에서는 스타일이 이름 글자를 감추므로 같은 이름을 aria-label에도 적는다.
        def icon_and_label(button, name):
            self.assertIn("band-button", button["attrs"].get("class", "").split())
            self.assertEqual(button["attrs"].get("aria-label"), name)
            icon, label = button["children"]
            self.assertEqual((icon["tag"], icon["attrs"].get("class"), icon["attrs"].get("aria-hidden"), icon["attrs"].get("focusable")),
                             ("svg", "band-icon", "true", "false"))
            self.assertEqual((label["tag"], label["attrs"].get("class"), label["text"].strip()), ("span", "band-label", name))
            self.assertEqual(button["text"].strip(), "")

        self.assertEqual(toggle["attrs"].get("class", "").split(), ["conversation-toggle", "band-button"])
        home = by_id(page, "home-button")
        icon_and_label(home, "홈")
        self.assertIn("hidden", home["attrs"])
        # 기존 「새 대화」 버튼은 자리와 이름을 지킨다. 두 화면에서 같은 자리에 있고, 좁은 화면에서만 스타일이 숨긴다.
        reset = by_id(page, "reset")
        icon_and_label(reset, "새 대화")
        self.assertNotIn("hidden", reset["attrs"])
        icon_and_label(by_id(page, "demo-login"), "로그인")
        icon_and_label(by_id(page, "demo-logout"), "로그아웃")

    def test_conversation_sidebar_and_backdrop_lead_the_layout(self):
        page = parse_page(read_index())
        layout = by_class(page, "layout")
        self.assertEqual(layout["tag"], "main")
        self.assertEqual([(child["tag"], child["attrs"].get("id") or child["attrs"].get("class"))
                          for child in layout["children"]],
                         [("button", "conversation-edge"), ("aside", "conversation-sidebar"),
                          ("div", "conversation-backdrop"), ("section", "chat")])
        # 손잡이(2026-12-10): 넓은 화면에서 닫힌 서랍을 여는 버튼이다. 서랍과 함께 숨긴 채 시작하고 스크립트가 보인다.
        edge = by_id(page, "conversation-edge")
        self.assertEqual((edge["tag"], edge["attrs"].get("type"), edge["attrs"].get("class")),
                         ("button", "button", "conversation-edge"))
        self.assertEqual(edge["attrs"].get("aria-label"), "지난 대화 열기")
        self.assertEqual(edge["attrs"].get("aria-controls"), "conversation-sidebar")
        self.assertEqual(edge["attrs"].get("aria-expanded"), "false")
        self.assertIn("hidden", edge["attrs"])
        self.assertEqual([child["tag"] for child in edge["children"]], ["svg"])
        self.assertEqual(edge["children"][0]["attrs"].get("aria-hidden"), "true")

        sidebar = by_id(page, "conversation-sidebar")
        self.assertEqual(sidebar["attrs"].get("aria-label"), "지난 대화")
        self.assertIn("hidden", sidebar["attrs"])
        self.assertEqual(
            [(child["tag"], child["attrs"].get("id") or child["attrs"].get("class"), child["text"].strip())
             for child in sidebar["children"]],
            [("button", "new-conversation", "새 대화"),
             ("button", "conversation-close", "닫기"),
             ("ul", "conversation-list", ""),
             ("button", "clear-conversations", "기록 모두 지우기"),
             ("p", "conversation-note", "대화 기록은 이 브라우저에만 저장돼요"),
             ("nav", "sidebar-campus-site-links", "")])
        # 목록 항목은 스크립트가 만든다. 처음 화면에는 지난 대화가 한 줄도 없다.
        self.assertEqual(by_id(page, "conversation-list")["children"], [])

        backdrop = by_id(page, "conversation-backdrop")
        self.assertIn("hidden", backdrop["attrs"])
        self.assertEqual((backdrop["children"], backdrop["text"].strip()), ([], ""))

        # 대화 영역은 뒤로 버튼 줄(채팅 화면에서만 보인다), 입력 폼, 대화 내용 순서다.
        self.assertEqual(child_ids(by_class(page, "chat")),
                         ["chat-heading", "chat-bar", "composer", "transcript", None, "status"])
        bar = by_id(page, "chat-bar")
        self.assertIn("hidden", bar["attrs"])
        (back,) = bar["children"]
        self.assertEqual((back["tag"], back["attrs"]["id"], back["attrs"]["type"], back["text"].strip()),
                         ("button", "chat-back", "button", "뒤로"))
        self.assertEqual(child_ids(by_id(page, "transcript")), ["empty"])

    def test_main_title_is_one_lettering_slot_with_a_text_fallback(self):
        html = read_index()
        page = parse_page(html)
        welcome = by_class(page, "main-welcome")
        self.assertEqual([(child["tag"], child["attrs"].get("id")) for child in welcome["children"]],
                         [("h2", "main-title"), ("p", "main-greeting")])

        title = by_id(page, "main-title")
        slot, fallback = title["children"]
        self.assertEqual((slot["tag"], slot["attrs"].get("class")), ("span", "main-lettering"))
        self.assertIn("data-brand-slot", slot["attrs"])
        self.assertIn("hidden", slot["attrs"])
        (image,) = slot["children"]
        # 그림 크기는 배포 준비 때 정해지므로 가로·세로 값을 적지 않는다.
        # 영어·중국어 그림 주소는 data-lettering-en·data-lettering-zh에 둔다. 바꿔 끼우는 일은 chat.js가 한다.
        self.assertEqual(image["attrs"], {"src": MAIN_LETTERING, "alt": "물어봐요, 아이오",
                                          "data-lettering-en": "/chat-assets/main-lettering-en.png",
                                          "data-lettering-zh": "/chat-assets/main-lettering-zh.png"})

        self.assertEqual((fallback["tag"], fallback["attrs"].get("class")),
                         ("span", "main-title-fallback"))
        self.assertEqual(fallback["text"], "물어봐요, ")
        self.assertEqual([(child["tag"], child["text"]) for child in fallback["children"]],
                         [("em", "아이오")])
        self.assertEqual(title["text"].strip(), "")

        # 인사 줄은 비운 채 시작한다. 로그인했을 때만 스크립트가 채운다.
        greeting = by_id(page, "main-greeting")
        self.assertEqual((greeting["children"], greeting["text"]), ([], ""))

        # 화면마다 h1은 하나씩이다. 글씨 그림 제목은 h2라 수가 늘지 않는다.
        self.assertEqual([node["attrs"].get("class") for node in page.elements if node["tag"] == "h1"],
                         ["title-fallback", "brand"])
        for gone in ("학사 안내를 둘러보세요", "궁금한 학사 정보를 테크모와 함께 찾아보세요",
                     "궁금한 학사 규정부터 캠퍼스 생활까지"):
            self.assertNotIn(gone, html)

    def test_logo_slots_hold_theme_matched_logos_and_keep_a_text_fallback(self):
        page = parse_page(read_index())
        size = {"alt": "국립금오공과대학교", "width": "782", "height": "113"}
        # 머리글 띠는 두 테마 모두 어두운 학교 색이라 밝은 로고 한 장이다.
        # 로그인 카드는 라이트에서 밝고 다크에서 어두워, 바탕이 투명한 원래 로고와 밝은 로고를 순서대로 함께 둔다.
        # 그림이 없을 때 보이는 글자: 메인 머리글은 서비스 이름, 로그인 카드는 로고가 적은 학교 이름이다.
        for slot_class, fallback_class, fallback_text, expected in (
            ("brand-logo", "brand-name", "금오공대 학사 안내", [{"src": LIGHT_LOGO, **size}]),
            ("login-brand", "login-brand-name", "국립금오공과대학교",
             [{"class": "logo-original", "src": ORIGINAL_LOGO, **size},
              {"class": "logo-reversed", "src": LIGHT_LOGO, **size}]),
        ):
            with self.subTest(slot=slot_class):
                slot = by_class(page, slot_class)
                self.assertEqual(slot["tag"], "span")
                self.assertIn("data-brand-slot", slot["attrs"])
                self.assertIn("hidden", slot["attrs"])
                self.assertEqual([image["tag"] for image in slot["children"]], ["img"] * len(expected))
                self.assertEqual([image["attrs"] for image in slot["children"]], expected)
                # 그림이 없을 때 보이는 글자가 바로 뒤에 있다.
                fallback = next_sibling(slot)
                self.assertEqual((fallback["tag"], fallback["attrs"].get("class")),
                                 ("span", fallback_class))
                self.assertEqual(fallback["text"].strip(), fallback_text)

    def assert_campus_links(self, nav):
        self.assertEqual(nav["tag"], "nav")
        self.assertEqual(nav["attrs"].get("aria-label"), "교내 주요 사이트")
        links = nav["children"]
        self.assertEqual([(link["text"], link["attrs"].get("href")) for link in links],
                         list(CAMPUS_SITES))
        for link in links:
            with self.subTest(href=link["attrs"].get("href")):
                self.assertEqual(link["tag"], "a")
                self.assertEqual(link["attrs"].get("class"), "campus-site-link")
                self.assertEqual(link["attrs"].get("target"), "_blank")
                self.assertEqual(link["attrs"].get("rel"), "noopener noreferrer")
                self.assertTrue(link["attrs"]["href"].startswith("https://"))
                hint, icon = link["children"]
                # 읽기 이름은 「학교 홈페이지 (새 창)」처럼 끝난다. 아이콘은 읽지 않는다.
                self.assertEqual((hint["tag"], hint["attrs"].get("class"), hint["text"]),
                                 ("span", "sr-only", " (새 창)"))
                self.assertEqual(icon["tag"], "svg")
                self.assertEqual(icon["attrs"].get("class"), "external-link-icon")
                self.assertEqual(icon["attrs"].get("aria-hidden"), "true")
                self.assertEqual(icon["attrs"].get("focusable"), "false")
                # 선으로만 그린다. 그림 파일이나 채운 도형은 쓰지 않는다.
                self.assertEqual(icon["attrs"].get("fill"), "none")
                self.assertEqual(icon["attrs"].get("stroke"), "currentColor")
                self.assertTrue(icon["children"])
                self.assertEqual({child["tag"] for child in icon["children"]}, {"path"})
                for child in icon["children"]:
                    self.assertNotIn("fill", child["attrs"])

    def assert_quicklink_carousel(self, nav, nav_id):
        # 이슈 #122: 로그인·메인 바닥의 링크 줄은 넘겨 보는 묶음이 됐다. 카드는 chat.js가 그린다.
        self.assertEqual(nav["tag"], "nav")
        self.assertEqual(nav["attrs"].get("class"), "quicklink-carousel")
        self.assertEqual(nav["attrs"].get("id"), nav_id)
        self.assertEqual(nav["attrs"].get("aria-label"), "교내 주요 사이트")
        self.assertIn("data-quicklink-carousel", nav["attrs"])
        self.assertEqual([(child["tag"], child["attrs"].get("class")) for child in nav["children"]],
                         [("button", "quicklink-nav quicklink-prev"), ("div", "quicklink-viewport"),
                          ("button", "quicklink-nav quicklink-next")])
        previous, viewport, following = nav["children"]
        for button, label in ((previous, "이전 사이트 보기"), (following, "다음 사이트 보기")):
            with self.subTest(button=label):
                self.assertEqual(button["attrs"].get("type"), "button")
                self.assertEqual(button["attrs"].get("aria-label"), label)
                # 넘길 카드가 생기기 전에는 숨기고, 눌러도 아무 일이 없다고 알린다.
                self.assertEqual(button["attrs"].get("aria-disabled"), "true")
                self.assertIn("hidden", button["attrs"])
                self.assertEqual([child["tag"] for child in button["children"]], ["svg"])
                self.assertEqual(button["children"][0]["attrs"].get("aria-hidden"), "true")
                self.assertEqual(button["text"].strip(), "")
        (track,) = viewport["children"]
        self.assertEqual((track["tag"], track["attrs"].get("class")), ("ul", "quicklink-track"))
        self.assertEqual((track["children"], track["text"].strip()), ([], ""))

    def descendants(self, node):
        for child in node["children"]:
            yield child
            yield from self.descendants(child)

    def test_login_and_main_footers_carry_the_campus_links_and_no_demo_note(self):
        page = parse_page(read_index())
        for screen_id, footer_id, nav_id in (
            ("login-screen", "login-site-footer", "login-campus-site-links"),
            ("main-screen", "main-site-footer", "main-campus-site-links"),
        ):
            with self.subTest(footer=footer_id):
                footer = by_id(page, footer_id)
                self.assertEqual((footer["tag"], footer["attrs"].get("class")), ("footer", "site-footer"))
                parent = by_id(page, screen_id)
                self.assertIs(parent["children"][-1], footer)
                self.assertEqual([(child["tag"], child["attrs"].get("id") or child["attrs"].get("class"))
                                  for child in footer["children"]],
                                 [("p", "campus-site-label"), ("nav", nav_id)])
                label, nav = footer["children"]
                self.assertEqual(label["text"], "교내 주요 사이트")
                self.assert_quicklink_carousel(nav, nav_id)
                # 처음 화면의 바닥에는 링크가 없다. 사이트 카드는 스크립트가 채운다.
                self.assertFalse([node for node in self.descendants(footer) if node["tag"] == "a"])
        footers = [node for node in page.elements if node["tag"] == "footer"]
        self.assertEqual([node["attrs"].get("id") for node in footers],
                         ["login-site-footer", "main-site-footer"])

    def test_sidebar_ends_with_one_compact_line_of_campus_links(self):
        page = parse_page(read_index())
        nav = by_id(page, "sidebar-campus-site-links")
        self.assertIs(by_id(page, "conversation-sidebar")["children"][-1], nav)
        self.assertIs(next_sibling(by_class(page, "conversation-note")), nav)
        self.assertEqual(nav["attrs"].get("class"), "campus-site-links campus-site-links--compact")
        self.assert_campus_links(nav)
        # 세 묶음은 같은 이름으로 불린다. 처음 화면의 교내 사이트 링크는 사이드바의 세 개뿐이다.
        # 그 밖의 링크는 캠퍼스 지도의 지도 자료 출처 표기 하나다.
        navs = [node for node in page.elements if node["tag"] == "nav"]
        self.assertEqual([node["attrs"].get("id") for node in navs],
                         ["login-campus-site-links", "sidebar-campus-site-links", "main-campus-site-links"])
        self.assertEqual({node["attrs"].get("aria-label") for node in navs}, {"교내 주요 사이트"})
        links = [node for node in page.elements if node["tag"] == "a"]
        credit = by_id(page, "campus-map-credit")
        self.assertEqual(len([link for link in links if link["parent"] is credit]), 1)
        links = [link for link in links if link["parent"] is not credit]
        self.assertEqual(len(links), 3)
        self.assertTrue(all(link["parent"] is nav for link in links))

    def test_reply_toast_follows_the_pet_and_the_announcer_is_always_present(self):
        page = parse_page(read_index())
        toast = next_sibling(by_id(page, "pet-dock"))
        self.assertEqual((toast["tag"], toast["attrs"].get("id")), ("div", "conversation-toast"))
        self.assertIn("hidden", toast["attrs"])
        self.assertEqual(child_ids(toast), ["conversation-toast-open", "conversation-toast-close"])
        # 글귀는 스크립트가 채운다.
        opener = by_id(page, "conversation-toast-open")
        self.assertEqual((opener["children"], opener["text"].strip()), ([], ""))
        close = by_id(page, "conversation-toast-close")
        self.assertEqual(close["attrs"].get("aria-label"), "알림 닫기")
        self.assertEqual([child["tag"] for child in close["children"]], ["svg"])
        # 숨겼다 보이는 알림은 읽기 도구가 놓치기 쉽다. 읽어 주는 자리는 숨기지 않고 따로 둔다.
        self.assertNotIn("role", toast["attrs"])
        self.assertNotIn("aria-live", toast["attrs"])

        announce = next_sibling(toast)
        self.assertEqual((announce["tag"], announce["attrs"]),
                         ("p", {"class": "sr-only", "id": "conversation-announce", "role": "status"}))
        self.assertEqual((announce["children"], announce["text"]), ([], ""))
        # 알림 글 자리 다음에는 사용법 안내 층이 오고, 그 다음이 바닥이다.
        tour = next_sibling(announce)
        self.assertIs(tour, by_id(page, "guide-tour"))
        self.assertIs(next_sibling(tour), by_id(page, "main-site-footer"))
        self.assertIs(announce["parent"], by_id(page, "main-screen"))
        # 브라우저 알림 권한은 쓰지 않는다.
        self.assertNotIn("Notification", read_index())

    def test_new_elements_have_unique_ids_and_plain_buttons(self):
        page = parse_page(read_index())
        ids = [node["attrs"]["id"] for node in page.elements if "id" in node["attrs"]]
        self.assertEqual(sorted(set(ids)), sorted(ids))
        for name in NEW_IDS:
            self.assertEqual(ids.count(name), 1, name)
        for name in NEW_BUTTON_IDS:
            with self.subTest(name=name):
                button = by_id(page, name)
                self.assertEqual((button["tag"], button["attrs"].get("type")), ("button", "button"))
                # 요청 중에 함께 잠기는 표시를 주지 않는다. 다른 대화의 답을 기다리는 동안에도 눌려야 한다.
                self.assertNotIn("data-action", button["attrs"])
                self.assertNotIn("disabled", button["attrs"])
        # 서랍 버튼이 가리키는 요소가 실제로 있다.
        for node in page.elements:
            target = node["attrs"].get("aria-controls")
            if target is not None:
                self.assertIn(target, ids)

    def test_helpers_notice_a_moved_or_doubled_element(self):
        # 위 검사가 자리를 실제로 구분하는지, 요소를 옮긴 가상 화면으로 확인한다.
        html = read_index()
        toast = re.findall(r'[ \t]*<div class="conversation-toast".*?</div>\n', html, flags=re.DOTALL)
        self.assertEqual(len(toast), 1)
        without = html.replace(toast[0], "")
        self.assertEqual(len(without), len(html) - len(toast[0]))
        moved = parse_page(without)
        self.assertNotEqual(next_sibling(by_id(moved, "pet-dock"))["attrs"].get("id"), "conversation-toast")
        with self.assertRaises(AssertionError):
            by_id(moved, "conversation-toast")
        with self.assertRaises(AssertionError):
            by_id(parse_page(html.replace(toast[0], toast[0] + toast[0])), "conversation-toast")

    def test_screen_requests_exactly_these_images_in_order(self):
        page = parse_page(read_index())
        self.assertEqual(image_addresses(page), [
            BRAND_LETTERING, "/chat-assets/title-lettering.png", "/chat-assets/techmo-sprite.png",
            ORIGINAL_LOGO, LIGHT_LOGO, LIGHT_LOGO, MAIN_LETTERING, "/chat-assets/techmo-sprite.png",
        ])
        # 바탕이 투명한 원래 로고는 로그인 카드 한 곳에서만 요청한다(라이트의 밝은 카드용).
        self.assertEqual(image_addresses(page).count(ORIGINAL_LOGO), 1)
        # 그림은 모두 숨긴 그림 자리 바로 안, 맨 앞에 이어서 있다. 로드에 성공해야 스크립트가 자리를 보인다.
        for node in page.elements:
            if node["tag"] == "img":
                self.assertIn("data-brand-slot", node["parent"]["attrs"])
                self.assertIn("hidden", node["parent"]["attrs"])
                siblings = node["parent"]["children"]
                before = siblings[:next(index for index, each in enumerate(siblings) if each is node)]
                self.assertTrue(all(each["tag"] == "img" for each in before))
                self.assertIn(node["attrs"]["src"].rsplit("/", 1)[1], web_main.CHAT_WEB_MEDIA_TYPES)

    def test_main_lettering_address_is_fingerprinted_only_when_prepared(self):
        png = b"fictional png bytes"
        digest = sha256(png).hexdigest()
        with patch.object(web_main, "read_prepared_images", return_value={"main-lettering.png": png}):
            html = call_app(create_app(), "GET", "/", allow_wait=True).text()
        self.assertEqual(image_addresses(parse_page(html)).count(f"{MAIN_LETTERING}?v={digest}"), 1)
        self.assertNotIn(f'"{MAIN_LETTERING}"', html)
        # 다른 그림 주소에는 지문을 붙이지 않는다.
        self.assertEqual(sum("?v=" in src for src in image_addresses(parse_page(html))), 1)

        with patch.object(web_main, "read_prepared_images", return_value={}):
            html = call_app(create_app(), "GET", "/", allow_wait=True).text()
        self.assertEqual(image_addresses(parse_page(html)).count(MAIN_LETTERING), 1)
        self.assertFalse(any("?v=" in src for src in image_addresses(parse_page(html))))

    def test_light_logo_addresses_are_fingerprinted_only_when_prepared(self):
        png = b"fictional light logo bytes"
        digest = sha256(png).hexdigest()
        with patch.object(web_main, "read_prepared_images",
                          return_value={"kumoh-signature-light.png": png}):
            html = call_app(create_app(), "GET", "/", allow_wait=True).text()
        # 상단 띠와 로그인 카드, 두 자리 모두 같은 지문이 붙는다.
        self.assertEqual(image_addresses(parse_page(html)).count(f"{LIGHT_LOGO}?v={digest}"), 2)
        self.assertNotIn(f'"{LIGHT_LOGO}"', html)
        self.assertEqual(sum("?v=" in src for src in image_addresses(parse_page(html))), 2)

        with patch.object(web_main, "read_prepared_images", return_value={}):
            html = call_app(create_app(), "GET", "/", allow_wait=True).text()
        self.assertEqual(image_addresses(parse_page(html)).count(LIGHT_LOGO), 2)
        self.assertFalse(any("?v=" in src for src in image_addresses(parse_page(html))))

    def test_image_fingerprint_depends_on_content_and_leaves_other_addresses(self):
        html = ('<img src="/chat-assets/main-lettering.png" alt="">'
                '<img src="/chat-assets/main-lettering.png.bak" alt="">'
                '<img src="/chat-assets/title-lettering.png" alt="">')
        first = web_main.fingerprint_prepared_images(html, {"main-lettering.png": b"fictional one"})
        second = web_main.fingerprint_prepared_images(html, {"main-lettering.png": b"fictional two"})
        self.assertNotEqual(first, second)
        for result, content in ((first, b"fictional one"), (second, b"fictional two")):
            self.assertIn(f'"{MAIN_LETTERING}?v={sha256(content).hexdigest()}"', result)
            self.assertEqual(result.count("?v="), 1)
            self.assertIn('"/chat-assets/main-lettering.png.bak"', result)
            self.assertIn('"/chat-assets/title-lettering.png"', result)
        # 준비된 그림이 없거나 화면에 주소가 없으면 그대로 돌려주고 멈추지 않는다.
        self.assertEqual(web_main.fingerprint_prepared_images(html, {}), html)
        self.assertEqual(web_main.fingerprint_prepared_images("", {"main-lettering.png": b"fictional"}), "")

    def test_missing_or_unreadable_lettering_does_not_stop_startup(self):
        self.assertEqual(web_main.FINGERPRINTED_IMAGES,
                         ("main-lettering.png", "kumoh-signature-light.png",
                          "title-lettering-en.png", "main-lettering-en.png",
                          "brand-lettering.png", "brand-lettering-en.png",
                          "title-lettering-zh.png", "main-lettering-zh.png", "brand-lettering-zh.png"))
        real_read = Path.read_bytes
        target = CHAT_WEB_DIR / "assets" / "main-lettering.png"
        for failure in (FileNotFoundError(2, "fictional missing"), PermissionError(13, "fictional denied")):
            with self.subTest(failure=type(failure).__name__):
                asked = []

                def read(path):
                    if path.name == "main-lettering.png":
                        asked.append(path)
                        raise failure
                    return real_read(path)

                with patch.object(Path, "read_bytes", autospec=True, side_effect=read):
                    self.assertEqual(web_main.read_prepared_images(), {})
                    application = create_app()
                self.assertEqual(asked, [target, target])
                page = call_app(application, "GET", "/", allow_wait=True)
                self.assertEqual(page.status, 200)
                self.assertIn(f'src="{MAIN_LETTERING}"', page.text())
                with patch.object(Path, "is_file", return_value=False):
                    image = call_app(application, "GET", MAIN_LETTERING, allow_wait=True)
                self.assertEqual(image.status, 404)
                self.assertEqual(image.headers["cache-control"], "no-cache")

    def test_prepared_lettering_bytes_are_read_from_the_assets_folder(self):
        real_read = Path.read_bytes

        asked = []

        def read(path):
            if path.name in web_main.FINGERPRINTED_IMAGES:
                asked.append(path)
                return f"fictional {path.name}".encode()
            return real_read(path)

        with patch.object(Path, "read_bytes", autospec=True, side_effect=read):
            self.assertEqual(web_main.read_prepared_images(),
                             {"main-lettering.png": b"fictional main-lettering.png",
                              "kumoh-signature-light.png": b"fictional kumoh-signature-light.png",
                              "title-lettering-en.png": b"fictional title-lettering-en.png",
                              "main-lettering-en.png": b"fictional main-lettering-en.png",
                              "brand-lettering.png": b"fictional brand-lettering.png",
                              "brand-lettering-en.png": b"fictional brand-lettering-en.png",
                              "title-lettering-zh.png": b"fictional title-lettering-zh.png",
                              "main-lettering-zh.png": b"fictional main-lettering-zh.png",
                              "brand-lettering-zh.png": b"fictional brand-lettering-zh.png"})
        self.assertEqual(asked, [CHAT_WEB_DIR / "assets" / name for name in web_main.FINGERPRINTED_IMAGES])

    def test_language_letterings_are_served_as_png_and_missing_file_is_404(self):
        served = []

        def memory_response(path, *, media_type, headers):
            served.append(path.name)
            return web_main.Response(content=f"fictional {path.name}".encode(),
                                     media_type=media_type, headers=headers)

        for name in LANGUAGE_LETTERING_NAMES:
            with self.subTest(name=name):
                with patch.object(Path, "is_file", return_value=False):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                self.assertEqual(response.status, 404)
                self.assertEqual(response.headers["cache-control"], "no-cache")
                with (
                    patch.object(Path, "is_file", return_value=True),
                    patch.object(web_main, "FileResponse", side_effect=memory_response),
                ):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["content-type"], "image/png")
                self.assertEqual(response.body, f"fictional {name}".encode())
                self.assertEqual(response.headers["cache-control"], "no-cache")
        self.assertEqual(served, list(LANGUAGE_LETTERING_NAMES))

    def test_language_lettering_addresses_are_fingerprinted_only_when_prepared(self):
        prepared = {name: f"fictional {name} bytes".encode() for name in LANGUAGE_LETTERING_NAMES}

        def lettering_attrs(html):
            images = {node["attrs"].get("src"): node["attrs"]
                      for node in parse_page(html).elements if node["tag"] == "img"}
            return [images[src].get(attribute) for src, attribute, _ in LANGUAGE_LETTERINGS]

        with patch.object(web_main, "read_prepared_images", return_value=prepared):
            html = call_app(create_app(), "GET", "/", allow_wait=True).text()
        # 그림마다 제 내용의 지문이 붙는다. 기본 그림 주소는 준비되지 않았으니 그대로다.
        self.assertEqual(lettering_attrs(html),
                         [f"{address}?v={sha256(prepared[address.rsplit('/', 1)[1]]).hexdigest()}"
                          for _, _, address in LANGUAGE_LETTERINGS])
        for _, _, address in LANGUAGE_LETTERINGS:
            self.assertNotIn(f'"{address}"', html)
        self.assertEqual(image_addresses(parse_page(html)).count(TITLE_LETTERING), 1)
        self.assertEqual(image_addresses(parse_page(html)).count(MAIN_LETTERING), 1)
        self.assertFalse(any("?v=" in src for src in image_addresses(parse_page(html))))

        with patch.object(web_main, "read_prepared_images", return_value={}):
            html = call_app(create_app(), "GET", "/", allow_wait=True).text()
        self.assertEqual(lettering_attrs(html), [address for _, _, address in LANGUAGE_LETTERINGS])
        self.assertFalse(any("?v=" in src for src in image_addresses(parse_page(html))))

    def test_language_lettering_names_are_served_and_fingerprinted(self):
        page = parse_page(read_index())
        found = [(node["attrs"].get("src"), name, value)
                 for node in page.elements if node["tag"] == "img"
                 for name, value in node["attrs"].items() if name.startswith("data-lettering-")]
        self.assertEqual(sorted(found), sorted(LANGUAGE_LETTERINGS))
        for _, _, address in found:
            with self.subTest(address=address):
                self.assertTrue(address.startswith("/chat-assets/"))
                name = address.rsplit("/", 1)[1]
                self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES.get(name), "image/png")
                self.assertIn(name, web_main.FINGERPRINTED_IMAGES)

    def test_chinese_letterings_match_the_preparation_script(self):
        # 중국어 그림(2026-12-22)은 배포 준비가 그리는 이름과 화면이 부르는 이름이 같아야 한다.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        try:
            import prepare_brand_assets
        finally:
            sys.path.pop(0)
        drawn = {title.name for title in prepare_brand_assets.TITLE_IMAGES}
        for _, name, address in LANGUAGE_LETTERINGS:
            with self.subTest(address=address):
                self.assertIn(address.rsplit("/", 1)[1], drawn)
        self.assertEqual(read_index().count("data-lettering-zh="), 3)

    def test_language_pills_sit_by_theme_pills_on_both_screens(self):
        # 이슈 #116: 기본 드롭다운(select) 없이 지구본·현재 언어·꺾쇠 알약 두 개가 같은 메뉴를 연다.
        page = parse_page(read_index())
        self.assertFalse([node for node in page.elements if node["tag"] == "select"])
        login = by_id(page, "login-lang-button")
        header = by_id(page, "lang-button")
        settings = by_class(page, "login-lang")
        masthead = by_id(page, "login-screen")["children"][0]
        self.assertEqual(masthead["tag"], "header")
        self.assertIn("masthead", masthead["attrs"].get("class", "").split())
        inner, = masthead["children"]
        self.assertIn("masthead-inner", inner["attrs"].get("class", "").split())
        brand, login_settings = inner["children"]
        self.assertNotEqual(brand["tag"], "h1")
        self.assertIn("brand", brand["attrs"].get("class", "").split())
        # 서비스 이름은 글씨 그림 자리와, 그림을 받지 못했을 때 보이는 같은 글자다.
        brand_lettering, brand_name = brand["children"]
        self.assertEqual((brand_lettering["tag"], brand_lettering["attrs"].get("class")), ("span", "brand-lettering"))
        self.assertIn("data-brand-slot", brand_lettering["attrs"])
        self.assertIn("hidden", brand_lettering["attrs"])
        lettering_image, = brand_lettering["children"]
        self.assertEqual(lettering_image["attrs"], {"src": BRAND_LETTERING, "alt": "금오공대 학사 안내",
                                                    "data-lettering-en": "/chat-assets/brand-lettering-en.png",
                                                    "data-lettering-zh": "/chat-assets/brand-lettering-zh.png"})
        self.assertIn("brand-name", brand_name["attrs"].get("class", "").split())
        self.assertEqual(brand_name["text"].strip(), lettering_image["attrs"]["alt"])
        main_brand = next(node for node in page.elements if node["tag"] == "h1"
                          and "brand" in node["attrs"].get("class", "").split())
        self.assertEqual(brand_name["text"].strip(), main_brand["children"][-1]["text"].strip())
        self.assertIs(login_settings, settings)
        self.assertEqual(settings["attrs"].get("role"), "group")
        self.assertEqual(settings["attrs"].get("aria-label"), "화면 설정")
        self.assertEqual(child_ids(settings), ["login-lang-button", "login-theme-button"])
        self.assertIs(settings["children"][0], login)
        main_settings = by_id(page, "main-display-settings")
        self.assertEqual((main_settings["attrs"].get("role"), main_settings["attrs"].get("aria-label")), ("group", "화면 설정"))
        self.assertEqual(child_ids(main_settings), ["lang-button", "theme-button"])
        # 가이드 모드 버튼은 사용법 안내(#guide-tour)를 여는 버튼이다. 닫힌 채 시작한다. 안에는 직접 그린 학사모 SVG 하나만 있다.
        # 2026-12-10부터 메인 머리글에 있었다. 2026-12-20부터 화면 설정 묶음(언어·테마)도 입력 줄 아래에서 머리글로 옮겼다(저장소 소유자 요청).
        # 2026-12-22부터 사용법은 머리글 밖, 배경 멈춤 버튼처럼 화면 왼쪽 위 구석이다(저장소 소유자 요청). 머리글 버튼은 새 대화, 화면 설정, 계정 순서다.
        guide = by_id(page, "guide-button")
        actions = by_class(page, "masthead-actions")
        self.assertEqual([child["attrs"].get("id") or child["attrs"].get("class") for child in actions["children"]],
                         ["reset", "main-display-settings", "demo-account"])
        self.assertIs(main_settings["parent"], actions)
        self.assertIsNone(next_sibling(by_class(page, "demo-account")))
        self.assertIsNone(next_sibling(by_class(page, "composer-meta")))
        # 버튼은 메인 화면의 직접 자식으로, 메인 머리글 바로 뒤, 제목 앞에 있다.
        self.assertIs(guide["parent"], by_id(page, "main-screen"))
        masthead = actions["parent"]["parent"]
        self.assertEqual(masthead["tag"], "header")
        self.assertIs(next_sibling(masthead), guide)
        self.assertIn("main-welcome", next_sibling(guide)["attrs"].get("class", "").split())
        self.assertEqual((guide["tag"], guide["attrs"].get("type")), ("button", "button"))
        self.assertEqual(guide["attrs"].get("class", "").split(), ["corner-guide"])
        self.assertEqual(guide["attrs"].get("aria-haspopup"), "dialog")
        self.assertEqual(guide["attrs"].get("aria-expanded"), "false")
        self.assertEqual(guide["attrs"].get("aria-controls"), "guide-tour")
        self.assertEqual(guide["attrs"].get("aria-label"), "사용법 안내")
        self.assertNotIn("aria-pressed", guide["attrs"])
        self.assertEqual([child["tag"] for child in guide["children"]], ["svg"])
        self.assertEqual(guide["children"][0]["attrs"].get("aria-hidden"), "true")
        # 사용법 안내는 숨긴 채 시작한다. 밝게 남길 자리와 대화 상자 카드가 차례로 들어 있다.
        tour = by_id(page, "guide-tour")
        self.assertIn("hidden", tour["attrs"])
        self.assertEqual(child_ids(tour), ["guide-spot", "guide-card"])
        # 뒤 화면 전체를 멈추려면 안내 층이 메인 화면의 직접 자식이어야 한다. 바닥 바로 앞에 둔다.
        self.assertIs(tour["parent"], by_id(page, "main-screen"))
        self.assertIs(next_sibling(tour), by_id(page, "main-site-footer"))
        card = by_id(page, "guide-card")
        self.assertEqual((card["attrs"].get("role"), card["attrs"].get("aria-modal")), ("dialog", "true"))
        self.assertEqual((card["attrs"].get("aria-labelledby"), card["attrs"].get("aria-describedby")), ("guide-title", "guide-text"))
        self.assertIs(main_settings["children"][0], header)
        self.assertIs(next_sibling(header), by_id(page, "theme-button"))
        for button in (login, header):
            with self.subTest(button=button["attrs"]["id"]):
                attrs = button["attrs"]
                self.assertEqual((button["tag"], attrs.get("type")), ("button", "button"))
                self.assertEqual(attrs.get("class", "").split(), ["lang-pill", "band-button"])
                self.assertEqual(attrs.get("aria-haspopup"), "menu")
                self.assertEqual(attrs.get("aria-expanded"), "false")
                self.assertEqual(attrs.get("aria-label"), "언어 / Language: 한국어")
                self.assertNotIn("aria-controls", attrs)
                self.assertNotIn("data-action", attrs)
                globe, label, chevron = button["children"]
                self.assertEqual((globe["tag"], globe["attrs"].get("class"), globe["attrs"].get("aria-hidden")),
                                 ("svg", "lang-pill-globe band-icon", "true"))
                self.assertEqual((label["tag"], label["attrs"].get("class"), label["text"]),
                                 ("span", "lang-pill-label", "한국어"))
                self.assertEqual((chevron["tag"], chevron["attrs"].get("class"), chevron["attrs"].get("aria-hidden")),
                                 ("svg", "lang-pill-chevron", "true"))
        # 첫 화면은 한국어 문서다. 다른 언어는 chat.js가 html lang과 함께 바꾼다.
        self.assertIn('<html lang="ko">', read_index())

    def test_page_has_no_folding_box_hint_line_or_style_attribute(self):
        html = call_app(app, "GET", "/", allow_wait=True).text()
        page = parse_page(html)

        self.assertTrue(page.elements)
        tags = {node["tag"] for node in page.elements}
        for banned in ("details", "summary", "dialog"):
            self.assertNotIn(banned, tags)
        for node in page.elements:
            self.assertNotIn("style", node["attrs"])
            self.assertNotIn("empty-hint", (node["attrs"].get("class") or "").split())
        self.assertNotIn("empty-hint", html)

        # 접는 상자가 없으므로 스크립트도 여닫는 속성을 건드리지 않는다.
        script = call_app(app, "GET", "/chat-assets/chat.js", allow_wait=True)
        self.assertEqual(script.status, 200)
        self.assertNotIn("topics.open", script.text())

    def test_fingerprints_depend_on_each_content(self):
        html = '/chat-assets/chat.css /chat-assets/chat.js'
        first = fingerprint_chat_assets(html, b'fictional css', b'fictional js')
        second = fingerprint_chat_assets(html, b'changed css', b'fictional js')
        self.assertNotEqual(first.split()[0], second.split()[0])
        self.assertEqual(first.split()[1], second.split()[1])
        third = fingerprint_chat_assets(html, b'fictional css', b'changed js')
        self.assertNotEqual(first.split()[1], third.split()[1])

    def test_invalid_asset_references_fail_at_startup(self):
        for html in ('', '/chat-assets/chat.css', '/chat-assets/chat.js',
                     '/chat-assets/chat.css /chat-assets/chat.js /chat-assets/chat.css',
                     '/chat-assets/chat.css /chat-assets/chat.js /chat-assets/chat.js'):
            with self.subTest(html=html), patch.object(Path, 'read_text', return_value=html):
                with self.assertRaises(ValueError):
                    create_app()

    def test_composer_fingerprints_require_both_address_and_file(self):
        base_html = (
            '<link rel="stylesheet" href="/chat-assets/chat.css">'
            '<script src="/chat-assets/chat.js"></script>'
            f'<div data-techmo-layout="{web_main.TECHMO_LAYOUT_SLOT}"></div>'
        )
        tags = {
            "composer.css": '<link rel="stylesheet" href="/chat-assets/composer.css">',
            "question-picks.js": '<script src="/chat-assets/question-picks.js"></script>',
            "handwriting.css": '<link rel="stylesheet" href="/chat-assets/handwriting.css">',
            "handwriting.js": '<script src="/chat-assets/handwriting.js"></script>',
        }
        files = {name: f"fictional {name}".encode() for name in tags}
        index_path = CHAT_WEB_DIR / "index.html"
        real_read_text = Path.read_text
        real_read_bytes = Path.read_bytes

        def read_text(path, **kwargs):
            if path == index_path:
                return source
            return real_read_text(path, **kwargs)

        def read_bytes(path):
            if path.name in tags:
                self.assertEqual(path.parent, CHAT_WEB_DIR / "assets")
                if path.name not in prepared:
                    raise FileNotFoundError(path.name)
                return prepared[path.name]
            return real_read_bytes(path)

        cases = (
            ("no addresses", "", files),
            ("missing files", "".join(tags.values()), {}),
            ("both files", "".join(tags.values()), files),
            ("only CSS file", "".join(tags.values()), {"composer.css": files["composer.css"]}),
            ("only JS file", "".join(tags.values()), {"question-picks.js": files["question-picks.js"]}),
        )
        with (
            patch.object(Path, "read_text", autospec=True, side_effect=read_text),
            patch.object(Path, "read_bytes", autospec=True, side_effect=read_bytes),
        ):
            for case, tag_html, prepared in cases:
                with self.subTest(case=case):
                    source = base_html + tag_html
                    page = call_app(create_app(), "GET", "/", allow_wait=True)
                    self.assertEqual(page.status, 200)
                    html = page.text()
                    for name, tag in tags.items():
                        address = f"/chat-assets/{name}"
                        if tag not in tag_html:
                            self.assertNotIn(address, html)
                        elif name in prepared:
                            versioned = f"{address}?v={sha256(prepared[name]).hexdigest()}"
                            self.assertIn(tag.replace(address, versioned), html)
                            self.assertNotIn(tag, html)
                        else:
                            self.assertIn(tag, html)

            prepared = {}
            for name, tag in tags.items():
                address = f"/chat-assets/{name}"
                for suffix in ("", "?v=old", "#old"):
                    with self.subTest(duplicate=name, suffix=suffix):
                        source = base_html + tag + tag.replace(address, address + suffix)
                        with self.assertRaisesRegex(ValueError, re.escape(name)):
                            create_app()

    def test_techmo_layout_is_injected_once_into_the_pet_dock(self):
        raw = read_index()
        # 자리는 #pet-dock 여는 태그의 맨 끝에 한 번만 있다.
        self.assertEqual(raw.count(web_main.TECHMO_LAYOUT_SLOT), 1)
        self.assertIn('<div class="pet-dock" id="pet-dock" data-pose="guide" data-state="idle" '
                      'data-techmo-layout="__TECHMO_LAYOUT__">', raw)

        layout_text = (CHAT_WEB_DIR / web_main.TECHMO_LAYOUT_FILE).read_text(encoding="utf-8").strip()
        self.assertEqual(layout_text, TECHMO_LAYOUT_TEXT)
        html = call_app(app, "GET", "/", allow_wait=True).text()
        self.assertNotIn(web_main.TECHMO_LAYOUT_SLOT, html)
        # 따옴표를 바꿔 넣었으므로 속성 값이 중간에 끊기지 않는다.
        self.assertEqual(html.count(f'data-techmo-layout="{escape(layout_text, quote=True)}">'), 1)
        self.assertEqual(html.count("data-techmo-layout"), 1)
        dock = by_id(parse_page(html), "pet-dock")
        # 브라우저가 읽는 값은 파일의 글과 같다.
        self.assertEqual(dock["attrs"]["data-techmo-layout"], layout_text)
        self.assertEqual(json.loads(dock["attrs"]["data-techmo-layout"]), {
            "version": 1, "cell": 192, "columns": 8,
            "motions": [{"name": "idle", "frames": 8}, {"name": "guide", "frames": 6},
                        {"name": "celebrate", "frames": 8}, {"name": "quiet", "frames": 4},
                        {"name": "drag", "frames": 6}],
        })
        # 기존 속성과 중첩 구조는 그대로다.
        self.assertEqual((dock["attrs"]["class"], dock["attrs"]["data-pose"], dock["attrs"]["data-state"]),
                         ("pet-dock", "guide", "idle"))
        self.assertEqual([(child["tag"], child["attrs"].get("class")) for child in dock["children"]],
                         [("p", "pet-says"), ("button", "pet")])

    def test_campus_caption_sits_outside_the_hidden_backdrop_with_one_pause_button(self):
        # 이슈 #128: 캡션은 낭독기에서 숨긴 배경 묶음 밖, 그 바로 뒤에 있고 버튼만 읽힌다.
        page = parse_page(read_index())
        backdrop = by_class(page, "campus-backdrop")
        self.assertEqual(backdrop["attrs"].get("aria-hidden"), "true")
        self.assertEqual([child["attrs"].get("id") or child["attrs"].get("class") for child in backdrop["children"]],
                         ["campus-canvas", "campus-overlay"])
        caption = by_id(page, "campus-caption")
        self.assertIs(next_sibling(backdrop), caption)
        self.assertEqual((caption["tag"], caption["attrs"].get("class")), ("div", "campus-caption"))
        self.assertIn("hidden", caption["attrs"])
        text, button = caption["children"]
        self.assertEqual((text["attrs"].get("class"), text["attrs"].get("aria-hidden")), ("campus-caption-text", "true"))
        self.assertEqual(child_ids(text), ["campus-name", "campus-progress"])
        self.assertEqual(button["attrs"], {"type": "button", "id": "campus-motion-toggle",
                                           "aria-pressed": "false", "aria-label": "배경 움직임 일시정지"})
        icons = button["children"]
        self.assertEqual([(icon["tag"], icon["attrs"].get("class"), icon["attrs"].get("aria-hidden")) for icon in icons],
                         [("svg", "motion-icon motion-icon-pause", "true"), ("svg", "motion-icon motion-icon-play", "true")])

    def test_pet_bubble_tail_is_one_decorative_svg_outside_the_spoken_line(self):
        page = parse_page(read_index())
        bubble = by_class(page, "pet-says")
        self.assertEqual([(child["tag"], child["attrs"].get("id") or child["attrs"].get("class")) for child in bubble["children"]],
                         [("span", "pet-line"), ("span", "pet-dots"), ("svg", "pet-tail")])
        tail = bubble["children"][2]
        self.assertEqual((tail["attrs"].get("aria-hidden"), tail["attrs"].get("focusable")), ("true", "false"))
        self.assertEqual([path["attrs"].get("class") for path in tail["children"]], ["pet-tail-fill", "pet-tail-line"])
        self.assertEqual(by_id(page, "pet-line")["children"], [])

    def test_pet_button_is_named_for_starting_a_new_conversation(self):
        html = call_app(app, "GET", "/", allow_wait=True).text()
        pet = by_id(parse_page(html), "pet")
        self.assertEqual((pet["tag"], pet["attrs"].get("type")), ("button", "button"))
        self.assertEqual(pet["attrs"].get("aria-label"), "아이오와 새 대화")
        self.assertEqual(html.count('aria-label="아이오와 새 대화"'), 1)
        self.assertNotIn("테크모에게 묻기", html)
        # 버튼은 새 대화를, 그림은 캐릭터를 가리킨다.
        image, floater = pet["children"]
        self.assertEqual(image["attrs"], {"src": "/chat-assets/techmo-sprite.png", "alt": "테크모",
                                          "width": "960", "height": "192"})
        self.assertEqual(floater["attrs"].get("class"), "pet-float")
        self.assertNotIn("data-action", pet["attrs"])

    def test_layout_text_is_escaped_as_an_attribute_value(self):
        layout = TECHMO_LAYOUT_TEXT
        result = web_main.inject_techmo_layout('<i data-x="__TECHMO_LAYOUT__">', layout + "\n")
        self.assertEqual(result, '<i data-x="' + layout.replace('"', "&quot;") + '">')
        self.assertNotIn('"version"', result)
        self.assertEqual(unescape(result), f'<i data-x="{layout}">')

    def test_missing_or_doubled_layout_slot_stops_startup(self):
        layout = TECHMO_LAYOUT_TEXT
        for html in ("", "<p></p>", "__TECHMO_LAYOUT__ __TECHMO_LAYOUT__"):
            with self.subTest(html=html), self.assertRaises(ValueError):
                web_main.inject_techmo_layout(html, layout)
        # 실제 시작 경로에서도 멈춘다. 화면 파일만 가상 내용으로 바꾼다.
        real_read = Path.read_text
        raw = read_index()

        def without_slot(path, *args, **kwargs):
            text = real_read(path, *args, **kwargs)
            return text.replace(' data-techmo-layout="__TECHMO_LAYOUT__"', "") if path.name == "index.html" else text

        def with_two_slots(path, *args, **kwargs):
            text = real_read(path, *args, **kwargs)
            return text + "<!-- __TECHMO_LAYOUT__ -->" if path.name == "index.html" else text

        for reader in (without_slot, with_two_slots):
            with self.subTest(reader=reader.__name__):
                with patch.object(Path, "read_text", autospec=True, side_effect=reader):
                    with self.assertRaises(ValueError):
                        create_app()
        self.assertEqual(read_index(), raw)

    def test_broken_layout_file_stops_startup(self):
        good = TECHMO_LAYOUT_TEXT
        self.assertEqual(web_main.parse_techmo_layout(good)["columns"], 8)
        broken = (
            "", "not json", "[]", "null",
            good.replace('"version":1', '"version":2'),
            good.replace('"version":1', '"version":true'),
            good.replace('"cell":192', '"cell":0'),
            good.replace('"cell":192', '"cell":-192'),
            good.replace('"cell":192', '"cell":192.5'),
            good.replace('"columns":8', '"columns":"8"'),
            # 프레임 수가 한 줄의 칸 수를 넘는다.
            good.replace('"columns":8', '"columns":7'),
            good.replace('"frames":4', '"frames":0'),
            good.replace('"frames":4', '"frames":9'),
            good.replace('"frames":4', '"frames":"4"'),
            # 이름이 겹치거나 비었다.
            good.replace('"name":"guide"', '"name":"idle"'),
            good.replace('"name":"guide"', '"name":""'),
            good.replace('"name":"guide"', '"name":7'),
            good.replace('"motions":[', '"other":['),
            good.replace('"version":1,', '"version":1,"extra":1,'),
            good.replace('{"name":"idle","frames":8}', '{"name":"idle","frames":8,"extra":1}'),
            good.replace('{"name":"idle","frames":8}', '"idle"'),
            '{"version":1,"cell":192,"columns":8,"motions":[]}',
            '{"version":1,"cell":192,"columns":8,"motions":{}}',
        )
        for text in broken:
            with self.subTest(text=text[:48]):
                self.assertNotEqual(text, good)
                with self.assertRaises(ValueError):
                    web_main.parse_techmo_layout(text)
                with self.assertRaises(ValueError):
                    web_main.inject_techmo_layout("__TECHMO_LAYOUT__", text)
        real_read = Path.read_text

        def read(path, *args, **kwargs):
            if path.name == web_main.TECHMO_LAYOUT_FILE:
                return broken[4]
            return real_read(path, *args, **kwargs)

        with patch.object(Path, "read_text", autospec=True, side_effect=read):
            with self.assertRaises(ValueError):
                create_app()

    def test_layout_file_is_not_served_and_page_headers_are_unchanged(self):
        self.assertNotIn(web_main.TECHMO_LAYOUT_FILE, web_main.CHAT_WEB_MEDIA_TYPES)
        # 내주는 JSON은 캠퍼스 지도의 윤곽 자료 하나뿐이다. 배치 파일은 여전히 내주지 않는다.
        self.assertEqual([name for name in web_main.CHAT_WEB_MEDIA_TYPES if name.endswith(".json")],
                         ["campus-map-data.json"])
        # 허용 목록에 없는 이름은 디스크를 보지 않고 404로 답한다.
        with patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")):
            for name in (web_main.TECHMO_LAYOUT_FILE, "techmo-layout.json", "TECHMO_LAYOUT.JSON"):
                with self.subTest(name=name):
                    response = call_app(app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)
                    self.assertEqual(response.headers["cache-control"], "no-cache")
        page = call_app(app, "GET", "/", allow_wait=True)
        self.assertEqual(page.headers["content-security-policy"],
                         "default-src 'self'; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'self'")
        self.assertEqual(page.headers["x-content-type-options"], "nosniff")
        self.assertEqual(page.headers["cache-control"], "no-cache")
        # 문서 안 style 속성과 <style>, 문서 안 스크립트는 여전히 없다.
        parsed = parse_page(page.text())
        for node in parsed.elements:
            self.assertNotIn("style", node["attrs"])
            self.assertNotEqual(node["tag"], "style")
            if node["tag"] == "script":
                self.assertIn("src", node["attrs"])
                self.assertEqual(node["text"].strip(), "")

    def test_asset_routes_serve_the_chat_styles_and_script(self):
        assets = {
            "/chat-assets/chat.css": {"text/css"},
            "/chat-assets/chat.js": {"text/javascript", "application/javascript"},
        }
        for path, media_types in assets.items():
            with self.subTest(path=path):
                response = call_app(app, "GET", path, allow_wait=True)

                self.assertEqual(response.status, 200)
                self.assertIn(response.headers["content-type"].split(";")[0], media_types)
                self.assertTrue(response.body)
                self.assertEqual(response.headers['cache-control'], 'no-cache')

    def test_composer_assets_have_media_types_and_missing_files_return_404(self):
        media_types = {"composer.css": "text/css", "question-picks.js": "text/javascript", "handwriting.css": "text/css", "handwriting.js": "text/javascript"}
        for name, media_type in media_types.items():
            with self.subTest(name=name):
                self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[name], media_type)
                address = f"/chat-assets/{name}"
                content = f"fictional {name}".encode()

                def memory_response(path, *, media_type, headers):
                    return web_main.Response(content, media_type=media_type, headers=headers)

                with (
                    patch.object(Path, "is_file", return_value=True),
                    patch.object(web_main, "FileResponse", side_effect=memory_response) as file_response,
                ):
                    response = call_app(app, "GET", address, allow_wait=True)
                file_response.assert_called_once_with(
                    CHAT_WEB_DIR / "assets" / name,
                    media_type=media_type,
                    headers={"Cache-Control": "no-cache"},
                )
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["content-type"].split(";")[0], media_type)
                self.assertEqual(response.headers["cache-control"], "no-cache")
                self.assertEqual(response.body, content)
                with patch.object(Path, "is_file", return_value=False):
                    missing = call_app(app, "GET", address, allow_wait=True)
                self.assertEqual(missing.status, 404)
                self.assertEqual(missing.headers["cache-control"], "no-cache")

    def test_site_logo_files_are_served_with_their_media_types_and_missing_files_are_404(self):
        # 바닥 띠 카드의 사이트 로고 여섯 파일(원본과 어두운 카드용 밝은 판). 배포 준비 때 생기므로 없을 수 있다.
        self.assertEqual({name: media_type for name, media_type in web_main.CHAT_WEB_MEDIA_TYPES.items()
                          if name.startswith("site-")}, SITE_LOGO_MEDIA_TYPES)
        # SVG로 내주는 것은 직접 그린 탭 그림과 도서관 로고 두 장뿐이다.
        self.assertEqual(sorted(name for name, media_type in web_main.CHAT_WEB_MEDIA_TYPES.items()
                                if media_type == "image/svg+xml"),
                         ["favicon.svg", "site-library-light.svg", "site-library.svg"])
        for name, media_type in SITE_LOGO_MEDIA_TYPES.items():
            with self.subTest(name=name):
                address = f"/chat-assets/{name}"
                content = f"fictional {name}".encode()

                def memory_response(path, *, media_type, headers):
                    return web_main.Response(content, media_type=media_type, headers=headers)

                with (
                    patch.object(Path, "is_file", return_value=True),
                    patch.object(web_main, "FileResponse", side_effect=memory_response) as file_response,
                ):
                    response = call_app(app, "GET", address, allow_wait=True)
                # 다른 그림과 같은 폴더에서 같은 응답 헤더(다시 확인하라는 지시 하나)로 내준다.
                file_response.assert_called_once_with(
                    CHAT_WEB_DIR / "assets" / name,
                    media_type=media_type,
                    headers={"Cache-Control": "no-cache"},
                )
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["content-type"].split(";")[0], media_type)
                self.assertEqual(response.headers["cache-control"], "no-cache")
                self.assertEqual(response.body, content)
                with patch.object(Path, "is_file", return_value=False):
                    missing = call_app(app, "GET", address, allow_wait=True)
                self.assertEqual(missing.status, 404)
                self.assertEqual(missing.headers["cache-control"], "no-cache")
        # 주소는 화면 문서가 아니라 chat.js의 목록에 있다. 그래서 문서의 그림 주소에 붙이는 지문 목록에는 넣지 않고,
        # 처음 화면의 그림 목록(test_screen_requests_exactly_these_images_in_order)도 그대로다.
        self.assertFalse(set(SITE_LOGO_MEDIA_TYPES) & set(web_main.FINGERPRINTED_IMAGES))
        self.assertNotIn("/chat-assets/site-", read_index())
        # 이름이 비슷한 다른 파일은 디스크를 보지 않고 404로 답한다.
        with patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")):
            for name in ("site-lms.png", "site-library.png", "site-onekit.svg", "site-biskit-dark.png",
                         "SITE-ONEKIT.PNG", "site-library-light.svg.png"):
                with self.subTest(name=name):
                    self.assertEqual(call_app(app, "GET", f"/chat-assets/{name}", allow_wait=True).status, 404)

    def test_quick_link_cards_start_with_the_four_logo_sites_and_request_only_served_images(self):
        # 카드 목록은 chat.js에 있다. 제 로고가 있는 네 사이트가 앞이고(저장소 소유자 요청 2026-12-21), 나머지는 LMS부터 예전 순서다.
        script = (CHAT_WEB_DIR / "assets" / "chat.js").read_text(encoding="utf-8")
        start = script.index("const quickLinks = [")
        block = script[start:script.index("];", start)]
        entries = re.findall(
            r'\{ name: "([^"]+)", href: "(https://[^"]+)", icon: "[a-z]+"'
            r'(?:,\s+logo: \{ original: "([^"]+)", reversed: "([^"]+)", width: \d+, height: \d+(, tall: true)? \})?'
            r'(?:, external: true)? \}', block)
        self.assertEqual(len(entries), block.count("{ name:"))
        self.assertEqual([name for name, *_ in entries], [
            "학교 홈페이지", "포털(Onekit)", "BISKIT", "도서관", "학습관리시스템(LMS)", "생활관(기숙사)", "학사일정",
            "학생식당 식단", "기숙사 식단", "웹메일", "학생상담센터", "국제교류·어학교육", "교내 전화번호", "에브리타임"])
        # 사이드바의 작은 링크 세 개와 이름·주소·순서가 같은 앞의 세 장.
        self.assertEqual(tuple((name, href) for name, href, *_ in entries[:3]), CAMPUS_SITES)
        self.assertEqual([(name, original, light) for name, _, original, light, _ in entries if original], [
            ("학교 홈페이지", ORIGINAL_LOGO, LIGHT_LOGO),
            ("포털(Onekit)", "/chat-assets/site-onekit.png", "/chat-assets/site-onekit-light.png"),
            ("BISKIT", "/chat-assets/site-biskit.png", "/chat-assets/site-biskit-light.png"),
            ("도서관", "/chat-assets/site-library.svg", "/chat-assets/site-library-light.svg"),
        ])
        for name, _, original, light, _ in entries[:4]:
            with self.subTest(name=name):
                # 두 장은 같은 형식이고 서버의 허용 목록에 있다. 한쪽만 내주면 다른 테마에서 카드가 빈다.
                served = [web_main.CHAT_WEB_MEDIA_TYPES.get(address.removeprefix("/chat-assets/"))
                          for address in (original, light)]
                self.assertIn(served, (["image/png"] * 2, ["image/svg+xml"] * 2))
        # 로고가 없는 열 장은 그림을 요청하지 않는다.
        self.assertEqual([original for _, _, original, _, _ in entries[4:]], [""] * 10)
        # 다른 로고보다 크게 그리라는 표시(tall: true)는 BISKIT 한 장에만 있다. 표어와 시스템 이름이 함께 든 그림이다.
        self.assertEqual([name for name, *_, tall in entries if tall], ["BISKIT"])
        self.assertEqual(block.count("tall:"), 1)

    def test_rich_text_script_and_tab_icon_are_served_and_fingerprinted_once_each(self):
        # 답변 서식 묶음, 관련 공지 묶음, 학생 기록 화면 네 파일, 힌디어 화면 글, 탭 그림. 화면의 주소마다 그 파일 내용의 지문이 붙는다.
        media_types = {"rich-text.js": "text/javascript", "related-notices.js": "text/javascript",
                       "student-record.js": "text/javascript", "lang-hi.js": "text/javascript", "student.css": "text/css",
                       "student-panel.js": "text/javascript", "student-ring.js": "text/javascript",
                       "favicon.svg": "image/svg+xml"}
        self.assertEqual(web_main.PAGE_EXTRA_ASSETS, tuple(media_types))
        raw = read_index()
        page = call_app(app, "GET", "/", allow_wait=True).text()
        for name, media_type in media_types.items():
            with self.subTest(name=name):
                self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[name], media_type)
                address = f"/chat-assets/{name}"
                self.assertEqual(raw.count(address), 1)
                content = (CHAT_WEB_DIR / "assets" / name).read_bytes()
                self.assertEqual(page.count(address), 1)
                self.assertEqual(page.count(f"{address}?v={sha256(content).hexdigest()}"), 1)
                response = call_app(app, "GET", address, allow_wait=True)
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["content-type"].split(";")[0], media_type)
                self.assertEqual(response.headers["cache-control"], "no-cache")
                self.assertEqual(response.body, content)
                with patch.object(Path, "is_file", return_value=False):
                    self.assertEqual(call_app(app, "GET", address, allow_wait=True).status, 404)
        # 서식, 관련 공지, 학생 기록 묶음은 chat.js보다 먼저 받는다. 저장한 대화를 읽을 때부터 쓰기 때문이다.
        # 힌디어 글도 먼저 받는다. chat.js가 시작할 때 언어 목록에 넣는다.
        # 오른쪽 판과 둥근 메뉴는 chat.js의 이름을 쓰므로 그 뒤에, 판이 먼저 오게 받는다. 탭 그림은 같은 출처의 SVG 하나다.
        scripts = ["rich-text.js", "related-notices.js", "student-record.js", "lang-hi.js", "chat.js", "student-panel.js", "student-ring.js"]
        order = [raw.index(f'<script src="/chat-assets/{name}" defer></script>') for name in scripts]
        self.assertEqual(order, sorted(order))
        self.assertEqual(raw.count('<link rel="stylesheet" href="/chat-assets/student.css">'), 1)
        self.assertEqual(raw.count('<link rel="icon" type="image/svg+xml" href="/chat-assets/favicon.svg">'), 1)
        # 탭 그림은 도형만 담는다. 스크립트·바깥 주소·글꼴·다른 그림을 넣지 않는다.
        icon = (CHAT_WEB_DIR / "assets" / "favicon.svg").read_text(encoding="utf-8")
        self.assertTrue(icon.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'))
        for banned in ("<script", "href", "url(", "<image", "<foreignObject", "<text", "style", "font"):
            self.assertNotIn(banned, icon)
        # 같은 주소가 두 번 있으면 시작을 멈춘다.
        for name in media_types:
            with self.assertRaisesRegex(ValueError, re.escape(name)):
                web_main.fingerprint_optional_assets(
                    f'"/chat-assets/{name}" "/chat-assets/{name}?v=old"', web_main.PAGE_EXTRA_ASSETS)

    def test_campus_map_assets_are_served_and_fingerprinted_once_each(self):
        # 캠퍼스 지도는 스타일, 스크립트 넷(CPU로 그리기, 말풍선 자리 고르기, 식단, 지도), 지도 자료 여섯 파일이다.
        # 화면의 주소마다 그 파일 내용의 지문이 붙는다.
        media_types = {"campus-map.css": "text/css", "campus-map-soft.js": "text/javascript",
                       "campus-map-seats.js": "text/javascript", "campus-map-menus.js": "text/javascript",
                       "campus-map.js": "text/javascript",
                       "campus-map-data.json": "application/json"}
        self.assertEqual(web_main.CAMPUS_MAP_ASSETS, tuple(media_types))
        raw = read_index()
        page = call_app(app, "GET", "/", allow_wait=True).text()
        for name, media_type in media_types.items():
            with self.subTest(name=name):
                self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[name], media_type)
                address = f"/chat-assets/{name}"
                self.assertEqual(raw.count(address), 1)
                content = (CHAT_WEB_DIR / "assets" / name).read_bytes()
                versioned = f"{address}?v={sha256(content).hexdigest()}"
                self.assertEqual(page.count(address), 1)
                self.assertEqual(page.count(versioned), 1)
                response = call_app(app, "GET", address, allow_wait=True)
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["content-type"].split(";")[0], media_type)
                self.assertEqual(response.headers["cache-control"], "no-cache")
                self.assertEqual(response.body, content)
                with patch.object(Path, "is_file", return_value=False):
                    self.assertEqual(call_app(app, "GET", address, allow_wait=True).status, 404)
        # 지도 자료 주소는 지도 묶음의 data-map-src에 있고, 스크립트가 그 값을 그대로 받는다.
        data = (CHAT_WEB_DIR / "assets" / "campus-map-data.json").read_bytes()
        self.assertIn(f'id="campus-map" aria-labelledby="campus-map-title" '
                      f'data-map-src="/chat-assets/campus-map-data.json?v={sha256(data).hexdigest()}" hidden>', page)
        self.assertIn("© OpenStreetMap contributors", json.loads(data)["attribution"])
        # 스크립트 주소가 지도 자료 주소의 앞머리가 되면 지문이 엉뚱한 곳에 붙는다. 이름을 그렇게 짓지 않는다.
        for name in media_types:
            self.assertEqual([other for other in media_types if other != name and other.startswith(name)], [])
        # 같은 주소가 두 번 있으면 시작을 멈추고, 화면에 주소가 없으면 그대로 둔다.
        for name in media_types:
            with self.subTest(duplicate=name):
                with self.assertRaisesRegex(ValueError, re.escape(name)):
                    web_main.fingerprint_campus_map(f'"/chat-assets/{name}" "/chat-assets/{name}?v=old"')
        self.assertEqual(web_main.fingerprint_campus_map("<p>지도 없는 화면</p>"), "<p>지도 없는 화면</p>")
        # 파일이 아직 없으면 주소를 그대로 둔다(빠른 실행 링과 같은 규칙).
        with patch.object(Path, "read_bytes", side_effect=FileNotFoundError("가상")):
            self.assertEqual(web_main.fingerprint_campus_map('<link href="/chat-assets/campus-map.css">'),
                             '<link href="/chat-assets/campus-map.css">')

    def test_campus_map_section_sits_below_the_feature_cards_on_the_home_screen(self):
        # 캠퍼스 지도 묶음은 첫 화면(#empty) 안, 기능 카드 묶음 바로 다음에 숨긴 채 놓인다.
        parsed = parse_page(read_index())
        by_id = {node["attrs"]["id"]: node for node in parsed.elements if "id" in node["attrs"]}
        section = by_id["campus-map"]
        self.assertEqual(section["tag"], "section")
        self.assertIn("hidden", section["attrs"])
        self.assertEqual(section["attrs"]["aria-labelledby"], "campus-map-title")
        self.assertEqual(by_id["campus-map-title"]["tag"], "h3")
        canvas = by_id["campus-map-canvas"]
        self.assertEqual((canvas["tag"], canvas["attrs"]["role"], canvas["attrs"]["tabindex"]), ("canvas", "img", "0"))
        self.assertTrue(canvas["attrs"]["aria-label"].strip())
        self.assertIn(canvas["attrs"]["aria-describedby"], by_id)
        self.assertEqual(by_id["campus-map-status"]["attrs"]["role"], "status")
        self.assertIn("hidden", by_id["campus-map-sheet"]["attrs"])
        self.assertIn("hidden", by_id["campus-map-list"]["attrs"])
        raw = read_index()
        landing = raw[raw.index('<div id="empty"'):raw.index("<noscript>")]
        self.assertLess(landing.index('id="feature-cards"'), landing.index('id="campus-map"'))
        self.assertLess(landing.index('id="panel-campus"'), landing.index('id="campus-map"'))
        # 출처 표기(ODbL)는 지도 묶음 안의 보이는 글이다.
        credit = raw[raw.index('id="campus-map-credit"'):]
        credit = credit[:credit.index("</p>")]
        self.assertIn('<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">'
                      "© OpenStreetMap contributors", credit)
        self.assertIn("SRTM 30 m", credit)

    def test_only_the_handwriting_window_calls_the_handwriting_endpoint(self):
        # 손글씨 창(handwriting.js)은 저장소 소유자 요청으로 2027-01-01에 다시 넣었다. 서버 주소를 부르는 곳은 이 파일 하나다.
        # 서버 주소 POST /api/v1/handwriting의 계약은 test_handwriting.py가 본다. 앱도 이 주소를 쓴다.
        window = (CHAT_WEB_DIR / "assets/handwriting.js").read_text(encoding="utf-8")
        self.assertEqual(window.count('fetch("/api/v1/handwriting"'), 1)
        for name in ("index.html", "assets/chat.js", "assets/chat.css", "assets/question-picks.js", "assets/composer.css",
                     "assets/student-record.js", "assets/student-panel.js", "assets/student-ring.js", "assets/student.css",
                     "assets/lang-hi.js"):
            with self.subTest(file=name):
                served = (CHAT_WEB_DIR / name).read_text(encoding="utf-8")
                self.assertNotIn("/api/v1/handwriting", served)
        routes = {(route.path, method) for route in app.routes for method in getattr(route, "methods", None) or ()}
        self.assertIn(("/api/v1/handwriting", "POST"), routes)

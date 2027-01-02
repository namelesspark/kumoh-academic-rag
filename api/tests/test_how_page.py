"""`/how` 화면 시험: 답이 나오는 일곱 걸음을 입체 모형으로 보여 주는 화면을 서버가 제대로 내주는지 본다.

화면의 글귀와 움직임은 자주 바뀐다. 그래서 글귀나 스크립트의 속은 보지 않고 뼈대만 본다.

- 첫 화면과 같은 응답 헤더 세 개가 붙는가. 첫째가 보안 정책이다(CSP, Content Security Policy).
- 그 보안 정책이 막는 것이 화면에 없는가. 문서 안에 적은 스타일·스크립트, `style` 속성, `on…` 속성, 바깥 주소다.
- 스타일·스크립트 주소에 파일 내용의 지문이 붙는가.
- 화면의 파일이 없어도 첫 화면과 다른 주소는 그대로 열리는가.
- 스크립트가 찾는 요소가 문서에 다 있는가. 일곱 걸음이 칸과 글 목록으로 다 있는가.

스크립트의 문법과, 모형을 그릴 수 없는 기기에서 글 목록으로 넘어가는지는 `api/tests/web/how_page.test.mjs`가 본다.

실행(저장소 맨 위 폴더):
    python -B -m unittest discover -s api/tests -p "test_how_page.py"
"""

from contextlib import contextmanager
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from app import main as web_main
from asgi_harness import call_app

WEB = Path(web_main.CHAT_WEB_DIR)
HOW_HTML = WEB / web_main.HOW_PAGE_FILE
HOW_CSS = WEB / "assets" / "how.css"
HOW_JS = WEB / "assets" / "how.js"
MEDIA_TYPES = {"how.css": "text/css", "how.js": "text/javascript"}
# 첫 화면(`index.html`)의 탭 그림 줄. `/how`도 글자까지 같은 줄을 쓴다.
ICON_LINK = '<link rel="icon" type="image/svg+xml" href="/chat-assets/favicon.svg">'
# 화면에 붙는 응답 헤더. 상수를 가져다 쓰지 않고 글자로 적어, 상수가 바뀌면 이 시험이 알게 한다.
PAGE_HEADERS = {
    "content-security-policy": "default-src 'self'; object-src 'none'; base-uri 'none'; "
                               "frame-ancestors 'none'; form-action 'self'",
    "x-content-type-options": "nosniff",
    "cache-control": "no-cache",
}
# 바깥 주소: `http://`나 `https://`가 들었거나 `//`로 시작하는 주소.
OUTSIDE = re.compile(r"https?://|(?:^|[\s,(=;])//[^\s/]", re.IGNORECASE)
# 선으로 이루어진 그림(SVG) 같은 태그 묶음에 붙이는 이름(XML 이름공간). `http://`로 시작하지만 이름일 뿐이고,
# 브라우저가 이 주소를 읽어 오지 않는다. 그래서 이것만 바깥 주소로 세지 않는다.
XML_NAME = re.compile(r"http://www\.w3\.org/[^\s\"'`)]*")


class Elements(HTMLParser):
    """문서의 요소를 순서대로 모은다. 요소마다 이름, 속성, 바로 안에 든 글, 자기를 담은 요소를 남긴다."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.found, self._open = [], []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "text": "", "parent": self._open[-1] if self._open else None}
        self.found.append(node)
        if tag not in self.VOID:
            self._open.append(node)

    def handle_startendtag(self, tag, attrs):
        self.found.append({"tag": tag, "attrs": dict(attrs), "text": "", "parent": self._open[-1] if self._open else None})

    def handle_endtag(self, tag):
        for position in range(len(self._open) - 1, -1, -1):
            if self._open[position]["tag"] == tag:
                del self._open[position:]
                return

    def handle_data(self, data):
        if self._open:
            self._open[-1]["text"] += data

    def named(self, tag):
        return [node for node in self.found if node["tag"] == tag]

    @staticmethod
    def inside(node, element_id):
        """이 요소가 그 id를 가진 요소 안에 들어 있는가."""
        outer = node["parent"]
        while outer is not None:
            if outer["attrs"].get("id") == element_id:
                return True
            outer = outer["parent"]
        return False


@contextmanager
def files_read_as(changes):
    """적어 준 파일만 다른 내용으로 읽히거나 읽기에 실패하게 한다. 나머지 파일은 그대로 읽는다.

    `changes`는 {파일 위치: 글·바이트 또는 예외}다.
    """
    real_text, real_bytes = Path.read_text, Path.read_bytes

    def read(real):
        def reader(path, *args, **kwargs):
            if path not in changes:
                return real(path, *args, **kwargs)
            if isinstance(changes[path], Exception):
                raise changes[path]
            return changes[path]
        return reader

    with (
        patch.object(Path, "read_text", autospec=True, side_effect=read(real_text)),
        patch.object(Path, "read_bytes", autospec=True, side_effect=read(real_bytes)),
    ):
        yield


def get(application, path):
    return call_app(application, "GET", path, allow_wait=True)


class HowPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.response = get(web_main.app, "/how")
        cls.html = cls.response.text()
        cls.elements = Elements(cls.html)

    def test_the_page_opens_with_the_same_headers_as_the_first_screen(self):
        self.assertEqual(self.response.status, 200)
        self.assertEqual(self.response.headers["content-type"].split(";")[0], "text/html")
        first_screen = get(web_main.app, "/")
        for name, value in PAGE_HEADERS.items():
            with self.subTest(header=name):
                self.assertEqual(self.response.headers[name], value)
                self.assertEqual(first_screen.headers[name], value)
        # 첫 화면과 이 화면은 같은 상수 하나를 쓴다. 한쪽만 느슨해지지 않는다.
        self.assertEqual({name.lower(): value for name, value in web_main.PAGE_HEADERS.items()}, PAGE_HEADERS)

    def test_the_page_is_a_korean_document_with_a_title(self):
        html_tags = self.elements.named("html")
        self.assertEqual(len(html_tags), 1)
        self.assertEqual(html_tags[0]["attrs"].get("lang"), "ko")
        titles = self.elements.named("title")
        self.assertEqual(len(titles), 1)
        self.assertTrue(titles[0]["text"].strip())

    def test_the_page_has_nothing_the_security_policy_blocks(self):
        self.assertTrue(self.elements.found)
        # 문서 안에 적은 스타일은 없다.
        self.assertEqual(self.elements.named("style"), [])
        # 스크립트는 같은 서버의 파일로만 받고, 태그 안에는 아무것도 적지 않는다.
        scripts = self.elements.named("script")
        self.assertTrue(scripts)
        for script in scripts:
            self.assertIn("src", script["attrs"])
            self.assertEqual(script["text"].strip(), "")
        for node in self.elements.found:
            for name, value in node["attrs"].items():
                with self.subTest(tag=node["tag"], attribute=name):
                    self.assertNotEqual(name, "style")
                    self.assertFalse(name.startswith("on"), "on…으로 시작하는 속성은 보안 정책이 막는다")
                    if name == "xmlns" or name.startswith("xmlns:"):
                        value = XML_NAME.sub("", value or "")
                    self.assertIsNone(OUTSIDE.search(value or ""), "바깥 주소")
                    self.assertNotIn("javascript:", (value or "").lower())
        # 다른 문서나 프로그램을 끼워 넣는 태그와, 주소의 기준을 바꾸는 태그는 쓰지 않는다.
        for tag in ("iframe", "object", "embed", "base"):
            with self.subTest(tag=tag):
                self.assertEqual(self.elements.named(tag), [])

    def test_the_page_links_back_to_the_first_screen(self):
        # 모형을 본 사람이 바로 물어볼 수 있게 첫 화면으로 가는 링크가 하나 있다. 링크는 모두 이 서버 안의 주소다.
        links = [node["attrs"].get("href", "") for node in self.elements.named("a")]
        self.assertEqual(links.count("/"), 1)
        for address in links:
            with self.subTest(address=address):
                self.assertTrue(address.startswith("/") and not address.startswith("//"))

    def test_every_file_the_page_asks_for_is_one_the_server_gives(self):
        asked = [node["attrs"].get("src") for node in self.elements.named("script")]
        asked += [node["attrs"].get("href") for node in self.elements.named("link")]
        asked += [node["attrs"]["src"] for node in self.elements.found
                  if node["tag"] in ("img", "source", "video", "audio", "iframe", "embed") and "src" in node["attrs"]]
        self.assertTrue(asked)
        for address in asked:
            with self.subTest(address=address):
                self.assertTrue(address.startswith("/chat-assets/"))
                name = address.removeprefix("/chat-assets/").split("?")[0]
                self.assertIn(name, web_main.CHAT_WEB_MEDIA_TYPES)
                self.assertEqual(get(web_main.app, address.split("?")[0]).status, 200)

    def test_style_and_script_addresses_carry_the_fingerprint_of_their_content(self):
        raw = HOW_HTML.read_text(encoding="utf-8")
        self.assertEqual(web_main.HOW_PAGE_ASSETS, tuple(MEDIA_TYPES))
        for name in MEDIA_TYPES:
            with self.subTest(name=name):
                address = f"/chat-assets/{name}"
                content = (WEB / "assets" / name).read_bytes()
                self.assertEqual(raw.count(address), 1)
                self.assertEqual(self.html.count(address), 1)
                self.assertEqual(self.html.count(f"{address}?v="), 1)
                self.assertEqual(self.html.count(f"{address}?v={sha256(content).hexdigest()}"), 1)
        # 탭 그림은 첫 화면과 같은 줄, 같은 규칙이다. 주소에 그림 내용의 지문이 붙는다.
        self.assertEqual(raw.count(ICON_LINK), 1)
        self.assertEqual((WEB / "index.html").read_text(encoding="utf-8").count(ICON_LINK), 1)
        icon = sha256((WEB / "assets" / "favicon.svg").read_bytes()).hexdigest()
        self.assertEqual(self.html.count("/chat-assets/favicon.svg"), 1)
        self.assertEqual(self.html.count(f"/chat-assets/favicon.svg?v={icon}"), 1)

    def test_a_fingerprint_changes_only_with_its_own_file(self):
        with files_read_as({HOW_CSS: b"another style"}):
            page = get(web_main.create_app(), "/how").text()
        self.assertEqual(page.count(f"/chat-assets/how.css?v={sha256(b'another style').hexdigest()}"), 1)
        self.assertEqual(page.count(f"/chat-assets/how.js?v={sha256(HOW_JS.read_bytes()).hexdigest()}"), 1)

    def test_the_two_files_are_served_with_their_media_types(self):
        for name, media_type in MEDIA_TYPES.items():
            with self.subTest(name=name):
                self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[name], media_type)
                response = get(web_main.app, f"/chat-assets/{name}")
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["content-type"].split(";")[0], media_type)
                self.assertEqual(response.headers["cache-control"], "no-cache")
                self.assertEqual(response.body, (WEB / "assets" / name).read_bytes())
                with patch.object(Path, "is_file", return_value=False):
                    missing = get(web_main.app, f"/chat-assets/{name}")
                self.assertEqual(missing.status, 404)
                self.assertEqual(missing.headers["cache-control"], "no-cache")
        # 화면의 문서는 `/how`로만 내준다. 파일 주소로는 내주지 않는다.
        with patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")):
            self.assertEqual(get(web_main.app, f"/chat-assets/{web_main.HOW_PAGE_FILE}").status, 404)

    def test_the_style_and_script_reach_nothing_outside_this_server(self):
        style = HOW_CSS.read_text(encoding="utf-8")
        script = HOW_JS.read_text(encoding="utf-8")
        for name, text in (("how.css", style), ("how.js", script)):
            with self.subTest(name=name):
                self.assertTrue(text.strip())
                self.assertIsNone(re.search(r"https?://", XML_NAME.sub("", text), re.IGNORECASE), "바깥 주소")
        # 스타일이 다른 스타일 파일을 끌어오거나, 바깥 주소나 글자로 적은 그림(data:)을 읽지 않는다. 보안 정책이 막는다.
        self.assertNotIn("@import", style.lower())
        self.assertIsNone(re.search(r"url\(\s*[\"']?(?://|data:)", style, re.IGNORECASE))
        # 스크립트는 글자를 코드로 바꿔 돌리지 않는다. 보안 정책이 막는다.
        self.assertIsNone(re.search(r"\beval\s*\(", script))
        self.assertIsNone(re.search(r"\bnew\s+Function\b", script))
        self.assertIsNone(re.search(r"[\"'`]//[^\s\"'`/]", script), "//로 시작하는 주소")
        # 글자로 적은 그림이나 파일(data:, blob:)도 주소로 쓰지 않는다. 따옴표 바로 뒤에서 시작하는 것만 본다.
        self.assertIsNone(re.search(r"[\"'`]\s*(?:data|blob):", script, re.IGNORECASE), "data: · blob: 주소")
        # 스크립트는 글자로 스타일이나 HTML을 넣지 않는다. 보안 정책이 그렇게 넣은 스타일을 막아, 모양이 조용히 빠진다.
        # 모양은 `요소.style.이름 = 값`이나 class로만 바꾼다. 글자를 코드로 돌리는 타이머도 쓰지 않는다.
        blocked_ways = (
            r"setAttribute\(\s*[\"'`]style", r"createElement\(\s*[\"'`]style",
            r"\b(?:innerHTML|outerHTML|insertAdjacentHTML)\b", r"document\.write",
            r"\bset(?:Timeout|Interval)\(\s*[\"'`]",
        )
        for blocked in blocked_ways:
            with self.subTest(blocked=blocked):
                self.assertIsNone(re.search(blocked, script))
        # 이 화면의 스크립트는 `/api/v1` 주소를 부르지 않는다(web/docs/UI_NOTES.md). 서버에 묻는 도구의 이름이 스크립트에 없다.
        for asking in (r"\bfetch\s*\(", "XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "/api/", r"\bimport\s*\("):
            with self.subTest(asking=asking):
                self.assertIsNone(re.search(asking, script))

    def test_the_document_has_every_element_the_script_looks_for(self):
        # 스크립트는 시작하자마자 문서의 요소를 id와 class로 찾아 쓴다. 하나라도 없으면 거기서 멈춰 빈 화면만 남는다.
        script = HOW_JS.read_text(encoding="utf-8")
        ids = set(re.findall(r"""\$\(\s*["'`]([^"'`]+)["'`]\s*\)""", script))
        classes = set(re.findall(r"""querySelector(?:All)?\(\s*["'`]\.([\w-]+)["'`]\s*\)""", script))
        # 찾는 방법이 바뀌어 하나도 못 찾으면 아무것도 보지 않고 지나간다. 그때는 이 시험을 함께 고친다.
        self.assertGreaterEqual(len(ids), 15)
        self.assertGreaterEqual(len(classes), 3)
        in_page_ids = {node["attrs"].get("id") for node in self.elements.found}
        in_page_classes = {name for node in self.elements.found for name in (node["attrs"].get("class") or "").split()}
        self.assertEqual(ids - in_page_ids, set())
        self.assertEqual(classes - in_page_classes, set())
        # 같은 id가 두 번 있으면 스크립트는 앞의 것만 찾는다.
        named = [node["attrs"]["id"] for node in self.elements.found if node["attrs"].get("id")]
        self.assertEqual(len(named), len(set(named)))

    def test_the_seven_steps_are_there_as_buttons_and_as_plain_text(self):
        # 걸음 칸은 일곱 개이고 차례대로 1~7이다. 스크립트는 칸의 `data-n`으로 걸음을 고른다.
        cells = [node for node in self.elements.named("button") if "cell" in (node["attrs"].get("class") or "").split()]
        self.assertEqual([node["attrs"].get("data-n") for node in cells], [str(number) for number in range(1, 8)])
        # 모형을 그릴 수 없는 기기와 화면을 읽어 주는 도구는 글 목록을 본다.
        plain = [node for node in self.elements.found if node["attrs"].get("id") == "plain"]
        self.assertEqual(len(plain), 1)
        # 스타일은 class `plain`으로 목록을 숨기고 `.nogl .plain`으로 보이게 한다. `nogl`은 id가 `stage`인 요소에 붙는다.
        # 그래서 목록은 그 class를 달고 그 요소 바로 안에 있어야 한다. 아니면 그릴 수 없는 기기에 제목만 남는다.
        # (조작 줄 같은 다른 상자 안에 들어가면 그 상자와 함께 숨는다.)
        self.assertIn("plain", (plain[0]["attrs"].get("class") or "").split())
        self.assertEqual((plain[0]["parent"] or {"attrs": {}})["attrs"].get("id"), "stage")
        # 목록은 일곱 줄이고, 줄마다 이름 하나와 설명이 있다. 이름은 서로 다르다.
        lines = [node for node in self.elements.named("li") if self.elements.inside(node, "plain")]
        self.assertEqual(len(lines), 7)
        names = []
        for line in lines:
            in_line = [node for node in self.elements.named("strong") if node["parent"] is line]
            self.assertEqual(len(in_line), 1)
            names.append(in_line[0]["text"].strip())
            self.assertTrue(line["text"].strip(), "설명이 없는 줄")
        self.assertTrue(all(names))
        self.assertEqual(len(set(names)), 7)

    def test_the_first_screen_does_not_load_the_page_files(self):
        first_screen = get(web_main.app, "/").text()
        for name in MEDIA_TYPES:
            self.assertNotIn(f"/chat-assets/{name}", first_screen)

    def test_the_page_is_not_in_the_api_document(self):
        # 자동 설명서(OpenAPI)는 `/api/v1` 주소만 적는다. 화면은 첫 화면처럼 적지 않는다.
        self.assertNotIn("/how", web_main.app.openapi()["paths"])

    def test_the_site_opens_even_without_the_page_files(self):
        # 이 화면은 곁가지다. 세 파일 가운데 하나가 없거나 열리지 않아도 `/how`만 404이고, 첫 화면과 다른 주소는 그대로다.
        first_screen = get(web_main.app, "/").text()
        for path in (HOW_HTML, HOW_CSS, HOW_JS):
            for failure in (FileNotFoundError(2, "fictional missing"), PermissionError(13, "fictional denied")):
                with self.subTest(file=path.name, failure=type(failure).__name__):
                    with files_read_as({path: failure}):
                        self.assertIsNone(web_main.read_how_page())
                        application = web_main.create_app()
                    missing = get(application, "/how")
                    self.assertEqual(missing.status, 404)
                    self.assertEqual(missing.headers["cache-control"], "no-cache")
                    page = get(application, "/")
                    self.assertEqual(page.status, 200)
                    self.assertEqual(page.text(), first_screen)
                    self.assertEqual(get(application, "/api/v1/health").status, 200)

    def test_a_wrongly_built_page_stops_startup(self):
        # 파일은 다 있는데 화면에 스타일·스크립트 주소가 정확히 한 번씩 있지 않으면, 첫 화면의 두 파일과 같이 시작을 멈춘다.
        raw = HOW_HTML.read_text(encoding="utf-8")
        css, script = "/chat-assets/how.css", "/chat-assets/how.js"
        cases = {
            "스타일 주소 없음": (raw.replace(css, "/chat-assets/other.css"), "how.css"),
            "스크립트 주소 없음": (raw.replace(script, "/chat-assets/other.js"), "how.js"),
            "스타일 주소 두 번": (raw + f"<!-- {css} -->", "how.css"),
            "스크립트 주소 두 번": (raw + f"<!-- {script}?v=old -->", "how.js"),
            "탭 그림 주소 두 번": (raw + f"<!-- {ICON_LINK} -->", "favicon.svg"),
        }
        for case, (text, name) in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(text, raw)
                with files_read_as({HOW_HTML: text}):
                    with self.assertRaisesRegex(ValueError, re.escape(name)):
                        web_main.read_how_page()
                    with self.assertRaisesRegex(ValueError, re.escape(name)):
                        web_main.create_app()
        # 문서의 글자가 UTF-8(글자를 저장하는 방식)이 아니어도 시작을 멈춘다. 파일이 없는 것과 달리 잘못 만든 파일이다.
        not_utf8 = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "fictional")
        with files_read_as({HOW_HTML: not_utf8}):
            with self.assertRaises(UnicodeDecodeError):
                web_main.read_how_page()
            with self.assertRaises(UnicodeDecodeError):
                web_main.create_app()
        # 탭 그림 줄은 없어도 된다. 첫 화면에서도 없어도 되는 파일이다.
        with files_read_as({HOW_HTML: raw.replace(ICON_LINK, "")}):
            self.assertEqual(get(web_main.create_app(), "/how").status, 200)


if __name__ == "__main__":
    unittest.main()

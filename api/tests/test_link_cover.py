"""링크 표지 시험: 카카오톡 같은 곳에 사이트 주소를 보내면 뜨는 카드의 제목, 소개, 그림.

카드를 만드는 서버는 화면 스크립트를 돌리지 않고 첫 HTML의 `<meta>`만 읽는다. 그래서 여기서도 서버가 내주는 HTML만 본다.
"""

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from PIL import Image

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from app import main as web_main
from asgi_harness import call_app

SITE = "https://kumoh-campus.onrender.com"
ASSETS = Path(web_main.CHAT_WEB_DIR) / "assets"
COVER = ASSETS / web_main.LINK_COVER
KAKAO_LIMIT = 5 * 1024 * 1024  # 카카오톡이 받는 그림의 크기 한도


class Head(HTMLParser):
    """`<head>`의 제목과 `<meta>`를 모은다. 같은 이름이 두 번 나오면 둘 다 남긴다."""

    def __init__(self, text):
        super().__init__()
        self.meta, self.title, self._in_title, self._done = {}, "", False, False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if self._done:
            return
        attrs = dict(attrs)
        self._in_title = tag == "title"
        name = attrs.get("property") or attrs.get("name")
        if tag == "meta" and name:
            self.meta.setdefault(name, []).append(attrs.get("content"))

    def handle_endtag(self, tag):
        self._in_title = False
        self._done = self._done or tag == "head"

    def handle_data(self, data):
        if self._in_title:
            self.title += data


class LinkCoverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = call_app(web_main.app, "GET", "/", allow_wait=True).text()
        cls.head = Head(cls.page)

    def one(self, name):
        values = self.head.meta.get(name, [])
        self.assertEqual(len(values), 1, name)
        self.assertTrue(values[0].strip(), name)
        return values[0]

    def cover_reads(self, result):
        """표지 파일만 다른 내용으로 읽히거나 읽기에 실패하게 한다. 나머지 파일은 그대로 읽는다."""
        real = Path.read_bytes

        def read_bytes(path):
            if path != COVER:
                return real(path)
            if isinstance(result, Exception):
                raise result
            return result

        return patch.object(Path, "read_bytes", autospec=True, side_effect=read_bytes)

    def test_the_card_says_what_the_page_is_in_one_line(self):
        # 카드 제목은 브라우저 탭 제목과 같다. 소개는 검색 결과에 쓰는 글과 같은 한 문장이다.
        self.assertEqual(self.one("og:title"), self.head.title)
        self.assertEqual(self.one("og:description"), self.one("description"))
        self.assertLessEqual(len(self.one("og:description")), 40)
        self.assertEqual(self.one("og:type"), "website")
        self.assertEqual(self.one("og:locale"), "ko_KR")
        self.assertEqual(self.one("og:site_name"), "아이오")
        self.assertEqual(self.one("twitter:card"), "summary_large_image")

    def test_the_addresses_are_complete_and_open_the_real_site(self):
        # 카드를 만드는 서버는 「/chat-assets/…」처럼 앞이 잘린 주소를 풀지 못할 수 있다.
        self.assertEqual(self.one("og:url"), SITE + "/")
        image = urlsplit(self.one("og:image"))
        self.assertEqual(f"{image.scheme}://{image.netloc}", SITE)
        self.assertEqual(image.path, f"/chat-assets/{web_main.LINK_COVER}")

    def test_the_picture_address_changes_with_the_picture(self):
        # 카카오톡은 그림을 주소로 기억한다. 그림이 바뀌면 지문이 바뀌어야 새 그림을 읽어 간다.
        self.assertEqual(urlsplit(self.one("og:image")).query, f"v={sha256(COVER.read_bytes()).hexdigest()}")
        with self.cover_reads(b"another picture"):
            head = Head(call_app(web_main.create_app(), "GET", "/", allow_wait=True).text())
        self.assertEqual(urlsplit(head.meta["og:image"][0]).query, f"v={sha256(b'another picture').hexdigest()}")

    def test_the_site_opens_even_without_the_cover(self):
        # 표지는 카드에만 쓰는 그림이다. 이 파일이 없다고 사이트가 켜지지 않으면 안 된다.
        with self.cover_reads(FileNotFoundError(web_main.LINK_COVER)):
            page = call_app(web_main.create_app(), "GET", "/", allow_wait=True)
        self.assertEqual(page.status, 200)
        self.assertEqual(Head(page.text()).meta["og:image"], [f"{SITE}/chat-assets/{web_main.LINK_COVER}"])
        self.assertEqual(web_main.fingerprint_link_cover("<p>표지 주소가 없는 화면</p>"), "<p>표지 주소가 없는 화면</p>")

    def test_the_picture_is_served_and_has_the_size_the_page_says(self):
        response = call_app(web_main.app, "GET", f"/chat-assets/{web_main.LINK_COVER}", allow_wait=True)
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers["content-type"], self.one("og:image:type"))
        self.assertEqual(response.body, COVER.read_bytes())
        self.assertLess(len(response.body), KAKAO_LIMIT)
        # 화면을 여는 데 쓰는 그림은 아니지만, 휴대전화 데이터로도 카드가 바로 뜨게 300KB를 넘기지 않는다.
        self.assertLess(len(response.body), 300 * 1024)
        with Image.open(COVER) as picture:
            self.assertEqual(picture.format, "JPEG")
            self.assertEqual(picture.size, (int(self.one("og:image:width")), int(self.one("og:image:height"))))
            # 카카오톡 카드의 그림 자리는 가로가 세로의 두 배다. 비율이 다르면 가장자리가 잘린다.
            self.assertEqual(picture.width, picture.height * 2)

    def test_the_cover_is_not_drawn_on_the_page_itself(self):
        # 표지는 카드에만 쓴다. 화면을 여는 사람이 이 그림까지 받게 하지 않는다.
        self.assertEqual(self.page.count(web_main.LINK_COVER), 1)
        for name in ("chat.css", "chat.js", "campus-map.css", "campus-map.js"):
            self.assertNotIn(web_main.LINK_COVER, (ASSETS / name).read_text(encoding="utf-8"), name)

    def test_the_source_files_of_the_cover_stay_in_the_repository_and_are_not_served(self):
        # 글이나 그림을 다시 고칠 수 있게 원본을 남긴다. 지도에서 온 그림이므로 출처도 원본에 적혀 있다.
        art = Path(web_main.CHAT_WEB_DIR) / "art"
        source = (art / "link-cover.html").read_text(encoding="utf-8")
        self.assertIn("© OpenStreetMap contributors", source)
        for name in ("link-cover-map.jpg", "../assets/title-lettering.png", "../assets/kumoh-signature-light.png"):
            self.assertIn(name, source)
        self.assertTrue((art / "link-cover-map.jpg").is_file())
        with patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")):
            for name in ("link-cover.html", "link-cover-map.jpg", "link-cover.png"):
                self.assertEqual(call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True).status, 404, name)


if __name__ == "__main__":
    unittest.main()

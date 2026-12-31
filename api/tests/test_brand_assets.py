"""가상 그림과 응답만으로 그림 준비와 제공을 확인함.

저장소에 보관한 테크모 동작 시트는 한 테스트가 읽기만 해서 지문과 크기를 본다.
저장소에 보관한 공식 로고와 캠퍼스 사진도 TestStoredSources가 읽기만 한다.
저장소에 보관한 교내 사이트 로고 세 장도 읽기만 한다(TestSiteLogoSources, TestSiteLogoLight, TestSiteLogoPreparation).
"""

from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from app import main as web_main
from asgi_harness import call_app
from api.scripts import prepare_brand_assets as assets

BRAND_NAMES = ("kumoh-signature.png", "techmo-sprite.png")
SPRITE_NAME = "techmo-sprite.png"
# 이슈 #107의 밝은 로고. 같은 공식 로고를 받아 배포 준비 때 바꿔 그린다.
LIGHT_LOGO_NAME = "kumoh-signature-light.png"
SERVED_PNG_NAMES = (*BRAND_NAMES, LIGHT_LOGO_NAME)
# 공식 그림을 잘라 만들던 낱장 자세 그림. 화면이 쓰지 않아 만들지도 내주지도 않는다.
RETIRED_POSE_NAMES = ("techmo-basic.png", "techmo-quiet.png", "techmo-guide.png",
                      "techmo-celebrate.png")
RETIRED_TECHMO_URL = "https://www.kumoh.ac.kr/_res/ko/img/sub01/img_character_pc.jpg"
# 이슈 #95에 적은 저장소 그림의 지문.
SPRITE_HASH = "8c514828197766d281f0eb60a9f6af5d015f4c44a5a4cc3bee1a7754133258af"


def image_bytes(size, image_format="PNG", mode="RGB"):
    output = BytesIO()
    Image.new(mode, size, "white").save(output, format=image_format)
    return output.getvalue()


def sheet_bytes(size=(1536, 960), mode="RGBA"):
    """투명 바탕에 사각형 하나만 그린 가상 동작 시트. 실제 테크모 그림과 관계없다."""
    image = Image.new(mode, size)
    ImageDraw.Draw(image).rectangle((40, 40, 150, 180), fill="red")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


SHEET = sheet_bytes()


def run_prepare(*, sheet=SHEET, site_logos=(), **arguments):
    """준비 스크립트를 가상 시트로 돌린다. 저장소 그림 대신 `sheet`와 그 지문을 쓴다.

    읽기 함수를 따로 넘기면 그 함수를 쓴다. 지문은 그대로 `sheet`의 것이다.
    교내 사이트 로고는 `site_logos`로 넘긴 것만 준비한다. 넘기지 않으면 한 장도 준비하지 않는다.
    사이트 로고의 준비는 TestSiteLogoPreparation이 맡는다.
    """
    arguments.setdefault("sprite_reader", lambda: sheet)
    with (
        patch.object(assets, "TECHMO_SPRITE_HASH", sha256(sheet).hexdigest()),
        patch.object(assets, "SITE_LOGOS", site_logos),
    ):
        return assets.main(**arguments)


def archive_bytes(png):
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("wrong-name.png", image_bytes((1, 1)))
        archive.writestr("한글이름에_의존하지_않음.png", png)
    return output.getvalue()


class FakeResponse(BytesIO):
    def __init__(self, data, *, headers=None, url=assets.LOGO_URL):
        super().__init__(data)
        self.headers = headers or {}
        self.url = url

    def geturl(self):
        return self.url


def photo_bytes(color, size=(1920, 280), image_format="JPEG"):
    """실제 사진과 관계없는 단색 그림. 색이 다르면 바이트와 지문도 다르다."""
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format=image_format)
    return output.getvalue()


def fictional_photos(sources):
    """원본 주소와 이름은 그대로 두고 바이트 수와 지문만 가상 그림의 것으로 바꾼다."""
    return tuple(
        assets.CampusPhoto(photo.name, photo.url, len(data), sha256(data).hexdigest())
        for photo, data in zip(REAL_PHOTOS, sources)
    )


# 이슈 #79의 약속 표. (파일, 원본 경로, 바이트, SHA-256) 순서다.
PHOTO_TABLE = (
    ("campus-aerial.jpg", "/_res/ko/img/sub05/bg_subvisual_pc.jpg", 583939,
     "8faafc7fd7e7aab32534db748751786cac4ce274b7b90502f1458e383bbab710"),
    ("campus-hill.jpg", "/_res/ko/img/sub01/bg_subvisual_pc.jpg", 436640,
     "dbc71342b577655fd9e08e2e7e7b50631da92e676a0be8f227bdc80d960326cb"),
    ("campus-gate.jpg", "/_res/ko/img/sub06/bg_subvisual_pc.jpg", 346802,
     "69f8c4620bf576cc8290a3bd122db80761a1e5e270edafbf7f77f9ff81cba3c1"),
    ("campus-field.jpg", "/_res/ko/img/sub04/bg_subvisual_pc.jpg", 299358,
     "eb5c46f8a47e642e22a2dbbc55248a7eefcffb00d43f997f76459c65445555a5"),
)
PHOTO_NAMES = tuple(row[0] for row in PHOTO_TABLE)
REAL_PHOTOS = assets.CAMPUS_PHOTOS
PHOTO_COLORS = ("navy", "green", "black", "orange")


class TestCampusPhotos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = tuple(photo_bytes(color) for color in PHOTO_COLORS)
        cls.photos = fictional_photos(cls.sources)
        cls.by_url = {photo.url: data for photo, data in zip(cls.photos, cls.sources)}

    def run_main(self, downloader, written, logs):
        """로고는 통과한 것으로 두고 사진 네 장의 처리만 본다. 동작 시트는 가상 시트로 준비된다."""
        with (
            patch.object(assets, "CAMPUS_PHOTOS", self.photos),
            patch.object(assets, "TITLE_IMAGES", ()),
            patch.object(assets, "logo_png", return_value=b"logo"),
            patch.object(assets, "light_logo_png", return_value=b"light logo"),
        ):
            return run_prepare(downloader=downloader,
                               writer=lambda path, data: written.__setitem__(path.name, data),
                               report=logs.append)

    def test_constants_match_the_agreed_table(self):
        self.assertEqual(REAL_PHOTOS, tuple(
            assets.CampusPhoto(name, "https://www.kumoh.ac.kr" + path, size, digest)
            for name, path, size, digest in PHOTO_TABLE
        ))
        self.assertEqual(assets.PHOTO_DIMENSIONS, (1920, 280))
        for photo in REAL_PHOTOS:
            with self.subTest(name=photo.name):
                assets.check_url(photo.url)
                self.assertLessEqual(photo.size, assets.MAX_DOWNLOAD)
                self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[photo.name], "image/jpeg")

    def test_verified_photo_is_returned_byte_for_byte(self):
        for photo, data in zip(self.photos, self.sources):
            with self.subTest(name=photo.name):
                # 다시 압축하지 않으므로 받은 바이트와 같은 객체다.
                self.assertIs(assets.campus_jpeg(data, photo.size, photo.sha256), data)

    def test_html_error_page_and_other_sizes_are_rejected_before_decoding(self):
        html = b"<html><body>fictional error</body></html>".ljust(143)
        self.assertEqual(len(html), 143)
        photo = self.photos[0]
        with patch.object(assets.Image, "open", side_effect=AssertionError("열면 안 됨")):
            for data in (html, b"", self.sources[0][:-1], self.sources[0] + b"\x00"):
                with self.subTest(length=len(data)), self.assertRaises(assets.AssetError) as caught:
                    assets.campus_jpeg(data, photo.size, photo.sha256)
                self.assertEqual(str(caught.exception), "사진 바이트 수 불일치")
            # 길이는 같고 한 바이트만 다른 내용.
            changed = self.sources[0][:-1] + b"\x00"
            with self.assertRaises(assets.AssetError) as caught:
                assets.campus_jpeg(changed, photo.size, photo.sha256)
            self.assertEqual(str(caught.exception), "사진 지문 불일치")
            # 바이트 수가 같아도 HTML의 지문은 사진과 다르다.
            with self.assertRaises(assets.AssetError):
                assets.campus_jpeg(html, len(html), photo.sha256)

    def test_format_and_dimensions_are_checked_even_when_bytes_and_hash_match(self):
        html = b"<html><body>fictional error</body></html>".ljust(143)
        for label, data in (
            ("png", photo_bytes("navy", image_format="PNG")),
            ("narrow", photo_bytes("navy", size=(1919, 280))),
            ("tall", photo_bytes("navy", size=(1920, 281))),
            ("swapped", photo_bytes("navy", size=(280, 1920))),
            ("html", html),
            ("truncated", self.sources[0][: len(self.sources[0]) // 2]),
        ):
            with self.subTest(label=label), self.assertRaises(assets.AssetError) as caught:
                assets.campus_jpeg(data, len(data), sha256(data).hexdigest())
            self.assertEqual(str(caught.exception), "사진 형식 또는 크기 불일치")

    def test_photo_request_carries_browser_headers_and_its_own_timeout(self):
        # 요청 하나 15초, 사진 한 장 전체 60초, 한 장당 두 번까지 받는다.
        self.assertEqual((assets.PHOTO_REQUEST_TIMEOUT, assets.PHOTO_TOTAL_TIMEOUT,
                          assets.PHOTO_ATTEMPTS), (15, 60, 2))
        # 값이 달라야 사진 요청이 로고용 한도를 잘못 쓰는 실수가 아래 단언에 걸린다.
        self.assertNotEqual(assets.PHOTO_REQUEST_TIMEOUT, assets.REQUEST_TIMEOUT)
        self.assertNotEqual(assets.PHOTO_TOTAL_TIMEOUT, assets.TOTAL_TIMEOUT)
        for photo in REAL_PHOTOS:
            with self.subTest(name=photo.name):
                opener = Mock(return_value=FakeResponse(b"fictional", url=photo.url))
                self.assertEqual(assets.download(photo.url, opener=opener), b"fictional")
                (request,), keywords = opener.call_args
                self.assertEqual(keywords, {"timeout": assets.PHOTO_REQUEST_TIMEOUT})
                self.assertEqual(request.full_url, photo.url)
                self.assertEqual(request.get_method(), "GET")
                self.assertTrue(request.get_header("User-agent").startswith("Mozilla/5.0 "))
                self.assertEqual(request.get_header("Referer"), "https://www.kumoh.ac.kr/ko/index.do")
                self.assertEqual(len(request.header_items()), 2)

    def test_logo_request_is_unchanged_and_the_retired_techmo_source_is_refused(self):
        url = assets.LOGO_URL
        opener = Mock(return_value=FakeResponse(b"fictional", url=url))
        assets.download(url, opener=opener)
        opener.assert_called_once_with(url, timeout=assets.REQUEST_TIMEOUT)
        # 테크모 자세 모음은 더 받지 않는다. 주소 상수도 없고 요청도 나가지 않는다.
        self.assertFalse(hasattr(assets, "TECHMO_URL"))
        opener = Mock()
        with self.assertRaises(assets.AssetError):
            assets.download(RETIRED_TECHMO_URL, opener=opener)
        opener.assert_not_called()

    def test_photo_total_timeout_is_separate_from_the_brand_timeout(self):
        url = REAL_PHOTOS[0].url
        respond = lambda *args, **kwargs: FakeResponse(b"123", url=url)
        for times in ((0, assets.PHOTO_TOTAL_TIMEOUT), (0, 0, assets.PHOTO_TOTAL_TIMEOUT)):
            with self.subTest(times=times), self.assertRaises(TimeoutError):
                assets.download(url, opener=respond, clock=Mock(side_effect=times))
        # 로고의 전체 한도가 지난 시각이어도 사진은 자기 한도 안이라 끝까지 읽는다.
        late = assets.TOTAL_TIMEOUT
        self.assertLess(late, assets.PHOTO_TOTAL_TIMEOUT)
        times = iter((0, late, late, late, late))
        self.assertEqual(assets.download(url, opener=respond, clock=lambda: next(times)), b"123")
        with self.assertRaises(TimeoutError):
            assets.download(assets.LOGO_URL, opener=lambda *args, **kwargs: FakeResponse(b"123"),
                            clock=Mock(side_effect=(0, late)))

    def flaky_opener(self, outcomes):
        """부를 때마다 `outcomes`의 다음 값을 낸다. 예외면 던지고, 바이트면 그 내용의 응답을 준다."""
        remaining = list(outcomes)

        def respond(target, *, timeout):
            outcome = remaining.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return FakeResponse(outcome, url=target.full_url)

        return Mock(side_effect=respond)

    def test_timeout_or_connection_error_is_retried_once_per_photo(self):
        url = REAL_PHOTOS[1].url
        for first in (TimeoutError("fictional timeout"), ConnectionResetError("fictional reset"),
                      URLError("fictional unreachable"), OSError("fictional socket error")):
            with self.subTest(first=type(first).__name__):
                opener = self.flaky_opener((first, b"fictional photo"))
                self.assertEqual(assets.download(url, opener=opener), b"fictional photo")
                self.assertEqual(opener.call_count, 2)
                # 두 번째 요청도 같은 주소·헤더·요청 한도로 새로 만든다.
                (one,), first_keywords = opener.call_args_list[0]
                (two,), second_keywords = opener.call_args_list[1]
                self.assertIsNot(one, two)
                for request, keywords in ((one, first_keywords), (two, second_keywords)):
                    self.assertEqual(request.full_url, url)
                    self.assertEqual(request.get_header("Referer"),
                                     "https://www.kumoh.ac.kr/ko/index.do")
                    self.assertEqual(keywords, {"timeout": assets.PHOTO_REQUEST_TIMEOUT})

    def test_second_failure_gives_up_without_a_third_request(self):
        url = REAL_PHOTOS[1].url
        second = ConnectionResetError("fictional second failure")
        opener = self.flaky_opener((TimeoutError("fictional first failure"), second, b"never read"))
        with self.assertRaises(ConnectionResetError) as caught:
            assets.download(url, opener=opener)
        self.assertIs(caught.exception, second)
        self.assertEqual(opener.call_count, 2)

    def test_failure_while_reading_restarts_from_the_first_byte(self):
        url = REAL_PHOTOS[1].url
        broken = FakeResponse(b"partial bytes", url=url)
        chunks = iter((b"partial ", TimeoutError("fictional stall")))

        def stalled_read(size):
            chunk = next(chunks)
            if isinstance(chunk, Exception):
                raise chunk
            return chunk

        broken.read1 = stalled_read
        responses = iter((broken, FakeResponse(b"whole photo", url=url)))
        opener = Mock(side_effect=lambda target, *, timeout: next(responses))
        # 앞 시도에서 받다 만 바이트가 결과에 섞이지 않는다.
        self.assertEqual(assets.download(url, opener=opener), b"whole photo")
        self.assertEqual(opener.call_count, 2)

    def test_errors_that_a_retry_cannot_fix_are_not_retried(self):
        url = REAL_PHOTOS[1].url
        # 서버가 오류 상태로 답한 경우.
        opener = self.flaky_opener((HTTPError(url, 404, "Not Found", {}, None), b"never read"))
        with self.assertRaises(HTTPError):
            assets.download(url, opener=opener)
        self.assertEqual(opener.call_count, 1)
        # 크기 한도와 허용 주소 위반.
        opener = self.flaky_opener((b"12345", b"1"))
        with self.assertRaises(assets.AssetError):
            assets.download(url, opener=opener, limit=4)
        self.assertEqual(opener.call_count, 1)
        opener = Mock(return_value=FakeResponse(b"", url="https://example.invalid/photo.jpg"))
        with self.assertRaises(assets.AssetError):
            assets.download(url, opener=opener)
        self.assertEqual(opener.call_count, 1)
        # 사진 한 장의 전체 한도를 다 쓴 경우.
        opener = self.flaky_opener((b"123", b"123"))
        with self.assertRaises(assets.DeadlineExceeded):
            assets.download(url, opener=opener,
                            clock=Mock(side_effect=(0, assets.PHOTO_TOTAL_TIMEOUT)))
        self.assertEqual(opener.call_count, 1)

    def test_retry_shares_the_total_time_of_one_photo(self):
        url = REAL_PHOTOS[1].url
        # 첫 시도가 실패했을 때 60초가 이미 다 지났으면 두 번째 요청을 보내지 않는다.
        opener = self.flaky_opener((TimeoutError("fictional timeout"), b"fictional photo"))
        with self.assertRaises(assets.DeadlineExceeded):
            assets.download(url, opener=opener,
                            clock=Mock(side_effect=(0, assets.PHOTO_TOTAL_TIMEOUT)))
        self.assertEqual(opener.call_count, 1)
        # 59초에 시작한 두 번째 시도는 남은 1초만 기다리고, 그 안에 끝나면 받는다.
        almost = assets.PHOTO_TOTAL_TIMEOUT - 1
        opener = self.flaky_opener((TimeoutError("fictional timeout"), b"fictional photo"))
        times = iter((0, almost, almost, almost, almost, almost))
        self.assertEqual(assets.download(url, opener=opener, clock=lambda: next(times)),
                         b"fictional photo")
        self.assertEqual([call.kwargs for call in opener.call_args_list],
                         [{"timeout": assets.PHOTO_REQUEST_TIMEOUT}, {"timeout": 1}])

    def test_logo_and_font_requests_are_not_retried(self):
        for url in (assets.LOGO_URL, assets.TITLE_IMAGES[0].url):
            with self.subTest(url=url):
                opener = Mock(side_effect=TimeoutError("fictional timeout"))
                with self.assertRaises(TimeoutError):
                    assets.download(url, opener=opener)
                self.assertEqual(opener.call_count, 1)

    def run_main_with_opener(self, opener, written, logs):
        """실제 받기 함수를 가짜 응답에 물려 준비 스크립트 전체를 돌린다."""
        return self.run_main(lambda url: assets.download(url, opener=opener), written, logs)

    def test_main_saves_a_photo_that_succeeds_on_the_second_request(self):
        flaky = self.photos[1]
        calls = []

        def opener(target, *, timeout):
            url = getattr(target, "full_url", target)
            calls.append(url)
            if url == flaky.url and calls.count(url) == 1:
                raise TimeoutError("fictional timeout")
            return FakeResponse(self.by_url.get(url, b"fictional"), url=url)

        written, logs = {}, []
        self.assertEqual(self.run_main_with_opener(opener, written, logs), 0)
        for name, data in zip(PHOTO_NAMES, self.sources):
            self.assertEqual(written[name], data)
        self.assertEqual(sum("준비 실패" in line for line in logs), 0)
        # 실패한 한 장만 두 번 요청했고 나머지는 한 번씩이다.
        self.assertEqual([calls.count(photo.url) for photo in self.photos], [1, 2, 1, 1])

    def test_main_skips_only_the_photo_that_fails_twice(self):
        failing = self.photos[1]
        calls = []

        def opener(target, *, timeout):
            url = getattr(target, "full_url", target)
            calls.append(url)
            if url == failing.url:
                raise URLError("fictional unreachable")
            return FakeResponse(self.by_url.get(url, b"fictional"), url=url)

        written, logs = {failing.name: b"previous"}, []
        self.assertEqual(self.run_main_with_opener(opener, written, logs), 0)
        self.assertEqual(written[failing.name], b"previous")
        for photo, data in zip(self.photos, self.sources):
            if photo is not failing:
                self.assertEqual(written[photo.name], data)
        self.assertEqual([line for line in logs if "준비 실패" in line],
                         [f"{failing.name}: 준비 실패 (URLError)"])
        self.assertEqual(calls.count(failing.url), 2)

    def test_photo_download_keeps_size_and_origin_limits(self):
        url = REAL_PHOTOS[0].url
        with self.assertRaises(assets.AssetError):
            assets.download(url, opener=lambda *args, **kwargs: FakeResponse(b"12345", url=url),
                            limit=4)
        with self.assertRaises(assets.AssetError):
            assets.download(url, opener=lambda *args, **kwargs: FakeResponse(
                b"", url="https://example.invalid/photo.jpg"))
        opener = Mock()
        for other in (url + "?size=large", url.replace("sub05", "sub02"),
                      url.replace("https://", "http://")):
            with self.subTest(other=other), self.assertRaises(assets.AssetError):
                assets.download(other, opener=opener)
        opener.assert_not_called()

    def test_main_stores_four_verified_photos_without_recompression(self):
        written, logs = {}, []
        downloader = Mock(side_effect=lambda url: self.by_url.get(url, b"fictional"))
        self.assertEqual(self.run_main(downloader, written, logs), 0)
        for name, data in zip(PHOTO_NAMES, self.sources):
            with self.subTest(name=name):
                self.assertEqual(written[name], data)
                self.assertIn(f"{name}: 준비 완료", logs)
        # 동작 시트, 로고, 밝은 로고, 사진 네 장.
        self.assertEqual(len(logs), 7)
        self.assertEqual(written[SPRITE_NAME], SHEET)
        # 사진은 주소마다 한 번씩만 받는다.
        for photo in self.photos:
            self.assertEqual(sum(call.args == (photo.url,) for call in downloader.call_args_list), 1)

    def test_each_photo_fails_alone_and_keeps_its_previous_file(self):
        html = b"<html><body>fictional error</body></html>".ljust(143)
        failures = {
            "timeout": TimeoutError("fictional timeout"),
            "html": html,
            "other photo": self.sources[1],
            "png": photo_bytes("navy", image_format="PNG"),
        }
        for label, outcome in failures.items():
            for index, failed in enumerate(self.photos):
                if outcome is self.sources[index]:
                    continue
                with self.subTest(label=label, failed=failed.name):
                    written = {name: b"previous" for name in PHOTO_NAMES}
                    logs = []

                    def fetch(url):
                        if url != failed.url:
                            return self.by_url.get(url, b"fictional")
                        if isinstance(outcome, Exception):
                            raise outcome
                        return outcome

                    self.assertEqual(self.run_main(fetch, written, logs), 0)
                    self.assertEqual(written[failed.name], b"previous")
                    for name, data in zip(PHOTO_NAMES, self.sources):
                        if name != failed.name:
                            self.assertEqual(written[name], data)
                    self.assertEqual([line for line in logs if "준비 실패" in line][0].split(":")[0],
                                     failed.name)
                    self.assertEqual(sum("준비 실패" in line for line in logs), 1)
                    self.assertNotIn("fictional timeout", "".join(logs))

    def test_write_failure_of_one_photo_does_not_stop_the_rest(self):
        written, logs = {"campus-hill.jpg": b"previous"}, []

        def writer(path, data):
            if path.name == "campus-hill.jpg":
                raise OSError("fictional write failure")
            written[path.name] = data

        with patch.object(assets, "CAMPUS_PHOTOS", self.photos), \
                patch.object(assets, "TITLE_IMAGES", ()), \
                patch.object(assets, "logo_png", return_value=b"logo"), \
                patch.object(assets, "light_logo_png", return_value=b"light logo"):
            code = run_prepare(downloader=lambda url: self.by_url.get(url, b"fictional"),
                               writer=writer, report=logs.append)
        self.assertEqual(code, 0)
        self.assertEqual(written["campus-hill.jpg"], b"previous")
        self.assertEqual(written["campus-field.jpg"], self.sources[3])
        self.assertEqual(sum("준비 실패" in line for line in logs), 1)

    def test_unverified_real_constants_never_reach_the_writer(self):
        # 진짜 지문에는 가상 그림이 맞을 수 없다. 동작 시트, 사이트 로고 여섯 줄, 로고 두 줄, 사진 네 줄, 제목 그림 여섯 줄이
        # 모두 실패하고 종료 코드는 0이다. 지문을 바꿔 끼우지 않고 스크립트를 그대로 부른다.
        writer, logs = Mock(), []
        self.assertEqual(assets.main(downloader=lambda url: self.sources[0], writer=writer,
                                     report=logs.append, sprite_reader=lambda: SHEET,
                                     site_logo_reader=lambda logo: self.sources[0]), 0)
        writer.assert_not_called()
        self.assertEqual([line.split(":")[0] for line in logs],
                         [SPRITE_NAME, *SITE_LOGO_NAMES, "kumoh-signature.png", LIGHT_LOGO_NAME, *PHOTO_NAMES,
                          *[title.name for title in assets.TITLE_IMAGES]])
        # 원본 지문을 통과하지 못하면 밝은 로고도 같은 사유로 만들지 않는다.
        self.assertEqual(logs[7:9], ["kumoh-signature.png: 준비 실패 (BadZipFile)",
                                     f"{LIGHT_LOGO_NAME}: 준비 실패 (BadZipFile)"])
        # 사이트 로고도 원본과 밝은 판이 같은 사유로 함께 빠진다.
        self.assertEqual(logs[1:7], [f"{name}: 준비 실패 (사이트 로고 바이트 수 불일치)" for name in SITE_LOGO_NAMES])
        self.assertTrue(all("준비 실패" in line for line in logs))
        self.assertEqual(logs[0], f"{SPRITE_NAME}: 준비 실패 (테크모 시트 지문 불일치)")


TITLE_NAME = "title-lettering.png"
MAIN_TITLE_NAME = "main-lettering.png"
FONT_HASH = "c0b1f979979cfc309fb2438fa9464f96173353e0c4842cc7a5919658184ed9d3"
FONT_URL =("https://raw.githubusercontent.com/google/fonts/16680f8688ffcd467d2eb2146a9ce0343404581d"
            "/ofl/gugi/Gugi-Regular.ttf")
# 중국어 제목 그림의 한자 글꼴(ZCOOL KuaiLe). 저장소 소유자가 다섯 후보 가운데 골랐다(2026-12-22).
ZH_FONT_URL = ("https://raw.githubusercontent.com/google/fonts/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
               "/ofl/zcoolkuaile/ZCOOLKuaiLe-Regular.ttf")
ZH_FONT_HASH = "812a6fc1fe54b6d73a419245c32dfeba8aa33104d5be90d1cf6af082007cb71d"
ZH_TITLE_NAMES = ("title-lettering-zh.png", "main-lettering-zh.png", "brand-lettering-zh.png")
# 취소한 붓글씨 시안의 그림 이름과 글꼴 주소. 다시 들어오지 않았는지 본다.
RETIRED_TITLE_NAME = "calligraphy-title.png"
RETIRED_FONT_URL = FONT_URL.replace("gugi/Gugi", "eastseadokdo/EastSeaDokdo")
# 실제 글꼴은 저장소에 없다. 그리기 검사에는 Pillow에 들어 있는 기본 글꼴과 영문 글귀를 쓴다.
LATIN_LINES = (
    (("Fictional,", assets.TITLE_WHITE),),
    (("Gear", assets.TITLE_YELLOW), (" title", assets.TITLE_WHITE)),
)
# 메인 화면 제목처럼 한 줄이고 뒤 낱말만 노랗다.
LATIN_MAIN_LINES = (
    (("Ask, ", assets.TITLE_WHITE), ("Gear", assets.TITLE_YELLOW)),
)


class TestTitleLettering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.font = ImageFont.load_default(size=assets.TITLE_FONT_SIZE)
        cls.png = assets.render_title(cls.font, LATIN_LINES)
        with Image.open(BytesIO(cls.png)) as image:
            cls.image = image.copy()
            cls.format = image.format

    def run_main(self, downloader, written, logs, title):
        with (
            patch.object(assets, "CAMPUS_PHOTOS", ()),
            patch.object(assets, "TITLE_IMAGES", (title,)),
            patch.object(assets, "logo_png", return_value=b"logo"),
            patch.object(assets, "light_logo_png", return_value=b"light logo"),
        ):
            return run_prepare(downloader=downloader,
                               writer=lambda path, data: written.__setitem__(path.name, data),
                               report=logs.append)

    def test_constants_match_the_agreed_values(self):
        # 두 제목 그림은 같은 글꼴 주소·바이트 수·지문을 쓴다. 글귀만 다르다.
        self.assertEqual(assets.TITLE_IMAGES[:2], (
            assets.TitleImage(TITLE_NAME, FONT_URL, 990856, FONT_HASH),
            assets.TitleImage(MAIN_TITLE_NAME, FONT_URL, 990856, FONT_HASH, assets.MAIN_TITLE_LINES),
        ))
        self.assertIsNone(assets.TITLE_IMAGES[0].lines)
        self.assertEqual(assets.MAIN_TITLE_LINES, (
            (("물어봐요, ", (255, 255, 255)), ("아이오", (255, 209, 0))),
        ))
        self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[MAIN_TITLE_NAME], "image/png")
        self.assertEqual([title.name for title in assets.TITLE_IMAGES],
                         [TITLE_NAME, MAIN_TITLE_NAME, "title-lettering-en.png", "main-lettering-en.png",
                          "brand-lettering.png", "brand-lettering-en.png", *ZH_TITLE_NAMES])
        for title in assets.TITLE_IMAGES[:6]:
            self.assertEqual((title.url, title.size, title.sha256, title.second),
                             (FONT_URL, 990856, FONT_HASH, None))
        # 중국어 그림 세 장(2026-12-22). 한자는 ZCOOL KuaiLe이고, 「AIO」 조각만 둘째 글꼴 Gugi로 그린다.
        # 글귀는 화면의 중국어 글자 제목(chat.js의 zh 사전)과 같다.
        white, yellow = (255, 255, 255), (255, 209, 0)
        self.assertEqual(assets.ZH_TITLE_FONT, assets.FontSource(ZH_FONT_URL, 1514968, ZH_FONT_HASH))
        self.assertEqual(assets.GUGI_FONT, assets.FontSource(FONT_URL, 990856, FONT_HASH))
        self.assertEqual([(title.url, title.size, title.sha256) for title in assets.TITLE_IMAGES[6:]],
                         [(ZH_FONT_URL, 1514968, ZH_FONT_HASH)] * 3)
        self.assertEqual([title.second for title in assets.TITLE_IMAGES[6:]], [assets.GUGI_FONT, assets.GUGI_FONT, None])
        self.assertEqual([title.lines for title in assets.TITLE_IMAGES[6:]], [
            ((("直到毕业，", white),), (("与 ", white), ("AIO", yellow, assets.SECOND_FONT), (" 同行", white))),
            ((("问问 ", white), ("AIO", yellow, assets.SECOND_FONT)),),
            ((("金乌工大学业指南", white),),),
        ])
        script = (Path(__file__).resolve().parents[1] / "app" / "chat_web" / "assets" / "chat.js").read_text(encoding="utf-8")
        for korean, chinese in (("졸업까지, 아이오와 함께", "直到毕业，与 AIO 同行"), ("물어봐요, 아이오", "问问 AIO"),
                                ("금오공대 학사 안내", "金乌工大学业指南")):
            self.assertEqual(script.count(f'"{korean}": "{chinese}",'), 1, korean)
        for name in ZH_TITLE_NAMES:
            self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[name], "image/png")
        self.assertEqual([font.url for font in assets.title_fonts()], [FONT_URL, ZH_FONT_URL])
        # 로그인 화면 머리글의 서비스 이름(2026-12-10). 한 줄이고 띠 위의 다른 글자처럼 모두 흰색이다.
        self.assertEqual([title.lines for title in assets.TITLE_IMAGES[4:6]], [
            ((("금오공대 학사 안내", (255, 255, 255)),),),
            ((("Kumoh Tech Academic Guide", (255, 255, 255)),),),
        ])
        self.assertEqual(assets.BRAND_TITLE_LINES, assets.TITLE_IMAGES[4].lines)
        for name in ("brand-lettering.png", "brand-lettering-en.png"):
            self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[name], "image/png")
        self.assertEqual([title.lines for title in assets.TITLE_IMAGES[2:4]], [
            ((("To graduation,", (255, 255, 255)),),
             (("with ", (255, 255, 255)), ("AIO", (255, 209, 0)))),
            ((("Ask ", (255, 255, 255)), ("AIO", (255, 209, 0))),),
        ])
        self.assertEqual((assets.TITLE_FONT_SIZE, assets.TITLE_LINE_HEIGHT, assets.TITLE_MARGIN),
                         (172, 1.12, 16))
        # 둘째 줄 들여쓰기는 취소했다.
        self.assertFalse(hasattr(assets, "TITLE_INDENT"))
        self.assertNotIn(RETIRED_TITLE_NAME, web_main.CHAT_WEB_MEDIA_TYPES)
        self.assertEqual(assets.TITLE_LINES, (
            (("졸업까지,", (255, 255, 255)),),
            (("아이오", (255, 209, 0)), ("와 함께", (255, 255, 255))),
        ))
        self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[TITLE_NAME], "image/png")
        # 글꼴 파일 자체는 화면에 내려 주지 않는다.
        self.assertFalse([name for name in web_main.CHAT_WEB_MEDIA_TYPES
                          if name.lower().endswith((".ttf", ".otf", ".woff", ".woff2"))])

    def test_title_is_a_transparent_png_cropped_to_the_glyphs_with_margin(self):
        image = self.image
        self.assertEqual((self.format, image.mode), ("PNG", "RGBA"))
        margin = assets.TITLE_MARGIN
        # 글자가 실제로 차지한 영역 바깥에 여백만 남는다.
        self.assertEqual(image.getchannel("A").getbbox(),
                         (margin, margin, image.width - margin, image.height - margin))
        for corner in ((0, 0), (image.width - 1, 0), (0, image.height - 1),
                       (image.width - 1, image.height - 1)):
            self.assertEqual(image.getpixel(corner)[3], 0)
        # 두 줄이므로 높이가 한 줄 간격을 넘고 두 줄 칸보다는 작다.
        size = assets.TITLE_FONT_SIZE
        self.assertGreater(image.height, assets.TITLE_LINE_HEIGHT * size)
        self.assertLess(image.height, (assets.TITLE_LINE_HEIGHT + 1) * size + 2 * margin)

    def test_only_the_marked_word_is_yellow_and_edges_are_not_darkened(self):
        image = self.image
        solid = [(x, y, image.getpixel((x, y))) for y in range(0, image.height, 3)
                 for x in range(0, image.width, 3) if image.getpixel((x, y))[3] > 0]
        colors = {pixel[:3] for _, _, pixel in solid}
        # 반투명한 가장자리 점도 색은 그대로다. 어둡게 섞인 색이 없다.
        self.assertEqual(colors, {assets.TITLE_WHITE, assets.TITLE_YELLOW})
        yellow = [(x, y) for x, y, pixel in solid if pixel[:3] == assets.TITLE_YELLOW]
        white_first_line = [x for x, y, pixel in solid
                            if pixel[:3] == assets.TITLE_WHITE and y < image.height // 3]
        # 노란 글자는 둘째 줄에만 있고, 두 줄은 들여쓰기 없이 같은 왼쪽 끝에서 시작한다.
        self.assertGreater(min(y for _, y in yellow), image.height // 3)
        self.assertLess(abs(min(x for x, _ in yellow) - min(white_first_line)),
                        assets.TITLE_FONT_SIZE // 4)
        # 노란 낱말 오른쪽으로 흰 글자가 이어진다.
        white_second_line = [x for x, y, pixel in solid
                             if pixel[:3] == assets.TITLE_WHITE and y > image.height * 2 // 3]
        self.assertGreater(max(white_second_line), max(x for x, _ in yellow))

    def test_blank_text_is_rejected(self):
        with self.assertRaises(assets.AssetError) as caught:
            assets.render_title(self.font, ((("   ", assets.TITLE_WHITE),),))
        self.assertEqual(str(caught.exception), "제목 글자가 비어 있음")

    def test_missing_glyph_is_rejected(self):
        with self.assertRaises(assets.AssetError) as caught:
            assets.render_title(self.font, ((("Ask 问", assets.TITLE_WHITE),),))
        self.assertEqual(str(caught.exception), "글꼴에 제목 글자가 없음")

    def test_second_font_draws_only_marked_parts_on_the_same_baseline(self):
        # 중국어 그림의 「AIO」처럼 표시한 조각만 둘째 글꼴로 그린다. 두 글꼴의 크기가 달라도 글자 바닥선이 같다.
        small = ImageFont.load_default(size=120)
        one = ((("Ask ", assets.TITLE_WHITE), ("AIO", assets.TITLE_YELLOW)),)
        marked = ((("Ask ", assets.TITLE_WHITE), ("AIO", assets.TITLE_YELLOW, assets.SECOND_FONT)),)
        # 둘째 글꼴이 첫 글꼴과 같으면 표시가 없는 글귀와 같은 그림이다.
        self.assertEqual(assets.render_title(self.font, marked, self.font), assets.render_title(self.font, one))
        with Image.open(BytesIO(assets.render_title(self.font, marked, small))) as image:
            pixels = image.convert("RGBA")
            yellow = [(x, y) for y in range(pixels.height) for x in range(pixels.width)
                      if pixels.getpixel((x, y))[:3] == assets.TITLE_YELLOW and pixels.getpixel((x, y))[3] > 200]
            white = [(x, y) for y in range(pixels.height) for x in range(pixels.width)
                     if pixels.getpixel((x, y))[:3] == assets.TITLE_WHITE and pixels.getpixel((x, y))[3] > 200]
        # 「A」「I」는 바닥선에 선다. 노란 조각의 맨 아래가 흰 「k」의 맨 아래와 2px 안에서 같다(크기만 작다).
        self.assertLessEqual(abs(max(y for _, y in yellow) - max(y for _, y in white)), 2)
        self.assertLess(max(y for _, y in yellow) - min(y for _, y in yellow), max(y for _, y in white) - min(y for _, y in white))
        # 표시한 조각이 있는데 둘째 글꼴이 없으면 그리지 않는다.
        with self.assertRaises(assets.AssetError) as caught:
            assets.render_title(self.font, marked)
        self.assertEqual(str(caught.exception), "둘째 글꼴이 없음")
        # 빠진 글자 검사는 그 조각을 그리는 글꼴로 한다.
        with self.assertRaises(assets.AssetError) as caught:
            assets.render_title(self.font, ((("Ask ", assets.TITLE_WHITE), ("问", assets.TITLE_YELLOW, assets.SECOND_FONT)),), small)
        self.assertEqual(str(caught.exception), "글꼴에 제목 글자가 없음")

    def test_second_font_is_checked_like_the_first(self):
        data, other = b"fictional font", b"fictional second font"
        good = (other, len(other), sha256(other).hexdigest())
        with patch.object(assets.ImageFont, "truetype", return_value=self.font) as opened:
            marked = ((("Ask ", assets.TITLE_WHITE), ("AIO", assets.TITLE_YELLOW, assets.SECOND_FONT)),)
            self.assertEqual(assets.title_png(data, len(data), sha256(data).hexdigest(), marked, good),
                             assets.render_title(self.font, marked, self.font))
            self.assertEqual([call.args[0].getvalue() for call in opened.call_args_list], [data, other])
            for wrong, reason in (((other, len(other) + 1, good[2]), "글꼴 바이트 수 불일치"),
                                  ((other, len(other), "0" * 64), "글꼴 지문 불일치")):
                with self.subTest(reason=reason), self.assertRaises(assets.AssetError) as caught:
                    assets.title_png(data, len(data), sha256(data).hexdigest(), marked, wrong)
                self.assertEqual(str(caught.exception), reason)

    def test_chinese_font_download_uses_its_own_size_limit(self):
        self.assertEqual(assets.download(ZH_FONT_URL, opener=lambda *args, **kwargs: FakeResponse(
            b"fictional", url=ZH_FONT_URL, headers={"Content-Length": "1514968"})), b"fictional")
        too_large = FakeResponse(b"fictional", url=ZH_FONT_URL, headers={"Content-Length": "1514969"})
        too_large.read1 = Mock(side_effect=AssertionError("읽으면 안 됨"))
        with self.assertRaises(assets.AssetError):
            assets.download(ZH_FONT_URL, opener=lambda *args, **kwargs: too_large)

    def test_failed_title_does_not_stop_the_next_title(self):
        data = b"fictional font"
        titles = tuple(assets.TitleImage(name, FONT_URL, len(data), sha256(data).hexdigest(), lines)
                       for name, lines in (
                           ("missing.png", ((("问", assets.TITLE_WHITE),),)),
                           ("write-failure.png", LATIN_LINES),
                           ("success.png", LATIN_MAIN_LINES)))
        written = {"missing.png": b"previous missing", "write-failure.png": b"previous failed"}
        logs = []

        def write(path, png):
            if path.name == "write-failure.png":
                raise OSError("fictional write error")
            written[path.name] = png

        downloader = Mock(return_value=data)
        with (patch.object(assets, "TITLE_IMAGES", titles),
              patch.object(assets, "CAMPUS_PHOTOS", ()),
              patch.object(assets.ImageFont, "truetype", return_value=self.font)):
            self.assertEqual(run_prepare(downloader=downloader, writer=write, report=logs.append), 0)
        self.assertIn("success.png", written)
        self.assertEqual(written["missing.png"], b"previous missing")
        self.assertEqual(written["write-failure.png"], b"previous failed")
        self.assertNotIn(data, written.values())
        self.assertEqual(sum(call.args == (FONT_URL,) for call in downloader.call_args_list), 1)
        self.assertEqual(logs[-3:], ["missing.png: 준비 실패 (글꼴에 제목 글자가 없음)",
                                    "write-failure.png: 준비 실패 (OSError)",
                                    "success.png: 준비 완료"])

    def test_font_stream_stops_at_expected_size(self):
        titles = (assets.TitleImage("fictional-a.png", FONT_URL, 8, "fictional"),
                  assets.TitleImage("fictional-b.png", FONT_URL.replace("Regular", "Other"), 12, "fictional"))
        with patch.object(assets, "TITLE_IMAGES", titles):
            for title in titles:
                with self.subTest(url=title.url):
                    data = b"a" * title.size
                    opener = lambda *args, **kwargs: FakeResponse(data, url=title.url)
                    self.assertEqual(assets.download(title.url, opener=opener), data)
                    with self.assertRaises(assets.AssetError):
                        assets.download(title.url, opener=lambda *args, **kwargs:
                                        FakeResponse(data + b"!", url=title.url))
                    too_large = FakeResponse(data, url=title.url,
                                             headers={"Content-Length": str(title.size + 1)})
                    too_large.read1 = Mock(side_effect=AssertionError("읽으면 안 됨"))
                    with self.assertRaises(assets.AssetError):
                        assets.download(title.url, opener=lambda *args, **kwargs: too_large)

    def test_font_bytes_and_hash_are_checked_before_the_font_is_opened(self):
        data = b"fictional font"
        digest = sha256(data).hexdigest()
        with patch.object(assets.ImageFont, "truetype", side_effect=AssertionError("열면 안 됨")):
            for candidate, size in ((data, len(data) + 1), (b"", len(data)), (data + b"!", len(data))):
                with self.assertRaises(assets.AssetError) as caught:
                    assets.title_png(candidate, size, digest)
                self.assertEqual(str(caught.exception), "글꼴 바이트 수 불일치")
            with self.assertRaises(assets.AssetError) as caught:
                assets.title_png(b"Fictional font", len(data), digest)
            self.assertEqual(str(caught.exception), "글꼴 지문 불일치")

    def test_unreadable_font_is_rejected_with_a_fixed_reason(self):
        data = b"fictional bytes that are not a font"
        with self.assertRaises(assets.AssetError) as caught:
            assets.title_png(data, len(data), sha256(data).hexdigest())
        self.assertEqual(str(caught.exception), "글꼴을 열 수 없음")

    def test_verified_font_is_opened_at_the_agreed_size_and_drawn(self):
        data = b"fictional font"
        with (
            patch.object(assets.ImageFont, "truetype", return_value=self.font) as opened,
            patch.object(assets, "TITLE_LINES", LATIN_LINES),
            patch.object(assets, "render_title", wraps=assets.render_title) as render,
        ):
            result = assets.title_png(data, len(data), sha256(data).hexdigest())
        (stream, size), _ = opened.call_args
        self.assertEqual(stream.getvalue(), data)
        self.assertEqual(size, 172)
        # 글귀를 넘기지 않으면 로그인 화면 글귀를 그린다. 둘째 글꼴이 없으면 None을 넘긴다.
        render.assert_called_once_with(self.font, None, None)
        self.assertEqual(result, self.png)
        with Image.open(BytesIO(result)) as image:
            self.assertEqual((image.format, image.mode), ("PNG", "RGBA"))

    def test_given_lines_are_drawn_instead_of_the_login_lines(self):
        data = b"fictional font"
        with patch.object(assets.ImageFont, "truetype", return_value=self.font):
            result = assets.title_png(data, len(data), sha256(data).hexdigest(), LATIN_MAIN_LINES)
        self.assertEqual(result, assets.render_title(self.font, LATIN_MAIN_LINES))
        self.assertNotEqual(result, self.png)

    def test_one_line_title_keeps_the_margin_and_only_the_last_word_is_yellow(self):
        with Image.open(BytesIO(assets.render_title(self.font, LATIN_MAIN_LINES))) as opened:
            image = opened.copy()
        margin = assets.TITLE_MARGIN
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.getchannel("A").getbbox(),
                         (margin, margin, image.width - margin, image.height - margin))
        # 한 줄이라 두 줄 그림보다 낮다.
        self.assertLess(image.height, self.image.height)
        solid = [(x, image.getpixel((x, y))) for y in range(0, image.height, 3)
                 for x in range(0, image.width, 3) if image.getpixel((x, y))[3] > 0]
        self.assertEqual({pixel[:3] for _, pixel in solid},
                         {assets.TITLE_WHITE, assets.TITLE_YELLOW})
        white = [x for x, pixel in solid if pixel[:3] == assets.TITLE_WHITE]
        yellow = [x for x, pixel in solid if pixel[:3] == assets.TITLE_YELLOW]
        # 흰 글자가 왼쪽에서 끝난 뒤에 노란 낱말이 시작한다.
        self.assertLess(max(white), min(yellow))

    def test_main_draws_every_title_with_one_download_per_font(self):
        font_bytes = b"fictional Gugi"
        fictional = assets.FontSource(FONT_URL, len(font_bytes), sha256(font_bytes).hexdigest())
        # 중국어 그림 자리는 주소만 중국어 글꼴이고, 둘째 글꼴로 그리는 조각이 있는 글귀를 쓴다.
        mixed = ((("Ask ", assets.TITLE_WHITE), ("AIO", assets.TITLE_YELLOW, assets.SECOND_FONT)),)
        titles = tuple(assets.TitleImage(title.name, title.url, len(font_bytes),
                                        sha256(font_bytes).hexdigest(),
                                        mixed if title.second else LATIN_LINES if index % 2 == 0 else LATIN_MAIN_LINES,
                                        fictional if title.second else None)
                       for index, title in enumerate(assets.TITLE_IMAGES))
        written, logs = {}, []
        downloader = Mock(side_effect=lambda url: font_bytes if url in (FONT_URL, ZH_FONT_URL) else b"fictional")
        with (
            patch.object(assets, "CAMPUS_PHOTOS", ()),
            patch.object(assets, "TITLE_IMAGES", titles),
            patch.object(assets.ImageFont, "truetype", return_value=self.font),
            patch.object(assets, "logo_png", return_value=b"logo"),
            patch.object(assets, "light_logo_png", return_value=b"light logo"),
        ):
            code = run_prepare(downloader=downloader,
                               writer=lambda path, data: written.__setitem__(path.name, data),
                               report=logs.append)
        self.assertEqual(code, 0)
        self.assertEqual(len(titles), 9)
        for title in titles:
            self.assertEqual(written[title.name],
                             assets.render_title(self.font, title.lines, self.font if title.second else None))
        self.assertEqual(logs[-len(titles):], [f"{title.name}: 준비 완료" for title in titles])
        # 글꼴은 주소별 한 번만 받고 받은 바이트는 어디에도 저장하지 않음. 중국어 그림의 둘째 글꼴(Gugi)도 다시 받지 않는다.
        self.assertEqual(sum(call.args == (FONT_URL,) for call in downloader.call_args_list), 1)
        self.assertEqual(sum(call.args == (ZH_FONT_URL,) for call in downloader.call_args_list), 1)
        self.assertNotIn(font_bytes, written.values())
        self.assertFalse([name for name in written if name.endswith(".ttf")])

    def test_font_failure_keeps_both_previous_titles_with_one_request(self):
        written = {TITLE_NAME: b"previous login", MAIN_TITLE_NAME: b"previous main"}
        logs = []
        calls = []

        def fetch(url):
            calls.append(url)
            if url == FONT_URL:
                raise TimeoutError("fictional timeout")
            return b"fictional"

        with (
            patch.object(assets, "TITLE_IMAGES", assets.TITLE_IMAGES[:2]),
            patch.object(assets, "CAMPUS_PHOTOS", ()),
            patch.object(assets, "logo_png", return_value=b"logo"),
            patch.object(assets, "light_logo_png", return_value=b"light logo"),
        ):
            code = run_prepare(downloader=fetch,
                               writer=lambda path, data: written.__setitem__(path.name, data),
                               report=logs.append)
        self.assertEqual(code, 0)
        self.assertEqual(written[TITLE_NAME], b"previous login")
        self.assertEqual(written[MAIN_TITLE_NAME], b"previous main")
        self.assertEqual(logs[-2:], [f"{TITLE_NAME}: 준비 실패 (TimeoutError)",
                                     f"{MAIN_TITLE_NAME}: 준비 실패 (TimeoutError)"])
        # 실패한 받기를 둘째 그림 때문에 다시 하지 않는다.
        self.assertEqual(calls.count(FONT_URL), 1)

    def test_font_download_uses_its_own_host_and_size_limit(self):
        opener = Mock(return_value=FakeResponse(b"fictional", url=FONT_URL))
        self.assertEqual(assets.download(FONT_URL, opener=opener), b"fictional")
        # 사진과 달리 브라우저형 헤더를 붙이지 않는다.
        opener.assert_called_once_with(FONT_URL, timeout=assets.REQUEST_TIMEOUT)
        # 글꼴마다 확인한 바이트 수를 상한으로 삼는다.
        between = str(assets.MAX_DOWNLOAD + 1)
        self.assertEqual(assets.download(FONT_URL, opener=lambda *args, **kwargs: FakeResponse(
            b"fictional", url=FONT_URL, headers={"Content-Length": str(990856)})), b"fictional")
        too_large = FakeResponse(b"fictional", url=FONT_URL,
                                 headers={"Content-Length": str(990857)})
        too_large.read1 = Mock(side_effect=AssertionError("읽으면 안 됨"))
        with self.assertRaises(assets.AssetError):
            assets.download(FONT_URL, opener=lambda *args, **kwargs: too_large)
        # 로고의 한도는 그대로 1MiB다.
        with self.assertRaises(assets.AssetError):
            assets.download(assets.LOGO_URL, opener=lambda *args, **kwargs: FakeResponse(
                b"fictional", headers={"Content-Length": between}))

    def test_font_and_official_hosts_do_not_stand_in_for_each_other(self):
        # 글꼴 요청이 학교 주소로, 학교 요청이 글꼴 저장소로 옮겨 가면 받지 않는다.
        with self.assertRaises(assets.AssetError):
            assets.download(FONT_URL, opener=lambda *args, **kwargs: FakeResponse(
                b"", url="https://www.kumoh.ac.kr/font.ttf"))
        with self.assertRaises(assets.AssetError):
            assets.download(assets.LOGO_URL, opener=lambda *args, **kwargs: FakeResponse(
                b"", url=FONT_URL))
        font_redirect = assets.OfficialRedirect(host=assets.FONT_HOST)
        for url in ("https://www.kumoh.ac.kr/a", "http://raw.githubusercontent.com/a",
                    "https://raw.githubusercontent.com.evil.invalid/a",
                    "https://github.com/google/fonts"):
            with self.subTest(url=url), self.assertRaises(assets.AssetError):
                font_redirect.redirect_request(None, None, 302, "", {}, url)
        with self.assertRaises(assets.AssetError):
            assets.OfficialRedirect().redirect_request(None, None, 302, "", {}, FONT_URL)
        # 같은 저장소의 다른 파일이나 다른 커밋은 허용한 원본이 아니다.
        opener = Mock()
        for other in (FONT_URL.replace("16680f86", "00000000"), FONT_URL + "?raw=1",
                      FONT_URL.replace("Regular", "Bold"), RETIRED_FONT_URL):
            with self.subTest(other=other), self.assertRaises(assets.AssetError):
                assets.download(other, opener=opener)
        opener.assert_not_called()

    def test_main_writes_the_title_and_never_the_font(self):
        font_bytes = b"fictional font"
        title = assets.TitleImage(TITLE_NAME, FONT_URL, len(font_bytes),
                                  sha256(font_bytes).hexdigest())
        written, logs = {}, []
        downloader = Mock(side_effect=lambda url: font_bytes if url == FONT_URL else b"fictional")
        with (
            patch.object(assets.ImageFont, "truetype", return_value=self.font),
            patch.object(assets, "TITLE_LINES", LATIN_LINES),
        ):
            self.assertEqual(self.run_main(downloader, written, logs, title), 0)
        self.assertEqual(written[TITLE_NAME], self.png)
        self.assertIn(f"{TITLE_NAME}: 준비 완료", logs)
        # 동작 시트, 로고, 밝은 로고, 제목 그림.
        self.assertEqual(len(logs), 4)
        self.assertNotIn(font_bytes, written.values())
        self.assertFalse([name for name in written if name.endswith(".ttf")])
        self.assertEqual(sum(call.args == (FONT_URL,) for call in downloader.call_args_list), 1)

    def test_title_failure_keeps_the_previous_file_and_the_rest_continue(self):
        title = assets.TITLE_IMAGES[0]
        for label, outcome in (("timeout", TimeoutError("fictional timeout")),
                               ("html", b"<html>fictional error</html>")):
            with self.subTest(label=label):
                written, logs = {TITLE_NAME: b"previous"}, []

                def fetch(url):
                    if url != FONT_URL:
                        return b"fictional"
                    if isinstance(outcome, Exception):
                        raise outcome
                    return outcome

                self.assertEqual(self.run_main(fetch, written, logs, title), 0)
                self.assertEqual(written[TITLE_NAME], b"previous")
                self.assertEqual(written["kumoh-signature.png"], b"logo")
                self.assertEqual([line for line in logs if "준비 실패" in line],
                                 [logs[-1]])
                self.assertTrue(logs[-1].startswith(f"{TITLE_NAME}: 준비 실패 ("))
                self.assertNotIn("fictional timeout", logs[-1])


class TestStoredSources(unittest.TestCase):
    """저장소의 `art/`에 보관한 공식 로고와 캠퍼스 사진. 실제 파일을 읽기만 하고 쓰지 않는다."""

    def test_repository_logo_and_photos_match_the_pinned_fingerprints(self):
        art = (web_main.CHAT_WEB_DIR / "art").resolve()
        self.assertEqual(assets.ART_DIR.resolve(), art)
        # 원본은 화면에 내려 주는 폴더 밖에 있다.
        self.assertNotEqual(art, assets.ASSET_DIR.resolve())
        self.assertEqual(set(assets.STORED_SOURCES),
                         {assets.LOGO_URL, *(photo.url for photo in REAL_PHOTOS)})
        logo = assets.STORED_SOURCES[assets.LOGO_URL]
        self.assertEqual(logo.resolve(), art / "kumoh-signature.png")
        data = logo.read_bytes()
        self.assertEqual(sha256(data).hexdigest(), assets.LOGO_HASH)
        # 묶음 없이도 지문·형식·크기 검사를 지나 읽은 바이트 그대로 나온다.
        self.assertIs(assets.logo_png(data), data)
        for photo in REAL_PHOTOS:
            with self.subTest(name=photo.name):
                stored = assets.STORED_SOURCES[photo.url]
                self.assertEqual(stored.resolve(), art / photo.name)
                data = stored.read_bytes()
                self.assertIs(assets.campus_jpeg(data, photo.size, photo.sha256), data)

    def test_stored_sources_are_read_without_downloading(self):
        with patch.object(assets, "download", side_effect=AssertionError("받으면 안 됨")):
            for url, stored in assets.STORED_SOURCES.items():
                with self.subTest(name=stored.name):
                    self.assertEqual(assets.stored_or_download(url), stored.read_bytes())

    def test_missing_stored_source_and_the_font_are_downloaded(self):
        missing = TESTS_DIR / "no-such-stored-source.bin"
        self.assertFalse(missing.exists())
        download = Mock(return_value=b"fictional download")
        with (
            patch.dict(assets.STORED_SOURCES, {assets.LOGO_URL: missing}),
            patch.object(assets, "download", download),
        ):
            self.assertEqual(assets.stored_or_download(assets.LOGO_URL), b"fictional download")
            # 글꼴은 보관하지 않아 늘 받는다.
            self.assertNotIn(FONT_URL, assets.STORED_SOURCES)
            self.assertEqual(assets.stored_or_download(FONT_URL), b"fictional download")
        self.assertEqual([call.args for call in download.call_args_list],
                         [(assets.LOGO_URL,), (FONT_URL,)])

    def test_default_preparation_needs_no_network_for_the_logo_and_photos(self):
        # 넘기는 것 없이 돌리면 보관한 원본을 읽는다. 내려받기가 모두 막혀도 로고와 사진은 준비된다.
        # 교내 사이트 로고 여섯 파일도 함께 준비된다(자세한 값은 TestSiteLogoPreparation이 본다).
        written, logs = {}, []
        with patch.object(assets, "download", side_effect=OSError("fictional offline")) as download:
            self.assertEqual(assets.main(writer=lambda path, data: written.__setitem__(path.name, data),
                                         report=logs.append), 0)
        self.assertEqual(sha256(written["kumoh-signature.png"]).hexdigest(), assets.LOGO_HASH)
        with Image.open(BytesIO(written[LIGHT_LOGO_NAME])) as image:
            self.assertEqual((image.format, image.mode, image.size), ("PNG", "RGBA", (782, 113)))
        self.assertEqual(set(written), {SPRITE_NAME, *SITE_LOGO_NAMES, "kumoh-signature.png", LIGHT_LOGO_NAME,
                                        *PHOTO_NAMES})
        self.assertEqual(len(REAL_PHOTOS), 4)
        for photo in REAL_PHOTOS:
            with self.subTest(name=photo.name):
                self.assertEqual(sha256(written[photo.name]).hexdigest(), photo.sha256)
                self.assertIn(f"{photo.name}: 준비 완료", logs)
        # 글꼴은 보관하지 않으므로 받으려 한 주소는 글꼴 둘(Gugi, ZCOOL KuaiLe)뿐이고, 제목 그림만 빠진다.
        # 중국어 그림의 둘째 글꼴(Gugi)은 첫 실패를 기억하므로 다시 받지 않는다.
        self.assertEqual([call.args for call in download.call_args_list], [(FONT_URL,), (ZH_FONT_URL,)])
        self.assertEqual(len(assets.TITLE_IMAGES), 9)
        for title in assets.TITLE_IMAGES:
            with self.subTest(name=title.name):
                self.assertNotIn(title.name, written)
                self.assertIn(f"{title.name}: 준비 실패 (OSError)", logs)


class TestBrandPreparation(unittest.TestCase):
    def setUp(self):
        # 이 묶음은 동작 시트와 로고만 본다. 사진 네 장은 TestCampusPhotos가, 제목 그림은 TestTitleLettering이 맡는다.
        for name in ("CAMPUS_PHOTOS", "TITLE_IMAGES"):
            patcher = patch.object(assets, name, ())
            patcher.start()
            self.addCleanup(patcher.stop)

    # 이슈 #91의 칸 배치. 화면 담당과 함께 쓰는 값이라 글자 하나까지 같아야 한다.
    LAYOUT_TEXT = ('{"version":1,"cell":192,"columns":8,"motions":[{"name":"idle","frames":8},'
                   '{"name":"guide","frames":6},{"name":"celebrate","frames":8},'
                   '{"name":"quiet","frames":4},{"name":"drag","frames":6}]}')
    MOTIONS = (("idle", 8), ("guide", 6), ("celebrate", 8), ("quiet", 4), ("drag", 6))

    def check(self, data, layout_text=None):
        """가상 그림을 그 그림의 지문과 함께 넘긴다. 지문은 통과하므로 그 뒤의 검사까지 간다."""
        return assets.techmo_sprite_png(data, sha256(data).hexdigest(), layout_text)

    def prepare_sprite(self, *, sheet=SHEET, reader=None, writer=None):
        """시트 한 줄만 돌려 (쓰기 기록, 로그)를 돌려준다. 내려받기는 모두 실패하게 둔다."""
        written = {SPRITE_NAME: b"previous sprite"}
        logs = []
        arguments = {"sprite_reader": reader} if reader else {}
        code = run_prepare(sheet=sheet, downloader=Mock(side_effect=TimeoutError("fictional timeout")),
                           writer=writer or (lambda path, data: written.__setitem__(path.name, data)),
                           report=logs.append, **arguments)
        self.assertEqual(code, 0)
        return written, logs

    def test_layout_file_is_the_agreed_text_and_the_script_reads_it(self):
        text = assets.TECHMO_LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertEqual(text.strip(), self.LAYOUT_TEXT)
        # 준비 스크립트와 서버가 같은 파일을 읽는다.
        self.assertEqual(assets.TECHMO_LAYOUT_PATH.resolve(),
                         (web_main.CHAT_WEB_DIR / web_main.TECHMO_LAYOUT_FILE).resolve())
        self.assertEqual(assets.load_techmo_layout(), (192, 8, self.MOTIONS))
        self.assertEqual(assets.load_techmo_layout(self.LAYOUT_TEXT), (192, 8, self.MOTIONS))

    def test_generation_code_and_single_pose_images_are_gone(self):
        # 공식 그림을 변형해 프레임을 만들던 코드와 낱장 자세 그림 생성은 지웠다.
        for name in ("TECHMO_MOTIONS", "Frame", "Motion", "techmo_pose_base", "techmo_frame",
                     "techmo_png", "TECHMO_URL", "TECHMO_HASH", "TECHMO_CROPS", "WHITE_TOLERANCE",
                     "TECHMO_BASE_BOX", "TECHMO_FOOT_GAP", "TECHMO_EDGE", "TECHMO_DRAG_LIFT",
                     "TECHMO_PAD", "deque", "cos", "sin", "radians", "pi"):
            with self.subTest(name=name):
                self.assertFalse(hasattr(assets, name))

    def test_repository_sheet_matches_the_agreed_hash_and_the_layout(self):
        # 저장소의 실제 그림을 읽기만 한다. 쓰지 않는다.
        self.assertEqual(assets.TECHMO_SPRITE_HASH, SPRITE_HASH)
        self.assertEqual(assets.TECHMO_SPRITE_SOURCE.resolve(),
                         (web_main.CHAT_WEB_DIR / "art" / SPRITE_NAME).resolve())
        # 원본은 화면에 내려 주는 폴더 밖에 있다.
        self.assertNotEqual(assets.TECHMO_SPRITE_SOURCE.parent.resolve(), assets.ASSET_DIR.resolve())
        data = assets.read_techmo_sprite()
        self.assertEqual(sha256(data).hexdigest(), SPRITE_HASH)
        # 지문·형식·색 모드·크기 검사를 모두 지나 읽은 바이트 그대로 나온다.
        self.assertIs(assets.techmo_sprite_png(data, assets.TECHMO_SPRITE_HASH), data)
        cell, columns, motions = assets.load_techmo_layout()
        with Image.open(BytesIO(data)) as image:
            self.assertEqual((image.format, image.mode), ("PNG", "RGBA"))
            self.assertEqual(image.size, (columns * cell, len(motions) * cell))
            self.assertEqual(image.size, (1536, 960))

    def test_verified_sheet_is_returned_byte_for_byte(self):
        # 다시 저장하지 않으므로 넘긴 바이트와 같은 객체다.
        self.assertIs(self.check(SHEET), SHEET)
        # 크기는 칸 배치를 따른다. 두 줄짜리 가상 배치에는 두 줄짜리 그림이 맞다.
        two_rows = ('{"version":1,"cell":192,"columns":8,"motions":[{"name":"drag","frames":6},'
                    '{"name":"idle","frames":8}]}')
        short = sheet_bytes((1536, 384))
        self.assertIs(self.check(short, two_rows), short)
        with self.assertRaises(assets.AssetError) as caught:
            self.check(SHEET, two_rows)
        self.assertEqual(str(caught.exception), "테크모 시트 크기 불일치")

    def test_hash_is_checked_before_the_image_is_opened(self):
        with patch.object(assets.Image, "open", side_effect=AssertionError("열면 안 됨")):
            for data in (SHEET[:-1] + b"\x00", SHEET + b"\x00", b""):
                with self.subTest(length=len(data)), self.assertRaises(assets.AssetError) as caught:
                    assets.techmo_sprite_png(data, sha256(SHEET).hexdigest())
                self.assertEqual(str(caught.exception), "테크모 시트 지문 불일치")

    def test_format_mode_size_and_damage_are_checked_when_the_hash_matches(self):
        opaque = Image.new("RGB", (1536, 960), "white")
        palette = BytesIO()
        opaque.convert("P").save(palette, format="PNG")
        cases = (
            ("jpeg", image_bytes((1536, 960), "JPEG"), "테크모 시트 형식 불일치"),
            # RGB나 팔레트 그림을 RGBA로 바꿔 통과시키지 않는다.
            ("rgb", sheet_bytes(mode="RGB"), "테크모 시트 색 모드 불일치"),
            ("palette", palette.getvalue(), "테크모 시트 색 모드 불일치"),
            ("narrow", sheet_bytes((1535, 960)), "테크모 시트 크기 불일치"),
            ("short", sheet_bytes((1536, 768)), "테크모 시트 크기 불일치"),
            ("swapped", sheet_bytes((960, 1536)), "테크모 시트 크기 불일치"),
            ("old sheet", sheet_bytes((960, 192)), "테크모 시트 크기 불일치"),
            ("not an image", b"fictional broken image", "테크모 시트를 열 수 없음"),
            ("truncated", SHEET[: len(SHEET) // 2], "테크모 시트를 열 수 없음"),
        )
        for label, data, reason in cases:
            with self.subTest(label=label):
                with self.assertRaises(assets.AssetError) as caught:
                    self.check(data)
                self.assertEqual(str(caught.exception), reason)
                # 준비 스크립트는 기존 시트를 남기고 사유를 한 줄로 보고한다.
                written, logs = self.prepare_sprite(sheet=data)
                self.assertEqual(written, {SPRITE_NAME: b"previous sprite"})
                self.assertEqual(logs[0], f"{SPRITE_NAME}: 준비 실패 ({reason})")

    def test_sheet_is_copied_even_when_every_download_fails(self):
        written, logs = self.prepare_sprite()
        # 쓴 바이트가 읽은 바이트와 같다. 내려받기는 같은 주소의 로고 두 줄만 실패한다.
        self.assertIs(written[SPRITE_NAME], SHEET)
        self.assertEqual(logs, [f"{SPRITE_NAME}: 준비 완료",
                                "kumoh-signature.png: 준비 실패 (TimeoutError)",
                                f"{LIGHT_LOGO_NAME}: 준비 실패 (TimeoutError)"])

    def test_sheet_is_prepared_before_any_download_and_without_one(self):
        events = []

        def fetch(url):
            events.append("download")
            return b"fictional"

        with patch.object(assets, "logo_png", return_value=b"logo"), \
                patch.object(assets, "light_logo_png", return_value=b"light logo"):
            run_prepare(downloader=fetch,
                        writer=lambda path, data: events.append(path.name),
                        report=lambda line: None)
        # 밝은 로고는 같은 주소라 다시 받지 않는다.
        self.assertEqual(events, [SPRITE_NAME, "download", "kumoh-signature.png", LIGHT_LOGO_NAME])
        # 시트는 내려 주는 폴더의 약속한 이름으로만 쓴다.
        paths = []
        run_prepare(downloader=Mock(side_effect=OSError), report=lambda line: None,
                    writer=lambda path, data: paths.append(path))
        self.assertEqual(paths, [assets.ASSET_DIR / SPRITE_NAME])

    def test_missing_or_unreadable_sheet_keeps_the_previous_file(self):
        for error in (FileNotFoundError("fictional/private/path"), PermissionError("fictional"),
                      OSError("fictional read failure")):
            with self.subTest(error=type(error).__name__):
                written, logs = self.prepare_sprite(reader=Mock(side_effect=error))
                self.assertEqual(written, {SPRITE_NAME: b"previous sprite"})
                # 사유에는 예외 종류만 남고 경로는 옮기지 않는다.
                self.assertEqual(logs[0], f"{SPRITE_NAME}: 준비 실패 ({type(error).__name__})")
                self.assertNotIn("fictional", "".join(logs))

    def test_sheet_is_read_once(self):
        reader = Mock(return_value=SHEET)
        written, logs = self.prepare_sprite(reader=reader)
        reader.assert_called_once_with()
        self.assertIs(written[SPRITE_NAME], SHEET)

    def test_write_or_replace_failure_keeps_the_previous_sheet(self):
        # 쓰기 함수가 실패한 경우.
        written = {SPRITE_NAME: b"previous sprite"}

        def writer(path, data):
            if path.name == SPRITE_NAME:
                raise OSError("fictional write failure")
            written[path.name] = data

        _, logs = self.prepare_sprite(writer=writer)
        self.assertEqual(written, {SPRITE_NAME: b"previous sprite"})
        self.assertEqual(logs[0], f"{SPRITE_NAME}: 준비 실패 (OSError)")
        # 실제 쓰기 함수에서 임시 파일 쓰기나 이름 바꿔 끼우기가 실패한 경우. 디스크는 건드리지 않는다.
        for failing in ("write", "replace"):
            with self.subTest(failing=failing):
                stream = Mock()
                stream.name = "virtual-assets/temporary"
                stream.__enter__ = Mock(return_value=stream)
                stream.__exit__ = Mock(return_value=False)
                if failing == "write":
                    stream.write.side_effect = OSError("fictional write error")
                replaced = Mock(side_effect=OSError("fictional replace error")
                                if failing == "replace" else AssertionError("바꿔 끼우면 안 됨"))
                with (
                    patch.object(assets, "NamedTemporaryFile", return_value=stream),
                    patch.object(Path, "replace", replaced),
                    patch.object(Path, "unlink") as unlink,
                ):
                    _, logs = self.prepare_sprite(writer=assets.atomic_write)
                self.assertEqual(logs[0], f"{SPRITE_NAME}: 준비 실패 (OSError)")
                self.assertEqual(replaced.call_count, 1 if failing == "replace" else 0)
                # 쓰다 만 임시 파일은 지운다.
                unlink.assert_called_with(missing_ok=True)

    def test_broken_layout_stops_the_sheet_and_other_motion_names_are_accepted(self):
        good = self.LAYOUT_TEXT
        broken = (
            "", "not json", "[]", "null", good.replace('"version":1', '"version":2'),
            good.replace('"version":1', '"version":true'), good.replace('"cell":192', '"cell":0'),
            good.replace('"cell":192', '"cell":192.5'), good.replace('"columns":8', '"columns":"8"'),
            good.replace('"columns":8', '"columns":7'), good.replace('"motions":[', '"other":['),
            good.replace('"name":"guide"', '"name":"idle"'),
            good.replace('"frames":4', '"frames":0'), '{"version":1,"cell":192,"columns":8,"motions":[]}',
        )
        for text in broken:
            with self.subTest(text=text[:40]), self.assertRaises(assets.AssetError) as caught:
                assets.load_techmo_layout(text)
            self.assertEqual(str(caught.exception), "테크모 칸 배치 형식 불일치")
        # 동작 이름과 프레임 수는 배치 파일이 정한다. 스크립트에 따로 둔 동작 표와 견주지 않는다.
        renamed = good.replace('"name":"drag"', '"name":"fly"').replace('"frames":6}]', '"frames":5}]')
        self.assertEqual(assets.load_techmo_layout(renamed)[2][-1], ("fly", 5))
        self.assertIs(self.check(SHEET, renamed), SHEET)
        # 배치가 깨지면 그림을 열기 전에 멈추고, 준비 스크립트는 기존 시트를 남긴다.
        with (
            patch.object(assets, "load_techmo_layout",
                         side_effect=assets.AssetError("테크모 칸 배치 형식 불일치")),
            patch.object(assets.Image, "open", side_effect=AssertionError("열면 안 됨")),
        ):
            written, logs = self.prepare_sprite()
        self.assertEqual(written, {SPRITE_NAME: b"previous sprite"})
        self.assertEqual(logs[0], f"{SPRITE_NAME}: 준비 실패 (테크모 칸 배치 형식 불일치)")

    def test_logo_uses_hash_instead_of_filename(self):
        png = image_bytes((782, 113))
        result = assets.logo_png(archive_bytes(png), sha256(png).hexdigest())
        self.assertEqual(result, png)

    def test_logo_rejects_hash_mismatch_and_wrong_dimensions(self):
        png = image_bytes((782, 113))
        with self.assertRaises(ValueError):
            assets.logo_png(archive_bytes(png), "0" * 64)
        wrong = image_bytes((781, 113))
        with self.assertRaises(ValueError):
            assets.logo_png(archive_bytes(wrong), sha256(wrong).hexdigest())

    def test_logo_accepts_the_stored_png_without_an_archive(self):
        png = image_bytes((782, 113))
        with patch.object(assets, "ZipFile", side_effect=AssertionError("풀면 안 됨")):
            self.assertIs(assets.logo_png(png, sha256(png).hexdigest()), png)
        # 지문이 맞아도 크기가 다르면 받지 않는다.
        wrong = image_bytes((781, 113))
        with self.assertRaises(assets.AssetError) as caught:
            assets.logo_png(wrong, sha256(wrong).hexdigest())
        self.assertEqual(str(caught.exception), "로고 형식 또는 크기 불일치")
        # 지문이 다른 PNG 한 장은 묶음이 아니라서 받지 않는다.
        with self.assertRaises(BadZipFile):
            assets.logo_png(png, "0" * 64)

    def test_oversized_archive_entry_is_not_read(self):
        png = image_bytes((782, 113))
        with (
            patch.object(assets, "MAX_ENTRY", 1),
            patch.object(ZipFile, "open", side_effect=AssertionError("읽으면 안 됨")),
        ):
            # 묶음 생성은 검사 범위 밖에서 끝내 둠.
            with self.assertRaises(ValueError):
                assets.logo_png(self.logo_archive, sha256(png).hexdigest())

    @classmethod
    def setUpClass(cls):
        cls.logo_archive = archive_bytes(image_bytes((782, 113)))

    def test_broken_images_and_archive_are_rejected(self):
        broken = b"fictional broken image"
        with self.assertRaises(BadZipFile):
            assets.logo_png(broken)
        with self.assertRaises(UnidentifiedImageError):
            assets.logo_png(archive_bytes(broken), sha256(broken).hexdigest())

    def test_download_uses_fake_response_and_request_timeout(self):
        opener = Mock(return_value=FakeResponse(b"fictional"))
        self.assertEqual(assets.download(assets.LOGO_URL, opener=opener), b"fictional")
        opener.assert_called_once_with(assets.LOGO_URL, timeout=assets.REQUEST_TIMEOUT)

    def test_download_rejects_declared_and_streamed_size_overflow(self):
        for headers in ({"Content-Length": "100"}, {}):
            with self.subTest(headers=headers):
                with self.assertRaises(ValueError):
                    assets.download(
                        assets.LOGO_URL,
                        opener=lambda *args, **kwargs: FakeResponse(b"12345", headers=headers),
                        limit=4,
                    )

    def test_request_and_total_timeouts(self):
        with self.assertRaises(TimeoutError):
            assets.download(assets.LOGO_URL, opener=Mock(side_effect=TimeoutError))
        for times in ((0, assets.TOTAL_TIMEOUT), (0, 0, assets.TOTAL_TIMEOUT)):
            with self.subTest(times=times):
                with self.assertRaises(TimeoutError):
                    assets.download(
                        assets.LOGO_URL,
                        opener=lambda *args, **kwargs: FakeResponse(b"123"),
                        clock=Mock(side_effect=times),
                    )

    def test_next_socket_read_uses_remaining_total_time(self):
        response = FakeResponse(b"fictional")
        response.fp = Mock()
        response.fp.raw._sock = Mock()
        times = iter((0, assets.TOTAL_TIMEOUT - 1, assets.TOTAL_TIMEOUT - 0.5,
                      assets.TOTAL_TIMEOUT - 0.5, assets.TOTAL_TIMEOUT - 0.25))
        result = assets.download(assets.LOGO_URL,
                                 opener=lambda *args, **kwargs: response,
                                 clock=lambda: next(times))
        self.assertEqual(result, b"fictional")
        self.assertEqual(response.fp.raw._sock.settimeout.call_args_list[0].args, (1,))

    def test_only_official_source_and_redirect_origin_are_allowed(self):
        opener = Mock()
        with self.assertRaises(ValueError):
            assets.download("https://example.invalid/source", opener=opener)
        opener.assert_not_called()
        with self.assertRaises(ValueError):
            assets.download(
                assets.LOGO_URL,
                opener=lambda *args, **kwargs: FakeResponse(b"", url="https://example.invalid/"),
            )
        for url in ("http://www.kumoh.ac.kr/a", "https://www.kumoh.ac.kr.evil.invalid/a"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                assets.OfficialRedirect().redirect_request(None, None, 302, "", {}, url)

    def test_main_success_writes_only_validated_results_to_memory(self):
        png = image_bytes((782, 113))
        written = {}
        logs = []
        original_logo = assets.logo_png
        downloader = Mock(return_value=archive_bytes(png))
        with patch.object(assets, "logo_png",
                          lambda data: original_logo(data, sha256(png).hexdigest())):
            code = run_prepare(
                downloader=downloader,
                writer=lambda path, data: written.__setitem__(path.name, data),
                report=logs.append,
            )
        self.assertEqual(code, 0)
        self.assertEqual(written, {SPRITE_NAME: SHEET, "kumoh-signature.png": png,
                                   LIGHT_LOGO_NAME: assets.light_logo_png(png)})
        self.assertEqual(logs, [f"{SPRITE_NAME}: 준비 완료", "kumoh-signature.png: 준비 완료",
                                f"{LIGHT_LOGO_NAME}: 준비 완료"])
        # 내려받는 것은 로고 한 번뿐이다. 밝은 로고도 그 바이트로 만든다. 낱장 자세 그림은 만들지 않는다.
        downloader.assert_called_once_with(assets.LOGO_URL)
        self.assertFalse(set(written) & set(RETIRED_POSE_NAMES))

    def test_one_failure_keeps_previous_file_and_other_asset_succeeds(self):
        for failed in BRAND_NAMES:
            with self.subTest(failed=failed):
                written = {name: b"previous" for name in BRAND_NAMES}
                logs = []
                arguments = {}
                if failed == SPRITE_NAME:
                    arguments["sprite_reader"] = Mock(side_effect=FileNotFoundError("fictional"))
                    fetch = lambda url: b"fictional input"
                else:
                    fetch = Mock(side_effect=TimeoutError("fictional timeout"))
                with patch.object(assets, "logo_png", return_value=b"new logo"), \
                        patch.object(assets, "light_logo_png", return_value=b"new light logo"):
                    code = run_prepare(downloader=fetch,
                                       writer=lambda path, data: written.__setitem__(path.name, data),
                                       report=logs.append, **arguments)
                self.assertEqual(code, 0)
                self.assertEqual(written[failed], b"previous")
                if failed == SPRITE_NAME:
                    failed_names = [SPRITE_NAME]
                    done_names = ["kumoh-signature.png", LIGHT_LOGO_NAME]
                    self.assertEqual(written["kumoh-signature.png"], b"new logo")
                    self.assertEqual(written[LIGHT_LOGO_NAME], b"new light logo")
                else:
                    # 로고를 받지 못하면 같은 주소로 만드는 밝은 로고도 쓰지 않는다.
                    failed_names = ["kumoh-signature.png", LIGHT_LOGO_NAME]
                    done_names = [SPRITE_NAME]
                    self.assertEqual(written[SPRITE_NAME], SHEET)
                    self.assertNotIn(LIGHT_LOGO_NAME, written)
                self.assertEqual([line.split(":")[0] for line in logs if "준비 실패" in line], failed_names)
                self.assertEqual([line.split(":")[0] for line in logs if "준비 완료" in line], done_names)

    def test_failed_sheet_recovers_on_the_next_run(self):
        written = {SPRITE_NAME: b"previous sprite"}
        writer = lambda path, data: written.__setitem__(path.name, data)
        fetch = Mock(side_effect=TimeoutError("fictional timeout"))
        run_prepare(downloader=fetch, writer=writer, report=lambda line: None,
                    sprite_reader=lambda: sheet_bytes((960, 192)))
        self.assertEqual(written[SPRITE_NAME], b"previous sprite")
        for _ in range(2):
            run_prepare(downloader=fetch, writer=writer, report=lambda line: None)
            self.assertEqual(written[SPRITE_NAME], SHEET)

    def test_invalid_source_never_reaches_writer_and_returns_zero(self):
        writer = Mock()
        logs = []
        self.assertEqual(run_prepare(downloader=lambda url: b"fictional invalid source",
                                     sprite_reader=lambda: b"fictional invalid source",
                                     writer=writer, report=logs.append), 0)
        writer.assert_not_called()
        self.assertEqual(len(logs), 3)
        self.assertTrue(all("준비 실패" in line for line in logs))

    def test_failure_reason_is_specific_without_external_exception_text(self):
        logs = []
        with patch.object(assets, "logo_png", side_effect=assets.AssetError("로고 지문 불일치")):
            run_prepare(downloader=lambda url: b"fictional", writer=Mock(), report=logs.append)
        self.assertEqual(logs, [f"{SPRITE_NAME}: 준비 완료",
                                "kumoh-signature.png: 준비 실패 (로고 지문 불일치)",
                                f"{LIGHT_LOGO_NAME}: 준비 실패 (로고 지문 불일치)"])
        logs.clear()
        run_prepare(downloader=Mock(side_effect=OSError("private detail")),
                    sprite_reader=Mock(side_effect=OSError("private detail")),
                    writer=Mock(), report=logs.append)
        self.assertEqual(len(logs), 3)
        self.assertTrue(all("OSError" in line and "private detail" not in line for line in logs))

    def test_atomic_write_replaces_only_after_complete_write(self):
        destination = Path("virtual-assets/techmo-basic.png")
        stream = Mock()
        stream.name = "virtual-assets/temporary"
        stream.__enter__ = Mock(return_value=stream)
        stream.__exit__ = Mock(return_value=False)
        events = []
        stream.write.side_effect = lambda data: events.append(("write", data))
        with (
            patch.object(assets, "NamedTemporaryFile", return_value=stream),
            patch.object(Path, "replace", side_effect=lambda path: events.append(("replace", path))),
            patch.object(Path, "unlink") as unlink,
        ):
            assets.atomic_write(destination, b"verified")
            self.assertEqual(events, [("write", b"verified"), ("replace", destination)])
            unlink.assert_called_once_with(missing_ok=True)

    def test_failed_write_does_not_replace_destination(self):
        stream = Mock()
        stream.name = "virtual-assets/temporary"
        stream.__enter__ = Mock(return_value=stream)
        stream.__exit__ = Mock(return_value=False)
        stream.write.side_effect = OSError("fictional write error")
        with (
            patch.object(assets, "NamedTemporaryFile", return_value=stream),
            patch.object(Path, "replace") as replace,
            patch.object(Path, "unlink"),
        ):
            with self.assertRaises(OSError):
                assets.atomic_write(Path("virtual-assets/techmo-basic.png"), b"verified")
            replace.assert_not_called()


def fake_logo_bytes(pixels, mode="RGBA"):
    """한 줄짜리 가짜 로고. 실제 공식 로고와 관계없다."""
    image = Image.new(mode, (len(pixels), 1))
    image.putdata(pixels)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def pixels_of(png):
    with Image.open(BytesIO(png)) as image:
        image.load()
        return image.format, image.mode, image.size, list(image.tobytes())


class TestLightLogo(unittest.TestCase):
    BLUE = (20, 90, 200, 255)  # 파란 공: 채도 0.9, B−R 180
    WHITE = (255, 255, 255, 255)  # 흰 바탕
    BLACK = (0, 0, 0, 255)  # 검정 kit
    GRAY = (128, 128, 128, 255)  # 회색 학교 이름

    def convert(self, *pixels):
        image_format, mode, size, raw = pixels_of(assets.light_logo_png(fake_logo_bytes(pixels)))
        self.assertEqual((image_format, mode, size), ("PNG", "RGBA", (len(pixels), 1)))
        return [tuple(raw[at:at + 4]) for at in range(0, len(raw), 4)]

    def test_constants_match_the_agreed_rule(self):
        self.assertEqual(assets.LIGHT_LOGO_NAME, LIGHT_LOGO_NAME)
        self.assertEqual((assets.LIGHT_KEEP_BLUE_OVER_RED, assets.LIGHT_ALPHA_GAIN), (20, 1.15))
        # 채도로는 거르지 않는다. 공 안의 밝은 반사광이 채도가 낮아 함께 지워졌었다.
        self.assertFalse(hasattr(assets, "LIGHT_KEEP_SATURATION"))

    def test_blue_stays_white_becomes_clear_and_black_becomes_white(self):
        blue, white, black, gray = self.convert(self.BLUE, self.WHITE, self.BLACK, self.GRAY)
        self.assertEqual(blue, self.BLUE)
        self.assertEqual(white, (255, 255, 255, 0))
        self.assertEqual(black, (255, 255, 255, 255))
        # 명도 128/255: round(255 × (1 − 128/255) × 1.15) = 146. 밝은 회색처럼 보인다.
        self.assertEqual(gray, (255, 255, 255, 146))

    def test_original_alpha_is_kept_as_the_upper_bound(self):
        # 반투명 검정 가장자리는 원래 알파를 넘지 않는다. 완전 투명은 그대로 투명이다.
        edge, clear, half_gray = self.convert((0, 0, 0, 100), (0, 0, 0, 0), (64, 64, 64, 128))
        self.assertEqual(edge, (255, 255, 255, 100))
        self.assertEqual(clear, (255, 255, 255, 0))
        self.assertEqual(half_gray, (255, 255, 255, round(128 * min(1, (1 - 64 / 255) * 1.15))))

    def test_only_blue_well_over_red_keeps_its_color(self):
        red, pale_blue, cyan_edge = self.convert(
            (220, 30, 30, 255),  # 채도는 높지만 파랑이 빨강보다 작다
            (200, 200, 215, 255),  # B−R 15: 넘지 않는다
            (150, 160, 170, 255))  # B−R 20: 딱 20은 넘은 것이 아니다
        for pixel in (red, pale_blue, cyan_edge):
            self.assertEqual(pixel[:3], (255, 255, 255))
        kept = self.convert((100, 140, 175, 255))[0]  # B−R 75
        self.assertEqual(kept, (100, 140, 175, 255))

    def test_the_pale_highlight_inside_the_blue_ball_keeps_its_color(self):
        # 공의 밝은 반사광을 본뜬 가상 값이다. 채도 0.18, B−R 44. 채도로 거르던 때에는 투명해져 어두운 바탕에서 구멍처럼 보였다.
        highlight = self.convert((206, 234, 250, 255))[0]
        self.assertEqual(highlight, (206, 234, 250, 255))

    def test_logo_without_alpha_and_full_size_logo_are_converted(self):
        _, mode, size, raw = pixels_of(assets.light_logo_png(image_bytes((782, 113))))
        self.assertEqual((mode, size), ("RGBA", (782, 113)))
        # 흰 바탕만 있는 그림은 모두 투명해진다.
        self.assertEqual(set(raw[3::4]), {0})

    def test_unreadable_or_non_png_input_is_rejected_with_a_fixed_reason(self):
        for label, data in (("broken", b"fictional broken image"),
                            ("jpeg", image_bytes((4, 4), "JPEG")),
                            ("truncated", SHEET[: len(SHEET) // 2])):
            with self.subTest(label=label), self.assertRaises(assets.AssetError) as caught:
                assets.light_logo_png(data)
            self.assertEqual(str(caught.exception), "밝은 로고를 만들 수 없음")

    def test_light_logo_is_made_only_from_the_verified_logo(self):
        # 원본 지문이 다르면 밝은 로고를 쓰지 않아 이전 파일이 남는다. 받기는 한 번뿐이다.
        written = {LIGHT_LOGO_NAME: b"previous light"}
        logs = []
        downloader = Mock(return_value=archive_bytes(fake_logo_bytes([self.BLUE])))
        with patch.object(assets, "CAMPUS_PHOTOS", ()), patch.object(assets, "TITLE_IMAGES", ()):
            run_prepare(downloader=downloader, report=logs.append,
                        writer=lambda path, data: written.__setitem__(path.name, data))
        self.assertEqual(written, {SPRITE_NAME: SHEET, LIGHT_LOGO_NAME: b"previous light"})
        self.assertEqual(logs[-1], f"{LIGHT_LOGO_NAME}: 준비 실패 (로고 지문 불일치)")
        downloader.assert_called_once_with(assets.LOGO_URL)


# ── 교내 사이트 로고(저장소 소유자 요청 2026-12-21) ─────────────────────────────────────
# 2026-12-22에 받은 표. (원본 이름, 밝은 판 이름, 출처 주소, 바이트, SHA-256, PNG 크기, SVG 글자색) 순서다.
SITE_LOGO_TABLE = (
    ("site-onekit.png", "site-onekit-light.png",
     "https://onekit.kumoh.ac.kr/eXPortal/kit/images/logo_onekit.png",
     2912, "dc8b65cbc59fbb2f855dae95d25f4446d59affe0a1d31b0e8928e4c89f983d44", (160, 40), ()),
    ("site-biskit.png", "site-biskit-light.png",
     "https://biskit.kumoh.ac.kr/common/1user/common/css/images/com_/logo_sub.png",
     5355, "8730456b85d8bb5588dad57b4f15e41f81cd84c5749e956d0757108a2b0987f7", (268, 60), ()),
    ("site-library.svg", "site-library-light.svg",
     "https://library.kumoh.ac.kr/assets/images/kit/common/logo.svg",
     6862, "18380a97eb00c266945171a7b37b6226ba62159a5974016f3ea3caf0a6fdbac0", None,
     ("#4D4D4D", "#231815")),
)
SITE_LOGO_NAMES = tuple(name for row in SITE_LOGO_TABLE for name in row[:2])
REAL_SITE_LOGOS = assets.SITE_LOGOS
# 실제 로고와 관계없는 가상 SVG. 어두운 글자색 둘(.a, .b), 색이 있는 표식(.c), 같은 문서 안을 가리키는 그라데이션(.d)을 담았다.
FAKE_SVG = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<svg version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
    ' viewBox="0 0 40 10" style="enable-background:new 0 0 40 10;" xml:space="preserve">\n'
    '<style type="text/css">\n\t.a{fill:#101010;}\n\t.b{fill:#202020;}\n\t.c{fill:#0060A0;}\n\t.d{fill:url(#fade);}\n</style>\n'
    '<radialGradient id="fade"><stop offset="0" style="stop-color:#DDEEFF"/>'
    '<stop offset="1" style="stop-color:#0060A0"/></radialGradient>\n'
    '<g><path class="a" d="M0,0h4v4H0z"/><rect class="b" x="5" width="4" height="4"/></g>\n'
    '<polygon class="c" points="10,0 14,0 14,4"/><path class="d" d="M20,0h4v4h-4z"/>\n'
    '</svg>\n'
).encode("utf-8")
FAKE_SVG_FILLS = ("#101010", "#202020")


def fictional_site_logo(data, name="site-fictional.png", dimensions=None, dark_fills=()):
    """가상 그림의 바이트 수와 지문을 적은 사이트 로고 항목. 지문은 통과하므로 그 뒤의 검사까지 간다."""
    light_name = name.replace(".", "-light.")
    return assets.SiteLogo(name, light_name, "https://example.invalid/fictional", len(data),
                           sha256(data).hexdigest(), dimensions, dark_fills)


def rgba_pixels(png):
    """PNG를 RGBA 픽셀 목록으로 푼다."""
    with Image.open(BytesIO(png)) as image:
        raw = image.convert("RGBA").tobytes()
    return [tuple(raw[at:at + 4]) for at in range(0, len(raw), 4)]


class TestSiteLogoSources(unittest.TestCase):
    """저장소의 `art/`에 보관한 사이트 로고 세 장. 실제 파일은 읽기만 하고 쓰지 않는다."""

    def test_constants_match_the_agreed_table(self):
        self.assertEqual(
            [(logo.name, logo.light_name, logo.url, logo.size, logo.sha256, logo.dimensions, logo.dark_fills)
             for logo in REAL_SITE_LOGOS],
            list(SITE_LOGO_TABLE))
        # 원본과 밝은 판 여섯 이름은 서로 다르고, 다른 그림의 이름과도 겹치지 않는다.
        others = {assets.LOGO_NAME, assets.LIGHT_LOGO_NAME, assets.TECHMO_SPRITE_NAME,
                  *(photo.name for photo in REAL_PHOTOS), *(title.name for title in assets.TITLE_IMAGES)}
        self.assertEqual(len(set(SITE_LOGO_NAMES)), 6)
        self.assertFalse(set(SITE_LOGO_NAMES) & others)
        for logo in REAL_SITE_LOGOS:
            with self.subTest(name=logo.name):
                self.assertTrue(logo.url.startswith("https://"))
                self.assertTrue(urlsplit(logo.url).hostname.endswith(".kumoh.ac.kr"))
                # PNG는 크기를, SVG는 바꿀 글자색을 적는다. 둘을 함께 적거나 둘 다 비우지 않는다.
                self.assertEqual(logo.name.endswith(".svg"), logo.dimensions is None)
                self.assertEqual(bool(logo.dark_fills), logo.dimensions is None)
                self.assertEqual(logo.light_name, logo.name.replace(".", "-light."))
        self.assertEqual((assets.SITE_LIGHT_MAX_CHROMA, assets.SITE_LIGHT_MAX_VALUE, assets.SITE_LIGHT_FILL),
                         (48, 96, "#FFFFFF"))

    def test_repository_logos_match_the_pinned_fingerprints(self):
        art = (web_main.CHAT_WEB_DIR / "art").resolve()
        for logo in REAL_SITE_LOGOS:
            with self.subTest(name=logo.name):
                stored = art / logo.name
                data = stored.read_bytes()
                self.assertEqual(assets.read_site_logo(logo), data)
                # 지문·형식·크기(또는 내용) 검사를 모두 지나 받은 원본 그대로 나온다. PNG는 읽은 객체 그대로다.
                checked = assets.site_logo(data, logo)
                self.assertEqual((len(checked), sha256(checked).hexdigest()), (logo.size, logo.sha256))
                if logo.dimensions is None:
                    # SVG는 체크아웃 설정에 따라 줄 끝만 다를 수 있다. 검사한 결과는 늘 LF 원본이다.
                    self.assertEqual(checked, data.replace(b"\r\n", b"\n"))
                    self.assertTrue(checked.startswith(b'<?xml version="1.0" encoding="utf-8"?>'))
                else:
                    self.assertIs(checked, data)
                    with Image.open(BytesIO(data)) as image:
                        self.assertEqual((image.format, image.mode, image.size), ("PNG", "RGBA", logo.dimensions))

    def test_site_logos_are_never_downloaded(self):
        # 사이트 로고는 저장소에만 있다. 받는 주소 목록에도, 보관한 원본의 주소 목록에도 없고 `download`가 거부한다.
        opener = Mock()
        for logo in REAL_SITE_LOGOS:
            with self.subTest(name=logo.name):
                self.assertNotIn(logo.url, assets.STORED_SOURCES)
                with self.assertRaises(assets.AssetError) as caught:
                    assets.download(logo.url, opener=opener)
                self.assertEqual(str(caught.exception), "허용하지 않은 원본")
        opener.assert_not_called()

    def test_tampered_logo_is_rejected_before_it_is_opened(self):
        # 한 바이트를 바꾸거나 덧붙이거나 잘라 낸 파일. 바이트 수와 지문에서 걸려 그림으로 열거나 SVG로 읽지 않는다.
        originals = {logo.name: assets.site_logo(assets.read_site_logo(logo), logo) for logo in REAL_SITE_LOGOS}
        with (
            patch.object(assets.Image, "open", side_effect=AssertionError("열면 안 됨")),
            patch.object(assets, "check_logo_svg", side_effect=AssertionError("읽으면 안 됨")),
        ):
            for logo in REAL_SITE_LOGOS:
                data = originals[logo.name]
                middle = len(data) // 2
                flipped = data[:middle] + bytes([data[middle] ^ 1]) + data[middle + 1:]
                cases = (("flipped", flipped, "사이트 로고 지문 불일치"),
                         ("appended", data + b"\x00", "사이트 로고 바이트 수 불일치"),
                         ("truncated", data[:-1], "사이트 로고 바이트 수 불일치"),
                         ("empty", b"", "사이트 로고 바이트 수 불일치"),
                         ("other file", SHEET, "사이트 로고 바이트 수 불일치"))
                for label, tampered, reason in cases:
                    with self.subTest(name=logo.name, label=label), self.assertRaises(assets.AssetError) as caught:
                        assets.site_logo(tampered, logo)
                    self.assertEqual(str(caught.exception), reason)

    def test_png_format_mode_and_size_are_checked_when_the_hash_matches(self):
        good = fake_logo_bytes([(17, 17, 17, 255)] * 6)
        self.assertIs(assets.site_logo_png(good, fictional_site_logo(good, dimensions=(6, 1))), good)
        palette = BytesIO()
        Image.new("RGB", (6, 1), "white").convert("P").save(palette, format="PNG")
        cases = (
            ("jpeg", image_bytes((6, 1), "JPEG")),
            # RGB나 팔레트 그림을 RGBA로 바꿔 통과시키지 않는다.
            ("rgb", image_bytes((6, 1))),
            ("palette", palette.getvalue()),
            ("wide", fake_logo_bytes([(17, 17, 17, 255)] * 7)),
            ("not an image", b"fictional broken image"),
            ("truncated", good[: len(good) // 2]),
            ("svg", FAKE_SVG),
        )
        for label, data in cases:
            with self.subTest(label=label), self.assertRaises(assets.AssetError) as caught:
                assets.site_logo_png(data, fictional_site_logo(data, dimensions=(6, 1)))
            self.assertEqual(str(caught.exception), "사이트 로고 형식 또는 크기 불일치")

    def test_svg_checkout_with_crlf_line_endings_is_read_as_the_same_file(self):
        # 저장소 설정에 따라 체크아웃한 글 파일의 줄 끝이 CRLF로 바뀐다. LF로 맞춘 뒤 지문을 보고 LF 파일을 돌려준다.
        logo = fictional_site_logo(FAKE_SVG, "site-fictional.svg", dark_fills=FAKE_SVG_FILLS)
        crlf = FAKE_SVG.replace(b"\n", b"\r\n")
        self.assertNotEqual(crlf, FAKE_SVG)
        self.assertEqual(assets.site_logo_svg(crlf, logo), FAKE_SVG)
        self.assertEqual(assets.site_logo_svg(FAKE_SVG, logo), FAKE_SVG)
        library = REAL_SITE_LOGOS[2]
        original = assets.site_logo(assets.read_site_logo(library), library)
        self.assertNotIn(b"\r", original)
        self.assertEqual(assets.site_logo(original.replace(b"\n", b"\r\n"), library), original)


class TestSiteLogoSvgCheck(unittest.TestCase):
    """SVG 내용 검사. 가상 SVG를 한 곳씩 바꿔 넣어 본다."""

    def reason(self, data):
        with self.assertRaises(assets.AssetError) as caught:
            assets.check_logo_svg(data)
        # 지문이 맞아도 내용 검사에서 같은 사유로 걸린다. 지문은 줄 끝을 LF로 맞춘 바이트로 본다.
        pinned = fictional_site_logo(data.replace(b"\r\n", b"\n"), "site-fictional.svg")
        with self.assertRaises(assets.AssetError) as again:
            assets.site_logo_svg(data, pinned)
        self.assertEqual(str(again.exception), str(caught.exception))
        return str(caught.exception)

    def edited(self, old, new):
        text = FAKE_SVG.decode("utf-8")
        self.assertEqual(text.count(old), 1, old)
        return text.replace(old, new).encode("utf-8")

    def test_plain_shapes_gradients_and_fragment_references_pass(self):
        self.assertIsNone(assets.check_logo_svg(FAKE_SVG))
        # 같은 문서 안을 가리키는 참조(`#…`)는 속성이든 스타일이든 허용한다.
        for data in (self.edited('<path class="d"', '<path xlink:href="#fade" class="d"'),
                     self.edited('<path class="d"', '<path href=" #fade" class="d"'),
                     self.edited("fill:url(#fade)", 'fill:url( "#fade" )'),
                     self.edited('<path class="d"', '<path style="fill:url(#fade)" class="d"'),
                     # XML 선언은 없어도 된다.
                     FAKE_SVG.split(b"\n", 1)[1]):
            with self.subTest(data=data[60:110]):
                self.assertIsNone(assets.check_logo_svg(data))
        # 저장소의 도서관 로고도 이 검사를 지난다.
        library = REAL_SITE_LOGOS[2]
        self.assertIsNone(assets.check_logo_svg(assets.site_logo(assets.read_site_logo(library), library)))

    def test_script_and_other_unlisted_elements_are_rejected(self):
        for label, element in (
            ("script", "<script>alert(1)</script>"),
            ("script type", '<script type="text/ecmascript"><![CDATA[alert(1)]]></script>'),
            ("empty script", "<script/>"),
            ("upper case", "<SCRIPT>alert(1)</SCRIPT>"),
            ("foreign object", "<foreignObject><p>x</p></foreignObject>"),
            ("image", '<image href="#fade"/>'),
            ("use", '<use href="#fade"/>'),
            ("link", '<a href="#fade"><path d="M0,0"/></a>'),
            ("animation", '<animate attributeName="x" to="1"/>'),
            ("set", '<set attributeName="fill" to="red"/>'),
            ("text", "<text>fictional</text>"),
            ("other namespace", '<h:iframe xmlns:h="http://www.w3.org/1999/xhtml"/>'),
            ("html script", '<h:script xmlns:h="http://www.w3.org/1999/xhtml">alert(1)</h:script>'),
        ):
            with self.subTest(label=label):
                self.assertEqual(self.reason(self.edited("</svg>", element + "</svg>")),
                                 "사이트 로고 SVG에 허용하지 않은 요소가 있음")
        # 깊이 든 요소도 본다.
        self.assertEqual(self.reason(self.edited('<rect class="b"', '<g><script/></g><rect class="b"')),
                         "사이트 로고 SVG에 허용하지 않은 요소가 있음")

    def test_event_attributes_are_rejected(self):
        for label, old, new in (
            ("root onload", ' viewBox="0 0 40 10"', ' viewBox="0 0 40 10" onload="alert(1)"'),
            ("shape onclick", '<polygon class="c"', '<polygon onclick="alert(1)" class="c"'),
            ("upper case", '<polygon class="c"', '<polygon ONMOUSEOVER="alert(1)" class="c"'),
            ("spaced", '<polygon class="c"', '<polygon onerror = "alert(1)" class="c"'),
            ("empty value", '<rect class="b"', '<rect onbegin="" class="b"'),
            ("gradient", '<radialGradient id="fade">', '<radialGradient id="fade" onfocusin="x()">'),
        ):
            with self.subTest(label=label):
                self.assertEqual(self.reason(self.edited(old, new)), "사이트 로고 SVG에 이벤트 속성이 있음")

    def test_external_references_are_rejected(self):
        for label, old, new in (
            ("href", '<path class="d"', '<path href="https://example.invalid/a.svg#x" class="d"'),
            ("xlink href", '<path class="d"', '<path xlink:href="//example.invalid/a.svg" class="d"'),
            ("relative href", '<path class="d"', '<path href="other.svg#x" class="d"'),
            ("data href", '<path class="d"', '<path href="data:image/svg+xml,%3Csvg/%3E" class="d"'),
            ("script href", '<path class="d"', '<path href=" javascript:alert(1)" class="d"'),
            ("empty href", '<path class="d"', '<path href="" class="d"'),
            ("src", '<path class="d"', '<path src="https://example.invalid/a.png" class="d"'),
            ("gradient href", '<radialGradient id="fade">', '<radialGradient id="fade" xlink:href="a.svg#g">'),
            ("style url", "fill:url(#fade)", "fill:url(https://example.invalid/a.svg#fade)"),
            ("quoted url", "fill:url(#fade)", 'fill:url( "data:image/png;base64,AAAA" )'),
            ("upper case url", "fill:url(#fade)", "fill:URL(a.svg#fade)"),
            ("import", ".a{fill:#101010;}", "@import url(#fade);.a{fill:#101010;}"),
            ("import text", ".a{fill:#101010;}", '@import "https://example.invalid/a.css";.a{fill:#101010;}'),
            ("escaped url", "fill:url(#fade)", "fill:u\\72l(a.svg)"),
            ("style attribute", '<path class="d"', '<path style="fill:url(a.svg#x)" class="d"'),
            ("fill attribute", '<path class="d"', '<path fill="url(//example.invalid/a.svg#x)" class="d"'),
            ("stop style", 'style="stop-color:#DDEEFF"', 'style="stop-color:#DDEEFF;background:url(a.png)"'),
        ):
            with self.subTest(label=label):
                self.assertEqual(self.reason(self.edited(old, new)), "사이트 로고 SVG에 바깥 참조가 있음")

    def test_declarations_and_unreadable_files_are_rejected(self):
        for label, data in (
            ("doctype", self.edited("<svg version",
                                    '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "x.dtd">\n<svg version')),
            ("entity", self.edited("<svg version", '<!DOCTYPE svg [<!ENTITY x "y">]>\n<svg version')),
            ("lower doctype", self.edited("<svg version", "<!doctype svg>\n<svg version")),
            ("stylesheet instruction", self.edited("<svg version", '<?xml-stylesheet href="a.css"?>\n<svg version')),
            ("instruction inside", self.edited("<g>", "<?fictional x?><g>")),
            ("instruction without declaration", b'<?xml-stylesheet href="a.css"?>' + FAKE_SVG.split(b"\n", 1)[1]),
        ):
            with self.subTest(label=label):
                self.assertEqual(self.reason(data), "사이트 로고 SVG에 허용하지 않은 선언이 있음")
        for label, data in (
            ("empty", b""),
            ("truncated", FAKE_SVG[: len(FAKE_SVG) // 2]),
            ("not utf-8", FAKE_SVG.replace(b"fade", b"fa\xffde")),
            ("png", fake_logo_bytes([(0, 0, 0, 255)])),
            ("no namespace", self.edited(' xmlns="http://www.w3.org/2000/svg"', "")),
            ("html root", b'<html xmlns="http://www.w3.org/1999/xhtml"><body/></html>'),
            ("unclosed", self.edited("</g>", "")),
        ):
            with self.subTest(label=label):
                self.assertEqual(self.reason(data), "사이트 로고 SVG를 읽을 수 없음")


class TestSiteLogoLight(unittest.TestCase):
    """어두운 카드용 밝은 판. 어두운 글자만 흰색이 되고 색이 있는 표식과 알파는 그대로인지 본다."""

    def convert(self, *pixels):
        image_format, mode, size, raw = pixels_of(assets.site_logo_light_png(fake_logo_bytes(pixels)))
        self.assertEqual((image_format, mode, size), ("PNG", "RGBA", (len(pixels), 1)))
        return [tuple(raw[at:at + 4]) for at in range(0, len(raw), 4)]

    def test_dark_lettering_turns_white_and_everything_else_is_kept(self):
        pixels = (
            (17, 17, 17, 255),  # Onekit의 검정 글자를 본뜬 값
            (35, 24, 22, 255),  # BISKIT의 갈색 기운 검정을 본뜬 값(성분 차이 13)
            (17, 17, 17, 90),  # 글자 가장자리의 반투명 점
            (0, 0, 0, 0),  # 완전 투명
            (13, 136, 191, 255),  # 하늘색 표식
            (144, 216, 33, 255),  # 연두색 표식
            (0, 169, 255, 128),  # 표식 가장자리의 반투명 점
            (128, 128, 128, 128),  # 회색 구분선: 글자가 아니다
            (255, 255, 255, 255),  # 흰색
        )
        result = self.convert(*pixels)
        self.assertEqual(result[:4], [(255, 255, 255, 255), (255, 255, 255, 255), (255, 255, 255, 90),
                                      (255, 255, 255, 0)])
        self.assertEqual(result[4:], list(pixels[4:]))
        # 알파는 어느 픽셀도 바뀌지 않는다.
        self.assertEqual([pixel[3] for pixel in result], [pixel[3] for pixel in pixels])

    def test_only_colourless_and_dark_pixels_count_as_lettering(self):
        # 성분 차이 48까지는 무채색, 가장 큰 성분 96까지는 어두운 것으로 본다. 둘 다 맞아야 글자다.
        at_limit, over_chroma, over_value, dark_blue, bright_gray = self.convert(
            (96, 48, 48, 255), (96, 47, 48, 255), (97, 97, 97, 255), (0, 40, 90, 255), (200, 200, 200, 255))
        self.assertEqual(at_limit, (255, 255, 255, 255))
        self.assertEqual(over_chroma, (96, 47, 48, 255))
        self.assertEqual(over_value, (97, 97, 97, 255))
        self.assertEqual(dark_blue, (0, 40, 90, 255))
        self.assertEqual(bright_gray, (200, 200, 200, 255))

    def test_unreadable_or_non_png_input_is_rejected_with_a_fixed_reason(self):
        for label, data in (("broken", b"fictional broken image"), ("jpeg", image_bytes((4, 4), "JPEG")),
                            ("svg", FAKE_SVG), ("truncated", SHEET[: len(SHEET) // 2])):
            with self.subTest(label=label), self.assertRaises(assets.AssetError) as caught:
                assets.site_logo_light_png(data)
            self.assertEqual(str(caught.exception), "밝은 로고를 만들 수 없음")

    def test_school_signature_rule_is_not_shared_with_the_site_logos(self):
        # 공식 로고의 규칙(파랑만 남기고 밝을수록 투명하게)을 사이트 로고에 쓰면 연두색 표식이 지워지고 알파가 바뀐다.
        green, gray = (144, 216, 33, 255), (128, 128, 128, 255)
        self.assertEqual(self.convert(green, gray), [green, gray])
        _, _, _, raw = pixels_of(assets.light_logo_png(fake_logo_bytes([green, gray])))
        self.assertEqual([tuple(raw[at:at + 4]) for at in (0, 4)], [(255, 255, 255, 45), (255, 255, 255, 146)])

    def test_repository_png_logos_change_only_their_dark_lettering(self):
        # 저장소의 실제 로고 두 장을 읽기만 한다. (글자 픽셀 수, 색이 있는 픽셀 수, 회색 픽셀 수)는 보이는 픽셀만 센 값이다.
        expected = {"site-onekit.png": (1191, 1691, 0), "site-biskit.png": (3394, 476, 15)}
        for logo in REAL_SITE_LOGOS[:2]:
            with self.subTest(name=logo.name):
                original = assets.site_logo(assets.read_site_logo(logo), logo)
                light = assets.site_logo_light(original, logo)
                with Image.open(BytesIO(light)) as image:
                    self.assertEqual((image.format, image.mode, image.size), ("PNG", "RGBA", logo.dimensions))
                before, after = rgba_pixels(original), rgba_pixels(light)
                self.assertEqual(len(before), len(after))
                # 알파 채널은 한 픽셀도 다르지 않다.
                self.assertEqual([pixel[3] for pixel in after], [pixel[3] for pixel in before])
                lettering = coloured = gray = 0
                for old, new in zip(before, after):
                    strongest, weakest = max(old[:3]), min(old[:3])
                    if strongest - weakest <= 48 and strongest <= 96:
                        # 검정에 가까운 무채색(글자와 그 가장자리)만 흰색이 된다.
                        self.assertEqual(new[:3], (255, 255, 255))
                        lettering += old[3] > 0
                    else:
                        # 색이 있는 표식과 회색 구분선은 색까지 그대로다.
                        self.assertEqual(new, old)
                        if old[3] > 0:
                            coloured += strongest - weakest > 48
                            gray += strongest - weakest <= 48
                self.assertEqual((lettering, coloured, gray), expected[logo.name])
                # 경계에 걸친 픽셀이 없다. 보이는 픽셀은 글자(차이 13·밝기 35 이하), 회색 구분선(128), 색이 있는 표식(차이 146 이상)뿐이다.
                for pixel in before:
                    if pixel[3] == 0:
                        continue
                    strongest, chroma = max(pixel[:3]), max(pixel[:3]) - min(pixel[:3])
                    self.assertTrue(chroma >= 146 or (chroma <= 13 and (strongest <= 35 or strongest == 128)), pixel)

    def test_light_svg_changes_only_the_named_text_fills(self):
        light = assets.site_logo_light_svg(FAKE_SVG, FAKE_SVG_FILLS)
        self.assertEqual(light, FAKE_SVG.replace(b"fill:#101010;", b"fill:#FFFFFF;")
                         .replace(b"fill:#202020;", b"fill:#FFFFFF;"))
        self.assertEqual(len(light), len(FAKE_SVG))
        # 색이 있는 표식과 그라데이션은 그대로이고, 밝은 판도 내용 검사를 지난다.
        for kept in (b".c{fill:#0060A0;}", b".d{fill:url(#fade);}", b"stop-color:#DDEEFF", b"stop-color:#0060A0"):
            self.assertIn(kept, light)
        self.assertIsNone(assets.check_logo_svg(light))
        # 색을 적지 않으면 아무것도 바꾸지 않는다.
        self.assertEqual(assets.site_logo_light_svg(FAKE_SVG, ()), FAKE_SVG)

    def test_light_svg_stops_when_a_text_fill_is_missing_or_used_elsewhere(self):
        text = FAKE_SVG.decode("utf-8")
        for label, data, fills in (
            ("missing", FAKE_SVG, ("#101010", "#303030")),
            ("declared twice", text.replace(".c{fill:#0060A0;}", ".c{fill:#101010;}").encode(), FAKE_SVG_FILLS),
            ("used as an attribute", text.replace('<polygon class="c"', '<polygon fill="#202020"').encode(),
             FAKE_SVG_FILLS),
            ("other colour", text.replace("fill:#101010;", "fill:#10101a;").encode(), FAKE_SVG_FILLS),
        ):
            with self.subTest(label=label), self.assertRaises(assets.AssetError) as caught:
                assets.site_logo_light_svg(data, fills)
            self.assertEqual(str(caught.exception), "사이트 로고 SVG의 글자색 선언을 찾지 못함")

    def test_repository_library_logo_changes_only_its_two_text_fills(self):
        logo = REAL_SITE_LOGOS[2]
        original = assets.site_logo(assets.read_site_logo(logo), logo)
        light = assets.site_logo_light(original, logo)
        before, after = original.decode("utf-8").split("\n"), light.decode("utf-8").split("\n")
        self.assertEqual(len(before), len(after))
        changed = [(old, new) for old, new in zip(before, after) if old != new]
        self.assertEqual(changed, [("\t.st0{fill:#4D4D4D;}", "\t.st0{fill:#FFFFFF;}"),
                                   ("\t.st1{fill:#231815;}", "\t.st1{fill:#FFFFFF;}")])
        # 파랑 세모와 그라데이션 공은 그대로다. 글자색은 밝은 판에 남지 않는다.
        for kept in ("\t.st2{fill:#005D94;}", "\t.st3{fill:url(#SVGID_1_);}"):
            self.assertIn(kept, after)
        self.assertEqual(light.count(b"stop-color"), 3)
        for color in logo.dark_fills:
            self.assertNotIn(color.encode(), light)
        self.assertIsNone(assets.check_logo_svg(light))


class TestSiteLogoPreparation(unittest.TestCase):
    """준비 스크립트가 사이트 로고 여섯 파일을 저장소 원본으로 만드는지 본다. 가상 로고는 메모리에만 있다."""

    @classmethod
    def setUpClass(cls):
        png = fake_logo_bytes([(17, 17, 17, 255), (13, 136, 191, 255), (0, 0, 0, 0)])
        cls.sources = {"site-one.png": png, "site-two.svg": FAKE_SVG}
        cls.logos = (fictional_site_logo(png, "site-one.png", dimensions=(3, 1)),
                     fictional_site_logo(FAKE_SVG, "site-two.svg", dark_fills=FAKE_SVG_FILLS))
        cls.names = ["site-one.png", "site-one-light.png", "site-two.svg", "site-two-light.svg"]

    def setUp(self):
        for name in ("CAMPUS_PHOTOS", "TITLE_IMAGES"):
            patcher = patch.object(assets, name, ())
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, reader, written, logs, events=None, logos=None):
        def writer(path, data):
            self.assertEqual(path.parent, assets.ASSET_DIR)
            if events is not None:
                events.append(path.name)
            written[path.name] = data

        def downloader(url):
            if events is not None:
                events.append("download")
            raise TimeoutError("fictional timeout")

        return run_prepare(site_logos=self.logos if logos is None else logos, site_logo_reader=reader,
                           downloader=downloader, writer=writer, report=logs.append)

    def test_originals_are_copied_and_light_variants_are_made_before_any_download(self):
        written, logs, events = {}, [], []
        reader = Mock(side_effect=lambda logo: self.sources[logo.name])
        self.assertEqual(self.run_main(reader, written, logs, events), 0)
        # 동작 시트 다음, 내려받기보다 먼저 준비한다. 학교 서버가 모두 막혀도 로고는 준비된다.
        self.assertEqual(events, [SPRITE_NAME, *self.names, "download"])
        self.assertEqual(logs[:5], [f"{name}: 준비 완료" for name in (SPRITE_NAME, *self.names)])
        # 원본은 읽은 바이트 그대로이고, 밝은 판은 검사를 마친 원본으로 만든다.
        self.assertIs(written["site-one.png"], self.sources["site-one.png"])
        self.assertEqual(written["site-two.svg"], FAKE_SVG)
        self.assertEqual(rgba_pixels(written["site-one-light.png"]),
                         [(255, 255, 255, 255), (13, 136, 191, 255), (255, 255, 255, 0)])
        self.assertEqual(written["site-two-light.svg"], assets.site_logo_light_svg(FAKE_SVG, FAKE_SVG_FILLS))
        # 로고마다 한 번만 읽는다. 밝은 판을 만들 때 다시 읽지 않는다.
        self.assertEqual([call.args[0].name for call in reader.call_args_list], ["site-one.png", "site-two.svg"])

    def test_tampered_or_unreadable_logo_keeps_both_previous_files_and_the_rest_continue(self):
        tampered = self.sources["site-one.png"] + b"\x00"
        unsafe = FAKE_SVG.replace(b"</svg>", b"<script>alert(1)</script></svg>")
        cases = (
            ("tampered png", {"site-one.png": tampered}, "사이트 로고 바이트 수 불일치", self.logos),
            ("missing png", {"site-one.png": FileNotFoundError("fictional/private/path")}, "FileNotFoundError",
             self.logos),
            ("unsafe svg", {"site-two.svg": unsafe}, "사이트 로고 SVG에 허용하지 않은 요소가 있음",
             (self.logos[0], fictional_site_logo(unsafe, "site-two.svg", dark_fills=FAKE_SVG_FILLS))),
            ("unreadable svg", {"site-two.svg": PermissionError("fictional")}, "PermissionError", self.logos),
        )
        for label, replaced, reason, logos in cases:
            with self.subTest(label=label):
                (failed,) = replaced
                sources = {**self.sources, **replaced}

                def read(logo):
                    if isinstance(sources[logo.name], Exception):
                        raise sources[logo.name]
                    return sources[logo.name]

                reader = Mock(side_effect=read)
                written = {name: b"previous" for name in self.names}
                logs = []
                self.assertEqual(self.run_main(reader, written, logs, logos=logos), 0)
                failed_names = [failed, failed.replace(".", "-light.")]
                # 원본이 검사를 통과하지 못하면 밝은 판도 같은 사유로 만들지 않아, 두 파일 모두 이전 것이 남는다.
                for name in self.names:
                    self.assertEqual(written[name] == b"previous", name in failed_names, name)
                self.assertEqual([line for line in logs if "준비 실패" in line and line.startswith("site-")],
                                 [f"{name}: 준비 실패 ({reason})" for name in failed_names])
                self.assertEqual(sum("준비 완료" in line and line.startswith("site-") for line in logs), 2)
                # 실패한 로고도 한 번만 읽고, 사유에 경로나 예외 글을 옮기지 않는다.
                self.assertEqual(reader.call_count, 2)
                self.assertNotIn("fictional", "".join(logs))

    def test_light_variant_failure_keeps_the_verified_original(self):
        # 밝은 판만 만들지 못하면(글자색 선언이 없는 SVG) 원본은 준비되고 밝은 판만 빠진다.
        logos = (self.logos[0], fictional_site_logo(FAKE_SVG, "site-two.svg", dark_fills=("#ABCDEF",)))
        written, logs = {}, []
        self.run_main(lambda logo: self.sources[logo.name], written, logs, logos=logos)
        self.assertEqual(sorted(name for name in written if name.startswith("site-")),
                         ["site-one-light.png", "site-one.png", "site-two.svg"])
        self.assertIn("site-two-light.svg: 준비 실패 (사이트 로고 SVG의 글자색 선언을 찾지 못함)", logs)

    def test_write_failure_of_one_file_does_not_stop_the_rest(self):
        written, logs = {}, []

        def writer(path, data):
            if path.name == "site-one.png":
                raise OSError("fictional write failure")
            written[path.name] = data

        run_prepare(site_logos=self.logos, site_logo_reader=lambda logo: self.sources[logo.name],
                    downloader=Mock(side_effect=OSError("fictional offline")), writer=writer, report=logs.append)
        self.assertEqual(sorted(name for name in written if name.startswith("site-")),
                         ["site-one-light.png", "site-two-light.svg", "site-two.svg"])
        self.assertIn("site-one.png: 준비 실패 (OSError)", logs)

    def test_default_run_prepares_the_six_repository_files_without_the_network(self):
        # 읽기 함수를 넘기지 않으면 저장소의 실제 로고를 읽는다. 내려받기가 모두 막혀도 여섯 파일이 준비된다.
        written, logs = {}, []
        with patch.object(assets, "download", side_effect=OSError("fictional offline")) as download:
            self.assertEqual(run_prepare(site_logos=REAL_SITE_LOGOS, report=logs.append,
                                         writer=lambda path, data: written.__setitem__(path.name, data)), 0)
        self.assertEqual([name for name in written if name.startswith("site-")], list(SITE_LOGO_NAMES))
        for logo in REAL_SITE_LOGOS:
            with self.subTest(name=logo.name):
                self.assertEqual(sha256(written[logo.name]).hexdigest(), logo.sha256)
                self.assertNotEqual(written[logo.light_name], written[logo.name])
                self.assertIn(f"{logo.name}: 준비 완료", logs)
                self.assertIn(f"{logo.light_name}: 준비 완료", logs)
        # 받으려 한 주소에 사이트 로고의 주소는 없다.
        self.assertFalse({call.args[0] for call in download.call_args_list} & {logo.url for logo in REAL_SITE_LOGOS})

    def test_site_logo_names_are_served_with_their_media_types_and_the_originals_folder_is_not(self):
        for logo in REAL_SITE_LOGOS:
            media_type = "image/svg+xml" if logo.dimensions is None else "image/png"
            for name in (logo.name, logo.light_name):
                with self.subTest(name=name):
                    self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES.get(name), media_type)
        # 화면(chat.js)이 요청하는 사이트 로고 주소는 준비 스크립트가 만드는 여섯 이름과 같다.
        script = (web_main.CHAT_WEB_DIR / "assets" / "chat.js").read_text(encoding="utf-8")
        self.assertEqual(sorted(name for name in asset_names(script) if name.startswith("site-")),
                         sorted(SITE_LOGO_NAMES))
        # 원본 폴더는 어떤 모양의 주소로도 닿지 않는다. 디스크를 보지도 않는다.
        with (
            patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")),
            patch.object(web_main, "FileResponse", side_effect=AssertionError("내주면 안 됨")),
        ):
            for name in ("art/site-library.svg", "../art/site-library.svg", "..\\art\\site-onekit.png",
                         "%2e%2e/art/site-biskit.png", "site-library.SVG", "site-lms.png", "site-library.svg.bak"):
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)

    def test_screen_never_draws_a_png_logo_larger_than_its_source(self):
        # 카드의 로고 높이(chat.css)는 PNG 원본의 높이 이하다. 원본보다 크게 늘려 그리면 흐려진다.
        styles = (web_main.CHAT_WEB_DIR / "assets" / "chat.css").read_text(encoding="utf-8")

        def drawn_heights(selector):
            return [int(value) for value in
                    re.findall(re.escape(selector) + r" \{[^}]*?\bheight: (\d+)px;", styles)]

        # 보통 26px(480px 이하 22px)이고, 크게 그리는 그림 자리(data-size="tall")는 36px(480px 이하 30px)다.
        usual = drawn_heights(".quicklink-logo > img")
        tall = drawn_heights('.quicklink-logo[data-size="tall"] > img')
        self.assertEqual((usual, tall), ([26, 22], [36, 30]))
        # 화면의 목록(chat.js)에서 로고마다 밝은 판 이름, 원본 크기, 크게 그리라는 표시를 읽는다.
        script = (web_main.CHAT_WEB_DIR / "assets" / "chat.js").read_text(encoding="utf-8")
        listed = {name: (light, int(width), int(height), bool(mark)) for name, light, width, height, mark in re.findall(
            r'logo: \{ original: "/chat-assets/([\w.-]+)", reversed: "/chat-assets/([\w.-]+)", '
            r'width: (\d+), height: (\d+)(, tall: true)? \}', script)}
        self.assertEqual(list(listed), [assets.LOGO_NAME, *(logo.name for logo in REAL_SITE_LOGOS)])
        self.assertEqual(script.count("logo: {"), len(listed))
        # 크게 그리는 것은 BISKIT 로고 하나다. 그림에 표어와 시스템 이름이 함께 들어 있어 같은 높이로는 이름 글자가 작다.
        self.assertEqual([name for name, (_, _, _, mark) in listed.items() if mark], ["site-biskit.png"])
        # 목록에 적은 밝은 판 이름과 원본 크기가 실제 그림과 같다.
        self.assertEqual(listed[assets.LOGO_NAME], (assets.LIGHT_LOGO_NAME, 782, 113, False))
        for logo in REAL_SITE_LOGOS:
            with self.subTest(name=logo.name):
                self.assertEqual(listed[logo.name][0], logo.light_name)
                if logo.dimensions:
                    self.assertEqual(listed[logo.name][1:3], logo.dimensions)
        # 로고마다 화면이 그리는 가장 큰 높이가 원본 높이를 넘지 않는다. SVG(도서관)는 크기와 상관없이 또렷하다.
        checked = {}
        for name, (_, _, height, mark) in listed.items():
            if name.endswith(".png"):
                checked[name] = (max(tall if mark else usual), height)
                self.assertLessEqual(*checked[name], name)
        # (화면이 그리는 가장 큰 높이, 원본 높이). 큰 높이 36px도 BISKIT 원본 60px 안이다.
        self.assertEqual(checked, {"kumoh-signature.png": (26, 113), "site-onekit.png": (26, 40),
                                   "site-biskit.png": (36, 60)})


class TestBrandAssetRoutes(unittest.TestCase):
    def test_missing_brand_assets_return_404(self):
        with patch.object(Path, "is_file", return_value=False):
            for name in SERVED_PNG_NAMES:
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)
                    self.assertEqual(response.headers['cache-control'], 'no-cache')

    def test_existing_brand_assets_have_png_media_type(self):
        png = image_bytes((2, 2))

        def memory_response(path, *, media_type, headers):
            self.assertIn(path.name, SERVED_PNG_NAMES)
            return web_main.Response(content=png, media_type=media_type, headers=headers)

        with (
            patch.object(Path, "is_file", return_value=True),
            patch.object(web_main, "FileResponse", side_effect=memory_response),
        ):
            for name in SERVED_PNG_NAMES:
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers["content-type"], "image/png")
                    self.assertEqual(response.body, png)
                    self.assertEqual(response.headers['cache-control'], 'no-cache')

    def test_retired_pose_images_and_the_art_folder_are_not_served(self):
        self.assertFalse(set(RETIRED_POSE_NAMES) & set(web_main.CHAT_WEB_MEDIA_TYPES))
        self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[SPRITE_NAME], "image/png")
        # 예전에 만든 낱장 그림이 디스크에 남아 있어도 내주지 않는다. 디스크를 보지도 않는다.
        # 원본 폴더(`art/`)와 칸 배치 파일은 어떤 모양의 주소로도 닿지 않는다.
        names = (*RETIRED_POSE_NAMES, "art/techmo-sprite.png", "art",
                 "../art/techmo-sprite.png", "..\\art\\techmo-sprite.png",
                 "art\\techmo-sprite.png", "%2e%2e/art/techmo-sprite.png",
                 "techmo_layout.json", "../techmo_layout.json")
        with (
            patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")),
            patch.object(web_main, "FileResponse", side_effect=AssertionError("내주면 안 됨")),
        ):
            for name in names:
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)

    def test_missing_campus_photos_return_404(self):
        with patch.object(Path, "is_file", return_value=False):
            for name in PHOTO_NAMES:
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)
                    self.assertEqual(response.headers['cache-control'], 'no-cache')

    def test_existing_campus_photos_have_jpeg_media_type(self):
        jpg = photo_bytes("navy", size=(2, 2))

        def memory_response(path, *, media_type, headers):
            self.assertIn(path.name, PHOTO_NAMES)
            return web_main.Response(content=jpg, media_type=media_type, headers=headers)

        with (
            patch.object(Path, "is_file", return_value=True),
            patch.object(web_main, "FileResponse", side_effect=memory_response),
        ):
            for name in PHOTO_NAMES:
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers["content-type"], "image/jpeg")
                    self.assertEqual(response.body, jpg)
                    self.assertEqual(response.headers['cache-control'], 'no-cache')

    def test_title_lettering_is_served_as_png_and_missing_file_is_404(self):
        png = image_bytes((2, 2))
        served = []

        def memory_response(path, *, media_type, headers):
            served.append(path.name)
            return web_main.Response(content=png, media_type=media_type, headers=headers)

        for name in (TITLE_NAME, MAIN_TITLE_NAME):
            with self.subTest(name=name):
                with patch.object(Path, "is_file", return_value=False):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)
                    self.assertEqual(response.headers['cache-control'], 'no-cache')
                with (
                    patch.object(Path, "is_file", return_value=True),
                    patch.object(web_main, "FileResponse", side_effect=memory_response),
                ):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers["content-type"], "image/png")
                    self.assertEqual(response.body, png)
                    self.assertEqual(response.headers['cache-control'], 'no-cache')
        self.assertEqual(served, [TITLE_NAME, MAIN_TITLE_NAME])
        # 글꼴 파일 이름과 취소한 붓글씨 그림 이름으로는 아무것도 내주지 않는다.
        with patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")):
            for name in ("Gugi-Regular.ttf", "title-lettering.ttf", "main-lettering.ttf",
                         RETIRED_TITLE_NAME):
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)

    def test_requests_from_the_retired_and_current_title_paths(self):
        # 화면이 옛 주소를 부르면 그림을 준비해 두어도 404다. 새 주소만 그림에 닿는다.
        png = image_bytes((2, 2))
        with (
            patch.object(Path, "is_file", return_value=True),
            patch.object(web_main, "FileResponse", side_effect=lambda path, *, media_type, headers:
                         web_main.Response(content=png, media_type=media_type, headers=headers)),
        ):
            statuses = {name: call_app(web_main.app, "GET", f"/chat-assets/{name}",
                                       allow_wait=True).status
                        for name in (RETIRED_TITLE_NAME, TITLE_NAME)}
        self.assertEqual(statuses, {RETIRED_TITLE_NAME: 404, TITLE_NAME: 200})

    def test_unlisted_photo_names_are_404_without_touching_the_disk(self):
        with patch.object(Path, "is_file", side_effect=AssertionError("읽으면 안 됨")):
            for name in ("campus-other.jpg", "campus-aerial.jpeg", "CAMPUS-AERIAL.JPG",
                         "campus-aerial.png"):
                with self.subTest(name=name):
                    response = call_app(web_main.app, "GET", f"/chat-assets/{name}", allow_wait=True)
                    self.assertEqual(response.status, 404)


# 화면 파일에 적힌 `/chat-assets/<파일 이름>` 주소. `?v=` 같은 뒤쪽 값은 이름에 넣지 않는다.
# 이름은 글자나 숫자로 끝난다. 설명 글에서 주소 뒤에 붙은 마침표를 이름으로 읽지 않기 위해서다.
_ASSET_ADDRESS = re.compile(r"/chat-assets/([A-Za-z0-9._-]*[A-Za-z0-9])")


def asset_names(text):
    return _ASSET_ADDRESS.findall(text)


class AssetReferences(HTMLParser):
    """HTML 태그의 속성 값에 적힌 화면 파일 주소를 모은다."""

    def __init__(self):
        super().__init__()
        self.names = []

    def handle_starttag(self, tag, attrs):
        for _, value in attrs:
            self.names.extend(asset_names(value or ""))


def html_asset_names(html):
    parser = AssetReferences()
    parser.feed(html)
    parser.close()
    return parser.names


def unlisted(names):
    """서버가 내주지 않는 이름만 순서대로 돌려준다."""
    return [name for name in names if name not in web_main.CHAT_WEB_MEDIA_TYPES]


class TestScreenAssetReferences(unittest.TestCase):
    """화면이 요청하는 그림 주소와 서버의 허용 목록이 어긋나지 않는지 본다.

    두 목록은 서로 다른 파일에 따로 적혀 있다. 한쪽 이름만 바뀌면 그림을 준비해 두어도
    화면의 요청이 404가 된다. 붓글씨 그림 이름을 `title-lettering.png`으로 바꿀 때 이
    어긋남이 두 번 났다. 그래서 화면 파일을 직접 읽어 허용 목록과 견준다.
    """

    def test_reader_finds_addresses_in_markup_styles_and_script(self):
        html = ('<link rel="stylesheet" href="/chat-assets/chat.css?v=abc">'
                '<img src="/chat-assets/kumoh-signature.png" alt="">'
                '<img srcset="/chat-assets/a.png 1x, /chat-assets/b.png 2x" alt="">'
                '<p>/chat-assets/in-text.png</p>')
        self.assertEqual(html_asset_names(html),
                         ["chat.css", "kumoh-signature.png", "a.png", "b.png"])
        self.assertEqual(asset_names('.pet { background: url("/chat-assets/techmo-sprite.png"); }'),
                         ["techmo-sprite.png"])
        self.assertEqual(asset_names("fetch('/chat-assets/campus-aerial.jpg'); '/chat-assets/' + name"),
                         ["campus-aerial.jpg"])
        self.assertEqual(asset_names("// 그림은 /chat-assets/techmo-sprite.png. 한 장이다."),
                         ["techmo-sprite.png"])

    def test_retired_title_address_is_reported_and_current_one_is_not(self):
        # 기존 재현 사례: 화면이 취소한 붓글씨 그림 주소를 그대로 요청한다.
        retired = f'<img src="/chat-assets/{RETIRED_TITLE_NAME}" alt="졸업까지, 아이오와 함께">'
        self.assertEqual(unlisted(html_asset_names(retired)), [RETIRED_TITLE_NAME])
        # 최신 사례: 새 주소는 허용 목록에 있다.
        current = f'<img src="/chat-assets/{TITLE_NAME}" alt="졸업까지, 아이오와 함께">'
        self.assertEqual(unlisted(html_asset_names(current)), [])
        # 스타일과 스크립트에 적힌 주소도 같은 기준으로 본다.
        self.assertEqual(unlisted(asset_names(f'url("/chat-assets/{RETIRED_TITLE_NAME}")')),
                         [RETIRED_TITLE_NAME])
        self.assertEqual(unlisted(asset_names(
            "'/chat-assets/campus-aerial.jpg', '/chat-assets/campus-other.jpg'")),
            ["campus-other.jpg"])

    def test_composer_addresses_are_allowed(self):
        html = ('<link rel="stylesheet" href="/chat-assets/composer.css">'
                '<link rel="stylesheet" href="/chat-assets/handwriting.css">'
                '<script src="/chat-assets/question-picks.js" defer></script>'
                '<script src="/chat-assets/handwriting.js" defer></script>')
        names = html_asset_names(html)
        self.assertEqual(sorted(names), ["composer.css", "handwriting.css", "handwriting.js", "question-picks.js"])
        self.assertEqual(unlisted(names), [])

    def test_every_address_the_screen_requests_is_served(self):
        read = lambda *parts: web_main.CHAT_WEB_DIR.joinpath(*parts).read_text(encoding="utf-8")
        requested = {
            "index.html": html_asset_names(read("index.html")),
            "chat.css": asset_names(read("assets", "chat.css")),
            "chat.js": asset_names(read("assets", "chat.js")),
        }
        # 화면은 적어도 스타일·스크립트·밝은 로고를 요청한다. 빈 목록이면 읽기가 잘못된 것이다.
        self.assertTrue({"chat.css", "chat.js", LIGHT_LOGO_NAME} <= set(requested["index.html"]))
        self.assertEqual(web_main.CHAT_WEB_MEDIA_TYPES[LIGHT_LOGO_NAME], "image/png")
        self.assertIn(LIGHT_LOGO_NAME, web_main.FINGERPRINTED_IMAGES)
        for source, names in requested.items():
            with self.subTest(source=source):
                self.assertEqual(unlisted(names), [],
                                 f"{source}이 요청하는 주소가 서버 허용 목록에 없습니다.")


if __name__ == "__main__":
    unittest.main()

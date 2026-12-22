"""배포 준비 때 테크모 동작 시트, 공식 로고와 밝은 로고, 교내 사이트 로고, 캠퍼스 사진, 제목 글자 그림을 검증해 준비한다."""

import colorsys
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from time import monotonic
from typing import NamedTuple
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

ASSET_DIR = Path(__file__).resolve().parents[1] / "app/chat_web/assets"
LOGO_URL = "https://www.kumoh.ac.kr/ko/sub01_01_08.do?mode=download&articleNo=536069&attachNo=157277"
LOGO_HASH = "1cc2997436ca4deffbdde78614e6def3141cc7381494cb8870557d257193b5cd"
LOGO_NAME = "kumoh-signature.png"
# 남색 띠 위에 판 없이 올리는 밝은 로고. 같은 공식 로고를 받아 배포 준비 때 바꿔 그린다.
# 파란 공은 그대로 두고, 나머지(검정 kit·회색 학교 이름·흰 바탕)는 흰색으로 바꿔 어두울수록 진하게 남긴다.
LIGHT_LOGO_NAME = "kumoh-signature-light.png"
# 파랑이 빨강보다 이보다 크면 원래 색을 둔다. 채도는 보지 않는다. 공 안의 밝은 반사광은 채도가 낮아(0.2 안팎),
# 채도로 거르면 반사광이 투명해져 어두운 바탕에서 공에 구멍이 난 것처럼 보인다(2026-12-09에 고침).
LIGHT_KEEP_BLUE_OVER_RED = 20
LIGHT_ALPHA_GAIN = 1.15  # 알파 = 원래 알파 × min(1, (1 − 명도) × 이 값)
LIGHT_WHITE = (255, 255, 255)
MAX_DOWNLOAD = 1024 * 1024
MAX_ENTRY = 1024 * 1024
REQUEST_TIMEOUT = 5
TOTAL_TIMEOUT = 20
# 그림 묶음(스프라이트 시트)의 칸 크기·한 줄의 칸 수·동작별 프레임 수는 이 파일 한 곳에 둔다.
# 서버가 같은 파일을 화면에 넘기므로 화면과 그림이 어긋나지 않는다.
TECHMO_LAYOUT_PATH = ASSET_DIR.parent / "techmo_layout.json"
# 공식 테크모를 바탕으로 새로 그린 동작 시트. 저장소에 보관하므로 내려받지 않는다.
# 그림을 바꾸면 지문도 함께 고친다. 지문이 다른 파일은 화면에 내려 주지 않는다.
TECHMO_SPRITE_NAME = "techmo-sprite.png"
TECHMO_SPRITE_SOURCE = ASSET_DIR.parent / "art" / TECHMO_SPRITE_NAME
TECHMO_SPRITE_HASH = "8c514828197766d281f0eb60a9f6af5d015f4c44a5a4cc3bee1a7754133258af"


class CampusPhoto(NamedTuple):
    """배경 사진 한 장의 저장 이름, 원본 주소, 바이트 수, 내용 지문(SHA-256)."""

    name: str
    url: str
    size: int
    sha256: str


# 2026-11-14에 확인한 값. 화면이 보여 주는 순서와 같다.
CAMPUS_PHOTOS = (
    CampusPhoto("campus-aerial.jpg", "https://www.kumoh.ac.kr/_res/ko/img/sub05/bg_subvisual_pc.jpg",
                583939, "8faafc7fd7e7aab32534db748751786cac4ce274b7b90502f1458e383bbab710"),
    CampusPhoto("campus-hill.jpg", "https://www.kumoh.ac.kr/_res/ko/img/sub01/bg_subvisual_pc.jpg",
                436640, "dbc71342b577655fd9e08e2e7e7b50631da92e676a0be8f227bdc80d960326cb"),
    CampusPhoto("campus-gate.jpg", "https://www.kumoh.ac.kr/_res/ko/img/sub06/bg_subvisual_pc.jpg",
                346802, "69f8c4620bf576cc8290a3bd122db80761a1e5e270edafbf7f77f9ff81cba3c1"),
    CampusPhoto("campus-field.jpg", "https://www.kumoh.ac.kr/_res/ko/img/sub04/bg_subvisual_pc.jpg",
                299358, "eb5c46f8a47e642e22a2dbbc55248a7eefcffb00d43f997f76459c65445555a5"),
)
PHOTO_DIMENSIONS = (1920, 280)
# 공식 로고 PNG와 캠퍼스 사진 원본은 저장소의 `art/`에 보관한다(저장소 소유자 결정, 2026-12-05).
# 운영 서버가 로고와 사진 주소에 404로 답했기 때문이다. 배포 준비 때 받기가 실패한 것으로 보인다.
# 보관한 파일도 받은 파일과 같은 지문·형식·크기 검사를 거친다. 파일이 없는 원본만 주소에서 받는다.
ART_DIR = ASSET_DIR.parent / "art"
STORED_SOURCES = {
    LOGO_URL: ART_DIR / LOGO_NAME,
    **{photo.url: ART_DIR / photo.name for photo in CAMPUS_PHOTOS},
}


class SiteLogo(NamedTuple):
    """교내 사이트 로고 한 장의 저장 이름, 밝은 판 이름, 출처 주소, 바이트 수, 내용 지문(SHA-256)과 형식별 값.

    PNG는 `dimensions`에 가로·세로 화소를 적는다. SVG는 `dimensions`를 비우고, 밝은 판에서 흰색으로 바꿀
    글자색을 `dark_fills`에 적는다.
    """

    name: str
    light_name: str
    url: str
    size: int
    sha256: str
    dimensions: tuple | None = None
    dark_fills: tuple = ()


# 바닥 띠 「교내 주요 사이트」 카드에 올리는 사이트 로고(저장소 소유자 요청, 2026-12-21: 로고 위주로 한눈에 알아보게).
# 2026-12-22에 각 사이트에서 받은 파일을 저장소의 `art/`에 그대로 보관한다. 주소는 출처로 적어 둔 것이고,
# 스크립트는 이 주소에 요청하지 않는다(`download`가 거부한다). 화면이 카드에 놓는 순서와 같다.
# 학습관리시스템(LMS)은 제 로고가 없어(로그인 쪽에 Canvas 제품 로고와 학교 심벌뿐이다) 넣지 않는다.
SITE_LOGOS = (
    SiteLogo("site-onekit.png", "site-onekit-light.png",
             "https://onekit.kumoh.ac.kr/eXPortal/kit/images/logo_onekit.png",
             2912, "dc8b65cbc59fbb2f855dae95d25f4446d59affe0a1d31b0e8928e4c89f983d44", (160, 40)),
    SiteLogo("site-biskit.png", "site-biskit-light.png",
             "https://biskit.kumoh.ac.kr/common/1user/common/css/images/com_/logo_sub.png",
             5355, "8730456b85d8bb5588dad57b4f15e41f81cd84c5749e956d0757108a2b0987f7", (268, 60)),
    SiteLogo("site-library.svg", "site-library-light.svg",
             "https://library.kumoh.ac.kr/assets/images/kit/common/logo.svg",
             6862, "18380a97eb00c266945171a7b37b6226ba62159a5974016f3ea3caf0a6fdbac0",
             dark_fills=("#4D4D4D", "#231815")),
)
# 사이트 로고의 밝은 판(다크 테마의 어두운 카드용) 규칙. 색 성분 가운데 가장 큰 값과 가장 작은 값의 차이가
# SITE_LIGHT_MAX_CHROMA 이하이고(무채색) 가장 큰 값이 SITE_LIGHT_MAX_VALUE 이하인(어두운) 픽셀, 곧 검정에 가까운
# 글자만 흰색으로 바꾼다. 알파는 건드리지 않는다. 두 로고의 글자는 차이 13 이하·밝기 35 이하이고, 색이 있는 표식은
# 차이 146 이상이라 두 경계 모두 넉넉히 떨어져 있다. BISKIT의 회색 구분선(128)은 글자가 아니라 그대로 둔다.
SITE_LIGHT_MAX_CHROMA = 48
SITE_LIGHT_MAX_VALUE = 96
SITE_LIGHT_FILL = "#FFFFFF"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
# 사이트 로고 SVG에 허용하는 요소. 묶음·도형·그라데이션·스타일뿐이다. 스크립트, 바깥 문서나 그림을 담는 요소,
# 움직임 요소는 이 목록에 없어 거부된다.
SVG_ALLOWED_ELEMENTS = frozenset({
    "svg", "g", "defs", "title", "desc", "style", "path", "rect", "circle", "ellipse", "line", "polyline",
    "polygon", "linearGradient", "radialGradient", "stop",
})
# 사진은 로고보다 크고 학교 서버가 느릴 때가 있어 한도를 따로 넉넉히 둔다.
# 4초·10초였을 때 실제 배포 준비에서 한 장이 시간 초과로 빠졌다.
PHOTO_REQUEST_TIMEOUT = 15  # 요청 하나가 응답 없이 기다리는 시간
PHOTO_TOTAL_TIMEOUT = 60  # 사진 한 장에 쓰는 전체 시간. 다시 시도한 시간도 여기에 든다
PHOTO_ATTEMPTS = 2  # 시간 초과나 연결 오류면 한 장당 한 번 더 받는다
# 학교 서버는 브라우저가 보낸 것처럼 보이지 않는 사진 요청에 143바이트 HTML 오류를 준다.
PHOTO_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"),
    "Referer": "https://www.kumoh.ac.kr/ko/index.do",
}


class FontSource(NamedTuple):
    """글꼴 하나의 주소·바이트 수·지문(SHA-256)."""

    url: str
    size: int
    sha256: str


class TitleImage(NamedTuple):
    """제목 그림의 저장 이름과, 글자를 그릴 글꼴의 주소·바이트 수·지문(SHA-256), 그릴 글귀.

    `lines`를 비우면 로그인 화면 글귀(`TITLE_LINES`)를 그린다.
    `second`가 있으면 글귀 조각 가운데 셋째 값이 `SECOND_FONT`인 조각만 그 글꼴로 그린다.
    중국어 그림의 「AIO」를 한국어·영어 그림과 같은 Gugi로 그리는 데 쓴다.
    """

    name: str
    url: str
    size: int
    sha256: str
    lines: tuple | None = None
    second: FontSource | None = None


OFFICIAL_HOST = "www.kumoh.ac.kr"
FONT_HOST = "raw.githubusercontent.com"
TITLE_FONT_SIZE = 172
TITLE_LINE_HEIGHT = 1.12  # 글자 크기의 배수
TITLE_MARGIN = 16
TITLE_WHITE = (255, 255, 255)
TITLE_YELLOW = (255, 209, 0)  # #FFD100
# 줄마다 (글자, 색) 조각을 왼쪽부터 이어 그린다.
TITLE_LINES = (
    (("졸업까지,", TITLE_WHITE),),
    (("아이오", TITLE_YELLOW), ("와 함께", TITLE_WHITE)),
)
# 메인 화면 제목. 한 줄이고 쉼표 뒤 빈칸까지 흰 조각에 넣는다.
MAIN_TITLE_LINES = (
    (("물어봐요, ", TITLE_WHITE), ("아이오", TITLE_YELLOW)),
)
# Gugi Regular. SIL Open Font License 1.1, Copyright (c) 2017 by TAE System & Typefaces Co.
# 글꼴 파일은 그림을 그릴 때만 메모리에서 쓰고 저장하거나 화면에 내려 주지 않는다.
TITLE_FONT_URL = ("https://raw.githubusercontent.com/google/fonts/16680f8688ffcd467d2eb2146a9ce0343404581d"
                  "/ofl/gugi/Gugi-Regular.ttf")
TITLE_FONT_BYTES = 990856
TITLE_FONT_HASH = "c0b1f979979cfc309fb2438fa9464f96173353e0c4842cc7a5919658184ed9d3"
# ZCOOL KuaiLe Regular. SIL Open Font License 1.1,
# Copyright 2018 The ZCOOL KuaiLe Project Authors (https://github.com/googlefonts/zcool-kuaile).
# 중국어 제목 그림의 한자를 그린다(저장소 소유자가 다섯 후보 가운데 고름, 2026-12-22). 「AIO」는 Gugi로 그린다.
ZH_TITLE_FONT = FontSource(
    "https://raw.githubusercontent.com/google/fonts/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
    "/ofl/zcoolkuaile/ZCOOLKuaiLe-Regular.ttf",
    1514968,
    "812a6fc1fe54b6d73a419245c32dfeba8aa33104d5be90d1cf6af082007cb71d",
)
GUGI_FONT = FontSource(TITLE_FONT_URL, TITLE_FONT_BYTES, TITLE_FONT_HASH)
# 글귀 조각의 셋째 값. 이 표시가 있는 조각은 그림의 둘째 글꼴(`TitleImage.second`)로 그린다.
SECOND_FONT = "second"
# 로그인 화면 머리글의 서비스 이름. 한 줄이고 띠 위의 다른 글자처럼 흰색이다.
# 서비스 이름은 화면에서 이 그림 한 곳에만 적는다(저장소 소유자 결정, 2026-12-10).
BRAND_TITLE_LINES = (
    (("금오공대 학사 안내", TITLE_WHITE),),
)
# 한국어·영어 그림 여섯 장은 같은 Gugi 글꼴을 한 번 받아 함께 쓴다.
TITLE_IMAGES = (
    TitleImage("title-lettering.png", TITLE_FONT_URL, TITLE_FONT_BYTES, TITLE_FONT_HASH),
    TitleImage("main-lettering.png", TITLE_FONT_URL, TITLE_FONT_BYTES, TITLE_FONT_HASH,
               MAIN_TITLE_LINES),
    TitleImage("title-lettering-en.png", TITLE_FONT_URL, TITLE_FONT_BYTES, TITLE_FONT_HASH,
               ((("To graduation,", TITLE_WHITE),),
                (("with ", TITLE_WHITE), ("AIO", TITLE_YELLOW)))),
    TitleImage("main-lettering-en.png", TITLE_FONT_URL, TITLE_FONT_BYTES, TITLE_FONT_HASH,
               ((("Ask ", TITLE_WHITE), ("AIO", TITLE_YELLOW)),)),
    TitleImage("brand-lettering.png", TITLE_FONT_URL, TITLE_FONT_BYTES, TITLE_FONT_HASH,
               BRAND_TITLE_LINES),
    TitleImage("brand-lettering-en.png", TITLE_FONT_URL, TITLE_FONT_BYTES, TITLE_FONT_HASH,
               ((("Kumoh Tech Academic Guide", TITLE_WHITE),),)),
    # 중국어 그림 세 장. 한자는 ZCOOL KuaiLe, 「AIO」는 Gugi다. 글귀는 화면의 중국어 글자 제목과 같다.
    TitleImage("title-lettering-zh.png", *ZH_TITLE_FONT,
               ((("直到毕业，", TITLE_WHITE),),
                (("与 ", TITLE_WHITE), ("AIO", TITLE_YELLOW, SECOND_FONT), (" 同行", TITLE_WHITE))),
               GUGI_FONT),
    TitleImage("main-lettering-zh.png", *ZH_TITLE_FONT,
               ((("问问 ", TITLE_WHITE), ("AIO", TITLE_YELLOW, SECOND_FONT)),),
               GUGI_FONT),
    TitleImage("brand-lettering-zh.png", *ZH_TITLE_FONT,
               ((("金乌工大学业指南", TITLE_WHITE),),)),
)


def title_fonts():
    """제목 그림이 쓰는 글꼴을 겹치지 않게 차례로 돌려준다."""
    seen = {}
    for title in TITLE_IMAGES:
        for font in (FontSource(title.url, title.size, title.sha256), title.second):
            if font is not None:
                seen.setdefault(font.url, font)
    return tuple(seen.values())


class AssetError(ValueError):
    """공개 로그에 남겨도 되는 고정 실패 사유임."""


class DeadlineExceeded(TimeoutError):
    """그림 하나에 준 전체 시간을 다 썼다. 요청 하나의 시간 초과와 달리 다시 시도하지 않는다."""


def check_url(url, host=OFFICIAL_HOST):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != host):
        raise AssetError("허용하지 않은 주소")


class OfficialRedirect(HTTPRedirectHandler):
    def __init__(self, *, clock=monotonic, deadline=None, request_timeout=REQUEST_TIMEOUT,
                 host=OFFICIAL_HOST):
        self.clock = clock
        self.deadline = deadline
        self.request_timeout = request_timeout
        self.host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.host)
        if self.deadline is not None:
            remaining = self.deadline - self.clock()
            if remaining <= 0:
                raise DeadlineExceeded("주소 이동 전체 시간 초과")
            req.timeout = min(self.request_timeout, remaining)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, *, opener=None, clock=monotonic, limit=None):
    """허용한 주소에서 제한된 크기와 시간 안에 읽는다.

    사진 주소에는 브라우저형 요청 헤더를 붙이고 사진용 시간 한도를 쓴다. 시간 초과나
    연결 오류가 나면 같은 전체 한도 안에서 한 번 더 받는다.
    글꼴 주소는 글꼴 저장소 안에서만 받고 글꼴용 크기 한도를 쓴다.
    로고 요청은 전과 같다.
    """
    is_photo = any(url == photo.url for photo in CAMPUS_PHOTOS)
    font_source = next((font for font in title_fonts() if font.url == url), None)
    is_font = font_source is not None
    if not is_photo and not is_font and url != LOGO_URL:
        raise AssetError("허용하지 않은 원본")
    host = FONT_HOST if is_font else OFFICIAL_HOST
    if limit is None:
        limit = font_source.size if is_font else MAX_DOWNLOAD
    request_timeout, total_timeout = (
        (PHOTO_REQUEST_TIMEOUT, PHOTO_TOTAL_TIMEOUT) if is_photo else (REQUEST_TIMEOUT, TOTAL_TIMEOUT)
    )
    deadline = clock() + total_timeout
    opener = opener or build_opener(OfficialRedirect(
        clock=clock, deadline=deadline, request_timeout=request_timeout, host=host)).open

    def read_once(timeout):
        # 시도마다 요청을 새로 만들고 처음부터 다시 읽는다. 앞 시도에서 받다 만 바이트는 버린다.
        target = Request(url, headers=PHOTO_HEADERS) if is_photo else url
        with opener(target, timeout=timeout) as response:
            check_url(response.geturl(), host)
            length = response.headers.get("Content-Length")
            if length is not None and int(length) > limit:
                raise AssetError("받는 크기 초과")
            result = bytearray()
            while True:
                remaining = deadline - clock()
                if remaining <= 0:
                    raise DeadlineExceeded("전체 시간 초과")
                # 실제 HTTPS 응답의 다음 읽기도 남은 전체 시간을 넘기지 않는다.
                raw = getattr(getattr(response, "fp", None), "raw", None)
                sock = getattr(raw, "_sock", None)
                if sock is not None:
                    sock.settimeout(min(request_timeout, remaining))
                read = getattr(response, "read1", response.read)
                chunk = read(min(65536, limit + 1 - len(result)))
                if clock() >= deadline:
                    raise DeadlineExceeded("전체 시간 초과")
                if not chunk:
                    return bytes(result)
                result.extend(chunk)
                if len(result) > limit:
                    raise AssetError("받는 크기 초과")

    attempts = PHOTO_ATTEMPTS if is_photo else 1
    for attempt in range(1, attempts + 1):
        timeout = request_timeout
        if attempt > 1:
            # 다시 받는 요청은 남은 전체 시간보다 오래 기다리지 않는다.
            timeout = min(request_timeout, deadline - clock())
            if timeout <= 0:
                raise DeadlineExceeded("전체 시간 초과")
        try:
            return read_once(timeout)
        except OSError as error:
            # 시간 초과와 연결 오류만 다시 시도한다. 둘 다 OSError의 한 갈래다.
            # 서버가 오류 상태로 답했거나(HTTPError) 전체 한도를 다 썼으면 다시 해도 같으므로 그만둔다.
            # 크기·주소 위반(AssetError)은 OSError가 아니라 여기 오지 않는다.
            if attempt == attempts or isinstance(error, (HTTPError, DeadlineExceeded)):
                raise


def logo_png(data, expected_hash=LOGO_HASH):
    """묶음 안에서 이름 대신 지문이 같은 PNG를 고른다.

    저장소에 보관한 로고는 묶음이 아니라 PNG 한 장이다. 받은 바이트의 지문이 이미 맞으면
    묶음을 풀지 않고 같은 형식·크기 검사만 한다.
    """
    def checked(candidate):
        with Image.open(BytesIO(candidate)) as image:
            if image.format != "PNG" or image.size != (782, 113):
                raise AssetError("로고 형식 또는 크기 불일치")
            image.load()
        return candidate

    if len(data) <= MAX_ENTRY and sha256(data).hexdigest() == expected_hash:
        return checked(data)
    with ZipFile(BytesIO(data)) as archive:
        for entry in archive.infolist():
            if entry.file_size > MAX_ENTRY or entry.is_dir():
                continue
            with archive.open(entry) as stream:
                candidate = stream.read(MAX_ENTRY + 1)
            if len(candidate) > MAX_ENTRY or sha256(candidate).hexdigest() != expected_hash:
                continue
            return checked(candidate)
    raise AssetError("로고 지문 불일치")


def light_logo_png(data):
    """검사를 마친 로고 PNG를 남색 바탕용 밝은 로고 PNG로 바꿔 돌려준다.

    픽셀마다 본다. B−R이 `LIGHT_KEEP_BLUE_OVER_RED`보다 크면(파란 공, 밝은 반사광까지) 그대로 둔다.
    나머지는 흰색으로 바꾸고 알파를 `round(원래 알파 × min(1, (1 − 명도) × LIGHT_ALPHA_GAIN))`로 정한다.
    명도는 HSV의 V(가장 큰 색 성분)다.
    흰 바탕은 투명이 되고, 검정 글자는 흰 글자, 회색 글자는 밝은 회색처럼 보인다.
    """
    return repainted_png(data, signature_light_pixel)


def signature_light_pixel(red, green, blue, alpha):
    """공식 로고의 픽셀 하나를 밝은 로고의 픽셀로 바꾼다. 규칙은 `light_logo_png`에 적었다."""
    if blue - red > LIGHT_KEEP_BLUE_OVER_RED:
        return red, green, blue, alpha
    _, _, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    return (*LIGHT_WHITE, round(alpha * min(1, (1 - value) * LIGHT_ALPHA_GAIN)))


def repainted_png(data, repaint):
    """PNG를 RGBA로 열어 픽셀마다 `repaint(빨강, 초록, 파랑, 알파)`가 돌려준 네 값으로 바꾼 PNG를 돌려준다.

    공식 로고와 사이트 로고의 밝은 판이 함께 쓴다. 픽셀을 어떻게 바꿀지는 `repaint`가 정한다.
    """
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format != "PNG":
                raise AssetError("밝은 로고를 만들 수 없음")
            image = source.convert("RGBA")
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise AssetError("밝은 로고를 만들 수 없음") from None
    raw = image.tobytes()
    result = bytearray(len(raw))
    for at in range(0, len(raw), 4):
        result[at:at + 4] = bytes(repaint(*raw[at:at + 4]))
    output = BytesIO()
    Image.frombytes("RGBA", image.size, bytes(result)).save(output, format="PNG")
    return output.getvalue()


def read_site_logo(logo):
    """저장소에 보관한 사이트 로고 한 장을 읽는다."""
    return (ART_DIR / logo.name).read_bytes()


def site_logo_png(data, logo):
    """보관한 사이트 로고 PNG가 확인해 둔 그림과 한 바이트도 다르지 않을 때만 읽은 바이트를 그대로 돌려준다.

    바이트 수 → 지문 → PNG 형식 → 색 모드(RGBA) → 크기 → 전체 디코딩 순서로 본다. 다시 저장하지 않는다.
    """
    if len(data) != logo.size:
        raise AssetError("사이트 로고 바이트 수 불일치")
    if sha256(data).hexdigest() != logo.sha256:
        raise AssetError("사이트 로고 지문 불일치")
    try:
        with Image.open(BytesIO(data)) as image:
            valid = image.format == "PNG" and image.mode == "RGBA" and image.size == logo.dimensions
            if valid:
                image.load()
    except (UnidentifiedImageError, OSError, SyntaxError):
        valid = False
    if not valid:
        raise AssetError("사이트 로고 형식 또는 크기 불일치")
    return data


def site_light_pixel(red, green, blue, alpha):
    """사이트 로고의 픽셀 하나를 밝은 판의 픽셀로 바꾼다. 검정에 가까운 무채색만 흰색이 되고 알파는 그대로다."""
    strongest, weakest = max(red, green, blue), min(red, green, blue)
    if strongest - weakest <= SITE_LIGHT_MAX_CHROMA and strongest <= SITE_LIGHT_MAX_VALUE:
        return (*LIGHT_WHITE, alpha)
    return red, green, blue, alpha


def site_logo_light_png(data):
    """검사를 마친 사이트 로고 PNG를 어두운 카드용 밝은 판으로 바꿔 돌려준다.

    어두운 글자만 흰색이 된다. 색이 있는 표식과 회색, 모든 픽셀의 알파는 원본 그대로다(`site_light_pixel`).
    """
    return repainted_png(data, site_light_pixel)


def check_logo_svg(data):
    """SVG에 스크립트·이벤트 속성·바깥 참조가 없는지 본다. 어긋나면 고정 사유로 멈춘다.

    - 문서 형식 선언(DOCTYPE)·엔티티 선언과, 맨 앞 XML 선언 말고 다른 처리 명령(`<?…?>`)이 없어야 한다.
    - 뿌리는 SVG 이름공간의 `svg`이고, 요소는 모두 `SVG_ALLOWED_ELEMENTS`에 있어야 한다(`script`는 없다).
    - 이름이 `on`으로 시작하는 속성이 없어야 한다.
    - `href`·`src` 속성(`xlink:href` 포함)과 `url(…)`은 같은 문서 안을 가리키는 `#…`만 쓴다.
    - 속성 값과 요소 안의 글(스타일 포함)에 `@import`, `javascript:`, 역슬래시(글자를 숨겨 적는 이스케이프)가 없어야 한다.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise AssetError("사이트 로고 SVG를 읽을 수 없음") from None
    upper = text.upper()
    declared = text.lstrip("\ufeff").startswith("<?xml ")
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper or text.count("<?") != (1 if declared else 0):
        raise AssetError("사이트 로고 SVG에 허용하지 않은 선언이 있음")
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        raise AssetError("사이트 로고 SVG를 읽을 수 없음") from None
    if root.tag != f"{{{SVG_NAMESPACE}}}svg":
        raise AssetError("사이트 로고 SVG를 읽을 수 없음")

    def check_text(value):
        lowered = (value or "").lower()
        targets = re.findall(r"url\(\s*[\"']?\s*([^)]*)", lowered)
        if (any(not target.startswith("#") for target in targets) or "@import" in lowered
                or "javascript:" in lowered or "\\" in lowered):
            raise AssetError("사이트 로고 SVG에 바깥 참조가 있음")

    for node in root.iter():
        namespace, _, local = node.tag[1:].partition("}") if node.tag.startswith("{") else ("", "", node.tag)
        if namespace != SVG_NAMESPACE or local not in SVG_ALLOWED_ELEMENTS:
            raise AssetError("사이트 로고 SVG에 허용하지 않은 요소가 있음")
        for name, value in node.attrib.items():
            attribute = name.rpartition("}")[2].lower()
            if attribute.startswith("on"):
                raise AssetError("사이트 로고 SVG에 이벤트 속성이 있음")
            if attribute in ("href", "src") and not value.strip().startswith("#"):
                raise AssetError("사이트 로고 SVG에 바깥 참조가 있음")
            check_text(value)
        check_text(node.text)
        check_text(node.tail)


def site_logo_svg(data, logo):
    """보관한 사이트 로고 SVG가 확인해 둔 파일과 같고 안전할 때만 그 바이트를 돌려준다.

    줄 끝을 LF로 맞춘 뒤 바이트 수 → 지문 → 내용 검사(`check_logo_svg`) 순서로 본다. 저장소 설정에 따라
    체크아웃한 글 파일의 줄 끝이 CRLF로 바뀔 수 있어서다. 돌려주는 바이트는 받은 원본과 같은 LF 파일이다.
    """
    data = data.replace(b"\r\n", b"\n")
    if len(data) != logo.size:
        raise AssetError("사이트 로고 바이트 수 불일치")
    if sha256(data).hexdigest() != logo.sha256:
        raise AssetError("사이트 로고 지문 불일치")
    check_logo_svg(data)
    return data


def site_logo_light_svg(data, dark_fills):
    """검사를 마친 사이트 로고 SVG에서 어두운 글자색만 흰색으로 바꾼 밝은 판을 돌려준다.

    색마다 `fill:<색>;` 선언이 정확히 한 번 있고 그 색이 다른 곳에 없어야 한다. 그 색 글자만 `#FFFFFF`로
    바뀌고 나머지 바이트는 원본 그대로다. 색이 있는 표식(파랑 세모와 그라데이션 공)은 건드리지 않는다.
    """
    text = data.decode("utf-8")
    for color in dark_fills:
        declaration = f"fill:{color};"
        if text.count(declaration) != 1 or text.count(color) != 1:
            raise AssetError("사이트 로고 SVG의 글자색 선언을 찾지 못함")
        text = text.replace(declaration, f"fill:{SITE_LIGHT_FILL};")
    result = text.encode("utf-8")
    check_logo_svg(result)
    return result


def site_logo(data, logo):
    """보관한 사이트 로고를 형식에 맞게 검사해 그 바이트를 돌려준다."""
    return site_logo_svg(data, logo) if logo.dimensions is None else site_logo_png(data, logo)


def site_logo_light(data, logo):
    """검사를 마친 사이트 로고로 어두운 카드용 밝은 판을 만든다."""
    return site_logo_light_svg(data, logo.dark_fills) if logo.dimensions is None else site_logo_light_png(data)


def load_techmo_layout(text=None):
    """칸 배치를 읽어 (칸 크기, 한 줄의 칸 수, ((동작 이름, 프레임 수), ...))로 돌려준다."""
    if text is None:
        text = TECHMO_LAYOUT_PATH.read_text(encoding="utf-8")

    def positive(value):
        return type(value) is int and value > 0

    try:
        layout = json.loads(text)
        cell, columns = layout["cell"], layout["columns"]
        motions = tuple((motion["name"], motion["frames"]) for motion in layout["motions"])
        names = [name for name, _ in motions]
        valid = (type(layout["version"]) is int and layout["version"] == 1
                 and positive(cell) and positive(columns) and bool(motions)
                 and len(set(names)) == len(names)
                 and all(positive(frames) and frames <= columns for _, frames in motions))
    except (ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise AssetError("테크모 칸 배치 형식 불일치")
    return cell, columns, motions


def read_techmo_sprite():
    """저장소에 보관한 동작 시트를 한 번 읽는다."""
    return TECHMO_SPRITE_SOURCE.read_bytes()


def techmo_sprite_png(data, expected_hash, layout_text=None):
    """저장소의 동작 시트가 확인해 둔 그림과 같을 때만 읽은 바이트를 그대로 돌려준다.

    지문 → PNG 형식 → 색 모드 → 크기 → 전체 디코딩 순서로 본다. 크기는 칸 배치 파일의
    `한 줄의 칸 수 × 칸 크기`, `줄 수 × 칸 크기`와 같아야 한다. 색 모드는 원래 RGBA여야 하며
    다른 모드를 RGBA로 바꿔 통과시키지 않는다. 다시 저장하지 않으므로 결과의 지문도 같다.
    """
    if sha256(data).hexdigest() != expected_hash:
        raise AssetError("테크모 시트 지문 불일치")
    cell, columns, motions = load_techmo_layout(layout_text)
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "PNG":
                raise AssetError("테크모 시트 형식 불일치")
            if image.mode != "RGBA":
                raise AssetError("테크모 시트 색 모드 불일치")
            if image.size != (columns * cell, len(motions) * cell):
                raise AssetError("테크모 시트 크기 불일치")
            image.load()
    except (UnidentifiedImageError, OSError, SyntaxError):
        # 그림으로 열리지 않거나 중간에 끊긴 파일.
        raise AssetError("테크모 시트를 열 수 없음") from None
    return data


def campus_jpeg(data, expected_size, expected_hash):
    """확인해 둔 사진과 한 바이트도 다르지 않을 때만 받은 바이트를 그대로 돌려준다.

    다시 압축하지 않는다. 바이트 수와 지문을 먼저 보므로 143바이트 HTML 오류는 그림을
    열기 전에 걸린다.
    """
    if len(data) != expected_size:
        raise AssetError("사진 바이트 수 불일치")
    if sha256(data).hexdigest() != expected_hash:
        raise AssetError("사진 지문 불일치")
    try:
        with Image.open(BytesIO(data)) as image:
            valid = image.format == "JPEG" and image.size == PHOTO_DIMENSIONS
            if valid:
                image.load()
    except (UnidentifiedImageError, OSError, SyntaxError):
        valid = False
    if not valid:
        raise AssetError("사진 형식 또는 크기 불일치")
    return data


def render_title(font, lines=None, second=None):
    """글자를 투명 바탕에 그리고, 글자가 실제로 차지한 영역에 여백만 남겨 PNG로 돌려준다.

    색을 곧바로 칠하면 글자 가장자리의 반투명 점이 어둡게 섞인다. 그래서 색마다 글자
    모양(농도)만 먼저 그린 뒤, 단색 판의 투명도로 끼워 넣는다.
    셋째 값이 `SECOND_FONT`인 조각은 `second` 글꼴로 그리고, 두 글꼴의 글자 바닥선(기준선)을 맞춘다.
    """
    lines = TITLE_LINES if lines is None else lines

    def font_of(part):
        if len(part) > 2 and part[2] == SECOND_FONT:
            if second is None:
                raise AssetError("둘째 글꼴이 없음")
            return second
        return font

    for drawing in {id(font_of(part)): font_of(part) for line in lines for part in line}.values():
        missing = drawing.getmask("\U0010ffff")
        missing_shape = (missing.size, bytes(missing))
        for character in set("".join(part[0] for line in lines for part in line if font_of(part) is drawing)):
            if character.isspace():
                continue
            glyph = drawing.getmask(character)
            if (glyph.size, bytes(glyph)) == missing_shape:
                raise AssetError("글꼴에 제목 글자가 없음")
    size = font.size
    pad = size  # 획이 글자 칸 밖으로 나가도 잘리지 않게 넉넉히 둔 뒤 잘라 낸다.
    widths = [sum(font_of(part).getlength(part[0]) for part in line) for line in lines]
    canvas = (int(max(widths)) + 2 * pad,
              int((len(lines) - 1) * TITLE_LINE_HEIGHT * size + size) + 2 * pad)
    shapes = {}
    for index, line in enumerate(lines):
        # 줄은 모두 같은 왼쪽 끝에서 시작한다.
        x = pad
        y = pad + index * TITLE_LINE_HEIGHT * size
        for part in line:
            text, color = part[0], part[1]
            drawing = font_of(part)
            shape = shapes.setdefault(color, Image.new("L", canvas, 0))
            # 글자는 위 끝(어센더) 기준으로 놓인다. 둘째 글꼴은 어센더 차이만큼 내려 바닥선을 첫 글꼴과 맞춘다.
            shift = font.getmetrics()[0] - drawing.getmetrics()[0] if drawing is not font else 0
            ImageDraw.Draw(shape).text((x, y + shift), text, fill=255, font=drawing)
            x += drawing.getlength(text)
    image = Image.new("RGBA", canvas, (*TITLE_WHITE, 0))
    for color, shape in shapes.items():
        layer = Image.new("RGBA", canvas, (*color, 0))
        layer.putalpha(shape)
        image = Image.alpha_composite(image, layer)
    visible = image.getchannel("A").getbbox()
    if visible is None:
        raise AssetError("제목 글자가 비어 있음")
    left, top, right, bottom = visible
    if min(left, top, canvas[0] - right, canvas[1] - bottom) < TITLE_MARGIN:
        raise AssetError("제목 글자가 그림 밖으로 나감")
    image = image.crop((left - TITLE_MARGIN, top - TITLE_MARGIN,
                        right + TITLE_MARGIN, bottom + TITLE_MARGIN))
    result = BytesIO()
    image.save(result, format="PNG")
    return result.getvalue()


def checked_font(data, expected_size, expected_hash):
    """확인해 둔 글꼴과 한 바이트도 다르지 않을 때만 제목 크기로 연다."""
    if len(data) != expected_size:
        raise AssetError("글꼴 바이트 수 불일치")
    if sha256(data).hexdigest() != expected_hash:
        raise AssetError("글꼴 지문 불일치")
    try:
        return ImageFont.truetype(BytesIO(data), TITLE_FONT_SIZE)
    except (OSError, ValueError):
        raise AssetError("글꼴을 열 수 없음") from None


def title_png(data, expected_size, expected_hash, lines=None, second=None):
    """확인해 둔 글꼴과 한 바이트도 다르지 않을 때만 그 글꼴로 제목 그림을 그린다.

    `lines`를 비우면 로그인 화면 글귀를 그린다. `second`는 둘째 글꼴의 (바이트, 바이트 수, 지문)이다.
    둘째 글꼴도 같은 검사를 거친다.
    """
    font = checked_font(data, expected_size, expected_hash)
    other = checked_font(*second) if second is not None else None
    return render_title(font, lines, other)


def stored_or_download(url):
    """저장소에 보관한 원본이 있으면 그 바이트를, 없으면 원본 주소에서 받은 바이트를 돌려준다.

    보관한 파일은 검사하지 않고 넘긴다. 지문·형식·크기는 받은 파일과 똑같이 뒤의 변환 함수가 본다.
    글꼴은 보관하지 않으므로 늘 받는다.
    """
    stored = STORED_SOURCES.get(url)
    if stored is not None and stored.is_file():
        return stored.read_bytes()
    return download(url)


def atomic_write(destination, data):
    """검증한 결과를 임시 파일에 모두 쓴 뒤 교체한다."""
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(*, downloader=stored_or_download, writer=atomic_write, report=print,
         sprite_reader=read_techmo_sprite, site_logo_reader=read_site_logo):
    def prepare(name, produce):
        """그림 하나를 만들어 쓰고 한 줄로 보고한다. 실패하면 쓰지 않아 기존 파일이 남는다."""
        try:
            writer(ASSET_DIR / name, produce())
            report(f"{name}: 준비 완료")
        except Exception as error:
            # 외부 응답·주소·파일 경로는 로그에 옮기지 않는다.
            reason = str(error) if isinstance(error, AssetError) else type(error).__name__
            report(f"{name}: 준비 실패 ({reason})")

    # 동작 시트는 저장소에 있어 내려받지 않는다. 내려받기보다 먼저 준비하므로
    # 학교 서버가 전부 막혀도 시트는 준비된다.
    prepare(TECHMO_SPRITE_NAME, lambda: techmo_sprite_png(sprite_reader(), TECHMO_SPRITE_HASH))

    # 교내 사이트 로고도 저장소에 있어 내려받지 않고, 내려받기보다 먼저 준비한다. 로고마다 한 번 읽어 검사한 바이트로
    # 원본과 밝은 판을 함께 만든다. 원본이 검사를 통과하지 못하면 밝은 판도 같은 사유로 만들지 않는다.
    for logo in SITE_LOGOS:
        checked = []

        def verified(logo=logo, checked=checked):
            if not checked:
                try:
                    checked.append(site_logo(site_logo_reader(logo), logo))
                except Exception as error:
                    checked.append(error)
            if isinstance(checked[0], Exception):
                raise checked[0]
            return checked[0]

        prepare(logo.name, verified)
        prepare(logo.light_name, lambda logo=logo, verified=verified: site_logo_light(verified(), logo))

    sources = {}

    def fetch(url):
        """주소마다 한 번만 읽거나 받는다. 실패도 기억해 같은 주소를 다시 받지 않는다."""
        if url not in sources:
            try:
                sources[url] = downloader(url)
            except Exception as error:
                sources[url] = error
        data = sources[url]
        if isinstance(data, Exception):
            raise data
        return data

    for name, url, convert in (
        (LOGO_NAME, LOGO_URL, lambda data: logo_png(data)),
        # 밝은 로고는 같은 주소라 위에서 받은 바이트를 다시 쓴다. 원본 지문을 통과해야만 바꿔 그린다.
        (LIGHT_LOGO_NAME, LOGO_URL, lambda data: light_logo_png(logo_png(data))),
        # 사진은 주소가 서로 달라 한 장씩 따로 읽거나 받고 따로 검사한다.
        *((photo.name, photo.url,
           lambda data, photo=photo: campus_jpeg(data, photo.size, photo.sha256))
          for photo in CAMPUS_PHOTOS),
        # 제목은 글꼴을 받아 그림으로 그린다. 글꼴 파일은 저장하지 않는다.
        # 같은 글꼴 주소는 아래 `sources`가 한 번 받은 바이트를 함께 쓴다.
        # 둘째 글꼴(중국어 그림의 Gugi)도 같은 `fetch`로 읽어, 한국어·영어 그림과 한 번 받은 바이트를 함께 쓴다.
        *((title.name, title.url,
           lambda data, title=title: title_png(
               data, title.size, title.sha256, title.lines,
               None if title.second is None else (fetch(title.second.url), title.second.size, title.second.sha256)))
          for title in TITLE_IMAGES),
    ):
        prepare(name, lambda: convert(fetch(url)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""웹 서버가 맨 처음 불러오는 앱 본체. 주소별 처리 함수를 등록하고 오류 응답의 모양을 정한다.

웹 앱 객체는 FastAPI 라이브러리가 만든다. 이 모듈이 하는 일은 세 가지다.

1. `/api/v1` 아래 라우터(health, chat, chat/stream 등)를 앱에 등록한다. 라우터는 요청 주소를 보고
   어느 함수가 처리할지 정하는 부품이다.
2. 요청이 잘못됐을 때 나가는 400 응답을 고정 문구 하나로 통일한다.
   - 필드 누락, 타입 불일치, 값 검사 함수(validator) 실패는 RequestValidationError로 온다.
     FastAPI 기본값은 422인데 명세 문서(API_SPEC.md)가 400으로 정했으니 바꾼다.
   - 본문을 값으로 읽는 단계(JSON 파싱) 전에 깨지는 경우가 있다. 예를 들어 본문 글자가
     표준 저장 방식(UTF-8, Unicode Transformation Format, 8-bit)이 아닐 때다. 이때 FastAPI가
     HTTPException(400, "There was an error parsing the body")을 던진다.
     JSON은 중괄호와 따옴표로 값을 적는 텍스트 형식이다 (JavaScript Object Notation).
     이 문구도 그대로 내보내지 않고 같은 고정 문구로 바꾼다.
   두 경우 모두 값 검사 라이브러리(pydantic)의 상세 메시지나 내부 예외 문자열은 밖으로 내지 않는다.
3. 채팅·시연 로그인·학적 기록 주소의 자동 생성 설명서(OpenAPI 문서)에서 422를 뺀다. OpenAPI는 서버가 받는
   주소와 형식을 기계가 읽을 수 있게 적는 표준이다. 위 처리 때문에 이 주소들은 422를 내지 않는다.

앱용 출처 허용(CORS)은 `install_cors`로 따로 단다. 배포 진입점(api/serve.py)이 환경 변수를
읽어 앱을 만든 뒤 부르고, 모듈 수준 `app`에는 달지 않는다.

실행 방법(수동 기동, 선택):
    uvicorn app.main:app --app-dir api --reload
"""

import json
import re
from collections.abc import Mapping
from hashlib import sha256
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware

from app.api.v1 import router as api_v1_router
from app.services.chat_retrieval import ChatRetrieval


# 400 응답에 담는 유일한 문구. 테스트도 이 상수를 import해서 비교한다.
VALIDATION_ERROR_MESSAGE = "요청 형식이 올바르지 않습니다."
CHAT_WEB_DIR = Path(__file__).with_name("chat_web")
CHAT_WEB_MEDIA_TYPES = {
    "chat.css": "text/css", "chat.js": "text/javascript",
    # 입력 줄의 모양(composer.css)과 질문 추천 버튼(question-picks.js). 스크립트가 없으면 추천 버튼만 빠지고 질문은 그대로 할 수 있다.
    "composer.css": "text/css", "question-picks.js": "text/javascript",
    # 손글씨 창. 마우스·손가락·펜으로 쓴 글씨를 읽어 질문 칸에 적는다. 없으면 손글씨 버튼만 빠진다.
    "handwriting.css": "text/css", "handwriting.js": "text/javascript",
    # 답변의 Markdown·수식과 규정 조문의 항·호를 그리는 묶음. 없으면 화면은 글자를 그대로 보인다.
    "rich-text.js": "text/javascript",
    # 답 아래에 관련 공지를 보여 주는 묶음. 없으면 화면은 공지 없이 답만 보인다.
    "related-notices.js": "text/javascript",
    # 로그인한 학생의 기록 화면: 부족한 요건과 바로 가기 버튼(record), 오른쪽 학적 정보 판(panel), 프로필 버튼의 둥근 메뉴(ring).
    # 없으면 화면은 졸업 요건 표와 답만 보인다.
    "student-record.js": "text/javascript", "student.css": "text/css", "student-panel.js": "text/javascript", "student-ring.js": "text/javascript",
    # 화면 언어의 힌디어 사전. chat.js가 읽는다.
    "lang-hi.js": "text/javascript",
    # 브라우저 탭에 보이는 작은 그림. 대학 공식 상징이 아니라 이 서비스가 직접 그린 표시다.
    "favicon.svg": "image/svg+xml",
    # 링크 표지. 카카오톡 같은 곳에 사이트 주소를 보내면 카드에 뜨는 그림이다. 완성한 그림을 저장소에 두어 배포 준비가 필요 없다.
    "link-cover.jpg": "image/jpeg",
    # 답이 나오는 일곱 걸음을 입체 모형으로 보여 주는 화면(`/how`)의 모양과 움직임. 첫 화면은 이 두 파일을 쓰지 않는다.
    # 없으면 `/how`만 404로 답하고, 첫 화면과 대화는 그대로 돈다.
    "how.css": "text/css", "how.js": "text/javascript",
    # 첫 화면 카드 아래의 캠퍼스 지도. JSON은 건물·길 윤곽(OpenStreetMap)과 땅 높이(SRTM)를 담은 지도 자료다.
    # 말풍선에 넣는 장소는 이 파일이 아니라 `/api/v1/campus-map`이 준다.
    "campus-map.css": "text/css", "campus-map-soft.js": "text/javascript", "campus-map-seats.js": "text/javascript", "campus-map-menus.js": "text/javascript", "campus-map.js": "text/javascript", "campus-map-data.json": "application/json",
    "kumoh-signature.png": "image/png",
    # 남색 띠 위에 판 없이 올리는 밝은 로고. 같은 공식 로고로 배포 준비 때 만든다.
    "kumoh-signature-light.png": "image/png",
    # 바닥 띠 「교내 주요 사이트」 카드의 사이트 로고(포털·BISKIT·도서관)와 어두운 카드용 밝은 판(`-light`).
    # 저장소의 `art/` 원본을 배포 준비 때 검사해 복사하고 밝은 판을 만든다. 주소는 `chat.js`의 목록에 있다.
    # 준비하지 않았으면 파일이 없어 404로 답하고, 화면은 그 카드를 아이콘과 이름으로 보인다.
    "site-onekit.png": "image/png", "site-onekit-light.png": "image/png",
    "site-biskit.png": "image/png", "site-biskit-light.png": "image/png",
    "site-library.svg": "image/svg+xml", "site-library-light.svg": "image/svg+xml",
    # 테크모 동작 시트. 저장소의 `art/` 원본을 배포 준비 때 검사해 `assets/`에 복사한 것만 내준다.
    "techmo-sprite.png": "image/png",
    # 로그인 화면의 제목 글자 그림. 글꼴 파일은 이 목록에 넣지 않는다.
    "title-lettering.png": "image/png",
    # 메인 화면의 제목 글씨 그림. 같은 글꼴로 배포 준비 때 그린다.
    "main-lettering.png": "image/png",
    # 영어·중국어 화면의 제목 글자 그림. 배포 준비 때 그리며, 없으면 화면이 같은 글귀를 글자로 보인다.
    # 중국어 그림은 ZCOOL KuaiLe(한자)와 Gugi(AIO)로 그린다(2026-12-22, 저장소 소유자가 글꼴을 고름).
    "title-lettering-en.png": "image/png", "main-lettering-en.png": "image/png",
    "title-lettering-zh.png": "image/png", "main-lettering-zh.png": "image/png",
    # 로그인 화면 머리글의 서비스 이름 글씨 그림(한국어·영어). 같은 글꼴로 배포 준비 때 그리며, 없으면 화면이 같은 이름을 글자로 보인다.
    "brand-lettering.png": "image/png", "brand-lettering-en.png": "image/png", "brand-lettering-zh.png": "image/png",
    # 캠퍼스 사진 네 장. 저장소의 `art/` 원본을 배포 준비 때 검사해 `assets/`에 복사한 것만 내준다.
    # 준비하지 않았으면 파일이 없어 404로 답한다.
    "campus-aerial.jpg": "image/jpeg", "campus-hill.jpg": "image/jpeg",
    "campus-gate.jpg": "image/jpeg", "campus-field.jpg": "image/jpeg",
}
# 요청 형식 오류를 400으로만 내는 주소들. 자동 설명서에서 422를 지운다.
# 사진 주소들은 실제로 422를 내므로 여기에 넣지 않는다.
PATHS_WITHOUT_422 = ("/api/v1/chat", "/api/v1/chat/stream", "/api/v1/demo-login", "/api/v1/student-record")
# 주소에 내용 지문을 붙이는 그림. 배포 준비 때 생기므로 없을 수 있다.
FINGERPRINTED_IMAGES = (
    "main-lettering.png", "kumoh-signature-light.png",
    # 영어·중국어 제목 그림은 `index.html`의 data-lettering-en·data-lettering-zh 속성에 주소가 있다. 다시 그리면 지문이 바뀐다.
    "title-lettering-en.png", "main-lettering-en.png",
    "brand-lettering.png", "brand-lettering-en.png",
    "title-lettering-zh.png", "main-lettering-zh.png", "brand-lettering-zh.png",
)
# 캠퍼스 지도 파일. 화면에 주소가 있고 파일이 있으면 주소에 내용 지문을 붙인다.
CAMPUS_MAP_ASSETS = ("campus-map.css", "campus-map-soft.js", "campus-map-seats.js", "campus-map-menus.js", "campus-map.js", "campus-map-data.json")
# 서식 묶음, 관련 공지 묶음, 학생 기록 화면 묶음, 힌디어 사전, 탭 그림. 화면에 주소가 있고 파일이 있으면 주소에 내용 지문을 붙인다.
PAGE_EXTRA_ASSETS = ("rich-text.js", "related-notices.js", "student-record.js", "lang-hi.js", "student.css", "student-panel.js", "student-ring.js", "favicon.svg")
# 링크 표지 그림. 주소를 사이트 이름까지 다 적으므로(og:image) 위의 다른 그림과 따로 지문을 붙인다.
LINK_COVER = "link-cover.jpg"
# 답이 나오는 일곱 걸음을 보여 주는 화면(`/how`)의 문서와, 그 화면에 꼭 있어야 하는 스타일·스크립트.
# 셋 가운데 하나라도 없으면 `/how`만 404로 답한다.
HOW_PAGE_FILE = "how.html"
HOW_PAGE_ASSETS = ("how.css", "how.js")
# 화면의 문서(HTML)에 붙이는 응답 헤더 세 개. 첫 화면과 `/how`가 같은 값을 쓴다.
# 첫째는 같은 서버의 파일만 읽고 돌리게 하는 보안 정책이다(CSP, Content Security Policy).
# 그래서 문서 안에 바로 적은 스타일과 스크립트, 바깥 주소의 파일은 브라우저가 막는다.
# 둘째는 브라우저가 파일의 종류를 짐작해서 바꾸지 못하게 하고, 셋째는 열 때마다 서버에 새 문서인지 묻게 한다.
PAGE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-cache",
}
# 테크모 그림 묶음의 칸 배치를 화면에 넘기는 자리. `index.html`에 정확히 한 번 있어야 한다.
# 배치 파일은 서버가 읽어 화면에 넣을 뿐, `/chat-assets/` 주소로 내주지 않는다.
TECHMO_LAYOUT_SLOT = "__TECHMO_LAYOUT__"
TECHMO_LAYOUT_FILE = "techmo_layout.json"


# 다른 주소에서 띄운 앱(kumoh-aio/aio-app)이 이 API를 부르도록 허용할 출처 목록(CORS, 이슈 #125).
# 환경 변수는 배포 진입점(api/serve.py)이 읽어 아래 함수에 건넨다. 이 모듈은 환경 변수를 읽지 않는다.
CORS_ENV = "CORS_ALLOW_ORIGINS"
# 안드로이드 앱 껍데기(Capacitor)의 출처, 아이폰 앱 껍데기의 출처, 로컬 미리보기 주소.
DEFAULT_CORS_ORIGINS = ("https://localhost", "capacitor://localhost", "http://127.0.0.1:5173")
# 출처의 앞머리(스킴). 아이폰 앱 껍데기는 화면 파일을 `capacitor://` 주소로 열고 그 값을 `Origin`으로 보낸다.
CORS_SCHEMES = ("http", "https", "capacitor")
CORS_METHODS = ("GET", "POST")
CORS_HEADERS = ("Content-Type",)


def _check_origin(origin: str) -> None:
    """출처 하나가 브라우저가 보내는 `Origin` 헤더 모양과 글자까지 같은지 본다.

    끝 슬래시나 대문자가 붙으면 브라우저 값과 달라 조용히 막히므로 시작할 때 멈춘다.
    오류 문구에는 설정 이름과 이유만 담고 입력값은 넣지 않는다.
    """

    if origin == "*":
        raise ValueError(f"{CORS_ENV}: *는 쓸 수 없고 출처를 하나씩 적어야 합니다.")
    parts = urlsplit(origin)
    if parts.scheme not in CORS_SCHEMES:
        raise ValueError(f"{CORS_ENV}: http://, https://, capacitor:// 가운데 하나로 시작하는 출처가 아닙니다.")
    if not parts.hostname:
        raise ValueError(f"{CORS_ENV}: 출처에 호스트가 없습니다.")
    if "@" in parts.netloc:
        raise ValueError(f"{CORS_ENV}: 출처에 사용자 정보를 넣을 수 없습니다.")
    try:
        parts.port
    except ValueError:
        raise ValueError(f"{CORS_ENV}: 출처의 포트가 올바르지 않습니다.") from None
    if parts.netloc.endswith(":"):
        raise ValueError(f"{CORS_ENV}: 출처의 포트가 올바르지 않습니다.")
    if origin != f"{parts.scheme}://{parts.netloc}":
        raise ValueError(f"{CORS_ENV}: 출처에 경로·끝 슬래시·질의·조각을 붙일 수 없습니다.")
    if origin != origin.lower():
        raise ValueError(f"{CORS_ENV}: 출처는 소문자로 적어야 합니다.")


def cors_origins_from_environ(environ: Mapping[str, str]) -> tuple[str, ...]:
    """쉼표로 나눈 출처를 공백·빈 칸·중복 없이 돌려준다. 값이 없거나 비면 기본 출처를 쓴다."""

    origins = []
    for piece in (environ.get(CORS_ENV) or "").split(","):
        origin = piece.strip()
        if not origin or origin in origins:
            continue
        _check_origin(origin)
        origins.append(origin)
    return tuple(origins) or DEFAULT_CORS_ORIGINS


def install_cors(application: FastAPI, origins: tuple[str, ...]) -> None:
    """허용 출처에만 응답 헤더를 붙이는 Starlette 부품을 단다. 조각 전송(SSE) 응답에도 붙는다.

    메서드는 GET·POST, 요청 헤더는 Content-Type만 허용하고 자격 증명(쿠키)은 허용하지 않는다.
    """

    for origin in origins:
        _check_origin(origin)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_methods=list(CORS_METHODS),
        allow_headers=list(CORS_HEADERS),
        allow_credentials=False,
    )


def parse_techmo_layout(text: str) -> dict:
    """칸 배치 글을 읽어 검사한 값으로 돌려줌. 어긋나면 ValueError로 시작을 멈춤.

    버전 1, 칸 크기와 한 줄의 칸 수는 양의 정수, 동작 이름은 겹치지 않고,
    동작마다 프레임 수는 1 이상이고 한 줄의 칸 수를 넘지 않는다.
    """

    def positive(value) -> bool:
        # JSON의 true도 파이썬에서는 정수 1로 읽히므로 형까지 본다.
        return type(value) is int and value > 0

    layout = json.loads(text)
    if not isinstance(layout, dict) or set(layout) != {"version", "cell", "columns", "motions"}:
        raise ValueError("테크모 칸 배치의 항목이 맞지 않음")
    if type(layout["version"]) is not int or layout["version"] != 1:
        raise ValueError("테크모 칸 배치의 버전이 1이 아님")
    if not positive(layout["cell"]) or not positive(layout["columns"]):
        raise ValueError("테크모 칸 크기와 칸 수는 양의 정수여야 함")
    motions = layout["motions"]
    if not isinstance(motions, list) or not motions:
        raise ValueError("테크모 동작 목록이 비어 있음")
    names = set()
    for motion in motions:
        if not isinstance(motion, dict) or set(motion) != {"name", "frames"}:
            raise ValueError("테크모 동작의 항목이 맞지 않음")
        name, frames = motion["name"], motion["frames"]
        if not isinstance(name, str) or not name or name in names:
            raise ValueError("테크모 동작 이름이 비었거나 겹침")
        if not positive(frames) or frames > layout["columns"]:
            raise ValueError("테크모 프레임 수는 1 이상이고 한 줄의 칸 수 이하여야 함")
        names.add(name)
    return layout


def inject_techmo_layout(html: str, layout_text: str) -> str:
    """검사한 칸 배치를 HTML 속성 값으로 안전하게 바꿔(이스케이프) 화면의 자리에 넣음."""
    parse_techmo_layout(layout_text)
    if html.count(TECHMO_LAYOUT_SLOT) != 1:
        raise ValueError("테크모 칸 배치 자리는 정확히 한 번 있어야 함")
    return html.replace(TECHMO_LAYOUT_SLOT, escape(layout_text.strip(), quote=True))


def fingerprint_required_assets(html: str, contents: Mapping[str, bytes]) -> str:
    """화면에 꼭 있어야 하는 파일의 주소에 내용 지문을 붙임. 주소가 정확히 한 번 있지 않으면 시작을 멈춤."""
    for name, content in contents.items():
        address = f"/chat-assets/{name}"
        if html.count(address) != 1:
            raise ValueError(f"{name} 주소는 정확히 한 번 있어야 함")
        html = html.replace(address, f"{address}?v={sha256(content).hexdigest()}")
    return html


def fingerprint_chat_assets(html: str, css: bytes, script: bytes) -> str:
    """화면의 두 파일 주소에 내용 지문을 붙임."""
    return fingerprint_required_assets(html, {"chat.css": css, "chat.js": script})


def fingerprint_composer(html: str) -> str:
    """입력 줄의 스타일, 질문 추천 스크립트, 손글씨 창이 준비되면 주소에 내용 지문을 붙임."""
    return fingerprint_optional_assets(html, ("composer.css", "question-picks.js", "handwriting.css", "handwriting.js"))


def fingerprint_campus_map(html: str) -> str:
    """캠퍼스 지도의 스타일·스크립트·지도 자료가 준비되면 주소에 내용 지문을 붙임.

    지도 자료 주소는 `<section id="campus-map">`의 data-map-src 속성에 있고, 스크립트가 그 값을 그대로 받는다.
    """
    return fingerprint_optional_assets(html, CAMPUS_MAP_ASSETS)


def fingerprint_optional_assets(html: str, names: tuple[str, ...]) -> str:
    """화면에 주소가 있고 파일도 있는 것에만 내용 지문을 붙임. 같은 주소가 두 번 있으면 시작을 멈춤."""
    for name in names:
        address = f"/chat-assets/{name}"
        if html.count(address) > 1:
            raise ValueError(f"{name} 주소는 정확히 한 번 있어야 함")
        pattern = re.compile(rf"""(?<![^\s"'=]){re.escape(address)}(?=$|[\s"'>])""")
        if not pattern.search(html):
            continue
        try:
            content = (CHAT_WEB_DIR / "assets" / name).read_bytes()
        except FileNotFoundError:
            continue
        html = pattern.sub(f"{address}?v={sha256(content).hexdigest()}", html)
    return html


def read_prepared_images() -> dict[str, bytes]:
    """지문을 붙일 그림 가운데 준비된 것만 읽음. 없거나 읽지 못한 그림은 뺌."""
    images = {}
    for name in FINGERPRINTED_IMAGES:
        try:
            images[name] = (CHAT_WEB_DIR / "assets" / name).read_bytes()
        except OSError:
            continue
    return images


def fingerprint_prepared_images(html: str, images: dict[str, bytes]) -> str:
    """준비된 그림의 주소에만 내용 지문을 붙임. 준비되지 않은 그림의 주소는 그대로 둠.

    스타일·스크립트와 달리 그림은 없어도 화면이 동작하므로, 주소가 화면에 없어도 앱을 멈추지 않는다.
    따옴표까지 맞춰 바꾸므로 이름이 이어지는 다른 주소는 건드리지 않는다.
    """
    for name, content in images.items():
        address = f"/chat-assets/{name}"
        html = html.replace(f'"{address}"', f'"{address}?v={sha256(content).hexdigest()}"')
    return html


def fingerprint_link_cover(html: str) -> str:
    """링크 표지의 주소에 내용 지문을 붙임.

    카카오톡은 한 번 읽은 그림을 주소로 기억한다. 그림을 바꾸면 주소도 달라져야 새 그림을 읽어 간다.
    표지는 카드에만 쓰는 그림이다. 파일이나 주소가 없어도 앱을 멈추지 않고 그대로 둔다.
    """
    try:
        cover = (CHAT_WEB_DIR / "assets" / LINK_COVER).read_bytes()
    except OSError:
        return html
    address = f"/chat-assets/{LINK_COVER}"
    return html.replace(f'{address}"', f'{address}?v={sha256(cover).hexdigest()}"')


def read_how_page() -> str | None:
    """`/how` 화면의 문서를 읽어 스타일·스크립트 주소에 내용 지문을 붙임. 세 파일 가운데 하나라도 없거나 열 수 없으면 None.

    이 화면은 답이 나오는 과정을 보여 주는 곁가지다. 파일이 없다고 첫 화면과 대화까지 멈추지 않고, `/how`만 404로 답한다.
    세 파일이 다 있는데 문서에 두 주소가 정확히 한 번씩 있지 않거나 문서가 UTF-8이 아니면 첫 화면과 같이 시작을 멈춘다. 잘못 만든 화면을 내보내지 않으려는 것이다.
    탭 그림 주소는 첫 화면과 같은 규칙으로 다룬다. 문서에 주소가 있고 파일도 있으면 지문을 붙인다.
    """
    try:
        html = (CHAT_WEB_DIR / HOW_PAGE_FILE).read_text(encoding="utf-8")
        contents = {name: (CHAT_WEB_DIR / "assets" / name).read_bytes() for name in HOW_PAGE_ASSETS}
    except OSError:
        return None
    return fingerprint_optional_assets(fingerprint_required_assets(html, contents), ("favicon.svg",))


def create_app(
    chat_retrieval: ChatRetrieval | None = None, *, chunk_count: int = 0
) -> FastAPI:
    """앱 객체를 만들어 돌려준다."""

    chat_html = fingerprint_chat_assets(
        (CHAT_WEB_DIR / "index.html").read_text(encoding="utf-8"),
        (CHAT_WEB_DIR / "assets/chat.css").read_bytes(),
        (CHAT_WEB_DIR / "assets/chat.js").read_bytes(),
    )
    chat_html = fingerprint_composer(chat_html)
    chat_html = fingerprint_campus_map(chat_html)
    chat_html = fingerprint_optional_assets(chat_html, PAGE_EXTRA_ASSETS)
    chat_html = fingerprint_prepared_images(chat_html, read_prepared_images())
    chat_html = fingerprint_link_cover(chat_html)
    chat_html = inject_techmo_layout(
        chat_html, (CHAT_WEB_DIR / TECHMO_LAYOUT_FILE).read_text(encoding="utf-8"))
    how_html = read_how_page()
    application = FastAPI(title="kumoh-rag API", version="0.1.0")
    application.state.chat_retrieval = chat_retrieval
    application.state.chunk_count = chunk_count
    # AI 답변은 기본으로 꺼 둔다. 배포 진입점(api/serve.py)이 설정 세 개를 확인한 뒤에만 켠다.
    application.state.ai_chat = None
    application.state.handwriting = None

    # /api/v1 접두사는 라우터 쪽(app/api/v1/__init__.py)에서 붙인다.
    application.include_router(api_v1_router)

    @application.get("/", include_in_schema=False)
    async def chat_page() -> Response:
        return Response(content=chat_html, media_type="text/html", headers=PAGE_HEADERS)

    @application.get("/how", include_in_schema=False)
    async def how_page() -> Response:
        """답이 나오는 일곱 걸음을 입체 모형으로 보여 주는 화면. 스크립트는 `/api/v1` 주소를 부르지 않고, 파일을 받은 뒤에는 브라우저 안에서만 그린다."""
        if how_html is None:
            raise HTTPException(status_code=404, headers={"Cache-Control": "no-cache"})
        return Response(content=how_html, media_type="text/html", headers=PAGE_HEADERS)

    @application.get("/chat-assets/{name}", include_in_schema=False)
    async def chat_asset(name: str) -> FileResponse:
        media_type = CHAT_WEB_MEDIA_TYPES.get(name)
        if media_type is None:
            raise HTTPException(status_code=404, headers={"Cache-Control": "no-cache"})
        path = CHAT_WEB_DIR / "assets" / name
        if not path.is_file():
            raise HTTPException(status_code=404, headers={"Cache-Control": "no-cache"})
        return FileResponse(path, media_type=media_type, headers={"Cache-Control": "no-cache"})

    # --- 400 통일 ------------------------------------------------------------

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        """요청 틀(스키마) 검증 실패 → 400 고정 문구. 어떤 필드가 왜 틀렸는지는 버린다."""

        return JSONResponse(status_code=400, content={"detail": VALIDATION_ERROR_MESSAGE})

    @application.exception_handler(HTTPException)
    async def handle_http_error(request: Request, exc: HTTPException) -> Response:
        """HTTPException 중 400만 고정 문구로 바꾸고, 나머지(404·405 등)는 그대로 둔다.

        HTTPException은 웹 통신 규약(HTTP, HyperText Transfer Protocol)의 상태 코드를
        담은 오류 예외다. Starlette(FastAPI가 바탕으로 쓰는 웹 라이브러리)의
        HTTPException으로 잡는 이유: FastAPI의 HTTPException은 이것의 자식이라 둘 다
        여기로 온다. 라우터가 내는 405도 이 경로를 지나므로 400이 아닐 때는 손대지 않는다.
        """

        if exc.status_code != 400:
            return await http_exception_handler(request, exc)
        return JSONResponse(status_code=400, content={"detail": VALIDATION_ERROR_MESSAGE}, headers=exc.headers)

    # --- OpenAPI에서 422 제거 ------------------------------------------------

    default_openapi = application.openapi

    def openapi_without_422() -> dict:
        """`PATHS_WITHOUT_422`의 설명서에서 이 앱이 내지 않는 422를 지운다."""
        schema = default_openapi()
        for path in PATHS_WITHOUT_422:
            for operation in schema["paths"][path].values():
                operation["responses"].pop("422", None)
        return schema

    application.openapi = openapi_without_422

    return application


# `from app.main import app`으로 가져가는 모듈 수준 앱 객체.
app = create_app()

"""학교 규정집에 새 개정본이 올라왔는지 확인해 알린다. 규정 파일은 내려받지 않는다.

학교가 규정을 고치면 규정집 게시글에 새 「전문」 파일이 더해진다. 이 스크립트는 서비스가 쓰는 규정 목록
파일과 규정집을 견줘, 규정집에 더 새로운 것이 있으면 알린다.

규정마다 두 쪽을 읽는다.

1. 규정집 목록에서 규정 이름을 찾는다. 이름이 같은 글이 여럿이면 글 번호가 가장 큰 것을 고른다. 학교는
   개정이 쌓이면 새 글로 옮겨 올린다(학칙은 109차부터, 학사운영규정은 70차부터 새 글이다). 목록 파일에
   적은 글만 보면 그때부터 새 개정을 놓친다.
2. 그 글에서 「전문」 파일의 날짜와 이름, 파일 번호를 읽는다.

아래 셋 가운데 하나면 알린다.

- 가장 새 「전문」의 날짜가 목록 파일의 시행일보다 뒤다.
- 파일 번호가 앞서 확인한 것과 다르다. 학교가 같은 날짜로 파일을 바꿔 올렸거나, 서비스가 쓰는 규정의
  시행일이 되기 전에 또 고친 경우다. 날짜만 보면 놓친다.
- 규정이 새 글로 옮겨졌다. 목록 파일의 `source_url`도 고쳐야 한다.

학교 사이트에 지키는 것:

- robots.txt(2026-12-28 확인)는 자동 프로그램이 파일 내려받기 주소(`mode=download`)를 여는 것을 막는다. 규정집
  쪽을 읽는 것은 막지 않는다. 그래서 쪽만 읽고, 파일은 알림을 받은 사람이 받는다.
- 요청마다 이름과 저장소 주소를 밝힌다(`USER_AGENT`). 브라우저인 척하지 않는다.
- 쪽마다 2초씩 쉰다. 학교 방화벽이 막으면 그 자리에서 멈추고, 다른 이름이나 방법으로 다시 열지 않는다.

쓰는 법(표준 라이브러리만 쓰므로 이 파일 하나만 있으면 된다):
    python -B api/scripts/check_regulations.py --manifest <규정 목록 파일> --state <기억 파일>

`--log-file <파일>`을 주면 결과를 시각과 함께 적고 마지막 500줄만 남긴다. `--notify`를 붙이면 새 소식이 있을 때
Windows 알림을 띄운다. 같은 소식은 하루에 한 번만 띄운다. 창 없이 돌다가 멈춘 것을 아무도 모르는 일이 없도록,
사흘 넘게 확인하지 못했을 때와 목록 파일을 쓸 수 없을 때도 알린다.

기억 파일에는 앞서 확인한 파일 번호와 알린 날짜가 남는다. 없거나 깨졌으면 새로 만든다. 규정 글을 새것으로 바꾸고
목록 파일의 시행일을 고치면 그 규정은 새로 기억한다. 시행일이 그대로인 채 글만 바꿨으면 기억 파일을 지운다.

끝나는 값: 0 모두 확인함(새 소식이 있어도 0), 1 확인하지 못한 규정이 있음, 2 목록 파일을 쓸 수 없거나 기억 파일을 적지 못함.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from xml.sax.saxutils import escape, quoteattr

BOARD_URL = "https://www.kumoh.ac.kr/ko/sub01_04.do"
# 요청마다 밝히는 이름. 학교 담당자가 이 요청이 어디서 오는지 알고 연락하거나 막을 수 있게 한다.
USER_AGENT = "kumoh-academic-rag regulation check (+https://github.com/namelesspark/kumoh-academic-rag)"
TIMEOUT_SECONDS = 15
MAX_PAGE_BYTES = 1_500_000
PAUSE_SECONDS = 2.0
# 학교 방화벽이 요청을 막을 때 쪽 대신 보내는 안내에 들어 있는 글자. 이때도 응답 상태는 200이다.
FIREWALL_MARK = "CODE-WF"
# 이 시간 넘게 모두 확인한 적이 없으면 알린다. 조용히 멈춰 있는 것이 가장 나쁘다.
STALE_AFTER = timedelta(days=3)
KST = timezone(timedelta(hours=9))
LOG_KEEP_LINES = 500

Fetch = Callable[[str], str]


class PageError(Exception):
    """쪽을 받지 못했거나, 받은 쪽에서 찾는 것이 없다."""


class Blocked(PageError):
    """학교 방화벽이 막았다. 남은 규정도 열지 않는다."""


class SettingError(Exception):
    """규정 목록 파일을 쓸 수 없다."""


@dataclass(frozen=True)
class Document:
    """서비스가 쓰는 규정 한 건. 목록 파일의 한 항목이다."""

    title: str
    effective_date: date
    post: int


@dataclass(frozen=True)
class Edition:
    """규정집 글에 붙은 「전문」 파일 하나."""

    date: date
    file: int
    name: str


@dataclass(frozen=True)
class News:
    """알릴 소식 하나."""

    title: str
    text: str
    post: int
    edition: Edition


# ---------------------------------------------------------------------------
# 규정 목록 파일
# ---------------------------------------------------------------------------


def read_documents(path: Path) -> list[Document]:
    """서버가 쓰는 규정 목록 파일에서 이름과 시행일, 규정집 글 번호를 읽는다. 규정 글은 열지 않는다."""

    try:
        entries = json.loads(path.read_text(encoding="utf-8-sig"))["documents"]
        documents = [
            Document(entry["document_title"], date.fromisoformat(entry["effective_date"]), post_number(entry["source_url"]))
            for entry in entries
        ]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SettingError(f"규정 목록 파일을 쓸 수 없음 ({type(error).__name__})") from None
    if not documents:
        raise SettingError("규정 목록 파일에 규정이 없음")

    return documents


def post_number(url: str) -> int:
    """규정집 글 주소에서 글 번호를 꺼낸다. 규정집 주소가 아니면 `ValueError`."""

    parts = urlsplit(url)
    numbers = parse_qs(parts.query).get("articleNo", [])
    if f"{parts.scheme}://{parts.netloc}{parts.path}" != BOARD_URL or len(numbers) != 1 or not _is_number(numbers[0]):
        raise ValueError("규정집 글 주소가 아님")

    return int(numbers[0])


def _is_number(text: str) -> bool:
    return re.fullmatch(r"[0-9]+", text) is not None


# ---------------------------------------------------------------------------
# 규정집 쪽 읽기
# ---------------------------------------------------------------------------


def list_url(word: str) -> str:
    return f"{BOARD_URL}?{urlencode({'mode': 'list', 'srSearchKey': 'article_title', 'srSearchVal': word})}"


def post_url(number: int) -> str:
    return f"{BOARD_URL}?{urlencode({'mode': 'view', 'articleNo': number})}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def fetch_page(url: str) -> str:
    """규정집 쪽 하나를 받아 글자로 돌려준다. 다른 주소로 넘기는 응답은 따라가지 않는다."""

    if parse_qs(urlsplit(url).query).get("mode") not in (["list"], ["view"]):
        raise PageError("규정집 쪽이 아닌 주소")  # 파일 내려받기 주소는 어떤 경우에도 열지 않는다.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html", "Accept-Language": "ko"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT_SECONDS) as reply:
            body = reply.read(MAX_PAGE_BYTES + 1)
    except urllib.error.HTTPError as error:
        raise PageError(f"status {error.code}") from None
    if len(body) > MAX_PAGE_BYTES:
        raise PageError("page too large")

    return body.decode("utf-8", errors="replace")


@dataclass(frozen=True)
class _Link:
    query: dict[str, list[str]]
    bold: str
    rest: str

    def number(self, name: str) -> int | None:
        values = self.query.get(name, [])
        return int(values[0]) if len(values) == 1 and _is_number(values[0]) else None


class _LinkReader(HTMLParser):
    """쪽 안의 링크를 모은다. 글은 굵은 글과 나머지로 나누고, 휴대전화용 덧글(`mobile-info`)과 주석은 뺀다."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[_Link] = []
        self._open: dict[str, str | None] | None = None
        self._bold: list[str] = []
        self._rest: list[str] = []
        self._in_bold = False
        self._hidden_spans = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a":
            self._open, self._bold, self._rest, self._in_bold, self._hidden_spans = values, [], [], False, 0
        elif self._open is None:
            return
        elif tag == "strong":
            self._in_bold = True
        elif tag == "span" and (self._hidden_spans or "mobile-info" in (values.get("class") or "").split()):
            self._hidden_spans += 1

    def handle_endtag(self, tag: str) -> None:
        if self._open is None:
            return
        if tag == "a":
            query = parse_qs(urlsplit(self._open.get("href") or "").query)
            self.links.append(_Link(query, _squeeze(self._bold), _squeeze(self._rest)))
            self._open = None
        elif tag == "strong":
            self._in_bold = False
        elif tag == "span" and self._hidden_spans:
            self._hidden_spans -= 1

    def handle_data(self, data: str) -> None:
        if self._open is not None and not self._hidden_spans:
            (self._bold if self._in_bold else self._rest).append(data)


def _squeeze(parts: Sequence[str]) -> str:
    return " ".join("".join(parts).split())


def _links(page: str) -> list[_Link]:
    if FIREWALL_MARK in page:
        raise Blocked("학교 방화벽이 막음")
    reader = _LinkReader()
    reader.feed(page)
    reader.close()

    return reader.links


def _without_school(name: str) -> str:
    return re.sub(r"^(?:국립)?금오공과대학교", "", name)


def regulation_key(title: str) -> str:
    """이름을 견줄 때 쓰는 글자. 앞의 분류와 학교 이름, 뒤의 차수 표시, 공백을 뗀다.

    「[교무행정] 국립금오공과대학교 학사운영규정(70차~)」과 「국립금오공과대학교 학사운영 규정」은 같은 규정이고,
    「대학원 장학금 규정」과 「장학금 규정」은 다른 규정이다.
    """

    name = re.sub(r"^\s*\[[^\]]*\]", "", title)
    name = re.sub(r"\([^()]*차[^()]*\)\s*$", "", name)
    return _without_school("".join(name.split()))


def search_word(title: str) -> str:
    """규정집 목록에서 찾을 낱말. 학교 이름 다음의 첫 낱말이다. 목록과 띄어쓰기가 달라도 찾히게 한 낱말만 쓴다."""

    words = [word for word in map(_without_school, title.split()) if word]
    return words[0] if words else title


def newest_post(page: str, title: str) -> int:
    """목록 쪽에서 이름이 같은 글 가운데 글 번호가 가장 큰 것."""

    key = regulation_key(title)
    numbers = [
        number for link in _links(page)
        if link.query.get("mode") == ["view"] and regulation_key(f"{link.bold} {link.rest}") == key
        and (number := link.number("articleNo")) is not None
    ]
    if not numbers:
        raise PageError("목록에서 규정 이름을 찾지 못함")

    return max(numbers)


def newest_edition(page: str) -> Edition:
    """규정집 글에서 날짜가 가장 새로운 「전문」 파일. 날짜가 같으면 파일 번호가 큰 것이다."""

    editions = []
    for link in _links(page):
        label = re.fullmatch(r"\[\s*전문\s*:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*\]", link.bold)
        number = link.number("attachNo")
        if label is None or number is None:
            continue
        try:
            editions.append(Edition(date.fromisoformat(label.group(1)), number, link.rest))
        except ValueError:
            continue  # 달력에 없는 날짜
    if not editions:
        raise PageError("전문 파일을 찾지 못함")

    return max(editions, key=lambda edition: (edition.date, edition.file))


# ---------------------------------------------------------------------------
# 견주기
# ---------------------------------------------------------------------------


def compare(document: Document, post: int, edition: Edition, known_file: int | None) -> str | None:
    """알릴 말 한 줄. 새로운 것이 없으면 `None`.

    `known_file`은 이 시행일의 규정을 쓰기 시작한 뒤 확인해 둔 파일 번호다. 아직 없으면 날짜로만 견준다.
    """

    parts = []
    if edition.date > document.effective_date:
        parts.append(f"{edition.date} 개정본이 올라왔습니다. 지금 쓰는 글은 {document.effective_date} 시행본입니다.")
    elif known_file not in (None, edition.file):
        parts.append(f"규정집의 전문 파일이 바뀌었습니다({edition.date}).")
    if post != document.post:
        parts.append("규정집의 새 글로 옮겨졌습니다.")

    return " ".join(parts) or None


def check(documents: Sequence[Document], files: dict, fetch: Fetch, pause: Callable[[float], None]):
    """규정마다 규정집을 읽어 (소식, 확인하지 못한 까닭, 새 기억)을 돌려준다. 방화벽이 막으면 거기서 멈춘다."""

    news: list[News] = []
    missed: list[str] = []
    # 시행일이 바뀐 규정은 글을 새것으로 바꾼 것이므로 잊는다. 이번에 열지 못한 규정의 기억은 그대로 둔다.
    kept = {
        document.title: files[document.title] for document in documents
        if files.get(document.title, {}).get("effective_date") == str(document.effective_date)
    }
    asked = 0

    def read(url: str) -> str:
        nonlocal asked
        if asked:
            pause(PAUSE_SECONDS)
        asked += 1
        return fetch(url)

    for document in documents:
        try:
            post = newest_post(read(list_url(search_word(document.title))), document.title)
            edition = newest_edition(read(post_url(post)))
        except Exception as error:  # 어떤 오류든 적고 넘어간다. 여기서 죽으면 사흘 알림도 뜨지 않는다.
            missed.append(f"{document.title} ({error if isinstance(error, PageError) else type(error).__name__})")
            if isinstance(error, Blocked):
                break
            continue

        known_file = kept[document.title]["file"] if document.title in kept else None
        text = compare(document, post, edition, known_file)
        if text is not None:
            news.append(News(document.title, text, post, edition))
        if known_file is None and edition.date <= document.effective_date:
            kept[document.title] = {"effective_date": str(document.effective_date), "file": edition.file}

    return news, missed, kept


# ---------------------------------------------------------------------------
# 기억 파일, 기록 파일, 알림
# ---------------------------------------------------------------------------


def read_state(path: Path) -> dict | None:
    """앞서 확인한 파일 번호와 알린 날짜. 파일이 없거나 깨졌으면 `None`."""

    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        files = {title: {"effective_date": held["effective_date"], "file": held["file"]} for title, held in state["files"].items()}
        told = {title: [mark, day] for title, (mark, day) in state["told"].items()}
        last_ok = datetime.fromisoformat(state["last_ok"]).astimezone(timezone.utc)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None

    return {"files": files, "told": told, "last_ok": last_ok}


def note(log_file: Path | None, current: datetime, line: str) -> None:
    """결과 한 줄을 찍고, 파일을 정했으면 시각과 함께 그 끝에도 적는다. 적지 못해도 멈추지 않는다."""

    print(line)
    if log_file is None:
        return
    try:
        kept = log_file.read_text(encoding="utf-8").splitlines()[-(LOG_KEEP_LINES - 1):] if log_file.is_file() else []
        kept.append(f"{current.astimezone(KST).strftime('%Y-%m-%d %H:%M')} KST  {line}")
        log_file.write_bytes(("\n".join(kept) + "\n").encode("utf-8"))
    except (OSError, UnicodeError):
        pass


# 알림 글은 명령에 끼워 넣지 않고 표준 입력으로 건넨다. 쪽에서 읽은 글자가 명령으로 풀리지 않게 하기 위해서다.
_TOAST_SCRIPT = """
$ErrorActionPreference = 'Stop'
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd().Trim()))
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime] > $null
$document = New-Object Windows.Data.Xml.Dom.XmlDocument
$document.LoadXml($text)
$sender = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
$toast = New-Object Windows.UI.Notifications.ToastNotification $document
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($sender).Show($toast)
"""


def toast_xml(title: str, body: str, url: str) -> str:
    link = quoteattr(url)
    return (
        f'<toast activationType="protocol" launch={link}><visual><binding template="ToastGeneric">'
        f"<text>{escape(title)}</text><text>{escape(body)}</text></binding></visual>"
        f'<actions><action content="규정집 열기" activationType="protocol" arguments={link}/></actions></toast>'
    )


def show_toast(title: str, body: str, url: str) -> bool:
    """Windows 알림을 띄운다. 누르면 규정집이 열린다. 띄우지 못하면 `False`."""

    if sys.platform != "win32":
        return False
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _TOAST_SCRIPT],
            input=base64.b64encode(toast_xml(title, body, url).encode("utf-8")), check=True, capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=60,
        )
    except (subprocess.SubprocessError, OSError):
        return False
    return True


def main(arguments: Sequence[str] | None = None, *, fetch: Fetch = fetch_page, pause=time.sleep, now=None, toast=show_toast) -> int:
    parser = argparse.ArgumentParser(description="학교 규정집에 새 개정본이 올라왔는지 확인한다. 파일은 내려받지 않는다.")
    parser.add_argument("--manifest", required=True, type=Path, help="서비스가 쓰는 규정 목록 파일")
    parser.add_argument("--state", required=True, type=Path, help="앞서 확인한 파일 번호와 알린 날짜를 적어 둘 파일")
    parser.add_argument("--log-file", type=Path, help="결과를 시각과 함께 덧붙여 적을 파일")
    parser.add_argument("--notify", action="store_true", help="새 소식이 있으면 Windows 알림을 띄운다")
    options = parser.parse_args(arguments)
    current: datetime = (now or (lambda: datetime.now(timezone.utc)))()

    def say(line: str) -> None:
        note(options.log_file, current, line)

    try:
        documents = read_documents(options.manifest)
    except SettingError as error:
        say(f"그만둠: {error}")
        if options.notify:
            toast("규정집 확인이 멈췄습니다", f"{error}. manifest.json을 확인하세요.", BOARD_URL)
        return 2

    # 기억이 없으면 사흘은 지금부터 센다.
    state = read_state(options.state) or {"files": {}, "told": {}, "last_ok": current}
    news, missed, files = check(documents, state["files"], fetch, pause)
    for item in news:
        say(f"새 소식: {item.title} - {item.text} 파일 이름은 「{item.edition.name}」")
    for line in missed:
        say(f"확인하지 못함: {line}")
    if not news and not missed:
        say(f"새 개정본 없음: 규정 {len(documents)}건 확인")

    last_ok = state["last_ok"] if missed else current
    messages = [(item.title, f"{item.post}/{item.edition.file}", item.text, post_url(item.post)) for item in news]
    if current - last_ok > STALE_AFTER:
        messages.append(("규정집을 사흘 넘게 확인하지 못했습니다", "stale", "기록 파일에서 까닭을 확인하세요.", BOARD_URL))

    told = state["told"]
    today = str(current.astimezone(KST).date())
    for title, mark, body, url in messages if options.notify else ():
        if told.get(title) == [mark, today] or toast(title, body, url):
            told[title] = [mark, today]
        else:
            say(f"알림을 띄우지 못함: {title}")

    text = json.dumps({"files": files, "told": told, "last_ok": last_ok.isoformat()}, ensure_ascii=False, indent=1)
    try:
        options.state.write_bytes((text + "\n").encode("utf-8"))
    except OSError as error:
        say(f"그만둠: 기억 파일을 적지 못함 ({type(error).__name__})")
        return 2

    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main())

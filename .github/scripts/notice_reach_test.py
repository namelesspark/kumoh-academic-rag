"""학교 공지 게시판에 연결되는지 재는 시험 (2026-12-09).

운영 서버(Render, 싱가포르)에서는 www.kumoh.ac.kr 연결이 시간 초과되어 공지 지도가 공지를 받지 못한다.
이 시험은 다른 곳(GitHub Actions 실행기)에서는 연결되는지만 본다.

- 공지의 제목·분류·작성 부서·본문은 한 글자도 찍지 않는다. 숫자(주소 수, 시간, 크기, 건수)와 오류 이름만 찍는다.
- 요청은 서버 코드와 같은 함수(`fetch_board_page`)로 보낸다. 그래서 이름(`USER_AGENT`)과 제한 시간도 서버와 같다.
  브라우저인 척하지 않는다.
- 요청 수는 적다. 연결만 재는 것 세 번과 게시판 세 곳을 한 번씩 읽는 것이 전부다.
"""

from __future__ import annotations

import asyncio
import os
import socket
import ssl
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "api"))

from app.services import campus_notices as notices  # noqa: E402

HOST = "www.kumoh.ac.kr"
PORT = 443
CONNECT_TRIES = 3
PAUSE_SECONDS = 2.0

lines: list[str] = []


def say(line: str) -> None:
    lines.append(line)
    print(line, flush=True)


def seconds(started: float) -> str:
    return f"{time.perf_counter() - started:.2f}s"


def measure_connection() -> int:
    """이름 찾기, TCP 연결, TLS 악수를 따로 잰다. 연결에 성공한 횟수를 돌려준다."""

    started = time.perf_counter()
    try:
        found = socket.getaddrinfo(HOST, PORT, type=socket.SOCK_STREAM)
    except OSError as error:
        say(f"dns: 실패 {type(error).__name__} ({seconds(started)})")
        return 0
    families = sorted({"IPv6" if family == socket.AF_INET6 else "IPv4" for family, *_ in found})
    say(f"dns: 주소 {len({item[4][0] for item in found})}개 ({', '.join(families)}) ({seconds(started)})")

    reached = 0
    for attempt in range(1, CONNECT_TRIES + 1):
        started = time.perf_counter()
        try:
            with socket.create_connection((HOST, PORT), timeout=notices.CONNECT_TIMEOUT_SECONDS) as raw:
                connected = seconds(started)
                started = time.perf_counter()
                with ssl.create_default_context().wrap_socket(raw, server_hostname=HOST) as secure:
                    say(f"connect {attempt}: TCP {connected}, TLS {seconds(started)} ({secure.version()})")
                    reached += 1
        except OSError as error:
            say(f"connect {attempt}: 실패 {type(error).__name__} ({seconds(started)})")
        time.sleep(PAUSE_SECONDS)
    return reached


async def read_boards() -> int:
    """서버 코드로 게시판 세 곳을 읽고 건수만 센다. 읽은 게시판 수를 돌려준다."""

    read = 0
    for board in notices.BOARDS:
        started = time.perf_counter()
        try:
            page = await notices.fetch_board_page(board.url)
        except Exception as error:  # 어떤 오류든 이름만 적고 다음 게시판으로 간다.
            say(f"board {board.key}: 실패 {type(error).__name__} ({seconds(started)})")
        else:
            found = notices.parse_board(page, board)
            say(f"board {board.key}: 받음 {len(page.encode('utf-8'))}바이트, 공지 {len(found)}건 ({seconds(started)})")
            read += 1 if found else 0
        await asyncio.sleep(PAUSE_SECONDS)
    return read


def main() -> int:
    say(f"보내는 이름: {notices.USER_AGENT}")
    say(f"제한 시간: 연결 {notices.CONNECT_TIMEOUT_SECONDS}s, 읽기 {notices.READ_TIMEOUT_SECONDS}s")
    reached = measure_connection()
    read = asyncio.run(read_boards())
    say(f"RESULT: 연결 {reached}/{CONNECT_TRIES}, 공지를 읽은 게시판 {read}/{len(notices.BOARDS)}")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write("## 학교 공지 게시판 연결 시험\n\n```\n" + "\n".join(lines) + "\n```\n")

    return 0 if read == len(notices.BOARDS) else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""학교 공지 게시판을 읽어, 운영 서버가 대신 읽을 목록을 저장소의 `notice-data` 브랜치에 올린다.

운영 서버는 해외에 있어 학교 사이트에 연결되지 않는다(2026-12-09 확인). 그래서 한국에 있는 컴퓨터에서
이 스크립트를 30분마다 돌린다. 하는 일:

1. 서버와 같은 코드(`app.services.campus_notices`)로 게시판 세 곳의 첫 쪽을 읽는다. 요청마다 밝히는
   이름과 제한 시간도 서버와 같다. 세 곳을 다 읽지 못하면 아무것도 올리지 않는다.
2. 목록을 `campus-notices.json`으로 만든다. 제목·분류·작성 부서·등록일·글 번호와 그것으로 만든 주소뿐이고,
   공지 본문은 없다. 만든 글자를 서버가 쓰는 확인 함수(`parse_relay_list`)에 넣어 보고, 통과하지 못하면 올리지 않는다.
3. 앞서 올린 목록과 공지가 같고 그 목록을 읽은 지 55분이 안 됐으면 올리지 않는다. 공지가 바뀌었거나
   55분이 지났으면 커밋해 올린다. 서버는 읽은 지 두 시간이 안 된 목록만 "방금 읽은 것"으로 친다.

쓰는 법(저장소 루트에서):
    python -B api/scripts/publish_campus_notices.py --data-dir <notice-data 브랜치를 받아 둔 폴더>
    python -B api/scripts/publish_campus_notices.py --data-dir <폴더> --dry-run   # 읽고 비교만 한다

`--data-dir`은 이 저장소를 `notice-data` 브랜치만 받아 둔 폴더다. 올릴 때는 그 폴더의 git 설정과
이 컴퓨터에 저장된 GitHub 로그인을 쓴다. 이 스크립트는 비밀번호나 토큰을 다루지 않는다.

출력에는 공지 제목을 찍지 않는다. 건수와 시각만 찍는다. `--log-file <파일>`을 주면 같은 줄을 시각과 함께
그 파일 끝에도 적는다. 창 없이 돌릴 때(pythonw)는 출력이 보이지 않으므로 이 파일로 결과를 본다. 파일은
마지막 500줄만 남긴다.

끝나는 값: 0 올렸거나 올릴 것이 없음, 1 게시판을 다 읽지 못함, 2 만든 목록이 확인을 통과하지 못함, 3 git 명령 실패.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import campus_notices as notices  # noqa: E402

FILE_NAME = "campus-notices.json"
BRANCH = "notice-data"
# 공지가 그대로여도 이 시간이 지나면 읽은 시각을 새로 올린다.
HEARTBEAT_SECONDS = 55 * 60
KST = timezone(timedelta(hours=9))
LOG_KEEP_LINES = 500

Git = Callable[[Sequence[str]], str]


def encode(payload: dict) -> str:
    """올릴 파일의 글자. 사람이 바뀐 줄을 볼 수 있게 공지 하나를 한 줄에 적는다."""

    head = {key: value for key, value in payload.items() if key != "notices"}
    lines = [json.dumps(item, ensure_ascii=False, sort_keys=True) for item in payload["notices"]]
    body = ",\n  ".join(lines)
    return json.dumps(head, ensure_ascii=False)[:-1] + ', "notices": [\n  ' + body + "\n]}\n"


def needs_upload(old_text: str | None, payload: dict, now: datetime) -> bool:
    """앞서 올린 글자와 견주어 새로 올려야 하는지."""

    if old_text is None:
        return True
    try:
        old = json.loads(old_text)
        old_time = datetime.fromisoformat(old["fetched_at"])
        same = old["version"] == payload["version"] and old["notices"] == payload["notices"]
    except (ValueError, TypeError, KeyError):
        return True
    if not same or old_time.tzinfo is None:
        return True

    return (now - old_time).total_seconds() >= HEARTBEAT_SECONDS


def git_in(folder: Path) -> Git:
    """정한 폴더에서 git 명령을 돌리는 함수. 창을 띄우지 않고, 실패하면 예외를 올린다."""

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    def run(arguments: Sequence[str]) -> str:
        done = subprocess.run(
            ["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True,
            encoding="utf-8", errors="replace", creationflags=flags, timeout=120,
        )
        return done.stdout.strip()

    return run


def upload(folder: Path, text: str, message: str, git: Git) -> None:
    """파일을 쓰고 커밋해 올린다. 줄 끝은 어느 컴퓨터에서나 `\\n`이다."""

    (folder / FILE_NAME).write_bytes(text.encode("utf-8"))
    git(["add", "--", FILE_NAME])
    git(["commit", "--quiet", "-m", message])
    git(["push", "--quiet", "origin", f"HEAD:{BRANCH}"])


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


def main(arguments: Sequence[str] | None = None, *, read=None, now=None) -> int:
    parser = argparse.ArgumentParser(description="학교 공지 목록을 notice-data 브랜치에 올린다.")
    parser.add_argument("--data-dir", required=True, type=Path, help="notice-data 브랜치를 받아 둔 폴더")
    parser.add_argument("--dry-run", action="store_true", help="읽고 비교만 하고 올리지 않는다")
    parser.add_argument("--log-file", type=Path, help="결과 한 줄을 시각과 함께 덧붙여 적을 파일")
    options = parser.parse_args(arguments)
    folder: Path = options.data_dir
    git = git_in(folder)
    current = (now or (lambda: datetime.now(timezone.utc)))()

    def say(line: str) -> None:
        note(options.log_file, current, line)

    try:
        if git(["rev-parse", "--abbrev-ref", "HEAD"]) != BRANCH:
            say(f"그만둠: {folder} 가 {BRANCH} 브랜치가 아님")
            return 3
        git(["pull", "--quiet", "--ff-only", "origin", BRANCH])
    except (subprocess.SubprocessError, OSError) as error:
        say(f"그만둠: 올려 둔 목록을 받지 못함 ({type(error).__name__})")
        return 3

    snapshot = asyncio.run((read or notices.NoticeFeed().read)())
    if snapshot.status != "ok":
        say(f"올리지 않음: 게시판을 다 읽지 못함 (상태 {snapshot.status})")
        return 1

    payload = notices.relay_payload(snapshot.notices, snapshot.fetched_at)
    text = encode(payload)
    try:
        checked = notices.parse_relay_list(text)
    except notices.NoticeFetchError as error:
        say(f"올리지 않음: 만든 목록이 서버의 확인을 통과하지 못함 ({error})")
        return 2
    if json.loads(text) != payload or len(checked.notices) != len(snapshot.notices):
        say("올리지 않음: 만든 글자가 목록과 다름")
        return 2

    path = folder / FILE_NAME
    old_text = path.read_bytes().decode("utf-8", errors="replace") if path.is_file() else None
    stamp = snapshot.fetched_at.astimezone(KST).strftime("%Y-%m-%d %H:%M")
    if not needs_upload(old_text, payload, current):
        say(f"올릴 것이 없음: 공지 {len(checked.notices)}건이 그대로이고 앞서 올린 지 55분이 안 됨")
        return 0
    if options.dry_run:
        say(f"올리지 않음(--dry-run): 공지 {len(checked.notices)}건, 읽은 시각 {stamp} KST")
        return 0

    try:
        upload(folder, text, f"공지 목록 갱신: {len(checked.notices)}건 ({stamp} KST에 읽음)", git)
    except (subprocess.SubprocessError, OSError) as error:
        say(f"그만둠: 올리지 못함 ({type(error).__name__})")
        return 3
    say(f"올림: 공지 {len(checked.notices)}건, 읽은 시각 {stamp} KST")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

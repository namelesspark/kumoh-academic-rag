"""학교 공지 목록과 식당 식단을 읽어, 운영 서버가 대신 읽을 파일 둘을 저장소의 `notice-data` 브랜치에 올린다.

운영 서버는 해외에 있어 학교 사이트에 연결되지 않는다(2026-12-09 확인). 그래서 한국에 있는 컴퓨터에서
이 스크립트를 30분마다 돌린다. 공지를 먼저 하고 식단을 뒤에 한다. 파일도 커밋도 따로라서 한쪽이 실패해도
다른 쪽은 올라가고, 실패한 쪽은 앞서 올린 파일이 그대로 남는다.

공지(`campus-notices.json`):

1. 서버와 같은 코드(`app.services.campus_notices`)로 게시판 세 곳의 첫 쪽을 읽는다. 요청마다 밝히는
   이름과 제한 시간도 서버와 같다. 세 곳을 다 읽지 못하면 아무것도 올리지 않는다.
2. 목록을 `campus-notices.json`으로 만든다. 제목·분류·작성 부서·등록일·글 번호와 그것으로 만든 주소뿐이고,
   공지 본문은 없다. 만든 글자를 서버가 쓰는 확인 함수(`parse_relay_list`)에 넣어 보고, 통과하지 못하면 올리지 않는다.
3. 앞서 올린 목록과 공지가 같고 그 목록을 읽은 지 55분이 안 됐으면 올리지 않는다. 공지가 바뀌었거나
   55분이 지났으면 커밋해 올린다. 서버는 읽은 지 두 시간이 안 된 목록만 "방금 읽은 것"으로 친다.

식단(`campus-menus.json`):

1. 식단은 주마다 바뀌므로 세 시간에 한 번만 읽는다. 앞서 올린 파일에 이번 주 식단이 없는 식당은 바로 읽는다.
   읽을 식당이 없으면 학교 사이트에 묻지 않고 기록 파일에도 적지 않는다.
2. 서버와 같은 코드(`app.services.campus_menus`)로 식당 여섯 곳의 이번 주 식단을 읽는다. 금요일부터는 다음 주도
   읽어 둔다. 주말에 이 컴퓨터가 꺼져 있어도 월요일 식단이 나오게 하기 위해서다.
3. 읽은 식당만 새로 적고, 읽지 못한 식당은 앞서 올린 식단을 그대로 둔다. 만든 글자가 서버의 확인 함수
   (`parse_relay_menus`)를 통과하면 커밋해 올린다. 한 곳도 읽지 못했으면 올리지 않는다.

쓰는 법(저장소 루트에서):
    python -B api/scripts/publish_campus_notices.py --data-dir <notice-data 브랜치를 받아 둔 폴더>
    python -B api/scripts/publish_campus_notices.py --data-dir <폴더> --dry-run   # 읽고 비교만 한다

`--data-dir`은 이 저장소를 `notice-data` 브랜치만 받아 둔 폴더다. 올릴 때는 그 폴더의 git 설정과
이 컴퓨터에 저장된 GitHub 로그인을 쓴다. 이 스크립트는 비밀번호나 토큰을 다루지 않는다.

출력에는 공지 제목과 음식 이름을 찍지 않는다. 건수와 시각, 읽지 못한 식당의 이름만 찍는다. `--log-file <파일>`을 주면 같은 줄을 시각과 함께
그 파일 끝에도 적는다. 창 없이 돌릴 때(pythonw)는 출력이 보이지 않으므로 이 파일로 결과를 본다. 파일은
마지막 500줄만 남긴다.

끝나는 값: 0 올렸거나 올릴 것이 없음, 1 게시판을 다 읽지 못했거나 식단을 한 곳도 읽지 못함, 2 만든 글자가 확인을
통과하지 못함, 3 git 명령 실패. 공지와 식단이 둘 다 잘못되면 공지의 값이다.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import campus_menus as menus  # noqa: E402
from app.services import campus_notices as notices  # noqa: E402

FILE_NAME = "campus-notices.json"
MENU_FILE_NAME = "campus-menus.json"
BRANCH = "notice-data"
# 공지가 그대로여도 이 시간이 지나면 읽은 시각을 새로 올린다.
HEARTBEAT_SECONDS = 55 * 60
# 식단을 다시 읽는 간격. 30분마다 돌 때의 몇 초 차이로 한 차례 밀리지 않게 세 시간에서 5분을 뺐다.
MENU_READ_SECONDS = 3 * 60 * 60 - 5 * 60
# 이 요일(월요일이 0)부터 다음 주 식단도 읽는다.
NEXT_WEEK_FROM = 4
# 식단을 읽는 데 쓰는 시간. 작업 스케줄러는 5분이 넘으면 스크립트를 끝낸다.
MENU_BUDGET_SECONDS = 90
KST = timezone(timedelta(hours=9))
LOG_KEEP_LINES = 500

Git = Callable[[Sequence[str]], str]
Say = Callable[[str], None]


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


def upload(folder: Path, name: str, text: str, message: str, git: Git) -> None:
    """파일 하나를 쓰고 그 파일만 커밋해 올린다. 줄 끝은 어느 컴퓨터에서나 `\\n`이다."""

    (folder / name).write_bytes(text.encode("utf-8"))
    git(["add", "--", name])
    git(["commit", "--quiet", "-m", message, "--", name])
    git(["push", "--quiet", "origin", f"HEAD:{BRANCH}"])


def held_text(folder: Path, name: str) -> str | None:
    """앞서 올린 파일의 글자. 아직 없으면 `None`."""

    path = folder / name
    return path.read_bytes().decode("utf-8", errors="replace") if path.is_file() else None


def korean_minute(moment: datetime) -> str:
    return moment.astimezone(KST).strftime("%Y-%m-%d %H:%M")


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


def publish_notices(folder: Path, git: Git, say: Say, current: datetime, *, read, dry_run: bool) -> int:
    """공지 목록을 읽어 올린다. 끝나는 값을 돌려준다."""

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

    stamp = korean_minute(snapshot.fetched_at)
    if not needs_upload(held_text(folder, FILE_NAME), payload, current):
        say(f"올릴 것이 없음: 공지 {len(checked.notices)}건이 그대로이고 앞서 올린 지 55분이 안 됨")
        return 0
    if dry_run:
        say(f"올리지 않음(--dry-run): 공지 {len(checked.notices)}건, 읽은 시각 {stamp} KST")
        return 0

    try:
        upload(folder, FILE_NAME, text, f"공지 목록 갱신: {len(checked.notices)}건 ({stamp} KST에 읽음)", git)
    except (subprocess.SubprocessError, OSError) as error:
        say(f"그만둠: 올리지 못함 ({type(error).__name__})")
        return 3
    say(f"올림: 공지 {len(checked.notices)}건, 읽은 시각 {stamp} KST")
    return 0


async def read_menu_pages(places: Sequence[menus.Cafeteria], today: date) -> menus.MenuReading:
    """학교 식단 쪽을 읽는다. 쪽마다 1초씩 쉬고, 금요일부터는 다음 주도 읽는다."""

    return await menus.read_menus(
        places, today, next_week=today.weekday() >= NEXT_WEEK_FROM, pause=asyncio.sleep, budget_seconds=MENU_BUDGET_SECONDS,
    )


def publish_menus(folder: Path, git: Git, say: Say, current: datetime, *, read, dry_run: bool) -> int:
    """식단을 다시 읽을 때가 된 식당만 읽어 올린다. 끝나는 값을 돌려준다."""

    today = menus.korean_date(current)
    old_text = held_text(folder, MENU_FILE_NAME)
    try:
        held = {} if old_text is None else menus.parse_relay_menus(old_text)
    except menus.MenuFetchError:
        # 쓸 수 없는 파일은 서버도 버린다. 처음부터 다시 읽어 새로 적는다.
        held = {}
    due = menus.places_to_read(held, today, current, MENU_READ_SECONDS)
    if not due:
        # 30분마다 같은 줄이 쌓이지 않게 기록 파일에는 적지 않는다.
        print("식단은 읽지 않음: 앞서 읽은 지 세 시간이 안 됨")
        return 0

    reading = asyncio.run((read or read_menu_pages)(due, today))
    names = {place.id: place.name for place in due}
    missed = ", ".join(f"{names[place_id]} {reason}" for place_id, reason in reading.failed.items())
    if not reading.weeks:
        say(f"올리지 않음: 식단을 한 곳도 읽지 못함 ({missed})")
        return 1

    weeks = menus.add_reading(held, reading, today)
    text = json.dumps(menus.relay_payload(weeks), ensure_ascii=False, indent=1) + "\n"
    try:
        same = menus.parse_relay_menus(text) == weeks and len(text.encode("utf-8")) <= menus.MAX_RELAY_BYTES
    except menus.MenuFetchError as error:
        say(f"올리지 않음: 만든 식단이 서버의 확인을 통과하지 못함 ({error})")
        return 2
    if not same:
        say("올리지 않음: 만든 글자가 식단과 다르거나 너무 큼")
        return 2

    stamp = korean_minute(max(week.fetched_at for found in reading.weeks.values() for week in found.values()))
    result = f"식단 {len(reading.weeks)}곳, 읽은 시각 {stamp} KST" + (f" (읽지 못함: {missed})" if missed else "")
    if dry_run:
        say(f"올리지 않음(--dry-run): {result}")
        return 0
    try:
        upload(folder, MENU_FILE_NAME, text, f"식단 갱신: {len(reading.weeks)}곳 ({stamp} KST에 읽음)", git)
    except (subprocess.SubprocessError, OSError) as error:
        say(f"그만둠: 식단을 올리지 못함 ({type(error).__name__})")
        return 3
    say(f"올림: {result}")
    return 0


def main(arguments: Sequence[str] | None = None, *, read=None, read_menus=None, now=None) -> int:
    parser = argparse.ArgumentParser(description="학교 공지 목록과 식당 식단을 notice-data 브랜치에 올린다.")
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

    try:
        notice_code = publish_notices(folder, git, say, current, read=read, dry_run=options.dry_run)
    finally:
        # 공지 쪽에서 생각하지 못한 오류가 나도 식단은 올린다.
        menu_code = publish_menus(folder, git, say, current, read=read_menus, dry_run=options.dry_run)
    return notice_code or menu_code


if __name__ == "__main__":
    raise SystemExit(main())

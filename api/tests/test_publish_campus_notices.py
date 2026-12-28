"""학교 공지 목록과 식당 식단을 `notice-data` 브랜치에 올리는 스크립트(api/scripts/publish_campus_notices.py)를 확인하는 테스트.

여기서는 다섯 가지를 본다.

- 만든 파일의 글자는 서버의 확인 함수(`parse_relay_list`)를 통과하고, 공지 하나가 한 줄이다.
- 공지가 그대로이고 앞서 올린 지 55분이 안 됐으면 올리지 않는다. 바뀌었거나 55분이 지났으면 올린다.
- 게시판을 다 읽지 못했으면 공지를 올리지 않는다. 받아 둔 폴더가 다른 브랜치면 그만둔다.
- 식단은 세 시간에 한 번만 읽고, 이번 주 식단이 없는 식당은 바로 읽는다. 읽지 못한 식당은 앞서 올린 것이 남는다.
- 공지와 식단은 파일도 커밋도 따로다. 한쪽이 실패해도 다른 쪽은 올라간다.

테스트는 학교 사이트에도 GitHub에도 요청을 보내지 않는다. 읽기 자리에는 가짜 함수를 끼우고,
올리는 곳은 임시 폴더에 만든 빈 저장소다. git이 없는 환경에서는 올리기 테스트를 건너뛴다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_publish_campus_notices.py -v

"가상"이 붙은 제목·부서·음식은 모두 지어낸 것이다. 실제 공지 문구와 식단은 테스트에 넣지 않는다.
"""

import asyncio
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from api.scripts import publish_campus_notices as publisher
from app.schemas.campus_menus import Meal, MenuDay
from app.schemas.campus_notices import CampusNotice
from app.services import campus_menus as menus
from app.services.campus_notices import BOARDS, NoticeSnapshot, parse_relay_list, relay_payload

# 2099-01-01 12:00 KST, 목요일. 이 날이 든 주는 해가 바뀌는 2098-12-29(월)부터 2099-01-04(일)까지다.
START = datetime(2099, 1, 1, 3, 0, tzinfo=timezone.utc)
MONDAY = date(2098, 12, 29)
ACADEMIC, EVENT, _GENERAL = BOARDS
ALL_PLACES = [place.id for place in menus.CAFETERIAS]


def notice(board, article, title="가상 공지", category=None, posted=date(2099, 1, 1)):
    return CampusNotice(
        id=f"{board.key}-{article}", title=title, url=f"{board.url}?mode=view&articleNo={article}", board=board.key,
        category=category, writer="가상 교무과", posted_on=posted, sticky=False,
    )


def notices(extra=()):
    return (
        notice(EVENT, 2, '가상 행사 "달 기지" 안내', category="교내행사", posted=date(2099, 1, 2)),
        notice(ACADEMIC, 1, "가상 수강 안내"),
        *extra,
    )


def week_menu(dish, read_at=START, monday=MONDAY):
    """한 주 내내 점심에 `dish` 하나만 나오는 지어낸 식단."""

    days = tuple(
        MenuDay(date=monday + timedelta(days=number), meals=[Meal(name="중식", items=[dish])]) for number in range(7)
    )
    return menus.WeekMenu(monday=monday, fetched_at=read_at, days=days)


def menu_text(weeks):
    return json.dumps(menus.relay_payload(weeks), ensure_ascii=False, indent=1) + "\n"


class EncodeTest(unittest.TestCase):
    def test_the_file_passes_the_servers_check_and_keeps_one_notice_per_line(self):
        payload = relay_payload(notices(), START)

        text = publisher.encode(payload)

        self.assertEqual(json.loads(text), payload)
        self.assertEqual(parse_relay_list(text).notices, notices())
        lines = text.split("\n")
        self.assertEqual(len(lines), len(notices()) + 3)
        self.assertEqual(lines[-1], "")
        self.assertTrue(all(line.startswith("  {") for line in lines[1:-2]))
        # 한글과 따옴표를 그대로 읽을 수 있게 적는다.
        self.assertIn('가상 행사 \\"달 기지\\" 안내', text)
        self.assertNotIn("\r", text)

    def test_the_same_list_always_gives_the_same_text(self):
        self.assertEqual(publisher.encode(relay_payload(notices(), START)), publisher.encode(relay_payload(notices(), START)))


class NeedsUploadTest(unittest.TestCase):
    def setUp(self):
        self.payload = relay_payload(notices(), START)
        self.old = publisher.encode(self.payload)

    def test_nothing_uploaded_yet_or_an_unreadable_file_means_upload(self):
        for old in (None, "", "가상 깨진 글자", "[]", json.dumps({"version": 1})):
            with self.subTest(old=old):
                self.assertTrue(publisher.needs_upload(old, self.payload, START))

    def test_the_same_notices_wait_fifty_five_minutes(self):
        later = relay_payload(notices(), START + timedelta(minutes=30))
        almost = START + timedelta(seconds=publisher.HEARTBEAT_SECONDS - 1)

        self.assertFalse(publisher.needs_upload(self.old, later, almost))
        self.assertTrue(publisher.needs_upload(self.old, later, almost + timedelta(seconds=1)))

    def test_changed_notices_are_uploaded_at_once(self):
        added = relay_payload(notices([notice(ACADEMIC, 3, "가상 새 공지")]), START)
        retitled = relay_payload((notice(EVENT, 2, "가상 고친 제목", category="교내행사", posted=date(2099, 1, 2)), notices()[1]), START)

        for payload in (added, retitled, {**self.payload, "version": 2}):
            self.assertTrue(publisher.needs_upload(self.old, payload, START))


class DataFolderCase(unittest.TestCase):
    """임시 폴더에 올릴 곳(origin)과 받아 둔 폴더(data)를 만든다. 앞서 올린 식단은 방금 읽은 것이라 다시 읽을 때가 아니다."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(holder.cleanup)
        root = Path(holder.name)
        self.origin = root / "origin.git"
        self.data = root / "data"
        self.git(root, "init", "--quiet", "--bare", "--initial-branch", publisher.BRANCH, str(self.origin))
        self.git(root, "clone", "--quiet", str(self.origin), str(self.data))
        for key, value in (("user.name", "가상 올림이"), ("user.email", "virtual@example.invalid"), ("commit.gpgsign", "false")):
            self.git(self.data, "config", key, value)
        self.git(self.data, "checkout", "--quiet", "-B", publisher.BRANCH)
        (self.data / "README.md").write_text("가상 안내\n", encoding="utf-8")
        self.held = {place_id: {MONDAY: week_menu("가상 옛 음식")} for place_id in ALL_PLACES}
        self.write_menus(menu_text(self.held))
        self.git(self.data, "add", "README.md", publisher.MENU_FILE_NAME)
        self.git(self.data, "commit", "--quiet", "-m", "가상 첫 커밋")
        self.git(self.data, "push", "--quiet", "origin", publisher.BRANCH)
        self.found = notices()
        self.status = "ok"
        self.now = START
        # 읽으라고 부탁받은 식당 id 목록이 차례로 쌓인다.
        self.asked = []
        self.failed = {}
        self.dish = "가상 새 음식"

    @staticmethod
    def git(folder, *arguments):
        done = subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True, encoding="utf-8")
        return done.stdout.strip()

    def write_menus(self, text):
        (self.data / publisher.MENU_FILE_NAME).write_bytes(text.encode("utf-8"))

    async def read(self):
        return NoticeSnapshot(status=self.status, fetched_at=self.now, notices=tuple(self.found))

    async def read_menus(self, places, today):
        """학교 식단 쪽 자리에 끼우는 가짜. `failed`에 적힌 식당은 읽지 못한다."""

        self.asked.append([place.id for place in places])
        monday = menus.monday_of(today)
        return menus.MenuReading(
            weeks={place.id: {monday: week_menu(self.dish, self.now, monday)} for place in places if place.id not in self.failed},
            failed={place.id: self.failed[place.id] for place in places if place.id in self.failed},
        )

    def publish(self, *extra):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = publisher.main(
                ["--data-dir", str(self.data), *extra], read=self.read, read_menus=self.read_menus, now=lambda: self.now)
        return code, printed.getvalue()

    def uploaded(self, name=publisher.FILE_NAME):
        """올린 곳(origin)의 커밋 수와 파일 글자."""

        count = int(self.git(self.origin, "rev-list", "--count", publisher.BRANCH))
        listed = self.git(self.origin, "ls-tree", "--name-only", publisher.BRANCH).split()
        text = self.git(self.origin, "show", f"{publisher.BRANCH}:{name}") if name in listed else None
        return count, text


@unittest.skipUnless(shutil.which("git"), "git이 있어야 한다")
class UploadTest(DataFolderCase):
    def test_the_first_run_uploads_and_an_unchanged_list_waits(self):
        code, printed = self.publish()

        count, text = self.uploaded()
        self.assertEqual((code, count), (0, 2))
        self.assertEqual(parse_relay_list(text + "\n").notices, notices())
        self.assertEqual(self.git(self.origin, "log", "-1", "--format=%s", publisher.BRANCH), "공지 목록 갱신: 2건 (2099-01-01 12:00 KST에 읽음)")
        # 출력에는 건수와 시각만 있고 제목은 없다.
        self.assertIn("공지 2건", printed)
        self.assertNotIn("가상 수강 안내", printed)

        self.now = START + timedelta(minutes=30)
        self.assertEqual(self.publish()[0], 0)
        self.assertEqual(self.uploaded()[0], 2)

        self.now = START + timedelta(minutes=60)
        self.assertEqual(self.publish()[0], 0)
        count, text = self.uploaded()
        self.assertEqual(count, 3)
        self.assertEqual(parse_relay_list(text + "\n").fetched_at, START + timedelta(minutes=60))

    def test_each_run_adds_one_dated_line_to_the_log_file_and_old_lines_fall_off(self):
        log = self.data.parent / "가상 기록.log"
        log.write_bytes("".join(f"가상 옛 줄 {number}\n" for number in range(publisher.LOG_KEEP_LINES + 20)).encode("utf-8"))

        self.assertEqual(self.publish("--log-file", str(log))[0], 0)
        self.status = "stale"
        self.assertEqual(self.publish("--log-file", str(log))[0], 1)

        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), publisher.LOG_KEEP_LINES)
        self.assertEqual(lines[-2], "2099-01-01 12:00 KST  올림: 공지 2건, 읽은 시각 2099-01-01 12:00 KST")
        self.assertEqual(lines[-1], "2099-01-01 12:00 KST  올리지 않음: 게시판을 다 읽지 못함 (상태 stale)")
        self.assertFalse(any("가상 수강 안내" in line for line in lines))
        # 기록 파일은 올리는 폴더 밖에 있어 커밋에 섞이지 않는다.
        self.assertEqual(self.git(self.data, "status", "--porcelain"), "")

    def test_a_changed_list_is_uploaded_at_once(self):
        self.publish()
        self.now = START + timedelta(minutes=5)
        self.found = notices([notice(ACADEMIC, 3, "가상 새 공지", posted=date(2099, 1, 3))])

        self.assertEqual(self.publish()[0], 0)

        count, text = self.uploaded()
        self.assertEqual(count, 3)
        self.assertEqual(len(parse_relay_list(text + "\n").notices), 3)

    def test_a_dry_run_uploads_nothing(self):
        code, printed = self.publish("--dry-run")

        self.assertEqual((code, self.uploaded()), (0, (1, None)))
        self.assertIn("--dry-run", printed)
        self.assertEqual(self.git(self.data, "status", "--porcelain"), "")

    def test_nothing_is_uploaded_unless_every_board_was_read(self):
        for status in ("stale", "unavailable"):
            with self.subTest(status=status):
                self.status = status
                self.assertEqual(self.publish()[0], 1)
                self.assertEqual(self.uploaded(), (1, None))

    def test_a_list_the_server_would_refuse_is_not_uploaded(self):
        # 두 게시판에 같은 번호가 아니라, 같은 공지가 두 번 든 목록.
        self.found = (notices()[0], notices()[0])

        self.assertEqual(self.publish()[0], 2)
        self.assertEqual(self.uploaded(), (1, None))

    def test_it_stops_when_the_folder_is_on_another_branch(self):
        self.git(self.data, "checkout", "--quiet", "-b", "virtual-other")

        code, printed = self.publish()

        self.assertEqual(code, 3)
        self.assertIn("브랜치가 아님", printed)
        self.assertEqual(self.uploaded(), (1, None))
        self.assertEqual(self.asked, [])


@unittest.skipUnless(shutil.which("git"), "git이 있어야 한다")
class MenuUploadTest(DataFolderCase):
    def setUp(self):
        super().setUp()
        self.publish()
        # 공지는 여기서 한 번 올라갔다. 아래 시험은 그 뒤에 식단이 하는 일만 본다.
        self.log = self.data.parent / "가상 기록.log"
        self.start = self.uploaded()[0]

    def menus_uploaded(self):
        return menus.parse_relay_menus(self.uploaded(publisher.MENU_FILE_NAME)[1])

    def dishes(self):
        """올라가 있는 식단에서 식당마다의 월요일 점심."""

        return {place_id: {monday: week.days[0].meals[0].items[0] for monday, week in by_monday.items()}
                for place_id, by_monday in self.menus_uploaded().items()}

    def changed_files(self):
        """마지막 커밋이 바꾼 파일."""

        return self.git(self.origin, "show", "--name-only", "--format=", publisher.BRANCH).split()

    def log_lines(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.is_file() else []

    def test_menus_are_read_again_only_after_three_hours_and_go_up_in_their_own_commit(self):
        self.now = START + timedelta(seconds=publisher.MENU_READ_SECONDS - 1)
        self.assertEqual(self.publish("--log-file", str(self.log))[0], 0)
        self.assertEqual(self.asked, [])
        # 식단을 읽을 때가 아니면 기록 파일에는 공지의 줄만 남는다.
        self.assertEqual(len(self.log_lines()), 1)

        self.now += timedelta(seconds=1)
        code, printed = self.publish("--log-file", str(self.log))

        self.assertEqual((code, self.asked), (0, [ALL_PLACES]))
        self.assertEqual(self.dishes(), {place_id: {MONDAY: "가상 새 음식"} for place_id in ALL_PLACES})
        self.assertEqual({week.fetched_at for found in self.menus_uploaded().values() for week in found.values()}, {self.now})
        self.assertEqual(self.changed_files(), [publisher.MENU_FILE_NAME])
        self.assertEqual(self.git(self.origin, "log", "-1", "--format=%s", publisher.BRANCH), "식단 갱신: 6곳 (2099-01-01 14:55 KST에 읽음)")
        self.assertEqual(self.log_lines()[-1], "2099-01-01 14:55 KST  올림: 식단 6곳, 읽은 시각 2099-01-01 14:55 KST")
        self.assertNotIn("음식", printed + "".join(self.log_lines()))
        self.assertEqual(self.git(self.data, "status", "--porcelain"), "")

        self.now += timedelta(minutes=30)
        self.publish()
        self.assertEqual(len(self.asked), 1)

    def test_a_folder_without_menus_or_with_an_unreadable_file_gets_a_new_one(self):
        for text in (None, "가상 깨진 글자", json.dumps({"version": 2, "places": []})):
            with self.subTest(text=text):
                self.asked.clear()
                if text is None:
                    (self.data / publisher.MENU_FILE_NAME).unlink()
                else:
                    self.write_menus(text)
                self.dish = f"가상 음식 {text is None}"

                self.assertEqual(self.publish()[0], 0)

                self.assertEqual(self.asked, [ALL_PLACES])
                self.assertEqual(self.dishes(), {place_id: {MONDAY: self.dish} for place_id in ALL_PLACES})
                self.now += timedelta(minutes=1)

    def test_when_the_held_week_is_over_the_new_week_is_read_at_once(self):
        # 2099-01-04(일) 23:50 KST에 읽은 식단은, 20분 뒤 월요일이 되면 지난주 것이다.
        sunday = datetime(2099, 1, 4, 14, 50, tzinfo=timezone.utc)
        self.held = {place_id: {MONDAY: week_menu("가상 옛 음식", sunday)} for place_id in ALL_PLACES}
        # 한 곳은 다음 주 식단까지 미리 읽어 두었다.
        self.held["dorm-pureum"][MONDAY + timedelta(days=7)] = week_menu("가상 미리 읽은 음식", sunday, MONDAY + timedelta(days=7))
        self.write_menus(menu_text(self.held))
        self.git(self.data, "commit", "--quiet", "-am", "가상 일요일 식단")
        self.git(self.data, "push", "--quiet", "origin", publisher.BRANCH)
        self.now = sunday
        self.publish()
        self.assertEqual(self.asked, [])

        self.now = sunday + timedelta(minutes=20)
        self.assertEqual(self.publish()[0], 0)

        self.assertEqual(self.asked, [[place_id for place_id in ALL_PLACES if place_id != "dorm-pureum"]])
        expected = {place_id: {MONDAY + timedelta(days=7): "가상 새 음식"} for place_id in ALL_PLACES}
        expected["dorm-pureum"] = {MONDAY + timedelta(days=7): "가상 미리 읽은 음식"}
        self.assertEqual(self.dishes(), expected)

    def test_a_cafeteria_that_could_not_be_read_keeps_its_menu_and_is_the_only_one_asked_next_time(self):
        self.now = START + timedelta(hours=3)
        self.failed = {"dorm-oreum-3": "status 500"}

        code, _ = self.publish("--log-file", str(self.log))

        self.assertEqual(code, 0)
        self.assertEqual(self.dishes()["dorm-oreum-3"], {MONDAY: "가상 옛 음식"})
        self.assertEqual(self.dishes()["union-set-meal"], {MONDAY: "가상 새 음식"})
        self.assertEqual(self.log_lines()[-1], "2099-01-01 15:00 KST  올림: 식단 5곳, 읽은 시각 2099-01-01 15:00 KST (읽지 못함: 오름관 3동 식당 status 500)")

        self.now += timedelta(minutes=30)
        self.failed = {}
        self.publish()
        self.assertEqual(self.asked, [ALL_PLACES, ["dorm-oreum-3"]])
        self.assertEqual(self.dishes()["dorm-oreum-3"], {MONDAY: "가상 새 음식"})

    def test_nothing_goes_up_when_no_cafeteria_could_be_read(self):
        self.now = START + timedelta(hours=3)
        self.failed = dict.fromkeys(ALL_PLACES, "ConnectTimeout")
        before = self.uploaded(publisher.MENU_FILE_NAME)[1]

        code, printed = self.publish()

        self.assertEqual(code, 1)
        self.assertIn("올리지 않음: 식단을 한 곳도 읽지 못함 (정찬식당 ConnectTimeout, ", printed)
        self.assertEqual(self.uploaded(publisher.MENU_FILE_NAME)[1], before)
        # 같은 때에 읽은 공지는 올라갔다.
        self.assertEqual(self.uploaded()[0], self.start + 1)
        self.assertEqual(self.changed_files(), [publisher.FILE_NAME])

    def test_menus_go_up_when_the_notices_could_not_be_read(self):
        self.now = START + timedelta(hours=3)
        self.status = "stale"
        # 앞에서 커밋하다 만 파일이 남아 있어도 식단 커밋에 섞이지 않는다.
        (self.data / "README.md").write_text("가상 고친 안내\n", encoding="utf-8")
        self.git(self.data, "add", "README.md")

        self.assertEqual(self.publish()[0], 1)

        self.assertEqual(self.uploaded()[0], self.start + 1)
        self.assertEqual(self.changed_files(), [publisher.MENU_FILE_NAME])
        self.assertEqual(self.dishes()["union-snack-bar"], {MONDAY: "가상 새 음식"})

    def test_menus_go_up_even_when_reading_the_notices_breaks_in_an_unknown_way(self):
        self.now = START + timedelta(hours=3)

        async def broken():
            raise RuntimeError("가상 오류")

        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
            publisher.main(["--data-dir", str(self.data)], read=broken, read_menus=self.read_menus, now=lambda: self.now)

        self.assertEqual(self.dishes()["union-snack-bar"], {MONDAY: "가상 새 음식"})

    def test_a_dry_run_reads_but_leaves_the_folder_and_the_branch_alone(self):
        self.now = START + timedelta(hours=3)

        code, printed = self.publish("--dry-run")

        self.assertEqual((code, len(self.asked)), (0, 1))
        self.assertIn("올리지 않음(--dry-run): 식단 6곳, 읽은 시각 2099-01-01 15:00 KST", printed)
        self.assertEqual(self.uploaded()[0], self.start)
        self.assertEqual(self.git(self.data, "status", "--porcelain"), "")

    def test_menus_the_server_would_refuse_are_not_uploaded(self):
        self.now = START + timedelta(hours=3)
        self.dish = "가상  빈칸이 둘"

        code, printed = self.publish()

        self.assertEqual(code, 2)
        self.assertIn("서버의 확인을 통과하지 못함", printed)

        # 서버가 받는 크기를 넘는 파일도 올리지 않는다.
        self.dish = "가상 새 음식"
        with mock.patch.object(menus, "MAX_RELAY_BYTES", 1000):
            code, printed = self.publish()
        self.assertEqual(code, 2)
        self.assertIn("너무 큼", printed)
        self.assertEqual(set(self.dishes()["union-set-meal"].values()), {"가상 옛 음식"})

    def test_the_next_week_is_read_from_friday_on_with_pauses_and_a_time_limit(self):
        calls = []

        async def read_menus(places, today, **options):
            calls.append((today, options))
            return menus.MenuReading()

        with mock.patch.object(menus, "read_menus", read_menus):
            for number in range(7):
                asyncio.run(publisher.read_menu_pages(menus.CAFETERIAS, MONDAY + timedelta(days=number)))

        self.assertEqual([options.pop("next_week") for _, options in calls], [False] * 4 + [True] * 3)
        self.assertTrue(all(options == {"pause": asyncio.sleep, "budget_seconds": publisher.MENU_BUDGET_SECONDS} for _, options in calls))


if __name__ == "__main__":
    unittest.main()

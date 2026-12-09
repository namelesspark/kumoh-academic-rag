"""학교 공지 목록을 `notice-data` 브랜치에 올리는 스크립트(api/scripts/publish_campus_notices.py)를 확인하는 테스트.

여기서는 세 가지를 본다.

- 만든 파일의 글자는 서버의 확인 함수(`parse_relay_list`)를 통과하고, 공지 하나가 한 줄이다.
- 공지가 그대로이고 앞서 올린 지 55분이 안 됐으면 올리지 않는다. 바뀌었거나 55분이 지났으면 올린다.
- 게시판을 다 읽지 못했으면 아무것도 올리지 않는다. 받아 둔 폴더가 다른 브랜치면 그만둔다.

테스트는 학교 사이트에도 GitHub에도 요청을 보내지 않는다. 읽기 자리에는 가짜 함수를 끼우고,
올리는 곳은 임시 폴더에 만든 빈 저장소다. git이 없는 환경에서는 올리기 테스트를 건너뛴다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_publish_campus_notices.py -v

"가상"이 붙은 제목·부서는 모두 지어낸 것이다. 실제 공지 문구는 테스트에 넣지 않는다.
"""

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

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from api.scripts import publish_campus_notices as publisher
from app.schemas.campus_notices import CampusNotice
from app.services.campus_notices import BOARDS, NoticeSnapshot, parse_relay_list, relay_payload

START = datetime(2099, 1, 1, 3, 0, tzinfo=timezone.utc)
ACADEMIC, EVENT, _GENERAL = BOARDS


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


@unittest.skipUnless(shutil.which("git"), "git이 있어야 한다")
class UploadTest(unittest.TestCase):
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
        self.git(self.data, "add", "README.md")
        self.git(self.data, "commit", "--quiet", "-m", "가상 첫 커밋")
        self.git(self.data, "push", "--quiet", "origin", publisher.BRANCH)
        self.found = notices()
        self.status = "ok"
        self.now = START

    @staticmethod
    def git(folder, *arguments):
        done = subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True, encoding="utf-8")
        return done.stdout.strip()

    async def read(self):
        return NoticeSnapshot(status=self.status, fetched_at=self.now, notices=tuple(self.found))

    def publish(self, *extra):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = publisher.main(["--data-dir", str(self.data), *extra], read=self.read, now=lambda: self.now)
        return code, printed.getvalue()

    def uploaded(self):
        """올린 곳(origin)의 커밋 수와 파일 글자."""

        count = int(self.git(self.origin, "rev-list", "--count", publisher.BRANCH))
        listed = self.git(self.origin, "ls-tree", "--name-only", publisher.BRANCH).split()
        text = self.git(self.origin, "show", f"{publisher.BRANCH}:{publisher.FILE_NAME}") if publisher.FILE_NAME in listed else None
        return count, text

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


if __name__ == "__main__":
    unittest.main()

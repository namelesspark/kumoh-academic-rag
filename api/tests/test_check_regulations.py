"""규정집에 새 개정본이 올라왔는지 확인하는 스크립트(api/scripts/check_regulations.py)를 확인하는 테스트.

여기서는 다섯 가지를 본다.

- 목록 쪽에서 이름이 같은 글 가운데 가장 새 글을, 글 쪽에서 가장 새 「전문」 파일을 고른다.
- 날짜가 뒤인 개정본, 같은 날짜로 바꿔 올린 파일, 새 글로 옮긴 규정을 알아챈다. 바뀐 것이 없으면 조용하다.
- 파일 내려받기 주소는 열지 않는다. 방화벽이 막으면 남은 규정을 열지 않는다.
- 같은 소식은 하루에 한 번만 알린다. 사흘 넘게 확인하지 못하거나 목록 파일이 틀리면 그것도 알린다.
- 한 규정을 읽지 못해도 다른 규정은 확인하고, 앞서 확인한 것을 잊지 않는다. 기억 파일이 깨지면 새로 만든다.

테스트는 학교 사이트에 요청을 보내지 않고 알림도 띄우지 않는다. 읽기와 알림 자리에는 가짜 함수를 끼운다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_check_regulations.py -v

"가상"이 붙은 규정과 파일 이름은 모두 지어낸 것이다. 실제 규정의 글은 테스트에 넣지 않는다.
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from api.scripts import check_regulations as checker

START = datetime(2099, 1, 1, 3, 0, tzinfo=timezone.utc)  # 2099-01-01 12:00 KST
GREENHOUSE, OBSERVATORY = "국립금오공과대학교 가상온실 규정", "국립금오공과대학교 가상천문대 규정"
BLOCK_PAGE = "- 가상 차단 안내 (CODE-WF)<br><br>"


def list_page(*posts):
    """규정집 목록 쪽. `posts`는 (글 번호, 제목)이다. 제목 옆에는 휴대전화용 덧글이 붙는다."""

    rows = "".join(
        f'<tr><td class="title left"><a href="?mode=view&amp;articleNo={number}&amp;article.offset=0">'
        f'<span class="title-wrapper">\n[가상행정]\n{title}\n<span class="mobile-info"><span>가상과</span>'
        f'<span class="icon-bar"></span><span>2098-01-01</span></span></span></a></td></tr>'
        for number, title in posts
    )
    return f'<a href="?mode=list">목록</a><table><tbody>{rows}</tbody></table>'


def post_page(*files):
    """규정집 글 쪽. `files`는 (갈래, 날짜, 파일 번호, 파일 이름)이다."""

    return "".join(
        f'<p><a class="file-down-btn hwpx" href="?mode=download&amp;articleNo=1&amp;attachNo={number}">\n'
        f"<strong>[{kind} : {day}]</strong>{name}<!--가상 규정.hwpx--></a></p>"
        for kind, day, number, name in files
    )


class Board:
    """가짜 규정집. 주소마다 돌려줄 쪽을 정하고, 어떤 주소를 열었는지 적어 둔다."""

    def __init__(self):
        self.lists = {
            "가상온실": list_page((20, "국립금오공과대학교 가상온실규정(7차~)"), (3, "금오공과대학교 가상온실규정(~6차)")),
            "가상천문대": list_page((30, "국립금오공과대학교 가상천문대 규정")),
        }
        self.posts = {
            20: post_page(("전문", "2098-06-01", 201, "가상 온실 전문.hwpx"), ("전문", "2097-06-01", 101, "가상 옛 전문.hwp")),
            30: post_page(("전문", "2098-03-02", 301, "가상 천문대 전문.hwp")),
        }
        self.opened = []

    def fetch(self, url):
        self.opened.append(url)
        query = parse_qs(urlsplit(url).query)
        found = self.lists[query["srSearchVal"][0]] if query["mode"] == ["list"] else self.posts[int(query["articleNo"][0])]
        if isinstance(found, Exception):
            raise found
        return found


def document(title=GREENHOUSE, day=date(2098, 6, 1), post=20):
    return checker.Document(title, day, post)


BOTH = (document(), document(OBSERVATORY, date(2098, 3, 2), 30))
KNOWN = {GREENHOUSE: {"effective_date": "2098-06-01", "file": 201}, OBSERVATORY: {"effective_date": "2098-03-02", "file": 301}}


class ReadPagesTest(unittest.TestCase):
    def test_the_newest_post_with_the_same_name_is_chosen(self):
        page = list_page(
            (50, "재단법인 국립금오공과대학교발전기금 가상온실 지급 규정"), (40, "국립금오공과대학교 대학원 가상온실 규정"),
            (3, "금오공과대학교 가상온실규정(~6차)"), (20, "국립금오공과대학교 가상온실규정(7차 개정~ )"),
        )
        self.assertEqual(checker.newest_post(page, GREENHOUSE), 20)

    def test_a_list_without_the_regulation_is_an_error(self):
        with self.assertRaisesRegex(checker.PageError, "찾지 못함"):
            checker.newest_post(list_page((40, "국립금오공과대학교 대학원 가상온실 규정")), GREENHOUSE)

    def test_the_newest_full_text_file_is_chosen(self):
        page = post_page(
            ("전문", "2097-06-01", 999, "가상 옛 전문.hwp"), ("전문", "2098-06-01", 201, "가상 처음 올린 전문.hwpx"),
            ("전문", "2098-06-01", 205, "가상 다시 올린 전문.hwpx"), ("대비표", "2099-01-01", 300, "가상 대비표.hwpx"),
            ("전문", "", 400, "가상 날짜 없는 전문.hwp"), ("전문", "2099-02-30", 500, "가상 없는 날.hwp"),
        ) + '<a href="?mode=view"><strong>[전문 : 2099-01-05]</strong>가상 파일 번호 없는 링크</a>'
        self.assertEqual(checker.newest_edition(page), checker.Edition(date(2098, 6, 1), 205, "가상 다시 올린 전문.hwpx"))

    def test_a_post_without_full_text_files_is_an_error(self):
        for page in ("", "<p>가상 점검 중</p>", post_page(("대비표", "2099-01-01", 300, "가상 대비표.hwpx"))):
            with self.subTest(page=page[:20]), self.assertRaisesRegex(checker.PageError, "전문 파일을 찾지 못함"):
                checker.newest_edition(page)

    def test_the_firewall_page_is_told_apart_from_other_errors(self):
        with self.assertRaises(checker.Blocked):
            checker.newest_post(BLOCK_PAGE, GREENHOUSE)
        with self.assertRaises(checker.Blocked):
            checker.newest_edition(BLOCK_PAGE)

    def test_names_are_compared_without_the_school_the_category_and_the_revision_range(self):
        for title in ("[가상행정]\n국립금오공과대학교 가상온실규정(7차~)", "금오공과대학교 가상온실 규정(~6차 개정 )", "가상 온실 규정"):
            self.assertEqual(checker.regulation_key(title), "가상온실규정")
        self.assertEqual(checker.regulation_key("국립금오공과대학교 가상온실 규정(야간)"), "가상온실규정(야간)")
        self.assertEqual([checker.search_word(title) for title in (GREENHOUSE, "국립금오공과대학교학칙")], ["가상온실", "학칙"])


class FetchTest(unittest.TestCase):
    class Reply(io.BytesIO):
        pass

    def open_with(self, reply):
        opener = mock.Mock()
        opener.open.side_effect = reply if isinstance(reply, Exception) else None
        opener.open.return_value = reply
        return opener, mock.patch.object(checker.urllib.request, "build_opener", return_value=opener)

    def test_a_download_address_is_never_opened(self):
        opener, patch = self.open_with(self.Reply(b""))
        with patch:
            for query in ("mode=download&articleNo=1&attachNo=2", "mode=view&mode=download", "articleNo=1", ""):
                with self.subTest(query=query), self.assertRaises(checker.PageError):
                    checker.fetch_page(f"{checker.BOARD_URL}?{query}")
        opener.open.assert_not_called()

    def test_the_request_says_who_is_asking(self):
        opener, patch = self.open_with(self.Reply("가상 쪽".encode()))
        with patch as build:
            self.assertEqual(checker.fetch_page(checker.post_url(20)), "가상 쪽")
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, f"{checker.BOARD_URL}?mode=view&articleNo=20")
        self.assertEqual(request.get_header("User-agent"), checker.USER_AGENT)
        self.assertNotIn("Mozilla", checker.USER_AGENT)
        self.assertIn("https://github.com/namelesspark/kumoh-academic-rag", checker.USER_AGENT)
        self.assertEqual(opener.open.call_args.kwargs, {"timeout": checker.TIMEOUT_SECONDS})
        # 다른 주소로 넘기는 응답을 따라가지 않는 열기 도구를 쓴다.
        self.assertIs(build.call_args.args[0], checker._NoRedirect)
        self.assertIsNone(checker._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid/"))

    def test_error_answers_and_too_large_pages_say_why(self):
        broken = checker.urllib.error.HTTPError(checker.BOARD_URL, 503, "", {}, None)
        self.addCleanup(broken.close)
        for reply, reason in ((broken, "status 503"), (self.Reply(b"a" * 11), "page too large")):
            _opener, patch = self.open_with(reply)
            with self.subTest(reason=reason), patch, mock.patch.object(checker, "MAX_PAGE_BYTES", 10):
                with self.assertRaisesRegex(checker.PageError, reason):
                    checker.fetch_page(checker.post_url(20))


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.board = Board()
        self.pauses = []

    def check(self, documents=BOTH, files=KNOWN):
        return checker.check(documents, files, self.board.fetch, self.pauses.append)

    def test_nothing_new_is_quiet_and_reads_two_pages_for_each_regulation(self):
        self.assertEqual(self.check(), ([], [], KNOWN))
        modes = [parse_qs(urlsplit(url).query)["mode"][0] for url in self.board.opened]
        self.assertEqual(modes, ["list", "view", "list", "view"])
        self.assertTrue(all(url.startswith(checker.BOARD_URL + "?") for url in self.board.opened))
        self.assertEqual(self.pauses, [checker.PAUSE_SECONDS] * 3)  # 첫 쪽 앞에서는 쉬지 않는다.

    def test_the_first_check_remembers_the_files(self):
        self.assertEqual(self.check(files={}), ([], [], KNOWN))

    def test_a_later_edition_is_news(self):
        self.board.posts[20] = post_page(("전문", "2098-12-22", 209, "가상 새 전문.hwpx")) + self.board.posts[20]
        for files in ({}, KNOWN):
            with self.subTest(remembered=bool(files)):
                news, missed, kept = self.check(files=files)
                self.assertEqual([(item.title, item.post, item.edition.file) for item in news], [(GREENHOUSE, 20, 209)])
                self.assertEqual(news[0].text, "2098-12-22 개정본이 올라왔습니다. 지금 쓰는 글은 2098-06-01 시행본입니다.")
                self.assertEqual(missed, [])
                # 아직 쓰지 않는 파일을 쓰는 것으로 기억하지 않는다.
                self.assertEqual(kept.get(GREENHOUSE), files.get(GREENHOUSE))

    def test_a_file_put_up_again_with_the_same_date_is_news(self):
        self.board.posts[20] = post_page(("전문", "2098-06-01", 207, "가상 고친 전문.hwpx"))
        news, _missed, kept = self.check()
        self.assertEqual([item.text for item in news], ["규정집의 전문 파일이 바뀌었습니다(2098-06-01)."])
        self.assertEqual(kept, KNOWN)

    def test_another_edition_before_the_effective_date_is_news(self):
        # 2099-03-01에 시행하는 규정을 미리 쓰는 동안, 그 전에 한 번 더 고친 파일이 올라온 경우
        early = document(day=date(2099, 3, 1))
        _news, _missed, kept = self.check((early,), {})
        self.assertEqual(kept, {GREENHOUSE: {"effective_date": "2099-03-01", "file": 201}})
        self.board.posts[20] = post_page(("전문", "2099-01-15", 211, "가상 또 고친 전문.hwpx"))
        news, _missed, _kept = self.check((early,), kept)
        self.assertEqual([item.text for item in news], ["규정집의 전문 파일이 바뀌었습니다(2099-01-15)."])

    def test_a_regulation_moved_to_a_new_post_is_news(self):
        self.board.lists["가상온실"] = list_page((60, "국립금오공과대학교 가상온실규정(9차~)"), (20, "국립금오공과대학교 가상온실규정(7차~8차)"))
        self.board.posts[60] = post_page(("전문", "2099-01-02", 601, "가상 9차 전문.hwpx"))
        news, _missed, _kept = self.check()
        self.assertEqual(news[0].post, 60)
        self.assertEqual(news[0].text, "2099-01-02 개정본이 올라왔습니다. 지금 쓰는 글은 2098-06-01 시행본입니다. 규정집의 새 글로 옮겨졌습니다.")

    def test_a_changed_effective_date_forgets_the_old_file(self):
        self.board.posts[20] = post_page(("전문", "2098-12-22", 209, "가상 새 전문.hwpx"))
        news, _missed, kept = self.check((document(day=date(2098, 12, 22)),), KNOWN)
        self.assertEqual((news, kept), ([], {GREENHOUSE: {"effective_date": "2098-12-22", "file": 209}}))

    def test_one_unread_regulation_does_not_stop_the_others(self):
        self.board.posts[30] = post_page(("전문", "2098-12-01", 302, "가상 새 전문.hwp"))
        # 통신이 중간에 끊긴 것처럼 미리 생각하지 못한 오류도 적고 넘어간다.
        for error, reason in ((checker.PageError("status 503"), "status 503"), (TimeoutError(), "TimeoutError"), (IncompleteRead(b""), "IncompleteRead")):
            with self.subTest(reason=reason):
                self.board.lists["가상온실"] = error
                news, missed, kept = self.check()
                self.assertEqual([item.title for item in news], [OBSERVATORY])
                self.assertEqual(missed, [f"{GREENHOUSE} ({reason})"])
                self.assertEqual(kept, KNOWN)

    def test_the_firewall_stops_the_whole_check(self):
        self.board.lists["가상온실"] = BLOCK_PAGE
        news, missed, kept = self.check()
        self.assertEqual((news, missed, kept), ([], [f"{GREENHOUSE} (학교 방화벽이 막음)"], KNOWN))
        self.assertEqual(len(self.board.opened), 1)


class MainTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.manifest = self.folder / "manifest.json"
        self.state = self.folder / "state.json"
        self.log = self.folder / "check.log"
        self.board = Board()
        self.toasts = []
        self.toast_works = True
        self.write_manifest()

    def write_manifest(self, greenhouse="2098-06-01", url=None):
        rows = [(GREENHOUSE, greenhouse, url or checker.post_url(20)), (OBSERVATORY, "2098-03-02", checker.post_url(30))]
        documents = [
            {"path": f"{number}.txt", "document_title": title, "effective_date": day, "source_url": source}
            for number, (title, day, source) in enumerate(rows)
        ]
        self.manifest.write_text(json.dumps({"documents": documents}, ensure_ascii=False), encoding="utf-8")

    def toast(self, title, body, url):
        self.toasts.append((title, body, url))
        return self.toast_works

    def run_at(self, moment=START, *options, notify=True):
        arguments = ["--manifest", str(self.manifest), "--state", str(self.state), "--log-file", str(self.log)]
        with contextlib.redirect_stdout(io.StringIO()):
            return checker.main(
                arguments + ["--notify"] * notify + list(options),
                fetch=self.board.fetch, pause=lambda _seconds: None, now=lambda: moment, toast=self.toast,
            )

    def lines(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def new_edition(self, number=209):
        self.board.posts[20] = post_page(("전문", "2098-12-22", number, "가상 새 전문.hwpx"))

    def test_a_quiet_run_writes_one_line_and_shows_nothing(self):
        self.assertEqual(self.run_at(), 0)
        self.assertEqual(self.lines(), ["2099-01-01 12:00 KST  새 개정본 없음: 규정 2건 확인"])
        self.assertEqual(self.toasts, [])

    def test_the_same_news_is_shown_once_a_day(self):
        self.new_edition()
        for hours in (0, 4, 8, 11):  # 12시, 16시, 20시, 23시
            self.assertEqual(self.run_at(START + timedelta(hours=hours)), 0)
        self.assertEqual(
            self.toasts,
            [(GREENHOUSE, "2098-12-22 개정본이 올라왔습니다. 지금 쓰는 글은 2098-06-01 시행본입니다.", checker.post_url(20))],
        )
        self.run_at(START + timedelta(hours=12))  # 다음 날 0시
        self.assertEqual(len(self.toasts), 2)
        self.assertEqual(len(self.lines()), 5)  # 기록에는 돌 때마다 남는다.
        self.assertIn("파일 이름은 「가상 새 전문.hwpx」", self.lines()[0])

    def test_a_failed_check_in_between_does_not_show_it_twice(self):
        self.new_edition()
        page = self.board.lists["가상온실"]
        for hours, found in ((0, page), (4, TimeoutError()), (8, page)):
            self.board.lists["가상온실"] = found
            self.run_at(START + timedelta(hours=hours))
        self.assertEqual(len(self.toasts), 1)

    def test_another_file_on_the_same_day_is_shown_again(self):
        self.new_edition()
        self.run_at()
        self.new_edition(number=212)
        self.run_at(START + timedelta(hours=4))
        self.assertEqual(len(self.toasts), 2)

    def test_a_toast_that_did_not_show_is_tried_again(self):
        self.new_edition()
        self.toast_works = False
        self.assertEqual(self.run_at(), 0)
        self.assertIn(f"알림을 띄우지 못함: {GREENHOUSE}", self.lines()[-1])
        self.toast_works = True
        self.run_at(START + timedelta(hours=4))
        self.run_at(START + timedelta(hours=8))
        self.assertEqual(len(self.toasts), 2)

    def test_without_notify_nothing_is_shown_or_counted_as_shown(self):
        self.new_edition()
        self.run_at(notify=False)
        self.assertEqual(self.toasts, [])
        self.run_at(START + timedelta(hours=4))
        self.assertEqual(len(self.toasts), 1)

    def test_three_days_without_a_full_check_is_shown(self):
        self.run_at()
        self.board.lists["가상온실"] = checker.PageError("status 503")
        for days in (1, 3):
            self.assertEqual(self.run_at(START + timedelta(days=days)), 1)
        self.assertEqual(self.toasts, [])
        self.assertEqual(self.run_at(START + timedelta(days=3, hours=4)), 1)
        self.assertEqual([title for title, _body, _url in self.toasts], ["규정집을 사흘 넘게 확인하지 못했습니다"])
        self.assertIn(f"확인하지 못함: {GREENHOUSE} (status 503)", self.lines()[-1])

    def test_three_days_are_counted_from_the_first_run_when_it_never_worked(self):
        self.board.lists["가상온실"] = BLOCK_PAGE
        self.assertEqual(self.run_at(), 1)
        self.assertEqual(self.toasts, [])
        self.run_at(START + timedelta(days=3, hours=1))
        self.assertEqual(len(self.toasts), 1)

    def test_the_memory_file_survives_between_runs(self):
        self.run_at()
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(state, {"files": KNOWN, "told": {}, "last_ok": START.isoformat()})
        self.board.posts[20] = post_page(("전문", "2098-06-01", 207, "가상 고친 전문.hwpx"))
        self.run_at(START + timedelta(hours=4))
        self.assertEqual([body for _title, body, _url in self.toasts], ["규정집의 전문 파일이 바뀌었습니다(2098-06-01)."])
        # 규정 글을 새것으로 바꾸고 시행일을 고치면 조용해진다.
        self.new_edition()
        self.write_manifest(greenhouse="2098-12-22")
        self.run_at(START + timedelta(days=2))
        self.assertIn("새 개정본 없음", self.lines()[-1])

    def test_a_bad_manifest_stops_before_any_request_and_is_shown(self):
        good = self.manifest.read_text(encoding="utf-8")
        broken = (
            "{", '{"documents": []}', '{"documents": [{}]}', good.replace("2098-06-01", "2098-02-30"),
            good.replace("mode=view&articleNo=20", "mode=view"), good.replace("https://www.kumoh.ac.kr", "https://example.invalid"),
        )
        for text in broken:
            with self.subTest(text=text[:40]):
                self.manifest.write_text(text, encoding="utf-8")
                self.toasts.clear()
                self.assertEqual(self.run_at(), 2)
                self.assertRegex(self.lines()[-1], "그만둠: 규정 목록 파일")
                self.assertEqual([title for title, _body, _url in self.toasts], ["규정집 확인이 멈췄습니다"])
                self.assertEqual(self.run_at(notify=False), 2)
                self.assertEqual(len(self.toasts), 1)
        self.assertEqual(self.board.opened, [])
        self.manifest.write_text(good, encoding="utf-8-sig")  # 윈도우 편집기가 붙이는 표식은 받아 준다.
        self.assertEqual(self.run_at(), 0)

    def test_a_broken_memory_file_is_made_again(self):
        whole = {"files": KNOWN, "told": {}, "last_ok": START.isoformat()}
        broken = (
            "", "[]", "\x00" * 40, json.dumps({**whole, "files": {GREENHOUSE: 201}}), json.dumps({**whole, "told": {GREENHOUSE: 1}}),
            json.dumps({**whole, "last_ok": None}), json.dumps({"files": KNOWN}),
        )
        for text in broken:
            with self.subTest(text=text[:60]):
                self.state.write_text(text, encoding="utf-8")
                self.assertEqual(self.run_at(), 0)
                self.assertEqual(json.loads(self.state.read_text(encoding="utf-8")), whole)

    def test_a_memory_file_that_cannot_be_written_is_reported(self):
        self.state.mkdir()
        self.assertEqual(self.run_at(), 2)
        self.assertIn("그만둠: 기억 파일을 적지 못함", self.lines()[-1])

    def test_the_log_keeps_the_last_lines_only(self):
        self.log.write_text("".join(f"{number}\n" for number in range(700)), encoding="utf-8")
        self.run_at()
        self.assertEqual(len(self.lines()), checker.LOG_KEEP_LINES)
        self.assertEqual(self.lines()[0], str(700 - checker.LOG_KEEP_LINES + 1))


class ToastTest(unittest.TestCase):
    def test_page_text_cannot_break_out_of_the_toast(self):
        text = checker.toast_xml('가상 <규정> & "이름"', "</text><text>가상", 'https://example.invalid/?a=1&b="2"')
        toast = ElementTree.fromstring(text)
        self.assertEqual([node.text for node in toast.iter("text")], ['가상 <규정> & "이름"', "</text><text>가상"])
        self.assertEqual(toast.get("launch"), 'https://example.invalid/?a=1&b="2"')
        self.assertEqual(toast.find("actions/action").get("arguments"), 'https://example.invalid/?a=1&b="2"')

    def test_the_text_is_passed_as_input_and_not_as_a_command(self):
        with mock.patch.object(checker.sys, "platform", "win32"), mock.patch.object(checker.subprocess, "run") as run:
            self.assertTrue(checker.show_toast("가상 '; 명령", "가상 $(명령)", checker.post_url(20)))
        command = run.call_args.args[0]
        self.assertEqual(command[:4], ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"])
        self.assertEqual(command[4:], [checker._TOAST_SCRIPT])
        self.assertNotIn("가상", checker._TOAST_SCRIPT)
        sent = checker.base64.b64decode(run.call_args.kwargs["input"]).decode("utf-8")
        self.assertEqual(sent, checker.toast_xml("가상 '; 명령", "가상 $(명령)", checker.post_url(20)))

    def test_a_failed_toast_is_reported(self):
        with mock.patch.object(checker.sys, "platform", "win32"), mock.patch.object(checker.subprocess, "run", side_effect=OSError):
            self.assertFalse(checker.show_toast("가상", "가상", checker.BOARD_URL))
        with mock.patch.object(checker.sys, "platform", "linux"), mock.patch.object(checker.subprocess, "run") as run:
            self.assertFalse(checker.show_toast("가상", "가상", checker.BOARD_URL))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()

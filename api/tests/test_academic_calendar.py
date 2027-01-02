"""서버를 띄우지 않고 학년도·학기별 학사일정 응답을 확인한다.

날짜가 학교 목록과 같은지는 이 검사가 보지 않는다(학교 글을 저장소에 두지 않는다). 옮겨 적을 때 사람이 학교 목록과 견준다.
여기서는 응답의 모양, 순서, 학기에 담는 범위, 학생이 자주 찾는 일정 몇 개가 빠지지 않았는지를 본다.
"""

from datetime import date
import pathlib
import sys
import unittest
from unittest.mock import patch

from pydantic import ValidationError

TESTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from asgi_harness import call_app
from app.main import VALIDATION_ERROR_MESSAGE, app
from app.schemas.academic_calendar import AcademicCalendarEvent
from app.services.academic_calendar import ACADEMIC_CALENDAR, get_academic_calendar_events, registration_grades


CALENDAR = "/api/v1/academic-calendar"
OFFICIAL_SOURCE = {
    "title": "학사일정",
    "url": "https://www.kumoh.ac.kr/ko/schedule_reg.do",
    "checked_on": "2027-01-02",
}
KINDS = {"enroll", "exam", "holiday", "register", "neutral"}
REGISTRATION_EVENTS = [
    {
        "audience": audience,
        "kind": "enroll",
        "starts_on": starts_on,
        "ends_on": ends_on,
        "sources": [OFFICIAL_SOURCE],
    }
    for audience, starts_on, ends_on in (
        ("1·4학년 수강신청", "2027-02-11", "2027-02-12"),
        ("2·3학년 수강신청", "2027-02-15", "2027-02-16"),
        ("신입생·편입생 수강신청", "2027-02-17", "2027-02-17"),
        ("전체 학년 수강신청 (타학부·타학년 과목)", "2027-02-18", "2027-02-18"),
    )
]
# 학생이 자주 찾는 일정. (이름, 시작, 끝, 갈래)
OFTEN_ASKED = (
    ("겨울 계절수업", "2026-12-23", "2027-01-14", "neutral"),
    ("조기졸업·졸업유예 신청", "2027-01-11", "2027-01-15", "neutral"),
    ("휴학·복학 신청 (1차)", "2027-01-11", "2027-01-19", "neutral"),
    ("복학 신청 마감", "2027-02-10", "2027-02-10", "neutral"),
    ("등록금 납부", "2027-02-22", "2027-02-25", "register"),
    ("개강", "2027-03-02", "2027-03-02", "neutral"),
    ("수강신청 확인·변경", "2027-03-02", "2027-03-08", "enroll"),
    ("수업일수 1/4선 (수강 확정)", "2027-03-26", "2027-03-26", "neutral"),
    ("기말시험", "2027-06-14", "2027-06-18", "exam"),
    ("여름방학 시작", "2027-06-21", "2027-06-21", "holiday"),
)


class AcademicCalendarEndpointTest(unittest.TestCase):
    def test_returns_the_first_term_of_2027_in_order(self):
        response = call_app(app, "GET", f"{CALENDAR}/2027/1")

        self.assertEqual(response.status, 200)
        events = response.json()["events"]
        # 학교 목록 49줄 가운데 날짜가 같은 일정 네 쌍(신청 세 쌍, 확정 발표 한 쌍)을 한 건씩으로 묶어 45건이다.
        self.assertEqual(len(events), 45)
        self.assertEqual([event["starts_on"] for event in events], sorted(event["starts_on"] for event in events))
        self.assertEqual(len({(event["audience"], event["starts_on"]) for event in events}), len(events))
        for event in events:
            with self.subTest(audience=event["audience"]):
                self.assertEqual(set(event), {"audience", "kind", "starts_on", "ends_on", "sources"})
                self.assertIn(event["kind"], KINDS)
                self.assertEqual(event["sources"], [OFFICIAL_SOURCE])
                self.assertLessEqual(event["starts_on"], event["ends_on"])
                # 앞 학기 방학이 시작한 날부터 이 학기 방학이 시작하는 날까지 시작하는 일정만 담는다.
                self.assertTrue("2026-12-22" <= event["starts_on"] <= "2027-06-21", event["starts_on"])

    def test_registration_days_are_weekdays_and_keep_their_grades(self):
        events = call_app(app, "GET", f"{CALENDAR}/2027/1").json()["events"]

        names = [event["audience"] for event in REGISTRATION_EVENTS]
        self.assertEqual([event for event in events if event["audience"] in names], REGISTRATION_EVENTS)
        # 학년이나 대상을 정해 둔 수강신청은 이 네 건뿐이다. 이름이 「… 수강신청」으로 끝나거나 그 뒤에 괄호 설명만 붙는다.
        self.assertEqual([event["audience"] for event in events if "학년 수강신청" in event["audience"] or "편입생 수강신청" in event["audience"]], names)
        for event in REGISTRATION_EVENTS:
            with self.subTest(audience=event["audience"]):
                starts_on = date.fromisoformat(event["starts_on"])
                ends_on = date.fromisoformat(event["ends_on"])
                for ordinal in range(starts_on.toordinal(), ends_on.toordinal() + 1):
                    self.assertLess(date.fromordinal(ordinal).weekday(), 5)
        grades = {event.audience: registration_grades(event) for event in ACADEMIC_CALENDAR[(2027, 1)] if registration_grades(event)}
        self.assertEqual(grades, {"1·4학년 수강신청": ("1", "4"), "2·3학년 수강신청": ("2", "3")})

    def test_same_day_events_keep_the_written_order(self):
        # 같은 날 시작하는 일정은 코드에 적은 순서로 온다. 달력은 짧은 일정끼리, 긴 일정끼리 이 순서대로 막대 줄을 주므로, 학생이 직접 하는 신청이 앞이다.
        names = [event["audience"] for event in call_app(app, "GET", f"{CALENDAR}/2027/1").json()["events"] if event["starts_on"] == "2027-01-20"]

        self.assertEqual(names, ["수강꾸러미 수강신청", "전공배정·전과·복수전공·부전공 확정"])

    def test_the_kind_follows_the_words_in_the_name(self):
        # 갈래를 적지 않은 일정은 회색(neutral)으로 그려진다. 새 줄을 더할 때 갈래를 빠뜨리면 여기서 걸린다.
        # 「공휴일 지정 보강 기간」은 쉬는 날이 아니라 수업을 채우는 날이라 neutral이 맞다(「방학」「기념일」이 없다).
        words = (("수강신청", "enroll"), ("시험", "exam"), ("등록금", "register"), ("방학", "holiday"), ("기념일", "holiday"))
        for event in ACADEMIC_CALENDAR[(2027, 1)]:
            with self.subTest(audience=event.audience):
                expected = next((kind for word, kind in words if word in event.audience), "neutral")
                self.assertEqual(event.kind, expected)

    def test_often_asked_events_are_there_with_their_kind(self):
        events = {event["audience"]: event for event in call_app(app, "GET", f"{CALENDAR}/2027/1").json()["events"]}

        for audience, starts_on, ends_on, kind in OFTEN_ASKED:
            with self.subTest(audience=audience):
                self.assertIn(audience, events)
                event = events[audience]
                self.assertEqual((event["starts_on"], event["ends_on"], event["kind"]), (starts_on, ends_on, kind))

    def test_the_kind_stays_the_same_in_every_language(self):
        korean = get_academic_calendar_events(2027, 1)

        for lang in ("en", "zh", "hi"):
            with self.subTest(lang=lang):
                other = get_academic_calendar_events(2027, 1, lang)
                self.assertEqual(
                    [(event.kind, event.starts_on, event.ends_on) for event in other],
                    [(event.kind, event.starts_on, event.ends_on) for event in korean],
                )
                for before, after in zip(korean, other):
                    self.assertNotEqual(after.audience, before.audience, before.audience)
                # 이름이 언어마다 달라도 한 이름이 두 일정에 쓰이지 않는다(옮긴 글이 겹치면 화면에서 가를 수 없다).
                self.assertEqual(len({(event.audience, event.starts_on) for event in other}), len(other))

    def test_returns_empty_events_for_other_year_or_term(self):
        for year_and_term in ("2027/2", "2026/1"):
            with self.subTest(year_and_term=year_and_term):
                response = call_app(app, "GET", f"{CALENDAR}/{year_and_term}")
                self.assertEqual(response.status, 200)
                self.assertEqual(response.json(), {"events": []})

    def test_rejects_invalid_year_or_term_with_fixed_message(self):
        for year_and_term in ("abcd/1", "20270/1", "2027/0", "2027/3", "2027/01"):
            with self.subTest(year_and_term=year_and_term):
                response = call_app(app, "GET", f"{CALENDAR}/{year_and_term}")
                self.assertEqual(response.status, 400)
                self.assertEqual(response.json(), {"detail": VALIDATION_ERROR_MESSAGE})

    def test_rejects_post(self):
        response = call_app(app, "POST", f"{CALENDAR}/2027/1", json_body={"events": []})
        self.assertEqual(response.status, 405)

    def test_sorts_fictional_events_and_preserves_their_sources(self):
        early = {
            "audience": "가상 우주항법과 1학년",
            "starts_on": "2099-03-02",
            "ends_on": "2099-03-03",
            "sources": [
                {
                    "title": "가상 달 기지 학사일정",
                    "url": "https://example.invalid/lunar-campus/calendar?year=2099&term=1",
                    "checked_on": "2099-02-01",
                }
            ],
        }
        late = {
            "audience": "가상 우주항법과 2학년",
            "kind": "exam",
            "starts_on": "2099-03-04",
            "ends_on": "2099-03-04",
            "sources": [
                {
                    "title": "가상 달 기지 추가 일정",
                    "url": "https://example.invalid/lunar-campus/notice/2",
                    "checked_on": "2099-02-02",
                }
            ],
        }
        events = (AcademicCalendarEvent(**late), AcademicCalendarEvent(**early))
        # 갈래를 적지 않은 일정은 neutral로 나간다. 적은 갈래는 그대로 나간다.
        early["kind"] = "neutral"
        late["kind"] = "exam"

        with patch.dict(ACADEMIC_CALENDAR, {(2099, 1): events}):
            response = call_app(app, "GET", f"{CALENDAR}/2099/1")

        self.assertEqual(response.status, 200)
        self.assertEqual(response.json(), {"events": [early, late]})

    def test_event_model_rejects_an_unknown_kind(self):
        with self.assertRaises(ValidationError):
            AcademicCalendarEvent(
                audience="가상 우주항법과 1학년",
                kind="festival",
                starts_on=date(2099, 3, 4),
                ends_on=date(2099, 3, 4),
                sources=[
                    {
                        "title": "가상 달 기지 학사일정",
                        "url": "https://example.invalid/lunar-campus/calendar",
                        "checked_on": date(2099, 2, 1),
                    }
                ],
            )

    def test_event_model_rejects_end_before_start(self):
        with self.assertRaises(ValidationError):
            AcademicCalendarEvent(
                audience="가상 우주항법과 1학년",
                starts_on=date(2099, 3, 4),
                ends_on=date(2099, 3, 3),
                sources=[
                    {
                        "title": "가상 달 기지 학사일정",
                        "url": "https://example.invalid/lunar-campus/calendar",
                        "checked_on": date(2099, 2, 1),
                    }
                ],
            )

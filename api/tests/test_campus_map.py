"""캠퍼스 지도 주소(GET /api/v1/campus-map)가 장소를 건물에 정직하게 붙이는지 확인하는 테스트.

지도의 건물 말풍선에는 캠퍼스 안내의 장소 가운데 "그 건물에 있다"고 자료가 직접 적은 것만 들어간다.
여기서는 다섯 가지를 본다.

- 건물은 이름이 지도 건물 이름과 글자까지 같을 때만, 시설은 위치가 지도 건물 이름으로 시작할 때만 붙는다.
  이름이 다른데 같은 건물임을 따로 확인한 장소(본관)는 코드에 적어 둔 건물에 붙는다.
- 붙이지 못한 장소는 짐작해서 올리지 않고 `unpinned`로 나간다.
- 출처(제목·링크·확인일)가 응답에 그대로 남고, 출처 없는 장소는 응답으로 나가지 않는다.
- 코드에 적어 둔 지도 건물 이름 목록이 지도 자료 파일과 같다.
- 지도 자료 파일이 출처(OpenStreetMap, SRTM)를 밝히고, 화면이 그릴 수 있는 모양이다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_campus_map.py -v

"가상"이 붙은 장소·건물·주소는 모두 지어낸 것이다. example.invalid는 실제 사이트에 연결되지 않도록
예약해 둔 인터넷 주소 이름(도메인)이다.
"""

import json
import pathlib
import sys
import unittest

# import 경로를 잡는다. 저장소 루트에서 실행해도 아래 import들이 되게 한다.
TESTS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent), str(TESTS_DIR)]

from pydantic import ValidationError

from asgi_harness import call_app
from app.main import app
from app.schemas.campus_guide import CampusPlace
from app.schemas.campus_map import CampusMapPin, CampusMapResponse
from app.services.campus_guide import CAMPUS_PLACES, get_campus_places
from app.services.campus_map import (
    CONFIRMED_SAME_BUILDING,
    MAP_BUILDING_NAMES,
    building_for,
    get_map_building_names,
    pin_places,
)


CAMPUS_MAP = "/api/v1/campus-map"
MAP_FILE = TESTS_DIR.parent / "app" / "chat_web" / "assets" / "campus-map-data.json"
OPTIONAL_FIELDS = ("map_number", "hours", "audience", "cost", "directions", "valid_period")

FICTIONAL_SOURCE = {
    "title": "가상 달 기지 캠퍼스 안내",
    "url": "https://example.invalid/moon-base/campus-map?building=7&mode=view",
    "checked_on": "2099-01-01",
}
FICTIONAL_BUILDINGS = frozenset({"가상 분화구관", "가상 분화구관 2동", "가상 온실"})


def fictional(place_id: str, name: str, category: str, location: str, **extra) -> dict:
    return {
        "id": place_id,
        "name": name,
        "category": category,
        "purpose": f"{name} 가상 용도",
        "location": location,
        "sources": [FICTIONAL_SOURCE],
        **extra,
    }


def with_nulls(place: dict) -> dict:
    """응답에서 기대하는 모양. 주지 않은 선택값은 `None`(JSON의 null)이다."""

    return {**dict.fromkeys(OPTIONAL_FIELDS), **place}


class CampusMapTestCase(unittest.TestCase):
    """장소 목록과 지도 건물 이름을 가상 값으로 바꿔 끼우는 공통 준비."""

    def use(self, places: list, buildings=FICTIONAL_BUILDINGS) -> None:
        async def provide_places() -> list:
            return places

        async def provide_buildings() -> frozenset:
            return frozenset(buildings)

        app.dependency_overrides[get_campus_places] = provide_places
        app.dependency_overrides[get_map_building_names] = provide_buildings
        self.addCleanup(app.dependency_overrides.pop, get_campus_places, None)
        self.addCleanup(app.dependency_overrides.pop, get_map_building_names, None)


class CampusMapPinningTest(CampusMapTestCase):
    def test_places_are_grouped_under_the_building_the_data_names(self):
        """건물은 이름으로, 시설은 위치의 첫머리로 붙는다. 순서와 출처는 받은 그대로다."""

        hall = fictional("crater-hall", "가상 분화구관", "building", "가상 달 기지 북쪽 구역", map_number="7")
        desk = fictional("oxygen-desk", "가상 산소 충전소", "facility", "가상 분화구관 1층", hours="가상 평일 09:00~18:00")
        annex = fictional("annex-lab", "가상 중력 실험실", "facility", "가상 분화구관 2동 지하")
        greenhouse = fictional("greenhouse-cafe", "가상 온실 찻집", "facility", "가상 온실")
        self.use([hall, desk, annex, greenhouse])

        resp = call_app(app, "GET", CAMPUS_MAP)

        self.assertEqual(resp.status, 200)
        self.assertTrue(resp.headers.get("content-type", "").startswith("application/json"))
        body = resp.json()
        self.assertEqual(set(body), {"pins", "unpinned"})
        self.assertEqual(body["unpinned"], [])
        self.assertEqual(
            body["pins"],
            [
                {"building": "가상 분화구관", "places": [with_nulls(hall), with_nulls(desk)]},
                # "가상 분화구관 2동 지하"는 더 긴 이름인 2동에 붙는다. 앞머리가 같은 본동에 붙지 않는다.
                {"building": "가상 분화구관 2동", "places": [with_nulls(annex)]},
                {"building": "가상 온실", "places": [with_nulls(greenhouse)]},
            ],
        )
        self.assertEqual(body["pins"][0]["places"][1]["sources"], [FICTIONAL_SOURCE])

    def test_places_the_data_does_not_place_stay_off_the_map(self):
        """자료가 건물을 적지 않은 장소는 짐작해서 붙이지 않는다."""

        cases = [
            # 지도에 없는 이름의 건물
            fictional("lost-hall", "가상 분화구관(본부)", "building", "가상 분화구관 옆"),
            # 건물 이름이 위치의 첫머리가 아니다
            fictional("far-desk", "가상 안내소", "facility", "정문에서 가상 분화구관 방향"),
            # 이름이 붙어 이어진다("가상 온실동"은 "가상 온실"이 아니다)
            fictional("glued", "가상 묘목장", "facility", "가상 온실동 1층"),
            # 이름에 건물 이름이 들어 있어도 위치가 말하지 않으면 붙이지 않는다
            fictional("named-only", "가상 온실 관리실", "facility", "가상 달 기지 남쪽 구역"),
            # 건물은 위치가 아니라 이름으로만 붙는다
            fictional("other-building", "가상 격납고", "building", "가상 온실"),
        ]
        self.use(cases)

        body = call_app(app, "GET", CAMPUS_MAP).json()

        self.assertEqual(body["pins"], [])
        self.assertEqual([place["id"] for place in body["unpinned"]], [place["id"] for place in cases])
        for place in cases:
            with self.subTest(place=place["id"]):
                self.assertIsNone(building_for(CampusPlace.model_validate(place), FICTIONAL_BUILDINGS))

    def test_no_places_or_no_buildings_gives_empty_pins(self):
        self.use([])
        self.assertEqual(call_app(app, "GET", CAMPUS_MAP).json(), {"pins": [], "unpinned": []})

        hall = fictional("crater-hall", "가상 분화구관", "building", "가상 달 기지 북쪽 구역")
        self.use([hall], buildings=())
        self.assertEqual(call_app(app, "GET", CAMPUS_MAP).json(), {"pins": [], "unpinned": [with_nulls(hall)]})

    def test_place_without_source_is_not_served(self):
        """출처가 빠진 장소가 섞이면 응답 전체가 오류가 된다. 근거 없는 말풍선이 나가지 않는다."""

        broken = fictional("no-source", "가상 분화구관", "building", "가상 달 기지 북쪽 구역")
        broken["sources"] = []
        self.use([broken])

        with self.assertRaises(ValidationError):
            call_app(app, "GET", CAMPUS_MAP)

    def test_unknown_field_is_rejected(self):
        """정해 두지 않은 필드(예: 지어낸 공지 문구)를 얹어 내보낼 수 없다."""

        extra = fictional("extra", "가상 분화구관", "building", "가상 달 기지 북쪽 구역", notice="가상 공지")
        self.use([extra])
        with self.assertRaises(ValidationError):
            call_app(app, "GET", CAMPUS_MAP)

        place = CampusPlace.model_validate(fictional("ok", "가상 분화구관", "building", "가상 구역"))
        with self.assertRaises(ValidationError):
            CampusMapPin(building="가상 분화구관", places=[])
        with self.assertRaises(ValidationError):
            CampusMapPin(building="  ", places=[place])
        with self.assertRaises(ValidationError):
            CampusMapPin(building="가상 분화구관", places=[place], notice="가상 공지")
        with self.assertRaises(ValidationError):
            CampusMapResponse(pins=[], unpinned=[], notices=[])

    def test_only_get_is_allowed(self):
        self.use([])
        for method in ("POST", "PUT", "DELETE"):
            with self.subTest(method=method):
                self.assertEqual(call_app(app, method, CAMPUS_MAP).status, 405)

    def test_confirmed_place_is_pinned_only_when_the_map_has_that_building(self):
        """따로 확인한 장소도 지도에 그 건물이 있을 때만 붙는다. 표에 없는 id는 이름 규칙을 따른다."""

        main = CampusPlace.model_validate(fictional("main-hall", "가상 본부(강당)", "building", "가상 구역"))
        other = CampusPlace.model_validate(fictional("other-hall", "가상 본부(강당)", "building", "가상 구역"))

        self.assertEqual(building_for(main, {"본관", "가상 온실"}), "본관")
        self.assertIsNone(building_for(main, {"가상 온실"}))
        self.assertIsNone(building_for(other, {"본관", "가상 온실"}))

    def test_pin_places_keeps_input_order(self):
        places = [
            CampusPlace.model_validate(fictional("b", "가상 찻집", "facility", "가상 온실 2층")),
            CampusPlace.model_validate(fictional("a", "가상 분화구관", "building", "가상 구역")),
            CampusPlace.model_validate(fictional("c", "가상 매점", "facility", "가상 온실 1층")),
        ]

        pins, unpinned = pin_places(places, FICTIONAL_BUILDINGS)

        self.assertEqual(unpinned, [])
        self.assertEqual([(pin.building, [place.id for place in pin.places]) for pin in pins],
                         [("가상 온실", ["b", "c"]), ("가상 분화구관", ["a"])])


class CampusMapRealDataTest(unittest.TestCase):
    """저장소의 실제 장소 목록과 지도 자료 파일."""

    @classmethod
    def setUpClass(cls):
        cls.map_data = json.loads(MAP_FILE.read_text(encoding="utf-8"))

    def test_building_names_in_code_match_the_map_file(self):
        """말풍선을 붙이는 이름 목록은 지도 파일에서 이름이 하나뿐인 건물 이름과 같다."""

        names = [building["name"] for building in self.map_data["buildings"] if building["name"]]
        unique = {name for name in names if names.count(name) == 1}

        self.assertEqual(set(MAP_BUILDING_NAMES), unique)
        # 같은 이름이 둘인 윤곽은 어느 쪽인지 정할 수 없어 목록에 없다.
        self.assertEqual({name for name in names if names.count(name) > 1}, {"좌석"})
        self.assertNotIn("좌석", MAP_BUILDING_NAMES)

    def test_real_places_pin_only_where_the_data_names_the_building(self):
        resp = call_app(app, "GET", CAMPUS_MAP)

        self.assertEqual(resp.status, 200)
        body = resp.json()
        self.assertEqual(
            [(pin["building"], [place["id"] for place in pin["places"]]) for pin in body["pins"]],
            [
                ("테크노관", ["techno-hall"]),
                ("디지털관", ["digital-hall"]),
                ("글로벌관", ["global-hall"]),
                ("학생회관", ["student-union", "student-cafeteria", "medical-support-room"]),
                ("본관", ["main-hall"]),
                ("산학협력관", ["industry-academic-hall"]),
                ("에디슨관", ["edison-hall"]),
                ("벤처창업관", ["venture-hall"]),
                ("공동실험실습관", ["engineering-education-center"]),
                ("도서관", ["print-copy", "tumbler-washer"]),
            ],
        )
        # 본관은 캠퍼스 안내의 이름("본관(대학본부 및 강당)")이 지도 이름("본관")과 달라 이름으로는
        # 붙지 않는다. 같은 건물임을 따로 확인해 적어 둔 표(`CONFIRMED_SAME_BUILDING`)로 붙는다.
        self.assertEqual(body["unpinned"], [])
        self.assertEqual(CONFIRMED_SAME_BUILDING, {"main-hall": "본관"})
        # 어떤 장소도 빠지거나 두 번 나가지 않는다.
        served = [place["id"] for pin in body["pins"] for place in pin["places"]]
        self.assertCountEqual(served, [place.id for place in CAMPUS_PLACES])
        for pin in body["pins"]:
            self.assertIn(pin["building"], MAP_BUILDING_NAMES)
            for place in pin["places"]:
                with self.subTest(place=place["id"]):
                    # 말풍선 하나하나에 출처(제목·https 주소·확인일)가 있다.
                    self.assertTrue(place["sources"])
                    for source in place["sources"]:
                        self.assertTrue(source["title"].strip())
                        self.assertTrue(source["url"].startswith("https://"))
                        self.assertRegex(source["checked_on"], r"^\d{4}-\d{2}-\d{2}$")
                    # 따로 확인한 장소는 표에 적힌 건물이고, 나머지 건물은 이름이, 시설은 위치의 첫머리가 그 건물이다.
                    if place["id"] in CONFIRMED_SAME_BUILDING:
                        self.assertEqual(CONFIRMED_SAME_BUILDING[place["id"]], pin["building"])
                    elif place["category"] == "building":
                        self.assertEqual(place["name"], pin["building"])
                    else:
                        self.assertTrue(place["location"] == pin["building"]
                                        or place["location"].startswith(pin["building"] + " "))

    def test_map_file_credits_its_sources_and_has_the_shape_the_page_draws(self):
        data = self.map_data

        self.assertIn("© OpenStreetMap contributors (ODbL)", data["attribution"])
        self.assertIn("SRTM 30 m", data["attribution"])
        elev = data["elev"]
        self.assertEqual(len(elev["z"]), elev["nx"] * elev["ny"])
        self.assertGreater(elev["nx"], 1)
        self.assertGreater(elev["ny"], 1)
        self.assertGreaterEqual(len(data["boundary"]), 3)
        for key in ("buildings", "greens", "water"):
            for item in data[key]:
                self.assertGreaterEqual(len(item["ring"]), 3, key)
        for road in data["roads"]:
            self.assertGreaterEqual(len(road["pts"]), 2)
        for building in data["buildings"]:
            self.assertGreater(building["h"], 0)
            self.assertIn(building["kind"], {"study", "dorm", "etc"})
        # 지도 자료는 장소 안내나 공지 문구를 담지 않는다. 그것은 /api/v1/campus-map이 준다.
        # names는 건물 이름의 영어·중국어 표다(#116). 화면과 서버가 함께 쓰는 하나뿐인 표이고, 검사는 test_building_names.py에 있다.
        self.assertEqual(set(data), {"attribution", "names", "origin", "elev", "boundary", "buildings", "roads", "greens", "water"})
        self.assertEqual({key for building in data["buildings"] for key in building},
                         {"id", "name", "kind", "small", "h", "roof", "ring"})


if __name__ == "__main__":
    unittest.main()

"""캠퍼스 안내의 장소를 지도 자료의 건물에 붙인다.

지도 자료(`chat_web/assets/campus-map-data.json`)의 건물 윤곽과 이름은 OpenStreetMap에서 왔다.
장소를 건물에 붙이는 규칙은 둘뿐이고, 둘 다 자료에 적힌 글자를 그대로 비교한다. 부서 이름이나
행사 제목으로 건물을 짐작하지 않는다.

1. 건물(`category == "building"`)은 `name`이 지도 건물 이름과 글자까지 같을 때만 붙인다.
2. 건물 안 시설(`category == "facility"`)은 `location`이 지도 건물 이름으로 시작할 때만 붙인다.
   이름 바로 뒤는 끝이거나 공백이어야 한다. 캠퍼스 안내 목록이 시설의 `location`을
   "건물 이름 + 호실"로 적기 때문이다(예: "학생회관 103호").

3. 캠퍼스 안내의 이름과 지도 건물 이름이 글자는 다르지만 같은 건물임을 따로 확인한 장소는
   `CONFIRMED_SAME_BUILDING`에 적은 건물에 붙인다. 지금은 본관 하나다(확인 근거는 그 상수 위에 있다).

어느 쪽에도 맞지 않는 장소는 지도에 올리지 않고 `unpinned`로 돌려준다. 이름 없는 윤곽 가운데
하나로 짐작해 붙이지 않는다.

비교과 프로그램 공지(`biskit_recommendations`)와 학사일정(`academic_calendar`)에는 장소나 건물이
적혀 있지 않다. 그래서 이 모듈은 두 자료를 읽지 않는다. 학교 공지 게시판의 공지를 건물에 붙이는
일은 `campus_notices.py`가 따로 한다.
"""

from collections.abc import Collection, Iterable

from app.schemas.campus_guide import CampusPlace
from app.schemas.campus_map import CampusMapPin


# 지도 자료에서 이름이 하나뿐인 건물들. 같은 이름이 둘 있는 "좌석"(운동장 관람석)은 어느 쪽인지
# 정할 수 없어 뺐다. 요청 중에 파일을 읽지 않으려고 상수로 두고, 지도 파일과 같은지는
# 테스트(tests/test_campus_map.py)가 비교한다. 지도 파일을 다시 만들면 이 목록도 함께 고친다.
MAP_BUILDING_NAMES: frozenset[str] = frozenset({
    "Kit 라운지", "경비실", "골프장", "공동실험실습관", "국제교육관", "글로벌관", "도서관", "두레관",
    "디지털관", "벤처창업관", "본관", "사열대", "산학협력관", "생활관", "쓰레기집하장", "야외음악당",
    "에디슨관", "오름관 1동", "오름관 2동", "오름관 3동", "정문", "청운대", "체육관", "테크노관",
    "푸름관 1동", "푸름관 2동", "푸름관 3동", "푸름관 4동", "풍동실험장", "학군단", "학생회관",
})

# 지도 자료의 "생활관"은 OpenStreetMap이 "관리동"이라고 적은 윤곽(way 493900645)이다. 학교 캠퍼스 맵은 같은 건물을
# "생활관(관리동)"이라고 적는다. 학생이 찾는 이름이 생활관이라 지도에는 "생활관"으로 적는다(저장소 소유자 결정,
# 2026-12-27). 자세한 자리는 부서 위치에 "생활관(관리동)"으로 남긴다.
#
# 지도 자료의 "본관"은 OpenStreetMap의 윤곽 way 472086566이다. 이 윤곽에는 `name`이 없고
# `name:ko`가 "금오공과대학교 본관"이라, 지도 자료를 만들 때 이름 없이 들어왔다. 2026-12-08에
# 두 가지로 확인하고 지도 자료에 "본관"이라고 적었다.
#   - OpenStreetMap: way 472086566의 `name:ko` = "금오공과대학교 본관"
#   - 학교 공식 캠퍼스 맵(https://www.kumoh.ac.kr/ko/campusMap.do): "본관·강당"의 좌표
#     (36.144462, 128.39284)가 이 윤곽에서 5 m 떨어져 있고, 그다음으로 가까운 윤곽은 73 m 밖이다.
#     같은 좌표 자료에서 지도와 이름이 같은 건물 스무 곳 가운데 열아홉 곳은 그 이름의 윤곽 안이거나
#     11 m 안에 떨어진다(학생회관만 32 m).
# 캠퍼스 안내는 같은 건물을 "본관(대학본부 및 강당)"이라고 적어 이름으로는 붙지 않으므로,
# 장소 id로 건물을 적어 둔다. 여기에는 이렇게 따로 확인한 장소만 넣는다.
CONFIRMED_SAME_BUILDING: dict[str, str] = {
    "main-hall": "본관",
}


def building_for(place: CampusPlace, building_names: Collection[str]) -> str | None:
    """장소 하나가 붙을 지도 건물 이름을 돌려준다. 붙일 수 없으면 `None`이다."""

    confirmed = CONFIRMED_SAME_BUILDING.get(place.id)
    if confirmed is not None and confirmed in building_names:
        return confirmed

    if place.category == "building":
        return place.name if place.name in building_names else None

    # 긴 이름부터 본다. "가상관 2동"이 "가상관"보다 먼저 맞아야 한다.
    for name in sorted(building_names, key=lambda each: (-len(each), each)):
        if place.location == name or place.location.startswith(f"{name} "):
            return name

    return None


def pin_places(
    places: Iterable[CampusPlace], building_names: Collection[str]
) -> tuple[list[CampusMapPin], list[CampusPlace]]:
    """장소 목록을 건물별 묶음과 붙이지 못한 장소로 나눈다. 순서는 받은 목록의 순서를 따른다."""

    grouped: dict[str, list[CampusPlace]] = {}
    unpinned: list[CampusPlace] = []
    for place in places:
        building = building_for(place, building_names)
        if building is None:
            unpinned.append(place)
        else:
            grouped.setdefault(building, []).append(place)

    pins = [CampusMapPin(building=building, places=found) for building, found in grouped.items()]
    return pins, unpinned


async def get_map_building_names() -> frozenset[str]:
    """지도 건물 이름을 건네는 공급 함수. 테스트는 이 자리에 가상 건물 이름을 끼워 넣는다.

    대기 없이 끝나야 하므로 `async def`이고, 안에서 파일이나 네트워크를 기다리지 않는다.
    """

    return MAP_BUILDING_NAMES

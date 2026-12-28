"""캠퍼스 건물 이름의 영어·중국어·힌디어(#116 화면 언어 설정).

이름 표는 지도 자료 파일(`chat_web/assets/campus-map-data.json`)의 "names" 하나뿐이다. 화면(campus-map.js)은 지도 자료를
받을 때 같은 표를 읽어 건물 말풍선·이름표·건물 안내 제목에 쓰고, 서버는 이 모듈을 불러올 때 한 번 읽어 장소 안내와
공지 부서 위치에 쓴다. 요청 중에는 파일을 읽지 않는다(tests/asgi_harness.py는 요청 중의 대기를 막는다).

영어 이름 가운데 학교 영문 캠퍼스 맵에 있는 것은 그 이름 그대로이고, 나머지 영어와 중국어·힌디어 전부는 팀이 옮긴 것이다.
어느 이름이 어디서 왔는지는 api/docs/OFFICIAL_SOURCES.md의 「캠퍼스 건물 이름의 영어·중국어·힌디어」 목록에 있다.
"""

import json
import re
from pathlib import Path

from app.services.localize import Lang, pick


MAP_DATA_FILE = Path(__file__).resolve().parents[1] / "chat_web" / "assets" / "campus-map-data.json"


def _read_names(path: Path = MAP_DATA_FILE) -> dict[str, tuple[str, str, str]]:
    names = json.loads(path.read_text(encoding="utf-8"))["names"]
    return {ko: (entry["en"], entry["zh"], entry["hi"]) for ko, entry in names.items()}


# 한국어 건물 이름 → (영어, 중국어, 힌디어).
BUILDING_NAMES: dict[str, tuple[str, str, str]] = _read_names()

# "학생회관 202호", "학생회관 B104", "학생회관 202-8호"처럼 건물 이름 뒤에 호실이 오는 자리.
_ROOM = re.compile(r"(?P<building>.+?) (?P<room>B?\d+(?:-\d+)?)호?")
# "도서관 4층", "생활관(관리동) 1층"처럼 건물 이름 뒤에 층이 오는 자리.
_FLOOR = re.compile(r"(?P<building>.+?) (?P<floor>\d+)층")
# "생활관(관리동)"처럼 건물 이름 뒤 괄호에 그 안의 건물이 오는 자리.
_PART = re.compile(r"(?P<outer>[^()]+)\((?P<inner>[^()]+)\)")


def building_name(name: str, lang: Lang) -> str:
    """건물 이름을 화면 언어로. 표에 없는 이름과 한국어 요청은 그대로 돌려준다."""

    if name not in BUILDING_NAMES:
        return name
    return pick(lang, name, *BUILDING_NAMES[name])


def place_in_building(text: str, lang: Lang) -> str:
    """건물 이름만 있거나 건물 이름 + 호실·층으로 된 자리를 옮긴다. 다른 꼴은 그대로 돌려준다."""

    if lang == "ko":
        return text
    if text in BUILDING_NAMES:
        return building_name(text, lang)
    room = _ROOM.fullmatch(text)
    if room and room["building"] in BUILDING_NAMES:
        name = building_name(room["building"], lang)
        return pick(lang, text, f"{name}, Room {room['room']}", f"{name} {room['room']}室", f"{name}, कमरा {room['room']}")
    floor = _FLOOR.fullmatch(text)
    if floor and (name := place_in_building(floor["building"], lang)) != floor["building"]:
        chinese = f"{name} {floor['floor']}层".replace("） ", "）")
        return pick(lang, text, f"{name}, Floor {floor['floor']}", chinese, f"{name}, मंज़िल {floor['floor']}")
    part = _PART.fullmatch(text)
    if part and part["outer"] in BUILDING_NAMES and part["inner"] in BUILDING_NAMES:
        outer, inner = building_name(part["outer"], lang), building_name(part["inner"], lang)
        return pick(lang, text, f"{outer} ({inner})", f"{outer}（{inner}）")
    return text

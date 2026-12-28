"""캠퍼스 가이드가 돌려줄 장소 목록과, 그 목록을 건네는 공급 함수.

목록은 요청 중에 파일을 읽지 않고 코드에 상수로 둔다. 테스트 도구(tests/asgi_harness.py)는
앱이 요청 처리 중 한 번이라도 대기하면 실패하는데, 파일 읽기는 대기를 만든다.

목록에 넣는 기준:
- 사람이 공식 페이지 본문과 직접 대조한 사실만 `CAMPUS_PLACES`에 넣는다. 대조한 날짜를
  출처의 `checked_on`에 적는다.
- 시간·대상·비용·찾아가는 길은 페이지에 적혀 있을 때만 채우고, 아니면 비워 둔다.
- 사진·지도·영상 파일과 학교 원문 파일은 넣지 않는다. 공식 페이지 주소만 기록한다.

항목은 `CampusPlace`로 바로 만든다. 출처가 빠졌거나 필드 이름이 틀린 항목이 있으면
이 모듈을 불러오는 시점에 오류가 나서, 잘못된 목록으로는 서버가 뜨지 않는다.
"""

from datetime import date

from app.schemas.campus_guide import CampusPlace, GuideSource
from app.services.building_names import building_name, place_in_building
from app.services.localize import Lang, Phrasebook


# ---------------------------------------------------------------------------
# 출처
# ---------------------------------------------------------------------------

# 데이터 출처 메모: 아래 장소의 사실은 프로젝트 담당자가 2026-11-12에 각 공식 페이지
# 본문을 읽고 대조해 전달한 결과를 그대로 옮긴 것이다. 이 코드를 작성한 도구는 학교
# 사이트를 직접 열지 못했으므로, 전달받지 않은 내용은 하나도 더하지 않았다.
# 항목을 다시 대조하면 그 항목의 출처만 새 날짜로 바꾼다.
CHECKED_ON = date(2026, 11, 12)


def _source(title: str, url: str, checked_on: date = CHECKED_ON) -> GuideSource:
    """출처 하나를 만든다. 확인일을 따로 주지 않으면 `CHECKED_ON`이다.

    `title`은 그 페이지를 가리키는 짧은 이름이다. 페이지 제목을 글자 그대로 옮긴 것은 아니다.
    """

    return GuideSource(title=title, url=url, checked_on=checked_on)


CAMPUS_MAP = _source("캠퍼스 맵", "https://www.kumoh.ac.kr/ko/campusMap.do")
CAMPUS_MAP_2026 = _source(
    "2026 캠퍼스 조감도",
    "https://www.kumoh.ac.kr/iplec/sub060201.do?articleNo=546739&attachNo=159714&mode=download",
)
CAMPUS_TEL = _source("교내 전화번호·학사지원실", "https://www.kumoh.ac.kr/ko/campusTel02.do")
MAIN_HALL_OFFICES = _source("본관 부서 안내", "https://www.kumoh.ac.kr/ko/sub02_03_03_01.do")
MEETING_ROOMS = _source("산학협력관 대회의실 안내", "https://www.kumoh.ac.kr/ko/sub04_03_10_01.do")
STUDENT_UNION_OFFICES = _source("학생회관 부서 안내", "https://www.kumoh.ac.kr/ko/sub01_03_02_01.do")
MEDICAL_SUPPORT = _source("의료지원실 안내", "https://www.kumoh.ac.kr/ko/sub04_02_02_01.do")
CAFETERIA = _source("학생식당 안내", "https://tec.kumoh.ac.kr/ko/sub04_03_05_01.do")
CAFETERIA_HOURS = _source("생활협동조합 식당 운영시간", "https://kitcoop.kumoh.ac.kr/kitcoop/sub0210.do")
PRINT_COPY = _source("인쇄·복사 안내", "https://www.kumoh.ac.kr/ko/sub04_03_05_04.do")
TUMBLER_WASHER = _source(
    "텀블러 세척기 공지",
    "https://www.kumoh.ac.kr/ko/sub06_01_01_03.do?articleNo=580781&mode=view",
)

# 에디슨관은 2026-12-27에 두 페이지를 열어 대조했다. 그날 확인한 것은 에디슨관 내용뿐이라, 같은 주소를 쓰는
# 다른 장소의 확인일은 그대로 두고 에디슨관 출처만 새 날짜로 따로 만든다.
#   - 캠퍼스 맵: "에디슨관"이 있고, 그 좌표(36.14909, 128.39432)가 지도 자료의 에디슨관 윤곽 안에 든다.
#   - 교내 전화번호: "에디슨관학사지원실" 줄에 자율전공학부와 첨단산업융합학부가 적혀 있다.
EDISON_CHECKED_ON = date(2026, 12, 27)
CAMPUS_MAP_EDISON = _source(CAMPUS_MAP.title, CAMPUS_MAP.url, EDISON_CHECKED_ON)
CAMPUS_TEL_EDISON = _source(CAMPUS_TEL.title, CAMPUS_TEL.url, EDISON_CHECKED_ON)

# 벤처창업관과 공학교육혁신센터(저장소 소유자 요청, 2026-12-27)도 같은 날 두 페이지를 열어 대조했다.
#   - 캠퍼스 맵: "벤처창업관"에 창업진흥센터와 교수학습개발센터가 적혀 있다.
#   - 미래교육혁신본부 소개: "공학교육혁신센터 : 공동실험실습관 313호"와 그 센터가 하는 일이 적혀 있다.
#     "AX교수학습센터 : 공동실험실습관 201호, 벤처창업관 318호"도 적혀 있다. 교수학습개발센터의 지금 이름이고,
#     학사운영 규정도 2026-12-24 개정(제81차)에서 이 이름으로 바꿨다. 화면에는 지금 이름을 적는다.
EDUCATION_INNOVATION = _source(
    "미래교육혁신본부 소개", "https://www.kumoh.ac.kr/ko/sub01_03_06_01.do", EDISON_CHECKED_ON)

# 이슈에 주소가 적혀 있지만 본문 대조 결과가 아직 없는 공지성 자료. 응답에는 나가지 않는다.
# 대조한 뒤에 `CAMPUS_PLACES`로 옮기고, 기간이 정해진 공지는 `valid_period`를 적는다.
PENDING_OFFICIAL_PAGES: dict[str, str] = {
    "학생식당 공지": "https://www.kumoh.ac.kr/dorm/sub0401.do?articleNo=554382&mode=view",
    "셔틀": "https://www.kumoh.ac.kr/ko/sub04_02_07_01.do",
    "에듀롬": "https://www.kumoh.ac.kr/ko/sub06_01_01_03.do?articleNo=580770&mode=view",
}


# ---------------------------------------------------------------------------
# 장소 목록
# ---------------------------------------------------------------------------

# 대조 결과에 없는 값은 적지 않았다. 운영 시간·이용 대상·비용·찾아가는 길은 모든 항목에서
# 비어 있다. 식당 운영 시간은 자주 바뀌므로 값을 옮기지 않고 운영시간 페이지를 출처로만 붙였다.
# 지도 번호는 건물에만 적고, 조감도에서 번호를 확인한 건물만 적는다(에디슨관과 벤처창업관은 확인하지 못해 비웠다).
# 건물 안 시설은 `location`에 건물 이름과 호실을 적는다.
CAMPUS_PLACES: tuple[CampusPlace, ...] = (
    # --- 건물 ---------------------------------------------------------------
    CampusPlace(
        id="techno-hall",
        name="테크노관",
        category="building",
        purpose="기계·신소재 학사지원실이 있는 건물",
        location="양호동 캠퍼스, 공식 캠퍼스 지도 1번",
        map_number="1",
        sources=[CAMPUS_MAP, CAMPUS_MAP_2026, CAMPUS_TEL],
    ),
    CampusPlace(
        id="digital-hall",
        name="디지털관",
        category="building",
        purpose="전자·컴퓨터 학사지원실이 있는 건물",
        location="양호동 캠퍼스, 공식 캠퍼스 지도 2번",
        map_number="2",
        sources=[CAMPUS_MAP, CAMPUS_MAP_2026, CAMPUS_TEL],
    ),
    CampusPlace(
        id="global-hall",
        name="글로벌관",
        category="building",
        purpose="건축·토목·환경 학사지원실과 교양학부가 있는 건물",
        location="양호동 캠퍼스, 공식 캠퍼스 지도 3번",
        map_number="3",
        sources=[CAMPUS_MAP, CAMPUS_MAP_2026, CAMPUS_TEL],
    ),
    CampusPlace(
        id="student-union",
        name="학생회관",
        category="building",
        purpose="학생복지팀(101호), 의료지원실(103호), 학생상담센터(202호)가 있는 건물",
        location="양호동 캠퍼스, 공식 캠퍼스 지도 5번",
        map_number="5",
        sources=[CAMPUS_MAP, CAMPUS_MAP_2026, STUDENT_UNION_OFFICES, MEDICAL_SUPPORT],
    ),
    CampusPlace(
        id="main-hall",
        name="본관(대학본부 및 강당)",
        category="building",
        purpose="대학본부와 강당. 학생지원팀(101호)과 학사관리팀(303호)이 있음",
        location="양호동 캠퍼스, 공식 캠퍼스 지도 6번",
        map_number="6",
        sources=[CAMPUS_MAP, CAMPUS_MAP_2026, MAIN_HALL_OFFICES],
    ),
    CampusPlace(
        id="industry-academic-hall",
        name="산학협력관",
        category="building",
        purpose="대회의실(104호)이 있는 건물",
        location="양호동 캠퍼스, 공식 캠퍼스 지도 29번",
        map_number="29",
        sources=[CAMPUS_MAP, CAMPUS_MAP_2026, MEETING_ROOMS],
    ),
    # 조감도에서 에디슨관의 번호를 확인하지 못했다. 번호를 짐작해 적지 않고 비워 둔다.
    CampusPlace(
        id="edison-hall",
        name="에디슨관",
        category="building",
        purpose="자율전공·첨단산업융합 학사지원실이 있는 건물",
        location="양호동 캠퍼스",
        sources=[CAMPUS_MAP_EDISON, CAMPUS_TEL_EDISON],
    ),
    CampusPlace(
        id="venture-hall",
        name="벤처창업관",
        category="building",
        purpose="창업진흥센터와 AX교수학습센터가 있는 건물",
        location="양호동 캠퍼스",
        sources=[CAMPUS_MAP_EDISON, EDUCATION_INNOVATION],
    ),
    # --- 건물 안 시설 ---------------------------------------------------------
    # 학생식당은 이슈가 "건물 7곳"으로 묶어 부르지만, 학교 복지시설 표(`CAFETERIA` 출처)에
    # 일품식당 B104, 정찬식당 B106, 분식당 B101이 학생회관으로 적혀 있다. 공식 지도에 자기
    # 번호가 없으므로 "facility"로 두고 지도 번호를 비운다.
    CampusPlace(
        id="student-cafeteria",
        name="학생식당",
        category="facility",
        purpose="일품식당, 정찬식당, 분식당으로 나뉜 학생 식당",
        location="학생회관 지하. 일품식당 B104, 정찬식당 B106, 분식당 B101",
        sources=[CAFETERIA, CAFETERIA_HOURS],
    ),
    CampusPlace(
        id="medical-support-room",
        name="의료지원실",
        category="facility",
        purpose="의료 지원",
        location="학생회관 103호",
        sources=[MEDICAL_SUPPORT, STUDENT_UNION_OFFICES],
    ),
    CampusPlace(
        id="engineering-education-center",
        name="공학교육혁신센터",
        category="facility",
        purpose="공학교육인증 프로그램 운영과 창의융합형공학인재양성지원사업",
        location="공동실험실습관 313호",
        sources=[EDUCATION_INNOVATION],
    ),
    CampusPlace(
        id="print-copy",
        name="인쇄·복사",
        category="facility",
        purpose="문서 인쇄와 복사. 휴대폰으로 파일을 올린 뒤 PIN 번호로 출력할 수 있음",
        location="도서관 1·2층 복사실",
        sources=[PRINT_COPY],
    ),
    # 공지성 자료의 대조 근거:
    #   - 대조한 페이지: 텀블러 세척기 공지(아래 `TUMBLER_WASHER` 출처의 주소)
    #   - 대조한 자료: 공지 본문에 실린 2026-10-28 생활협동조합 포스터.
    #   - 대조한 날: 2026-11-12. 독립 검토 에이전트가 포스터를 직접 읽고 결과를 전달했다.
    #   - 포스터에서 확인한 사실: 도서관 쿱카페와 분식당에 총 두 대가 설치됐다.
    #   - 비워 둔 것: 이용 시간·대상·비용. 포스터에 표기가 없었다. 적용 기간과 사용 방법도
    #     전달받은 결과에 없어 적지 않았다.
    CampusPlace(
        id="tumbler-washer",
        name="텀블러 세척기",
        category="facility",
        purpose="텀블러 세척",
        location="도서관 쿱카페와 분식당 (총 두 대)",
        sources=[TUMBLER_WASHER],
    ),
)


# ---------------------------------------------------------------------------
# 영어·중국어 (#116 화면 언어 설정)
# ---------------------------------------------------------------------------

# 장소 안내의 영어·중국어는 모두 팀이 옮긴 글이다(힌디어는 hindi.py). 건물 이름은 지도 자료의 이름 표(building_names.py)에서 가져오고,
# 여기에는 그 밖의 이름·설명·위치·출처 이름만 적는다. 한국어 원문이 열쇠이고, 표에 없는 글은 그대로 나간다.
def _b(name: str) -> tuple[str, str]:
    return building_name(name, "en"), building_name(name, "zh")


def _campus_spot(number: str) -> tuple[str, tuple[str, str]]:
    return (f"양호동 캠퍼스, 공식 캠퍼스 지도 {number}번",
            (f"Yangho-dong campus, no. {number} on the official campus map", f"Yangho-dong 校区，官方校园地图第{number}号"))


PLACE_WORDS = Phrasebook({
    # 출처 이름
    CAMPUS_MAP.title: ("Campus map", "校园地图"),
    CAMPUS_MAP_2026.title: ("2026 campus bird's-eye view", "2026 校园鸟瞰图"),
    CAMPUS_TEL.title: ("Campus phone numbers · academic support offices", "校内电话 · 学务支援室"),
    MAIN_HALL_OFFICES.title: (f"{_b('본관')[0]} departments", f"{_b('본관')[1]}部门指南"),
    MEETING_ROOMS.title: (f"{_b('산학협력관')[0]} main conference room", f"{_b('산학협력관')[1]}大会议室指南"),
    STUDENT_UNION_OFFICES.title: (f"{_b('학생회관')[0]} departments", f"{_b('학생회관')[1]}部门指南"),
    MEDICAL_SUPPORT.title: ("Medical support room", "医疗支援室指南"),
    CAFETERIA.title: ("Student cafeteria", "学生食堂指南"),
    CAFETERIA_HOURS.title: ("Co-op cafeteria hours", "生活协同组合食堂营业时间"),
    PRINT_COPY.title: ("Printing and copying", "打印·复印指南"),
    TUMBLER_WASHER.title: ("Tumbler washer notice", "保温杯清洗机公告"),
    EDUCATION_INNOVATION.title: ("About the Future Education Innovation Headquarters", "未来教育创新本部介绍"),
    # 이름
    "본관(대학본부 및 강당)": (f"{_b('본관')[0]} (university headquarters and auditorium)", f"{_b('본관')[1]}（大学本部及礼堂）"),
    "학생식당": ("Student cafeteria", "学生食堂"),
    "의료지원실": ("Medical support room", "医疗支援室"),
    "공학교육혁신센터": ("Innovation Center for Engineering Education", "工程教育创新中心"),
    "인쇄·복사": ("Printing and copying", "打印·复印"),
    "텀블러 세척기": ("Tumbler washer", "保温杯清洗机"),
    # 하는 일
    "기계·신소재 학사지원실이 있는 건물": (
        "Building with the academic support office for mechanical and materials engineering", "设有机械·新材料学务支援室的建筑"),
    "전자·컴퓨터 학사지원실이 있는 건물": (
        "Building with the academic support office for electronics and computer engineering", "设有电子·计算机学务支援室的建筑"),
    "건축·토목·환경 학사지원실과 교양학부가 있는 건물": (
        "Building with the academic support office for architecture, civil and environmental engineering, "
        "and the School of Liberal Arts", "设有建筑·土木·环境学务支援室和通识学部的建筑"),
    "학생복지팀(101호), 의료지원실(103호), 학생상담센터(202호)가 있는 건물": (
        "Building with the Student Welfare Team (Room 101), the medical support room (Room 103) "
        "and the Student Counseling Center (Room 202)", "设有学生福利组（101室）、医疗支援室（103室）和学生咨询中心（202室）的建筑"),
    "대학본부와 강당. 학생지원팀(101호)과 학사관리팀(303호)이 있음": (
        "University headquarters and auditorium, with the Student Support Team (Room 101) "
        "and the Academic Management Team (Room 303)", "大学本部和礼堂。设有学生支援组（101室）和学务管理组（303室）"),
    "대회의실(104호)이 있는 건물": ("Building with the main conference room (Room 104)", "设有大会议室（104室）的建筑"),
    # 자율전공학부의 영어 이름은 학교 영문 누리집의 "School of Liberal Studies"를 따랐다(2026-12-27 확인).
    "자율전공·첨단산업융합 학사지원실이 있는 건물": (
        "Building with the academic support office for liberal studies and advanced industry convergence",
        "设有自律专业·尖端产业融合学务支援室的建筑"),
    "창업진흥센터와 AX교수학습센터가 있는 건물": (
        "Building with the startup promotion center and the AX Center for Teaching and Learning",
        "设有创业振兴中心和 AX 教学学习中心的建筑"),
    "공학교육인증 프로그램 운영과 창의융합형공학인재양성지원사업": (
        "Engineering education accreditation programs and the creative convergence engineering talent project",
        "工程教育认证项目运营及创意融合型工程人才培养支援事业"),
    "일품식당, 정찬식당, 분식당으로 나뉜 학생 식당": (
        "Student cafeteria made up of an à la carte restaurant, a set-meal restaurant and a snack bar",
        "由单品餐厅、正餐餐厅和小吃店组成的学生食堂"),
    "의료 지원": ("Medical support", "医疗支援"),
    "문서 인쇄와 복사. 휴대폰으로 파일을 올린 뒤 PIN 번호로 출력할 수 있음": (
        "Document printing and copying. Upload a file from your phone and print it with a PIN",
        "文件打印和复印。可用手机上传文件后凭PIN码打印"),
    "텀블러 세척": ("Washing tumblers", "清洗保温杯"),
    # 위치
    "양호동 캠퍼스": ("Yangho-dong campus", "Yangho-dong 校区"),
    **dict(_campus_spot(number) for number in ("1", "2", "3", "5", "6", "29")),
    "학생회관 지하. 일품식당 B104, 정찬식당 B106, 분식당 B101": (
        f"Basement of the {_b('학생회관')[0]}: à la carte restaurant B104, set-meal restaurant B106, snack bar B101",
        f"{_b('학생회관')[1]}地下：单品餐厅 B104、正餐餐厅 B106、小吃店 B101"),
    "도서관 1·2층 복사실": (f"Copy rooms on floors 1 and 2 of the {_b('도서관')[0]}", f"{_b('도서관')[1]}1·2层复印室"),
    "도서관 쿱카페와 분식당 (총 두 대)": (
        f"Co-op café in the {_b('도서관')[0]} and the snack bar (two machines in total)", f"{_b('도서관')[1]}合作社咖啡厅和小吃店（共两台）"),
})


def localize_source(source: GuideSource, lang: Lang, words: Phrasebook = PLACE_WORDS) -> GuideSource:
    """출처 하나의 이름만 옮긴다. 주소와 확인일은 그대로다."""

    return source if lang == "ko" else source.model_copy(update={"title": words(source.title, lang)})


def localize_place(place: CampusPlace, lang: Lang) -> CampusPlace:
    """장소 하나를 화면 언어로 옮긴다. id·분류·지도 번호·주소·확인일은 그대로고, 한국어 요청은 받은 장소를 그대로 돌려준다.

    건물 이름이나 "건물 이름 + 호실" 꼴의 글은 건물 이름 표로, 나머지는 PLACE_WORDS로 옮긴다. 둘 다에 없으면 원문 그대로다.
    """

    if lang == "ko":
        return place

    def text(value: str | None) -> str | None:
        if value is None:
            return None
        return PLACE_WORDS(value, lang) if value in PLACE_WORDS else place_in_building(value, lang)

    fields = ("name", "purpose", "location", "hours", "audience", "cost", "directions", "valid_period")
    return place.model_copy(update={
        **{key: text(getattr(place, key)) for key in fields},
        "sources": [localize_source(source, lang) for source in place.sources],
    })


async def get_campus_places() -> list[CampusPlace]:
    """장소 목록을 건네는 공급 함수.

    주소 처리 함수가 이 함수를 `Depends`로 받는다. 테스트는 FastAPI의
    `app.dependency_overrides`로 이 자리에 가상 장소를 돌려주는 함수를 끼워 넣는다.
    대기 없이 끝나야 하므로 `async def`이고, 안에서 파일이나 네트워크를 기다리지 않는다.
    """

    return list(CAMPUS_PLACES)

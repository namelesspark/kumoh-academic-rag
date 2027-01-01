"""컴퓨터공학전공 2026학년도 교육과정 가운데 2025학년도 이후 입학자에게 적용하는 부분.

교무과가 낸 「2026학년도 교육과정 운영기준 및 편성표」(2026-08-07 수정본)의 컴퓨터공학전공 장(책자 402~417쪽)에서
과목 정보와 이수 기준만 옮겼다. 규정 글은 옮기지 않는다. 표를 옮긴 날은 2026-12-22이고, 옮긴 값은 저장해 둔 원본과
과목 코드·이름·학점·학기별 소계까지 대조했다(api/tests/test_curriculum_ce.py가 합계를 다시 센다).

교복 가게의 치수표와 같다. 표가 틀리면 그 표로 잰 옷이 모두 틀리므로, 숫자는 문서에 적힌 그대로 두고 쪽 번호를 함께 적는다.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.schemas.graduation_demo import GraduationBasis
from app.services.localize import Lang, pick


SOURCE_TITLE = "2026학년도 교육과정 운영기준 및 편성표 · 컴퓨터공학전공"
SOURCE_URL = "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?articleNo=573575&mode=view"
SOURCE_CHECKED_ON = date(2026, 11, 13)
APPLIES_TO = "컴퓨터공학전공 2025학년도 이후 입학자 기준"


def applies_to(lang: Lang = "ko") -> str:
    """적용 기준 이름. 영어·중국어·힌디어는 팀이 옮긴 글이다."""
    return pick(
        lang, APPLIES_TO, "Rules for Computer Engineering students admitted in 2025 or later",
        "计算机工程专业 2025学年及以后入学者标准", "कंप्यूटर इंजीनियरिंग के नियम (2025 या उसके बाद प्रवेश)",
    )


def basis(pages: str, lang: Lang = "ko") -> GraduationBasis:
    """적용 근거 한 줄. 쪽 번호는 책자에 찍힌 번호다. 책자 제목의 영어·중국어·힌디어는 팀이 옮긴 글이다."""
    title = pick(
        lang, f"{SOURCE_TITLE} {pages}쪽",
        f"2026 Curriculum Operating Standards and Course Tables · Computer Engineering, p. {pages}",
        f"2026学年课程运营标准及编排表 · 计算机工程专业 第{pages}页",
        f"2026 पाठ्यक्रम संचालन मानक और कोर्स तालिका · कंप्यूटर इंजीनियरिंग, पृ. {pages}",
    )
    return GraduationBasis(
        applied_rule=applies_to(lang), source_title=title,
        source_url=SOURCE_URL, checked_on=SOURCE_CHECKED_ON,
    )


@dataclass(frozen=True)
class Course:
    code: str
    name: str
    credits: int
    kind: Literal["전필", "전선", "교필"]
    year: int       # 편성표의 학년
    semester: int   # 편성표의 학기


def _courses(kind: str, year: int, semester: int, *rows: tuple[str, str, int]) -> tuple[Course, ...]:
    return tuple(Course(code, name, credits, kind, year, semester) for code, name, credits in rows)


# 전공교육과정 편성표(406쪽). 1학년 1학기에는 전공 과목이 없다.
MAJOR_COURSES: tuple[Course, ...] = (
    *_courses("전필", 1, 2, ("GA3001", "디지털공학", 3), ("GA3044", "컴퓨터공학입문", 2)),
    *_courses("전선", 1, 2, ("GA3002", "C프로그래밍", 3), ("GA3003", "오픈소스SW기초", 3), ("GA3004", "고급파이썬프로그래밍", 3)),
    *_courses("전필", 2, 1, ("GA3005", "자바프로그래밍", 3), ("GA3006", "자료구조", 3)),
    *_courses("전선", 2, 1, ("GA3009", "전자시스템", 3), ("GA3010", "C++프로그래밍", 3), ("GA3043", "인공지능수학", 3),
              ("GA3007", "데이터베이스", 3), ("GA3008", "웹프로그래밍", 3)),
    *_courses("전필", 2, 2, ("GA3011", "소프트웨어프로젝트", 3), ("GA3012", "인공지능", 3), ("GA3015", "컴퓨터구조", 3)),
    *_courses("전선", 2, 2, ("GA3016", "멀티미디어공학", 3), ("GA3013", "리눅스활용및프로그래밍", 3), ("GA3014", "IoT기초설계", 3),
              ("GA3017", "웹서버프로그래밍", 3), ("GA3018", "GUI프로그래밍", 3)),
    *_courses("전필", 3, 1, ("GA3020", "운영체제", 3)),
    *_courses("전선", 3, 1, ("GA3019", "알고리즘1", 3), ("GA3021", "컴퓨터네트워크", 3), ("GA3022", "컴퓨터시스템보안", 3),
              ("GA3023", "영상처리", 3), ("GA3024", "데이터공학", 3), ("GA3025", "딥러닝", 3)),
    *_courses("전필", 3, 2, ("GA3028", "오픈소스프로젝트", 3)),
    *_courses("전선", 3, 2, ("GA3026", "소프트웨어공학", 3), ("GA3029", "임베디드시스템", 3), ("GA3030", "병렬프로그래밍", 3),
              ("GA3027", "스마트앱프로그래밍", 3), ("GA3031", "컴퓨터그래픽스", 3), ("GA3032", "강화학습", 3)),
    *_courses("전필", 4, 1, ("GA3033", "창의설계프로젝트1(종합설계)", 3)),
    *_courses("전선", 4, 1, ("GA3034", "컴파일러구성", 3), ("GA3035", "위치기반서비스", 3), ("GA3036", "컴퓨터비전", 3),
              ("GA3037", "자연어처리", 3), ("GA3038", "AR·VR프로그래밍", 3)),
    *_courses("전선", 4, 2, ("GA3039", "창의설계프로젝트2(종합설계)", 3), ("GA3040", "커널및시스템프로그래밍", 3),
              ("GA3041", "클라우드소프트웨어기술", 3), ("GA3042", "알고리즘2", 3)),
)

# 교양교육과정 필수과목 편성표(404쪽), 2025학년도 이후 입학자.
GENERAL_BASIC: tuple[Course, ...] = (
    *_courses("교필", 1, 1, ("LA0299", "글쓰기와발표", 2), ("LA0366", "디지털문해력", 3)),
    *_courses("교필", 1, 2, ("LA0365", "글로벌커뮤니케이션", 3)),
)
GENERAL_FOUNDATION: tuple[Course, ...] = (
    *_courses("교필", 1, 1, ("LA0500", "대학수학1", 3), ("LA0514", "이산수학", 3)),
    *_courses("교필", 1, 2, ("LA0515", "확률및통계", 3), ("LA0513", "선형대수학", 3)),
)

COURSES: dict[str, Course] = {course.code: course for course in (*MAJOR_COURSES, *GENERAL_BASIC, *GENERAL_FOUNDATION)}

# 과목별 한 주의 이론·설계·실습 시간(406쪽). 여기 없는 전공 과목은 모두 이론만 있고, 시간이 학점과 같다.
_HOURS: dict[str, tuple[int, int, int]] = {
    "GA3001": (2, 1, 0),  # 디지털공학
    "GA3002": (2, 0, 2),  # C프로그래밍
    "GA3011": (0, 3, 0),  # 소프트웨어프로젝트
    "GA3014": (2, 1, 0),  # IoT기초설계
    "GA3007": (2, 1, 0),  # 데이터베이스
    "GA3028": (0, 3, 0),  # 오픈소스프로젝트
    "GA3029": (2, 0, 2),  # 임베디드시스템
    "GA3024": (2, 1, 0),  # 데이터공학
    "GA3032": (2, 1, 0),  # 강화학습
    "GA3033": (0, 3, 0),  # 창의설계프로젝트1(종합설계)
    "GA3039": (0, 3, 0),  # 창의설계프로젝트2(종합설계)
    "GA3037": (2, 1, 0),  # 자연어처리
    "GA3042": (2, 1, 0),  # 알고리즘2
    "GA3038": (2, 1, 0),  # AR·VR프로그래밍
}


def hours(code: str) -> tuple[int, int, int]:
    """전공 과목 하나의 이론·설계·실습 시간."""
    return _HOURS.get(code, (COURSES[code].credits, 0, 0))


# 과목 이름의 영어·중국어(#116 화면 언어 설정). 힌디어 화면은 영어 이름을 쓴다. 과목 코드·학점·학기는 위 표 그대로이고 이름만 옮긴다.
# 전공 과목(GA)의 영어는 같은 책자의 전공 교과목 해설(418~431쪽)이 과목 이름 옆 괄호에 적은 영어 이름 그대로다
# (예: "GA3006 자료구조 (Data Structure) 3-3-0-0", 2026-12-22에 옮겼다). 교양 필수(LA)는 책자에 영어 이름이 없어
# 팀이 옮겼다. 중국어 이름은 모두 팀이 옮긴 것이다. 표마다 (한국어, 영어, 중국어) 순서이고, 한국어는 위 표와 같아야 한다
# (api/tests/test_curriculum_ce.py가 견준다).
COURSE_NAMES: dict[str, tuple[str, str, str]] = {
    "GA3001": ("디지털공학", "Digital Engineering", "数字工程"),
    "GA3002": ("C프로그래밍", "C Programming", "C语言程序设计"),
    "GA3003": ("오픈소스SW기초", "Open Source SW Basics", "开源软件基础"),
    "GA3004": ("고급파이썬프로그래밍", "Advanced Python Programming", "高级Python程序设计"),
    "GA3005": ("자바프로그래밍", "Java Programming", "Java程序设计"),
    "GA3006": ("자료구조", "Data Structure", "数据结构"),
    "GA3007": ("데이터베이스", "Database", "数据库"),
    "GA3008": ("웹프로그래밍", "Web Programming", "Web程序设计"),
    "GA3009": ("전자시스템", "Electronics System", "电子系统"),
    "GA3010": ("C++프로그래밍", "C++ Programming", "C++程序设计"),
    "GA3011": ("소프트웨어프로젝트", "Software Projects", "软件项目"),
    "GA3012": ("인공지능", "Artificial Intelligence", "人工智能"),
    "GA3013": ("리눅스활용및프로그래밍", "Linux System and Programming", "Linux应用与程序设计"),
    "GA3014": ("IoT기초설계", "Introduction to Internet of Things", "物联网基础设计"),
    "GA3015": ("컴퓨터구조", "Computer Architecture", "计算机体系结构"),
    "GA3016": ("멀티미디어공학", "Multimedia Engineering", "多媒体工程"),
    "GA3017": ("웹서버프로그래밍", "Web Server Programming", "Web服务器程序设计"),
    "GA3018": ("GUI프로그래밍", "GUI Programming", "GUI程序设计"),
    "GA3019": ("알고리즘1", "Algorithm I", "算法1"),
    "GA3020": ("운영체제", "Operating System", "操作系统"),
    "GA3021": ("컴퓨터네트워크", "Computer Network", "计算机网络"),
    "GA3022": ("컴퓨터시스템보안", "Computer System Security", "计算机系统安全"),
    "GA3023": ("영상처리", "Image Processing", "图像处理"),
    "GA3024": ("데이터공학", "Data Engineering", "数据工程"),
    "GA3025": ("딥러닝", "Deep Learning", "深度学习"),
    "GA3026": ("소프트웨어공학", "Software Engineering", "软件工程"),
    "GA3027": ("스마트앱프로그래밍", "Smart App Programming", "智能应用程序设计"),
    "GA3028": ("오픈소스프로젝트", "Open Source Projects", "开源项目"),
    "GA3029": ("임베디드시스템", "Embedded System", "嵌入式系统"),
    "GA3030": ("병렬프로그래밍", "Parallel Programming for Large-scale Computing", "并行程序设计"),
    "GA3031": ("컴퓨터그래픽스", "Computer Graphics", "计算机图形学"),
    "GA3032": ("강화학습", "Reinforcement Learning", "强化学习"),
    "GA3033": ("창의설계프로젝트1(종합설계)", "Capstone Design Project 1", "创意设计项目1（综合设计）"),
    "GA3034": ("컴파일러구성", "Compiler Construction", "编译器构造"),
    "GA3035": ("위치기반서비스", "Location Based Service", "基于位置的服务"),
    "GA3036": ("컴퓨터비전", "Computer Vision", "计算机视觉"),
    "GA3037": ("자연어처리", "Natural Language Processing", "自然语言处理"),
    "GA3038": ("AR·VR프로그래밍", "AR·VR Programming", "AR·VR程序设计"),
    "GA3039": ("창의설계프로젝트2(종합설계)", "Capstone Design Project 2", "创意设计项目2（综合设计）"),
    "GA3040": ("커널및시스템프로그래밍", "Kernel and System Programming", "内核与系统程序设计"),
    "GA3041": ("클라우드소프트웨어기술", "Cloud Software Technology", "云软件技术"),
    "GA3042": ("알고리즘2", "Algorithm II", "算法2"),
    "GA3043": ("인공지능수학", "AI Mathematics", "人工智能数学"),
    "GA3044": ("컴퓨터공학입문", "Introduction to Computer Engineering", "计算机工程导论"),
    # 교양 필수. 책자에 영어 이름이 없어 영어도 팀이 옮겼다.
    "LA0299": ("글쓰기와발표", "Writing and Presentation", "写作与演讲"),
    "LA0365": ("글로벌커뮤니케이션", "Global Communication", "全球沟通"),
    "LA0366": ("디지털문해력", "Digital Literacy", "数字素养"),
    "LA0500": ("대학수학1", "University Mathematics 1", "大学数学1"),
    "LA0513": ("선형대수학", "Linear Algebra", "线性代数"),
    "LA0514": ("이산수학", "Discrete Mathematics", "离散数学"),
    "LA0515": ("확률및통계", "Probability and Statistics", "概率与统计"),
}
# 영어 이름을 책자에서 옮기지 않고 팀이 옮긴 과목. 문서(api/docs/OFFICIAL_SOURCES.md)와 테스트가 이 목록을 쓴다.
TEAM_ENGLISH_NAMES = frozenset(code for code in COURSE_NAMES if code.startswith("LA"))


def course_name(code: str, lang: Lang = "ko") -> str:
    """과목 이름을 화면 언어로. 한국어는 표의 이름 그대로다."""
    _, en, zh = COURSE_NAMES[code]
    return pick(lang, COURSES[code].name, en, zh)

# 교육과정 이수기준표(403쪽), 2025학년도 이후 입학자.
GRADUATION_CREDITS = 130
GENERAL_BASIC_CREDITS = 8
GENERAL_FOUNDATION_CREDITS = 12
GENERAL_ELECTIVE_CREDITS = 19
BASIC_MAJOR_CREDITS = 40
BASIC_MAJOR_REQUIRED_CREDITS = 29


@dataclass(frozen=True)
class Module:
    label: str
    required: tuple[str, ...]
    elective: tuple[str, ...]


# 모듈형 전공교육과정의 기본전공(408쪽). 필수 열의 열 과목이 전공필수 열 과목과 같다.
BASIC_MAJOR: tuple[Module, ...] = (
    Module("컴퓨터기초", ("GA3005", "GA3006", "GA3044"), ("GA3002", "GA3003", "GA3004", "GA3010")),
    Module("프로젝트", ("GA3011", "GA3028", "GA3033"), ("GA3039",)),
    Module("시스템기초", ("GA3001", "GA3015", "GA3020"), ()),
    Module("컴퓨터응용", ("GA3012",), ("GA3009", "GA3016", "GA3043")),
)


@dataclass(frozen=True)
class Track:
    id: str
    label: str
    choice: tuple[str, ...]     # 선택필수 과목
    choice_courses: int         # 선택필수 가운데 이수해야 하는 과목 수
    choice_credits: int
    elective: tuple[str, ...]   # 선택 과목
    credits: int                # 심화전공 이수학점
    major_credits: int          # 기본전공과 합친 전공 이수학점


# 심화전공(409쪽). 선택필수는 다섯 과목 가운데 정한 수 이상을 이수한다.
TRACKS: dict[str, Track] = {
    track.id: track for track in (
        Track(
            "system_software", "시스템소프트웨어 심화전공",
            ("GA3007", "GA3013", "GA3014", "GA3019", "GA3021"), 3, 9,
            ("GA3017", "GA3022", "GA3026", "GA3029", "GA3030", "GA3034", "GA3035", "GA3040", "GA3041", "GA3042"),
            24, 64,
        ),
        Track(
            "application_software", "응용소프트웨어 심화전공",
            ("GA3008", "GA3007", "GA3019", "GA3026", "GA3027"), 4, 12,
            ("GA3017", "GA3018", "GA3021", "GA3023", "GA3024", "GA3025", "GA3031", "GA3032", "GA3035", "GA3036",
             "GA3037", "GA3038", "GA3042"),
            27, 67,
        ),
    )
}

# 심화전공 이름의 영어·중국어·힌디어. 팀이 옮긴 글이다.
TRACK_NAMES: dict[str, tuple[str, str, str]] = {
    "system_software": ("Advanced major: System Software", "系统软件深化专业", "उन्नत मेजर: System Software"),
    "application_software": ("Advanced major: Application Software", "应用软件深化专业", "उन्नत मेजर: Application Software"),
}


def track_label(track: Track, lang: Lang = "ko") -> str:
    if track.id not in TRACK_NAMES:
        return track.label
    return pick(lang, track.label, *TRACK_NAMES[track.id])


# 선수과목표(417쪽). 앞의 과목을 들으려면 뒤의 과목을 먼저 이수해야 한다.
PREREQUISITES: dict[str, str] = {"GA3040": "GA3020", "GA3033": "GA3011", "GA3019": "GA3006"}

PAGES = {
    "requirements": "403", "general": "404", "major_table": "406", "basic_major": "408",
    "tracks": "409", "prerequisites": "417",
}

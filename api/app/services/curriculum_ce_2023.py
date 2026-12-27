"""컴퓨터공학전공 2023학년도 입학자가 2023·2024학년도에 들은 종전 과목.

가상 학생 D02~D04의 학기별 성적(demo_transcripts.py)을 실제 과목으로 꾸미는 데만 쓴다. 졸업 판정에는 쓰지 않는다.
출처는 curriculum_ce.py와 같은 책자(「2026학년도 교육과정 운영기준 및 편성표」, 2026-08-07 수정본)의 컴퓨터공학전공 장이다.

- 교양필수 2과목 — 404쪽 「2017학년도 이후 이수자」.
- 수학·기초과학(MSC) 필수 6과목 — 405쪽 「2023학년도 이후 입학자」.
- 전공 — 410~413쪽 동일대체과목표의 「종전 과목」. 코드·이름·이수구분·학년/학기·학점을 그대로 옮겼다. 과목마다 지금 과목(GA)의
  짝도 같은 표에서 옮겼다(`SAME_COURSE`). 재수강은 이 짝으로 듣는다.

이 목록은 종전 과목 가운데 쓰는 것만 옮긴 것이다. 2023학년도 입학자의 전공필수 전체 목록이 아니므로 「전공필수를 다 들었는지」는
여기서 판정하지 않는다(graduation_rules.py도 확인 필요로 둔다). 2025학년도부터는 재학년도의 교육과정을 따라 GA 과목을 듣는다.
표를 옮긴 날은 2026-12-27이다.
"""

from dataclasses import dataclass
from typing import Literal

from app.services.localize import Lang, pick


@dataclass(frozen=True)
class FormerCourse:
    code: str
    name: str
    en: str
    zh: str
    credits: int
    kind: Literal["general_required", "msc", "major_required", "major_elective"]
    year: int       # 표의 학년
    semester: int   # 표의 학기


# 과목 이름의 영어·중국어. 지금 과목과 이름이 같으면 curriculum_ce.py의 이름을 그대로 쓰고(테스트가 견준다),
# 나머지는 책자에 영어 이름이 없어 팀이 옮겼다. 중국어는 모두 팀이 옮긴 것이다.
COURSES: dict[str, FormerCourse] = {course.code: course for course in (
    FormerCourse("LA0299", "글쓰기와발표", "Writing and Presentation", "写作与演讲", 2, "general_required", 1, 1),
    # 같은 코드가 2025학년도 입학자부터는 3학점 「글로벌커뮤니케이션」이다. 그래서 표를 따로 둔다.
    FormerCourse("LA0365", "영어읽기와쓰기", "English Reading and Writing", "英语阅读与写作", 2, "general_required", 1, 2),
    FormerCourse("LA0500", "대학수학1", "University Mathematics 1", "大学数学1", 3, "msc", 1, 1),
    FormerCourse("LA0501", "일반물리학1", "General Physics 1", "普通物理学1", 3, "msc", 1, 1),
    FormerCourse("LA0502", "일반물리학실험1", "General Physics Lab 1", "普通物理学实验1", 1, "msc", 1, 1),
    FormerCourse("LA0515", "확률및통계", "Probability and Statistics", "概率与统计", 3, "msc", 1, 2),
    FormerCourse("LA0513", "선형대수학", "Linear Algebra", "线性代数", 3, "msc", 1, 2),
    FormerCourse("LA0514", "이산수학", "Discrete Mathematics", "离散数学", 3, "msc", 2, 1),
    FormerCourse("CD0058", "컴퓨터공학입문", "Introduction to Computer Engineering", "计算机工程导论", 2, "major_required", 1, 1),
    FormerCourse("CD0003", "창의공학설계입문", "Introduction to Creative Engineering Design", "创意工程设计导论", 3, "major_required", 1, 1),
    FormerCourse("CD0059", "기초프로그래밍", "Basic Programming", "基础程序设计", 3, "major_required", 1, 1),
    FormerCourse("CD0005", "디지털공학", "Digital Engineering", "数字工程", 3, "major_required", 1, 2),
    FormerCourse("CD0060", "C프로그래밍", "C Programming", "C语言程序设计", 3, "major_required", 1, 2),
    FormerCourse("CD0088", "오픈소스SW기초", "Open Source SW Basics", "开源软件基础", 3, "major_required", 1, 2),
    FormerCourse("CD0017", "자바프로그래밍", "Java Programming", "Java程序设计", 3, "major_required", 2, 1),
    FormerCourse("CD0062", "자료구조", "Data Structure", "数据结构", 3, "major_required", 2, 1),
    FormerCourse("CD0006", "디지털공학실험", "Digital Engineering Lab", "数字工程实验", 1, "major_required", 2, 1),
    FormerCourse("CD0010", "웹프로그래밍", "Web Programming", "Web程序设计", 3, "major_elective", 2, 1),
    FormerCourse("CD0011", "전자시스템", "Electronics System", "电子系统", 3, "major_elective", 2, 1),
    FormerCourse("CD0064", "C++프로그래밍", "C++ Programming", "C++程序设计", 3, "major_elective", 2, 1),
    FormerCourse("CD0013", "컴퓨터구조", "Computer Architecture", "计算机体系结构", 3, "major_required", 2, 2),
    FormerCourse("CD0086", "어드벤처디자인", "Adventure Design", "探索设计", 3, "major_required", 2, 2),
    FormerCourse("CD0014", "리눅스활용및프로그래밍", "Linux System and Programming", "Linux应用与程序设计", 3, "major_elective", 2, 2),
    FormerCourse("CD0066", "GUI프로그래밍", "GUI Programming", "GUI程序设计", 3, "major_elective", 2, 2),
    FormerCourse("CD0067", "IoT기초설계", "Introduction to Internet of Things", "物联网基础设计", 3, "major_elective", 2, 2),
    FormerCourse("CD0090", "웹서버프로그래밍", "Web Server Programming", "Web服务器程序设计", 3, "major_elective", 2, 2),
)}

# 종전 과목 → 지금 과목(412·413쪽). 두 코드는 같은 과목이라 둘 다 들으면 뒤의 성적 하나만 인정한다.
# 디지털공학실험(CD0006)과 창의공학설계입문(CD0003)은 지금 컴퓨터공학전공에 짝이 없다(다른 학과 과목으로 대신한다).
SAME_COURSE: dict[str, str] = {
    "CD0058": "GA3044", "CD0059": "GA3004", "CD0005": "GA3001", "CD0060": "GA3002", "CD0088": "GA3003",
    "CD0017": "GA3005", "CD0062": "GA3006", "CD0010": "GA3008", "CD0011": "GA3009", "CD0064": "GA3010",
    "CD0013": "GA3015", "CD0086": "GA3011", "CD0014": "GA3013", "CD0066": "GA3018", "CD0067": "GA3014", "CD0090": "GA3017",
}
# 책자에 영어 이름이 없어 팀이 옮긴 과목 가운데 curriculum_ce.TEAM_ENGLISH_NAMES에 없는 것. 출처 문서와 테스트가 이 목록을 쓴다.
TEAM_ENGLISH_NAMES = frozenset({"LA0365", "LA0501", "LA0502", "CD0003", "CD0006", "CD0059", "CD0086"})


def course_name(code: str, lang: Lang = "ko") -> str:
    course = COURSES[code]
    return pick(lang, course.name, course.en, course.zh)

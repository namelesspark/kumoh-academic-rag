"""가상 학생이 골라 들은 과목(교양선택·일반선택)의 이름표.

출처는 curriculum_ce.py와 같은 책자(「2026학년도 교육과정 운영기준 및 편성표」, 2026-08-07 수정본)다. 책자에 실린 과목 가운데 가상 학생의
성적표에 쓰는 것만 옮겼다. 책자에 없는 이름은 지어내지 않는다.

- 교양선택 — 균형교양(30·31쪽)과 일반교양(32쪽).
- 일반선택 — 다른 전공의 과목을 고른다. 산업공학전공(205쪽)과 전자시스템전공(319쪽)의 전공교육과정 편성표에서 골랐다.

이 표는 성적표에 이름을 적는 데만 쓴다. 졸업 판정은 구분(교양선택·일반선택)과 학점만 본다. 과목 코드·이름·학점·여는 학기는 편성표에
적힌 그대로이고, 영어 이름은 같은 책자의 교과목 개요에 적힌 그대로다. 중국어 이름은 팀이 옮겼다. 표를 옮긴 날은 2026-12-28이다.

2024학년도에 들은 것으로 적는 과목은 그때도 있었는지 이 책자만으로 확인할 수 없다. 그래서 동일·대체 이수 과목 편성표(34·35쪽)에 이름이나
학점이 바뀌었다고 적힌 과목은 2024학년도 성적표에 쓰지 않는다(api/tests/test_student_record.py가 확인한다).
"""

from dataclasses import dataclass
from typing import Literal

from app.services.localize import Lang, pick


ElectiveKind = Literal["general_elective", "free_elective"]


@dataclass(frozen=True)
class Elective:
    code: str
    name: str
    en: str
    zh: str
    credits: int
    kind: ElectiveKind
    semesters: tuple[int, ...]  # 여는 학기


def _electives(kind: ElectiveKind, credits: int, semesters: tuple[int, ...], *rows: tuple[str, str, str, str]) -> tuple[Elective, ...]:
    return tuple(Elective(code, name, en, zh, credits, kind, semesters) for code, name, en, zh in rows)


ELECTIVES: dict[str, Elective] = {course.code: course for course in (
    # 균형교양. 모두 3학점이고 두 학기에 다 연다.
    *_electives(
        "general_elective", 3, (1, 2),
        ("LA0165", "법률과생활", "Law and Modern Society", "法律与生活"),
        ("LA0183", "한국의역사", "Korean History", "韩国历史"),
        ("LA0200", "인간과심리", "Man and Psychology", "人与心理"),
        ("LA0204", "인공지능과법", "Artificial Intelligence & Law", "人工智能与法律"),
        ("LA0262", "매스컴과사회", "Mass Communication and Society", "大众传媒与社会"),
        ("LA0271", "세계문화의이해", "Understanding World Civilization and Culture", "理解世界文化"),
        ("LA0275", "직업과윤리", "Profession Ethics", "职业与伦理"),
        ("LA0277", "기술과사회", "Technology and Society", "技术与社会"),
        ("LA0289", "시장경제의이해", "Understanding of Market Economy", "理解市场经济"),
        ("LA0300", "세계의역사", "The History of the World", "世界历史"),
        ("LA0322", "문화와예술", "Understanding Culture and Art", "文化与艺术"),
        ("LA0326", "공학윤리", "Engineering Ethics", "工程伦理"),
        ("LA0332", "문학과인생", "Understanding Literature and Life", "文学与人生"),
        ("LA0369", "K-문화의이해와감상", "Understanding and Appreciation of K-Culture", "K文化的理解与鉴赏"),
        ("LA0370", "현대사회와지식재산", "Modern Society and Intellectual Property", "现代社会与知识产权"),
        ("LA0371", "독서와소통", "Reading and Communication", "阅读与沟通"),
        ("LA0377", "한국의문화유산", "Cultural Heritage of Korea", "韩国的文化遗产"),
        ("LA0428", "명쾌한국어", "Clear Korean Expressions", "明快韩国语"),
    ),
    # 일반교양(진로·생활). 모두 2학점이다.
    *_electives(
        "general_elective", 2, (1,),
        ("LA0425", "디자인씽킹", "Design Thinking", "设计思维"),
        ("LA0426", "우리생활속의과학", "Science in Everyday Life", "生活中的科学"),
    ),
    *_electives(
        "general_elective", 2, (2,),
        ("LA0258", "운동과건강", "Exercise and Health", "运动与健康"),
        ("LA0424", "모두를위한아두이노", "Arduino for Everybody", "人人都能学的Arduino"),
        ("LA0430", "취업전략과이미지메이킹", "Employment Strategies and Image Making", "就业策略与形象塑造"),
    ),
    # 산업공학전공.
    *_electives(
        "free_elective", 3, (1,),
        ("DA1001", "인간공학", "Human Factors and Ergonomics", "人因工程学"),
        ("DA1003", "하이테크마케팅", "Hi-tech Marketing", "高科技营销"),
        ("DA1005", "정보설계와시각화", "Information Design & Visualization", "信息设计与可视化"),
        ("DA1013", "스마트생산관리", "Smart Production/Operations Management", "智能生产管理"),
        ("DA1017", "UX디자인", "UX Design", "用户体验设计"),
        ("DA1028", "품질경영", "Quality Management", "质量管理"),
    ),
    *_electives(
        "free_elective", 3, (2,),
        ("DA1008", "데이터마이닝", "Data Mining", "数据挖掘"),
        ("DA1010", "제품과서비스기획", "Product Planning&Strategy", "产品与服务策划"),
        ("DA1026", "서비스디자인", "Service Design", "服务设计"),
        ("DA1036", "데이터기반의사결정", "Data-driven Analysis and Decision Making", "数据驱动决策"),
    ),
    # 전자시스템전공. 논리회로실험은 2026학년도에만 두 학기에 다 연다(320쪽).
    *_electives("free_elective", 1, (1, 2), ("FA3006", "논리회로실험", "Logic Circuits Practice", "逻辑电路实验")),
    *_electives(
        "free_elective", 2, (2,),
        ("FA3065", "창의아이디어와특허출원", "Creative Idea and Patent Application", "创意构思与专利申请"),
        ("FA3071", "스마트자동차공학", "Smart Vehicle Engineering", "智能汽车工程"),
    ),
)}
# 동일·대체 이수 과목 편성표(34·35쪽)에 종전 과목에서 이름이나 학점이 바뀌었다고 적힌 과목.
CHANGED_COURSES = frozenset({"LA0370", "LA0371", "LA0377", "LA0428"})


def course_name(code: str, lang: Lang = "ko") -> str:
    course = ELECTIVES[code]
    return pick(lang, course.name, course.en, course.zh)

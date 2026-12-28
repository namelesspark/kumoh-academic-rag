"""비교과 활동의 갈래와, 갈래마다 볼 곳(담당 부서 누리집과 학교 공지)을 고른다.

학생이 "전공 역량", "진로 탐색", "심리 안정"처럼 관심 있는 갈래를 정해 두면 화면이 그 갈래의 볼 곳을 앞에 보여 준다
(저장소 소유자 요청, 2026-12-27). 무엇을 골랐는지는 서버에 오지 않는다. 서버는 늘 모든 갈래를 돌려주고, 고르는 일은
학생의 브라우저 안에서만 한다. "심리 안정" 같은 선택은 남에게 알리고 싶지 않은 정보일 수 있기 때문이다.

갈래 이름은 이 서비스가 정한 것이고 학교의 공식 분류가 아니다. 프로그램 목록과 점수는 학교 비교과 시스템(BISKIT)에
있는데, 이 서버는 그 시스템과 이어져 있지 않다. 그래서 여기서는 다음 두 가지만 쓴다.

- 담당 부서의 누리집. 학교 첫 화면에 걸린 주소이고, 열어서 부서 이름을 확인한 곳만 적는다.
- 학교 공지 게시판의 제목. 갈래의 낱말이 있고, 사람을 모으는 글(모집·신청·특강 등)인 공지만 고른다.

갈래는 두 묶음이다. 「목적」(purpose)은 무엇을 위해 하는지(진로 탐색, 봉사 등), 「분야」(field)는 어느 산업의 일인지(반도체,
자동차 등)다. 분야는 2026-12-28에 더했다(저장소 소유자가 전한 의견: 「반도체 자동차 로보틱스 비전 이런식으로」, 「추가로 넣어서」).
분야의 이름이 제목에 든 공지는 드물다. 그래서 분야마다 그 분야를 가르치는 학과의 누리집을 적어, 맞는 공지가 없어도 갈 곳이 있게 한다.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal
from unicodedata import normalize

from app.schemas.activity_kinds import ActivityKind, ActivityNotice, ActivityOffice
from app.schemas.campus_notices import CampusNotice
from app.services.campus_notices import NOTICE_WORDS
from app.services.localize import Lang, Phrasebook


# 갈래마다 보여 줄 공지의 최대 수.
MAX_NOTICES_PER_KIND = 3
# 이보다 오래전에 올라온 공지는 보여 주지 않는다. 게시판 맨 위에 고정된 글 가운데에는 일 년 넘은 모집 공지도 있다.
# 목록에는 마감일이 없어서 올라온 날로 어림한다.
MAX_AGE_DAYS = 60

# 부서 누리집을 열어 이름을 확인한 날. 학교 첫 화면(https://www.kumoh.ac.kr/ko/index.do)에 걸린 주소다.
CHECKED_ON = date(2026, 12, 28)


@dataclass(frozen=True)
class Kind:
    key: str
    label: str
    # 제목에 이 가운데 하나가 있으면 이 갈래의 공지로 본다. 영어는 소문자로 적는다.
    words: tuple[str, ...]
    # 담당 부서(분야는 그 분야를 가르치는 학과)의 이름과 누리집. 확인하지 못했으면 비운다.
    office: tuple[str, str] | None = None
    # 제목에 이 말이 있으면 다른 갈래의 공지로 본다.
    not_words: tuple[str, ...] = ()
    group: Literal["purpose", "field"] = "purpose"


# 순서가 곧 화면의 순서다. 앞의 셋은 요청에 이름이 나온 갈래다.
KINDS: tuple[Kind, ...] = (
    Kind("major", "전공 역량", (
        "경진대회", "공모전", "해커톤", "캡스톤", "공학교육", "소프트웨어", "인공지능", "반도체", "로봇", "코딩",
        "자격증", "실험실습", "전공역량",
    ), ("공학교육혁신센터", "https://abeek.kumoh.ac.kr/"), not_words=("창업",)),
    Kind("career", "진로 탐색", (
        "진로", "취업", "채용설명회", "직무", "면접", "자기소개서", "인턴", "현장실습", "일경험", "멘토링", "기업탐방",
        "일자리", "커리어",
    )),
    Kind("mind", "심리 안정", (
        "심리", "상담", "마음건강", "마음챙김", "정신건강", "스트레스", "명상", "힐링",
    ), ("학생상담센터", "https://consult.kumoh.ac.kr/")),
    Kind("learning", "학습 방법", (
        "학습법", "튜터링", "학습공동체", "스터디", "교수학습", "독서", "글쓰기", "학습역량",
    ), ("AX교수학습센터", "https://ctl.kumoh.ac.kr/")),
    Kind("startup", "창업", ("창업", "스타트업", "메이커", "시제품")),
    Kind("global", "외국어·국제", (
        "어학", "외국어", "영어", "토익", "toeic", "토플", "toefl", "교환학생", "해외", "국제교류", "글로벌",
    ), ("국제교류교육원", "https://iplec.kumoh.ac.kr/")),
    Kind("volunteer", "봉사", ("봉사", "서포터즈", "헌혈", "재능기부")),
    # 분야. 앞의 넷이 의견에 이름이 나온 분야다. 학과는 학교 첫 화면의 「학부(과)」 목록에 걸린 곳이고, 그 분야를 가르친다고
    # 학교가 소개한 곳이다(건축·토목·환경은 세 전공을 함께 소개하는 학부 안내 쪽). 2026-12-28에 모두 열어 이름을 확인했다.
    # 제목은 띄어쓰기를 없애고 견준다. 그래서 다른 말에 걸리는 짧은 낱말은 쓰지 않는다: 비전(비전공자), 로보(무료로보는),
    # 수소(접수소식), 광학(관광학과), 소재(본사소재), 방산(지방산업), 국방(전국방문), 영어 ai(train)와 sw(answer).
    Kind("chip", "반도체", (
        "반도체", "집적회로", "팹리스", "파운드리", "웨이퍼", "fpga", "디스플레이",
    ), ("반도체시스템전공", "https://see.kumoh.ac.kr/see/index.do"), group="field"),
    Kind("car", "자동차·모빌리티", (
        "자동차", "모빌리티", "전기차", "자율주행", "자작차", "미래차", "드론", "무인기",
    ), ("스마트모빌리티전공", "https://mobility.kumoh.ac.kr/smartmobility/index.do"), group="field",
        not_words=("자동차등록", "차량등록", "자동차출입", "자동차보험", "주차")),
    Kind("robot", "로보틱스", (
        "로봇", "로보틱스", "스마트팩토리", "스마트공장", "스마트제조", "공장자동화", "메카트로닉스",
    ), ("스마트모빌리티전공", "https://mobility.kumoh.ac.kr/smartmobility/index.do"), group="field", not_words=("로봇청소",)),
    Kind("vision", "비전·영상", (
        "컴퓨터비전", "머신비전", "비전ai", "비전인식", "비전검사", "영상처리", "영상인식", "이미지처리", "객체인식", "객체탐지",
        "증강현실", "가상현실",
    ), ("인공지능공학전공", "https://ai.kumoh.ac.kr/ai/index.do"), group="field"),
    Kind("ai", "인공지능·소프트웨어", (
        "인공지능", "머신러닝", "딥러닝", "생성형", "챗gpt", "빅데이터", "데이터분석", "소프트웨어", "코딩", "프로그래밍", "해커톤",
        "정보보안", "정보보호", "클라우드", "ai활용", "ai교육", "ai경진", "ai공모", "ai특강", "ai캠프", "sw중심", "sw교육", "sw경진",
    ), ("인공지능공학전공", "https://ai.kumoh.ac.kr/ai/index.do"), group="field", not_words=("정보보호교육", "개인정보보호")),
    Kind("energy", "이차전지·에너지", (
        "이차전지", "2차전지", "배터리", "에너지", "수소에너지", "수소연료", "연료전지", "태양광", "태양전지", "원자력", "탄소중립",
    ), ("화학공학전공", "https://che.kumoh.ac.kr/che/index.do"), group="field", not_words=("에너지절약", "에너지절감", "폐배터리")),
    Kind("material", "신소재·화학", (
        "신소재", "첨단소재", "고분자", "화학", "나노", "세라믹", "복합재료",
    ), ("신소재공학전공", "https://mse.kumoh.ac.kr/mse/index.do"), group="field", not_words=("화학물질",)),
    Kind("bio", "바이오·의료", (
        "바이오", "메디컬", "의공학", "의료기기", "헬스케어", "의료ai",
    ), ("바이오메디컬공학과", "https://medicalit.kumoh.ac.kr/medicalit/index.do"), group="field"),
    Kind("build", "건축·토목·환경", (
        "건축", "토목", "건설", "환경공학", "스마트시티", "도시재생", "수자원", "탄소중립",
    ), ("건축토목환경공학부", "https://www.kumoh.ac.kr/ko/sub02_01_03.do"), group="field", not_words=("건축물", "건설공사", "공사안내")),
    Kind("defense", "방위산업", (
        "방위산업", "첨단방산", "방산혁신", "방산기업", "방산분야", "방산업체", "국방기술", "국방과학", "국방ai",
    ), ("첨단방산공학전공", "https://edison.kumoh.ac.kr/edison/index.do"), group="field"),
)

# 사람을 모으는 글에 나오는 말. 이 말이 없으면(결과 안내, 운영 시간 변경 등) 고르지 않는다.
INVITING_WORDS = (
    "모집", "신청", "참가", "참여", "개최", "특강", "프로그램", "캠프", "설명회", "대회", "공모", "접수", "교육",
)
# 비교과 활동이 아닌 일에 쓰는 말. 이 말이 있으면 고르지 않는다("창업휴학", "근로장학생", "수강신청" 등).
OTHER_BUSINESS_WORDS = (
    "장학", "등록금", "수강", "휴학", "복학", "졸업", "전과", "편입", "다전공", "복수전공", "부전공", "융합전공", "연계전공", "전공배정",
    "교직원", "직원채용", "조교", "입찰", "대학원", "입주자",
)

# 갈래 이름의 번역. 게시판과 부서 이름은 공지 지도와 같은 표(NOTICE_WORDS)를 쓴다.
WORDS = Phrasebook({
    **NOTICE_WORDS.entries(),
    "전공 역량": ("Major skills", "专业能力"),
    "진로 탐색": ("Career exploration", "职业探索"),
    "심리 안정": ("Mental well-being", "心理健康"),
    "학습 방법": ("Study skills", "学习方法"),
    "창업": ("Startups", "创业"),
    "외국어·국제": ("Languages and exchange", "外语与国际交流"),
    "봉사": ("Volunteering", "志愿服务"),
    "반도체": ("Semiconductors", "半导体"),
    "자동차·모빌리티": ("Cars and mobility", "汽车与出行"),
    "로보틱스": ("Robotics", "机器人"),
    "비전·영상": ("Computer vision", "计算机视觉"),
    "인공지능·소프트웨어": ("AI and software", "人工智能与软件"),
    "이차전지·에너지": ("Batteries and energy", "电池与能源"),
    "신소재·화학": ("Materials and chemistry", "新材料与化学"),
    "바이오·의료": ("Biomedical", "生物医疗"),
    "건축·토목·환경": ("Architecture, civil, environment", "建筑·土木·环境"),
    "방위산업": ("Defense industry", "国防工业"),
    # 학과 이름의 영어는 학교 「학부(과)소개」와 영문 누리집에 적힌 것에서 앞의 「Department of」만 뺐다. 반도체시스템전공은 영문 이름을
    # 찾지 못해 이 서비스가 옮겼고, 중국어와 힌디어도 이 서비스가 옮겼다.
    "반도체시스템전공": ("Semiconductor Systems Engineering", "半导体系统工程专业"),
    "스마트모빌리티전공": ("Smart Mobility Engineering", "智能出行工程专业"),
    "인공지능공학전공": ("Artificial Intelligence Engineering", "人工智能工程专业"),
    "화학공학전공": ("Chemical Engineering", "化学工程专业"),
    "신소재공학전공": ("Materials Science and Engineering", "新材料工程专业"),
    "바이오메디컬공학과": ("Biomedical Engineering", "生物医学工程系"),
    "건축토목환경공학부": ("Architecture, Civil and Environmental Engineering", "建筑土木环境工程学部"),
    "첨단방산공학전공": ("Advanced Defense Engineering", "尖端国防工程专业"),
})


def _plain(title: str) -> str:
    """띄어쓰기를 없앤 소문자 제목. "현장 실습"과 "현장실습"을 같게 본다."""

    return "".join(normalize("NFKC", title).casefold().split())


def notices_for(kind: Kind, notices: Iterable[CampusNotice], today: date) -> list[CampusNotice]:
    """갈래에 맞는 공지를 새것부터 `MAX_NOTICES_PER_KIND`건까지 고른다."""

    oldest = today - timedelta(days=MAX_AGE_DAYS)
    found = []
    for notice in notices:
        if notice.posted_on < oldest:
            continue
        title = _plain(notice.title)
        # 「수강생 모집」은 수강신청 같은 학사 업무가 아니라 교육에 사람을 모으는 글이다.
        if any(word in title.replace("수강생", "") for word in (*OTHER_BUSINESS_WORDS, *kind.not_words)):
            continue
        if any(word in title for word in kind.words) and any(word in title for word in INVITING_WORDS):
            found.append(notice)
    # 같은 날 올라온 공지는 게시판 순서를 지킨다(정렬은 앞뒤 순서를 바꾸지 않는다).
    found.sort(key=lambda notice: notice.posted_on, reverse=True)
    return found[:MAX_NOTICES_PER_KIND]


def activity_kinds(
    notices: Iterable[CampusNotice], board_titles: dict[str, str], lang: Lang, today: date,
) -> list[ActivityKind]:
    """모든 갈래를 정한 순서로 돌려준다. 공지의 제목과 부서 이름은 학교 게시판에 적힌 한국어 그대로다."""

    listed = list(notices)
    return [
        ActivityKind(
            key=kind.key,
            group=kind.group,
            label=WORDS(kind.label, lang),
            office=None if kind.office is None else ActivityOffice(
                label=WORDS(kind.office[0], lang), url=kind.office[1], checked_on=CHECKED_ON),
            notices=[
                ActivityNotice(
                    id=notice.id, title=notice.title, url=notice.url,
                    board=WORDS(board_titles.get(notice.board, notice.board), lang),
                    writer=notice.writer, posted_on=notice.posted_on,
                )
                for notice in notices_for(kind, listed, today)
            ],
        )
        for kind in KINDS
    ]

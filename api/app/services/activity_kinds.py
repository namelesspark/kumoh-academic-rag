"""비교과 활동의 갈래와, 갈래마다 볼 곳(담당 부서 누리집과 학교 공지)을 고른다.

학생이 "전공 역량", "진로 탐색", "심리 안정"처럼 관심 있는 갈래를 정해 두면 화면이 그 갈래의 볼 곳을 앞에 보여 준다
(저장소 소유자 요청, 2026-12-27). 무엇을 골랐는지는 서버에 오지 않는다. 서버는 늘 모든 갈래를 돌려주고, 고르는 일은
학생의 브라우저 안에서만 한다. "심리 안정" 같은 선택은 남에게 알리고 싶지 않은 정보일 수 있기 때문이다.

갈래 이름은 이 서비스가 정한 것이고 학교의 공식 분류가 아니다. 프로그램 목록과 점수는 학교 비교과 시스템(BISKIT)에
있는데, 이 서버는 그 시스템과 이어져 있지 않다. 그래서 여기서는 다음 두 가지만 쓴다.

- 담당 부서의 누리집. 학교 첫 화면에 걸린 주소이고, 열어서 부서 이름을 확인한 곳만 적는다.
- 학교 공지 게시판의 제목. 갈래의 낱말이 있고, 사람을 모으는 글(모집·신청·특강 등)인 공지만 고른다.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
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
    # 담당 부서의 이름과 누리집. 확인하지 못했으면 비운다.
    office: tuple[str, str] | None = None
    # 제목에 이 말이 있으면 다른 갈래의 공지로 본다.
    not_words: tuple[str, ...] = ()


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
        if any(word in title for word in (*OTHER_BUSINESS_WORDS, *kind.not_words)):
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

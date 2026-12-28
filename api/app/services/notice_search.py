"""질문과 제목이 맞는 학교 공지를 고른다(공지 찾아 주기).

공지 목록에는 제목·분류·작성 부서·등록일·주소만 있고 본문은 없다(`services/campus_notices.py`).
그래서 여기서는 "이 질문과 같은 일을 다루는 공지가 목록에 있는가"만 본다. 공지의 내용으로 답하지
않고, AI에게 공지를 보여 주지도 않는다. 고른 공지는 화면이 답 아래에 제목·날짜·링크로만 보여 준다.

고르는 기준은 낱말이다. 틀린 공지를 보여 주는 것보다 아무것도 보여 주지 않는 쪽을 택한다.

1. 주제 낱말(`TOPICS`): 학생이 쓰는 말 → 공지 제목에 나오는 말. "기숙사"로 물어도 제목의 "생활관"을
   찾는다. "성적"처럼 다른 낱말 속에 흔히 들어가는 말(성적장학생, 성적표)은 제목의 낱말과 통째로
   같을 때만 맞는 것으로 본다.
2. 긴 낱말: 표에 없는 낱말이라도 네 글자 이상이 제목의 낱말 첫머리나 끝에 그대로 있으면 맞는 것으로
   본다("전입신고", "경진대회"). 띄어 쓴 두 낱말은 붙여서도 본다("관리 지침" → 관리지침). 짧은 낱말은
   우연히 겹치기 쉬워 표에 있는 것만 쓴다.
3. "신청", "안내", "신입생"처럼 어느 공지에나 나오는 말은 공지를 고르는 데 쓰지 않는다. 대상을 가리키는
   말(신입생, 복학생, 대학원 등)은 이미 고른 공지의 순서를 정할 때만 쓴다.

질문에서 맞은 것이 가장 많은 공지만 남기고 `MAX_RELATED`건까지 돌려준다. 그래서 "졸업사정"을 물으면
졸업사정 공지만 남고, 그런 공지가 없을 때만 다른 졸업 공지가 나온다.

남은 공지가 여럿이면 질문의 주제를 바로 다루는 공지를 앞에 둔다(`_focus`). 제목에 주제 낱말이 있어도 그
공지가 다른 일을 다루면 뒤로 간다: 기숙사를 물었을 때 "생활관 식당 근로장학생 모집"은 "생활관생 선발
안내" 뒤다. 순서만 바꾸고, 남길 공지를 더 줄이지는 않는다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import islice, zip_longest
from unicodedata import normalize

from app.schemas.campus_notices import CampusNotice
from app.services.hindi import one_spelling
from app.services.menu_questions import read_menu_question


MAX_RELATED = 3
# 질문에서 이 글자 수까지만 본다. 화면의 질문 칸보다 넉넉하다.
MAX_QUESTION_CHARS = 500
# 표에 없는 낱말은 이 글자 수부터 제목과 맞춰 본다.
MIN_LONG_WORD = 4

# 식당 공지의 제목에 나오는 말
_CAFETERIA = re.compile("식당|식단|학식|급식|배식|[조중석]식|아침밥")

_TOKEN = re.compile(r"\w+")


def _plain(text: str) -> str:
    # 가운뎃점으로 쓰는 "ㆍ"(U+318D, 정규화하면 U+119E)는 글자로 분류되어 앞뒤 낱말을 하나로 붙인다
    # ("휴학ㆍ복학"). 다른 가운뎃점처럼 낱말을 가르게 띄어 둔다.
    return normalize("NFKC", text).replace("\u119e", " ").casefold()


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(_TOKEN.findall(_plain(text)))


# ---------------------------------------------------------------------------
# 주제 낱말
# ---------------------------------------------------------------------------

# 학생이 쓰는 말 -> 공지 제목에서 찾을 말. 제목에서 찾을 말 앞의 기호:
#   (없음) 제목의 낱말 안 어디든. 띄어 쓴 제목("수강 신청")도 낱말 첫머리부터 이어 붙여 맞춘다.
#   "^"    제목의 낱말 첫머리에서만.
#   "="    제목의 낱말과 통째로 같을 때만.
#   "~"    대신 보여 줄 넓은 말. 앞의 말이 맞는 공지가 목록에 하나도 없을 때만 쓴다.
#          ("수강꾸러미"를 물었는데 그 공지가 없으면 수강신청 공지를 보여 준다.)
# 두 글자 열쇠는 질문 낱말의 첫머리에서만 찾는다("반복학습"의 "복학"을 줍지 않기 위해서다).
TOPICS: dict[str, tuple[str, ...]] = {
    # 학적
    "휴학": ("휴학",),
    "군휴학": ("휴학",),
    "일반휴학": ("휴학",),
    "질병휴학": ("휴학",),
    "육아휴학": ("휴학",),
    "창업휴학": ("휴학",),
    "복학": ("^복학",),
    "재입학": ("재입학",),
    "편입": ("^편입",),
    "전과": ("^전과",),
    "자퇴": ("^자퇴",),
    "제적": ("^제적",),
    "학칙": ("^학칙",),
    # 전공
    "복수전공": ("복수전공", "다전공"),
    "복전": ("복수전공", "다전공"),
    "다전공": ("복수전공", "다전공"),
    "부전공": ("부전공", "~다전공"),
    "융합전공": ("융합전공",),
    "연계전공": ("연계전공",),
    "전공배정": ("전공배정",),
    # 수업
    "수강신청": ("수강신청",),
    "수강정정": ("수강정정", "~수강신청"),
    "수강철회": ("수강철회", "수강포기", "~수강신청"),
    "수강포기": ("수강철회", "수강포기", "~수강신청"),
    "재수강": ("재수강",),
    "수강꾸러미": ("수강꾸러미", "장바구니", "~수강신청"),
    "장바구니": ("수강꾸러미", "장바구니"),
    "계절학기": ("계절학기", "계절수업"),
    "계절수업": ("계절학기", "계절수업"),
    "여름학기": ("계절학기", "계절수업"),
    "겨울학기": ("계절학기", "계절수업"),
    "공결": ("^공결",),
    "예비군": ("예비군", "~^공결"),
    "수업평가": ("수업평가", "강의평가"),
    "강의평가": ("수업평가", "강의평가"),
    "성적": ("=성적", "^성적확인", "^성적처리", "^성적공시", "^성적정정", "^성적이의", "^성적열람", "^성적입력"),
    "학사일정": ("학사일정",),
    # 졸업
    "졸업": ("졸업", "학위수여"),
    "조기졸업": ("조기졸업",),
    "졸업유예": ("졸업유예", "학위취득유예", "학사학위취득유예"),
    "졸업식": ("졸업식", "학위수여식"),
    "학위수여식": ("졸업식", "학위수여식"),
    "졸업논문": ("졸업논문",),
    "학위논문": ("학위논문",),
    # 등록·장학
    "등록금": ("등록금",),
    "장학": ("장학",),
    "장학금": ("장학",),
    "장학생": ("장학",),
    "국가장학금": ("국가장학", "~장학"),
    "국장": ("국가장학",),
    "성적장학금": ("성적장학", "성적우수장학", "~장학"),
    "근로장학": ("근로장학", "국가근로", "교내근로"),
    "국가근로": ("근로장학", "국가근로"),
    "교내근로": ("근로장학", "교내근로"),
    "근로": ("근로장학", "국가근로", "교내근로"),
    # 생활
    "기숙사": ("생활관", "기숙사"),
    "긱사": ("생활관", "기숙사"),
    "생활관": ("생활관", "기숙사"),
    "통학버스": ("통학버스", "셔틀버스", "스쿨버스"),
    "셔틀버스": ("통학버스", "셔틀버스", "스쿨버스"),
    "스쿨버스": ("통학버스", "셔틀버스", "스쿨버스"),
    "셔틀": ("통학버스", "셔틀버스", "스쿨버스"),
    "버스": ("버스",),
    "아침밥": ("아침밥", "조식"),
    "학생증": ("학생증",),
    "도서관": ("도서관",),
    "동아리": ("동아리",),
    "주차": ("^주차",),
    "증명서": ("증명서",),
    "예비군훈련": ("예비군",),
    "병역": ("^병역",),
    "신검": ("^병역판정",),
    "병역판정검사": ("^병역판정",),
    # 진로·활동
    "취업": ("취업",),
    "진로": ("^진로",),
    "창업": ("창업",),
    "현장실습": ("현장실습",),
    "인턴": ("인턴",),
    "봉사": ("봉사",),
    "사회봉사": ("봉사",),
    "비교과": ("비교과",),
    "마일리지": ("마일리지",),
    "특강": ("특강",),
    "공모전": ("공모전",),
    "교환학생": ("교환학생",),
    "어학연수": ("어학연수",),
    "토익": ("toeic", "토익"),
    "toeic": ("toeic", "토익"),
    "토플": ("toefl", "토플"),
    "toefl": ("toefl", "토플"),
    "설문": ("설문",),
}

# 열쇠로 시작하지만 다른 뜻인 낱말. 이 낱말에서는 그 열쇠를 찾지 않는다.
_OTHER_WORDS: dict[str, tuple[str, ...]] = {
    "장학": ("연장학기",),
    "전과": ("전과목",),
    "국장": ("국장님",),
    "제적": ("제적등본",),
}

# 영어·중국어·힌디어 질문의 말 -> `TOPICS`의 열쇠. 제목이 한국어라 한국어 낱말로 바꿔 찾는다.
# 영어와 힌디어는 낱말 첫머리에서 찾고(dorm → dormitory), 중국어는 글자가 이어져 있으면 된다.
FOREIGN_TOPICS: tuple[tuple[str, str], ...] = (
    ("leave of absence", "휴학"), ("return to school", "복학"), ("reinstatement", "복학"),
    ("readmission", "재입학"), ("re-admission", "재입학"),
    ("course registration", "수강신청"), ("class registration", "수강신청"), ("course enrollment", "수강신청"),
    ("course enrolment", "수강신청"), ("add/drop", "수강정정"),
    ("summer session", "계절학기"), ("winter session", "계절학기"), ("summer semester", "계절학기"),
    ("winter semester", "계절학기"), ("seasonal", "계절학기"),
    ("excused absence", "공결"), ("tuition", "등록금"), ("scholarship", "장학금"), ("work-study", "근로장학"),
    ("work study", "근로장학"), ("dorm", "기숙사"), ("residence hall", "기숙사"),
    ("shuttle", "통학버스"), ("school bus", "통학버스"), ("commuter bus", "통학버스"),
    ("graduation", "졸업"), ("double major", "복수전공"), ("minor", "부전공"),
    ("change of major", "전과"), ("change my major", "전과"), ("transfer", "편입"),
    ("career", "진로"), ("job", "취업"), ("employment", "취업"), ("internship", "인턴"),
    ("startup", "창업"), ("start-up", "창업"), ("entrepreneur", "창업"), ("volunteer", "봉사"),
    ("exchange student", "교환학생"), ("exchange program", "교환학생"), ("military", "병역"),
    ("toeic", "toeic"), ("toefl", "toefl"), ("certificate", "증명서"), ("student id", "학생증"),
    ("survey", "설문"), ("thesis", "학위논문"), ("dissertation", "학위논문"),
    ("休学", "휴학"), ("休學", "휴학"), ("复学", "복학"), ("復學", "복학"), ("再入学", "재입학"),
    ("选课", "수강신청"), ("選課", "수강신청"), ("课程注册", "수강신청"), ("季节学期", "계절학기"),
    ("暑期学期", "계절학기"), ("寒假学期", "계절학기"), ("公假", "공결"), ("学费", "등록금"), ("學費", "등록금"),
    ("奖学金", "장학금"), ("獎學金", "장학금"), ("勤工", "근로장학"), ("宿舍", "기숙사"),
    ("校车", "통학버스"), ("校車", "통학버스"), ("班车", "통학버스"), ("毕业", "졸업"), ("畢業", "졸업"),
    ("双专业", "복수전공"), ("雙專業", "복수전공"), ("辅修", "부전공"), ("转专业", "전과"), ("轉專業", "전과"),
    ("插班", "편입"), ("就业", "취업"), ("就業", "취업"), ("实习", "인턴"), ("创业", "창업"), ("創業", "창업"),
    ("志愿", "봉사"), ("志願", "봉사"), ("交换生", "교환학생"), ("交換生", "교환학생"), ("兵役", "병역"),
    ("托业", "toeic"), ("托福", "toefl"), ("证明", "증명서"), ("證明", "증명서"), ("学生证", "학생증"),
    ("问卷", "설문"), ("论文", "학위논문"), ("論文", "학위논문"),
    ("पढ़ाई से छुट्टी", "휴학"), ("अध्ययन अवकाश", "휴학"), ("लीव", "휴학"), ("छुट्टी लेनी", "휴학"), ("पढ़ाई पर वाप", "복학"),
    ("वापस पढ़ाई", "복학"), ("फिर से पढ़ाई", "복학"), ("पढ़ाई फिर", "복학"), ("छुट्टी के बाद वाप", "복학"), ("वापसी का आवेदन", "복학"),
    ("दोबारा प्रवेश", "재입학"), ("पुनः प्रवेश", "재입학"),
    ("कोर्स रजिस्ट्रेशन", "수강신청"), ("कोर्स का रजिस्ट्रेशन", "수강신청"), ("कोर्स पंजीकरण", "수강신청"), ("कोर्स का पंजीकरण", "수강신청"),
    ("ऐड-ड्रॉप", "수강정정"), ("ऐड ड्रॉप", "수강정정"), ("एड-ड्रॉप", "수강정정"), ("एड ड्रॉप", "수강정정"),
    ("समर सेमेस्टर", "계절학기"), ("विंटर सेमेस्टर", "계절학기"), ("समर सेशन", "계절학기"), ("विंटर सेशन", "계절학기"),
    ("ट्यूशन", "등록금"), ("फ़ीस", "등록금"), ("छात्रवृत्ति", "장학금"), ("स्कॉलरशिप", "장학금"),
    ("वर्क स्टडी", "근로장학"), ("वर्क-स्टडी", "근로장학"), ("छात्रावास", "기숙사"), ("हॉस्टल", "기숙사"), ("डॉर्म", "기숙사"), ("डॉरमे", "기숙사"),
    ("शटल", "통학버스"), ("स्कूल बस", "통학버스"), ("कॉलेज बस", "통학버스"), ("कॉलेज की बस", "통학버스"), ("यूनिवर्सिटी बस", "통학버스"), ("यूनिवर्सिटी की बस", "통학버스"),
    ("कैंपस बस", "통학버스"), ("विश्वविद्यालय की बस", "통학버스"), ("बस का टाइम", "통학버스"), ("बस का समय", "통학버스"),
    ("ग्रेजुएशन", "졸업"), ("ग्रेजुएट हो", "졸업"), ("दीक्षांत", "졸업식"),
    ("डबल मेजर", "복수전공"), ("माइनर", "부전공"), ("मेजर बदल", "전과"), ("मेजर कैसे बदल", "전과"), ("विभाग बदल", "전과"),
    ("डिपार्टमेंट बदल", "전과"), ("ब्रांच बदल", "전과"), ("मेजर चेंज", "전과"), ("डिपार्टमेंट चेंज", "전과"), ("ब्रांच चेंज", "전과"), ("ट्रांसफ़र", "편입"),
    ("करियर", "진로"), ("कैरियर", "진로"), ("नौकरी", "취업"), ("जॉब", "취업"), ("रोज़गार", "취업"), ("प्लेसमेंट", "취업"), ("इंटर्न", "인턴"),
    ("स्टार्टअप", "창업"), ("स्टार्ट-अप", "창업"), ("उद्यमिता", "창업"), ("स्वयंसेवा", "봉사"), ("वॉलंटियर", "봉사"), ("समाज सेवा", "봉사"),
    ("एक्सचेंज", "교환학생"), ("सैन्य सेवा", "병역"), ("फ़ौज", "병역"), ("रिज़र्व फ़ोर्स", "예비군"), ("रिज़र्व बल", "예비군"),
    ("पुस्तकालय", "도서관"), ("लाइब्रेरी", "도서관"), ("क्लब", "동아리"), ("टोइक", "toeic"), ("टोफेल", "toefl"),
    ("प्रमाणपत्र", "증명서"), ("प्रमाण पत्र", "증명서"), ("प्रमाण-पत्र", "증명서"), ("सर्टिफिकेट", "증명서"),
    ("छात्र पहचान पत्र", "학생증"), ("स्टूडेंट आईडी", "학생증"), ("छात्र आईडी", "학생증"), ("सर्वेक्षण", "설문"), ("सर्वे", "설문"), ("थीसिस", "학위논문"),
)

# 대상을 가리키는 말. 이 말만으로는 공지를 고르지 않고, 고른 공지의 순서를 정할 때만 쓴다.
AUDIENCES: dict[str, tuple[str, ...]] = {
    "신입생": ("신입생", "신입학"),
    "새내기": ("신입생", "신입학"),
    "재학생": ("재학생",),
    "복학생": ("복학생",),
    "편입생": ("편입생", "편입학"),
    "대학원": ("대학원",),
    "외국인": ("외국인", "유학생", "international"),
    "유학생": ("외국인", "유학생", "international"),
}
_FOREIGN_AUDIENCES: tuple[tuple[str, str], ...] = (
    ("freshman", "신입생"), ("freshmen", "신입생"), ("new student", "신입생"), ("graduate school", "대학원"),
    ("graduate student", "대학원"), ("international", "외국인"), ("foreign", "외국인"),
    ("新生", "신입생"), ("研究生", "대학원"), ("留学生", "외국인"), ("外国", "외국인"),
    ("फ़्रेशर", "신입생"), ("नए छात्र", "신입생"), ("ग्रेजुएट स्कूल", "대학원"), ("स्नातकोत्तर", "대학원"), ("मास्टर्स", "대학원"), ("पीएचडी", "대학원"), ("इंटरनेशनल", "외국인"), ("विदेशी", "외국인"), ("अंतरराष्ट्रीय", "외국인"),
)

# 표에 없는 긴 낱말로 맞출 때 쓰지 않는 말. 어느 공지에나 나오거나, 공지의 주제가 아니다.
_COMMON_WORDS = frozenset({
    "프로그램", "홈페이지", "유의사항", "주요사항", "공지사항", "안내사항", "변경사항", "제출서류", "신청기간",
    "신청방법", "신청서류", "모집공고", "모집안내", "선발공고", "선발안내", "추가모집", "참여안내",
    "금오공대", "금오공과대학교", "국립금오공과대학교", "우리학교", "대학생활", "학교생활",
    "이번학기", "다음학기", "지난학기", "학년도", "재학생들", "신입생들", "대학원생", "학부생들",
})


@dataclass(frozen=True)
class _Title:
    """제목 하나를 맞춰 보기 좋게 쪼갠 것."""

    tokens: tuple[str, ...]
    # 낱말을 붙여 쓴 글과, 그 글에서 각 낱말이 시작하는 자리(낱말 순서대로).
    joined: str
    offsets: tuple[int, ...]
    # 낱말이 시작하는 자리와 끝나는 자리의 모음.
    starts: frozenset[int]
    ends: frozenset[int]


def _title(text: str) -> _Title:
    tokens = _tokens(text)
    offsets, ends, position = [], set(), 0
    for token in tokens:
        offsets.append(position)
        position += len(token)
        ends.add(position)
    return _Title(
        tokens=tokens, joined="".join(tokens), offsets=tuple(offsets), starts=frozenset(offsets), ends=frozenset(ends)
    )


def _spans(text: str, needle: str) -> Iterable[int]:
    start = text.find(needle)
    while start >= 0:
        yield start
        start = text.find(needle, start + 1)


# 사람을 가리키는 낱말. "복학생 대상 …"은 복학 공지가 아니므로, 이 낱말로는 그 주제를 맞추지 않는다.
_PEOPLE = ("휴학생", "복학생", "졸업생", "편입생")


def _at(title: _Title, index: int, needle: str) -> int:
    """제목의 `index`번째 낱말에서 `needle`이 맞으면 그 말이 끝난 다음 낱말의 번호, 아니면 0.

    앞의 기호(`^`, `=`)는 `TOPICS`의 설명을 따른다.
    """

    token = title.tokens[index]
    if needle.startswith("="):
        return index + 1 if needle[1:] == token else 0
    word = needle.lstrip("^")
    if any(person.startswith(word) and person in token for person in _PEOPLE):
        return 0
    if token.startswith(_OTHER_WORDS.get(word, ("\0",))):
        return 0
    # 낱말 첫머리에서 시작해 다음 낱말로 이어지거나(띄어 쓴 제목), 낱말 하나 안에 있다.
    if title.joined.startswith(word, title.offsets[index]):
        end, length = index, 0
        while length < len(word):
            length += len(title.tokens[end])
            end += 1
        return end
    return index + 1 if not needle.startswith("^") and word in token else 0


def _has(title: _Title, needle: str) -> bool:
    """제목에 `needle`이 있는지."""

    return any(_at(title, index, needle) for index in range(len(title.tokens)))


def _has_long_word(title: _Title, word: str) -> bool:
    """표에 없는 긴 낱말이 제목 낱말의 첫머리나 끝에 그대로 있는지."""

    return any(
        start in title.starts or start + len(word) in title.ends for start in _spans(title.joined, word)
    )


# ---------------------------------------------------------------------------
# 질문 읽기
# ---------------------------------------------------------------------------

# 공지가 하는 일을 가리키는 말. 주제가 아니어서, 두 낱말을 붙여 볼 때 이 말이 낀 짝은 쓰지 않는다
# ("프로그램 신청"을 붙인 "프로그램신청"으로 아무 프로그램 공지나 고르지 않는다).
_ACT_WORDS = (
    "신청", "안내", "모집", "선발", "제출", "확인", "기간", "일정", "방법", "변경", "공고", "결과", "대상",
    "참여", "지원", "운영", "접수", "발급", "납부", "조회", "문의", "관련", "공지", "알림", "실시", "시행", "개최",
    "프로그램", "추가",
)


@dataclass(frozen=True)
class _Question:
    # 질문에서 찾은 주제 열쇠(`TOPICS`).
    topics: tuple[str, ...]
    # 대상을 가리키는 말(`AUDIENCES`의 열쇠).
    audiences: tuple[str, ...]
    # 표에 없는 긴 낱말의 후보. 묶음 하나가 질문의 낱말 하나(또는 붙여 본 두 낱말)이고, 그 안은 긴 것부터
    # 놓은 앞부분들이다("통학버스는" → 통학버스는, 통학버스).
    long_words: tuple[tuple[str, ...], ...]
    # 질문의 낱말 전부. 고른 공지의 순서를 정할 때 제목과 겹치는 낱말을 센다.
    words: tuple[str, ...]


def _found_keys(tokens: Sequence[str], keys: Iterable[str]) -> list[tuple[int, int, str]]:
    """질문 낱말에서 찾은 열쇠와 그 자리 (낱말 번호, 낱말 안 시작 자리, 열쇠)."""

    joined_from = ["".join(tokens[index:index + 4]) for index in range(len(tokens))]
    found = []
    for key in keys:
        for index, token in enumerate(tokens):
            # 사람을 가리키는 낱말("복학생")과 다른 뜻의 낱말("전과목")에서는 그 열쇠를 찾지 않는다.
            if token.startswith(_OTHER_WORDS.get(key, ("\0",))) or any(
                person.startswith(key) and token.startswith(person) for person in _PEOPLE
            ):
                continue
            # 낱말 첫머리에서 시작해 다음 낱말로 이어지는 꼴도 찾는다("수강 신청" → 수강신청).
            if joined_from[index].startswith(key):
                found.append((index, 0, key))
            elif len(key) > 2 and key in token:
                found.append((index, token.find(key), key))
    return found


def _prefixes(word: str, shortest: int) -> tuple[str, ...]:
    """낱말의 앞부분들. 긴 것부터 `shortest`글자까지이고, 흔한 말은 뺀다."""

    sizes = range(len(word), max(shortest, MIN_LONG_WORD) - 1, -1)
    return tuple(word[:size] for size in sizes if word[:size] not in _COMMON_WORDS)


def _read(question: str) -> _Question:
    text = _plain(question)[:MAX_QUESTION_CHARS]
    tokens = _tokens(text)

    # 같은 자리의 열쇠는 긴 것만 쓴다("근로장학"이 있으면 "근로"는 뺀다). 더 긴 열쇠 속에 통째로 든
    # 열쇠도 뺀다("성적장학금" 속의 "성적", "국가장학금" 속의 "장학금").
    covered: list[tuple[int, int, int, str]] = []
    for index, start, key in sorted(_found_keys(tokens, TOPICS), key=lambda item: -len(item[2])):
        end = start + len(key)
        if not any(index == other[0] and other[1] <= start and end <= other[2] for other in covered):
            covered.append((index, start, end, key))
    covered.sort()
    topics = [key for *_, key in covered]
    topics += [key for phrase, key in FOREIGN_TOPICS if _foreign_has(text, phrase)]

    audiences = [key for key in AUDIENCES if any(token.startswith(key) for token in tokens)]
    audiences += [key for phrase, key in _FOREIGN_AUDIENCES if _foreign_has(text, phrase)]

    def plain_word(token: str) -> bool:
        """주제를 담을 수 있는 낱말인지. 로마자 낱말, 대상·사람을 가리키는 말은 아니다."""

        return not token.isascii() and not token.startswith((*AUDIENCES, *_PEOPLE))

    long_words = []
    for index, token in enumerate(tokens):
        if not plain_word(token):
            continue
        # 열쇠가 든 낱말은 열쇠보다 긴 앞부분만 본다("졸업사정"은 보고, 열쇠와 같은 "졸업"은 보지 않는다).
        shortest = max((max(end, end - start + 1) for at, start, end, _ in covered if at == index), default=0)
        group = _prefixes(token, shortest)
        if group:
            long_words.append(group)
        # 띄어 쓴 두 낱말을 붙여서도 본다. 이미 열쇠로 이어 읽은 짝("수강 신청")과 하는 일을 가리키는 말이
        # 낀 짝은 빼고, 붙인 글이 앞 낱말보다 두 글자는 길어야 한다.
        after = tokens[index + 1] if index + 1 < len(tokens) else ""
        spans = any(at == index and start == 0 and end > len(token) for at, start, end, _ in covered)
        if len(token) >= 2 and len(after) >= 2 and plain_word(after) and not spans:
            if not token.startswith(_ACT_WORDS) and not after.startswith(_ACT_WORDS):
                group = _prefixes(token + after, len(token) + 2)
                if group:
                    long_words.append(group)

    return _Question(
        topics=tuple(dict.fromkeys(topics)),
        audiences=tuple(dict.fromkeys(audiences)),
        long_words=tuple(long_words),
        words=tuple(dict.fromkeys(token for token in tokens if len(token) >= 2)),
    )


def _foreign_has(text: str, phrase: str) -> bool:
    if phrase.isascii():
        return re.search(rf"(?<![a-z]){re.escape(phrase)}", text) is not None
    if "\u0900" <= phrase[0] <= "\u097f":  # 힌디어(데바나가리 글자)
        # 짧은 두 낱말은 통째로 같을 때만 맞춘다. सर्वे(설문)는 이름 सर्वेश의, लीव(휴학)는 लीवर(지렛대·간)의 첫머리이기도 하다.
        end = r"(?![\u0900-\u097f])" if phrase in ("सर्वे", "लीव") else ""
        return re.search(rf"(?<![\u0900-\u097f]){re.escape(one_spelling(phrase))}{end}", one_spelling(text)) is not None
    return phrase in text


# ---------------------------------------------------------------------------
# 고르기
# ---------------------------------------------------------------------------

# 질문 낱말 뒤에 붙은 조사·어미로 봐줄 글자 수("추천서를"의 "를", "신청하고"의 "하고").
_MAX_ENDING = 3


def _shared_words(question: _Question, title: _Title) -> int:
    """질문 낱말 가운데 제목의 낱말과 같은 것의 수. 조사가 붙은 낱말은 앞부분이 같으면 센다."""

    names = {token for token in title.tokens if len(token) >= 2}
    return sum(
        1 for word in question.words
        if any(word[:size] in names for size in range(len(word), max(1, len(word) - _MAX_ENDING - 1), -1))
    )


# ---------------------------------------------------------------------------
# 순서: 질문의 주제를 바로 다루는 공지 먼저
# ---------------------------------------------------------------------------

# 한 공지가 함께 다루곤 하는 주제의 묶음(`TOPICS`의 열쇠. 제목에서 찾는 말이 같은 열쇠는 하나만 적는다).
# 여기 없는 열쇠는 저 혼자 한 묶음이다. 한 묶음 안의 주제가 제목에 같이 있으면 한 일을 다루는 공지로 보고
# ("휴학·복학 신청 안내", "계절수업 수강신청 안내"), 다른 묶음의 주제가 있으면 다른 일도 다루는 공지로 본다.
# 한 주제의 말이 다른 주제의 말 속에 들어 있으면(졸업 ⊂ 조기졸업, 버스 ⊂ 통학버스) 한 묶음에 둔다.
# 장학과 근로장학은 일부러 갈랐다: 장학금을 물은 사람에게 근로장학생 모집은 다른 일이다.
_TOGETHER: tuple[tuple[str, ...], ...] = (
    ("휴학", "복학"),
    ("복수전공", "부전공", "융합전공", "연계전공"),
    ("수강신청", "수강정정", "수강철회", "수강꾸러미", "재수강", "계절학기"),
    ("공결", "예비군", "예비군훈련"),
    ("졸업", "조기졸업", "졸업유예", "졸업식", "졸업논문", "학위논문"),
    ("장학", "국가장학금", "성적장학금"),
    ("근로장학", "국가근로", "교내근로"),
    ("통학버스", "버스"),
    ("병역", "신검"),
    ("취업", "진로"),
    ("현장실습", "인턴"),
    ("비교과", "마일리지"),
    ("토익", "토플"),
)
# 행사의 꼴을 가리키는 주제. 어느 주제에나 붙으므로("취업 특강", "봉사 수기 공모전") 다른 주제로 세지 않는다.
_EVENTS = ("특강", "공모전", "설문")


def _own_words(key: str) -> tuple[str, ...]:
    """주제가 제목에서 찾는 제 말. 넓은 말(`~`)은 뺀다."""

    return tuple(needle for needle in TOPICS[key] if not needle.startswith("~"))


def _topic_groups() -> tuple[dict[str, int], tuple[tuple[str, int], ...]]:
    """(열쇠 → 묶음 번호, (제목에서 찾는 말, 묶음 번호)의 목록). 행사의 꼴은 묶음 번호가 음수다."""

    numbers: dict[tuple[str, ...], int] = {}
    for number, keys in enumerate(_TOGETHER, start=1):
        for key in keys:
            numbers[_own_words(key)] = number
    for number, key in enumerate(_EVENTS, start=1):
        numbers[_own_words(key)] = -number
    for key in TOPICS:
        numbers.setdefault(_own_words(key), len(_TOGETHER) + len(numbers) + 1)
    by_key = {key: numbers[_own_words(key)] for key in TOPICS}
    return by_key, tuple(dict.fromkeys((word, number) for words, number in numbers.items() for word in words))


_GROUP_OF, _GROUP_WORDS = _topic_groups()


def _is_act(token: str) -> bool:
    """제목의 낱말이 「하는 일」을 가리키는지. "신청기간"처럼 그 말로 시작하거나, 두 글자 이하의 말 뒤에 붙은 꼴이다
    ("분할납부", "입사신청"). 앞말이 더 길면 그 앞말이 따로 다루는 것이다("출석인정신청")."""

    return token.startswith(_ACT_WORDS) or any(
        token.endswith(act) and len(token) - len(act) <= 2 for act in _ACT_WORDS
    )


def _focus(question: _Question, title: _Title, asked: frozenset[int]) -> int:
    """제목이 질문의 주제를 얼마나 바로 다루는지. 클수록 앞에 온다.

    2  주제 낱말 바로 뒤에 「하는 일」이 오거나 제목이 거기서 끝난다: "생활관생 선발 안내", "휴학·복학 신청 안내".
    1  그렇지는 않지만 다른 주제도 없다: "연구자생활관 입주자 신청 안내", "장학생 대상 기업탐방 모집".
    0  질문이 묻지 않은 주제가 있고, 물은 주제는 그 주제를 꾸미는 말로만 나온다:
       기숙사를 물었을 때 "생활관 식당 근로장학생 모집", 계절학기를 물었을 때 "통학버스 계절학기 운행 안내".

    `asked`는 질문이 물은 주제의 묶음이다. 주제 없이 긴 낱말로만 맞춘 질문은 모두 1이다.
    """

    if not asked:
        return 1
    count = len(title.tokens)
    mine, theirs, event = [0] * count, [False] * count, [False] * count
    for index in range(count):
        ours, others = [], []
        for word, group in _GROUP_WORDS:
            end = _at(title, index, word)
            if not end:
                continue
            if group in asked:
                ours.append(word.lstrip("^="))
                mine[index] = max(mine[index], end)
            elif group < 0:
                event[index] = True
            else:
                others.append(word.lstrip("^="))
        if ours and others:
            # 한 낱말에 두 주제가 겹쳤다. 다른 주제의 말이 물은 말 속에 든 것이면("근로장학생"의 "장학") 물은
            # 주제의 낱말이고, 아니면(장학금을 물었는데 "근로장학생") 다른 주제의 낱말이다.
            if all(any(other in own for own in ours) for other in others):
                others = []
            else:
                mine[index] = 0
        theirs[index] = bool(others)

    said = {
        word[:size] for word in question.words for size in range(len(word), max(1, len(word) - _MAX_ENDING - 1), -1)
    }

    def act_follows(after: int) -> bool:
        """`after`번째 낱말부터 보아, 다른 말이 끼기 전에 「하는 일」이 오거나 제목이 끝나는지."""

        for at in range(after, count):
            token = title.tokens[at]
            if theirs[at]:
                return False
            # 숫자로 시작하는 낱말("2차"), "및", 질문에 있는 낱말은 건너뛴다.
            if token[0].isdigit() or token == "및" or token in said:
                continue
            # "장학생 대상 기업탐방"의 "대상"은 하는 일이 아니다. 앞 낱말이 주제가 아니라 볼 사람이라는 뜻이다.
            return event[at] or (token != "대상" and _is_act(token))
        return True

    if any(mine[index] and act_follows(mine[index]) for index in range(count)):
        return 2
    return 0 if any(theirs) else 1


def _topic_hits(needles: Sequence[str], titles: Sequence[_Title]) -> frozenset[int]:
    """주제 하나가 맞는 제목의 번호. 제 말이 맞는 제목이 없을 때만 넓은 말(`~`)로 찾는다."""

    for wide in (False, True):
        words = [needle.lstrip("~") for needle in needles if needle.startswith("~") == wide]
        hits = frozenset(
            index for index, title in enumerate(titles) if any(_has(title, word) for word in words)
        )
        if hits:
            return hits
    return frozenset()


def related_notices(
    question: str, notices: Iterable[CampusNotice], *, limit: int = MAX_RELATED
) -> list[CampusNotice]:
    """질문과 제목이 맞는 공지를 `limit`건까지 돌려준다. 맞는 것이 없으면 빈 목록이다.

    맞은 것(주제와 긴 낱말)이 가장 많은 공지만 남긴다. 그 안의 순서는 이렇다.

    1. 다른 일을 다루는 공지(`_focus`가 0)는 뒤로 간다.
    2. 질문이 말한 대상(신입생 등)이 제목에 있는 공지.
    3. 주제 낱말 바로 뒤에 신청·선발·모집 같은 말이 오는 공지(`_focus`가 2).
    4. 질문의 주제 낱말이 제목에 그대로 있는 공지.
    5. 질문과 같은 낱말이 제목에 더 많은 공지.
    6. 새 공지.

    질문이 물은 것이 둘 이상인데 공지마다 맞은 것이 다르면, 한쪽이 칸을 다 차지하지 않게 번갈아 놓는다.
    """

    read = _read(question)
    if not read.topics and not read.long_words:
        return []

    found = list(notices)
    if read_menu_question(question) is not None:
        # 「내일 기숙사 저녁 뭐야?」의 기숙사는 식당을 가리킨다. 생활관생 선발 공지는 맞지 않는다.
        found = [notice for notice in found if _CAFETERIA.search(notice.title)]
    titles = [_title(notice.title) for notice in found]
    # 열쇠가 달라도 제목에서 찾는 말이 같으면 한 주제다("기숙사 생활관"은 하나로 센다).
    by_topic = [_topic_hits(needles, titles) for needles in dict.fromkeys(TOPICS[key] for key in read.topics)]
    by_word = [
        frozenset(index for index, title in enumerate(titles) if any(_has_long_word(title, word) for word in words))
        for words in read.long_words
    ]
    # (맞은 것의 수, 그 가운데 주제의 수). 수가 같으면 표의 주제로 맞은 공지가 긴 낱말로만 맞은 공지를 앞선다.
    matched = [
        (sum(index in group for group in (*by_topic, *by_word)), sum(index in group for group in by_topic))
        for index in range(len(found))
    ]
    best = max(matched, default=(0, 0))
    if not best[0]:
        return []

    asked = frozenset(_GROUP_OF[key] for key in read.topics)

    def order(index: int) -> tuple:
        title = titles[index]
        focus = _focus(read, title, asked)
        audiences = sum(
            1 for key in read.audiences if any(_has(title, needle) for needle in AUDIENCES[key])
        )
        # 주제 낱말이 제목에 그대로 있는 공지가 다른 말로 맞은 공지를 앞선다("기숙사"를 물으면 "기숙사"라고 쓴 제목).
        named = sum(1 for key in read.topics if key in title.joined)
        return focus > 0, audiences, focus, named, _shared_words(read, title), found[index].posted_on, -index

    kept = sorted((index for index, count in enumerate(matched) if count == best), key=order, reverse=True)
    # 맞은 것이 같은 공지끼리 줄을 세우고("마일리지 장학금"이면 마일리지 공지의 줄과 장학금 공지의 줄),
    # 줄마다 하나씩 번갈아 꺼낸다. 줄이 하나면 위의 순서 그대로다.
    lanes: dict[tuple[bool, ...], list[int]] = {}
    for index in kept:
        lanes.setdefault(tuple(index in group for group in (*by_topic, *by_word)), []).append(index)
    turns = (index for turn in zip_longest(*lanes.values()) for index in turn if index is not None)
    return [found[index] for index in islice(turns, limit)]

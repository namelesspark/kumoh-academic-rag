"""검색기가 고른 후보 가운데 질문의 핵심 낱말이 실제로 든 조각만 남긴다.

검색기는 글자 두 개만 겹쳐도 후보를 낸다. 여기서는 그 후보를 순위대로 다시 읽고,
질문의 핵심 낱말이 본문에 모두 있는 조각만 통과시킨다. 통과한 조각이 없으면 빈
목록을 돌려주어 답변 쪽이 기존 보류 문구를 내게 한다. 규칙은 `api/docs/PROMPTING.md`의
「근거 판정」 절에 적혀 있다.
"""

import re
from collections.abc import Callable, Sequence
from typing import Protocol, TypeVar
from unicodedata import normalize

from app.services.graduation_words import (
    FINISHING_IN_THE_SEASON,
    REVIEWED,
    asks_to_finish,
    finishes_in_the_vacation,
    graduation_terms,
    has_semesters_left,
    list_article_test,
    lost_topics,
    needed_in_the_season,
    semester_terms,
)
from app.services.retake_question import retake_terms


class JudgedChunk(Protocol):
    @property
    def text(self) -> str: ...

    @property
    def article_path(self) -> str: ...


class JudgedHit(Protocol):
    @property
    def chunk(self) -> JudgedChunk: ...


Hit = TypeVar("Hit", bound=JudgedHit)

_ARTICLE_NUMBER = re.compile(r"제[0-9]+조(?:의[0-9]+)?")
_WORD = re.compile(r"\w+")

# 낱말 끝에서 한 번만 뗀다. 긴 조사가 짧은 조사보다 먼저 맞도록 길이순으로 둔다.
_PARTICLES = tuple(sorted(
    (
        "에서는", "에서도", "까지는", "부터는", "으로는", "에게는",
        "에서", "에게", "한테", "까지", "부터", "으로", "보다", "처럼", "마다",
        "에는", "에도", "로는", "이나", "이란",
        "은", "는", "이", "가", "을", "를", "의", "에", "도", "만", "와", "과", "로", "께",
    ),
    key=len,
    reverse=True,
))
# 이 글자로 시작하는 낱말은 묻거나 청하는 말이어서 주제를 담지 않는다.
_ASKING_PREFIXES = (
    "누가", "누구", "언제", "어디", "무엇", "무슨", "뭐", "뭔",
    "어떻", "어떤", "어느", "얼마", "며칠",
    "알려", "가르쳐", "설명해", "궁금",
)
# 이 어미로 끝나는 낱말은 물음이나 요청을 맺는 서술어로 본다.
_ASKING_ENDINGS = (
    "나요", "가요", "까요", "니까", "는지", "을까", "할까", "될까", "일까",
    "어요", "아요", "해요", "돼요", "되요", "예요", "에요", "세요", "지요", "죠", "줘요", "줘",
)
# 위 가운데 이름말에 바로 붙는 끝말. 낱말을 통째로 버리면 「졸업돼요?」의 졸업, 「유학생이에요」의 유학생이 검색어에서 사라진다.
_POLITE_ENDINGS = tuple(sorted(
    (
        "이에요", "이예요", "예요", "인가요", "입니까", "이지요", "이죠",
        "해요", "하죠", "할까", "할까요", "돼요", "되요", "되죠", "될까", "될까요",
    ),
    key=len,
    reverse=True,
))
# 끝말만 떼고 남길 이름말. 학적과 신분처럼 무엇을 묻는지 말해 주는 말이다. 다른 말은 예전처럼 통째로 버린다. 모두 남기면
# 「휴학은 어떻게 신청해요?」의 신청이 수강신청을 적은 조를 끌어온다.
_POLITE_NOUNS = (
    "졸업", "조기졸업", "수료", "휴학", "복학", "자퇴", "제적", "퇴학", "유급", "전과", "편입", "재입학", "재수강", "학사경고", "결석", "공결",
    "유학생", "편입생", "휴학생", "복학생", "신입생", "졸업생", "복수전공", "부전공", "폐강", "환불", "면제", "유예", "상대평가", "절대평가",
)
_MIN_WORD_LENGTH = 2
# 주제 낱말 뒤에 붙어 조건·의무·물음을 맺는 어미. '졸업하려면'의 '하려면'처럼 떼고 남은
# 앞부분을 주제로 쓴다. 긴 어미가 짧은 어미보다 먼저 맞도록 길이순으로 둔다.
_PREDICATE_ENDINGS = tuple(sorted(
    (
        "하려면", "되려면", "받으려면", "하려고",
        "해야", "돼야", "되어야", "하면", "되면",
        "하나요", "되나요", "있나요", "없나요", "할",
        # 반말과 이어 말하는 꼴. '-한', '-했'은 '재학연한', '제한'을 깎으므로 넣지 않는다.
        "있어", "없어", "하나", "되나", "하고", "해서", "해도", "하기", "하다가", "하러", "하는지",
        "하는", "하는데", "했는데", "하려는데", "한다고", "되는", "되는데", "됐는데", "돼", "해", "받으면", "받고",
    ),
    key=len,
    reverse=True,
))
# 질문 낱말 -> 규정이 같은 뜻으로 쓰는 낱말. 방향이 있고, 동의어의 동의어로 이어 넓히지 않는다.
# 검색 질의와 AI 후보 판정에만 쓰고, 엄격한 근거 판정(`is_supported`)에는 쓰지 않는다.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "계절학기": ("계절수업",),
    "여름학기": ("계절수업",),
    "겨울학기": ("계절수업",),
    "군대": ("군입대", "병역", "군복무"),
    "입대": ("군입대", "병역"),
    "군휴학": ("군입대휴학",),
    "학고": ("학사경고",),
    "커닝": ("부정행위",),
    "컨닝": ("부정행위",),
    "환불": ("반환",),
    "분납": ("분할",),
    "온라인": ("원격수업",),
    "비대면": ("원격수업",),
    "인강": ("원격수업",),
    "병결": ("공결",),
    "예비군": ("공결",),
    "재시험": ("추가시험",),
    "수강정정": ("수강신청", "변경"),
    "수강변경": ("수강신청", "변경"),
    "이의신청": ("정정",),
    "자퇴": ("퇴학",),
    "조건": ("자격", "요건"),
    "졸업시험": ("졸업전공시험",),
    "졸업유예": ("학사학위취득유예",),
    "졸논": ("졸업논문",),
    "조졸": ("조기졸업",),
    "졸유": ("학사학위취득유예",),
    "사봉": ("사회봉사",),
    "전필": ("전공필수",),
    "교필": ("교양필수",),
    "복전": ("복수전공",),
    "이중전공": ("복수전공",),
    "제2전공": ("복수전공",),
    "다전공": ("복수전공",),
    "부전": ("부전공",),
    "재학증명서": ("증명서",),
    "성적증명서": ("증명서",),
    "졸업증명서": ("증명서",),
}
# 학생이 신청한 과목을 빼는 일을 묻는 말. 규정은 이 일을 수강신청 '변경'이라고 적고, 기간도 그 조에 적는다.
# '취소'는 학교가 정한 까닭으로 지우는 일에 쓴다. 그래서 '수강신청이 취소되는 경우'는 고르지 않는다.
# 과목과 빼는 말 사이에는 몇 과목인지, 언제인지가 끼어든다(「과목 두 개만 취소」, 「수업을 중간에 그만두고」).
# 같은 글자를 두 가지로 읽을 수 있는 꼴(「중」과 「중도」)은 함께 적지 않는다. 그 글자가 길게 이어진 질문에서 검사가 끝나지 않는다.
_BETWEEN = r"(?:\s*(?:[들은는을를도만다한두세네몇개쯤중\d]|에서?|하나|정도|모두|전부|일부|중간))*\s*"
# 까닭을 길게 적은 질문(「이 수업 저랑 안 맞아서 취소하려고요」). 사이에 다른 일의 이름이 있으면 그 일을 취소하는 것이다.
_REASON = (
    r"(?:(?!성적|학점|전공|과정|휴학|복학|자퇴|전과|장학|등록|졸업|시험|공결|출석|결석|예약|상담|기숙사|생활관|동아리"
    r"|하루|며칠|[몇한두세]\s*번)"
    r"[^.?!\n]){0,30}?"
)
_DROPPING = re.compile(
    r"드랍|드롭"
    rf"|(?:수강(?:\s*신청)?한?(?:\s*[거것])?|과목|강의|수업|강좌|(?<!\w)(?<!\w\s)과정){_BETWEEN}"
    r"(?:취소|철회|포기|그만\s*두)"
    rf"|(?:수강(?!료)|과목|강의(?!실|평가)|수업(?!료)|강좌){_REASON}"
    r"(?:(?:취소|철회|포기)\s*(?:하고\s*싶|하려|할\s*(?:수|래|까)|해도|해야|하는|하면|가능)"
    # 「수업을 빼다」는 그날 수업에 빠진다는 뜻이다. 「수업 하나 빼고 싶어」, 「수업을 뺄 수 있는 기간」은 과목을 빼는 일이다.
    r"|(?<!수업)(?<!수업\s)(?<!수업을\s)(?:빼고\s*싶|빼려|빼도|빼는|뺄)|(?:빼는|뺄\s*수\s*있는)\s*(?:기간|시기)"
    r"|그만\s*(?:듣|들))"
)
# 과목을 빼는 말이 있어도 묻는 것은 다른 일인 질문. 교수가 수업을 한 번 쉬는 일(휴강), 돈을 돌려받는 일, 졸업에 모자라지
# 않는지, 학교가 취소하는 일(「부정행위하면 과목 취소돼?」)을 적은 조를 찾아야 한다.
_NOT_DROPPING = re.compile(
    r"휴강|보강|취소하[시셨]|환불|반환|돌려\s*[받주]|등록금\S{0,3}\s*(?:어떻게|얼마)|빼도\s*졸업"
    r"|(?:부정행위|커닝|재수강|폐강|휴학|결석|초과|중복|겹치|안\s*내)[^.?!\n]{0,15}면\s[^.?!\n]{0,15}취소\s*[되돼됐된될]"
)
# '변경'을 앞에 둔다. '수강신청 변경'으로 이웃하면 제목이 같은 조가 취소를 적은 조를 앞선다.
_DROPPING_TERMS = ("변경", "수강신청", "취소")
# 복수전공을 마치는 데 드는 것을 물은 말(「복수전공으로 졸업하려면 몇 학점 필요해?」, 「복수전공 졸업요건」). 졸업이라는 말을 남기면
# 졸업학점과의 관계를 짧게 적은 항이 이수학점을 적은 항을 밀어낸다. 그래서 졸업이라는 말을 빼고 복수전공만 찾는다.
_SECOND_MAJOR_WORDS = r"(?:(?:(?<!학)부|복수|이중|제2)\s?전공|다전공|복전|부전)"
_SECOND_MAJOR = re.compile(_SECOND_MAJOR_WORDS)
_FINISHES_A_MAJOR = re.compile(
    rf"{_SECOND_MAJOR_WORDS}(?:(?!포기|취소|그만|변경|바꾸|안\s?하|졸업)[^.?!\n]){{0,12}}"
    r"(?:졸업|완료)\s?(?:하려|하기|요건|조건|기준|자격|필요|이수)"
)
# 주전공과 복수전공에 같은 과목이 있을 때를 물은 말. 규정은 겹치는 과목을 「동일한 경우」라고 적는다. 겹친 학점이 졸업학점에
# 들어가는지는 다른 항에 있어 고르지 않는다.
_SAME_COURSE = re.compile(
    r"겹[치쳐]|중복|이중\s?인정|에도\s?있|똑같|같은\s?(?:전공\s?)?(?:과목|수업|강의)"
    r"|(?<![것거듯줄])(?<![것거듯줄]\s)같(?:으면|아[요서도])"  # 「못 채울 것 같아요」는 과목이 같다는 말이 아니다.
)
# 복수전공이나 부전공을 누가 언제부터 할 수 있는지 물은 말. 규정은 「지원자격」이라는 조에 학년이 아니라 다닌 학기로 적어서, 「학년」으로는
# 찾지 못한다. 「43학점은 언제부터 적용돼?」와 「4학년 때 몇 학점까지 들어?」는 고르지 않는다.
_WHO_MAY_APPLY = re.compile(
    r"몇\s?학년\s?(?:부터|때|에|이)|몇\s?학기를?\s?(?:부터|(?:다녀야|마쳐야|이수해야)[^.?!\n]{0,6}(?:신청|지원|할\s?수))|(?<!\d)[1-4]\s?학년\s?(?:도|부터|때도|때부터|에도)"
    rf"|[1-4]\s?학년인데\s?{_SECOND_MAJOR_WORDS}\s?(?:신청\s?)?(?:해도|할\s?수|가능|돼|되)"
    r"|(?:언제\s?부터|누가)\s?(?:할|신청|지원|가능)"
)
# 지원한 학생을 무엇으로 뽑는지 물은 말. 규정은 「신청 및 선발 절차」라는 조에 정원을 넘으면 성적으로 고른다고 적는다. 「지원 학점 컷 있어?」처럼
# 지원에 드는 조건을 함께 묻는 일이 많아 「지원자격」의 조도 찾는다.
_HOW_CHOSEN = re.compile(
    r"컷|커트|합격|선발|경쟁|뽑|붙[으을]|떨어[지져질]|정원[^.?!\n]{0,6}(?:초과|넘)|[원청]자[^.?!\n]{0,8}많"
    r"|(?:신청|지원)(?!하면)[^.?!\n]{0,12}(?:평점|성적)|(?:평점|성적)[^.?!\n]{0,12}(?:신청|지원|넘|이상|제한)"
)
# 편입하며 인정받을 학점의 한도를 물은 말. 학생은 「몇 %까지」, 「몇 학점까지」라고 묻고, 규정은 「졸업학점의 2분의 1 이내」라고 적는다. 그 말을 붙이지 않으면
# 전공학점의 한도만 적은 항이나, 성적은 인정하지 않는다는 한 줄짜리 항이 앞에 온다. 그 항을 받은 모델은 0학점이 인정된다고 답했다(2026-12-29 실제 모델).
# 전공학점을 콕 집어 물었거나 졸업까지 들을 학점을 물었으면 고르지 않는다.
_TRANSFER_LIMIT = re.compile(r"편입(?=[^\n]{0,40}학점)(?=[^\n]{0,50}(?:몇|얼마|최대|한도|퍼|프로(?!그램|젝트)|%|절반))(?![^\n]{0,50}(?:전공|들어야|졸업까지))")
# 계절학기를 가리키는 말. 방학이라는 말만으로는 고르지 않는다. 방학에 듣는 수업이라고 적었을 때만 고른다. 방학에
# 「들어가는」 날, 방학 때 하는 다음 학기 「수강신청」, 「학점교류」, 「강의실」과 「강의평가」는 계절학기 이야기가 아니다.
_SEASON = re.compile(
    r"계절|(?:여름|겨울|하계|동계)\s*"
    r"(?:학기|수업|방학(?:\s*(?:때|에|중|동안))*\s*"
    r"(?:듣|들(?!어[가간갈갔])|수강(?!\s*신청)|수업|과목|강의(?!실|평가)|학점(?!\s*교류)))"
)
# 외국어 질문이 계절학기를 말한 꼴. 「summer」만으로는 고르지 않는다. 방학 이야기일 수 있다.
_FOREIGN_SEASON = re.compile(
    r"\b(?:summer|winter|seasonal)\s+(?:session|semester|term|school|class|course)"
    r"|(?:暑[期假]|寒假|[夏冬]季|季节)的?\s*(?:学期|课|修)"
    r"|(?:समर|विंटर|ग्रीष्म(?:कालीन)?|शीत(?:कालीन)?|सीज\u093c?नल)\s*(?:सेमेस्टर|सेशन|टर्म|स्कूल|क्लास|कोर्स|सत्र)"
    r"|(?:समर|विंटर)\s+में\s.{0,40}(?:क्रेडिट|कोर्स|क्लास)"
)
# 계절학기를 물은 줄에만 붙이는 말. 계절수업 절은 등록금을 수강료라고 적고, 결석 대신 출석을 적는다.
# '얼마'만으로는 돈을 묻는다고 보지 않는다. 학점을 물을 때도 쓴다.
_SEASON_TERMS = (
    (re.compile(r"등록금|수업료|학비|비용|(?<!\w)돈"), "수강료"),
    (re.compile(r"결석|빠[지져질진졌]|빼먹"), "출석"),
    (re.compile(r"다시\s*(?:듣|들|수강)"), "재수강"),
)
# 물음의 종류 -> 그 답이 실릴 조 제목의 낱말. 검색 질의에는 넣지 않고, 주제가 맞는 조 가운데
# 순위를 가를 때만 쓴다. '언제'는 묻는 말이라 핵심 낱말에서 빠져 '휴학시기'를 알아보지 못했다.
_TITLE_HINTS = (
    (re.compile(r"언제|며칠|기한"), ("시기", "기간")),
    (re.compile(r"어떻게|어떡|방법|어디|서류"), ("절차", "방법", "제출")),
    (re.compile(r"자격|조건|기준|누가|누구"), ("자격", "대상", "요건")),
    (re.compile(r"틀렸|틀린|잘못|고치|고칠|고쳐|이상하|이상한|이상해"), ("정정",)),
)


# 언제 입학했는지 적은 말. 답이 어느 조에 있는지 알려 주지 않고, 그 숫자는 규정 글에서 개정한 날짜와만 겹친다. 「26학번인데 전공 몇 학점?」에
# 2026년에 고친 현장실습의 항이 나왔다.
_ENTRANCE_YEAR = re.compile(
    r"\d{2,4}\s?학번(?:(?:인데|이고|이라|이면|이야|이거|이었|입니|부터|까지)[가-힣]{0,3}(?![가-힣]))?|\d{2,4}\s?(?:학년도|년도|년)(?=에?\s?입학)"
)


def _plain(text: str) -> str:
    return normalize("NFKC", text).casefold()


def _without_particle(word: str) -> str:
    # 떼고 나서 한 글자만 남으면 떼지 않는다. '학과', '지도'처럼 조사와 같은 글자로
    # 끝나는 두 글자 낱말을 잃지 않기 위해서다.
    for particle in _PARTICLES:
        if word.endswith(particle) and len(word) - len(particle) >= _MIN_WORD_LENGTH:
            return word[: -len(particle)]
    return word


def _predicate_stem(word: str) -> str | None:
    """어미를 떼고 두 글자 이상 남으면 앞부분을, 어미뿐인 낱말이면 빈 문자열을 돌려준다.

    한 글자만 남는 낱말('역할'의 '역')과 어미가 없는 낱말은 None을 돌려줘 기존 규칙에 맡긴다.
    """

    for ending in _PREDICATE_ENDINGS:
        if word.endswith(ending):
            stem = word[: -len(ending)]
            if len(stem) >= _MIN_WORD_LENGTH:
                return stem
            if not stem:
                return ""
            return None
    return None


def _polite_noun(word: str) -> str | None:
    """「졸업돼요」, 「유학생이에요」에서 끝말을 뗀 이름말. 남길 말이 아니면 None이다."""

    for ending in _POLITE_ENDINGS:
        if word.endswith(ending):
            noun = word[: -len(ending)]
            return noun if noun in _POLITE_NOUNS else None
    return None


def core_words(line: str) -> tuple[str, ...]:
    """질문 한 줄에서 조 번호, 묻는 말, 서술 어미, 조사를 덜어 낸 두 글자 이상 낱말을 고른다."""

    words = []
    for word in _WORD.findall(_ARTICLE_NUMBER.sub(" ", _plain(line))):
        if len(word) < _MIN_WORD_LENGTH or word.startswith(_ASKING_PREFIXES):
            continue
        stem = _predicate_stem(word)
        if stem == "":
            continue
        if stem is not None:
            words.append(stem)
            continue
        if word.endswith(_ASKING_ENDINGS):
            if noun := _polite_noun(word):
                words.append(noun)
            continue
        words.append(_without_particle(word))
    return tuple(dict.fromkeys(words))


def _with_synonyms(words: tuple[str, ...]) -> tuple[str, ...]:
    """원래 낱말 뒤에 `SYNONYMS`의 동의어를 한 번씩 덧붙인다. 덧붙인 낱말은 다시 넓히지 않는다.

    이웃한 두 낱말은 붙여서도 찾는다. 「수강 취소」와 「수강취소」는 띄어쓰기만 다른 같은 말이다.
    """

    joined = (left + right for left, right in zip(words, words[1:]))
    synonyms = (synonym for word in (*words, *joined) for synonym in SYNONYMS.get(word, ()))
    return tuple(dict.fromkeys((*words, *synonyms)))


def _search_words(line: str) -> tuple[str, ...]:
    """한 줄의 핵심 낱말과 그 동의어. 과목을 빼는 일, 졸업에 필요한 것, 계절학기를 물은 줄에는 규정이 쓰는 말도 붙인다."""

    text = _plain(line)
    core = core_words(_ENTRANCE_YEAR.sub(" ", text)) or core_words(line)
    finishes = _FINISHES_A_MAJOR.search(text)
    if finishes:
        core = tuple(word for word in core if not word.startswith(("졸업", "완료")))
    words = _with_synonyms(core)
    if _asks_to_drop(text):
        words += _DROPPING_TERMS
    if _SECOND_MAJOR.search(text) and _SAME_COURSE.search(text) and "졸업" not in text:
        words += ("동일",)
    if _SECOND_MAJOR.search(text) and _WHO_MAY_APPLY.search(text):
        words += ("지원자격",)
    if asks_how_chosen(text):
        words += ("선발절차", "지원자격")
    if _TRANSFER_LIMIT.search(text):
        words += ("졸업학점의", "이내")
    in_the_vacation = _SEASON.search(text) is None and finishes_in_the_vacation(text)
    if in_the_vacation:
        # 계절수업이라는 말이 없는 질문에서는 졸업을 적은 두 조가 계절수업의 다른 조에 밀려나곤 한다. 두 조에만 있는 말도 함께 찾는다.
        words += FINISHING_IN_THE_SEASON
    if in_the_vacation or _SEASON.search(text):
        # 「여름계절」, 「하계학기에」처럼 어떻게 적었든 규정의 말로도 찾는다.
        words += ("계절수업", *(term for pattern, term in _SEASON_TERMS if pattern.search(text)), *semester_terms(text))
    return tuple(dict.fromkeys(words if finishes else (*words, *graduation_terms(text, core))))


def needed_article(question: str) -> str:
    """이 질문에 답하려면 꼭 있어야 하는 계절수업의 조 제목. 없으면 빈 글이다."""

    text = _plain(question)
    return needed_in_the_season(text) if _SEASON.search(text) or finishes_in_the_vacation(text) else ""


def asks_how_chosen(text: str) -> bool:
    """복수전공이나 부전공을 지원한 학생을 무엇으로 뽑는지 물었는지 본다."""

    return bool(_SECOND_MAJOR.search(text) and _HOW_CHOSEN.search(text)) and "졸업" not in text


def _asks_to_drop(text: str) -> bool:
    return _DROPPING.search(text) is not None and _NOT_DROPPING.search(text) is None


def drops_a_course(question: str) -> bool:
    """학생이 신청한 과목을 빼는 일을 물었는지. 계절학기에는 규정도 「수강 취소」라고 적으므로 고르지 않는다."""

    text = _plain(question)
    return _asks_to_drop(text) and _SEASON.search(text) is None


def keep_season(question: str, words: str) -> str:
    """외국어 질문이 계절학기를 말했는데 한국어 검색어에서 그 말이 빠졌으면 앞에 되살린다.

    모델은 「之前挂掉的课能在暑期学期重修吗」를 「재수강 가능 여부」로만 옮기기도 한다. 그러면 보통 학기의 조문만 찾는다.
    """

    if _FOREIGN_SEASON.search(_plain(question)) is None or re.search("계절|여름|겨울|하계|동계", words):
        return words
    return f"계절학기 {words}"


def keep_topic(question: str, words: str) -> str:
    """외국어 질문의 한국어 검색어에서 빠진 주제를 앞에 되살린다. 계절학기, 비교과 마일리지, 지도교수 상담, 유학생의 이수, 졸업에 필요한 학기다."""

    text = _plain(question)
    lost = lost_topics(text, words)
    if (
        _FOREIGN_SEASON.search(text) and has_semesters_left(text) and not has_semesters_left(words)
        and asks_to_finish(text, words)
    ):
        # 모델은 「第七个学期」를 빼고 「졸업 요건」으로만 옮기기도 한다. 그러면 몇 학기를 등록해야 하는지 적은 조를 찾지 못한다.
        lost += REVIEWED
    return " ".join((*lost, keep_season(question, words)))


def search_query(query: str) -> str:
    """검색기에 넘길 질의를 만든다. 줄마다 조 번호와 핵심 낱말, 그 동의어만 남긴다.

    검색기는 질의를 두 글자씩 잘라 점수를 매긴다. '하려면', '나요' 같은 서술 어미가 남으면
    그 두 글자가 엉뚱한 조문의 점수를 올리므로 미리 덜어 낸다. 조 번호는 '조 번호 일치
    우선' 규칙에 쓰이므로 남긴다. 근거 판정에는 이 질의가 아니라 원래 질문을 쓴다.
    """

    lines = []
    for line in query.splitlines():
        terms = (*_ARTICLE_NUMBER.findall(_plain(line)), *_search_words(line))
        if terms:
            lines.append(" ".join(dict.fromkeys(terms)))
    # 등급과 재수강은 두 줄에 나눠 적기도 한다(「성적이 D+ 나왔어요」, 「다시 들을 수 있나요?」). 그래서 질문 전체에서 읽는다.
    known = {word for line in lines for word in line.split()}
    lines.append(" ".join(term for term in retake_terms(query) if term not in known))
    return "\n".join(filter(None, lines))


def title_hints(query: str) -> tuple[str, ...]:
    """질문이 시기, 절차, 자격, 정정 가운데 무엇을 묻는지 보고 답이 실릴 조 제목의 낱말을 돌려준다."""

    text = _plain(query)
    found = [hint for pattern, hints in _TITLE_HINTS if pattern.search(text) for hint in hints]
    if drops_a_course(query):
        # 과목을 빼는 기간과 방법은 '수강신청 변경절차'에 있다. 학교가 지우는 일을 적은 '취소 및 삭제'보다 앞에 둔다.
        found.append("절차")
    return tuple(dict.fromkeys(found))


def cleaned_search(
    search: Callable[..., Sequence[Hit]],
) -> Callable[[str], Sequence[Hit]]:
    """검색 함수를 감싸, 원래 질문 대신 `search_query`로 정리한 질의와 `title_hints`를 넘기게 한다."""

    def search_cleaned(query: str) -> Sequence[Hit]:
        return search(search_query(query), title_hints=title_hints(query))

    return search_cleaned


def _line_is_supported(line: str, chunk_text: str, chunk_number: str | None) -> bool:
    words = core_words(line)
    if words:
        return all(word in chunk_text for word in words)
    # 핵심 낱말 없이 조 번호만 적은 줄은 번호가 같은 조각만 받는다.
    return chunk_number is not None and chunk_number in _ARTICLE_NUMBER.findall(_plain(line))


def is_supported(query: str, chunk: JudgedChunk) -> bool:
    """질문의 어느 한 줄이라도 핵심 낱말이 조각 본문에 모두 있으면 참이다.

    사진 질문은 질문과 판독문을 줄바꿈으로 이어 보내므로 줄마다 따로 본다.
    """

    # 띄어쓰기만 다른 낱말을 찾을 수 있게 본문의 공백을 지운다.
    chunk_text = "".join(_plain(chunk.text).split())
    number = _ARTICLE_NUMBER.match(_plain(chunk.article_path))
    chunk_number = number.group() if number else None
    return any(
        _line_is_supported(line, chunk_text, chunk_number) for line in query.splitlines()
    )


def keep_supported(
    search: Callable[[str], Sequence[Hit]],
) -> Callable[[str], list[Hit]]:
    """검색 함수를 감싸, 판정을 통과한 후보만 원래 순위대로 돌려주게 한다."""

    def supported_search(query: str) -> list[Hit]:
        return [hit for hit in search(query) if is_supported(query, hit.chunk)]

    return supported_search


def ai_candidate_test(query: str) -> Callable[[JudgedChunk], bool]:
    """질문 하나로 조각을 가리는 함수를 만든다. AI에 보낼 후보는 핵심 낱말이나 그 동의어 하나 이상, 또는 질문에 적힌 조 번호로 판정한다.

    질문의 낱말은 한 번만 뽑는다. 조각마다 다시 뽑으면 긴 질문에서 그만큼 느려진다.
    """

    # '제165조 설명해줘', '제11조 내용'처럼 조문에 없는 말이 곁에 있어도 번호로 짚은 조는 받는다.
    numbers = set(_ARTICLE_NUMBER.findall(_plain(query)))
    words = {word for line in query.splitlines() for word in _search_words(line)} | set(retake_terms(query))
    on_the_list = list_article_test(_plain(query), words)

    def is_candidate(chunk: JudgedChunk) -> bool:
        text = "".join(_plain(chunk.text).split())
        number = _ARTICLE_NUMBER.match(_plain(chunk.article_path))
        if number and number.group() in numbers:
            return True
        if on_the_list and not on_the_list(_plain(chunk.article_path), text):
            return False
        return any(word in text or (len(word) > 2 and word[:-1] in text) for word in words)

    return is_candidate


def is_ai_candidate(query: str, chunk: JudgedChunk) -> bool:
    return ai_candidate_test(query)(chunk)

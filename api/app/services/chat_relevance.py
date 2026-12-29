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

from app.services.graduation_words import graduation_terms, list_article_test, lost_topics


class JudgedChunk(Protocol):
    @property
    def text(self) -> str: ...

    @property
    def article_path(self) -> str: ...

    @property
    def student_words(self) -> Sequence[str]: ...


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
    "융전": ("융합전공",),
    "재학증명서": ("증명서",),
    "성적증명서": ("증명서",),
    "졸업증명서": ("증명서",),
}
# 한 가지 일의 여러 이름. 앞의 둘은 줄임말과 긴 이름이다. 조마다 적어 둔 학생이 쓰는 말(`student_words.py`)은 거의 줄임말이어서, 그대로
# 견주면 「복전 취소」로 적어 둔 조를 「복수전공 취소」로 물었을 때 앞에 두지 못했다. 그래서 질문을 두 이름으로 모두 바꾸어 견준다(`asked_words`).
_SAME_NAMES = (
    ("복전", "복수전공", "이중전공", "제2전공"),
    ("부전", "부전공"),
    ("융전", "융합전공"),
    ("졸논", "졸업논문"),
    ("졸시", "졸업시험", "졸업전공시험"),
    ("조졸", "조기졸업"),
    ("졸유", "졸업유예", "학사학위취득유예"),
    ("학고", "학사경고"),
    ("전필", "전공필수"),
    ("전선", "전공선택"),
    ("교필", "교양필수"),
    ("교선", "교양선택"),
    ("군휴학", "군입대휴학"),
    ("국장", "국가장학금"),
)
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
# 과목을 빼는 말로 읽었지만 교수가 수업을 쉰 일(휴강)일 수도 있는 질문. 「수업 취소되면 보충해?」, 「교수님이 강의를 취소했는데」.
_CLASS_CANCELLED = re.compile(
    r"(?:수업|강의)[이가은는도]?\s*(?:(?:갑자기|전부|다|모두|또|하루)\s*)?취소\s*(?:[되돼됐된될야]|래|이[야에]|했)"
    r"|교수\S{0,3}\s[^.?!\n]{0,14}취소(?!\s*(?:하고\s*싶|하려|할\s*(?:수|래|까|게)|해도|해야|하는\s*(?:법|방법|거|게|건)))\s*[하했해되돼됐된될]"
)
# 무엇이 있는지 묻는 말. 「장학금 어떤 게 있어?」, 「증명서 뭐뭐 있어?」. 「뭐가 있어야 해」는 요건을 묻는 말이라 고르지 않는다.
_WHAT_IS_THERE = re.compile(
    r"(?:(?:어떤|무슨)\s*(?:게|거|것|것들)[이가은는]?|(?:뭐|무엇)[가이]?|뭐뭐)\s*있(?!어야|어도|으면)"
)
# 받아 둔 학점이나 성적을 포기하는 일. 규정은 이 일을 「성적의 취소」라고 적는다. 「포기」로 찾으면 복수전공과 부전공을 포기하는
# 조가 앞에 서고, AI는 그 조를 보고 「학점 포기는 가능합니다」라고 거꾸로 답했다(2026-12-29 실제 모델).
_GIVING_UP_CREDITS = re.compile(r"(?:학점|성적)[을를]?\s*포기제?(?!도)")
_ANOTHER_MAJOR = re.compile(r"복전|융전|다전공|(?:복수|부|융합|연계|이중|제\s?2)\s?전공")
# 학생이 스스로 수업에 빠지는 일. 글자대로 「휴강」으로 찾으면 교수가 수업을 쉬는 조가 붙고, AI는 그 한도를 학생의 결석 한도처럼 답했다.
_SKIPPING_CLASS = re.compile(r"자체\s*(?:휴강|공강)|땡땡이(?:\s*[치쳐쳤친칠][가-힣]*)?")
# 규정의 낱말 대신 풀어 쓴 말 -> 그 일을 적은 조의 낱말. 「학교 그만두려면 뭘 내야 해?」에는 「자퇴」가 없어서 그 조를 찾지 못했다.
# 사정을 길게 적은 질문일수록 적어 둔 「학생이 쓰는 말」과 맞지 않으므로, 자주 쓰는 말씨는 여기서 잇는다. 같은 글자가 다른 일을
# 가리키는 꼴(「쉬는 시간」, 「할머니가 돌아가셔서」, 「수강신청에서 잘렸어」)은 고르지 않는다.
_EVERYDAY = tuple((re.compile(pattern), words) for pattern, words in (
    (
        # 하루 이틀 빠지는 일(결석)과 쉬는 날(공휴일, 방학)은 휴학이 아니다. 「학교」만 적은 질문은 그런 말이 있는지 더 본다.
        r"^(?:(?=.*쉬고\s*싶)|(?!.*(?:(?:교수|선생|강사)\S{0,2}(?:이|가|은|는|께서)|학교가)\s))"
        r"(?!.*(?:하루|이틀|사흘|나흘|며칠|일주일|요일|주말|방학|휴일|연휴|명절|추석|설날|기념일|(?:\d|한|두|세|네|몇)\s*(?:일|주|번))\S{0,2}\s*(?:(?:정도|동안|때|얼마나|좀|더)\s*)*쉬)"
        r"(?=.*(?:학기|학년|년|개강|종강|휴학|계절)|(?!.*(?:결석|공결|출석|오늘|어제|내일|하루|이틀|며칠|휴일|연휴|명절|추석|설날|기념일|방학|요일|\d\s*[일주])).*학교)"
        r".*(?<![가-힣])(?<!못\s)(?:쉬(?![운워웠움엄우울]|는\s*(?:시간|날|곳|요일)|는(?:\s+데|데[가는도를]?\s*(?:어디|있|없|알려|추천)))|쉴(?!\s*(?:수\s*있는\s*)?(?:곳|데|공간|날))|쉰(?!\s*날))",
        ("휴학",),
    ),
    # 하루 이틀 빠지는 일. 「학교 며칠 못 가면 F야?」
    (
        r"^(?!.*(?:(?:교수|선생|강사)(?!님?(?:께(?!서)|한테|에게))|휴강|계절|방학(?!.*(?:끝|개강))|기숙사(?!\S{0,2}\s*(?:사|살))))(?=.*(?:학교|수업|강의|결석))"
        r".*(?:오늘|어제|내일|하루|이틀|사흘|나흘|며칠|일주일|(?:\d|한|두|세|네|몇)\s*(?:일|주)(?:일|간|째|동안|정도|쯤|나|씩)*(?![가-힣]))\S{0,2}\s*(?:[^\s.?!]+\s+){0,2}"
        r"(?:쉬(?![운워웠움엄우울]|는\s*(?:시간|날))|쉴|쉰|빠지|빠질|빠졌|못\s*(?:가|갈|갔|나가|나갈|나갔|들어가|들어갔))",
        ("공결", "결석"),
    ),
    (
        r"^(?!.*(?:교환|파견|연수|원래|성적|셔틀|버스|결석|공결|출석|사이트|홈페이지|서버|프로그램|컴퓨터|기계))"
        r"(?=.*(?:휴학|쉬|쉰|전역|제대|학교|학기)).*돌아(?:가(?![신셨셔시])|[오갈온와왔간])",
        ("복학",),
    ),
    # 복수전공이나 부전공을 말한 뒤에 나오는 「과를 바꾸다」는 그 전공의 과를 바꾸는 일이다.
    (
        r"^(?:(?!복전|융전|(?:복수|부|융합|연계|이중)\s?전공).)*(?<![가-힣])(?:과|학과)(?:를|을|로)?"
        r"\s*(?:바꾸|바꿔|바꿀|바꿨|바꾼|옮기|옮길|옮겨|옮긴|갈아)",
        ("전과",),
    ),
    (
        r"(?:학교|대학교?|대학원)[를을도]?\s*(?:(?:이제|아예|그냥|당장|진짜|정말|걍|좀|다)\s*)?(?:그만\s*(?:두|둘|둬|뒀|다니)|때려|관두|관둘|관뒀)",
        ("퇴학", "자퇴"),
    ),
    (r"^(?:(?=.*학교(?:에서|서|도)?\s*(?:[잘짤쫓]|내보))|(?!.*(?:수강|신청|인원|정원|전과|초과(?!\s*학기)|선착|(?:과목|수업|강의)\S?\s*[잘짤]|기숙사|생활관|장학|동아리|알바|회사|직장|사진|화면|글자|소수))).*(?<![가-힣])(?:[잘짤][리릴려렸린]|쫓겨[나난날났]|내보(?:내(?!는(?!\s*(?:거|건|경우)))|낼|냈))", ("제적",)),
    (
        r"^(?!.*(?:교환|파견|연수|휴학|기숙사|동아리|알바|회사|직장))(?=.*(?:자퇴|제적|퇴학|[잘짤][렸린려]|쫓겨|그만\s*[둔뒀두]|관[둔뒀]|학교\S{0,2}\s*나[갔간]))"
        r".*다시\s*(?:학교\S{0,2}\s*)?(?:(?:들어|돌아)[가간갈갔오온올와왔]|다니|다닐|다녀|받아)",
        ("재입학",),
    ),
    (
        r"^(?!.*(?:평점|토익(?!.*(?:학교\s*성적표|증명서))|등록금\S?\s*얼마|(?:돈|얼마)\S?\s*(?:얼마\S?\s*)?받))(?=.*(?:증명서|성적표|(?:서류|증명)\S{0,2}\s*(?:떼|뗄|뽑|발급|출력)))"
        r".*(?:얼마(?!나\s*(?:걸|받|빨|오래|자주|미리|있)|\s*(?:받|이상|뒤|동안|전|만에|안에))|비용|(?<![가-힣])돈|가격|무료|공짜)",
        ("수수료", "증명서"),
    ),
    # 「언제까지」와 「다니다」가 떨어져 있으면 다른 일이다. 「복수전공 신청 언제까지예요? 지금 기계공학과 다니고 있습니다」
    # 학교가 아니라 다른 일을 마치는 때를 물었거나(「선수과목 언제까지 마쳐야 해?」) 졸업을 미룬 뒤를 물었으면 고르지 않는다.
    (
        r"^(?!.*(?:연수|휴학|쉬|장학|기숙사|생활관|교환|교류|계절|실습|인턴|(?<!대)학원|유예|미루|미룰|미뤄|늦추|늦춰"
        r"|(?:논문|재수강|과목|수업|강의|평가|시험|과제|복학|절차|신청|등록)\S{0,2}\s*(?:(?:최대한?|늦어도|꼭|반드시|무조건)\s*)?(?:몇\s*(?:년|학기)|언제))).*(?:"
        r"(?:몇\s*(?:년|학기)\s*까지|최대\s*(?:몇\s*)?(?:년|학기)(?:\s*까지|\s*동안)?|최대로?|언제까지)\s*(?:(?:학교|대학)\S{0,2}\s*)?(?:다닐|다녀도|다니)"
        r"|몇\s*(?:년|학기)\s*(?:안|이내|내)에?\s*(?:(?:학교|대학)\S{0,2}\s*)?(?:마쳐|마치|끝내|졸업[하해할])"
        r"|(?:석사|박사|대학원?|학위|학교)(?:\s*과정)?생?(?:인데요?|이면|이라서|\S)?\s*(?:(?:최대한?|늦어도|꼭|반드시|무조건)\s*)?언제까지\s*(?:마쳐|마치|끝내|졸업[하해할]))",
        ("재학연한",),
    ),
    (
        r"^(?=.*(?:학교|대학|졸업|재학))(?!.*(?:회사|직장|재직|학원|연수|휴학|쉬|유예|장학)).*(?<!\d)\d{1,2}\s*(?:년|학기)\s*(?:넘게|넘도록|이상)\s*(?:(?:학교|대학)\S{0,2}\s*)?다니면",
        ("재학연한",),
    ),
    # 「전공 두 개 재수강」, 「전공 두 개가 폐강」의 전공은 과목이다. 전공을 「하다」, 「신청하다」일 때만 고른다.
    (
        r"(?<![가-힣])전공[을도]?\s*(?:하나\s*더|한\s*개\s*더|또\s*하나|[두2]\s*개|두\s*가지|둘)[를을]?\s*(?:다\s*)?(?:하|할|해|한(?!꺼)|신청|동시|같이)"
        r"|(?:하나\s*더|두\s*개)\s*전공\s*(?:하|할|해)|다전공|(?:이중|제\s?2)\s?전공"
        r"|(?<!석사\s)(?<!박사\s)(?<![가-힣])학위[를도]?\s*(?:두\s*개|2\s*개|하나\s*더|둘)|(?:다른|타)\s*(?:과|학과)\s*전공(?:까지|도|을|이랑)?\s*같이\s*(?:하|할|해)",
        ("복수전공",),
    ),
    (r"^(?=.*(?:등록금|학비|수업료)).*(?:나눠|나누어|나눌|쪼개|할부)", ("분할", "등록금")),
    (r"(?<![가-힣])(?:귀가\s*(?:잘\s*)?안\s*들[리려린]|눈이\s*(?:잘\s*)?안\s*보[이여인]|거동이\s*(?:좀\s*|많이\s*)?불편)", ("장애학생",)),
    (r"졸업(?:[을은도]|\s)\s*(?:(?!논문|시험|작품|신청|심사)[^\s.?!]+\s+){0,3}(?:미루|미룰|미뤄|늦추|늦출|늦춰)", ("유예", "학사학위취득유예")),
    (r"(?:성적|학점|점수)\S{0,3}\s*(?:[^\s.?!]+\s+)?(?:이상[해하한]|잘못\s*(?:나|입력|됐|된|매)|틀[렸린리])", ("정정",)),
    # 한 학기에 들을 수 있는 학점을 넘는 수. 「21학점 듣고 싶은데 조건 있어?」 넘게 신청된 과목을 학교가 지우는 일은 다른 조에 있다.
    (
        r"^(?:(?=.*(?<!교양)(?<!교양\s)(?<!\d)(?:19|2[0-4])\s*학점\S?\s*(?:(?:넘게|까지|이상)\s*)?(?:듣고\s*싶|들어도\s*[돼되]|들을\s*수|신청해도|신청할\s*수|넣어도))"
        r"|(?!.*(?:졸업|교양|대학원|편입|인정|취득|이수|들었|남았|모자|초과\s*(?:된|되|과목)|삭제|빠[져졌지질]|타\s*대|다른\s*(?:학교|대학)))).*(?<!\d)(?:19|2[0-4])\s*학점",
        ("학기당", "이수학점"),
    ),
))
# 옆 낱말에 붙여도 뜻이 생기지 않는 한 글자 낱말. 「할 수 있어」, 「내는 거야」에 쓰인다. 「때」를 붙이면 「1학년 때」, 「방학 때」만 적어도
# 그 말이 든 조가 앞에 온다. 「1학년 때 최대 학점이 몇이야?」에 전공 지원자격의 네 조가 자리를 차지했다.
_EMPTY_LETTERS = frozenset("할돼해수거것걸건때")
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
# 전공을 하나 더 하는 일을 언제부터, 누가 할 수 있는지 물은 말. 규정은 「지원자격」이라는 조에 학년이 아니라 다닌 학기로 적어서, 「학년」으로는
# 찾지 못한다. 「43학점은 언제부터 적용돼?」와 「4학년 때 몇 학점까지 들어?」는 고르지 않는다.
_FROM_WHEN = re.compile(
    r"몇\s?학년\s?(?:부터|때|에|이)|(?<!\d)[1-4]\s?학년\s?(?:때\s?)?부터|몇\s?학기를?\s?(?:부터|(?:다녀야|마쳐야|이수해야)[^.?!\n]{0,6}(?:신청|지원|할\s?수))"
    r"|언제\s?부터\s?(?:할|들을|신청|지원|가능|돼|되)"
)
_WHO_MAY_APPLY = re.compile(
    r"(?<!\d)[1-4]\s?학년\s?(?:도|때도|에도)|누가\s?(?:할|들을|신청|지원|가능|돼|되)"
    rf"|[1-4]\s?학년인데\s?{_SECOND_MAJOR_WORDS}\s?(?:신청\s?)?(?:해도|할\s?수|가능|돼|되)"
)
# 연계전공과 융합전공에도 지원자격의 조가 따로 있다.
_ANOTHER_MAJOR = re.compile(rf"{_SECOND_MAJOR_WORDS}|(?:연계|융합)\s?전공|융전")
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
# 「들어가는」 날, 방학 때 「들어온」 편입생, 방학 때 하는 다음 학기 「수강신청」, 「학점교류」, 「강의실」과 「강의평가」는 계절학기 이야기가 아니다.
# 「방학 때 학점 이의신청」, 「방학 동안 수업 없는데」도 아니다.
_SEASON = re.compile(
    r"계절|(?:여름|겨울|하계|동계)\s*(?:학기|수업)"
    r"|방학(?:\s*(?:때|에|중|동안|도))*\s*(?:(?:미리|먼저|선행|하는|여는|열리는|최대로?|몇|\d{1,2}(?!\d))\s*)*"
    r"(?:듣|들(?!어[가간갈갔오온올와왔])|수강(?!\s*신청)|재수강|수업(?!이?\s*(?:일수|안\s|없|못|끝))|과목|강의(?!실|평가|\s*계획)|학점(?!\s*(?:교류|은행|이의|인정|정정|확인|확정|조회)))"
    r"|(?:여름|겨울)에\s*(?:듣는|들을|들은|여는|열리는)\s*(?:수업|과목|강의)"
)
# 외국어 질문이 계절학기를 말한 꼴. 「summer」만으로는 고르지 않는다. 방학 이야기일 수 있다.
_FOREIGN_SEASON = re.compile(
    r"\b(?:summer|winter|seasonal)\s+(?:session|semester|term|school|class|course)"
    r"|(?:暑[期假]|寒假|[夏冬]季|季节)的?\s*(?:学期|课(?!外)|修|班)"
    # 「寒假能先修课吗」는 고르고, 「寒假可以在网上选课吗」, 「寒假结束后什么时候上课」는 고르지 않는다. 사이에 올 수 있는 말만 적는다.
    r"|(?:暑假|寒假)(?:里|期间|的?时候?|我|们|也|还|可以|可|能不能|能|会|想要|想|要|应该|去|来|提前|预?先|多){0,4}[修上](?!不)[^，。？！,.?!\n选]{0,3}课(?!外)"
    r"|(?:समर|विंटर|ग्रीष्म(?:कालीन)?|शीत(?:कालीन)?|सीज\u093c?नल)\s*(?:सेमेस्टर|सेशन|टर्म|स्कूल|क्लास|कोर्स|सत्र)"
    r"|(?:समर|विंटर)\s+(?:(?:की|के|का)\s+|में\s.{0,40})(?:क्रेडिट|कोर्स|क्लास)"
    # 「गर्मी की छुट्टियों वाला कोर्स」(여름방학에 하는 수업), 「विंटर वेकेशन वाली क्लास」. 방학 바로 뒤에 수업을 적었을 때만 고른다.
    r"|(?:(?:गर्मी|गर्मियों|सर्दी|सर्दियों|समर|विंटर)\s+(?:की\s+)?(?:छुट्टियों|छुट्टी|वेकेशन|ब्रेक))"
    r"\s+(?:वाल[ाीे]|में\s+(?:होने|चलने|खुलने)\s+वाल[ाीे]|की|के|का)\s+(?:सेमेस्टर|सेशन|टर्म|क्लास|कोर्स)"
)
# 계절학기를 물은 줄에만 붙이는 말. 계절수업 절은 등록금을 수강료라고 적고, 결석 대신 출석을 적는다.
# '얼마'는 학점, 기간, 출석을 물을 때도 쓴다. 그런 말이 없는 줄에서 「얼마야」, 「얼마 들어」라고 할 때만 돈으로 본다.
_SEASON_TERMS = (
    (re.compile(r"등록금|수업료|학비|비용|(?<!\w)돈|^(?!.*(?:학점|기간|시간|출석|결석|성적|일수)).*(?<!\w)얼마(?!나|까지|\s*(?:동안|만에|이상|이하|이내|만큼|들을|전|뒤|후))"), "수강료"),
    (re.compile(r"결석|빠[지져질진졌]|빼먹"), "출석"),
    (re.compile(r"다시\s*(?:듣|들|수강)"), "재수강"),
)
# 물음의 종류 -> 그 답이 실릴 조 제목의 낱말. 검색 질의에는 넣지 않고, 주제가 맞는 조 가운데
# 순위를 가를 때만 쓴다. '언제'는 묻는 말이라 핵심 낱말에서 빠져 '휴학시기'를 알아보지 못했다.
_TITLE_HINTS = (
    (re.compile(r"언제|며칠|기한|(?:학기|개강)\S{0,2}\s*(?:지\s*)?(?:벌써\s*|이미\s*)?(?:절반|반|한참|중간)\S{0,2}\s*(?:지[나났난]|넘(?!어[지진졌]))"), ("시기", "기간")),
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
    if asks_from_when(line) or _asks_who_may_apply(line):
        words += ("지원자격",)
    if asks_how_chosen(text):
        words += ("선발절차", "지원자격")
    if _TRANSFER_LIMIT.search(text):
        words += ("졸업학점의", "이내")
    if _SEASON.search(text):
        # 「여름계절」, 「하계학기에」처럼 어떻게 적었든 규정의 말로도 찾는다.
        words += ("계절수업", *(term for pattern, term in _SEASON_TERMS if pattern.search(text)))
    return tuple(dict.fromkeys(words if finishes else (*words, *graduation_terms(text, core))))


def asks_from_when(line: str) -> bool:
    """전공을 하나 더 하는 일을 언제부터, 몇 학년부터 할 수 있는지 물었는지 본다."""

    return _FROM_WHEN.search(_plain(line)) is not None and _names_another_major(line)


def _asks_who_may_apply(line: str) -> bool:
    return _WHO_MAY_APPLY.search(_plain(line)) is not None and _names_another_major(line)


def _names_another_major(line: str) -> bool:
    """복수전공, 부전공, 연계전공, 융합전공 가운데 하나를 말했는지 본다. 「전공 하나 더 하고 싶은데」처럼 풀어 쓴 말도 본다."""

    return _ANOTHER_MAJOR.search(_plain(line)) is not None or "복수전공" in everyday_words(line)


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
    「겨울방학 결석」처럼 계절만 남고 수업이라는 말이 빠져도 되살린다.
    """

    if _FOREIGN_SEASON.search(_plain(question)) is None or _SEASON.search(words):
        return words
    return f"계절학기 {words}"


def short_word_pairs(line: str) -> tuple[str, ...]:
    """한 글자 낱말을 옆 낱말에 붙인다. 「결석 몇 번」은 「결석몇」과 「몇번」이, 「휴학 더」는 「휴학더」가 된다.

    검색기는 두 글자부터 찾으므로 한 글자 낱말은 혼자서는 쓰이지 못한다. 그런데 「몇 번」, 「더」, 「못」은 무엇을 묻는지 알려 준다.
    규정은 이렇게 적지 않으므로, 조마다 적어 둔 학생이 쓰는 말(`student_words.py`)을 찾는 데 쓰인다.
    """

    words = [word if len(word) == 1 else "".join(core_words(word)) for word in _WORD.findall(_plain(line))]
    return tuple(dict.fromkeys(
        left + right
        for left, right in zip(words, words[1:])
        if left and right and 1 in (len(left), len(right)) and _EMPTY_LETTERS.isdisjoint((left, right))
    ))


def keep_topic(question: str, words: str) -> str:
    """외국어 질문의 한국어 검색어에서 빠진 주제를 앞에 되살린다. 계절학기, 비교과 마일리지, 지도교수 상담, 유학생의 이수다."""

    return " ".join((*lost_topics(_plain(question), words), keep_season(question, words)))


def search_query(query: str) -> str:
    """검색기에 넘길 질의를 만든다. 줄마다 조 번호와 핵심 낱말, 그 동의어, 옆 낱말에 붙인 한 글자 낱말만 남긴다.

    검색기는 질의를 두 글자씩 잘라 점수를 매긴다. '하려면', '나요' 같은 서술 어미가 남으면
    그 두 글자가 엉뚱한 조문의 점수를 올리므로 미리 덜어 낸다. 조 번호는 '조 번호 일치
    우선' 규칙에 쓰이므로 남긴다. 근거 판정에는 이 질의가 아니라 원래 질문을 쓴다.
    """

    lines = []
    for line in query.splitlines():
        text = _plain(line)
        terms = (*_ARTICLE_NUMBER.findall(text), *_search_words(line))
        everyday = everyday_words(line)
        if not terms and not everyday:
            continue
        if _asks_to_drop(text) and _CLASS_CANCELLED.search(text):
            terms += ("휴강",)
        if len([word for word in core_words(line) if word != "것들"]) == 1 and _WHAT_IS_THERE.search(text):
            # 남는 낱말이 「장학금」뿐이면 그 말이 든 조가 모두 비슷해진다. 종류를 적은 조가 답이다.
            terms += ("종류",)
        terms += everyday
        pairs = short_word_pairs(line)
        if _FINISHES_A_MAJOR.search(text):  # 앞에서 뺀 「졸업」이 「졸업몇」으로 되돌아오지 않게 한다.
            pairs = tuple(pair for pair in pairs if not pair.startswith("졸업"))
        lines.append(" ".join(dict.fromkeys((*terms, *pairs))))
    return "\n".join(lines)


def _in_other_name(word: str, which: int) -> str:
    """이름이 여럿인 일을 줄임말(0)이나 긴 이름(1)으로 바꾼다. 「이중전공생」은 「복전생」이나 「복수전공생」이 된다."""

    for names in _SAME_NAMES:
        for name in sorted(names, key=len, reverse=True):  # 「부전공」을 「부전」으로 읽고 「공」을 남기지 않는다.
            if word.startswith(name):
                return names[which] + word[len(name):]
    return word


def asked_words(query: str) -> tuple[tuple[str, ...], ...]:
    """줄마다 질문에 있던 핵심 낱말만 돌려준다. 동의어와 붙인 말은 더하지 않고, 「몇이야」, 「몇인지」 같은 묻는 말도 뺀다.

    검색기는 한 줄의 낱말이 조에 적어 둔 학생의 말 하나에 모두 들어 있는지 볼 때 쓴다. 줄을 합치지 않으므로, 질문 아래에
    「감사합니다」를 적어도 질문은 그대로 읽는다. 이름이 여럿인 일(`_SAME_NAMES`)이 있는 줄은 줄임말과 긴 이름으로 바꾼 줄도 함께 돌려준다.
    """

    lines = []
    for line in query.splitlines():
        words = tuple(word for word in core_words(line) if not word.startswith("몇"))
        lines += (words, *(tuple(_in_other_name(word, which) for word in words) for which in (0, 1)))
    return tuple(line for line in dict.fromkeys(lines) if line)


def title_hints(query: str) -> tuple[str, ...]:
    """질문이 시기, 절차, 자격, 정정 가운데 무엇을 묻는지 보고 답이 실릴 조 제목의 낱말을 돌려준다."""

    text = _plain(query)
    found = [hint for pattern, hints in _TITLE_HINTS if pattern.search(text) for hint in hints]
    if drops_a_course(query):
        # 과목을 빼는 기간과 방법은 '수강신청 변경절차'에 있다. 학교가 지우는 일을 적은 '취소 및 삭제'보다 앞에 둔다.
        found.append("절차")
    return tuple(dict.fromkeys(found))


def everyday_words(line: str) -> tuple[str, ...]:
    """풀어 쓴 말이 가리키는 규정의 낱말을 돌려준다. 질문에 이미 있는 낱말은 돌려주지 않는다.

    아주 긴 줄은 앞의 500자만 본다. 끝까지 보면 20,000자를 읽는 데 4초쯤 걸리고, AI는 500자가 넘는 질문에 답하지 않는다.
    """

    text = _plain(line)[:500]
    return tuple(word for pattern, words in _EVERYDAY if pattern.search(text) for word in words if word not in text)


def _in_rule_words(query: str) -> str:
    """글자대로 찾으면 다른 일을 적은 조가 나오는 말을 규정의 말로 바꾼다. 「학점 포기」는 「성적 취소」로, 「자체휴강」은 「결석」으로 찾는다.

    전공을 포기하는 일은 규정도 「포기」라고 적으므로 그대로 둔다.
    """

    return "\n".join(
        line if _ANOTHER_MAJOR.search(line) else _GIVING_UP_CREDITS.sub("성적 취소", line)
        for line in _SKIPPING_CLASS.sub("결석", query).splitlines()
    )


def cleaned_search(
    search: Callable[..., Sequence[Hit]],
) -> Callable[[str], Sequence[Hit]]:
    """검색 함수를 감싸, 원래 질문 대신 `search_query`로 정리한 질의와 `title_hints`, `asked_words`를 넘기게 한다."""

    def search_cleaned(query: str) -> Sequence[Hit]:
        query = _in_rule_words(query)
        return search(search_query(query), title_hints=title_hints(query), asked_words=asked_words(query))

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


# 「학사경고인데 어떡해?」의 「인데」. 조사처럼 떨어지지 않아서, 그대로 견주면 어느 조문에도 없는 낱말이 된다.
_BEING = re.compile(r"(?:인데요?|입니다|이라서|이면|이니까|이지만|이야|인가|이냐)$")
# 묻는 사람이 누구인지만 말한 낱말. 「신입생인데 노트북 뭐 사야 해?」의 신입생으로 조문을 고르면 관계없는 조가 붙는다.
_WHO = re.compile(r"(?:학년|학번|학생|생|외국인|사람|예정자)$")
# 무엇을 묻는지 알려 주지 않는 낱말. 「편입생인데 뭐 들어야 해?」는 편입생이 할 일을 묻는 말이다.
_NO_MATTER = re.compile(r"(?:들어|들으|들을|듣|내야|낼|내면|챙|알아|준비|이거|이것|저거|그거|이런|도움|도와|받|필요|걱정|궁금|먼저|하면|할지)")


def _being(line: str) -> set[str]:
    """「학사경고인데」의 「학사경고」. 누구인지만 말한 낱말은 그 줄에 무엇을 묻는지 적은 다른 낱말이 없을 때만 돌려준다."""

    said = {word: word[:ending.start()] for word in core_words(line) if (ending := _BEING.search(word)) and ending.start() > 1}
    matter = [word for word in core_words(line) if word not in said and not _NO_MATTER.match(word)]
    return {word for word in said.values() if not matter or not _WHO.search(word)}


def ai_candidate_test(query: str) -> Callable[[JudgedChunk], bool]:
    """질문 하나로 조각을 가리는 함수를 만든다. AI에 보낼 후보는 핵심 낱말이나 그 동의어 하나 이상, 또는 질문에 적힌 조 번호로 판정한다.

    본문에 그런 낱말이 없으면 조에 적어 둔 학생이 쓰는 말을 본다. 여기에는 질문 한 줄의 핵심 낱말과 붙인 말(`short_word_pairs`)이 둘 이상
    (핵심 낱말이 하나뿐이면 하나) 들어 있어야 한다. 하나만 맞아도 받으면 「헬스장 이용 요금 얼마야?」처럼 규정에 없는 일을 물은 질문에도
    조문이 붙는다.

    질문의 낱말은 한 번만 뽑는다. 조각마다 다시 뽑으면 긴 질문에서 그만큼 느려진다.
    """

    query = _SKIPPING_CLASS.sub("결석", query)
    # '제165조 설명해줘', '제11조 내용'처럼 조문에 없는 말이 곁에 있어도 번호로 짚은 조는 받는다.
    numbers = set(_ARTICLE_NUMBER.findall(_plain(query)))
    searched = {word for line in query.splitlines() for word in _search_words(line)}
    everyday = {word for line in query.splitlines() for word in everyday_words(line)} - searched
    words = searched | everyday | {word for line in query.splitlines() for word in _being(line)}
    # 풀어 쓴 말에서 짐작한 낱말은 질문에 적힌 것처럼 본다. 그 낱말만으로 다른 조를 모두 빼면, 잘못 짐작했을 때 맞는 조까지 사라진다.
    on_the_list = list_article_test(" ".join((_plain(query), *sorted(everyday))), words)
    asked = [
        ([_BEING.sub("", word) if len(word) > 3 else word for word in line_words], short_word_pairs(line))
        for line in query.splitlines() if (line_words := core_words(line))
    ]

    def asked_in_student_words(chunk: JudgedChunk) -> bool:
        spoken = _WORD.findall(_plain("\n".join(chunk.student_words)))

        def found(terms: Sequence[str]) -> int:
            return sum(any(other.startswith(term) for other in spoken) for term in terms)

        return any(
            (main := found(line_words)) and main + found(pairs) >= min(2, len(line_words))
            for line_words, pairs in asked
        )

    def is_candidate(chunk: JudgedChunk) -> bool:
        text = "".join(_plain(chunk.text).split())
        number = _ARTICLE_NUMBER.match(_plain(chunk.article_path))
        if number and number.group() in numbers:
            return True
        if on_the_list and not on_the_list(_plain(chunk.article_path), text):
            return False
        return (
            any(word in text or (len(word) > 2 and word[:-1] in text) for word in words)
            or asked_in_student_words(chunk)
        )

    return is_candidate


def is_ai_candidate(query: str, chunk: JudgedChunk) -> bool:
    return ai_candidate_test(query)(chunk)

"""규정 답에 「누구부터 적용되는지」를 붙인다.

새 기준은 모든 학생에게 한꺼번에 적용되지 않는다. 누구부터인지는 규정 맨 뒤의 「부칙」에 적는다. 그런데 서비스가 읽는 규정
글은 부칙을 뺀 본문이다. 부칙마다 제1조가 되풀이돼 검색을 흐리기 때문이다. 그래서 조문만 받은 AI는 「복수전공 43학점」까지만
답하고, 2027학년도 1학기 신청자부터라는 말은 하지 못했다.

이 파일은 지금도 학생에게 닿는 부칙을 우리 말로 짧게 적어 둔 목록(`SCOPES`)이다. 책의 본문 옆에 붙여 둔 쪽지와 같다. 검색이
고른 조문에 그 기준이 들어 있을 때만 쪽지를 함께 보낸다.

- 근거 카드: 인용한 조각에 든 기준의 쪽지를 보인다(응답의 `citations[].applies_to`). AI가 꺼져 있어도 나온다.
- AI에 보내는 글: 질문이 물은 기준의 쪽지만 그 기준이 적힌 줄 끝에 적는다. 졸업을 묻는 질문마다 모두 적었더니 모델이
  부칙에 없는 사회봉사1에도 「2025학년도부터」를 지어 붙였다(2026-12-28 실제 모델).
- 질문에 입학 연도가 있으면 그 줄을 그해에 입학한 학생의 기준으로 고쳐 적는다. 쪽지만 보내면 모델이 「24학번」과
  「2025학년도 입학자부터」를 견주지 못하고 24학번에게 1,000점이라고 답했다(같은 날 실제 모델). 근거 카드의 조문은 원문 그대로다.

규정이 바뀌면 이 목록도 고친다. 쪽지마다 그 기준이 적힌 줄에 있어야 하는 말을 숫자까지 적어 두었으므로, 숫자가 바뀐 새 글에는
틀린 쪽지가 붙지 않고 빠진다. 빠진 쪽지는 `api/scripts/eval_retrieval.py`가 알려 준다.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple
from unicodedata import digit, normalize

from app.services.localize import Lang, pick


# 쪽지는 이 규정에만 붙인다. 문서 이름의 끝을 본다. 학칙에도 번호가 같은 다른 조가 있다.
DOCUMENT = "학사운영 규정"
# AI에 보내는 조문에서 쪽지 앞에 붙이는 말. 모델이 그대로 옮겨도 읽히는 문장이 되고, 어디에 적힌 것인지도 알 수 있다.
SOURCE_WORDS = "부칙에 따라"
# 쪽지를 적은 조문을 보낼 때만 질문 뒤에 더하는 줄.
INSTRUCTION = f"조문에 「{SOURCE_WORDS}」로 시작하는 문장이 붙은 기준을 답에 쓰면, 그 문장의 내용도 답에 함께 씁니다."
# 쪽지를 적은 줄에 「다만」이 있으면 이어 적는 말. 이 말이 없으니 모델이 쪽지만 옮기고, 같은 줄의 「외국인 학생은 제외」나
# 다른 전공의 학점을 빠뜨렸다(2026-12-29 실제 모델).
EXCEPTION_INSTRUCTION = "조문에 적힌 다른 조건과 제외되는 학생도 그대로 씁니다."
# 졸업요건을 통째로 물었을 때 이어 적는 말. 「21학번인데 졸업 조건 다 알려줘」의 답이 1호부터 시작해, 목록 앞에 적힌 이 둘이 자주
# 빠졌다(같은 날 실제 모델). 졸업을 물은 다른 질문에는 적지 않는다. 적으니 「24학번인데 졸업요건이 26학번이랑 달라?」에도 목록만 늘어놓았다.
# 외국어 질문에도 적지 않는다. 조문은 이 둘을 숫자 없이 「학칙 제23조」, 「제64조」로만 가리켜, 힌디어 답이 「6학기」, 「평점 43.0」을 지어냈다.
LIST_INSTRUCTION = "목록 앞에 적힌 수업연한과 졸업학점도 씁니다."

# 조문 안의 개정 날짜(「<신설 2025. 2. 7.>」). 쪽지를 적으면 모델이 이 날짜도 누구부터인지로 읽어, 부칙에 없는 기준에
# 「2025학년도 입학자부터」를 지어 붙였다(2026-12-28 실제 모델). 그래서 쪽지를 적은 글에서는 뺀다.
_AMENDMENT_DATE = re.compile(r"\s*<[^<>]*\d{4}\s*\.[^<>]*>")
# 언제 고쳤는지 물은 질문이면 개정 날짜가 답이므로 남긴다.
_ASKS_AMENDMENT = re.compile(r"개정|신설|바뀌|바뀐|바꼈|바꿨|변경")
# 쪽지의 괄호 속 말(「편입생 500점」, 「4학기가 남아 있었으면 500점」). 카드에만 보인다. AI에 보내면 모델이 질문한 학생의 점수로 읽었다.
_IN_BRACKETS = re.compile(r"\([^()]*\)")
# 쪽지의 첫 문장. 누구부터인지만 적혀 있다.
_FIRST_SENTENCE = re.compile(r"[^.]*\.")

_ARTICLE_NUMBER = re.compile(r"제\d+조(?:의\d+)?")
_ROW_NUMBER = re.compile(r"\s*(?:\d+\.|[①-⑳]|[가-하]\.)?\s*")  # 줄 맨 앞의 항·호·목 번호
_NOTHING = r"(?!)"  # 어떤 글과도 맞지 않는 식

# 질문에 적힌 입학 연도. 띄어쓰기를 지운 질문에서 찾는다. 「24학번부터」처럼 여러 해를 말한 것은 고르지 않는다.
_YEAR = r"(?<!\d)(?:19|20)\d\d(?!\d)"
_SHORT_YEAR = r"(?<!\d)(?:19|20)?\d\d(?!\d)"
_NOT_A_RANGE = r"(?!자?생?(?:부터|까지|이전|이후|이상|이하|밑|아래|위)|及?以[前后]|之[前后]|起)"
_NOT_AN_ENGLISH_RANGE = r"(?!(?:or|and)(?:later|earlier|after|before)|onward)"
_ADMISSION_YEAR = re.compile(
    rf"""
    ({_SHORT_YEAR}(?:[~∼\-–,、·/]{_SHORT_YEAR})*)(?:학번|级){_NOT_A_RANGE}                       # 24학번, 2024级
    |학번[은이:]?({_SHORT_YEAR})(?!학점|점)                                                      # 학번은 24
    |({_SHORT_YEAR})(?:학년도|년도|년)?에?(?:\d{{1,2}}월에?|[12]학기에?)?(?:입학|신입|들어[왔온]){_NOT_A_RANGE}  # 2024년에 입학
    |({_SHORT_YEAR})(?:학년도|년도|년)에[^\d?.]{{1,12}}?(?:입학[했한]|들어왔)                       # 2024년에 컴공 입학했는데
    |입학(?:년도|연도|학년도|한해)?[은는이가:]?({_YEAR})                                        # 입학 연도는 2024년
    |(?:entered|enroll?ed|admitted)[a-z]{{0,24}}?(?<!from)(?<!since)(?<!before)(?<!after)(?<!until)({_YEAR}){_NOT_AN_ENGLISH_RANGE}  # I entered in 2024
    |started(?:at[a-z]{{1,20}}?|univ[a-z]*?|college|school|studying|here)?in({_YEAR})               # I started in 2024
    |({_YEAR})(?:entrant|intake|student)                                                        # I'm a 2024 student
    |({_YEAR})(?:学?年度?)?(?:\d{{1,2}}月)?入学                                                 # 2024年入学
    |({_YEAR})में[^\d।?]{{0,24}}?(?:प्रवेश|दाख\u093c?िला|एडमिशन)                                   # 2024 में प्रवेश
    |(?:प्रवेश|दाख\u093c?िला|एडमिशन)[^\d।?]{{0,16}}?({_YEAR})में                                   # एडमिशन 2024 में
    """,
    re.VERBOSE,
)
# 질문한 학생이 아니라 견줄 상대의 학번을 말한 것(「신입생인데 졸업요건 24학번이랑 똑같아?」)
_COMPARED_YEAR = re.compile(
    r"(?:학번|입학[생자])때?(?:졸업(?:요건|조건|기준))?(?:이?랑|하고|보다|[과와]).{0,12}(?:같(?!이)|다르|다른|달라|똑|차이|비교)"
    r"|[和跟与比](?:20)?\d\d级"
)
# 목록의 기준은 모두 학부생의 것이다. 대학원생의 질문에는 쪽지를 적지 않는다. 학·석사연계과정이나 대학원에 가려는 학생은 학부생이다.
_GRADUATE_SCHOOL = re.compile(
    r"(?:대학원|(?<!학)(?<!학[^가-힣])석사|박사)(?!(?:과정)?(?:에|으로|을|도)?(?:가|갈|간|진학|준비|생각|지원|희망|합격|붙))"
)
_TRANSFER_STUDENT = r"편입|transfer|编入|插班|ट्रांसफर"
# 기준이 따로 정해진 학생들. 질문에 이 말이 있으면 입학 연도만으로 그 학생의 기준을 말할 수 없다.
_SPECIAL_STUDENT = (
    rf"{_TRANSFER_STUDENT}|외국인|유학생|재외국민|(?:it|아이티)융합|재직자|만학도|재입학|수료|international|foreign|overseas|readmi"
    r"|留学生|国际生|国际学生|外籍|外国|再入学|结业|विदेशी|अंतरराष्ट्रीय|अंतर्राष्ट्रीय|इंटरनेशनल|फॉरेन"
)


class Rewrite(NamedTuple):
    """질문한 학생에게 맞지 않는 줄을 AI에 어떻게 고쳐 보내는지. 새 숫자를 그대로 두면 모델이 그 숫자로 답했다."""

    old: str  # 줄에서 바꿀 말(정규식). `Scope.places`의 말 안에 있어야, 쪽지가 붙은 줄은 언제나 고쳐진다.
    new: str
    note: str = ""  # 고친 줄 끝에 적을 쪽지. `{years}`는 질문에 적힌 입학 연도로 바뀐다. 비우면 그 기준의 쪽지를 그대로 적는다.


@dataclass(frozen=True)
class Scope:
    """기준 하나와 그것이 누구부터 적용되는지."""

    # (조 번호, 그 기준이 적힌 줄에 모두 있어야 하는 말)들. 첫 자리는 기준의 숫자가 적힌 줄이다.
    # 첫 자리의 줄이 규정 글에 그대로 있어야 나머지 자리에도 붙인다.
    places: tuple[tuple[str, tuple[str, ...]], ...]
    # 질문에서 이 기준을 부르는 말(정규식). 띄어쓰기를 지운 질문에서 찾는다.
    names: str
    ko: str
    en: str
    zh: str
    hi: str
    # 다른 기준을 부르는 말. 질문이 이것만 말했으면 이 기준을 물은 것이 아니다.
    others: str = _NOTHING
    # 조 전체를 묻는 말. 기준 이름 없이 이 말만 있으면 이 기준도 물은 것으로 본다. 비우면 이름을 부른 질문에만 붙인다.
    whole: str = _NOTHING
    # 목록을 통째로 달라는 말. 이 말이 있으면 다른 기준을 함께 말했어도(「졸업요건 학점 포함해서 다 알려줘」) 이 기준도 물은 것으로 본다.
    listing: str = _NOTHING
    # 알려 달라는 말 없이 목록을 통째로 물은 말. 받은 질문에서만 찾는다. 모델이 외국어 질문을 「졸업 요건」 넉 자로 옮길 때가 많아, 검색어에서
    # 찾으면 마일리지만 물은 질문에도 다른 기준의 쪽지가 붙는다.
    short_listing: str = _NOTHING
    # 질문에 꼭 있어야 하는 말. 외국인 학생에게만 정한 기준처럼, 다른 학생의 질문에 붙으면 안 되는 쪽지에 적는다.
    only_if: str = ""
    # 이 기준을 따르는 첫 입학 연도. 입학 연도로 나뉘지 않으면 0이다.
    since: int = 0
    # 쪽지가 말하는 마지막 입학 연도. 질문한 학생이 그 뒤에 입학했으면 AI에 쪽지를 보내지 않는다. 보내니 23학번의 답에
    # 「2023학년도까지 입학한 학생은 이수한 것으로 봅니다」라고 해를 바꾸어 적었다(2026-12-29 실제 모델).
    until: int = 0
    # 그보다 먼저 입학한 학생에게 보낼 줄. 그해에 입학한 누구에게나 맞는 말이어야 한다. 5년제인 건축학전공에는 1,000점을 채워야 하는
    # 2024학년도 입학자도 있으므로 「1,000점이 아니다」라고 적지 않는다. 「1,000점 대신 …」이라고 적어도 모델은 열 번에 네 번 1,000점이라고 답했다.
    # 쪽지에 `since`의 「○학년도」가 있으면 새 기준도 말하는 줄이므로, 여러 학번을 견준 질문에도 쓴다.
    earlier: Rewrite | None = None
    # 편입생에게 보낼 줄. 조문이 편입생의 숫자를 따로 적은 기준에만 있다.
    transfer: Rewrite | None = None
    # 위의 둘에 들지 않는 누구에게나 보낼 줄. 조문이 새 기준을 다른 기준과 한데 묶어 적었을 때 푼다. 바꿀 말이 없으면 쪽지만 적는다.
    always: Rewrite | None = None

    def text(self, lang: Lang) -> str:
        return pick(lang, self.ko, self.en, self.zh, self.hi)

    def is_asked(self, question: str, message: str = "") -> bool:
        """질문이 이 기준을 물었는지. 다른 기준만 콕 집어 물었거나 대학원생의 질문이면 아니다.

        `question`은 한국어 검색어, `message`는 받은 질문이다. 모델은 중국어 「里程」을 「학점」으로 옮기기도 해 이름은 둘 다에서 찾는다.
        """

        question, message = _squeezed(question), _squeezed(message)
        if _GRADUATE_SCHOOL.search(question) or not re.search(self.only_if, f"{question} {message}"):
            return False
        if re.search(self.listing, question):
            return True
        name = re.compile(f"(?P<this>{self.names})|(?P<other>{self.others})")
        named = {found.lastgroup for text in (question, message) for found in name.finditer(text)}
        return "this" in named or (not named and re.search(self.whole, question) is not None)

    def goes_by_year(self, words: str) -> bool:
        """입학 연도만으로 이 기준을 따르는지 말할 수 있는지. `words`는 띄어쓰기를 지운 질문이다."""

        return bool(self.since) and (bool(self.only_if) or re.search(_SPECIAL_STUDENT, words) is None)


# 마일리지와 지도교수 상담을 외국어로 부르는 말. 모델이 한국어 검색어에 「里程」을 「학점」으로, 「परामर्श」(상담)를 「확인」으로 옮기기도 해
# 받은 질문에서도 찾는다.
_FOREIGN_MILEAGE = r"mileage|里程|माइलेज"
_FOREIGN_COUNSELING = (
    r"advis[eo]rcounsel|指导教授(?:咨询|面谈)|(?<!करियर)(?:सलाहकार|एडवाइ.{0,3}र).{0,14}(?:परामर्श|काउंसलिंग)"
)
# 졸업을 묻는 질문이 콕 집어 말하는 것들. 이 가운데 하나를 말했으면 그것만 물은 것으로 본다.
_GRADUATION_WORDS = (
    r"취업|진로|심리상담|지도교수|상담|마일리지|비교과|자기주도|평점|성적|학점|논문|작품|시험|인증|봉사|전공필수|교양필수|필수과목"
    r"|영어|토익|토픽|토피크|topik|외국어|한국어(?!로)|캡스톤|조기졸업|유예|수료|재학연한|증명"
    rf"|{_FOREIGN_MILEAGE}|{_FOREIGN_COUNSELING}"
)
# 졸업에 필요한 것을 통째로 묻는 말. 「토익 점수 졸업 기준 알려줘」는 토익만 물은 것이라 첫 줄에서 뺀다.
_GRADUATION_LIST = (
    rf"^(?!.*(?:{_GRADUATION_WORDS})(?:점수|활동|관련)?졸업(?:요건|조건|기준))"
    r".*(?<!조기)졸업(?:에|하는데)?(?:필요한)?(?:요건|조건|기준)(?:[을를이은는도좀다싹]|전부|모두)*(?:알려|말해|정리|뭐(?!가(?:다[르른]|달|바))|뭔|무엇|어떻게[되돼]|궁금(?!한))"
    r"|(?<!조기)졸업.{0,4}(?:이랑|하고|[과와,])(?:졸업)?(?:요건|조건|기준)|(?<!조기)졸업(?:요건|조건|기준)(?:이랑|하고|[과와,])졸업"
    r"|(?<!조기)졸업(?:에|하는데)?(?:필요한)?(?:요건|조건|기준).{0,20}(?:전부|모두|다알려|다말해|포함해|포함하여|등등)"
    r"|말고.{0,6}졸업(?:에|하려면|할때|하는데).{0,8}(?:뭐|무엇|또|더)|졸업.{0,20}말고.{0,6}(?:또|더|(?:뭐|무엇).?필요)"
)
# 「졸업 조건」, 「졸업하려면 뭐 해야 돼?」처럼 알려 달라는 말 없이 목록을 통째로 물은 말.
_SHORT_GRADUATION_LIST = (
    rf"^(?!.*(?:{_GRADUATION_WORDS})).*(?<!조기)졸업(?:(?:필수|필요)?(?:요건|조건|기준)[?!.]*$"
    r"|을?(?:하려면|할려면|하기위해|에|까지|할때)[는서]?(?:뭐|뭘|무엇|무얼|필수|꼭|어떤(?!학위)).{0,15}$)"
)

SCOPES: tuple[Scope, ...] = (
    # 제81차 개정(2026-12-24) 부칙. 39학점은 고치기 전 조문이 이름을 적지 않은 전공에 정한 학점이다. 같은 줄의 컴퓨터공학전공은 전부터
    # 43학점이므로, 39학점이 어느 전공의 것인지 쪽지에 한 번 더 적는다. 적지 않으니 모델이 두 전공 모두 39학점이라고 했다.
    # 조문은 두 전공을 한데 묶어 적었다. 묶은 채로 쪽지를 적으니 모델이 컴퓨터공학전공에도 「2027학년도 신청자부터」를 붙였고, 이 전공만 줄에서
    # 빼니 이번에는 쪽지를 두고도 50학점이라고 답했다. 그래서 숫자가 그대로인 두 전공에는 신청한 때와 상관없다고 적고, 이 전공은 그 문장의
    # 맨 뒤에 신청한 때별 학점으로 적는다(2026-12-29 실제 모델).
    Scope(
        places=(("제56조", ("인공지능공학전공", "43학점", "39학점")),),
        # 「인공지능공학전공인데 경영 복수전공하면」의 인공지능공학은 복수전공이 아니라 지금 전공이다.
        # 「43학점은 2027년부터야?」처럼 전공 이름 없이 언제부터인지 물은 것도 이 기준을 물은 것이다.
        names=(
            r"인공지능(?!(?:공학)?(?:전공|학과|과)?(?:인데|이고|이라|학생|생인|다니|재학|소속))|(?<![a-z])ai(?![a-z])"
            r"|43학점.{0,14}(?:언제|누구|부터|2027)|2027.{0,14}43학점"
        ),
        # 인공지능공학전공은 컴퓨터공학부에 있다. 학부 이름만 말한 질문은 복수전공을 통째로 물은 것으로 본다. 「복수전공 학점」을
        # 붙이면 「공학」이 생기므로 뒤 글자도 본다.
        others=r"(?<!컴퓨터)공학(?![점생기위])|컴퓨터공학(?!부)|컴공|소프트웨어|소웨|솦|자연과학|인문사회|경영",
        whole=r"(?:(?:복수|이중|제2|다)전공|복전).*(?:학점|이수|누구|부터|몇|조건|요건|기준)|(?:학점|이수).*(?:(?:복수|이중|제2|다)전공|복전)",
        only_if=r"(?:복수|이중|제2|다)전공|복전|43학점",
        always=Rewrite(
            r"\s*및\s*\S*\s*인공지능공학전공의\s*복수전공은\s*각각\s*(43학점\s*이상),\s*([^,.]*복수전공은)\s*(50학점\s*이상)\s*이수하여야\s*한다\.",
            r"의 복수전공은 신청한 때와 상관없이 \1, \2 신청한 때와 상관없이 \3,",
            "컴퓨터공학부 인공지능공학전공의 복수전공은 2027학년도 1학기에 신청하는 학생부터 43학점 이상, 그 전에 신청한 학생은 39학점 이상 이수하여야 한다.",
        ),
        ko=(
            "인공지능공학전공의 복수전공 43학점은 2027학년도 1학기에 신청하는 학생부터 적용됩니다."
            " 그 전에 인공지능공학전공을 복수전공으로 신청한 학생은 39학점입니다."
        ),
        en=(
            "The 43 credits for a double major in Artificial Intelligence Engineering apply to students who apply for it"
            " from semester 1 of 2027. Students who applied for Artificial Intelligence Engineering earlier need 39 credits."
        ),
        zh="人工智能工程专业双专业的43学分，自2027学年第1学期申请的学生起适用。此前申请人工智能工程专业双专业的学生为39学分。",
        hi=(
            "आर्टिफ़िशियल इंटेलिजेंस इंजीनियरिंग में डबल मेजर के 43 क्रेडिट उन छात्रों पर लागू हैं जो 2027 के सेमेस्टर 1 से इसके लिए आवेदन करते हैं।"
            " इससे पहले आर्टिफ़िशियल इंटेलिजेंस इंजीनियरिंग के लिए आवेदन करने वालों के लिए 39 क्रेडिट हैं।"
        ),
    ),
    # 제73차 개정(2025-02-07) 부칙 제3조. 2025학년도 입학자는 여덟 학기가 모두 남아 있었으므로 1,000점이다.
    Scope(
        places=(
            ("제195조", ("비교과 마일리지", "1,000점(편입생 500점)")),
            ("제196조", ("비교과 마일리지", "졸업요건")),
        ),
        names=rf"마일리지|비교과|자기주도|{_FOREIGN_MILEAGE}",
        others=_GRADUATION_WORDS,
        whole=r"졸업|학위",
        listing=_GRADUATION_LIST,
        short_listing=_SHORT_GRADUATION_LIST,
        since=2025,
        earlier=Rewrite(
            r"1,000점\s*\(편입생\s*500점\)", "2025년 3월 1일에 남아 있던 학기마다 125점",
            "{years}학년도 입학자는 2025년 3월 1일에 남아 있던 학기마다 125점씩입니다.",
        ),
        transfer=Rewrite(
            r"1,000점\s*\(편입생\s*500점\)", "500점(편입생 기준)",
            "편입생의 비교과 마일리지 500점은 2025학년도에 편입한 학생부터 적용됩니다. 그 전에 편입한 학생은 2025년 3월 1일에 남아 있던 학기마다 125점입니다.",
        ),
        ko=(
            "비교과 마일리지 1,000점(편입생 500점)은 2025학년도 입학자부터 적용됩니다. 그 전에 입학한 학생은 2025년 3월 1일에"
            " 남아 있던 학기마다 125점입니다(4학기가 남아 있었으면 500점). 수료생은 바뀌기 전 기준을 따릅니다."
        ),
        en=(
            "The 1,000 extracurricular mileage points (500 for transfer students) apply to students admitted in 2025 or later."
            " Students admitted earlier need 125 points for each semester they had left on March 1, 2025 (500 points if 4 semesters were left)."
            " Students who had already completed their coursework without graduating follow the previous rule."
        ),
        zh=(
            "非学科里程1,000分（编入生500分）适用于2025学年及以后入学者。此前入学者以2025年3月1日剩余的学期计，每学期125分（剩余4个学期为500分）。"
            "已结业的学生适用修订前的标准。"
        ),
        hi=(
            "पाठ्येतर माइलेज के 1,000 अंक (ट्रांसफ़र छात्रों के लिए 500) 2025 या उसके बाद प्रवेश लेने वालों पर लागू हैं। इससे पहले प्रवेश लेने वालों को 1 मार्च 2025 को बाकी"
            " हर सेमेस्टर के लिए 125 अंक चाहिए (4 सेमेस्टर बाकी थे तो 500 अंक)। जिनका सिर्फ़ ‘पाठ्यक्रम पूरा’ माना गया है, उन पर पुराना नियम लागू है।"
        ),
    ),
    # 제76차 개정(2025-12-22) 부칙.
    Scope(
        places=(
            ("제195조", ("지도교수 상담", "2회")),
            ("제196조", ("지도교수 상담",)),
        ),
        names=rf"지도교수.{{0,4}}(?:면담|만나)|(?<!진로)(?<!취업)(?<!심리)상담|{_FOREIGN_COUNSELING}",
        others=_GRADUATION_WORDS,
        whole=r"졸업|학위",
        listing=_GRADUATION_LIST,
        short_listing=_SHORT_GRADUATION_LIST,
        since=2026,
        earlier=Rewrite(r".+", "‘지도교수 상담’은", "{years}학년도 입학자에게는 적용되지 않습니다. 2026학년도 신입생부터 2회 이상 이수합니다."),
        ko="지도교수 상담 2회는 2026학년도 신입생부터 적용됩니다. 그 전에 입학한 학생에게는 적용되지 않습니다.",
        en=(
            "The 2 sessions of advisor counseling apply to new students from 2026. They do not apply to students admitted earlier."
        ),
        zh="指导教授咨询2次自2026学年新生起适用。不适用于此前入学的学生。",
        hi="सलाहकार प्रोफ़ेसर के 2 परामर्श सत्र 2026 के नए छात्रों से लागू हैं। इससे पहले प्रवेश लेने वालों पर ये लागू नहीं हैं।",
    ),
    # 제53차 개정(2019-02-28) 부칙 제2조. 해당하는 학생이 드물어, 이 기준을 콕 집어 물을 때만 붙인다.
    Scope(
        places=(
            ("제195조", ("취업진로교육", "졸업의무과정")),
            ("제196조", ("취업진로교육", "졸업의무과정")),
        ),
        names=r"(?:취업|진로).{0,4}교육",
        until=2019,
        ko=(
            "2019학년도까지 입학한 학생은 2019년 3월 전에 지난 학기의 취업진로교육만 이수한 것으로 봅니다. 그 뒤 학기의 것은 이수해야 합니다."
        ),
        en=(
            "Students admitted in 2019 or earlier are treated as having completed career education only for the semesters before March 2019."
            " They still need to complete it for later semesters."
        ),
        zh="2019学年及以前入学者，仅视为已修完2019年3月以前各学期的就业教育。此后各学期的就业教育仍须修读。",
        hi=(
            "2019 या उससे पहले प्रवेश लेने वालों की सिर्फ़ मार्च 2019 से पहले के सेमेस्टरों की करियर शिक्षा पूरी मानी जाती है।"
            " उसके बाद के सेमेस्टरों की करियर शिक्षा उन्हें पूरी करनी होगी।"
        ),
    ),
    # 제59차 개정(2020-12-23) 부칙 제2조. 그 부칙은 재외국민도 말하지만, 조문에서는 2023년에 재외국민이 빠졌다.
    Scope(
        places=(("제49조의2", ("(한국어교과) 18학점을 포함하여", "20학점")),),
        names=r"교양|한국어",
        others=r"전공|학문기초|인증|인정|편입|교환",
        whole=r"학점|과목|이수|수업",
        only_if=r"외국인|유학생|한국어(?:교과|교양|과목|수업|강의)|韩国语课|韩语课|korean(?:class|course)|कोरियाई(?:भाषा)?(?:की)?(?:कक्षा|कोर्स)",
        since=2021,
        earlier=Rewrite(
            r"\S*\(한국어교과\)\s*18학점을\s*포함하여\s*", "",
            "{years}학년도에 입학한 외국인 학생은 한국어교과 없이 교양 20학점 이상입니다. 한국어교과 18학점은 2021학년도 입학자부터 적용됩니다.",
        ),
        ko=(
            "외국인 학생이 한국어교과 18학점을 넣어야 하는 기준은 2021학년도 입학자부터 적용됩니다. 2020학년도까지 입학한 외국인 학생은"
            " 교양 구분 없이 20학점 이상입니다."
        ),
        en=(
            "For international students, the rule that includes 18 credits of Korean language courses applies to those admitted in 2021 or later."
            " International students admitted in 2020 or earlier need at least 20 general education credits of any type."
        ),
        zh=(
            "外国学生须包含韩国语课程18学分的标准适用于2021学年及以后入学者。2020学年及以前入学的外国学生不分通识类别，须修满20学分以上。"
        ),
        hi=(
            "विदेशी छात्रों के लिए कोरियाई भाषा के 18 क्रेडिट वाला नियम 2021 या उसके बाद प्रवेश लेने वालों पर लागू है। 2020 या उससे पहले प्रवेश लेने वाले"
            " विदेशी छात्रों को किसी भी तरह की सामान्य शिक्षा के कम से कम 20 क्रेडिट चाहिए।"
        ),
    ),
    # 제73차 개정(2025-02-07) 부칙 제2조.
    Scope(
        places=(("제14조", ("전공 배정", "1학년 말")),),
        names=r"(?:전공|학과|학부)(?!지도|교수).{0,4}배정|(?<!교수)(?<!교수님)배정.{0,4}(?:전공|학과|학부)",
        until=2025,
        ko="2025학년도 이전에 바뀌기 전 학과로 입학한 학생은 바뀐 뒤의 전공에 배정된 것으로 봅니다.",
        en="Students who entered one of the former departments in 2025 or earlier are treated as already assigned to the major that replaced it.",
        zh="2025学年及以前入学于调整前学科的学生，视为已分配至调整后的专业。",
        hi="2025 या उससे पहले पुराने विभाग में प्रवेश लेने वाले छात्र उसकी जगह बने मेजर में आवंटित माने जाते हैं।",
    ),
)


def _squeezed(text: str) -> str:
    return "".join(normalize("NFKC", text).casefold().split())


def _has(row: str, marks: Sequence[str]) -> bool:
    row = _squeezed(row)
    return all(_squeezed(mark) in row for mark in marks)


def _spot(scope: Scope, citation: Mapping) -> tuple[int, int] | None:
    """인용한 조각에서 그 기준이 적힌 곳. (몇째 자리인지, 몇째 줄인지)이고, 없으면 None이다."""

    number = _ARTICLE_NUMBER.match(citation["article_path"])
    if number is None or not citation["document"].endswith(DOCUMENT):
        return None
    for place, (article, marks) in enumerate(scope.places):
        if article == number.group():
            for row, line in enumerate(citation["snippet"].split("\n")):
                if _has(line, marks):
                    return place, row
    return None


@lru_cache(maxsize=64)
def _in_force(scope: Scope, source: str) -> bool:
    """기준의 숫자가 적힌 줄이 규정 글에 그대로 있는지. 규정 글은 서버가 뜰 때 한 번 읽으므로 답을 외워 둔다."""

    return any(_has(line, scope.places[0][1]) for line in source.split("\n"))


def card_notes(citation: Mapping, source: str, question: str = "", lang: Lang = "ko") -> list[str]:
    """근거 카드에 보일 쪽지들. 질문이 물은 기준을 앞에 둔다. `source`는 그 조각을 잘라 낸 규정 글 전체다."""

    asked = {scope for scope in SCOPES if scope.is_asked(question)}
    found = [
        scope for scope in SCOPES
        if _spot(scope, citation) is not None and (scope.whole != _NOTHING or scope in asked) and _in_force(scope, source)
    ]
    return [scope.text(lang) for scope in sorted(found, key=lambda scope: scope not in asked)]


def admission_years(question: str) -> tuple[list[int], bool]:
    """질문에 적힌 입학 연도들과, 적힌 학번이 견줄 상대의 것인지."""

    text = "".join(str(digit(c)) if c.isdecimal() else c for c in _squeezed(question))  # 힌디어 숫자(२०२४)도 읽는다.
    written = " ".join(found[found.lastindex] for found in _ADMISSION_YEAR.finditer(text))
    years = {int(year) + (0 if len(year) == 4 else 1900 if year > "50" else 2000) for year in re.findall(r"\d+", written)}
    return sorted(years), _COMPARED_YEAR.search(text) is not None


class AiNotes(NamedTuple):
    """AI에 보내는 글에 더할 것. 쪽지가 없으면 조문은 그대로이고 지시는 빈 글이다."""

    snippets: list[str]  # AI에 보낼 조문들
    instruction: str = ""  # 질문 뒤에 더할 지시


def ai_notes(citations: Sequence[Mapping], question: str, message: str) -> AiNotes:
    """질문이 물은 기준의 쪽지를 그 기준이 적힌 줄 끝에 적는다. 적을 것이 없으면 조문을 한 글자도 바꾸지 않는다.

    카드에 붙은 쪽지 가운데에서 고른다. 같은 기준이 두 조문에 있으면 숫자가 적힌 조문에만 적는다. `question`은 한국어 검색어,
    `message`는 받은 질문이다. 외국어 질문을 검색어로 바꾸면 입학 연도나 유학생이라는 말이 빠지기도 해, 받은 질문도 본다.

    질문에 입학 연도가 있으면 그해에 입학한 학생에게 맞는 말만 적는다. 그 학생이 따르지 않는 기준은 줄을 그해의 것으로 고쳐 적는다.
    마일리지만 물은 22학번에게 모델이 다른 요건까지 늘어놓으며 지도교수 상담 2회를 적은 일이 있어, 입학 연도로 나뉘는 기준을 하나라도
    물었으면 묻지 않은 기준의 줄도 함께 고친다. 하나도 묻지 않았으면 고치지 않는다. 「지도교수 상담은 적용되지 않습니다」를 보내니
    모델이 취업진로상담도 하지 않아도 된다고 답했다(2026-12-29 실제 모델). 외국인 학생의 한국어교과처럼 특정한 학생의 기준만 물었을 때도
    고치지 않는다. 한국어 수업을 물은 학생에게 「2023학년도 입학자에게는 적용되지 않아서」 듣지 않아도 된다고 답했다(같은 날 실제 모델).

    여러 학번을 말했거나 다른 학번과 견주어 물었으면 새 기준도 답에 있어야 한다. 고친 줄에 새 기준이 남지 않는 마일리지는 이때 고치지 않고
    쪽지를 모두 적는다. 24학번의 줄로 고쳐 보내니 신입생에게 24학번의 기준만 답했고, 모든 줄에 쪽지만 적으니 25학번도 지도교수 상담을 2회
    받아야 한다고 답했다(같은 날 실제 모델).
    """

    pages = [citation["snippet"].split("\n") for citation in citations]
    (years, compared), words = admission_years(message), _squeezed(f"{question} {message}")
    transfer = re.search(_TRANSFER_STUDENT, words) is not None
    by_year = {scope for scope in SCOPES if years and scope.goes_by_year(words)}
    asked = {scope for scope in SCOPES if scope.is_asked(question, message) and not (scope.until and years and min(years) > scope.until)}
    asks_by_year = any(scope in by_year and not scope.only_if for scope in asked)
    orders = []
    for scope in SCOPES:
        texts = {scope.ko, scope.en, scope.zh, scope.hi}
        spots = [
            (*spot, index) for index, citation in enumerate(citations)
            if texts.intersection(citation.get("applies_to", ())) and (spot := _spot(scope, citation)) is not None
        ]
        before = [year for year in years if year < scope.since] if scope in by_year else []  # 이 기준을 따르지 않는 해
        # 고친 줄에도 새 기준이 적히거나, 말한 학번이 모두 따르지 않고 견줄 상대의 것도 아닐 때 고친다.
        outdated = bool(before) and (f"{scope.since}학년도" in scope.earlier.note or (len(before) == len(years) and not compared))
        if spots and (scope in asked or (outdated and asks_by_year and not scope.only_if)):
            _, row, index = min(spots, key=lambda spot: spot[0])
            line, note = pages[index][row], _IN_BRACKETS.sub("", scope.ko)
            if scope in by_year and not before:  # 그 전 학생의 기준까지 적으면 모델이 그것도 질문한 학생의 것처럼 답했다.
                note = _FIRST_SENTENCE.match(note).group()
            if rewrite := (transfer and scope.transfer) or (outdated and scope.earlier) or scope.always:
                start = _ROW_NUMBER.match(line).end()
                line = line[:start] + re.sub(rewrite.old, rewrite.new, line[start:], count=1)
                note = rewrite.note.format(years="·".join(map(str, before))) or note
            pages[index][row] = f"{line} {SOURCE_WORDS} {note}"
            if scope in asked:
                orders.append(INSTRUCTION)
                if "다만" in line:
                    orders.append(EXCEPTION_INSTRUCTION)
                if re.search(f"{scope.listing}|{scope.short_listing}", _squeezed(message)) and "졸업학점" in citations[index]["snippet"]:
                    orders.append(LIST_INSTRUCTION)
    snippets = ["\n".join(rows) for rows in pages]
    changed = any(snippet != citation["snippet"] for snippet, citation in zip(snippets, citations, strict=True))
    if changed and _ASKS_AMENDMENT.search(question) is None:
        snippets = [_AMENDMENT_DATE.sub("", snippet) for snippet in snippets]
    return AiNotes(snippets, " ".join(dict.fromkeys(orders)))


def out_of_date(source: str) -> list[str]:
    """규정 글에 자리가 없어 붙지 않는 쪽지들. 새 개정본으로 바꿀 때 목록에서 고칠 곳을 찾는 데 쓴다."""

    return [f"{scope.places[0][0]}({', '.join(scope.places[0][1])})" for scope in SCOPES if not _in_force(scope, source)]

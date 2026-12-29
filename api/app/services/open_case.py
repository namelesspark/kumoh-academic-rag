"""조문이 넓게만 적은 일을 물었는지 알아보고, 그때만 AI에게 더 보낼 글을 둔다.

휴학 연장은 규정에 「사유가 있으면 위원회가 심의한다」고만 적혀 있다. 그런데 「창업 준비로 휴학 연장 가능해?」라고 물으면
모델은 「안 됩니다」라고 잘라 말했다(2026-12-28 실제 모델). 조문에 없는 말이다. 이런 질문에만 지침을 더 보내,
조문의 조건을 쓰고 물은 사정이 해당하는지는 적혀 있지 않다고 밝히게 한다.

- 더 보낼 질문은 이 파일의 규칙이 고른다. 예, 아니요로 답하는 질문이고(`asks_whether`), 찾은 조문에 넓은 조건이 있을 때다(`leaves_open`).
  「5번으로 나눠 낼 수 있어?」처럼 숫자를 대고 물은 질문은 뺀다(`compares_a_number`). 조문의 숫자와 견주면 답이 나온다.
  물은 일이 찾은 조문에 나오지 않아도 뺀다(`names_the_matter`). 규정에 없는 일을 물은 것이다.
- 다른 질문이 받는 글은 한 글자도 바뀌지 않는다. 모든 질문에 보냈더니 「결석 몇 번 하면 F야?」처럼 근거를 못 찾아
  보류하던 질문에 무관한 조문으로 답하는 일이 늘었다.
- 잘못 골라도 해는 작다. 놓친 질문은 전처럼 답한다. 더 고른 질문은 지침을 조금 더 받고, 「적혀 있지 않습니다」뿐인 답이 보류로 바뀐다.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass


# --- AI에게 더 보낼 글 -------------------------------------------------------------------------------------------

# 1. 규칙 2 뒤에 잇는 글. 답의 예에는 실제 낱말 대신 △△과 ○○을 쓴다. 실제 낱말(이사, 자전거)을 쓰니 다른 질문의 답에 새어 나왔다.
OPEN_CASE_RULES = (
    " 조문에 적힌 조건으로 답이 나오면 된다거나 안 된다고 분명히 씁니다."
    "\n   - 질문에 적힌 사정(△△)이 조문에 없고 조문이 「부득이한 사유」, 「정당한 사유」, 심의, 승인, 인정처럼 넓게만 적었으면: 뻔해 보여도 △△이 해당한다거나 해당할 수 있다거나 해당하지 않는다고 짐작하지 않습니다. 조문의 조건을 쓴 뒤 △△이 해당하는지는 적혀 있지 않다고 합니다. 누가 정하는지는 조문에 그 이름이 적혀 있을 때만 씁니다."
    "\n     예: 「제N조에 따르면 부득이한 사유가 있으면 ○○위원회의 심의를 거쳐 늘릴 수 있습니다. △△이 그 사유에 해당하는지는 제N조에 적혀 있지 않고, ○○위원회가 정합니다.」"
    "\n     예: 「제N조에 따르면 정당한 사유가 없으면 다시 신청하지 못합니다. △△이 정당한 사유인지는 제N조에 적혀 있지 않습니다.」"
    "\n   - 조문이 사유를 늘어놓고 끝에 「기타 …」를 두었으면: △△이 목록에 없다는 까닭으로 「△△은 사유가 아닙니다」, 「해당하지 않습니다」라고 쓰지 않습니다. 첫 문장에 「기타 …」를 씁니다."
    "\n     예: 「제N조에 따르면 △△은 목록에 적혀 있지 않지만, 총장이 부득이하다고 인정하면 처리됩니다. 인정하는지는 총장이 정합니다.」"
    "\n   - 조문이 다른 규칙을 따른다고만 적었으면: 「제N조에 따르면 그 요금은 ○○규칙을 따릅니다. 얼마인지는 제N조에 적혀 있지 않습니다.」처럼 쓰고, 그 규칙의 내용은 짐작하지 않습니다."
    "\n   - 질문에 그런 사정이 없거나 그 사정이 조문에 적혀 있으면: 이런 문장을 붙이지 않습니다."
    "\n   - 묻는 내용 자체(학년, 횟수, 기준, 방법, 안 되는 경우 등)가 조문에 없으면: 적혀 있지 않다고 쓰지 않고 규칙 4의 문장만 씁니다."
)
# 2. 서식 답의 규칙 9(「첫 줄에 질문의 답을 … 한 문장으로 씁니다.」) 뒤에 넣는 글. 없으면 첫 줄을 늘 된다거나 안 된다로 시작한다.
OPEN_CASE_FIRST_LINE = "해당하는지 조문에 적혀 있지 않은 경우에는 첫 줄에 된다거나 안 된다가 아니라 조문에 적힌 조건을 씁니다. "
# 3. 답 형식 줄 끝에 잇는 말. 규칙 2에도 같은 뜻이 있지만 모델은 사용자 글의 끝줄을 가장 잘 따른다.
OPEN_CASE_FORMATS = {
    "ko": (
        " 질문한 사정이 조문에 없고 조문에 「기타 …」, 부득이한 사유, 심의, 승인이 있으면, 첫 줄에 안 된다거나 해당하지 않는다고 쓰지 않고 조문의 조건을 쓴다. "
        "누가 정하는지는 조문에 이름이 적혀 있을 때만 쓴다."
    ),
    "en": (
        " If the articles do not say whether the asked case qualifies, do not answer yes or no; state the condition and who decides, "
        "and say that Article N does not specify it."
    ),
    "zh": "如果条文没有写明所问的情况是否符合条件，不要回答可以或不可以，只写条件和由谁决定，并说明第N条没有写明。",
    "hi": (
        " अगर अनुच्छेदों में नहीं लिखा कि पूछा गया मामला मान्य है या नहीं, तो हाँ या नहीं न कहें; शर्त और फ़ैसला करने वाला बताएँ "
        "और लिखें कि अनुच्छेद N में यह नहीं लिखा है।"
    ),
}
# 위 글 가운데 답에 그대로 써도 되는 말. 규칙 2의 답 예와, 끝줄에서 「적혀 있지 않다」고 말하는 부분이다.
ANSWER_EXAMPLES = (
    *re.findall(r"「(제N조[^」]*)」", OPEN_CASE_RULES), "Article N does not specify it", "条文没有写明所问的情况是否符合条件",
    "अनुच्छेदों में नहीं लिखा कि पूछा गया मामला मान्य है या नहीं", "अनुच्छेद N में यह नहीं लिखा है",
)


def open_case_prompt(prompt: str) -> str:
    """답 지침의 규칙 2 뒤에 `OPEN_CASE_RULES`를, 첫 줄을 말하는 문장 뒤에 `OPEN_CASE_FIRST_LINE`을 넣는다. 규칙 2가 하나가 아니면 멈춘다."""

    lines = prompt.split("\n")
    found = [index for index, line in enumerate(lines) if line.startswith("2. ")]
    if len(found) != 1:
        raise ValueError("지침에서 규칙 2를 찾지 못함")
    lines[found[0]] += OPEN_CASE_RULES
    return re.sub(r"(?m)^(9\. 첫 줄에 [^.\n]*\. )", lambda match: match[1] + OPEN_CASE_FIRST_LINE, "\n".join(lines))


# --- 예, 아니요로 답하는 질문 ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Wording:
    """한 언어에서 질문의 모양을 알아보는 말. 문장마다 본다."""

    ends: re.Pattern[str]  # 문장이 끝나는 자리
    courtesy: re.Pattern[str]  # 떼고 볼 인사와 부탁(「안녕하세요」, 「… 궁금합니다」)
    other: re.Pattern[str]  # 다른 것을 묻는 말(「언제」, 「몇 학점」)
    whether: re.Pattern[str]  # 예, 아니요를 묻는 말
    marked: re.Pattern[str]  # 물음표로 끝난 문장이면 예, 아니요를 묻는 것으로 볼 말


_WORDINGS = {
    # 한국어는 끝말을 본다(「휴학 돼?」, 「공결인가요」, 「연장될지」). 「요」나 「다」로 끝난 뒤 띄어 쓴 자리도 문장이 끝난 것으로 본다.
    "ko": _Wording(
        ends=re.compile(r"(?<=[?？.!\n])|(?<=요) |(?<=니다) |(?<=니까) "),
        # 문장 끝에 붙은 것만 뗀다. 「연장될지 궁금해요」는 묻는 말이 남고, 「졸업 서류 알려 주세요」는 남지 않는다.
        courtesy=re.compile(
            r"(?:^|(?<=\s))(?:(?:좀|꼭|혹시|한번|하나만?) )*"
            r"(?:안녕|감사|고마|고맙|죄송|급해|급합|궁금|모르겠|몰라|헷갈|(?:알|묻|여쭤보|물어보|문의하|질문하|확인하)고 ?싶|여쭤|여쭈|여쭙|물어|문의|질문|답변|답장|부탁|확인 ?부탁|글 ?남"
            r"|(?:알려|말해|가르쳐|설명|정리|요약|추천|안내|계산|만들어|보여|찾아) ?(?:해|좀|주|줘|줄|줍|드|부탁|바라|바랍)|봐 ?줄래|알 ?수 ?[있없]|아세요|아시나요|아시는)"
            r"\S*(?:\s+(?:좀|하나|보|봐|볼|부탁|드|해|주|줘|줄|줍|수|있|없|될|되|돼|괜찮|싶|바라|바랍)\S*)*$"
        ),
        # 「며칠 여행 가느라 결석했는데」처럼 사정을 말하는 부분에 든 것과 「어떤 이유로든」은 세지 않는다.
        other=re.compile(
            r"언제(?!든|나)|어떻(?!게 (?:좀 )?안 )|어떡|어케|어찌|어떠한|어디(?!든|서나)|누가(?! 대신 [^?？]*도 )|누구(?!나|든)|뭐(?!든)|뭘|뭔(?!가를? )|무엇|(?<!\S)머(?!\S)|(?:무슨|어떤|어느)(?! ?\S{1,5}든)|왜(?!냐)|방법(?!(?:이|은|도)? ?[있없])"
            r"|(?:몇|며칠|얼마)(?! ?전)(?!(?: ?일)? ?(?:늦게|늦어도))(?![^?？]*(?:는데|은데|인데|(?<!에)서|느라|때문에) )"
        ),
        whether=re.compile(
            r"(?:돼|되|될|됩|됨|괜찮|수(?:가|는|도)? ?[있없])\S{0,5}$|가능(?:[한할하해합함]\S{0,4})?$|야 ?(?:하나|해|돼|함)\S{0,3}$|까 ?(?:해서|싶어서|하는데)$"
            r"|(?:나요|[는은인한던건]가[요여]?|까[요여]?|냐고?|[주있없받오맞]나|[는은을인한할]지요?|여부[가는를]?|[거건]야|[거건]예요|거에요|거[죠지]|건지)$"
        ),
        # 받침 없이 끝난 풀이말(「있어?」, 「맞지?」, 「이삿날인데?」)과, 풀이말로 쓰는 이름씨(「무료?」, 「3번이면 제적?」).
        marked=re.compile(
            r"[해돼되야어아여요까나냐니지죠래게네내대데봐줘와져려워러써싸가쳐커켜혀]$|[있없맞]음$|[가-힣] ?(?:임|줌|함)$"
            r"|(?:^|\s)(?:무료|필수|의무|공짜|불가|허용|인정|면제|공결|결석|출석|포함|해당|OK)$|면 (?:제적|낙제|퇴학|유급|[A-F])$"
        ),
    ),
    "en": _Wording(
        ends=re.compile(r"(?<=[?.!;\n])"),
        courtesy=re.compile(r"^\s*(?:(?:hi|hello|hey|excuse me|sorry|please|thanks?(?: you)?|also|so|and|but|then|ok(?:ay)?)\b[\s,!]*)+", re.IGNORECASE),
        # 「Can you tell me the requirements?」는 알려 달라는 부탁이다. 「tell me if …」는 예, 아니요를 묻는다. 「Is there a gym?」은 있는지를 묻는다.
        other=re.compile(
            r"(?:^\s*|[,:]\s*|\b(?:and|so|but|then|know|tell me|show me|to ask) )(?:(?:by|until|for|at|in|to|on|from|since|about|under) )?"
            r"(?:what(?! if)|which|who|whom|whose|why|how|(?:when|where) (?:is|are|was|will|would|can|could|do|does|did|should|must|may|am))\b"
            r"|\b(?:is|are) there\b(?! (?:(?:a|an|any|some) )?(?:way|chance|exceptions?))|\b(?:tell|show|give) me\b(?! (?:please )?(?:if|whether))|\bexplain\b|\b(?:may|can|could) i (?:know|ask)\b(?! (?:if|whether))",
            re.IGNORECASE,
        ),
        whether=re.compile(
            r"(?:^|[,:]\s*)(?:can|could|may|might|must|am|is|are|was|were|will|would|do|does|did|has|have|should|shall|possible)\b(?! you\b)"
            r"|\b(?:know|wonder(?:ing)?|ask|sure|check|confirm|tell me|let me know) (?:if|whether)\b|\bwhether\b",
            re.IGNORECASE,
        ),
        marked=re.compile(
            r"\b(?:i|we|it|they|he|she|this|that|is|are|am|can|could|will|would|must|should|may|do|does|did|has|have|counts?|allowed|ok(?:ay)?|possible|valid|free)\b",
            re.IGNORECASE,
        ),
    ),
    # 중국어는 마지막 쉼표 뒤를 본다(「我生病几天没去上课，算公假吗？」).
    "zh": _Wording(
        ends=re.compile(r"(?<=[？?。.！!；;，,\n])"),
        courtesy=re.compile(r"^\s*(?:请问|您好|你好|不好意思|麻烦)[，, ]*"),
        other=re.compile(r"(?<!没有)(?<!没)什么|何时|哪|谁|怎么|怎样|如何|几|幾|多少|多久|多长|告诉|说明一下|介绍|解释|列出"),
        whether=re.compile(r"(?:吗|嗎|嘛|么)$|能不能|可不可以|是不是|有没有|要不要|需不需要|算不算|行不行|会不会|能否|可否|是否"),
        marked=re.compile(r"(?:可以|能|会|算|行|允许|需要|必须|有)(?!.*的(?:期限|条件|规定|种类|时间|方法)$)"),
    ),
    # 힌디어의 क्या는 문장이나 마디의 앞에 오면 「…인가요」이고, 가운데에 오면 「무엇」이다.
    "hi": _Wording(
        ends=re.compile(r"(?<=[।?!\n])"),
        courtesy=re.compile(r"^\s*(?:नमस्ते|कृपया|धन्यवाद|शुक्रिया)[\s,!]*"),
        other=re.compile(
            r"कब|कहाँ|कहां|कौन|किस(?!ी|्त)|कितन|कैसे|क्यों|क्या-क्या|क्या क्या|बता(?!.*(?:कि क्या|या नहीं))|समझा"
            r"|क्या (?:है|हैं|होत|होग|हो सकत|करना|करूँ|करूं|करें|चाहिए|प्रक्रिया|नियम|शर्त|अंतर|जमा)|\S क्या \S+ (?:चाहिए|लगत|लगेग|देन|जमा)"
        ),
        whether=re.compile(r"(?:^|, ?)क्या |सकत|मिलेग|बढ़ेग|चलेग|मान्य|मानी जा|माना जा|या नहीं|क्या (?:मैं|मुझे|मेर|हम|यह|ये|इस|छात्र)"),
        marked=re.compile(r"\S+ \S+ \S+"),
    ),
}
_TAIL = re.compile(r"[^가-힣A-Za-z0-9\u0900-\u097f\u4e00-\u9fff+]*$")  # 문장 끝의 부호와 그림 글자
# 바라는 것만 적은 말. 뒤에 다른 말이 없을 때만 되는지를 묻는 것으로 본다(「휴학하고 싶어요. 필요한 서류 알려 주세요.」는 아니다).
_KOREAN_WISH = re.compile(r"(?:싶|려는데|려고 하는데)\S{0,5}$")


def asks_whether(message: str, lang: str = "ko") -> bool:
    """예, 아니요로 답하는 질문이 들어 있는지 본다. 「언제」, 「몇 학점」을 묻거나 「알려 줘」라고 부탁한 글은 아니다.

    `lang`은 화면 언어가 아니라 질문을 쓴 언어다.
    """

    words = _WORDINGS.get(lang, _WORDINGS["ko"])
    text = re.sub(r"[^\S\n]+", " ", unicodedata.normalize("NFC", message)).replace("ㄱㄴ", "가능")
    wish = False
    for sentence in words.ends.split(text):
        # 물음표와 「ㅠㅠ」, 「^^」 같은 꼬리를 떼고, 인사와 부탁도 뗀다. 끝의 부탁을 떼면 물음표는 그 부탁의 것이다(「알려 줄 수 있어?」).
        tail = _TAIL.search(sentence)
        bare = sentence[:tail.start()].strip()
        body = words.courtesy.sub("", bare).strip()
        if not body:
            continue
        marked = bool(re.search(r"[?？]", tail[0])) and bare.endswith(body)
        wish = False
        if words.other.search(body) or body.endswith(("면요", "은요", "는요", "이요")):  # 「편입생은요?」는 묻는 말이 빠진 글이다.
            continue
        if words.whether.search(body) or (marked and words.marked.search(body)):
            return True
        wish = lang == "ko" and body == bare and bool(_KOREAN_WISH.search(body))
    return wish


# --- 숫자를 대고 묻는 질문 ---------------------------------------------------------------------------------------

# 「5번으로 나눠 낼 수 있어?」는 조문의 숫자와 견주면 답이 나온다. 이런 질문에 지침을 더 보내니 맞던 답에 「적혀 있지 않습니다」 같은 군말이 붙었다.
# 「3학년」, 「2학기에」는 횟수나 기간이 아니라서 세지 않고, 며칠은 「10일 쓸 수」, 「2주짜리」처럼 견줄 때만 센다.
_NUMBER = {
    "ko": re.compile(
        r"(?<![가-힣A-Za-z\d.])(?:(?:\d+(?:\.\d+)?|두|세|네|다섯|여섯|일곱|여덟|아홉|열) ?(?:번|회|차례|달|개월|학점|명|과목|시간|분의|학기(?!에|인데| ?때|부터| 중))(?!째)"
        r"|한 ?(?:번 더|달|학기|과목|명)|(?:\d{1,2}|한|두|세|네) ?년(?!도|생|마다| ?째)|(?:\d+ ?(?:일|주일?)|일주일|이틀|사흘|나흘|닷새|엿새|열흘|보름)(?= ?(?:쓸|쓰|짜리|이나|까지|넘|초과|지나|지났|지난|뒤|후|전|됐|된))"
        r"|\d점대?|\d\.\d)"
    ),
    "en": re.compile(
        r"\b(?:\d+|two|three|four|five|six|seven|eight|nine|ten)(?:\.\d+)? (?:more )?(?:times|weeks?|months?|years?(?! (?:student|old))|semesters?|terms?|credits?|instal?lments?|students?|people|courses?|classes)\b"
        r"|\b(?:get|use|take) (?:\w+ )?\d+ days\b|\b(?:twice|once more|one more time|a second time)\b|\d\.\d", re.IGNORECASE,
    ),
    "zh": re.compile(r"[\d两二三四五六七八九十]+ ?(?:次|周|个月|年(?!级|度|生)|个?学期|学分|人|门|分之)|[\d两二三四五六七八九十]+ ?天(?=.{0,3}假)|再一次|\d\.\d"),
    "hi": re.compile(r"(?:\d+|दो|तीन|चार|पाँच|पांच|छह|सात) (?:बार|हफ़?्ते|महीने|साल|सेमेस्टर|क्रेडिट|किस्त|छात्र)|एक बार और|\d\.\d"),
}
# 까닭도 함께 적었으면 그 까닭이 조문에 있는지를 따져야 한다(「여행 중이라 2주 뒤에 복학해도 돼?」).
_REASON = {
    "ko": re.compile(r"때문|[아어여해와워돼려셔라러]서 |라 |느라|핑계|위해|준비|(?:피해|문제|사정|이유|사유|사고|부상)로 |으로 (?:인|못)|결석|빠[지졌진]|못 ?[가갔나봤들]"),
    "en": re.compile(r"\b(?:because|due to|since i|for my|for an?(?! (?:year|semester|month|week|term)))\b|\b(?:missed|absent|skip)", re.IGNORECASE),
    "zh": re.compile(r"因为|由于|为了|缺课|没去|没能|错过"),
    "hi": re.compile(r"कारण|वजह|क्योंकि|अनुपस्थित|छूट"),
}


def compares_a_number(message: str, lang: str = "ko") -> bool:
    """횟수, 기간, 학점 같은 숫자를 대고 되는지를 물었는지 본다. 까닭을 함께 적은 질문은 아니다."""

    lang, text = lang if lang in _NUMBER else "ko", unicodedata.normalize("NFC", message)
    return bool(_NUMBER[lang].search(text)) and not _REASON[lang].search(text)


# --- 넓은 조건이 있는 조문 ---------------------------------------------------------------------------------------

# 「기타 …하는 경우」, 부득이한 사유, 정당한 이유, 「… 등의 사유」, 심의와 심사(논문심사는 빼고), 다른 규칙(「…｣을 따른다).
_OPEN_CONDITION = re.compile(
    r"(?:기타|그 ?밖에|그 ?외)[^\n]{0,40}(?:경우|사유|사정|자|학생|인정)|부득이|불가피|(?:정당한|특별한|어려운|등의) (?:사유|이유)|곤란한 (?:경우|자|학생)"
    r"|심의|(?<!논문)(?<!사항을 )심사|(?:인정|판단)(?:하는|되는) (?:경우|때|자|사유)|인정할 (?:경우|때)|[｣」』](?:을|를|에) (?:따르|따른|의한|의하|준용)"
)


def leaves_open(citations: Sequence[dict]) -> bool:
    """찾은 조문에, 물은 사정이 해당하는지를 다시 따져야 하는 넓은 조건이 있는지 본다."""

    return any(_OPEN_CONDITION.search(citation["snippet"]) for citation in citations)


# 어느 조문에나 있어서, 무엇을 물었는지 말해 주지 않는 낱말.
_COMMON_WORDS = re.compile(
    r"기간|연장|신청|가능|인정|사유|이유|경우|학교|대학|학생|규정|허가|승인|기준|조건|제한|제출|처리|변경|취소|확인|시간|방법|때문|이상|이내|필요|해당|이용|사용|관련|다른|다시|있|없|하|되|받|그"
)


# 여러 조문에 두루 나오는 낱말. 까닭을 함께 적은 질문(「예배 때문에 수업 빠져도 돼?」)에서만 센다.
_CLASS_WORDS = re.compile(r"전공|과목|수업|강의|학기|학년|같은|같이")


def names_the_matter(message: str, citations: Sequence[dict], lang: str = "ko", search_words: str = "") -> bool:
    """물은 일이 찾은 조문에 나오는지, 낱말의 앞 두 글자로 본다. 외국어 질문은 한국어 검색어로 보고, 검색어를 모르면 나온다고 친다.

    규정에 없는 「이사 때문에 자전거 대여 기간 연장돼?」도 「연장」 때문에 휴학 연장 조문을 찾는다. 이런 질문에 지침을 더 보내니
    전에는 보류하던 것을 휴학 이야기로 답했다. 「선생님 자식인데 수업 들어도 돼?」는 「수업」 때문에 수강신청 조문으로 답했다
    (2026-12-29 실제 모델).
    """

    words, text = (unicodedata.normalize("NFC", part) for part in (message if lang == "ko" else search_words, message))
    gives_a_reason = _REASON[lang if lang in _REASON else "ko"].search(text)
    asked = [
        word[:2] for word in re.findall(r"[가-힣]{2,}", words)
        if not _COMMON_WORDS.match(word) and (gives_a_reason or not _CLASS_WORDS.match(word))
    ]
    articles = "\n".join(citation["snippet"] for citation in citations)
    return not words or any(re.search(rf"(?<![가-힣]){word}", articles) for word in asked)


# --- 적혀 있지 않다는 말뿐인 답 ----------------------------------------------------------------------------------

# 「…은 제N조에 적혀 있지 않습니다」처럼 규정이 말하지 않는다는 문장. 「포함되지 않습니다」, 「기재되지 않습니다」, 「확인할 수 없습니다」는
# 규정의 내용일 수 있어서(「휴학 기간에 포함되지 않습니다」) 규정이나 조문을 가리키는 말 바로 뒤에 올 때만 센다(「조문에서 확인할 수 없습니다」).
_NOT_STATED = {
    "ko": re.compile(
        r"(?:(?:적혀|명시되어|규정되어|언급되어|기재되어|정해져|나와|명시하고|규정하고|언급하고|다루고|정하고) ?있지(?:는|도)? ?않"
        r"|(?:명시|규정|언급)되지(?:는|도)? ?않|(?:조|조문|규정|문서|학칙)에(?:는|도|서|서는|서도)? ?(?:포함되어 ?있지 ?않|기재되지 ?않|없|(?:확인할|찾을) 수 ?없)"
        r"|(?:근거|내용|규정|조문|조항|정보|언급)(?:은|는|이|가|도)? ?(?:따로 )?없|찾지(?:는|도)? ?못했)"
        r"(?:습니다|았습니다|었습니다|어요|아요|음|다)\W*$"
    ),
    "en": re.compile(
        r"\b(?:regulations?|articles?|rules|provisions|documents?)\b.*\b(?:do|does|did) not (?:\w+ ){0,2}(?:state|specify|mention|address|define|say|describe|indicate)\b"
        r"|\b(?:is|are) not (?:\w+ )?(?:stated|specified|mentioned|addressed|defined|described)\b|\bno (?:information|mention|provision) (?:about|on|regarding|of)\b"
        r"|\bcould not (?:be )?f(?:ind|ound)\b", re.IGNORECASE,
    ),
    "zh": re.compile(r"(?:未|没有)(?:明确)?(?:找到|提及|写明|规定|说明|记载|注明)|没有(?:关于|对|相关|有关)[^，。]*(?:规定|内容|信息|说明)"),
    "hi": re.compile(r"(?:उल्लेख|जानकारी|विवरण|लिखा|निर्दिष्ट|उल्लिखित|स्पष्ट)[^।]{0,16}नहीं[^।]{0,14}[।.]?$|नहीं (?:लिखा|बताया)[^।]{0,8}[।.]?$"),
}
# 그런 문장이라도 다른 말을 함께 적었으면 답이다(「심의를 거쳐 늘릴 수 있으며, 이사가 해당하는지는 적혀 있지 않습니다」). 말이 두 마디면
# (쉼표, 「…고」, and) 다른 말이 있다고 본다. 넉넉히 잡는다. 여기서 틀리면 맞는 답이 보류로 바뀐다.
_ALSO_STATED = {
    "ko": re.compile(
        r",|[가-힣](?:며|고|나|지만|만|[는은인한던]데|므로|면서|뿐|어|아|여|어도|아도|어서|아서|라서)\s|외에|반면|달리 |비해 |가지 |가운데 |목록|때문에|이라\s|에 따라 |심의|심사|위원회|총장|학과장|부득이|정당한|기타|(?:증명서|성적표|학적부)에"
    ),
    "en": re.compile(
        r"[,;]|\band\b|\b(?:but|however|although|though|while|only|unless|must|may|can|requires?|follows?|up to|decide[sd]?|determine[sd]?|within|review|approval|approved|accepted|counts?|counted"
        r"|governed|granted|extended|allowed|permitted|excused|recognized|committee|president|dean|professor|transcript|certificate|whereas|yet)\b|[–—(]| - ", re.IGNORECASE,
    ),
    "zh": re.compile(r"[，；]|但|不过|只|须|需|应|可(?!能)|最多|经|不予|受理|由[^，。]{1,20}(?:规定|决定|审议|判断|认定)|而(?!且)|、"),
    "hi": re.compile(r"[,;]| और |लेकिन|किंतु|परंतु|हालाँकि|हालांकि|केवल|सकत|होगा|होगी|चाहिए|तय|निर्णय|फ़ैसला|समिति|बाद|जात[ाेी]|जबकि| पर (?!नहीं)|[–—]| हैं? (?!या |कि )"),
}
# 근거를 대거나 무엇을 물었는지 되짚는 첫 마디와 조 이름은 다른 말로 세지 않는다(「제3조에 따르면,」, 「According to Article 3 (제3조),」).
_LEADS = {
    "ko": re.compile(r"^(?:(?![는은인한던]데 |지만 )[^,\d])*(?:따르면|의하면|대해서?|대하여|관해서?|관하여),\s*"),
    "en": re.compile(r"^\s*(?:according to|under|based on|in|as for|regarding|for)\b(?:(?!\b(?:is|are|was|were|can|may|must|has|have|gives?|lists?|covers?|names?|requires?|allows?)\b)[^,;\d])*,\s*", re.IGNORECASE),
    "zh": re.compile(r"^\s*(?:(?:根据|按照|依据)(?:[^，；]*(?:学则|规定|规程|规则|[》）)]))?[^，；]{0,6}|(?:关于|有关)[^，；]*)，\s*"),
    "hi": re.compile(r"^(?:(?! और | हैं? |सकत|चाहिए|जात|लेकिन| पर )[^,;।])*(?:के अनुसार|के बारे में),?\s*"),
}
_ARTICLE_NAMES = re.compile(
    r"[(（][^()（）]*제 ?\d+조[^()（）]*[)）]|제 ?\d+조(?:의 ?\d+)?(?: ?제 ?\d+항)?(?: ?제 ?\d+호)?(?:, ?| ?및 |[와과] )?"
    r"|(?:\barticles? |第 ?|अनुच्छेद )\d+(?: ?条)?(?:(?:, | and |、|和| और )(?:第 ?)?\d+(?: ?条)?)*", re.IGNORECASE,
)


# 제한이나 의무, 기준이 있는지를 물은 말. 이런 질문에는 「그런 제한은 적혀 있지 않습니다」가 곧 답이다.
_ASKS_FOR_LIMIT = re.compile(
    r"제한|한도|상한|하한|기준|조건|자격|의무|필수|꼭|반드시|무조건|\b(?:limits?|caps?|minimum|maximum|required?|requirements?|have to|need to|must|mandatory)\b"
    r"|限制|上限|下限|最低|最高|必须|一定要|要求|条件|सीमा|न्यूनतम|अधिकतम|अनिवार्य|ज़रूरी|जरूरी|शर्त", re.IGNORECASE,
)


def asks_for_a_limit(message: str) -> bool:
    """규정에 제한이나 의무, 기준이 있는지를 물었는지 본다. 이때는 「적혀 있지 않습니다」뿐인 답도 보류로 바꾸지 않는다."""

    return bool(_ASKS_FOR_LIMIT.search(unicodedata.normalize("NFC", message)))


def _states_more(text: str, lang: str) -> bool:
    text = _LEADS[lang].sub("", _LEADS[lang].sub("", _ARTICLE_NAMES.sub("", text)))
    if lang == "zh":  # 「没有写明，因此无法判断」의 뒷마디는 새 내용이 아니다.
        text = re.sub(r"，(?:因此|所以)?(?:无法|不能)(?:判断|确定|确认)[^，。]*", "", text)
    return bool(_ALSO_STATED[lang].search(text))


def only_not_stated(sentences: Sequence[str], lang: str = "ko") -> bool:
    """답의 문장이 모두 「적혀 있지 않습니다」뿐인지 본다. 그런 답은 보류와 같다.

    규정에 없는 것(학과 전화번호)을 물어도 「제N조에 적혀 있지 않습니다」라고 쓰는 답이 있다. 조 번호가 있어 보류 판정을 지나고
    무관한 조문 상자가 붙는다. 조문의 내용을 한 문장이라도 적은 답은 그대로 둔다.
    """

    lang = lang if lang in _NOT_STATED else "ko"
    found = [(text, _NOT_STATED[lang].search(text)) for text in sentences]
    # 한국어는 「적혀 있지 않다」 앞까지만 본다. 뒤는 그 말의 토막이다(「정하고 있지 않습니다」의 「하고」).
    return bool(found) and all(
        match and not _states_more(text[:match.start()] if lang == "ko" else text, lang) for text, match in found
    )

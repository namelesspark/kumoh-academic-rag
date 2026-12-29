"""성적 등급을 대고 재수강을 물은 질문을 알아보고, 등급의 높낮이를 서버가 대신 견준다.

규정은 종전 성적이 「C+ 등급 이하」인 과목만 재수강할 수 있다고 적는다. 모델은 이 말과 질문의 「D+」를 견주지 못해, 재수강할 수 있는
D+에 「대상이 아닙니다」라고 답했다(2026-12-29 실제 모델. 등급 여덟 개를 다섯 가지 말로 세 번씩, 120번 물으니 23번이 거꾸로였다).
견주는 일은 이 파일이 하고, 모델에는 그 결과를 알려 준다(`compare`).

- 찾은 조문: 재수강 조건의 「C+ 등급 이하」 바로 뒤에 그 등급들을 늘어놓는다. 재수강해서 받을 수 있는 성적(「A등급을 초과할 수 없다」)도
  어느 등급까지인지 풀어 적는다. 두 조건을 함께 풀지 않으니 「재수강하면 A0까지 가능해?」에 「A0는 재수강 대상이 아닙니다」라고 답했다.
- 질문 아래: 질문에 적힌 등급이 「C+ 등급 이하」에 드는지 한 줄로 적는다. 늘어놓기만 하면 B+와 B0에 「재수강은 가능합니다」라고 답하기도 했다.
  들지 않으면 「C+보다 높아」도 적는다. 이 말이 없으니 할 수 없는 등급에 C+까지 넣어 「C+ 이상은 안 됩니다」라고 덧붙일 때가 있었다.
  받을 성적이나 예전 성적을 물은 질문에는 들지 않는 등급만 적는다.
- 검색: 「다시 들을 수 있어?」, 「성적이 D+ 나왔는데」는 재수강 조문을 찾지 못했다. 그 조의 제목을 검색어에 더한다(`retake_terms`).

조건은 조문에서 읽으므로 규정이 「B0 등급 이하」로 바뀌어도 맞는다. 질문에 등급이나 재수강이 없거나 찾은 조문에 이 조건이 없으면 아무것도
바꾸지 않는다. 숫자로 적은 평점과 점수는 등급이 아니다.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from unicodedata import normalize


# 높은 것부터. 낙제인 F가 맨 아래다.
GRADES = ("A+", "A0", "B+", "B0", "C+", "C0", "D+", "D0", "F")


def _plain(text: str) -> str:
    return normalize("NFKC", text).casefold()


# --- 질문에 적힌 등급 --------------------------------------------------------------------------------------------

_LETTER_NAMES = {"에이": "A", "에": "A", "비": "B", "씨": "C", "시": "C", "디": "D", "ए": "A", "बी": "B", "सी": "C", "डी": "D"}
_PLUS = r"(?:쁠|뿔|플(?![랜랫레로]))(?:러스)?|plus|加|प्लस"
_ZERO = "제로|zero|零|ज\u093c?ीरो"
_RECEIVED = r"받|맞|나[오와온올왔]|뜨|뜬|떴|찍|주[셨신나는]|준(?!비)|줬"
# 글자 뒤에 오면 성적이 아닌 말(「C언어」, 「A반」, 「D-2 비자」)
_NOT_A_GRADE = rf"[a-z0-9+#]|-\d|[동반형관조팀급]|\s?(?:{_PLUS}|{_ZERO}|언어|프로그|코딩)|\s(?:programming|language|class|section|building)"
_START = "(?<![a-z0-9])"
_GRADE = re.compile(
    # 「D+」, 「b0」, 「C°」, 「C플러스」, 「D plus」. 「C++」, 「B01호」는 등급이 아니다.
    rf"{_START}(?P<letter>[a-d])(?:(?P<plus>\+|\s?(?:{_PLUS}))|[0°]|\s?(?:{_ZERO}))(?![a-z0-9+])"
    # 띄어 쓴 「C +」와 숫자 0 자리에 글자 O를 적은 「CO」. 성적임을 알려 주는 말이 바로 뒤에 올 때만이다.
    rf"|{_START}(?P<typed>[a-d](?:\s\+|o))(?=\s?(?:{_RECEIVED}|인데|과목)|[가-힣]?\s?재수)"
    # 「씨쁠」, 「비제로」. 앞에 글자가 붙은 것은 버린다. 「준비 플러스」의 「비」는 등급이 아니다. 「쁠」은 등급에만 쓰는 말이라 붙여 써도 읽는다.
    rf"|(?:(?<!\w)|(?=[가-힣]{{1,2}}[쁠뿔]))(?P<name>{'|'.join(_LETTER_NAMES)})\s?(?:(?P<name_plus>{_PLUS})|{_ZERO})"
    r"|(?<!\w)(?P<name_alone>에이|비|씨|디)(?=\s?(?:학점|받|나[오온왔]|뜬|떴))"
    # 「F」, 「에프」. 「P/F 과목」, 「F동」, 「F-4 비자」는 성적이 아니다.
    rf"|(?P<fail>(?<!p/){_START}f(?!{_NOT_A_GRADE})|(?<![티알])에프(?![터엠앤]))"
    # 글자 하나만 적은 성적은 성적임을 알려 주는 말이 앞이나 뒤에 붙은 것만 읽는다. 「3학점 C언어」의 학점은 과목의 크기다.
    rf"|(?:성적|점수|등급|(?<!\d)(?<!\d\s)학점)[가-힣]?\s?:?\s?(?P<after>[a-d])(?!{_NOT_A_GRADE})"
    r"|(?:예전|옛날|기존|원래)\s?(?P<older>[a-d])(?=[은는이가도]\s)"
    # 「B랑 C 받았는데」, 「B나 C+」의 B처럼 다른 등급과 나란히 적은 글자는 그 등급을 보고 안다. 끝없이 이어 보면 긴 질문에서 느려진다.
    rf"|{_START}(?P<before>[a-d])(?=(?:(?:랑|하고|[와나,/])\s?[a-d][+0]?){{0,8}}(?:(?<=[+0])|\s?(?:성적|학점|등급|이하|이상|미만|초과|부터(?!\s?z)|까지|밑|아래|몇|하나|이?면|인데|이?라서|이?라도|여도|였|等|ग्रेड|मिल[ाी]|आ[यई])"
    rf"|(?:밖에|\s?[가-힣])?\s?(?:못\s?)?(?:{_RECEIVED})|(?<=[b-d])\s?grade))"
    # 「D는 재수강 돼?」. 앞에 과목 이름이 없을 때만이다. 「대학영어 B 재수강」의 B는 성적이 아니다.
    rf"|(?:^|[.,?!]\s?|(?<![가-힣])(?:그럼|그러면|혹시|근데|저|나|전)\s)(?P<alone>[a-d])(?!{_NOT_A_GRADE})[가-힣]?\s(?=재수|재이수|다시\s?[듣들]|또\s?[듣들])"
    rf"|\b(?:got|get|received|have|had|with|grade|of|is|was)\s(?:(?:a\s)?(?P<got>[b-d])|an\s(?P<got_a>a))(?!{_NOT_A_GRADE})"
    rf"|(?:得了?|拿了?|考了?个?|是)\s?(?P<zh>[a-d])(?!{_NOT_A_GRADE}|[班楼])"
)


def _grade(match: re.Match[str]) -> tuple[str, int, int]:
    """적힌 등급과 그 자리. 글자 하나만 적었으면 등급은 그 글자(「C」)다."""

    part = match.groupdict()
    if part["letter"] or part["name"]:
        letter = part["letter"] or _LETTER_NAMES[part["name"]]
        return letter.upper() + ("+" if part["plus"] or part["name_plus"] else "0"), *match.span()
    if part["typed"]:
        return part["typed"][0].upper() + ("+" if part["typed"].endswith("+") else "0"), *match.span()
    if part["fail"]:
        return "F", *match.span()
    if part["name_alone"]:
        return _LETTER_NAMES[part["name_alone"]], *match.span()
    name = next(name for name in ("after", "older", "before", "alone", "got", "got_a", "zh") if part[name])
    return part[name].upper(), *match.span(name)


# --- 재수강을 물었는지 --------------------------------------------------------------------------------------------

_RETAKE = r"(?:[재제]수[강깡겅]|재이수|(?<![가-힣])리수강)"
_AGAIN = r"(?:다시|또|한\s?번\s?더|두\s?번째)"
_RETAKING = re.compile(  # U+1100은 `_plain`을 거친 「ㄱ」이다(「재수ㄱ?」).
    rf"{_RETAKE}|재수\s?(?:되|돼|가능|\u1100)|(?:학점|성적)\s?세탁|리테이크|리트라이|(?<!취소한\s)(?<!포기한\s)(?:과목|수업|강의)[가-힣]?\s?(?:다시|또|새로)\s?신청"
    # 「새로 듣는 과목」은 처음 듣는 과목이다. 「통과한 과목도 새로 들을 수 있나요?」만 다시 듣는다는 말이다.
    rf"|새로\s?(?:들을\s?수|들어도|듣고\s?싶)|{_AGAIN}\s?(?:한\s?번\s?|안\s?|못\s?|꼭\s?|굳이\s?)?(?:(?:그|이|같은)\s)?(?:(?:과목|수업|강의)[가-힣]?\s)?(?:듣|들(?!어[가간갈갔오온올왔])|수강|이수|공부|배[우울])"
    r"|\bre-?(?:tak|took|do|enrol|register)|\brepeat|\b(?:tak\w+|took|enrol\w*|regist\w+|sign\sup|study|do)\b[^.?!\n]{0,40}\b(?:again|once\smore)\b"
    r"|[再重][^。？?!！]{0,3}(?:[修选上读]|(?<!入)学)|री-?टेक|रिपीट|द[ोु]बारा|फिर\sसे"
)
# 재수강한다는 말 뒤에 이런 말이 오면, 재수강은 사정일 뿐이고 묻는 것은 다른 일이다(「재수강하는데 병결로 결석하면 봐줘?」).
# 이때 「D+는 든다」고 적어 주니 모델이 묻지도 않은 「재수강이 가능합니다」로 답했다. 들지 않는 등급만 적는다(`compare`).
_ANOTHER_MATTER = re.compile(
    r"휴학|복학|자퇴|제적|입대|군대|출석|결석|공결|병결|지각|입원|(?:추가|대체|재)\s?시험|시험을?\s?(?:못|안|빠)|장학|등록금|수강료|환불|학사\s?경고|학고|징계|폐강|정원|인원|여석|자리|우선|순위"
    r"|언제(?![^.?!\n]{0,20}(?:지워|없어|사라|취소))|기간|기한|날짜|마감|개강|허락|승인(?!이?\s?[나났])|포기|철회|드[랍롭]|정정|변경|신청\s?취소|취소[할하]|몇\s?(?:번|개|과목)|횟수|번까지"
    r"|\d\s?학점(?!\s?(?:짜리|과목))|학점[을이]?\s?(?:초과|넘)|초과\s?(?:신청|학점|수강)|신청\s?학점|졸업\s?학점|비율|상대\s?평가|조기\s?졸업|복수\s?전공|복전|부전공|전과(?!목)|시간표|겹[치쳐]|상담|문의처|전화|사무실|부서|어디[에로]?\s?(?:문의|물어|연락)|교수[가-힣]{0,2}\s?(?:바뀌|바뀐|달라|다르)"
)
# 신청할 때를 놓친 사정과, 언제나 몇 번을 묻는 말은 재수강 앞에 있어도 그것이 묻는 일이다.
_TOO_LATE = re.compile(r"(?:언제|몇\s?(?:번|개|과목))(?:부터|까지|이나)?\s?(?:재수|다시|또)|놓[쳤친쳐]|늦(?:[었게어]|은(?!\s나이))|깜[빡박]|까먹|기간[가-힣]?\s?(?:지[났나]|끝)")
# 계절학기를 가리키는 말. 휴학 중에 계절학기로 재수강하는 것은 다른 일이 아니다. 휴학생도 계절학기를 듣는다.
_SEASON = re.compile(r"계절|(?:여름|겨울|하계|동계)\s?학기")
_ON_LEAVE = re.compile(r"휴학\s?(?:중|생|기간|상태)")
# 외국어 질문의 검색어 「복수전공 재수강」은 그 전공에서 들은 과목을 재수강한다는 말이다. 「재수강 복수전공 신청」은 복수전공을 물은 것이다.
_OF_ANOTHER_MAJOR = re.compile(rf"(?:복수\s?|부)전공\s(?:과목\s)?(?={_RETAKE})")
# 재수강 조건이 정하지 않는 성적. 대학원의 재수강은 이 규정에 없고, 다른 학교에서 받은 성적에도 이 조건을 쓴다는 말이 없다. 견주어 주니
# 모델이 근거 없이 「재수강할 수 있습니다」라고 답했다. 「대학원 가려고 하는데」, 「교환학생 가기 전에」는 이 학교 학부에서 받은 성적이다.
_ELSEWHERE = re.compile(
    r"대학원(?:생|에서|\s?(?:수업|과목|강의|다니))|(?:석사|박사)(?:생|에서|\s?(?:과정|수업|과목))|전적\s?대(?!학?교?\s?말고)|교환\s?학생(?:으로)?\s?(?:가서|갔|때|파견)"
    r"|(?:다른|(?<!기)타|이전|예전|다니던|(?<![가-힣])전)\s?(?:학교|대학교?)에서"
    r"|\b(?:i'?m|i\sam|as|in)\s(?:an?\s|my\s)?(?:grad(?:uate)?|master'?s|ph\.?d\.?|doctoral)\b"
    r"|\b(?:at|from)\s(?:my\s|an?\s)?(?:other|another|previous|former|old|home)\s(?:school|college|universit)"
    r"|(?:是|读|在)(?:一名)?(?:研究生|硕士|博士)|在(?:其他|别的|原来的?|以前的?|之前的?)(?:学校|大学)"
    r"|स्नातकोत्तर|(?:मास्टर|पीएच\S*)\sमें|(?:दूसर|पिछल)\S*\s(?:विश्वविद्यालय|यूनिवर्सिटी|कॉलेज)"
)
# 바로 앞이나 뒤에 이런 말이 있으면 재수강해서 받을 성적이다(「재수강하면 B+」, 「can I get a B+」, 「B+로 올리려고」).
# 「재수강하려면 B0도 돼?」의 B0는 종전 성적이다. 헷갈리면 견준 줄을 적지 않을 뿐이고, 조문에 늘어놓은 등급은 그대로 간다.
_BEFORE_HOPED = re.compile(
    rf"(?:{_RETAKE}|{_AGAIN}\s?(?:들|수강))(?:을?\s?(?:하|하게\s?되)?으?면은?|\s?[시후]에?|할?\s?때|\s?[해어](?:[서도가]|\s?봤자)|에서|\s?했(?:는데|더니)|\s?하고(?!\s?싶)|으로|생[가-힣]{{0,2}}|\s?(?:→|->))\s?(?:[가-힣]{{1,4}}\s){{0,2}}$"
    rf"|{_RETAKE}도\s?$|(?:잘|열심히|아무리)\s?[가-힣]{{1,4}}(?:면|(?<!데)도)\s?$"
    r"|\b(?:(?:(?:can|could|will)\s(?:\w+\s){0,3}|to\s)get\s(?:up\sto\s)?|want\s|hoping\sfor\s|(?:capped\sat|limited\sto)\s)(?:an?\s)?$"
    r"|(?:能|可以|最高|最多|想)\s?[得拿考是到刷给]到?\s?个?$|只有\s?$"
)
_AFTER_HOPED = re.compile(
    r"(?:까지)?(?:밖에)?[가-힣]?\s?(?:노[리려]|목표|받고\s?싶|받으려|[받맞]을(?!\s?[거것])|줄\s?수|못\s?받(?!았)|안\s?(?:나(?!왔)|주|준|줘)|나올(?!\s?[거것])|나와[요?]|나오나|줘[요?]|어려[우울워]|힘들)"
    r"|(?:\s?이상)?으?로[도는]?\s?(?:올|바[가-힣]|만들|역전|제한|깎[이여임])|에서\s?(?:잘[리린려]|막[히힌혀]|끊[기긴겨])|[이가]\s?(?:최선|한계)(?!였|이었)|\s?이상은?\s?(?:(?:안|못)\s?)?(?:받|나)|(?:까지|\s?이[상하])만?\s?(?:안\s?)?준[다대]|\s?(?:तक\s)?(?:(?:मिल|पा)\s?सक|चाहिए|के\sलिए)"
)
# 과목에 붙은 등급은 앞에 무슨 말이 있든 종전 성적이다(「재수강하면 D+ 받은 과목은 없어져?」).
_OF_A_COURSE = re.compile(r"[가-힣]?\s?(?:(?:받은|맞은|나온|뜬)(?!다|\s?(?:사람|친구|선배|적))|였던)|(?:인\s?|\s)?(?:과목|수업|강의)")
# 가장 높은 성적을 물은 질문에서는 이런 말이 붙은 등급만 종전 성적이다. 「재수강 상한이 A0인지 B+인지」의 둘은 받을 성적이다.
_RECEIVED_ALREADY = re.compile(r"[가-힣]?\s?(?:→\s?)?(?:받[았고]|맞[았고]|나왔|떴|인데|이고|였|재수|다시)")


def _read(question: str, search_words: str = "") -> list[tuple[str, bool]]:
    """재수강을 물은 질문에 적힌 (등급, 재수강해서 받을 성적인지)를 차례대로 읽는다. 다른 질문이면 비어 있다.

    외국어 질문은 모델이 만든 한국어 검색어(`search_words`)로도 본다. 검색어에 다른 일이 적혔으면 그것을 물은 것이다.
    """

    text, words = _plain(question), _plain(search_words)
    retaking = [match.end() for match in _RETAKING.finditer(text)]
    if not (retaking or _RETAKING.search(words)):
        return []
    asked = _OF_ANOTHER_MAJOR.sub("", words) if words else text[retaking[-1]:]
    if _SEASON.search(words or text):
        # 모델은 「휴학 중에」를 「휴학 계절학기 재수강」으로도 옮긴다.
        asked = asked.replace("휴학", "") if words else _ON_LEAVE.sub("", asked)
    if _ANOTHER_MATTER.search(asked) or _TOO_LATE.search(text) or _ELSEWHERE.search(text):
        return []
    read, asks_the_limit = [], any(match["limit"] for match in _ASKS_THE_HIGHEST.finditer(text))
    for grade, start, end in map(_grade, _GRADE.finditer(text)):
        hoped = (
            _BEFORE_HOPED.search(text[max(0, start - 40):start]) or _AFTER_HOPED.match(text, end)
            # 「A0까지 돼?」의 A0도 받을 성적이다. 「C+까지 돼?」는 종전 성적을 묻는 말이기도 해서 여기에 넣지 않는다.
            or grade[0] == "A" and text.startswith("까지", end)
            or asks_the_limit and not _RECEIVED_ALREADY.match(text, end)
        )
        read.append((grade, bool(hoped) and _OF_A_COURSE.match(text, end) is None))
    return read


def _read_beside(question: str, search_words: str) -> list[tuple[str, bool]] | None:
    """등급과 재수강을 적고 다른 일을 물은 질문에서, 이미 받았다고 적은 등급만 읽는다. 등급이나 재수강이 없으면 None이다.

    「재수강생 때문에 A+ 비율이 줄어드나요?」의 A+는 그 학생이 받은 성적이 아니다. 대학원이나 다른 학교의 성적도 None이다.
    """

    text = _plain(question)
    grades = list(map(_grade, _GRADE.finditer(text)))
    if not grades or not (_RETAKING.search(text) or _RETAKING.search(_plain(search_words))) or _ELSEWHERE.search(text):
        return None
    return [(grade, False) for grade, start, end in grades if _OF_A_COURSE.match(text, end) or _RECEIVED_ALREADY.match(text, end)]


# --- 검색 --------------------------------------------------------------------------------------------------------

# 규정은 재수강을 세 조에 나눠 적는다. 누가 할 수 있는지(「수강신청과목」), 받을 수 있는 성적(「성적의 평가」), 종전 성적이 어떻게 되는지(「성적의 취소 및
# 이수구분의 변경」)다. 앞의 것은 늘 더하고, 나머지는 그것을 물었을 때만 더한다. 늘 더하면 다른 조문이 밀려나고, 평점에 어느 성적이 들어가는지 물었는데
# 「A등급까지」로 답했다. 셋째 조의 「취소」는 더하지 않는다. 「수강신청 취소 및 삭제」가 함께 올라온다.
# F를 꼭 재수강해야 하는지 물으면 필수 과목은 이수하라는 조(「교육과정의 이수」)도 더한다. 그 과목이 없어졌다면 「교육과정 변경시의 이수」를 앞에 오게 한다.
_ASKS_THE_HIGHEST = re.compile(
    r"(?P<limit>최고|최대|상한|만점|가장\s?높|(?:성적|점수)에?\s?제한|(?:어디|얼마|몇\s?점)까지)|(?:어느|어떤|무슨|몇)\s?(?:정도|등급|성적|학점)?까지|아무리|열심히|highest|how\shigh|maximum|\bmax\b|\bbest\b|\bcap(?:ped)?\b|最高|最多|上限|अधिकतम|सबसे|ज\u093c?्यादा\sसे|मैक्स"
)
_ASKS_THE_OLD = re.compile(
    r"(?:예전|옛날?|이전|종전|기존|원래|처음|전에\s?받은|두)\s?(?:성적|학점|점수|기록|[a-f](?![a-z]))|지[워우]|없어[지져짐]|사라[지져짐]|덮|복구|살[려아]|돌아[가갈간]|둘\s?중|[높낮]은\s?(?:쪽|걸|거)"
    r"|(?:기록|성적표?|[a-f])\S{0,3}\s(?:\S{1,3}\s)?남[아나는습을음]|(?:어느|어떤)\s?성적이\s?(?:들|반영|인정)"
    r"|평점(?:\s?평균)?(?:에|[이은도]?\s?(?:올라|오르|바뀌|변해|다시|계산))|gpa(?!\s(?:is|was|of)\b|是)"
    r"|\b(?:old|previous|original|first|earlier)\s(?:grade|[a-f]\b)|\b(?:disappear|erase|replace|remove|delete|overwrit)|原来|之前的?成绩|旧成绩|取消|替换|覆盖|पुरान|पिछल|हट"
)

# 재수강한 뒤의 일은 온갖 말로 묻는다(「재수강하면 성적표에 두 번 다 나와?」). 위의 말이 없어도 이런 말이 있으면 뒤의 일을 물은 것이라, 두 조를 모두 더한다.
# 「재수강하면 안 돼?」는 할 수 있는지를 물은 것이다.
_AFTER_RETAKING = re.compile(
    rf"{_RETAKE}(?:을\s)?\s?(?:(?:하|마치|끝나)면(?!\s?(?:안\s?)?[되돼될됨됩])|해서|했|한\s|에서|하다|결과|(?:전|후|뒤|시)(?:에[는도]?|엔)?(?![가-힣]))"
    rf"|{_AGAIN}\s?(?:들으면(?!\s?(?:안\s?)?[되돼될됨됩])|들어서|들었)"
)


def retake_terms(question: str, search_words: str = "") -> tuple[str, ...]:
    """등급을 대고 재수강을 물은 질문의 검색어에 더할 말. 다른 질문이면 비어 있다."""

    read = _read(question, search_words)
    if not read:
        return ()
    text, terms = _plain(question), ["재수강", "수강신청과목"]
    old = _ASKS_THE_OLD.search(text)
    # 예전 성적을 물었으면 받고 싶은 성적은 사정이다. 받을 수 있는 성적을 적은 조까지 보내니, 「재수강해서 A+ 받으면 예전 C0는 삭제돼?」에
    # 「삭제 처리되지 않습니다」라고 답했다.
    highest = _ASKS_THE_HIGHEST.search(text) or not old and any(hoped and grade.startswith("A") for grade, hoped in read)
    season = _SEASON.search(text) or _SEASON.search(_plain(search_words))
    hopes = any(hoped for grade, hoped in read)
    if not (highest or old) and (hopes or _AFTER_RETAKING.search(text)):
        # 계절학기를 물으면 계절수업의 조들이 앞에 오고 다른 조에는 두 자리까지만 남는다(`seats_beside_season`). 둘 다 더하면 재수강 조건을 적은
        # 조가 밀려나므로, 받고 싶은 성적을 적었을 때만 받을 수 있는 성적의 조를 더한다.
        highest, old = (hopes, False) if season else (True, True)
    if highest:
        terms += ["성적의", "평가"]
        if season:
            # 받을 수 있는 성적을 적은 항의 첫말이다. 외국어 질문의 검색어에는 「성적」이 따로 들어 있어, 이 말이 없으면 성적을 적은 다른 조가 그
            # 자리에 온다.
            terms.append("재수강한")
    if old:
        terms += ["성적의", "이수구분의"]
    if ("F", False) in read and _ASKS_IF_IT_MUST.search(text):
        terms += ["교육과정의", "이수"]
        if _COURSE_IS_GONE.search(text):
            terms.append("변경시의")
    return tuple(dict.fromkeys(terms))


def seats_beside_season(query: str) -> int:
    """계절학기를 물어 다섯 자리가 모두 계절수업의 조일 때, 그 밖의 조에 줄 자리의 수(`chat_retrieval._ai_candidates`).

    재수강해서 받을 성적을 물었으면 둘이다. 재수강 조건과 받을 수 있는 성적은 서로 다른 조에 있다. 조건만 보내니 「계절학기로 D+ 재수강하면 A+ 받을 수
    있어?」에 「받을 수 있습니다」, 「상한은 없습니다」라고 답했다. 외국어 질문의 검색어에는 `keep_retake`가 더한 말이 이미 들어 있다.
    """

    words = " ".join((query, *retake_terms(query)))
    return 2 if all(word in words for word in ("수강신청과목", "성적의", "평가")) else 1


def keep_retake(question: str, words: str) -> str:
    """외국어 질문이 등급을 대고 재수강을 물었는데 한국어 검색어에 그것이 빠졌으면, 더할 말을 뒤에 붙인다.

    모델은 「I got a D+ … Can I take the same course again」를 「재수강 학점 인정」으로 옮긴다. 등급이 없어서 `retake_terms`가 알아보지 못한다.
    """

    known = retake_terms(words)
    return " ".join((words, *(term for term in retake_terms(question, words) if term not in known and term not in words)))


# --- 조문의 조건과 견주기 -----------------------------------------------------------------------------------------

_SIGNED = "|".join(map(re.escape, GRADES[:-1]))
# 재수강 조건. 등급 글자 하나만 적은 조건(「C등급 이하」)은 C+가 드는지 알 수 없어 읽지 않는다.
_CONDITION = re.compile(rf"(?P<grade>{_SIGNED}) ?(?:등급 ?)?이하")
# 재수강해서 받을 수 있는 성적. 「A등급을 초과할 수 없다」의 A등급은 A0이다. A+라면 막는 것이 없는 말이 된다.
_HIGHEST = re.compile(rf"(?P<grade>{_SIGNED.removeprefix(re.escape(GRADES[0]) + '|')}|[A-D]) ?등급을 초과할 수 없다")
# 꼭 재수강해야 하는지 물은 질문. 조문은 「재수강할 수 있다」고 적는데, 견준 줄만 주면 모델이 「반드시 재수강해야 합니다」라고도 답했다.
# 재수강한다는 말 바로 뒤에 하지 않는다거나(「재수강 스킵 가능?」) 하는 수밖에 없다는 말(「재수강 확정인가여」)이 오는지, 그냥 두겠다는 말(「걍 버려도
# 되냐」)이 있는지로 가린다.
_ASKS_IF_IT_MUST = re.compile(
    rf"(?:{_RETAKE}|{_AGAIN}\s?(?:(?:꼭|굳이)\s?)?(?:들|듣|수강|이수))[가-힣]{{0,2}}\s?(?:[거것게][가-힣]?\s?)?(?:(?:꼭|반드시|무조건|굳이)\s?)?"
    r"(?:안\s?[하해했할한]|않|하지\s?않|(?:할지\s?)?말[고든까지]|생략|스킵|패스|못\s?피|피[하할해]|해도\s?그만|원하는|자유|내\s?맘|해야|[어아]야|필수|의무|필요|강제|확정|빼박|국룰|[하으]라[고는던]|선택(?!\s?(?:과목|교과)))"
    rf"|(?:꼭|반드시|무조건|의무적으로|강제로|의무|강제)\s?(?:{_RETAKE}|다시\s?듣)|다시\s?안\s?들"
    r"|(?:그냥|걍|그대로|이대로|이\s?상태로)\s?(?:두|둬|둘|둔|놔|냅|내버|버[려리]|묻|넘)"
    r"|\b(?:have\sto|need\sto|must\si|don'?t|without|skip|never|forced\sto|make\s(?:you|me|us))\s(?:re-?tak|re-?do|repeat|tak\w+)|\b(?:required|mandatory|compulsory|oblig\w+|necessary|optional(?!\s(?:course|class|subject)))\b"
    r"|\bway\saround\b|\b(?:leave|live\swith)\sit\b|\bignore\b|\bmy\s(?:choice|decision)\b|\bup\sto\sme\b"
    r"|必须|强制|义务|必要|用得着|用不着|一定[要得]|非[^。！？!?]{0,4}不可|不重修|不用重|不管|要不要重|需要重|(?<!想)[要得]重修[^。！？!?]{0,4}吗"
    r"|ज\u093c?रूरी|अनिवार्य|पड\u093c?(?:ेग|त)|बाध्य|मर्जी|ऐसे\sही\s|(?:द[ोु]बारा|फिर\sसे|री-?टेक|रिपीट)\s(?:न|ना|नहीं)\s(?!\S+\sसक)"
)
_NOT_A_MUST = "재수강은 할 수 있는 것이지 해야 하는 것이 아니다."
# 필수 과목에서 받은 F는 다르다. 필수 과목은 이수해야 한다고 정한 조를 함께 보내도, 모델은 F가 이수하지 못한 것인 줄 몰라 「의무가 아닙니다」라고 답했다.
# 「반드시」를 빼도 그런 답이 남았다.
_A_MUST = "F를 받은 필수 과목은 아직 이수하지 못한 과목이라 반드시 재수강해서 이수해야 한다."
# 이 말이 없으면 필수 과목은 이수해야 한다고만 옮기고, 재수강해야 하는지는 답하지 않을 때가 있었다.
_SAY_IF_IT_MUST = "꼭 재수강해야 하는지 답에 씁니다."
_REQUIRED_COURSE = re.compile(
    r"(?:(?:전공|교양|지정|msc)\s?필수|필수\s?(?:과목|교과|전공|교양)|전필|교필)(?![가-힣]?\s?(?:아니|아닌|말고))"
    r"|\b(?:required|core|compulsory|mandatory)\s(?:course|class|subject|major)|\b(?:a|my|the)\s(?:required|core|compulsory|mandatory)\s(?:\w+\s){1,3}(?:course|class|subject)"
    r"|必修|(?:अनिवार्य|कोर)\s(?!ह|रूप|नहीं)(?:\S+\s){0,2}(?:विषय|कोर्स)"
)
# F를 받은 과목이 없어졌거나 이제 필수가 아니라는 말. 이때는 이수하지 않아도 된다고 정한 조가 따로 있다.
_COURSE_IS_GONE = re.compile(
    r"(?:과목|수업|강의|전필|교필|필수)\S?\s?(?:\S{1,6}\s)?(?:없어[졌져지진질]|사라[졌져지진질]|폐지)|(?:없어진|사라진|폐지된)\s"
    r"|(?:교육과정|교과과정|커리큘럼|커리)\S?\s?(?:바뀌|바뀐|변경|개편)|(?:선택(?:과목)?|전선|교선)으로\s?(?:바뀌|바뀐|변경|됐|되었|된)|(?:이제|지금은|더\s?이상|더는)\s(?:\S+\s){0,2}(?:필수|전필|교필)(?:\s?과목)?[이가]?\s?(?:아니|아닌)"
    r"|\bno\slonger\s(?:offer|exist|available|required|a\srequired|mandatory|compulsory|taught)|\babolish|\bdiscontinu|\bremoved\sfrom\sthe\s(?:curriculum|program)|curriculum\s(?:has\s|was\s)?chang|(?:became|now)\san\selective"
    r"|(?:课|科目)[^。！？!?，,]{0,6}(?:取消|废除|停开|撤销)|改成(?:了)?选修|变成(?:了)?选修|बंद\sहो"
)
# 재수강할 수 있는지 물은 말. 받을 성적이나 예전 성적을 함께 적었어도(「C+인데 A0 받고 싶어. 재수강 돼?」) 이 말이 있으면 되는지를 물은 것이다.
_ASKS_IF_IT_CAN = re.compile(
    rf"{_RETAKE}[은는이가도을를]?\s?(?:할\s?수|가능|대상|[되돼될됨됩])|{_AGAIN}\s?(?:들을\s?수|듣는\s?[거것게][가-힣]?\s?(?:가능|[되돼될됨됩]))|자격|둘\s?중에?\s(?:뭐가|어느\s\S+)\s[되돼]"
    r"|\b(?:eligible|allowed\sto|can\si\s(?:re-?take|repeat|redo))\b|(?:能|可以)再?重修|(?:दोबारा|फिर\sसे)\s(?:\S+\s){0,2}सकत"
)


@dataclass(frozen=True)
class Comparison:
    snippets: tuple[str, ...]  # 조건을 풀어 적은 조문들. 조건이 없는 조문은 받은 그대로다.
    note: str  # 질문 아래에 적을 한 줄. 견줄 종전 성적이나 조건이 없으면 비어 있다.
    asked: bool  # 그 등급의 재수강을 물은 질문인지. 다른 일을 물은 질문(「D+ 재수강 신청은 언제 해?」)이면 아니다.
    barred: bool = False  # 재수강을 물었는데 적은 등급이 모두 조건에 들지 않는지


def compare(snippets: Sequence[str], question: str, search_words: str = "") -> Comparison | None:
    """질문의 등급을 찾은 조문의 재수강 조건과 견준다. 질문에 등급이나 재수강이 없거나 조문에 조건이 없으면 None이다.

    등급과 재수강을 적고 다른 일을 물은 질문(「D+ 재수강 신청은 언제 해?」)에도 조문은 풀어 적는다. 그대로 보내니 묻지도 않은 「D+는 재수강
    대상에 해당하지 않습니다」를 답에 섞었다. 견준 줄은 할 수 없는 등급일 때만 적는다. 「A0 받은 과목 재수강하면 신청 학점에 포함돼?」에 풀어
    적기만 하니 「A0 등급을 받은 과목은 재수강이 가능하며」라고 답했다.
    받을 성적이나 예전 성적을 물은 질문도 그렇다. 「D+는 든다」까지 적어 주니 「예전 D+ 기록은 어떻게 돼?」에 「재수강할 수 있습니다」라고만
    답하기도 했다.
    """

    read = _read(question, search_words)
    asked = bool(read)
    if not asked and (read := _read_beside(question, search_words)) is None:
        return None
    limits, written = {}, []
    for snippet in snippets:
        lines = snippet.split("\n")
        for index, line in enumerate(lines):
            if "재수강" not in line:
                continue
            if match := _CONDITION.search(line):
                limits.setdefault(match["grade"], match.group())
                line = _insert(line, match.end(), f"({', '.join(_down_from(match['grade']))})")
            if match := _HIGHEST.search(line):
                highest = _full(match["grade"])
                above = GRADES[:GRADES.index(highest)]
                line = _insert(line, match.end(), f"({highest}까지 받을 수 있고 {', '.join(above)}는 받을 수 없다)")
            lines[index] = line
        written.append("\n".join(lines))
    if tuple(written) == tuple(snippets):
        return None
    if len(limits) != 1:
        # 조건이 둘로 갈리면(학부와 대학원) 학생이 어느 쪽인지 모르므로 풀어 적기만 한다.
        return Comparison(tuple(written), "", asked)
    limit, wording = limits.popitem()
    allowed = _allowed((grade for grade, hoped in read if not hoped), limit)
    barred = asked and bool(allowed) and not any(allowed.values())
    text, terms = _plain(question), retake_terms(question, search_words)
    must = _ASKS_IF_IT_MUST.search(text)
    if not asked or "성적의" in terms and not (must or _ASKS_IF_IT_CAN.search(text)):
        allowed = {grade: inside for grade, inside in allowed.items() if not inside}
    names = _spoken(question)
    sentences = [
        f"{grade}{names.get(grade, '')}는 " + (f"「{wording}」에 든다." if inside else f"{limit}보다 높아 「{wording}」에 들지 않는다.")
        for grade, inside in allowed.items()
    ]
    if must and allowed and all(allowed.values()):
        if "F" not in allowed:
            # 필수 과목이면 「D+는 통과한 성적이라 이미 이수한 것이다」도 적어 보았는데, 「D+는 재수강 대상이 아니므로 졸업할 수 있습니다」라고 답했다.
            sentences.append(_NOT_A_MUST)
        elif _COURSE_IS_GONE.search(text):
            pass  # 꼭 해야 하는지는 조문을 읽고 답하게 한다.
        elif _REQUIRED_COURSE.search(text):
            sentences.append(f"{_A_MUST} {_SAY_IF_IT_MUST}")
        else:
            # 필수 과목인지 적지 않은 F다. 「해야 하는 것이 아니다」까지만 적으면 필수 과목의 F에는 틀린 말이 된다.
            sentences.append(f"{_NOT_A_MUST} 다만 {_A_MUST}")
    elif len(terms) == 2 and (unsaid := [grade for grade, inside in allowed.items() if grade == limit or not inside]):
        # 되는지만 물은 질문이다. 조건에 적힌 바로 그 등급이거나 그보다 높으면 조문의 조건만 옮기고 끝날 때가 있었다.
        # 「C+도 되는지」라고만 적으니 될 것으로 읽고 「A0는 재수강이 가능합니다. … A0는 대상에서 제외됩니다」라고 답하기도 했다.
        sentences.append(f"{', '.join(unsaid)}가 되는지 안 되는지 답에 씁니다.")
    return Comparison(tuple(written), " ".join(sentences), asked, barred)


def conditions(text: str) -> tuple[str, str]:
    """규정 글에서 읽은 (재수강할 수 있는 종전 성적, 재수강해서 받을 수 있는 가장 높은 성적). 읽지 못한 것은 빈 글이다.

    규정의 적는 법이 바뀌어 읽지 못하면 아무것도 견주지 않는다. 새 개정본을 올리기 전에 `api/scripts/eval_retrieval.py`가 이것으로 알려 준다.
    """

    lines = [line for line in text.split("\n") if "재수강" in line]
    limit, highest = (next(filter(None, map(pattern.search, lines)), None) for pattern in (_CONDITION, _HIGHEST))
    return limit.group() if limit else "", _full(highest["grade"]) if highest else ""


def _spoken(question: str) -> dict[str, str]:
    """질문이 등급을 말로 적었으면(「씨쁠」) 견준 줄의 등급 뒤에 붙일 그 말. 「C+(씨쁠)」처럼 적어야 모델이 어느 등급인지 안다."""

    text = _plain(question)
    said = {grade: text[start:end].upper() for grade, start, end in map(_grade, _GRADE.finditer(text))}
    return {grade: f"({word})" for grade, word in said.items() if grade.casefold() not in text}


def _full(grade: str) -> str:
    return grade if len(grade) == 2 else grade + "0"


def _insert(line: str, position: int, text: str) -> str:
    return line[:position] + text + line[position:]


def _down_from(grade: str) -> tuple[str, ...]:
    return GRADES[GRADES.index(grade):]


def _allowed(received: Iterable[str], limit: str) -> dict[str, bool]:
    """종전 성적마다 조건에 드는지. 글자 하나로 적은 「C」는 C+일 수도 C0일 수도 있어서, 둘 다 들거나 둘 다 들지 않을 때만 넣는다."""

    allowed = {}
    for grade in received:
        inside = {full in _down_from(limit) for full in GRADES if full.startswith(grade)}
        if len(inside) == 1:
            allowed[grade] = inside.pop()
    return allowed

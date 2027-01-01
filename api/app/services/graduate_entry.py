"""대학원 이야기를 한 질문이 들어가려는 사람의 것인지, 이미 다니는 학생의 것인지 가린다.

「석사 갈 때 전공 바꾸면 안 되나?」의 답은 대학원의 입학자격을 적은 조에 있다. 지원할 전공은 대학에서 배운 전공과 관계없다. 그런데 이미 대학원에
다니는 학생의 전공변경을 적은 조에도 학생이 쓰는 말로 「전공 바꾸기」가 적혀 있어 그 조가 앞에 왔고, 같은 계열 안에서만 된다고 거꾸로 답했다
(2027-01-01 실제 모델, 세 번에 세 번). 제목에 「다른 학과」와 「학점인정」이 있는 조가 함께 가면 학점을 몇 점까지 인정하는지로 답하기도 했다.

- 대학원의 전공변경을 적은 조는 이미 다니는 학생의 질문일 수 있을 때만 보낸다(`may_be_enrolled`).
- 들어가려는 사람이 다른 전공을 고를 수 있는지 물은 질문이면(`enters_another_field`) 지원할 전공을 적은 항의 말을 검색어에 보탠다(`entering_words`).
  다니는 학생에게 관계없이 지원할 수 있다고 답하면 틀리므로, 어느 쪽인지 모르면 보태지 않는다.
- 다니는 학생이 다른 학과로 바꾸는 일을 물었으면(`asks_to_change`) 어느 학과끼리 같은 계열인지는 규정에 없다고 알려 준다.
- 다니는 학생이거나 대학원의 졸업과 학점을 물었으면(`asks_in_graduate_school`) 학부의 전과와 졸업을 적은 조를 쓰지 않는다. 「석사 졸업하려면 몇 학점?」에 학부의 졸업학점을 답했다.
- 대학원을 함께 말한 학부생이면(`asks_in_college`) 대학원의 조를 앞당기지 않는다. 「3학년인데 대학원도 생각하고 있어요. 조기졸업 요건은?」에 대학원의 조가 앞에 왔다.
"""

import re

from app.services.retake_question import plain


_GRADUATE = r"(?:대학원|(?<!(?<![가-힣])학)(?<!학[.·‧∙ᆞ/\-~])석사|박사|석박|(?<![가-힣])(?:석통|원생)|(?<!석사)(?<!석사\s)통합\s?과정)"  # 「학석사 과정」과 「학·석사 연계」는 학부생이 신청하는 다른 일이다. 「공학석사」는 대학원이다.
_COLLEGE = r"(?:학부|학사|대학(?!원))"
_FIELD = r"(?:전공|학과|계열|분야|(?:(?<![가-힣])|(?<=다른)|(?<=딴))과(?!정))"
_DIFFERENT = r"(?:다[른르를릅]|달[라리]|딴|바[꾸꿔꿀뀌뀐]|같[은아을습지]|동일|일치|비슷|상관|관계|관련|무관|제한|제약|따[지져]|중요|맞[아으지는])"
_GAP = r"[^.?!\n]"
_MOVE = r"(?:전과(?!목)|옮[기겨긴길겼]|갈아[타탈])"
# 「3년 근무 후 기계공학에서 인공지능으로 석사과정 전과 시」는 회사에 다니다 들어오려는 사람의 외국어 질문을 옮긴 말이다.
_GRADUATED = r"(?:졸업\s?(?:하고|하면|후|한\s?(?:뒤|다음)|자|생)|근무\s?(?:후|한\s?(?:뒤|다음)))"

# 배운 것을 먼저 대고 대학원을 말한 질문: 「물리학과인데 대학원은」, 「경영학과 다니는데 석사는」, 「컴공 아닌데 컴공 대학원」.
# 뒤에 바꾼다는 말이 오면 다니는 학생일 수도 있다(「전자과인데 대학원 전공 바꿀 수 있어?」).
_STUDIED_BEFORE = (
    r"(?:(?:[가-힣]과|공학|전공|계열|예체능|학부생|[가-힣]대)(?:인데|이?[었였]는데|이고|\s?(?:했|다니|하)는데|\s?하고\s?있는데)|아닌데|아니[면고]|아니[어라]도|안\s?맞(?:는데|으면|아도))"
    rf"{_GAP}{{0,25}}{_GRADUATE}(?!{_GAP}{{0,15}}(?:바[꾸꿔꿀뀌]|변경))"
)
# 배운 것과 지원할 것이 다르다거나 같아야 하냐는 말
_ANOTHER_FIELD = re.compile(
    rf"{_FIELD}{_GAP}{{0,20}}{_DIFFERENT}|{_DIFFERENT}{_GAP}{{0,20}}{_FIELD}|배운\s?[것거걸게]{_GAP}{{0,8}}{_DIFFERENT}|아무\s?{_FIELD}|(?:공학|[가-힣]과)에서\s?(?:[가-힣A-Za-z]{{1,12}}\s?){{1,3}}로\s|비\s?전공|타\s?(?:전공|학과|계열|과)|출신|{_STUDIED_BEFORE}"
    rf"|(?:[가-힣]공|대학|학부|[가-힣]과)\S{{0,3}}\s?(?:나[왔온와]|졸업)|(?:복수|부)\s?전공\S{{0,2}}\s?[했한]|{_GRADUATE}(?:과정)?[은는]{_GAP}{{1,15}}(?:쪽|(?<!어디)로\s)"
    rf"|학부(?:는|에서는|\s?때(?!부터)|\s?전공)|학사(?:는|\s?전공)|[가-힣]과\s?[1-4]\s?학년{_GAP}{{0,25}}{_GRADUATE}"
)
# 대학원에 들어간다는 말
_HEADS_FOR = re.compile(
    rf"{_GRADUATE}{_GAP}{{0,25}}(?:진학|입학|입시|원서|도전|지원(?!금|\s?받|\s?사업|\s?제도|\s?정책|\s?센터|비)|(?:들어|넘어|올라)[가갈]"
    r"|(?<![가-힣])(?:가[려도]|가고\s?싶|가는\s?[거건게것]|갈(?:려|래|\s?(?:때|수|까|건|거|생각|예정|계획))|넣[어을]))"
    rf"|{_GRADUATED}{_GAP}{{0,40}}{_GRADUATE}{_GAP}{{0,15}}{_MOVE}|(?:진학|입학|지원|입시){_GAP}{{0,15}}{_GRADUATE}|(?<!학)(?:석사|박사)\S{{0,3}}\s?(?:과정\S{{0,2}}\s?)?(?:[하따]고\s?싶|[하따]려|해\s?보[고려]|시켜)|{_STUDIED_BEFORE}"
    rf"|{_GRADUATE}(?:과정)?\s?부터는?\s"
    rf"|{_GRADUATE}{_GAP}{{0,15}}아무\s?{_FIELD}|아무\s?{_FIELD}{_GAP}{{0,10}}{_GRADUATE}"
    # 대학원이라고 적지 않아도 학부 전공을 따지는지 묻는 지원은 대학원 이야기다: 「학부 전공 무관하게 뽑나요?」
    rf"|(?:학부|학사)\s?전공{_GAP}{{0,8}}(?:무관|상관|관계){_GAP}{{0,8}}(?:지원|입학|뽑)|지원{_GAP}{{0,8}}(?:학부|학사)\s?전공{_GAP}{{0,8}}(?:무관|상관|관계)"
)
# 「학부랑 대학원 전공이 달라도 되나요?」처럼 두 과정의 전공을 견준 말도 들어가는 이야기다. 「대학원 전공 변경 규정도 학부랑 같아요?」는 아니다.
_TWO_DEGREES = re.compile(
    rf"(?:{_COLLEGE}{_GAP}{{0,20}}{_GRADUATE}|{_GRADUATE}{_GAP}{{0,20}}{_COLLEGE}|석사{_GAP}{{0,20}}박사|박사{_GAP}{{0,20}}석사){_GAP}{{0,20}}{_DIFFERENT}"
    rf"|(?:{_COLLEGE}|석사){_GAP}{{0,10}}{_DIFFERENT}{_GAP}{{0,15}}{_GRADUATE}"
)
# 답이 다른 조에 있는 것을 묻는 말
_SOMETHING_ELSE = re.compile(
    r"장학|등록금|학비|연구비|생활비|기숙사|조교|병역|취업|휴학|복학|자퇴|제적|재입학|편입\S{0,2}\s?(?:지원|하)|수료|논문|학점(?!은행)|평점|성적|수업|강의|(?<!배운\s)(?<!들은\s)(?<!이수한\s)과목|수강|증명"
    r"|언제|며칠|몇|기간|연계|미리|보충|면접|서류|시험|정원|경쟁|추천|비자|토익|졸업\s?요건|조기\s?졸업|유예|(?:복수|(?<!학)부|융합)\s?전공(?!\S{0,2}\s?(?:했|한\s|한[거것걸]|출신|으로))"
)
# 바꾼다는 말과 옮긴다는 말. 옮긴다는 말은 다니는 학생의 말로 보되, 대학을 졸업한 뒤의 일로 적었으면 들어가려는 사람의 말이다.
_CHANGES = re.compile(r"바[꾸꿔꿀뀌뀐]|변경|환승|이동")
_MOVES = re.compile(_MOVE)
_AFTER_COLLEGE = re.compile(rf"{_GRADUATED}{_GAP}{{0,60}}{_MOVE}")
# 들어가면서 옮긴다는 말도 그렇다: 「대학원 진학할 때 다른 과로 옮길 수 있어요?」, 「석사 가면서 컴공으로 갈아타도 돼요?」. 「대학원 갈 때 유리하게 지금 전과하려고요」는 학부의 전과다.
_MOVES_ON_ENTERING = re.compile(
    rf"{_GRADUATE}{_GAP}{{0,12}}(?:(?:진학|입학|지원)\s?(?:할\s?때|하면서|하며|시(?![가-힣]))|(?:가면서|갈\s?때))(?:(?!지금|미리|먼저|전에|학부|유리)[^.?!\n]){{0,25}}{_MOVE}"
)
# 대학원에 간다고 적었으면 들어가면서 옮긴다는 말이 되는 것: 「대학원은 전자과로 옮겨서 가려고요」, 「전공을 갈아타서 대학원 가고 싶어요」
_MOVES_TO_ENTER = re.compile(rf"{_GRADUATE}(?:과정)?[은는]{_GAP}{{1,20}}로\s?(?:옮|갈아)|(?:옮겨|갈아타)서{_GAP}{{0,6}}{_GRADUATE}")
# 석사를 마치고 박사과정에서 다른 전공으로 바꾼다는 말도 새로 들어가는 이야기다. 외국어 질문을 옮긴 글에 많다(「경영학 석사 졸업자가 산업공학 박사 과정으로 전과할 수 있나요?」).
# 「석사나 박사 과정에서 전공을 변경할 수 있나요?」는 다니는 학생의 말이므로, 석사를 마쳤거나 다닌다는 말이 사이에 있어야 한다.
_UP_TO_A_DOCTORATE = re.compile(
    rf"석사{_GAP}{{0,25}}(?:졸업|출신|마[치친쳤]|끝[나내난]|전공(?:한|했|하고|자|과\s?(?:다[른르]|달[라리]))|학위(?!\s?과정)|과정\s?중(?:인데|에|\s)){_GAP}{{0,30}}박사{_GAP}{{0,25}}"
    rf"(?:{_MOVE}|(?:{_FIELD}\S{{0,2}}|(?<!과정으)(?<!박사)로)\s?(?:바[꾸꿔꿀뀌]|변경))"
)
# 「물리학과 4학년」은 학부생이다. 「대학원 기계과 2학년」과 「기계과 2학년 석사」는 아니다.
_UNDERGRADUATE = re.compile(
    rf"학부생(?:인데|이에요|입니다|이고)|학부\s?(?:\S{{1,6}}\s?)?[1-4]\s?학년|^(?:(?!{_GRADUATE}).)*[가-힣]과\s?[1-4]\s?학년(?!\s?{_GRADUATE})"
)


def _enrolled(degree: str) -> re.Pattern[str]:
    """`degree`에 이미 다니거나, 들어간 뒤의 일을 물은 말. 이런 학생에게는 전공변경의 조가 답이다."""

    # 「대학원 가려고 회사 다니면서」, 「대학원 준비 중인데」, 「석사 지원하는 4학년인데」는 아직 들어가지 않은 사람이다.
    between = r"(?:(?!가려|가고|갈|지원|진학|입학|준비|고민|생각|고려|알아|찾|희망|원하|학부|학사)[^.?!\n])"
    return re.compile(
        rf"{degree}(?:과정)?생(?!각)|{degree}(?:\s?과정)?\s학생(?!\s?(?:모집|선발|되)|[을이]\s?(?:뽑|되))|{degree}에서(?!{_GAP}{{0,25}}{_COLLEGE})|{degree}\S{{0,2}}\s?(?:왔|와서|와\s?보니|온\s?지)|{degree}(?:과정)?에\s?있"
        rf"|{degree}{between}{{0,8}}(?:다니|다녀|다닌|다녔|재학|재적|[1-6]\s?(?:학기|학년|년)|[첫한]\s?학기|신입생(?!\s?(?:모집|선발))|(?<!나)중(?:인|이|에|간|$|\s))"
        rf"|{degree}{between}{{0,12}}(?:안\s?맞(?!아도)|잘못\s?[고골선])|{degree}(?:과정)?\S{{0,2}}\s?(?:하(?:다가|면서|는데|며|는\s?사람|고\s?있)|밟고\s?있|인데|이에요|이야|예요|입니다|이?라서)"
        r"|(?<![가-힣])(?:원생|가서)|(?:입학|진학)\s?(?:했|한(?!다)|이?후|뒤|하고(?!\s?[싶파]|자)|하자마자|하면(?!서))|들어(?:왔|와|온|갔|가서|가자마자|가면(?!서)|가고(?!\s?[싶파]|자)|간(?!다))|합격\s?(?:했|한|하고|해서|후|뒤)|붙(?:었|고\s?나)"
        r"|지원\s?(?:했|한\s)|(?:연구실|교수님?|랩실?)\S{0,2}\s?(?:바[꾸꿔꿀뀌]|변경|안\s?맞)"
    )


_IN_GRADUATE_SCHOOL, _IN_A_DOCTORATE = _enrolled(_GRADUATE), _enrolled("박사")
# 석사과정을 다니며 다른 전공의 박사과정을 알아보는 학생은 다니고 있지만 들어가려는 사람이다.
_TO_A_DOCTORATE = re.compile(rf"박사{_GAP}{{0,18}}(?:진학|지원|입학|뽑|가[려도고]|갈|하고\s?싶|하려)|{_UP_TO_A_DOCTORATE.pattern}")
_NAMES_GRADUATE_SCHOOL = re.compile(_GRADUATE)


def names_graduate_school(text: str) -> bool:
    """대학원을 말한 글이면 참이다. 질문에도 조문에도 쓴다."""

    return _NAMES_GRADUATE_SCHOOL.search(plain(text)) is not None


# 영어, 중국어, 힌디어 질문에서 대학원을 가리키는 말. 「graduate」만으로는 졸업한다는 말이기 쉽다. 「MS」는 큰 글자일 때만 센다(「Ms. Kim」).
_FOREIGN_GRADUATE_SCHOOL = re.compile(
    r"(?i:\bmaster(?:['’]?s|\s(?:of|in|degree|program|course|student))\b|\bm\.?\s?(?:tech|sc)\b|\bph\.?\s?d\b|\bdoctora(?:te|l)\b|\bpost-?grad"
    r"|\bgrad(?:uate)?[\s-](?:school|program|student|degree|stud(?:y|ies)|level|admission|course|class))|\bMS\b(?!\s?(?:Office|Word|Teams|Excel))"
    r"|[硕碩]士|博士|研究生|[读讀考]研|[读讀]博|[硕碩]博|大[学學]院|मास्टर|पी\.?\s?एच\.?\s?डी|स्नातकोत्तर|एम\.?\s?(?:टेक|एससी)|डॉक्टरेट"
)


def mentions_graduate_school(message: str) -> bool:
    """외국어 질문이 대학원을 말했는지. 한국어로 옮기라는 글에 대학원의 줄을 더할지 정할 때 쓴다."""

    return _FOREIGN_GRADUATE_SCHOOL.search(message[:1000]) is not None


def _asked(question: str) -> str:
    """읽을 글. 외국어 질문은 둘째 줄이 검색어인데, 모델은 들어가려는 질문에도 거기에 「대학원 전공변경」이라고 적는다. 그래서 첫 줄만 본다."""

    return plain(question.strip().split("\n", 1)[0])[:500]


def _moves_on_entering(asked: str) -> bool:
    return _MOVES_ON_ENTERING.search(asked) is not None or _MOVES_TO_ENTER.search(asked) is not None and _HEADS_FOR.search(asked) is not None


def _moves_now(asked: str) -> bool:
    return _MOVES.search(asked) is not None and not (_AFTER_COLLEGE.search(asked) or _UP_TO_A_DOCTORATE.search(asked) or _moves_on_entering(asked))


def _is_enrolled(asked: str) -> bool:
    attends = _IN_A_DOCTORATE if _TO_A_DOCTORATE.search(asked) else _IN_GRADUATE_SCHOOL
    return not _UNDERGRADUATE.search(asked) and (attends.search(asked) is not None or _moves_now(asked) and not _plans_to_go(asked))


def _heads_for(asked: str) -> bool:
    return any(said.search(asked) for said in (_HEADS_FOR, _MOVES_ON_ENTERING, _UP_TO_A_DOCTORATE)) or "변경" not in asked and _TWO_DEGREES.search(asked) is not None


# 대학원에 갈 생각이라는 말. 이런 사람이 옮긴다고 했으면 대학원 안에서 옮기는 일이 아니다.
_THINKS_OF_IT = re.compile(rf"{_GRADUATE}(?:과정)?(?:[을를은는도]|까지)?\s?(?:생각|고민|준비|목표|고려|아직|나중)")


def _plans_to_go(asked: str) -> bool:
    return _heads_for(asked) or _THINKS_OF_IT.search(asked) is not None


def may_be_enrolled(question: str) -> bool:
    """대학원을 말한 질문이 이미 다니는 학생의 것일 수 있으면 참이다. 다닌다는 말이 있거나, 들어간다는 말 없이 바꾼다고만 적은 질문이다."""

    asked = _asked(question)
    return _is_enrolled(asked) or _CHANGES.search(asked) is not None and not _plans_to_go(asked) and not _UNDERGRADUATE.search(asked)


# 학부를 함께 말했거나(「석사에 합격했는데 학부 졸업논문도 내야 해?」) 조를 번호로 짚은 질문. 「학부·석사 연계과정」은 학부생이 신청한다.
_COLLEGE_TOO = re.compile(r"학부|학사\s?(?:과정|졸업|학위|논문|전공|때|출신)|연계|제\s?\d+\s?조")
# 「3학년인데 대학원까지 생각하고 있어요. 조기졸업 요건이 뭐예요?」처럼 학부생이 대학원을 함께 말한 질문. 대학원 이야기보다 학년을 먼저 적었을 때만 센다.
_IN_COLLEGE = re.compile(rf"학부생|^(?:(?!{_GRADUATE}).)*(?<![가-힣\d])(?:(?:[1-4]|마지막)\s?학년|졸업반)(?!\s?{_GRADUATE})")
# 학부에만 있는 일을 하거나 그만두는 말(「석사 갈 건데 부전공이랑 복수전공 중에 뭐가 학점이 적어요?」). 「복수전공한 쪽으로 석사에 지원돼요?」는 대학원에 들어가는 이야기다.
_SECOND_MAJOR, _TAKES_OR_DROPS = re.compile(r"(?:복수|(?<!학)부|융합|연계)\s?전공|복전"), re.compile(r"이수|학점|포기|취소")
# 대학원에 갈 생각이면서 옮긴다고 적은 사람 가운데 지금 학부에서 옮기려는 사람의 말(「대학원은 전자과로 가고 싶어서 지금 전과하려고요」)
_IN_COLLEGE_NOW = re.compile(r"전과|지금|미리|먼저|전에|부터|학부에서(?!는)")
# 대학원에 이미 들어왔다는 말. 「대학원 들어왔는데 전자로 넘어가고 싶어요」의 「넘어가다」는 들어간다는 말이 아니다.
_ENTERED = re.compile(r"들어[왔온]|(?:입학|진학)\s?(?:했|한(?!다))")
# 학기를 세거나 다닌다고 적은 말. 「석박통합 4학기째인데 딴 과로 환승 되냐」
_ATTENDS = re.compile(rf"{_ENTERED.pattern}|[1-6]\s?학기|재학|휴학")
# 학부생이 대학원 과목을 미리 듣는 일은 대학원을 적은 조에 답이 있다.
_GRADUATE_CLASS = re.compile(rf"{_GRADUATE}\S{{0,4}}\s?(?:전공\s?)?(?:수업|과목|교과목|강의)")
# 합격했지만 아직 들어가지 않은 사람. 이런 학생이 묻는 졸업은 학부의 졸업이기 쉽다(「대학원 붙었는데 졸업논문 떨어지면?」).
_ACCEPTED = re.compile(r"합격|붙[었고]")
# 다닌다고 적지 않았어도 대학원의 졸업이나 학점을 바로 물은 말: 「석사 졸업하려면」, 「대학원 조기졸업」
_GRADUATE_TOPIC = re.compile(
    rf"{_GRADUATE}(?:과정|학위)?[은는을를도의]?\s?(?:(?:조기|빨리|일찍)\s?)?(?:졸업(?!\s?(?:하고|후|한\s?(?:뒤|다음)|자|생|예정))|수료|이수|학점|논문)"
)


# 다른 학과나 전공으로 바꾸는 말. 「지도교수 변경은 어떻게 신청해요?」, 「연구실을 옮기고 싶어요」는 다른 일이고, 「과를 옮기겠다는 건 아니고요」는 바꾸지 않겠다는 말이다.
_TURNS = rf"(?:{_CHANGES.pattern}|{_MOVE})"
_CHANGES_FIELD = re.compile(rf"전과(?!목)|(?:{_FIELD}|소속|쪽|[가-힣]공|에서)(?:(?!교수|연구실|랩)[^.?!\n]){{0,12}}{_TURNS}")
_STAYS = re.compile(rf"{_TURNS}\S{{0,4}}\s?(?:[건게]|것[은이])\s?아니")


def asks_to_change(question: str) -> bool:
    """대학원에 다니는 학생이 다른 학과나 전공으로 바꾸는 일을 물었으면 참이다.

    대학원을 말하지 않은 「자전도 전과돼?」는 학부생의 질문이다. 다닌다는 말이 없으면 들어가려는 사람일 수 있어 세지 않는다(「수학 학사 전공에서 산업공학 석사 전공으로 변경하는 것이 가능한가요?」).
    """

    asked = _asked(question)
    return _NAMES_GRADUATE_SCHOOL.search(asked) is not None and _is_enrolled(asked) and _CHANGES_FIELD.search(asked) is not None and _STAYS.search(asked) is None


def asks_in_college(question: str) -> bool:
    """학부생의 질문이라고 적었으면 참이다. 대학원을 함께 말했어도 답은 대체로 학부의 조에 있다. 대학원 과목을 듣는 일을 물은 질문은 아니다."""

    asked = _asked(question)
    if _GRADUATE_CLASS.search(asked):
        return False
    if any(said.search(asked) for said in (_UNDERGRADUATE, _IN_COLLEGE)):
        return True
    of_college = (
        re.search(r"졸업\s?유예", asked) or _SECOND_MAJOR.search(asked) and _TAKES_OR_DROPS.search(asked)
        or (_moves_now(asked) or _CHANGES.search(asked)) and _plans_to_go(asked) and _IN_COLLEGE_NOW.search(asked)
    )
    # 석사를 다니며 박사과정을 알아보는 사람도 학부생은 아니다.
    return bool(of_college) and not (_IN_GRADUATE_SCHOOL.search(asked) or _is_enrolled(asked) or enters_another_field(question))


def asks_in_graduate_school(question: str) -> bool:
    """대학원생의 질문이 분명하면 참이다. 지금 다닌다고 적었거나 대학원의 졸업과 학점을 바로 물은 질문이다. 학부를 함께 말한 질문은 아니다."""

    asked = _asked(question)
    if not names_graduate_school(question) or any(said.search(asked) for said in (_COLLEGE_TOO, _UNDERGRADUATE)):
        return False
    attends = _is_enrolled(asked) and (_ENTERED.search(asked) or not (_heads_for(asked) or _ACCEPTED.search(asked)))
    return bool(attends) or _GRADUATE_TOPIC.search(plain(question)[:1000]) is not None


def has_entered(question: str) -> bool:
    """이미 대학원에 들어온 학생의 질문이 분명하면 참이다. 이런 학생에게 입학자격의 조를 보내면 다른 전공으로 관계없이 갈 수 있다고 틀리게 답한다."""

    return asks_in_graduate_school(question) and _ATTENDS.search(_asked(question)) is not None


def enters_another_field(question: str) -> bool:
    """대학원에 들어가려는 사람이 대학 때와 다른 전공을 고를 수 있는지 물었으면 참이다."""

    asked = _asked(question)
    another = any(said.search(asked) for said in (_ANOTHER_FIELD, _UP_TO_A_DOCTORATE)) or _moves_on_entering(asked)
    # 학부생이 옮긴다고 한 말은 학부의 전과다(「기계과 3학년인데 전과하고 대학원 가고 싶어요」).
    return _heads_for(asked) and another and not (_SOMETHING_ELSE.search(asked) or _is_enrolled(asked) or _moves_now(asked))


def entering_words(question: str) -> tuple[str, ...]:
    """들어가려는 사람의 질문에 보탤 검색어. 검색은 대학원을 말하지 않은 질문에서 대학원의 조를 뒤로 미루므로, 말하지 않았으면 「대학원」도 보탠다."""

    if not enters_another_field(question):
        return ()
    return ("지원전공", "관계없이") if re.search(_GRADUATE, _asked(question)) else ("대학원", "지원전공", "관계없이")

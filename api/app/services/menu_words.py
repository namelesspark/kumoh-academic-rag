"""식단 질문을 알아보는 데 쓰는 낱말표(menu_questions.py가 읽는다).

한국어·영어·중국어·힌디어를 한 표에 둔다. 「今天정찬식당吃什么」처럼 두 언어를 섞어 쓰는 학생이 많다.
질문은 `plain`으로 한 꼴로 맞춘 뒤에 견준다. 그래서 여기 적는 말에는 대문자와 작은따옴표가 없다(What's → whats).
로마자로 쓴 힌디어(aaj, khana)는 영어 칸에 적는다. 낱말 전체가 맞아야 한다는 규칙이 같아서다.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from app.services.hindi import one_spelling


MealTime = Literal["breakfast", "lunch", "dinner"]

UNION = ("union-set-meal", "union-a-la-carte", "union-snack-bar")
DORM = ("dorm-pureum", "dorm-oreum-1", "dorm-oreum-3")


@dataclass(frozen=True)
class Day:
    """질문이 가리킨 날. 실제 날짜는 답을 쓸 때 오늘을 기준으로 정한다.

    - offset: number일 뒤(오늘 0, 내일 1, 어제 -1)
    - weekday: number요일(월요일 0). week는 -1 지난주, 0 이번 주, 1 다음 주, 2 다다음 주, None 말하지 않음
    - weekend, week: week는 위와 같고, None이면 이번 주
    - date: month월 number일. 달을 말하지 않았으면 month가 None
    - next: 앞에서 물은 날의 다음 날. 앞 질문의 날에 later를 더한 것으로 바뀐다.
    """

    kind: Literal["offset", "weekday", "weekend", "week", "date", "next"]
    number: int = 0
    week: int | None = None
    month: int | None = None
    until: bool = False  # 「금요일까지」: 앞에 말한 날(없으면 오늘)부터 그날까지
    later: int = 0  # 그날에서 며칠 뒤인지. 「지난 금요일」은 다음에 오는 금요일에서 -7이다.
    past: bool = False  # 「월요일에 뭐였어?」: 다음에 오는 월요일이 아니라 오늘까지의 가장 가까운 월요일


def _compile(pattern: str) -> re.Pattern:
    """`\\b`를 영어 글자에만 맞춘다. 그래야 「menu를」, 「今天menu」의 menu도 낱말로 보인다."""
    return re.compile(pattern.replace(r"\b", r"(?a:\b)"))


def words(ko: str = "", en: str = "", zh: str = "", hi: str = "") -> re.Pattern:
    """네 언어의 말 가운데 하나.

    한국어 칸의 빈칸은 띄어 써도 붙여 써도 맞는다는 뜻이다. 영어와 힌디어는 낱말 전체가 맞아야 한다.
    힌디어는 모음 기호가 `\\w`에 들지 않아 `\\b` 대신 빈칸이나 쉼표를 본다. |는 앞서 떼어 낸 자리다(menu_questions.py).
    """
    parts = [ko.replace(" ", r"\s*"), en and rf"\b(?:{en})\b", zh, hi and rf"(?<![^\s|])(?:{hi})(?![^\s|,.!?])"]
    return _compile(one_spelling("|".join(filter(None, parts))))


# ---------------------------------------------------------------------------
# 한 꼴로 맞추기
# ---------------------------------------------------------------------------

_WEEKDAY = "월화수목금토일"
_ZH_DIGITS = {name: number for number, name in enumerate("一二三四五六七八九", 1)}


def _joined_weekdays(match: re.Match) -> str:
    """「월수금」, 「월, 화」 → 「월요일 수요일 금요일」. 요일 차례가 아니면 다른 말이다(「일월」)."""
    order = [_WEEKDAY.index(each) for each in match[0] if each in _WEEKDAY]
    return " ".join(f"{_WEEKDAY[day]}요일" for day in order) if order == sorted(set(order)) else match[0]


def _zh_number(match: re.Match) -> str:
    """「三十一号」의 「三十一」 → 31"""
    tens, ten, ones = match[1].rpartition("十")
    return str((_ZH_DIGITS.get(tens, 1) * 10 if ten else 0) + _ZH_DIGITS.get(ones, 0))


# 앞 답을 보고 하는 말(「헐」, 「별로네」, 「먹을 게 없네」)
REACTIONS = words(
    "(?:아|오|와|헐|음|이건|이거|그건|그게|(?:오늘)? (?:은|건|메뉴(?:가|는)?))? (?:다|또|좀|영|너무|진짜|완전|별로?|딱히|맨날|매일|(?:어제|아침|점심|저번)(?:이|하)?랑)? (?:"
    "(?:별로|맛 [있없](?:겠|을 듯)|(?:맛 [있없]어|매워|짜|달아|느끼해|(?:양 (?:이|도)?)? (?:많아|적어)|비싸|푸짐해) 보[여이인]|맵|짜|느끼하|싱겁|심심하|든든하|푸짐하|무난하|애매하|그럭저럭|그닥|감흥 없|양 (?:이|도)? (?:좀|꽤|너무)? (?:많|적)|나쁘지 않|아깝|고민되|먹기 싫|같은 [거것](?=네|이|야|다|인)|어쩔 수 없|싫|아쉽|비싸|질리|질린|지겹|지겨|똑같|비슷하|실망|패스(?:할[래게]|해야지)?|좋|괜찮|그렇|(?:먹을|먹고 싶은|땡기는|맛있는) (?:만한)? [게거것건](?:이|가)? (?:하나도|별로|진짜|꽤)? (?:없|많|있(?=[네다군]))|별거 없|(?:답|할 말|성의|재미|의미) (?:이|가)? 없|땡긴|(?:맘|마음)에 안 [들드]|입맛에 안 맞|(?:내)? 취향 아니|됐)"
    "(?:다|네|야|아|어|군|구나|겠다|겠네|이다|이네|인다|이겠다|았다|은데|는데|고|음)?|[안못] (?:땡[겨기긴]|끌[려리린]|당[겨기긴]|먹겠)[가-힣]{0,2}) 요?|"
    "(?:(?:오늘 은?|그냥|걍|대충|차라리|나가서|밖에서|집에서|라면 이나) )*(?:굶|때[우워]|떼[우워]|(?:사|시켜|해)? 먹)(?:어|워)?야 (?:겠[다네어]|지)|이[거건] (?:꼭|진짜|완전)? 먹고 싶[다네었][가-힣]{0,2}|이[게거] (?:다|끝|전부|뭐|머) (?:야|임|이야|예요|에요)|또 (?!뭐|머|어디|언제)[가-힣]{1,8}(?:네|이야|야)|"
    "오케이?|오키|앗싸|아싸|야호|에바[야다]?|꿀(?:이다|이네|맛)|존맛(?:이[다네겠]다?)?|배불[러렀][가-힣]{0,2}|잘 봤(?:[어다네]|습니다)|오호|어머나?|세상에|아이고|으엑|아하|에이|에휴|어휴|대박(?:이[다네])?|굿굿?|우와|노맛|글쎄|미쳤다|또야|그저 그렇네|맛없는 것만 나오네|입맛 없[다네어]|비주얼 별로[다네]?|실화[냐야]|아무튼|암튼|최고[네다]?|고맙다|감사감사|(?:그건|이건) 좀(?![가-힣])|(?:네|넵|예)? 알겠(?:어|음|습니다)|알았어|고마[워웠](?:어)? 요?|고맙습니다|(?:네|넵|예)? 감사(?:합니다|해요)?|땡큐|진짜|정말|그래|ㅋ+|ㅎ+|ㅠ+|ㅜ+|(?:ㅇㅋ)+|ㅇㅇ+|ㅇㅎ|ㄴㄴ|ㄱㅅ|"
    "(?<![가-힣])(?:헐|헉|와우?|오+|아+|으?음+|흠+|으+|윽|웩|앗|엥|하+|허허|어우|넵|넹|네+|응|어)(?![가-힣])",
    r"(?:that |it |this |they |those )?(?:all )?(?:sounds?|looks?|seems?) (?:so |really |pretty |very |a (?:bit|little) |kinda |too )?(?:good|great|nice|bad|ok|okay|boring|yummy|delicious|gross|awful|terrible|tasty|decent|fine|plain|bland|dry|light|basic|sad|simple|weird|expensive|filling|\w+(?<!ma)(?<!da)(?<!onl)y)|"
    r"(?:(?:that|it)['’]?s (?:a (?:bit|little) |kinda |so |really |pretty |too |very )?|(?:a (?:bit|little)|kinda|so|really|pretty|too|very) )(?:boring|disappointing|unfortunate|sad|gross|crazy|plain|bland|dry|light|basic|sad|simple|weird|filling|heavy|spicy|salty|oily|greasy|fishy|healthy|sweet|sour|pricey)|could be (?:better|worse)|"
    r"(?:i['’]?m |it['’]?s |that['’]?s )?(?:nothing|not) (?:so |that |very |really )?(?:great|good|bad|special|new|tempting|interesting|my (?:taste|thing|style)|into (?:it|that|this|those)|for me|i (?:like|want))|"
    r"i (?:don['’]?t|do not) (?:really )?(?:like|want) (?:it|that|this|those|these|them|any(?: of (?:it|that|them|those|these))?)|same (?:as (?:yesterday|always|usual|before)|again|old|thing)|(?:thats )?too (?:bad|much|expensive|spicy|oily)|"
    r"(?:i['’]?m )?not a fan|(?:i )?(?:hate|love) (?:it|that|this|those)|i['’]?ll pass|none of (?:that|it|this|those|these|them) (?:sounds?|looks?) (?:good|great)|(?:works|good|fine) (?:for|with) me|all good|(?:thats )?(?:fine|cool|pretty good|all)|(?:kinda|so|really) (?:boring|good|expensive)|whatever|never ?mind|no way|seriously|fair enough|makes sense|gotcha|appreciate it|(?:that )?sucks|interesting|again|"
    r"wow|whoa|oo+h?|ah+|aha|hm+|mm+|eww*|yuck|yum\w*|meh|ugh|u+h+|u+m+|eh|well|nah|nope|yeah|yes|yep|ok(?:ay)?(?: cool)?|alright|got it|i see|sure|lol|lmao|yikes|dang|darn|bummer|oof|ick|bleh|blah|aw+|yay|oops|phew|boo|a+rgh|jeez|gosh|oh (?:no|well|man)|cheers|hard pass|not sure|tasty|delicious|(?:ha){2,}|omg|damn|thanks(?: a lot| so much)?|thank you(?: so much| very much)?|thx|ty|good|nice|cool|great|perfect|awesome|boring|gross|no|"
    r"a+c+h+a+|th(?:ee|i)k(?: hai| tha+k)?|arr+e+(?: ya+r| wa+h+)?|are+ ya+r|ya+r|wah+|chh?i+|bekaa?r(?: hai)?|kuch (?:kha+s|a+ch+a|dhang ka) nahi(?: hai)?|(?:mujhe )?(?:ye |yeh |wo )?(?:kuch )?pasand nahi(?: aa?ya| hai)?|maza nahi aa?ya|roz (?:wahi|yahi)|(?:ye |yeh )?a+c+h+a+ nahi(?: hai| laga)?|(?:wahi|yahi) sab|sahi hai|badhiya|mast|ma[zj]e?da+r|yumm?y|(?:chalo |phir )?th(?:ee|i)k hai|koi baat nahi|rehne do|bas itna|mann? nahi(?: hai)?|mood nahi(?: hai)?|samajh (?:gay[ai]|aa gaya)|pet bhar gaya|chalo|chalega|ma[zj]a+ aa ga?ya|(?:kya )?bakwas(?: hai)?|"
    r"dh?anya?wa?a?d|shukriya|haa?n|nahi",
    "(?:看|听)(?:起来|着|上去)?(?:很|挺|还|都|真)?(?:不错|好吃|一般|可以|难吃)|(?:挺|还|真|好)(?:不错|好|行|可以|香|无聊)[的啊]?|(?:可以)+的?|好想吃(?!什么|啥|点)|好[滴嘞少油]啊?|赞|随便|没事|期待|老样子|没有?肉啊?|真的假的|都?没胃口|我?不爱吃(?:这个|这些)?|离谱|有点儿?[腻咸辣油甜酸淡贵少差]|[好真很](?:清淡|普通|单调|油腻|丰盛|素)啊?|都是[素肉辣]的?|服了|无语|吃不下|我?不感兴趣|(?:还)?凑合|笑死|(?:都)?没有?(?:什么|啥)?(?:好吃的|想吃的|喜欢的|意思)|辛苦了?|(?:都|我|今天的?|这个|那个|这些)?不(?:太|怎么)?(?:想吃|喜欢|好吃|合口味|行|要|错)了?|一般般?|好[吧呀]|好的|行吧?|哇塞?|[哦噢嗯啊哈]+|唉|哎[呀哟]?|"
    "太(?:难吃|贵|差|油|辣|咸|棒|好|少|多)了|(?:怎么)?又是(?:这个|这些|它)|(?:还是)?算了|[跟和]昨天(?:一样|差不多)|明白了?|知道了|懂了?|收到|(?:太|非常)?感谢了?|谢谢你?|谢了|多谢|真(?:不错|香|差|难吃)|吃?腻了",
    "(?:ये |यह )?अच्छा नहीं(?: है| लगा)?|अच्छा|ठीक(?: है| ठाक)?|ओके|वाह|अरे(?: यार| वाह)?|यार|हम्म*|ओह|छी|बेकार(?: है)?|कुछ (?:खास|अच्छा|ढंग का) नहीं(?: है)?|(?:मुझे )?(?:ये |यह )?(?:बिल्कुल |कुछ )?पसंद नहीं(?: आया| है)?|मज़ा नहीं आया|रोज़ (?:वही|यही)|(?:वही|यही) सब|बढ़िया|मस्त|मज़ेदार|यम्मी|बोरिंग|चलो ठीक है|कोई बात नहीं|रहने दो|बस इतना|मन नहीं(?: है)?|मूड नहीं(?: है)?|समझ (?:गया|गई|आ गया)|पेट भर गया|चलो|चलेगा|मज़ा आ गया|सही है|क्या बात है|(?:क्या )?बकवास(?: है)?|"
    "धन्यवाद|शुक्रिया|हां|नहीं",
)
# 표에 없는 짧은 말을 내뱉고(「돌았다 내일은?」, 「oof, and dinner?」) 이어 물은 글의 앞부분
EXCLAMATION = re.compile(r"[^,.!?…~，。！？\n]{1,30}[,.!?…~，。！？]+\s*(?=\w)|(?:[가-힣]+\s+){0,2}(?:[가-힣]*[네다군음임어아지죠요]|[가-힣]+[이거]야)\s+(?=\w)")
# 무엇이 어떻게 되었다는 말(「약국 닫았네」, 「보강 잡혔어」, 「the pool is closed」). 식당이나 음식 이야기가 아니면 다른 것을 말한 것이다.
STATE = words(
    "닫|잠[겼기긴겨]|막[혔히]|찼|없|있|왔|떴|잡[혔히았]|걸[렸리려]|끊|놓[쳤치]|[비눈] (?:가|이)? (?:온|오|와|내)|고장|꺼[졌지]",
    r"clos\w*|locked|full|stuck|slow|left|late|gone|arriv\w*|snow\w*|rain\w*|sick|open|(?<!that )(?<!this )(?<!it )(?<!they )(?<!those )(?<!these )(?:is|are|was|were)",
    "关|满|停|坏|不在|雨|雪|到了|没(?:开|来|有|电|水|网|到|空)", r"band|khul\w*|nahi hai|ho r[ae]h\w+|aa ?gay\w+|बंद|नहीं है|हो रह\S+|आ ग\S+",
)
# 내뱉은 말이 아니라 사정이나 제 일을 꺼낸 것(「늦잠 잤는데」, 「과제 망했다」, 「i lost …」)
OWN_MATTER = words(
    "(?:데|서|고|면|까|려고)$|(?<![가-힣])(?:내|나|제|저) (?:가|는)?(?![가-힣])|과제|숙제|시험|수업|강의|교실|전공|서류|휴강|보강|종강|개강|면접|발표|훈련|프린[터트]|인쇄|엘리베이터|승강기|비밀번호|비번|아이디|로그인|인터넷|고장|아프|아파|(?<![가-힣])방(?![가-힣])",
    r"i|im|ive|id|ill|my|me|we|our|exams?|class(?:es)?|majors?|transfer|print\w*|rooms?|cards?|broke\w*|fail\w*|forgot|missed|down|due|out|results?|main|mai|mujhe|muje|mera|mere|meri|hum",
    "我|咱|专业|课|考|校车|密码|打印|网|教室|病|坏|丢|忘|没交", "मैं|मुझे|मेरा|मेरे|मेरी|हम|हमें|परीक्षा|क्लास|रिजल्ट",
)

_GREETINGS = words(
    "좋은 (?:아침|저녁) (?:이에요|입니다|이야)?|굿 (?:모닝|이브닝)|(?<![가-힣])(?:하이|헬로우?|할로|방가|안뇽|하잉)(?![가-힣])", r"good (?:morning|afternoon|evening|day)|(?:morning|afternoon|evening)(?=\s*[,!.])",
    "[早上中下晚][上午]好|早安|早(?=[，,！!])|嗨|哈喽|哈啰|嘿", "सुप्रभात|नमस्ते|नमस्कार|हेलो|हैलो|हाय|namaste|namaskar",
)
# 물음에 앞서 한 말 하나와 그 뒤의 쉼표. 「Good morning, …」의 morning은 묻는 끼니가 아니다.
# 쉼표 없이 띄어 쓰기만 했으면 몇 낱말은 떼지 않는다. 「네 군데」의 네, 「no dorm food」의 no는 물음에 드는 말이다.
_FIRST_WORDS = _compile(
    rf"(?:{_GREETINGS.pattern}|{REACTIONS.pattern})[\u1100-\u11ff]*"
    rf"(?:\s*[,.!?~…，。！？]+\s*|\s*$|(?<!(?<![가-힣])[네어])(?<!\bno)(?<!good)(?<!nice)(?<!great)(?<!boring)(?<!nahi)(?<!{one_spelling('नहीं')})\s+)"
)


def without_first_words(message: str) -> str:
    """질문의 앞에 붙은 인사와 앞 답에 대한 말을 뗀 나머지. 그 말뿐인 글이면 빈 글이다."""
    text = one_spelling(message).casefold().strip()
    text = re.sub(r"\s+", lambda gap: "\n" if "\n" in gap[0] else " ", text)  # 표의 빈칸은 하나로 견준다. 길게 이어진 빈칸은 되짚는 데 오래 걸린다.
    while first := _FIRST_WORDS.match(text):
        text = text[first.end():]
    return text


# 위에서부터 차례로 바꾼다.
_SPELLINGS: tuple[tuple[re.Pattern, str | Callable[[re.Match], str]], ...] = tuple((_compile(pattern), full) for pattern, full in (
    (r"\bi['’]d\b|\bid(?= (?:like|love)\b)", "i would"), (r"['’‘`´]", ""), (r"à", "a"), (r"\bput on (?:the |your )?menu\b", "serve"),
    # 시각: 11:30, 11:00~13:00, 12-1시, 12-1pm. 날짜(12-1)로 읽지 않게 먼저 바꾼다.
    (r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", r"\1시\2분"),
    (rf"(?<![\d/.-])(\d{{1,2}}) ?[~∼～-] ?(\d{{1,2}})(?= ?(?:시(?!간)|[ap]m\b|点|baje|{one_spelling('बजे')}))", r"\1시 until \2"),
    (r"(?<![\d/.-])(1[0-2]|[1-9])-(1[0-2]|[1-9])(?=에? ?(?:열|여[나는니]|닫|운영|영업|하나|해))", r"\1시 until \2시"),  # 「12-1에 열어?」
    (r"\b(open|closed?|hours|is (?:breakfast|lunch|dinner)) ((?:from |at |between )?)(1[0-2]|[1-9])-(1[0-2]|[1-9])(?![\d/.-])", r"\1 \2\3시 until \4시"),
    (r"(?<!\d)([1-4]) ?[~∼～/-] ?([1-4])(?= ?(?:동|호관))", r"\1동 \2"),  # 오름관 1-3동
    # 날과 날 사이: 29~31일, 월~금, mon-fri
    (r"(\d{1,2}) ?[~∼～-] ?(\d{1,2})(?= ?(일(?!품)|[日号]))", r"\1\3 until \2"),
    (rf"(?<![가-힣])([{_WEEKDAY}]) ?[~∼～-] ?([{_WEEKDAY}])(?![가-힣])", r"\1요일 until \2요일"),
    (r"[~∼～]|(?<=[a-z])-(?=(?:mon|tue|wed|thu|fri|sat|sun))", " until "),
    (r"(?<=[a-z])-|-(?=[a-z])", " "),
    (rf"(?<![가-힣])(?!금일|수일|일일)[{_WEEKDAY}](?:[ ,·]*[{_WEEKDAY}]){{1,4}}(?=(?:은|는|엔|에?도?)(?![가-힣]))", _joined_weekdays),  # 금일은 오늘이다
    (r"周([一二三四五六])([二三四五六日天])(?![月号日点])", r"周\1周\2"),
    (r"([一二三四五六七八九十]{1,3})(?=[月号日])", _zh_number),
    # 줄여 쓴 말
    (r"몇\s+(?=[시층개곳군])", "몇"), (r"점메추", "점심 메뉴 추천"), (r"저메추", "저녁 메뉴 추천"),
    (r"즘심|졈심|점[씸싱신](?=$|[\s에은뭐메식])", "점심"), (r"저[녘넉녂]|져녁", "저녁"), (r"식딘|식담(?=표)", "식단"),
    (r"\b(?:im |i am )?new here\b", ""), (r"\br\b", "are"), (r"\bu\b", "you"), (r"\bur\b", "your"), (r"\bwa+t(s?)\b", r"what\1"), (r"\brn\b", "now"),
    (r"\bre?st[aeou]*r[aeou]*n*ts?\b", "restaurant"), (r"\bcaf\b|\bcaf+[aeiou]*t[aeiou]*r+[aeiou]*s?\b", "cafeteria"),
    (rf"({one_spelling('क्या(?: क्या)?')}) {one_spelling('खा सक(?:ते|ता|ती)(?: हैं?| हूं| हो)?')}(?!\S)", rf"\1 {one_spelling('खाएं')}"), (r"\b(kya(?: kya)?) kha sak[a-z]+(?: (?:hai|hain|hu|hun|hoon|ho|h))?\b", r"\1 khaye"),
    (rf"(?<!\S){one_spelling('(?:बता|दिखा|भेज)(?: दे)? सक(?:ते|ता|ती)(?: हैं?| हो)?')}(?!\S)", one_spelling("बताओ")), (r"\b(?:bata|dikha|bhej)(?: de)? sak[a-z]+(?: (?:hai|hain|ho|h))?\b", "batao"),
    (r"\bbje\b", "baje"), (r"\btk\b", "tak"), (r"\bkb\b", "kab"), (r"\bkl\b", "kal"), (r"\bnhi\b|\bnahin\b", "nahi"), (r"\bb(?:a)?t(?:a)?[ao]+\b", "batao"),
    (r"一下(?=[这本下上])", " "),  # 「看一下下周的菜单」은 다음 주(下周)이지 다다음 주(下下周)가 아니다
    (r"(?:[这本下]个?)?(?:周|星期|礼拜)几", "哪天"),
    (r"어젯밤|엊저녁", "어제 저녁"), (r"\blast night\b", "yesterday night"), (r"昨晚", "昨天晚上"), (r"今晚", "今天晚上"), (r"明晚", "明天晚上"), (r"今早", "今天早上"), (r"明早", "明天早上"), (r"([今明])儿个?", r"\1天"),
    (r"\b(?:tonight|tonite|2nite)s?\b", "today night"), (r"\b(?:tmr+w?|tmw|2mo?r+ow|tom+or+ow)s?\b", "tomorrow"),
    (rf"\b(?:todays?|daily) specials?\b|\b(?:specials?|meal|dish|menu) of the day\b|\bspecials? today\b|{one_spelling('आज का स्पेशल')}|\baaj ka special\b", "today menu"),
    (r"\b(?:tdy|2day|todays)\b", "today"),
))
# 글자·숫자와 힌디어, 날짜 안의 / - . 만 남긴다.
_PUNCTUATION = re.compile(r"[^\w\s/.\u0900-\u0963\u0966-\u097f-]|(?<!\d)[/.-]|[/.-](?!\d)")  # \u0964는 힌디어 마침표(।)다.


def plain(message: str) -> str:
    text = one_spelling(message).casefold()
    for pattern, full in _SPELLINGS:
        text = pattern.sub(full, text)
    return " ".join(_PUNCTUATION.sub(" ", text).split())


# ---------------------------------------------------------------------------
# 식당
# ---------------------------------------------------------------------------

# 말한 것이 식당의 이름인지(학식), 식당이 든 건물의 이름인지(푸름관), 건물을 두루 부르는 말인지(기숙사). 건물만 말한 글은 건물 이야기일 수 있다.
Name = Literal["cafeteria", "hall", "building"]

_HALL = "(?: ?(?:halls?|dorms?|dormitory|buildings?|no|dong|gwan|हॉल))*"
_DONG = rf"(?:동|관|호관|栋|号楼|dong|{one_spelling('डोंग')})"
_OREUM = _compile(
    rf"(?:(?P<before>[13]) ?{_DONG} )?(?:오름관?|攀升馆|\bor[eu]{{1,2}}m{_HALL}|(?<!\S){one_spelling('[ओऑ]र[ेिु]?[यउऊ]?[ुू]?म(?: हॉल)?')}(?!\S))"
    # 「오름관 1동」, 「오름관 1, 3동」, 「oreum 1 and 3」. 「오름관 3시까지」의 3은 동 번호가 아니다.
    rf"(?P<numbers>(?: ?(?:食堂)?(?:and|or|aur|와|과|이랑|랑|하고|和|跟|与|{one_spelling('और')})? ?[1-4](?!\d)(?: ?{_DONG})?"
    rf"(?! ?(?:[시월일点月号/.-]|[ap]m\b|baje|{one_spelling('बजे')})))*)"
)
# 「학식」은 「입학식」, 「수학식」의 뒷부분이기도 하다. 낱말의 앞에 올 때만 식당 이야기다.
_HAKSIK = "(?:(?<![가-힣])|(?<=우리)|(?<=교내)|(?<=학교)|(?<=금공)|(?<=금오)|(?<=점심)|(?<=저녁)|(?<=아침))학식"
_EN_CAFETERIA = "(?:cafet[ae]r[ie]+as?|cafetria|canteens?|restaurants?|dining (?:halls?|rooms?)|mess(?: hall)?)"
_HI_CAFETERIA = "(?:कैंटीन|कैन्टीन|केंटीन|कैंटिन|कैफेटेरिया|मेस|मैस|रेस्टोरेंट)"

# 위에서부터 차례로 찾는다. 식당 하나를 짚은 말이 먼저다. 여러 식당을 묶어 부르는 말(학생회관, 기숙사)은 그 안의 식당을 짚지 않았을 때만 쓴다.
PLACES: tuple[tuple[re.Pattern, tuple[str, ...], Name], ...] = (
    (_OREUM, ("dorm-oreum-1", "dorm-oreum-3"), "hall"),
    (words("푸[름룸]관?(?: [1-4]동)?", rf"p(?:u|oo)r(?:eu|ue|eo|oo|u)m{_HALL}", "蔚蓝馆", "प[ुूू]र[ेिु]?[यउऊ]?[ुू]?म(?: हॉल)?"), ("dorm-pureum",), "hall"),
    (words("정찬|정식(?!으로|적| (?:개강|개교|등록|오픈|발표|명칭|이름|절차|서류|수업|일정|신청|입학|학기))(?:당)?", "(?:korean )?set (?:meals?|menu)|jeongchan", "正餐(?=食堂|餐厅|店)|套餐(?=食堂|餐厅|店)|(?<=食堂的)套餐|定食", "सेट मील"),
     ("union-set-meal",), "cafeteria"),
    (words("일품(?: 요리)?", "(?:a ?)?la carte|ilpum|one dish", "[单一]品(?=食堂|餐厅|店)", "(?:आ|अ|ए) ?ला कार्ट|आला कार्ट"), ("union-a-la-carte",), "cafeteria"),
    (words("분식[당집점]?", "snack ?(?:bars?|corner|shop)|bunsik(?:dang)?", "小吃店|粉食[店堂]?|分(?:食堂|식당)", "स्नैक (?:बार|कॉर्नर|शॉप)"), ("union-snack-bar",), "cafeteria"),
    (words(f"학생 식당|{_HAKSIK}표?", rf"students? {_EN_CAFETERIA}|ha[gk]sik", "学生(?:食堂|餐厅|식당)|学[食餐](?!厅)", rf"(?:स्टूडेंट|छात्र) {_HI_CAFETERIA}|हकसिक"),
     UNION, "cafeteria"),
    (words("학생 회관|학관", "students? (?:union|cent(?:er|re)|hall|building)(?: building)?|(?:union|su) building", "学生会馆",
           "(?:स्टूडेंट|छात्र) (?:(?:यूनियन|सेंटर|केंद्र|संघ)(?: भवन| बिल्डिंग)?|भवन|बिल्डिंग)|su बिल्डिंग"), UNION, "building"),
    (words("긱 식당|긱[식밥]|기식"), DORM, "cafeteria"),
    (words("(?:기숙사|생활관|긱사)(?: [1-4]동)?|기숙(?= ?식당)", "dorms?|dormitor(?:y|ies)|residence halls?|hostel(?: [1-4])?|gisuksa",
           "(?:[男女]生|学生)?宿舍(?: ?[1-4](?:栋|号楼))?|寝室",
           "(?:लड़कों के |गर्ल्स |बॉयज )?(?:छात्रावास|हॉस्टल|डॉर्म|डॉरमेट्री|डॉर्मिटरी)(?: [1-4])?"), DORM, "building"),
)
# 동 번호만 말한 것. 푸름관에도 동 번호가 있어 이것만으로는 어느 식당인지 모른다. 앞에서 생활관 식당을 물었을 때만 오름관의 번호로 읽는다.
DONG = _compile(rf"(?<!\d)([1-4]) ?{_DONG}|(?:\b(?:building|hall)|(?<!\S){one_spelling('हॉल')}) ([1-4])\b")
BARE_NUMBER = re.compile(rf"^(?:and |{one_spelling('और')} )?([13])$")  # 「and 3?」
# 묻지 않은 것: 「푸름관 말고 오름관」, 「除了分食堂」, 「not oreum 1」. 날과 끼니에도 쓴다.
LEFT_OUT_AFTER = words(
    " (?:(?:식당|식단|메뉴|밥|추천) )*(?:만은|만|은|는|이|가|을|를)? (?:말고|빼고|빼면|빼 [줘주]|제외|아니|외에|외엔)", "(?:k[aei] |wala )?(?:nahi|chhod ?kar|ke alawa)", "(?:食堂)?(?:除外|以外|之外)",
    "(?:(?:कैंटीन|वाला|वाली|का|की|के) )*(?:नहीं|छोड़कर|अलावा)",
)
LEFT_OUT_BEFORE = _compile(r"(?:\b(?:not|except|excluding|besides|without|other than|instead of|rather than)(?: (?:for|the|at|in))*|除了|不去|不要|不想吃|不是) ?$")
# 나란히 말한 것 사이에 오는 말. 「일품이랑 분식 빼고」, 「except pureum and oreum 1」은 둘 다 뺀 것이다.
BETWEEN = _compile(rf"\s*(?:이랑|랑|하고|와|과|및|\band\b|\bor\b|\baur\b|[和跟与]|{one_spelling('और')})\s*")
# 앞에서 물은 식당이 아닌 나머지
OTHER_PLACES = words(
    "(?:다른|딴) (?:식당|데|곳|메뉴|거|건)|나머지|(?:거기|여기) (?=말고|빼고)", "(?:any |the |what |some )*others?(?: (?:one|place|cafeteria|canteen|menu)s?)?|(?:anywhere|what|anything) else",
    "(?:其[他它]的?|别的)(?:食堂|地方)?", "(?:दूसरी|दूसरे|बाकी)(?: कैंटीन)?|और कहीं|कहीं और|(?:aur|or) kahin?|kahin? aur",
)
WHOLE_DAY = words("하루 종일|(?:삼시 )?세끼", "all (?:the |three |3 )?meals|(?:three|3) meals|(?:the )?(?:whole|full) day", "三[餐顿]|早中晚|[一整全]天", "पूरे दिन|तीनों समय")  # 끼니를 가리지 않는다는 말
EVERYTHING = words("모든|전체|전부|모두|전(?= 식당)", "all(?! day)(?: of)?(?: (?:the|them|it))?|everything", "(?:所有|全部)的?", "सभी|सब|सारी|सारे")


# ---------------------------------------------------------------------------
# 날
# ---------------------------------------------------------------------------

_ReadDay = Callable[[re.Match], tuple[Day, ...] | None]
_WEEKS = {"last": -1, "this": 0, "next": 1, "later": 2}
_NUMBERS = {"a": 1, "two": 2, "three": 3, "两": 2, "二": 2, "三": 3, "几": 3, "이틀": 2, "사흘": 3, "दो": 2, "तीन": 3, "do": 2, "teen": 3}
THIS_WEEK, NEXT_WEEK = Day("week", week=0), Day("week", week=1)
SOME_TIME = Day("week", week=52)  # 「방학」, 「공휴일」: 이번 주와 다음 주 식단으로는 답할 수 없는 때


def _week_of(match: re.Match) -> int | None:
    found = match.groupdict()
    return next((week for name, week in _WEEKS.items() if found.get(name)), None)


def _weekday(names: Sequence[str]) -> _ReadDay:
    """names는 월요일부터 일요일까지. 이름이 둘 이상인 날은 빈칸으로 이어 적는다."""
    return lambda match: (Day("weekday", next(i for i, name in enumerate(names) if match["day"] in name.split()), _week_of(match)),)


def _last_weekday(match: re.Match) -> tuple[Day, ...]:
    """「지난 금요일」: 다음에 오는 금요일의 한 주 앞"""
    return (Day("weekday", _WEEKDAY.index(match["day"]), later=-7),)


def _weeks(kind: Literal["weekend", "week"]) -> _ReadDay:
    return lambda match: (Day(kind, week=_week_of(match)),)


def _date(months: Sequence[str] = ()) -> _ReadDay:
    """「12월 30일」, 「12/30」, 「30일」. months를 주면 달을 이름의 앞부분으로 읽는다. 「13월 40일」이면 None."""

    def read(match: re.Match) -> tuple[Day, ...] | None:
        name, number = match.groupdict().get("month"), int(match["date"])
        month = None if name is None else next(i for i, each in enumerate(months, 1) if name.startswith(each)) if months else int(name)
        return (Day("date", number, month=month),) if 1 <= number <= 31 and (month is None or 1 <= month <= 12) else None

    return read


def _count(match: re.Match) -> int:
    """「3일」, 「两天」의 날수. 「这几天」의 「几」는 사흘로 읽는다."""
    return _NUMBERS.get(match["days"]) or int(match["days"])


def _coming_days(match: re.Match) -> tuple[Day, ...]:
    """「앞으로 3일」, 「next 3 days」: 오늘부터 그만큼"""
    return Day("offset", 0), Day("offset", _count(match) - 1, until=True)


def _days_later(match: re.Match) -> tuple[Day, ...]:
    """「이틀 뒤」, 「in 2 days」"""
    return (Day("offset", _count(match)),)


def _days_ago(match: re.Match) -> tuple[Day, ...]:
    return (Day("offset", -_count(match)),)


def _always(*days: Day) -> _ReadDay:
    return lambda match: days


def _names(names: Sequence[str]) -> str:
    return "|".join(sorted(" ".join(names).split(), key=len, reverse=True))


def _hindi(pattern: str) -> re.Pattern:
    """힌디어 낱말과 로마자로 쓴 힌디어."""
    return re.compile(rf"(?<!\S)(?:{one_spelling(pattern)})(?!\S)")


_EN_DAYS = (
    "monday mondays mon", "tuesday tuesdays tues tue", "wednesday wednesdays wednsday wensday weds wed", "thursday thursdays thurs thur thu",
    "friday fridays fri", "saturday saturdays satuday sat", "sunday sundays sun",
)
_EN_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_EN_MONTH = r"(?P<month>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_HI_DAYS = tuple(one_spelling(each) for each in (
    "सोमवार मंडे मन्डे somwar somvar", "मंगलवार मंगल ट्यूज़डे ट्यूसडे mangalwar mangalvar", "बुधवार बुध वेडनेसडे budhwar budhvar",
    "गुरुवार गुरूवार वीरवार बृहस्पतिवार थर्सडे guruwar guruvar", "शुक्रवार शुक्र फ्राइडे फ्राईडे shukrawar shukravar",
    "शनिवार शनि सैटरडे सैटर्डे shaniwar shanivar", "रविवार रवि इतवार संडे सन्डे raviwar ravivar itwar itvaar",
))
_HI_MONTHS = one_spelling("जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सित अक्टूबर नव दिस").split()
_HI_MONTH = rf"(?P<month>(?:{'|'.join(_HI_MONTHS)})\S*)"
# 「보내주세요」의 내주, 「상담 주세요」의 담 주, 「전주비빔밥」의 전주는 주가 아니다.
_KO_WEEK = (
    "(?P<later>다다음 주|다담 주)|(?P<next>다음 주|(?<![가-힣])(?:담 주|차주|내주(?![세시실신고면는])))|"
    "(?P<last>지난 주|저번 주|(?<![가-힣])전주(?! (?:식|비빔|콩나물|시(?:내|에)|역|한옥)))|(?P<this>이번 주|요번 주|(?<![가-힣])금주)"
)
_ZH_WEEK = "(?:(?P<later>下下个?)|(?P<next>下个?)|(?P<last>上个?)|(?P<this>[这本]个?))"
_HI_WEEK = "(?:(?P<this>इस|is|iss)|(?P<next>अगले|अगला|agle|agla)|(?P<last>पिछले|पिछला|pichle)|पूरे|pure|poore) "

# 위에서부터 차례로 찾아 떼어 낸다. 긴 말이 먼저다.
DAYS: tuple[tuple[re.Pattern, _ReadDay], ...] = (
    # 날이 아니라 날수를 말한 것(「시험 2일 남았는데」, 「3일째 라면만」)
    (words(
        r"(?<!앞으로)(?<!앞으로\s)(?<!향후)(?<!향후\s)(?:\d{1,3} 일|하루|이틀|사흘|나흘|며칠|(?:일|\d) 주일?) (?:전(?=인|이[라었]|부터)|남[았아은는기]|째|연속|동안|내내|걸[리려렸]|됐|된|되[었어]|지[났나]|밖에|만에|(?:을|를)? (?:굶|냈))",
        r"(?:a|one|two|three|four|five|\d+) (?:more )?(?:days?|weeks?) (?:left|to go|remaining|until|till|away|straight|in a row)",
        r"(?:还有?|剩下?|还剩)[一两二三四五六七八九十\d]+(?:天|周|个?星期|个?礼拜)|连[着续][一两二三四五六七八九十\d]+(?:天|周)",
        r"(?:\d+|ek|do|teen|char) (?:din|haft[ea]) (?:ba+k+i|bach[eai]|se)|(?:\d+|एक|दो|तीन|चार) (?:दिन|हफ्ते|हफ्ता) (?:बाकी|बचे|बचा|से)",
    ), _always()),
    (words(
        "(?:중간|기말)? (?:고사|시험) (?:기간|주간)|(?:겨울|여름)? 방학 (?:기간|중|때|동안)?|계절 학기|학기 중|공휴일|연휴|명절|설날|추석",
        "(?:winter|summer|spring|semester) (?:break|vacation|holidays?)|(?:exam|final|midterm)s?(?: exams?)? (?:period|week|days)|vacations?|(?:public |national |lunar |long )?holidays?",
        "考试周|考试期间|放?[寒暑]假(?:期间)?|放假(?:期间)?|节假日|假期|春节|中秋节?|除夕|过年|平时",
        "(?:सर्दी की |सर्दियों की |विंटर |गर्मी की |गर्मियों की )?(?:छुट्टियों|छुट्टी|वेकेशन|ब्रेक)(?: के दौरान)?|परीक्षा के (?:दिनों|दौरान|समय)",
    ), _always(SOME_TIME)),
    # 요일. 「이번 금요일」은 오늘부터 세어 처음 오는 금요일이고 「다음 금요일」은 다음 주 금요일이다.
    (words(f"(?:지난|저번) (?P<day>[{_WEEKDAY}])(?:요일|욜)"), _last_weekday),
    (words(f"(?P<next>다음|(?<![가-힣])담) (?P<day>[{_WEEKDAY}])(?:요일|욜)"), _weekday(tuple(_WEEKDAY))),
    (words(f"(?:{_KO_WEEK}|이번|요번|오는|돌아오는)?(?: 의)? (?P<day>[{_WEEKDAY}])(?:요일|욜)"), _weekday(tuple(_WEEKDAY))),
    (words(en=rf"(?:(?:(?P<next>next|agle|agla)|(?P<last>last|pichle)|this(?: coming)?|coming|every) )?(?P<day>{_names(_EN_DAYS)})"), _weekday(_EN_DAYS)),
    (re.compile(rf"{_ZH_WEEK}?(?:周|星期|礼拜)(?P<day>[一二三四五六日天1-6])"), _weekday(("一 1", "二 2", "三 3", "四 4", "五 5", "六 6", "日 天"))),
    (_hindi(f"(?:{_HI_WEEK.replace('(?P<this>', '(?:')})?(?P<day>{_names(_HI_DAYS)})"), _weekday(_HI_DAYS)),
    # 주말과 한 주
    (words("(?:(?P<next>다음|(?<![가-힣])담)|(?P<last>지난|저번)) 주말"), _weeks("weekend")),
    (words(f"(?:{_KO_WEEK}|이번)? 주말"), _weeks("weekend")),
    (words(en="(?:(?P<next>next)|(?P<last>last)|this|the)? ?weekends?"), _weeks("weekend")),
    (re.compile(f"{_ZH_WEEK}?周末"), _weeks("weekend")),
    (_hindi(f"(?:{_HI_WEEK})?(?:सप्ताहांत|वीकेंड|weekend)"), _weeks("weekend")),
    (words("(?:2|두) 주 (?:치|간|동안)", "(?:the )?(?:next |coming )?(?:two|2) weeks", "(?:未来|接下来|这)?[两2]周", "(?:अगले )?दो हफ्ते"), _always(THIS_WEEK, NEXT_WEEK)),
    (words(_KO_WEEK), _weeks("week")),
    (words(en="(?P<later>week after next)|(?P<next>next) weeks?|(?P<last>last) weeks?"), _weeks("week")),
    (re.compile(f"{_ZH_WEEK}(?:周|星期|礼拜)"), _weeks("week")),
    (_hindi(f"(?:{_HI_WEEK})?(?:हफ्ते|हफ्ता|सप्ताह|वीक|haft[ea])(?: भर)?|(?:is|pure) week"), _weeks("week")),
    (words("일주일(?: 치)?|한 주|주간|평일|요일 별|날짜 별|매일", "(?:(?:the )?(?:rest of |whole |entire |full |all )?(?:the |this )?)week(?:ly|s)?|week ?days?|all days|every ?days?",
           "[一整全每]周|工作日|每天", "हर दिन|रोज़|roz"), _always(Day("week"))),
    # 오늘을 기준으로 센 날
    (words("(?:앞으로|향후) (?P<days>[1-9])일(?: (?:간|동안|치))?"), _coming_days),
    (words(en="(?:next|coming) (?P<days>[1-9]|two|three) days"), _coming_days),
    (re.compile("(?:未来|接下来|这)(?P<days>[2-7两二三几])天"), _coming_days),
    (_hindi("(?:अगले|agle) (?P<days>[1-9]|दो|तीन|do|teen) (?:दिन|din)"), _coming_days),
    (words("(?P<days>[1-9](?= ?일)|이틀|사흘)(?: 일)? (?:뒤|후)"), _days_later),
    (words(en="(?:in|after) (?P<days>[1-9]|two|three|a) days?"), _days_later),
    (words(en="(?P<days>[1-9]|two|three|a) days? (?:from (?:now|today)|later)"), _days_later),
    (_hindi("(?P<days>[1-9]|दो|तीन|do|teen) (?:दिन|din) (?:(?:के|ke) )?(?:बाद|baa?d)"), _days_later),
    (re.compile("(?P<days>[1-7两二三])天(?:以?后|之后)"), _days_later),
    (words("(?P<days>[1-9](?= ?일)|이틀|사흘)(?: 일)? 전(?=에|의|엔|[^가-힣]|$)"), _days_ago),
    (words(en="(?P<days>[1-9]|two|three|a) days? ago"), _days_ago),
    (_hindi("(?P<days>[1-9]|दो|तीन|do|teen) (?:दिन|din) (?:पहले|pehle)"), _days_ago),
    (re.compile("(?P<days>[1-7两二三])天(?:以?前|之前)"), _days_ago),
    (words("글피", zh="大后天"), _always(Day("offset", 3))),
    (words("(?:내일|낼) 모레|모레", "(?:the )?day after tomorrow|parson?", "后天", "परसों"), _always(Day("offset", 2))),
    (words("(?:그 )?다음 날", "(?:the )?(?:day after(?: that)?|next day|following day)", "第二天|隔天|次日", "(?:उसके )?अगले दिन|(?:उसके )?अगला दिन"), _always(Day("next"))),
    (_hindi("(?:uske )?agl[ae] din"), _always(Day("next"))),
    (words("엊그제|그저께|그제", "(?:the )?day before yesterday", "前天"), _always(Day("offset", -2))),
    # 힌디어 कल은 내일이기도 하고 어제이기도 하다. 「था(이었다)」나 「खाया(먹었다)」가 함께 있을 때만 어제로 읽는다.
    (words("어제|어저께", "yesterdays?|beete kal|kal(?=.* (?:tha|thi|khaya))", "昨[天日]", r"बीते कल|कल(?=.* (?:था|थी|थे|खाया)(?!\S))"), _always(Day("offset", -1))),
    (words("내일|(?<![가-힣])낼|명일|익일", "tomorrow|kal", "明[天日]", "कल"), _always(Day("offset", 1))),
    (words("오늘|금일", "today|aa?j", "今[天日]|当天", "आज"), _always(Day("offset", 0))),
    # 날짜가 정해진 날
    (words("크리스마스 이브", "(?:christmas|xmas) eve", "平安夜|圣诞前夜"), _always(Day("date", 24, month=12))),
    (words("크리스마스|성탄절", "christmas(?: day)?|xmas", "圣诞节?", "क्रिसमस"), _always(Day("date", 25, month=12))),
    (words("연말(?: 연시)?", "new years? eve|end of (?:the )?year|year end", "跨年(?:夜|那天|当天)?|年[末底]", "साल के (?:अंत|आखिर)"), _always(Day("date", 31, month=12))),
    (words("신정|새해 첫 날", "new years?(?: day)?", "元旦", "(?:नए साल|नया साल|न्यू ईयर)(?: के दिन| डे)?"), _always(Day("date", 1, month=1))),
    (words("삼일절"), _always(Day("date", 1, month=3))),
    (words("어린이날"), _always(Day("date", 5, month=5))),
    (words("현충일"), _always(Day("date", 6, month=6))),
    (words("광복절"), _always(Day("date", 15, month=8))),
    (words("개천절"), _always(Day("date", 3, month=10))),
    (words("한글날"), _always(Day("date", 9, month=10))),
    # 날짜
    (words(r"(?P<month>\d{1,2})월 (?P<date>\d{1,2})일?"), _date()),
    (re.compile(r"(?P<month>\d{1,2})月 ?(?P<date>\d{1,2})[日号]?"), _date()),
    (re.compile(r"(?<![\d/.-])(?P<month>\d{1,2})/(?P<date>\d{1,2})(?![\d/.-]|교시|학기|학년|인분|명(?![절일])| people)"), _date()),
    (re.compile(r"(?<![\d/.-])(?P<month>\d{1,2})[.-](?P<date>\d{1,2})(?![\d/.-]| ?(?:교시|층|호|학년|학기|차시|명(?![절일])|인분|개(?![교강학])|곳|군데|가지|분(?!식)|시간|번|节|楼|层|个|人|次|people|classes|periods?|hours?))"), _date()),
    (words(en=rf"{_EN_MONTH} (?P<date>\d{{1,2}})(?:st|nd|rd|th)?"), _date(_EN_MONTHS)),
    (words(en=rf"(?P<date>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?{_EN_MONTH}"), _date(_EN_MONTHS)),
    (words(en=r"(?:the )?(?P<date>\d{1,2})(?:st|nd|rd|th)(?! floor)"), _date()),
    (_hindi(rf"(?P<date>\d{{1,2}}) {_HI_MONTH}"), _date(_HI_MONTHS)),
    (_hindi(rf"{_HI_MONTH} (?P<date>\d{{1,2}})"), _date(_HI_MONTHS)),
    (_hindi(r"(?P<date>\d{1,2})(?: (?:तारीख|ta+r[ie]+kh)|(?= (?:को|ko)(?!\S)))"), _date()),
    (re.compile(r"(?<!\d)(?P<date>\d{1,2})(?:일(?![주치간])|[日号](?!楼))"), _date()),
)
# 앞에 말한 날부터 그날까지
UNTIL_AFTER = words(" 까지", "tak", "为止", "तक")
# 떼어 낸 날(|)을 남긴 글에 견준다. 날 바로 뒤의 to만 「까지」다. 「moved to friday」의 to는 아니고, 글 맨 앞의 to는 힌디어 「그럼」이다(「to kal?」).
UNTIL_BEFORE = _compile(r"(?:\b(?:until|till|til|through|thru)|(?<=\| )to|[到至]) ?$")
# 그날부터 뒤에 말하는 날까지
FROM_AFTER = words(" 부터", "se", "[起到至]", "से")
FROM_BEFORE = _compile(r"(?:\b(?:from|between)|从) ?$")


# ---------------------------------------------------------------------------
# 끼니: (끼니의 이름, 하루의 때를 가리키는 말, 끼니)
# ---------------------------------------------------------------------------

# 「저녁 뭐야?」의 저녁은 끼니이고 「저녁에 뭐 있어?」, 「저녁 7시」의 저녁은 때다. 때를 말한 글은 음식이나 식당 이야기가 함께 있어야 식단 질문이다.
_AS_MEAL = r"(?: (?:밥|식사))?(?!\s*(?:에|\d|늦게|일찍|마다))"
MEALS: tuple[tuple[re.Pattern, re.Pattern, MealTime], ...] = (
    (words(f"조식|아침{_AS_MEAL}", "break ?fa?sts?|naa?sht[ae]", "早[餐饭膳]", "नाश्ता|नाश्ते|ब्रेकफास्ट"), words("아침", "mornings?|subah", "早[上晨]|清晨", "सुबह"), "breakfast"),
    (words("점심(?: (?:밥|식사))?|중식|런치", "lunch(?:es)?|lucnh|brunch", "午[餐饭膳]|中饭", "लंच"), words("한낮|정오", "noon|midday|dopahar", "中午|午间|午休", "दोपहर"), "lunch"),
    (words(f"석식|저녁{_AS_MEAL}|디너", "dinn?ers?|supper", "晚[餐饭膳]", "डिनर"), words("저녁", "evenings?|nights?|raat|shaa?m", "晚上|傍晚", "रात|शाम"), "dinner"),
)


# ---------------------------------------------------------------------------
# 무엇을 묻는지 알려 주는 말
# ---------------------------------------------------------------------------

Sign = Literal[
    "cafeteria", "restaurant", "campus", "menu_table", "menu", "served", "which_day", "clock", "open", "when", "where", "dish", "food", "serve", "eat", "what", "taste", "now", "hungry",
]
# 위에서부터 차례로 찾아 떼어 낸다. 그래서 「몇 층」은 where가, 「무슨 요일」은 which_day가 되고 what에는 남지 않는다.
SIGNS: dict[Sign, re.Pattern] = {
    # 이 말이 있으면 학교 식당 이야기다. 인도에서는 학생 식당을 mess라고 부른다. 「한식당」은 학교 밖의 식당이다.
    "cafeteria": words(
        "(?<![한양일중])식당|급식(?![표비])|배식|밥집|카페테리아", "cafet[ae]r[ie]+as?|cafetria|canteens?|sikdang|dining (?:halls?|rooms?)|food courts?|mess(?: hall)?", "食堂|饭堂",
        "कैंटीन|कैन्टीन|केंटीन|कैंटिन|कैफेटेरिया|मेस|मैस|भोजनालय",
    ),
    # 학교 밖 식당을 부르는 말이기도 하다. 학교나 「메뉴」 이야기가 함께 있을 때만 학교 식당으로 본다.
    "restaurant": words(en="restaurants?", zh="餐厅", hi="रेस्टोरेंट|रेस्टोरंट|रेस्तरां"),
    "campus": words("학교|교내|구내|(?:메인 )?캠퍼스|금오공(?:과 ?)?대|금공", "campus|school|university|uni|college|kumoh|kit", "学校|校内|校园|校区|金乌工大|金乌", "कैंपस|स्कूल|यूनिवर्सिटी|विश्वविद्यालय|कॉलेज|कुमोह"),
    "menu_table": words("식단표?|급식표|차림표", zh="伙食表"),
    "menu": words("메뉴판?|매뉴|라인업", "menus?|menue|(?:food|meal) (?:list|schedule)|khane ki list", "菜单|菜谱|食谱|餐单", "मेन्यू|मेनू|मीनू|मेन्यु|खाने की लिस्ट"),
    # 음식을 묻는 말. 시간이나 위치를 함께 물었어도 이 말이 있으면 식단으로 답한다.
    "served": words(
        "(?:뭐|뭘|머|모|뭔|뭐가|무슨 ?(?:메뉴|밥|음식|반찬|요리|국)) ?(?:나[오와옴온왔올]|먹|줘|줌|준|주(?![의변차제])|팔|파(?![일악]))|맛있는|먹을 (?:거리|만한 (?:거|것|게|메뉴)?|[거것게])",
        r"whats? (?:is |are |will be |was )?(?:for|cooking|cooked|served|being)|what (?:food|(?:do|does|did|will|are|is) .{0,40}?\b(?:serv\w+|sell|cook(?:ing|ed)?)|(?:can|should|to|do) (?:i |we )?(?:eat|get|have|order)|(?:do|does|did|will) [^|]{0,12}\|[| ]*(?:\w+ ){0,2}(?:have|offer))|"
        r"kya (?:(?:bana?|bna|mileg\w+|pak\w+) ?(?:raha|hai|he|h)?|khau|khaye|khana)",
        r"(?:吃|供应|提供|卖|有|做)(?:点|些|了)?(?:什么|啥|哪些)(?!时候|时间|地方|\|)|(?:什么|啥)好?[菜饭吃]", r"क्या(?: क्या)? (?:बना|बनेगा|मिलेग\S*|मिल रह\S*|पका|परोस\S*|सर्व|खा\S*|खिला\S*)|खाने (?:में|को) क्या",
    ),
    "which_day": words("무슨 (?:요일|날)|어느 (?:요일|날)|며칠", "(?:which|what) days?|kis din|kaunse din|kab kab", "哪一?天|几号(?!楼)", "किस दिन|किस किस दिन|कौन से दिन|कब कब"),
    "clock": words(
        r"(?<!\d)\d{1,2}시(?!간)(?: ?(?:반|\d{1,2}분))?", r"\d{1,2}(?: ?[ap]m| oclock| baje)", r"(?:[0-9]{1,2}|[一二三四五六七八九十两]{1,3})点半?", r"\d{1,2} बजे",
    ),
    # 식당이 여닫는지
    "open": words(
        "문 (?:여|열|닫[히혔]?|연)|오픈(?! ?(?:채팅|소스|랩|북|강의))|여[나는냐니]|열[어었려리]|닫[히혔]?|쉬[어는나]|쉴|휴무일?|휴업|(?<!공)휴일|운영|영업|브레이크 타임",
        r"open(?:s|ed|ing|ings)?|clos(?:e|es|ed|ing)|stop(?:s|ped)?|run(?:s|ning)?|operat(?:e|es|ing|ion)|business|working(?= (?:hours|days))|khul\w*(?: r[ae]h\w+)?|chalu(?: r[ae]h\w+)?|band",
        "开不开|开没开|还开|开门|开放|开[着吗到了没]|开(?=$|[呀啊 ])|关门|关[着了吗没]|关(?=$|[呀啊 ])|营业|休息|下班",
        r"खुल\S*(?: रह\S+)?|बंद(?: रह\S+)?|चालू(?: रह\S+)?|ओपन(?:िंग)?|क्लोज़|चल(?:ती|ता|ते|ेगी|ेगा)",
    ),
    "when": words(
        "몇시|언제|시간(?!표)|시작|끝났|끝(?!나고|나면|내고)|마감|라스트 오더|마지막 주문", r"time ?table|(?:what |service |serving )*(?:hours?|times?|timings?)|when|start(?:s|ing)?|ends?|how (?:late|long)|last order|over|kab|(?:kitne )?baje",
        "几点|(?:什么)?时间|什么时候|啥时候|何时|结束|开始|最晚|来得及|赶得上", r"कब|कितने बजे|समय|टाइम(?:िंग)?(?: टेबल)?|घंटे|बजे|शुरू|खत्म",
    ),
    "where": words(
        r"어디(?:로 (?:들어)?가| ?붙어 ?있\S*)?|어딘(?:지|가요|데)?|어딨(?:어|나|는지|음)?|ㅇㄷ|위치|주소|지도(?! ?교수)|몇층|층수|몇(?:개|군데|곳)|가는 [길법]|찾아가(?:는 [길법])?|(?:어떻게|어케) 가|가려면|(?:어느|무슨) (?:건물|층)|종류|(?:먹을|먹는) (?:수 있는 )?(?:데|곳|식당)|가까운",
        r"where(?:s|re)?(?! to (?:have|get|grab|go))|locat(?:ed|ion|ions)|address|map|floor|how (?:do|can|to)(?: i| we)? (?:get|go|find|reach)(?= (?:to )?(?:the|there|any|\|))|(?:which|what|kis|kaun ?si|same|ek hi) (?:building|floor)|"
        r"how (?:many|far)|(?:any|some)where(?= to eat| \||$)|places?(?= to eat)|list of|(?:nearest|closest)|sabse (?:paas|nazdeek)|kahan?(?! ja)|kidhar|ra+sta|kaise ja\w+|kha(?= h(?:ai)?$)|kitni(?= \|)",
        r"(?:(?<!现)在)?哪(?:里|儿|些?地方)|(?<!现)在哪|位置|地址|几楼|几层|哪层|几号楼|几栋|哪栋|哪个楼|什么地方|什么位置|同一?个?地方|最近的(?=\|)|怎么[去走]|几个食堂",
        r"कहां?(?! जाना)|किधर|सबसे (?:पास|नज़दीक)|लोकेशन|फ्लोर|मंज़िल|(?:किस|कौन सी|एक ही) बिल्डिंग|रास्ता|कैसे (?:जाऊं|जाएं|जाए|जाना|पहुंच\S*)|जाऊं|(?<=का )पता(?! (?:है|नहीं|चल))|लिस्ट|कितनी(?= \|)",
    ),
    "dish": words(
        "국물|[가-힣]{0,3}(?:찌개|볶이|볶음밥|비빔밥|덮밥|국밥|김밥|초밥|전골|튀김|[까가]스|카츠|커틀[릿렛]|스테이크|불고기|국수|냉면|짬뽕|우동|파스타|스파게티|샐러드|샌드위치|버거|탕수육|제육|"
        "짜장면?|자장면|카레|(?<!그)만두|볶음|(?<![친대])구이|조림|(?:돼지|소|닭|오리)고기)|(?:마라|갈비|설렁|곰|감자|삼계|매운|해물|닭볶음|알|추어|대구|동태)탕|"
        "(?:미역|된장|콩나물|북어|김치|떡|무|뭇|시래기|해장)국|(?<![가-힣|])(?:신|컵|떡|치즈|김치|해물)?라면|육개장|갈비|수육|보쌈|족발|삼겹살|돈육|고기|치킨|닭강정|닭|생선|고등어|갈치|"
        "오징어|낙지|새우|계란|달걀|두부|김치|잡채|순대|피자|토스트|소시지|햄|빵|과일|칼국수|쫄면|수제비|오므라이스|리조또|(?<![가-힣|])면(?=[ 이은]|$)|매[운콤]|채식|비건|채소|야채|나물|한식(?!당)",
        "(?:pork|meat|beef|egg|gluten|dairy) free|(?:(?:fried|grilled|roast(?:ed)?|spicy|cold|korean|chinese|japanese|western|indian|asian|halal|vegan|veg|non ?veg) )*(?:chicken|pork|beef|"
        "fish|suar|m[ei]+tha|t[ei]+kha|shrimps?|seafood|squid|eggs?|tofu|kimchi|jjigae|curry|rice|noodles?|ramen|ramyeon|soups?|stew|salads?|pizza|(?:ham)?burgers?|sandwich(?:es)?|pasta|spaghetti|bulgogi|bibimbap|"
        "(?:[dt]on)?katsu|cutlet|tteokbokki|[gk]imbap|jjajangmyeon|udon|dumplings?|mandu|bacon|ham|sausages?|steak|galbi|fruits?|meats?|vegetables?|veggies|desserts?|paneer|dal|roti|biryani)|"
        "meatless|vegetarian|vegan|halal|veg|non ?veg|spicy|(?:korean|chinese|japanese|western|indian|asian) (?:food|dish(?:es)?|meals?)",
        "参鸡汤|粥|面包|泡面|吃素|素食|[鸡猪牛羊]?肉|炸?鸡(?!蛋)|鸡蛋|鱼|虾|豆腐|泡菜|咖喱|炸酱面|冷面|拉面|面条?|米饭|炒饭|拌饭|盖饭|紫菜包饭|寿司|汤|沙拉|披萨|汉堡|三明治|炸?猪排|排骨|炒?年糕|水果|蔬菜|[素荤]菜?|甜点|主菜|不?辣|清淡|"
        "中餐|韩餐|西餐|中国菜|清真|套餐",
        "(?:फ्राइड |ग्रिल्ड )?(?:चिकन|पोर्क|सूअर(?: का मांस)?|बीफ|मछली|फिश|अंडा|अंडे|टोफू|किमची|करी|चावल|राइस|नूडल्स|रामेन|रेमन|सूप|सलाद|पिज़्ज़ा|बर्गर|सैंडविच|पास्ता|मीट|मांस|सब्ज़ी|दाल|रोटी|फल|मीठा|तीखा|मसालेदार|पनीर)|"
        "वेज|वेजिटेरियन|नॉन ?वेज|शाकाहारी|मांसाहारी|हलाल|बिबिमबाप|बुलगोगी|टोंकात्सु",
    ),
    "food": words(
        "밥|식사|음식|반찬|메인(?! (?:건물|정문|화면|페이지|도서관|게이트|사이트|홀|무대|행사))|특식|디저트|후식|(?<![가-힣])국(?=[이은]?(?![가-힣]))|(?:삼시 )?세끼", "foods?|meals?|dish(?:es)?|khaa?n[ae]", "开饭|三餐|早中晚|[饭餐]|菜[品式色]?|能?吃的|主食|伙食",
        "खाना|खाने|भोजन|व्यंजन|डिश",
    ),
    # 음식을 내놓는다는 말. 다른 것을 주고받는 말이기도 하다(「뭐 나와?」, 「क्या मिलता है?」).
    "serve": words(
        "나(?:오(?!래서)|[와옴온왔올])|파[나는냐니]|팔|주[는나냐]", r"serv(?:e|es|ed|ing)|sells?|sold|cooking|mil(?:ega|egi|ta|ti)|mil (?:raha|sakt[aei])|ban(?:a|ega)|bna", "供应|提供|卖",
        r"मिल(?:ेगा|ेगी|ेंगे|ता|ती|ते|ा)|मिल (?:रह|सक)\S+|बना|बनेगा|बन रहा|(?:बनने|मिलने) वाल\S+|पका|परोस\S+|खिला\S+|सर्व",
    ),
    "eat": words("먹(?!었|은|고(?! ?싶)|다|으면)", "eat(?:ing)?|kha(?:u|un|ye|en)", "吃", "खाऊं|खाएं"),
    # 힌디어 문장 끝의 「है क्या」는 물음표와 같다. 무엇을 묻는 말이 아니다.
    "what": words(
        "뭐|뭘|뭔데?|머(?!리)|모야|무엇|무슨|어떤|먼지", r"wh?ats?(?! about)|which|anything|something|(?<!hai )(?<!h )kya", "什么(?!时候|时间|地方|位置)|啥(?!时候)|哪[些个种]", "(?<!है )(?<!हैं )क्या(?: क्या)?|कौन ?(?:सा|सी|से)|कुछ",
    ),
    # 맛이나 평판을 묻는 말. 날이나 끼니를 짚지 않았으면 식단이 아니라 의견을 물은 것이다.
    "taste": words(
        "맛있|맛나|맛 없|어때|어떤가|괜찮|나[아은을]|낫|좋[은아]", "good|best|better|nice|tasty|delicious|worth|how (?:is|are)|hows|accha|acha|kais[ai]", "好吃|怎么样|好不好|好|不错",
        "अच्छा|अच्छी|अच्छे|कैसा|कैसी",
    ),
    "now": words("지금|현재|아직", "now|currently|still|abhi", "现在|这会儿|目前|这个点", "अभी|इस (?:वक्त|समय)"),
    "hungry": words("배고[파프픈픔](?: ?죽[겠을][어다네음]?)?", "hungry|starving|bh(?:oo|u)kh?", "肚子饿|饿(?:死了?|坏了)?", "भूख"),
}
# 식당을 물은 뒤의 「뭐 있어?」, 「what do they have?」는 음식을 묻는 말이다.
THERE_IS = words("있", "have|has|got|there")
# 끼니를 때로 쓴 말. 「저녁까지 가능해?」, 「점심에도 해?」는 밥이 아니라 하루의 어느 때를 말한다.
MEAL_AS_TIME = words(
    "(?:아침|점심|저녁|조식|중식|석식) (?:때|(?:시간|먹기|먹고|먹은)? (?:에|엔|까지|부터|전|후|이후|이전|쯤|즈음|지나))", "(?:at|by|before|after|until|till|til|during|around|over|than) (?:breakfast|lunch|dinner|supper)|(?:lunch|dinner|breakfast) (?:ke|se|tak|me|mein)",
    "[早午晚中][餐饭](?:时|前|后|之|的时候)|(?:到|在)[早午晚中][餐饭]", "(?:नाश्ते|लंच|डिनर) (?:तक|से|के|में)",
)
# 건물 이름과 함께 있으면 끼니가 아니라 때로 읽는 말. 「기숙사 저녁 몇 시에 닫아?」는 통금을, 「close for lunch」는 점심시간에 비우는지를 물었다.
MEAL_OR_TIME = words("저녁(?! (?:밥|식사)).* 닫|아침(?! (?:밥|식사)).* (?:열|여)", r"clos\w* for")
MEAL_TOO = _compile("(?:아침|점심|저녁)도 ?[^|]")  # 「점심도 해?」는 앞에서 말한 일에 따라 밥이기도 하고 때이기도 하다.
CARRIED_ON = words("(?:은|는|엔|도) 요?$", "^(?:and|or|then)", "呢|那", "और|aur")  # 앞에서 말한 일을 이어 묻는 말. 「내일 점심」은 아니다.
MEAL_AS_FOOD = words("(?:아침|점심|저녁) (?:밥|식사)|조식|중식|석식", r"(?:is|are) (?:the )?(?:breakfast|lunch|dinner)(?! (?:ok|okay|fine|possible|good)\b)")
# 때를 정해서 하는 일. 「상담 예약하고 싶어」 다음의 「내일 점심은 돼?」는 상담할 때를 물은 것이다.
BOOKED = words("예약|상담|면담|방문", r"book(?:ing)?|reserv\w*|appointment|visit", "预[约订定]", r"बुक\S*|अपॉइंटमेंट|book|appointment")
# 음식과 함께 시간도 물었는지. 「돈까스 언제 나와?」의 언제는 날을 묻는 말이라 여기 없다.
HOURS = words("몇시|까지|시간", "what time|hours?|timings?|until when|how late|kitne baje|kab tak", "几点|时间", "कितने बजे|टाइम(?:िंग)?|समय|कब तक")
# 음식은 짧게 말하고 시간을 잇달아 물은 글(「저녁 뭐고 몇 시까지 해?」)
FOOD_AND_HOURS = words(
    "(?:뭐고|뭔지|뭐 있고) .{0,10}(?:몇시|언제|시간)", "what (?!time).{0,30} and .{0,20}(?:what time|until|till|when|how late|hours)|(?:what time|when|how late) .{0,30}and what(?! time)",
    "(?:什么|啥)(?!时候|时间|地方).{0,10}(?:几点|什么时候)", "क्या .{0,30}(?:और|aur) .{0,20}(?:बजे|टाइम|समय|कब).*|(?:बताओ|बताइए) और (?:टाइम|समय).*",
)
# 「분식당 지금 하나요?」, 「일요일에도 학식 해?」: 여는지를 묻는 말. 「뭐 해?」는 아니다.
RUNS = re.compile("(?<![가-힣])(?:하나요?|하냐|하니|하는지요?|해요?|합니까|한가요?|함)$")
# 「푸름관 이번 주 거 보여줘」: 식당 이름과 날만 말하고 보여 달라고 한 글
SHOW = words("보여|알려|안내|보내", r"show|tell|give|dikha\w*|batao", "给我|发|看", r"दिखा\S*|बता\S*")
# 「지금 먹을 수 있는 데 있어?」는 식당 이름이 없어도 식당을 찾는 말이다.
PLACE_TO_EAT = words("(?:먹을|먹는) (?:수 있는 )?(?:데|곳|식당)", "(?:any|some)where to eat|places? to eat|(?:any|some) ?(?:place|where) (?:open |serving |to go )?for (?:breakfast|lunch|dinner)", "(?:可以|能)?吃(?:饭|东西)?的地方", "खाने की जगह|khane ki jagah")
# 알려 달라고 부탁하는 말
REQUEST = words("보여|알려|안내|보내|추천|부탁|가르쳐|말해", r"show|tell|give|recommend\w*|suggest\w*|please|pls|plz|dikha\w*|batao", "给我|帮我|发|看|推荐|告诉", r"दिखा\S*|बता\S*")
# 식단이나 식당 이야기를 하고 있다고 볼 수 있는 말
ANCHORS: frozenset[Sign] = frozenset({"cafeteria", "menu_table", "menu", "served", "dish", "food"})
# 학교 밖에서도 찾는 것. 「चावल कहां मिलेगा?」는 식단을 묻는 말이 아니다.
SOUGHT_ANYWHERE = words(
    "과일|빵|계란|달걀|고기|한식", "fruits?|vegetables?|eggs?|rice|meats?|chicken|pork|beef|fish|(?:indian|halal|korean|chinese) food|halal", "水果|蔬菜|鸡蛋|肉|米饭|[中韩西]餐|清真",
    "फल|सब्ज़ी|चावल|अंडा|अंडे|चिकन|मांस|हलाल",
)
# 식단을 「어디서 보는지」 물으면 자리가 아니라 식단이 답이다.
SEE_WHERE = words("어디 (?:에?서|가면) (?:봐|볼|보|확인)", r"where (?:can|do|to) (?:i |we )?(?:see|check|view|look|find(?=.*\bmenu))", "(?:在?哪(?:里|儿)?|怎么)(?:可以|能)?(?:看|查)", "कहां (?:देखूं|देखें|दिखेगा)")


# ---------------------------------------------------------------------------
# 아는 말뿐이어도 식단 질문이 아닌 글
# ---------------------------------------------------------------------------

NEVER = words(
    # 해도 되는지, 이미 먹었다는 말, 음식에서 나온 것
    "[어아해가와봐써여려져켜겨셔쳐]도 (?:돼|되|될|됨|괜찮)|먹었|먹은|먹고(?! ?싶)|먹으면|먹다|안 먹|못 먹|먹지 (?:말|마)|어떻게 먹|더 (?:줘|주|받)|안 (?:보|떠)|학식 데이|식단 (?:을|좀)? (?:짜|관리)|대여|아니어도|아니라도|벌레|이물질|머리카락|좋은 (?:아침|저녁)|운영하는 (?:데|곳|회사)|대학로|맛있게 (?:먹|드)|맛점|맛저|어디 (?:에)?서 (?:좀)? 쉬|쉴 (?:수|곳|데|공간)",
    r"^(?:ok(?:ay)? |and )*(?:have|enjoy) (?:a|your|the) (?:good |nice |great )?(?:breakfast|lunch|dinner|meal)|(?:have|has|need|want) to (?!see|know|check|eat|grab|have|get|find|order|buy|try|go)|do i (?:have|need) to|must|i (?:sell|serve|suggest)|(?:did|have) (?:you|u)|(?:do|are) (?:you|u) (?:eat|like|want|have (?:lunch|dinner|breakfast)$)|about (?:you|u)|"
    r"(?:where|who) (?:are|r) (?:you|u)|you do|(?:do|should|can) i do|to do|how do (?:i|you|we) (?:eat|use)|how (?:do|can|to)(?: i| you| we)? (?:open|cook|make)|(?:can|could|may) (?:i|we) cook|order .*\bto (?:the |my |our )?(?:dorm\w*|hostel|rooms?)|a mess|good (?:morning|evening|night|afternoon)|"
    r"see (?:you|u|ya)|lunch kitne|kitn[aei] (?:ka|ki|ke|me|time)|(?:how|it) was|was (?:so |really |very )?(?:good|nice|tasty|delicious)|milte hai|nahi mil\w+|this menu(?! (?:for|at))|menu (?:for|do)$|"
    r"with(?:out)? (?:meals?|food|the (?:mess|cafeteria|canteen))|mess ke bina|(?<!winter )(?<!summer )(?<!spring )(?<!semester )break(?! ?fast)|(?:near|outside|off|around) (?:the )?(?:campus|school|university)|(?:thanks?|thank you) for|"
    r"(?:accha|acha) (?:nahi|tha)|(?:enough|have|any|get) time|how many meals|meals? (?:a|per) day|where .* from$|(?:my|a|the) order",
    "没吃|不吃[早午晚饭]|吃(?:过|完|饱|多|胖|药)|吃(?:了|饭了|[早午晚][饭餐]了)(?:吗|没|么|$)|请[我你]吃|一起吃|一个食谱|(?:早上|上午|中午|下午|晚上)好(?!吃)|不好吃$|难吃|晚安|学校(?:附近|外面|旁边)|校外|楼上",
    r"मेस के बिना|मिलते हैं|मिलना है|कितन[ेाी] (?:का|की|के|में|समय|टाइम)|नहीं (?:मिल|खा)\S*|अच्छा (?:नहीं|था)|कैंपस के (?:पास|बाहर)",
)
# 식당 이야기이지만 식단이 아니라 돈·절차·불만·일자리·시설이나 학사를 묻는 글에 오는 말. 모르는 말이 섞인 글에서만 본다.
OTHER_BUSINESS = words(
    "환불|결제|카드|페이(?!지)|현금|계좌|식권|쿠폰|가격|얼마|비싸|비싼|저렴|비용|요금|식비|급식비|할인|무료|공짜|천 원|신청|접수|등록|취소|변경|바꾸|바꿀|연장|면제|의무|규정|규칙|허용|허가|금지|"
    "알바|근로|채용|일자리|봉사|업체|담당|부서|문의|건의|불만|민원|신고|의견|평가|설문|만족도|누구|누가|누굴|외부|부모|손님|졸업생|휴학생|(?:같이|함께) 먹|혼밥|친구[랑도]|만[나날]|사람 (?:많|적)|(?<![가-힣])왜|이유|"
    "분실|잃어|두고 [왔온]|놓고 [왔온]|주[웠운]|맡[겨기]|지갑|우산|가방|노트북|핸드폰|충전|학생증|화장실|세탁|헬스장|정수기|자판기|편의점|매점|카페(?!테리아)|테이블|좌석|자리 [있없잡]|(?<![가-힣])줄 (?:이|서|길)|대기|혼잡|붐비|콘센트|와이파이|전자레인지|주차|식판|식기|반납|"
    "배달|시켜|포장|테이크|도시락|가져|반입|보관|공사|리모델링|개선|생겼|올라(?![왔온와오])|틀[렸린]|잘못|오류|버그|원산지|국산|재료|칼로리|영양|위생|머리카락|벌레|이물질|곰팡이|식중독|배탈|병원|(?<![진가])짜(?![장파])|싱거|맛 없|"
    "(?<![가-힣])별로|최악|이딴|청소|점검|통금|출입|외박|벌점|점호|회의|모임|회식|약속|행사|이벤트|프로그램|참가|참여|대회|박람회|설명회|간담회|특강|세미나|부스|축제|공연|파티|엠티|예비군|견학|동아리|옆|입사|입실|퇴사|퇴실|도서관|열람실|체육관|보건[소실]|은행|우체국|택배|버스|정류장|학과|교수|수강|학점|성적|졸업|휴학|복학|"
    "장학|등록금|증명서|상담|공지|셔틀|날씨|다이어트|레시피",
    r"why|cancel\w*|refund\w*|pay\w*|paid|pric\w+|costs?|cheap\w*|expensive|fees?|won|cash|cards?|id|vouchers?|coupons?|tickets?|discounts?|free (?:meals?|food|breakfast|lunch|dinner)|for free|deliver\w*|"
    r"reserv\w*|jobs?|hir(?:e|ing)|part time|volunteer\w*|complain\w*|report|feedback|survey|bad|terrible|awful|worst|disgusting|hate|sucks?|crowded|lines?|queues?|seats?|tables?|study\w*|wifi|toilets?|"
    r"\w+rooms?|atm|vending|microwave|fridge|cookers?|kitchen|parents?|family|visitors?|guests?|outsiders?|public|(?<!getting )(?<!get )(?<!got )lost|left my|forgot|wallet|umbrella|bag|laptop|charge|mobile|purse|phone|numbers?|email|contact|who|whose|upload\w*|updat\w*|wrong|errors?|programs?|programmes?|performances?|attend|participat\w*|take part|kar?yakram|"
    r"broken|calories?|nutrition\w*|certif\w*|allowed|permission|rules?|polic(?:y|ies)|mandatory|required?|exempt\w*|wear|part(?:y|ies)|meetings|events?|festival|concert|seminars?|lectures?|workshops?|clubs?|talk|fair|box|bring|take ?out|tray|hair|sick|poison\w*|"
    r"bugs?|clean\w*|library|gym|office|clinic|doctor|medicine|laundry|next to|beside|opposite|across|curfew|meeting rooms?|parcels?|packages?|appl(?:y|ying|ication)|deadline|meal plans?|professors?|credits?|gpa|grades?|scholarships?|tuition|on leave|absence|graduat\w*|enrol\w*|regist\w*|(?<!main )cours\w*|visa|insurance|shuttle|bus|weather|recipes?|"
    r"kyu\w*|kyon|pais[ea]|rate|me?he?ng[ai]|sast[ai]|bill|kaam|naukri|shikayat|bakwas|bekar|kharab|gand[ai]|baal|keeda|bimar|bheed|padhai|ijazat|[jz]aruri|bahar|mehman|bhu?oo?l\w*|kho gaya|chori|saamne|bagal|upar|neeche|duk[a]+n|dawai|badal\w*|(?!mil )\w+ sak(?:t[aei]|e)",
    "为什么|为啥|怎么[算办弄]|退|取消|付|刷卡|饭卡|充值|钱|价格|贵|便宜|费|优惠|券|点餐机|订餐|预[订定约]|外卖|打包|申请|报名|门禁|活动|演出|节目|晚会|比赛|参加|带[回走]|自己[带做]|兼职|招[聘人]|打工|志愿|投诉|反映|反馈|意见|满意度|调查|咸|难吃|没熟|"
    "新鲜|不舒服|拉肚子|虫|头发|丢|捡|落在|钱包|书包|雨伞|手机|电脑|充电|旁边|对面|超市|便利店|商店|快递|医[院务生]|洗衣|社团|讲座|洗手间|厕所|空调|座位|排队|人[多少]|拥挤|父母|家长|家人|校外|外[人校]|打不开|按不了|错|翻译|中文版|规定|必须|允许|禁止|煮|锅|冰箱|微波炉|活动|集合|开会|会议|"
    "课程|选课|学分|成绩|毕业|休学|奖学金|学费|教授|导师|图书馆|办公室|谁|电话|邮箱|联系|负责|卫生|热量|营养|减肥|食谱|穿|聚餐",
    r"क्यों|पैस[ेा]|रेट|कीमत|दाम|महंग[ाी]|सस्त[ाी]|फीस|बिल|रिफंड|कैंसिल|कार्ड|कैश|पेमेंट|कूपन|फ्री|मुफ्त|जॉब|काम|नौकरी|शिकायत|फीडबैक|सुझाव|बकवास|बेकार|खराब|गंद[ाी]|बाल|कीड़ा|बीमार|भीड़|सीट|लाइन|वॉशरूम|"
    r"टॉयलेट|बाथरूम|एसी|प्रिंटर|पढ़ाई|परमिशन|अनुमति|इजाज़त|नियम|बदल\S*|अपडेट|नोटिस|टेंडर|पंजीयन|रजिस्ट्रेशन|आवेदन|अप्लाई|कंपल्सरी|अनिवार्य|ज़रूरी|पैक|टेकआउट|डिलीवरी|मेहमान|भूल|चोरी|छाता|बैग|फोन|मोबाइल|लैपटॉप|सामने|बगल|ऊपर|नीचे|दुकान|डॉक्टर|दवाई|क्लिनिक|क्लब|सेमिनार|लेक्चर|पार्टी|मैच|प्रोफेसर|"
    r"कार्यक्रम|प्रोग्राम|आयोजन|इवेंट|प्रतियोगिता|भाग ले\S*|मीटिंग|एंट्री|कुकर|किचन|फ्रिज|लाइब्रेरी|ऑफिस|छात्रवृत्ति|स्कॉलरशिप|क्रेडिट|ग्रेड|(?!मिल )\S+ सक(?:ते|ता|ती)",
)
# 식당·메뉴·음식을 묻는 말이 없을 때만 본다.
NEVER_ALONE = words(
    "[뭐뭘] (?:를 )?(?:해(?! ?(?:먹|줘))|하|할|했|함|볼(?! ?수))|시간 (?:있|돼|되|괜찮|많|없|남)|점심 시간|지금 몇시 (?!까지|부터)|쉬는 날이|먹을까",
    r"what time is it(?: now| today)?$|whats? (?:is |are )?(?:there )?(?:on|in)|(?:lunch|dinner|breakfast) ?(?:times?|hour|ke baad|se pehle)|(?<!what )(?<!where )should i|how long is|"
    r"(?:is|are|do|does) (?:it|they|you) (?:open|closed?) .*(?:lunch|dinner|breakfast)|(?:during|after|before|until|till|over|by) (?:the )?(?:lunch|dinner|breakfast)|is it (?:lunch|dinner|breakfast)|"
    r"abhi (?:time|kitne baje)(?!.*(?:khul|open))|kaise mil\w+",
    "现在几点(?![开关结下还])|想吃(?!什么|啥|点)|[早午晚](?:饭|餐)(?:时间|前|后|以前|以后|之前|之后)|午休|[男女]生宿舍吗", r"लंच (?:ब्रेक|टाइम|के बाद|से पहले)|अभी (?:समय|टाइम|कितने बजे)(?!.*खुल)|कैसे मिल\S+",
)
# 먹어도 되는지, 이용할 자격이 있는지 묻는 말. 언제인지 무엇인지를 함께 묻지 않았으면 규정을 물은 것이다.
ALLOWED = words(
    "먹을 수 (?:있|없)|이용 (?:이 )?(?:가능|할 수|돼|되)|이용할 수|(?:기숙사|생활관|긱사) (?:안 )?에서 .*먹", r"(?:can|could|may|is it ok(?:ay)?|ok(?:ay)? to|able to|allowed) .*\b(?:eat|have|get|use|go|enter)", "(?:可以|能|可不可以|能不能)(?!吃的).*吃|吃.*(?:可以|行)吗",
    r"(?:खा|जा) सक\S+",
)
# 「i like kimchi」처럼 제 이야기를 하는 글
STATEMENT = _compile(r"^(?:(?:so|but|ok|okay|hi|hello|hey|today) )*(?:i|we|my|im|ive|ill)\b(?! (?:want|would like|need|wanna) (?:to )?(?:know|see|check|find))")
# 뜻을 묻는 글(「what is haksik」, 「학식이 뭐야」). 식당 이름을 |로 지운 글에 견준다.
MEANING = re.compile(
    r"^\|+ ?(?:이|가|란|이란|이라는 ?게) ?(?:뭐|뭔|무엇|무슨 ?뜻)|^what(?:s| is| are| does)?(?: an?| the)? ?\|[| ]*(?:mean(?:s|ing)?)?$|"
    rf"^\|+(?:[一二三]楼)?是(?:什么|啥)|^\|+ (?:{one_spelling('क्या है')}|kya hai)$|^tell me about \|+$|^(?:is|are)(?: the)? [| ]+$|차이|달라|다른지"
)
# 화면의 메뉴를 부르는 말
APP_MENU = words("메인 메뉴로|메뉴 (?:버튼|창|화면)", "(?:main|side|plus|app) menu|menu options?|go to (?:the )?menu|menu should i go")
# 있는지만 묻는 글(「is there ramen in the dorm」). 날을 말하지 않았으면 매점이나 규칙을 물은 것일 수 있다.
YES_OR_NO = _compile(r"^(?:is|are|do|does|did|can|has|have)\b")

def _with_final(final: int) -> str:
    """받침이 같은 글자 모두. 4는 ㄴ(「추운데」, 「바쁜데」), 20은 ㅆ이다."""
    return "".join(map(chr, range(0xAC00 + final, 0xD7A4, 28)))


_WAS = re.sub("[있겠]", "", _with_final(20))  # 지난 일을 말하는 글자(먹었, 갔, 했)
# 같은 글에 붙은 사정(「시험 끝나고 배고픈데 …」, 「i have class until 6, …」). 물음도 부탁도 아닌 글만 사정으로 본다.
CLAUSE = re.compile(rf"[.!?;,।。！？；，\n…]+(?!\d)|(?<=[{_with_final(4)}]데)\s|(?<=니까)\s|(?<=끝나고)\s|(?<=[{_WAS}]고)\s|(?<=더니)\s|(?<=라서)\s|(?<=[^그]래서)\s|(?<=[아어해돼와져려]서)\s|(?<=[一-鿿])\s+(?=[一-鿿])|\s(?:and|but|so)\s(?=(?:i|we)\b)", re.I)
ASKS = words(
    "뭐|뭘|무슨|무엇|어디|언제|어떻게|어케|왜|누구|누가|몇|얼마|어느|(?:나요|까요|가요|습니까|합니까|인지|는지)$|(?:줘|주세요|줄래|부탁)",
    r"wh(?:at|ats|ere|en|ich|o|y)|how|tell|show|give|help|^(?:is|are|am|do|does|did|can|could|will|would|should|may|has|have)",
    "什么|怎么|哪|谁|几|多少|吗|呢|为什么|告诉|请问|帮|想问|能不能|可以", r"क्या|कब|कहां|कैसे|कौन|क्यों|कितन\S+|बताओ|बताइए|kya|kab|kaha|kahan|kaise|kaun|kyu\w*|kitn\w+|batao",
)
# 「오늘 점심으로 먹을 거랑, 내일 …」처럼 다음 마디와 나란히 이어지는 끝
JOINED = words("(?:랑|하고|와|과)$", "and$|aur$", "[和跟]$", "और$")
# 「방학 시작했는데」, 「school starts on january 4」처럼 사정을 말하는 마디
TELLS = words(f"(?:[{_with_final(4)}]데|니까|더니|서)$", r"(?:is|are|was|were|has|have|had)|(?:start|end|open|clos|finish)e?[sd]", "了$", "है$|हैं$|hai$|hain$")
# 지난날을 물은 글. 「월요일에 뭐 나왔어?」의 월요일은 지난 월요일이다. 「메뉴 올라왔어?」는 앞날의 식단이 나왔는지를 물었다.
WAS = words(rf"(?:뭐|뭘|머|모|무슨|뭔|어떤)[^|]{{0,12}}(?<!올라)(?!떴)[{_WAS}]", "was|were|did", "[吃是]了?的?(?:什么|啥)来着|吃[了的过](?:什么|啥|些)|来着", "tha|thi|था|थी|थे")
# 방금 본 식단을 되물은 말. 「금요일은 뭐였지?」의 금요일은 지난 금요일이 아니라 이번 주의 금요일이다. 이번 주 식단을 본 뒤에는 「금요일에 뭐 나왔어?」도 그렇다.
RECALLED = words("(?:였|이었|였었)(?:지|죠|더라)|[다라]고 (?:했|그랬)|더라", "again|(?:did )?you (?:say|said)", "来着")
# 이미 먹었거나 거른 끼니를 적은 마디. 거기서 말한 날·끼니·식당은 묻는 것이 아니다.
EATEN = words(
    "먹었|먹은|먹고 왔|굶(?![을는])|[못안] 먹(?![는을고기])|걸렀", r"skipped|missed|ate|eaten|had (?!to\b)", "没(?:有)?(?:吃|赶上)|(?<!不)吃[了过完]|错过", r"खाया|खाई|खा लिया|khaya|khayi|kha liya",
)
# 앞으로 거를 끼니를 적은 마디. 「내일 점심은 못 먹는데 저녁은 뭐 나와?」는 내일 저녁을 물었다. 그 점심은 묻는 것이 아니다.
SKIPPED = words("[못안] 먹[는을고기]|거[르를]|굶[을는]", "skip(?:ping)?|(?:wont|cant|cannot|not) (?:be )?(?:eat|eating|have|having)", "不吃|吃不[了上]|不能吃", r"nahi kha\w*|नहीं खा\S*")
# 지난 일을 적은 마디. 거기서 말한 요일은 지난 요일이다(「토요일에 이사했는데」).
WENT = words(
    f"[{_WAS}]", "went|visited|tried|saw|was closed|were closed|moved (?:in(?:to)?|out|here)|arrived|came|returned|got (?:here|back)|checked in|ended|finished", "去[了过]|来过|搬.*了|回来了|结束了|考完了",
    r"गया|गए|gaya|gaye|आया|आए|aaya|aaye|khatam hu\w+|खत्म हु\S+",
)
# 지난 일을 적었어도 거기서 말한 요일은 앞날인 것(「금요일에 가기로 했는데」, 「금요일로 바뀌었는데」, 「토요일에 오신다고 연락 왔는데」)
PLANNED = words(
    "[다라자냐]고|[댔랬]|기로|게 됐|줄 알았|공지|안내|연락|문자|메일|전화|카톡|소식|약속|예약|초대|잡[혔았]|바[뀌꼈꿨]|변경|로 옮|미[뤄뤘]|당[겨겼]|연기|취소|휴강|정[해했]|생[겼긴]|비었",
    r"(?:saw|see) (?:that|on|in|the|a)|heard|told|said|going to|supposed|moved to|cancel\w*|reschedul\w*|postponed|changed|planned|invited|notice|email|text|message",
    "听说|看到|通知|说|告诉|改|取消|约|定|要|打算|准备", r"suna|kaha|bola|bataya|cancel\w*|notice|message|सुना|कहा|बोला|बताया|कैंसिल|मैसेज",
)
# 그날까지 끝낼 일을 적은 마디. 거기서 말한 날은 마감일이지 묻는 날이 아니다.
DUE = words("마감|제출", "due|deadline|submit|(?:hand|turn) in", "截止|提交|交(?=作业|论文|报告|材料)", "jama|submit|deadline|जमा|सबमिट")
# 앞날에 준비하는 일. 「내일 시험인데 저녁 뭐 나와?」는 오늘 저녁을, 「내일 시험인데 아침 뭐 나와?」는 내일 아침을 물은 것이다.
PREPARED = words(
    "시험|고사|퀴즈|발표|면접|과제|숙제|보고서|[레리]포트|논문", "exams?|tests?|quiz(?:zes)?|midterms?|finals?|presentations?|interviews?|assignments?|homework|papers?|reports?|essays?", "考试|测验|面试|作业|论文|报告|答辩",
    "परीक्षा|एग्ज़ाम|टेस्ट|असाइनमेंट|इंटरव्यू",
)
IS_DONE = words("끝|마[치친쳤]", r"over|ends?|done|finish\w*", "结束|考完", "khatam|खत्म")
THAT_DAY = words("그 날", "that (?:day|evening|night)", "那天|当天", "उस दिन|us din")
# 싫거나 갈 수 없는 식당을 적은 마디. 「분식은 질렸는데 학식 뭐 나와?」는 분식당을 물은 것이 아니다.
UNWANTED = words(
    "질[리렸려]|지겨|지겹|싫|별로|별론|맛 없|비싸|비싼|멀|먼데|닫|쉬는|쉰|공사|줄 (?:이|서|길)|못 가|안 가", r"tired of|sick of|bored of|(?:dont|do not|didnt) like|hate|clos\w*|shut|far|expensive|crowded|bad",
    "腻|不(?:想|喜欢|好吃)|难吃|贵|远|关门?|休息|人多|排队", r"बंद|पसंद नहीं|दूर|महंगा|बोर|band|pasand nahi|door|me?he?nga|bore",
)
# 그 식당이 싫은 것이 아니라 거기서 나가기 싫다는 마디(「기숙사에서 나가기 싫은데 저녁 뭐 나와?」)
STAYING = words("나가|나오기|멀리|밖", r"leav\w*|go(?:ing)? out", "出|离开", r"nikal\w*|bahar|निकल\S*|बाहर")
# 식단을 묻는 사이에 오가는 말. 이 말과 아는 말로만 된 글은 다른 이야기를 꺼낸 것이 아니다(「맛있어?」, 「얼마야?」, 「고마워」, 「점심은 먹었고」).
CHAT = re.compile(REACTIONS.pattern + "|" + words(
    "맛 [있없]|맵|매워|싱거|느끼|얼마|가격|비싸|비싼|저렴|칼로리|카드|현금|(?:양|사람) (?:이|은|도)? (?=[많적])|많|적[어다]|줄 (?=이? 길)|길[어다]|혼잡|붐비|알레르기|비건|(?<![가-힣])왜|알겠|알았|싫|별론|됐|질[리렸려]|지겨|지겹|먹었|먹은|먹으[면러려]|굶|못 먹|안 먹|거르|걸렀|배 ?부[르른]|멀|먼데|일어났|도착|출발|왔|갔|잠[겼겨긴]|가는 (?:데|중|길)|갈 (?:건데|거|게)|늦[을는었어] (?:[것거듯] 같)?|분 (?:뒤|후)|끝나고|끝나면|(?:수업|강의|시험|실험|알바|과제|운동|공부|일) (?:이|은|을)? (?=[^|]{0,6}끝)",
    r"spicy|salty|sweet|much|pric\w+|expensive|cheap|calories|cash|cards?|crowded|busy|long|lines?|queue|seriously|why|nice one|ate|eaten|skipped|missed|"
    r"tired of|sick of|(?:just )?woke(?: up)?|on (?:my|the) way|running late|heading (?:there|over|out)|leaving now|almost there|(?:be|get|getting|going) there|class(?:es)? (?:was|were|got|is) cancel\w*|kitn[aei] (?:ka|ki|ke)|me?he?ng[ai]|sast[ai]|t[ei]+kha|sach|kyun?",
    "难吃|咸|油|多少钱|价格|便宜|贵|热量|刷卡|现金|排队|人多|为什么|真的|感谢|吃过|吃了|没吃|饱|腻|远|起床|睡醒|马上(?:就)?(?:到|去|过去|来)|在?路上|快到了?|刚到|出发",
    r"कितन[ेाी] (?:का|की|के)|महंगा|सस्ता|तीखा|सच|क्यों|रास्ते में|निकल रह\S+|पहुंच\S*|raste mei?n?|nikal rah\w+|pahu?n?ch\w*",
).pattern)
# 사정에서 말한 때를 가리키는 말(「수업이 7시에 끝나는데 그때도 열어?」)
THEN = words("그 ?때|그 시간", "then|by then", "那时候?|那个时间", "तब|tab|us time")
# 끼니를 먹을 수 있는지 묻는 말. 사정에서 시각을 말했으면 그 시각에 여는지를 물은 것이다(「6시에 끝나는데 저녁 돼?」).
AVAILABLE = words("(?:돼|되[나는]|가능|먹을 수) ?", "can|could|able|still|left|available", "能|可以|还有", r"mil\w*|मिल\S*")
REMARK = words(
    "(?:데|고|서|니까|다|어|아|해|야|요|음|임|파|ㅠ|ㅜ|ㅋ|ㅎ)$", r"i|im|ive|id|my|we|is|are|was|were|has|had|will|sorry|thanks|thank|thx|ok|okay|hi|hello|hey|lol|starving|hungry", "我|想|要|有|得|去|了$|[啊呀吧饿好没]$|谢谢|你好",
    r"मैं|मुझे|हूं|नहीं|है$|चाहिए$|chahiye$|धन्यवाद|नमस्ते|main|mai|mujhe|muje|hu|hoon|hai$",
)


# ---------------------------------------------------------------------------
# 아는 말
# ---------------------------------------------------------------------------


def _known(text: str) -> frozenset[str]:
    return frozenset(one_spelling(text).casefold().split())


# 한국어 토씨와 말끝. 떼어 낸 말의 바로 뒤나 다른 아는 말의 뒤에만 온다. 그러지 않으면 「대여」, 「안내」 같은 모르는 말이 아는 글자로 쪼개진다.
ENDINGS = _known("""
    은 는 이 가 을 를 도 만 의 에 서 에서 에는 에도 에만 에선 엔 서는 으로 로 로는 랑 이랑 하고 과 와 까지 까지는 까지만 부터 보다 처럼 마다 별로 쯤 뿐 들 좀 따라
    요 야 이야 예요 이에요 에요 예여 에여 이예요 인가요 인가 인지 인데 인데요 이냐 이니 냐 니 나 나요 나여 지 지요 죠 이죠 임 용 염 욤 음 어 어요 아 아요 았 었 였 이었 였어 였지
    했 하 한 할 함 해 해요 하는 하나 하나요 하니 하냐 합니까 하는지 할까 할까요 일까 일까요 입니까 입니다 냐고 는지 는지요 은지 을지 을까 을까요 까 까요 는데 은데 던데 데요 대 대요 래 래요 려나 려나요 봐 봐요
    더라 고 고요 구 구요 여 줘 줘요 줄 줄래 줄래요 주세요 주실 드립니다 드려요 합니다 했습니다 돼 돼요 되 될 됨 치 자 면 으면 려면 으려면 려고 으려고 러 으러 게 거 꺼 건 걸 것 거야 거임 거예요 건가 건가요 건지 건데 수 만한 만해 는가 는가요 네 네요 군 구나 습니까 습니다 니까 니깐 세요 셔 시 시나요 잖아
    기로 다고 다는데 다던데 다니까 라고 라는데 라던데
    ㅋ ㅋㅋ ㅋㅋㅋ ㅎ ㅎㅎ ㅠ ㅠㅠ ㅜ ㅜㅜ
""")
# 앞 질문에 이어 「그럼 내일은?」, 「and tomorrow?」처럼 바뀐 것만 말할 때 곁에 오는 말
LINKS = _known("""
    거도 것도 거랑 꺼도 이거 이거는 이거도 외에 외엔 빼면 아니라 ok okay
    그럼 그러면 그리고 그 근데 아니 아 음 오 또 거 꺼 것 건 걸 게 거는 좀 다 말고 빼고 제외 제외하고 알려 알려줘 보여 보여줘 줘 주세요 바꿔서 다시 있어 있나 있냐 있니 있을까 있는 없어 없나 없냐 해 해요 하나 하나요 했어
    요일 날 때 쪽 중 중에 중에서 거기 여기 똑같아 똑같아요 똑같나 똑같나요 똑같은 같아 같아요 같나 같나요
    and or then so how what about bout is are there it that this one ones the a at in on for of to from until till through between only just pls please plz no not i mean meant instead same also too me tell show give can do does they
    has have be will except excluding besides other than with without place hall same but
    aur ka ki ke ko me mein mai m par pe to hi bhi sirf hai he h hain tak se tha thi batao dikhao do wala wali nahi chhodkar kya wahi wahan vahan yahan wo woh vo waise वो वह वैसे
    那 那么 呢 的 也 还 还有 和 跟 就 只 只要 只看 是 有 有没有 没有 给我 发我 发给我 看 看看 换成 要 整 都 吧 呀 啊 了 我问的是 不是 不要 除了 一个 一下 推荐 吗 里 在 没 到 至 从 那边 这边 那里 这里 呗 哈 一样 说 说一下
    हॉल और का की के को में मे पर तो सिर्फ ही भी है हैं तक से वाला वाली वाले बताओ बताइए बता दो दिखाओ दिखाइए यह ये नहीं छोड़कर था थी थे क्या यही वही वहां यहां अच्छा
""")
# 어느 글에나 오는 말
COMMON = LINKS | _known("""
    그때 그때도 그날 그날은 그건 이건 곧 방금 건데 했는데 했지 했죠 했더라 했었지 해줘 해주세요 해줄래 싶었 싶었는데 있을까요 있는거 거야 거예요 거임 건가 건가요 kahi kahin kisi din tab कहीं किसी दिन तब हल्का halka
    그런데 그래서 그냥 와 헐 야 저 저기 혹시 제발 어떻게 어케 어떤지 안 안해 안하 못 더 싹 한번 한눈에 각 각각 제일 가장 젤 데 곳 날짜 수 번 분 사이 하루 종일 매번 두 세 네 여섯 군데 가지 있음 있지 있으면 있습니까 있는데 있던 있더라 있는지 있네 있네요
    없는 없음 없니 없이 없지 없네 없네요 하는 하는지 하니 하냐 할 할까 함 하고 하는데 돼 돼요 되나 되나요 되는 되는지 됩니까 됨 주라 주실 줄래 줄 알 알아 알고 아는 알아봐 보고 볼 봐 보는 보면 보자 볼래 가르쳐 말해 보내 안내 올라왔 올라온 올라와 올라오 떴어 떴나 떴는지 떴음 떴니 업데이트 됐어 됐나 됐는지 이용 정상 찾아 확인 맞아 맞나 맞지 맞죠 일일 추천 궁금 궁금해 부탁 부탁해
    문의합니다 문의드립니다 문의드려요 달라 다른지 차이 표 표로 늦었 매주 비교 비교해 정리 정리해 요약 요약해 목록 리스트 구성 싶어 싶은데 싶은 싶습니다 가 가면 가야 가요 가고 가는 이제 요즘 벌써 당장 바로 이따 이따가 여기 거기 어느 이 이런 그런 아이오 아이오야 안녕 안녕하세요
    남은 남 새로운 실시간 최신 해당 내 내가 나 나는 난 제가 저는 우리 저희 대신 포함 포함해서 빨리 간단히 자세히 자세하게 정확히 가능 가능해 가능한 가능한가요 안에 안에서 들어간 들어가는 들어있는 들어있어
    ㅋㅋ ㅋㅋㅋ ㅎㅎ ㅎㅎㅎ ㅠㅠ ㅜㅜ ㄱㄱ
    보통 주로 평소 평소에 쭉 쭈욱 세군데 두군데 여섯군데 갈 갈건데 갈거 가려고 가려는데 가도 가려면 넘어서 넘어도 지나서 지나도 쪽이 쪽은 쪽에 모르겠어 모르겠어요 모르겠는데 모르겠네 모르겠음 몰라 몰라요 몰라서
    신입생 신입생인데 처음 처음인데 처음이라 이미 또는 아니면 등등 정도 영어로 한국어로 중국어로 힌디어로 얼른 진짜 정말 완전 너무 엄청 꼭 항상 계속 원래 다들
    an these those its here near nearby nearest closest them their im ive ill my we us our you your am was were been being would wont could cant might should did dont doesnt isnt arent
    had having got get gets getting gimme go come any some all both each every by but if as than like need want wanna
    thanks thank thx hey hi hello yo bro excuse sorry ok okay oh well aio view know find look looks looking check list share send recommend recommendation recommendations suggest suggestion suggestions compare
    wonder wondering curious idea anyone anywhere somewhere places spot most another different four five six yet right exactly again early late later far see pick option options available offer offers offered offering choice choices item items kind kinds type types
    whole entire full three regular usual daily day days date out nothing everyone lol lmao asap quick question korean contain contains contained include includes including
    light warm hot cold filling style min mins minutes inform provide provides already fine almost latest earliest longest first last true said told someone heard hear decide deciding craving mood stuff thing things really actually maybe also usually normally always
    ye yeh woh us mujhe muje hum aap yaar yar bhai bhaiya ji na wale sab sabhi koi kuch kuchh dikha bhejo karo chahiye ho hota hoti hoga hogi raha rahi lagi konsa kaunsa kaunsi konsi kon kaun si sa kis phir baad din dino bahut bina sath special
    sabse paas nazdeek aa aaya gaya gayi bhej bhejna dena dijiye mera mere meri layak kisi bataiye bataye batana jayega jayegi rehta rehti rahe der tab jab lekin dono ya ek suna pata tarikh wapas bas thoda
    请 请问 麻烦 你好 您好 谢谢 帮我 告诉我 能告诉我 让我 我想知道 我想看 想知道 想看 想问 想查 我要 我想 我 你知道 您知道 知道 查询 查看 查一下 查 介绍 介绍一下 列出 列 发 给 看到 比较 对比
    可以 能 能不能 可不可以 是不是 会不会 会有 会 想 去 再 与 只有 那个 这 这个 里面 内 上 个 一 两 二 三 四 五 六 两个 三个 几个 哪 不 不带 不含 带 含 最 最近 附近 大概 一般 一天 全天 整天 完整 详细 具体 分别 各 得 着 今日 肚子
    出来 出来了 出 供 更新 店 馆 呐 哦 嘛 么 啦 来 种 份 下次 回 次 选
    了解 听说 特别 的话 一共 总共 同一个 地方 怕 赶不上 来不及 之类 或者 还是 或 又 合适 比较 刚 刚刚 下课 才 那时候 那时 这时候 中间 第一次 值得 值不值得 先 确认 来着 叫 做 特 死 早点 晚点 平常 通常 大家 同学 兄弟 您 用 今 顿 用餐 放
    हूं या वह वो इस उस मुझे मुझको हमें मैं हम आप कृपया प्लीज़ प्लीज ज़रा यार भाई भैया जी ना सा सी सब सभी सारे दोनों तीनों एक साथ कोई कहीं किसी बताएं बताना दीजिए दे दिखाएं दिखा भेजो करो करना करनी चाहिए जानना चाहता चाहती
    हो होता होती होने रहा रही रहे रहेगा रहेगी होगा होगी गया लगी लगा बिना बहुत बड़ी ज़ोर अब सबसे ज़्यादा कौन कौनसा किस किसमें कैसे ऑप्शन विकल्प स्पेशल सेंड खास नमस्ते फिर बाद पहले दिन दिनों पूरा पूरी पूरे ठीक तुलना कंपेयर मिल
    मेरा मेरे मेरी लायक कि जाए जाएगा जाएगी जाता जाती जाते जाना देर तब जब लेकिन पर मेन उससे उसमें इसमें उन्हें पता मालूम सुना आ आने अलग हॉल थोड़ा बस वापस
""")
# 식당·메뉴·음식 이야기일 때만 아는 말로 친다. 홀로 나오면 다른 일을 묻는 말이다(「방학은 언제야?」, 「is school open tomorrow」).
SETTING = _known("""
    대학 대학교 학생 남자 여자 건물 층 문 학기 이후 이전 후 전 오후 오전 늦게 일찍 최고 신메뉴
    student students building buildings after before during schedule timetable national main side special specials
    学生 号楼 楼 栋 层 二楼 一楼 三楼 楼下 男生 女生 下午 上午 以后 之后 以前 之前
    लड़कों बिल्डिंग स्टूडेंट छात्र
""")
LONGEST_WORD = max(map(len, ENDINGS | COMMON | SETTING))

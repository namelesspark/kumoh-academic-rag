"""기록 질문이 무엇을 콕 집어 물었는지 읽는다. 「몇 퍼센트 왔어?」, 「제일 못 받은 과목은?」처럼 주제만으로는 모르는 것이다.

record_questions.py가 「학점 이야기」라고 알아들었으면, 이 파일은 그 학생이 남은 학점을 물었는지, 몇 퍼센트인지, 학기마다 몇 학점인지를 가린다.
찾은 것마다 record_lead.py가 답의 첫 문장을 만든다. 못 찾으면 주제의 보통 답이 그대로 나간다.

한국어와 중국어는 띄어쓰기와 문장 부호를 지운 글에서, 영어와 힌디어는 낱말 단위로 찾는다(record_questions.py와 같다).
"""

import re
from decimal import Decimal

from app.services.record_questions import _any, _read, _whole


_KO_BEST = r"(?:제일|가장|젤|최고로)(?:잘|높|좋|자신)|(?<!못)(?<!안)잘한(?:과목|거|게|전공|수업|것)|잘받은|잘본|강점|강한(?:분야|과목|쪽)|(?:제일|가장)강"
_KO_WORST = r"(?:제일|가장|젤|최악)(?:의|으로|로)?(?:못|낮|나쁘|나쁜|안좋|망|별로|처참)|갉아|깎아(?:먹|내)|끌어내|말아먹은|망한(?:과목|전공|수업)|못한(?:과목|전공|수업)|약점|약한(?:분야|과목|쪽)|최악의"

_ASKS: dict[str, re.Pattern] = {
    "percent": _any(
        r"퍼센트|프로(?:나|쯤|정도|왔|남|됐|야)|%|절반|반도못|반이나|반은(?:왔|넘)|진행률|진도|어디까지(?:왔|했|온)|몇분의", r"\bpercent\w*|half ?way|\bhow far (?:along|am|have)|\bhow close\b",
        r"百分之|一半|进度|完成度|走到哪", _whole(r"प्रतिशत", r"परसेंट", r"पर्सेंट", r"%", r"आध[ाेी]"),
    ),
    "earned": _any(
        r"(?:지금까지|현재|여태|이제까지|인정(?:된|받은)|모은|딴|쌓은|이수한|내|총|전부|다해서|합쳐서?).*(?:몇학점|학점(?:이|은|을|의)?(?:총합|합계|총점|얼마|다합)|학점총합)|몇학점(?:이나)?(?:땄|모았|들었|이수했|채웠|쌓았|따놨|딴)",
        r"\bhow many (?:total )?credits (?:have|did|do) i (?:already )?(?:earn|complet|have|finish|got|get|gain|accumulat|tak|pass)|\btotal credits\b|\bcredits (?:so far|i have|i've (?:earned|got))",
        r"(?:修|拿|得|有|获得|攒|学)(?:了|到|过|满|够)*(?:多少|几个?|几)个?学分|学分(?:总数|总共|一共)",
        _whole(r"कितने (?:\S+ )?क्रेडिट (?:\S+ )?(?:पूरे|कमा\S*|मिल\S*|हो|हुए|जोड़\S*|लिए|किए|किये|हैं)", r"कुल(?: \S+){0,2} क्रेडिट"),
    ),
    "credits_by_term": _any(r"학기(?:별|마다).*학점", r"\bcredits\b.*\b(?:per|each|every|by) (?:semester|term)|\b(?:each|every|per) (?:semester|term)\b.*\bcredits", r"(?:每个?|各个?)学期.*学分", _whole(r"(?:हर|प्रत्येक) सेमेस्टर(?: \S+){0,4} क्रेडिट")),
    "best": _any(_KO_BEST, r"\b(?:best|highest|strongest|strengths?|strong|did well|good at|top grades?)\b", r"最(?:高|好|强|擅长)|擅长|优势|强项", _whole(r"सबसे (?:अच्छ\S*|ऊंच\S*|ऊँच\S*|बढ़िया|ज्यादा)", r"मजबूत")),
    "worst": _any(_KO_WORST, r"\b(?:worst|lowest|weakest|weakness(?:es)?|weak|drag\w*|ruin\w*|tank\w*)\b|\b(?:pull|bring|brought)\w*\b.*\bdown\b", r"最(?:低|差|烂|糟)|拉低|拖(?:后腿|累|低)|弱项|短板|劣势", _whole(r"सबसे (?:खराब|कम|बुर\S*|नीच\S*)", r"कमजोर")),
    "term": _any(r"(?:나온|높은|높았던|좋은|좋았던|낮은|낮았던|망한|못한|잘한|잘본|최악의|받은)학기|학기가(?:언제|뭐|어디|제일|가장)|어느학기", r"\b(?:best|worst|highest|lowest|strongest|weakest)(?: \w+)? (?:semester|term)|\b(?:which|what) (?:semester|term)", r"(?:哪个?|什么)学期|(?:高|好|低|差|糟)的(?:是)?学期", _whole(r"(?:कौन ?सा|कौन ?से|किस) सेमेस्टर")),
    "trend": _any(
        r"추세|오르고있|오르는|오르락|올라가|올랐(?:나|어|는지|던)|떨어지(?:고|는)|떨어졌(?!는데|지만|으니)|내려가|내리막|점점|흐름|무너|나아지|나아졌(?!는데|지만|으니)|좋아지|좋아졌(?!는데|지만|으니)|하락|상승|변화",
        r"\btrend|\bgoing (?:up|down)\b|\bimprov\w*|\bdeclin\w*|\bdropp(?:ing|ed)\b|\bgetting (?:better|worse)\b|\b(?:up|down)hill\b", r"越来越|趋势|上升|下降|下滑|进步|退步|变(?:好|差)",
        _whole(r"ट्रेंड", r"(?:बढ़|गिर|घट|सुधर) रह\S*", r"सुधार"),
    ),
    "terms_left": _any(
        r"몇학기(?:더|는더|나더|를더|정도더|만더|남)|몇년더|언제(?:쯤)?졸업|제때(?:에)?졸업|졸업(?:은|이)?(?:언제|늦|밀리)|4년(?:안|만)에|칼졸업?|초과학기|추가학기|한학기더",
        r"\bhow many (?:more )?(?:semesters?|terms?|years?)\b|\bwhen (?:can|will|could|do|am) i (?:\w+ )?(?:graduat|finish)|\bon time\b|\b(?:graduat\w*|finish) (?:by|within|next)\b|\b(?:semesters?|terms?) left\b|\bextra semester",
        r"(?:几|多少)个?学期(?:才|能|可以|毕业)|(?:还|再)(?:要|需要?|得)?(?:读|上|待)?(?:几|多少)个?(?:学期|年)|(?:什么时候|何时|哪年|几年).*毕业|按时毕业|延毕|延期毕业",
        _whole(r"कितने (?:और )?(?:सेमेस्टर|साल)", r"कब (?:तक )?(?:ग्र\S*|पास)", r"समय पर", r"पास ?आउट"),
    ),
    "biggest": _any(r"(?:제일|가장|젤)(?:많이|크게|큰|커|커요|부족|모자|급|먼저|시급|심각)|(?:뭐|무엇|어디)부터|우선|덩어리", r"\b(?:biggest|largest|most urgent|most important|first|priorit\w*)\b", r"最(?:大|缺|急|重要|多)|优先|先(?:补|解决|搞|处理)",
                    _whole(r"सबसे (?:बड़\S*|ज्यादा|पहले|जरूरी)", r"प्राथमिकता")),
    "met": _any(
        r"(?<!못)(?<!안)(?:충족한|충족된|채운|완료한|완료된|끝낸|끝난|만족한|통과한|해결한|해결된)(?:것|거|건|게|요건|항목|조건)(?:들)?(?:만|은?뭐|이?뭐|목록|리스트|알려|보여|정리)",
        r"\b(?:what|which)\b.*\b(?:have i|did i|i have|i've)\b.*\b(?:already )?(?:met|satisf\w*|fulfil\w*|checked off)\b|\brequirements? (?:that )?i(?:'ve| have)? (?:already )?(?:met|satisf\w*|complet\w*|fulfil\w*|done)\b",
        r"(?:已经|已)(?:满足|完成|达到|达标|搞定)(?:了)?(?:的|哪些|什么)|(?:哪些|什么).*(?:已经|已)(?:满足|完成|达到|达标|搞定)", _whole(r"कौन(?: \S+){0,4} (?:पूरी|पूरे) हो (?:चुक\S*|ग\S*)"),
    ),
    "failed": _any(r"(?<![a-z])f(?![a-z])|에프|낙제|빵꾸|펑크", r"\bfail\w*", r"挂(?:科|过|了|掉|的)|不及格", _whole(r"फेल", r"एफ", r"f")),
    "if": _any(r"(?:f|에프|낙제|펑크|망하|빵꾸)(?:를|나|이)?(?:면|나오면|뜨면|받으면|맞으면|나면|하면)|만약|혹시라도", r"\bif\b|\bsuppose\b|\bwhat happens\b", r"如果|要是|万一|假如", _whole(r"अगर", r"यदि", r"मान लो")),
    "pick_retake": _any(r"추천|제일|가장|젤|효과|많이오|올릴|올리|뭐부터|몇개|몇과목|골라|살릴", r"\b(?:best|most|recommend|which|how many|worth|raise|boost)\b", r"推荐|最|几门|值得|提高|提升|哪(?:门|些|几门)", _whole(r"सबसे", r"कितने", r"सुझा\S*", r"कौन ?(?:सा|से)")),
    "reach": _any(r"넘|이상|찍|까지|만들|되려|되면|되나|올리|올려|목표|받아야|가능|맞추", r"\b(?:reach|above|over|get|raise|hit|need|pass|at least|up to|to have)\b", r"超过|达到|提到|升到|以上|拿到|到|上", _whole(r"ऊपर", r"तक", r"पहुंच\S*", r"पहुँच\S*", r"ला\S*", r"चाहिए", r"पार")),
    "one_more": _any(r"한번(?:만)?더|또(?:받|맞|한번)|더받으면|하나더", r"\b(?:one more|another|again|next)\b", r"再(?:来|被|受|挨|有|得|吃)?(?:一次|一个)?|还有一次", _whole(r"एक और", r"फिर", r"दोबारा")),
    "peers": _any(r"동기(?:들)?(?!부여)|남들|다른(?:애|사람|학생)|친구들?(?:이랑|보다|하고)", r"\b(?:classmates?|peers|other(?:s| students)|everyone)\b", r"同学|别人|其他人", _whole(r"बाकी (?:सब|लोग\S*|छात्र\S*)", r"दोस्तों", r"बैचमेट\S*", r"क्लासमेट\S*")),
    "pace": _any(r"페이스|속도|뒤처|뒤쳐|늦은(?:건|거|편)|늦었|제대로가고|잘가고있|비슷하게|순조", r"\bon (?:track|pace|schedule)\b|\bbehind\b|\bkeeping up\b|\bahead\b", r"落后|跟得上|正常进度|正轨|跟上", _whole(r"ट्रैक पर", r"पीछे", r"सही चल\S*")),
    "besides_credits": _any(r"학점(?:은)?(?:말고|빼고|제외|외에|이외|됐고)", r"\b(?:besides|other than|apart from|aside from|except(?: for)?|not counting) (?:the |my )?credits?\b", r"除(?:了)?学分|学分(?:以外|之外)", _whole(r"क्रेडिट (?:के )?(?:अलावा|छोड़कर|सिवा)")),
    "recorded": _any(r"반영|올라(?:가|갔|왔|와)|적립|등록|들어(?:갔|왔|가)|찍혔|찍혀|기록(?:됐|되|에)|인정(?:됐|되)", r"\b(?:count\w*|credited|record\w*|show\w* up|register\w*|added|reflected|went through)\b", r"算(?:进|上)|记录|反映|计入|登记|显示|录入", _whole(r"जुड़\S*", r"दर्ज", r"गिन\S*", r"दिख\S*", r"अपडेट\S*")),
    "date": _any(r"\d{1,2}월|지난(?:주|달|번)|어제|저번(?:주|달|에)|날짜|언제", r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december|yesterday|date|when)\b|\blast (?:week|month|time)\b", r"\d{1,2}月|[一二三四五六七八九十]月|上(?:周|个?月|次)|昨天|什么时候|日期", _whole(r"पिछले (?:हफ्ते|महीने)", r"तारीख", r"कब", r"कल")),
    "not_taken": _any(r"안(?:들은|듣고|들었|들어본)|(?:듣지|이수하지|수강하지)않은|못들은|아직(?:안|못)들", r"\b(?:haven't|have not|didn't|did not|never) (?:yet )?(?:taken|take|complet\w*)\b|\b(?:not (?:yet )?|un)taken\b", r"(?:没有?|还没有?|未)(?:上|修|选|学)(?:过|完)?", _whole(r"नहीं (?:लिए|लिया|ली|पढ़े|किए)")),
    "excess": _any(r"너무많이|초과(?!학기)|넘(?:친|치게|게들)|남아도|더들은", r"\b(?:too many|extra|excess|more than (?:i )?(?:need|required))\b", r"超(?:出|过|了)|太多|多修|多出", _whole(r"अतिरिक्त", r"एक्स्ट्रा", r"(?:बहुत )?ज्यादा (?:ले|कर|हो)\S*")),
    "effect": _any(r"깎|영향|떨어뜨|갉아|때문에.*평점", r"\b(?:affect|hurt|impact|drag|pull)\w*\b", r"影响|拉低|拖", _whole(r"असर", r"गिर\S*")),
    "when_taken": _any(r"몇학년(?:때|에)|언제(?:들|이수|수강|배)|어느학기에들", r"\bwhen did i (?:take|complet|finish|pass)|\b(?:which|what) (?:semester|year|term) did i\b", r"(?:什么时候|哪个?学期|大几|哪一?年).*(?:修|上|学|选)", _whole(r"(?:कब|किस (?:साल|सेमेस्टर|वर्ष)(?: में)?)(?: \S+){0,4} (?:लिया|ली|पढ़\S*|किया)")),
    "retaken": _any(r"재수강(?:한|했던|해본)(?:과목|거|게|수업|적)", r"\b(?:have i|i have|i've|did i) (?:already )?(?:retaken|retake)\b|\bi retook\b", r"重修过", _whole(r"(?:रीटेक|दोबारा) (?:किए|किया|लिए|लिया)")),
    "last_term": _any(r"(?:지난|저번|직전)학기", r"\b(?:last|previous) (?:semester|term)\b", r"上(?:个|一)?学期", _whole(r"पिछले सेमेस्टर")),
    "with_d": _any(r"(?<![a-z])d(?![a-z+0])", _whole(r"डी")),
    "courses": _any(r"들어야|들을|듣고|듣는|과목|수업", r"\b(?:courses?|class(?:es)?|subjects?|take|register)\b", r"课|选|修", _whole(r"कोर्स\S*", r"विषय\S*", r"सब्जेक्ट\S*", r"क्लास\S*")),
    "msc": _any(r"msc", r"\bmsc\b", _whole(r"msc")),
    "kind": _any(r"전공?필수?(?:였|이었|인지|야|인가)|(?:필수|선택)(?:였|이었|인지|인가)", r"\b(?:required|elective)\b", r"必修|选修", _whole(r"अनिवार्य", r"ऐच्छिक")),
}
_TARGET = re.compile(r"(?<![\d.])([1-4]\.\d{1,2})(?![\d.])")
_PLUS = (
    re.compile(r"(?<!\d)(\d{1,2})학점(?:을|를|만|정도)?(?:더|다)?(?:듣|들으면|패스|이수|따|채우|치|하)\S*(?:면|치고|칠때|칠경우)|(?<!\d)(\d{1,2})학점.{0,12}(?:다|모두|전부)\S{0,4}(?:패스|이수|통과)"),
    re.compile(r"\b(?:if|suppose|assuming|say)\b[^?.]*?\b(\d{1,2}) (?:more )?credits?\b"),
    re.compile(r"(?:如果|要是|假如|假设).*?(\d{1,2})个?学分"),
    re.compile(r"(?:अगर|यदि|मान लो).*?(\d{1,2}) क्रेडिट"),
)
_LOW_GRADE = re.compile(
    r"(?<![a-z])(?P<a>[a-d])\s*(?P<sign>[+0])?\s*(?:학점)?\s*(?P<under>밑|아래|미만|보다\s*(?:낮|못|안)|以下|이하|से (?:नीचे|कम))|\b(?:below|under|lower than|worse than) (?:an? )?(?P<b>[a-d])(?P<sign2>[+0])?(?![a-z])"
    r"|低于\s*(?P<c>[a-d])(?P<sign3>[+0])?|(?<![a-z])(?P<d>[a-d])(?P<sign4>[+0])? or (?P<or>lower|below|worse)", re.IGNORECASE,
)
_ORDER = tuple(name + mark for name in "ABCD" for mark in "+0") + ("F",)


def asks(message: str) -> frozenset[str]:
    """이 글이 콕 집어 물은 것들의 이름. 여러 개일 수 있고, 어느 것으로 답할지는 record_lead.py가 주제를 보고 정한다."""
    text = _read(message).text
    found = {name for name, pattern in _ASKS.items() if pattern.search(text)}
    return frozenset(found | {"percent"} if "%" in message or "％" in message else found)


def target_gpa(message: str) -> Decimal | None:
    """「3.5 넘기려면」의 3.5."""
    match = _TARGET.search(message)
    return Decimal(match[1]) if match else None


def added_credits(message: str) -> int | None:
    """「이번 학기 18학점 다 패스하면」의 18. 한 학기에 들을 수 있는 만큼(1~24)만 받는다."""
    text = _read(message).text
    match = next((found for pattern in _PLUS if (found := pattern.search(text))), None)
    count = int(next(value for value in match.groups() if value)) if match else 0
    return count if 0 < count <= 24 else None


def grades_below(message: str) -> tuple[str, ...]:
    """「C 밑으로 깔린 거」, 「D 이하」가 묻는 성적들. 「이하」는 그 글자까지, 「밑」·「미만」은 그 글자를 뺀다. 없으면 빈 값이다."""
    match = _LOW_GRADE.search(message)
    if match is None:
        return ()
    letter = next(match[name] for name in "abcd" if match[name]).upper()
    sign = match["sign"] or match["sign2"] or match["sign3"] or match["sign4"]
    included = match["or"] or (match["under"] or "").casefold() in ("이하", "以下")
    if included:
        return _ORDER[_ORDER.index(letter + (sign or "+")):]
    return _ORDER[_ORDER.index(letter + (sign or "0")) + 1:]

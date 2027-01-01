"""기록 질문이 무엇을 콕 집어 물었는지 읽는다. 「몇 퍼센트 왔어?」, 「제일 못 받은 과목은?」처럼 주제만으로는 모르는 것이다.

record_questions.py가 「학점 이야기」라고 알아들었으면, 이 파일은 그 학생이 남은 학점을 물었는지, 몇 퍼센트인지, 학기마다 몇 학점인지를 가린다.
찾은 것마다 record_lead.py가 답의 첫 문장을 만든다. 못 찾으면 주제의 보통 답이 그대로 나간다.

한국어와 중국어는 띄어쓰기와 문장 부호를 지운 글에서, 영어와 힌디어는 낱말 단위로 찾는다(record_questions.py와 같다).
"""

import re
from decimal import Decimal

from app.services.record_questions import _any, _read, _whole


_KO_BEST = r"(?:제일|가장|젤|최고로)(?:(?:성적|평점|학점|점수)(?:이|가|은)?)?(?:잘|높|좋|자신)|(?<!못)(?<!안)잘한(?:과목|거|게|전공|수업|것)|잘받은|잘본|강점|강한(?:분야|과목|쪽)|(?:제일|가장)강|(?:좋은|높은|잘한|잘받은|잘본|잘나온)(?:순|것부터|거부터)|상위"
_KO_WORST = r"(?:제일|가장|젤|최악)(?:의|으로|로|(?:성적|평점|학점|점수)(?:이|가|은)?)?(?:못|낮|나쁘|나쁜|안좋|망|별로|처참)|갉아|깎아(?:먹|내)|끌어내|말아먹은|망한(?:과목|전공|수업|학기)|조진|못한(?:과목|전공|수업)|약점|약한(?:분야|과목|쪽)|최악의|약한부분|취약|(?:낮은|나쁜|못한|못받은)(?:순|것부터|거부터)|하위"

_ASKS: dict[str, re.Pattern] = {
    "percent": _any(
        r"퍼센트|몇퍼|프로(?:나|쯤|정도|왔|남|됐|야)|%|절반|반도못|반이나|반은(?:왔|넘)|진행률|진도|어디까지(?:왔|했|온)|몇분의", r"\bpercent\w*|half ?way|\bhow far (?:along|am|have)|\bhow close\b",
        r"百分之|一半|进度|完成度|走到哪", _whole(r"प्रतिशत", r"परसेंट", r"पर्सेंट", r"%", r"आध[ाेी]"),
    ),
    "earned": _any(
        r"(?:지금까지|현재|여태|이제까지|인정(?:된|받은)|모은|딴|쌓은|이수한|내|총|전부|다해서|합쳐서?).*(?:몇학점|학점(?:이|은|을|의)?(?:총합|합계|총점|얼마|다합)|학점총합)|몇학점(?:신청|수강)|(?:취득|이수)(?:한|했던)(?:총)?학점(?:을|이|은)?(?:알|얼마|합|총|보여|\?|$)|몇학점(?:이나)?(?:땄|모았|들었|이수했|채웠|쌓았|따놨|딴)",
        r"\bhow many (?:total |major |gen ?ed |general education )?credits (?:have|did|do) i (?:already |now |currently )?(?:earn|complet|have|finish|got|get|gain|accumulat|tak|pass)|\btotal credits\b|\bcredits (?:so far|i have|i've (?:earned|got))",
        r"(?:修|拿|得|有|获得|攒|学)(?:了|到|过|满|够)*(?:多少|几个?|几)个?(?:总|专业|通识)?学分|学分(?:总数|总共|一共)|(?<!差)总学分(?:是|有|现在|目前)*(?:多少|几)",
        _whole(r"क्रेडिट कितने (?:हुए|हैं|हो|पूरे|मिले|बने)", r"कितने (?:\S+ )?क्रेडिट (?:\S+ )?(?:पूरे|कमा\S*|मिल\S*|हो|हुए|जोड़\S*|लिए|किए|किये|हैं)", r"कुल(?: \S+){0,2} क्रेडिट"),
    ),
    "by_term": _any(r"학기(?:별|마다)|매학기", r"\b(?:each|every|per|by) (?:semester|term)\b", r"每(?:个|一)?学期|各(?:个)?学期", _whole(r"(?:हर|प्रत्येक) सेमेस्टर")),
    "credits_by_term": _any(r"학기(?:별|마다).*학점", r"\bcredits\b.*\b(?:per|each|every|by) (?:semester|term)|\b(?:each|every|per) (?:semester|term)\b.*\bcredits", r"(?:每个?|各个?)学期.*学分", _whole(r"(?:हर|प्रत्येक) सेमेस्टर(?: \S+){0,4} क्रेडिट")),
    "best": _any(_KO_BEST, r"\b(?:best|highest|strongest|strengths?|strong|did well|good at|top grades?)\b", r"最(?:高|好|强|擅长)|擅长|优势|强项", _whole(r"सबसे (?:अच्छ\S*|ऊंच\S*|ऊँच\S*|बढ़िया|ज्यादा)", r"मजबूत")),
    "worst": _any(_KO_WORST, r"\b(?:worst|lowest|weakest|weakness(?:es)?|weak|drag\w*|ruin\w*|tank\w*)\b|\b(?:pull|bring|brought)\w*\b.*\bdown\b", r"最(?:低|差|烂|糟)|拉低|拖(?:后腿|累|低)|弱项|短板|劣势", _whole(r"सबसे (?:खराब|कम|बुर\S*|नीच\S*)", r"कमजोर")),
    "term": _any(r"(?:나온|높은|높았던|좋은|좋았던|낮은|낮았던|망한|못한|잘한|잘본|최악의|받은|먹은|깎은|떨어진|올라간|찍은|넘은|넘긴)학기|학기가(?:언제|뭐|어디|제일|가장)|어느학기", r"\b(?:best|worst|highest|lowest|strongest|weakest)(?: \w+)? (?:semester|term)|\b(?:which|what) (?:semester|term)", r"(?:哪个?|什么)学期|(?:高|好|低|差|糟)的(?:是)?学期", _whole(r"(?:कौन ?सा|कौन ?से|किस) सेमेस्टर")),
    "trend": _any(
        r"추세|(?:직전|최근|지난|마지막)(?:두|2)(?:개)?학기|오르고있|오르는|오르락|올라가|올랐(?:나|어|는지|던)|떨어지(?:고|는)|떨어졌(?!는데|지만|으니|을까)|내려가|내리막|점점|흐름|무너|나아지|나아졌(?!는데|지만|으니)|좋아지|좋아졌(?!는데|지만|으니)|하락|상승|변화",
        r"\btrend|\b(?:last|past|latest) two (?:semesters|terms)\b|\b(?:go|goes|going|went|gone) (?:up|down)\b|\b(?:better|worse|higher|lower) than (?:the |my )?(?:one |semester |term )?(?:before|last|previous)|\bcompar\w*\b.*\b(?:semester|term)|\bimprov\w*|\bdeclin\w*|\bdropp(?:ing|ed)\b|\bgetting (?:better|worse)\b|\b(?:up|down)hill\b", r"越来越|(?:最近|上|前)(?:两|2)个?学期|趋势|上升|下降|提高了|降了|升了|比(?:上|前)(?:个|一)?学期|下滑|进步|退步|变(?:好|差)|在?(?:涨|掉|跌)(?!了?科)",
        _whole(r"ट्रेंड", r"पिछले (?:दो|2) सेमेस्टर", r"(?:बढ़|गिर|घट|सुधर) रह\S*", r"सुधार"),
    ),
    "terms_left": _any(
        r"몇학기(?:더|는더|나더|를더|정도더|만더|남)|몇년더|언제(?:쯤)?졸업|제때(?:에)?졸업|졸업(?:은|이)?(?:언제|늦|밀리)|4년(?:안|만)에|(?:[1-4일이삼]|한|두|세)(?:년|(?:개)?학기)(?:안|만|내|뒤|후)(?:에|로)?.{0,6}졸업|(?:내년|올해|다음학기|이번학기)(?:에|까지|쯤)?(?:는|은)?졸업(?:할|가|되|돼|ㄱ|이가)|칼졸업?|초과학기|추가학기|한학기더",
        r"\bhow many (?:more )?(?:semesters?|terms?|years?)\b|\bwhen (?:can|will|could|do|am) i (?:\w+ )?(?:graduat|finish)|\bon time\b|\b(?:graduat\w*|finish) (?:by|within|next)\b|\bgraduat\w* (?:in|this|after)\b.*\b(?:semesters?|years?|terms?)\b|\b(?:semesters?|terms?) left\b|\bextra semester",
        r"(?:几|多少)个?学期(?:才|能|可以|毕业)|(?:还|再)(?:要|需要?|得)?(?:读|上|待)?(?:几|多少)个?(?:学期|年)|(?:什么时候|何时|哪年|几年).*毕业|按时毕业|延毕|延期毕业|(?:明年|今年|下(?:个)?学期|(?:[1-4一两二三])(?:年|个?学期)(?:之?内|里|后)?)(?:就)?(?:能|可以|可不可以|能不能)?毕业",
        _whole(r"कितने (?:और )?(?:सेमेस्टर|साल)", r"(?:अगले|इस|एक|दो|तीन|[1-4]) (?:साल|सेमेस्टर)(?: \S+){0,3} (?:ग्रेजु\S*|पास)", r"कब (?:तक )?(?:ग्र\S*|पास)", r"समय पर", r"पास ?आउट"),
    ),
    "biggest": _any(r"(?:제일|가장|젤)(?:많이|크게|큰|커|커요|부족|모자|급|먼저|시급|심각|위험)|(?:뭐|무엇|어디)부터|(?:뭐|무엇|어느쪽|어디)(?:가|이)?더급|우선|덩어리", r"\b(?:biggest|largest|most urgent|most important|first|priorit\w*)\b", r"最(?:大|缺|急|重要|多)|优先|先(?:补|解决|搞|处理)",
                    _whole(r"सबसे (?:बड़\S*|ज्यादा|पहले|जरूरी)", r"प्राथमिकता")),
    "met": _any(
        r"(?<!못)(?<!안)(?:충족한|충족된|채운|완료한|완료된|끝낸|끝난|만족한|통과한|해결한|해결된)(?:것|거|건|게|요건|항목|조건)(?:들)?(?:만|은?뭐|이?뭐|목록|리스트|알려|보여|정리)",
        r"\b(?:what|which)\b.*\b(?:have i|did i|i have|i've)\b.*\b(?:already )?(?:met|satisf\w*|fulfil\w*|checked off)\b|\brequirements? (?:that )?i(?:'ve| have)? (?:already )?(?:met|satisf\w*|complet\w*|fulfil\w*|done)\b",
        r"(?:已经|已)(?:满足|完成|达到|达标|搞定)(?:了)?(?:的|哪些|什么)|(?:哪些|什么).*(?:已经|已)(?:满足|完成|达到|达标|搞定)", _whole(r"कौन(?: \S+){0,4} (?:पूरी|पूरे) हो (?:चुक\S*|ग\S*)"),
    ),
    "failed": _any(r"(?<![a-z])f(?![a-z])|에프|낙제|빵꾸|펑크", r"\bfail\w*", r"挂(?:科|过|了|掉|的)|不及格", _whole(r"फेल", r"एफ", r"f")),
    "if": _any(r"(?:f|에프|낙제|펑크|망하|빵꾸)(?:를|나|이)?(?:면|나오면|뜨면|받으면|맞으면|나면|하면)|만약|혹시라도", r"\bif\b|\bsuppose\b|\bwhat happens\b", r"如果|要是|万一|假如", _whole(r"अगर", r"यदि", r"मान लो")),
    "pick_retake": _any(r"추천|제일|가장|젤|효과|많이오|올릴|올리|뭐부터|몇개|몇과목|골라|살릴", r"\b(?:best|most|recommend|which(?!.*\b(?:have to|need to|must|gotta|got to)\b)|how many|worth|raise|boost)\b", r"推荐|最|几门|值得|提高|提升|哪(?:门|些|几门)(?!.*(?:必须|得|要|需要)(?:再)?重)", _whole(r"सबसे", r"कितने", r"सुझा\S*", r"कौन ?(?:सा|से)(?!.*पड़)")),
    "reach": _any(r"넘|점대|이상|찍|까지|만들|되려|되면|되나|올리|올려|목표|받아야|가능|맞추", r"\b(?:reach|above|over|get|raise|hit|need|pass|at least|up to|to have|far|away|short of)\b", r"超过|达到|提到|升到|以上|拿到|到|上|离|差", _whole(r"ऊपर", r"तक", r"दूर", r"कम", r"पहुंच\S*", r"पहुँच\S*", r"ला\S*", r"चाहिए", r"पार")),
    "one_more": _any(r"한번(?:만)?더|또(?:받|맞|한번)|더받으면|하나더", r"\b(?:one more|another|again|next)\b", r"再(?:来|被|受|挨|有|得|吃)?(?:一次|一个)?|还有一次", _whole(r"एक और", r"फिर", r"दोबारा")),
    "peers": _any(r"동기(?:들)?(?!부여)|남들|다른(?:애|사람|학생)|친구들?(?:이랑|보다|하고)", r"\b(?:classmates?|peers|other(?:s| students)|everyone)\b", r"同学|别人|其他人", _whole(r"बाकी (?:सब|लोग\S*|छात्र\S*)", r"दोस्तों", r"बैचमेट\S*", r"क्लासमेट\S*")),
    "pace": _any(r"페이스|속도|느린|느려|느리|뒤처|뒤쳐|늦은(?:건|거|편)|늦었|제대로가고|잘가고있|비슷하게|순조", r"\bon (?:track|pace|schedule)\b|\bbehind\b|\bkeeping up\b|\bahead\b", r"落后|跟得上|正常进度|正轨|跟上", _whole(r"ट्रैक पर", r"पीछे", r"सही चल\S*")),
    "besides_credits": _any(r"학점(?:은)?(?:말고|빼고|제외|외에|이외|됐고)", r"\b(?:besides|other than|apart from|aside from|except(?: for)?|not counting) (?:the |my )?credits?\b", r"除(?:了)?学分|学分(?:以外|之外)", _whole(r"क्रेडिट (?:के )?(?:अलावा|छोड़कर|सिवा)")),
    "recorded": _any(r"반영|올라(?:가|갔|왔|와)|적립|등록|들어(?:갔|왔|가)|찍혔|찍혀|기록(?:됐|되|에)|인정(?:됐|되)", r"\b(?:count\w*|credited|record\w*|show\w* up|register\w*|added|reflected|went through)\b", r"算(?:进|上)|记录|反映|计入|登记|显示|录入", _whole(r"जुड़\S*", r"दर्ज", r"गिन\S*", r"दिख\S*", r"अपडेट\S*")),
    "date": _any(r"\d{1,2}월|지난(?:주|달|번)|어제|저번(?:주|달|에)|날짜|언제", r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december|yesterday|date|when)\b|\blast (?:week|month|time)\b", r"\d{1,2}月|[一二三四五六七八九十]月|上(?:周|个?月|次)|昨天|什么时候|日期", _whole(r"पिछले (?:हफ्ते|महीने)", r"तारीख", r"कब", r"कल")),
    "not_taken": _any(r"안(?:들은|듣고|들었|들어본)|(?:듣지|이수하지|수강하지)않은|못들은|아직(?:안|못)들", r"\b(?:haven't|have not|didn't|did not|never) (?:yet )?(?:taken|take|complet\w*)\b|\b(?:not (?:yet )?|un)taken\b", r"(?:没有?|还没有?|未)(?:上|修|选|学)(?:过|完)?", _whole(r"नहीं (?:लिए|लिया|ली|पढ़े|किए)")),
    "excess": _any(r"너무많이|필요이상|남는학점|초과(?!학기)|넘(?:친|치게|게들)|남아도|더들은", r"\b(?:too many|extra|excess|more than (?:i )?(?:need|required))\b", r"超(?:出|过|了)|太多|多修|多出", _whole(r"अतिरिक्त", r"एक्स्ट्रा", r"(?:बहुत )?ज्यादा (?:ले|कर|हो)\S*")),
    "effect": _any(r"깎|영향|떨어뜨|갉아|때문에.*평점", r"\b(?:affect|hurt|impact|drag|pull)\w*\b", r"影响|拉低|拖", _whole(r"असर", r"गिर\S*")),
    "when_taken": _any(r"몇학년(?:때|에)|언제(?:들|이수|수강|배)|어느학기에들", r"\bwhen did i (?:take|complet|finish|pass)|\b(?:which|what) (?:semester|year|term) did i\b", r"(?:什么时候|哪个?学期|大几|哪一?年).*(?:修|上|学|选)", _whole(r"(?:कब|किस (?:साल|सेमेस्टर|वर्ष)(?: में)?)(?: \S+){0,4} (?:लिया|ली|पढ़\S*|किया)")),
    "retaken": _any(r"재수강(?:한|했던|해본)(?:과목|거|게|수업|적)", r"\b(?:have i|i have|i've|did i) (?:already )?(?:retaken|retake)\b|\bi retook\b", r"重修过", _whole(r"(?:रीटेक|दोबारा) (?:किए|किया|लिए|लिया)")),
    "taken_twice": _any(
        r"(?:두|2)번(?:씩|이나)?(?:들은|이수한|수강한)|(?<!것)(?<!거)같은(?:과목|수업)(?:을|를)?(?:두|2|또|여러|다시)|다시들은(?:과목|거|게|수업|적)|재수강(?:기록|이력|내역|했|해봤)", r"\b(?:taken|took|take) (?:\w+ )?twice\b|\bretaken\b|\bretook\b",
        r"(?<!没)(?<!没有)(?<!要)(?<!该)(?<!能)(?<!以)重修(?:过)?的(?!话|时候)|(?:有没有|是否|有过)重修|修(?:了|过)(?:两|2)次", _whole(r"दो बार", r"(?:दोबारा|फिर से) (?:लिया|लिए|ली|किया)"),
    ),
    "how_many": _any(r"몇(?:개|과목|번|갠|가지)|개수|몇이나|총몇", r"\bhow many\b|\bnumber of\b", r"几(?:个|门|次)|多少(?:个|门|次)", _whole(r"कितने", r"कितनी", r"कितनी बार")),
    "attended": _any(r"몇학기(?:째|나|를)?(?:다녔|다닌|이수했|이수한|보냈|째|지났)|학기를?몇(?:번|개)|다닌학기", r"\bhow many (?:semesters?|terms?) (?:have|did) i\b(?!.*\b(?:left|need|more)\b)", r"(?:读|上|念)(?:了|过)(?:几|多少)个?学期", _whole(r"कितने सेमेस्टर (?:\S+ )?(?:हो चुके|हो गए|पूरे किए|पढ़ लिए|पढ़े)")),
    "most_credits": _any(
        r"한학기에\d+학점(?:을)?(?:넘게|이상|초과|넘)|학점(?:이|을)?(?:제일|가장|젤)(?:많은|적은|많았던|적었던)학기|(?:한학기에|학기중에|학기에).*(?:제일|가장|젤|최대|최고)(?:로)?(?:많이|많은)|(?:제일|가장|젤)많이(?:들은|들었던|이수한|신청한)(?:학기|때)|최대몇학점(?:들었|까지들었)|(?:학점|과목)(?:을|이)?(?:제일|가장|젤)(?:많이|적게)(?:들은|들었던|이수한|신청한)학기", r"\b(?:most|largest|heaviest|maximum)\b.*\b(?:in (?:one|a|a single)|per) (?:semester|term)|\bheaviest (?:semester|term)\b|\bmore than \d+ credits in (?:one|a|a single) (?:semester|term)\b",
        r"(?:一个?|哪个?)学期.*最多|最多的?(?:一个?)?学期", _whole(r"एक सेमेस्टर में सबसे ज़?्?यादा"),
    ),
    "per_term": _any(r"학기당|한학기에(?:몇|얼마)|(?:으로|로|에)(?:나누|나눠)|매학기|학기마다(?:몇|얼마)", r"\b(?:per|each|every|a) (?:semester|term)\b", r"每(?:个)?学期|平均分到", _whole(r"(?:हर|प्रति|प्रत्येक) सेमेस्टर")),
    "share": _any(r"비율|비중|차지|몇대몇|(?:전공|교양)(?:으로|로|별로)(?:나누|나눠|구분|쪼개)", r"\b(?:share|proportion|ratio|portion)\b|\bwhat (?:percent\w*|part|fraction) of my credits\b", r"占(?:了|比|多少|总)|比例|比重", _whole(r"अनुपात", r"कितना हिस्सा")),
    "points": _any(r"몇점|점수(?:가|는)?(?:얼마|몇)|마일리지(?:가|는)?(?:지금|현재|총|내|나)*(?:얼마|몇)|얼마나(?:모|쌓|받|땄|됐|되)", r"\bhow (?:much|many) (?:extracurricular )?(?:mileage|points?|pts)\b|\bhow (?:much|many) have i (?:collected|earned|gathered|got|saved)|\badd up to\b|\bpoints? (?:do|have|did) i\b|\bmileage (?:do|have|did) i\b", r"(?:多少|几)(?:个)?(?:分|里程|积分)|(?:攒|积累|累计|拿|存)(?:了|到)?多少|里程(?:有|是|攒了|积累了)?(?:多少|几)", _whole(r"कितने (?:पॉइंट\S*|अंक|माइलेज)", r"कितना माइलेज")),
    "as_courses": _any(r"과목(?:수)?(?:으로|로)(?:치|따지|하|계산|환산|바꾸)|3학점짜리|몇과목(?:정도|쯤|이나|을|만)?(?:더|남|들으|들어)", r"\bhow many (?:more )?(?:3-credit |three-credit )?(?:courses?|classes) (?:is|are|does|would) (?:that|it)\b|\b(?:3|three)-credit\b|\bin terms of (?:courses|classes)\b", r"(?:相当于|等于|折合|换算成?|还要修|还差)(?:几|多少)门|3学分的课", _whole(r"कितने (?:और )?कोर्स (?:बनते|होंगे|हुए)", r"3 क्रेडिट वाले")),
    "compare": _any(r"보다|비교(?!과)|둘중|더(?:높|잘|낮|못|좋|나)|차이|어느(?:게|쪽|과목)", r"\b(?:which|higher|lower|better|worse|compar\w*|than|versus|vs)\b", r"比|更|哪(?:个|门|科)", _whole(r"ज्?यादा", r"बेहतर", r"तुलना", r"कौन ?(?:सा|से)", r"से (?:कम|अधिक|ऊपर|नीचे)")),
    # 학교가 정한 숫자를 함께 물은 것. 내 기록보다 그 숫자를 먼저 말한다.
    "whole_needed": _any(r"(?<!남은)(?<!더)(?:졸업(?:하)?(?:려면|할려면|려고하면|하는데|하는데에)?|총|전체|모두)(?:총|모두|전체)?(?:몇학점|학점(?:이)?(?:얼마나|몇))(?:이|을)?(?:필요|들어야|이수해야|채워야|따야)", r"\bhow many (?:total )?credits (?:do i need|are (?:needed|required)|does it take)(?! more)(?: in total)?(?: to graduate)?\b(?!.*\b(?:more|left)\b)", r"(?:毕业|总共|一共)(?:总共|一共)?(?:需要|要)(?:修)?(?:满)?多少(?:个)?学分", _whole(r"(?:ग्रेजुएट|ग्रेजुएशन|डिग्री)(?: \S+){0,4}(?<! और)(?: कुल)? कितने क्रेडिट (?:चाहिए|लगते|ज़रूरी)\S*")),
    "gpa_needed": _any(r"졸업.*(?:평점|학점|성적).*(?:최소|얼마넘|얼마이상|몇점(?:이상|넘)|몇이상|넘어야|넘겨야)", r"\b(?:minimum|at least|what) .*\bgpa\b.*\bgraduat|\bgpa\b.*\b(?:needed|required|minimum)\b.*\bgraduat", r"毕业.*(?:绩点|平均分).*(?:最低|至少|多少)|(?:绩点|平均分).*(?:最低|至少).*毕业", _whole(r"ग्रेजु\S*(?: \S+){0,4} (?:न्यूनतम|कम से कम)(?: \S+){0,2} gpa")),
    "warning_line": _any(r"몇점?(?:밑|아래|미만|이하|보다낮|부터|이면)|얼마(?:밑|아래|미만|이하|보다낮|부터)", r"\b(?:below what|under what|what gpa|how low|threshold|cut-?off)\b", r"低于多少|多少(?:分)?以下|多低", _whole(r"कितने से (?:नीचे|कम)", r"कितना कम")),
    "retake_ok": _any(r"재수강(?:신청)?(?:이|은|도|을)?(?:되나|돼|될까|되는|됨|가능|할수있)", r"\bcan i (?:still |even )?(?:retake|re-take|take .* again)\b|\b(?:allowed|eligible|possible) to re-?take\b", r"(?:可以|能|能不能|可不可以|还能)重修", _whole(r"(?:रीटेक|दोबारा|फिर से)(?: \S+){0,3} (?:सकत\S*|संभव)")),
    "lift_gpa": _any(r"(?:평점|평균|성적|학점)(?:을|좀|도)?(?:더)?(?:올리|높이|끌어올)", r"\b(?:raise|boost|improve|increase|bring up|pull up)\b.*\b(?:gpa|average|grades?)\b", r"(?:提高|提升|拉高).{0,6}(?:绩点|平均分|成绩)|(?:绩点|平均分|成绩).{0,6}(?:提高|提升|拉高)", _whole(r"(?:gpa|cgpa|जीपीए|औसत)(?: \S+){0,3} बढ़ा\S*")),
    "raise": _any(r"려면|올리|올려|만들|되려|얼마나받아|몇점받아", r"\b(?:raise|get (?:it |my \w+ )?(?:up )?to|bring|reach|need|how)\b", r"提(?:到|高|升)|怎么|需要|达到", _whole(r"बढ़ा\S*", r"लाना", r"लाने", r"कैसे", r"चाहिए")),
    "away": _any(r"휴학|복학|군대|제대|전역", r"\b(?:leave of absence|time off|came back|return(?:ed|ing)?|military|army)\b", r"休学|复学|当兵|退伍", _whole(r"छुट्टी", r"ब्रेक")),
    "least": _any(r"적게(?:들|이수|신청)|적은학기|적었던학기", r"\b(?:least|fewest|lightest)\b", r"最少", _whole(r"सबसे कम")),
    "value": _any(r"얼마(?!나)|몇점|몇이|정확히|수치", r"\bexact\w*|\bwhat was\b", r"多少", _whole(r"कितना", r"कितनी")),
    "summary": _any(r"요약|한눈에|(?:세|3|몇)줄", r"\bsummar\w*|\bat a glance\b|\boverview\b", r"总结|概括|概述|汇总", _whole(r"सारांश", r"संक्षेप")),
    "last_term": _any(r"(?:지난|저번|직전)학기", r"\b(?:last|previous) (?:semester|term)\b", r"上(?:个|一)?学期", _whole(r"पिछले सेमेस्टर")),
    "with_d": _any(r"(?<![a-z])d(?![a-z+0])", _whole(r"डी")),
    "courses": _any(r"들어야|들을|듣고|듣는|과목|수업", r"\b(?:courses?|class(?:es)?|subjects?|take|register)\b", r"课|选|修", _whole(r"कोर्स\S*", r"विषय\S*", r"सब्जेक्ट\S*", r"क्लास\S*")),
    "heavy": _any(r"많", r"\b(?:most|largest|heaviest|maximum)\b", r"最多", _whole(r"सबसे ज़?्?यादा")),
    "took": _any(r"(?<!안)(?<!못)(?:들었|이수했|땄|채웠|수강했|쌓았)", r"\b(?:have|did) i (?:taken|take|earned|earn|completed|complete|done)\b|\bi(?:'ve| have) (?:taken|earned|completed|done)\b", r"(?<!没)(?:修|上|拿|学)(?:了|过)|已修", _whole(r"लिए हैं", r"(?:लिए|पूरे किए|कमाए)")),
    "course_gain": _any(
        r"(?:재수강|다시듣|다시들).*(?:오르|올라|올릴|(?:평점|평균|학점|성적).{0,8}(?:몇|얼마|어떻게))", r"\b(?:retak\w*|again)\b.*\b(?:gpa|average)\b|\b(?:gpa|average)\b.*\b(?:retak\w*|again)\b", r"重修.*(?:绩点|平均|提高|升)|(?:绩点|平均).*重修",
        _whole(r"(?:रीटेक|दोबारा)(?: \S+){0,8} (?:gpa|cgpa|जीपीए|सीजीपीए|औसत)", r"(?:gpa|cgpa|जीपीए|सीजीपीए|औसत)(?: \S+){0,8} (?:रीटेक|दोबारा)"),
    ),
    "general_required": _any(r"교양필수|교필|필수교양", r"\brequired (?:general education|gen ?eds?|liberal arts)\b|\b(?:general education|gen ?ed) (?:requirements?|required)\b", r"(?:通识|公共)必修|必修(?:的)?(?:通识|公共)", _whole(r"अनिवार्य (?:सामान्य शिक्षा|जनरल एजुकेशन)", r"सामान्य शिक्षा(?: \S+)? अनिवार्य")),
    "required_taken": _any(
        r"(?<!안)(?<!못)(?:들은|이수한|수강한|끝낸|마친)(?:전필|전공필수|필수)|(?:전필|전공필수|필수)(?:과목|수업)?(?:중에|중|가운데)?(?:서)?(?:내가|나)?(?:지금까지|이미)?(?<!안)(?<!못)(?:들은|이수한|수강한|끝낸|마친)(?:거|것|게|과목|수업)",
        r"\b(?:which|what|list|show)\b.*\brequired\b.*\b(?:have i|i have|i've|did i) (?:already )?(?:taken|take|completed|complete|finished|done|passed)\b", r"(?:已经|我)(?:修|上|学)(?:过|完|了)(?:的|哪些)(?:专业)?必修", _whole(r"अनिवार्य(?: \S+){0,4} (?:ले चुक\S*|पूरे कर चुक\S*|पूरे किए)"),
    ),
    "behind": _any(r"밀린|밀렸|밀려있|놓친|놓쳤|제때(?:못|안)(?:들|이수)", r"\b(?:overdue|missed|should have taken)\b|\bbehind (?:on|in|schedule)\b", r"落下|拖欠|错过|该修(?:却|而|但)?没修", _whole(r"छूट\S*", r"पीछे रह\S*")),
    "until_dismissal": _any(r"제적.*(?:몇번|몇회|남)|(?:몇번|몇회).*제적", r"\bhow many\b.*\b(?:dismiss\w*|expel\w*|expulsion|kicked out)\b", r"(?:几|多少)次.*(?:除籍|退学|开除|除名)|(?:除籍|退学|开除|除名).*(?:几|多少)次", _whole(r"कितनी(?: \S+){0,6} (?:निकाल\S*|निष्कास\S*|नाम कट\S*)")),
    "avoid_warning": _any(
        r"(?:경고|학고)(?:를|을|는|은)?(?:또|다시|더)?(?:안|피하|면하|벗어나|막)", r"\b(?:avoid|escape|prevent|stay off|not get|get off|get out of)\b.*\b(?:warning|probation)\b", r"(?:不|避免|防止|免).{0,4}(?:警告).*(?:多少|几)|(?:多少|几).*(?:不|避免|免).{0,4}警告", _whole(r"चेतावनी(?: \S+){0,2} (?:बच\S*|न मिले|नहीं)"),
    ),
    "activities": _any(r"활동(?:으로|내역|목록|기록|별)|비교과(?:활동)?(?:내역|이력|목록)", r"\b(?:which|what) activit\w*\b.*\b(?:gave|did|have|earned|counted)\b|\bactivity (?:list|history)\b", r"(?:哪些|什么)活动.*(?:得|拿|加|算)|活动(?:明细|记录|清单)", _whole(r"(?:किस|किन|कौन ?सी) (?:गतिविधि\S*|एक्टिविटी\S*)")),
    "overall": _any(r"전체|총평점|누적|통산", r"\b(?:overall|total|cumulative|cgpa)\b", r"总|累计", _whole(r"कुल", r"cgpa", r"सीजीपीए")),
    "limit": _any(r"최대(?:로)?몇학점|몇학점까지|학점제한|최대학점|몇학점(?:을)?(?:신청|수강|들을)(?:할수|가능|수|돼|되)", r"\b(?:max\w*|limit|how many credits can i)\b", r"最多.*学分|(?:能|可以)(?:选|修|上|申请)(?:多少|几)个?学分", _whole(r"(?:अधिकतम|ज़?्?यादा से ज़?्?यादा)", r"कितने क्रेडिट (?:तक )?(?:ले सक\S*|रजिस्टर)")),
    "average_load": _any(
        r"(?:한|매)?학기(?:당|에|마다)?평균(?:적으로|으로)?몇학점|평균(?:적으로|으로)?(?:한|매)?학기(?:당|에|마다)?몇학점", r"\b(?:on average|average)\b.*\bcredits?\b.*\b(?:per|a|each|every) (?:semester|term)|\bcredits?\b.*\b(?:per|a|each|every) (?:semester|term) on average",
        r"平均每个?学期.*学分|每个?学期平均.*学分", _whole(r"औसत(?:न)?(?: \S+){0,4} क्रेडिट"),
    ),
    "required": _any(r"필수|전필", r"\brequired\b", r"必修", _whole(r"अनिवार्य")),
    "msc": _any(r"msc", r"\bmsc\b", _whole(r"msc")),
    "kind": _any(r"전공?필수?(?:였|이었|인지|야|인가)|(?:필수|선택)(?:였|이었|인지|인가)", r"\b(?:required|elective)\b", r"必修|选修", _whole(r"अनिवार्य", r"ऐच्छिक")),
}
_TARGET = re.compile(r"(?<![\d.])([1-4]\.\d{1,2})(?![\d.])")
# 「학점 3점대야?」, 「평점 3점 넘어?」의 3. 과목의 학점 수(3학점)와 헷갈리지 않게 「점」이 붙고 평점 이야기일 때만 읽는다.
_ROUND_TARGET = re.compile(
    r"(?:학점|평점|평균|성적|gpa)\D{0,6}?([1-4])\s*점\s*(?:대|을|이|은|는)?\s*(?:넘|이상|대|안|되|돼|됨|못|야|이야|인가|$|\?)|\bgpa\b.*?\b(?:above|over|at least|reach|hit)\s+(?:a )?([1-4])(?![\d.])(?!\s*(?:semester|term|credit|course|class|year))"
    r"|(?:绩点|平均分).{0,8}(?:超过|达到|上)\s*([1-4])(?![\d.])(?!\s*(?:门|个|次|学分|年))", re.IGNORECASE,
)
# 「매 학기 15학점씩 들으면」의 15. 이번 학기에 더할 학점(_PLUS)이 아니라 앞으로 학기마다 들을 학점이다.
_LOAD = (
    re.compile(r"(?:매학기|(?<!이번)(?<!다음)(?<!지난)한학기(?:에|당)?|학기(?:마다|당))(?:에)?(?<!\d)(\d{1,2})학점(?:씩|만|정도)*(?:만|을|를)?(?:듣|들으|들을|이수|따|채우|신청)"), re.compile(r"\b(\d{1,2}) credits (?:per|a|each|every) (?:semester|term)\b"),
    re.compile(r"每(?:个)?学期(?:只)?(?:修|选|上|学)?(\d{1,2})个?学分"), re.compile(r"(?:हर|प्रति|प्रत्येक) सेमेस्टर(?: में)?(?: सिर्फ़?)? (\d{1,2}) क्रेडिट"),
)
_PLUS = (
    re.compile(r"(?<!\d)(\d{1,2})학점(?:을|를|만|정도)?(?:더|다)?(?:꽉|풀로|가득)?(?:듣|들(?=으면)|패스|이수|따|채우|치|하|신청|수강)\S*(?:면|치고|칠때|칠경우)|(?<!\d)(\d{1,2})학점.{0,12}(?:다|모두|전부)\S{0,4}(?:패스|이수|통과)"),
    re.compile(r"\b(?:if|suppose|assuming|say)\b[^?.]*?\b(\d{1,2}) (?:more )?credits?\b"),
    re.compile(r"(?:如果|要是|假如|假设).*?(\d{1,2})个?学分"),
    re.compile(r"(?:अगर|यदि|मान लो).*?(\d{1,2}) क्रेडिट"),
)
_OR_LOWER = re.compile(
    r"(?<![a-z])(?P<letter>[a-d])(?P<sign>[+0])?\s*(?:학점)?\s*(?:이나|나|랑|또는|혹은|and|or|和|或|及|या|और)\s*(?:그|उससे|उस से)?\s*(?:이하|밑|아래|보다\s*(?:낮|못)|以下|更低|(?:lower|below|worse|less)|(?:से )?(?:कम|नीचे))", re.IGNORECASE,
)
_LOW_GRADE = re.compile(
    r"(?<![a-z])(?P<a>[a-d])\s*(?P<sign>[+0])?\s*(?:학점)?\s*(?P<under>밑|아래|미만|보다\s*(?:낮|못|안)|以下|이하|से (?:नीचे|कम))|\b(?:below|under|lower than|worse than) (?:an? )?(?P<b>[a-d])(?P<sign2>[+0])?(?![a-z])"
    r"|低于\s*(?P<c>[a-d])(?P<sign3>[+0])?|(?<![a-z])(?P<d>[a-d])(?P<sign4>[+0])? or (?P<or>lower|below|worse)", re.IGNORECASE,
)
# 「씨쁠 이하」, 「디 밑으로」처럼 소리 나는 대로 적은 성적
_SPOKEN_LOW = re.compile(r"(?<![가-힣])(비|씨|시|디)\s*(제로|플러스|플|쁠)?(?=\s*(?:학점)?\s*(?:밑|아래|미만|이하))")
_ORDER = tuple(name + mark for name in "ABCD" for mark in "+0") + ("F",)


def asks(message: str) -> frozenset[str]:
    """이 글이 콕 집어 물은 것들의 이름. 여러 개일 수 있고, 어느 것으로 답할지는 record_lead.py가 주제를 보고 정한다."""
    text = _read(message).text
    found = {name for name, pattern in _ASKS.items() if pattern.search(text)}
    return frozenset(found | {"percent"} if "%" in message or "％" in message else found)


def target_gpa(message: str) -> Decimal | None:
    """「3.5 넘기려면」의 3.5, 「학점 3점대야?」의 3.0."""
    if match := _TARGET.search(message):
        return Decimal(match[1])
    match = _ROUND_TARGET.search(message)
    return Decimal(next(filter(None, match.groups())) + ".0") if match else None


def term_load(message: str) -> int | None:
    """「매 학기 15학점씩 들으면 몇 학기 더 다녀야 해?」의 15."""
    text = _read(message).text
    match = next((found for pattern in _LOAD if (found := pattern.search(text))), None)
    return int(match[1]) if match and 0 < int(match[1]) <= 24 else None


def added_credits(message: str) -> int | None:
    """「이번 학기 18학점 다 패스하면」의 18. 한 학기에 들을 수 있는 만큼(1~24)만 받는다."""
    if term_load(message) is not None:
        return None
    text = _read(message).text
    match = next((found for pattern in _PLUS if (found := pattern.search(text))), None)
    count = int(next(value for value in match.groups() if value)) if match else 0
    return count if 0 < count <= 24 else None


_SPREAD = (
    # 「한 학기에 몇 학점씩」의 한 학기와 「2학기에」의 2학기는 나누는 수가 아니다.
    re.compile(r"(?<!\d)(?P<n>(?:한|두|세|네|다섯|여섯|[1-8])(?=(?:개)?학기(?:로|동안|만에|안에|정도로))|(?:두|세|네|다섯|여섯|[3-8])(?=(?:개)?학기에)|[1-8](?=개학기에))"), re.compile(r"\b(?:in|over|across|into|within) (?:the next )?(?P<n>two|three|four|five|six|[1-8]) (?:more )?(?:semesters|terms)\b"),
    re.compile(r"(?<!第)(?P<n>两|二|三|四|五|六|[2-8])个?学期"), re.compile(r"(?P<n>दो|तीन|चार|पांच|[2-8]) सेमेस्टर"),
)
_COUNTS = {
    "한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5,
}


def spread_over(message: str) -> int | None:
    """「남은 학점을 두 학기로 나누면」의 2."""
    text = _read(message).text
    match = next((found for pattern in _SPREAD if (found := pattern.search(text))), None)
    return None if match is None else _COUNTS.get(match["n"]) or int(match["n"])


# 「1년 안에 졸업할 수 있어?」, 「두 학기 만에」. 「4년 안에」는 지금부터가 아니라 입학부터 세는 말이라 읽지 않는다.
_WITHIN = (
    re.compile(r"(?<!\d)(?P<n>한|두|세|일|이|[1-3])(?P<unit>년|(?:개)?학기)(?:안|만|내)(?:에|로)?"), re.compile(r"\b(?:in|within) (?:the next )?(?P<n>one|two|three|a|[1-3]) (?:more )?(?P<unit>year|semester|term)s?\b"),
    re.compile(r"(?P<n>[一两二三1-3])(?P<unit>年|个?学期)(?:之?内|里)"), re.compile(r"(?P<n>एक|दो|तीन|[1-3]) (?P<unit>साल|सेमेस्टर) (?:में|के अंदर|के भीतर)"),
)


def terms_allowed(message: str) -> int | None:
    """「1년 안에」의 2학기, 「세 학기 안에」의 3학기. 2년보다 긴 햇수는 입학부터 센 말일 수 있어서 읽지 않는다."""
    text = _read(message).text
    match = next((found for pattern in _WITHIN if (found := pattern.search(text))), None)
    if match is None:
        return None
    count = {**_COUNTS, "일": 1, "이": 2, "one": 1, "a": 1, "一": 1, "एक": 1}.get(match["n"]) or int(match["n"])
    years = match["unit"] in ("년", "year", "年", "साल")
    return None if years and count > 2 else count * 2 if years else count


def grades_below(message: str) -> tuple[str, ...]:
    """「C 밑으로 깔린 거」, 「D 이하」가 묻는 성적들. 「이하」는 그 글자까지, 「밑」·「미만」은 그 글자를 뺀다. 없으면 빈 값이다."""
    message = _SPOKEN_LOW.sub(lambda match: {"비": "b", "씨": "c", "시": "c", "디": "d"}[match[1]] + {"제": "0", "플": "+", "쁠": "+"}.get((match[2] or " ")[0], ""), message)
    if match := _OR_LOWER.search(message):
        return _ORDER[_ORDER.index(match["letter"].upper() + (match["sign"] or "+")):]
    match = _LOW_GRADE.search(message)
    if match is None:
        return ()
    letter = next(match[name] for name in "abcd" if match[name]).upper()
    sign = match["sign"] or match["sign2"] or match["sign3"] or match["sign4"]
    included = match["or"] or (match["under"] or "").casefold() in ("이하", "以下")
    if included:
        return _ORDER[_ORDER.index(letter + (sign or "+")):]
    return _ORDER[_ORDER.index(letter + (sign or "0")) + 1:]

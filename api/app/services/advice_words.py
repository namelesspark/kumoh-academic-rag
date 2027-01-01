"""잘하는 분야, 약한 분야, 하고 싶은 일에 맞는 과목을 물은 글인지 낱말로 가린다. 답은 course_advice.py가 만든다.

「인공지능 성적 뭐야?」는 과목 하나를 물은 글이고, 「인공지능 쪽으로 가고 싶은데 뭐 들어?」는 하고 싶은 일을 말한 글이다. 둘을 가르는 것은 「쪽, 하고 싶은데, 개발자」 같은 말이다.
"""

import re
from dataclasses import dataclass, replace
from unicodedata import normalize

from app.services.course_fields import FIELD_OF
from app.services.course_words import TRADITIONAL, find_courses


@dataclass(frozen=True)
class Advice:
    """물은 것. kind는 strength(잘하는 분야)·weakness(약한 분야)·practice(이론과 실습)·compare(이름을 댄 분야끼리)·field(이름을 댄 분야 하나)·goal(하고 싶은 일)·after(이름을 댄 과목 다음)이다."""

    kind: str
    names: tuple[str, ...] = ()   # goal은 GOALS의 열쇠, compare와 field는 FIELDS의 열쇠, after는 과목 코드
    courses: bool = False         # 들을 과목까지 물었는지
    careers: bool = False         # 맞는 진로도 물었는지
    enough: bool = False          # 지금까지 들은 것으로 충분한지 물었는지
    without: tuple[str, ...] = ()   # 「수학 빼고 약한 거 뭐야?」의 수학. 견줄 때 뺀다.
    unnamed: str = ""             # AI가 고른 갈래인데 글에서 이름을 찾지 못한 것(goal, after). 그래서 잘하는 분야로 답한다.


def _any(*patterns: str) -> re.Pattern:
    return re.compile("|".join(patterns), re.IGNORECASE)


# 띄어쓰기를 지운 한국어와 중국어, 그대로 둔 영어와 힌디어를 한 표에서 본다.
_GOAL_WORDS: dict[str, re.Pattern] = {
    "fullstack": _any(r"풀스[택텍]", r"full[\s-]?stack", r"全栈", r"फुल[\s-]?स्टैक"),
    "server": _any(r"[백빽][엔앤]드", r"서버(?!프로그래밍|가?\s?(?:터[졌지진]|다운|시간|오류|에러|점검|안\s?[열되돼]|렉))", r"back[\s-]?end", r"\bservers?\b", r"后端", r"服务器(?!程序)", r"बैक[\s-]?एंड", r"सर्वर"),
    "cloud": _any(r"클라우드(?!소프트)", r"(?<![a-z])aws(?![a-z])", r"데브옵스", r"devops", r"\bcloud\b(?! software)", r"云(?:计算|开发|服务|端)", r"क्लाउड"),
    "embedded": _any(r"[임엠]베디드(?!시스템)", r"펌웨어", r"(?<![a-z])iot(?!기초)", r"사물인터넷", r"embedded(?! system)", r"firmware", r"嵌入式(?!系统)", r"物联网(?!基础)", r"एम्बेडेड", r"फर्मवेयर"),
    "frontend": _any(r"프론트(?:[엔앤]드)?", r"웹(?:개발|쪽|분야|디자인|퍼블|사이트|페이지)", r"front[\s-]?end", r"\bweb (?:dev\w*|design\w*|sites?)", r"前端", r"(?:网页|网站|web)(?:开发|设计|方面|方向)", r"फ्रंट[\s-]?एंड", r"वेब (?:डेव\S*|डिज़?ाइन\S*)"),
    "app": _any(r"(?:앱|어플|모바일)(?:개발|쪽|분야|만들|앱)", r"안드로이드(?:개발|쪽|분야|앱)", r"(?:ios|아이폰)(?:개발|앱|쪽)", r"\b(?:mobile|android|ios|app)s? (?:app\w* )?(?:dev\w*|engineer\w*|programm\w*)", r"(?:手机|移动|安卓)(?:应用|端|开发|app)+", r"app开发", r"(?:मोबाइल|ऐप|एप)(?: ऐप| एप)? (?:डेव\S*|बना\S*)"),
    "game": _any(r"게임", r"\bgam(?:e|es|ing)\b", r"游戏", r"गेम"),
    "vr": _any(r"(?<![a-z])[av]r(?![a-z·])", r"가상현실", r"증강현실", r"메타버스", r"virtual reality", r"metaverse", r"虚拟现实", r"元宇宙", r"वर्चुअल रियलिटी", r"मेटावर्स"),
    "ai": _any(r"(?<![a-z])ai(?![a-z])", r"인공지능(?!수학)", r"머신러닝", r"기계학습", r"딥러닝", r"machine learning", r"artificial intelligence", r"人工智能(?!数学)", r"机器学习", r"深度学习", r"एआई", r"मशीन लर्निंग", r"आर्टिफ\S* इंटेलिजेंस"),
    "data": _any(r"데이터(?:분석|사이언|과학|엔지니어|쪽|분야|관련)", r"빅데이터", r"\bdata (?:scien\w*|analy\w*|engineer(?!ing\b)\w*)", r"数据(?:分析|科学|挖掘|方面|方向)", r"大数据", r"डेटा (?:साइं\S*|एना\S*|साइन्\S*)"),
    "security": _any(r"(?<!시스템)보안", r"해[킹커]", r"(?<!system )\b(?:cyber\s?)?security\b", r"\bhack\w*", r"(?:网络|信息)?安全", r"सिक्योरिटी", r"सुरक्षा", r"हैकिंग"),
}
_FIELD_WORDS: dict[str, re.Pattern] = {
    "programming": _any(r"프로그래밍", r"플밍", r"코딩", r"\bprogramming\b", r"\bcoding\b", r"编程", r"写代码", r"प्रोग्रामिंग", r"कोडिंग"),
    "math": _any(r"수학", r"\bmath\w*", r"数学", r"गणित"),
    "system": _any(r"시스템", r"하드웨어", r"\bsystems?\b", r"\bhardware\b", r"系统", r"硬件", r"सिस्टम", r"हार्डवेयर"),
    "web_app": _any(r"웹", r"앱", r"\bweb\b", r"\bapps?\b", r"网页", r"应用", r"वेब", r"ऐप"),
    "ai_media": _GOAL_WORDS["ai"],
    "project": _any(r"프로젝트", r"팀플", r"\bprojects?\b", r"\bteam ?work\b", r"项目", r"प्रोजेक्ट"),
}

# 하고 싶은 일로 말한 것. 「인공지능 성적 뭐야?」는 과목을, 「인공지능 쪽」, 「인공지능 하고 싶은데」는 하고 싶은 일을 가리킨다.
_AIM = _any(
    r"쪽", r"분야", r"계열", r"방향", r"개발(?:자|하)", r"엔지니어", r"전문가", r"진로", r"취업", r"직무", r"커리어", r"관심", r"지망", r"목표", r"준비", r"(?:하고|되고|가고|배우고|파고)(?:싶|픈)", r"(?:하|되|가|배우)(?:려|고자|ㄹ려)", r"할(?:건데|거|려)", r"관련", r"꿈",
    r"\b(?:want|wanna|like|love|hope|plan\w*|aim\w*|interest\w*|career|become|becoming|going into|get into|go into|work in|path|job|field|area|track|engineer|developer|related|dream)\b",
    r"想(?:做|当|从事|学|往|走|进|成为)", r"方向", r"方面", r"感兴趣", r"工程师", r"开发者?", r"职业", r"就业", r"相关", r"चाह", r"बनना", r"जाना", r"रुचि", r"इंटरेस्ट", r"करियर", r"कैरियर", r"फील्ड", r"क्षेत्र", r"जॉब",
)
# 들을 과목을 물은 것
_COURSES = _any(
    r"추천", r"골라(?:줘|주|봐)", r"도움(?:이)?(?:되|될|됨|돼)", r"들어(?:놔|둬)야", r"들어야", r"들으면", r"들을까", r"들을(?:지|만|과목|수업|거|것|게)", r"듣(?:는게|는것|지|나|고싶)", r"(?:무슨|어떤|어느|뭔)(?:과목|수업)", r"(?:과목|수업)(?:은|이|을|를|엔|에는|에)?(?:뭐|뭘|무엇|있|알려|골라|좀|어떤|몇)", r"뭐(?:부터)?(?:듣|들|해야|하면|배우|공부)", r"뭘(?:부터)?(?:듣|들|해야|하면|배우|공부)", r"수강신청", r"다음과목", r"시간표",
    r"\brecommend\w*", r"\bsuggest\w*", r"\bshould i (?:take|study|learn|do|choose|pick)\b", r"\b(?:what|which)(?: \w+){0,2} (?:courses?|class(?:es)?|subjects?)\b", r"\b(?:courses?|class(?:es)?|subjects?) (?:should|do|can|must|to|are|for|would|will|fit|suit|match)\b", r"\bwhat to take\b", r"\btake next\b",
    r"推荐", r"(?:该|应该|要|可以|适合)(?:选|修|学|上)", r"(?:学|修|上)(?:什么|哪)(?!内容)", r"(?:什么|哪些|哪门|哪几门)(?:课|科目)", r"选(?:什么|哪)", r"सुझ", r"बता\S* (?:कि )?(?:कौन|क्या)", r"(?:कौन ?सा|कौन ?से|कौन-से|कौन-सा|क्या) (?:कोर्स|विषय|सब्जेक्ट|क्लास|पढ़|लेना|लूँ|लूं)", r"रिकमेंड",
)
_STRONG = _any(
    r"\bac?ch+[aei] (?:hu|hoon|hun|ho)\w*", r"\bbest (?:at|in)\b", r"सबसे अच्छ", r"잘하(?!면|려면|려고|고싶)", r"잘해(?!서|야|도|보)", r"잘함", r"잘할", r"강점", r"(?<!수)강한", r"(?<!수)강해", r"(?<!수)강함", r"장점", r"적성(?!검사|고사|평가)", r"소질", r"재능", r"자신있", r"(?:나|저|내|제|본인)(?:한테|에게|게|랑|와)?(?:잘)?(?:맞는|어울리)", r"잘맞",
    r"\bgood at\b", r"\bstrengths?\b", r"\bstrong(?:est|er)?\b", r"\bexcel\b", r"\btalent\w*", r"\b(?:suits?|fits?|match(?:es)?|right for) (?:me\b|my (?:\w+ )?(?:strengths?|grades?|record|transcript|skills?|talents?|results?)\b)|\bmy (?:\w+ )?(?:strengths?|grades?|record|skills?)\b.*\b(?:suits?|fits?|match(?:es)?)\b", r"擅长", r"拿手", r"强项", r"优势", r"长处", r"适合我(?!的?(?:时间|课表|安排|日程))", r"我适合", r"अच्छ[ाेी] (?:हूँ|हूं|हु)", r"माहिर", r"मजबूत", r"ताकत", r"मेरे लिए (?:सही|ठीक|बेहतर|अच्छ)",
)
_WEAK = _any(
    r"못하는", r"못해(?!서)", r"약점", r"약한", r"약해", r"취약", r"단점", r"부족한(?:분야|쪽|실력)", r"보완", r"자신없", r"\bweak\w*", r"\bbad at\b", r"\bstruggl\w*", r"\bworst at\b", r"\bkamzor\w*", r"拉胯", r"弱项|弱点", r"短板", r"薄弱", r"劣势", r"(?:比较|很|都|太)(?:差|低|弱)", r"कमज़?ोर", r"कमी",
)
_NOT_STRONG = _any(r"\b(?:not|never|isn'?t|aren'?t|wasn'?t) (?:so |that |very |really |too )?(?:good|strong|great)\b(?: (?:at|in))?", r"不(?:太|是很|怎么|是)?(?:擅长|拿手|强)", r"(?:मजबूत|माहिर|अच्छ[ाेी])\s?नहीं", r"\bac?ch+[aei] nahi\w*")
_AREA = _any(r"분야", r"쪽", r"영역", r"계열", r"파트", r"방면", r"\b(?:areas?|fields?|kinds?|types?|sorts?|part of)\b", r"哪(?:一)?块", r"方面", r"领域", r"方向", r"类", r"क्षेत्र", r"फील्ड", r"तरह", r"एरिया")
# 성적표를 바탕으로 골라 달라는 말. 「내 성적 보고 추천해 줘」
_BY_RECORD = _any(
    r"(?:성적표|성적|점수|기록|평점|내학점|제학점|(?:내|제)?이수(?:한)?과목|들은과목|들은거|강점|약점|장점|적성|잘한(?:과목|거|것)|잘하는(?:과목|거|것|쪽|분야)|못한(?:과목|거|것)|약한(?:과목|거|것|쪽|분야)|수강이력|이수내역)(?:들)?(?:을|를|에|으로|로|이랑|랑|하고|과|와)?(?:좀)?(?:보고|봐서|보면|봤을때|볼때|바탕|기반|기준(?:으로|에맞)|토대|맞(?:춰|는|게|추)|어울리|고려|반영(?:해|하)|참고|따라|살려|살릴|살리|이어|연결|연계|보완|분석|토대)", r"(?:내|제)(?:전공)?(?:성적|학점|평점)(?:으로|이면)(?:다음학기)?(?:들을|들으면|과목|전공|수업|추천|뭐|뭘|어떤|무슨)",
    r"\b(?:based on|given|looking at|look at|according to|considering|from|using|suit|fit|match) (?:my|the) (?:\w+ )?(?:grades?|record|transcript|strengths?|strong|results?|marks?|gpa|performance|weak\w*)", r"(?:根据|按照?|看|结合|参考|基于)我的?(?:成绩|记录|强项|优势|绩点|弱项|成绩单)", r"\bmer[aei] (?:grades?|record|marks?|results?|gpa)\b.*\b(?:dekh\w*|hisa+b|basis)\b", r"मेरे (?:ग्रेड\S*|रिकॉर्ड|नंबर\S*|मार्क्स|रिज़?ल्ट|अंक\S*)(?: के| को)? (?:देख|हिसाब|आधार|अनुसार|मुताबिक)",
)
_CAREERS = _any(r"진로", r"직업", r"직무", r"직군", r"커리어", r"무슨일", r"\b(?:careers?|jobs?|profession)\b", r"职业|工作|就业", r"करियर|कैरियर|नौकरी|जॉब|पेशा")
_PRACTICE = _any(r"실습", r"실기", r"설계", r"\bpractic\w*", r"\bhands[\s-]?on\b", r"\blabs?\b", r"\bdesign\b", r"实践", r"实验", r"动手", r"实操", r"प्रैक्टिकल", r"व्यावहारिक", r"लैब")
_BY_HAND = _any(r"손으로(?:하|만드|짜)", r"직접(?:만드|해보|짜)(?:는|ㄴ)?(?:과목|수업)")
_LECTURE = _any(r"앉아서", r"普通课", r"이론", r"강의(?:식|만|형|듣|로만)", r"(?:시험|필기)만", r"\btheor\w+", r"\blectures?\b", r"\bexams?[\s-]only\b", r"理论", r"讲授|听讲", r"थ्योरी|सैद्धांतिक|लेक्चर")
_ENOUGH = _any(r"충분", r"이걸로(?:돼|되|될)", r"들은걸로(?:돼|되|될)", r"부족", r"\benough\b", r"够", r"足够", r"काफ़?ी")
_PLAIN_CLASS = _any(r"(?:그냥|일반|보통|평범한)(?:강의|수업|과목)", r"시험", r"필기", r"\bexams?\b", r"\btests?\b", r"考试", r"普通", r"परीक्षा|एग्ज़?ाम")
_THEORY = _any(r"이론", r"\btheor\w+", r"理论", r"थ्योरी|सैद्धांतिक")
_BETTER = _any(r"비교", r"\bcompar\w*", r"比较(?!差|低|弱|喜欢|好|强|高|难|想|不|感兴趣)|对比", r"तुलना|मुकाबल", r"잘", r"(?<!수)강[하해한점]", r"낫", r"나아", r"높", r"좋", r"평점", r"성적", r"맞", r"약[하해한점]", r"못", r"\b(?:better|stronger|best|good|higher|weaker|worse|strong|stronger)\b", r"更", r"强", r"擅长", r"高", r"好", r"弱", r"अच्छ", r"बेहतर", r"मजबूत", r"ज़?्?यादा", r"कमज़?ोर")
_AFTER = _any(r"그[담다]음?(?!주|달|날|학기)", r"다음(?:에|으로|엔|은|과목|수업|단계)", r"이어(?:서|지는|들|지)", r"이어듣", r"연계", r"연결", r"후속", r"심화(?!전공)", r"\b(?:next(?! (?:semester|sem|term|year|quarter|spring|fall|winter|summer)\b)|after(?:ward)?s?|follow(?:s|ing|[\s-]?up)?|builds? on|lead to|leads to)\b", r"接下来|之后|后面|后续|下一(?:步|门)|进阶|衔接|के बाद|आगे|अगल[ाेी](?! (?:सेमेस्टर|सेम|टर्म|साल|वर्ष))")
_LIKED = _any(r"잘했", r"잘봤", r"잘받", r"잘나", r"좋았", r"재[밌미]", r"재미있", r"흥미", r"높게", r"[ab](?:\+|0|쁠|플)", r"마음에", r"\b(?:did well|got an? a|aced|liked|loved|enjoyed|good grade|went well)\b", r"喜欢|学得(?:很|还|挺)?(?:好|不错)|成绩(?:很|还|挺)?(?:好|不错)|पसंद|अच्छ[ाेी]")
# 이 답의 일이 아닌 물음: 재수강(다른 답이 있다), 제도, 수업의 내용, 사람, 시험과 자격증, 돈.
_OTHER = _any(
    r"재수강", r"다시(?:들|듣)", r"선수과목|선이수", r"\bprerequisites?\b", r"先修", r"उससे पहले", r"(?:뭐|뭘|무엇을|어떤걸)(?:를)?(?:배우|배워|가르)(?!면|야)", r"\b(?:retak\w*|re-take|take again|repeat\w*|teach(?:es)?|taught)\b", r"重修|重新修|重学|教什么|讲什么|学什么内容", r"दोबारा|दुबारा|फिर से|पढ़ात",
    r"신청(?:방법|기간|언제|어떻게|하는법|은어디)", r"언제까지", r"자격증", r"연봉", r"월급", r"취업률", r"교수님?(?:추천|누구|중에|이누구|은누구|어때|괜찮|이좋|잘가르)", r"(?:어느|무슨|어떤)교수", r"대회", r"콘테스트", r"해커톤", r"동아리", r"대학원", r"어학연수|교환학생|交换生|\bexchange (?:student|program)", r"복수전공", r"부전공", r"융합전공|연계전공|마이크로전공|현장실습|캡스톤|capstone|졸업논문|졸논|면접|역량검사|(?<![가-힣])[가-힣]{0,8}기사(?:자격|시험|준비|따)", r"다음수업(?:준비|시간|때)", r"전과", r"편입", r"학원", r"인강", r"강의평", r"꿀강", r"쉬운", r"널널", r"로드율", r"비교과", r"대외활동", r"스터디", r"유튜브", r"독학", r"부트캠프", r"특강", r"공모전", r"상담", r"인턴", r"장학", r"교재", r"\bbooks?\b", r"教材|本书|什么书|书单", r"किताब", r"튜터링", r"어디(?:서|에서|로)(?:신청|접수|받|배[우울]|하나|하면|해야)", r"책(?:은|이|을)?추천", r"마이크로디그리|(?<![a-z])md(?![a-z])",
    r"\b(?:salary|certificat\w*|professors?|clubs?|tuition|scholarships?|internships?|double major|minor|deadline|how (?:do|can) i (?:register|apply|sign up)|easy|easiest|textbooks?|bootcamps?|graduate school|masters?)\b", r"\b(?:contests?|competitions?|hackathons?)\b", r"\bcounsel\w*", r"咨询|面谈", r"काउंसल", r"比赛|竞赛", r"证书|工资|薪|教授|老师|社团|学费|奖学金|实习|双(?:专业|学位)|辅修|转专业|截止|怎么(?:申请|报名)|容易|水课|研究生|课外", r"सैलरी|सर्टिफिकेट|प्रोफेसर|क्लब|फीस|स्कॉलरशिप|इंटर्नशिप|माइनर|आसान|मास्टर",
)
_SOMEONE_ELSE = _any(r"(?:^|[^가-힣])(?:내|제|우리)(?:친구|동생|형|누나|언니|오빠|룸메|후배|선배)(?!말|얘기|추천)", r"친구(?:가|는|의|한테|에게)", r"선배(?:가|는|의)", r"후배(?:가|는|의|한테|에게)", r"동생(?:이|은|의)", r"(?:다른|보통|대부분)(?:의)?(?:사람|학생|애)", r"(?:아들|딸|조카|남편|아내)(?:이|가|은|는|의|한테|에게)", r"\b(?:a|an|my|one of my) (?:\w+ )?(?:friends?|roommates?|brother|sister|classmates?|cousin|son|daughter|child|kid|niece|nephew|seniors?|juniors?)\b(?! (?:says|said|told|thinks|tells))", r"我(?:的|有)?(?:一?个)?(?:朋友|室友|同学|学长|学姐|弟|妹|哥|姐|儿子|女儿|孩子)(?!说|觉得)", r"मेर[ाेी] (?:\S+ )?(?:दोस्त|भाई|बहन|सीनियर|जूनियर|रूममेट|बेट[ाेी])", r"\bmer[aei] (?:dost|bhai|behen|behan|beta|beti|roommate)\b")
# 과목이 아니라 밥, 기숙사, 학교 자체를 말한 글. 하고 싶은 일과 들을 과목을 함께 말했으면 여기 들지 않는다.
_ELSEWHERE = _any(
    r"학식", r"식당", r"메뉴", r"식단", r"반찬", r"돈[까가]스", r"기숙사", r"생활관", r"와이파이", r"(?:우리|이|저희)학교(?:는|가|의|랑)", r"금오공대(?:는|가|의)",
    r"\b(?:cafeterias?|canteen|foods?|meals?|menus?|lunch|dinner|breakfast|dorms?|dormitor\w*|wi-?fi|campus|hostel|(?:this|our|the) (?:university|school|college)|cricket)\b", r"食堂|菜单|哪类菜|什么菜|好吃|宿舍|学校(?:在|的|是|有)", r"कैंटीन|हॉस्टल|विश्वविद्यालय|यूनिवर्सिटी|कैंपस|(?<!\S)(?:खान[ाेी]|मेस)(?!\S)",
)
# 분야가 아니라 가장 잘하거나 못한 과목 하나를 물은 글
_ONE_COURSE = _any(r"\b(?:which|what) (?:\w+ ){0,2}(?:class|course|subject)(?:es|s)? (?:am|was|were|did|do|have) i\b(?=.*\b(?:best|worst|lowest|highest|good|bad)\b)", r"(?:哪|什么)(?:一|些|几)?(?:门|个)?(?:课|科目)(?:程)?我?(?:最|考得|学得)")


# 「요약해 줘」의 약해, 「휴강한 수업」의 강한, 「수강신청 못해?」의 못해처럼 잘하고 못한다는 말이 아닌 것
_NOT_SKILL = _any(
    r"[요예계제협조절]약(?=[하한해])", r"[수개휴폐종청건보]강(?=[하한해함])", r"(?:신청|졸업|등록|수강|이수|입학|복학|휴학|참여|출석|참석|접수|제출|선택)(?:을|를|도|은|는)?\s?(?:아예|더|전혀)?\s?못[하해]",
)


def _plain(message: str) -> tuple[str, str]:
    """(띄어쓰기를 지운 글, 그대로 둔 글). 한국어와 중국어의 표는 앞의 글에서, 영어와 힌디어의 표는 뒤의 글에서 맞는다."""
    text = " ".join(normalize("NFC", normalize("NFKC", message)).translate(TRADITIONAL).casefold().split())
    return _NOT_SKILL.sub("", re.sub(r"\s+", "", text)), _NOT_SKILL.sub("", text)


# 강점과 약점이 학생의 것이 아닌 글. 「휴학의 단점이 뭐야?」, 「컴퓨터공학과 강점이 뭐야?」
_THEIR_TRAIT = _any(
    r"(?:휴학|복학|자퇴|전과|편입|계절학기|계절수업|조기졸업|졸업유예|전공|학과|공학과|학부|트랙|학교|대학|공대|제도|장학금|교환학생|재수강|프로그램|수강신청|온라인강의|인강|대면수업|취업|대학원|군휴학|현장실습|인턴)(?:하면|하는것|가면|으로|의|은|는|이|가|을|를)*(?:장점|단점|강점|약점)",
    r"(?:학교|학과|공학과|학부|대학|공대)(?:은|는|이|가)?\S{0,6}(?:분야|쪽|과목)(?:이|가)?(?:제일|가장)?(?:강|약|유명)",
)
# 아이오에게 아이오의 일을 물은 글. 「너 뭐 잘해?」
_TO_YOU = re.compile(r"(?<![가-힣])(?:너|넌|너는|너도|너의|네가|니가|당신은?|아이오[는의가야]?|테크모[는의가야]?)(?![가-힣])|\byou\b|你|\b(?:tum|aap)\b|(?<!\S)(?:तुम|आप)(?!\S)")
# 과목이 아닌 것을 못하거나 골라 달라는 글. 분야나 일의 이름이 있으면 여기 들지 않는다(「게임 회사 가고 싶은데 뭐 들어야 해?」).
_NOT_A_COURSE = _any(
    r"한국어|한국말|영어(?!로)|발표|스트레스|건강|친구사귀|인간관계|체력|학교생활|대학생활|프로그램|활동|봉사|멘토링|멘토|회사|기업|어학연수|교환학생|유학|공부법",
    r"\b(?:korean|stress\w*|anxi\w*|health|friends|sleep|extracurricular\w*|activit\w*|volunteer\w*|mentor\w*|compan(?:y|ies)|exchange|study abroad)\b|(?<!in )\benglish\b",
    r"韩语|韩国语|英语|压力|活动|志愿|交换生|公司|社交", r"कोरियन|अंग्रेज़?ी|इंग्लिश|तनाव|गतिविधि|एक्टिविटी|कंपनी|वॉलंटियर",
)
# 이론과 실습을 말했지만 본인의 성적이 아니라 수업이 어떻게 다른지 물은 글
_ABOUT_CLASSES = _any(r"평가(?:방법|방식|기준)?", r"1학점", r"\d+시간", r"달라", r"뭐가달", r"\b(?:in general|usually|generally|difference between)\b")
# 「프론트 말고 백엔드」, 「게임은 싫고」, 「not web development」처럼 하지 않겠다고 한 일
_REJECTED_AFTER = re.compile(r"(?:\s*(?:개발자?|쪽|분야|계열|직무|엔드))*(?:은|는|이|가|을|를|보다는|보단|에는|엔|에)?\s*(?:말고|싫|관심\s?없|아니라|아니고|보다|빼고|제외|안\s?(?:하|맞|좋)|포기|별로|재미\s?없|대신|그만|에서\s?(?=\S+(?:으로|로)\s?(?:바꾸|바꿨|옮|전향))|没兴趣|不感兴趣|放弃|(?:में |पसंद )?नहीं|nahi\w*|के अलावा|ke ala?wa|छोड़कर|chhod\w*)", re.IGNORECASE)
_REJECTED_BEFORE = re.compile(r"(?:\b(?:besides|except(?: for)?|apart from|aside from|excluding)|除了?|除去|\bnot(?: (?:an?|the|into|in|interested in|really))?|\b(?:don'?t|do not|didn'?t) (?:\w+ ){0,3}|\binstead of|\brather than|\bother than|\bgave up(?: on)?|\bgiv(?:e|ing) up(?: on)?|放弃(?:了)?|不(?:想|喜欢|是|要|做|学|当|搞)+(?:做|学|当|搞)?)\s*$")


def _named(words: re.Pattern, tight: str, spaced: str) -> bool:
    """그 일을 말했는지. 하지 않겠다고만 했으면 아니다."""
    return any(
        not (_REJECTED_AFTER.match(text, found.end()) or _REJECTED_BEFORE.search(text[:found.start()]))
        for text in (tight, spaced) for found in words.finditer(text) if text is spaced or re.search(r"[가-힣\u4e00-\u9fff]", found[0])   # 띄어 쓰는 영어와 힌디어는 그대로 둔 글에서만 본다.
    )


def _beside(found: str, tight: str, spaced: str, pattern: re.Pattern) -> bool:
    """분야 이름 바로 곁에 잘하거나 못한다는 말이 있는지. 「수학이 약한데」, 「bad at math」. 「수학은 잘하는데 내가 약한 분야는?」의 수학은 약한 것이 아니다."""
    name, said = f"(?:{_LOOSE_FIELDS[found].pattern})", f"(?:{pattern.pattern})"
    gap = r"(?:\s?(?:과목들?|쪽|분야|계열|수업|관련|성적|점수|실력|기초|공부|基础|成绩|方面|grades?|skills?))?(?:이|은|는|을|를|가|도|에|만)?(?:\s?(?:제일|가장|너무|좀|많이|진짜|특히|유독|아주|더|잘|is|are|was|很|比较|太|का|की|में|से|मुझे))*\s?"
    return any(re.search(shape, text, re.IGNORECASE) for text in (tight, spaced) for shape in (name + gap + said + r"(?!\s?(?:분야|영역|쪽|파트))", said + r"\s?(?:\s(?:in|at|with|on|my|the))*\s" + name))


def _says_strong(tight: str, spaced: str) -> bool:
    """잘한다는 말이 있는지. 「不擅长」이나 「not good at」에 든 것은 세지 않는다."""
    return any(_STRONG.search(_NOT_STRONG.sub(" ", text)) for text in (tight, spaced))


_THEN_WHAT = re.compile(r"(?:들었|끝냈|마쳤|이수했|들음|끝냄)\S*\s+(?:그\s?)?(?:다음|담)(?:은|엔|에는|으론|으로는)?(?:요)?\s*[?？!~]*\s*$")   # 「자구 끝냈음 담은?」


def _own_field(spaced: str) -> str | None:
    """「나 데베쪽 어때」, 「네트워크 관련 과목들 성적 괜찮은 편인가요?」의 분야. 내 것이나 성적이라고 한 글만 본다."""
    found = [
        name for name, words in _LOOSE_FIELDS.items()
        if re.search(rf"(?:{words.pattern})\s?(?:관련\s?)?(?:과목들|수업들|쪽|분야|계열)(?:은|는|이|가|의)?\s?(?:(?:내\s?)?(?:성적|점수|평점|실력)(?:은|는|이|가)?\s?)?(?:좀\s?)?(?:어때|어떤가|어떤\s?편|어떰|괜찮은?\s?(?:편|가|건)|어느\s?정도)", spaced, re.IGNORECASE)
    ]
    return found[0] if len(found) == 1 and len(spaced) <= 40 and re.search(r"(?:^|\s)(?:나|내|난|제|저|전|제가|내가)(?:는|의)?\s|성적|점수|평점|실력", spaced) else None


def asks_own_field(message: str) -> bool:
    return _own_field(_plain(message)[1]) is not None


def read_advice(message: str) -> Advice | None:
    """잘하는 분야나 그에 맞는 과목을 물은 글이면 무엇을 물었는지, 아니면 None."""
    tight, spaced = _plain(message)
    letters = tight if re.search(r"[가-힣\u4e00-\u9fff]", tight) else spaced

    def has(pattern: re.Pattern) -> bool:
        return bool(pattern.search(letters) or pattern.search(spaced))

    if has(_OTHER) or has(_SOMEONE_ELSE) or has(_OTHERS) and not _ME.search(spaced) or has(_ONE_COURSE) or has(_COURSE_BY_COURSE) or has(_THEIR_TRAIT) or _TO_YOU.search(spaced) and not _ME.search(spaced):
        return None
    codes = find_courses(message)[0]
    if own := _own_field(spaced):
        return Advice("field", (own,), True)
    if codes and _THEN_WHAT.search(spaced):
        return Advice("after", tuple(codes), True)
    courses = has(_COURSES)
    goals = tuple(name for name, words in _GOAL_WORDS.items() if _named(words, tight, spaced))
    if has(_ELSEWHERE) and not (goals and courses):
        return None
    fields = tuple(name for name, words in _FIELD_WORDS.items() if has(words))
    if has(_ANOTHER_RECORD) or not goals and not fields and has(_NOT_A_COURSE):
        return None
    # 「프로그래밍 과목이랑 이론 과목 중에」의 이론 과목은 수학이 아니라 이론만 있는 수업이다. 「수학 이론」이라고 했으면 수학이다.
    if (has(_PRACTICE) or has(_BY_HAND) or has(_FIELD_WORDS["programming"]) and _THEORY.search(letters) and "math" not in fields) and has(_LECTURE) and has(_BETTER) and not codes and not has(_ABOUT_CLASSES):
        return Advice("practice", courses=courses)
    both_weak = (has(_WEAK) or has(_NOT_STRONG)) and bool(re.search(r"둘다|모두|\bboth\b|都|दोनों", letters))   # 「수학이랑 코딩 둘 다 약한데」는 견준 말이 아니다.
    if len(fields) > 1 and courses and has(_WEAK) and not codes and (one := _one_field(tight, spaced, True)) and not _beside(one, tight, spaced, _STRONG):
        return Advice("field", (one,), True)   # 「코딩은 잘하는데 수학이 약해. 뭐 들어야 해?」
    # 인공지능은 분야 이름이면서 과목 이름이다.
    if len(fields) > 1 and has(_BETTER) and not both_weak and (not codes or set(codes) == {"GA3012"} and "ai_media" in fields) and re.search(r"중에?|보다|이랑|랑|하고|와|과|\b(?:or|than|and|vs|ya)\b|还是|和|跟|比(?!较)|या|से|और", letters) and (has(_STRONG) or has(_WEAK) or re.search(r"더|비교|나아|(?<!get )better|stronger|higher|compar|更|比较(?!差|低|弱|喜欢)|对比|哪个|बेहतर|ज़?्?यादा|तुलना", letters)):
        return Advice("compare", fields, courses)
    if goals and courses and has(_AIM):
        return Advice("goal", goals, True, enough=has(_ENOUGH))
    if codes and has(_AFTER) and (courses or has(_LIKED)) and not has(_BY_RECORD):
        return Advice("after", tuple(codes), True)
    by_record, strong, weak = has(_BY_RECORD), _says_strong(tight, spaced), has(_WEAK) or has(_NOT_STRONG)
    if codes:
        return None
    if strong and not weak and len(fields) > 1 and has(_LOOSE_WEAK):
        return None   # 「수학은 잘하는데 프로그래밍이 부족해」: 어느 쪽을 물었는지 AI에게 묻는다.
    if (weak or strong) and (one := _one_field(tight, spaced, weak) or weak and _one_field(tight, spaced, weak, loose=True)):
        return Advice("field", (one,), True) if has(_AREA) or courses or by_record else None
    if weak and not strong and (has(_AREA) or courses or by_record):
        return Advice("weakness", courses=courses)
    if strong and (has(_AREA) or courses or by_record or weak or has(_CAREERS) or _WHAT_AM_I.search(letters) or _WHAT_AM_I.search(spaced)):
        return Advice("strength", courses=courses, careers=has(_CAREERS))
    if weak and (_WHAT_AM_I.search(letters) or _WHAT_AM_I.search(spaced)):
        return Advice("weakness", courses=courses)
    return Advice("strength", courses=True) if by_record and courses else None


# 뜻이 넓은 낱말. 낱말표만으로 가릴 때는 쓰지 않고, AI에게 물어볼 글을 고르거나 AI가 과목 추천이라고 한 글에서 분야의 이름을 찾을 때만 쓴다.
_LOOSE_GOALS: dict[str, re.Pattern] = _GOAL_WORDS | {
    "cloud": _any(_GOAL_WORDS["cloud"].pattern, r"쿠버", r"도커", r"docker", r"kubernetes"),
    "embedded": _any(_GOAL_WORDS["embedded"].pattern, r"임베", r"로봇", r"\brobot\w*", r"机器人", r"रोबोट"),
    "game": _any(_GOAL_WORDS["game"].pattern, r"겜"),
    "frontend": _any(_GOAL_WORDS["frontend"].pattern, r"웹화면", r"(?<![a-z])u[ix](?![a-z])", r"网站|网页", r"\bwebsites?\b", r"वेबसाइट"),
    "data": _any(_GOAL_WORDS["data"].pattern, r"데이터(?!베이스|공학)", r"\bdata\b(?! (?:base|struct\w*|engineering))", r"数据(?!库|结构|工程)", r"डेटा"),
    "app": _any(_GOAL_WORDS["app"].pattern, r"앱", r"어플", r"안드로이드", r"安卓", r"(?<![a-z])ios(?![a-z])", r"\bandroid\b", r"(?<![a-z])apps?(?![a-z])", r"ऐप"),
    "ai": _any(_GOAL_WORDS["ai"].pattern, r"(?<![a-z])ml(?![a-z])", r"(?<![a-z])llm"),
}
_LOOSE_FIELDS: dict[str, re.Pattern] = _FIELD_WORDS | {
    "programming": _any(_FIELD_WORDS["programming"].pattern, r"写代码|代码类|敲代码", r"플머", r"프로그[래레]밍", r"\bpro?gr?am+(?:ing)\b", r"코드", r"소프트웨어(?!프로젝트|공학)", r"\bsoftware\b", r"软件(?!项目|工程)"),
    "system": _any(_FIELD_WORDS["system"].pattern, r"네트(?:워크|웤|웍)", r"보안", r"\bnetwork(?:s|ing)?\b", r"\bsecurity\b", r"网络", r"安全", r"ने़?टवर्क"),
    "ai_media": _any(_FIELD_WORDS["ai_media"].pattern, _LOOSE_GOALS["data"].pattern, r"그래픽", r"\bgraphics?\b", r"图形"),
    "web_app": _any(_FIELD_WORDS["web_app"].pattern, r"데이터베이스", r"데베(?!스)", r"디비", r"\bdatabases?\b", r"数据库", r"डेटाबेस"),
    "project": _any(_FIELD_WORDS["project"].pattern, r"플젝"),
}
_LOOSE_WEAK = _any(
    _WEAK.pattern, r"깎아", r"떨어지", r"발목", r"구멍", r"딸[리려린]", r"망[하했한]", r"못하", r"못했", r"못한", r"못나", r"어려[워운]", r"어렵", r"자신\s?없", r"자신이\s?없", r"안\s?좋", r"안\s?나[와오]", r"부족", r"메[꾸우워]", r"약(?:해|하|한)", r"낮", r"바닥", r"늘리", r"키우", r"올리", r"따라잡",
    r"\b(?:mess|gaps?|behind|worst|bad|low|lowest|poor|improve\w*|catch up|fix|fail\w*|suck\w*)\b", r"拉胯", r"差", r"补", r"难", r"不(?:太)?(?:行|好)", r"提高", r"低", r"ख़?राब", r"सुधार", r"कम (?:आ|हैं|है)", r"\b(?:kamzor|kam|improve|kharab)\b",
)
_LOOSE_PRACTICE = _any(_PRACTICE.pattern, r"손으로", r"만드는(?:과목|수업)", r"직접", r"(?:프로젝트|팀플).*(?:강의만|강의식|이론|시험만|그냥강의)", r"设计类", r"\blabs?\b", r"\bprojects?\b.*\b(?:lectures?|exams?)\b", r"做项目")


_HOW_IS_IT = _any(
    r"어느정도", r"상태", r"어때", r"어떰", r"어떤편", r"어땠", r"얼마나(?:했|들|해|잘)", r"(?:남은|안들은)(?:과목|거|건|것|수업)", r"괜찮",
    r"\bhow (?:am i|did i|good|bad|well|have i|are my|is my)\b", r"\bhow'?s my\b", r"\bwhat'?s left\b", r"怎么样", r"如何", r"还剩", r"कैसा|कैसी|कैसे", r"बचे", r"\bkais[aei]\b", r"\bha+l\b",
)
_VERSUS = _any(r"비교", r"vs", r"둘중", r"중에", r"보다", r"아니면", r"\b(?:or|versus|than|compared?)\b", r"还是", r"哪个", r"比", r"या", r"\bya\b")
# 잘하고 못한 것을 말하는 여러 말. 글을 고를 때만 쓴다.
_LOOSE_GOOD = _any(
    r"장단점|강약점", r"궁합", r"제격", r"长处|长项", r"센(?:거|건|지|편|쪽|데)", r"먹히", r"잘(?:나온|나와|받|봤|한|했|하|되)", r"잘(?:맞|풀)", r"점수(?:가|는)?(?:잘|안|못|좋)", r"승자", r"이기", r"체질", r"[파타]냐", r"\b(?:decent|well|strong\w*|double down|plays? to|knack|suited)\b", r"学得好", r"强", r"अच्छ", r"\bac?ch+[aei]\b", r"\bstrengths?\b", r"सही रह|ठीक रह", r"\b(?:sahi|theek|thik) rah\w*",
)
_LOOSE_BAD = _any(
    r"까먹", r"부실", r"안(?:나온|나오|나와|좋)", r"조[진졌져]", r"말아먹", r"헤매", r"뒤처", r"꼴찌", r"\b(?:drag\w*|holes?|wrecked|bomb\w*|rough|weak\w*|worse)\b", r"拖", r"弱", r"薄", r"\bkamzor\w*",
)
_LOOSE_AIM = _any(r"희망", r"쓸모", r"बन(?:ना|ने|ानी|ाने|ाना)", r"जाने", r"\b(?:banna|banne|banna?|bannaa|jana|jaana|karna|kaafi|kafi)\b", r"노리", r"하려", r"되려", r"하면", r"직무", r"\b(?:after graduat\w*|graduating|thinking|going)\b", r"以后|毕业", r"बाद")
_LOOSE_AFTER = _any(_AFTER.pattern, r"이어져", r"듣고나", r"[그담]담", r"다음", r"넘어가", r"더나가", r"끝냈", r"뗐", r"\b(?:where do i go|finished|done with)\b", r"\bbaad\b", r"修完|上完|学完")
# 어느 쪽인지 묻거나 맞는 것을 골라 달라는 말
_SIDE = _any(r"동네", r"어디(?:가|에서|에|서|야|냐|로|임|지)", r"뭐가(?:제일|가장|젤)", r"부분", r"체질", r"어울리", r"골라", r"\b(?:sides?|part|what am i|where (?:exactly )?am i|what i(?:'?m| already| do|'?ve)?)\b", r"哪里|哪儿|哪边", r"कहाँ|कहां", r"तरफ़?", r"लाइन", r"चीज़?", r"\btopics?\b", r"\b(?:cheez|kis|jis\w*)\b")

# 「전공필수는 다 들었는데 내가 잘하는 분야 과목 추천해 줘」: 다른 기록을 함께 말했어도 과목 추천을 물은 것이 또렷한 말
_MY_SIDE = _any(r"(?:잘하는|못하는|약한|강한|자신있는|자신없는|취약한)(?:분야|쪽|영역|계열|방면)", r"(?:내|제)(?:성적|점수|강점|적성)에(?:맞는|맞춰|어울리는)(?!장학)", r"(?:擅长|薄弱|弱|强)的?(?:方面|领域|方向)", r"\b(?:strong|weak|strongest|weakest|best|worst) (?:areas?|fields?|sides?)\b")
# 「내 성적 제일 좋은 분야」, 「나는 어떤 진로가 맞아?」
_TOP = _any(r"높", r"좋은", r"좋아", r"나은", r"나아", r"\b(?:best|highest|top|better)\b", r"最(?:高|好|强)|更好", r"सबसे (?:ज़?्?यादा|ऊँच\S*|ऊंच\S*|अच्छ\S*)", r"\bsabse (?:zy?ada|ach+[aei])\b")
_SUITS = _any(r"(?<![게거])(?<![게거]\s)(?<!것이)(?<!것이\s)맞", r"어울[리려릴]", r"\b(?:suit\w*|fit|fits|right for)\b", r"适合", r"सही|ठीक|उपयुक्त", r"\b(?:sahi|theek)\b")
_LOOSE_JOB = _any(r"개발자", r"엔지니어", r"무슨일", r"어떤일", r"\b(?:engineer|developer)\b", r"工程师|开发者", r"इंजीनियर|डेवलपर")
_LOOSE_COURSES = _any(r"전선", r"전공선택", r"(?:보강|보완)(?:되는|할|하는)(?:과목|수업)", r"추[천쳔]", r"집어(?:줘|주)", r"啥课|(?:选|修|学|上)啥", r"\belectives?\b", r"\bsign up for\b", r"कोर्स", r"\bcourses?\b", r"\bkaun\s?(?:se|sa|si)\b", r"\bkya (?:lu|lun|loon|le|lena|padhu|padhna)\b")
# 무슨 일을 하고 싶다는 말. 그 일의 과목 목록이 없어도(「I want to build chips」) 없다고 답하려면 알아봐야 한다.
_WANTS = _any(r"되려면", r"되(?:고|려고)싶", r"(?:쪽|분야)(?:로|에)?(?:가려면|일하)", r"\bwant to (?:be|become|build|design|make|do|work)\b", r"\b(?:become an?|career in|job in|work in|get into)\b", r"想(?:当|做|成为|从事)", r"बन(?:ना|ने)")
_MINE = _any(r"(?:내|제|나의|저의)(?:가)?(?:장단점|강약점)", r"\bmeri (?:strengths?|kamzori|weakness\w*|taa?kat)\b", r"\bmy (?:strengths?|weakness\w*)\b", r"मेरी (?:ताकत|कमज़?ोरी)")

# 친구나 룸메이트의 일만 말한 글. 「친구가 나보고 데이터 쪽이 낫다는데」처럼 본인도 말했으면 본인의 일이다.
_OTHERS = _any(_SOMEONE_ELSE.pattern, r"(?:룸메|친구|남친|여친|동생|오빠|언니|누나|사촌)(?:이|가|는|은|의|한테|도)", r"\bmy (?:gf|bf|girlfriend|boyfriend|cousin|sis|bro)\b", r"(?:室友|朋友|同学|女朋友|男朋友)(?!说|觉得)")
_ME = _any(r"(?:^|[^가-힣])(?:나|난|나는|나도|내가|나보고|나한테|저|저는|제가|저한테|(?:내|제)(?!\s?(?:친구|동생|형|누나|언니|오빠|룸메|후배|선배)))(?![가-힣])", r"\b(?:i|me|i'?m)\b", r"我(?!(?:的|有)?(?:一?个)?(?:朋友|室友|同学|女朋友|男朋友|弟|妹|哥|姐|儿子|女儿|孩子))", r"मैं|मुझ", r"\b(?:main|mai|mujhe)\b")

# 이름을 댄 분야도 일도 없이 이런 말이 있으면 다른 기록을 물은 글이다. 「취업계 내기 전에 묻는데 내 쪽에 발목 잡을 만한 거 있니」
_ANOTHER_RECORD = _any(
    r"재수강", r"졸업(?!\s*(?:하긴|전에|하기\s*전|하고|하면|후|한\s*뒤|한\s*다음))", r"취업계", r"현장실습", r"(?:기본|심화)전공", r"전공필수", r"전필", r"교양", r"몇과목(?:까지|들을|더|이나)", r"과목(?:이|은|을)?(?:총|모두|다)?몇개", r"(?:내가|제가|지금까지|여태)들은(?:과목|수업|거|것)(?:들)?(?:이|은)?(?:다|전부|모두)?(?:뭐|뭔|보여|알려|목록)", r"(?:남은|부족한|모자란|안들은)(?:필수|과목)", r"필수과목", r"꼭들어야", r"부족한부분채[우워]", r"(?<![a-z+])f(?![a-z])", r"(?:몇|남은|부족한|모자란|이수|총|전공)학점", r"학점(?:이|은|을)?(?:몇|얼마|남|부족|모자|채[우웠워])", r"(?:어느|무슨|몇)학기", r"학기(?:가|는|이|은)?(?:어디|언제|뭐|어느|였)",
    r"\b(?:retak\w*|graduat(?:e|ion) (?:requirements?|status)|advanced major|basic major|required (?:major )?(?:courses?|class(?:es)?)|credits?|(?:which|what) (?:semester|term))\b", r"\bhow many (?:\w+ )?(?:courses?|class(?:es)?)\b|\b(?:still need|need to graduate|(?:courses?|class(?:es)?|subjects?) (?:\w+ ){0,3}(?:left|missing|remaining)|(?:left|missing|remaining) (?:courses?|class(?:es)?))\b", r"重修|必修|通识|学分|哪(?:个|一)?学期|毕业(?:要求|条件|资格)|才能毕业|还差|还要修", r"दोबारा|अनिवार्य|क्रेडिट|किस सेमेस्टर|ग्रेजुएशन के लिए|बाकी",
)
# 분야가 아니라 과목을 하나씩 꼽아 달라는 말. 「Which classes dragged my average down?」
_COURSE_BY_COURSE = _any(
    r"(?:제일|가장|젤|잴)(?:잘한|잘본|잘받은|잘나온|높은|좋은)과목(?:이|은|을)?(?:뭐|뭔|딱|하나|어떤|어느|알려)",
    r"(?:깎아먹|말아먹|망친|망한|낮은|낮게나온|못본|못받은|안나온|조진)\S{0,3}(?:과목|수업)(?:이|은|들)?(?:뭐|뭔|어떤|어느|하나|알려|이름)", r"\bwhich (?:\w+ )?(?:class(?:es)?|courses?|subjects?) (?:drag\w*|pull\w*|hurt\w*|lower\w*|brought|did i|have i|was|were|are my)\b", r"哪(?:些|几|一)?门?课(?:的)?(?:成绩|分数|绩点|拖|最)",
)


_MY_GRADES = re.compile(r"\bmy (?:own )?(?:marks?|grades?|records?|transcripts?|scores?|results?|courses?|class(?:es)?|strengths?|weak\w*)\b", re.IGNORECASE)
_STILL_MISSING = _any(r"(?:부족한|모자란|빠진)(?:거|것|게|점|부분)")   # 「졸업 되는 상태인가요? 부족한 거 있으면 알려 줘」
# 「A+ 몇 개야?」, 「내가 잘한 과목 하나만」, 「평점이 얼마나 깎였어?」: 과목 하나하나나 평점을 물은 글
_ONE_BY_ONE = _any(
    r"[a-d][+0]?(?:는|은|가|이)?몇개", r"과목(?:좀)?하나", r"범인", r"(?:좋은|높은|낮은|나쁜)순", r"평점(?:이|은|도)?(?:얼마|몇)", r"\bcategor(?:y|ies)\b",
    r"(?:基础|深化|基本)专业", r"(?:एडवांस्ड|बेसिक) मेजर", r"उससे पहले वाले",
)


# 성적을 보고 골라 달라고 또렷이 말한 글. AI가 규정을 물은 글이라고 해도 이 말을 따른다.
_PICK = _any(r"추천", r"골라(?:줘|주|봐)", r"찍어(?:줘|주)", r"\brecommend\w*", r"\bsuggest\w*", r"\bpick\b", r"推荐", r"सुझ|रिकमेंड", r"\bsuggest karo\b")
# 「운영체제 들으려면 뭐 먼저 들어야 해?」는 과목 하나의 선수과목을 물은 글이다.
_BEFORE = _any(r"\bbefore (?:it|that)\b", r"들으려면", r"선수과목", r"선이수", r"\bprerequisites?\b", r"先修", r"(?:उससे|से) पहले")
_WHICH_FIRST = _any(r"중에\S{0,6}먼저", r"उससे पहले")
_THIS_FIRST = _any(r"먼저(?:들어야|듣|들을)")   # 「머신러닝 들으려면 선형대수 먼저 들어야 하나요?」


def sides_named(message: str) -> set[str]:
    """글에서 이름을 댄 분야와 진로. 「보안」은 분야 이름이면서 진로 이름이지만 한 번만 센다."""
    sides = set()
    for text in _plain(message):
        end, group = -1, []
        spots = sorted((found.start(), found.end(), order, name) for order, table in enumerate((_LOOSE_FIELDS, _LOOSE_GOALS)) for name, words in table.items() for found in words.finditer(text))
        for start, stop, order, name in [*spots, (len(text) + 1, 0, 0, "")]:
            if start >= end and group:
                sides.add(min(group)[1])
                group = []
            group.append((order, name))
            end = max(end, stop)
    return sides


def names_a_field(message: str) -> bool:
    """「웹 쪽 성적」처럼 분야나 하고 싶은 일의 이름이 있는지."""
    return any(words.search(text) for text in _plain(message) for words in (*_LOOSE_FIELDS.values(), *_LOOSE_GOALS.values()))


# 「자구 들엇는데 그담 뭐들어」. 「알고리즘 A+인데 다음에 조교 할 수 있어?」에는 무엇을 들을지 묻는 말이 없다.
_WHAT_NEXT = _any(r"(?:뭐|뭘|머|무슨|어떤)\S{0,3}(?:들|듣)", r"\b(?:what|which)\b[^?]*\b(?:take|course|class|subject)", r"(?:什么|哪).{0,3}课", r"(?:क्या|कौन).{0,14}(?:लूँ|लेना|कोर्स)")


def plainly_advice(message: str) -> bool:
    """「내 성적 보고 전공선택 몇 개만 골라 줘」처럼 무엇을 보고 골라 달라는지까지 적었거나, 「자구 들었는데 그담 뭐 들어」처럼 들은 과목의 이름을 대고 다음을 물은 글인지."""
    tight, spaced = _plain(message)
    return (found := read_advice(message)) is not None and (bool(_own_field(spaced) or _THEN_WHAT.search(spaced)) or found.kind == "after" and bool(found.names) and bool(_WHAT_NEXT.search(tight) or _WHAT_NEXT.search(spaced)) or all(pattern.search(tight) or pattern.search(spaced) for pattern in (_BY_RECORD, _PICK)))


def rules_out_advice(message: str) -> bool:
    """과목 추천일 리 없는 글인지. 학기, 학점 수, 과목 하나, 친구의 일을 물은 글이다."""
    tight, spaced = _plain(message)

    def has(pattern: re.Pattern) -> bool:
        return bool(pattern.search(tight) or pattern.search(spaced))

    if has(_OTHERS) and not _ME.search(spaced) or has(_THEIR_TRAIT) or _TO_YOU.search(spaced) and not _ME.search(spaced) and not _MY_GRADES.search(spaced) or has(_COURSE_BY_COURSE) or has(_ONE_BY_ONE):
        return True
    named, aimed = any(has(words) for words in _LOOSE_FIELDS.values()), any(has(words) for words in _LOOSE_GOALS.values())
    if (has(_WHICH_FIRST) or has(_BEFORE) and not aimed or has(_THIS_FIRST) and not re.search(r"뭐|뭘|무엇|무슨|어떤", tight)) and find_courses(message)[0]:
        return True
    return (has(_ANOTHER_RECORD) or has(_STILL_MISSING)) and not (has(_LOOSE_PRACTICE) and has(_LECTURE)) and not named and not aimed and not has(_WANTS) and not has(_LOOSE_JOB) or has(_ELSEWHERE) and not (aimed and has(_COURSES))


def could_be_advice(message: str) -> bool:
    """AI에게 과목 추천을 물은 글인지 물어볼 만한지. 아는 말이 없어도 묻는다. 모르는 말이라서 놓치는 것보다 한 번 더 묻는 편이 낫다."""
    return hints_advice(message) or not rules_out_advice(message)


def hints_advice(message: str) -> bool:
    """과목 추천을 물은 글에 나오는 말이 있는지. 넉넉하게 고르고, 아닌 것은 AI가 걸러 낸다(advice_sorter.py)."""
    tight, spaced = _plain(message)

    def has(pattern: re.Pattern) -> bool:
        return bool(pattern.search(tight) or pattern.search(spaced))

    if has(_OTHERS) and not _ME.search(spaced):
        return False
    good_or_bad = any(map(has, (_STRONG, _NOT_STRONG, _LOOSE_GOOD, _LOOSE_WEAK, _LOOSE_BAD, _LIKED, _BY_RECORD)))
    named, aimed = sum(has(words) for words in _LOOSE_FIELDS.values()), any(has(words) for words in _LOOSE_GOALS.values())
    if read_advice(message):
        return True
    if has(_THEIR_TRAIT) or _TO_YOU.search(spaced) and not _ME.search(spaced):
        return False
    if has(_WHICH_FIRST) or (has(_BEFORE) and not aimed or has(_THIS_FIRST) and not re.search(r"뭐|뭘|무엇|무슨|어떤", tight)) and find_courses(message)[0]:
        return False
    if has(_MY_SIDE):
        return True
    if has(_ANOTHER_RECORD) and not named and not aimed or has(_COURSE_BY_COURSE) or has(_ELSEWHERE) and not (aimed and has(_COURSES)):
        return False
    return bool(
        good_or_bad and (has(_COURSES) or has(_LOOSE_COURSES) or has(_AREA) or has(_SIDE) or named or has(_MINE))
        or (has(_LOOSE_PRACTICE) or has(_LECTURE)) and (good_or_bad or has(_BETTER) or has(_LOOSE_PRACTICE) and has(_LECTURE))
        or named > 1 and (has(_BETTER) or has(_VERSUS))
        or named and (has(_AREA) or has(_HOW_IS_IT))
        or aimed and (has(_AIM) or has(_LOOSE_AIM) or has(_COURSES) or has(_LOOSE_COURSES))
        or has(_WANTS) and has(_COURSES)
        or has(_WHAT_AM_I) or (good_or_bad or has(_SUITS)) and (has(_CAREERS) or has(_LOOSE_JOB))
        or has(_TOP) and has(_AREA)
        or named and has(_COURSES) and (not find_courses(message)[0] or any(re.search(f"(?:{words.pattern})\\s?(?:관련\\s?)?(?:과목|수업|课|courses?|class(?:es)?)", spaced, re.IGNORECASE) for words in _LOOSE_FIELDS.values()))
        or has(_LOOSE_AFTER) and find_courses(message)[0]
    )


def _one_field(tight: str, spaced: str, weak: bool, loose: bool = False) -> str | None:
    """「수학이 약한데 뭐 들어야 해?」의 수학. 잘하거나(weak면 못한다고) 이름을 댄 분야가 하나일 때만 돌려준다."""
    if re.search(r"둘다|모두|\bboth\b|都|दोनों", tight + " " + spaced):
        return None
    pattern = _any((_LOOSE_WEAK if loose else _WEAK).pattern, _NOT_STRONG.pattern) if weak else _STRONG
    fine = [name for name in _LOOSE_FIELDS if weak and _beside(name, tight, spaced, _FINE)]
    named = [name for name in _LOOSE_FIELDS if name not in fine and _beside(name, tight, spaced, pattern)]
    if not named and fine:   # 「수학은 자신 있는데 프로그래밍이 …」
        named = [name for name, words in _LOOSE_FIELDS.items() if name not in fine and (words.search(tight) or words.search(spaced))]
    return named[0] if len(named) == 1 else None


# 앞 질문에 이어 이름만 바꾸어 묻거나(「프론트엔드는?」) 앞의 답을 가리킨 말(「그쪽으로 뭐 들으면 좋아?」)
_ONLY_A_NAME = re.compile(r"(?:그럼|그러면|그리고|아니면|혹시|그|andwhatabout|whatabout|howabout|and|那么?|और)?\x00+(?:쪽|분야|개발자?|직무)*(?:은|는|이면|도|으로는|로는)?(?:요|어때요?|呢|怎么样|केलिए)?[?？.!~]*")
_ONLY_A_COURSE = re.compile(r"(?:그럼|그러면|그리고|아니면|혹시|(?:and )?(?:what|how) about|那么?|और)?\s*(.{2,30}?)\s*(?:은|는|이면|도|呢)?\s*(?:요)?[?？.!]*", re.IGNORECASE)
_THAT_SIDE = _any(r"그(?:쪽|분야|방면|방향|계열)", r"거기(?:서|에|에서)", r"그럼(?:과목|수업)", r"\b(?:that|those|this) (?:area|field|side|direction)s?\b", r"那(?:个)?(?:方面|领域|方向)", r"उस(?:ी)? (?:क्षेत्र|तरफ़?|फील्ड)")


def carried_on(message: str, before: str) -> tuple[str, str] | None:
    """앞 질문이 과목 추천일 때, 이어 물은 글을 (읽을 글, 갈래)로 바꾼다. 이어 물은 글이 아니면 None이다."""
    if len(message) > 40 or len(before) > 400:
        return None
    asked = read_advice(before)
    if asked is None or read_advice(message):
        return None
    tight, spaced = _plain(message)
    courses = set(find_courses(message)[0])
    if asked.kind == "after" and courses and (only := _ONLY_A_COURSE.fullmatch(message.strip())):
        return f"{only[1]} 들었는데 다음에 뭐 들어?", "after"   # 「자료구조 들었는데 다음에 뭐 들어?」 다음의 「데이터베이스는?」
    if courses - {"GA3012"}:
        return None
    for words, kind in ((_LOOSE_GOALS, "goal"), (_LOOSE_FIELDS, "field")):
        bare = re.compile("|".join(f"(?:{pattern.pattern})" for pattern in words.values()), re.IGNORECASE).sub("\x00", spaced)
        if "\x00" in bare and _ONLY_A_NAME.fullmatch(re.sub(r"\s+", "", bare)):
            return message, "field" if asked.kind != "goal" and any(pattern.search(text) for text in (tight, spaced) for pattern in _LOOSE_FIELDS.values()) else kind
    if any(_THAT_SIDE.search(text) and _COURSES.search(text) and not _ANOTHER_RECORD.search(text) and not _OTHER.search(text) for text in (tight, spaced)):
        return f"{before} {message}", asked.kind
    return None


def about_other_records(text: str) -> bool:
    """「제일 못 본 과목이 뭐야?」, 「전공필수는 뭐 남았어?」처럼 과목 추천이 아닌 다른 기록을 말한 글인지."""
    return any(pattern.search(form) for form in _plain(text) for pattern in (_ANOTHER_RECORD, _COURSE_BY_COURSE)) or bool(re.search(r"(?:잘한|잘본|못한|못본)과목(?:이|은)?(?:뭐|뭔|어떤|무슨)", _plain(text)[0]))


# 걱정하지 않는다는 말. 「수학은 괜찮은데 코딩이 문제야」
_FINE = _any(r"잘하", r"잘해", r"자신\s?있", r"괜찮", r"문제\s?없", r"\b(?:fine|ok(?:ay)?|good|strong|great)\b", r"还好|不错|很好|没问题|拿手", r"ठीक|अच्छ[ाेी]|मजबूत")


# 어디가 약한지를 물은 말. 「내 약점이 뭐야?」, 「where am i weak」. 이름을 댄 분야가 있어도 그 분야만 물은 것이 아니다.
_WHICH_IS_WEAK = re.compile(
    r"(?:(?:내|제|나의|저의)\s?)?(?:약점|취약점|(?:약한|못하는|못한|부족한|취약한|딸리는|떨어지는|낮은|나쁜|안\s?좋은|자신\s?없는)\s?(?:거|것|게|곳|(?<=\s)데|부분|분야|쪽|과목|파트|영역|점|수업)(?!\s?같)|(?:어느|어떤|무슨|어디|뭐|뭘|무엇)[^.?!,]{0,10}?(?:약[하한해]|못하|부족|취약|딸리|낮)|(?:누가|뭐가|어디가|어디서|어느\s?쪽이)[^.?!,]{0,8}?(?:깎아|떨어|까먹|발목))"
    r"|\b(?:what|which|where)\b[^.?!,]{0,30}?\b(?:am i|i'?m|do i|did i|i)\s(?:\w+\s){0,2}(?:weak\w*|bad|worst|struggl\w*)\b|\bmy (?:\w+ )?(?:weakness\w*|weak(?:est)? \w+)"
    r"|(?:我的?)?(?:弱项|短板|弱点|薄弱\S{0,3})|哪\S{0,4}(?:弱|差|低)"
    r"|\b(?:kaha+n?|kaun\w*|kis|kya)\b[^.?!,]{0,20}?\b(?:weak|kamzor)\w*|\bmer[aie] (?:kamzori|weak\w*(?: \w+)?)|(?:कहाँ|कहां|कौन|किस|क्या)[^.?!,]{0,20}?कमज़?ोर|मेरी कमज़?ोरी", re.IGNORECASE,
)
# 「수학 기초가 없어서 계속 헤매는데」, 「코딩은 항상 C만 나오는데」
_TROUBLE = _any(
    r"기초가?\s?(?:없|부실)", r"헤매", r"따라가", r"힘들", r"힘든", r"막혀|막히", r"포기", r"(?<![a-z])[cdf]\+?\s?(?:만|밖에|뿐|나|받|맞|학점)(?!\s?언어)", r"재수강", r"\b(?:struggl\w*|hard|difficult|trouble|hate|stuck)\b", r"(?<![a-z])[cdf]\+?(?:'?s)? (?:in|on)\b",
    r"听不懂|学不会|跟不上|挂", r"\b(?:mushkil|samajh nahi)\b", r"मुश्किल|कठिन|समझ नहीं",
)
_CLAUSE = re.compile(r"[.?!。？！,，;\n]+|(?<=데)\s|(?<=지만)\s|(?<=고)\s|(?<=서)\s|(?<=니까)\s|\b(?:but|so|and|because|lekin|magar|aur)\b|但是?|可是|不过|所以|लेकिन|मगर|और", re.IGNORECASE)


def _asks_overall(name: str, spaced: str) -> bool:
    """이름을 댄 분야는 사정이고 어디가 약한지를 물은 글인지. 「프로그래밍은 A+인데 내 약점은 뭐야?」가 그렇고, 「수학 때문에 평점이 떨어지는데 뭐 들어야 해?」는 아니다."""
    words = f"(?:{_LOOSE_FIELDS[name].pattern})"
    if not _WHICH_IS_WEAK.search(spaced) or re.search(
        words + r"(?:\s?(?:과목들?|쪽|분야))?(?:\s?(?:이|가|은|는)\s?(?:바로\s?)?(?:내|제|나의|저의)\s?약점|\s?(?:에서|에선|중에서?)\s?(?:(?:내|제|나|저)가?\s)?(?:(?:제일|가장|특히)\s)?(?:약한|못하는|못한|낮은|부족한)"
        r"|\s(?:is |are |was )?(?:\w+ )?my (?:\w+ )?weak|\s?是我的?(?:弱|短板|薄弱)|\s(?:hi )?meri (?:kamzori|weakness)|\s(?:ही )?मेरी कमज़?ोरी)", spaced, re.IGNORECASE):
        return False
    said = [_WHICH_IS_WEAK.sub(" ", clause) for clause in _CLAUSE.split(spaced) if clause and re.search(words, clause, re.IGNORECASE)]
    return not any(pattern.search(clause) for clause in said for pattern in (_LOOSE_WEAK, _NOT_STRONG, _TROUBLE))   # 「수학 시험만 보면 망하는데 부족한 부분 채울 과목」


# 과목이 아니라 그 과목이 든 분야를 말한 것. 「자료구조 알고리즘 이런 쪽」
SIDES = re.compile(r"(?<!어느)(?<!어느 )쪽|분야|계열|방면|파트|과목들|수업들|\b(?<!which )(?<!these )(?<!those )(?<!my )(?:sides?|areas?|fields?|stuff|courses|classes|subjects)\b|(?<!哪)(?<!哪个)方面|方向|类|वाल[ेीा]|\bwal[eia]\b", re.IGNORECASE)
_A_GRADE = _any(r"평균", r"평점", r"성적", r"점수", r"몇점", r"\b(?:gpa|grades?|marks?|average|scores?|how good|how bad)\b", r"成绩|分数|绩点|平均", r"ग्रेड|नंबर|जीपीए|अंक")
_HOW_FAR = _any(r"남", r"어디까지", r"안들은", r"미수강", r"\b(?:left|remaining|else|next|so far)\b", r"还剩|还有|没修|没上", r"बच|बाकी|\b(?:bach\w*|baa?ki)\b")


_LEVEL = _any(r"수준", r"실력", r"어느정도", r"어디쯤", r"상중하", r"상태", r"\bhow'?s my\b", r"\bhow (?:good|bad) (?:am i|is my)\b", r"\blevel\b", r"水平", r"怎么样", r"कैसा|कैसी|स्तर", r"\bkais[aei]\b")


def _besides(words: re.Pattern, text: str) -> str:
    """「수학 빼고 약한 거 뭐야?」의 수학은 묻지 않은 분야다. 그 말을 뺀 글."""
    return re.sub(
        rf"(?:{words.pattern})\s?(?:과목들?|쪽|분야|계열)?(?:을|를|은|는)?\s*(?:됐고|됐구|됐으니|말고|말구|빼고|빼면|제외|외에|이외|के अलावा|ke ala?wa|को छोड़कर|छोड़कर|ko chh?od\w*(?: kar| ke)?|chh?od\w*(?: kar| ke)?)"
        rf"|\b(?:besides|except(?: for)?|apart from|aside from|other than|excluding|without|not counting|leaving out|ignoring)\s+(?:my |the )?(?:{words.pattern})|(?:除了?|除去|不算|不看)(?:{words.pattern})", " ", text, flags=re.IGNORECASE)


_OTHER_FIELDS = re.compile(r"(?:다른|나머지)\s?(?:분야|쪽|영역|건|거|것)|\bother (?:areas?|fields?)\b|其他(?:方面|领域)|दूसरे क्षेत्र", re.IGNORECASE)


def guess_advice(message: str, kind: str = "") -> Advice:
    """과목 추천을 물은 글에서 무엇을 물었는지. kind는 AI가 고른 갈래이고, 없으면 낱말로 가린다. AI가 고른 갈래에 필요한 이름이 글에 없으면 잘하는 분야를 답한다."""
    without = []
    for name, words in _LOOSE_FIELDS.items():
        if (rest := _besides(words, message)) != message:
            without.append(name)
            message = rest
    if kind == "strength" and (others := _OTHER_FIELDS.search(message)) and len(named := [name for name, words in _LOOSE_FIELDS.items() if words.search(message[:others.start()])]) == 1:
        without, message = [*without, *named], message[others.start():]   # 「수학은 잘하는데 다른 분야는 어때?」
    found = _guess(message, kind)
    return replace(found, without=tuple(without)) if without and found.kind in ("strength", "weakness") else found


def _guess(message: str, kind: str) -> Advice:
    tight, spaced = _plain(message)

    def has(pattern: re.Pattern) -> bool:
        return bool(pattern.search(tight) or pattern.search(spaced))

    found, codes, courses, weak = read_advice(message), find_courses(message)[0], has(_COURSES), has(_LOOSE_WEAK) or has(_NOT_STRONG)
    fields = tuple(name for name, words in _LOOSE_FIELDS.items() if has(words))
    goals = tuple(name for name, words in _LOOSE_GOALS.items() if _named(words, tight, spaced))
    if (kind == "weakness" or kind == "strength" and not has(_LOOSE_WEAK) or kind == "field" and len(fields) > 1) and (one := _one_field(tight, spaced, weak, loose=True)):
        return Advice("field", (one,), True)
    if kind == "strength" and len(fields) == 1 and has(_LEVEL) and not (weak or has(_STRONG) or has(_LOOSE_GOOD) or has(_AREA) or goals and has(_WANTS)):
        kind = "field"   # 「나 수학 어느 정도 수준이야」, 「hows my math looking」은 그 분야만 물은 말이다.
    if kind == "practice" and fields and not (has(_PRACTICE) or has(_BY_HAND) or has(_LECTURE) or has(_PLAIN_CLASS)):
        kind = "compare"   # 「프로젝트 과목들하고 코딩 과목들」은 수업 방식이 아니라 두 분야를 견준 말이다.
    if (kind == "weakness" and not (len(fields) == 1 and _asks_overall(fields[0], spaced)) or kind == "strength" and has(_HOW_IS_IT) and not has(_STRONG)) and len(fields) == 1 and re.search(f"(?:{_LOOSE_FIELDS[fields[0]].pattern})(?:과목)?(?:쪽|분야|계열|파트|这块|方面| side| part| area| courses)", tight + " " + spaced, re.IGNORECASE):
        kind = "field"   # 「수학 쪽 나 상태 심각한가」는 수학만 물은 말이다.
    if kind == "compare" and len(fields) < 2 and len(sides_named(message)) < 2:   # 「자료구조 알고리즘 이런 쪽이 나아, 네트워크가 나아」의 앞쪽은 과목 이름으로 분야를 말한 것이다.
        algorithms = ("programming",) if re.search(r"알고리즘|\balgorithms?\b|算法|एल्गोरि", spaced) else ()
        fields = tuple(dict.fromkeys((*(FIELD_OF[code] for code in codes if code in FIELD_OF), *algorithms, *fields)))
    if kind == "weakness" and len(fields) == 1 and not (goals and has(_WANTS)) and not _asks_overall(fields[0], spaced):
        kind = "field"   # 「수학 때문에 평점이 떨어지는데」, 「maths wale subjects me halat kharab hai」
    if kind == "field" and len(goals) == 1 and goals != ("ai",) and (has(_HOW_FAR) or not has(_A_GRADE) or not fields) and len(fields) < 2 and not any(words.search(_LOOSE_GOALS[goals[0]].sub(" ", text)) for words in _LOOSE_FIELDS.values() for text in (tight, spaced)):
        kind = "goal"   # 「보안 쪽은 어디까지 했고 뭐가 남았어?」는 보안에 필요한 과목으로 답한다.
    if found and (not kind or found.kind == kind) and (found.kind != "strength" or (len(fields) < 2 and not has(_LOOSE_PRACTICE))):
        return found
    by_kind = {
        "strength": Advice("strength", courses=courses, careers=has(_CAREERS)),
        "weakness": Advice("weakness", courses=courses),
        "practice": Advice("practice", courses=courses),
        "compare": Advice("compare", fields, courses) if len(fields) > 1 else Advice("field", fields, True) if fields else None,
        "field": Advice("field", fields[:1], True) if fields else None,
        "goal": Advice("goal", goals, True, enough=has(_ENOUGH)) if goals else Advice("field", fields[:1], True) if fields else None,
        "after": Advice("after", tuple(codes), True) if codes else Advice("field", fields[:1], True) if fields else None,
    }
    if kind:
        # 「내가 잘하는 거 다음에 뭐 들어」는 과목 이름을 빠뜨린 글이 아니라 잘하는 분야를 물은 글이다.
        unnamed = kind if kind == "goal" and (has(_WANTS) or not has(_STRONG)) or kind == "after" and not (has(_STRONG) or has(_LOOSE_GOOD)) else ""
        return by_kind[kind] or Advice("strength", courses=True, unnamed=unnamed)
    if has(_LOOSE_PRACTICE) and has(_LECTURE):
        return by_kind["practice"]
    if len(fields) > 1 and has(_VERSUS) and not (codes and has(_AFTER)):
        return by_kind["compare"]
    if fields and has(_HOW_IS_IT) and not has(_AFTER):
        return by_kind["field"]
    if codes:
        return by_kind["after"]
    if has(_LOOSE_PRACTICE):
        return by_kind["practice"]
    if len(fields) > 1 and has(_BETTER):
        return by_kind["compare"]
    if found:
        return found
    if goals:
        return by_kind["goal"]
    if len(fields) == 1:
        return by_kind["field"]
    return Advice("weakness" if weak and not _says_strong(tight, spaced) else "strength", courses=courses or not weak)


# 「나 뭐 잘해?」처럼 분야라는 말 없이 물은 것
_WHAT_AM_I = _any(
    r"(?:뭐|뭘|무엇|무얼|어떤걸|어떤거)(?:를|을|가)?(?:제일|가장|젤|더|좀)?(?:잘|못)", r"(?:잘하는|못하는|약한|강한|자신있는|자신없는|잘맞는)(?:게|거|건|것|점|걸)(?:이|은|을)?(?:뭐|뭘|무엇|뭔|어떤|알려|있)",
    r"(?:^|[^가-힣]|내|제|나의|저의)(?:강점|약점|장점|단점|적성)(?:은|이)?(?:[?.!~]|$)", r"(?:강점|약점|장점|단점|적성)(?:이|은|을|좀|과|와|이랑)?(?:뭐|뭔|무엇|알려|분석|찾|있|정리|말해|보여|약점|강점|단점)", r"\bwhat am i (?:\w+ )?(?:good|bad|best|worst|strong\w*|weak\w*)\b", r"\b(?:my|are my) (?:\w+ )?(?:strengths?|weakness\w*|(?:weak|strong) (?:points?|spots?|sides?))\b", r"\b(?:kaha+n?|kis\w*|kya) (?:me?i?n? )?(?:kamzor|strong|weak)\b", r"我(?:最|比较)?(?:擅长|不擅长)什么|我的(?:强项|优势|弱项|弱点|短板)", r"मैं (?:किस|क्या|कहाँ|कहां)|मेरी (?:ताकत|कमज़?ोरी)")

"""한 번에 여러 가지를 물은 질문에서 물은 것을 모두 찾는다.

「비교과 점수 다 채웠는지, 지도교수 상담 다 받았는지, 졸업 요건 채웠는지 알려줘」는 세 가지를 물었다.
하나만 골라 답하면 나머지는 묻지 않은 것처럼 사라진다. 여기서는 무엇무엇을 물었는지만 읽고, 답은 `record_answer.py`가 적는다.
"""

import re

from app.services.course_words import find_courses
from app.services.record_asks import added_credits, asks, spread_over, target_gpa, term_load, terms_allowed
from app.services.record_questions import (
    _ADVANCED_MAJOR, _AREA, _BASIC_MAJOR, _CAREER_EDUCATION, _LATEST, _MAJOR_GPA, _MILEAGE, _THESIS, _VOLUNTEERING, RecordQuestion, _any, _whole, asked_grades, matching_text, names_taken, periods,
)


# 졸업 요건 전체를 물은 말. 「졸업 요건 중에 비교과」, 「졸업하려면 비교과 몇 점」의 졸업은 무엇을 위한 것인지를 말할 뿐이라 읽지 않는다.
_OVERALL = _any(
    r"졸업(?:요건|조건|기준|자격|필요조건)(?:들)?(?!중|가운데|에|으로|상|인|때문|이랑비교)", r"(?<![어아해여돼되워려]야)(?<!면)졸업(?:은|이|도|을)?(?:할수(?:있|는있|가있|도있)|가능|되(?:나|는지|냐|려나|겠|는거|는건|긴)|돼|될(?:까|지|수))",
    r"졸업(?:하려면|할려면|하기까지|까지|하는데|하려는데)?(?:(?!학점)\S){0,8}(?:뭐|무엇|뭘|뭣|어떤게|몇가지|얼마나)(?:뭐|가|이|를)?(?:더|아직)?(?:남|부족|모자|필요|안채|빠|채워)(?!.{0,2}학점)",
    r"졸업(?:을)?(?:하는데|에)(?:는|도)?(?:아무)?(?:문제|지장|이상)(?:가|이|는|은)?(?:없|있|되|될)", r"\b(?:any|a) (?:problem|issue)s? (?:with )?graduating\b",
    r"졸업(?:하려면|할려면|하기까지|까지|하는데|하려는데|에)(?:아직|더)?(?:부족|모자|남|빠|안채)(?:한|란|은|진|운)(?:거|건|것|게|부분)(?!.{0,6}(?:학점|점수))",
    r"\bgraduation (?:requirements?|conditions?|criteria)\b(?! (?:for|of)\b)", r"\b(?:can|could|will|may|am|do|would) i (?:\w+ )?(?:able to |eligible to |ready to |qualify to |allowed to )?graduate\b", r"\b(?:eligible|ready|qualif\w+|on track) (?:to|for) graduat\w*\b",
    r"\b(?:meet|met|have|done|finish\w*|complet\w*|fulfil\w*) (?:everything|all)\b.{0,30}\bgraduat\w*",
    r"\b(?:what|anything)(?:'s| is| am i| do i| else)?.{0,24}\b(?:left|missing|need|lack\w*)\b.{0,16}\bgraduat\w*",
    r"毕业(?:的)?(?:要求|条件|资格)(?!中|里|之中|的)", r"(?<!才)(?:能|可以|能否)(?:按时|顺利|正常)?毕业", r"毕业(?:还)?(?:差|缺|需要|剩)(?:什么|哪些|啥)", r"(?:差|缺)(?:什么|哪些|啥)(?:才)?(?:能|可以)?毕业",
    _whole(r"ग्र[ेै]जु[एऐ](?:शन|सन) की (?:सारी |सभी |बाकी )?(?:शर्त\S*|ज़?रूरत\S*|रिक्वायरमेंट\S*)", r"ग्र[ेै]जु[एऐ]ट (?:हो|कर) (?:सक\S*|पाऊ\S*|जाऊ\S*)", r"ग्र[ेै]जु[एऐ]शन (?:का|के लिए) सब ?कुछ", r"ग्र[ेै]जु[एऐ]ट होने (?:में|के लिए)(?: \S+){0,3} (?:बाक[ीि]|बचा)", r"ग्र[ेै]जु[एऐ](?:शन|सन) (?:के लिए )?(?:और )?क्या(?: क्या)? (?:बाक[ीि]|चाहिए|बचा)"),
)
_OWN_ADVISOR = _any(
    r"(?:지도)?교수님?(?:과|와|랑|이랑|하고|의|한테)?(?:한|하는|받는)?(?:상담|면담)", r"\b(?:advis[oe]r|professor|faculty)(?:'?s)? (?:\w+ )?(?:counsel\w*|consult\w*|meetings?|sessions?|advising)\b|\b(?:counsel\w*|meetings?|sessions?|consult\w*) with (?:my |the )?(?:\w+ )?(?:advis[oe]r|professor)\b|\badvising sessions?\b",
    r"(?:教授|导师)(?:的)?(?:咨询|面谈|谈话|辅导)|(?:和|与|跟)(?:我的)?(?:指导)?(?:教授|导师)(?:的)?(?:咨询|面谈|谈话)", _whole(r"(?:सलाहकार|प्रोफ[ेै]सर|एडवाइज[रऱ]|advisor)(?: \S+){0,3} (?:परामर्श|काउंसलिंग|काउंसिलिंग|मीटिंग|मुलाकात|counsell?ing|meeting)", r"(?:सलाहकार|प्रोफ[ेै]सर|एडवाइज[रऱ]|advisor) से (?:मिल\S*|बात)"),
)
_COUNSEL = _any(r"(?P<career>(?:취업)?진로|취업)?(?<!심리)(?<!고민)(?<!장학)(?<!집단)(?:상담|면담)(?!센터|실|사|원|학기|번학기|때|들어|가기|가야|가는|직전|전에|있는데|있어서|에서|준비)", r"(?P<career2>\bcareer )?\bcounsel(?:l)?ing\b(?! cent)", r"(?P<career3>就业|职业|职涯|生涯)?(?:咨询|面谈)",
                r"(?P<career4>करियर )?(?:परामर्श|काउंसलिंग|काउंसिलिंग)")
# 전공이나 교양과 나란히 전체 학점도 물은 말
_TOTAL = _any(r"(?:총|전체|이수|취득)학점", r"\b(?:total|overall|all my) credits?\b|\bcredits? in total\b", r"总(?:共)?(?:的)?学分", _whole(r"(?:कुल|टोटल) क्रेडिट\S*"))
_CREDITS = _any(r"(?<!평균)(?<!\d)학점(?!평균|제한|은행|이면)", r"(?<!\d )\bcredits?\b", r"(?<!\d)学分", _whole(r"क्रेडिट\S*"))
_AREA_CREDITS = re.compile(r"(?:전공|교양)(?:과목)?(?:이수)?학점|\b(?:major|general education|gen ?ed|elective) credits?\b|(?:专业|通识)(?:课)?(?:的)?学分|(?:मेजर|सामान्य शिक्षा)(?: के| का)? क्रेडिट\S*")
_MAJOR = _any(r"전공(?!필수|생|자|인데|이고|입니|이에|이라|이야|평점|평균|성적|책|교수)", r"\bmajor\b(?! (?:gpa|is\b|in\b|requirement))", r"专业(?!必修|的?(?:绩点|平均))", _whole(r"मेजर(?! अनिवार्य)"))
_REQUIRED = _any(r"전공필수|전필|필수과목|필수전공", r"\brequired (?:major )?(?:courses?|class(?:es)?|subjects?)\b|\bmajor requirements?\b", r"专业必修|必修课|专必", _whole(r"मेजर(?: \S+){0,3} (?:अनिवार्य|ज़?रूरी)(?: कोर्स\S*| विषय\S*)?", r"(?:अनिवार्य|ज़?रूरी) (?:मेजर(?: कोर्स\S*)?|कोर्स\S*|विषय\S*)"))
_RETAKE = _any(r"재수강", r"다시(?:들어야|들을|수강|이수)", r"낙제", r"(?<![a-z])f(?![a-z])", r"\bre-?tak\w*", r"\bfail(?:ed|ing)?\b", r"重修", r"挂(?:科|过|了)", r"不及格", _whole(r"र[िी]टेक", r"री-टेक", r"दोबारा", r"फेल"))
_NEXT = _any(r"(?:다음|담)학기.{0,8}?(?:뭐|무엇|뭘|무슨|어떤|들을|들어야|수강|신청|추천|과목)", r"\b(?:what|which)\b.{0,30}\bnext (?:semester|term)\b", r"下(?:个|一)?学期.{0,8}(?:选|修|上|学)(?:什么|哪些|啥)", _whole(r"अगले सेमेस्टर(?: \S+){0,3} (?:क्या|कौन)"))
_GPA = _any(r"(?:강한|약한|잘한|못한|잘본|못본|잘받은|못받은)과목", r"평균(?:은|이|점수)?(?:얼마|몇점|몇(?:이|인|임|나|$))", r"(?:평점|평균학점|학점평균|성적)(?!표|장학|우수|증명|순|정정|이의|에서|으로|로|보고|기준|때문|중)|gpa", r"\b(?:c?gpa|grades?)\b", r"绩点|平均分|成绩(?!单)", _whole(r"(?:gpa|cgpa|जीपीए|सीजीपीए|ग्रेड(?:्स)?(?! देख))"))
_WARNING = _any(r"(?:학사|학업|성적)경고|(?<!대)(?<!과)(?<!국어)(?<!외국어)학고(?![사시급등교])|(?<!안전)경고(?:를|가|는|은|도|만)?(?:누적|지금|총|한번|몇|받|먹|안?뜬|안?떴|안?떠|기록|있|없)|제적", r"\b(?:academic )?(?:warnings?|probation)\b", r"(?:学业|学事)?(?:警告|预警)", _whole(r"चेता?वनी", r"व[ॉाो]र्निंग"))
# 「F로 몇 학점 날렸어?」의 학점은 F의 학점이다. 재수강과 함께 나온 학점은 남은 것을 물었을 때만 졸업 학점으로 읽는다.
_LEFT = _any(r"남|부족|모자|졸업|채웠|채워", r"\b(?:left|remain\w*|short|need|missing|graduat\w*)\b", r"剩|差|缺|毕业", _whole(r"बाक[ीि]", r"कम", r"ग्र[ेै]जु[एऐ]\S*"))
# 「전필은 다 들은 거 아니까 됐고」, 「비교과 말고」, 「GPA छोड़ो」: 이미 안다거나 빼 달라고 한 자리. 그 앞(뒤)에 적힌 것은 묻지 않은 것이다.
_ASIDE = _any(
    r"(?:^|(?<=[요죠까]))(?:(?!알려|궁금|얼마|몇|뭐|있나|있어|졸업할수).){1,24}?(?:아니까(?:됐고)?|(?:거|건|것)(?:은|는)?아는데|됐고|냈고요?|끝냈(?:고요?|거든요?|는데)|충분한데|알고있(?:고|는데)|(?:은|는)?(?:빼고|말고|제외하고|제외하면))(?!나|싶)",
    r"(?:학고|경고)(?:를|도)?(?:한번|두번)?(?:맞|받|먹)(?:고(?:나서|난)|[아은](?:서|뒤|후))", r"(?:재수강|졸업논문|논문|상담|비교과)(?:은|는|을|를)?(?:안할(?:거고|건데)|(?:쓰|하|내|받)기전에)", r"(?:전공|전체)?(?:평점|성적|학점)(?:을|좀|도)?(?:올리|높이)(?:고싶(?:은데|어서))?",
    r"\b(?:except|besides|other than|apart from|aside from|not counting|not asking about|don't need|no need for|forget|ignore|skip)(?: for| about)?(?: (?:the|my|any))?(?: [a-z'-]+){1,2}", r"\bi (?:already )?know (?:that )?my (?:(?!\b(?:how|what|only|just)\b).){1,40}?\b(?:fine|ok|okay|done|enough)\b",
    r"除(?:了|去|开)?.{1,8}?(?:以外|之外|外)", r"(?:绩点|学分|论文|里程|咨询|面谈|必修课?|社会服务|志愿服务)(?:我)?(?:自己)?(?:知道|先不管|不用(?:说|管|看)|就不用)(?:了)?",
    r"(?:(?<= )|^)\S+(?: \S+)? (?:के (?:अलावा|सिवा)|(?:को )?छोड़(?: ?कर|ो|िए|ें)|(?:तो )?(?:पता है|मालूम है|की ज़?रूरत नहीं))(?![^ ])",
)
# 「교양만」, 「only my major credits」: 그것만 물은 말
_ONLY_AFTER = re.compile(r"\s*(?:과목|학점|점수|횟수|여부|기록)?(?:이|은|는)?만(?!점|큼|약|에|일|족|들|한|나|해)")
_ONLY_BEFORE = re.compile(r"(?:\bonly(?: (?!and\b)[a-z']+){0,4} |(?:只(?:想)?(?:告诉我|看|问|要|需要|查)|就剩|只剩).{0,8}|(?:बस|सिर्फ़?)(?: \S+){0,5} )$")
# 둘 가운데 하나를 고르거나 바꾸는 말이면 나란히 답하지 않는다.
_NOT_BOTH = _any(r"대신", r"\binstead of\b", r"代替", _whole(r"के बजाय"))

# 「논문이랑 마일리지 말고」: 이름을 나란히 적고 빼 달라고 한 자리
_ITEM = r"(?:비교과|마일리지|(?:진로|지도교수님?)?상담|취업진로교육|(?:졸업)?논문|졸논|(?:사회)?봉사|전공필수|전필|전공|교양|평점|평균)(?:점수|활동|횟수|학점|과목|요건)?"
_LEFT_OUT = _any(
    rf"{_ITEM}(?:(?:이랑|랑|하고|이나|나|와|과|및|,){_ITEM})*(?:은|는|을|를)?(?:다했고|됐고)?(?:말고|빼고|제외|외에|이외)", r"\b(?:except|besides|other than|apart from|aside from|not counting)\b(?: for)?(?: (?!(?:what|how|is|do|am|can|which|anything|i)\b)[a-z'-]+){1,9}",
    r"除(?:了|去|开)?.{1,16}?(?:以外|之外|外|(?=毕业|还|我|$))", _whole(r"(?:\S+ ){1,6}?(?:के (?:अलावा|सिवा)|(?:को )?छोड़ ?कर)"),
)
_ADVISOR_PART = RecordQuestion("extracurricular", "advisor")
_PARTS: tuple[tuple[str, RecordQuestion, re.Pattern], ...] = (
    ("extracurricular", RecordQuestion("extracurricular"), _MILEAGE), ("career", _ADVISOR_PART, _OWN_ADVISOR),
    ("career", RecordQuestion("extracurricular", "counseling"), _COUNSEL), ("career", RecordQuestion("extracurricular", "career_education"), _CAREER_EDUCATION),
    ("thesis", RecordQuestion("graduation", "thesis"), _THESIS), ("volunteering", RecordQuestion("graduation", "volunteering"), _VOLUNTEERING),
    ("warning", RecordQuestion("warning"), _WARNING), ("courses", RecordQuestion("required_courses", "next_term"), _NEXT),
    ("courses", RecordQuestion("required_courses"), _REQUIRED), ("courses", RecordQuestion("required_courses", "retake"), _RETAKE),
    ("grades", RecordQuestion("grades", "major"), _MAJOR_GPA), ("grades", RecordQuestion("grades"), _GPA),
    ("credits", RecordQuestion("credits", "basic_major"), _BASIC_MAJOR), ("credits", RecordQuestion("credits", "advanced_major"), _ADVANCED_MAJOR),
    ("credits", RecordQuestion("credits", "major"), _MAJOR), ("credits", RecordQuestion("credits", "general"), _AREA[1][1]),
    ("graduation", RecordQuestion("graduation"), _OVERALL),
)


_GRADUATE = _any(r"졸업", r"\bgraduat\w*", r"毕业", r"ग्र[ेै]जु[एऐ]\S*")
_LEFT_OUT_KEYS = (
    ("extracurricular", _MILEAGE), ("career", _any(r"상담|취업진로", r"\b(?:counsel\w*|career)\b", r"咨询|就业教育", _whole(r"काउंसलिंग|परामर्श|करियर"))), ("thesis", _THESIS), ("volunteering", _VOLUNTEERING),
    ("major_required", _REQUIRED), ("gpa", _GPA), ("major", _AREA[0][1]), ("general", _AREA[1][1]),
)
# 졸업 요건을 견주어 물을 때 견줄 수 있는 것들
_REQUIREMENT_GROUPS = frozenset({"extracurricular", "career", "thesis", "volunteering", "credits"})


def requirements_named(words: str) -> int:
    """졸업 요건을 몇 가지나 말했는지. 「학점이랑 비교과 중에 뭐가 더 급해?」는 둘이다. 평점이나 재수강은 세지 않는다."""
    text, found = _plain(words), set()
    for group, question, pattern in _PARTS:
        if pattern.search(text):
            found.add(question if group == "credits" else group if question != RecordQuestion("required_courses") else question)
            text = pattern.sub(lambda match: " " * len(match[0]), text)
    if _CREDITS.search(_AREA_CREDITS.sub(lambda match: " " * len(match[0]), text)):
        found.add("credits")
    return sum(item in _REQUIREMENT_GROUPS or isinstance(item, RecordQuestion) for item in found)


def leaves_out(message: str) -> frozenset[str]:
    """「논문이랑 마일리지 말고 졸업까지 뭐 남았어?」처럼 빼고 물은 요건들의 이름(기록표의 key). 빼고 물은 것이 없으면 빈 묶음이다."""
    found = _LEFT_OUT.search(matching_text(message))
    if found is None:
        return frozenset()
    text, keys = found[0], set()
    for key, pattern in _LEFT_OUT_KEYS:
        if pattern.search(text):
            keys.add(key)
            text = pattern.sub(" ", text)
    return frozenset(keys | {"major_required"} if "major" in keys else keys)


def only_set_aside(question: RecordQuestion, message: str) -> bool:
    """이 물음을 가리키는 말이 빼 달라고 한 자리에만 있는지. 「졸업논문은 빼고 졸업 요건 중에 뭐 남았어?」의 졸업논문."""
    pattern = next((pattern for _, named, pattern in _PARTS if named == question), None)
    text = matching_text(message)
    return pattern is not None and bool(pattern.search(text)) and not pattern.search(_ASIDE.sub(" ", text))


def either_counseling(words: str) -> bool:
    """어떤 상담인지 적지 않고 「상담」이라고만 했는지. 그러면 진로상담과 지도교수 상담을 모두 답한다."""
    text = matching_text(words)
    return not _OWN_ADVISOR.search(text) and bool(match := _COUNSEL.search(text)) and not any(match.groups())


def closer(question: RecordQuestion, words: str) -> RecordQuestion:
    """AI가 고른 갈래를 그것을 물은 말로 한 번 더 본다. 「전필 남은 거」를 기본전공이나 전공 학점으로 고를 때가 있다."""
    text = _ASIDE.sub(" ", matching_text(words))
    if question.topic == "credits" and question.focus in (None, "major") and _BASIC_MAJOR.search(text) and not _ADVANCED_MAJOR.search(text):
        return RecordQuestion("credits", "basic_major")  # 「Also my core major credits」
    if question.focus == "next_term" and terms_allowed(words) and re.search(r"끝|졸업|가능", text):
        return RecordQuestion("credits")  # 「한 학기 만에 끝낼 수 있나」
    if question == RecordQuestion("grades", "taken") and _REQUIRED.search(text):
        return RecordQuestion("required_courses")  # 「전공필수 중에 이미 들은 거 쭉」
    if question.topic == "credits" and _REQUIRED.search(text) and not _CREDITS.search(text) and not ("percent" in asks(words) and re.search(r"\bmajor requirement", text)):
        return RecordQuestion("required_courses")
    if question == RecordQuestion("grades") and find_courses(words)[0] and not _GPA_ONLY.search(text):
        return RecordQuestion("grades", "course")  # 「데이터베이스 성적 뭐였지」
    if question.topic == "grades" and _WARNING.search(text) and not _GPA.search(text):
        return RecordQuestion("warning")  # 「학고 맞은 거 남아 있냐」
    if question == RecordQuestion("grades", "major") and _WHOLE_GPA.search(text) and not _AREA[0][1].search(text):
        return RecordQuestion("grades")  # 「전공 평점 말고 전체 평점 몇이야」
    if question == RecordQuestion("grades") and _LATEST.search(text) and not asks(words) & {"trend", "best", "worst", "term", "per_term"}:
        return RecordQuestion("grades", "latest")  # 「이번 학기 평점」
    if question == RecordQuestion("credits") and asked_grades(words):
        return RecordQuestion("grades")  # 「A학점 몇 개야?」
    if question == RecordQuestion("extracurricular") and _VOLUNTEERING.search(text) and not _MILEAGE.search(text):
        return RecordQuestion("graduation", "volunteering")
    if question.focus == "retake" and find_courses(words)[0]:
        return RecordQuestion("grades", "course")  # 「자료구조 재수강해야 해?」는 그 과목 하나를 물은 말이다.
    return question


_GPA_ONLY = _any(r"평점|평균|gpa", r"\b(?:c?gpa|average)\b", r"绩点|平均", _whole(r"(?:gpa|cgpa|जीपीए|सीजीपीए|औसत)"))
_WHOLE_GPA = _any(r"전체", r"\b(?:overall|cumulative|total)\b", r"总", _whole(r"कुल|टोटल|ओवरऑल"))
# 나란히 이어 묻는 말. 「평점이랑 취득학점 둘 다」처럼 한 줄에 둘이 남았을 때와, 낱말표가 하나만 알아들었을 때(「졸업요견 됐는지. 그리고 평점도」) 본다.
_JOINED = re.compile(r"[가-힣]도\s*(?:같이|함께)|그리고|글고|그\s?담에|(?<=[가-힣])(?:이랑|랑|하고)(?![가-힣])|[,、，]|\b(?:and|also|plus)\b|和|还有|以及|顺便|(?<![^\s])(?:और|साथ ही)(?![^\s])", re.IGNORECASE)
# 「학고 받은 적 있는 거 같고 F도 있는 거 같거든요? 둘 다 확인 부탁드려요」
_EACH_OF = re.compile(r"둘\s?다|각각|모두\s*(?:확인|알려)|\bboth\b|两个都|(?<![^\s])दोनों(?![^\s])", re.IGNORECASE)
# 물음표나 마침표 뒤에 말이 더 있는 글. 「비교과 몇 점이야? 졸업하는 데 문제 없어?」, 「I retook a class. What is my GPA now?」
_MORE = re.compile(r"[?？!！。]\s*\w|(?<=[^\W\d])\.\s+\w")
# 빼 달라거나, 나중에 하겠다거나, 올리고 싶다고 적은 말은 다 했다고 적은 말이 아니다.
_NOT_DONE = _any(
    r"빼고|말고|제외|남[았은]|맞지|올리|높이|안할|(?:쓰|하|내|받)기전", r"\b(?:except|besides|other than|apart from|aside from|not|don't|no need|only|left|forget|ignore|skip)\b", r"除|只|剩|不用|先不管",
    _whole(r"अलावा|सिवा|छोड़\S*|सिर्फ़?|बस|बाक[ीि]|ज़?रूरत नहीं"),
)


def first_named(words: str) -> RecordQuestion | None:
    """글이 가리키는 기록표의 항목 하나."""
    text = matching_text(words)
    return next((question for _, question, pattern in _PARTS if pattern.search(text)), None) or (RecordQuestion("credits") if _CREDITS.search(text) else None)


def names(question: RecordQuestion, message: str) -> bool:
    """글에 그 항목을 가리키는 말이 있는지. AI가 묻지도 않은 줄을 지어 적었는지 볼 때 쓴다."""
    text = matching_text(message)
    if question.topic == "grades" and question.focus != "major":
        return bool(_GPA.search(text)) or (bool(find_courses(message)[0]) if question.focus == "course" else question.focus == "taken" and names_taken(message))
    if question == RecordQuestion("credits"):
        return bool(_CREDITS.search(text))
    return bool((_GRADUATE if question == RecordQuestion("graduation") else next(pattern for _, named, pattern in _PARTS if named == question)).search(text))


def said_done(words: str) -> list[RecordQuestion]:
    """「전공은 다 들었어」처럼 이미 다 했다고 적은 말이 가리키는 것. 빼 달라고 했거나 그것만 남았다고 적은 말이면 빈 목록이다."""
    return [] if _NOT_DONE.search(matching_text(words)) or (question := first_named(words)) is None else [question]


def claimed_done(message: str) -> list[RecordQuestion]:
    """「총학점은 충분한데」, 「전필은 됐고」처럼 이미 채웠다고 적은 것."""
    return [question for match in _ASIDE.finditer(matching_text(message)) for question in said_done(match[0])]


_CLAUSE = re.compile(r"(?<=[가-힣])(?:하고|이랑|고|랑)\s+|[,.?!、，。？！।]+|\b(?:and|also|plus)\b|还有|以及|和|(?<![^\s])और(?![^\s])", re.IGNORECASE)


def clause_of(question: RecordQuestion, words: str) -> str:
    """나란히 물은 것 가운데 하나를 가리키는 마디. 「학고 받은 적 있는 거 같고 F도 있는 거 같거든요?」의 F는 뒷마디다. 하나로 정하지 못하면 빈 글이다."""
    found = [part.strip() for part in _CLAUSE.split(words) if first_named(part) == question]
    return found[0] if len(found) == 1 else ""


def side_by_side(words: str) -> tuple[RecordQuestion, ...]:
    """한 줄로 옮긴 말에 둘 이상이 나란히 남아 있으면 그것들. 「재수강하면 평점 얼마나 올라?」는 둘을 말했지만 나란히 물은 것이 아니다."""
    return found if (_JOINED.search(words) or _EACH_OF.search(words)) and len(found := parts(words)) > 1 else ()


def several(message: str) -> bool:
    """여러 가지를 물었을 만한 글인지. 기록표에 있는 것을 둘 이상 말했거나, 하나를 말하고 다른 말을 이어 적었거나, 빼 달라고 한 것이 있다."""
    named = topics_named(message)
    return named > 1 or named == 1 and bool(_JOINED.search(message) or _MORE.search(message) or _ASIDE.search(matching_text(message)))


def _plain(message: str) -> str:
    """「전공 평균 학점」의 학점은 이수한 학점이 아니라 평점이다."""
    return re.sub(r"평균학점|학점평균", "평점", matching_text(message))


def topics_named(message: str) -> int:
    """기록표에 있는 것을 몇 가지나 말했는지."""
    text, found = _plain(message), {("course", None)} if find_courses(message)[0] else set()
    if names_taken(message):
        found.add(("taken", None))
    for group, question, pattern in _PARTS:
        if pattern.search(text):
            found.add((group, question.focus))
            text = pattern.sub(lambda match: " " * len(match[0]), text)
    if _TOTAL.search(text) or _CREDITS.search(_AREA_CREDITS.sub(lambda match: " " * len(match[0]), text)):
        found.add(("credits", None))
    return len(found)


def parts(message: str) -> tuple[RecordQuestion, ...]:
    """물은 것이 둘 이상이면 글에 적힌 차례대로. 하나만 물었거나 과목·학기를 콕 집어 물었으면 빈 묶음이다.

    「비교과는 됐고 교양만 얼마나 남았어?」처럼 여럿을 말했지만 하나만 물었으면 그 하나만 든 묶음이다.
    """
    if (
        find_courses(message)[0] or periods(message) or added_credits(message) is not None or target_gpa(message) or term_load(message) or spread_over(message)
        or asks(message) & {"biggest", "share", "last_term"}
    ):
        return ()
    whole = _plain(message)
    text = _ASIDE.sub(lambda match: " " * len(match[0]), _LEFT_OUT.sub(lambda match: " " * len(match[0]), whole)) if _LEFT_OUT.search(whole) else _ASIDE.sub(lambda match: " " * len(match[0]), whole)
    set_aside = text != whole
    if _NOT_BOTH.search(text):
        return ()
    found: list[tuple[int, str, RecordQuestion]] = []
    either, only = False, set()
    for group, question, pattern in _PARTS:
        # 「지도교수 상담」을 읽었으면 그 글자를 지워 「상담」으로 한 번 더 읽지 않는다.
        if match := pattern.search(text):
            if _ONLY_AFTER.match(text, match.end()) or _ONLY_BEFORE.search(text[:match.start()]):
                only.add(question)
            found.append((match.start(), group, question))
            if question.focus == "counseling" and not any(match.groups()) and all(other.focus != "advisor" for _, _, other in found):
                either = True
                found.append((match.start(), group, _ADVISOR_PART))  # 그냥 「상담」이라고만 하면 진로상담과 지도교수 상담 가운데 무엇인지 모른다. 둘 다 답한다.
            text = pattern.sub(lambda match: " " * len(match[0]), text)
    if match := _TOTAL.search(text):
        found.append((match.start(), "credits", RecordQuestion("credits")))
    elif (match := _CREDITS.search(_AREA_CREDITS.sub(lambda match: " " * len(match[0]), text))) and not any(question.topic == "credits" and question.focus for _, _, question in found):
        if _LEFT.search(text) or all(question.focus != "retake" for _, _, question in found):
            found.append((match.start(), "credits", RecordQuestion("credits")))
    if any(group == "grades" for _, group, _ in found) and not _CREDITS.search(text):
        found = [item for item in found if item[1] != "credits"]  # 「교양 평점」은 평점 하나를 물은 말이다. 교양 학점까지 물은 것이 아니다.
    if any(question.focus == "retake" for _, _, question in found) and not _CREDITS.search(text):
        found = [item for item in found if item[1] != "credits"]  # 「전공 과목에서 F 받은 거 있어?」의 전공도 어느 과목들인지를 말할 뿐이다.
    asked = tuple(question for _, _, question in sorted(found, key=lambda item: item[0]))
    if only and len(asked) > 1 and (left := tuple(question for question in asked if question in only)) != asked:
        asked, set_aside = left, True
    if len(asked) == 1:
        return asked if set_aside else ()
    if {group for _, group, _ in found} == {"credits"} and RecordQuestion("credits") not in asked or either and len(asked) == 2:
        return ()  # 전공과 교양, 진로상담과 지도교수 상담은 한 주제의 답이 둘을 모두 적는다.
    if {group for _, group, _ in found} == {"grades"} and (_AREA[1][1].search(text) or "compare" in asks(message)):
        return ()  # 「교양 성적이 전공 성적보다 높아?」: 두 영역의 평점을 견주는 답이 따로 있다.
    return asked

"""로그인한 학생이 「내 기록」을 묻는지, 규정을 묻는지 가려낸다. AI를 부르지 않고 글자만 본다.

안내 창구 직원과 같다. 「졸업 요건이 뭐예요?」에는 규정집을 펴고, 「저 졸업까지 뭐가 부족해요?」에는 그 학생의 기록을 편다.
헷갈리면 규정 쪽으로 보낸다(None). 그러면 답은 지금까지와 똑같이 규정 검색에서 나온다.

판단은 네 걸음이다(괄호 안은 `_Rules`의 이름).
1. 묻는 낱말로 주제를 고른다: 학사경고 → 비교과 → 필수 과목 → 성적 → 학점 → 졸업(topics).
2. 「~하면 어떻게 돼?」, 「언제」, 「친구」, 「장학금」처럼 기록으로 답할 수 없는 물음이면 그만둔다(blocked).
3. 「내·나」, 「남았어·부족해」처럼 자기 이야기임이 드러나면 기록을 묻는 것으로 본다(own·state).
4. 「뭐야·기준·조건」처럼 뜻이나 규칙을 묻는 말(rule)이 없을 때만, 「몇 학점 들어야 해?」 같은 약한 표시(hint)도 받아들인다.

앞 질문이 기록을 묻는 것이었으면 「그럼 전공은?」, 「어떻게 채워?」 같은 짧은 말도 이어서 기록을 묻는 것으로 본다.
「교양 얼마나 남았어?」처럼 학점이라는 말이 없어도 영역과 「남았어·채웠어」만 있으면 남은 학점을 묻는 것으로 본다.
짧은 말인지는 정해 둔 낱말(`_Rules.filler`)로만 이루어졌는지로 정한다. 「전공 책 남았어?」처럼 다른 낱말이 섞이면 해당하지 않는다.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from unicodedata import normalize

from app.schemas.student_record import RecordTopic
from app.services.course_words import find_courses
from app.services.hindi import one_spelling


MAX_QUESTION_CHARS = 300  # 이보다 긴 글은 사정을 길게 적은 상담이라 짧은 기록 답이 맞지 않는다. 규정 검색으로 보낸다.


@dataclass(frozen=True)
class RecordQuestion:
    """기록을 묻는 질문. focus는 주제 안에서 콕 집어 물은 것이다.

    - credits: major(전공)·general(교양)·basic_major(기본전공)·advanced_major(심화전공)
    - graduation: thesis(졸업논문)·volunteering(사회봉사)
    - extracurricular: counseling(진로상담)·advisor(지도교수 상담)·career_education(취업진로교육)
    - required_courses: retake(재수강)·next_term(다음 학기에 들을 과목)
    - grades: latest(마지막 학기)·2026-1(연도-학기)·y2-1(2학년 1학기)·course(이름을 댄 과목)
    """

    topic: RecordTopic
    focus: str | None = None


def _any(*patterns: str) -> re.Pattern:
    return re.compile("|".join(patterns))


@dataclass(frozen=True)
class _Rules:
    """언어 하나의 낱말표. 주제는 위에서부터 먼저 맞는 것을 쓴다."""

    topics: tuple[tuple[RecordTopic, re.Pattern], ...]
    blocked: re.Pattern   # 기록으로 답할 수 없는 물음
    own: re.Pattern       # 나·내
    state: re.Pattern     # 남았다·부족하다·채웠다
    hint: re.Pattern      # 몇 학점 들어야 해?·보여줘
    rule: re.Pattern      # 뭐야·기준·조건
    place: re.Pattern     # 어디서·신청·방법: 앞 질문이 기록 이야기였을 때만 이어 답한다
    course: re.Pattern    # 과목 이름과 함께 쓰여 들었는지·성적·선수과목을 묻는 말
    filler: frozenset[str]  # 이 낱말들로만 된 짧은 말은 앞 질문을 잇거나, 영역이 얼마나 남았는지 묻는다


# ---------------------------------------------------------------------------
# 한국어: 띄어쓰기를 지운 글에서 찾는다. 「나·내·제·저」는 다른 낱말 속에도 흔해서 띄어 쓴 글에서 찾는다.
# ---------------------------------------------------------------------------

_KO_NOUN = (
    "졸업|학점|성적|평점|평균|전공|교양|비교과|마일리지|학사경고|학고|수강|이수|기록|학적|재수강|필수|남은|부족|현재|지금|총|f|gpa|취업"
)
# 「상담」만으로는 상담 센터나 신청을 묻는 말과 가를 수 없다. 몇 번·다 했어·남았어·받아야처럼 횟수를 묻는 말이 붙었을 때만 기록으로 본다.
_KO_COUNSEL = r"(?<!심리)(?<!고민)(?<!장학)(?<!집단)(?:상담|면담)(?!센터|실|사|원)"
_KO_COUNSELED = (
    rf"{_KO_COUNSEL}(?:은|는|을|를|이|도|만)?(?:지금까지|여태|총|다|전부|모두|더|아직|벌써|나|내가|제가|둘다|한(?:거|것|게)|(?:한|두|세|네|[1-9])(?:번|회))*"
    r"(?:몇번|몇회|횟수|얼마나|남았|남은|남아|부족|모자|받았|받은(?:거|적|횟수)|했(?:어|나|니|는지|지|을|습|던)|채웠|채워|안했|못했|더(?:받아야|해야|필요)|받아야(?:하|되|돼|할|해)|해야(?:하|되|돼|할|해)|필요|끝(?:난|났|낸)|안한|안받은)"
    rf"|(?:몇번|몇회)(?:이나)?(?:의)?{_KO_COUNSEL}"
)
# 「D 받은 과목」. 「C언어 받은 거」의 C는 성적이 아니므로 바로 뒤에 받은·맞은이나 이하가 와야 한다. F는 아래 표에 따로 있다.
_KO_LOW = (
    r"(?:(?<![a-z])[cd](?:\+|0|제로|플러스|쁠)?|에프|(?:디|씨|시)(?:제로|플|쁠|플러스))(?:학점)?(?:를|을)?(?:받은|맞은|뜬|나온)(?:과목|수업|거|것|게|적)"
    r"|(?<![a-z])[cd](?:\+|0|제로|플러스|쁠)?이하"
)
_KO = _Rules(
    topics=(
        ("warning", _any(r"(?:학사|학업|성적)경고", r"학사경보", r"(?:^|[나저내제난])경고(?:를|가|는)?(?:지금|총|누적)?(?:몇번|몇회|받았|받은|맞았|떴|상태)", r"(?:^|[^가-힣]|[나저내제난])학고(?![사시급등교])", r"제적", r"퇴학")),
        ("extracurricular", _any(r"비교과", r"마일리지", r"비스킷", r"biskit", r"자기주도활동", r"취업진로", r"진로상담", r"진로교육", r"취업상담", _KO_COUNSELED)),
        ("required_courses", _any(
            r"전공필수", r"전필", r"교양필수", r"필수교양", r"교필", r"필수과목", r"필수교과", r"필수로", r"재수강",
            r"f(?:학점)?(?:를|을)?(?:받은|맞은|뜬|나온|인)?(?:과목|수업|거|것)", r"낙제", _KO_LOW, r"밀린(?:거|것|게|과목|수업)", r"밀렸", r"학기별로.*(?:짜|계획|정리)", r"(?:이수|수강)(?:계획|로드맵)", r"(?:다음|내년|돌아오는)(?:번)?(?:[12])?학기.*(?:들|듣|신청|추천|수강|과목|수업|시간표)",
            r"(?:무슨|어떤|어느)(?:과목|수업)", r"(?:과목|수업|수강|시간표)(?:을|를|좀)?추천", r"(?:뭐|뭘|무엇을|무얼)(?:를|부터|더)?(?:들어야|들을|들으면|듣지|듣는게|수강)",
            r"(?:안|못)들은(?:과목|수업|거|것|게)", r"(?:들어야|이수해야)(?:할|하는|되는|될)(?:과목|수업|거|것|게)", r"남은(?:과목|수업)", r"(?:과목|수업)(?:이|은|을)?(?:뭐|뭘|몇개|얼마나)?(?:가|나)?남",
            r"필수(?:는|은|가|이|를|을|중에|중)?(?:다)?(?:남은거|남았|부족|모자|안들|못들|들었|채웠|빠[트뜨]린|빠진)",
            r"(?<![a-z])f(?:학점)?(?:가|를|이|은|는)?(?:있|없|몇개|떴|떠|받았|맞았|나왔)", r"수강신청.*(?:뭐|뭘|무슨|어떤)",
        )),
        ("grades", _any(
            r"(?:(?<![a-z])[ab]|에이|비)(?:\+|0|제로|플러스|쁠)(?:를|을)?(?:받은|맞은|나온)(?:과목|수업|거|것|게|적)", r"성적", r"평점", r"평균학점", r"학점평균", r"gpa", r"몇점(?:을)?(?:받|맞)",
            r"(?<!이수)(?<!취득)(?<!졸업)(?<!전공)(?<!교양)(?<!선택)(?<!남은)(?<!필요한)(?<!총)학점(?:이|은|을)?(?:지금)?(?:몇점|몇이|몇인|몇임|몇일|어때|어떤가|어떻게돼|어떻게되|좋|낮|높|망)",
            r"(?:내|제|나의|저의)학점(?:좀)?(?:알려|보여|조회|확인|봐|뭐|얼마(?:야|예요|에요|인|임|$))",
        )),
        ("credits", _any(r"학점", r"기본전공", r"심화전공", r"심화트랙", r"트랙", r"(?:전공|교양).*초과", r"몇학기(?:가|를)?(?:나)?(?:더)?(?:남|다녀|들어야)")),
        ("graduation", _any(r"졸업", r"졸논", r"졸작", r"수료", r"사회봉사", r"요건(?:이|을|은)?(?:다)?(?:부족|충족|채|남|모자)", r"학적(?:정보|기록|상태)", r"이수(?:현황|상황|상태|율)")),
    ),
    blocked=_any(
        # 가정: 「받으면·이면」. 「하려면」은 가정이 아니다(가정이 아닌 다른 「~면」은 `_KO_AS_IS`가 먼저 지운다).
        r"(?<![려러화측방반])면(?!제|접|담|허|적|서|역|책)", r"경우", r"만약",
        # 때·절차·계산법
        r"언제(?!쯤?졸업)(?<!졸업언제)(?<!졸업은언제)(?<!졸업을언제)", r"기간", r"날짜", r"(?<!할)일정", r"마감", r"며칠", r"절차", r"서류", r"양식", r"누가", r"누구", r"담당", r"문의", r"전화", r"이의", r"정정", r"변경",
        r"취소", r"철회", r"계산(?!해줘|해주|좀해)", r"산출", r"환산", r"산정", r"반올림", r"상대평가", r"절대평가", r"비율", r"퍼센트", r"%",
        r"[abcd](?:\+|0|플러스|제로)(?:은|는|이|가)?(?:몇|평점|얼마)", r"올리(?:는|려)", r"높이(?:는|려)", r"바꾸", r"바꿔", r"등록", r"제출", r"신고", r"처리(?:돼|되|해|하)", r"영향",
        r"몇(?:학점|개|점|과목|회|번)?까지(?!들었|땄|채웠|했|이수했|모았)", r"인정(?!받은(?:과목|수업|학점|거|것|게)|된(?:과목|수업|학점|거|것|게)|받았|됐|되었)", r"면제", r"대체", r"개설", r"폐강", r"시험", r"과제", r"심사", r"징계", r"주제", r"다닐수", r"다녀도",
        r"\d+학점(?:넘게|이상|초과|을|까지|도)?(?:들을수|신청할수|들어도|가능)",
        # 규정·다른 사람·다른 제도
        r"제\d+조", r"학칙", r"규정", r"조항", r"친구", r"룸메", r"남친", r"여친", r"누나", r"오빠", r"지인", r"애들", r"동기(?:가|는|들)", r"선배", r"후배", r"언니", r"동생", r"지도교수(?!님?(?:과|와|랑|이랑|하고|의|한테)?(?:상담|면담))", r"위원회", r"교원", r"유학생", r"외국인", r"교환학생", r"편입", r"대학원", r"일반대원", r"석사", r"박사", r"복수전공", r"복전", r"부전공",
        r"다전공", r"융합전공", r"연계전공", r"조기졸업", r"일찍졸업", r"빨리졸업", r"유예", r"졸업(?:식|장|생|앨범|사진|여행|작품전|후(?!로)|한|했|하고(?!싶))", r"수료(?:생|증|식|후|한|했|상태|하고|요건|기준|조건)", r"학위", r"증명서", r"증명원", r"성적표(?:발급|출력|떼)", r"신입생", r"입학", r"(?<!직)전학(?!기|년)",
        r"휴학", r"복학", r"자퇴", r"전과(?!목)", r"교직", r"군대", r"입대", r"취업(?!진로|상담)", r"인턴", r"해외", r"연수", r"학점(?:교류|은행|이월|포기)", r"논문(?:은|을|의|는|도)?(?:어떻게|쓰|써|작성|형식|분량)", r"학군단", r"장학", r"등록금", r"기숙사", r"생활관", r"계절학기", r"계절수업", r"다른학과", r"타학과", r"타전공", r"다른전공", r"다른학교", r"타대",
        r"(?:받은|들은|않은|없는|있는|채운|인|된|한)(?:학생|사람|자는|자가|자도|애는|애가)", r"(?<!저)(?<!나)(?<!전)(?<!난)\d\d학번(?:은|들|이면|부터|의|도|이랑|하고|한테)", r"(?:된|한|않는|없|있)다(?:던데|는데|면서|며|고(?:하|들|해|그))", r"학년(?:은|이).*올라가", r"학생(?:은|들|이면|의)", r"없이", r"년만에", r"학기만에", r"출석", r"학번.*(?:상담|면담)", r"결석", r"교수님(?!(?:과|와|랑|이랑|하고|의|한테)?(?:상담|면담))",
    ),
    own=_any(
        r"(?:^|\s)(?:나|난|나는|나도|나만|나한테|나의|내|내가|내게|내꺼|내거|저|저는|저도|저의|저한테|제|제가|본인|본인의)(?=\s|$|[,.?!~])",
        rf"(?:^|\s)(?:나|내|저|제|난)(?=(?:{_KO_NOUN}))", r"(?:^|\s)전\s(?=졸업|학사경고|학고|뭐|뭘|얼마나|몇|앞으로|지금)",
    ),
    state=_any(
        r"남았", r"남은", r"남아", r"초과(?:됐|했|한|야|인)", r"완성", r"밀린", r"밀렸", r"반영(?:됐|되었|된|되어)", r"(?:걸로|것으로|걸루)(?:돼|되|나와|떠|뜨|나오|잡)", r"잡혀있", r"안한(?:거|것|게)", r"넘(?:는지|나|긴|어)", r"뭐나왔", r"들어갔", r"(?:이제|더|더는|더이상)안(?:들어|해|채워|받아)도(?:되|돼)", r"지금상태", r"이러다", r"이미들은", r"아직안(?:했|한|들|채|받)", r"다된(?:거|것)", r"남나", r"남음", r"남지", r"남는지", r"부족(?!하면)", r"모자라(?!면)", r"모자란", r"모자랄", r"빠진", r"빠졌", r"빠[트뜨]린", r"안들은", r"안들었", r"못들은", r"못들었", r"미이수", r"못채",
        r"안채", r"더(?:들어야|채워야|필요|있어야|해야|따야|모아야|받아야|들으면|채우면|들어야)", r"채웠", r"충족했", r"충족됐", r"충족되었", r"충족한", r"충족하(?:고있|는지|나|니)", r"충족돼", r"넘었", r"통과했", r"다들었", r"이수했", r"이수한", r"땄", r"딴거",
        r"받았", r"받은적", r"받은(?:과목|수업|거|것|횟수)", r"맞았", r"맞은", r"걸렸", r"걸린", r"떴", r"모았", r"모은", r"들었(?:어|지|나|는지|니|습)", r"대상(?:이야|인가|이에요|이예요|맞|일까|입니까|이니|인지)", r"이대로",
        r"지금까지", r"여태", r"멀었", r"(?:다음|내년|돌아오는)(?:번)?(?:[12])?학기.*(?:들어야|들을|들으면|듣|추천|과목|시간표.*(?:넣|짜|뭐|뭘))",
        r"다했(?:어|나|니|는지|지|을|습)", r"다찼", r"찼(?:어|나|는지|니|을)", r"비었", r"비어", r"덜(?:들|채|이수)", r"메[꾸꿨]",
        r"(?:채운|들은|이수한|끝낸)(?:거|건|게|것|지)(?!같)(?=야|가|맞|지|인|$)", r"다끝(?:났|낸)",
    ),
    hint=_any(
        r"학기별로.*(?:짜|계획)", rf"{_KO_COUNSEL}한(?:거|것|게)(?:는|은|이|가)?(?:총|지금까지)?(?:몇번|몇회)", r"졸업(?:요건|조건)(?:을|를)?(?:하나씩|전부|다|모두|항목별로|싹)+(?:체크|점검)", r"된(?:거|것)안된(?:거|것)",
        rf"{_KO_COUNSEL}(?:은|는|을|를)?(?:지금까지|총)?(?:몇번|몇회)(?:이나)?(?:했|받았|받은|한거)", rf"{_KO_COUNSEL}(?:을|를)?(?:한|받은)?횟수",
        r"졸업(?:이)?(?:가능(?!한지기준|하려면)|할수있|될까|되나|되겠|되려나|돼\??$|못하|못할|할까|하겠|가능성)", r"졸업(?:요건|조건|기준)?(?:체크|진단|점검|검사|시뮬|상태|현황|준비|충족률|충족도|충족여부|달성률|진행률|진행상황)", r"졸업(?:까지|하려면|하기위해|할려면|하려고|하고싶|을하려면|을위해).*(?:뭐|뭘|무엇|무슨|어떤|몇|얼마|어떻게|할일|할거|정리)", r"졸업.*문제(?:없|있)",
        r"언제쯤?졸업", r"졸업언제",
        r"(?:몇|얼마나|어느정도)(?:학점|점|과목|개|회|번)?(?:을|를|이나|더)*(?:들어야|채워야|따야|필요|들으면|모아야|이수해야|올려야|해야|들었|땄|모았)", r"(?:취득|이수|총|누적)학점",
        r"(?:성적|평점|평균학점|gpa|학점)(?:이|은|을|를|좀|표|평균|은지금|이지금)*(?:알려|보여|조회|확인(?!방법|기간|은|하는)|몇|얼마|어때|어떤|어떻게|좀봐|봐줘|뭐|말해|정리|요약|궁금)", r"(?:이번|지난|저번|직전|최근|마지막)학기(?:에|의)?(?:성적|평점|학점|gpa)",
        r"[1-4]학년(?:[12]학기)?(?:때|에|의)?(?:성적|평점|학점|gpa)", r"20\d\d(?:학년도|년도?)?(?:[12]학기)?(?:에|의)?(?:성적|평점|학점|gpa)", r"(?:과목|수업)(?:성적|학점)",
        r"학사경고(?:이?야|인가|인지|상태|위험|뜰|뜬|뜨나|조회|기록|이력|맞)", r"학사경고(?:는|가|를)?(?:누적|총|통산)?(?:몇번|몇회|횟수)(?!에|만에)", r"제적(?:당하|당해|되나|돼|될|위험)",
        r"(?:비교과|마일리지)(?:점수|포인트)?(?:를|을|는|은|가|이|도)?(?:지금|현재|총)?(?:뭐|뭘|무엇|무슨|어떤|몇|얼마|추천|현황|조회|점수|채우|채워|어떻게|알려|보여)", r"비교과(?:프로그램|활동)(?:을|를|좀)?추천",
        r"(?:전공필수|전필|교양필수|교필|필수과목|필수교양|필수교과)(?:과목|수업)?(?:을|를|은|는|이|가|좀|들|에)?(?:뭐|뭘|무슨|어떤|몇|목록|리스트|알려|보여|추천|조회|현황|들어야|체크)",
        r"재수강(?:을|를|이|은)?(?:뭐|뭘|무슨|어떤|몇|해야|할과목|필요|과목|할거|할게|할만한|할수있는(?:과목|거|게)|가능한(?:과목|거|게)|대상|추천|목록)", r"(?<![a-z])f(?:학점)?(?:가|를|이|은|는)?(?:있|없|몇개)", r"수강신청.*(?:뭐|뭘|무슨|어떤)", r"f(?:학점)?(?:를|을)?(?:받은|맞은|뜬|나온|인)?(?:과목|수업|거|것)", r"낙제(?:한|과목)", r"(?:다음|내년|돌아오는)(?:번)?(?:[12])?학기", r"(?:무슨|어떤|어느)(?:과목|수업)",
        r"(?:과목|수업|수강|시간표)(?:을|를|좀)?추천", r"(?:뭐|뭘|무엇을|무얼)(?:를|부터|더)?(?:들어야|들을|들으면|듣지|듣는게|수강)", r"(?:들어야|이수해야)(?:할|하는|되는|될)(?:과목|수업|거|것|게)", r"학적(?:정보|기록|상태)",
    ),
    rule=_any(
        r"뭐야", r"뭐에요", r"뭐예요", r"뭐임", r"뭐지", r"뭐냐", r"뭔가요", r"뭔데", r"뭔지", r"무엇인", r"무엇이", r"무슨뜻", r"뜻", r"의미", r"개념", r"정의", r"차이", r"왜", r"이유", r"기준", r"조건", r"자격", r"의무", r"꼭", r"반드시", r"인정", r"종류", r"제도",
        r"최대", r"최소", r"이상이어야", r"이상이여야", r"이상이", r"몇까지", r"제한", r"필수인", r"필수야", r"해도(?:돼|되)", r"(?<!졸업)(?<!졸업을)할수있(?:어|나|는지|을까|습|니|음)", r"필요한(?:학점|평점|점수|마일리지)", r"원칙", r"보통", r"일반적", r"졸업(?:요건|학점|조건)(?:은|을|이|좀)?(?:알려|설명|말해|보여)", r"졸업학점(?:은|이|을)?(?:총)?(?:몇|얼마)", r"졸업하려면.*몇(?:학점|점)이(?:야|에요|예요|지|죠|냐)", r"설명해", r"예시",
        # 기준이 되는 값을 묻는 말: 몇 점부터·얼마 미만·몇 번 받아야 제적
        r"(?:몇|얼마)(?:점|학점|회|번|개|이)?(?:부터|미만|이하|밑|아래)", r"(?:받아야|맞아야)(?:제적|퇴학|학사경고|학고)", r"학사경고(?:를|가)?(?:받는|뜨는|나오는|주는|되는)",
        r"(?:학사경고|학고)(?:는|은|가)?(?:평점|학점|성적|gpa)", r"(?:평점|학점|성적|gpa)(?:이|은|는)?(?:몇|얼마).*(?:학사경고|학고)", r"상한|하한",
    ),
    course=_any(
        r"들었", r"들은", r"들어갔", r"들어야", r"들으려면", r"듣고싶", r"이수", r"수강", r"받았", r"받은", r"학점", r"성적", r"점수", r"나왔", r"패스", r"통과", r"재수강", r"다시들", r"남았",
        r"반영", r"(?:전공)?필수(?:야|인가|예요|에요|임|지|맞)", r"전필", r"먼저", r"선수과목", r"선이수", r"몇학년", r"했(?:나|어|지|었)", r"땄", r"안했", r"빠졌", r"빠진",
    ),
    place=_any(r"어디(?!까지)", r"신청(?!할때|할과목|.*(?:뭐|뭘|무슨|어떤))", r"방법", r"확인은", r"사이트", r"링크", r"홈페이지"),
    filler=frozenset("""
        그럼 그러면 그리고 그건 그거 그걸 그것도 그게 그중 그중에 그중에서 근데 그런데 그래서 이건 이거 이걸 이제 지금 일단 우선 먼저 혹시 또 좀 더 다 만
        나 난 나는 내 내가 저 저는 제가 제 은 는 이 가 도 을 를 에 에는 엔 때 때는 이랑 랑 하고 와 과 말고 요
        뭐 뭘 뭐를 뭐가 뭐부터 뭘로 무엇 무엇을 무엇부터 무얼 어떻게 어떡해 어떡하지 어떡하죠 어떤 어떤거 어떤걸 어떤게 무슨 어디 어디서 어디에서 어디로
        몇 몇개 몇번 몇번이나 몇회 몇점 몇점이나 몇학점 몇과목 얼마 얼마나 얼마큼 어느정도 왜 과목 과목부터 수업 거 걸 게 것 건 지 아직 이미 전부 모두
        부족한 부족해 부족해요 부족하지 부족한데 부족하나 부족한가 부족한지 모자란 모자라 모자라요 모자라나 모자란지
        남은 남는 남아 남나 남지 남았어 남았어요 남았지 남았죠 남았나 남았나요 남았니 남았는지 남았을까
        필요해 필요하지 필요한 필요한가요 채워 채워야 채우지 채우나요 채우면 채울까 채울 채우려면 채워요 메워 메꿔
        채운 채웠어 채웠어요 채웠지 채웠나 채웠나요 채웠니 채웠는지 채웠을까 들은 들었어 들었어요 들었나 들었나요 들었니 들었는지
        이수한 이수했어 이수했나 이수했나요 이수했는지 충족한 충족했어 충족했나 충족했나요 충족했는지 끝낸 끝났어 끝났어요 끝났나 끝났나요 끝났는지
        했어 했나 했나요 했니 했는지 했지 하나 선택 중에 중 둘 제일 가장 급해 급한 급하지 하나씩 차근차근 쉽게
        찼어 찼나 찼나요 찼는지 비었어 비었나 비었나요 비었는지 비어 덜 메꿨어 메꿨나
        들어야 들어야지 들으면 들을까 듣지 들어 들어요 듣나요 신청해 신청하지 해 해야 해야지 해야해 해야돼 해야되 해야하지 해야하나 해야하나요 해야해요 해야돼요
        하면 하지 하죠 할까 할까요 하나요 하는데 할 수 있어 있지 있나 있나요 있는지 있을까 돼 돼요 되 되지 되죠 되나 되나요 될까 야 인가 인가요 맞아 맞나 맞나요 맞지 맞죠
        알려줘 알려줘요 알려주세요 자세히 구체적으로 말해줘 보여줘 봐줘 봐 확인 확인해줘 체크해줘 추천해줘 추천 설명해줘 정리해줘 가르쳐줘
        방법은 방법 해결 해결해 해결하지 해결책 첫 순서 순서로 순으로 대로
    """.split()),
)

# ---------------------------------------------------------------------------
# 영어: 낱말 경계로 찾는다.
# ---------------------------------------------------------------------------

_EN_COURSES = r"(?:courses?|class(?:es)?|subjects?|modules?)"
_EN = _Rules(
    topics=(
        ("warning", _any(r"\bacademic (?:warnings?|probation|standing)\b", r"\bprobation\b", r"\bexpel\w*", r"\bexpulsion\b", r"\bdismiss\w*", r"\bkicked out\b", r"\bwarnings?\b")),
        ("extracurricular", _any(r"\bextra ?-?curricul\w*", r"\bnon ?-?curricul\w*", r"\bco ?-?curricul\w*", r"\bmileage\b", r"\bbiskit\b", r"\bcareer (?:counsel\w*|educat\w*|consult\w*)", r"\b(?:advis[oe]r|professor|faculty)(?:'s)? (?:counsel\w*|consult\w*|meetings?)", r"\bcounsel\w* (?:sessions? )?with my (?:advis[oe]r|professor)")),
        ("required_courses", _any(
            rf"\b(?:required|mandatory|compulsory|core)(?: major| general education| gen ed)? {_EN_COURSES}", r"\brequired majors?\b", r"\brequired (?:major )?ones\b", r"\bre-?tak(?:e|es|ing|en)\b", rf"\bfail(?:ed|ing)?\b.*\b{_EN_COURSES}", rf"\b{_EN_COURSES}.*\bfail(?:ed|ing)?\b",
            r"\bdid i fail\b", r"\bf'?s\b", r"(?<!graduate )(?<!graduate in )(?<!graduate by )\bnext (?:semester|sem|term|year)\b", rf"\b(?:which|what|recommend|suggest)(?: \w+)? {_EN_COURSES}", rf"\b{_EN_COURSES} (?:should|do|must|have|am|left|remaining|to take|that i|i )", rf"\b(?:missing|remaining|left) {_EN_COURSES}", r"\bwhat (?:should|do) i (?:have to |need to )?take\b",
        )),
        ("grades", _any(r"\bc?gpa\b", r"\bgrades?\b", r"\bmarks\b", r"\btranscripts?\b", r"\bgrade point\b", r"\bscores?\b")),
        ("credits", _any(r"\bcredits?\b", r"\bcredit hours?\b", r"\b(?:basic|core|advanced) major\b", r"\btracks?\b")),
        ("graduation", _any(r"\bgraduat\w*", r"\bthesis\b", r"\bcommunity service\b", r"\bmy degree\b", r"\brequirements?\b.*\b(?:missing|short|left|remaining|met|meet|fulfil\w*|complete\w*|lack\w*)\b", r"\b(?:missing|short|left|remaining|meet|met|fulfil\w*|lack\w*)\b.*\brequirements?\b", r"\bacademic record\b")),
    ),
    blocked=_any(
        r"\bif\b", r"\bagar\b", r"\byadi\b", r"\bchh?utt?i\b", r"\bunless\b", r"\bsuppose\b", r"\bin case\b", r"\bwhen\b(?! (?:can|will|do|could|might) i (?:be able to |finally )?graduate)", r"\bdeadline\b", r"\bperiod\b", r"\bhow (?:is|are|was|does|do you)\b(?! (?:my|i))", r"\bcalculat\w*", r"\bconvert\w*", r"\bappeal\w*", r"\bdisput\w*", r"\bobject(?:ion|ing)?\b",
        r"\bhow (?:do|can|should|could|would|to)(?: i| we)? (?:\w+ )?(?:apply|book|schedule|arrange|reserve|register|enrol\w*|re-?take|check|view|see|access|find|get|obtain|change|drop|withdraw|request|submit|contact|improve|raise|increase|boost|correct|cancel|print|download)\b", r"\bsubmit\w*",
        r"\bcertificat\w*", r"\bdiploma\b", r"\bscholarship\w*", r"\btuition\b", r"\bleave of absence\b", r"\bleave\b", r"\btransfer\w*", r"\bexchange\b", r"\bgraduate (?:school|student|program|course)\w*", r"\bmaster'?s\b", r"\bphd\b", r"\bdoctor\w*", r"\bdouble major", r"\bminor\b",
        r"\bfriends?\b", r"\broommates?\b", r"\b(?:mer|apn)[aei] (?:\w+ )?(?:bhai|behe?n|bahan|dost|cousin|senior|junior)\b", r"\bus(?:ko|ka|ke|ki)\b", r"\bearly\b", r"\bwithout\b", r"\bwith (?:a |an )?\d", r"\bceremony\b", r"\bpostpon\w*", r"\bdefer\w*", r"\bpolic(?:y|ies)\b", r"\bregulations?\b", r"\brules?\b", r"\barticle \d", r"\bstudents?\b", r"\bfreshm[ae]n\b", r"\bsummer\b", r"\bwinter\b", r"\bdorm\w*", r"\bprofessors?\b",
        r"\bcan i (?:still )?re-?take\b", r"\bam i allowed\b", r"\bcan i take (?:up|more|at most|\d+)\b", r"\bcredits? can i (?:take|register|enrol)", r"\bper semester\b", r"\bmaximum\b", r"\bmax\b", r"\bis it possible\b", r"\bdo(?:es)? .* count\b", r"\bafter (?:i )?graduat\w*", r"\bjobs?\b", r"\bemploy\w*", r"\binternships?\b", r"\bexams?\b", r"\bthesis (?:format|topic|length)\b",
    ),
    own=_any(
        r"\b(?:my|mine|i'm|im|i've|ive|me|myself)\b", r"\b(?:mera|meri|mere|mujhe|mujhko|maine)\b", r"\b(?:hoon|pa{1,2}ung[ai]|ja{1,2}ung[ai]|karun?|lun?|loon)\b",  # 로마자로 쓴 힌디어 「나의·나에게」와 「내가 ~하다」
        r"\b(?:am|have|did|will|would|was) i\b", r"\bi (?:am|have|had|still|got|failed|need|earned|took|passed|completed)\b", r"\bdo i (?:still |already )?(?:have|need|meet|qualify)\b",
    ),
    state=_any(r"\bleft\b", r"\b(?:are|is) (?:they|it) (?:all )?(?:done|complete\w*|finished)\b", r"\bbaa?ki\b", r"\bremain(?:ing|s)?\b", r"\bmissing\b", r"\bshort\b", r"\black(?:ing)?\b", r"\bstill need\w*\b", r"\bso far\b", r"\bmore credits?\b", r"\bfulfilled\b", r"\bnot (?:yet )?(?:taken|completed|met)\b",
        r"\b(?:have|did|am) i (?:\w+ )?(?:finish\w*|complet\w*|fulfil\w*|done)\b", r"\bi (?:still )?need more\b", r"\bdo i (?:still )?need (?:any )?more\b", r"\bi have enough\b", r"\bis my (?:\w+ ){1,2}(?:complete|completed|finished|done)\b"),
    hint=_any(
        r"\bi\b", r"^(?:please )?(?:show|see|view|display|give|tell|list|check)(?: me)?(?: the| all)? (?:\w+ )?(?:grades?|transcript|gpa|credits?)\b", r"\bgraduation (?:check|status|progress|audit)\b", r"^(?:gpa|grades|transcript|current gpa|cumulative gpa|academic record)\??$",
        r"\brecommend\w*\b", r"\b(?:last|this|previous|latest) (?:semester|term)'?s? (?:grades?|gpa)\b", r"\bgraduation requirements? (?:check|met)\b",
    ),
    rule=_any(
        r"\bwhat(?:'s| is| are| does| do)? (?:a|an|the)\b", r"\bwhat(?:'s| is| are) (?:academic|extracurricular|graduation|required|gpa|credit|mileage|biskit|re)", r"\bmean(?:s|ing)?\b", r"\bdefin\w*", r"\bexplain\b", r"\bminimum\b", r"\bat least\b", r"\bcriteri\w*", r"\bstandards?\b", r"\bdifference\b", r"\bwhy\b", r"\bis there\b", r"\bare there\b",
        r"\bgraduation requirements\b", r"\brequirements? (?:for|to)\b", r"\bneeded to\b", r"\brequired to\b", r"\bnecessary\b",
    ),
    course=_any(r"\b(?:take|taken|took|pass|passed|finish|finished|complete|completed|done|grades?|get|got|re-?tak\w*|prerequisites?|required|credit|still need|liya|li|kiya|pass|lena|lun)\b"),
    place=_any(r"\bwhere\b", r"\bapply\b", r"\bwebsite\b", r"\blink\b"),
    filler=frozenset([" ", "'", *"""
        and so ok okay then now well but please what which how where when many much more else one ones do does did should can could must need needs have has to
        i me my am is are it them that those these this the a in for of about on at from with there any all still yet already first next exactly specifically
        fill fix make up complete completed finish finished done fulfill fulfilled enough cover earn earned get take taken meet satisfy solve improve
        left remain remaining missing short lacking tell show list explain detail details start step steps course courses class classes s
    """.split()]),
)

# ---------------------------------------------------------------------------
# 중국어: 번체를 간체로 바꾸고 띄어쓰기를 지운 글에서 찾는다.
# ---------------------------------------------------------------------------

_ZH = _Rules(
    topics=(
        ("warning", _any(r"学业警告", r"学事警告", r"学业预警", r"学警", r"警告", r"开除", r"除籍", r"劝退", r"被退学")),
        ("extracurricular", _any(r"非学科", r"课外", r"里程", r"第二课堂", r"非教科", r"职业咨询", r"就业(?:教育|咨询|指导)", r"(?:教授|导师)的?(?:咨询|面谈)", r"biskit")),
        ("required_courses", _any(r"必修", r"重修", r"挂科", r"挂了", r"不及格", r"(?:下|明年)(?:个|一)?学期(?!(?:我|就|能|不|可以|否|够|顺利|正常)*毕业)", r"(?:什么|哪些|哪几门|几门|哪门)课", r"课(?:程)?(?:没|还没|未)(?:修|上|学)", r"(?:没|未)(?:修|上|学)(?:完)?的课", r"推荐.*课", r"选课推荐")),
        ("grades", _any(r"成绩", r"绩点", r"平均分", r"均分", r"gpa")),
        ("credits", _any(r"学分", r"(?:基础|基本)专业", r"专业基础", r"(?:深化|进阶|高级)专业", r"专业(?:深化|方向)")),
        ("graduation", _any(r"毕业", r"延毕", r"结业", r"论文", r"社会服务", r"毕得了业", r"学籍(?:信息|记录)")),
    ),
    blocked=_any(
        r"如果", r"要是", r"假如", r"若是", r"的话", r"什么时候(?!.{0,3}毕业)", r"何时(?!.{0,3}毕业)", r"几号", r"截止", r"期限", r"怎么(?:算|计算|申请|办理|查询|查|换算|提高|提升|报名)", r"如何(?:算|计算|申请|办理|查询|换算|提高|提升)", r"计算", r"申请", r"申诉", r"异议", r"更正", r"修改", r"取消", r"证明",
        r"奖学金", r"学费", r"休学", r"复学", r"转专业", r"转学", r"插班", r"编入", r"研究生", r"硕士", r"博士", r"双专业", r"双学位", r"辅修", r"提前毕业", r"早毕业", r"延期毕业", r"延毕", r"毕业典礼", r"毕业证", r"朋友", r"同学", r"室友", r"学长", r"学姐", r"留学生", r"交换生", r"新生", r"学生(?:会|要|应|如|被|的|需)",
        r"重修(?:之后|后|以后)", r"规定", r"规则", r"条例", r"学则", r"第\d+条", r"会怎样", r"会怎么样", r"有什么后果", r"后果", r"(?<!我)会被", r"最多", r"暑期", r"季节学期", r"宿舍", r"可以重修吗", r"能重修吗", r"老师", r"教授(?!的?(?:咨询|面谈))", r"不写论文", r"没有论文", r"毕业(?:后|以后|之后|照|证|论文怎么)", r"找工作", r"工作", r"就业(?!教育|咨询|指导)", r"考试", r"认定",
    ),
    own=_any(r"我", r"本人", r"俺"),
    state=_any(
        r"还差", r"还剩", r"还需", r"还要", r"还缺", r"还有(?:多少|几|哪些|什么)", r"差多少", r"剩多少", r"剩下", r"剩余", r"缺(?:多少|什么|哪些|几)", r"没修", r"未修", r"没上", r"没完成", r"未完成", r"不足", r"够(?:不够|了吗|吗|了没)", r"目前", r"到现在", r"至今", r"已(?:经)?(?:修|获得|拿)",
        r"(?:修|选)(?:完|满|够|齐)了", r"完成了(?:吗|没)", r"达标了",
    ),
    hint=_any(
        r"(?:查看|看看|看一下|查一下|显示|告诉|给).{0,4}(?:成绩|绩点|gpa|学分)", r"成绩单", r"(?:成绩|绩点|gpa|平均分)(?:是)?(?:多少|怎么样|如何|呢)?$", r"(?:上|这|本|最近)(?:个|一)?学期(?:的)?(?:成绩|绩点)", r"(?<!才)能(?:不能)?(?:顺利)?毕业(?:吗)?$", r"可以毕业(?:吗)?$", r"毕业(?:检查|诊断|进度|情况)", r"推荐",
        r"(?:下|明年)(?:个|一)?学期(?:要|该|应该|需要)?(?:选|修|上|学|听)", r"需要重修(?:的|哪|什么|吗)", r"要重修(?:的|哪|什么)", r"挂(?:科|了)(?:的|哪|几)",
    ),
    rule=_any(r"是什么", r"什么是", r"什么意思", r"含义", r"意思", r"标准", r"条件", r"资格", r"至少", r"最少", r"最低", r"以上", r"为什么", r"区别", r"毕业要求(?:有哪些|是|$)", r"有哪些(?:要求|条件)", r"可以吗", r"解释", r"介绍", r"制度"),
    course=_any(r"(?:修|学|上|选|考)(?:过|了|完)", r"成绩", r"重修", r"先修", r"必修", r"没(?:修|学|上|选)", r"通过", r"及格", r"挂", r"要(?:修|学|上|选)"),
    place=_any(r"哪里", r"在哪", r"网站", r"链接", r"怎么(?!样)"),
    filler=frozenset("""
        那 那么 然后 还有 另外 好 好的 请 请问 我 我的 该 应该 要 需要 得 怎么 如何 怎样 怎么样 什么 哪些 哪个 哪门 哪里 几 几门 多少 先 再 才 能 可以
        补 补足 补齐 补上 凑 凑够 修 选 上 学 完成 解决 办 做 达到 满足 弥补 填 填补 还 差 剩 剩下 缺 课 课程 门 具体 详细 说明 说 告诉 一下 呢 吗 啊 呀 的 了 这 这个 这些 它
        从 开始 到 吧 是 些 部分 够 不够 够不够 完 满 齐 没 没有 都 已 已经 目前 现在 和 跟 达标 次 几次
    """.split()),
)

# ---------------------------------------------------------------------------
# 힌디어: 띄어 쓴 낱말로 찾는다. 파이썬의 \b와 \w는 모음 기호(मेरा의 े, ा)를 글자로 보지 않아 낱말 한가운데를
# 경계로 잡으므로 쓰지 않는다. 대신 앞뒤가 빈칸인지 본다. 표와 질문은 `one_spelling`으로 같은 꼴로 맞춘 뒤 견준다.
# ---------------------------------------------------------------------------

_HI_COURSES = r"(?:कोर्स(?:ेस|ों|ेज)?|विषय(?:ों)?|क्लास(?:ेस|ें)?|सब्जेक्ट(?:्स|स)?|पेपर(?:्स|स)?)"
_HI_GRADUATE = r"ग्र[ेै]जु[एऐ](?:शन|सन|ट)"  # 「졸업·졸업하다」를 적는 여러 꼴
_HI_WARNING = r"व[ॉाो]र्निंग"
_HI_KIN = r"(?:भाई|बहन|दोस्त|कजिन|सीनियर|जूनियर|साथी|क्लासमेट|रूममेट)\S*"


def _whole(*patterns: str) -> str:
    """낱말 단위로 찾는 힌디어 규칙. 앞뒤가 빈칸이거나 글의 처음·끝이어야 한다."""
    return rf"(?<!\S)(?:{'|'.join(map(one_spelling, patterns))})(?!\S)"


def _words(*patterns: str) -> re.Pattern:
    return re.compile(_whole(*patterns))


_HI = _Rules(
    topics=(
        ("warning", _words(r"चेता?वनी", r"चेता?वनियां", _HI_WARNING, r"warning", r"प्रोबेशन", r"निष्कासन", r"निष्कासित", r"नाम (?:कट|काट)\S*")),
        ("extracurricular", _words(r"पाठ्येतर", r"पाठ्येत्तर", r"एक्स्ट्रा ?-?करिकुलर", r"माइलेज", r"biskit", r"बिस्किट", r"(?:करियर|सलाहकार|एडवाइजर) (?:शिक्षा|परामर्श|काउंसलिंग|काउंसिलिंग)", r"(?:सलाहकार )?(?:प्रोफेसर|एडवाइजर) (?:से|के साथ|का|की) (?:परामर्श|काउंसलिंग|काउंसिलिंग|मीटिंग)")),
        ("required_courses", _words(
            rf"(?:अनिवार्य|जर[ुू]री|क(?:ं|म्)पल्?सरी|मैंडेटरी)(?: \S+)? {_HI_COURSES}", r"क(?:ं|म्)पल्?सरी (?:में|वाले|वाली)", rf"{_HI_COURSES} (?:अनिवार्य|जर[ुू]री)", r"मेजर अनिवार्य", r"रीटेक", r"री-टेक", r"दोबारा", r"फिर से (?:ले|लेना|लेने|पढ)\S*", r"फेल", r"f",
            rf"अगले (?:सेमेस्टर|सेम|साल|सत्र)(?!(?: (?!क्या|कौन|ले|लू)\S+){{0,3}} {_HI_GRADUATE})", rf"(?:कौन|कौनसे|कौनसा|कौन-सा|कौन-से|कौन सा|कौन से|कौन सी|क्या|कितने|बाकी|बचे|बचे हुए|छूटे|छूटे हुए) {_HI_COURSES}", rf"{_HI_COURSES} (?:बाकी|बचे|बचा|बची|छूट\S*|लेने|लेना|लूं|चुनूं)",
        )),
        ("grades", _words(r"ग्रेड(?:्स|स|ों)?", r"gpa", r"cgpa", r"जीपीए", r"सीजीपीए", r"अंकपत्र", r"मार्क्स", r"मार्कशीट", r"ट्रांसक्रिप्ट", r"रिजल्ट", r"परिणाम", r"औसत", r"[एऐ]वरेज", r"(?:कितने|कम|ज्यादा|अच्छे|खराब) नंबर", r"नंबर (?:मिले|मिला|आए|आये|आया)")),
        ("credits", _words(r"क्रेडिट(?:्स|स|ों)?", r"credits?", r"(?:बेसिक|एडवांस्ड|मूल|उन्नत) मेजर", r"ट्रैक")),
        ("graduation", _words(_HI_GRADUATE, r"थीसिस", r"समाज सेवा", r"पास ?-?आउट", r"स्नातक", r"डिग्री", r"graduat\S*", r"(?:मेरा|अपना) (?:छात्र |शैक्षणिक |स्टूडेंट )?रिकॉर्ड")),
    ),
    blocked=_words(
        r"अगर", r"यदि", r"मान लो", r"मान लीजिए", rf"(?<!शन )(?<!ट )(?<!आउट )कब(?! (?:तक )?(?:मैं |मेरा |मेरी )?(?:{_HI_GRADUATE}|पास ?-?आउट|स्नातक|डिग्री))", r"तारीख", r"आखिरी तारीख", r"अंतिम तिथि", r"समय सीमा", r"डेडलाइन", r"अवधि", r"कैसे (?:गिन|निकाल|कैलकुलेट|बदल|जोड)\S*", r"गणना", r"(?<!के )(?<!मेरे )हिसाब", r"कैलकुलेट", r"गिन\S* (?:जा|हो)\S*", r"जुड़\S*", r"शामिल", r"अपील", r"आपत्ति", r"शिकायत",
        r"आवेदन", r"अप्लाई", r"रजिस्टर", r"रजिस्ट्रेशन", r"पंजीकरण", r"जमा (?:कर\S*|किया|की|होना|होने|होगा|होगी)", r"सर्टिफिकेट", r"प्रमाण ?पत्र", r"प्रमाण-पत्र", r"छात्रवृत्ति", r"स्कॉलरशिप", r"फीस", r"शुल्क", r"छुट्टी", r"ट्रांसफर", r"एक्सचेंज", r"मास्टर्स?", r"पीएचडी", r"phd", r"स्नातकोत्तर", r"डबल मेजर", r"दोहरा मेजर", r"माइनर",
        rf"(?:मेर[ाेी]|अपन[ाेी]|उसका|उसके|उसकी) (?:\S+ )?{_HI_KIN}", r"दोस्त\S*", r"रूममेट", r"जल्दी", r"बिना", r"समारोह", r"टालना", r"नीति", r"नियम(?:ों|ावली)?", r"विनियम", r"अनुच्छेद", r"धारा", r"छात्र(?:ों|ा|ाओं)?(?! रिकॉर्ड)", r"विद्यार्थी\S*", r"फ्रेशर\S*", r"समर", r"विंटर", r"गर्मी", r"सर्दी", r"छात्रावास", r"हॉस्टल", r"प्रोफेसर(?! (?:से|के साथ|का|की)? ?(?:परामर्श|काउंसलिंग|काउंसिलिंग))\S*", r"शिक्षक\S*",
        r"अधिकतम", r"मैक्सिमम", r"ज्यादा से ज्यादा", r"प्रति सेमेस्टर", r"हर सेमेस्टर", r"नौकरी", r"जॉब", r"इंटर्नशिप", r"परीक्षा\S*", r"एग्जाम\S*", r"(?<!इस सेमेस्टर )के बाद", r"(?:ले|कर|मिल) सकता है क्या", r"मान्य", r"क्या होगा", r"(?:हो|मिल|जा)त[ाीे] (?:है|हैं)", r"ऐसे में", r"ऐसी (?:हालत|स्थिति) में", r"\S+ने पर",
        rf"(?!हूं)\S+[ूऊ]ं तो(?!(?: \S+){{0,2}} {_HI_GRADUATE})",  # 「내가 ~하면」
    ),
    own=_words(r"मैं", r"मैंने", r"मैने", r"मेरा", r"मेरी", r"मेरे", r"मेरेको", r"हमर[ाीे]", r"मन्नै", r"मुझे", r"मुझको", r"मुझसे", r"मुझपर", r"मुझ", r"अपना", r"अपनी", r"अपने", r"हूं", r"my", r"mera", r"meri", r"mere", r"mujhe"),
    state=_words(
        r"बाकी", r"बचा", r"बचे", r"बची", r"बच", r"(?<!से )कम(?! से कम)", r"कमी", r"अधूरा", r"अधूरे", r"अधूरी", r"छूटा", r"छूटे", r"छूटी", r"छूट", r"अब तक", r"अभी तक", r"पूरा (?:हुआ|हो|किया|कर)", r"पूरे (?:हुए|हो|किए|कर)", r"पूरी (?:हुई|हो|की|कर)", r"और (?:कितना|कितने|कितनी|क्या|चाहिए|लेना|लेने)",
        r"(?:कितना|कितने|कितनी) और", r"नहीं (?:लिया|लिए|ली|किया|किए|की|हुआ|हुई|हुए)", r"मिली है", r"मिल चुकी", r"मिला है", r"मिले हैं",
    ),
    hint=_words(
        r"सकता", r"सकती", r"सकते", r"पाऊंगा", r"पाऊंगी", r"लूं", r"करूं", r"चुनूं", r"जाऊंगा", r"जाऊंगी", r"दिखाओ", r"दिखाइए", r"दिखाएं", r"दिखा", r"बताओ", r"बताइए", r"बताएं", r"बता", r"देखना", r"देखें", r"सुझाव", r"सुझाओ", r"सुझाइए",
        r"(?:पिछले|इस|आखिरी|अंतिम) सेमेस्टर", rf"{_HI_GRADUATE} (?:जांच|चेक|स्थिति|स्टेटस)", r"स्थिति",
    ),
    rule=_words(
        r"क्या (?:है|हैं|होता|होती|होते)", r"मतलब", r"अर्थ", r"परिभाषा", r"समझा\S*", r"न्यूनतम", r"कम से कम", r"मानदंड", r"मापदंड", r"शर्त(?:ें|ों)?", r"मानक", r"अंतर", r"फर्क", r"क्यों", r"जरूरत", r"कितने (?:क्रेडिट|अंक) (?:चाहिए|जरूरी|लगते|होते)", r"योग्यता", r"पात्रता", r"अनिवार्य है", r"जरूरी है",
    ),
    course=_words(r"लिया", r"लिए", r"ली", r"ले", r"किया", r"की", r"पास", r"ग्रेड", r"पूरा", r"लेना", r"दोबारा", r"पढ़ा", r"पढ़ी", r"अनिवार्य", r"पहले", r"फेल"),
    place=_words(r"कहां", r"वेबसाइट", r"साइट", r"लिंक"),
    filler=frozenset([" ", *one_spelling("""
        और तो फिर अब अच्छा ठीक है हैं हूँ था थे थी हो होगा होगी होंगे हुआ हुई हुए क्या कौन सा से सी कौन-सा कौन-से कितना कितने कितनी कैसे कहाँ कब यह ये वह वो वे उस उसे उसका उसकी उसके इस इसे इसका इसकी इसके उन इन
        का की के को में पर से तक ही भी मैं मेरा मेरी मेरे मुझे अपना अपनी अपने मैंने बाकी बचा बचे बची बच कम कमी अधूरा अधूरे अधूरी और-भी ज़्यादा थोड़ा सब सभी कुछ एक दो
        पूरा पूरे पूरी करना करने करूँ कर किया किए की-है करें लेना लेने लूँ लिया लिए लें ले चाहिए पड़ेगा पड़ेंगे सकता सकती सकते बताओ बताइए बताएँ बता दिखाओ दिखाइए दिखाएँ विस्तार ज़रा कृपया प्लीज़ पहले शुरू शुरुआत तरीका
        नहीं अभी चुका चुके चुकी गया गए गई रहा रहे रही भरूँ भरें भरना कोर्स विषय क्लास वाले वाला वाली हाँ जी
    """).split()]),
)

_TRADITIONAL = str.maketrans(
    "學畢業還點績專選課幾個門嗎夠總應該餘標準規則開沒過這補習請計為麼會從條論優終續問說時間辦當後聽讓給數裡裏擔職諮詢導師獎轉復齊滿認證書預備進達別歷單號實驗級務處對離齣歸與關係並樣麽誰將無錯換報讀雙輔獲領從務廳",
    "学毕业还点绩专选课几个门吗够总应该余标准规则开没过这补习请计为么会从条论优终续问说时间办当后听让给数里里担职咨询导师奖转复齐满认证书预备进达别历单号实验级务处对离出归与关系并样么谁将无错换报读双辅获领从务厅",
)
# 대화에서 흔한 받침 실수(남앗어 → 남았어). 「무엇」은 맞는 말이라 둔다.
_TYPO = str.maketrans("앗햇웟왓잇됬됫렷졋쳣셧겟떳땃찻", "았했웠왔있됐됐렸졌쳤셨겠떴땄찼")
_TYPO_EOT = re.compile(r"(?<!무)엇")
# 그림 글자, ㅠㅠ·ㅋㅋ(NFKC가 다른 낱자 영역으로 바꾼다). 힌디어 모음 기호는 \w가 아니어도 글자라 남긴다.
_DECORATION = re.compile(r"[^\w\s'\u0900-\u097f]|[\u1100-\u11ff\u3130-\u318f]")
_HANGUL = re.compile(r"[가-힣ㄱ-ㅎㅏ-ㅣ]")
_HAN = re.compile(r"[㐀-鿿]")
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
# 「~면」으로 끝나지만 가정이 아닌 말. 지금 상태를 묻거나(이대로 가면), 할 일을 묻는다(뭐 들으면 돼?, 얼마나 더 채우면 졸업해?).
_KO_AS_IS = re.compile(
    r"이대로(?:만)?(?:가면|면|라면|간다면|가다간|가도|하면)|(?:지금|현재)(?:이|의)?(?:상태|성적|평점|학점)?(?:로|이)?면|(?:내|제)(?:상태|성적|평점|학점|gpa)(?:로|이)?면|언제쯤?이면|아니면|(?:마치|끝나|끝내|다니|지나)면(?=졸업)"
    r"|(?<!안)(?<!못)(?:(?:채우|들으|따|하|모으|받으)면(?=돼|되|될|좋)|(?:채우|들으|따|하|모으)면(?=졸업(?:가능|할|돼|되|해|이야|이에요|이예요|인가)))"
    # 「한 번 더 받으면 제적이야?」는 지금까지 받은 횟수를 묻는다. 「두 번 받으면」은 규칙을 묻는 가정이다.
    r"|있으면(?=좀?(?:알려|말해|보여|뽑|정리|확인|체크|봐|찾))"
    r"|(?:(?:한|두|세|[1-3])(?:번|회)(?:만)?더|또)(?:받으|맞으)면(?=(?:나|난|저|전|내가|제가)?(?:이제|바로|진짜)?(?:제적|퇴학))"
)
# 「확인해 줘」의 if는 가정이 아니다.
_EN_CHECK_IF = re.compile(r"\b(check|see|tell me|know|wonder|wondering|verify|confirm|sure|find out) (?:if|whether)\b")
_EN_ONE_MORE = re.compile(r"\bif i (?:get|receive|have) (?:one more|another)(?= (?:academic )?warning\b)")
_SENTENCE_END = re.compile(r"[?？!！.。,，~…\"'“”‘’()（）\[\]「」『』:：;；/·]+")


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", normalize("NFKC", text).casefold().replace("’", "'")).strip()


@dataclass(frozen=True)
class _Read:
    """질문 하나를 언어에 맞게 다듬은 글."""

    rules: _Rules
    spaced: str      # 띄어쓰기를 남긴 글. 한국어의 「나·내」와 영어의 낱말 경계를 본다.
    text: str        # 규칙이 찾는 글. 한국어·중국어는 띄어쓰기와 문장 부호를 지웠다.
    judged: str      # 가정·절차를 찾는 글


def _read(message: str) -> _Read:
    spaced = _plain(message)
    if _HANGUL.search(spaced):
        spaced = _TYPO_EOT.sub("었", spaced.translate(_TYPO))
        text = _SENTENCE_END.sub(" ", spaced)
        text = re.sub(r"\s", "", text)
        return _Read(_KO, spaced, text, _KO_AS_IS.sub("이대로", text))
    if _HAN.search(spaced):
        text = re.sub(r"\s", "", _SENTENCE_END.sub("", spaced.translate(_TRADITIONAL)))
        return _Read(_ZH, text, text, text)
    if _DEVANAGARI.search(spaced):
        text = " ".join(re.sub(r"[?!.,;:\"()\[\]…।‘’“”]+", " ", one_spelling(spaced)).split())
        return _Read(_HI, text, text, text)
    text = re.sub(r"\s+", " ", re.sub(r"[?!.,;:\"()\[\]…]+", " ", spaced)).strip()
    return _Read(_EN, text, text, _EN_ONE_MORE.sub("so far", _EN_CHECK_IF.sub(r"\1", text)))


def _topic(read: _Read) -> RecordTopic | None:
    return next((topic for topic, pattern in read.rules.topics if pattern.search(read.text)), None)


# --- 콕 집어 물은 것 ---

_RETAKE = _any(r"재수강", r"낙제", _KO_LOW, r"(?<![a-z])f(?![a-z])", r"\bre-?tak", r"\bfail", r"重修", r"挂", r"不及格", _whole(r"रीटेक", r"री-टेक", r"दोबारा", r"फिर से", r"फेल"))
_NEXT_TERM = _any(r"다음(?:번)?(?:[12])?학기", r"내년(?:[12])?학기", r"돌아오는학기", r"\bnext (?:semester|sem|term|year)\b", r"(?:下|明年)(?:个|一)?学期", _whole(r"अगले (?:सेमेस्टर|सेम|साल|सत्र)"))
_LATEST = _any(
    r"(?:이번|지난|저번|직전|최근|마지막)학기", r"\b(?:last|this|previous|latest|current|most recent) (?:semester|term)\b", r"(?:上|这|本|最近|最后)(?:个|一)?学期",
    _whole(r"(?:पिछले|इस|आखिरी|अंतिम) सेमेस्टर"),
)
_YEAR_TERM = _any(
    r"(?P<a>20\d\d)(?:학년도|년도|년|-)?(?P<b>[12])(?:학기|$|\D)", r"\b(?P<c>20\d\d)[ -]?(?:semester|term|s)? ?(?P<d>[12])\b", r"\b(?:semester|term) (?P<f>[12])(?: of| in)? (?P<e>20\d\d)\b", r"(?P<g>20\d\d)(?:学年|年)?第?(?P<h>[12一二])学期",
    _whole(r"(?P<i>20\d\d)(?: (?:के|का|में))? सेमेस्टर (?P<j>[12])"),
)
_GRADE_TERM = _any(r"(?P<a>[1-4])학년(?P<b>[12])학기", r"\byear (?P<c>[1-4]) (?:semester|term) (?P<d>[12])\b", r"大(?P<e>[一二三四])(?P<f>上|下)", r"(?P<g>[1-4一二三四])年级第?(?P<h>[12一二])学期",
                    _whole(r"(?:वर्ष|साल|ईयर) (?P<i>[1-4])(?: (?:के|का|में))? सेमेस्टर (?P<j>[12])"))
_SCHOOL_YEAR = _any(
    r"[1-4]학년", r"\b(?:freshman|sophomore|junior|senior|first|second|third|fourth) year\b", r"\byear [1-4]\b", r"大[一二三四]", r"[1-4一二三四]年级",
    _whole(r"(?:वर्ष|साल|ईयर) [1-4]", r"(?:पहले|दूसरे|तीसरे|चौथे) (?:वर्ष|साल|ईयर)"),
)
_DIGIT = {"一": 1, "二": 2, "三": 3, "四": 4, "上": 1, "下": 2}
_AREA = (
    ("major", _any(r"전공", r"\bmajor\b", r"专业", _whole(r"मेजर", r"मुख्य विषय"))),
    ("general", _any(r"교양", r"교선", r"msc", r"학문기초", r"\bgeneral education\b", r"\bgen ?ed\b", r"\bliberal arts\b", r"通识", r"公共课", r"教养", _whole(r"सामान्य शिक्षा", r"जनरल एजुकेशन"))),
)
_FREE_ELECTIVE = _any(r"일반선택", r"일선", r"\bfree electives?\b", r"自由选修", _whole(r"मुक्त ऐच्छिक", r"फ्री इलेक्टिव"))


_GRADE_LETTERS = {"에이": "a", "비": "b", "씨": "c", "시": "c", "디": "d", "에프": "f"}
_ASKED_GRADE = re.compile(
    r"(?:(?<![a-z])(?P<letter>[a-df])(?![a-z])|(?P<spoken>에이|비|씨|시|디|에프)(?=\s*(?:제로|플|쁠|(?:를|을)?\s*(?:받은|맞은))))\s*(?P<sign>\+|0|제로|플러스|플|쁠)?\s*(?:학점)?\s*(?:를|을)?\s*(?=받은|맞은|뜬|나온)"
)


def asked_grades(message: str) -> tuple[str, ...]:
    """「D 받은 과목 있어?」가 묻는 성적. D는 D+와 D0을 모두 뜻한다. 「C+ 이하」처럼 범위를 물은 말은 빈 값이다."""
    match = _ASKED_GRADE.search(_plain(message))
    if match is None:
        return ()
    letter, sign = (match["letter"] or _GRADE_LETTERS[match["spoken"]]).upper(), match["sign"]
    if letter == "F":
        return ("F",)
    return (letter + "+", letter + "0") if sign is None else (letter + ("0" if sign in ("0", "제로") else "+"),)


def _numbers(match: re.Match) -> tuple[int, int]:
    values = {name: value for name, value in match.groupdict().items() if value is not None}
    if "e" in values and "f" in values and values["f"] in ("1", "2") and len(values["e"]) == 4:
        return int(values["e"]), int(values["f"])  # semester 1 of 2026
    first, second = (_DIGIT.get(value) or int(value) for value in values.values())
    return first, second


# 비교과 마일리지와 나란히 물으면(「비교과랑 상담 다 채웠어?」) 콕 집은 것이 아니다.
_MILEAGE = _any(r"비교과", r"마일리지", r"\bextra ?-?curricul", r"\bmileage\b", r"非学科", r"课外", r"里程", _whole(r"पाठ्येतर", r"पाठ्येत्तर", r"माइलेज"))
_ADVISOR = _any(r"교수님?(?:과|와|랑|이랑|하고|의|한테)?(?:상담|면담)", r"\b(?:advis[oe]r|professor|faculty)\b", r"教授|导师", _whole(r"सलाहकार", r"प्रोफ[ेै]सर", r"एडवाइज[रऱ]"))
_COUNSELING = _any(r"상담|면담", r"\b(?:counsel|consult)", r"咨询|面谈", _whole(r"परामर्श", r"काउंसलिंग", r"काउंसिलिंग"))
_CAREER_EDUCATION = _any(r"취업진로", r"진로교육", r"\bcareer educat", r"就业(?:教育|指导)", _whole(r"करियर शिक्षा"))


_BASIC_MAJOR = _any(r"기본전공", r"\bbasic major\b", r"\bcore major\b", r"(?:基础|基本)专业", r"专业基础", _whole(r"बेसिक मेजर", r"मूल मेजर"))
_ADVANCED_MAJOR = _any(
    r"심화전공", r"심화트랙", r"트랙", r"\badvanced major\b", r"\b(?:major )?tracks?\b", r"(?:深化|进阶|高级)专业", r"专业(?:深化|方向)",
    _whole(r"एडवांस्ड मेजर", r"उन्नत मेजर", r"ट्रैक"),
)
_THESIS = _any(r"졸업논문", r"논문", r"졸논", r"졸작", r"졸업작품", r"\bthesis\b", r"论文", _whole(r"थीसिस", r"शोध ?-?प्रबंध"))
_VOLUNTEERING = _any(r"사회봉사", r"봉사", r"\b(?:volunteer\w*|community service)\b", r"社会服务|志愿", _whole(r"समाज सेवा", r"वॉलंटियर\S*"))


def _focus(topic: RecordTopic, read: _Read) -> str | None:
    if topic == "extracurricular" and not _MILEAGE.search(read.text):
        return next((
            name for name, pattern in (("advisor", _ADVISOR), ("counseling", _COUNSELING), ("career_education", _CAREER_EDUCATION))
            if pattern.search(read.text)
        ), None)
    if topic == "graduation":
        return "thesis" if _THESIS.search(read.text) else "volunteering" if _VOLUNTEERING.search(read.text) else None
    if topic == "credits":
        if _BASIC_MAJOR.search(read.text):
            return "basic_major"
        if _ADVANCED_MAJOR.search(read.text):
            return "advanced_major"
        areas = [name for name, pattern in _AREA if pattern.search(read.text)]
        return areas[0] if len(areas) == 1 else None
    if topic == "required_courses":
        return "retake" if _RETAKE.search(read.text) else "next_term" if _NEXT_TERM.search(read.text) else None
    if topic == "grades":
        if match := _YEAR_TERM.search(read.text):
            return "%d-%d" % _numbers(match)
        if match := _GRADE_TERM.search(read.text):
            return "y%d-%d" % _numbers(match)
        return "latest" if _LATEST.search(read.text) else None
    return None


def _made_of(text: str, words: frozenset[str]) -> bool:
    """text를 words의 낱말들로 남김없이 자를 수 있는지. 자를 수 있는 자리를 앞에서부터 하나씩 넓혀 간다.

    정규식의 되풀이((?:나|는|나는)+)로 쓰면 자르는 방법이 겹칠 때마다 시간이 두 배가 된다. 이 방법은 글 길이에만 비례한다.
    """
    longest = max(map(len, words))
    reached = {0}
    for start in range(len(text)):
        if start in reached:
            reached.update(end for end in range(start + 1, min(start + longest, len(text)) + 1) if text[start:end] in words)
    return len(text) in reached


def _short(read: _Read, before: RecordQuestion | None) -> RecordQuestion | None:
    """주제 낱말이 없는 짧은 말. 「교양 얼마나 남았어?」는 그대로 읽고, 「그럼 전공은?」, 「어떻게 채워?」는 앞 질문에 잇는다."""
    rest = read.text
    areas = (_FREE_ELECTIVE, *(pattern for _, pattern in _AREA))
    for pattern in (_YEAR_TERM, _GRADE_TERM, _SCHOOL_YEAR, _NEXT_TERM, _LATEST, *areas):
        rest = pattern.sub("", rest)
    if not _made_of(_DECORATION.sub("", rest), read.rules.filler):
        return None
    if any(pattern.search(read.text) for pattern in areas):
        return RecordQuestion("credits", _focus("credits", read))
    if before is None:
        return None
    if before.topic != "grades" and _NEXT_TERM.search(read.text):
        return RecordQuestion("required_courses", "next_term")
    if _SCHOOL_YEAR.search(read.text) and not _GRADE_TERM.search(read.text):
        # 「2학년 때는?」: 성적은 학기별로 모두 보여 주고, 학년으로 나누지 않는 다른 주제는 규정 쪽에 맡긴다.
        return RecordQuestion("grades") if before.topic == "grades" else None
    kept = None if before.focus == "course" else before.focus  # 과목 이름은 앞 질문에만 있었다.
    return RecordQuestion(before.topic, _focus(before.topic, read) or kept)


# 과목 이름을 대고 물을 수 있는 주제. 졸업·비교과처럼 넓은 주제는 이름이 나와도 그 주제로 답한다.
_COURSE_TOPICS = (None, "required_courses", "credits")
# 누구에게나 같은, 과목 하나의 사실을 묻는 말. 로그인한 학생에게는 들었는지까지 함께 답한다.
_COURSE_FACT = _any(
    r"(?:전공)?필수(?:야|인가|예요|에요|임|맞)", r"전필(?:이?야|인가|이?예요|이?에요|임|맞)", r"먼저들", r"선수과목", r"선이수", r"몇학년(?:과목|수업|때듣|에듣)",
    r"\bprerequisites?\b", r"\bis .* required\b", r"先修", r"是必修", _whole(r"पहले", r"अनिवार्य"),
)


def _next(message: str, before: RecordQuestion | None) -> RecordQuestion | None:
    """질문 하나를 본다. before는 바로 앞 질문의 결과다."""
    read = _read(message)
    rules, topic = read.rules, _topic(read)
    if rules.blocked.search(read.judged):
        return None
    if topic in _COURSE_TOPICS and rules.course.search(read.text):
        # 「나 운영체제 들었어?」: 나·내가 없어도 지금 상태나 먼저 들을 과목을 물으면 기록과 편성표로 답한다.
        names, rest = find_courses(message)
        if names and not (topic is None and _NEXT_TERM.search(rest)) and (
            rules.own.search(read.spaced) or rules.state.search(read.judged) or rules.hint.search(read.text) or _COURSE_FACT.search(read.text)
            or before is not None
        ):
            return RecordQuestion("grades", "course")
    if topic is None:
        # 앞 질문이 없으면 남았다·채웠다가 있어야 하고, 있으면 뜻이나 규칙을 묻는 말만 아니면 된다.
        asked = rules.state.search(read.judged) if before is None else not rules.rule.search(read.text)
        return _short(read, before) if asked else None
    question = RecordQuestion(topic, _focus(topic, read))
    if rules.state.search(read.judged) or rules.own.search(read.spaced):
        return question
    if rules.rule.search(read.text):
        return None
    if before is not None:
        return question
    return question if rules.hint.search(read.text) and not rules.place.search(read.text) else None


def read_question(message: str, previous: Sequence[str] = ()) -> RecordQuestion | None:
    """기록을 묻는 질문이면 주제를, 아니면 None을 돌려준다. previous는 앞 질문들(오래된 것부터)이다."""
    if len(message) > MAX_QUESTION_CHARS:
        return None
    found = None
    for text in (*previous, message):
        found = _next(text, found)
    return found

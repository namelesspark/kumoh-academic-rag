"""졸업에 필요한 것과 유학생이 들어야 하는 것을 물은 질문에, 그 답이 적힌 조의 제목을 검색어로 붙인다.

규정은 졸업하려면 무엇이 필요한지를 「졸업요건」이라는 조 하나에 모아 적는다. 학생은 「졸업조건 알려줘」, 「졸업하려면 뭐 해야 돼?」,
「비교과 몇 점이야?」라고 묻는다. 그러면 검색할 말이 「졸업」 하나만 남거나 하나도 남지 않아, 졸업논문이나 졸업증서를 적은
짧은 조들이 앞에 왔다. 학생이 창구에서 「졸업」이라고만 해도 졸업요건 표를 꺼내 주는 것과 같은 일을 여기서 한다.

규칙과 잰 값은 `api/docs/PROMPTING.md`의 「졸업에 필요한 것」 절에 있다.
"""

import re
from collections.abc import Callable, Collection, Sequence


# 목록을 통째로 물으면 학점과 수업연한을 적은 조도 함께 찾는다. 졸업요건의 조는 이 둘을 숫자 없이 다른 조의 번호로만 가리킨다.
WHOLE_LIST = ("졸업요건", "졸업학점", "수업연한")
ONE_ITEM = ("졸업요건",)
# 공학교육인증은 졸업요건의 한 줄이면서 따로 적은 조가 있다. 학생은 「공학인증」이라고 줄여 말한다.
ACCREDITATION = ("졸업요건", "공학교육인증")
# 졸업하는 데 필요한 평점은 졸업요건의 조와 졸업학점의 조에 적혀 있다.
GRADE_AVERAGE = ("졸업요건", "졸업학점")
YEARS = ("수업연한",)
# 졸업하려면 교양을 얼마나 들어야 하는지는 「교양과목의 이수」에 있다. 그 조는 교양을 기초교양과 균형교양으로 나누어 적는다.
GENERAL_COURSES = ("교양과목", "기초교양")
# 필수과목을 빠뜨려도 졸업하는지를 물은 질문에 더할 조의 이름. 졸업요건의 조는 「이수기준을 충족한 자」라고만 적고, 필수과목은 반드시
# 들어야 한다는 말은 과목의 이수를 적은 조들에 있다. 붙여 적으면 제목이 통째로 같은 조에 점수가 더 간다.
REQUIRED_COURSES = ("졸업요건", "교육과정의이수")
REQUIRED_MAJOR_COURSES = ("졸업요건", "전공과목의이수")
REQUIRED_GENERAL_COURSES = ("졸업요건", "교양과목의이수")
# 졸업하려면 모두 몇 학점인지와, 그 가운데 전공이 몇 학점인지는 다른 조에 있다.
CREDITS = ("졸업학점",)
MAJOR_CREDITS = ("전공과목의이수", "최소", "졸업학점")
BOTH_CREDITS = ("교양과목의이수", "전공과목의이수", "최소", "졸업학점")
# 졸업은 학생이 신청하지 않는다. 학교가 졸업사정을 해서 정한다고 적은 조를 보여 준다.
REVIEWED = ("졸업사정",)
# 학점을 다 채워도 등록한 학기가 모자라면 졸업하지 못한다. 몇 학기를 등록해야 하는지는 같은 조의 첫 항에만 있어서, 그 항에 적힌 말도 함께 찾는다.
SEMESTERS = ("졸업사정", "필한")
# 조기졸업은 등록한 학기와 함께 전 학년의 평점도 본다. 그 두 가지를 적은 학칙의 조에만 있는 말도 함께 찾는다. 이름이 같은 다른 조는 신청서만 적었다.
EARLIER = ("조기졸업", "평점평균")
# 1학기를 마치고 8월에 하는 졸업을 규정은 「후기졸업」이라고 적는다.
IN_AUGUST = ("후기졸업",)
# 규정은 유학생이 들어야 하는 과목과 학점을 「외국인의 교과이수」에 적고, 유학생이라는 말은 쓰지 않는다.
FOREIGN_STUDENT = ("외국인", "교과이수")

# 빈칸과 사이에 끼는 말의 길이를 정해 둔다. 정해 두지 않으면 같은 글자가 길게 이어진 질문에서 검사가 끝나지 않는다.
_GAP = r"\s{0,2}"
_ASKING = r"(?:뭐|뭘|뭔|무엇|무얼|무슨|어떤|어떻게|어케)"
_WHAT = (
    rf"(?:{_ASKING}|필요|필수|확인|준비|충족|만족|채우|챙길|챙겨|조건|할{_GAP}[일거것]"
    rf"|[가-힣]야{_GAP}(?:하|한|해|할|함|돼|되|됨))"  # 「들어야 해」, 「있어야 돼」
)
# 그 목록을 이름으로 부른 말. 다른 일을 함께 적었어도 고른다(「휴학하면 졸업요건이 달라져?」).
# 졸업사정은 누가 언제 하는지도 묻는다. 무엇을 보는지 물었을 때만 고른다.
_NAMES_THE_LIST = re.compile(
    rf"졸업(?:을{_GAP}위한|에|을)?{_GAP}(?:(?:필수|필요|성적){_GAP})?(?:요건|조건|기준|자격|인증|요구|규정|체크)|졸업{_GAP}필수{_GAP}(?:활동|항목|사항)"
    rf"|졸업{_GAP}(?:사정|심사)(?![^.?!\n]{{0,30}}(?:누가|누구|언제|어디|며칠|몇{_GAP}학기))[^.?!\n]{{0,20}}(?:기준|요건|조건|항목|내용|{_ASKING}|알려)"
)
# 졸업을 이루려는 일로 적고 무엇이 필요한지 물은 말. 「졸업 학기인데」처럼 처지로 적은 말은 고르지 않는다.
_ASKS_WHAT = re.compile(
    rf"(?:졸업(?:을|은|도|이)?{_GAP}(?:하려|할려|할라|되려|하기|하는{_GAP}데|하고{_GAP}싶|위해|위한|목표|준비)|졸업(?:에|까지(?![^.?!\n]{{0,8}}남))"
    rf"|(?:졸업장|학위)[을를]?{_GAP}받(?:으려|기))"
    rf"[^\n]{{0,25}}{_WHAT}"
    rf"|졸업(?:은|을|이|할)?{_GAP}(?:때{_GAP}|앞두고{_GAP}(?:있는데{_GAP})?)?{_ASKING}(?!가?{_GAP}(?:달라|다르|다른))"
    rf"|졸업할{_GAP}때[^.?!\n]{{0,12}}(?:필요|[가-힣]야{_GAP}(?:하는|할|되는){_GAP}[거것게건일])"
    rf"|{_WHAT}[^.?!\n]{{0,15}}졸업(?:하|할|해|이|을|에|{_GAP}(?:돼|되|될))|[가-힣]야{_GAP}졸업"
    rf"|졸업(?:을|은|이|도)?{_GAP}(?:못{_GAP}[하해할함한]|안{_GAP}[되돼시])"
)
# 신청해야 하는지, 언제 어떻게 하는지 물은 말. 「졸업 신청하려면 뭐가 필요해?」는 졸업요건을 물은 것이다.
_APPLIES = re.compile(rf"졸업(?:을|은|하려면)?{_GAP}신청(?![^\n]{{0,30}}(?:뭐|뭘|무엇|무얼|필요|조건|자격))")
# 함께 적은 다른 일. 「졸업하려면 휴학은 몇 번까지 돼?」의 답은 휴학을 적은 조에 있다.
_OTHER_MAJORS = rf"(?:(?<!학)부|복수|융합|연계|이중|제2){_GAP}전공|다전공|복전|마이크로"
_OTHER_MATTERS = (
    rf"휴학(?!생)|복학(?!생)|전과(?!목)|자퇴|그만{_GAP}[두둘둬]|(?<!경)제적|재수강|성적(?!이?{_GAP}(?:얼마|몇|낮|나쁘|안{_GAP}좋|기준))|이의"
    rf"|{_OTHER_MAJORS}|군대|입대|예비군|출석|결석|공결|수업[은을에]?{_GAP}(?:어떻게|(?:안|못){_GAP}[가나])|교환(?!{_GAP}학생)|교류|등록|계절|방학"
    rf"|재학{_GAP}연한|취업(?!{_GAP}진로)"
)
_ANOTHER_MATTER = re.compile(rf"{_OTHER_MATTERS}|수강{_GAP}(?:신청|취소|정정|변경)")
_ACCREDITATION = re.compile(rf"공학{_GAP}(?:교육{_GAP})?인증")
# 몇 년을 다녀야 졸업하는지는 수업연한의 조에 있다. 「몇 년까지 다닐 수 있어?」의 답은 재학연한이고, 편입생의 햇수는 그 조에 없다.
_HOW_MANY_YEARS = re.compile(
    rf"졸업[^.?!\n]{{0,15}}몇{_GAP}(?:학기|년)(?!까지)[^.?!\n]{{0,8}}(?:다녀|다니|걸리|걸려)"
    rf"|몇{_GAP}(?:학기|년)(?!까지)[^.?!\n]{{0,8}}(?:다녀|다니)[^.?!\n]{{0,8}}졸업"
)
# 「교양 학점 말고」, 「교양은 다 들었는데」, 「교양만 채우면」은 그 밖에 무엇이 필요한지 물은 말이다.
_INCLUDED = rf"(?!(?:{_GAP}(?:\d{{1,3}}{_GAP})?(?:교?과목|학점))?[은는을만]?{_GAP}(?:말고|외|빼고|(?:이미{_GAP})?(?:(?:다|모두){_GAP})?(?:채[웠우]|들[었으]|이수[했하])))"
# 졸업하려면 어떤 과목을 들어야 하는지는 교양과 교육과정의 조에 따로 적혀 있다.
_COURSES_AND_YEARS = re.compile(rf"(?:교양|(?:선수|필수){_GAP}과목){_INCLUDED}|시간표|몇{_GAP}(?:학기|년)|\d{_GAP}(?:학기|년){_GAP}(?:을|를|다|모두)?{_GAP}다녀")
_GENERAL_COURSES = re.compile(rf"교양{_INCLUDED}[^.?!\n]{{0,20}}(?:몇|얼마|{_WHAT})")
# 「전공필수만 들으면」, 「전공필수 말고」처럼 그 밖에 무엇이 필요한지 물은 말은 고르지 않는다.
_REQUIRED_COURSES = re.compile(
    rf"(?:(?:전공|교양){_GAP}필수(?:{_GAP}교?과목)?|필수{_GAP}교?과목|전필|교필)(?![은는을]?{_GAP}(?:만|말고|외|빼고|다{_GAP}(?:채|들[었으])))"
)
# 필수과목을 빠뜨렸다고 적었으면 휴학이나 재수강을 함께 말했어도 고른다(「휴학하느라 전공필수를 못 들었는데 졸업 돼?」).
_MISSED_A_COURSE = re.compile(rf"(?:안|못){_GAP}(?:듣|들)|놓[쳤치]|빠[뜨트]|빼먹|없이|낙제|미이수|에프|(?<![A-Za-z])[Ff](?![A-Za-z])")
_ANOTHER_MAJOR = re.compile(_OTHER_MAJORS)
# 「전공 학점만 채우면 돼?」와 「학점 말고 뭐가 필요해?」는 그 밖에 무엇이 필요한지 물은 말이다.
_WHAT_ELSE = re.compile(rf"만{_GAP}(?:다{_GAP})?(?:채우|들|이수|하면)|학점{_GAP}(?:말고|빼고|외에|제외)(?![^.?!\n]{{0,15}}몇{_GAP}학점)")
# 학점이 모두 얼마나 필요한지 물은 말. 「졸업」은 흔히 빼고 말한다(「전공 몇 학점 들어야 해?」, 「교양은 얼마나 채워야 돼」, 「전공학점 기준」, 「교양몇 전공몇」).
_HOW_MUCH_TO_TAKE = re.compile(
    rf"[몇몃]{_GAP}(?:학점|점)|(?:전공|교양|전[필선]|교[필선]|학점)[이은을]?{_GAP}(?:총{_GAP})?몇(?:[이인임][가-힣]{{0,3}})?(?![가-힣]|{_GAP}(?:개|과목|명|번|년))"
    rf"|몇{_GAP}(?:까지{_GAP})?(?:들어야|채워야|따야|모아야)|얼[마만][^.?!\n]{{0,12}}(?:들[어으]|듣|채[우워]|따[야면놔]|쌓|모[으아]|이수|취득|필요|있어야)"
    rf"|학점[이은의]?{_GAP}(?:얼마|기준|요건|요구|총|최소|합계|수(?![강업]))|(?:총|최소|기준|이수|필요한?|요구(?:하는|되는)?){_GAP}(?:학점|이수)|이수{_GAP}기준|총량|최소치"
    # 「쌓아야 할 전공 학점이 얼마인가요」, 「전공 학점」이라고만 적은 말
    rf"|[가-힣]야{_GAP}(?:하는|할|되는){_GAP}(?:\S{{2,4}}{_GAP})?학점|(?:전공|교양){_GAP}학점[이은을]?{_GAP}(?:[?.!~\s]{{0,3}}$|궁금|알려|졸업)"
)
_NOT_BUT = rf"(?!(?:{_GAP}(?:교?과목|학점))?[은을]?{_GAP}(?:말고|빼고|외에|제외))"  # 「교양 말고 전공은 몇 학점?」
# 「기계공학전공」의 「전공」은 학과의 이름이고, 「경영학부 전공인데」, 「전공자」, 「우리 전공 졸업하려면」은 처지를 적은 말이다.
_MAJOR_COURSES = re.compile(
    rf"(?:(?<![가-힣])전[공필선]|전공(?={_GAP}(?:학점|과목))){_NOT_BUT}(?!인데|이고|이에|입니|이라|자|생|하는|(?:으로)?{_GAP}졸업)"
)
_ANY_GENERAL_COURSES = re.compile(rf"교(?:양|[필선]){_NOT_BUT}")
_IN_TOTAL = re.compile(rf"총|전체|전부|모두|토탈|누적|싹|합[쳐해]|통틀|다{_GAP}해서|\d년{_GAP}(?:동안|간)|학교를?{_GAP}(?:다{_GAP})?마[치칠]|학위를?{_GAP}(?:받|따)|학사모")
# 학점을 물었어도 답이 다른 조에 있는 말. 한 학기에 들을 학점, 모자란 학점, 인정받을 학점, 과목 하나의 학점이다.
_OTHER_CREDITS = re.compile(
    rf"학기|학년(?!{_GAP}(?:인데|이에|이고|입니|생|학생))|여름|겨울|다음|(?:이번|올해|내년)(?![^.?!\n]{{0,15}}(?:입학|들어[온왔]))|최대|초과|신청|남[았은]|모자|부족|미달|들었|채웠|안{_GAP}[돼되]|(?<!잘)못"
    rf"|까지{_GAP}(?:들(?!어야)|수강|가능|돼|되|할|만)|인정|반영|면제|쳐{_GAP}[주줘준]|점[을이]?{_GAP}[주줌줘줍]|하나{_GAP}(?:에|만|당|들|듣)|짜리|학점당|시수"
    rf"|전적|다른{_GAP}(?:과|학과|전공|학교|대학)|타{_GAP}(?:과|학과|전공|대)|재입학|교환|은행|교직|교생|대체{_GAP}(?:이수|교?과목|[하할해])|어학|연수|실험|실습|인턴|캡스톤|세미나|특강|논문|시험|학군|군사|선수|자율|자유|복수{_GAP}학위|일반{_GAP}선택"
    rf"|장학|국장|유지|평점|평균|점수|차이|조기|조졸|일찍|빨리|경고|학고|징계|수료|정원|인원|배정|정정|변경|취소|바꾸|바꿔|포기|사이버|비대면|설계|학비"
)
# 유학생과 편입생이 들을 교양은 다른 조에 있다.
_NOT_THE_GENERAL_COURSES = re.compile(r"유학생|외국인|편입|온라인|원격|시간표|언제|어디|누가")
# 「휴학을 오래 했는데 졸업하려면 뭘 챙겨야 해?」의 앞부분처럼 처지를 적은 말. 묻는 것은 그 뒤에 있다.
_SITUATION = re.compile(r"^[^?!\n]{1,60}?(?:[는은인한]데|이고|했고|와서|라서|이라)[,.]{0,3}\s{1,2}(?=[^\n]*졸업)")
# 졸업 말고는 무엇을 묻는지 적지 않은 말(「졸업 알려줘」, 「26학번 졸업하려면?」, 「내년에 졸업인데 준비할 게 뭐죠」)에 남는 낱말.
_NO_OTHER_TOPIC = re.compile(
    r"졸업(?:인데|이고|이면)?|\d+(?:학번|년|학년도)(?:인데|이고)?|내년|올해|이번|다음|학기|전에|전까지|앞두고|예정\S{0,3}"
    r"|필요한?|준비|확인|가능(?:한지|할지)?|좀\S{0,2}|신청|방법|대해|대한|관해|관한|관련|규정|학칙|[가-힣]{1,3}야"
)
# 졸업을 물을 때 흔히 쓰는 말. 다른 조의 제목에 들어 있어도 그 조를 물은 것이 아니다(「우리 학교는 졸업할 때 뭐가 필요해?」).
_IN_ANY_QUESTION = ("졸업", "학위", "학점", "자격", "이수", "입학", "재학", "신청", "방법", "대학", "학교", "학생")
_WHEN_OR_WHERE = re.compile(r"언제|어디|누가|누구|얼마|며칠")
# 졸업요건의 한 줄로만 적힌 것. 「졸업」이라는 말이 없어도 그 조에서 찾아야 한다.
_ITEM = re.compile(r"비교과|마일리지")
# 다른 조에도 적힌 것은 꼭 해야 하는지, 몇 번인지 물었을 때만 고른다.
_SHARED_ITEM = re.compile(
    rf"교수님?(?:과의?|이랑|하고)?{_GAP}(?:상담|면담)|사회{_GAP}봉사(?!{_GAP}(?:명령|처분))|봉사{_GAP}(?:활동|시간|점수|과목)|취업{_GAP}진로"
)
_MUST = re.compile(
    rf"졸업|꼭|필수|의무|해야|들어야|받아야|이수|몇|횟수|필요|충족|채워|채우|면제|(?:안|못){_GAP}(?:하|해|받|들|채)"
)
# 졸업이라는 말이 있어도 답이 다른 조에 있는 질문. 「논문 말고」, 「학점만 채우면」처럼 그 밖의 것을 묻는 말은 고른다.
_ASKS_ANOTHER_ARTICLE = re.compile(
    rf"(?:논문|(?<!영어)(?<!영어\s)(?<!어학)(?<!어학\s)시험|학점|평점)(?!(?:(?:이?랑|하고|과|와|,){_GAP}\S{{2,5}})?[은는을]?{_GAP}(?:말고|외|빼고|만|다{_GAP}채))"
    r"|(?:명예|후기)\s?졸업|유예|미루|늦[추출게어]|연기|조기|빨리|일찍|앞당"
    rf"|증명서|증서|졸업(?:식|생|작품|장(?!을?{_GAP}받(?:으려|기))|사진|앨범|했|하면)|사진|앨범|가운|학사모|전시|취소"
    rf"|(?:요건|조건|기준)(?:은|는|을|를|이|가)?{_GAP}(?:다|모두|전부){_GAP}(?:채웠|채워[졌지집]|충족했|만족했|됐)"
    r"|재입학|교직|학사경고|징계|장학|학비"
)
# 「몇 년까지 학교 다닐 수 있어?」, 「언제까지 졸업해야 해?」, 「초과학기 몇 번까지 돼?」. 외국어 질문은 「최대 재적 기간」처럼 옮겨진다.
_LONGEST_STAY = re.compile(
    rf"몇{_GAP}(?:년|학기){_GAP}(?:까지|안에|이내)[^.?!\n]{{0,12}}(?:다니|다닐|다녀|버티|버틸|졸업|끝)"
    rf"|최대{_GAP}몇{_GAP}(?:년|학기)[^.?!\n]{{0,8}}(?:다니|다닐|다녀)|언제까지{_GAP}(?:학교를?{_GAP})?(?:다니|다닐|다녀)"
    rf"|언제까지[는은]?{_GAP}(?:(?:꼭|무조건|반드시){_GAP})?졸업을?{_GAP}(?:하|해)|초과{_GAP}학기(?![^.?!\n]{{0,30}}(?:등록|학비|학점|수강))[^.?!\n]{{0,12}}(?:몇{_GAP}(?:번|년|학기)|언제까지|최대)"
    rf"|재학{_GAP}연한|(?:최대|최장){_GAP}(?:연한|(?:재학|재적|수학|학업){_GAP}(?:가능{_GAP})?(?:기간|연한))"
    rf"|(?:재학|재적){_GAP}(?:가능{_GAP})?(?:최대{_GAP}(?:기간|연한)|기간{_GAP}(?:제한|연장|한도))"
    # 「최대 이수 학기 수」, 「석사 학위 취득 기간」처럼 옮긴 말. 다른 일을 함께 적었으면(「조기 졸업 학위 취득 기간」) 고르지 않는다.
    rf"|^(?=[^\n]{{0,40}}(?:최대|최장|학위{_GAP}취득))"
    rf"(?:(?:유학생|외국인|학부생?|학사|석사|박사|대학원생?|과정|학위|취득|이수|재학|재적|등록(?!{_GAP}기[간한])|최대|최장|가능|초과|추가){_GAP}){{1,8}}"
    rf"(?:기간|기한|연한|학기|햇수)(?:{_GAP}(?:수|연장|제한|한도))?$"
)
# 이제 학교를 그만 다녀도 되는지 묻는 말의 끝. 「학교 안 다니는데」, 「안 다니고 있는데」는 휴학한 학생이 처지를 말한 것이라 고르지 않는다.
_NO_MORE = rf"안{_GAP}(?:(?:와|가|나가|다녀)도|(?:오|가|나가|다니)고(?!{_GAP}있)|다닐|올|갈)|(?:다닐|올|갈){_GAP}필요"
# 계절수업으로 남은 학점을 채우고 학교를 마칠 수 있는지 물은 말. 「졸업」이라고 하지 않고 「8학기째인데 학점이 비어서」, 「다음 학기 등록 안 해도 됨?」이라고도
# 묻는다. 그 일을 적은 계절수업의 조가 함께 갈 때만 보므로(`ai_chat._season_note`) 넓게 고른다. 「계절학기 더 들을 수 있어?」는 고르지 않는다.
_FINISHING = re.compile(
    rf"졸업|학위|학사모|(?:추가|초과){_GAP}학기(?!생)|추가{_GAP}등록[^.?!\n]{{0,4}}(?:안|해야|필요)|(?<!계절)(?<!계절\s)(?<!여름)(?<!겨울)(?<!하계)(?<!동계)학기{_GAP}[를만]?{_GAP}[더또]"
    rf"|[더또]{_GAP}(?:안{_GAP})?다[녀니닐]|(?:학교[^.?!\n]{{0,6}}|(?<!이번)(?<!이번\s)학[년기]{_GAP}[를을은는]?{_GAP}){_NO_MORE}"
    rf"|(?<!학기)(?<!학기\s)등록{_GAP}[을은]?{_GAP}(?:이미|더)|(?:또|다시|한{_GAP}번{_GAP}더){_GAP}등록[^.?!\n]{{0,6}}(?:해야|필요|다녀)"
    # 「휴학하고 다음 학기 등록금 안 내도 계절학기는 들을 수 있지?」는 들을 수 있는지를 물었다.
    rf"|(?:다음|[12]|봄|가을){_GAP}학기{_GAP}(?:에는?|엔)?{_GAP}등록(?:금|비)?{_GAP}[을은]?{_GAP}(?:안{_GAP}[해내]도|[할낼]{_GAP}필요)(?!{_GAP}(?:계절|여름|겨울))"
    r"|graduat|degree|diploma|bachelor|commencement|(?:another|extra|one\s{1,2}more|additional)\s{1,2}(?:regular\s{1,2})?semester|\bskip\w{0,4}\s{1,2}(?:my|the|an?)\s{1,2}(?:\w{1,8}\s{1,2})?(?:semester|year)"
    r"|\b(?:no\s{1,2}more|another)\s{1,2}tuition|\b(?:a|the|no)\s{1,2}(?:9th|ninth)\s{1,2}semester|\bfinish\s{1,2}(?:\w{1,10}\s{1,2}){0,3}without"
    r"|\b(?:(?:have|need)\s{1,2}to|must\s{1,2}I|avoid)\s{1,2}(?:regist|enrol|pay)\w{0,6}\s{1,2}(?:tuition\s{1,2})?(?:(?:for|in)\s{1,2})?(?:(?:the|my)\s{1,2})?(?:next\s{1,2}semester|spring|fall|autumn)\b(?![^.?!\n]{0,20}\b(?:before|first|to\s{1,2}take))"
    r"|毕业|畢業|延毕|学位|离校|再[读上多交][^。？?\n]{0,4}学期|[不无][用必需]要?再[^。？?\n]{0,3}(?:注册|报到|交学费)|还[要得需]要?再(?:注册|报到)|下个?学期[^。？?\n]{0,3}还[要得需]要?再?(?:注册|报到|交学费)|第(?:九|9)个?学期"
    r"|स्नातक|ग्रेजु|डिग्री|उपाधि|एक\s{1,2}(?:और\s{1,2})?सेमेस्टर|नौवें\s{1,2}सेमेस्टर|के\s{1,2}बाद\s{1,2}अगले\s{1,2}सेमेस्टर[^।?\n]{0,12}(?:रजिस्ट|फीस|फ़ीस)",
    re.IGNORECASE,
)
# 등록이나 등록금을 말한 질문. 「이번 학기 등록금이랑 따로 내야 해?」처럼 돈만 묻는 학생도 있어서, 남은 학점을 채운다는 말과 함께 있을 때만 마칠 수 있는지 물었다고 본다.
REGISTERING = re.compile("등록|regist|enrol|tuition|注册|报到|学费|रजिस्ट|फीस|फ़ीस", re.IGNORECASE)
_FILLED_UP = re.compile(
    rf"(?<![인정]원)(?<![인정]원\s)채(?:[우웠운울]|워(?!지|진|졌))|메[꾸우워웠꿔]|때[우워웠]|(?:학점|과목){_GAP}[을를]?{_GAP}(?:[다딱꽉]{_GAP})?(?:맞[추춰출]|따면)|끝내면|(?<!등록)(?<!등록\s)마무리"
    r"|\b(?:complet|finish|fill|cover|pass|mak)\w{0,4}\s{1,2}(?:(?!regist|enrol|tuition)\w{1,10}\s{1,2}){0,3}credit"
    r"|\b(?:complet|finish|pass|mak)\w{0,4}\s{1,2}(?:up\s{1,2})?(?:one|two|three|\d)\s{1,2}(?:\w{1,10}\s{1,2})?(?:class|course)"
    r"|\b(?:last|final|remaining|missing)\s{1,2}(?:\w{1,10}\s{1,2}){0,2}(?:credit|class|course)"
    r"|[补凑][^，,。？?\n]{0,6}[完满够齐]|[补凑]上|[修读上][^，,。？?\n]{0,6}(?:[满够齐]|完[^，,。？?\n]{0,4}(?:学分|[差缺剩最]))"
    r"|(?:क्रेडिट|(?:एक|दो|तीन)\s{1,2}कोर्स)[^।?\n]{0,12}(?:पूर|कर\s{1,2}ल|पास)",
    re.IGNORECASE,
)
# 모자란 학점이나 과목, 마지막 학기처럼 처지만 말한 말. 계절수업의 다른 일(환불, 몇 학점까지)을 물으면서 처지를 덧붙였을 때는 고르지 않는다.
_NEARLY_DONE = re.compile(
    rf"(?:학점|과목|전공|교양|[교전]필|전선)[^.?!\n]{{0,12}}(?:모자|부족|비[어었네는더면]|빵꾸|펑크|구멍|남[았은음]|빠[뜨트]|[못덜]{_GAP}채|덜{_GAP}(?:들었|땄)|메[꾸우워꿔])"
    rf"|(?:모자란?|부족한|남은|빠진|나머지|마지막){_GAP}(?:\d{_GAP})?(?:학점|과목|전공|교양|[교전]필|전선)|(?:[89]|1\d|막|마지막){_GAP}학기"
    rf"|(?:들으|채우|따|메[꾸우])면{_GAP}(?:(?:바로|이제|다){_GAP})?끝"  # 「계절 들으면 끝나는 거야?」
    r"|(?:last|final)\s{1,2}semester|(?:remaining|missing|short|left|\black(?:ing)?|\bmy\s{1,2}(?:last|final))\W{1,3}(?:\w{1,12}\W{1,3}){0,3}(?:credit|course|class)"
    r"|(?:credit|course|class)(?:e?s)?\s{1,2}(?:(?:is|are|still)\s{1,2}){0,2}(?:short|left|missing|remaining)"
    r"|大四|最后一?个?学期|(?:[差剩]|缺(?![课勤席]))[^。？?\n]{0,8}(?:学分|课|门)|(?:आख़िरी|आखिरी|अंतिम)\s{1,2}सेमेस्टर|(?:क्रेडिट|कोर्स)[^।?\n]{0,12}(?:कम|बाकी|बाक़ी|बच)",
    re.IGNORECASE,
)
# 되는지 안 되는지가 아니라 돈, 때, 곳, 방법을 물은 말
_ANOTHER_SEASON_MATTER = re.compile(
    rf"환불|돌려{_GAP}[받주줘]|수강료|수업료|몇{_GAP}(?:학점|과목|개){_GAP}까지|몇{_GAP}[번시명분주일월]|최대|최고|언제|어디|어느|어떤|무슨|며칠|폐강|출석|결석|등급|[상절]대{_GAP}평가|A\+|시험|온라인|우선|정원|취소|바꾸|바꿔|변경"
    r"|refund|tuition|\bfees?\b|cancel|(?:^|[.?!,;:-]\s{0,2})(?:(?:and|but|so)\s{1,2})?(?:when|where|which|who|what)\b|how\s{1,2}(?:many|much|long|often)|\bonline\b|(?<!leave\sof\s)absen|attendance|deadline"
    r"|退|费|什么时[候间]|时间|哪|几[次点]|多少|网课|线上|फीस|फ़ीस|रिफंड|कब|कहाँ|कहां|कौन|कितन|ऑनलाइन",
    re.IGNORECASE,
)
# 값을 물은 말(「3학점이 모자라서 계절학기로 채우려는데 등록금은 얼마예요?」). 값만 물은 학생에게 졸업 이야기를 보내면 등록금을 잘못 말한다(`_asks_only_a_price`).
_PRICE = re.compile(r"얼마|how\s{1,2}much|多少(?:钱|学?费)|学费[是要]?多少|कितन[ीे]\s{1,2}(?:फीस|फ़ीस|पैस)|(?:फीस|फ़ीस)\s{1,2}कितन", re.IGNORECASE)
_NEXT_SEMESTER = re.compile(
    rf"(?:다음|추가|초과|9|1\d){_GAP}학기|(?:next|another|9th|ninth)\s{{1,2}}semester|下个?学期|第[九9]个?学期|अगले\s{{1,2}}सेमेस्टर", re.IGNORECASE,
)
_CAN_GRADUATE = re.compile(
    rf"졸업[은이도]?{_GAP}(?:[되돼된될됨]|가능|할{_GAP}수)|(?:can|could|will)\s{{1,2}}I\s{{1,2}}(?:still\s{{1,2}})?graduat|(?:能|可以)[^，,。？?\n]{{0,6}}毕业|毕业吗", re.IGNORECASE,
)
_SENTENCES = re.compile(r"[^.?!。？！।\n]+[?？]?")
# 계절수업을 듣고도 학점이나 과목이 모자란다고 말한 질문(「계절로 채워도 2학점이 비는데」). 이 학생은 졸업하지 못하고 다음 학기에 등록해야 한다.
# 「이번 학기 다 들어도 3학점 모자라서 계절로 채우려고요」는 고르지 않는다. 계절수업을 말한 뒤에 모자란다는 말이 올 때만 본다.
_SEASON = r"(?:계절|여름|겨울|방학|썸머|윈터)"
_LACKING = rf"(?:모자[라랄]|모잘라|부족(?!한)|미달|빵꾸|구멍|[못덜안]{_GAP}(?:채(?!운)|메[꾸우꿔워])|(?:학점|과목|전공|교양|[교전]필|전선|하나|개)[^.?!\n]{{0,8}}(?:남[아는았음]|비[어네는지면]|빕))"
# 자리나 시간, 평점이 모자란다는 말은 아니다.
_OF_CREDITS = r"(?:(?!자리|정원|인원|시간|출석|평점|성적|점수)[^.?!\n])"
_STILL_SHORT = re.compile(
    rf"{_SEASON}[^.?!\n]{{0,24}}(?:[어해워꿔따녀나라겨]도|는데도|고도|고{_GAP}나[면서]|로[는도]|론){_OF_CREDITS}{{0,24}}{_LACKING}"
    rf"|{_SEASON}[^.?!\n]{{0,16}}(?:들으|채우|하|따)면[^.?!\n]{{0,8}}\d{_GAP}(?:학점|과목)[이은]?{_GAP}(?:모자라|부족(?!한)|남[아는]|비)"
    r"|\b(?:summer|winter|season\w{0,4})\b[^.?!\n]{0,60}\bstill\b(?!\s{1,2}need\s{1,2}(?:to|an?|another|one|extra)\b)[^.?!\n]{0,30}\b(?:short|missing|need|left|lack|remain)"
    r"|\bstill\b(?!\s{1,2}need\s{1,2}(?:to|an?|another|one|extra)\b)[^.?!\n]{0,30}\b(?:short|missing|need|left|lack|remain)[^.?!\n]{0,30}\b(?:after|with)\b[^.?!\n]{0,20}\b(?:summer|winter|season)"
    r"|\b(?:summer|winter|season\w{0,4})\b[^.?!\n]{0,30}\b(?:won['’]?t|will\s{1,2}not)\s{1,2}(?:be\s{1,2})?(?:enough|cover)"
    r"|(?:季节|暑[期假]|寒假)[^。？?\n]{0,16}(?:还|仍|也)[^。？?\n]{0,4}(?:[差剩]|缺(?![人席课勤])|不[够足](?!时间))|(?:季节|暑[期假]|寒假)[^。？?\n]{0,10}[补修凑]不[完齐满够]"
    r"|(?:समर|विंटर|सीज़न|सीजन|मौसमी)[^।?\n]{0,30}(?:(?:बाद|पर|करके|कर)\s{1,2}भी|बावजूद)[^।?\n]{0,40}(?:कम|बाकी|बाक़ी|बच|शेष)",
    re.IGNORECASE,
)
# 그 뒤에 계절수업을 또 듣는다고 하면, 그것으로 마저 채울 수 있는지 물은 것이다(「작년 여름에 들었는데도 2학점 모자라요. 이번 겨울에 또 들으면 졸업되나요?」).
_ANOTHER_SEASON = re.compile(rf"{_SEASON}|[또더]{_GAP}[들듣채]|summer|winter|season|another\s{{1,2}}(?:one|class|course)|季节|暑[期假]|寒假|再[上修选]|समर|विंटर|सीज़न|सीजन|मौसमी", re.IGNORECASE)
# 「3년 만에 졸업하는 방법 있어?」
_SOONER = (
    rf"(?:[1-3]{_GAP}년{_GAP}(?:반{_GAP})?|[5-7]{_GAP}학기{_GAP})만에[^.?!\n]{{0,10}}졸업"
    rf"|(?:일찍|빨리|앞당겨){_GAP}졸업|졸업[을은]?{_GAP}(?:좀{_GAP})?(?:일찍|빨리|앞당)"
)
# 남들보다 먼저 졸업할 수 있는지 묻는 말. 「한 학기 덜 다니고」도 같은 일을 묻는다.
_EARLIER = re.compile(
    rf"{_SOONER}|조기{_GAP}졸업|(?:먼저|미리){_GAP}졸업|졸업[을은]?{_GAP}(?:먼저|미리|당[기겨길긴])|졸업{_GAP}시기[를을]?{_GAP}(?:좀{_GAP})?(?:앞당|당[기겨길긴])"
    rf"|(?:한|두|[12]){_GAP}학기{_GAP}[를만]?{_GAP}(?:일찍|빨리|먼저|덜|앞당|당[기겨길긴]|줄[이여일])"
)
# 신청하는 때와 서류를 물은 말. 조기졸업을 신청하는 일은 이름이 같은 다른 조에 있고, 더 붙이는 말이 없으면 그 조가 먼저 나온다.
_HOW_TO_APPLY = re.compile(r"(?:신청|접수)[^.?!\n]{0,12}(?:언제|어떻게|어디|방법|기간|기한|절차)|(?:언제|어떻게|어디)[^.?!\n]{0,12}(?:신청|접수)|서류")
# 졸업에 필요한 학기를 아직 다 등록하지 않았다고 말한 질문. 「1학기」와 「2학기」는 몇 번째 학기가 아니라 봄 학기와 가을 학기를 부르는 말이고,
# 「1학년 교양이 비어서」, 「2학년 마치고 군대 갔다가」는 지금 몇 학년인지 말한 것이 아니어서 고르지 않는다. 건축학전공은 5년, 10학기를 다닌다.
_NOT_TAKEN = rf"(?:(?:다{_GAP})?(?:등록{_GAP}[을은]?{_GAP})?[안못덜]{_GAP}(?:다[니녀녔닐님]|등록|[하해했할]|채[우워웠울])|없이|건너|빼[고면도]|스킵)"
_SEMESTERS_LEFT = re.compile(
    rf"{_EARLIER.pattern}|(?<!\d)(?:[3-7]{_GAP}학기(?!{_GAP}휴학)|[12]{_GAP}학기{_GAP}째)|(?:4{_GAP}학년{_GAP}1{_GAP}학기|(?<!\d)(?:4{_GAP}-{_GAP}1|[1-3]{_GAP}-{_GAP}[12])(?!\d))(?!{_GAP}때)"
    rf"|[1-3]{_GAP}학년(?:{_GAP}[12]{_GAP}학기)?{_GAP}(?:이(?![번전후수과])|인데|인{_GAP}학생|예요|입니다|임|생|재학|다니는|(?:까지{_GAP})?만?{_GAP}(?:다니|마치|끝나|끝내|하)고{_GAP}(?:바로{_GAP})?졸업)"
    rf"|건축(?!{_GAP}공|[^.?!\n]{{0,5}}(?:말고|아니|아닌))[^.?!\n]{{0,12}}(?:4{_GAP}학년|[89]{_GAP}학기)|5{_GAP}학년{_GAP}1{_GAP}학기"
    rf"|(?:(?:[8팔]|10|막|마지막|남은){_GAP}학기|[45]{_GAP}학년){_GAP}[를을은는]?{_GAP}{_NOT_TAKEN}"
    rf"|(?:한|두|세|[1-7]){_GAP}학기{_GAP}[가는]?{_GAP}(?:더{_GAP})?남[았는]|학기{_GAP}[가는]?{_GAP}(?:아직{_GAP})?(?:더{_GAP})?남(?:았|은{_GAP}(?:학생|사람|상태))"
    r"|\b(?:third|fourth|fifth|sixth|seventh|3rd|[4-7]th)[\s-]{1,2}semester|\b(?:a|my)\s{1,2}(?:first|second|third|1st|2nd|3rd)[\s-]{1,2}year\b(?!\s{1,2}(?:course|class|subject|credit))"
    r"|\b(?:freshman|sophomore|junior)\b(?!\s{1,2}(?:course|class|subject|college))|\bearl(?:y|ier)\b|\bahead\s{1,2}of\s{1,2}(?:time|schedule)|\bin\s{1,2}(?:three|3|3\.5)\s{1,2}years"
    r"|\b(?:without|skip\w{0,4})\s{1,2}(?:an?|my|the)\s{1,2}(?:8th|eighth|last|final|senior|fourth|4th)\s{1,2}(?:semester|year)|\bsemesters?\s{1,2}(?:still\s{1,2})?(?:left|remaining|to\s{1,2}go)"
    r"|(?<![十\d])[三四五六七3-7]\s?个?学期|大[一二三](?![^，,。？?\n]{0,4}[的时課课])|大四上|[一二三]年级(?![^，,。？?\n]{0,4}[的时课])|提[前早]|早[点些]?毕业|[不没跳][^，,。？?\n]{0,4}(?:大四|第八个?学期|最后一?个?学期)"
    r"|(?:तीसरे|चौथे|पांचवें|पाँचवें|छठे|छठवें|सातवें|(?<!\d)[3-7](?:rd|th|वें)?)\s{1,2}सेमेस्टर|(?:पहले|दूसरे|तीसरे)\s{1,2}(?:साल|वर्ष)(?!\s{1,2}क[ाेी]\s{1,2}(?!छात्र|विद्यार्थ|स्टूडेंट))|जल्दी|समय\s{1,2}से\s{1,2}पहले",
    re.IGNORECASE,
)
# 학교로 돌아오거나 편입한 뒤에 다닌 학기는 모두 몇 학기를 등록했는지를 말하지 않는다(「복학하고 3학기 다녔어」).
_SINCE_COMING_BACK = re.compile(rf"(?:휴학|복학|편입|전역|제대)[^.?!\n]{{0,12}}?[1-7]{_GAP}학기(?:{_GAP}째)?")
# 졸업하는 때를 물은 말과, 규정이 그 일을 부르는 이름. 학생은 이 이름을 쓰지 않아 하나도 찾지 못했다.
_TIMING = (
    # 「졸업 미루고 싶어」, 「졸업 안 하고 한 학기 더 있고 싶어요」
    (re.compile(
        rf"졸업[을은도]?{_GAP}(?:(?:좀|또|더|[한두12]{_GAP}(?:학기|번|년)(?:{_GAP}(?:만|정도|쯤))?){_GAP})?(?:미루|미뤄|미룰|늦추|늦춰|늦출|늦게|연기|유예|뒤로)"
        rf"|졸업[을은]?{_GAP}안{_GAP}하고[^.?!\n]{{0,12}}(?:더|있)"
    ), "학사학위취득유예"),
    (_LONGEST_STAY, "재학연한"),
    (re.compile(_SOONER), "조기졸업"),
)
_NOT_THE_TIMING = re.compile(rf"휴학(?!생|{_GAP}(?:기간{_GAP})?(?:은|을)?{_GAP}(?:빼|제외|포함|말고))|교환|교류|계절|기숙사|생활관|장학|실습|인턴")
# 재학연한의 조는 「수업 연한의 2배」라고만 적어서, 햇수를 답하려면 수업연한의 조도 함께 찾아야 한다. 대학원의 재학연한은 햇수로 적혀 있고,
# 「재학연한이 지나면 어떻게 돼?」의 답은 제적을 적은 조에 있으므로 붙이지 않는다.
_NOT_THE_NORMAL_YEARS = re.compile(rf"대학원|석사|박사|재학{_GAP}연한[을를이]?{_GAP}(?:지나|지났|넘|초과)")
_AUGUST = re.compile(rf"(?:8월|여름|코스모스)(?:에|달에)?{_GAP}졸업")
_GRADUATE_SCHOOL = re.compile(r"대학원|석사|박사")
_GRADE_AVERAGE = re.compile(r"졸업[^?!\n]{0,20}평점|평점[^?!\n]{0,20}졸업")
# 조기졸업에 필요한 평점과 성적을 다시 받는 일은 다른 조에 있다.
_NOT_THE_GRADE_AVERAGE = re.compile(r"조기|먼저|빨리|일찍|앞당|졸업\s?논문|\d\s?(?:학기|년|학년)|재수강|학사경고|장학|편입|전과|교직|복수|부전공")

# 「유학생인데」, 「유학생이라서」처럼 붙여 말할 때가 많아 동의어 표가 아니라 글에서 찾는다.
_FOREIGN_STUDENT = re.compile(rf"유학생|국제{_GAP}학생|외국인(?!{_GAP}(?:교수|강사|교환|등록|친구))")
_ABOUT_COURSES = re.compile(r"학점|과목|교과|교양|전공|필수|이수|졸업|인증|한국어|교육과정|커리큘럼|들어(?![와온오가갈간])|들으|들을|듣|배우|배워")
_NOT_ABOUT_COURSES = re.compile(r"입학(?!했|한|해|년|연도)|편입|교환|바꾸|바꿀|바꿔|학점\s?인정|한\s?학기|학기당|최대|유지|장학|기숙사|비자|보험|증명서|학사경고|논문|조기|대학원|석사|박사")

_FOREIGN_STUDENT_ABROAD = re.compile(
    r"\b(?:international|foreign|overseas)\s{1,2}(?:(?!exchange)\w{1,15}\s{1,2})?students?\b|\bforeigners?\b"
    r"|留学生|国际学?生|外国学?生|外籍"
    r"|(?:विदेशी|अंतर\u094d?राष्ट्रीय|इंटरनेशनल|फॉरेन)\s{0,2}(?:छात्र|स्टूडेंट|विद्यार्थ)"
)

# 외국어 질문에 모두 있어야 하는 말, 한국어 검색어에 이미 있으면 그대로 두는 말, 없으면 앞에 붙일 말.
# 모델은 규정의 이름을 몰라서 「mileage points」를 「졸업 학점」으로, 「和导师面谈」을 「졸업 면담」으로 옮긴다.
_FOREIGN_TOPICS = (
    (
        (re.compile(
            r"\bmileage\b|\b(?:extra|co|non)[\s-]{0,2}curricular\s{1,2}(?:\w{1,12}\s{1,2})?(?:points?|scores?|credits?)"
            r"|里程|非教科|课外(?:活动)?(?:积分|分数)"
            r"|माइलेज|(?:एक्स्ट्रा|नॉन|को)[\s-]{0,2}करि(?:कु|क्यु)लर\s{1,2}(?:पॉइंट|अंक|स्कोर)"
        ),),
        re.compile("비교과|마일리지"), "비교과 마일리지",
    ),
    (
        (re.compile(
            r"\badvis[eo]r\b.{0,20}(?:counsel|meeting|session|consult)"
            r"|\b(?:meet|see|talk|counsel\w{0,5}|consult\w{0,6}|session)\b.{0,20}\badvis[eo]r"
            r"|(?:导师|指导教授|指导老师).{0,8}(?:面谈|咨询|谈话|见面)|(?:面谈|咨询|谈话).{0,8}(?:导师|指导教授|指导老师)"
            r"|(?:एडवाइज\u093c?र|गाइड|सलाहकार).{0,25}(?:मिल|काउंसल|मीटिंग|परामर्श)"
        ),),
        re.compile(rf"교수님?{_GAP}(?:상담|면담)"), "지도교수 상담",
    ),
    (
        (
            _FOREIGN_STUDENT_ABROAD,
            re.compile(
                r"^(?!.{0,300}(?:regist|enrol|选课|पंजीकरण|रजिस्ट्रेशन)).{0,300}"
                r"(?:\b(?:courses?|class(?:es)?|subjects?|credits?|curriculum)\b|学分|课|科目|क्रेडिट|कोर्स|विषय)"
            ),
            re.compile(
                r"\brequire|\bmandatory\b|\bcompulsory\b|\bmust\b|\bneed|\bha(?:ve|s) to\b|\bhow many\b"
                r"|必修|必须|要修|需要|多少|几个|अनिवार्य|ज\u093c?रूरी|कितन|चाहिए"
            ),
        ),
        # 모델이 다른 일을 물은 말로 옮겼으면 그 일을 찾는다. 수강신청은 「들어야 하는 과목」을 잘못 옮긴 말일 때가 많아 여기 넣지 않는다.
        re.compile(rf"교과{_GAP}이수|{_OTHER_MATTERS}|{_NOT_ABOUT_COURSES.pattern}"), "외국인 교과이수",
    ),
)


def graduation_terms(text: str, words: Sequence[str]) -> tuple[str, ...]:
    """졸업이나 유학생의 이수에 필요한 것을 물은 줄이면 더 찾을 말을, 아니면 빈 묶음을 돌려준다. `words`는 그 줄의 핵심 낱말이다."""

    if not _NOT_THE_TIMING.search(text) and (timing := tuple(name for said, name in _TIMING if said.search(text))):
        return (*timing[:1], *(YEARS if timing[0] == "재학연한" and not _NOT_THE_NORMAL_YEARS.search(text) else ()))
    terms = _list_terms(text, words)
    if _AUGUST.search(text):
        terms += IN_AUGUST
    if (
        _FOREIGN_STUDENT.search(text) and _ABOUT_COURSES.search(text)
        and not _ANOTHER_MATTER.search(text) and not _NOT_ABOUT_COURSES.search(text)
    ):
        terms += FOREIGN_STUDENT
    return terms


def asks_the_longest_stay(text: str) -> bool:
    """학교를 언제까지 다닐 수 있는지 물었는지 본다. 외국어 질문은 한국어 검색어를 넣는다."""

    return _LONGEST_STAY.search(text) is not None and not _NOT_THE_TIMING.search(text)


def _asks_only_a_price(text: str) -> bool:
    """값만 물었는지 본다. 졸업할 수 있는지도 묻거나(「졸업되나요? 수강료는 얼마예요?」) 다음 학기를 말했으면(「9학기 등록금 얼마예요?」) 아니다."""

    if not _PRICE.search(text) or _NEXT_SEMESTER.search(text) or _CAN_GRADUATE.search(text):
        return False
    return not any(part[-1] in "?？" and _FINISHING.search(part) and not _PRICE.search(part) for part in _SENTENCES.findall(text))


def asks_to_finish(text: str) -> bool:
    """남은 학점을 채우고 학교를 마칠 수 있는지 물었는지 본다. 외국어 질문은 질문과 한국어 검색어를 함께 넣는다."""

    return not _asks_only_a_price(text) and bool(
        _FINISHING.search(text)
        or REGISTERING.search(text) and _FILLED_UP.search(text)
        or _NEARLY_DONE.search(text) and not _ANOTHER_SEASON_MATTER.search(text)
        or stays_short(text)
    )


def asks_another_season_matter(text: str) -> bool:
    """계절수업의 돈, 때, 과목처럼 졸업이 아닌 일을 물었는지 본다. 등록도 말했으면(「여름에 채우면 9학기 등록은 언제 해요?」) 남은 학기를 물은 것으로 본다."""

    return _ANOTHER_SEASON_MATTER.search(text) is not None and REGISTERING.search(text) is None


def stays_short(text: str) -> bool:
    """계절수업을 듣고도 졸업할 학점이 모자란다고 말했는지 본다."""

    found = _STILL_SHORT.search(text)
    return found is not None and _ANOTHER_SEASON.search(text, found.end()) is None


# 몇 학점이 모자란다고 말한 곳. 이미 들은 학점(「15학점만 들었는데」)은 아니고, 50학점부터는 졸업학점이나 모두 합친 학점을 말한 것으로 본다.
_NUMBER = r"(?<![\d.])([1-4]?\d)"
_STILL_NEEDED = rf"(?:모자|모잘|부족|남[았은는아음]|비[어었네는]|빠[져졌진지]|미달|[빵펑]꾸|펑크|구멍|[못덜]{_GAP}(?:채|들었|들은|땄|딴)|더{_GAP}(?:들|따|채|필요|이수|있어야))"
_CREDITS_LEFT = re.compile(
    rf"{_NUMBER}{_GAP}학점(?:(?!들었|들은|듣|땄|이수|채웠|채우)[^.?!\n\d]){{0,8}}{_STILL_NEEDED}"
    rf"|학점{_GAP}[이은]?{_GAP}{_NUMBER}{_GAP}개?{_GAP}(?:정도|쯤|[가나는])?{_GAP}{_STILL_NEEDED}"
    rf"|(?:모자란|모자라는|부족한|남은|비는|빠진|못{_GAP}채운|나머지|졸업까지)(?:(?!학기|시간|기간)[^.?!\n\d]){{0,8}}{_NUMBER}{_GAP}학점|(?:모자란|부족한|남은){_GAP}학점{_GAP}[은이]?{_GAP}{_NUMBER}(?!\d)|(?<!\d)-{_NUMBER}{_GAP}학점"
    rf"|\b{_NUMBER}\s{{1,2}}(?:\w{{1,10}}\s{{1,2}}){{0,2}}credits?\b[^.?!\n\d]{{0,16}}\b(?:short|left|missing|remain|away|behind|to\s{{1,2}}go)"
    rf"|\b{_NUMBER}\s{{1,2}}(?:short\b|(?:more|remaining|missing|extra|additional)\s{{1,2}}(?:\w{{1,10}}\s{{1,2}})?credits?\b)"
    rf"|\b(?:short|missing|lack(?:ing)?|remaining|still\s{{1,2}}need|need\s{{1,2}}another)\s{{1,2}}(?:\w{{1,8}}\s{{1,2}}){{0,2}}{_NUMBER}\s{{1,2}}(?:\w{{1,10}}\s{{1,2}})?credits?\b"
    rf"|(?:[差缺欠剩]|还(?:需|得|要))[^。？?\n\d]{{0,4}}{_NUMBER}\s?个?学分|{_NUMBER}\s?个?学分[^。？?\n\d]{{0,3}}(?:没[修拿补上]|未[修拿完]|不够)"
    rf"|{_NUMBER}\s{{1,2}}(?:और\s{{1,2}})?क्रेडिट[^।?\n\d]{{0,12}}?(?:कम|बाकी|बाक़ी|बच|शेष|चाहिए|छूट)|(?:बचे|बाकी|बाक़ी|शेष)\s{{1,2}}{_NUMBER}\s{{1,2}}क्रेडिट",
    re.IGNORECASE,
)
# 말로 적은 학점 수(「스무 학점」, 「학점 십육개」). 숫자로 바꿔 놓고 읽는다.
_TENS = {"열": 10, "십": 10, "스무": 20, "스물": 20, "이십": 20, "서른": 30, "삼십": 30, "마흔": 40, "사십": 40}
_ONES = {
    "한": 1, "일": 1, "두": 2, "이": 2, "세": 3, "삼": 3, "네": 4, "사": 4, "다섯": 5, "오": 5,
    "여섯": 6, "육": 6, "일곱": 7, "칠": 7, "여덟": 8, "팔": 8, "아홉": 9, "구": 9,
}
_SPELLED_CREDITS = re.compile(
    rf"(?<![가-힣])(?:({'|'.join(_TENS)})(?:{_GAP}({'|'.join(_ONES)}))?|({'|'.join(_ONES)}))(?={_GAP}(?:학점|개))"
)
# 졸업학점과 지금까지 들은 학점. 「130학점 중에 121학점밖에 안 돼요」는 둘의 차이만큼 모자란다는 말이다.
_ALL_CREDITS = re.compile(r"(?<![\d,])1(?:0[1-9]|[1-6]\d)(?!,?\d)")
# 여름과 겨울에 나눠 듣거나 다른 학점을 정규학기에 먼저 듣는다고 하면, 한 번에 딸 수 있는 학점과 견줄 수 없다.
_TWO_SEASONS = re.compile(
    rf"(?:여름|하계|썸머)[^.?!\n]{{0,20}}(?:겨울|동계|윈터)|(?:겨울|동계|윈터)[^.?!\n]{{0,20}}(?:여름|하계|썸머)|(?:계절|방학)[^.?!\n]{{0,8}}(?:두|세|2|3){_GAP}번"
    r"|\bsummer\b[^.?!\n]{0,40}\bwinter\b|\bwinter\b[^.?!\n]{0,40}\bsummer\b|\btwice\b|\btwo\s{1,2}(?:seasons?|sessions?|summers?|winters?)\b"
    r"|[暑夏][^。？?\n]{0,12}[寒冬]|[寒冬][^。？?\n]{0,12}[暑夏]|两[次个](?:季节|假期)?学期|समर[^।?\n]{0,30}विंटर|विंटर[^।?\n]{0,30}समर|दो\s{1,2}(?:बार|सीज़न|सीजन)",
    re.IGNORECASE,
)
_SOME_FIRST = re.compile(
    rf"\d{_GAP}학점{_GAP}(?:[은을만]|정도)?{_GAP}(?:듣고|따고|채우고|하고|이수하고)|나머지(?!{_GAP}\d)|이번{_GAP}학기[^.?!\n]{{0,6}}(?:수강|듣)"
    r"|\bthe\s{1,2}(?:rest|others?)\b|\bthis\s{1,2}(?:semester|term)\b|(?:剩下|其余|余下)的?(?!\s?\d)|[这本]学期|इस\s{1,2}सेमेस्टर|बाकी(?!\s{1,2}(?:\d|है|रह))",
    re.IGNORECASE,
)


def lacks_more_than(text: str, most: int) -> bool:
    """계절수업 한 번에 딸 수 있는 학점(`most`)보다 많은 학점이 모자란다고 말했는지 본다."""

    if _TWO_SEASONS.search(text):
        return False
    text = _SPELLED_CREDITS.sub(lambda found: str(_TENS.get(found[1], 0) + _ONES.get(found[2] or found[3], 0)), text)
    said = [(int(next(filter(None, found.groups()))), found.end()) for found in _CREDITS_LEFT.finditer(text)]
    if len(whole := [(int(found[0]), found.end()) for found in _ALL_CREDITS.finditer(text)]) == 2:
        said.append((abs(whole[0][0] - whole[1][0]), whole[1][1]))
    return any(credits > most and not _SOME_FIRST.search(text, end) for credits, end in said)


def has_semesters_left(text: str) -> bool:
    """졸업에 필요한 학기를 아직 다 등록하지 않은 학생의 질문인지 본다. 외국어 질문은 질문과 한국어 검색어를 함께 넣는다."""

    return _SEMESTERS_LEFT.search(_SINCE_COMING_BACK.sub(" ", text)) is not None


def semester_terms(text: str) -> tuple[str, ...]:
    """계절수업을 물은 줄에 더 붙일 말. 등록할 학기가 남은 학생이 졸업할 수 있는지 물었으면 몇 학기를 등록해야 하는지 적은 조를 찾는다."""

    if REVIEWED[0] in text:
        return SEMESTERS  # 외국어 질문에는 `chat_relevance.keep_topic`이 이 말을 되살려 둔다.
    if not (asks_to_finish(text) and has_semesters_left(text)):
        return ()
    if not _EARLIER.search(text):
        return SEMESTERS
    return () if _HOW_TO_APPLY.search(text) else EARLIER


def credits_asked(text: str) -> tuple[bool, bool]:
    """교양이 몇 학점인지, 전공이 몇 학점인지 물었는지를 차례로 돌려준다. 외국어 질문은 한국어 검색어를 넣는다."""

    terms = set(graduation_terms(text, (text,)))
    return terms.issuperset(GENERAL_COURSES) or terms.issuperset(BOTH_CREDITS), terms.issuperset(MAJOR_CREDITS)


_MAJOR_WITH_ITS_OWN_SECTION = rf"(?:부|복수|융합|연계){_GAP}전공"
# 그 전공들의 절마다 하나씩 있어 거의 같은 글을 되풀이하는 조의 제목.
_IN_EVERY_SECTION = re.compile(rf"재학연한|지원{_GAP}자격|선발{_GAP}절차|\((?:이수학점|{_MAJOR_WITH_ITS_OWN_SECTION})")
_TWO_MAJORS = re.compile(r"주전공|두(?:번째|개|가지)?의?전공|전공[을이은]?두")


def list_article_test(query: str, words: Collection[str]) -> Callable[[str, str], bool] | None:
    """AI에 보낼 후보가 정해진 질문이면, 조의 이름과 본문을 받아 보낼 조인지 가리는 함수를 돌려준다. 아니면 None이다. `words`는 검색어다.

    학교를 언제까지 다닐 수 있는지 물었으면 재학연한의 조만 보낸다. 복수전공, 부전공, 연계전공, 융합전공의 절에도 재학연한의 조가 있고
    모두 「수업연한의 2배」라고 되풀이하므로, 그 전공을 말했을 때만 보낸다. 재학연한이라는 말을 직접 썼으면 그 말이 나오는 다른 조도 둔다.
    졸업에 드는 학점을 물었을 때도 그 전공들의 조는 전공을 말했을 때만 보낸다. 복수전공의 조에 학과의 이름이 적혀 있어서, 그 학과 학생이
    「소프트웨어전공 졸업하려면 몇 학점?」이라고만 물어도 맨 앞에 와서 복수전공의 학점을 답하게 했다. 복수전공 지원자를 무엇으로 뽑는지
    물었을 때(`선발절차`)도 같다. 네 전공의 지원자격과 선발 절차가 거의 같은 글이라, 가리지 않으면 묻지 않은 전공까지 답에 늘어놓는다.

    졸업에 필요한 것을 통째로 물었으면 목록을 적은 조들과, 질문이 함께 말한 것(「휴학했는데 졸업하려면」의 휴학)을 적은 조만 보낸다. 「학위 수여의 취소」나 「학적부 열람」처럼
    졸업이라는 말만 든 조는 근거 카드에 뜰 까닭이 없다. 두세 글자 말은 여러 조에 흩어져 있어 조의 이름에서만 찾고, 「연계전공」처럼 네 글자부터는 본문에서도 찾는다.

    졸업사정의 조는 졸업요건의 조가 적은 것을 「…의 이수 여부」로 되풀이한다. 둘을 함께 보내면 모델이 두 목록을 섞어, 복수전공과 부전공까지
    모두 이수해야 졸업하는 것처럼 적었다. 졸업사정을 물은 말은 가리지 않는다. 등록할 학기가 남은 학생이 계절학기로 졸업할 수 있는지 물었을 때도
    가리지 않는다. 몇 학기를 등록해야 하는지가 그 조에 있다.
    """

    asked = re.sub(r"\s", "", query)

    def of_a_named_major(path: str, text: str) -> bool:
        if not _IN_EVERY_SECTION.search(path) or not (major := re.search(_MAJOR_WITH_ITS_OWN_SECTION, text)):
            return True
        name = re.sub(r"\s", "", major[0])
        return name in words or name in asked or _TWO_MAJORS.search(asked) is not None

    if "재학연한" in words:
        titles = ("",) if "재학연한" in asked else {"재학연한", *YEARS} & set(words)
        return lambda path, text: of_a_named_major(path, text) and any(title in path for title in titles)
    if not set(WHOLE_LIST) <= set(words) or re.search("사정|심사", query) or set(SEMESTERS) <= set(words):
        return of_a_named_major if {"졸업학점", "전공과목의이수", "기초교양", "선발절차"} & set(words) else None
    named = [word for word in words if word not in WHOLE_LIST and not word.startswith(_IN_ANY_QUESTION)]

    def belongs(path: str, text: str) -> bool:
        if "졸업사정" in path or not of_a_named_major(path, text):
            return False
        return any(title in path for title in WHOLE_LIST) or any(
            word in path or (len(word) > 2 and word[:-1] in path) or (len(word) > 3 and word in text) for word in named
        )

    return belongs


def lost_topics(question: str, words: str) -> tuple[str, ...]:
    """외국어 질문이 말한 것 가운데 한국어 검색어에서 빠진 것을 규정의 말로 돌려준다."""

    return tuple(
        topic for asked, kept, topic in _FOREIGN_TOPICS
        if all(said.search(question) for said in asked) and not kept.search(words)
    )


def _list_terms(text: str, words: Sequence[str]) -> tuple[str, ...]:
    if _ITEM.search(text) and "장학" not in text:
        return ONE_ITEM
    if "졸업학점" in text and not any("졸업학점" in word for word in words):  # 「졸업학점몇학점이에요」처럼 붙여 쓰면 끝말과 함께 버려진다.
        return ("졸업학점",)
    asked = _SITUATION.sub("", text)
    if _GRADUATE_SCHOOL.search(text):
        return ()
    if _GRADE_AVERAGE.search(text) and not _NOT_THE_GRADE_AVERAGE.search(text):
        return GRADE_AVERAGE
    others = _ANOTHER_MAJOR if _MISSED_A_COURSE.search(text) else _ANOTHER_MATTER
    if (
        re.search("졸업|학위", text) and _REQUIRED_COURSES.search(text)
        and not any(other.search(text) for other in (_NOT_THE_GENERAL_COURSES, others, _ACCREDITATION))
        and not re.search("사정|심사", text)  # 졸업사정을 물었으면 그 조가 답이다.
    ):
        major, general = (re.search(word, text) is not None for word in ("전공|전필", "교양|교필"))
        return REQUIRED_COURSES if major == general else REQUIRED_MAJOR_COURSES if major else REQUIRED_GENERAL_COURSES
    others = (_NOT_THE_GENERAL_COURSES, _ANOTHER_MATTER, _ACCREDITATION)
    if _HOW_MUCH_TO_TAKE.search(text) and not any(other.search(text) for other in (_WHAT_ELSE, _OTHER_CREDITS, *others)):
        general, major = _ANY_GENERAL_COURSES.search(text), _MAJOR_COURSES.search(text)
        if general or major:
            return BOTH_CREDITS if general and major else GENERAL_COURSES if general else MAJOR_CREDITS
        if "학점" in text and ("졸업" in text or _IN_TOTAL.search(text)):
            return CREDITS
    if "졸업" in text and _GENERAL_COURSES.search(text) and not any(other.search(text) for other in (_NAMES_THE_LIST, *others)):
        return GENERAL_COURSES
    if _ASKS_ANOTHER_ARTICLE.search(asked):
        return ()
    the_list = ACCREDITATION if _ACCREDITATION.search(text) else WHOLE_LIST
    if _NAMES_THE_LIST.search(text):
        return the_list
    if _ANOTHER_MATTER.search(asked):
        return ()
    if _HOW_MANY_YEARS.search(asked) and "편입" not in text:
        return YEARS
    if _COURSES_AND_YEARS.search(asked):
        return ()
    if _APPLIES.search(text):
        return REVIEWED
    if _SHARED_ITEM.search(text) and _MUST.search(text):
        return ONE_ITEM
    names_nothing_else = (
        any(word.startswith("졸업") for word in words) and all(map(_NO_OTHER_TOPIC.fullmatch, words)) and not _WHEN_OR_WHERE.search(text)
    )
    return the_list if names_nothing_else or _ASKS_WHAT.search(text) else ()

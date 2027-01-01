"""등급을 대고 재수강을 물은 질문인지 가리고, 무엇을 물었는지 읽는다.

서버가 등급을 견주어 적는 줄(`letter_grades.compare`)은 그것을 물은 질문에는 답을 바로잡지만, 닮기만 한 질문에 붙으면 맞던 답을 망친다.
「전체 평점 B0예요」, 「분반 A인데」, 「전과하면 전필 F는」처럼 닮은 질문 31개를 세 번씩 물으니 틀린 답이 12개에서 56개로 늘었다(2026-12-29
실제 모델). 닮은 말을 하나씩 빼는 것으로는 막지 못했다. 그래서 거꾸로, 확실한 질문만 읽는다. 애매하면 이 파일이 없을 때와 똑같이 둔다.

- 확실한 질문(`Reading.sure`): 적힌 글자가 모두 과목의 성적이고, 재수강한다는 말 뒤에 모르는 말이 없다. 검색어를 더하고 견준 줄을 적는다.
- 곁에서 말한 질문: 성적과 재수강을 적었지만 묻는 것은 다른 일이다(「D+ 재수강 신청은 언제 해?」). 조문의 「C+ 등급 이하」만 풀어 적는다.
- 그 밖에는 None이다. 아무것도 바꾸지 않는다.

「다시 들어도 돼?」처럼 재수강이라고 적지 않은 질문과 「꼭 재수강해야 해?」는 더 엄하게 가린다. 앞의 것은 다시 듣는 것이 그 과목인지,
뒤의 것은 그 과목이 아직 필수인지에 따라 답이 뒤집힌다. 외국어 질문은 모델이 만든 한국어 검색어로 함께 가린다.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from unicodedata import normalize


# 높은 것부터. 낙제인 F가 맨 아래다.
GRADES = ("A+", "A0", "B+", "B0", "C+", "C0", "D+", "D0", "F")


def plain(text: str) -> str:
    return normalize("NFKC", text).casefold()


# --- 질문에 적힌 등급 --------------------------------------------------------------------------------------------

_LETTER_NAMES = {"에이": "A", "에": "A", "비": "B", "씨": "C", "시": "C", "디": "D", "ए": "A", "बी": "B", "सी": "C", "डी": "D"}
_PLUS = r"(?:쁠|뿔|플(?![랜랫레로]))(?:러스)?(?!러스|\s?[쁠뿔플])|加|प्लस"
_ZERO = "제[로론]|零|ज\u093c?ीरो"
_RECEIVED = r"받|맞(?![는죠지나춰])|나[오와온올왔옴]|뜨|뜬|떴|뜸|찍[혔힌혀]|주[셨신]|준(?!비)|줬"
# 글자 뒤에 오면 성적이 아닌 말(「C언어」, 「A반」, 「D-2 비자」, 「A/S」, 「f(x)」)
_NOT_A_GRADE = r"[a-z0-9+#(=]|-\d|[동반형관조팀급]|\s?(?:[쁠뿔플]|제로|언어|프로그|코딩)|\s(?:programming|language|class|section|building|visa)"
_START = r"(?<![a-z0-9])(?<![a-z][/.])"
_GRADE = re.compile(
    # 「D+」, 「b0」, 「C°」, 「C플러스」. 「C++」, 「B01호」는 등급이 아니다. 「a zero」, 「a plus」의 a는 관사라서 「an A zero」만 읽는다.
    rf"{_START}(?P<letter>[a-d])(?:(?P<plus>\+|\s?(?:{_PLUS}))|[0°]|\s?(?:{_ZERO}))(?![a-z0-9+])"
    rf"|{_START}(?P<said>(?<=\ban\s)a|[b-d])\s(?:(?P<said_plus>plus)|zero)\b"
    # 띄어 쓴 「C +」와 숫자 0 자리에 글자 O를 적은 「CO」. 성적임을 알려 주는 말이 바로 뒤에 올 때만이다.
    rf"|{_START}(?P<typed>[a-d](?:\s\+|o))(?=\s?(?:{_RECEIVED}|인데|과목)|[가-힣]?\s?재수)"
    # 「씨쁠」, 「비제로」. 앞에 글자가 붙은 것은 버린다. 「준비 플러스」의 「비」는 등급이 아니다. 「쁠」은 등급에만 쓰는 말이라 붙여 써도 읽는다.
    rf"|(?:(?<!\w)|(?=[가-힣]{{1,2}}[쁠뿔]))(?P<name>{'|'.join(_LETTER_NAMES)})\s?(?:(?P<name_plus>{_PLUS})|{_ZERO})"
    # 「김민수 씨 학점」의 「씨」와 「비학점 과목」의 「비」는 등급이 아니다.
    rf"|(?<!\w)(?P<name_alone>에이|비(?!\s?학점)|(?<![가-힣]\s)씨|디)(?=\s?(?:학점|{_RECEIVED}))"
    # 「F」, 「에프」. 「P/F 과목」, 「F동」, 「피디에프」는 성적이 아니다.
    rf"|(?P<fail>{_START}f(?!{_NOT_A_GRADE})|(?<![티알디스유씨])에프(?![터엠앤]))"
    # 글자 하나만 적은 성적은 성적임을 알려 주는 말이 앞이나 뒤에 붙은 것만 읽는다. 「3학점 C언어」의 학점은 과목의 크기다.
    rf"|(?:성적|점수|등급|(?<!\d)(?<!\d\s)학점)[가-힣]?\s?:?\s?(?P<after>[a-d])(?!{_NOT_A_GRADE})"
    r"|(?:예전|옛날|기존|원래)\s?(?P<older>[a-d])(?=[은는이가도])"
    # 「B랑 C 받았는데」, 「B나 C+」의 B처럼 다른 등급과 나란히 적은 글자는 그 등급을 보고 안다. 끝없이 이어 보면 긴 질문에서 느려진다.
    rf"|{_START}(?P<before>[a-d])(?=(?:(?:랑|하고|[와나,])\s?[a-d](?:\+(?!\+)|0)?){{0,8}}(?:(?<=[+0])|\s?(?:성적|학점|등급|이하|이상|미만|초과|부터(?!\s?z)|까지|밑|아래|하나|이?면|인데|이?라서|이?라도|여도|였)"
    rf"|(?:밖에|\s?[은는이가를을도])?\s?(?:[못안]\s?)?(?:{_RECEIVED})))"
    # 「a grade of D+」의 a는 관사라서 「an A grade」만 읽는다.
    r"|\b(?:(?:got|get|received|have|had)\sa|grade\s(?:is|was|of)(?:\san?)?)\s(?P<got>[a-d])(?=\s(?:in|for|and|but|last|from)\b|[^\w\s+-]|$)|\b(?P<graded>(?<=\ban\s)a|[b-d])\sgrade\b"
    rf"|(?:得了?|拿了?|考了?个?|成绩[是为])\s?(?P<zh>[a-d])(?!{_NOT_A_GRADE}|[级加零])|{_START}(?P<hi>[a-d])(?=\s(?:ग्रेड|मिल|आय|आई))"
)


def _grade(match: re.Match[str]) -> tuple[str, int, int]:
    """적힌 등급과 그 자리. 글자 하나만 적었으면 등급은 그 글자(「C」)다."""

    part = match.groupdict()
    if letter := part["letter"] or part["said"] or part["name"] and _LETTER_NAMES[part["name"]]:
        return letter.upper() + ("+" if part["plus"] or part["said_plus"] or part["name_plus"] else "0"), *match.span()
    if part["typed"]:
        return part["typed"][0].upper() + ("+" if part["typed"].endswith("+") else "0"), *match.span()
    if part["fail"]:
        return "F", *match.span()
    if part["name_alone"]:
        return _LETTER_NAMES[part["name_alone"]], *match.span()
    name = next(name for name in ("after", "older", "before", "got", "graded", "zh", "hi") if part[name])
    return part[name].upper(), *match.span(name)


def written_grades(question: str) -> list[tuple[str, int, int]]:
    """질문(`plain`을 거친 글)에 적힌 등급과 그 자리. 과목의 성적인지는 보지 않는다."""

    return [_grade(match) for match in _GRADE.finditer(question)]


# 과목이 아닌 것의 이름. 이 말에 붙은 글자는 과목의 성적이 아니다(「평점이 B0」, 「분반은 A였는데」, 「레벨테스트 B」, 「답을 A 찍었는데」, 「B 받은 과제」).
_THINGS = "평점|평균|총점|분반|레벨|수준|단계|트랙|유형|타입|영역|코드|건물|강의실|테스트|고사|시험|퀴즈|과제|레포트|발표|출석|실기|면접|토익|토플|텝스|오픽|토픽|비자|혈액형|정답|플랜|섹션|기말|중간|리포트|팀플|숙제|쪽지"
_GOT = "(?:받은|맞은|나온|뜬)"
_NOT_A_COURSE = re.compile(rf"(?:{_THINGS}|(?<![가-힣])(?:반|조|팀|동|답|전체|총))(?:\s?(?:점수|성적|학점|결과))?(?:[은는이가을를도]|으?로|에서?는?|이?라)?\s*$")
# 받지 않은 등급(「F 받은 적 없는데」, 「F는 아닌데」), 과목이 아닌 것의 성적, 남의 성적(「A+ 받은 선배」)
_NOT_RECEIVED = re.compile(
    rf"\s?{_GOT}?\s?[적거것게건]?[은는이가도만]?\s?(?:아니(?!죠|지)|아닌(?!가)|아님|없(?!어[지진져졌질])|말고)|\s?{_GOT}\s(?:[가-힣]{{1,6}}\s?)?(?:{_THINGS})"
    rf"|\s?{_GOT}\s?(?:선배|친구|동기|후배|애(?![가-힣]*\s?인데)|형|누나|언니|오빠)"
)
_MARK = "\ue000"  # 등급이 있던 자리
# 남의 성적만 적고 자기 일을 물은 질문(「친구는 A0 받았는데 저는 재수강 돼요?」). 「친구가 D+ 받았는데 재수강 돼?」는 그 친구의 일을 물은 것이다.
_OF_A_FRIEND = re.compile(rf"(?:친구|선배|동기|후배|룸메|형|누나|언니|오빠|동생)[은는이가]\s(?:\S+\s)?{_MARK}\s?(?:받|맞|나왔|떴|인데|였)[^?!\n]*\s(?:저[는도]|나[는도]|전|난)\s")
_LONGEST_QUESTION = 3000  # 글자 수. 등급마다 앞뒤를 살피므로, 끝없이 긴 글은 읽지 않아야 서버가 느려지지 않는다.


_NEXT_WORD = re.compile(rf"\s(?P<word>[가-힣a-z0-9]+)(?P<grade>\s*{_MARK})?")
_PREDICATE = re.compile(rf"{_MARK}(?:인데|이고|이라|라서|였|이었|예요|이에요|입니다|받|맞|나왔|떴)[가-힣]*")


# --- 아는 말 ------------------------------------------------------------------------------------------------------

# 재수강을 묻는 질문에 흔히 쓰는 말의 조각. 띄어 쓴 토막 하나가 이 조각들을 이어 붙인 것이면 아는 말이다. 토막 하나라도 모르면 다른 일을 물은
# 것일 수 있다. 「교재」, 「장학금」, 「폐지」처럼 다른 일을 가리키는 말은 여기에 넣지 않는다.
_WORDS = frozenset(plain("""
재수강 제수강 재수깡 재수겅 재이수 리수강 재수강생 재수강자 리테이크 리트라이 재수 세탁 다시 또 한번 한 번 더 두번 두번째 번째 세번째 세 새로
듣 듣기 들 들을 들어 들으 들었 들려 따라 따르 묻 채 수강 이수 신청 공부 배우 배울 배워 넣 넣을 넣어
받 받아 받았 받은 받을 받는 받고 받으 맞 맞아 맞았 맞은 맞을 맞고 맞는 맞으 나오 나온 나왔 나와 나올 나옴 난 났 뜨 떴 뜬 뜸 떠 찍 찍혔 찍힌 찍혀 찍은 찍어 찍고 찍는 먹은 먹었 딴 땄 걸친 걸쳤
주 주셨 주신 줬 준 줘 줄 주는 주나 주세 주시 주실 줌 있 있어 있는 있었 있을 있나 있고 있던 있네 있음 없 없어 없는 없나 없을 없음 없죠 없지
하 할 해 했 하면 하고 하려 하는 해도 한 함 하기 하게 하자 하나 해야 하지 하다 해서 하던 하셨 하신 합니 하겠 시키 시켜 시킬 겠 긴
되 돼 될 됨 된 됐 됩 되는 되지 되어 대여 대나 가능 불가 불가능 여부 대상 자격 조건 기준 해당 허용 제한 방법 기회 성립 승산 가눙 각 막혀 막혔 막힌 걸리 걸려 포함 받아주 받아줘 받아줄
안 못 않 말 꼭 반드시 무조건 굳이 필수 의무 필요 강제 자유 그냥 걍 두 둬 둘 둔 놔 냅둬 냅두 버려 버리 버릴 넘겨 넘어 넘기 스킵 확정 문제 상관 괜찮 졸업 못해 불이익 권장 원하 의무적 강제적 자율 마음 맘 통과 낙제 고민 생기 생겨 당연 당연히 설마 생략 아니 아닌 아님 아닙 아냐 피하 피할 피해 빼박 국룰 귀찮 귀찮아 승인
최고 최대 상한 상한선 최고점 만점 어디 어디까지 몇 점 얼마 가장 높은 높게 높이 높 낮은 낮게 노리 노려 노릴 목표 올리 올릴 올려 올라 올라갔 올렸 오르 오를 까지 이상 이하 미만 초과 밑 아래 위 컷 커트라인 천장 한계 최선 제일 부터 정도 끝 획득 취득 맥스 역전 애매 애매하 낮 짜리 깎 깎여 깎임 잘리 잘려 잘린 막히 끊기 끊긴 끊겨 어려 어려우 어려울 어려워 힘들 떨어지 떨어져 떨어질 이기 엄청
예전 옛날 옛 이전 종전 기존 원래 처음 첫 전 후 뒤 새 먼저 나중 앞서 다 중 남 남아 남나 남는 남을 남고 남습 남긴 없어져 없어지 없어졌 사라져 사라지 사라졌 지워 지워져 지워지 지우 지울 빠져 빠지 빠질 빼 빼고 들어가 들어갑 반영 인정 합산 합쳐 계산 더해져 더해지 변해 변하
평균 성적표 성적증명서 기록 표시 표기 보이 보여 바뀌 바꾸 바꿀 바뀐 바꿔 덮 덮어 덮어써 덮어쓰 덮어쓰기 삭제 취소 말소 병기 복구 처리 보존 어떻게 어떡 어케 어찌 돌아가 돌아간 돌아갈 돌아와 없어짐 사라짐 살아 살려 제외 언제 유지 그대로 평점 학점 성적 점수 등급 결과 그레이드 gpa 쳐주 쳐줘 쳐줌 둘다 분모 계속 나란히 옆에 카운트 낼 낸 나쁘 다르 달라 만약 마치
과목 수업 강의 교과 교과목 전공 교양 전필 전선 교필 교선 일선 필교 지정 msc 기초 실험 실습 이론 선택 일반 과목들
이번 지난 지난번 저번 작년 재작년 올해 내년 다음 다다음 학기 학년 계절학기 계절수업 계절 여름 겨울 하계 동계 여름학기 겨울학기 방학 정규학기 정규 지금 때 적 직전 최근 여태 현재 그때 당시 신입생 새내기 재학생 마지막 막학기 전에 옛날에 언젠가 오늘 방금 어제 휴학 휴학생 복학 복학생 군휴학 동안 이미 아직 아직도 벌써 보통 정확히
저 저는 나 나는 내 제 저희 우리 학교 규정 규정상 이 그 이거 그거 저거 거 것 건 게 걸 이건 그건 이걸 그걸 이게 그게 이것 그것 이런 그런 이런거 요거 이렇게 그렇게 여기 여기서
그럼 그러면 근데 그런데 그래서 그래도 그리고 혹시 진짜 정말 진심 아예 그저 좀 조금 너무 많이 잘 아무리 열심히 딱 바로 아 앗 헐 와 음 저기 저기요 안녕하세요 안녕하십니까 안녕 감사 감사합니다 궁금 알려 알려주 알고 알 모르 모르겠 문의 질문 확인 부탁 답 답변 말씀 말이 말해 말하 설명 사실 소문 얘기 라던데 다던 리얼 실화 레알 여쭤 여쭙 여쭈 물어 제발 급해 급함 헷갈려 헷갈리 걱정 몰라 친구 선배 동기 사람 룸메 교수님 썰 아쉬 아쉬워 아까워 때문
가운데 싶 싶어 싶은 보고 보면 볼 봐 봤 봅니 보 봤자 분 님 드려 드립 드릴 가 간 갈 갔 와서 왔 경우 상태 수 줄 쪽 만큼 같 같은 같이 똑같 각각 전부 모두 모든 하나 둘 셋 넷 개 어떤 어느 무슨 뭐 뭔 뭘 뭐가 왜 골라 구조 요건
만들 만든 대신 최종 본인 솔직 솔직히 완벽 부분 이유 근거 순간 시점 예정 뜻 버튼 눌리 눌려 눌린 눌러 누르 화면 목록 욕심 그러 넘게 끌어 내용 기억 속상 노력 시작 아깝 아까운 그렇다면 도저히 괜히 과거 억울
됩니 합니 나옵 나온다 나온대 뜹니 바뀝 바꼈 바껴 바뀔 바뀜 바꿈 지웁 지운 지움 사라집 사라질 없어집 없어질 없어진 들어갈 들어감 들어갔 들어간 올립 올린 올림 오릅 오른 오름 올랐 떨어집 떨어진 떨어짐 떨어졌 보입 보인 보일 보임 보였 찍힙 찍힐 찍힘 칩 남겨 남긴 남길 남은 묶여 묶이 잡혀 잡히 쓰여 쓰이 적혀 적히 나눠 나뉘
자체 말로 안내 안내문 홈페이지 사이트 포털 시스템 반려 거절 거부 max min 놈 티 우기 우겨 믿 들었던 할쑤 댄다 댄대 할려 될려 받을려 잇 됬 됫 햇 떳 그러나 하지만 어쨌든 일단 역시 물론 특히 별로 전혀 거의 이제 이제서야 아까 매번 항상 자꾸 계속해서 여러 여러번 몇번 만일 만약에 가령
부모 부모님 엄마 아빠 어머니 아버지 아들 딸 아이 동생 언니 오빠 누나 걔 얘
망하 망한 망했 망해 망쳤 망쳐 망치 찍히 생각 추천 권하 권해 권유 조언 학생 박을 박힌 박혀 박아 깎아먹 신경 써 쓰 도전 원칙 학칙 규칙 채우 채워 채울 언젠간 갠데 그랬 허락 담 담을 담아 담으 괜찬
grade retake 열리 열려 열린 쳐 취급 실제 갑자기 막상 절대 기재 마친 마쳤 지워짐 겁 조교님 하시 줍 어중간 막아 갖 갖고 가지고 통해 통한 만회 날아가 날라가 연속 거슬 거슬려 턱걸이 쌉 하진 되진 되겠지 그렇 식으로 따로 보관 다른가 맞춰 맞추 리트 진짜로 아무래도 도와 때리
""").split())
# 다른 말 뒤에만 붙는 조각. 이것으로 시작하는 토막은 「은」, 「인데」처럼 이것만으로 된 것이 아니면 모르는 말이다(「과제」는 「과」와 「제」가 아니다).
_ENDINGS = frozenset(plain("""
은 는 이 가 을 를 의 에 에서 에게 에도 에는 엔 도 만 만은 로 으로 로도 으로도 와 과 랑 이랑 이나 이라 라 라도 이라도 라고 이라고 이란 란 보다 마저 조차 밖에 뿐 씩 쯤 요 야 여 이여 예요 에요 입니다 입니까 인 인가 인지 일까 일 죠 지 네 냐 니 임 면 으면 고 며 라서 이라서 여서 이어서 여도 이어도 어도 아도 였 이었 던 던데 었 았 습니 니다 니까 까 데 한테 는지 은지 을지 는가 은가 나요 까요 을까 래 려 려고 려는 려면 으려 길 자 구 군 거든 으니까 서 어서 아서 어 아 음 다 다고 다는 단 대 댔 라며 다며 면서 지만 든 든지 도록 냐고 노 염 욤 욥 삼 셈 시 드 용 게요 는데 은데 인데 네요 대요 래요 래도 잖 앗 엇 겟 꺼 껀 껄 께 겨 카 꼬 능교 당가 예 바께 따리 져 낭
""").split())
_LONGEST = max(map(len, _WORDS | _ENDINGS))
_CHUNK = re.compile(rf"[가-힣a-z{_MARK}]+")
# 조각을 이어 붙이면 되지만 다른 일을 가리키는 말
_FALSE_FRIEND = re.compile(
    r"이의|제도|제대|전자|전시|개인(?!데|가)|대여|대면|한도|할인|답안|답지|보고서|확인서|(?<![건는은을될할])지도|고시|고용|고지|수시|도서|이자(?!나)|일시|일자|시작일|해지|(?:자유|자율|다|이중|주)전공|자유학기|초과학기|과대|다쳐"
    r"|임용|채용|채점|위임|후보|군대|군인|주말|주간|중도(?!에)|(?<!어)중간(?!에)|중단|거주|노래|보건|보안|안전|카드|수업일수|졸업요건|용지|요일|교과서|일과"
)


def _is_known(chunk: str) -> bool:
    """토막이 아는 조각들을 이어 붙인 것인지. 앞에서부터 조각이 끝날 수 있는 자리를 모두 적어 가므로 토막이 길어도 느려지지 않는다."""

    if _FALSE_FRIEND.search(chunk):
        return False
    # 자리마다 거기까지 이어 붙일 수 있는지를 둘로 나눠 적는다. 앞의 것은 붙는 조각만으로 온 것이다.
    endings, words = [True] + [False] * len(chunk), [False] * (len(chunk) + 1)
    for start in range(len(chunk)):
        if not (endings[start] or words[start]):
            continue
        if chunk[start] == _MARK or chunk[start].isdigit():
            words[start + 1] = True
        for end in range(start + 1, min(start + _LONGEST, len(chunk)) + 1):
            piece = chunk[start:end]
            if piece in _ENDINGS:
                endings[end], words[end] = endings[end] or endings[start], words[end] or words[start]
            if piece in _WORDS and (start == 0 or words[start]):
                words[end] = True
    return endings[-1] or words[-1]


# --- 재수강을 물었는지 --------------------------------------------------------------------------------------------

_RETAKE = r"(?:[재제]수[강깡겅]|재이수|(?<![가-힣])리수강)"
_AGAIN = r"(?:다시|또|한\s?번만?\s?더|함\s?더|두\s?번째)"
# 재수강이라고 적은 말. U+1100은 `plain`을 거친 「ㄱ」이다(「재수ㄱ?」).
_SAID = re.compile(rf"{_RETAKE}|재수\s?(?:되|돼|가능|\u1100)|(?:학점|성적)\s?세탁|리테이크|리트라이|\bretake")
# 재수강이라고 적지 않고 다시 듣는다고 적은 말. 「새로 듣는 과목」은 처음 듣는 과목이라 넣지 않는다.
_LISTEN_AGAIN = re.compile(
    rf"{_AGAIN}\s?(?:한\s?번\s?|안\s?|못\s?|꼭\s?|굳이\s?)?(?:(?:그|이|같은)\s)?(?:(?:과목|수업|강의)[가-힣]?\s)?(?:듣|들(?!어[가간갈갔왔])|수강|이수|배[우울]|공부\s?할\s?수)"
    r"|(?:과목|수업|강의)[가-힣]?\s?(?:다시|또)\s?신청"
)
# 재수강 조건만으로는 답이 되지 않는 사정. 전과, 재입학, 졸업한 뒤, 대학원, 없어진 과목은 다른 조가 정하고, 다른 학교에서 받은 성적에 이 조건을 쓴다는
# 말은 없다. 「전과목」, 「대학원 가려고」, 「교환학생 가기 전에」는 사정이 아니다.
_OUTSIDE = re.compile(
    r"제적|퇴학|자퇴|재입학|전과(?!목)|졸업(?:생|했|한(?![가-힣])|\s?유예|\s?(?:후|뒤|하고(?!\s?싶)))|수료|(?<![가-힣])(?:학?과|전공)[를을]?\s(?:바꾸|바꿔|바꿨|바꿀|옮)|(?:예전|이전)\s?학?과(?![가-힣])|(?:교육|교과)\s?과정|커리|개편|폐강|폐지|(?<!도)대체(?!로)|개설|안\s?열[리린려]"
    r"|(?:과목|수업|강의|전공|교양|필수|전필|교필)(?:(?!성적|기록|점수|학점|등급)[가-힣\s]){0,8}(?:없어|사라)(?:[졌진질]|지[면는]|져서)|(?:없어진|사라진)\s(?![거건것게])"
    rf"|청강|학점\s?은행|시간제|조교(?!님)|반수|수능|재\s?시험|철회|드[랍롭]|정정|포기|그만\s?[두뒀둘둔둬]|징계|부정\s?행위|표절|p/?np|패논패|패스|p[랑와나]\s?{_MARK}"
    r"|대학원(?:생|에서|\s?(?:수업|과목|강의|성적|학점|다니|가서))|석사|박사|전적\s?대(?!학?교?\s?말고)|교환\s?학생(?:으로)?\s?(?:가서|갔|때|다녀)|파견|(?:이전|예전|다니던|(?<![가-힣])전)\s?(?:학교|대학교?)에서"
    r"|(?:다른|타)\s?(?:학교|대학)(?!교?(?:[은는도]|이?랑|하고)\s)|(?:근처|동네|고향|집\s?앞|서울)[가-힣]?\s(?:[가-힣]{1,3}\s)?(?:학교|대학)|(?<!우리\s)대학교?\s?계절|타대|학점\s?교류|인정\s?(?:받은|된)\s?(?:과목|학점)|원격|이러닝|사이버|무크|mooc|[커컨]닝|시험\s?(?:때|중에?|보다가?|볼\s?때)\s[^.?!\n]{0,10}(?:(?<!감기\s)(?<!독감\s)(?<!장염\s)(?<!몸살\s)(?<!코로나\s)걸[려렸리]|들[켜켰키])|(?:이름|과목명|명칭|번호|과목이)[가-힣\s]{0,5}(?:바뀌|바뀐|바꼈|변경|달라|다[르른])|(?:과목|수업)[가-힣]{0,2}\s?합쳐"
)
# 성적증명서에 재수강했다는 표시가 남는지 묻는 말. 규정에 없는 일인데, 예전 성적을 취소한다는 조를 보내니 「표시되지 않습니다」라고 지어냈다.
_SHOWN_AS_RETAKEN = re.compile(
    rf"(?:성적표|증명서)[^.?!\n]{{0,12}}{_RETAKE}(?:이라고|했다[고는]|했단|한\s?(?:거|것|게|걸|사실|기록)|\s?여부)"
    rf"|{_RETAKE}(?:이라고|이란|했다[고는]|했단|한)?\s?(?:거|것|게|걸|사실|과목이라고)?\s?(?:표시|표기|티(?=\s?[나안날남])|흔적|이력)"
)
# 전공이나 학교가 아니라 다른 일을 그만두었다는 말
_QUIT_A_JOB = re.compile(r"(?:알바|아르바이트|(?<![가-힣])일|회사|직장|동아리|과외|인턴|근로)[가-힣\s]{0,5}그만")
# 다른 교수의 수업을 묻는 말. 「교수님이 바뀌어서 다시 배우고 싶은데」는 까닭일 뿐이다.
_OTHER_TEACHER = r"교수[가-힣]{0,2}\s?(?:바뀌(?:어도|면)|달라|다르|말고)"
# 신청할 수 있는 학점을 묻는 말. 「몇 학점까지 받아?」의 학점은 성적이다.
_HOW_MANY_CREDITS = r"몇\s?학점(?!\s?(?:까지\s?)?(?:받|맞|나|줘|주))"
# 다른 일을 가리키는 말. 모르는 말은 `_all_known`에서 걸리므로, 아는 말로 이루어진 것(「D+ 재수강 신청은 언제 해?」)과 과목 이름처럼 등급이나 「과목」
# 앞에 올 만한 것(「재수강 신청 기간 F 과목」)만 적는다.
_ANOTHER_MATTER = re.compile(
    r"휴학|복학|언제(?![^.?!\n]{0,20}(?:지워|없어|사라|취소))|허락(?![해하])|승인(?!이?\s?[나났])|신청서|신청(?:했는데)?\s?취소|취소\s?(?:[할하]|가능)|몇\s?(?:번|개|과목)|번까지"
    r"|\d\s?학점(?!\s?(?:짜리|과목))|학점[을이]?\s?(?:초과|넘)|초과\s?(?:신청|학점|수강)|(?:신청|이수|졸업)\s?학점|최대\s?학점에|(?:최고|높은)\s?학년"
    r"|어디[에로]?\s?(?:문의|물어)|교수[가-힣]{0,2}\s?(?:말씀|확인)|(?:같은|그)\s?교수|같은\s?(?:과목|수업|강의)[가-힣]{0,2}\s?(?:들어야|이?어야|여야)|(?:다른|딴|다음|새)\s?(?:과목|수업|강의|[전교][필선])|얼마\s?내|중[간도]에\s?(?:빼|빠)"
    r"|기간|기한|마감|장학|환불|인원|결석|비율|평가|복수\s?전공|부전공|복전|조기"
)
# 재수강이라고 적지 않은 질문에 이런 말이 있으면 다시 듣는 것이 그 과목이 아닐 수 있다(「A+ 받은 과목 교수님 수업 또 듣고 싶은데 돼?」).
_NOT_THAT_COURSE = re.compile(r"거기|교수|취소|그걸로")
# 필수이던 과목이 이제는 아니라거나 없다는 말(「지금은 그 과목이 필수가 아니래」, 「이제 없대」). 꼭 재수강해야 하는지는 다른 조가 정한다.
_NO_LONGER_REQUIRED = re.compile(
    r"(?:이제|지금은|현재는|더\s?이상|더는|부터)[^.?!\n]{0,30}(?:선택|[전교]선|아니|아닌|아님|안\s?[들배]|듣지\s?않|없)|바뀌|바뀐|제외|빠[져지질]"
    r"|(?:필수|[전교]필|선택|[전교]선)[가-힣]{0,4}\s?(?:된|됐|되었)"
)
# 앞에 적은 일이 재수강으로 인정되는지 묻는 말(「다른 과에서 여는 수업을 들어도 재수강으로 쳐줘?」). 그 앞에 모르는 말이 있으면 무엇을 물었는지 모른다.
_COUNTS_AS_A_RETAKE = re.compile(rf"{_RETAKE}(?:으로|이라고)\s?(?:인정|쳐|간주|취급|처리|들어가)")
# 재수강 앞에 사정처럼 적어도 그것이 묻는 일인 말(「휴학 중인데 D+ 재수강 돼?」, 「학점이 꽉 찼는데 D+ 재수강 돼?」). 답을 바꾸지 않는 사정(「장학금 때문에」,
# 「복학했는데」)은 적지 않는다.
_ANOTHER_MATTER_ANYWHERE = re.compile(
    # 언제, 어떻게, 몇 번. 「지금 재수강 신청하려는데 C+도 돼?」와 「다음 학기에 꼭 재수강하고 싶은데 D+ 돼?」는 그 등급이 되는지를 물은 것이다.
    rf"(?:지금|오늘|내일|아직|이제)도?\s?(?:{_MARK}\s?)?(?:{_RETAKE}\s?)?신청(?!\s?하려[고는])|신청[가-힣]{{0,2}}\s?(?:아직|지금|이제|오늘|어떻게|어케|어디|(?:하는\s)?방법)|(?:어디서|어떻게|어케)\s?신청|신청[가-힣]?\s?따로|따로\s?(?:재수강\s?)?신청|개강"
    rf"|(?:이번|다음|올해|내년|바로)[가-힣]?\s?(?:학기[가-힣]?\s?)?(?:꼭|반드시|무조건)(?![^.?!\n]{{0,12}}싶)|(?:꼭|반드시|무조건)\s?(?:이번|다음|올해|내년|바로|같은)"
    rf"|(?:두|세|네|여러|\d)\s?번[가-힣]{{0,2}}\s?{_RETAKE}|{_RETAKE}[을은는]?\s?(?:두|세|네|여러|\d)\s?번"
    # 신청할 수 있는 학점, 돈, 자리, 시간, 수업에 나가는 일, 성적을 고치는 일. 「수업 안 듣고 놀다가 D+ 받았는데」는 그 성적을 받은 까닭이다.
    rf"|(?<!졸업)(?<!졸업\s)학점[이을]?\s?(?:꽉|다\s?[찼차채])|\d\s?학점을?\s?(?:신청|넣|듣|들)|등록금(?!\s?때문)|수강료|정원|겹(?:치(?!는\s바람)|쳐(?!서))|안\s?(?:듣고|나?가[고도])(?![^.?!\n]*{_MARK}\s?(?:{_RECEIVED}))"
    r"|(?:과목|수업|강의)[가-힣]?\s?안\s?(?:뜨|떠|보이는데|보여요)|이의\s?신청(?!\s?했)|(?:내려|깎아)\s?(?:달라|주(?!셔서|셨)|줄)"
    rf"|휴학\s?(?:중|생|기간|상태)(?![^?]*복학)|{_RETAKE}\s?(?:안\s?하고|없이|말고)[^.?!\n]{{0,15}}(?:올[리릴]|지[우울]|방법)"
    rf"|(?:최대|상한)\s?\d+\s?학점|{_HOW_MANY_CREDITS}|(?:언제|몇\s?(?:번|개|과목))[가-힣]{{0,2}}\s?재수|(?:신청|기간|기한)[가-힣]{{0,2}}\s?(?:[가-힣]{{1,3}}\s)?(?:놓[쳤친쳐]|늦|깜[빡박]|까먹|지[났나]|끝|못\s?[했한])"
    rf"|(?:다른|딴|비슷한|유사한?)\s?(?:교?과목|수업|강의|거|걸|교양|전공|[전교][필선]|학?과\s\S{{1,3}})으?로|타과\s\S{{1,3}}으?로|다른\s?(?:교수|선생)[가-힣]?\s?(?:[걸거것]|수업|강의)|{_OTHER_TEACHER}|(?:지원|선발|참가|응시)\s?(?:자격|조건|기준|요건)"
)
# 계절학기를 가리키는 말. 휴학 중에 계절학기로 재수강하는 것은 다른 일이 아니다. 휴학생도 계절학기를 듣는다.
_SEASON = re.compile(r"계절|(?:여름|겨울|하계|동계)\s?학기")
_ON_LEAVE = re.compile(r"휴학\s?(?:중|생|기간|상태)")
# 재수강할 수 있는지 바로 물은 말(「재수강 돼?」, 「재수강 신청 가능?」). 이 말이 있으면 받을 성적이나 예전 성적을 함께 적었어도 견준 줄을 모두 적는다.
_ASKS_IF_IT_CAN = re.compile(
    rf"(?:{_RETAKE}|{_AGAIN}\s?(?:수강|이수)|세탁)[은는이가도을를]?\s?(?:신청[은는이가도을를]?\s?)?(?:할\s?수|하고\s?싶|해도\s?[되돼될됨됩]|[안못]\s?[하해할되돼될됨됩]|가능|불가|대상|[되돼될됨됩]|(?:허[락용]해|받아|시켜)\s?[주줘줄줍]|\u1100)"
    rf"|{_AGAIN}\s?(?:들을\s?수|들어도\s?[되돼될됨됩]|듣는\s?[거것게][가-힣]?\s?(?:가능|[되돼될됨됩]))|자격|둘\s?중에?\s(?:뭐가|어느\s\S+)\s[되돼]"
    r"|\b(?:eligible|allowed\sto|can\si\s(?:re-?take|repeat|redo))\b|(?:能|可以)再?重修|(?:दोबारा|फिर\sसे)\s(?:\S+\s){0,2}सकत"
)
# 이런 말이 있어야 다시 들을 수 있는지, 그러면 어떻게 되는지를 물은 것이다. 「수업을 다시 듣고 싶어서요」는 사정이다.
_ASKED_OF_IT = re.compile(r"\?|수[가는도]?\s?[있잇없]|방법|맞[지죠나]|[되돼될됨됩]|가능|괜찮|까지|모르겠|사실|\u1100|싶(?:어|다|음|은데|습니다)요?\W*$")
# 묻는 문장의 끝. 물음표 없이 적기도 한다(「재수강 되나요」, 「얼마예요」).
_ASKING = re.compile(r"(?:[까냐니죠나]|[나까][요여]|[인은는한]가요?|[는은을]지요?|[되돼됨]|주세요|줘요?|부탁[가-힣]*|궁금[가-힣]*)\s*$|얼마|언제|어디|무[엇슨]|뭐|뭘|몇|누[구가]|어떻게|어떡|어케|왜|어느|어떤")
# 물음이 끝났는데 물음표를 적지 않고 이어 적은 자리(「재수강 되나요 장학금 때문에요」)
_QUESTION_ENDS = re.compile(r"(?<=[나까가][요여])\s|(?<=[습합됩입]니까)\s|(?<=[될할을일줄]까)\s|(?<=[죠냐])\s|(?<=[되있없]나)\s")
_STOPS = r".?!…~\n\u110f\u1112\u116e\u1172"  # 문장이 끝나는 글자. 「ㅋ」, 「ㅎ」, 「ㅜ」, 「ㅠ」도 문장을 끝낸다.
# 앞의 말이 끝나고 새 말이 시작되는 자리. 「학점이 모자라서 D+ 과목 다시 들을 수 있어?」의 「모자라서」 앞은 사정이다.
_CLAUSE_STARTS = re.compile(rf"[{_STOPS},]\s*|(?:데|고|서|면|니까|거든요?|지만|요|다|함|음|임)\s")


def _marked(text: str, grades: Sequence[tuple[str, int, int]]) -> str:
    """등급이 있던 자리마다 표시 하나를 남긴 글."""

    pieces, position = [], 0
    for _, start, end in grades:
        pieces += text[position:start], _MARK
        position = end
    return "".join((*pieces, text[position:]))


def _of_courses(text: str, grades: Sequence[tuple[str, int, int]]) -> bool:
    """적힌 글자가 모두 과목의 성적인지. 하나라도 아니거나 애매하면 거짓이다."""

    for _, start, end in grades:
        if _NOT_A_COURSE.search(text[max(0, start - 30):start]) or _NOT_RECEIVED.match(text, end):
            return False
    marked = _marked(text, grades)
    if len(grades) == 1 and _OF_A_FRIEND.search(marked):
        return False
    for found in _CHUNK.finditer(marked):
        if _MARK not in found.group():
            continue
        # 등급 앞에 붙여 쓴 말은 과목 이름이다(「통계학A0받음」).
        chunk = found.group()[found.group().index(_MARK):]
        if not _is_known(chunk):
            return False
        # 「A+ 에셋」, 「F 비자」처럼 바로 뒤에 모르는 말이 오면 성적이 아닐 수 있다. 「물리 B0 화학 C0」의 화학은 과목 이름이고, 「B0인데 임용 때문에」의 B0는
        # 「인데」가 붙어 있어 뒤를 보지 않아도 성적이다.
        after = _NEXT_WORD.match(marked, found.end())
        if after and not _PREDICATE.fullmatch(chunk) and not _is_known(after["word"]) and not after["grade"]:
            return False
    return True


# 「시험 잘 보면 어디까지 나와?」의 시험은 성적을 잘 받는다는 말이다. 다른 시험은 다른 일이라 아는 말에 넣지 않는다.
_EXAM_WELL_DONE = re.compile(r"시험을?\s?(?=잘|만점)")


_GRADED = re.compile(rf"{_MARK}\s?(?:{_GOT}|였던)\s$")  # 과목 이름이 올 자리(「C+ 받은 재료공학개론 다시 들으면」)
_CLAUSE_END = re.compile(r"(?:데|고|(?<!에)서|면|니|며|만|요|다)$")  # 과목 이름은 이렇게 끝나지 않는다(「커리큘럼에서 빠졌는데 F」)


def _all_known(text: str, *, courses: bool = True) -> bool:
    """등급을 표시로 바꾼 글(`_marked`)에 모르는 말이 없는지. 과목 이름은 몰라도 된다. 등급이나 「과목」 바로 앞, 「D+ 받은」 바로 뒤에 온다.
    등급에 붙여 쓴 말은 `_of_courses`가 이미 보았다.

    `courses`가 거짓이면 「과목」 앞의 모르는 말도 받지 않는다. 「A0 받은 수업 녹화 강의 다시 들을 수 있어?」의 강의는 그 과목이 아니다.
    """

    text = _EXAM_WELL_DONE.sub("", text)
    name_ends = re.compile(rf"\s?\(|\s(?:{_MARK}|과목|수업|강의)" if courses else rf"\s?\(|\s{_MARK}")
    for found in _CHUNK.finditer(text):
        chunk = found.group()
        if _MARK in chunk or _is_known(chunk):
            continue
        name = name_ends.match(text, found.end()) or _GRADED.search(text, max(0, found.start() - 8), found.start())
        if not name or _CLAUSE_END.search(chunk):
            return False
    return True


def _sentences(text: str) -> list[tuple[int, int, bool]]:
    """문장마다 그 자리와, 묻는 문장인지."""

    sentences = []
    for found in re.finditer(rf"([^{_STOPS}]+)([{_STOPS} ]*)", text):
        start = found.start()
        for end in (*(split.start() for split in _QUESTION_ENDS.finditer(text, start, found.end(1))), found.end(1)):
            asked = "?" in found[2] and end == found.end(1) or _ASKING.search(text[start:end]) is not None
            sentences.append((start, end, asked))
            start = end
    return sentences


def _asks_only_about(marked: str, start: int, *, said: bool) -> bool:
    """묻는 문장에 모르는 말도 다른 일을 가리키는 말도 없는지. 재수강을 말한 문장은 그 자리(`start`)부터 본다.

    재수강을 말하기 앞과 묻지 않는 문장은 사정이라, 모르는 말이 있어도 된다(「인턴하느라 D+ 받았는데 재수강 돼? 장학금을 놓쳤거든요」).
    """

    for begin, end, asked in _sentences(marked):
        if begin <= start < end:
            begin = start
        elif not asked:
            continue
        if _ANOTHER_MATTER.search(marked, begin, end) or not _all_known(marked[begin:end], courses=said):
            return False
    return True


# --- 무엇을 물었는지 ----------------------------------------------------------------------------------------------

# 받을 수 있는 가장 높은 성적. 「최대 몇 학점까지 신청」의 학점과 「최고 학년」은 성적이 아니다(`_ANOTHER_MATTER`).
_ASKS_THE_HIGHEST = re.compile(
    r"(?P<limit>최고|최대|상한|만점|가장\s?높|(?:성적|점수)에?\s?제한|(?:어디|얼마|몇\s?점)까지|(?:어느|어떤|무슨|몇)\s?(?:정도|등급|성적|학점)?까지\s?(?:받(?!아\s?[주줘줄])|나[오올와]))|(?:어느|어떤|무슨|몇)\s?(?:정도|등급|성적|학점)?까지|아무리|열심히|highest|how\shigh|maximum|\bmax\b|\bbest\b|\bcap(?:ped)?\b|最高|最多|上限|封顶|顶多|अधिकतम|सबसे|ज\u093c?्यादा\sसे|मैक्स"
)
_ASKS_THE_OLD = re.compile(
    r"(?:예전|옛날?|이전|종전|기존|원래|처음|전에\s?받은|두)\s?(?:성적|학점|점수|기록|[a-f](?![a-z]))|지[워우]|없어[지져짐]|사라[지져짐]|덮|복구|살[려아]|돌아[가갈간]|둘\s?중|[높낮]은\s?(?:쪽|걸|거)"
    r"|(?:기록|성적표?|[a-f])\S{0,3}\s(?:\S{1,3}\s)?남[아나는습을음]|(?:어느|어떤)\s?성적이\s?(?:들|반영|인정)"
    r"|평점(?:\s?평균)?(?:에|[이은도]?\s?(?:올라|오르|바뀌|변해|다시|계산))|gpa(?!\s(?:is|was|of)\b|是)"
    r"|\b(?:old|previous|original|first|earlier)\s(?:grade|[a-f](?![a-z]))|평균을?\s?내|\b(?:disappear|erase|replace|remove|delete|overwrit)|\bwhich\s(?:grade|one)\s(?:count|stay|is\skept|will)|\b(?:puran\w{0,2}|pichhl\w{0,2}|pehl[ai]|(?:puran|pichhl|pehl)\w{0,2}\swal[aei])\s(?:grade|mark|[a-f](?![a-z]))|原来(?!是|得|拿|考)|之前的?成绩|旧成绩|取消|替换|覆盖|删|(?:पुरान\S{0,2}|पिछल\S{0,2}|पहल[ाी]|(?:पुरान|पिछल|पहल)\S{0,2}\sवाल\S{1,2})\s(?:ग्रेड|अंक|नंबर|मार्क|रिकॉर्ड|[a-f](?![a-z]))|हट"
)
# 재수강한 뒤의 일은 온갖 말로 묻는다(「재수강하면 성적표에 두 번 다 나와?」). 위의 말이 없어도 이런 말이 있으면 뒤의 일을 물은 것이다.
# 「재수강하면 안 돼?」는 할 수 있는지를 물은 것이다.
_AFTER_RETAKING = re.compile(
    rf"{_RETAKE}(?:을\s)?\s?(?:(?:하|마치|끝나)면(?!\s?(?:안\s?)?[되돼될됨됩])|해서|했|한\s|에서|하다|결과|(?:전|후|뒤|시)(?:에[는도]?|엔)?(?![가-힣]))"
    rf"|{_AGAIN}\s?(?:들으면(?!\s?(?:안\s?)?[되돼될됨됩])|들어서|들었)"
)
# 꼭 재수강해야 하는지 물은 질문. 재수강한다는 말 바로 뒤에 하지 않는다거나 하는 수밖에 없다는 말이 오는지로 가린다. 「재수강 필수 조건」은 아니다.
_ASKS_IF_IT_MUST = re.compile(
    rf"(?:{_RETAKE}|{_AGAIN}\s?(?:(?:꼭|굳이)\s?)?(?:들|듣|수강|이수))[가-힣]{{0,2}}\s?(?:[거것게][가-힣]?\s?)?(?:(?:꼭|반드시|무조건|굳이|절대|아예|그냥|걍|진짜|정말|계속|끝까지)\s?)?"
    r"(?:안\s?[하해했할한]|않|하지\s?않|(?:할지\s?)?말[고든까지]|생략|스킵|못\s?피|피[하할해]|해도\s?그만|원하는|자유|내\s?맘|해야|[어아]야|원칙|필수(?!\s?조건)|의무|필요(?!\s?[조요]건)|강제|확정|빼박|국룰|[하으]라[고는던]|선택(?!\s?(?:과목|교과)))"
    rf"|(?:꼭|반드시|무조건|의무적으로|강제로|의무|강제)\s?(?:{_RETAKE}|다시\s?듣)|(?:꼭|반드시|무조건|굳이)\s(?:해야|안\s?해도|할\s?필요)|다시\s?안\s?들"
    r"|\b(?:have\sto|need\sto|got\sto|gotta|supposed\sto|(?:must|should)\s(?:i|we|you)|don'?t|not|without|skip|never|avoid|out\sof|forced\sto|stuck\swith|make\s(?:you|me|us))\s(?:(?:really|actually|still|just|even|ever|always|necessarily|bother|want\sto|go\sback\sand)\s){0,2}(?:re-?tak|re-?do|repeat|tak\w+)"
    # 「sit through it again」처럼 재수강이라고 적지 않은 말은 다시 한다는 말이 뒤에 있어야 한다.
    r"|\b(?:have|need|got|supposed|forced)\sto\s(?:sit|go\sthrough|attend|do|study|enrol\w*|sign\sup|start)\b[^.?!\n]{0,60}\b(?:again|over|once\smore|second\stime)\b"
    r"|\b(?:required|mandatory|compulsory|oblig\w+|necessary|optional|a\smust)\b(?!\s(?:(?!to\b)\w+\s){0,2}(?:course|class|subject|major))"
    # 다시 듣지 않겠다거나 누가 시킨다는 말(「okay if I never sign up for it again」, 「could they make me do it again」)
    r"|\b(?:never|without|not|(?:do|does|did|wo|would|should|is|are)n'?t|make\s(?:you|me|us)|made\sto)\s(?:\w+\s){0,6}(?:again|over|once\smore|another|second\stime|sign\sup|enrol\w*)\b"
    r"|\b(?:d[ou]bara|phir\sse|wapas|re-?take|repeat)\s(?:\w+\s){0,4}(?:na|nahin?|mat|bina)\b|\bbina\s(?:\w+\s){0,3}(?:d[ou]bara|phir\sse|wapas|re-?take|repeat)\b"
    r"|\bway\saround\b|\b(?:leave|live\swith)\sit\b|\bignore\b|\bmove\son\b|\bmy\s(?:choice|decision)\b|\bup\sto\sme\b"
    r"|必须|强制|非让|义务|必要|用得着|用不着|一定[要得]|非[^。！？!?]{0,4}不可|不管|(?:不|别(?!的)|需要)[^。！？!?，,能可给让许准]{0,3}(?:重[修新学]|再[修上听选学])|(?<!想)(?<!觉)[要得]重修[^。！？!?]{0,4}吗"
    r"|ज\u093c?रूरी|अनिवार्य\s(?:है|नहीं|रूप)|बाध्य|मजबूर|पड\u093c?(?:ेग|त)|मर्जी|ऐसे\sही\s|(?:द[ोु]बारा|फिर\sसे|री-?टेक|रिपीट)\s(?:न|ना|नहीं)\s(?!\S+\sसक)|(?:द[ोु]बारा|फिर\sसे|री-?टेक|रिपीट)\s(?:\S+\s){1,5}(?:न|ना)\s"
    r"|(?:द[ोु]बारा|फिर\sसे|री-?टेक|रिपीट)\s(?:\S+\s){0,2}(?:ही\s)?(?:होग|चाहिए)|बिना\s(?:\S+\s){0,2}(?:द[ोु]बारा|फिर\sसे|री-?टेक)|(?:द[ोु]बारा|फिर\sसे|री-?टेक)\s(?:\S+\s)?बिना"
)
# 그냥 두겠다는 말(「걍 버려도 되냐」). 「재수강하면 예전 성적은 그대로 두나요?」는 재수강한 뒤의 일이고, 「그냥 두 번 다 남아?」의 두는 수다.
_LEAVES_IT = re.compile(r"(?:그냥|걍|그대로|이대로|이\s?상태로)\s?(?:두(?!\s?번)|둬|둘(?!\s?다)|둔|놔|냅|내버|버[려리]|묻|넘)")
_REQUIRED = r"(?:(?:전공|교양|지정|msc)\s?필수|필수\s?(?:과목|교과|전공|교양)|전필|교필)"
# F를 받은 그 과목이 필수라고 바로 곁에 적은 말. 「전공필수는 다 들었고 전공선택에서 F」는 아니다.
_REQUIRED_F = re.compile(rf"{_REQUIRED}\S{{0,3}}(?:\s(?!외|이외)\S{{1,10}}(?<![고데서면])){{0,2}}\s?{_MARK}|{_MARK}\s?{_GOT}?\s?(?:\S{{1,10}}\s)?(?:[이그](?:거|건|게)\s)?{_REQUIRED}")
_NOT_REQUIRED = re.compile(rf"선택|[전교일]선|{_REQUIRED}(?:\s?수업)?\S{{0,3}}\s?(?:아니|아닌|아님|아닙|말고)|{_REQUIRED}(?:만|\S?인지)|(?<!필수)(?<!필수\s)교양\S?\s{_MARK}")

_ARROW = r"\s?(?:→|->)"
# 바로 앞이나 뒤에 이런 말이 있으면 재수강해서 받을 성적이다(「재수강하면 B+」, 「can I get a B+」, 「B+로 올리려고」).
# 「재수강하려면 B0도 돼?」의 B0는 종전 성적이다. 헷갈리면 견준 줄을 적지 않을 뿐이고, 조문에 늘어놓은 등급은 그대로 간다.
_BEFORE_HOPED = re.compile(
    rf"(?:{_RETAKE}|{_AGAIN}\s?(?:들|수강))(?:을?\s?(?:하|하게\s?되)?으?면은?|\s?[시후]에?|할?\s?때|\s?[해어](?:[서도가]|\s?봤자)|에서|\s?했(?:는데|더니)|\s?하고(?!\s?싶)|\s?[하했었]다가?|\s?망(?:해서?|하면|쳐서?|치면)|으로|(?:한\s|\s?과목\s)?\s?(?:성적|학점|점수)|생[가-힣]{{0,2}}|{_ARROW})\s?(?:[가-힣]{{1,4}}\s){{0,2}}$"
    rf"|{_RETAKE}도\s?$|(?:잘|열심히|아무리)\s?[가-힣]{{1,4}}(?:면|(?<!데)도)\s?$"
    r"|\b(?:(?:(?:can|could|will)\s(?:\w+\s){0,3}|to\s)get\s(?:up\sto\s)?|want\s|hoping\sfor\s|(?:capped\sat|limited\sto)\s)(?:an?\s)?$"
    r"|(?:能|可以|想|最[高多])\s?[得拿考是刷给]?到?\s?个?$|只有\s?$"
)
_AFTER_HOPED = re.compile(
    r"(?:까지)?(?:밖에)?[가-힣]?\s?(?:노[리려]|목표|받고\s?싶|받으려|[받맞]을(?!\s?[거것])|줄\s?수|못\s?받(?![았은])|못\s?(?:주|준|줘|나[오온와])|안\s?(?:나(?!왔|온(?![다대]))|주(?!셔|셨)|준|줘)|나올(?!\s?[거것])|나와[요?]|나오나|줘[요?]|어려|힘들)"
    r"|(?:\s?이상)?으?로[도는]?\s?(?:[안못]\s)?(?:올(?!랐|라갔|렸)|바(?!뀌었|꼈)[가-힣]|만들|역전|제한|깎[이인여임])|에서\s?(?:잘[리린려]|막[히힌혀]|끊[기긴겨])|[이가]\s?(?:최선|한계|끝|천장|제한)(?!였|이었)|\s제한|\s?이상은?\s?(?:못\s?)?(?:받(?!으면|았|은)|나(?![왔온]))|(?:까지|\s?이[상하])만?\s?(?:안\s?)?(?:준|나온)[다대]|\s(?:possible\b|the\s(?:highest|max|best|most|cap|limit))|\s?(?:तक\s)?(?:(?:मिल|पा)\s?सक|चाहिए|के\sलिए)"
)
# 과목에 붙은 등급은 앞에 무슨 말이 있든 종전 성적이다(「재수강하면 D+ 받은 과목은 없어져?」).
_OF_A_COURSE = re.compile(rf"[가-힣]?\s?(?:{_GOT}(?!다|\s?(?:사람|적))|였던)|(?:인\s?|\s)?(?:과목|수업|강의)")
# 가장 높은 성적을 물은 질문에서는 이런 말이 붙은 등급만 종전 성적이다. 「재수강 상한이 A0인지 B+인지」의 둘은 받을 성적이다.
_RECEIVED_ALREADY = re.compile(r"(?:으?로|[가-힣])?\s?(?:→\s?)?(?:(?P<received>[받맞](?:았|고(?!\s?싶))|나왔|떴|인데|이?고\s|였|네요|주셨|줬|됐(?!으)|올[랐렸]|올라갔|바뀌었|바꼈|(?<=[은는도]\s)재수)|재수|다시)")
_AND = r"\s?(?:[,/·]|이?랑|하고|[와과나도]|이나|또는)\s?"
# 다른 등급 둘을 나란히 적은 질문의 등급은 둘 다 받은 성적이다(「D+는 되고 B0는 안 되는 거야?」, 「B+랑 C0 중에 뭐가 돼?」).
_SIDE_BY_SIDE = re.compile(
    rf"{_MARK}{_AND}(?:[가-힣]{{1,8}}\s?)?{_MARK}|{_MARK}\s(?:(?:전공|교양|[전교][필선]|\d학기)\s)?{_MARK}|{_MARK}\s?(?:이하|미만|밑|아래)|둘\s?(?:다(?!\s?(?:남|나[오와옴]|들어|표|찍|보))|중)|각각|(?:어느|어떤)\s?(?:[거것게걸]|과목|쪽)|커트라인|컷|조건|기준"
    # 「C0는 재수강 되는데 B0는 왜 안 돼?」, 「C+까지야 B0까지야?」, 「B0 하나 C0 두 개」, 「하나는 B0 하나는 C0」
    rf"|{_MARK}[은는]\s?(?:재수강\s?)?(?:안\s?)?[되돼된][^.?!\n]{{0,12}}{_MARK}[은는]|{_MARK}(?P<limit>까지|부터)[^.?!\n]*{_MARK}(?P=limit)|{_MARK}\s?(?:하나|\S{{1,2}}\s?개)[^.?!\n]*{_MARK}\s?(?:하나|\S{{1,2}}\s?개)|하나는[^.?!\n]*{_MARK}[^.?!\n]*하나는"
    rf"|{_MARK}\s(?:and|or)\s(?:an?\s)?{_MARK}|\bwhich\b|\bboth\b|{_MARK}\s?[和或、]\s?{_MARK}|哪|कौन|{_MARK}\s(?:और|या)\s(?:\S+\s){{0,2}}{_MARK}"
)
_BETWEEN = re.compile(rf"{_MARK}\s([가-힣]{{2,8}})\s{_MARK}")  # 「B0 물리 C0」의 과목 이름을 찾는다
# 재수강한다는 말 바로 뒤에 적은 낮은 쪽은, 그것이 바뀐다거나 이미 받았다고 적었을 때만 종전 성적이다. 「재수강하면 D+가 A0 될 수 있어?」의 D+는
# 종전 성적이고, 「재수강하면 A0는 되고 A+는 안 돼?」의 A0와 「재수강해서 F 나오면 원래 C0로 돌아가?」의 F는 받을 성적이다.
_THAT_CHANGES = re.compile(rf"가\s(?![되돼될나])|를\s(?![받맞])|에서|{_ARROW}")
_FROM = re.compile(rf"에서|{_ARROW}")  # 「C+에서 A0로」의 C+
_RESULT = re.compile(r"(?:[해어]서|에서|더니|는데)\s")  # 재수강해서 나온 성적(「C0였는데 재수강에서 D+가 나왔다고 칩시다」)
_CLAIMED = re.compile(r"까지\s?(?:재수강\s?)?(?:된다|된대|되는\s?(?:거|줄)|가능하다)")  # 누가 그렇게 말하더라는 조건(「B0까지 된다는 사람도 있던데」)
_JOINED = re.compile(rf"{_AND}|\s?[은는]\s?(?:안\s?)?[되돼된][가-힣]{{0,3}}\s?")  # 나란히 적은 등급은 모두 종전 성적이거나 모두 받을 성적이다.
_RECEIVED_BEFORE = re.compile(r"(?:원래|처음|[예이종]전|전에|기존|지금|현재)[가-힣]{0,2}\s?(?:있던\s)?(?:성적[이은]?\s)?$")
# 이미 한 번 재수강했다는 말과, 그 뒤에 다시 하겠다는 말. 이때 종전 성적은 재수강해서 받은 것이다.
_RETAKEN_ONCE = re.compile(rf"{_RETAKE}(?:을\s)?\s?(?:해서|해\s|했|한\s|하고\s|으로|에서|결과|성적|→|{_MARK})[^?!\n]{{0,60}}?(?:(?:또|다시|한\s?번만?\s?더|세\s?번째|재차|추가)[가-힣]{{0,2}}\s?(?:{_RETAKE}|[들듣하해할되돼]|수강|신청|도전|가능)|(?:받았|나왔|됐|떴|인데)[^?!\n]{{0,30}}?올[리릴려])|{_RETAKE}(?:을\s)?\s?했[^?!\n]{{0,60}}?{_RETAKE}[가-힣]?\s?(?:[할되돼]|가능)")
_THE_FIRST = re.compile(r"(?:원래|처음|전)[가-힣]{0,2}\s?$")
# 이번에 받고 싶은 성적(「재수강해서 A0 받았는데 A+ 받으려고 또 재수강할 수 있어?」의 A+)
_NEXT_HOPED = re.compile(r"[가-힣]{0,2}\s?(?:노[리려]|목표|[받맞](?:으려|고\s?싶|을\s?수)|(?:만들|올리|바꾸)(?:려|고\s?싶)|올릴)")


@dataclass(frozen=True)
class Reading:
    """등급과 재수강을 적은 질문에서 읽은 것."""

    grades: tuple[tuple[str, bool], ...]  # (등급, 재수강해서 받을 성적인지)를 적힌 차례대로
    sure: bool  # 그 등급의 재수강을 물은 것이 확실한지. 아니면 다른 일을 묻는 질문이고 `grades`에는 이미 받았다고 적은 등급만 있다.
    can: bool = False  # 재수강할 수 있는지 바로 물었는지
    must: bool = False  # 꼭 재수강해야 하는지 물었는지
    required: bool = False  # F를 받은 그 과목이 필수라고 적었는지
    highest: bool = False  # 재수강해서 받을 수 있는 성적을 물었는지
    old: bool = False  # 종전 성적이 어떻게 되는지 물었는지
    season: bool = False  # 계절학기를 말했는지


def _with_hopes(text: str, grades: Sequence[tuple[str, int, int]]) -> tuple[tuple[str, bool], ...]:
    """등급마다 재수강해서 받을 성적인지 읽는다."""

    marked = _marked(text, grades)
    if once := _RETAKEN_ONCE.search(marked):
        # 「F 재수강했더니 B0 나왔는데 또 재수강 돼?」의 종전 성적은 B0다. 마지막에 적은 것이 처음 성적이거나(「원래 F」) 이번에 받고 싶은 성적이면
        # 그 앞의 것이다.
        said_again, latest = marked[:once.end()].count(_MARK), None
        for number, (_, start, end) in enumerate(grades):
            ahead = text[max(0, start - 40):start]
            if not (_THE_FIRST.search(ahead) or _NEXT_HOPED.match(text, end) or number >= said_again and _BEFORE_HOPED.search(ahead)):
                latest = number
        return tuple((grade, number != latest) for number, (grade, _, _) in enumerate(grades))
    asks_the_limit = any(match["limit"] for match in _ASKS_THE_HIGHEST.finditer(text))
    ranks = [GRADES.index(grade if grade in GRADES else grade + "0") for grade, _, _ in grades]
    highest, lowest = min(ranks), max(ranks)
    side_by_side = _SIDE_BY_SIDE.search(marked) or any(not _is_known(name) for name in _BETWEEN.findall(marked))
    old_and_new = highest != lowest and not asks_the_limit and not side_by_side
    hopes: list[bool] = []
    received: list[bool] = []  # 이미 받았다고 적었는지
    for (grade, start, end), rank in zip(grades, ranks):
        before = _RECEIVED_BEFORE.search(text[max(0, start - 20):start]) is not None
        ahead, already = not before and _BEFORE_HOPED.search(text[max(0, start - 40):start]), _RECEIVED_ALREADY.match(text, end)
        # 「A0까지 돼?」의 A0도 받을 성적이다. 「C+까지 돼?」는 종전 성적을 묻는 말이기도 해서 여기에 넣지 않는다.
        behind = _AFTER_HOPED.match(text, end) or grade[0] == "A" and text.startswith("까지", end)
        if old_and_new:
            hoped = behind or ahead and (_RESULT.search(ahead.group()) is not None or not (already or _THAT_CHANGES.match(text, end)))
        else:
            hoped = ahead or behind or asks_the_limit and not (already or before or _FROM.match(text, end))
        of_a_course = _OF_A_COURSE.match(text, end) is not None
        hopes.append(bool(hoped) and not of_a_course)
        received.append(of_a_course or already is not None and already["received"] is not None or before or _CLAIMED.match(text, end) is not None)
    if old_and_new and not any(hope for hope, rank in zip(hopes, ranks) if rank == lowest):
        # 다른 등급을 나란히 적지 않았으면 높은 쪽이 바라는 성적이다(「D+를 A0로 올리려고」). 이미 받았다고 적은 것은 아니다.
        if not any(already for already, rank in zip(received, ranks) if rank == highest):
            hopes = [hope or rank == highest for hope, rank in zip(hopes, ranks)]
    # 나란히 적은 등급끼리는 하나가 이미 받은 성적이면 모두 그렇고, 하나가 받을 성적이면 모두 그렇다.
    first = 0
    for number in range(1, len(grades) + 1):
        if number == len(grades) or not _JOINED.fullmatch(text, grades[number - 1][2], grades[number][1]):
            if number - first > 1:
                hopes[first:number] = [any(hopes[first:number]) and not any(received[first:number])] * (number - first)
            first = number
    return tuple((grade, hope) for (grade, _, _), hope in zip(grades, hopes))


def read(question: str, search_words: str = "") -> Reading | None:
    """등급을 대고 재수강을 물은 질문을 읽는다. 등급이나 재수강이 없거나, 적힌 글자가 과목의 성적인지 애매하면 None이다.

    외국어 질문은 모델이 만든 한국어 검색어(`search_words`)로도 본다. 검색어가 없는 외국어 질문은 읽지 않는다.
    """

    # 글자를 고르게 바꾸면(`plain`) 글이 길어지기도 한다. 「㈜」는 「(주)」가 된다. 그래서 바꾸기 전과 뒤의 길이를 모두 본다.
    if len(question) > _LONGEST_QUESTION or len(text := plain(question)) > _LONGEST_QUESTION or not (grades := written_grades(text)):
        return None
    return _read_korean(text, grades) if re.search("[가-힣]", text) else _read_foreign(text, grades, plain(search_words))


def _read_korean(text: str, grades: Sequence[tuple[str, int, int]]) -> Reading | None:
    marked = _marked(text, grades)
    said, again = list(_SAID.finditer(marked)), list(_LISTEN_AGAIN.finditer(marked))
    if not (said or again) or _OUTSIDE.search(_QUIT_A_JOB.sub("", marked)) or _SHOWN_AS_RETAKEN.search(marked) or not _of_courses(text, grades):
        return None
    season = _SEASON.search(marked) is not None
    if season:
        marked = _ON_LEAVE.sub("", marked)
        said, again = list(_SAID.finditer(marked)), list(_LISTEN_AGAIN.finditer(marked))
    can = (_ASKS_IF_IT_CAN.search(marked) or _RETAKEN_ONCE.search(marked)) is not None
    must = _ASKS_IF_IT_MUST.search(marked) is not None or _LEAVES_IT.search(marked) is not None and _AFTER_RETAKING.search(marked) is None
    # 재수강이라고 적지 않았으면 다시 듣는다는 말 앞부터 엄하게 본다.
    start = said[-1].end() if said else max((clause.end() for clause in _CLAUSE_STARTS.finditer(marked, 0, again[0].start())), default=0)
    first = min(marked.index(_MARK), start)
    sure = (
        _ANOTHER_MATTER_ANYWHERE.search(marked) is None
        and (bool(said) or _ASKED_OF_IT.search(marked, first) is not None and _NOT_THAT_COURSE.search(marked, first) is None)
        # 과목이 이제 필수가 아니라는 말 하나가 답을 뒤집는다. 그래서 꼭 해야 하는지 물었으면 글 전체에 모르는 말이 없어야 한다.
        and (not must or _NO_LONGER_REQUIRED.search(marked) is None and _all_known(marked))
        and (_COUNTS_AS_A_RETAKE.search(marked) is None or _all_known(marked))
        and _asks_only_about(marked, start, said=bool(said))
    )
    if not sure:
        received = tuple((grade, False) for grade, _, end in grades if _OF_A_COURSE.match(text, end) or _RECEIVED_ALREADY.match(text, end))
        return Reading(received, sure=False) if said else None
    return Reading(
        _with_hopes(text, grades), sure=True, can=can, must=must, season=season,
        required=must and [grade for grade, _, _ in grades] == ["F"] and _REQUIRED_F.search(marked) is not None and _NOT_REQUIRED.search(marked) is None,
        highest=_ASKS_THE_HIGHEST.search(text) is not None, old=_ASKS_THE_OLD.search(text) is not None,
    )


# 외국어 질문의 검색어에 나와도 되는 말. 이 밖의 말(「출석」, 「수강신청 학점」, 「전과」)이 있으면 다른 일을 물은 것이다.
_SEARCH_WORDS = frozenset("""
재수강 재이수 가능 가능한 여부 성적인정 자격 대상 조건 요건 기준 제한 허용 성적 학점 평점 평균 평점평균 등급 점수 반영 인정 상한 상한선 한도 최고 최저 처리 표기 표시 기록 기존 종전 이전 시 중 후 때 과목 교과목 신청 방법 규정
의무 면제 필수 전공필수 교양필수 필수과목 선택과목 전공 교양 전공선택 계절학기 계절수업 여름학기 겨울학기 하계 동계 휴학 휴학생 교환학생 취소 유지 계산 산출 산정 산입 포함 평가 성적평가 결과 재수강한 이수
""".split())
_A_GRADE_WORD = re.compile(r"[a-df][+0]?(?:학점|등급|성적)?")  # 등급은 검색어에 온갖 모양으로 적힌다(「D 학점 재수강」, 「F학점 재수강」).
# 외국어 질문에 이런 말이 있으면 글자가 과목의 성적이 아니거나(「F on the final」), 재수강 조건만으로 답이 되지 않는 사정이다. 장학금이나 등록금을
# 물은 질문은 검색어에서 걸리므로 적지 않는다. 신청 학점은 검색어의 「학점」이 성적을 뜻하기도 해서 적는다.
_FOREIGN_OUTSIDE = re.compile(
    r"\bappl(?:y|ying|ied|ications?)\sfor\s(?:(?:an?|the|my)\s)?(?:\w+\s)?(?:minor|major)\b|申请(?:双|辅修|转专业)|(?:माइनर|मेजर)\sके\sलिए\s(?:फिर\sसे\s|दोबारा\s)?(?:आवेदन|अप्लाई)"
    r"|\b(?:exams?|tests?|quiz\w*|mid[-\s]?terms?|finals?|placement|visas?|immigration|work\spermits?|levels?|section|average|homework|assignments?|projects?|essays?|posters?|exhibitions?|presentations?|mid[-\s]?semester|middle\sof\s(?:the|a|this)\s(?:semester|term)|credits?|plagiari\w+|cheat\w+"
    r"|audit\w*|drop\w*|withdr\w+|transfer\w*|dismiss\w*|expel\w*|graduated|after\s(?:i\s)?graduat\w+|alumn\w+|readmi\w+|switch\w*|chang\w+|quit\w*|giv\w+\sup(?!\s(?:another|my|a)\s(?:semester|year|summer|winter|vacation|job))|cancel\w*|abolish\w*|discontinu\w*|curriculum|no\slonger|any\s?more|(?:not|isn'?t|stopped)\soffer\w*"
    r"|(?:grad(?:uate)?|master'?s|ph\.?d\.?|doctoral)\s(?:student|course|class|school|program)\w*|(?:other|another|previous|former|old|home)\s(?:school|college|universit\w+))\b|\ba\s(?:zero|plus|minus)\b|\bgpa\s(?:is|was|of)\s(?:an?\s)?[b-d](?![a-z])"
    r"|平均(?!绩点)|绩点是\s?[a-d]|签证|打工许可|出入境|等级是|水平|考试|测[验试]|补考|期[中末]|作业|海报|展览|答辩|学期中途|中途(?:退|停|离|回)|学分|转专业|放弃|退学|开除|复学|研究生|硕士|博士|毕业了|取消(?!吗)|停开|停课|不开了|废[除止]|撤销|没有了|改成|变成|现在是|在(?:其他|别的|原来的?|以前的?|之前的?)(?:学校|大学)"
    r"|लेवल|टेस्ट|परीक्षा|मिड[-\s]?टर्म|फाइनल|औसत\s(?:ग्रेड|[a-d])|वीज\u093c?ा|इमिग्रेशन|परमिट|असाइनमेंट|पोस्टर|प्रस्तुति|समीक्षा|बीच\sसेमेस्टर|सेमेस्टर\sके\sबीच|विदड्रॉ|क्रेडिट|विभाग|(?<!औसत\s)निकाल|बंद|स्नातकोत्तर|(?:मास्टर|पीएच\S*)\sमें|मास्टर्स\s(?:के(?!\sलिए)|की|का|में)|(?:दूसर|पिछल)\S*\s(?:विश्वविद्यालय|यूनिवर्सिटी|कॉलेज)"
)
# F를 꼭 재수강해야 하는지 물은 외국어 질문에 이런 말이 있으면, 그 과목이 아직 필수인지 알 수 없다. 통과한 성적이면 필수 과목이든 아니든 의무가 아니다.
_FOREIGN_CONDITION = re.compile(r"\b(?:but|however|although|though|since|now|major\sin|double|minor|not\s(?:a|in)|done|finished|isn'?t|passed)\b|但|可是|不过|双|辅修|(?<!是)不是|लेकिन|मगर|अब\s|माइनर|डबल")
_FOREIGN_REQUIRED = re.compile(
    r"\b(?<!non-)(?<!non\s)(?:required|core|compulsory|mandatory)\s(?:(?!to\b|for\b|that\b)\w+\s){0,3}(?:course|class|subject|major)|必修|(?:अनिवार्य|कोर)\s(?!ह|रूप|नहीं)(?:\S+\s){0,2}(?:विषय|कोर्स)"
)


# 검색어에 이런 말이 있으면 신청하는 일이나 재수강한 뒤의 성적을 물은 것이다. 꼭 해야 하는지를 물은 질문에는 나오지 않았다.
_NOT_OF_A_DUTY = frozenset("신청 방법 반영 표기 표시 기록 처리 유지 취소 계산 산출 산정 산입 상한 상한선 한도 최고 최저 이전 기존 종전 결과".split())
# 다시 들을 수 있는지 물은 외국어 말. 다시 듣는다는 말과 될 수 있다는 말이 함께 있어야 한다. 「D+ मिला」의 मिला와 「给了我D+」의 给는 받았다는 말이고,
# 「可能」은 아마라는 말이다.
_FOREIGN_AGAIN = re.compile(
    r"\b(?:re-?tak\w*|re-?do\w*|repeat\w*|again|over|(?:once|one)\smore|another|second\stime|sign\sup|enrol\w*)\b|重修|重新|再[修上听选学]|刷"
    r"|द[ोु]बारा|दोहर|फिर\sसे|री-?टेक|रिपीट|पुनः|एक\sऔर|\b(?:d[ou]bara|phir\sse|wapas)\b"
)
_FOREIGN_CAN = re.compile(
    r"\b(?:can|could|may|able|possible|allow\w*|permi\w+|lets?\s(?:me|us|you|him|her|them|students?|people)|eligible|enough|too\shigh|option|ok(?:ay)?|fine)\b"
    r"|(?<!可)能|可以|允许|同意|给(?=重|再|上|选)|资格|符合|机会|行[吗嘛不]"
    r"|सक|मिल(?:ेग|त|\sजा)|मुमकिन|संभव|अनुमति|मना|चलेगा|पाऊ|हो\sजाए|लेने\sद|\b(?:sakt\w*|milega)\b"
)


def _read_foreign(text: str, grades: Sequence[tuple[str, int, int]], words: str) -> Reading | None:
    tokens = words.replace(",", " ").split()  # 둘을 물으면 「재수강 가능 여부, 재수강 성적 상한」처럼 쉼표로 이어 적는다.
    if not any(token in ("재수강", "재이수") for token in tokens) or _FOREIGN_OUTSIDE.search(text):
        return None
    if not all(token in _SEARCH_WORDS or _A_GRADE_WORD.fullmatch(token) for token in tokens):
        return None
    read_grades, highest, old = _with_hopes(text, grades), _ASKS_THE_HIGHEST.search(text) is not None, _ASKS_THE_OLD.search(text) is not None
    # 무엇을 물었는지 알아보지 못하면 꼭 해야 하는지를 물은 것으로 본다. 「is any1 gonna chase me about it」, 「回炉重造」처럼 돌려 묻는 말은 다 적을 수
    # 없는데, 등급이 조건에 든다고만 알려 주니 「C+ 이하이므로 반드시 재수강해야 합니다」라고 답했다. 의무가 아니라는 말은 무엇을 물었든 틀리지 않는다.
    told = highest or old or any(hoped for _, hoped in read_grades) or not _NOT_OF_A_DUTY.isdisjoint(tokens) or (
        _FOREIGN_AGAIN.search(text) is not None and _FOREIGN_CAN.search(text) is not None
    )
    must = not {"의무", "면제"}.isdisjoint(tokens) or _ASKS_IF_IT_MUST.search(text) is not None or not told
    if must and any(grade == "F" for grade, _, _ in grades) and _FOREIGN_CONDITION.search(text):
        return None
    return Reading(
        read_grades, sure=True, can=_ASKS_IF_IT_CAN.search(text) is not None, must=must, season=_SEASON.search(words) is not None,
        required=must and {grade for grade, _, _ in grades} == {"F"} and _FOREIGN_REQUIRED.search(text) is not None,
        highest=highest, old=old,
    )


# --- 검색 --------------------------------------------------------------------------------------------------------

# 규정은 재수강을 세 조에 나눠 적는다. 누가 할 수 있는지(「수강신청과목」), 받을 수 있는 성적(「성적의 평가」), 종전 성적이 어떻게 되는지(「성적의 취소 및
# 이수구분의 변경」)다. 앞의 것은 늘 더하고, 나머지는 그것을 물었을 때만 더한다. 늘 더하면 다른 조문이 밀려나고, 평점에 어느 성적이 들어가는지 물었는데
# 「A등급까지」로 답했다. 셋째 조의 「취소」는 더하지 않는다. 「수강신청 취소 및 삭제」가 함께 올라온다.
# F를 꼭 재수강해야 하는지 물으면 필수 과목은 이수하라는 조(「교육과정의 이수」)도 더한다.
_WHO, _HIGHEST, _OLD, _MUST = ("재수강", "수강신청과목"), ("성적의", "평가"), ("성적의", "이수구분의"), ("교육과정의", "이수")


def retake_terms(question: str, search_words: str = "") -> tuple[str, ...]:
    """등급을 대고 재수강을 물은 질문의 검색어에 더할 말. 다른 질문이면 비어 있다."""

    reading = read(question, search_words)
    if reading is None or not reading.sure:
        return ()
    hopes, old = any(hoped for _, hoped in reading.grades), reading.old
    # 예전 성적을 물었으면 받고 싶은 성적은 사정이다. 받을 수 있는 성적을 적은 조까지 보내니, 「재수강해서 A+ 받으면 예전 C0는 삭제돼?」에
    # 「삭제 처리되지 않습니다」라고 답했다.
    highest = reading.highest or not old and any(hoped and grade.startswith("A") for grade, hoped in reading.grades)
    if not (highest or old) and (hopes or _AFTER_RETAKING.search(plain(question))):
        # 계절학기를 물으면 계절수업의 조들이 앞에 오고 다른 조에는 두 자리까지만 남는다(`seats_beside_season`). 둘 다 더하면 재수강 조건을 적은
        # 조가 밀려나므로, 받고 싶은 성적을 적었을 때만 받을 수 있는 성적의 조를 더한다.
        highest, old = (hopes, False) if reading.season else (True, True)
    terms = [*_WHO]
    if highest:
        # 「재수강한」은 받을 수 있는 성적을 적은 항의 첫말이다. 외국어 질문의 검색어에는 「성적」이 따로 들어 있어, 이 말이 없으면 성적을 적은 다른
        # 조가 그 자리에 온다.
        terms += _HIGHEST + ("재수강한",) * reading.season
    if old:
        terms += _OLD
    if reading.must and ("F", False) in reading.grades:
        terms += _MUST
    return tuple(dict.fromkeys(terms))


def seats_beside_season(query: str) -> int:
    """계절학기를 물어 다섯 자리가 모두 계절수업의 조일 때, 그 밖의 조에 줄 자리의 수(`chat_retrieval._ai_candidates`).

    재수강해서 받을 성적을 물었으면 둘이다. 재수강 조건과 받을 수 있는 성적은 서로 다른 조에 있다. 조건만 보내니 「계절학기로 D+ 재수강하면 A+ 받을 수
    있어?」에 「받을 수 있습니다」, 「상한은 없습니다」라고 답했다. 외국어 질문의 검색어는 `with_retake_terms`가 더한 말로 안다.
    """

    words = " ".join((query, *retake_terms(query)))
    return 2 if all(word in words for word in (_WHO[-1], *_HIGHEST)) else 1


_WHEN_TO_APPLY = re.compile(r"언제[^.?!\n]{0,20}(?:신청|등록)|(?:신청|등록)[^.?!\n]{0,12}(?:언제|기간|기한|마감)")


def names_a_grade(question: str) -> bool:
    """질문에 과목의 성적으로 보이는 글자가 있는지(「D+」, 「b0」, 「씨쁠」). 끝없이 긴 글은 읽지 않는다."""

    return len(question) <= _LONGEST_QUESTION and len(text := plain(question)) <= _LONGEST_QUESTION and bool(written_grades(text))


def may_ask_to_retake(question: str) -> bool:
    """재수강을 물었을 수 있는 외국어 질문인지. 과목의 성적으로 보이는 글자가 있고, 재수강 조건으로는 답이 되지 않는 말(시험, 과제, 비자)은 없다."""

    return names_a_grade(question) and _FOREIGN_OUTSIDE.search(plain(question)) is None


def keep_retake(question: str, asked: str, words: str) -> str:
    """등급을 댄 외국어 질문을 옮긴 글(`asked`)에는 적고 검색어(`words`)에서는 빠뜨린 말을 되살린다.

    - 다시 듣는다고 적었으면 앞에 「재수강」을 붙인다. 모델은 「전공 필수 과목에서 D+를 받았는데 다시 수강해야 하나요?」의 검색어를 「전공 필수 과목 성적
      기준」이라고도 적는다. 그러면 등급을 견준 줄이 붙지 않아, 다시 듣지 않아도 되는데 「다시 들어야 합니다」라고 답했다(2027-01-01 실제 모델).
    - 재수강을 언제 신청하는지 적었으면 뒤에 「신청 기간」을 붙인다. 「D+ 과목의 재수강은 언제까지 신청하나요?」의 검색어를 「재수강 가능 여부」라고만
      적었다.
    """

    asked, said = plain(asked), plain(words)
    if not names_a_grade(question):
        return words
    if not re.search(_RETAKE, said) and (re.search(_RETAKE, asked) or _LISTEN_AGAIN.search(asked)):
        words = f"재수강 {words}"
    if re.search(_RETAKE, plain(words)) and "신청" not in said and _WHEN_TO_APPLY.search(asked):
        words = f"{words} 신청 기간"
    return words


def with_retake_terms(question: str, words: str) -> str:
    """외국어 질문의 한국어 검색어(`words`)에, 등급을 대고 재수강을 물었으면 `retake_terms`를 더한다.

    모델은 「I got a D+ … Can I take the same course again」를 「재수강 학점 인정」으로 옮긴다. 등급이 없어서 검색 쪽에서는 알아보지 못한다.
    """

    terms = retake_terms(question, words)
    if set(terms) <= set(retake_terms(words)):  # 검색어에 등급이 들어 있으면 검색 쪽에서 스스로 더한다.
        return words
    # 하나라도 검색 쪽에서 더하지 못할 말이 있으면 여기서 모두 더한다. 그 말만 더하니 검색 쪽에서 달라진 검색어를 재수강 질문으로 알아보지 못해,
    # 「Do I have to retake a course if I got an F?」가 재수강 조문을 찾지 못했다.
    return " ".join((words, *(term for term in terms if term not in words)))

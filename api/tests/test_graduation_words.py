"""졸업에 필요한 것과 유학생이 들어야 하는 것을 물은 질문이 맞는 조를 찾는지 네트워크 없이 확인한다. 규정은 모두 지어낸 것이다."""

import unittest
from datetime import date
from time import perf_counter
from unicodedata import normalize

from api.regulation_app import build_regulations_retrieval

from app.services.chat_relevance import keep_topic, search_query
from app.services.graduation_words import asks_another_season_matter, asks_to_finish, has_semesters_left, lacks_more_than, list_article_test, stays_short


WHOLE = (
    # 규정의 말과 다른 말
    "졸업조건 알려줘", "24학번인데 졸업조건 알려줘", "졸업 기준이 어떻게 되나요", "졸업자격 좀 알려주세요", "졸업에 필요한 거 정리해줘",
    "졸업사정 때 뭘 심사해?", "졸업 체크리스트 줘", "졸업에 관한 규정 알려줘", "졸업 필수 요건 알려줘", "휴학하면 졸업요건이 달라져?",
    "학부 전공 다 듣고 졸업하려면 뭐가 더 필요해?", "졸업 필수 활동 뭐 있어?",
    # 묻는 말
    "졸업하려면 뭐가 필요해?", "졸업하려면 뭐 해야 돼?", "졸업에 뭐가 필요해?", "졸업 뭐 필요해", "졸업하려고 하는데 뭘 해야 하나요?",
    "2097년에 입학했는데 졸업하려면 뭐가 필요해?", "졸업까지 뭘 해야 하는지 정리해줘", "졸업 전에 꼭 들어야 하는 거 있어?", "내년에 졸업인데 준비할 게 뭐죠",
    "어떻게 해야 졸업해?", "뭘 채워야 졸업이 가능해?", "나 졸업할 수 있어? 뭐뭐 채워야 되는지 알려줘", "졸업하는데 자격증 있어야 돼?",
    "졸업하려면 성적 얼마나 돼야 해?", "졸업 성적 기준 알려줘", "졸업 심사 기준이 뭐예요?", "졸업장 받으려면 뭐 해야 돼?", "학위를 받으려면 뭐가 있어야 돼?",
    "졸업을 하고 싶은데 뭐 해야 돼?", "졸업을 위해 필요한 게 뭐야?", "졸업이 목표인데 뭘 하면 되죠", "졸업 준비 언제부터 뭘 해야 해?", "졸업을 앞두고 있는데 뭘 챙겨야 하나요?",
    "졸업하려면 영어 시험 봐야 돼?",
    # 처지를 먼저 적은 말. 묻는 것은 그 뒤에 있다.
    "휴학을 오래 했는데 졸업하려면 뭘 챙겨야 해?", "복학생인데 졸업하려면 뭐 해야 돼?", "재수강이 많은 편인데, 졸업하려면 뭐가 필요해?", "교환학생 다녀와서 졸업하려면 뭘 채워야 해?",
    "논문은 냈는데 졸업하려면 뭐가 더 필요해?", "경제적으로 어려운데 졸업하려면 뭐 해야 해?", "전과목 A인데 졸업하려면 뭐 해야 해?",
    "군대 갔다 복학했더니 많이 바뀐거같은데.. 졸업할라면 또 뭐 해야함?",
    # 졸업하지 못하는 경우
    "졸업을 못 하는 경우가 있어?", "성적이 낮으면 졸업 못 해?", "졸업이 안 되는 이유가 뭐야?", "수료만 되고 졸업이 안 되는 경우는?",
    # 하나를 빼고 물은 말
    "졸업하려면 학점 말고 또 뭐가 필요해?", "논문 말고 졸업에 필요한 거 알려줘", "학점만 채우면 졸업할 수 있어?", "학점은 다 채웠는데 졸업하려면 뭐가 더 필요해?",
    "졸업하려면 학점이랑 논문 말고 뭐 해야 돼?", "학점만 다 채우면 졸업 되는 거야?", "토익 안 보면 졸업 못함?",
    # 「졸업할 때」로 적은 말
    "컴공인데 졸업할 때 필요한 게 뭐예요", "나중에 졸업할 때 학점 말고도 해야 하는 게 있나요?", "졸업할 때 학점 말고 해야 할 일 있어?", "졸업할 때 논문 말고 내야 되는 거 있어?",
    # 졸업 말고는 적지 않은 말
    "졸업", "졸업하려면?", "졸업 알려줘", "26학번 졸업하려면?", "졸업에 대해 알려줘", "졸업할 수 있어?", "졸업하는 방법 좀요", "졸업 가능한지 어떻게 확인해?",
    "올해 졸업할 수 있어?", "이번 학기에 졸업 가능해?", "다음 학기 졸업", "졸업 앞두고 확인", "졸업 예정이에요", "졸업 예정인데 뭐 확인해야 해?", "졸업할 때 필요해?", "졸업 때 필요한 거", "졸업 필요 조건", "졸업 전까지 준비", "졸업에 필요", "졸업에 대한 규정",
    "졸업에 관해 알려줘", "졸업 관련 학칙", "토익 점수 있어야 졸업해?",
    "교양 말고 졸업에 뭐가 필요해?", "졸업하려면 필수 과목 빼고 뭐 해야 돼?", "선수과목 외에 졸업에 필요한 거", "졸업하려면 수업 몇 개 들어야 해?", "졸업하려면 수업 말고 또 뭐 해야 해?",
)
ITEM = (
    "비교과 몇 점이야?", "마일리지 안 채우면 어떻게 돼?", "22학번이고 25년 3월에 4학기 남아있었는데 비교과 몇점 해야돼",
    "교수님 상담 몇 번 해야 돼?", "지도교수 면담 꼭 해야 하나요", "26학번 새내기인데 교수상담 몇번 받아야 졸업돼요?",
    "지도교수님과의 상담은 의무예요?", "교수님 면담 못 하면 어떻게 돼?", "교수 상담 횟수 알려줘", "교수님이랑 상담 안 받으면 어떻게 돼?", "지도교수 상담 면제되는 사람 있어?",
    "사회봉사 꼭 들어야 하나요?", "사회 봉사 이수 기준", "봉사시간 몇 시간 필요해요?", "봉사 과목 필수야?", "취업 진로 교육 안 들으면 졸업 안 돼?", "졸업하려면 취업진로 프로그램 들어야 해?",
    "교수 상담 꼭이야?", "봉사활동 해야 하나요?", "사회봉사 들어야 해?", "교수 상담 받아야 해?", "사회봉사 몇 번이야?", "사회봉사 필요해?", "봉사시간 충족", "봉사시간 채워야 해?", "봉사시간 채우기",
    "사회봉사 졸업",
    # 학점이나 논문을 함께 적었어도 비교과는 졸업요건에만 있다.
    "졸업논문 준비 중인데 비교과 1000점이어야 하나요?",
)
# 「졸업하려면 …은 어떻게 해야 해?」에 넣어 물으면 답이 다른 조에 있는 일
OTHER_MATTERS = (
    "휴학", "복학", "전과", "자퇴", "그만두는 것", "제적", "재수강", "성적 확인", "성적이의", "이의신청", "부전공", "복수전공", "복수 전공", "융합전공", "연계전공", "이중전공",
    "제2전공", "다전공", "복전", "마이크로디그리", "군대", "입대", "예비군", "출석", "결석", "공결", "교환 신청", "교류", "등록", "계절학기", "방학", "재학연한", "취업",
    "추가시험", "수강신청", "수강 취소", "수강정정", "수강 변경", "수업은", "수업을",
    "교양", "선수과목", "시간표", "학점", "논문", "시험", "명예졸업", "후기 졸업", "유예", "미루기", "늦추기", "연기", "빨리 하기", "일찍 하기", "앞당기기",
    "증명서", "증서", "졸업식", "졸업작품", "졸업장", "졸업사진", "졸업앨범", "사진", "앨범", "가운", "학사모", "전시", "취소", "취업률", "재입학", "교직", "학사경고", "징계", "장학금",
    "등록금", "학비",
)
OTHER = (
    # 답이 다른 조에 있는 말
    "졸업하려면 몇 학점 필요해?", "졸업학점 몇이야?", "졸업논문 꼭 써야 해?", "졸업시험 떨어지면 어떻게 돼?", "조기졸업 조건이 뭐야?",
    "졸업 미루려면 어떻게 해?", "졸업 미뤄도 돼?", "졸업유예 조건", "졸업증명서 어떻게 떼?", "졸업장은 어떻게 받아?", "졸업식 때 뭐 입어?", "졸업 취소될 수도 있어?",
    "대학원 졸업하려면 뭐가 필요해?", "석사 졸업 조건 알려줘", "박사인데 졸업하려면 뭐 해야 해?", "졸업하고 나서 성적 정정 돼?", "졸업 후 재입학 돼?", "졸업생인데 증명서 뗄 수 있어?",
    "주전공은 졸업했는데 학위가 안 나오면 어떻게 돼?", "졸업하면 뭐가 좋아?", "졸업한 다음에 뭐 해야 해?", "졸업한 뒤에 뭐 해야 해?", "졸업 후에 뭐 해야 해?",
    "졸업하려면 뭐 해야 해? 수업 안 나가도 돼?", "졸업하려면 뭐 해야 해? 수업에 못 가는데",
    "졸업 요건 다 채웠는데 다음 학기에도 다닐 수 있어?", "졸업 요건이 다 채워지면 여름에 졸업돼?", "졸업 조건은 모두 충족했는데 더 다녀도 돼?", "졸업 기준을 전부 만족했어요",
    # 때와 곳, 되는지만 물은 말
    "졸업 언제 해?", "졸업사정은 누가 심사해?", "졸업심사는 언제 어떤 회의에서 해?", "졸업사진 어디서 찍어?", "8월에 졸업할 수 있어?", "3학년 때 졸업할 수 있어?", "이 과목 빼도 졸업할 수 있어?",
    "졸업은 며칠이야?", "졸업 신청 얼마야?", "졸업 신청은 어디서 해?", "졸업은 누가 확인해?", "졸업 확인은 누구한테 해?", "졸업하려면 8학기 다 다녀야 해?", "졸업하려면 몇 년 다녀야 해?",
    # 졸업을 스쳐 말하며 다른 일을 물은 말
    "졸업 앞둔 4학년인데 휴학하려면 어떻게 해?", "졸업 학기에 재수강하면 어떻게 돼?", "졸업 전에 전과할 수 있어? 조건이 뭐야?", "졸업 앞두고 분반 바꾸려면 어떻게 해?",
    "졸업까지 1년 남았는데 7학점만 들으려면 어떻게 해?", "졸업하려면 휴학은 몇 번까지 돼?", "졸업할 때 성적은 어떻게 표시돼?", "졸업 때까지 전공 두 개 하려면 뭐가 필요해?",
    "수료랑 졸업 뭐가 달라?", "졸업할 때 학위복 어떻게 빌려?", "졸업할 때 학위복 반납해야 해?",
    # 졸업과 상관없는 상담과 봉사, 장학금으로 물은 마일리지
    "상담센터 어디야?", "심리상담 받고 싶어", "취업 상담 어디서 해?", "봉사활동 어디서 찾아?", "교수님 상담 시간이 언제야?", "사회봉사 학점 인정돼?",
    "사회봉사 명령 받으면 꼭 해야 해?", "마일리지 많이 쌓으면 장학금 줘?", "자퇴하려면 지도교수 상담 받아야 해?", "휴학은 몇 학기까지 돼?", "",
)
FOREIGN_STUDENT = (
    "유학생은 교양 몇 학점 들어야 해?", "유학생인데 별빛 과목도 들어?", "2097년에 입학한 유학생이에요. 별빛교양은 몇 학점이에요?", "외국인유학생 과목", "국제학생 전공 학점",
    "외국인 학생은 뭐 들어야 해?", "외국인인데 한국어 배워야 해?", "유학생도 공학인증 해야 하나요?", "유학생은 뭐 들어?", "유학생 교육과정 알려줘",
    "유학생 교과 기준", "유학생 필수는 뭐야?", "유학생이 이수할 것", "유학생 졸업요건", "국제 학생은 뭘 배우나요?", "유학생은 뭘 배워?", "유학생 커리큘럼", "유학생 교양은?",
    "외국인인데 한국어 해야 해?", "유학생은 뭘 들으면 돼?", "유학생이 들을 거", "유학생은 뭘 듣나요?", "유학생 학점 요건", "유학생 전공은 어떻게 채워?",
)
# 유학생이 다른 일을 물은 말과 유학생이 아닌 말
NOT_FOREIGN_STUDENT = (
    "유학생인데 휴학하면 학점은 어떻게 돼?", "유학생 재입학하면 학점 인정돼?", "유학생 기숙사 들어갈 때 필수 서류", "유학생인데 결석하면 수업은 어떻게 돼?", "유학생 전공 장학금 있어?",
    "외국인 학생은 어떻게 입학하고 전공을 골라?", "외국인 학생은 어떻게 들어와?", "대학원 유학생은 몇 학점 들어야 해?", "유학생 석사 과목", "박사 유학생 수업", "유학생 학사경고 학점",
    "유학생이 편입하면 전공은?", "교환학생으로 온 외국인 학점", "유학생이 다른 대학에서 들은 학점 인정돼?", "유학생은 한 학기에 몇 학점까지 돼?", "유학생 학기당 학점", "유학생 최대 학점",
    "유학생 비자 연장에 필요한 학점", "유학생 보험 필수야?", "유학생 졸업증명서", "유학생 졸업논문 필수야?", "유학생 조기졸업 학점", "유학생 복수전공 학점", "유학생 수강신청 과목",
    "외국인 학생도 상대평가야?", "유학생이에요", "유학생 도움은 어디서 받아?", "유학생인데 아파서 수업 못 갔어요", "외국인 학생은 전공을 바꿀 수 있어?", "유학생이 전공 바꾸려면?",
    "유학생 전공 바꿔도 돼?", "유학생 박사 학점",
    "유학 가려면 전공 학점 필요해?", "외국인 교수님 수업 있어?", "외국인 강사 수업", "외국인 등록 필수야?", "외국인 친구랑 듣는 수업", "국제교류원 수업",
)
# 외국어 질문, 모델이 옮긴 말, 앞에 되살릴 말
LOST = (
    ("How many mileage points do I need to graduate?", "졸업 학점", "비교과 마일리지"),
    ("My extra-curricular activity score is 70.", "외부 점수", "비교과 마일리지"),
    ("Do I have to collect non curricular points?", "학점 인정", "비교과 마일리지"),
    ("毕业需要多少里程积分？", "졸업 학점", "비교과 마일리지"), ("课外活动积分要多少？", "졸업 요건", "비교과 마일리지"),
    ("ग्रेजुएशन के लिए कितने माइलेज पॉइंट चाहिए?", "졸업 학점", "비교과 마일리지"),
    ("Do I have to take academic advisor counselling twice?", "학업상담 횟수", "지도교수 상담"),
    ("How often should I meet my advisor?", "면담 횟수", "지도교수 상담"),
    ("毕业前要和导师面谈几次？", "졸업 면담 횟수", "지도교수 상담"), ("एडवाइज़र से कितनी बार मिलना ज़रूरी है?", "면담 횟수", "지도교수 상담"),
    ("How many general credits do international students need?", "국제 학생 교양 학점", "외국인 교과이수"),
    ("Which courses are required for an overseas student?", "수강신청", "외국인 교과이수"),
    ("I'm a foreigner. What subjects must I take?", "수강 과목", "외국인 교과이수"), ("Do foreign students have to take a Korean class?", "한국어 수업", "외국인 교과이수"),
    ("留学生必须上什么课？", "필수 과목", "외국인 교과이수"), ("外国学生的必修科目有哪些？", "필수 과목", "외국인 교과이수"),
    ("国际学生需要上几个课？", "과목 수", "외국인 교과이수"), ("外籍生要修多少学分？", "학점", "외국인 교과이수"),
    ("留学生要修多少通识学分？", "교양 학점", "외국인 교과이수"), ("मैं इंटरनेशनल स्टूडेंट हूँ, कौन से कोर्स ज़रूरी हैं?", "국제학생 수강신청", "외국인 교과이수"),
)
KEPT = (
    # 검색어에 이미 있는 말
    ("How many mileage points do I need?", "비교과 점수"), ("How many mileage points do I need?", "마일리지 졸업"),
    ("Do I have to meet my advisor?", "지도교수 상담 의무"), ("和导师面谈几次？", "교수 면담 횟수"),
    ("How many credits do international students need?", "외국인 교과 이수"),
    # 모델이 다른 일을 물은 말로 옮겼으면 그 일을 찾는다.
    ("What must international students submit to take leave from classes?", "휴학 서류"), ("留学生休学必须提交什么？还能上课吗？", "휴학 서류"),
    ("Is class attendance mandatory for international students?", "출석 의무"), ("How many credits can a foreign student take in one semester?", "학기당 최대 학점"),
    ("How many credits do foreign students need to graduate early?", "조기졸업 학점"),
    # 과목을 묻지 않은 말, 꼭 들어야 하는지 묻지 않은 말, 신청을 물은 말
    ("Is a visa required for international students?", "비자"), ("Are there English classes for foreign students?", "영어 강의"),
    ("When must foreign students register for courses?", "수강신청 시기"), ("留学生什么时候选课？需要什么？", "수강신청 시기"),
    # 묻지 않은 말
    ("How many credits do I need to graduate?", "졸업 학점"), ("When is my advisor assigned?", "지도교수 배정 시기"), ("Where is the counseling center?", "상담 센터 위치"),
    ("Can international students take a leave of absence?", "국제 학생 휴학"), ("How many credits can a foreign exchange student take?", "교환학생 학점"),
    ("Is there an extracurricular club?", "동아리 활동"),
    ("毕业需要多少学分？", "졸업 학점"), ("留学生可以休学吗？", "유학생 휴학"), ("什么时候分配导师？", "지도교수 배정 시기"), ("課外活動", "동아리"),
    ("ग्रेजुएशन के लिए कितने क्रेडिट चाहिए?", "졸업 학점"), ("काउंसलिंग सेंटर कहाँ है?", "상담 센터"),
)
# 「졸업」을 여러 번 적은 짧은 조가 졸업요건의 조를 앞서는 지어낸 규정
RULES = """가상 별빛 학사운영 규정

제1조(졸업논문) 별빛 학생의 졸업논문은 졸업 전에 내며, 졸업논문이 없으면 졸업을 미룬다.
제2조(졸업증서) 졸업하는 별빛 학생에게 졸업증서를 준다. 졸업증서는 졸업 날에 준다.
제3조(졸업시기) 졸업은 보름날에 한다. 졸업을 놓치면 다음 보름날에 졸업한다.
제4조(졸업사진) 졸업사진은 졸업 전날 찍는다. 졸업사진을 찍지 않아도 졸업할 수 있다. 수업연한이 지나면 졸업사진을 떼어 낸다.
제5조(졸업노래) 졸업하는 날에는 졸업노래를 부른다. 졸업노래는 졸업 때마다 짓는다.
제6조(졸업나무) 졸업하면 졸업나무를 심는다. 졸업나무는 졸업 동산에 심는다.
제7조(지도교수) 지도교수는 별빛 학생에게 상담을 한다. 상담은 달마다 하고 지도교수가 상담을 적는다.
제8조(졸업요건) 별빛 학생 가운데 제9조의 학점을 얻고 다음 각 호를 채운 사람에게 학위를 준다.
1. 별빛 훈련을 일곱 번 마친 사람
2. 비교과 마일리지가 70점 이상인 사람
3. 지도교수 상담을 세 번 이상 받은 사람
제9조(졸업학점) 별빛 학생은 모두 77학점을 얻어야 한다.
제10조(외국인의 교과이수) 외국인은 달빛말 교과 12학점을 들어야 한다. 외국인은 별빛 훈련을 하지 않는다.
제11조(교양과목의 이수) 교양과목은 교양필수와 교양선택으로 나누고, 교양 학점은 33학점이다. 교양필수 학점은 학과가 정한다.
제12조(휴학) 휴학은 학생이 휴학원을 내면 한다. 휴학 기간은 한 해다.
제13조(졸업사정) 졸업사정은 보름달 위원회가 하며, 졸업요건의 충족 여부와 졸업학점의 취득 여부, 연계전공의 이수 여부를 심사한다.
제14조(수업연한) 별빛 학생의 수업연한은 세 해로 한다.
제15조(대학, 학교, 학생의 입학 신청 방법과 학위, 학점의 이수 자격) 졸업 전에는 졸업한 학생이 정한다.
제16조(후기졸업) 달맞이꽃이 필 때 졸업하면 후기졸업이라고 한다.
제17조(두 별자리) 연계전공 학생은 졸업 전에 두 별자리를 그린다. 휴학 때에는 그리지 않는다.
제18조(공학교육인증) 공학교육인증을 받는 학생은 별을 재는 훈련을 더 한다.
제19조(재학연한) 별빛 학생의 재학연한은 수업연한의 세 배로 한다.
제20조(재학연한) 복수전공을 하는 학생의 재학연한은 수업연한의 세 배를 넘지 못한다.
제21조(재학연한) 부전공을 하는 학생의 재학연한은 수업연한의 세 배를 넘지 못한다.
제22조(별빛 명부) 재학연한을 넘긴 학생은 별빛 명부에서 뺀다.
제23조(이수학점 등) 연계전공의 이수학점은 44학점 이상으로 한다. 이수학점은 졸업학점에 넣는다.
제24조(복수전공의 이수) 달빛공학전공을 복수전공으로 이수하는 학생은 달빛공학전공 학점 55학점을 이수한다.
제25조(전공과목의 이수) 전공과목은 학과가 정한 최소 학점 이상을 이수한다.
"""

# 계절수업으로 졸업하려는 질문에 함께 가야 하는 조(제2조)가 두 조각으로 나뉘는 지어낸 규정. 다섯 자리 가운데 넷은 계절수업의 조가 차지한다.
# 조기졸업의 조는 둘이다. 등록한 학기와 평점은 제9조에, 신청서는 제10조에 있다.
SEASON_RULES = """가상 별빛 학사운영 규정

제1장 별빛

제1조(목적) 이 규정은 별빛 학생의 배움을 정한다.
제2조(졸업사정) ① 졸업은 77학기 이상 등록을 필한 별빛 학생을 두고 보름달 위원회가 심사하며, 별지기가 밤하늘을 보고 정한다.
② 보름달 위원회는 졸업사정 때 아래의 것을 하나씩 본다.
""" + "".join(
    f"{number}. {name} 별자리를 별빛 위원회가 정한 차례대로 모두 찾아 달력에 적고 별지기에게 보여 주었는지 여부\n"
    for number, name in enumerate(("큰곰", "작은곰", "전갈", "거문고", "백조", "독수리", "사자", "처녀", "천칭", "물병", "염소", "궁수", "쌍둥이", "황소", "고래", "까마귀"), 1)
) + """17. 별빛 마일리지의 졸업요건 충족 여부
18. 졸업논문의 합격 여부
19. 졸업소요학점의 충족 여부
제3조(졸업증서) 졸업하는 별빛 학생에게 졸업증서를 준다.

제2장 계절수업

제4조(수강자격) 별빛 학생은 계절수업을 듣는다. 휴학생이 계절수업으로 졸업 요건을 채워도 복학하고 한 학기를 더 다녀야 졸업할 수 있다.
제5조(학점) 계절수업에서 얻은 학점은 졸업소요학점에 포함한다.
제6조(개설) 계절수업은 달이 밝은 때에 연다.
제7조(수강료) 계절수업을 듣는 학생은 별빛 수강료를 낸다.
제8조(휴강) 계절수업은 비가 오면 쉰다.

제3장 보름달

제9조(조기졸업) 66학기 이상 등록하고 전 학년의 별빛 평점평균이 9.90 이상인 학생은 별지기에게 말하고 조기졸업할 수 있다.
제10조(조기졸업) 조기졸업하려는 학생은 조기졸업신청서를 낸다.
제11조(졸업) 평점평균이 1.10 이상인 학생은 졸업한다.
"""


class GraduationTermTests(unittest.TestCase):
    def test_asking_for_the_whole_list_adds_the_three_titles(self):
        for question in WHOLE:
            with self.subTest(question=question):
                self.assertLessEqual({"졸업요건", "졸업학점", "수업연한"}, set(search_query(question).split()))

    def test_asking_for_one_item_adds_only_the_list(self):
        for question in ITEM:
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertIn("졸업요건", words)
                self.assertNotIn("졸업학점", words)

    def test_asking_how_many_years_it_takes_adds_the_title_of_that_article(self):
        for question in (
            "졸업하려면 몇 년 다녀야 해?", "졸업까지 몇 년 걸려?", "졸업하는데 몇 년 걸리나요", "졸업하려면 몇 학기 다니면 돼?",
            "몇 학기 다녀야 졸업할 수 있어요?", "몇 년 다니면 졸업해?", "휴학했는데 졸업하려면 몇 년 다녀야 해?",
        ):
            with self.subTest(question=question):
                self.assertIn("수업연한", search_query(question).split())
        for question in (
            "편입하면 몇 학기 다녀야 졸업해?", "조기졸업하려면 몇 학기 다녀야 해?", "졸업까지 몇 학기 남았어?", "휴학하면 졸업까지 몇 년 걸려?", "휴학은 몇 년까지 돼?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("수업연한", search_query(question).split())

    def test_the_grade_average_for_graduating_is_in_two_articles(self):
        for question in ("졸업하려면 평점 최소 얼마 필요해?", "졸업 평점 기준", "평점 1.9인데 졸업 돼요?", "졸업할 때 평점 몇 넘어야 해?"):
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertLessEqual({"졸업요건", "졸업학점"}, set(words))
                self.assertNotIn("수업연한", words)
        for question in (
            "조기졸업하려면 평점 몇이어야 해?", "한 학기 먼저 졸업하고 싶은데 평점 몇이어야 해?", "평점 높으면 빨리 졸업 돼?", "평점 좋으면 일찍 졸업 돼?", "평점 좋으면 졸업 앞당길 수 있어?",
            "3년 만에 졸업하려면 평점 얼마야?", "대학원 졸업 평점 몇이야?", "졸업논문 평점 몇이야?", "재수강하면 졸업 평점 올라가?", "평점 낮아서 학사경고면 졸업 돼?",
            "평점으로 장학금 받으면 졸업 때까지 줘?", "편입생 졸업 평점은 어떻게 계산해?", "전과하면 졸업 평점 달라져?", "교직 이수하고 졸업하려면 평점 얼마야?", "복수전공 평점도 졸업에 들어가?",
            "부전공 평점도 졸업에 들어가?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("졸업요건", search_query(question))

    def test_general_courses_for_graduating_are_searched_by_the_words_the_rules_use(self):
        for question in (
            "교양 몇 학점 들어야 졸업해요?", "졸업하려면 교양 뭐 들어야 해?", "졸업까지 교양은 얼마나 들어?",
            # 목록의 이름을 함께 말해도 답은 교양의 조에 있다. 「How many general education credits…」는 마지막 말로 옮겨진다.
            "졸업요건에 교양은 몇 학점이야?", "졸업 요건 중에 교양 학점 알려줘", "교양 학점 졸업 요건",
        ):
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertLessEqual({"교양과목", "기초교양"}, set(words))
                self.assertNotIn("졸업학점", words)
        for question in (
            "유학생은 교양 몇 학점 들어야 졸업해?", "외국인인데 교양 몇 학점 들어야 졸업해?", "편입생은 교양 몇 학점 들어야 졸업해?",
            "교양 말고 졸업에 뭐가 필요해?", "교양 학점 말고 졸업요건 뭐 있어?", "졸업요건 중에 교양은 뭐가 필요해?", "교양 재수강하면 졸업할 때 어떻게 돼?", "교양 온라인으로 몇 개 들어야 졸업해?",
            "교양 원격으로 몇 개 들어야 졸업해?", "졸업 학기 교양 시간표 어떻게 봐?", "졸업 전 교양은 언제 뭐 들어?", "교양은 어디서 뭐 들어야 졸업해?", "교양은 누가 몇 개 들어야 졸업해?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("기초교양", search_query(question))

    def test_what_else_is_needed_after_the_general_courses_is_the_whole_list(self):
        for question in (
            "교양 학점은 채웠는데 졸업하려면 뭐가 더 필요해?", "교양은 다 들었는데 졸업하려면 또 뭐 해야 해?", "졸업하려면 교양 학점만 채우면 돼?", "교양 30학점 다 채웠는데 졸업하려면 뭐가 남았어?",
            "졸업하려면 교양 학점 말고 뭐가 필요해?", "교양 과목 빼고 졸업에 뭐가 필요해?", "전공 학점은 다 채웠는데 졸업요건 뭐 남았어?", "전공 학점 말고 졸업요건 뭐 있어?", "교양 이수 학점 말고 졸업요건 뭐 있어?",
        ):
            with self.subTest(question=question):
                self.assertLessEqual({"졸업요건", "졸업학점", "수업연한"}, set(search_query(question).split()))

    def test_a_missed_required_course_is_searched_by_the_articles_that_demand_it(self):
        # 졸업요건의 조에는 필수과목이라는 말이 없다. 과목의 이수를 적은 조의 제목과 함께 찾는다.
        for question, title in (
            ("전공필수 안 들으면 졸업 못 해?", "전공과목의이수"), ("전필 하나 못 들었는데 졸업 돼?", "전공과목의이수"), ("졸업하려면 전공필수 다 들어야 해?", "전공과목의이수"),
            ("전공 필수 과목에서 F 받았는데 졸업 요건에 영향 있어?", "전공과목의이수"), ("전공필수 다 못 들었는데 졸업할 수 있어?", "전공과목의이수"),
            ("교양필수 하나 빠뜨려도 졸업돼요?", "교양과목의이수"), ("교필 안 들었는데 졸업 가능?", "교양과목의이수"), ("졸업하려면 교양필수 꼭 들어야 하나요?", "교양과목의이수"),
            # 휴학이나 재수강을 함께 말했어도 빠뜨렸다고 적었으면 묻는 것은 필수과목이다.
            *((f"휴학하느라 전공필수를 {missed} 졸업할 수 있어?", "전공과목의이수") for missed in (
                "못 들었는데", "안 듣고", "놓쳤는데", "하나 빠뜨렸는데", "빼먹었는데", "듣는 일 없이", "하나 낙제했는데", "하나 미이수했는데", "하나 에프 맞았는데", "하나 F 맞았는데",
            )),
            ("전공필수 F 받았는데 재수강 안 하면 졸업 못 해?", "전공과목의이수"),
            ("필수 과목 미이수 학위 수여 여부", "교육과정의이수"),
            ("필수과목 다 못 들으면 졸업이 안 되나요?", "교육과정의이수"), ("전공필수랑 교양필수 다 들어야 졸업돼?", "교육과정의이수"), ("졸업하려면 필수 교과목 뭐 들어야 해?", "교육과정의이수"),
        ):
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertLessEqual({"졸업요건", title}, set(words))
                self.assertNotIn("졸업학점", words)
        # 그것만 하면 되는지, 그 밖에 무엇이 필요한지 물었으면 목록을 통째로 찾는다.
        for question in ("전공필수만 다 들으면 졸업할 수 있어?", "전공필수 다 채우면 졸업돼?", "전공필수 다 들었는데 졸업하려면 뭐 해야 해?", "필수과목 말고 졸업에 필요한 거 있어?"):
            with self.subTest(question=question):
                self.assertLessEqual({"졸업요건", "졸업학점", "수업연한"}, set(search_query(question).split()))
        for question in (
            "전공필수는 꼭 들어야 해?", "전공필수 재수강 안 하면 졸업 못 해?", "편입생도 전공필수 다 들어야 졸업해?", "유학생은 교양필수 안 들으면 졸업 못 해?",
            "복수전공 전공필수도 다 들어야 졸업해?", "부전공 전공필수 못 들으면 졸업 못 해?", "박사학위 필수과목 미이수", "공학인증 필수과목 안 들으면 졸업 못 해?", "대학원 필수과목 안 들으면 졸업 못 해?",
            "졸업사정 때 필수과목 들었는지도 봐?", "졸업 심사할 때 전공필수도 확인해?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("의이수", search_query(question))

    def test_credits_for_graduating_are_searched_by_the_title_of_their_article(self):
        for question in ("졸업하려면 몇 학점 들어야 해?", "총 이수 학점이 몇이면 졸업해?", "졸업까지 학점 얼마나 필요해?", "몇 학점 따야 졸업하나요?", "별빛전공으로 졸업하려면 몇 학점 필요해?"):
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertIn("졸업학점", words)
                self.assertTrue({"졸업요건", "수업연한", "전공과목의이수"}.isdisjoint(words))
        for question in ("졸업하려면 전공 몇 학점 들어야 해?", "졸업까지 전공은 최소 몇 학점이야?", "전공 과목 몇 학점 들어야 졸업해?", "전공 학점 얼마나 채워야 졸업하나요?",
                         "전공만 따지면 최소 몇 학점 들어야 졸업해?", "전공만 몇 학점 들어야 졸업이야?", "교양 말고 전공은 몇 학점 들어야 졸업해?",
                         "졸업요건에 전공은 몇 학점이야?", "졸업요건 중에 전공 학점 알려줘", "전공 학점 졸업 요건", "교양 말고 전공 학점 졸업 요건"):
            with self.subTest(question=question):
                words = set(search_query(question).split())
                self.assertLessEqual({"전공과목의이수", "졸업학점"}, words)
                self.assertTrue({"교양과목의이수", "수업연한"}.isdisjoint(words))
        for question in ("졸업하려면 교양이랑 전공 몇 학점씩 들어야 해?", "졸업하려면 전공이랑 교양 각각 몇 학점이야?", "졸업하려면 전공하고 교양은 각각 몇 학점씩 들어야 돼?", "교양 전공 학점 졸업 요건"):
            with self.subTest(question=question):
                self.assertLessEqual({"교양과목의이수", "전공과목의이수"}, set(search_query(question).split()))
        for question in (
            "조기졸업하려면 몇 학점?", "조기졸업 요건 전공 학점", "학점은행제로 졸업하려면 몇 학점?", "계절학기로 몇 학점 들으면 졸업해?", "편입하면 몇 학점 들어야 졸업해?", "석사 졸업하려면 몇 학점?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("졸업학점", search_query(question))

    def test_credits_asked_without_the_word_graduating_are_searched_the_same_way(self):
        general, major, both, total = {"교양과목", "기초교양"}, {"전공과목의이수", "최소", "졸업학점"}, {"교양과목의이수", "전공과목의이수", "최소", "졸업학점"}, {"졸업학점"}
        for titles, questions in (
            (major, (
                "전공 몇 학점 들어야 해?", "전공 몃학점 들어야해", "전공 몇점 채워야되", "전공필수 몇 학점이야?", "제 전공은 몇 학점 들어야 하나요?", "26학번인데 전공 몇 학점 들으면 돼요?", "달빛공학과 전공 몇 학점 들어야 해?",
                "전공은 총 몇이야?", "전공은 몇이야?", "전공이 몇인가요?", "전공 학점은?", "전공을 몇이나 요구해?", "전공 몇임", "전공 과목은 이제 몇까지 채워야 해?", "전공 과목 대체 몇 들어야 해?", "전공 과목 대체 몇 따야 해?", "전공 과목 대체 몇 모아야 해?",
                *(f"전공은 얼마나 {verb}" for verb in ("들어야 해?", "들으면 돼?", "듣는 거야?", "채워야 하나요?", "채우면 돼?", "따야 돼?", "따면 돼?", "따놔야 함?", "쌓아야 됨", "모아야 해?", "모으면 돼?", "이수해?", "취득해?", "필요해?", "있어야 해?")),
                "전공을 얼만큼 듣는 거야?", *(f"전공 학점{ending}" for ending in ("", " 얼마", "이 얼마죠", "은 얼마", " 기준이 뭐예요", " 요건", " 요구량", " 총합", " 최소는?", "의 합계", " 수 좀", " 알려줘", "이 궁금해요", "을 알려 주세요")),
                *(f"전공 {name} 좀" for name in ("총 학점", "최소 이수", "기준 학점", "이수학점", "필요한 학점", "필요 학점", "요구 학점", "이수 기준", "총량", "최소치")), "전공에서 요구하는 학점", "전공에서 요구되는 학점",
                "채워야 하는 전공 학점 좀 봐 줘", "들어야 할 학점, 전공만요", "이수해야 되는 전공 학점 좀 봐 줘", "전필이랑 전선 몇 학점이야?", "전필 몇이야?", "전선 몇이야?", "졸업 전공 학점", "전공 과목 졸업하려면 몇 학점?",
                # 처지를 적은 말은 묻는 것을 바꾸지 않는다.
                *(f"{who} 전공 몇 학점 들어야 해?" for who in ("4학년인데", "4학년이에요.", "4학년이고", "4학년입니다.", "4학년생.", "4학년 학생.", "올해 입학했는데", "이번에 들어온 신입생인데", "이번에 들어왔는데", "내년에 처음 입학하는데", "이번에 97학번 동생이 들어왔는데", "잘못 알고 있는 것 같은데")),
                "전공 몇 학점까지 들어야 끝나?", "교양 말고 전공은 몇 학점?", "교양 학점은 빼고 전공 몇 학점?", "교양과목 외에 전공은 몇 학점?", "교양을 제외하고 전공 몇 학점?", "달빛공학과전공학점 기준이 뭐예요", "달빛공학과전공과목 최소 학점 좀",
            )),
            (general, (
                "교양 몇 학점 들어야 해?", "교양은 최소 몇 학점 들어야 돼?", "교양 학점은 몇 학점이 최소야?", "졸업 일반교양 학점", "IT달빛학과 교양 몇 학점 이상 들어야 하죠", "교양 몇이야?", "교필 몇이야?", "교선 몇이야?", "교필이랑 교선 몇 학점이야?",
                # 학과의 이름에 든 「전공」과 처지를 적은 「전공」은 전공과목이 아니다.
                "달빛공학전공 교양 몇 학점 들어야 해?", *(f"달빛학과 전공{ending} 교양 몇 학점 들어야 해?" for ending in ("인데", "이고", "이에요.", "입니다.", "이라서", "자는", "생은", "하는데")),
                "전공 말고 교양은 몇 학점?", "전공은 말고 교양 몇 학점?", "전공과목 빼고 교양 몇 학점?", "전공 교과목 말고 교양 몇 학점?", "전공 학점 말고 교양은 몇 학점?", "전공 외에 교양은 몇 학점?", "전공을 제외하고 교양 몇 학점?",
            )),
            (both, ("전공이랑 교양 몇 학점씩 들어야 해?", "전공 학점 교양 학점 총 이수 학점", "졸업하려면 전공 교양 각각 몇 학점?", "교양몇 전공몇 채워야됨")),
            (total, (
                "졸업 이수 학점", "총 이수 학점", "총 학점이 몇이야?", "다 합쳐서 학점 몇이야?",
                # 졸업한다는 말이 바로 이어지면 자기 전공을 말한 것이다.
                "달빛학과 전공으로 졸업하려면 몇 학점 필요해?", "달빛학과 전공 졸업하려면 몇 학점 필요해?", "우리 전공 졸업학점 총 몇이야?",
                *(f"{all_of_it} 몇 학점 들어야 해?" for all_of_it in (
                    "총", "전체", "전부", "모두 합쳐서", "모두", "토탈", "누적", "싹 다", "합쳐서", "합해서", "통틀어", "다해서", "4년 동안", "4년간", "학교 마치려면", "학교를 다 마칠 때까지", "학위 받으려면", "학위를 따려면", "학사모 쓰려면",
                )),
            )),
        ):
            for question in questions:
                with self.subTest(question=question):
                    words = set(search_query(question).split())
                    self.assertLessEqual(titles, words)
                    self.assertTrue(((general | major | both) - titles - set(question.split())).isdisjoint(words))

    def test_credits_of_another_matter_are_not_searched_by_the_graduation_credits(self):
        for question in (
            *(f"{matter} 전공 몇 학점 들어야 해?" for matter in (
                "한 학기에", "4학년은", "여름에", "겨울에", "다음에", "이번에", "올해", "내년에", "최대", "초과로", "신청할 때", "남은", "2년 남았는데", "모자란", "부족한", "미달이면", "작년에 들었는데", "다 채웠는데", "안 되면", "안 돼서", "못 들어서",
                "인정되는", "반영되는", "면제되는", "쳐 주는", "쳐줘서", "쳐준", "전적대", "다른 과", "다른 학과", "다른 전공", "다른 학교", "다른 대학", "타과", "타 학과", "타전공", "타대", "재입학하면", "교환학생 가면", "학점은행제로", "교직 하려면", "교생 가려면",
                "대체 이수로", "대체과목으로", "대체 교과목으로", "대체하려면", "대체할 때", "대체해서", "어학 자격증으로", "연수 가면", "실험은", "실습은", "인턴 하려면", "캡스톤 하려면", "세미나는", "특강은", "논문 쓰려면", "시험 보려면", "학군단은", "군사학은",
                "선수과목", "자율전공은", "자유전공은", "복수학위는", "복수전공", "부전공", "제2전공", "편입생은", "유학생은", "장학금 받으려면", "국장 받으려면", "유지하려면", "평점 받으려면", "평균", "점수", "조기에 마치려면", "조졸하려면", "일찍 마치려면", "빨리 마치려면",
                "경고 받으면", "학고 받으면", "징계 받으면", "수료하려면", "정원", "인원", "배정받으려면", "정정할 때", "변경하려면", "취소하면", "바꾸면", "바꿔서", "포기하면", "사이버로", "비대면으로", "설계", "학비", "등록금", "대학원", "석사", "박사",
            )),
            *(f"전공 몇 학점까지 {verb}" for verb in ("들을 수 있어?", "신청해?", "수강해?", "가능해?", "돼?", "되나요?", "할 수 있어?")), "전공 몇 학점까지만 안내해?",
            *(f"전공 과목 {one} 몇 학점이야?" for one in ("하나에", "하나만", "하나당", "하나 들으면", "하나 듣는 데")), "전공 과목 몇 점 줘?", "전공 과목 몇 점을 줌", "전공 과목 몇 점이 줍니까", "전공 과목은 몇 점 주지?",
            "전공은 몇 학점짜리야?", "전공은 1학점당 얼마나 들어?", "전공 몇 학점에 몇 시수야?", "전공 과목마다 학점 차이가 얼마나 있어야 해?", "교양 몇 과목 들어야 해?", "전공 몇 개 들어야 돼?", "전공 몇 명이 들어?", "전공 몇 번 들어?", "전공 몇 년 들어?", "전공 몇가지 들어?",
            "일반선택 총 몇 학점 들어야 해?", "몇 학점 들어야 해?", "최소 이수 학점", "전공 학점 수업 뭐 있어?", "전공 학점 수강 방법",
            # 그 밖에 무엇이 필요한지 물은 말
            "전공 학점만 채우면 돼?", "교양 학점 채우면 돼?", "전공만 다 채우면 몇 학점이야?", "전공만 들으면 몇 학점이야?", "전공만 이수하면 몇 학점이야?", "교양만 하면 몇 학점이야?", *(f"총 이수 학점 {but} 뭐가 필요해?" for but in ("말고", "빼고", "외에", "제외하고")),
        ):
            with self.subTest(question=question):
                self.assertNotRegex(search_query(question), "의이수|기초교양|졸업학점")

    def test_applying_for_graduation_is_searched_by_the_review_of_the_school(self):
        for question in ("졸업 신청 해야 돼?", "졸업신청 방법", "졸업은 신청해야 하나요?", "졸업하려면 신청해야 돼?", "졸업 신청서 어디에 내?", "졸업 신청 언제 해?"):
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertIn("졸업사정", words)
                self.assertNotIn("졸업요건", words)
        for question in ("졸업 신청하려면 뭐가 필요해?", "졸업 앞두고 수강신청 어떻게 해?", "조기졸업 신청", "졸업유예 신청", "졸업증명서 신청", "신청 언제 해?"):
            with self.subTest(question=question):
                self.assertNotIn("졸업사정", search_query(question))

    def test_when_to_graduate_is_searched_by_the_name_the_rules_use(self):
        for name, questions in (
            ("학사학위취득유예", (
                "졸업 미루고 싶어", "졸업을 좀 늦추고 싶은데 어떻게 하죠", "졸업 연기 신청", "졸업 안 하고 한 학기 더 있고 싶어요", "졸업을 한 학기 뒤로 하려면 뭐 해야 돼?",
                "졸업유예하면 등록금 내?", "유학생이 졸업 미루면 돈 내요?", "졸업 또 미뤄도 돼?", "졸업을 좀 늦게 하는 방법은 없을까요?",
                "졸업을 한 학기만 늦추고 싶어", "졸업 1년 정도 미룰 수 있어?",
            )),
            ("재학연한", (
                "몇 년까지 학교 다닐 수 있어?", "학교는 최대 몇 년 다닐 수 있나요", "몇 학기 안에 졸업해야 해?", "졸업 못 하면 언제까지 학교 다닐 수 있어?", "유학생은 몇 년 안에 졸업해야 해요?",
                "복수전공하면 몇 학기까지 더 다닐 수 있어?", "언제까지 졸업해야 돼?", "언제까지는 꼭 졸업해야 하는 거예요?", "초과학기 몇 번까지 할 수 있어?", "석사 몇 년까지 버틸 수 있어?",
                "휴학 빼고 몇 년까지 다닐 수 있어?", "휴학 기간은 제외하고 몇 학기까지 다닐 수 있어?", "휴학생은 몇 년 안에 졸업해야 해?", "재학연한이 뭐야?", "재학 연한이 몇 년이야?",
                # 외국어 질문을 옮긴 말
                "최대 재적 기간", "최장 재학 가능 기간", "재학 가능 최대 기간", "유학생 학위 취득 최대 연한 연장", "재학 기간 연장", "석사 학위 취득 기한",
                "최대 이수 학기 수", "최대 이수 학위 과정 기간", "석사 학위 취득 기간", "유학생 학위 취득 최대 기간 연장",
            )),
            ("조기졸업", ("3년 만에 졸업하는 방법 있어?", "7학기 만에 졸업할 수 있어?", "외국인 학생도 일찍 졸업할 수 있어요?", "졸업을 빨리 하고 싶어")),
        ):
            for question in questions:
                with self.subTest(question=question):
                    words = search_query(question).split()
                    self.assertEqual(words.count(name), 1)
                    self.assertTrue({"졸업요건", "교과이수"}.isdisjoint(words))
        # 졸업하는 때가 아니라 다른 일의 기간이나 다른 것을 미루는 일을 물은 말
        for question in (
            "휴학은 몇 년까지 하고 졸업할 수 있어?", "교환학생은 몇 학기까지 다닐 수 있어?", "기숙사는 언제까지 다닐 수 있어?", "4년 만에 졸업하려면 뭐 해야 돼?",
            "졸업논문 미루면 어떻게 돼?", "졸업식 연기됐어?", "졸업까지 몇 학기 남았어?", "졸업논문 언제까지 내야 졸업해?", "졸업논문 늦게 내면 어떻게 돼?", "초과학기에 3학점만 들으면 등록금 얼마야?",
            *(f"{matter}은 몇 학기까지 다닐 수 있어?" for matter in ("학점교류", "계절수업", "생활관", "장학생", "현장실습", "인턴")),
            "휴학 최대 기간", "휴학은 최대 몇 년까지 할 수 있어?", "장학금 최대 기간", "도서 대출 최대 기간", "최대 등록 기간", "최대 등록 기한", "최대 기간이 얼마야?", "재학 기간에 군대 갈 수 있어?", "수강 가능 기간",
            "초과학기 등록금은 최대 얼마까지 내?", "초과학기에는 최대 몇 학점 들을 수 있어?",
            # 옮긴 말이 다른 일을 함께 적었으면 그 일을 물은 것이다.
            "학위 논문 제출 기간", "마이크로디그리 최대 이수 기간", "최대 등록 학기 등록금", "최대 이수 학점", "최대 등록 기간", "계절학기 최대 이수 학기 수",
            # 얼마나 오래까지인지가 아니라 얼마나 다녀야 하는지를 물은 말
            "이수 학기 수", "석사 과정 이수 기간",
        ):
            with self.subTest(question=question):
                self.assertNotRegex(search_query(question), "유예|재학연한|조기졸업")
        for question in ("조기 졸업 학위 취득 기간", "학위 취득 유예 기간"):
            with self.subTest(question=question):
                self.assertNotIn("재학연한", search_query(question))

    def test_how_long_one_may_stay_needs_the_normal_years_too(self):
        # 재학연한의 조는 「수업연한의 2배」라고만 적는다. 햇수를 답하려면 수업연한의 조도 함께 찾아야 한다.
        for question in (
            "몇 년까지 학교 다닐 수 있어?", "졸업하려면 몇 년까지 다닐 수 있어?", "몇 년 안에 졸업해야 해?", "편입생은 몇 년까지 다닐 수 있어?", "복수전공하면 몇 년까지 다닐 수 있어?",
            "유학생은 몇 년 안에 졸업해야 해?", "건축학전공은 몇 년까지 다닐 수 있어?", "몇 학기까지 다닐 수 있어?", "언제까지 학교 다닐 수 있어?", "초과학기 몇 번까지 할 수 있어?",
            "재학연한이 뭐야?", "재학 연한이 몇 년이야?",
        ):
            with self.subTest(question=question):
                self.assertEqual(search_query(question).split()[-2:], ["재학연한", "수업연한"])
        # 대학원의 재학연한은 햇수로 적혀 있고, 그 기간을 넘기면 어떻게 되는지는 다른 조에 있다.
        for question in (
            "석사는 몇 년까지 다닐 수 있어?", "대학원은 최대 몇 년 다닐 수 있어?", "박사 재학연한이 몇 년이야?",
            "재학연한 지나면 어떻게 돼?", "재학연한을 넘으면 제적돼?", "재학 연한이 지났는데 어떡해?", "재학연한 초과하면?",
        ):
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertEqual((words.count("재학연한"), words.count("수업연한")), (1, 0))

    def test_graduation_credits_written_without_a_space_are_kept(self):
        self.assertIn("졸업학점", search_query("졸업학점몇학점이에요? 별빛과임").split())
        self.assertEqual(search_query("졸업학점 몇이야?").split().count("졸업학점"), 1)

    def test_other_questions_keep_their_search_words(self):
        for question in (*OTHER, *(f"졸업하려면 {matter} 어떻게 해야 해?" for matter in OTHER_MATTERS)):
            with self.subTest(question=question):
                self.assertNotIn("졸업요건", search_query(question).split())

    def test_graduating_in_august_is_searched_by_the_word_the_rules_use(self):
        for question in ("8월에 졸업하려면 뭐가 필요해?", "여름 졸업 조건 알려줘", "코스모스 졸업하려면 뭐 해야 돼?"):
            with self.subTest(question=question):
                self.assertLessEqual({"졸업요건", "졸업학점", "수업연한", "후기졸업"}, set(search_query(question).split()))
        self.assertIn("후기졸업", search_query("8월에 졸업할 수 있어?"))
        for question in ("8월에 뭐 해?", "여름방학에 졸업논문 써도 돼?", "졸업하려면 뭐가 필요해?"):
            with self.subTest(question=question):
                self.assertNotIn("후기졸업", search_query(question))

    def test_a_foreign_student_is_searched_by_the_title_the_rules_use(self):
        for question in FOREIGN_STUDENT:
            with self.subTest(question=question):
                self.assertLessEqual({"외국인", "교과이수"}, set(search_query(question).split()))
        for question in NOT_FOREIGN_STUDENT:
            with self.subTest(question=question):
                self.assertNotIn("교과이수", search_query(question).split())

    def test_a_topic_the_foreign_search_words_lost_is_put_back(self):
        for question, words, topic in LOST:
            for written in (question, question.upper(), normalize("NFC", question), normalize("NFD", question)):
                with self.subTest(question=written):
                    self.assertEqual(keep_topic(written, words), f"{topic} {words}")
        for question, words in KEPT:
            with self.subTest(question=question):
                self.assertEqual(keep_topic(question, words), words)
        # 계절학기도 여기서 함께 되살린다.
        self.assertEqual(keep_topic("Do I get mileage points in the summer session?", "학점"), "비교과 마일리지 계절학기 학점")

    def test_finishing_a_second_major_is_not_about_graduating(self):
        for question in (
            "복수전공으로 졸업하려면 몇 학점 필요해?", "복수 전공 졸업하려면 뭐가 필요해?", "복전 졸업하기 위해 들을 학점", "부전공까지 해서 졸업하려면 몇 학점?",
            "복수전공 졸업요건", "제2전공 졸업 조건 알려줘", "복수전공하면 졸업요건이 달라져?", "복수전공생은 졸업하려면 몇 학점이야?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("졸업", search_query(question))
        for question in (
            "복수전공하고 졸업하면 학위가 두 개야?", "전공 다 듣고 졸업하려면 몇 학점?", "학부 전공 졸업하려면 몇 학점?", "복수전공하면 졸업학점 더 들어야 해?",
            "복수전공 포기하고 원래 전공만으로 졸업하려면 어떻게 해?",
        ):
            with self.subTest(question=question):
                self.assertIn("졸업", search_query(question))

    def test_each_line_of_a_photo_question_is_read_by_itself(self):
        self.assertEqual(search_query("졸업조건 알려줘\n달빛열람증").splitlines()[1], "달빛열람증")

    def test_a_long_run_of_small_words_is_read_at_once(self):
        for run in ("졸업", "졸업 ", "졸업  을 ", "졸업할 때 ", "평점 ", "교양 ", "학점이랑 ", "뭐", "해야 해 ", "들어야  ", "교수 상담 ", "요건 다  ", "졸업을 못  ", "학점은  다 ",
                    "졸업 안 하고 ", "졸업  신청", "몇  년  까지", "언제까지  졸업", "초과  학기 ", "3 년  만에 ", "전공  필수  ", "몇  학점 ", "졸업 학점 ",
                    "최대  재학  가능  ", "재학  가능  최대  ", "휴학  기간  ", "졸업을  한  학기  정도  ", "전공  과목만  따지면  ", "전공 F ", "학위 필수과목 ",
                    "전공  학점  ", "학점달빛공학", "학점 제 ", "학점되", "97  학번"):
            for tail in ("", "끝", "졸업"):
                with self.subTest(run=run, tail=tail):
                    started = perf_counter()
                    search_query(run * (20_000 // len(run)) + tail)
                    self.assertLess(perf_counter() - started, 2)
        for run in ("extra ", "extra  curricular a  ", "foreign  ", "foreign a  ", "advisor ", "meet ", "导师", "面谈", "留学生", "एडवाइज़र ", "को ", "अंतर", "कौन "):
            with self.subTest(run=run):
                started = perf_counter()
                keep_topic(run * (20_000 // len(run)), "학점")
                self.assertLess(perf_counter() - started, 2)


class FinishingTests(unittest.TestCase):
    """계절수업으로 남은 학점을 채우고 학교를 마칠 수 있는지 물은 말을 알아본다. 졸업이라는 말을 쓰지 않는 학생이 많다."""

    def test_finishing_is_seen_with_or_without_the_word(self):
        for question in (
            "계절학기로 채우면 졸업돼?", "겨울 계절 들으면 학위 나와?", "막학기인데 여름 계절로 마무리 돼요?", "마지막 학기 끝나고 계절 하나 들으면 되나요?",
            "초과학기 말고 계절로 돼?", "계절 신청하면 추가 등록 안 해도 되죠?", "계절 들어도 추가등록 해야 하나요?", "계절 들으면 추가 등록 필요 없어?", "계절 들으면 한 학기 더 안 해도 돼?", "학기를 또 다녀야 하나요 계절로 채우면?", "계절로 채우고 더 안 다녀도 되죠?", "가을에 학교 안 와도 돼?",
            "계절 들으면 다음 학기 등록 안 해도 돼?", "등록은 이미 여덟 번 했고 계절만 들으면 돼?", "내년에 다시 등록해야 해?", "여름 계절로 채우면 2학기 등록금 안 내도 되죠?", "계절로 채우면 등록금 또 내요?",
            "계절로 채워도 등록금을 다시 내요?",
            "계절 들으면 학교 다시 안 가도 되죠?", "여름에 채우고 학교 안 나가도 돼?", "계절로 채우고 학교 안 다닐래", "계절로 다 채우면 5학년 안 다녀도 돼?", "계절 듣고 다음 학기는 안 다니고 싶어",
            "2학점 비면 계절로 채워도 돼?", "이번 여름에 계절 들으면 끝나는 거야?", "겨울에 하나 채우면 바로 끝이야?", "계절로 3학점 메꾸면 이제 끝?", "여름에 두 과목 따면 다 끝나?",
            "교양 두 과목이 비어서 여름 계절 들으려고요 이러면 끝?", "3학점 모자란데 계절로 때우면 돼?", "남은 학점 겨울 계절로 털어도 돼?", "9학기째인데 계절 들으면 되나",
            "교필 하나 빠뜨렸는데 계절로 되나?", "3학점 펑크났는데 계절로 되나?", "3학점 덜 들었는데 여름 계절이면 돼?", "3학점 덜 땄는데 여름 계절이면 돼?", "전선 하나가 비는데 여름 계절이면 돼?", "남은 전필 하나 계절로 들어도 돼?", "계절 들으면 다음 학기 다닐 필요 없어?", "여름에 듣고 학교 올 필요 없지?", "계절로 채우고 학교 갈 필요 없는 거지?",
            "Is one winter class enough for my bachelor's?", "So a summer session means no 9th semester?", "I lack one course, will the summer session do?", "I am lacking 2 credits, is the summer session enough?", "Can I take my last two courses in the winter session?",
            "Never took a leave of absence and I am 3 credits short. Is the winter session enough?", "寒假学期修完就能离校吗？",
            "겨울 계절만 들으면 학사모 쓰는 거야?", "Is the summer session enough for my degree?", "Does the winter session get me a diploma?", "Can I join commencement after the summer session?", "Can I skip my senior year with summer sessions?",
            "It is my last semester, is the summer session enough?", "Will the summer session let me graduate?", "Do I need another semester after the winter session?", "I am short 3 credits, is the summer session enough?",
            "Two courses are still missing, will the winter session do?", "I am missing one course and feel lost, is the summer session enough?",
            "暑期学期修完可以毕业吗？", "修完季节学期还要再读一个学期吗？", "大四了，寒假学期补完就行吗？", "还差一门课，暑期学期可以吗？",
            "暑期學期修完可以畢業嗎？", "上暑期学期能不延毕吗？", "暑期学期修完能拿学位吗？", "最后一个学期了，暑期学期补完就行吗？",
            # 다음 학기에 등록하지 않아도 되는지 물었다. 등록금(学费)을 말해도 계절수업의 수강료를 물은 것이 아니다.
            "Do I still have to register for the fall semester after the summer session?", "Can I finish without enrolling next semester?", "Do I need to pay tuition for the spring semester after the winter session?",
            "Must I register for the autumn semester after the summer session?", "Can I avoid paying for the next semester by taking a summer class?",
            "暑期学期修一门课，是不是就不用再注册了？", "寒假学期修完还差的课，还要再交学费吗？", "寒假学期修完还要再报到吗？", "暑期学期修完，下学期还要注册吗？", "暑期学期修完，下个学期还要交学费吗？",
            "暑期学期修完，下学期还要报到吗？",
            "समर क्लास के बाद अगले सेमेस्टर में रजिस्ट्रेशन करना होगा?", "समर क्लास के बाद अगले सेमेस्टर की फीस देनी होगी?", "समर क्लास के बाद अगले सेमेस्टर की फ़ीस देनी होगी?",
            "समर क्लास से स्नातक हो जाऊँगा?", "समर क्लास से ग्रेजुएशन हो जाएगा?", "समर क्लास से उपाधि मिलेगी?", "मेरा आखिरी सेमेस्टर है, समर क्लास चलेगी?",
            "विंटर सेशन से डिग्री मिल जाएगी?", "समर क्लास के बाद एक और सेमेस्टर पढ़ना होगा?", "दो क्रेडिट बाकी हैं, समर क्लास चलेगी?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_paying_again_is_finishing_when_the_missing_credits_are_filled(self):
        for question in (
            "계절로 채우면 다음 학기 등록금 내야 돼?", "여름에 다 채웠는데 등록금 나와요?", "계절로 빈 거 메꾸면 등록금 끝?", "모자란 거 메웠는데 등록해야 하나요?", "겨울 계절로 학점 맞추면 9학기 등록금은요?", "계절로 두 과목 따면 등록금 굳는 거지?",
            "계절 듣고 끝내면 2학기 등록금 굳는 거 맞지?", "계절로 채워서 등록금 아끼는 거 돼?", "봄에 또 등록할 필요 없죠?", "3월에 다시 등록해서 다녀야 해?", "겨울에 계절 들으면 봄 학기 등록 할 필요 없어?", "계절 들으면 2학기에는 등록금 안 내도 되죠?",
            "If I do the summer session, do I need to pay tuition for a 9th semester?", "Will I need to enroll in the fall if I complete my credits in the summer session?", "If I pass one class in the winter session, do I register in spring?",
            "두 과목 남음 계절로 되나?", "계절로 모자란 거 때우면 등록금 끝?", "계절로 학점 딱 맞추면 등록 안 해도 돼?", "계절학기로 마무리하면 정규학기 등록 안 해도 돼?",
            "Does the summer session mean no more tuition?", "Can the winter session save me another tuition payment?", "Do I still have to register for fall after the summer session?", "Do I enroll in March if the winter session fills my credits?",
            "Does the summer session cover my last credits so there is no tuition?", "Is tuition over once the winter session covers three credits?", "Must I enroll again after making up two classes in the winter session?",
            "Does tuition stop after my last class in the winter session?", "暑期学期补完学分，开学要报到吗？", "समर सेशन में दो कोर्स कर लूँ तो फ़ीस भरनी होगी?",
            "上完季节学期还要交第九学期的学费吗？", "季节学期修满学分的话，下学期不注册也行吗？", "暑期学期补上的话，学费就不用交了吧？", "寒假学期学分修够了，还注册吗？",
            "विंटर सेशन कर लूँ तो नौवें सेमेस्टर की फीस देनी पड़ेगी?", "समर सेशन से क्रेडिट पूरे हों तो रजिस्ट्रेशन के बिना काम चलेगा?", "समर सेशन में एक कोर्स कर लूँ तो फीस देनी होगी?", "विंटर सेशन में दो कोर्स पास हो गए तो रजिस्ट्रेशन करना होगा?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_a_question_about_the_money_or_the_way_to_register_is_not_finishing(self):
        # 등록금과 수강료를 따로 내는지, 등록해야 들을 수 있는지를 물었다. 졸업 이야기를 붙이면 묻지 않은 것을 답한다.
        for question in (
            "계절학기 들으면 이번 학기 등록금이랑 따로 내야 해?", "계절학기 수강료는 정규 학기 등록금에 포함돼 있어요?", "계절학기 들으면 다음 학기 등록금 줄어드나요?", "여름 계절학기 수강료랑 2학기 등록금 같이 내면 돼요?",
            "다음 학기 등록 안 한 상태에서 겨울 계절학기 신청할 수 있어?", "2학기 등록금 안 내고 여름 계절학기만 들어도 돼?", "휴학하고 다음 학기 등록금 안 내도 계절학기는 들을 수 있지?", "다음 학기 등록 안 해도 여름 수업 들어?",
            "계절학기 등록 기간 놓쳤는데 다시 등록할 수 있어?", "계절학기 등록 이미 했는데 과목 바꿀 수 있어?", "계절학기등록 이미 했는데 과목 바꿀 수 있어?", "계절학기 등록 안 하면 자동으로 취소돼?", "자리가 다 채워졌는데 계절학기 등록 돼?",
            "정원 채우면 계절학기 등록 끝나?", "계절학기 끝나면 다음 학기 등록은 언제야?", "계절학기 등록 마무리하려면 뭐 해야 돼?", "초과학기생은 계절학기 수강료가 달라?",
            "When do I register after I finish the summer class?", "Do I pay extra tuition for the summer session?", "Do I have to complete registration to get credits for the summer session?", "How do I complete enrollment for summer credits?", "계절학기로 6학점 채우면 장학금 나와?", "上完季节学期以后怎么注册？", "समर कोर्स पूरा होने पर रजिस्ट्रेशन कब है?",
            "Do I have to register for the summer session before next semester starts?", "Do I need to pay the summer session fee together with next semester's tuition?", "Do I have to register for the spring semester before the winter session?",
            "Must I register for the fall semester to take the summer session?", "Do I need to pay for the spring semester first?", "Do I need to complete registration for the class online?", "Can I take the summer session without paying the fall semester tuition first?",
            "下学期注册之前可以上寒假季节学期吗？", "季节学期的费用是和下学期的学费一起交吗？", "季节学期选课以后还要再交学费吗？", "季节学期报名错过了，可以再注册一次吗？",
            "अगले सेमेस्टर की फीस कब देनी है? मैं समर सेशन ले रहा हूँ।", "समर सेशन की फीस अगले सेमेस्टर की फीस के साथ देनी होगी?", "अगले सेमेस्टर के रजिस्ट्रेशन से पहले विंटर सेशन ले सकते हैं?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))

    def test_another_matter_of_the_season_is_not_finishing(self):
        for question in (
            "계절학기 더 들을 수 있어?", "계절 학기 또 신청해도 돼?", "여름학기 더 들어도 돼?", "계절학기 신청 언제야?", "계절학기 몇 학점까지 돼?", "휴학 중에 계절학기 들을 수 있어?", "계절학기 언제 끝나?", "계절 수업은 몇 시에 끝나?",
            # 휴학한 학생이 처지를 말한 것이다.
            "학교 안 다니는데 계절학기 들을 수 있어?", "학교 안 다니고 있는데 계절 들어도 돼?", "이번 학기 안 다니고 계절만 들어도 돼?", "이번학기 안 다니고 계절만 들어도 돼?",
            # 처지를 덧붙였을 뿐 다른 일을 물었다.
            *(f"3학점 모자란데 계절학기 {matter}?" for matter in (
                "빼면 돌려받아", "수강료 있어", "수업료 있어", "한 과목에 얼마야", "최대로 들으면 돼", "최고로 들으면 돼", "언제부터야", "폐강되면 어떡해", "결석해도 돼", "등급은 어떻게 매겨",
                "하루에 몇 시간 해", "성적 언제 나와", "신청 취소돼", "바꾸면 돼", "과목 바꿔도 돼", "변경돼",
            )),
            "I am short 3 credits, how much is the tuition?", "I am short 3 credits, can I cancel a summer class?", "还差一门课，暑期学期能退课吗？", "दो क्रेडिट बाकी हैं, रिफंड मिलेगा?", "दो क्रेडिट बाकी हैं, फ़ीस कितनी है?",
            "막학기인데 계절학기 환불 돼?", "마지막 학기라 정신이 없네요. 계절학기 수강료 얼마예요?", "계절학기 등록금 안 내도 돼?", "여름학기 등록금 있어?", "暑期学期要交学费吗？", "Do I have to pay for the summer session?",
            *(f"막학기인데 계절학기 {matter}?" for matter in (
                "몇 번까지 빠져도 돼", "몇 시에 해", "몇 명부터 열려", "몇 분 해", "몇 주 해", "며칠 해", "몇 월에 해", "몇 일이나 해", "언제 열려", "어디서 신청해", "어느 건물이야", "어떤 과목 있어", "무슨 요일이야",
                "상대평가야", "상대 평가야", "절대평가야", "A+ 줘", "시험 봐", "온라인이야", "신청 우선권 있어", "정원 있어",
            )),
            "I'm in my last semester. When is the summer session?", "Last semester here - where do I sign up for the summer session?", "It is my final semester, and which classes open in summer?", "My last semester. Who teaches in summer?", "What is taught in summer? It is my last semester",
            "It is my last semester, how many classes can I take in summer?", "It is my last semester, how much is a summer class?", "It is my last semester, how long is the summer session?", "It is my last semester, how often do summer classes meet?",
            "It is my last semester, is the summer class online?", "It is my last semester, may I be absent from a summer class?", "It is my last semester, is attendance checked in summer?", "It is my last semester, did I miss the summer deadline?",
            "大四了，暑期学期什么时候开始？", "大四了，暑期学期什么时间上课？", "大四了，暑期学期的上课时间？", "大四了，暑期学期在哪报名？", "大四了，暑期学期能缺几次？", "大四了，暑期学期几点上课？", "大四了，暑期学期最多多少学分？", "大四了，暑期学期有网课吗？", "大四了，暑期学期能线上吗？",
            "학점이 모자란데 계절학기 출석 체크해?", "I am short 3 credits, can I get a refund for a summer class?", "I am short 3 credits, is summer tuition cheaper?", "I am short 3 credits, is there a fee?",
            "还差一门课，暑期学期收费吗？", "दो क्रेडिट बाकी हैं, समर क्लास की फीस लगती है?", "दो क्रेडिट बाकी हैं, समर क्लास की फ़ीस लगती है?",
            "暑期学期缺课会不及格吗？", "暑期学期缺勤会不及格吗？", "暑期学期缺席这门课会怎样？",
            "मेरा आखिरी सेमेस्टर है, समर क्लास कब है?", "मेरा आखिरी सेमेस्टर है, समर क्लास कहाँ है?", "मेरा आखिरी सेमेस्टर है, समर क्लास कहां है?", "मेरा आखिरी सेमेस्टर है, समर क्लास कौन पढ़ाता है?", "मेरा आखिरी सेमेस्टर है, समर में कितने क्रेडिट?", "मेरा आखिरी सेमेस्टर है, समर क्लास ऑनलाइन है?",
            "8학기째인데 계절학기 환불 돼?", "학점이 모자라서 그러는데 계절학기 몇 학점까지 돼?", "남은 과목이 있는데 계절학기 수강료 얼마야?", "한 과목 비는데 계절학기 출석 몇 번까지 빠져도 돼?",
            "When does the summer session start?", "I am short 3 credits, what is the refund?", "I am short 3 credits, what is the fee?", "暑期学期什么时候报名？", "还差一门课，暑期学期学费多少？", "समर क्लास कब शुरू होगी?", "दो क्रेडिट बाकी हैं, फीस कितनी है?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))

    def test_the_price_of_the_season_is_not_finishing(self):
        for question in (
            "3학점이 모자라서 계절학기로 채우려는데 등록금은 얼마예요?", "졸업까지 2학점 남았어요. 계절학기 등록금 얼마나 내요?", "8학기 다 다녔는데 계절로 채우려고요. 등록금 얼마예요?",
            "졸업반인데 여름학기 한 학점당 얼마예요", "I need 3 credits to graduate. How much is the summer tuition?", "HOW  MUCH do I pay to complete 3 credits in summer to graduate?",
            "差3学分毕业，暑期学期多少钱？", "差3学分毕业，暑期学期要交多少学费？", "差3学分毕业，暑期学期多少费？", "差3学分毕业，暑期学期学费多少？", "差3学分毕业，暑期学期学费是多少？", "差3学分毕业，暑期学期学费要多少？",
            "ग्रेजुएशन के लिए समर क्लास की कितनी फीस है?", "ग्रेजुएशन के लिए समर क्लास की कितनी फ़ीस है?", "ग्रेजुएशन के लिए समर क्लास के कितने पैसे?",
            "ग्रेजुएशन के लिए समर क्लास की फीस कितनी है?", "ग्रेजुएशन के लिए समर क्लास की फ़ीस कितनी है?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))

    def test_the_price_and_finishing_in_one_question_still_is(self):
        for question in (
            "3학점 모자라요. 계절로 채우면 9월에 학위 받나요? 그리고 등록금은 얼마예요?", "등록금은 얼마예요? 계절로 채우면 학위 받나요?", "계절로 3학점 채우면 졸업되는지랑 수강료 얼마인지 알려 주세요",
            "계절로 채우면 졸업 돼요 얼마예요", "계절로 채우면 졸업된다는데 얼마예요", "계절로 채우면 졸업될지, 얼마일지", "계절로 채우면 졸업됨 얼마임", "계절로 채우면 졸업이 가능한지와 얼마인지", "계절로 채우면 졸업도 할 수 있고 얼마인지", "계절로 채우면 졸업은 되고 얼마인지",
            "Do I get my degree if I finish 3 credits in summer? How much is it?", "How much is summer tuition and can I graduate after it", "How much is it and could I still graduate", "how much is it, WILL  I  graduate",
            "暑期学期修完能拿学位吗？多少钱？", "暑期学期多少钱，修完能不能毕业", "暑期学期多少钱，修完可以毕业", "暑期学期多少钱，毕业吗", "暑期学期多少钱，能按时毕业",
            "समर में क्रेडिट पूरे करूँ तो डिग्री मिलेगी? फीस कितनी है?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_the_price_in_another_sentence_does_not_hide_the_question(self):
        for mark in (".", "!", "\n", "。", "！", "।"):
            with self.subTest(mark=mark):
                self.assertTrue(asks_to_finish(f"등록금이 얼마인지 궁금해요{mark} 계절로 채우면 학위 받나요?"))

    def test_the_price_of_the_next_semester_still_is(self):
        for question in (
            "계절로 채우면 다음 학기 등록금 얼마예요?", "계절로 채우면 추가학기 등록금 얼마예요?", "계절로 채우면 초과 학기 등록금 얼마예요?", "계절로 채우면 9학기 등록금 얼마예요?", "계절로 채우면 11학기 등록금 얼마예요?",
            "How much is the next semester if I complete 3 credits in summer to graduate?", "If I finish 3 credits in summer, how much tuition do I pay for another semester?",
            "How much is a 9th semester if I graduate in summer?", "How much is the NINTH semester if I graduate in summer?",
            "暑期学期修完就毕业，下学期学费多少？", "暑期学期修完就毕业，下个学期多少钱？", "暑期学期修完就毕业，第九学期多少钱？", "暑期学期修完就毕业，第9个学期多少钱？",
            "समर में पूरा करके ग्रेजुएट हो जाऊँ तो अगले सेमेस्टर की फीस कितनी है?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_a_long_run_of_small_words_is_read_at_once(self):
        for run in ("얼마 졸업 ", "얼마? 졸업? ", "多少钱 可以 ", "how  much ", "फीस  कितनी  ", "अगले  ", "학기  ", "계절 학기  ", "학교  ", "학교 안 ", "등록  을  ", "다시  한  번  더  ", "학점 ", "과목 비", "남은  3  ", "몇  학점  ", "9 ", "short a ", "one  more  ", "course  is  still  ", "再", "差", "एक  ", "क्रेडिट "):
            for tail in ("", "끝"):
                with self.subTest(run=run, tail=tail):
                    started = perf_counter()
                    asks_to_finish(run * (20_000 // len(run)) + tail)
                    self.assertLess(perf_counter() - started, 2)


class AnotherSeasonMatterTests(unittest.TestCase):
    """계절수업의 돈, 때, 과목을 물은 질문을 고르는지 확인한다."""

    def test_the_money_the_time_and_the_courses_are_another_matter(self):
        for question in (
            "졸업반인데 계절학기 취소하면 얼마나 환불돼?", "막학기인데 계절에 무슨 과목 열려?", "3학점 모자란데 계절학기는 언제 시작해?", "졸업 전 계절은 몇 학점까지 들어?",
            "fictional: how much is the summer class?", "虚构：暑假的课什么时候开始？", "काल्पनिक: समर क्लास कब शुरू होगी?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_another_season_matter(question))

    def test_graduating_or_registering_again_is_not(self):
        for question in (
            "계절학기로 3학점 채우면 졸업돼?", "여름에 채우면 9학기 등록은 언제 해요?", "계절로 다 채우면 등록금은 얼마 내요?", "계절로 채우면 졸업되나요? 얼마예요?",
            "fictional: can I graduate after the summer class?", "fictional: when do I register again?", "虚构：什么时候再注册？", "काल्पनिक: रजिस्ट्रेशन कब होगा?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_another_season_matter(question))


class StaysShortTests(unittest.TestCase):
    """계절수업을 듣고도 졸업할 학점이 모자란다고 말한 질문을 알아본다. 이 학생은 졸업하지 못하고 다음 학기에 등록해야 한다."""

    def test_a_student_who_stays_short_is_seen(self):
        for question in (
            # 하면서 붙이는 말: 들어도, 해도, 채워도, 메꿔도, 따도, 다녀도, 끝나도, 하더라도, 땡겨도, 들었는데도, 듣고도, 듣고 나도, 계절로는, 계절만으론
            "계절 들어도 3학점 모자라요", "계절수업까지 해도 전공 하나가 남아요", "여름 계절로 채워도 2학점이 비는데요", "겨울 계절로 메꿔도 학점이 부족해", "여름에 따도 1학점이 미달이야",
            "계절학기 다녀도 그건 못 채워요", "계절학기 끝나도 학점이 모잘라", "계절수업을 이수하더라도 1과목이 빕니다", "겨울계절까지 땡겨도 4학점이 빵꾸야", "여름 계절 들었는데도 아직 2학점 모자라",
            "여름 계절 듣고도 4학점이 모자라는데요", "썸머 듣고 나도 두 과목 덜 채워져", "윈터 듣고 나서도 전필이 비네요", "방학 때 듣고 나면 하나 남는데", "계절수업으로도 다 못 메꾸면?", "계절학기로는 부족해요",
            "계절학기만으론 모자랄 것 같아", "계절 들어도 구멍이 하나 있어", "계절 들어도 전선 하나 남음", "계절 들어도 교양이 하나 남았어", "계절 들어도 과목 하나 비어", "계절 들어도 학점이 비면?", "계절 들어도 학점 안 채워지면?",
            "계절 들어도 학점 비지?", "계절 들어도 못 메워", "계절 들어도 덜 메꿔져", "계절 들어도 못 메우면?", "계절 들어도 교필이 남는데", "계절 들어도 전필이 남는데", "계절 들어도 전공이 남는데",
            "계절 들어도 교양이 남는데", "계절 들어도 전선이 남는데", "계절 들어도 두 개가 남는데",
            # 듣는 학점과 남는 학점을 말했다.
            "8학점 부족한데 계절 6학점 들으면 2학점 남는데", "계절 6학점 들으면 2학점은 남는데", "여름에 채우면 1학점 모자라", "겨울에 하면 1과목이 부족해", "여름에 따면 1학점이 남아", "여름에 들으면 2학점 비는데",
            "Even after a summer class I'll still be 4 credits short.", "With the winter class I would still need two more courses.", "The season class still leaves 2 credits missing.",
            "I'd still be 3 credits short after the summer session.", "One course is still missing with the winter class.", "The winter session won't be enough.", "The summer session won’t cover it.", "The summer class will not cover all my credits.",
            "After the summer session I still have two courses left.", "After the summer session I still lack one course.", "After the summer session one course still remains.", "I will still be short 3 credits after the season class.",
            "上完暑期季节学期还差5学分", "上完暑期课还差5学分", "就算上了寒假学期，也不够毕业学分", "上完暑假的课，仍缺一门课", "上完季节学期还剩一门课", "上完季节学期学分还不足", "光靠季节学期补不齐", "寒假学期修不满", "光靠季节学期凑不够", "季节学期修不完",
            "समर सेशन के बाद भी 5 क्रेडिट कम रहेंगे।", "विंटर सेशन लेने पर भी एक कोर्स बाकी है।", "सीज़न क्लास लेकर भी क्रेडिट बच जाएँगे।", "सीजन क्लास करके भी कोर्स बाक़ी है", "मौसमी क्लास के बावजूद 2 क्रेडिट शेष हैं।", "समर क्लास कर भी लें तो 2 क्रेडिट कम हैं।",
        ):
            with self.subTest(question=question):
                self.assertTrue(stays_short(question))
                self.assertTrue(asks_to_finish(question))  # 「졸업」이라고 하지 않아도 졸업할 학점을 말한 것이다.

    def test_a_student_who_can_fill_them_or_says_something_else_is_not(self):
        for question in (
            # 지금 모자란 것을 계절수업으로 채운다.
            "이번 학기 다 들어도 3학점 모자라서 계절로 채우려고요", "계절로 모자란 거 채우면 졸업돼?", "계절수업으로 부족한 학점을 채워도 돼?", "계절학기로도 부족한 3학점 채울 수 있어?", "계절학기로도 못 채운 과목 재수강돼?",
            "2학점 모자란데 여름 계절 들으면 졸업돼?", "여름에 들으면 부족한 2학점 채워져?", "겨울에 채우면 남은 학점 없지?",
            # 이미 들었고, 계절수업을 또 들어 마저 채우려고 한다.
            "작년 여름 계절 들었는데도 아직 2학점 모자라요. 이번 겨울에 또 들으면 졸업되나요?", "계절 들어도 2학점 모자라요. 한 번 더 들으면 돼요?", "계절 들었는데도 2학점 모자라요. 겨울 계절이면 될까요?", "계절로 채워도 하나 비는데 또 채우면 끝?",
            "I took a summer class but I'm still 2 credits short. If I take another one, can I graduate?", "The summer session still left me 2 credits short. Is the winter session enough?",
            "The winter session still left me 2 credits short. Is the summer enough?", "The winter class still left me 2 credits short. Will the next season do?",
            "上了季节学期还差2学分，寒假再上一门就行吗？", "上了季节学期还差2学分，寒假能补上吗？", "上了季节学期还差2学分，暑期能补上吗？", "上了暑期课还差2学分，季节学期能补上吗？", "上了暑期课还差2学分，再修一门就行吗？", "समर क्लास के बाद भी 2 क्रेडिट कम हैं, विंटर सेशन से पूरे हो जाएँगे?",
            "विंटर क्लास के बाद भी 2 क्रेडिट कम हैं, समर में पूरे होंगे?", "समर क्लास के बाद भी 2 क्रेडिट कम हैं, अगली सीज़न क्लास से पूरे होंगे?", "समर क्लास के बाद भी 2 क्रेडिट कम हैं, अगली सीजन क्लास से पूरे होंगे?",
            "समर क्लास के बाद भी 2 क्रेडिट कम हैं, मौसमी क्लास से पूरे होंगे?",
            # 학점이 아닌 것이 모자라거나 남는다고 했다.
            "계절학기 신청해도 자리가 모자라면 어떡해?", "계절학기 들어도 정원을 못 채우면 폐강돼?", "계절학기 해도 인원이 부족하면?", "계절 들어도 시간이 모자라?", "계절 들어도 평점이 모자라면?", "계절 들어도 성적이 부족하면?",
            "계절 들어도 점수가 모자라면?", "계절 들어도 출석이 모자라면?", "계절학기를 들어도 기숙사에 남아 있을 수 있어?", "계절학기 들어도 과목 비용은 같아?", "暑期学期还缺人吗？", "暑期学期还缺席过一次", "暑期学期还缺课怎么办", "暑期学期还缺勤会怎样", "上完季节学期还不够时间写论文",
            "Do I still need to register after the summer session?", "After the summer session, do I still need another semester?", "After the summer session, do I still need a ninth semester?", "After the summer session, do I still need one more semester?",
            "After the summer session, do I still need extra semesters?", "Is the summer session enough?", "I am still at school after the winter session",
            "계절학기 몇 학점까지 돼?", "계절로 채우면 졸업돼?", "समर क्लास के बाद क्या होगा?",
        ):
            with self.subTest(question=question):
                self.assertFalse(stays_short(question))

    def test_a_long_run_of_small_words_is_read_at_once(self):
        for run in ("계절 ", "계절 들어도 ", "여름 하고 나면 ", "계절로 ", "계절 들으면 3학점 ", "summer still ", "still short with ", "季节还", "समर बाद भी "):
            with self.subTest(run=run):
                started = perf_counter()
                stays_short(run * (20_000 // len(run)))
                self.assertLess(perf_counter() - started, 2)


class LacksMoreThanTests(unittest.TestCase):
    """모자란 학점이 계절수업 한 번에 딸 수 있는 학점보다 많다고 말한 질문을 알아본다. 여기서는 한 번에 9학점까지라고 지어낸다."""

    def test_a_student_who_lacks_more_is_seen(self):
        for question in (
            "12학점 모자라요", "12학점이 모잘라", "12학점 부족해요", "12학점 남았는데", "12학점 남은 상태", "12학점이 남는데", "12학점이 남아", "12학점 남음", "12학점 비어요", "12학점 비었어", "12학점 비네", "12학점 비는데",
            "12학점 미달이야", "12학점 빵꾸", "12학점 펑꾸", "12학점 펑크났어", "12학점 구멍이야", "12학점 못 채웠어", "12학점 덜 채웠어", "12학점 덜 들었어", "12학점 덜 들은 상태", "12학점 덜 땄어", "12학점 덜 딴 상태",
            "12학점 더 들어야 돼", "12학점 더 따야 돼", "12학점 더 채워야 돼", "12학점 더 필요해", "12학점 더 이수해야 돼", "12학점 더 있어야 돼", "10학점 모자라요", "49 학점 모자라요",
            "모자란 게 12학점이야", "모자라는 게 12학점이야", "부족한 게 12학점이야", "남은 게 12학점이야", "비는 게 12학점이야", "빠진 게 12학점이야", "못 채운 게 12학점이야", "나머지가 12학점이야", "졸업까지 12학점이야",
            "모자란 학점 12", "부족한 학점이 12야", "남은 학점은 12야", "남은학점12인데", "확인했더니 -12학점이래",
            "I'm 12 credits short", "12 credits left", "12 credits are missing", "12 credits remain", "I'm 12 credits away from it", "I'm 12 credits behind", "12 credits to go", "12 major elective credits short", "1 credit no, 12 credit short",
            "I'm 12 short", "12 more credits", "12 remaining credits", "12 missing credits", "12 extra credits", "12 additional credits", "12 more major credits", "12 MORE CREDITS",
            "short 12 credits", "short by 12 credits", "short by about 12 credits", "missing 12 credits", "I lack 12 credits", "lacking 12 credits", "the remaining 12 credits", "I still need 12 credits", "I need another 12 credits", "missing about 12 major credits",
            "差12个学分", "缺12学分", "欠12学分", "剩12学分", "还需12学分", "还得12学分", "还要12学分", "12个学分没修", "12学分没拿", "12学分没补", "12学分没上", "12学分未修", "12学分未拿", "12学分未完成", "12学分不够",
            "12 क्रेडिट कम हैं", "12 क्रेडिट बाकी हैं", "12 क्रेडिट बाक़ी हैं", "12 क्रेडिट बचे हैं", "12 क्रेडिट शेष हैं", "12 और क्रेडिट चाहिए", "12 क्रेडिट छूट गए", "बचे 12 क्रेडिट", "बाकी 12 क्रेडिट", "बाक़ी 12 क्रेडिट", "शेष 12 क्रेडिट",
            "12학점이 빠져요", "12학점 빠졌어", "12학점 빠진 상태", "12학점이 빠지는데",
            # 학점이 앞에 있다.
            "학점 12개 모자라요", "학점 12개가 모자라", "학점이 12 부족해", "학점은 12개 남았는데", "학점 12개 정도 비어요", "학점 12쯤 남음", "학점 12개나 못 채웠어", "학점 12개는 더 들어야 돼",
            # 졸업학점과 지금까지 들은 학점을 말하면 그 차이만큼 모자란 것이다.
            "130학점 중에 118학점밖에 안 돼요", "지금 118학점이고 130학점이 졸업이야", "101학점에서 169학점까지", "I have 118 out of 130 credits", "已修118学分，毕业要130学分", "130 में से 118 क्रेडिट",
            # 따로 말한 학점이 모자란 학점보다 앞에 있다.
            "이번 학기 18학점 듣고도 12학점이 모자라요", "이번 학기에 다 들었는데 12학점 부족해",
        ):
            with self.subTest(question=question):
                self.assertTrue(lacks_more_than(question, 9))

    def test_a_student_who_can_fill_them_or_says_something_else_is_not(self):
        for question in (
            "9학점 모자라요", "3학점 부족해요", "남은 게 9학점이야", "I'm 9 credits short", "missing 9 credits", "差9个学分", "9 क्रेडिट कम हैं", "130학점 중에 121학점 들었어요", "I have 124 out of 130 credits",
            # 이미 들은 학점이다.
            "15학점 들었는데 부족해?", "15학점 듣는데 모자라?", "15학점 들은 걸로 모자라?", "18학점 듣고도 2학점이 비네", "15학점 땄는데 모자라요", "15학점 이수했는데 부족해", "15학점 채웠는데 모자라?", "15학점 채우고도 부족해?",
            "열두 학점 들었는데 부족해?", "학점 12개 들었는데 부족해?",
            # 말로 적은 숫자도 두 번에 나눠 듣는지 본다.
            "열두 학점 모자란데 여덟 학점은 듣고",
            # 졸업학점과 평점, 다른 숫자다.
            "학점 3.12 모자라?", "학점 12.5 부족해", "사이십 학점 모자라", "이 학점 모자라면 어떡해?",
            "130학점 모자라면 졸업 못 해?", "60학점 남았어", "평균 3.12학점인데 부족한 걸 채우면", "졸업까지 12학기야?", "졸업까지 한 학기 12학점씩 들을래", "남은 시간 12학점", "남은 기간이 12학점", "남은 학점 125", "2099-12학점", "학점은 130, 118, 125", "번호는 1118, 2130", "번호는 1182, 1301", "1,130원과 1,118원", "130,000원과 118,000원", "졸업 130학점",
            # 두 번에 나눠 듣는다.
            "12학점 모자란데 여름이랑 겨울 다 들으면", "12학점 모자란데 겨울 듣고 여름도 들으면", "12학점 모자란데 하계 동계 다 들으면", "12학점 모자란데 동계 하계 다 들으면", "12학점 모자란데 썸머 윈터 다 들으면", "12학점 모자란데 윈터 썸머 다 들으면",
            "12학점 모자란데 계절을 두 번 들으면", "12학점 모자란데 방학 세 번 들으면", "12학점 모자란데 계절 2번 들으면", "12학점 모자란데 계절 3번 들으면",
            "12 credits short: summer and winter", "12 credits short: winter and summer", "12 credits short, can I take it twice?", "12 credits short: two seasons", "12 credits short: two sessions", "12 credits short: two summers", "12 credits short: two winters",
            "差12学分，暑假和寒假都上", "差12学分，寒假和暑假都上", "差12学分，夏季和冬季都上", "差12学分，冬季和夏季都上", "差12学分，上两次季节学期", "差12学分，上两个假期学期", "差12学分，上两个学期",
            "12 क्रेडिट कम हैं, समर और विंटर दोनों", "12 क्रेडिट कम हैं, विंटर और समर दोनों", "12 क्रेडिट कम हैं, दो बार लूँ?", "12 क्रेडिट कम हैं, दो सीज़न", "12 क्रेडिट कम हैं, दो सीजन",
            # 얼마는 정규학기에 먼저 듣는다.
            "12학점 모자란데 8학점은 듣고", "12학점 모자란데 8학점을 따고", "12학점 모자란데 8학점만 채우고", "12학점 모자란데 8학점 정도 하고", "12학점 모자란데 8학점 이수하고", "12학점 모자란데 일부는 정규학기, 나머지는 계절",
            "12학점 남았는데 이번 학기 수강 중", "12학점 남았는데 이번 학기에 듣는 게 있어", "12 credits left, the rest in winter", "12 credits left, the others in winter", "12 credits left, the other in winter", "12 credits left, some this semester", "12 credits left, some this term",
            "差12学分，剩下的寒假修", "差12学分，其余寒假修", "差12学分，余下的寒假修", "差12学分，这学期修一些", "差12学分，本学期修一些", "12 क्रेडिट कम हैं, कुछ इस सेमेस्टर में", "12 क्रेडिट कम हैं, बाकी विंटर में",
            "계절학기 몇 학점까지 돼?", "How many credits can I take?",
        ):
            with self.subTest(question=question):
                self.assertFalse(lacks_more_than(question, 9))

    def test_credits_written_in_words_are_read(self):
        ones = (("", "일", "이", "삼", "사", "오", "육", "칠", "팔", "구"), ("", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉"))
        tens = (("", "십", "이십", "삼십", "사십"), ("", "열", "스물", "서른", "마흔"))
        words = [(ten + one, 10 * i + j) for names, digits in zip(tens, ones) for i, ten in enumerate(names) for j, one in enumerate(digits) if ten + one]
        for word, credits in (*words, ("스무", 20), ("열 두", 12), ("이십 일", 21)):
            for question in (f"{word} 학점 모자라요", f"졸업까지 {word}학점 남음", f"학점 {word}개 부족한데"):
                with self.subTest(question=question):
                    self.assertTrue(lacks_more_than(question, credits - 1))
                    self.assertFalse(lacks_more_than(question, credits))

    def test_what_is_said_before_the_credits_does_not_hide_them(self):
        for question in ("이번 학기에 다 듣고도 12학점 모자라요", "8학점은 듣고 이제 12학점 남았어", "This semester is over and I'm 12 credits short", "这学期结束了，还差12学分", "इस सेमेस्टर के बाद 12 क्रेडिट कम हैं", "12학점 모자란데 나머지 12학점은 어떡해", "差12学分，剩下的12学分怎么办", "12 क्रेडिट कम हैं, बाकी हैं", "12 क्रेडिट कम हैं, बाकी 12 का क्या?", "12 क्रेडिट कम हैं, बाकी रह गए"):
            with self.subTest(question=question):
                self.assertTrue(lacks_more_than(question, 9))

    def test_the_most_a_season_gives_is_told_by_the_caller(self):
        self.assertTrue(lacks_more_than("7학점 모자라요", 6))
        self.assertFalse(lacks_more_than("7학점 모자라요", 7))
        self.assertFalse(lacks_more_than("12학점 모자라요", 20))

    def test_a_long_run_of_small_words_is_read_at_once(self):
        for run in (
            "12", "12학점", "학점  12  개  ", "열  두  ", "열 ", "이십", "12  학점  ", "12학점 가", "모자란 ", "모자란 학점  ", "못  채운  ", "12 credits ", "12  credit  credits  ", "12 a b ", "12  more  major  ", "short  by  ", "still  need  a  ", "差", "还  需", "12学分", "12  और  ", "12 क्रेडिट ", "बचे  12  ",
            "130 ", "여름 ", "겨울 여름 ", "계절 ", "summer ", "winter summer ", "暑", "寒暑", "समर ", "विंटर समर ", "12학점 모자란데 8  학점  ", "이번  학기  ",
        ):
            for tail in ("", "끝"):
                with self.subTest(run=run, tail=tail):
                    started = perf_counter()
                    lacks_more_than(run * (20_000 // len(run)) + tail, 9)
                    self.assertLess(perf_counter() - started, 2)


class SemestersLeftTests(unittest.TestCase):
    """졸업에 필요한 학기를 아직 다 등록하지 않은 학생의 질문을 알아본다. 이 학생은 학점을 다 채워도 바로 졸업하지 못한다."""

    def found(self, question, words=""):
        """질문에 함께 가는 조문을 이어 붙인다. 외국어 질문은 한국어 검색어로 찾는다."""

        retrieval = build_regulations_retrieval([{
            "source": SEASON_RULES, "document_title": "가상 별빛 학사운영 규정", "effective_date": date(2099, 4, 5),
            "source_url": "https://example.invalid/regulations/starlight",
        }]).chat_retrieval
        asked = keep_topic(question, words) if words else question
        return " ".join(citation["snippet"] for citation in retrieval.build_result(asked, None, relaxed=True)["citations"])

    def test_a_student_with_semesters_left_is_seen(self):
        for question in (
            "7학기째인데 계절로 채우면 졸업돼?", "5학기 마쳤어", "2학기째야", "4학년 1학기인데 졸업돼?", "지금 4-1이야", "3-2 다녀", "5학년 1학기야",
            "3학년인데 졸업돼?", "3학년이고 다 채웠어", "2학년 2학기인데 돼?", "3학년인 학생", "2학년이에요", "3학년예요", "3학년입니다", "3학년임", "1학년생", "3학년 재학 중", "2학년 다니는 중",
            "3학년까지 다니고 졸업돼?", "3학년만 마치고 바로 졸업돼?", "3학년 끝나고 졸업돼?", "3학년 끝내고 졸업돼?", "3학년만 하고 졸업돼?",
            "3년 만에 졸업돼?", "3년 반 만에 졸업돼?", "7학기 만에 졸업돼?", "일찍 졸업할래", "빨리 졸업할래", "앞당겨 졸업할래", "졸업을 일찍 하고 싶어", "졸업 좀 앞당길래", "조기졸업돼?", "조기 졸업돼?",
            "먼저 졸업돼?", "미리 졸업돼?", "졸업 먼저 할래", "졸업을 당겨 볼래", "졸업 시기를 앞당길래", "졸업 시기 좀 당길래",
            "한 학기 일찍 끝낼래", "한 학기 빨리 끝낼래", "한 학기 먼저 끝낼래", "두 학기 덜 다닐래", "1학기 앞당길래", "한 학기를 당겨 끝낼래", "졸업을 한 학기 당기고 싶어", "한 학기 줄일래",
            "건축학전공 4학년이야", "건축과 8학기째야", "건축 전공 9학기야", "8학기 등록 안 해도 돼?", "8학기 안 다녀도 돼?", "10학기를 다 안 채워도 돼?", "팔학기 덜 채웠어", "막학기 안 하고 끝낼래",
            "마지막 학기 못 다녔어", "마지막 학기 없이 돼?", "마지막 학기는 건너뛸래", "남은 학기 빼고 다 했어", "남은 학기 스킵할래", "4학년 안 다니고 돼?", "5학년 안 다녀도 돼?",
            "한 학기 더 남았어", "두 학기가 남는데", "세 학기 남은 학생", "1학기 남았어", "학기가 아직 남았어", "학기가 남은 학생", "학기 더 남은 사람", "학기가 남은 상태",
            "I am in my 7th semester", "a sixth-semester student", "my fifth semester", "I'm a third-year student", "I am in my second year", "I'm a freshman", "I'm a sophomore", "I'm a junior",
            "Can I finish early?", "a year earlier than usual", "ahead of schedule", "graduate in three years", "graduate in 3.5 years",
            "without an 8th semester", "skip my senior year", "skipping the final semester", "I have two semesters left", "semesters still remaining", "one semester to go",
            "我现在第七个学期", "我是第6学期", "我大三", "大四上学期", "我是三年级", "想提前毕业", "能提早毕业吗", "想早点毕业", "不上大四可以吗", "没读第八个学期", "跳过最后一个学期",
            "मैं सातवें सेमेस्टर में हूँ", "मैं 7वें सेमेस्टर में हूँ", "मैं तीसरे साल में हूँ", "मैं दूसरे वर्ष का छात्र हूँ", "जल्दी ग्रेजुएट", "समय से पहले डिग्री",
        ):
            with self.subTest(question=question):
                self.assertTrue(has_semesters_left(question))

    def test_a_student_who_took_them_all_or_says_something_else_is_not(self):
        for question in (
            "건축학전공 5학년이고 10학기째인데 11학기째는 등록 안 해도 돼?", "12학기째 다녀", "13학기 다녔어", "第十三个学期", "第13个学期", "मैं 13वें सेमेस्टर में हूँ",
            "8학기 다 다녔는데 졸업돼?", "9학기째야", "10학기 다녔어", "막학기야", "마지막 학기 마쳤어", "4학년이야", "4학년 2학기야", "4-2야", "한 학기 더 다녀야 돼?", "한 학기 더 안 다녀도 돼?",
            # 「1학기」, 「2학기」는 봄 학기와 가을 학기다. 전화번호와 학년도에 든 숫자도 아니다.
            "올해 1학기에 복학했어", "2학기 끝나고 계절 들을래", "2099-1학기에 졸업해", "010-0003-1000으로 알려 줘", "14-1번 버스",
            # 지금 몇 학년인지 말한 것이 아니다.
            "1학년 교양이 비어", "2학년 마치고 군대 갔다가 복학했어", "3학년 때 휴학했어", "2학년 과목 재수강하면 졸업돼?", "1학년 이후로 안 들었어", "3학년 이수 과목", "2학년까지 다니고 휴학했어", "4학년 1학기 때 들었어",
            # 돌아오거나 편입한 뒤에 다닌 학기만 말했다.
            "복학하고 3학기 다녔어", "복학한 지 4학기 지났어", "복학하고 2학기째야", "편입해서 4학기 다녔어", "전역하고 3학기째야", "휴학을 3학기 했어", "3학기 휴학했어",
            "건축공학전공 4학년이야", "건축학과 말고 다른 과 4학년이야", "건축학전공 아닌 4학년이야", "초과학기 안 다닐래", "8학기 안에 끝낼래", "마지막 학기 못 들은 과목", "마지막 학기 남은 3학점", "이번 학기 먼저 끝낼래", "이번 학기 덜 들은 학점",
            "졸업까지 2학점 남았어", "졸업 시기는 언제야?", "계절학기로 채우면 졸업돼?",
            "my last semester", "I finished eight semesters", "my 8th semester", "I missed a first-year course", "a junior course", "without an extra semester", "do I need another semester",
            "我最后一个学期", "我大四", "第八个学期", "大三的课没过", "大二的时候休学", "再读一个学期吗", "मेरा आखिरी सेमेस्टर है", "मैं आठवें सेमेस्टर में हूँ", "पहले साल का कोर्स", "एक और सेमेस्टर",
        ):
            with self.subTest(question=question):
                self.assertFalse(has_semesters_left(question))

    def test_the_paragraph_that_counts_the_semesters_goes_along(self):
        # 졸업사정의 조는 길어서 두 조각이 된다. 「여부」를 함께 말하면 심사할 것을 늘어놓은 둘째 조각이 먼저 나오는데, 학기 수는 첫 조각에만 있다.
        # 졸업요건을 말한 질문에는 이 조를 보내지 않지만, 등록할 학기가 남은 학생이 계절학기를 물었을 때는 보낸다.
        for question, words in (
            ("77학기 중에 7학기째인데 계절학기로 학점 채우면 졸업돼?", ""), ("3학년인데 계절로 별빛 학점 다 채우면 졸업할 수 있어?", ""), ("2학년인데 계절학기로 졸업요건 다 채우면 졸업돼?", ""),
            ("I'm in my 7th semester. Can I graduate after the summer session?", "여름학기 졸업 가능 여부"), ("我大三，暑期学期把学分修满就能毕业吗？", "졸업 요건"),
            ("मैं छठे सेमेस्टर में हूँ। समर सेशन के बाद क्या मैं ग्रेजुएट हो सकता हूँ?", "졸업 가능 여부"),
        ):
            with self.subTest(question=question):
                self.assertIn("77학기 이상 등록을 필한", self.found(question, words))
        for question in ("8학기 다 다녔는데 계절학기로 학점 채우면 졸업돼?", "7학기째인데 계절학기 몇 학점까지 들어?", "7학기째인데 졸업하려면 뭐가 필요해?"):
            with self.subTest(question=question):
                self.assertNotIn("졸업사정", search_query(question))

    def test_the_grade_average_goes_along_when_they_ask_to_graduate_early(self):
        for question, words in (
            ("조기졸업하고 싶은데 계절학기로 학점만 다 따면 되나요?", ""), ("졸업을 한 학기 당기고 싶어요. 계절학기로 가능할까요?", ""), ("계절로 별빛 학점 다 채우면 한 학기 먼저 졸업할 수 있어?", ""),
            ("계절학기로 졸업요건 채우고 조기졸업 신청하면 돼?", ""), ("Can I graduate early after the summer session?", "조기 졸업"),
        ):
            with self.subTest(question=question):
                self.assertIn("66학기 이상 등록하고", self.found(question, words))
        for question in ("조기졸업 신청은 언제 해? 계절학기 끝나고 해도 돼?", "계절학기 듣는 중인데 조기졸업은 어떻게 신청해?", "계절학기 듣는 중인데 조기졸업 서류는 뭐야?"):
            with self.subTest(question=question):
                self.assertIn("조기졸업신청서를 낸다", self.found(question))

    def test_the_foreign_search_words_get_it_back_only_when_they_lost_it(self):
        for question, words, kept in (
            ("I'm in my 7th semester. Can I graduate after the summer session?", "졸업 요건", "졸업사정 계절학기 졸업 요건"),
            ("I'm in my 7th semester. Can I graduate after the summer session?", "여름학기 졸업", "졸업사정 여름학기 졸업"),
            ("I'm in my 7th semester. Can I graduate after the summer session?", "계절학기 조기 졸업", "계절학기 조기 졸업"),
            ("I finished 8 semesters. Can I graduate after the summer session?", "졸업 요건", "계절학기 졸업 요건"),
            ("I'm in my 7th semester. How many credits can I take in the summer session?", "학점", "계절학기 학점"),
            ("I'm in my 7th semester. Can I graduate?", "졸업 요건", "졸업 요건"),
        ):
            with self.subTest(question=question, words=words):
                self.assertEqual(keep_topic(question, words), kept)

    def test_a_long_run_of_small_words_is_read_at_once(self):
        for run in ("3  학년  ", "4  학년  1  학기  ", "7  학기  ", "건축 ", "복학 ", "졸업  시기  를  ", "한  학기  를  ", "마지막  학기  를  다  등록  을  ", "semester ", "my  third  ", "大三", "第三个", "तीसरे  साल  का  "):
            for tail in ("", "끝"):
                with self.subTest(run=run, tail=tail):
                    started = perf_counter()
                    has_semesters_left(run * (20_000 // len(run)) + tail)
                    self.assertLess(perf_counter() - started, 2)


class GraduationSearchTests(unittest.TestCase):
    """지어낸 규정에서 실제로 찾은 조. AI에 보내는 후보의 앞자리를 본다."""

    @classmethod
    def setUpClass(cls):
        cls.retrieval = build_regulations_retrieval([{
            "source": RULES, "document_title": "가상 별빛 학사운영 규정", "effective_date": date(2099, 4, 5),
            "source_url": "https://example.invalid/regulations/starlight",
        }]).chat_retrieval

    def articles(self, question):
        result = self.retrieval.build_result(question, None, relaxed=True)
        return [citation["article_path"] for citation in result["citations"]]

    def test_the_whole_list_brings_only_the_articles_that_hold_it(self):
        for question in (
            "졸업조건 알려줘", "졸업하려면 뭐 해야 돼?", "졸업에 뭐가 필요해?", "졸업",
            # 다른 조의 제목(제15조)에 든 말이 있어도, 졸업을 물을 때 흔히 쓰는 말이면 그 조를 보내지 않는다.
            "학위 받으려면 뭐가 있어야 돼?", "졸업하려면 학점 말고 또 뭐가 필요해?", "졸업 자격 알려줘", "졸업하려면 뭘 이수해야 해?", "2097년에 입학했는데 졸업하려면 뭐가 필요해?",
            "졸업 신청하려면 뭐가 필요해?", "졸업하는 방법 좀요", "대학 졸업하려면 뭐가 필요해?", "우리 학교는 졸업할 때 뭐가 필요해?", "재학생이 졸업하려면 뭐가 필요해?", "학생이 졸업하려면 뭐가 필요해?",
        ):
            with self.subTest(question=question):
                self.assertEqual(set(self.articles(question)), {"제8조(졸업요건)", "제9조(졸업학점)", "제14조(수업연한)"})

    def test_what_the_question_names_beside_the_list_is_sent_too(self):
        for question, article in (
            ("휴학했는데 졸업하려면 뭐가 필요해?", "제12조(휴학)"), ("휴학생 졸업요건 알려줘", "제12조(휴학)"), ("8월에 졸업하려면 뭐가 필요해?", "제16조(후기졸업)"),
            # 네 글자부터는 본문에서도 찾는다.
            ("연계전공 졸업요건 알려줘", "제17조(두 별자리)"),
            # 졸업사정을 물었거나, 그 조를 번호로 짚었거나, 통째로 묻지 않았으면 가리지 않는다.
            ("졸업사정 때 뭘 심사해?", "제13조(졸업사정)"), ("졸업 심사는 뭘 봐?", "제13조(졸업사정)"), ("졸업사정이 뭐야?", "제13조(졸업사정)"),
            ("제13조 알려줘", "제13조(졸업사정)"), ("제13조랑 졸업요건 알려줘", "제13조(졸업사정)"), ("졸업학점 몇이야?", "제13조(졸업사정)"),
        ):
            with self.subTest(question=question):
                self.assertIn(article, self.articles(question))
        # 짧은 말은 조의 이름에서만 찾고, 두 글자 말의 첫 글자(「사고」의 「사」)로는 찾지 않는다. 졸업사정의 조는 함께 말한 것이 적혀 있어도 보내지 않는다.
        self.assertNotIn("제17조(두 별자리)", self.articles("휴학했는데 졸업하려면 뭐가 필요해?"))
        self.assertNotIn("제4조(졸업사진)", self.articles("사고가 났는데 졸업하려면 뭐가 필요해?"))
        self.assertNotIn("제13조(졸업사정)", self.articles("연계전공 졸업요건 알려줘"))

    def test_accreditation_brings_the_list_and_its_own_article(self):
        for question in ("공학인증 졸업요건 알려줘", "졸업하려면 공학인증 꼭 해야 돼?", "공학교육인증 안 하면 졸업 못 해?", "공학 인증 받아야 졸업해?"):
            with self.subTest(question=question):
                self.assertLessEqual({"제8조(졸업요건)", "제18조(공학교육인증)"}, set(self.articles(question)))
                self.assertNotIn("졸업학점", search_query(question))
        self.assertNotIn("졸업요건", search_query("공학인증 설계과목 몇 학점이야?"))

    def test_how_long_one_may_stay_is_not_repeated_for_every_major(self):
        # 복수전공과 부전공의 절에도 재학연한의 조가 있고 같은 말을 되풀이한다. 그 전공을 말했을 때만 보낸다.
        stay, years, double, minor = "제19조(재학연한)", "제14조(수업연한)", "제20조(재학연한)", "제21조(재학연한)"
        for question, expected in (
            ("몇 년까지 학교 다닐 수 있어?", {stay, years}), ("석사는 최대 몇 학기까지 다닐 수 있어?", {stay}),
            ("복수전공하면 몇 년까지 다닐 수 있어?", {double, stay, years}), ("복전하면 몇 년까지 다닐 수 있어?", {double, stay, years}), ("부 전공하면 몇 학기까지 다닐 수 있어?", {minor, stay, years}),
        ):
            with self.subTest(question=question):
                self.assertEqual(set(self.articles(question)), expected)
        # 그 이름을 스스로 말했으면 다른 조도 보낸다.
        found = self.articles("재학연한 지나면 어떻게 돼?")
        self.assertLessEqual({stay, "제22조(별빛 명부)"}, set(found))
        self.assertTrue({double, minor}.isdisjoint(found))

    def test_the_credits_of_another_major_are_sent_only_when_it_is_named(self):
        # 「이수학점」이라는 제목이 질문과 똑같아서 맨 앞에 왔다. 모두 몇 학점인지 물은 학생에게 연계전공의 학점을 답하거나 답을 미루었다.
        total, another = "제9조(졸업학점)", "제23조(이수학점 등)"
        for question in ("총 이수학점 97학번", "계획표에 적을 전체 이수 학점이 몇인가요?", "졸업하려면 몇 학점을 이수해야 해?", "졸업학점 이수학점 몇이야?"):
            with self.subTest(question=question):
                found = self.articles(question)
                self.assertIn(total, found)
                self.assertNotIn(another, found)
        # 그 전공을 말했거나, 모두 몇 학점인지 물은 말이 아니면 그대로 보낸다.
        for question in ("연계전공 이수학점 알려줘", "연계 전공하면 졸업학점 더 들어야 해?", "이수학점 등이 무슨 말이야?"):
            with self.subTest(question=question):
                self.assertIn(another, self.articles(question))

    def test_a_major_named_only_in_the_double_major_article_does_not_bring_it(self):
        # 달빛공학전공 학생이 졸업하는 데 드는 학점을 물었는데, 그 전공의 이름이 적힌 복수전공의 조가 맨 앞에 와서 그 학점을 답했다.
        double = "제24조(복수전공의 이수)"
        for question, first in (
            ("달빛공학전공 졸업하려면 총 몇 학점?", "제9조(졸업학점)"), ("달빛공학전공 졸업학점 몇이야?", "제9조(졸업학점)"), ("달빛공학전공 총 몇 학점 들어야 해?", "제9조(졸업학점)"),
            ("달빛공학전공 교양 몇 학점 들어야 해?", "제11조(교양과목의 이수)"),
            ("달빛공학전공 전공 몇 학점 들어야 해?", "제25조(전공과목의 이수)"),
        ):
            with self.subTest(question=question):
                found = self.articles(question)
                self.assertEqual(found[0], first)
                self.assertNotIn(double, found)
        self.assertNotIn(double, self.articles("달빛공학전공 전공필수 안 들으면 졸업 못 해?"))
        self.assertEqual(set(self.articles("달빛공학전공 졸업요건 알려줘")), {"제8조(졸업요건)", "제9조(졸업학점)", "제14조(수업연한)"})
        for major in ("부전공", "복수전공", "융합전공", "연계전공"):
            for title in (f"제99조({major}의 이수)", "제99조(이수학점 등)", "제99조(재학연한)"):
                with self.subTest(major=major, title=title):
                    text = f"달빛공학전공이 여는 {major}은 33학점을 이수한다."
                    self.assertFalse(list_article_test("달빛공학전공 졸업학점 몇이야?", {"달빛공학전공", "졸업학점"})(title, text))
                    self.assertTrue(list_article_test(f"달빛공학전공 {major} 졸업학점 몇이야?", {"달빛공학전공", "졸업학점"})(title, text))
        # 전공을 둘 하는 말이면 보낸다.
        for question in (
            "달빛공학전공 복수전공하면 졸업학점 몇이야?", "달빛공학전공 복전하면 졸업학점 몇이야?", "주전공 말고 달빛공학전공 졸업학점 몇이야?", "다전공으로 달빛공학전공 하면 졸업학점 몇이야?",
            *(f"{two} 달빛공학전공이면 졸업학점 몇이야?" for two in ("두 전공 중 하나가", "두 번째 전공이", "두 개 전공 중 하나가", "두 가지 전공 중 하나가", "두 개의 전공 중 하나가", "전공 두 개 하는데", "전공을 두 개 하는데", "전공이 두 개고", "전공은 두 개고")),
        ):
            with self.subTest(question=question):
                self.assertIn(double, self.articles(question))

    def test_how_another_major_chooses_its_students_is_not_sent(self):
        # 복수전공 지원자를 무엇으로 뽑는지 물었는데, 부전공과 융합전공의 선발 기준까지 답에 늘어놓았다.
        text = "{}을 이수하고자 하는 자는 별빛신청서를 낸다."
        for title in ("제99조(지원자격)", "제99조(지원 자격)", "제99조(신청 및 선발 절차)", "제99조(신청 및 선발절차)"):
            with self.subTest(title=title):
                sent = list_article_test("복전 컷 있어?", {"복수전공", "선발절차", "지원자격"})
                self.assertTrue(sent(title, text.format("복수전공")))
                self.assertFalse(sent(title, text.format("부전공")))
        self.assertTrue(sent("제99조(별빛 장학생)", text.format("부전공")))
        # 언제부터 할 수 있는지만 물었거나 전공을 말하지 않은 말은 가리지 않는다.
        self.assertIsNone(list_article_test("복전 언제부터 해?", {"복수전공", "지원자격"}))

    def test_one_item_is_found_in_the_list(self):
        for question in ("비교과 몇 점이야?", "26학번인데 비교과 몇점 해야돼", "마일리지 부족하면 졸업 못 해?"):
            with self.subTest(question=question):
                self.assertEqual(self.articles(question)[0], "제8조(졸업요건)")
        self.assertIn("제8조(졸업요건)", self.articles("지도교수 상담 몇 번 받아야 졸업돼요?"))

    def test_a_foreign_student_finds_the_courses_they_take(self):
        for question in ("유학생은 교양 몇 학점 들어야 해?", "유학생이 들어야 하는 과목 알려줘", "국제학생 교양 학점", "외국인 교과이수 교양 학점 이수 요건"):
            with self.subTest(question=question):
                self.assertEqual(self.articles(question)[0], "제10조(외국인의 교과이수)")
        self.assertEqual(self.articles("유학생도 휴학할 수 있어?")[0], "제12조(휴학)")

    def test_a_question_on_another_article_still_finds_it(self):
        for question, article in (
            ("졸업논문은 언제 내?", "제1조(졸업논문)"), ("졸업증서 언제 줘?", "제2조(졸업증서)"), ("졸업학점 몇이야?", "제9조(졸업학점)"),
            ("지도교수 상담은 언제 해?", "제7조(지도교수)"), ("졸업하려면 몇 년 다녀야 해?", "제14조(수업연한)"),
        ):
            with self.subTest(question=question):
                self.assertEqual(self.articles(question)[0], article)


if __name__ == "__main__":
    unittest.main()

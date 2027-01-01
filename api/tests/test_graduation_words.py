"""졸업에 필요한 것과 유학생이 들어야 하는 것을 물은 질문이 맞는 조를 찾는지 네트워크 없이 확인한다. 규정은 모두 지어낸 것이다."""

import unittest
from datetime import date
from time import perf_counter
from unicodedata import normalize

from api.regulation_app import build_regulations_retrieval

from app.services.chat_relevance import halves_of_the_answer, keep_topic, keep_unfinished, needed_article, search_query
from app.services.graduation_words import (
    EARLIER, asks_another_season_matter, asks_to_finish, fills_up_by_retaking, finishes_in_the_vacation, graduation_terms, has_semesters_left, lacks_more_than, list_article_test,
    names_only_the_total, names_the_five_year_major, semester_terms, stays_short, takes_a_later_semester,
)


WHOLE = (
    # 규정의 말과 다른 말
    "졸업조건 알려줘", "24학번인데 졸업조건 알려줘", "졸업 기준이 어떻게 되나요", "졸업자격 좀 알려주세요", "졸업에 필요한 거 정리해줘",
    "졸업사정 때 뭘 심사해?", "졸업 체크리스트 줘", "졸업에 관한 규정 알려줘", "졸업 필수 요건 알려줘", "휴학하면 졸업요건이 달라져?",
    "학부 전공 다 듣고 졸업하려면 뭐가 더 필요해?", "졸업 필수 활동 뭐 있어?",
    # 묻는 말
    "졸업하려면 뭐가 필요해?", "해석통계 들었는데 졸업하려면 뭐가 필요해?", "학원생인데 졸업하려면 뭐가 필요해?", "졸업하려면 뭐 해야 돼?", "졸업에 뭐가 필요해?", "졸업 뭐 필요해", "졸업하려고 하는데 뭘 해야 하나요?",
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
    "대학원 졸업하려면 뭐가 필요해?", "석사 졸업 조건 알려줘", "박사인데 졸업하려면 뭐 해야 해?", "석박통합 졸업하려면 뭐가 필요해?", "통합과정 졸업하려면 뭐가 필요해?", "통합 과정 졸업하려면 뭐가 필요해?", "석통 졸업하려면 뭐가 필요해?", "원생 졸업하려면 뭐가 필요해?", "졸업하고 나서 성적 정정 돼?", "졸업 후 재입학 돼?", "졸업생인데 증명서 뗄 수 있어?",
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
                "경고 받으면", "학고 받으면", "징계 받으면", "수료하려면", "정원", "인원", "배정받으려면", "지망하려면", "정정할 때", "변경하려면", "취소하면", "바꾸면", "바꿔서", "포기하면", "사이버로", "비대면으로", "설계", "학비", "등록금", "대학원", "석사", "박사",
            )),
            *(f"전공 몇 학점까지 {verb}" for verb in ("들을 수 있어?", "신청해?", "수강해?", "가능해?", "돼?", "되나요?", "할 수 있어?")), "전공 몇 학점까지만 안내해?", "전공을 몇 지망까지 적어 낼 수 있어?",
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
                "휴학 기간을 제외하고 최대 몇 년까지 학업을 이어갈 수 있나요?", "몇 년까지 학업을 이어나갈 수 있어요?", "몇 년까지 학업 계속할 수 있나요?", "휴학 기간 빼고 몇 년까지 재학할 수 있어?", "몇 학기까지 등록할 수 있어?",
                "최대 몇 년 공부할 수 있어?", "4년제는 몇 년 차에 쫓겨나?", "학교 몇 년 차까지 다닐 수 있어?", "몇 학기째에 제적돼?", "졸업 못 하고 버틸 수 있는 햇수가 몇 년이야?", "다닐 수 있는 총 학기 수가 몇이야?",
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
            "몇 학기까지 공부해야 상담을 받아?", "몇 학기까지 등록할 때 등록금을 다 내?", "휴학은 몇 학기까지 등록할 수 있어?", "계절학기는 몇 학기까지 등록할 수 있어?",
            "휴학 최대 기간", "휴학은 최대 몇 년까지 할 수 있어?", "장학금 최대 기간", "도서 대출 최대 기간", "최대 등록 기간", "최대 등록 기한", "최대 기간이 얼마야?", "재학 기간에 군대 갈 수 있어?", "수강 가능 기간",
            "초과학기 등록금은 최대 얼마까지 내?", "초과학기에는 최대 몇 학점 들을 수 있어?",
            "몇 학기째 다니고 있는지 어떻게 봐?", "몇 학기째까지 장학금 받을 수 있어?", "학사경고 받으면 몇 학기째에 제적돼?", "직장 몇 년 차까지 다니면 경력으로 쳐 줘?", "기숙사 다닐 수 있는 기간이 얼마야?", "다닐 수 있는 기간을 넘기면 어떻게 돼?",
            # 옮긴 말이 다른 일을 함께 적었으면 그 일을 물은 것이다.
            "학위 논문 제출 기간", "마이크로디그리 최대 이수 기간", "최대 등록 학기 등록금", "최대 이수 학점", "최대 등록 기간", "계절학기 최대 이수 학기 수",
            # 얼마나 오래까지인지가 아니라 얼마나 다녀야 하는지를 물은 말
            "이수 학기 수", "석사 과정 이수 기간",
        ):
            with self.subTest(question=question):
                self.assertNotRegex(search_query(question), "유예|재학연한|조기졸업")
        for question in ("조기 졸업 학위 취득 기간", "학위 취득 유예 기간", "졸업논문 몇 학기 안에 끝내야 해?", "재수강은 몇 학기 안에 끝내야 해?"):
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
                self.assertEqual([word for word in search_query(question).split() if word in ("재학연한", "수업연한")], ["재학연한", "수업연한"])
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
        # 계절학기로 남은 학점을 채우는 일은 계절수업의 조에 「졸업요건」이라는 말로 적혀 있다(`test_chat_relevance.SeasonWordTests`).
        matters = [matter for matter in OTHER_MATTERS if matter != "계절학기"]
        for question in (*OTHER, *(f"졸업하려면 {matter} 어떻게 해야 해?" for matter in matters)):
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
        for run in ("put", "put ", "put my ", "hold on a  ", "push", "推", "आगे ", "defe"):
            with self.subTest(run=run):
                started = perf_counter()
                keep_unfinished(run * (20_000 // len(run)), "졸업유예 등록금은 얼마인가요?", "졸업유예 등록금")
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
            "When do I register after I finish the summer class?", "Do I pay extra tuition for the summer session?", "Do I have to complete registration to get credits for the summer session?", "How do I complete enrollment for summer credits?", "How do I complete register for summer credits?", "계절학기로 6학점 채우면 장학금 나와?", "上完季节学期以后怎么注册？", "समर कोर्स पूरा होने पर रजिस्ट्रेशन कब है?",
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
            "계절수업을 취소했는데 다시 등록할 수 있어?", "계절 신청을 뺐는데 또 등록돼?",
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


    def test_putting_graduation_off_is_not_finishing(self):
        # 졸업을 미루는 학생은 졸업요건을 이미 채웠고, 등록금도 따로 정해져 있다.
        for question in (
            "계절학기로 다 채우고 졸업유예 하면 등록금 내?", "졸업 유예 중인데 계절 들어도 돼?", "학사학위취득 유예하고 여름 계절 들으면 등록해야 돼?",
            "If I defer graduation, can I still take a summer class?", "I want to postpone my graduation and take a winter class.", "我想推迟毕业，暑期学期还能上吗？", "暂缓取得学位的话还能上季节学期吗？",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))

    def test_a_graduate_student_or_one_who_left_is_another_student(self):
        for question in (
            "대학원생인데 계절로 채우면 졸업돼?", "석사과정인데 계절로 채우면 졸업돼?", "박사 과정이고 계절로 채우면 졸업해?", "대학원도 계절로 채우면 졸업돼?", "자퇴했는데 계절로 채우면 졸업돼?", "제적됐는데 계절로 채우면 졸업돼?", "재입학하고 계절로 채우면 졸업돼?",
            "I'm a master's student. Can I graduate with a summer class?", "I'm a PhD student, can I graduate with it?", "As a doctoral student, can I graduate with it?", "I'm a graduate student, can I graduate with a summer class?", "a grad student: can I graduate with it?",
            "I withdrew. Can I graduate with a summer class?", "I dropped out, can I still graduate?", "I was expelled, can I graduate?", "After readmission, can I graduate with a summer class?",
            "我是硕士，上暑期学期能毕业吗？", "我是博士，能毕业吗？", "我是研究生，能毕业吗？", "我退学了，还能毕业吗？", "被除籍了还能毕业吗？", "再入学以后能毕业吗？", "मैं मास्टर्स में हूँ, ग्रेजुएट हो जाऊँगा?", "पीएचडी में हूँ, डिग्री मिलेगी?", "परास्नातक छात्र हूँ, डिग्री मिलेगी?", "स्नातकोत्तर में डिग्री मिलेगी?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))
        for question in (
            "대학원 가려고 하는데 계절로 채우면 졸업돼?", "대학원에 진학하는데 계절로 채우면 졸업돼?", "석사 준비 중인데 계절로 채우면 졸업돼?", "대학원 합격했는데 계절로 채우면 졸업돼?", "대학원 붙었는데 계절로 채우면 졸업돼?", "대학원 갈 건데 계절로 채우면 졸업돼?", "대학원 간 선배처럼 계절로 채우면 졸업돼?",
            "박사 생각 중인데 계절로 채우면 졸업돼?", "대학원 지원했는데 계절로 채우면 졸업돼?", "대학원을 희망하는데 계절로 채우면 졸업돼?", "대학원 입학 예정인데 계절로 채우면 졸업돼?", "석사과정에 가야 하는데 계절로 채우면 졸업돼?",
            "학석사 연계인데 계절로 채우면 졸업돼?", "학·석사연계과정인데 계절로 채우면 졸업돼?", "I start my master's next fall. Can I graduate with a summer class?", "我在准备研究生考试，能毕业吗？", "我拿到了硕士预录取，能毕业吗？", "我想申请，硕士申请前能毕业吗？",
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
            "fictional: how much is the summer class?", "fictional: how much does the winter one cost?", "虚构：暑假的课什么时候开始？", "काल्पनिक: समर क्लास कब शुरू होगी?",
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
            "I'd still be 3 credits short after the summer session.", "One course is still missing even with the winter class.", "The winter session won't be enough.", "The summer session won’t cover it.", "The summer class will not cover all my credits.",
            "After the summer session I still have two courses left.", "After the summer session I still lack one course.", "After the summer session one course still remains.", "I will still be short 3 credits after the season class.",
            "上完暑期季节学期还差5学分", "上完暑期课还差5学分", "就算上了寒假学期，也不够毕业学分", "上完暑假的课，仍缺一门课", "上完季节学期还剩一门课", "上完季节学期学分还不足", "光靠季节学期补不齐", "寒假学期修不满", "光靠季节学期凑不够", "季节学期修不完",
            "समर सेशन के बाद भी 5 क्रेडिट कम रहेंगे।", "विंटर सेशन लेने पर भी एक कोर्स बाकी है।", "सीज़न क्लास लेकर भी क्रेडिट बच जाएँगे।", "सीजन क्लास करके भी कोर्स बाक़ी है", "मौसमी क्लास के बावजूद 2 क्रेडिट शेष हैं।", "समर क्लास कर भी लें तो 2 क्रेडिट कम हैं।",
        ):
            with self.subTest(question=question):
                self.assertTrue(stays_short(question))
                self.assertTrue(asks_to_finish(question))  # 「졸업」이라고 하지 않아도 졸업할 학점을 말한 것이다.


    def test_the_degree_of_another_school_is_not_ours_to_tell(self):
        for question in (
            "교환학생인데 계절로 채우면 졸업돼?", "교환 학생으로 와 있는데 계절로 채우면 졸업돼?", "타대생인데 계절로 채우면 졸업돼?", "타 대학 학생인데 계절로 채우면 졸업돼?", "다른 대학교 다니는데 계절로 채우면 졸업돼?",
            "다른 학교 소속인데 계절로 채우면 졸업돼?", "다른 대학 재학 중인데 계절로 채우면 졸업돼?", "I'm an exchange student. Can I graduate with a summer class?", "Can I graduate from my home university with it?",
            "Does it count for a degree at my original school?", "I need it to graduate from my home college", "我是交换生，上暑期学期能毕业吗？", "学分能算进原来的大学的毕业学分吗？", "原学校的毕业学分也算吗？",
            "मैं एक्सचेंज स्टूडेंट हूँ, क्या मैं ग्रेजुएट हो सकता हूँ?", "मैं विनिमय छात्र हूँ, डिग्री मिलेगी?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))
        for question in (
            "교환학생 갔다 왔는데 계절로 채우면 졸업돼?", "교환학생으로 다녀왔는데 계절로 채우면 졸업돼?", "교환학생 가려고 하는데 계절로 채우면 졸업돼?", "교환학생 가서 비었는데 계절로 채우면 졸업돼?", "교환학생 갈 건데 계절로 채우면 졸업돼?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_a_student_who_did_not_register_this_semester_is_not_an_enrolled_one(self):
        for question in (
            "이번 학기 등록을 안 했는데 계절로 채우면 졸업돼?", "지금 등록 못 한 상태인데 계절로 채우면 졸업돼?", "이번학기 등록금을 못 냈는데 계절로 채우면 졸업돼?", "이번 학기 등록금 안 낸 채로 계절 들으면 졸업돼?",
            "등록을 깜빡했는데 계절로 채우면 졸업돼?", "등록 깜박해서 그런데 계절로 채우면 졸업돼?", "등록 기간을 놓쳤는데 계절로 채우면 졸업돼?", "등록 놓친 학생인데 계절로 채우면 졸업돼?", "등록 놓쳐서 계절로 채우면 졸업돼?",
            "등록은 까먹었고 계절로 채우면 졸업돼?", "등록 잊어버렸는데 계절로 채우면 졸업돼?", "등록을 잊었는데 계절로 채우면 졸업돼?", "미등록인데 계절로 채우면 졸업돼?", "I didn't register this term, can I graduate with a summer class?",
            "I did not enroll this term, can I graduate?", "I forgot to register, can I graduate?", "我忘了注册，能毕业吗？", "忘记注册了，能毕业吗？", "没注册能毕业吗？", "这学期没有注册，能毕业吗？",
            "मैं रजिस्ट्रेशन करना भूल गया, ग्रेजुएट हो सकता हूँ?", "रजिस्ट्रेशन नहीं किया, डिग्री मिलेगी?", "रजिस्ट्रेशन नहीं कराया, डिग्री मिलेगी?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))
        for question in (
            "이번 학기 등록 안 하고 계절만 들으면 졸업돼?", "I didn't register for the summer session yet. Can I still graduate?", "I forgot to enroll in a summer class. Can I graduate?", "I didn't register for a winter class, can I graduate?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_credits_do_not_help_a_student_who_lacks_another_requirement(self):
        for words in (
            "졸업논문이 남았는데", "졸논만 남는데", "논문 남은 상태인데", "졸업논문 떨어졌는데", "졸작 탈락했는데", "졸업작품 불합격인데", "논문 미통과인데", "토플 미달인데", "토익이 없는데", "토익 성적이 없어서", "토익 없으면",
            "마일리지가 모자란데", "비교과가 부족한데", "비교과 빵꾸인데", "논문을 안 냈는데", "논문 못 낸 상태인데", "논문을 못 내서", "논문 안 써서", "논문 못 썼는데", "논문 안 쓴 채로", "상담을 안 했는데", "상담 못 한 채로",
            "논문 통과 못 했는데", "공학인증을 못 채웠는데", "마일리지 못 채우고", "토익을 못 따서", "어학 점수를 못 땄는데", "상담을 못 받았는데", "영어 인증이 없는데", "영어 점수가 모자라는데",
        ):
            with self.subTest(words=words):
                self.assertFalse(asks_to_finish(f"{words} 계절로 채우면 졸업돼?"))
        for question in (
            "My thesis failed. Can I graduate with a summer class?", "I failed my thesis, can I graduate?", "My thesis was rejected, can I graduate?", "The thesis did not pass, can I graduate?", "My thesis didn't pass, can I graduate?",
            "Only the thesis is left. Can I graduate?", "My TOEIC is missing, can I graduate?", "Only my TOEFL remains, can I graduate?", "论文没通过能毕业吗？", "论文没有通过能毕业吗？", "论文还没写能毕业吗？", "论文不合格能毕业吗？",
            "论文没及格能毕业吗？", "论文未交能毕业吗？", "论文没过能毕业吗？", "थीसिस फेल हो गई, डिग्री मिलेगी?", "शोध प्रबंध रिजेक्ट हुआ, डिग्री मिलेगी?", "थीसिस पास नहीं हुई, डिग्री मिलेगी?", "थीसिस बाकी है, डिग्री मिलेगी?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))
        # 이미 마친 요건과, 이름만 비슷한 과목의 학점은 아니다.
        for question in (
            "논문은 냈고 과목 하나 남았는데 계절로 채우면 졸업돼?", "논문 썼고 하나 남았는데 계절로 채우면 졸업돼?", "논문 통과했고 하나 남았는데 계절로 채우면 졸업돼?", "졸논 합격했고 하나 남았는데 계절로 채우면 졸업돼?",
            "토익은 끝났고 하나 남았는데 계절로 채우면 졸업돼?", "논문 제출했고 하나 남았는데 계절로 채우면 졸업돼?", "상담 다 했고 하나 남았는데 계절로 채우면 졸업돼?", "상담은 다 됐고 하나 남았는데 계절로 채우면 졸업돼?",
            "영어 과목이 하나 남았는데 계절로 채우면 졸업돼?", "영어 교과목이 남았는데 계절로 채우면 졸업돼?", "영어 교양이 남았는데 계절로 채우면 졸업돼?", "영어 수업이 남았는데 계절로 채우면 졸업돼?", "상담 과목이 남았는데 계절로 채우면 졸업돼?",
            "영어 3학점이 모자라는데 계절로 채우면 졸업돼?", "인증 학점이 모자라는데 계절로 채우면 졸업돼?", "My thesis is done and I have 3 credits left. Can I graduate?", "I passed my thesis and two credits remain. Can I graduate?",
            "thesis and one course left, can I graduate?", "thesis ok, a class is missing, can I graduate?",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_other_courses_do_not_stand_in_for_a_required_one(self):
        for question in (
            "전공필수 하나 남았는데 계절학기에 그 과목이 안 열려요. 대신 다른 전공 들어서 학점 채우면 졸업 되나요?", "전공필수 못 들었는데 계절학기로 교양 3학점 들어서 130학점 채우면 졸업되나요?",
            "전필 하나 빼먹었는데 그냥 계절에 아무 과목이나 들어서 학점만 맞추면 졸업 시켜주나요?", "교필 3학점 안 들었는데 계절에서 전공 들어서 채워도 졸업 되는 거죠?",
            "I never took one required major course. If I take a different class in the summer session to reach the credits, can I graduate?",
            "我有一门专业必修课没修，暑期学期修别的课把学分补够能毕业吗？", "मैंने एक अनिवार्य कोर्स नहीं किया है। अगर समर सेमेस्टर में कोई दूसरा कोर्स करके क्रेडिट पूरे कर लूँ तो क्या ग्रेजुएट हो जाऊँगा?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))
        # 남은 필수 과목을 계절수업에서 듣는 학생과, 필수 과목은 다 들은 학생이다.
        for question in (
            "전공필수 하나랑 교양 하나 남았는데 계절로 둘 다 들으면 졸업돼요?", "전공필수 하나 못 들었는데 계절로 그 과목 들으면 졸업되나요? 교양은 다 들었어요", "전필 하나 F인데 계절에 재수강하면 졸업되나요 다른 과목은 다 채웠어요",
            "전공필수는 다 들었고 교양 3학점 남았는데 계절로 교양 들으면 졸업돼요?", "필수는 다 들었는데 3학점이 남아서 다른 과목 계절로 들으면 졸업돼요?", "교필 하나 남았고 전공도 하나 남아서 계절로 들으면 졸업돼요?",
            "I still need one required course and one elective. If I take both in the summer session, can I graduate?", "I passed every required course, and I still need 3 credits. Can I take any class in the summer session and graduate?",
            "I'm not missing any required course. I just need 3 more credits, so can I take another class in the summer session and graduate?",
            "还差一门必修课和一门选修课，暑期学期都修完能毕业吗？", "必修课都修完了，还差3学分，暑期学期修一门选修课能毕业吗？", "एक अनिवार्य विषय बाकी है, अगर उसे समर में कर लूँ तो क्या डिग्री मिलेगी? दूसरे सभी विषय पूरे हैं।",
        ):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_who_the_student_is_comes_from_the_question_and_not_from_the_search_words(self):
        # 모델이 옮긴 검색어는 틀리기도 한다. 「제7학기」를 물은 중국어 질문이 「제적 학기 기준」으로 나왔다.
        self.assertTrue(asks_to_finish("虚构：我在第7学期，能毕业吗？", "제적 학기 기준"))
        self.assertTrue(asks_to_finish("fictional: can I be done after this?", "졸업 요건"))
        self.assertFalse(asks_to_finish("fictional: can I put off my degree?", "학사학위취득유예 졸업"))
        self.assertFalse(asks_to_finish("fictional: is it far?", ""))
        self.assertTrue(asks_to_finish("I don't want to postpone it. Can I graduate with a summer class?"))
        self.assertTrue(asks_to_finish("졸업유예 말고 계절로 채우면 졸업돼?"))
        self.assertTrue(asks_to_finish("유예 없이 계절로 채우고 졸업돼?"))
        self.assertTrue(asks_to_finish("유예 안 하고 계절로 채우면 졸업돼?"))
        self.assertTrue(asks_to_finish("Can I graduate without deferring if I take a summer class?"))

    def test_asking_whether_the_season_is_paid_separately_is_asking_a_price(self):
        for question in (
            "졸업하려고 계절 듣는데 등록금 말고 수강료도 따로 내?", "졸업하려는데 계절학기 수업료는 별도야?", "졸업하려고 듣는 계절학기 등록금은 따로 내요?", "졸업 때문에 계절 듣는데 학비 따로 있어?", "졸업하려고 계절 듣는데 돈 따로 내?",
            "졸업하려고 계절 듣는데 비용은 별도예요?", "졸업하려고 계절 듣는데 따로 돈 내?", "졸업하려고 계절 듣는데 별도 비용 있어?", "졸업하려고 계절 듣는데 별도로 수강료 내?", "졸업하려고 계절 듣는데 따로 수업료 내?",
            "I take a summer class to graduate. Is there a separate fee?", "I take it to graduate. Any additional charge?", "I take it to graduate. Is there an extra cost?", "I take it to graduate. Do I pay for it separately?",
            "为了毕业上暑期学期，要另外付费吗？", "为了毕业上暑期学期，要另付学费吗？", "为了毕业上暑期学期，要另交钱吗？", "为了毕业上暑期学期，要单独交费吗？", "ग्रेजुएट होने के लिए समर क्लास की फीस अलग है?", "ग्रेजुएट होने के लिए क्लास की फ़ीस अतिरिक्त है?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))
        for question in ("수강료 따로 내고 계절로 다 채우면 졸업돼?", "수강료는 따로 내는 거 알아요. 계절로 채우면 다음 학기 등록 안 해도 돼요?", "9학기 등록 안 해도 되죠? 계절로 채웠어요"):
            with self.subTest(question=question):
                self.assertTrue(asks_to_finish(question))

    def test_an_f_alone_is_not_about_finishing(self):
        for question in ("계절학기 F 받으면 성적표에 남아?", "계절에서 F 나오면 평점에 들어가?", "여름 계절 F 떴는데 재수강 돼?"):
            with self.subTest(question=question):
                self.assertFalse(asks_to_finish(question))
        self.assertTrue(asks_to_finish("계절학기 F 받으면 졸업 못 해?"))

    def test_counting_the_season_as_a_semester_is_about_the_semesters_left(self):
        for question in (
            "계절학기도 정규 학기로 쳐줘?", "계절학기도 등록학기로 치나요?", "계절학기는 한 학기로 치는 거야?", "계절학기도 이수 학기로 인정돼?", "겨울 계절도 재학 학기로 세는 거야?", "계절학기도 8학기에 포함돼요?", "계절학기도 여덟 학기로 계산돼?",
            "여름 계절도 학기 수로 세나?", "방학 수업도 학기 횟수에 들어가?", "계절학기도 등록 학기 수에 들어가요?", "계절을 한 학기로 셈하나요?", "Does the summer session count as a semester?", "Does it count towards my eight semesters?",
            "Is it counted for one of the semesters?", "暑期学期算一个学期吗？", "暑期学期能计入八个学期吗？", "寒假学期算作正式学期吗？", "暑期学期算是正规学期吗？", "暑期学期算进8个学期吗？", "क्या समर क्लास आठ सेमेस्टर में गिनी जाती है?",
            "क्या यह सेमेस्टर के रूप में मानी जाती है?", "क्या यह आठ सेमेस्टरों में शामिल है?",
        ):
            with self.subTest(question=question):
                self.assertTrue(has_semesters_left(question))
        for question in ("이제 8학기에 들어가요", "계절로 채우면 한 학기에 들어가는 등록금 아껴?", "계절학기 학점도 인정돼?", "Does it count towards my degree?", "暑期学期的学分算吗？", "क्या इसके क्रेडिट गिने जाते हैं?"):
            with self.subTest(question=question):
                self.assertFalse(has_semesters_left(question))

    def test_the_total_is_told_apart_from_the_credits_already_taken(self):
        for question in (
            "계절학기로 130학점 딱 맞추면 바로 졸업이죠?", "계절로 110학점 채우면 졸업돼?", "120 채우면 끝?", "140학점이면 졸업이야?", "건축이라 160학점 채우면 돼?", "3학점 들어서 130 만들면 졸업돼?",
            "Is 130 credits all I need?", "修满130学分就能毕业吗？", "130 क्रेडिट काफी हैं?",
        ):
            with self.subTest(question=question):
                self.assertTrue(names_only_the_total(question))
        for question in ("127학점 들었는데 졸업돼?", "130학점 중에 127학점 들었어", "140학점 필요한데 130학점 들었어", "계절로 채우면 졸업돼?", "13학점 남았어", "비교과 1300점 채웠어", "수강료가 1,130원이야?", "2130호 강의실", "100학점 들었어"):
            with self.subTest(question=question):
                self.assertFalse(names_only_the_total(question))

    def test_the_five_year_major_is_told_apart_from_its_neighbours(self):
        for question in ("건축학전공이에요", "건축학과 4학년", "건축 전공인데", "I'm an architecture major", "I major in architecture", "建筑学专业", "मैं आर्किटेक्चर में हूँ"):
            with self.subTest(question=question):
                self.assertTrue(names_the_five_year_major(question))
        for question in ("건축공학전공이에요", "건축 공학인데", "건축토목환경공학부", "건축 말고 토목이요", "건축은 아니고요", "토목공학전공", "I major in architectural engineering", "the computer architecture class", "建筑工程专业", "建筑学院"):
            with self.subTest(question=question):
                self.assertFalse(names_the_five_year_major(question))

    def test_an_f_in_the_season_leaves_the_student_short(self):
        for question in (
            "계절학기 과목 F 받으면 어떻게 돼?", "남은 3학점을 여름 계절로 들었어요. 근데 F가 나왔어요", "계절 들었는데 에프 떴어", "겨울 계절에서 낙제하면 졸업 못 해?", "계절에서 f 맞았어요", "여름에 하나 들었는데 F 떠서 어떡해",
            "계절 과목이 F 나오면 졸업 못 하나요?", "마지막 과목을 계절로 들었는데 F 나와서요", "계절 F 뜨면 어떡해", "계절에서 F 받았어요", "계절에서 F 받아서 망했어요", "계절 F 맞으면 끝이야?", "계절 F 맞아서 졸업 못 해?",
        ):
            with self.subTest(question=question):
                self.assertTrue(stays_short(question))
        for question in (
            # 계절수업에서 받은 F가 아니다.
            "F 받은 과목을 계절로 들으면 졸업돼?", "계절로 채우려는데 지난 학기에 F 받았어요", "계절로 들을 과목이 저번에 F 나왔어요", "계절로 메꾸려고요. 작년에 전필 F 받았거든요", "계절로 다시 들을 과목은 예전에 F 받았어", "계절로 들으려는 게 전에 F 떴던 과목이야",
            "계절로 재수강하려고요, F 받았거든요", "계절로 들을 건데 정규학기에서 F 받았어", "계절로 채울 과목이 3학년 때 F 받았어", "계절로 들을 과목이 F 나왔던 거예요", "계절로 메꿀 게 막학기에 F 받았어", "계절학기 PDF 받았어요", "계절 신청에서 F5 했어요",
        ):
            with self.subTest(question=question):
                self.assertFalse(stays_short(question))

    def test_lacking_is_seen_in_the_way_students_end_the_word(self):
        for question in (
            "계절 꽉 채워 들어도 3학점이 모자란데", "계절 들어도 모자란다던데", "계절 들어도 모자란대요", "계절 들어도 모자란가요", "계절 들어도 모자란지 봐 줘", "계절 들어도 모자람", "계절 들어도 모잘란데", "계절 들어도 모잘란대",
            "전공 하나 드랍해도 되는 줄 알았는데 계절 들어도 2학점 모자라",
            "계절 들어도 부족한데", "계절 들어도 부족한다고", "계절 들어도 부족한가요", "계절 들어도 부족한지 모르겠어", "계절 들어도 부족한대요",
        ):
            with self.subTest(question=question):
                self.assertTrue(stays_short(question))

    def test_what_is_left_over_or_is_not_a_credit_is_not_lacking(self):
        for question in (
            "계절 들으면 졸업학점에서 3학점 남는데 하나 드랍해도 졸업돼?", "계절 들으면 3학점 남는데 드롭할까", "계절 들으면 3학점 남는데 하나 빼도 돼?", "계절 들으면 3학점이 남는데 하나 취소해도 돼?", "계절 들으면 3학점 남는데 전공 하나 안 들어도 돼?",
            "계절로 채워도 졸업논문이 모자라요", "계절로 채우고도 졸논 하나 남았어요", "계절로 채워도 토익이 부족해", "계절로 채워도 영어 하나 남아", "계절로 채워도 인증 하나 비어", "계절로 채워도 마일리지가 모자라", "계절로 채워도 상담 하나 남아",
        ):
            with self.subTest(question=question):
                self.assertFalse(stays_short(question))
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
            "130학점 중에 118학점밖에 안 돼요", "지금 118학점이고 130학점이 졸업이야", "지금 101학점이고 졸업은 169학점", "I have 118 out of 130 credits", "已修118学分，毕业要130学分", "130 में से 118 क्रेडिट",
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
            "130학점 모자라면 졸업 못 해?", "60학점 남았어", "지금 118학점인데 수강료가 130,000원이면 계절 듣고 졸업돼?", "평균 3.12학점인데 부족한 걸 채우면", "졸업까지 12학기야?", "졸업까지 한 학기 12학점씩 들을래", "남은 시간 12학점", "남은 기간이 12학점", "남은 학점 125", "2099-12학점", "학점은 130, 118, 125", "번호는 1118, 2130", "번호는 1182, 1301", "1,130원과 1,118원", "130,000원과 118,000원", "졸업 130학점",
            # 두 번에 나눠 듣는다.
            "12학점 모자란데 여름이랑 겨울 다 들으면", "12학점 모자란데 겨울 듣고 여름도 들으면", "12학점 모자란데 하계 동계 다 들으면", "12학점 모자란데 동계 하계 다 들으면", "12학점 모자란데 썸머 윈터 다 들으면", "12학점 모자란데 윈터 썸머 다 들으면",
            "12학점 모자란데 여름 겨울 합쳐서 메꾸면 추가등록 안 해도 돼?", "12학점 모자란데 여름 겨울 합쳐서 메꾸면 추가 등록 안 해도 돼?", "12학점 모자란데 여름 겨울 합쳐서 메꾸면 추가로 등록 안 해도 돼?", "12학점 모자란데 여름 겨울 합쳐서 메꾸면 한 학기 더 등록 안 해도 돼?", "12학점 모자란데 여름 겨울로 추가 등록 없이 끝낼 수 있어?",
            "12학점 모자란데 계절을 두 번 들으면", "12학점 모자란데 방학 세 번 들으면", "12학점 모자란데 계절 2번 들으면", "12학점 모자란데 계절 3번 들으면",
            "12 credits short: summer and winter", "12 credits short: winter and summer", "12 credits short, can I take it twice?", "12 credits short: two seasons", "12 credits short: two sessions", "12 credits short: two summers", "12 credits short: two winters",
            "差12学分，暑假和寒假都上", "差12学分，寒假和暑假都上", "差12学分，夏季和冬季都上", "差12学分，冬季和夏季都上", "差12学分，上两次季节学期", "差12学分，上两个假期学期", "差12学分，上两个学期",
            "12 क्रेडिट कम हैं, समर और विंटर दोनों", "12 क्रेडिट कम हैं, विंटर और समर दोनों", "12 क्रेडिट कम हैं, दो बार लूँ?", "12 क्रेडिट कम हैं, दो सीज़न", "12 क्रेडिट कम हैं, दो सीजन",
            # 얼마는 정규학기에 먼저 듣는다.
            "12학점 모자란데 8학점은 듣고", "12학점 모자란데 8학점을 따고", "12학점 모자란데 8학점만 채우고", "12학점 모자란데 8학점 정도 하고", "12학점 모자란데 8학점 이수하고", "12학점 모자란데 일부는 정규학기, 나머지는 계절",
            "12학점 남았는데 이번 학기 수강 중", "12학점 남았는데 이번 학기에 듣는 게 있어", "12 credits left, the others in winter", "12 credits left, the other in winter", "12 credits left, some this semester", "12 credits left, some this term",
            "差12学分，这学期修一些", "差12学分，本学期修一些", "12 क्रेडिट कम हैं, कुछ इस सेमेस्टर में",
            "계절학기 몇 학점까지 돼?", "How many credits can I take?",
        ):
            with self.subTest(question=question):
                self.assertFalse(lacks_more_than(question, 9))

    def test_the_rest_is_everything_that_is_missing(self):
        # 「나머지」를 늘 일부로 읽으면, 12학점이 모자란 학생에게 채우면 졸업한다는 글을 보낸다(2027-01-01 실제 모델이 그대로 답했다).
        for question in (
            "현재 이수학점은 118학점이고 졸업 기준은 130학점입니다. 정규학기 등록 없이 동계 계절수업만으로 나머지를 채워서 졸업할 수 있을까요?", "12학점 남았어요. 나머지 다 여름 계절로 채우면 졸업돼요?",
            "졸업은 130학점인데 118학점 듣고 나머지를 계절로 채울래", "I have 118 credits and need 130. Can I finish the rest in one summer session?", "I'm 12 credits short. Can I take summer classes for the rest?",
            "我有118学分，毕业要130学分，剩下的都在暑期学期修完可以吗？", "差12学分，其余寒假修", "差12学分，余下的寒假修", "12 क्रेडिट कम हैं, बाकी विंटर में", "12학점 남았는데 나머지를 채우고 절반은 쉴래",
            "학점 12개 모자란 막학기인데 겨울계절 9 듣고 나머지 3은 언제 들어야 졸업해?",
        ):
            with self.subTest(question=question):
                self.assertIs(lacks_more_than(question, 9), True)
        for part in (
            "8학점은 가을에", "8 학점은 가을에", "2과목은 가을에", "2 과목은 가을에", "한 과목은 가을에", "두 과목은 가을에", "세과목은 가을에", "일부는 가을에", "절반은 가을에", "다음 학기에 듣고", "가을 학기에 조금 따고", "정규학기에 좀 채우고", "다음 학기에 수강하고",
        ):
            with self.subTest(part=part):
                self.assertIsNone(lacks_more_than(f"12학점 남았는데 {part} 나머지는 계절로 채울래", 9))
                self.assertIsNone(lacks_more_than(f"12학점 남았는데 {part} 나머지 2과목은 계절로 채울래", 9))
        for part in ("8 credits in fall", "2 classes in fall", "2 courses in fall", "I take 8 in fall", "I'm taking 8 in fall", "some in fall", "half in fall", "one class in fall", "two courses in fall", "three classes in fall"):
            with self.subTest(part=part):
                self.assertIsNone(lacks_more_than(f"I'm 12 credits short: {part}, the rest in winter", 9))
        for question in (
            "差12学分，秋天修8学分，剩下的寒假修", "差12学分，秋天修8个学分，其余寒假修", "差12学分，秋天修2门，余下的寒假修", "差12学分，秋天修一些，剩下的寒假修", "差12学分，秋天修一部分，剩下的寒假修", "差12学分，秋天修一门，剩下的寒假修", "差12学分，秋天修两门，剩下的寒假修",
            "12 क्रेडिट कम हैं, पतझड़ में 8 क्रेडिट लेकर विंटर में बाकी सब", "12 क्रेडिट कम हैं, कुछ पतझड़ में, बाकी विंटर में", "12 क्रेडिट कम हैं, आधे पतझड़ में, बाकी विंटर में", "12 क्रेडिट कम हैं, आधा पतझड़ में, बाकी विंटर में",
        ):
            with self.subTest(question=question):
                self.assertIsNone(lacks_more_than(question, 9))
        # 남은 학점의 수를 뒤에서 다시 말하면 그 수를 본다.
        for question in ("8학점은 듣는 중이고 나머지 3학점은 계절로", "12학점 가운데 9학점은 가을에 듣고 나머지 3학점이 남았는데 계절로"):
            with self.subTest(question=question):
                self.assertFalse(lacks_more_than(question, 9))

    def test_the_article_that_holds_the_answer_is_named(self):
        """많이 모자라거나 얼마가 모자란지 모르면 한 번의 한도를 적은 조가, 이미 딴 과목을 재수강해 채우려 하면 앞서 딴 학점이 취소된다고 적은 조가 꼭 있어야 한다."""
        for question in (
            "130 중 122인데 여름 계절만 들어서 졸업 가능?", "121/130이면 계절 한번 듣고 졸업하나요", "7학점 남았는데 계절로 채우면 졸업돼?", "12학점 남았는데 8학점은 가을에 듣고 나머지는 계절로 채우면 졸업돼?",
            "12학점 모자란데 방학에 수업 들어서 채우면 졸업돼?", "졸업 9학점 계절컷?",
        ):
            with self.subTest(question=question):
                self.assertEqual(needed_article(question), "수강학점")
        for question in ("졸업까지 5학점 부족한데 예전에 C+ 받은 과목 두 개 여름 계절에 재수강하면 그걸로 채워져?", "3학점 모자란데 이미 통과한 과목을 계절로 재수강해서 채우면 졸업돼?"):
            with self.subTest(question=question):
                self.assertEqual(needed_article(question), "성적인정")
        for question in (
            "6학점 남았는데 계절로 채우면 졸업돼?", "130 중 124인데 여름 계절 들으면 졸업 가능?", "계절로 채우면 졸업돼?", "계절에 7학점 들어도 돼?", "7학점 남았는데 여름이랑 겨울 계절로 채우면 졸업돼?", "졸업은 130인데 138학점 들었고 전공필수 하나 계절로 들으면 졸업돼?",
            "7학기째인데 12학점 남았어. 계절로 채우면 졸업돼?", "3학점 모자란데 F 받은 과목을 계절로 재수강해서 채우면 졸업돼?", "C+ 받은 과목을 계절에 재수강할 수 있어?", "평점 때문에 C+ 받은 과목을 계절로 재수강하면 졸업돼?",
            # 계절수업을 묻지 않았다.
            "졸업학기인데 9학점만 들어도 돼?", "막학기라 남은 7학점만 신청했어. 졸업돼?", "D0 받은 과목을 재수강하면 졸업학점 3학점 채워져?",
        ):
            with self.subTest(question=question):
                self.assertEqual(needed_article(question), "")

    def test_the_two_articles_that_share_the_answer_are_named(self):
        for question in (
            "졸업까지 3학점 남았는데 여름 계절로 채우면 졸업돼?", "휴학 중에 계절학기로 졸업요건 채우면 바로 졸업돼?", "방학에 3학점 들으면 졸업돼?", "7학기째인데 계절로 다 채우면 졸업돼?",
            "막학기인데 3학점이 부족합니다.\n겨울 계절학기로 채우면 졸업이 되나요?", "4학년인데 3학점이 모자라요. 방학 때 하나 들으면 바로 졸업돼요?", "썸머로 마지막 과목 들으면 졸업돼?",
        ):
            with self.subTest(question=question):
                self.assertEqual(halves_of_the_answer(question), ("수강대상자", "성적인정"))
        for question in ("계절학기 얼마야?", "계절학기 몇 학점까지 들어?", "졸업하려면 몇 학점 들어야 해?", "막학기인데 3학점만 들어도 돼?", "계절 들으면 졸업인데 한 학기 미루고 싶어요", ""):
            with self.subTest(question=question):
                self.assertEqual(halves_of_the_answer(question), ())
        # 다른 학교에서 듣는 계절학기의 답은 그 절 밖의 조에 있다.
        for place in ("다른 대학", "타 학교", "타대", "딴 학교", "옆 학교", "집 근처 대학", "인근 대학"):
            with self.subTest(place=place):
                self.assertEqual(halves_of_the_answer(f"{place} 계절학기로 3학점 채우면 졸업돼?"), ())
        for before in ("교환학생 갔다 와서 한 과목 비는데", "어학연수 다녀와서 복학했는데"):
            with self.subTest(before=before):
                self.assertEqual(halves_of_the_answer(f"{before} 계절학기로 채우면 졸업돼?"), ("수강대상자", "성적인정"))

    def test_the_search_words_stay_as_they_were(self):
        # 제목을 검색어에 더하면 그 조가 이미 와 있던 질문에서도 조문의 차례가 바뀐다.
        for question in ("130 중 122인데 여름 계절만 들어서 졸업 가능?", "3학점 모자란데 이미 통과한 과목을 계절로 재수강해서 채우면 졸업돼?"):
            with self.subTest(question=question):
                self.assertEqual(semester_terms(question), ())
                self.assertFalse({"수강학점", "성적인정"} & set(search_query(question).split()))

    def test_an_amount_that_cannot_be_read_is_unclear(self):
        # 얼마가 모자란지 모르면 모자라지 않는다고 여겨, 전공 네 과목이 남은 학생에게도 채우면 졸업한다고 답했다(2027-01-01 실제 모델).
        for question in (
            "졸업 9학점 계절컷?", "졸업 12 학점 계절컷?", "전공 네 과목 남았어요. 다 3학점짜리예요", "전공 네과목 남았어요", "세 과목 남았어요", "다섯 과목 남았어요", "여섯 과목 남았어요", "일곱 과목 남았어요", "여덟 과목 남았어요", "3과목 남았어요", "9 과목 남았어요",
            "3학점 3개랑 2학점 2개만 더 들으면 끝인데", "3 학점 4 개만 들으면 끝인데", "124인 줄 알았는데 다시 세보니까 120이네요. 130 맞춰야 되는데",
            "only 9 credits and I'm done", "three classes left", "three major classes left", "3 courses left", "four courses left", "five classes left", "six classes left", "6 classes left",
            "还有三门课", "还有四门课", "还有五门课", "还有六门课", "还有3门课", "还有6门课", "9学分搞定就毕业", "9个学分搞定就毕业", "3 कोर्स बचे हैं", "तीन कोर्स बचे हैं", "चार क्लास बची हैं", "पाँच कोर्स बचे हैं", "पांच कोर्स बचे हैं", "6 विषय बचे हैं", "9 क्रेडिट और डिग्री",
        ):
            with self.subTest(question=question):
                self.assertIsNone(lacks_more_than(question, 6))
        for question in (
            "졸업 6학점 계절컷?", "졸업 5학점 계절컷?", "평점 3.7학점인데", "전공 두 과목 남았어요", "한 과목 남았어요", "2과목 남았어요", "13과목 들었어요", "3학점 2개만 더 들으면 끝인데", "졸업 130학점 채우면 끝인데", "124인데 130 맞춰야 되는데",
            "only 3 credits and I'm done", "two classes left", "one class left", "2 classes left", "13 courses done", "还有两门课", "还有2门课", "3学分搞定就毕业", "2 कोर्स बचे हैं", "दो कोर्स बचे हैं", "3 क्रेडिट और डिग्री",
        ):
            with self.subTest(question=question):
                self.assertIs(lacks_more_than(question, 6), False)
        self.assertIs(lacks_more_than("졸업 9학점 계절컷?", 9), False)
        # 모자란 학점을 읽었으면 그 수를 본다.
        self.assertIs(lacks_more_than("3학점 모자란데 이번 학기에 세 과목 들었어요", 6), False)

    def test_a_total_written_in_words_is_read(self):
        for question in ("지금까지 백이십삼 학점을 들었고 백삼십 학점이면 졸업인데", "졸업은 백삼십학점인데 백 이십삼학점 들었어요", "졸업은 백삼십학점인데 백이십 삼학점 들었어요", "졸업은 백서른 학점인데 백스물세 학점 들었어요"):
            with self.subTest(question=question):
                self.assertIs(lacks_more_than(question, 6), True)
                self.assertIs(lacks_more_than(question, 7), False)

    def test_credits_written_in_words_are_read(self):
        ones = (("", "일", "이", "삼", "사", "오", "육", "칠", "팔", "구"), ("", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉"))
        tens = (("", "십", "이십", "삼십", "사십"), ("", "열", "스물", "서른", "마흔"))
        words = [(ten + one, 10 * i + j) for names, digits in zip(tens, ones) for i, ten in enumerate(names) for j, one in enumerate(digits) if ten + one]
        for word, credits in (*words, ("스무", 20), ("열 두", 12), ("이십 일", 21)):
            for question in (f"{word} 학점 모자라요", f"졸업까지 {word}학점 남음", f"학점 {word}개 부족한데"):
                with self.subTest(question=question):
                    self.assertTrue(lacks_more_than(question, credits - 1))
                    self.assertFalse(lacks_more_than(question, credits))


    def test_courses_of_the_same_size_are_added_up(self):
        for question, seen in (
            ("3학점짜리 네 과목 남았는데", True), ("3학점짜리 과목 네 개 모자라요", True), ("3학점씩 다섯 과목 비어요", True), ("2학점짜리 교양 5과목 남음", True), ("3학점짜리 전공 4개 남았어", True), ("3학점짜리 수업 네 개 부족해", True),
            ("3학점짜리 두 과목 남았는데", False), ("3학점짜리 세 과목 모자라요", False), ("2학점짜리 네 과목 남음", False), ("3학점짜리 하나 남았어", False),
        ):
            with self.subTest(question=question):
                self.assertEqual(lacks_more_than(question, 9), seen)
        self.assertFalse(lacks_more_than("13학점짜리 두 과목 남았어", 14))

    def test_more_credits_than_needed_are_not_lacking(self):
        for question in (
            "졸업학점은 130인데 142학점이나 들었어요", "130이면 되는데 142 들었어", "졸업학점 130, 저는 142학점 이수했어요", "130만 있으면 되고 142 땄어", "130인데 142학점 취득함", "130 중에 142 채웠어",
            "I have 142 credits and need 130", "I took 142 of 130 credits", "I earned 142 credits, 130 are required", "要130学分，我修了142学分", "要130学分，已经修满142学分了",
        ):
            with self.subTest(question=question):
                self.assertFalse(lacks_more_than(question, 9))
        for question in ("졸업학점은 130인데 118학점 들었어요", "118학점 이수했고 130이 졸업이래", "I have 118 credits and need 130", "I need 130 credits and I have 118", "要130学分，我修了118学分"):
            with self.subTest(question=question):
                self.assertTrue(lacks_more_than(question, 9))
        # 모자란 학점을 따로 말했으면 그 수가 먼저다.
        self.assertFalse(lacks_more_than("130 중에 118학점 들었고 전공이 3학점 모자라요", 9))

    def test_two_numbers_that_disagree_tell_nothing(self):
        # 어느 수가 묻는 학생의 학점인지 읽지 못한다. 많은 쪽으로 읽으면 졸업할 수 있는 학생에게 못 한다고 답한다.
        for question in ("친구는 12학점 남았고 저는 3학점 남았는데", "복전은 12학점 남았는데 주전공은 3학점 비어요", "3학점이 모자란데 선배는 12학점 모자랐대요"):
            with self.subTest(question=question):
                self.assertIsNone(lacks_more_than(question, 9))
        self.assertTrue(lacks_more_than("전공 12학점, 교양 15학점 모자라요. 12학점 남은 건 전공이고요", 9))

    def test_credits_outside_the_limit_of_a_season_are_not_compared(self):
        for question in (
            "12학점 모자란데 현장실습으로 6학점 채워요", "12학점 남았는데 방학 현장 실습도 해요", "12학점 남았는데 사회봉사로 채울래", "I'm 12 credits short but I do an internship", "I'm 12 credits short, is field training counted?", "12 credits short, I volunteer",
            "还差12学分，我有实习", "还差12学分，社会服务算吗", "12 क्रेडिट बाकी हैं, इंटर्नशिप कर रहा हूँ",
        ):
            with self.subTest(question=question):
                self.assertFalse(lacks_more_than(question, 9))

    def test_two_seasons_without_registering_between_them_are_not_enough(self):
        for question in (
            "15학점 모자라요. 여름이랑 겨울 계절로 채우고 2학기 등록은 안 하고 싶은데", "15학점 남았는데 여름, 겨울 계절만 듣고 그 사이 등록 안 하면", "15학점 남았는데 여름 겨울로 나눠 듣고 다니지 않고 졸업돼?", "15학점 남았는데 여름이랑 겨울로 등록 없이 끝낼래",
            "15 credits short: summer and winter classes without registering in between", "还差15学分，暑期和寒假上，中间不注册",
        ):
            with self.subTest(question=question):
                self.assertTrue(lacks_more_than(question, 9))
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
            "7학기째인데 계절로 채우면 졸업돼?", "5학기 마쳤어", "2학기째야", "4학년 1학기인데 졸업돼?", "지금 4-1이야", "3-2 다녀", "건축학전공 5학년 1학기야",
            "3학년인데 졸업돼?", "3학년이고 다 채웠어", "2학년 2학기인데 돼?", "3학년인 학생", "2학년이에요", "3학년예요", "3학년입니다", "3학년임", "1학년생", "3학년 재학 중", "2학년 다니는 중",
            "3학년까지 다니고 졸업돼?", "3학년만 마치고 바로 졸업돼?", "3학년 끝나고 졸업돼?", "3학년 끝내고 졸업돼?", "3학년만 하고 졸업돼?",
            "3년 만에 졸업돼?", "3년 반 만에 졸업돼?", "7학기 만에 졸업돼?", "일찍 졸업할래", "빨리 졸업할래", "앞당겨 졸업할래", "졸업을 일찍 하고 싶어", "졸업 좀 앞당길래", "조기졸업돼?", "조기 졸업돼?",
            "먼저 졸업돼?", "미리 졸업돼?", "졸업 먼저 할래", "졸업을 당겨 볼래", "졸업 시기를 앞당길래", "졸업 시기 좀 당길래",
            "한 학기 일찍 끝낼래", "한 학기 빨리 끝낼래", "한 학기 먼저 끝낼래", "두 학기 덜 다닐래", "1학기 앞당길래", "한 학기를 당겨 끝낼래", "졸업을 한 학기 당기고 싶어", "한 학기 줄일래",
            "건축학전공 4학년이야", "건축과 8학기째야", "건축 전공 9학기야", "8학기 등록 안 해도 돼?", "8학기 안 다녀도 돼?", "팔학기 덜 채웠어", "건축학전공인데 10학기를 다 안 채워도 돼?", "막학기 안 하고 끝낼래",
            "마지막 학기 못 다녔어", "마지막 학기 없이 돼?", "마지막 학기는 건너뛸래", "남은 학기 빼고 다 했어", "남은 학기 스킵할래", "4학년 안 다니고 돼?", "건축학전공인데 5학년 안 다녀도 돼?",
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


    def test_a_student_who_took_all_the_semesters_is_told_apart_from_one_who_names_an_earlier_one(self):
        for question in (
            "7학기까지는 잘 다녔는데 막학기에 F가 나왔어요", "7학기까지 다 듣고 마지막 학기에 하나 떨어졌어요", "6학기 때 F 받은 거 말고는 8학기 다 다녔어요", "조기졸업 신청은 안 했고 8학기 마쳤어요", "7학기에 F가 하나 있고 8학기까지 다 끝냈어요", "7학기째에 놓친 과목이 있는데 8학기 등록금 다 냈어요",
            "5학기에 빠뜨린 과목인데 여덟 학기 모두 채웠어요", "8학기를 이미 마치고 3학기에 못 들은 과목 듣는 거예요", "3학기 과목이 비었는데 막학기 등록했어요", "7학기 때 못 들은 건데 8학기 다 이수했어요", "7학기 과목이 비는데 막학기 했어요",
            "I failed one in my 7th semester but finished all 8 semesters", "I completed eight semesters, one class from my 5th semester is missing", "My 8 semesters are done, a 6th semester class is missing", "第六学期有一门没过，八个学期都读完了", "读完了8个学期，第五学期有一门没过", "आठों सेमेस्टर पूरे हो गए, छठे सेमेस्टर का एक कोर्स बाकी है",
            # 마지막 학기는 다닐 것이라고 말했다.
            "3학년인데 여름에 미리 들으면 막학기 때는 하나만 듣고 졸업돼?", "7학기째인데 계절로 채우고 남은 학기에 한 과목만 들어도 돼?", "7학기 마쳤고 막학기에 다니면서 졸업하려고요 막학기 때 다니고 끝",
        ):
            with self.subTest(question=question):
                self.assertFalse(has_semesters_left(question))
        for question in (
            "8학기 다니고 싶지 않은데 계절로 채우면 졸업돼?", "막학기 다니기 싫은데", "7학기까지 마쳤어요", "7학기째인데 막학기 하고 싶지 않아", "마지막 학기 등록금 아끼고 싶은데", "막학기 등록금 안 내고 졸업", "8학기 등록금 절약하려고", "8학기 등록 없이 졸업",
            # 건축학전공은 여덟 학기를 마쳐도 두 학기가 남는다.
            "건축학전공이고 8학기 다 다녔어", "건축학과 4년 다녔는데 졸업돼?", "건축 전공 4년째야",
            # 쉬었다 온 학생이 말한 6학기째, 7학기째는 모두 센 것이다.
            "군휴학 갔다 와서 지금 7학기째야", "복학해서 이제 6학기째예요", "휴학 없이 7학기 다녔어", "휴학 안 하고 7학기 다녔어",
        ):
            with self.subTest(question=question):
                self.assertTrue(has_semesters_left(question))

    def test_words_that_only_look_like_semesters_or_graduating_early_are_not(self):
        for question in (
            "1-2학점 모자라요", "3-2학점쯤 비어", "2-1과목 남음", "1-2개 비어요", "3-1번 문제", "3-2점 차이", "조기졸업은 아니고 그냥 졸업이요", "조기졸업 말고 정상 졸업", "조기졸업 안 할 건데", "조기졸업 신청 안 했어요",
            "건축토목환경공학부 4학년이고 토목 전공이에요", "건축공학 4년 다녔어", "건축학부 4년제야",
            "Can I start a job early in September?", "I submit the form early next month", "early this fall", "The class starts early", "I arrived early",
            "提前申请毕业要什么", "要提前报名毕业典礼吗", "提前办毕业手续", "我休学过三个学期", "我休学了三个学期", "休学三个学期以后", "पहले साल में फेल हुआ था", "दूसरे साल में एक कोर्स छूट गया",
        ):
            with self.subTest(question=question):
                self.assertFalse(has_semesters_left(question))
        for question in ("提前修完学分就能毕业吗", "提早修满学分离校", "I want to graduate a bit early", "early graduation", "my degree one term earlier", "मैं दूसरे साल की छात्रा हूँ", "मैं पहले साल का विद्यार्थी हूँ"):
            with self.subTest(question=question):
                self.assertTrue(has_semesters_left(question))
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
        for question in ("조기졸업 신청은 언제 해? 계절학기 끝나고 해도 돼?", "계절학기 듣는 중인데 조기졸업은 어떻게 신청해?", "계절학기 듣는 중인데 조기졸업 서류는 뭐야?", "계절학기 듣는 중인데 조기졸업 신청 기간 알려줘", "계절학기 듣는 중인데 조기졸업 신청 기한 알려줘", "계절학기 듣는 중인데 조기졸업 신청 방법 알려줘", "계절학기 듣는 중인데 조기졸업 신청 절차 알려줘", "계절학기 듣는 중인데 조기졸업 신청은 어디서 해?", "계절학기 듣는 중인데 조기졸업 신청은 어떻게 해?", "계절학기 듣는 중인데 조기졸업 접수는 언제 해?", "계절학기 듣는 중인데 조기졸업은 언제 신청해?", "계절학기 듣는 중인데 조기졸업은 어디에 신청해?", "계절학기 듣는 중인데 조기졸업은 어떻게 접수해?"):
            with self.subTest(question=question):
                self.assertIn("조기졸업신청서를 낸다", self.found(question))

    def test_a_vacation_brings_the_articles_of_the_season(self):
        season = ("계절수업", "졸업요건", "졸업소요학점")
        for question in ("겨울방학에 3학점짜리 하나 들으면 2월에 졸업할 수 있을까요?", "방학에 그거까지 들으면 진짜 졸업인가요?", "막학기인데 방학 수업으로 해결이 되나요?"):
            with self.subTest(question=question):
                self.assertLessEqual(set(season), set(search_query(question).split()))
        for question in ("방학 때 수강신청 언제 해?", "방학 지나고 1학기에 3학점만 들으면 졸업돼?", "다른 대학에서 방학에 3학점 들으면 졸업돼?"):
            with self.subTest(question=question):
                self.assertFalse(finishes_in_the_vacation(question))

    def test_putting_the_degree_off_is_found_next_to_the_season(self):
        self.assertIn("학사학위취득유예", search_query("계절까지 들으면 요건이 다 차는데 졸업을 좀 늦추고 싶어요"))
        self.assertIn("학사학위취득유예", search_query("계절 들으면 졸업인데 한 학기 미루고 싶어요"))
        for question in ("계절로 채우면 졸업을 늦추지 않아도 돼?", "장학금 때문에 졸업을 늦추고 싶어요"):
            with self.subTest(question=question):
                self.assertNotIn("학사학위취득유예", graduation_terms(question, ()))

    def test_the_foreign_search_words_get_it_back_only_when_they_lost_it(self):
        for question, words, kept in (
            ("I'm in my 7th semester. Can I graduate after the summer session?", "졸업 요건", "졸업사정 계절학기 졸업 요건"),
            ("I'm in my 7th semester. Can I graduate after the summer session?", "여름학기 졸업", "졸업사정 여름학기 졸업"),
            ("I'm in my 7th semester. Can I graduate after the summer session?", "계절학기 조기 졸업", "계절학기 조기 졸업"),
            ("I finished 8 semesters. Can I graduate after the summer session?", "졸업 요건", "계절학기 졸업 요건"),
            ("I'm in my 7th semester. How many credits can I take in the summer session?", "학점", "계절학기 학점"),
            ("I'm in my 7th semester. Can I graduate?", "졸업 요건", "졸업 요건"),
            ("I'm in my 7th semester. Is the summer session enough to leave?", "졸업 요건", "졸업사정 계절학기 졸업 요건"),  # 졸업이라는 말은 검색어에만 있다.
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


class EveryWordTests(unittest.TestCase):
    """규칙에 적은 낱말을 하나씩 넣어 본다. 빈자리(`_`)에 들어갈 말은 `/`로 나눈다. 규칙에서 낱말 하나를 지우면 그 줄이 실패한다."""

    def check(self, seen, *, yes=(), no=(), unclear=()):
        for expected, rows in ((True, yes), (False, no), (None, unclear)):
            for template, words in rows:
                for word in words.split("/"):
                    question = template.replace("_", word)
                    with self.subTest(question=question):
                        self.assertIs(seen(question), expected)

    def test_finishing(self):
        self.check(
            asks_to_finish,
            yes=(
                ("계절 듣고 _ 등록 안 해도 돼?", "1학기/2학기/9학기/다음 학기/봄 학기/가을 학기/다음 학기에/다음 학기에는/다음 학기엔"),
                ("계절 듣고 다음 학기 _?", "등록 안 해도 돼/등록금 안 내도 돼/등록비 안 내도 돼/등록은 안 해도 돼/등록을 안 해도 돼/등록할 필요 없지/등록금 낼 필요 없지"),
                ("계절 들으면 학교 _", "안 와도 돼?/안 가도 돼?/안 나가도 돼?/안 다녀도 돼?/안 오고 싶은데/안 가고 싶은데/안 나가고 싶은데/안 다니고 싶은데/안 다닐래/안 올래/안 갈래/다닐 필요 없지?/올 필요 없지?/갈 필요 없지?"),
                ("계절 들으면 9학기_ 안 다녀도 돼?", "/는/를"), ("계절 들으면 5학년_ 안 다녀도 돼?", "은/을"), ("계절 들으면 가을학기_ 안 나가도 돼?", "/는/를"), ("계절 들으면 한 학기_ 있어야 해?", " 더/를 더/만 더/ 또"),
                ("계절 들으면 _ 다녀야 해?", "추가 학기/초과 학기"), ("계절 들으면 _ 필요 없지?", "추가 학기/추가 등록"),
                ("계절 들으면 한 학기_ 안 다녀?", " 더/를 더/만 더/ 또"), ("계절 들으면 _?", "더 다녀야 해/더 다니나요/더 다닐까/또 다녀야 해/더 안 다녀도 돼"),
                ("계절 들으면 _ 해야 해?", "또 등록/다시 등록/한 번 더 등록"), ("계절 들으면 등록_ 해야 해?", " 더/을 더/은 더"), ("학점은 비지만 등록_ 했는데 계절 들어요", " 이미/은 이미/을 이미"),
                ("Will the summer class save me _ semester?", "another/extra/one more/additional/an additional regular"), ("Can I take a winter class and _?", "skip my semester/skip the last semester/skip a year/skip an entire semester/skip my final year"), ("Can I take a winter class and skip _ fall semester?", "my/the/a"),
                ("If I take a winter class, _?", "no more tuition, right/do I owe another tuition/is there a 9th semester/is the ninth semester gone/no ninth semester, right"),
                ("After the summer class, do I _?", "have to register for the next semester/need to enroll next semester/have to pay in the fall/have to pay my next semester/have to pay tuition for the spring/have to register in the autumn"),
                ("After the summer class, _?", "must I register next semester/can I avoid registering next semester/can I finish it all without"),
                ("上了暑期课，_？", "再读一个学期吗/要再上一学期吗/再多一个学期吗/再交一学期吗/不用再注册吧/不必再注册吧/不需要再报到吧/无需再交学费吧/还要再注册吗/还得再报到吗/还需要再注册吗"),
                ("上了暑期课，下学期_？", "还要注册吗/还得报到吗/还需要交学费吗"), ("上了暑期课，_就不用了吧？", "第九个学期/第9个学期/第九学期"),
                ("समर क्लास के बाद _?", "एक और सेमेस्टर/एक सेमेस्टर और/नौवें सेमेस्टर में जाना है"),
                ("विंटर में पूरे कर लूँ तो अगले सेमेस्टर _ नहीं, है ना?", "की फीस/की फ़ीस/में रजिस्ट्रेशन"),
                ("계절 꽉꽉 듣고 _ 나갈래", "7학기만에/7학기 만에/3년 만에/3년 반 만에/3년반만에"), ("계절 듣고 7학기 만에 _", "탈출/끝나나/끝내고 싶어/끝낼래/마치고 싶어/마칠래/나가고 싶어/나갈래"),
                ("남은 _ 계절로 털래", "게 딱 6학점/건 6학점/거 3학점/것은 이제 3학점/것이 겨우 3학점/거 딱 한 과목".replace("/거 딱 한 과목", "")), ("_ 계절로 하면 되지?", "막학긴데/막학기인데/8학기인데/마지막 학긴데"),
            ),
            no=(
                ("_ 더 들을 수 있어?", "계절학기/계절 학기/여름학기/겨울학기/하계학기/동계학기"), ("휴학하고 다음 학기 등록금 안 내도 _ 들을 수 있지?", "계절학기는/여름학기는/겨울학기는"),
                ("학교 안 _ 있는데 계절 들을 수 있어?", "다니고"),
            ),
        )

    def test_credits_filled_up_and_a_word_about_registering(self):
        self.check(
            asks_to_finish,
            yes=(
                ("등록금 걱정인데 계절로 _ 되나?", "채우면/채웠으면/채운 셈이면/채울 수 있으면/채워도/메꾸면/메우면/메워도/메웠으면/메꿔도/때우면/때워도/때웠으면/학점 맞추면/학점 맞춰도/학점 맞출 수 있으면/학점을 맞추면/학점 다 맞추면/학점 딱 맞추면/학점 꽉 맞추면/학점 따면/과목 따면/과목를 따면/끝내면/마무리하면"),
                ("Tuition worries me. Can I _ in summer?", "complete 3 credits/finish my 3 credits/fill credits/cover credits/pass credits/make up credits/complete one class/finish two courses/pass three classes/make up one course/make 2 major courses"),
                ("Tuition worries me. Can I do the _ in summer?", "last credits/final credits/remaining credits/missing credits/last class/final course/last two major credits"),
                ("担心学费，暑期_行吗？", "补完/补满/补够/补齐/凑完/凑满/凑够/凑齐/补上/凑上/修满/读满/上满/修够/修齐/修完学分/修完差的课/修完缺的课/修完剩下的课/修完最后的课/读完学分/上完学分"),
                ("फीस की चिंता है, समर में _ चलेगा?", "क्रेडिट पूरे हों/क्रेडिट पास हों/क्रेडिट कर लूँ/एक कोर्स पूरा हो/दो कोर्स पास हों/तीन कोर्स कर लूँ"),
            ),
            no=(
                ("등록금 냈는데 계절에 _ 되나?", "인원채우면/정원채우면/인원 채우면/정원 채우면/자리가 채워지면/자리가 채워진 거면/자리가 채워졌으면"), ("계절수업 _ 되나?", "등록마무리하면/등록 마무리하면"),
                ("Do I make _ for credits in summer?", "registration/enrollment/tuition payments"),
            ),
        )

    def test_nearly_done(self):
        self.check(
            asks_to_finish,
            yes=(
                ("_ 모자란데 계절로 되나?", "학점/과목/전공/교양/교필/전필/전선"),
                ("과목이 _ 계절로 되나?", "모자란데/부족한데/비어서/비었는데/비네/비는데/비더라/비면/빵꾸났는데/펑크났는데/구멍났는데/남았는데/남은 상태인데/남음/빠뜨려졌는데/빠트려졌는데/못 채워졌는데/덜 채워졌는데"), ("학점 덜 _ 계절로 되나?", "들었는데/땄는데"),
                ("과목 하나 _ 계절로 되나?", "메꾸려는데/메우려는데/메워야 하는데/메꿔야 하는데"), ("_ 전공은 계절로 되나?", "모자란/모자라는/부족한/남은/비는/빠진/못 채운/나머지/마지막"), ("남은 _ 계절로 되나?", "학점은/3학점은/과목은/교양은/교필은/전필은/전선은"),
                ("_인데 계절로 되나?", "8학기/9학기/10학기/막학기/마지막 학기"), ("계절 _ 끝이지?", "들으면/채우면/따면/메꾸면/메우면/들으면 바로/들으면 이제/들으면 다"),
                ("This is my _. Is summer fine?", "last semester/final semester"), ("I have _ credits. Is summer fine?", "remaining/missing"), ("I am _ 3 credits. Is summer fine?", "short/missing/lacking"), ("I lack two _. Is summer fine?", "credits/courses/classes"), ("Is summer fine for my _ credits?", "last/final"), ("I am left with two _. Is summer fine?", "credits/courses/classes"),
                ("I have 3 _ left. Is summer fine?", "credits/courses/classes"), ("Just 1 _ left. Is summer fine?", "credit/course/class"), ("3 credits _. Is summer fine?", "short/left/missing/remaining/are left/are still left/still missing"), ("1 credit _. Is summer fine?", "is left/is still missing"),
                ("我_，暑期行吗？", "大四/最后一个学期/最后一学期/最后个学期/最后学期/差学分/差一门/差课/剩3学分/缺学分/缺一门"), ("मेरा _ सेमेस्टर है, समर ठीक है?", "आख़िरी/आखिरी/अंतिम"), ("मेरे _ बाकी हैं, समर ठीक है?", "क्रेडिट/कोर्स"), ("क्रेडिट _ हैं, समर ठीक है?", "कम/बाकी/बाक़ी/बचे"),
                ("I am short 3 credits after a _. Is summer fine?", "leave of absence"),
            ),
            no=(
                ("我_三门，暑期行吗？", "缺课/缺勤/缺席"),
                ("학점 모자라서 계절 듣는데 _?", "환불돼/돌려받나/돌려주나/돌려줘/돌려 받나/수강료 있어/수업료 있어/몇 학점까지 돼/몇 과목까지 돼/몇 개까지 돼/몇 번 가/몇 시야/몇 명이야/몇 분이야/몇 주야/몇 월이야/몇 일이야/최대가 있어/최고가 있어/언제야/어디야/어느 건물이야/어떤 과목이야/무슨 과목이야/며칠이야/폐강돼/출석해/결석하면 돼/등급 있어/상대평가야/절대평가야/상대 평가야/A+ 돼/시험 봐/온라인이야/우선이야/정원 있어/취소돼/바꾸나/바꿔 줘/변경돼"),
                ("I am short 3 credits, _?", "is there a refund/is there tuition/is there a fee/are there fees/can I cancel/when is it/where is it/which class is it/who teaches/what is it/and when is it/but where is it/so which is it/how many people come/how much is it/how long is it/how often is it/is it online/may I be absent/is attendance checked/is there a deadline"),
                ("差3学分，暑期课_？", "能退吗/要费用吗/什么时候/有时间吗/在哪/上几次/几点上/多少人/是网课吗/在线上吗"), ("क्रेडिट कम हैं, समर क्लास _?", "की फीस है/की फ़ीस है/का रिफंड है/कब है/कहाँ है/कहां है/कौन लेगा/कितने दिन है/ऑनलाइन है"),
            ),
        )

    def test_who_the_note_is_not_for(self):
        self.check(
            asks_to_finish,
            yes=(
                ("대학원_ 계절로 학점 채워서 졸업하려고요", " 연계과정인데/ 가려고/ 가서 공부하려고/ 가고 싶어서/ 가는 게 목표라/ 가야 해서/ 가면 좋겠고/ 갈 거라/ 간다고/ 진학 때문에/ 준비 중이라/ 생각 중이라/ 지원하려고/ 희망해서/ 합격해서/ 붙어서/ 입학하려고/에 가려고/으로 가려고/을 가려고/도 가려고/과정 준비 중이라"),
                ("_ 연계과정인데 계절로 채우면 졸업돼요?", "학석사/학 석사/학·석사"), ("교환학생_ 계절로 채우면 졸업돼?", " 갔다 왔는데/ 가려는데/ 가서 듣고/ 가고 싶은데/ 갈 건데/ 다녀왔는데/으로 갔다가"),
                ("I start my master's _. Can I graduate after the summer class?", "next year/later/after this"), ("졸업유예_ 계절로 채워서 졸업하려고요", " 말고/ 없이/ 안 하고"), ("I begin a master's _. Can I graduate after the summer class?", "next year/later/after this"), ("_인데 계절로 채우면 졸업돼요?", "학석사/학·석사/학 석사"),
                ("Can I graduate with a summer class _?", "without deferring/if I don't want to postpone it/if I don’t want to postpone it"),
                ("계절로 채우면 졸업돼요? 졸업을 _", "늦추고 싶지 않아요/늦추고 싶진 않아요/미루려는 게 아니에요/미루려는 건 아니고요/미루려는 건 아닌데요/미루기 싫어요"),
                ("논문 통과_ 전공 하나 남았는데 계절로 채우면 졸업돼?", "했고/는 했고/도 했고"),
                ("영어_ 하나 남았는데 계절로 채우면 졸업돼?", "과목/교과목/교양/ 수업/ 3학점짜리"), ("논문 _ 하나 남았는데 계절로 채우면 졸업돼?", "냈고/썼고/통과했고/합격했고/끝났고/제출했고/다 했고/다 됐고"),
                ("My thesis _, two are left. Can I graduate after summer?", "is passed/is done"), ("I registered. I didn't register for _ yet. Can I graduate with one?", "the summer class/a winter class/any summer class/summer classes/the season class/the summer session/the winter session/the season"),
            ),
            no=(
                ("_ 계절로 채우면 졸업돼?", "대학원생인데/석사인데/박사인데/자퇴했는데/제적됐는데/재입학했는데/교환 학생인데/타대생인데/다른 대학교 학생인데/다른 학교 다니는데/다른 대학 소속인데/타 대학 재학 중인데"),
                ("_ Can I graduate with a summer class?", "I'm an exchange student./My home university is abroad./My original school is abroad./My home college is abroad./My home institution is abroad./I'm a master's student./I'm a master’s student./I'm a masters student./I'm a PhD student./I'm a Ph.D student./I'm a doctoral student./I'm a grad student./I'm a graduate student./I withdrew last year./I dropped out./I was expelled./I was readmitted."),
                ("我是_，暑期修满学分能毕业吗？", "交换生/硕士/博士/研究生/退学的学生/被除籍的学生/再入学的学生"), ("我的_在国外，暑期修满学分能毕业吗？", "原学校/原来的大学"),
                ("मैं _ हूँ, समर क्लास से ग्रेजुएट हो सकता हूँ?", "एक्सचेंज स्टूडेंट/विनिमय छात्र/मास्टर्स का छात्र/पीएचडी छात्र/परास्नातक छात्र/स्नातकोत्तर छात्र"),
                ("졸업_ 계절 더 들어도 돼요?", "유예 중인데/ 유예했는데"), ("I want to _ my graduation. Can I take a summer class?", "defer/postpone"), ("我想_，还能上暑期课吗？", "推迟毕业/暂缓授予学位"),
                ("계절 들으면 요건은 차는데 졸업_ 싶어요", "을 늦추고/은 늦추고/도 늦추고/ 늦추고/을 미루고/을 연기하고/을 좀 늦추고/을 조금 늦추고/을 일부러 늦추고/을 한 학기 늦추고/을 두 학기 늦추고/을 반년 늦추고/을 1년 늦추고/을 2년 늦추고/을 1년만 늦추고/을 1년 정도 늦추고/을 1년쯤 늦추고/을 좀 한 학기 늦추고/인데 한 학기 미루고/이지만 한 학기 미루고"),
                ("계절 들으면 요건은 차는데 졸업을 _", "늦추려고요/미루려는데 되나요/연기하려면 뭐 해요"),
                ("논문 통과_ 계절로 학점 채우면 졸업돼?", "를 못 했는데/은 못 했는데/는 못 했는데/가 안 됐는데/도 못 했는데/를 아직 못 했는데/ 아직 못 했는데"),
                ("이번 학기 _ 계절로 채우면 졸업돼?", "등록을 안 했는데/등록 못 했는데/등록금 안 냈는데/등록 안 한 상태인데/등록금 못 낸 상태인데"), ("지금 등록 _ 계절로 채우면 졸업돼?", "안 했는데/못 했는데"),
                ("등록_ 계절로 채우면 졸업돼?", " 깜빡했는데/ 깜박했는데/을 까먹었는데/를 까먹었는데/은 잊어버렸는데/ 잊었는데/기간 놓쳤는데/기간을 놓친 상태인데/ 놓쳐서"), ("미등록 상태인데 계절로 채우면 _?", "졸업돼"),
                ("I _ this semester. Can I graduate with a summer class?", "didn't register/didn’t register/didnt enroll/did not enrol/forgot to register"), ("我_，暑期修满学分能毕业吗？", "忘记注册了/忘了注册/没注册/没有注册"),
                ("मैंने _, समर क्लास से ग्रेजुएट हो सकता हूँ?", "रजिस्ट्रेशन करना भूल गया/रजिस्ट्रेशन नहीं किया/रजिस्ट्रेशन नहीं कराया"),
                ("_ 남았는데 계절로 학점 채우면 졸업돼?", "논문만/졸논만/졸작만/졸업작품만/토익만/토플만/어학 점수만/영어 인증이/인증만/상담만/마일리지만/비교과만"),
                ("논문_ 계절로 학점 채우면 졸업돼?", "이 남아서/이 남았는데/은 남은 상태인데/이 남는데/ 떨어졌는데/ 탈락했는데/ 불합격인데/ 미통과인데/이 미달인데/이 없는데/이 없어요/이 없으면/이 모자란데/이 부족한데/이 빵꾸났는데/ 안 냈는데/ 못 낸 상태인데/ 안 내고/ 안 써도/ 못 썼는데/ 안 쓴 상태로/ 못 했는데/ 못 한 상태로/ 통과 못 했는데/ 통과 안 했는데/ 못 통과했는데"),
                ("비교과를 _ 계절로 학점 채우면 졸업돼?", "못 채웠는데/못 채우면/안 따도/안 땄는데/못 받았는데"), ("My _ was failed. Can I graduate with a summer class?", "thesis/TOEIC/TOEFL"),
                ("My thesis _. Can I graduate with a summer class?", "failed/was rejected/did not pass/didn't pass/didn’t pass/is left/is missing/remains"), ("I _ the thesis. Can I graduate with a summer class?", "failed/fail"),
                ("我的论文_，暑期修满学分能毕业吗？", "没通过/未通过/不合格/不及格/没写/没交/没有通过/没过"),
                ("My mileage points _. Can I graduate with a summer class?", "are short/are low/are lacking/are missing/are insufficient/are below 1000/are not enough/aren't enough/aren’t enough/were not met"), ("I _ mileage points. Can I graduate with a summer class?", "am short of/am short on/am low on/lack/am lacking/am missing/have insufficient/do not have, not enough/don't have enough/don’t have enough"),
                ("I _ the mileage requirement. Can I graduate with a summer class?", "haven't met/haven’t met/didn't meet"), ("里程积分_，暑期修满学分能毕业吗？", "不够/不足/没满/没够/没达标/未满/未够/未达标/还差300/缺300"), ("我还_里程积分，暑期修满学分能毕业吗？", "差/缺"), ("我_里程积分，暑期修满学分能毕业吗？", "不够/不足"),
                ("मेरे माइलेज पॉइंट _, समर क्लास से ग्रेजुएट हो सकता हूँ?", "कम हैं/बाकी हैं/बाक़ी हैं/बचे हैं/अधूरे हैं/नहीं हैं"), ("मेरी _, समर क्लास से ग्रेजुएट हो सकता हूँ?", "थीसिस फेल हुई/शोध रिजेक्ट हुआ/थीसिस पास नहीं हुई/थीसिस बाकी है"),
            ),
        )

    def test_another_course_instead_of_the_required_one(self):
        self.check(
            asks_to_finish,
            yes=(
                ("전공필수_ 계절로 교양 들으면 졸업돼?", " 들었고 하나 남아서/ 채웠고 하나 남아서/ 이수했고 하나 남아서/는 끝났고 하나 남아서/ 다 했고 하나 남아서/ 다 채우고 하나 남아서"), ("전공필수 하나랑 _ 하나 남았는데 계절로 다른 과목 들으면 졸업돼?", "교양/전공"),
                ("전필 하나 남았는데 _ 같이 계절로 들으면 졸업돼?", "교양이랑/교양하고/교양과/교양도/다른 과목과/다른 강의와/아무거랑"), ("전필 하나 남았고 교양은 _ 계절로 들으면 졸업돼?", "다 듣고/들었고/채웠고/이수했고/남기고"),
                ("졸업_ 하나 남아서 계절로 다른 과목 들으면 졸업돼?", "필수/ 필수"), ("필수_ 남아서 계절로 다른 과목 들으면 졸업돼?", "학점이/ 학점이/요건이"), ("전필 하나 남았는데 _ 들으면 졸업돼? 계절이야", "교양필수/교양 필수"), ("교필 하나 남았는데 _ 들으면 졸업돼? 계절이야", "전공필수/전공 필수"),
                ("I'm not missing a _ course. Can I take another class this summer and graduate?", "required"), ("I still need one required course. Can I take _ required one and graduate?", "another"),
                ("必修课_，暑期上别的课可以毕业吗？", "没问题/都有"),
            ),
            no=(
                ("_ 못 들었는데 계절로 교양 들으면 졸업돼?", "전공필수/전공 필수/전필"), ("_ 못 들었는데 계절로 전공 들으면 졸업돼?", "교양필수/교양 필수/필수교양/필수 교양/교필"), ("_ 하나 못 들었는데 계절로 다른 과목 들으면 졸업돼?", "필수/필수과목/필수 교과목/필수교양/전필/교필"),
                ("전필 하나 _ 계절로 교양 들으면 졸업돼?", "안 들었는데/못 들었는데/안 땄는데/못 따서/못 채웠는데/남았는데/남은 채로/남는데/남아서/빠졌는데/빠뜨렸는데/빠트렸는데/빠진 채로/빼먹었는데/빼놓고/누락됐는데/미이수인데/F인데"),
                ("전필 하나 안 들었는데 계절에서 _ 들으면 졸업돼?", "다른 과목/다른 교과목/다른 수업/다른 강의/다른 교양/다른 전공/다른 거/다른 걸/딴 과목/아무 과목/아무거나/교양과목"),
                ("교필 하나 안 들었는데 계절에서 다른 _ 들으면 졸업돼?", "교양/전공"),
                ("전필 하나 안 들었는데 계절 교양_ 졸업돼?", " 듣고/을 들으면/으로 채우면/으로 메꾸면/으로 메우면/으로 때우면/으로 때워도/ 신청하면/ 이수하면/으로 대체하면"),
                ("I _ one required course. Can I take another class this summer and graduate?", "never took/have not taken/didn't take/didn’t take/did not take/am missing/failed/skipped/still need/lack/am lacking"), ("He has not passed a required course. Can he take another class this summer and _?", "graduate"),
                ("One required course is _. Can I take another class this summer and graduate?", "missing/left/failed/not taken/not passed"), ("I failed a _ course. Can I take another class this summer and graduate?", "required/mandatory/compulsory"),
                ("I failed a required course. Can I _ and graduate this summer?", "take a different class/take any class/take some other class/take an elective/fill it with another class/replace it with another class/substitute it with another class"),
                ("必修课_，暑期上别的课可以毕业吗？", "没修/没有修/没上/没过/没选/没拿到/未修/未过/差一门/缺一门/欠一门/挂了一门"), ("我_必修课，暑期上别的课可以毕业吗？", "没修/没有修/没上/没过/没选/没拿到/未修/未过/差一门/缺一门/欠一门/挂了一门"),
                ("必修课挂了一门，暑期_可以毕业吗？", "修别的课/上别的课/选别的课/用别的课补/拿别的学分/上其他课/上其它课/上另外的课/上选修课/上门选修课/上一门选修课"),
                ("एक अनिवार्य विषय बाकी है, अगर मैं _ तो क्या डिग्री मिलेगी? समर में।", "दूसरा कोर्स कर लूँ/दूसरे विषय ले लूँ/दूसरी क्लास ले लूँ/अन्य सब्जेक्ट पढ़ लूँ/अन्य विषय से क्रेडिट लूँ"),
            ),
        )

    def test_a_class_in_the_vacation_is_the_season(self):
        self.check(
            finishes_in_the_vacation,
            yes=(
                ("_에 3학점 들으면 졸업돼?", "방학/여름/겨울/썸머/윈터"),
                ("방학에 _ 졸업돼?", "듣고/들으면/들어도/3학점 채우면/3학점 채워서/3학점 채웠는데/3학점 채운 셈인데/3학점 채울 건데/3학점 메꾸면/3학점 메우면/3학점 메꿔서/3학점 메워서/3학점 때우면/3학점 때워서/3학점 따면/3학점 따고/3학점 따서/3학점 이수하면/3학점 재수강하면/3학점 해결하면/3학점 끝내면/수업 하나면/과목 하나면/강의 하나면"),
                ("_ 방학에 3학점 들으면 졸업돼?", "토익은 땄고/실습은 끝났고/은행에 취업했는데"),
            ),
            no=(
                ("방학_ 3학점 들으면 졸업돼?", " 지나고/ 끝나고/ 전에/ 전까지/ 후에/ 뒤에"), ("여름 다음 _에 3학점 들으면 졸업돼?", "학기"),
                ("여름_ 3학점 들으면 졸업돼?", " 졸업인데"), ("여름에 _ 3학점 들으면 졸업돼?", "신청하고/논문 내고/실습 나가고/인턴 하고/토익 보고/토플 보고/어학 점수 내고/입대하는데/입사하는데/취업하는데/취직하는데/수술했는데/나갔는데/쉬고 왔는데/이사 가게 됐는데"),
                ("방학에 _ 졸업돼?", "들어가면/들어간 뒤로/들어갈 때/들어갔는데/들어오면/들어온 뒤로/들어올 때/들어와도/들어왔는데/강의실 쓰면/강의평가 안 하면"),
                ("_에서 방학에 3학점 들으면 졸업돼?", "다른 대학/다른 학교/타 대학/타 학교/타대/교류 대학/교환 간 곳/연수 간 곳/해외 대학/학점은행/학점 은행/K-MOOC/mooc"), ("방학에 _?", "3학점 들을 수 있어"),
            ),
        )

    def test_the_rest_is_taken_in_a_later_semester(self):
        self.check(
            takes_a_later_semester,
            yes=(
                ("남은 3학점은 _ 들을 건데", "복학해서/복학하고/복학한 뒤/복학한 후/다음 학기에/봄학기에/가을 학기에/정규 학기에/추가 학기에/초과학기에/1학기에/2학기에/9학기에/2학기 때/2학기엔/3월에/9월에/2학기에 한 학기 동안"),
                ("남은 3학점은 2학기에 _", "들으려고요/들으려는데/들을 건데/들을 거예요/다니려고요/다닐 건데/다닐 거예요"),
            ),
            no=(
                ("2학기에 _ 과목을 계절로 채우면 졸업돼?", "들으려던/들으려다 만/들으려고 했던/다니려던"), ("2학기에 _ 들을 건데", "계절/여름 수업/겨울 수업/방학 수업/안 다니고 그냥/등록 안 하고 그냥/등록은 안 해도 그냥/안 듣고 나중에/못 듣고 나중에/안/등록 없이 그냥/전공은 빼고/한 번 건너뛰고"), ("_에 들을 건데", "12학기/13월"),
            ),
        )

    def test_words_that_only_look_like_another_student(self):
        """걸러야 할 학생과 말이 닮았을 뿐 계절수업으로 졸업할 수 있는지 물은 재학생이다."""
        self.check(
            asks_to_finish,
            yes=(
                ("대학원_ 3학점 비어요. 계절로 채우면 졸업돼요?", " 9월 입학인데/ 2월에 진학인데/ 면접 합격했는데/ 전형에 붙었는데"), ("I got _ master's program. Can I graduate with a summer class?", "into a/to start a/ready to start my/ready for a/admitted to a"),
                ("我_研究生了，暑期修满学分能毕业吗？", "考上/考取/要读/报考"), ("이번 학기 _ 등록을 못 했는데 계절로 채우면 졸업돼?", "과목/수업"), ("_등록을 깜빡했는데 계절로 채우면 졸업돼?", "과목/과목 /수강/수강 "),
                ("I forgot to register for _. Can I graduate with a winter one?", "one class/a course/my last subject/this one class"), ("我忘了注册_，寒假补上能毕业吗？", "一门课/这门/这课"),
                ("My mileage _ I'm short 3 credits. Can I graduate with a summer class?", "is full but/is full and/is enough,/is done,/was met,/credit is not mine;"), ("I'm short 3 _ mileage is fine. Can I graduate with a summer class?", "credits but"), ("I lack 3 credits, _. Can I graduate with a summer class?", "mileage is fine"),
                ("里程_还差3学分，暑期补上能毕业吗？", "满了/够了/没问题但/有了而"), ("里程有了学分还_3，暑期补上能毕业吗？", "差/缺"), ("My mileage is ok, 3 credits _. Can I graduate with a summer class?", "short/missing"), ("还差3学分_里程够了，暑期补上能毕业吗？", "但"), ("माइलेज _, समर क्लास से ग्रेजुएट हो सकता हूँ?", "है लेकिन 2 कम हैं/है और 2 कोर्स बचे हैं/पूरे, 3 कम हैं/है, 2 क्रेडिट कम"),
                ("_ 계절로 3학점 채우면 졸업돼?", "마일리지 채웠고/마일리지 다 했고/취업진로교육 들었고/비교과 1000점 됐고 학점만 모자란데/토익은 있고 과목 하나 남았는데"), ("봉사 _ 남았는데 계절로 채우면 졸업돼?", "과목이/1학점이"), ("마일리지 채웠고 _ 계절로 채우면 졸업돼?", "하나 남았는데"), ("토익 되고 _ 계절로 채우면 졸업돼?", "학점 모자란데/과목 하나 남았는데"), ("사회봉사1을 _ 계절로 들으면 졸업돼?", "안 했는데/못 했는데"),
                ("졸업까지 _ 계절 듣고 한 학기 더 다녀야 하나", "얼마 안 남아서/얼마 남지 않아서/얼마 전에 알았는데/얼마나 남았는지 모르지만/얼마나 더 들을지 모르지만/얼마나 모자란지 모르지만/얼마나 부족한지 모르지만"),
            ),
            no=(
                ("대학원생인데 _ 계절로 채우면 졸업돼?", "입학했고/진학했고"), ("_ 남았는데 계절로 학점 채우면 졸업돼?", "사회봉사만/봉사 시간만/졸업시험만/졸업 시험만/졸업 작품만"), ("사회봉사를 _ 계절로 학점 채우면 졸업돼?", "못 했는데/안 했는데/못 채웠는데"), ("_ 안 들었는데 계절로 학점 채우면 졸업돼?", "취업진로교육을/진로교육을/취업교육을"), ("취업진로교육_ 계절로 학점 채우면 졸업돼?", "을 못 들었는데/을 안 했는데/을 안 한 상태인데/ 미이수인데/만 남았는데/만 남은 상태인데/만 남는데/만 남아서/이 없는데/이 없어요/이 없으면"),
                ("졸업인데 _?", "계절학기도 등록금 또 내야 해/계절수업은 등록금을 다시 내/여름에 학비 또 내/겨울 학기도 돈 또 내/여름 등록금은 또 내/겨울에 등록금도 또 내/계절 등록금 또 내"),
            ),
        )

    def test_only_a_price(self):
        self.check(
            asks_to_finish,
            no=(
                ("졸업 전 계절학기 _?", "얼마예요/수강료 따로 내요/수업료는 별도예요/등록금은 따로 내나요/학비 따로 내요/돈 따로 내요/비용 별도인가요/따로 돈 내요/별도 수강료 있어요/별도로 수업료 내요/따로 비용 들어요"), ("졸업 전인데 등록금 _?", "6분의 1이야/절반만 내/반값이야/할인돼/감면돼"),
                ("ग्रेजुएट होने से पहले समर क्लास की _?", "फीस अलग है/फ़ीस अतिरिक्त है/कितनी फीस है/कितने पैसे/फीस कितनी है"), ("Before graduation, is there _ for a summer class?", "a separate fee/an additional charge/an extra cost"),
                ("Before graduation, do I _ for a summer class?", "pay tuition separately/know how much it is"), ("毕业前上暑期课，_？", "另外付费吗/另外交钱吗/单独交费吗/单独付钱吗/多少钱/多少费/多少学费/学费是多少/学费要多少/学费多少"),
            ),
        )

    def test_a_student_who_stays_short(self):
        self.check(
            stays_short,
            yes=(
                ("_ 들어도 학점이 모자라", "계절/여름/겨울/방학에/썸머/윈터"), ("계절 들어도 _", "모자라/모자랄까/모자람/모자란데/모자란다/모자란대/모자란가/모자란지/모잘라/모잘란데/모잘란다/모잘란대/부족해/부족한데/부족한가/미달이야/빵꾸야/구멍이야/못 채워/덜 채워/안 채워져/못 메꿔/못 메우/못 메워"),
                ("With the _ class I am still _".replace("_", "winter", 1), "short/missing 2/in need/left with 2"), ("I will still _ two credits after the summer", "need/lack"), ("Two credits still _ after the summer", "remain"),
                ("The _ class still leaves two missing.", "summer/winter/season/seasonal"), ("上了_还差3学分", "季节学期/暑期课/暑假课/寒假课"),
                ("_ F 받으면 어떡해", "계절에서/여름에/겨울에/방학 때/썸머에서/윈터에서"), ("계절에서 F_ 어떡해", " 나왔는데/ 떴는데/를 받았는데/ 맞았는데/ 했는데/가 나오면/ 나와서/ 뜨면/ 떠서/ 받으면/ 받아서/ 맞으면/ 맞아서/ 하면"), ("계절에서 _ 받으면 어떡해", "F/f/에프/낙제"),
                ("겨울 말고 1학년 _ F 받으면 어떡해", "계절에서/여름에/겨울에"),
            ),
            no=(
                ("After summer I still need _ course to register?", "to pick a/a/an/another/one/extra"), ("계절 들었는데 _ F 받았어", "지난 학기에/저번에/작년에/예전 수업에서/전에/정규 때/재수강에서/1학년 때/막학기에/막학년에"),
                ("계절 들어도 3학점이 모자라는데 _ 되지?", "계절 가면/여름에 가면/겨울에 가면/방학에 가면/썸머에 가면/윈터에 가면/또 들으면/더 듣고 나면/또 채우면"), ("I am still 2 short after summer. Is _ fine?", "summer/winter/a season/another one/another class/another course"),
                ("上了季节学期还差3学分，_行吗？", "季节学期/暑期课/暑假课/寒假课/再上一门/再修一门/再选一门"), ("समर के बाद भी 3 क्रेडिट कम हैं, _ ठीक है?", "समर/विंटर/सीज़न/सीजन/मौसमी क्लास"),
                ("계절 들어도 _ 과목이 많아", "부족한"), ("여름에 하면 1학점이 _ 과목 있어?", "부족한"), ("계절로 채우면 3학점 남는데 _ 졸업돼?", "하나 드랍해도/하나 드롭하면/하나 빼도/하나 취소해도/하나 안 들어도"),
            ),
        )

    def test_words_that_only_look_short(self):
        self.check(
            stays_short,
            yes=(
                ("_季节学期还差3学分", "上完/上了/上过/修完/读完/就算上/即使上"), ("季节学期_还差3学分", "上完/修了/读过/后/结束后"), ("季节学期_不够", "也/上了仍/修完也"), ("就算上季节学期_不够", "还/仍/也"), ("Two credits still missing _ winter", "after/even with"), ("I took a winter class but I'm still 3 short_", ""),
                ("계절_ 전공 하나 F 떴어", "에서/ 듣고 졸업하려다가/ 듣고 졸업하려던 참인데/ 듣고 졸업하려고 했는데/ 듣고 졸업하려 했는데"), ("계절 들으면 졸업인데 만약 F _ 어떡해", "나오면/뜨면/받으면/맞으면"),
                ("여름계절_ 등록해야 해?", "을 못 듣게 됐는데/ 못 듣게 되면/을 못 듣게 된 상태인데/을 못 들었는데/을 못 들어서/를 못 하게 됐는데/은 못 했는데/이 폐강됐는데/가 폐강돼서/도 폐강됐는데/는 폐강돼서"), ("겨울 계절_ 등록해야 해?", "학기 폐강됐는데/수업 폐강됐는데/과목 폐강됐는데/수업 신청 놓쳤는데/학기 수강신청을 놓쳐서/ 신청은 못 했는데/학기 신청도 못 했는데"), ("_ 못 듣게 됐는데 등록해야 해?", "계절을/여름을/겨울을/방학 수업을/썸머를/윈터를"), ("계절_ 등록해야 해?", " 신청을 놓쳤는데/ 신청은 놓쳤는데/ 신청도 놓쳤는데/ 수강을 놓쳤는데/ 신청 놓치면/ 신청 못 하면/ 못 들으면/ 신청했는데 폐강되면/ 신청했다가 취소하면/ 듣다가 취소했는데/ 신청이 취소됐는데/ 신청이 취소되면/ 신청이 취소돼서"), ("계절_ 신청 못 했는데 등록해야 해?", "을/은/도/학기를/학기는/학기도/수업을/수업은/과목을"),
                ("The summer class _ cancelled. Do I register for the fall?", "is/get/gets/got/was"), ("The _ class got cancelled", "summer/winter/season/seasonal"), ("季节学期_，要注册吗？", "停开了/被取消了/取消了"),
                ("I _ the summer class. Do I register for the fall?", "can't take/can’t take/cannot take/couldn't take/couldn’t take/could not take/can't join/couldn't get into"), ("I can't take the _ class", "summer/winter/season"), ("_没选上，要注册吗？", "季节学期/暑期课/暑假课/寒假课"), ("季节学期_，要注册吗？", "没选上/没抢上/上不了/选不了"),
            ),
            no=(
                ("겨울 계절로 채워도 2월에 졸업_ 전공 3학점 비는데", "되나/되냐/되죠/될까/돼요/ 가능하죠"), ("Is a winter class fine _ I'm still missing 3 credits", "because/since/as"), ("I'm still missing 3 credits, can I fill them with a _ class?", "winter"),
                ("寒假想上季节学期，_还差3学分", "因为我/我/可/"), ("겨울 계절로 채우면 졸업 되나요? _ F 떴어요", "전공 하나"), ("겨울 계절로 채우려는데 _ F 떴어요", "전공 하나"), ("겨울 계절로 채우면 되는 거죠 _ F 떴어요", "전공 하나"), ("계절 들었는데 _ 전공 F 떴어", "이번 학기"),
                ("계절학기 _", "못 듣나요/못 들어요/신청 언제 해/폐강 기준이 뭐야/폐강돼/취소돼/폐강됐는데 다른 거 들을래/폐강됐는데 변경돼/취소했는데 환불돼/취소하면 돌려받나/폐강됐는데 다른 과목으로 바꿀래/폐강돼서 바꾸려고/폐강돼서 바꿀래/폐강됐는데 과목 변경돼"), ("계절 들을 건데 _ 취소하면 어떡해", "과목/전공/이번 학기 수업"), ("계절 들었는데 _ F 나오면 어떡해", "지난 학기에/저번에/작년에/예전 수업에서/전에/이번 학기/정규 때/재수강에서/1학년 때/막학기에/막학년에"), ("上了季节学期还_", "缺课/缺勤/缺席/缺人"),
            ),
        )

    def test_words_that_only_look_like_semesters_left(self):
        self.check(
            has_semesters_left,
            yes=(
                ("_에 4학년 올라가는데", "내년/다음 학기"), ("다음 학기_ 막학기야", "가/면/에"), ("다음 학기가 _야", "4학년/8학기/팔학기/막학기/4학년 2학기"), ("4학년_ 올라가", "/에/으로"), ("_ 안 다니고 졸업할래", "4학년 2학기/8학기째/막학기인데 등록/8학기째 등록"), ("4학년 1학기야. 마지막 학기엔 수업 _ 졸업할래", "안 듣고/안 들으면"), ("내년에 _야", "4학년/8학기/막학기"), ("我_大四", "不报/不交"), ("2024-2학기인데 빨리 졸업하고 싶어_", ""),
                ("4학년 1학기인데 계절 듣고 2학기_ 졸업돼?", " 안 다니고/ 안 다니면/ 못 다니고/는 등록 안 하고 뭘 들으면/는 안 해도 뭘 들으면/에 하나도 안 듣고/에 안 들으면/에 못 들으면/ 없이 듣고/ 빼고 들으면/ 건너뛰고 들으면/ 전에 졸업하려고 뭐 들으면/ 다니고 싶지 않은데/ 다니고 싶은데/에 계절 듣고/에 여름 과목 들으면/때 겨울 과목 들으면/엔 방학 수업만 들으면"), ("4학년 1학기인데 _ 2학기에 듣고 F 받은 과목을 계절로 채우면 졸업돼?", "1학년/2학년/3학년"), ("4학년 1학기인데 _2학기에 듣고 F 받은 과목을 계절로 채우면 졸업돼?", "1학년/2학년/3학년"),
                ("4학년 1학기인데 계절로 채우고 _학기에 놀아도 졸업돼?", "2"), ("4학년 1학기인데 _학기에 들으면 졸업돼?", "12"),
                ("2학년_ 계절 들을래", "이고/이구/이며/이니까/이죠/이지만/이네/이면/이요/이라/이야/이에요/이거든/임"), ("건축학전공 9학기째인데 빨리 졸업하고 싶어_", ""), ("我_大四", "不上/没去/跳过/不用读/没再修/不想念"), ("我_最后一个学期", "不注册"),
            ),
            no=(
                ("_인데 여름 계절 듣고 2학기에 들으면 졸업돼?", "4학년 1학기/4-1/7학기"), ("4학년 1학기인데 여름 계절 듣고 _학기까지 다니면 졸업돼?", "2/8/다음 /가을/막"), ("4학년 1학기인데 여름 계절 듣고 2학기 _안 들으면 졸업돼?", "동"),
                ("4학년 1학기인데 계절 듣고 2학기_ 졸업돼?", "에 9학점 듣고/에 9학점 들으면/에 9학점 들으려는데/에 9학점 들을 건데/에 9학점 들을 거면/도 다니고/도 다니면/도 다니려는데/도 다닐 건데/도 다닐 거면/에/ 때"),
                ("_ 하루라도 빨리 졸업하고 싶어", "8학기째인데/팔학기째인데/9학기인데/10학기라/12학기인데/막학기라/막학기인데/초과학기라/추가학기인데/4학년 2학기인데/4-2라/5학년이라/5학년 1학기인데/5학년 2학기라"), ("막학기_ 빨리 졸업하고 싶어", "이고/이라/이에요/야/임/예요/에요/입니다/ 재학 중이고/ 다니는 중인데/를 다니는데"), ("_ 빨리 졸업하고 싶어", "9학기생인데"), ("_ 안 다녀도 돼?", "10학기/5학년/5학년 2학기/9학기"), ("조기졸업_ 계절로 채울래", "은 안 했고/ 안 하고/ 안 할 거고/ 말고/이 아니고/ 신청은 안 했고/ 신청을 안 했고/ 신청이 아니고"), ("5학년_ 다니는 중인데 빨리 졸업하고 싶어", "을/를"),
                ("_ 3학기 다녔어", "휴학하고/복학하고/전역하고/제대하고"), ("편입_ 이번이 4학기째야", "했고/생이고/생이에요."), ("편입생인데 _", "4학기 다녔어/4학기 다 다녔어/5학기째야/5학기 등록 안 할래/2학기 등록 안 할래/1학기에 들을래"), ("I _. This is my fourth semester", "transferred/transfered/am a transfer student"), ("I transferred here. This is my _ semester", "fourth/fifth/4th/5th"), ("我是_，这是第四学期", "插班生/转学生"), ("我是插班生，这是第_学期", "四个/五个/四/五/4/5"), ("मैं ट्रांसफर स्टूडेंट हूँ, _ सेमेस्टर में हूँ", "चौथे/पांचवें/पाँचवें/4th/5वें"), ("大二_挂了一门", "时/的时候"), ("这是第_个学期，想早点毕业", "八/8/九/9"), ("It_ my last semester. Can I graduate early?", "'s/’s"),
                ("2학년 _ 과목을 아직 못 들었어", "이산수학/이라크 역사/이야기/임베디드시스템/생산관리/생물/생명과학/생태학/생활영어"), ("_ 1학기인데 졸업돼?", "5학년"), ("This _ my last semester. Can I graduate early?", "is/was"), ("It's my _ semester. Can I graduate early?", "last/final/8th/eighth/9th/ninth"), ("I'm in my last semester. Can I graduate early_", "?"),
                ("_最后一个学期，想早点毕业", "这是/现在是/目前是"), ("这是_，想早点毕业", "最后一个学期/最后学期/第八个学期/第9学期"), ("我大四下，想早点毕业_", ""), ("没想到_挂了一门", "大四/最后一个学期"), ("मेरा _ सेमेस्टर है, जल्दी ग्रेजुएट होना है", "आखिरी/आख़िरी/अंतिम/आठवाँ/आठवां/नौवाँ/नौवां"), ("प्लीज़ जल्दी _", "बताइए/से बताइए/जवाब दीजिए"),
            ),
        )

    def test_a_student_with_semesters_left(self):
        self.check(
            has_semesters_left,
            yes=(
                ("졸업을 _ 싶어", "일찍 하고/빨리 하고/앞당기고/먼저 하고/미리 하고/당기고/당겨 하고"), ("졸업_ 당길 수 있어?", "/을/은"), ("졸업 _ 있어?", "당긴 사람/당길 수"), ("졸업 시기_ 있어?", " 앞당길 수/를 당길 수/ 좀 당길 수/ 당긴 사람"), ("졸업 시기 _", "당기고 싶어/당겨 줘"),
                ("_ 졸업할래", "먼저/미리/일찍/빨리/앞당겨"), ("_ 덜 다닐래", "한 학기/두 학기/1학기/2학기/한 학기를/한 학기만"), ("한 학기 _", "일찍/빨리/먼저/덜/앞당겨/당기고/당겨/당길래/당긴/줄이고/줄여/줄일래"), ("_ 만에 졸업할래", "1년/2년/3년/3년 반"),
                ("_인데", "3학기/4학기/5학기/6학기/7학기/1학기째/2학기째/4학년 1학기/4학년 첫 학기/4학년 첫학기/4-1/3-1/3-2/1-1/2-2"), ("3년 반_ 계절로 채우면 졸업돼?", " 다녔는데/ 다닌 학생인데/을 다녔는데/은 다녔는데"), ("_학년인데", "1/2/3"), ("3학년_", " 1학기인데/ 2학기인데/이야/인 학생/예요/입니다/임/생/ 재학/ 다니는/까지만 다니고 졸업할래/ 마치고 졸업할래/ 끝나고 졸업할래/ 끝내고 바로 졸업할래/만 하고 졸업할래"),
                ("_ 4학년이야", "건축/건축학전공"), ("건축 _", "4년 다녔어/4학년이야/8학기 다녔어/9학기 다녔어"), ("_학기 등록금 안 내고 싶어", "8/팔/막/마지막"), ("막학기 등록_ 싶어", " 아끼고/금 아끼고/금을 아끼고/금은 아끼고/금 안 내고"), ("막학기 등록금 _", "아낄래/절약할래/없이"),
                ("_ 안 다닐래", "8학기/팔학기/막학기/마지막 학기/남은 학기/4학년/막학기를/막학기는/4학년을/4학년은"), ("건축학전공인데 _ 안 다닐래", "10학기/5학년/5학년 2학기/5년/10학기를/10학기는/5학년을/5학년은"), ("편입생인데 _", "1학기째야/2학기째야/3학기째야/3학기 다녔어/4학기 등록 안 할래/4학기 안 다닐래/4학기 남았어/4학기 남는데/4학기가 남는데/5학기는 남는데/4학기 더 다녀야 하는데"), ("_ 4학기째야", "편입 준비 중인데/편입하려는데/편입 시험 볼 건데"), ("I _. This is my fourth semester", "came back"), ("我_，这是第四学期", "回来了"), ("मैं _ हूँ, चौथे सेमेस्टर में", "छात्र"),
                ("막학기 _", "안 다니고/안 다녀/안 다녔어/안 다닐래/안 다님/못 다녀/덜 다녀/다 안 다녀/등록 안 하고/등록을 안 하고/등록은 안 하고/안 등록하고/안 해/안 했어/안 할래/못 채우고/못 채워/못 채웠어/못 채울 듯/다니고 싶지 않아/다니기 싫어/없이/건너뛰고/빼고/빼면/빼도/스킵"), ("건축학전공인데 10학기 _", "안 다니고/안 다녀/안 다녔어/안 다닐래/안 다님/못 다녀/덜 다녀/다 안 다녀/등록 안 하고/등록을 안 하고/등록은 안 하고/안 등록하고/안 해/안 했어/안 할래/못 채우고/못 채워/못 채웠어/못 채울 듯/다니고 싶지 않아/다니기 싫어/없이/건너뛰고/빼고/빼면/빼도/스킵"), ("_ 하루라도 빨리 졸업하고 싶어. 건축학전공이야", "9학기인데"),
                ("_ 남는데", "한 학기/두 학기/세 학기/1학기/7학기/한 학기가/한 학기는/한 학기 더"), ("학기_ 남았어", "/가/는/가 아직/가 더"), ("학기가 남은 _", "학생이야/사람이야/상태야"),
                ("_ 등록 학기로 쳐줘?", "계절도/여름도/겨울도/방학도"), ("계절도 _로 쳐줘?", "등록 학기/정규 학기/이수 학기/재학 학기/한 학기/8학기/여덟 학기/등록 학기 수/학기 수/학기 횟수"), ("계절도 학기 수_ 포함돼?", "/로/에/도"), ("계절도 학기 수에 _?", "쳐줘/치나/치는지/인정돼/세나/세는지/셈하나/계산돼/포함돼/들어가"),
                ("This is my _ semester", "third/fourth/fifth/sixth/seventh/3rd/4th/5th/6th/7th"), ("I am _ year student", "a first/a second/a third/my 1st/a 2nd/a 3rd"), ("I'm a _", "freshman/sophomore/junior"),
                ("Can I _ early?", "graduate/finish/get my degree/get my diploma"), ("Can I finish _?", "earlier/ahead of time/ahead of schedule/in three years/in 3 years/in 3.5 years"), ("Can I be done a _?", "semester early/semester earlier/year early/year earlier"), ("Can I leave _ others?", "earlier than"), ("I want _", "early graduation"),
                ("Can I be done _?", "without a last semester/without my last semester/without the 8th semester/without the eighth semester/without the final semester/skipping my senior year/skipping my fourth year/skipping my 4th year"), ("I have two _", "semesters left/semesters remaining/semesters to go/semesters still left"), ("I have a _", "semester left"),
                ("I'm a _ in my first semester", "4th year/fourth year/final year/4th-year student/senior/senior year student"), ("I'm a 4th year in my _ semester", "first/1st"), ("I'm in the _ semester of my 4th year", "first/1st"),
                ("I'm in my first semester _", "of the fourth year/in my final year/as a senior/of 4th year/of a senior year/in the 4th year/in 4th year"),
                ("_. I finished 8 semesters. Can I graduate?", "I'm an architecture major/I'm an architecture student/I'm in the architecture program/I'm majoring in architecture/I study architecture/I'm studying architecture/My major is architecture"),
                ("I'm an architecture student. _. Can I graduate?", "I finished 8 semesters/I finished eight semesters/I finished 9 semesters/I finished nine semesters/I finished 8 full semesters/It is my 8th semester/It is my 9th semester/It is my eighth semester/It is my ninth semester/I spent 4 years/I spent four years/I spent 4.5 years/I'm in my 4th year/I'm in my fourth-year"),
                ("我是_的，读完8个学期了", "建筑学/建筑专业/建筑系"), ("我是建筑学专业的，_", "读完8个学期了/读完8学期了/读完八个学期了/这是第9个学期/这是第九学期/读了四年/读了4年/大四了"),
                ("मैं _ का छात्र हूँ, 8 सेमेस्टर पूरे हैं", "आर्किटेक्चर/वास्तुकला"), ("मैं आर्किटेक्चर का छात्र हूँ, _", "8 सेमेस्टर पूरे हैं/9वाँ सेमेस्टर है/आठ सेमेस्टर पूरे हैं/नौवाँ सेमेस्टर है/4 साल पढ़ा/चार साल पढ़ा/चार वर्ष पढ़ा/चौथे साल में हूँ/चौथे वर्ष में हूँ"),
                ("4년을 _ 계절로 채울래", "안 다니고/다 안 다니고/안 채우고"), ("Can I finish _ four years?", "before/in less than/sooner than/in under"), ("Can I finish before _ years?", "four/4"), ("我想_毕业", "不到四年/不到4年"),
                ("मैं _ ईयर में हूँ", "फर्स्ट/फ़र्स्ट/सेकंड/सेकेंड/थर्ड"), ("_ डिग्री मिलेगी?", "4 साल से पहले/चार साल से पहले/4 वर्ष से पहले/4 साल से कम में"),
                ("건축학전공이에요. 저희는 _", "4년 만에 졸업돼요?/4년 반 만에 졸업돼요?/8학기 만에 졸업돼요?/9학기 만에 졸업돼요?/지금 8학기째예요/지금 9학기째예요"),
                ("이번 학기에 들을 _ 등록해야 해?", "과목이 없는데/교과목이 없는데/수업이 없는데/강의가 없는데/게 없는데/거 없는데/것도 없는데/과목은 없는데/과목이 하나도 없는데/과목이 아예 없는데/과목이 더 없는데"),
                ("There is _ take this term. Do I still register?", "nothing to/nothing left to/no class to"), ("这学期_，还要注册吗？", "没课上/没有课可上/没有课要修/没课能选/没有可上的课修/没有可修的课上/没可选的课上/没什么课上"), ("इस बार कोई _, रजिस्ट्रेशन करूँ?", "कोर्स नहीं है/क्लास नहीं है/कोर्स नहीं बचा/कोर्स नहीं रहा"),
                ("Does summer count _", "as a semester/toward my semesters/towards my semesters/for a semester"), ("Is summer counted _", "as a semester"),
                ("我大四上_", "，想毕业/,想毕业/。想毕业/？/?/ 想毕业"), ("我是_", "大一学生/大二学生/大三学生/大四上/大四上学期/大四上半年/大四的上学期/大四第一学期/大四第1个学期/四年级上学期/4年级第一学期/一年级学生/二年级学生/三年级学生"), ("我想_", "提前毕业/提早毕业/提前离校/早点毕业/早些毕业/早毕业/不读大四/没上大四/跳过第八个学期/不读最后一个学期"), ("这是第_学期", "三个/四个/五/六/七/3个/4/5/6/7"),
                ("暑期课_学期吗？", "算一个/算作一个/算成一个/算入八个/算进8个/算是一个/计入正式/算正规"),
                ("मैं _ सेमेस्टर में हूँ", "तीसरे/चौथे/पांचवें/पाँचवें/छठे/छठवें/सातवें/3rd/4th/5वें/6/7"), ("मैं _ सेमेस्टर में हूँ, डिग्री मिलेगी?", "चौथे साल के पहले/चौथे वर्ष के पहले/चौथे ईयर के पहले/आखिरी साल के पहले/आख़िरी साल के पहले/अंतिम साल के पहले/फाइनल ईयर के फर्स्ट/फ़ाइनल ईयर के फ़र्स्ट/4th ईयर के फर्स्ट/4 साल के पहले/चौथे साल का पहले/चौथे साल की पहले/चौथे साल में पहले"), ("मैं _ साल में हूँ", "पहले/दूसरे/तीसरे"), ("मैं तीसरे वर्ष _ हूँ", "का छात्र/के छात्र/की छात्रा/का विद्यार्थी/का स्टूडेंट"), ("मुझे _ जाना है", "जल्दी/समय से पहले"), ("समर क्लास सेमेस्टर _?", "में गिनी जाती है/के रूप में गिनी जाती है/में शामिल है/में मानी जाती है"), ("समर क्लास सेमेस्टरों _?", "में गिनी जाती है"),
            ),
            no=(
                ("조기졸업_ 지금 막학기야", "은 안 했고/ 안 하고/ 안 할 거고/ 말고/이 아니고/ 신청은 안 했고/ 신청을 안 했고/ 신청이 아니고"), ("_학기 휴학했고 8학기 다녔어", "3"), ("_인데", "13학기/14학기/8학기/4-2"), ("계절로 _ 들을래", "1-2학점/2-1과목/1-2개/1-2번/2-10학점"), ("4-1 _ 들은 과목", "때"), ("4학년 첫 학기 _ 들은 과목", "때"), ("_ 계절로 채우면 졸업돼?", "3년 반이면/4년 다녔는데/4년 반 다녔는데/군대 3년 반 있었는데"),
                ("3학년 _ 과목이 비어", "이번에 연 거/이전/이후/이수"), ("건축_ 4학년이야", "공학/ 공학/토목환경공학부/ 말고/은 아니고/이 아닌데"), ("I failed a second year _", "course/class/subject/credit"), ("I failed a junior _", "course/class/subject/college course"), ("I'm a senior and this is my first semester _", "back/after leave/since my leave"),
                ("_. I finished 8 semesters. Can I graduate?", "I failed computer architecture/I'm in architectural engineering/I study computer architecture"), ("I'm an architecture student. I finished _ semesters. Can I graduate?", "10/ten"),
                ("我是_的，读完8个学期了", "建筑工程专业/建筑学院土木专业"), ("我是建筑学专业的，读完_学期了", "10个/18个/19个"), ("我大四_", "上季节学期/上暑期课/上完课了/上课"), ("मैं _ का छात्र हूँ, 8 सेमेस्टर पूरे हैं", "कंप्यूटर आर्किटेक्चर/कम्प्यूटर आर्किटेक्चर/आर्किटेक्चरल इंजीनियरिंग"), ("मैं आर्किटेक्चर का छात्र हूँ, _", "10 सेमेस्टर पूरे हैं/18 सेमेस्टर पूरे हैं/14 साल का था"),
                ("Can I graduate early _?", "in May/next year/this year/january/february/march/april/may/june/july/august/september/october/november/december"), ("我_补上了", "大二的学分/大二时没过的/大二课/二年级的学分/二年级时没过的/二年级课"), ("_一下", "提前申请/提早报名/提前办"), ("我_一个学期", "休学三"),
                ("건축학전공이에요. 4년 만에 _ 다 들었어요", "복학해서/돌아와서/다시 와서"), ("_이에요. 4년 반 만에 졸업돼요?", "기계공학전공"), ("이번에 들을 과목이 없는데 _", "계절 들을래"), ("_에 들을 과목이 없는데 등록해야 해?", "다음 학기/9학기/추가 학기"), ("没修的课上_，还要注册吗？", "季节学期"), ("没课上_，还要注册吗？", "季节学期/暑期课/寒假课/夏季课/冬季课"), ("मैंने कोई कोर्स नहीं _, रजिस्ट्रेशन करूँ?", "छोड़ा"),
            ),
        )

    def test_a_student_who_wants_to_graduate_earlier(self):
        """조기졸업의 조를 찾을 질문인지 본다."""
        self.check(
            lambda question: semester_terms(question) == EARLIER,
            yes=(
                ("계절 듣고 _ 졸업할래", "조기/조기로 조기/먼저/미리/일찍/빨리/앞당겨/1년 만에/2년 만에/3년 만에/3년 반 만에/5학기 만에/6학기 만에/7학기 만에"), ("계절 듣고 졸업 _ 할래", "일찍/빨리/앞당겨서/먼저/미리/좀 일찍"), ("계절 듣고 졸업_ 일찍 할래", "을/은"), ("계절 듣고 졸업_ 먼저 할래", "을/은"),
                ("계절 듣고 졸업 _ 싶어", "당기고/당겨 받고"), ("계절 듣고 졸업 _?", "당길까/당긴 사람 있어"), ("계절 듣고 졸업 시기 _?", "앞당겨져/당길까/좀 당기나/당겨져/당긴 사람 있어"), ("계절 듣고 졸업 시기를 _?", "당기나"),
                ("졸업인데 계절 듣고 _ 줄일래", "한 학기/두 학기/1학기/2학기/한 학기를/한 학기만"), ("졸업인데 계절 듣고 한 학기 _?", "일찍 나가나/빨리 나가나/먼저 나가나/덜 가나/앞당기나/당기나/당겨져/당길까/당긴 사람 있어/줄이나/줄여져/줄일까"),
            ),
            no=(("지금 7학기째고 조기졸업_ 계절로 다 채우고 졸업할래", "은 안 했고/ 안 하고/ 안 할 거고/ 말고/이 아니고/ 신청은 안 했고/ 신청을 안 했고/ 신청이 아니고"),),
        )

    def test_a_student_who_finished_every_semester(self):
        left = "6학기까지는 꽉 채웠고 {}"
        self.check(
            lambda said: has_semesters_left(left.format(said)),
            no=(
                ("_학기 다 다녔어", "8/팔/여덟 /막/마지막 "), ("8학기_ 마쳤어", "/까지/동안/를/을/은/는/도"), ("8학기 _ 했어", "이미/벌써/등록/등록을/등록은/등록도/등록은 다/등록금/등록금을/등록금은/등록금도/다/모두/전부"),
                ("8학기 _", "다녔어/다닌 뒤야/마쳤어/마친 뒤야/끝났어/끝난 뒤야/끝냈어/끝낸 뒤야/채웠어/채운 뒤야/등록했어/이수했어/했어/냈어/다니고 졸업할래/마치고 졸업할래/끝나고 졸업할래/끝내고 졸업할래/채우고 졸업할래/하고 졸업할래/내고 졸업할래"),
                ("_에 F 나왔어", "막학기/마지막 학기"), ("막학기_ F 나왔어", "에/때"), ("막학기에 _", "F 나왔어/f 나왔어/에프 나왔어/낙제했어/떨어졌어/떨어진 거 있어/떨어져서 비어"),
                ("I _ 8 semesters", "finished/completed/attended/registered for/enrolled in/enroled in"), ("I finished _ 8 semesters", "all/all of my/all the/my/the"), ("I finished _ semesters", "8/eight"), ("8 semesters _", "done/over/finished/completed/are done/have been completed"), ("_ semesters are done", "8/eight"),
                ("_学期读完了", "八个/8个/八/8 个"), ("8个学期_", "读完了/上完了/念完了/修完了/结束了/完成了"), ("_8个学期", "读完/读完了/上完/念完/修完"), ("读完_学期", "八个/8个"), ("_ सेमेस्टर पूरे", "आठ/आठों/8"), ("8 सेमेस्टर _", "पूरे/पूरा/खत्म/ख़त्म"),
                ("막학기_ 한 과목만 듣고 졸업할래", " 때/에/엔"), ("_학기 때 한 과목만 듣고 졸업할래", "8/팔/막/마지막 /남은 "), ("막학기 때 한 과목_", "만 듣는데/만 들을래/만 신청할래/만 다니려고/ 듣고 끝낼래/ 들으면 끝나/ 다니고 끝낼래/ 다니면 끝나"),
            ),
            yes=(("8학기 _ 싶어", "다니고/마치고"), ("_학기 다녔어", "18"), ("막학기에 _ 나왔어", "FAQ/PDF"), ("막학기에 _ 듣고 싶어", "계절/여름 거/겨울 거/방학 거"), ("_학기 때 한 과목만 들을래", "18")),
        )

    def test_credits_written_in_another_way(self):
        self.check(
            lambda question: lacks_more_than(question, 6),
            yes=(
                ("전공 6학점_ 교양 3학점 남음", "이랑/랑/하고/과/와/,/ +"), ("교양 4학점이랑 _ 4학점 남음", "/전공/교양/교필/전필/전선/전공 필수/전공 선택"), ("I need _ more credits", "seven/eight/nine/ten/twelve/fifteen"), ("I am short _", "nine credits/nine major credits"),
                ("还差_学分", "七个/八个/九个/十个/十一个/十二/十三/十四/十五/十六/十七/十八/十九"), ("मुझे _ क्रेडिट और चाहिए", "सात/आठ/नौ/दस/बारह/पंद्रह"), ("사회봉사_ 8학점 남았어", " 다 끝냈고/는 했고/ 마쳤고/ 들었고/ 이수했고/ 채웠고"), ("현장실습은 _ 8학점 남았어", "했고"),
                ("10학점 남았는데 _ 6학점 듣고 졸업돼?", "계절로/여름에/겨울에/방학에/썸머에/윈터에"), ("还差_9学分", "一共"), ("8 क्रेडिट _ से छूटे", "नौकरी"), ("지금 121학점_ 9학점 남음", ","), ("여름 겨울 나눠서 듣는데 8학점 남았고 _", "정규학기 안 다니고/정규 학기는 안 다니고"),
                ("계절학기 한번에 9학점 _ 졸업돼?", "듣고/듣는데/들으면/들을 건데/을 들으면/만 들으면/까지 들으면/다 들으면/한 번에 들으면/모두 들으면/신청하면/이수하면/따면/채우면/채워서"), ("_ 9학점 들으면 졸업돼?", "계절에/여름에/겨울에/방학에/썸머에/윈터에"),
                ("Can I _ 9 credits in one summer session?", "take/do/earn/get/finish/complete/take all"), ("Is _ 9 credits in the winter fine?", "taking/doing"), ("Can I take 9 _ in the winter?", "credits/credit/major credits"), ("Can I take 9 credits in the _?", "summer/winter/season"),
                ("暑期_9学分能毕业吗？", "修/上/拿/读/选/一次修"), ("_修9学分能毕业吗？", "季节学期/暑期/暑假/寒假"), ("_ में 9 क्रेडिट ले लूँ?", "समर/विंटर/सीज़न/सीजन"), ("समर में 9 क्रेडिट _?", "ले लूँ/कर लूँ/पूरे करूँ"),
            ),
            no=(
                ("I need _ more credits", "three/four/five/six"), ("还差_学分", "一个/二/两个/三个/四个/五个/六个"), ("मुझे _ क्रेडिट और चाहिए", "तीन/चार/पांच/पाँच/छह"), ("121학점_ 3학점 남음", "이고"), ("8학점 남았는데 사회봉사 2학점은 _", "했고"),
                ("9학점 남았는데 2학기에 3학점 _ 겨울에 6학점 들을래", "신청했고/신청해서/신청했는데/수강 중/수강중"), ("복전 9학점 모자란데 _ 계절 3학점만 채우고 졸업돼?", "포기하면/포기하고"), ("계절에 6학점 _ 졸업돼?", "들으면"),
            ),
            # 모자란 학점이 아닌 수다. 한도보다 큰 수라서 얼마가 모자란지는 알 수 없다고 본다.
            unclear=(("계절학기로 지금까지 12학점 _ 졸업돼?", "들었는데/들은 상태인데/이수했는데"), ("Can I take 9 credits this _ and a winter class?", "semester/term/fall/spring")),
        )

    def test_how_many_credits_are_missing(self):
        def seen(question):
            return lacks_more_than(question, 6)

        self.check(
            seen,
            yes=(
                ("8학점 _", "모자라/모잘라/부족해/남았어/남은/남는데/남아/남음/비어/비었어/비네/비는데/빠져/빠졌어/빠진/빠지는데/미달/빵꾸/펑꾸/펑크/구멍/못 채워/덜 채워/못 들었어/덜 들은/못 땄어/못 딴/더 들어/더 따/더 채워/더 필요해/더 이수해/더 있어야 해"),
                ("학점_ 비어", " 8/이 8/은 8/ 8개/ 8개 정도/ 8개쯤/이 8개가/이 8개나/이 8개는"), ("_ 8학점 있어", "모자란/모자라는/부족한/남은/비는/빠진/못 채운/나머지/졸업까지"), ("_ 학점 8", "모자란/부족한/남은"), ("모자란 학점_ 8", "/은/이"), ("졸업까지 _", "-8학점"),
                ("I am 8 credits _", "short/left/missing/behind/away/to go"), ("8 credits _", "remain"), ("8 _", "short/more credits/remaining credits/missing credits/extra credits/additional credits/more major credits"), ("8 _ short", "credits/major credits/credit"), ("I am _ 8 credits", "short/missing/lacking/remaining"), ("I lack _", "8 credits/about 8 credits/8 major credits"), ("I _ 8 credits", "still need/need another"),
                ("_8学分", "差/缺/欠/剩/还需要/还得修/还要"), ("8学分_", "没修/没拿/没补/没上/未修/未拿/未完成/不够"), ("8个学分_", "没修"), ("8 क्रेडिट _", "कम/बाकी/बाक़ी/बचे/शेष/चाहिए/छूटे/और कम"), ("8 और क्रेडिट _", "चाहिए"), ("_ 8 क्रेडिट", "बचे/बाकी/बाक़ी/शेष"), ("graduation के लिए 8 _ बचे हैं", "credit/credits"), ("बाकी 8 _", "credits"),
                ("_ 못 채웠어", "3학점짜리 세 과목/3학점짜리 네 과목/3학점짜리 다섯 과목/3학점짜리 3과목/3학점씩 세 개/3학점짜리 전공 세 개/3학점짜리 교양 세 과목/3학점짜리 수업 세 개"), ("4학점짜리 _ 과목 남았어", "두/2/5"),
                ("130학점 중에 120학점_ 했어", "/이나 이수/정도 이수/쯤 이수/넘게 이수/을 이수/까지 이수"), ("여름 겨울 나눠서 듣는데 8학점 남았고 _", "등록 안 해/등록금 안 내/등록을 안 해/등록은 안 해/안 등록해/등록 없이/등록 않고/다니지 않고"), ("8 credits short, summer and winter, without _", "registering/enrolling/enrolment"), ("差8学分，暑期和寒假补，_", "不用注册/不再注册/不注册"),
            ),
            no=(
                ("_8학점 모자라", "4./5"), ("8학점_ 3학점 모자라", " 들었고/ 들은 뒤/ 듣고/ 땄고/ 이수했고/ 채웠고/ 채우고"), ("130학점인데 _", "137학점 들었어/137학점 들은 상태/137학점 이수/137학점 땄어/137학점 딴 상태/137학점 취득/137학점 채웠어/137학점 채운 상태/137학점이나 들었어/137학점 정도 들었어/137학점쯤 들었어/137학점 넘게 들었어/137학점을 들었어/137학점은 들었어/137학점까지 들었어"),
                ("The total is 130 and I _ 137 credits", "have/had/earned/took/completed/finished/got/have taken"), ("I've _ 137 credits, the total is 130", "taken"), ("总共130学分，我修_137学分", "了/满/完"), ("8학점 남았는데 _", "현장실습/현장 실습도 해/사회봉사"), ("8 credits short with _", "an internship/field practice/field training/volunteering"), ("差8学分，还有_", "实习/社会服务"), ("8 क्रेडिट कम, _", "इंटर्नशिप"),
            ),
            unclear=(("남은 _ 8학점 들을래", "학기에/시간에/기간에"),),
        )

    def test_which_of_two_totals_has_been_taken(self):
        """들은 학점과 졸업학점을 함께 말하면 곁의 말로 가린다. `#`이 들은 학점이다. 118학점이면 12학점이 모자라고, 142학점이면 이미 넘겼다."""
        for template, words in (
            # 들은 학점 곁의 말
            ("#학점_, 130학점", " 들었어/ 들은 상태/ 이수/ 이수했어/ 취득/ 취득했어/ 땄어/ 딴 상태/ 채웠어/ 채운 상태/ 모았어/ 모은 상태/밖에 없어/ 있고/ 있는데"),
            ("#_ 들었어, 130학점", "/학점/ 학점/이나/학점이나/학점 정도/학점쯤/학점 넘게/학점을/학점은/학점까지"),
            ("_ #학점, 130학점", "지금/현재/이제/이미/벌써/여태/지금까지/지금까지 모두"),
            ("I _ # credits, 130 credits", "have/had/earned/took/have taken/completed/finished/got/am done with/am at/am currently on/am now on/am already on"),
            ("She _ # credits, 130 credits", "has"), ("Credits _: #, 130 credits", "taken/earned/completed"), ("I_ # credits, 130 credits", "'ve/’ve"),
            ("_#学分，130学分", "现在/目前/已/已经/我修满/修了/修完/修满了/有/有了/拿/拿了"), ("_ # क्रेडिट, 130 क्रेडिट", "अभी/फिलहाल/अब तक/मेरे पास/मैंने"),
            # 졸업학점 곁의 말
            ("#학점, _ 130학점", "졸업/졸업은/졸업이/졸업에/졸업학점/졸업 학점은/졸업에 필요한 학점/졸업이수학점/졸업에 필요한 이수학점/졸업요건/졸업기준/졸업하려면/졸업까지/졸업 총/졸업에 최소"),
            ("#학점, _ 130학점", "필요학점/필요 학점은/필요한 학점/기준/기준은/기준이/최소"), ("#_130", "/"),
            ("#학점, 130_", " 필요해/학점 필요해/학점이 필요해/학점은 필요해/학점을 필요로 해/학점만 필요해/학점 이상 필요해"),
            ("#학점, 130학점_", " 중/ 졸업/ 넘으면/을 맞추면/을 맞춰서/만 채우면/ 채워야/ 채워져서/ 채워지면/ 이수 필요/ 취득 필요/ 이수 기준/ 기준/ 이수해야/ 취득해야/ 해야"),
            ("#학점, 130학점_", " 이수하면/ 취득하면/ 하면/ 들어야/ 따야/ 있어야/ 들으면/ 따면/ 있으면/ 돼서/ 되면"),
            ("# credits, _ 130 credits", "need/she needs/needed/they require/it requires/required/the requirement is/at least/out of/of"), ("I am at # credits, I _ 130 credits", "have to have/have to earn"),
            ("# credits, 130 credits _", "required/are needed/to graduate"), ("#学分，_130学分", "毕业/毕业需要/需/需要/须/须要/要/要求/满"),
            ("# क्रेडिट, 130 क्रेडिट _", "चाहिए/ज़रूरी/जरूरी/में से"), ("# क्रेडिट, _ 130 क्रेडिट", "डिग्री/ग्रेजुएट"),
        ):
            for word in (words,) if words == "/" else words.split("/"):
                for taken, expected in (("118", True), ("142", False)):
                    question = template.replace("_", word).replace("#", taken)
                    with self.subTest(question=question):
                        self.assertIs(lacks_more_than(question, 9), expected)
        # 「지금 필요 학점」, 「at least」, 「이수해야」에는 들은 학점의 말과 같은 글자가 있지만 졸업학점을 말한 것이다.
        for question in (
            "지금 졸업학점 130, 118학점", "지금 필요 학점 130, 118학점", "지금 기준이 130, 118학점", "at least 130 credits, 118 credits", "118 credits, needed 130 credits",
            "130학점 이수하려는데 이미 118학점이고", "130학점 이수 필요, 이미 118학점", "130학점 이수해야 하는데 이미 118학점", "130학점 이수하면 끝인데 이미 118학점", "130학점 이수 기준인데 이미 118학점",
        ):
            with self.subTest(question=question):
                self.assertIs(lacks_more_than(question, 9), True)
        # 곁의 말이 없거나 두 수에 똑같이 붙었으면 어느 쪽인지 모른다.
        for question in ("118학점, 130학점", "142학점, 130학점", "118 credits, 130 credits", "118 credits, a total of 130 credits", "지금 118학점, 이미 130학점", "118학점 필요, 130학점 필요"):
            with self.subTest(question=question):
                self.assertIsNone(lacks_more_than(question, 9))
        # 어느 쪽인지 몰라도, 둘의 차이만큼은 한 번에 딸 수 있으면 모자라는 학점이 많지 않다.
        for question in ("121학점, 130학점", "130학점, 121학점", "지금 118학점이고 졸업학점도 118학점"):
            with self.subTest(question=question):
                self.assertIs(lacks_more_than(question, 9), False)

    def test_filling_up_by_retaking(self):
        self.check(
            fills_up_by_retaking,
            yes=(
                ("C 받은 과목 _ 3학점 채우면 졸업돼?", "재수강해서/재 수강해서/재이수해서/다시 들어서/다시 들으면/다시 듣고/다시 수강해서/다시 이수해서"),
                ("_ 받은 과목 재수강하면 3학점 채워져?", "A+/B/B0/C/C+/d0/비쁠/디 제로"), ("_ 과목 재수강하면 3학점 채워져?", "통과했던/통과한/이미 들은/이미 딴/이미 들었던/이미 이수한"),
                ("C 받은 과목 재수강하면 _?", "3학점 더해져/3 학점 더해져/학점이 채워져/학점을 채우나/모자란 게 없어져/부족한 게 없어져/130 돼/졸업학점 167 돼"),
                ("If I _ a 3-credit class with a C, do I graduate?", "retake/re-take/am retaking"), ("I _ a 3-credit class with a D again, do I graduate?", "take/am taking"),
                ("I _ it. If I retake it, do I get 3 credits?", "already passed/already took/have already taken/previously passed"), ("I got a class _. If I retake it, do I get 3 credits?", "with a B/with an A"),
                ("I got a C. If I retake it, do I get _?", "3 credits/1 credit/3 more credits/a 3-credit gain"),
                ("_一门拿过C的3学分课能毕业吗？", "重修/再修/重新修"), ("我_这门课，重修能加3学分吗？", "已修过/已经修过/已通过/已经及格"), ("重修_C的3学分课能毕业吗？", "拿过/得过"), ("重修拿过C的课，能加_吗？", "3学分/3个学分"),
                ("C वाला 3 क्रेडिट का कोर्स _ करूँ तो?", "दोबारा/फिर से"), ("कोर्स _, दोबारा करूँ तो 3 क्रेडिट मिलेंगे?", "पास कर चुका हूँ/पास हो गया/पास किया है"),
            ),
            no=(
                # F를 받은 과목은 딴 학점이 없으니 재수강하면 늘어난다.
                ("_ 재수강하면 3학점 채워져? C 받은 건 둘게", "F 받은 과목/f 받은 과목/에프 과목/낙제한 과목"), ("I _ a 3-credit class with a D. Can I retake it?", "failed"),
                ("我_一门3学分课，拿过C的不管，重修能毕业吗？", "挂了/不及格"), ("C वाला नहीं, _ वाला 3 क्रेडिट का कोर्स दोबारा करूँ तो?", "फेल"),
                # 평점을 올리려는 재수강이다.
                ("C 받은 3학점 과목 재수강해서 _ 올리면 졸업돼?", "평점/평균/GPA/2.0까지"), ("重修拿过C的3学分课，_够了能毕业吗？", "绩点"), ("C वाला 3 क्रेडिट का कोर्स दोबारा करके _ बढ़ाऊँ?", "औसत"),
                # 성적이 아닌 글자다.
                ("_ 재수강하면 3학점 채워져?", "C언어/C 언어/C프로그래밍/D-2 비자인데/3D 설계/BC카드/C반 수업/C++"), ("If I retake my class with a _, do I get 3 credits?", "Dr. Kim/B2 level"), ("重修拿过_的3学分课能毕业吗？", "CPA"), ("BC वाला 3 क्रेडिट का _ करूँ तो?", "दोबारा"),
                # 재수강, 이미 딴 성적, 채울 학점 가운데 하나가 없다.
                ("C 받은 과목 _ 3학점 채우면 졸업돼?", "말고 다른 걸로/두고"), ("_ 재수강하면 3학점 채워져?", "두 과목/전필"), ("C 받은 과목 재수강하면 _?", "졸업돼/8월에 졸업돼/1300명 돼/2130명 돼"),
            ),
        )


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

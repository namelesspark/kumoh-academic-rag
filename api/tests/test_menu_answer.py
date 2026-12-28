"""채팅이 식단 질문에 답하는 것을 확인한다.

네 부분이다.

- 질문 가려내기(menu_questions.py): 식단이나 식당의 위치·시간을 묻는 말만 받아들이고, 규정이나 다른 일을 묻는 말은 놓아둔다.
- 날 읽기: 「내일」, 「다음 주 월요일」, 「1월 5일」이 어느 날인지.
- 답 쓰기(menu_answer.py): 음식은 읽어 둔 그대로 옮기고, 음식이 없는 까닭(쉼·빈칸·올리지 않음·읽지 못함)을 서로 다르게 적는다.
- 질문 주소 두 개: AI를 부르지 않고 이 답을 내며, 규정과 학생 기록을 묻는 말은 전과 똑같이 답한다.

식단은 모두 지어낸 것(「가상」)이고 테스트는 학교 사이트에도 GitHub에도 요청을 보내지 않는다. 식당의 이름과 시간은 서비스의 표를 쓴다.

실행(저장소 루트, api/requirements.txt를 설치한 Python 3.12 환경):
    python -B -m unittest api/tests/test_menu_answer.py -v
"""

import re
import sys
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from asgi_harness import call_app, parse_events, stream_app
from app.main import create_app
from app.schemas.campus_menus import MenuDay
from app.services import campus_menus as menus
from app.services import menu_words
from app.services.ai_chat import AiChat
from app.services.menu_answer import asked_dates, build_menu_answer
from app.services.menu_questions import EVERYWHERE, MAX_QUESTION_CHARS, Day, MenuQuestion, read_menu_question
from app.services.menu_words import DORM, UNION
from test_ai_chat import SETTINGS, CallsTransport
from test_campus_menus import HANGUL, MONDAY, NEXT_MONDAY, FakeRelay, meal, relay_text
from test_campus_notices import START, Clock
from test_record_answer import CHAT, SESSION, SIX_FIELDS, STREAM, fictional_retrieval


SET, CARTE, SNACK, PUREUM, OREUM_1, OREUM_3 = EVERYWHERE
LANGS = ("ko", "en", "zh", "hi")
THURSDAY = START.date()  # 2099년 1월 1일. 그 주의 월요일이 MONDAY다.


def day(number):
    """오늘에서 number일 뒤"""
    return (Day("offset", number),)


# ---------------------------------------------------------------------------
# 질문 가려내기
# ---------------------------------------------------------------------------

# (질문, 식당, 날, 끼니, 위치·시간을 물었는지)
ASKED = (
    ("오늘 학식 뭐야", UNION, day(0), None, False),
    ("학식메뉴좀", UNION, (), None, False),
    ("오늘 점심 뭐 나와?", (), day(0), "lunch", False),
    ("내일 기숙사 저녁 메뉴 알려줘", DORM, day(1), "dinner", False),
    ("푸름관 식단", (PUREUM,), (), None, False),
    ("오름관 3동 이번 주 식단표 보여줘", (OREUM_3,), (Day("week", week=0),), None, False),
    ("학생회관 분식당 오늘 뭐 팔아", (SNACK,), day(0), None, False),
    ("다음 주 월요일 학식 뭐예요?", UNION, (Day("weekday", 0, week=1),), None, False),
    ("1월 5일 점심 메뉴", (), (Day("date", 5, month=1),), "lunch", False),
    ("배고픈데 오늘 뭐 먹지", (), day(0), None, False),
    ("학생식당 어디야?", UNION, (), None, True),
    ("기숙사 식당 몇 시까지 해?", DORM, (), None, True),
    ("토요일에 학식 열어?", UNION, (Day("weekday", 5),), None, True),
    ("what's on the menu today", (), day(0), None, False),
    ("dorm dinner tomorrow?", DORM, day(1), "dinner", False),
    ("What is for lunch at the student cafeteria?", UNION, (), "lunch", False),
    ("where is the snack bar", (SNACK,), (), None, True),
    ("is the cafeteria open on Saturday", (), (Day("weekday", 5),), None, True),
    ("what time does the dorm cafeteria close", DORM, (), None, True),
    ("今天食堂吃什么", (), day(0), None, False),
    ("明天宿舍晚饭是什么？", DORM, day(1), "dinner", False),
    ("学生食堂在哪里", UNION, (), None, True),
    ("食堂几点关门", (), (), None, True),
    ("आज कैंटीन में क्या है?", (), day(0), None, False),
    ("कल हॉस्टल का डिनर क्या है", DORM, day(1), "dinner", False),
    ("aaj lunch me kya hai", (), day(0), "lunch", False),
    ("कैंटीन कितने बजे बंद होती है?", (), (), None, True),
    # 사정을 함께 적은 글. 날은 사정에서 가져오기도 한다.
    ("수업 끝나고 배고픈데 오늘 저녁 뭐 나와?", (), day(0), "dinner", False),
    ("수요일에 친구 오는데 그날 점심 뭐 나와?", (), (Day("weekday", 2),), "lunch", False),
    ("My friend is visiting on Wednesday and I want to take her to eat on campus, what will be served that day?", (), (Day("weekday", 2),), None, False),
    ("昨晚没吃饭 今天早上食堂有啥", (), day(0), "breakfast", False),
    ("मेरी तबीयत थोड़ी खराब है, आज कैंटीन में क्या बना है।", (), day(0), None, False),
    # 묻는 마디가 제 날·끼니·식당을 말했으면 사정에 나온 것은 쓰지 않는다. 늘어놓은 것은 모두 묻는 것이다.
    ("매일 돈까스만 먹어서 질렸어, 오늘 학식 뭐야?", UNION, day(0), None, False),
    ("어제 저녁 굶었더니 배고프다 오늘 아침 기숙사 뭐 나와?", DORM, day(0), "breakfast", False),
    ("오늘 학식은 별로라서, 기숙사 저녁은 뭐야?", DORM, day(0), "dinner", False),
    ("i'm so tired of ramen every day. what's for dinner tonight at the dorm?", DORM, day(0), "dinner", False),
    ("每天都吃一样的，今天食堂有什么菜？", (), day(0), None, False),
    ("월요일, 화요일 학식 뭐야?", UNION, (Day("weekday", 0), Day("weekday", 1)), None, False),
    # 묻는 마디가 말하지 않은 것은 사정에서 가져온다. 지난 일이나 거른 끼니는 아니다.
    ("내일 시험인데 아침밥 뭐 나와?", (), day(1), "breakfast", False),
    ("오름관 1동 사는데 기숙사 저녁 뭐야?", (OREUM_1,), (), "dinner", False),
    ("오늘 점심 못 먹어서 배고픈데 학식 뭐 나와?", UNION, (), None, False),
    ("학식은 질렸는데 다른 데는 오늘 뭐 나와?", DORM, day(0), None, False),
    ("7시 반에 끝나는데 그때도 식당 열어?", (), (), None, True),
    ("My roommate said one of the cafeterias has samgyetang this week, which day is it?", (), (Day("week"),), None, False),
    ("오늘 점심, 내일 저녁 기숙사 뭐 나와?", DORM, (*day(0), *day(1)), None, False),
    ("수업 끝났는데 오늘 점심 알려줘", (), day(0), "lunch", False),
    ("비 오는데 점심 추천해줘", (), (), "lunch", False),
    ("금요일에 학교 가기로 했는데 학식 뭐 나와?", UNION, (Day("weekday", 4),), None, False),
    ("내일 휴강됐는데 기숙사 점심 뭐야?", DORM, day(1), "lunch", False),
    ("1/4 개강인데 학식 뭐 나와?", UNION, (Day("date", 4, month=1),), None, False),
    ("7시에 도착하는데 저녁 가능해?", (), (), "dinner", True),
    ("방학 시작했는데 기숙사 식당 열어?", DORM, (), None, True),
    ("분식당 문 닫던데 학식 뭐 나와?", UNION, (), None, False),
    ("the snack bar is closed, what's at the student cafeteria today?", UNION, day(0), None, False),
    ("not sure what to eat today", (), day(0), None, False),
    ("明天放假了，食堂有什么吃的？", (), day(1), None, False),
    ("kal class nahi hai, canteen me kya hai?", (), day(1), None, False),
    ("मैं नया स्टूडेंट हूँ, कैंपस में कैंटीन कहाँ-कहाँ हैं?", (), (), None, True),
    ("내일 점심은 못 먹는데 저녁은 뭐 나와?", (), day(1), "dinner", False),
    ("기숙사에서 나가기 싫은데 저녁 뭐 나와?", DORM, (), "dinner", False),
    ("월요일부터 금요일까지 학교 가는데 학식 뭐 나와?", UNION, (Day("weekday", 0), Day("weekday", 4, until=True)), None, False),
    ("one week left until finals, what's for dinner?", (), (), "dinner", False),
    ("i moved in on thursday, what's for breakfast at the dorm?", DORM, (), "breakfast", False),
    ("i saw that classes start on january 4, is the cafeteria open?", (), (Day("date", 4, month=1),), None, True),
    # 모르는 말이 섞여도 어느 날 어느 식당의 음식인지가 뚜렷한 글
    ("오늘 학식 어마어마하게 뭐 나와?", UNION, day(0), None, False),
    ("오름관 1동 식당 어디 붙어있는 거야", (OREUM_1,), (), None, True),
    # 빼 달라고 한 식당. 나란히 말한 것은 함께 뺀다.
    ("푸름관만 빼고 오늘 식당 메뉴 알려줘", (SET, CARTE, SNACK, OREUM_1, OREUM_3), day(0), None, False),
    ("일품이랑 분식 빼고 학식 메뉴", (SET,), (), None, False),
    ("푸름관이랑 오름관 3동은 빼고 기숙사 저녁", (OREUM_1,), (), "dinner", False),
    ("except pureum hall and oreum hall 1, what's at the dorm today", (OREUM_3,), day(0), None, False),
    ("학식이랑 분식 말고 기숙사 저녁", DORM, (), "dinner", False),
    ("정찬이랑 일품 빼면 오늘 뭐 있어?", (SNACK, *DORM), day(0), None, False),
    ("학식 외에 오늘 메뉴", DORM, day(0), None, False),
    # 시각과 교시는 날짜가 아니다.
    ("학식 12-1시에 열어?", UNION, (), None, True),
    ("is the cafeteria open 12-1pm", (), (), None, True),
    ("is the cafeteria open 12-1", (), (), None, True),
    ("is lunch 12-1 at the student cafeteria?", UNION, (), "lunch", True),
    ("1-2교시 끝나고 학식 뭐 나와", UNION, (), None, False),
    ("12/30 분식당 메뉴", (SNACK,), (Day("date", 30, month=12),), None, False),
    # 끼니의 시간을 물었다. 「저녁까지 돼?」의 저녁과 다르다.
    ("시험 끝났는데 점심 몇 시까지야?", (), (), "lunch", True),
    ("기숙사 조식 몇 시에 열어?", DORM, (), "breakfast", True),
    ("푸름관 저녁 몇 시에 열어?", (PUREUM,), (), "dinner", True),
    ("학식 월수금은 뭐 나와?", UNION, (Day("weekday", 0), Day("weekday", 2), Day("weekday", 4)), None, False),
    # 흔한 말끝
    ("이번 주 식단 올라왔어?", (), (Day("week", week=0),), None, False),
    ("오늘 학식 안내해줘", UNION, day(0), None, False),
    ("일일 식단표 보여줘", (), (), None, False),
    ("학생식당 오픈 시간", UNION, (), None, True),
    ("where can i find the snack bar", (SNACK,), (), None, True),
    ("학식 어디로 가면 돼?", UNION, (), None, True),
    ("is there any place open for lunch on sunday?", (), (Day("weekday", 6),), "lunch", True),
    ("what did the cafeteria serve last night", (), day(-1), "dinner", False),
    ("क्या आप आज का मेन्यू बता सकते हैं?", (), day(0), None, False),
    ("आज कैंटीन में क्या खा सकते हैं?", (), day(0), None, False),
)

# 식단과 같은 낱말이 들어 있지만 다른 일을 묻는 글. 전과 같이 규정 검색으로 간다.
NOT_ASKED = (
    "휴학은 몇 학기까지 할 수 있나요?", "내일까지 내야 하는 서류가 뭐예요?", "졸업까지 몇 학점 남았어?", "안녕", "고마워", "",
    "학식 카드로 결제돼?", "학식 먹고 배탈 났는데 어디에 신고해?", "학생식당 알바 구해요?", "식권 환불 규정 알려줘", "기숙사 신청 언제야?",
    "기숙사에서 음식 해 먹어도 돼?", "기숙사 통금 몇 시야?", "점심시간에도 학사과 문 열어?", "오늘 휴강이야?", "내일 수업 있어?", "도서관 몇 시까지 해?",
    "학교 근처 맛집 추천해줘", "학식이 뭐야?", "메뉴 화면이 안 열려요", "아침에 일어나기 힘들어", "저녁 수업 있나요?",
    "How do I apply for a leave of absence?", "can i get a refund for my meal plan", "is the library open today", "where is the dormitory office",
    "what is on the final exam", "dinner with my professor tomorrow", "who runs the cafeteria", "good restaurants near campus",
    "怎么申请休学？", "今天晚上宿舍门禁有什么规定", "周五中午宿舍申请有什么？", "食堂可以用支付宝吗", "宿舍几点关门", "图书馆今天开门吗", "附近有什么好吃的餐厅", "食堂招兼职吗",
    # 날과 식당과 끼니가 다 있어도 음식이나 시간을 물은 것이 아니다.
    "오늘 저녁에 학생회관에서 특강 있다던데 신청 어떻게 해", "학식 먹다가 머리카락 나왔는데 어디에 신고해요", "is there a dinner for new students on friday",
    "where do i put the dishes after eating", "今晚学生会馆有什么活动", "आज रात के खाने के समय छात्र केंद्र में जो कार्यक्रम है उसमें कैसे भाग लें",
    # 「저녁까지」, 「점심에도」의 끼니는 밥이 아니라 때이다. 사정에 다른 일이 적혀 있으면 그 일을 물은 것이다.
    "등록금 아직 못 냈는데 오늘 저녁까지 가능해?", "휴학하려는데 점심에도 돼?", "i haven't paid tuition yet, can i do it by dinner tonight?", "学费还没交，今天晚饭前可以吗？",
    "오늘 기숙사에서 라면 끓여도 돼?", "내일 기숙사 입사인데 뭐 주의해야 돼?", "기숙사 저녁 몇 시에 닫아?", "기숙사 아침 몇 시에 열어?", "can i cook ramen in the dorm tonight",
    # 식당이나 음식과 같은 낱말
    "푸름관 택배 끝나고 점심시간에 뭐 해?", "기숙사 저녁 출입 시간이 뭐야?", "what happens at the student union meeting room at lunch?", "메인 캠퍼스 어디야?", "정식 개강 3월 2일 몇 시에 시작해?", "도서관 이용 시간", "성적 떴어?", "이번 금요일 뭐 해?", "학식 상담 주세요",
    "छुट्टी के लिए आवेदन कैसे करूँ?", "हॉस्टल की फीस कितनी है?", "लाइब्रेरी आज खुली है?", "canteen me job milegi kya",
)

# (앞 질문들, 지금 글, 식당, 날, 끼니, 위치·시간을 물었는지). 말하지 않은 것은 앞 질문의 것이다.
FOLLOWED = (
    (["오늘 학식 뭐야"], "내일은?", UNION, day(1), None, False),
    (["오늘 학식 뭐야"], "기숙사는?", DORM, day(0), None, False),
    (["오늘 기숙사 점심 뭐야"], "저녁은?", DORM, day(0), "dinner", False),
    (["오늘 학식 뭐야"], "몇 시까지 해?", UNION, day(0), None, True),
    (["오늘 학식 뭐야", "내일은?"], "그럼 푸름관은?", (PUREUM,), day(1), None, False),
    (["내일 푸름관 저녁 뭐야"], "거기 말고 다른 데는?", (SET, CARTE, SNACK, OREUM_1, OREUM_3), day(1), "dinner", False),
    (["what's for lunch today"], "and tomorrow?", (), day(1), "lunch", False),
    (["dorm menu today"], "what about dinner", DORM, day(0), "dinner", False),
    (["今天食堂吃什么"], "那明天呢？", (), day(1), None, False),
    (["आज कैंटीन में क्या है?"], "और कल?", (), day(1), None, False),
    (["오늘 일품식당 메뉴"], "별로네 다른 데는?", (SET, SNACK, PUREUM, OREUM_1, OREUM_3), day(0), None, False),
    (["오늘 학식 뭐야"], "점심은 먹었고 저녁은?", UNION, day(0), "dinner", False),
    (["오늘 학식 뭐야"], "오늘은 됐고 내일은?", UNION, day(1), None, False),
    (["다음 주 월요일 학식 메뉴"], "그다음 날은?", UNION, (Day("weekday", 0, week=1, later=1),), None, False),
    (["내일 저녁 학식 뭐야"], "기숙사는?", DORM, day(1), "dinner", False),
    # 기숙사 식당을 물은 뒤의 「학교 식당」은 여섯 곳 모두이다. 그냥 「식당」은 앞에서 물은 식당이다.
    (["오늘 기숙사 저녁 메뉴"], "학교 식당은?", (), day(0), "dinner", False),
    (["오늘 기숙사 저녁 메뉴"], "식당은 어디야?", DORM, day(0), "dinner", True),
    # 날까지 말한 온전한 질문은 앞의 끼니를 물려받지 않고, 자리만 물으면 날도 물려받지 않는다.
    (["오늘 아침 메뉴 뭐야"], "오늘 학식 뭐야?", UNION, day(0), None, False),
    (["토요일 저녁 학식 뭐야"], "학생식당 어디야?", UNION, (), None, True),
    # 다른 일을 물은 뒤에도 음식이나 식당을 말하면 식단 질문이다. 알아보지 못한 밥 이야기 뒤에서는 끼니만 말해도 된다.
    (["도서관 몇 시까지 해?"], "점심 뭐 나와?", (), (), "lunch", False),
    (["how many credits do i need"], "what's for dinner", (), (), "dinner", False),
    (["밥 괜찮아?"], "내일 점심은?", (), day(1), "lunch", False),
    (["오늘 학식 뭐야"], "금요일 거도 보여줘", UNION, (Day("weekday", 4),), None, False),
    (["student cafeteria menu today"], "ok and tomorrow?", UNION, day(1), None, False),
    # 다른 일을 물은 뒤의 끼니도 때가 아니라 먹을 것으로 말했으면 식단이다.
    (["휴학은 어떻게 해?"], "오늘 점심 알려줘", (), day(0), "lunch", False),
    (["휴학은 어떻게 해?"], "저녁은?", (), (), "dinner", False),
    (["행정실 몇 시까지 해?"], "오늘 점심은?", (), day(0), "lunch", False),
    # 사이에 한 밥 이야기는 식단 이야기를 끊지 않는다.
    (["오늘 학식 점심 뭐야", "맛있어?"], "저녁은?", UNION, day(0), "dinner", False),
    (["今天食堂午饭吃什么", "多少钱？"], "晚饭呢？", (), day(0), "dinner", False),
    # 자리만 이어 물으면 앞에서 물은 날의 이야기다.
    (["토요일 점심 뭐 나와"], "어디서 먹을 수 있어?", (), (Day("weekday", 5),), "lunch", True),
    (["내일 분식당 식단"], "그 식당 어디야?", (SNACK,), day(1), None, True),
    (["오늘 학식 뭐야"], "방금 도착했는데 몇 시까지 해?", UNION, day(0), None, True),
    # 표에 없는 말을 내뱉었어도 날·끼니·식당을 말했으면 이어진다.
    (["오늘 학식 뭐야"], "돌았다 내일은?", UNION, day(1), None, False),
    (["dorm menu today"], "zoinks, and dinner?", DORM, day(0), "dinner", False),
    (["오늘 학식 뭐야"], "고기가 없네 내일은?", UNION, day(1), None, False),
    (["student cafeteria menu today"], "the cafeteria is closed, what about tomorrow?", UNION, day(1), None, False),
    # 가는 길에 물은 것. 병원에 가는 길이면 병원을 물은 것이다(TURNED_AWAY).
    (["오늘 학식 뭐야"], "지금 가는데 몇 시까지 해?", UNION, day(0), None, True),
    (["오늘 학식 뭐야"], "10분 뒤 도착인데 몇 시까지 해?", UNION, day(0), None, True),
    (["what's for lunch today"], "on my way, how late are they open?", (), day(0), "lunch", True),
    # 다른 일의 시간을 물은 뒤라도 「내일 점심」처럼 이름만 말했으면 그 식단을 찾은 것이다. 「내일 점심은?」은 아니다(TURNED_AWAY).
    (["도서관 몇 시까지 해?"], "내일 점심", (), day(1), "lunch", False),
    (["图书馆几点关门"], "明天午饭", (), day(1), "lunch", False),
    # 방금 본 식단을 되물었다. 지난 금요일이 아니라 이번 주의 금요일이다.
    (["이번 주 학식 메뉴 알려줘"], "금요일은 뭐였지?", UNION, (Day("weekday", 4, week=0),), None, False),
    (["student cafeteria menu this week"], "what was friday again?", UNION, (Day("weekday", 4, week=0),), None, False),
)
# 앞 질문이 식단이어도 다른 이야기로 넘어간 글.
TURNED_AWAY = (
    (["오늘 학식 뭐야"], "고마워"), (["오늘 학식 뭐야"], "휴학은 어떻게 해?"), (["오늘 학식 뭐야"], "방학은 언제야?"), (["오늘 학식 뭐야"], "카드 돼?"),
    (["오늘 학식 뭐야", "휴학은 어떻게 해?"], "내일은?"), (["휴학은 몇 학기까지 돼?"], "내일은?"), ([], "내일은?"), ([], "기숙사는?"),
    (["what's for lunch today"], "thanks"), (["what's for lunch today"], "how many credits do i need"), (["今天食堂吃什么"], "谢谢"),
    (["आज कैंटीन में क्या है?"], "धन्यवाद"),
    (["오늘 학식 뭐야"], "학생식당에 물건 놓고 왔는데 어디로 가?"), (["오늘 학식 뭐야"], "어제 밥에서 머리카락 나왔는데 어디에 말해?"),
    # 앞에서 물은 곳이나 일의 시간을 이어 물었다.
    (["행정실 몇 시까지 해?"], "점심에도 해?"), (["수강신청 언제까지야?"], "내일 저녁까지야?"), (["what time does the office close"], "what about lunch"),
    (["图书馆几点关门"], "晚饭以后呢"), (["오늘 학식 뭐야", "도서관은 몇 시까지야?"], "저녁에도 해?"),
    # 앞 답을 보고 한 말뿐이거나, 다른 일을 말하고 그 일을 물었다.
    (["오늘 학식 뭐야"], "어제랑 똑같네"), (["오늘 학식 뭐야"], "내일 시험인데 몇 시에 시작해?"), (["오늘 학식 뭐야"], "과제 망했다 내일은?"),
    (["what's for lunch today"], "i have to pay tuition, where is it?"), (["今天食堂吃什么"], "我要交学费，去哪里？"),
    (["오늘 학식 뭐야"], "병원 가는데 몇 시까지 해?"), (["오늘 학식 뭐야"], "수업 취소됐는데 언제 다시 해?"), (["오늘 학식 뭐야"], "점심 맛있게 먹어"),
    # 다른 곳이 닫았거나 다른 일이 생겼다는 말은 앞 답에 대한 말이 아니다.
    (["오늘 학식 뭐야"], "약국 닫았네 토요일은?"), (["오늘 학식 뭐야"], "보강 잡혔어 토요일 몇 시야?"), (["오늘 학식 뭐야"], "눈 온다 내일은?"),
    (["what's for lunch today"], "the bank is closed, what about monday?"), (["今天食堂吃什么"], "银行关门了，明天几点开？"),
    # 다른 일이 언제인지를 물은 뒤의 끼니와 날은 그 일의 때이다.
    (["증명서 발급 언제 돼?"], "점심은?"), (["도서관 몇 시까지 해?"], "내일 점심은?"), (["도서관 몇 시까지 해?"], "일요일 저녁은?"), (["헬스장 몇 시까지 해?"], "아침엔 몇 시부터 해?"),
    (["상담 예약하고 싶어"], "내일 점심은 돼?"), (["when is the bank open?"], "saturday lunch?"),
)


class ReadQuestionTest(unittest.TestCase):
    def test_questions_about_food_and_cafeterias_are_read(self):
        for message, places, days, asked_meal, info in ASKED:
            with self.subTest(message=message):
                self.assertEqual(read_menu_question(message), MenuQuestion(places, days, asked_meal, info))

    def test_other_questions_are_left_to_the_regulations(self):
        for message in NOT_ASKED:
            with self.subTest(message=message):
                self.assertIsNone(read_menu_question(message))

    def test_short_messages_take_what_they_do_not_say_from_the_question_before(self):
        for previous, message, places, days, asked_meal, info in FOLLOWED:
            with self.subTest(previous=previous, message=message):
                self.assertEqual(read_menu_question(message, previous), MenuQuestion(places, days, asked_meal, info))

    def test_a_full_question_means_the_same_after_another(self):
        """말한 날·식당·끼니는 앞에서 무엇을 물었든 그대로다. 말하지 않은 것만 앞 질문의 것을 쓴다."""
        for message, places, days, asked_meal, _ in ASKED:
            for previous in ("오늘 분식당 점심 뭐야", "dorm menu tomorrow"):
                with self.subTest(previous=previous, message=message):
                    asked = read_menu_question(message, [previous])
                    self.assertEqual(
                        (places and asked.places, days and asked.days, asked_meal and asked.meal), (places, days, asked_meal)
                    )

    def test_a_message_that_turns_to_something_else_does_not_continue(self):
        for previous, message in TURNED_AWAY:
            with self.subTest(previous=previous, message=message):
                self.assertIsNone(read_menu_question(message, previous))

    def test_what_is_told_first_does_not_change_what_is_asked(self):
        """사정은 묻는 것을 바꾸지 않는다. 묻는 마디가 날을 말하지 않았을 때만 사정에 적힌 날을 쓴다."""
        for told, days in (("수업 끝났는데", ()), ("내일 휴강인데", day(1)), ("비가 많이 오는데", ()), ("지갑을 잃어버렸는데", ())):
            for ask in ("오늘 학식 뭐야?", "기숙사 저녁 뭐 나와?", "점심 추천해줘", "학생식당 메뉴 알려줘"):
                with self.subTest(told=told, ask=ask):
                    alone = read_menu_question(ask)
                    self.assertEqual(read_menu_question(f"{told} {ask}"), replace(alone, days=alone.days or days))

    def test_only_a_day_ahead_is_taken_from_what_is_told(self):
        """날수(「2일 남았는데」), 지난 일의 날, 마감일은 묻는 날이 아니다. 앞으로 있을 일을 듣거나 정한 날은 묻는 날이다."""
        friday = (Day("weekday", 4),)
        for told, days in (
            ("시험 2일 남았는데", ()), ("3일째 야근인데", ()), ("금요일에 이사했는데", ()), ("금요일까지 과제인데", ()), ("금요일 마감인데", ()),
            ("금요일에 개강한다고 들었는데", friday), ("금요일에 오라고 문자 왔는데", friday), ("금요일로 바뀌었는데", friday), ("내일 아침은 안 먹을 건데", day(1)),
        ):
            for ask in ("학식 뭐 나와?", "기숙사 저녁 뭐야?", "점심 추천해줘", "학생식당 몇 시까지 해?"):
                with self.subTest(told=told, ask=ask):
                    self.assertEqual(read_menu_question(f"{told} {ask}"), replace(read_menu_question(ask), days=days))

    def test_dinner_before_an_exam_is_eaten_today(self):
        """「내일 시험인데 저녁 뭐 나와?」는 오늘 저녁을, 「내일 시험인데 아침 뭐 나와?」는 내일 아침을 물은 것이다."""
        for message, days in (
            ("내일 시험인데 저녁 뭐 나와?", ()), ("내일 시험인데 아침 뭐 나와?", day(1)), ("내일 시험인데 학식 뭐 나와?", day(1)),
            ("내일 시험인데 그날 저녁 뭐 나와?", day(1)), ("내일 시험 끝나는데 저녁 뭐 나와?", day(1)), ("다음 주에 시험인데 점심 뭐 나와?", ()),
            ("i have an exam tomorrow, what's for dinner?", ()), ("i have an exam tomorrow, what's for breakfast?", day(1)), ("明天考试，晚饭有什么？", ()),
        ):
            with self.subTest(message=message):
                self.assertEqual(read_menu_question(message).days, days)

    def test_a_short_question_after_other_business_is_about_that_business(self):
        """앞에서 식단을 물었어도, 다른 일을 말하고 때나 곳만 물은 글은 그 일을 물은 것이다."""
        for told in ("전과하고 싶은데", "서류를 떼야 하는데", "등록금을 못 냈는데", "학생증을 잃어버렸는데"):
            for ask in ("언제 해?", "어디로 가?", "몇 시까지 해?", "내일은?", "점심에도 돼?"):
                with self.subTest(told=told, ask=ask):
                    self.assertIsNone(read_menu_question(f"{told} {ask}", ["오늘 학식 뭐야"]))

    def test_words_about_the_answer_do_not_change_the_question(self):
        """「헐 내일은?」은 「내일은?」과 같다. 「헐」만 따로 보낸 뒤에 「내일은?」이라고 해도 같다."""
        talks = {
            "오늘 학식 뭐야": (("헐", "별로네", "먹을 게 없네", "오 맛있겠다!", "고마워", "ㅋㅋ"), ("내일은?", "기숙사는?", "몇 시까지 해?", "어디야?", "다른 건 없어?")),
            "what's at the student cafeteria today": (("wow,", "not my thing,", "looks good!", "thanks,"), ("what about tomorrow?", "and dinner?", "until when?")),
            "今天学生食堂吃什么": (("哇，", "看起来不错，", "没什么好吃的，", "谢谢，"), ("明天呢？", "晚饭呢？", "几点关门？")),
            "आज छात्र कैंटीन में क्या है?": (("वाह,", "ठीक है,", "पसंद नहीं आया,", "theek hai,"), ("और कल?", "डिनर?", "कितने बजे तक?")),
        }
        for first, (said, asks) in talks.items():
            for word in said:
                for ask in asks:
                    with self.subTest(word=word, ask=ask):
                        alone = read_menu_question(ask, [first])
                        self.assertIsNotNone(alone)
                        self.assertEqual(read_menu_question(f"{word} {ask}", [first]), alone)
                        self.assertEqual(read_menu_question(ask, [first, word]), alone)

    def test_long_messages_and_days_that_do_not_exist_are_left_alone(self):
        self.assertIsNotNone(read_menu_question("오늘 학식 뭐야" + "?" * (MAX_QUESTION_CHARS - 8)))
        self.assertIsNone(read_menu_question("오늘 학식 뭐야" + "?" * MAX_QUESTION_CHARS))
        self.assertIsNone(read_menu_question("13월 40일 학식 뭐야"))

    def test_capitals_width_and_repeated_marks_do_not_matter(self):
        for message in ("WHAT'S FOR LUNCH TODAY???", "what’s for lunch today", "Whats for lunch today"):
            with self.subTest(message=message):
                self.assertEqual(read_menu_question(message), MenuQuestion((), day(0), "lunch"))
        self.assertEqual(read_menu_question("오늘 학식 뭐야ㅋㅋㅋ"), read_menu_question("오늘 학식 뭐야"))

    def test_every_word_of_the_tables_has_the_shape_the_question_is_put_into(self):
        """표의 말이 질문과 다른 꼴로 적혀 있으면 영영 맞지 않는다."""
        for name in ("COMMON", "SETTING", "LINKS", "ENDINGS"):
            for word in getattr(menu_words, name):
                with self.subTest(table=name, word=word):
                    self.assertEqual(menu_words.plain(word).strip(), word)


# ---------------------------------------------------------------------------
# 날 읽기
# ---------------------------------------------------------------------------

# 「… 학식 메뉴」라고 물었을 때의 날들. 오늘은 2099년 1월 1일 목요일이다.
DATES = (
    ("", ["2099-01-01"]), ("오늘", ["2099-01-01"]), ("내일", ["2099-01-02"]), ("모레", ["2099-01-03"]), ("어제", ["2098-12-31"]),
    ("목요일", ["2099-01-01"]), ("월요일", ["2099-01-05"]), ("이번 주 월요일", ["2098-12-29"]),  # 주를 말하지 않으면 다음에 오는 그 요일이다.
    ("다음 주 월요일이랑 수요일", ["2099-01-05", "2099-01-07"]),
    ("다음 주 월요일부터 수요일까지", ["2099-01-05", "2099-01-06", "2099-01-07"]),
    ("금요일까지", ["2099-01-01", "2099-01-02"]),
    ("이번 주", ["2099-01-01", "2099-01-02", "2099-01-03", "2099-01-04"]),  # 지난 월·화·수요일은 빼고 센다.
    ("주말", ["2099-01-03", "2099-01-04"]), ("다음 주 주말", ["2099-01-10", "2099-01-11"]),
    ("1월 5일", ["2099-01-05"]), ("1월 5일 월요일", ["2099-01-05"]), ("5일", ["2099-01-05"]),
    ("12월 30일", ["2098-12-30"]), ("크리스마스", ["2098-12-25"]),  # 연도를 말하지 않으면 오늘에서 가까운 해다.
    ("2월 30일", []),
    ("2일 전", ["2098-12-30"]), ("앞으로 3일 동안", ["2099-01-01", "2099-01-02", "2099-01-03"]),  # 「2일 남았는데」의 2일은 날이 아니다.
    ("금일", ["2099-01-01"]), ("이틀 뒤", ["2099-01-03"]), ("2 days from now", ["2099-01-03"]),
    ("이번 금요일", ["2099-01-02"]), ("다음 금요일", ["2099-01-09"]), ("지난 금요일", ["2098-12-26"]), ("다음 주말", ["2099-01-10", "2099-01-11"]),
)


class AskedDatesTest(unittest.TestCase):
    def dates(self, message, previous=(), today=THURSDAY):
        return [each.isoformat() for each in asked_dates(read_menu_question(message, previous).days, today)]

    def test_words_for_days_become_dates(self):
        """이어 묻는 글에서도 같은 날이다. 「다음 주 월요일 메뉴는?」의 다음을 내뱉은 말로 보고 떼면 이번 월요일이 된다."""
        for words, expected in DATES:
            with self.subTest(words=words):
                self.assertEqual(self.dates(f"{words} 학식 메뉴"), expected)
                self.assertEqual(self.dates(f"{words} 메뉴는?", ["오늘 기숙사 저녁 뭐야"]), expected)

    def test_this_week_and_the_weekend_never_go_back(self):
        sunday = THURSDAY + timedelta(days=3)
        for words in ("이번 주", "주말"):
            with self.subTest(words=words):
                self.assertEqual(self.dates(f"{words} 학식 메뉴", today=sunday), ["2099-01-04"])

    def test_this_friday_is_ahead_and_next_monday_is_not_today(self):
        sunday, monday = THURSDAY + timedelta(days=3), THURSDAY + timedelta(days=4)
        for words, today, expected in (
            ("이번 금요일", sunday, "2099-01-09"), ("this friday", sunday, "2099-01-09"), ("this coming monday", THURSDAY, "2099-01-05"),
            ("다음 월요일", sunday, "2099-01-05"), ("다음 월요일", monday, "2099-01-12"),
        ):
            with self.subTest(words=words, today=today):
                self.assertEqual(self.dates(f"{words} 학식 메뉴", today=today), [expected])

    def test_the_past_tense_means_the_last_such_day(self):
        for message in ("월요일에 학식 뭐 나왔어?", "이번 월요일 학식 뭐였어?", "what did the student cafeteria serve on monday"):
            with self.subTest(message=message):
                self.assertEqual(self.dates(message), ["2098-12-29"])

    def test_what_was_shown_for_this_week_is_not_last_week(self):
        for message, previous in (("월요일은 뭐였지?", ["이번 주 학식 메뉴"]), ("토요일 점심 뭐였더라?", ["이번 주 학식 메뉴"]), ("토요일 학식 뭐라고 했지?", ())):
            with self.subTest(message=message):
                self.assertEqual(self.dates(message, previous), ["2098-12-29" if "월" in message else "2099-01-03"])

    def test_the_day_after_is_counted_from_the_question_before(self):
        self.assertEqual(self.dates("그다음 날은?", ["다음 주 월요일 학식 메뉴"]), ["2099-01-06"])


# ---------------------------------------------------------------------------
# 답 쓰기
# ---------------------------------------------------------------------------


def week(monday, *days):
    """월요일부터 하루씩의 식단. 모자란 날은 마지막 것을 되풀이하고, 하나도 주지 않으면 등록된 식단이 없는 주다."""
    found = [days[min(number, len(days) - 1)] for number in range(7)] if days else []
    kept = tuple(MenuDay(date=monday + timedelta(days=number), meals=meals) for number, meals in enumerate(found))
    return {monday: menus.WeekMenu(monday=monday, fetched_at=START, days=kept)}


def closed(*names, note="신정"):
    return [meal(name=name, note=note, closed=True) for name in names]


SET_MEALS = [meal("가상 달밥", "*가상 별볶음", "가상 해국", note="정식 6,000원 · 11:00~13:30")]
CARTE_MEALS = [meal("가상 구름덮밥", "가상 번개국수", name="일품요리"), meal("가상 노을찌개", name="일품요리", note="16:30~18:30")]
PUREUM_MEALS = [meal("가상 솔밥", "가상 콩국"), meal("가상 별밥", "가상 비빔나물", name="석식")]
OREUM_MEALS = [meal("가상 꽃밥", "가상 풀국", note="배식시간 12:00~13:00"), meal("가상 나무밥", name="석식", note="배식시간 17:00~18:00")]
# 목요일(오늘)까지 열고 금요일부터 쉰다. 푸름관은 금요일 칸에 까닭만 적혀 있고 토요일에 쉰다. 다음 주는 푸름관만 읽었다.
WEEKS = {
    SET: week(MONDAY, *[SET_MEALS] * 4, closed("중식")),
    CARTE: week(MONDAY, *[CARTE_MEALS] * 4, closed("일품요리")),
    SNACK: week(MONDAY, closed("일품요리")),
    PUREUM: week(MONDAY, *[PUREUM_MEALS] * 4, [meal(note="크리스마스")], closed("중식", "석식", note=None), PUREUM_MEALS)
    | week(NEXT_MONDAY, [meal("가상 새밥", "가상 새국")]),
    OREUM_1: week(MONDAY, OREUM_MEALS),
    OREUM_3: week(MONDAY),
}
LIVE = menus.MenuSnapshot("live", START, THURSDAY, WEEKS)
STALE = menus.MenuSnapshot("stale", START - timedelta(days=2), THURSDAY, WEEKS)
NOTHING_READ = menus.MenuSnapshot("unavailable", None, THURSDAY, {})

READ_AT = "학교 식단 페이지 1월 1일 12:00 기준"
HOURS_TITLE = "식당의 자리와 운영 시간입니다(학교 누리집 2026-12-27 확인)."
PUREUM_HOURS = (
    "· 푸름관 식당: 생활관(관리동) 1층 · 2학기: 중식 11:30~13:30(주말 12:00~13:00), 석식 17:00~19:00(주말 17:00~18:00)."
    " 방학: 중식 12:00~13:00, 석식 17:00~18:00"
)
OREUM_3_HOURS = "· 오름관 3동 식당: 오름관 3동 · 2학기: 중식 11:30~13:30(주말 12:00~13:30), 석식 17:00~19:00(주말 17:00~18:30)"
NOT_POSTED = "학교가 이번 주 식단을 올리지 않은 식당: 오름관 3동 식당."


def reply(message, previous=(), snapshot=LIVE, lang="ko", markdown=False):
    question = read_menu_question(message, previous)
    return build_menu_answer(question, snapshot, None, lang=lang, markdown=markdown, followed=bool(previous))


class AnswerTest(unittest.TestCase):
    maxDiff = None

    def says(self, message, *blocks, previous=(), snapshot=LIVE, markdown=False):
        """답 전체가 이 토막들(빈 줄로 나뉜다)과 글자까지 같은지 본다."""
        self.assertEqual(reply(message, previous, snapshot, markdown=markdown)["answer"], "\n\n".join(blocks))

    def test_dishes_are_copied_and_closed_places_are_named(self):
        self.says(
            "오늘 학식 뭐야",
            "오늘(1월 1일 목요일) 식단입니다.",
            "정찬식당 · 학생회관 B106", "· 중식: 가상 달밥, *가상 별볶음, 가상 해국 (정식 6,000원 · 11:00~13:30)",
            "일품식당 · 학생회관 B104", "· 일품요리: 가상 구름덮밥, 가상 번개국수\n· 일품요리: 가상 노을찌개 (16:30~18:30)",
            "오늘(1월 1일 목요일) 운영하지 않는 식당: 분식당(신정).",
            "* 돼지고기가 든 메뉴 · 돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님): 일품식당",
            READ_AT,
        )

    def test_a_meal_picks_its_own_dishes(self):
        """이름에 끼니가 없는 일품요리는 적힌 시간으로 가른다."""
        self.says(
            "오늘 저녁 뭐 나와",
            "오늘(1월 1일 목요일) 저녁 식단입니다.",
            "일품식당 · 학생회관 B104", "· 일품요리: 가상 노을찌개 (16:30~18:30)",
            "푸름관 식당 · 생활관(관리동) 1층", "· 석식: 가상 별밥, 가상 비빔나물",
            "오름관 1동 식당 · 오름관 1동 1층", "· 석식: 가상 나무밥 (배식시간 17:00~18:00)",
            "오늘(1월 1일 목요일) 저녁에 운영하지 않는 식당: 분식당(신정).",
            "오늘(1월 1일 목요일) 저녁 식단이 없는 식당: 정찬식당.",
            NOT_POSTED,
            "돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님): 일품식당, 푸름관 식당, 오름관 1동 식당",
            READ_AT,
        )
        lunch = reply("오늘 점심 학식 뭐야")["answer"]
        self.assertIn("가상 구름덮밥", lunch)
        self.assertNotIn("가상 노을찌개", lunch)

    def test_markdown_marks_names_and_keeps_the_pork_sign(self):
        self.says(
            "오늘 정찬식당 뭐야",
            "오늘(1월 1일 목요일) 식단입니다.",
            "**정찬식당** · 학생회관 B106", "- **중식**: 가상 달밥, \\*가상 별볶음, 가상 해국 (정식 6,000원 · 11:00~13:30)",
            "\\* 돼지고기가 든 메뉴",
            READ_AT,
            markdown=True,
        )

    def test_every_reason_for_an_empty_day_is_told_apart(self):
        """쉬는 날, 까닭만 적힌 칸, 올리지 않은 주, 아직 읽지 못한 주는 서로 다른 말로 적는다. 「식단이 없다」를 「쉰다」고 하지 않는다."""
        tomorrow = reply("내일 식당 메뉴")["answer"]
        self.assertIn("내일(1월 2일 금요일) 운영하지 않는 식당: 정찬식당(신정), 일품식당(신정), 분식당(신정).", tomorrow)
        self.assertIn("내일(1월 2일 금요일) 식단이 없는 식당: 푸름관 식당(크리스마스).", tomorrow)
        self.assertIn(NOT_POSTED, tomorrow)
        self.says("푸름관 토요일 메뉴", "모레(1월 3일 토요일) 운영하지 않는 식당: 푸름관 식당.", READ_AT)
        self.says(
            "다음 주 월요일 기숙사 식단",
            "1월 5일 월요일 식단입니다.",
            "푸름관 식당 · 생활관(관리동) 1층", "· 중식: 가상 새밥, 가상 새국",
            "다음 주 식단을 아직 확인할 수 없는 식당: 오름관 1동 식당, 오름관 3동 식당.",
            "돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님): 푸름관 식당",
            READ_AT,
        )

    def test_a_week_is_listed_by_day(self):
        self.says(
            "이번 주 푸름관 저녁 뭐야",
            "1월 1일 목요일 ~ 1월 4일 일요일 저녁 식단입니다.",
            "푸름관 식당 · 생활관(관리동) 1층",
            "· 1월 1일 목요일 · 석식: 가상 별밥, 가상 비빔나물\n· 1월 2일 금요일: 식단이 없습니다.\n"
            "· 1월 3일 토요일: 운영하지 않습니다.\n· 1월 4일 일요일 · 석식: 가상 별밥, 가상 비빔나물",
            "돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님): 푸름관 식당",
            READ_AT,
        )

    def test_days_out_of_reach_are_not_guessed(self):
        for message in ("다다음 주 학식 메뉴", "크리스마스 학식 메뉴", "2월 30일 학식 메뉴"):
            with self.subTest(message=message):
                self.says(message, "이번 주와 다음 주 식단만 확인할 수 있습니다.")

    def test_old_and_unread_menus_say_so(self):
        old = reply("오늘 정찬식당 뭐야", snapshot=STALE)["answer"]
        self.assertIn("가상 달밥", old)
        self.assertTrue(old.endswith("학교 식단 페이지 12월 30일 12:00 기준 · 하루 넘게 새로 읽지 못함"), old)
        self.says("오늘 푸름관 뭐야", "식단을 불러오지 못한 식당: 푸름관 식당.", HOURS_TITLE, PUREUM_HOURS, snapshot=NOTHING_READ)

    def test_where_and_when(self):
        self.says("푸름관 식당 어디야?", HOURS_TITLE, PUREUM_HOURS)
        self.says(
            "토요일에 식당 열어?",
            "모레(1월 3일 토요일) 운영하는 식당과 배식 시간입니다.",
            "· 오름관 1동 식당: 오름관 1동 1층 · 중식 (배식시간 12:00~13:00), 석식 (배식시간 17:00~18:00)",
            "모레(1월 3일 토요일) 운영하지 않는 식당: 정찬식당(신정), 일품식당(신정), 분식당(신정), 푸름관 식당.",
            NOT_POSTED, HOURS_TITLE, OREUM_3_HOURS, READ_AT,
        )

    def test_a_meal_that_rests_is_not_given_its_usual_hours_alone(self):
        half = menus.MenuSnapshot("live", START, THURSDAY, WEEKS | {
            PUREUM: week(MONDAY, [PUREUM_MEALS[0], *closed("석식")]), OREUM_1: week(MONDAY, [OREUM_MEALS[0], *closed("석식", note=None)]),
        })
        self.says(
            "오늘 기숙사 식당 몇 시까지 해?",
            "오늘(1월 1일 목요일) 운영하는 식당과 배식 시간입니다.",
            f"{PUREUM_HOURS} · 석식: 운영하지 않습니다(신정).\n"
            "· 오름관 1동 식당: 오름관 1동 1층 · 중식 (배식시간 12:00~13:00) · 석식: 운영하지 않습니다.",
            NOT_POSTED, HOURS_TITLE, OREUM_3_HOURS, READ_AT,
            snapshot=half,
        )

    def test_a_closed_day_still_tells_where_the_place_is(self):
        self.says(
            "내일 정찬식당 어디야?",
            "내일(1월 2일 금요일) 운영하지 않는 식당: 정찬식당(신정).",
            HOURS_TITLE, "· 정찬식당: 학생회관 B106 · 중식 11:30~13:30",
            READ_AT,
        )

    def test_food_and_hours_asked_together_are_both_answered(self):
        self.says(
            "푸름관 저녁 뭐고 몇 시까지 해?",
            "오늘(1월 1일 목요일) 저녁 식단입니다.",
            "푸름관 식당 · 생활관(관리동) 1층", "· 석식: 가상 별밥, 가상 비빔나물",
            HOURS_TITLE, PUREUM_HOURS,
            "돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님): 푸름관 식당",
            READ_AT,
        )

    def test_other_languages_say_the_same_in_as_many_lines(self):
        """학교가 한국어로만 적은 음식 이름 말고는 한글이 없다."""
        for message in ("오늘 학식 뭐야", "오늘 저녁 뭐 나와", "내일 식당 메뉴", "이번 주 푸름관 저녁 뭐야", "다다음 주 학식 메뉴", "토요일에 식당 열어?", "식당 어디야?", "주말에 식당 열어?"):
            for snapshot in (LIVE, STALE, NOTHING_READ):
                korean = reply(message, snapshot=snapshot)["answer"].splitlines()
                for lang in LANGS[1:]:
                    with self.subTest(message=message, lang=lang, status=snapshot.status):
                        lines = reply(message, snapshot=snapshot, lang=lang)["answer"].splitlines()
                        self.assertEqual(len(lines), len(korean))
                        self.assertNotRegex(re.sub("가상 [가-힣]+", "", "\n".join(lines)), HANGUL)

    def test_a_follow_up_says_how_it_was_understood(self):
        self.assertNotIn("understood_question", reply("오늘 학식 뭐야"))
        result = reply("내일은?", ["오늘 학식 뭐야"])
        self.assertEqual(result["understood_question"], "1월 2일 · 학생 식당 · 식단")
        self.assertTrue(result["answer"].startswith("내일(1월 2일 금요일) 운영하지 않는 식당"), result["answer"])

    def test_what_was_understood_reads_back_to_the_same_question(self):
        """화면은 이 글을 다음 질문의 앞 질문으로 보낸다. 다르게 읽히면 이어 묻기가 끊긴다."""
        talks = (
            (["오늘 학식 뭐야"], "내일은?"), (["오늘 학식 뭐야"], "기숙사는?"), (["오늘 기숙사 점심 뭐야"], "저녁은?"), (["내일 기숙사 저녁 뭐야"], "몇 시까지 해?"),
            (["오늘 식당 메뉴"], "이번 주는?"), (["내일 푸름관 저녁 뭐야"], "거기 말고 다른 데는?"), (["다음 주 월요일 학식 뭐야"], "수요일은?"),
            (["내일 기숙사 저녁 뭐야"], "오름관 3동은 빼고"), (["오늘 학식 뭐야"], "이번 주말 푸름관이랑 오름관 1동은?"), (["오늘 학식 뭐야"], "다음 주 월요일 메뉴는?"),
        )
        for previous, message in talks:
            question = read_menu_question(message, previous)
            for lang in LANGS:
                with self.subTest(previous=previous, message=message, lang=lang):
                    text = reply(message, previous, lang=lang)["understood_question"]
                    again = read_menu_question(text)
                    self.assertLessEqual(len(text), MAX_QUESTION_CHARS)
                    self.assertEqual((again.places, again.meal, again.info), (question.places, question.meal, question.info), text)
                    self.assertEqual(asked_dates(again.days, THURSDAY), asked_dates(question.days, THURSDAY), text)


# ---------------------------------------------------------------------------
# 질문 주소 두 개
# ---------------------------------------------------------------------------


class RouteTest(unittest.TestCase):
    SIGNED_IN = {"use_academic_data": True, "student_id": "demo-d02"}

    def setUp(self):
        clock = Clock()
        self.relay = FakeRelay(relay_text(WEEKS))
        self.feed = menus.MenuFeed(self.refuse, clock=clock, now=clock.now, relay=self.relay.fetch)
        self.transport = CallsTransport()  # AI를 부르면 꺼낼 응답이 없어 실패한다.
        self.app = create_app(chat_retrieval=fictional_retrieval())
        self.app.state.ai_chat = AiChat(SETTINGS, transport=self.transport)

        async def provide_feed():
            return self.feed

        self.app.dependency_overrides[menus.get_menu_feed] = provide_feed

    async def refuse(self, url):
        raise ConnectionError("가상 연결 실패")

    def ask(self, message, **fields):
        response = call_app(self.app, "POST", CHAT, json_body={"message": message, "session_id": SESSION, **fields})
        self.assertEqual(response.status, 200)
        return response.json()

    def test_both_addresses_answer_without_ai(self):
        for lang in LANGS:
            with self.subTest(lang=lang):
                body = self.ask("오늘 학식 뭐야", lang=lang, answer_format="markdown")
                self.assertEqual(set(body), SIX_FIELDS)
                self.assertEqual((body["session_id"], body["answered"], body["personalized"], body["citations"]), (SESSION, True, False, []))
                self.assertEqual(body["answer"], reply("오늘 학식 뭐야", lang=lang, markdown=True)["answer"])

                response = stream_app(self.app, STREAM, json_body={"message": "오늘 학식 뭐야", "session_id": SESSION, "lang": lang, "answer_format": "markdown"})
                events = parse_events(response.text())
                self.assertEqual([name for name, _ in events], ["meta", "answer", "done"])
                meta, text, _ = (data for _, data in events)
                self.assertEqual((meta["session_id"], meta["answered"], meta["personalized"], meta["citations"]), (SESSION, True, False, []))
                self.assertNotIn("understood_question", meta)
                self.assertEqual(text, {"text": body["answer"], "replace": False})
        self.assertEqual(self.transport.calls, [])
        self.assertEqual(self.relay.asked, 1)  # 한 번 읽은 식단을 다시 쓴다.

    def test_plain_text_is_the_default(self):
        self.assertEqual(self.ask("오늘 학식 뭐야")["answer"], reply("오늘 학식 뭐야")["answer"])

    def test_a_follow_up_tells_the_screen_what_was_understood(self):
        fields = {"previous_questions": ["오늘 학식 뭐야"]}
        body = self.ask("내일은?", **fields)
        self.assertEqual(set(body), SIX_FIELDS | {"understood_question"})
        self.assertEqual(body["understood_question"], "1월 2일 · 학생 식당 · 식단")
        response = stream_app(self.app, STREAM, json_body={"message": "내일은?", "session_id": SESSION, **fields})
        self.assertEqual(parse_events(response.text())[0][1]["understood_question"], body["understood_question"])
        self.assertNotIn("understood_question", self.ask("오늘 기숙사 저녁 뭐야", **fields))  # 혼자서도 뜻이 서는 질문

    def test_other_questions_never_touch_the_menus(self):
        """규정과 학생 기록을 묻는 말은 식단을 읽지도 않고 전과 똑같이 답한다."""
        self.app.state.ai_chat = None
        plain = create_app(chat_retrieval=fictional_retrieval())
        for fields in ({}, self.SIGNED_IN):
            for message in ("졸업 요건이 뭐야?", "휴학은 몇 학기까지 할 수 있나요?", "나 졸업학점 얼마나 남았어?", "기숙사에서 음식 해 먹어도 돼?"):
                with self.subTest(message=message, signed_in=bool(fields)):
                    body = self.ask(message, **fields)
                    old = call_app(plain, "POST", CHAT, json_body={"message": message, "session_id": SESSION, **fields}).json()
                    self.assertEqual({**body, "latency_ms": None}, {**old, "latency_ms": None})
        self.assertEqual(self.relay.asked, 0)

    def test_a_signed_in_student_gets_the_same_menu(self):
        body = self.ask("오늘 학식 뭐야", **self.SIGNED_IN)
        self.assertEqual((body["answer"], body["personalized"]), (reply("오늘 학식 뭐야")["answer"], False))
        self.assertNotIn("record", body)
        self.assertIn("record", self.ask("나 졸업학점 얼마나 남았어?", **self.SIGNED_IN))

    def test_an_unreachable_menu_still_gives_the_hours(self):
        self.relay.answer = ConnectionError("가상 연결 실패")
        body = self.ask("오늘 푸름관 뭐야")
        self.assertTrue(body["answered"])
        self.assertEqual(body["answer"], "\n\n".join(("식단을 불러오지 못한 식당: 푸름관 식당.", HOURS_TITLE, PUREUM_HOURS)))


if __name__ == "__main__":
    unittest.main()

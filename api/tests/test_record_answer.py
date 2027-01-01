"""로그인한 가상 학생이 자기 기록을 물었을 때의 채팅 답을 확인한다.

세 부분이다. 첫째는 「내 기록」을 묻는 말과 규정을 묻는 말을 가려내는지, 둘째는 답의 숫자와 글이 학적 기록과 같은지,
셋째는 질문 주소 두 개가 로그인한 학생에게만 이 답을 주고 나머지는 전과 똑같이 답하는지다. 학생·규정·AI는 모두 가상이다.
"""

import asyncio
import json
import re
import sys
import time
import unittest
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import get_args
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.tests.asgi_harness import call_app, parse_events, stream_app
from api.tests.test_ai_chat import SETTINGS, SortingTransport as CallsTransport, delta, sse
from app.main import create_app
from app.schemas.student_record import ChatRecord, RecordTopic
from app.services import graduation_rules
from app.services.ai_chat import AiChat
from app.services.chat_retrieval import ChatRetrieval
from app.services.chat_stub import build_stub_chat_result
from app.services.course_diagnosis import COURSE_HISTORIES, diagnose
from app.services.course_words import find_courses
from app.services.curriculum_ce import COURSE_NAMES
from app.services.demo_login import DEMO_ACCOUNTS
from app.services.localize import Lang
from app.services.record_answer import TOPICS, Desk, build_record_answer, render
from app.services.record_asks import asks, spread_over
from app.services.record_lead import lead
from app.services.record_parts import claimed_done, leaves_out, parts, several
from app.services.record_questions import MAX_QUESTION_CHARS, RecordQuestion, asked_grades, grades_below, periods, read_question, school_year, sharpen
from app.services.record_sorter import LIST_PROMPT, RULES, SORT_PROMPT, Asked, Sorting, counts_own, decide, needs_second_look, read_label, read_list, sort_messages, worth_asking
from app.services.student_record import build_student_record, read_progress


CHAT, STREAM = "/api/v1/chat", "/api/v1/chat/stream"
SIX_FIELDS = {"session_id", "answer", "citations", "answered", "personalized", "latency_ms"}
STUDENT_IDS = tuple(account[2] for account in DEMO_ACCOUNTS)
LANGS = get_args(Lang)
HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
SESSION = "00000000-0000-4000-8000-000000000001"

# (질문, 주제, 콕 집어 물은 것). 로그인한 학생이 자기 이야기를 묻는 말이다.
OWN = (
    ("나 졸업학점 얼마나 남았어?", "credits", None),
    ("졸업까지 몇 학점 남았어?", "credits", None),
    ("나 전공 학점 얼마나 부족해?", "credits", "major"),
    ("교양 몇 학점 더 들어야 돼?", "credits", "general"),
    ("지금까지 몇 학점 들었어?", "credits", None),
    ("내가 졸업을 하려면 뭘 해야할까? 나 졸업할 수 있을까?", "graduation", None),
    ("저 졸업할 수 있나요?", "graduation", None),
    ("졸업까지 뭐가 부족해?", "graduation", None),
    ("나 이대로 가면 졸업할 수 있어?", "graduation", None),
    ("졸업 체크 해줘", "graduation", None),
    ("전공필수 뭐 남았어?", "required_courses", None),
    ("나 전필 다 들었어?", "required_courses", None),
    ("재수강해야 하는 과목 있어?", "required_courses", "retake"),
    ("내가 F 받은 과목 뭐야?", "required_courses", "retake"),
    ("다음 학기에 뭐 들어야 해?", "required_courses", "next_term"),
    ("비교과 얼마나 부족해?", "extracurricular", None),
    ("내 마일리지 몇 점이야?", "extracurricular", None),
    ("비교과 프로그램 추천해줘", "extracurricular", None),
    ("나 진로상담 몇 번 했어?", "extracurricular", "counseling"),
    ("나 상담 다 했어?", "extracurricular", "counseling"),
    ("진로상담 아직 안한거 같은데 확인좀", "extracurricular", "counseling"),
    ("교수님이랑 상담한거 몇번으로 잡혀있나요", "extracurricular", "advisor"),
    ("나 기본전공 얼마나 남았어?", "credits", "basic_major"),
    ("기본전공은 이제 안들어도 되나", "credits", "basic_major"),
    ("심화전공 트랙 나 어디에 제일 가까워?", "credits", "advanced_major"),
    ("트랙 하나라도 완성된거 있음?", "credits", "advanced_major"),
    ("나 몇 학기 남았어?", "credits", None),
    ("나 운영체제 들었어?", "grades", "course"),
    ("자료구조 재수강해야 해?", "grades", "course"),
    ("알고리즘 들으려면 뭐 먼저 들어야 해?", "grades", "course"),
    ("캡스톤 들어갔나 내 이수내역에", "grades", "course"),
    ("나 D 받은 과목 있어?", "required_courses", "retake"),
    ("전필중에 f뜬거 있으면 알려줘", "required_courses", "retake"),
    ("나 A+ 받은 과목 뭐야?", "grades", None),
    ("졸업논문 통과된걸로 나와요?", "graduation", "thesis"),
    ("나 사회봉사 했어?", "graduation", "volunteering"),
    # 2026-12-31 이후에 새로 더한 말투. 사정을 길게 적은 질문은 묻는 마디만 보고 가린다.
    ("제가 군대 갔다 와서 복학하고 정신이 없는데요, 1학년 때 들은 전공이 뭐였는지 좀 알려주실 수 있나요", "grades", "y1"),
    ("편입을 고민 중인데, 현재까지 취득한 학점이 총 몇 학점인지 확인 부탁드립니다.", "credits", None),
    ("작년에 지도교수님이랑 한 번 만나긴 했는데 그 뒤로는 안 갔거든요, 상담 기록에 몇 번으로 나오는지 봐주세요", "extracurricular", "advisor"),
    ("전공 학점 몇 학점 더 들어야 하나요? 계산이 자꾸 달라져서요", "credits", "major"),
    ("졸업논문 제출한 걸로 처리되어 있나요?", "graduation", "thesis"),
    ("졸논냈나안냈나", "graduation", "thesis"),
    ("교양 그만 들어도 돼?", "credits", "general"),
    ("나 지금까지 뭐 들었어?", "grades", "taken"),
    ("전공 평점만 따로 확인할 수 있을지 여쭤봅니다.", "grades", "major"),
    ("제가 지금까지 A 이상 받은 전공 과목이 무엇인지 알려주시면 감사하겠습니다.", "grades", None),
    ("전공필수 중에 인공지능 말고 뭐 남았어?", "required_courses", None),
    ("나 인공지능 쪽으로 가고 싶은데 뭐 들어야 해?", "required_courses", "advice"),
    ("나 전자시스템전공인데 전공 몇 학점 더 들어야 해?", "credits", "major"),
    ("알고리즘 다음 학기에 들을 수 있어?", "grades", "course"),
    ("지금 상태로 수료야 졸업이야", "graduation", None),
    ("3학년 1학기부터 학기별로 뭐 해야되는지 짜주세요", "required_courses", None),
    ("상담 몇 번 남았어?", "extracurricular", "counseling"),
    ("나 지도교수 상담 다 받았어?", "extracurricular", "advisor"),
    ("교수님이랑 상담 몇 번 더 해야 해?", "extracurricular", "advisor"),
    ("취업진로교육 몇 번 들었어?", "extracurricular", "career_education"),
    ("비교과랑 진로상담 얼마나 남았어?", "extracurricular", None),  # 마일리지도 물었으니 콕 집은 것이 아니다
    ("내 성적 알려줘", "grades", None),
    ("지난 학기 평점 몇이야?", "grades", "latest"),
    ("2025학년도 1학기 성적 보여줘", "grades", "2025-1"),
    ("1학년 2학기 성적 알려줘", "grades", "y1-2"),
    ("나 학사경고야?", "warning", None),
    ("학사경고 받았는데 어떻게 해야 해?", "warning", None),
    ("나 제적까지 몇 번 남았어?", "warning", None),
    ("How many credits do I have left?", "credits", None),
    ("How many major credits do I still need?", "credits", "major"),
    ("Can I graduate?", "graduation", None),
    ("What am I missing for graduation?", "graduation", None),
    ("Can you check if I can graduate?", "graduation", None),
    ("Which required courses do I still need to take?", "required_courses", None),
    ("Which courses did I fail?", "required_courses", "retake"),
    ("What should I take next semester?", "required_courses", "next_term"),
    ("What should I take next semester to graduate?", "required_courses", "next_term"),
    ("Can I graduate next semester?", "graduation", None),  # 「다음 학기」가 있어도 들을 과목이 아니라 졸업 이야기다
    ("What is my CGPA?", "grades", None),
    ("Am I short on extracurricular points?", "extracurricular", None),
    ("What is my GPA?", "grades", None),
    ("How many career counseling sessions do I have left?", "extracurricular", "counseling"),
    ("Have I finished my advisor counseling?", "extracurricular", "advisor"),
    ("Did I already take linear algebra?", "grades", "course"),
    ("did i already take operating systems? i honestly can't remember if i dropped it", "grades", "course"),
    ("what classes have I taken so far", "grades", "taken"),
    ("How much of my basic major is left?", "credits", "basic_major"),
    ("Show my grades for semester 1 of 2026", "grades", "2026-1"),
    ("Am I on academic warning?", "warning", None),
    ("我还差多少学分？", "credits", None),
    ("我專業學分還差多少？", "credits", "major"),  # 번체
    ("我能毕业吗？", "graduation", None),
    ("我还有哪些必修课没修？", "required_courses", None),
    ("下学期我该选什么课？", "required_courses", "next_term"),
    ("下学期我要修什么才能毕业？", "required_courses", "next_term"),
    ("我下学期能毕业吗？", "graduation", None),
    ("我的非学科里程还差多少？", "extracurricular", None),
    ("我的绩点是多少？", "grades", None),
    ("我的职业咨询还差几次？", "extracurricular", "counseling"),
    ("我的指导教授咨询完成了吗？", "extracurricular", "advisor"),
    ("我修过操作系统吗？", "grades", "course"),
    ("我修过计算机网络吗？", "grades", "course"),
    ("我學過數據庫嗎？", "grades", "course"),
    ("我修过哪些课", "grades", "taken"),
    ("我是人工智能专业的，还要修多少学分？", "credits", "major"),
    ("专业基础我是不是已经修满了", "credits", "basic_major"),
    ("मैंने ऑपरेटिंग सिस्टम लिया था क्या?", "grades", "course"),
    ("एडवांस्ड मेजर में कितना बाकी है", "credits", "advanced_major"),
    ("我受到学业警告了吗？", "warning", None),
)
# 규정을 묻거나 기록으로 답할 수 없는 말. 로그인했어도 지금처럼 규정에서 찾는다.
GENERAL = (
    "졸업 요건이 뭐야?", "졸업 요건 알려줘", "졸업하려면 평점 몇 이상이어야 해?", "졸업에 필요한 학점은 몇 학점이야?",
    "학사경고 기준이 뭐야?", "내가 학사경고를 받으면 어떻게 돼?", "학사경고 몇 번 받으면 제적이야?", "평점 1.7이면 학사경고야?",
    "비교과가 뭐야?", "비교과 신청 방법 알려줘", "전공필수랑 전공선택 차이가 뭐야?", "재수강하면 학점 어떻게 돼?",
    "B+도 재수강할 수 있어?", "내 성적 언제 나와?", "성적 이의신청 어떻게 해?", "한 학기에 몇 학점까지 들을 수 있어?",
    "내 친구가 학사경고 받았는데 어떻게 돼?", "나 장학금 받을 수 있어?", "나 휴학할 수 있어?", "복수전공하면 졸업학점 몇 학점이야?",
    # 과목 이름이나 새 낱말이 들었지만 기록으로 답할 수 없는 말
    "운영체제 수강 인원이 다 찼는데 들을 수 있어?", "예비군 때문에 운영체제 수업 빠졌는데 어떡해?", "제가 운영체제 수강신청을 못 했는데 어떻게 해야 하나요?",
    "알고리즘 재수강 몇 번 할 수 있어?", "인공지능 수업 이수 기준이 뭐야?", "저 운동장 트랙 써도 되나요?", "나 트랙 바꿀 수 있어?", "저 졸업논문 안 쓰고 졸업할 수 있나요?",
    "나 이 산업공학 과목 들었어?", "학교 컴 구입 지원 내가 받았어?", "졸업 요건 바뀌었나요?", "비교과 마일리지는 어떤 활동을 해야 쌓여?",
    "친구가 F를 받았는데요, 재수강해야 하나요?", "제가 2학년인데요, 만약 F를 받으면 어떻게 되나요?", "계절학기로 교양을 채워볼까 하는데 신청은 언제 하는지 알려주세요",
    "Can I use Artificial Intelligence to complete my homework?", "Can I get into the library database from home?", "Can I use the running track?", "Can I change my track?", "Can I write my thesis in English?",
    "我可以用英语写论文吗？", "重修一门课最高能拿到什么成绩?", "मेरी डेटाबेस की क्लास कहां है?",
    "22학번은 기본전공 몇학점 들어야 졸업이에요?", "기본전공이 뭐야?", "심화전공 신청 언제까지야?", "인공지능공학부로 전과할 수 있어?",
    "C+ 받은과목은 재수강 안된다던데 진짜에요?", "룸메가 F 받았는데 재수강해야 해?", "자바스크립트 배우고 싶어", "수료증 어디서 떼?", "졸업논문 어떻게 써?",
    "重修之后原来的F还会留在成绩单上么", "एक सेमेस्टर में मैक्सिमम कितने क्रेडिट ले सकते हैं",
    "지도교수 상담 어떻게 신청해?", "지도교수 상담이 뭐야?", "지도교수 상담 안 하면 졸업 못 해?", "상담센터 어디야?", "심리상담 몇 번까지 받을 수 있어?",
    "26학번은 상담 몇 번 해야 돼?", "친구가 상담 몇 번 받았어?", "휴학하려면 교수님 상담 받아야 해?", "나 상담 예약했는데 취소할 수 있어?",
    "How do I book advisor counseling?", "怎么预约导师面谈？",
    "조기졸업하려면 어떻게 해야 해?", "다음 학기 수강신청 언제야?", "제57조 알려줘", "안녕", "오늘 날씨 어때?",
    "What are the graduation requirements?", "What is academic warning?", "What happens if I get an academic warning?",
    "How many absences before I fail a class?", "How many classes can I miss before I fail?", "我缺课太多会挂科吗？", "How is GPA calculated?", "How do I appeal a grade?", "Can I graduate early?", "Hello",
    "毕业要求是什么？", "如果我受到学业警告会怎样？", "绩点怎么算？", "我可以申请奖学金吗？", "你好",
)
# (앞 질문들, 지금 질문, 주제, 콕 집어 물은 것). 주제가 None이면 규정 질문이다.
FOLLOW_UPS = (
    (["나 졸업학점 얼마나 남았어?"], "그럼 전공은?", "credits", "major"),
    (["나 졸업학점 얼마나 남았어?"], "비교과는?", "extracurricular", None),
    (["비교과 얼마나 부족해?"], "어떻게 채워?", "extracurricular", None),
    (["전공필수 뭐 남았어?"], "다음 학기에는?", "required_courses", "next_term"),
    (["내 성적 알려줘"], "지난 학기는?", "grades", "latest"),
    (["나 졸업할 수 있어?", "비교과는?"], "어떻게 채우지?", "extracurricular", None),
    (["How many credits do I have left?"], "What about my major?", "credits", "major"),
    (["我能毕业吗？"], "那怎么办？", "graduation", None),
    (["졸업 요건이 뭐야?"], "그럼 비교과는?", None, None),  # 규정을 묻던 사람이다
    (["나 졸업할 수 있어?"], "졸업 요건이 뭐야?", None, None),
    (["나 졸업할 수 있어?"], "휴학은 어떻게 해?", None, None),
    (["나 졸업학점 얼마나 남았어?"], "고마워", None, None),
    (["What are the graduation requirements?"], "What about credits?", None, None),
)
QUESTIONS = tuple(
    RecordQuestion(topic, focus) for topic, focuses in (
        ("graduation", (None, "thesis", "volunteering")), ("credits", (None, "major", "general", "basic_major", "advanced_major")), ("grades", ("taken", "y1", "major", "course")), ("required_courses", (None, "retake", "next_term")),
        ("extracurricular", (None, "counseling", "advisor", "career_education")), ("grades", (None, "latest", "2025-1", "y2-1", "2031-1", "y4-2")), ("warning", (None,)),
    ) for focus in focuses
)


def answer(question, student_id, lang="ko", *, markdown=True, find_article=None):
    """질문 하나의 답. 가려내기부터 답 쓰기까지 실제 순서 그대로 부른다."""
    read = question if isinstance(question, RecordQuestion) else read_question(question)
    message = "" if isinstance(question, RecordQuestion) else question
    return build_record_answer(read, message, student_id, None, lang=lang, markdown=markdown, find_article=find_article)


def text_of(question, student_id, lang="ko", **options):
    return answer(question, student_id, lang, **options)["answer"]


class CourseNicknameTest(unittest.TestCase):
    def test_short_name_for_algorithms(self):
        for message, codes in (("자구랑 알고1 중에 뭘 더 잘했지?", ("GA3006", "GA3019")), ("알고2 들어야 해?", ("GA3042",)), ("알고 C+ 맞았어", ("GA3019", "GA3042"))):
            self.assertEqual(find_courses(message)[0], codes, message)
        for message in ("내 학점 알고 싶어", "그거 알고 1년 지났어", "알고1학기에 뭐 들어?", "알고 a반이야?", "졸업요건 알고있어?"):
            self.assertEqual(find_courses(message)[0], (), message)


class QuestionTest(unittest.TestCase):
    """「내 기록」을 묻는 말과 규정을 묻는 말을 가려낸다."""

    def test_own_questions(self):
        for message, topic, focus in OWN:
            with self.subTest(message=message):
                self.assertEqual(read_question(message), RecordQuestion(topic, focus))

    def test_general_questions(self):
        for message in GENERAL:
            with self.subTest(message=message):
                self.assertIsNone(read_question(message))

    def test_follow_ups_continue_the_question_before(self):
        for previous, message, topic, focus in FOLLOW_UPS:
            with self.subTest(previous=previous, message=message):
                self.assertEqual(read_question(message, previous), None if topic is None else RecordQuestion(topic, focus))
        # 앞 질문이 없으면 무엇을 묻는지 모르는 말이다.
        for message in ("그럼 전공은?", "어떻게 채워?", "다음 학기에는?", "What about my major?", "那怎么办？"):
            with self.subTest(message=message):
                self.assertIsNone(read_question(message))

    def test_spacing_marks_and_width_do_not_matter(self):
        for message in ("나졸업학점얼마나남았어", "나 졸업학점 얼마나 남았어", "  나 졸업학점\n얼마나 남았어??  "):
            with self.subTest(message=message):
                self.assertEqual(read_question(message), RecordQuestion("credits"))
        self.assertEqual(read_question("ＨＯＷ　ＭＡＮＹ　ＣＲＥＤＩＴＳ　ＤＯ　Ｉ　ＨＡＶＥ　ＬＥＦＴ？"), RecordQuestion("credits"))

    def test_areas_can_be_asked_without_the_word_credits(self):
        for message, focus in (
            ("교양 얼마나 남았어?", "general"), ("나 전공 다 채웠어?", "major"), ("전공 아직 부족해?", "major"), ("전공 다 채운 건지 봐줘", "major"),
            ("전공이랑 교양 얼마나 남았어?", None), ("일반선택 얼마나 남았어?", None), ("Have I finished my major?", "major"),
            ("What's left in my general education?", "general"), ("专业还差多少？", "major"), ("通识修满了吗？", "general"),
        ):
            with self.subTest(message=message):
                self.assertEqual(read_question(message), RecordQuestion("credits", focus))
        self.assertEqual(read_question("필수 남은 거 있어?"), RecordQuestion("required_courses"))
        # 영역 이름이 있어도 다른 낱말이 섞이면 기록 이야기가 아니다.
        for message in (
            "내 전공 뭐야?", "내 전공 사무실 어디야?", "전공 책 남았어?", "교양 수업 자리 남았어?", "교양 종강 얼마나 남았어?", "전공 사물함 남은 거 있어?",
            "What is a major?", "How many seats are left in general education classes?", "我的专业是什么？", "专业实验室还有几个位置？",
        ):
            with self.subTest(message=message):
                self.assertIsNone(read_question(message))

    def test_limits_are_rules_but_one_more_warning_is_mine(self):
        for message in (
            "학사경고는 평점 몇 점부터야?", "평점 얼마 미만이 학사경고야?", "학사경고 받는 평점이 얼마야?", "학사경고 몇 번 받아야 제적이야?",
            "학사경고 두 번 받으면 제적이야?", "재수강은 몇 점부터 할 수 있어?", "How many warnings before dismissal?", "几次学业警告会被开除？",
        ):
            with self.subTest(message=message):
                self.assertIsNone(read_question(message))
        for message in ("학고 한번 더 맞으면 나 제적이야?", "나 학사경고 몇 번이야?", "경고 몇 번 받았지 나", "If I get one more warning, will I be dismissed?"):
            with self.subTest(message=message):
                self.assertEqual(read_question(message), RecordQuestion("warning"))
        self.assertIsNone(read_question("화재 경고 떴어"))

    def test_chat_style_does_not_matter(self):
        for message, topic in (
            ("나 졸업학점 얼마나 남앗어ㅠㅠ", "credits"), ("교양 다 채웟나??", "credits"), ("전공 얼마나 남았어 ㅋㅋ", "credits"),
            ("비교과 다 했어?", "extracurricular"), ("졸업 요건 충족률 알려줘", "graduation"), ("다음 학기 시간표 뭐 넣어야 할까", "required_courses"),
        ):
            with self.subTest(message=message):
                self.assertEqual(read_question(message).topic, topic)
        self.assertEqual(read_question("그럼 교양은? \U0001f64f", ["나 졸업학점 얼마나 남았어?"]), RecordQuestion("credits", "general"))
        # 학년만 말하면 학기별 성적을 모두 보여 준다.
        self.assertEqual(read_question("2학년 때는?", ["지난 학기 평점 몇이야?"]), RecordQuestion("grades"))
        self.assertIsNone(read_question("2학년 때는?", ["나 졸업학점 얼마나 남았어?"]))

    def test_repeated_words_do_not_slow_it_down(self):
        # 「나는」은 「나」와 「는」으로도 잘린다. 자르는 방법을 모두 해 보면 되풀이마다 시간이 두 배가 된다.
        for unit in ("나는", "남은거", "is it ", "怎么样"):
            started = time.perf_counter()
            read_question(unit * 22 + "글", ["나 졸업학점 얼마나 남았어?"])
            with self.subTest(unit=unit):
                self.assertLess(time.perf_counter() - started, 1)

    def test_long_stories_go_to_the_regulations(self):
        self.assertEqual(MAX_QUESTION_CHARS, 300)  # API 명세에 적은 글자 수
        question = "나 졸업학점 얼마나 남았어?"
        self.assertIsNotNone(read_question(question.rjust(MAX_QUESTION_CHARS)))
        self.assertIsNone(read_question(question.rjust(MAX_QUESTION_CHARS + 1)))


class AnswerTest(unittest.TestCase):
    """답의 글과 숫자."""

    def test_every_answer_is_complete_in_every_language(self):
        self.assertEqual({question.topic for question in QUESTIONS}, set(TOPICS))
        self.assertEqual(set(TOPICS), set(get_args(RecordTopic)))
        for student_id in STUDENT_IDS:
            for question in QUESTIONS:
                for lang in LANGS:
                    with self.subTest(student_id=student_id, question=question, lang=lang):
                        body = answer(question, student_id, lang)
                        self.assertEqual(set(body), SIX_FIELDS | {"record"})
                        self.assertEqual((body["answered"], body["personalized"], body["citations"]), (True, True, []))
                        record = ChatRecord.model_validate(body["record"])
                        self.assertEqual((record.student_id, record.topic), (student_id, question.topic))
                        paragraphs = body["answer"].split("\n\n")
                        # 첫 문단이 결론이고, 화면이 따로 쓸 수 있게 headline에도 담는다.
                        self.assertEqual(paragraphs[0], record.headline)
                        self.assertFalse(paragraphs[0].startswith("- "))
                        self.assertTrue(all(paragraph.strip() for paragraph in paragraphs))
                        self.assertNotRegex(body["answer"], r"[{}]|None|\*\*\*\*|  |: \n|undefined")
                        if lang != "ko":
                            self.assertIsNone(HANGUL.search(str(body)))
                        # 앱은 Markdown을 그리지 않는다. 같은 글을 기호만 바꿔 준다.
                        plain = text_of(question, student_id, lang, markdown=False)
                        self.assertNotIn("**", plain)
                        self.assertEqual(plain, re.sub(r"(?m)^- ", "· ", body["answer"]).replace("**", ""))

    def test_cards_and_buttons_come_from_the_record(self):
        for student_id in STUDENT_IDS:
            for lang in LANGS:
                record = build_student_record(student_id, lang).model_dump(mode="json")
                shortages, unchecked = ({item["key"]: item for item in record[name]} for name in ("shortages", "unchecked"))
                for question in QUESTIONS:
                    with self.subTest(student_id=student_id, question=question, lang=lang):
                        reply = answer(question, student_id, lang)["record"]
                        for item in reply["shortages"]:
                            self.assertEqual(item, shortages[item["key"]])
                        for item in reply["unchecked"]:
                            self.assertEqual(item, unchecked[item["key"]])
                        for name in ("shortages", "unchecked", "actions"):
                            keys = [item["key"] for item in reply[name]]
                            self.assertEqual(len(keys), len(set(keys)))
                        self.assertTrue(all(source["source_url"] for source in reply["basis"]))
                with self.subTest(student_id=student_id, lang=lang):
                    whole = answer(RecordQuestion("graduation"), student_id, lang)["record"]
                    self.assertEqual(
                        [whole[name] for name in ("headline", "shortages", "unchecked", "actions")],
                        [record[name] for name in ("headline", "shortages", "unchecked", "actions")],
                    )

    def test_the_two_questions_of_the_report(self):
        # 2026-12-27에 사용자가 화면을 보여 준 두 질문. 앞에서는 「규정 문서에서 확인할 수 없습니다」와 조문 이름만 나왔다.
        self.assertEqual(text_of("나 졸업학점 얼마나 남았어?", "demo-d02"), (
            "졸업에 필요한 130학점을 모두 채웠습니다.\n\n"
            "- **전공**: 모두 채웠습니다(75/75학점).\n"
            "- **교양·MSC**: 모두 채웠습니다(36/36학점).\n\n"
            "학점 말고도 남은 요건: 취업진로 1회, 비교과 마일리지 20점."
        ))
        body = answer("내가 졸업을 하려면 뭘 해야할까? 나 졸업할 수 있을까?", "demo-d02")
        self.assertEqual(body["answer"], (
            "졸업까지 2가지가 부족합니다: 취업진로 1회, 비교과 마일리지 20점.\n\n"
            "- **취업진로 11/12회**: 4학년 진로상담 기록이 없습니다. 신청 방법은 학과에 확인하세요.\n"
            "- **비교과 마일리지 480/500점**: BISKIT에서 비교과 프로그램을 이수하거나 자기주도활동을 인정받아 채웁니다. "
            "비교과 기준을 채우지 못하면 졸업이 아니라 수료로 처리됩니다. "
            "2024학년도까지 입학한 학생의 기준은 2025년 3월 1일에 남아 있던 4학기에 학기마다 125점입니다.\n\n"
            "이미 채운 요건: 총학점, 전공, 교양·MSC, 평점평균, 졸업논문.\n\n"
            "이 기록만으로 판정하지 않은 요건: 전공필수 과목, 사회봉사1. 학과에 확인하세요."
        ))
        self.assertEqual([(action["key"], action["url"]) for action in body["record"]["actions"]], [("biskit", "https://biskit.kumoh.ac.kr/")])

    def test_credits_say_how_much_and_where(self):
        self.assertEqual(text_of("나 졸업학점 얼마나 남았어?", "demo-d05"), (
            "졸업까지 60학점이 남았습니다(70/130학점).\n\n"
            "이 가운데 전공 32학점, 교양 7학점은 영역이 정해져 있고, 나머지 21학점은 일반선택 등 어떤 과목으로 채워도 됩니다. "
            "정규학기에 최대 18학점씩 들으면 적어도 4학기가 더 필요합니다.\n\n"
            "- **전공**: 32학점 남았습니다(38/70학점). 총 전공 70학점을 채우거나 심화전공 하나를 채우면 됩니다. "
            "어느 쪽이든 기본전공 40학점이 함께 필요합니다.\n"
            "- **교양**: 7학점 남았습니다(32/39학점). 교양선택은 7학점을 더 고르면 됩니다.\n\n"
            "학점 말고도 남은 요건: 전공필수 3과목, 비교과 마일리지 480점."
        ))
        self.assertEqual(text_of("전공 학점 얼마나 남았어?", "demo-d07"), (
            "전공 학점은 28학점 남았습니다(42/70학점).\n\n"
            "총 전공 70학점을 채우거나 심화전공 하나를 채우면 됩니다. 어느 쪽이든 기본전공 40학점이 함께 필요합니다.\n\n"
            "- **기본전공**: 24/40학점, 16학점 부족\n"
            "- **총 전공**: 42/70학점, 28학점 부족\n"
            "- **시스템소프트웨어 심화전공**: 12/24학점, 12학점 부족\n"
            "- **응용소프트웨어 심화전공**: 12/27학점, 15학점 부족\n\n"
            "졸업까지 63학점이 남았습니다(67/130학점)."
        ))
        self.assertTrue(text_of("How many credits do I have left?", "demo-d08", "en").startswith("You have 72 credits left to graduate (58/130 credits)."))
        self.assertTrue(text_of("我还差多少学分？", "demo-d08", "zh").startswith("距离毕业还差72学分（58/130学分）。"))

    def test_required_courses_name_the_courses(self):
        self.assertEqual(text_of("전공필수 뭐 남았어?", "demo-d07"), (
            "전공필수는 6과목이 남았습니다(4/10과목).\n\n"
            "- **편성 학기가 지난 과목**: 컴퓨터공학입문(GA3044, 1학년 2학기), 인공지능(GA3012, 2학년 2학기), 컴퓨터구조(GA3015, 2학년 2학기)\n"
            "- **앞으로 들을 과목**: 운영체제(GA3020, 3학년 1학기), 오픈소스프로젝트(GA3028, 3학년 2학기), 창의설계프로젝트1(종합설계)(GA3033, 4학년 1학기)\n"
            "- **필수 교양**: 디지털문해력(LA0366, 1학년 1학기), 선형대수학(LA0513, 1학년 2학기)\n\n"
            "다음 학기(2027학년도 1학기)에는 운영체제(GA3020), 디지털문해력(LA0366)부터 신청하세요. "
            "듣지 않았거나 F를 받은 필수 과목은 수강신청에서 먼저 신청해야 합니다."
        ))
        # 2023학년도 입학자는 목록을 확인하지 못했다. 다 들었다고도, 남았다고도 하지 않는다.
        body = answer("전공필수 뭐 남았어?", "demo-d02")
        self.assertTrue(body["answer"].startswith("전공필수 과목: 2023학년도 입학자의 전공필수 전체 목록을 확인하지 못해 판정하지 않았습니다."))
        self.assertEqual([action["key"] for action in body["record"]["actions"]], ["department_notices"])
        self.assertEqual([item["key"] for item in body["record"]["unchecked"]], ["required_courses"])

        retake = text_of("재수강해야 하는 과목 있어?", "demo-d06")
        self.assertTrue(retake.startswith("다시 들어야 하는 필수 과목은 자료구조(GA3006)입니다.\n\n다음 학기(2027학년도 1학기)에는 자료구조(GA3006)부터 신청하세요."))
        self.assertIn("- **D+**: 이산수학, 컴퓨터구조\n- **C0**: 대학수학1, 선형대수학, C++프로그래밍, 인공지능\n", retake)
        # 재수강할 수 있는 성적은 C+까지다(학사운영 규정 제142조 ⑤). B0 이상과 취소된 성적은 목록에 없다.
        for student_id in STUDENT_IDS:
            rows = dict(re.findall(r"^- \*\*([A-F][+0]?)\*\*: (.+)$", text_of("재수강해야 하는 과목 있어?", student_id), re.MULTILINE))
            low = {}
            for term in build_student_record(student_id).terms:
                for course in term.courses:
                    if course.code and not course.replaced and course.grade in ("D0", "D+", "C0", "C+"):
                        low.setdefault(course.grade, []).append(course.name)
            with self.subTest(student_id=student_id):
                self.assertEqual({grade: names.split(", ") for grade, names in rows.items()}, low)
        cleared = text_of("내가 F 받은 과목 뭐야?", "demo-d03")
        self.assertTrue(cleared.startswith("F로 남은 과목은 없습니다.\n\n다시 들어야 하는 필수 과목은 없습니다."))
        self.assertRegex(cleared, r"F를 받았던 과목은 모두 다시 이수했습니다: 확률및통계\(\w+\), 자료구조\(\w+\), 컴퓨터구조\(\w+\), 운영체제\(\w+\)\.")

    def test_grades_by_term_and_by_course(self):
        self.assertEqual(text_of("내 성적 알려줘", "demo-d08"), (
            "전체 평점평균은 1.87입니다(4.50 만점). 졸업 기준 2.00보다 0.13 낮습니다.\n\n"
            "- **2025학년도 1학기**: 2.24 (17학점)\n"
            "- **2025학년도 2학기**: 1.88 (17학점)\n"
            "- **2026학년도 1학기**: 1.50 (18학점) · 학사경고\n"
            "- **2026학년도 2학기**: 1.50 (15학점) · 학사경고\n\n"
            "F를 받은 자료구조(GA3006), 인공지능(GA3012)에서 C+를 받으면 전체 평점평균이 2.10까지 오릅니다(다른 성적이 그대로일 때).\n\n"
            "지금 학사경고 상태입니다. 통산 2회, 연속 2회입니다."
        ))
        latest = text_of("지난 학기 성적 알려줘", "demo-d08")
        self.assertTrue(latest.startswith("2026학년도 2학기 평점평균은 1.50입니다. 기준 1.75보다 낮아 학사경고를 받은 학기입니다.\n\n- **선형대수학**: C0 (3학점) · 재수강\n"))
        self.assertIn("- **선형대수학**: F (3학점) · 재수강으로 취소됨", text_of("1학년 2학기 성적 알려줘", "demo-d08"))
        # 아직 다니지 않은 학기를 물으면 없다고 하고, 있는 학기를 보여 준다.
        absent = text_of("4학년 2학기 성적 알려줘", "demo-d05")
        self.assertTrue(absent.startswith("4학년 2학기에 들은 과목이 이 기록에 없습니다."))
        self.assertIn("- **2026학년도 2학기**: 3.67 (18학점)", absent)

        self.assertTrue(text_of("내 자료구조 성적 뭐야?", "demo-d06").startswith("자료구조(GA3006) 성적은 F입니다(2026학년도 1학기). 재수강하면 종전 성적을 취소할 수 있습니다."))
        retaken = text_of("내 확률및통계 성적 알려줘", "demo-d06")
        self.assertTrue(retaken.startswith("확률및통계(LA0515) 성적은 C+입니다(2026학년도 1학기).\n\n- **확률및통계, 2025학년도 2학기**: F (3학점) · 재수강으로 취소됨"))
        # 「basic programming」의 끝에 「C Programming」이 들어 있지만 다른 과목이다.
        named = text_of("What is my grade in basic programming?", "demo-d02", "en")
        self.assertTrue(named.startswith("Your grade for Basic Programming (CD0059) is B0 (Academic year 2023, semester 1)."))
        self.assertNotIn("CD0060", named)
        self.assertEqual(named.count("Your grade for"), 1)

    def test_warning_says_what_the_rules_say(self):
        body = answer("학사경고 받았는데 어떻게 해야 해?", "demo-d08", markdown=False)
        self.assertEqual(body["answer"], (
            "지금 학사경고 상태입니다. 통산 2회, 연속 2회입니다.\n\n"
            "받은 학기: 2026학년도 1학기 1.50, 2026학년도 2학기 1.50. 한 학기 평점평균이 1.75 미만이면 받습니다.\n\n"
            "· 성적 확정일부터 수강신청 전날까지 학생상담센터(학생회관 202호)나 AX교수학습센터에서 한 번 이상 상담받아야 합니다.\n"
            "· 학사경고가 연속 2회라서 다음 학기(2027학년도 1학기) 수강신청이 최대 15학점으로 제한될 수 있습니다.\n"
            "· 학사경고를 2회 더 받으면 통산 4회가 되어 제적됩니다. 한 학기 평점평균이 1.75 이상이면 학사경고가 늘지 않습니다.\n"
            "· 재수강으로 성적을 올려도 이미 받은 학사경고는 취소되지 않습니다."
        ))
        self.assertEqual([action["key"] for action in body["record"]["actions"]], ["counseling_center"])
        past = answer("나 학사경고야?", "demo-d03")
        self.assertTrue(past["answer"].startswith("지금은 학사경고 상태가 아닙니다. 앞서 통산 1회 받았습니다."))
        self.assertEqual(past["record"]["actions"], [])
        self.assertEqual(text_of("나 학사경고야?", "demo-d05"), (
            "학사경고를 받은 학기가 없습니다.\n\n"
            "학기별 평점평균이 모두 기준 1.75 이상입니다. 가장 낮은 학기는 2026학년도 2학기, 3.67입니다."
        ))

    def test_extracurricular_points_to_the_programme_site(self):
        for student_id in STUDENT_IDS:
            with self.subTest(student_id=student_id):
                self.assertEqual([action["key"] for action in answer("비교과 뭐 들어야 해?", student_id)["record"]["actions"]], ["biskit"])
        self.assertTrue(text_of("비교과 얼마나 부족해?", "demo-d04").startswith("비교과 마일리지가 120점 부족합니다(380/500점).\n\nBISKIT에서"))
        done = answer("비교과 얼마나 부족해?", "demo-d03")
        self.assertTrue(done["answer"].startswith("비교과 마일리지 500점을 모두 채웠습니다."))
        self.assertEqual(done["record"]["shortages"], [])

    def test_counseling_is_counted_apart_from_mileage(self):
        # 전에는 「나 진로상담 몇 번 했어?」에 취업진로 11/12회라는 합친 수와 비교과 마일리지만 말했다(2027-01-01).
        rule = "지도교수 상담 2회는 2026학년도 신입생부터 졸업 요건입니다. {year}학년도에 입학한 학생에게는 적용되지 않습니다. 지도교수 상담을 몇 번 받았는지는 이 기록에 없습니다."
        short = "진로상담은 1회 부족합니다(3/4회).\n\n취업진로교육은 8회를 모두 채웠습니다.\n\n4학년 진로상담 기록이 없습니다. 신청 방법은 학과에 확인하세요."
        self.assertEqual(text_of("나 진로상담 몇 번 했어?", "demo-d02"), f"{short}\n\n{rule.format(year=2023)}")
        self.assertEqual(text_of("나 지도교수 상담 다 받았어?", "demo-d02"), f"{rule.format(year=2023)}\n\n{short}")
        self.assertTrue(text_of("취업진로교육 몇 번 들었어?", "demo-d02").startswith("취업진로교육은 8회를 모두 채웠습니다."))
        # 2025학년도 입학자는 횟수가 기록에 없다. 했다거나 안 했다고 지어내지 않는다.
        self.assertEqual(
            text_of("나 상담 다 했어?", "demo-d05"),
            f"진로상담과 취업진로교육을 몇 번 했는지는 이 기록에 없습니다. 학과에 확인하세요.\n\n{rule.format(year=2025)}",
        )

    def test_a_named_course_says_taken_grade_and_what_comes_first(self):
        # 전에는 「나 운영체제 들었어?」를 알아듣지 못해 규정 검색으로 갔다(2027-01-01). 시연 학생 D05는 아직 듣지 않았고 D03은 재수강했다.
        self.assertEqual(text_of("나 운영체제 들었어?", "demo-d05"), (
            "운영체제(GA3020): 들은 기록이 없습니다. 전공필수 과목이라 졸업하려면 들어야 합니다(3학년 1학기 편성). "
            "다음 학기(2027학년도 1학기)에 들을 수 있습니다."
        ))
        self.assertEqual(text_of("자료구조 재수강해야 해?", "demo-d06"), (
            "자료구조(GA3006) 성적은 F입니다(2026학년도 1학기). F라서 이수한 것으로 세지 않습니다. 졸업하려면 다시 들어야 합니다."
        ))
        self.assertEqual(text_of("자료구조 재수강해야 해?", "demo-d05"), (
            "자료구조(GA3006) 성적은 B+입니다(2026학년도 1학기). 이미 이수한 과목이고, C+보다 높아서 재수강할 수 없습니다."
        ))
        retaken = text_of("나 자료구조 들었어?", "demo-d03")
        self.assertIn("재수강한 성적이고, 처음 성적은 F였습니다(2024학년도 1학기).", retaken)
        self.assertIn("꼭 다시 들을 필요는 없습니다", retaken)
        # 선수과목은 편성표가 정한 것만 말하고, 이 학생이 마쳤는지까지 말한다.
        self.assertIn("먼저 들어야 하는 과목은 자료구조(GA3006)이고, 이미 이수했습니다.", text_of("알고리즘 들으려면 뭐 먼저 들어야 해?", "demo-d05"))
        self.assertIn("먼저 들어야 하는 과목은 자료구조(GA3006)이고, 아직 이수하지 않았습니다.", text_of("알고리즘 들으려면 뭐 먼저 들어야 해?", "demo-d06"))
        self.assertIn("선수과목표에 먼저 들어야 한다고 적힌 과목은 없습니다.", text_of("운영체제 들으려면 뭐 먼저 들어야 해?", "demo-d05"))
        # 2023학년도 입학자는 전공필수 전체 목록을 확인하지 못했다. 졸업하려면 들어야 한다고 말하지 않는다.
        former = text_of("나 오픈소스프로젝트 들었어?", "demo-d03")
        self.assertIn("2026학년도 편성표에는 전공필수, 3학년 2학기 과목으로 나옵니다.", former)
        self.assertNotIn("졸업하려면", former)

    def test_course_names_are_not_found_inside_other_words(self):
        for message, codes in (
            ("나 운체랑 컴구 들었나?", ("GA3020", "GA3015")), ("인공지능수학 들었어?", ("GA3043",)), ("컴퓨터 구조 들었어?", ("GA3015",)),
            ("C프로그래밍이랑 C++프로그래밍 들었어?", ("GA3002", "GA3010")), ("캡스톤 했나", ("GA3033", "GA3039")), ("인공지능공학부", ()),
            ("인공지능 트랙으로 가고 싶어", ()), ("자바스크립트", ()), ("듣자구", ()), ("이산가족", ()), ("Operating Systems", ("GA3020",)), ("JavaScript", ()),
        ):
            with self.subTest(message=message):
                self.assertEqual(find_courses(message)[0], codes)

    def test_every_listed_course_can_be_asked_by_name(self):
        # 과목 이름에 든 글자(인공지능의 「공지」, 글쓰기와발표의 「발표」, 计算机网络의 「计算」)가 묻는 말을 막으면 안 된다.
        for code, (name, english, chinese) in COURSE_NAMES.items():
            for message in (f"나 {name} 들었어?", f"내 {name} 성적 뭐야?", f"Did I take {english}?", f"我修过{chinese}吗？"):
                with self.subTest(message=message):
                    question = read_question(message)
                    self.assertIsNotNone(question)
                    self.assertEqual(question.topic, "grades")
                    self.assertIn(code, find_courses(message)[0])

    def test_asked_facts_of_a_taken_course_are_answered(self):
        # 전에는 성적만 말하고 물은 것(필수인지, 몇 학년 과목인지, 먼저 들을 과목)에 답하지 않았다.
        self.assertIn("2026학년도 편성표에는 전공필수, 2학년 1학기 과목으로 나옵니다.", text_of("자료구조 전공필수야?", "demo-d05"))
        self.assertIn("먼저 들어야 하는 과목은 자료구조(GA3006)이고, 이미 이수했습니다.", text_of("알고리즘1 선수과목 뭐야?", "demo-d02"))
        both = text_of("내 자료구조랑 운영체제 성적 알려줘", "demo-d05")
        self.assertIn("자료구조(GA3006) 성적은 B+입니다", both)
        self.assertIn("운영체제(GA3020): 들은 기록이 없습니다.", both)
        # 이름이 다른 과목의 성적을 말하지 않는다(인공지능수학 ≠ 인공지능).
        self.assertTrue(text_of("내 인공지능수학 성적 뭐야?", "demo-d08").startswith("인공지능수학(GA3043): 들은 기록이 없습니다."))

    def test_course_answers_are_complete_in_every_language(self):
        # 들은 과목, 안 들은 과목, F를 받은 과목, 재수강한 과목을 네 언어로 묻는다. 번역이 빠지면 한국어가 그대로 나온다.
        for student in ("demo-d02", "demo-d03", "demo-d04", "demo-d05", "demo-d06", "demo-d07", "demo-d08"):
            for code, (name, *_) in COURSE_NAMES.items():
                for lang in ("en", "zh", "hi"):
                    answer = build_record_answer(RecordQuestion("grades", "course"), f"{name} 필수 먼저 다음 학기", student, None, lang=lang)["answer"]
                    with self.subTest(student=student, code=code, lang=lang):
                        self.assertNotRegex(answer, r"[가-힣{}]")

    def test_next_term_question_about_one_course_says_why_not(self):
        answer = text_of("알고리즘 다음 학기에 들을 수 있어?", "demo-d06")
        first, second = answer.split("\n\n")[:2]
        self.assertTrue(first.startswith("알고리즘1(GA3019): 다음 학기(2027학년도 1학기)에는 권하지 않습니다. 먼저 들어야 하는 과목은 자료구조(GA3006)이고, 아직 이수하지 않았습니다."), first)
        self.assertTrue(second.startswith("알고리즘2(GA3042): 다음 학기(2027학년도 1학기)에는 권하지 않습니다. 편성표에서 2학기에 여는 과목입니다."), second)
        self.assertTrue(text_of("운영체제 다음 학기에 들을 수 있어?", "demo-d05").startswith("운영체제(GA3020): 다음 학기(2027학년도 1학기)에 들을 수 있습니다."))

    def test_a_sentence_said_first_is_not_repeated_below(self):
        for topic, message, student, said in (
            ("extracurricular", "비교과 한 학기에 몇 점씩 모아야 제때 졸업해요 저", "demo-d05", "남은 4학기 동안 학기마다 120점씩 모으면 됩니다."),
            ("graduation", "내 상황 세 줄로 요약해줘", "demo-d08", "지금 학사경고 상태입니다."),
        ):
            told = build_record_answer(RecordQuestion(topic), message, student, None)["answer"]
            self.assertEqual(told.count(said), 1, told)
            self.assertNotIn("\n\n\n", told)
        # 뺀 문장의 앞뒤는 그대로 남는다.
        self.assertIn("채웁니다. 비교과 기준을 채우지 못하면", text_of("비교과 한 학기에 몇 점씩 모아야 제때 졸업해요 저", "demo-d05"))

    def test_taken_courses_by_term(self):
        whole = text_of("나 지금까지 뭐 들었어?", "demo-d05")
        self.assertTrue(whole.startswith("이수한 과목은 24과목, 70학점입니다."), whole)
        for student in ("demo-d02", "demo-d03", "demo-d04", "demo-d05", "demo-d06", "demo-d07", "demo-d08"):
            progress = read_progress(student)
            self.assertIn(f"{len(progress.passed)}과목, {sum(item.credits for item in progress.passed)}학점", text_of("나 지금까지 뭐 들었어?", student))
        first = text_of("1학년 때 들은 전공이 뭐였는지 알려줘", "demo-d06")
        self.assertTrue(first.startswith("이수한 1학년 전공 과목은 3과목, 8학점입니다."), first)
        self.assertEqual(text_of("4학년 때 들은 과목 알려줘", "demo-d05"), "4학년에 들은 과목이 이 기록에 없습니다.")
        self.assertTrue(text_of("전공 평점은 몇이야 나", "demo-d05").startswith("전공 과목만 세면 평점평균은 3.79입니다(38학점)."))

    def test_a_failed_course_is_listed_only_in_the_asked_area(self):
        self.assertNotIn("자료구조", build_record_answer(RecordQuestion("grades", "taken"), "수학·과학 기초 과목 중에서 이수한 것만 추려 줘", "demo-d06", None)["answer"])
        self.assertIn("F를 받아 이수한 것으로 세지 않은 과목: 자료구조.", text_of("지금까지 들은 전공 과목 알려줘", "demo-d06"))

    def test_warned_student_is_told_about_the_required_counseling(self):
        self.assertIn("수강신청 전날까지 학생상담센터", text_of("나 상담 받아야 해?", "demo-d08").split("\n\n")[0])
        self.assertNotIn("수강신청 전날까지", text_of("나 상담 받아야 해?", "demo-d05"))

    def test_basic_and_advanced_major_come_from_the_diagnosis(self):
        basic = text_of("나 기본전공 얼마나 남았어?", "demo-d05")
        self.assertTrue(basic.startswith("기본전공은 14학점 부족합니다(26/40학점). 꼭 들어야 하는 10과목 가운데 3과목이 남았습니다."), basic)
        self.assertIn("- **꼭 들어야 하는데 남은 과목**: 오픈소스프로젝트, 창의설계프로젝트1(종합설계), 운영체제", basic)
        advanced = text_of("심화전공 어디까지 했어 나", "demo-d05")
        self.assertTrue(advanced.startswith("아직 다 채운 심화전공은 없습니다. 가장 가까운 것은 시스템소프트웨어 심화전공입니다(9/24학점)."), advanced)
        for history in COURSE_HISTORIES:
            paths = {path.id: path for path in diagnose(history).courses.paths}
            said = text_of("심화전공 어디까지 했어 나", history.student_id)
            for name in ("system_software", "application_software"):
                self.assertIn(f"{paths[name].credits_earned}/{paths[name].credits_required}학점, 선택필수 {paths[name].choice_done}/{paths[name].choice_required}과목.", said)
        # 2023학년도 입학자에게는 이 나눔이 없다. 없는 기준으로 모자라다고 하지 않는다.
        self.assertTrue(text_of("나 기본전공 얼마나 남았어?", "demo-d02").startswith("기본전공과 심화전공으로 나누어 보는 기준은 2025학년도 이후 입학자의 것입니다."))

    def test_asked_grade_comes_first(self):
        self.assertTrue(text_of("나 D 받은 과목 있어?", "demo-d06").startswith("D 성적을 받은 과목: 이산수학(D+), 컴퓨터구조(D+)."))
        self.assertTrue(text_of("나 D 받은 과목 있어?", "demo-d05").startswith("D 성적을 받은 과목은 없습니다."))
        self.assertTrue(text_of("나 A+ 받은 과목 뭐야?", "demo-d05").startswith("A+ 성적을 받은 과목: 컴퓨터공학입문."))
        for message, grades in (("에프 받은 거", ("F",)), ("씨제로 받은 과목", ("C0",)), ("디플 받은 거", ("D+",)), ("C+ 이하 과목", ()), ("abcd 받은 거", ()), ("내 성적", ())):
            with self.subTest(message=message):
                self.assertEqual(asked_grades(message), grades)

    def test_one_requirement_is_answered_first(self):
        self.assertEqual(text_of("졸업논문 통과된걸로 나와요?", "demo-d02"), "졸업논문 요건은 채웠습니다.\n\n그 밖에 모자란 요건: 취업진로 1회, 비교과 마일리지 20점.")
        self.assertTrue(text_of("졸업논문 통과된걸로 나와요?", "demo-d03").startswith("졸업논문 요건이 아직 남았습니다."))
        self.assertTrue(text_of("나 사회봉사 했어?", "demo-d05").startswith("사회봉사1: 이 기록에 결과가 없습니다."))

    def test_nothing_short_says_so(self):
        record = replace(graduation_rules.DEMO_RECORD, mileage=500, counseling_years=(1, 2, 3, 4))
        with patch.object(graduation_rules, "DEMO_RECORD", record):
            body = answer("나 졸업할 수 있어?", "demo-d02")
            credits = text_of("나 졸업학점 얼마나 남았어?", "demo-d02")
        self.assertEqual(body["answer"], (
            "확인한 졸업 요건을 모두 채웠습니다.\n\n"
            "이미 채운 요건: 총학점, 전공, 교양·MSC, 취업진로, 비교과 마일리지, 평점평균, 졸업논문.\n\n"
            "이 기록만으로 판정하지 않은 요건: 전공필수 과목, 사회봉사1. 학과에 확인하세요."
        ))
        self.assertEqual((body["record"]["shortages"], body["record"]["actions"]), ([], []))
        self.assertNotIn("남은 요건", credits)

    def test_only_matching_articles_are_cited(self):
        """조문은 답에 쓴 것만 인용한다. 색인에 없는 조문은 빼고 답한다."""
        def cited(question, student_id, missing=()):
            asked = []

            def find_article(document, article, title, paragraph=""):
                asked.append(f"{document} {article}{paragraph}")
                return None if article in missing else {"article_path": f"{article}({title}){paragraph}"}

            citations = answer(question, student_id, find_article=find_article)["citations"]
            self.assertEqual(len(citations), len([name for name in asked if name.split()[-1].rstrip("⑤") not in missing]))
            return asked

        self.assertEqual(cited("나 졸업할 수 있어?", "demo-d02"), ["학칙 제64조", "학사운영 규정 제195조"])
        self.assertEqual(cited("나 졸업할 수 있어?", "demo-d08"), ["학칙 제64조", "학사운영 규정 제195조", "학칙 제57조"])
        self.assertEqual(cited("나 졸업학점 얼마나 남았어?", "demo-d02"), ["학칙 제64조"])
        self.assertEqual(cited("비교과 얼마나 부족해?", "demo-d02"), ["학사운영 규정 제195조"])
        self.assertEqual(cited("재수강해야 하는 과목 있어?", "demo-d06"), ["학사운영 규정 제142조", "학사운영 규정 제177조", "학사운영 규정 제165조⑤"])
        self.assertEqual(cited("내 성적 알려줘", "demo-d05"), ["학칙 제56조", "학칙 제64조"])
        self.assertEqual(cited("나 학사경고야?", "demo-d05"), ["학칙 제57조"])
        self.assertEqual(cited("나 학사경고야?", "demo-d08", missing=("제41조",)), ["학칙 제57조", "학사운영 규정 제178조의2", "학사운영 규정 제178조", "학칙 제41조"])


@dataclass(frozen=True)
class Chunk:
    article_path: str
    start: int
    end: int
    document: str
    text: str
    headings: tuple[str, ...] = ()
    student_words: tuple[str, ...] = ()


@dataclass(frozen=True)
class Hit:
    chunk: Chunk


# 가상 규정 두 권. 번호가 같은 조(제3조)가 두 권에 다 있고, 「가상 별빛 규정」의 제5조는 항마다 나뉘어 있다.
STAR = "제3조(별빛 등급) 별빛은 다섯 등급이다.제5조(관측) 관측은 밤에 한다.① 맑은 날에 한다.② 흐린 날에는 쉰다.제5조의2(보관) 렌즈는 상자에 둔다."
CLOUD = "제3조(구름 이름) 구름에는 이름을 붙인다."


def chunks(document, source):
    starts = [match.start() for match in re.finditer(r"제\d+조(?:의\d+)?\(|[①②] ", source)] + [len(source)]
    found, article = [], ""
    for start, end in zip(starts, starts[1:]):
        head = re.match(r"제\d+조(?:의\d+)?\(.*?\)", source[start:end])
        article = head.group() if head else article
        found.append(Chunk(article if head else f"{article} {source[start]}", start, end, document, source[start:end]))
    return found


def fictional_retrieval(calls=None):
    """검색기 자리에 끼우는 가짜. 어떤 말로 찾았는지 calls에 적고 모든 조각을 돌려준다(순위가 엉뚱해도 되는지 보려고 뒤집는다)."""
    documents = {"가상 별빛 규정": STAR, "가상 구름 규정": CLOUD}
    hits = [Hit(chunk) for name, source in documents.items() for chunk in chunks(name, source)][::-1]

    def search(query):
        if calls is not None:
            calls.append(query)
        return hits

    return ChatRetrieval(
        search=search, source="", document_title="", effective_date=date(2099, 1, 1), source_url=None,
        document_for_chunk=lambda chunk: {
            "source": documents[chunk.document], "document_title": chunk.document, "effective_date": date(2099, 1, 1),
            "source_url": "https://example.invalid/fictional",
        },
    )


class FindArticleTest(unittest.TestCase):
    """번호를 아는 조문을 색인에서 꺼낸다."""

    def test_document_number_and_paragraph_must_match(self):
        calls = []
        retrieval = fictional_retrieval(calls)
        star = retrieval.find_article("별빛 규정", "제3조", "별빛 등급")
        self.assertEqual(star, {
            "article_path": "제3조(별빛 등급)", "section": None, "document": "가상 별빛 규정", "effective_date": date(2099, 1, 1),
            "snippet": "제3조(별빛 등급) 별빛은 다섯 등급이다.", "source_url": "https://example.invalid/fictional",
        })
        self.assertEqual(retrieval.find_article("구름 규정", "제3조", "구름 이름")["snippet"], CLOUD)
        self.assertEqual(calls, ["제3조 별빛 등급", "제3조 구름 이름"])
        # 제5조와 제5조의2를 섞지 않는다. 항을 말하지 않으면 조의 첫 조각이다.
        self.assertEqual(retrieval.find_article("별빛 규정", "제5조", "관측")["snippet"], "제5조(관측) 관측은 밤에 한다.")
        self.assertEqual(retrieval.find_article("별빛 규정", "제5조", "관측", "②")["snippet"], "② 흐린 날에는 쉰다.")
        self.assertEqual(retrieval.find_article("별빛 규정", "제5조의2", "보관")["article_path"], "제5조의2(보관)")
        # 바라는 항이 색인에 없으면 조의 첫 조각을 쓴다.
        self.assertEqual(retrieval.find_article("별빛 규정", "제5조", "관측", "⑨")["article_path"], "제5조(관측)")

    def test_missing_articles_are_left_out(self):
        retrieval = fictional_retrieval()
        for document, article in (("구름 규정", "제5조"), ("별빛 규정", "제50조"), ("별빛 규정", "제3조의2"), ("바람 규정", "제3조")):
            with self.subTest(document=document, article=article):
                self.assertIsNone(retrieval.find_article(document, article, "관측"))


class AskedPartsTest(unittest.TestCase):
    """글에서 학년·학기, 나눌 학기 수, 콕 집어 물은 것을 읽는지."""

    def test_years_and_terms_are_read_in_four_languages(self):
        for message, expected in (
            ("2학년 2학기 평점이 1학기보다 떨어졌어?", [(2, 2), (2, 1)]), ("1학년이랑 2학년 중에 언제가 나아?", [(1, None), (2, None)]),
            ("첫 학기에 몇 학점 들었지", [(1, 1)]), ("내 평점 알려줘", []), ("2024학년도 1학기 성적", []),
            ("How was my second year, first semester?", [(2, 1)]), ("我大一第一学期都上了哪些课？", [(1, 1)]), ("पहले साल में मैंने कितने क्रेडिट लिए?", [(1, None)]),
        ):
            with self.subTest(message=message):
                self.assertEqual(periods(message), expected)

    def test_years_written_with_a_number(self):
        for message, expected in (
            ("How many credits did I take in year 1?", [(1, None)]), ("What was my 2nd year GPA?", [(2, None)]), ("my GPA in year 2 semester 1", [(2, 1)]), ("我一年级修了多少学分？", [(1, None)]), ("2年级第1学期的成绩", [(2, 1)]),
            # 지금 몇 학년인지 알린 말은 물은 때가 아니다.
            ("I'm in year 2. How many credits have I completed?", []), ("I am a 2nd year student", []), ("我是二年级学生", []), ("How many credits do I have in 2026?", []),
        ):
            with self.subTest(message=message):
                self.assertEqual(periods(message), expected)

    def test_rules_asked_with_ones_own_story_are_left_to_the_regulations(self):
        for message in (
            "나 휴학 중인데 졸업논문 낼 수 있어?", "나 수료생인데 졸업논문 낼 수 있어?", "나 사회봉사 몇 시간 해야 돼?", "나 편입생인데 사회봉사 해야 돼?", "나 인공지능 온라인으로 들을 수 있어?", "Can I take Operating Systems online?",
            "क्या मैं Operating System ऑनलाइन ले सकता हूँ?", "나 편입생인데 진로상담 몇 번 해야 돼?", "나 2학년인데 심화전공 과목 들어도 돼?",
        ):
            with self.subTest(message=message):
                self.assertIsNone(read_question(message))
        for message, focus in (("졸업논문 통과됐어 나?", "thesis"), ("나 심화전공 얼마나 남았어?", "advanced_major"), ("나 사회봉사 했어?", "volunteering")):
            with self.subTest(message=message):
                self.assertEqual(read_question(message).focus, focus)

    def test_the_number_of_terms_to_spread_over(self):
        for message, expected in (("남은 학점을 두 학기로 나누면 얼마씩이야", 2), ("남은 학점 3학기로 나누면?", 3), ("남은 학점 얼마야", None)):
            with self.subTest(message=message):
                self.assertEqual(spread_over(message), expected)

    def test_a_word_is_not_taken_for_another_ask(self):
        self.assertIn("taken_twice", asks("같은 과목을 두 번 들은 기록이 있어?"))
        # 「오를 것 같은 과목」은 같은 과목이 아니고, 「한 번도 재수강 안 한 F」는 재수강한 과목을 묻지 않는다.
        self.assertNotIn("taken_twice", asks("재수강하면 학점 제일 많이 오를 것 같은 과목 추천해줘"))
        self.assertNotIn("taken_twice", asks("有没有哪门课是我挂了以后一直没重修的？"))

    def test_rules_about_what_counts_are_not_answered_from_the_record(self):
        for message in ("온라인 상담도 대면 상담이랑 똑같이 횟수로 쳐주는 게 맞나요?", "线上跟老师做的咨询也给算次数吗？", "내 성적이면 조기졸업 돼?", "Can I graduate early with my GPA?", "我能提前毕业吗？"):
            with self.subTest(message=message):
                self.assertIsNone(read_question(message))
                self.assertFalse(worth_asking(message))


class LeadTest(unittest.TestCase):
    """콕 집어 물은 것에 첫 문장이 답하는지. 숫자는 성적표를 손으로 세어 적었다."""

    def first(self, topic: str, focus: str | None, message: str, student: str, lang: str = "ko") -> str:
        return build_record_answer(RecordQuestion(topic, focus), message, student, None, lang=lang)["answer"].split("\n\n")[0]

    def test_the_first_sentence_says_what_was_asked(self):
        for topic, focus, message, student, expected in (
            ("credits", None, "졸업까지 몇 퍼센트 왔냐", "demo-d05", "졸업 학점으로 보면 53%를 채웠습니다(70/130학점)."),
            ("graduation", None, "나 아직 반도 못 온 거 아냐?", "demo-d07", "졸업 학점으로 보면 51%를 채웠습니다(67/130학점)."),
            ("credits", None, "떨어진 과목 빼고 인정된 학점 총합이 어떻게 돼", "demo-d08", "지금까지 이수한 학점은 모두 58학점입니다. F를 받은 과목은 세지 않았습니다."),
            ("credits", "major", "지금까지 전공 몇 학점 들었어?", "demo-d06", "지금까지 이수한 전공 학점은 32학점입니다."),
            ("credits", None, "1학년 때 총 몇 학점 들었어?", "demo-d07", "1학년에 이수한 학점은 31학점입니다."),
            ("credits", None, "이번학기 18학점 다 패스하면 나 총 몇학점 되는거야?", "demo-d07", "18학점을 모두 이수하면 85학점이 되고, 졸업까지 45학점이 남습니다."),
            # 물은 범위의 과목이 하나도 없으면 그렇게 말한다. 전체의 값을 그 범위의 값처럼 내지 않는다.
            ("credits", None, "3학년 때 몇 학점 이수했어?", "demo-d05", "3학년에 들은 과목이 이 기록에 없습니다."),
            ("grades", "major", "3학년 때 전공 평점 얼마야?", "demo-d05", "3학년에 들은 과목이 이 기록에 없습니다."),
            ("required_courses", "retake", "나 3학년 때 F 있어?", "demo-d06", "3학년에 들은 과목이 이 기록에 없습니다."),
            ("grades", "y1", "1학년 때 일반선택 평점 얼마야?", "demo-d03", "1학년 일반선택 과목은 이 기록에 없습니다."),
            ("grades", None, "내 일반선택 평점 3.0 만들려면 어떻게 해야 해?", "demo-d06", "일반선택 과목은 이 기록에 없습니다."),
            ("grades", None, "전공 과목에서 B+ 몇 개 받았어?", "demo-d03", "전공 과목 가운데 B+ 성적을 받은 과목은 없습니다."),
            ("grades", "major", "내 전공 평점 2학년이랑 3학년 비교해 줘", "demo-d05", "3학년 전공 과목은 이 기록에 없습니다. 2학년 전공 과목만 세면 평점평균은 3.70입니다(30학점)."),
            ("grades", None, "수학·과학 평점 얼마야?", "demo-d03", "MSC 과목만 세면 평점평균은 1.88입니다(16학점)."),
            ("grades", "latest", "지난 학기에 교양 평점 얼마야?", "demo-d08", "2026학년도 2학기 교양 과목만 세면 평점평균은 2.25입니다(6학점)."),
            ("grades", "y1", "1학년 때 교양 평점 얼마야?", "demo-d06", "1학년 교양 과목만 세면 평점평균은 2.08입니다(F를 받은 3학점까지 26학점으로 계산)."),
            ("grades", None, "작년 평점 얼마야?", "demo-d03", "2026학년도 평점평균은 2.50입니다."),
            # 그때 받은 F는 나중에 다시 들었어도 그때의 가장 낮은 성적이다.
            ("grades", None, "1학년 때 들은 과목 중에 제일 못 받은 과목은?", "demo-d03", "1학년 과목 가운데 성적이 가장 낮은 과목은 확률및통계입니다(F). 이 가운데 다시 이수한 과목: 확률및통계."),
            ("grades", None, "내가 전공 과목에서 가장 성적 좋은 게 뭐야?", "demo-d03", "전공 과목 가운데 성적이 가장 좋은 과목은 소프트웨어공학, 디지털공학실험, 오픈소스SW기초, 컴퓨터공학입문, 창의공학설계입문입니다(B0)."),
            ("grades", None, "교양 중에 B+ 받은 과목 알려줘", "demo-d05", "교양 과목 가운데 B+ 성적을 받은 과목: 디지털문해력, 이산수학, 현대사회와지식재산, 글로벌커뮤니케이션, 독서와소통."),
            ("graduation", None, "졸업까지 남은 거 표로 말고 한 줄로 요약해줘", "demo-d07", "졸업까지 5가지가 부족합니다: 총학점 63학점, 전공 28학점, 전공필수 6과목, 교양 14학점, 비교과 마일리지 360점."),
            ("grades", None, "나 학점 3점대야?", "demo-d02", "전체 평점평균 3.06, 이미 3.0 이상입니다."),
            ("credits", None, "매 학기 15학점씩 들으면 나 몇 학기 더 다녀야 해", "demo-d07", "한 학기에 15학점씩 들으면 남은 63학점을 채우는 데 5학기가 걸립니다. 4년 안에 졸업하기는 어렵습니다."),
            ("credits", None, "이번 학기에 15학점 들으면 몇 학점 남아?", "demo-d07", "15학점을 모두 이수하면 82학점이 되고, 졸업까지 48학점이 남습니다."),
            ("credits", None, "제가 앞으로 이수해야 하는 학점이 총 몇 학점인지 궁금합니다", "demo-d07", "졸업까지 63학점이 남았습니다(67/130학점)."),
            ("grades", "taken", "내가 들은 전공 학점은 몇 학점이야?", "demo-d06", "지금까지 이수한 전공 학점은 32학점입니다."),
            ("credits", None, "나 전공이랑 교양 각각 얼마나 들었어", "demo-d02", "지금까지 이수한 학점: 전공 75학점, 교양·MSC 36학점, 일반선택 19학점."),
            ("credits", None, "제가 들은 학점이 제일 적은 학기가 언제예요", "demo-d03", "가장 적게 들은 것은 6학점입니다(2026학년도 2학기). 한 학기에 가장 많이 들은 것은 17학점입니다(2023학년도 1학기, 2023학년도 2학기)."),
            ("required_courses", "retake", "나 F 받은 적 몇 번이야", "demo-d08", "F 성적을 받은 과목은 모두 3과목입니다. F 성적을 받은 과목: 선형대수학, 자료구조, 인공지능. 이 가운데 다시 이수한 과목: 선형대수학."),
            ("required_courses", "retake", "컴퓨터구조 재수강하면 내 평점 몇까지 올라가", "demo-d08", "컴퓨터구조 과목을 다시 들어 A0를 받으면 전체 평점평균이 1.87에서 2.01까지 오릅니다."),
            ("required_courses", "retake", "C+ 이하로 받은 거 몇 개야 나", "demo-d02", "C+, C0, D+, D0, F 성적을 받은 과목은 모두 12과목입니다."),
            ("required_courses", None, "교양필수는 나 다 들은 거지?", "demo-d05", "필수 교양은 모두 이수했습니다. 교양선택은 7학점을 더 고르면 됩니다."),
            ("required_courses", None, "내가 들은 전필만 쭉 나열해줘", "demo-d07", "이수한 전공필수 과목: 디지털공학, 자바프로그래밍, 자료구조, 소프트웨어프로젝트."),
            ("required_courses", None, "밀린 전공필수 있으면 알려줘", "demo-d05", "편성 학기가 지났는데 아직 이수하지 않은 전공필수 과목은 없습니다."),
            ("required_courses", "next_term", "다음 학기에 저 최대 몇 학점 신청돼요", "demo-d08", "학사경고가 연속 2회라서 다음 학기(2027학년도 1학기) 수강신청이 최대 15학점으로 제한될 수 있습니다. 정규학기에 신청할 수 있는 학점은 최대 18학점입니다."),
            ("warning", None, "제적까지 몇 번 남았어 나", "demo-d05", "학사경고를 4회 더 받으면 통산 4회가 되어 제적됩니다."),
            ("warning", None, "학고 안 맞으려면 다음 학기 몇 점은 받아야 해 나", "demo-d06", "한 학기 평점평균이 1.75 이상이면 그 학기에는 학사경고를 받지 않습니다."),
            ("extracurricular", None, "비교과 한 학기에 몇 점씩 모아야 제때 졸업해요 저", "demo-d05", "남은 4학기 동안 학기마다 120점씩 모으면 됩니다."),
            ("graduation", None, "나 1년 안에 졸업할 수 있어?", "demo-d03", "남은 46학점을 채우려면 적어도 3학기를 더 다녀야 합니다(한 학기 최대 18학점). 2학기 안에는 남은 학점을 다 채울 수 없습니다."),
            ("graduation", None, "저 세 학기 만에 졸업 가능해요?", "demo-d03", "남은 46학점을 채우려면 적어도 3학기를 더 다녀야 합니다(한 학기 최대 18학점). 학점만 보면 3학기 안에 채울 수 있습니다."),
            # 물은 때와 영역을 함께 좁힌다. 좁힌 값을 전체의 값처럼 말하지 않는다.
            ("credits", "major", "2학년 때 전공 몇 학점 들었어?", "demo-d02", "2학년에 이수한 전공 학점은 22학점입니다."),
            ("credits", None, "내가 2학년 때 몇 학점 들었어?", "demo-d02", "2학년에 이수한 학점은 31학점입니다."),
            ("credits", None, "일반선택은 몇 학점 들었어?", "demo-d02", "지금까지 이수한 일반선택 학점은 19학점입니다."),
            ("credits", None, "내가 한 학기에 평균 몇 학점씩 들었어?", "demo-d06", "4학기 동안 64학점을 이수해서, 한 학기에 평균 16학점입니다."),
            ("credits", None, "남은 학점 한 학기에 몇 학점씩 들어야 해?", "demo-d05", "남은 60학점을 4학기로 나누면 한 학기에 15학점씩입니다."),
            ("credits", None, "남은 학점 한 학기에 몇 학점씩 들어야 해?", "demo-d08", "남은 72학점을 4학기로 나누면 한 학기에 18학점씩입니다. 학사경고가 연속 2회라서 다음 학기(2027학년도 1학기) 수강신청이 최대 15학점으로 제한될 수 있습니다."),
            ("credits", None, "한 학기에 20학점 넘게 들은 적 있어?", "demo-d02", "한 학기에 가장 많이 들은 것은 18학점입니다(2025학년도 1학기)."),
            ("graduation", None, "몇 학기 더 다녀야 졸업해?", "demo-d08", "남은 72학점을 채우려면 적어도 4학기를 더 다녀야 합니다(한 학기 최대 18학점). 학사경고로 다음 학기가 15학점으로 제한되면 적어도 5학기가 더 필요합니다."),
            ("grades", None, "교양 중에서 제일 못 본 과목은?", "demo-d06", "교양 과목 가운데 성적이 가장 낮은 과목은 이산수학입니다(D+)."),
            ("grades", None, "교양 과목 중에 B+ 받은 거 몇 개야?", "demo-d02", "교양·MSC 과목 가운데 B+ 성적을 받은 과목은 모두 3과목입니다."),
            ("grades", None, "1학년 때 B+ 몇 개 받았어?", "demo-d06", "1학년 과목 가운데 B+ 성적을 받은 과목은 없습니다."),
            ("grades", "major", "1학년 때 전공 평점이 몇이었어?", "demo-d06", "1학년 전공 과목만 세면 평점평균은 2.81입니다(8학점)."),
            ("grades", "major", "전공 평점이 제일 높았던 학기는 언제야?", "demo-d08", "전공 과목만 세면 평점평균이 가장 높은 학기는 2025학년도 2학기, 2.31입니다."),
            ("grades", "major", "전공 평점이 오르고 있어 떨어지고 있어?", "demo-d08", "전공 과목만 세면 2026학년도 2학기 평점평균은 1.00이고, 2026학년도 1학기 1.40보다 0.40 낮습니다. 평점평균이 가장 높은 학기는 2025학년도 2학기, 2.31입니다. 평점평균이 가장 낮은 학기는 2026학년도 2학기, 1.00입니다. 가장 크게 떨어진 학기는 2026학년도 1학기입니다(2.31 → 1.40)."),
            ("grades", "major", "전공 평점 3.8 넘어?", "demo-d07", "전공 과목만 세면 평점평균은 3.82입니다(42학점). 3.8 이상입니다."),
            ("grades", "major", "전공 평점 3.5 넘어?", "demo-d06", "전공 과목만 세면 평점평균은 2.27입니다(35학점). 3.5에는 못 미칩니다. 남은 전공 38학점에서 평균 4.36 이상을 받으면 3.5 이상이 됩니다."),
            # F를 받은 필수 과목은 남은 학점 안에서 다시 들으므로 그 F를 빼고 센다: (64학점 160.5점 + 63학점 A+ + 3학점 A0) / 130 = 3.508
            ("grades", None, "내 평점 3.5 넘기려면 얼마나 받아야 해?", "demo-d06", "지금 2.40에서 3.5까지 올리려면 앞으로 듣는 과목에서 평균 4.47 이상을 받아야 합니다. 졸업까지 남은 66학점을 모두 들었을 때로 계산했습니다. F를 받은 필수 과목은 그 안에서 다시 듣고 재수강 성적은 A0까지로 보았습니다: 자료구조."),
            ("required_courses", "retake", "1학년 때 F 받은 거 있어?", "demo-d06", "1학년 과목 가운데 F 성적을 받은 과목: 확률및통계. 이 가운데 다시 이수한 과목: 확률및통계."),
            ("required_courses", "retake", "전공 중에 재수강하면 평점 제일 많이 오르는 과목 뭐야?", "demo-d03", "전공 과목 가운데 재수강할 수 있는 과목은 11과목입니다. 평점을 가장 많이 올릴 수 있는 과목: 웹서버프로그래밍. 한 과목을 다시 들어 A0를 받으면 전체 평점평균이 2.43에서 2.52까지 오릅니다."),
            ("required_courses", None, "2학년 전공 중에 내가 안 들은 과목 뭐야?", "demo-d05", "2026학년도 편성표의 2학년 전공 과목 가운데 이수하지 않은 과목: 전자시스템, 인공지능수학, 멀티미디어공학, IoT기초설계, GUI프로그래밍."),
            ("credits", None, "지난 학기에 몇 학점 들었지", "demo-d08", "2026학년도 2학기에 이수한 학점은 12학점입니다. F를 받은 과목이나 나중에 재수강한 과목까지 세면 15학점을 들었습니다."),
            ("required_courses", "retake", "재수강한 과목 몇개고 내", "demo-d03", "재수강한 과목은 4과목입니다: 확률및통계(C0), 자료구조(C+), 운영체제(C0), 컴퓨터구조(C+)."),
            ("required_courses", "retake", "D나 F 받은 과목 뭐야", "demo-d06", "D, F 성적을 받은 과목: 이산수학(D+), 자료구조(F), 컴퓨터구조(D+)."),
            ("credits", None, "한 학기에 제일 많이 들었던 게 몇 학점이었나요", "demo-d03", "한 학기에 가장 많이 들은 것은 17학점입니다(2023학년도 1학기, 2023학년도 2학기)."),
            ("credits", None, "첫 학기에 몇 학점 신청해서 들었는지 나와?", "demo-d08", "1학년 1학기에 이수한 학점은 17학점입니다."),
            ("credits", None, "내 학점에서 전공이 차지하는 비율이 반은 넘니?", "demo-d06", "이수한 64학점 가운데: 전공 32학점(50%), 교양 32학점(50%)."),
            ("credits", None, "남은 학점을 두 학기로 나누면 학기당 얼마씩 들어야 하죠?", "demo-d03", "남은 46학점을 2학기로 나누면 한 학기에 23학점씩입니다. 한 학기에 들을 수 있는 18학점을 넘어서, 그 안에는 채울 수 없습니다."),
            ("credits", "basic_major", "기본전공 부족한 학점 과목 수로 치면 몇 개예요? 3학점짜리로요", "demo-d07", "남은 16학점은 3학점 과목으로 치면 6과목입니다."),
            ("credits", "advanced_major", "심화전공 몇 과목 들었는지 세어줘", "demo-d06", "들은 심화전공 과목 수: 시스템소프트웨어 심화전공 0과목, 응용소프트웨어 심화전공 2과목."),
            ("credits", "advanced_major", "심화전공 몇 학점 더 들어야 해?", "demo-d07", "심화전공마다 남은 학점: 시스템소프트웨어 심화전공 12학점, 응용소프트웨어 심화전공 15학점."),
            ("graduation", None, "나 총 몇 학기 다녔어?", "demo-d06", "지금까지 4학기를 다녔습니다(2025학년도 1학기부터 2026학년도 2학기까지)."),
            ("grades", None, "같은 과목을 두 번 들은 기록이 있는지 찾아봐 주세요", "demo-d08", "재수강한 과목은 1과목입니다: 선형대수학(C0)."),
            ("grades", "y2-2", "2학년 2학기 평점이 1학기보다 떨어졌어?", "demo-d04", "2학년 2학기 평점평균은 3.50이고, 2학년 1학기 3.34보다 0.16 높습니다."),
            ("grades", None, "평점 4.0 찍은 학기 있긴 했나", "demo-d04", "평점평균이 4.0 이상인 학기는 없습니다. 평점평균이 가장 높은 학기는 2023학년도 1학기, 3.71입니다."),
            ("grades", None, "교양 성적이 전공 성적보다 높은 편이야?", "demo-d04", "영역별 평점평균: 전공 3.49, 교양·MSC 3.44."),
            ("grades", None, "컴퓨터구조랑 네트워크 둘 중 어느 과목 점수가 더 높았나요", "demo-d03", "컴퓨터네트워크, 컴퓨터구조 성적이 C+로 같습니다."),
            ("grades", None, "B0 받은 과목이 실제로 몇 개인가요?", "demo-d04", "B0 성적을 받은 과목은 모두 13과목입니다."),
            ("grades", "taken", "작년에 들은 과목 전부 몇 개였죠", "demo-d04", "2026학년도에 이수한 과목은 10과목, 26학점입니다."),
            ("grades", None, "평점 제일 많이 깎아먹은 학기 어디임", "demo-d05", "평점평균이 가장 낮은 학기는 2026학년도 2학기, 3.67입니다."),
            ("extracurricular", None, "나 마일리지 지금 몇 점이야?", "demo-d06", "지금까지 기록된 비교과 마일리지는 310점입니다."),
            ("credits", "general", "교양을 너무 많이 들은거 같은데 초과한 학점 얼마나 돼", "demo-d02", "교양·MSC: 기준 36학점을 넘겨 들은 학점은 없습니다."),
            ("credits", None, "동기들이랑 비슷하게 가고 있는 거 맞아?", "demo-d06", "다른 학생의 기록은 볼 수 없습니다. 4년에 고르게 나누면 지금까지 65학점이고, 실제로는 64학점이라 1학점 적습니다."),
            ("graduation", None, "나 몇 학기 더 다녀야 해?", "demo-d03", "남은 46학점을 채우려면 적어도 3학기를 더 다녀야 합니다(한 학기 최대 18학점)."),
            ("graduation", None, "나 몇 학기 더 다녀야 해?", "demo-d05", "남은 60학점을 채우려면 적어도 4학기를 더 다녀야 합니다(한 학기 최대 18학점). 학점만 보면 4년 안에 졸업할 수 있습니다."),
            ("graduation", None, "내가 채워야 될 게 어디가 제일 커?", "demo-d03", "가장 많이 남은 요건: 전공, 30학점 부족(45/75학점)."),
            ("graduation", None, "이미 충족한 것만 알려줘", "demo-d06", "이미 채운 요건: 평점평균 2.40/2.00."),
            ("graduation", None, "학점 말고 남은 거 있어?", "demo-d04", "학점 말고도 남은 요건: 비교과 마일리지 120점."),
            ("required_courses", None, "1학년 때 전공필수 빠뜨린 거 있어?", "demo-d07", "1학년 전공필수 가운데 남은 과목: 컴퓨터공학입문(GA3044)."),
            ("required_courses", "retake", "F 뜬 거 있어?", "demo-d05", "F를 받은 기록이 없습니다."),
            ("required_courses", "retake", "F 뜬 거 있어?", "demo-d03", "F로 남은 과목은 없습니다."),
            ("required_courses", "retake", "F 뜬거 재수강 했었나 내가", "demo-d04", "F를 받은 기록이 없습니다."),
            ("grades", None, "가장 성적이 좋았던 학기는 언제였고, 그때 어떤 과목을 들었나요?", "demo-d02", "평점평균이 가장 높은 학기는 2023학년도 1학기, 3.24입니다. 2023학년도 1학기에 이수한 과목: 글쓰기와발표, 대학수학1, 일반물리학1, 일반물리학실험1, 컴퓨터공학입문, 창의공학설계입문, 기초프로그래밍."),
            ("grades", None, "성적 제일 나쁜 학기가 언제야?", "demo-d08", "평점평균이 가장 낮은 학기는 2026학년도 1학기, 2026학년도 2학기, 1.50입니다."),
            ("grades", "y2", "2학년 때 성적이 확 떨어졌는데 그때 평점이 얼마였어요?", "demo-d02", "2학년 평점평균은 3.18입니다."),
            ("grades", None, "직전 두 학기의 평점을 비교해서 얼마나 차이 나는지 알려주세요", "demo-d02", "마지막 학기 평점평균은 2.97이고, 바로 앞 학기보다 0.07 높습니다. 평점평균이 가장 높은 학기는 2023학년도 1학기, 3.24입니다. 평점평균이 가장 낮은 학기는 2026학년도 1학기, 2.90입니다. 가장 크게 떨어진 학기는 2025학년도 1학기입니다(3.20 → 2.92)."),
            ("grades", None, "학점을 가장 많이 들은 학기와 가장 적게 들은 학기를 알려주세요", "demo-d04", "한 학기에 가장 많이 들은 것은 18학점입니다(2024학년도 2학기, 2025학년도 1학기, 2025학년도 2학기). 가장 적게 들은 것은 12학점입니다(2026학년도 2학기)."),
            ("grades", "taken", "수학·과학 계열 기초 과목 중에서 이수한 것만 추려 주세요", "demo-d02", "이수한 MSC 과목은 6과목, 16학점입니다."),
            ("credits", None, "현재까지 제가 취득한 총 학점을 알려주세요", "demo-d07", "지금까지 이수한 학점은 모두 67학점입니다. F를 받은 과목은 세지 않았습니다."),
            ("credits", None, "제 이수 학점을 전공, 교양으로 나눠서 정리해 주세요", "demo-d04", "이수한 130학점 가운데: 전공 75학점(57%), 교양·MSC 36학점(27%), 일반선택 19학점(14%)."),
            ("credits", None, "교양을 필요 이상으로 많이 들은 건 아닐까요?", "demo-d06", "교양: 기준 39학점을 넘겨 들은 학점은 없습니다."),
            ("credits", "major", "다음 학기에 18학점을 신청하면 남는 졸업 학점은 얼마가 되나요?", "demo-d05", "18학점을 모두 이수하면 88학점이 되고, 졸업까지 42학점이 남습니다."),
            ("credits", None, "평점이 졸업 못 할 정도로 낮은 건 아니겠죠?", "demo-d07", "전체 평점평균은 3.74입니다(4.50 만점). 졸업 기준(2.00 이상)을 채웠습니다."),
            ("credits", None, "다음 학기에 18학점 들으면 졸업 학점 다 차나요?", "demo-d04", "졸업에 필요한 130학점을 모두 채웠습니다."),
            ("graduation", None, "전공이랑 교양중에 뭐가 더 급해 나", "demo-d02", "졸업에 필요한 130학점을 모두 채웠습니다."),
            ("extracurricular", "advisor", "제 학업 상황을 면담 전에 볼 수 있게 세 줄로 요약해 주세요", "demo-d08", "전체 평점평균은 1.87입니다(4.50 만점). 지금 학사경고 상태입니다. 통산 2회, 연속 2회입니다."),
            ("required_courses", "retake", "F로 총 몇 학점 날린 거야", "demo-d08", "F로 남은 과목은 자료구조, 인공지능이고, 모두 6학점입니다."),
            ("required_courses", "next_term", "다음 학기에 뭐 들어야 돼?", "demo-d04", "졸업 학점은 다 채워서, 학점 때문에 다음 학기에 꼭 들어야 할 과목은 없습니다."),
            ("grades", None, "제일 잘 나온 학기가 언제였지", "demo-d07", "평점평균이 가장 높은 학기는 2026학년도 2학기, 3.83입니다."),
            ("grades", None, "평균 갉아먹는 과목 좀 알려줘", "demo-d08", "성적이 가장 낮은 과목은 인공지능, 자료구조입니다(F)."),
            ("required_courses", None, "내 평균 제일 많이 깎아먹은 과목이 뭐야", "demo-d08", "성적이 가장 낮은 과목은 인공지능, 자료구조입니다(F)."),
            ("grades", "latest", "지난 학기에 제일 못 받은 과목이 뭐야", "demo-d06", "2026학년도 2학기 과목 가운데 성적이 가장 낮은 과목은 컴퓨터구조입니다(D+)."),
            ("grades", "course", "운영체제 내가 몇 학년 때 들었더라", "demo-d02", "운영체제: 3학년 1학기에 들었습니다."),
            ("grades", None, "평점 3.0 넘었나", "demo-d02", "전체 평점평균 3.06, 이미 3.0 이상입니다."),
            ("warning", None, "학고 한 번 더 맞으면 나 제적이야?", "demo-d08", "한 번 더 받아도 바로 제적되지는 않습니다. 학사경고가 통산 4번이면 제적이고, 지금은 2번입니다."),
            ("extracurricular", "counseling", "10월에 간 상담 올라갔어?", "demo-d02", "이 기록에는 상담한 날짜가 없고 횟수만 있습니다."),
        ):
            with self.subTest(message=message, student=student):
                self.assertEqual(self.first(topic, focus, message, student), expected)

    def test_a_target_gpa_is_worked_out_from_the_credits_left(self):
        # D05: 70학점에 3.7357…(합 261.5)이다. 3.8이 되려면 남은 60학점에서 (3.8×130 − 261.5) ÷ 60 = 3.875를 받아야 한다.
        self.assertIn("평균 3.88 이상을 받아야 합니다.", self.first("grades", None, "평점 3.8 넘기려면 얼마나 받아야 해?", "demo-d05"))
        # D02는 졸업 학점을 다 채웠다. 한 학기 18학점을 모두 A+로 받아도 (3.0615×130 + 4.5×18) ÷ 148 = 3.24다.
        self.assertIn("모두 A+를 받아도 3.24입니다.", self.first("grades", None, "평점 3.5까지 올릴 수 있어?", "demo-d02"))

    def test_retaking_is_compared_by_the_gpa_it_would_give(self):
        # D04: C+ 세 과목(3학점씩). 하나를 A0로 바꾸면 (3.4385×130 + 1.5×3) ÷ 130 = 3.47이다.
        self.assertEqual(
            self.first("required_courses", "retake", "재수강하면 평점 제일 많이 오를 과목 추천해줘", "demo-d04"),
            "재수강할 수 있는 과목은 3과목입니다. 평점을 가장 많이 올릴 수 있는 과목: 전자시스템, 컴퓨터그래픽스, 알고리즘2. 한 과목을 다시 들어 A0를 받으면 전체 평점평균이 3.44에서 3.47까지 오릅니다.",
        )

    def test_plain_questions_keep_their_plain_answers(self):
        """콕 집어 물은 것이 없으면 앞에 아무것도 붙지 않는다."""
        for topic, focus, message in (
            ("credits", None, "나 졸업학점 얼마나 남았어?"), ("graduation", None, "나 졸업할 수 있어?"), ("grades", None, "내 평점 알려줘"), ("warning", None, "나 학사경고야?"),
            ("extracurricular", None, "비교과 얼마나 부족해?"), ("required_courses", None, "전공필수 뭐 남았어?"), ("credits", "general", "교양 다 채웠어?"),
            ("credits", None, "How many credits do I have left?"), ("credits", None, "我还差多少学分？"), ("credits", None, "मेरे कितने क्रेडिट बाकी हैं?"),
        ):
            for student in STUDENT_IDS:
                with self.subTest(message=message, student=student):
                    desk = Desk(build_student_record(student), read_progress(student), RecordQuestion(topic, focus), message, "ko")
                    self.assertEqual(lead(desk), [])

    def test_every_lead_is_written_in_every_language(self):
        """네 언어로 같은 것을 물으면 네 언어로 같은 것을 먼저 말한다."""
        rows = (
            ("credits", None, ("몇 퍼센트 왔어?", "What percent have I done?", "我完成了百分之多少？", "मेरा कितने प्रतिशत पूरा हुआ?"), "%"),
            ("grades", None, ("제일 못 받은 과목 뭐야?", "Which course was my worst?", "我成绩最差的课是哪门？", "मेरा सबसे खराब ग्रेड किस कोर्स में है?"), "GA|F|C|D|B|A"),
            ("grades", None, ("평점이 오르고 있어?", "Is my GPA going up?", "我的绩点有没有上升？", "मेरा GPA बढ़ रहा है क्या?"), r"\d\.\d\d"),
            ("grades", None, ("평점 3.9 넘기려면?", "Can I reach 3.9?", "绩点能达到3.9吗？", "क्या मेरा GPA 3.9 तक पहुँच सकता है?"), r"3\.9"),
            ("graduation", None, ("몇 학기 더 다녀야 해?", "How many more semesters do I need?", "我还要读几个学期？", "मुझे कितने सेमेस्टर और चाहिए?"), r"\d|学分|credits|क्रेडिट|학점"),
            ("graduation", None, ("뭐부터 해야 해?", "What should I do first?", "我应该先补什么？", "मुझे सबसे पहले क्या करना चाहिए?"), r"/|."),
            ("required_courses", "retake", ("F 뜬 거 있어?", "Did I fail anything?", "我有挂科吗？", "क्या मैं किसी में फेल हूँ?"), "F"),
            ("required_courses", "retake", ("재수강 추천해줘", "Which one is best to retake?", "推荐我重修哪门？", "कौन सा रीटेक सबसे अच्छा रहेगा?"), r"\d|C\+"),
            ("warning", None, ("한 번 더 받으면?", "What if I get one more?", "再来一次会怎样？", "एक और मिली तो?"), "4"),
            ("extracurricular", None, ("점수 반영됐어?", "Was it counted?", "记录了吗？", "क्या दर्ज हुआ?"), "BISKIT"),
        )
        for topic, focus, messages, mark in rows:
            for lang, message in zip(("ko", "en", "zh", "hi"), messages):
                for student in STUDENT_IDS:
                    with self.subTest(message=message, student=student):
                        desk = Desk(build_student_record(student, lang), read_progress(student), RecordQuestion(topic, focus), message, lang)
                        blocks = lead(desk)
                        self.assertTrue(blocks and isinstance(blocks[0], str), message)
                        self.assertRegex(blocks[0], mark)
                        if lang != "ko":
                            self.assertNotRegex(render(blocks, markdown=False, lang=lang), "[가-힣]")

    def test_low_grades_are_read_as_a_range(self):
        for message, grades in (
            ("1학년 때 C 밑으로 깔린 거", ("D+", "D0", "F")), ("C 이하인 과목", ("C+", "C0", "D+", "D0", "F")), ("D0 이하", ("D0", "F")), ("anything below B", ("C+", "C0", "D+", "D0", "F")),
            ("C or lower", ("C+", "C0", "D+", "D0", "F")), ("低于C的课", ("D+", "D0", "F")), ("C언어 성적", ()), ("A+ 몇 개야", ()),
        ):
            self.assertEqual(grades_below(message), grades, message)

    def test_a_school_year_is_told_from_the_year_i_am_in(self):
        for message, year in (
            ("1학년 때 들은 과목", 1), ("2학년 성적 알려줘", 2), ("저 3학년인데 평점 몇이에요", None), ("my grades in my first year", 1), ("I'm a first year student", None),
            ("大一的时候我拿了几分", 1), ("पहले साल की क्लास में मेरा ग्रेड", 1), ("내 성적", None),
        ):
            self.assertEqual(school_year(message), year, message)
        for message, focus in (("grades in the fall semester of sophomore year", "y2-2"), ("my sophomore spring grades", "y2-1")):
            self.assertEqual(sharpen(RecordQuestion("grades"), message).focus, focus, message)


class TogetherTest(unittest.TestCase):
    """한 번에 여러 가지를 물은 질문. 물은 것마다, 물은 차례대로 답한다."""

    CALL = "나 졸업하려면 비교과 점수 다 채웠는지, 지도교수 상담 다 받았는지, 졸업 요건 채웠는지 알려줘"

    def read(self, message: str) -> list[str]:
        return ["/".join(filter(None, (question.topic, question.focus))) for question in parts(message)]

    def test_everything_asked_is_read_in_order(self):
        for message, expected in (
            (self.CALL, ["extracurricular", "extracurricular/advisor", "graduation"]),
            ("졸업하려면 나 뭐뭐 남았어? 비교과도 봐줘", ["graduation", "extracurricular"]),
            ("나 학점이랑 비교과 얼마나 남았어?", ["credits", "extracurricular"]),
            ("총학점이랑 전공학점 얼마나 들었는지 알려주세요", ["credits", "credits/major"]),
            ("담학기에 뭐 들어야되고 재수강 할거 있음?", ["required_courses/next_term", "required_courses/retake"]),
            ("저 학고 받은적 있나요? 지금 평점은 몇이에요?", ["warning", "grades"]),
            ("상담이랑 졸업논문 다 됐나", ["extracurricular/counseling", "extracurricular/advisor", "graduation/thesis"]),
            ("Can I graduate? Also is my thesis done?", ["graduation", "graduation/thesis"]),
            ("How many credits and mileage points do I still need?", ["credits", "extracurricular"]),
            ("我能毕业吗？导师面谈和非学科里程都够了吗？", ["graduation", "extracurricular/advisor", "extracurricular"]),
            ("मेरे क्रेडिट और माइलेज कितने बाकी हैं?", ["credits", "extracurricular"]),
        ):
            with self.subTest(message=message):
                self.assertEqual(self.read(message), expected)

    def test_one_question_stays_one(self):
        for message in (
            "졸업하려면 비교과 몇 점 더 필요해?", "졸업 요건 중에 비교과 얼마나 남았어?", "졸업까지 몇 학점 남았어?", "몇 학점 더 들어야 졸업할 수 있어?", "전공이랑 교양 몇 학점 남았어?", "교양 평점 얼마야?",
            "F로 총 몇 학점 날린 거야", "교양 성적이 전공 성적보다 높은 편이야?", "재수강하면 좋을 만한 과목 골라줘 내 성적에서", "컴퓨터공학 전공인데 졸업까지 몇 학점 남았어?", "지도교수 상담 몇 번 했어?",
            "我还差多少学分才能毕业？", "How many mileage points do I need to graduate?",
        ):
            with self.subTest(message=message):
                self.assertEqual(self.read(message), [])

    def test_what_is_set_aside_is_not_answered(self):
        """「전필은 됐고 교양만」: 여럿을 말했지만 하나만 물었다."""
        for message, expected in (
            ("전필은 다 들은거 아니까 됐고 교양만 얼마나 남았는지 알려줘", "credits/general"), ("마일리지 빼고 사회봉사만 확인해주세요", "graduation/volunteering"),
            ("상담이랑 마일리지는 끝냈거든요 취업진로교육만 남은거같은데 저 이거 이수됐나요", "extracurricular/career_education"), ("비교과 말고 졸업하려면 뭐 남았어", "graduation"),
            ("绩点我自己知道，不用说，只告诉我下学期要上哪些课就行", "required_courses/next_term"), ("to graduate how many more mileage points do i need? not asking about the thesis", "extracurricular"),
        ):
            with self.subTest(message=message):
                self.assertEqual(self.read(message), [expected])
        self.assertTrue(build_record_answer(RecordQuestion("required_courses"), "전필은 다 들은거 아니까 됐고 교양만 얼마나 남았는지 알려줘", "demo-d05", None)["answer"].startswith("교양 학점은 7학점 남았습니다"))

    def test_every_part_is_answered(self):
        """통화에서 받은 질문 그대로. 학생마다 세 가지를 모두 첫머리에서 답한다."""
        for student, mileage, year, count in (("demo-d02", "20점", 2023, 2), ("demo-d04", "120점", 2023, 1), ("demo-d06", "690점", 2025, 5), ("demo-d08", "880점", 2025, 6)):
            for topic in ("extracurricular", "graduation", "grades"):  # 낱말표나 AI가 무엇으로 골랐든 답은 같다.
                with self.subTest(student=student, topic=topic):
                    body = build_record_answer(RecordQuestion(topic), self.CALL, student, None)
                    first, second, third, *_ = body["answer"].split("\n\n")
                    self.assertTrue(first.startswith(f"비교과 마일리지가 {mileage} 부족합니다"), first)
                    self.assertTrue(second.startswith("지도교수 상담 2회는 2026학년도 신입생부터 졸업 요건입니다.") and f"{year}학년도" in second, second)
                    self.assertTrue(third.startswith(f"졸업까지 {count}가지가 부족합니다"), third)
                    self.assertEqual(body["record"]["topic"], "graduation")
                    self.assertIn("biskit", [action["key"] for action in body["record"]["actions"]])

    def test_no_sentence_is_written_twice(self):
        for message in (
            self.CALL, "전필 남은 거랑 졸업 요건 전체 알려줘", "전공학점이랑 전공 평점 확인하고 싶습니다", "총학점 전필 상담 내 현황좀", "나 F 있어? 졸업 가능해?", "am i on academic warning?? and whats my major gpa rn",
            "指导教授面谈、毕业论文、志愿服务，这三个我哪个还没弄完", "क्या मैं ग्रेजुएट हो सकता हूँ और मेरा GPA कितना है?",
        ):
            for student in STUDENT_IDS:
                with self.subTest(message=message, student=student):
                    lang = "ko" if re.search("[가-힣]", message) else "zh" if re.search("[一-鿿]", message) else "hi" if re.search("[\u0900-\u097f]", message) else "en"
                    text = build_record_answer(RecordQuestion("graduation"), message, student, None, lang=lang)["answer"]
                    told = [line.strip() for block in text.split("\n\n") if not block.startswith("·") for line in re.split(r"(?<=[.।])\s+|(?<=。)", block) if len(line.strip()) > 14]
                    self.assertEqual([line for line in set(told) if told.count(line) > 1], [])


    def test_words_that_only_narrow_the_question_are_not_another_question(self):
        """「전공 과목에서 F 받은 거」의 전공은 어느 과목들인지를, 「지난 학기」는 어느 때인지를 말한다. AI가 꺼져 있어도 그렇게 읽는다."""
        for message, student, first in (
            ("전공 과목에서 F 받은 거 있어?", "demo-d06", "전공 과목 가운데 F 성적을 받은 과목: 자료구조."),
            ("지난 학기에 전공 과목에서 F 받은 거 있어?", "demo-d06", "2026학년도 2학기 전공 과목 가운데 F 성적을 받은 과목은 없습니다."),
            ("내 지난 학기에 전공 평균 학점이 몇 점이야?", "demo-d02", "2026학년도 2학기 전공 과목만 세면 평점평균은 3.50입니다"),
            ("들은 전공 과목 중에 재수강하면 제일 좋은 과목은?", "demo-d02", "전공 과목 가운데 재수강할 수 있는 과목은 6과목입니다."),
        ):
            with self.subTest(message=message):
                self.assertEqual(parts(message), ())
                answer = build_record_answer(read_question(message) or RecordQuestion("required_courses", "retake"), message, student, None)["answer"]
                self.assertTrue(answer.startswith(first), answer[:120])


class LostWordsTest(unittest.TestCase):
    """AI가 적은 줄이 글과 꼭 같지 않을 때. 글에 없는 말로 답을 만들면 학생에게 없는 사실을 말하게 된다."""

    def answer(self, message: str, lines: str | None, student: str = "demo-d06", lang: str = "ko") -> str:
        said = read_list(lines, message) if lines else None
        sorting = decide(read_question(message), said, message) if said else None
        return build_record_answer(sorting.asked[0].question if sorting else read_question(message), message, student, None, lang=lang, sorting=sorting)["answer"]

    def test_words_changed_a_little_are_still_read(self):
        for message, lines, first in (
            ("내 자료구조 성적이랑 비교과 점수 알려줘", "과목 | 자료구조의 성적은\n비교과 | 비교과 점수", "자료구조(GA3006) 성적은 F입니다"),
            ("내 １학년 평점이랑 비교과 점수", "성적 | 1학년 평점\n비교과 | 비교과 점수", "1학년 평점평균은 2.25입니다."),
            ("2학년 때 평점이랑 지금 총학점", "성적 | 2학년 평점평균\n학점 | 지금 총학점", "2학년 평점평균은 2.33입니다."),
            ("비교과 말고 1학년 때 내 평점 얼마였어?", "성적", "1학년 평점평균은 2.25입니다."),
        ):
            with self.subTest(message=message):
                self.assertTrue(self.answer(message, lines).startswith(first), self.answer(message, lines)[:80])
        text = self.answer("What was my GPA in freshman year, and how much mileage do I have?", "성적 | freshman year GPA\n비교과 | how much mileage do I have", lang="en")
        self.assertTrue(text.startswith("Year 1: your GPA is 2.25."), text[:80])

    def test_a_year_or_a_course_the_student_did_not_write_is_not_used(self):
        said = read_list("성적 | 3학년 때 평점\n학점 | 지금 총학점", "2학년 때 평점이랑 지금 총학점")
        self.assertEqual([item.question.focus for item in said.asked], ["y2", None])
        said = read_list("과목 | 운영체제 성적", "자료구조 성적이랑 비교과 점수")
        self.assertNotIn("운영체제", said.asked[0].words)

    def test_lines_nobody_asked_for_are_dropped(self):
        said = read_list("전공학점 | 전공 학점\n성적 | 평점\n학사경고 | 본인이 지금 학사경고 상태인지\n논문 | 통과됐는지", "내 전공 학점이랑 평점 알려줘")
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("credits", "major"), RecordQuestion("grades")])

    def test_numbered_lines_and_short_names_are_read(self):
        said = read_list("1. 성적 | 평점\n2. 상담 | 상담 횟수", "내 평점이랑 상담 횟수 알려줘")
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("grades"), RecordQuestion("extracurricular", "counseling"), RecordQuestion("extracurricular", "advisor")])
        said = read_list("평점 | 평점\n비교과 마일리지 | 비교과 점수", "내 평점이랑 비교과 점수 알려줘")
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("grades"), RecordQuestion("extracurricular")])

    def test_only_rules(self):
        """규정을 물은 줄만 있으면 못 읽은 것이 아니라, 기록을 묻지 않았다는 말이다."""
        self.assertEqual(read_list("규정 | 오늘 학식 뭐야", "내 성적이랑 학점 망했는데 오늘 학식 뭐야?"), Sorting(rules=True))
        self.assertIsNone(read_list("잘 모르겠습니다", "내 성적이랑 학점 망했는데 오늘 학식 뭐야?"))

    def test_first_is_not_always_a_comparison(self):
        """「우선」, 「제일」이 있어도 요건을 견준 것이 아니면 졸업 답으로 바꾸지 않는다."""
        for message, lines, asked in (
            ("우선 재수강하면 내 평점 얼마나 오르는지 알려줘", "재수강 | 재수강하면 내 평점 얼마나 오르는지", RecordQuestion("required_courses", "retake")),
            ("재수강하면 평점 제일 많이 오르는 과목 뭐야?", "재수강 | 재수강하면 평점 제일 많이 오르는 과목", RecordQuestion("required_courses", "retake")),
            ("What grades did I get in my major courses in my first semester?", "성적 | What grades did I get in my major courses in my first semester", RecordQuestion("grades", "y1-1")),
            ("학점이랑 비교과 중에 뭐가 더 급해?", "학점 | 학점이랑 비교과 중에 뭐가 더 급해", RecordQuestion("graduation")),
        ):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in read_list(lines, message).asked], [asked])

    def test_the_same_verdict_is_told_for_each_course(self):
        text = self.answer("이산수학이랑 자료구조 재수강 돼?", "과목 | 이산수학 재수강 돼\n과목 | 자료구조 재수강 돼", "demo-d05")
        self.assertEqual(text.count("C+보다 높아서 재수강할 수 없습니다."), 2)

    def test_what_else_is_short_is_told_after_two_answers_too(self):
        text = self.answer("전공이랑 비교과만 하면 돼? 얼마나 남았어", "전공학점 | 전공 얼마나 남았어\n비교과 | 비교과 얼마나 남았어")
        self.assertIn("그 밖에 모자란 요건: 총학점 66학점, 전공필수 4과목, 교양 7학점.", text)

    def test_a_wish_is_not_a_claim(self):
        for message, lines, student, lang in (
            ("평점 올리고 싶은데 비교과는 몇 점 남았어?", "비교과 | 비교과는 몇 점 남았어", "demo-d08", "ko"), ("Forget my thesis. How many points of mileage are left?", "비교과 | How many points of mileage are left", "demo-d03", "en"),
        ):
            with self.subTest(message=message):
                self.assertEqual(claimed_done(message), [])
                self.assertNotRegex(self.answer(message, lines, student, lang), "기록에 아직 남아|still shows")

    def test_more_than_eight(self):
        names = ("비교과 점수", "지도교수 상담", "진로상담", "취업진로교육", "졸업논문", "봉사", "학사경고", "평점", "총학점", "전필 남은 거")
        labels = ("비교과", "지도교수상담", "진로상담", "취업교육", "논문", "봉사", "학사경고", "성적", "학점", "필수과목")
        message = ", ".join(names) + " 다 알려줘"
        text = self.answer(message, "\n".join(f"{label} | {name}" for label, name in zip(labels, names)))
        self.assertTrue(text.rstrip().endswith("한 번에 여덟 가지까지 답합니다. 나머지는 따로 보내 주세요."), text[-120:])


class PartsOfOneQuestionTest(unittest.TestCase):
    """한 문장에 적은 둘째 물음도 빠뜨리지 않는다."""

    def answer(self, message: str, student: str, lines: str | None = None, lang: str = "ko") -> str:
        words = read_question(message)
        said = read_list(lines, message) if lines else None
        # 낱말표가 못 읽은 글은 AI가 「성적」이라고 고른 것으로 본다. 서버도 그런 글은 AI에게 고르게 한다.
        sorting = decide(words, said or Sorting((Asked(RecordQuestion("grades"), message),)), message) if said or words is None else None
        return build_record_answer(sorting.asked[0].question if sorting else read_question(message), message, student, None, lang=lang, sorting=sorting)["answer"]

    def test_it_means_the_course_just_named(self):
        """「그거」를 이름 없는 다른 과목으로 읽어 「찾지 못했습니다」라고 답한 적이 있다."""
        message = "알고리즘 성적 뭐였지 글고 그거 재수강 가능?"
        for lines in ("과목 | 알고리즘 성적 뭐였지\n과목 | 그거 재수강 가능?", "과목 | 알고리즘 성적 뭐였지\n재수강 | 그거 재수강 가능?"):
            text = self.answer(message, "demo-d02", lines)
            self.assertTrue(text.startswith("알고리즘1(GA3019) 성적은 C+입니다(2025학년도 1학기)."), text)
            self.assertIn("C+ 이하라서 원하면 재수강할 수 있습니다.", text)
            self.assertNotIn("찾지 못했습니다", text)
        text = self.answer("자료구조 F 받았는데 비교과 몇 점이고 그거 다시 들어야 하나", "demo-d06", "비교과 | 비교과 몇 점이고\n과목 | 그거 다시 들어야 하나")
        self.assertIn("자료구조(GA3006) 성적은 F입니다(2026학년도 1학기).", text)

    def test_first_sentence(self):
        for message, student, lang, first in (
            ("저번학기 평점이랑 그 전학기 평점 알려주시고 오른건지 떨어진건지도요", "demo-d07", "ko", "2026학년도 2학기 평점평균은 3.83이고, 2026학년도 1학기 3.67보다 0.16 높습니다."),
            ("장학금 신청하려고 하는데 직전학기 성적이 3.0은 넘어야된대서 나 저번학기 넘었음?", "demo-d02", "ko", "2026학년도 2학기 평점평균은 2.97입니다. 3.0에는 못 미칩니다."),
            ("나 저번학기 평점 3.0 넘었어?", "demo-d04", "ko", "2026학년도 2학기 평점평균은 3.29입니다. 3.0 이상입니다."),
            ("내가 여태 재수강 몇과목 했냐", "demo-d05", "ko", "재수강한 과목은 없습니다."),
            ("내가 여태 재수강 몇과목 했냐", "demo-d03", "ko", "재수강한 과목은 4과목입니다: 확률및통계(C0), 자료구조(C+), 운영체제(C0), 컴퓨터구조(C+)."),
            ("자료구조 재수강했으니까 이제 F 하나도 없는거죠?", "demo-d04", "ko", "F를 받은 기록이 없습니다."),
            ("자료구조 재수강했으니까 이제 F 하나도 없는거죠?", "demo-d06", "ko", "F로 남은 과목은 자료구조이고, 모두 3학점입니다."),
            ("에이쁠 몇개 씨 몇개인지 세줘", "demo-d04", "ko", "A+ 성적을 받은 과목은 모두 1과목입니다. C 성적을 받은 과목은 모두 3과목입니다."),
            ("총 몇학점 들었고 전공은 그중에 몇인지좀", "demo-d04", "ko", "지금까지 이수한 학점은 모두 130학점입니다. F를 받은 과목은 세지 않았습니다. 지금까지 이수한 전공 학점은 75학점입니다."),
            ("내 성적 젤 망한 학기 언제임 그때 에프도 떴었나", "demo-d03", "ko", "평점평균이 가장 낮은 학기는 2024학년도 2학기, 1.38입니다. 2024학년도 2학기 과목 가운데 F 성적을 받은 과목: 컴퓨터구조. 이 가운데 다시 이수한 과목: 컴퓨터구조."),
            ("내 성적 젤 망한 학기 언제임 그때 에프도 떴었나", "demo-d02", "ko", "평점평균이 가장 낮은 학기는 2026학년도 1학기, 2.90입니다. 2026학년도 1학기 과목 가운데 F 성적을 받은 과목은 없습니다."),
            ("졸업까지 몇퍼센트 왔어", "demo-d05", "ko", "졸업 학점으로 보면 53%를 채웠습니다(70/130학점)."), ("how many Fs did I get", "demo-d02", "en", "You have no F on record."),
            ("c语言跟离散数学我拿了几分", "demo-d03", "zh", "C语言程序设计(CD0060)的成绩为C+"), ("What was my GPA this past semester?", "demo-d05", "en", "Academic year 2026, semester 2: your GPA is 3.67."),
        ):
            with self.subTest(message=message, student=student):
                text = self.answer(message, student, lang=lang)
                self.assertTrue(text.startswith(first), text[:160])

    def test_first_sentence_of_short_and_odd_questions(self):
        for message, student, first in (
            ("어느 학기에 내가 제일 열심히 산거같음? 성적으로만 봤을때", "demo-d02", "평점평균이 가장 높은 학기는 2023학년도 1학기, 3.24입니다."),
            ("내 흑역사 과목 하나만 꼽아봐 점수 제일 바닥인걸로", "demo-d02", "성적이 가장 낮은 과목은 운영체제입니다(C0)."),
            ("내 평점 2학년 1학기 몇이고 2학기는 몇이야", "demo-d05", "2학년 2학기 평점평균은 3.67이고, 2학년 1학기 3.75보다 0.08 낮습니다."),
            ("1학년때랑 지금이랑 내 평점 비교해줘", "demo-d07", "2026학년도 2학기 평점평균은 3.83이고, 1학년 3.73보다 0.10 높습니다."),
            ("1학년때랑 지금이랑 내 평점 비교해줘", "demo-d02", "2026학년도 2학기 평점평균은 2.97이고, 1학년 3.21보다 0.24 낮습니다."),
            ("나 졸업하려면 가장 먼저 뭐부터 해야 돼?", "demo-d06", "다음 학기(2027학년도 1학기)에는 자료구조(GA3006), 운영체제(GA3020)부터 신청하세요."),
            ("나 졸업하려면 가장 먼저 뭐부터 해야 돼?", "demo-d02", "가장 많이 남은 요건: 취업진로, 1회 부족(11/12회)."),
            ("내가 전공핵심 몇학점 비는지 말해", "demo-d05", "기본전공은 14학점 부족합니다(26/40학점)."),
        ):
            with self.subTest(message=message, student=student):
                text = self.answer(message, student)
                self.assertTrue(text.startswith(first), text[:160])

    def test_each_part_keeps_its_own_answer(self):
        message = "C programming에서 나 뭐 받았고 혹시 F 있으면 그것도 말해줘"
        text = self.answer(message, "demo-d06", "과목 | C programming에서 나 뭐 받았고\n재수강 | 혹시 F 있으면 그것도 말해줘")
        self.assertIn("자료구조", text)  # 「그것」은 F이지 앞에 이름을 댄 과목이 아니다.
        message = "전공 몇학점 더 들어야하고 남은 필수가 뭐뭐야? 한학기만에 끝낼수있나"
        text = self.answer(message, "demo-d03", "전공학점 | 전공 몇학점 더 들어야하고\n필수과목 | 남은 필수가 뭐뭐야\n다음학기 | 한학기만에 끝낼수있나")
        self.assertIn("1학기 안에는 남은 학점을 다 채울 수 없습니다.", text)
        message = "핵심전공 학점 다 찼어? 교양은?"
        text = self.answer(message, "demo-d02", "전공학점 | 핵심전공 학점 다 찼어?\n교양학점 | 교양은?")
        self.assertIn("2023학년도 입학자는 전공 학점 전체로 봅니다. 전공 학점은 모두 채웠습니다(75/75학점).", text)
        message = "제가 필수과목 중에 뭘 들었고 뭘 안 들었는지, 성적은 어느 정도였는지"
        text = self.answer(message, "demo-d06", "필수과목 | 제가 필수과목 중에 뭘 들었고 뭘 안 들었는지\n성적 | 성적은 어느 정도였는지")
        self.assertEqual(text.count("전공필수는 4과목이 남았습니다(6/10과목)."), 1, text)

    def test_a_list_was_asked_for_too(self):
        text = self.answer("작년 2학기에 들은 과목들 성적 쫙 보여주세요", "demo-d02")
        self.assertTrue(text.startswith("2026학년도 2학기 평점평균은 2.97입니다."), text)
        self.assertEqual(text.count("\n· "), 6, text)  # 그 학기에 들은 여섯 과목만 적는다.
        self.assertNotIn("2023학년도", text)
        text = self.answer("2학년때 들은 전공 머머있었지? 거기서 제일 못본거는", "demo-d05")
        self.assertTrue(text.startswith("2학년 전공 과목 가운데 성적이 가장 낮은 과목은 컴퓨터구조입니다(B0)."), text)
        self.assertIn("이수한 2학년 전공 과목은 10과목, 30학점입니다.", text)
        message = "전공필수 중에 이미 들은거 쭉 적어주고 안들은것도 따로 적어줘"
        lines = "들은과목 | 전공필수 중에 이미 들은거 쭉 적어주고\n필수과목 | 안들은것도 따로 적어줘"
        text = self.answer(message, "demo-d06", lines)
        self.assertTrue(text.startswith("이수한 전공필수 과목: 디지털공학, 컴퓨터공학입문, 자바프로그래밍, 소프트웨어프로젝트, 인공지능, 컴퓨터구조."), text)
        self.assertIn("운영체제(GA3020, 3학년 1학기)", text)
        # 전공필수의 전체 목록을 확인하지 못한 입학연도에도 들은 것은 적는다.
        text = self.answer(message, "demo-d04", lines)
        self.assertTrue(text.startswith("이수한 전공필수 과목: 컴퓨터공학입문, "), text)
        self.assertIn("전공필수 전체 목록을 확인하지 못해 판정하지 않았습니다.", text)

    def test_core_major(self):
        for message, lines in (
            ("Also my core major credits and my mileage", "전공학점 | my core major credits\n비교과 | my mileage"), ("核心专业学分多少，里程多少", "전공학점 | 核心专业学分多少\n비교과 | 里程多少"),
        ):
            self.assertEqual(read_list(lines, message).asked[0].question, RecordQuestion("credits", "basic_major"), message)

    def test_both_of_them(self):
        message = "휴학전에 학고 받은적 있는거 같고 F도 있는거 같거든요? 둘다 진짜 있는지 확인 부탁드려요"
        said = read_list("재수강 | " + message, message)
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("warning"), RecordQuestion("required_courses", "retake")])
        text = self.answer(message, "demo-d06", "재수강 | " + message)
        self.assertTrue(text.startswith("학사경고를 받은 학기가 없습니다.\n\nF로 남은 과목은 자료구조이고, 모두 3학점입니다."), text)

    def test_the_last_sentence_asks_about_now(self):
        """앞에 적은 「1학년 때」는 사정이고, 묻는 것은 지금의 전체 평점이다. 되짚어 묻는 말이면 그때의 것을 답한다."""
        story = "아니 내가 1학년때 진짜 놀았거든 학교도 잘 안나오고 그러다가 정신차리고 작년부터 열심히 했단말이야.. "
        said = Sorting((Asked(RecordQuestion("grades"), ""),))
        for last, focus in (("나 지금 전체 평점 몇이야", None), ("그때 평점이 몇이었지", "y1")):
            got = decide(read_question(story + last), said, story + last)
            self.assertEqual(got.asked[0].question, RecordQuestion("grades", focus), last)

    def test_words_that_count_my_own(self):
        """AI가 규정이라고 한 글도 본인 것을 세어 달라는 말이 있으면 나누어 본다."""
        for message in ("비교과 안채우면 어케됨? 아 그리고 내 총학점도", "진로상담은 별개지? 그건 내가 몇번했어", "남는 학점 교양으로 쳐주는거임? 암튼 난 전공 초과한거 몇학점이고",
                        "지도교수님 상담 몇 번 더 받아야 하는지, 비교과 점수는 얼마나 모자란지 답해주세요", "need to know if I met my advisor enough times", "And is my thesis marked as passed?"):
            self.assertTrue(counts_own(message), message)
        for message in ("전과하려면 평점 얼마 이상이어야 되냐", "졸업할때 총학점 몇에 전공 몇 학점 채워야 되는지 기준이 궁금해요", "친구는 졸업까지 몇 학점 남았을까요?", "If I retake it, what's the highest grade I can get?", "친구는 몇 학점 들었대", "재수강은 몇 과목까지 돼?", "내년에 몇 학점까지 신청돼요?"):
            self.assertFalse(counts_own(message), message)


class TermAndGradeTest(unittest.TestCase):
    """학기와 성적을 여러 가지로 적어도 같은 것으로 읽는다."""

    def first(self, message: str, student: str, lang: str = "ko") -> str:
        return build_record_answer(read_question(message), message, student, None, lang=lang)["answer"]

    def test_terms(self):
        for message, student, lang, first in (
            ("작년 1학기 평점 얼마였어?", "demo-d03", "ko", "2026학년도 1학기 평점평균은 2.31입니다."), ("작년 평점 얼마였어?", "demo-d03", "ko", "2026학년도 평점평균은 2.50입니다."),
            ("재작년 평점 얼마였어?", "demo-d03", "ko", "2025학년도 평점평균은 2.33입니다."), ("작년 1학기에 몇 학점 들었어?", "demo-d03", "ko", "2026학년도 1학기에 이수한 학점은 8학점입니다."),
            ("What was my GPA in the first semester of last year?", "demo-d03", "en", "Academic year 2026, semester 1: your GPA is 2.31."), ("What was my GPA in the 1st semester of year 2?", "demo-d03", "en", "Academic year 2024, semester 1: your GPA is 1.97."),
            ("What was my GPA in the 2nd semester of sophomore year?", "demo-d03", "en", "Academic year 2024, semester 2: your GPA is 1.38."), ("第二学年第一学期的绩点是多少？", "demo-d03", "zh", "2024学年 第1学期的平均绩点为1.97。"),
            ("大二下学期绩点多少？", "demo-d03", "zh", "2024学年 第2学期的平均绩点为1.38。"), ("二年级下学期绩点多少？", "demo-d03", "zh", "2024学年 第2学期的平均绩点为1.38。"),
            ("दूसरे वर्ष के द्वितीय सेमेस्टर में मेरा GPA क्या था?", "demo-d03", "hi", "शैक्षणिक वर्ष 2024, सेमेस्टर 2: आपका GPA 1.38 है।"), ("2nd year के 1st semester में मेरा GPA क्या था?", "demo-d03", "hi", "शैक्षणिक वर्ष 2024, सेमेस्टर 1: आपका GPA 1.97 है।"),
        ):
            with self.subTest(message=message):
                self.assertTrue(self.first(message, student, lang).startswith(first), self.first(message, student, lang)[:90])
        self.assertEqual(read_question("下学期我该选什么课？"), RecordQuestion("required_courses", "next_term"))

    def test_courses_by_grade(self):
        for message, student, lang, first in (
            ("Which courses did I get an A in?", "demo-d05", "en", "Courses graded A: "), ("Which classes did I get a D in?", "demo-d08", "en", "Courses graded D: University Mathematics 1 (D+), Java Programming (D+), C++ Programming (D0), Computer Architecture (D0)."),
            ("Which courses did I get a B+ or higher in?", "demo-d05", "en", "Courses graded A+, A0, B+: "), ("我哪些课拿了A？", "demo-d05", "zh", "成绩为A的课程："), ("मुझे कितने कोर्स में A मिला?", "demo-d05", "hi", "A ग्रेड वाले कोर्स: कुल 13 कोर्स।"),
            ("C+ या उससे कम ग्रेड वाले कोर्स दिखाओ", "demo-d08", "hi", "C+, C0, D+, D0, F ग्रेड वाले कोर्स: "), ("전공에서 C+ 이하 받은 과목 뭐야?", "demo-d06", "ko", "전공 과목 가운데 C+, C0, D+, D0, F 성적을 받은 과목: "),
            ("1학년 때 C+ 이하 받은 과목 알려줘", "demo-d06", "ko", "1학년 과목 가운데 C+, C0, D+, D0, F 성적을 받은 과목: 디지털문해력(C+), 대학수학1(C0), 이산수학(D+), 기술과사회(C+), 글로벌커뮤니케이션(C+), 확률및통계(F), 선형대수학(C0), 디지털공학(C+)."),
            ("A 몇 개 받았어?", "demo-d05", "ko", "A 성적을 받은 과목은 모두 13과목입니다."), ("A 몇 개 받았고 F는 몇 개야?", "demo-d05", "ko", "A 성적을 받은 과목은 모두 13과목입니다.\n\nF를 받은 기록이 없습니다."),
            ("B0랑 C+ 받은 과목 둘 다 재수강 돼?", "demo-d06", "ko", "B0 성적을 받은 과목은 재수강할 수 없습니다. C+ 성적을 받은 과목은 재수강할 수 있습니다."),
        ):
            with self.subTest(message=message):
                self.assertTrue(self.first(message, student, lang).startswith(first), self.first(message, student, lang)[:150])
        # 들을 과목이나 다시 들을 과목을 물은 말은 그대로다.
        for message in ("Which courses do I still have to take?", "C+ 이하 받은 과목 재수강하고 싶은데 뭐 있어?"):
            self.assertEqual(read_question(message).topic, "required_courses", message)

    def test_what_the_school_requires_and_how_much_is_done(self):
        for message, question, student, lang, first in (
            ("졸업하려면 교양은 총 몇 학점이야?", RecordQuestion("credits", "general"), "demo-d05", "ko", "졸업하려면 교양 39학점을 이수해야 합니다."), ("전공필수만 몇 퍼센트 들었는지 알려줘", RecordQuestion("required_courses"), "demo-d05", "ko", "채운 비율: 전공필수 70%(7/10과목)."),
            ("기본전공은 몇 프로 채운 거야?", RecordQuestion("credits", "basic_major"), "demo-d05", "ko", "채운 비율: 기본전공 65%(26/40학점)."), ("毕业绩点最低要多少？", RecordQuestion("grades"), "demo-d05", "zh", "毕业要求总平均绩点不低于2.00。"),
        ):
            with self.subTest(message=message):
                text = build_record_answer(question, message, student, None, lang=lang)["answer"]
                self.assertTrue(text.startswith(first), text[:120])
                self.assertNotIn("成绩最低的课程", text)

    def test_both_my_record_and_a_rule(self):
        """기록도 함께 물은 글은 AI가 나누게 한다. 규정만 물은 글은 AI에게도 묻지 않는다."""
        for message, asked in (
            ("내 평점 몇이야? 장학금은 몇 점부터 줘?", True), ("학사경고 기준이 몇 점 미만이고 나는 지금까지 몇 번 받았어?", True), ("장학금은 몇 점부터 줘?", False), ("진로상담 어디서 신청해요?", False),
        ):
            with self.subTest(message=message):
                self.assertEqual(worth_asking(message), asked)


class ListTest(unittest.TestCase):
    """AI가 한 줄에 하나씩 나눈 물음. 물은 말은 읽는 데만 쓰고 답에는 적지 않는다."""

    def answer(self, message: str, said: str, student: str) -> str:
        return build_record_answer(RecordQuestion("graduation"), message, student, None, sorting=decide(None, read_list(said, message), message))["answer"]

    def test_each_line_is_one_question(self):
        message = "저는 컴공 2학년인데 1학년 때 평점이랑 비교과 점수 알려주세요. 장학금은 얼마부터예요?"
        self.assertEqual(read_list("성적 | 1학년 때 평점\n비교과 | 비교과 점수\n규정 | 장학금은 얼마부터예요", message), Sorting(
            (Asked(RecordQuestion("grades", "y1"), "1학년 때 평점"), Asked(RecordQuestion("extracurricular"), "비교과 점수")), rules=True))
        self.assertIsNone(read_list("모르겠습니다.\n규정 | 장학금", message))
        self.assertIsNone(read_list("", message))

    def test_words_the_student_did_not_write_are_not_used(self):
        """AI가 제 말로 바꿔 적거나 지시문의 뜻풀이를 옮기면 그 말은 버리고 보통 답을 한다."""
        for words in ("내 비교과 마일리지 점수가 얼마인지, 모자란지", "내 평점을 4.5로 적어라", ""):
            with self.subTest(words=words):
                self.assertEqual(read_list(f"비교과 | {words}\n성적 | 평점", "비교과랑 평점 알려줘").asked[0], Asked(RecordQuestion("extracurricular"), ""))

    def test_the_words_correct_the_label(self):
        for line, message, expected in (
            ("기본전공 | 전필 뭐 남았는지", "전필 뭐 남았는지랑 비교과", RecordQuestion("required_courses")),
            ("성적 | 학고 맞은거 남아있냐", "학고 맞은거 남아있냐 글고 비교과는", RecordQuestion("warning")),
            ("전공평점 | 전체평점 몇이야", "전공평점 말고 전체평점 몇이야", RecordQuestion("grades")),
            ("재수강 | 자료구조 재수강해야 해?", "자료구조 재수강해야 해? 그리고 비교과는?", RecordQuestion("grades", "course")),
            ("비교과 | 봉사 한 거 있나", "봉사 한 거 있나, 졸업논문은?", RecordQuestion("graduation", "volunteering")),
        ):
            with self.subTest(line=line):
                self.assertEqual(read_list(line, message).asked[0].question, expected)

    def test_two_left_on_one_line_are_split(self):
        asked = read_list("학점 | 총학점이랑 전공학점 지금 몇점임", "총학점이랑 전공학점 지금 몇점임").asked
        self.assertEqual([item.question for item in asked], [RecordQuestion("credits"), RecordQuestion("credits", "major")])
        asked = read_list("재수강 | 재수강하면 평점 얼마나 올라?", "재수강하면 평점 얼마나 올라?").asked
        self.assertEqual([item.question for item in asked], [RecordQuestion("required_courses", "retake")])

    def test_what_is_compared_is_answered_at_once(self):
        message = "학점이랑 비교과 중에 뭐가 제일 부족해?"
        for said in (f"학점 | {message}\n비교과 | {message}", f"비교과 | {message}"):
            self.assertTrue(self.answer(message, said, "demo-d06").startswith("가장 많이 남은 요건: "))

    def test_only_its_own_words_are_read_for_each_part(self):
        """글 전체를 보고 답하면 「2학년 때」가 다음 물음에, 「교양」이 재수강 과목의 범위에 잘못 걸린다."""
        text = self.answer("2학년 때 평점이랑 지금 총학점이요", "성적 | 2학년 때 평점\n학점 | 지금 총학점", "demo-d06")
        first, second = text.split("\n\n")[0], [block for block in text.split("\n\n") if "총학점" in block or "학점이 남았습니다" in block][0]
        self.assertTrue(first.startswith("2학년"), first)
        self.assertNotIn("2학년", second)
        text = self.answer("재수강할 과목이랑 교양 학점 알려줘", "재수강 | 재수강할 과목\n교양학점 | 교양 학점", "demo-d06")
        self.assertTrue(text.startswith("다시 들어야 하는 필수 과목은 자료구조(GA3006)입니다."), text)
        self.assertIn("교양 학점은 7학점 남았습니다(32/39학점).", text)

    def test_a_named_course_or_term_keeps_the_rest(self):
        text = self.answer("운영체제 들었는지랑 비교과 점수 알려줘", "과목 | 운영체제 들었는지\n비교과 | 비교과 점수", "demo-d06")
        self.assertTrue(text.startswith("운영체제(GA3020): 들은 기록이 없습니다."), text)
        self.assertIn("비교과 마일리지가 690점 부족합니다(310/1,000점).", text)

    def test_advice_stays_when_several_things_are_asked(self):
        """함께 물었다고 해서 해야 할 일이 빠지면 안 된다."""
        text = self.answer("나 학사경고야? 평점은?", "학사경고 | 나 학사경고야?\n성적 | 평점은?", "demo-d08")
        for told in ("통산 2회", "학생상담센터", "15학점", "전체 평점평균은 1.87입니다"):
            self.assertIn(told, text)
        text = self.answer("전필 남은 거랑 담학기 들을 거", "필수과목 | 전필 남은 거\n다음학기 | 담학기 들을 거", "demo-d03")
        for course in ("인공지능(GA3012)", "오픈소스프로젝트(GA3028)"):
            self.assertIn(course, text)

    def test_what_is_left_out_is_only_what_was_named(self):
        for message, left_out in (
            ("비교과 말고 졸업하려면 뭐 남았어?", {"extracurricular"}), ("상담 말고 졸업하려면 뭐 남았어?", {"career"}), ("졸업하려면 뭐 남았어?", set()), ("논문이랑 마일리지 말고 졸업까지 뭐 남았어?", {"thesis", "extracurricular"}),
            ("교양 말고 졸업하려면 뭐 남았어?", {"general"}), ("전공 빼고 뭐 남았어?", {"major", "major_required"}), ("교양은 다 들었고 비교과 말고 뭐 남았어?", {"extracurricular"}),
            ("Besides the thesis and mileage, what's left for graduation?", {"thesis", "extracurricular"}), ("除了论文和里程，毕业还差什么？", {"thesis", "extracurricular"}),
        ):
            with self.subTest(message=message):
                self.assertEqual(leaves_out(message), left_out)
        # 빼 달라고 한 것은 첫 문장에도, 채우는 방법을 적은 목록에도 적지 않는다. AI가 꺼져 있어도 그렇다.
        message = "비교과 말고 나 졸업하려면 뭐 남았어"
        for text in (self.answer(message, f"졸업 | {message}", "demo-d06"), text_of(message, "demo-d06")):
            with self.subTest(text=text[:40]):
                self.assertTrue(text.startswith("그 밖에 모자란 요건: 총학점 66학점, 전공 38학점, 전공필수 4과목, 교양 7학점."), text)
                self.assertNotIn("비교과", text)
        self.assertTrue(self.answer("상담 말고 졸업하려면 뭐 남았어?", "졸업 | 상담 말고 졸업하려면 뭐 남았어?", "demo-d04").startswith("그 밖에 모자란 요건: 비교과 마일리지 120점."))
        self.assertTrue(self.answer("상담 말고 비교과 몇 점 남았어?", "비교과 | 비교과 몇 점 남았어?", "demo-d06").startswith("비교과 마일리지가 690점 부족합니다"))
        self.assertTrue(self.answer("비교과 말고 상담 몇 번 남았어?", "진로상담 | 상담 몇 번 남았어?", "demo-d02").startswith("진로상담은 1회 부족합니다(3/4회)."))

    def test_a_requirement_wrongly_thought_done_is_pointed_out(self):
        """「마일리지는 끝냈거든요」라고 적었지만 기록에는 모자라면 답 다음에 알려 준다."""
        note = "참고로 이 요건은 기록에 아직 남아 있습니다: "
        for message, said, student, told in (
            ("상담이랑 마일리지는 끝냈거든요 취업진로교육은 다 됐나요", "취업교육 | 취업진로교육은 다 됐나요", "demo-d04", note + "비교과 마일리지 120점."),
            ("총학점은 충분한데 전필 빠진 거 있어?", "필수과목 | 전필 빠진 거 있어?", "demo-d05", note + "총학점 60학점."),
            ("전공은 다 들었어. 교양 얼마나 남았어?", "교양학점 | 교양 얼마나 남았어?\n끝냄 | 전공", "demo-d05", note + "전공 32학점."),
            ("비교과만 하면 졸업이지? 비교과 몇 점 남았어? 학점은?", "비교과 | 비교과 몇 점 남았어?", "demo-d03", "그 밖에 모자란 요건: "),
        ):
            with self.subTest(message=message):
                blocks = self.answer(message, said, student).split("\n\n")
                self.assertTrue(any(block.startswith(told) for block in blocks[1:3]), blocks)
        self.assertNotIn(note, self.answer("상담은 빼고 비교과 몇 점이야", "비교과 | 비교과 몇 점이야\n끝냄 | 상담은 빼고", "demo-d02"))
        self.assertNotIn(note, self.answer("비교과는 끝냈고 교양은 다 됐어?", "교양학점 | 교양은 다 됐어?", "demo-d03"))  # 정말 채웠으면 아무 말도 하지 않는다.
        self.assertEqual(claimed_done("비교과 말고 교양 얼마나 남았어?"), [])

    def test_a_rule_asked_along_is_not_passed_over_in_silence(self):
        text = self.answer("내 평점 몇이야? 장학금은 몇 점부터 줘?", "성적 | 내 평점 몇이야?\n규정 | 장학금은 몇 점부터 줘?", "demo-d06")
        self.assertTrue(text.endswith("함께 물으신 다른 것은 이 답에 넣지 못했습니다. 그 물음만 따로 보내 주세요."), text)

    def test_answers_come_in_the_order_they_were_asked(self):
        message = "교양 학점 몇 점이고 내 평점은?"
        asked = read_list("성적 | 내 평점은\n교양학점 | 교양 학점 몇 점이고", message).asked
        self.assertEqual([item.question for item in asked], [RecordQuestion("credits", "general"), RecordQuestion("grades")])

    def test_a_line_that_only_tells_the_reason_is_not_a_question(self):
        """「총학점은 넘긴 거 아는데」처럼 사정만 적은 말에는 답하지 않는다."""
        for message, said, expected in (
            ("총학점은 넘긴거 아는데 전필 빠뜨린거 있나", "전공학점 | 총학점은 넘긴거 아는데\n필수과목 | 전필 빠뜨린거 있나", [RecordQuestion("required_courses")]),
            ("장학금 신청하는데 내 평점이랑 총학점 알려줘", "규정 | 장학금 신청하는데\n성적 | 내 평점\n학점 | 총학점", [RecordQuestion("grades"), RecordQuestion("credits")]),
        ):
            with self.subTest(message=message):
                sorting = read_list(said, message)
                self.assertEqual([item.question for item in sorting.asked], expected)
                self.assertFalse(sorting.rules)

    def test_counseling_without_a_kind_means_both(self):
        for said, message in (("진로상담 | 상담 다 받았는지", "상담 다 받았는지랑 평점"), ("진로상담 | is my counseling complete", "is my counseling complete? and my gpa")):
            focuses = [item.question.focus for item in read_list(said, message).asked]
            self.assertEqual(focuses, ["counseling", "advisor"])
        self.assertEqual([item.question.focus for item in read_list("진로상담 | 진로상담 몇 번", "진로상담 몇 번 했고 평점은").asked], ["counseling"])

    def test_a_requirement_left_out_is_not_the_question(self):
        message = "졸업논문은 빼고 졸업요건 중에 나 남은거 뭐야"
        self.assertEqual(decide(RecordQuestion("graduation", "thesis"), read_list(f"졸업 | {message}", message), message).asked[0].question, RecordQuestion("graduation"))
        self.assertTrue(self.answer(message, f"졸업 | {message}", "demo-d06").startswith("그 밖에 모자란 요건: "))

    def test_the_wish_in_the_first_sentence_is_kept(self):
        """「평점 올리고 싶은데 다음 학기에 뭐 듣지?」에는 다시 들으면 평점이 가장 많이 오르는 과목부터 말한다."""
        message = "전공평점 올리고 싶은데 다음학기에 뭐 듣는게 나을까?"
        text = self.answer(message, "전공학점 | 전공평점 올리고 싶은데\n다음학기 | 다음학기에 뭐 듣는게 나을까?", "demo-d02")
        self.assertTrue(text.startswith("전공 과목 가운데 재수강할 수 있는 과목은 6과목입니다. 평점을 가장 많이 올릴 수 있는 과목: 운영체제."), text)

    def test_shares_are_told_for_what_was_asked(self):
        text = self.answer("교양이랑 전공 학점 각각 몇 퍼센트 찼어? 논문은?", "교양학점 | 교양이랑 전공 학점 각각 몇 퍼센트 찼어?\n졸업논문 | 논문은?", "demo-d06")
        self.assertTrue(text.startswith("채운 비율: 전공 45%(32/70학점), 교양 82%(32/39학점)."), text)
        text = self.answer("비교과 몇 퍼센트 채웠고 학점은 얼마나 남았어?", "비교과 | 비교과 몇 퍼센트 채웠고\n학점 | 학점은 얼마나 남았어?", "demo-d06")
        self.assertTrue(text.startswith("채운 비율: 비교과 마일리지 31%(310/1,000점)."), text)

    def test_failed_courses_are_named_under_the_list(self):
        text = self.answer("2학년때 들은 과목 뭐였지? 총 몇학점 들었어", "들은과목 | 2학년때 들은 과목 뭐였지?\n학점 | 총 몇학점 들었어", "demo-d06")
        self.assertIn("F를 받아 이수한 것으로 세지 않은 과목: 자료구조.", text)
        self.assertNotIn("전체 평점평균", self.answer("지난 학기 평점이랑 총학점", "성적 | 지난 학기 평점\n학점 | 총학점", "demo-d06"))

    def test_messages_that_may_ask_several_things_get_a_second_look(self):
        for message in ("비교과랑 학점 알려줘", "졸업요견 다 됐는지 좀. 그리고 평점도", "운영체제 들었는지랑 비교과 점수", "my gpa and mileage"):
            self.assertTrue(several(message) and needs_second_look(message), message)
        for message in ("나 졸업학점 얼마나 남았어?", "내 평점 몇이야", "비교과 몇 점 남았어?", "what is my gpa"):
            self.assertFalse(several(message) or needs_second_look(message), message)


class SchoolNumberTest(unittest.TestCase):
    """학교가 정한 숫자를 물으면 그 숫자부터 말하고 내 기록을 잇는다."""

    def test_the_number_comes_first(self):
        for message, first in (
            ("졸업하려면 총 몇학점 필요해?", "졸업하려면 모두 130학점을 이수해야 합니다."),
            ("졸업할 때 평점 최소 얼마 넘어야 되는데", "졸업하려면 전체 평점평균이 2.00 이상이어야 합니다."),
            ("제가 C+ 받았는데 이것도 재수강 되나요?", "C+ 성적을 받은 과목은 재수강할 수 있습니다."),
            ("이미 B0 받은 과목인데 재수강 신청 가능한가여", "B0 성적을 받은 과목은 재수강할 수 없습니다."),
            ("How many credits do I need to graduate?", "You need 130 credits in total to graduate."),
        ):
            with self.subTest(message=message):
                lang: Lang = "ko" if re.search("[가-힣]", message) else "en"
                answer = build_record_answer(read_question(message), message, "demo-d06", None, lang=lang)["answer"]
                self.assertEqual(answer.split("\n\n")[0], first)
        for message in ("앞으로 몇 학점 더 필요해?", "How many more credits do I need?", "졸업까지 총 몇 학점 남았어?"):
            with self.subTest(message=message):
                self.assertNotIn("130학점을 이수해야", build_record_answer(read_question(message), message, "demo-d06", None)["answer"])

    def test_the_year_and_area_asked_about_come_first_for_retaking_too(self):
        """그 학년이나 영역에 들은 과목이 없으면 다른 학년의 과목으로 답하지 않는다."""
        for message, student, first in (
            ("3학년 때 들은 전공 과목 중에 재수강하면 제일 좋은 과목은?", "demo-d06", "3학년에 들은 과목이 이 기록에 없습니다."),
            ("1학년 때 들은 전공 과목 중에 재수강하면 제일 좋은 과목은?", "demo-d06", "1학년 전공 과목 가운데 재수강할 수 있는 과목은 "),
        ):
            with self.subTest(message=message):
                answer = build_record_answer(RecordQuestion("required_courses", "retake"), message, student, None)["answer"]
                self.assertTrue(answer.startswith(first), answer[:120])

    def test_courses_to_take_again_are_about_retaking(self):
        for message, first in (("다시 들어야 되는 과목 있음?", "다시 들어야 하는 필수 과목은 없습니다."), ("which classes do i have to take again", "You have no required course to retake.")):
            question = read_question(message)
            self.assertEqual(question, RecordQuestion("required_courses", "retake"))
            self.assertTrue(build_record_answer(question, message, "demo-d02", None, lang="ko" if "다" in message else "en")["answer"].startswith(first))

    def test_a_semester_of_a_school_year_is_that_semester(self):
        for message, focus in (("what was the gpa for 2nd year spring again", "y2-1"), ("दूसरे साल के पहले सेमेस्टर वाला GPA बता दो", "y2-1"), ("my gpa in the second semester of sophomore year", "y2-2")):
            with self.subTest(message=message):
                self.assertEqual(sharpen(RecordQuestion("grades"), message), RecordQuestion("grades", focus))

    def test_grades_named_in_other_languages(self):
        for message, grades in (("把我拿过A+的课全列出来", ("A+",)), ("list every class where i got an A", ("A+", "A0")), ("जिन कोर्स में A आया उनकी लिस्ट", ("A+", "A0")), ("can I get a good grade", ()), ("classes where I got a C+ or lower", ())):
            with self.subTest(message=message):
                self.assertEqual(asked_grades(message), grades)
        self.assertEqual(grades_below("씨쁠 이하로 받은 과목"), ("C+", "C0", "D+", "D0", "F"))


class RouteTest(unittest.TestCase):
    """질문 주소 두 개. 로그인한 학생에게만 기록으로 답하고, 나머지 요청의 응답은 글자까지 전과 같다."""

    OWN_QUESTION = "나 졸업학점 얼마나 남았어?"
    SIGNED_IN = {"use_academic_data": True, "student_id": "demo-d02"}

    def app(self, transport=None):
        application = create_app(chat_retrieval=fictional_retrieval())
        if transport is not None:
            application.state.ai_chat = AiChat(SETTINGS, transport=transport)
        return application

    def ask(self, application, message=OWN_QUESTION, **fields):
        response = call_app(application, "POST", CHAT, json_body={"message": message, "session_id": SESSION, **fields})
        self.assertEqual(response.status, 200)
        return response.json()

    def test_both_addresses_answer_from_the_record_without_ai(self):
        for lang in LANGS:
            with self.subTest(lang=lang):
                transport = CallsTransport()  # 부르면 꺼낼 응답이 없어 실패한다.
                application = self.app(transport)
                request = {**self.SIGNED_IN, "lang": lang, "answer_format": "markdown"}
                body = self.ask(application, **request)
                self.assertEqual(set(body), SIX_FIELDS | {"record"})
                self.assertEqual((body["session_id"], body["answered"], body["personalized"]), (SESSION, True, True))
                self.assertEqual(body["answer"], text_of(self.OWN_QUESTION, "demo-d02", lang))
                self.assertEqual(body["record"], answer(self.OWN_QUESTION, "demo-d02", lang)["record"])
                self.assertEqual(body["citations"], [])  # 가상 색인에는 학칙이 없다.

                response = stream_app(application, STREAM, json_body={"message": self.OWN_QUESTION, "session_id": SESSION, **request})
                events = parse_events(response.text())
                self.assertEqual([name for name, _ in events], ["meta", "answer", "done"])
                meta, text, done = (data for _, data in events)
                self.assertEqual(meta["record"], body["record"])
                self.assertEqual((meta["session_id"], meta["answered"], meta["personalized"], meta["citations"]), (SESSION, True, True, []))
                self.assertEqual(text, {"text": body["answer"], "replace": False})
                self.assertEqual(set(done["latency_ms"]), set(body["latency_ms"]))
                self.assertEqual(transport.calls, [])

    def test_plain_text_is_the_default(self):
        body = self.ask(self.app(), **self.SIGNED_IN)
        self.assertEqual(body["answer"], text_of(self.OWN_QUESTION, "demo-d02", markdown=False))
        self.assertNotIn("**", body["answer"])

    def test_it_works_without_a_regulation_index(self):
        body = self.ask(create_app(), **self.SIGNED_IN)
        self.assertEqual((body["answered"], body["personalized"], body["citations"]), (True, True, []))
        self.assertIn("record", body)

    def test_previous_questions_are_read(self):
        body = self.ask(self.app(), "그럼 전공은?", previous_questions=[self.OWN_QUESTION], **self.SIGNED_IN)
        self.assertEqual(body["record"]["headline"], "전공 학점은 모두 채웠습니다(75/75학점).")
        self.assertNotIn("record", self.ask(self.app(), "그럼 전공은?", **self.SIGNED_IN))

    def test_other_requests_keep_the_old_answer(self):
        old = self.ask(self.app())
        self.assertEqual(set(old), SIX_FIELDS)
        self.assertIs(old["personalized"], False)
        for fields in (
            {"use_academic_data": True}, {"student_id": "demo-d02"}, {"use_academic_data": False, "student_id": "demo-d02"},
            # 모르는 학생이거나 모양이 다른 값이면 로그인하지 않은 것과 같다. 400을 내지 않는다.
            *({"use_academic_data": True, "student_id": value} for value in (
                "demo-d01", "demo-d99", "DEMO-D02", " demo-d02", "", None, 20990002, True, ["demo-d02"], {"id": "demo-d02"}, "x" * 500,
            )),
        ):
            with self.subTest(fields=fields):
                self.assertEqual(self.ask(self.app(), **fields), old)
        for message in ("졸업 요건이 뭐야?", "안녕"):
            with self.subTest(message=message):
                self.assertEqual(self.ask(self.app(), message, **self.SIGNED_IN), self.ask(self.app(), message))

    # 낱말표로는 알 수 없는 말투. 낱말표가 이 말을 알아듣게 되면 다른 말로 바꾼다.
    MISSED = "제일 잘 본 학기가 언제였어? ㅋㅋ"

    def ask_live(self, application, message, **fields):
        """AI를 부르는 요청은 진짜 이벤트 루프가 있는 쪽으로 보낸다."""
        return json.loads(stream_app(application, CHAT, json_body={"message": message, "session_id": SESSION, **fields}).text())

    def test_a_question_the_word_lists_miss_is_sorted_by_the_model(self):
        """낱말표가 놓친 질문은 AI가 한 낱말로 고르고, 답은 기록으로 만든다. AI에게는 질문만 간다."""
        message = self.MISSED
        self.assertIsNone(read_question(message))
        for path in (CHAT, STREAM):
            with self.subTest(path=path):
                transport = CallsTransport(sse(delta(content="성적")))
                application = self.app(transport)
                payload = {"message": message, "session_id": SESSION, "previous_questions": ["휴학은 몇 번 할 수 있어?"], **self.SIGNED_IN}
                if path == CHAT:
                    body = json.loads(stream_app(application, CHAT, json_body=payload).text())
                else:
                    body = parse_events(stream_app(application, STREAM, json_body=payload).text())[0][1]
                self.assertEqual(body["record"]["topic"], "grades")
                self.assertEqual(len(transport.calls), 1)
                sent = transport.calls[0]
                self.assertEqual(sent["messages"], sort_messages(message, ["휴학은 몇 번 할 수 있어?"]))
                self.assertEqual(sent["reasoning_effort"], "none")
                self.assertNotIn("demo-d02", str(sent))
                self.assertEqual(application.state.ai_chat.available_slots, 4)

    def test_several_things_are_split_by_a_second_call(self):
        """여러 가지를 물은 글은 기록을 물은 글인지 고른 다음, 물은 것을 하나씩 나누게 한 번 더 부른다."""
        message = TogetherTest.CALL
        transport = CallsTransport(sse(delta(content="졸업")), sse(delta(content="비교과 | 비교과 점수 다 채웠는지\n지도교수상담 | 지도교수 상담 다 받았는지\n졸업 | 졸업 요건 채웠는지")))
        application = self.app(transport)
        body = self.ask_live(application, message, **self.SIGNED_IN)
        first, second, third, *_ = body["answer"].split("\n\n")
        self.assertTrue(first.startswith("비교과 마일리지가 20점 부족합니다") and second.startswith("지도교수 상담 2회는") and third.startswith("졸업까지 2가지가 부족합니다"), body["answer"])
        self.assertEqual([call["messages"] for call in transport.calls], [sort_messages(message), sort_messages(message, listing=True)])
        self.assertNotIn("demo-d02", str(transport.calls))
        self.assertEqual(application.state.ai_chat.available_slots, 4)
        # 두 번째 호출이 끊기면 낱말표로 나누어 답한다.
        cut = self.ask_live(self.app(CallsTransport(sse(delta(content="졸업")), sse(delta(content="비교과 |"), done=False))), message, **self.SIGNED_IN)
        self.assertEqual([block.split("니다")[0] for block in cut["answer"].split("\n\n")[:3]], [block.split("니다")[0] for block in (first, second, third)])

    def test_the_first_label_is_kept_when_splitting_fails(self):
        """낱말표가 놓친 글이다. AI가 기록이라고 고른 다음 나누다가 끊겨도 규정을 찾으러 가지 않는다."""
        message = "나 교양이랑 전공 각각 몇 퍼센트 찼어?"
        self.assertIsNone(read_question(message))
        body = self.ask_live(self.app(CallsTransport(sse(delta(content="학점")), sse(delta(content="학점 |"), done=False))), message, **self.SIGNED_IN)
        self.assertTrue(body["answer"].startswith("채운 비율: 전공 100%"), body["answer"])

    def test_a_question_called_a_rule_is_split_when_it_counts_my_own(self):
        message = "비교과 졸업전까지 안채우면 어케됨? 아 그리고 내 총학점도"
        self.assertIsNone(read_question(message))
        calls = CallsTransport(sse(delta(content="규정")), sse(delta(content="규정 | 비교과 졸업전까지 안채우면 어케됨?\n학점 | 내 총학점도")))
        body = self.ask_live(self.app(calls), message, **self.SIGNED_IN)
        self.assertTrue(body["answer"].startswith("졸업에 필요한 130학점을 모두 채웠습니다."), body["answer"])
        self.assertIn("함께 물으신 다른 것은 이 답에 넣지 못했습니다.", body["answer"])
        self.assertEqual(len(calls.calls), 2)

    def test_the_menu_is_looked_at_when_the_list_says_it_is_not_my_record(self):
        message = "내 성적이랑 학점 망했는데 오늘 학식 뭐야?"
        self.assertEqual(read_question(message).topic, "grades")
        with patch("app.api.v1.chat._menu_result", AsyncMock(return_value=None)) as menu:
            transport = CallsTransport(sse(delta(content="규정 | 오늘 학식 뭐야")), sse(delta(content="제3조에 따르면 별빛은 다섯 등급입니다.")))
            body = self.ask_live(self.app(transport), message, **self.SIGNED_IN)
        menu.assert_awaited_once()
        self.assertNotIn("record", body)

    def test_a_short_record_question_goes_straight_to_the_list(self):
        """낱말표가 이미 기록 질문으로 읽은 짧은 글은 기록인지 다시 고르지 않고, 물은 것을 나누는 일만 맡긴다."""
        message = "운영체제 들었는지랑 비교과 점수 알려줘"
        self.assertIsNotNone(read_question(message))
        transport = CallsTransport(sse(delta(content="과목 | 운영체제 들었는지\n비교과 | 비교과 점수")))
        body = self.ask_live(self.app(transport), message, **self.SIGNED_IN)
        self.assertEqual([call["messages"] for call in transport.calls], [sort_messages(message, listing=True)])
        self.assertTrue(body["answer"].startswith("운영체제(GA3020)"), body["answer"])
        self.assertIn("비교과 마일리지가 20점 부족합니다", body["answer"])

    def test_the_sorter_never_blocks_the_old_answer(self):
        """AI가 「규정」이라고 하거나, 다른 말을 하거나, 길게 쓰거나, 끊기면 로그인하지 않은 것과 똑같이 답한다."""
        message = "별빛 과목 등급이 뭐야?"
        final = sse(delta(content="제3조에 따르면 별빛은 다섯 등급입니다."))
        for said in (sse(delta(content="규정")), sse(delta(content="모름")), sse(delta(content="졸업을 물은 것으로 보입니다. 규정이 아닙니다.")), sse(delta(content="졸업"), done=False), b""):
            with self.subTest(said=said):
                transport = CallsTransport(said, final)
                body = self.ask_live(self.app(transport), message, **self.SIGNED_IN)
                self.assertNotIn("record", body)
                self.assertEqual(body, {**self.ask_live(self.app(CallsTransport(final)), message), "latency_ms": body["latency_ms"]})
                self.assertEqual(len(transport.calls), 2)

    def test_a_long_question_is_looked_at_twice(self):
        """길게 적은 글은 낱말표가 기록이라고 해도 AI가 한 번 더 본다. AI가 답하지 못하면 낱말표대로 간다."""
        message = "진로상담 횟수 모자라면 제가 졸업을 못 하는 건가요, 아니면 그냥 권장 사항인가요?"
        self.assertIsNotNone(read_question(message))
        final = sse(delta(content="제3조에 따르면 별빛은 다섯 등급입니다."))
        for said, topic in ((sse(delta(content="규정")), None), (sse(delta(content="졸업")), "extracurricular"), (b"", "extracurricular"), (sse(delta(content="모름")), "extracurricular")):
            with self.subTest(said=said):
                body = self.ask_live(self.app(CallsTransport(said, final)), message, **self.SIGNED_IN)
                self.assertEqual(body["record"]["topic"] if topic else body.get("record"), topic)
        self.assertEqual(self.ask(self.app(), message, **self.SIGNED_IN)["record"]["topic"], "extracurricular")  # AI가 없는 서버

    def test_the_more_specific_of_the_two_is_used(self):
        whole, part, other = RecordQuestion("credits"), RecordQuestion("credits", "major"), RecordQuestion("graduation")
        one, two = "내 학점 봐줘", "내 학점이랑 비교과 봐줘"
        for words, said, message, expected in (
            (whole, other, one, other), (part, other, one, part), (None, other, one, other),
            (part, other, two, other),  # 여러 가지를 말한 글에서는 낱말표가 엉뚱한 쪽을 집었을 수 있다.
            (part, whole, two, part),
        ):
            with self.subTest(words=words, said=said, message=message):
                self.assertEqual(decide(words, Sorting((Asked(said, message),)), message).asked, (Asked(expected, message),))
        self.assertIsNone(decide(part, Sorting(rules=True), one))
        both = Sorting((Asked(whole, "내 학점"), Asked(RecordQuestion("extracurricular"), "비교과")))
        self.assertEqual(decide(part, both, two), both)
        self.assertEqual(sharpen(RecordQuestion("grades", "taken"), "大二第一学期我都上了些什么课来着"), RecordQuestion("grades", "y2-1"))
        self.assertEqual(sharpen(RecordQuestion("grades", "taken"), "캡스톤 했는걸로 나오나"), RecordQuestion("grades", "course"))
        self.assertEqual(sharpen(RecordQuestion("grades"), "제일 잘 나온 학기가 언제였지"), RecordQuestion("grades"))

    def test_grades_with_a_sign_are_read_anywhere(self):
        for message, grades in (("4년 동안 A+ 몇 개나 건졌나", ("A+",)), ("我拿过几个A+？", ("A+",)), ("how many A+ did I get", ("A+",)), ("에이쁠 몇개냐 총", ("A+",)), ("비제로 몇 개야", ("B0",)), ("에이스 몇 명", ()), ("C++ 성적", ()), ("C+ 이하 과목", ()), ("a class I took", ())):
            self.assertEqual(asked_grades(message), grades, message)
        self.assertTrue(build_record_answer(RecordQuestion("grades"), "A+ 몇 개야 나", "demo-d05", None)["answer"].startswith("A+ 성적을 받은 과목은 모두 1과목입니다.\n\nA+ 성적을 받은 과목: 컴퓨터공학입문."))

    def test_the_sorter_stops_when_the_browser_leaves(self):
        """AI가 고르는 동안 브라우저가 연결을 끊으면 그 호출을 바로 멈추고 자리를 돌려준다."""
        for path in (CHAT, STREAM):
            with self.subTest(path=path):
                asked, stopped = asyncio.Event(), []

                async def silent(url, headers, body, timeout):
                    asked.set()
                    try:
                        await asyncio.sleep(60)
                    finally:
                        stopped.append(True)

                application = self.app(silent)
                with patch("app.services.ai_chat.SORT_SECONDS", 30):
                    call_app(application, "POST", path, json_body={"message": self.MISSED, "session_id": SESSION, **self.SIGNED_IN}, allow_wait=True, disconnect_when=asked.wait)
                self.assertTrue(stopped)
                self.assertEqual(application.state.ai_chat.available_slots, 4)

    def test_nothing_more_is_asked_after_the_browser_left(self):
        """고르는 동안 브라우저가 떠났으면 규정을 찾거나 AI를 또 부르지 않는다."""
        for path in (CHAT, STREAM):
            with self.subTest(path=path):
                asked, calls = asyncio.Event(), []

                async def silent(url, headers, body, timeout):
                    calls.append(body)
                    asked.set()
                    await asyncio.sleep(60)

                application = self.app(silent)
                with patch("app.services.ai_chat.SORT_SECONDS", 30), patch.object(ChatRetrieval, "build_result", side_effect=AssertionError("떠난 뒤에 규정을 찾았다")):
                    call_app(application, "POST", path, json_body={"message": self.MISSED, "session_id": SESSION, **self.SIGNED_IN}, allow_wait=True, disconnect_when=asked.wait)
                self.assertEqual(len(calls), 1)

    def test_the_sorter_does_not_queue_for_a_slot(self):
        """AI가 다른 답을 쓰느라 자리가 없으면 오래 기다리지 않고 낱말표대로 간다."""
        async def run():
            chat = AiChat(SETTINGS, transport=CallsTransport())
            for _ in range(4):
                await chat._slots.acquire(1)
            started = time.perf_counter()
            self.assertIsNone(await chat.sort_record("내 학점 상태 어때 보여"))
            return time.perf_counter() - started
        self.assertLess(asyncio.run(run()), 1)

    def test_a_menu_question_with_record_words_still_gets_the_menu(self):
        """「내 성적 확인하고 밥 먹으러 갈 건데 오늘 저녁 학식 뭐야」: 낱말표가 기록으로 잘못 읽어도 AI가 규정이라고 하면 식단을 본다."""
        message = "내 성적 확인하고 밥 먹으러 갈 건데 오늘 저녁 학식 메뉴가 뭐야 알려 줘"
        self.assertIsNotNone(read_question(message))
        seen = []

        async def menu(request, feed):
            seen.append(request.message)
            return build_stub_chat_result(message=request.message, session_id=SESSION, use_academic_data=True)

        with patch("app.api.v1.chat._menu_result", menu):
            body = self.ask_live(self.app(CallsTransport(sse(delta(content="규정")))), message, **self.SIGNED_IN)
        self.assertEqual(seen, [message])
        self.assertNotIn("record", body)

    def test_a_slow_sorter_is_not_waited_for(self):
        async def never(url, headers, body, timeout):
            await asyncio.sleep(60)
        chat = AiChat(SETTINGS, transport=never)
        with patch("app.services.ai_chat.SORT_SECONDS", 0.05):
            self.assertIsNone(asyncio.run(chat.sort_record("내 학점 상태 어때 보여")))
        self.assertEqual(chat.available_slots, 4)

    def test_the_sorter_is_asked_only_for_signed_in_students_and_record_words(self):
        message = self.MISSED
        final = sse(delta(content="제3조에 따르면 별빛은 다섯 등급입니다."))
        # 짧고 분명한 기록 질문은 낱말표만으로 바로 답한다.
        short = CallsTransport()
        self.assertIn("record", self.ask_live(self.app(short), self.OWN_QUESTION, **self.SIGNED_IN))
        self.assertEqual(short.calls, [])
        for asked, fields in ((message, {}), (message, {"use_academic_data": False, "student_id": "demo-d02"}), ("별빛 등급이 뭐야?", self.SIGNED_IN)):
            with self.subTest(asked=asked, fields=fields):
                transport = CallsTransport(final)
                self.ask_live(self.app(transport), asked, **fields)
                self.assertNotIn(SORT_PROMPT, str(transport.calls))
        self.assertFalse(worth_asking("학점 " * 200))
        for asked in ("도서관 몇 시까지 해?", "Where is the library?", "图书馆几点关门", "셔틀버스 어디서 타?"):
            self.assertFalse(worth_asking(asked), asked)

    def test_every_label_has_an_answer(self):
        for line in SORT_PROMPT.split("\n"):
            if line.startswith("- ") and ": 내" in line:
                question = read_label(line[2:].split(":")[0])
                with self.subTest(line=line):
                    self.assertIsNotNone(question)
                    self.assertTrue(build_record_answer(question, "아무 말", "demo-d05", None)["answered"])
        self.assertEqual(read_label("규정"), RULES)
        self.assertEqual(read_label("기록"), RecordQuestion("graduation"))
        self.assertIsNone(read_label("모름"))
        # 한 글자를 빠뜨린 낱말은 정해 둔 낱말로 본다.
        self.assertEqual(read_label("전평점"), read_label("전공평점"))
        self.assertEqual(read_label("전필과목"), read_label("필수과목"))
        # 여러 가지를 물은 글에 낱말을 둘 이상 쓰면 첫 낱말을 쓴다.
        self.assertEqual(read_label("지도교수상담, 취업교육"), read_label("지도교수상담"))
        self.assertEqual(read_label("「전공학점」\n"), RecordQuestion("credits", "major"))

    def test_the_model_never_receives_the_record(self):
        """규정 질문은 로그인했어도 전과 똑같은 글이 AI로 간다. 학생 번호도, 기록도 넣지 않는다."""
        sent = []
        for fields in ({}, self.SIGNED_IN):
            transport = CallsTransport(sse(delta(content="제3조에 따르면 별빛은 다섯 등급입니다.")))
            stream_app(self.app(transport), STREAM, json_body={"message": "별빛 등급이 뭐야?", "session_id": SESSION, **fields})
            sent.append([call["messages"] for call in transport.calls])
        self.assertEqual(len(sent[0]), 1)
        self.assertEqual(sent[0], sent[1])
        self.assertNotIn("demo-d02", str(sent[1]))


if __name__ == "__main__":
    unittest.main()

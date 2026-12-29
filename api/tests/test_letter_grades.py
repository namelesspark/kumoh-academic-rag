"""성적 등급을 견주는 파일(`app/services/letter_grades.py`)을 네트워크 없이 확인한다.

규정은 지어낸 것이다. 질문에서 등급을 알맞게 읽는지, 조문의 조건을 풀어 적는지, 그 결과가 AI에 보내는 글과 검색에
제대로 들어가는지, 해당하지 않는 질문이 받는 글은 한 글자도 바뀌지 않는지 본다.
"""

import re
import time
import unittest
from datetime import date
from unittest import mock

from api.regulation_app import build_regulations_retrieval
from api.tests.asgi_harness import run_without_sockets
from api.tests.test_ai_chat import RESULT, SETTINGS, CallsTransport, FakeTransport, answer_text, delta, sse
from api.tests.test_applies_to import NOTED_BADGE, TRAINING, citation

from app.services import ai_chat, applies_to, letter_grades
from app.services.ai_chat import AiChat, build_messages, is_open_case
from app.services.chat_relevance import search_query
from app.services.course_diagnosis import GRADE_POINTS
from app.services.letter_grades import GRADES, compare, keep_retake, retake_terms


# 재수강 조건이 규정과 다르다(B0 이하, B0까지). 조문에서 읽지 않고 외워서 답하면 드러난다.
WHO = "제3조(달빛 과목) ① 별지기는 보름에 신청한다.\n② 종전 성적이 B0 등급 이하인 달빛 과목만 재수강할 수 있다. <개정 2098.1.1.>"
WHO_SPELLED = WHO.replace("등급 이하인", "등급 이하(B0, C+, C0, D+, D0, F)인")
HIGHEST = "제4조(별빛 성적) ⑤ 재수강한 달빛 과목의 성적은 B등급을 초과할 수 없다. <개정 2098.1.1.>"
HIGHEST_SPELLED = HIGHEST.replace("초과할 수 없다", "초과할 수 없다(B0까지 받을 수 있고 A+, A0, B+는 받을 수 없다)")
# 등급이 있지만 재수강 조건이 아닌 조문
OTHER = "제5조(별빛 비율) A등급 이상은 40%를 초과할 수 없다. 추가시험은 B+ 등급 이하로 준다."


def found(*snippets, **extra):
    citations = [
        {**RESULT["citations"][0], "article_path": snippet.split(" ")[0] + " 달", "snippet": snippet} for snippet in snippets
    ]
    return {**RESULT, **extra, "citations": citations}


def user_text(result, message, **options):
    return build_messages(result, message, **options)[1]["content"]


def grades(question):
    """재수강을 묻는 말이 없는 토막도 읽어 볼 수 있게 끝에 붙인다."""
    return tuple(dict.fromkeys(grade for grade, _ in letter_grades._read(f"{question} 재수강 돼?")))


class ReadingGradesTests(unittest.TestCase):
    def test_order_of_grades_agrees_with_the_points(self):
        self.assertEqual(GRADES, tuple(sorted(GRADE_POINTS, key=GRADE_POINTS.get, reverse=True)))

    def test_grades_are_read_however_they_are_written(self):
        for question, expected in (
            ("D+ 받은 과목", ("D+",)), ("통계학A0받음", ("A0",)), ("b0인데다시들을수있나요", ("B0",)), ("Ｃ＋도", ("C+",)), ("교양 글쓰기 B0..", ("B0",)),
            ("씨쁠이랑 비제로 있는데", ("C+", "B0")), ("에이 제로인데, D플러스인데", ("A0", "D+")), ("시쁠 나왔고 성적이 D 플러스인 것도", ("C+", "D+")), ("디뿔, 비 쁠러스", ("D+", "B+")), ("디플, C쁠러스", ("D+", "C+")), ("에쁠 받은 전공", ("A+",)), ("회로디쁠인데", ("D+",)), ("전공에이뿔인데", ("A+",)),
            ("C0하고 F 받은 과목", ("C0", "F")), ("에프 맞으면", ("F",)), ("전공에프떴는데", ("F",)), ("D+/F 받은 과목", ("D+", "F")), ("F 반드시", ("F",)),
            ("C + 받은 과목", ("C+",)), ("D + 과목", ("D+",)), ("CO 받았는데", ("C0",)), ("DO인데", ("D0",)), ("DO", ("D0",)), ("BO 과목", ("B0",)), ("BO는", ("B0",)), ("성적표에 C°라고 돼 있는 과목", ("C0",)),
            ("got a C+ and a d0", ("C+", "D0")), ("got a D plus, had an A zero", ("D+", "A0")), ("I got a grade of D+", ("D+",)),
            ("数据结构考了个C+，物理是F，成绩是B加，D零", ("C+", "F", "B+", "D0")), ("मुझे डी प्लस मिला, F भी, सी ज़ीरो", ("D+", "F", "C0")),
        ):
            with self.subTest(question=question):
                self.assertEqual(grades(question), expected)

    def test_a_single_letter_is_read_only_beside_a_word_about_grades(self):
        for question, expected in (
            ("C 받았는데", ("C",)), ("C를 맞았는데", ("C",)), ("C밖에 못 받았는데", ("C",)), ("C 나왔는데", ("C",)), ("C 떴는데", ("C",)), ("C 뜬 과목", ("C",)), ("C 찍혔는데", ("C",)),
            ("교수님이 C 주셨는데", ("C",)), ("교수님이 C 주신 과목", ("C",)), ("C 줬는데", ("C",)), ("C 주나요", ("C",)), ("C 주는 과목", ("C",)), ("C 준 과목", ("C",)), ("C 나온 과목", ("C",)), ("C 나오면", ("C",)), ("C 나와서", ("C",)), ("C 나올 것 같은데", ("C",)), ("C 뜨면", ("C",)), ("A 안 나와서", ("A",)), ("성적이 A로 나왔는데", ("A",)), ("성적: D", ("D",)), ("점수는 D", ("D",)), ("등급 C", ("C",)), ("학점 C", ("C",)),
            ("B학점인데 D 뜬 과목은?", ("B", "D")), ("C 성적", ("C",)), ("C 등급", ("C",)), ("통계학이 C면 전공이라도", ("C",)), ("C인데", ("C",)), ("C라서", ("C",)), ("C라도", ("C",)), ("C였는데", ("C",)), ("C여도", ("C",)),
            ("D 이하만", ("D",)), ("B 이상은", ("B",)), ("B 미만만", ("B",)), ("B 초과는", ("B",)), ("C부터", ("C",)), ("C까지만", ("C",)), ("B 밑으로", ("B",)), ("C 아래", ("C",)), ("C 몇 개 있는데", ("C",)), ("C 하나 있는데", ("C",)), ("예전 C는 빼고", ("C",)), ("옛날 C은 빼고", ("C",)), ("기존 C가 있는데", ("C",)), ("원래 C도 있는데", ("C",)), ("원래 C이 있는데", ("C",)),
            ("에이 받은 거", ("A",)), ("비 받았는데", ("B",)), ("씨 학점", ("C",)), ("디 나온 과목", ("D",)), ("디 나왔는데", ("D",)), ("씨 나오면", ("C",)), ("씨 뜬 과목", ("C",)), ("디 떴는데", ("D",)),
            ("B랑 C 받은 거", ("B", "C")), ("B하고 C 받은 거", ("B", "C")), ("B와 C 성적", ("B", "C")), ("B나 C면", ("B", "C")), ("A, B/C 받은 과목", ("A", "B", "C")), ("A랑 B랑 C랑 D 받았는데", ("A", "B", "C", "D")), ("B랑 C+", ("B", "C+")), ("B랑 C0는", ("B", "C0")), ("C랑 D+도 되고 B랑 C 프로그래밍은", ("C", "D+")),
            ("D는 재수강 돼? 그럼 B도 다시 들을 수 있어?", ("D", "B")), ("C 재이수 돼?", ("C",)), ("C 다시 듣고 싶어", ("C",)), ("C도 또 들어도 돼?", ("C",)), ("C도 또 듣고 싶어", ("C",)),
            *((f"통계학은 돼{mark}C도", ("C",)) for mark in (". ", ", ", "? ", "! ", "고 그럼 ", "고 그러면 ", "고 혹시 ", "고 근데 ", "고 저 ", "고 나 ", "고 전 ")),
            ("I got a C and an A", ("C",)), ("got an A. my grade was a B", ("A", "B")), ("a C grade", ("C",)), ("received C, had D, with a B", ("C", "D", "B")), ("if I get a C", ("C",)), ("I have a C", ("C",)), ("my grade is C", ("C",)), ("grade C", ("C",)), ("a grade of C", ("C",)),
            ("我得了B，成绩是C", ("B", "C")), ("拿了D，考了个C", ("D", "C")), ("C等", ("C",)), ("मेरा B ग्रेड है, C मिला, D आया", ("B", "C", "D")), ("C मिली, D आई", ("C", "D")),
        ):
            with self.subTest(question=question):
                self.assertEqual(grades(question), expected)

    def test_other_letters_and_numbers_are_not_grades(self):
        for question in (
            *(f"성적 C{rest}" for rest in ("언어", " 프로그래밍", " 코딩", "동", "반", "형", "관", "조", "팀", "급", "#", "-1", "++", "AD", "1", " programming", " language", " class", " section", " building")),
            "C언어", "3학점 A과목", "3 학점 A과목", "A반", "MBA 받은 교수님 수업", "3D 뜬 과목", "TACO 받은", "레이저 B", "C0DE 수업", "B플랜", "B플랫폼", "B플레이", "1F 강의실", "F-4 비자", "알에프 회로", "에프엠 방송", "에프앤비", "C++", "C#", "AutoCAD+ 수업", "작년에 A반이었는데 B반에서", "F동 강의실 수업", "B01호 수업", "CO2 수업", "D-day 며칠 전에",
            "예전 A 교수님 수업", "기존 A과목을", "실험 B 준비물", "교육비 받은", "비 오는 날", "일반화학 B 대신 일반화학 A로", "학점 망해서 Plan B로", "비타민C의 화학", "대학영어 B", "일반화학 A는", "혹시 A 과목 대신 B 과목으로",
            "P/F 과목", "F4 비자인데", "준비 플러스", "수업에 플러스 되는", "디플로마", "에프터스쿨", "티에프 과목", "평점 2.3인데", "60점 받았는데", "4.5 만점에 2.0",
            "I had a C programming class", "Section B", "I have a D-2 visa", "Is there a grade limit?", "我是B班", "是B楼", "我的签证是D-2",
        ):
            with self.subTest(question=question):
                self.assertEqual(grades(question), ())
        self.assertEqual(letter_grades._read("재수강 A부터 Z까지 알려줘"), [])

    def test_a_very_long_question_is_read_at_once(self):
        # 등급마다 앞이나 뒤의 글을 끝까지 다시 읽으면 긴 질문에서 느려진다. 질문의 길이에는 제한이 없어서, 그런 질문 하나가 서버를 멈춘다.
        started = time.perf_counter()
        for text in ("재수강하면 A+ " * 5000, "retake D+ " * 5000, "다시 들으면 D+ " * 5000, "重修D+" * 10000, "재수강 D+ " + "A랑" * 10000, "재수강 " + "씨쁠 " * 10000):
            self.assertTrue(letter_grades.retake_terms(text))
            self.assertTrue(letter_grades.compare(["가상 과목은 종전 성적이 C+ 등급 이하이면 재수강할 수 있다."], text))
        self.assertLess(time.perf_counter() - started, 5)


class WhatIsAskedTests(unittest.TestCase):
    def test_questions_about_retaking(self):
        for question in (
            "재수강 돼?", "제수강 되나요?", "리수강 되나요?", "재이수 가능?", "재수깡 ㄱㄴ", "재수겅 돼?", "재수 되나요", "재수 돼?", "재수 가능?", "재수ㄱ?", "다시 들을 수 있어?", "다시 공부할 수 있습니까?", "다시 배울 수 있어요?", "다시 배우고 싶어요", "또 들어도 돼?", "다시 듣고 싶어", "한 번 더 수강", "다시 이수",
            "과목 다시 신청해도 돼?", "수업을 다시 신청", "강의 다시 신청", "두 번째 수강", "두번째 듣는 건데", "다시 꼭 들어야 돼?", "다시 굳이 들어야 돼?", "다시 안 들어도 돼?", "다시 한번 들을 수 있나요?", "다시 그 과목 들어도 돼?", "다시 같은 수업을 들어도 돼?", "또 이 강의 들을 수 있어?",
            "다시 못 들어요?", "과목 또 신청해도 돼?", "과목 새로 신청해도 돼?", "새로 들을 수 있나요?", "새로 들어도 돼?", "새로 듣고 싶어", "학점 세탁 돼?", "성적 세탁 돼?", "리테이크 되나", "리트라이 가능?",
            "can I retake it", "I retook it", "can I redo it", "re-enroll", "re-register", "repeat the class", "take it once more", "take it again", "took it again", "study the course again", "do it again", "enroll in it again", "register for it again", "sign up again",
            "能重修吗", "再选这门课", "重新上这门课", "可以再学吗", "重读", "दोबारा ले सकता हूँ", "दुबारा", "रीटेक", "री-टेक", "रिपीट", "फिर से",
        ):
            with self.subTest(question=question):
                self.assertTrue(letter_grades._read(f"D+, {question}"))
        for question in (
            "학점 인정돼?", "취소한 과목 다시 신청", "포기한 과목 다시 신청", "다시 들어가도 돼?", "다시 들어간 날", "다시 들어갈 때", "다시 들어갔는데", "다시 들어오면", "다시 들어온 날", "다시 들어올 때", "다시 들어왔는데", "새로 듣는 과목이야", "새로 들을 과목 골라 줘", "세탁실 어디야?", "우리수강 신청은?", "재수 없게 맞았어", "정정 신청", "can I drop it", "I got it again, what now?", "能退课吗", "退学后再入学",
        ):
            with self.subTest(question=question):
                self.assertEqual(letter_grades._read(f"D+, {question}"), [])

    def test_questions_about_something_else_are_left_alone(self):
        # 재수강은 사정일 뿐이고 묻는 것은 다른 일이다.
        for asked in (
            "휴학해도 돼?", "복학 신청", "자퇴", "제적돼?", "입대하면", "군대 가면", "출석 인정돼?", "결석하면", "공결 돼?", "병결로 빠지면", "지각하면", "입원했어", "추가시험 봐도 돼?", "대체 시험", "재시험", "시험 못 보면", "시험을 안 보면", "시험 빠지면",
            "장학금 받아?", "등록금 더 내?", "수강료는?", "환불돼?", "학사경고 없어져?", "학고 풀려?", "징계받으면", "폐강되면", "정원 넘으면", "인원 제한", "여석 없으면", "자리 없으면", "우선이야?", "순위",
            "언제 신청해?", "신청 기간은?", "기한", "날짜", "마감", "개강하고 돼?", "교수님 허락", "승인", "포기해도 돼?", "철회", "드랍", "드롭", "정정", "변경", "신청 취소돼?", "취소할 수 있어?", "취소하면",
            "몇 번 돼?", "몇 개까지 돼?", "한 학기에 몇 과목 돼?", "횟수", "두 번까지야?", "3학점 더 신청돼?", "학점 초과해도 돼?", "학점을 넘겨도 돼?", "학점이 넘으면", "초과 신청", "초과 학점", "초과 수강", "신청 학점 제한 풀려?", "비율", "상대평가야?", "조기졸업 돼?", "복수전공 돼?", "복전", "부전공", "전과 돼?", "졸업학점 어떻게 채워?",
            "시간표가 안 맞아", "시간이 겹쳐", "전공이랑 겹치면", "상담은 누구랑 해?", "문의처", "어느 부서로 가?", "전화번호", "사무실은 몇 층이야?", "어디에 문의해?", "어디로 연락해?", "어디 물어봐?", "교수님 바뀌어도 돼?", "교수님이 바뀐 과목도 돼?", "교수가 달라도 돼?", "교수님 다르면",
        ):
            with self.subTest(asked=asked):
                self.assertEqual(letter_grades._read(f"D+ 받은 과목 재수강하는데 {asked}"), [])
        for question in (
            "입원해서 신청을 놓쳤어 D+ 재수강 돼?", "신청 놓쳐서 D+ 재수강", "늦어서 D+ 재수강", "늦은 신청 D+ 재수강", "기간 지나서 D+ 재수강", "신청 기간 놓친 D+ 과목 재수강", "늦었는데 D+ 재수강 돼?", "늦게 신청해도 D+ 재수강 돼?", "신청 깜빡했는데 D+ 재수강 돼?", "깜박했는데 D+ 재수강", "까먹었는데 D+ 재수강",
            "기간 지났는데 D+ 재수강 돼?", "기간이 끝났는데 D+ 재수강 돼?",
            "D+ 언제부터 재수강 돼?", "D+ 언제까지 재수강 돼?", "D+는 언제 다시 들어?", "D+는 언제 또 들어?", "D+ 몇 번까지 재수강 돼?", "D+ 몇 번이나 재수강 돼?", "D+ 몇 개 재수강 돼?", "D+ 몇 과목 재수강 돼?",
        ):
            with self.subTest(question=question):
                self.assertEqual(letter_grades._read(question), [])
        # 사정을 먼저 적고 재수강을 물은 질문은 재수강을 물은 것이다.
        for question in (
            "휴학 중인데 D+ 받은 과목 재수강 돼?", "결석이 많아 F 받았는데 재수강 돼?", "학사경고 받았는데 D0 재수강 돼?", "재수강하면 D+는 언제 없어져?", "재수강하면 D+는 언제 지워져?", "재수강하면 D+는 언제 사라져?", "D+ 재수강하면 언제 취소돼?", "D+ 재수강하면 취소되나요?",
            "D+ 재수강하면 시험 없는 과목도 돼?", "D+ 재수강 전과목 다 돼?", "친구는 재수강 승인이 났대. D+도 돼?", "친구는 재수강 승인 나왔대. D+도 돼?", "늦은 나이에 공부하는데 D+ 재수강 돼?", "재수강하고 싶은데 3학점짜리 D+야. 돼?", "재수강하고 싶은데 3학점 과목이고 D+야. 돼?", "재수강하고 싶은데 휴학 중이에요. D+도 재수강 돼?", "언제 떴는지 모르는 D+ 재수강 돼?", "D+ 과목이 몇 개 있는데 재수강 돼?",
        ):
            with self.subTest(question=question):
                self.assertTrue(letter_grades._read(question))

    def test_foreign_question_is_judged_by_its_search_words(self):
        question = "I got a D+. Can I retake it?"
        self.assertEqual(letter_grades._read(question, "재수강 가능 여부"), [("D+", False)])
        self.assertEqual(letter_grades._read(question, "재수강 신청 기간"), [])
        # 원래 질문에 재수강이라는 말이 없어도 검색어에 있으면 재수강을 물은 것이다.
        self.assertEqual(letter_grades._read("D+, may I enroll a second time?"), [])
        self.assertEqual(letter_grades._read("D+, may I enroll a second time?", "재수강 가능 여부"), [("D+", False)])

    def test_grades_this_regulation_does_not_govern_are_left_alone(self):
        for question in (
            "대학원생인데 C+ 받은 과목 재수강 돼?", "대학원에서 C+ 받은 과목 재수강 돼?", "대학원 수업 C+ 재수강 돼?", "대학원 과목 C+ 재수강", "대학원 강의 C+ 재수강", "대학원 다니는데 C+ 재수강", "석사생인데 C+ 재수강", "석사과정에서 B0 받았는데 재수강 가능?", "석사에서 B0 받았는데 재수강 가능?", "박사 수업 C0 재수강", "박사 과목 C0 재수강",
            "편입생인데 전적대에서 D+ 받은 과목 재수강 돼?", "교환학생 가서 F 받은 과목 재수강 돼?", "교환학생으로 갔을 때 F 받은 과목 재수강", "교환학생 때 F 받은 과목 재수강", "교환학생 파견 중에 F 받은 과목 재수강",
            "타 대학에서 D0 받은 과목 재수강", "다른 학교에서 D0 받은 과목 재수강", "이전 대학교에서 D0 받은 과목 재수강", "예전 학교에서 D0 받은 과목 재수강", "다니던 대학에서 D0 받은 과목 재수강", "편입 전 학교에서 D0 받은 과목 재수강",
            "I'm a graduate student with a C+. Can I retake?", "I am a grad student with a C+. Can I retake?", "As a master's student with a C+, can I retake?", "a C+ in grad school, can I retake?", "a D0 in my PhD, can I retake?", "I'm a doctoral student with a C0, can I retake?",
            "a D+ at another university, can I retake?", "a D+ from my previous college, can I retake?", "a D+ at my old school, retake?", "a D+ at an old school, retake?", "a D+ from my former school, retake?", "a D+ from other universities, retake?", "a D+ at my home university, retake?",
            "我是研究生，得了C0，能重修吗", "我是一名硕士，C0能重修吗", "读博士，C0能重修吗", "在研究生阶段得了C0能重修吗", "在其他大学得了D+能重修吗", "在别的学校得了D+能重修吗", "在原来的学校得了D+能重修吗", "在以前的大学得了D+能重修吗", "在之前的大学得了D+能重修吗",
            "मास्टर में C0 मिला, दोबारा?", "पीएचडी में C0, दोबारा?", "स्नातकोत्तर में C0, दोबारा?", "दूसरे विश्वविद्यालय में D+ मिला, दोबारा?", "पिछली यूनिवर्सिटी में D+ मिला, दोबारा?", "दूसरे कॉलेज में D+, दोबारा?",
        ):
            with self.subTest(question=question):
                self.assertEqual(letter_grades._read(question), [])
        for question, grade in (
            ("대학원 가려고 하는데 C+ 받은 과목 재수강 돼?", "C+"), ("교환학생 가기 전에 D+ 받은 과목 재수강 돼?", "D+"), ("다른 학교는 B0도 재수강 된다던데 우리 학교는?", "B0"), ("기타 학교에서 정한 사정으로 F 받은 과목 재수강 돼?", "F"),
            ("편입생인데 여기서 D+ 받은 과목 재수강 돼?", "D+"), ("오전 학교에서 D+ 받은 과목 재수강 돼?", "D+"), ("이전 학기에 C0 받은 과목 재수강 돼?", "C0"), ("전적대 말고 여기서 C0 받은 과목 재수강 돼?", "C0"), ("전적 대학교 말고 여기서 C0 받은 과목 재수강 돼?", "C0"),
            ("I got a D+ and want to apply to grad school. Can I retake it?", "D+"), ("I'm an undergraduate student with a D+. Retake?", "D+"), ("Can I retake my previous D+ course?", "D+"), ("我是交换生，韩语课是B0，能重修吗", "B0"),
        ):
            with self.subTest(question=question):
                self.assertEqual(letter_grades._read(question), [(grade, False)])

    def test_grade_hoped_for_is_told_from_the_old_one(self):
        for question, expected in (
            # 바로 앞이나 뒤의 말이 재수강해서 받을 성적임을 알려 준다.
            ("재수강하면 B+ 나올 수도 있어?", "B+*"), ("재수강을 하면 B+ 가능?", "B+*"), ("재수강 하면은 B+ 가능?", "B+*"), ("재수강하게 되면 B+ 가능?", "B+*"), ("다시 들으면 B+ 가능?", "B+*"), ("다시 수강하면 B+ 가능?", "B+*"), ("또 들으면 B+ 가능?", "B+*"), ("한 번 더 들으면 B+ 가능?", "B+*"), ("두 번째 들으면 B+ 가능?", "B+*"),
            ("재수강해서 B+ 가능?", "B+*"), ("다시 들어서 B+ 가능?", "B+*"), ("재수강 시 B+ 가능?", "B+*"), ("재수강 후 B+ 가능?", "B+*"), ("재수강 후에 B+ 가능?", "B+*"), ("재수강할 때 B+ 가능?", "B+*"), ("재수강 때 B+ 가능?", "B+*"),
            ("재수강했는데 B+ 또 돼?", "B+*"), ("재수강했더니 B+ 또 돼?", "B+*"), ("재수강하고 B+ 돼?", "B+*"), ("재수강으로 B+ 가능?", "B+*"), ("재수강하면 최고 성적이 B+야?", "B+*"), ("재수강하면 혹시 B+ 돼?", "B+*"),
            ("재수강하면 교수님이 무조건 B+ 줘?", "B+*"), ("재수강 최대 B+인가?", "B+*"), ("재수강 최고 성적은 B+야?", "B+*"), ("재수강하면 B+ 나온다던데 맞아?", "B+*"), ("재수강하면 B+ 뜬다던데 맞아?", "B+*"), ("재수강 상한이 B+야?", "B+*"), ("재수강 최고 학점은 B+야?", "B+*"),
            ("재수강해도 B+ 가능?", "B+*"), ("재수강해가 B+ 가능?", "B+*"), ("재수강해 봤자 B+ 아냐?", "B+*"), ("재수강에서 B+ 떴다고 치면?", "B+*"), ("재수강해서 B+ 받은 사람 있어?", "B+*"), ("재수강해서 B+ 받은 친구 있어?", "B+*"), ("재수강해서 B+ 받은 선배 있어?", "B+*"), ("재수강해서 B+ 받은 적 있어?", "B+*"), ("다시 들어도 B+ 가능?", "B+*"), ("재수강생은 B+ 가능?", "B+*"), ("재수강도 B+ 가능?", "B+*"), ("재수강도B+가능?", "B+*"), ("D+ → 재수강 → B+ 돼?", "D+ B+*"), ("D+ -> 재수강 -> B+ 돼?", "D+ B+*"),
            ("다시 듣는 과목은 잘 봐도 B+까지라던데", "B+*"), ("재수강 과목은 열심히 하면 B+까지는 돼?", "B+*"), ("재수강 과목은 아무리 해도 B+야?", "B+*"), ("재수강은 B+까지밖에 안 나온다며?", "B+*"), ("재수강은 B+밖에 못 받아?", "B+*"),
            ("재수강은 B+로 제한돼?", "B+*"), ("재수강은 B+로 깎이나요?", "B+*"), ("재수강은 B+로 깎여?", "B+*"), ("재수강은 B+로 깎임?", "B+*"), ("재수강은 B+가 최선이야?", "B+*"), ("재수강은 B+이 한계야?", "B+*"),
            *((f"재수강은 B+에서 {cut}", "B+*") for cut in ("잘리나요?", "잘린대", "잘려?", "막히나요?", "막힌대", "막혀?", "끊기나요?", "끊긴대", "끊겨?")),
            *((f"재수강은 B+{given}", "B+*") for given in ("까지 준다던데", "까지만 준대", " 이하만 준대", " 이상 안 준대", " 이상 안 나온다는데", " 이상은 못 받는다던데", " 이상은 나와?")),
            ("B+ 노리고 재수강", "B+*"), ("B+까지 노려서 재수강", "B+*"), ("B+ 목표로 재수강", "B+*"), ("B+ 받고 싶어서 재수강", "B+*"), ("B+ 받으려고 재수강", "B+*"), ("재수강은 B+ 받을 수 있어?", "B+*"), ("재수강은 B+ 맞을 수 있어?", "B+*"), ("재수강은 B+ 안 주지?", "B+*"), ("재수강은 B+ 안 준다던데?", "B+*"), ("재수강은 B+ 안 줘?", "B+*"), ("재수강 과목도 B+는 줘요?", "B+*"), ("재수강 과목도 B+ 줘?", "B+*"), ("재수강이면 깎는다던데 B+도 어려울까요?", "B+*"), ("재수강이면 B+는 어려워?", "B+*"), ("재수강은 B+ 어려우려나", "B+*"), ("재수강은 B+ 힘들지?", "B+*"), ("재수강 과목은 B+까지만 받을 수 있어?", "B+*"),
            ("B+ 못 받아서 재수강", "B+*"), ("재수강 과목은 B+ 안 나와?", "B+*"), ("재수강 과목은 B+가 나올까?", "B+*"), ("재수강 과목도 B+ 나와?", "B+*"), ("재수강 과목은 B+도 나와요?", "B+*"), ("재수강 과목은 B+ 나오나요?", "B+*"),
            ("D+를 B+로 올리려고 재수강", "D+ B+*"), ("D+에서 B+로 바꾸고 싶어서 재수강", "D+ B+*"), ("D+를 B+로 만들고 싶어서 재수강", "D+ B+*"), ("D+에서 B+로 역전하려고 재수강", "D+ B+*"), ("D+를 B+로도 올릴 수 있어? 재수강하려고", "D+ B+*"), ("D+를 B+로는 올릴 수 있어? 재수강하려고", "D+ B+*"), ("B+ 이상으로도 올릴 수 있어? D+ 받은 걸 다시 들으려고", "B+* D+"), ("재수강 과목은 B+ 이상 받아?", "B+*"), ("재수강 과목은 B+ 이상 나와?", "B+*"),
            ("If I retake a D+ class, can I get a B+?", "D+ B+*"), ("Can a retake still get a B+?", "B+*"), ("Will I get a B+ if I retake it?", "B+*"), ("I want to retake it to get a B+", "B+*"), ("I got a D+ but I want a B+. Can I retake it?", "D+ B+*"), ("Are retakes capped at a B+?", "B+*"), ("Are retakes limited to B+?", "B+*"), ("I got a D+ and was hoping for a B+. Retake?", "D+ B+*"), ("Could you get up to a B+ by retaking?", "B+*"),
            ("D0的课重修后最高能得B+吗", "D0 B+*"), ("重修后可以拿到B+吗", "B+*"), ("重修最高是B+吗", "B+*"), ("重修最多到B+吗", "B+*"), ("重修能考B+吗", "B+*"), ("成绩是D+，想拿B+，可以重修吗", "D+ B+*"), ("D+想刷到B+，可以重修吗", "D+ B+*"), ("重修能给到B+吗", "B+*"), ("重修只有B+吗", "B+*"), ("C0 वाला कोर्स दोबारा लेने पर B+ मिल सकता है?", "C0 B+*"), ("दोबारा लेने पर B+ तक पा सकते हैं?", "B+*"), ("D+ है और मुझे B+ चाहिए, दोबारा?", "D+ B+*"), ("D+ मिला, B+ के लिए दोबारा?", "D+ B+*"),
            # A까지 되는지 묻는 것은 재수강해서 받을 성적이다. 「B0까지」는 종전 성적을 묻는 말이기도 하다.
            ("재수강은 A0까지 가능해?", "A0*"), ("D+인데 재수강하고 싶어. A까지는 돼?", "D+ A*"),
            # 종전 성적이다.
            ("재수강하려면 B0도 되나요?", "B0"), ("재수강 하고 싶은데 성적이 B0예요", "B0"), ("재수강은 B0까지 가능해?", "B0"), ("B0 올리고 싶은데 재수강 돼?", "B0"), ("B0를 바꾸고 싶은데 재수강 돼?", "B0"), ("B0 받을 것 같은데 재수강 돼?", "B0"), ("B0 받을거같은데 재수강 돼?", "B0"), ("B0 나올 것 같은데 재수강 돼?", "B0"), ("B0 나올거같은데 재수강 돼?", "B0"), ("열심히 했는데 B0야. 재수강 돼?", "B0"),
            ("B0로 나왔는데 재수강 돼?", "B0"), ("B0밖에 못 받았는데 재수강 돼?", "B0"), ("B0밖에 안 나왔는데 재수강 돼?", "B0"), ("B0가 최선이었는데 재수강 돼?", "B0"), ("B0가 한계였는데 재수강 돼?", "B0"), ("B0 준다고 하셨는데 재수강 돼?", "B0"), ("B0로 깎아 달라고 하면 재수강 돼?", "B0"), ("열심히 했는데 B0 나왔어 재수강 돼?", "B0"), ("열심히 했는데도 B0 떴어 재수강 돼?", "B0"), ("Can I retake a B0 course?", "B0"), ("B0的课能重修吗", "B0"), ("B0 मिला, दोबारा?", "B0"),
            # 과목에 붙은 등급은 앞에 무슨 말이 있든 종전 성적이다.
            ("재수강하면 B0 받은 과목은 없어져?", "B0"), ("재수강하면 B0 맞은 거 사라져?", "B0"), ("재수강해서 B0 나온 과목도 또 재수강 돼?", "B0"), ("재수강하면 B0 뜬 게 사라져?", "B0"), ("재수강하면 B0였던 건 사라져?", "B0"), ("재수강할 때 B0 과목도 돼?", "B0"), ("재수강할 때 B0 강의도 돼?", "B0"), ("재수강할 때 B0인 수업도 돼?", "B0"),
            ("재수강하면 최대 B0인거죠?", "B0*"),
            # 가장 높은 성적을 물었으면 받았다는 말이 붙은 등급만 종전 성적이다.
            ("재수강 상한이 있다면 A0인지 B+인지 말해 줘", "A0* B+*"), ("재수강한 과목은 B+가 최고인가요?", "B+*"),
            ("B0 받았는데 재수강 상한은?", "B0"), ("B0 받고 재수강하면 상한은?", "B0"), ("B0 맞았는데 재수강 상한은?", "B0"), ("B0 맞고 재수강하면 상한은?", "B0"), ("성적이 B0로 나왔는데 재수강 상한은?", "B0"), ("B0 떴는데 재수강 상한은?", "B0"), ("B0인데 재수강 상한은?", "B0"),
            ("나는 B0이고 친구는 F인데 재수강 상한은?", "B0 F"), ("B0였고 재수강 상한은?", "B0"), ("B0 재수강 상한은?", "B0"), ("B0 다시 들으면 상한은?", "B0"), ("재수강 상한 질문. B0 → 재수강 → A+ 돼?", "B0 A+*"),
            # 다른 말의 질문은 어순이 달라 바로 앞뒤의 말로만 본다.
            ("之前是D+，重修成绩有上限吗？", "D+"), ("My D+ course: what is the highest grade after a retake?", "D+"),
        ):
            with self.subTest(question=question):
                self.assertEqual(" ".join(grade + "*" * hoped for grade, hoped in letter_grades._read(question)), expected)


class ComparingTests(unittest.TestCase):
    def test_condition_is_read_from_the_article(self):
        for limit in GRADES[:-1]:
            allowed = GRADES[GRADES.index(limit):]
            rule = f"제3조(달) 종전 성적이 {limit} 등급 이하인 과목만 재수강할 수 있다."
            for grade in GRADES:
                with self.subTest(limit=limit, grade=grade):
                    result = compare([rule], f"{grade} 받은 과목 재수강 돼?")
                    self.assertEqual(result.snippets, (rule.replace("이하인", f"이하({', '.join(allowed)})인"),))
                    verdict = "에 든다." if grade in allowed else "에 들지 않는다."
                    note = f"{grade}는 {'' if grade in allowed else limit + '보다 높아 '}「{limit} 등급 이하」{verdict}"
                    self.assertEqual(result.note, note + f" {grade}가 되는지 안 되는지 답에 씁니다." * (grade == limit or grade not in allowed))

    def test_note_quotes_the_condition_as_the_article_words_it(self):
        for wording in ("B0 등급 이하", "B0등급 이하", "B0 이하"):
            with self.subTest(wording=wording):
                self.assertEqual(compare([WHO.replace("B0 등급 이하", wording)], "C+ 재수강 돼?").note, f"C+는 「{wording}」에 든다.")

    def test_only_the_lines_about_retaking_are_spelled_out(self):
        result = compare([OTHER, WHO, HIGHEST], "C+ 재수강 돼?")
        self.assertEqual(result.snippets, (OTHER, WHO_SPELLED, HIGHEST_SPELLED))

    def test_several_grades_are_compared_one_by_one(self):
        self.assertEqual(
            compare([WHO], "B+랑 D0 받았는데 둘 다 재수강 돼? B+는 안 되나?").note, "B+는 B0보다 높아 「B0 등급 이하」에 들지 않는다. D0는 「B0 등급 이하」에 든다. B+가 되는지 안 되는지 답에 씁니다.",
        )

    def test_grade_written_as_it_is_spoken_stands_beside_its_letter(self):
        # 등급만 적으니 모델이 어느 과목이 C+인지 뒤바꾸고, 「에이제로」에는 견준 줄을 받고도 재수강할 수 있다고 답했다.
        for question, note in (
            ("씨쁠 받은 과목 재수강 돼?", "C+(씨쁠)는 「B0 등급 이하」에 든다."), ("전공은 씨쁠이고 교양은 에이 제로인데 재수강 돼?", "C+(씨쁠)는 「B0 등급 이하」에 든다. A0(에이 제로)는 B0보다 높아 「B0 등급 이하」에 들지 않는다. A0가 되는지 안 되는지 답에 씁니다."),
            ("D플러스 재수강 돼?", "D+(D플러스)는 「B0 등급 이하」에 든다."), ("에프 맞은 과목 재수강 돼?", "F(에프)는 「B0 등급 이하」에 든다."), ("CO 받았는데 재수강 돼?", "C0(CO)는 「B0 등급 이하」에 든다."), ("C + 재수강 돼?", "C+(C +)는 「B0 등급 이하」에 든다."),
            ("I got a D plus. Can I retake it?", "D+(D PLUS)는 「B0 등급 이하」에 든다."),
            # 글자로도 적었으면 그대로 둔다.
            ("씨쁠(C+) 재수강 돼?", "C+는 「B0 등급 이하」에 든다."), ("c+ 재수강 돼?", "C+는 「B0 등급 이하」에 든다."), ("Ｄ＋ 재수강 돼?", "D+는 「B0 등급 이하」에 든다."), ("C 받았는데 재수강 돼?", "C는 「B0 등급 이하」에 든다."),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO], question).note, note)

    def test_a_single_letter_is_compared_only_when_both_of_its_grades_fall_on_one_side(self):
        for question, note in (
            ("C 받았는데 재수강 돼?", "C는 「B0 등급 이하」에 든다."), ("A 받았는데 재수강 돼?", "A는 B0보다 높아 「B0 등급 이하」에 들지 않는다. A가 되는지 안 되는지 답에 씁니다."), ("B 받았는데 재수강 돼?", ""),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO], question).note, note)

    def test_the_grade_hoped_for_is_not_compared_with_the_condition_on_the_old_one(self):
        self.assertEqual(compare([WHO, HIGHEST], "재수강하면 A+ 받을 수 있어?").note, "")
        for question, old in (
            ("B+ 재수강해서 A0 가능?", "B+"), ("A0였던 과목 다시 들으면 A+까지 가능해?", "A0"), ("A0 떴는데 A+ 노리고 재수강 가능?", "A0"), ("B+ 받았는데 재수강으로 A+까지 노려볼 수 있어?", "B+"), ("재수강해서 A+ 나오면 원래 B+는 어떻게 돼?", "B+"),
            # 과목에 붙은 등급은 앞에 무슨 말이 있든 종전 성적이다.
            ("재수강하면 B+ 받은 과목 성적은 없어져?", "B+"), ("재수강해서 A+ 받은 과목도 또 재수강 돼?", "A+"), ("A0 맞은 거 다시 들으면 A0 기록 사라져?", "A0"),
            ("If I retake a B+ class, can I get an A+?", "B+"), ("A0的课重修后最高能得A+吗", "A0"), ("B+ वाला कोर्स दोबारा लेने पर A+ मिल सकता है?", "B+"),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO, HIGHEST], question).note.removesuffix(f" {old}가 되는지 안 되는지 답에 씁니다."), f"{old}는 B0보다 높아 「B0 등급 이하」에 들지 않는다.")

    def test_question_about_the_grades_themselves_gets_only_the_grades_that_fail(self):
        # 받을 성적이나 예전 성적을 물었는데 「D+는 든다」까지 적으니 「재수강할 수 있습니다」라고만 답하기도 했다.
        for question in (
            "D+ 재수강하면 몇 점까지 받아?", "D+ 재수강하면 예전 성적은 없어져?", "D+ 재수강하면 성적표에 두 번 다 나와?", "D+ 재수강해서 A0 받고 싶어", "B0 재수강하면 A+ 받을 수 있어?", "B0 재수강하면 예전 성적은 없어져?",
            "If I retake a D+, will it disappear?", "D+重修最高多少", "D+ दोबारा लेने पर पुराना ग्रेड?",
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO, HIGHEST], question), letter_grades.Comparison((WHO_SPELLED, HIGHEST_SPELLED), "", asked=True))
        # 재수강할 수 있는지, 꼭 해야 하는지도 물었으면 모두 적는다.
        for question in (
            *(f"D+ 재수강{can}? 예전 성적은 없어져?" for can in ("할 수 있어", " 가능해", " 대상이야", " 되나요", " 돼", " 될까", " 됨", " 됩니까", "은 돼", "이 돼", "도 돼", "을 할 수 있어")), *(f"D+ 재이수{can} 돼? 예전 성적은 없어져?" for can in ("는", "가")), "D+ 재이수를 할 수 있어? 예전 성적은 없어져?",
            "D+ 다시 들을 수 있어? 예전 성적은 없어져?", *(f"D+ 다시 듣는 {can}? 예전 성적은 없어져?" for can in ("거 가능해", "것 가능해", "게 가능해", "거 되나요", "거 돼", "거 될까", "거 됨", "거 됩니까", "것도 돼")), "D+인데 A0 노리고 재수강하려면 자격이 있어?",
            "D+인데 재수강은 둘 중에 뭐가 돼?", "D+인데 재수강은 둘 중 어느 게 되나?",
            "I got a D+ and want an A0. Am I eligible to retake it?", "I got a D+ and want an A0. Am I allowed to retake it?", *(f"I got a D+. Can I {verb} it? What about the old grade?" for verb in ("retake", "re-take", "repeat", "redo")),
            "D+能重修吗，原来的成绩呢", "D+可以重修吗，原来的成绩呢", "D+可以再重修吗，原来的成绩呢", "D+ है, क्या दोबारा ले सकता हूँ? पुराना ग्रेड?", "D+ है, क्या फिर से वही कोर्स सकता हूँ? पुराना ग्रेड?",
        ):
            with self.subTest(question=question):
                self.assertIn("성적의", retake_terms(question, "재수강"))
                self.assertEqual(compare([WHO, HIGHEST], question, "재수강").note, "D+는 「B0 등급 이하」에 든다.")
        self.assertEqual(compare([WHO, HIGHEST], "D+인데 꼭 재수강해야 돼? 예전 성적은 없어져?").note, f"D+는 「B0 등급 이하」에 든다. {letter_grades._NOT_A_MUST}")

    def test_the_grade_in_the_condition_and_the_higher_ones_are_to_be_named_in_the_answer(self):
        # 답이 「B0 등급 이하인 과목만 재수강할 수 있습니다」로 끝나면 B0가 되는지, B+가 안 되는지 헷갈린다. 「B+도 되는지 답에 씁니다」라고 적으니 될 것으로
        # 읽고 앞에서는 된다고, 뒤에서는 안 된다고 답하기도 했다.
        named = "B0는 「B0 등급 이하」에 든다. B0가 되는지 안 되는지 답에 씁니다."
        above = "A0는 B0보다 높아 「B0 등급 이하」에 들지 않는다."
        for question, note in (
            ("B0 받은 과목 재수강 돼?", named), ("B0도 재수강 대상이야?", named), ("I got a B0. Can I retake it?", named),
            ("A0 받은 과목 재수강 돼?", above + " A0가 되는지 안 되는지 답에 씁니다."),
            ("A0랑 B0랑 C+ 중에 뭐가 재수강 돼?", above + " B0는 「B0 등급 이하」에 든다. C+는 「B0 등급 이하」에 든다. A0, B0가 되는지 안 되는지 답에 씁니다."),
            ("C+ 받은 과목 재수강 돼?", "C+는 「B0 등급 이하」에 든다."),
            # 받을 성적이나 예전 성적을 물었으면 그것을 답할 자리를 빼앗지 않는다.
            ("A0 재수강하면 A+ 받을 수 있어?", above), ("A0 재수강하면 예전 성적은 없어져?", above), ("B0인데 재수강 돼? 예전 성적은 없어져?", "B0는 「B0 등급 이하」에 든다."),
            ("B0 받았는데 꼭 재수강해야 돼?", f"B0는 「B0 등급 이하」에 든다. {letter_grades._NOT_A_MUST}"),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO, HIGHEST], question).note, note)
        # 재수강이라는 말이 검색어에만 있어도 같다.
        self.assertEqual(compare([WHO], "B0, may I enroll a second time?", "재수강 가능 여부").note, named)

    def test_question_whether_one_must_retake_gets_one_more_sentence(self):
        extra = " 재수강은 할 수 있는 것이지 해야 하는 것이 아니다."
        for question in (
            "D+인데 재수강 안 해도 돼?", "D+인데 재수강을 안하면?", "D+인데 재수강 안 했으면?", "D+ 재수강하지 않으면", "D+면 재수강해야 돼?", "D+면 재수강 꼭 해야 돼?", "D+면 재수강을 반드시 해야 돼?", "D+면 재수강 무조건 해야 돼?", "D+면 재이수 필수야?", "D+ 재수강 의무인가요", "D+ 재수강이 강제야?", "D+는 재수강이 선택이야?",
            "D+면 꼭 재수강?", "D+면 반드시 재이수?", "D+면 무조건 다시 듣는 거야?", "D+면 의무적으로 재수강?", "D+면 강제로 다시 듣는 거야?", "D+인데 다시 안 들어도 돼?", "D+인데 다시 듣지 않아도 돼?", "D+면 다시 들어야 돼?", "D+면 다시 꼭 들어야 돼?",
            "D+인데 재수강 안할래", "D+ 재수강 안 한다고 문제 돼?", "D+는 재수강 않해도 ㄱㅊ?", "D+면 재수강을 하지 않아도 되는 거야?", "D+인데 재수강하지 말까?", "D+인데 재수강할지 말지 고민이야", "D+인데 재수강 할지말지 고민이야", "D+인데 재수강하든 말든 상관없지?", "D+면 다시 듣는 것 말고는 방법이 없어?",
            "D+인데 재수강은 생략할 수 있어?", "D+인데 재수강 스킵 가능?", "D+인데 재수강 패스 가능?", "D+면 재수강 못 피해?", "D+인데 재수강 피하고 싶어", "D+인데 재수강을 피할 수 있어?", "D+인데 재수강 피해도 돼?", "D+는 재수강은 해도 그만이지?",
            "D+ 재수강은 원하는 사람만 하는 거지?", "D+ 재수강은 자유야?", "D+ 재수강은 내 맘이지?", "D+면 또 들어야 하는 거야?", "D+면 재수강받아야 돼?", "D+인데 재수강할 필요 있어?", "D+면 재수강 확정이야?", "D+면 재수강 빼박이지?", "D+면 재수강이 국룰이야?",
            "D+인데 재수강하라고 하면 따라야 돼?", "D+인데 다시 들으라는데 진짜야?", "D+인데 재수강하라던데 진짜야?", "D+면 재수강을 굳이 해야 돼?", "D+면 다시 굳이 들어야 돼?", "D+면 다시 수강해야 돼?", "D+면 다시 이수해야 돼?",
            "D+면 다시 듣는 게 필수야?", "D+면 다시 듣는 거 의무야?", "D+면 다시 듣는 것이 의무야?", "D+면 의무 재수강이야?", "D+면 강제 재수강이야?",
            *(f"재수강 귀찮은데 D+ {leave} 돼?" for leave in ("그냥 두면", "그냥 둬도", "걍 둘까 해도", "그대로 둔 채 있어도", "이대로 놔둬도", "이 상태로 냅둬도", "그냥 내버려 둬도", "그냥 버려도", "그냥 버리면", "그냥 묻고 가도", "그냥 넘어가도")),
            "I got a D+. Do I have to retake it?", "I got a D+. Do I need to take it again?", "Must I repeat a D+ course?", "If I don't retake a D+, can I graduate?", "Can I graduate without retaking a D+?", "Can I skip retaking a D+?",
            "Is retaking a D+ required?", "Is retaking a D+ mandatory?", "Is a retake compulsory with a D+?", "Is retaking a D+ obligatory?", "Am I obliged to retake a D+?", "Is it necessary to retake a D+?", "Is retaking a D+ optional?",
            "What if I never retake a D+?", "Am I forced to retake a D+?", *(f"Do they make {who} redo a D+?" for who in ("you", "me", "us")), "Got a D+. Any way around taking it again?", "Retaking a D+ sounds awful, can I leave it?", "Retaking a D+ sounds awful, can I live with it?", "Can I ignore the retake for a D+?",
            "Is retaking a D+ my choice?", "Is retaking a D+ my decision?", "Is retaking a D+ up to me?",
            "得了D+必须重修吗", "得了D+一定要重修吗", "D+一定得重修吗", "D+不重修可以吗", "D+要不要重修", "D+是否需要重修", "D+是不是一定要重修", "D+是不是一定得重修", "D+是强制重修吗", "D+要重修吗", "D+得重修这门课吗", "D+是不是不用重修", "D+重修是义务吗", "D+的课有没有必要重修", "D+还用得着重修吗", "D+是不是用不着重修", "D+是不是非重修不可", "D+的课重修太累，可以不管吗", "D+ पर दोबारा लेना ज़रूरी है?", "D+ पर दोबारा लेना जरूरी है?", "D+ पर दोबारा लेना अनिवार्य है?", "D+ पर दोबारा लेना पड़ेगा?", "D+ पर दोबारा लेना पड़ता है?",
            "D+ पर दोबारा लेने की बाध्यता है?", "D+ पर दोबारा लेना मेरी मर्जी है?", "D+ को ऐसे ही रहने दूँ या दोबारा लूँ?", "D+ दोबारा न लूँ तो?", "D+ दुबारा ना लूँ तो?", "D+ फिर से नहीं लूँ तो?", "D+ रीटेक न करूँ तो?", "D+ री-टेक न करूँ तो?", "D+ रिपीट न करूँ तो?",
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO], question).note, "D+는 「B0 등급 이하」에 든다." + extra)
        # 할 수 있는지를 물었거나 재수강할 수 없는 성적이 섞였으면 적지 않는다.
        for question, note in (
            *((question, "D+는 「B0 등급 이하」에 든다.") for question in ("D+ 재수강 선택과목도 돼?", "D+ 재수강 선택 교과도 돼?", *(f"Can I retake an optional {word} with a D+?" for word in ("course", "class", "subject")), "我想要重修D+的课，可以吗", "D+的课我想要重修可以吗", "D+ दोबारा नहीं ले सकता?", "D+ 재수강 말이야, 돼?", "화면에 D+ 재수강이라고 뜨는데 신청하면 돼?")),
            ("B인데 꼭 재수강해야 돼?", ""), ("B+인데 꼭 재수강해야 돼?", "B+는 B0보다 높아 「B0 등급 이하」에 들지 않는다. B+가 되는지 안 되는지 답에 씁니다."), ("B+랑 D+ 꼭 재수강해야 돼?", "B+는 B0보다 높아 「B0 등급 이하」에 들지 않는다. D+는 「B0 등급 이하」에 든다. B+가 되는지 안 되는지 답에 씁니다."),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO], question).note, note)

    def test_failed_required_course_must_be_retaken(self):
        """필수 과목은 이수해야 졸업하므로, F를 받으면 다시 들어야 한다. 필수 과목인지 적지 않았으면 두 경우를 모두 적는다."""

        failed = "F를 받은 필수 과목은 아직 이수하지 못한 과목이라 반드시 재수강해서 이수해야 한다."
        required, unsaid = f"F는 「B0 등급 이하」에 든다. {failed} 꼭 재수강해야 하는지 답에 씁니다.", f"F는 「B0 등급 이하」에 든다. 재수강은 할 수 있는 것이지 해야 하는 것이 아니다. 다만 {failed}"
        for note, questions in (
            (required, (
                *(f"{course} F 받았는데 꼭 재수강해야 돼?" for course in ("전공필수", "교양 필수", "필수과목", "필수 교과목", "필수전공", "필수교양", "지정 필수", "MSC 필수", "전필", "교필")),
                *(f"I failed (F) {course}. Do I have to retake it?" for course in ("a required course", "a core class", "two compulsory subjects", "a mandatory major", "a compulsory general course", "a core math class", "my mandatory liberal arts class", "the required first year subject")),
                "必修课得了F，必须重修吗", *(f"{word} में F, दोबारा लेना ज़रूरी?" for word in ("अनिवार्य विषय", "अनिवार्य कोर्स", "अनिवार्य सामान्य शिक्षा कोर्स", "कोर कोर्स")),
            )),
            (unsaid, (
                "F 받은 교양 꼭 재수강해야 돼?", "F 맞으면 무조건 재수강이야?", *(f"F인데 {course} 꼭 재수강해야 돼?" for course in ("전공필수 아니면", "전필은 아닌데", "교필 말고 다른 과목이면")),
                "Is it mandatory to retake a course with an F?", "Is it mandatory to retake courses with an F?", "Is retaking an F required, and does the same course count?", "得了F要重修吗",
                *(f"F आया। दोबारा लेना {word} कोर्स?" for word in ("अनिवार्य है या", "अनिवार्य नहीं तो")), "F आया। क्या अनिवार्य रूप से कोर्स दोबारा लूँ?",
            )),
            # 할 수 있는지를 물은 것이다.
            ("F는 「B0 등급 이하」에 든다.", ("전공필수 F인데 재수강 돼?",)),
            # 그 과목이 없어졌거나 이제 필수가 아니면 이수하지 않아도 되는 때가 있다. 조문을 읽고 답하게 한다.
            ("F는 「B0 등급 이하」에 든다.", (
                *(f"전공필수 F인데 {gone} 꼭 재수강해야 돼?" for gone in (
                    "과목이 없어졌대.", "과목 자체가 없어진다던데", "수업이 없어질 거래.", "강의가 사라졌어.", "전필이 사라진대.", "교필은 사라질 거래.", "필수가 폐지됐어.", "그 과목도 폐지래.", "과목이 없어지면", "과목은 없어져서", "과목도 사라지면", "과목은 사라져서",
                    *(f"{plan} {changed}" for plan in ("교육과정이", "교과과정이", "커리큘럼이", "커리가") for changed in ("바뀌었어.", "바뀐 뒤야.", "변경됐어.", "개편됐어.")), "교육과정은 바뀌었어.", "교육과정도 바뀌었어.", "교육과정 바뀌었어.",
                    "선택으로 바뀌었어.", "선택과목으로 바뀐 거야.", "전선으로 변경됐어.", "교선으로 됐어.", "선택으로 되었어.", "선택으로 된 거야.", "이제 전필이 아니래.", "이제 교필 아니래.", "지금은 필수과목이 아니야.", "지금은 필수 과목이 아니야.", "더 이상 필수가 아닌데", "더이상 필수가 아닌데", "더는 그 과목이 필수가 아니래.",
                )),
                *(f"{gone} 과목의 F, 꼭 재수강해야 돼?" for gone in ("없어진", "사라진", "폐지된")),
                *(f"F in a required course, but it {gone}. Must I retake it?" for gone in (
                    "is no longer offered", "no longer exists", "is no longer available", "is no longer required", "is no longer a required one", "is no longer mandatory", "is no longer compulsory", "is no longer taught", "was abolished", "was discontinued",
                    "was removed from the curriculum", "was removed from the program", "is now an elective", "became an elective",
                )),
                *(f"F in a required course, but the curriculum {changed}. Must I retake it?" for changed in ("changed", "has changed", "was changed")),
                *(f"必修课得了F，{gone}，必须重修吗" for gone in ("但是课取消了", "那个科目废除了", "课程已经停开", "这门课被撤销了", "已经改成选修了", "改成了选修", "变成选修了", "变成了选修")), "अनिवार्य विषय में F, वह बंद हो गया, दोबारा लेना ज़रूरी?",
            )),
            # 없어진 것이 과목이 아니다.
            (required, ("전공필수 F인데 이번 학기에 열리는 과목이 없어. 꼭 재수강해야 돼?", "전공필수 재수강 안 하면 F가 없어지지 않아?", "전공필수 F인데 지금은 돈이 문제가 아니야. 꼭 재수강해야 돼?", "F in a required course. Must I retake it so that the F no longer counts?", "必修课得了F，不重修的话F会取消吗")),
        ):
            for question in questions:
                with self.subTest(question=question):
                    self.assertEqual(compare([WHO], question).note, note)
        self.assertEqual(compare([WHO], "D+랑 F 꼭 재수강해야 돼?").note, "D+는 「B0 등급 이하」에 든다. " + unsaid)

    def test_passed_required_course_need_not_be_retaken(self):
        """필수 과목이어도 통과한 성적이면 해야 하는 것이 아니다. 이미 이수했다는 말까지 적으면 재수강 대상이 아니라고 답하므로 적지 않는다."""

        optional = "재수강은 할 수 있는 것이지 해야 하는 것이 아니다."
        for question, note in (
            ("전공필수 D+인데 재수강 안 하면 졸업 못 해?", f"D+는 「B0 등급 이하」에 든다. {optional}"),
            ("교필 C0랑 D+ 꼭 재수강해야 돼?", f"C0는 「B0 등급 이하」에 든다. D+는 「B0 등급 이하」에 든다. {optional}"),
            # 할 수 있는지를 물은 것이다.
            ("전공필수 D+인데 재수강 돼?", "D+는 「B0 등급 이하」에 든다."),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO], question).note, note)

    def test_nothing_is_compared_without_a_grade_a_retake_or_a_condition(self):
        for snippets, question in (
            ([WHO, HIGHEST], "재수강 신청은 언제 해?"),
            ([WHO, HIGHEST], "평점 2.3인데 재수강 돼?"),
            ([WHO, HIGHEST], "D+ 받으면 학점 인정돼?"),
            ([WHO, HIGHEST], "대학원 과목 D+ 재수강 돼?"),
            ([OTHER], "D+ 재수강 돼?"),
            # 「C등급 이하」만으로는 C+가 드는지 알 수 없다.
            (["제3조(달) 종전 성적이 C등급 이하인 과목만 재수강할 수 있다."], "D+ 재수강 돼?"),
            (["제3조(달) 종전 성적이 B0 등급 이상인 과목은 재수강할 수 없다."], "D+ 재수강 돼?"),
            ([], "D+ 재수강 돼?"),
        ):
            with self.subTest(question=question):
                self.assertIsNone(compare(snippets, question))

    def test_question_about_another_matter_gets_the_articles_and_only_the_grades_that_fail(self):
        for question, note in (
            ("D+ 재수강하는데 병결로 결석하면 봐줘?", ""), ("신청 놓쳤는데 D+ 재수강 돼?", ""), ("D+ 받은 과목 재수강 신청은 언제 해?", ""),
            ("A0 받은 과목 재수강 신청은 언제 해?", "A0는 B0보다 높아 「B0 등급 이하」에 들지 않는다."),
            ("B+인데 재수강 신청 기간 알려 줘", "B+는 B0보다 높아 「B0 등급 이하」에 들지 않는다."),
            ("A0 받은 과목이랑 D+ 받은 과목 재수강 신청은 언제 해?", "A0는 B0보다 높아 「B0 등급 이하」에 들지 않는다."),
            # 받은 성적이라는 말이 없으면 받을 성적이거나 다른 학생의 성적이다.
            ("재수강생 때문에 A+ 비율이 줄어드나요?", ""), ("재수강으로 A0를 받으면 장학금 계산에 들어가나요?", ""),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([OTHER, WHO, HIGHEST], question), letter_grades.Comparison((OTHER, WHO_SPELLED, HIGHEST_SPELLED), note, asked=False))
        self.assertTrue(compare([WHO], "D+ 재수강 돼?").asked)
        # 외국어 질문은 한국어 검색어로도 본다.
        foreign = "D+, may I enroll a second time? When?"
        self.assertIsNone(compare([WHO], foreign))
        self.assertEqual(compare([WHO], foreign, "재수강 신청 기간"), letter_grades.Comparison((WHO_SPELLED,), "", asked=False))

    def test_every_highest_grade_is_spelled_out(self):
        for wording, spelled in (
            ("A0 등급", "A0까지 받을 수 있고 A+는 받을 수 없다"),
            ("A등급", "A0까지 받을 수 있고 A+는 받을 수 없다"),
            ("B+등급", "B+까지 받을 수 있고 A+, A0는 받을 수 없다"),
        ):
            with self.subTest(wording=wording):
                rule = HIGHEST.replace("B등급", wording)
                self.assertEqual(compare([rule], "D+ 재수강 돼?").snippets, (rule.replace("초과할 수 없다", f"초과할 수 없다({spelled})"),))

    def test_two_different_conditions_are_spelled_out_without_a_verdict(self):
        graduate = "제9조(대학원 달) 종전 성적이 C0 등급 이하인 과목만 재수강할 수 있다."
        result = compare([WHO, graduate], "C+ 재수강 돼?")
        self.assertEqual(result.snippets, (WHO_SPELLED, graduate.replace("이하인", "이하(C0, D+, D0, F)인")))
        self.assertEqual(result.note, "")
        self.assertTrue(result.asked)


class SentTextTests(unittest.TestCase):
    ASKED = "D+ 받은 달빛 과목 재수강할 수 있어?"

    def test_only_the_condition_and_one_line_before_the_answer_format_are_added(self):
        for markdown in (False, True):
            with self.subTest(markdown=markdown):
                before = user_text(found(WHO, HIGHEST), "XX 받은 달빛 과목 재수강할 수 있어?", markdown=markdown)
                form = ai_chat.answer_format("ko", markdown=markdown)
                expected = before.replace(WHO, WHO_SPELLED).replace(HIGHEST, HIGHEST_SPELLED).replace("XX", "D+")
                self.assertEqual(
                    user_text(found(WHO, HIGHEST), self.ASKED, markdown=markdown),
                    expected.removesuffix(form) + f"D+는 「B0 등급 이하」에 든다.\n\n{form}",
                )
        # 화면의 근거 카드에 나갈 조문은 원문 그대로 남는다.
        shown = found(WHO, HIGHEST)
        user_text(shown, self.ASKED)
        self.assertEqual(shown, found(WHO, HIGHEST))

    def test_no_line_is_added_when_the_letter_alone_does_not_settle_it(self):
        sent = user_text(found(WHO), "B 받은 달빛 과목 재수강할 수 있어?")
        self.assertIn(WHO_SPELLED, sent)
        self.assertTrue(sent.endswith(f"</질문>\n\n{ai_chat.answer_format('ko')}"))

    def test_other_notes_stay_beside_the_comparison(self):
        # 과목을 빼는 일과 전공의 학점을 적은 조의 풀이. 등급이 조건에 들지 않아도 간다.
        for title, asked, note in (
            ("제7조(수강신청 변경절차)", "받은 과목 신청했는데 수강 취소하고 나중에 재수강할 수 있어?", ai_chat._DROPPING_NOTE),
            ("제8조(전공과목의 이수)", "받은 과목 다시 들을 수 있어? 전공은 몇 학점 들어야 해?", ai_chat._MAJOR_CREDITS_NOTE),
        ):
            result = found(WHO)
            result["citations"].append({**RESULT["citations"][0], "article_path": title, "snippet": f"{title} 달빛은 보름에 정한다."})
            for grade, line in (("D+", "D+는 「B0 등급 이하」에 든다."), ("A0", "A0는 B0보다 높아 「B0 등급 이하」에 들지 않는다.")):
                with self.subTest(title=title, grade=grade):
                    self.assertIn(f"{note}\n\n{line}", user_text(result, f"{grade} {asked}"))
        # 누구부터 적용되는지 적은 쪽지
        with mock.patch.object(applies_to, "SCOPES", (TRAINING,)):
            sent = user_text({**RESULT, "citations": [citation(applies_to=[TRAINING.ko]), citation(WHO, "제3조(달빛 과목)")]}, "별빛 훈련은 몇 번 해? D+ 받은 과목은 재수강 돼?")
        self.assertIn(NOTED_BADGE, sent)
        self.assertIn(WHO_SPELLED.removesuffix(" <개정 2098.1.1.>"), sent)  # 쪽지를 적은 글에서는 개정 날짜를 뺀다.

    def test_note_on_leave_is_left_out_only_when_the_grade_rules_the_retake_out(self):
        # 휴학생도 할 수 있다는 풀이가 함께 가면, 안 되는 등급인데도 「할 수 있습니다」로 답을 시작했다.
        winter = "제20조(겨울놀이) 겨울놀이는 재적생으로서 원하는 자가 한다."
        for question, noted in (
            ("휴학 중인데 A0 받은 과목 겨울학기로 재수강할 수 있어?", False),
            ("휴학 중인데 D+ 받은 과목 겨울학기로 재수강할 수 있어?", True),
            ("휴학 중인데 A0랑 D+ 받은 과목 겨울학기로 재수강할 수 있어?", True),
            # 글자만으로 정해지지 않거나 다른 일을 물었으면 전처럼 적는다.
            ("휴학 중인데 B 받은 과목 겨울학기로 재수강할 수 있어?", True),
            ("휴학 중인데 A0 받은 과목 재수강 신청은 언제 해?", True),
        ):
            with self.subTest(question=question):
                self.assertEqual(ai_chat._ENROLLED_NOTE in user_text(found(WHO, winter), question), noted)

    def test_question_in_another_language_gets_the_same_comparison(self):
        for lang, message in (("en", "I got a D+. Can I take it again?"), ("zh", "D+的课可以重修吗？"), ("hi", "D+ आया है, क्या दोबारा पढ़ सकते हैं?")):
            with self.subTest(lang=lang):
                sent = user_text(found(WHO, search_words="재수강 가능 여부"), message, lang=lang)
                self.assertIn(WHO_SPELLED, sent)
                self.assertTrue(sent.endswith(f"\nD+는 「B0 등급 이하」에 든다.\n\n{ai_chat.answer_format(lang)}"))

    def test_retake_named_only_in_the_search_words_counts(self):
        message = "Fictional: D+, may I enroll in the moon course a second time?"
        self.assertNotIn("에 든다", user_text(found(WHO), message, lang="en"))
        self.assertIn("D+는 「B0 등급 이하」에 든다.", user_text(found(WHO, search_words="달빛 과목 재수강"), message, lang="en"))

    def test_grade_question_is_not_an_open_case(self):
        # 조문에 넓은 조건이 있어도 등급을 견주면 답이 나온다. 지침을 함께 보내니 「재수강 가능 여부는 조문에 적혀 있지 않습니다」라고 답했다.
        broad = WHO + "\n③ 부득이한 사유가 있으면 심의를 거쳐 신청 기간을 늘릴 수 있다."
        self.assertTrue(is_open_case("달빛 과목 재수강할 수 있어?", found(broad)["citations"]))
        self.assertFalse(is_open_case(self.ASKED, found(broad)["citations"]))
        self.assertTrue(is_open_case(self.ASKED, found(broad.replace("재수강할", "신청할"))["citations"]))
        # 등급을 적었어도 다른 일을 물었으면 전처럼 지침을 보낸다.
        self.assertTrue(is_open_case("D+ 받은 달빛 과목 재수강하려는데 신청 기간을 늘릴 수 있어?", found(broad)["citations"]))
        # 외국어 질문은 재수강을 물었는지를 한국어 검색어로도 본다.
        foreign = "I got a D+. Can I sign up for the moon course?"
        self.assertTrue(is_open_case(foreign, found(broad)["citations"], "달빛 과목 신청"))
        self.assertFalse(is_open_case(foreign, found(broad)["citations"], "달빛 과목 재수강"))

    def test_answer_that_lists_the_grades_reaches_the_screen_as_it_is(self):
        answer = "제3조에 따르면 D+ 과목은 재수강할 수 있습니다.\n\n- 재수강할 수 있는 성적\n- B0, C+, C0, D+, D0, F"
        chat = AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=answer))]))

        async def collect():
            return [event async for event in chat.events(found(WHO), self.ASKED, "fast", markdown=True)]

        self.assertEqual(answer_text(run_without_sockets(collect())), answer)


# 재수강 조건은 제12조에만 있다. 다른 조에는 「성적」과 「과목」이 여러 번 나와 등급을 댄 질문을 먼저 받는다.
STARLIGHT = {
    "source": "\n".join((
        "가상 별빛 학사운영 규정", "",
        "제10조(별빛 경고) 성적이 나쁜 별지기는 성적 경고를 받는다. 성적은 성적표로 알린다.",
        "제11조(별빛 취소) 신청한 과목을 취소하는 별지기는 과목 이름을 적는다. 재수강 신청으로 지운 과목은 되살린다.",
        "제12조(수강신청과목) 별지기는 학기마다 과목을 고른다. 종전 성적이 B0 등급 이하인 과목만 재수강할 수 있다.",
        "제13조(성적의 평가) 별지기의 과목을 상대로 평가한다. 재수강한 달빛 과목의 성적은 B등급을 초과할 수 없다.",
        "제14조(성적의 취소 및 이수구분의 변경) 재수강하면 종전에 받은 성적을 취소한다.",
        "제15조(달빛 산책) 산책은 밤에 한다.", "",
    )),
    "document_title": "가상 별빛 학사운영 규정",
    "effective_date": date(2099, 4, 5),
    "source_url": "https://example.invalid/regulations/starlight",
}


class SearchTests(unittest.TestCase):
    def found_first(self, question):
        citations = build_regulations_retrieval([STARLIGHT]).chat_retrieval.build_result(question, None, relaxed=True)["citations"]
        return re.match(r"제\d+조", citations[0]["article_path"])[0]

    def test_titles_of_the_articles_about_retaking_are_added(self):
        who = ("재수강", "수강신청과목")
        highest, old, both = who + ("성적의", "평가"), who + ("성적의", "이수구분의"), who + ("성적의", "평가", "이수구분의")
        for terms, questions in (
            # 할 수 있는지만 물었으면 재수강 조건을 적은 조의 제목만 더한다.
            (who, (
                "성적이 D+ 나왔는데 다시 들을 수 있어?", "A0 받은 과목 재수강 돼?", "Can I retake a D+ class?", "재수강은 몇 점부터 돼? D+도 돼?", "친구가 D+인데 재수강한다던데 그게 돼?", "D+ 재수강 전문가 말이 맞아?",
                *(f"D+ {when}하면 {asked}" for when in ("재수강", "재수강을 ") for asked in ("되나?", "돼?", "될까?", "됨?", "됩니까?", "안 되나요?", "안돼?")),
                *(f"D+ 다시 들으면 {asked}" for asked in ("되나?", "돼?", "될까?", "됨?", "됩니까?", "안 되나요?", "안돼?")),
                # 사정으로 적었을 뿐인 평점과 성적
                "평점 2.3인데 D0 재수강 돼?", "평점 올리려고 D0 재수강하고 싶은데 가능해?", "어떤 성적이 재수강 돼? D0도 돼?", "시간이 남아서 D0 재수강하려는데 돼?", "기존 class에서 D0 받았는데 재수강 돼?",
                "My GPA is 2.3. Can I retake a D+ class?", "My GPA was 2.3. Can I retake a D+ class?", "With a GPA of 2.3, can I retake a D+ class?", "我的GPA是2.3，D+能重修吗",
                # 계절학기를 물었으면 무엇을 물었는지 뚜렷할 때만 더한다.
                "C0 받은 과목 계절학기에 다시 들으면 재수강으로 인정돼?",
                *(f"D+ 과목 {season}에 재수강하면 어떻게 돼?" for season in ("계절수업", "여름학기", "겨울 학기", "하계학기", "동계학기")),
                # 휴학 중에 계절학기로 재수강하는 것은 다른 일이 아니다.
                *(f"D+ 재수강을 {leave} 계절학기로 할 수 있어?" for leave in ("휴학 중에", "휴학생이", "휴학 기간에", "휴학 상태로")),
            )),
            # 재수강해서 받을 수 있는 성적
            (highest, (
                "재수강하면 A+ 받을 수 있어?", "F였던 과목 재수강인데 A+ 줄 수 있어?",
                *(f"D+ 재수강하면 {asked}" for asked in (
                    "최고 몇 점이야?", "최대는?", "상한 있어?", "만점 나와?", "가장 높은 성적은?", "아무리 잘해도 안 돼?", "열심히 하면?", "성적 제한 있어?", "점수 제한 있어?", "점수에 제한이 있어?", "어디까지 받아?", "몇 점까지 줘?", "무슨 성적까지 줘?", "무슨 학점까지 줘?", "얼마까지 받아?",
                    "어떤 등급까지 줘?", "어느 정도까지 줘?", "몇까지 나와?",
                )),
                *(f"If I retake a D+, {asked}" for asked in ("what is the highest?", "how high can I get?", "what's the maximum?", "what's the max?", "what's the best I can do?", "is there a cap?", "is it capped?")),
                "D+重修最高多少", "D+重修最多多少", "D+重修有上限吗", "D+ दोबारा लेने पर अधिकतम क्या?", "D+ दोबारा लेने पर सबसे अच्छा क्या?",
                *(f"D+ दोबारा लेने पर {most} क्या?" for most in ("ज़्यादा से ज़्यादा", "ज्यादा से ज्यादा", "मैक्सिमम")),
            )),
            # 계절학기를 물으면 바깥 자리가 둘뿐이라, 받을 수 있는 성적을 적은 항의 첫말까지 더한다.
            (highest + ("재수강한",), (
                "C0 과목 계절학기에 재수강하면 최고 몇 점이야?", "계절학기로 D+ 재수강하면 A+ 받을 수 있어?", "겨울학기에 D+ 재수강하면 A+도 나와?", "계절학기로 D+ 재수강할 수 있어? A+도 받을 수 있어?",
                "C0 과목 계절학기에 재수강하면 B+ 받을 수 있어?",
            )),
            # 종전 성적이 어떻게 되는지
            (old, (
                "C0 과목 계절학기에 재수강하면 예전 성적은?",
                *(f"C0 재수강하면 {asked}" for asked in (
                    "예전 성적은?", "예전 점수는?", "옛 성적은?", "옛날 학점은?", "이전 학점은?", "종전 기록은?", "기존 C는?", "원래 성적은?", "처음 성적은?", "전에 받은 성적은?", "두 성적 다 들어가?", "지워져?", "지우나요?", "없어져?", "없어지나요?", "없어짐?", "사라져?", "사라지나요?", "사라짐?", "높은 쪽으로 돼?", "낮은 쪽이 돼?", "높은 걸로 해 줘?", "높은 거로 돼?", "덮어써?", "복구돼?", "살려 줘?", "살아 있어?", "돌아가?", "돌아갈까?", "돌아간대?", "둘 중 뭐야?",
                    "C0도 남아요?", "C도 남아?", "기록은 그대로 남습니까?", "기록 남음?", "기록은 남는 거야?", "기록은 남을까?", "성적표에 남나요?", "성적은 남아?", "어느 성적이 들어가?", "어떤 성적이 반영돼?", "어느 성적이 인정돼?", "어느 성적이 남는 거야?",
                    "평점에 뭐가 들어가?", "평점 올라가?", "평점이 오르나요?", "평점은 바뀌어?", "평점도 변해?", "평점 평균이 다시 나와?", "평점 계산은?",
                )),
                *(f"If I retake a D+, {asked}" for asked in (
                    "will my GPA go up?", "what about the old grade?", "what about my previous grade?", "what about the original D?", "what about the first grade?", "what about the earlier grade?", "will it disappear?", "is it erased?", "is it replaced?", "is it removed?", "is it deleted?", "is it overwritten?",
                )),
                *(f"D+重修后{asked}" for asked in ("GPA会提高吗", "原来的呢", "之前的成绩呢", "旧成绩呢", "会取消吗", "会替换吗", "会覆盖吗")), *(f"D+ दोबारा लेने पर {asked}" for asked in ("पुराना ग्रेड?", "पिछला ग्रेड?", "हट जाएगा?")),
            )),
            # F를 받고 꼭 다시 들어야 하는지 물으면, 필수 과목은 이수하라는 조의 제목도 더한다.
            (who + ("교육과정의", "이수"), (
                "F 받은 전공필수 꼭 재수강해야 돼?", "교양필수 F인데 재수강 안 하면 졸업 못 해?", "전필 에프 떴는데 재수강 의무야?", "I failed (F) a required course. Do I have to retake it?", "F 받은 교양 꼭 재수강해야 돼?", "F인데 전필 아니면 꼭 재수강해야 돼?",
            )),
            (who, ("D+ 받은 전공필수 꼭 재수강해야 돼?", "F 받은 전공필수 재수강 돼?", "F 받은 과목이 없어졌는데 재수강 돼?")),
            # 그 과목이 없어졌으면 교육과정이 바뀐 때를 적은 조를 앞에 오게 한다.
            (who + ("교육과정의", "이수", "변경시의"), ("F 받은 전공필수가 없어졌는데 꼭 재수강해야 돼?", "The required course I got an F in was discontinued. Must I retake it?")),
            # 다시 들어서 받을 F는 아직 받은 성적이 아니다.
            (both, ("D+인데 재수강하면 F가 나올까? 꼭 재수강해야 돼?",)),
            # 예전 성적을 물었으면 받고 싶은 성적은 사정이다. 받을 수 있는 성적을 적은 조까지 보내니 「삭제되지 않습니다」라고 답했다.
            (old, ("재수강해서 A0 받으면 예전 D+는 지워져?", "재수강 후 A+를 취득하면 기존 C0는 삭제돼?", "계절학기로 D+ 재수강해서 A+ 받으면 예전 성적은 지워져?", "If I retake it and get an A0, will my old D+ disappear?")),
            # 재수강한 뒤의 일인데 둘 가운데 무엇인지 모르겠으면 둘 다 더한다. 둘 다 물었을 때도 그렇다.
            (both, (
                "D+ 재수강하면 성적표에 두 번 다 나와?", "D+ 재수강을 하면 뭐가 바뀌어?", "D+ 재수강 마치면 어떻게 돼?", "D+ 재수강 끝나면 어떻게 돼?", "D+ 재수강해서 또 떨어지면?", "D+ 재수강했는데 또 떨어지면?", "재수강한 과목은 D+가 또 더해져?", "D+ 재수강에서 시험을 잘 보면?", "D+ 재수강하다 또 떨어지면?", "재수강 결과가 D+로 똑같으면?",
                "재수강 전 D+도 보여?", "D+ 재수강 후 어떻게 돼?", "D+ 재수강 뒤에는 어떻게 돼?", "D+ 재수강 시에 뭐가 달라?", "D+ 재수강 후에도 보여?", "D+ 재수강 후엔?", "D+ 재수강 뒤에 보여?",
                "D+ 다시 들으면 학점이 두 번 들어가?", "D+ 다시 들어서 또 떨어지면?", "D+ 다시 들었는데 또 D+면?", "D+ 또 들으면 두 번 들어가?", "D+ 한 번 더 들으면 두 번 들어가?", "D+ 두 번째 들으면 두 번 들어가?",
                "재수강 B+까지만 받을 수 있다던데 맞아?", "D+ 재수강하면 최고 몇 점이고 예전 성적은 없어져?",
            )),
        ):
            for question in questions:
                with self.subTest(question=question):
                    self.assertEqual(retake_terms(question), terms)

    def test_other_questions_are_searched_as_before(self):
        for question in ("D+ 재수강을 휴학 중에 할 수 있어?", "계절학기에 D+ 재수강하고 휴학하면 어떻게 돼?", "재수강 신청은 언제 해?", "D+ 받으면 학점 인정돼?", "C언어 재수강 어떻게 해?", "평점 2.3인데 재수강 돼?", "휴학은 몇 학기까지?"):
            with self.subTest(question=question):
                self.assertEqual(retake_terms(question), ())
        self.assertEqual(search_query("재수강 신청은 언제 해?"), "재수강 신청")

    def test_grade_and_retaking_may_stand_on_two_lines(self):
        question = "성적이 D+ 나왔어요\n다시 들을 수 있나요?"
        self.assertTrue(search_query(question).endswith("\n재수강 수강신청과목"))
        self.assertEqual(self.found_first(question), "제12조")
        # 한 줄에 이미 있는 말은 더하지 않는다.
        self.assertEqual(search_query("D+ 과목 재수강 돼?").split("\n")[-1], "수강신청과목")

    def test_article_with_the_condition_comes_first(self):
        self.assertEqual(self.found_first("성적이 D+ 나왔는데 재수강 되나요?"), "제12조")
        self.assertEqual(self.found_first("D+ 받은 거 다시 들을 수 있어?"), "제12조")

    def test_condition_stays_when_the_question_also_asks_what_graduating_takes(self):
        """졸업에 필요한 것을 통째로 물으면 그 목록을 적은 조만 AI에 보낸다(`graduation_words`). 등급의 재수강도 물었으면 그 조건을 적은 조가 함께 간다."""

        source = STARLIGHT["source"] + "제16조(졸업요건) 달빛 봉사를 마친 자가 졸업한다.\n제17조(졸업학점) 졸업학점은 백 학점으로 한다.\n제18조(수업연한) 수업연한은 여섯 해로 한다.\n"
        retrieval = build_regulations_retrieval([{**STARLIGHT, "source": source}]).chat_retrieval
        listed = {"제16조", "제17조", "제18조"}
        for question, expected in (("졸업요건 알려줘", listed), ("졸업요건 알려줘. D+ 받은 거 다시 들어도 돼?", {"제12조", *listed})):
            with self.subTest(question=question):
                citations = retrieval.build_result(question, None, relaxed=True)["citations"]
                self.assertEqual({re.match(r"제\d+조", citation["article_path"])[0] for citation in citations}, expected)

    def test_seasonal_question_about_the_highest_grade_finds_both_articles(self):
        """계절수업의 조가 다섯 자리를 모두 차지해도, 재수강 조건을 적은 조와 받을 수 있는 성적을 적은 조가 함께 든다."""

        season = [f"제{number}조(계절수업의 {title}) 계절수업의 {title}은 학기마다 정한다. 계절수업의 성적은 따로 알린다." for number, title in enumerate(("수강대상", "수강신청", "개설", "학점", "시간", "안내"), 21)]
        source = STARLIGHT["source"].replace("제10조", "제1장 별빛 수업\n제10조", 1) + "제2장 계절수업\n" + "\n".join(season) + "\n"
        retrieval = build_regulations_retrieval([{**STARLIGHT, "source": source}]).chat_retrieval
        for question, beside in (
            ("계절학기로 D+ 재수강하면 A+ 받을 수 있어?", {"제12조", "제13조"}),
            # 외국어 질문은 한국어 검색어로 찾는다. 모델이 「성적평가」를 붙여 적었으면 「평가」를 다시 더하지 않는다.
            (keep_retake("If I retake a D+, can I get an A+?", "계절학기 재수강 성적평가"), {"제12조", "제13조"}),
            # 받을 성적을 묻지 않았으면 바깥 자리는 하나다.
            ("D+ 받은 과목 계절학기로 재수강할 수 있어?", {"제12조"}),
            ("계절학기 수강 신청은 어떻게 해?", {"제12조"}),
        ):
            with self.subTest(question=question):
                citations = retrieval.build_result(question, None, relaxed=True)["citations"]
                self.assertEqual(len(citations), 5)
                self.assertEqual({re.match(r"제\d+조", citation["article_path"])[0] for citation in citations if "계절수업" not in citation["section"]}, beside)

    def test_foreign_question_keeps_what_the_search_words_lost(self):
        question = "I got a D+ last term. Can I take the course again?"
        self.assertEqual(keep_retake(question, "재수강 학점 인정"), "재수강 학점 인정 수강신청과목")
        self.assertEqual(keep_retake(question, "과목 다시 신청"), "과목 다시 신청 재수강 수강신청과목")
        # 검색어에 이미 있거나 등급을 대지 않은 질문이면 그대로다.
        self.assertEqual(keep_retake(question, "D+ 재수강 가능"), "D+ 재수강 가능")
        self.assertEqual(keep_retake("Can I take the course again?", "재수강 가능"), "재수강 가능")
        # 검색어가 다른 일을 가리키면 재수강은 사정일 뿐이다.
        self.assertEqual(keep_retake(question, "재수강 신청 기간"), "재수강 신청 기간")
        self.assertEqual(keep_retake(question, "휴학 재수강 성적"), "휴학 재수강 성적")
        # 「복수전공 재수강」은 그 전공에서 들은 과목의 재수강이고, 「재수강 복수전공」은 복수전공을 물은 것이다.
        for words, kept in (
            *((f"{major} 재수강", True) for major in ("복수전공", "복수 전공", "부전공")), ("부전공 과목 재수강 가능 여부", True),
            ("재수강 복수전공", False), ("복수전공 신청 재수강", False), ("복수전공 재수강 신청 기간", False),
        ):
            with self.subTest(words=words):
                self.assertEqual(keep_retake(question, words), words + " 수강신청과목" * kept)
        # 휴학 중에 계절학기로 재수강하는 것은 다른 일이 아니다.
        self.assertEqual(keep_retake(question, "휴학 계절학기 재수강"), "휴학 계절학기 재수강 수강신청과목")
        self.assertEqual(keep_retake(question, "휴학 계절학기 재수강 신청 기간"), "휴학 계절학기 재수강 신청 기간")
        # 계절학기를 물었는지는 한국어 검색어로도 안다.
        self.assertEqual(keep_retake("If I retake a D+, can I get an A+?", "계절학기 재수강 성적"), "계절학기 재수강 성적 수강신청과목 성적의 평가 재수강한")
        self.assertEqual(keep_retake("If I retake a D+, what happens?", "계절학기 재수강"), "계절학기 재수강 수강신청과목")
        # 원래 질문에 재수강이라는 말이 없어도 검색어에 있으면 더한다.
        self.assertEqual(keep_retake("D+, may I enroll a second time?", "과목 재수강"), "과목 재수강 수강신청과목")

    def test_foreign_question_reaches_the_search_with_the_added_words(self):
        searched = []

        def search(query):
            searched.append(query)
            return found(WHO)

        transport = CallsTransport(sse(delta(content="재수강 학점 인정")), sse(delta(content="According to Article 3, you can.")))
        chat = AiChat(SETTINGS, transport=transport)

        async def collect():
            return [event async for event in chat.localized_events("I got a D+. Can I take it again?", "fast", search, lang="en")]

        run_without_sockets(collect())
        self.assertEqual(searched, ["재수강 학점 인정 수강신청과목"])
        self.assertIn("D+는 「B0 등급 이하」에 든다.", transport.calls[1]["messages"][1]["content"])


if __name__ == "__main__":
    unittest.main()

"""등급을 대고 재수강을 물은 질문을 가리는 파일(`app/services/retake_question.py`)을 네트워크 없이 확인한다.

견준 줄은 그것을 물은 질문에만 붙어야 한다. 그래서 여기서는 확실한 질문을 알아보는지와, 닮기만 한 질문은 이 파일이 없을 때와 똑같이 두는지를
함께 본다. 규정과 학생은 지어낸 것이다.
"""

import re
import time
import unittest
from datetime import date
from unittest.mock import patch

from api.regulation_app import build_regulations_retrieval

from app.services.chat_relevance import search_query
from app.services.course_diagnosis import GRADE_POINTS
from app.services.retake_question import GRADES, keep_retake, plain, read, retake_terms, seats_beside_season, with_retake_terms, written_grades


# 외국어 질문은 모델이 만든 한국어 검색어와 함께 읽는다.
WORDS = "재수강 가능 여부"
SIGNING_UP = "재수강 신청"  # 외국어 질문의 검색어가 이러면, 꼭 해야 하는지를 물은 것인지 말투만으로 가린다.


def level(question, words=WORDS):
    reading = read(question, words)
    return "모름" if reading is None else "확실" if reading.sure else "곁"


def grades(question, words=WORDS):
    """읽은 등급. 재수강해서 받을 성적이면 뒤에 *를 붙인다."""

    reading = read(question, words)
    return " ".join(grade + "*" * hoped for grade, hoped in reading.grades) if reading else ""


def each(template, words):
    """`|`로 나눈 말을 하나씩 넣은 질문들. 규칙에 적은 말이 저마다 쓰이는지 본다."""

    return tuple(template.format(word) for word in words.split("|"))


class WrittenGradesTests(unittest.TestCase):
    def assert_written(self, cases):
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(" ".join(grade for grade, _, _ in written_grades(plain(question))), expected)

    def test_order_of_grades_agrees_with_the_points(self):
        self.assertEqual(GRADES, tuple(sorted(GRADE_POINTS, key=GRADE_POINTS.get, reverse=True)))

    def test_grades_are_read_however_they_are_written(self):
        self.assert_written((
            ("D+ 받은 과목", "D+"), ("통계학A0받음", "A0"), ("b0인데다시들을수있나요", "B0"), ("Ｃ＋도", "C+"), ("교양 글쓰기 B0..", "B0"), ("성적표에 C°라고 돼 있는 과목", "C0"),
            ("씨쁠이랑 비제로 있는데", "C+ B0"), ("에이 제로인데, D플러스인데", "A0 D+"), ("시쁠 나왔고 성적이 D 플러스인 것도", "C+ D+"), ("디뿔, 비 쁠러스", "D+ B+"), ("디플, C쁠러스", "D+ C+"), ("에쁠 받은 전공", "A+"), ("회로디쁠인데", "D+"), ("전공에이뿔인데", "A+"),
            ("비제론데", "B0"), ("성적이 C쁠, 성적이 D뿔, 성적이 B제로", "C+ D+ B0"),
            ("C0하고 F 받은 과목", "C0 F"), ("에프 맞으면", "F"), ("전공에프떴는데", "F"), ("D+/F 받은 과목", "D+ F"), ("F 반드시", "F"),
            ("C + 받은 과목", "C+"), ("D + 과목", "D+"), ("CO 받았는데", "C0"), ("DO인데", "D0"), ("BO 과목", "B0"), ("DO 재수강 돼?", "D0"), ("DO는 뭐야?", ""),
            ("got a C+ and a d0", "C+ D0"), ("got a D plus, had an A zero", "D+ A0"), ("I got a grade of D+", "D+"),
            ("数据结构考了个C+，物理是F，成绩是B加，D零", "C+ F B+ D0"), ("मुझे डी प्लस मिला, F भी, सी ज़ीरो", "D+ F C0"),
        ))

    def test_a_single_letter_is_read_only_beside_a_word_about_grades(self):
        self.assert_written((
            *((f"C{rest}", "C") for rest in (
                " 받았는데", "를 맞았는데", "밖에 못 받았는데", "는 안 준다던데", " 나왔는데", " 떴는데", " 뜬 과목", " 찍혔는데", " 주셨는데", " 주신 과목", " 줬는데", " 준 과목", " 나온 과목", " 나오면", " 나와서", " 나올 것 같은데", " 뜨면",
                " 성적", " 등급", "면 전공이라도", "인데", "라서", "라도", "였는데", "여도", " 이하만", " 이상은", " 미만만", " 초과는", "부터", "까지만", " 밑으로", " 아래", " 하나 있는데", "은 받았는데", "이 나왔는데", "가 떴는데", "을 받았는데", "도 받았는데", " 나옴", " 뜸", " 찍힌 과목", " 찍혀서",
            )),
            *((f"I got a C {rest}", "C") for rest in ("for it", "last year", "from him", "and left", "in it")), *((f"my grade was a B{rest}", "B") for rest in (" but", ".", "!", ")")), ("B, C 받은 거", "B C"),
            ("성적이 A로 나왔는데", "A"), ("성적: D", "D"), ("점수는 D", "D"), ("등급 C", "C"), ("학점 C", "C"), ("B학점인데 D 뜬 과목은?", "B D"), ("예전 C는 빼고", "C"), ("옛날 C은 빼고", "C"), ("기존 C가 있는데", "C"), ("원래 C도 있는데", "C"), ("원래 C이 있는데", "C"), ("재수강하면 기존 C는?", "C"),
            ("에이 받은 거", "A"), ("비 받았는데", "B"), ("씨 학점", "C"), ("디 나온 과목", "D"), ("씨 나오면", "C"), ("씨 뜬 과목", "C"), ("디 떴는데", "D"),
            ("B랑 C 받은 거", "B C"), ("B하고 C 받은 거", "B C"), ("B와 C 성적", "B C"), ("B나 C면", "B C"), ("A랑 B랑 C랑 D 받았는데", "A B C D"), ("B랑 C+", "B C+"), ("B랑 C0는", "B C0"), ("C랑 D+도 되고 B랑 C 프로그래밍은", "C D+"),
            ("I got a C and an A", "C"), ("I had a C", "C"), ("my grade was a B", "B"), ("my grade is C", "C"), ("a grade of C", "C"), ("a C grade", "C"), ("an A grade", "A"), ("I received a C in calculus", "C"), ("if I get a C", "C"), ("I have a C", "C"),
            ("我得了B，成绩是C", "B C"), ("成绩为D", "D"), ("成绩是D零", "D0"), ("拿了D，考了个C", "D C"), ("मेरा B ग्रेड है, C मिला, D आया", "B C D"), ("C मिली, D आई", "C D"),
            # 성적임을 알려 주는 말이 없으면 읽지 않는다.
            ("C 재수강 돼?", ""), ("C도 다시 들을 수 있어?", ""), ("C 몇 개 있는데", ""), ("I got a grade", ""), ("What grade is it?", ""),
        ))

    def test_other_letters_and_numbers_are_not_grades(self):
        self.assert_written((question, "") for question in (
            *(f"C {rest}" for rest in ("맞는지", "맞죠", "맞지", "맞나요", "맞춰")), *(f"성적 C{rest}" for rest in ("언어", " 프로그래밍", " 코딩", "동", "반", "형", "관", "조", "팀", "급", "#", "-1", "++", "AD", "1", " programming", " language", " class", " section", " building")),
            "C언어", "3학점 A과목", "3 학점 A과목", "A반", "MBA 받은 교수님 수업", "3D 뜬 과목", "TACO 받은", "레이저 B", "C0DE 수업", "B플랜", "B플랫폼", "B플레이", "1F 강의실", "F-4 비자", "알에프 회로", "에프엠 방송", "에프앤비", "C++", "C#", "AutoCAD+ 수업", "작년에 A반이었는데 B반에서", "F동 강의실 수업", "B01호 수업", "CO2 수업", "D-day 며칠 전에",
            "예전 A 교수님 수업", "기존 A과목을", "실험 B 준비물", "교육비 받은", "비 오는 날", "일반화학 B 대신 일반화학 A로", "학점 망해서 Plan B로", "비타민C의 화학", "대학영어 B", "일반화학 A는", "혹시 A 과목 대신 B 과목으로", "비학점 과목", "비 학점 과목", "박 씨 받은", "노트북 A/S", "f(x) 문제", "T/F 문제",
            "P/F 과목", "F4 비자인데", "준비 플러스", "수업에 플러스 되는", "디플로마", "에프터스쿨", "티에프 과목", "피디에프 파일", "에스에프 소설", "씨쁠쁠 수업", "씨뿔뿔 수업", "씨플러스플러스 수업", "B랑 C++ 수업", "씨에프 촬영", "유에프오 동아리", "P.F 과목", "F=ma 문제", "I have an F visa", "英语考了B级", "평점 2.3인데", "60점 받았는데", "4.5 만점에 2.0", "재수강 A부터 Z까지 알려줘",
            "I had a C programming class", "Section B", "I have a D-2 visa", "Is there a grade limit?", "I got a zero on the final", "a plus point", "我是B班", "是B楼", "我的签证是D-2",
        ))


class SureQuestionTests(unittest.TestCase):
    def assert_level(self, expected, questions, words=WORDS):
        for question in questions:
            with self.subTest(question=question):
                self.assertEqual(level(question, words), expected)

    def test_questions_that_name_a_retake(self):
        self.assert_level("확실", (
            *(f"D+인데 {asked}" for asked in (
                "재수강 돼?", "제수강 되나요?", "리수강 되나요?", "재이수 가능?", "재수깡 ㄱㄴ", "재수겅 돼?", "재수 되나요", "재수 돼?", "재수 가능?", "재수ㄱ?", "학점 세탁 돼?", "성적 세탁 돼?", "리테이크 되나", "리트라이 가능?", "재수강 되는 성적이야?", "재수강 대상인가요?", "재수강 자격 있어?", "재수강", "재수강 되는지 궁금합니다", "재수강할수있나용", "재수강 신청 버튼이 안 눌려요", "재수강 쌉가능?", "retake 하고 싶음", "턱걸이로 통과한 거라 재수강 못 하는 거야?",
            )),
            # 재수강할 수 있는지 바로 물었으면 앞뒤의 사정에 모르는 말이 있어도 된다.
            "두바이에서 인턴하느라 D+ 받았는데 재수강 돼?", *each("D+도 재수강 {} 장학금 때문에요", "되나요|되나여|될까요|되는가요|됩니까|합니까|할 수 있습니까|대상입니까|될까|할까|들을까|대상일까|시켜 줄까|되죠|되냐|되나|할 수 있나|할 수 없나"), "D+ 재수강 돼? 엄마가 별빛축제 전에 꼭 알아 오래", "휴학 중인데 복학하면 D+ 받은 과목 재수강 돼?", "복학했는데 D+ 받은 과목 재수강 돼?", "장학금 때문에 D+ 재수강하려는데 돼?", *each("{} D+ 받은 과목 재수강 돼?", "등록금 때문에 학점 올려야 하는데|졸업 학점 다 채웠는데|졸업학점을 다 채웠는데|지금 재수강 신청하려고 하는데|지금 신청하려는데"),
            *each("{} D+ 받았는데 재수강 돼?", "수업 안 듣고 놀다가|학교 안 나가고|학교 안 가고|이의신청 했는데도|이의 신청 했는데|알바랑 겹치는 바람에|교수님이 깎아 주셔서|교수님이 내려 주셨는데"),
            *each("{} 재수강하고 싶은데 D+도 돼?", "다음 학기에 꼭|이번에 무조건"), "실습이랑 겹쳐서 F 받았는데 재수강 돼?", "지금 D+인데 재수강 신청 돼?", "졸업하고 싶은데 D+ 재수강 돼?", "별빛축제 가요 D+ 재수강 돼?", "C0인데 재수강 때리면 세탁 가능?", "재수강하면 두 번 다 남아? D+야", "이전 과목 D+ 재수강 돼?", "D+ 결과를 바꾸고 싶은데 재수강 돼?", "재수강이 처음입니다. 별빛역학에서 D0를 받았는데 신청 자격이 있을까요?", "D+ 과목이 성적표에 안 보이는데 재수강 돼?", "D+ 재수강하면 새 성적으로 바뀌어?", "결석이 많아 F 받았는데 재수강 돼?", "학사경고 받았는데 D0 재수강 돼?", "늦은 나이에 공부하는데 D+ 재수강 돼?", "과제를 늦게 내서 F 받았는데 재수강 돼?", "시험을 놓쳐서 F 받았는데 재수강 돼?", "별빛축제 하느라 망한 D+ 학점 세탁 되나요?", "언제 떴는지 모르는 D+ 재수강 돼?", "D+ 과목이 몇 개 있는데 재수강 돼?", "취소한 과목 말고 D+ 받은 거 재수강 돼?",
            "재수강하고 싶은데 3학점짜리 D+야. 돼?", "D+ 재수강 전과목 다 돼?", "친구는 재수강 승인이 났대. D+도 돼?", "친구는 재수강 승인 나왔대. D+도 돼?",
            # 재수강한 뒤의 일
            "재수강하면 D+는 언제 없어져?", "재수강하면 D+는 언제 지워져?", "재수강하면 D+는 언제 사라져?", "D+ 재수강하면 언제 취소돼?", "D+ 재수강하면 취소되나요?", "D+ 재수강하면 시험 잘 보면 뭐까지 나와?", "D+ 재수강하면 A0까지바께 안 줘?",
            "재수강은 상한이 있다던데 C+ 받은 별빛천문학 다시 들으면 어디까지 올릴 수 있어?",
            # 뒤에 묻지 않는 문장이 더 있어도 된다. 재수강할 수 있는지를 바로 물었으면 그 문장이 다른 일을 가리켜도 된다.
            "D+ 재수강하면 예전 성적은 없어져? 별빛축제 준비로 바빴어요.", "D+ 재수강하면 예전 성적은 없어져ㅠㅠ 별빛축제 준비로 바빴어요", "D+도 재수강 되나요 장학금을 0.1 차이로 놓쳤어요", 
            # 해 줄 수 있는지 물어도 할 수 있는지를 물은 것이다.
            "D+도 재수강 시켜 주나요 별빛축제 때문에요", "D+도 재수강 허락해 주나요 별빛축제 때문에요", "D+도 재수강 허락하나요?", "재수강 3학점 과목도 돼? D+야", "재수강하면 평점 깎아먹나요? D+예요", "C+ 과목 다시 수강해서 시험 만점 받으면 어디까지 올라가요?", *each("D+ 재수강하면 몇 학점까지 {}?", "받아|맞아|나와|줘|주나"), "D+도 재수강 받아 줘요?", "D+인데 별빛천문학 재수강 박을 수 있냐 별빛축제 때문에",
            "D+로 마쳤는데 갑자기 재수강하고 싶은데 실제로 돼요?", "성적표에 D+로 기재된 과목은 재수강이 되나요?", "막상 재수강하려니까 겁나는데 D+도 돼?", *each("D+인데 재수강 되는 성적{} 모르겠어요", "인 건지도|이라는지도|은지도|이 될지도|을 할지도|을지도"), "D+는 절대 재수강 안 된다고 조교님이 그러시는데 맞아요?", "별빛천문학이 겨울에 열리면 D+ 재수강 돼?", "재수강하면 D+ 지워짐?",
            "별빛가게 일을 그만뒀어요. D+ 떴는데 재수강 되나요?", "알바를 이제 그만둬서 D+ 재수강 돼?", "교수님이 바뀌어서 D+ 재수강하고 싶은데 돼?", "A+ 받은 과목을 재수강하는 사람도 있나요? 교수님이 바뀌어서 새로 배워 보고 싶은데 가능한지 궁금합니다.", "다른 학교는 B0도 재수강 된다던데 우리 학교는?", "다른 교수님은 B0도 재수강 된다던데 맞아요?", "시험 때 감기 걸려서 F 맞았는데 재수강 돼?",
        ))

    def test_questions_that_only_say_again(self):
        self.assert_level("확실", (
            *(f"D+ 받은 과목 {asked}" for asked in (
                "다시 들을 수 있어?", "다시 들을 수 있나요", "다시 공부할 수 있습니까?", "다시 배울 수 있어요?", "또 들어도 돼?", "다시 수강 가능?", "한 번 더 들을 수 있을까요?", "두 번째 듣는 거 가능해?", "다시 이수해도 돼?", "다시 신청해도 돼?", "또 신청해도 돼?", "다시 한번 들을 수 있나요?", "다시 못 들어요?", "다시 듣고 싶어", "다시 듣고 싶은데요...", "다시 들으면 최고 몇 점이야?", "다시 들으면 예전 성적은 없어져?",
            )),
            "성적이 D+ 나왔는데 다시 들을 수 있어?", "성적이 D+ 나왔어요\n다시 들을 수 있나요?", "다시 들을 수 있는 성적이야? D+인데", "별빛천문학 D+ 받았는데 다시 들을 수 있어?", "별빛천문학 D+ 다시 들을 수 있어?", "D+인데 다시 그 과목 들어도 돼?", "D+인데 다시 같은 수업을 들어도 돼?", "D+인데 또 이 강의 들을 수 있어?",
            # 다시 듣는다는 말이 든 마디 앞은 사정이라 모르는 말이 있어도 된다.
            *(f"D+ 받았는데 {reason} 다시 들을 수 있어?" for reason in ("별빛축제를 가고 싶은데", "별빛축제가 끝났고", "별빛축제가 있어서", "별빛축제가 끝나면", "별빛축제가 끝나니까", "별빛축제가 있거든요", "별빛축제가 있거든", "별빛축제가 있지만", "별빛축제가 있어요", "별빛축제가 있다", "별빛축제에 감ㅠㅠ", "별빛축제에 있음", "별빛축제임", "별빛축제에 가요,")),
            "별빛천문학 D+ 떴는데 다시 들을 방법 없을까요", "D+ 받은 별빛천문학 다시 들어도 되는지 모르겠어요", "D+ 과목 다시 들으면 되는 거 맞지", "D+ 기록 남아? 다시 들으면", "D+인데 다시 들을 수 있을까 별빛축제 때문에", "D+ 과목 한번만 더 들을 수 있어?", "D+ 과목 함 더 들을 수 있어?",
            # 과목 이름은 괄호 앞에 오거나 등급에 붙기도 한다.
            "별빛천문학(전공)을 D+로 통과했는데 다시 들을 수 있어?", "별빛천문학을 D+로 통과했는데 다시 들어야 하는 건지 모르겠습니다", "두 번째 듣는 사람한테는 A+ 안 준다는 말 사실인가요", "D+ 받은 과목 다시 들어도 돼", "D+ 받은 과목 다시 들어도 될지요", "D+였던 별빛천문학 다시 들으면 어떻게 돼?", "별빛천문학(D+) 다시 들어도 되나요?", "별빛천문학D+인데다시들을수있어?",
        ))
        self.assert_level("확실", (
            *each("D+ 받은 {} 다시 신청해도 돼?", "과목|수업|강의"), *each("D+ 받은 과목 다시 {}", "배우면 안 돼?|배울 수 있어?|들을 수 잇나"),
            # 물음표가 없어도 묻는 말이면 된다.
            *each("D+ 받은 과목 다시 들을 {}", "수 있을까|수가 있나|수는 있죠|수도 있나요|수 없나요"), *each("D+ 받은 과목 다시 들{}", "어도 괜찮을까요|으면 됨|어도 됩니까|을 수 있다는 게 사실인가요|어도 되는지 궁금합니다|으면 어디까지 줘요"), *each("D+ 받은 과목 다시 듣{}", "는 거 가능한지요|는 거 맞지|는 거 맞죠|는 거 맞나|고 싶다|고 싶음|고 싶습니다|는 거 되는지|는 거 ㄱㄴ"),
            # 다시 듣는다는 말이 든 마디는 이런 자리에서 시작한다.
            *each("D+ 받았는데 별빛축제에 감{} 다시 들을 수 있어?", "!|.|…|~|\n|ㅋ|ㅎ|ㅠ|ㅜ"), *each("D+ 받았는데 별빛축제{} 다시 들을 수 있어?", " 중인데|에 참가함"),
        ))
        # 다시 듣는 것이 그 과목인지 알 수 없거나, 다시 듣는 것이 되는지를 물은 말이 없다.
        self.assert_level("모름", (
            "A0 받은 수업 녹화 강의 다시 들을 수 있어?", "A+ 받은 과목 교수님 수업 또 듣고 싶은데 돼?", "D0 받은 과목 말고 다른 과목을 또 들어도 돼?", "F 받은 친구처럼 다시 들어도 돼?", "D+ 받은 과목이랑 비슷한 과목 또 들어도 돼?", "D+ 받은 과목 새로 들을 수 있나요?",
            "D+ 받았는데 방송 다시 들을 수 있어?", "D+ 받았는데 기숙사에 다시 들어가도 돼?", "D+ 받았는데 장학금 다시 신청해도 돼?", "D+인데 다시 들어온 날", "D+ 받은 과목 다시 듣고 싶어서요", "D+ 받은 과목을 다시 듣는 중이야",
            "D+인데 시험지 볼 수 있어요? 수업 다시 들으려고요", "D+인데 장학금 나와요? 수업 다시 들으려고요", *(f"D+ 받은 과목 {other} 다시 들을 수 있어?" for other in ("취소하고", "그걸로", "거기서", "녹화한 걸", "녹음한 걸", "영상으로", "인강으로", "유튜브로", "방송으로", "특강으로", "강연으로", "음악을", "노래를", "세미나로", "이름만 바꿔")),
            *each("D+ 받았는데 학교에 다시 들{} 돼?", "어가도|어간 게|어갈 때|어갔는데|어가면|어오면|어온 게|어올 때|어왔는데"),
        ))

    def test_whether_one_must_is_read_only_when_every_word_is_known(self):
        must = {(question, sure) for sure, questions in (
            (True, ("D+인데 꼭 재수강해야 돼?", "전필 F인데 재수강 꼭 해야 해?", "D+ 재수강 안 해도 돼?", "D+인데 다시 안 들어도 돼?", "D+ 그냥 둬도 돼? 재수강 귀찮은데", "별빛천문학 F인데 재수강 필수야?", "전공필수 과목은 아닌데 F 받았어. 꼭 재수강해야 돼?", "이제 4학년인데 전필 F 재수강 꼭 해야 돼?", "이제 졸업인데 전필 F 재수강 안 하면 안 돼?", "D+는 재수강하는 게 원칙이에요?")),
            (False, (
                "전필 F인데 별빛전형이라 꼭 재수강해야 돼?", "전필 F인데 커리큘럼 개정돼서 꼭 재수강해야 돼?", "전필 F인데 그 과목 이제 없대. 꼭 재수강해야 돼?", "전필 F인데 올해부터 안 가르친대요. 재수강 꼭 해야 돼요?", "전필 F인데 필수에서 빠졌는데 꼭 재수강해야 돼?", "전필 F인데 이제 졸업요건이 아니래. 꼭 재수강해야 돼?",
                *(f"전공필수 F인데 {gone} 꼭 재수강해야 돼?" for gone in (
                    "선택으로 바뀌었어.", "선택과목으로 바뀐 거야.", "전선으로 변경됐어.", "전선으로 됐어.", "교선으로 됐어.", "선택으로 되었어.", "올해부터 선택이래.", "이제 전선이래.", "이제 교선이래.", "현재는 필수가 아니래.", "이제 필수가 아닌 과목인데", "이제 필수 아님.", "이제 안 들어도 된대.", "이제 안 배워도 된대.", "이제 듣지 않아도 된대.", "이제 없대.", "필수에서 제외됐대.", "필수에서 빠져서", "필수에서 빠지면", "필수에서 빠질 거래.", "작년에 필수가 됐는데", "작년에 전필이 됐는데", "작년에 교필이 된 거야.", "교선으로 된 거야.", "이제 전필이 아니래.", "지금은 필수과목이 아니야.", "더 이상 필수가 아닌데", "더는 그 과목이 필수가 아니래.", "이제 선택이래.",
                )),
                # 등급 앞의 모르는 말은 과목 이름이지만, 이렇게 끝나면 이름이 아니라 사정이다.
                *(f"전필이 {gone} F 꼭 재수강해야 돼?" for gone in ("개정됐는데", "개정됐고", "개정돼서", "개정되면", "개정됐으니", "개정됐으며", "개정됐지만", "개정됐어요", "개정됐다")),
            )),
        ) for question in questions}
        for question, sure in must:
            with self.subTest(question=question):
                reading = read(question)
                self.assertEqual(bool(reading and reading.sure), sure)
                self.assertEqual(bool(reading and reading.must), sure)

    def assert_asks(self, name, expected, questions, words=WORDS):
        for question in questions:
            with self.subTest(question=question, name=name):
                self.assertEqual(getattr(read(question, words), name), expected)

    def test_whether_something_counts_as_a_retake_needs_every_word_known(self):
        # 묻는 것은 「들어도」 앞의 일이다. 그 일을 모르면 등급이 드는지를 답해 주어도 답이 되지 않는다.
        for counted in ("인정돼?", "쳐 줘?", "간주돼?", "취급돼?", "처리돼?", "들어가?"):
            self.assert_level("확실", (f"D+ 받은 과목 계절학기에 다시 들으면 재수강으로 {counted}",))
            self.assert_level("곁", (f"별빛천문학이 D+인데 달빛천문학을 들어도 재수강으로 {counted}",))
        self.assert_level("확실", ("별빛천문학이 D+인데 재수강으로 들으면 최대 몇 점이야?",))
        self.assert_level("곁", ("별빛천문학이 D+인데 달빛천문학을 들어도 재수강이라고 쳐 줘?",))

    def test_asking_whether_one_can(self):
        self.assert_asks("can", True, (
            *each("D+ 재수강{}", " 할 수 있어?|은 할 수 있어?|는 가능해?|이 가능해?|가 가능해?|도 가능해?|을 할 수 있어?|를 할 수 있어?| 신청 가능해?| 신청은 가능해?| 신청는 가능해?| 신청이 가능해?| 신청가 가능해?| 신청도 가능해?| 신청을 할 수 있어?| 신청를 할 수 있어?"),
            *each("D+ 재수강 {}?", "하고 싶은데 돼|해도 되나|해도 돼|해도 될까|해도 됨|해도 됩니까|안 되나|안 돼|안 될까|안 됨|안 됩니까|안 하면|안 해|안 할래|못 하나|못 해|못 할까|못 되나|불가야|대상이야|되나|돼|될까|됨|됩니까|허락해 주나|허용해 줘|받아 줄까|시켜 줍니까"), "D+ 재수강 ㄱ?",
            *each("D+ 받은 과목 다시 {}?", "수강 가능해|이수 가능해|들을 수 있어|들어도 되나|들어도 돼|들어도 될까|들어도 됨|들어도 됩니까|듣는 거 가능해|듣는 것도 가능해|듣는 게 가능해|듣는 거 되나|듣는 거 돼|듣는 거 될까|듣는 거 됨|듣는 거 됩니까"),
            "D+ 학점 세탁 가능해?", "D+ 재수강 자격은 뭐야?", *each("재수강하려는데 D+랑 B0 둘 중에 {} 돼?", "뭐가|어느 과목이"), *each("I got a D+. {}", "Am I eligible to retake it?|Am I allowed to repeat it?|Can I retake it?|Can I re-take it?|Can I repeat it?|Can I redo it?"), "D+能重修吗", "D+可以再重修吗", "D+ दोबारा ले सकते हैं?", "D+ फिर से ले सकते हैं?",
            # 한 번 재수강한 뒤 또 하겠다는 말도 되는지를 물은 것이다.
            "D+ 재수강해서 C+ 됐는데 또 신청해서 A0 노려도 괜찮아?",
        ))
        self.assert_asks("can", False, ("D+ 재수강하면 어떻게 돼?", "D+ 재수강하면 예전 성적은 없어져?", "D+ 재수강 후에는 어떻게 돼?", "What happens to my D+ after a retake?", "D+重修后原来的呢"))

    def test_asking_whether_one_must(self):
        self.assert_asks("must", True, (
            *each("D+ 재수강 {}?", "안 하면 돼|안 해|안 했는데 돼|안 할래. 돼|안 한 거 괜찮아|않으면 돼|하지 않으면 돼|할지 말지 고민인데 돼|말고 그냥 있어도 돼|생략해도 돼|스킵해도 돼|못 피하나|피하면 돼|피할 수 있어|해도 그만이야|원하는 사람만 해|자유야|내 맘이야|해야 돼|원칙이야|필수야|의무야|필요해|강제야|확정이야|빼박이야|국룰이야|하라고 해|하라던데 맞아|하라는데 맞아|선택이야"),
            *each("D+ 재수강 {} 안 하면 돼?", "꼭|반드시|무조건|굳이|절대|아예|그냥|걍|진짜|정말|계속|끝까지"), *each("D+는 재수강이 된대요. {}?", "꼭 해야 돼|반드시 해야 돼|무조건 해야 돼|굳이 해야 돼|굳이 안 해도 돼|꼭 할 필요 있어"),
            *each("D+ 받은 과목 다시 {}?", "안 들어도 돼|들어야 돼|꼭 들어야 돼|수강해야 돼|이수해야 돼"), *each("D+인데 {} 재수강해 돼?", "꼭|반드시|무조건|의무적으로|강제로"), "D+인데 꼭 다시 듣는 거야?",
            *each("D+ {} 돼? 재수강 귀찮은데", "그냥 둬도|걍 둬도|그대로 둬도|이대로 둬도|이 상태로 둬도|그냥 둘 수 있으면|그냥 둔 채로|그냥 놔둬도|그냥 냅둬도|그냥 버리면|그냥 버려도|그냥 묻어도|그냥 넘겨도"),
        ))
        self.assert_asks("must", True, (
            *each("I got a D+. {}?", "Do I have to retake it|Do I need to retake it|Must I retake it|Can I live without retaking it|If I don't retake it|Can I skip retaking it|Can I never retake it|Am I forced to redo it|Will they make me repeat it|Do they make you retake|Will they make us retake|Is a retake required|Is it mandatory|Is it compulsory|Am I obliged to|Am I obligated to|Is it necessary|Is it optional|Is there a way around it|Can I leave it|Can I live with it|Can I ignore it|Is it my choice|Is it my decision|Is it up to me"),
            *each("I got a D+. {}?", "Have I got to retake it|Do I gotta retake it|Am I supposed to retake it|Must we retake it|Should I retake it|Should we retake it|Should you retake it|Is it fine to not retake it|How do I avoid retaking it|Can I get out of retaking it|Am I stuck with retaking it|Is retaking a must|Can I just move on"),
            *each("I got a D+. Do I {} retake it?", "have to|really have to|have to actually|have to still|have to just|have to even|have to always|have to necessarily|have to go back and|need to really actually"), *each("I got a D+. {} retake it?", "Can I not ever|What if I don't bother|What if I don't want to"),
            *each("I got a D+. Do I {} again?", "have to sit through it|need to sit through it|have to go through it|have to attend it|have to do it|have to study it|have to enroll|have to enrol in it|have to sign up|have to start it"), *each("I got a D+. Do I have to do it {}?", "over|once more|a second time"), "I got a D+. Do I have to take it again?", "I got a D+. Am I required to repeat courses like this?", "I got a D+. Am I supposed to do it again?", "I got a D+. Am I forced to do it again?", "I got a D+. Have I got to do it again?",
            *each("D+{}", "不再修行吗|不重新修行吗|不用再上吧|不想再学，行吗|要不要再修|需要再上一遍吗|是不是要重修|是不是得再上|是不是重修|不用再重修吧"), *each("D+ मिला, {}?", "दोबारा करना मजबूरी है|दोबारा करना ही होगा|दुबारा लेना होगा|फिर से लेना चाहिए|रीटेक करना होगा|री-टेक होगा|रिपीट करना ही होगा|बिना दोबारा लिए चलेगा|बिना दुबारा लिए चलेगा|बिना उसे फिर से लिए चलेगा|बिना रीटेक चलेगा|बिना री-टेक चलेगा"),
            *each("D+{}", "必须重修吗|强制重修吗|，老师非让我重修|有重修义务吗|有必要重修吗|用得着重修吗|用不着重修吧|一定得重修吗|一定要重修吗|非重修不可吗|不重修行吗|不用重修吧|不管行吗|要不要重修|需要重修吗|要重修吗|得重修吗|一定要再上一遍吗|一定得再上一遍吗|有必要再上一遍吗"),
            *each("D+ मिला, दोबारा लेना {}?", "ज़रूरी है|जरूरी है|अनिवार्य है|अनिवार्य नहीं|अनिवार्य रूप से है|बाध्य है|पड़ेगा|पड़ता है|मेरी मर्जी है"), "D+ मिला, ऐसे ही छोड़ दूँ?", *each("D+ मिला, {} न लूँ तो?", "दोबारा|दुबारा|फिर से|रीटेक|री-टेक|रिपीट"), *each("D+ मिला, दोबारा {} लूँ तो?", "ना|नहीं"), *each("D+ मिला, {} बिना चलेगा?", "दोबारा किए|दुबारा लिए|फिर से लिए|रीटेक किए|री-टेक किए|रीटेक"),
        ), SIGNING_UP)
        # 다시 듣지 않겠다거나 누가 시킨다는 말. 「괜찮아」, 「될까」가 함께 있어도 할 수 있는지를 물은 것이 아니다.
        self.assert_asks("must", True, (
            *each("I got a D+. Is it okay if I {}?", "never sign up for it again|never enrol in it again|do not do the whole thing over|don't go there once more|never sign up|never enroll|dont go for another try|won't sit there a second time|wouldn't enroll in that class|isn't doing it again|didnt go over it again|doesnt do it again|shouldn't do it again|arent there again"),
            *each("I got a D+. Can I pass without {}?", "doing it over|another try|a second time"), *each("I got a D+. Could they {}?", "make me do it again|make us do it again|make you do it again"), "I got a D+. Can I be made to do it again?",
            "D+，重修用不着吧", *each("D+，{}可以吗？", "以后不再选这门课|不想再修|不打算再上|不重新来|不重学|不会重修|别再听了|不会再学"),
            *each("D+ मिला, {} चलेगा?", "दोबारा वह विषय न लूँ तो|दुबारा वह विषय न लूँ तो|फिर से उस कक्षा में ना जाऊँ तो|रीटेक कभी न करूँ तो|रिपीट मैं ना करूँ तो"),
            *each("D+ mila, {} to sakta hu?", "dobara na lu|dubara nahi lu|phir se kabhi na lu|wapas nahin karu|retake mat karu|repeat bina|bina dobara liye|bina dubara liye|bina phir se kiye|bina ye course wapas kiye|bina retake|bina repeat|re-take na karu"),
        ), SIGNING_UP)
        self.assert_asks("must", False, (
            *each("I got a D+. {}?", "I want to sign up again, possible|Can I do it again|May I enrol another time"), *each("D+，{}？", "能不能再修一次|可不可以再上一次|不能再修吗|不可以再选吗|是不是能再修|不给再修吗|不让再修吗|不许再修吗|不准再修吗|不要紧，再修行吗|别的课再修行吗"), *each("D+ mila, {}?", "dobara le sakta hu|phir se milega kya"),
        ), SIGNING_UP)
        self.assert_asks("must", False, (
            *each("I got a D+. {} if I retake it?", "Do I have to pay again|Do I have to wait|Do I need permission"), "I got a D+. Do I have to do something first? Can I take it again?", *each("D+{}", "重修要交钱吗|，我觉得重修好难吗"), "D+ मिला, फीस होगी?",
        ), SIGNING_UP)
        self.assert_asks("must", False, (
            "D+ 재수강하려고 꼭 물어볼 게 있어요",
            "D+ 재수강 필수 조건이 뭐야?", "D+ 재수강 필요 조건이 뭐야?", "D+ 재수강 필요 요건이 뭐야?", "D+ 재수강 선택 과목도 돼?", "D+ 재수강하면 예전 성적은 그대로 둬?", *each("D+ 재수강 그냥 {} 남아?", "두 번 다|둘 다"), *each("I got a D+ in a course required for my {}. Can I retake it?", "major"), *each("Can I retake a D+ in {}?", "a required course|a mandatory class|a compulsory subject|an optional class"), "想要重修D+，可以吗", "D+ मिला, अनिवार्य विषय दोबारा ले सकते हैं?", "D+ मिला, दोबारा नहीं ले सकते?",
        ))

    def test_a_foreign_question_is_about_the_duty_unless_it_tells_something_else(self):
        # 돌려 묻는 말은 다 적을 수 없다. 다른 것을 물었다는 말이 없으면 꼭 해야 하는지를 물은 것으로 본다.
        can = "Can|Could|May|Able|Possible|Allow|Allowed|Permit|Permission|Permitted|Let me|Lets us|Let you|Let him|Let her|Let them|Let students|Let people|Eligible|Enough|Too high|Option|Ok|Okay|Fine"
        again = "retake|re-take|retaking|redo|re-do|redoing|repeat|repeating|again|over|once more|one more|another|second time|sign up|enrol|enroll|enrolment"
        can_zh, again_zh = "能|可以|允许|同意|资格|符合|机会|行吗|行嘛|行不", "重修|重新|再修|再上|再听|再选|再学|刷"
        can_hi, again_hi = "सकता|मिलेगा|मिलता है|मिल सकता है|मिल जाएगा|मुमकिन|संभव|अनुमति|मना|चलेगा|पाऊँगा|हो जाएगा|लेने देंगे|sakta|sakti|milega", "दोबारा|दुबारा|दोहराना|फिर से|रीटेक|री-टेक|रिपीट|पुनः|एक और|dobara|dubara|phir se|wapas"
        self.assert_asks("must", True, (
            "I got a D+. Will anybody come after me for that?", "D+，系里会不会找我麻烦啊", "D+ मिला, मान लूँ कि पीछा छूट गया?", "老师给了我D+，重修的事怎么办？", "D+，可能重修吧？", "I got a D+. Just let it go, retake and all?",
            *each("I got a D+. {} this?", can), *each("I got a D+. So {}?", again), *each("D+，{}？", can_zh), *each("D+，{}？", again_zh), *each("D+ मिला, {}?", can_hi), *each("D+ मिला, {}?", again_hi),
        ))
        self.assert_asks("must", False, (
            *each("I got a D+. {} I retake it?", can), *each("I got a D+. Can I {}?", again), *each("D+，重修{}？", can_zh), *each("D+，能{}？", again_zh), *each("D+ मिला, दोबारा {}?", can_hi), *each("D+ मिला, {} मिलेगा?", again_hi),
            *each("D+给{}吗？", "重修|再修|上第二次，重修|选第二次，重修"), "I got a D+. How high may it go?", "I got a D+. What happens to the old grade?", "I got a D+ and want an A0.",
        ))
        for words in ("신청", "방법", "성적 반영", "성적 표기", "성적 표시", "성적 기록", "성적 처리", "성적 유지", "성적 취소", "평점 계산", "평점 산출", "평점 산정", "평점 산입", "상한", "상한선", "한도", "최고 성적", "최저 성적", "이전 성적", "기존 성적", "종전 성적", "결과"):
            self.assert_asks("must", False, ("I got a D+. What then?",), f"재수강 {words}")
        for words in ("재수강 의무", "재수강 면제"):
            self.assert_asks("must", True, ("I got a D+. Can I retake it?", "I got a D+. What happens to the old grade?"), words)

    def test_the_old_grade_in_foreign_questions(self):
        self.assert_asks("old", True, (
            *each("I got a D+. What about the {}?", "old grade|previous grade|original grade|first grade|earlier grade|old D+|first C0"),
            *each("D+ मिला, {} रहेगा?", "पुराना ग्रेड|पुरानी अंक सूची|पुराना नंबर|पुराने मार्क्स|पुराना रिकॉर्ड|पुराना D+|पिछला ग्रेड|पहला ग्रेड|पहली ग्रेड|पहले वाला ग्रेड|पुराने वाले ग्रेड|पिछले वाला ग्रेड"),
            *each("D+ mila, {} rahega?", "purana grade|purane marks|purana D+|pichhla grade|pehla grade|pehli grade|pehle wala grade|purane wale grade|pichhli wali grade"), *each("D+重修后，原来{}还在吗？", "的成绩|那个D+"),
        ))
        # 「지난 학기」, 「첫 시도」의 말이다.
        self.assert_asks("old", False, (
            *each("I got a D+ on my {}. Can I retake it?", "first attempt|first day"), *each("{} में D+ मिला, दोबारा ले सकता हूँ?", "पिछले सेमेस्टर|पिछले course|पहले साल"), *each("{} me D+ mila, dobara le sakta hu?", "pichhle semester|pichhle course|pehle saal"),
            *each("{} आया था, दोबारा ले सकता हूँ?", "पहले D+|मुझे D+"), *each("{} mila tha, dobara le sakta hu?", "pehle D+|D+ wala grade"), *each("我原来{}D+，能重修吗？", "是|得了|拿了|考了"),
        ))

    def test_a_foreign_question_with_a_condition_is_left_alone_only_for_a_failed_course(self):
        for condition in ("but the course is new", "however it is a small class", "since it is a small class"):
            with self.subTest(condition=condition):
                self.assertIsNone(read(f"I got an F, {condition}. Do I have to retake it?", WORDS))
                self.assertTrue(read(f"I got a D+, {condition}. Do I have to retake it?", WORDS).must)
                self.assertIsNone(read(f"I got an F and a D+, {condition}. Do I have to retake them?", WORDS))
                self.assertFalse(read(f"I got an F, {condition}. Can I retake it?", WORDS).must)

    def test_the_failed_course_is_required_only_when_it_is_said_beside_the_grade(self):
        self.assert_asks("required", True, (
            *each("{} F인데 꼭 재수강해야 돼?", "전공필수|전공 필수|교양필수|지정필수|MSC필수|필수과목|필수 교과목|필수 전공|필수 교양|필수교양|전필|교필|전공필수 과목에서|전필 두 과목"), *each("F{} 재수강 꼭 해야 돼?", " 전필|인 전필| 받은 전필| 맞은 전필| 나온 전필| 뜬 전필|, 전필인데| 받은 그 전필| 떴는데 이거 전필이야.| 떴는데 이건 전필이야.| 떴는데 이게 전필이야.| 떴는데 그거 전필이야.| 떴는데 그건 전필이야.| 떴는데 그게 전필이야."),
            *each("I got an F in a {}. Must I retake it?", "required course|core class|compulsory subject|mandatory course|required math course"), "必修课得了F，必须重修吗", *each("{} में F, दोबारा लेना ज़रूरी है?", "अनिवार्य विषय|अनिवार्य गणित कोर्स|कोर कोर्स"),
        ))
        self.assert_asks("required", False, (
            *each("{} F인데 꼭 재수강해야 돼?", "교양|선택과목|전선|교선|일선|전필은 아닌데|전필은 아니고|전필 아님.|전필은 아닙니다.|전필 말고 교양|전공필수 과목은 아닌데|전공필수 수업은 아닌데|전필은 다 들었고|전필은 통과했고 교양|전필만 다 들었는데 교양|전필인지 모르는|전필 빼고|전필 외에|전필 이외에|전필 이외"), "전필은 통과했고 교양 F는 재수강 안 해도 되지?", "교양 F인데 전필만 꼭 재수강해야 되는 거 아니야?", "전필 F는 이미 재수강했는데 교양 F도 재수강 꼭 해야 돼?", "F 받은 게 전필인지 교양인지 모르겠는데 재수강 꼭 해야 돼?", "전필 D+인데 꼭 재수강해야 돼?", "전필 F인데 재수강 돼?", "F 떴는데 다른 전필은 통과했어. 꼭 재수강해야 돼?", "F 받은 교양 꼭 재수강해야 돼?",
            *each("I got an F in a {}. Must I retake it?", "non-required course|non required course|course required for this|course required to do this|course required that term"), "I got an F and a D+ in required courses. Do I have to retake them?", "I got an F in a required course. Can I retake it?", *each("I got an F. Is {}? Do I have to retake it?", "retaking required for a class like that|it required that a class like that be retaken"), *each("전필 대신 {} F인데 꼭 재수강해야 돼?", "선택|전선|교선|일선|교양"), "전필은 통과, 교양 F는 꼭 재수강해야 돼?", *each("전필은 {} F 하나는 꼭 재수강해야 돼?", "통과했고|통과했는데|통과해서|통과하면"), "F인데 전필만 꼭 재수강해야 되는 거 아니야?", "교양 F인데 전필처럼 꼭 재수강해야 돼?",
        ))

    def test_letters_that_are_not_the_grade_of_a_course(self):
        self.assert_level("모름", (
            "전체 평점 B0예요. 재수강 가능해요?", "평균이 B0인데 재수강 돼?", "총점 B+인데 재수강 가능?", "분반 A인데 재수강 돼?", "작년에 B 받은 레벨테스트 재수강 돼?", "레벨은 B0인데 재수강 되나요?", "과제 A0 받았는데 재수강하면 또 내야 돼?", "중간고사 F 맞았는데 재수강 돼?", "출석은 A+인데 재수강 돼?", "토익 점수 A0인데 재수강 돼?",
            "F 받은 적 없는데 재수강 돼?", "F는 아닌데 재수강 돼?", "F가 없는데 재수강 돼?", "A+ 받은 선배가 재수강 추천하던데 돼?", "F 받은 친구가 재수강한대", *each("{} B0인데 재수강 돼?", "평점|평균|총점|분반|레벨|수준|단계|트랙|유형|타입|영역|코드|건물|강의실|테스트|고사|시험|퀴즈|과제|레포트|발표|출석|실기|면접|토익|토플|텝스|오픽|토픽|비자|혈액형|정답|플랜|섹션|기말|중간|리포트|팀플|숙제|쪽지|반|조|팀|동|답"), *each("{} C+인데 재수강 돼?", "전체 학점이|총 학점이|전체 성적|총점수"),
            *each("과제{} B0인데 재수강 돼?", "는|가|를|도|로|에|에는|에서|에서는|라|이라| 점수| 성적은| 학점| 결과가"), *each("시험{} B0인데 재수강 돼?", "은|이|을|으로"),
            *each("F {} 없는데 재수강 돼?", "받은 적|맞은 적|나온 적|뜬 적|받은 거|받은 것|받은 게|받은 건|받은 적은|받은 적이|받은 적도|받은 것만"), *each("F{} 재수강 돼?", "는 아니고 D+인데|는 아님.|말고 D+인데"), *each("작년에 F {} 중간고사 재수강 돼?", "받은|맞은|나온|뜬"),
            *each("A+ 받은 {}가 재수강 추천하던데 돼?", "선배|친구|동기|후배|애|형|누나|언니|오빠"), *each("{}으로 재수강 돼?", "B0 ppt 자료|F 2동 수업"),
            # 남의 성적만 적고 자기 일을 물었다.
            *each("{} A0 받았는데 저는 재수강 돼?", "친구는|친구가|선배는|동기는|후배는|룸메는|형은|형이|누나는|언니는|오빠는|동생은|친구는 별빛천문학"), *each("친구는 A0{} 재수강 돼?", " 받았는데 저도| 받았는데 나는| 받았는데 나도| 받았는데 전| 받았는데 난| 맞았는데 저는| 나왔는데 저는| 떴는데 저는|인데 저는|였는데 저는"),
            "비학점 과목도 재수강 돼?", "D+ 에셋으로 재수강 돼?", "A0용지에 재수강 계획을 적어 낼 수 있어?", "F 국장2도 재수강 돼?", "평점이 B0인데요, 전공 과목이랑 교양 과목을 이번 여름 계절학기에 하나씩 다시 신청해서 재수강하면 될까요?", "F 비자인데 재수강 돼?", "A0 용지 재수강", "B0 건물에서 재수강 돼?",
        ))
        self.assert_level("확실", (*each("B0{} 별빛축제 때문에 재수강 돼?", "인데|이고|이라|라서|였는데|이었는데|예요|이에요|입니다|받았는데|맞았는데|나왔는데|떴는데"), *each("재수강하면 F가 없{}", "어져?|어졌어?|어진 거야?|어질까?"), "졸업반 C0인데 재수강 돼?", "친구가 D+ 받았는데 재수강 돼?", "친구는 C+까지 재수강 된다는데 저는 돼요?", "저는 B+이고 친구는 D0인데 같이 재수강하자는데 저도 돼요?", "F가 없어지게 재수강 돼?", "D+가 아니죠? 재수강 돼?", "D+가 아니지? 재수강 돼?", "D+ 아닌가 재수강 돼?", *each("재수강하면 D+ 없어진 {} 맞아?", "거|건|것|게"), "F 받은 애인데 재수강 돼?", "통계학 B0 물리 C0 화학 F인데 재수강 돼?", "반은 A반이고 성적은 D+인데 재수강 돼?"))

    def test_circumstances_that_other_rules_decide(self):
        self.assert_level("모름", (
            *(f"{case} 재수강 돼?" for case in (
                "F 받고 제적당했는데", "자퇴했는데 D+ 받은 과목", "재입학했는데 D+ 받은 과목", "전과했는데 D+ 받은 과목", "졸업생인데 C+ 받은 과목", "졸업한 뒤에 C+ 받은 과목", "졸업유예 중인데 D+", "수료생인데 D+", "청강한 과목 F인데", "학점은행으로 D+", "시간제로 D+", "철회한 과목 F", "드랍했는데 F", "정정해서 D+ 됐는데", "부정행위로 F 받았는데", "표절로 F 나왔는데", "패스논패스 말고 D+인데",
                "졸업 후에 D+", "졸업 뒤에 D+", "졸업하고 나서 D+", "졸업 유예인데 D+", "수료 상태인데 D+", "대학원 성적이 C+인데", "대학원 학점 C+", "대학원 가서 D+", "타대 계절학기로 D+", "학점교류로 D+", *each("편입할 때 인정{} C+", "받은 과목|된 과목|받은 학점|된 학점"), *each("{} D+ 과목", "과 바꿔서|과를 바꾸면|학과 바꿨는데|전공을 바꿀 건데|과 옮겼는데|예전 과|이전 학과"),
                *each("D+ 받은 과목{} 합쳐졌는데", "이|이 딴 거랑 두 과목이|이 다른 과목하고|이 다른 과목과|이 다른 과목와|이 다른 과목랑|이 다른 수업이랑"), "D+ 받은 과목이 바뀌었는데", "D+ 받은 과목 번호가 달라졌는데", "D+ 받은 수업이 합쳐졌는데", *each("P{} F로만 나오는 과목도", "랑|나|와"),
                "대학원생인데 C+ 받은 과목", "대학원에서 C+ 받은 과목", "대학원 수업 C+", "석사과정에서 B0 받았는데", "박사 수업 C0", "편입생인데 전적대에서 D+ 받은 과목", "교환학생 가서 F 받은 과목", "교환학생 파견 중에 F 받은 과목", "타 대학에서 D0 받은 과목", "다른 학교에서 D0 받은 과목", "이전 대학교에서 D0 받은 과목", "다니던 대학에서 D0 받은 과목", "편입 전 학교에서 D0 받은 과목",
                *each("D+ 받은 과목을 {} 들으면", "집 근처 대학에서|본가 근처 학교에서|동네 대학에서|고향 대학에서|집 앞 대학에서|서울에 있는 대학에서|대학 계절학기에서|대학교 계절학기에서"),
                "D+ 받은 과목을 다른 대학 여름학기에서 들으면", "D+ 받은 과목을 타대학 수업으로", "D+ 받은 과목을 원격강좌로 들으면", "이러닝으로 F 받은 과목", "사이버 강의 F", "무크로 들은 과목 F", "MOOC 과목 F", "컨닝해서 F 받았는데", "커닝으로 F 받았는데", "시험 때 폰 걸려서 F 처리됐는데", "시험 중에 폰 들켜서 F 받았는데", "D+ 받은 과목 이름이 바뀌었는데", "D+ 받은 과목의 학수번호가 달라졌는데", "과목명이 변경된 D+ 과목",
                "퇴학당했는데 D+", "졸업했는데 D+", "수료했는데 D+", "수료하고 나서 D+", "F 받은 수업 이제 안 열린대서", "F 받은 수업 이제 안 열려서", "조교 하려면 A0 이상이라는데", "반수해서 D+ 받은 과목", "수능 보고 와서 D+", "추가시험으로 F가 D+ 됐는데", "재시험 봐서 D+ 됐는데", "드롭했는데 F", "징계로 F 받았는데", "P/NP 과목 F", "패논패 과목 F", "파견 가서 F 받은 과목", "예전 학교에서 D0 받은 과목", "타학교 D0 과목",
                *each("대학원 {} C+", "과목|강의|다니면서"), *each("교환학생 {} F 받은 과목", "갔을 때|때|다녀와서"), *each("시험 {} F 받았는데", "보다가 폰 걸려서|볼 때 폰 걸려서|때 폰 걸렸다고|때 폰 걸리면|때 폰 들켰다고|때 폰 들키면"),
                *each("D+ 받은 과목 {}", "명칭이 바뀌었는데|이름이 바뀐 거|이름이 바꼈는데|이름이 다른데|이름이 다르면|이름이 살짝 달라졌는데"), "교육과정이 개편돼서 D+ 과목", "D+ 과목이 새로 개설된 걸로 바뀌었는데",
                "F 받은 과목이 없어졌는데", "D+ 받은 과목이 폐강됐는데", "대체된 D+ 과목", "F 받은 수업 이제 안 열리는데", "D+ 받은 과목이 다른 과목으로 대체됐는데", "교육과정이 바뀌었는데 D+", "커리큘럼 때문에 D+ 과목", "개편 때문에 D+ 과목",
            )),
            # 그 과목이 없어졌거나 교육과정이 바뀌었다. 이수하지 않아도 되는 때가 있다.
            *(f"전공필수 F인데 {gone} 꼭 재수강해야 돼?" for gone in (
                "과목이 없어졌대.", "과목 자체가 없어진다던데", "수업이 없어질 거래.", "강의가 사라졌어.", "전필이 사라진대.", "교필은 사라질 거래.", "필수가 폐지됐어.", "그 과목도 폐지래.", "교양이 없어졌대.", "전공이 없어졌대.", "필수가 없어지는데", "과목이 아예 없어졌대.", "과목이 없어지면", "과목은 없어져서", "과목도 사라지면", "과목은 사라져서", "교육과정이 바뀌었어.", "교과과정이 변경됐어.", "커리가 개편됐어.",
            )),
            # 성적증명서에 재수강했다고 적히는지는 규정에 없다.
            *each("D+를 재수강하면 {} 남아?", "성적표에 재수강이라고|증명서에 재수강했다고|성적표에 재수강했다는 게|성적표에 재수강했단 게|증명서에 재수강한 거|증명서에 재수강한 것|성적표에 재수강한 게|성적표에 재수강한 걸|성적표에 재수강한 티|증명서에 재수강한 표시|증명서에 재수강한 사실|증명서에 재수강한 기록|증명서에 재수강한 흔적|성적표에 재수강 표시|성적표에 재수강 표기|성적표에 재수강 티|성적표에 재수강 흔적|성적표에 재수강 여부|성적표에 재수강 이력|재수강이라고 표시가|재수강이란 표기가|재수강했다고 표시가|재수강했다는 흔적이|재수강했단 이력이|재수강한 표시가|재수강한 거 표시가|재수강한 것 표시가|재수강한 게 표시가|재수강한 걸 표시가|재수강한 사실 표시가|재수강 과목이라고 표시가"), *each("D+ 재수강한 티 {}?", "나나|안 나나|날까|남나"),
            *(f"{gone} 과목의 F, 꼭 재수강해야 돼?" for gone in ("없어진", "사라진", "폐지된")), "F 받은 전공필수가 없어졌는데 꼭 재수강해야 돼?",
            "복수전공 포기하면 복수전공 전필 F 재수강 안 해도 돼?", "전필 F인데 전과하면 꼭 재수강해야 해?", *each("복수전공 {} 그 전공 전필 F는 재수강 안 해도 돼?", "그만두면|그만뒀는데|그만둘 건데|그만둔 뒤에|그만둬서|내일 그만두면"),
        ))
        self.assert_level("확실", (
            "우리 대학 계절학기로 D+ 받은 과목 재수강 돼?", "수강신청 연습하는데 D+ 과목에 재수강이라고 떠요. 재수강 돼요?", "D+ 재수강하면 성적표에 두 번 다 나와?", "대학원 가려고 하는데 C+ 받은 과목 재수강 돼?", "교환학생 가기 전에 D+ 받은 과목 재수강 돼?", "편입생인데 여기서 D+ 받은 과목 재수강 돼?", "오전 학교에서 D+ 받은 과목 재수강 돼?", "이전 학기에 C0 받은 과목 재수강 돼?", "전적대 말고 여기서 C0 받은 과목 재수강 돼?", "이번에 졸업한다는데 D+ 재수강 돼?", "조교님은 D+도 재수강 된다던데 맞아요?", "도대체 C+는 재수강 돼 안 돼?", "대체로 D+인데 재수강 돼?", *each("다른 {} C+도 재수강 된다던데 우리 학교는?", "학교는|대학은|학교도|학교랑 달리|학교하고 달리"), *each("시험 때 {} 걸려서 F 맞았는데 재수강 돼?", "감기|독감|장염|몸살|코로나"),
            *each("재수강하면 그 과목 {} 없어진다는데 D+도 그래?", "성적이|기록이|점수가|학점이|등급이"), *each("{} 그만둬서 D+ 떴는데 재수강 돼?", "알바|아르바이트를|일을|회사를|직장을|동아리를 이제|과외를 다|인턴을|근로를"), "재수강하면 D+ 기록이 없어져?", "재수강하면 그 과목 성적은 사라져? D+인데",
        ))

    def test_questions_about_another_matter_stand_beside(self):
        # 재수강은 사정일 뿐이고 묻는 것은 다른 일이다.
        self.assert_level("곁", (
            *each("D+ 받은 과목 재수강하는데 {}", "휴학해도 돼?|복학 신청|언제 신청해?|교수님 허락|승인|신청서|신청 취소돼?|신청했는데 취소돼?|취소 가능해?|취소할 수 있어?|취소하면|몇 번 돼?|몇 개까지 돼?|한 학기에 몇 과목 돼?|두 번까지야?|3학점 더 신청돼?|몇 학점까지 넣어?|학점 초과해도 돼?|학점을 넘겨도 돼?|학점이 넘으면|초과 신청|초과 학점|초과 수강|학점이 초과돼도 돼?|신청 학점에 포함돼?|최대 학점에 포함돼?|이수 학점|졸업학점 어떻게 채워?|최고 학년만 되나?|높은 학년만 되나?|시간이 겹쳐|전공이랑 겹치면|어디에 문의해?|어디로 문의해?|어디 물어봐?"),
            *each("D+ 받은 과목 재수강하는데 {}", "교수님 바뀌어도 돼?|교수가 달라도 돼?|교수님 다르면|같은 교수님이야?|그 교수님 수업 들어야 돼?|교수님께 말씀드려야 돼?|교수님 확인 필요해?|같은 과목 들어야 돼?|같은 수업이어야 돼?|같은 강의여야 돼?|딴 과목 들어도 돼?|다음 과목 들어도 돼?|새 과목 들어도 돼?|얼마 내?|중간에 빼면|중도에 빠지면|성적 내려 달라고 해도 돼?|성적 깎아 줄 수 있어?|성적 낮춰 줘|다른 과목 들어도 돼?|다른 수업|다른 강의|딴 전필 들어도 돼?|딴 전선 들어도 돼?|딴 교필 들어도 돼?|딴 교선 들어도 돼?|다른 걸 들어도 돼?"),
            # 모르는 말이 있으면 무엇을 물었는지 알 수 없다. 과목 이름처럼 등급이나 「과목」 앞에 적은 말은 몰라도 되지만, 다른 일을 가리키는 말이면 아니다.
            *each("D+ 받은 과목 재수강하는데 {}", "입대하면|출석 인정돼?|장학금 받아?|등록금 더 내?|정원 넘으면|개강하고 돼?|상담은 누구랑 해?|분반 바꿔도 돼?|교재 새로 사야 돼?|장바구니에 안 담겨|별빛축제랑 겹쳐?|기숙사 살아도 돼?|gsat 볼 수 있어?"),
            *each("재수강 신청 {} F 과목은?", "기간|기한|마감|장학|등록금|수강료|환불|정원|인원|결석|경고|비율|평가|복수전공|부전공|복전|조기"),
            "F 받은 과목 대신 다른 과목으로 재수강 돼?", "D+ 과목을 비슷한 수업으로 재수강해도 돼?", "신청 놓쳐서 D+ 재수강", "신청 기간 놓친 D+ 과목 재수강", "신청이 늦었는데 D+ 재수강 돼?", "신청 깜빡했는데 D+ 재수강 돼?", "신청하는 걸 까먹었는데 D+ 재수강 돼?", "신청을 제때 못 했는데 D+ 재수강 돼?", "기간 지났는데 D+ 재수강 돼?", "기한 지났는데 D+ 재수강 돼?", "기간이 끝났는데 D+ 재수강 돼?",
            *each("{} D+ 재수강 돼?", "지금 신청하면|오늘 신청하면|내일 신청하면|아직 신청하면|이제 신청하면|개강했는데|학점 꽉 찼는데|학점이 다 찼는데|학점 다 차서|학점을 다 채웠는데|18학점 신청했는데|18학점을 넣었는데|18학점 듣는데|18학점 들었는데|등록금 안 내고|수강료 안 내고|정원 찼는데|시간표 겹치는데|시간이 겹쳐도|수업 안 듣고|수업 안 나가고|학교 안 가고|학교 안 가도|그 과목이 안 뜨는데|그 수업 안 떠서|그 강의가 안 보이는데|이의신청 중인데|이의 신청하고|교수님께 내려 달라고 하고|성적 깎아 주시면|휴학 중인데|휴학생인데|휴학 기간인데|휴학 상태인데|다른 교양으로|다른 전공으로|딴 전필로|딴 전선으로|딴 교필로|딴 교선으로|다른 과 수업으로|다른 학과 과목으로|타과 수업으로"),
            *each("D+인데 {} 재수강 신청 돼?", "지금|오늘|내일|아직|이제"), *each("D+ 재수강 신청{} 돼?", " 아직|은 지금|이 이제|도 오늘"), "D+인데 지금도 재수강 신청 돼?", *each("D+ 재수강 신청 {}?", "어떻게 해|어케 해|어디야|방법은|하는 방법은"), *each("D+ 재수강하려면 {} 신청해?", "어디서|어떻게|어케|따로"), "D+인데 따로 재수강 신청해?", *each("D+ 재수강은 신청{} 따로 해?", "을|도|"),
            *each("D+인데 {} 꼭 재수강해야 돼?", "이번 학기에|이번에|다음 학기에|올해|내년에|바로"), *each("D+인데 이번 학기에 {} 재수강해야 돼?", "반드시|무조건"), *each("D+인데 {} 재수강해야 돼?", "꼭 이번에|반드시 이번 학기에|무조건 다음 학기에|꼭 올해|꼭 내년에|꼭 바로|꼭 같은 과목으로"),
            *each("이미 {} 재수강했는데 D+ 재수강 돼?", "두 번|세 번|네 번|여러 번|2번|두 번이나|두번|두 번째"), *each("D+ 재수강{} 돼?", " 두 번|을 세 번|은 네 번|는 여러 번|을 3번"), *each("D+인데 재수강 {} 있어?", "안 하고 올리는 거|안 하고 올릴 수|없이 지우는 거|말고 지울 수|말고 방법"),
            "재수강하려는데 D+ 과목이 안 보여요", "D+ 언제부터 재수강 돼?", "D+ 몇 번까지 재수강 돼?", "D+ 몇 개 재수강 돼?", "D+ 몇 과목이나 재수강 돼?", "D+ 재수강 과목은 언제 다시 들어?", "재수강 과목은 몇 번 또 들을 수 있어? D+야",
            *each("신청 기간을 {} D+ 재수강 돼?", "놓쳤는데|놓친 건데|놓쳐서|깜박했는데|지나서|지나갔는데"), "신청을 못한 D+ 재수강", "계절학기 몇 학점까지 재수강 돼? D+인데", "신청 상한 18학점인데 D+ 재수강 돼?",
            *each("F 받은 과목 말고 {} 재수강 돼?", "딴 과목으로|유사 교과목으로|유사한 수업으로|비슷한 강의로|다른 걸로|다른 거로"), *each("D+ 과목을 다른 {} 재수강 돼?", "교수님 거로|교수님 것으로|선생님 걸로|교수님 강의로"), *each("담당 교수님이 {} D+ 재수강 돼?", "바뀌어도|바뀌면|달라도|다르면|싫어서 그 교수님 말고"),
            *each("별빛튜터 {} A0라던데 재수강해서 받은 A0도 돼?", "지원 자격이|선발 조건이|참가 기준이|응시 요건이"),"계절학기 최대 몇 학점까지 들을 수 있어? D+ 받은 과목 재수강하려고", "계절학기 최대 6학점인데 D+ 재수강 과목도 포함이야?", "D+ 재수강 가능한 과목 명단 보여 줘", "D+ 재수강 티오는 있어?", "D+ 재수강할 수 있는 요일 알려 줘",
            "D+ 받은 과목 다른 교수님 걸로 들어도 재수강이야?", "D+ 받은 과목 다른 교수 수업으로 재수강 돼?", "D+ 준 교수님 말고 다른 분 수업으로 재수강 돼?", "D+ 재수강을 다른 분반에서 해도 돼?", "별빛튜터 지원 자격이 A0 이상이라던데 재수강해서 받은 A0도 돼?", "B0인데 재수강하게 C+로 내려 달라고 해도 돼?", "B0인데 재수강하게 성적 깎아 줄 수 있어?",
            # 다른 일을 먼저 물었다.
            "장학금 언제 나와요? D+ 재수강은 돼요?", "휴학하면 등록금은 얼마예요. D+ 재수강은 돼요?",
            *each("장학금 {}. D+ 재수강은 돼요?", "받을까요|받을까여|나옵니까|나오냐|나오니|나오죠|나오나|나오나요|나오나여|나오는가|나오는가요|가능한가요|나오는지요|나오는지|대상인가요|받아도 괜찮은가요|받아도 괜찮은지|받을 수 있을지|돼|신청해도 되|됨|되나|신청해 주세요|알려 줘|알려 줘요|부탁드립니다|궁금해요|얼마예요|언제예요|어디서 받아요|무엇이에요|무슨 돈이에요|뭐예요|뭘 내요|몇 명이 받는 거예요|누구 받는 거예요|누가 받아요|어떻게 받아요|어떡해요|어케 받아요|왜 안 받는 거예요|어느 학과가 받아요|어떤 사람이 받아요"),
        ))
        # 이미 받았다고 적은 등급만 남긴다. 받을 성적이거나 다른 학생의 성적일 수 있다.
        self.assertEqual(grades("A0 받은 과목 재수강 신청은 언제 해?"), "A0")
        self.assertEqual(grades("재수강으로 A0를 받으면 장학금 계산에 들어가나요?"), "")
        # 휴학 중에 계절학기로 재수강하는 것은 다른 일이 아니다.
        for leave in ("휴학 중에", "휴학생이", "휴학 기간에", "휴학 상태로"):
            self.assert_level("확실", (f"D+ 재수강을 {leave} 계절학기로 할 수 있어?",))
        self.assert_level("곁", ("D+ 재수강을 휴학 중에 할 수 있어?", "계절학기에 D+ 재수강하고 휴학하면 어떻게 돼?", "휴학 중인데 계절학기로 D+ 재수강 학비 나와?", "D+ 재수강하면 국장2도 돼?"))

    def test_other_words_made_of_known_pieces_are_not_taken_for_them(self):
        # 「임용」은 「임」과 「용」으로, 「군대」는 「군」과 「대」로 나뉜다. 나뉜다고 아는 말로 보면 다른 일을 물은 질문을 놓친다.
        self.assert_level("곁", each("D+ 재수강하면 {} 어떻게 돼?", "이의|제도|제대|전자|전시|개인|대여|대면|한도|할인|답안|답지|보고서|확인서|지도|진단|진로|고시|고용|고지|수시|수정|도서|서적|이자|일시|일자|시작일|시간|해지|자유전공|자율전공|다전공|이중전공|주전공|자유학기|초과학기|단과대|과대|다쳐서|임용|채용|채점|위임|후보|군대|군인|주말|주간|중도|중간|중단|거주|노래|보건|보안|안전|카드|수업일수|졸업요건|용지|요일|교과서|일과"))
        self.assert_level("확실", (*each("D+ 재수강하면 {} 어떻게 돼?", "성적|전과목|중도에 말면|중간에 말면|평점이"), *each("D+ 어중간{} 재수강 돼?", "한데|한 건데"), *each("재수강 돼? B0 두 {}", "개인데|개인가|개인지 몰라|개인거 같아"), "재수강해도 D+이자나 돼?"))

    def test_questions_without_a_grade_or_a_retake_are_not_read(self):
        self.assert_level("모름", (
            "재수강 신청은 언제 해?", "평점 2.3인데 재수강 돼?", "D+ 받으면 학점 인정돼?", "C언어 재수강 어떻게 해?", *(f"D+, {asked}" for asked in ("학점 인정돼?", "취소한 과목 다시 신청", "다시 들어가도 돼?", "새로 듣는 과목이야", "세탁실 어디야?", "우리수강 신청은?", "재수 없게 맞았어", "정정 신청")),
        ))

    def test_foreign_question_is_judged_by_its_search_words(self):
        for question in ("I got a D+. Can I retake it?", "D+的课可以重修吗？", "D+ आया है, क्या दोबारा पढ़ सकते हैं?", "Fictional: D+, may I enroll a second time?"):
            for words, expected in (
                ("재수강 가능 여부", "확실"), ("전공 재이수 자격", "확실"), ("D+ 재수강 조건", "확실"), ("F학점 재수강", "확실"), ("D 학점 재수강", "확실"), ("D0 재수강", "확실"), ("D+학점 재수강", "확실"), ("D등급 재수강", "확실"), ("D+성적 재수강", "확실"), ("E 재수강", "모름"), ("D동 재수강", "모름"), ("재수강 면제", "확실"), ("계절학기 재수강", "확실"), ("휴학 중 계절학기 재수강", "확실"),
                # 검색어가 다른 일을 가리키거나 없으면 읽지 않는다.
                ("", "모름"), ("과목 다시 신청", "모름"), ("과목 이수 면제", "모름"), ("재수강 신청 기간", "모름"), ("재수강 장학금", "모름"), ("복수전공 재수강", "모름"), ("전과 재수강 의무", "모름"),
            ):
                with self.subTest(question=question, words=words):
                    self.assertEqual(level(question, words), expected)
        self.assert_level("모름", (
            # 과목의 성적이 아닌 글자
            *each("I got an F on the {}. Can I retake it?", "exam|test|quiz|midterm|mid-term|mid term|final|placement|homework|assignment|project|essay|poster|presentation"), "I have an F visa. Can I retake a D+ course?", "Immigration saw my D+. Must I go again?", "My work permit needs grades: D+. Again?", "I'm in level B0. Can I retake it?", "I'm in section B0. Can I retake it?", "My average is a D+. Can I retake a course?", *each("My GPA {} D+. Can I retake?", "is a|was a|of"), *each("I got {} on it, D+ overall. Retake?", "a zero|a plus|a minus"),
            "平均成绩是B+，可以重修吗", "我的绩点是B0，可以重修吗", *each("{}得了F，可以重修吗", "考试|测验|测试|补考|期末|期中|作业|海报|答辩"), "我是F签证，D+可以重修吗", "办打工许可时成绩有D+，要再去一次吗", "出入境看到D+，要重新去吗", "我的等级是B0，可以重修吗", "我的水平是B0，可以重修吗",
            "औसत ग्रेड B0 है, दोबारा?", "औसत B0 है, दोबारा?", *each("{} में F, दोबारा?", "लेवल|टेस्ट|परीक्षा|मिडटर्म|मिड-टर्म|मिड टर्म|फाइनल|असाइनमेंट|पोस्टर|प्रस्तुति|समीक्षा"), "वीज़ा F है, D+ दोबारा?", "इमिग्रेशन ने D+ देखा, दोबारा?", "वर्क परमिट के लिए D+, दोबारा?",
            # 재수강 조건만으로 답이 되지 않는 사정
            *each("I got an F because of {}. Can I retake it?", "plagiarism|cheating"), *each("I got a D+ in it. {} Can I retake it?", "I was auditing it.|I am applying for a minor.|I applied for a double major.|I am going home mid-semester.|I left in the middle of the semester.|I dropped it.|I withdrew.|I withdrawn it.|I transferred here.|I was dismissed.|I was expelled.|I graduated.|I am an alumnus.|What if I do it after I graduate?|What about after graduation?|I was readmitted.|I switched departments.|I changed majors.|I quit my major.|I am giving up my major.|It was cancelled.|It was abolished.|It was discontinued.|The curriculum is new.|It is no longer taught.|It isn't taught any more.|It is not offered.|It isn't offered.|They stopped offering it."),
            *each("I'm a {} with a C+. Can I retake?", "grad student|graduate student|master's student|PhD student|Ph.D. student|doctoral student"), *each("I got a C+ in a graduate {}. Can I retake?", "course|class|school|program"), *each("I got a D+ at {}. Can I retake it here?", "another school|my previous college|my former university|my old school|my home university|the other university"), "Does a retaken D+ course take up credits?",
            *each("D+，{}，能重修吗", "转专业了|想申请双专业|学期中途回国了|中途退出了|放弃了|退学了|被开除了|复学了|我是研究生|我是硕士生|我是博士生|已经毕业了|课取消了|课停开了|课停课了|课不开了|课废止了|课废除了|课被撤销了|课没有了|改成别的课了|变成别的课了|现在是别的课|在其他学校得的|在别的学校得的|在原来的大学得的|在原来大学得的|在以前的学校得的|在以前学校得的|在之前的学校得的|在之前学校得的|算学分吗"),
            *each("D+ मिला, {}, दोबारा?", "विभाग बदला|डबल मेजर के लिए आवेदन किया|बीच सेमेस्टर में घर गया|सेमेस्टर के बीच में घर गया|विदड्रॉ किया|मास्टर्स के कोर्स में|मुझे निकाल दिया|कोर्स बंद हो गया|मैं स्नातकोत्तर हूँ|मास्टर में था|पीएचडी में था|दूसरे विश्वविद्यालय में|पिछली यूनिवर्सिटी में|पिछले कॉलेज में|कितने क्रेडिट"),
        ))
        self.assert_level("확실", ("I'm an undergraduate student with a D+. Retake?", "Can I retake my previous D+ course?", "My GPA went up. Can I still retake a D+ class?", "My GPA is bad. Can I retake a D+ class?", "我是交换生，韩语课是B0，能重修吗", "平均绩点会变吗？D+重修后", "重修后D+会取消吗", "重修后D+会被删吗", "I got an F because of my attendance. Can I retake it?", *each("I got a D+. Before I give up {}, can I retake it?", "another semester|my semester|a semester|my summer|a year|my winter|my vacation|my job"), "D+ मिला, दोबारा करने पर औसत निकाला जाता है?", "मास्टर्स के लिए अंक बढ़ाने हैं, D+ का रीटेक होगा?"))
        # 꼭 해야 하는지는 그 과목이 아직 필수인지 헷갈리는 말이 없을 때만 읽는다.
        for question, expected in (
            ("I got an F in a required course. Do I have to retake it?", "확실"), ("必修课得了F，必须重修吗", "확실"), ("अनिवार्य विषय में F, दोबारा लेना ज़रूरी है?", "확실"),
            *((f"I got an F in a required course{gone} Must I retake it?", "모름") for gone in (
                *(f", {word} it is hard." for word in ("but", "however", "although", "though", "since", "now")), " I'm not a fan of.", " that isn't mine.", " and I am a major in music.", " of my minor.", ". I passed the rest.", ". The rest is done.", ". I finished the rest.", ". It is no longer offered.", ". It no longer exists.", ". It isn't offered any more.", ". They stopped offering it.", ". It was abolished.", ". It was discontinued.", ". The curriculum was revised.", ". It was cancelled.",
            )),
            *((f"必修课得了F，{gone}，必须重修吗", "모름") for gone in ("但是课取消了", "那个科目废除了", "课程已经停开", "这门课被撤销了", "已经改成选修了", "变成了选修")), ("अनिवार्य विषय में F, वह बंद हो गया, दोबारा लेना ज़रूरी है?", "모름"), ("I got an F in a course that is not a required one. Do I have to retake it?", "모름"), ("The F is not in a required course. Do I have to retake it?", "모름"), ("I got an F in a required course of my double major. Must I retake it?", "모름"), *((f"必修课得了F，{condition}，必须重修吗", "모름") for condition in ("但是很难", "现在是选修课", "可是很难", "不过很难", "我是双专业", "我辅修", "不是主修")), ("必修课得了F，是不是必须重修", "확실"), *((f"अनिवार्य विषय में F, {condition} दोबारा लेना ज़रूरी है?", "모름") for condition in ("लेकिन", "मगर", "अब यह", "माइनर का", "डबल मेजर का")),
        ):
            with self.subTest(question=question):
                self.assertEqual(level(question, "필수과목 재수강 의무"), expected)

    def test_a_very_long_question_is_read_at_once(self):
        # 등급이나 글자마다 앞뒤의 글을 끝까지 다시 읽으면 글이 길수록 훨씬 오래 걸린다. 그래서 3,000자가 넘으면 읽지 않고, 그보다 짧은 글은 무엇을
        # 되풀이해 적었든 금방 읽는다.
        self.assertEqual(level("D+ 재수강 돼? " + "별" * 2990), "확실")
        self.assertEqual(level("D+ 재수강 돼? " + "별" * 2991), "모름")
        # 「㈜」는 고르게 바꾸면 「(주)」 세 글자가 된다. 길어진 글의 길이도 보고, 처음부터 긴 글은 바꾸기 전에 그만둔다.
        self.assertEqual(level("D+ 재수강 돼? " + "㈜" * 996), "확실")
        self.assertEqual(level("D+ 재수강 돼? " + "㈜" * 997), "모름")
        with patch("app.services.retake_question.normalize", side_effect=AssertionError("긴 글을 바꾸었다")):
            self.assertIsNone(read("D+ 재수강 돼? " + "별" * 2991))
        long = (
            "재수강하면 A+ " * 5000, "retake D+ " * 5000, "다시 들으면 D+ " * 5000, "重修D+" * 10000, "재수강 D+ " + "A랑" * 10000, "재수강 " + "씨쁠 " * 10000, "D+ 재수강 " + "가" * 50000, "D+ 재수강 " + "받을수있는과목" * 8000, "D+ 재수강 " + "이제 필수 " * 8000,
            "재수강 D+ " + "별빛천문학 과목 " * 5000, "D+ 재수강 " + "\n" * 50000, "D+ 재수강 " + "까 " * 20000, "D+ दोबारा " + "न " * 20000,
            "재수강 d+ " + "पीएच" * 10000, "재수강 d+ " + "दूसर" * 10000, "재수강 d+ " + "पिछल" * 10000,
        )
        started = time.perf_counter()
        for text in (*long, *(text[:3000] for text in long)):
            retake_terms(text, WORDS)
        self.assertLess(time.perf_counter() - started, 5)
        # 성적표를 통째로 붙여 넣은 질문은 읽는다.
        self.assertEqual(level("별빛천문학 D+ " * 60 + "재수강 돼?"), "확실")


class HopedGradeTests(unittest.TestCase):
    """재수강해서 받을 성적은 종전 성적과 가려 읽는다. 종전 성적의 조건과 견주면 「A0는 재수강 대상이 아닙니다」라는 엉뚱한 답이 나온다."""

    def assert_grades(self, cases, words=WORDS):
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(level(question, words), "확실")
                self.assertEqual(grades(question, words), expected)

    def test_grade_alone_is_told_by_the_words_beside_it(self):
        self.assert_grades((
            *((f"{ahead} B+ 가능?", "B+*") for ahead in (
                "재수강하면", "재수강을 하면", "재수강 하면은", "재수강하게 되면", "다시 들으면", "다시 수강하면", "또 들으면", "한 번 더 들으면", "두 번째 들으면", "재수강해서", "다시 들어서", "재수강 시", "재수강 후", "재수강 후에", "재수강할 때", "재수강 때", "재수강으로", "재수강해도", "재수강해가", "다시 들어도", "재수강생은", "재수강도", "재수강하면 혹시", "재수강 →", "재수강 ->", "재수강했더니", "재수강했다가", "재수강과목을 잘 들으면", "재수강과목을 열심히 들으면", "재수강과목을 아무리 해도",
            )),
            *((f"재수강{asked}", "B+*") for asked in (
                "하고 B+ 돼?", "하면 최고 성적이 B+야?", "하면 교수님이 무조건 B+ 줘?", " 최대 B+인가?", " 최고 성적은 B+야?", "하면 B+ 나온다던데 맞아?", "하면 B+ 뜬다던데 맞아?", " 상한이 B+야?", "해 봤자 B+ 아냐?", "해서 B+ 받은 사람 있어?", "해서 B+ 받은 적 있어?", " 성적은 B+까지인가요?", " 학점이 B+까지야?", " 점수가 B+까지야?", " 점수는 B+까지야?", "한 성적은 B+까지야?", " 과목 성적은 B+까지야?", " 과목은 B+가 제한이야?", " 과목은 B+ 제한 있어?", "은 성적이 B+까지만 나온다던데 맞아?", "은 B+까지 나온대", "은 B+ 이하만 나온다던데", " 과목은 열심히 하면 B+까지는 돼?", " 과목은 아무리 해도 B+야?",
                *(f"은 B+{given}" for given in (
                    "까지밖에 안 나온다며?", "밖에 못 받아?", "로 제한돼?", "로 깎여?", "가 최선이야?", "이 한계야?", "에서 잘려?", "에서 막힌대", "에서 끊겨?", "까지 준다던데", "까지만 준대", " 이하만 준대", " 이상 안 준대", " 이상 안 나온다는데", " 이상은 못 받는다던데", " 이상은 나와?",
                    " 받을 수 있어?", " 맞을 수 있어?", " 안 주지?", " 안 준다던데?", " 안 줘?", "까지만 받을 수 있어?", " 어려워?", " 어려울까?", " 힘들지?", " 못 주나요?", " 못 준대요", " 못 줘?", " 못 나온대요", " 안 나온대요", " 못 나와?", " 줄 수 있어?", "로도 못 올려?", "로는 안 바꿔 줘?", "로 못 올라가?", "로 바뀌어?", "로 만들 수 있어?", "로 역전돼?", "로 제한돼 있어?", "로 깎임", "로 깎인대", "로 깎이는 거야?", "에서 잘린대", "에서 잘리는 거야?", " 못 나오나?", "에서 막혀?", "에서 막히나?", "에서 끊긴대", "에서 끊기나?", "가 상한이야?", "가 최고야?", "가 최대야?", "가 천장이야?",
                )),
                *(f" 과목은 B+{given}" for given in (" 안 나와?", "가 나올까?", " 나와?", " 나와요?", " 나오나요?", " 이상 받아?", " 줘?", " 줘요?")),
            )),
            *((f"B+ {hope} 재수강 돼?", "B+*") for hope in ("노리고", "목표로", "받고 싶어서", "받으려고", "못 받아서")), ("B+까지 노려서 재수강 돼?", "B+*"),
            # A까지 되는지 묻는 것은 재수강해서 받을 성적이다. 「B0까지」는 종전 성적을 묻는 말이기도 하다.
            ("재수강은 A0까지 가능해?", "A0*"), ("재수강은 B0까지 가능해?", "B0"),
            # 가장 높은 성적을 물었으면 받았다는 말이 붙은 등급만 종전 성적이다.
            ("재수강 상한이 있다면 A0인지 B+인지 말해 줘", "A0* B+*"), ("재수강한 과목은 B+가 최고인가요?", "B+*"), ("재수강하면 최대 B0인거죠?", "B0*"), ("재수강 상한이 뭐야? B+ 받고 싶은데", "B+*"),
            # 「어느 등급까지」는 받을 성적도 종전 성적도 물을 때 쓴다.
            *((f"재수강은 {limit} 있어? B+ 되나", "B+*") for limit in ("학점 몇까지 받을 수", "어느 정도까지 받을 수", "어느 등급까지 받을 수", "어떤 성적까지 나올 수", "무슨 학점까지 나올 수")), ("재수강은 몇 학점까지 나와? B+ 돼?", "B+*"), ("재수강은 어느 등급까지 나오나요? B+ 돼?", "B+*"),
        ))

    def test_grade_received_is_told_from_the_grade_hoped_for(self):
        self.assert_grades((
            *((f"{asked} 재수강 돼?", "B0") for asked in (
                "B0 올리고 싶은데", "B0를 바꾸고 싶은데", "B0 받을 것 같은데", "B0 받을거같은데", "B0 나올 것 같은데", "B0 나올거같은데", "열심히 했는데 B0야.", "B0로 나왔는데", "B0밖에 못 받았는데", "B0밖에 못 받은 과목", "B0밖에 안 나왔는데", "B0밖에 안 나온 과목", "B0밖에 안 주셔서", "B0밖에 안 주셨는데", "B0로 올랐는데", "B0로 올라갔는데", "B0로 올렸는데", "B0로 바뀌었는데", "B0로 바꼈는데", "B0 이상 받으면", "B0 이상 받았는데", "B0 이상 받은 과목", "B0 이상 나온 과목", "B0 이상 나왔는데", "B0가 최선이었는데", "B0가 한계였는데", "B0 준다고 하셨는데", "열심히 했는데 B0 나왔어", "열심히 했는데도 B0 떴어",
            )),
            ("재수강하려면 B0도 되나요?", "B0"), *((f"재수강은 어느 등급까지 {allowed}? B0도 돼?", "B0") for allowed in ("받아줘", "받아 주나", "받아줄까", "돼", "할 수 있어")), ("재수강 하고 싶은데 성적이 B0예요. 돼요?", "B0"),
            # 과목에 붙은 등급은 앞에 무슨 말이 있든 종전 성적이다.
            *((f"재수강하면 {course}", "B0") for course in ("B0 받은 과목은 없어져?", "B0 맞은 거 사라져?", "B0 뜬 게 사라져?", "B0였던 건 사라져?")), *((f"재수강할 때 {course}도 돼?", "B0") for course in ("B0 과목", "B0 강의", "B0인 수업")),
            *((f"{old} 재수강 상한은?", "B0") for old in ("B0 받았는데", "B0 맞았는데", "성적이 B0로 나왔는데", "B0 떴는데", "B0인데", "B0였고", "B0였는데", "B0")), ("B0 받고 재수강하면 상한은?", "B0"), ("B0 다시 들으면 상한은?", "B0"), ("나는 B0이고 친구는 F인데 재수강 상한은?", "B0 F"),
            # 원래 있던 성적이나 지금 성적이라고 적은 것은 재수강한다는 말 바로 뒤에 있어도 종전 성적이다.
            *((f"재수강하면 {old} B0는 지워져?", "B0") for old in ("원래", "원래 있던", "전에", "예전", "이전", "종전", "기존", "기존에 있던", "처음")), *((f"재수강하면 최대 몇 점까지 줘? {now} B0야", "B0") for now in ("지금", "현재", "현재 성적은", "지금 성적이")),
        ))

    def test_of_two_grades_the_higher_one_is_hoped_for(self):
        self.assert_grades((
            *((question.format("D+", "A0"), "D+ A0*") for question in (
                "{} 받은 과목 재수강하면 {} 받을 수 있어?", "{} 재수강 {} 가능?", "{}→{} 재수강으로 가능?", "{} → 재수강 → {} 돼?", "재수강하면 {}가 {} 될 수 있어?", "{}를 {}로 올리고 싶은데 재수강 돼?", "{}에서 {}로 바꾸고 싶어서 재수강 돼?", "{}를 {}로 만들고 싶어서 재수강 돼?", "{}에서 {}로 역전하려고 재수강 돼?", "{} 받았는데 {} 맞으려면 재수강해야 하죠? 가능한가요?", "{}인데 {} 받으면 재수강 성적 인정돼?", "{}인데 {} 찍어야 돼. 재수강 돼?", "{} 재수강하면 성적이 {}로 바뀌어?",
            )),
            *((question.format("A0", "D+"), "A0* D+") for question in ("{} 받고 싶어서 {} 재수강하려는데 가능해?", "{} 맞으려고 {} 재수강하려는데 돼?", "재수강하면 {} 받을 수 있어? 지금 {}야.", "{} 목표로 {} 재수강 가능?", "재수강해서 {} 받으면 원래 {}는 없어져?")),
            *((f"B0 받았는데 재수강하면 C0{lower} 뭐가 남아?", "B0 C0*") for lower in ("가 나올 때는", "가 될 때는", "가 돼 버리면", "를 받을 때는", "를 맞을 때는")), *((f"재수강하면 C0{change}? A0 받고 싶어서", "C0 A0*") for change in ("가 없어져", "를 지워 줘", "에서 바뀌어")),
            *((question, "D+ A0*") for question in ("재수강하면 최대 몇 점? D+에서 A0로 가고 싶어", "재수강 상한은? D+ → A0로 하려고", "재수강 상한은? D+ -> A0로 하려고", "재수강하면 D+ → A0 가능?")),
            *((f"재수강했다가 F{worse} 원래 C0로 돌아가?", "F* C0") for worse in ("가 되면", "가 돼도", "가 될 때는", "가 나오면", "를 받으면", "를 맞으면")), ("A0나 A+ 받고 싶은데 재수강 돼? 지금 D+야", "A0* A+* D+"),
            ("D+ 과목 재수강하고 A0 받으면 A0로 인정돼?", "D+ A0* A0*"), ("D+인데 재수강하고 싶어. A까지는 돼?", "D+ A*"), ("재수강 상한 질문. B0 → 재수강 → A+ 돼?", "B0 A+*"),
            # 낮은 쪽이 받을 성적인 것은 그렇게 나온다고 적었을 때뿐이다.
            ("재수강하면 D+였는데 A0 받을 수 있어?", "D+ A0*"), ("재수강은 A+ 안 준다던데 그럼 A0는 줘요?", "A+* A0*"), ("두 번째 듣는 건데 A0 맞을 수 있어, B+에서 잘려?", "A0* B+*"),
            ("재수강해서 F 나오면 원래 C0로 돌아가?", "F* C0"), ("C0 재수강했는데 D+ 뜨면 뭐가 남아?", "C0 D+*"), ("C0였는데 재수강에서 D+가 나왔어. 뭐가 남아?", "C0 D+*"), ("C0 과목 재수강하다가 D+ 뜨면 원래 C0는 살아나?", "C0 D+* C0"), ("C0 과목 다시 들었다가 D+ 나오면 C0는 남아?", "C0 D+* C0"),
            *((f"재수강 {failed} D0 뜨면 원래 {had}C0라도 살려 줘?", "D0* C0") for failed in ("망해서", "망하면", "망쳐서", "망치면") for had in ("", "있던 ", "갖고 있던 ", "가지고 있던 ")),
            # 남에게 들은 상한과 받지 못한다는 성적은 받을 성적이고, 누가 된다고 하더라는 조건은 견줄 성적이다.
            *((f"재수강은 B+가 {limit}이라는데 C+에서 A0로 못 가요?", "B+* C+ A0*") for limit in ("끝", "상한", "천장", "최고", "최대")), *((f"재수강이라 A+는 {no} 원래 C+였어요. 맞나요?", "A+* C+") for no in ("못 준대요.", "못 줘요.", "못 나온대요.", "못 받는대요.")), *((f"C+ 재수강 되죠? B0까지 {claimed}", "C+ B0") for claimed in ("된다는 사람도 있던데", "된대요", "되는 줄 알았어요", "되는 거 아니에요?", "가능하다던데", "재수강 된다던데")),
            *((f"C0였는데 {again} D+가 나왔어. 뭐가 남아?", "C0 D+*") for again in ("재수강해서", "다시 들어서", "재수강에서", "재수강했더니", "재수강했는데")),
            # 나란히 적은 등급은 모두 받을 성적이거나 모두 받은 성적이다.
            *((question, "A0* A+*") for question in (
                "재수강하면 A0는 되고 A+는 안 돼?", "재수강하면 A0은 되고 A+은 안 돼?", "재수강하면 A0는 돼 A+는 안 돼?", "재수강하면 A0는 된대 A+는 안 돼?", "재수강하면 A0, A+ 둘 다 받을 수 있어?", "재수강하면 A0랑 A+ 중에 뭐까지 나와?", "재수강하면 A0나 A+ 받을 수 있어?", "재수강하면 A0까지야 A+까지야?",
            )),
            ("재수강 D0는 되고 B0는 안 되는 거야?", "D0 B0"), ("재수강하면 D+랑 C+ 받은 거 둘 다 없어져?", "D+ C+"), ("A+ 받은 거랑 F 받은 거 중에 다시 들을 수 있는 건?", "A+ F"), ("원래 D+ 지금 B0 재수강 돼?", "D+ B0"), ("D+랑 F 재수강하면 A0 받을 수 있어?", "D+ F A0*"),
            # 높은 쪽이 지금 성적이다. 낮은 쪽은 지난 성적이거나 규정의 조건이다.
            *((f"C+{now} 재수강 돼?", "C+ B0") for now in (
                "에서 B0로 올랐는데", "에서 B0로 올라갔는데", "에서 B0로 올렸는데", "에서 B0로 바뀌었는데", "에서 B0로 바꼈는데", "에서 B0으로 올랐는데", "에서 B0가 됐는데", "인 줄 알았는데 B0네요.", "인 줄 알았는데 B0 주셨어요.", "인 줄 알았는데 B0 줬어요.", " 이하라던데 저는 B0예요.", " 미만이라던데 저는 B0예요.", " 밑이라던데 저는 B0예요.", " 아래라던데 저는 B0예요.",
            )),
            ("C+ 이하라고 해서 B0는 재수강 못 하는 거죠?", "C+ B0"), ("1학기 B0 2학기 C0 받은 과목 재수강 돼?", "B0 C0"), *((f"B+{even} 재수강 되나요? 안 되면 C0는요?", "B+ C0") for even in ("도", "은", "는")), ("D+가 A0 됐으면 하는데 재수강 돼?", "D+ A0*"),
            # 둘 다 받은 성적이다.
            ("B+랑 D0 받았는데 둘 다 재수강 돼?", "B+ D0"), ("D+는 되고 B0는 재수강 안 되는 거야?", "D+ B0"), ("별빛천문학 B0 달빛물리 C0 어느 게 재수강 돼?", "B0 C0"), ("C+, A0 가운데 뭐가 재수강 돼?", "C+ A0"), ("재수강 기준이 C+야 B0야?", "C+ B0"),
            *((f"B+{joined}C0 재수강 돼?", "B+ C0") for joined in ("/", "·", ", ", "랑 ", "이랑 ", "하고 ", "와 ", "과 ", "나 ", "이나 ", "또는 ", " 혹은 ", "도 ")), *((f"전공은 B+ 교양은 C0야. {both} 재수강 돼?", "B+ C0") for both in ("둘 다", "둘 중에 뭐가", "각각", "어느 거", "어떤 것", "어느 게", "어떤 걸", "어느 과목이", "어떤 쪽이")), *((f"재수강 {limit} B0야 C+야?", "B0 C+") for limit in ("커트라인이", "컷이", "조건이", "기준이")), ("재수강은 C+까지야 B0까지야?", "C+ B0"), ("C0 하고 C+ 하고 재수강 다 돼?", "C0 C+"),
            *((f"B0 {major} C0 재수강 돼?", "B0 C0") for major in ("전공", "교양", "전필", "전선", "교필", "교선")), *((f"D0{topic} 되고 B0{topic} 안 되는 거야? 재수강 말이야", "D0 B0") for topic in ("은", "는")), *((f"D0는 {can} B0는 뭐야? 재수강 말이야", "D0 B0") for can in ("되는데", "돼도", "된다는데", "안 된다는데", "재수강 되는데")),
            ("D0 B0 재수강 돼?", "D0 B0"), ("B0 하나 C0 하나 있는데 재수강 돼?", "B0 C0"), ("B0 두 개 C0 세 개인데 재수강 돼?", "B0 C0"), ("B0 2개랑 C0 1개인데 재수강 돼?", "B0 C0"), ("친구는 C+까지 된다 하고 누나는 B0까지 된다는데 재수강 기준이 뭐야?", "C+ B0"), ("하나는 D+인데 F만 재수강 돼? D+도 돼?", "D+ F D+"),
            ("하나는 B0 하나는 C0인데 재수강 돼?", "B0 C0"), ("교양 B0 전공 C0 있는데 재수강 돼?", "B0 C0"), ("B+도 C0도 재수강 돼?", "B+ C0"), ("C0는 재수강 되는데 B0는 왜 안 돼?", "C0 B0"), ("재수강은 C+부터야 C0부터야?", "C+ C0"), ("디뿔따리 씨뿔따리 둘 다 재수강 돼?", "D+ C+"),
            # 「둘 다 남아?」는 종전 성적과 재수강해서 받은 성적을 함께 말한 것이다.
            *((f"D+ 재수강 A0면 둘 다 {stays}?", "D+ A0*") for stays in ("남아", "나오나", "나와", "나옴", "들어가", "표시돼", "찍혀", "보여")),
        ))

    def test_after_one_retake_only_the_latest_grade_is_the_old_one(self):
        self.assert_grades((
            ("D+ 재수강해서 B+ 받았는데 또 재수강할 수 있어?", "D+* B+"), ("F 재수강했더니 B0 나왔어. 다시 재수강 가능?", "F* B0"), ("D+ → 재수강 → C+, 또 재수강 가능?", "D+* C+"), ("D+에서 재수강해 B+ 됐는데 또 재수강 되나요?", "D+* B+"), ("재수강해서 F에서 B0로 올렸는데 또 재수강 돼?", "F* B0"), ("D+ 재수강 결과 C+인데 한 번 더 재수강 가능해?", "D+* C+"), ("재수강했는데 B+ 또 돼?", "B+"), ("재수강으로 B0까지 올렸는데 한 번만 더 하고 싶어. 돼?", "B0"), ("재수강했는데 또 F예요. 세 번째 도전 되나요?", "F"), ("D+ 재수강해서 C+ 됐는데 또 신청해도 돼?", "D+* C+"),
            *((question, "D+* C+") for question in (
                "D+ 재수강을 했는데 C+야. 또 재수강 돼?", "D+ 재수강한 게 C+야. 또 재수강 돼?", "D+ 재수강하고 C+ 됐는데 또 재수강 돼?", "D+ 재수강으로 C+ 됐는데 또 재수강 돼?", "D+ 재수강에서 C+ 나왔는데 또 재수강 돼?", "D+ 재수강 C+인데 또 재수강 돼?",
                *(f"D+ 재수강해서 C+ 됐는데 {again}?" for again in ("다시 재수강 돼", "한 번 더 재수강 돼", "세 번째 도전 돼", "재차 재수강 돼", "추가로 재수강 돼", "또 들을 수 있어", "또 듣는 거 돼", "또 하면 안 돼", "또 해도 돼", "또 할 수 있어", "또 되나", "또 돼", "또 수강해도 돼", "또 도전해도 돼", "또 가능해")),
            )),
            *((f"재수강해서 B0{got} 더 {higher}", "B0") for got in (" 받았는데", " 나왔는데", " 됐는데", " 떴는데", "인데") for higher in ("올릴 수 있어?", "올리고 싶어. 돼?", "올려도 돼?")), ("재수강했는데 C0 받았어요. 재수강 되나요?", "C0"), ("한 번 재수강했는데 또 재수강 돼? 지금 C0야", "C0"), *((f"재수강했는데 C0야. 재수강{asked}?", "C0") for asked in (" 돼", " 되나", "은 할 수 있어", " 가능해")), ("재수강 성적이 B0인데 또 재수강 돼?", "B0"), ("F 재수강해서 C+ 받았는데 B0로 올릴 수 있어?", "F* C+ B0*"),
            *((f"재수강해서 B0까지 {got} 또 재수강 돼?", "B0") for got in ("올렸는데", "올라갔는데", "올랐는데", "받았는데", "나왔는데", "갔는데", "됐는데")),
            # 이번에 받고 싶은 성적은 종전 성적이 아니다.
            *((question, "D+* C0 A0*") for question in (
                "D+ 재수강해서 C0 받았는데 A0 받으려고 또 재수강할 수 있어?", "D+ 재수강해서 C0 됐는데 A0로 올리고 싶어. 또 재수강 돼?", "D+ 재수강했더니 C0야. A0 노리고 한 번 더 재수강 가능?", "D+ 재수강해서 C0인데 또 재수강하면 A0 받을 수 있어?",
                "D+ 재수강해서 C0인데 또 재수강하면 A0까지 돼?", *(f"D+ 재수강해서 C0인데 A0{hope} 또 재수강하면 돼?" for hope in (" 노리고", " 노려서", " 목표로", " 받으려고", " 받고 싶어서", " 받을 수 있게", " 맞으려고", " 맞고 싶어서", "로 만들려고", "로 만들고 싶어서", "로 올리려고", "로 올리고 싶어서", "로 바꾸려고", "로 바꾸고 싶어서")), "D+ 재수강해서 C0인데 한 번 더 재수강해서 A0 나오면 어떻게 돼?",
            )),
            # 마지막에 적은 것이 처음 성적이다.
            ("재수강한 과목이 B0인데(원래 F) 또 재수강 돼?", "B0 F*"), *((f"재수강해서 C+ 받았어({first} D+). 또 재수강할 수 있어?", "C+ D+*") for first in ("전에는", "처음에는", "처음", "원래는")),
        ))

    def test_foreign_words_beside_the_grade(self):
        self.assert_grades((
            ("If I retake a D+ class, can I get a B+?", "D+ B+*"), ("Can a retake still get a B+?", "B+*"), ("Will I get a B+ if I retake it?", "B+*"), ("I want to retake it to get a B+", "B+*"), ("I got a D+ but I want a B+. Can I retake it?", "D+ B+*"), ("Are retakes capped at a B+?", "B+*"), ("Are retakes limited to B+?", "B+*"), ("I got a D+ and was hoping for a B+. Retake?", "D+ B+*"), ("Could you get up to a B+ by retaking?", "B+*"), ("I want a B+. Can I retake?", "B+*"), ("I was hoping for a B+. Retake?", "B+*"), ("Is a B+ possible after retaking?", "B+*"), *((f"Is a B+ the {most} I can get if I retake?", "B+*") for most in ("highest grade", "maximum", "max", "best", "most", "cap", "limit")),
            *((f"What is the highest grade after a retake? {had} B0.", "B0") for had in ("I got a", "I received a", "I had a", "I have a", "My grade was a", "My grade is a", "My old", "With a")), ("What is the highest grade for my B0 course after a retake?", "B0"), *((f"I got a D+{joined} a B0. Can I retake?", "D+ B0") for joined in (" and", " or")),
            ("I got a D+. Can I retake it and replace it with an A0?", "D+ A0*"), ("Is an A0 allowed when retaking a course I got a D+ in?", "A0* D+"), ("I have a D+. Is an A0 possible after retaking?", "D+ A0*"), ("With a D+, can I retake and still earn an A0?", "D+ A0*"),
            ("D0的课重修后最高能得B+吗", "D0 B+*"), ("重修后可以拿到B+吗", "B+*"), ("重修最高是B+吗", "B+*"), ("重修能考B+吗", "B+*"), ("成绩是D+，想拿B+，可以重修吗", "D+ B+*"), ("D+想刷到B+，可以重修吗", "D+ B+*"), ("重修只有B+吗", "B+*"), *((f"重修{verb}B+吗", "B+*") for verb in ("能得", "能得到", "能拿", "能考", "可以是", "能到", "能刷到", "可以给", "最多", "最高", "想拿到")), ("想拿B+，可以重修吗", "B+*"), *((f"D+{joined}B0能重修吗", "D+ B0") for joined in "和或、"),
            ("C0 वाला कोर्स दोबारा लेने पर B+ मिल सकता है?", "C0 B+*"), ("दोबारा लेने पर B+ तक पा सकते हैं?", "B+*"), ("रीटेक में B+ मिल सकता है?", "B+*"), ("D+ है और मुझे B+ चाहिए, दोबारा?", "D+ B+*"), ("D+ मिला, B+ के लिए दोबारा?", "D+ B+*"), ("मुझे B+ चाहिए, दोबारा?", "B+*"), ("B+ के लिए दोबारा?", "B+*"), ("D+ या B0, दोबारा?", "D+ B0"),
            ("Can I retake a B0 course?", "B0"), ("B0的课能重修吗", "B0"), ("B0 मिला, दोबारा?", "B0"), ("My D+ course: what is the highest grade after a retake?", "D+"),
            ("I got a D+ in physics and a B0 in music. Which can I retake?", "D+ B0"), ("物理D+，化学B0，哪个能重修", "D+ B0"),
            *((question, "D+ B0") for question in ("Can I retake a D+ or a B0?", "Can I retake both a D+ course and a B0 course?", "D+和B0哪个能重修", "D+、B0都能重修吗", "D+ और B0, दोबारा?", "D+ वाला और गणित B0, इनमें से कौन दोबारा?")),
        ))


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
                "성적이 D+ 나왔는데 다시 들을 수 있어?", "A0 받은 과목 재수강 돼?", "Can I retake a D+ class?", "재수강은 몇 점부터 돼? D+도 돼?", "친구가 D+인데 재수강한다던데 그게 돼?",
                *(f"D+ {when}하면 {asked}" for when in ("재수강", "재수강을 ") for asked in ("되나?", "돼?", "될까?", "됨?", "됩니까?", "안 되나요?", "안돼?")),
                *(f"D+ 다시 들으면 {asked}" for asked in ("되나?", "돼?", "될까?", "됨?", "됩니까?", "안 되나요?", "안돼?")),
                # 사정으로 적었을 뿐인 평점과 성적
                "평점 2.3인데 D0 재수강 돼?", "평점 올리려고 D0 재수강하고 싶은데 가능해?", "어떤 성적이 재수강 돼? D0도 돼?", "D0도 재수강 시켜 줘?", "시간이 남아서 D0 재수강하려는데 돼?", "기존 class에서 D0 받았는데 재수강 돼?",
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
                    "최고 몇 점이야?", "최대는?", "상한 있어?", "만점 나와?", "가장 높은 성적은?", "아무리 잘해도 안 돼?", "어느 정도까지 돼?", "몇까지 돼?", "열심히 하면?", "성적 제한 있어?", "점수 제한 있어?", "점수에 제한이 있어?", "어디까지 받아?", "몇 점까지 줘?", "무슨 성적까지 줘?", "무슨 학점까지 줘?", "얼마까지 받아?",
                    "어떤 등급까지 줘?", "어느 정도까지 줘?", "몇까지 나와?",
                )),
                *(f"If I retake a D+, {asked}" for asked in ("what is the highest?", "how high can I get?", "what's the maximum?", "what's the max?", "what's the best I can do?", "is there a cap?", "is it capped?")),
                "D+重修最高多少", "D+重修最多多少", "D+重修有上限吗", "D+重修封顶是多少", "D+重修顶多多少", "D+ दोबारा लेने पर अधिकतम क्या?", "D+ दोबारा लेने पर सबसे अच्छा क्या?",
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
                    "예전 성적은?", "예전 점수는?", "옛 성적은?", "옛날 학점은?", "이전 학점은?", "종전 기록은?", "기존 C는?", "원래 성적은?", "처음 성적은?", "전에 받은 성적은?", "두 성적 다 들어가?", "지워져?", "지우나요?", "없어져?", "없어지나요?", "없어짐?", "사라져?", "사라지나요?", "사라짐?", "높은 쪽으로 돼?", "낮은 쪽이 돼?", "높은 걸로 해 줘?", "높은 거로 돼?", "덮어써?", "복구돼?", "살려 줘?", "살아 있어?", "평균 내서 반영해?", "돌아가?", "돌아갈까?", "돌아간대?", "둘 중 뭐야?",
                    "C0도 남아요?", "기록은 그대로 남습니까?", "기록 남음?", "기록은 남는 거야?", "기록은 남을까?", "성적표에 남나요?", "성적은 남아?", "어느 성적이 들어가?", "어떤 성적이 반영돼?", "어느 성적이 인정돼?", "어느 성적이 남는 거야?",
                    "평점에 뭐가 들어가?", "평점 올라가?", "평점이 오르나요?", "평점은 바뀌어?", "평점도 변해?", "평점 평균이 다시 나와?", "평점 계산은?",
                )),
                *(f"If I retake a D+, {asked}" for asked in (
                    "will my GPA go up?", "what about the old grade?", "what about my previous grade?", "what about the original D?", "what about the first grade?", "what about the earlier grade?", "will it disappear?", "is it erased?", "is it replaced?", "is it removed?", "is it deleted?", "is it overwritten?", "which grade counts?", "which one counts?", "which grade stays?", "which grade is kept?", "which one will be used?", "purana grade?", "pichhla grade?",
                )),
                *(f"D+重修后{asked}" for asked in ("GPA会提高吗", "原来的呢", "之前的成绩呢", "旧成绩呢", "会取消吗", "会替换吗", "会覆盖吗", "会删掉吗")), *(f"D+ दोबारा लेने पर {asked}" for asked in ("पुराना ग्रेड?", "पिछला ग्रेड?", "हट जाएगा?")),
            )),
            # F를 받고 꼭 다시 들어야 하는지 물으면, 필수 과목은 이수하라는 조의 제목도 더한다.
            (who + ("교육과정의", "이수"), (
                "F 받은 전공필수 꼭 재수강해야 돼?", "교양필수 F인데 재수강 안 하면 졸업 못 해?", "전필 에프 떴는데 재수강 의무야?", "I failed (F) a required course. Do I have to retake it?", "F 받은 교양 꼭 재수강해야 돼?", "F인데 전필 아니면 꼭 재수강해야 돼?",
            )),
            (who, ("D+ 받은 전공필수 꼭 재수강해야 돼?", "F 받은 전공필수 재수강 돼?")),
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
                    self.assertEqual(retake_terms(question, WORDS), terms)

    def test_other_questions_are_searched_as_before(self):
        for question in ("D+ 재수강을 휴학 중에 할 수 있어?", "계절학기에 D+ 재수강하고 휴학하면 어떻게 돼?", "재수강 신청은 언제 해?", "D+ 받으면 학점 인정돼?", "C언어 재수강 어떻게 해?", "평점 2.3인데 재수강 돼?", "휴학은 몇 학기까지?"):
            with self.subTest(question=question):
                self.assertEqual(retake_terms(question), ())
        self.assertEqual(search_query("재수강 신청은 언제 해?"), "재수강 신청")
        self.assertEqual(seats_beside_season("계절학기 재수강 성적의 평가 알려 줘"), 1)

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
        for question, expected in (("졸업하려면 뭐 해야 돼?", listed), ("졸업하려면 뭐 해야 돼? D+ 받은 거 다시 들어도 돼?", {"제12조", *listed})):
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
            (with_retake_terms("If I retake a D+, can I get an A+?", "계절학기 재수강 성적평가"), {"제12조", "제13조"}),
            # 받을 성적을 묻지 않았으면 바깥 자리는 하나다.
            ("D+ 받은 과목 계절학기로 재수강할 수 있어?", {"제12조"}),
            ("계절학기 수강 신청은 어떻게 해?", {"제12조"}),
        ):
            with self.subTest(question=question):
                citations = retrieval.build_result(question, None, relaxed=True)["citations"]
                self.assertEqual(len(citations), 5)
                self.assertEqual({re.match(r"제\d+조", citation["article_path"])[0] for citation in citations if "계절수업" not in citation["section"]}, beside)

    def test_foreign_question_keeps_what_the_search_words_lost(self):
        """모델은 「I got a D+ … Can I take the same course again」를 「재수강 학점 인정」으로 옮긴다. 등급이 없어서 검색 쪽에서는 알아보지 못한다."""

        question = "I got a D+ last term. Can I take the course again?"
        for asked, words, kept in (
            (question, "재수강 학점 인정", "재수강 학점 인정 수강신청과목"),
            (question, "휴학 계절학기 재수강", "휴학 계절학기 재수강 수강신청과목"),
            # 계절학기를 물었는지는 한국어 검색어로 안다.
            ("If I retake a D+, can I get an A+?", "계절학기 재수강 성적", "계절학기 재수강 성적 수강신청과목 성적의 평가 재수강한"),
            ("If I retake a D+, what happens?", "계절학기 재수강", "계절학기 재수강 수강신청과목"),
            # 검색어에 등급이 있으면 검색 쪽에서 더한다.
            (question, "D+ 재수강 가능", "D+ 재수강 가능"),
            ("Do I have to retake a course if I got an F?", "F 재수강 의무", "F 재수강 의무"),
            # 검색 쪽에서 더하지 못할 말이 하나라도 있으면 모두 더한다. 그 말만 더하면 검색 쪽에서 재수강을 물은 것인 줄 몰라 재수강 조문을 찾지 못한다.
            ("Do I have to retake a course if I got an F?", "F 학점 재수강", "F 학점 재수강 수강신청과목 교육과정의 이수"),
            # 등급을 대지 않았거나, 검색어가 재수강을 가리키지 않거나 다른 일을 가리키면 그대로다.
            ("Can I take the course again?", "재수강 가능", "재수강 가능"),
            *((question, words, words) for words in ("과목 다시 신청", "재수강 신청 기간", "재수강 장학금", "복수전공 재수강", "재수강 복수전공", "전과 재수강 의무")),
        ):
            with self.subTest(asked=asked, words=words):
                self.assertEqual(with_retake_terms(asked, words), kept)

    def test_retake_comes_back_when_only_the_translated_question_keeps_it(self):
        """모델이 옮긴 질문에는 다시 듣는다고 적고 검색어에서는 빠뜨리기도 한다. 검색어에 「재수강」이 없으면 등급을 견주지 않는다."""

        question, words = "My required course: D+. Is it a pass, or do I have to take it again?", "전공 필수 과목 성적 기준"
        for asked in ("전공 필수 과목에서 D+를 받으면 다시 수강해야 하나요?", "D+ 받은 과목을 다시 들어야 하나요?", "D+인데 그 과목을 또 들어야 해요?", "D+면 재수강해야 하나요?", "D+면 재이수해야 하나요?"):
            with self.subTest(asked=asked):
                self.assertEqual(keep_retake(question, asked, words), f"재수강 {words}")
        self.assertEqual(level(question, words), "모름")
        self.assertEqual(level(question, keep_retake(question, "D+면 다시 수강해야 하나요?", words)), "확실")
        for asked, kept in (("D+면 다시 수강해야 하나요?", "재수강 의무"), ("D+면 다시 수강해야 하나요?", "과목 재이수"), ("D+면 졸업할 수 있나요?", words), ("성적이 다시 나오나요?", words), ("", words)):
            with self.subTest(asked=asked, kept=kept):
                self.assertEqual(keep_retake(question, asked, kept), kept)
        # 등급을 대지 않은 질문은 견줄 것이 없으므로 그대로 둔다.
        self.assertEqual(keep_retake("Can I listen to the recorded lecture again?", "녹화 강의를 다시 들을 수 있나요?", "녹화 강의"), "녹화 강의")

    def test_a_question_about_when_to_apply_is_not_read_as_whether_it_may(self):
        """언제 신청하는지 물었는데 검색어를 「재수강 가능 여부」라고만 적으면, 되는지만 답한다. 기간을 되살리면 등급을 견주지 않는다."""

        question = "I'm retaking my D+ course. When does registration open?"
        for asked, words, expected in (
            ("D+ 과목의 재수강은 언제부터 신청할 수 있나요?", "재수강 가능 여부", "재수강 가능 여부 신청 기간"),
            ("D+ 과목을 재수강하려면 언제 등록해야 하나요?", "과목 등록", "재수강 과목 등록 신청 기간"),
            ("D+ 과목 재수강 신청 마감은 며칠인가요?", "재수강", "재수강 신청 기간"),
        ):
            with self.subTest(asked=asked):
                self.assertEqual(keep_retake(question, asked, words), expected)
                self.assertEqual(level(question, expected), "모름")
        for asked, words in (
            # 예전 성적이 언제 지워지는지는 신청하는 때가 아니다. 재수강이 아닌 일의 때는 그 일의 검색어로 찾는다.
            ("재수강하면 이전 성적은 언제 지워지나요?", "재수강 이전 성적"), ("D+ 과목의 재수강 신청은 언제 하나요?", "재수강 신청 시기"), ("성적 정정은 언제까지 신청하나요?", "성적 정정 기한"),
        ):
            with self.subTest(asked=asked):
                self.assertEqual(keep_retake(question, asked, words), words)


if __name__ == "__main__":
    unittest.main()

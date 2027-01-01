"""잘하는 분야와 하고 싶은 일에 맞는 과목을 답하는지 확인한다(advice_words.py, course_fields.py, course_advice.py).

셋을 본다. 첫째, 그런 물음만 알아듣는지. 둘째, 권한 과목이 아직 이수하지 않은 과목이고 다음 학기에 정말 들을 수 있는지. 셋째, 네 언어의 답에 한국어가 남지 않는지.
학생은 모두 가상이다.
"""

import asyncio
import json
import re
import sys
import unittest
from decimal import Decimal
from itertools import combinations
from pathlib import Path
from typing import get_args

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.tests.test_ai_chat import SETTINGS, CallsTransport, SortingTransport, delta, sse
from app.services import curriculum_ce as curriculum
from app.services.advice_sorter import KIND_PROMPT, KINDS, NO, kind_messages, read_kind
from app.services.advice_words import Advice, could_be_advice, guess_advice, hints_advice, read_advice
from app.services.ai_chat import AiChat
from app.services.course_diagnosis import GRADE_POINTS
from app.services.course_fields import FIELD_OF, FIELDS, GOALS, courses_to_follow, field_grades, practice_grades
from app.services.demo_login import DEMO_ACCOUNTS
from app.services.localize import Lang
from app.services.record_answer import build_record_answer
from app.services.record_questions import RecordQuestion, read_question
from app.services.record_sorter import Asked, LIST_PROMPT, SORT_PROMPT, Sorting, advice_asked, carry_on, decide, follow_up, is_long, maybe_advice, needs_second_look, pieces_to_ask, with_advice, worth_asking
from app.services.student_record import read_progress, same_course


STUDENT_IDS = tuple(account[2] for account in DEMO_ACCOUNTS)
HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
ADVICE = RecordQuestion("required_courses", "advice")

ASKED = (
    ("나 뭐 잘해?", "strength", ()),
    ("내가 잘하는 분야가 뭐야", "strength", ()),
    ("내 강점이랑 약점 알려줘", "strength", ()),
    ("내 성적 보고 다음에 들을 과목 추천해줘", "strength", ()),
    ("나한테 맞는 과목 추천해줘", "strength", ()),
    ("약한 과목 보완하려면 뭐부터 들어야 해?", "weakness", ()),
    ("백엔드 개발자 하고 싶은데 뭐 들어야 해?", "goal", ("server",)),
    ("AI 쪽으로 가고 싶은데 어떤 과목 들으면 좋을까", "goal", ("ai",)),
    ("게임 개발자 되려면 무슨 과목 들어?", "goal", ("game",)),
    ("프로그래밍이랑 수학 중에 내가 뭘 더 잘했어?", "compare", ("programming", "math")),
    ("프로그래밍 과목이랑 이론 과목 중에 내가 뭘 더 잘했어?", "practice", ()),
    ("이론 과목이랑 실습 과목 중에 나는 뭐가 더 강해?", "practice", ()),
    ("자료구조 잘했는데 다음에 뭐 들으면 돼?", "after", ("GA3006",)),
    ("What am I good at?", "strength", ()),
    ("Which area am I weakest in?", "weakness", ()),
    ("I want to become a backend developer, what should I take next?", "goal", ("server",)),
    ("我擅长哪方面的课？", "strength", ()),
    ("我想做人工智能，应该选什么课？", "goal", ("ai",)),
    ("मैं किस विषय में अच्छा हूँ?", "strength", ()),
    ("मुझे AI में जाना है, कौन से कोर्स लूँ?", "goal", ("ai",)),
)
NOT_ASKED = (
    "인공지능 성적 뭐야?", "나 인공지능 들었어?", "인공지능이 뭐야?", "제일 잘한 과목이 뭐야?", "재수강해야 하는 과목 있어?", "운영체제 재수강해야 해?",
    "백엔드 개발자 연봉 얼마야?", "친구가 AI 쪽으로 가고 싶다는데 뭐 들어야 해?", "게임 개발 동아리 추천해줘", "정보보안기사 자격증 따려면 뭐 들어야 해?",
    "수강신청 언제까지야?", "수학과 복수전공하고 싶은데 뭐 들어야 해?", "AI 비교과 추천해줘", "졸업까지 몇 학점 남았어?", "전공필수 뭐 남았어?",
    "What is machine learning?", "Which professor is good for AI?", "How do I register for the AI course?", "我的人工智能成绩是多少？", "人工智能这门课教什么？",
    "मेरे ग्रेड देखकर बताओ कि कौन सा कोर्स दोबारा लेना सही रहेगा",
)


def answer(student: str, message: str, lang: str = "ko", **extra) -> str:
    return build_record_answer(ADVICE, message, student, None, lang=lang, **extra)["answer"]


class WordTest(unittest.TestCase):
    def test_what_was_asked(self):
        for message, kind, names in ASKED:
            with self.subTest(message=message):
                found = read_advice(message)
                self.assertIsNotNone(found)
                self.assertEqual((found.kind, found.names), (kind, names))
                self.assertEqual(read_question(message), ADVICE)

    def test_other_questions_keep_their_own_answer(self):
        for message in NOT_ASKED:
            with self.subTest(message=message):
                self.assertIsNone(read_advice(message))

    def test_a_message_only_the_ai_understood_still_gets_a_fitting_answer(self):
        self.assertEqual(guess_advice("백엔드 가려는 사람인데 이제 뭐 하지").names, ("server",))
        self.assertEqual(guess_advice("운체 끝냈고 이제 뭐 하지").names, ("GA3020",))
        self.assertEqual(guess_advice("이제 뭐 하지"), Advice("strength", courses=True))

    def test_the_ai_is_asked_only_when_the_message_hints_at_it(self):
        for message in ("나 코딩이랑 수학중에 뭐가 더 나음", "네트워크 쪽 나 어느정도야", "전공에서 구멍난 데가 어디야", "ai그래픽스 vs 시스템네트워크 내 점수 승자는", "딥러닝다음엔 보통 뭐로 넘어가?", "where exactly am i falling behind, like which area"):
            with self.subTest(message=message):
                self.assertTrue(hints_advice(message) and worth_asking(message) and needs_second_look(message))
        for message in ("지금까지 평점 얼마야?", "졸업까지 몇 학점 남았어?", "진로상담 몇 번 했어?", "휴학 언제까지 신청해?", "친구가 수학 쪽이 약한데 뭐 들어야 해?", "How many credits do I have left?"):
            with self.subTest(message=message):
                self.assertFalse(hints_advice(message))

    def test_the_word_the_ai_chose_becomes_a_kind(self):
        self.assertEqual([read_kind(word) for word in (*KINDS, "「약한분야」", " 진로 과목.\n")], [*KINDS.values(), "weakness", "goal"])
        self.assertEqual(read_kind(f"「{NO}」"), "")
        for word in ("", "성적", "잘하는분야입니다"):
            self.assertIsNone(read_kind(word))
        for word in (*KINDS, NO):
            self.assertIn(f"\n- {word}: ", KIND_PROMPT)
        self.assertNotIn("과목추천", SORT_PROMPT + LIST_PROMPT)   # 기록을 나누는 지시문은 그대로 둔다.

    def test_the_kind_decides_and_the_words_give_the_names(self):
        for message, kind, expected in (
            ("수학쪽 나 상태 심각한가.. 봐줘", "field", ("field", ("math",))),
            ("나 코딩이랑 수학중에 뭐가 더 나음", "compare", ("compare", ("programming", "math"))),
            ("쿠버네티스 만지는 일 하고싶은데 뭐 들음", "goal", ("goal", ("cloud",))),
            ("운체 끝냈고 이제 뭐 하지", "after", ("after", ("GA3020",))),
            ("내 점수 깎아먹는 데가 어디야", "weakness", ("weakness", ())),
        ):
            with self.subTest(message=message):
                found = guess_advice(message, kind)
                self.assertEqual((found.kind, found.names), expected)
        for message, kind in (("변리사 되려면 뭐 들어", "goal"), ("그거 다음에 뭐 들어", "after")):
            self.assertEqual(guess_advice(message, kind), Advice("strength", courses=True, unnamed=kind))
        said = build_record_answer(ADVICE, "변리사 되려면 뭐 들어", "demo-d05", None, sorting=advice_asked("변리사 되려면 뭐 들어", "goal"))["answer"]
        self.assertTrue(said.startswith("말씀하신 일에 맞춰 골라 둔 과목 목록은 아직 없습니다. 아래 과목은 그 일과 관계없이 성적만 보고 골랐습니다. 성적이 가장 좋은 분야는"), said)

    def test_word_lists_win_over_a_broad_label(self):
        message = "나 백엔드 개발자가 되고 싶은데 다음 학기에 뭐 들으면 좋을까? 추천 좀 해줘"
        sorted_as = decide(read_question(message), Sorting((Asked(RecordQuestion("required_courses", "next_term"), message),)), message)
        self.assertEqual(sorted_as.asked[0].question, ADVICE)

    def test_two_questions_keep_both_answers(self):
        message = "비교과 몇 점 남았는지랑 백엔드 하려면 뭐 들어야 하는지 알려줘"
        mileage, later = Asked(RecordQuestion("extracurricular"), "비교과 몇 점 남았는지"), "백엔드 하려면 뭐 들어야 하는지"
        for said in (Sorting((mileage, Asked(RecordQuestion("required_courses", "next_term"), later))), Sorting((mileage,), rules=True, rule_words=(later,))):
            with self.subTest(said=said):
                self.assertEqual(maybe_advice(said, message), (later,))
                self.assertEqual(with_advice(said, {later: "goal"}, message), Sorting((mileage, Asked(ADVICE, later, "goal"))))
                self.assertEqual(with_advice(said, {}, message), said)
        # 분야의 이름이 다른 말에만 있으면 글 전체를 읽는다.
        whole = "네트워크 쪽 들은 거랑 앞으로 더 들을 거 알려줘"
        self.assertEqual(with_advice(Sorting((Asked(RecordQuestion("grades", "taken"), "앞으로 더 들을 거"),)), {"앞으로 더 들을 거": "field"}, whole).asked, (Asked(ADVICE, whole, "field"),))
        self.assertEqual(maybe_advice(Sorting(rules=True), "코딩이랑 수학 중에 뭐가 더 나아"), ("코딩이랑 수학 중에 뭐가 더 나아",))

    def test_the_server_asks_for_the_kind_first(self):
        def chat(*said, kinds=()):
            calls = SortingTransport(*(sse(delta(content=text)) for text in said), kinds=kinds)
            return AiChat(SETTINGS, transport=calls), calls
        message = "네트워크 쪽 나 어느정도야"
        one, calls = chat("전공평점", kinds=["분야하나"])
        self.assertEqual(asyncio.run(one.sort_record(message)), advice_asked(message, "field"))
        self.assertEqual(calls.kind_calls, [kind_messages(message)])
        other, calls = chat("성적", kinds=["아님"])
        self.assertEqual(asyncio.run(other.sort_record(message)).asked[0].question, RecordQuestion("grades"))
        self.assertEqual((len(calls.calls), len(calls.kind_calls)), (1, 1))
        both = "비교과 몇 점 남았는지랑 백엔드 하려면 뭐 들어야 하는지 알려줘"
        two, calls = chat("비교과", "비교과 | 비교과 몇 점 남았는지\n다음학기 | 백엔드 하려면 뭐 들어야 하는지", kinds=["진로과목"])
        self.assertEqual([item.question for item in asyncio.run(two.sort_record(both)).asked], [RecordQuestion("extracurricular"), ADVICE])
        self.assertEqual(calls.kind_calls[0], kind_messages("백엔드 하려면 뭐 들어야 하는지 알려줘"))

    def test_words_nobody_thought_of_are_shown_to_the_ai(self):
        """아는 말이 하나도 없는 글도 과목 추천인지 물어본다. 학점 수, 학기, 과목 하나를 물은 글은 묻지 않는다."""
        for message, label, kind in (("내 성적표 쭉 보면 그나마 사람 구실하는 과목이 어느 쪽이야? ㅋㅋ", "성적", "잘하는분야"), ("소프트웨어 vs 하드웨어 내 점수로 승자는?", "규정", "분야비교"), ("컴네 끝났는데 담코스 뭐임", "다음학기", "다음과목")):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in self.sort(message, kind, label=label).asked], [ADVICE])
        for message in ("평점 제일 많이 깎아먹은 학기 어디임", "1학년 때 망친 과목 뭐였지? 제일 낮은 거 하나", "A+ 몇 개야 나 ㅎㅎ 자랑좀 하게", "기본전공으로 가는게 나아 심화로 가는게 나아?", "머신러닝 들으려면 선형대수 먼저 들어야 하나요?"):
            with self.subTest(message=message):
                self.assertFalse(could_be_advice(message))

    def test_one_noun_and_one_advice_question(self):
        """「총 평점이랑 내가 제일 쎈 분야」처럼 이름 하나를 이어 붙인 글도 둘 다 답한다."""
        for message, expected in (("총 평점이랑 내가 제일 쎈 분야 같이 알려줘", [RecordQuestion("grades"), ADVICE]), ("내가 제일 쎈 분야랑 비교과 점수 알려줘", [ADVICE, RecordQuestion("extracurricular")])):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in self.sort(message, "잘하는분야", listed=f"성적 | {message}", label="성적").asked], expected)

    def test_both_halves_about_one_field_are_one_answer(self):
        """AI가 「해 놓은 것」과 「남은 것」으로 나누어도 분야 하나의 이야기다."""
        message = "그래픽스 멀티미디어 이런계열 내가 해논거랑 앞으로 들을수있는거 정리해줘"
        said = self.sort(message, {message: "분야하나"}, label="들은과목", listed="들은과목 | 내가 해논거 정리해줘\n다음학기 | 앞으로 들을수있는거 정리해줘")
        self.assertEqual([item.question for item in said.asked], [ADVICE])

    def test_what_is_missing_to_graduate_is_not_a_weak_field(self):
        message = "저 이대로 가면 내년 2월에 졸업 되는 상태인가요? 부족한거 있음 미리 알고싶어요"
        self.assertEqual([item.question for item in self.sort(message, "약한분야", "약한분야", label="졸업", listed="졸업 | 저 이대로 가면 내년 2월에 졸업 되는 상태인가요").asked], [RecordQuestion("graduation")])

    def test_a_sentence_the_words_do_not_know_is_labelled_alone(self):
        """「취업교육 몇 번 들었어?」를 낱말표는 모른다. 앞에 적은 「백엔드」를 붙이지 않고 그 문장만 AI에게 고르게 한다."""
        message = "백엔드 개발자가 되고 싶어. 취업교육 몇 번 들었어? 그리고 뭐 들어야 해?"
        transport = SortingTransport(sse(delta(content="규정")), sse(delta(content="취업교육")), kinds=["아님", "진로과목"])
        said = asyncio.run(AiChat(SETTINGS, transport=transport).sort_record(message))
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("extracurricular", "career_education"), ADVICE])
        self.assertIn("취업교육 몇 번 들었어?", transport.kind_calls[0][1]["content"])
        self.assertNotIn("백엔드", transport.kind_calls[0][1]["content"])

    def test_a_field_named_like_a_course_follows_the_ai(self):
        """「임베디드 얼마나 팠나」의 임베디드는 과목 이름이면서 분야 이름이다."""
        for message, kind, listed in (
            ("임베디드 얼마나 팠나 나", "분야하나", ""), ("computer network me mera kya scene hai aur usme kya kya padhna reh gaya", "분야하나", ""),
            ("web stuff vs databases, where did i do better", "분야비교", "성적 | web stuff vs databases, where did i do better"),
        ):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in self.sort(message, kind, label="과목", listed=listed).asked], [ADVICE])
        self.assertEqual([item.question for item in self.sort("데이터베이스 성적 뭐야", "아님", label="과목", listed="과목 | 데이터베이스 성적 뭐야").asked], [RecordQuestion("grades", "course")])

    def test_a_course_named_before_the_grade_is_kept(self):
        message = "i know i bombed linear algebra lol what was the actual grade"
        said = self.sort(message, "아님", label="성적", listed="성적 | what was the actual grade")
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("grades", "course")])

    def test_two_courses_of_one_field_are_compared_as_courses(self):
        (only,) = self.sort("운영체제쪽이랑 네트워크쪽중에 내가 뭘더 잘했어?", "분야비교", label="성적").asked
        self.assertEqual(only.question, RecordQuestion("grades", "course"))
        self.assertIn("성적이 더 높은 과목은 컴퓨터네트워크입니다", build_record_answer(only.question, only.words, "demo-d02", None, sorting=Sorting((only,)))["answer"])
        self.assertEqual(guess_advice("나 자료구조 알고리즘 이런 쪽이 나아 아니면 네트워크가 나아", "compare").names, ("programming", "system"))

    def test_a_told_situation_is_not_a_question_about_the_rules(self):
        """「함께 물으신 다른 것은 넣지 못했습니다」는 정말로 더 물었을 때만 적는다."""
        told = "이번 봄에 복학합니다. 입대 전에 그나마 성적이 좋았던 쪽을 살려서 시간표를 짜 보려고 합니다. 어떤 과목이 어울릴지 추천 부탁드립니다."
        asked = "백엔드 하려면 뭐 들어야 해? 그리고 학사경고 받으면 어떻게 돼?"
        self.assertEqual([self.sort(message, "잘하는분야" if message is told else {"백엔드 하려면 뭐 들어야 해?": "진로과목"}, label="규정").rules for message in (told, asked)], [False, True])

    def test_two_courses_are_not_turned_into_two_fields(self):
        """「네트워크랑 알고리즘」은 과목 이름이다. 분야로 견주면 이긴 쪽이 뒤바뀐다. 아직 안 들은 과목이면 그 과목이 든 분야로 견주고, 분야도 견줄 수 없으면 과목마다 아는 것을 말한다."""
        for message in ("네트워크랑 알고리즘 중에 뭐가 성적 더 높아?", "networks vs algorithms, where did i do better", "运营体系不算，操作系统和网络哪门我考得更好？"):
            for listed in (f"과목 | {message}", f"성적 | {message}"):
                said = self.sort(message, "분야비교", label="성적", listed=listed)
                self.assertEqual([item.question for item in said.asked], [RecordQuestion("grades", "course")], message)
                self.assertIn("성적이 더 높은 과목은 컴퓨터네트워크입니다(B0)", build_record_answer(said.asked[0].question, message, "demo-d02", None, sorting=said)["answer"])
        message = "networks vs databases, where did i do better"
        self.assertIn("컴퓨터네트워크(GA3021): 들은 기록이 없습니다.", build_record_answer(RecordQuestion("grades", "course"), message, "demo-d04", None, sorting=advice_asked(message, "compare"))["answer"])
        # 사정으로 댄 과목은 견줄 분야가 아니다.
        self.assertNotEqual(guess_advice("자료구조는 B 받았는데 게임이랑 보안 중에 뭐가 나한테 더 맞아?", "compare").kind, "compare")

    def test_courses_told_in_passing_are_not_compared(self):
        """「자료구조랑 운영체제 들었는데」의 두 과목은 사정이고, 견준 것은 뒤의 두 분야다."""
        for message, names in (("자료구조랑 운영체제 들었는데 수학이랑 프로그래밍 중에 뭐가 나아?", ("programming", "math")), ("I took data structures and OS. Am I better at math or programming?", ("programming", "math")),
                               ("자료구조랑 알고리즘 둘 다 A인데 나 웹이 나아 시스템이 나아?", ("system", "web_app"))):
            asked = advice_asked(message, "compare").asked[0]
            self.assertEqual((asked.question, guess_advice(asked.words, asked.kind).names), (ADVICE, names), message)
        for message, count in (("자료구조, 운영체제, 네트워크 중에 뭐 제일 잘했어?", 3), ("알고리즘1이랑 알고리즘2 중에 뭐 더 잘했어?", 2)):
            asked = advice_asked(message, "compare").asked[0]
            self.assertEqual((asked.question, len(asked.words.partition(" 중에")[0].split("랑 "))), (RecordQuestion("grades", "course"), count), message)

    def test_a_weak_field_named_in_another_language(self):
        for message, name in (("main programming me weak hu, kaunsa course lu", "programming"), ("math is my weak point, which class fixes that", "math"), ("bhai maths wale subjects me halat kharab hai meri", "math"), ("programming me marks kam aa rahe hain", "programming")):
            self.assertEqual(guess_advice(message, "weakness").names, (name,), message)

    def test_two_questions_on_two_lines_stay_two(self):
        said = self.sort("내 평점 알려줘\n뭐 잘해", {"뭐 잘해": "잘하는분야"}, label="성적")
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("grades"), ADVICE])

    def test_a_field_in_passing_is_not_the_weak_one(self):
        for message in ("수학 빼고 약한 거 뭐야?", "Besides math, what am I weak at?", "除了数学我还有什么弱项？", "math ke alawa meri kamzori kya hai", "프로그래밍은 A+인데 내 약점은 뭐야?", "I got an A in programming, so what is my weakness?",
                        "3학년 재학 중이고 프로젝트 수업 위주로 들었습니다. 제 약점을 보완할 과목을 추천해 주세요."):
            with self.subTest(message=message):
                self.assertEqual(guess_advice(message, "weakness").kind, "weakness")

    def test_an_average_asked_of_a_side_is_told(self):
        for message, kind in (("보안 쪽 성적 평균이 몇이야?", "field"), ("How good am I in security?", "field"), ("보안 쪽은 어디까지 했고 성적은 어때?", "goal")):
            self.assertEqual(guess_advice(message, "field").kind, kind, message)

    def test_a_grade_told_in_passing_does_not_narrow_the_question(self):
        for message, listed in (("I got a C in operating systems. What was my best grade?", "What was my best grade"), ("자료구조 B 받았는데 내가 제일 잘한 과목이 뭐였지?", "내가 제일 잘한 과목이 뭐였지")):
            said = self.sort(message, "아님", label="성적", listed=f"성적 | {listed}")
            self.assertEqual(said.asked[0].words, listed, message)

    def test_the_ai_is_followed_when_nothing_to_take_is_asked(self):
        for message in ("알고리즘 A+인데 다음에 조교 할 수 있어?", "운영체제 재밌었는데 다음에 시험은 언제 봐?"):
            said = self.sort(message, "아님", label="규정")
            self.assertTrue(said is None or ADVICE not in [item.question for item in said.asked], message)

    def test_a_question_of_its_own_after_a_pointing_word_is_kept(self):
        said = self.sort("나 뭐 잘해? 몇 번 지도교수님 만났어?", {"나 뭐 잘해?": "잘하는분야"}, label="지도교수상담")
        self.assertEqual([item.question for item in said.asked], [ADVICE, RecordQuestion("extracurricular", "advisor")])
        self.assertTrue(self.sort("내 강점이 뭐야? 이건 다른 질문인데 셔틀버스 몇 시에 와?", {"내 강점이 뭐야?": "잘하는분야"}, label="규정").rules)

    def test_the_note_about_what_was_left_out(self):
        """모르겠다고 적은 규정은 물은 것이고, 「답변 주시면 감사하겠습니다」는 물은 것이 아니다."""
        self.assertTrue(self.sort("휴학 신청 방법도 모르겠어요. 평점이랑 전공 성적 보고 제가 잘하는 쪽으로 과목 추천해 주세요.", "잘하는분야", label="규정").rules)
        for message in ("제가 어느 분야를 잘하나요? 답변 주시면 감사하겠습니다.", "제가 어느 분야를 잘하나요? 도와주시면 감사하겠습니다", "저는 광주시에서 온 학생입니다. 제가 잘하는 분야 알려 주세요.", "main kis field me strong hu? batao"):
            said = self.sort(message, {"잘하": "잘하는분야", "strong": "잘하는분야"}, label="규정")
            self.assertEqual(([item.question for item in said.asked], said.rules), ([ADVICE], False), message)

    def test_a_message_broken_over_lines(self):
        message = "회로 이런거\n하드웨어쪽이 진짜 바닥이거든요\n근데 계속 도망만 다니면 안될거 같아서\n보충되는 강의\n있을까요"
        said = self.sort(message, "약한분야", label="규정")
        self.assertEqual([item.question for item in said.asked], [ADVICE])
        self.assertEqual(guess_advice(said.asked[0].words, said.asked[0].kind).names, ("system",))

    def test_lines_are_not_glued_together(self):
        """줄을 바꿔 적은 글에서 서로 다른 두 질문을 한 질문으로 붙이지 않는다. 「있을까요」만 적은 줄은 따로 물은 것이 아니다."""
        for message, pieces in (("내 평점 알려줘\n뭐 잘해", 2), ("나 뭐 잘해\n뭐 들어야 돼", 2), ("비교과 몇점임\n추천 과목 있어?", 2), ("보충되는 강의\n있을까요", 0), ("내 약점이\n뭔가요", 0)):
            with self.subTest(message=message):
                self.assertEqual(len(pieces_to_ask(message)), pieces)

    def test_whether_the_named_field_is_a_reason_or_the_question(self):
        """「수학 때문에 평점이 떨어지는데 뭐 들어야 해?」는 수학을, 「코딩은 재밌는데 내 약점이 뭐야?」는 모든 분야를 견주어 답한다."""
        for message, names in (
            ("수학 때문에 평점이 떨어지는데 뭐 들어야 해?", ("math",)), ("수학 기초가 없어서 계속 헤매는데 약점 보완하려면 뭐 들어?", ("math",)), ("is math my weak spot?", ("math",)), ("수학에서 내가 약한 게 뭐야", ("math",)),
            ("코딩은 항상 C만 나오는데 약한 거 보완하려면 뭐 들어?", ("programming",)), ("main programming me weak hu, kaunsa course lu", ("programming",)), ("数学听不懂，该修什么课", ("math",)),
            ("코딩은 재밌는데 내 약점이 뭐야?", ()), ("프로그래밍은 A+인데 내 약점은 뭐야?", ()), ("프로그래밍은 자신 있는데 어느 쪽이 약해?", ()), ("I like coding, but what are my weaknesses?", ()), ("i like coding where am i weak", ()),
            ("编程我拿了A+，那我的弱项是什么？", ()), ("coding achi hai meri, mera kaunsa area weak hai?", ()), ("C언어 들었는데 내 약점이 뭐야?", ()), ("수학 쪽은 괜찮은데 내가 약한 쪽은 어디야?", ()),
        ):
            with self.subTest(message=message):
                found = guess_advice(message, "weakness")
                self.assertEqual((found.kind, found.names), ("field" if names else "weakness", names))

    def test_a_field_the_student_leaves_out_is_not_ranked(self):
        """수학이 가장 낮은 학생이 「수학 빼고」라고 물으면 그다음으로 낮은 분야로 답하고, 뺐다고 밝힌다."""
        for message, lang, note in (
            ("수학 빼고 약한 거 뭐야?", "ko", "수학 분야는 빼고 견주었습니다."), ("without math, what's my weakest area?", "en", "This comparison leaves out math."),
            ("除了数学我还有什么弱项？", "zh", "比较时未包括数学方面。"), ("गणित को छोड़कर मैं किसमें कमज़ोर हूँ?", "hi", "यह तुलना गणित को छोड़कर की गई है।"),
        ):
            with self.subTest(lang=lang):
                found = guess_advice(message, "weakness")
                self.assertEqual((found.kind, found.names, found.without), ("weakness", (), ("math",)))
                whole, without = (build_record_answer(ADVICE, text, "demo-d07", None, lang=lang, sorting=Sorting((Asked(ADVICE, text, "weakness"),)))["answer"] for text in ("내 약점이 뭐야?", message))
                self.assertNotIn(note, whole)
                self.assertIn(note, without)
                self.assertNotEqual(whole.split("\n")[0], without.split("\n")[0])

    def test_one_side_is_counted_once(self):
        """「보안」은 분야 이름이면서 진로 이름이다. 둘로 세면 「자료구조 쪽이 나아, 보안 쪽이 나아?」의 앞쪽을 놓친다."""
        for message, names in (
            ("자료구조 알고리즘 이런 쪽이 나아, 보안 쪽이 나아?", ("programming", "system")), ("알고리즘이랑 수학 중에 뭐가 나아?", ("programming", "math")), ("알고리즘 쪽이 나아 앱 쪽이 나아?", ("programming", "web_app")),
        ):
            with self.subTest(message=message):
                self.assertEqual(set(guess_advice(message, "compare").names), set(names))

    def test_level_in_one_field(self):
        """분야 하나의 수준을 물은 글에는 그 분야로 답한다. AI는 이런 글을 「잘하는분야」라고 한다."""
        for message, name in (("선대 이산 확통 다 합쳐서 나 수학 어느정도 수준이야", "math"), ("플밍 실력 내 성적으로 보면 상중하 어디쯤?", "programming"), ("hows my math looking", "math")):
            self.assertEqual(guess_advice(message, "strength"), Advice("field", (name,), True), message)
        for message in ("내 실력 어느 정도야?", "코딩 좋아하는데 나 뭐 잘해?"):
            self.assertEqual(guess_advice(message, "strength").kind, "strength", message)
        self.assertEqual(guess_advice("수학은 잘하는데 다른 분야는 수준이 어때?", "strength").without, ("math",))

    def test_words_told_before_the_question(self):
        """빼 달라고 한 분야나 견줄 두 분야가 앞말에만 있어도 답에 넣는다."""
        message = "수학쪽은 됐고 전공에서 내가 젤 자신있어해도 되는 분야가 뭐야"
        said = self.sort(message, "잘하는분야", label="성적", listed="심화전공 | 내가 젤 자신있어해도 되는 분야가 뭐야")
        self.assertEqual(guess_advice(said.asked[0].words, said.asked[0].kind).without, ("math",))
        message = "제가 시스템 쪽이랑 데이터 쪽 중에서 진로를 고민하고 있는데요. 성적만 놓고 보면 어느 쪽이 더 나은 편인가요? 그리고 평점 알려주세요."
        said = self.sort(message, {"어느 쪽": "잘하는분야"}, label="평점", listed="평점 | 평점 알려주세요")
        self.assertEqual(guess_advice(said.asked[0].words, said.asked[0].kind), Advice("compare", ("system", "ai_media")))
        message = "제가 시스템 쪽이랑 데이터 쪽 중에서 진로를 고민하고 있는데요, 성적만 놓고 보면 어느 쪽이 더 나은 편인가요?"
        said = self.sort(message, "잘하는분야", label="성적", listed="성적 | 성적만 놓고 보면 어느 쪽이 더 나은 편인가요")
        self.assertEqual(guess_advice(said.asked[0].words, said.asked[0].kind), Advice("compare", ("system", "ai_media")))
        said = self.sort("C प्रोग्रामिंग और जावा में से मैं किसमें बेहतर हूँ?", "분야비교", label="규정")
        self.assertEqual(said.asked[0].question, RecordQuestion("grades", "course"))
        pieces = pieces_to_ask("毕业以后想做前端开发,还应该选哪些课?顺便帮我看下课外活动积分有多少")
        self.assertEqual(pieces[1][0], "帮我看下课外活动积分有多少")

    def test_how_i_do_in_one_field(self):
        """「나 데베쪽 어때」에 AI는 「아님」이라고 한다. 내 것이고 분야 하나를 댄 글은 낱말표를 따른다. 「AI 쪽 전망 어때?」는 아니다."""
        for message, name in (("나 데베쪽 어때", "web_app"), ("네트워크 관련 과목들 성적 괜찮은 편인가요?", "system"), ("수학쪽 성적 어때?", "math")):
            with self.subTest(message=message):
                self.assertEqual(read_advice(message), Advice("field", (name,), True))
                self.assertEqual([item.question for item in self.sort(message, "아님", label="규정", listed="규정 | " + message).asked], [ADVICE])
        for message in ("AI 쪽 전망 어때?", "데이터베이스 수업 어때?", "보안 동아리 어때?", "AI 분야 교수님 어때?"):
            with self.subTest(message=message):
                self.assertIsNone(read_advice(message))
        self.assertEqual(read_advice("자구 끝냈음 담은?"), Advice("after", ("GA3006",), True))

    def test_areas_of_liberal_arts_are_not_fields(self):
        message = "교양 몇학점 들었는지랑 어느영역이 부족한지 보여줘"
        self.assertEqual([text for _, text in pieces_to_ask(message)], ["교양 몇학점 들었는지", "교양 어느영역이 부족한지 보여줘"])
        said = self.sort(message, {"교양 어느영역": "아님", "어느영역": "약한분야"}, label="교양학점", listed="교양학점 | 교양 몇학점 들었는지\n규정 | 어느영역이 부족한지")
        self.assertNotIn(ADVICE, [item.question for item in said.asked])

    def test_grades_in_a_field_named_by_a_job(self):
        """「백엔드 쪽 성적 어때?」에는 분야 이름이 없다. 잘하는 분야가 아니라 백엔드에 필요한 과목으로 답한다."""
        for message, expected in (("백엔드 쪽 성적 어때?", ("goal", ("server",))), ("보안 쪽 성적 어때?", ("field", ("system",))), ("보안 쪽은 어디까지 했어?", ("goal", ("security",)))):
            with self.subTest(message=message):
                found = guess_advice(message, "field")
                self.assertEqual((found.kind, found.names), expected)

    def test_courses_not_yet_taken_are_compared_by_their_fields(self):
        """D07은 네트워크를 아직 듣지 않았다. 두 가지를 함께 물어도 「들은 기록이 없습니다」로 끝나지 않는다."""
        one = Asked(RecordQuestion("grades", "course"), "운영체제랑 데이터베이스 중에 내가 뭘 더 잘했어?", "compare")   # D04는 데이터베이스를 듣지 않았고, 웹·앱 과목도 하나뿐이다.
        self.assertIn("운영체제(GA3020) 성적은 B0입니다", build_record_answer(one.question, one.words, "demo-d04", None, sorting=Sorting((one,)))["answer"])
        for asked in (("네트워크랑 알고리즘 중에 뭐가 더 높아?",), ("네트워크랑 알고리즘 중에 뭐가 더 높아?", "총 평점 알려줘")):
            with self.subTest(asked=asked):
                items = [Asked(RecordQuestion("grades", "course"), asked[0], "compare"), *(Asked(RecordQuestion("grades"), words) for words in asked[1:])]
                answer = build_record_answer(items[0].question, " ".join(asked), "demo-d07", None, sorting=Sorting(tuple(items)))["answer"]
                self.assertIn("평점이 더 높은 분야는", answer)

    def test_a_course_is_told_apart_from_the_one_left_out(self):
        for message, left, kept in (("데이터베이스 말고 자료구조랑 알고리즘 중에 뭐가 더 높아?", "데이터베이스", "자료구조"), ("자료구조 B 받았어. 운영체제랑 네트워크 중에는 뭐가 더 높아?", "자료구조", "운영체제")):
            with self.subTest(message=message):
                words = self.sort(message, "분야비교", label="과목").asked[0].words
                self.assertNotIn(left, words)
                self.assertIn(kept, words)

    def test_closing_words_bring_no_note(self):
        """「답변 부탁드립니다」, 「batao na」는 물은 것이 아니므로 「규정은 따로 물어보세요」가 붙지 않는다."""
        for message in ("제 강점이 뭔가요? 빠른 답변 부탁드립니다", "제가 어느 쪽에 강한가요? 도와주세요", "What am I good at? Could you tell me please?", "我擅长哪个方面？麻烦告诉我一下", "main kis field me strong hu? batao na", "저는 여주시에서 통학합니다. 제가 잘하는 분야 알려 주세요."):
            with self.subTest(message=message):
                said = self.sort(message, "잘하는분야", label="규정")
                self.assertEqual(([item.question for item in said.asked], said.rules), ([ADVICE], False))

    def test_what_is_told_first_does_not_hide_the_question(self):
        """「교수님이 상담해 주시길래」는 사정이다. AI가 「진로상담」이라고 해도 물은 것은 강한 분야다."""
        message = "교수님이 상담해 주시길래 진로 얘기를 했어요. 제가 강한 분야가 어디인가요?"
        self.assertEqual([item.question for item in self.sort(message, "잘하는분야", label="진로상담", listed="진로상담 | 제가 강한 분야가 어디인가요?").asked], [ADVICE])
        self.assertEqual(pieces_to_ask("나 뭐 잘해? 왜 물어보냐면 진로를 정해야 해서"), ())
        self.assertEqual([piece for piece, _ in pieces_to_ask("mera gpa kitna hai aur mera strong area kaunsa hai? batao")], ["mera gpa kitna hai", "mera strong area kaunsa hai?"])
        self.assertEqual(pieces_to_ask("AI aur database me se kisme mere number zyada hain?"), ())

    def test_a_grade_asked_after_a_strength_is_kept(self):
        message = "코딩은 잘하는데 데이터베이스 성적 뭐야? 그리고 뭐 들어야 해?"
        said = self.sort(message, {"뭐 들어야": "잘하는분야"}, label="과목", listed="과목 | 데이터베이스 성적 뭐야\n다음학기 | 뭐 들어야 해")
        self.assertIn(RecordQuestion("grades", "course"), [item.question for item in said.asked])

    def test_a_sentence_that_only_points_back_is_not_a_question_of_its_own(self):
        """「남은거 있음?」을 따로 떼면 AI는 졸업 요건을 물었다고 한다. 앞에서 물은 분야의 이야기다."""
        said = self.sort("디비쪽은 어느정도 해놨어? 남은거 있음?", {"디비쪽": "분야하나"}, label="졸업")
        self.assertEqual(([item.question for item in said.asked], said.rules), ([ADVICE], False))

    def test_the_gpa_asked_in_passing_is_kept(self):
        message = "AI aur database me se kisme mere number zyada aaye hain, total cgpa bhi bata dena"
        self.assertEqual([item.question for item in self.sort(message, "분야비교", label="성적", listed=f"성적 | {message}").asked], [ADVICE, RecordQuestion("grades")])

    def test_what_a_field_question_is_answered_with(self):
        """「보안 쪽은 어디까지 했어?」는 시스템·네트워크 분야가 아니라 보안에 필요한 과목으로 답한다. 못한다고 이름을 댄 분야는 그 분야로 답한다."""
        for message, kind, expected in (
            ("보안 쪽은 내가 어디까지 했고 뭐가 남았어", "field", ("goal", ("security",))), ("임베디드 얼마나 팠나 나", "field", ("goal", ("embedded",))), ("나 인공지능쪽은 얼마나 했어?", "field", ("field", ("ai_media",))),
            ("bhai maths wale subjects me halat kharab hai meri, kaunsa course lu", "weakness", ("field", ("math",))), ("수학은 잘하는데 내가 약한 분야는 뭐야?", "weakness", ("weakness", ())), ("네트웤 분야 어디까지 들었는지", "field", ("field", ("system",))),
        ):
            with self.subTest(message=message):
                found = guess_advice(message, kind)
                self.assertEqual((found.kind, found.names), expected)

    def test_what_the_list_left_out_is_still_answered(self):
        message = "hows my security side looking, n how many credits do i still need to finish"
        self.assertEqual({item.question for item in self.sort(message, {"hows my": "분야하나"}, label="학점", listed="학점 | n how many credits do i still need to finish").asked}, {ADVICE, RecordQuestion("credits")})
        message = "毕业后打算进游戏公司做客户端开发,按我已经修过的课来算,还差些什么"
        self.assertEqual([item.question for item in self.sort(message, "진로과목", label="졸업", listed=f"졸업 | {message}").asked], [ADVICE])
        message = "재수강을 여태 몇 번 했는지 확인 부탁드리고요, 강의식 수업과 실험·실습 수업 중 제게 더 맞는 쪽도 함께 말씀해 주시면 감사하겠습니다."
        self.assertEqual([item.question for item in self.sort(message, {"강의식": "수업방식"}, label="재수강").asked], [RecordQuestion("required_courses", "retake"), ADVICE])
        self.assertEqual([item.question for item in self.sort("자구 들엇는데 그담 뭐들어", "아님", label="다음학기").asked], [ADVICE])

    def test_a_sentence_naming_several_things_is_also_asked_as_a_whole(self):
        """문장 하나에 기록 이름이 여럿이어도 과목 추천인지 함께 묻는다."""
        for message, kind, listed in (
            ("computer graphics - where do i stand and whats still untaken", "분야하나", "과목 | computer graphics - where do i stand and whats still untaken"),
            ("안녕하세요, 3학년 재학생입니다. 이번에 면담 전에 자기소개를 써야 해서요. 지금까지 이수한 전공 중에서 제가 두각을 나타낸 분야가 무엇인지 말씀해 주시면 감사하겠습니다.", "잘하는분야", "성적 | 이수한 전공"),
        ):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in self.sort(message, {message: kind}, listed=listed).asked], [ADVICE])
        self.assertEqual([item.question for item in self.sort("1학년 2학기 평점이랑 진로상담 횟수 알려줘", {}, label="성적", listed="성적 | 1학년 2학기 평점\n진로상담 | 진로상담 횟수").asked], [RecordQuestion("grades", "y1-2"), RecordQuestion("extracurricular", "counseling")])

    def test_a_rule_sentence_next_to_advice_is_told_apart(self):
        message = "백엔드 개발자가 되고 싶어. 뭐 들어야 해? 그리고 도서관은 몇 시까지 해?"
        said = self.sort(message, "진로과목", "아님", label="규정", listed="규정")
        self.assertEqual(([item.question for item in said.asked], said.rules), ([ADVICE], True))

    def test_a_record_after_a_told_reason_is_not_shown_as_advice(self):
        message = "수학이 약한데 졸업까지 몇 학점 남았어? 그리고 지금 평점은 몇이야?"
        said = self.sort(message, "약한분야", "약한분야", "약한분야", label="학점", listed="학점 | 졸업까지 몇 학점 남았어\n성적 | 지금 평점은 몇이야")
        self.assertEqual([item.question for item in said.asked], [RecordQuestion("credits"), RecordQuestion("grades")])

    def test_a_record_named_plainly_wins_over_the_kind(self):
        """AI가 잘못 짚어도, 콕 집어 물은 기록은 그 기록으로 답한다."""
        self.assertEqual([item.question for item in self.sort("상담 다녀온 거 제대로 올라가 있나 봐줘", "진로과목", label="진로상담").asked], [RecordQuestion("extracurricular", "counseling")])

    def test_a_slow_or_failed_kind_call_does_not_stop_the_next_one(self):
        message = "네트워크 쪽 나 어느정도야"
        for first in ("아" * 200, "모르겠습니다"):
            calls = SortingTransport(sse(delta(content="전공평점")), kinds=[first])
            said = asyncio.run(AiChat(SETTINGS, transport=calls).sort_record(message))
            self.assertEqual((said.asked[0].question, len(calls.calls), len(calls.kind_calls)), (RecordQuestion("grades", "major"), 1, 1))
        # 낱말표가 이미 답을 알면 더 묻지 않는다.
        calls = SortingTransport(sse(delta(content="성적")), kinds=["모르겠습니다"])
        self.assertIsNone(asyncio.run(AiChat(SETTINGS, transport=calls).sort_record("나 뭐 잘해?", own=True)))

    def test_the_ai_can_say_it_is_about_the_rules(self):
        message = "수학을 못하는데 계절학기에 들으면 학기당 학점 제한에 포함되나요"
        calls = SortingTransport(sse(delta(content="규정")), kinds=["아님"])
        said = asyncio.run(AiChat(SETTINGS, transport=calls).sort_record(message, own=True))
        self.assertIsNone(decide(ADVICE, said, message))
        place = "강점을 찾고 싶은데 상담은 어디서 받아?"   # 장소는 기록에 없으므로 두 번 묻지 않는다.
        calls = SortingTransport(sse(delta(content="진로상담")), kinds=["아님"])
        self.assertEqual(asyncio.run(AiChat(SETTINGS, transport=calls).sort_record(place)), Sorting(rules=True))
        plain = "내성적보고 어울리는 전선 몇개만 골라줘"
        self.assertEqual(decide(read_question(plain), Sorting(rules=True), plain).asked[0].question, ADVICE)

    def test_both_halves_joined_by_and_are_answered(self):
        for message, other, question, later, kind in (
            ("나 평점 몇이고 어느 쪽이 약해?", "나 평점 몇이고", RecordQuestion("grades"), "어느 쪽이 약해?", "약한분야"),
            ("전공필수 뭐 남았고 시스템 쪽은 나 어때", "전공필수 뭐 남았고", RecordQuestion("required_courses"), "시스템 쪽은 나 어때", "분야하나"),
        ):
            with self.subTest(message=message):
                label = {"grades": "성적", "required_courses": "전공필수"}[question.topic]
                replies = ([] if read_question(message) else [label]) + [f"{label} | {other}\n성적 | {later}"]
                calls = SortingTransport(*(sse(delta(content=text)) for text in replies), kinds=[kind, kind])
                said = decide(read_question(message), asyncio.run(AiChat(SETTINGS, transport=calls).sort_record(message, own=read_question(message) is not None)), message)
                self.assertEqual([item.question for item in said.asked], [question, ADVICE])

    def test_a_correct_split_survives_without_the_kind(self):
        message = "졸업까지 몇 학점 남았어? 그리고 내가 잘하는 분야가 뭐야?"
        said = Sorting((Asked(RecordQuestion("credits"), "졸업까지 몇 학점 남았어"), Asked(RecordQuestion("grades"), "내가 잘하는 분야가 뭐야")))
        self.assertEqual([item.question for item in decide(read_question(message), said, message).asked], [RecordQuestion("credits"), ADVICE])

    def test_two_kinds_of_advice_are_both_answered(self):
        message = "내가 잘하는 분야가 뭐고, 백엔드 하려면 뭐 들어야 해?"
        first, second = "내가 잘하는 분야가 뭐고", "백엔드 하려면 뭐 들어야 해"
        said = with_advice(Sorting((Asked(RecordQuestion("grades"), first), Asked(RecordQuestion("required_courses", "next_term"), second))), {first: "strength", second: "goal"}, message)
        self.assertEqual([item.kind for item in said.asked], ["strength", "goal"])
        told = build_record_answer(ADVICE, message, "demo-d05", None, sorting=said)["answer"]
        self.assertIn("성적이 가장 좋은 분야는", told)
        self.assertIn("백엔드·서버 개발에 도움이 되는", told)
        again = with_advice(Sorting((Asked(RecordQuestion("grades"), first), Asked(RecordQuestion("grades", "major"), "잘하는 분야 알려줘"))), {first: "strength", "잘하는 분야 알려줘": "strength"}, message)
        self.assertEqual(len(again.asked), 1)

    def test_the_rules_half_is_not_dropped_silently(self):
        message = "학점포기 제도가 뭐야? 그리고 내가 잘하는 분야는 뭐야?"
        for said in (Sorting(rules=True), Sorting(rules=True, rule_words=("학점포기 제도가 뭐야", "내가 잘하는 분야는 뭐야"))):
            kinds = {words: "strength" for words in maybe_advice(said, message) if "잘하는" in words}
            self.assertTrue(kinds)
            self.assertTrue(with_advice(said, kinds, message).rules)
        # 규정을 물은 말이 없으면 「규정은 따로 보내 주세요」라고 적지 않는다.
        alone = "데이터 엔지니어 목표. 컴공 전공 중에 꼭 챙겨야할 과목 추천 ㄱㄱ"
        self.assertFalse(with_advice(Sorting(rules=True), {alone: "goal"}, alone).rules)

    def test_a_course_before_another_is_not_advice(self):
        for message in ("기계학습이랑 인공지능 중에 뭘 먼저 듣는 게 보통이야?", "머신러닝 들으려면 선형대수 먼저 들어야 하나요?", "मुझे अगले सेमेस्टर में मशीन लर्निंग लेनी है, उससे पहले वाले कोर्स मैंने कर लिए हैं क्या?", "운영체제 선수과목 뭐야?"):
            with self.subTest(message=message):
                self.assertFalse(hints_advice(message))
        self.assertTrue(hints_advice("백엔드 하려면 뭐 먼저 들어야 해? 자료구조는 들었어"))

    def test_words_the_reviewers_caught(self):
        """분야나 본인의 일이 아닌 글을 과목 추천으로 읽던 잘못과, 못한다는 말을 잘한다는 말로 읽던 잘못."""
        for message in (
            "Should I take Algorithm I next semester?", "Which course did I do best in?", "What type of food is best in the cafeteria today?", "哪些课适合我的时间安排？", "우리 학교는 어떤 분야가 강해?",
            "나한테 맞는 학식 메뉴 추천해 줘", "수학 쪽이 약한데 튜터링은 어디서 신청해?", "我有个朋友想当前端工程师，应该修哪些课？", "My son wants to become a backend developer. What courses should he take?", "मेरे भाई को AI में जाना है, कौन से कोर्स ठीक रहेंगे?",
            "我有哪些课成绩比较低？",
        ):
            with self.subTest(message=message):
                self.assertIsNone(read_advice(message))
        for message in ("我不擅长哪方面？", "What am I not good at?", "मैं किस क्षेत्र में मजबूत नहीं हूँ?", "我数学和编程都比较差，应该选什么课？", "수학이랑 코딩 둘 다 약한데 뭐 들어야 해?"):
            with self.subTest(message=message):
                self.assertEqual(read_advice(message).kind, "weakness")
        for message, goal in (("I want to build robots, what should I take?", "embedded"), ("I want to build mobile apps, what should I study?", "app"), ("What courses should I take to get into cybersecurity?", "security"), ("我想做网站，应该选什么课？", "frontend")):
            with self.subTest(message=message):
                self.assertEqual(guess_advice(message, "goal").names, (goal,))
        self.assertEqual(guess_advice("I want to build chips, what should I take?", "goal").unnamed, "goal")

    def sort(self, message, *kinds, listed="", label="", previous=()):
        """가짜 AI가 이렇게 말했을 때 서버가 무엇을 물은 글로 보는지. kinds는 과목 추천의 갈래를 물을 때마다 차례대로 하는 말이다. {물은 말: 갈래}로 적으면 그 말이 들어 있을 때만 그렇게 말하고, 나머지에는 「아님」이라고 한다."""
        given, words = list(kinds), read_question(message, previous)

        def kind_of(asked):
            return next((kind for part, kind in kinds[0].items() if part in asked), "아님") if kinds and isinstance(kinds[0], dict) else given.pop(0) if len(given) > 1 else given[0]

        async def said_so(url, headers, body, connect_timeout):
            system, asked = (part["content"] for part in json.loads(body)["messages"])
            alone = next((line.partition(" |")[0] for line in listed.splitlines() if (words := line.partition("| ")[2]) and words in asked and message not in asked), "")   # 한 문장만 따로 물었을 때
            said = kind_of(asked) if system == KIND_PROMPT else listed if system == LIST_PROMPT else alone or label or listed.partition(" |")[0]
            return await CallsTransport(sse(delta(content=said or "모르겠습니다")))(url, headers, body, connect_timeout)

        said = asyncio.run(AiChat(SETTINGS, transport=said_so).sort_record(message, previous, own=words is not None and not is_long(message)))
        sorting = decide(words, said, message) if said is not None else None
        question = words if said is None else sorting.asked[0].question if sorting else None
        return follow_up(question, sorting, message, previous)

    def test_the_ai_is_followed_when_it_says_no(self):
        """AI가 과목 추천이 아니라고 하면, 낱말표가 과목 추천으로 읽었어도 AI가 부른 기록으로 답한다."""
        for label, question in (("졸업", RecordQuestion("graduation")), ("필수과목", RecordQuestion("required_courses")), ("다음학기", RecordQuestion("required_courses", "next_term")), ("재수강", RecordQuestion("required_courses", "retake"))):
            with self.subTest(label=label):
                message = "약한 과목 보완 좀"
                self.assertEqual(read_question(message), ADVICE)
                self.assertEqual([item.question for item in self.sort(message, "아님", label=label).asked], [question])

    def test_words_about_what_is_still_missing_are_not_advice(self):
        for message in (
            "나 졸업하려면 부족한 과목이 뭐야", "교양 부족한 과목 알려줘", "내 기록 보고 남은 필수과목 알려줘", "Based on my record, which required courses are left?", "根据我的记录，我还要修什么课才能毕业？", "ग्रेजुएशन के लिए कौन से कोर्स की कमी है?",
            "내가 들은 과목 뭐 있는지 요약해줘", "오늘 휴강한 수업 있어?", "등록금 안 내면 수강신청 못해?", "휴학의 단점이 뭐야", "컴퓨터공학과 강점이 뭐야", "너 뭐 잘해?", "내 성적 보고 어학연수 프로그램 추천해줘", "나한테 맞는 봉사활동 추천해줘",
            "I'm not good at Korean, which courses are offered in English?", "계절학기 들으면 성적에 반영돼?", "이론 과목이랑 실습 과목 성적 평가 방법 달라?", "내 친구 게임 개발자 되고 싶다는데 뭐 들어야 해?", "수강신청 하려는데 서버 터졌어 어떻게 해",
        ):
            with self.subTest(message=message):
                self.assertIsNone(read_advice(message))

    def test_ordinary_words_for_what_i_am_good_at(self):
        for message, kind in (
            ("내가 잘하는 게 뭐야?", "strength"), ("내 강점은?", "strength"), ("내 성적표 보고 과목 추천해줘", "strength"), ("나한테 어울리는 과목 추천해줘", "strength"), ("What career suits me?", "strength"),
            ("내가 못하는 게 뭐야?", "weakness"), ("What are my weak points?", "weakness"), ("我的弱点是什么？", "weakness"),
        ):
            with self.subTest(message=message):
                self.assertEqual(read_advice(message).kind, kind)

    def test_the_named_field_is_answered(self):
        """「수학이 약한데 뭐 들어야 해?」에는 가장 낮은 분야가 아니라 수학으로 답한다."""
        for message, name in (
            ("수학이 약한데 무슨 과목 들어야 해?", "math"), ("코딩은 잘하는데 수학이 약해. 수학 과목 뭐 들어야 해?", "math"), ("프로그래밍 잘하는데 뭐 들으면 좋아?", "programming"),
            ("I'm weak in math, which courses should I take?", "math"), ("我数学很差，应该选什么课？", "math"), ("मैं गणित में कमज़ोर हूँ, कौन से कोर्स लूँ?", "math"),
        ):
            with self.subTest(message=message):
                self.assertEqual(read_advice(message), Advice("field", (name,), True))
                self.assertEqual(guess_advice(message, "strength" if name == "programming" else "weakness").names, (name,))

    def test_a_job_the_student_does_not_want_is_left_out(self):
        for message, goal in (
            ("프론트 말고 백엔드 하고 싶은데 뭐 들어야 해?", "server"), ("게임 말고 보안 쪽으로 가려면 뭐 들어야 해?", "security"), ("I want to do AI, not web development. What should I take?", "ai"),
            ("我不想做前端，想做后端，该选什么课？", "server"), ("मुझे गेम नहीं, AI में जाना है, कौन से कोर्स लूँ?", "ai"),
        ):
            with self.subTest(message=message):
                self.assertEqual((read_advice(message).names, guess_advice(message, "goal").names), ((goal,), (goal,)))

    def test_advice_takes_only_its_own_place(self):
        """과목 추천과 함께 물은 학점이나 평점을 지우지 않는다."""
        credits, grades, mileage = RecordQuestion("credits"), RecordQuestion("grades"), RecordQuestion("extracurricular")
        for message, replies, expected in (
            ("졸업까지 몇 학점 남았어? 백엔드 할 건데 뭐 들어야 해?", ("학점 | 졸업까지 몇 학점 남았어\n다음학기 | 뭐 들어야 해", "진로과목"), [credits, ADVICE]),
            ("내 평점이랑 비교과 점수 알려줘. 백엔드 할 건데 뭐 들어야 해?", ("성적 | 내 평점\n비교과 | 비교과 점수\n다음학기 | 뭐 들어야 해", "진로과목"), [grades, mileage, ADVICE]),
            ("I'm bad at math. What's my GPA, and what should I take next semester?", ("성적 | What's my GPA\n다음학기 | what should I take next semester", "약한분야"), [grades, ADVICE]),
        ):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in self.sort(message, *replies[1:], listed=replies[0]).asked], expected)
        # AI가 과목 추천이 아니라고 했으면 나눈 대로 답한다.
        message = "수학이 약한데, 졸업까지 몇 학점 남았어? 그리고 다음 학기에 뭐 들어야 해?"
        given = ("학점 | 졸업까지 몇 학점 남았어\n다음학기 | 다음 학기에 뭐 들어야 해", "아님")
        self.assertEqual([item.question for item in self.sort(message, *given[1:], listed=given[0]).asked], [credits, RecordQuestion("required_courses", "next_term")])

    def test_rules_asked_beside_advice_are_mentioned(self):
        note = "함께 물으신 다른 것은 이 답에 넣지 못했습니다"
        for rule, advice, kind in (
            ("휴학은 몇 학기까지 돼?", "그리고 나 뭐 잘해?", "잘하는분야"), ("재수강은 몇 번까지 돼?", "그리고 내가 약한 분야 보완할 과목 추천해 줘", "약한분야"), ("백엔드 하려면 뭐 들어야 해?", "그리고 학사경고 받으면 어떻게 돼?", "진로과목"),
            ("How long can I take a leave of absence?", "And what am I good at?", "잘하는분야"), ("毕业要求是什么？", "还有，想做后端应该选什么课？", "진로과목"),
        ):
            message = f"{rule} {advice}"
            with self.subTest(message=message):
                if kind == "진로과목" and "백엔드" in rule:
                    rule, advice = advice, rule
                said = self.sort(message, {advice.removeprefix("그리고 "): kind}, listed=f"규정 | {rule}\n다음학기 | {advice}")
                self.assertEqual(([item.question for item in said.asked], said.rules), ([ADVICE], True))
                self.assertIn(note, build_record_answer(ADVICE, message, "demo-d05", None, sorting=said)["answer"]) if said.asked and message[0] >= "가" else None
        said = self.sort("설계 들어간 수업만 들으면 성적이 떨어지는 느낌인데 기분탓인가? 확인해봐줘", "수업방식", label="규정")
        self.assertEqual(([item.question for item in said.asked], said.rules), ([ADVICE], False))
        for message in ("나 뭐 잘해?", "졸업하면 백엔드 하고 싶어. 뭐 들어야 해?", "I want to be a backend developer when I graduate. What should I take?", "이번에 복학하는데 뭐 들어야 할지 모르겠어. 백엔드 개발자 되고 싶어."):
            with self.subTest(message=message):
                self.assertFalse(advice_asked(message, "goal").rules)
        message = "컴퓨터네트워크 들었어. 그다음엔 뭐 들어? 그리고 수강신청은 언제부터야?"
        said = Sorting((Asked(RecordQuestion("grades", "course"), "컴퓨터네트워크 들었어"), Asked(RecordQuestion("required_courses", "next_term"), "그다음엔 뭐 들어")), rules=True, rule_words=("수강신청은 언제부터야",))
        self.assertEqual(with_advice(said, {message: "after"}, message), Sorting((Asked(ADVICE, message, "after"),), rules=True))

    def test_other_records_in_the_message_are_still_answered(self):
        """「백엔드 할 건데 뭐 들어야 해? 평점도 알려줘」의 평점이 말없이 사라지면 안 된다."""
        for message, listed, others in (
            ("백엔드 할 건데 뭐 들어야 해? 평점도 알려줘", "다음학기 | 뭐 들어야 해\n성적 | 평점도 알려줘", {RecordQuestion("grades")}),
            ("백엔드 할 건데 뭐 들어야 해? 전공 평점도 알려줘", "다음학기 | 뭐 들어야 해\n전공평점 | 전공 평점도 알려줘", {RecordQuestion("grades", "major")}),
            ("백엔드 개발자가 되고 싶어. 제일 못 본 과목이 뭐야? 그리고 뭐 들어야 해?", "성적 | 제일 못 본 과목이 뭐야\n다음학기 | 뭐 들어야 해", {RecordQuestion("grades")}),
            ("백엔드 개발자가 되고 싶어. 뭐 들어야 해? 그리고 들은 과목도 보여줘", "다음학기 | 뭐 들어야 해\n들은과목 | 들은 과목도 보여줘", {RecordQuestion("grades", "taken")}),
        ):
            with self.subTest(message=message):
                self.assertEqual({item.question for item in self.sort(message, {"뭐 들어야 해": "진로과목"}, listed=listed).asked}, {ADVICE, *others})

    def test_a_rule_question_shown_to_the_ai_only_for_advice_stays_a_rule_question(self):
        """기록표에 없는 것을 물은 글은 과목 추천인지 보려고 AI에게 보였어도, 추천이 아니면 규정에서 찾는다."""
        self.assertFalse(hints_advice("저는 진로상담을 온라인으로 받았습니다. 온라인 상담도 대면 상담이랑 똑같이 횟수로 쳐주는 게 맞나요?"))
        message = "내 강점에 맞는 진로를 찾고 싶어요. 상담은 어디서 받아요?"
        said = Sorting((Asked(RecordQuestion("extracurricular", "counseling"), "상담은 어디서 받아요"),))
        self.assertIsNone(decide(None, said, message))

    def test_two_questions_written_down_as_one(self):
        """AI가 둘을 물은 글을 한 줄로 적어도 둘 다 답한다."""
        for message in ("whats my gpa rn and which area is dragging it down", "제 평점 좀 보여주시고, 어느 쪽 과목들에서 까먹었는지도 설명 부탁드립니다"):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in self.sort(message, "약한분야", listed=f"성적 | {message}").asked], [RecordQuestion("grades"), ADVICE])
        message = "앱개발자 될건데 들을 과목 골라주고 마일리지 몇점인지도 ㄱㄱ"
        self.assertEqual([item.question for item in self.sort(message, "진로과목", listed="다음학기 | 앱개발자 될건데 들을 과목 골라주고\n비교과 | 마일리지 몇점인지도").asked], [ADVICE, RecordQuestion("extracurricular")])

    def test_courses_named_only_by_what_they_are_like(self):
        """AI가 「과목」이라고 적었지만 과목 이름이 없는 말도 과목 추천인지 물어본다."""
        for message, kind in (("나랑 궁합 좋은 과목 추천좀ㅋㅋ 이미 들은거 빼고", "잘하는분야"), ("프로그래밍 과목들하고 네트워크/운영체제 쪽 과목들 성적 비교해주실래요? 둘 중에 하나로 방향 잡으려구요", "분야비교")):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in self.sort(message, kind, listed=f"과목 | {message}").asked], [ADVICE])

    def test_the_label_is_asked_when_the_message_cannot_be_split(self):
        """물은 것을 나누지 못했다고 「내 평점 몇이야?」까지 규정 검색으로 보내면 안 된다."""
        message = "AI 대학원 가고 싶은데 내 평점이랑 전공평점 알려줘"
        said = self.sort(message, "아님", label="성적")
        self.assertIn(RecordQuestion("grades"), [item.question for item in said.asked])

    def test_two_kinds_of_advice_in_two_sentences_are_both_answered(self):
        for message, listed, kinds in (
            ("나 뭐 잘해? 그리고 백엔드 하려면 뭐 들어야 해?", "성적 | 나 뭐 잘해\n다음학기 | 백엔드 하려면 뭐 들어야 해", ("잘하는분야", "진로과목")),
            ("What am I good at? And what should I take to become a backend developer?", "성적 | What am I good at\n다음학기 | what should I take to become a backend developer", ("잘하는분야", "진로과목")),
            ("我擅长哪方面？还有，想做后端应该选什么课？", "성적 | 我擅长哪方面\n다음학기 | 想做后端应该选什么课", ("잘하는분야", "진로과목")),
        ):
            with self.subTest(message=message):
                self.assertEqual([(item.question, item.kind) for item in self.sort(message, *kinds, listed=listed).asked], [(ADVICE, "strength"), (ADVICE, "goal")])

    def test_without_the_ai_each_sentence_is_read(self):
        warning, grades = RecordQuestion("warning"), RecordQuestion("grades")
        for message, expected in (
            ("나 학사경고야? 그리고 약한 분야 보완할 과목 추천해줘", [warning, ADVICE]), ("내 평점 몇이야? 그리고 내가 잘하는 분야는 뭐야?", [grades, ADVICE]), ("비교과 몇 점 남았어? 그리고 나 뭐 잘해?", [RecordQuestion("extracurricular"), ADVICE]),
            ("백엔드 개발자가 되고 싶어. 뭐 들어야 해? 그리고 졸업까지 몇 학점 남았어?", [ADVICE, RecordQuestion("credits")]), ("I want to be a backend developer. What should I take? And what is my GPA?", [ADVICE, grades]),
        ):
            with self.subTest(message=message):
                self.assertEqual([item.question for item in follow_up(read_question(message), None, message, ()).asked], expected)
        self.assertIsNone(follow_up(grades, None, "내 평점 몇이야?", ()))
        # 갈래는 들었는데 나누지 못했을 때도 그렇다.
        self.assertEqual([item.question for item in self.sort("나 학사경고야? 그리고 약한 분야 보완할 과목 추천해줘", label="학사경고").asked], [warning, ADVICE])

    def test_a_question_carried_on_from_advice(self):
        """「백엔드 하려면 뭐 들어야 해?」 다음의 「프론트엔드는?」과, 「나 뭐 잘해?」 다음의 「그쪽으로 뭐 들으면 좋아?」."""
        goal, strong = "백엔드 하려면 뭐 들어야 해?", "나 뭐 잘해?"
        for message, name in (("프론트엔드는?", "frontend"), ("그럼 게임 개발은?", "game"), ("보안은?", "security"), ("AI는?", "ai"), ("What about frontend?", "frontend"), ("那前端呢？", "frontend")):
            with self.subTest(message=message):
                (item,) = carry_on(message, (goal,)).asked
                self.assertEqual((item.question, guess_advice(item.words, item.kind).names), (ADVICE, (name,)))
        for message in ("그럼 그쪽으로 뭐 들으면 좋아?", "그 분야에서 뭐 들어야 해?", "그럼 과목 추천해줘"):
            with self.subTest(message=message):
                (item,) = carry_on(message, (strong,)).asked
                self.assertEqual((item.question, guess_advice(item.words, item.kind).kind), (ADVICE, "strength"))
        (item,) = carry_on("그럼 데이터베이스는?", ("자료구조 들었는데 다음에 뭐 들어?",)).asked
        self.assertEqual((guess_advice(item.words, item.kind).kind, guess_advice(item.words, item.kind).names), ("after", ("GA3007",)))
        left = "얼마나 남았어?"
        self.assertEqual(follow_up(read_question(left, [strong]), None, left, [strong]).asked[0].question, RecordQuestion("credits"))
        for message, previous in (("데이터베이스는?", (goal,)), ("프론트엔드는?", ()), ("프론트엔드는?", ("휴학은 몇 학기까지 돼?",)), ("휴학은?", (goal,)), ("내 평점은?", (goal,)), ("그쪽은 졸업까지 몇 학점 들어야 해?", (strong,)), ("고마워", (strong,))):
            with self.subTest(message=message, previous=previous):
                self.assertIsNone(carry_on(message, previous))

    def test_more_ways_to_ask_reach_the_ai(self):
        """낱말표가 혼자 정하지 못해도 AI에게는 보여야 하는 말."""
        for message in (
            "내 성적 제일 좋은 분야 알려줘", "나 어떤 직무가 어울려?", "내 평점이 제일 높은 분야는?", "Which area are my grades highest in?", "哪个方向我成绩最高？", "내가 제일 못한 분야가 어디야?", "나는 어떤 진로가 맞아?", "나한테 어떤 진로가 맞을까?", "我适合当什么工程师？",
            "내 성적으로 과목 추천해줘", "내 학점 보고 과목 추천해줘", "내 이수 과목 보고 추천해줘", "웹 관련 과목 추천해줘", "수학 과목 추천해줘", "Recommend a math course for me", "推荐一些数学课", "전공필수는 다 들었는데 내가 잘하는 분야 과목 추천해 줘",
        ):
            with self.subTest(message=message):
                self.assertTrue(read_advice(message) or hints_advice(message))

    def test_the_weak_field_is_not_mixed_up_with_the_fine_one(self):
        for message, kind, name in (
            ("수학 점수가 낮은데 뭐 들으면 돼?", "weakness", "math"), ("코딩을 잘 못하는데 뭐부터 들어야 해?", "weakness", "programming"), ("코딩 실력이 부족한데 어떤 과목 들으면 좋아?", "weakness", "programming"),
            ("수학은 잘하는데 프로그래밍이 부족해. 뭐 들어야 해?", "weakness", "programming"), ("수학은 자신 있는데 프로그래밍이 부족해. 과목 추천해줘", "field", "programming"), ("수학은 잘하는데 프로그래밍이 어려워. 뭐 들어야 해?", "weakness", "programming"),
        ):
            with self.subTest(message=message):
                self.assertEqual(guess_advice(message, kind).names, (name,))
                self.assertIn(read_advice(message), (None, Advice("field", (name,), True)))

    def test_other_records_and_rules_are_not_read_as_a_goal(self):
        for message in (
            "백엔드 쪽 취업 준비하는데 전공 몇 학점 더 들어야 해?", "마지막 학기엔 수업 하나만 듣고 싶은데 그래도 내 학점으로 버틸 만해?", "AI 쪽 관심 있는데 내가 지금까지 들은 과목 몇 개야?", "데이터 분석 쪽으로 가고 싶은데 내가 들은 과목 뭐 있지?", "게임 개발자가 꿈인데 교양 몇 학점 더 들어야 해?", "I want to be a backend developer. How many credits should I take to graduate?", "想做后端，我还要修多少学分才能毕业？",
            "인공지능 융합전공 이수하려면 뭐 들어야 해?", "게임 회사 현장실습 가려면 뭐 해야 해?", "AI 관련 졸업논문 쓰려면 뭐 해야 해?", "AI 면접 준비하려면 뭐 해야 해?", "자료구조 다음 수업 준비 뭐 해야 해?",
        ):
            with self.subTest(message=message):
                self.assertIsNone(read_advice(message))

    def test_a_combined_answer_keeps_the_warnings(self):
        """F를 받은 학생이 학점과 함께 물었다고, 재수강이 먼저라는 말이 빠지면 안 된다."""
        first = Asked(RecordQuestion("credits"), "졸업까지 몇 학점 남았어")
        for later, kind in (("백엔드 하려면 뭐 들어야 해", "goal"), ("내 성적에 맞는 과목 추천해 줘", "strength"), ("이론이랑 실습 중에 잘하는 쪽으로 과목 추천해 줘", "practice"), ("시스템 쪽은 어떤 과목이 남았어", "field")):
            with self.subTest(later=later):
                both = build_record_answer(ADVICE, f"{first.words}? 그리고 {later}?", "demo-d08", None, sorting=Sorting((first, Asked(ADVICE, later, kind))))["answer"]
                for needed in ("새 과목보다 재수강을 먼저 생각해 보세요", "자료구조", "다음 학기(2027학년도 1학기)에 들을 수 있는 과목"):
                    self.assertIn(needed, both)

    def test_required_courses_are_never_left_out(self):
        """졸업에 꼭 필요한 과목을 「권하지 않은 것」에 적지 않는다."""
        for message in ("대학수학1 들었는데 다음에 뭐 들어?", "이론이랑 실습 중에 잘하는 쪽으로 과목 추천해 줘", "내 성적에 맞는 과목 추천해 줘"):
            with self.subTest(message=message):
                told = build_record_answer(ADVICE, message, "demo-d07", None)["answer"]
                left_out = next((line for line in told.splitlines() if line.startswith("1학년 과목이라 권하지 않은 것")), "")
                self.assertNotIn("선형대수학", left_out)
                self.assertNotIn("컴퓨터공학입문", left_out)
                self.assertIn("아직 이수하지 않은 필수 교양: 디지털문해력", told)

    def test_an_f_is_called_an_f(self):
        told = build_record_answer(ADVICE, "인공지능 들었는데 다음에 뭐 들어?", "demo-d08", None)["answer"]
        self.assertTrue(told.startswith("인공지능 성적은 F라서 이수한 것으로 세지 않습니다."), told)
        self.assertNotIn("기록에는 아직 인공지능", told)

    def test_a_follow_up_keeps_what_was_asked_before(self):
        before = "백엔드 하려면 뭐 들어야 해?"
        for message in ("얼마나 남았어?", "더 자세히 알려줘"):
            with self.subTest(message=message):
                question = read_question(message, [before])
                self.assertEqual(question, ADVICE)
                sorting = follow_up(question, None, message, [before])
                self.assertIn("백엔드·서버 개발에 도움이 되는", build_record_answer(question, message, "demo-d05", None, sorting=sorting)["answer"])
        self.assertIsNone(follow_up(RecordQuestion("credits"), None, "학점은 얼마나 남았어?", [before]))
        # 이 글에서 물은 것을 이미 알면 앞 질문으로 덮지 않는다.
        message, said = "내가 잘하는 분야는 뭐야? 그리고 비교과 몇 점 남았어?", "성적 | 내가 잘하는 분야는 뭐야\n비교과 | 비교과 몇 점 남았어"
        self.assertEqual([item.question for item in self.sort(message, "모르겠습니다", listed=said, previous=[before]).asked], [ADVICE, RecordQuestion("extracurricular")])


class TableTest(unittest.TestCase):
    def test_fields_hold_every_major_course_once(self):
        listed = [code for field in FIELDS.values() for code in field.codes]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual({code for code in listed if code.startswith("GA")} | {"GA3044"}, {course.code for course in curriculum.MAJOR_COURSES})
        self.assertEqual({code for code in listed if code.startswith("LA")}, {course.code for course in curriculum.GENERAL_FOUNDATION})
        self.assertEqual(set(FIELD_OF), set(listed))

    def test_goals_point_at_real_courses_and_tracks(self):
        for name, goal in GOALS.items():
            with self.subTest(goal=name):
                self.assertTrue(set(goal.codes) <= set(curriculum.COURSES))
                self.assertEqual(goal.career is None, goal.track is None)
                if goal.track:
                    track = curriculum.TRACKS[goal.track]
                    self.assertGreaterEqual(len({*track.choice, *track.elective} & set(goal.codes)), 2)


class NumberTest(unittest.TestCase):
    def test_averages_are_counted_again_by_hand(self):
        for student in STUDENT_IDS:
            progress = read_progress(student)
            for item in field_grades(progress):
                with self.subTest(student=student, field=item.field):
                    taken = [a for a in progress.attempts if not a.replaced and same_course(a.code) in FIELDS[item.field].codes]
                    self.assertEqual(set(taken), set(item.attempts))
                    points = sum(GRADE_POINTS[a.grade] * a.credits for a in taken) / sum(a.credits for a in taken)
                    self.assertLess(abs(Decimal(points) - item.average), Decimal("0.01"))

    def test_suggested_courses_are_open_and_not_yet_passed(self):
        for student in STUDENT_IDS:
            progress = read_progress(student)
            passed = {same_course(a.code) for a in progress.passed}
            for item in courses_to_follow(progress, curriculum.COURSES):
                with self.subTest(student=student, course=item.course.name):
                    self.assertNotIn(item.course.code, passed)
                    before = curriculum.PREREQUISITES.get(item.course.code)
                    self.assertEqual(item.waits_for, before if before and before not in passed else None)
                    if item.next_term:
                        self.assertIsNone(item.waits_for)
                        self.assertEqual(item.course.semester, progress.next_term[1])

    def test_lecture_and_practice_split_the_major_courses(self):
        lecture, practice = practice_grades(read_progress("demo-d07"))
        self.assertIn("GA3002", {same_course(a.code) for a in practice.attempts})
        self.assertIn("GA3006", {same_course(a.code) for a in lecture.attempts})
        self.assertFalse(set(lecture.attempts) & set(practice.attempts))


class AnswerTest(unittest.TestCase):
    def test_every_kind_answers_every_student_in_every_language(self):
        for student in STUDENT_IDS:
            for message, _, _ in ASKED:
                for lang in get_args(Lang):
                    with self.subTest(student=student, message=message, lang=lang):
                        said = answer(student, message, lang)
                        self.assertTrue(said)
                        self.assertNotRegex(said, r"[{}]|None")
                        if lang != "ko":
                            self.assertIsNone(HANGUL.search(said), said)

    def test_strongest_field_comes_first(self):
        said = answer("demo-d05", "나 뭐 잘해?")
        self.assertTrue(said.startswith("성적이 가장 좋은 분야는 프로그래밍·알고리즘(3.88, 4과목)입니다. 가장 낮은 분야는 수학(3.63, 4과목)입니다."))
        self.assertIn("분야는 학교가 정한 것이 아니라", said)
        # 3학년이 될 학생에게 1학년 과목을 권하지 않고, 뺀 것은 뺐다고 적는다.
        self.assertIn("· 그 뒤에 들을 과목(괄호는 편성표의 학년과 학기): 알고리즘2(4학년 2학기)\n\n1학년 과목이라 권하지 않은 것: 오픈소스SW기초(1학년 2학기), 고급파이썬프로그래밍(1학년 2학기).", said)

    def test_what_a_student_must_not_miss(self):
        """코드를 보지 않은 검사자가 손으로 다시 세어 찾은 잘못들."""
        def asked(student: str, message: str, kind: str) -> str:
            return build_record_answer(ADVICE, message, student, None, sorting=advice_asked(message, kind))["answer"]
        # F로 남은 과목의 다음을 물으면 그 과목부터 다시 듣는다.
        self.assertIn("들을 수 있는 과목: 자료구조(GA3006)", asked("demo-d08", "자료구조 잘했는데 다음에 뭐 들으면 돼?", "after"))
        # 그 분야의 과목을 모두 들었으면 빈 목록을 가리키지 않는다.
        self.assertIn("프로그래밍·알고리즘 분야에서 더 들을 과목은 없습니다.", asked("demo-d04", "자료구조 잘했는데 다음에 뭐 들으면 돼?", "after"))
        # 밀린 전공필수는 다음 학기에 열리지 않아도 이름을 적는다.
        self.assertIn("아직 이수하지 않은 전공필수: 컴퓨터공학입문(GA3044, 1학년 2학기), 인공지능(GA3012, 2학년 2학기), 컴퓨터구조(GA3015, 2학년 2학기).", asked("demo-d07", "나 뭐 잘해?", "strength"))
        # 전공필수 목록을 확인하지 못한 입학연도에는 먼저 확인할 과목과 학과에 물어보라는 말을 적는다.
        self.assertIn("창의설계프로젝트1(종합설계)(GA3033)입니다. 2023학년도 입학생에게도 모두 필수인지는 학과에 확인하세요.", asked("demo-d03", "나 뭐 잘해?", "strength"))
        # 먼저 할 일을 한 차례로 적는다. 같은 과목을 두 번 적지 않는다.
        self.assertIn("가장 먼저 다시 들을 과목은 F를 받은 전공필수 자료구조(GA3006)입니다. 그다음은 다음 학기에 열리는 전공필수 운영체제(GA3020)입니다. 편성 학기가 지났는데 아직 이수하지 않은 전공필수: 인공지능(GA3012, 2학년 2학기).",
                      asked("demo-d08", "나 뭐 잘해?", "strength"))
        # 한 과목만 들은 분야는 견주지 않는다고 먼저 말한다.
        self.assertTrue(asked("demo-d05", "프로젝트랑 시스템 중에 내가 뭘 더 잘했어?", "compare").startswith("아직 견주기 어렵습니다."))
        # 재수강할 과목은 어느 분야의 것인지 적는다.
        self.assertIn("프로그래밍·알고리즘 분야에서 재수강할 수 있는 과목(C+ 이하):", asked("demo-d08", "내 점수 깎아먹는 데가 어디야", "weakness"))
        # 평점이 졸업 기준보다 낮으면 하고 싶은 일을 물어도 재수강을 먼저 말한다.
        self.assertIn("새 과목보다 재수강을 먼저 생각해 보세요.", asked("demo-d08", "백엔드 개발자 하고 싶은데 뭐 들어야 해?", "goal"))
        # 총학점을 채웠다는 말이 졸업할 수 있다는 말로 읽히지 않게 한다.
        self.assertIn("이 기록에서 확인된 남은 요건: 비교과 마일리지 120점. 이 기록만으로 판정하지 않은 요건: 전공필수 과목, 사회봉사1. 학과에 확인하세요.", asked("demo-d04", "나 뭐 잘해?", "strength"))
        self.assertTrue(asked("demo-d05", "백엔드 하려면 지금까지 들은 걸로 충분해?", "goal").startswith("아직 더 들을 과목이 있습니다."))
        self.assertIn("평점평균은 2.75입니다. 전체 평점평균 3.06보다 낮습니다.", asked("demo-d02", "인공지능 쪽은 나 어느 정도야?", "field"))

    def test_goal_counts_what_is_done_and_what_is_open(self):
        said = answer("demo-d05", "백엔드 개발자 하고 싶은데 뭐 들어야 해?")
        self.assertTrue(said.startswith("백엔드·서버 개발에 도움이 되는 7과목 가운데 4과목을 이수했습니다."))
        self.assertIn("들을 수 있는 과목: 운영체제(GA3020), 컴퓨터네트워크(GA3021)", said)
        self.assertIn("서버개발자 진로를 시스템소프트웨어 심화전공에", said)
        self.assertNotIn("심화전공에 적어", answer("demo-d03", "백엔드 개발자 하고 싶은데 뭐 들어야 해?"))  # 심화전공을 나누어 보지 않는 입학연도

    def test_required_courses_and_credit_limit_come_along(self):
        said = answer("demo-d08", "내 성적 보고 다음에 들을 과목 추천해줘")
        self.assertIn("자료구조(GA3006)", said)
        self.assertIn("먼저 신청해야 합니다", said)
        self.assertIn("최대 15학점으로 제한될 수 있습니다", said)

    def test_next_course_after_a_named_one(self):
        said = answer("demo-d05", "자료구조 잘했는데 다음에 뭐 들으면 돼?")
        self.assertTrue(said.startswith("자료구조 성적은 B+입니다. 알고리즘1(GA3019) 과목은 자료구조 과목을 먼저 이수해야 하는데, 그 조건은 이미 채웠습니다."))

    def test_any_course_on_a_transcript_can_be_named(self):
        """교양 과목의 이름을 대면 서버가 멈추거나 다른 과목의 성적을 말하던 잘못."""
        for student in STUDENT_IDS:
            for name in sorted({attempt.name("ko") for attempt in read_progress(student).attempts}):
                with self.subTest(student=student, course=name):
                    said = build_record_answer(ADVICE, f"{name} 들었는데 다음에 뭐 들어야 해?", student, None, sorting=advice_asked(f"{name} 들었는데 다음에 뭐 들어야 해?", "after"))["answer"]
                    self.assertNotRegex(said, r"^\s|  |None")
        self.assertTrue(answer("demo-d02", "데이터마이닝 들었는데 다음에 뭐 들으면 좋아?").startswith("말씀하신 과목은 컴퓨터공학전공 과목 목록에서 찾지 못했습니다."))
        self.assertTrue(answer("demo-d03", "어드벤처디자인 다음에 뭐 들어?").startswith("어드벤처디자인 성적은 C0입니다."))   # 성적표에 적힌 이름으로 부른다.

    def test_every_named_course_is_answered(self):
        said = answer("demo-d05", "자료구조랑 데이터베이스 들었는데 다음에 뭐 들으면 좋아?")
        self.assertIn("자료구조 성적은 B+입니다.", said)
        self.assertIn("데이터베이스 성적은 B+입니다.", said)
        self.assertIn("프로그래밍·알고리즘, 웹·앱 분야에서 이어서 들을 과목입니다.", said)

    def test_a_course_waiting_for_another_names_that_one_first(self):
        said = answer("demo-d05", "커널및시스템프로그래밍 다음에 뭐 들어?")
        self.assertIn("운영체제 과목부터 들으세요", said)
        self.assertNotIn("그 과목부터 들으세요", said)
        self.assertIn("다음 학기(2027학년도 1학기)에 열리지 않습니다", answer("demo-d07", "인공지능 과목 다음에 뭐 들어?"))

    def test_courses_come_from_the_better_side(self):
        """「실습을 더 잘한다」면서 이론 과목을 권하던 잘못. 먼저 할 일도 빠짐없이 적는다."""
        said = answer("demo-d08", "이론이랑 실습 중에 잘하는 쪽으로 과목 추천해 줘")
        offered = said.partition("설계·실습이 든 과목 가운데 이어서 들을 것입니다.")[2].partition("평점평균 1.87점은")[0]
        codes = re.findall(r"GA\d{4}", offered)
        self.assertTrue(codes)
        self.assertTrue(all(any(curriculum.hours(code)[1:]) for code in codes))
        for said in (said, answer("demo-d08", "수학이랑 프로그래밍 중에 잘하는 쪽으로 과목 추천해 줘")):
            for must in ("졸업 기준 2.00점보다 낮습니다", "F를 받은 전공필수 자료구조(GA3006)", "최대 15학점으로 제한될 수 있습니다"):
                self.assertIn(must, said)

    def test_asking_for_courses_always_gets_courses_or_a_reason(self):
        names = {"programming": "프로그래밍", "web_app": "웹", "math": "수학", "system": "시스템", "ai_media": "인공지능", "project": "프로젝트"}
        for student in STUDENT_IDS:
            for one, other in combinations(names.values(), 2):
                with self.subTest(student=student, fields=(one, other)):
                    message = f"{one}이랑 {other} 중에 잘하는 쪽으로 과목 추천해 줘"
                    self.assertRegex(build_record_answer(ADVICE, message, student, None, sorting=advice_asked(message, "compare"))["answer"], "이어서 들을 과목입니다|더 들을 과목은 없습니다")
        self.assertIn("프로그래밍·알고리즘 분야에서 더 들을 과목은 없습니다. 수학 분야에서 이어서 들을 과목입니다.", answer("demo-d04", "수학이랑 프로그래밍 중에 잘하는 쪽으로 과목 추천해 줘"))

    def test_a_career_question_starts_with_the_career(self):
        said = answer("demo-d03", "내 적성에 맞는 진로가 뭐야?")
        self.assertTrue(said.startswith("책자(408쪽)의 진로와 이어지는 분야 가운데"))
        self.assertIn("시스템·네트워크 분야에서 이어서 들을 과목입니다.", said)

    def test_full_stack_holds_both_halves(self):
        self.assertTrue({*GOALS["server"].codes, *GOALS["frontend"].codes} <= set(GOALS["fullstack"].codes))
        self.assertTrue({"LA0513", "LA0515"} <= set(GOALS["ai"].codes) & set(GOALS["data"].codes))

    def test_a_field_with_one_course_is_named_not_hidden(self):
        said = answer("demo-d08", "나 뭐 잘해?")   # 인공지능 F 하나뿐인 분야가 말없이 빠지면 「가장 낮은 분야」가 사실과 달라 보인다.
        self.assertIn("한 과목만 들은 분야는 견주지 않았습니다: 프로젝트(소프트웨어프로젝트 C0), 인공지능·그래픽(인공지능 F).", said)

    def test_a_low_average_puts_retakes_first(self):
        said = answer("demo-d08", "약한 과목 보완하려면 뭐부터 들어야 해?")
        self.assertIn("졸업 기준 2.00점보다 낮습니다. 새 과목보다 재수강을 먼저", said)
        self.assertIn("열리는 것: 자바프로그래밍, 자료구조, C++프로그래밍.", said)   # C프로그래밍은 2학기 과목이라 빠진다.
        self.assertNotIn("이어서 들을 과목입니다", said)
        self.assertNotIn("재수강을 먼저", answer("demo-d05", "약한 과목 보완하려면 뭐부터 들어야 해?"))

    def test_a_student_with_enough_credits_is_told_so(self):
        self.assertIn("총학점 130학점은 이미 채웠습니다", answer("demo-d02", "내 성적 보고 다음에 들을 과목 추천해줘"))
        self.assertNotIn("이미 채웠습니다", answer("demo-d05", "내 성적 보고 다음에 들을 과목 추천해줘"))

    def test_a_tiny_difference_is_called_tiny(self):
        self.assertIn("차이(0.03)는 아주 작습니다.", answer("demo-d07", "이론 과목이랑 실습 과목 중에 나는 뭐가 더 강해?"))

    def test_a_part_of_several_questions(self):
        message = "비교과 몇 점 남았고 백엔드 하려면 뭐 들어야 해?"
        said = build_record_answer(
            ADVICE, message, "demo-d05", None,
            sorting=Sorting((Asked(RecordQuestion("extracurricular"), "비교과 몇 점 남았고"), Asked(ADVICE, "백엔드 하려면 뭐 들어야 해?"))),
        )["answer"]
        self.assertIn("비교과", said)
        self.assertIn("백엔드·서버 개발에 도움이 되는", said)
        self.assertIn("컴퓨터네트워크(GA3021)", said)


if __name__ == "__main__":
    unittest.main()

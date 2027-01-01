"""대학원에 들어가려는 사람의 질문과 이미 다니는 학생의 질문을 가리는 일(`app/services/graduate_entry.py`)을 네트워크 없이 확인한다. 규정은 지어낸 글이다."""

import unittest
from time import perf_counter
from types import SimpleNamespace
from unicodedata import normalize

from app.services.chat_relevance import is_ai_candidate, search_query
from app.services.graduate_entry import (
    asks_in_college, asks_in_graduate_school, asks_to_change, entering_words, enters_another_field, has_entered, may_be_enrolled, mentions_graduate_school,
    names_graduate_school,
)


def chunk(text: str, path: str) -> SimpleNamespace:
    return SimpleNamespace(text=text, article_path=path, student_words=())


class NamesGraduateSchoolTests(unittest.TestCase):
    def test_the_words_for_graduate_school(self):
        for text in ("대학원 등록금", "석사 졸업학점", "박사 재학연한", "석박통합 휴학", "통합과정 휴학", "통합 과정생 휴학", "석통 휴학", "원생 휴학", "공학석사 학위", "경영학 석사", "학부·석사 학위", normalize("NFD", "석사 졸업학점")):
            with self.subTest(text):
                self.assertTrue(names_graduate_school(text))

    def test_the_combined_bachelor_and_master_course_is_for_undergraduates(self):
        for mark in ("", "·", "‧", "∙", "ㆍ", "․", "/", "-", "~", "."):
            with self.subTest(mark):
                self.assertFalse(names_graduate_school(f"학{mark}석사 연계과정 신청"))
        for text in ("학석사통합과정 신청", "학석사 통합과정 신청", "졸업학점 평점 조기졸업", "통합 공지", "해석통계 휴학", "학원생 휴학"):
            self.assertFalse(names_graduate_school(text), text)


class AsksInGraduateSchoolTests(unittest.TestCase):
    """학부의 전과와 졸업을 적은 조를 쓰지 않을 질문."""

    def check(self, expected: bool, questions):
        for question in questions:
            with self.subTest(question):
                self.assertIs(asks_in_graduate_school(question), expected)

    def test_students_who_are_there_now(self):
        self.check(True, (
            "대학원생인데 등록금 얼마예요?", "석사 다니는데 달빛 신청 돼요?", "통합과정생인데 한 학기에 몇 개 들어요?", "박사 3학기인데 쉬고 싶어요", "대학원에 입학했는데 등불 켜도 돼요?", "석사과정에 진학했는데 언제 끝나요?",
            "대학원 들어왔는데 다음 학기에 수업 몇 개 들어요?", "대학원에 들어와 보니 어려워요", "원생인데 휴학 돼요?", "석통인데 휴학 돼요?", "원생 휴학 돼요?", "박사과정 학생은 휴학 돼요?",
        ))
        # 「넘어가다」는 대학원에 들어간다는 말로도 쓰지만, 이미 들어왔다고 적었으면 대학원생이다.
        self.check(True, (f"대학원 별빛과에 {entered} 달빛 쪽으로 넘어가고 싶어요" for entered in ("들어왔는데", "들어온 지 1년인데", "입학했는데", "입학한 지 1년인데", "입학 했는데", "진학했는데")))
        self.check(False, ("대학원생인데 다른 학교에 입학한다면 달빛 쪽으로 넘어가도 돼요?",))

    def test_questions_about_finishing_a_graduate_degree(self):
        self.check(True, (f"{degree} 몇 년 걸려요?" for degree in (
            "석사 졸업", "대학원 졸업", "박사 졸업", "석사과정 졸업", "석사학위 졸업", "석사과정은 졸업", "석사는 졸업", "석사과정을 졸업", "석사를 졸업", "석사도 졸업", "석사의 졸업", "석사 조기졸업", "석사 빨리 졸업", "석사 일찍 졸업",
            "박사 수료", "석사 이수", "대학원 학점", "석사 논문",
        )))
        self.check(True, ("대학원 합격했는데 석사 졸업 학점은 몇이에요?", "대학원 준비하는데 석사 졸업 요건이 뭐예요?"))
        # 외국어 질문은 둘째 줄의 검색어에만 대학원이 적히기도 한다.
        self.check(True, ("졸업하려면 몇 학점인가요?\n석사 졸업 학점",))
        self.check(False, (f"석사 졸업{then} 내는 서류" for then in ("하고", " 후", "한 뒤", "한 다음", "자가", "생이", "예정자가")))

    def test_people_who_are_not_there_yet(self):
        self.check(False, (f"석사 {state} 졸업논문 떨어지면 어떻게 돼요?" for state in (
            "가려는데", "합격했는데", "붙었는데", "붙고 나서", "지원했는데", "준비하는데", "입학 예정인데", "입학하면", "진학하기 전에", "들어가면", "들어가려고 하는데", "때문에 그러는데", "생각 중인데",
        )))
        self.check(False, ("전과하고 대학원 가려는데 조건이 뭐예요?", "대학원 알아보는 중인데 조기졸업 돼요?"))

    def test_undergraduates_and_questions_that_name_college_or_an_article(self):
        self.check(False, (
            "졸업하려면 몇 학점 들어야 해요?", "전과하면 졸업학점이 바뀌어요?", "다른 학과로 옮겼는데 졸업은요?", "고분자공학과 3학년인데 대학원 논문도 써요?",
            "석사 다니는데 학부 졸업논문도 내야 해요?", "석사 다니는데 학사과정 졸업논문은요?", "석사 다니는데 학사 졸업은요?", "석사 다니는데 학사 학위는요?", "석사 다니는데 학사 논문은요?", "석사 다니는데 학사 전공은요?",
            "석사 다니는데 학사 때 들은 수업은요?", "석사 다니는데 학사 출신이에요", "석사 연계과정 중인데 조기졸업 돼요?", "학·석사 과정 졸업 학점", "석사 졸업은 제 7 조를 봐야 해요?", "졸업하려면 몇 학점인가요?\n졸업 학점",
        ))
        self.check(True, ("석사 다니는데 학사경고 받으면 졸업 못 해요?",))


class AsksInCollegeTests(unittest.TestCase):
    """대학원을 말했어도 대학원의 조를 앞당기지 않을 질문."""

    def test_undergraduates_who_also_talk_about_graduate_school(self):
        for question in ("3학년인데 대학원까지 생각하고 있어요. 조기졸업 요건이 뭐예요?", "지금 2 학년이고 석사도 갈 거예요. 휴학 돼요?", "토목과 4학년인데 대학원 가려고요. 등록금 얼마예요?", "대학원 갈 학부생은 휴학 돼요?", "대학원 갈 학부 3학년인데 휴학 돼요?",
                         "마지막 학년이고 석사 갈 건데 휴학 돼요?", "졸업반이고 대학원 갈 건데 휴학 돼요?", "대학원 갈 건데 졸업유예 돼요?", "대학원 갈 건데 졸업 유예 돼요?"):
            with self.subTest(question):
                self.assertTrue(asks_in_college(question))

    def test_a_second_major_is_an_undergraduate_matter(self):
        for question in (
            "석사 갈 건데 복수전공 학점은 몇이에요?", "석사 갈 건데 부전공 포기돼요?", "석사 갈 건데 융합전공 취소돼요?", "석사 갈 건데 연계전공 이수하면 뭐가 좋아요?", "석사 갈 건데 복전 학점은 몇이에요?",
            "석사 갈 건데 복수 전공 학점은 몇이에요?",
        ):
            with self.subTest(question):
                self.assertTrue(asks_in_college(question))
        for question in ("복수전공한 쪽으로 석사에 지원돼요?", "석사 다니는데 학부 때 부전공 학점은 남아요?", "석사 갈 건데 학부전공 학점은 몇이에요?", "석사 갈 건데 학점은 몇이에요?", "복수전공 했는데 대학원 등록금은 얼마예요?", "대학원 전과하면 복수전공 학점은 남아요?"):
            with self.subTest(question):
                self.assertFalse(asks_in_college(question))

    def test_a_move_before_graduate_school_is_within_college(self):
        for question in (
            "대학원 가고 싶어서 전과하려고요", "대학원 가고 싶어서 지금 옮기려고요", "대학원 가고 싶어서 미리 옮기려고요", "대학원 가고 싶은데 먼저 옮기려고요", "대학원 가기 전에 옮기려고요 석사 갈 거예요", "대학원 갈 건데 과부터 옮기려고요", "대학원 갈 때 미리 전과하면 돼요?",
            "대학원은 아직 먼 얘기고 지금 과를 바꿀 수 있어요?", "대학원까지 생각해요. 학부에서 과를 바꿀 수 있어요?", "대학원 생각하는데 학부에서 과를 옮길 수 있어요?",
            *(f"{thinks} 전과돼요?" for thinks in (
                "대학원 생각 중인데", "대학원 고민 중인데", "대학원 준비하는데", "대학원 목표인데", "대학원 고려 중인데", "대학원 아직 멀었는데", "대학원은 나중 일인데", "대학원을 생각하는데", "석사를 생각하는데", "석사는 생각하는데",
                "대학원은 생각하는데", "석사도 생각하는데", "대학원까지 생각하는데", "석사과정 생각하는데",
            )),
        ):
            with self.subTest(question):
                self.assertTrue(asks_in_college(question))
                self.assertFalse(may_be_enrolled(question))
        for question in ("대학원 갈 건데 과를 옮기고 싶어요", "대학원 전과돼요?", "대학원 진학하면서 전과돼요?", "석사 다니면서 박사 갈 생각인데 지금 전과돼요?", "대학원 전공 지금 바꿀 수 있어요?", "지금 전공이 달빛인데 대학원은 전공을 바꿔서 가고 싶어요", "대학원까지 생각해요. 학부에서는 달빛을 배웠는데 과를 바꿀 수 있어요?"):
            with self.subTest(question):
                self.assertFalse(asks_in_college(question))


    def test_others_and_classes_in_graduate_school(self):
        for question in (
            "대학원까지 생각하고 있어요", "대학원 2학년인데 휴학 돼요?", "2학년 석사인데 휴학 돼요?", "13학년인데 대학원 갈래요", "석사 마치고 3학년으로 편입해요",
            "3학년인데 대학원 수업 들어도 돼요?", "3학년인데 대학원 과목 들어도 돼요?", "3학년인데 대학원 교과목 들어도 돼요?", "3학년인데 석사과정 강의 들어도 돼요?", "3학년인데 석사과정의 전공 수업 들어도 돼요?", "3학년인데 대학원 전공과목 들어도 돼요?",
        ):
            with self.subTest(question):
                self.assertFalse(asks_in_college(question))


class HasEnteredTests(unittest.TestCase):
    """대학원의 입학자격을 적은 조를 보내지 않을 질문."""

    def test_students_who_say_that_they_are_in(self):
        for question in (
            "대학원 들어왔는데 달빛 쪽으로 넘어가고 싶어요", "이번에 석사 입학한 신입생인데 등불 켜도 돼요?", "석사 2학기인데 등불 켜도 돼요?", "박사 6 학기인데 등불 켜도 돼요?", "대학원 재학 중인데 등불 켜도 돼요?", "대학원 휴학 중인데 등불 켜도 돼요?",
        ):
            with self.subTest(question):
                self.assertTrue(has_entered(question))

    def test_others(self):
        # 「대학원에서 못 배워요?」는 들어가려는 사람의 말이기도 하다.
        for question in ("달빛과 출신은 대학원에서 별빛을 못 배워요?", "석사 졸업하려면 몇 학점이에요?", "석사 갈 건데 2학기에 휴학돼요?", "3학년 2학기인데 대학원 가고 싶어요", "2학기에 휴학돼요?", "대학원에서 별빛을 배워요?\n휴학"):
            with self.subTest(question):
                self.assertFalse(has_entered(question))


class MentionsGraduateSchoolTests(unittest.TestCase):
    """외국어 질문이 대학원을 말했는지."""

    def test_graduate_school_in_three_languages(self):
        for message in (
            "Can I do a master's here?", "I am a masters student.", "Is a master’s thesis needed?", "a Master of Science course", "Can I apply for master in moon studies?", "master degree please",
            "the master program", "one master course", "a master student", "MSc in moon studies", "an M.Sc. please", "an M Tech please", "MTech fees", "PhD fees", "Ph.D. fees", "a Ph. D. student", "the doctorate", "a doctoral student",
            "postgrad fees", "post-graduate fees", "grad school fees", "graduate school fees", "grad-school fees", "a graduate program", "a grad student", "a graduate degree", "my graduate study", "graduate studies",
            "study at graduate level", "graduate admission", "a graduate course", "a grad class", "the integrated MS-PhD course", "I have an MS in moon studies",
            "硕士学费", "碩士學費", "博士学费", "研究生学费", "准备读研", "讀研費用", "我要考研", "想读博", "讀博費用", "硕博连读", "碩博連讀", "去大学院", "去大學院",
            "मास्टर्स की फीस", "पीएचडी की फीस", "पी.एच.डी. की फीस", "पी एच डी की फीस", "स्नातकोत्तर की फीस", "एमटेक की फीस", "एम.टेक की फीस", "एम एससी की फीस", "डॉक्टरेट की फीस",
        ):
            with self.subTest(message):
                self.assertTrue(mentions_graduate_school(message))

    def test_graduating_and_other_words_are_not_graduate_school(self):
        for message in (
            "Can I graduate in August?", "Do graduates get a card?", "I want to master C.", "How do I master coding?", "Is there a mastery test?", "Ms. Kim said no", "ms office license", "MS Office license", "MS Word help",
            "MS Teams link", "MS Excel class", "Does the doctor's note count?", "graduation thesis", "an undergraduate student", "I graduate this semester", "upgrade classes",
            "本科毕业", "医院证明", "研究所在哪里", "大学的院子", "ग्रेजुएशन थीसिस", "स्नातक की फीस", "डॉक्टर की पर्ची", "छुट्टी के 6 सेमेस्टर",
        ):
            with self.subTest(message):
                self.assertFalse(mentions_graduate_school(message))
        self.assertFalse(mentions_graduate_school("moon " * 200 + "PhD"))  # 앞의 1,000자만 읽는다.


class EntersAnotherFieldTests(unittest.TestCase):
    """들어가려는 사람이 다른 전공을 고를 수 있는지 물은 질문."""

    def check(self, want, questions):
        for question in questions:
            with self.subTest(question):
                self.assertIs(enters_another_field(question), want)

    def test_questions_of_someone_who_wants_to_enter(self):
        self.check(True, (
            "석사 갈 때 전공 바꾸면 안 되나?", "대학원 전공은 학부 전공이랑 같아야 돼?", "비전공자도 석사 지원 가능해?", "비전공자도 박사 지원 가능해?", "비전공자도 석박통합 지원 가능해?",
            "전공 바꿔서 대학원 진학하고 싶은데 돼?", "경영학과 졸업했는데 컴퓨터공학 석사 갈 수 있어?", "문과 출신인데 공대 대학원 지원돼?", "박사 전공이 석사 전공이랑 달라도 돼?",
            "석통 넣을 건데 학부 전공 꼭 같아야 돼요?", "대학원은 다른 과로 가고 싶은데 가능할까요?", "대학원 가려고 준비 중인데 전공이 안 맞으면 못 넣나요?", "기계공학 전공하고 있는데 석사는 산업공학으로 지원하려고 해요",
        ))

    def test_every_way_to_say_the_field_differs(self):
        words = ("다른", "다르면", "다를 때", "다릅니다만", "달라도", "달리", "딴 걸로", "바꾸고", "바꿔", "바꿀 때", "바뀌면", "바뀐 채로", "같은 데로만", "같아야", "같을 때만", "같습니까", "같지 않은데",
                 "동일해야", "일치해야", "비슷해야", "상관없이", "관계없이", "관련돼야", "무관하게", "제한 없이", "제약 없이", "따지나요", "따져요", "중요한데", "맞아야", "안 맞으면", "맞지 않은데", "맞는지")
        self.check(True, (f"전공 {word} 대학원 지원돼요?" for word in words))
        self.check(True, (f"{field} 달라도 대학원 지원돼요?" for field in ("전공", "학과", "계열", "분야", "과가", "다른과", "딴과")))
        self.check(True, ("다른 과로 대학원 지원돼요?", "배운 것과 상관없이 대학원 들어가나요?", "배운 거랑 달라도 대학원 들어가나요?", "배운 걸 따지나요 대학원 들어갈 때?", "배운 게 달라도 대학원 들어가나요?"))
        self.check(True, ("대학원은 아무 과나 골라도 돼요?", "대학원 전공은 아무 학과나 돼요?", "아무 전공이나 석사 돼요?", "달빛공학에서 별빛으로 석사 지원돼요?", "달빛과에서 별빛 공학 쪽으로 석사 지원돼요?"))
        self.check(True, (f"달공 졸업하고 쉬는데 {degree} 별빛을 배우고 싶어요" for degree in ("석사부터는", "석사부터", "석사과정부터는", "석사 부터는", "대학원부터는")))
        self.check(True, ("달공 나왔는데 대학원 가고 싶어요",))
        self.check(False, ("달빛공학에서 석사 지원돼요?", "대학원은 아무나 돼요?"))
        self.check(False, ("대학원 지원돼요?", "석사 말고 다른 과정으로 대학원 지원돼요?", "효과가 다르면 대학원 지원돼요?"))

    def test_the_field_they_come_from(self):
        self.check(True, (f"{said} 대학원 되나요?" for said in (
            "기계과인데", "기계공학인데", "기계 전공인데", "어문계열인데", "예체능인데", "학부생인데", "공대인데", "기계과였는데", "기계 전공이었는데", "기계과이고", "기계과 했는데",
            "기계과 다니는데", "기계과 하는데", "기계과 하고 있는데", "컴공 아닌데", "컴공 아니면", "컴공 아니고", "컴공 아니어도", "컴공 아니라도", "적성 안 맞는데", "적성 안 맞으면", "적성 안 맞아도",
        )))
        self.check(True, (f"{said} 대학원 지원돼요?" for said in (
            "비전공", "타전공도", "타학과도", "타계열도", "타과도", "문과 출신도", "기계공학 나왔으면", "기계 전공 나왔으면", "대학 나왔으면", "학부 나왔으면", "기계과 나왔으면", "기계과 나온 사람도",
            "기계과 나와서", "기계과 졸업하고", "복수전공 했으면", "부전공한 걸로", "학부는 회계인데", "학부에서는 회계였는데", "학부 때 회계 배우고", "학부 전공 회계인데", "학사는 회계인데", "학사 전공 회계인데",
        )))
        self.check(True, (f"기계과 {year}학년인데 대학원 지원돼요?" for year in "1234"))
        self.check(True, ("대학원은 반도체 쪽 가고 싶어요", "대학원은 반도체로 가고 싶어요", "석사과정은 반도체로 가고 싶어요", "석사는 반도체로 가고 싶어요", "대학원을 학부 전공으로만 가고 싶진 않아요"))
        # 「대학원은 어디로 지원해?」는 신청하는 곳을, 「학부 때부터 준비할 수 있어?」는 미리 할 수 있는 일을 묻는다.
        self.check(False, ("대학원은 어디로 지원해요?", "대학원 가고 싶은데 학부 때부터 준비할 수 있어?"))
        # 배운 것을 대고 바꾼다고 하면 그 학과의 대학원생일 수도 있다.
        self.check(False, (f"전자과인데 대학원 전공 {change} 돼?" for change in ("바꾸면", "바꿔도", "바꿀 수 있어도", "바뀌어도", "변경")))

    def test_every_way_to_say_they_will_enter(self):
        self.check(True, (f"비전공자인데 대학원 {verb}" for verb in (
            "진학돼요?", "입학돼요?", "입시 돼요?", "원서 써도 돼요?", "도전해도 돼요?", "지원돼요?", "들어가요?", "들어갈까요?", "넘어가요?", "넘어갈까요?", "올라가요?", "올라갈까요?", "가려고요", "가도 돼요?", "가고 싶어요", "가는 거 돼요?",
            "가는 건 돼요?", "가는 게 돼요?", "가는 것도 돼요?", "갈려고요", "갈래요", "갈 때 뭐 봐요?", "갈 수 있어요?", "갈까요?", "갈 건데요", "갈 거예요", "갈 생각이에요", "갈 예정이에요", "갈 계획이에요", "넣어도 돼요?", "넣을까요?",
        )))
        self.check(True, (f"기계과 4학년인데 졸업하고 대학원{verb}" for verb in ("으로 갈아타요?", "으로 갈아탈까요?", "으로 옮기려고요", "으로 옮겨도 돼요?", "으로 옮길까요?")))
        self.check(True, ("기계과 4학년인데 졸업하고 석사로 옮겨도 돼요?",))
        self.check(True, (f"비전공자도 {verb} 되는 대학원 있어요?" for verb in ("진학", "입학", "지원", "입시")))
        self.check(True, (f"비전공자인데 석사 {verb}" for verb in ("하고 싶어요", "따고 싶어요", "하려고요", "따려고요", "해보고 싶어요", "해보려고요", "과정을 하고 싶어요", "시켜 주나요?")))
        self.check(True, ("비전공자인데 박사 하고 싶어요", "학부 전공 무관하게 지원돼요?", "학부 전공 상관없이 입학돼요?", "학사 전공 관계없이 뽑나요?",
                          "지원할 때 학부 전공 무관한가요?", "지원하는데 학사 전공 상관있어요?", "지원 자격이 학부 전공과 관계있나요?"))
        self.check(False, ("비전공자인데 대학원 나가도 돼요?", "비전공자인데 학석사 하고 싶어요", "비전공자인데 학석사 과정 지원돼요?"))
        self.check(False, (f"비전공자도 대학원 {word} 나와요?" for word in ("지원금", "지원받고", "지원 사업", "지원 제도", "지원 정책", "지원 센터", "지원비")))

    def test_two_degrees_side_by_side(self):
        self.check(True, ("학부랑 석사 전공이 달라도 돼?", "학사랑 석사 전공이 달라도 돼?", "대학이랑 석사 전공이 달라도 돼?", "석사 전공이 학부랑 달라도 돼?", "석사랑 박사 전공이 달라도 돼?", "박사 전공이 석사랑 달라도 돼?",
                          "학부랑 다른 전공 석사 돼?", "석사랑 다른 전공 박사 돼?"))
        # 규정끼리 견준 말과 대학원끼리 견준 말은 들어가는 이야기가 아니다.
        self.check(False, ("대학원 전공 변경 규정도 학부랑 같아요?", "대학원 전공이 다른 대학원이랑 같아요?"))

    def test_questions_about_something_else_are_left_alone(self):
        self.check(False, (f"다른 전공 대학원 지원할 때 {word} 어때요?" for word in (
            "장학", "등록금", "학비", "연구비", "생활비", "기숙사", "조교", "병역", "취업", "휴학", "복학", "자퇴", "제적", "재입학", "수료", "논문", "학점", "평점", "성적", "수업", "강의", "과목", "수강", "증명", "언제", "며칠", "몇",
            "기간", "연계", "미리", "보충", "면접", "서류", "시험", "정원", "경쟁", "추천", "비자", "토익", "졸업요건", "조기졸업", "유예", "복수전공", "부전공", "융합전공", "편입하면", "편입 지원이랑",
        )))
        self.check(True, ("배운 과목이 달라도 대학원 지원돼요?", "비전공인데 들은 과목이 겹쳐요 대학원 지원돼요?", "비전공인데 이수한 과목이 겹쳐요 대학원 지원돼요?", "학점은행으로 경영학과 나왔는데 대학원 지원돼요?",
                          "편입 전에는 영문과였는데 대학원 지원돼요?", "학부 전공이 달라도 대학원 지원돼요?", "복수전공 출신도 대학원 지원돼요?", "부전공으로 배운 다른 전공 대학원 지원돼요?",
                          "복수전공 한 학과로 대학원 지원돼요?", "복수전공한 거로 대학원 지원돼요?", "복수전공한것도 전공 상관없이 대학원 지원돼요?", "복수전공한걸로 대학원 지원돼요?", "복수전공한거로 대학원 지원돼요?"))

    def test_students_who_already_attend_are_left_alone(self):
        self.check(False, (f"{said} 다른 과로 가고 싶어요" for said in (
            "대학원생인데", "석사과정생이고", "대학원에서", "대학원 왔는데", "대학원에 와서 보니", "대학원 와 보니", "대학원 온 지 얼마 안 됐지만", "석사과정에 있고", "대학원 다니지만", "대학원 다녀 보니", "대학원 다닌 뒤", "대학원 다녔지만",
            "대학원 재학이고", "대학원 재적이고", "석사 2학기고", "석사 2학년이고", "석사 1년 하고", "석사 첫 학기고", "석사 한 학기 하고", "석사 신입생이고", "석사 중인", "석사 중이고", "석사 중에", "석사 중간에", "석사 중", "지금은 석사 중.",
            "석사과정 학생인데", "석사 과정 학생이고", "석사 학생인데", "석사 도중에", "대학원 전공이 안 맞아서", "대학원 잘못 골라서", "대학원 잘못 고른 듯", "대학원 잘못 선택해서", "석사 하다가", "석사 하면서", "석사 하는데", "석사 하며", "석사 하는 중", "석사 하는 사람이고", "석사과정을 하면서", "대학원 일반 학과 다니는데", "석사 하고 있고", "석사 밟고 있고",
            "석사인데", "석사이에요", "석사이야", "석사예요", "석사입니다", "석사라서",
        )))
        self.check(False, (f"{said} 다른 과로 대학원 가고 싶어요" for said in (
            "입학했는데", "입학한 지 한 달인데", "입학 후", "입학 뒤", "입학하고 나서", "입학하면", "진학했는데", "들어왔는데", "들어와 보니", "들어온 뒤", "들어갔는데", "들어가서", "들어가면", "들어간 뒤", "들어가자마자", "입학하자마자", "진학하자마자", "합격했는데", "합격한 뒤",
            "합격하고", "합격해서", "합격 후", "합격 뒤", "붙었는데", "붙고 나서", "지원했는데", "지원한 뒤", "전과해서", "옮기고", "옮겨", "옮긴 뒤", "옮길까", "옮겼는데", "갈아타고", "갈아탈까", "연구실 바꾸고", "교수님 바꿔서",
            "교수 바꿀까", "랩 바뀌고", "랩실 변경하고", "연구실 안 맞아서", "가서", "원생인데",
        )))
        self.check(False, ("다른 과로 대학원 가고 싶어요 지금 석사 중",))

    def test_people_who_only_plan_it_are_not_taken_for_students(self):
        self.check(True, (f"대학원 {plan} 비전공자도 지원돼요?" for plan in (
            "가려고 회사 다니는데", "가고 싶은 4학년인데", "갈 4학년인데", "지원하는 4학년인데", "진학하는 4학년인데", "입학하는 4학년인데", "지원 중인데", "준비 중인데", "고민 중인데", "생각 중인데", "알아보는 중인데", "찾는 중인데", "희망하는 4학년인데",
            "원하는 4학년인데",
        )))
        self.check(True, (f"석사과정 학생{to_be} 비전공자도 지원돼요?" for to_be in (" 모집에", " 선발에", " 되려는데", "이 되려는데", "을 뽑을 때")))
        self.check(True, ("석사생각 있는데 비전공자도 지원돼요?", "대학원 신입생 모집에 비전공자도 지원돼요?", "대학원 신입생 선발에 비전공자도 지원돼요?", "대학원에서 학부랑 다른 전공 하고 싶은데 지원돼요?",
                          "대학원 전공이 학부 전공이랑 안 맞는데 지원돼요?", "석사 전공이 학부랑 안 맞는데 지원돼요?", "석사 전공이 학사랑 안 맞는데 지원돼요?", "비전공자인데 해외 나가서 대학원 가도 돼요?", "학부 전공이랑 석사 전공이 안 맞아도 돼?",
                          "입학한다면 다른 전공 대학원도 돼요?", "입학하면서 다른 전공 대학원 돼요?", "들어간다면 다른 전공 대학원 지원돼요?", "대학원 들어가면서 전공 바꿔도 돼요?"))

    def test_a_move_after_college_is_an_entry(self):
        self.check(True, (f"기계과 4학년인데 {after} 다른 과 대학원으로 옮겨도 돼요?" for after in ("졸업하고", "졸업하면", "졸업 후", "졸업한 뒤", "졸업한 다음")))
        self.check(True, ("기계공학 전공했는데 졸업 후 전자과 석사로 전과할 수 있나요?",))
        self.check(False, ("기계과 3학년인데 전과하고 대학원 가고 싶어요", "기계과 4학년인데 다른 과 대학원으로 옮겨도 돼요?"))
        self.check(True, (f"3년 {after} 별빛 쪽 석사과정으로 전과돼요? 전공이 달라요" for after in ("근무 후", "근무한 뒤", "근무한 다음")))
        self.check(False, ("3년 근무 중 별빛 쪽 석사과정으로 전과돼요? 전공이 달라요",))

    def test_a_move_on_the_way_into_graduate_school_is_an_entry(self):
        self.check(True, (f"대학원 {way} 별빛으로 옮길 수 있어요?" for way in (
            "진학할 때", "입학할 때", "지원할 때", "진학 할 때", "진학하면서", "입학하며", "진학 시", "입학시", "가면서", "갈 때", "들어가면서", "들어갈 때", "올라가면서", "올라갈 때", "넘어가면서", "넘어갈 때",
        )))
        self.check(True, ("대학원 진학 시 전과돼요?", "석사 가면서 별빛으로 갈아타도 돼요?", "대학원은 별빛으로 옮겨서 가려고 해요", "석사는 별빛으로 옮겨서 가려고 해요", "석사과정은 별빛으로 갈아타서 가고 싶어요", "별빛으로 옮겨서 대학원 가고 싶어요", "별빛으로 갈아타서 대학원 가고 싶어요"))
        self.check(False, (f"대학원 갈 때 {now} 전과하면 돼요?" for now in ("지금", "미리", "먼저", "그 전에", "학부에서", "유리하게")))
        self.check(False, ("대학원 진학 시작하고 별빛으로 옮길 수 있어요?", "대학원은 별빛으로 옮길 수 있어요?", "별빛으로 옮겨서 대학원이 궁금해요", "별빛으로 옮기고 대학원 가고 싶어요"))

    def test_a_new_field_in_the_next_degree_is_an_entry(self):
        # 외국어 질문을 옮긴 글이 이렇게 온다. 「전과」나 「변경」이라고 적었어도 새로 들어가는 이야기다.
        self.check(True, (f"기계 석사 {done} 박사 과정에서 재료로 전과돼요?" for done in (
            "졸업자가", "졸업하고", "출신이", "출신인데", "마치고", "마친 뒤", "마쳤는데", "끝나고", "끝내고", "끝난 뒤", "전공한 사람이", "전공했는데", "전공하고", "전공자가", "학위가 있는데", "과정 중인데", "과정 중에", "과정 중 ",
        )))
        self.check(True, (f"석사 졸업자가 박사 과정{change} 있나요?" for change in (
            "으로 전과할 수", "에서 옮길 수", "에서 갈아탈 수", "에서 전공을 바꿀 수", "에서 다른 학과로 바꿀 수", "에서 재료 전공으로 변경할 수", "에서 광학이나 재료로 변경할 수", "에서 재료로 바꾸는 법", "에서 재료로 바꿔도 되는 법", "에서 재료로 바뀌어도 되는 법",
        )))
        self.check(True, (f"석사 전공과 {differs} 박사 전과돼요?" for differs in ("다른 과로", "다르게", "달리", "달라도")))
        self.check(True, ("석사 과정에서 별빛 공학을 오래 전공한 학생이 박사 과정에서는 달빛 공학으로 전과할 수 있나요?",))
        self.check(True, (f"기계과 졸업{who} 전자과 석사 과정으로 전과돼요?" for who in ("자가", "생이", "하고", "후")))
        self.check(False, (
            "석사 학위 과정과 박사 학위 과정에서 전공을 변경할 수 있나요?", "석사나 박사 과정에서 전공을 변경할 수 있나요?", "석사 과정 중이거나 박사 과정 중인 학생은 전공을 변경할 수 있나요?",
            "석사 졸업하고 박사 다니는데 전공 변경 돼요?", "석사 마치고 박사 1학기인데 다른 과로 바꿀 수 있어요?", "석사 마치고 박사 들어왔는데 전과돼요?", "석사 마치고 박사과정으로 바꿀 수 있어요?",
            "석사 마치고 박사로 변경할 수 있어요?", "대학원 전과하면 졸업 후에 학위는 어느 과로 나와요?",
        ))

    def test_a_masters_student_who_looks_for_a_doctorate_enters_it(self):
        self.check(True, (f"석사 다니는데 박사는 다른 과로 {verb}" for verb in (
            "진학돼요?", "지원돼요?", "입학돼요?", "넘어가려고요", "넘어갈 수 있어요?", "가려고요", "가도 돼요?", "가고 싶어요", "갈 수 있어요?", "지망하고 싶은데 입시 돼요?", "도전하려고요",
        )))
        self.check(True, ("박사 다른 과로 가도 되나요? 지금 석사 2학기예요", "석사 다니는데 박사 입시에서 다른 과도 뽑아요?", "석사 다니는데 박사 올라갈 때 다른 과로 돼요?"))
        self.check(False, ("박사과정 중인데 다른 과로 가고 싶어요", "석사 마치고 박사 들어왔는데 다른 과로 가고 싶어요", "석사 다니는데 다른 과로 가고 싶어요"))

    def test_only_the_first_line_is_read(self):
        # 둘째 줄은 모델이 만든 검색어다. 다니는 학생의 질문에 「지원자격」이, 들어가려는 사람의 질문에 「전공변경」이나 「전과」가 섞여 온다.
        self.assertTrue(enters_another_field("학부와 다른 전공으로 석사과정에 지원할 수 있나요?\n대학원생 전과 전공변경 학점"))
        self.assertFalse(enters_another_field("석사 2학기인데 학과를 옮길 수 있나요?\n비전공자 대학원 지원 자격"))
        self.assertTrue(enters_another_field("\n비전공자도 대학원 지원돼요?"))

    def test_how_the_text_is_read(self):
        self.assertTrue(enters_another_field(normalize("NFD", "비전공자도 대학원 지원돼요?")))  # 글자를 자모로 나누어 보내는 기기가 있다.
        self.assertTrue(enters_another_field("비전공자도 대학원 지원돼요? " + "가" * 500 + " 대학원생"))  # 앞의 500자만 읽는다.

    def test_a_long_question_is_read_fast(self):
        for text in ("대학원 전공 다른 과 ", "기계과인데 대학원 석사 ", "석사박사대학원", "학부 전공 상관 지원 "):
            with self.subTest(text):
                began = perf_counter()
                enters_another_field(text * 400), may_be_enrolled(text * 400)
                self.assertLess(perf_counter() - began, 1)


class MayBeEnrolledTests(unittest.TestCase):
    """대학원의 전공변경을 적은 조를 보낼 질문."""

    def check(self, want, questions):
        for question in questions:
            with self.subTest(question):
                self.assertIs(may_be_enrolled(question), want)

    def test_students_and_bare_questions_about_a_change(self):
        self.check(True, ("대학원생인데 다른 학과로 옮기고 싶어요", "석사과정 중에 전과할 수 있어?", "대학원 재학 중 전공변경 어떻게 해?", "석사 들어왔는데 적성에 안 맞아요", "대학원 전공 변경 규정도 학부랑 같아요?", "석사 다니는데 학부생 때 전과했어요"))
        self.check(True, ("대학원 기계과 2학년인데 전공 바꿀 수 있어?", "기계과 2학년 석사인데 전공 바꿀 수 있어?", "기계과 2학년 대학원생인데 전과돼요?"))
        self.check(True, (f"대학원 전공 {change}" for change in ("바꾸기", "바꿔 줘", "바꿀 수 있어?", "바뀌나?", "바뀐 사람", "변경", "환승", "이동")))
        self.check(True, ("대학원 전과 돼?", "대학원 학과 옮길 수 있어?", "대학원 다른 과로 갈아탈 수 있어?"))

    def test_what_happens_after_entering(self):
        after = [f"대학원 {entered} 전공 바꿀 수 있어요?" for entered in ("입학하고", "진학하고", "입학 하고", "입학하자마자", "진학하자마자", "들어가자마자", "입학 후", "입학 이후에", "들어가고", "들어가고 나서", "입학하고도")]
        self.check(True, after)
        for question in after:
            self.assertFalse(enters_another_field(question), question)
        wishes = [f"대학원 {wish} 전공 달라도 돼요?" for wish in ("입학하고 싶은데", "진학하고파요", "진학하고자 하는데", "들어가고 싶은데", "들어가고파요", "들어가고자 하는데")]
        self.check(False, wishes)
        for question in wishes:
            self.assertTrue(enters_another_field(question), question)

    def test_a_masters_student_who_changes_in_the_doctorate_itself(self):
        self.check(True, ("대학원은 별빛으로 옮길 수 있어요?",))
        self.check(True, ("석사 졸업하고 박사 다니는데 전공 변경 돼요?", "석사나 박사 과정에서 전공을 변경할 수 있나요?", "석사 학위 과정과 박사 학위 과정에서 전공을 변경할 수 있나요?",
                          "대학원 전과하면 졸업 후에 학위는 어느 과로 나와요?"))
        self.check(False, ("기계 석사 졸업자가 박사 과정으로 전과할 수 있나요?", "기계과 졸업자가 전자과 석사 과정으로 전과할 수 있나요?", "석사 과정 중인데 박사 과정에서 전공을 바꿀 수 있나요?"))

    def test_someone_who_wants_to_enter_and_undergraduates(self):
        self.check(False, ("석사 갈 때 전공 바꾸면 안 되나?", "대학원 진학할 때 학과 바꿔도 되나요?", "석사 경영, 박사 산공. 이 조합 돼요?", "대학원은 뭐 하는 곳이에요?", "전과목 A+면 대학원 가나요?"))
        self.check(False, (f"{said} 대학원에서 컴공으로 갈아타면 돼?" for said in ("학부생인데", "학부생이에요.", "학부생입니다.", "학부생이고", "학부 3학년인데", "학부 토목 3학년인데", "토목과 1학년인데", "토목과 4학년인데")))
        self.check(False, ("토목과 3학년인데 전공 바꾸고 대학원 다니면 돼?", "졸업 후에 전과처럼 다른 대학원 되나요?"))

    def test_only_the_first_line_is_read(self):
        self.check(False, ("학부와 다른 전공으로 석사과정에 지원할 수 있나요?\n대학원 전공변경",))


class AsksToChangeTests(unittest.TestCase):
    """어느 학과끼리 같은 계열인지는 적혀 있지 않다고 알려 줄 질문."""

    def check(self, want, questions):
        for question in questions:
            with self.subTest(question):
                self.assertIs(asks_to_change(question), want)

    def test_graduate_students_who_ask_about_another_department(self):
        self.check(True, (f"석사 2학기인데 {change} 되나요?" for change in (
            "전과해도", "전공을 바꿔도", "학과 변경이", "계열이 다른 데로 옮겨도", "분야를 바꿔도", "다른 과로 이동해도", "소속을 바꿔도", "별빛 쪽으로 환승해도", "별빛공학으로 갈아타도", "컴공으로 바꿔도", "별빛에서 달빛으로 옮겨도",
        )))
        self.check(True, ("대학원 전과 돼?", "대학원에서 과 바꿀 수 있어?", "석사 2학기인데 전공 바꾸는 건 언제까지예요?", "석사 2학기인데 전공을 지금이라도 다시 바꿔도 되나요?"))

    def test_other_changes_and_other_people(self):
        # 바꾸는 것이 학과가 아니다.
        self.check(False, (f"별빛공학 석사인데 {other}" for other in (
            "지도교수를 바꿔도 되나요?", "교수님을 바꾸고 싶어요", "연구실을 옮기고 싶어요", "랩을 옮기고 싶어요", "전과목 점수를 알고 싶어요", "휴학 돼요?", "학비가 없어요. 직장을 옮겨도 돼요?", "기숙사에 살다가 이제 방을 바꾸려고 해요",
            "전공은 달빛이에요. 방을 바꾸고 싶어요", "전공 책이 너무 무거워서 사물함을 바꾸고 싶어요",
        )))
        # 바꾸지 않겠다는 말이거나, 졸업을 묻는 말이다.
        self.check(False, (f"석사생인데 과를 {stays} 옆 학과 수업을 들을 수 있어요?" for stays in ("옮기겠다는 건 아니고", "옮기려는 게 아니라", "옮기는 것은 아니고", "바꾸는 것이 아니라", "옮기려는 건아니고")))
        self.check(False, ("전공 바꾸면서 학점을 쌓았는데, 석사 졸업하려면 몇 학기 다녀야 해요?",))
        # 다닌다는 말이 없으면 들어가려는 사람일 수도 있다. 앞의 둘은 그런 사람의 영어와 중국어 질문을 옮긴 말이다.
        self.check(False, ("수학 학사 전공에서 산업공학 석사 전공으로 변경하는 것이 가능한가요?", "전공 변경 석사과정", "석사 전공 바꾸기 가능?", "석사 출신이 박사 과정에서 전공을 변경할 수 있나요?", "석사 출신이 박사 전과를 신청할 수 있나요?"))
        # 학부생이거나 대학원에 들어가려는 사람이다.
        self.check(False, ("자전도 전과돼?", "석사 갈 때 전공 바꾸면 안 되나?", "토목과 3학년인데 전공 바꾸고 대학원 다니면 돼?", "다음 학기부터 재학하는데 전공 변경 돼요?\n대학원 전공변경", "다른 학과로 옮기고 싶어요\n대학원 전공변경"))


class SearchTests(unittest.TestCase):
    def test_the_words_of_the_paragraph_are_added_only_for_those_who_enter(self):
        words = ("지원전공", "관계없이")
        for question, added in (("석사 갈 때 전공 바꾸면 안 되나?", words), ("석사과정 중에 전공 바꿀 수 있어?", ()), ("대학원 전공 바꿀 수 있어?", ()), ("학부 전공 무관하게 뽑나요?", ("대학원", *words))):
            with self.subTest(question):
                self.assertEqual(entering_words(question), added)
                self.assertEqual([word in search_query(question).split() for word in words], [word in added for word in words])
        self.assertIn("대학원", search_query("학부 전공 무관하게 뽑나요?").split())
        self.assertFalse(set(words) & set(search_query("석사 갈 때 전공 바꾸면 안 되나?", spoken=False).split()))

    def test_graduate_students_who_never_say_graduate_school(self):
        for question, added in (("석박통합인데 달빛 신청 돼요?", True), ("통합과정생 달빛 신청", True), ("통합 과정 달빛 신청", True), ("원생 달빛 신청", True), ("석통 달빛 신청", True), ("해석통계 달빛 신청", False), ("학석사 통합과정 달빛 신청", False), ("학석사통합과정 달빛 신청", False),
                                ("회원생각 달빛 신청", False), ("통합 달빛 신청", False)):
            with self.subTest(question):
                self.assertEqual("석사" in search_query(question).split(), added)
        change = chunk("제6조(가상 전공변경) 대학원 달빛 과정의 전공변경은 보름날에 신청한다.", "제6조(가상 전공변경)")
        for question in ("통합과정생인데 달빛 과 옮길 수 있어요?", "통합과정생인데 달빛 다른 과로 가고 싶어요", "석박통합인데 달빛 과 옮길 수 있어요?"):
            self.assertTrue(is_ai_candidate(question, change), question)
        self.assertFalse(is_ai_candidate("토목과인데 달빛 과 옮길 수 있어요?", change))

    def test_talk_about_a_laboratory_also_looks_for_the_rule_of_graduate_students(self):
        # 대학원이라고 적지 않았으니 학부의 전과도 함께 찾는다.
        for question in (
            "연구실이 안 맞아서 과를 옮기고 싶어요", "랩실 옮기면서 과도 같이 바꿔야 해요", "연구실 선배처럼 학과를 변경하고 싶어요", "연구실이 없어진대요. 다른 학과로 옮길래요", "랩을 그만두고 과를 옮길래요",
            *(f"{lab} 없어요. 과를 옮길래요" for lab in ("랩", "랩이", "우리 랩은", "랩도", "랩에", "랩에서")),
        ):
            with self.subTest(question):
                self.assertLessEqual({"석사", "전과"}, set(search_query(question).split()))
        self.assertIn("석사", search_query("연구실 선배처럼 전공을 바꾸고 싶어요").split())
        for question in (
            "연구실을 바꾸고 싶어요", "과를 옮기고 싶어요", "스크랩이 안 돼요. 과를 옮길래요", "랩탑이 없어요. 과를 옮길래요", "3학년인데 연구실이 안 맞아서 과를 옮기고 싶어요", "학부연구생인데 연구실 옮기면서 과도 옮기고 싶어요",
            "연구실 성과를 바꾸고 싶어요", "연구실 과제를 바꾸고 싶어요",
        ):
            with self.subTest(question):
                self.assertNotIn("석사", search_query(question).split())

    def test_the_article_with_those_words_is_a_candidate(self):
        # 붙여 쓴 질문의 낱말(「공대대학원」)은 그 조에 없다. 보탠 말까지 보아야 그 조가 남는다.
        article = chunk("제5조(별빛자격) 대학원 별빛 과정의 지원 전공은 보름에 고른다.", "제5조(별빛자격)")
        self.assertTrue(is_ai_candidate("문과인데 공대대학원 ㄱㄴ?", article))
        self.assertFalse(is_ai_candidate("문과인데 공대대학원 전공변경 ㄱㄴ?", article))

    def test_who_may_enter_is_not_sent_to_those_who_are_already_in(self):
        entry = chunk("제8조(가상 입학 자격) 대학원 달빛 과정에 들어올 사람을 정한다.", normalize("NFD", "제8조(가상 입학 자격)"))
        others = (chunk("제9조(가상 입학자격) 달빛 과정에 들어올 사람을 정한다.", "제9조(가상 입학자격)"), chunk("제7조(가상 학점인정) 대학원 달빛 과정의 학점을 정한다.", "제7조(가상 학점인정)"))
        for question, sent in (("대학원 달빛 과정에 들어왔는데 과정이 안 맞아요", False), ("대학원 달빛 과정에 지원하고 싶어요", True), ("대학원 달빛 과정은 어때요?", True)):
            with self.subTest(question):
                self.assertEqual(is_ai_candidate(question, entry), sent)
                self.assertTrue(all(is_ai_candidate(question, other) for other in others))

    def test_articles_for_enrolled_students(self):
        change = chunk("제6조(가상 전공변경) 대학원 달빛 과정의 전공변경은 보름날에 신청한다.", normalize("NFD", "제6조(가상 전공 변경)"))
        credit = chunk("제7조(가상 학점인정) 대학원 달빛 과정의 전공 학점은 보름까지 인정한다.", "제7조(가상 학점 인정)")
        plain_change, plain_credit = (chunk(article.text.replace("대학원", "가상원"), article.article_path) for article in (change, credit))
        for question, sent in (
            ("석사 갈 때 전공 바꾸면 안 되나?", (False, False)), ("대학원 전공 공부 얼마나 해요?", (False, True)), ("대학원생인데 전공 바꿀 수 있어?", (True, True)), ("대학원 전공 바꿀 수 있어?", (True, True)), ("학부 전공 무관하게 뽑나요?", (False, False)),
            ("제6조 대학원 갈 때 다른 전공 돼?", (True, False)), ("달빛 과정 전공 공부 얼마나 해요?", (True, True)),
        ):
            with self.subTest(question):
                self.assertEqual((is_ai_candidate(question, change), is_ai_candidate(question, credit)), sent)
                self.assertTrue(is_ai_candidate(question, plain_change) and is_ai_candidate(question, plain_credit))  # 대학원을 말하지 않은 조는 그대로 간다.


if __name__ == "__main__":
    unittest.main()

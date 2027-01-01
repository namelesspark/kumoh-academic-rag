"""붙여 쓴 질문을 낱말로 나누는 일(`app/services/word_spacing.py`)을 네트워크 없이 확인한다. 규정은 지어낸 글이다."""

import unittest
from datetime import date

from api.regulation_app import build_regulations_retrieval

from app.services.chat_relevance import core_words, short_word_pairs
from app.services.chat_retrieval import SKIP_SEARCH
from app.services.word_spacing import _NOUNS, with_spaces


class SplittingTests(unittest.TestCase):
    def check(self, examples):
        for joined, spaced in examples.items():
            with self.subTest(joined):
                self.assertEqual(with_spaces(joined), spaced)

    def test_two_known_words_written_as_one_are_split(self):
        self.check({
            "졸업조건 알려줘": "졸업 조건 알려줘",
            "휴학신청 언제까지 돼?": "휴학 신청 언제까지 돼?",
            "24학번 자퇴방법은?": "24학번 자퇴 방법은?",
            "등록금환불, 전과조건": "등록금 환불, 전과 조건",
        })

    def test_a_whole_sentence_without_spaces_is_split(self):
        self.check({
            "휴학신청언제까지돼?": "휴학 신청 언제까지 돼?",
            "계절학기에6학점까지들을수있나요?": "계절학기에 6학점까지 들을 수 있나요?",
            "C+받은과목재수강돼?": "C+ 받은 과목 재수강 돼?",
            "몇년까지학교다닐수있어?": "몇년까지 학교 다닐 수 있어?",
            "한학기쉬고싶어": "한학기 쉬고 싶어",
            "학교그만두려면뭐내야돼?": "학교 그만두려면 뭐 내야 돼?",
            "졸업하려면뭐해야해요?": "졸업하려면 뭐 해야 해요?",
            "휴학하려고합니다": "휴학하려고 합니다",
            "편입생은세학기쉬면무조건복학이야?": "편입생은 세학기 쉬면 무조건 복학이야?",
            # 성적을 말로 적은 것도 한 낱말이다. 모르면 「재수강도에이 쁠」로 갈라져 「재수강」까지 잃는다.
            "재수강도에이쁠가능?": "재수강도 에이쁠 가능?",
            "에프받으면학사경고야?": "에프 받으면 학사경고야?",
        })

    def test_a_doing_word_joins_a_name_but_not_an_adverb(self):
        self.check({
            "유튜브하려고휴학더할수있어?": "유튜브하려고 휴학 더 할 수 있어?",
            "휴학어떻게하나요": "휴학 어떻게 하나요",
            "수강신청다시하려면": "수강신청 다시 하려면",
            "휴학하면등록금은?": "휴학하면 등록금은?",
            "가능하면휴학하고싶어": "가능하면 휴학하고 싶어",
        })
        self.assertEqual(short_word_pairs(with_spaces("휴학더할수있어?")), short_word_pairs("휴학 더 할 수 있어?"))

    def test_a_polite_ending_is_set_apart_from_the_topic_word(self):
        # 붙은 채로 두면 「제적인가요」가 통째로 묻는 말이 되어 「제적」까지 버려진다.
        self.check({
            "F가 셋인데 제적인가요?": "F가 셋인데 제적 인가요?",
            "이게 졸업유예예요?": "이게 졸업유예 예요?",
            "저 학사경고입니까": "저 학사경고 입니까",
        })
        self.assertEqual(core_words(with_spaces("제적인가요?")), ("제적",))

    def test_a_verb_ending_is_set_apart_from_the_topic_word(self):
        self.check({
            "언제 휴학해요?": "언제 휴학 해요?",
            "이러면 제적될까요?": "이러면 제적 될까요?",
            "언제 납부합니까": "언제 납부 합니까",
            "작년에 휴학했어요.": "작년에 휴학 했어요.",
            "이것도 인정받을수있나요?": "이것도 인정 받을 수 있나요?",
            "이러면 인정안되나요?": "이러면 인정 안 되나요?",
        })
        for question, words in (("언제 휴학해요?", ("휴학",)), ("이러면 제적될까요?", ("이러면", "제적"))):
            with self.subTest(question):
                self.assertEqual(core_words(with_spaces(question)), words)

    def test_another_major_is_kept_as_one_word(self):
        # 「다 전공으로」로 나누면 전공을 둘 하는 말이 「모두 전공으로」가 된다.
        self.check({
            "다전공으로 졸업하려면?": "다전공으로 졸업하려면?", "이중전공 졸업학점": "이중전공 졸업학점",
            "제2전공하면졸업학점몇이야?": "제2전공하면 졸업학점 몇이야?", "다전공신청언제까지야?": "다전공 신청 언제까지야?",
        })

    def test_a_verb_ending_never_hides_another_topic_word(self):
        # 꼬리로 보고 통째로 떼면 「계절학기」를 잃는다.
        self.check({"휴학하고계절학기들어도되니": "휴학하고 계절학기 들어도 되니", "휴학하고복학해요?": "휴학하고 복학 해요?"})

    def test_a_question_already_spaced_stays_as_it_is(self):
        for question in (
            "휴학 신청은 언제까지 해야 하나요?",
            "학점취득특별시험 과목은 뭐야?",
            "수강신청 기간에 18학점까지 들을 수 있어?",
            "3학년인데 조기졸업하려면 어떻게 해?",
            "강의평가는 언제 하는지 알려주세요.",
            "첫 줄은 사진에서 읽은 글\n둘째 줄은 질문이다",
            "제 성적이 이상해요.",
        ):
            with self.subTest(question):
                self.assertEqual(with_spaces(question), question)

    def test_an_article_number_is_never_split(self):
        # 근거 카드의 제목을 그대로 옮겨 물으면 번호로 그 조를 찾는다.
        self.check({"제196조의2(졸업유예기간)가 뭐야?": "제196조의2(졸업유예 기간)가 뭐야?", "제12조휴학신청": "제12조 휴학 신청"})

    def test_every_listed_word_stays_whole(self):
        for word in _NOUNS:
            with self.subTest(word):
                self.assertEqual(with_spaces(word), word)

    def test_a_short_word_with_unknown_letters_is_left_alone(self):
        # 「개강」, 「학교」가 들어 있지만 남는 글자를 모른다.
        self.check({word: word for word in ("공개강좌는", "학교기업")})

    def test_a_long_run_gives_its_known_words_even_beside_unknown_letters(self):
        self.check({"반딧불구경가려고휴학신청하고싶은데": "반딧불구경가려고 휴학 신청하고 싶은데"})

    def test_a_run_without_a_known_topic_word_is_left_alone(self):
        for text in ("반가워요아이오야", "언제까지할수있어요", "Howlongcanitakealeave?", "我可以休学几个学期吗？", "छुट्टी1सेमेस्टर"):
            with self.subTest(text):
                self.assertEqual(with_spaces(text), text)

    def test_nothing_but_spaces_is_added(self):
        long = "휴학신청언제까지돼반딧불C+받은과목재수강12학점?" * 40
        for text in (long, "졸업조건\n휴학기간연장", "  앞뒤 빈칸은그대로  "):
            with self.subTest(text[:20]):
                self.assertEqual("".join(with_spaces(text).split()), "".join(text.split()))
        self.assertEqual(with_spaces("졸업조건\n휴학기간연장"), "졸업 조건\n휴학 기간 연장")


class SearchingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retrieval = build_regulations_retrieval([{
            "source": "제1조(별빛 휴학) 별지기의 휴학은 보름달이 뜨기 전에 신청한다.\n제2조(종이배 수료) 종이배를 다 접으면 수료한다.\n",
            "document_title": "가상 별빛 규정",
            "effective_date": date(2099, 5, 6),
            "source_url": None,
        }]).chat_retrieval

    def test_a_joined_question_finds_what_the_spaced_one_finds(self):
        for relaxed in (True, False):
            with self.subTest(relaxed=relaxed):
                spaced, joined = (
                    self.retrieval.build_result(question, "같은 대화", relaxed=relaxed)
                    for question in ("휴학 신청 언제까지 돼?", "휴학신청언제까지돼?")
                )
                self.assertEqual([citation["article_path"] for citation in joined["citations"]], ["제1조(별빛 휴학)"])
                self.assertEqual(joined, spaced)

    def test_the_text_read_from_a_photo_is_not_split_without_ai(self):
        # 서식의 이름만 찍힌 사진에 그 낱말이 든 조를 답으로 보이지 않는다. 질문이 적힌 첫 줄만 띄운다.
        for message, answered in (("이거 뭐야?\n휴학신청", False), ("휴학신청\n이거 뭐야?", True)):
            with self.subTest(message=message):
                self.assertEqual(self.retrieval.build_result(message, None)["answered"], answered)
        self.assertTrue(self.retrieval.build_result("이거 뭐야?\n휴학신청", None, relaxed=True)["answered"])  # AI는 조문을 읽고 가릴 수 있다.

    def test_a_new_student_is_searched_by_the_word_of_the_articles(self):
        # 「새내기」는 규정에 없는 말이다. 그대로 찾으면 신입생의 조가 뒤로 밀린다.
        retrieval = build_regulations_retrieval([{
            "source": "제1조(별지기 명부) 별지기는 등불 명부에 이름을 적는다.\n제2조(신입생 명부) 신입생은 입학하고 사흘 안에 별빛 명부에 이름과 좋아하는 별을 적는다.\n",
            "document_title": "가상 별빛 규정",
            "effective_date": date(2099, 5, 6),
            "source_url": None,
        }]).chat_retrieval
        for question in ("새내기 명부 어떻게 적어?", "새내기명부어떻게적어?"):
            with self.subTest(question):
                self.assertEqual(retrieval.build_result(question, None, relaxed=True)["citations"][0]["article_path"], "제2조(신입생 명부)")

    def test_a_search_that_is_skipped_has_no_text_to_split(self):
        self.assertFalse(self.retrieval.build_result(SKIP_SEARCH, None, relaxed=True)["answered"])


if __name__ == "__main__":
    unittest.main()

"""검색 후보를 답으로 쓸지 가리는 판정을 가상 규정으로 확인한다.

판정은 검색기가 낸 후보를 다시 읽어, 질문의 핵심 낱말이 본문에 모두 있는 조각만
남긴다. 여기서는 낱말 고르기, 조각 판정, 앱 응답을 차례로 본다. 모든 문장은 지어낸
것이고 서버는 띄우지 않는다.
"""

import unittest
from datetime import date
from fractions import Fraction
from time import perf_counter
from types import SimpleNamespace
from unicodedata import normalize
from unittest import mock

from api.demo_regulation import DOCUMENT_TITLE, EFFECTIVE_DATE, SOURCE
from api.regulation_app import (
    build_regulations_retrieval,
    create_regulation_app,
    create_regulations_app,
)
from api.tests.asgi_harness import call_app
from core.tests.retrieval_cases import (
    MAX_CHARS,
    Q_ARTICLE_12,
    Q_ARTICLE_12_2,
    Q_ARTICLE_112,
    Q_PARTICLE,
    Q_SPLIT_SECOND,
    Q_TIE,
    SPLIT_TITLE,
)

from app.services.chat_relevance import (
    MissedShare,
    SYNONYMS,
    asked_words,
    cleaned_search,
    core_words,
    asks_how_long_to_recover,
    counts_absences,
    drops_a_course,
    everyday_words,
    is_ai_candidate,
    is_supported,
    keep_season,
    keep_supported,
    names_tuition_aid,
    puts_off_graduation,
    search_query,
    share_missed,
    short_word_pairs,
    title_hints,
    weighs_the_cost,
    works_abroad,
)
from app.services.chat_stub import UNANSWERABLE_TEXT
from kumoh_rag_core.chunking import chunk_articles
from kumoh_rag_core.retrieval import BM25Retriever


CHAT = "/api/v1/chat"
LEAVE_QUESTION = "휴학은 몇 학기까지 할 수 있나요?"
GRADUATION_QUESTION = "졸업하려면 몇 학점을 이수해야 하나요?"
# 가상 규정에 없는 주제이거나 핵심 낱말이 모자라 보류해야 하는 질문 (이슈 #76)
HELD_QUESTIONS = (
    LEAVE_QUESTION,
    "휴학은 며칠 동안 할 수 있나요",
    "등록금은 언제까지 내나요",
    "졸업 학점은 몇 학점인가요?",
    "별빛 열람실 휴학",
    "누가 내주나요",
)
# 가상 구름 도서관 규정에서 계속 답해야 하는 질문과 인용할 조문
KEPT_DEMO_QUESTIONS = (
    ("달빛열람증을 누가 내주나요", "제3조(달빛 열람)", Q_PARTICLE),
    ("누가 달빛열람증을 내주나요", "제3조(달빛 열람)", Q_PARTICLE),
    ("달빛열람증은 누가 내주나요?", "제3조(달빛 열람)", Q_PARTICLE),
    ("달빛열람증 누가 내주는지 알려 주세요", "제3조(달빛 열람)", Q_PARTICLE),
    ("모래 시계", "제30조(모래 시계)", Q_TIE),
    (
        "보름날에 별빛 열람실은 언제까지 여나요",
        "제12조의2(별빛 열람 연장)",
        Q_ARTICLE_12_2,
    ),
    ("별빛열람실은 보름날에 언제까지 여나요", "제12조의2(별빛 열람 연장)", Q_ARTICLE_12_2),
    ("제12조", "제12조(별빛 열람)", Q_ARTICLE_12),
    ("제12조의2", "제12조의2(별빛 열람 연장)", Q_ARTICLE_12_2),
    ("제112조", "제112조(바람 열람)", Q_ARTICLE_112),
    ("무지개책은 며칠 동안 빌리나요", f"{SPLIT_TITLE} ②", Q_SPLIT_SECOND),
)

OBSERVATORY_BOOKING = "제1조(망원경 예약) 가상의 달무리 망원경은 사흘 전에 예약한다."
OBSERVATORY_MAP = "제2조(별지도 대여) 가상의 별지도는 이레 동안 빌린다."
OBSERVATORY_LATE = "제3조(관측 연장) 가상의 관측실은 그믐날에 새벽까지 연다."
WOODSHOP_PLANE = "제1조(대패 사용) 가상의 은여울 대패는 목공지기가 내어 준다."
OBSERVATORY = {
    "source": (
        "가상 달무리 천문대 규정\n\n"
        f"{OBSERVATORY_BOOKING}\n{OBSERVATORY_MAP}\n{OBSERVATORY_LATE}\n"
    ),
    "document_title": "가상 달무리 천문대 규정",
    "effective_date": date(2099, 3, 4),
    "source_url": "https://example.invalid/regulations/observatory",
}
WOODSHOP = {
    "source": f"가상 은여울 목공방 규정\n\n{WOODSHOP_PLANE}\n",
    "document_title": "가상 은여울 목공방 규정",
    "effective_date": date(2098, 11, 20),
    "source_url": "https://example.invalid/regulations/woodshop",
}
LANTERN_ARTICLE = "제1조(반딧불 등대) 가상의 반딧불등은 등대지기가 켠다."


def chunk(text, article_path, student_words=()):
    return SimpleNamespace(text=text, article_path=article_path, student_words=student_words)


def demo_chunks():
    return chunk_articles(SOURCE, max_chars=MAX_CHARS)


def create_demo_app():
    return create_regulation_app(
        SOURCE,
        document_title=DOCUMENT_TITLE,
        effective_date=EFFECTIVE_DATE,
        source_url=None,
        max_chars=MAX_CHARS,
    )


class CoreWordTests(unittest.TestCase):
    def test_particles_asking_words_and_article_numbers_are_left_out(self):
        cases = (
            (LEAVE_QUESTION, ("휴학", "학기")),
            ("달빛열람증을 누가 내주나요", ("달빛열람증",)),
            ("졸업 학점은 몇 학점인가요?", ("졸업", "학점")),
            ("등록금은 언제까지 내나요", ("등록금",)),
            ("가상의 달빛열람증", ("가상", "달빛열람증")),
            ("제1조 망원경", ("망원경",)),
            ("달빛열람증 누가 내주는지 알려 주세요", ("달빛열람증",)),
            ("어떤 서류가 필요해요?", ("서류",)),
            # 전각 글자와 대문자는 같은 글자로 본다.
            ("ＡＢ열람증", ("ab열람증",)),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(core_words(line), expected)

    def test_question_without_topic_word_has_no_core_words(self):
        for line in ("누가 내주나요", "제12조의2", "제12조는 무엇인가요", "몇 수 할", ""):
            with self.subTest(line=line):
                self.assertEqual(core_words(line), ())

    def test_particle_is_kept_when_only_one_letter_would_remain(self):
        # '학과'의 '과', '지도'의 '도'를 조사로 떼면 낱말이 사라진다.
        self.assertEqual(core_words("학과 지도"), ("학과", "지도"))
        # '예약하나요'는 어미 '하나요'를 떼고 '예약'을 남긴다 (이슈 #113).
        self.assertEqual(
            core_words("망원경은 며칠 전에 예약하나요"), ("망원경", "전에", "예약")
        )

    def test_repeated_word_is_listed_once(self):
        self.assertEqual(core_words("휴학은 휴학이 휴학"), ("휴학",))

    def test_predicate_endings_after_a_topic_are_removed(self):
        cases = (
            (GRADUATION_QUESTION, ("졸업", "학점", "이수")),
            ("휴학 신청은 언제까지 해야 하나요", ("휴학", "신청")),
            ("한 학기에 최대 몇 학점까지 수강신청할 수 있나요", ("학기", "최대", "학점", "수강신청")),
            ("조기졸업할 수 있나요?", ("조기졸업",)),
            ("복학은 언제 신청하나요", ("복학", "신청")),
            ("휴학이 승인되려면", ("휴학", "승인")),
            ("졸업하면 학위가 나오나요", ("졸업", "학위")),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(core_words(line), expected)

    def test_a_polite_ending_leaves_the_noun_it_was_attached_to(self):
        cases = (
            ("별빛 훈련을 몇 번 해야 졸업돼요?", ("별빛", "훈련", "졸업")),
            ("2097년에 입학했는데 유학생이에요", ("2097년", "입학", "유학생")),
            ("구름 시험을 네 번 놓치면 제적인가요?", ("구름", "시험", "놓치면", "제적")),
            ("달빛 강좌가 폐강될까요", ("달빛", "강좌", "폐강")),
            ("그러면 졸업되요?", ("그러면", "졸업")), ("별빛 시험이 면제될까", ("별빛", "시험", "면제")), ("이거 재수강이죠?", ("이거", "재수강")),
            ("저는 신입생이예요", ("저는", "신입생")), ("별빛 성적은 절대평가입니까", ("별빛", "성적", "절대평가")), ("저도 졸업생예요", ("저도", "졸업생")),
            ("별빛 결석이지요", ("별빛", "결석")), ("다음에 휴학하죠", ("다음", "휴학")), ("별빛 학기에 복학할까요", ("별빛", "학기", "복학")),
            ("여름에 휴학할까", ("여름", "휴학")), ("별빛 자퇴되죠", ("별빛", "자퇴")), ("가을에 복학해요", ("가을", "복학")),
            # 무엇을 묻는지 말해 주지 않는 말은 예전처럼 통째로 버린다.
            ("별빛 훈련은 어떻게 신청해요?", ("별빛", "훈련")), ("별빛 훈련은 뭐예요?", ("별빛", "훈련")), ("별빛 훈련이 필요해요?", ("별빛", "훈련")),
            ("별빛 훈련도 가능할까요?", ("별빛", "훈련")), ("별빛 훈련은 어떻게 해야돼요?", ("별빛", "훈련")), ("별빛 책이에요", ("별빛",)),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(core_words(line), expected)
        for noun in (
            "졸업", "조기졸업", "수료", "휴학", "복학", "자퇴", "제적", "퇴학", "유급", "전과", "편입", "재입학", "재수강", "학사경고", "결석", "공결", "유학생", "편입생",
            "휴학생", "복학생", "신입생", "졸업생", "복수전공", "부전공", "폐강", "환불", "면제", "유예", "상대평가", "절대평가",
        ):
            with self.subTest(noun=noun):
                self.assertEqual(core_words(f"별빛 {noun}인가요?"), ("별빛", noun))

    def test_ending_only_words_and_one_letter_stems_follow_old_rules(self):
        # 어미뿐인 낱말은 버린다.
        for line in ("해야 하나요", "되나요 있나요 없나요", "하려면 되면"):
            with self.subTest(line=line):
                self.assertEqual(core_words(line), ())
        # 한 글자만 남는 낱말은 그대로 두고 기존 규칙을 따른다.
        self.assertEqual(core_words("역할 분할"), ("역할", "분할"))


class SearchQueryTests(unittest.TestCase):
    def test_endings_are_not_passed_to_the_retriever(self):
        query = search_query(GRADUATION_QUESTION)

        self.assertEqual(query, "졸업 학점 이수 졸업학점 졸업몇 몇학점")
        for noise in ("하려면", "해야", "하나요", "나요", "려면", "?"):
            with self.subTest(noise=noise):
                self.assertNotIn(noise, query)

    def test_article_numbers_are_kept_for_number_priority(self):
        cases = (
            ("제12조", "제12조"),
            ("제12조의2", "제12조의2"),
            ("제12조는 무엇인가요", "제12조"),
            ("제1조 대패", "제1조 대패"),
            ("제３조 달빛열람증을 누가 내주나요", "제3조 달빛열람증"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(search_query(question), expected)

    def test_each_line_is_cleaned_alone_and_empty_lines_drop(self):
        self.assertEqual(
            search_query("어떤 서류가 필요해요?\n\n달빛열람증"), "서류\n달빛열람증"
        )
        for question in ("누가 내주나요", "", "\n"):
            with self.subTest(question=question):
                self.assertEqual(search_query(question), "")

    def test_cleaned_search_passes_the_cleaned_query_and_keeps_hits(self):
        queries = []
        hits = [object()]

        def search(query, *, title_hints, asked_words):
            queries.append((query, title_hints, asked_words))
            return hits

        self.assertIs(cleaned_search(search)(GRADUATION_QUESTION), hits)
        self.assertIs(cleaned_search(search)("졸업은 언제 하나요"), hits)
        self.assertEqual(queries, [
            ("졸업 학점 이수 졸업학점 졸업몇 몇학점", (), (("졸업", "학점", "이수"),)),
            ("졸업", ("시기", "기간"), (("졸업",),)),
        ])

    def test_giving_up_credits_is_searched_in_the_words_of_the_rule(self):
        # 규정은 받아 둔 학점을 포기하는 일을 「성적의 취소」라고 적는다. 전공을 포기하는 일은 규정도 「포기」라고 적는다.
        asked = []
        search = cleaned_search(lambda query, **options: asked.append((query, options["asked_words"])) or [])
        for question, words in (
            ("학점 포기 돼?", ("성적", "취소")), ("성적을 포기할 수 있어?", ("성적", "취소")), ("학점포기제 있어?", ("성적", "취소")),
            ("학점 포기 제도 있어?", ("성적", "취소", "제도")), ("필수 전공 학점 포기 돼?", ("필수", "전공", "성적", "취소")),
            ("복수전공 포기하면 학점은?", ("복수전공", "포기", "학점")), ("부전공 학점 포기 돼?", ("부전공", "학점", "포기")), ("학점 포기도 돼?", ("성적", "취소")),
        ):
            with self.subTest(question=question):
                search(question)
                query, lines = asked.pop()
                self.assertEqual((query, lines[0]), (" ".join(words), words))
        search("학점 포기 돼?\n복수전공 학점 포기 돼?")  # 줄마다 따로 본다.
        self.assertEqual(asked.pop()[0], "성적 취소\n복수전공 학점 포기")

    def test_changing_a_major_is_searched_as_the_rule_calls_it(self):
        # 「전공 변경」으로 찾으면 대학원생의 전공변경과 수업시간표의 변경을 적은 조가 앞에 서서, 학부생에게 대학원의 규칙을 답했다.
        asked = []
        search = cleaned_search(lambda query, **more: asked.append(query) or [])
        for question, words in (
            ("전공 변경 신청 언제야?", "전과 신청"), ("전공을 변경하면 학점은?", "전과 학점"), ("학과 변경 신청 돼?", "전과 신청"),
            ("대학원생인데 전공 변경 신청 돼?", "전공 변경 신청"), ("복수전공 변경 신청 돼?", "복수전공 변경 신청"), ("전공 과목 변경 신청 돼?", "전공 과목 변경 신청"),
        ):
            with self.subTest(question=question):
                search(question)
                found = asked.pop().split()
                self.assertLessEqual(set(words.split()), set(found))
                self.assertEqual("전과" in found, "전과" in words)
                self.assertEqual("변경" in found, "변경" in words)
        # 「바꾸다」는 그대로 두고 「전과」를 보탠다. 조마다 적어 둔 학생의 말이 「학과 바꾸기」라고 적혀 있다.
        search("학과를 바꾸고 싶은데 몇 학년부터 돼요?")
        self.assertLessEqual({"학과", "바꾸고", "전과"}, set(asked.pop().split()))

    def test_skipping_class_is_searched_as_absence(self):
        # 글자대로 「휴강」으로 찾으면 교수가 수업을 쉬는 조가 붙어, AI가 그 한도를 학생의 결석 한도처럼 답했다.
        asked = []
        search = cleaned_search(lambda query, **more: asked.append(query) or [])
        for question, words in (
            ("자체휴강 몇 번까지 가능?", "결석"), ("자체 휴강하면 F야?", "결석"), ("자체공강 했어", "결석"),
            ("수업 땡땡이치면 어떻게 돼?", "수업 결석"), ("휴강 몇 번까지 가능?", "휴강"),
        ):
            with self.subTest(question):
                search(question)
                found = asked.pop().split()
                for word in words.split():
                    self.assertIn(word, found)
                self.assertEqual("휴강" in found, words == "휴강")
        absence = SimpleNamespace(text="결석한 날은 세 번까지 별빛으로 채운다.", article_path="제7조(별빛 결석)", student_words=())
        closed = SimpleNamespace(text="교수가 휴강하면 별빛으로 보충한다.", article_path="제8조(별빛 휴강)", student_words=())
        self.assertTrue(is_ai_candidate("자체휴강 몇 번까지 가능?", absence))
        self.assertFalse(is_ai_candidate("자체휴강 몇 번까지 가능?", closed))

    def test_everyday_wording_is_searched_in_the_words_of_the_rule(self):
        for question, word in (
            ("이번 학기는 그냥 쉬고 싶은데 뭐 내야 해?", "휴학"), ("1년 쉬고 학교로 돌아가려는데 언제까지 신청해?", "복학"),
            ("과를 바꾸려면 몇 학년이어야 해?", "전과"), ("학교 그만두려면 어디에 뭘 내?", "퇴학"), ("성적이 몇 번 나쁘면 잘려?", "제적"), ("학교에서 잘렸는데 다시 들어가고 싶어", "제적"),
            ("성적표 뽑는 데 돈 들어?", "수수료"), ("석사는 몇 년 안에 마쳐야 해?", "재학연한"), ("전공을 하나 더 하고 싶어", "복수전공"),
            ("다전공 하면 몇 학점 들어?", "복수전공"), ("제2전공 신청 언제야?", "복수전공"), ("이중 전공 할 수 있어?", "복수전공"),
            ("학비를 나눠서 낼 수 있어?", "분할"), ("21학점 듣고 싶어", "이수학점"), ("다음 학기에 19학점 넣어도 돼?", "학기당"), ("이번 학기 19학점인데 전공 하나 더 들을 수 있어?", "학기당"), ("취업 때문에 졸업을 한 학기 미루고 싶어", "유예"),
            ("과 바꿀까요?", "전과"), ("학점이 이상해요", "정정"), ("점수가 잘못 나온 것 같아요", "정정"),
            ("대학원 그만두고 싶어", "자퇴"), ("학교 이제 그만두려고요", "자퇴"), ("자퇴했는데 다시 들어갈 수 있어?", "재입학"),
            *((question, "재입학") for question in (
                "F 받고 제적됐는데 다시 공부할 수 있어?", "제적되면 다시 못 다녀?", "제적되면 다시 공부 못 해?", "퇴학당했는데 다시 공부하고 싶어", "자퇴했는데 다시 공부해도 돼?", "학고로 잘렸는데 다시 학교에서 공부하고 싶어요",
                "학고로 짤렸는데 다시 공부할래", "학교에서 쫓겨났는데 다시 공부할 수 있어?", "재수강하다가 제적됐는데 다시 공부할 수 있어?", "미복학으로 제적당했는데 돌아갈 수 있나요?", "제적당한 학교로 돌아올 수 있어?",
            )),
            ("학교에서 잘렸는데 다시 다니고 싶어", "재입학"), ("박사는 언제까지 마쳐야 해?", "재학연한"), ("박사인데 언제까지 마쳐야 되나요", "재학연한"), ("석사과정생인데 늦어도 언제까지 졸업해야 해?", "재학연한"), ("석사 5학기째인데 논문이 안 끝날 것 같아요. 대학원은 몇 년 안에 마쳐야 하나요?", "재학연한"), ("초과학기인데 성적 나쁘면 잘려?", "제적"), ("학교 최대 몇 년 다닐 수 있어?", "재학연한"),
            ("입원해서 학교 2주 쉬었는데 어떡해?", "공결"), ("학교 며칠 못 가면 F야?", "결석"), ("2주동안 수업 못 나갔는데 괜찮아?", "공결"), ("작년에 며칠 다니다 이번 학기는 쉬고 싶어", "휴학"),
            ("이번 학기 쉬는데 동아리는 해도 돼?", "휴학"), ("육아 때문에 학교 쉬는데 뭐 내야 해?", "휴학"), ("지금 쉬고 있는데 계절 들을 수 있나요", "휴학"),
            ("졸업 못 하고 9년 넘게 다니면 어떻게 돼?", "재학연한"), ("성적이 계속 나쁘면 학교에서 내보내?", "제적"), ("학교에서 내보내는 경우가 뭐야?", "제적"),
            ("학위를 두 개 받고 싶어", "복수전공"), ("재수강이 많은데 전공 두 개 할 수 있어?", "복수전공"), ("전공 두 개 하면 시간이 모자랄까?", "복수전공"), ("다른 학과 전공도 같이 하고 싶은데 언제부터 돼?", "복수전공"),
            ("귀가 잘 안 들려서 수업이 힘들어", "장애학생"), ("눈이 안 보이는데 시험은 어떻게 봐?", "장애학생"),
            ("전공 바꿀 수 있어?", "전과"), ("전공을 변경하고 싶어요", "전과"), ("학과 변경은 언제 해?", "전과"), ("달빛공학과로 옮기고 싶어", "전과"),
            ("유학생인데 학기 중에 본국으로 돌아가야 해요", "휴학"), ("군대 갔다 왔는데 휴학 더 할 수 있어?", "휴학연장"),
            ("질병휴학 1년 했는데 더 할 수 있어?", "휴학기간"), ("군휴학 연장할 수 있어?", "휴학기간"), ("전역이 늦어져서 휴학 연장해야 하는데", "휴학기간"), ("전역 날짜도 같이 밀렸는데 휴학 늘려 줘?", "휴학기간"),
            ("전역했는데 휴학 한 학기 더 돼?", "휴학연장"), ("휴학 중인데 다음 학기도 휴학하고 싶어", "휴학연장"),
            ("군대에서 돌아왔는데 학교는 언제부터 다녀?", "복학"),
            ("눈이 쏟아지는데 오늘 학교 안 열겠지?", "휴업일"), ("태풍이 오면 학교 문 닫아?", "휴업일"), ("장애학생인데 일곱 학기를 쉬었고 또 쉬어야 해요", "휴학기간"), ("휴학 중인데 과도 같이 바꾸고 싶어", "전과"),
            ("전선으로 찍힌 과목을 일선으로 바꾸고 싶어", "이수구분"), ("교양선택으로 잘못 찍혔어요", "이수구분"), ("방학에 회사 가서 일 배우고 학점도 받을 수 있어?", "현장실습"),
            ("학부로 들어왔는데 전공은 언제 정해?", "배정"), ("전공 고르는 신청서는 누구한테 내?", "배정"), ("저희는 과를 언제쯤 정하게 되나요?", "배정"), ("학과는 언제 골라?", "배정"),
            ("할머니가 돌아가셔서 학교에 못 갔어", "공결"), ("반려견 장례 때문에 학교 못 갔는데 봐줘?", "공결"), ("늦잠 자서 수업 못 들어갔어", "결석"),
            ("사촌 형 결혼식이라 수업 빠져야 하는데 어떻게 해?", "공결"), ("동생 졸업식 가느라 빠졌는데 인정돼?", "공결"),
            # 몇 번 빠졌는지 말한 질문
            ("전공 세 번 쨌는데 기말 볼 수 있어?", "F등급"), ("세 번 빠졌는데 전과목 F야?", "F등급"), ("수업 다섯 번 빠졌는데 기말 보게 해 줘? 수강 취소는 돼?", "F등급"), ("휴학생인데 계절학기 결석 세 번 하면 F야?", "F등급"), ("수업 다섯 번 날려 먹었어", "F등급"), ("늦잠으로 모두 세 번을 빠졌어요", "F등급"), ("이번 학기에 총 8번 결석했어요", "출석"), ("요새 두 번 연속으로 안 나갔어", "F등급"),
            ("두 번 연달아 못 들어갔는데 괜찮아?", "F등급"), ("자체휴강 세 번 했는데 괜찮아?", "F등급"), ("빠진 게 벌써 일곱 번이야", "F등급"), ("세 번째 결석인데 괜찮아?", "F등급"), ("네 번째 빠졌는데 어떡해?", "F등급"), ("수업 세 번이 다 날아갔어", "F등급"), ("강의 두 번 날렸어", "F등급"), ("1교시 두 번 날렸어", "F등급"),
            *((f"수업 {count} 빠졌어", "F등급") for count in ("한 번", "한두 번", "서너 번", "3회", "세 차례", "네 번이나", "세 번쯤", "한 번만", "두 번을")), ("세 번 수업을 빠졌어", "F등급"), ("두 번 수업에 못 갔어", "F등급"),
            ("수업을 두 번 못 들었어", "F등급"), ("결강 3번이면 F야?", "F등급"), ("수업 세 번 째면 F야?", "F등급"), ("대여섯 번 빼먹었어", "F등급"), ("여덟 번 빠지면?", "F등급"), ("아홉 번 빠지면?", "F등급"), ("열 번 빠지면?", "F등급"),
            # 둘째가 태어난 학생의 육아휴학
            ("쌍둥이 낳으면 육아휴학 두 배로 돼?", "휴학기간"), ("작은애 낳고 또 쉴 수 있어?", "휴학기간"), ("연년생인데 육휴 몇 학기야?", "휴학기간"), ("두 아이 육아휴학 합쳐서 몇 학기야?", "휴학기간"), ("육아휴학은 애 한 명당 몇 학기야?", "휴학기간"),
            ("육아휴학이 아이 수만큼 늘어나?", "휴학기간"),
            ("큰애 키우느라 쉬었는데 막내 때문에 또 쉴 수 있어?", "휴학기간"), ("아기가 하나 더 생겨서 쉬면서 키우고 싶어", "휴학기간"), ("아이가 네 명인데 육아휴학 돼?", "휴학기간"), ("육아휴학은 아이별로 신청해?", "휴학기간"), ("육아휴학은 자녀별로 줘?", "휴학기간"),
            *((f"{who} 키우느라 쉬고 싶어", "휴학기간") for who in ("셋째", "막내", "연년생", "큰아이", "작은아이", "두 아이", "아이 둘", "아기 셋", "애 둘", "자녀 둘", "아이 3명", "아이 하나 더", "아이가 또 태어나서")),
            *((f"둘째 {how} 쉬고 싶어", "휴학기간") for how in ("임신해서", "출산하고", "키울 때")), ("둘째 육휴 돼?", "휴학기간"),
            *((f"육아휴학 {how}", "휴학기간") for how in ("또 돼?", "다시 1년 돼?", "더 돼?", "새로 돼?", "따로 돼?", "이어서 돼?", "나눠서 돼?", "몇 년 돼?", "몇 학기 돼?", "최대 언제까지야?", "얼마나 돼?",
                                                    "연장돼?", "늘리고 싶어", "늘려 줘?", "늘릴 수 있어?", "끝나면 심의 받아?", "하려면 위원회에 나가?")),
            ("육휴 몇 학기야?", "휴학기간"), ("임신휴학 더 돼?", "휴학기간"), ("출산휴학 더 돼?", "휴학기간"),
            ("재활이 길어져서 또 휴학해야 해", "휴학기간"), ("치료가 생각보다 오래 걸려서 계속 휴학하고 싶어", "휴학기간"), ("수술해서 휴학 더 해야 해", "휴학기간"), ("항암 때문에 휴학 연장해야 해", "휴학기간"),
            *((f"{why} 휴학 더 하려면 심의 받아야 해?", "휴학기간") for why in ("아프면", "아파서", "아픈데", "다쳐서", "다친 학생도", "부상 때문에", "우울증으로", "병원 다니느라", "입원해서")), ("아파서 휴학 연장하는데 위원회에 나가야 해?", "휴학기간"),
            # 복무 기간이 늘어난 학생
            *((f"{longer} 휴학도 늘려야 해?", word) for longer in ("복무 기간이 늘어났는데", "복무 기간이 두 달 늘었는데", "복무 일수가 길어져서", "복무 날짜가 길어졌는데", "복무가 길어져서", "복무기간 늘어서") for word in ("휴학기간", "휴학연장")),
            ("복무 기간이 늘어서 더 쉬어야 해", "휴학연장"), ("복무 기간이 늘었는데 더 쉴 수 있어?", "휴학연장"),
            # 회사에서 일하고 받는 학점
            ("공장에서 넉 달 일하고 학점 받을 수 있어?", "현장실습"), ("스타트업에서 개발자로 석 달 일하면 학점 인정돼?", "현장실습"), ("연구소에서 실습하면 학점 줘?", "현장실습"), ("방학에 인턴 하면 학점 줘?", "현장실습"),
            ("기업에 출근해서 학점 채울 수 있어?", "현장실습"), ("알바 말고 회사 들어가서 한 학기 일하면 학점 돼?", "현장실습"), ("업체에서 두 달 근무하면 학점 쳐줘?", "현장실습"), ("인턴 학점 졸업학점에 들어가?", "현장실습"),
            ("졸업까지 6학점 남았는데 회사에서 근무하는 걸로 채워도 돼?", "현장실습"), ("회사에서 일하는데 휴학은 싫고 그걸로 학점 채워도 돼?", "현장실습"), ("회사에서 일하는데 휴학은 싫고 그것으로 학점 채워도 돼?", "현장실습"),
            ("계절학기 말고 회사에서 일하면 학점 줘?", "현장실습"), ("회사에서 일하는데 학점 받을 수 있어?", "현장실습"), ("회사에서 일하면 학점 이수한 걸로 쳐 줘?", "현장실습"),
            ("지금 휴학 중인데 회사에서 일하면 학점 이수로 쳐 줘?", "현장실습"), ("시간이 남아 있는데 회사에서 일하면 학점 이수로 쳐 줘?", "현장실습"),
            # 등록금을 내지 않은 학생에게 생기는 일
            ("등록금 안 내면 수강 취소돼?", "제적"), ("등록금을 못 냈는데 어떻게 돼?", "제적"), ("등록금 끝까지 안 낼 거야", "제적"), ("등록금 안 내고 버티면 어떻게 돼?", "제적"), ("등록금을 이번 달에 못 내게 됐어", "제적"),
            ("등록금 미납하면 어떻게 돼?", "제적"), ("등록금이 밀렸어", "제적"), ("등록금 밀리면 어떻게 돼?", "제적"), ("등록금이 밀려 있어", "제적"), ("학비 안 내면 어떻게 돼?", "제적"), ("수업료 못 내면 어떻게 돼?", "제적"),
            ("등록금 납부 기간 놓쳤어", "제적"), ("등록금 기한을 놓치면?", "제적"), ("등록금 날짜 지났는데 어떡해?", "제적"), ("등록금 마감이 지나면?", "제적"), ("등록금 기한을 넘겼어", "제적"), ("등록금 기한 넘기면?", "제적"),
            ("등록금 안 내면 자동휴학이야?", "제적"), ("등록금 안 내면 자동 휴학이야?", "제적"), ("등록금 안 내면 자동으로 휴학돼?", "제적"),
            # 8월에 하는 졸업
            ("2월에 졸업 못 하면 8월에라도 돼?", "후기졸업"), ("팔월에 졸업하고 싶어", "후기졸업"), ("이번 여름엔 졸업시켜 줘?", "후기졸업"), ("8월에 학위 나와?", "후기졸업"),
            ("전공은 몇 학년 때 골라요?", "배정"),  ("과는 몇 학기에 정해?", "배정"),
            ("일반휴학 더 하려면 어떻게 해?", "휴학연장"), ("일반 휴학을 한 학기 더 할 수 있어?", "휴학연장"),
            ("과 바꾸면 들은 과목 다 인정돼?", "그대로"), ("전과하면 따 놓은 학점 날아가?", "그대로"), ("전공 옮기면 들었던 수업은 어떻게 돼?", "그대로"),
        ):
            with self.subTest(question=question):
                self.assertIn(word, everyday_words(question))
                self.assertIn(word, search_query(question).split())
        self.assertEqual(everyday_words("휴학하고 1년 쉬었어"), ())  # 이미 있는 낱말은 더하지 않는다.
        self.assertEqual(everyday_words("복무 기간이 석 달 늘었는데 휴학 연장하려면 뭘 내?"), ())  # 연장이라고 적었으면 그 조를 찾는다. 낱말을 더하면 낼 것을 적은 조가 밀렸다.
        self.assertEqual(search_query("한 학기 쉬어도 돼?\n고맙습니다").splitlines()[1], "고맙습니다")  # 줄마다 따로 본다.

    def test_more_leave_for_illness_or_service_finds_how_long_the_leave_lasts(self):
        for question in ("수술하고 한 학기 쉬었는데 계속 이럴 것 같아", "수술해서 더 쉬고 싶어", "수술해서 또 쉬고 싶어", *(f"{why} 휴학 연장해야 해" for why in ("치료가 길어져서", "치료를 더 받느라", "치료를 계속 받느라", "치료가 오래 걸려서", "전역이 미뤄져서", "전역이 연기돼서", "군입대 휴학인데"))):
            with self.subTest(question=question):
                self.assertIn("휴학기간", everyday_words(question))
        for question in ("수술하면 휴학하라고 하더라", "수술했더니 휴학하래", "수술 또는 입원하면 휴학돼?", "수술 또한 휴학 사유야?", *(f"군휴학 {after} 휴학 더 할 수 있어?" for after in ("끝나고", "마치고", "마쳤는데", "다녀와서", "갔다 와서"))):
            with self.subTest(question=question):
                self.assertNotIn("휴학기간", everyday_words(question))

    def test_a_student_still_in_service_who_is_told_to_return_finds_how_long_the_leave_lasts(self):
        for question in ("아직 군대에 있는데 학교에서 복학하래요", "군인인데 복학하라고 해요", "군 생활 하는데 복학 신청하라고 연락 왔어요", "군복무인데 복학 안 하면 제적이래요", "사회복무 중인데 휴학 기간 끝났대요", "이병인데 휴학이 만료됐대요",
                         "일병이라 휴학 연장해야 해요?", "병장인데 휴학이 끝났대요", "병장이라 휴학 끝났대요", "전역이 내년인데 복학하래요", "전역이 석 달 남았는데 복학하래요"):
            with self.subTest(question=question):
                self.assertIn("휴학기간", everyday_words(question))
        for question in ("복무 기간이 늘어서 계절학기 듣고 쉬려고요", "복무 기간이 늘었어", "아프면 심의 받아야 해?", "군대에 있는데 계절학기 들으려면 복학하래요", "군대에 있는데 장학금 받으려면 복학하래요", "중이병인데 복학하래요", "군인턴인데 복학하래요", "군 생활 하는데 복학 신청은 언제 해요?", "휴학 끝났대요",
                         *(f"군 생활 {after} 복학하래요" for after in ("마치고", "마치면", "끝나고", "끝나면", "다녀왔는데", "갔다 왔는데", "하다 전역하고", "하다 전역하면", "하다 전역했는데", "하다 전역 후에", "하다 제대했는데"))):
            with self.subTest(question=question):
                self.assertNotIn("휴학기간", everyday_words(question))

    def test_the_short_name_of_the_undeclared_school_brings_its_own_article(self):
        # 자율전공학부의 전공 배정은 따로 정한다고 적은 조가 있다.
        for how in ("전공을 언제 고르나요?", "전공을 언제 고를 수 있어요?", "전공을 어떻게 골라요?", "전공을 언제 정하나요?", "전공은 언제 정해요?", "전공을 언제 정할 수 있어요?", "전공은 언제 배정받아요?", "전공은 언제 선택해요?",
                    "전공을 몇 지망까지 써요?", "전공 1지망 떨어지면 어떡해요?", "원하는 과 못 가면 어떡해요?", "원하는 과로 갈 수 있어요?", "떨어지면 남는 과로 보내요?"):
            with self.subTest(how=how):
                self.assertIn("자율전공학부", everyday_words(f"자전인데 {how}"))
        for question in (
            "지구 자전을 배우는 전공 있어?", "자전거 타는 과 갈 수 있어?", "자전적 소설 쓰는 과 골라 줘", "자전축 배우는 과 골라 줘", "자전주기 배우는 과 골라 줘", "자전운동 배우는 과 골라 줘", "달이 자전하는 것을 배우는 과 골라 줘", "수강자전원 전공 골라 줘",
            *(f"자전인데 {other} 전공을 골라도 돼?" for other in ("과목 말고", "수업 듣고", "강의 듣고", "복수", "복전", "부전", "융합", "연계", "전과하고", "과를 옮기고")),
        ):
            with self.subTest(question=question):
                self.assertNotIn("자율전공학부", everyday_words(question))

    def test_a_stray_word_about_something_else_does_not_hide_the_wording(self):
        # 규칙을 끄는 낱말(교수님, 장학금, 졸업, 논문)이 질문에 함께 있어도, 바로 그 일이 아니면 알아듣는다.
        for question, word in (
            ("교수님이 너무 힘들게 해서 이번 학기는 그냥 쉬고 싶어요", "휴학"), ("독감이라 수업 3일 빠졌는데 교수님께 진단서 드리면 되나요?", "공결"), ("방학 끝나고 비행기가 늦어서 수업 이틀 빠졌는데 어떻게 돼요?", "공결"),
            ("기숙사에 살다가 아파서 수업 이틀 못 갔어요", "공결"), ("장학금도 끊기고 학교에서 잘리는 건 언제예요?", "제적"), ("졸업까지 얼마 안 남아서 21학점 듣고 싶은데 돼?", "학기당"), ("교양이 모자라서 이번에 20학점 들어도 돼?", "학기당"),
            ("수업은 다 들었는데 논문이 남았어요. 박사는 몇 년 안에 끝내야 해요?", "재학연한"), ("신청은 했는데 논문이 안 끝나요. 석사는 언제까지 마쳐야 해요?", "재학연한"), ("토익 점수는 있고 학교 성적표를 떼야 하는데 얼마야?", "수수료"),
        ):
            with self.subTest(question=question):
                self.assertIn(word, everyday_words(question))

    def test_the_same_letters_about_something_else_add_no_word(self):
        for question in (
            "이번 학기 쉬운 과목 추천해줘", "학교 쉬는 시간은 몇 분이야?", "교수님이 이번 학기에 자주 쉬시는데 보강해?", "학교에서 쉴 수 있는 곳 어디야?", "학교에 쉬는데 있어?", "학교에서 쉬는 데 알려줘",
            "계절학기 쉬는 요일 있어?", "계절수업 이틀 쉬면 F야?",
            # 휴학하지 않고 이어서 다녔다는 말
            "쉬지 않고 10학기째 다니는 중인데 졸업돼?", "이번 학기도 쉬지 말고 다닐까?", "한 학기도 쉬지도 못하고 다녔는데 졸업돼?", "한 번도 안 쉬고 8학기 다녔는데 장학금 돼?",
            "한 번도 쉰 적 없이 8학기 다녔는데 등록금 더 내?", "한 학기도 쉬어 본 적이 없어요. 복수전공 언제까지 신청해?", "쉬었던 적이 한 번도 없는 4학년인데 전과 돼?",
            "할머니가 돌아가셔서 학교 근처에 있어", "정원이 차서 수업 못 들었는데 증원 돼?", "등록금을 못 내서 수업 못 들었어", "준비하느라 신청 못 했어", "교수님 때문에 수업 빠졌어",
            "교환학생 갔다가 학교로 돌아오면 학점 인정돼?", "과목 바꾸고 싶어", "복수전공 과 바꿀 수 있어?",
            "수강신청에서 인원이 넘쳐 잘리면 어떡해?", "성적이 떨어져서 장학금 잘렸어", "이번 학기는 하루도 못 쉬었어",
            "어학연수는 몇 학기까지 다녀올 수 있어?", "학교 근로 그만두고 싶어", "성적표 받으려면 얼마나 걸려?", "졸업식이 미뤄졌어?",
            "복전 과 바꾸고 싶은데 어떻게 해?", "부전공을 다른 과로 바꾸고 싶어", "평점은 소수 셋째 자리에서 잘려?",
            "이번 학기에 전과했는데 다시 전 학과로 돌아갈 수 있어?", "할머니가 돌아가실 것 같은데 학교에 못 가", "방학에 본국으로 돌아가도 학교 메일 써도 돼?", "대학원생인데 전공 바꾸고 싶어", "전공 과목 바꾸고 싶어",
            "전공 바꿀 때 편입학으로 가려는데 누가 결정해?", "전공 변경으로 이수구분 바꾸려고 하는데 언제까지야?", "군대 때문에 휴학 더 할 수 있어?", "1학년은 학교 못 쉬어?", "학교는 1학년도 못 쉬나요?",
            "전과정에서 받은 성적은 어떻게 봐?", "수업 과목을 언제 정해?", "일반휴학 또는 질병휴학은 언제 신청해?", "복수전공을 바꾸면 들은 과목이 인정돼?",
            "전선으로 인정받을 수 있어?", "전공 과목 고르는 거 도와줘", "복수전공 정하는 기준이 뭐야?", "대학원 전공은 어떻게 정해?", "전공 고르는데 들을 만한 과목 추천해 줘", "취업한 회사에서 일하는데 학점 받을 수 있어?", "회사에서 등록금 내 주면 학점 제한 있어?", "회사 일 때문에 학점을 덜 들었어", "회사에서 일하다 보니 학점을 못 채웠어", "회사 일로 학점이 모자란데 어떡해?", "회사에서 일하는데 학점이 부족해", "치료 때문에 시험 시간 더 받을 수 있어?",
            "전공 두 개 신청했는데 하나가 폐강됐어", "전공 두 개 신청했는데 시간표가 겹쳐", "전공 하나 더 신청하고 싶은데 여석이 없어", "부전공은 21학점 들어야 해?", "부전공 21학점만 채우면 돼?", "전공 24학점 들어야 해?", "전공 배정에서 잘렸어",
            "2학년 때가 쉬울까 3학년 때가 쉬울까?", "학교 사이트가 안 돌아가요", "전공 두 개 재수강하고 싶어", "전공 두 개가 폐강됐는데 다른 거 넣어도 돼?",
            "신청 언제까지예요? 지금 기계공학과 다니고 있습니다", "등록금 언제까지 내야 학교 다닐 수 있어?", "토익 성적표 얼마 이상 내야 돼?",
            "교수님이 하루 쉬셔서 수업이 없었어", "장학금은 몇 학기까지 다녀도 나와?", "서류 발급 언제까지야 등록금 얼마야?",
            "장학금 서류 떼야 하는데 얼마나 받을 수 있어?", "수업 듣다 나갔다가 다시 들어오면 돼?", "동아리에서 잘렸는데 다시 들어갈 수 있어?",
            "졸업 논문 제출 미룰 수 있어?", "학점은 몇 점 이상이어야 해?", "18학점 넘게 듣고 싶어", "120학점 들었어", "대학원은 24학점 들으면 돼?", "교양 20학점 넘으면 어떻게 돼?",
            # 제적되지 않으려고 공부하거나, 그만두고 다른 곳에서 공부하거나, 학교에서 잘린 것이 아닌 말.
            "제적 안 당하려면 다시 공부해야 해?", "제적될 것 같은데 공부하면 괜찮아져?", "제적을 피하려면 다시 공부해야 해?", "제적되면 기숙사로 못 돌아가?", "다시 공부하고 싶어", "학교로 돌아올 수 있어?",
            *(f"자퇴하고 {plan} 다시 공부할 건데 뭐 내야 돼?" for plan in ("수능", "반수하려고", "재수하려고", "편입하려고", "다른 대학에서")),
            *(f"{place} 잘렸는데 다시 공부하고 싶어" for place in ("알바", "회사에서", "직장에서")),
            # 학교가 아니라 다른 일을 마치는 때, 넘게 신청되어 지워지는 과목, 제적이 아닌 「잘리다」.
            "학교 강의평가 언제까지 끝내야 해?", "학교 복학 절차 언제까지 끝내야 해?", "대학원 선수과목 언제까지 마쳐야 해?", "재수강 몇 년 안에 마쳐야 돼?",
            "20학점 신청했는데 초과된 과목은 어떻게 돼?", "21학점 신청하면 초과된 건 자동으로 빠져?", "19학점 신청됐는데 하나 삭제되나요?", "타대학에서 21학점 들으면 다 받아 줘?",
            "전과 잘렸는데 다시 지원할 수 있어?", "정원 초과되면 잘려?", "수강 인원이 넘으면 과목 잘려?",
            # 횟수로 정해지거나 수업이 아닌 일에 빠진 횟수
            "생리 때문에 두 번 빠졌어", "지각 세 번이면 한 번 빠진 거야?", "세 번 빠지면 공결 못 써?", "두 번 빠졌는데 병결 처리돼?", "네 번 빠졌는데 출석으로 인정돼?", "예비군 때문에 두 번 빠졌어", "민방위로 한 번 빠졌어",
            "두 번 빠지면 점수 얼마야?", "수업 한 번 빠지면 몇 점이야?", "한 번 빠지면 감점이야?", "두 번 빠지면 얼마나 깎여?", "친구가 네 번 빠져서 대신 대답했어", "네 번 빠진 친구 대리로 갔어", "안 빠졌는데 전산에 세 번 빠진 걸로 찍혔어",
            *(f"{matter} 두 번 빠졌어" for matter in ("시험 한", "시험을 한", "시험", "쪽지고사", "중간", "기말", "퀴즈", "과제", "상담", "스터디 모임", "학과 행사", "특강", "졸업 발표회", "면접", "봉사", "소방 훈련", "안전교육", "축제 연습", "회의", "동아리", "엠티", "오티", "장학생 명단에서")),
            "두 번째 시험을 못 봤어", "기회를 두 번 날렸어", "기말을 통째로 빠졌어요. 한 번 더 볼 수 있어요?",
            # 결석은 사정으로만 말한 질문
            "세 번 결석했어요. 휴학할 수 있어요?",
            *(f"세 번 결석했는데 {asked}?" for asked in ("휴학할 수 있어", "복학 신청돼", "자퇴하면 돼", "재수강해야 해", "수강취소돼", "수강 신청돼", "수강 변경돼", "수강 포기돼", "수강 정정돼", "수강 철회돼", "드롭돼", "드랍돼", "전과돼", "장학금 못 받아", "계절학기 돼")),
            # 아이가 둘인 학생이 다른 일을 물은 질문
            "둘째 출산으로 쉬었는데 공결은?", "둘째 육아로 쉬면 결석이야?", "둘째 출산으로 쉬면 출석은?", "둘째 육아로 쉬면 등록금은?", "둘째 육아로 쉬면 장학금은?", "둘째 육아로 휴학했는데 복학은 언제 해?", "동생이 둘째인데 휴학했어", "육아휴학 서류 뭐야?", "육아휴학 또 하면 장학금은?", "육아휴학 다시 하면 등록금은?", "육아휴학 얼마 뒤에 복학해?",
            # 회사에서 일했지만 현장실습이 아닌 일
            *(f"회사에서 {works} 계절학기 몇 학점까지 돼?" for works in ("일하면서", "일하고 있는데", "일하고 있으면서", "근무하는데", "근무 중인데", "출근하는데", "실습하는데", "실습 중인데", "인턴하는데")), "회사 인턴인데 계절학기 몇 학점까지 돼?",
            *(f"회사에서 일하는데 {asked}?" for asked in (
                "계절학기 몇 학점까지 돼", "졸업하려면 몇 학점이야", "졸업요건 학점 몇이야", "복수전공 몇 학점이야", "부전공 몇 학점이야", "복전 몇 학점이야", "융합전공 몇 학점이야", "연계전공 몇 학점이야",
                "편입하면 학점 인정돼", "전입생 학점 인정돼", "군대 학점 돼", "어학연수 학점 돼", "교환학생 학점 돼", "학점교류 돼", "특별시험 학점 돼", "수료 학점 몇이야", "시간제 학점 몇이야", "휴학하면 학점 어떻게 돼",
                "한 학기에 몇 학점까지 들을 수 있어", "최소 몇 학점 들어야 해", "몇 학점까지 신청돼", "몇 학점 수강해", "몇 학점 이수해", "몇 학점 필요해",
            )),
            "회사에서 7년 일하다 입학했는데 학점 인정돼?", "회사에서 일한 경력으로 학점 받을 수 있어?", "공장에서 3년 일하다 왔는데 학점으로 쳐 줘?", "취직한 회사에서 일하면 학점 돼?", "입사한 회사에서 일하면 학점 돼?", "재직 중인 회사에서 일하면 학점 돼?", "회사에서 일하기 때문에 학점을 못 들어",
            "회사에서 일하는데 학점이 모자라", "회사에서 일하면 등록금은 학점마다 얼마야?", "입학하기 전에 회사에서 일하면 학점 돼?", "공장에서 일하고 왔는데 학점으로 쳐 줘?", "회사에서 일하는데 대학원 학점 돼?", "회사에서 일하는 석사인데 학점 돼?", "회사에서 일하는 박사인데 학점 돼?", "제가 차린 회사에서 일하면 학점 돼?", "회사에서 일하면 창업 학점 돼?", "외국 회사에서 일하면 학점 줘?",
            "인턴 하면 장학금 학점 기준은?", "회사에서 알바로 일해도 학점 돼?", "회사 일반선택 학점 돼?",
            # 등록금을 내지 못한 것이 신입생의 일이거나 다른 일의 사정인 질문
            "합격했는데 등록금 못 냈어", "신입생인데 등록금 안 내면?", "입학할 때 등록금 안 내면?", "편입생이 등록금 안 내면?", "등록금 안 내면 장학금은?", "계절학기 등록금 안 내면?",
            "휴학 중이라 등록금 안 냈어", "등록금 안 내도 돼?", "등록금 기간 언제야?",
            # 여름의 계절학기이거나 8월에 하는 졸업이 아닌 일
            "계절로 채우고 8월에 졸업돼?", "여름학기 듣고 졸업할 수 있어?", "여름 방학에 졸업 준비는 뭐 해?", *(f"여름에 {what} 하나 들으면 졸업돼?" for what in ("수업", "과목", "강의")), *(f"8월에 졸업{what}?" for what in ("작품 내", "시험 봐", "앨범 나와", "사진 찍어", "전시 해", "여행 가", "한 학생도 써", "한 선배도 써")), "8월에 졸업논문 심사받아?", "8월에 졸업 증명서 떼 줘?", "졸업하려고 여름에 봉사하면 돼?", "8월에 졸업한 사람인데 도서관 써도 돼?", "8월에 본 토익 성적 졸업할 때 써도 돼?",
            "여름에 고등학교 졸업하는데 입학돼?", "2월에 졸업하고 8월에 입대해", "8월에 졸업하는데 학위기 대신 받아도 돼?", "8월 졸업생도 도서관 써?", "8월에 졸업식 해?", "졸업 심사가 8월이야?", "8월에 졸업하면 등록금은?", "18월에 졸업해?",
            "교양 20학점 들어도 돼?", "교수님이 오늘 수업 못 나오셨어", "토익 성적표 떼는 데 얼마야?", "졸업논문 언제까지 끝내야 졸업해?",
            "회사 10년 이상 다니면 대학 입학할 때 유리해?", "학교에서 내보내는 문자 그만 받고 싶어", "석사 학위 두 개 가진 교수님도 있어?", "다른 학과 전공 같이 들어도 돼?", "밤늦은 귀가 안 돼?", "마이크 소리가 잘 안 들려",
        ):
            with self.subTest(question=question):
                self.assertEqual(everyday_words(question), ())

    def test_a_failed_required_course_is_searched_as_the_rule_names_it(self):
        for question in (
            "교필 빵꾸남 F임ㅋㅋ 안 듣고 버티면 어케됨", "전필 펑크났는데 버틸 수 있나", "교양필수 F 받았는데 그냥 둬도 돼?", "필수 교양 에프 떴는데 무시해도 됨?",
            "교양필수 과목을 낙제했는데 꼭 다시 들어야 하나요?", "전필에 구멍 났어", "전공필수 망했어 어떡해", "필수 과목 학점을 못 땄어요", "f 맞은 전필 대신 다른 과목 들어도 돼?", "펑크 낸 교필 언제 메꿔?",
            "전과목 F 받았는데 전필도 다시 들어?",
        ):
            with self.subTest(question=question):
                self.assertEqual(everyday_words(question), ("실격", "우선적으로"))
        # 필수 과목이 아니거나, 통과하지 못했다는 말이 없거나, 한 문장 안의 말이 아니다.
        for question in (
            "필수 과목은 뭐야?", "교필 A+ 받았어", "전선 F 받았는데 다시 들어야 해?", "전필은 다 들었어. F는 하나도 없어", "TOPIK 필수야? Final 언제야?",
            *(f"{matter} 전필 F인데 어떡해?" for matter in (
                "계절학기에 들은", "여름에 들은", "겨울에 들은", "방학에 들은", "썸머로 들은", "윈터로 들은", "시험 못 본", "중간고사 망친", "퀴즈 망친", "과제 안 낸", "발표 못 한", "출석이 모자란", "결석해서", "지각해서",
                "자주 빠져서 빠졌던", "장학금 받는데", "등록금 냈는데", "학비 냈는데", "전과하고 들은", "복수전공", "복전", "부전공", "대학원", "편입하고 들은", "재입학하고 들은", "정정했는데", "이의신청했는데", "서류 냈는데", "논문 쓰는데",
                "자리 없던", "정원 찬", "대기 걸린", "여석 없던",
            )),
            "전필 수강신청 망했어", "전필 경쟁에서 못 땄어",
        ):
            with self.subTest(question=question):
                self.assertNotIn("실격", everyday_words(question))

    def test_how_much_may_be_missed_before_an_f_is_searched_by_the_words_of_the_rule(self):
        # 규정은 결석이라 하지 않고, 출석한 비율이 모자라면 「F등급」이라고 적는다.
        for question in ("결석 얼마나 하면 에프야?", "결석 얼마나 하면 F임?", "결석 얼마나 해야 F 받아?", "결석 얼마나 하면 낙제야?", "몇 번 빠지면 F 떠?", "수업 몇 주 안 나가면 에프야?"):
            with self.subTest(question=question):
                self.assertEqual(everyday_words(question)[-2:], ("F등급", "출석"))
        for question in ("결석하면 F야?", "결석 얼마나 해도 돼?", "시험 몇 번 빠지면 F야?", "F 받으면 재수강돼?", "교수님이 몇 번이나 안 오셨는데 F 주셨어", "몇 번 빠지면 PDF로 내?"):
            with self.subTest(question=question):
                self.assertNotIn("F등급", everyday_words(question))
        # 몇 주까지인지 물으면 수업일수를 줄이는 조가 앞에 섰다. 몇 번까지인지 물은 질문은 그대로 둔다.
        for question, words in (
            ("16주 수업에서 몇 주까지 빠져도 돼?", ("출석",)), ("몇주까지 결석해도 괜찮아?", ("출석",)), ("몇 번까지 빠져도 돼?", ()), ("생리 때문에 몇 주까지 빠져도 공결돼?", ()), ("수업일수는 몇 주야?", ()),
        ):
            with self.subTest(question=question):
                self.assertEqual(tuple(word for word in everyday_words(question) if word in ("출석", "F등급")), words)

    def test_a_share_that_was_missed_is_searched_the_same(self):
        for question in (
            "안 나간 게 3분의 1쯤인데 기말 만점 받으면 살아남을 수 있나요?", "수업 절반 안 나갔는데 학점 나와?", "출석 30% 빠졌는데 성적 받을 수 있나요?", "결석이 40퍼센트인데 학점 인정돼?", "수업을 반 이상 빠졌는데 F야?",
            "삼분의 일 빠졌는데 낙제야?", "안 간 게 25프로 정도인데 학점 못 받아?", "안 들어간 수업이 절반이면 성적 안 나와?",
        ):
            with self.subTest(question=question):
                self.assertIn("F등급", everyday_words(question))
        for question in (
            "과제가 30% 반영인데 빠지면 F야?", "출석이 20%를 차지하는데 빠지면 F야?", "시험 절반 이상 틀렸는데 결석은 없어. 학점 나와?", "수업이 4분의 1 지났는데 빠지면 F야?", "결석하면 학점 나와?",
            "정원 50% 넘게 빠지면 학점 인정돼?", "학생 절반이 빠졌는데 학점 나와?", "애들 절반이 안 갔는데 학점 나와?", "절반만 들으면 학점 나와?", "공결로 절반 빠지면 학점 나와?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("F등급", everyday_words(question))

    def test_the_share_that_was_missed_is_read_next_to_the_word_for_missing(self):
        for text, name, missed, more in (
            ("안 나간 게 3분의 1쯤인데", "3분의 1", Fraction(1, 3), False), ("결석 사분의 일 넘으면 에프?", "4분의 1", Fraction(1, 4), True), ("4분의 1 이상 결석하면 F야?", "4분의 1", Fraction(1, 4), True), ("30프로 빠졌어", "30%", Fraction(3, 10), False),
            ("반 넘게 결석했어", "절반", Fraction(1, 2), True), ("출석 80%고 20% 결석인데", "20%", Fraction(1, 5), False), ("결석 20%고 출석 80%인데", "20%", Fraction(1, 5), False),
            # 「밖에 안」은 출석한 비율이다. 나머지가 빠진 비율이다.
            ("3분의 2밖에 안 나갔어", "3분의 1", Fraction(1, 3), False), ("90%밖에 못 갔어", "10%", Fraction(1, 10), False), ("절반밖에 못 갔어", "절반", Fraction(1, 2), False),
        ):
            with self.subTest(text=text):
                self.assertEqual(share_missed(text), MissedShare(name, missed, more))
        for text in ("몇 번까지 빠져도 돼?", "출석률 70%인데 F야?", "출석 75% 채우면 돼?", "3분의 1 들었어", "5분의 9 빠졌어", "과제 30% 반영인데 빠졌어", ""):
            with self.subTest(text=text):
                self.assertIsNone(share_missed(text))

    def test_tuition_aid_is_another_name_of_a_scholarship(self):
        for question in ("7학점만 들어도 등록금 감면돼?", "마지막 학기에 한 과목만 들으면 등록금 지원 못 받아?", "학비 전액 면제 받으려면 몇 학점이야?"):
            with self.subTest(question=question):
                self.assertTrue(names_tuition_aid(question))
                self.assertLessEqual({"장학생", "최저이수학점"}, set(everyday_words(question)))
        self.assertTrue(names_tuition_aid("등록금 감면 대상이 누구야?"))
        # 정해진 학기를 넘겨 다니는 학생의 등록금은 학점만큼 줄어든다. 그 「감면」은 장학금이 아닐 수 있다.
        for question in (
            "9학기째인데 3학점만 들으면 등록금 감면돼?", "5년째인데 6학점이면 등록금 감면돼?", "초과학기에 3학점이면 학비 감면돼?", "졸업유예하고 3학점이면 등록금 감면돼?", "대학원 9학점이면 등록금 감면돼?", "9학점인데 등록금 얼마야?", "등록금 환불받고 6학점 지원하면?",
        ):
            with self.subTest(question=question):
                self.assertFalse(names_tuition_aid(question))
                self.assertNotIn("최저이수학점", everyday_words(question))
        for question in ("등록금 감면 대상이 누구야?", "장학금 말고 등록금 감면은 몇 학점이야?"):
            with self.subTest(question=question):
                self.assertNotIn("최저이수학점", everyday_words(question))

    def test_work_abroad_leaves_the_field_practice_out_of_the_search(self):
        # 외국어 질문을 옮긴 둘째 줄에는 「인턴십 학점 인정」만 남아, 그 줄에서 더한 「현장실습」이 해외인턴십의 조를 밀어냈다.
        lines = "오사카 회사에서 여름 인턴십을 하면 학점으로 인정되나요?\n인턴십 학점 인정"
        self.assertTrue(works_abroad(lines))
        self.assertNotIn("현장실습", search_query(lines))
        self.assertFalse(works_abroad(lines.replace("오사카 ", "")))
        self.assertIn("현장실습", search_query(lines.replace("오사카 ", "")))

    def test_a_student_who_comes_back_finds_the_article_on_returning(self):
        for question in (
            "휴학이 이번 겨울에 끝나요. 다시 다니겠다는 신청은 언제쯤 해야 안 늦어요?", "1년 쉬었는데 다시 학교 다니려고 해요. 뭘 내야 해?", "쉬다가 다시 다니고 싶은데 어떻게 해?", "휴학이 끝나가는데 다시 다니는 절차가 뭐야?", "한 학기 쉰 사람이 다시 다니려면?",
        ):
            with self.subTest(question=question):
                self.assertIn("복학", everyday_words(question))
        for question in (
            "휴학하고 학원 다시 다니려고 해요", "휴학 중에 계절학기로 다시 다니고 싶어", "휴학하고 회사 다시 다니려고 해", "자퇴했는데 휴학 처리된 거면 다시 다니려면?", "제적 전에 휴학했는데 다시 다니고 싶어", "휴학했다가 그 과목 다시 다니려면?", "다시 다니려면 어떻게 해?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("복학", everyday_words(question))

    def test_tuition_around_a_leave_finds_the_article_on_students_who_return(self):
        # 그 조는 「복학예정자」와 「미납자」라고만 적어서, 사정을 길게 적은 질문에서는 다섯 안에 들지 못했다.
        for question in (
            "등록금 다 내고 3주 다니다 쉬게 됐는데 내년에 돌아올 때 또 내야 돼?", "돈 다 내놓고 군대 갔다 왔더니 등록금이 올랐어요. 복학할 때 더 내요?", "저번에 고지서 무시하고 그냥 휴학했어요. 돌아가려면 그 돈부터 내야 돼?",
            "등록금 미납인 채로 휴학했는데 복학할 때 내?", "학비 낸 다음에 입대했어요. 돌아와서 다시 내요?", "수업료가 밀린 채 휴학했는데 다시 다니면 어떻게 돼?",
        ):
            with self.subTest(question=question):
                self.assertLessEqual({"복학예정자", "미납자"}, set(everyday_words(question)))
        for question in (
            "복학하는데 등록금 얼마 내?", "휴학하면 낸 등록금 환불돼? 복학 안 해", "등록금 냈는데 군대 갔다가 복학하면 수강신청 다시 해?", "등록금 냈는데 휴학해도 돼?", "휴학했다 복학하는데 장학금으로 등록금 냈어", "휴학했다가 돌아와서 계절학기 등록금 냈어",
        ):
            with self.subTest(question=question):
                self.assertNotIn("미납자", everyday_words(question))

    def test_work_abroad_is_not_the_field_practice(self):
        for question in ("오사카 회사에서 여름 인턴 하면 학점 줘?", "미국 기업에서 실습하면 학점 인정돼?", "해외 인턴 학점 몇 점까지 돼?", "해외 인턴 하면 학점 줘?", "방학에 실습하러 베트남 가면 학점 받아?"):
            with self.subTest(question=question):
                self.assertIn("해외인턴십", everyday_words(question))
                self.assertNotIn("현장실습", everyday_words(question))
        # 사람과 말, 외국계 회사는 외국에서 하는 일이 아니다.
        for question in ("중국인 유학생인데 회사에서 인턴 하면 학점 줘?", "외국계 회사에서 인턴 하면 학점 줘?", "일본어 쓰는 회사에서 인턴 하면 학점 줘?", "베트남 학생인데 회사에서 인턴 하면 학점 줘?"):
            with self.subTest(question=question):
                self.assertIn("현장실습", everyday_words(question))
                self.assertNotIn("해외인턴십", everyday_words(question))
        for question in ("미국 교환학생 가서 실습 과목 들으면 학점 인정돼?", "해외 인턴 장학금 있어?", "해외 인턴 때문에 휴학해도 돼?", "해외 연수 가서 실습하면 학점 인정돼?"):
            with self.subTest(question=question):
                self.assertNotIn("해외인턴십", everyday_words(question))

    def test_how_long_an_ill_student_may_rest(self):
        for question in (
            "우울증으로 휴학하면 얼마나 쉴 수 있어요?", "병 때문에 학교를 쉬는 건 길어야 몇 학기까지인가요?", "질병휴학 최대 몇 학기야?", "다쳐서 휴학하면 언제까지 쉬어도 돼?", "허리 수술하고 쉬는 중인데 아픈 사람은 몇 학기까지 쉬게 해 줘?",
            "공황장애로 휴학하면 몇 년까지 돼?", "항암 치료로 쉬면 얼마 동안 쉴 수 있어?", "입원해서 휴학하는데 길게 쉬어도 돼?",
        ):
            with self.subTest(question=question):
                self.assertIn("휴학기간", everyday_words(question))
                self.assertTrue(asks_how_long_to_recover(question))
        for question in (
            "휴학은 최대 몇 학기야?", "엄마가 아프셔서 휴학하는데 최대 몇 학기 쉴 수 있어?", "아이가 아파서 휴학하면 얼마나 쉬어?", "아파서 휴학하면 등록금 얼마나 내?", "수술 때문에 휴학하면 얼마나 빨리 처리돼?", "다쳐서 휴학하는데 언제까지 내요?",
            "수술하고 1년 쉬었는데 졸업까지 몇 학기 남았어?", "아파서 쉬었는데 학교는 몇 년까지 다닐 수 있어?", "병역 휴학은 몇 학기까지 돼?", "아픈데 일반휴학은 몇 학기까지 돼?", "아파서 휴학할까 하는데 어떻게 해?", "수업에 아파서 며칠 빠지면 얼마나 쉬어?",
        ):
            with self.subTest(question=question):
                self.assertFalse(asks_how_long_to_recover(question))
                self.assertNotIn("휴학기간", everyday_words(question))
        self.assertTrue(asks_how_long_to_recover("아파서 걱정이에요\n병으로 휴학하면 얼마나 쉴 수 있어?"))  # 줄마다 본다.

    def test_a_student_already_at_work_finds_the_article_on_early_employment(self):
        # 현장실습의 조만 찾아서, 막학기에 회사에 다니는 학생에게 현장실습을 신청하라고 답했다.
        for question in (
            "마지막 학기인데 회사에서 일하면서 학점 받을 수 있어요?", "막학기에 회사 다니면서 학점 채울 수 있어?", "4학년 2학기인데 회사에서 일하게 됐어요. 학점 어떻게 받아요?", "회사에서 일하느라 수업 못 가는데 학점 받을 수 있어?",
            "8학기째인데 회사 출근하면서 남은 학점 받을 수 있나요?", "졸업반인데 직장 다니느라 강의 못 들어가요. 성적 나와요?", "공장에서 근무하느라 수업을 못 듣는데 출석은 어떻게 돼?",
        ):
            with self.subTest(question=question):
                self.assertIn("조기취업자", everyday_words(question))
                self.assertNotIn("현장실습", everyday_words(question))
        for question in (
            "마지막 학기에 기업 인턴 하면 학점 줘?", "막학기에 수업 안 듣고 회사에서 실습하면 학점 줘?", "방학에 수업 못 듣고 회사 인턴 하는데 학점 나와?",  # 막학기여도 현장실습이다.
        ):
            with self.subTest(question=question):
                self.assertIn("현장실습", everyday_words(question))
                self.assertNotIn("조기취업자", everyday_words(question))
        for question in (
            "회사 면접 때문에 수업 못 가면 출석 인정돼?", "회사 다니느라 수업 못 가서 휴학하면 학점 날아가?", "막학기인데 학점이 모자라", "회사에서 일하는데 학점 받을 수 있어?", "막학기인데 회사 견학 가면 출석 인정돼?", "8학기째 회사 다니는데 장학금 학점 기준은?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("조기취업자", everyday_words(question))

    def test_a_department_left_out_of_another_major_finds_the_article_that_says_so(self):
        for question in ("IT융합학과인데 복수전공 언제부터 돼?", "아이티융합학과도 부전공 몇 학년부터 돼?", "it 융합인데 복전 신청 언제야?", "IT융합학과 다니는데 산업공학 학위까지 두 개 받을 수 있어?"):
            with self.subTest(question=question):
                self.assertIn("이수범위", everyday_words(question))
        for question in ("IT융합학과 말고 다른 과인데 복수전공 언제부터 돼?", "IT융합학과 아닌데 부전공 돼?", "IT융합학과인데 전과돼?", "복수전공 언제부터 돼?", "학위 두 개 받을 수 있어?"):
            with self.subTest(question=question):
                self.assertNotIn("이수범위", everyday_words(question))

    def test_only_the_start_of_a_very_long_question_is_compared_with_the_listed_phrases(self):
        # 질문의 길이에는 한도가 없다. 적어 둔 말과 끝까지 견주면 긴 질문 하나에 찾는 시간이 몇 배가 된다. AI는 500자가 넘는 질문에 답하지 않는다.
        passed = []
        cleaned_search(lambda query, **more: passed.append((query, more["asked_words"])) or [])(f"휴학 신청\n{'가상 달빛 ' * 100}\n별빛 신청")
        query, asked = passed[0]
        self.assertIn("별빛", query)
        self.assertNotIn(("별빛", "신청"), asked)
        self.assertIn(("휴학", "신청"), asked)

    def test_the_text_alone_is_searched_without_what_was_guessed(self):
        """조문의 글만으로 찾을 때는 학생의 말씨에서 짐작해 보탠 말을 뺀다. 질문이 바로 말한 일의 낱말은 남긴다."""
        for question, guessed, kept in (
            ("3학점 비는데 계절로 되나", {"졸업요건", "졸업소요학점"}, {"계절수업", "3학점"}),
            ("휴학 더 할 수 있어?", {"휴학더"}, {"휴학"}),
            ("전공필수 F 떴는데 계절수강 취소돼?", {"전공필수f"}, {"계절수업", "취소"}),
            ("한 학기 쉬는 중인데 계절로 채우면 졸업돼?", {"휴학"}, {"계절수업"}),
            # 계절수업이라고 부르지 않은 질문에는 졸업을 말한 두 조의 낱말이 있어야 그 조를 찾는다.
            ("방학에 3학점 들으면 졸업돼?", set(), {"졸업요건", "졸업소요학점", "계절수업"}),
            ("방학에 계절로 3학점 들으면 졸업돼?", {"졸업요건", "졸업소요학점"}, {"계절수업"}),
        ):
            with self.subTest(question=question):
                everything, plain = set(search_query(question).split()), set(search_query(question, spoken=False).split())
                self.assertLessEqual(guessed | kept, everything)
                self.assertLessEqual(kept, plain)
                self.assertFalse(guessed & plain)
        passed = []
        for spoken in (True, False):
            cleaned_search(lambda query, **more: passed.append((query, more["asked_words"])) or [], spoken=spoken)("휴학 더 할 수 있어?")
        self.assertEqual(passed, [("휴학 휴학더", (("휴학",),)), ("휴학", ())])

    def test_unpaid_tuition_to_be_split_is_not_about_being_removed(self):
        for question in ("등록금 못 냈는데 나눠 낼 수 있어?", "등록금 못 냈는데 나누어 내도 돼?", "등록금 못 냈는데 분납 돼?"):
            with self.subTest(question=question):
                self.assertNotIn("제적", everyday_words(question))

    def test_a_day_the_school_is_closed_is_not_a_student_taking_time_off(self):
        # 「오늘 학교 쉬어?」는 쉬는 날을 물었다. 휴학이나 결석의 조를 보내면 그 이야기로 답한다.
        for question in (
            "학교 언제 쉬어?", "크리스마스에 학교 쉬어?", "한글날에 학교 쉬나요?", "오늘 학교 쉬어?", "내일 수업 쉬나요?", "태풍 오면 학교 쉬어요?", "설날에 학교 쉬어?", "이번 학기 추석에 쉬어?",
            "학교는 방학 때 얼마나 쉬어?", "방학에 학교 하루 쉬어?", "축제 때 수업 쉬는지 궁금해", "계절학기 신정에 쉬어?", "오늘 학교 쉬는 거 맞아?", "어린이날에 수업 있어?", "크리스마스에도 계절학기 수업 해?", "학교 내일 쉽니까?", "종강하고 얼마나 쉬어?", "방학은 며칠 쉬나요?",
        ):
            with self.subTest(question=question):
                self.assertEqual(everyday_words(question), ("휴업일",))
        for question, words in (
            ("오늘 학교 쉬어도 돼?", ("공결", "결석")), ("내일 수업 쉬고 싶어", ("공결", "결석")), ("저 이번 학기 쉬어요. 장학금은요?", ("휴학",)), ("학교 1년 쉬는 거 어떻게 신청해?", ("휴학",)), ("한 학기 쉬어야 할 것 같아", ("휴학",)),
            ("교수님이 내일 수업 쉬어?", ()), ("도서관은 언제 쉬어?", ()), ("선거 때문에 수업 빠지면 공결돼?", ("결석",)), ("휴강하면 이번 학기 수업 쉬는 거야?", ()),
        ):
            with self.subTest(question=question):
                self.assertEqual(everyday_words(question), words)

    def test_an_article_with_nothing_left_is_not_sent(self):
        # 제목이 질문의 낱말과 같아 맨 앞에 오지만 답할 것이 없다. 번호로 물으면 삭제되었다고 알려 준다.
        for text in ("제7조(별빛전공) 삭제 <2099. 9. 9.>", "제7조(별빛전공) ① 삭제 <2099.9.9.>\n② 삭제 <2099.9.9.> [제목개정 <2098.8.8.>]"):
            with self.subTest(text=text):
                gone = chunk(text, "제7조(별빛전공)")
                for question, sent in (("별빛전공 신청 어떻게 해?", False), ("별빛전공", False), ("제7조", True), ("제7조 별빛전공", True)):
                    self.assertEqual((is_ai_candidate(question, gone), is_supported(question, gone)), (sent, sent))
                for question in ("별빛전공이 삭제됐다는데 어떻게 해?", "별빛전공 없어졌어?", "별빛전공은 폐지됐나요?"):
                    self.assertTrue(is_ai_candidate(question, gone))  # 없어진 것을 묻는 질문에는 그 조가 답이다.
        # 삭제된 조에만 있는 말로 물으면 그 조를 보낸다. 빼면 다른 학점의 조로 답한다.
        gone = chunk("제7조의2(MSC과목의 별빛) 삭제 <2099.9.9.>", "제7조의2(MSC과목의 별빛)")
        for question, sent in (("MSC 과목 뭐 들어야 해?", True), ("msc과목 학점 모자란데 돼?", True), ("msci 과목 별빛은 뭐야?", False)):
            with self.subTest(question=question):
                self.assertEqual(is_ai_candidate(question, gone), sent)
        for text in ("제7조(별빛전공) ① 삭제 <2099.9.9.> ② 별빛전공은 보름날에 신청한다.", "제7조(별빛전공) 별빛전공의 기록은 삭제하지 않는다."):
            with self.subTest(text=text):
                self.assertTrue(is_ai_candidate("별빛전공 신청 어떻게 해?", chunk(text, "제7조(별빛전공)")))

    def test_an_undergraduate_who_changes_majors_does_not_get_the_graduate_article(self):
        # 제목에 「전공변경」이 있는 대학원의 조를 함께 보내면, 모델은 전과의 조를 받고도 그 조로 답한다.
        graduate = chunk("제5조(가상 전공변경) 대학원 달빛 과정의 전공변경은 보름날에 신청한다.", "제5조(가상 전공변경)")
        for question, sent in (("전공 변경하고 싶어요", False), ("전공변경 신청 언제야?", False), ("전공을 변경하려면 어떻게 하나요?\n전공 변경", False),
                               ("대학원생인데 전공 변경하고 싶어요", True), ("대학원에서 학과를 변경하고 싶어요", True), ("석사과정 전공변경 신청 언제야?", True), ("제5조 전공변경 신청 언제야?", True)):
            with self.subTest(question=question):
                self.assertIs(is_ai_candidate(question, graduate), sent)
        for path in ("제6조(가상 전공변경)", "제6조(가상 전과)"):  # 대학원을 말하지 않은 조와 제목이 다른 조는 그대로 간다.
            text = f"{path} 전공변경은 보름날에 신청한다." + (" 대학원은 따로 정한다." if "전과" in path else "")
            with self.subTest(path=path):
                self.assertTrue(is_ai_candidate("전공 변경하고 싶어요", chunk(text, path)))

    def test_a_guessed_word_does_not_push_out_the_other_articles(self):
        # 재학연한의 조만 보내는 규칙은 질문이 그 일을 뚜렷이 물었을 때 쓴다. 풀어 쓴 말로 짐작했을 때는 다른 조도 남긴다.
        question = "석사는 언제까지 마쳐야 해? 별빛 심사는 어떻게 해?"
        self.assertIn("재학연한", everyday_words(question))
        self.assertTrue(is_ai_candidate(question, chunk("제5조(별빛 심사) 별빛 심사는 보름날에 한다.", "제5조(별빛 심사)")))
        self.assertFalse(is_ai_candidate("석사는 몇 년까지 다닐 수 있어? 별빛 심사는 어떻게 해?", chunk("제5조(별빛 심사) 별빛 심사는 보름날에 한다.", "제5조(별빛 심사)")))
        # 짐작했을 때에도 묻지 않은 전공의 재학연한은 보내지 않는다.
        double = chunk("제6조(재학연한) 복수전공을 하는 학생의 재학연한은 별빛 햇수를 넘지 못한다.", "제6조(재학연한)")
        self.assertFalse(is_ai_candidate(question, double))
        self.assertTrue(is_ai_candidate(f"복수전공인데 {question}", double))
        # 졸업을 미룬 뒤를 물으면 재학연한이 아니라 유예를 찾는다.
        for question in ("졸업유예하면 최대 몇 학기까지 다닐 수 있어?", "졸업 미루면 언제까지 다닐 수 있어?", "졸업유예 중인데 언제까지 학교 다닐 수 있어?"):
            with self.subTest(question=question):
                self.assertNotIn("재학연한", search_query(question).split())

    def test_everyday_wording_finds_the_article_only_for_the_ai(self):
        article = chunk("제5조(별빛휴학) 별지기에게 휴학원을 낸다.", "제5조(별빛휴학)")
        self.assertTrue(is_ai_candidate("이번 학기는 그냥 쉬고 싶어", article))
        self.assertFalse(is_supported("이번 학기는 그냥 쉬고 싶어", article))

    def test_a_word_said_of_oneself_still_finds_its_article(self):
        # 「편입생인데」를 그대로 견주면 어느 조문에도 없는 낱말이라, 조문이 하나도 붙지 않았다.
        article = chunk("제4조(편입생의 과목) 편입생은 별빛 과목을 듣는다.", "제4조(편입생의 과목)")
        for question in ("편입생인데 뭐 들어야 해?", "편입생인데요 뭐 들어요?", "편입생입니다. 뭐 들어요?", "편입생이라서 뭐 들어요?", "편입생이면 뭐 들어?", "나 편입생이야"):
            with self.subTest(question=question):
                self.assertTrue(is_ai_candidate(question, article))
        # 물은 일이 따로 있으면 누구인지 말한 낱말만으로는 고르지 않는다. 그 조는 노트북 이야기가 아니다.
        for question in ("신입생인데 뭐 들어야 해?", "인데 뭐예요?", "편입생인데 노트북 뭐 사야 해?"):
            with self.subTest(question=question):
                self.assertFalse(is_ai_candidate(question, article))
        lecture = chunk("제6조(외부별빛) 교원은 외부별빛 강의를 미리 알린다.", "제6조(외부별빛)")
        self.assertFalse(is_ai_candidate("외부인인데 별밥 먹어도 돼?", lecture))

    def test_a_word_said_of_oneself_is_matched_with_the_listed_phrases(self):
        article = chunk("제8조(대여) 별지기는 물건을 빌려준다.", "제8조(대여)", student_words=("편입생 노트북 빌리는 곳",))
        self.assertTrue(is_ai_candidate("편입생인데 노트북 어디 있어?", article))
        self.assertFalse(is_ai_candidate("신입생인데 노트북 어디 있어?", article))

    def test_asked_words_are_only_what_the_student_said(self):
        for question, expected in (
            # 동의어(군입대)와 붙인 말(두달)은 학생이 한 말이 아니다.
            ("군대 두 달 휴학", (("군대", "휴학"),)),
            # 묻는 말은 적어 둔 말에 없어도 된다.
            ("별빛 신청 최대 한도가 몇이야?", (("별빛", "신청", "최대", "한도"),)),
            # 줄마다 따로 돌려준다. 남는 낱말이 없는 줄은 뺀다.
            ("별빛 신청\n\n종이배 신청", (("별빛", "신청"), ("종이배", "신청"))),
            ("언제예요?", ()),
            # 이름이 여럿인 일은 줄임말과 긴 이름으로 바꾼 줄도 함께 돌려준다. 적어 둔 말이 어느 쪽이든 맞춰 볼 수 있다.
            ("복수전공 별빛", (("복수전공", "별빛"), ("복전", "별빛"))),
            ("복전생 별빛", (("복전생", "별빛"), ("복수전공생", "별빛"))),
            ("이중전공 별빛", (("이중전공", "별빛"), ("복전", "별빛"), ("복수전공", "별빛"))),
            ("부전공 별빛", (("부전공", "별빛"), ("부전", "별빛"))),
            ("육휴 별빛", (("육휴", "별빛"), ("육아휴학", "별빛"))),
        ):
            with self.subTest(question=question):
                self.assertEqual(asked_words(question), expected)

    def test_app_judges_support_with_the_original_question(self):
        # 검색기는 정리한 질의만 받고, 근거 판정은 원래 질문의 핵심 낱말로 한다.
        retriever_queries = []
        retriever = BM25Retriever(demo_chunks())

        def recording(query, **options):
            retriever_queries.append(query)
            return retriever.retrieve(query, **options)

        search = keep_supported(cleaned_search(recording))
        hits = search("달빛열람증을 누가 내주나요")

        self.assertEqual(retriever_queries, ["달빛열람증"])
        self.assertEqual(hits[0].chunk.article_path, "제3조(달빛 열람)")
        self.assertEqual(search("달빛열람증 휴학"), [])


class TitleHintTests(unittest.TestCase):
    def test_hints_follow_the_kind_of_question(self):
        for question, expected in (
            ("휴학 신청은 언제까지 해요?", ("시기", "기간")),
            ("휴학은 어떻게 신청해?", ("절차", "방법", "제출")),
            ("복수전공 신청 자격이 뭐야?", ("자격", "대상", "요건")),
            ("전과는 언제 어떻게 해?", ("시기", "기간", "절차", "방법", "제출")),
            ("성적이 틀렸는데 고칠 수 있어?", ("정정",)),
            ("학적부 이름이 잘못됐어", ("정정",)),
            # 「이상」은 「3.0 이상」의 말이기도 해서 넣지 않는다.
            ("성적이 이상해", ("정정",)),
            ("평점 3.0 이상이면 돼?", ()),
            ("휴학은 몇 학기까지 할 수 있나요?", ()),
            # 학기가 한참 지났다고 적은 질문은 지금도 되는지, 곧 때를 묻는다.
            ("학기가 벌써 절반 지났는데 휴학 돼?", ("시기", "기간")),
            ("개강하고 한참 지났는데 휴학 돼?", ("시기", "기간")),
            ("한 학기 반 다녔는데 휴학 돼?", ()),
        ):
            with self.subTest(question=question):
                self.assertEqual(title_hints(question), expected)

    def test_casual_endings_are_removed_like_polite_ones(self):
        for question, expected in (
            ("전과 할 수 있어?", ("전과",)),
            ("자퇴하고 싶어요", ("자퇴",)),
            ("출석 인정돼?", ("출석", "인정")),
            # '-한'은 떼지 않는다. 떼면 '재학연한'이 '재학연'이 된다.
            ("재학연한 제한", ("재학연한", "제한")),
        ):
            with self.subTest(question=question):
                self.assertEqual(core_words(question), expected)


class SynonymTests(unittest.TestCase):
    # 본문에는 동의어 '계절수업'만 있고 원래 낱말 '계절학기'는 없는 가상 조문.
    SEASON_CLASS = chunk("제7조(가상 계절수업) 가상의 별빛 계절수업은 여름밤에 연다.", "제7조(가상 계절수업)")

    def test_table_entries_are_reachable_and_directed(self):
        self.assertEqual(SYNONYMS["계절학기"], ("계절수업",))
        self.assertNotIn("계절수업", SYNONYMS)
        for word, synonyms in SYNONYMS.items():
            with self.subTest(word=word):
                # 핵심 낱말로 뽑히지 않는 낱말을 적으면 표가 영영 쓰이지 않는다.
                self.assertEqual(core_words(f"{word}은 어떻게 하나요"), (word,))
                self.assertNotIn(word, synonyms)
                self.assertTrue(synonyms)

    def test_student_words_reach_regulation_words(self):
        for question, expected in (
            ("군대 가려고 하는데 휴학 돼?", "군입대"),
            ("커닝하면 어떻게 돼?", "부정행위"),
            ("등록금 환불돼?", "반환"),
            ("예비군 가면 결석이야?", "공결"),
            ("이중전공 학점 몇이야?", "복수전공"),
            ("조졸하려면 학점 몇이어야 돼?", "조기졸업"),
            ("졸유는 몇 학기까지 돼?", "학사학위취득유예"),
            ("사봉 안 해도 돼?", "사회봉사"),
            ("국장 몇 학점 들어야 돼?", "장학금"),
            ("이번에 성장금 나올까?", "장학금"),
            ("육휴 신청하려면?", "육아휴학"),
            ("제2전공 신청돼?", "복수전공"),
            ("다전공은 어떻게 해?", "복수전공"),
        ):
            with self.subTest(question=question):
                self.assertIn(expected, search_query(question).split())

    def test_synonyms_follow_the_original_words_once(self):
        cases = (
            ("계절학기 학점", "계절학기 학점 계절수업"),
            ("계절학기 계절수업", "계절학기 계절수업"),
            ("계절학기는 계절학기", "계절학기 계절수업"),
            ("제3조 계절학기", "제3조 계절학기 계절수업"),
            ("계절학기\n계절학기 학점", "계절학기 계절수업\n계절학기 학점 계절수업"),
            # 방향이 있어 '계절수업'은 '계절학기'로 넓히지 않는다.
            ("계절수업 학점", "계절수업 학점"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(search_query(question), expected)

    def test_two_words_written_apart_are_looked_up_as_one(self):
        for question, expected in (
            ("수강 취소는 언제까지 할 수 있어?", "수강 취소 변경 수강신청"),
            # 영어·중국어·힌디어 질문은 AI가 이런 검색어로 바꾼다.
            ("수강신청 취소", "수강신청 취소 변경"),
            ("수강 정정 언제 해?", "수강 정정 수강신청 변경"),
            ("과목 취소 기한", "과목 취소 기한 변경 수강신청"),
            # 교수가 수업을 쉰 일일 수도 있어 휴강도 찾는다.
            ("강의 취소 돼?", "강의 취소 변경 수강신청 휴강"),
            ("수업 취소는 언제까지야?", "수업 취소 변경 수강신청"),
            ("졸업 시험 과목", "졸업 시험 과목 졸업전공시험"),
            # 붙인 말이 표에 없거나 차례가 다르면 그대로다.
            ("취소 수강", "취소 수강"),
            ("이의 제기와 장학금 신청", "이의 제기 장학금 신청"),
            ("별빛 취소", "별빛 취소"),
        ):
            with self.subTest(question=question):
                self.assertEqual(search_query(question), expected)

    def test_a_course_in_both_majors_is_looked_up_by_the_word_the_rules_use(self):
        for question in (
            "복수전공이랑 주전공 겹치는 과목 몇 학점까지 인정돼?", "복전 중복학점 최대 몇 학점?", "부전공 과목이 주전공이랑 같으면 또 들어야 해?",
            "복수 전공에 같은 과목이 있어요", "이중전공 과목이 겹쳐요", "복수전공 이중 인정되는 학점이 얼마예요?", "복전이랑 주전공에 똑같은 수업이 있어",
            "주전공에서 들은 과목이 복수전공에도 있으면 또 들어야 해?", "복수전공 과목이 주전공 과목이랑 똑같은데 어떻게 해?",
        ):
            with self.subTest(question=question):
                self.assertIn("동일", search_query(question).split())
        for question in (
            # 겹친 학점이 졸업학점에 들어가는지는 다른 항에 있다.
            "복수전공 중복 인정 학점은 졸업학점에 들어가?", "같은 학과 안에서 복수전공할 수 있어?", "친구랑 같이 복수전공 신청하려면?",
            "학부 전공 시험 시간이 겹치면 어떻게 해?", "복수전공 신청은 언제 해?", "복수전공 학점 못 채울 것 같아요", "복수전공 못 할 거 같으면 어떻게 해?", "복수전공이 나은 듯 같아요",
        ):
            with self.subTest(question=question):
                self.assertNotIn("동일", search_query(question).split())

    def test_who_may_take_a_second_major_is_searched_by_the_title_the_rules_use(self):
        for question in (
            "복수전공 몇 학년부터 할 수 있어?", "복전 몇 학년 때 신청해?", "부전공은 몇 학년에 해요?", "복수전공은 몇 학년이 신청해?", "2학년도 복수전공 돼?", "복수전공 2학년부터야?",
            "2학년때도 부전공 신청돼?", "복수전공 3학년 때부터 하는 거야?", "3학년에도 복수전공 할 수 있어?", "4학년인데 복수전공 해도 돼?", "3학년인데 복수전공 신청 할 수 있어?",
            "2학년인데 이중전공 가능해?", "1학년인데 부전공 돼?", "2학년인데 복전 되나요?", "복수전공 언제부터 할 수 있어?", "제2전공 언제부터 신청해?", "다전공 언제부터 가능해?",
            "복수전공은 언제부터 지원해?", "부전공은 누가 할 수 있어?", "복수전공은 누가 신청해?",
            "복수전공은 몇 학기부터 신청해?", "복전 몇 학기 다녀야 신청할 수 있어?", "부전공은 몇 학기를 이수해야 지원돼?", "복수전공 몇 학기 마쳐야 할 수 있어?",
            # 연계전공과 융합전공에도 지원자격의 조가 있다. 「언제부터 돼?」와 풀어 쓴 말도 같은 것을 묻는다.
            "연계전공 언제부터 들을 수 있나요?", "융합전공은 몇 학년 때 신청해?", "융전 언제부터 돼?", "복전 언제부터 돼?", "전공을 하나 더 하고 싶은데 언제부터 돼?",
            "복수전공 언제 할 수 있어?", "복수전공은 언제 신청할 수 있나요?", "복전 몇 학기째부터 가능?",
        ):
            with self.subTest(question=question):
                self.assertIn("지원자격", search_query(question).split())
        for question in (
            "복수전공 43학점은 언제부터 적용돼?", "2094학년도 복수전공 학점 알려줘", "복수전공 4학년 때 몇 학점까지 들어?", "4학년인데 복수전공 포기할 수 있어?",
            "연계전공 과목은 언제부터 열려?", "전공 배정은 언제부터 돼?", "계절학기는 언제부터 들을 수 있어?",
            "몇 학년부터 수강신청해?", "학부 전공은 몇 학년부터 들어?", "복수전공하면 몇 학기 더 다녀야 해?", "복수전공은 몇 학기 다녀야 졸업해?", "몇 학기부터 전과 신청해?",
            # 복수전공을 하는 학생이 다른 일의 때를 물었거나, 신청하는 날짜를 물었다.
            "복수전공 하는데 가상실습 몇 학년부터 할 수 있어?", "복수전공 포기는 언제부터 할 수 있어?", "융합전공 과목 1학년 때부터 들어도 인정돼?", "복수전공생인데 졸업유예는 언제부터 신청 가능해?",
            "복수전공 승인 나면 언제부터 들을 수 있어?", "복수전공 신청 기간이 언제부터 돼?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("지원자격", search_query(question).split())

    def test_when_a_transfer_is_possible_is_searched_by_the_title_the_rules_use(self):
        # 「1학년도 전과 가능해?」에는 「시기」라는 말이 없어서, 공고하는 때를 적은 조가 다섯 조문에 들지 않았다.
        for question in ("1학년도 전과 가능해?", "전과는 몇 학년부터 할 수 있어?", "한 학기만 다니고 과 옮길 수 있어?", "과 바꾸는 거 언제 신청해?", "전과몇학년때부터할수있어"):
            with self.subTest(question=question):
                self.assertIn("전과시기", search_query(question).split())
        # 아주 긴 글은 앞의 500자만 본다. 채팅은 글의 길이를 막지 않는다.
        for question in ("전과하려면 학점 몇 점 필요해?", "2학년인데 전과하면 필수 과목 다시 들어?", "휴학은 언제 신청해?", "대학원생인데 언제 전과할 수 있어?", "가상 달빛 " * 100 + "전과 언제 신청해?"):
            with self.subTest(question=question):
                self.assertNotIn("전과시기", search_query(question).split())

    def test_how_second_major_students_are_chosen_is_searched_by_the_title_the_rules_use(self):
        for question in (
            "복수전공 컷 있어?", "복전 커트라인 알려줘", "복수전공 합격 기준", "복수전공 선발 기준", "복수전공 경쟁률 높아?", "부전공은 몇 명 뽑아?", "복전 붙으려면 뭐가 필요해?", "복전 붙을 수 있을까?", "복수전공 떨어지면 어떡해?",
            "부전공도 떨어져?", "복전 떨어질 수도 있어?", "복수전공 정원 초과되면 어떻게 돼?", "제2전공 정원을 넘으면 어떻게 돼?", "복수전공 지원자가 많으면 어떻게 해?", "복전 신청자가 정원보다 많으면?", "복수전공 신청할 때 성적 봐?",
            "복수전공 지원하려면 평점 몇이야?", "복수전공은 평점 보고 신청받아?", "성적이 좋아야 복수전공 지원돼?", "복수전공 성적 몇 점 넘어야 돼?", "부전공 평점 몇 이상이어야 해?", "부전공 평점 제한 있어?",
        ):
            with self.subTest(question=question):
                self.assertLessEqual({"선발절차", "지원자격"}, set(search_query(question).split()))
        for question in ("복수전공 신청하면 성적표에 나와?", "복수전공 졸업하려면 평점 몇 이상이어야 해?", "복수전공 몇 학점 이상 들어야 해?", "복수전공 신청은 언제 해?", "장학생 선발 기준", "지원자가 정원보다 많으면?"):
            with self.subTest(question=question):
                self.assertNotIn("선발절차", search_query(question).split())

    def test_how_much_credit_a_transfer_student_brings_is_searched_by_the_word_for_a_limit(self):
        for question in (
            "편입학하면 가상대학 학점 몇 %까지 인정해줌?", "편입생인데 가상대학 학점 몇 학점까지 인정해주나요?", "편입하면 졸업학점의 절반까지 인정해줘?", "편입 전 학점 얼마나 인정돼?",
            "편입했는데 전에 들은 거 최대 몇 학점까지 돼요?", "편입하면 인정받는 학점 한도가 있어?", "편입하면 학점 몇 프로까지 가져가?",
            "편입하면서 학점 최대로 인정받고 싶어", "편입하면 학점 오십 퍼센트까지 인정되나?", "편입하면 학점 오십 프로까지 인정되나?", "편입하면 학점 50%까지 인정돼?",
        ):
            with self.subTest(question=question):
                self.assertLessEqual({"졸업학점의", "이내"}, set(search_query(question).split()))
        for question in (
            # 전공학점의 한도와, 편입한 뒤 졸업까지 들을 학점은 다른 항에 있다.
            "편입하면 전공은 몇 학점까지 인정돼?", "편입생은 졸업까지 몇 학점 들어야 해?", "편입하면 몇 학점 들어야 해?", "편입생은 졸업까지 학점 얼마나 남아?", "편입생도 휴학 돼?", "편입은 몇 학년으로 해?",
            # 한도를 묻지 않은 말
            "편입했는데 학점 인정 신청은 어디서 해?", "편입했는데 별빛 프로그램 학점은 어떻게 돼?",
            "재입학하면 학점 몇 학점까지 인정돼?", "교환학생 학점 최대 몇 학점까지 인정돼?",
        ):
            with self.subTest(question=question):
                self.assertFalse({"졸업학점의", "이내"} & set(search_query(question).split()))

    def test_synonyms_of_synonyms_are_not_added(self):
        table = {"별빛학기": ("달빛수업",), "달빛수업": ("햇빛강좌",)}
        with mock.patch.dict(SYNONYMS, table, clear=True):
            self.assertEqual(search_query("별빛학기"), "별빛학기 달빛수업")
            self.assertEqual(search_query("달빛수업"), "달빛수업 햇빛강좌")
            self.assertFalse(is_ai_candidate("별빛학기", chunk("가상의 햇빛강좌", "제1조")))
            self.assertTrue(is_ai_candidate("별빛학기", chunk("가상의 달빛수업", "제1조")))

    def test_ai_candidate_accepts_a_synonym_but_strict_check_does_not(self):
        self.assertTrue(is_ai_candidate("계절학기", self.SEASON_CLASS))
        self.assertTrue(is_ai_candidate("계절학기에 몇 학점까지 들을 수 있나요", self.SEASON_CLASS))
        self.assertFalse(is_supported("계절학기", self.SEASON_CLASS))
        self.assertFalse(keep_supported(lambda query: [SimpleNamespace(chunk=self.SEASON_CLASS)])("계절학기"))
        cheating = chunk("가상의 부정행위는 보름날에 알린다.", "제1조")
        self.assertTrue(is_ai_candidate("커닝", cheating))
        with mock.patch.dict(SYNONYMS, {}, clear=True):
            self.assertFalse(is_ai_candidate("커닝", cheating))

    def test_missed_question_form_query(self):
        for question in ("계절학기에 몇 학점까지 들을 수 있나요", "계절학기는 몇 학점까지 들을 수 있나요"):
            with self.subTest(question=question):
                self.assertEqual(search_query(question), "계절학기 학점 들을 계절수업 계절학기몇 몇학점")


class WhatIsThereTests(unittest.TestCase):
    """「장학금 어떤 게 있어?」는 종류를 묻는 말이다. 남는 낱말이 하나뿐일 때만 그 낱말을 더해 찾는다."""

    def test_asking_what_there_is_also_looks_for_the_kinds(self):
        for question in ("별빛권 어떤 게 있어?", "별빛권은 어떤 것들이 있나요?", "별빛권 뭐뭐 있어?", "별빛권에는 뭐가 있어요?", "별빛권은 무엇이 있나요?"):
            with self.subTest(question=question):
                self.assertEqual([word for word in search_query(question).split() if word != "것들"][:2], ["별빛권", "종류"])
        # 묻는 사람이 누구인지만 말한 낱말은 세지 않는다. 「신입생인데 장학금 뭐 있어?」에 종류가 아니라 누가 받는지를 답했다.
        for question in ("신입생인데 별빛권 뭐 있어?", "4학년 별빛권 뭐 있어?", "편입생인데요 별빛권 어떤 게 있어?", "새내기 별빛권 뭐뭐 있어?", "신입생은 뭐 있어?"):
            with self.subTest(question=question):
                self.assertIn("종류", search_query(question).split())

    def test_other_questions_do_not(self):
        for question in (
            # 무엇이 필요한지를 묻는 말이다.
            "별빛권 받으려면 뭐가 있어야 해?",
            # 낱말이 더 있으면 무엇을 묻는지는 그 낱말이 알려 준다.
            "별빛권 신청 서류 뭐가 있어?",
            "별빛권 있어?", "뭐 있어?", "신입생인데 별빛권 신청 서류 뭐가 있어?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("종류", search_query(question).split())


class ShortWordPairTests(unittest.TestCase):
    """한 글자 낱말은 혼자서는 찾는 데 쓰이지 못하므로 옆 낱말에 붙여 함께 찾는다."""

    def test_a_one_letter_word_joins_both_neighbours(self):
        for line, expected in (
            ("별빛관 더 쓰기", ("별빛관더", "더쓰기")),
            # 조사는 떼고 붙인다. 띄어 쓴 꼴이 달라도 같은 말이 된다.
            ("별빛관을 더 쓰기", ("별빛관더", "더쓰기")),
            ("종이배 몇 번 접어?", ("종이배몇", "몇번", "번접어")),
            ("별빛 두 달 뒤", ("별빛두", "두달", "달뒤")),
        ):
            with self.subTest(line=line):
                self.assertEqual(short_word_pairs(line), expected)

    def test_long_neighbours_asking_words_and_empty_letters_make_no_pair(self):
        for line in (
            # 두 글자 이상끼리는 붙이지 않는다. 검색기가 그대로 찾는다.
            "별빛관 예약",
            # 묻는 말('며칠')은 찾는 말이 아니어서 붙일 이웃이 되지 못한다.
            "별빛관 며칠 더",
            "별빛 빌릴 수 있어?", "별빛 빌리는 거 돼?", "더", "",
            # 「1학년때」를 붙이면 그 말을 적어 둔 조가 무엇을 물어도 앞에 온다.
            "1학년 때 별빛", "방학 때 별빛",
        ):
            with self.subTest(line=line):
                self.assertEqual(short_word_pairs(line), ())

    def test_pairs_follow_the_words_of_their_own_line(self):
        self.assertEqual(search_query("별빛관 더 쓰기\n종이배"), "별빛관 쓰기 별빛관더 더쓰기\n종이배")
        # 찾을 낱말이 없는 줄은 지금처럼 버린다. 한 글자 낱말끼리만 붙어 남지 않는다.
        self.assertEqual(search_query("달 별 해"), "")


class StudentWordCandidateTests(unittest.TestCase):
    """조에 적어 둔 학생의 말로 AI 후보를 고르는 규칙. 본문에 질문의 낱말이 하나도 없는 조만 이 말로 가린다."""

    LAMP = chunk("가상의 반딧불등은 등대지기가 켠다.", "제1조(반딧불 등대)", ("밤길이 어두움", "산책로 불 몇 시 켜짐 불몇 몇시 시켜짐"))

    def test_two_words_of_the_question_must_be_there(self):
        self.assertTrue(is_ai_candidate("밤길이 너무 어두움", self.LAMP))
        self.assertTrue(is_ai_candidate("산책로 어두움", self.LAMP))
        # 하나만 맞으면 그 조의 이야기가 아닐 때가 많다.
        self.assertFalse(is_ai_candidate("산책로 자전거", self.LAMP))
        self.assertFalse(is_ai_candidate("자전거 종이배", self.LAMP))

    def test_the_only_word_of_the_question_is_enough(self):
        self.assertTrue(is_ai_candidate("산책로", self.LAMP))
        self.assertTrue(is_ai_candidate("산책로는 언제예요?", self.LAMP))
        self.assertFalse(is_ai_candidate("자전거", self.LAMP))

    def test_a_joined_one_letter_word_counts_but_not_alone(self):
        self.assertTrue(is_ai_candidate("산책로 자전거 몇 시", self.LAMP))
        self.assertFalse(is_ai_candidate("자전거 종이배 몇 시", self.LAMP))

    def test_each_line_is_counted_alone(self):
        self.assertFalse(is_ai_candidate("산책로 자전거\n종이배 어두움", self.LAMP))
        self.assertTrue(is_ai_candidate("종이배 자전거\n산책로 어두움", self.LAMP))

    def test_without_ai_an_article_is_never_quoted_for_its_student_words(self):
        # AI 없이 조문을 그대로 보일 때는 본문에 낱말이 모두 있는 조만 쓴다.
        for question in ("산책로 어두움", "산책로"):
            with self.subTest(question=question):
                self.assertFalse(is_supported(question, self.LAMP))

    def test_the_entrance_year_is_not_searched(self):
        # 규정 글에서 그 숫자는 개정한 날짜와만 겹친다.
        for said in (
            "97학번 ", "97 학번 ", "2097학번인데 ", "97학번인데요 ", "97학번이고 ", "97학번이라서 ", "97학번이면 ", "97학번이야. ", "97학번이거든요 ", "97학번이었는데 ", "97학번이에요. ", "97학번입니다. ", "97학번은 ", "97학번부터 ", "97학번까지만 ",
        ):
            with self.subTest(said=said):
                self.assertEqual(search_query(f"{said}별빛 열람증 발급"), search_query("별빛 열람증 발급"))
        for question, words in (
            ("2097년에 입학했는데 별빛 열람증 발급", "입학 별빛 열람증 발급"), ("2097학년도 입학자 별빛 열람증", "입학자 별빛 열람증"), ("97년도 입학 별빛 열람증", "입학 별빛 열람증"),
            # 그 말뿐이면 그대로 찾고, 입학한 해가 아닌 해와 그냥 학번은 남긴다.
            ("97학번", "97학번"), ("2097년 별빛 열람증", "2097년 별빛 열람증"), ("학번 별빛 열람증", "학번 별빛 열람증"), ("97학번이수표 발급", "이수표 발급"),
        ):
            with self.subTest(question=question):
                self.assertEqual(search_query(question), words)


class DroppingTests(unittest.TestCase):
    """학생이 신청한 과목을 빼는 일을 규정은 수강신청 '변경'이라고 적는다. 여러 말투를 알아보고 그 말로 찾는지 본다."""

    ASKED = (
        "수강 취소는 언제까지 할 수 있어?", "수강취소 언제까지 돼?", "수강신청 취소 기한", "수강신청한 과목 취소할 수 있어?",
        "수강신청한 거 취소하려면?", "수강 철회 기간", "수강포기 하고 싶어", "과목을 하나 취소하고 싶어", "강좌 취소 기간",
        "교과목 취소 기한", "듣던 과목 빼고 싶은데 언제까지 돼?", "수업 하나 빼도 돼?", "신청한 강의 뺄 수 있어?",
        "과목 빼려면 어떻게 해?", "수업 그만 듣고 싶은데 어떡해?", "드랍 언제까지야?", "드롭하고 싶어",
        # 힌디어 질문을 AI가 이렇게 옮긴 적이 있다.
        "과정 취소 마감일",
        # 몇 과목인지, 언제인지가 끼어든 말
        "과목 두 개만 취소 돼?", "수업을 중간에 그만두고 싶어", "과목 3개 포기 돼?", "수업 중도 포기 돼?",
        "신청한 과목들 전부 취소 돼?", "신청한 과목 중에서 하나 취소 돼?", "수강신청한 거 취소 언제까지야?",
        # 까닭을 함께 적은 말
        "이 수업 저랑 안 맞아서 취소하려고요", "한 번도 안 간 수업이 있는데 지금이라도 뺄 수 있어?", "수강신청했는데 취소하려면?",
        # 「취소돼?」는 취소할 수 있느냐는 말일 때가 많다.
        "수강신청한 과목 취소돼?", "마음에 안 들면 수강 취소 되나요?", "등록금 냈는데 수강 취소 어떻게 해?",
        "수업을 뺄 수 있는 기간이 언제야?", "수업 빼는 시기 알려줘", "과목 빼는 방법",
    )
    NOT_ASKED = (
        # 학교가 지우는 일
        "수강신청이 취소되는 경우가 뭐야?",
        # '빼고'가 '말고'라는 뜻
        "교양 과목 빼고 전공 몇 학점 들어야 해?", "재수강한 과목 빼고 평점 계산해?",
        "과목 성적 취소할 수 있어?", "수업 빠지면 결석이야?", "복수전공 포기하고 싶어", "휴학 취소할 수 있어?",
        "석사과정 포기하고 싶어", "연계과정 취소하면 어떻게 돼?", "수강료는 얼마야?", "박사 과정 포기하고 싶어",
        # 사이에 적힌 다른 일을 취소하는 말
        "수업이 어려워서 복수전공 포기하고 싶어", "수업 끝나고 도서관 예약 취소하려면?", "수업을 듣고 있어. 가입 신청 취소하려면?",
        "강의실 대여 취소하려면?", "강의평가 취소할 수 있어?", "수업료 낸 거 취소하면 어떻게 돼?",
        # 교수가 수업을 한 번 쉬는 일
        "교수님이 수업을 취소하셨어", "이번 주 수업 취소하면 보강은 언제 해?", "휴강이면 수업 취소야?",
        # 그날 수업에 빠지는 일
        "예비군 때문에 수업 빼도 돼?", "생리통으로 수업을 빼려면?", "면접이라 수업 빼고 싶어", "예비군이면 수업빼도 돼?", "이 수업 하루 빼도 돼?",
        "수업 듣다가 며칠 빼도 돼?", "수업은 몇 번까지 빼도 돼?", "수업 빼는 거 결석이야?",
        # 학교가 취소하는 일
        "부정행위하면 과목 취소돼?", "재수강하면 전에 들은 과목 취소되나요?", "폐강되면 과목 취소돼?", "등록금 안 내면 수강신청 취소돼?",
        "휴학하면 신청한 과목 취소돼?", "시간이 겹치면 수강 취소돼?", "학점을 초과하면 과목 취소되나요?", "커닝 걸리면 그 과목 취소될까?",
        "결석이 많으면 수강 취소된대", "과목을 중복 신청하면 수강 취소됐어?",
        # 돈을 돌려받는 일과 졸업에 모자라지 않는지
        "수강 취소하면 등록금 환불돼?", "과목 취소하면 돈 돌려받아?", "수강 취소하면 등록금은 어떻게 돼?", "수강료 낸 거 취소하면 어떻게 돼?",
        "이 과목 빼도 졸업할 수 있어?",
    )

    def test_the_words_of_the_rules_are_added_to_the_search(self):
        for question in self.ASKED:
            with self.subTest(question=question):
                self.assertTrue(drops_a_course(question))
                self.assertLessEqual({"수강신청", "변경", "취소"}, set(search_query(question).split()))
                self.assertTrue(is_ai_candidate(question, chunk("가상의 수강신청 변경은 보름날에 한다.", "제1조")))

    def test_other_questions_keep_their_search_words(self):
        for question in self.NOT_ASKED:
            with self.subTest(question=question):
                self.assertFalse(drops_a_course(question))
                self.assertNotIn("변경", search_query(question).split())

    def test_the_article_on_changing_goes_ahead_of_the_one_on_deleting(self):
        self.assertIn("절차", title_hints("수강 취소는 언제까지 할 수 있어?"))
        for question in ("수강신청 언제야?", "수강신청이 취소되는 경우가 뭐야?", "계절학기 수강 취소는 언제까지야?"):
            with self.subTest(question=question):
                self.assertNotIn("절차", title_hints(question))

    def test_a_long_run_of_small_words_is_read_at_once(self):
        # 같은 글자를 두 가지로 읽는 규칙이면 하나 늘 때마다 걸리는 시간이 두 배가 된다. 질문 하나가 서버를 멈춘다.
        for head in ("수업 ", "수강신청한 과목 "):
            for run in ("1", "중도", "도중에", "한 개 ", "두세 "):
                with self.subTest(head=head, run=run):
                    started = perf_counter()
                    self.assertFalse(drops_a_course(f"{head}{run * 25}끝"))
                    self.assertLess(perf_counter() - started, 0.5)

    def test_a_season_question_is_searched_the_same_but_not_told_the_other_word(self):
        # 계절학기에는 규정도 「수강 취소」라고 적는다. AI에게 「수강신청 변경」이라고 알려 주면 보통 학기의 조문으로 답한다.
        for season in ("계절학기", "계절수업", "여름학기", "겨울 수업", "하계 계절학기", "동계학기"):
            with self.subTest(season=season):
                question = f"{season} 수강 취소는 언제까지야?"
                self.assertFalse(drops_a_course(question))
                self.assertIn("변경", search_query(question).split())


class SeasonWordTests(unittest.TestCase):
    """계절수업 절은 등록금을 수강료라고, 결석 이야기를 출석으로, 다시 듣는 일을 재수강이라고 적는다."""

    def test_only_questions_about_the_season_get_the_words(self):
        for term, questions in (
            ("출석", ("결석하면 어떻게 돼?", "하루 빠지면?", "한 번 빠져도 돼?", "이틀 빠질 것 같아", "한 번 빠졌어", "빠진 날이 있어", "하루 빼먹으면?")),
            # 성적 등급을 대고 물으면 어느 학기든 이 말이 붙는다(`test_letter_grades.py`).
            ("재수강", ("떨어진 과목 다시 들을 수 있어?", "다시 듣고 싶어", "다시 수강해도 돼?")),
            ("수강료", ("등록금은 언제 내?", "얼마야?", "한 과목에 얼마예요?", "다 해서 얼마 들어?", "얼마 정도 해요?")),
        ):
            for question in questions:
                for season, added in (("계절학기", True), ("겨울방학에 듣는 수업", True), ("이번 학기", False), ("여름방학", False)):
                    with self.subTest(question=question, season=season):
                        # 몇 번 빠졌는지 말한 질문에는 어느 학기든 「출석」을 보탠다.
                        counted = term == "출석" and counts_absences(question)
                        self.assertEqual(term in search_query(f"{season} {question}").split(), added or counted)
        self.assertNotIn("출석", search_query("계절학기 언제 시작해?"))
        # '얼마'가 돈이 아니라 학점이나 기간을 묻는 말일 때가 있다.
        for question in (
            "학점 얼마까지 돼?", "얼마나 들을 수 있어?", "얼마 동안 해?", "기간이 얼마야?", "출석 얼마 이상 해야 돼?", "출석은 얼마야?", "얼마 전에 신청해?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("수강료", search_query(f"계절학기 {question}").split())

    # 남은 학점을 채워 학교를 마칠 수 있는지 물은 말. 「졸업」이라고 하지 않은 질문이 많다.
    FINISHING = (
        "계절학기 들으면 졸업돼?", "막학기인데 여름 계절로 3학점 메꾸면 끝이야?", "계절 들으면 다음 학기 등록 안 해도 돼?", "8학기째인데 계절 들으면 되나",
        "3학점 모자란데 계절로 때우면 돼?", "두 과목이 비는데 여름 계절 들으면 끝?", "계절 들어도 학점 비지?", "겨울 계절만 들으면 학사모 쓰는 거야?",
        "계절 들으면 다음 학기 다닐 필요 없어?", "학점 덜 땄는데 여름 계절이면 돼?", "추가 등록 말고 계절로 돼?", "계절 들으면 한 학기 더 안 다녀도 돼?",
        "남은 학점 겨울 계절로 털어도 돼?", "계절학기로 부족한 학점 채울 수 있어?", "겨울계절까지 해도 4학점이 빵꾸야",
    )
    OTHER_MATTERS = (
        "계절학기 언제 시작해?", "계절학기 신청은 어떻게 해?", "계절학기 환불돼?", "계절학기 하루에 몇 시간 해?", "계절학기 과목이 폐강되면?", "계절학기 재수강 돼?",
        "계절학기 결석하면?", "계절학기는 몇 학점까지 들어?", "이번 학기 끝나고 계절학기 언제야?",
    )

    def test_filling_up_the_last_credits_looks_for_what_finishing_needs(self):
        # 답은 두 조에 나뉘어 있다. 하나는 「졸업요건」을, 하나는 「졸업소요학점」을 적었다.
        for question in self.FINISHING:
            with self.subTest(question=question):
                self.assertLessEqual({"졸업요건", "졸업소요학점"}, set(search_query(question).split()))
        for question in self.OTHER_MATTERS:
            with self.subTest(question=question):
                self.assertFalse({"졸업요건", "졸업소요학점"} & set(search_query(question).split()))
        # 계절학기를 말하지 않은 줄에는 붙이지 않는다.
        self.assertFalse({"졸업요건", "졸업소요학점"} & set(search_query("3학점 모자란데 어떡해?").split()))
        # 졸업사정의 조에서 등록할 학기 수는 앞 조각에 있다. 두 말은 뒤 조각에 있어서 함께 찾으면 앞 조각이 밀려난다.
        self.assertFalse({"졸업요건", "졸업소요학점"} & set(search_query("계절학기로 채우면 졸업사정은 통과돼?").split()))

    def test_the_article_on_finishing_is_not_crowded_out(self):
        # 계절수업을 더 여러 번 적은 다른 조가 앞서면 다섯 안에 들지 못한다. 마치는 일은 맨 끝의 한 조만 적었다.
        source = "제1장 가상 계절수업\n" + "\n".join(
            f"제{number}조({name}) 계절수업의 {name}은 별빛 위원회가 정한다. 계절수업마다 {name}을 새로 적는다."
            for number, name in enumerate(("수강료", "수업시간", "시험자격", "교과목개설", "강사료", "예산운영"), 1)
        ) + "\n제7조(수강대상자) 달빛 휴학생이 계절수업으로 졸업요건을 채우더라도 한 학기를 더 다닌다."
        retrieve = BM25Retriever(chunk_articles(source)).retrieve
        for question in self.FINISHING:
            with self.subTest(question=question):
                self.assertIn("제7조(수강대상자)", [hit.chunk.article_path for hit in retrieve(search_query(question))])

    def test_when_a_student_filling_up_credits_graduates(self):
        for question in ("여름 계절로 학점 채우면 졸업은 언제야?", "계절학기 들으면 언제 졸업해?", "여름학기 졸업 되나요?"):
            with self.subTest(question=question):
                self.assertIn("후기졸업", search_query(question).split())
        for question in ("계절학기 들으면 졸업돼?", "졸업은 언제야?", "계절학기 언제 해?", "겨울 계절로 6학점 듣고 나머지는 언제 들어야 졸업해?",
                         "남은 계절수업은 언제 듣고 졸업해?", "계절학기를 언제 수강해야 졸업해?"):
            with self.subTest(question=question):
                self.assertNotIn("후기졸업", search_query(question).split())

    def test_comparing_what_the_season_and_one_more_semester_cost(self):
        for question in (
            "3학점 남았는데 초과학기랑 계절 중에 뭐가 더 싸요?", "계절이랑 추가학기 중에 뭐가 싼지 궁금해", "돈 아끼려면 계절이 나아 초과학기가 나아?", "9학기 등록이랑 여름계절이랑 뭐가 비싸?",
            "한 학기 더 다니는 거랑 계절이랑 비용 차이 커?", "초과학기보다 계절이 저렴해?", "초과학기보다 계절이 더 쌈?", "9학기 가는 거랑 계절이랑 돈만 보면 뭐가 나아?",
            "막학기인데 추가 등록하는 비용이 계절보다 비싼 편이야?", "초과학기 6학점이랑 계절 6학점 가격 비교 좀", "9학기 등록이랑 계절 중에 싼걸로 하려고",
            "초과학기 등록금이랑 계절 수강료 중에 어느 쪽이 부담이 덜해?", "졸업이 급해.\n계절이 추가학기보다 싸?",
            "계절도 9학기 등록금처럼 6분의 1만 내?", "초과학기는 등록금이 학점마다 다르다던데 계절 수강료도 똑같이 계산해?",
            "초과학기 안 가고 계절로 때우는 게 돈 덜 드는 거 맞아?", "돈 생각하면 계절이 이득이야 초과학기가 이득이야?", "추가로 학기 등록하면 비싸? 계절이 더 저렴하면 그걸로 하려고",
            "방학 때 계절 듣고 끝내기랑 9학기 등록하기 중에 뭐가 덜 깨져?",
        ):
            with self.subTest(question=question):
                self.assertTrue(weighs_the_cost(question))
                self.assertLessEqual({"등록금", "해당액", "수강료"}, set(search_query(question).split()))
        for question in (
            "초과학기가 계절보다 비쌀까?", "초과학기가 계절보다 비쌈?", "계절이 초과학기보다 비싼가?", "10학기 등록이랑 계절이랑 비용 차이 커?", "초과학기랑 계절 뭐가 돈 많이 들어?",
            "초과학기랑 계절 어느 쪽이 돈 많이 들어?", "초과학기랑 계절 중에 돈 많이 드는 건?", "초과학기보다 계절이 돈 많이 들어?", "초과학기랑 계절 중에 뭐가 부담이 적어?",
        ):
            with self.subTest(question=question):
                self.assertTrue(weighs_the_cost(question))
        for question in ("등록금보다 계절 수강료가 비싸다던데 진짜야?", "계절 6학점이랑 등록금이랑 뭐가 더 비싸?", "등록금하고 계절 수강료하고 뭐가 비싸?"):
            with self.subTest(question=question):
                self.assertTrue(weighs_the_cost(question))
        for question in (
            "계절학기 비싸?", "외국인은 계절학기가 더 비싼가요?", "초과학기에 계절 들어도 돼?", "3학년 2학기인데 계절학기 비용이 부담돼", "19학기 등록보다 계절이 비용이 덜 들어?",
            "초과학기보다 계절 때 용돈 벌기 쉬워?", "9학기째인데 계절학기 돈 언제 내?", "9학기째인데 계절 수강료 얼마야?", "초과학기 다니는데 계절 수강료도 돈 나눠 내도 돼?",
        ):
            with self.subTest(question=question):
                self.assertFalse(weighs_the_cost(question))
                self.assertNotIn("등록금", search_query(question).split())
        for question in (
            "초과학기 비싸?", "9학기 등록금 부담돼", "한 학기 더 다니는 비용이랑 전과 중에 뭐가 나아?", "겨울계절 돈 언제 내? 등록금이랑 한꺼번에 내도 돼?",
        ):
            with self.subTest(question=question):
                self.assertFalse(weighs_the_cost(question))
        for question in ("계절학기 싸강이야?", "계절학기 때 도시락 싸도 돼?", "계절학기에 친구랑 싸우면 어떻게 돼?", "계절학기 신청할 때 눈치싸움 해?"):
            with self.subTest(question=question):
                self.assertNotIn("수강료", search_query(question).split())

    def test_an_added_semester_is_read_as_the_word_on_the_list(self):
        for question in ("추가학기 비싸?", "추가 학기 몇 번까지 돼?"):
            with self.subTest(question=question):
                self.assertIn("초과학기", search_query(question).split())

    def test_aid_for_a_student_who_puts_off_graduation(self):
        for question, added in (
            ("학위취득 유예했는데 교내장학금 신청해도 돼요?", True), ("졸유하면 장학금 나와?", True), ("졸업 미루면 국장 못 받아?", True), ("졸업을 늦춘 학생도 장학금 줘?", True), ("졸업 미뤄도 성적장학금 돼?", True),
            ("졸업 미루지 않고 장학금 받으려면?", False), ("등록금 납부 유예하면 장학금 못 받아?", False), ("입영 유예했는데 장학금 돼?", False), ("졸업유예하면 등록금 내?", False), ("졸업하면 장학금 돌려줘?", False), ("장학금 신청 미루면 어떻게 돼?", False),
        ):
            with self.subTest(question=question):
                self.assertEqual("자격제한" in search_query(question).split(), added)
                if "장학" in question or "국장" in question:
                    self.assertEqual(puts_off_graduation(question), added)

    def test_aid_for_a_student_who_drops_a_course(self):
        for question, added in (
            ("수강신청 정정기간에 과목 하나 빼면 장학금에 영향 있어요?", True), ("과목 하나를 취소하면 장학금을 받지 못하나요?", True), ("장학금 받는 중인데 수강 철회해도 괜찮아요?", True), ("드랍하면 국장 못 받아?", True),
            ("한 과목 덜 들으면 성장금 안 나와?", True), ("수업 하나 포기하면 장학금 끊겨?", True),
            ("수업 빼먹으면 장학금 못 받아?", False), ("수업 빼면 장학금 못 받아?", False), ("과목 하나 뺐는데 장학금 언제 나와?", False), ("과목 빼고 휴학하면 장학금 못 받아?", False), ("재수강하려고 과목 뺐는데 장학금 돼?", False),
            ("계절학기 과목 취소하면 장학금 못 받아?", False), ("과목 하나 빼면 평점 몇이어야 장학금 나와?", False), ("과목 하나 빼려면 어떻게 해?", False), ("장학금 신청 취소하려면?", False),
        ):
            with self.subTest(question=question):
                self.assertEqual("자격제한" in search_query(question).split(), added)
        # 옮긴 질문은 첫 줄에서 읽는다.
        self.assertIn("자격제한", search_query("과목 하나를 취소하면 장학금을 받지 못하나요?\n수강신청 변경 장학금").split())

    def test_the_fee_from_the_ninth_semester_is_looked_for_by_its_own_word(self):
        # 건축학전공은 10학기까지 전액을 내서, 10학기째의 등록금을 물으면 전액을 내는 학기의 항만 찾았다.
        for question, added in (
            ("10학기째인데 2학점만 신청했어. 학비 얼마야?", True), ("9학기 등록금은 학점만큼만 내?", True), ("12 학기째 수업료 얼마?", True), ("8학기째 등록금 얼마야?", False), ("10학기째인데 몇 학점 들어야 해?", False),
            ("9학기째인데 장학금으로 등록금 내?", False), ("9학기째 졸업유예하면 등록금 얼마?", False), ("9학기에 계절학기 들으면 등록금 내?", False), ("석사 9학기 등록금 얼마야?", False), ("9학기째 등록금 환불돼?", False),
        ):
            with self.subTest(question=question):
                self.assertEqual("해당액" in search_query(question).split(), added)
        # 8학기까지는 몇 학점을 들어도 전액이라는 항에만 「관계없이」가 있다. 9학기부터의 항만 찾으면 2학년에게 맞는 답이 없다.
        for question, added in (
            ("2학년인데 이번에 12학점만 신청했어요. 등록금 덜 내나요?", True), ("신입생 등록금 얼마예요?", True), ("새내기인데 학비 반만 내도 돼?", True), ("4학년 2학기 등록금 전액 내?", True), ("7학기째인데 수업료 줄어?", True),
            ("3학년 때 학점을 적게 들으면 등록금이 깎여요?", True), ("2학년 등록금 언제까지 내?", False), ("등록금 얼마야?", False), ("2학년인데 기숙사비 얼마야?", False), ("9학기째인데 등록금 덜 내?", False), ("5학년인데 등록금 얼마야?", False),
            ("2학년 계절학기 등록금 얼마야?", False), ("3학년인데 장학금으로 등록금 전액 돼?", False), ("4학년인데 초과학기 등록금 얼마야?", False), ("대학원 2학년 등록금 얼마야?", False), ("2학년인데 등록금 얼마 환불돼?", False),
            ("4학년인데 졸업 못 하면 등록금 얼마야?", False), ("2학기 등록금 얼마야?", False), ("5년째 3학년인데 등록금 얼마야?", False), ("4학년인데 9학기째 등록금 얼마야?", False), ("4학년인데 10 학기째 등록금 얼마야?", False),
            ("2학년인데 6학점만 들으면 등록금 깎아줘?", True), ("신입생인데 한 과목만 들으면 등록금 싸져?", True), ("2학년인데 등록금 깎아줘?", False), ("신입생인데 수업료 할인돼?", False),
            ("3학년이고 12학점 듣는데 등록금 언제까지 내?", False),  # 얼마인지 묻지 않았다.
        ):
            with self.subTest(question=question):
                self.assertEqual("관계없이" in search_query(question).split(), added)
        # 몇 학기째인지 말하지 않은 막학기나 남은 학점의 등록금은 두 항이 모두 답이다. 한 항만 찾으면 다른 학기의 학생에게 맞는 답이 없다.
        for question, added in (
            ("막학기인데 등록금 얼마예요?", True), ("막 학기 등록금 전액 내?", True), ("마지막 학기 학비 전부 내요?", True), ("끝학기 수업료 다 내?", True), ("졸업학기 등록금 다 낸대?", True), ("졸업 학기 등록금 다 냄?", True), ("졸업까지 한 과목인데 등록금 반만 내?", True),
            ("졸업 예정이고 학점이 3개일 때 등록금은 얼마인가요?", True), ("졸업예정인데 등록금 반값이야?", True), ("남은 학점이 3학점인데 등록금 절반이야?", True), ("남았던 과목 하나인데 학비 3분의 1이야?", True), ("학점이 조금 남았는데 등록금 덜 내?", True), ("과목 하나 남은 사람 등록금 줄어?", True),
            ("3학점뿐인데 등록금 줄여줘?", True), ("막학기 학비가 얼마나 줄어드나요?", True), ("막학기 등록금 깎아줘?", True), ("막학기 등록금 싸져?", True), ("막학기 등록금 저렴해?", True), ("막학기 등록금 비싸?", True), ("막학기 등록금 똑같아?", True), ("막학기 등록금 그대로야?", True),
            ("학점이 3단위 남았을 때 등록금은 어떻게 계산되나요?", True), ("막학기 등록금은 어떻게 돼요?", True), ("막학기 등록금이 어떻게되는지 알려 주세요", True), ("막학기 등록금은 어떻게 정해져요?", True), ("막학기 등록금 어떻게 내?", False),
            ("막학기 등록금 어디서 내?", False), ("막학기 기숙사비 얼마예요?", False), ("학점 적게 들으면 등록금 얼마예요?", False),
            *((f"막학기에 {other} 등록금 얼마예요?", False) for other in (
                "장학금 받으면", "국장 받으면", "유예하면", "졸업을 미루면", "졸업을 미뤄도", "졸업을 미룬", "계절 들으면", "방학에 내는", "여름에 내는", "겨울에 내는", "대학원", "석사", "박사", "편입생", "환불되는", "반환되는", "돌려받는", "분납하는", "분할하는", "나눠 내는", "나누어 내는", "고지서에",
                "언제까지 내는", "휴학하면", "복수전공이면", "복전이면", "대출받는", "형편이 어려우면", "가난하면", "성적이 좋으면", "평점이 높으면", "장애가 있으면", "유공자면", "보훈 대상이면", "감면받는", "면제받는", "할인되는", "초과로", "추가로", "학기 더 하면", "일 년 더 하면", "더 다니면", "더 다녀야 하는", "더 다닐",
                "졸업을 못 하면", "졸업 시험을 못 보면", "8학기째", "8 학기째", "4학년", "4 학년", "5년째",
            )),
            ("2026년 막학기 등록금 얼마예요?", True), ("막학기 등록금 얼마예요? 졸업할 학점이 모자란지 못 봤어요", True),
        ):
            with self.subTest(question=question):
                self.assertEqual({"관계없이", "해당액"} <= {*everyday_words(question)}, added)
        # 돌아온 학생이 얼마를 내는지 물으면 몇 학점을 들어도 전액이라는 항도 찾는다.
        for question, added in (
            ("휴학했다가 복학하면 등록금 얼마예요?", True), ("복학생은 등록금 전액 내?", True), ("군대에서 돌아오면 학비 얼마야?", True), ("쉬다 돌아와서 내는 수업료 얼마야?", True), ("학교로 돌아온 학생은 등록금 얼마 내?", True),
            ("복학하면 기숙사비 얼마야?", False), ("복학하면 등록금 올라?", False), ("복학할 때 등록금 어디서 내?", False), ("휴학하면 등록금 얼마예요?", False), ("쉬면 등록금 얼마야?", False),
            # 얼마인지 말하지 않고 다시 내는지만 물어도 같다. 이미 냈거나 안 냈다고 말하면 다른 일이다.
            ("휴학하고 돌아오면 등록금 다시 내요?", True), ("복학할 때 등록금 또 내?", True), ("휴학했다가 복학하면 학비 다시내야 하나요?", True), ("복학하면 등록금 내야 해요?", False), ("쉬다 돌아와서 등록금 다시 내?", True), ("쉬다 돌아온 학생은 등록금 또 내?", True), ("복학하면 수업료 다시 내?", True), ("휴학하면 등록금 또 내?", False), ("복학하고 또 내년에 쉬면 등록금은?", False),
            ("휴학 전에 등록금 냈는데 복학하면 또 내야 해요?", False), ("휴학 전에 낸 등록금 복학하면 또 내요?", False), ("등록금 내고 휴학하면 복학할 때 또 내요?", False), ("학비 다 내놓고 휴학했는데 복학할 때 또 내야 하나요?", False), ("등록금 안 내고 휴학했는데 복학하면 내야 돼요?", False),
            ("이번 등록금 안 내면 복학할 때 다시 내요?", False), ("등록금 납부했는데 복학할 때 다시 내요?", False), ("등록금 납부한 학기에 쉬면 복학할 때 다시 내요?", False), ("등록금 지불했는데 복학할 때 다시 내요?", False), ("등록금 지불한 학기에 쉬면 복학할 때 다시 내요?", False), ("학비 납부했는데 쉬다 돌아와서 또 내야 해?", False), ("학비 납부한 학기에 쉬다 돌아와서 내야 해?", False), ("학비 지불했는데 쉬다 돌아와서 내야 해?", False), ("학비 지불한 학기에 쉬다 돌아와서 내야 해?", False), ("이번 등록금 안내면 복학할 때 다시 내요?", False), ("복학할 때 등록금 어디에 다시 내요?", False), ("복학하면 기숙사비 다시 내요?", False), ("휴학하면 등록금 내야 해요?", False), ("휴학 전에 냈지만 복학하면 등록금 얼마예요?", True),
            # 「복학」이라고 적지 않으면 복학의 조들이 등록금의 항을 밀어낸다. 그때는 내야 하는지만 물어도 더한다.
            ("육아휴학 끝나고 돌아오면 등록금 내야 하나요?", True), ("쉬다가 돌아와도 수업료 내야 해?", True), ("전역하고 학교로 돌아가면 수업료 내야 해?", True), ("한 학기 쉬고 돌아가면 등록금 내야 해요?", True), ("쉬다 돌아갈 때 학비 내나요?", True), ("쉬다 돌아온 학생도 등록금 내야 돼?", True),
            ("쉬다가 돌아오면 기숙사비 내야 해?", False), ("등록금 냈는데 쉬다 돌아오면 내야 해?", False), ("쉬다 돌아오면 등록금 어디에 내야 해?", False), ("쉬다 돌아오면 등록금 언제 내야 해?", False), ("본국으로 돌아가면 이번 학기 등록금 내야 해?", False), ("쉬다 돌아오면 장학금으로 등록금 내나요?", False), ("쉬다 돌아오면 국장으로 등록금 내나요?", False),
            ("휴학했다가 복학해서 돌아오면 등록금 내야 해?", False), ("쉬면 등록금 내야 해?", False), ("쉬다 돌아오면 등록금 바뀌나?", False),
            ("학비 낸 뒤에 쉬다 돌아오면 내야 해?", False), ("학비 내고 쉬다 돌아오면 내야 해?", False), ("학비 다 내놓고 쉬다 돌아오면 내야 해?", False), ("학비 안 내면 쉬다 돌아와서 내야 해?", False), ("학비 안내면 쉬다 돌아와서 내야 해?", False),
            *((f"복학해서 {other} {asks}", False) for asks in ("등록금 얼마야?", "등록금 다시 내?") for other in (
                "장학금 받으면", "국장 받으면", "졸업유예하면", "계절학기 들으면", "대학원이면", "석사면", "박사면", "환불받는", "반환받는", "돌려받는", "분납하는", "분할하는", "나눠 내는", "나누어 내는", "언제까지 내는",
            )),
        ):
            with self.subTest(question=question):
                self.assertEqual("관계없이" in search_query(question).split(), added)
        # 옮긴 외국어 질문은 두 줄이다. 이미 냈다는 말이 빠졌을 수 있어, 얼마인지 물은 것에만 붙인다.
        for asked, added in (("휴학 후 복학할 때 등록금을 다시 내야 하나요?", False), ("육아휴학이 끝나고 돌아오면 등록금을 내야 하나요?", False), ("휴학했다가 복학하면 등록금은 얼마인가요?", True)):
            with self.subTest(asked=asked):
                self.assertEqual("관계없이" in search_query(f"{asked}\n복학 등록금").split(), added)
                self.assertNotIn("관계없이", search_query(asked, spoken=False).split())
        self.assertIn("관계없이", search_query("휴학하고 돌아오면 등록금 다시 내요?\n").split())
        self.assertLessEqual({"복학", "관계없이"}, {*search_query("쉬다가 돌아오면 수업료 내야 해?").split()})  # 다른 말은 그대로 둔다.
        # 찾은 항을 근거로 받을 때도 같은 말로 본다. 그 항에는 「학비」도 「복학」도 없다.
        whole = chunk("③ 10학기 이하인 학생은 신청한 학점 수에 관계없이 가상 전액을 낸다.", "제5조(가상 납입금)")
        for question, sent in (
            ("휴학했다가 복학하면 학비 다시 내야 하나요?", True), ("쉬다가 돌아오면 수업료 내야 해?", True), ("복학하면 학비 올라?", False), ("휴학 후 복학할 때 학비를 다시 내야 하나요?\n복학 학비", False),
        ):
            with self.subTest(question=question):
                self.assertIs(is_ai_candidate(question, whole), sent)
        # 등록금이 바뀌는지 물으면 학기마다 정해 알린다는 항의 말로도 찾는다.
        for question, added in (
            ("1년 쉬다가 오면 등록금 바뀌어?", True), ("좀 쉬면 학비 바뀔까?", True), ("쉬면 수업료가 바뀝니까?", True), ("쉬는 동안 등록금 오르나요?", True), ("쉬면 등록금 또 오를까?", True), ("쉬면 등록금이 오릅니까?", True), ("쉬는 동안 등록금 인상돼?", True),
            ("한 학기 휴학하면 등록금 올라?", True), ("다음 학기에 등록금 달라져?", True), ("2025학년도에 쉬면 등록금 올라?", True), ("2019학기 등록금 올라?", True), ("등록금이 올라서 한 학기 쉬고 싶어", False), ("등록금이 달라서 좀 쉬려고", False), ("한 학기 쉬면 기숙사비 올라?", False),
            ("복학하면 등록금 올라?", False), ("전과하면 등록금 바뀌어?", False), ("2학년 되면 등록금 올라?", False),
            *((f"쉬다 와서 {other} 등록금 달라져?", False) for other in (
                "장학금 받으면", "국장 받으면", "유예하면", "계절학기면", "대학원", "석사", "박사", "환불받을", "반환받을", "분납하면", "초과하면", "추가로 내는", "못 졸업하면", "학점 줄이면", "한 과목이면", "하나만 들으면", "하나만 듣는데", "하나만 듣고",
                "막학기", "수료하면", "복수전공하면", "복전하면", "부전공하면", "연계전공하면", "융합전공하면", "9학기째", "10 학기째", "5학년은", "6년째인데",
            )),
        ):
            with self.subTest(question=question):
                self.assertEqual({"등록금액", "공고"} <= {*everyday_words(question)}, added)
        # 학점을 말하지 않고 깎아 달라고만 하면 감면을 물은 것이다. 「신입생인데 등록금 깎아줘?」에 감면의 조를 찾지 못했다.
        for question, added in (
            ("신입생인데 등록금 깎아줘?", True), ("편입생인데 학비 좀 깎아 주나요?", True), ("등록금 할인되는 사람 있어?", True), ("수업료 싸게 내는 방법 있어?", True), ("학비 저렴하게 다니는 방법", True),
            ("2학년인데 6학점만 들으면 등록금 깎아줘?", False), ("한 과목만 들으면 등록금 깎여?", False), ("장학금 받으면 등록금 깎여?", False), ("9학기째인데 등록금 깎아줘?", False), ("초과학기 등록금 할인돼?", False),
            ("졸업유예하면 등록금 깎아줘?", False), ("계절학기 등록금 할인돼?", False), ("대학원 등록금 깎아줘?", False), ("등록금 얼마야?", False), ("기숙사비 깎아줘?", False),
        ):
            with self.subTest(question=question):
                self.assertEqual("감면" in search_query(question).split(), added)
        for question, added in (("학점등록제 있어요?", True), ("학점별 등록제인가요?", True), ("학점별 등록금 알려줘", False), ("학점 등록 언제 해?", False)):
            with self.subTest(question=question):
                self.assertEqual("해당액" in search_query(question).split(), added)

    def test_only_credits_that_count_look_for_the_article_on_grades(self):
        for question, added in (("계절학기 학점 인정돼?", True), ("다른 학교 계절학기 들어도 인정돼?", True), ("계절학기 결석하면 출석 인정돼?", False), ("계절학기 예비군도 공결로 인정돼?", False), ("이번 학기 학점 인정돼?", False)):
            with self.subTest(question=question):
                self.assertEqual("성적인정" in search_query(question).split(), added)

    def test_staying_longer_is_read_as_an_extra_semester_only_when_aid_is_asked(self):
        for question in (
            "졸업 요건 못 채워서 1년 더 다니는데 장학금 돼?", "제때 졸업 못 해서 한 학기 더 듣는데 교내장학금은 받을 수 있나", "두 학기 더 다녀야 하는데 장학금 나와?",
            "장학금 받고 있는데 한 학기만 더 다니면 끊겨?", "졸업 못 해서 한 학기 더 들으면 장학금 못 받아?", "이 년 정도 더 다닐 것 같은데 장학금은?",
        ):
            with self.subTest(question=question):
                self.assertIn("초과학기", search_query(question).split())
        for question in (
            "한 학기 더 다니면 등록금 얼마야?", "1년 더 다니면 등록금 또 내?", "계절학기 하나 더 들으면 장학금 돼?", "여름 계절을 두 학기 더 들으면 장학금 돼?", "이번 학기에 한 과목 더 들으면 장학금 돼?", "3학점 더 들으면 장학금 돼?",
            "한 학기 더 쉬면 장학금 끊겨?", "한 학기 장학금 더 받고 싶어",
        ):
            with self.subTest(question=question):
                self.assertNotIn("초과학기", search_query(question).split())

    def test_a_foreign_question_keeps_the_season_its_search_words_lost(self):
        for question in (
            "Can I retake it in the Summer  Session?", "winter semester fee", "a seasonal course", "summer classes",
            "之前的课能在暑期学期重修吗", "寒假的课怎么退", "冬季学期", "季节学期", "暑假修的课",
            "可以先上暑期班吗", "寒假能先修课吗", "暑假想修两门课", "寒假可以上课吗", "暑假期间能不能提前修课", "समर की क्लास", "विंटर के कोर्स",
            "समर सेमेस्टर की फ़ीस", "विंटर क्लास", "सीज़नल सेमेस्टर", "ग्रीष्मकालीन सत्र", "समर में कितने क्रेडिट",
            "गर्मी की छुट्टियों वाला कोर्स", "सर्दियों की छुट्टियों में होने वाली क्लास", "विंटर वेकेशन वाली क्लास", "समर ब्रेक के कोर्स", "सर्दी की छुट्टी वाले सेमेस्टर",
        ):
            for written in (question, normalize("NFC", question), normalize("NFD", question)):
                with self.subTest(question=written):
                    # 계절만 남고 수업이라는 말이 빠진 검색어에도 붙인다. 「겨울방학」만으로는 계절수업의 조문을 찾지 못한다.
                    for words in ("재수강", "겨울 재수강", "겨울방학 결석", "하계 재수강"):
                        self.assertEqual(keep_season(written, words), f"계절학기 {words}")
                    # 계절학기를 말한 검색어는 그대로 둔다.
                    for words in ("계절수업 재수강", "여름학기 재수강", "겨울학기 재수강", "하계학기 재수강", "동계 수업 결석"):
                        self.assertEqual(keep_season(written, words), words)
        for question in (
            "Can I retake it?", "Is the library open in summer?", "summer vacation", "a winter internship", "midsummer sessions",
            "可以重修吗", "暑假图书馆开门吗", "冬天很冷", "寒假能提前选课吗", "寒假课外活动", "寒假可以在网上选课吗",
            "寒假结束后什么时候上课", "暑假结束晚回来一周上不了课算缺勤吗",
            "समर की छुट्टी", "विंटर के बाद कोर्स बदल सकते हैं?", "क्या मैं दोबारा ले सकता हूँ?", "समर कैंप", "समर में लाइब्रेरी",
            "गर्मी की छुट्टियों के बाद क्लास कब शुरू होगी?", "गर्मी की छुट्टियों में इंटर्नशिप", "सर्दियों की छुट्टी कब से है?",
        ):
            with self.subTest(question=question):
                self.assertEqual(keep_season(question, "재수강"), "재수강")

    def test_the_season_is_searched_by_the_word_the_rules_use_however_it_is_written(self):
        seasonal = chunk("가상의 계절수업은 달빛 아래에서 한다.", "제1조")
        for question in (
            "여름계절학기 언제야?", "동계계절학기 언제야?", "여름계절 신청돼?", "겨울계절로 가상 학점 채워도 돼?", "계절 듣고 싶어",
            "하계학기에는 언제 시작해?", "겨울 수업 언제야?", "여름에 듣는 수업은 언제야?", "여름방학에 듣는 과목은?", "계절학기며칠듣다취소하면 얼마돌려받아요",
            "여름방학 때 들을 수 있어?", "겨울방학에 들어도 돼?", "겨울방학에 미리 들을 수 있어?", "겨울방학에 선행 수강 돼?", "여름방학 수강 돼?", "겨울방학 때 강의 있어?", "여름방학 학점 몇이야?",
            "방학에 수업 들을 수 있어?", "방학 때 듣는 수업 환불돼?", "방학에도 수업해?", "방학에 열리는 과목은 언제 신청해?", "방학 때 재수강 돼?",
            "여름방학에 9학점 들어도 돼?", "겨울방학에 최대 몇 학점 돼?", "방학에 몇 과목까지 들을 수 있어?",
            "여름에 들을 수 있는 수업 있어?", "겨울에 수업 열려?", "여름방학에 전공 들을 수 있어?", "방학에 교양 과목 들어도 돼?", "방학에 뭐 들을 수 있어?",
        ):
            with self.subTest(question=question):
                self.assertIn("계절수업", search_query(question).split())
                self.assertTrue(is_ai_candidate(question, seasonal))
        for question in (
            "이번 학기 언제야?", "여름방학 언제야?", "겨울에 신청돼?",
            # 방학에 「들어가는」 날과, 방학에 하지만 계절학기가 아닌 일
            "여름방학 언제 들어가?", "여름방학은 언제부터 들어가요?", "겨울방학 들어가기 전에 신청돼?", "겨울방학 들어간 뒤에 신청돼?",
            "여름방학 들어갈 때 신청돼?", "여름방학 때 들어온 편입생인데 신청돼?", "여름방학때 들어 온 편입생인데 신청돼?", "겨울방학에 들어왔는데 신청돼?", "겨울방학 들어갔는데 신청돼?",
            "겨울방학 때 수강신청 놓치면?", "겨울방학 때 미리 수강신청 돼?", "겨울방학에 수강 신청하는 거야?", "여름방학에 학점교류 가도 돼?", "겨울방학에 학점 교류 신청돼?",
            "겨울방학에 강의실 쓸 수 있어?", "여름방학에 강의평가 해?",
            "방학 언제야?", "방학은 몇 주야?", "방학 때 몇 시까지 열어?", "방학 들어가기 전에 신청돼?", "방학 때 휴학 신청돼?", "방학 중에 다음 학기 수강신청 해?", "방학 때 강의계획서 볼 수 있어?",
            "방학 때 학점 이의신청 돼?", "방학 때 학점은행제로 들은 거 인정돼?", "방학 때 학점 인정되는 활동 있어?",
            # 다음 학기에 들을 것을 방학에 고르는 일
            "방학 때 과목 뭐 들을지 정하고 싶은데 언제 나와?", "방학에 과목 고르려면 언제 봐?",
        ):
            with self.subTest(question=question):
                self.assertNotIn("계절수업", search_query(question).split())
                self.assertFalse(is_ai_candidate(question, seasonal))
        # 수업을 듣지 않거나 수업이 없다는 말이다. 질문에 「수업」이 있으므로 찾는 말만 본다.
        for question in ("방학에 수업 안 듣고 인턴해도 돼?", "방학 동안 수업 없는데 휴학 신청돼?", "방학 때 수업이 없으면 뭐 해?"):
            with self.subTest(question=question):
                self.assertNotIn("계절수업", search_query(question).split())

    def test_a_long_run_of_digits_is_judged_at_once(self):
        # 학점 수를 읽는 꼴이 숫자를 여러 갈래로 나누어 보면, 이런 글 하나에 서버가 멈춘다.
        self.assertNotIn("계절수업", search_query("방학 " + "1" * 300).split())

    def test_a_very_long_line_is_read_at_once(self):
        # 줄 끝까지 되풀이해 살피면 이런 글 하나에 4초쯤 걸린다.
        for run in ("학점되", "학교 ", "석사 ", "졸업을 미 ", "하루 못 ", "증명서 돈 "):
            with self.subTest(run=run):
                started = perf_counter()
                everyday_words((run * 20_000)[:20_000])
                self.assertLess(perf_counter() - started, 0.5)

    def test_only_questions_about_money_in_the_season_get_the_word(self):
        for question, added in (
            ("계절학기 등록금 얼마야?", True), ("여름학기 들으려면 돈 얼마 내?", True), ("겨울 수업 학비", True),
            # '얼마'는 학점을 물을 때도 쓰고, 학기의 등록금은 그대로 등록금이다.
            ("계절학기 학점 얼마나 들을 수 있어?", False), ("등록금 얼마야?", False), ("여름 방학에 등록금 내?", False),
        ):
            with self.subTest(question=question):
                self.assertEqual("수강료" in search_query(question).split(), added)


class CancelledClassTests(unittest.TestCase):
    """「수업 취소」는 학생이 과목을 빼는 일이기도 하고 교수가 수업을 쉰 일이기도 하다. 두 쪽을 다 찾는다."""

    def test_a_class_the_school_cancelled_is_also_searched_as_a_cancelled_lecture(self):
        for question in (
            "수업 취소되면 보충해?", "수업 취소야?", "강의 취소 돼?", "교수님이 강의를 취소했는데 어떻게 해?",
        ):
            with self.subTest(question=question):
                words = search_query(question).split()
                self.assertIn("휴강", words)
                self.assertIn("수강신청", words)

    def test_a_course_the_student_drops_is_not(self):
        for question in ("수강신청 취소 언제까지 돼?", "과목 취소하고 싶어", "신청한 수업 취소할 수 있어?", "수업 하나 빼도 돼?", "별빛 예약 취소돼?",
                         "교수님 수업 취소하고 싶은데 언제까지 돼?", "교수님 강의 취소할 수 있어?", "교수님 수업 취소하는 방법"):
            with self.subTest(question=question):
                self.assertNotIn("휴강", search_query(question).split())


class SupportTests(unittest.TestCase):
    def test_every_core_word_must_be_in_the_chunk(self):
        late = chunk(Q_ARTICLE_12_2, "제12조의2(별빛 열람 연장)")
        self.assertTrue(is_supported("보름날에 별빛 열람실은 언제까지 여나요", late))
        self.assertFalse(is_supported("별빛 열람실 휴학", late))
        self.assertFalse(is_supported(LEAVE_QUESTION, late))

    def test_spacing_in_the_chunk_does_not_matter(self):
        tie = chunk(Q_TIE, "제30조(모래 시계)")
        for query in ("모래시계", "모래 시계", "시계 모래"):
            with self.subTest(query=query):
                self.assertTrue(is_supported(query, tie))

    def test_paragraph_chunk_counts_its_article_title(self):
        second = chunk(f"{SPLIT_TITLE}\n{Q_SPLIT_SECOND}", f"{SPLIT_TITLE} ②")
        self.assertTrue(is_supported("구름 대출 무지개책", second))

    def test_number_only_question_needs_the_same_article_number(self):
        twelve = chunk(Q_ARTICLE_12, "제12조(별빛 열람)")
        twelve_two = chunk(Q_ARTICLE_12_2, "제12조의2(별빛 열람 연장)")
        self.assertTrue(is_supported("제12조", twelve))
        self.assertFalse(is_supported("제12조", twelve_two))
        self.assertTrue(is_supported("제12조의2", twelve_two))
        self.assertFalse(is_supported("제12조의2", twelve))
        self.assertTrue(is_supported("제12조는 무엇인가요", twelve))

    def test_number_beside_missing_topic_is_not_supported(self):
        twelve = chunk(Q_ARTICLE_12, "제12조(별빛 열람)")
        self.assertFalse(is_supported("제12조 휴학", twelve))
        self.assertTrue(is_supported("제12조 별빛", twelve))

    def test_question_without_core_word_or_number_is_not_supported(self):
        first = chunk(Q_PARTICLE, "제3조(달빛 열람)")
        for query in ("누가 내주나요", "", "\n"):
            with self.subTest(query=query):
                self.assertFalse(is_supported(query, first))

    def test_each_line_of_a_photo_query_is_judged_alone(self):
        # 사진 질문은 질문과 판독문을 줄바꿈으로 잇는다. 한 줄만 통과해도 받는다.
        first = chunk(Q_PARTICLE, "제3조(달빛 열람)")
        self.assertTrue(is_supported("어떤 서류가 필요해요?\n달빛열람증", first))
        self.assertFalse(is_supported("어떤 서류가 필요해요? 달빛열람증", first))
        self.assertFalse(is_supported("어떤 서류가 필요해요?\n얼룩말 풍금", first))


class SupportedSearchTests(unittest.TestCase):
    def test_leave_question_reaches_an_unrelated_article_without_the_check(self):
        # 원인 확인: 검색기만 쓰면 조사 '까지'가 겹친 제12조의2가 1위로 나온다.
        retriever = BM25Retriever(demo_chunks())

        hits = retriever.retrieve(LEAVE_QUESTION)

        self.assertTrue(hits)
        self.assertEqual(hits[0].chunk.article_path, "제12조의2(별빛 열람 연장)")
        self.assertEqual(keep_supported(retriever.retrieve)(LEAVE_QUESTION), [])

    def test_first_supported_candidate_is_kept_in_rank_order(self):
        unrelated = SimpleNamespace(chunk=chunk(Q_ARTICLE_12_2, "제12조의2(별빛 열람 연장)"))
        first = SimpleNamespace(chunk=chunk(Q_TIE, "제30조(모래 시계)"))
        second = SimpleNamespace(chunk=chunk(Q_TIE, "제30조(모래 시계)"))
        queries = []

        def search(query):
            queries.append(query)
            return [unrelated, first, second]

        kept = keep_supported(search)("모래시계를 언제까지 뒤집나요")

        self.assertEqual(queries, ["모래시계를 언제까지 뒤집나요"])
        self.assertEqual(len(kept), 2)
        self.assertIs(kept[0], first)
        self.assertIs(kept[1], second)

    def test_photo_query_keeps_the_article_matching_the_recognized_line(self):
        search = keep_supported(BM25Retriever(demo_chunks()).retrieve)

        hits = search("어떤 서류가 필요해요?\n달빛열람증")

        self.assertTrue(hits)
        self.assertEqual(hits[0].chunk.article_path, "제3조(달빛 열람)")


class AppAnswerTests(unittest.TestCase):
    def ask(self, app, question):
        response = call_app(app, "POST", CHAT, json_body={"message": question})
        self.assertEqual(response.status, 200)
        return response.json()

    def assert_held(self, app, question):
        body = self.ask(app, question)
        self.assertIs(body["answered"], False)
        self.assertEqual(body["answer"], UNANSWERABLE_TEXT)
        self.assertEqual(body["citations"], [])

    def assert_cited(self, app, question, document, article_path, snippet):
        body = self.ask(app, question)
        self.assertIs(body["answered"], True)
        self.assertEqual(body["answer"], snippet)
        self.assertEqual(body["citations"], [{
            "article_path": article_path,
            "document": document["document_title"],
            "effective_date": document["effective_date"].isoformat(),
            "snippet": snippet,
            "source_url": document["source_url"],
        }])

    def test_demo_app_holds_questions_outside_the_regulation(self):
        app = create_demo_app()
        for question in HELD_QUESTIONS:
            with self.subTest(question=question):
                self.assert_held(app, question)

    def test_demo_app_keeps_answering_reworded_questions(self):
        app = create_demo_app()
        document = {
            "document_title": DOCUMENT_TITLE,
            "effective_date": EFFECTIVE_DATE,
            "source_url": None,
        }
        for question, article_path, snippet in KEPT_DEMO_QUESTIONS:
            with self.subTest(question=question):
                self.assert_cited(app, question, document, article_path, snippet)

    def test_multi_document_app_holds_questions_outside_the_regulations(self):
        app = create_regulations_app([OBSERVATORY, WOODSHOP])
        for question in (*HELD_QUESTIONS, "달무리 망원경 휴학"):
            with self.subTest(question=question):
                self.assert_held(app, question)

    def test_multi_document_app_keeps_answering_from_each_document(self):
        app = create_regulations_app([OBSERVATORY, WOODSHOP])
        cases = (
            ("망원경은 며칠 전에 예약하나요", OBSERVATORY, "제1조(망원경 예약)", OBSERVATORY_BOOKING),
            ("별지도를 며칠 동안 빌리나요", OBSERVATORY, "제2조(별지도 대여)", OBSERVATORY_MAP),
            (
                "그믐날에 관측실은 언제까지 여나요",
                OBSERVATORY,
                "제3조(관측 연장)",
                OBSERVATORY_LATE,
            ),
            ("대패는 누가 내어 주나요", WOODSHOP, "제1조(대패 사용)", WOODSHOP_PLANE),
            ("제1조 대패", WOODSHOP, "제1조(대패 사용)", WOODSHOP_PLANE),
        )
        for question, document, article_path, snippet in cases:
            with self.subTest(question=question):
                self.assert_cited(app, question, document, article_path, snippet)

    def test_apps_send_only_the_cleaned_query_to_the_retriever(self):
        original = BM25Retriever.retrieve
        queries = []

        def recording(retriever, query, top_k=5, **options):
            queries.append(query)
            return original(retriever, query, top_k, **options)

        with mock.patch.object(BM25Retriever, "retrieve", recording):
            demo = create_demo_app()
            several = create_regulations_app([OBSERVATORY, WOODSHOP])
            built = build_regulations_retrieval([OBSERVATORY, WOODSHOP])
            for app in (demo, several):
                with self.subTest(app=app):
                    queries.clear()
                    self.assert_held(app, GRADUATION_QUESTION)
                    self.assertEqual(queries, ["졸업 학점 이수 졸업학점 졸업몇 몇학점"])
            queries.clear()
            relaxed = built.chat_retrieval.build_result(
                "망원경은 며칠 전에 예약해야 하나요", None, relaxed=True
            )

        self.assertEqual(queries, ["망원경 전에 예약"])
        self.assertEqual(
            [c["article_path"] for c in relaxed["citations"]][:1], ["제1조(망원경 예약)"]
        )

    LEAVE = {
        "source": "\n".join((
            "제1조(휴학시기) 가상의 휴학은 별빛 기간에 한다. 달빛휴학원을 낸다.",
            "제2조(구름신청 취소) 가상의 휴학을 한 사람의 구름 신청은 지운다. "
            + "종이배와 종이학을 접어 창가에 둔다. " * 12,
            "제3조(등대 놀이) 종을 울린다.",
            "제4조(달빛 놀이) 가상의 달빛 신청은 밤에, 별빛 신청은 새벽에 한다.",
        )),
        "document_title": "가상 구름 휴학 규정",
        "effective_date": date(2099, 7, 8),
        "source_url": None,
    }

    def test_without_ai_only_the_first_candidate_is_quoted(self):
        # 질문의 낱말이 우연히 다 든 제2조가 아래 순위에 있어도, 1위가 판정을 통과하지 못하면 보류한다.
        question = "휴학 신청은 언제까지 해요?"
        retrieval = build_regulations_retrieval([self.LEAVE]).chat_retrieval
        ranked = [hit.chunk.article_path for hit in retrieval.raw_search(question)]
        self.assertEqual(ranked[0], "제1조(휴학시기)")
        self.assertIn("제2조(구름신청 취소)", ranked)
        self.assertEqual(retrieval.build_result(question, None)["citations"], [])
        # AI가 켜진 채팅은 두 조를 모두 받아 스스로 고른다.
        relaxed = retrieval.build_result(question, None, relaxed=True)
        self.assertEqual([c["article_path"] for c in relaxed["citations"]], ranked)

    def test_photo_lines_are_still_judged_in_rank_order(self):
        retrieval = build_regulations_retrieval([self.LEAVE]).chat_retrieval
        # 첫 줄은 규정에 없는 '접수증' 때문에 통과하지 못하고, 둘째 줄(판독문)은 2위 조문에 맞는다.
        query = "휴학시기 접수증은 언제 내요?\n종이학"
        ranked = [hit.chunk.article_path for hit in retrieval.raw_search(query)]
        self.assertEqual(ranked[:2], ["제1조(휴학시기)", "제2조(구름신청 취소)"])
        cited = [c["article_path"] for c in retrieval.build_result(query, None)["citations"]]
        self.assertEqual(cited, ["제2조(구름신청 취소)"])

    def test_long_article_leaves_room_for_other_articles(self):
        marks = "①②③④⑤⑥"
        source = "\n".join((
            "제1조(별빛 장부)",
            *(f"{mark} 가상의 별빛 장부를 {mark} 칸에 적는다. 장부는 별빛 아래 둔다." for mark in marks),
            "제2조(달빛 기록) 가상의 별빛 장부는 달빛 아래에서도 본다. " + "종이배를 접는다. " * 6,
            "제3조(구름 놀이) 종을 울린다.",
        ))
        document = {**self.LEAVE, "source": source}
        retrieval = build_regulations_retrieval([document], max_chars=60).chat_retrieval
        result = retrieval.build_result("별빛 장부는 어떻게 적나요", None, relaxed=True)
        paths = [c["article_path"] for c in result["citations"]]
        self.assertEqual(sum(path.startswith("제1조") for path in paths), 2)
        self.assertIn("제2조(달빛 기록)", paths)

    def test_article_asked_by_number_reaches_the_ai_with_all_its_paragraphs(self):
        source = "\n".join((
            "제1조(별빛 장부)",
            *(f"{mark} 가상의 별빛 장부를 {mark} 칸에 적는다. 장부는 별빛 아래 둔다." for mark in "①②③④"),
            "제2조(달빛 기록) 가상의 규정 내용은 달빛 아래에서 본다.",
            "제3조(구름 놀이) 종을 울린다.",
        ))
        retrieval = build_regulations_retrieval(
            [{**self.LEAVE, "source": source}], max_chars=40
        ).chat_retrieval
        # '규정', '내용'은 제1조 본문에 없는 말이다.
        for question in ("제1조 알려줘", "제1조 내용 알려줘", "가상 규정 제1조 설명해줘"):
            with self.subTest(question=question):
                result = retrieval.build_result(question, None, relaxed=True)
                paths = [c["article_path"] for c in result["citations"]]
                self.assertEqual(sum(path.startswith("제1조") for path in paths), 4)
                self.assertTrue(paths[0].startswith("제1조"))

    def test_single_chunk_app_answers_its_topic_and_holds_the_rest(self):
        document = {
            "document_title": "가상 반딧불 등대 규정",
            "effective_date": date(2099, 5, 6),
            "source_url": None,
        }
        app = create_regulation_app(LANTERN_ARTICLE, **document)

        self.assert_cited(app, "반딧불등", document, "제1조(반딧불 등대)", LANTERN_ARTICLE)
        self.assert_cited(
            app, "반딧불등은 누가 켜나요", document, "제1조(반딧불 등대)", LANTERN_ARTICLE
        )
        # 조각이 하나면 검색기는 한 낱말만 겹쳐도 후보를 낸다.
        self.assert_held(app, "등대지기는 휴학을 하나요")


if __name__ == "__main__":
    unittest.main()

"""힌디어 화면에서만 생기는 일을 확인한다(저장소 소유자 요청, 2026-12-27).

다른 언어와 함께 보는 검사(주소마다 한글이 남지 않는지, 지침과 보류 문구)는 각 기능의 테스트에 힌디어를 더해 두었다.
여기서는 힌디어에만 있는 네 가지를 본다.

- 서버의 힌디어 글은 hindi.py 한 파일에 있다. 번역 표의 원문마다 힌디어가 있고, 안 쓰는 글은 없고, 채울 자리가 원문과 같다.
- 힌디어가 없는 글은 영어로 나간다.
- 같은 낱말을 달리 적어도(아래 점, ँ와 ं, 데바나가리 숫자) 같은 말로 읽는다.
- 힌디어 질문을 「내 기록」과 「규정」으로 바르게 가르고, 관련 공지를 찾는다.

힌디어 문장의 뜻이 맞는지는 이 검사로 알 수 없다. AI끼리 되옮겨 견주었을 뿐, 힌디어를 쓰는 사람의 확인은 아직 받지 않았다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_hindi
"""

import importlib
import pkgutil
import re
import string
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.services as services
from app.schemas.campus_notices import CampusNotice
from app.services import localize
from app.services.hindi import HINDI, one_spelling
from app.services.localize import Phrasebook, amount, course_ref, pick, shortfall
from app.services.notice_search import related_notices
from app.services.record_questions import read_question


HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]")
DEVANAGARI = re.compile(r"[\u0900-\u097f]")
# 옮길 말이 없어 로마자나 자리만 남는 글. 추석은 학교가 쓰는 로마자로 적는다.
WITHOUT_HINDI_LETTERS = {"{label} {credits}({percent}%)", "{label} {gpa}", 
    "추석", "평점평균", "MSC", "{label}: {text}", "{label} {missing}", "{label} {progress}", "{term} {gpa}",
    "{course}, {term}", "{field}({gpa}, {count})", "{value} ({credits})", "{month} {day}일", "{date} {weekday}", "{date} {clock}",
}


def phrasebooks():
    """서비스 모듈에 있는 번역 표를 모두 모은다. 새 모듈에 표를 더해도 이 검사가 저절로 본다."""

    found = {}
    for info in pkgutil.iter_modules(services.__path__):
        module = importlib.import_module(f"app.services.{info.name}")
        for name, value in vars(module).items():
            if isinstance(value, Phrasebook):
                found[id(value)] = (f"{info.name}.{name}", value)
    return list(found.values())


def slots(text):
    return sorted(name for _, name, _, _ in string.Formatter().parse(text) if name is not None)


class WordTableTest(unittest.TestCase):
    def test_every_text_the_server_translates_has_a_hindi_text_and_no_text_is_unused(self):
        books = phrasebooks()
        self.assertGreaterEqual(len(books), 10)
        used = set()
        for name, book in books:
            with self.subTest(table=name):
                self.assertEqual(set(book.entries()) - set(HINDI), set())
            used |= set(book.entries())
        self.assertEqual(set(HINDI) - used, set())

    def test_hindi_texts_keep_the_places_to_fill_and_hold_no_korean(self):
        for korean, hindi in HINDI.items():
            with self.subTest(korean=korean):
                self.assertEqual(slots(hindi), slots(korean))
                self.assertIsNone(HANGUL.search(hindi))
                self.assertEqual(hindi, " ".join(hindi.split()))
                self.assertEqual(DEVANAGARI.search(hindi) is None, korean in WITHOUT_HINDI_LETTERS)

    def test_sentences_end_with_the_hindi_full_stop_and_numbers_use_plain_digits(self):
        for korean, hindi in HINDI.items():
            with self.subTest(korean=korean):
                if korean.endswith("."):
                    self.assertRegex(hindi, r"[।:?]$")
                else:
                    self.assertFalse(hindi.endswith("।"))
                self.assertIsNone(re.search(r"[०-९]", hindi))

    def test_a_text_without_hindi_comes_out_in_english(self):
        book = Phrasebook({"가상 말": ("fictional word", "虚构的词")})
        self.assertEqual([book("가상 말", lang) for lang in ("ko", "en", "zh", "hi")], ["가상 말", "fictional word", "虚构的词", "fictional word"])
        with patch.object(localize, "HINDI", {"가상 말": "काल्पनिक शब्द"}):
            self.assertEqual(book("가상 말", "hi"), "काल्पनिक शब्द")
            # 표에 없는 글은 힌디어가 있어도 원문 그대로다. 학교가 쓴 글을 우연히 옮기지 않는다.
            self.assertEqual(Phrasebook({})("가상 말", "hi"), "가상 말")
        self.assertIsNone(book(None, "hi"))
        self.assertEqual(pick("hi", "가", "a", "一"), "a")
        self.assertEqual(pick("hi", "가", "a", "一", "अ"), "अ")

    def test_amounts_and_course_references(self):
        self.assertEqual([amount(3, unit, "hi") for unit in ("학점", "과목", "회", "점", "학기")], ["3 क्रेडिट", "3 कोर्स", "3 सत्र", "3 अंक", "3 सेमेस्टर"])
        self.assertEqual(amount(1, "학점", "hi"), "1 क्रेडिट")
        self.assertEqual(amount(1000, "점", "hi"), "1,000 अंक")
        self.assertEqual(shortfall(amount(3, "학점", "hi"), "hi"), "3 क्रेडिट कम")
        self.assertEqual(course_ref("Data Structure", "GA3006", "hi"), "Data Structure (GA3006)")


class OneSpellingTest(unittest.TestCase):
    def test_the_ways_people_write_the_same_word_become_one(self):
        for left, right in (("फ़ीस", "फीस"), ("ज़्यादा", "ज्यादा"), ("पढ़ाई", "पढाई"), ("हूँ", "हूं"), ("कहाँ", "कहां"), ("२०२६", "2026")):
            with self.subTest(left=left):
                self.assertNotEqual(left, right)
                self.assertEqual(one_spelling(left), one_spelling(right))

    def test_nukta_letters_typed_as_one_code_or_two_become_one(self):
        # 자판에 따라 फ़를 한 글자(U+095E)로도, 두 글자(फ + ़)로도 친다.
        self.assertEqual(one_spelling("\u095e\u0940\u0938"), one_spelling("\u092b\u093c\u0940\u0938"))

    def test_different_words_stay_different_and_other_letters_are_kept(self):
        self.assertNotEqual(one_spelling("कम"), one_spelling("काम"))
        self.assertEqual(one_spelling("GPA 졸업 毕业"), "GPA 졸업 毕业")


# (질문, 내 기록 답의 주제). None은 기록이 아니라 규정에서 찾을 질문이다.
QUESTIONS = (
    ("मैं ग्रेजुएट हो सकता हूँ?", "graduation"),
    ("क्या मैं ग्रेजुएट हो सकती हूँ?", "graduation"),
    ("मुझे ग्रेजुएशन के लिए क्या करना होगा?", "graduation"),
    ("मेरे ग्रेजुएशन में क्या बाकी है?", "graduation"),
    ("मेरा ग्रेजुएशन कब होगा?", "graduation"),
    ("मेरे कितने क्रेडिट बाकी हैं?", "credits"),
    ("मुझे और कितने क्रेडिट चाहिए?", "credits"),
    ("मैंने अब तक कितने क्रेडिट लिए हैं?", "credits"),
    ("मेरा GPA कितना है?", "grades"),
    ("मेरा जीपीए क्या है?", "grades"),
    ("पिछले सेमेस्टर के मेरे ग्रेड बताओ", "grades"),
    ("वर्ष 2 सेमेस्टर 1 के मेरे ग्रेड", "grades"),
    ("मुझे कौन से कोर्स लेने चाहिए?", "required_courses"),
    ("अगले सेमेस्टर में मैं क्या लूँ?", "required_courses"),
    ("मुझे कौन से कोर्स दोबारा लेने हैं?", "required_courses"),
    ("मेरी पाठ्येतर माइलेज कितनी है?", "extracurricular"),
    ("क्या मुझे शैक्षणिक चेतावनी मिली है?", "warning"),
    # 아래 점을 빼고 쓰거나 ँ 대신 ं를 쓴 같은 질문
    ("मुझे कौन से कोर्स लेने चाहिये? मैं क्या लूं?", "required_courses"),
    ("मैं ग्रेजुएट हो सकता हूं?", "graduation"),
    # 로마자로 쓴 힌디어
    ("mera GPA kitna hai", "grades"),
    ("mere kitne credits baki hai", "credits"),
    # 규정에서 찾을 질문
    ("ग्रेजुएशन के लिए कितने क्रेडिट चाहिए?", None),
    ("शैक्षणिक चेतावनी क्या है?", None),
    ("रीटेक के नियम क्या हैं?", None),
    ("मैं छुट्टी कब ले सकता हूँ?", None),
    ("मेजर कैसे बदलूँ?", None),
    ("एक सेमेस्टर में अधिकतम कितने क्रेडिट ले सकते हैं?", None),
    ("अगर मेरा GPA 1.75 से कम हो तो क्या होगा?", None),
    ("मेरे दोस्त का GPA कितना है?", None),
    ("मैं जल्दी ग्रेजुएट हो सकता हूँ?", None),
    ("ग्रेड कब आएँगे?", None),
    ("मुझे छात्रवृत्ति कैसे मिलेगी?", None),
    ("मैं ग्रेजुएशन सर्टिफिकेट कहाँ से लूँ?", None),
    ("नमस्ते", None),
)
# 규칙을 보지 않은 다른 AI가 인도 학생의 말투로 지은 질문 가운데, 처음에 잘못 가려낸 것.
FOUND_BY_OTHERS = (
    ("क्या मैं अगले साल फरवरी में ग्रेजुएट हो पाऊँगा?", "graduation"),  # 「내년」이 있어도 들을 과목이 아니라 졸업 이야기다
    ("अगले सेमेस्टर में क्या लूँ कि ग्रेजुएट हो जाऊँ?", "required_courses"),
    ("मैं इस सेमेस्टर के बाद पास आउट हो सकती हूं क्या", "graduation"),
    ("ग्रेजुएशन के हिसाब से मैं कहाँ अटका हुआ हूँ?", "graduation"),
    ("मेरी ग्रेजुऐशन की स्थिति दिखाओ", "graduation"),
    ("हमरा ग्रेजुएसन हो जाएगा ना इस बार?", "graduation"),
    ("main graduate kab tak ho jaungi?", "graduation"),
    ("mera cgpa batao yaar", "grades"),
    ("सिर्फ मेजर सब्जेक्ट्स का मेरा औसत क्या बनता है?", "grades"),
    ("मेजर सब्जेक्ट्स में मेरा एवरेज क्या चल रहा है", "grades"),
    ("मुझे किन विषयों में सबसे कम नंबर मिले हैं?", "grades"),
    ("next sem me kya lu, samajh nahi aa raha", "required_courses"),
    ("मेरे छूटे हुए कंपलसरी कोर्स की लिस्ट दे दो", "required_courses"),
    ("कंपल्सरी में से मैंने क्या क्या नहीं पढ़ा है अभी तक?", "required_courses"),
    ("मैंने डेटा स्ट्रक्चर कर लिया, अब मेरे लिए अगला जरुरी सब्जेक्ट कौन सा बचता है?", "required_courses"),
    ("नमस्ते, मैं जानना चाहता हूं कि मेरे खाते में अभी कितना माइलेज जमा है।", "extracurricular"),
    ("मुझे वॉर्निंग तो नहीं मिली है?", "warning"),
    ("मेरे ऊपर कोई शैक्षणिक चेतवनी है क्या", "warning"),
    ("क्या मेरा GPA इतना कम है कि मैं अकैडमिक वॉर्निंग के करीब हूं?", "warning"),
    # 「나」라는 말이 있어도 규칙이나 남의 이야기를 묻는다. 기록으로 답하면 틀린 답이 된다.
    ("mera bhai yahan admission lega, usko graduation ke liye kitne credits karne honge?", None),
    ("मेरे भाई का GPA कितना है?", None),
    ("P/F वाले कोर्स मेरे GPA में गिने जाते हैं क्या?", None),
    ("मैं रीटेक करूँ तो पुराना ग्रेड हट जाता है या दोनों दिखते हैं?", None),
    ("मैंने सारे क्रेडिट पूरे कर लिए लेकिन थीसिस नहीं दी, ऐसे में डिग्री मिलती है या सिर्फ कम्पलीशन?", None),
    ("agar main ek semester ki chhutti lu to warning count reset hoti hai kya", None),
    # 「형, 내 GPA 알려줘」는 부르는 말일 뿐 남의 이야기가 아니다.
    ("भाई मेरा GPA बताओ", "grades"),
)


class QuestionTest(unittest.TestCase):
    def test_questions_about_my_record_and_about_the_rules_are_told_apart(self):
        for text, topic in (*QUESTIONS, *FOUND_BY_OTHERS):
            with self.subTest(text=text):
                found = read_question(text)
                self.assertEqual(found.topic if found else None, topic)

    def test_a_vowel_sign_is_not_taken_for_the_edge_of_a_word(self):
        # 파이썬의 \b는 मेरा의 모음 기호를 낱말 밖으로 본다. 그 규칙을 쓰면 कमरा(방) 속에서 कम(모자란)을 찾는다.
        self.assertIsNotNone(re.search(r"\bमेर\b", "मेरा"))
        self.assertIsNone(read_question("मेरा कमरा कहाँ है?"))


# 학교 공지 제목은 한국어다. 힌디어 질문의 말을 한국어 주제로 바꿔 찾는지 가상 제목으로 본다.
TITLES = (
    "가상 수강신청 안내", "가상 등록금 납부 안내", "가상 장학금 신청 안내", "가상 기숙사 입사 안내",
    "가상 복수전공 신청 안내", "가상 전과 신청 안내", "가상 만족도 설문 안내", "가상 휴학 신청 안내", "가상 계절학기 안내",
    "가상 복학 신청 안내", "가상 수강정정 안내", "가상 통학버스 시간 안내", "가상 학위수여식 안내", "가상 취업 설명회 안내",
    "가상 예비군 훈련 안내", "가상 도서관 시간 안내", "가상 동아리 모집 안내",
)


def found_titles(question):
    notices = [
        CampusNotice(
            id=f"academic-{number}", title=title, url=f"https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo={number}",
            board="academic", category=None, writer="가상 교무과", posted_on=date(2099, 1, 1), sticky=False,
        )
        for number, title in enumerate(TITLES, 1)
    ]
    return [notice.title for notice in related_notices(question, notices)]


class NoticeTopicTest(unittest.TestCase):
    def test_hindi_words_find_the_notice_of_the_same_topic(self):
        for question, title in (
            ("कोर्स पंजीकरण कब है?", "가상 수강신청 안내"),
            ("ट्यूशन फ़ीस कब जमा करनी है?", "가상 등록금 납부 안내"),
            ("ट्यूशन फीस कब जमा करनी है?", "가상 등록금 납부 안내"),
            ("छात्रवृत्ति के लिए आवेदन कैसे करूँ?", "가상 장학금 신청 안내"),
            ("छात्रावास में कैसे रहूँ?", "가상 기숙사 입사 안내"),
            ("डबल मेजर कैसे लूँ?", "가상 복수전공 신청 안내"),
            ("मेजर कैसे बदलूँ?", "가상 전과 신청 안내"),
            ("पढ़ाई से छुट्टी कैसे लूँ?", "가상 휴학 신청 안내"),
            ("समर सेमेस्टर कब है?", "가상 계절학기 안내"),
            # 규칙을 보지 않은 다른 AI가 지은 질문 가운데 처음에 못 찾은 것
            ("मैं छुट्टी के बाद वापस पढ़ाई शुरू करना चाहता हूँ, वापसी का आवेदन कब खुलेगा?", "가상 복학 신청 안내"),
            ("सब्जेक्ट ऐड-ड्रॉप करने की तारीख बता दो", "가상 수강정정 안내"),
            ("यूनिवर्सिटी की बस का टाइम टेबल बदल गया है क्या?", "가상 통학버스 시간 안내"),
            ("दीक्षांत समारोह किस दिन है और गाउन कहाँ से मिलेगा?", "가상 학위수여식 안내"),
            ("डिपार्टमेंट बदलने का फॉर्म इस साल कब आएगा?", "가상 전과 신청 안내"),
            ("कोई कंपनी प्लेसमेंट के लिए आ रही है इस महीने?", "가상 취업 설명회 안내"),
            ("एक सेमेस्टर की छुट्टी लेनी है, लीव के आवेदन की तारीखें बताओ", "가상 휴학 신청 안내"),
            ("रिज़र्व फोर्स ट्रेनिंग की तारीख आई क्या", "가상 예비군 훈련 안내"),
            ("एग्जाम के टाइम लाइब्रेरी रात को कितने बजे तक खुली रहेगी", "가상 도서관 시간 안내"),
            ("स्टूडेंट क्लब में नए मेंबर कब ले रहे हैं?", "가상 동아리 모집 안내"),
        ):
            with self.subTest(question=question):
                self.assertEqual(found_titles(question), [title])

    def test_a_word_inside_another_word_or_a_question_without_a_topic_finds_nothing(self):
        # 사람 이름 सर्वेश는 설문(सर्वेक्षण, सर्वे)이 아니고, लीवर(간)는 휴학(लीव)이 아니다.
        for question in ("सर्वेक्षण कहाँ है?", "छात्र संतुष्टि वाला सर्वे कब तक है?"):
            with self.subTest(question=question):
                self.assertEqual(found_titles(question), ["가상 만족도 설문 안내"])
        # 「ऑफ़ीस」(사무실)의 뒷부분 「फ़ीस」는 등록금이다.
        for question in ("सर्वेश कौन है?", "लीवर की जाँच कहाँ होती है?", "प्रोफ़ेसर का ऑफ़ीस कहाँ है?", "नमस्ते", "मौसम कैसा है?"):
            with self.subTest(question=question):
                self.assertEqual(found_titles(question), [])


if __name__ == "__main__":
    unittest.main()

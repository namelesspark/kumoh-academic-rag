"""성적 등급을 견주는 파일(`app/services/letter_grades.py`)을 네트워크 없이 확인한다.

규정은 지어낸 것이다. 조문의 조건을 풀어 적는지, 질문의 등급을 그 조건과 견주는지, 그 결과가 AI에 보내는 글에 제대로 들어가는지, 해당하지
않는 질문이 받는 글은 한 글자도 바뀌지 않는지 본다. 어떤 질문이 해당하는지는 `test_retake_question.py`에서 본다.
"""

import unittest
from unittest import mock

from api.tests.asgi_harness import run_without_sockets
from api.tests.test_ai_chat import RESULT, SETTINGS, CallsTransport, FakeTransport, answer_text, delta, sse
from api.tests.test_applies_to import NOTED_BADGE, TRAINING, citation

from app.services import ai_chat, applies_to, letter_grades
from app.services.ai_chat import AiChat, build_messages, is_open_case
from app.services.retake_question import GRADES, retake_terms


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


WORDS = "재수강 가능 여부"


def compare(snippets, question, words=WORDS):
    """외국어 질문은 모델이 만든 한국어 검색어와 함께 견준다. 한국어 질문에서는 검색어를 보지 않는다."""

    return letter_grades.compare(snippets, question, words)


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
        # 한 조에 등급을 적은 항이 둘이어도 재수강을 적은 항의 조건만 읽는다.
        self.assertEqual(compare([f"{OTHER}\n{WHO}"], "D+ 재수강 돼?").snippets, (f"{OTHER}\n{WHO_SPELLED}",))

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
        self.assertEqual(compare([WHO, HIGHEST], "D+인데 꼭 재수강해야 돼? 예전 성적은 없어져?").note, f"D+는 「B0 등급 이하」에 든다. {letter_grades._NOT_A_MUST} {letter_grades._SAY_IF_IT_MUST}")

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
            # 받을 성적이나 예전 성적을 물었어도, 재수강할 수 없는 등급이면 그것부터 알려야 한다. 조건에 적힌 등급은 되니 적지 않는다.
            *((question, above + " A0가 되는지 안 되는지 답에 씁니다.") for question in ("A0 재수강하면 A+ 받을 수 있어?", "A0 재수강하면 예전 성적은 없어져?", "A0 재수강 돼? 되면 A+ 받을 수 있어?")), ("B0인데 재수강 돼? 예전 성적은 없어져?", "B0는 「B0 등급 이하」에 든다."),
            ("B0 받았는데 꼭 재수강해야 돼?", f"B0는 「B0 등급 이하」에 든다. {letter_grades._NOT_A_MUST} {letter_grades._SAY_IF_IT_MUST}"),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([WHO, HIGHEST], question).note, note)
        # 재수강이라는 말이 검색어에만 있어도 같다.
        self.assertEqual(compare([WHO], "B0, may I enroll a second time?", "재수강 가능 여부").note, named)

    def test_question_whether_one_must_retake_gets_one_more_sentence(self):
        extra = " 재수강은 할 수 있는 것이지 해야 하는 것이 아니다. 꼭 재수강해야 하는지 답에 씁니다."
        for question in (
            "D+인데 재수강 안 해도 돼?", "D+인데 재수강을 안하면?", "D+인데 재수강 안 했으면?", "D+ 재수강하지 않으면", "D+면 재수강해야 돼?", "D+면 재수강 꼭 해야 돼?", "D+면 재수강을 반드시 해야 돼?", "D+면 재수강 무조건 해야 돼?", "D+면 재이수 필수야?", "D+ 재수강 의무인가요", "D+ 재수강이 강제야?", "D+는 재수강이 선택이야?",
            "D+면 꼭 재수강?", "D+면 반드시 재이수?", "D+면 무조건 다시 듣는 거야?", "D+면 의무적으로 재수강?", "D+면 강제로 다시 듣는 거야?", "D+인데 다시 안 들어도 돼?", "D+인데 다시 듣지 않아도 돼?", "D+면 다시 들어야 돼?", "D+면 다시 꼭 들어야 돼?",
            "D+인데 재수강 안할래", "D+ 재수강 안 한다고 문제 돼?", "D+는 재수강 않해도 ㄱㅊ?", "D+면 재수강을 하지 않아도 되는 거야?", "D+인데 재수강하지 말까?", "D+인데 재수강할지 말지 고민이야", "D+인데 재수강 할지말지 고민이야", "D+인데 재수강하든 말든 상관없지?", "D+면 다시 듣는 것 말고는 방법이 없어?",
            "D+인데 재수강은 생략할 수 있어?", "D+인데 재수강 스킵 가능?", "D+면 재수강 못 피해?", "D+인데 재수강 피하고 싶어", "D+인데 재수강을 피할 수 있어?", "D+인데 재수강 피해도 돼?", "D+는 재수강은 해도 그만이지?",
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
            # 그 과목이 없어졌거나 이제 필수가 아니라는 질문은 `test_retake_question.py`에서 본다. 여기서 없어지는 것은 과목이 아니다.
            (unsaid, ("전공필수 재수강 안 하면 F가 없어지지 않아?",)), (required, ("必修课得了F，不重修的话F会取消吗",)),
        ):
            for question in questions:
                with self.subTest(question=question):
                    self.assertEqual(compare([WHO], question).note, note)
        self.assertEqual(compare([WHO], "D+랑 F 꼭 재수강해야 돼?").note, "D+는 「B0 등급 이하」에 든다. " + unsaid)

    def test_passed_required_course_need_not_be_retaken(self):
        """필수 과목이어도 통과한 성적이면 해야 하는 것이 아니다. 이미 이수했다는 말까지 적으면 재수강 대상이 아니라고 답하므로 적지 않는다."""

        optional = "재수강은 할 수 있는 것이지 해야 하는 것이 아니다. 꼭 재수강해야 하는지 답에 씁니다."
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
            ("A0 받은 과목 재수강 신청은 언제 해?", "A0는 B0보다 높아 「B0 등급 이하」에 들지 않는다. A0가 되는지 안 되는지 답에 씁니다."),
            ("B+인데 재수강 신청 기간 알려 줘", "B+는 B0보다 높아 「B0 등급 이하」에 들지 않는다. B+가 되는지 안 되는지 답에 씁니다."),
            ("A0 받은 과목이랑 D+ 받은 과목 재수강 신청은 언제 해?", "A0는 B0보다 높아 「B0 등급 이하」에 들지 않는다. A0가 되는지 안 되는지 답에 씁니다."),
            # 받은 성적이라는 말이 없으면 받을 성적이거나 다른 학생의 성적이다.
            ("재수강으로 A0를 받으면 장학금 계산에 들어가나요?", ""),
        ):
            with self.subTest(question=question):
                self.assertEqual(compare([OTHER, WHO, HIGHEST], question), letter_grades.Comparison((OTHER, WHO_SPELLED, HIGHEST_SPELLED), note, asked=False))
        self.assertTrue(compare([WHO], "D+ 재수강 돼?").asked)
        # 외국어 질문은 한국어 검색어가 다른 일을 가리키면 견주지 않는다.
        self.assertIsNone(compare([WHO], "D+, may I enroll a second time? When?", "재수강 신청 기간"))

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
        # 과목을 빼는 일을 적은 조의 풀이. 등급이 조건에 들지 않아도 간다.
        title = "제7조(수강신청 변경절차)"
        result = found(WHO)
        result["citations"].append({**RESULT["citations"][0], "article_path": title, "snippet": f"{title} 달빛은 보름에 정한다."})
        for grade, line in (("D+", "D+는 「B0 등급 이하」에 든다."), ("A0", "A0는 B0보다 높아 「B0 등급 이하」에 들지 않는다.")):
            with self.subTest(grade=grade):
                self.assertIn(f"{ai_chat._DROPPING_NOTE}\n\n{line}", user_text(result, f"{grade} 받은 과목 신청했는데 수강 취소하고 나중에 재수강할 수 있어?"))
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
        before = user_text(found(WHO), message, lang="en")
        self.assertIn(WHO, before)
        self.assertNotIn("에 든다", before)
        self.assertIn("D+는 「B0 등급 이하」에 든다.", user_text(found(WHO, search_words="과목 재수강 가능 여부"), message, lang="en"))

    def test_grade_question_is_not_an_open_case(self):
        # 조문에 넓은 조건이 있어도 등급을 견주면 답이 나온다. 지침을 함께 보내니 「재수강 가능 여부는 조문에 적혀 있지 않습니다」라고 답했다.
        broad = WHO + "\n③ 부득이한 사유가 있으면 심의를 거쳐 신청 기간을 늘릴 수 있다."
        self.assertTrue(is_open_case("달빛 과목 재수강할 수 있어?", found(broad)["citations"]))
        self.assertFalse(is_open_case(self.ASKED, found(broad)["citations"]))
        self.assertTrue(is_open_case(self.ASKED, found(broad.replace("재수강할", "신청할"))["citations"]))
        # 등급을 적었어도 다른 일을 물었으면 전처럼 지침을 보낸다.
        self.assertTrue(is_open_case("D+ 받은 달빛 과목 재수강하려는데 신청 기간을 늘릴 수 있어?", found(broad)["citations"]))
        # 외국어 질문은 재수강을 물었는지를 한국어 검색어로도 본다.
        for foreign, words, expected in (
            ("I got a D+. Can I sign up for the moon course?", "재수강 가능 여부", False), ("I got a D+. Can I sign up for the moon course?", "달빛 과목 신청", True), ("Can I sign up for the moon course?", "재수강 가능 여부", True),
        ):
            with self.subTest(foreign=foreign, words=words):
                self.assertEqual(is_open_case(foreign, found(broad)["citations"], words), expected)

    def test_answer_that_lists_the_grades_reaches_the_screen_as_it_is(self):
        answer = "제3조에 따르면 D+ 과목은 재수강할 수 있습니다.\n\n- 재수강할 수 있는 성적\n- B0, C+, C0, D+, D0, F"
        chat = AiChat(SETTINGS, transport=FakeTransport([sse(delta(content=answer))]))

        async def collect():
            return [event async for event in chat.events(found(WHO), self.ASKED, "fast", markdown=True)]

        self.assertEqual(answer_text(run_without_sockets(collect())), answer)

    def test_foreign_question_reaches_the_search_with_the_added_words(self):
        for question, translated, query in (
            ("I got a D+. Can I take it again?", "재수강 학점 인정", "재수강 학점 인정 수강신청과목"),
            # 옮긴 질문에만 다시 듣는다고 적혀 있어도 같다. 검색어에 「재수강」을 되살려야 등급을 견준다.
            (
                "I got a D+ in the moon course. Is it a pass, or must I take it again?", "달빛 과목에서 D+를 받으면 다시 수강해야 하나요?\n→ 과목 성적 기준",
                "달빛 과목에서 D+를 받으면 다시 수강해야 하나요?\n재수강 과목 성적 기준 수강신청과목",
            ),
        ):
            searched = []

            def search(text):
                searched.append(text)
                return found(WHO)

            transport = CallsTransport(sse(delta(content=translated)), sse(delta(content="According to Article 3, you can.")))
            chat = AiChat(SETTINGS, transport=transport)

            async def collect():
                return [event async for event in chat.localized_events(question, "fast", search, lang="en")]

            with self.subTest(question=question):
                run_without_sockets(collect())
                self.assertEqual(searched, [query])
                self.assertIn("D+는 「B0 등급 이하」에 든다.", transport.calls[1]["messages"][1]["content"])


if __name__ == "__main__":
    unittest.main()

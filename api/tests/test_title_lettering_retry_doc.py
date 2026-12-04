"""설계 문서 「언어별 제목 그림」 절이 영어 제목 그림 자동 재시도 규칙(#254)을 적었는지 확인한다.

화면(`chat.js`)과 문서는 같은 이슈를 보고 따로 고친다. 문서에 「다시 받지 않는다」가 남으면 화면을 고치는 사람이
재시도를 빼거나, 언어만 보고 이전 진입의 그림을 다시 보이는 결함을 되살릴 수 있다.
이 테스트는 그 절(`### 언어별 제목 그림`부터 다음 `###`·`##` 제목 앞까지)만 읽고 다섯 규칙 문장과 옛 문장의 유무를 본다.

표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다. 구현 파일은 읽지 않는다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_title_lettering_retry_doc
"""

import re
import unittest
from pathlib import Path

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"
SECTION_HEADING = "### 언어별 제목 그림"

# 규칙마다 꼭 있어야 하는 문장. 낱말만 따로 찾으면 뜻을 뒤집은 문장도 통과하므로 문장 그대로 본다.
RULES = {
    "많아야 두 번·같은 주소": (
        "같은 `data-lettering-en` 주소로 새 `Image`를 한 번만 다시 시작한다",
        "영어로 한 번 들어올 때마다 요청은 많아야 두 번이고, 재시도도 같은 주소를 쓴다.",
        "타이머는 쓰지 않는다.",
    ),
    "재시도 중과 실패 뒤 글자 제목": (
        "재시도를 기다리는 동안 `ready()`는 거짓이고 영어 글자 제목이 보인다.",
        "두 번째 요청도 실패하면 글자 제목을 그대로 둔다.",
    ),
    "언어 전환 뒤 늦은 응답 무시": (
        "늦게 온 성공은 제목을 바꾸지 않고, 늦게 온 실패는 새 요청을 만들지 않는다.",
        "새로 들어온 영어는 시도 횟수를 처음부터 센다.",
    ),
    "재진입 때 이전 그림 미표시": (
        "en→zh→en으로 바꾸면 이전 진입에서 받은 그림을 다시 보이지 않는다.",
        "그 진입의 요청이 성공하기 전까지 `ready()`는 거짓이고, 그 진입의 두 요청이 모두 실패하면 글자 제목만 보인다.",
    ),
    "src 교체 자리 두 곳": (
        '`letteringSwitcher` 안의 `setAttribute("src")` 자리는 지금처럼 두 곳이다.',
        "처음 요청과 재시도는 시작 함수 하나를 함께 써서 자리를 늘리지 않는다.",
    ),
}

# 재시도를 다음 작업으로 미뤘던 옛 항목. 문서 어디에도 남으면 안 된다.
OLD_SENTENCE = "받지 못한 언어 그림은 언어를 다시 고르기 전까지 다시 받지 않는다. 일시적인 실패 뒤 자동으로 다시 받는 일은 다음 작업으로 남긴다."
# 옛 항목의 조각. 다른 절의 「다음 작업으로 남긴다」는 이 절과 상관없어 절 안에서만 본다.
OLD_FRAGMENTS = ("다음 작업으로 남긴다", "다시 받지 않는다")


def visible_text(text):
    """HTML 주석(`<!-- … -->`)을 걷어 낸 글. 닫히지 않은 주석은 문서 끝까지 숨은 것으로 본다."""
    return re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.DOTALL)


def lettering_section(text):
    """절 제목 줄부터 다음 `##`·`###` 제목 앞(없으면 끝)까지. 제목은 줄 맨 앞에 정확히 한 번 있어야 한다."""
    starts = [m.start() for m in re.finditer(r"^" + re.escape(SECTION_HEADING) + r"[ \t]*$", text, re.MULTILINE)]
    if len(starts) != 1:
        raise ValueError(f"{SECTION_HEADING!r} 제목이 한 번 있어야 하는데 {len(starts)}번 있다.")
    start = starts[0]
    body = start + len(SECTION_HEADING)
    following = re.search(r"^#{2,3} ", text[body:], re.MULTILINE)
    end = len(text) if following is None else body + following.start()
    return text[start:end]


def joined(section):
    """목록 항목이 여러 줄로 이어질 때 줄바꿈과 들여쓰기를 공백 하나로 합친다."""
    return re.sub(r"[ \t]*\n[ \t]*", " ", section)


class SectionHelperTest(unittest.TestCase):
    """도우미 동작을 가상 문서로 확인한다."""

    def test_section_stops_at_next_heading(self):
        doc = f"## 위\n\n{SECTION_HEADING}\n\n- 가\n\n### 다음\n\n- 나\n"
        self.assertEqual(lettering_section(doc), f"{SECTION_HEADING}\n\n- 가\n\n")
        doc2 = f"{SECTION_HEADING}\n- 가\n## 다른 장\n- 나\n"
        self.assertNotIn("나", lettering_section(doc2))

    def test_section_runs_to_end_without_heading(self):
        doc = f"{SECTION_HEADING}\n- 가\n"
        self.assertEqual(lettering_section(doc), doc)

    def test_missing_or_duplicate_heading_fails(self):
        with self.assertRaises(ValueError):
            lettering_section("### 다른 절\n- 가\n")
        with self.assertRaises(ValueError):
            lettering_section(f"{SECTION_HEADING}\n- 가\n{SECTION_HEADING}\n- 나\n")
        with self.assertRaises(ValueError):
            lettering_section(f"    {SECTION_HEADING}\n- 가\n")

    def test_hidden_rule_is_not_counted(self):
        rule = RULES["재시도 중과 실패 뒤 글자 제목"][1]
        doc = visible_text(f"{SECTION_HEADING}\n<!-- - {rule} -->\n- 끝\n")
        self.assertNotIn(rule, joined(lettering_section(doc)))
        self.assertEqual(visible_text(f"앞 <!-- 닫지 않은 주석\n{rule}"), "앞 ")

    def test_wrapped_line_is_joined(self):
        self.assertEqual(joined("- 가 나\n  다 라."), "- 가 나 다 라.")


class TitleLetteringRetryDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = visible_text(UI_NOTES.read_text(encoding="utf-8"))
        cls.section = joined(lettering_section(cls.text))

    def test_each_rule_sentence_is_written_once(self):
        for rule, sentences in RULES.items():
            for sentence in sentences:
                with self.subTest(rule=rule, sentence=sentence[:24]):
                    self.assertEqual(self.section.count(sentence), 1)

    def test_old_sentence_is_gone(self):
        self.assertNotIn(OLD_SENTENCE, joined(self.text))
        for fragment in OLD_FRAGMENTS:
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.section)

    def test_issue_number_is_cited(self):
        self.assertIn("(#254)", self.section)


if __name__ == "__main__":
    unittest.main()

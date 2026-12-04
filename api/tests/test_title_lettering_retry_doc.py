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
        "첫 요청에서 `error`가 나거나 `load` 뒤 그림 너비가 0이면 같은 `data-lettering-en` 주소로 새 `Image`를 한 번만 다시 시작한다(#254).",
        "영어로 한 번 들어올 때마다 요청은 많아야 두 번이고, 재시도도 같은 주소를 쓴다.",
        "타이머는 쓰지 않는다.",
    ),
    "재시도 중과 실패 뒤 글자 제목": (
        "재시도를 기다리는 동안 `ready()`는 거짓이고 영어 글자 제목이 보인다.",
        "두 번째 요청도 실패하면 글자 제목을 그대로 둔다.",
        "두 번째 요청이 성공하면 영어 그림 주소와 번역한 `alt`를 넣고 `onSwap`을 한 번 부른다.",
    ),
    # 결과만 보면 적용 조건(어느 요청이든·ko·zh 전환, 재진입 뒤 이전 요청)이 빠져도 통과해 조건까지 문장 그대로 본다(교차 검토 지적).
    "언어 전환 뒤 늦은 응답 무시": (
        "어느 요청이든 끝나기 전에 `ko`·`zh`로 바꾸면 늦게 온 성공은 제목을 바꾸지 않고, 늦게 온 실패는 새 요청을 만들지 않는다.",
        "다시 영어로 들어온 뒤 이전 진입의 요청이 도착해도 같은 규칙을 지킨다.",
        "새로 들어온 영어는 시도 횟수를 처음부터 센다.",
    ),
    "재진입 때 이전 그림 미표시": (
        "영어 그림을 보인 뒤 en→zh→en으로 바꾸면 이전 진입에서 받은 그림을 다시 보이지 않는다.",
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
    """절 제목 줄부터 다음 `##`·`###`·`####` 제목 앞(없으면 끝)까지. 제목은 줄 맨 앞에 정확히 한 번 있어야 한다.

    규칙 줄을 바로 아래 `####` 절로 옮겨도 통과하던 결함(교차 검토 지적)을 막으려고 `####`에서도 멈춘다.
    """
    starts = [m.start() for m in re.finditer(r"^" + re.escape(SECTION_HEADING) + r"[ \t]*$", text, re.MULTILINE)]
    if len(starts) != 1:
        raise ValueError(f"{SECTION_HEADING!r} 제목이 한 번 있어야 하는데 {len(starts)}번 있다.")
    start = starts[0]
    body = start + len(SECTION_HEADING)
    following = re.search(r"^#{2,4} ", text[body:], re.MULTILINE)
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
        doc3 = f"{SECTION_HEADING}\n- 가\n#### 아래 절\n- 나\n"
        self.assertNotIn("나", lettering_section(doc3))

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

    def test_sentences_split_items_and_strip_markers(self):
        self.assertEqual(sentences("- 가 나.\n  다 라. 마.\n- 바."), ["가 나.", "다 라.", "마.", "바."])

    def test_narrowed_sentence_is_not_equal(self):
        # 교차 검토 재현: 앞에 범위를 좁히는 말을 붙이면 문장 일부 포함으로는 통과했다.
        rule = RULES["재시도 중과 실패 뒤 글자 제목"][0]
        self.assertEqual(sentences(f"- 로그인 화면에서만 {rule}").count(rule), 0)
        self.assertEqual(sentences(f"- {rule}").count(rule), 1)


def sentences(section):
    """줄을 합친 뒤 마침표 뒤 공백으로 나눈 문장들. 목록 표시 `- `는 뗀다.

    규칙 문장과 통째로 같은지 보려고 쓴다. 부분 포함으로 보면 앞에 「로그인 화면에서만」처럼 범위를 좁히는 말을 붙여도 통과한다.
    """
    parts = (re.sub(r"^- ", "", part.strip()) for part in re.split(r"(?<=\.)\s+", joined(section)))
    return [part for part in parts if part]


class TitleLetteringRetryDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = visible_text(UI_NOTES.read_text(encoding="utf-8"))
        cls.raw_section = lettering_section(cls.text)
        cls.section = joined(cls.raw_section)

    def test_each_rule_sentence_is_written_once(self):
        found = sentences(self.raw_section)
        for rule, rule_sentences in RULES.items():
            for sentence in rule_sentences:
                with self.subTest(rule=rule, sentence=sentence[:24]):
                    self.assertEqual(found.count(sentence), 1)

    def test_old_sentence_is_gone(self):
        self.assertNotIn(OLD_SENTENCE, joined(self.text))
        for fragment in OLD_FRAGMENTS:
            with self.subTest(fragment=fragment):
                self.assertNotIn(fragment, self.section)

    def test_issue_number_is_cited(self):
        self.assertIn("(#254)", self.section)

    def missing_rules(self, edited):
        """편집한 문서에서 절 안에 문장 그대로 한 번씩 있지 않은 규칙 문장들."""
        found = sentences(lettering_section(edited))
        return [s for rule_sentences in RULES.values() for s in rule_sentences if found.count(s) != 1]

    def edited_section(self, old, new):
        """대상 절 안에서만 `old`를 `new`로 한 번 바꾼 문서. 다른 절에 같은 글이 있어도 영향받지 않는다."""
        self.assertEqual(self.raw_section.count(old), 1, old)
        self.assertEqual(self.text.count(self.raw_section), 1)
        return self.text.replace(self.raw_section, self.raw_section.replace(old, new, 1), 1)

    def test_review_reproductions_fail(self):
        # 교차 검토 재현: 실제 문서의 대상 절만 메모리에서 바꿔, 모든 경우 규칙 문장이 빠진 것으로 잡히는지 본다.
        failed = "두 번째 요청도 실패하면 글자 제목을 그대로 둔다."
        waiting = "재시도를 기다리는 동안"
        late = "어느 요청이든 끝나기 전에 `ko`·`zh`로 바꾸면"
        again = "다시 영어로 들어온 뒤 이전 진입의 요청이 도착해도 같은 규칙을 지킨다. "
        moved = self.edited_section(failed, "")
        moved_section = lettering_section(moved)
        cases = {
            # 절 끝(다음 `###` 앞)에 `####` 절을 끼우고 규칙을 그 아래로 옮긴다.
            "실패 규칙을 #### 절로 옮김": moved.replace(
                moved_section, f"{moved_section.rstrip()}\n\n#### 가상 다른 절\n\n- {failed}\n\n", 1
            ),
            "메인 화면 범위 뺌": self.edited_section(waiting, f"로그인 화면에서만 {waiting}"),
            "중국어 전환 조건 뺌": self.edited_section(late, "어느 요청이든 끝나기 전에 `ko`로 바꾸면"),
            "재진입 뒤 이전 요청 문장 지움": self.edited_section(again, ""),
        }
        for name, edited in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(self.missing_rules(edited), [])
        self.assertEqual(self.missing_rules(self.text), [])

    def test_rule_repeated_in_another_section_does_not_matter(self):
        # 교차 검토 재현: 대상 절 밖(「검사와 브라우저에서 볼 것」)에 같은 문장을 더 적어도 대상 절 판정은 그대로다.
        heading = "### 검사와 브라우저에서 볼 것\n"
        self.assertEqual(self.text.count(heading), 1)
        extra = self.text.replace(heading, f"{heading}\n- 두 번째 요청도 실패하면 글자 제목을 그대로 둔다.\n", 1)
        self.assertEqual(self.missing_rules(extra), [])


if __name__ == "__main__":
    unittest.main()

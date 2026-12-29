"""성적 등급을 대고 재수강을 물은 질문에서, 등급의 높낮이를 서버가 대신 견준다.

규정은 종전 성적이 「C+ 등급 이하」인 과목만 재수강할 수 있다고 적는다. 모델은 이 말과 질문의 「D+」를 견주지 못해, 재수강할 수 있는
D+에 「대상이 아닙니다」라고 답했다(2026-12-29 실제 모델. 등급 여덟 개를 다섯 가지 말로 세 번씩, 120번 물으니 23번이 거꾸로였다).
견주는 일은 이 파일이 하고, 모델에는 그 결과를 알려 준다(`compare`). 어떤 질문이 그런 질문인지는 `retake_question.py`가 가린다.

- 찾은 조문: 재수강 조건의 「C+ 등급 이하」 바로 뒤에 그 등급들을 늘어놓는다. 재수강해서 받을 수 있는 성적(「A등급을 초과할 수 없다」)도
  어느 등급까지인지 풀어 적는다. 두 조건을 함께 풀지 않으니 「재수강하면 A0까지 가능해?」에 「A0는 재수강 대상이 아닙니다」라고 답했다.
- 질문 아래: 질문에 적힌 등급이 「C+ 등급 이하」에 드는지 한 줄로 적는다. 늘어놓기만 하면 B+와 B0에 「재수강은 가능합니다」라고 답하기도 했다.
  들지 않으면 「C+보다 높아」도 적는다. 이 말이 없으니 할 수 없는 등급에 C+까지 넣어 「C+ 이상은 안 됩니다」라고 덧붙일 때가 있었다.
  받을 성적이나 예전 성적을 물은 질문에는 들지 않는 등급만 적는다.
- 검색: 「다시 들을 수 있어?」, 「성적이 D+ 나왔는데」는 재수강 조문을 찾지 못했다. 그 조의 제목을 검색어에 더한다(`retake_question.retake_terms`).

조건은 조문에서 읽으므로 규정이 「B0 등급 이하」로 바뀌어도 맞는다. 질문에 등급이나 재수강이 없거나 찾은 조문에 이 조건이 없으면 아무것도
바꾸지 않는다. 숫자로 적은 평점과 점수는 등급이 아니다.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.services.retake_question import GRADES, plain, read, retake_terms, written_grades


_SIGNED = "|".join(map(re.escape, GRADES[:-1]))
# 재수강 조건. 등급 글자 하나만 적은 조건(「C등급 이하」)은 C+가 드는지 알 수 없어 읽지 않는다.
_CONDITION = re.compile(rf"(?P<grade>{_SIGNED}) ?(?:등급 ?)?이하")
# 재수강해서 받을 수 있는 성적. 「A등급을 초과할 수 없다」의 A등급은 A0이다. A+라면 막는 것이 없는 말이 된다.
_HIGHEST = re.compile(rf"(?P<grade>{_SIGNED.removeprefix(re.escape(GRADES[0]) + '|')}|[A-D]) ?등급을 초과할 수 없다")

# 꼭 재수강해야 하는지 물은 질문에 적을 말. 조문은 「재수강할 수 있다」고 적는데, 견준 줄만 주면 모델이 「반드시 재수강해야 합니다」라고도 답했다.
_NOT_A_MUST = "재수강은 할 수 있는 것이지 해야 하는 것이 아니다."
# 필수 과목에서 받은 F는 다르다. 필수 과목은 이수해야 한다고 정한 조를 함께 보내도, 모델은 F가 이수하지 못한 것인 줄 몰라 「의무가 아닙니다」라고 답했다.
# 「반드시」를 빼도 그런 답이 남았다.
_A_MUST = "F를 받은 필수 과목은 아직 이수하지 못한 과목이라 반드시 재수강해서 이수해야 한다."
# 이 말이 없으면 조문의 조건이나 필수 과목은 이수해야 한다는 말만 옮기고, 재수강해야 하는지는 답하지 않을 때가 있었다.
_SAY_IF_IT_MUST = "꼭 재수강해야 하는지 답에 씁니다."


@dataclass(frozen=True)
class Comparison:
    snippets: tuple[str, ...]  # 조건을 풀어 적은 조문들. 조건이 없는 조문은 받은 그대로다.
    note: str  # 질문 아래에 적을 한 줄. 견줄 종전 성적이나 조건이 없으면 비어 있다.
    asked: bool  # 그 등급의 재수강을 물은 질문인지. 다른 일을 물은 질문(「D+ 재수강 신청은 언제 해?」)이면 아니다.
    barred: bool = False  # 재수강을 물었는데 적은 등급이 모두 조건에 들지 않는지


def compare(snippets: Sequence[str], question: str, search_words: str = "") -> Comparison | None:
    """질문의 등급을 찾은 조문의 재수강 조건과 견준다. 등급과 재수강을 적은 질문이 아니거나 조문에 조건이 없으면 None이다.

    등급과 재수강을 적고 다른 일을 물은 질문(「D+ 재수강 신청은 언제 해?」)에도 조문은 풀어 적는다. 그대로 보내니 묻지도 않은 「D+는 재수강
    대상에 해당하지 않습니다」를 답에 섞었다. 견준 줄은 할 수 없는 등급일 때만 적는다. 「A0 받은 과목 재수강하면 신청 학점에 포함돼?」에 풀어
    적기만 하니 「A0 등급을 받은 과목은 재수강이 가능하며」라고 답했다. 이때는 되는지 안 되는지 답하라는 말도 붙인다. 견준 줄만 적으니
    「B0 과목 재수강 신청은 언제 해?」에 B0가 안 된다는 말 없이 「확인할 수 없습니다」라고만 답했다.
    받을 성적이나 예전 성적을 물은 질문도 그렇다. 「D+는 든다」까지 적어 주니 「예전 D+ 기록은 어떻게 돼?」에 「재수강할 수 있습니다」라고만
    답하기도 했다.
    """

    reading = read(question, search_words)
    if reading is None:
        return None
    limits, written = {}, []
    for snippet in snippets:
        lines = snippet.split("\n")
        for index, line in enumerate(lines):
            if "재수강" not in line:
                continue
            if match := _CONDITION.search(line):
                limits.setdefault(match["grade"], match.group())
                line = _insert(line, match.end(), f"({', '.join(_down_from(match['grade']))})")
            if match := _HIGHEST.search(line):
                highest = _full(match["grade"])
                above = GRADES[:GRADES.index(highest)]
                line = _insert(line, match.end(), f"({highest}까지 받을 수 있고 {', '.join(above)}는 받을 수 없다)")
            lines[index] = line
        written.append("\n".join(lines))
    if tuple(written) == tuple(snippets):
        return None
    if len(limits) != 1:
        # 조건이 둘로 갈리면(학부와 대학원) 학생이 어느 쪽인지 모르므로 풀어 적기만 한다.
        return Comparison(tuple(written), "", reading.sure)
    limit, wording = limits.popitem()
    allowed = _allowed((grade for grade, hoped in reading.grades if not hoped), limit)
    barred = reading.sure and bool(allowed) and not any(allowed.values())
    terms = retake_terms(question, search_words)
    if not reading.sure or "성적의" in terms and not (reading.must or reading.can):
        allowed = {grade: inside for grade, inside in allowed.items() if not inside}
    names = _spoken(question)
    sentences = [
        f"{grade}{names.get(grade, '')}는 " + (f"「{wording}」에 든다." if inside else f"{limit}보다 높아 「{wording}」에 들지 않는다.")
        for grade, inside in allowed.items()
    ]
    if reading.must and allowed and all(allowed.values()):
        if "F" not in allowed:
            # 필수 과목이면 「D+는 통과한 성적이라 이미 이수한 것이다」도 적어 보았는데, 「D+는 재수강 대상이 아니므로 졸업할 수 있습니다」라고 답했다.
            sentences.append(f"{_NOT_A_MUST} {_SAY_IF_IT_MUST}")
        elif reading.required:
            sentences.append(f"{_A_MUST} {_SAY_IF_IT_MUST}")
        else:
            # 필수 과목인지 적지 않은 F다. 「해야 하는 것이 아니다」까지만 적으면 필수 과목의 F에는 틀린 말이 된다.
            sentences.append(f"{_NOT_A_MUST} 다만 {_A_MUST}")
    elif unsaid := [grade for grade, inside in allowed.items() if not inside or grade == limit and len(terms) == 2]:
        # 할 수 없는 등급은 무엇을 물었든 안 된다고 답해야 한다. 이 말이 없으니 「A0 재수강하면 최대 몇 점까지 받을 수 있어?」에 「A0까지 받을 수
        # 있습니다」라고만 답했다. 조건에 적힌 바로 그 등급(C+)은 되는지만 물었을 때 붙인다. 조문의 조건만 옮기고 끝날 때가 있었다.
        # 「C+도 되는지」라고만 적으니 될 것으로 읽고 「A0는 재수강이 가능합니다. … A0는 대상에서 제외됩니다」라고 답하기도 했다.
        sentences.append(f"{', '.join(unsaid)}가 되는지 안 되는지 답에 씁니다.")
    return Comparison(tuple(written), " ".join(sentences), reading.sure, barred)


def conditions(text: str) -> tuple[str, str]:
    """규정 글에서 읽은 (재수강할 수 있는 종전 성적, 재수강해서 받을 수 있는 가장 높은 성적). 읽지 못한 것은 빈 글이다.

    규정의 적는 법이 바뀌어 읽지 못하면 아무것도 견주지 않는다. 새 개정본을 올리기 전에 `api/scripts/eval_retrieval.py`가 이것으로 알려 준다.
    """

    lines = [line for line in text.split("\n") if "재수강" in line]
    limit, highest = (next(filter(None, map(pattern.search, lines)), None) for pattern in (_CONDITION, _HIGHEST))
    return limit.group() if limit else "", _full(highest["grade"]) if highest else ""


def _spoken(question: str) -> dict[str, str]:
    """질문이 등급을 말로 적었으면(「씨쁠」) 견준 줄의 등급 뒤에 붙일 그 말. 「C+(씨쁠)」처럼 적어야 모델이 어느 등급인지 안다."""

    text = plain(question)
    said = {grade: text[start:end].upper() for grade, start, end in written_grades(text)}
    return {grade: f"({word})" for grade, word in said.items() if grade.casefold() not in text}


def _full(grade: str) -> str:
    return grade if len(grade) == 2 else grade + "0"


def _insert(line: str, position: int, text: str) -> str:
    return line[:position] + text + line[position:]


def _down_from(grade: str) -> tuple[str, ...]:
    return GRADES[GRADES.index(grade):]


def _allowed(received: Iterable[str], limit: str) -> dict[str, bool]:
    """종전 성적마다 조건에 드는지. 글자 하나로 적은 「C」는 C+일 수도 C0일 수도 있어서, 둘 다 들거나 둘 다 들지 않을 때만 넣는다."""

    allowed = {}
    for grade in received:
        inside = {full in _down_from(limit) for full in GRADES if full.startswith(grade)}
        if len(inside) == 1:
            allowed[grade] = inside.pop()
    return allowed

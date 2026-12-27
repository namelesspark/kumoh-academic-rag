"""가상 학생의 학기별 성적과 비교과 점수. 모두 꾸민 값이고 실제 학생의 기록이 아니다.

- D02~D04(2023학년도 입학): 여기에 학기별 성적을 적는다. 2023·2024학년도에 들은 과목은 curriculum_ce_2023.py의 종전 과목 코드로,
  2025학년도부터 들은 과목은 curriculum_ce.py의 지금 과목 코드로 적는다. 졸업 요건 진단(graduation_rules.py)에 적힌 총학점·영역별 학점과
  합계가 같아야 한다(api/tests/test_student_record.py가 견준다).
- D05~D08(2025학년도 입학): 과목별 이수 내역(course_diagnosis.py)에 이미 성적이 있어 그 기록을 그대로 읽는다. 여기에는 비교과 점수만 더한다.

교양선택·일반선택으로 골라 들은 과목은 elective_courses.py의 코드로 적는다. 학교 책자에 실린 과목만 있고, 이름을 지어내지 않는다.
"""

from dataclasses import dataclass

from app.services.course_diagnosis import COURSE_HISTORIES
from app.services.elective_courses import ELECTIVES, ElectiveKind


@dataclass(frozen=True)
class Enrollment:
    """한 학기에 들은 한 과목. 교육과정표에 있는 과목은 code로, 골라 들은 과목은 kind(구분)와 credits(학점)로 적는다.

    elective는 골라 들은 과목의 코드(elective_courses.py)다. 화면에 이름을 적는 데만 쓴다.
    """

    term: tuple[int, int]  # (연도, 학기)
    grade: str
    code: str | None = None
    kind: ElectiveKind | None = None
    credits: int | None = None
    elective: str | None = None


def _term(year: int, semester: int, *rows: tuple) -> tuple[Enrollment, ...]:
    """한 학기의 기록. ("CD0062", "B+")는 교육과정표의 과목, ("LA0200", "B0")는 골라 들은 과목(elective_courses.py)이다."""
    return tuple(
        Enrollment((year, semester), grade, kind=ELECTIVES[code].kind, credits=ELECTIVES[code].credits, elective=code)
        if code in ELECTIVES else Enrollment((year, semester), grade, code=code)
        for code, grade in rows
    )


# D02 — 130학점을 모두 채웠다. 평점평균 398.0/130 = 3.06(졸업 기준표 문서의 D02와 같은 값).
_D02 = (
    *_term(2023, 1, ("LA0299", "B+"), ("LA0500", "B0"), ("LA0501", "C+"), ("LA0502", "A0"), ("CD0058", "A0"), ("CD0003", "B+"), ("CD0059", "B0")),
    *_term(2023, 2, ("LA0365", "B0"), ("LA0515", "C+"), ("LA0513", "B0"), ("CD0005", "B0"), ("CD0060", "B+"), ("CD0088", "A0")),
    *_term(2024, 1, ("LA0514", "C+"), ("CD0017", "B+"), ("CD0062", "B0"), ("CD0006", "A0"), ("CD0010", "B+"), ("LA0200", "B0")),
    *_term(2024, 2, ("CD0013", "C+"), ("CD0086", "B+"), ("CD0014", "B0"), ("CD0090", "A0"), ("LA0183", "B0")),
    *_term(2025, 1, ("GA3020", "C0"), ("GA3021", "B0"), ("GA3019", "C+"), ("GA3007", "B+"), ("LA0371", "B+"), ("DA1005", "B0")),
    *_term(2025, 2, ("GA3028", "B+"), ("GA3026", "B0"), ("GA3029", "C+"), ("GA3012", "B0"), ("LA0262", "B0"), ("FA3065", "C+")),
    *_term(2026, 1, ("GA3033", "B+"), ("GA3036", "C+"), ("GA3035", "C+"), ("DA1017", "B0"), ("DA1003", "B0")),
    *_term(2026, 2, ("GA3039", "B+"), ("LA0424", "B+"), ("LA0430", "B0"), ("FA3071", "B0"), ("DA1026", "C+"), ("DA1008", "C+")),
)
# D03 — 84학점. F를 받은 네 과목을 모두 재수강으로 지웠고, 2024학년도 2학기 평점평균 1.38로 학사경고를 한 번 받았다.
# 자료구조(CD0062)와 컴퓨터구조(CD0013)는 지금 과목(GA3006·GA3015)으로 재수강했다.
_D03 = (
    *_term(2023, 1, ("LA0299", "C+"), ("LA0500", "D+"), ("LA0501", "C0"), ("LA0502", "B0"), ("CD0058", "B0"), ("CD0003", "B0"), ("CD0059", "C+")),
    *_term(2023, 2, ("LA0365", "C+"), ("LA0515", "F"), ("LA0513", "C0"), ("CD0005", "C0"), ("CD0060", "C+"), ("CD0088", "B0")),
    *_term(2024, 1, ("LA0514", "D+"), ("CD0017", "C+"), ("CD0062", "F"), ("CD0006", "B0"), ("LA0300", "C+"), ("LA0275", "B0")),
    *_term(2024, 2, ("LA0515", "C0"), ("CD0013", "F"), ("CD0086", "C0"), ("CD0090", "D+")),
    *_term(2025, 1, ("GA3006", "C+"), ("GA3007", "C+"), ("GA3020", "F"), ("LA0183", "B0")),
    *_term(2025, 2, ("GA3026", "B0"), ("DA1010", "C+"), ("LA0258", "B0")),
    *_term(2026, 1, ("GA3020", "C0"), ("GA3021", "C+"), ("LA0426", "C+")),
    *_term(2026, 2, ("GA3015", "C+"), ("LA0262", "B0")),
)
# D04 — 130학점을 모두 채웠고 성적도 좋다. 비교과 점수만 부족하다.
_D04 = (
    *_term(2023, 1, ("LA0299", "A0"), ("LA0500", "B+"), ("LA0501", "B0"), ("LA0502", "A0"), ("CD0058", "A+"), ("CD0003", "A0"), ("CD0059", "B+")),
    *_term(2023, 2, ("LA0365", "B+"), ("LA0515", "B0"), ("LA0513", "B+"), ("CD0005", "B0"), ("CD0060", "A0"), ("CD0088", "A0")),
    *_term(2024, 1, ("LA0514", "B0"), ("CD0017", "A0"), ("CD0062", "B+"), ("CD0006", "A0"), ("CD0064", "B+"), ("CD0011", "C+")),
    *_term(2024, 2, ("CD0013", "B0"), ("CD0086", "A0"), ("CD0066", "A0"), ("CD0067", "B+"), ("LA0200", "B+"), ("LA0165", "B0")),
    *_term(2025, 1, ("GA3020", "B0"), ("GA3019", "B+"), ("GA3023", "B0"), ("GA3025", "B+"), ("LA0371", "A0"), ("DA1001", "B0")),
    *_term(2025, 2, ("GA3012", "B+"), ("GA3028", "A0"), ("GA3031", "C+"), ("LA0369", "B+"), ("DA1010", "B0"), ("DA1026", "B+")),
    *_term(2026, 1, ("GA3033", "A0"), ("GA3036", "B0"), ("LA0425", "A0"), ("DA1013", "B0"), ("DA1028", "B+")),
    *_term(2026, 2, ("GA3039", "A0"), ("GA3042", "C+"), ("LA0430", "B+"), ("DA1036", "B0"), ("FA3006", "A0")),
)

TRANSCRIPTS: dict[str, tuple[Enrollment, ...]] = {
    "demo-d02": _D02,
    "demo-d03": _D03,
    "demo-d04": _D04,
    # 이 학생들이 골라 들은 과목은 모두 교양선택이다(course_diagnosis.py의 Taken).
    **{
        history.student_id: tuple(
            Enrollment(entry.term, entry.grade, code=entry.code) if entry.code
            else Enrollment(entry.term, entry.grade, kind="general_elective", credits=entry.credits, elective=entry.elective)
            for entry in history.taken
        )
        for history in COURSE_HISTORIES
    },
}
# 2025학년도 입학 가상 학생이 지금까지 승인받은 비교과·자기주도 마일리지(점). D02~D04의 점수는 graduation_rules.py에 있다.
APPROVED_MILEAGE = {"demo-d05": 520, "demo-d06": 310, "demo-d07": 640, "demo-d08": 120}

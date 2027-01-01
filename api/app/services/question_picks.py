"""학생에게 지금 물어볼 만한 질문을 골라 준다(저장소 소유자 요청, 2026-12-28).

진료 접수와 같다. 접수처가 접수지(학적 기록)를 보고 「이것부터 여쭤 보세요」 하고 일러 주는 일이다. 답은 하지 않는다.

- 고르는 일은 이 파일의 규칙이 한다. 학적 기록은 서버 밖으로 나가지 않고 AI에도 보내지 않는다(app/api/v1/chat.py와 같은 원칙).
- 질문은 여기 적어 둔 글만 쓴다. 기록 질문은 record_questions.py가 「내 기록을 묻는 말」로 읽는 글이고,
  규정 질문은 검색이 맞는 조문을 찾는 글이다. 글을 고치면 답이 달라질 수 있어 테스트가 네 언어를 모두 확인한다.
- 맞는 질문을 모두 급한 것부터 돌려준다. 화면은 이 대화에서 아직 묻지 않은 것 네 개를 보이므로, 물을수록 다음 질문이 올라온다.
- 질문에는 학생의 숫자를 넣지 않는다. 규정 질문은 AI로 가고, 이어 묻기는 앞 질문도 함께 보내기 때문이다.
  숫자는 고른 까닭(reason)에만 적는다.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from app.schemas.question_picks import QuestionPick
from app.services.academic_calendar import ACADEMIC_CALENDAR
from app.services.course_diagnosis import position_after
from app.services.course_fields import FIELDS, field_grades
from app.services.localize import Lang, Phrasebook, amount, pick
from app.services.record_phrases import LABELS
from app.services.student_record import Progress, build_student_record, read_progress


SOON = timedelta(days=60)   # 수강신청 날짜는 시작하기 60일 전부터 끝나는 날까지만 말한다

EN_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
HI_MONTHS = ("जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर")


@dataclass(frozen=True)
class Question:
    source: Literal["record", "rule"]
    text: str


QUESTIONS = {
    # 내 기록으로 답한다. AI가 꺼져 있어도 네 언어에서 답이 나온다.
    "warning": Question("record", "학사경고 받았는데 어떻게 해야 해?"),
    "retake": Question("record", "내가 재수강해야 하는 과목 있어?"),
    "gpa": Question("record", "내 평점평균 알려줘"),
    "required": Question("record", "나 전공필수 뭐 남았어?"),
    "credits": Question("record", "나 졸업학점 얼마나 남았어?"),
    "next_term": Question("record", "나 다음 학기에 뭐 들어야 해?"),
    "strength": Question("record", "내가 잘하는 분야가 뭐야?"),
    "mileage": Question("record", "나 비교과 마일리지 얼마나 부족해?"),
    "graduation": Question("record", "나 졸업까지 뭐가 부족해?"),
    "grades": Question("record", "내 지난 학기 성적 알려줘"),
    # 규정에서 찾는다. 외국어 질문은 AI가 검색할 말을 정하므로 AI가 켜져 있어야 답이 나온다.
    "tuition": Question("rule", "9학기 이상 등록하면 등록금은 얼마야?"),
    "thesis": Question("rule", "졸업논문 제출 자격이 뭐야?"),
    "double_major": Question("rule", "복수전공 지원자격이 뭐야?"),
    "requirements": Question("rule", "졸업 요건이 뭐야?"),
    "term_credits": Question("rule", "한 학기에 최대 몇 학점까지 신청할 수 있어?"),
}
# 로그인하지 않은 사람에게는 누구에게나 맞는 규정 질문을 권한다. 기록 질문은 답할 수 없어 권하지 않는다.
FOR_GUESTS = ("requirements", "term_credits", "double_major")

PICK_WORDS = Phrasebook({
    QUESTIONS["warning"].text: ("I got an academic warning, what should I do?", "我受到学业警告了，该怎么办？"),
    QUESTIONS["retake"].text: ("Which courses do I need to retake?", "我有需要重修的课吗？"),
    QUESTIONS["gpa"].text: ("What is my GPA?", "我的绩点是多少？"),
    QUESTIONS["required"].text: ("Which required courses do I still need to take?", "我还有哪些必修课没修？"),
    QUESTIONS["credits"].text: ("How many credits do I have left?", "我还差多少学分？"),
    QUESTIONS["next_term"].text: ("What should I take next semester?", "下学期我该选什么课？"),
    QUESTIONS["strength"].text: ("Which area am I best at?", "我最擅长哪方面的课？"),
    QUESTIONS["mileage"].text: ("How many extracurricular points am I missing?", "我的非学科里程还差多少？"),
    QUESTIONS["graduation"].text: ("What am I missing for graduation?", "我离毕业还差什么？"),
    QUESTIONS["grades"].text: ("Show my grades for last semester", "我上学期的成绩怎么样？"),
    QUESTIONS["tuition"].text: ("How much is tuition from the ninth semester?", "第九学期起学费是多少？"),
    QUESTIONS["thesis"].text: ("Who is eligible to submit a graduation thesis?", "提交毕业论文的资格是什么？"),
    QUESTIONS["double_major"].text: ("What are the eligibility requirements for a double major?", "双专业的申请资格是什么？"),
    QUESTIONS["requirements"].text: ("What are the graduation requirements?", "毕业要求是什么？"),
    QUESTIONS["term_credits"].text: ("What is the maximum number of credits per semester?", "一个学期最多可以选多少学分？"),
    # 고른 까닭. 질문 옆에 붙는 짧은 꼬리표라 문장으로 쓰지 않는다.
    "지난 학기 학사경고": ("Academic warning last semester", "上学期受到学业警告"),
    "학사경고 {count}회 연속": ("{count} academic warnings in a row", "连续{count}次学业警告"),
    "F로 남은 필수 과목 {count}개": ("Required courses with an F: {count}", "{count}门必修课成绩为F"),
    "졸업 기준보다 {missing} 낮은 평점평균": ("GPA {missing} below the graduation minimum", "平均绩点比毕业标准低{missing}"),
    "밀린 전공필수 {count}과목": ("Required major courses behind schedule: {count}", "{count}门专业必修课未按时修"),
    "졸업까지 {missing}": ("{missing} left to graduate", "距离毕业还差{missing}"),
    "{day} 수강신청 시작": ("Course registration starts {day}", "{day}开始选课"),
    "{day}까지 수강신청": ("Course registration ends {day}", "选课截至{day}"),
    "졸업까지 {left}": ("{left} until graduation", "距离毕业还有{left}"),
    "{field} 평점평균 {gpa}": ("GPA in {field}: {gpa}", "{field}平均绩点{gpa}"),
    "비교과 마일리지 {missing} 부족": ("{missing} of extracurricular mileage short", "非学科里程还差{missing}"),
    "졸업까지 {count}가지 남음": ("Requirements left for graduation: {count}", "毕业要求还差{count}项"),
    "지난 학기 평점평균 {gpa}": ("Last semester's GPA: {gpa}", "上学期平均绩点{gpa}"),
    "다음이 9학기째": ("Next semester is the ninth", "下学期是第九学期"),
    "졸업논문 남음": ("Graduation thesis still to do", "毕业论文尚未完成"),
    "밀린 과목 없음": ("No courses behind schedule", "没有落下的课程"),
})


def _day(day: date, lang: Lang) -> str:
    return pick(lang, f"{day.month}월 {day.day}일", f"{EN_MONTHS[day.month - 1]} {day.day}", f"{day.month}月{day.day}日", f"{day.day} {HI_MONTHS[day.month - 1]}")


def _reason(template: str, lang: Lang, **slots: object) -> str:
    return PICK_WORDS(template, lang).format(**slots)


def _registration(progress: Progress, today: date, lang: Lang) -> str | None:
    """이 학생의 다음 학년이 수강신청하는 날. 날짜가 멀거나 지났거나, 어느 줄인지 일정표에 없으면(4년 과정을 마친 학생) None."""

    grade = str(position_after(len(progress.terms) + 1)[0])
    for event in ACADEMIC_CALENDAR.get(progress.next_term, ()):
        grades = event.audience.removesuffix("학년").split("·") if event.audience.endswith("학년") else []
        if grade in grades and event.starts_on - SOON <= today <= event.ends_on:
            if today < event.starts_on:
                return _reason("{day} 수강신청 시작", lang, day=_day(event.starts_on, lang))
            return _reason("{day}까지 수강신청", lang, day=_day(event.ends_on, lang))
    return None


def _for_student(student_id: str, today: date, lang: Lang) -> list[tuple[str, str]]:
    """(질문, 고른 까닭)을 급한 것부터. 판정은 학적 기록(build_student_record)의 것을 그대로 쓴다."""

    record, progress = build_student_record(student_id, lang), read_progress(student_id)
    short = {item.key: item for item in record.shortages}
    left = progress.terms_left
    failed = [course for item in record.shortages for course in item.courses if course.status == "retake"]
    behind = [course for course in short["major_required"].courses if course.status == "behind"] if "major_required" in short else []
    found: list[tuple[str, str]] = []

    if record.warning.status == "current":
        count = record.warning.consecutive
        found.append(("warning", _reason("학사경고 {count}회 연속", lang, count=count) if count > 1 else _reason("지난 학기 학사경고", lang)))
    if failed:
        found.append(("retake", _reason("F로 남은 필수 과목 {count}개", lang, count=len(failed))))
    if "gpa" in short:
        found.append(("gpa", _reason("졸업 기준보다 {missing} 낮은 평점평균", lang, missing=short["gpa"].missing_text)))
    if behind:
        found.append(("required", _reason("밀린 전공필수 {count}과목", lang, count=len(behind))))
    if left == 0 and "total_credits" in short:
        # 4년 과정이 끝났는데 학점이 모자란 학생. 다음 학기부터는 신청한 학점에 따라 등록금이 달라진다.
        found.append(("credits", _reason("졸업까지 {missing}", lang, missing=short["total_credits"].missing_text)))
        found.append(("tuition", _reason("다음이 9학기째", lang)))
    if "thesis" in short:
        found.append(("thesis", _reason("졸업논문 남음", lang)))
    if left > 0:
        found.append(("next_term", _registration(progress, today, lang) or _reason("졸업까지 {left}", lang, left=amount(left, "학기", lang))))
        if fields := field_grades(progress):
            best = fields[0]
            found.append(("strength", _reason("{field} 평점평균 {gpa}", lang, field=LABELS(FIELDS[best.field].name, lang), gpa=best.average)))
    if "extracurricular" in short:
        found.append(("mileage", _reason("비교과 마일리지 {missing} 부족", lang, missing=short["extracurricular"].missing_text)))
    if left >= 3 and record.warning.status == "none" and not failed and not behind:
        found.append(("double_major", _reason("밀린 과목 없음", lang)))
    if record.shortages:
        found.append(("graduation", _reason("졸업까지 {count}가지 남음", lang, count=len(record.shortages))))
    # 권할 것이 적은 학생의 빈자리를 채운다. 누구에게나 답이 있다.
    found.append(("grades", _reason("지난 학기 평점평균 {gpa}", lang, gpa=record.terms[-1].gpa)))
    return found


def recommend(student_id: str | None, today: date, lang: Lang = "ko") -> list[QuestionPick]:
    """지금 물어볼 만한 질문을 급한 것부터 돌려준다. student_id가 None이면 로그인하지 않은 사람이다."""

    chosen = [(key, None) for key in FOR_GUESTS] if student_id is None else _for_student(student_id, today, lang)
    return [
        QuestionPick(id=key, question=PICK_WORDS(QUESTIONS[key].text, lang), reason=reason, source=QUESTIONS[key].source)
        for key, reason in chosen
    ]

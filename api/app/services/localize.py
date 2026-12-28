"""서버가 화면에 보내는 글을 화면 언어(한국어·영어·중국어·힌디어)에 맞춰 고른다(#116 화면 언어 설정).

한국어가 원문이다. 영어와 중국어는 원문 옆에 적어 둔 번역이고, 한국어로 답할 때는 번역 표를 거치지 않으므로
응답 글자가 전과 하나도 다르지 않다. 기계 번역은 쓰지 않는다. 표에 없는 글은 원문 그대로 나간다.
힌디어는 한 파일(hindi.py)에 따로 모아 두었다. 그 파일에 없는 글은 영어로 나간다.

학교가 쓴 글(공지 제목·분류·글쓴이, 규정 조문, BISKIT 프로그램 제목·대상)은 여기서 옮기지 않는다.
"""

from collections.abc import Mapping
from typing import Annotated, Literal

from fastapi import Query

from app.services.hindi import HINDI


Lang = Literal["ko", "en", "zh", "hi"]
# 주소의 ?lang= 값. 빠지면 한국어다. 네 값 밖이면 FastAPI가 요청 형식 오류로 보고, main.py가 고정 문구의 400으로 바꾼다.
LangQuery = Annotated[Lang, Query()]


class Phrasebook:
    """한국어 원문을 열쇠로 (영어, 중국어) 번역을 찾는 표. 표에 없는 글과 한국어 요청에는 원문을 그대로 돌려준다.

    힌디어는 같은 열쇠로 hindi.py에서 찾고, 거기에 없으면 영어를 쓴다.
    """

    def __init__(self, entries: Mapping[str, tuple[str, str]]) -> None:
        self._entries = dict(entries)

    def __call__(self, text: str | None, lang: Lang) -> str | None:
        if lang == "ko" or text is None:
            return text
        found = self._entries.get(text)
        if found is None:
            return text
        if lang == "hi":
            return HINDI.get(text, found[0])
        return found[0 if lang == "en" else 1]

    def __contains__(self, text: object) -> bool:
        return text in self._entries

    def entries(self) -> dict[str, tuple[str, str]]:
        return dict(self._entries)


def pick(lang: Lang, ko: str, en: str, zh: str, hi: str | None = None) -> str:
    """네 언어의 글 가운데 하나를 고른다. 힌디어를 적지 않은 글(과목 이름)은 영어로 나간다. 채울 자리가 있는 글은 고른 뒤에 채운다."""

    return {"ko": ko, "en": en, "zh": zh, "hi": en if hi is None else hi}[lang]


# 수량의 단위. 한국어는 숫자 바로 뒤에 붙이고(130학점), 영어는 한 개일 때 단수를 쓴다(1 credit, 2 credits).
# 마지막 칸은 힌디어다. 다섯 낱말 모두 하나일 때와 여럿일 때의 꼴이 같다.
UNITS: dict[str, tuple[str, str, str, str]] = {
    "학점": ("credit", "credits", "学分", "क्रेडिट"),
    "과목": ("course", "courses", "门课", "कोर्स"),
    "회": ("session", "sessions", "次", "सत्र"),
    "점": ("pt", "pts", "分", "अंक"),
    "학기": ("semester", "semesters", "个学期", "सेमेस्टर"),
}


def amount(count: int, unit: str, lang: Lang) -> str:
    """숫자와 단위. 한국어는 숫자 바로 뒤에 단위를 붙인다(1,000점). 단위가 빈 글자면 숫자만 쓴다."""

    number = f"{count:,}"
    if lang == "ko" or not unit:
        return f"{number}{unit}"
    one, many, zh, hi = UNITS[unit]
    return pick(lang, "", f"{number} {one if count == 1 else many}", f"{number}{zh}", f"{number} {hi}")


def shortfall(text: str, lang: Lang) -> str:
    """모자란 양 한 줄. 예: 3학점 부족 / 3 credits short / 还差3学分 / 3 क्रेडिट कम."""

    return pick(lang, f"{text} 부족", f"{text} short", f"还差{text}", f"{text} कम")


def with_list(text: str, items: list[str], lang: Lang) -> str:
    """한 줄 뒤에 목록을 붙인다. 한국어는 원래 꼴(괄호 안에 쉼표로 잇기) 그대로다."""

    return pick(lang, f"{text} ({', '.join(items)})", f"{text}: {', '.join(items)}", f"{text}：{'、'.join(items)}")


def course_ref(name: str, code: str, lang: Lang) -> str:
    """과목 이름과 코드. 예: 자료구조(GA3006) / Data Structure (GA3006)."""

    return f"{name} ({code})" if lang in ("en", "hi") else f"{name}({code})"

"""질문에서 과목 이름을 찾는다. 「나 운체 들었어?」의 운체가 운영체제라는 것을 안다.

출석부 옆에 적어 둔 별명표와 같다. 이름은 교육과정표(curriculum_ce.py, curriculum_ce_2023.py)와 골라 들은 과목(elective_courses.py)에서
가져오고, 학생들이 줄여 부르는 말만 여기에 적는다. 표에 없는 과목은 찾지 않는다.
"""

import re
from functools import lru_cache
from unicodedata import normalize

from app.services import curriculum_ce as curriculum, curriculum_ce_2023 as former, elective_courses as electives
from app.services.hindi import one_spelling


# 줄여 부르는 말. 표의 이름에서 저절로 나오지 않는 것만 적는다. 여러 과목을 뜻하면 모두 적는다.
NICKNAMES: dict[str, tuple[str, ...]] = {
    "자구": ("GA3006",), "운체": ("GA3020",), "컴구": ("GA3015",), "컴네": ("GA3021",), "소공": ("GA3026",), "컴그": ("GA3031",),
    "선대": ("LA0513",), "선형대수": ("LA0513",), "확통": ("LA0515",), "이산": ("LA0514",), "디비": ("GA3007",), "데베": ("GA3007",),
    "컴공입문": ("GA3044",), "컴입": ("GA3044",), "알고리즘": ("GA3019", "GA3042"), "자바": ("GA3005",), "파이썬": ("GA3004",),
    "리눅스": ("GA3013",), "컴파일러": ("GA3034",), "임베디드": ("GA3029",), "컴퓨터보안": ("GA3022",), "시스템보안": ("GA3022",),
    "그래픽스": ("GA3031",), "컴비전": ("GA3036",), "오픈소스프로젝트": ("GA3028",), "소프트웨어프로젝트": ("GA3011",),
    "캡스톤": ("GA3033", "GA3039"), "종합설계": ("GA3033", "GA3039"), "종설": ("GA3033", "GA3039"), "창의설계프로젝트": ("GA3033", "GA3039"),
    "capstone": ("GA3033", "GA3039"), "algorithm": ("GA3019", "GA3042"), "discrete math": ("LA0514",), "database": ("GA3007",),
    "operating system": ("GA3020",), "data structure": ("GA3006",), "computer network": ("GA3021",),
    "computer architecture": ("GA3015",), "compiler": ("GA3034",), "java": ("GA3005",), "python": ("GA3004",), "linux": ("GA3013",),
    "算法": ("GA3019", "GA3042"), "毕业设计": ("GA3033", "GA3039"), "数据库": ("GA3007",), "计算机网络": ("GA3021",),
    "ऑपरेटिंग सिस्टम": ("GA3020",), "डेटा स्ट्रक्चर": ("GA3006",), "डेटाबेस": ("GA3007",), "लीनियर अलजेब्रा": ("LA0513",),
    "एल्गोरिदम": ("GA3019", "GA3042"), "कंप्यूटर नेटवर्क": ("GA3021",), "कंप्यूटर आर्किटेक्चर": ("GA3015",), "कैपस्टोन": ("GA3033", "GA3039"),
}
_LATIN = re.compile(r"[a-z]")
_HANGUL = re.compile(r"[가-힣]")
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
# 과목 이름 바로 뒤에 오면 과목이 아니라 학과·트랙·다른 말이다(인공지능공학부, 인공지능 트랙, 자바스크립트).
_NOT_COURSE = r"(?!\s*(?:공학부|공학과|공학전공|학과|학부|트랙|동아리|학회|전공(?!필수|선택|이|인)|스크립트|대회|자격증|가족))"


def _pattern(name: str) -> str:
    """이름 하나를 찾는 규칙. 한글·한자 이름은 띄어쓰기를 가리지 않고, 영어 이름은 낱말 단위로 복수형까지 찾는다."""
    bare = re.sub(r"\(.*?\)|（.*?）", "", normalize("NFKC", name).casefold()).strip()
    if _DEVANAGARI.search(bare):
        return rf"(?<!\S){re.escape(one_spelling(bare))}(?:्स|स)?(?!\S)"
    if _LATIN.search(bare) and not re.search(r"[가-힣㐀-鿿]", bare):
        return rf"(?<![a-z+#]){re.escape(bare)}s?(?![a-z+#])"
    letters = r"\s*".join(map(re.escape, "".join(bare.split())))
    if re.fullmatch(r"[가-힣]{2}", bare):
        letters = rf"(?<![가-힣]){letters}"  # 두 글자 별명은 낱말의 처음에서만 찾는다(「듣자구」의 자구는 과목이 아니다).
    return rf"(?<![a-z+#가-힣]){letters}{_NOT_COURSE}" if _LATIN.match(bare) else letters + (_NOT_COURSE if _HANGUL.search(bare) else "")


@lru_cache(maxsize=1)
def _table() -> tuple[tuple[re.Pattern, tuple[str, ...]], ...]:
    """(찾는 규칙, 과목 코드). 긴 이름부터 본다. 「인공지능수학」에서 「인공지능」을 또 찾지 않기 위해서다."""
    names: dict[str, set[str]] = {}
    for code, course in curriculum.COURSES.items():
        for name in (course.name, *curriculum.COURSE_NAMES[code][1:]):
            names.setdefault(name, set()).add(code)
    for table in (former.COURSES, electives.ELECTIVES):
        for code, course in table.items():
            for name in (course.name, course.en, course.zh):
                names.setdefault(name, set()).add(former.SAME_COURSE.get(code, code))
    for name, codes in NICKNAMES.items():
        names.setdefault(name, set()).update(codes)
    return tuple(
        (re.compile(_pattern(name)), tuple(sorted(codes)))
        for name, codes in sorted(names.items(), key=lambda item: (-len(item[0]), item[0]))
    )


def find_courses(message: str) -> tuple[tuple[str, ...], str]:
    """(질문에 나온 과목의 코드, 과목 이름을 지운 글). 코드는 질문에 나온 차례대로다."""
    text, found = normalize("NFKC", message).casefold(), []
    if _DEVANAGARI.search(text):
        text = one_spelling(text)
    for pattern, codes in _table():
        while match := pattern.search(text):
            found.append((match.start(), codes))
            text = text[:match.start()] + "\0" * (match.end() - match.start()) + text[match.end():]
    ordered = [code for _, codes in sorted(found) for code in codes]
    return tuple(dict.fromkeys(ordered)), text.replace("\0", "")

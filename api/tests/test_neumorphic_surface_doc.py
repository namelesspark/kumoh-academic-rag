"""설계 문서가 음양각 면(#264) 규칙과 사진 보관 위치를 적었고 옛 문장을 지웠는지 확인한다.

저장소 소유자의 2026-12-05 피드백 2단계다. 홈 첫 화면 불투명 면 위의 볼록·오목 대상, 라이트·다크 면 색과 그림자 값,
같은 면 색을 쓰는 곳과 그대로 두는 곳, 초점·대비·누름 영역 기준을 정해진 절에서 한 번씩 찾는다.
PR #263부터 공식 로고와 사진 네 장은 `api/app/chat_web/art/`에 있으므로 「캠퍼스 사진 배경」의 보관 문장도 본다.
옛 문장(음각·양각을 입력 줄로 한정, 학교 사진을 저장소에 넣지 않음)이 남아 있으면 실패한다.

표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다. CSS 값은 `api/tests/web/landing_design.test.mjs`가 본다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_neumorphic_surface_doc
"""

import re
import unittest
from pathlib import Path

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"
CHAPTER_HEADING = "## 음양각 면 (#264)"
PHOTO_HEADING = "## 캠퍼스 사진 배경"

# 절(`###`)마다 문장 그대로 한 번씩 있어야 하는 규칙. 낱말만 찾으면 뜻을 뒤집거나 범위를 좁힌 문장도 통과한다.
RULES = {
    "### 면 색": (
        "라이트 면은 `#EDF1F6`, 다크 면은 `#13233A`다.",
        "머리글 띠, 메인 아래쪽 면(`.layout`), 두 바닥(`#login-site-footer`, `#main-site-footer`), "
        "캐러셀 양 끝의 흐림은 같은 면 색을 쓴다.",
        "남색 띠와 로그인 카드의 유리 면은 그대로 둔다.",
        "다크 값은 직접 고른 다크(`[data-theme=\"dark\"]`)와 시스템 다크(`prefers-color-scheme: dark`)에 똑같이 넣는다.",
    ),
    "### 그림자 값": (
        "새 토큰을 만들지 않고 이미 있던 `--emboss`·`--deboss` 값을 위 표로 바꿨다.",
    ),
    "### 볼록 면": (
        "기능 카드(`.card`), 교내 사이트 카드(`.quicklink-card`)와 넘김 버튼, 머리글 버튼(`.login`, `.reset`), "
        "기능 패널, 대화 목록 항목은 면과 같은 색의 볼록 면이고 1px 외곽선이 없다.",
        "두 화면의 언어 버튼과 테마 버튼도 같은 볼록 면이다.",
        # 설정 버튼의 볼록 규칙은 화면 구분 없이 걸린다(교차 검토 지적).
        "언어 버튼과 테마 버튼의 볼록 면은 채팅 화면에도 걸린다.",
    ),
    # 교차 검토 두 차례로 실제 적용 조건에 맞췄다. 면 색만 data-view 조건을 타고, 오목 그림자는 입력 줄 규칙이라 두 화면에 남는다.
    "### 오목 면": (
        "누르는 동안(`:active`)에는 볼록 면이 오목 면으로 바뀐다.",
        "로그인 입력은 화면 조건 없이 면 색과 오목 그림자를 쓴다.",
        "질문 입력창의 오목 그림자(`--deboss`)는 첫 화면과 채팅 화면에 모두 걸린다.",
        "질문 입력창 바탕의 면 색은 `body`에 `data-view` 속성이 없을 때만 바뀐다.",
        # chat.js의 메인 진입(setChatView(false))이 화면을 보이기 전에 data-view="home"을 붙인다(세 번째 교차 검토).
        "둘러보기나 로그인으로 메인에 들어오면 `chat.js`가 메인을 보이기 전에 `data-view=\"home\"`을 붙인다.",
        "채팅에서 돌아올 때도 같다.",
        "그래서 정상 진입한 메인과 채팅 화면에서는 질문 입력창에 오목 그림자만 남고 바탕은 예전 입력칸 색이다.",
        "새 입력 바탕은 개발자 도구에서 `data-view` 속성을 지워야 보인다.",
        "언어·테마 메뉴의 고른 항목과 대화 목록의 현재 행은 오목 면이고 채팅 화면에서도 같다.",
        "답변 모드 메뉴의 고른 항목은 오목 그림자 없이 바탕색과 경계로 알린다.",
        "답변 모드 버튼은 메뉴가 열린 동안 오목 면이다.",
    ),
    # 「### 접근성」으로 쓰면 제목 안에 「## 접근성」이 글자 그대로 들어가 test_reduced_motion_doc의 상위 장 세기가 깨진다.
    "### 접근성 기준": (
        "초점은 테마별 2px 실선 고리이고 바탕과 3:1 이상이다.",
        "스크롤되는 캐러셀과 대화 목록에서도 초점 고리가 잘리지 않는다.",
        "본문 글자는 면 위에서 4.5:1 이상이다.",
        "누름 영역은 가로·세로 44px 이상이다.",
    ),
    "### 범위 밖": (
        "채팅 말풍선·입력 줄·답변 카드는 다음 이슈에서 같은 규칙으로 맞춘다.",
    ),
    "### 브라우저에서 볼 것": (
        "이 문서 작업에서는 브라우저를 띄우지 않았다.",
        "통합 뒤 390·1440px 라이트·다크에서 볼록·오목 그림자의 깊이감, 누르는 동안 바뀌는 모양, "
        "캐러셀 끝 흐림이 바닥 면과 이어지는지, 초점 고리가 잘리지 않는지 확인해 PR에 적는다.",
    ),
}

# 그림자 값 표의 줄. 칸을 공백 없이 비교한다. 줄마다 정확히 한 번 있어야 한다.
SHADOW_ROWS = {
    "라이트": (
        "6px 6px 14px rgba(10,37,64,.16), -6px -6px 14px rgba(255,255,255,.95)",
        "inset 3px 3px 7px rgba(10,37,64,.16), inset -3px -3px 7px rgba(255,255,255,.9)",
    ),
    "다크": (
        "6px 6px 14px rgba(0,0,0,.45), -6px -6px 14px rgba(255,255,255,.05)",
        "inset 3px 3px 7px rgba(0,0,0,.5), inset -3px -3px 7px rgba(255,255,255,.05)",
    ),
}

# 「캠퍼스 사진 배경」 장에 문장 그대로 한 번씩 있어야 하는 보관 문장(PR #263, api/docs/BRAND_ASSETS.md).
PHOTO_RULES = (
    "공식 로고(`kumoh-signature.png`)와 캠퍼스 사진 네 장은 저장소의 `api/app/chat_web/art/`에 원본 그대로 보관한다(PR #263).",
    "배포 준비 스크립트(`api/scripts/prepare_brand_assets.py`)가 지문·형식·크기를 검사한 뒤 "
    "`api/app/chat_web/assets/`로 복사한다(`api/docs/BRAND_ASSETS.md`).",
    "배포된 서버에 사진이 없어도 남색 바탕에서 로그인과 기능을 계속 쓴다.",
)

# 다른 장에서 새 범위를 가리키는 문장. 문서 전체(줄을 합친 글)에 한 번씩 있어야 한다.
UPDATED_ELSEWHERE = (
    "**음각·양각** — 홈 첫 화면의 불투명 면 위에서 쓴다.",
    "적용 대상, 면 색, 그림자 값은 아래 「음양각 면」(#264)에 모았다.",
    "머리글 띠와 메인 아래쪽 면(`.layout`)은 같은 불투명 면 색이다(#264, 아래 「음양각 면」).",
    "예전의 흰 고리는 새 라이트 면(`#EDF1F6`)과 약 1.13:1이라 쓰지 않는다.",
    "지금은 공식 로고와 사진 네 장도 `api/app/chat_web/art/`에 보관한다(PR #263, 위 「캠퍼스 사진 배경」).",
    # 교차 검토: 아래 문장을 하나씩 지워도 통과했다.
    "**메인 설정 알약** — 홈 첫 화면 질문 입력 폼 안 언어·테마 알약(`.lang-pill`)은 불투명 면 위의 볼록 면이고 "
    "외곽선 대신 볼록 그림자로 구분한다(#264, 아래 「음양각 면」).",
    "로그인 머리글 띠 안의 언어·테마 버튼도 위 「로그인 설정 묶음」처럼 볼록 면이다(#264).",
    "채팅 화면에서도 언어·테마 버튼은 같은 볼록 면이다(아래 「음양각 면」).",
    "안의 두 버튼은 머리글 띠와 같은 면 색의 볼록 면이고 1px 외곽선이 없다(#264, 아래 「음양각 면」).",
    "**버튼 경계** — 로그인·홈 바닥의 교내 사이트 카드(`.quicklink-card`)와 넘김 버튼, 대화 목록 항목은 "
    "1px 선 대신 볼록 면으로 경계를 보인다(#264, 아래 「음양각 면」).",
    "2단계 음양각(볼록·오목 그림자)은 아래 「음양각 면」(#264)에 적었다.",
    "학교 공식 로고 그림(3단계)과 채팅 화면은 다음 이슈에서 다룬다.",
    "두 바닥 모두 같은 불투명 면 색을 깔아 사진이 비치지 않는다(#264).",
    # 교차 검토: 첫 화면 .layout은 불투명 단색이라 투명 띠·반투명 큰 면 설명이 남으면 안 된다.
    "첫 화면 아래쪽 면(`.layout`)은 #264부터 처음부터 불투명 면 색이라 위쪽 투명 띠가 없다.",
    "첫 화면 `.layout`은 #264부터 반투명 면이 아니다.",
    # 교차 검토: 대화 목록은 불투명 면 색이고 대화 영역 불투명도는 라이트 .70, 다크 .50이다.
    "| 큰 면: 채팅 화면 대화 영역 | `--main-surface` | 라이트 .70, 다크 .50 |",
    "대화 목록(`#conversation-sidebar`)과 목록 항목은 #264부터 반투명 면이 아니라 음양각 면 색의 불투명 면이다.",
    "채팅 화면은 판을 비우고 대화 영역만 반투명 큰 면이다.",
    "지금 첫 화면 `.layout`은 위쪽부터 불투명 면 색이다.",
    # 세 번째 교차 검토: 테마 토큰(chat.css의 --main-bubble·--main-inset·--main-backing) 값, 목록 면, 흐림 미지원 대체 범위.
    "| 말풍선·상태 줄 | `--main-bubble` | 라이트 .80, 다크 .76 |",
    "| 말풍선 안 근거·표·사진 읽기 상자 | `--main-inset` | 라이트 .55, 다크 .30 |",
    "| 입력 안내 줄 `.composer-meta` | `--main-backing` | 라이트 .94, 다크 .84 |",
    "말풍선을 큰 면 위에 놓으면 합성 불투명도는 라이트 약 .94(.70과 .80), 다크 약 .88(.50과 .76)이다(위 「밝은 색과 다크 모드」).",
    "대화 목록은 #264부터 음양각 면 색의 불투명 바탕이고 기존 글자 변수를 쓴다(위 「음양각 면」).",
    "대화 목록과 기능 카드는 이 대체 규칙을 받지 않고 어느 브라우저에서나 음양각 면 색이다.",
    "- 첫 화면 `.layout`과 대화 목록이 불투명 면 색으로 보이고 사진이 비치지 않는지(#264)",
    # 네 번째 교차 검토: 채팅 배경 흐림 확인 항목, 현재 행·메뉴 선택 표시, 머리글·초점·기능 카드, 목록 보강 면.
    "- 채팅 화면 대화 영역 뒤로 사진이 흐리게 비치는지(Chrome·Safari).",
    "현재 대화는 테두리 없이(`border: 0`) 오목 그림자로 표시한다.",
    "언어·테마 메뉴의 고른 항목은 테두리 없이 오목 그림자·체크 표시· `aria-checked`로 알린다(#264).",
    "답변 모드 메뉴의 고른 항목은 바탕색·테두리·체크 표시·`aria-checked`로,",
    "로그인·메인 머리글(`.masthead`)은 #264부터 흐림 없는 불투명 면 색이다.",
    "메인 화면의 초점 고리는 테마별 2px 실선이다(위 「상태와 초점」).",
    "기능 카드는 #264부터 반투명 면이 아니라 음양각 면 색의 불투명 면이라 이 계산에 들지 않는다.",
    "대화 목록 바탕은 불투명 면 색이지만, 목록 안 새 대화 버튼과 안내 글에는 반투명 보강 면이 남는다.",
    # 마지막 원소는 아래 변형 시험이 [-1]로 지운다.
    # 교차 검토: 채팅 머리글 홈·목록 버튼 경계 예외를 지워도 통과했다.
    "채팅 머리글의 홈·대화 목록 버튼은 다음 이슈까지 컨트롤 경계(`--control-line`, 라이트 `#6E8098`)를 쓴다.",
)

# 옛 문장의 조각. 문서 어디에도 남으면 안 된다.
OLD_FRAGMENTS = (
    "입력 줄 안에서만",
    "저장소에 넣지 않으며",
    "이 체크아웃에 없다",
    "경계는 `#6E8098`이다. 그림자 수치는 피드백 값 그대로다",
    "메인 판은 위쪽 56px 뒤부터 반투명 면으로 이어진다",
    "로그인 카드와 상단 띠는 테마 색의 유리",
    "음양각(볼록·오목 그림자), 학교 공식 로고 그림, 채팅 화면은 다음 이슈에서 다룬다",
    "대화 목록 안 버튼은 내용 구분선이 아니라",
    # 교차 검토로 고친 옛 설명. 채팅 설정 버튼·고른 항목도 음양각이고 첫 화면 .layout은 불투명이다.
    "채팅 화면의 버튼 모양은 다음 이슈",
    "`data-view`가 없는 첫 화면에만 건다",
    "윗변이 큰 판의 투명 띠에 걸린다",
    "큰 면: 첫 화면 `.layout`",
    "판과 같은 56px 경계에서 마스크로 시작한다",
    "첫 화면은 판 한 장이고 대화 영역은 투명하다",
    # 두 번째 교차 검토로 고친 옛 설명.
    "채팅 입력 줄과 답변 모드에는 걸지 않는다",
    "선택 메뉴의 고른 항목, 대화 목록의 현재 항목",
    "홈 질문 입력에 오목 면이 걸리지 않는다",
    "목록과 대화 영역이 각자 큰 면",
    "현재 항목 `--main-bubble-active`",
    "대화 목록 항목·버튼·안내·링크 뒤에만",
    "큰 판 위쪽 56px은 투명에서 시작하므로",
    "페이지 전체 높이에서 사진이 흐리게 비치는지",
    "`.layout::before` 흐림이 판 뒤 사진을",
    # 세 번째 교차 검토로 고친 옛 설명.
    "대화 목록은 테마 색의 유리 바탕",
    "선택 바탕(`--main-bubble-active`)으로 표시한다",
    "목록·말풍선·카드·안내 줄 `--glass-dense`다",
    "| .66 (.68) |",
    "| `--main-backing` | .80 |",
    "말풍선(.66)을 큰 면(.50) 위에 놓으면",
    "입력 안내 줄(.80 단독)",
    "`data-view=\"home\"`인 첫 화면에서 질문 입력창 바탕이 어떻게 다른지",
    # 네 번째 교차 검토로 고친 옛 설명.
    "현재 대화는 왼쪽 3px 선",
    "대화 목록은 불투명 면 색이라 따로 깔지 않는다",
    "말풍선·카드(.80)",
    "`.login-card`·`.masthead`의 `blur(1.5px)",
    "메인 화면의 초점 테두리는 흰색",
    "고른 메뉴 항목은 바탕색·테두리·체크 표시",
)


def visible_text(text):
    """HTML 주석(`<!-- … -->`)을 걷어 낸 글. 닫히지 않은 주석은 문서 끝까지 숨은 것으로 본다."""
    return re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.DOTALL)


def joined(text):
    """여러 줄로 이어진 항목의 줄바꿈과 들여쓰기를 공백 하나로 합친다."""
    return re.sub(r"[ \t]*\n[ \t]*", " ", text)


def chapter(text, heading):
    """장 제목 줄부터 다음 `##` 제목 앞(없으면 끝)까지. 제목은 줄 맨 앞에 정확히 한 번 있어야 한다."""
    starts = [m.start() for m in re.finditer(r"^" + re.escape(heading) + r"[ \t]*$", text, re.MULTILINE)]
    if len(starts) != 1:
        raise ValueError(f"{heading!r} 제목이 한 번 있어야 하는데 {len(starts)}번 있다.")
    body = starts[0] + len(heading)
    following = re.search(r"^## ", text[body:], re.MULTILINE)
    end = len(text) if following is None else body + following.start()
    return text[starts[0]:end]


def subsections(chapter_text):
    """장 안의 `###` 절 제목 → 절 본문(제목 줄 제외). `####` 아래 글은 그 절에 넣지 않는다."""
    parts = {}
    for match in re.finditer(r"^(### [^\n]+?)[ \t]*\n(.*?)(?=^#{2,4} |\Z)", chapter_text, re.MULTILINE | re.DOTALL):
        if match.group(1) in parts:
            raise ValueError(f"{match.group(1)!r} 절이 두 번 있다.")
        parts[match.group(1)] = match.group(2)
    return parts


ITEM_START = re.compile(r"(?:[-*]|\d+\.)\s+")


def blocks(text):
    """문단 단위로 묶은 글. 빈 줄·제목·표 줄·코드 울타리에서 끊고, 목록 항목은 새 묶음으로 시작한다."""
    found, current, fenced = [], [], False

    def flush():
        if current:
            found.append(" ".join(current))
            current.clear()

    for raw in text.split("\n"):
        line = raw.strip()
        if line.startswith("```"):
            flush()
            fenced = not fenced
        elif fenced or line.startswith("|"):
            flush()
            if line:
                found.append(line)
        elif not line or re.match(r"#{1,6}\s", line):
            flush()
        elif ITEM_START.match(line):
            flush()
            current.append(ITEM_START.sub("", line, count=1))
        else:
            current.append(line)
    flush()
    return found


def sentences(text):
    """문단을 마침표 뒤 공백에서 나눈 문장들. 목록 표시는 뗀다."""
    return [part for block in blocks(text) for part in re.split(r"(?<=[.?!])\s+", block.strip()) if part]


def table_rows(section_text):
    """표 줄을 칸 목록으로. 칸 앞뒤 공백과 감싼 역따옴표를 걷는다."""
    rows = []
    for line in section_text.split("\n"):
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            rows.append([cell.strip().strip("`") for cell in line[1:-1].split("|")])
    return rows


def missing_rules(text):
    """규칙 문장·표 값·사진 보관 문장 가운데 제자리에 한 번씩 있지 않은 것들."""
    parts = subsections(chapter(text, CHAPTER_HEADING))
    missing = []
    for heading, rule_sentences in RULES.items():
        found = sentences(parts.get(heading, ""))
        missing.extend(s for s in rule_sentences if found.count(s) != 1)
    rows = table_rows(parts.get("### 그림자 값", ""))
    for theme, values in SHADOW_ROWS.items():
        if rows.count([theme, *values]) != 1:
            missing.append(f"그림자 값 표의 {theme} 줄")
    photo = sentences(chapter(text, PHOTO_HEADING))
    missing.extend(s for s in PHOTO_RULES if photo.count(s) != 1)
    whole = joined(text)
    missing.extend(s for s in UPDATED_ELSEWHERE if whole.count(s) != 1)
    return missing


def leftover_old_sentences(text):
    whole = joined(text)
    return [fragment for fragment in OLD_FRAGMENTS if fragment in whole]


class HelperTest(unittest.TestCase):
    """도우미 동작을 가상 문서로 확인한다."""

    def test_chapter_stops_at_next_chapter(self):
        doc = f"## 위\n- 가\n{CHAPTER_HEADING}\n### 절\n- 나\n## 다음 장\n- 다\n"
        self.assertEqual(chapter(doc, CHAPTER_HEADING), f"{CHAPTER_HEADING}\n### 절\n- 나\n")

    def test_missing_or_duplicate_chapter_fails(self):
        with self.assertRaises(ValueError):
            chapter("## 다른 장\n- 가\n", CHAPTER_HEADING)
        with self.assertRaises(ValueError):
            chapter(f"{CHAPTER_HEADING}\n{CHAPTER_HEADING}\n", CHAPTER_HEADING)

    def test_table_rows_strip_cells(self):
        self.assertEqual(table_rows("| | 가 |\n|---|---|\n| 라이트 | `a, b` |\n"),
                         [["", "가"], ["---", "---"], ["라이트", "a, b"]])

    def test_hidden_rule_is_not_counted(self):
        self.assertEqual(visible_text("앞 <!-- 숨김 -->뒤"), "앞 뒤")


class NeumorphicSurfaceDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = visible_text(UI_NOTES.read_text(encoding="utf-8"))

    def test_rules_values_and_photo_storage_are_in_place(self):
        self.assertEqual(missing_rules(self.text), [])

    def test_old_sentences_are_gone(self):
        self.assertEqual(leftover_old_sentences(self.text), [])

    def test_removing_changing_or_moving_a_rule_fails(self):
        # 실제 문서를 메모리에서만 바꿔, 규칙 하나를 지우거나 값을 고치거나 다른 절로 옮기면 잡히는지 본다.
        focus = RULES["### 접근성 기준"][0]
        cases = {
            "볼록 대상 문장 지움": self.text.replace(RULES["### 볼록 면"][0], "", 1),
            "면 색 조건을 채팅까지 넓힘": self.text.replace(RULES["### 오목 면"][3], "질문 입력창 바탕의 면 색은 채팅 화면에서도 바뀐다.", 1),
            "채팅 머리글 버튼 경계 예외 지움": self.text.replace(UPDATED_ELSEWHERE[-1], "", 1),
            "라이트 면 색 바꿈": self.text.replace("라이트 면은 `#EDF1F6`", "라이트 면은 `#FFFFFF`", 1),
            "다크 볼록 그림자 바꿈": self.text.replace(SHADOW_ROWS["다크"][0], SHADOW_ROWS["다크"][0].replace(".45", ".30"), 1),
            "초점 문장을 범위 밖 절로 옮김": self.text.replace(focus, "", 1).replace(
                "### 범위 밖\n", f"### 범위 밖\n\n- {focus}\n", 1),
            "본문 대비를 3:1로 낮춤": self.text.replace("본문 글자는 면 위에서 4.5:1", "본문 글자는 면 위에서 3:1", 1),
            "사진 보관 문장 지움": self.text.replace(PHOTO_RULES[0], "", 1),
            "유리 면 유지 문장 지움": self.text.replace(RULES["### 면 색"][2], "", 1),
            # 교차 검토 재현: 아래 문장을 하나씩 지워도 통과했다.
            "브라우저 확인 목록 지움": self.text.replace(RULES["### 브라우저에서 볼 것"][1].split(", 캐러셀")[0], "", 1),
            "메인 설정 알약 문장 지움": self.text.replace("**메인 설정 알약** — 홈 첫 화면", "**메인 설정 알약** —", 1),
            "버튼 경계 문장 지움": self.text.replace("1px 선 대신 볼록 면으로 경계를 보인다", "", 1),
            "#260 갱신 안내 지움": self.text.replace(UPDATED_ELSEWHERE[10], "", 1),
            "data-view=home 문장 지움": self.text.replace(RULES["### 오목 면"][4], "", 1),
        }
        for name, edited in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(edited, self.text)
                self.assertNotEqual(missing_rules(edited), [])

    def test_old_sentence_put_back_fails(self):
        # 줄이 나뉘어 들어와도 잡는다.
        edited = self.text + "\n- **음각·양각** — 불투명 입력 줄\n  안에서만 쓴다.\n- 학교 사진은 저장소에 넣지 않으며 받는다.\n"
        found = leftover_old_sentences(edited)
        self.assertIn("입력 줄 안에서만", found)
        self.assertIn("저장소에 넣지 않으며", found)


if __name__ == "__main__":
    unittest.main()

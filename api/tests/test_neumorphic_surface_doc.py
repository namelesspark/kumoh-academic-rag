"""설계 문서가 음양각 면(#264) 규칙과 사진 보관 위치를 적었고 옛 문장을 지웠는지 확인한다.

저장소 소유자의 2026-12-05 피드백 2단계다. 볼록·오목 대상, 라이트·다크 면 색과 그림자 값, 같은 면 색을 쓰는 곳과
그대로 두는 곳, 초점·대비·누름 영역 기준을 「음양각 면」 장에 적는다. 값은 #265 화면을 1440px 라이트·다크에서 잰 값과
`chat.css` 선언이다.

검사는 세 겹이다.
- 「음양각 면」 장은 문장 목록과 글자 그대로 같아야 한다. 목록에 없는 문장이 있거나 목록의 문장이 빠지면 실패한다.
  교차 검토가 매번 다른 줄을 빼고 통과를 확인했다. 장 전체를 맞대어 보면 어느 줄을 빼도 실패한다.
- 다른 장에서 #264로 고친 문장과 「캠퍼스 사진 배경」의 사진 보관 문장(PR #263)은 문서에 한 번씩 있고,
  바로 위 제목이 정해진 제목이어야 한다. 절 제목이 사라져 문장이 앞 절로 넘어가도 실패한다(교차 검토 지적).
- 옛 문장(음각·양각을 입력 줄로 한정, 학교 사진을 저장소에 넣지 않음 등)이 문서 어디에든 남으면 실패한다.

표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다. CSS 값은 `api/tests/web/landing_design.test.mjs`가 본다.

실행(저장소 루트):
    python -B -m unittest api.tests.test_neumorphic_surface_doc
"""

import re
import unittest
from pathlib import Path

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"
CHAPTER_HEADING = "## 음양각 면 (#264)"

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

# 「음양각 면」 장의 문장 전부. 빈 문자열 키는 첫 `###` 앞의 머리말이다. 표 줄은 한 줄이 한 항목이다.
# 이 장을 고치면 이 목록도 함께 고친다.
CHAPTER = {
    "": (
        "저장소 소유자의 2026-12-05 화면 피드백 2단계다.",
        "원문은 「이런 음양각 디자인이 웹사이트에도 나타나야 해.」다.",
        "이 결정은 예전의 「경계는 그림자보다 얇은 선을 쓴다」 규칙을 대신한다.",
        "음양각은 같은 색 진흙판을 볼록하게 빚거나 오목하게 판 모양이다.",
        # 교차 검토: 채팅 화면 설정 버튼은 반투명 입력 안내 줄 위에서도 볼록하다. 불투명한 것은 버튼 자체의 면이다.
        "판이 비치거나 색이 다르면 그림자가 어색해 보여 볼록·오목 면 자체는 불투명 단색으로 칠한다.",
    ),
    "### 면 색": (
        "라이트 면은 `#EDF1F6`, 다크 면은 `#13233A`다.",
        # 교차 검토: 채팅 화면의 .layout은 투명이라 면 색은 첫 화면 조건이다.
        "두 화면 머리글 띠, 첫 화면의 메인 아래쪽 면(`.layout`), 두 바닥(`#login-site-footer`, `#main-site-footer`)은 "
        "같은 면 색을 불투명하게 깔고 흐림을 쓰지 않는다.",
        "대화 목록 판과 언어·테마 메뉴 판도 같은 면 색이다.",
        "두 판에는 1px 테두리가 남는다.",
        "캐러셀 양 끝의 흐림은 같은 면 색에서 투명으로 흐려진다.",
        "남색 띠와 로그인 카드의 유리 면(`blur(1.5px)`)은 그대로 둔다.",
        "다크 값은 직접 고른 다크(`[data-theme=\"dark\"]`)와 시스템 다크(`prefers-color-scheme: dark`)에 똑같이 넣는다.",
    ),
    "### 그림자 값": (
        "| | 볼록(`--emboss`) | 오목(`--deboss`) |",
        "|---|---|---|",
        *(f"| {theme} | `{emboss}` | `{deboss}` |" for theme, (emboss, deboss) in SHADOW_ROWS.items()),
        "새 토큰을 만들지 않고 이미 있던 `--emboss`·`--deboss` 값을 위 표로 바꿨다.",
        "두 토큰을 함께 쓰는 입력 줄의 질문 칸과 답변 모드 버튼도 깊이가 조금 달라진다.",
    ),
    "### 볼록 면": (
        "기능 카드(`.card`), 교내 사이트 카드(`.quicklink-card`), 넘김 버튼(`.quicklink-nav`), 머리글 버튼(`.login`, `.reset`), "
        "기능 패널(`.feature-panel`), 현재가 아닌 대화 목록 항목은 테두리 없이 면 색과 볼록 그림자(`--emboss`)를 쓴다.",
        "언어 알약(`.lang-pill`)과 테마 버튼도 같은 볼록 면이고 채팅 화면에서도 같다.",
        # 교차 검토: 입력 안내 줄은 설정 묶음 바로 앞 요소다. 버튼 뒤는 .chat의 반투명 면, 흐림 미지원이면 .layout 대체 면이다.
        "채팅 화면에서 이 두 버튼 뒤에는 대화 영역(`.chat`)의 반투명 면이 보이고, "
        "배경 흐림을 지원하지 않으면 `.layout`의 `--panel-surface`가 보인다.",
        "뒤의 면과 상관없이 두 버튼 자체는 불투명 면 색이다.",
    ),
    "### 오목 면": (
        # chat.js의 선택 메뉴는 연 동안 버튼에 aria-expanded="true"를 붙이고, chat.css는 그 버튼을 오목하게 그린다.
        "메뉴를 열어 `aria-expanded=\"true\"`인 언어 알약과 테마 버튼, 언어·테마 메뉴의 고른 항목, 현재 대화 행, 펼친 보관 토글은 "
        "테두리 없이 면 색과 오목 그림자(`--deboss`)를 쓴다.",
        "언어 알약과 테마 버튼은 메뉴를 연 동안 손을 떼도 오목 면이다.",
        "현재 대화 행에는 왼쪽 선이 없다.",
        "누르는 동안(`:active`)에는 볼록 버튼과 카드가 오목 면으로 바뀐다.",
        # 교차 검토: chat.css의 누름 규칙은 비활성 넘김 버튼과 기능 패널에 걸리지 않는다.
        "끝에 닿아 비활성인 넘김 버튼과 기능 패널은 누르는 동안에도 볼록 면 그대로다.",
        # 교차 검토: 로그인 입력(chat.css `#login-form input`)과 질문 입력창(`.composer textarea`) 테두리는 1.5px이다.
        "로그인 입력은 면 색과 오목 그림자에 1.5px 테두리를 쓴다.",
        "질문 입력창의 바탕과 그림자는 첫 화면과 채팅 화면이 같다.",
        "바탕은 라이트 `#F5F8FC`, 다크 `#0B1626`이고 오목 그림자와 1.5px 테두리를 쓴다.",
        "채팅 화면에서만 질문 입력창 높이를 44px로 고정하고 크기 조절을 막는다.",
        # chat.js의 메인 진입(setChatView(false))이 화면을 보이기 전에 data-view="home"을 붙인다.
        "`body:not([data-view])`에 건 새 입력 바탕 규칙은 메인 화면에 걸리지 않는다.",
        "둘러보기나 로그인으로 메인에 들어오면 `chat.js`가 메인을 보이기 전에 `data-view=\"home\"`을 붙인다.",
        "채팅에서 돌아올 때도 같다.",
        "답변 모드 메뉴의 고른 항목은 오목 그림자 없이 `--main-bubble-active` 바탕과 테두리로 알린다.",
        "답변 모드 버튼은 메뉴가 열린 동안 오목 면이다.",
    ),
    # 「### 접근성」으로 쓰면 제목 안에 「## 접근성」이 글자 그대로 들어가 test_reduced_motion_doc의 상위 장 세기가 깨진다.
    "### 접근성 기준": (
        "초점은 테마별 2px 실선 고리(`--focus-ring`)다.",
        "라이트는 `#0A2540`, 다크는 `#FFFFFF`이고 아래 비활성 넘김 버튼을 빼면 바탕과 3:1 이상이다.",
        # 교차 검토: chat.css의 배경 일시정지 버튼·`.pet`·`.transcript` 초점은 흰 고리와 남색 띠를 쓴다. `.pet`은 기본 자리도 같다.
        "배경 일시정지 버튼, 테크모 버튼(기본 자리와 옮긴 자리 모두), 대화 영역(`.transcript`)은 흰 2px 고리 뒤에 남색 6px 띠를 깔아 어느 바탕에서도 3:1을 넘는다.",
        # 교차 검토: 비활성 넘김 버튼의 opacity .4가 고리까지 옅게 한다. #0A2540 40%를 #EDF1F6 위에 겹치면 약 2.37:1이다.
        "끝에 닿아 비활성인 넘김 버튼은 버튼 전체가 불투명도 .4라 초점 고리도 옅어져 라이트 면과 약 2.37:1, 다크 면과 약 3.69:1이다.",
        "이 버튼은 라이트에서 3:1 기준에 못 미쳐 화면 코드에서 고쳐야 한다.",
        "기능 카드는 고리를 2px 바깥에 그린다.",
        # 교차 검토: 4px 안쪽 고리는 대화 행 안의 버튼에만 걸리고, 목록의 새 대화 버튼은 2px 바깥이다.
        "캐러셀 카드와 대화 행 안의 버튼은 스크롤 영역에서 잘리지 않게 고리를 4px 안쪽에 그린다.",
        "대화 목록의 새 대화 버튼은 기능 카드처럼 고리를 2px 바깥에 그린다.",
        "본문 글자는 면 위에서 4.5:1 이상이다.",
        "누름 영역은 가로·세로 44px 이상이다.",
        "새 전환 효과(transition)는 넣지 않았다.",
    ),
    "### 범위 밖": (
        "채팅 말풍선·입력 줄·답변 카드는 다음 이슈에서 같은 규칙으로 맞춘다.",
        "머리글의 학교 로고 그림은 3단계에서 다룬다.",
        "보라·인디고 그라데이션, 장식용 점·막대, 외부 글꼴·공용 배포망(CDN)은 쓰지 않는다.",
    ),
    "### 브라우저에서 볼 것": (
        "이 장의 면 색·그림자·테두리·초점 값은 #265 화면을 1440px 라이트·다크에서 잰 값과 맞췄다.",
        "390px 화면, 누르는 동안 바뀌는 모양, 캐러셀 끝 흐림이 바닥 면과 이어지는지는 통합 뒤 확인해 PR에 적는다.",
    ),
    "### 검사": (
        "`api/tests/test_neumorphic_surface_doc.py`는 이 장의 문장이 검사 목록과 글자 그대로 같은지 본다.",
        "목록에 없는 문장이 있거나 목록의 문장이 빠지면 실패한다.",
        "이 장을 고치면 검사 목록도 함께 고친다.",
        "「캠퍼스 사진 배경」의 사진 보관 문장과 다른 장에서 #264로 고친 문장도 한 번씩 있는지 본다.",
        "음각·양각을 입력 줄로 한정하던 옛 문장이나 학교 사진을 저장소 밖에 둔다던 옛 문장이 문서 어디에든 남으면 실패한다.",
    ),
}

GLASS_LAYOUT = "## 유리 화면의 배치와 대비 보완"
DEMO_LOGIN = "## 시연 계정 로그인과 둘러보기"
THEME = "## 밝은 색과 다크 모드(#131)"
STAGE1 = "## 첫 화면 정리 — 로그인 머리글·테마 버튼·전폭 바닥 (#260)"
FLOOR = "### 바닥 폭"
PHOTO = "## 캠퍼스 사진 배경"
DEMO_RECORD = "## 시연 화면 검증 기록 (2026-11-14)"
CHAT_AXIS = "## 채팅 화면과 가운데 축 (#88)"
LOGO_BAND = "### 밝은 로고와 이어지는 판"
GLASS = "### 반투명 기준"
CONTRAST = "### 대비 계산 가정과 결과"
BROWSER = "### 브라우저 확인"

# `###` 절이 들어 있어야 할 상위 `##` 장. 상위 장 제목이 사라져 절이 앞 장으로 넘어가도 잡는다(교차 검토 지적).
ANSWER_MODE = "## 입력 상자 안 답변 모드와 반투명 패널 (#110)"
CONVERSATION_MENU = "## 대화 메뉴·보관함·삭제 확인 창 (#104)"
PARENT_CHAPTER = {
    FLOOR: STAGE1,
    LOGO_BAND: CONVERSATION_MENU,
    GLASS: ANSWER_MODE,
    CONTRAST: ANSWER_MODE,
    BROWSER: ANSWER_MODE,
}


def expected_chapter(heading):
    """필수 문장이 들어 있어야 할 `##` 장. `##` 제목이면 그 자신이다."""
    return PARENT_CHAPTER.get(heading, heading)

# 「음양각 면」 장 밖의 필수 문장과 바로 위 제목. 사진 보관 문장(PR #263, api/docs/BRAND_ASSETS.md)과
# 다른 장에서 #264로 고친 문장 전부다. 문서 순서대로 적었다.
ELSEWHERE = (
    # 교차 검토: 볼록·오목 면은 테두리 대신 그림자로 경계를 보이고, 비활성 넘김 버튼 초점은 라이트에서 예외다.
    (GLASS_LAYOUT, "#264부터 볼록·오목 면의 버튼과 카드는 테두리 없이 그림자로 경계를 보인다(아래 「음양각 면」)."),
    (GLASS_LAYOUT, "입력창 경계와 키보드 초점은 3:1 검사를 유지한다."),
    # 교차 검토: 대화 목록 판 테두리는 바탕과 라이트 약 1.37:1, 다크 약 2.07:1이라 3:1 경계가 아니다.
    (GLASS_LAYOUT, "대화 목록 판의 1px 테두리는 판을 나누는 장식이라 3:1 검사에서 뺀다(라이트 약 1.37:1, 다크 약 2.07:1)."),
    (GLASS_LAYOUT, "라이트에서 비활성 넘김 버튼의 초점 고리(약 2.37:1)는 예외다."),
    (DEMO_LOGIN, "로그인 카드는 테마 색의 유리이고 흐림은 최대 1.5px이다."),
    (DEMO_LOGIN, "머리글 띠와 첫 화면의 메인 아래쪽 면(`.layout`)은 같은 불투명 면 색이다(#264, 아래 「음양각 면」)."),
    (DEMO_LOGIN, "로그인 카드 흐림은 1.5px이며 메인 아래쪽 면은 흐리지 않는다."),
    (THEME, "큰 면 .70 사이로 사진이 비치고 말풍선(.80)을 겹친 합성 불투명도는 .94다."),
    (THEME, "기능 카드는 #264부터 반투명 면이 아니라 음양각 면 색의 불투명 면이라 이 계산에 들지 않는다."),
    (THEME, "**음각·양각** — 볼록·오목 버튼과 카드는 자기 면을 불투명 면 색으로 칠한다."),
    (THEME, "첫 화면, 머리글, 대화 목록에서는 뒤의 판도 같은 면 색이다."),
    (THEME, "채팅 화면처럼 뒤의 판이 반투명해도 버튼 자체는 불투명 면 색의 볼록 면이다."),
    (THEME, "적용 대상, 면 색, 그림자 값은 아래 「음양각 면」(#264)에 모았다."),
    (THEME, "입력 줄의 질문 칸은 오목(`--deboss`), 답변 모드 버튼은 볼록(`--emboss`)이고 메뉴가 열린 동안은 오목으로 바뀐다."),
    (THEME, "사진 위 반투명 패널과 로그인 카드의 유리 면에는 쓰지 않는다."),
    # 교차 검토: 「상태와 초점」의 예외 목록을 「음양각 면」과 같게 맞췄다.
    (THEME, "라이트는 남색, 다크는 흰색이라 아래 예외를 빼면 3:1을 넘는다."),
    (THEME, "흰 고리 뒤에 남색 6px 띠를 까는 곳은 배경 일시정지 버튼, 테크모 버튼(기본 자리와 옮긴 자리 모두), 대화 영역(`.transcript`)이다."),
    (THEME, "메뉴 항목은 안쪽 고리를 쓴다."),
    (THEME, "끝에 닿아 비활성인 넘김 버튼은 불투명도 .4가 고리에도 걸려 라이트에서 3:1에 못 미친다(아래 「음양각 면」)."),
    (THEME, "언어·테마 메뉴의 고른 항목은 테두리 없이 오목 그림자·체크 표시· `aria-checked`로 알린다(#264)."),
    (THEME, "답변 모드 메뉴의 고른 항목은 바탕색·테두리·체크 표시·`aria-checked`로,"),
    (THEME, "열린 모드 버튼은 테두리 색·오목 그림자·`aria-expanded`로 알린다."),
    (THEME, "안의 두 버튼은 머리글 띠와 같은 면 색의 볼록 면이고 1px 외곽선이 없다(#264, 아래 「음양각 면」)."),
    (THEME, "글자는 테마 글자색이라 면 위에서 4.5:1을 넘는다."),
    (THEME, "초점은 위 「상태와 초점」의 테마별 2px 실선 고리이고 면과 3:1 이상이다."),
    (THEME, "예전의 흰 고리는 새 라이트 면(`#EDF1F6`)과 약 1.13:1이라 쓰지 않는다."),
    (THEME, "테크모 버튼(`.pet`)은 기본 자리든 끌어 옮긴 자리든 배경 일시정지 버튼처럼 흰 2px 고리 뒤에 남색 6px 띠를 깐다."),
    (THEME, "옮기면 판 없이 사진 위에 놓일 수 있어서다."),
    (THEME, "**메인 설정 알약** — 홈 첫 화면 질문 입력 폼 안 언어·테마 알약(`.lang-pill`)은 불투명 면 위의 볼록 면이고 "
            "외곽선 대신 볼록 그림자로 구분한다(#264, 아래 「음양각 면」)."),
    # 교차 검토: 680px 이하 채팅 화면은 로고를 감추고 이름 글자를 낭독기용으로만 남긴다.
    (THEME, "첫 화면과 681px 이상 채팅 화면은 같은 규칙이다."),
    (THEME, "680px 이하 채팅 화면은 위 「좁은 채팅 머리글」대로 로고를 감추고 이름 글자를 화면 낭독기용으로만 남긴다."),
    (THEME, "로그인 머리글 띠 안의 언어·테마 버튼도 위 「로그인 설정 묶음」처럼 볼록 면이다(#264)."),
    (THEME, "채팅 화면에서도 언어·테마 버튼은 같은 볼록 면이다(아래 「음양각 면」)."),
    (THEME, "대화 영역(`.transcript`)의 초점은 안쪽 6px 남색 띠 위 흰 2px 고리(안쪽 2~4px)라 어느 바탕에서도 3:1을 넘는다."),
    (THEME, "첫 화면 아래쪽 면(`.layout`)은 #264부터 처음부터 불투명 면 색이라 위쪽 투명 띠가 없다."),
    (THEME, "**버튼 경계** — 로그인·홈 바닥의 교내 사이트 카드(`.quicklink-card`)와 넘김 버튼, 현재가 아닌 대화 목록 항목은 "
            "1px 선 대신 볼록 면으로 경계를 보인다(#264, 아래 「음양각 면」)."),
    (THEME, "현재 대화 행은 오목 면이다."),
    (THEME, "채팅 머리글의 홈·대화 목록 버튼은 다음 이슈까지 컨트롤 경계(`--control-line`, 라이트 `#6E8098`)를 쓴다."),
    (STAGE1, "2단계 음양각(볼록·오목 그림자)은 아래 「음양각 면」(#264)에 적었다."),
    (STAGE1, "학교 공식 로고 그림(3단계)과 채팅 화면은 다음 이슈에서 다룬다."),
    (FLOOR, "두 바닥은 머리글 띠와 같은 불투명 면 색을 깐다(#264, 아래 「음양각 면」)."),
    (PHOTO, "공식 로고(`kumoh-signature.png`)와 캠퍼스 사진 네 장은 저장소의 `api/app/chat_web/art/`에 원본 그대로 보관한다(PR #263)."),
    (PHOTO, "배포 준비 스크립트(`api/scripts/prepare_brand_assets.py`)가 지문·형식·크기를 검사한 뒤 "
            "`api/app/chat_web/assets/`로 복사한다(`api/docs/BRAND_ASSETS.md`)."),
    (PHOTO, "배포된 서버에 사진이 없어도 남색 바탕에서 로그인과 기능을 계속 쓴다."),
    (DEMO_RECORD, "이 기록 당시에는 사진 네 장과 Gugi 제목·로고가 체크아웃에 없었다."),
    (DEMO_RECORD, "지금은 공식 로고와 사진 네 장도 `api/app/chat_web/art/`에 보관한다(PR #263, 위 「캠퍼스 사진 배경」)."),
    (DEMO_RECORD, "제목 그림은 배포 준비 때 그린다."),
    (CHAT_AXIS, "대화 목록은 #264부터 음양각 면 색의 불투명 바탕이고 기존 글자 변수를 쓴다(위 「음양각 면」)."),
    (CHAT_AXIS, "현재 대화는 테두리 없이(`border: 0`) 오목 그림자로 표시한다."),
    (CHAT_AXIS, "예전 왼쪽 3px 선은 보이지 않는다."),
    (CHAT_AXIS, "기다리는 요청은 작은 진행 표시(`--current-mark`, 라이트 학교 파랑·다크 노랑)로 알린다."),
    # 교차 검토: 면 색은 첫 화면 조건이다. 채팅 화면 판은 투명하고 흐림 미지원 환경은 --panel-surface다.
    # 교차 검토: 라이트 머리글은 면 색 위 로고에만 남색 받침(--logo-plate), 다크는 받침이 투명하다.
    (LOGO_BAND, "밝은 로고 그림 `kumoh-signature-light.png`를 받으면 머리글에 표시한다."),
    # 교차 검토: 680px 이하 채팅 화면은 로고와 대체 글자를 숨긴다(「좁은 채팅 머리글」).
    (LOGO_BAND, "680px 이하 채팅 화면에서는 로고와 대체 글자를 화면에서 숨긴다(위 「좁은 채팅 머리글」)."),
    (LOGO_BAND, "라이트 머리글은 `#EDF1F6` 면이라 로고에만 남색 받침(`--logo-plate`)을 깔고, "
                "다크 머리글은 `#13233A` 면이라 받침이 투명하다(#264)."),
    (LOGO_BAND, "680px 이하 채팅 화면에서는 이 글자도 화면 낭독기용으로만 남는다."),
    (LOGO_BAND, "메인 판은 테두리와 둥근 모서리가 없다."),
    (LOGO_BAND, "첫 화면에서는 판 색이 머리글 띠와 같은 면 색이다(#264, 위 「음양각 면」)."),
    (LOGO_BAND, "채팅 화면의 판은 투명하고, 배경 흐림을 지원하지 않는 환경에서는 `--panel-surface`를 쓴다."),
    (LOGO_BAND, "두 바닥 모두 같은 불투명 면 색을 깔아 사진이 비치지 않는다(#264)."),
    # 교차 검토: 표 줄은 마지막 흐림 칸까지 한 줄 전체를 본다.
    (GLASS, "| 큰 면: 채팅 화면 대화 영역 | `--main-surface` | 라이트 .70, 다크 .50 | `blur(16px) saturate(1.3)` |"),
    (GLASS, "| 말풍선·상태 줄 | `--main-bubble` | 라이트 .80, 다크 .76 | 말풍선은 `blur(10px)` |"),
    (GLASS, "| 말풍선 안 근거·표·사진 읽기 상자 | `--main-inset` | 라이트 .55, 다크 .30 | 없음 |"),
    (GLASS, "| 입력 안내 줄 `.composer-meta` | `--main-backing` | 라이트 .94, 다크 .84 | `blur(10px)` |"),
    (GLASS, "첫 화면 `.layout`은 #264부터 반투명 면이 아니다."),
    (GLASS, "머리글 띠와 같은 불투명 면 색을 처음부터 깔아 뒤의 사진과 흐림 층이 비치지 않는다(위 「음양각 면」)."),
    (GLASS, "대화 목록(`#conversation-sidebar`)과 목록 항목은 #264부터 반투명 면이 아니라 음양각 면 색의 불투명 면이다."),
    (GLASS, "기능 카드와 기능 패널도 같은 면 색의 볼록 면이다."),
    (GLASS, "채팅 화면은 판을 비우고 대화 영역만 반투명 큰 면이다."),
    (GLASS, "판 `--panel-surface`, 말풍선·안내 줄 `--glass-dense`다."),
    # 교차 검토: 흐림 미지원 채팅 화면은 .layout이 --panel-surface, .chat이 투명이다.
    (GLASS, "이때 채팅 화면은 `.layout`이 `--panel-surface`를 깔고 대화 영역(`.chat`)은 투명해져 큰 면이 판 한 장이 된다."),
    (GLASS, "대화 목록과 기능 카드는 이 대체 규칙을 받지 않고 어느 브라우저에서나 음양각 면 색이다."),
    (GLASS, "로그인 화면의 `--glass-*` 값과 `.login-card`의 `blur(1.5px) saturate(1.2)`는 바꾸지 않았다."),
    (GLASS, "로그인·메인 머리글(`.masthead`)은 #264부터 흐림 없는 불투명 면 색이다."),
    (GLASS, "메인 화면의 초점 고리는 테마별 2px 실선이다(위 「상태와 초점」)."),
    (GLASS, "라이트는 남색이라 새 면 색 위에서도 3:1을 넘는다."),
    (GLASS, "예외는 흰 고리와 남색 띠를 쓰는 배경 일시정지 버튼·테크모 버튼·대화 영역과, "
            "라이트에서 3:1에 못 미치는 비활성 넘김 버튼이다(위 「음양각 면」)."),
    (GLASS, "#264 전의 흰 고리는 라이트 면(`#EDF1F6`)과 약 1.13:1이라 쓰지 않는다."),
    (GLASS, "질문 입력창 초점도 같은 `--focus-ring` 2px 실선이다."),
    (CONTRAST, "#264 전에는 큰 판 위쪽 56px이 투명이라 그 띠에 걸치는 입력 안내 줄을 큰 판 없이 계산했다."),
    (CONTRAST, "지금 첫 화면 `.layout`은 위쪽부터 불투명 면 색이다."),
    (CONTRAST, "그래서 채팅 화면의 반투명 큰 면 위에 글자를 바로 놓지 않고 상태 줄 뒤에 `--main-bubble`을 깐다."),
    (CONTRAST, "대화 목록 바탕은 불투명 면 색이지만, 목록 안 새 대화 버튼과 안내 글에는 반투명 보강 면이 남는다."),
    (CONTRAST, "말풍선을 큰 면 위에 놓으면 합성 불투명도는 라이트 약 .94(.70과 .80), 다크 약 .88(.50과 .76)이다(위 「밝은 색과 다크 모드」)."),
    (CONTRAST, "입력 안내 줄은 라이트 .94, 다크 .84 단독으로 계산한다."),
    (CONTRAST, "글자 4.5:1 여부는 `landing_design.test.mjs`가 이 값으로 다시 계산한다."),
    # 교차 검토: 대화 목록은 첫 화면에서 숨으므로(chat.js의 sidebar.hidden) 확인 화면을 나눈다.
    (BROWSER, "- 둘러보기 직후 첫 화면 `.layout`이 불투명 면 색으로 보이고 사진이 비치지 않는지(#264)."),
    (BROWSER, "대화 목록은 이 화면에서 숨는다."),
    # 교차 검토: 머리글 새 대화(chat.js `reset` 처리)는 입력만 비우고, 채팅 전환은 질문을 보낼 때 일어난다.
    (BROWSER, "- 둘러보기 뒤 가상 질문을 보내 채팅 화면으로 넘어간 다음 대화 목록이 불투명 면 색으로 보이는지(#264)."),
    # 교차 검토: 960px 이하는 채팅 전환 뒤에도 서랍이 닫혀 있고(chat.js 목록 닫기), 새 대화는 첨부·패널까지 비운다.
    (BROWSER, "960px 이하에서는 채팅 화면으로 넘어가도 목록이 닫혀 있어 머리글의 대화 목록 버튼을 눌러 연다."),
    (BROWSER, "머리글의 새 대화는 입력·첨부·열린 기능 패널을 비우고 첫 화면에 머문다."),
    (BROWSER, "- 채팅 화면 대화 영역 뒤로 사진이 흐리게 비치는지(Chrome·Safari)."),
    # 교차 검토: 좁은 화면에서 이름을 숨기는 것은 답변 모드 버튼이고, 언어 알약은 이름을 그대로 보인다.
    (BROWSER, "- 메뉴가 화면 가장자리에서 잘리지 않는지, 360·390·480px에서 답변 모드 버튼(`.mode-pill`)이 아이콘과 꺾쇠만 보이는지"),
    (BROWSER, "- 360·390px 두 화면에서 언어 알약은 언어 이름을 그대로 보이는지"),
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
    "채팅 화면의 버튼 모양은 다음 이슈",
    "`data-view`가 없는 첫 화면에만 건다",
    "윗변이 큰 판의 투명 띠에 걸린다",
    "큰 면: 첫 화면 `.layout`",
    "판과 같은 56px 경계에서 마스크로 시작한다",
    "첫 화면은 판 한 장이고 대화 영역은 투명하다",
    "채팅 입력 줄과 답변 모드에는 걸지 않는다",
    "선택 메뉴의 고른 항목, 대화 목록의 현재 항목",
    "홈 질문 입력에 오목 면이 걸리지 않는다",
    "목록과 대화 영역이 각자 큰 면",
    "현재 항목 `--main-bubble-active`",
    "대화 목록 항목·버튼·안내·링크 뒤에만",
    "큰 판 위쪽 56px은 투명에서 시작하므로",
    "페이지 전체 높이에서 사진이 흐리게 비치는지",
    "`.layout::before` 흐림이 판 뒤 사진을",
    "대화 목록은 테마 색의 유리 바탕",
    "선택 바탕(`--main-bubble-active`)으로 표시한다",
    "목록·말풍선·카드·안내 줄 `--glass-dense`다",
    "| .66 (.68) |",
    "| `--main-backing` | .80 |",
    "말풍선(.66)을 큰 면(.50) 위에 놓으면",
    "입력 안내 줄(.80 단독)",
    "현재 대화는 왼쪽 3px 선",
    "대화 목록은 불투명 면 색이라 따로 깔지 않는다",
    "말풍선·카드(.80)",
    "`.login-card`·`.masthead`의 `blur(1.5px)",
    "메인 화면의 초점 테두리는 흰색",
    "고른 메뉴 항목은 바탕색·테두리·체크 표시",
    "밝은 입력 상자 안은 지금처럼 `--blue`를 쓴다",
    "누르는 동안(`:active`)에는 볼록 면이 오목 면으로 바뀐다",
    "**음각·양각** — 홈 첫 화면의 불투명 면 위에서 쓴다",
    "오목 그림자에 1px 테두리",
    "질문 입력창은 첫 화면과 채팅 화면이 같다",
    "360·390·480px에서 버튼이 아이콘과 꺾쇠만 보이는지",
    "다크는 `#FFFFFF`이고 바탕과 3:1 이상이다",
    "반투명 판 위에서도 3:1을 넘는다",
    "예외는 배경 일시정지 버튼(흰 고리와 남색 띠)과 메뉴 항목",
    "대화 영역(`.transcript`)만은",
    "예외는 대화 영역의 흰 고리와 남색 띠",
    "끌어 옮긴 테크모 버튼",
    "판 색은 머리글 띠와 같은 면 색이다",
    "캐러셀 카드와 대화 목록 버튼은",
    "첫 화면 `.layout`과 대화 목록이 불투명 면 색으로 보이고",
    "머리글의 새 대화로 채팅 화면에 들어가",
    "새 대화는 입력만 비우고",
    "남색 위에 바로 표시한다",
    "**음각·양각** — 첫 화면, 머리글, 대화 목록의 불투명 면 위에서 쓴다",
    "불투명 단색 면 위에서만 쓴다",
    "예시 질문 알약을 제외한 버튼·입력창·판의 경계와 키보드 초점은 3:1 검사를 유지한다",
    "반투명 입력 안내 줄 위에",
    "채팅 화면 입력 안내 줄처럼",
    "테두리가 남은 입력창·판의 경계",
    "첫 화면과 채팅 화면 모두 같은 규칙이다",
)

HEADING_LINE = re.compile(r"^(#{2,4} [^\n]*?)[ \t]*$", re.MULTILINE)
CHAPTER_LINE = re.compile(r"^(## [^\n]*?)[ \t]*$", re.MULTILINE)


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


def sections(chapter_text):
    """머리말("")과 `###` 절 제목 → 본문. 같은 절 제목이 두 번 있으면 오류다."""
    first = re.search(r"^### ", chapter_text, re.MULTILINE)
    parts = {"": chapter_text if first is None else chapter_text[:first.start()]}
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
    """문단을 마침표 뒤 공백에서 나눈 문장들. 목록 표시는 뗀다. 표 줄은 한 줄이 한 항목이다."""
    return [part for block in blocks(text) for part in re.split(r"(?<=[.?!])\s+", block.strip()) if part]


def sentence_pattern(sentence):
    """문장 속 공백 자리에 줄바꿈과 들여쓰기도 맞는 정규식. 여러 줄로 이어 쓴 문장을 원문에서 찾는다."""
    return re.compile(r"\s+".join(re.escape(word) for word in sentence.split(" ")))


def heading_before(text, position, pattern=HEADING_LINE):
    """`position` 앞에서 가장 가까운 제목 줄. 기본은 `##`~`####`, CHAPTER_LINE을 주면 `##`만 본다."""
    last = None
    for match in pattern.finditer(text, 0, position):
        last = match.group(1)
    return last


def chapter_problems(text):
    """「음양각 면」 장이 목록과 다른 곳. 절 구성, 절마다 문장 순서와 개수까지 같아야 한다."""
    found = sections(chapter(text, CHAPTER_HEADING))
    problems = []
    if list(found) != list(CHAPTER):
        problems.append(f"절 구성이 다르다: {list(found)}")
    for heading, expected in CHAPTER.items():
        actual = sentences(found.get(heading, ""))
        if actual != list(expected):
            extra = [s for s in actual if s not in expected]
            missing = [s for s in expected if s not in actual]
            problems.append(f"{heading or '머리말'}: 빠짐 {missing}, 목록 밖 {extra}, 순서·개수 {len(actual)}/{len(expected)}")
    return problems


def misplaced_elsewhere(text):
    """장 밖 필수 문장 가운데 한 번만 있지 않거나, 바로 위 제목이 정해진 제목이 아닌 것들."""
    problems = []
    for heading, sentence in ELSEWHERE:
        matches = list(sentence_pattern(sentence).finditer(text))
        if len(matches) != 1:
            problems.append(f"{len(matches)}번: {sentence}")
        elif heading_before(text, matches[0].start()) != heading:
            problems.append(f"{heading} 아래가 아님: {sentence}")
        elif heading_before(text, matches[0].start(), CHAPTER_LINE) != expected_chapter(heading):
            problems.append(f"{expected_chapter(heading)} 장 안이 아님: {sentence}")
    return problems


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

    def test_sections_keep_intro_and_table_lines(self):
        parts = sections(f"{CHAPTER_HEADING}\n\n머리 하나. 머리 둘.\n\n### 표\n\n| 가 | 나 |\n|---|---|\n\n- 끝.\n")
        self.assertEqual(sentences(parts[""]), ["머리 하나.", "머리 둘."])
        self.assertEqual(sentences(parts["### 표"]), ["| 가 | 나 |", "|---|---|", "끝."])

    def test_heading_before_and_wrapped_sentence(self):
        doc = "## 장\n\n### 앞 절\n\n- 하나\n  둘 셋.\n\n### 뒤 절\n"
        match = sentence_pattern("하나 둘 셋.").search(doc)
        self.assertIsNotNone(match)
        self.assertEqual(heading_before(doc, match.start()), "### 앞 절")

    def test_hidden_rule_is_not_counted(self):
        self.assertEqual(visible_text("앞 <!-- 숨김 -->뒤"), "앞 뒤")


class NeumorphicSurfaceDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = visible_text(UI_NOTES.read_text(encoding="utf-8"))
        cls.chapter_text = chapter(cls.text, CHAPTER_HEADING)

    def test_chapter_matches_list_exactly(self):
        self.assertEqual(chapter_problems(self.text), [])

    def test_sentences_elsewhere_are_in_their_sections(self):
        self.assertEqual(misplaced_elsewhere(self.text), [])

    def test_old_sentences_are_gone(self):
        self.assertEqual(leftover_old_sentences(self.text), [])

    def test_removing_any_chapter_line_fails(self):
        # 실제 문서를 메모리에서만 바꿔, 장 안의 내용 있는 줄을 하나씩 지우면 모두 잡히는지 본다(교차 검토 재현의 일반형).
        lines = self.chapter_text.split("\n")
        for index, line in enumerate(lines):
            if not line.strip() or index == 0:
                continue
            with self.subTest(line=line[:30]):
                edited_chapter = "\n".join(lines[:index] + lines[index + 1:])
                edited = self.text.replace(self.chapter_text, edited_chapter, 1)
                self.assertNotEqual(edited, self.text)
                self.assertNotEqual(chapter_problems(edited), [])

    def test_adding_or_changing_a_chapter_sentence_fails(self):
        cases = {
            "목록 밖 문장 추가": self.chapter_text.replace("### 범위 밖\n", "### 범위 밖\n\n- 채팅 말풍선도 이번에 맞췄다.\n", 1),
            "라이트 면 색 바꿈": self.chapter_text.replace("라이트 면은 `#EDF1F6`", "라이트 면은 `#FFFFFF`", 1),
            "다크 볼록 그림자 바꿈": self.chapter_text.replace(SHADOW_ROWS["다크"][0], SHADOW_ROWS["다크"][0].replace(".45", ".30"), 1),
            "본문 대비를 3:1로 낮춤": self.chapter_text.replace("면 위에서 4.5:1", "면 위에서 3:1", 1),
            "기능 패널도 누르면 오목하다고 바꿈": self.chapter_text.replace("누르는 동안에도 볼록 면 그대로다", "누르는 동안 오목 면이 된다", 1),
            "입력창 테두리를 1px로 바꿈": self.chapter_text.replace("오목 그림자에 1.5px 테두리", "오목 그림자에 1px 테두리", 1),
        }
        for name, edited_chapter in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(edited_chapter, self.chapter_text)
                self.assertNotEqual(chapter_problems(self.text.replace(self.chapter_text, edited_chapter, 1)), [])

    def test_removing_any_sentence_elsewhere_fails(self):
        for _, sentence in ELSEWHERE:
            with self.subTest(sentence=sentence[:30]):
                edited = sentence_pattern(sentence).sub("", self.text, count=1)
                self.assertNotEqual(edited, self.text)
                self.assertNotEqual(misplaced_elsewhere(edited), [])

    def test_removing_a_section_heading_fails(self):
        # 교차 검토 재현: `### 브라우저 확인` 제목 한 줄만 지우면 항목이 앞 절로 넘어간다. 다른 제목도 같다.
        # 같은 이름의 제목이 문서에 여럿일 수 있어, 필수 문장 위의 그 제목 줄을 지운다.
        # 교차 검토 재현: 상위 `##` 장 제목만 지워도 절이 앞 장으로 넘어간다. 상위 장 제목도 하나씩 지운다.
        headings = [h for h, _ in ELSEWHERE] + [expected_chapter(h) for h, _ in ELSEWHERE]
        for heading in dict.fromkeys(headings):
            with self.subTest(heading=heading):
                sentence = next(s for h, s in ELSEWHERE if heading in (h, expected_chapter(h)))
                position = sentence_pattern(sentence).search(self.text).start()
                line = [m for m in HEADING_LINE.finditer(self.text, 0, position) if m.group(1) == heading][-1]
                edited = self.text[:line.start()] + self.text[line.end() + 1:]
                self.assertNotEqual(misplaced_elsewhere(edited), [])

    def test_old_sentence_put_back_fails(self):
        # 줄이 나뉘어 들어와도 잡는다.
        edited = self.text + "\n- **음각·양각** — 불투명 입력 줄\n  안에서만 쓴다.\n- 학교 사진은 저장소에 넣지 않으며 받는다.\n"
        found = leftover_old_sentences(edited)
        self.assertIn("입력 줄 안에서만", found)
        self.assertIn("저장소에 넣지 않으며", found)


if __name__ == "__main__":
    unittest.main()

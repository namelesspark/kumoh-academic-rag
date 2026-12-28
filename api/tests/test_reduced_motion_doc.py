"""`## 접근성` 안 「동작 줄이기 설정 변경」 절(#221)이 합의한 규칙 줄을 지키는지 본다.

지키는 글: 기존 규칙 세 줄(#221), 시연 로그인 전환(#245)을 넣은 적용 대상 문장(빠른 실행 링은 2026-12-21에 움직임 없는 + 메뉴가 되어 뺐다),
첫 화면↔채팅 전환 규칙 다섯 줄(#239), 시연 로그인 뒤 메인 화면 전환 규칙 일곱 줄과 그 앞 설명 문단 두 줄(#245),
기능 패널 열기·닫기 규칙 여덟 줄과 그 앞 설명 문단 두 줄(#248),
교내 주요 사이트 캐러셀 넘김 규칙 일곱 줄과 그 앞 설명 문단 두 줄(#251).
「퀵링크 캐러셀 동작」 절의 넘김 규칙 여섯 줄(#251)도 같은 도구로 따로 본다.
교체 전 적용 대상 문장(#227, #245)과 옛 넘김 줄(#122)은 문서 어디에도 남지 않아야 한다(#245 교차 검토). 이 판정은 마크다운을 해석하지 않고
원문 전체의 한글 음절에서 찾는다.
#88 절에서 이 절로 가는 안내 줄(#239)도 따로 본다. 표준 라이브러리만 쓰고 `web/docs/UI_NOTES.md` 하나만 읽는다.

접근(#239 교차 검토): 이 검사기는 한동안 마크다운의 코드 블록·주석·링크·제목 규칙을 손으로 흉내 냈고,
흉내가 명세와 어긋나는 곳마다 같은 종류의 빈틈이 되풀이됐다. 프로젝트와 표준 라이브러리에는 마크다운 해석기가 없지만,
저장소에는 CommonMark 줄 규칙을 명세대로 구현해 다른 문서 검사도 함께 쓰는 공용 도우미 `test_chat_history_limit_doc.py`가
있다(`test_regenerate_focus_doc.py`·`test_choice_menu_tab_doc.py`도 가져다 쓴다). 숨은 줄 판정은 그 도우미에 맡긴다.
비유하면 자를 직접 깎지 않고, 다른 팀이 검정을 마친 자를 빌려 쓰는 것이다.

1. 숨은 줄: 공용 도우미의 `block_lines`로 최상위 코드 블록과 HTML 블록(주석 포함)을 찾는다. 줄은 `split_lines`로
   CommonMark 줄 끝(LF·CRLF·CR)에서만 나눈다. HTML 주석으로 시작하는 블록은 5번의 해석기로 읽어 태그 사이 글이 하나도
   남지 않을 때만 「주석」으로 친다. `-->` 뒤나 주석 두 개 사이에 글이 남으면 그 글이 화면에 보이므로 일반 HTML 블록이다.
   문단 중간에서 연 주석(`글 <!--`)이 `-->`까지 덮는 같은 문단의 뒤 줄도 숨은 줄로 친다. 코드 조각 안의 표식은 글자다.
   문단 첫머리의 링크 참조 정의(`[이름]: 주소 "제목"`)도 명세 순서(주소 → 선택 제목, 제목은 여러 줄 가능)로 읽어
   모양이 맞으면 숨은 줄로 친다(#239). 제목이 틀리면 정의가 아니거나 주소 줄까지만 정의라 뒤 줄은 보인다.
2. 제목: 절 경계와 「같은 제목이 또 있는가」는 숨지 않은 줄에서 들여쓰기·인용 `>`·글머리를 뗀 넉넉한 기준으로 센다.
   목록·인용 안 제목까지 세면 절이 짧아지거나 제목이 겹치는 쪽(실패 쪽)으로만 틀린다. 반면 찾는 제목 자체는
   공백 세 칸 이하 들여쓰기에서만 인정한다. 공백 네 칸·탭 들여쓰기는 코드 블록이나 문단 이어 쓰기라 제목이 아니다.
   밑줄 제목(문단 바로 아래 `=`·`-`만 있는 줄)은 그 위 문단 첫 줄을 1·2단계 경계로 센다.
3. `## 접근성` 구역(다음 1·2단계 경계 앞까지): 빈 줄, 코드 블록·주석(예문), `###`~`######` 소제목, `- ` 목록 줄,
   기호로 시작하지 않는 문단 줄만 둔다. 주석이 아닌 HTML 블록, 들여쓴 줄, 인용, `*`·번호 목록, 표, 밑줄 제목, 구분선은 막는다.
   글 줄은 공용 도우미의 `inline_problem`으로 코드 조각 밖 `[`·`]`·`<`·`\\`를 막아 링크·HTML·이스케이프가 끼지 않게 한다.
   목록 줄 바로 아래 문단 줄도 막는다(앞 항목에 이어 붙어 규칙 뜻이 바뀐다). 하위 절은 다음 경계에서 끝나며,
   규칙 줄은 그 안에 보이는 줄로 글자 그대로 한 번씩 있어야 한다.
문장 속 문법(링크 제목, 속성값, CSS로 숨긴 요소, 문장 속 주석 …)은 글을 가리는 방법이 끝없이 나와, 「보이는가」를
검사기가 직접 판단하지 않는다(#239 교차 검토). 대신 판정 방향마다 틀려도 안전한 쪽을 고른다.

4. 존재(모르면 숨은 것): 규칙 줄과 안내 줄은 숨지 않은 줄로 한 번 있어야 하고, 그 줄이 든 문단 전체가
   공용 도우미의 `inline_problem` 기준(코드 조각 밖 `[`·`]`·`<`·`\\` 금지, 백틱 짝 맞춤)을 지켜야 한다.
   링크·HTML·주석·이스케이프가 문단에 끼지 못하므로, 그런 문법으로 줄을 가리는 경우는 해석하지 않아도 실패한다.
5. 중복(모르면 보이는 것): 명세상 글로 그려지지 않는 것만 빼고 센다. 주석 블록·참조 정의 줄, 짝이 되는 `[`가 있는
   링크의 주소·제목(명세 순서로 읽음)과 참조 이름, 태그·속성값·문장 속 주석(표준 라이브러리 `HTMLParser`)이 여기에 든다.
   CSS나 `hidden` 속성으로 숨긴 요소, script·style 내용은 판단하지 않고 복사본으로 센다. 코드 블록은 원문 그대로 센다.
   남은 글은 NFKC로 정규화해 조합형 자모를 합친 뒤 한글 음절만 남겨 비교하고, 문단 사이에는 구분자를 둔다.
"""

import html
import re
import unicodedata
import unittest
from html.parser import HTMLParser
from pathlib import Path

from test_chat_history_limit_doc import block_lines, indent_columns, inline_problem, is_blank, split_lines

UI_NOTES = Path(__file__).resolve().parents[2] / "web" / "docs" / "UI_NOTES.md"

PARENT_HEADING = "## 접근성"
SECTION_HEADING = "### 동작 줄이기 설정 변경"

# 줄 종류. 코드 블록과 주석은 예문으로 건너뛰고, 주석이 아닌 HTML 블록은 구역 안에서 막는다.
# INLINE은 문단 중간에서 연 주석(`글 <!--`)이 덮은 줄이다. 보이는 줄로 치지 않지만 중복은 센다.
TEXT, FENCE, COMMENT, HTML, INLINE = "text", "fence", "comment", "html", "inline"
# DEFINITION은 링크 참조 정의(`[이름]: 주소 "제목"`) 줄이다. 제목이 여러 줄이어도 화면에 그려지지 않는다.
DEFINITION = "definition"
DEFINITION_START = re.compile(r" {0,3}\[(?:\\.|[^\[\]\\])+\]:[ \t]*(.*)$")

HEADING = re.compile(r"(#{1,6})(?:[ \t]|$)")
# 제목을 찾을 때 떼어 낼 앞부분(들여쓰기·인용 `>`·글머리).
HEADING_PREFIX = re.compile(r"(?:[ \t]*(?:>|[-*+](?=[ \t])|\d{1,9}[.)](?=[ \t])))*[ \t]*")
SETEXT_UNDERLINE = re.compile(r"(=+|-+)[ \t]*")
SUBHEADING = re.compile(r"#{3,6} \S.*")
# 구역 안에서 허용하는 목록 줄과 문단 줄.
LIST_ITEM = re.compile(r"- (?![ \t>#<|]|[-*+](?:[ \t]|$)|\d{1,9}[.)](?:[ \t]|$)|`{3}|~{3})\S")
PARAGRAPH = re.compile(r"(?![ \t>#<|=~*_+-]|\d{1,9}[.)](?:[ \t]|$)|`{3})\S")
# 정규화에 쓰는 표현. 참조 이름 `][이름]`과 태그는 화면에 보이지 않는다.
REFERENCE_LABEL = re.compile(r"\]\[(?:\\.|[^\]\\\n])*\]")
# 코드 조각(`…`) 안의 글자는 HTML이 아니라 그대로 보이는 글이다.
CODE_SPAN = re.compile(r"(`+)(.*?[^`])\1(?!`)")
# 한글 음절(가~힣)과 보이지 않는 문자는 소스에 직접 넣지 않도록 코드값으로 만든다.
HANGUL_FIRST, HANGUL_LAST = chr(0xAC00), chr(0xD7A3)
NOT_HANGUL = re.compile(f"[^{HANGUL_FIRST}-{HANGUL_LAST}]+")
ZERO_WIDTH_SPACE = chr(0x200B)
SEPARATORS = tuple(map(chr, (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029)))

# 낱말만 보면 「한 번만」을 「여러 번」으로 바꿔도 통과하므로 줄 전체를 비교한다.
BASE_RULE_LINES = (
    "- 첫 표시에는 미디어 쿼리(화면 조건 객체)의 현재 `matches` 값을 그대로 적용한다.",
    "- 화면을 연 뒤 설정을 켜면 진행 중인 전환과 걸어 둔 예약을 즉시 정리하고 최종 모양을 보여 준다.",
    "- 바뀜 처리기는 `addEventListener`가 함수면 그것으로, 아니면 옛 방식 `addListener`로 한 번만 등록하고, 둘 다 없으면 등록을 건너뛴다.",
)
# 첫 화면↔채팅 전환 규칙(#239): 양방향 즉시 완료, 마무리 함수 먼저, 초점, 늦은 콜백, 다시 꺼도 재생 안 함.
CHAT_VIEW_RULE_LINES = (
    "- 첫 화면↔채팅 전환(`setChatView`) 도중 설정을 켜면 들어가기와 돌아오기 모두 전환 Promise를 기다리지 않고 "
    "목적지 화면을 그리며 `data-chat-direction`을 지운다.",
    "- 처리기는 최신 요청의 마무리 함수(`apply` 실행과 방향 속성 제거)를 먼저 동기로 실행한 뒤 `skipTransition()`을 부르고, "
    "보관한 전환 객체와 마무리 함수 쌍을 비운다.",
    "- 입력창의 초점은 그대로 두고, 숨겨지는 대화 목록에 초점이 있었으면 서랍의 `inert`를 푼 뒤 입력창으로 한 번만 옮긴다.",
    "- 늦게 온 DOM 콜백과 `ready`·`updateCallbackDone`·`finished`의 완료나 거부는 화면 순번(`screenSequence`)과 "
    "적용 여부로 걸러 화면·초점·다음 전환의 방향 속성을 바꾸지 않는다.",
    "- 설정을 다시 꺼도 중단한 전환은 재생하지 않는다.",
)
# 시연 로그인 뒤 메인 화면 전환 규칙(#245): 두 대기 단계의 동기 표시, 화면 먼저·건너뛰기 한 번·초점 한 번,
# 로그인 예약만 지우기, 세대와 적용 여부로 늦은 콜백 거르기, 다시 꺼도 재시작 안 함, 세션 복원은 기존대로.
# `chat.js`에 새로 생길 이름은 쓰지 않고 기존 이름(`studentGeneration`, `skipTransition()`)만 쓴다.
LOGIN_RULE_LINES = (
    "- 시연 로그인 성공 뒤 축하 대기(650ms)나 전환 DOM 콜백 대기 중 설정을 켜면 메인 화면을 동기로 표시하고 "
    "로그인 화면을 숨기며 `data-screen`을 `main`으로 둔다.",
    "- 전환 DOM 콜백 대기 중이었으면 화면을 먼저 적용한 뒤 `skipTransition()`을 한 번 부르고, "
    "로그아웃 버튼 초점은 두 경우 모두 한 번만 옮긴다.",
    "- 축하 타이머는 로그인이 건 예약일 때만 지우고 테크모를 쉬는 상태로 돌리며, 다른 기능이 건 말풍선 예약은 그대로 둔다.",
    "- 늦은 축하 타이머와 DOM 콜백, 로그인 전환의 `ready`·`updateCallbackDone`·`finished` 완료나 거부는 "
    "로그인 세대(`studentGeneration`)와 적용 여부로 걸러 화면·초점을 바꾸지 않는다.",
    "- 설정을 다시 꺼도 로그인 전환을 다시 시작하지 않고, 로그아웃 등으로 로그인 세대가 바뀐 뒤 설정을 켜면 아무것도 바꾸지 않는다.",
    "- 저장된 세션 복원은 기존대로 메인 화면을 바로 표시하고, 전환 기능이 없거나 처음부터 설정이 켜진 환경도 기존 경로를 따른다.",
    # 교차 검토(#245): 처음부터 켜진 채 로그인한 뒤 축하 대기 중 껐다 다시 켜는 경우도 첫 규칙을 따른다.
    "- 처음부터 설정이 켜진 채 로그인해도 축하 대기 중 설정을 껐다가 다시 켜면 첫 규칙대로 메인 화면을 바로 표시한다.",
)
# 기능 패널 열기·닫기 규칙(#248): 양방향 최종 화면, 초점 한 번, 화면 먼저·건너뛰기 다음, 늦은 콜백 거르기,
# 다시 꺼도 재생 안 함, 새 전환 보존. `chat.js`에 새로 생길 이름은 쓰지 않고 기존 이름(`panelChange`)만 쓴다.
PANEL_RULE_LINES = (
    "- 기능 패널을 여는 도중 설정을 켜면 전환 Promise를 기다리지 않고 카드 목록을 숨기며 대상 패널을 보이고 "
    "그 카드의 `aria-expanded`를 `true`로 둔다.",
    "- 기능 패널을 닫는 도중 설정을 켜면 전환 Promise를 기다리지 않고 카드 목록을 다시 보이며 패널을 숨기고 "
    "그 카드의 `aria-expanded`를 `false`로 둔다.",
    "- 초점은 열기면 패널 제목으로, 닫기면 눌렀던 카드로 한 번만 옮기고, 초점 없이 연 패널에서는 옮기지 않는다.",
    # 교차 검토(#248): 조회 여부는 공유 요청 잠금(`busy`, `setBusy`·`whileBusy`)으로만 갈린다. 대화별 대기
    # (`record.pending`)인 채팅 답변 중에는 조회가 나간다. 조건을 말로 풀지 않고 코드 이름으로 적는다.
    "- 학사 일정 패널을 여는 도중 설정을 켜도 일정 조회는 겹쳐 나가지 않는다. "
    "조회 여부는 패널 화면을 처음 적용하는 순간에 한 번만 정한다. "
    "그때 여러 기능이 함께 쓰는 요청 잠금(`setBusy`·`whileBusy`)이 풀려 있으면 조회를 시작하고, "
    "걸려 있으면 조회하지 않고 `다시 시도` 안내를 보인다. "
    "화면을 이미 적용한 뒤 설정을 켜면 잠금을 다시 보지 않아 진행 중인 조회 안내가 그대로 남는다. "
    "대화별로 기다리는 채팅 답변은 이 잠금에 들지 않는다.",
    "- 두 경우 모두 화면을 먼저 적용하고 `data-feature-direction`과 `data-morph`를 지운 뒤 `skipTransition()`을 부르고, "
    "보관한 전환 객체를 비운다.",
    "- 늦게 온 패널 DOM 콜백과 `ready`·`updateCallbackDone`·`finished`의 완료나 거부는 패널 순번(`panelChange`)과 "
    "적용 여부로 걸러 화면·초점을 바꾸지 않는다.",
    "- 설정을 다시 꺼도 중단한 패널 전환은 재생하지 않는다.",
    "- 새 패널 전환을 시작한 뒤 이전 전환의 콜백이 와도 새 전환의 `data-feature-direction`과 보관한 전환 객체는 "
    "그대로 두고, 이때 설정을 켜면 새 전환만 끝낸다.",
)
# 교내 주요 사이트 캐러셀 넘김 규칙(#251): 목적 위치 즉시 한 번, 목적 위치 계산, 실제 `scrollLeft`로 버튼 상태 갱신,
# 로그인·메인 각자 정리, 처음부터 켜진 경우, 다시 끄거나 반복해 켜도 재생 안 함, 자연 종료·손 스크롤 뒤 추가 이동 없음.
# `chat.js`에 새로 생길 이름은 쓰지 않고 DOM 속성과 기존 data 속성 이름만 쓴다.
CAROUSEL_RULE_LINES = (
    "- 로그인·메인의 교내 주요 사이트 캐러셀이 ‹ ›로 넘어가는 도중 카드 줄을 누르거나 휠을 굴리기 전에 설정을 켜면 "
    "버튼을 누를 때 정한 목적 위치로 카드 줄을 즉시 한 번 옮긴다.",
    "- 목적 위치는 누른 순간의 `scrollLeft`에 넘길 폭을 더해 `0`부터 `scrollWidth - clientWidth`까지로 자른 값이고, "
    "연달아 누르면 마지막에 정한 값을 쓴다.",
    "- 옮긴 뒤 실제 `scrollLeft`로 두 버튼의 `aria-disabled`와 `data-at-start`·`data-at-end`를 바로 다시 정해 "
    "화살표와 양 끝 흐림을 고친다.",
    "- 로그인·메인 카드 줄은 각자 정리하며, 한쪽을 정리해도 다른 쪽 카드 줄은 움직이지 않는다.",
    "- 처음부터 설정이 켜져 있으면 버튼을 누를 때 카드 줄을 즉시 옮기고 목적 위치를 남기지 않는다.",
    "- 설정을 다시 끄거나 반복해 켜도 넘김을 다시 시작하지 않고, 늦게 온 스크롤 신호로는 버튼 상태만 다시 잰다.",
    # 교차 검토(#251): 실제 코드는 카드 줄을 누르기만 해도(가로 이동 없이) 목적 위치를 지운다.
    # 최신 교차 검토(#251): 누르기만 하면 목적 위치만 지우고 이미 시작한 부드러운 넘김은 그대로 이어진다.
    "- 넘김이 자연히 끝났거나, 손가락·트랙패드·휠로 스크롤했거나, 카드 줄을 누른 뒤에는(가로로 움직이지 않아도) "
    "목적 위치가 없어 설정을 켜도 카드 줄을 옮기지 않는다. "
    "카드 줄을 누르기만 했으면 이미 시작한 부드러운 넘김은 그대로 이어지고, 버튼과 흐림은 지금 위치를 따른다.",
)
RULE_LINES = BASE_RULE_LINES + CHAT_VIEW_RULE_LINES + LOGIN_RULE_LINES + PANEL_RULE_LINES + CAROUSEL_RULE_LINES

# 로그인 규칙 줄 앞의 설명 문단(#245 교차 검토). 규칙 줄만 남기고 이 문단을 지워도 통과하던 문제를 막는다.
# 실제 문서의 두 줄을 글자 그대로 두고, 같은 절에 한 번씩 있는지만 본다.
LOGIN_INTRO_LINES = (
    "시연 로그인에 성공한 뒤 메인 화면으로 넘어가는 전환(#245)도 이 처리기에서 끝낸다. "
    "로그인은 테크모 축하 대기를 먼저 돌리고 화면 전환을 따로 시작한다. "
    "전환 DOM 콜백 대기는 전환을 시작했지만 화면을 고치는 함수(문서 구조 DOM을 바꾸는 콜백)가 아직 불리지 않은 상태다. "
    "두 단계 어디서든 설정을 켜면 기다리지 않는다.",
    "개찰구가 열렸는데 안내 방송이 끝나야 문이 열리는 셈이라, 설정을 켜면 방송을 끊고 문을 연다.",
)
# 기능 패널 규칙 줄 앞의 설명 문단(#248). 로그인 문단과 같은 방식으로 같은 절에 한 번씩 있는지 본다.
PANEL_INTRO_LINES = (
    "기능 패널을 여닫는 전환(#248)도 이 처리기에서 끝낸다. "
    "패널 전환은 카드 목록과 패널 표시, `aria-expanded`, 초점을 화면 갱신 콜백 안에서 바꾸므로, "
    "건너뛰기만 하면 그 콜백이 올 때까지 옛 목록과 초점이 남는다.",
    "책장을 넘기던 손을 멈추면 넘기려던 쪽을 바로 펴 두는 셈이다.",
)
# 캐러셀 규칙 줄 앞의 설명 문단(#251). 배경 한 줄과 비유 한 줄을 같은 절에 한 번씩 둔다.
CAROUSEL_INTRO_LINES = (
    # 교차 검토(#251): 캐러셀은 화면 전환 처리기와 따로 바뀜 처리기를 등록한다.
    "교내 주요 사이트 캐러셀의 ‹ › 넘김(#251)은 앞의 화면 전환 처리기가 아니라 "
    "캐러셀이 따로 한 번 등록한 바뀜 처리기에서 끝낸다. "
    "버튼을 누르는 순간에만 설정을 읽으면, 부드러운 넘김이 이미 시작된 뒤 설정을 켜도 카드 줄이 끝까지 움직인다.",
    "미닫이문을 밀어 둔 뒤 자동 닫힘을 껐다면 문이 끝까지 굴러가길 기다리지 않고 멈출 자리에 바로 세우는 셈이다.",
)
INTRO_LINES = LOGIN_INTRO_LINES + PANEL_INTRO_LINES + CAROUSEL_INTRO_LINES

# 적용 대상 문장(#227, #245, #251). 대상 하나를 빼도 걸리도록 줄 전체를 비교한다.
TARGET_LINE = (
    "화면을 연 채로 운영체제의 동작 줄이기(`prefers-reduced-motion`)를 켜는 경우를 다룬다. "
    "기능 패널, 깊이 생각 반짝임, 전송 아이콘, 캠퍼스 배경, 답변 모드 선택 표시, "
    "시연 로그인 뒤 메인 화면 전환, 교내 주요 사이트 캐러셀이 같은 규칙을 따른다. "
    "질문 추천 목록은 스타일 파일의 동작 줄이기 규칙만으로 그 자리에서 멈추므로 여기에 들지 않는다(「질문 추천 규칙」 절)."
)
# 교체 전 적용 대상 문장(#227, #245). 교차 검토(#245): 새 문장 옆에 옛 문장을 되살려도 통과하던 문제를 막는다.
# 실제 문서 어디에든 이 글이 한글 음절 기준으로 남아 있으면 실패한다(마크다운 해석 없이 원문 전체를 본다).
OLD_TARGET_SENTENCES = (
    "기능 패널, 깊이 생각 반짝임, 전송 아이콘, 캠퍼스 배경, 답변 모드 선택 표시, 빠른 실행 링이 같은 규칙을 따른다.",
    # #251에서 캐러셀을 넣기 전 문장.
    "기능 패널, 깊이 생각 반짝임, 전송 아이콘, 캠퍼스 배경, 답변 모드 선택 표시, 빠른 실행 링, "
    "시연 로그인 뒤 메인 화면 전환이 같은 규칙을 따른다.",
    # 2026-12-21에 빠른 실행 링을 움직임 없는 + 메뉴로 바꾸기 전 문장.
    "기능 패널, 깊이 생각 반짝임, 전송 아이콘, 캠퍼스 배경, 답변 모드 선택 표시, 빠른 실행 링, "
    "시연 로그인 뒤 메인 화면 전환, 교내 주요 사이트 캐러셀이 같은 규칙을 따른다.",
    # 2026-12-28에 + 메뉴를 질문 추천 목록으로 바꾸기 전 문장.
    "+ 메뉴는 전환 없이 바로 열고 닫으므로 여기에 들지 않는다(「+ 메뉴 규칙」 절).",
)

# 「퀵링크 캐러셀 동작」 절(#122)의 넘김 규칙(#251). 사용자에게 보이는 동작으로 적고 스크롤 함수 이름은 쓰지 않는다.
# 버튼 줄 바로 아래 들여쓴 이어 쓰기 줄은 원래 있던 멈출 자리 설명이라 그대로 지킨다.
QUICKLINK_PARENT_HEADING = "## 언어별 제목 글자 그림과 교내 주요 사이트 퀵링크 캐러셀 (#122)"
QUICKLINK_HEADING = "### 퀵링크 캐러셀 동작"
QUICKLINK_BUTTON_LINE = (
    "- ‹ › 원형 버튼(`.quicklink-prev`·`.quicklink-next`)을 누르면 카드 줄이 지금 보이는 폭만큼 부드럽게 넘어간다."
)
QUICKLINK_SNAP_LINE = (
    "  멈출 자리는 `scroll-snap`이 카드 앞 끝에 맞춘다. CSS `scroll-behavior`는 쓰지 않고, 움직임 줄이기 설정이면 즉시 옮긴다."
)
QUICKLINK_RULE_LINES = (
    QUICKLINK_BUTTON_LINE,
    QUICKLINK_SNAP_LINE,
    "- 로그인·메인 두 카드 줄은 넘김 상태를 따로 가진다. 한쪽 버튼을 누르거나 한쪽 넘김을 정리해도 다른 쪽 카드 줄은 그대로다.",
    "- 넘김은 `scrollend` 신호가 오거나, 그 신호가 없는 브라우저에서 스크롤 신호가 잠시 끊기면 끝난 것으로 본다. "
    "`scroll-snap`이 멈출 자리를 고칠 수 있어 좌표가 목적 위치와 같은지로 판단하지 않는다.",
    "- 넘기는 도중 손가락·트랙패드·휠로 스크롤하거나 카드 줄을 누르면(가로로 움직이지 않아도) 넘김의 목적 위치를 지운다. "
    "누르기만 했으면 이미 시작한 부드러운 넘김은 그대로 이어진다. 그 뒤 버튼과 양 끝 흐림은 지금 위치를 따른다.",
    "- 넘기는 도중 동작 줄이기를 켰을 때의 정리 순서는 「접근성」의 `### 동작 줄이기 설정 변경`에 적는다.",
)
# 교체 전 넘김 줄(#122). 함수 이름 대신 사용자 동작으로 바꿨으므로 옛 줄이 한글 음절 기준으로 남으면 실패한다.
# 교차 검토(#251)로 바꾼 손 스크롤 줄의 옛 글도 넣는다. 누르기만 해도 넘김을 넘겨받는 실제 동작과 어긋난다.
OLD_QUICKLINK_SENTENCES = (
    "‹ › 원형 버튼(`.quicklink-prev`·`.quicklink-next`)은 보이는 폭(`clientWidth`)만큼 `scrollBy`로 부드럽게 넘긴다.",
    "넘기는 도중 손가락·트랙패드·휠로 스크롤하면 손이 넘김을 이어받는다.",
    # 최신 교차 검토(#251): 누르기만 해도 손이 넘김을 이어받는다는 앞 판의 글. 실제로는 넘김이 계속된다.
    "넘기는 도중 카드 줄을 누르면 가로로 움직이지 않아도, 또 손가락·트랙패드·휠로 스크롤하면 손이 넘김을 이어받는다.",
)
# 교차 검토(#251)로 바꾼 「동작 줄이기 설정 변경」 절 캐러셀 문장의 옛 글. 남아 있으면 실패한다.
OLD_CAROUSEL_SENTENCES = (
    "교내 주요 사이트 캐러셀의 ‹ › 넘김(#251)도 이 처리기에서 끝낸다.",
    "넘김이 자연히 끝났거나 손가락·트랙패드·휠로 스크롤을 이어받은 뒤에는",
    "손이 넘김을 이어받은 뒤에는 설정을 켜도 카드 줄을 더 옮기지 않고",
)
# 교차 검토로 바꾼 학사 일정 조회 조건의 옛 글(#248). 실제 코드보다 넓거나 좁아 남아 있으면 실패한다.
OLD_PANEL_SENTENCES = (
    "학사 일정 패널은 조회를 한 번만 한다.",
    "다른 요청이 없으면 한 번 조회하고, 다른 요청이 진행 중이면 조회하지 않고",
    # 「기능 카드와 패널」 절의 옛 설명(#248 교차 검토). 채팅 답변 대기 중에도 조회가 나가는 실제 동작과 어긋난다.
    "다른 요청 중에 열면 안내와 `다시 시도`만 보여 주고",
)

# 학사 일정 조회 조건이 실제 코드 동작과 맞는지는 이 문서 검사가 아니라 실행형 웹 검사(`feature_panels.test.mjs`)가 본다
# (#248 교차 검토). 한동안 `chat.js` 줄을 글자로 대조했지만, 대조를 피해 가는 코드 변형이 리뷰마다 새로 나왔고
# 그 변형은 모두 웹 검사가 실행으로 잡았다. 그래서 이 파일은 문서 문장만 본다.

# 「기능 카드와 패널」 절의 조회 조건 문장(#248 교차 검토). 「동작 줄이기 설정 변경」 절의 규칙과 같은 조건을 말해야 한다.
# 교차 검토 재현(#248): 한글 음절만 남겨 비교하자 잠금 이름(`setBusy`, `whileBusy`)을 `record.pending`으로 바꿔도
# 통과했다. 이 절은 줄을 접어 쓰므로 공백(줄 바꿈·들여쓰기 포함)만 한 칸으로 접고 나머지 글자는 그대로 비교한다.
# 최신 재현: 문장을 HTML 주석으로 감싸거나 새 `### 일정 조회` 절로 옮겨도 통과했다. 그래서 절 머리(제목부터 다음
# 제목 앞까지, 단계와 상관없이)의 숨지 않은 줄만 모으고, 문장 속 주석·태그는 빼고 비교한다(이 파일의 `classify`·`visible`).
FEATURE_SECTION_HEADING = "## 기능 카드와 패널"
FEATURE_SECTION_SENTENCES = (
    "패널을 열 때 기존 요청 잠금 (`setBusy`, `whileBusy`)으로 한 번 조회한다.",
    "패널 화면을 처음 그릴 때 이 잠금이 걸려 있으면 안내와 `다시 시도`만 보여 주고 펫 상태는 바꾸지 않는다.",
    "대화별로 기다리는 채팅 답변은 이 잠금에 들지 않으므로, 답을 기다리는 중에 열어도 조회한다.",
)


def feature_section_problems(notes):
    """「기능 카드와 패널」 절 머리의 숨지 않은 글에 조회 조건 문장이 한 번씩 있는지 본다."""
    items = classify(notes)
    start = heading_index(items, FEATURE_SECTION_HEADING)
    if start is None:
        return [f"{FEATURE_SECTION_HEADING!r} 제목이 숨지 않은 줄로 한 번 있어야 한다."]
    end = min((index for index in boundaries(items) if index > start), default=len(items))
    shown = squeeze(visible("\n".join(line for kind, line in items[start + 1 : end] if kind == TEXT)))
    return [
        f"{FEATURE_SECTION_HEADING!r} 절 머리에 조회 조건 문장 {sentence[:20]!r}…이 보이는 글로 한 번 있어야 한다."
        for sentence in FEATURE_SECTION_SENTENCES
        if shown.count(squeeze(visible(sentence))) != 1
    ]

# 채팅 화면 전환을 설명하는 #88 절의 안내 줄. 위 규칙 절과 이어 준다.
CHAT_VIEW_HEADING = "## 채팅 화면과 가운데 축 (#88)"
CHAT_VIEW_LINK_LINE = "전환 도중 설정을 켤 때 첫 화면↔채팅 전환을 끝내는 순서는 「접근성」의 `### 동작 줄이기 설정 변경`에 적는다."


# --- 1. 숨은 줄 --------------------------------------------------------------------------------


def classify(notes):
    """`(줄 종류, 줄 끝 공백을 뗀 줄)` 목록. 숨은 줄 판정은 공용 도우미 `block_lines`를 그대로 쓴다."""
    lines = split_lines(notes)
    fenced, html_lines = block_lines(lines)
    kinds = [FENCE if index in fenced else HTML if index in html_lines else TEXT for index in range(len(lines))]
    # HTML 블록 가운데 주석 블록을 골라낸다. 마지막 줄이 `-->`로 끝나야 숨은 줄만 남으므로 「주석」으로 친다.
    index = 0
    while index < len(lines):
        body = lines[index].lstrip(" ")
        if kinds[index] == HTML and indent_columns(lines[index]) <= 3 and body.startswith("<!--"):
            end = index if "-->" in body[2:] else next((j for j in range(index + 1, len(lines)) if "-->" in lines[j]), None)
            last = len(lines) - 1 if end is None else end
            # 교차 검토 재현(#239): `<!-- A --> 글 <!-- B -->`처럼 주석 사이에 글이 있으면 그 글은 화면에 보인다.
            # 줄 모양 대신 해석기로 블록에 보이는 글이 남는지 보고, 남지 않을 때만 「주석」으로 친다.
            if end is None or not visible("\n".join(lines[index : last + 1])).strip():
                for j in range(index, last + 1):
                    kinds[j] = COMMENT
            index = last + 1
            continue
        index += 1
    # 교차 검토 재현(#239): 문단 첫머리의 링크 참조 정의는 여러 줄 제목까지 화면에 그려지지 않는다.
    # 정의는 문단을 끊지 못하므로 빈 줄·블록·앞 정의 바로 뒤에서만 찾는다.
    index = 0
    while index < len(lines):
        starts_paragraph = index == 0 or kinds[index - 1] in (FENCE, COMMENT, HTML, DEFINITION) or is_blank(lines[index - 1])
        if kinds[index] == TEXT and starts_paragraph:
            end = definition_end(lines, kinds, index)
            if end is not None:
                for j in range(index, end + 1):
                    kinds[j] = DEFINITION
                index = end + 1
                continue
        index += 1
    # 교차 검토 재현(#239): `Example <!--`처럼 문단 중간에서 연 주석은 `-->`까지 같은 문단의 뒤 줄을 숨긴다.
    # 주석 안에서 시작한 줄은 통째로 숨은 줄로 친다(보이는 줄로 세지 않는 쪽, 곧 실패 쪽으로 틀린다).
    # 문단은 빈 줄과 블록에서 끝나며, 닫히지 않은 표식은 거기서 접는다.
    inside = False
    for index, line in enumerate(lines):
        if kinds[index] != TEXT or is_blank(line):
            inside = False
            continue
        if inside:
            kinds[index] = INLINE
        inside = inline_comment_open(line, inside)
    return [(kind, line.rstrip(" \t")) for kind, line in zip(kinds, lines)]


def definition_end(lines, kinds, index):
    """`index` 줄이 링크 참조 정의를 시작하면 정의의 마지막 줄 번호를, 아니면 None을 돌려준다.

    CommonMark 순서: `[이름]:` 뒤 주소(같은 줄이나 다음 줄), 그 뒤 공백을 두고 선택 제목(따옴표나 괄호, 여러 줄 가능).
    제목을 닫은 뒤에는 공백만 와야 한다. 주소와 같은 줄에서 시작한 제목이 틀리면 정의 자체가 아니고,
    다음 줄에서 시작한 제목이 틀리면 주소 줄까지만 정의다.
    """
    found = DEFINITION_START.match(lines[index])
    if not found:
        return None
    rest, cursor = found.group(1), index
    if not rest.strip():
        cursor += 1
        if cursor >= len(lines) or kinds[cursor] != TEXT or is_blank(lines[cursor]):
            return None
        rest = lines[cursor].lstrip(" \t")
    if rest.startswith("<"):
        close = rest.find(">")
        if close < 0:
            return None
        after = rest[close + 1 :]
    else:
        after = rest[len(rest.split()[0]) :]
    if after and after[0] not in " \t":
        return None
    after = after.lstrip(" \t")
    if after:
        return title_end(lines, kinds, cursor, after) if after[0] in "\"'(" else None
    following = cursor + 1
    if following < len(lines) and kinds[following] == TEXT and lines[following].lstrip(" \t")[:1] in ("\"", "'", "("):
        end = title_end(lines, kinds, following, lines[following].lstrip(" \t"))
        return cursor if end is None else end
    return cursor


def title_end(lines, kinds, index, text):
    """`text`(제목 여는 문자부터)로 시작하는 제목을 닫는 줄 번호. 닫은 뒤 글이 있거나 문단 안에서 닫히지 않으면 None."""
    close = ")" if text[0] == "(" else text[0]
    rest = text[1:]
    while True:
        cursor = 0
        while cursor < len(rest):
            char = rest[cursor]
            if char == "\\":
                cursor += 2
                continue
            if close == ")" and char == "(":
                return None
            if char == close:
                return index if not rest[cursor + 1 :].strip(" \t") else None
            cursor += 1
        index += 1
        if index >= len(lines) or kinds[index] != TEXT or is_blank(lines[index]):
            return None
        rest = lines[index]


def inline_comment_open(line, inside):
    """줄 끝에서 문단 안 주석이 열려 있는지. 코드 조각 안의 표식은 무시한다."""
    rest = CODE_SPAN.sub("", line)
    while True:
        if inside:
            close = rest.find("-->")
            if close < 0:
                return True
            rest, inside = rest[close + 3 :], False
        else:
            opening = rest.find("<!--")
            if opening < 0:
                return False
            rest, inside = rest[opening + 4 :], True


# --- 2. 제목 -----------------------------------------------------------------------------------


def heading_part(line):
    return line[HEADING_PREFIX.match(line).end() :]


def boundaries(items):
    """보이는 제목의 {줄 번호: 단계}. 밑줄 제목은 그 위 문단 첫 줄에 1·2단계로 단다."""
    found = {}
    for index, (kind, line) in enumerate(items):
        if kind != TEXT:
            continue
        heading = HEADING.match(heading_part(line))
        if heading:
            found[index] = len(heading.group(1))
            continue
        underline = indent_columns(line) <= 3 and SETEXT_UNDERLINE.fullmatch(line.lstrip(" "))
        if underline:
            first = index
            while first > 0 and items[first - 1][0] == TEXT and not is_blank(items[first - 1][1]) and first - 1 not in found:
                first -= 1
            if first < index:
                found[first] = 1 if underline.group(1)[0] == "=" else 2
    return found


def heading_index(items, heading):
    """`heading` 제목의 줄 번호. 없거나 두 번 이상이거나 진짜 제목이 아니면 None.

    같은 제목이 또 있는지는 들여쓰기·인용·글머리를 뗀 넉넉한 기준으로 센다(많이 세면 실패 쪽).
    그 하나가 진짜 제목인지는 공백 세 칸 이하 들여쓰기에서만 인정한다. 교차 검토 재현(#239):
    공백 네 칸 들여쓴 줄은 코드 블록이나 문단 이어 쓰기라 제목이 아니다.
    """
    found = [index for index, (kind, line) in enumerate(items) if kind == TEXT and heading_part(line) == heading]
    if len(found) != 1:
        return None
    line = items[found[0]][1]
    return found[0] if indent_columns(line) <= 3 and line.lstrip(" ") == heading else None


def block_from(items, marks, heading):
    """(제목 줄 번호, 끝 줄 번호). `heading` 제목이 없으면 None. 끝은 다음 1·2단계 경계다."""
    start = heading_index(items, heading)
    if start is None:
        return None
    end = min((index for index, level in marks.items() if index > start and level <= 2), default=len(items))
    return start, end


# --- 3. 구역 줄 모양 ---------------------------------------------------------------------------


def shape_problems(region):
    """`## 접근성` 구역의 줄 모양을 본다."""
    problems = []
    previous = ""
    for kind, line in region:
        if kind == HTML:
            problems.append(f"{PARENT_HEADING!r} 구역에는 주석이 아닌 HTML 블록을 두지 않는다: {line[:20]!r}")
        elif kind != TEXT or not line or LIST_ITEM.match(line):
            pass
        elif HEADING.match(line):
            if not SUBHEADING.fullmatch(line):
                problems.append(f"{PARENT_HEADING!r} 구역의 소제목 모양이 아니다: {line[:20]!r}")
        elif PARAGRAPH.match(line):
            if LIST_ITEM.match(previous):
                problems.append(f"목록 줄 바로 아래 문단 줄은 앞 항목에 붙는다: {line[:20]!r}")
        else:
            problems.append(f"{PARENT_HEADING!r} 구역에 허용하지 않는 줄 모양: {line[:20]!r}")
        if kind == TEXT:
            reason = inline_problem(line)
            if reason:
                problems.append(f"{PARENT_HEADING!r} 구역 {line[:20]!r}: {reason}")
            if "|" in line:
                problems.append(f"{PARENT_HEADING!r} 구역에는 표 기호를 쓰지 않는다: {line[:20]!r}")
        # 주석·코드 블록은 앞 목록을 닫는다. 그 뒤 문단 줄은 앞 항목에 붙지 않는다.
        previous = line if kind == TEXT else ""
    return problems


# --- 4. 중복 -----------------------------------------------------------------------------------


def skip_space(text, index):
    """공백·탭과 줄 끝 하나까지 건너뛴다(CommonMark 링크 꼬리의 공백)."""
    while index < len(text) and text[index] in " \t":
        index += 1
    if text.startswith("\n", index):
        index += 1
        while index < len(text) and text[index] in " \t":
            index += 1
    return index


def link_tail_end(text, index):
    """`](` 바로 뒤에서 링크 꼬리(주소, 공백 뒤 제목, 닫는 괄호)를 명세 순서대로 읽어 끝 위치를, 링크가 아니면 None.

    교차 검토 재현(#239): 예전 스캐너는 주소 끝의 `'`를 제목 시작으로 읽어 뒤의 보이는 글까지 지웠다.
    명세에서 제목은 주소 뒤 공백 다음에만 올 수 있다.
    """
    index = skip_space(text, index)
    if text.startswith("<", index):
        cursor = index + 1
        while cursor < len(text) and text[cursor] not in "<>\n":
            cursor += 2 if text[cursor] == "\\" else 1
        if not text.startswith(">", cursor):
            return None
        index = cursor + 1
    else:
        depth, cursor = 0, index
        while cursor < len(text):
            char = text[cursor]
            if char == "\\" and cursor + 1 < len(text):
                cursor += 2
                continue
            if char in " \t\n" or ord(char) < 0x20:
                break
            if char == "(":
                depth += 1
            elif char == ")":
                if not depth:
                    break
                depth -= 1
            cursor += 1
        if depth:
            return None
        index = cursor
    after = skip_space(text, index)
    if after > index and after < len(text) and text[after] in "\"'(":
        close = ")" if text[after] == "(" else text[after]
        cursor = after + 1
        while cursor < len(text) and text[cursor] != close:
            if text[cursor] == "\\":
                cursor += 1
            elif close == ")" and text[cursor] == "(":
                return None
            elif text[cursor] == "\n" and is_blank(text[cursor + 1 :].split("\n", 1)[0]):
                return None
            cursor += 1
        if cursor >= len(text):
            return None
        index = skip_space(text, cursor + 1)
    else:
        index = after
    return index + 1 if text.startswith(")", index) else None


def has_link_opener(text, close):
    """`close` 위치의 `]` 앞에 짝이 되는 `[`가 있는지. 없으면 `](…)`는 링크가 아니라 보이는 글이다."""
    depth = 0
    for index in range(close - 1, -1, -1):
        if index and text[index - 1] == "\\":
            continue
        if text[index] == "]":
            depth += 1
        elif text[index] == "[":
            if not depth:
                return True
            depth -= 1
    return False


def strip_link_targets(text):
    """짝이 되는 `[`가 있고 형식이 맞는 `](주소 "제목")` 꼬리만 지우고 `]`를 남긴다. 아니면 글을 그대로 둔다.

    교차 검토 재현(#239): `- ](규칙)`처럼 여는 대괄호 없는 모양은 링크가 아니므로 지우지 않는다.
    """
    out, index = [], 0
    while True:
        start = text.find("](", index)
        if start < 0:
            out.append(text[index:])
            return "".join(out)
        end = link_tail_end(text, start + 2) if has_link_opener(text, start) else None
        out.append(text[index : start + 1] if end else text[index : start + 2])
        index = end if end else start + 2


class MarkupText(HTMLParser):
    """표준 라이브러리 HTML 해석기로 태그 사이 글만 모은다. 태그·속성값·주석은 빠지고 문자 참조는 풀린다.

    중복은 「모르면 보이는 것」으로 센다(#239). 명세상 글로 그려지지 않는 태그·속성값·주석만 빼고,
    CSS나 `hidden` 속성으로 숨긴 요소, script·style 요소의 내용은 판단하지 않고 글로 센다.
    교차 검토 재현: `display:none;display:inline`처럼 뒤 선언이 숨김을 덮어쓰는 경우를 검사기가 따라가지 않아도 된다.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def visible(text):
    """원문에서 태그·속성값·주석을 뺀 글. 코드 조각 안 글은 HTML로 읽지 않도록 이스케이프해 그대로 남긴다."""
    parser = MarkupText()
    parser.feed(CODE_SPAN.sub(lambda found: html.escape(found.group(2)), text))
    parser.close()
    return "".join(parser.parts)


def hangul(text):
    """한글 음절만 남긴다. 교차 검토 재현(#239): 조합형 자모(NFD)로 쓴 글도 화면에는 같은 글자이므로 NFKC로 먼저 합친다."""
    return NOT_HANGUL.sub("", unicodedata.normalize("NFKC", text))


def squeeze(text):
    return " ".join(text.split())


def paragraph_spans(items):
    """[(묶음, 시작, 끝)]. 묶음은 코드 블록("code")과 빈 줄·블록으로 나뉜 글 문단("text")이다. 주석은 뺀다.

    해석기를 문단마다 새로 써서, 닫히지 않은 태그나 주석이 다음 문단까지 번지지 않게 한다
    (CommonMark에서도 문장 속 HTML은 문단을 넘지 못한다).
    """
    spans, group, start = [], None, 0
    for index, (kind, line) in enumerate([*items, (COMMENT, "")]):
        current = "code" if kind == FENCE else None if kind in (COMMENT, DEFINITION) or is_blank(line) else "text"
        if current != group:
            if group:
                spans.append((group, start, index))
            group, start = current, index
    return spans


def plain_paragraph(items, spans, index):
    """`index` 줄이 든 문단이 문장 속 문법 없이 글만으로 이뤄졌는지.

    존재는 「모르면 숨은 것」으로 판정한다(#239). 링크 제목, 여러 줄 속성값, 숨긴 요소, 문장 속 주석처럼 글을
    가릴 수 있는 문법이 끝없이 나와 하나씩 해석하지 않는다. 대신 공용 도우미의 `inline_problem` 기준
    (코드 조각 밖 `[`·`]`·`<`·`\\` 금지, 백틱 짝 맞춤)을 문단 전체에 적용해 그런 문법이 아예 끼지 못하게 한다.
    #170 절 검사가 같은 기준을 쓴다.
    """
    for group, start, end in spans:
        if group == "text" and start <= index < end:
            return all(kind == TEXT and not inline_problem(line) for kind, line in items[start:end])
    return False


def body_of(line):
    return line[2:] if line.startswith("- ") else line


def duplicate_problems(items, lines):
    """문단마다 글로 그려질 수 있는 부분의 한글 음절로 규칙 본문을 세어 2 이상이면 문제로 본다.

    중복은 「모르면 보이는 것」으로 센다(#239). 명세상 확실히 그려지지 않는 것만 뺀다:
    주석 블록·참조 정의 줄(`classify`), 짝이 맞는 링크의 주소·제목과 참조 이름, 태그·속성값·문장 속 주석(`visible`).
    코드 블록은 원문 그대로 센다. 영문·기호(강조 기호, 글머리, 인용 표시)는 한글만 남기며 빠진다.
    문단 사이에는 한글이 아닌 구분자를 두어 두 문단에 걸친 글을 하나로 세지 않는다.
    """
    parts = []
    for group, start, end in paragraph_spans(items):
        text = "\n".join(line for _, line in items[start:end])
        parts.append(hangul(text) if group == "code" else hangul(visible(REFERENCE_LABEL.sub("]", strip_link_targets(text)))))
    flat = "|".join(parts)
    return [f"문서 전체에 {line[:30]!r}… 글이 한 번만 있어야 한다." for line in lines if flat.count(hangul(visible(body_of(line)))) > 1]


# --- 판정 --------------------------------------------------------------------------------------


def reduced_motion_doc_problems(notes):
    """제목이 없거나 두 번이거나, 구역 모양을 어기거나, 규칙 줄이 빠지거나 겹치거나 다른 절로 가면 문제를 돌려준다."""
    items = classify(notes)
    marks = boundaries(items)
    block = block_from(items, marks, PARENT_HEADING)
    if block is None:
        return [f"{PARENT_HEADING!r} 제목이 숨지 않은 줄로 한 번 있어야 한다."]
    start = heading_index(items, SECTION_HEADING)
    if start is None:
        return [f"{SECTION_HEADING!r} 제목이 숨지 않은 줄로 한 번 있어야 한다."]
    parent, end = block
    problems = shape_problems(items[parent + 1 : end])
    if not parent < start < end:
        return problems + [f"{SECTION_HEADING!r} 절이 {PARENT_HEADING!r} 안에 있어야 한다."]
    section_end = min((index for index in marks if start < index < end), default=end)
    spans = paragraph_spans(items)
    problems += [
        f"{SECTION_HEADING!r}에 규칙 줄 {rule!r}이(가) 글만으로 된 문단에 한 번 있어야 한다."
        for rule in RULE_LINES
        if not placed_once(items, spans, start + 1, section_end, rule)
    ]
    if not placed_once(items, spans, start + 1, section_end, TARGET_LINE):
        problems.append(f"{SECTION_HEADING!r}에 적용 대상 문장이 글만으로 된 문단에 한 번 있어야 한다.")
    problems += [
        f"{SECTION_HEADING!r}에 시연 로그인 설명 문단 {line[:20]!r}…이 글만으로 된 문단에 한 번 있어야 한다."
        for line in LOGIN_INTRO_LINES
        if not placed_once(items, spans, start + 1, section_end, line)
    ]
    problems += [
        f"{SECTION_HEADING!r}에 기능 패널 설명 문단 {line[:20]!r}…이 글만으로 된 문단에 한 번 있어야 한다."
        for line in PANEL_INTRO_LINES
        if not placed_once(items, spans, start + 1, section_end, line)
    ]
    problems += [
        f"{SECTION_HEADING!r}에 캐러셀 설명 문단 {line[:20]!r}…이 글만으로 된 문단에 한 번 있어야 한다."
        for line in CAROUSEL_INTRO_LINES
        if not placed_once(items, spans, start + 1, section_end, line)
    ]
    whole = hangul(notes)
    problems += [f"교체 전 적용 대상 문장 {old[:20]!r}…이 남아 있다." for old in OLD_TARGET_SENTENCES if hangul(old) in whole]
    problems += [f"교체 전 학사 일정 조회 조건 {old[:20]!r}…이 남아 있다." for old in OLD_PANEL_SENTENCES if hangul(old) in whole]
    problems += [f"교체 전 캐러셀 문장 {old[:20]!r}…이 남아 있다." for old in OLD_CAROUSEL_SENTENCES if hangul(old) in whole]
    problems += feature_section_problems(notes)
    # 교차 검토 재현(#248): 설명 문단과 비유 줄은 줄 모양으로만 세어, 사본의 공백 하나를 줄바꿈으로 바꾸면
    # 화면에는 두 번 보이는데도 통과했다. 규칙 줄과 같은 한글 기준 중복 검사에 함께 넣는다.
    return problems + duplicate_problems(items, (*RULE_LINES, TARGET_LINE, *INTRO_LINES))


def quicklink_doc_problems(notes):
    """「퀵링크 캐러셀 동작」 절(#251)에 넘김 규칙 줄이 제자리에 한 번씩 있는지 본다.

    「동작 줄이기 설정 변경」 절과 같은 도구(`classify`·`heading_index`·`placed_once`·`duplicate_problems`)를 쓴다.
    절은 제목 다음 줄부터 단계와 상관없이 다음 제목 앞까지다. 새 `####` 절로 옮겨도 이 절의 규칙이 아니다.
    규칙 줄 바로 아래에는 빈 줄이나 다음 `- ` 항목만 둔다(버튼 줄 아래 멈출 자리 줄은 원래 이어 쓰는 줄이다).
    목록 항목 아래에 붙인 문단 줄은 화면에서 앞 항목에 이어 붙어 규칙 뜻을 바꾼다.
    """
    items = classify(notes)
    marks = boundaries(items)
    block = block_from(items, marks, QUICKLINK_PARENT_HEADING)
    if block is None:
        return [f"{QUICKLINK_PARENT_HEADING!r} 제목이 숨지 않은 줄로 한 번 있어야 한다."]
    start = heading_index(items, QUICKLINK_HEADING)
    if start is None:
        return [f"{QUICKLINK_HEADING!r} 제목이 숨지 않은 줄로 한 번 있어야 한다."]
    parent, end = block
    if not parent < start < end:
        return [f"{QUICKLINK_HEADING!r} 절이 {QUICKLINK_PARENT_HEADING!r} 안에 있어야 한다."]
    section_end = min((index for index in marks if start < index < end), default=end)
    spans = paragraph_spans(items)
    problems = []
    for rule in QUICKLINK_RULE_LINES:
        if not placed_once(items, spans, start + 1, section_end, rule):
            problems.append(f"{QUICKLINK_HEADING!r}에 규칙 줄 {rule[:30]!r}…이 글만으로 된 문단에 한 번 있어야 한다.")
            continue
        index = next(i for i in range(start + 1, section_end) if items[i] == (TEXT, rule))
        following = items[index + 1][1] if index + 1 < len(items) else ""
        allowed = following == QUICKLINK_SNAP_LINE if rule == QUICKLINK_BUTTON_LINE else False
        if not (allowed or is_blank(following) or following.startswith("- ")):
            problems.append(f"{QUICKLINK_HEADING!r} 규칙 줄 {rule[:20]!r}… 바로 아래에 이어 붙은 줄이 있다: {following[:20]!r}")
    snap = [i for i in range(start + 1, section_end) if items[i] == (TEXT, QUICKLINK_SNAP_LINE)]
    if len(snap) == 1 and items[snap[0] - 1] != (TEXT, QUICKLINK_BUTTON_LINE):
        problems.append(f"{QUICKLINK_HEADING!r}의 멈출 자리 줄은 버튼 줄 바로 아래에 있어야 한다.")
    whole = hangul(notes)
    problems += [f"교체 전 넘김 줄 {old[:20]!r}…이 남아 있다." for old in OLD_QUICKLINK_SENTENCES if hangul(old) in whole]
    return problems + duplicate_problems(items, QUICKLINK_RULE_LINES)


def placed_once(items, spans, first, last, wanted):
    """`first`~`last` 앞 범위에 `wanted`와 같은 숨지 않은 줄이 하나 있고, 그 줄이 든 문단이 글만으로 이뤄졌는지."""
    found = [index for index in range(first, last) if items[index] == (TEXT, wanted)]
    return len(found) == 1 and plain_paragraph(items, spans, found[0])


def chat_view_link_problems(notes):
    """#88 머리 절(제목 다음부터 첫 하위 제목 앞까지)에 안내 줄이 한 번 있고, 문서 전체에서도 한 번인지 본다.

    교차 검토 재현(#239): 범위를 다음 `##` 제목까지 잡으면 안내를 같은 장의 `### 기록과 요청 처리`로 옮겨도 통과했다.
    안내는 화면 전환을 설명하는 머리 절에 있어야 하므로, 단계와 상관없이 다음 제목에서 끊는다.
    """
    items = classify(notes)
    marks = boundaries(items)
    block = block_from(items, marks, CHAT_VIEW_HEADING)
    if block is None:
        return [f"{CHAT_VIEW_HEADING!r} 제목이 숨지 않은 줄로 한 번 있어야 한다."]
    start, end = block
    end = min((index for index in marks if start < index < end), default=end)
    problems = []
    if not placed_once(items, paragraph_spans(items), start + 1, end, CHAT_VIEW_LINK_LINE):
        problems.append(f"{CHAT_VIEW_HEADING!r}에 안내 줄이 글만으로 된 문단에 한 번 있어야 한다.")
    return problems + duplicate_problems(items, (CHAT_VIEW_LINK_LINE,))


class ReducedMotionDocTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes = UI_NOTES.read_text(encoding="utf-8")

    def replaced(self, old, new):
        """`old`가 문서에 정확히 한 번 있는지 확인하고 바꾼 문서를 돌려준다."""
        self.assertEqual(self.notes.count(old), 1, old)
        return self.notes.replace(old, new, 1)

    def section_text(self):
        """하위 절 제목 줄부터 다음 `##` 제목 앞까지의 원문."""
        start = self.notes.index(f"{SECTION_HEADING}\n")
        end = self.notes.index("\n## ", start)
        return self.notes[start : end + 1]

    def before_parent(self, text):
        return self.replaced(f"{PARENT_HEADING}\n", f"{text}\n{PARENT_HEADING}\n")

    def assert_all_fail(self, cases):
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertTrue(reduced_motion_doc_problems(modified))

    def assert_all_pass(self, cases):
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertEqual(reduced_motion_doc_problems(modified), [])

    # --- 맞는 문서 ---------------------------------------------------------------------------

    def test_section_follows_agreed_rules(self):
        self.assertEqual(reduced_motion_doc_problems(self.notes), [])

    def test_chat_view_section_links_to_rules(self):
        self.assertEqual(chat_view_link_problems(self.notes), [])

    def test_chat_view_link_survives_harmless_markup(self):
        # 코드 조각 안의 `<!--`는 글자다. 공백 세 칸까지 들여쓴 제목은 마크다운도 제목으로 본다.
        link = CHAT_VIEW_LINK_LINE
        cases = {
            "앞 줄 코드 조각 속 주석 표식": self.notes.replace(f"{link}\n", f"`<!--` 표식은 예문이다.\n{link}\n", 1),
            "제목 세 칸 들여씀": self.notes.replace(f"{CHAT_VIEW_HEADING}\n", f"   {CHAT_VIEW_HEADING}\n", 1),
        }
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertEqual(chat_view_link_problems(modified), [])

    def test_code_block_example_is_allowed(self):
        # 코드 블록 안의 `<!--`·`## ` 예문은 문서를 숨기지 않으므로 막지 않는다(#230).
        cases = {}
        for fence in ("```", "~~~"):
            example = f"{fence}html\n<!-- 여는 표식만 있는 예문\n## 예문 제목\n{fence}\n"
            cases[f"상위 절 앞 {fence}"] = self.before_parent(example)
            cases[f"문서 끝 {fence}"] = f"{self.notes.rstrip()}\n\n{example}"
            cases[f"하위 절 안 {fence}"] = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{example}")
        cases["하위 절 안 제목 예문"] = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n```text\n## 예문 제목\n```\n")
        cases["규칙 줄 바로 뒤 예문"] = self.replaced(f"{RULE_LINES[0]}\n", f"{RULE_LINES[0]}\n```text\n예문\n```\n")
        # 최신 교차 검토 재현: 예문 안의 네 칸 들여쓴 백틱 줄은 블록을 닫지 않는 내용이다.
        cases["예문 안 네 칸 들여쓴 펜스 줄"] = self.replaced(
            f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n```text\n    ```\n```\n"
        )
        cases["예문 안 공백 세 칸 닫는 줄"] = self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n```text\n예문\n   ```\n")
        self.assert_all_pass(cases)

    def test_comment_is_allowed(self):
        # 규칙과 상관없는 주석은 한 줄이든 여러 줄이든 그 줄들만 숨기므로 예전처럼 통과해야 한다.
        self.assert_all_pass(
            {
                "상위 절 앞": self.before_parent("<!-- Example -->\n"),
                "상위 절 바로 앞 빈 줄 없이": self.replaced(f"{PARENT_HEADING}\n", f"<!-- Example -->\n{PARENT_HEADING}\n"),
                "하위 절 안": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n<!-- 메모 -->\n"),
                "규칙 줄 사이": self.replaced(f"{RULE_LINES[0]}\n", f"{RULE_LINES[0]}\n<!-- 메모 -->\n"),
                "문서 끝": f"{self.notes.rstrip()}\n\n<!-- 메모 -->\n",
                "펜스 모양 글이 든 주석": self.before_parent("<!-- ``` -->\n"),
                "한 줄에 주석 두 개": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n<!-- A --> <!-- B -->\n"),
                "상위 절 앞 여러 줄 주석": self.before_parent("<!--\nExample\n-->\n"),
                "여는 줄에 글이 든 여러 줄 주석": self.before_parent("<!-- 메모\nExample\n-->\n"),
                "펜스 줄이 든 여러 줄 주석": self.before_parent("<!--\n```\n## 예문 제목\n-->\n"),
                "들여쓴 여러 줄 주석": self.before_parent("  <!--\n메모\n-->\n"),
                "하위 절 안 여러 줄 주석": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n<!--\n메모\n-->\n"),
                "규칙 줄 사이 여러 줄 주석": self.replaced(f"{RULE_LINES[0]}\n", f"{RULE_LINES[0]}\n<!--\n메모\n-->\n"),
            }
        )

    def test_harmless_markup_outside_region_passes(self):
        # 구역 밖에서 접근성 구역을 숨기지 않는 모양은 명세대로 해석해 통과시킨다.
        self.assert_all_pass(
            {
                "상위 절 앞 들여쓴 코드 블록": self.before_parent("  ```\n예문\n  ```\n"),
                "상위 절 앞 주석 뒤 글": self.before_parent("<!-- 메모 --> 글\n"),
                "문서 앞 빈 줄로 끝나는 HTML 블록": f"<details>\n\n{self.notes}",
                "문서 끝 닫히지 않은 코드 블록": f"{self.notes.rstrip()}\n\n```\n예문\n",
                "문서 끝 닫히지 않은 주석": f"{self.notes.rstrip()}\n\n<!--\n메모\n",
                "상위 절 앞 참조 정의": self.before_parent('[참고]: https://example.invalid/ "제목"\n'),
            }
        )

    def test_broken_definition_is_visible_text(self):
        # 닫은 제목 뒤에 글이 남거나 제목이 문단 안에서 닫히지 않으면 참조 정의가 아니므로, 그 줄의 안내는 보인다.
        link = CHAT_VIEW_LINK_LINE
        cases = {
            "주소 줄 뒤 틀린 제목": self.notes.replace(f"{link}\n", f'\n[demo]: /example\n"제목" 꼬리\n{link}\n', 1),
            "닫히지 않은 다음 줄 제목": self.notes.replace(f"{link}\n", f'\n[demo]: /example\n"제목\n\n{link}\n', 1),
        }
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertEqual(chat_view_link_problems(modified), [])

    def test_css_hidden_copy_counts_as_duplicate(self):
        # 중복은 「모르면 보이는 것」으로 센다. CSS·hidden·script로 숨긴 요소는 판단하지 않고 복사본으로 친다.
        # 최신 교차 검토 재현: `display:none;display:inline`은 뒤 선언이 숨김을 덮어써 실제로 보인다.
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        cases = {}
        for line in (*RULE_LINES, TARGET_LINE):
            body = body_of(line)
            for name, wrapped in {
                "덮어쓴 숨김 스타일": f'- <span style="display:none;display:inline">{body}</span>',
                "숨김 스타일": f'- <span style="display: none">{body}</span>',
                "숨김 속성": f"- <span hidden>{body}</span>",
                "script": f"메모 <script>{body}</script>",
            }.items():
                cases[f"{name} {line[:12]}"] = self.replaced(demo, f"{demo}\n{wrapped}\n")
        self.assert_all_fail(cases)

    def test_hidden_copy_is_not_duplicate(self):
        # 명세상 글로 그려지지 않는 주석·속성값·링크 주소와 제목·참조 정의 안의 복사본은 중복이 아니다.
        # 교차 검토 재현: 문장 중간 주석 `Example <!-- 규칙 --> Example`도 보이는 규칙을 늘리지 않는다.
        targets = ("## 채팅 화면과 가운데 축 (#88)\n", "## 시연 화면 검증 기록 (2026-11-14)\n")
        cases = {}
        for target in targets:
            for line in (*RULE_LINES, TARGET_LINE):
                wrappers = {
                    "한 줄 주석": f"<!-- {line} -->",
                    "여러 줄 주석": f"<!--\n{line}\n-->",
                    "문장 중간 주석": f"Example <!-- {line} --> Example",
                    "속성값": f'메모 <span title="{line}"></span>',
                    "링크 제목": f'[예시](/example "{line}")',
                    "링크 여러 줄 제목": f'[예시](/example "demo\n{line}\nend")',
                    "참조 정의 제목": f'[참고]: /example "{line}"',
                    "참조 정의 여러 줄 제목": f'[참고]: /example "메모\n{line}\n끝"',
                }
                for name, wrapped in wrappers.items():
                    cases[f"{name} {target.strip()[:12]} {line[:12]}"] = self.replaced(target, f"{target}\n{wrapped}\n")
        self.assert_all_pass(cases)

    def test_line_separator_is_not_line_break(self):
        # U+2028 같은 문자는 CommonMark 줄 끝이 아니므로 뒤의 `###`는 제목이 아니고 절도 끝나지 않는다.
        self.assert_all_pass(
            {
                f"구분 문자 {ord(separator):04X}": self.replaced(
                    f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n메모{separator}### 숨은 제목\n"
                )
                for separator in SEPARATORS
            }
        )

    def test_crlf_document_still_passes(self):
        # 윈도 줄 끝(`\r\n`)과 옛 맥 줄 끝(`\r`)은 마크다운도 줄 끝으로 본다.
        for newline in ("\r\n", "\r"):
            with self.subTest(newline=repr(newline)):
                self.assertEqual(reduced_motion_doc_problems(self.notes.replace("\n", newline)), [])

    # --- 규칙 줄 삭제·중복·뜻 바꿈 ----------------------------------------------------------

    def test_missing_or_duplicated_rule_fails(self):
        for rule in RULE_LINES:
            self.assert_all_fail(
                {
                    f"삭제 {rule[:12]}": self.replaced(f"{rule}\n", ""),
                    f"중복 {rule[:12]}": self.replaced(f"{rule}\n", f"{rule}\n{rule}\n"),
                    f"끝 공백 중복 {rule[:12]}": self.replaced(f"{rule}\n", f"{rule}\n{rule} \n"),
                }
            )

    def test_flipped_rule_fails(self):
        flips = {
            "현재 `matches` 값을 그대로": "처음 `matches` 값을 무시하고",
            "즉시 정리하고": "끝날 때까지 기다리고",
            "한 번만 등록하고": "바뀔 때마다 다시 등록하고",
            "아니면 옛 방식 `addListener`로": "아니면 등록하지 않고",
            # 첫 화면↔채팅 전환(#239)
            "들어가기와 돌아오기 모두": "들어가기에서만",
            # 기능 패널 규칙(#248)도 같은 낱말을 써서 목적지 화면까지 묶어 한 곳만 바꾼다.
            "모두 전환 Promise를 기다리지 않고 목적지 화면을": "모두 전환 Promise를 기다린 뒤 목적지 화면을",
            # 순서를 거꾸로 하면 늦은 콜백이 오기 전까지 옛 화면이 한 프레임 남는다.
            "마무리 함수(`apply` 실행과 방향 속성 제거)를 먼저 동기로 실행한 뒤 `skipTransition()`을 부르고": (
                "`skipTransition()`을 먼저 부른 뒤 마무리 함수(`apply` 실행과 방향 속성 제거)를 실행하고"
            ),
            "입력창의 초점은 그대로 두고": "입력창의 초점은 목록 버튼으로 옮기고",
            "`inert`를 푼 뒤 입력창으로 한 번만 옮긴다": "`inert`를 풀기 전에 입력창으로 옮긴다",
            "방향 속성을 바꾸지 않는다": "방향 속성을 다시 붙인다",
            "중단한 전환은 재생하지 않는다": "중단한 전환을 처음부터 재생한다",
            # 시연 로그인 뒤 메인 화면 전환(#245)
            "메인 화면을 동기로 표시하고": "메인 화면을 축하 대기가 끝난 뒤 표시하고",
            "로그인 화면을 숨기며": "로그인 화면을 남겨 두며",
            "`data-screen`을 `main`으로 둔다": "`data-screen`을 `login`으로 둔다",
            # 순서를 거꾸로 하면 건너뛴 전환의 DOM 콜백이 올 때까지 로그인 화면이 한 프레임 이상 남는다.
            "화면을 먼저 적용한 뒤 `skipTransition()`을 한 번 부르고": "`skipTransition()`을 먼저 부른 뒤 화면을 적용하고",
            "두 경우 모두 한 번만 옮긴다": "두 경우 모두 두 번 옮긴다",
            "로그인이 건 예약일 때만 지우고": "누가 건 예약이든 모두 지우고",
            "다른 기능이 건 말풍선 예약은 그대로 둔다": "다른 기능이 건 말풍선 예약도 함께 지운다",
            "(`studentGeneration`)와 적용 여부로 걸러 화면·초점을 바꾸지 않는다": (
                "(`studentGeneration`)와 적용 여부와 상관없이 화면·초점을 다시 적용한다"
            ),
            "로그인 전환을 다시 시작하지 않고": "로그인 전환을 처음부터 다시 재생하고",
            "로그인 세대가 바뀐 뒤 설정을 켜면 아무것도 바꾸지 않는다": "로그인 세대가 바뀐 뒤 설정을 켜도 메인 화면을 표시한다",
            "저장된 세션 복원은 기존대로 메인 화면을 바로 표시하고": "저장된 세션 복원도 축하 대기를 거쳐 메인 화면을 표시하고",
            "껐다가 다시 켜면 첫 규칙대로 메인 화면을 바로 표시한다": "껐다가 다시 켜도 축하 대기가 끝날 때까지 로그인 화면을 둔다",
            # 적용 대상에서 로그인 전환이나 캐러셀(#251)을 빼면 이 절이 다루는 범위가 줄어든다.
            "답변 모드 선택 표시, 시연 로그인 뒤 메인 화면 전환, 교내": "답변 모드 선택 표시, 교내",
            "메인 화면 전환, 교내 주요 사이트 캐러셀이 같은 규칙을": "메인 화면 전환이 같은 규칙을",
            # 교내 주요 사이트 캐러셀 넘김(#251)
            "카드 줄을 즉시 한 번 옮긴다": "카드 줄을 끝까지 부드럽게 넘긴다",
            "연달아 누르면 마지막에 정한 값을 쓴다": "연달아 누르면 처음에 정한 값을 쓴다",
            "`0`부터 `scrollWidth - clientWidth`까지로 자른 값이고": "범위를 자르지 않은 값이고",
            "옮긴 뒤 실제 `scrollLeft`로": "옮긴 뒤 목적 위치 값으로",
            "`data-at-start`·`data-at-end`를 바로 다시 정해": "`data-at-start`·`data-at-end`를 다음 스크롤 신호 때 정해",
            "다른 쪽 카드 줄은 움직이지 않는다": "다른 쪽 카드 줄도 함께 옮긴다",
            "카드 줄을 즉시 옮기고 목적 위치를 남기지 않는다": "카드 줄을 즉시 옮기고 목적 위치를 남겨 둔다",
            "넘김을 다시 시작하지 않고": "넘김을 처음부터 다시 시작하고",
            "늦게 온 스크롤 신호로는 버튼 상태만 다시 잰다": "늦게 온 스크롤 신호로도 카드 줄을 다시 옮긴다",
            "목적 위치가 없어 설정을 켜도 카드 줄을 옮기지 않는다": "설정을 켜면 목적 위치로 다시 옮긴다",
            "이미 시작한 부드러운 넘김은 그대로 이어지고": "이미 시작한 부드러운 넘김도 함께 멈추고",
            "버튼과 흐림은 지금 위치를 따른다": "버튼과 흐림은 목적 위치를 따른다",
            # 교차 검토(#251): 누르기만 해도 넘김을 넘겨받는 실제 동작과 처리기 등록 위치.
            "카드 줄을 누르거나 휠을 굴리기 전에 설정을 켜면": "카드 줄을 누른 뒤에도 설정을 켜면",
            "카드 줄을 누른 뒤에는(가로로 움직이지 않아도)": "카드 줄을 누른 채 가로로 끈 뒤에는",
            "앞의 화면 전환 처리기가 아니라 캐러셀이 따로 한 번 등록한": "앞의 화면 전환 처리기가 함께 맡는",
            "멈출 자리에 바로 세우는 셈이다": "끝까지 굴러가길 기다리는 셈이다",
            # 기능 패널 열기·닫기(#248)
            "카드 목록을 숨기며 대상 패널을 보이고": "카드 목록과 대상 패널을 함께 보이고",
            "`aria-expanded`를 `true`로 둔다": "`aria-expanded`를 `false`로 둔다",
            "카드 목록을 다시 보이며 패널을 숨기고": "카드 목록을 숨긴 채 패널을 남기고",
            "`aria-expanded`를 `false`로 둔다": "`aria-expanded`를 `true`로 남긴다",
            "닫기면 눌렀던 카드로 한 번만 옮기고": "닫기면 눌렀던 카드로 두 번 옮기고",
            "초점 없이 연 패널에서는 옮기지 않는다": "초점 없이 연 패널에서도 제목으로 옮긴다",
            "일정 조회는 겹쳐 나가지 않는다": "일정 조회를 한 번 더 보낸다",
            "풀려 있으면 조회를 시작하고": "풀려 있어도 조회하지 않고",
            "걸려 있으면 조회하지 않고": "걸려 있어도 조회하고",
            "`다시 시도` 안내를 보인다": "안내 없이 빈 패널을 둔다",
            # 「기능 카드와 패널」 절의 같은 조건(#248 최신 교차 검토 재현).
            "답을 기다리는 중에 열어도 조회한다": "답을 기다리는 중에 열면 조회하지 않는다",
            # 최신 교차 검토 재현(#248): 한글은 그대로 두고 잠금 이름만 바꾼다.
            "(`setBusy`, `whileBusy`)으로 한 번 조회한다": "(`record.pending`)으로 한 번 조회한다",
            "이 잠금이 걸려 있으면 안내와": "이 잠금이 풀려 있으면 안내와",
            "채팅 답변은 이 잠금에 들지 않으므로": "채팅 답변도 이 잠금에 들므로",
            # 교차 검토 재현(#248): 잠금은 패널 화면을 처음 적용할 때만 확인한다. 시점을 바꾸면 실제 동작과 어긋난다.
            "패널 화면을 처음 적용하는 순간에 한 번만 정한다": "설정을 켤 때마다 다시 정한다",
            "잠금을 다시 보지 않아 진행 중인 조회 안내가 그대로 남는다": "잠금을 다시 보고 조회를 한 번 더 시작한다",
            # 교차 검토 재현(#248): 조건을 「다른 요청이 진행 중이면」처럼 넓히면 채팅 답변 대기 중에도 조회가 나가는 실제 동작과 어긋난다.
            "여러 기능이 함께 쓰는 요청 잠금(`setBusy`·`whileBusy`)이 풀려 있으면": "다른 요청이 없으면",
            "대화별로 기다리는 채팅 답변은 이 잠금에 들지 않는다": "채팅 답변을 기다리는 동안에도 잠금이 걸린다",
            # 순서를 거꾸로 하면 늦은 콜백이 오기 전까지 옛 목록과 초점이 한 프레임 남는다.
            "화면을 먼저 적용하고 `data-feature-direction`과 `data-morph`를 지운 뒤 `skipTransition()`을 부르고": (
                "`skipTransition()`을 먼저 부른 뒤 화면을 적용하고"
            ),
            "`data-morph`를 지운 뒤": "`data-morph`를 남긴 뒤",
            "(`panelChange`)과 적용 여부로 걸러 화면·초점을 바꾸지 않는다": (
                "(`panelChange`)과 상관없이 화면·초점을 다시 적용한다"
            ),
            "중단한 패널 전환은 재생하지 않는다": "중단한 패널 전환을 처음부터 재생한다",
            "보관한 전환 객체는 그대로 두고": "보관한 전환 객체를 지우고",
            "이때 설정을 켜면 새 전환만 끝낸다": "이때 설정을 켜면 이전 전환까지 함께 끝낸다",
        }
        self.assert_all_fail({old: self.replaced(old, new) for old, new in flips.items()})

    def test_old_target_paragraph_left_fails(self):
        # 교차 검토 재현(#245): 로그인 전환 비유 줄 아래에 빈 줄을 두고 교체 전 적용 대상 문단을 되살려도 통과했다.
        first, rest = TARGET_LINE.split(". ", 1)
        old_paragraph = f"{first}. {OLD_TARGET_SENTENCES[0]} {rest.split('. ', 1)[1]}"
        analogy = "개찰구가 열렸는데 안내 방송이 끝나야 문이 열리는 셈이라, 설정을 켜면 방송을 끊고 문을 연다.\n"
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        self.assert_all_fail(
            {
                "비유 줄 아래 옛 문단": self.replaced(analogy, f"{analogy}\n{old_paragraph}\n"),
                "다른 절에 옛 문장": self.replaced(demo, f"{demo}\n{OLD_TARGET_SENTENCES[0]}\n"),
                "새 문장 대신 옛 문단": self.replaced(f"{TARGET_LINE}\n", f"{old_paragraph}\n"),
                # #251: 캐러셀을 넣기 전 문장을 되살리거나 새 문장 대신 쓴다.
                "다른 절에 #245 문장": self.replaced(demo, f"{demo}\n{OLD_TARGET_SENTENCES[1]}\n"),
                "새 문장 대신 #245 문단": self.replaced(
                    f"{TARGET_LINE}\n", f"{first}. {OLD_TARGET_SENTENCES[1]} {rest.split('. ', 1)[1]}\n"
                ),
            }
        )

    def test_carousel_intro_missing_moved_or_hidden_fails(self):
        # #251 설명 문단을 지우거나 겹치거나, 퀵링크 절·다른 절로 옮기거나, 주석·코드 블록으로 감싸면 실패한다.
        intro = "".join(f"{line}\n" for line in CAROUSEL_INTRO_LINES)
        removed = self.replaced(intro, "")
        cases = {
            "문단 통째 삭제": removed,
            "배경 줄만 삭제": self.replaced(f"{CAROUSEL_INTRO_LINES[0]}\n", ""),
            "비유 줄만 삭제": self.replaced(f"{CAROUSEL_INTRO_LINES[1]}\n", ""),
            "배경 줄 중복": self.replaced(
                f"{CAROUSEL_INTRO_LINES[0]}\n", f"{CAROUSEL_INTRO_LINES[0]}\n{CAROUSEL_INTRO_LINES[0]}\n"
            ),
            "주석으로 숨김": self.replaced(intro, f"<!--\n{intro}-->\n"),
            "코드 블록으로 숨김": self.replaced(intro, f"```text\n{intro}```\n"),
        }
        for target in (f"{QUICKLINK_HEADING}\n", "## 시연 화면 검증 기록 (2026-11-14)\n"):
            self.assertEqual(removed.count(target), 1, target)
            cases[f"{target.strip()} 절로 이동"] = removed.replace(target, f"{target}\n{intro}", 1)
        self.assert_all_fail(cases)

    def test_old_carousel_sentence_left_fails(self):
        # 교차 검토(#251)로 바꾼 옛 글(처리기 설명, 손 스크롤 조건)을 다른 절에 되살리면 실패한다.
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        cases = {f"다른 절에 옛 글 {old[:16]}": self.replaced(demo, f"{demo}\n{old}\n") for old in OLD_CAROUSEL_SENTENCES}
        self.assert_all_fail(cases)
        self.assert_quicklink_fail(
            {f"다른 절에 옛 글 {old[:16]}": self.replaced(demo, f"{demo}\n{old}\n") for old in OLD_QUICKLINK_SENTENCES}
        )

    def test_carousel_rule_moved_or_hidden_fails(self):
        # #251 규칙 줄을 퀵링크 절로 옮기거나, 지우거나, 겹치거나, HTML 주석·코드 블록으로 감싸면 이 절의 규칙이 아니다.
        cases = {}
        for rule in CAROUSEL_RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            for target in (f"{QUICKLINK_HEADING}\n", "### 카드 주소\n"):
                self.assertEqual(removed.count(target), 1, target)
                cases[f"{target.strip()} 절로 이동 {rule[:16]}"] = removed.replace(target, f"{target}\n{rule}\n", 1)
            cases[f"삭제 {rule[:16]}"] = removed
            cases[f"중복 {rule[:16]}"] = self.replaced(f"{rule}\n", f"{rule}\n{rule}\n")
            cases[f"주석 {rule[:16]}"] = self.replaced(f"{rule}\n", f"<!-- {rule} -->\n")
            cases[f"여러 줄 주석 {rule[:16]}"] = self.replaced(f"{rule}\n", f"<!--\n{rule}\n-->\n")
            cases[f"코드 블록 {rule[:16]}"] = self.replaced(f"{rule}\n", f"```text\n{rule}\n```\n")
        self.assert_all_fail(cases)

    def test_login_intro_missing_moved_or_flipped_fails(self):
        # 교차 검토 재현(#245): 설명 문단만 지우고 규칙 일곱 줄을 남겨도 통과했다.
        intro = "".join(f"{line}\n" for line in LOGIN_INTRO_LINES)
        removed = self.replaced(intro, "")
        cases = {
            "문단 통째 삭제": removed,
            "첫 줄만 삭제": self.replaced(f"{LOGIN_INTRO_LINES[0]}\n", ""),
            "비유 줄만 삭제": self.replaced(f"{LOGIN_INTRO_LINES[1]}\n", ""),
            "이 처리기 밖이라고 뒤집음": self.replaced("전환(#245)도 이 처리기에서 끝낸다.", "전환(#245)은 이 처리기에서 끝내지 않는다."),
            "기다린다고 뒤집음": self.replaced("두 단계 어디서든 설정을 켜면 기다리지 않는다.", "두 단계가 끝날 때까지 기다린다."),
            "방송을 끝까지 듣는다고 뒤집음": self.replaced("설정을 켜면 방송을 끊고 문을 연다.", "설정을 켜도 방송이 끝나야 문을 연다."),
        }
        for target in ("## 시연 계정 로그인과 둘러보기\n", "## 로그인과 카드 움직임\n", "## 시연 화면 검증 기록 (2026-11-14)\n"):
            self.assertEqual(removed.count(target), 1, target)
            cases[f"{target.strip()} 절로 이동"] = removed.replace(target, f"{target}\n{intro}", 1)
        self.assert_all_fail(cases)

    def test_login_rule_moved_out_of_section_fails(self):
        # #245 규칙 줄을 같은 문서의 시연 로그인 설명 절이나 로그인 움직임 절로 옮기면 이 절의 규칙이 아니다.
        targets = ("## 시연 계정 로그인과 둘러보기\n", "## 로그인과 카드 움직임\n")
        cases = {}
        for rule in LOGIN_RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            for target in targets:
                self.assertEqual(removed.count(target), 1, target)
                cases[f"{target.strip()} {rule[:12]}"] = removed.replace(target, f"{target}\n{rule}\n", 1)
        self.assert_all_fail(cases)

    def test_panel_intro_missing_moved_or_flipped_fails(self):
        # #248 설명 문단을 지우거나 뜻을 뒤집거나 기능 패널 절로 옮기면 규칙 줄만 남아 근거가 사라진다.
        intro = "".join(f"{line}\n" for line in PANEL_INTRO_LINES)
        removed = self.replaced(intro, "")
        cases = {
            "문단 통째 삭제": removed,
            "첫 줄만 삭제": self.replaced(f"{PANEL_INTRO_LINES[0]}\n", ""),
            "비유 줄만 삭제": self.replaced(f"{PANEL_INTRO_LINES[1]}\n", ""),
            "첫 줄 중복": self.replaced(f"{PANEL_INTRO_LINES[0]}\n", f"{PANEL_INTRO_LINES[0]}\n{PANEL_INTRO_LINES[0]}\n"),
            "이 처리기 밖이라고 뒤집음": self.replaced("전환(#248)도 이 처리기에서 끝낸다.", "전환(#248)은 이 처리기에서 끝내지 않는다."),
            "옛 목록이 남지 않는다고 뒤집음": self.replaced(
                "옛 목록과 초점이 남는다.", "옛 목록과 초점이 남지 않는다."
            ),
            "주석으로 숨김": self.replaced(intro, f"<!--\n{intro}-->\n"),
            "코드 블록으로 숨김": self.replaced(intro, f"```text\n{intro}```\n"),
        }
        for target in ("## 기능 카드와 패널\n", "## 로그인과 카드 움직임\n"):
            self.assertEqual(removed.count(target), 1, target)
            cases[f"{target.strip()} 절로 이동"] = removed.replace(target, f"{target}\n{intro}", 1)
        self.assert_all_fail(cases)

    def test_intro_copy_with_line_break_fails(self):
        # 최신 교차 검토 재현(#248): 설명이나 비유 줄을 같은 절에 복사하고 사본의 첫 공백을 줄바꿈으로 바꾼다.
        # 다른 절에 복사한 경우와 줄 모양 그대로 복사한 경우도 함께 본다.
        end_of_section = f"{CAROUSEL_RULE_LINES[-1]}\n"
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        cases = {}
        for line in INTRO_LINES:
            broken = line.replace(" ", "\n", 1)
            cases[f"같은 절 줄바꿈 사본 {line[:12]}"] = self.replaced(end_of_section, f"{end_of_section}\n{broken}\n")
            cases[f"같은 절 그대로 사본 {line[:12]}"] = self.replaced(end_of_section, f"{end_of_section}\n{line}\n")
            cases[f"다른 절 줄바꿈 사본 {line[:12]}"] = self.replaced(demo, f"{demo}\n{broken}\n")
        self.assert_all_fail(cases)

    def test_panel_rule_moved_or_hidden_fails(self):
        # #248 규칙 줄을 같은 문서의 기능 패널 절로 옮기거나, HTML 주석·코드 블록으로 감싸면 이 절의 규칙이 아니다.
        target = "## 기능 카드와 패널\n"
        cases = {}
        for rule in PANEL_RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            self.assertEqual(removed.count(target), 1, target)
            cases[f"기능 패널 절로 이동 {rule[:16]}"] = removed.replace(target, f"{target}\n{rule}\n", 1)
            cases[f"삭제 {rule[:16]}"] = removed
            cases[f"중복 {rule[:16]}"] = self.replaced(f"{rule}\n", f"{rule}\n{rule}\n")
            cases[f"주석 {rule[:16]}"] = self.replaced(f"{rule}\n", f"<!-- {rule} -->\n")
            cases[f"코드 블록 {rule[:16]}"] = self.replaced(f"{rule}\n", f"```text\n{rule}\n```\n")
        self.assert_all_fail(cases)

    def test_feature_section_condition_moved_fails(self):
        # 「기능 카드와 패널」 절의 조회 조건 문장을 지우거나, 숨기거나, 다른 실제 절로 옮기면 실패한다.
        sentence = "대화별로 기다리는 채팅 답변은 이 잠금에 들지 않으므로, 답을 기다리는 중에 열어도 조회한다."
        removed = self.replaced(f"{sentence} ", "")
        login = "## 로그인과 카드 움직임\n"
        section_end = "\n---\n\n## 로그인과 카드 움직임\n"
        cases = {
            "문장 삭제": removed,
            "로그인 절로 이동": removed.replace(login, f"{login}\n{sentence}\n", 1),
            "제목 바뀜": self.replaced(f"{FEATURE_SECTION_HEADING}\n", "## 기능 카드\n"),
            # 최신 교차 검토 재현(#248): 문장을 제자리에서 HTML 주석으로 감싼다.
            "제자리 주석": self.replaced(f"{sentence} ", f"<!-- {sentence} --> "),
            "절 첫머리 코드 블록": removed.replace(
                f"{FEATURE_SECTION_HEADING}\n", f"{FEATURE_SECTION_HEADING}\n\n```text\n{sentence}\n```\n", 1
            ),
        }
        # 최신 교차 검토 재현(#248): 문장을 빼서 같은 장 끝의 새 `### 일정 조회` 절로 옮긴다(`##`·`####`도 같다).
        self.assertEqual(removed.count(section_end), 1)
        for heading in ("### 일정 조회", "#### 일정 조회", "## 일정 조회"):
            cases[f"{heading} 절로 이동"] = removed.replace(section_end, f"\n{heading}\n\n{sentence}\n{section_end}", 1)
        self.assert_all_fail(cases)

    def test_old_calendar_condition_left_fails(self):
        # 앞선 두 문구(「한 번만」, 「다른 요청이 진행 중이면」)를 새 규칙 옆이나 다른 절에 되살리면 실패한다.
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        rule = next(line for line in PANEL_RULE_LINES if "`setBusy`·`whileBusy`" in line)
        cases = {f"다른 절에 옛 글 {old[:12]}": self.replaced(demo, f"{demo}\n{old}\n") for old in OLD_PANEL_SENTENCES}
        cases["새 규칙 대신 첫 옛 규칙"] = self.replaced(
            f"{rule}\n", "- 학사 일정 패널을 여는 도중 설정을 켜도 일정 조회는 겹쳐 나가지 않는다. "
            "다른 요청이 없으면 한 번 조회하고, 다른 요청이 진행 중이면 조회하지 않고 `다시 시도` 안내를 보인다.\n"
        )
        self.assert_all_fail(cases)

    def test_continuation_under_rule_fails(self):
        # 목록 줄 바로 아래 문단 줄은 화면에서 앞 항목에 이어 붙어 규칙 뜻을 바꾼다.
        for rule in RULE_LINES:
            self.assert_all_fail({rule[:12]: self.replaced(f"{rule}\n", f"{rule}\n하지만 예외로 다시 재생한다.\n")})

    # --- 제목과 절 위치 -----------------------------------------------------------------------

    def test_missing_renamed_or_duplicated_heading_fails(self):
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        self.assert_all_fail(
            {
                "하위 절 제목 삭제": self.replaced(f"{SECTION_HEADING}\n", ""),
                # 다른 절에 이미 있는 `### 동작 줄이기`로 줄여도 이 절로 치지 않는다.
                "다른 절 제목과 같은 이름": self.replaced(f"{SECTION_HEADING}\n", "### 동작 줄이기\n"),
                "하위 절 제목 중복": self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{SECTION_HEADING}\n"),
                "하위 절 제목 들여씀": self.replaced(f"{SECTION_HEADING}\n", f" {SECTION_HEADING}\n"),
                # 공백 네 칸이나 탭으로 들여쓴 줄은 코드 블록이나 문단 이어 쓰기라 제목이 아니다.
                "하위 절 제목 네 칸 들여씀": self.replaced(f"{SECTION_HEADING}\n", f"    {SECTION_HEADING}\n"),
                "상위 절 제목 네 칸 들여씀": self.replaced(f"{PARENT_HEADING}\n", f"    {PARENT_HEADING}\n"),
                "상위 절 제목 탭 들여씀": self.replaced(f"{PARENT_HEADING}\n", f"\t{PARENT_HEADING}\n"),
                "하위 절 제목 주석": self.replaced(f"{SECTION_HEADING}\n", f"<!-- {SECTION_HEADING} -->\n"),
                "상위 절 제목 삭제": self.replaced(f"{PARENT_HEADING}\n", "## 접근 방식\n"),
                "상위 절 제목 중복": self.replaced(f"{PARENT_HEADING}\n", f"{PARENT_HEADING}\n\n{PARENT_HEADING}\n"),
                "다른 절에 들여쓴 상위 절 제목": self.replaced(demo, f"{demo}\n {PARENT_HEADING}\n"),
                "다른 절에 인용 하위 절 제목": self.replaced(demo, f"{demo}\n> {SECTION_HEADING}\n"),
                "절 통째 삭제": self.replaced(self.section_text(), ""),
            }
        )

    def test_section_moved_out_of_accessibility_fails(self):
        section = self.section_text()
        removed = self.replaced(section, "")
        self.assert_all_fail(
            {
                "다른 상위 절 끼움": self.replaced(f"{SECTION_HEADING}\n", f"## 다른 절\n\n{SECTION_HEADING}\n"),
                "밑줄 상위 제목 끼움": self.replaced(f"{SECTION_HEADING}\n", f"다른 절\n------\n\n{SECTION_HEADING}\n"),
                "문서 끝으로 이동": f"{removed.rstrip()}\n\n{section}",
                "질문 추천 절로 이동": removed.replace(
                    "## 질문 추천 규칙\n", f"## 질문 추천 규칙\n\n{section}\n", 1
                ),
            }
        )

    def test_rule_moved_to_other_section_fails(self):
        # 다른 `##` 절, 같은 구역의 새 소제목·들여쓴 제목·밑줄 제목 아래로 옮긴다(이전 교차 검토 재현 포함).
        targets = (
            "## 시연 화면 검증 기록 (2026-11-14)\n",
            "## 질문 추천 규칙\n",
            "## 답변 모드 선택 표시 시간 규칙\n",
            "## 채팅 화면과 가운데 축 (#88)\n",
        )
        tails = (
            "#### 별도 규칙", "### 덧붙임", " ### 예시", "   #### 예시", " ## 예시", "> ## 예시",
            "Example\n-------", "Example\n=======", "Example\n-",
        )
        for rule in (*RULE_LINES, TARGET_LINE):
            removed = self.replaced(f"{rule}\n", "")
            cases = {}
            for target in targets:
                self.assertEqual(removed.count(target), 1, target)
                cases[f"{target.strip()} {rule[:12]}"] = removed.replace(target, f"{target}\n{rule}\n", 1)
            for tail in tails:
                cases[f"{tail!r} {rule[:12]}"] = removed.replace(
                    "\n## 시연 화면 검증 기록", f"\n{tail}\n\n{rule}\n\n## 시연 화면 검증 기록", 1
                )
            self.assert_all_fail(cases)
        # 적용 대상 문장 바로 아래 밑줄을 달면 그 문단 전체가 제목이 된다.
        self.assert_all_fail({"적용 대상 문단을 제목으로": self.replaced(f"{TARGET_LINE}\n", f"{TARGET_LINE}\n---\n")})

    # --- 다른 곳에 남긴 복사본 ------------------------------------------------------------------

    def test_copy_elsewhere_fails(self):
        # 원문은 제자리에 두고 다른 절에 같은 글을 하나 더 남긴다. 화면에 같은 글이 두 번 보이는 변형을 모두 막는다.
        targets = ("## 채팅 화면과 가운데 축 (#88)\n", "## 시연 화면 검증 기록 (2026-11-14)\n")
        for line in (*RULE_LINES, TARGET_LINE):
            body = body_of(line)
            middle = body.index(" ")
            head, tail = body[:middle], body[middle:]
            words = body.split(" ")
            rest = " ".join(words[2:])
            variants = {
                "그대로": line,
                "끝 공백": f"{line} ",
                "한 칸 들여씀": f" {line}",
                "세 칸 들여씀": f"   {line}",
                "네 칸 들여씀": f"    {line}",
                "별표 글머리": f"* {body}",
                "더하기 글머리": f"+ {body}",
                "번호 글머리": f"1. {body}",
                "괄호 번호 글머리": f"2) {body}",
                "인용 목록": f"> - {body}",
                "굵게": f"- **{body}**",
                "줄 바꿈": f"- {head}\n {tail}",
                "인용 이어진 줄": f"> - {head}\n>  {tail}",
                "인용 이어진 줄 붙임": f"> - {head}\n>{tail.lstrip()}",
                "주석으로 쪼갬": f"- {head} <!-- -->{tail}",
                # 최신 교차 검토 재현: 주석 안에 `>`가 있어도 주석 전체가 보이지 않는다.
                "꺾쇠 든 주석으로 쪼갬": f"- {head} <!-- > 메모 -->{tail}",
                "여러 줄 문장 속 주석으로 쪼갬": f"- {head} <!-- 메모\n가나 -->{tail}",
                "태그로 쪼갬": f"- {head} <span></span>{tail}",
                # 최신 교차 검토 재현: 속성값 따옴표 안의 `>`는 태그를 끝내지 않는다.
                "따옴표 속 꺾쇠 든 태그로 쪼갬": f'- {head} <span title="가>나"></span>{tail}',
                # 최신 교차 검토 재현: 줄 맨 앞과 끝의 주석 사이에 둔 글은 화면에 보인다.
                "앞뒤 주석 사이 글": f"<!-- A --> {line} <!-- B -->",
                "여러 줄 주석 사이 글": f"<!-- A -->\n{line}\n<!-- B -->",
                "여러 줄 속성값 태그로 쪼갬": f'- {head} <span title="가\n나"></span>{tail}',
                "보이지 않는 문자": f"- {head} {ZERO_WIDTH_SPACE}{tail.lstrip()}",
                "문자 참조": f"- &#{ord(body[0])};{body[1:]}",
                # 최신 교차 검토 재현: 조합형 자모(NFD)로 쓴 같은 글.
                "조합형 자모": unicodedata.normalize("NFD", line),
                "링크": f"- [{head}](https://example.invalid/){tail}",
                "제목 든 링크": f'- [{head}](https://example.invalid/ "제목"){tail}',
                "괄호 든 링크": f"- [{head}](https://example.invalid/a_(b)){tail}",
                "참조 링크": f"- [{head}][참조]{tail}",
                "두 겹 괄호 링크": f"- [{head}](https://example.invalid/a_(b(c))){tail}",
                "세 겹 괄호 링크": f"- [{head}](https://example.invalid/a_(b(c(d)))){tail}",
                "꺾쇠 주소 링크": f"- [{head}](<https://example.invalid/a(b>){tail}",
                "한글 주소 링크": f"- [{head}](https://example.invalid/설명){tail}",
                "괄호 든 따옴표 제목": f'- [{head}](https://example.invalid/ "가)나"){tail}',
                "괄호 제목": f"- [{head}](https://example.invalid/ (제목)){tail}",
                "여러 줄 제목": f'- [{head}](https://example.invalid/ "제목\n이어짐"){tail}',
                "탈출 문자 든 주소": f"- [{head}](https://example.invalid/a\\)b){tail}",
                # 최신 교차 검토 재현: 주소가 작은따옴표로 끝나는 링크 두 개. 공백 없는 `'`는 제목이 아니라 주소의 일부다.
                "작은따옴표로 끝나는 주소": (
                    f"- [{words[0]}](https://example.invalid/가') [{words[1]}](https://example.invalid/b') {rest}"
                ),
                "큰따옴표로 끝나는 주소": f'- [{head}](https://example.invalid/가"){tail}',
                "여는 대괄호 없는 링크 모양": f"- ]({body})",
                "꺾쇠로 감싼 글": f"- <{body}>",
                "대괄호 뒤 괄호 글": f"- 참고] ({body})",
                "코드 블록": f"```text\n{line}\n```",
                "인용 코드 블록": f"> ```text\n> {line}\n> ```",
                "인용 펜스 뒤": f"> ```text\n> Example\n\n{line}",
            }
            cases = {}
            for target in targets:
                for name, variant in variants.items():
                    cases[f"{target.strip()[:12]} {name} {line[:12]}"] = self.replaced(target, f"{target}\n{variant}\n")
            self.assert_all_fail(cases)

    # --- 숨긴 규칙 ----------------------------------------------------------------------------

    def test_rules_only_hidden_fail(self):
        section = self.section_text()
        body = section[len(f"{SECTION_HEADING}\n") :]
        cases = {
            "절 전체 주석": self.replaced(section, f"<!--\n{section}-->\n"),
            "본문 주석": self.replaced(body, f"<!--\n{body}-->\n"),
            "닫히지 않은 주석": self.replaced(body, f"<!--\n{body}"),
            "본문 코드 블록": self.replaced(body, f"```text\n{body}```\n"),
            "물결 코드 블록": self.replaced(body, f"~~~\n{body}~~~\n"),
            "닫히지 않은 코드 블록": self.replaced(body, f"```\n{body}"),
        }
        for rule in RULE_LINES:
            wrappers = {
                "줄 전체 주석": f"<!-- {rule} -->\n",
                "한 줄 코드 블록": f"```\n{rule}\n```\n",
                "블록 안 여는 펜스 모양 줄": f"```text\n```text\n{rule}\n```\n",
                "블록 안 들여쓴 펜스 줄": f"```text\n    ```\n{rule}\n```\n",
                "예문 블록 뒤 줄 전체 주석": f"```html\n<!--\n```\n<!-- {rule} -->\n",
                "주석 안 펜스 뒤": f"<!--\n```\n{rule}\n-->\n",
                "주석 뒤에 붙인 규칙": f"<!-- 메모 --> {rule}\n",
                "문장 중간에서 연 여러 줄 주석": f"메모 <!--\n{rule}\n-->\n",
                "목록 안 코드 블록": f"- ```text\n  {rule}\n  ```\n",
                "번호 목록 안 코드 블록": f"1. ```\n   {rule}\n   ```\n",
                "인용 안 코드 블록": f"> ```\n> {rule}\n> ```\n",
                "목록 아래 네 칸 펜스": f"- Example\n\n    ```text\n  {rule}\n    ```\n",
                "한 칸 들여쓴 펜스": f"- ```text\n  Example\n ```\n{rule}\n",
                "접는 HTML 블록": f"<details>\n\n{rule}\n\n</details>\n",
                "스크립트 블록": f"<script>\n{rule}\n</script>\n",
                "참조 정의 여러 줄 제목": f'\n[예시]: /example "\n{rule}\n"\n\n',
            }
            for name, wrapped in wrappers.items():
                cases[f"{name} {rule[:12]}"] = self.replaced(f"{rule}\n", wrapped)
        self.assert_all_fail(cases)

    def test_markup_hiding_region_fails(self):
        # 구역 앞에서 열려 `## 접근성` 제목이나 구역을 숨기는 모양은 명세대로 숨은 것으로 보고 실패한다.
        separator = chr(0x2028)
        heading = "## 시연 화면 검증 기록 (2026-11-14)\n"
        self.assert_all_fail(
            {
                "닫히지 않은 주석": self.before_parent("<!-- 메모\n"),
                "목록 뒤 한 칸 들여쓴 펜스": self.before_parent("- ```text\n  Example\n ```\n"),
                "꼬리표에 백틱": self.before_parent("```a`b\n예문\n```\n"),
                "공백 세 칸 닫는 줄 뒤 새 펜스": self.before_parent("```\n예문\n  ```\n```\n"),
                "빈 줄 없이 이어지는 HTML 블록": self.replaced(f"{PARENT_HEADING}\n", f"<details>\n{PARENT_HEADING}\n"),
                # 교차 검토 재현: `~~~text` U+2028 `~~~`는 물결 펜스 한 줄로, 접근성 절 전체를 코드 블록에 넣는다.
                "줄 구분 문자 든 물결 펜스": self.replaced(
                    f"{PARENT_HEADING}\n", f"~~~text{separator}~~~\n{PARENT_HEADING}\n"
                ).replace(heading, f"{heading}Example{separator}~~~\n~~~\n", 1),
            }
        )

    def test_disallowed_shape_in_region_fails(self):
        # 화면과 판정이 어긋날 수 있는 모양은 이 구역에서 막는다. 코드 블록과 주석은 예문으로 허용한다.
        snippets = {
            "글 중간 주석": "메모 <!-- 숨김 --> 글\n",
            "주석 뒤 글": "<!-- 숨김 --> 글\n",
            "앞뒤 주석 사이 글": "<!-- A --> 글 <!-- B -->\n",
            "여러 줄 주석 닫는 줄 뒤 글": "<!--\n숨김\n--> 글\n",
            "구분선": "---\n",
            "밑줄 제목": "Example\n-------\n",
            "들여쓴 제목": " ### 예시\n",
            "인용": "> 인용\n",
            "별표 목록": "* 별표 목록\n",
            "번호 목록": "1. 번호 목록\n",
            "표": "| 칸 |\n",
            "HTML 태그": "<details>\n",
            "글 속 HTML 태그": "메모 <span hidden>숨김</span>\n",
            "글 속 링크": "메모 [링크](https://example.invalid/)\n",
            "들여쓴 문단": "  들여쓴 문단\n",
            "탭 문단": "\t탭 문단\n",
            "띄어 쓰지 않은 제목 모양": "###붙여 쓴 제목\n",
        }
        self.assert_all_fail(
            {name: self.replaced(f"{SECTION_HEADING}\n", f"{SECTION_HEADING}\n\n{snippet}") for name, snippet in snippets.items()}
        )

    # --- #88 안내 줄 ----------------------------------------------------------------------------

    def test_chat_view_link_missing_or_hidden_fails(self):
        link = CHAT_VIEW_LINK_LINE
        head, tail = link.split(" ", 1)
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        cases = {
            "삭제": self.replaced(f"{link}\n", ""),
            "중복": self.replaced(f"{link}\n", f"{link}\n{link}\n"),
            "주석": self.replaced(f"{link}\n", f"<!-- {link} -->\n"),
            "코드 블록": self.replaced(f"{link}\n", f"```\n{link}\n```\n"),
            "다른 절에 복사": self.replaced(demo, f"{demo}\n* {link}\n"),
            "다른 절에 링크 건 복사": self.replaced(demo, f"{demo}\n[{head}](https://example.invalid/) {tail}\n"),
            "다른 절에 링크 모양 복사": self.replaced(demo, f"{demo}\n- ]({link})\n"),
            # 최신 교차 검토 재현: 안내 줄 바로 앞 줄 끝에서 연 주석이 바로 뒤 줄에서 닫혀 안내를 숨긴다.
            "문장 중간에서 연 여러 줄 주석": self.replaced(f"{link}\n", f"Example <!--\n{link}\n-->\n"),
            # 최신 교차 검토 재현: 앞뒤 줄의 `<span title="`·`">`가 안내를 속성값에 넣어 본문에서 지운다.
            "여러 줄 속성값": self.replaced(f"{link}\n", f'Example <span title="\n{link}\n">Example</span>\n'),
            "숨김 속성 요소": self.replaced(f"{link}\n", f"메모 <span hidden>\n{link}\n</span>\n"),
            "script 요소": self.replaced(f"{link}\n", f"메모 <script>\n{link}\n</script>\n"),
            # 최신 교차 검토 재현: 앞뒤를 빈 줄로 둔 링크 참조 정의의 여러 줄 제목 안에 안내를 넣는다.
            "참조 정의 여러 줄 제목": self.replaced(
                f"{link}\n", f'\n[reduced-motion-demo]: /example "demo\n{link}\nend"\n\n'
            ),
            "참조 정의 괄호 제목": self.replaced(f"{link}\n", f"\n[demo]:\n/example\n(\n{link}\n)\n\n"),
            # 최신 교차 검토 재현: 앞뒤를 빈 줄로 둔 인라인 링크의 여러 줄 제목 안에 안내를 넣는다.
            "인라인 링크 여러 줄 제목": self.replaced(f"{link}\n", f'\n[예시](/example "demo\n{link}\nend")\n\n'),
            # 안내 문단에는 문장 속 HTML·링크를 두지 않는다(글을 가리는지 하나씩 해석하지 않는다).
            "안내 문단의 닫힌 문장 속 주석": self.replaced(f"{link}\n", f"메모 <!-- 숨김 --> 글\n{link}\n"),
            "안내 문단의 링크": self.replaced(f"{link}\n", f"[참고](https://example.invalid/)\n{link}\n"),
            # 최신 교차 검토 재현: 공백 네 칸이나 탭으로 들여쓴 #88 제목은 코드 블록이라 제목이 아니다.
            "제목 네 칸 들여씀": self.replaced(f"{CHAT_VIEW_HEADING}\n", f"    {CHAT_VIEW_HEADING}\n"),
            "제목 탭 들여씀": self.replaced(f"{CHAT_VIEW_HEADING}\n", f"\t{CHAT_VIEW_HEADING}\n"),
        }
        # 최신 교차 검토 재현: 안내 줄을 잘라 같은 #88 장의 기존 `###` 절 아래로 옮긴다.
        removed = self.replaced(f"{link}\n", "")
        for subsection in ("### 기록과 요청 처리\n", "### 인사말 간격과 복원 대화 후속 질문 보완\n"):
            self.assertEqual(removed.count(subsection), 1, subsection)
            cases[f"#88 장 {subsection.strip()} 절로 이동"] = removed.replace(subsection, f"{subsection}\n{link}\n", 1)
        # 안내 줄 바로 위에 빈 줄로 구분한 제목을 넣으면 안내가 새 절로 넘어간다.
        # 최신 교차 검토 재현: 밑줄로 표시한 제목(`Example` 아래 `-------`)도 같다.
        for heading in (" ## Example", "   ## Example", "> ## Example", "- ## Example", "# Example",
                        "Example\n-------", "Example\n=======", "Example\n-"):
            cases[f"안내 줄 위 {heading!r}"] = self.replaced(f"{link}\n", f"\n{heading}\n\n{link}\n")
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertTrue(chat_view_link_problems(modified))

    # --- 퀵링크 캐러셀 절(#251) ------------------------------------------------------------------

    def assert_quicklink_fail(self, cases):
        for case, modified in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(modified, self.notes)
                self.assertTrue(quicklink_doc_problems(modified))

    def test_quicklink_section_follows_agreed_rules(self):
        self.assertEqual(quicklink_doc_problems(self.notes), [])
        for newline in ("\r\n", "\r"):
            with self.subTest(newline=repr(newline)):
                self.assertEqual(quicklink_doc_problems(self.notes.replace("\n", newline)), [])

    def test_quicklink_rule_missing_duplicated_moved_or_hidden_fails(self):
        demo = "## 시연 화면 검증 기록 (2026-11-14)\n"
        cases = {}
        for rule in QUICKLINK_RULE_LINES:
            removed = self.replaced(f"{rule}\n", "")
            for target in ("### 카드 주소\n", "### 검사와 브라우저에서 볼 것\n", demo):
                self.assertEqual(removed.count(target), 1, target)
                cases[f"{target.strip()} 절로 이동 {rule[:16]}"] = removed.replace(target, f"{target}\n{rule}\n", 1)
            cases[f"삭제 {rule[:16]}"] = removed
            cases[f"중복 {rule[:16]}"] = self.replaced(f"{rule}\n", f"{rule}\n{rule}\n")
            cases[f"다른 절에 사본 {rule[:16]}"] = self.replaced(demo, f"{demo}\n{rule.strip()}\n")
            cases[f"주석 {rule[:16]}"] = self.replaced(f"{rule}\n", f"<!-- {rule} -->\n")
            cases[f"여러 줄 주석 {rule[:16]}"] = self.replaced(f"{rule}\n", f"<!--\n{rule}\n-->\n")
            cases[f"코드 블록 {rule[:16]}"] = self.replaced(f"{rule}\n", f"```text\n{rule}\n```\n")
            # 규칙 줄 바로 위에 새 소제목을 끼우면 그 줄부터 새 절이다.
            cases[f"새 소제목 아래 {rule[:16]}"] = self.replaced(f"{rule}\n", f"\n#### 넘김 규칙\n\n{rule}\n")
            # 목록 항목 아래 붙인 문단 줄은 앞 항목에 이어 붙어 뜻을 바꾼다.
            cases[f"이어 붙은 줄 {rule[:16]}"] = self.replaced(f"{rule}\n", f"{rule}\n하지만 예외로 다시 넘긴다.\n")
        self.assert_quicklink_fail(cases)

    def test_quicklink_rule_flipped_or_old_line_fails(self):
        old = f"- {OLD_QUICKLINK_SENTENCES[0]}"
        flips = {
            "지금 보이는 폭만큼 부드럽게 넘어간다": "카드 한 장만큼 부드럽게 넘어간다",
            "움직임 줄이기 설정이면 즉시 옮긴다": "움직임 줄이기 설정이어도 부드럽게 넘긴다",
            "넘김 상태를 따로 가진다": "넘김 상태를 함께 쓴다",
            "다른 쪽 카드 줄은 그대로다": "다른 쪽 카드 줄도 함께 넘어간다",
            "스크롤 신호가 잠시 끊기면 끝난 것으로 본다": "넘김이 끝날 때까지 기다린다",
            "좌표가 목적 위치와 같은지로 판단하지 않는다": "좌표가 목적 위치와 같을 때만 끝난 것으로 본다",
            "스크롤하거나 카드 줄을 누르면(가로로 움직이지 않아도) 넘김의 목적 위치를 지운다": (
                "스크롤하면 넘김의 목적 위치를 지우고 카드 줄을 누르기만 하면 그대로 둔다"
            ),
            "부드러운 넘김은 그대로 이어진다": "부드러운 넘김도 바로 멈춘다",
            "흐림은 지금 위치를 따른다.\n- 넘기는": "흐림은 목적 위치를 따른다.\n- 넘기는",
        }
        cases = {f"뜻 바꿈 {before[:16]}": self.replaced(before, after) for before, after in flips.items()}
        cases["새 줄 대신 옛 넘김 줄"] = self.replaced(f"{QUICKLINK_BUTTON_LINE}\n", f"{old}\n")
        cases["새 줄 옆 옛 넘김 줄"] = self.replaced(f"{QUICKLINK_BUTTON_LINE}\n", f"{old}\n\n{QUICKLINK_BUTTON_LINE}\n")
        cases["다른 절에 옛 넘김 줄"] = self.replaced(
            "## 시연 화면 검증 기록 (2026-11-14)\n", f"## 시연 화면 검증 기록 (2026-11-14)\n\n{old}\n"
        )
        # 멈출 자리 줄을 버튼 줄에서 떼어 같은 절의 다른 항목 아래로 옮긴다.
        detached = self.replaced(f"{QUICKLINK_SNAP_LINE}\n", "")
        tail = f"{QUICKLINK_RULE_LINES[-1]}\n"
        cases["멈출 자리 줄을 떼어 냄"] = detached.replace(tail, f"{tail}\n{QUICKLINK_SNAP_LINE}\n", 1)
        self.assert_quicklink_fail(cases)

    def test_quicklink_heading_missing_or_moved_fails(self):
        start = self.notes.index(f"{QUICKLINK_HEADING}\n")
        end = self.notes.index("\n### ", start + 1)
        section = self.notes[start : end + 1]
        removed = self.replaced(section, "")
        self.assert_quicklink_fail(
            {
                "제목 삭제": self.replaced(f"{QUICKLINK_HEADING}\n", ""),
                "제목 바뀜": self.replaced(f"{QUICKLINK_HEADING}\n", "### 캐러셀\n"),
                "제목 중복": self.replaced(f"{QUICKLINK_HEADING}\n", f"{QUICKLINK_HEADING}\n\n{QUICKLINK_HEADING}\n"),
                "제목 주석": self.replaced(f"{QUICKLINK_HEADING}\n", f"<!-- {QUICKLINK_HEADING} -->\n"),
                "제목 네 칸 들여씀": self.replaced(f"{QUICKLINK_HEADING}\n", f"    {QUICKLINK_HEADING}\n"),
                "상위 제목 바뀜": self.replaced(f"{QUICKLINK_PARENT_HEADING}\n", "## 퀵링크\n"),
                "다른 상위 절 끼움": self.replaced(f"{QUICKLINK_HEADING}\n", f"## 다른 절\n\n{QUICKLINK_HEADING}\n"),
                "절 통째 주석": self.replaced(section, f"<!--\n{section}-->\n"),
                "절 통째 코드 블록": self.replaced(section, f"```text\n{section}```\n"),
                "문서 끝으로 이동": f"{removed.rstrip()}\n\n{section}",
            }
        )


if __name__ == "__main__":
    unittest.main()

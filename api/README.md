# api — 서버와 웹 화면

이 폴더에는 아이오의 서버와 웹 화면이 들어 있습니다.
서버는 질문을 받아 규정에서 조문을 찾고, 인공지능(AI)이 쓴 답과 근거 조문을 돌려줍니다.

서비스 소개와 처음 실행하는 방법은 [맨 앞 안내](../README.md)에 있습니다. 조문을 찾는 코드는 [`core/`](../core/README.md)에 있습니다.

---

## 폴더와 파일

| 위치 | 하는 일 |
|---|---|
| `serve.py` | 서버의 시작점. 운영 서버도 이 파일로 켭니다. |
| `local_serve.py` | 자기 컴퓨터에 있는 규정 파일로 서버를 켤 때 쓰는 시작점 |
| `regulation_app.py` | 규정을 읽어 검색에 연결하고 서버를 조립하는 코드 |
| `demo_regulation.py` | 연습용으로 지어낸 「가상 구름 도서관 규정」 |
| `app/main.py` | 서버 본체. 주소마다 담당 함수를 연결합니다. |
| `app/api/v1/` | 주소별로 요청을 받는 코드 |
| `app/services/` | 실제 일을 하는 코드. 조문 고르기, AI 부르기, 졸업 요건 진단, 공지와 식단 읽기, 사진 읽기 등 |
| `app/schemas/` | 요청과 응답에 어떤 값이 들어가는지 정한 틀 |
| `app/chat_web/` | 웹 화면. 자세한 설명은 [`web/README.md`](../web/README.md)에 있습니다. |
| `scripts/` | 사람이 직접 실행하는 도구 |
| `tests/` | 검사. 화면 검사는 `tests/web/`에 있습니다. |
| `docs/` | 요청 형식, AI 지시, 졸업 기준, 배포 방법을 적은 문서 |

`app/agents`, `app/clients`, `app/core`, `app/models`, `configs`는 비어 있습니다. 처음 계획할 때 만들어 둔 자리이고, 지금 코드는 쓰지 않습니다.

---

## 질문 하나가 지나가는 길

1. 화면이 질문을 보냅니다. 이어 묻는 질문이면 앞에서 한 질문 세 개까지 함께 보냅니다.
2. 이어 묻는 질문은 AI가 온전한 한 문장으로 고쳐 씁니다. 「휴학 더 연장할 수 있어?」처럼 바로 앞 질문에 없는 제도와 궁금한 것을 스스로 밝힌 질문은 고치지 않고 그대로 씁니다. 영어, 중국어, 힌디어 질문은 AI가 한국어 검색어로 바꿉니다. 계절학기, 비교과 마일리지, 지도교수 상담, 유학생이 들을 과목을 물었는데 검색어에서 그 말이 빠지면 서버가 되살립니다.
   힌디어로 답할 때는 5번에서 답을 쓰는 AI에게도 그 검색어를 함께 보냅니다. 무엇을 물었는지 헷갈리지 않게 하려는 것입니다.
3. `core`가 질문과 낱말이 많이 겹치는 조문을 순위대로 돌려줍니다. 대학원이나 계절학기를 물으면 그쪽 조문의 순위를 올리고, 묻지 않으면 낮춥니다.
   학생의 말과 규정의 이름이 다른 일은 답이 적힌 조의 제목을 붙여 찾습니다. 「졸업하려면 뭐 해야 돼?」는 「졸업요건」으로, 「졸업 미루고 싶어」는 「학사학위취득유예」로 찾습니다.
4. 서버가 질문의 핵심 낱말이 든 조문만 다섯 개까지 남깁니다. 조문 글의 합이 3,000자를 넘으면 순위가 낮은 것부터 뺍니다.
   계절학기를 물어서 다섯 개가 모두 계절수업의 조문이면, 마지막 하나는 다른 절의 조문으로 바꿉니다. 답이 다른 절에 있을 때도 있기 때문입니다.
5. AI가 그 조문만 보고 답을 씁니다. 되는지를 물었는데 조문이 「부득이한 사유」처럼 넓게만 적었으면, 짐작하지 말고 조문의 조건을 쓰게 합니다. 서버는 답을 쓰는 대로 화면에 조금씩 보냅니다.
   성적 등급을 적고 재수강을 물었으면, 그 등급이 재수강 조건에 드는지 서버가 먼저 견주어 AI에게 알려 줍니다. AI가 등급의 높낮이를 자주 헷갈리기 때문입니다.
   학교를 다닐 수 있는 햇수처럼 셈이 필요한 것은 서버가 조문의 숫자로 셈해서 AI에게 함께 알려 줍니다.
   AI가 자주 잘못 읽는 조문(전공과 교양의 학점, 복수전공 지원자를 뽑는 법)에는 읽는 법을 한 줄 붙여 보냅니다.
   글만 읽어서는 어느 장, 어느 절의 조문인지 알 수 없을 때는 그 이름도 함께 보냅니다. 계절수업의 「수강신청 및 변경」 조문이 그렇습니다.
   규정의 말이 학생의 말과 다르면 뜻을 풀어 AI에게 알려 줍니다. 과목을 빼는 일을 규정은 「수강신청 변경」이라고 적고, 「재적생」이라는 말에는 휴학생도 들어갑니다. 휴학생이 계절학기를 물으면 AI가 읽을 조문의 그 낱말 옆에도 적어 줍니다.
6. 근거 조문은 4번에서 고른 것을 그대로 보냅니다. AI가 적은 글에서 뽑지 않습니다.

이렇게 되지 않을 때는 다음과 같이 답합니다.

| 상황 | 답 |
|---|---|
| 로그인한 학생이 자기 기록을 물음 (「나 졸업할 수 있을까?」) | 서버가 학점과 성적을 세어 직접 답합니다. 조문을 찾거나 AI를 부르지 않습니다. |
| 맞는 조문이 없음 | AI가 규정 내용은 답하지 않고, 어떻게 물으면 좋을지 안내합니다. |
| AI가 조문에서 답을 찾지 못함 | 담당 부서에 물어보라는 안내를 보내고, 근거 조문을 붙이지 않습니다. 되는지를 물었는데 답이 「적혀 있지 않습니다」뿐일 때도 같습니다. |
| AI가 꺼져 있거나 너무 늦음 | 찾은 조문을 그대로 보여 주고 「AI 답변을 만들지 못해 근거 조문만 보여 드려요」라고 적습니다. |
| AI를 연결하지 않고 켠 서버 | 순위가 가장 높은 조문 하나를 그대로 보여 줍니다. 이때는 조문을 고르는 기준이 더 엄격합니다. |

조문을 고르는 기준과 AI에게 주는 지시는 [`docs/PROMPTING.md`](docs/PROMPTING.md)의 「근거 판정」 장부터 적혀 있습니다.
AI가 쓴 문장을 조문과 다시 대조하는 단계는 아직 없습니다.

---

## 주소 목록

모든 주소는 `/api/v1`로 시작합니다. 주고받는 값은 [`docs/API_SPEC.md`](docs/API_SPEC.md)에 있습니다.

| 주소 | 하는 일 |
|---|---|
| `GET /health` | 서버가 켜져 있는지, 검색할 조각이 몇 개인지 알려 줍니다. |
| `POST /chat` | 질문을 받아 완성된 답 하나를 돌려줍니다. |
| `POST /chat/stream` | 같은 답을 쓰는 대로 조금씩 보냅니다. 웹 화면이 쓰는 주소입니다. |
| `POST /notices/related` | 질문과 제목이 맞는 학교 공지를 세 건까지 돌려줍니다. |
| `POST /photo-input` | 사진 한 장에서 글자와 QR(정사각형 바코드)을 읽습니다. `/poster-lookup`도 같은 일을 합니다. |
| `POST /photo-question` | 사진에서 읽은 글자로 행사, 장소, 규정을 찾습니다. |
| `GET /demo-students`, `POST /demo-login` | 지어낸 학생 일곱 명의 목록과 시연 계정 로그인 |
| `GET /graduation-demo` | 지어낸 학생의 졸업 요건 진단과 비교과 추천 |
| `GET /student-record` | 지어낸 학생의 학기별 성적, 부족한 졸업 요건, 학사경고 |
| `GET /question-picks` | 지금 물어볼 만한 질문. 지어낸 학생의 기록을 보고 서버의 규칙이 고릅니다. AI를 부르지 않습니다. |
| `GET /activity-kinds` | 비교과의 갈래(목적 일곱, 분야 열)마다 담당 부서나 학과와 관련 공지. 학생이 무엇을 골랐는지는 받지 않습니다. |
| `GET /academic-calendar/{year}/{term}` | 학사 일정 |
| `GET /campus-guide` | 캠퍼스 안내의 장소 목록 |
| `GET /campus-map`, `GET /campus-map/notices`, `GET /campus-map/menus` | 지도의 건물에 올릴 장소, 공지, 식단 |
| `POST /handwriting` | 손글씨 그림을 글자로 옮깁니다. 앱이 쓰고, 웹 화면은 쓰지 않습니다. |

웹 화면은 맨 앞 주소(`/`)에서 열립니다. 화면에 필요한 파일은 `/chat-assets/`로 시작하는 주소에서 받습니다.

---

## 켤 때 정하는 값

서버를 켜기 전에 컴퓨터에 적어 두는 값(환경 변수)입니다. 아무것도 적지 않으면 지어낸 규정으로, AI 없이 켜집니다.

| 이름 | 정하는 것 |
|---|---|
| `KUMOH_REGULATION_MANIFEST_PATH` | 어떤 규정을 찾아볼지. 규정 목록 파일의 위치를 적습니다. |
| `AI_BASE_URL`, `AI_API_KEY`, `AI_MODEL` | 어떤 AI를 쓸지. 셋을 모두 적어야 AI가 켜집니다. |
| `CORS_ALLOW_ORIGINS` | 다른 주소에서 온 화면 가운데 어떤 것을 받아 줄지. 적지 않아도 앱은 받아 줍니다. |

실제 값은 저장소에 적지 않습니다. 값을 정하는 방법은 [`docs/RENDER_DEPLOY.md`](docs/RENDER_DEPLOY.md)에 있습니다.

---

## 내 컴퓨터에서 규정 파일 한 건으로 실행하기

기본 실행은 지어낸 규정만 찾습니다. 자기 컴퓨터에 있는 규정 파일 한 건으로 켜려면 `api/local_serve.py`의
`create_local_app`을 씁니다. 도서관 사서에게 책 한 권과 그 책의 안내 카드를 함께 건네는 것과 같습니다.
책은 규정 파일이고, 카드는 문서명, 시행일, 공식 링크입니다.

값은 환경 변수 네 개로 적습니다. 하나라도 없거나 틀리면 서버가 켜지지 않습니다. 이때 오류 문구에는 이름과
이유만 나옵니다.

| 환경 변수 | 넣는 값 | 검사 |
|---|---|---|
| `KUMOH_REGULATION_PATH` | 규정 텍스트 파일의 위치 | 읽을 수 있고, 글자를 UTF-8(Unicode Transformation Format, 8-bit) 방식으로 저장한 파일 |
| `KUMOH_REGULATION_TITLE` | 근거에 표시할 문서명 | 공백뿐이면 거부 |
| `KUMOH_REGULATION_EFFECTIVE_DATE` | 시행일 | `YYYY-MM-DD` 모양이고 달력에 있는 날 |
| `KUMOH_REGULATION_SOURCE_URL` | 공식 링크 | `https`로 시작하고 브라우저가 열 수 있는 주소. 아이디, 비밀번호, 공백, 제어 문자가 있으면 거부 |

저장소 맨 위 폴더에서 PowerShell로 실행하는 예시입니다. 값은 모두 지어낸 것입니다.

```powershell
$env:KUMOH_REGULATION_PATH = "api/tests/fixtures/fictional_regulation.txt"
$env:KUMOH_REGULATION_TITLE = "가상 솔바람 온실 규정"
$env:KUMOH_REGULATION_EFFECTIVE_DATE = "2099-03-04"
$env:KUMOH_REGULATION_SOURCE_URL = "https://example.invalid/regulations/greenhouse"
python -m uvicorn api.local_serve:create_local_app --factory
```

`--factory`는 서버를 켜는 프로그램(uvicorn)에게 `create_local_app()`을 불러 서버를 만들라고 알리는 표시입니다.

지켜야 할 점:

- **실제 규정 원문은 저장소 밖에 둡니다.** 저장소 안에 복사하지 않고, 커밋하지 않고, 이슈나 PR(코드를 합쳐 달라는 요청)에 붙이지 않습니다.
  저장소에는 `api/tests/fixtures/fictional_regulation.txt`처럼 지어낸 파일만 둡니다.
- 서버는 공식 링크를 열어 보지 않고 모양만 검사합니다. 그 링크가 학교의 공식 자료인지는 적는 사람이 확인합니다.
- 파일의 줄바꿈과 맨 앞 표식(BOM, Byte Order Mark)은 바꾸지 않고 읽습니다. 조문을 나눌 때와 보여 줄 때 같은
  글을 써야 글자 위치가 맞기 때문입니다.
- 조문(`제1조(제목)` 모양의 줄)을 하나도 찾지 못하면 서버가 켜지지 않습니다.
- 이 방법으로 켜면 AI 없이 조문만 보여 줍니다. AI까지 쓰려면 아래 목록 파일을 만들고 `api.serve:app`으로 켭니다.

확인 명령:

```powershell
python -B -m unittest api.tests.test_local_serve -v
```

---

## 내 컴퓨터에서 규정 파일 여러 건으로 실행하기

규정이 여러 건이면 목록 파일 하나를 만듭니다. 도서관에 책이 여러 권 들어와도 찾아보기 카드함은 하나인 것과
같습니다. 카드마다 어느 책인지 적혀 있어서, 같은 `제1조`가 여러 규정에 있어도 맞는 문서의 이름, 시행일, 링크가
붙습니다.

목록 파일은 중괄호와 따옴표로 값을 적는 텍스트 형식(JSON, JavaScript Object Notation)입니다.
아래 값은 모두 지어낸 것입니다.

```json
{
  "documents": [
    {
      "path": "fictional_manifest_first.txt",
      "document_title": "가상 달무리 천문대 규정",
      "effective_date": "2099-03-04",
      "source_url": "https://example.invalid/regulations/observatory"
    },
    {
      "path": "fictional_manifest_second.txt",
      "document_title": "가상 은여울 목공방 규정",
      "effective_date": "2098-11-20",
      "source_url": "https://example.invalid/regulations/woodshop"
    }
  ]
}
```

| 필드 | 넣는 값 | 검사 |
|---|---|---|
| `path` | 규정 텍스트 파일의 위치. 짧게 적으면 목록 파일이 있는 폴더에서 찾습니다. | 읽을 수 있고 UTF-8로 저장한 파일 |
| `document_title` | 근거에 표시할 문서명 | 공백뿐이면 거부 |
| `effective_date` | 시행일 | `YYYY-MM-DD` 모양이고 달력에 있는 날 |
| `source_url` | 공식 링크 | 한 건 실행의 `KUMOH_REGULATION_SOURCE_URL`과 같은 검사 |

목록을 적는 규칙:

- 목록 파일도 UTF-8로 저장합니다. 윈도우 편집기가 맨 앞에 붙이는 표식(BOM)은 목록 파일에서만 떼고 읽습니다.
  규정 파일의 표식과 줄바꿈은 한 건 실행과 같이 그대로 둡니다.
- 맨 바깥에는 `documents` 하나만 둡니다. `documents`에는 규정이 한 건 이상 있어야 합니다.
- 규정마다 위의 네 필드를 모두 따옴표 안에 적습니다. 모르는 필드나 두 번 적은 필드가 있으면 거부합니다.
  필드 이름을 잘못 적은 것을 바로 알 수 있게 하려는 것입니다.
- `\ud800`처럼 UTF-8로 적을 수 없는 글자가 든 값은 거부합니다. 그대로 두면 답을 내보낼 때 실패합니다.
- 윈도우에서 `D:파일이름`처럼 드라이브 글자 뒤에 폴더 구분이 없는 `path`는 거부합니다. 지금 어느 폴더에 있느냐에
  따라 다른 파일을 가리키기 때문입니다. `D:/폴더/파일이름`처럼 적습니다.
- 윈도우에서 `/파일이름`처럼 드라이브 글자 없이 맨 위 폴더에서 시작하는 `path`도 거부합니다. 목록이 있는 폴더를
  벗어나 그 드라이브의 맨 위 폴더를 읽게 되기 때문입니다.
- 규정은 목록에 적은 순서대로 읽습니다.

환경 변수는 `KUMOH_REGULATION_MANIFEST_PATH` 하나입니다. 저장소 맨 위 폴더에서 PowerShell로 실행하는 예시입니다.

```powershell
$env:KUMOH_REGULATION_MANIFEST_PATH = "api/tests/fixtures/fictional_manifest.json"
python -m uvicorn api.serve:app --host 127.0.0.1 --port 8000
```

운영 서버도 같은 방식으로 켭니다. AI 값 세 개를 함께 적으면 AI가 답을 씁니다.
`python -m uvicorn api.local_serve:create_local_manifest_app --factory`로 켜면 같은 목록으로 AI 없이 켜집니다.

규정 하나라도 틀리거나 파일 하나라도 읽지 못하면 서버가 켜지지 않습니다. 오류 문구는
`documents[1].effective_date: 달력에 없는 날짜입니다.`처럼 0부터 센 순서, 필드 이름, 이유만 담습니다.
파일 위치, 적은 값, 규정 내용은 나오지 않습니다. 조문을 하나도 찾지 못한 규정이 있을 때도
`documents[1]: 검색할 조각을 찾지 못했습니다.`라고 알리고 멈춥니다.

한 건 실행의 지켜야 할 점은 여기서도 같습니다. 실제 규정 원문과 그 위치를 적은 목록 파일은 저장소 밖에 둡니다.

확인 명령:

```powershell
python -B -m unittest api.tests.test_local_manifest -v
```

---

## 직접 실행하는 도구

저장소 맨 위 폴더에서 실행합니다.

| 명령 | 하는 일 |
|---|---|
| `python -B api/scripts/prepare_brand_assets.py` | 로고, 캐릭터, 배경 사진을 화면에 쓸 수 있게 준비합니다. |
| `python -B api/scripts/prepare_poster_ocr.py` | 사진 속 글자를 읽는 데 필요한 파일을 내려받습니다. 없으면 QR만 읽습니다. |
| `python -B api/scripts/eval_retrieval.py` | 정해 둔 질문마다 맞는 조문을 찾는지 셉니다. 실제 규정 목록이 있어야 돌아가고, 없으면 건너뜁니다. |
| `python -B api/scripts/publish_campus_notices.py` | 학교 공지 제목 목록과 식단을 읽어 `notice-data` 브랜치에 올립니다. 운영자가 준비한 컴퓨터에서만 씁니다. |
| `python -B api/scripts/check_regulations.py` | 학교 규정집에 새 개정본이 올라왔는지 확인해 알려 줍니다. 규정 파일은 내려받지 않습니다. 운영자가 준비한 컴퓨터에서만 씁니다. |

마지막 두 도구를 준비하는 방법은 [`docs/RENDER_DEPLOY.md`](docs/RENDER_DEPLOY.md)의 「학교 공지 목록 올리기」와 「규정집에 새 개정본이 올라왔는지 확인하기」에 있습니다.

---

## 검사하기

```powershell
python -B -m unittest discover -s api/tests
node --test "api/tests/web/*.test.mjs"
```

첫 줄은 서버 검사이고 몇 분 걸립니다. 둘째 줄은 화면 검사이고, 자바스크립트를 실행하는 프로그램인 Node.js가 필요합니다.
서버 검사는 서버를 켜지 않고 앱을 함수처럼 바로 불러서 확인합니다.

---

## 자료를 다루는 방법

- 서버는 질문, 답, 사진을 파일에 저장하거나 기록에 남기지 않습니다. 지난 대화는 학생의 브라우저에만 있습니다.
- 학교의 학적 시스템과 연결하지 않습니다. 졸업 요건 진단과 성적은 코드에 적어 둔 지어낸 학생만 씁니다.
- 학생의 기록은 AI가 돌아가는 컴퓨터로 보내지 않습니다. 자기 기록을 묻는 질문은 서버가 직접 답합니다.
- 질문은 AI가 돌아가는 컴퓨터로 보냅니다. 화면은 학번 모양의 번호가 든 앞 질문을 함께 보내지 않습니다.
- 저장소에 넣으면 안 되는 자료는 [`docs/DATA_POLICY.md`](../docs/DATA_POLICY.md)에 있습니다.

## 처음 설계와 다른 점

아래 내용은 만들기 전에 적은 계획이고, 지금 코드에는 없습니다.

- [`docs/AGENT_DESIGN.md`](docs/AGENT_DESIGN.md) — AI가 스스로 검색을 되풀이하고 학적 시스템을 조회하는 기능
- [`docs/PROMPTING.md`](docs/PROMPTING.md)의 「근거 판정」 앞부분과 「sLLM 전환 시 주의」, 「버전 관리」 장 — AI가 쓴 문장을 조문과 다시 대조하는 단계, AI에게 주는 지시를 파일로 따로 두는 방법
- [`docs/API_SPEC.md`](docs/API_SPEC.md)의 `/feedback` — 답에 대한 의견을 받는 주소

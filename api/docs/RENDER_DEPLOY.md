# Render에 가상 규정 검색 앱 배포하기

Render는 웹 서버를 인터넷에 공개하는 서비스다. 앱을 시작할 때 가상 구름 도서관 규정을 검색할 수 있게 준비한다.

Render 대시보드에서 **New → Blueprint**를 고르고 `namelesspark/kumoh-academic-rag`의 `main` 브랜치를 연결한다. Blueprint는 저장소의 `render.yaml`에서 서비스 설정을 읽는다. 플랜과 비용을 확인한 뒤 생성한다.

| 설정 | 값 |
| --- | --- |
| Runtime | Python 3.12.7 |
| Root Directory | 빈칸 (저장소 루트) |
| Build Command | `pip install -r api/requirements.txt && python -B api/scripts/prepare_poster_ocr.py` |
| Start Command | `python -m uvicorn api.serve:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health Check Path | `/api/v1/health` |

표의 Build Command는 `render.yaml`에 적힌 첫 줄이다. 바로 다음 들여쓴 줄의 이미지 준비 명령까지 이어서 실행한다. YAML은 이 두 줄을 공백 하나로 이어 붙인다. 수동으로 Web Service를 설정할 때는 아래 전체 명령을 Build Command에 넣는다.

```sh
pip install -r api/requirements.txt && python -B api/scripts/prepare_poster_ocr.py && python -B api/scripts/prepare_brand_assets.py
```

나머지 설정은 표와 같은 값을 입력한다. 저장소 루트에서 시작해야 `api/`의 웹 앱과 `core/`의 검색 모듈을 함께 불러올 수 있다. [Render 서비스 루트 설정](https://render.com/docs/monorepo-support#setting-a-root-directory)

배포 로그에서 서버 시작을 확인한 뒤 PowerShell에서 아래 명령을 실행한다. `$renderUrl`에는 대시보드에 표시된 서비스 주소를 넣는다.

```powershell
$renderUrl = "https://<서비스이름>.onrender.com"
Invoke-RestMethod "$renderUrl/api/v1/health"

foreach ($question in "달빛열람증을 누가 내주나요", "가상의 날씨", "얼룩말 풍금") {
    $body = @{ message = $question } | ConvertTo-Json
    Invoke-RestMethod "$renderUrl/api/v1/chat" -Method Post `
        -ContentType "application/json; charset=utf-8" `
        -Body ([Text.Encoding]::UTF8.GetBytes($body)) |
        ConvertTo-Json -Depth 5
}
```

상태 응답에서 `status=ok`, `index_loaded=true`, `chunk_count=9`를 확인한다. 채팅 응답은 질문마다 아래와 같아야 한다.

| 질문 | `answered` | `citations` |
| --- | --- | --- |
| `달빛열람증을 누가 내주나요` | `true` | 제3조(달빛 열람) 원문 인용 한 건 |
| `가상의 날씨` | `false` | 빈 목록 |
| `얼룩말 풍금` | `false` | 빈 목록 |

- **`가상의 날씨`** — `가상의`는 데모의 조각 아홉 개 모두에 있는 낱말이고 `날씨`는 어디에도 없다. 모든 조각에 공통인 낱말만 겹치는 질문은 근거가 될 수 없으므로 답변을 보류한다. 여기서 인용이 나오면 배포된 코드가 그 수정보다 오래된 것이다.
- **`얼룩말 풍금`** — 어느 조각과도 낱말이 겹치지 않는 질문이다.
- **데모 인용의 `source_url`** — 가상 규정에는 공식 주소가 없어 `null`이다. 그래서 채팅 화면의 인용 카드에 `공식 원문 보기` 링크가 없다.

[Render의 FastAPI 배포 가이드](https://render.com/docs/deploy-fastapi) · [HTTP 상태 확인 설정](https://render.com/docs/health-checks)

## 현수막 글자 인식 준비

두 서비스는 서버 프로세스를 한 개씩 띄운다. 사진 요청은 본문을 읽기 전부터 판독을 마칠 때까지 한 건씩 처리한다. 채팅과 상태 확인은 사진 처리를 기다리지 않는다.

Render의 두 서비스는 패키지를 설치한 뒤 한글과 영어 글자 인식 모델을 준비한다. 스크립트는 파일 지문(SHA-256)이 일치하는 모델을 재사용한다. 새로 받은 파일은 지문이 맞을 때만 `api/.poster-ocr/`에 넣는다. 지문이 다르면 빌드가 실패해 이전 배포가 계속 응답한다. [Render 배포 순서](https://render.com/docs/deploys#sequence-of-events)

로컬에서도 모델을 준비하려면 저장소 루트에서 `python -B api/scripts/prepare_poster_ocr.py`를 실행한다. 모델이 없어도 서버가 시작하고 QR(정사각형 바코드)을 읽는다. 글자가 필요한 사진은 `text_reader_unavailable`과 함께 확인 필요로 응답한다.

| 구성 요소 | 버전과 라이선스 |
| --- | --- |
| 사진 파일 열기 | Pillow 12.2.0 · [MIT-CMU](https://github.com/python-pillow/Pillow/blob/12.2.0/LICENSE) |
| QR 읽기 | zxing-cpp 3.1.1 · [Apache-2.0](https://github.com/zxing-cpp/zxing-cpp/blob/v3.1.1/LICENSE) |
| 글자 인식 | tesserocr 2.12.0 · [MIT](https://github.com/sirfz/tesserocr/blob/v2.12.0/LICENSE) |
| 한글·영어 모델 | tessdata_fast 4.1.0 · [Apache-2.0](https://github.com/tesseract-ocr/tessdata_fast/blob/65727574dfcd264acbb0c3e07860e4e9e9b22185/LICENSE) |

모델 출처는 [tessdata_fast 커밋 `65727574dfcd264acbb0c3e07860e4e9e9b22185`](https://github.com/tesseract-ocr/tessdata_fast/tree/65727574dfcd264acbb0c3e07860e4e9e9b22185)이다. 스크립트가 확인하는 파일 지문은 아래와 같다.

| 모델 | SHA-256 |
| --- | --- |
| `kor.traineddata` | `6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2` |
| `eng.traineddata` | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` |

## 공식 로고와 테크모 준비

두 서비스의 빌드 명령은 사진 판독 모델 준비가 성공한 뒤 `python -B api/scripts/prepare_brand_assets.py`를 실행한다. 기존 사진 판독 준비의 실패 처리는 유지한다. 테크모 동작 시트·공식 로고·캠퍼스 사진은 저장소에 보관한 그림의 지문과 크기를 확인해 쓰고, 제목 글꼴은 내려받아 지문과 크기를 확인한다. 한 그림을 준비하지 못해도 빌드는 성공하며, 파일이 없으면 서버가 404로 답해 화면의 그림 자리만 빈다. 서버 실행 중에는 내려받지 않는다. 원본 주소와 처리 기준은 [공식 그림 준비 안내](BRAND_ASSETS.md)에 적었음.

같은 명령이 로그인·메인 화면의 캠퍼스 배경 사진 네 장(`campus-aerial.jpg`, `campus-hill.jpg`, `campus-gate.jpg`, `campus-field.jpg`)도 준비한다. 사진은 바이트 수·지문·JPEG 형식·1920×280 크기가 모두 맞을 때만 다시 압축하지 않고 저장한다. 한 장을 준비하지 못해도 빌드는 성공한다. 그 사진은 서버가 404로 답하고 화면은 남색 바탕으로 동작한다. 빌드 로그에는 사진마다 `campus-aerial.jpg: 준비 완료`나 `준비 실패 (사유)` 한 줄이 남는다.

로그인 화면의 제목 글자 그림 `title-lettering.png`도 이때 만든다. 글꼴 Gugi(중국어 그림은 ZCOOL KuaiLe도)를 고정한 커밋 주소에서 받아 지문을 확인하고 글자를 그림으로 그린다. 글꼴 파일은 저장하지 않는다. 그림을 만들지 못해도 빌드는 성공하고, 화면은 같은 글귀를 기본 글꼴 제목으로 보여 준다.

## 시연 계정 로그인 확인

로그인 화면은 `POST /api/v1/demo-login`을 부른다. 서버를 화면보다 먼저 올리거나 둘을 함께 올린다. 화면만 먼저 올리면 로그인 요청이 404로 막힌다.

배포 뒤 PowerShell에서 아래 명령으로 확인한다. 계정은 화면이 채워 주는 공개 시연 값이고 실제 학생과 관계가 없다. 값 목록과 응답 형식은 [API 명세](API_SPEC.md)에 적었음.

```powershell
$login = @{ student_number = "20990002"; password = "demo-d02-pass" } | ConvertTo-Json
Invoke-RestMethod "$renderUrl/api/v1/demo-login" -Method Post `
    -ContentType "application/json; charset=utf-8" `
    -Body ([Text.Encoding]::UTF8.GetBytes($login)) |
    ConvertTo-Json -Depth 3
```

응답의 `student.id`가 `demo-d02`인지 본다. 비밀번호를 한 글자 바꾸면 `Invoke-RestMethod`가 401 오류를 내야 한다. 서버는 로그인 상태를 저장하지 않으므로 다시 배포해도 지울 것이 없다.

학적 기록과 기록으로 하는 답은 아래 두 명령으로 확인한다. 둘 다 AI를 부르지 않는다(묻는 말이 짧고 분명해서다).

```powershell
(Invoke-RestMethod "$renderUrl/api/v1/student-record?student_id=demo-d08").warning |
    Select-Object status, total, consecutive

$question = @{ message = "나 졸업학점 얼마나 남았어?"; use_academic_data = $true; student_id = "demo-d02" } | ConvertTo-Json
$answer = Invoke-RestMethod "$renderUrl/api/v1/chat" -Method Post `
    -ContentType "application/json; charset=utf-8" `
    -Body ([Text.Encoding]::UTF8.GetBytes($question))
$answer | Select-Object answered, personalized, @{ Name = "topic"; Expression = { $_.record.topic } }
```

첫 명령은 `current`, `2`, `2`를, 둘째 명령은 `True`, `True`, `credits`를 보여야 한다.

## 규정 목록 설정 (선택)

서비스에 환경 변수 `KUMOH_REGULATION_MANIFEST_PATH`를 넣으면 가상 데모 대신 그 목록 파일의 규정들을 검색한다. 환경 변수는 서버를 시작할 때 바깥에서 건네는 이름표 달린 값이다. 식당 문 앞의 메뉴판 거치대와 같다. 메뉴판을 꽂지 않으면 견본 메뉴를 보여 주고, 찢어진 메뉴판을 꽂으면 견본으로 얼버무리지 않고 문을 열지 않는다.

| 서비스의 상태 | 서버를 시작할 때 일어나는 일 |
| --- | --- |
| 이 이름이 없음 | 가상 구름 도서관 데모를 띄운다. 위의 확인 절차 그대로다. |
| 이 이름이 있고 목록이 올바름 | 목록에 적힌 규정 전부를 한 번에 검색한다. |
| 이 이름이 있고 값이 비었거나 공백뿐임 | 서버가 뜨지 않는다. 데모로 넘어가지 않는다. |
| 목록이나 규정 파일 하나라도 틀림 | 서버가 뜨지 않는다. 일부 문서만으로 뜨지 않는다. |

- **넣는 곳** — 필요한 서비스의 대시보드 **Environment**에만 넣는다. `render.yaml`에는 이 이름을 적지 않는다. 이름만 있고 값이 비면 두 서비스가 모두 뜨지 않기 때문이다.
- **목록 파일의 위치** — 상대 경로로 적으면 서버를 시작한 폴더(저장소 루트)에서 찾는다.
- **목록 안의 `path`** — 상대 경로로 적으면 목록 파일이 있는 폴더에서 찾는다. 시작 폴더와 무관하다.
- **목록의 모양** — 필드와 검사 규칙은 `api/README.md`의 목록 파일 설명과 같다.

### 가상 목록으로 확인하기

저장소에 있는 가상 목록으로 먼저 확인한다. 대시보드에 아래 값을 넣고 다시 배포한다.

| 이름 | 값 |
| --- | --- |
| `KUMOH_REGULATION_MANIFEST_PATH` | `api/tests/fixtures/fictional_manifest.json` |

```powershell
Invoke-RestMethod "$renderUrl/api/v1/health"
```

상태 응답에서 `status=ok`, `index_loaded=true`, `chunk_count=3`을 확인한다. 가상 달무리 천문대 규정의 두 조각과 가상 은여울 목공방 규정의 한 조각을 더한 수다. 채팅 화면의 예시 질문은 가상 구름 도서관 질문이라 이 설정에서는 답이 나오지 않는다. 아래 질문을 직접 입력한다.

| 질문 | 문서명 | 인용 조문 | 시행일 | `source_url` |
| --- | --- | --- | --- | --- |
| `제1조 망원경` | 가상 달무리 천문대 규정 | 제1조(망원경 예약) | 2099-03-04 | `https://example.invalid/regulations/observatory` |
| `제1조 대패` | 가상 은여울 목공방 규정 | 제1조(대패 사용) | 2098-11-20 | `https://example.invalid/regulations/woodshop` |

두 질문 모두 `answered=true`와 표에 적힌 조문의 원문 인용 한 건을 돌려준다. 인용의 문서명·시행일·`source_url`은 목록 파일에 적은 글자 그대로다. `가상의 날씨`는 이 설정에서도 `answered=false`와 빈 인용 목록을 돌려준다.

### 브라우저에서 출처 링크 확인하기

채팅 화면은 인용의 `source_url`이 안전한 HTTPS 주소일 때만 인용 카드에 `공식 원문 보기` 링크를 붙인다. 가상 데모에는 주소가 없어 링크를 볼 수 없으므로, 주소가 적힌 가상 목록을 자기 컴퓨터에서 띄워 확인한다. 저장소 루트에서 PowerShell로 실행한다.

```powershell
$env:KUMOH_REGULATION_MANIFEST_PATH = "api/tests/fixtures/fictional_manifest.json"
python -m uvicorn api.serve:app --host 127.0.0.1 --port 8000
```

브라우저에서 `http://127.0.0.1:8000/`을 열고 위 표의 `제1조 망원경`을 보낸 뒤 차례로 본다.

1. **링크 표시** — 인용 카드에 `공식 원문 보기` 링크가 하나 보인다. 문서명·조문·시행일·인용문은 링크가 없을 때와 같다.
2. **Tab 초점** — Tab이나 Shift+Tab으로 옮겨 가면 초점이 링크에 닿고 초점 테두리가 보인다.
3. **Enter로 새 탭** — 초점이 링크에 있을 때 Enter를 누르면 새 탭이 열리고, 주소 표시줄의 글자가 표의 `source_url`과 같다. `example.invalid`는 일부러 없는 주소라 새 탭에는 연결 오류가 나온다. 그 오류는 정상이다.
4. **대화 보존** — 원래 탭으로 돌아오면 질문과 답변이 그대로 남아 있다.

확인을 마치면 서버를 Ctrl+C로 끄고 `Remove-Item Env:KUMOH_REGULATION_MANIFEST_PATH`로 설정을 지운다. `javascript:`나 `http://` 같은 위험한 주소는 서버가 시작할 때 막아 브라우저까지 오지 않는다. 화면이 그런 값을 받았을 때 링크를 만들지 않는지는 `api/tests/web/citation_link.test.mjs`가 확인한다.

실제 문서에 넣을 공식 주소는 `api/docs/OFFICIAL_SOURCES.md`에 적힌 것만 쓴다.

### 서버가 뜨지 않을 때

배포 로그의 마지막 오류 한 줄을 본다. 문구에는 설정 이름이나 항목 위치와 사유만 나온다. 입력한 경로와 규정 원문은 나오지 않는다. 항목 번호는 0부터 센다.

- `KUMOH_REGULATION_MANIFEST_PATH: 값이 비어 있습니다.` — 값을 채우거나 이름을 지운다.
- `KUMOH_REGULATION_MANIFEST_PATH: JSON으로 읽을 수 없습니다.` — 목록 파일의 괄호와 쉼표를 확인한다.
- `documents[1].path: 파일을 읽을 수 없습니다 (FileNotFoundError).` — 둘째 문서의 파일 위치를 확인한다.
- `documents[1]: 검색할 조각을 찾지 못했습니다.` — 둘째 문서에 `제1조` 같은 조문 줄이 있는지 확인한다.

### 저장소 밖 파일을 서비스에 두기

실제 규정은 저장소에 커밋하지 않는다. 운영 서비스는 규정 글과 목록 파일을 Render의
[비밀 파일(Secret Files)](https://render.com/docs/configure-environment-variables#secret-files)로 읽는다. 대시보드에 붙여
넣은 글을 Render가 서비스 안의 `/etc/secrets/<파일 이름>`에 파일로 놓아 주는 기능이다.

- 목록 파일도 비밀 파일로 둔다. `KUMOH_REGULATION_MANIFEST_PATH`에 `/etc/secrets/<목록 파일 이름>`을 넣는다.
- 규정 글은 목록 파일과 같은 폴더에 놓이므로 목록 안의 `path`에는 파일 이름만 적는다.
- 한 서비스에 넣은 비밀 파일을 모두 합쳐 1MB까지다. 규정 세 건의 글은 0.2MB쯤이다.

확인일 2026-12-28. 경로와 크기 제한은 바뀔 수 있으니 쓰기 전에 다시 본다.

### 규정을 새 개정본으로 바꾸기

1. 규정집에서 「전문」 파일을 받는다. 규정 글은 저장소 밖에 둔다.
2. 글만 뽑아 UTF-8 텍스트 파일로 만든다. 조문은 줄 맨 앞이 `제1조(제목)` 모양이어야 검색기가 읽는다. 첫 「부칙」부터 뒤는
   뺀다. 부칙마다 `제1조(시행일)`이 되풀이돼 검색을 흐린다.
3. 지금 쓰는 글과 조 단위로 견줘 무엇이 바뀌었는지 본다. 부칙의 시행일과 경과조치(어느 학년도 입학자부터인지)도 읽는다.
   `api/docs/GRADUATION_RULES.md`에 적은 기준이 바뀌었으면 코드와 검사를 같이 고친다. 누구부터 적용되는지 새로 정한 기준이 있거나
   숫자가 바뀌었으면 `api/app/services/applies_to.py`의 목록도 고친다. 이 목록이 답과 근거 카드의 「적용 대상」이 된다.
   조의 번호나 제목이 바뀌었거나 새 조가 생겼으면 `api/app/services/student_words.py`의 목록도 고친다. 학생이 쓰는 말로 조문을 찾게 하는 목록이다.
   휴학의 종류를 적은 번호가 바뀌었으면 `api/app/services/ai_chat.py`의 `_name_general_leave`가 조문에 적어 보내는 이름도 고친다.
   「졸업요건」, 「졸업학점」, 「수업연한」, 「재학연한」, 「졸업사정」, 「학사학위취득유예」, 「조기졸업」, 「후기졸업」, 「공학교육인증」, 「교육과정의 이수」, 「교양과목의 이수」, 「전공과목의 이수」, 「외국인의 교과이수」라는 조 제목이 바뀌었으면 `api/app/services/graduation_words.py`에도 새 제목을 적는다.
   복수전공, 부전공, 연계전공, 융합전공의 절에 있는 「이수학점」도 그렇다. 「지원자격」과 「신청 및 선발 절차」는 두 파일(`graduation_words.py`, `chat_relevance.py`)에 있다.
   계절학기로 졸업하는 일은 제목이 아니라 본문의 말로 찾는다. 휴학생이 계절수업으로 졸업요건을 채웠을 때, 계절수업의 학점이 졸업학점에 드는지, 계절수업 한 번에 몇 학점까지 딸 수 있는지, 재수강하면 앞서 딴 학점이 어떻게 되는지, 조기졸업의 조건이 무엇인지 적은 글이 바뀌었으면 `api/app/services/ai_chat.py`의 `_ON_LEAVE_RULE`, `_SEASON_CREDITS_RULE`, `_SEASON_LIMIT_RULE`, `_RETAKEN_CREDITS_RULE`, `_EARLIER_RULE`을 새 글에 맞춘다. 건축학전공이 몇 학기를 등록해야 하는지 적은 글이 바뀌었으면 `_FIVE_YEAR_RULE`도 맞춘다.
   등록금의 조 제목이 「등록금」이 아니게 되었으면 같은 파일의 `_TUITION_TITLE`을 고친다. 졸업사정의 조 첫 항에서 「필한」이 없어졌거나 조기졸업의 조에서 「평점평균」이 없어졌으면 `graduation_words.py`의 `SEMESTERS`와 `EARLIER`도 고친다. 계절수업의 조에서 「졸업요건」이나 「졸업소요학점」이 없어졌으면 같은 파일의 `FINISHING_IN_THE_SEASON`도 고친다. 계절수업의 절에서 한 번에 딸 수 있는 학점을 적은 조와 학점을 인정하는 조의 제목이 「수강학점」, 「성적인정」이 아니게 되었으면 `LIMIT_OF_A_SEASON`과 `CREDITS_OF_A_SEASON`을, 한 번에 딸 수 있는 학점이 6학점이 아니게 되었으면 `A_LOT`을 고친다. 졸업사정의 조에 학점이 아닌 요건이 새로 생겼으면 같은 파일의 `_REQUIREMENT`에 그 이름을 더하고, 편입생이 3학년으로 들어오지 않게 되었으면 `has_semesters_left`에서 편입생에게 더하는 네 학기를 고친다.
4. 목록 파일에서 그 규정의 `effective_date`를 새 시행일로 고친다.
5. 자기 컴퓨터에서 `KUMOH_REGULATION_MANIFEST_PATH`로 새 목록 파일을 가리키고 `python -B api/scripts/eval_retrieval.py`를 돌려
   적중률을 옛 글과 견준다. 끝의 「학생이 쓰는 말」 줄에서 「자리가 없어 붙지 않음」으로 나온 것은 번호나 제목이 바뀐 조다. 그대로 두면
   그 조는 학생의 말로 찾지 못하므로 3번의 목록에서 조 이름을 고친다. 「적용 대상 쪽지」 줄에 같은 말이 나오면 조문의 숫자나 말이 바뀐
   기준이다. 부칙을 읽고 3번의 목록을 고친다. 「재수강 등급」 줄에 「읽지 못함」이 있으면 규정이 재수강 조건을 적는 법이 바뀐 것이다.
   그대로 올리면 「D+ 받은 과목 재수강할 수 있어?」에 다시 거꾸로 답할 수 있으니 `api/app/services/letter_grades.py`를 먼저 고친다. 서버도 띄워 `/api/v1/health`의 `chunk_count`를 적어 둔다.
6. Render 대시보드에서 서비스를 고르고 **Environment**의 **Secret Files**에서 **Edit**를 누른다. 규정 글 파일 이름 옆의 눈 모양
   버튼을 눌러 안의 글을 모두 지우고 새 글을 붙여 넣은 뒤 **Done**을 누른다. 목록 파일도 같은 방법으로 바꾼다. **파일 이름은 그대로 둔다.**
7. 두 파일을 모두 바꾼 다음 저장 버튼 옆의 화살표에서 **Save and deploy**를 고른다. 한 파일만 바꾸고 저장하면 옛 시행일이
   붙은 새 글로 답하게 된다.
8. 배포가 끝나면 운영 주소의 `/api/v1/health`에서 `chunk_count`가 5번의 수와 같은지 보고, 바뀐 조를 하나 물어 근거 조문의
   시행일이 새 날짜인지 본다. 서버가 뜨지 않으면 Render는 앞의 배포를 그대로 쓴다. 위의 「서버가 뜨지 않을 때」를 본다.

## AI 답변 연결 (선택)

검색한 조문을 AI가 한국어 답으로 풀어 준다. AI는 운영자 PC의 LM Studio 로컬 서버가 맡고, Render는 ngrok 무료 고정 주소로 그 PC에 닿는다. ngrok은 PC의 포트 하나를 인터넷 주소 하나에 잇는 터널 서비스다. 집 전화에 착신 전환 번호를 하나 받아 두는 것과 같다. 코드는 OpenAI 형식의 대화 완성 주소(`/chat/completions`)면 어느 서버에도 붙는다.

### 환경 변수

세 값이 모두 있어야 AI가 켜진다. 하나라도 없거나 공백뿐이면 AI를 부르지 않고 지금처럼 조문 원문만 답한다. 서버가 뜨지 않는 일은 없다. 다만 `AI_BASE_URL`이 `http://`나 `https://`로 시작하지 않으면 서버가 뜨지 않는다.

| 이름 | 넣는 값 | 설명 |
| --- | --- | --- |
| `AI_BASE_URL` | `https://<고정 도메인>/v1` | 끝의 `/`만 정리하고 `/chat/completions`를 붙인다. `/v1`은 덧붙이지 않으므로 값에 직접 적는다 |
| `AI_API_KEY` | LM Studio에서 만든 토큰 | `Authorization: Bearer` 헤더로 보낸다 |
| `AI_MODEL` | LM Studio에 올린 모델 이름 | 요청의 `model` 값 |

- **넣는 곳** — 서비스 대시보드의 **Environment**에만 넣는다. `render.yaml`과 저장소에는 실제 값을 적지 않는다.
- **기록하지 않음** — 서버는 세 값과 질문·답·생각 과정을 로그나 파일에 남기지 않는다. 설정 객체를 출력해도 값은 `값 숨김`으로 보인다.
- **ngrok 안내 페이지** — 요청마다 `ngrok-skip-browser-warning: 1` 헤더를 붙여 무료 주소의 안내 페이지를 건너뛴다. 다른 서버는 이 헤더를 무시한다.
- **패키지** — 위쪽 서버와의 통신에 httpx 0.28.1 · [BSD-3-Clause](https://github.com/encode/httpx/blob/b5addb64f0161ff6bfe94c124ef76f6a1fba5254/LICENSE.md)를 쓴다. `api/requirements.txt`가 버전을 고정한다.
- **연결 다시 쓰기** — 위쪽 서버와 맺은 연결은 답을 다 받은 뒤에도 닫지 않고 다음 호출이 다시 쓴다. 30초 동안 쓰이지 않은 연결은 닫고, 두는 연결은 8개까지다. 답 도중에 끊긴 호출의 연결은 남은 본문을 0.5초까지만 읽고 닫는다. 그래야 위쪽 서버도 답 만들기를 멈춘다.
- **ngrok의 새 연결 제한** — ngrok 무료 요금제는 1분 안에 새 연결이 100개 남짓을 넘으면 새 연결을 약 1분 동안 받지 않는다. 2026-12-15에 인증 없는 요청으로 쟀을 때 44초 동안 새 연결 122개까지 받았고, 그 뒤 51~61초 동안 새 연결이 실패했다. 이미 열려 있던 연결은 그동안에도 응답했다. 연결 하나로 47초에 보낸 요청 130번은 제한에 걸리지 않았다. 제한은 요청이 아니라 새 연결을 세므로 연결을 다시 쓰면 걸리지 않는다. 막힌 동안 새 연결이 필요한 호출은 아래 「PC가 꺼져 있을 때」와 같은 대체 답을 낸다.

| 시간 제한 | 값 |
| --- | --- |
| 연결 | 5초 |
| 첫 글자 | 25초 (동시 호출 자리를 잡은 뒤, 비어 있지 않은 첫 생각·답 조각까지) |
| 전체 | 90초 (자리를 기다린 시간 포함) |
| 동시 호출 | 4개. 넘으면 최대 10초 기다린다 |

### LM Studio 인증 켜기

ngrok 주소는 누구나 열 수 있으므로 토큰 없이는 답하지 않게 한다.

1. LM Studio의 Developer 화면에서 로컬 서버를 켜고 포트(기본 1234)를 확인한다.
2. 서버 설정에서 인증 요구(Require Authentication)를 켜고 API 토큰을 하나 만든다. 메뉴 이름은 LM Studio 버전마다 다를 수 있다.
3. 토큰은 Render의 `AI_API_KEY`에만 넣는다. 채팅이나 저장소에 붙여 넣지 않는다.
4. 같은 PC에서 토큰 없이 `/v1/models`를 열어 거절되는지 본다.

### ngrok 고정 주소 연결 순서

1. ngrok에 가입하고 대시보드의 인증 토큰을 PC에 등록한다: `ngrok config add-authtoken <ngrok 토큰>`.
2. 대시보드의 Domains에서 무료 고정 도메인 하나를 확인한다.
3. PC에서 `ngrok http 1234 --url https://<고정 도메인>`을 실행한다. 예전 ngrok은 `--url` 대신 `--domain=<고정 도메인>`을 쓴다.
4. Render의 Environment에 위 표의 세 값을 넣고 다시 배포한다.
5. 배포 뒤 위의 데모 질문 `달빛열람증을 누가 내주나요`를 `/api/v1/chat`에 보낸다. 응답에 `notice` 필드가 없고 `answer`가 조문 원문과 다른 문장이면 AI가 답한 것이다.

### PC가 꺼져 있을 때

PC나 LM Studio, ngrok 중 하나라도 꺼져 있으면 연결 실패나 시간 초과로 대체 답을 낸다. 화면에는 근거 조문 원문과 「AI 답변을 만들지 못해 근거 조문만 보여 드려요」라는 작은 안내가 나온다. JSON 응답에서는 `notice` 필드에 같은 문구가 실린다. 근거와 `공식 원문 보기` 링크는 AI와 무관하게 검색 결과로 만들므로 그대로 나온다. 보류되는 질문은 AI를 부르지 않으므로 PC 상태와 관계없이 지금의 보류 안내가 나온다.

## 학교 공지 목록 올리기 (공지 지도)

운영 서버는 학교 사이트(`www.kumoh.ac.kr`)에 연결하지 못한다. 2026-12-09에 Render(싱가포르)와 GitHub Actions
실행기(미국 동부)에서 모두 연결 단계에서 시간 초과였고, 한국의 PC에서는 바로 연결됐다. 그래서 공지 지도의 공지는
한국에 있는 PC가 읽어 이 저장소의 `notice-data` 브랜치에 올려 두고, 서버는 그 파일을 읽는다.

- 올리는 스크립트: `api/scripts/publish_campus_notices.py`. 서버와 같은 코드로 게시판 세 곳을 읽어
  `campus-notices.json`을 만들고, 바뀌었거나 55분이 지났을 때만 커밋해 올린다. 식당 여섯 곳의 식단도 읽어
  `campus-menus.json`으로 올린다(아래 「식단」).
- 서버가 읽는 주소: `https://raw.githubusercontent.com/namelesspark/kumoh-academic-rag/notice-data/campus-notices.json`
  (`app/services/campus_notices.py`의 `RELAY_URL`). 식단은 같은 브랜치의 `campus-menus.json`이다
  (`app/services/campus_menus.py`의 `RELAY_URL`). 환경 변수는 없다.
- `notice-data` 브랜치는 이 두 파일과 안내문만 있는 따로 떨어진 브랜치다. `main`이 아니라서 올려도 Render가 다시
  배포하지 않는다. 이 브랜치를 `main`에 합치지 않는다.

### PC에 준비하기

폴더 하나에 코드, 올릴 곳, 파이썬 환경을 나란히 둔다. 아래는 PowerShell에서 그 폴더 안에서 치는 명령이다.

```powershell
git clone https://github.com/namelesspark/kumoh-academic-rag.git repo
git clone --single-branch --branch notice-data https://github.com/namelesspark/kumoh-academic-rag.git data
python -m venv venv
venv\Scripts\python -m pip install httpx==0.28.1 pydantic==2.14.3 fastapi==0.112.2
venv\Scripts\python -B repo\api\scripts\publish_campus_notices.py --data-dir data --log-file publish.log
```

- 마지막 줄이 한 번 읽어 올리는 명령이다. `올림: 공지 59건, 읽은 시각 …`이나 `올릴 것이 없음: …`이 나오면 된 것이다.
  `--dry-run`을 붙이면 읽고 비교만 한다.
- 올릴 때는 이 PC에 저장된 GitHub 로그인을 쓴다. 스크립트는 비밀번호나 토큰을 다루지 않는다. 이 저장소에
  올릴 권한이 있는 계정이어야 한다.
- 라이브러리 버전은 `api/requirements.txt`와 같게 둔다. 스크립트는 이 셋만 쓴다. `fastapi`는 화면 언어 코드
  (`app/services/localize.py`)를 불러올 때 필요하다.
- `repo` 폴더의 코드는 저절로 바뀌지 않는다. 게시판이나 식단을 읽는 코드를 고쳤으면 `git -C repo pull`로 받아 온다.
- `httpx`와 `pydantic`만 넣어 둔 예전 폴더는 코드를 받기 전에 `fastapi`부터 넣는다. 없으면 스크립트가 시작하자마자
  `ModuleNotFoundError`로 멈춰 공지도 올라가지 않고, 창 없이 돌 때는 기록 파일에도 아무 줄이 남지 않는다.

### 30분마다 돌리기

Windows 작업 스케줄러에 작업을 하나 등록한다. 창이 뜨지 않도록 `pythonw.exe`로 돌리고, 결과는 `publish.log`에 남는다.
아래에서 `<폴더>`는 위에서 준비한 폴더의 전체 경로다.

```powershell
$folder = "<폴더>"
$action = New-ScheduledTaskAction -Execute "$folder\venv\Scripts\pythonw.exe" -Argument "-B repo\api\scripts\publish_campus_notices.py --data-dir data --log-file publish.log" -WorkingDirectory $folder
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "KumohNoticePublisher" -Action $action -Trigger $trigger -Settings $settings -Description "학교 공지 목록을 notice-data 브랜치에 올림"
```

- 이렇게 등록한 작업은 등록한 사람이 Windows에 로그인해 있는 동안에만 돈다(화면 잠금은 괜찮다). 노트북이 배터리로 돌 때도 돈다. PC가 꺼져 있거나
  절전 중이면 돌지 않고, 다시 켜면 다음 차례에 이어진다.
- 끄기: `Unregister-ScheduledTask -TaskName "KumohNoticePublisher" -Confirm:$false`
- 지금 한 번 돌리기: `Start-ScheduledTask -TaskName "KumohNoticePublisher"`

### 식단

같은 스크립트가 공지 다음에 식단을 본다. 명령과 예약 작업은 위와 같다. 공지와 식단은 파일도 커밋도 따로라서 한쪽이
실패해도 다른 쪽은 올라가고, 실패한 쪽은 앞서 올린 것이 남는다.

- 식단은 세 시간에 한 번만 읽는다. 이번 주 식단이 없는 식당(주가 바뀐 월요일, 앞에서 읽지 못한 식당)은 다음 차례에
  바로 읽는다. 금요일부터는 다음 주 식단도 읽어 둔다. 주말에 PC가 꺼져 있어도 월요일 식단이 나오게 하기 위해서다.
- 학교 사이트에는 쪽마다 1초씩 쉬며 하나씩 묻는다. 오류로 답한 쪽은 3초 뒤에 한 번만 더 묻고, 닿지 않으면 거기서 멈춘다.
- 읽을 때마다 올린다(하루 여덟 번쯤). 식단이 그대로여도 읽은 시각을 새로 알리기 위해서다. 서버는 읽은 지 하루가 넘은
  식단을 `stale`로 친다.
- 기록 파일에는 식단을 읽은 차례에만 한 줄이 더 적힌다. `올림: 식단 6곳, 읽은 시각 …`이 정상이다. 읽지 못한 식당이 있으면
  줄 끝에 식당 이름과 까닭이 붙는다(`(읽지 못함: 오름관 3동 식당 status 500)`). 음식 이름은 적히지 않는다.
- `notice-data` 브랜치는 누구나 볼 수 있다. 학교가 공개한 식단이 이 브랜치와 그 커밋 기록에 남는다.

### 확인하기와 멈췄을 때

- `publish.log`의 마지막 줄들이 가장 최근 결과다. 공지 제목은 적히지 않고 건수와 시각만 적힌다.
- 운영 주소의 `GET /api/v1/campus-map/notices` 응답에서 `status`가 `ok`이고 `fetched_at`이 두 시간 안이면 정상이다.
- PC가 멈추면 두 시간 뒤부터 `stale`(화면에는 "앞서 받아 둔 목록" 안내), 하루 뒤부터 `unavailable`(게시판 링크만)이 된다.
- 식단은 `GET /api/v1/campus-map/menus` 응답의 `status`가 `live`이면 정상이다. PC가 멈추면 하루 뒤부터 `stale`이고, 올려 둔 주가
  끝나면 `unavailable`(학교 식단 쪽의 주소만)이 된다.
- 채팅 답 아래의 「관련 공지」도 같은 목록에서 고른다(`POST /api/v1/notices/related`). `stale`일 때는 앞서 받아 둔 목록에서 고르고,
  `unavailable`이면 공지 칸이 나오지 않는다. 채팅 답은 어느 경우에도 그대로다.
- `올리지 않음: 게시판을 다 읽지 못함`이나 `올리지 않음: 식단을 한 곳도 읽지 못함`이 이어지면 PC에서 학교 사이트가 열리는지 본다.
  식단에만 `no menu table`이나 `unknown menu rows`가 이어지면 학교가 식단 쪽의 모양을 바꾼 것이라 읽는 코드를 고쳐야 한다. `그만둠: 올리지 못함`이면
  `git -C data push`를 직접 쳐서 로그인이 살아 있는지 본다.

## 규정집에 새 개정본이 올라왔는지 확인하기

서비스의 답은 목록 파일에 적은 규정 글에서 나온다. 학교가 규정을 고쳐도 이 글은 저절로 바뀌지 않는다. 2026-12-28에 보니
학사운영 규정이 12월에 두 번 바뀌었는데 서비스는 6월 시행본으로 답하고 있었다. 그래서 한국에 있는 PC가 4시간마다 학교
규정집을 확인하고, 새것이 있으면 Windows 알림을 띄운다. 운영 서버는 학교 사이트에 연결하지 못해 서버에는 넣지 않았다.

- 확인하는 스크립트: `api/scripts/check_regulations.py`. 표준 라이브러리만 쓴다.
- 목록 파일의 `document_title`, `effective_date`, `source_url`을 규정집의 가장 새 「전문」 파일과 견준다. 규정 글은 열지 않는다.
- 규정마다 두 쪽(목록, 글)을 읽고 쪽마다 2초씩 쉰다. 규정이 세 건이면 여섯 쪽이고 15초쯤 걸린다.
- **규정 파일은 내려받지 않는다.** 학교는 자동 프로그램이 열지 말아야 할 주소를 적어 둔 파일(robots.txt)에 파일 내려받기 주소를
  넣어 두었다. 파일은 알림을 본 사람이 규정집에서 눌러 받는다. 학교가 허락하기 전에는 이 동작을 바꾸지 않는다.
- 요청마다 이 저장소의 주소를 밝힌다. 학교 방화벽이 막으면 그 차례는 거기서 멈추고, 브라우저인 척해서 다시 열지 않는다.

### PC에 준비하고 4시간마다 돌리기

폴더 하나에 `api/scripts/check_regulations.py`와 지금 서비스가 쓰는 목록 파일(`manifest.json`)을 복사해 둔다. 규정 글 파일은
없어도 된다. 아래는 PowerShell에서 그 폴더 안에서 치는 명령이다.

```powershell
python -m venv venv
venv\Scripts\python -B check_regulations.py --manifest manifest.json --state state.json --log-file check.log --notify
```

둘째 줄이 한 번 확인하는 명령이다. `새 개정본 없음: 규정 3건 확인`이나 `새 소식: …`이 나오면 된 것이다. 4시간마다 돌리려면
Windows 작업 스케줄러에 작업을 하나 등록한다. `<폴더>`는 위에서 준비한 폴더의 전체 경로다.

```powershell
$folder = "<폴더>"
$action = New-ScheduledTaskAction -Execute "$folder\venv\Scripts\pythonw.exe" -Argument "-B check_regulations.py --manifest manifest.json --state state.json --log-file check.log --notify" -WorkingDirectory $folder
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Hours 4)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "KumohRegulationWatch" -Action $action -Trigger $trigger -Settings $settings -Description "학교 규정집에 새 개정본이 올라왔는지 4시간마다 확인해 알림"
```

- 공지를 올리는 작업처럼 등록한 사람이 Windows에 로그인해 있는 동안에만 돈다.
- 끄기: `Unregister-ScheduledTask -TaskName "KumohRegulationWatch" -Confirm:$false`
- 지금 한 번 돌리기: `Start-ScheduledTask -TaskName "KumohRegulationWatch"`

### 알림이 뜨면

- 알림을 누르면 규정집의 그 글이 열린다. 같은 소식은 하루에 한 번만 뜨고, 규정을 새것으로 바꿀 때까지 날마다 뜬다.
- 바꾸는 방법은 위의 「규정을 새 개정본으로 바꾸기」에 있다. 다 바꾼 뒤에는 이 폴더의 `manifest.json`도 같은 것으로 바꾼다.
  그래야 알림이 멈춘다.
- `규정집의 전문 파일이 바뀌었습니다`는 날짜는 그대로인데 학교가 파일을 다시 올렸다는 뜻이다. 다시 받아 견줘 보고,
  시행일을 바꾸지 않았으면 `state.json`을 지운다.
- `규정집의 새 글로 옮겨졌습니다`가 붙으면 목록 파일의 `source_url`도 새 글의 주소로 고친다.

### 기록 읽기와 멈췄을 때

`check.log`의 마지막 줄들이 가장 최근 결과다.

| 기록에 적힌 말 | 뜻 |
| --- | --- |
| `새 개정본 없음: 규정 3건 확인` | 정상이다. |
| `확인하지 못함: … (status 503)`, `(URLError)`, `(TimeoutError)` | 학교 사이트가 답하지 않았다. 다음 차례에 다시 확인한다. |
| `확인하지 못함: … (학교 방화벽이 막음)` | 학교가 이 요청을 막았다. 계속되면 학교에 묻는다. |
| `확인하지 못함: … (목록에서 규정 이름을 찾지 못함)`, `(전문 파일을 찾지 못함)` | 규정 이름이나 규정집 쪽의 모양이 바뀌었다. 계속되면 읽는 코드를 고친다. |
| `그만둠: 규정 목록 파일을 쓸 수 없음` | `manifest.json`의 모양이나 날짜, 주소가 틀렸다. |

사흘 넘게 한 번도 모두 확인하지 못하면 그것도 알림으로 뜬다.

## 앱용 출처 허용 (CORS)

앱 저장소 `kumoh-aio/aio-app`(설치형 웹앱 PWA·안드로이드·아이폰)은 이 서버와 다른 주소에서 뜬 채로 API를 부른다. 브라우저는 다른 주소의 응답을 서버가 허용했을 때만 앱에 넘긴다. 이 허용 규칙이 CORS(Cross-Origin Resource Sharing)다. 건물 출입 명부처럼 적힌 출처만 들어온다.

| 이름 | 기본값 | 형식 |
| --- | --- | --- |
| `CORS_ALLOW_ORIGINS` | `https://localhost`, `capacitor://localhost`, `http://127.0.0.1:5173` | 출처를 쉼표로 나눠 적는다. 앞뒤 공백과 중복은 정리한다 |

- **기본값** — 이름이 없거나 값이 비면 안드로이드 앱 껍데기(Capacitor)의 `https://localhost`, 아이폰 앱 껍데기의 `capacitor://localhost`, 로컬 미리보기 `http://127.0.0.1:5173`을 허용한다. 값을 넣으면 기본값 대신 적은 출처만 허용하므로, 기본 세 출처가 계속 필요하면 함께 적는다.
- **출처 모양** — `https://app.example.invalid`처럼 `http://`나 `https://`, 호스트, 필요하면 포트까지만 소문자로 적는다. 아이폰 앱 껍데기는 화면 파일을 `https://` 주소로 열 수 없어 `capacitor://localhost`를 보내므로, 앞머리는 `capacitor://`까지 세 가지만 받는다. 끝 슬래시를 붙이면 브라우저가 보내는 출처와 글자가 달라 요청이 조용히 막히므로 서버가 시작하지 않는다. 경로·질의·사용자 정보와 `*`도 같다.
- **허용 범위** — 메서드는 GET·POST, 요청 헤더는 `Content-Type`만 허용한다. 쿠키 같은 자격 증명은 허용하지 않는다. 조각 전송(`/api/v1/chat/stream`) 응답에도 같은 헤더가 붙는다.
- **넣는 곳** — 설치형 웹앱의 배포 주소가 정해지면 서비스 대시보드의 **Environment**에 이 이름으로 더한다. 예: `https://localhost,capacitor://localhost,http://127.0.0.1:5173,https://<웹앱 주소>`.
- **서버가 뜨지 않을 때** — 배포 로그의 마지막 줄이 `CORS_ALLOW_ORIGINS: 사유` 모양이다. 입력값은 나오지 않으니 적은 출처의 끝 슬래시·경로·대소문자를 확인한다.

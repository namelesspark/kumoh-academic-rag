# API 명세 (초안)

프론트가 붙을 계약을 먼저 고정한다. 구현보다 이 문서가 먼저다.

Base URL: `/api/v1`

---

## POST /chat

질문을 보내고 답변을 받는다.

### Request

```json
{
  "session_id": "uuid",
  "message": "전과하려면 학점 조건이 어떻게 돼?",
  "use_academic_data": true
}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `session_id` | string | 대화를 구분하는 값. 생략하거나 `null`을 보내면 서버가 발급 |
| `message` | string | 사용자 질문 |
| `use_academic_data` | bool | 학적 연동 동의 여부. `true`와 `false`만 받으며 생략 시 `false`. `true`이고 `student_id`가 있을 때만 [내 기록으로 답하기](#내-기록으로-답하기)를 켠다 |
| `student_id` | string | 로그인한 가상 학생의 고정 ID([POST /demo-login](#post-demo-login)이 돌려준 `student.id`). 생략하거나 목록에 없거나 글자가 아니면 오류 없이 로그인하지 않은 것으로 처리 |
| `mode` | string | AI 답변 방식. `"fast"`(빠르게)와 `"deep"`(깊이 생각하기)만 받으며 생략 시 `"fast"`. 다른 값은 400 |
| `lang` | string | 답변 언어. `"ko"`, `"en"`, `"zh"`, `"hi"`(힌디어). 생략하거나 다른 값이면 오류 없이 `"ko"`로 처리 |
| `answer_format` | string | 답의 서식. `"plain"`과 `"markdown"`. 생략하거나 다른 값이면 오류 없이 `"plain"`으로 처리 |
| `previous_questions` | string[] | 같은 대화에서 먼저 한 질문들. 오래된 것부터. 생략하거나 목록이 아니면 오류 없이 빈 목록으로 처리 |

`previous_questions`는 「그럼 군대 가면요?」처럼 앞 질문을 알아야 뜻이 통하는 질문(이어 묻기)에 쓴다. 서버는 대화를
기억하지 않으므로 화면이 질문마다 함께 보낸다. 가장 가까운 3개만 쓰고, 하나에 200자까지만 본다. 글이 아닌 항목과 빈 글은 버린다.
AI와 검색이 모두 켜져 있으면 검색하기 전에 AI를 한 번 더 불러 새 질문을 온전한 질문으로 고쳐 쓰고, 검색과 답에 고친 질문을 쓴다.
이때만 고친 질문을 `understood_question`(문자열)으로 알린다. 조각 전송은 `meta`에, `POST /chat`은 응답 본문에 싣는다.
식단을 이어 물으면 AI 없이도 이 필드가 온다([식단으로 답하기](#식단으로-답하기)).
새 질문이 이미 온전하거나 고쳐 쓰지 못하면 받은 질문 그대로 쓰고 이 필드를 넣지 않는다. 앞 답은 받지도 보내지도 않는다.
이 값을 보내지 않는 화면(앱)과 AI가 꺼진 서버의 동작은 예전과 같다. 지시는 [프롬프트 설계](PROMPTING.md#이어-묻기)에 있다.

`answer_format`은 AI가 쓰는 답의 모양만 고른다. `"markdown"`이면 조건이 여러 개인 답을 목록(`- `, `1. `)으로 쓰고
핵심 숫자 기준을 굵게(`**…**`) 쓴다. Markdown을 그리는 화면(웹)만 이 값을 보낸다. 생략하거나 `"plain"`이면
지금처럼 서식 기호 없는 문장 세 개 이내로 답하므로, 답을 글자 그대로 보이는 화면(앱)은 요청을 바꾸지 않아도 된다.
두 주소 모두 같은 규칙을 쓴다. 근거(`citations`), 보류 문구, AI 꺼짐·실패 대체 답, 안내 모드 답은 이 값과 관계없이 같다.
자세한 지침과 다듬기 규칙은 [프롬프트 설계](PROMPTING.md#서식-답-answer_formatmarkdown)에 있다.

일반 요청과 조각 전송 요청 모두 같은 `lang` 규칙을 쓴다. `lang`이 없거나 `"ko"`이면 기존
`answer`, `notice`, `citations`, 보류 문구와 `notice` 유무를 그대로 유지한다.
`en`·`zh`·`hi` 요청은 해당 언어로 AI 답변과 보류·실패 안내를 제공한다. 인용의 문서명·조 번호·본문은 한국어 원문이다.
AI가 꺼진 상태에서 외국어 질문이 오면 한국어로 질문할 것을 권하는 안내를 선택한 언어로 덧붙인다.

`en`·`zh`·`hi` 요청에서 한글 비율이 20% 미만인 질문만 AI로 한국어 검색어로 바꾼다. 인사·잡담처럼 학교와 무관한 글은
검색하지 않고 안내 답으로 보낸다(`PROMPTING.md`의 「검색어 지시」).
글자가 없거나 정확히 20%이면 변환하지 않는다. 변환 실패 시 원문으로 검색한다.
변환 결과는 검색과 관련성 판정에만 쓰고 응답에 포함하지 않는다. AI 답변에는 원래 질문을 보낸다.
조각 전송의 `meta`는 변환과 검색이 끝난 뒤 보낸다. 두 AI 호출은 동시 호출 자리 하나와 전체 90초를 공유하며,
첫 글자 25초 제한은 호출마다 적용한다. 연결 종료 시 변환 호출도 취소한다.

영어·중국어·힌디어 요청의 `thinking` 이벤트에는 `label`도 보낸다. 각각 `Original model reasoning`,
`模型思考原文`, `मॉडल की मूल सोच`이며 모델의 생각 원문은 번역하지 않는다.

`use_academic_data`를 요청마다 받는 이유 — 개인정보 조회는 사용자가 매번 통제할 수 있어야 한다.

### 내 기록으로 답하기

로그인한 가상 학생이 「나 졸업학점 얼마나 남았어?」처럼 자기 기록을 물으면 규정을 찾지 않고 [학적 기록](#get-student-record)에서 센 숫자로 답한다.
상담 창구에서 규정집 대신 그 학생의 성적표를 펴는 것과 같다. AI를 부르지 않으므로 AI가 꺼져 있어도 같은 답이 나오고, 학적 정보가 AI로 나가지 않는다.

- **켜는 조건** — 요청에 `use_academic_data: true`와 목록에 있는 `student_id`가 함께 있고, 질문이 아래 여섯 주제의 자기 이야기일 때. 하나라도 아니면 응답이 전과 글자까지 같다.
- **가려내는 법** — 낱말로만 본다(`api/app/services/record_questions.py`). 「졸업 요건이 뭐야?」, 「학사경고 받으면 어떻게 돼?」처럼 규칙·가정·절차·기한을 묻거나 헷갈리는 말은 규정 쪽으로 보낸다. 300자를 넘는 글도 규정 쪽이다. 한국어·영어·중국어·힌디어를 받는다.
  처음 보는 말투는 규정 쪽으로 갈 수 있다. 2026-12-28에 새로 적은 64개로 재니 자기 이야기 43개 가운데 10개가 그랬고, 규정이나 다른 것을 물은 21개는 모두 규정 쪽으로 갔다. 그 뒤 그 10개 가운데 9개의 말투를 더했다.
  힌디어는 규칙을 모르는 다른 AI가 지은 질문 100개로 쟀다(2026-12-28). 자기 이야기 54개 가운데 45개를 알아듣고, 규정이나 다른 것을 물은 46개 가운데 43개를 규정 쪽으로 보냈다. 그 뒤 틀린 12개 가운데 10개를 고쳤다.
- **이어 묻기** — 앞 질문(`previous_questions`)이 자기 기록을 물은 것이면 「그럼 전공은?」, 「어떻게 채워?」 같은 짧은 말도 이어서 답한다. 「교양 얼마나 남았어?」처럼 학점이라는 말이 없는 물음은 앞 질문 없이도 받는다.
- **답의 순서** — 첫 문단에 무엇이 얼마나 모자란지, 다음에 무엇으로 채우는지를 적는다. 모자란 것이 없으면 채웠다고 적는다. 판정할 근거가 없는 요건은 「판정하지 않은 요건」으로 따로 적는다.
- **서식** — `answer_format`이 `"markdown"`이면 목록(`- `)과 굵은 이름을 쓰고, 아니면 같은 글을 「· 」 줄로 적는다.

| `topic` | 묻는 말의 예 | 첫 문단 |
|---|---|---|
| `graduation` | 나 졸업할 수 있어? 졸업까지 뭐가 부족해? | 모자란 요건과 양 전부 |
| `credits` | 졸업학점 얼마나 남았어? 전공은 몇 학점 남았어? | 남은 학점 |
| `required_courses` | 전공필수 뭐 남았어? 재수강할 과목 있어? 다음 학기에 뭐 들어? | 남은 과목, 다시 들을 과목, 다음 학기에 먼저 신청할 과목 |
| `extracurricular` | 비교과 얼마나 부족해? | 모자란 마일리지 |
| `grades` | 내 성적 알려줘. 지난 학기 평점은? 내 자료구조 성적은? | 전체 평점평균, 그 학기의 평점평균, 그 과목의 성적 |
| `warning` | 나 학사경고야? | 지금 학사경고 상태와 횟수 |

이때 응답은 여섯 필드가 그대로이고 `record`가 더 있다. `answered`와 `personalized`는 `true`다. `record`를 모르는 화면은 `answer`만 보여도 된다.

```json
{
  "session_id": "uuid",
  "answer": "졸업에 필요한 130학점을 모두 채웠습니다.\n\n· 전공: 모두 채웠습니다(75/75학점).\n· 교양·MSC: 모두 채웠습니다(36/36학점).\n\n학점 말고도 남은 요건: 취업진로 1회, 비교과 마일리지 20점.",
  "citations": [{ "article_path": "제64조(졸업학점) …", "document": "…학칙", "effective_date": "2026-12-28", "snippet": "…", "source_url": "https://…" }],
  "answered": true,
  "personalized": true,
  "latency_ms": { "retrieval": 0, "generation": 0, "total": 0 },
  "record": {
    "student_id": "demo-d02",
    "topic": "credits",
    "headline": "졸업에 필요한 130학점을 모두 채웠습니다.",
    "shortages": [],
    "unchecked": [],
    "actions": [{ "key": "biskit", "label": "BISKIT에서 비교과 찾기", "url": "https://biskit.kumoh.ac.kr/" }],
    "basis": [{ "applied_rule": "학사 공통 기준", "source_title": "국립금오공과대학교 학칙 제53조, 제64조", "source_url": "https://…", "checked_on": "2027-01-01" }]
  }
}
```

| `record`의 필드 | 값 |
|---|---|
| `student_id`, `topic` | 답에 쓴 학생과 위 표의 주제 |
| `headline` | 답의 첫 문단. `answer`의 첫 문단과 글자까지 같다 |
| `shortages`, `unchecked`, `actions` | 물은 주제에 맞는 것만 고른 [학적 기록](#get-student-record)의 같은 항목. 답의 글에는 주소를 적지 않으므로 화면이 `actions`를 버튼으로 그린다 |
| `basis` | 판정에 쓴 근거. 학적 기록의 `basis`와 같은 모양이다 |

`citations`에는 답에 쓴 조문만 담는다. 졸업은 학칙 제64조와 학사운영 규정 제195조, 재수강은 제142조·제177조·제165조 ⑤처럼 주제마다 정해 두었고,
색인에 없는 조문은 빼고 답한다. 가상 규정만 있는 서버에서는 빈 목록이다.

AI 답변(설정 세 개가 모두 있을 때만 켜짐, [배포 안내](RENDER_DEPLOY.md#ai-답변-연결-선택))이 켜져 있고 근거 조문이 있으면 `answer`에 AI가 쓴 완성된 답을 담는다. 근거(`citations`)는 늘 검색 결과로 만들고 모델이 쓴 주소나 조 번호는 더하지 않는다. AI 답을 만들지 못하면 지금의 조문 원문 답을 담고 `notice` 문자열 필드(`"AI 답변을 만들지 못해 근거 조문만 보여 드려요"`)를 더한다. 그 밖의 응답에는 `notice`가 없다. AI가 꺼져 있으면 지금 답을 그대로 돌려준다. AI가 켜진 채팅은 핵심 낱말 하나 이상(끝 한 글자를 뗀 두 글자 이상 줄기 포함)으로 후보를 고른다. 줄별 검사와 조 번호 일치 규칙은 유지한다. 순위대로 최대 3개의 snippet 합계가 3000자를 넘으면 낮은 순위부터 빼고 재충원하지 않는다. 1위 단독 초과는 그 하나만 보낸다. 사진 질문은 엄격한 검사를 유지한다. 답을 기다리는 사이 브라우저가 연결을 끊으면 서버가 AI 요청을 취소하고 동시 호출 자리를 돌려준다. 끊김을 알 수 없는 연결은 AI의 전체 90초 제한이 상한이다.

### 식단으로 답하기

「오늘 학식 뭐야?」, 「내일 기숙사 저녁은?」, 「분식당 몇 시까지 해?」처럼 학교 식당 여섯 곳의 음식이나 자리, 운영 시간을 물으면 규정을 찾지 않고 [학교 식당 식단](#get-campus-mapmenus)과 같은 자료로 답한다.
AI를 부르지 않으므로 AI가 꺼져 있어도 같은 답이 나온다. 로그인도, 요청에 더할 값도 없다. 식단을 물은 것이 아니면 응답이 전과 글자까지 같다.

- **가려내는 법** — 낱말로만 본다(`api/app/services/menu_questions.py`, 낱말 표는 `menu_words.py`). 결제·환불·아르바이트·불만·행사처럼 식단표가 답할 수 없는 말과 헷갈리는 말은 규정 쪽으로 보낸다. 200자를 넘는 글도 규정 쪽이다. 한국어·영어·중국어·힌디어를 받는다.
  규칙을 모르는 다른 AI가 지은 질문으로 두 번 쟀다(2026-12-28). 첫 480개에서는 식단 질문 240개 가운데 156개를 알아듣고, 다른 질문 240개는 모두 규정 쪽으로 보냈다. 놓친 말투를 더하고 새로 지은 320개로 다시 재니 식단 질문 160개 가운데 144개를 알아듣고, 다른 질문 160개 가운데 159개를 규정 쪽으로 보냈다. 그 뒤 틀린 17개 가운데 15개를 고쳤다.
- **사정을 함께 적은 질문** — 묻는 마디가 말한 날·식당·끼니를 따른다. 「매일 돈까스만 먹어서 질렸어, 오늘 학식 뭐야?」에는 오늘 것만 답한다. 묻는 마디가 말하지 않은 것은 사정에서 가져온다. 「내일 시험인데 아침밥 뭐 나와?」에는 내일 아침을 답한다.
  사정에 나온 날이 묻는 날이 아닐 때도 있다. 지난 일(「토요일에 이사했는데」), 남은 날수(「시험 2일 남았는데」), 마감일(「금요일까지 과제인데」)에 나온 날은 쓰지 않는다. 「내일 시험인데 저녁 뭐 나와?」에는 오늘 저녁을 답한다.
  다른 일을 말하고 때나 곳만 물은 글(「전과하고 싶은데 언제 해?」)은 앞에서 식단을 물었어도 규정 쪽으로 보낸다.
- **이어 묻기** — 앞 질문(`previous_questions`)이 식단을 물은 것이면 「내일은?」, 「기숙사는?」, 「몇 시까지 해?」처럼 바뀐 것만 말해도 나머지를 앞 질문에서 가져온다. 앞에 붙은 「헐」, 「별로네」 같은 말은 떼고 읽는다. 다른 일을 물으면 이어지지 않는다. 「도서관 몇 시까지 해?」 다음의 「일요일 저녁은?」도 도서관을 물은 것으로 본다. 이때 무엇으로 이해했는지를 `understood_question`(예: 「12월 29일 · 기숙사 식당 · 저녁 · 식단」)으로 알린다.
- **답의 내용** — 날을 말하지 않으면 오늘, 식당을 말하지 않으면 여섯 곳 모두다. 이번 주와 다음 주만 답하고, 그 밖의 날은 확인할 수 없다고 적는다. 음식 이름은 학교가 쓴 한국어 그대로 옮긴다.
  음식이 없는 까닭은 다섯 가지로 나누어 적는다. 쉬는 날, 식단 칸이 빈 날, 학교가 그 주의 식단을 올리지 않은 곳, 다음 주 식단을 아직 확인할 수 없는 곳, 서버가 읽지 못한 곳이다. 읽지 못한 곳은 자리와 운영 시간을 대신 적는다. 끝줄에는 언제 읽은 식단인지를 적는다.
- **응답의 모양** — 여섯 필드가 그대로다. `answered`는 `true`, `citations`는 빈 목록, `personalized`는 `false`다. 조각 전송은 `meta`, `answer`, `done` 차례로 온다.
- **서식** — `answer_format`이 `"markdown"`이면 식당 이름을 굵게 쓰고 끼니를 목록(`- `)으로 적는다. 아니면 같은 글을 「· 」 줄로 적는다.

### Response

```json
{
  "session_id": "uuid",
  "answer": "전과는 2학년 이상, 직전 학기 평점 2.5 이상일 때 신청할 수 있습니다. ...",
  "citations": [
    {
      "article_path": "제30조(전과) ①",
      "section": "제2장 제5절 전과",
      "document": "학사운영규정",
      "effective_date": "2025-03-01",
      "snippet": "전과는 2학년 이상인 학생으로서 ...",
      "source_url": "https://..."
    }
  ],
  "answered": true,
  "personalized": false,
  "latency_ms": { "retrieval": 120, "generation": 1450, "total": 1610 }
}
```

| 필드 | 설명 |
|---|---|
| `citations` | **항상 포함.** 비어 있으면 `answered`는 반드시 `false`. `record`가 있는 답만 예외다. 근거가 규정이 아니라 학생의 기록이라 조문이 없어도 `true`다 |
| `citations[].section` | 조가 놓인 장과 절. 제목이 같은 조가 어디 이야기인지 알려 준다(「제13장 제2절 계절수업」). 바깥 장은 번호만 적는다. 장·절이 없는 문서와 부칙의 조에는 이 필드가 없다(2026-12-28) |
| `citations[].applies_to` | 조문에 든 기준이 누구부터 적용되는지 알려 주는 문장들. 아래 [적용 대상](#적용-대상)을 본다. 알려 줄 것이 없으면 이 필드가 없다 |
| `answered` | 근거 기반 답변 성공 여부 |
| `personalized` | 학적 데이터를 실제로 사용했는지. [내 기록으로 답하기](#내-기록으로-답하기)일 때만 `true` |
| `record` | [내 기록으로 답하기](#내-기록으로-답하기)일 때만 있다. 그 밖의 응답에는 이 필드가 없다 |
| `latency_ms` | 단계별 지연. 평가 지표 수집용 |

### 적용 대상

새 기준은 규정 맨 뒤의 「부칙」에 적힌 학생부터 적용된다. 서버가 읽는 규정 글에는 부칙이 없어서, 지금도 학생에게 닿는 것만 골라
우리 말로 적어 둔 목록([`applies_to.py`](../app/services/applies_to.py))을 둔다. 근거 조문에 그 기준이 들어 있으면 함께 보낸다.

```json
{
  "article_path": "제3조(별지기 자격)",
  "snippet": "1. 별빛 훈련 7회 …",
  "applies_to": ["별빛 훈련 7회는 2098학년도 신입생부터 적용됩니다."]
}
```

위 값은 지어낸 것이다. 문장은 요청의 `lang`에 맞춰 보내고, 질문이 물은 기준을 앞에 둔다. AI가 꺼져 있어도 같고, 스트림의 `meta`와 [내 기록으로 답하기](#내-기록으로-답하기)의
근거에도 담는다. 화면은 이 값을 조문과 다른 칸에 보인다. 규정에서 옮긴 글이 아니라 우리가 풀어 쓴 글이기 때문이다.

### 답변 불가 응답

```json
{
  "answer": "해당 내용은 보유한 규정 문서에서 확인할 수 없습니다. 학사지원팀(054-478-XXXX)으로 문의해 주세요.",
  "citations": [],
  "answered": false
}
```

답변 불가 응답도 성공 응답과 같은 모든 필드(`session_id`, `answer`, `citations`, `answered`, `personalized`, `latency_ms`)를 항상 포함한다. 위 예시는 달라지는 값만 보인 것이다.

**설계 원칙: 근거가 없으면 답을 만들지 않는다.** 이 경로가 정상 동작해야 시스템을 신뢰할 수 있다.

---

## POST /chat/stream

`POST /chat`과 같은 요청 본문을 받아 답을 조각 전송(SSE, Server-Sent Events)으로 흘려보낸다. 조각 전송은 서버가 응답 하나를 닫지 않고 글자를 조금씩 보내는 방식이다. 수도꼭지를 틀어 두고 물을 받는 것과 같다.

- 응답 헤더: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`.
- 이벤트 하나는 `event: 이름` 줄, 한 줄짜리 JSON인 `data:` 줄, 빈 줄로 이룬다.
- 요청 형식 오류는 스트림을 열지 않고 `POST /chat`과 같은 400 고정 문구를 돌려준다.

| 이름 | `data` 모양 | 규칙 |
|---|---|---|
| `meta` | `{"answered":true,"citations":[…],"session_id":"…","personalized":false}` | 항상 첫 이벤트. `citations`는 `POST /chat`과 같은 모양. 보류면 `answered:false`와 빈 목록. 이어 묻는 질문을 고쳐 썼거나 식단을 이어 물었을 때만 `understood_question`을, 내 기록으로 답했을 때만 `record`를 더한다 |
| `thinking` | `{"text":"…"}` | `mode:"deep"`에서만 보낸다. 모델이 쓴 생각 원문이라 영어일 수 있다 |
| `answer` | `{"text":"…","replace":false}` | 이어 붙인다. `replace:true`면 그때까지 그린 답을 지우고 새로 쓴다 |
| `notice` | `{"text":"AI 답변을 만들지 못해 근거 조문만 보여 드려요"}` | 대체 답일 때 한 번 |
| `done` | `{"latency_ms":{"retrieval":0,"generation":0,"total":0}}` | 정상·보류·대체의 마지막 |
| `error` | `{"code":"stream_failed","message":"답변을 받지 못했어요"}` | 예상하지 못한 오류. 고정 문구만 싣는다 |

| 상황 | 이벤트 순서 |
|---|---|
| AI 답 | `meta` → (`thinking`…) → `answer`… → `done` |
| AI 꺼짐 보류 | `meta` → `answer`(보류 안내) → `done` |
| AI 꺼짐, 연결 실패, 시간 초과, 200이 아닌 응답, 깨진 데이터, 빈 답, 자리 대기 만료 | `meta` → (`answer`…) → `answer`(조문 원문, 앞서 보낸 답이 있으면 `replace:true`) → `notice` → `done` |
| 검색이 연결되지 않은 임시 응답 | `meta` → `answer`(지금 답) → `done` |
| 내 기록으로 답하기 | `meta`(`personalized:true`, `record`) → `answer`(답 전체) → `done` |

- `mode:"fast"`는 위쪽 서버에 `reasoning_effort:"none"`을 보내고, `"deep"`은 이 필드를 보내지 않는다. `fast`에서 생각 조각이 와도 버린다.
- AI에는 시스템 지시, 근거 조문(규정명·조 번호·본문), 질문만 보낸다. 앞 질문은 이어 묻는 질문을 고쳐 쓰는 호출에만 싣고, 앞 답과 학적 정보는 어느 호출에도 보내지 않는다. 지시 내용은 [프롬프트 설계](PROMPTING.md#ai-답변-지시)에 있다.
- 브라우저가 연결을 끊으면 서버가 위쪽 요청과 자리 대기를 취소하고 동시 호출 자리를 돌려준다.
- 화면은 모르는 이벤트 이름을 무시하고, `done` 없이 끝난 연결은 실패로 본다.

---

### AI 보류와 안내 응답

완성된 답의 앞뒤 공백을 정리한 뒤 `규정 문서에서 근거를 찾지 못했어요`로 시작하면
뒤 권유 문장도 버린다. SSE(답 조각 전송)는 기존 보류 문구를 `answer`의 `replace:true`로
교체하고 `done`에 `answered:false`를 더한다. JSON은 기존 보류 문구와 `answered:false`,
`citations:[]`를 반환하며 notice가 없다. 중간에 등장하는 문장은 보류 판정에 쓰지 않는다.
`en`·`zh`·`hi` 요청의 일반 답은 그 언어의 보류 문장으로 시작하거나 답에 조 번호가 없을 때도 같은 보류 응답으로 끝낸다
(`PROMPTING.md`의 「외국어 일반 답의 보류」).

AI가 켜진 채팅에서 후보가 없으면 질문만 보내 안내 모드로 한 번 호출한다.
테크모라는 금오공대 학사 안내 도우미가 한두 문장으로 인사·연결 확인에 답하고 졸업 요건,
학사 일정, 규정 질문을 안내한다. 학사 질문에는 근거 없음과 구체적인 재질문 또는
학사지원실 확인을 권한다. 규정 내용·숫자·날짜·기간을 지어내지 않고 마크다운을 쓰지 않는다.
조문 구획·이전 대화·학적 정보는 보내지 않는다.

| 경우 | meta | done 추가 필드 | JSON 추가·변경 필드 |
|---|---|---|---|
| 일반 AI 답 | `answered:true`, 근거 목록 | 없음 | 없음 |
| AI 보류 | `answered:true`, 근거 목록 | `answered:false` | `answered:false`, `citations:[]` |
| 안내 성공 | `answered:false`, `[]` | `answered:false`, `guided:true` | `answered:false`, `citations:[]`, `guided:true` |
| 안내 실패·빈 답·보류 판정 | `answered:false`, `[]` | `answered:false` | `answered:false`, `citations:[]` |
| AI 꺼짐 | 기존 값 | 없음 | 기존 값 |

모든 done에는 `latency_ms`가 있다. `guided:true`는 안내 성공과 보류를 구분하는 새 필드이며
성공에만 포함한다. 안내 응답에는 notice가 없다. 실패하면 기존 보류 문구를 쓴다.
화면은 done의 answered가 boolean이면 최종 상태에 적용한다. 안내 성공은 근거 없이
받은 글을 일반 말풍선으로 표시하며 기록에는 `answered:false`, `guided:true`를 남긴다.
화면 PR을 먼저 병합한다.

일반·안내는 동시 호출 4개, 시간 제한, 끊김 취소·자리 반환, 기록 금지, fast/deep 처리를
공유한다. 질문 500자까지 전송하며 501자 이상은 자르지 않고 전송을 생략한다.
일반 경로는 첫 조문 원문·notice, 안내 경로는 기존 보류 문구로 끝낸다.
AI 꺼짐과 검색 미연결 상태는 기존 동작을 유지한다.

## GET /health

기동 확인. 검색 인덱스 로드 여부까지 포함한다.

```json
{ "status": "ok", "index_loaded": true, "chunk_count": 4821 }
```

---

## GET /demo-students

화면에서 고를 수 있는 가상 학생 목록을 읽는다. 전체 주소는 `/api/v1/demo-students`이다. 요청 본문은 받지 않는다. 조회 조건은 [화면 언어](#화면-언어-lang) `lang` 하나만 받는다(`label`·`scenario`가 그 언어로 온다).

목록은 식당 앞 진열장의 음식 모형과 같다. 모형 일곱 개를 미리 만들어 두고 손님은 그중 하나를 가리키기만 한다. 실제 학생의 기록은 여기에 없다.

```json
{
  "students": [
    { "id": "demo-d02", "label": "가상 학생 D02", "scenario": "졸업 요건에 가까움", "is_fictional": true },
    { "id": "demo-d03", "label": "가상 학생 D03", "scenario": "학점이 많이 남음", "is_fictional": true },
    { "id": "demo-d04", "label": "가상 학생 D04", "scenario": "비교과 점수 부족", "is_fictional": true },
    { "id": "demo-d05", "label": "가상 학생 D05", "scenario": "2학년 · 계획대로", "is_fictional": true },
    { "id": "demo-d06", "label": "가상 학생 D06", "scenario": "2학년 · 재수강 필요", "is_fictional": true },
    { "id": "demo-d07", "label": "가상 학생 D07", "scenario": "2학년 · 필수 밀림", "is_fictional": true },
    { "id": "demo-d08", "label": "가상 학생 D08", "scenario": "2학년 · 학사경고", "is_fictional": true }
  ]
}
```

| 필드 | 값 |
|---|---|
| `id` | 졸업 요건 진단 주소의 `student_id`에 그대로 넣는 고정 값 |
| `label` | 화면에 보일 이름. 가상임이 드러나는 표기만 쓴다 |
| `scenario` | 그 학생이 보여 주는 상황 한 줄 |
| `is_fictional` | 항상 `true` |

- 배열 순서는 위 예시로 고정한다.
- `demo-d05`~`demo-d08`은 과목별 이수 내역이 있는 2025학년도 입학 가상 학생이다(D05~D07은 2026-12-22, 학사경고 상태인 D08은 2026-12-28). 졸업 요건 진단 응답에 과목별 진단(`courses`)이 함께 온다.
- 앞의 세 명(`demo-d02`~`demo-d04`)은 같은 졸업 기준을 쓰고 이수 내역만 다르다. `demo-d03`·`demo-d04`는 [졸업 요건 진단 기준표](GRADUATION_RULES.md)의 회귀 검증 사례 D03·D04와 이름만 비슷한 다른 기록이다.
- 서버는 누가 어느 학생을 골랐는지 저장하지 않는다. 브라우저에 남기는 작은 기록(쿠키)도 내려보내지 않는다.
- 이 주소는 읽기 전용이다. 데이터를 보내는 요청(POST)은 `405`다.

---

## POST /demo-login

학번과 비밀번호를 시연 계정 일곱 개와 견주고, 맞으면 가상 학생 한 명을 돌려준다. 전체 주소는 `/api/v1/demo-login`이다.

전시장 입구의 방명록 책상과 같다. 미리 만들어 둔 이름표 일곱 장 중 하나와 글자가 똑같을 때만 그 이름표를 내준다. 누가 받아 갔는지는 적어 두지 않는다.

- 학교 인증과 연결하지 않는다. 비밀번호는 화면이 채워 주는 공개 값이다.
- 서버는 로그인 상태를 기억하는 값(세션·토큰·쿠키)을 만들지 않는다. 화면이 응답의 `student.id`를 받아 [졸업 요건 진단](#get-graduation-demo)·[학적 기록](#get-student-record) 주소와 [질문](#post-chat) 본문의 `student_id`에 넣는다.
- 값은 요청 본문에만 싣는다. 주소 뒤에 붙인 값은 [화면 언어](#화면-언어-lang) `lang` 말고는 읽지 않는다. `lang`은 돌려줄 학생의 `label`·`scenario` 언어만 바꾸고, `401` 문구는 어느 언어에서나 같다.

### Request

```json
{ "student_number": "20990002", "password": "demo-d02-pass" }
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `student_number` | string | 시연 학번. 숫자 여덟 자리를 문자열로 보낸다. 64자까지 |
| `password` | string | 시연 비밀번호. 64자까지 |

| 학번 | 비밀번호 | 학생 `id` | 상황 |
|---|---|---|---|
| `20990002` | `demo-d02-pass` | `demo-d02` | 졸업 요건에 가까움 |
| `20990003` | `demo-d03-pass` | `demo-d03` | 학점이 많이 남음 |
| `20990004` | `demo-d04-pass` | `demo-d04` | 비교과 점수 부족 |
| `20990005` | `demo-d05-pass` | `demo-d05` | 2학년 · 계획대로 |
| `20990006` | `demo-d06-pass` | `demo-d06` | 2학년 · 재수강 필요 |
| `20990007` | `demo-d07-pass` | `demo-d07` | 2학년 · 필수 밀림 |
| `20990008` | `demo-d08-pass` | `demo-d08` | 2학년 · 학사경고 |

시연 학번은 실제 학번처럼 2로 시작하는 여덟 자리다. 실제 학생과 겹치지 않게 입학연도가 없는 2099를 쓴다.

실제 학번이 서버로 나가지 않게 화면과 서버가 함께 막는다. 화면은 입력한 학번이 위 일곱 개 중 하나일 때만 요청을 보내고, 아니면 보내지 않은 채 `401`과 같은 문구를 보인다. 서버는 받은 학번과 비밀번호를 기록하거나 저장하지 않는다.

### Response

`student`는 [학생 목록](#get-demo-students)의 한 명과 같은 값이다.

```json
{
  "student": { "id": "demo-d02", "label": "가상 학생 D02", "scenario": "졸업 요건에 가까움", "is_fictional": true }
}
```

| 상황 | 응답 |
|---|---|
| 학번과 비밀번호가 한 계정과 글자 그대로 같음 | `200`과 위 본문 |
| 계정과 맞지 않음 | `401`과 `{"detail": "학번 또는 비밀번호가 맞지 않아요"}` |
| 요청 형식이 틀림 | `400`과 아래 [에러](#에러) 구역의 고정 문구 |

- **`401`인 값** — 빈 문자열, 앞뒤 공백이 붙은 값, 대소문자가 다른 값, 다른 계정의 비밀번호. 서버는 값을 다듬지 않는다. 학번과 비밀번호 중 어느 쪽이 틀렸는지 알려 주지 않는다.
- **`400`인 값** — 65자 이상인 값, 문자열이 아닌 값(숫자로 보낸 학번 포함), 빠진 필드, 약속에 없는 필드, 읽을 수 없는 본문.
- 한글이나 전각 숫자처럼 영문·숫자가 아닌 글자를 보내도 `401`로 답한다.
- 모든 응답에 쿠키(`Set-Cookie`)가 없다. `200`과 `401`에는 응답을 보관하지 말라는 `Cache-Control: no-store`를 붙인다.
- 응답 본문에 받은 학번과 비밀번호를 되돌려 적지 않는다.
- 조회 요청(GET)은 `405`다.

---

## GET /graduation-demo

가상 학생의 컴퓨터공학전공 졸업 요건 진단 결과를 읽는다. 요청 본문은 받지 않는다. `demo-d02`~`demo-d04`는 2023학년도 입학 기준의 학점 합계 판정이고,
`demo-d05`~`demo-d08`은 2025학년도 이후 입학 기준의 과목별 진단이다(아래 「과목별 진단」).
전체 주소는 `/api/v1/graduation-demo?student_id=demo-d03`처럼 쓴다. [졸업 요건 진단 기준표](GRADUATION_RULES.md)

| `student_id` | 응답 |
|---|---|
| 목록에 있는 값 | 그 학생의 결과. `profile.id`가 요청한 값과 같다 |
| 생략 | `demo-d02`의 결과 |
| 목록에 없는 값 (빈 값, 대소문자가 다른 값 포함) | `404`와 `{"detail": "가상 학생을 찾을 수 없습니다."}`. 다른 학생으로 바꿔 답하지 않고, 받은 값을 본문에 되돌려 적지 않는다 |

| 학생 | 드러나는 결과 |
|---|---|
| `demo-d02` | 학점 다섯 항목 충족. 진로상담 1회와 마일리지 20점 부족 |
| `demo-d03` | 총학점 46학점, 전공 30학점, 졸업논문·과제 부족. 마일리지는 충족이라 `biskit_recommendations`가 `null` |
| `demo-d04` | 학점 다섯 항목 충족. 마일리지 120점 부족이고 추천의 `shortfall_points`도 120 |
| `demo-d05` | 네 학기 70학점, 평점평균 3.74. 편성 학기가 지난 필수 과목을 모두 이수 |
| `demo-d06` | 네 학기 64학점, 평점평균 2.40. 자료구조가 F로 남아 재수강 필요 1과목. 확률및통계는 재수강으로 F가 취소됨 |
| `demo-d07` | 네 학기 67학점, 평점평균 3.74. 편성 학기가 지났는데 듣지 않은 필수 과목 5개 |
| `demo-d08` | 네 학기 58학점, 평점평균 1.87. 자료구조와 인공지능이 F로 남아 재수강 필요 2과목. 선형대수학은 재수강으로 F가 취소됨. 학사경고는 [학적 기록](#get-student-record)에만 나온다 |

기준이 확인되지 않은 전공필수 과목(`required_courses`)은 `demo-d02`~`demo-d04` 세 명 모두 `needs_check`다. 이 주소도 쿠키를 내려보내지 않는다.

`student_id` 말고 [화면 언어](#화면-언어-lang) `lang`도 받는다. 예: `/api/v1/graduation-demo?student_id=demo-d05&lang=en`.

- `profile`은 `id`, `label`, `department`, `admission_year`, `admission_type`, `track`, `is_fictional`을 담는다.
- `items`는 `total_credits`(학점), `major_required`(전공필수), `extracurricular`(비교과) 순서다.
- 학점의 `details`는 `credits_total`, `general_required`, `general_elective`, `msc`, `major` 순서다.
- 전공필수의 `details`는 `required_courses`, `thesis` 순서다. 비교과는 `career_education`, `counseling`, `mileage` 순서다.
- 상위와 세부 행은 `id`, `label`, `status`, `current`, `required`, `shortfall`, `reason`, `basis`를 담는다. `details`는 상위 행에만 있다.
- 상태는 `met`(충족), `short`(부족), `needs_check`(확인 필요) 중 하나다. 부족이면 `shortfall`을, 확인 필요면 `reason`을 채운다. 표시할 값이 없으면 `null`로 돌려준다.
- 상위 행은 부족, 확인 필요, 충족 순으로 세부 상태를 반영한다. 상위 부족량은 부족한 세부 행의 수다.
- 근거에는 `applied_rule`, `source_title`, `source_url`, `checked_on`이 있다. 적용 기준 문구는 항상 있고, 출처 정보는 확인한 값만 채운다.

### 과목별 진단

`demo-d05`~`demo-d08`의 응답은 `items`의 구성이 다르고 `courses`가 함께 온다. 나머지 학생의 `courses`는 `null`이다.
기준은 「2026학년도 교육과정 운영기준 및 편성표」의 컴퓨터공학전공 장 가운데 2025학년도 이후 입학자에게 적용하는 부분이다([졸업 요건 진단 기준표](GRADUATION_RULES.md)의 「과목별 진단 기준」).

- `items`는 `total_credits`(학점), `course_requirements`(필수 과목), `major_paths`(전공 이수요건), `other`(그 밖의 요건) 순서다.
- 학점의 `details`는 `credits_total`, `general_basic`, `general_foundation`, `general_elective`, `basic_major` 순서다.
- 필수 과목의 `details`는 `general_basic_courses`, `general_foundation_courses`, `major_required_courses` 순서다. 부족하면 `shortfall`에 남은 과목 이름을 적는다.
- 전공 이수요건의 `details`는 `total_major`, `system_software`, `application_software` 순서다. 셋 가운데 하나가 충족이고 기본전공(40학점과 필수 10과목)도 채웠을 때 상위 행이 충족이다. 심화전공은 학점과 선택필수 과목 수를 모두 채워야 충족이다.
- 그 밖의 요건(`other`)의 `details`는 `thesis_extracurricular` 하나이고 늘 `needs_check`다. 졸업논문·비교과는 이 진단에 넣지 않았다. 비교과 점수는 [학적 기록](#get-student-record)이 센다. `biskit_recommendations`는 `null`이다.

| `courses`의 필드 | 값 |
|---|---|
| `summary` | `standing`(마친 학기), `next_term`(다음 학기), `earned_credits`, `required_credits`, `gpa`(평점평균, 소수 둘째 자리 문자열. 기록이 없으면 `null`), `behind`(편성 학기가 지났는데 듣지 않은 필수 과목 수), `retake`(마지막 성적이 F인 필수 과목 수) |
| `sections` | 필수 과목 묶음 셋(`general_basic`, `general_foundation`, `major_required`). 묶음마다 `label`, `done`, `total`, `courses`, `basis` |
| `paths` | 전공 이수요건을 채우는 길 셋. `status`, `credits_earned`, `credits_required`, 심화전공이면 `choice_done`, `choice_required`와 선택필수 과목 `courses` |
| `terms` | 학기별 이수 내역. 과목마다 `code`, `name`, `credits`, `grade`, `replaced`(재수강으로 취소된 성적) |

과목 한 줄은 `code`, `name`, `credits`, `planned`(편성 학년·학기), `status`, `taken`, `grade`, `prerequisite`, `prerequisite_met`을 담는다.

| `status` | 뜻 |
|---|---|
| `done` | 이수 |
| `retake` | 마지막 성적이 F라 다시 들어야 함 |
| `behind` | 편성 학기가 지났는데 듣지 않음 |
| `upcoming` | 편성 학기가 아직 오지 않음 |
| `open` | 골라 듣는 과목(심화전공 선택필수) 가운데 아직 이수하지 않음. 들었지만 F인 과목도 여기에 든다 |

- 같은 과목을 여러 번 들었으면 가장 늦은 학기의 성적 하나만 인정한다. 마지막 성적이 F면 앞선 합격도 인정하지 않는다.
- 평점평균은 인정한 성적만으로 계산한다(A+ 4.5부터 F 0까지).
- `prerequisite`는 아직 이수하지 않은 과목에 선수과목이 있을 때만 채운다. 응답에 나오는 과목(필수와 선택필수)에만 적으므로, 심화전공의 선택 과목인 커널및시스템프로그래밍의 선수과목은 나오지 않는다. 선수과목보다 먼저 들은 과목을 따로 알리지도 않는다.

### 비교과 프로그램 추천

`biskit_recommendations`는 졸업 요건 진단에서 교내 비교과 시스템(BISKIT) 마일리지 부족량을 확인했을 때 채운다. 마일리지가 충족됐거나 부족량을 모르면 `null`이다.

| 필드 | 값 |
|---|---|
| `shortfall_points` | 졸업 요건 진단 표와 같은 부족량. 1 이상 정수 |
| `listed_on` | 공개 목록 확인일 (`2026-11-13`) |
| `evaluated_at` | 한국 표준시 기준 판정 시각. 예: `2026-11-13T09:00:00+09:00` |
| `portal_url` | `https://biskit.kumoh.ac.kr/` |
| `programs` | 신청 마감일이 빠른 순서의 배열. 후보가 없으면 빈 배열 |

| 프로그램 필드 | 값 |
|---|---|
| `title`, `audience` | 공지 제목과 신청 대상 |
| `eligibility` | `eligible`(대상에 해당) 또는 `needs_check`(재학 상태 확인 필요) |
| `apply_until` | 신청 마감일 |
| `deadline_status` | `open`(모집 기간 중) 또는 `needs_check`(마감 시각이 공개되지 않은 마감일 당일) |
| `event_on` | 행사일 또는 `null` |
| `mileage_status` | `published`(점수 공개), `announced`(지급만 공지), `undisclosed`(미공개) |
| `mileage_points` | 점수가 공개됐으면 정수, 그 외에는 `null` |
| `notice_url` | 학교 도메인의 공식 HTTPS 공지 주소 또는 `null` |
| `application_url` | 해당 프로그램과 대조해 확인한 학교 도메인의 HTTPS 신청 주소 또는 `null` |
| `login_required` | 신청에 BISKIT 로그인이 필요하면 `true` |

신청 대상이 다르거나 모집 기간 밖인 프로그램은 제외한다. 접수 상태와 정원은 공식 페이지에서 확인한다.

---

## GET /student-record

로그인한 가상 학생의 학적 기록을 읽는다. 전체 주소는 `/api/v1/student-record?student_id=demo-d08`처럼 쓴다. 요청 본문은 받지 않는다.

가계부와 같다. 학기별 성적을 더해 합계를 내고, 졸업 요건과 견주어 모자란 곳과 채우는 법을 적는다. 성적·비교과 점수는 모두 꾸민 값이고 실제 학생의 기록이 아니다.
숫자는 모두 서버의 코드가 세며, 같은 학생의 [졸업 요건 진단](#get-graduation-demo)와 어긋나지 않는다. 기준은 [졸업 요건 진단 기준표](GRADUATION_RULES.md)에 있다.

| 요청 | 응답 |
|---|---|
| `student_id`가 목록에 있는 값 | `200`과 아래 본문 |
| 목록에 없는 값 (빈 값, 대소문자가 다른 값 포함) | `404`와 `{"detail": "가상 학생을 찾을 수 없습니다."}` |
| `student_id` 생략 | `400`과 아래 [에러](#에러) 구역의 고정 문구. 졸업 요건 진단과 달리 기본 학생이 없다 |

`student_id` 말고 [화면 언어](#화면-언어-lang) `lang`도 받는다. `200`과 `404`에 `Cache-Control: no-store`를 붙이고, 쿠키는 내려보내지 않는다.

```json
{
  "profile": { "id": "demo-d08", "label": "가상 학생 D08", "scenario": "2학년 · 학사경고", "department": "컴퓨터공학전공", "admission_year": 2025, "admission_type": "일반 신입학", "track": "주전공 단일", "standing": "2학년 2학기까지 이수", "next_term": "2027학년도 1학기", "is_fictional": true },
  "headline": "졸업까지 6가지가 부족합니다: 총학점 72학점, 전공 44학점, 전공필수 5과목, 교양 7학점, 비교과 마일리지 880점, 평점평균 0.13.",
  "summary": { "earned_credits": 58, "required_credits": 130, "gpa": "1.87", "required_gpa": "2.00", "gpa_scale": "4.50" },
  "axes": [
    { "key": "total_credits", "label": "총학점", "earned": 58, "required": 130, "unit": "학점", "required_text": "130학점", "progress_text": "58/130학점", "ratio": 0.446, "short": true }
  ],
  "shortages": [
    {
      "key": "major_required", "label": "전공필수", "progress_text": "5/10과목", "missing_text": "5과목",
      "how": "남은 필수 과목은 …입니다. 다음 학기(2027학년도 1학기)에는 자료구조(GA3006), 운영체제(GA3020)부터 신청하세요. …",
      "parts": [],
      "courses": [{ "code": "GA3006", "name": "자료구조", "credits": 3, "planned": "2학년 1학기", "status": "retake", "next_term": true }],
      "action": "department_notices"
    }
  ],
  "met": [],
  "unchecked": [{ "key": "thesis", "label": "졸업논문", "reason": "이 기록에 결과가 없습니다. 학과에 확인하세요." }],
  "warning": {
    "status": "current", "headline": "지금 학사경고 상태입니다. 통산 2회, 연속 2회입니다.", "total": 2, "consecutive": 2,
    "terms": [{ "id": "2026-1", "label": "2026학년도 1학기", "gpa": "1.50" }, { "id": "2026-2", "label": "2026학년도 2학기", "gpa": "1.50" }],
    "threshold": "1.75", "dismissal_total": 4, "credit_cap": 15,
    "steps": ["성적 확정일부터 수강신청 전날까지 학생상담센터(학생회관 202호)나 AX교수학습센터에서 한 번 이상 상담받아야 합니다."],
    "basis": [{ "applied_rule": "학사 공통 기준", "source_title": "국립금오공과대학교 학칙 제41조, 제57조", "source_url": "https://…", "checked_on": "2027-01-01" }]
  },
  "terms": [
    {
      "id": "2026-2", "label": "2026학년도 2학기", "credits_taken": 15, "credits_earned": 12, "gpa": "1.50", "warned": true,
      "courses": [{ "code": "LA0513", "name": "선형대수학", "kind": "general_foundation", "kind_label": "학문기초", "credits": 3, "grade": "C0", "retake": true, "replaced": false }]
    }
  ],
  "actions": [{ "key": "counseling_center", "label": "학생상담센터 열기", "url": "https://consult.kumoh.ac.kr/" }],
  "basis": [{ "applied_rule": "학사 공통 기준", "source_title": "국립금오공과대학교 학칙 제53조, 제56조, 제64조", "source_url": "https://…", "checked_on": "2027-01-01" }]
}
```

위 예시는 목록마다 한두 개만 보인 것이다.

| 필드 | 값 |
|---|---|
| `profile` | 학생 목록의 이름표와 소속. `standing`은 마친 학기, `next_term`은 다음 정규학기 |
| `headline` | 모자란 요건과 양을 한 문장으로. 모자란 것이 없으면 「확인한 졸업 요건을 모두 채웠습니다.」 |
| `summary` | 인정 학점과 전체 평점평균. 평점평균은 소수 둘째 자리 문자열이다 |
| `axes` | 육각형 그래프의 축. 늘 여섯 개이고 순서가 고정이다 |
| `shortages` | 모자란 요건. `axes`의 순서를 따르고 졸업논문(`thesis`)이 맨 뒤다 |
| `met` | 채운 요건의 이름 |
| `unchecked` | 기록이나 기준을 확인하지 못해 판정하지 않은 요건과 까닭. 채웠다고도 모자라다고도 하지 않는다 |
| `warning` | 학사경고 |
| `terms` | 학기별 성적. 오래된 학기부터 |
| `actions` | 바로 갈 곳. 모자란 요건의 `action`을 겹치지 않게 모으고, 지금 학사경고 상태면 `counseling_center`를 더한다 |
| `basis` | 판정에 쓴 근거. 졸업 요건 진단의 `basis`와 같은 모양이다 |

축의 열쇠는 입학연도에 따라 다르다. `demo-d02`~`demo-d04`는 `total_credits`, `major`, `general`, `career`, `extracurricular`, `gpa`이고,
`demo-d05`~`demo-d08`은 `career` 자리 대신 `major` 뒤에 `major_required`가 있다. 2023학년도 입학자의 전공필수 전체 목록은 확인하지 못했고, 2025학년도 입학자의 진로상담은 기록이 없기 때문이다.

- `earned`·`required`는 숫자이고, 화면에는 `progress_text`(`58/130학점`)나 `required_text`(`130학점`)를 그대로 보인다. `unit`은 평점평균에서 빈 글이다.
- `ratio`는 0부터 1까지의 값이다. 필요한 값을 넘겨도 1이고, 소수 셋째 자리까지만 남기고 버리므로 `short`가 `true`인 축은 1이 되지 않는다.
- `shortages`의 `how`는 무엇으로 채우는지 적은 글, `parts`는 영역마다의 진행(축과 같은 뜻의 `ratio`가 있어 화면이 같은 막대를 그린다. `missing_text`가 `null`이면 채운 영역이다), `courses`는 남은 필수 과목, `action`은 `actions`의 `key`이거나 `null`이다. 졸업논문은 양이 없어 `progress_text`와 `missing_text`가 `null`이다.
- `courses`의 `status`는 [과목별 진단](#과목별-진단)의 `retake`·`behind`·`upcoming`과, 전공필수 목록을 확인하지 못한 입학연도의 `open`이다. `next_term`은 다음 학기에 바로 신청할 수 있는지다(열리는 학기, 편성 학년, 선수과목을 본다).
- `kind`는 `major_required`, `major_elective`, `general_required`, `msc`, `general_basic`, `general_foundation`, `general_elective`, `free_elective` 중 하나다. 골라 들은 교양선택·일반선택 과목의 이름도 학교 교육과정 책자에 있는 것만 쓴다(`api/app/services/elective_courses.py`).
- `credits_taken`은 그 학기에 신청한 학점, `credits_earned`는 F와 재수강으로 취소된 과목을 뺀 학점이다. `credits_earned`를 모두 더하면 `summary.earned_credits`와 같다.
- `retake`는 앞에 들은 과목을 다시 들은 기록, `replaced`는 재수강으로 취소된 성적이다. 취소된 성적은 전체 평점평균에서 빠지고 그 학기의 `gpa`에는 남는다.
- `warning.status`는 `current`(마지막 학기에 받음), `past`(예전에 받음), `none` 중 하나다. `total`은 통산, `consecutive`는 마지막 학기까지 이어진 횟수다. `threshold`보다 낮은 학기가 `warned`다. `credit_cap`은 다음 학기 수강신청이 제한될 수 있을 때만 숫자이고, `steps`는 해야 할 일과 알아 둘 일이다.
- `actions`의 `key`는 `biskit`, `department_notices`, `counseling_center` 중 하나다. 주소는 [공식 출처 목록](OFFICIAL_SOURCES.md)에 있는 것만 쓴다.

---

## POST /photo-input, POST /poster-lookup

채팅에 첨부한 사진 한 장의 바이트를 그대로 보낸다. `Content-Type`은 `image/jpeg` 또는 `image/png`를 쓴다. 기존 `/poster-lookup`도 같은 처리 함수와 응답 형식을 쓴다.

서버는 두 주소의 사진 요청을 본문을 읽기 전부터 한 건씩 처리한다. 파일명을 받지 않으며 사진과 판독문을 저장하거나 로그에 남기지 않는다.

제목 단서와 행사일이 맞거나, 사진 속 정사각형 격자 코드(QR, Quick Response)가 등록된 공식 공지·신청 주소와 일치해 행사 하나로 좁혀지면 행사 정보를 돌려준다. 후보가 충돌하면 행사 확인을 보류한다. 서버는 사진 속 코드에서 읽은 주소를 열지 않고 응답에도 싣지 않는다. 행사 카드의 링크는 확인된 행사 정보에서 가져온다.

| 필드 | 의미 |
|---|---|
| `event_match` | 행사 확인 `confirmed` 또는 확인 필요 `needs_check` |
| `identified_by` | 행사 일치에 사용한 단서. 사진 글자 `text`, 공지 QR `qr_notice`, 프로그램 QR `qr_program` |
| `reasons` | 단서 부족 `no_readable_clue`, 후보 충돌 `ambiguous_event`, 마감 불일치 `deadline_mismatch`, 마감 당일 `deadline_day`, 글자 판독 불가 `text_reader_unavailable` |
| `event` | 확인된 행사 정보. 행사 확인이 필요하면 `null` |
| `recognized_text` | 사진에서 읽은 글자. QR에서도 읽은 주소는 제외하며, 판독문이 없으면 빈 문자열 |

행사 정보는 `title`, `event_date`, `official_deadline`, `poster_deadline`, `application_state`, `mileage`, `notice_url`, `application_url`, `login_required`, `checked_on`을 담는다. 현수막 마감은 월-일만 표시한다. 접수 상태는 한국 날짜 기준으로 `open`, `closed`, `needs_check`를 돌려준다. 확인한 날짜, 점수 또는 주소가 없으면 해당 값을 `null`로 표시한다. 마감이 다르면 학교 공지의 날짜를 공식 마감으로 표시한다.

사진 본문은 정확히 5,000,000바이트까지 받는다. 이 한도를 넘으면 413, 사진 형식이 다르면 415, 사진을 열 수 없거나 한 장이 아니거나 1,200만 화소를 넘으면 422를 반환한다. 오류 본문은 `{"detail": "안내 문구"}` 형태다.

## POST /photo-question

행사를 확인하지 못했거나 학생이 판독문을 고쳐 다시 묻고 싶으면 사진 없이 글자만 보낸다. 사진 응답에 `ambiguous_event`가 있으면 화면에서 확인 필요 안내를 표시하고, 학생이 다시 묻기 전에는 글자만으로 행사를 재판정하지 않는다. 글자 요청은 사진 처리가 끝날 때까지 기다리지 않는다.

```json
{
  "question": "여기 어디야?",
  "recognized_text": "가상관 101호",
  "session_id": "s-1"
}
```

`question`은 학생이 쓴 질문이고, `recognized_text`는 사진에서 읽었거나 학생이 고친 글자다. 판독문은 2,000자까지 받으며, 넘으면 요청 형식 오류(400)를 돌려준다. 질문이 비어 있으면 판독문으로 묻고, 둘 다 비어 있으면 확인 필요 안내를 돌려준다.

행사를 확인하지 못하면 질문에 나온 장소를 먼저 찾는다. 질문에 장소 이름이 없으면 판독문에서 찾는다. 후보가 하나이고 출처가 확인되면 장소를 안내하고, 후보가 여럿이면 확인을 요청한다. 규정 검색으로 넘어가면 질문으로 먼저 찾고, 근거가 부족할 때 판독문을 참고 글로 더한다.

```json
{
  "kind": "campus",
  "answer": "가상관은 정문 옆 건물입니다.",
  "sources": [{"title": "가상 캠퍼스 안내", "url": "https://example.invalid/campus"}],
  "event": null,
  "hold_reason": null
}
```

| `kind` | 응답 |
|---|---|
| `event` | 제목 단서와 행사일이 맞으면 `event`에 사진 주소와 같은 행사 정보를 담는다. 글자 요청에서는 사진 속 코드를 행사 단서로 쓰지 않는다. |
| `regulation` | 기존 규정 검색에서 근거를 찾으면 `answer`에 답변을 담고, `sources`에 확인된 출처를 담는다. 누구부터 적용되는지 알려 줄 것이 있으면 `applies_to`에 [적용 대상](#적용-대상) 문장들을 담는다. 없으면 이 필드가 없다. |
| `campus` | 기존 캠퍼스 목록에서 장소 하나를 찾으면 `answer`에 안내를 담고, `sources`에 확인된 출처를 담는다. |
| `hold` | 입력이 비었거나, 장소가 여럿 걸리거나, 근거가 부족하면 `hold_reason`에 안내를 담는다. `sources`는 빈 배열이다. |

## POST /handwriting

전체 주소는 `/api/v1/handwriting`이다. 손으로 쓴 글씨를 이미지로 보내면 서버가 옮겨 적은 글자를 돌려준다.

웹 화면은 2027-01-01부터 손글씨 창에서 이 주소를 부른다. 마우스나 손가락으로 쓴 글씨를 흰 바탕에 검은 선으로 그린 PNG 한 장으로 보내고, 받은 글을 질문 칸에 적는다(`web/docs/UI_NOTES.md`의 「손글씨 창 (2027-01-01)」).
2026-12-22부터 그 전날까지는 웹 화면이 이 주소를 부르지 않았다. 앱도 이 주소를 쓴다.

요청은 여러 필드를 한 본문에 나누어 담는 양식(`multipart/form-data`)을 쓴다. `Content-Type` 헤더에 필드를 나누는 경계값(`boundary`)을 넣는다.

| 필드 | 조건 |
|---|---|
| `image` | 필수. `image/png` 형식의 이미지 한 장. 파일은 2,000,000바이트까지 받고, 4,000,000화소 이하여야 한다. |
| `lang` | 선택. 필기 언어를 한국어 `ko`, 영어 `en`, 중국어 `zh`, 힌디어 `hi` 중 하나로 지정한다. |

성공하면 200과 `{"text":"가상관 운영 시간"}` 형식의 본문을 돌려준다. 설정된 이미지 인식 모델에 손글씨를 그대로 옮겨 적고, 읽을 글씨가 없으면 표식 `[[EMPTY]]`만 쓰라고 요청한다. 채팅의 `fast`와 같이 `reasoning_effort:"none"`을 보내 생각을 끈다. 생각을 켜 두면 흘려 쓴 글씨에서 생각만 길어져 답이 비었다. `text`는 모델 답에서 정확히 `[[EMPTY]]`인 부분을 모두 지우고, 앞뒤 공백을 걷은 뒤, 최대 500자로 자른 판독문이다. 자르기 전에 표식을 지우므로 500자 경계에 표식 조각이 남지 않는다. 대소문자나 괄호 안 공백이 다른 모양(`[[ empty ]]` 등)은 실제로 쓴 글씨일 수 있어 지우지 않는다. 서버는 이미지와 판독문을 파일이나 로그에 남기지 않는다.

오류 본문은 사진 업로드와 같은 `{"detail":"안내 문구"}` 형식이다.

| 상태 코드 | 상황 |
|---|---|
| 413 | 이미지가 2,000,000바이트를 넘었거나, 요청 본문 전체가 2,065,536바이트를 넘었다. |
| 415 | 요청이 지정된 양식이 아니거나 경계값이 없거나, 이미지가 PNG 형식이 아니다. |
| 422 | 양식이 깨졌거나 필드가 누락·중복됐거나, 지원하지 않는 필드나 언어 값을 보냈다. 이미지가 깨졌거나 여러 프레임을 담았거나 화소 상한을 넘었을 때도 반환한다. 위 순서로 정리한 판독문이 비었을 때, 곧 모델이 공백만 돌려줬거나 `[[EMPTY]]` 표식만 돌려줬을 때도 읽을 글씨가 없다는 뜻으로 422다. |
| 503 | 이미지 인식 모델 설정이 없거나, 모델 서버에 오류가 났거나, 제한 시간 안에 인식을 끝내지 못했다. |

---

## GET /academic-calendar/{year}/{term}

학년도와 학기를 주소에 적어 그 학기의 학사 일정을 읽는다. 로그인과 요청 본문이 필요 없다. [화면 언어](#화면-언어-lang) `lang`을 받으면 `audience`와 출처 `title`이 그 언어로 온다.
전체 주소는 `/api/v1/academic-calendar/2027/1`처럼 쓴다. `year`는 네 자리 학년도, `term`은 학기 `1` 또는 `2`다.

지금 담긴 일정은 2027학년도 1학기 학부 수강신청 네 건이다. 응답은 벽에 붙은 학사 달력에서 해당 학기 칸만 오려 낸 쪽지와 같다. 쪽지마다 어느 공식 페이지를 언제 보고 적었는지 함께 적는다.

### Response

`events`는 시작일이 빠른 순서다.

```json
{
  "events": [
    {
      "audience": "1·4학년",
      "starts_on": "2027-02-11",
      "ends_on": "2027-02-12",
      "sources": [
        { "title": "학사일정", "url": "https://www.kumoh.ac.kr/ko/schedule_reg.do", "checked_on": "2026-11-13" }
      ]
    },
    {
      "audience": "2·3학년",
      "starts_on": "2027-02-15",
      "ends_on": "2027-02-16",
      "sources": [
        { "title": "학사일정", "url": "https://www.kumoh.ac.kr/ko/schedule_reg.do", "checked_on": "2026-11-13" }
      ]
    },
    {
      "audience": "신입생·편입생",
      "starts_on": "2027-02-17",
      "ends_on": "2027-02-17",
      "sources": [
        { "title": "학사일정", "url": "https://www.kumoh.ac.kr/ko/schedule_reg.do", "checked_on": "2026-11-13" }
      ]
    },
    {
      "audience": "전체 학년 (타학부·타학년 수강신청)",
      "starts_on": "2027-02-18",
      "ends_on": "2027-02-18",
      "sources": [
        { "title": "학사일정", "url": "https://www.kumoh.ac.kr/ko/schedule_reg.do", "checked_on": "2026-11-13" }
      ]
    }
  ]
}
```

| 필드 | 값 |
|---|---|
| `audience` | 수강신청 대상. 공식 학사일정의 구분을 따른다 |
| `starts_on`, `ends_on` | 신청 시작일과 종료일. 두 날 모두 신청 기간에 포함된다 |
| `sources` | 날짜를 확인한 공식 페이지. 하나 이상이며 `title`, `url`, `checked_on`(확인일)을 담는다 |

공식 목록에 시각이 없어 응답에도 시각을 넣지 않는다.

### 일정이 없는 학기

학년도와 학기가 모두 맞아야 일정이 나온다. 형식은 맞지만 담긴 일정이 없는 학기는 `200`과 빈 목록을 돌려준다. 예: `2027/2`, `2026/1`.

```json
{ "events": [] }
```

### 잘못된 요청

학년도가 네 자리 숫자가 아니거나 학기가 `1`·`2`가 아니면 `400`과 아래 [에러](#에러) 구역의 고정 문구를 돌려준다. 예: `abcd/1`, `20270/1`, `2027/0`, `2027/3`.

이 주소는 읽기 전용이다. 데이터를 보내는 요청(POST)은 `405`다.

---

## GET /campus-map/menus

학교 식당 여섯 곳의 한 주 식단을 돌려준다(저장소 소유자 요청 2026-12-27). 로그인과 요청 본문이 필요 없다. [화면 언어](#화면-언어-lang) `lang`을 받는다.
학생회관 식당 셋(정찬식당·일품식당·분식당)과 생활관 식당 셋(푸름관·오름관 1동·오름관 3동)은 식단이 서로 달라 한 곳씩 따로 싣는다.

식단은 학교가 공개한 식단 쪽에 적힌 그대로다. 서버는 음식을 보태거나 짐작하지 않는다. 식단을 읽지 못한 식당도 빠지지 않고
이름·자리·운영 시간과 학교 식단 쪽의 주소가 나간다. 화면은 식단이 없으면 그 주소로 안내한다.

### Response

아래 음식은 지어낸 것이다. 실제 응답에는 늘 식당 여섯 곳이 같은 차례로 오고, 식단이 있으면 `days`에 일곱 날이 모두 있다. 여기에는 한 곳의 이틀만 적었다.

```json
{
  "status": "live",
  "fetched_at": "2099-01-01T03:00:00Z",
  "today": "2099-01-01",
  "places": [
    {
      "id": "union-set-meal",
      "building": "학생회관",
      "name": "정찬식당",
      "room": "학생회관 B106",
      "hours": "중식 11:30~13:30",
      "source": { "title": "정찬식당 식단", "url": "https://www.kumoh.ac.kr/ko/restaurant02.do", "checked_on": "2026-12-27" },
      "week": { "from": "2098-12-29", "to": "2099-01-04" },
      "days": [
        {
          "date": "2099-01-01",
          "meals": [{ "name": "중식", "note": "정식 6,000원 · 11:00~13:30", "closed": false, "items": ["가상 달빛죽", "*가상 별무리찜"] }]
        },
        {
          "date": "2099-01-02",
          "meals": [{ "name": "중식", "note": null, "closed": true, "items": [] }]
        }
      ],
      "next_week": null,
      "pork_note": "* 돼지고기가 든 메뉴"
    }
  ]
}
```

| 필드 | 설명 |
|---|---|
| `status` | `live`는 실린 이번 주 식단이 모두 하루 안에 읽은 것, `stale`은 읽은 지 하루가 넘은 식단이 있는 것, `unavailable`은 보여 줄 식단이 하나도 없는 것. 어느 때나 200이다. |
| `fetched_at` | 실린 이번 주 식단을 학교 사이트에서 읽은 시각. 식당마다 다르면 가장 오래된 시각이다. 식단이 없으면 `null`. |
| `today` | 서버가 오늘로 본 한국 날짜. `week`는 이 날이 든 주다. |
| `places[].id` | 식당의 고정 이름. `union-set-meal`, `union-a-la-carte`, `union-snack-bar`, `dorm-pureum`, `dorm-oreum-1`, `dorm-oreum-3`. |
| `places[].building` | 지도의 건물 이름(학생회관, 생활관). 화면이 지도에서 건물을 찾는 열쇠라 어느 언어에서나 한국어다. |
| `places[].room` | 식당이 실제로 있는 자리. 생활관 식당 셋은 `building`이 모두 생활관이지만 자리는 서로 다른 건물이다. |
| `places[].hours` | 학교 식단 쪽에 적힌 운영 시간. 그날그날의 배식 시간은 끼니의 `note`에 있다. |
| `places[].source` | 그 식당의 학교 식단 쪽. `checked_on`은 사람이 운영 시간을 대조한 날이고, 식단을 읽은 날이 아니다. |
| `places[].week`, `places[].days` | 이번 주(`from` 월요일, `to` 일요일)와 날마다의 식단. 빈 값의 뜻은 아래 표에 있다. |
| `places[].next_week` | 학교가 다음 주 식단을 벌써 등록했으면 `week`와 `days`를 담은 묶음. 아니면 `null`. |
| `places[].pork_note` | 돼지고기 표시를 읽는 법. 식단이 없으면 `null`. |
| `meals[].name` | 식단표가 적은 끼니나 차림의 이름(중식, 석식, 일품요리). 배식 시간에 따라 음식이 다르면 같은 이름이 두 번 온다. |
| `meals[].note` | 음식이 아닌 말(배식 시간, 값, 행사 이름). 여럿이면 ` · `로 잇는다. 없으면 `null`. |
| `meals[].closed` | 학교가 그 끼니를 운영하지 않는다고 적었으면 `true`. 이때 `items`는 빈 목록이다. |
| `meals[].items` | 음식 이름. 학교가 적은 글과 차례 그대로다. 어느 언어에서나 한국어이므로 화면은 이 글에 `lang="ko"`를 단다. |

### 식단이 없을 때

| `week` | `days` | 뜻 |
|---|---|---|
| 있음 | 일곱 날 | 식단이 있다. 칸이 비어 있던 날은 `meals`가 빈 목록이다 |
| 있음 | 빈 목록 | 읽었지만 학교가 그 주의 식단을 등록하지 않았다 |
| `null` | 빈 목록 | 식단을 읽지 못했다 |

음식 없이 `note`만 있는 끼니도 있다(학교가 「크리스마스」라고만 적은 날). 운영하지 않는다고 적은 것이 아니어서 `closed`는 `false`다.

### 돼지고기 표시

음식 이름 앞의 `*`는 학교가 붙인 돼지고기 표시다(학교 글: 「*로 표시된 항목은 돈육이 포함된 메뉴입니다.」). 그런데 2026-12-27에 읽은
생활관 두 식당의 식단에는 돼지고기로 보이는 음식이 있어도 `*`가 하나도 없었다. 그래서 `*`가 하나도 없는 식단에는 `pork_note`가
「돼지고기 표시가 없는 식단(들어 있지 않다는 뜻은 아님)」으로 온다. 화면은 `*`가 없다는 것을 「돼지고기가 없다」로 바꿔 말하지 않는다.

### 읽기

- 공지처럼 한국에 있는 PC가 식단을 읽어 올려 둔 파일을 먼저 쓴다([배포 안내](RENDER_DEPLOY.md)의 「식단」). 서버는 이 파일을 10분마다 다시 받는다.
- 하루 안에 읽은 이번 주 식단이 없는 식당만 학교 사이트에 직접 묻는다. 한 번 물으면 30분 동안 다시 묻지 않고, 사이트에 닿지 않으면 첫 식당에서 멈춘다.
- 운영 서버는 학교 사이트에 닿지 않는다. 올려 둔 식단이 없거나 하루가 넘었으면 30분에 한 번은 그 요청의 응답이 5초쯤 늦는다. 화면은 이 주소를 첫 화면과 따로 부르고 기다리는 동안 다른 것을 막지 않는다.

### 잘못된 요청

`lang`이 `ko`·`en`·`zh`·`hi` 밖이면 `400`과 아래 [에러](#에러) 구역의 고정 문구를 돌려준다. 데이터를 보내는 요청(POST)은 `405`다.

---

## GET /question-picks

지금 물어볼 만한 질문을 급한 것부터 돌려준다(질문 추천, 저장소 소유자 요청 2026-12-28). 웹 화면의 입력 줄에 있는 「질문 추천」 버튼이 쓴다.
요청 본문은 받지 않는다. 전체 주소는 `/api/v1/question-picks?student_id=demo-d08`처럼 쓰고, [화면 언어](#화면-언어-lang) `lang`도 받는다.

병원 접수처가 접수지를 보고 「이것부터 여쭤 보세요」 하고 일러 주는 일과 같다. 답은 하지 않는다.
고르는 것은 언어 모델이 아니라 서버의 규칙이다. 학생의 [학적 기록](#get-student-record)을 읽지만 기록을 서버 밖으로 보내지 않는다.

| 요청 | 응답 |
|---|---|
| `student_id`가 목록에 있는 값 | `200`과 그 학생의 기록에 맞는 질문 3~7개 |
| `student_id` 생략 | `200`과 누구에게나 맞는 규정 질문 3개. 로그인하지 않은 사람에게 보인다 |
| 목록에 없는 값 (빈 값 포함) | `404`와 `{"detail": "가상 학생을 찾을 수 없습니다."}` |

```json
{
  "picks": [
    { "id": "warning", "question": "학사경고 받았는데 어떻게 해야 해?", "reason": "학사경고 2회 연속", "source": "record" },
    { "id": "retake", "question": "내가 재수강해야 하는 과목 있어?", "reason": "F로 남은 필수 과목 2개", "source": "record" }
  ]
}
```

| 필드 | 설명 |
|---|---|
| `picks[].id` | 질문의 고정 이름. 언어가 바뀌어도 같다. 내 기록 질문은 `warning`, `retake`, `gpa`, `required`, `credits`, `next_term`, `mileage`, `graduation`, `grades`이고, 규정 질문은 `tuition`, `thesis`, `double_major`, `requirements`, `term_credits`다 |
| `picks[].question` | 질문 칸에 그대로 적을 글. [POST /chat](#post-chat)에 이 글을 그대로 보내면 답이 나온다. 학생의 숫자는 넣지 않는다 |
| `picks[].reason` | 고른 까닭. 학생의 숫자가 들어 있으므로 화면은 보이기만 하고 보내거나 저장하지 않는다. 로그인하지 않았으면 `null` |
| `picks[].source` | `record`는 내 기록으로 답하는 질문, `rule`은 규정에서 찾는 질문 |

- 수강신청 날짜는 시작하기 60일 전부터 끝나는 날까지만 까닭에 적는다. 그 밖의 때에는 졸업까지 남은 학기를 적는다.
- 외국어로 물은 규정 질문은 AI가 검색할 말을 정하므로, AI가 꺼져 있으면 답이 나오지 않는다. 내 기록 질문은 AI가 꺼져 있어도 답이 나온다.

`200`과 `404`에 `Cache-Control: no-store`를 붙이고, 쿠키는 내려보내지 않는다.
`lang`이 `ko`·`en`·`zh`·`hi` 밖이면 `400`과 아래 [에러](#에러) 구역의 고정 문구를 돌려준다. 데이터를 보내는 요청(POST)은 `405`다.

---

## GET /activity-kinds

비교과 활동의 갈래 열일곱 개와, 갈래마다 볼 곳을 돌려준다(저장소 소유자 요청 2026-12-27). 앞의 일곱은 목적(무엇을 위해), 뒤의 열은 분야(어느 산업)다. 분야는 2026-12-28에 들어온 의견으로 더했다. 로그인과 요청 본문이 필요 없다. [화면 언어](#화면-언어-lang) `lang`을 받는다.
비교과 추천 화면의 「관심 있는 비교과」와 오른쪽 학적 정보 판의 「비교과 성향」이 쓴다.

**학생이 어떤 갈래를 골랐는지는 받지 않는다.** 서버는 누가 묻든 열일곱 갈래를 모두 준다. 고르는 일은 학생의 브라우저 안에서만 하고 거기에만 남긴다.
「심리 안정」 같은 선택은 남에게 알리고 싶지 않은 정보일 수 있기 때문이다.

아래 공지는 지어낸 것이고, 갈래는 둘만 적었다.

```json
{
  "status": "ok",
  "fetched_at": "2099-01-01T03:00:00Z",
  "kinds": [
    {
      "key": "major",
      "label": "전공 역량",
      "group": "purpose",
      "office": { "label": "공학교육혁신센터", "url": "https://abeek.kumoh.ac.kr/", "checked_on": "2026-12-28" },
      "notices": [
        { "id": "academic-1", "title": "가상 달빛 경진대회 참가 모집", "url": "https://www.kumoh.ac.kr/…", "board": "학사안내", "writer": "가상부서", "posted_on": "2098-12-30" }
      ]
    },
    { "key": "chip", "label": "반도체", "group": "field", "office": { "label": "반도체시스템전공", "url": "https://see.kumoh.ac.kr/see/index.do", "checked_on": "2026-12-28" }, "notices": [] }
  ]
}
```

| 필드 | 설명 |
|---|---|
| `status`, `fetched_at` | 공지 목록의 상태와 읽은 시각. `ok`, `stale`(오래된 목록), `unavailable`(목록 없음). 공지를 받지 못해도 200이고, 이때도 갈래와 부서는 그대로 온다 |
| `kinds[].key` | 갈래의 고정 이름. 목적은 `major`, `career`, `mind`, `learning`, `startup`, `global`, `volunteer`, 분야는 `chip`(반도체), `car`(자동차·모빌리티), `robot`(로보틱스), `vision`(비전·영상), `ai`(AI·소프트웨어), `energy`(이차전지·에너지), `material`(신소재·화학), `bio`(바이오·의료), `build`(건축·토목·환경), `defense`(방위산업). 순서도 이대로다 |
| `kinds[].group` | 묶음. `purpose`(목적) 또는 `field`(분야). 화면이 두 묶음으로 나누어 그린다 |
| `kinds[].label` | 갈래 이름. 이 서비스가 정한 것이고 학교의 공식 분류가 아니다 |
| `kinds[].office` | 목적은 그 일을 맡은 학교 부서, 분야는 그 분야를 가르치는 학과(건축·토목·환경은 세 전공을 함께 소개하는 학부 안내 쪽)와 그 누리집. `checked_on`은 누리집을 열어 이름을 확인한 날이다. 확인하지 못한 갈래(진로 탐색, 창업, 봉사)는 `null` |
| `kinds[].notices` | 맞는 학교 공지. 새것부터 세 건까지. 제목과 글쓴이는 학교가 쓴 한국어 그대로다 |

공지는 제목만 보고 고른다. 본문은 읽지 않는다.

- 갈래의 낱말(예: 진로 탐색은 「취업」, 「현장실습」)과 사람을 모으는 말(「모집」, 「신청」, 「특강」)이 제목에 함께 있어야 한다.
- 비교과가 아닌 일의 말(「장학」, 「수강」, 「휴학」, 「입찰」)이 있으면 고르지 않는다. 「수강생」은 「수강」으로 보지 않는다(「수강생 모집」은 비교과 공지다).
- 한 공지가 여러 갈래에 맞을 수 있다. 「반도체 캠프 모집」은 전공 역량에도 반도체에도 실린다. 겹친 공지를 한 번만 보이는 일은 화면이 한다.
- 제목은 띄어쓰기를 없애고 견준다. 그래서 다른 말에 걸리는 짧은 낱말은 쓰지 않는다: 「비전」은 「비전공자」에, 「방산」은 「지방산업」에 걸린다.
- 올라온 지 60일이 넘은 글은 뺀다. 목록에 마감일이 없어 올라온 날로 어림하므로, 마감이 지난 공지가 남아 있을 수 있다.

프로그램 이름과 점수는 넣지 않는다. 학교 비교과 시스템(BISKIT)의 첫 화면에는 이달 프로그램의 이름과 신청 기간이 누구에게나 보이지만(2026-12-28 확인), 이 서버는 그것을 읽어 오지 않는다. 프로그램마다의 점수는 그 화면에 없다.

`lang`이 `ko`·`en`·`zh`·`hi` 밖이면 `400`과 아래 [에러](#에러) 구역의 고정 문구를 돌려준다. 데이터를 보내는 요청(POST)은 `405`다.

---

## POST /notices/related

질문과 제목이 맞는 학교 공지를 셋까지 돌려준다(공지 찾아 주기, 저장소 소유자 요청 2026-12-19). 로그인이 필요 없다.
화면은 답을 기다리는 동안 이 주소를 따로 부르고, 받은 공지를 답 아래에 제목·게시판·부서·날짜와 학교 사이트 링크로 보여 준다.
규정에서 근거를 찾지 못해 보류한 답에 공지가 있으면, 화면은 보류 문구 대신 그 공지를 먼저 보라는 글을 보인다(`web/docs/UI_NOTES.md`의 「관련 공지」).
이것은 화면이 하는 일이고 이 주소와 `POST /chat`의 응답은 그대로다.

공지는 답의 근거가 아니다. 서버가 가진 것은 게시판 목록의 제목뿐이고 본문은 없다. `POST /chat`과 `POST /chat/stream`의
요청·응답·답을 쓰는 모델에게 주는 글은 이 기능과 상관없이 그대로다. 그래서 이 주소를 부르지 않는 화면(앱)은 달라지는 것이 없다.

### Request

```json
{ "question": "휴학 신청 언제까지야?" }
```

| 필드 | 설명 |
|---|---|
| `question` | 필수. 학생의 질문, 또는 이어 묻는 질문을 서버가 고쳐 이해한 글(`understood_question`). 공백만으로는 받지 않고 2000자까지다. 서버는 앞의 500자만 본다. |

질문은 본문으로만 받는다. 주소에 실으면 접속 기록에 남기 때문에 `GET`은 받지 않는다(405). 서버는 질문을 기록(log)에 적지 않는다.

### Response

```json
{
  "status": "ok",
  "fetched_at": "2099-01-01T03:00:00Z",
  "notices": [
    {
      "id": "academic-11",
      "title": "(게시판에 적힌 제목 그대로)",
      "url": "https://www.kumoh.ac.kr/ko/sub06_01_01_01.do?mode=view&articleNo=11",
      "board": "학사안내",
      "writer": "(게시판에 적힌 작성 부서)",
      "posted_on": "2099-01-04"
    }
  ]
}
```

| 필드 | 설명 |
|---|---|
| `status` | 고를 때 쓴 목록의 상태. `ok`는 지금 목록, `stale`은 앞서 받아 둔 목록, `unavailable`은 목록이 없음. 뜻은 `GET /campus-map/notices`와 같다. |
| `fetched_at` | 그 목록을 학교 사이트에서 읽은 시각. 목록이 없으면 `null`. |
| `notices` | 질문과 제목이 맞는 공지. 많아야 셋이고, 질문의 주제를 바로 다루는 공지부터다(아래 「순서」). 맞는 공지가 없거나 목록이 없으면 빈 목록이다(오류가 아니다, 200). |
| `notices[].board` | 공지가 실린 게시판의 이름(학사안내, 행사안내, 일반소식). |
| `notices[].url` | 학교 사이트의 공지 주소. `https://www.kumoh.ac.kr/`로 시작한다. |

### 고르는 기준

- 낱말로 고른다. AI를 부르지 않고, 공지 제목을 모델에게 보여 주지도 않는다(`services/notice_search.py`).
- 주제 낱말 표: 학생이 쓰는 말을 공지 제목의 말로 잇는다(기숙사 → 생활관, 셔틀 → 통학버스). 조사와 띄어쓰기는 가리지 않는다.
  영어·중국어·힌디어 질문은 표의 한국어 낱말로 바꿔 찾는다.
- 표에 없는 낱말은 네 글자 이상이 제목 낱말의 첫머리나 끝에 그대로 있을 때만 맞는 것으로 본다.
- 「신청」, 「안내」, 「프로그램」처럼 어느 공지에나 나오는 말과 인사말로는 고르지 않는다. 「신입생」 같은 대상은 순서를 정할 때만 쓴다.
- 질문과 맞은 것이 가장 많은 공지만 남긴다. 틀린 공지를 보여 주는 것보다 아무것도 보여 주지 않는 쪽을 택한다.
- [식단을 물은 질문](#식단으로-답하기)에는 제목에 식당이나 식단이 나오는 공지만 고른다. 「내일 기숙사 저녁 뭐야?」에 생활관생 선발 공지가 붙지 않게 하기 위해서다.

### 순서

남은 공지가 여럿이면 아래 차례로 앞에 둔다. 순서만 정하고, 남길 공지를 더 줄이지는 않는다.

1. 다른 일을 다루는 공지는 뒤로 간다. 질문이 묻지 않은 주제가 제목에 있고, 물은 주제는 그것을 꾸미는 말로만 나오는 공지다.
   기숙사를 물었을 때의 「생활관 식당 근로장학생 모집」, 계절학기를 물었을 때의 「통학버스 계절학기 운행 안내」가 그렇다.
2. 질문이 말한 대상(신입생, 대학원 등)이 제목에 있는 공지.
3. 주제 낱말 바로 뒤에 신청·선발·모집·안내 같은 말이 오는 공지(「생활관생 선발 안내」). 숫자로 시작하는 낱말(「2차」), 「및」,
   질문에 있는 낱말은 건너뛰고 본다. 「분할납부」처럼 두 글자 이하의 말이 앞에 붙은 꼴도 같은 말로 본다.
   「장학생 대상 …」의 「대상」은 그런 말로 보지 않는다(장학금 공지가 아니라 장학생이 볼 공지다).
4. 질문의 주제 낱말이 제목에 그대로 있는 공지.
5. 질문과 같은 낱말이 제목에 더 많은 공지.
6. 새 공지.

- 한 공지가 함께 다루곤 하는 주제는 한 묶음으로 본다(휴학과 복학, 계절학기와 수강신청, 졸업과 졸업유예 등). 묶음 안의 주제가 제목에
  같이 있어도 다른 일로 보지 않는다. 장학과 근로장학은 다른 묶음이다. 「특강」, 「공모전」, 「설문」은 어느 주제에나 붙는 말이라
  다른 주제로 세지 않는다.
- 질문이 물은 것이 둘 이상인데 둘을 함께 다루는 공지가 없으면, 한쪽 공지가 셋을 다 차지하지 않게 번갈아 놓는다.
- 재 본 수와 남은 한계는 `web/docs/UI_NOTES.md`의 「관련 공지」에 있다.

### 목록 읽기

- 공지 목록은 `GET /campus-map/notices`와 같은 것을 쓴다(`services/campus_notices.py`). 보통은 서버가 이미 가지고 있어 바로 고른다.
- 목록을 다시 읽을 때가 됐는데 읽기가 1.5초 안에 끝나지 않으면 기다리지 않고 가지고 있던 목록으로 고른다. 읽기는 뒤에서 끝까지 돌고 다음 요청이 그 결과를 쓴다.

### 잘못된 요청

`question`이 없거나 글이 아니거나 공백뿐이거나 2000자를 넘으면 400과 고정 문구를 돌려준다.

---

## POST /feedback

답변 품질 피드백. 평가셋 보강과 오답 수집에 쓴다.

```json
{
  "session_id": "uuid",
  "message_id": "uuid",
  "helpful": false,
  "comment": "조건이 하나 빠졌음"
}
```

---

## 화면 언어 (lang)

화면 언어 설정(#116)에 맞춰 서버가 쓴 글을 영어·중국어·힌디어로 받는다. 아래 열 주소가 조회 조건 `lang`을 받는다.
응답의 모양(필드 이름·순서·`null` 자리)과 `id`·숫자·상태 값·주소·날짜는 언어와 상관없이 같고, 한국어 글이 있던 자리의 글만 바뀐다.

| `lang` | 응답 |
|---|---|
| 생략 또는 `ko` | 한국어. 생략했을 때와 바이트까지 같다 |
| `en` | 영어 |
| `zh` | 중국어(간체) |
| `hi` | 힌디어. 힌디어 글이 없는 자리(과목 이름)는 영어 |
| 그 밖의 값 | `400`과 아래 [에러](#에러) 구역의 고정 문구. 대문자(`EN`), 지역 표기(`ko-KR`, `zh-Hans`), 빈 값, 여러 값(`en,zh`)도 여기에 든다 |

| 주소 | 바뀌는 글 |
|---|---|
| `GET /demo-students` | `label`(예: `Fictional student D02`, `虚拟学生 D02`, `काल्पनिक छात्र D02`), `scenario` |
| `POST /demo-login` | 돌려주는 `student`의 `label`, `scenario`. 주소에 붙인 `lang`만 읽는다 |
| `GET /graduation-demo` | `profile`의 글, 행의 `label`·`current`·`required`·`shortfall`·`reason`, 근거의 `applied_rule`·`source_title`, 과목별 진단의 과목 이름·학기·묶음·요건 이름. 단위는 credits/学分/क्रेडिट, courses/门课/कोर्स, pts/分/अंक로 적는다 |
| `GET /student-record` | `profile`의 글, `headline`·`how`·`reason`·`steps` 같은 문장, `label`·`kind_label`·`unit`과 `_text`로 끝나는 글, 과목 이름, 학기, 근거의 `applied_rule`·`source_title` |
| `GET /question-picks` | `question`과 `reason` |
| `GET /activity-kinds` | 갈래의 `label`, 부서 `office`의 `label`, 공지가 실린 게시판 이름 `board` |
| `GET /academic-calendar/{year}/{term}` | `audience`, 출처 `title` |
| `GET /campus-guide` | 장소의 `name`·`purpose`·`location`·`hours` 같은 글, 출처 `title` |
| `GET /campus-map` | 위와 같고, 핀의 `building`도 바뀐다 |
| `GET /campus-map/notices` | 게시판 `title`, 건물 `building`, 부서 `office`의 `label`·`room`·출처 `title` |
| `GET /campus-map/menus` | 식당의 `name`·`room`·`hours`·`pork_note`, 끼니의 `name`·`note`, 출처 `title`. 식당의 `building`은 지도의 건물을 찾는 열쇠라 한국어 그대로다 |

- 건물 이름은 지도 자료 파일(`api/app/chat_web/assets/campus-map-data.json`)의 `names` 하나를 쓴다. 화면도 같은 파일을 읽어, 받은 이름이 어느 언어이든 같은 건물을 찾는다. 어느 이름이 학교 것이고 어느 이름을 팀이 옮겼는지는 [공식 출처 목록](OFFICIAL_SOURCES.md)의 「화면 언어의 이름」에 있다.
- 학교가 쓴 글은 옮기지 않는다. 공지의 `title`·`category`·`writer`, BISKIT 추천 프로그램의 `title`·`audience`, 식단의 음식 이름(`items`)은 어느 언어에서나 한국어 원문이다.
  식단의 `note`는 배식 시간·값·휴일처럼 팀이 번역을 적어 둔 말만 옮기고, 처음 보는 행사 이름은 한국어 그대로 둔다.
- 오류 본문의 `detail`은 언어와 상관없이 한국어다. 화면은 이 글을 보이지 않고 자기 사전의 문구를 보인다.
- 출처 주소(`source_url`, `url`)는 학교 한국어 누리집 그대로다.
- `POST /chat`·`POST /chat/stream`의 `lang`(답변 언어)과 `POST /handwriting`의 `lang`(필기 언어)은 각 주소에 적은 규칙을 따른다. 이 구역의 400 규칙과 다르다.

---

## 에러

| 코드 | 상황 |
|---|---|
| 400 | 요청 형식 오류 |
| 401 | 인증 실패. 시연 로그인에서는 계정 불일치 |
| 429 | 요청 한도 초과 |
| 503 | 인덱스 미로드 / LLM 응답 없음 |

에러 메시지에 내부 예외 문자열을 그대로 노출하지 않는다.

400 응답은 `{"detail": "요청 형식이 올바르지 않습니다."}`로 통일한다. 필드 누락, 잘못된 값, 읽을 수 없는 본문에도 같은 문구를 돌려준다.

---

## 미결정

- 인증 방식 — 학교 통합 로그인(SSO, Single Sign-On) 연동 가능 여부에 달려 있음. 확인 전까지는 개발용 토큰. 시연 계정 로그인은 화면 시연용이며 이 결정과 무관하다.
- Rate limit(요청 횟수 한도) 기준. AI 동시 호출 4개 제한과는 별개다.

스트리밍 응답(SSE) 여부는 이슈 #98에서 정했다. 생각을 켠 답이 약 5초 걸려 [POST /chat/stream](#post-chatstream)을 더했고, `POST /chat`은 그대로 둔다.

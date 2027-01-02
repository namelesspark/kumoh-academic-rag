# 아이오(AIO) — 금오공대 학사 안내 AI

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/hero-dark.svg"><img src="docs/readme/hero-light.svg" alt="아이오(AIO) — 금오공대 학사 안내 AI. 평소 말로 물으면, 답과 근거 조문을 함께 보여 줍니다." width="100%"></picture>
</p>

<p align="center">
  <a href="https://kumoh-campus.onrender.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/btn-web-dark.svg"><img src="docs/readme/btn-web-light.svg" alt="웹에서 바로 쓰기" width="240"></picture></a>
  <a href="https://github.com/kumoh-aio/aio-app/releases/latest"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/btn-android-dark.svg"><img src="docs/readme/btn-android-light.svg" alt="안드로이드 앱 받기" width="240"></picture></a>
  <a href="https://kumoh-campus.onrender.com/how"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/btn-3d-dark.svg"><img src="docs/readme/btn-3d-light.svg" alt="3D로 돌려 보기" width="240"></picture></a>
</p>

아이오는 국립금오공과대학교의 학사 규정을 찾아 답해 주는 인공지능(AI) 서비스입니다.
휴학, 졸업 학점, 장학금처럼 궁금한 것을 평소 말로 물어보세요.
답과 함께, 그 답의 근거가 된 규정 조문을 보여 줍니다.

## 아이오는 이렇게 답합니다

학교 규정을 물으면, 아이오는 규정에서 맞는 조문을 먼저 찾고 그 조문을 보고 답을 씁니다.
이 방법을 RAG라고 부릅니다. RAG(검색 증강 생성)는 먼저 찾고(Retrieval), 찾은 글을 질문에 붙여(Augmented), 답을 쓰게(Generation) 하는 방법입니다.

「군대 가면 휴학은 어떻게 해요?」라고 물으면 답은 아래 일곱 걸음을 거쳐 나옵니다.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/rag-flow-dark.svg"><img src="docs/readme/rag-flow-light.svg" alt="답이 나오는 일곱 걸음: 1 질문, 2 갈래 나누기, 3 낱말로 나누기, 4 조문 찾기, 5 다섯 조각 고르기, 6 AI가 답 쓰기, 7 다듬어 보여 주기" width="100%"></picture>
</p>

<p align="center">
  <a href="https://kumoh-campus.onrender.com/how"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/btn-3d-dark.svg"><img src="docs/readme/btn-3d-light.svg" alt="3D로 돌려 보기" width="300"></picture></a>
</p>

| | 걸음과 하는 일 |
|---|---|
| 1 | **질문** — 학생이 평소 말로 묻습니다. 웹 화면이나 앱이 질문을 서버로 보냅니다. |
| 2 | **갈래 나누기** — 서버가 무엇을 물었는지 먼저 가릅니다. 내 기록이나 식단을 물었으면 AI에게 답을 맡기지 않고 서버가 바로 답합니다. 학교 규정을 물었으면 조문을 찾으러 갑니다. |
| 3 | **낱말로 나누기** — 질문을 낱말과 두 글자 조각으로 나눕니다. 「군대」는 「군입대·병역·군복무」로도 찾도록 비슷한말을 더합니다. |
| 4 | **조문 찾기** — 학칙, 학사운영 규정, 장학금 규정의 조문마다 점수를 매깁니다. 질문과 같은 낱말이 많을수록, 그 낱말이 드물수록 점수가 높습니다. 이 방식의 이름이 BM25입니다. |
| 5 | **다섯 조각 고르기** — 점수가 높은 조문을 최대 다섯 조각, 모두 합쳐 3,000자까지만 고릅니다. |
| 6 | **AI가 답 쓰기** — 답하는 규칙, 고른 조문, 질문을 AI에게 함께 보냅니다. AI는 조문에 적힌 내용으로만 답하고, 근거가 된 조 번호를 밝힙니다. |
| 7 | **다듬어 보여 주기** — 서버가 답을 짧게 다듬습니다. 화면에는 답, 근거 조문, 공식 원문 링크를 함께 보여 줍니다. 근거 조문은 AI가 쓴 글이 아니라 찾은 조문 그대로입니다. |

걸음 3·4·5가 「찾기」, 걸음 6의 앞쪽(조문을 질문에 붙여 보내기)이 「붙이기」, 걸음 6의 뒤쪽이 「쓰기」입니다.
AI가 쉴 때(AI가 도는 컴퓨터가 꺼져 있을 때)는 걸음 6을 건너뛰고, 찾은 조문을 그대로 보여 줍니다.

### 돌려 보는 모형

같은 일곱 걸음을 모형 하나로 만들었습니다. 마우스로 끌면 돌아갑니다.
받침판 앞쪽에 점으로 찍은 숫자가 걸음 번호입니다.

```stl
solid rag
facet normal 0 0 1 outer loop vertex 0 0 4 vertex 184 0 4 vertex 184 64 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 0 0 4 vertex 184 64 4 vertex 0 64 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 0 64 0 vertex 184 64 0 vertex 184 0 0 endloop endfacet
facet normal 0 0 -1 outer loop vertex 0 64 0 vertex 184 0 0 vertex 0 0 0 endloop endfacet
facet normal 0 -1 0 outer loop vertex 184 0 4 vertex 0 0 4 vertex 0 0 0 endloop endfacet
facet normal 0 -1 0 outer loop vertex 184 0 4 vertex 0 0 0 vertex 184 0 0 endloop endfacet
facet normal 0 1 0 outer loop vertex 184 64 0 vertex 0 64 0 vertex 0 64 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 184 64 0 vertex 0 64 4 vertex 184 64 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 0 0 4 vertex 0 64 4 vertex 0 64 0 endloop endfacet
facet normal -1 0 0 outer loop vertex 0 0 4 vertex 0 64 0 vertex 0 0 0 endloop endfacet
facet normal 1 0 0 outer loop vertex 184 0 0 vertex 184 64 0 vertex 184 64 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 184 0 0 vertex 184 64 4 vertex 184 0 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 194 0 4 vertex 230 0 4 vertex 230 64 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 194 0 4 vertex 230 64 4 vertex 194 64 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 194 64 0 vertex 230 64 0 vertex 230 0 0 endloop endfacet
facet normal 0 0 -1 outer loop vertex 194 64 0 vertex 230 0 0 vertex 194 0 0 endloop endfacet
facet normal 0 -1 0 outer loop vertex 230 0 4 vertex 194 0 4 vertex 194 0 0 endloop endfacet
facet normal 0 -1 0 outer loop vertex 230 0 4 vertex 194 0 0 vertex 230 0 0 endloop endfacet
facet normal 0 1 0 outer loop vertex 230 64 0 vertex 194 64 0 vertex 194 64 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 230 64 0 vertex 194 64 4 vertex 230 64 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 194 0 4 vertex 194 64 4 vertex 194 64 0 endloop endfacet
facet normal -1 0 0 outer loop vertex 194 0 4 vertex 194 64 0 vertex 194 0 0 endloop endfacet
facet normal 1 0 0 outer loop vertex 230 0 0 vertex 230 64 0 vertex 230 64 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 230 0 0 vertex 230 64 4 vertex 230 0 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 240 0 4 vertex 276 0 4 vertex 276 64 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 240 0 4 vertex 276 64 4 vertex 240 64 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 240 64 0 vertex 276 64 0 vertex 276 0 0 endloop endfacet
facet normal 0 0 -1 outer loop vertex 240 64 0 vertex 276 0 0 vertex 240 0 0 endloop endfacet
facet normal 0 -1 0 outer loop vertex 276 0 4 vertex 240 0 4 vertex 240 0 0 endloop endfacet
facet normal 0 -1 0 outer loop vertex 276 0 4 vertex 240 0 0 vertex 276 0 0 endloop endfacet
facet normal 0 1 0 outer loop vertex 276 64 0 vertex 240 64 0 vertex 240 64 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 276 64 0 vertex 240 64 4 vertex 276 64 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 240 0 4 vertex 240 64 4 vertex 240 64 0 endloop endfacet
facet normal -1 0 0 outer loop vertex 240 0 4 vertex 240 64 0 vertex 240 0 0 endloop endfacet
facet normal 1 0 0 outer loop vertex 276 0 0 vertex 276 64 0 vertex 276 64 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 276 0 0 vertex 276 64 4 vertex 276 0 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 184 42 4 vertex 194 42 4 vertex 194 50 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 184 42 4 vertex 194 50 4 vertex 184 50 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 184 50 2 vertex 194 50 2 vertex 194 42 2 endloop endfacet
facet normal 0 0 -1 outer loop vertex 184 50 2 vertex 194 42 2 vertex 184 42 2 endloop endfacet
facet normal 0 -1 0 outer loop vertex 194 42 4 vertex 184 42 4 vertex 184 42 2 endloop endfacet
facet normal 0 -1 0 outer loop vertex 194 42 4 vertex 184 42 2 vertex 194 42 2 endloop endfacet
facet normal 0 1 0 outer loop vertex 194 50 2 vertex 184 50 2 vertex 184 50 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 194 50 2 vertex 184 50 4 vertex 194 50 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 230 42 4 vertex 240 42 4 vertex 240 50 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 230 42 4 vertex 240 50 4 vertex 230 50 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 230 50 2 vertex 240 50 2 vertex 240 42 2 endloop endfacet
facet normal 0 0 -1 outer loop vertex 230 50 2 vertex 240 42 2 vertex 230 42 2 endloop endfacet
facet normal 0 -1 0 outer loop vertex 240 42 4 vertex 230 42 4 vertex 230 42 2 endloop endfacet
facet normal 0 -1 0 outer loop vertex 240 42 4 vertex 230 42 2 vertex 240 42 2 endloop endfacet
facet normal 0 1 0 outer loop vertex 240 50 2 vertex 230 50 2 vertex 230 50 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 240 50 2 vertex 230 50 4 vertex 240 50 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 8 44 26 vertex 28 44 26 vertex 28 47 26 endloop endfacet
facet normal 0 0 1 outer loop vertex 8 44 26 vertex 28 47 26 vertex 8 47 26 endloop endfacet
facet normal 0 -1 0 outer loop vertex 28 44 26 vertex 8 44 26 vertex 8 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 28 44 26 vertex 8 44 4 vertex 28 44 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 28 47 4 vertex 8 47 4 vertex 8 47 26 endloop endfacet
facet normal 0 1 0 outer loop vertex 28 47 4 vertex 8 47 26 vertex 28 47 26 endloop endfacet
facet normal -1 0 0 outer loop vertex 8 44 26 vertex 8 47 26 vertex 8 47 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 8 44 26 vertex 8 47 4 vertex 8 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 28 44 4 vertex 28 47 4 vertex 28 47 26 endloop endfacet
facet normal 1 0 0 outer loop vertex 28 44 4 vertex 28 47 26 vertex 28 44 26 endloop endfacet
facet normal 0 0 1 outer loop vertex 11 43 22 vertex 25 43 22 vertex 25 44 22 endloop endfacet
facet normal 0 0 1 outer loop vertex 11 43 22 vertex 25 44 22 vertex 11 44 22 endloop endfacet
facet normal 0 0 -1 outer loop vertex 11 44 19 vertex 25 44 19 vertex 25 43 19 endloop endfacet
facet normal 0 0 -1 outer loop vertex 11 44 19 vertex 25 43 19 vertex 11 43 19 endloop endfacet
facet normal 0 -1 0 outer loop vertex 25 43 22 vertex 11 43 22 vertex 11 43 19 endloop endfacet
facet normal 0 -1 0 outer loop vertex 25 43 22 vertex 11 43 19 vertex 25 43 19 endloop endfacet
facet normal -1 0 0 outer loop vertex 11 43 22 vertex 11 44 22 vertex 11 44 19 endloop endfacet
facet normal -1 0 0 outer loop vertex 11 43 22 vertex 11 44 19 vertex 11 43 19 endloop endfacet
facet normal 1 0 0 outer loop vertex 25 43 19 vertex 25 44 19 vertex 25 44 22 endloop endfacet
facet normal 1 0 0 outer loop vertex 25 43 19 vertex 25 44 22 vertex 25 43 22 endloop endfacet
facet normal 0 0 1 outer loop vertex 11 43 16 vertex 21 43 16 vertex 21 44 16 endloop endfacet
facet normal 0 0 1 outer loop vertex 11 43 16 vertex 21 44 16 vertex 11 44 16 endloop endfacet
facet normal 0 0 -1 outer loop vertex 11 44 13 vertex 21 44 13 vertex 21 43 13 endloop endfacet
facet normal 0 0 -1 outer loop vertex 11 44 13 vertex 21 43 13 vertex 11 43 13 endloop endfacet
facet normal 0 -1 0 outer loop vertex 21 43 16 vertex 11 43 16 vertex 11 43 13 endloop endfacet
facet normal 0 -1 0 outer loop vertex 21 43 16 vertex 11 43 13 vertex 21 43 13 endloop endfacet
facet normal -1 0 0 outer loop vertex 11 43 16 vertex 11 44 16 vertex 11 44 13 endloop endfacet
facet normal -1 0 0 outer loop vertex 11 43 16 vertex 11 44 13 vertex 11 43 13 endloop endfacet
facet normal 1 0 0 outer loop vertex 21 43 13 vertex 21 44 13 vertex 21 44 16 endloop endfacet
facet normal 1 0 0 outer loop vertex 21 43 13 vertex 21 44 16 vertex 21 43 16 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 16 24 4 vertex 20 24 4 vertex 18 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 20 24 4 vertex 20 28 4 vertex 18 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 20 28 4 vertex 16 28 4 vertex 18 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 16 28 4 vertex 16 24 4 vertex 18 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 11 19 4 vertex 15 19 4 vertex 13 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 15 19 4 vertex 15 23 4 vertex 13 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 15 23 4 vertex 11 23 4 vertex 13 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 11 23 4 vertex 11 19 4 vertex 13 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 16 19 4 vertex 20 19 4 vertex 18 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 20 19 4 vertex 20 23 4 vertex 18 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 20 23 4 vertex 16 23 4 vertex 18 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 16 23 4 vertex 16 19 4 vertex 18 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 16 14 4 vertex 20 14 4 vertex 18 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 20 14 4 vertex 20 18 4 vertex 18 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 20 18 4 vertex 16 18 4 vertex 18 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 16 18 4 vertex 16 14 4 vertex 18 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 16 9 4 vertex 20 9 4 vertex 18 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 20 9 4 vertex 20 13 4 vertex 18 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 20 13 4 vertex 16 13 4 vertex 18 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 16 13 4 vertex 16 9 4 vertex 18 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 11 4 4 vertex 15 4 4 vertex 13 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 15 4 4 vertex 15 8 4 vertex 13 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 15 8 4 vertex 11 8 4 vertex 13 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 11 8 4 vertex 11 4 4 vertex 13 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 16 4 4 vertex 20 4 4 vertex 18 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 20 4 4 vertex 20 8 4 vertex 18 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 20 8 4 vertex 16 8 4 vertex 18 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 16 8 4 vertex 16 4 4 vertex 18 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 21 4 4 vertex 25 4 4 vertex 23 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 25 4 4 vertex 25 8 4 vertex 23 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 25 8 4 vertex 21 8 4 vertex 23 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 21 8 4 vertex 21 4 4 vertex 23 6 5.5 endloop endfacet
facet normal 0 0 1 outer loop vertex 32 44 6 vertex 44 44 6 vertex 44 48 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 32 44 6 vertex 44 48 6 vertex 32 48 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 44 44 6 vertex 32 44 6 vertex 32 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 44 44 6 vertex 32 44 4 vertex 44 44 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 44 48 4 vertex 32 48 4 vertex 32 48 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 44 48 4 vertex 32 48 6 vertex 44 48 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 32 44 6 vertex 32 48 6 vertex 32 48 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 32 44 6 vertex 32 48 4 vertex 32 44 4 endloop endfacet
facet normal 0 0 1 outer loop vertex 44 34 6 vertex 48 34 6 vertex 48 58 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 44 34 6 vertex 48 58 6 vertex 44 58 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 48 34 6 vertex 44 34 6 vertex 44 34 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 48 34 6 vertex 44 34 4 vertex 48 34 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 48 58 4 vertex 44 58 4 vertex 44 58 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 48 58 4 vertex 44 58 6 vertex 48 58 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 44 34 6 vertex 44 58 6 vertex 44 58 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 44 34 6 vertex 44 58 4 vertex 44 34 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 48 34 4 vertex 48 58 4 vertex 48 58 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 48 34 4 vertex 48 58 6 vertex 48 34 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 48 54 6 vertex 55 54 6 vertex 55 58 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 48 54 6 vertex 55 58 6 vertex 48 58 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 55 54 6 vertex 48 54 6 vertex 48 54 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 55 54 6 vertex 48 54 4 vertex 55 54 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 55 58 4 vertex 48 58 4 vertex 48 58 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 55 58 4 vertex 48 58 6 vertex 55 58 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 55 53 9 vertex 60 53 9 vertex 60 59 9 endloop endfacet
facet normal 0 0 1 outer loop vertex 55 53 9 vertex 60 59 9 vertex 55 59 9 endloop endfacet
facet normal 0 -1 0 outer loop vertex 60 53 9 vertex 55 53 9 vertex 55 53 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 60 53 9 vertex 55 53 4 vertex 60 53 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 60 59 4 vertex 55 59 4 vertex 55 59 9 endloop endfacet
facet normal 0 1 0 outer loop vertex 60 59 4 vertex 55 59 9 vertex 60 59 9 endloop endfacet
facet normal -1 0 0 outer loop vertex 55 53 9 vertex 55 59 9 vertex 55 59 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 55 53 9 vertex 55 59 4 vertex 55 53 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 60 53 4 vertex 60 59 4 vertex 60 59 9 endloop endfacet
facet normal 1 0 0 outer loop vertex 60 53 4 vertex 60 59 9 vertex 60 53 9 endloop endfacet
facet normal 0 0 1 outer loop vertex 48 34 6 vertex 55 34 6 vertex 55 38 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 48 34 6 vertex 55 38 6 vertex 48 38 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 55 34 6 vertex 48 34 6 vertex 48 34 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 55 34 6 vertex 48 34 4 vertex 55 34 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 55 38 4 vertex 48 38 4 vertex 48 38 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 55 38 4 vertex 48 38 6 vertex 55 38 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 55 33 9 vertex 60 33 9 vertex 60 39 9 endloop endfacet
facet normal 0 0 1 outer loop vertex 55 33 9 vertex 60 39 9 vertex 55 39 9 endloop endfacet
facet normal 0 -1 0 outer loop vertex 60 33 9 vertex 55 33 9 vertex 55 33 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 60 33 9 vertex 55 33 4 vertex 60 33 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 60 39 4 vertex 55 39 4 vertex 55 39 9 endloop endfacet
facet normal 0 1 0 outer loop vertex 60 39 4 vertex 55 39 9 vertex 60 39 9 endloop endfacet
facet normal -1 0 0 outer loop vertex 55 33 9 vertex 55 39 9 vertex 55 39 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 55 33 9 vertex 55 39 4 vertex 55 33 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 60 33 4 vertex 60 39 4 vertex 60 39 9 endloop endfacet
facet normal 1 0 0 outer loop vertex 60 33 4 vertex 60 39 9 vertex 60 33 9 endloop endfacet
facet normal 0 0 1 outer loop vertex 48 44 6 vertex 68 44 6 vertex 68 48 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 48 44 6 vertex 68 48 6 vertex 48 48 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 68 44 6 vertex 48 44 6 vertex 48 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 68 44 6 vertex 48 44 4 vertex 68 44 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 68 48 4 vertex 48 48 4 vertex 48 48 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 68 48 4 vertex 48 48 6 vertex 68 48 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 68 44 4 vertex 68 48 4 vertex 68 48 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 68 44 4 vertex 68 48 6 vertex 68 44 6 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 41 24 4 vertex 45 24 4 vertex 43 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 45 24 4 vertex 45 28 4 vertex 43 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 45 28 4 vertex 41 28 4 vertex 43 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 41 28 4 vertex 41 24 4 vertex 43 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 46 24 4 vertex 50 24 4 vertex 48 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 50 24 4 vertex 50 28 4 vertex 48 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 50 28 4 vertex 46 28 4 vertex 48 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 46 28 4 vertex 46 24 4 vertex 48 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 51 24 4 vertex 55 24 4 vertex 53 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 55 24 4 vertex 55 28 4 vertex 53 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 55 28 4 vertex 51 28 4 vertex 53 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 51 28 4 vertex 51 24 4 vertex 53 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 51 19 4 vertex 55 19 4 vertex 53 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 55 19 4 vertex 55 23 4 vertex 53 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 55 23 4 vertex 51 23 4 vertex 53 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 51 23 4 vertex 51 19 4 vertex 53 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 41 14 4 vertex 45 14 4 vertex 43 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 45 14 4 vertex 45 18 4 vertex 43 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 45 18 4 vertex 41 18 4 vertex 43 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 41 18 4 vertex 41 14 4 vertex 43 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 46 14 4 vertex 50 14 4 vertex 48 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 50 14 4 vertex 50 18 4 vertex 48 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 50 18 4 vertex 46 18 4 vertex 48 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 46 18 4 vertex 46 14 4 vertex 48 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 51 14 4 vertex 55 14 4 vertex 53 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 55 14 4 vertex 55 18 4 vertex 53 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 55 18 4 vertex 51 18 4 vertex 53 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 51 18 4 vertex 51 14 4 vertex 53 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 41 9 4 vertex 45 9 4 vertex 43 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 45 9 4 vertex 45 13 4 vertex 43 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 45 13 4 vertex 41 13 4 vertex 43 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 41 13 4 vertex 41 9 4 vertex 43 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 41 4 4 vertex 45 4 4 vertex 43 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 45 4 4 vertex 45 8 4 vertex 43 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 45 8 4 vertex 41 8 4 vertex 43 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 41 8 4 vertex 41 4 4 vertex 43 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 46 4 4 vertex 50 4 4 vertex 48 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 50 4 4 vertex 50 8 4 vertex 48 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 50 8 4 vertex 46 8 4 vertex 48 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 46 8 4 vertex 46 4 4 vertex 48 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 51 4 4 vertex 55 4 4 vertex 53 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 55 4 4 vertex 55 8 4 vertex 53 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 55 8 4 vertex 51 8 4 vertex 53 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 51 8 4 vertex 51 4 4 vertex 53 6 5.5 endloop endfacet
facet normal 0 0 1 outer loop vertex 71 39 7 vertex 83 39 7 vertex 83 44 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 71 39 7 vertex 83 44 7 vertex 71 44 7 endloop endfacet
facet normal 0 -1 0 outer loop vertex 83 39 7 vertex 71 39 7 vertex 71 39 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 83 39 7 vertex 71 39 4 vertex 83 39 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 83 44 4 vertex 71 44 4 vertex 71 44 7 endloop endfacet
facet normal 0 1 0 outer loop vertex 83 44 4 vertex 71 44 7 vertex 83 44 7 endloop endfacet
facet normal -1 0 0 outer loop vertex 71 39 7 vertex 71 44 7 vertex 71 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 71 39 7 vertex 71 44 4 vertex 71 39 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 83 39 4 vertex 83 44 4 vertex 83 44 7 endloop endfacet
facet normal 1 0 0 outer loop vertex 83 39 4 vertex 83 44 7 vertex 83 39 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 71 48 7 vertex 83 48 7 vertex 83 53 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 71 48 7 vertex 83 53 7 vertex 71 53 7 endloop endfacet
facet normal 0 -1 0 outer loop vertex 83 48 7 vertex 71 48 7 vertex 71 48 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 83 48 7 vertex 71 48 4 vertex 83 48 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 83 53 4 vertex 71 53 4 vertex 71 53 7 endloop endfacet
facet normal 0 1 0 outer loop vertex 83 53 4 vertex 71 53 7 vertex 83 53 7 endloop endfacet
facet normal -1 0 0 outer loop vertex 71 48 7 vertex 71 53 7 vertex 71 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 71 48 7 vertex 71 53 4 vertex 71 48 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 83 48 4 vertex 83 53 4 vertex 83 53 7 endloop endfacet
facet normal 1 0 0 outer loop vertex 83 48 4 vertex 83 53 7 vertex 83 48 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 85 36 7 vertex 97 36 7 vertex 97 41 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 85 36 7 vertex 97 41 7 vertex 85 41 7 endloop endfacet
facet normal 0 -1 0 outer loop vertex 97 36 7 vertex 85 36 7 vertex 85 36 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 97 36 7 vertex 85 36 4 vertex 97 36 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 97 41 4 vertex 85 41 4 vertex 85 41 7 endloop endfacet
facet normal 0 1 0 outer loop vertex 97 41 4 vertex 85 41 7 vertex 97 41 7 endloop endfacet
facet normal -1 0 0 outer loop vertex 85 36 7 vertex 85 41 7 vertex 85 41 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 85 36 7 vertex 85 41 4 vertex 85 36 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 97 36 4 vertex 97 41 4 vertex 97 41 7 endloop endfacet
facet normal 1 0 0 outer loop vertex 97 36 4 vertex 97 41 7 vertex 97 36 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 85 43 7 vertex 97 43 7 vertex 97 48 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 85 43 7 vertex 97 48 7 vertex 85 48 7 endloop endfacet
facet normal 0 -1 0 outer loop vertex 97 43 7 vertex 85 43 7 vertex 85 43 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 97 43 7 vertex 85 43 4 vertex 97 43 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 97 48 4 vertex 85 48 4 vertex 85 48 7 endloop endfacet
facet normal 0 1 0 outer loop vertex 97 48 4 vertex 85 48 7 vertex 97 48 7 endloop endfacet
facet normal -1 0 0 outer loop vertex 85 43 7 vertex 85 48 7 vertex 85 48 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 85 43 7 vertex 85 48 4 vertex 85 43 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 97 43 4 vertex 97 48 4 vertex 97 48 7 endloop endfacet
facet normal 1 0 0 outer loop vertex 97 43 4 vertex 97 48 7 vertex 97 43 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 85 50 7 vertex 97 50 7 vertex 97 55 7 endloop endfacet
facet normal 0 0 1 outer loop vertex 85 50 7 vertex 97 55 7 vertex 85 55 7 endloop endfacet
facet normal 0 -1 0 outer loop vertex 97 50 7 vertex 85 50 7 vertex 85 50 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 97 50 7 vertex 85 50 4 vertex 97 50 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 97 55 4 vertex 85 55 4 vertex 85 55 7 endloop endfacet
facet normal 0 1 0 outer loop vertex 97 55 4 vertex 85 55 7 vertex 97 55 7 endloop endfacet
facet normal -1 0 0 outer loop vertex 85 50 7 vertex 85 55 7 vertex 85 55 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 85 50 7 vertex 85 55 4 vertex 85 50 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 97 50 4 vertex 97 55 4 vertex 97 55 7 endloop endfacet
facet normal 1 0 0 outer loop vertex 97 50 4 vertex 97 55 7 vertex 97 50 7 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 77 24 4 vertex 81 24 4 vertex 79 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 81 24 4 vertex 81 28 4 vertex 79 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 81 28 4 vertex 77 28 4 vertex 79 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 77 28 4 vertex 77 24 4 vertex 79 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 82 24 4 vertex 86 24 4 vertex 84 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 86 24 4 vertex 86 28 4 vertex 84 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 86 28 4 vertex 82 28 4 vertex 84 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 82 28 4 vertex 82 24 4 vertex 84 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 87 24 4 vertex 91 24 4 vertex 89 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 91 24 4 vertex 91 28 4 vertex 89 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 91 28 4 vertex 87 28 4 vertex 89 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 87 28 4 vertex 87 24 4 vertex 89 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 87 19 4 vertex 91 19 4 vertex 89 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 91 19 4 vertex 91 23 4 vertex 89 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 91 23 4 vertex 87 23 4 vertex 89 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 87 23 4 vertex 87 19 4 vertex 89 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 77 14 4 vertex 81 14 4 vertex 79 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 81 14 4 vertex 81 18 4 vertex 79 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 81 18 4 vertex 77 18 4 vertex 79 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 77 18 4 vertex 77 14 4 vertex 79 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 82 14 4 vertex 86 14 4 vertex 84 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 86 14 4 vertex 86 18 4 vertex 84 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 86 18 4 vertex 82 18 4 vertex 84 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 82 18 4 vertex 82 14 4 vertex 84 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 87 14 4 vertex 91 14 4 vertex 89 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 91 14 4 vertex 91 18 4 vertex 89 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 91 18 4 vertex 87 18 4 vertex 89 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 87 18 4 vertex 87 14 4 vertex 89 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 87 9 4 vertex 91 9 4 vertex 89 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 91 9 4 vertex 91 13 4 vertex 89 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 91 13 4 vertex 87 13 4 vertex 89 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 87 13 4 vertex 87 9 4 vertex 89 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 77 4 4 vertex 81 4 4 vertex 79 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 81 4 4 vertex 81 8 4 vertex 79 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 81 8 4 vertex 77 8 4 vertex 79 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 77 8 4 vertex 77 4 4 vertex 79 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 82 4 4 vertex 86 4 4 vertex 84 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 86 4 4 vertex 86 8 4 vertex 84 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 86 8 4 vertex 82 8 4 vertex 84 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 82 8 4 vertex 82 4 4 vertex 84 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 87 4 4 vertex 91 4 4 vertex 89 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 91 4 4 vertex 91 8 4 vertex 89 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 91 8 4 vertex 87 8 4 vertex 89 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 87 8 4 vertex 87 4 4 vertex 89 6 5.5 endloop endfacet
facet normal 0 0 1 outer loop vertex 102 42 30 vertex 117 42 30 vertex 117 54 30 endloop endfacet
facet normal 0 0 1 outer loop vertex 102 42 30 vertex 117 54 30 vertex 102 54 30 endloop endfacet
facet normal -1 0 0 outer loop vertex 102 42 30 vertex 102 54 30 vertex 102 54 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 102 42 30 vertex 102 54 4 vertex 102 42 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 117 42 4 vertex 117 54 4 vertex 117 54 30 endloop endfacet
facet normal 1 0 0 outer loop vertex 117 42 4 vertex 117 54 30 vertex 117 42 30 endloop endfacet
facet normal 0 1 0 outer loop vertex 117 54 4 vertex 102 54 4 vertex 102 54 30 endloop endfacet
facet normal 0 1 0 outer loop vertex 117 54 4 vertex 102 54 30 vertex 117 54 30 endloop endfacet
facet normal 0 -1 0 outer loop vertex 103 42 30 vertex 102 42 30 vertex 102 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 103 42 30 vertex 102 42 4 vertex 103 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 117 42 30 vertex 116 42 30 vertex 116 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 117 42 30 vertex 116 42 4 vertex 117 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 116 42 30 vertex 103 42 30 vertex 103 42 29 endloop endfacet
facet normal 0 -1 0 outer loop vertex 116 42 30 vertex 103 42 29 vertex 116 42 29 endloop endfacet
facet normal 1 0 0 outer loop vertex 103 42 4 vertex 103 53 4 vertex 103 53 29 endloop endfacet
facet normal 1 0 0 outer loop vertex 103 42 4 vertex 103 53 29 vertex 103 42 29 endloop endfacet
facet normal -1 0 0 outer loop vertex 116 42 29 vertex 116 53 29 vertex 116 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 116 42 29 vertex 116 53 4 vertex 116 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 116 53 29 vertex 103 53 29 vertex 103 53 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 116 53 29 vertex 103 53 4 vertex 116 53 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 103 53 29 vertex 116 53 29 vertex 116 42 29 endloop endfacet
facet normal 0 0 -1 outer loop vertex 103 53 29 vertex 116 42 29 vertex 103 42 29 endloop endfacet
facet normal 0 0 1 outer loop vertex 104 44 24 vertex 106 44 24 vertex 106 53 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 104 44 24 vertex 106 53 24 vertex 104 53 24 endloop endfacet
facet normal 0 -1 0 outer loop vertex 106 44 24 vertex 104 44 24 vertex 104 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 106 44 24 vertex 104 44 4 vertex 106 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 104 44 24 vertex 104 53 24 vertex 104 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 104 44 24 vertex 104 53 4 vertex 104 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 106 44 4 vertex 106 53 4 vertex 106 53 24 endloop endfacet
facet normal 1 0 0 outer loop vertex 106 44 4 vertex 106 53 24 vertex 106 44 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 107 37 26 vertex 109 37 26 vertex 109 47 26 endloop endfacet
facet normal 0 0 1 outer loop vertex 107 37 26 vertex 109 47 26 vertex 107 47 26 endloop endfacet
facet normal 0 -1 0 outer loop vertex 109 37 26 vertex 107 37 26 vertex 107 37 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 109 37 26 vertex 107 37 4 vertex 109 37 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 109 47 4 vertex 107 47 4 vertex 107 47 26 endloop endfacet
facet normal 0 1 0 outer loop vertex 109 47 4 vertex 107 47 26 vertex 109 47 26 endloop endfacet
facet normal -1 0 0 outer loop vertex 107 37 26 vertex 107 47 26 vertex 107 47 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 107 37 26 vertex 107 47 4 vertex 107 37 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 109 37 4 vertex 109 47 4 vertex 109 47 26 endloop endfacet
facet normal 1 0 0 outer loop vertex 109 37 4 vertex 109 47 26 vertex 109 37 26 endloop endfacet
facet normal 0 0 1 outer loop vertex 110 44 23 vertex 112 44 23 vertex 112 53 23 endloop endfacet
facet normal 0 0 1 outer loop vertex 110 44 23 vertex 112 53 23 vertex 110 53 23 endloop endfacet
facet normal 0 -1 0 outer loop vertex 112 44 23 vertex 110 44 23 vertex 110 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 112 44 23 vertex 110 44 4 vertex 112 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 110 44 23 vertex 110 53 23 vertex 110 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 110 44 23 vertex 110 53 4 vertex 110 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 112 44 4 vertex 112 53 4 vertex 112 53 23 endloop endfacet
facet normal 1 0 0 outer loop vertex 112 44 4 vertex 112 53 23 vertex 112 44 23 endloop endfacet
facet normal 0 0 1 outer loop vertex 113 37 25 vertex 115 37 25 vertex 115 47 25 endloop endfacet
facet normal 0 0 1 outer loop vertex 113 37 25 vertex 115 47 25 vertex 113 47 25 endloop endfacet
facet normal 0 -1 0 outer loop vertex 115 37 25 vertex 113 37 25 vertex 113 37 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 115 37 25 vertex 113 37 4 vertex 115 37 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 115 47 4 vertex 113 47 4 vertex 113 47 25 endloop endfacet
facet normal 0 1 0 outer loop vertex 115 47 4 vertex 113 47 25 vertex 115 47 25 endloop endfacet
facet normal -1 0 0 outer loop vertex 113 37 25 vertex 113 47 25 vertex 113 47 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 113 37 25 vertex 113 47 4 vertex 113 37 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 115 37 4 vertex 115 47 4 vertex 115 47 25 endloop endfacet
facet normal 1 0 0 outer loop vertex 115 37 4 vertex 115 47 25 vertex 115 37 25 endloop endfacet
facet normal 0 0 1 outer loop vertex 119 42 30 vertex 134 42 30 vertex 134 54 30 endloop endfacet
facet normal 0 0 1 outer loop vertex 119 42 30 vertex 134 54 30 vertex 119 54 30 endloop endfacet
facet normal -1 0 0 outer loop vertex 119 42 30 vertex 119 54 30 vertex 119 54 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 119 42 30 vertex 119 54 4 vertex 119 42 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 134 42 4 vertex 134 54 4 vertex 134 54 30 endloop endfacet
facet normal 1 0 0 outer loop vertex 134 42 4 vertex 134 54 30 vertex 134 42 30 endloop endfacet
facet normal 0 1 0 outer loop vertex 134 54 4 vertex 119 54 4 vertex 119 54 30 endloop endfacet
facet normal 0 1 0 outer loop vertex 134 54 4 vertex 119 54 30 vertex 134 54 30 endloop endfacet
facet normal 0 -1 0 outer loop vertex 120 42 30 vertex 119 42 30 vertex 119 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 120 42 30 vertex 119 42 4 vertex 120 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 134 42 30 vertex 133 42 30 vertex 133 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 134 42 30 vertex 133 42 4 vertex 134 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 133 42 30 vertex 120 42 30 vertex 120 42 29 endloop endfacet
facet normal 0 -1 0 outer loop vertex 133 42 30 vertex 120 42 29 vertex 133 42 29 endloop endfacet
facet normal 1 0 0 outer loop vertex 120 42 4 vertex 120 53 4 vertex 120 53 29 endloop endfacet
facet normal 1 0 0 outer loop vertex 120 42 4 vertex 120 53 29 vertex 120 42 29 endloop endfacet
facet normal -1 0 0 outer loop vertex 133 42 29 vertex 133 53 29 vertex 133 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 133 42 29 vertex 133 53 4 vertex 133 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 133 53 29 vertex 120 53 29 vertex 120 53 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 133 53 29 vertex 120 53 4 vertex 133 53 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 120 53 29 vertex 133 53 29 vertex 133 42 29 endloop endfacet
facet normal 0 0 -1 outer loop vertex 120 53 29 vertex 133 42 29 vertex 120 42 29 endloop endfacet
facet normal 0 0 1 outer loop vertex 121 37 26 vertex 123 37 26 vertex 123 47 26 endloop endfacet
facet normal 0 0 1 outer loop vertex 121 37 26 vertex 123 47 26 vertex 121 47 26 endloop endfacet
facet normal 0 -1 0 outer loop vertex 123 37 26 vertex 121 37 26 vertex 121 37 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 123 37 26 vertex 121 37 4 vertex 123 37 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 123 47 4 vertex 121 47 4 vertex 121 47 26 endloop endfacet
facet normal 0 1 0 outer loop vertex 123 47 4 vertex 121 47 26 vertex 123 47 26 endloop endfacet
facet normal -1 0 0 outer loop vertex 121 37 26 vertex 121 47 26 vertex 121 47 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 121 37 26 vertex 121 47 4 vertex 121 37 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 123 37 4 vertex 123 47 4 vertex 123 47 26 endloop endfacet
facet normal 1 0 0 outer loop vertex 123 37 4 vertex 123 47 26 vertex 123 37 26 endloop endfacet
facet normal 0 0 1 outer loop vertex 124 44 23 vertex 126 44 23 vertex 126 53 23 endloop endfacet
facet normal 0 0 1 outer loop vertex 124 44 23 vertex 126 53 23 vertex 124 53 23 endloop endfacet
facet normal 0 -1 0 outer loop vertex 126 44 23 vertex 124 44 23 vertex 124 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 126 44 23 vertex 124 44 4 vertex 126 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 124 44 23 vertex 124 53 23 vertex 124 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 124 44 23 vertex 124 53 4 vertex 124 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 126 44 4 vertex 126 53 4 vertex 126 53 23 endloop endfacet
facet normal 1 0 0 outer loop vertex 126 44 4 vertex 126 53 23 vertex 126 44 23 endloop endfacet
facet normal 0 0 1 outer loop vertex 127 37 25 vertex 129 37 25 vertex 129 47 25 endloop endfacet
facet normal 0 0 1 outer loop vertex 127 37 25 vertex 129 47 25 vertex 127 47 25 endloop endfacet
facet normal 0 -1 0 outer loop vertex 129 37 25 vertex 127 37 25 vertex 127 37 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 129 37 25 vertex 127 37 4 vertex 129 37 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 129 47 4 vertex 127 47 4 vertex 127 47 25 endloop endfacet
facet normal 0 1 0 outer loop vertex 129 47 4 vertex 127 47 25 vertex 129 47 25 endloop endfacet
facet normal -1 0 0 outer loop vertex 127 37 25 vertex 127 47 25 vertex 127 47 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 127 37 25 vertex 127 47 4 vertex 127 37 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 129 37 4 vertex 129 47 4 vertex 129 47 25 endloop endfacet
facet normal 1 0 0 outer loop vertex 129 37 4 vertex 129 47 25 vertex 129 37 25 endloop endfacet
facet normal 0 0 1 outer loop vertex 130 44 24 vertex 132 44 24 vertex 132 53 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 130 44 24 vertex 132 53 24 vertex 130 53 24 endloop endfacet
facet normal 0 -1 0 outer loop vertex 132 44 24 vertex 130 44 24 vertex 130 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 132 44 24 vertex 130 44 4 vertex 132 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 130 44 24 vertex 130 53 24 vertex 130 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 130 44 24 vertex 130 53 4 vertex 130 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 132 44 4 vertex 132 53 4 vertex 132 53 24 endloop endfacet
facet normal 1 0 0 outer loop vertex 132 44 4 vertex 132 53 24 vertex 132 44 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 136 42 30 vertex 151 42 30 vertex 151 54 30 endloop endfacet
facet normal 0 0 1 outer loop vertex 136 42 30 vertex 151 54 30 vertex 136 54 30 endloop endfacet
facet normal -1 0 0 outer loop vertex 136 42 30 vertex 136 54 30 vertex 136 54 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 136 42 30 vertex 136 54 4 vertex 136 42 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 151 42 4 vertex 151 54 4 vertex 151 54 30 endloop endfacet
facet normal 1 0 0 outer loop vertex 151 42 4 vertex 151 54 30 vertex 151 42 30 endloop endfacet
facet normal 0 1 0 outer loop vertex 151 54 4 vertex 136 54 4 vertex 136 54 30 endloop endfacet
facet normal 0 1 0 outer loop vertex 151 54 4 vertex 136 54 30 vertex 151 54 30 endloop endfacet
facet normal 0 -1 0 outer loop vertex 137 42 30 vertex 136 42 30 vertex 136 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 137 42 30 vertex 136 42 4 vertex 137 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 151 42 30 vertex 150 42 30 vertex 150 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 151 42 30 vertex 150 42 4 vertex 151 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 150 42 30 vertex 137 42 30 vertex 137 42 29 endloop endfacet
facet normal 0 -1 0 outer loop vertex 150 42 30 vertex 137 42 29 vertex 150 42 29 endloop endfacet
facet normal 1 0 0 outer loop vertex 137 42 4 vertex 137 53 4 vertex 137 53 29 endloop endfacet
facet normal 1 0 0 outer loop vertex 137 42 4 vertex 137 53 29 vertex 137 42 29 endloop endfacet
facet normal -1 0 0 outer loop vertex 150 42 29 vertex 150 53 29 vertex 150 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 150 42 29 vertex 150 53 4 vertex 150 42 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 150 53 29 vertex 137 53 29 vertex 137 53 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 150 53 29 vertex 137 53 4 vertex 150 53 4 endloop endfacet
facet normal 0 0 -1 outer loop vertex 137 53 29 vertex 150 53 29 vertex 150 42 29 endloop endfacet
facet normal 0 0 -1 outer loop vertex 137 53 29 vertex 150 42 29 vertex 137 42 29 endloop endfacet
facet normal 0 0 1 outer loop vertex 138 44 23 vertex 140 44 23 vertex 140 53 23 endloop endfacet
facet normal 0 0 1 outer loop vertex 138 44 23 vertex 140 53 23 vertex 138 53 23 endloop endfacet
facet normal 0 -1 0 outer loop vertex 140 44 23 vertex 138 44 23 vertex 138 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 140 44 23 vertex 138 44 4 vertex 140 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 138 44 23 vertex 138 53 23 vertex 138 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 138 44 23 vertex 138 53 4 vertex 138 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 140 44 4 vertex 140 53 4 vertex 140 53 23 endloop endfacet
facet normal 1 0 0 outer loop vertex 140 44 4 vertex 140 53 23 vertex 140 44 23 endloop endfacet
facet normal 0 0 1 outer loop vertex 141 44 25 vertex 143 44 25 vertex 143 53 25 endloop endfacet
facet normal 0 0 1 outer loop vertex 141 44 25 vertex 143 53 25 vertex 141 53 25 endloop endfacet
facet normal 0 -1 0 outer loop vertex 143 44 25 vertex 141 44 25 vertex 141 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 143 44 25 vertex 141 44 4 vertex 143 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 141 44 25 vertex 141 53 25 vertex 141 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 141 44 25 vertex 141 53 4 vertex 141 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 143 44 4 vertex 143 53 4 vertex 143 53 25 endloop endfacet
facet normal 1 0 0 outer loop vertex 143 44 4 vertex 143 53 25 vertex 143 44 25 endloop endfacet
facet normal 0 0 1 outer loop vertex 144 37 24 vertex 146 37 24 vertex 146 47 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 144 37 24 vertex 146 47 24 vertex 144 47 24 endloop endfacet
facet normal 0 -1 0 outer loop vertex 146 37 24 vertex 144 37 24 vertex 144 37 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 146 37 24 vertex 144 37 4 vertex 146 37 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 146 47 4 vertex 144 47 4 vertex 144 47 24 endloop endfacet
facet normal 0 1 0 outer loop vertex 146 47 4 vertex 144 47 24 vertex 146 47 24 endloop endfacet
facet normal -1 0 0 outer loop vertex 144 37 24 vertex 144 47 24 vertex 144 47 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 144 37 24 vertex 144 47 4 vertex 144 37 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 146 37 4 vertex 146 47 4 vertex 146 47 24 endloop endfacet
facet normal 1 0 0 outer loop vertex 146 37 4 vertex 146 47 24 vertex 146 37 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 147 44 26 vertex 149 44 26 vertex 149 53 26 endloop endfacet
facet normal 0 0 1 outer loop vertex 147 44 26 vertex 149 53 26 vertex 147 53 26 endloop endfacet
facet normal 0 -1 0 outer loop vertex 149 44 26 vertex 147 44 26 vertex 147 44 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 149 44 26 vertex 147 44 4 vertex 149 44 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 147 44 26 vertex 147 53 26 vertex 147 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 147 44 26 vertex 147 53 4 vertex 147 44 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 149 44 4 vertex 149 53 4 vertex 149 53 26 endloop endfacet
facet normal 1 0 0 outer loop vertex 149 44 4 vertex 149 53 26 vertex 149 44 26 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 120 24 4 vertex 124 24 4 vertex 122 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 124 24 4 vertex 124 28 4 vertex 122 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 124 28 4 vertex 120 28 4 vertex 122 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 120 28 4 vertex 120 24 4 vertex 122 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 130 24 4 vertex 134 24 4 vertex 132 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 134 24 4 vertex 134 28 4 vertex 132 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 134 28 4 vertex 130 28 4 vertex 132 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 130 28 4 vertex 130 24 4 vertex 132 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 120 19 4 vertex 124 19 4 vertex 122 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 124 19 4 vertex 124 23 4 vertex 122 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 124 23 4 vertex 120 23 4 vertex 122 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 120 23 4 vertex 120 19 4 vertex 122 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 130 19 4 vertex 134 19 4 vertex 132 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 134 19 4 vertex 134 23 4 vertex 132 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 134 23 4 vertex 130 23 4 vertex 132 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 130 23 4 vertex 130 19 4 vertex 132 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 120 14 4 vertex 124 14 4 vertex 122 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 124 14 4 vertex 124 18 4 vertex 122 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 124 18 4 vertex 120 18 4 vertex 122 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 120 18 4 vertex 120 14 4 vertex 122 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 125 14 4 vertex 129 14 4 vertex 127 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 129 14 4 vertex 129 18 4 vertex 127 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 129 18 4 vertex 125 18 4 vertex 127 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 125 18 4 vertex 125 14 4 vertex 127 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 130 14 4 vertex 134 14 4 vertex 132 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 134 14 4 vertex 134 18 4 vertex 132 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 134 18 4 vertex 130 18 4 vertex 132 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 130 18 4 vertex 130 14 4 vertex 132 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 130 9 4 vertex 134 9 4 vertex 132 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 134 9 4 vertex 134 13 4 vertex 132 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 134 13 4 vertex 130 13 4 vertex 132 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 130 13 4 vertex 130 9 4 vertex 132 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 130 4 4 vertex 134 4 4 vertex 132 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 134 4 4 vertex 134 8 4 vertex 132 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 134 8 4 vertex 130 8 4 vertex 132 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 130 8 4 vertex 130 4 4 vertex 132 6 5.5 endloop endfacet
facet normal 0 0 1 outer loop vertex 156 36 6 vertex 180 36 6 vertex 180 58 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 156 36 6 vertex 180 58 6 vertex 156 58 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 180 36 6 vertex 156 36 6 vertex 156 36 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 180 36 6 vertex 156 36 4 vertex 180 36 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 180 58 4 vertex 156 58 4 vertex 156 58 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 180 58 4 vertex 156 58 6 vertex 180 58 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 156 36 6 vertex 156 58 6 vertex 156 58 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 156 36 6 vertex 156 58 4 vertex 156 36 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 180 36 4 vertex 180 58 4 vertex 180 58 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 180 36 4 vertex 180 58 6 vertex 180 36 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 159 42 24 vertex 161 42 24 vertex 161 52 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 159 42 24 vertex 161 52 24 vertex 159 52 24 endloop endfacet
facet normal 0 -1 0 outer loop vertex 161 42 24 vertex 159 42 24 vertex 159 42 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 161 42 24 vertex 159 42 6 vertex 161 42 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 161 52 6 vertex 159 52 6 vertex 159 52 24 endloop endfacet
facet normal 0 1 0 outer loop vertex 161 52 6 vertex 159 52 24 vertex 161 52 24 endloop endfacet
facet normal -1 0 0 outer loop vertex 159 42 24 vertex 159 52 24 vertex 159 52 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 159 42 24 vertex 159 52 6 vertex 159 42 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 161 42 6 vertex 161 52 6 vertex 161 52 24 endloop endfacet
facet normal 1 0 0 outer loop vertex 161 42 6 vertex 161 52 24 vertex 161 42 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 163 42 22 vertex 165 42 22 vertex 165 52 22 endloop endfacet
facet normal 0 0 1 outer loop vertex 163 42 22 vertex 165 52 22 vertex 163 52 22 endloop endfacet
facet normal 0 -1 0 outer loop vertex 165 42 22 vertex 163 42 22 vertex 163 42 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 165 42 22 vertex 163 42 6 vertex 165 42 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 165 52 6 vertex 163 52 6 vertex 163 52 22 endloop endfacet
facet normal 0 1 0 outer loop vertex 165 52 6 vertex 163 52 22 vertex 165 52 22 endloop endfacet
facet normal -1 0 0 outer loop vertex 163 42 22 vertex 163 52 22 vertex 163 52 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 163 42 22 vertex 163 52 6 vertex 163 42 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 165 42 6 vertex 165 52 6 vertex 165 52 22 endloop endfacet
facet normal 1 0 0 outer loop vertex 165 42 6 vertex 165 52 22 vertex 165 42 22 endloop endfacet
facet normal 0 0 1 outer loop vertex 167 42 20 vertex 169 42 20 vertex 169 52 20 endloop endfacet
facet normal 0 0 1 outer loop vertex 167 42 20 vertex 169 52 20 vertex 167 52 20 endloop endfacet
facet normal 0 -1 0 outer loop vertex 169 42 20 vertex 167 42 20 vertex 167 42 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 169 42 20 vertex 167 42 6 vertex 169 42 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 169 52 6 vertex 167 52 6 vertex 167 52 20 endloop endfacet
facet normal 0 1 0 outer loop vertex 169 52 6 vertex 167 52 20 vertex 169 52 20 endloop endfacet
facet normal -1 0 0 outer loop vertex 167 42 20 vertex 167 52 20 vertex 167 52 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 167 42 20 vertex 167 52 6 vertex 167 42 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 169 42 6 vertex 169 52 6 vertex 169 52 20 endloop endfacet
facet normal 1 0 0 outer loop vertex 169 42 6 vertex 169 52 20 vertex 169 42 20 endloop endfacet
facet normal 0 0 1 outer loop vertex 171 42 18 vertex 173 42 18 vertex 173 52 18 endloop endfacet
facet normal 0 0 1 outer loop vertex 171 42 18 vertex 173 52 18 vertex 171 52 18 endloop endfacet
facet normal 0 -1 0 outer loop vertex 173 42 18 vertex 171 42 18 vertex 171 42 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 173 42 18 vertex 171 42 6 vertex 173 42 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 173 52 6 vertex 171 52 6 vertex 171 52 18 endloop endfacet
facet normal 0 1 0 outer loop vertex 173 52 6 vertex 171 52 18 vertex 173 52 18 endloop endfacet
facet normal -1 0 0 outer loop vertex 171 42 18 vertex 171 52 18 vertex 171 52 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 171 42 18 vertex 171 52 6 vertex 171 42 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 173 42 6 vertex 173 52 6 vertex 173 52 18 endloop endfacet
facet normal 1 0 0 outer loop vertex 173 42 6 vertex 173 52 18 vertex 173 42 18 endloop endfacet
facet normal 0 0 1 outer loop vertex 175 42 16 vertex 177 42 16 vertex 177 52 16 endloop endfacet
facet normal 0 0 1 outer loop vertex 175 42 16 vertex 177 52 16 vertex 175 52 16 endloop endfacet
facet normal 0 -1 0 outer loop vertex 177 42 16 vertex 175 42 16 vertex 175 42 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 177 42 16 vertex 175 42 6 vertex 177 42 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 177 52 6 vertex 175 52 6 vertex 175 52 16 endloop endfacet
facet normal 0 1 0 outer loop vertex 177 52 6 vertex 175 52 16 vertex 177 52 16 endloop endfacet
facet normal -1 0 0 outer loop vertex 175 42 16 vertex 175 52 16 vertex 175 52 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 175 42 16 vertex 175 52 6 vertex 175 42 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 177 42 6 vertex 177 52 6 vertex 177 52 16 endloop endfacet
facet normal 1 0 0 outer loop vertex 177 42 6 vertex 177 52 16 vertex 177 42 16 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 161 24 4 vertex 165 24 4 vertex 163 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 165 24 4 vertex 165 28 4 vertex 163 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 165 28 4 vertex 161 28 4 vertex 163 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 161 28 4 vertex 161 24 4 vertex 163 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 166 24 4 vertex 170 24 4 vertex 168 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 170 24 4 vertex 170 28 4 vertex 168 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 170 28 4 vertex 166 28 4 vertex 168 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 166 28 4 vertex 166 24 4 vertex 168 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 171 24 4 vertex 175 24 4 vertex 173 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 175 24 4 vertex 175 28 4 vertex 173 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 175 28 4 vertex 171 28 4 vertex 173 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 171 28 4 vertex 171 24 4 vertex 173 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 161 19 4 vertex 165 19 4 vertex 163 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 165 19 4 vertex 165 23 4 vertex 163 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 165 23 4 vertex 161 23 4 vertex 163 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 161 23 4 vertex 161 19 4 vertex 163 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 161 14 4 vertex 165 14 4 vertex 163 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 165 14 4 vertex 165 18 4 vertex 163 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 165 18 4 vertex 161 18 4 vertex 163 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 161 18 4 vertex 161 14 4 vertex 163 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 166 14 4 vertex 170 14 4 vertex 168 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 170 14 4 vertex 170 18 4 vertex 168 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 170 18 4 vertex 166 18 4 vertex 168 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 166 18 4 vertex 166 14 4 vertex 168 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 171 14 4 vertex 175 14 4 vertex 173 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 175 14 4 vertex 175 18 4 vertex 173 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 175 18 4 vertex 171 18 4 vertex 173 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 171 18 4 vertex 171 14 4 vertex 173 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 171 9 4 vertex 175 9 4 vertex 173 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 175 9 4 vertex 175 13 4 vertex 173 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 175 13 4 vertex 171 13 4 vertex 173 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 171 13 4 vertex 171 9 4 vertex 173 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 161 4 4 vertex 165 4 4 vertex 163 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 165 4 4 vertex 165 8 4 vertex 163 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 165 8 4 vertex 161 8 4 vertex 163 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 161 8 4 vertex 161 4 4 vertex 163 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 166 4 4 vertex 170 4 4 vertex 168 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 170 4 4 vertex 170 8 4 vertex 168 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 170 8 4 vertex 166 8 4 vertex 168 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 166 8 4 vertex 166 4 4 vertex 168 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 171 4 4 vertex 175 4 4 vertex 173 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 175 4 4 vertex 175 8 4 vertex 173 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 175 8 4 vertex 171 8 4 vertex 173 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 171 8 4 vertex 171 4 4 vertex 173 6 5.5 endloop endfacet
facet normal 0 0 1 outer loop vertex 202 36 24 vertex 222 36 24 vertex 222 56 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 202 36 24 vertex 222 56 24 vertex 202 56 24 endloop endfacet
facet normal 0 -1 0 outer loop vertex 222 36 24 vertex 202 36 24 vertex 202 36 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 222 36 24 vertex 202 36 4 vertex 222 36 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 222 56 4 vertex 202 56 4 vertex 202 56 24 endloop endfacet
facet normal 0 1 0 outer loop vertex 222 56 4 vertex 202 56 24 vertex 222 56 24 endloop endfacet
facet normal -1 0 0 outer loop vertex 202 36 24 vertex 202 56 24 vertex 202 56 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 202 36 24 vertex 202 56 4 vertex 202 36 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 222 36 4 vertex 222 56 4 vertex 222 56 24 endloop endfacet
facet normal 1 0 0 outer loop vertex 222 36 4 vertex 222 56 24 vertex 222 36 24 endloop endfacet
facet normal 0 0 1 outer loop vertex 207 41 27 vertex 217 41 27 vertex 217 51 27 endloop endfacet
facet normal 0 0 1 outer loop vertex 207 41 27 vertex 217 51 27 vertex 207 51 27 endloop endfacet
facet normal 0 -1 0 outer loop vertex 217 41 27 vertex 207 41 27 vertex 207 41 24 endloop endfacet
facet normal 0 -1 0 outer loop vertex 217 41 27 vertex 207 41 24 vertex 217 41 24 endloop endfacet
facet normal 0 1 0 outer loop vertex 217 51 24 vertex 207 51 24 vertex 207 51 27 endloop endfacet
facet normal 0 1 0 outer loop vertex 217 51 24 vertex 207 51 27 vertex 217 51 27 endloop endfacet
facet normal -1 0 0 outer loop vertex 207 41 27 vertex 207 51 27 vertex 207 51 24 endloop endfacet
facet normal -1 0 0 outer loop vertex 207 41 27 vertex 207 51 24 vertex 207 41 24 endloop endfacet
facet normal 1 0 0 outer loop vertex 217 41 24 vertex 217 51 24 vertex 217 51 27 endloop endfacet
facet normal 1 0 0 outer loop vertex 217 41 24 vertex 217 51 27 vertex 217 41 27 endloop endfacet
facet normal 0 0 1 outer loop vertex 206 35 11 vertex 218 35 11 vertex 218 36 11 endloop endfacet
facet normal 0 0 1 outer loop vertex 206 35 11 vertex 218 36 11 vertex 206 36 11 endloop endfacet
facet normal 0 0 -1 outer loop vertex 206 36 9 vertex 218 36 9 vertex 218 35 9 endloop endfacet
facet normal 0 0 -1 outer loop vertex 206 36 9 vertex 218 35 9 vertex 206 35 9 endloop endfacet
facet normal 0 -1 0 outer loop vertex 218 35 11 vertex 206 35 11 vertex 206 35 9 endloop endfacet
facet normal 0 -1 0 outer loop vertex 218 35 11 vertex 206 35 9 vertex 218 35 9 endloop endfacet
facet normal -1 0 0 outer loop vertex 206 35 11 vertex 206 36 11 vertex 206 36 9 endloop endfacet
facet normal -1 0 0 outer loop vertex 206 35 11 vertex 206 36 9 vertex 206 35 9 endloop endfacet
facet normal 1 0 0 outer loop vertex 218 35 9 vertex 218 36 9 vertex 218 36 11 endloop endfacet
facet normal 1 0 0 outer loop vertex 218 35 9 vertex 218 36 11 vertex 218 35 11 endloop endfacet
facet normal 0 0 1 outer loop vertex 206 35 15 vertex 218 35 15 vertex 218 36 15 endloop endfacet
facet normal 0 0 1 outer loop vertex 206 35 15 vertex 218 36 15 vertex 206 36 15 endloop endfacet
facet normal 0 0 -1 outer loop vertex 206 36 13 vertex 218 36 13 vertex 218 35 13 endloop endfacet
facet normal 0 0 -1 outer loop vertex 206 36 13 vertex 218 35 13 vertex 206 35 13 endloop endfacet
facet normal 0 -1 0 outer loop vertex 218 35 15 vertex 206 35 15 vertex 206 35 13 endloop endfacet
facet normal 0 -1 0 outer loop vertex 218 35 15 vertex 206 35 13 vertex 218 35 13 endloop endfacet
facet normal -1 0 0 outer loop vertex 206 35 15 vertex 206 36 15 vertex 206 36 13 endloop endfacet
facet normal -1 0 0 outer loop vertex 206 35 15 vertex 206 36 13 vertex 206 35 13 endloop endfacet
facet normal 1 0 0 outer loop vertex 218 35 13 vertex 218 36 13 vertex 218 36 15 endloop endfacet
facet normal 1 0 0 outer loop vertex 218 35 13 vertex 218 36 15 vertex 218 35 15 endloop endfacet
facet normal 0 0 1 outer loop vertex 206 35 19 vertex 218 35 19 vertex 218 36 19 endloop endfacet
facet normal 0 0 1 outer loop vertex 206 35 19 vertex 218 36 19 vertex 206 36 19 endloop endfacet
facet normal 0 0 -1 outer loop vertex 206 36 17 vertex 218 36 17 vertex 218 35 17 endloop endfacet
facet normal 0 0 -1 outer loop vertex 206 36 17 vertex 218 35 17 vertex 206 35 17 endloop endfacet
facet normal 0 -1 0 outer loop vertex 218 35 19 vertex 206 35 19 vertex 206 35 17 endloop endfacet
facet normal 0 -1 0 outer loop vertex 218 35 19 vertex 206 35 17 vertex 218 35 17 endloop endfacet
facet normal -1 0 0 outer loop vertex 206 35 19 vertex 206 36 19 vertex 206 36 17 endloop endfacet
facet normal -1 0 0 outer loop vertex 206 35 19 vertex 206 36 17 vertex 206 35 17 endloop endfacet
facet normal 1 0 0 outer loop vertex 218 35 17 vertex 218 36 17 vertex 218 36 19 endloop endfacet
facet normal 1 0 0 outer loop vertex 218 35 17 vertex 218 36 19 vertex 218 35 19 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 205 24 4 vertex 209 24 4 vertex 207 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 209 24 4 vertex 209 28 4 vertex 207 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 209 28 4 vertex 205 28 4 vertex 207 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 205 28 4 vertex 205 24 4 vertex 207 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 210 24 4 vertex 214 24 4 vertex 212 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 214 24 4 vertex 214 28 4 vertex 212 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 214 28 4 vertex 210 28 4 vertex 212 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 210 28 4 vertex 210 24 4 vertex 212 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 215 24 4 vertex 219 24 4 vertex 217 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 219 24 4 vertex 219 28 4 vertex 217 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 219 28 4 vertex 215 28 4 vertex 217 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 215 28 4 vertex 215 24 4 vertex 217 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 205 19 4 vertex 209 19 4 vertex 207 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 209 19 4 vertex 209 23 4 vertex 207 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 209 23 4 vertex 205 23 4 vertex 207 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 205 23 4 vertex 205 19 4 vertex 207 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 205 14 4 vertex 209 14 4 vertex 207 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 209 14 4 vertex 209 18 4 vertex 207 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 209 18 4 vertex 205 18 4 vertex 207 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 205 18 4 vertex 205 14 4 vertex 207 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 210 14 4 vertex 214 14 4 vertex 212 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 214 14 4 vertex 214 18 4 vertex 212 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 214 18 4 vertex 210 18 4 vertex 212 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 210 18 4 vertex 210 14 4 vertex 212 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 215 14 4 vertex 219 14 4 vertex 217 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 219 14 4 vertex 219 18 4 vertex 217 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 219 18 4 vertex 215 18 4 vertex 217 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 215 18 4 vertex 215 14 4 vertex 217 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 205 9 4 vertex 209 9 4 vertex 207 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 209 9 4 vertex 209 13 4 vertex 207 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 209 13 4 vertex 205 13 4 vertex 207 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 205 13 4 vertex 205 9 4 vertex 207 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 215 9 4 vertex 219 9 4 vertex 217 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 219 9 4 vertex 219 13 4 vertex 217 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 219 13 4 vertex 215 13 4 vertex 217 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 215 13 4 vertex 215 9 4 vertex 217 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 205 4 4 vertex 209 4 4 vertex 207 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 209 4 4 vertex 209 8 4 vertex 207 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 209 8 4 vertex 205 8 4 vertex 207 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 205 8 4 vertex 205 4 4 vertex 207 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 210 4 4 vertex 214 4 4 vertex 212 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 214 4 4 vertex 214 8 4 vertex 212 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 214 8 4 vertex 210 8 4 vertex 212 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 210 8 4 vertex 210 4 4 vertex 212 6 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 215 4 4 vertex 219 4 4 vertex 217 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 219 4 4 vertex 219 8 4 vertex 217 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 219 8 4 vertex 215 8 4 vertex 217 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 215 8 4 vertex 215 4 4 vertex 217 6 5.5 endloop endfacet
facet normal 0 0 1 outer loop vertex 250 41 6 vertex 266 41 6 vertex 266 53 6 endloop endfacet
facet normal 0 0 1 outer loop vertex 250 41 6 vertex 266 53 6 vertex 250 53 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 266 41 6 vertex 250 41 6 vertex 250 41 4 endloop endfacet
facet normal 0 -1 0 outer loop vertex 266 41 6 vertex 250 41 4 vertex 266 41 4 endloop endfacet
facet normal 0 1 0 outer loop vertex 266 53 4 vertex 250 53 4 vertex 250 53 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 266 53 4 vertex 250 53 6 vertex 266 53 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 250 41 6 vertex 250 53 6 vertex 250 53 4 endloop endfacet
facet normal -1 0 0 outer loop vertex 250 41 6 vertex 250 53 4 vertex 250 41 4 endloop endfacet
facet normal 1 0 0 outer loop vertex 266 41 4 vertex 266 53 4 vertex 266 53 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 266 41 4 vertex 266 53 6 vertex 266 41 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 260 45 10 vertex 256 45 10 vertex 256 45 6 endloop endfacet
facet normal 0 -1 0 outer loop vertex 260 45 10 vertex 256 45 6 vertex 260 45 6 endloop endfacet
facet normal 0 1 0 outer loop vertex 260 48 6 vertex 256 48 6 vertex 256 48 10 endloop endfacet
facet normal 0 1 0 outer loop vertex 260 48 6 vertex 256 48 10 vertex 260 48 10 endloop endfacet
facet normal -1 0 0 outer loop vertex 256 45 10 vertex 256 48 10 vertex 256 48 6 endloop endfacet
facet normal -1 0 0 outer loop vertex 256 45 10 vertex 256 48 6 vertex 256 45 6 endloop endfacet
facet normal 1 0 0 outer loop vertex 260 45 6 vertex 260 48 6 vertex 260 48 10 endloop endfacet
facet normal 1 0 0 outer loop vertex 260 45 6 vertex 260 48 10 vertex 260 45 10 endloop endfacet
facet normal 0 0 1 outer loop vertex 245 45 32 vertex 271 45 32 vertex 271 48 32 endloop endfacet
facet normal 0 0 1 outer loop vertex 245 45 32 vertex 271 48 32 vertex 245 48 32 endloop endfacet
facet normal 0 0 -1 outer loop vertex 245 48 10 vertex 271 48 10 vertex 271 45 10 endloop endfacet
facet normal 0 0 -1 outer loop vertex 245 48 10 vertex 271 45 10 vertex 245 45 10 endloop endfacet
facet normal 0 -1 0 outer loop vertex 271 45 32 vertex 245 45 32 vertex 245 45 10 endloop endfacet
facet normal 0 -1 0 outer loop vertex 271 45 32 vertex 245 45 10 vertex 271 45 10 endloop endfacet
facet normal 0 1 0 outer loop vertex 271 48 10 vertex 245 48 10 vertex 245 48 32 endloop endfacet
facet normal 0 1 0 outer loop vertex 271 48 10 vertex 245 48 32 vertex 271 48 32 endloop endfacet
facet normal -1 0 0 outer loop vertex 245 45 32 vertex 245 48 32 vertex 245 48 10 endloop endfacet
facet normal -1 0 0 outer loop vertex 245 45 32 vertex 245 48 10 vertex 245 45 10 endloop endfacet
facet normal 1 0 0 outer loop vertex 271 45 10 vertex 271 48 10 vertex 271 48 32 endloop endfacet
facet normal 1 0 0 outer loop vertex 271 45 10 vertex 271 48 32 vertex 271 45 32 endloop endfacet
facet normal 0 0 1 outer loop vertex 247 44 30 vertex 269 44 30 vertex 269 45 30 endloop endfacet
facet normal 0 0 1 outer loop vertex 247 44 30 vertex 269 45 30 vertex 247 45 30 endloop endfacet
facet normal 0 0 -1 outer loop vertex 247 45 23 vertex 269 45 23 vertex 269 44 23 endloop endfacet
facet normal 0 0 -1 outer loop vertex 247 45 23 vertex 269 44 23 vertex 247 44 23 endloop endfacet
facet normal 0 -1 0 outer loop vertex 269 44 30 vertex 247 44 30 vertex 247 44 23 endloop endfacet
facet normal 0 -1 0 outer loop vertex 269 44 30 vertex 247 44 23 vertex 269 44 23 endloop endfacet
facet normal -1 0 0 outer loop vertex 247 44 30 vertex 247 45 30 vertex 247 45 23 endloop endfacet
facet normal -1 0 0 outer loop vertex 247 44 30 vertex 247 45 23 vertex 247 44 23 endloop endfacet
facet normal 1 0 0 outer loop vertex 269 44 23 vertex 269 45 23 vertex 269 45 30 endloop endfacet
facet normal 1 0 0 outer loop vertex 269 44 23 vertex 269 45 30 vertex 269 44 30 endloop endfacet
facet normal 0 0 1 outer loop vertex 247 44 21 vertex 269 44 21 vertex 269 45 21 endloop endfacet
facet normal 0 0 1 outer loop vertex 247 44 21 vertex 269 45 21 vertex 247 45 21 endloop endfacet
facet normal 0 0 -1 outer loop vertex 247 45 16 vertex 269 45 16 vertex 269 44 16 endloop endfacet
facet normal 0 0 -1 outer loop vertex 247 45 16 vertex 269 44 16 vertex 247 44 16 endloop endfacet
facet normal 0 -1 0 outer loop vertex 269 44 21 vertex 247 44 21 vertex 247 44 16 endloop endfacet
facet normal 0 -1 0 outer loop vertex 269 44 21 vertex 247 44 16 vertex 269 44 16 endloop endfacet
facet normal -1 0 0 outer loop vertex 247 44 21 vertex 247 45 21 vertex 247 45 16 endloop endfacet
facet normal -1 0 0 outer loop vertex 247 44 21 vertex 247 45 16 vertex 247 44 16 endloop endfacet
facet normal 1 0 0 outer loop vertex 269 44 16 vertex 269 45 16 vertex 269 45 21 endloop endfacet
facet normal 1 0 0 outer loop vertex 269 44 16 vertex 269 45 21 vertex 269 44 21 endloop endfacet
facet normal 0 0 1 outer loop vertex 247 44 14 vertex 258 44 14 vertex 258 45 14 endloop endfacet
facet normal 0 0 1 outer loop vertex 247 44 14 vertex 258 45 14 vertex 247 45 14 endloop endfacet
facet normal 0 0 -1 outer loop vertex 247 45 12 vertex 258 45 12 vertex 258 44 12 endloop endfacet
facet normal 0 0 -1 outer loop vertex 247 45 12 vertex 258 44 12 vertex 247 44 12 endloop endfacet
facet normal 0 -1 0 outer loop vertex 258 44 14 vertex 247 44 14 vertex 247 44 12 endloop endfacet
facet normal 0 -1 0 outer loop vertex 258 44 14 vertex 247 44 12 vertex 258 44 12 endloop endfacet
facet normal -1 0 0 outer loop vertex 247 44 14 vertex 247 45 14 vertex 247 45 12 endloop endfacet
facet normal -1 0 0 outer loop vertex 247 44 14 vertex 247 45 12 vertex 247 44 12 endloop endfacet
facet normal 1 0 0 outer loop vertex 258 44 12 vertex 258 45 12 vertex 258 45 14 endloop endfacet
facet normal 1 0 0 outer loop vertex 258 44 12 vertex 258 45 14 vertex 258 44 14 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 251 24 4 vertex 255 24 4 vertex 253 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 255 24 4 vertex 255 28 4 vertex 253 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 255 28 4 vertex 251 28 4 vertex 253 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 251 28 4 vertex 251 24 4 vertex 253 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 256 24 4 vertex 260 24 4 vertex 258 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 260 24 4 vertex 260 28 4 vertex 258 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 260 28 4 vertex 256 28 4 vertex 258 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 256 28 4 vertex 256 24 4 vertex 258 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 261 24 4 vertex 265 24 4 vertex 263 26 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 265 24 4 vertex 265 28 4 vertex 263 26 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 265 28 4 vertex 261 28 4 vertex 263 26 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 261 28 4 vertex 261 24 4 vertex 263 26 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 261 19 4 vertex 265 19 4 vertex 263 21 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 265 19 4 vertex 265 23 4 vertex 263 21 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 265 23 4 vertex 261 23 4 vertex 263 21 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 261 23 4 vertex 261 19 4 vertex 263 21 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 261 14 4 vertex 265 14 4 vertex 263 16 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 265 14 4 vertex 265 18 4 vertex 263 16 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 265 18 4 vertex 261 18 4 vertex 263 16 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 261 18 4 vertex 261 14 4 vertex 263 16 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 261 9 4 vertex 265 9 4 vertex 263 11 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 265 9 4 vertex 265 13 4 vertex 263 11 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 265 13 4 vertex 261 13 4 vertex 263 11 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 261 13 4 vertex 261 9 4 vertex 263 11 5.5 endloop endfacet
facet normal 0 -0.6 0.8 outer loop vertex 261 4 4 vertex 265 4 4 vertex 263 6 5.5 endloop endfacet
facet normal 0.6 0 0.8 outer loop vertex 265 4 4 vertex 265 8 4 vertex 263 6 5.5 endloop endfacet
facet normal 0 0.6 0.8 outer loop vertex 265 8 4 vertex 261 8 4 vertex 263 6 5.5 endloop endfacet
facet normal -0.6 0 0.8 outer loop vertex 261 8 4 vertex 261 4 4 vertex 263 6 5.5 endloop endfacet
endsolid rag
```

| | 모형에서 보이는 것 |
|---|---|
| 1 | **질문** — 세워 둔 카드. 앞면에 글줄이 두 줄 있습니다. |
| 2 | **갈래 나누기** — 세 갈래 길. 두 갈래는 짧게 끝납니다. 내 기록과 식단은 서버가 바로 답하기 때문입니다. |
| 3 | **낱말로 나누기** — 작은 타일 다섯 개. 질문의 낱말 `군대`, `휴학`과 더해진 비슷한말 `군입대`, `병역`, `군복무`입니다. |
| 4 | **조문 찾기** — 규정 보관함 세 개. 보관함은 학칙, 학사운영 규정, 장학금 규정이고, 안에 세워 둔 조각은 조문입니다. 다섯 조각이 앞으로 나와 있습니다. |
| 5 | **다섯 조각 고르기** — 받침 위에 옮겨 놓은 조각 다섯 개. 점수 차례대로 키가 낮아집니다. |
| 6 | **AI가 답 쓰기** — 다리 건너 섬에 놓인 상자. AI는 만든 사람의 컴퓨터에서 따로 돕니다. |
| 7 | **다듬어 보여 주기** — 세 칸이 도드라진 화면. 세 칸은 답, 근거 조문, 공식 원문 링크입니다. |

## 바로 쓰기

| 쓰는 기기 | 방법 |
|---|---|
| 컴퓨터, 휴대전화 | **<https://kumoh-campus.onrender.com>** 을 엽니다. 가입하지 않아도 됩니다. 「로그인 없이 둘러보기」를 누르세요. |
| 안드로이드 앱 | [설치 파일 받기](https://github.com/kumoh-aio/aio-app/releases/latest/download/aio-release.apk) ([어떤 버전인지 보기](https://github.com/kumoh-aio/aio-app/releases/latest)). 구글 플레이에는 아직 없어서 파일을 받아 직접 설치합니다. |
| 아이폰 | 설치하는 앱은 아직 없습니다. 사파리에서 위 주소를 열고, 공유 버튼에서 「홈 화면에 추가」를 누르면 아이콘으로 열 수 있습니다. |

친구에게 위 웹 주소를 카카오톡으로 보내면, 캠퍼스 사진과 짧은 소개가 담긴 카드가 함께 뜹니다.

## 이렇게 물어보세요

- 휴학은 몇 학기까지 할 수 있나요?
- 졸업하려면 몇 학점을 이수해야 하나요?
- 학사경고 기준은 무엇인가요?
- 장학금은 어떻게 구분하나요?
- 나 졸업할 수 있을까? (시연 계정으로 로그인한 뒤에)

답을 받은 뒤 「그럼 군대 가면요?」처럼 이어서 물어도 됩니다.
화면 언어를 영어, 중국어, 힌디어로 바꾸면 그 언어로 묻고 답을 받을 수 있습니다.

## 할 수 있는 일

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/features-dark.svg"><img src="docs/readme/features-light.svg" alt="아이오가 할 수 있는 일: 규정 질문, 질문 추천, 사진으로 묻기, 손글씨로 쓰기, 졸업 요건 진단, 내 학적 정보, 내 기록 물어보기, 과목 추천, 비교과 추천, 학사 일정, 캠퍼스 안내, 공지 지도, 식단" width="100%"></picture>
</p>

<details>
<summary><b>규정 질문</b></summary>

답과 근거 조문을 함께 보여 줍니다. 「졸업하려면 뭐 해야 돼?」, 「복수전공 몇 학점이야?」처럼 평소 말로 물어도 됩니다. 입학한 해나 신청한 학기에 따라 기준이 다르면, 누구부터 적용되는지도 알려 줍니다. 「D+ 받은 과목 재수강할 수 있어?」처럼 성적을 적어 물으면, 그 성적이 재수강 조건에 맞는지 견주어 답합니다. 「전필 F인데 꼭 다시 들어야 해?」처럼 꼭 해야 하는지도 물을 수 있습니다. 질문과 제목이 맞는 학교 공지가 있으면 답 아래에 세 건까지 알려 줍니다.

</details>

<details>
<summary><b>질문 추천</b></summary>

무엇을 물어야 할지 모르겠으면 질문 칸 옆의 「질문 추천」을 누르세요. 로그인한 학생의 기록을 보고 지금 물어볼 만한 질문을 골라 줍니다. 하나를 고르면 질문 칸에 적히고, 고쳐서 보낼 수 있습니다. 지금은 지어낸 학생으로 체험하고, 앱에는 아직 없습니다.

</details>

<details>
<summary><b>사진으로 묻기</b></summary>

안내문이나 현수막 사진 한 장을 올리면, 사진 속 글자를 읽어 행사나 장소, 규정을 찾아 줍니다.

</details>

<details>
<summary><b>손글씨로 쓰기</b></summary>

질문 칸 옆의 펜 버튼을 누르면 작은 창이 뜹니다. 마우스나 손가락으로 쓰고 잠깐 멈추면 AI가 글씨를 읽어 줍니다. 「넣기」를 누르면 질문 칸에 적히고, 고친 뒤 보내면 됩니다.

</details>

<details>
<summary><b>졸업 요건 진단</b></summary>

졸업까지 무엇이 얼마나 부족한지 막대로 보여 주고, 무엇으로 채우는지 알려 줍니다. 비교과가 부족하면 비교과 사이트로, 전공필수가 부족하면 학과 공지로 가는 버튼이 나옵니다. 지금은 지어낸 학생의 기록으로 체험하는 기능입니다.

</details>

<details>
<summary><b>내 학적 정보</b></summary>

로그인한 뒤 위쪽의 동그란 버튼을 누르면 열립니다. 졸업 요건을 육각형 그래프로 보여 주고, 학기별 성적과 학사경고도 보여 줍니다. 이것도 지어낸 학생으로 체험합니다.

</details>

<details>
<summary><b>내 기록 물어보기</b></summary>

로그인한 뒤 채팅에 「나 운영체제 들었어?」, 「진로상담 몇 번 남았어?」, 「기본전공 얼마나 남았어?」처럼 물으면 규정 대신 내 기록을 세어 답합니다. 「2학년 2학기가 1학기보다 떨어졌어?」처럼 하나만 콕 집어 물으면 첫 문장에서 그것부터 말합니다. 「비교과 다 채웠는지, 지도교수 상담 다 받았는지, 졸업 요건 채웠는지 알려줘」처럼 한 번에 여러 가지를 물으면 물은 차례대로 모두 답합니다. 과목 이름은 컴퓨터공학전공 과목만 알아듣습니다. 말을 길게 하거나, 돌려서 묻거나, 여러 가지를 물으면 AI가 「무엇을 물었는지」만 골라 나누고, 답은 서버가 기록을 세어 씁니다. 그래서 기록은 AI로 나가지 않습니다.

</details>

<details>
<summary><b>과목 추천</b></summary>

로그인한 뒤 채팅에 「나 뭐 잘해?」라고 물으면, 성적이 좋은 분야와 낮은 분야를 세어 알려 줍니다. 이어서 들을 과목은 다음 학기에 들을 것과 그 뒤에 들을 것으로 나누어 권합니다. 「백엔드 개발자 하고 싶은데 뭐 들어야 해?」, 「이론이랑 실습 중에 뭘 더 잘했어?」처럼 물어도 됩니다. 분야는 학교가 아니라 우리 팀이 나누었고, 컴퓨터공학전공 과목만 셉니다. 지금은 지어낸 학생으로 체험합니다.

</details>

<details>
<summary><b>비교과 추천</b></summary>

비교과 점수가 얼마나 모자란지 보여 줍니다. 진로 탐색, 심리 안정 같은 목적과 반도체, 자동차, 로보틱스, 비전 같은 분야를 고르면 맞는 학교 공지와 담당 부서, 학과 누리집을 보여 줍니다.

</details>

<details>
<summary><b>학사 일정</b></summary>

수강신청, 휴학·복학 신청, 졸업유예 신청, 계절수업, 등록금 납부, 개강, 기말시험 같은 학교 일정을 달력으로 보여 줍니다.

</details>

<details>
<summary><b>캠퍼스 안내</b></summary>

학생식당, 의료지원실, 복사실 같은 학교 안 장소가 어디인지 알려 줍니다.

</details>

<details>
<summary><b>공지 지도</b></summary>

첫 화면을 아래로 내리면 학교를 입체로 그린 지도가 있습니다. 끌면 돌아가고, 마우스 휠을 굴리거나 두 손가락으로 벌리면 커집니다. 건물을 누르면 그 건물에 있는 부서가 올린 공지가 나옵니다. 가장 새 공지가 올라온 건물 세 곳은 빛납니다. 한 번 열어 본 공지는 제목이 보라색으로 바뀝니다. 다시 볼 공지는 별을 눌러 모아 둡니다.

</details>

<details>
<summary><b>식단</b></summary>

채팅에 「오늘 학식 뭐야?」, 「내일 기숙사 저녁은?」처럼 물으면 알려 줍니다. 지도에서 학생회관을 누르면 학생식당, 생활관을 누르면 기숙사 식당의 식단이 나옵니다.

</details>

앱에는 사진으로 묻기, 공지 지도, 내 학적 정보, 비교과 갈래 고르기, 힌디어가 없습니다. 이런 기능은 휴대전화에서도 웹 주소로 쓰세요. 식단은 앱에서도 채팅으로 물으면 됩니다.
웹 첫 화면의 왼쪽 위에 있는 학사모 버튼을 누르면 사용법을 한 곳씩 알려 줍니다.
졸업 요건 진단처럼 화면을 여는 카드는 누르면 그 자리에서 커지고, 「뒤로」를 누르면 다시 카드로 줄어듭니다. 움직임이 불편하면 컴퓨터나 휴대전화의 설정에서 「동작 줄이기」를 켜세요. 그러면 움직이지 않고 바로 바뀝니다.

## 캠퍼스

공지 지도에 그린 건물과 시설 가운데 이름이 있는 33곳을 실제 지도 위에 그렸습니다. 도형을 누르면 이름이 나옵니다.

```geojson
{"type":"FeatureCollection","features":[
{"type":"Feature","properties":{"이름":"벤처창업관"},"geometry":{"type":"Polygon","coordinates":[[[128.392957,36.142541],[128.393239,36.142710],[128.392831,36.143178],[128.392884,36.143292],[128.392711,36.143345],[128.392628,36.143176],[128.392671,36.143085],[128.392975,36.142743],[128.392849,36.142670],[128.392957,36.142541]]]}},
{"type":"Feature","properties":{"이름":"테크노관"},"geometry":{"type":"Polygon","coordinates":[[[128.394110,36.146191],[128.394374,36.146235],[128.394747,36.146299],[128.394727,36.146352],[128.394796,36.146364],[128.394773,36.146459],[128.394460,36.146423],[128.394431,36.146582],[128.394734,36.146630],[128.394724,36.146672],[128.394815,36.146691],[128.394784,36.146806],[128.394329,36.146724],[128.394286,36.146879],[128.394646,36.146952],[128.394642,36.146994],[128.394705,36.147008],[128.394677,36.147118],[128.394128,36.147017],[128.394152,36.146936],[128.394125,36.146931],[128.394151,36.146834],[128.394008,36.146810],[128.393987,36.146884],[128.393850,36.146861],[128.393879,36.146747],[128.393786,36.146731],[128.393799,36.146681],[128.393737,36.146669],[128.393856,36.146231],[128.394027,36.146283],[128.394034,36.146242],[128.394075,36.146189],[128.394110,36.146191]]]}},
{"type":"Feature","properties":{"이름":"도서관"},"geometry":{"type":"Polygon","coordinates":[[[128.393536,36.145541],[128.394464,36.145708],[128.394362,36.146077],[128.393433,36.145910],[128.393536,36.145541]]]}},
{"type":"Feature","properties":{"이름":"학생회관"},"geometry":{"type":"Polygon","coordinates":[[[128.394026,36.144875],[128.394402,36.144938],[128.394387,36.144999],[128.394302,36.144984],[128.394261,36.145140],[128.394470,36.145175],[128.394507,36.145309],[128.394142,36.145248],[128.394153,36.145205],[128.394053,36.145188],[128.394110,36.144971],[128.394006,36.144953],[128.394026,36.144875]]]}},
{"type":"Feature","properties":{"이름":"글로벌관"},"geometry":{"type":"Polygon","coordinates":[[[128.391860,36.146387],[128.392733,36.146581],[128.392691,36.146732],[128.392007,36.146598],[128.391939,36.146805],[128.392687,36.146974],[128.392561,36.147468],[128.392247,36.147402],[128.391661,36.147450],[128.391637,36.147279],[128.392217,36.147241],[128.392227,36.147282],[128.392268,36.147273],[128.392316,36.147090],[128.391680,36.146949],[128.391860,36.146387]]]}},
{"type":"Feature","properties":{"이름":"디지털관"},"geometry":{"type":"Polygon","coordinates":[[[128.392245,36.145403],[128.392952,36.145538],[128.392930,36.145609],[128.393057,36.145633],[128.392941,36.146026],[128.392986,36.146034],[128.392924,36.146247],[128.392026,36.146075],[128.392068,36.145932],[128.392678,36.146048],[128.392798,36.145637],[128.392709,36.145620],[128.392696,36.145665],[128.392197,36.145569],[128.392245,36.145403]]]}},
{"type":"Feature","properties":{"이름":"본관"},"geometry":{"type":"Polygon","coordinates":[[[128.392711,36.143994],[128.393244,36.144107],[128.393083,36.144603],[128.392865,36.144557],[128.392964,36.144252],[128.392649,36.144185],[128.392711,36.143994]]]}},
{"type":"Feature","properties":{"이름":"야외음악당"},"geometry":{"type":"Polygon","coordinates":[[[128.395966,36.142505],[128.395987,36.142498],[128.396041,36.142377],[128.396154,36.142305],[128.396383,36.142202],[128.396581,36.142374],[128.396602,36.142499],[128.396542,36.142624],[128.396413,36.142725],[128.396281,36.142766],[128.396106,36.142757],[128.396010,36.142711],[128.395929,36.142546],[128.395927,36.142516],[128.395966,36.142505]]]}},
{"type":"Feature","properties":{"이름":"체육관"},"geometry":{"type":"Polygon","coordinates":[[[128.387803,36.144920],[128.388437,36.144474],[128.388699,36.144717],[128.388207,36.145063],[128.388196,36.145052],[128.387962,36.145218],[128.387787,36.145055],[128.387879,36.144990],[128.387803,36.144920]]]}},
{"type":"Feature","properties":{"이름":"학군단"},"geometry":{"type":"Polygon","coordinates":[[[128.388734,36.144424],[128.388990,36.144234],[128.389130,36.144358],[128.388874,36.144548],[128.388734,36.144424]]]}},
{"type":"Feature","properties":{"이름":"골프장"},"geometry":{"type":"Polygon","coordinates":[[[128.389205,36.143916],[128.389269,36.143860],[128.389217,36.143817],[128.389434,36.143688],[128.389448,36.143699],[128.389515,36.143660],[128.389555,36.143696],[128.389648,36.143659],[128.390440,36.144530],[128.390033,36.144804],[128.389125,36.144014],[128.389154,36.143977],[128.389205,36.143916]]]}},
{"type":"Feature","properties":{"이름":"사열대"},"geometry":{"type":"Polygon","coordinates":[[[128.387956,36.145609],[128.388020,36.145563],[128.388215,36.145766],[128.388150,36.145810],[128.387956,36.145609]]]}},
{"type":"Feature","properties":{"이름":"좌석"},"geometry":{"type":"Polygon","coordinates":[[[128.387409,36.145233],[128.387441,36.145199],[128.387506,36.145182],[128.387583,36.145199],[128.387716,36.145264],[128.388016,36.145559],[128.387951,36.145604],[128.387840,36.145493],[128.387740,36.145397],[128.387676,36.145343],[128.387605,36.145302],[128.387567,36.145291],[128.387435,36.145254],[128.387409,36.145233]]]}},
{"type":"Feature","properties":{"이름":"좌석"},"geometry":{"type":"Polygon","coordinates":[[[128.388156,36.145816],[128.388223,36.145773],[128.388338,36.145891],[128.388435,36.145988],[128.388517,36.146093],[128.388557,36.146177],[128.388577,36.146265],[128.388579,36.146340],[128.388503,36.146348],[128.388496,36.146256],[128.388460,36.146154],[128.388379,36.146040],[128.388282,36.145934],[128.388156,36.145816]]]}},
{"type":"Feature","properties":{"이름":"생활관"},"geometry":{"type":"Polygon","coordinates":[[[128.390727,36.147170],[128.390870,36.147127],[128.390927,36.147110],[128.390966,36.147108],[128.391006,36.147118],[128.391040,36.147143],[128.391072,36.147174],[128.391110,36.147237],[128.391119,36.147273],[128.391125,36.147306],[128.391118,36.147358],[128.391095,36.147393],[128.391060,36.147412],[128.391019,36.147413],[128.390978,36.147401],[128.390941,36.147382],[128.390910,36.147352],[128.390888,36.147319],[128.390789,36.147341],[128.390727,36.147170]]]}},
{"type":"Feature","properties":{"이름":"푸름관 4동"},"geometry":{"type":"Polygon","coordinates":[[[128.390799,36.147543],[128.390970,36.147505],[128.391054,36.147712],[128.390968,36.147733],[128.390999,36.147801],[128.390648,36.147874],[128.390513,36.147869],[128.390473,36.147842],[128.390442,36.147752],[128.390589,36.147716],[128.390622,36.147800],[128.390712,36.147780],[128.390882,36.147741],[128.390799,36.147543]]]}},
{"type":"Feature","properties":{"이름":"푸름관 1동"},"geometry":{"type":"Polygon","coordinates":[[[128.390910,36.146725],[128.391031,36.146761],[128.391087,36.146797],[128.391146,36.146831],[128.391178,36.146874],[128.391206,36.146920],[128.391219,36.146978],[128.391227,36.147031],[128.391216,36.147086],[128.391208,36.147116],[128.391116,36.147096],[128.391122,36.147062],[128.391126,36.147030],[128.391126,36.146998],[128.391122,36.146973],[128.391106,36.146936],[128.391041,36.146873],[128.391013,36.146848],[128.390959,36.146816],[128.390907,36.146797],[128.390890,36.146793],[128.390910,36.146725]]]}},
{"type":"Feature","properties":{"이름":"푸름관 2동"},"geometry":{"type":"Polygon","coordinates":[[[128.390499,36.146739],[128.390751,36.146682],[128.390771,36.146730],[128.390734,36.146739],[128.390743,36.146764],[128.390561,36.146811],[128.390632,36.146984],[128.390601,36.146993],[128.390614,36.147023],[128.390669,36.147150],[128.390629,36.147161],[128.390640,36.147184],[128.390544,36.147209],[128.390479,36.147030],[128.390518,36.147013],[128.390441,36.146825],[128.390484,36.146808],[128.390457,36.146749],[128.390499,36.146739]]]}},
{"type":"Feature","properties":{"이름":"푸름관 3동"},"geometry":{"type":"Polygon","coordinates":[[[128.390602,36.147437],[128.390453,36.147470],[128.390485,36.147534],[128.390526,36.147668],[128.390376,36.147702],[128.390289,36.147470],[128.390374,36.147450],[128.390354,36.147391],[128.390463,36.147367],[128.390566,36.147345],[128.390602,36.147437]]]}},
{"type":"Feature","properties":{"이름":"오름관 1동"},"geometry":{"type":"Polygon","coordinates":[[[128.389516,36.147270],[128.389542,36.147336],[128.389840,36.147261],[128.389892,36.147387],[128.389601,36.147469],[128.389640,36.147563],[128.389710,36.147708],[128.389552,36.147751],[128.389416,36.147471],[128.389486,36.147451],[128.389451,36.147367],[128.389390,36.147384],[128.389385,36.147375],[128.389324,36.147390],[128.389349,36.147453],[128.389224,36.147490],[128.389169,36.147361],[128.389343,36.147307],[128.389347,36.147317],[128.389516,36.147270]]]}},
{"type":"Feature","properties":{"이름":"공동실험실습관"},"geometry":{"type":"Polygon","coordinates":[[[128.394191,36.147601],[128.394986,36.147529],[128.395119,36.147572],[128.395105,36.147536],[128.395352,36.147519],[128.395355,36.147565],[128.395371,36.147771],[128.395154,36.147781],[128.395146,36.147709],[128.394210,36.147780],[128.394191,36.147601]]]}},
{"type":"Feature","properties":{"이름":"두레관"},"geometry":{"type":"Polygon","coordinates":[[[128.395773,36.147351],[128.395827,36.147195],[128.396225,36.147287],[128.396171,36.147442],[128.395773,36.147351]]]}},
{"type":"Feature","properties":{"이름":"쓰레기집하장"},"geometry":{"type":"Polygon","coordinates":[[[128.396364,36.147341],[128.396695,36.147411],[128.396655,36.147537],[128.396323,36.147467],[128.396364,36.147341]]]}},
{"type":"Feature","properties":{"이름":"풍동실험장"},"geometry":{"type":"Polygon","coordinates":[[[128.394765,36.145091],[128.394817,36.145019],[128.395135,36.145155],[128.395087,36.145228],[128.394765,36.145091]]]}},
{"type":"Feature","properties":{"이름":"경비실"},"geometry":{"type":"Polygon","coordinates":[[[128.395483,36.141577],[128.395543,36.141507],[128.395538,36.141495],[128.395542,36.141480],[128.395555,36.141469],[128.395571,36.141464],[128.395590,36.141467],[128.395604,36.141473],[128.395612,36.141482],[128.395617,36.141493],[128.395647,36.141510],[128.395552,36.141616],[128.395483,36.141577]]]}},
{"type":"Feature","properties":{"이름":"정문"},"geometry":{"type":"Polygon","coordinates":[[[128.395189,36.141368],[128.395222,36.141330],[128.395464,36.141470],[128.395431,36.141508],[128.395189,36.141368]]]}},
{"type":"Feature","properties":{"이름":"오름관 2동"},"geometry":{"type":"Polygon","coordinates":[[[128.389658,36.146628],[128.389908,36.146562],[128.389939,36.146637],[128.390009,36.146618],[128.390037,36.146687],[128.390157,36.146983],[128.389977,36.147031],[128.389865,36.146755],[128.389855,36.146730],[128.389744,36.146759],[128.389714,36.146767],[128.389658,36.146628]]]}},
{"type":"Feature","properties":{"이름":"오름관 3동"},"geometry":{"type":"Polygon","coordinates":[[[128.389098,36.146727],[128.389414,36.146633],[128.389462,36.146738],[128.389153,36.146821],[128.389097,36.147032],[128.388953,36.147017],[128.389000,36.146812],[128.389018,36.146786],[128.389032,36.146773],[128.389047,36.146757],[128.389066,36.146744],[128.389079,36.146734],[128.389098,36.146727]]]}},
{"type":"Feature","properties":{"이름":"청운대"},"geometry":{"type":"Polygon","coordinates":[[[128.392101,36.148366],[128.392281,36.148266],[128.392524,36.148550],[128.392352,36.148647],[128.392101,36.148366]]]}},
{"type":"Feature","properties":{"이름":"국제교육관"},"geometry":{"type":"Polygon","coordinates":[[[128.393079,36.149156],[128.392885,36.149170],[128.392863,36.148976],[128.392608,36.148995],[128.392601,36.148944],[128.392424,36.148957],[128.392413,36.148856],[128.393041,36.148810],[128.393079,36.149156]]]}},
{"type":"Feature","properties":{"이름":"에디슨관"},"geometry":{"type":"Polygon","coordinates":[[[128.394115,36.149192],[128.394076,36.148723],[128.394226,36.148712],[128.394241,36.149015],[128.394241,36.149027],[128.394701,36.149002],[128.394702,36.149167],[128.394115,36.149192]]]}},
{"type":"Feature","properties":{"이름":"산학협력관"},"geometry":{"type":"Polygon","coordinates":[[[128.393841,36.148634],[128.393306,36.148664],[128.393468,36.148984],[128.393381,36.148982],[128.393017,36.148598],[128.393010,36.148560],[128.393032,36.148513],[128.393065,36.148476],[128.393837,36.148442],[128.393841,36.148634]]]}},
{"type":"Feature","properties":{"이름":"Kit 라운지"},"geometry":{"type":"Polygon","coordinates":[[[128.394340,36.143161],[128.394333,36.143179],[128.394315,36.143191],[128.394293,36.143196],[128.394271,36.143190],[128.394254,36.143177],[128.394249,36.143158],[128.394255,36.143140],[128.394273,36.143126],[128.394296,36.143123],[128.394319,36.143128],[128.394334,36.143142],[128.394340,36.143161]]]}}
]}
```

건물 윤곽은 [OpenStreetMap](https://www.openstreetmap.org/copyright)에 여러 사람이 올린 지도 자료입니다(© OpenStreetMap contributors). 출처를 밝히면 누구나 쓸 수 있고, 고친 자료를 나눌 때는 같은 조건으로 나눠야 하는 ODbL(Open Database License, 공개 데이터베이스 이용 허락) 조건을 따릅니다.

## 알아 두세요

<details>
<summary><b>찾아보는 규정은 세 가지입니다.</b></summary>

학칙, 학사운영 규정, 장학금 규정입니다. 맞는 조문을 찾지 못하면 찾지 못했다고 알려 줍니다.

</details>

<details>
<summary><b>계절학기와 대학원의 규칙은 그 말을 넣어 물어보세요.</b></summary>

「계절학기 수강 취소는 언제까지야?」처럼 물으면 됩니다. 그 말이 없으면 보통 학기의 학부생 규칙을 먼저 찾습니다.
대학원의 전공을 물을 때는 들어가려는 것인지 이미 다니고 있는지도 적어 주세요. 두 경우의 규칙이 다릅니다. 「비전공자도 석사에 지원할 수 있어?」, 「석사 2학기인데 전공을 바꿀 수 있어?」처럼 물으면 됩니다.
답 아래의 근거 조문에는 규정의 어느 장, 어느 절에 있는 글인지도 적혀 있으니 함께 보세요.

</details>

<details>
<summary><b>계절학기로 졸업할 수 있는지 물을 때는 몇 학기째인지, 몇 학점이 모자란지도 적어 주세요.</b></summary>

「7학기째인데 계절학기로 3학점 채우면 졸업돼?」처럼 물으면 됩니다. 「지금 122학점인데」처럼 딴 학점만 적으면 AI가 모자란 학점을 세지 못할 때가 있습니다. 학점을 다 채워도 등록한 학기가 모자라면 졸업하지 못하고, 휴학 중에 들은 학생은 복학해서 한 학기를 더 다녀야 해서 답이 달라집니다.

</details>

<details>
<summary><b>학교가 규정을 고쳐도 사이트는 조금 늦게 바뀝니다.</b></summary>

규정 글을 사람이 바꿔 넣기 때문입니다. 답 아래의 근거 조문에 적힌 시행일을 확인하세요.

</details>

<details>
<summary><b>규정이 정하지 않은 일은 짐작하지 않게 했습니다.</b></summary>

휴학 연장처럼 위원회가 사정을 보고 정하는 일을 물으면, 된다거나 안 된다고 하지 않고 규정에 적힌 조건을 알려 줍니다. 정하는 곳이 규정에 적혀 있으면 그곳도 알려 줍니다. 가끔은 아직 잘라 말할 때가 있으니, 결과는 담당 부서에 물어보세요.

</details>

<details>
<summary><b>입학한 해에 따라 기준이 다른 것이 있습니다.</b></summary>

졸업에 필요한 비교과 마일리지는 2025학년도 입학자부터 1,000점입니다. 질문에 「24학번인데」처럼 입학한 해를 함께 적으면 그에 맞춰 답합니다. 누구부터인지는 규정 맨 뒤의 「부칙」에 있고, 만든 사람이 여섯 가지를 골라 적어 두었습니다. 여기에 없는 것은 담당 부서에 확인하세요.

</details>

<details>
<summary><b>재수강을 물을 때는 성적을 등급으로 적고, 짧게 물어 주세요.</b></summary>

「D+인데 재수강 돼?」처럼 적으면 됩니다. 다른 이야기를 길게 섞으면 성적을 견주지 못하고 답할 때가 있습니다. 「평점 2.3」이나 「79점」 같은 숫자도 견주지 않습니다. 대학원 과목이나 다른 학교에서 받은 성적의 재수강은 이 규정에 없으니 담당 부서에 물어보세요.

</details>

<details>
<summary><b>AI는 틀릴 수 있습니다.</b></summary>

중요한 일은 답 아래의 근거 조문과 「공식 원문 보기」를 읽어 보고, 담당 부서에 확인하세요.

</details>

<details>
<summary><b>AI가 쉴 때가 있습니다.</b></summary>

AI 프로그램은 만든 사람의 컴퓨터에서 돌아갑니다. 그 컴퓨터가 꺼져 있으면 AI가 쓴 답 대신 찾은 조문을 그대로 보여 줍니다. 손글씨도 그동안은 읽지 못합니다.

</details>

<details>
<summary><b>흘려 쓴 글씨는 잘못 읽을 수 있습니다.</b></summary>

손글씨 창 아래에 AI가 읽은 글이 나옵니다. 「넣기」를 누르기 전에 확인하세요. 또박또박, 조금 크게 쓰면 잘 읽습니다.

</details>

<details>
<summary><b>학교의 학적 시스템과 이어져 있지 않습니다.</b></summary>

졸업 요건 진단과 성적에 나오는 학생은 모두 지어낸 사람입니다. 과목 이름은 학교 교육과정에 있는 것이지만, 성적은 지어냈습니다. 실제 학번, 이름, 비밀번호는 넣지 마세요.

</details>

<details>
<summary><b>지난 대화, 별을 누른 공지, 열어 본 공지, 고른 비교과 갈래는 쓰고 있는 브라우저에만 남습니다.</b></summary>

서버는 질문, 답, 사진, 손글씨를 저장하지 않습니다. 질문과 손글씨 그림은 AI가 돌아가는 컴퓨터로 보냅니다. 그 컴퓨터의 AI 프로그램은 작동 기록에 질문과 읽은 글을 남깁니다. 다만 「나 졸업할 수 있을까?」처럼 자기 기록을 묻는 질문은 서버가 직접 답하고, 그 기록을 AI에게 보내지 않습니다.

</details>

<details>
<summary><b>비교과 프로그램은 이름을 하나씩 추천하지 못합니다.</b></summary>

학교 비교과 시스템(BISKIT)과 이어져 있지 않기 때문입니다. 대신 점수와 관련 공지, BISKIT으로 가는 버튼을 보여 줍니다.

</details>

<details>
<summary><b>학사 일정은 2027학년도 1학기까지만 있습니다.</b></summary>

학교 홈페이지의 학사일정 목록을 2027년 1월 2일에 보고 옮긴 45건(2026년 12월 22일 겨울방학 시작부터 2027년 6월 21일 여름방학 시작까지)입니다. 학교 목록에서 날짜가 같은 일정은 「휴학·복학 신청 (1차)」처럼 한 건으로 묶었습니다. 학교가 날짜를 바꾸면 사람이 다시 옮겨야 합니다. 2학기 일정은 학교가 아직 다 올리지 않아 넣지 않았습니다.

</details>

<details>
<summary><b>다른 언어로 바꿔도 한국어로 남는 글이 있습니다.</b></summary>

규정 조문과 학교 공지 제목은 학교가 쓴 한국어 그대로 보여 줍니다.

</details>

<details>
<summary><b>힌디어는 AI가 옮긴 글입니다.</b></summary>

힌디어를 쓰는 사람이 아직 읽고 확인하지 않았습니다. 과목 이름은 학교의 영어 이름으로 나옵니다.

</details>

<details>
<summary><b>식단은 이번 주와 다음 주 것만 나옵니다.</b></summary>

만든 사람의 컴퓨터가 학교 식단 페이지를 세 시간마다 읽어 올립니다. 그 컴퓨터가 하루 넘게 꺼져 있으면 언제 읽은 식단인지 알려 줍니다. 음식 이름은 학교가 쓴 한국어 그대로입니다.

</details>

아이오는 AI의 이름입니다. 화면에 나오는 테크모는 학교의 삼족오 캐릭터이고, AI의 이름이 아닙니다.

---

## 만드는 사람을 위한 안내

여기부터는 코드를 고치거나 직접 실행해 볼 분을 위한 내용입니다.

### 답이 나오는 순서

도서관 사서가 책에서 맞는 쪽을 먼저 펼친 다음, 그 쪽을 보며 설명해 주는 것과 같습니다.

```
웹 화면 · 앱  →  서버  →  규정에서 조문 찾기  →  AI가 조문을 보고 답 쓰기  →  답 + 근거 조문
```

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 260, "rankSpacing": 38}}}%%
flowchart TD
  Q(["1 질문<br/>평소 말로 묻기"]) --> K{{"2 갈래 나누기<br/>무엇을 물었나?"}}
  K -->|"내 기록"| REC["학점과 성적을<br/>서버가 직접 세기"]
  K -->|"식단"| MENU["읽어 둔 식단을<br/>그대로 옮기기"]
  REC --> B(["AI에게 맡기지 않고<br/>서버가 바로 답하기"])
  MENU --> B
  K -->|"학교 규정"| T["3 낱말로 나누기<br/>비슷한말 더하기"]
  T --> S["4 조문 찾기<br/>점수 매기기 (BM25)"]
  S --> P["5 다섯 조각 고르기<br/>모두 3,000자까지"]
  P -->|"답하는 규칙 + 조문 + 질문"| AI["6 AI가 답 쓰기<br/>조문에 적힌 내용으로만"]
  AI --> C["7 다듬어 보여 주기<br/>답을 짧게 다듬기"]
  C --> A(["답 + 근거 조문<br/>+ 공식 원문 링크"])
  P -.->|"AI가 쉴 때"| R(["찾은 조문을<br/>그대로 보여 주기"])
```

1. 서버가 규정 조문 가운데 질문과 낱말이 많이 겹치는 것을 찾습니다. 낱말이 겹치는 정도로 순위를 매기는 이 방식의 이름은 BM25입니다.
   학생은 규정에 없는 말로 묻곤 합니다. 그래서 「몇 년까지 학교 다닐 수 있어?」처럼 학생이 할 법한 말을 조문마다 적어 두고 함께 봅니다. 이 말은 찾는 데만 쓰고 화면에는 보이지 않습니다.
   「학교 그만두려면 뭘 내야 해?」처럼 풀어 쓴 질문은 규정의 낱말인 「자퇴」로도 찾고, 「휴학신청언제까지돼?」처럼 붙여 쓴 질문은 낱말을 띄어서 찾습니다.
   영어, 중국어, 힌디어 질문은 AI가 먼저 한국어로 옮깁니다.
2. 질문의 핵심 낱말이 들어 있는 조문만 다섯 개까지 남깁니다.
3. AI에게 질문과 그 조문을 함께 보내고, 조문에 있는 내용으로만 답하라고 지시합니다. 조문이 정하지 않은 것은 짐작하지 말고 적혀 있지 않다고 쓰게 합니다. 누구부터 적용되는지 적어 둔 쪽지가 있으면 그 조문에 붙여 보냅니다. 성적 등급을 적고 재수강을 물었으면, 그 등급이 재수강 조건에 드는지 서버가 먼저 견주어 함께 알려 줍니다. 등록금을 물으면서 몇 학기째인지 말했으면 그 학기에 맞는 규칙만 보냅니다.
4. 화면에 답과 조문을 함께 보여 줍니다. 이 근거 조문은 AI가 쓴 글이 아니라 규정에서 찾은 글 그대로입니다.

로그인한 학생이 자기 기록을 물으면 다릅니다. 서버가 학점과 성적을 세어 직접 답합니다. 말이 길거나, 여러 가지를 한꺼번에 묻거나, 과목 추천을 묻거나, 서버가 알아듣지 못한 말이면 AI가 무엇을 물었는지만 골라 줍니다. 이때도 AI에게는 질문만 보내고 학생의 기록은 보내지 않습니다.

맞는 조문이 없으면 AI는 규정 내용을 답하지 않고, 어떻게 다시 물으면 좋을지 안내합니다.
다만 AI가 쓴 문장이 조문과 맞는지 서버가 다시 대조하지는 않습니다. 그래서 근거 조문을 늘 함께 보여 줍니다.

<details>
<summary><b>규정 질문 한 번이 오가는 차례</b></summary>

```mermaid
%%{init: {"sequence": {"actorMargin": 24, "width": 120}}}%%
sequenceDiagram
  actor U as 학생
  participant W as 웹 화면
  participant S as 서버<br/>FastAPI
  participant R as 규정 검색<br/>BM25
  participant A as AI 모델<br/>LM Studio
  U->>W: 「군대 가면 휴학은<br/>어떻게 해요?」
  W->>S: 질문, 답변 모드,<br/>화면 언어
  W->>S: 제목이 질문과 맞는 공지 찾기<br/>(답을 기다리는 동안 따로)
  S-->>W: 관련 공지 최대 세 건
  Note over S: 무엇을 물었는지 가른다<br/>→ 학교 규정
  opt 외국어 화면이거나 이어 묻는 질문일 때
    S->>A: 질문을 한국어로 온전하게 적어 줘
    A-->>S: 다시 적은 질문
  end
  S->>R: 낱말과 비슷한말로<br/>조문 찾기
  R-->>S: 점수가 높은 조문<br/>최대 다섯 조각
  S->>A: 답하는 규칙 + 조문 + 질문
  loop AI가 글을 쓰는 동안
    A-->>S: 쓴 만큼 조금씩
    S-->>W: 바로 이어서 보냄<br/>(SSE)
  end
  S->>S: 답을 짧게 다듬음
  S-->>W: 마무리한 답과<br/>근거 조문
  W-->>U: 답, 근거 조문,<br/>공식 원문 링크, 관련 공지
  Note over S,A: AI가 쉴 때는 찾은 조문을 그대로 보여 준다
```

</details>

### 구조

웹 화면과 앱은 같은 서버에 묻습니다. AI 모델은 만든 사람의 컴퓨터에서 LM Studio(내 컴퓨터에서 AI를 돌리는 프로그램)로 돕니다.
학교 공지 제목과 식단은 같은 컴퓨터의 파이썬 프로그램이 학교 누리집의 글자만 읽어 GitHub의 `notice-data` 브랜치에 올리고, 서버가 그것을 받습니다.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 260}}}%%
flowchart TD
  subgraph USER["쓰는 사람"]
    WEB["웹 브라우저<br/>컴퓨터 · 휴대전화"]
    APP["안드로이드 앱"]
  end
  subgraph SERVER["서버 (Render)"]
    API["FastAPI 서버<br/>모든 요청을 받는 곳"]
    RULE["규정 검색<br/>BM25"]
    REC["졸업 요건 · 과목 추천<br/>정해 둔 규칙"]
    PHOTO["사진 읽기<br/>글자 · QR"]
    FEED["공지 · 식단<br/>보여 주기"]
  end
  subgraph PC["만든 사람의 컴퓨터 (한국)"]
    AI["AI 모델<br/>LM Studio로 실행"]
    COL["수집 프로그램<br/>파이썬"]
  end
  GH[("GitHub<br/>notice-data 브랜치")]
  SCHOOL["학교 누리집<br/>공지 제목 · 식단"]

  WEB -->|"질문 · 사진 · 손글씨"| API
  APP -->|"질문 · 손글씨"| API
  API --> RULE
  API --> REC
  API --> PHOTO
  API --> FEED
  API <-->|"조문과 질문 · 답"| AI
  SCHOOL -->|"글자만 읽기"| COL
  COL -->|"올리기"| GH
  GH -->|"받기"| FEED
```

### 만든 기술

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/stack-dark.svg"><img src="docs/readme/stack-light.svg" alt="아이오를 만든 기술: 화면은 HTML · CSS · 자바스크립트, 서버는 Python · FastAPI, 검색은 BM25, AI는 LM Studio, 수집은 파이썬 프로그램, 올리기는 Render · GitHub" width="100%"></picture>
</p>

### 폴더

| 폴더 | 들어 있는 것 |
|---|---|
| [`api/`](api/README.md) | 서버와 웹 화면. 화면 파일은 `api/app/chat_web/`에 있습니다. 답이 나오는 일곱 걸음을 입체 모형으로 보여 주는 화면(`/how`)의 파일도 여기에 있습니다. |
| [`core/`](core/README.md) | 규정을 조문으로 나누고, 질문에 맞는 조문을 찾는 코드 |
| [`web/`](web/README.md) | 화면을 어떻게 만들었는지 적은 문서. 화면 코드는 여기에 없습니다. |
| [`docs/`](docs) | 데이터 규칙, 글쓰기 규칙, 처음 설계할 때 쓴 글. 이 글에 넣은 그림은 `docs/readme/`에 있습니다. |
| [`render.yaml`](render.yaml) | 인터넷에 올리는 설정 |

앱 코드는 다른 저장소 [kumoh-aio/aio-app](https://github.com/kumoh-aio/aio-app)에 있습니다. 앱은 화면만 맡고, 답은 이 저장소의 서버에서 받습니다.

서버는 파이썬으로 만들었고, 웹 서버를 만드는 도구인 FastAPI를 씁니다.
화면은 React 같은 화면 제작 도구 없이 웹의 기본 언어(HTML, CSS, 자바스크립트)만으로 만들었습니다.

### 내 컴퓨터에서 실행하기

파이썬 3.12를 준비합니다. 운영 서버는 3.12.7을 씁니다.

```powershell
git clone https://github.com/namelesspark/kumoh-academic-rag.git
cd kumoh-academic-rag
python -m pip install -r api/requirements.txt
python -m uvicorn api.serve:app --host 127.0.0.1 --port 8000
```

브라우저에서 <http://127.0.0.1:8000/>을 엽니다.

- 처음에는 연습용으로 지어낸 「가상 구름 도서관 규정」만 들어 있습니다. 「달빛열람증을 누가 내주나요」라고 물으면 제3조를 보여 줍니다. 실제 규정은 학교의 저작물이라 저장소에 넣지 않았습니다.
- 자기 컴퓨터에 있는 규정 파일로 실행하는 방법은 [`api/README.md`](api/README.md)에 있습니다.
- AI를 연결하지 않으면 찾은 조문이 그대로 답으로 나옵니다. 연결하는 방법은 [`api/docs/RENDER_DEPLOY.md`](api/docs/RENDER_DEPLOY.md)의 「AI 답변 연결」에 있습니다.
- 로고와 캐릭터 그림까지 보려면 서버를 켜기 전에 `python -B api/scripts/prepare_brand_assets.py`를 한 번 실행합니다.

### 검사하기

고친 뒤에는 저장소 맨 위 폴더에서 아래 세 줄을 실행합니다. 둘째 줄은 몇 분 걸립니다.

```powershell
python -B -m unittest discover -s core/tests
python -B -m unittest discover -s api/tests
node --test "api/tests/web/*.test.mjs"
```

셋째 줄은 화면 검사입니다. 자바스크립트를 실행하는 프로그램인 Node.js가 필요합니다. 24 버전에서 확인했습니다.

### 인터넷에 올리기

- **서버** — 웹 서비스를 대신 돌려 주는 Render를 씁니다. `main` 브랜치에 새 코드가 들어오면 Render가 저절로 다시 올립니다. 자세한 순서는 [`api/docs/RENDER_DEPLOY.md`](api/docs/RENDER_DEPLOY.md)에 있습니다.
- **학교 공지** — Render 서버는 학교 홈페이지에 연결되지 않습니다. 그래서 한국에 있는 컴퓨터가 30분마다 공지 제목 목록을 읽어 `notice-data` 브랜치에 올리고, 서버는 그 목록을 읽습니다. 공지 본문은 가져오지 않습니다. 식단도 같은 방법으로 세 시간마다 읽어 올립니다.
- **학교 규정** — 같은 컴퓨터가 4시간마다 학교 규정집을 확인해, 새 개정본이 올라오면 만든 사람에게 알립니다. 사이트가 쓰는 규정 글은 사람이 새것으로 바꿉니다.

### 문서

지금 코드와 맞는 문서입니다.

| 문서 | 내용 |
|---|---|
| [`docs/WRITING_RULES.md`](docs/WRITING_RULES.md) | 이슈, PR(코드를 합쳐 달라는 요청), 코드 설명을 쉬운 말로 쓰는 규칙 |
| [`docs/DATA_POLICY.md`](docs/DATA_POLICY.md) | 저장소에 넣으면 안 되는 자료와 저작권. **커밋 전에 꼭 읽으세요.** |
| [`api/docs/API_SPEC.md`](api/docs/API_SPEC.md) | 서버가 받는 요청과 돌려주는 값. 이 가운데 `/feedback`은 아직 만들지 않았습니다. |
| [`api/docs/PROMPTING.md`](api/docs/PROMPTING.md) | AI에게 주는 지시와 조문을 고르는 기준. 「근거 판정」 장부터 보세요. 그 앞부분은 처음 계획입니다. |
| [`api/docs/GRADUATION_RULES.md`](api/docs/GRADUATION_RULES.md) | 졸업 요건 진단과 학사경고의 기준과 출처 |
| [`api/docs/OFFICIAL_SOURCES.md`](api/docs/OFFICIAL_SOURCES.md) | 확인한 학교 공식 자료 목록 |
| [`api/docs/BRAND_ASSETS.md`](api/docs/BRAND_ASSETS.md) | 로고, 캐릭터, 사진의 출처와 준비 방법 |
| [`api/docs/RENDER_DEPLOY.md`](api/docs/RENDER_DEPLOY.md) | 인터넷에 올리는 방법, AI 연결, 공지 목록과 식단 올리기 |
| [`web/docs/UI_NOTES.md`](web/docs/UI_NOTES.md) | 화면 설계와 바꾼 기록 |

아래 세 문서는 만들기 전에 쓴 설계입니다. 지금 코드에 없는 기능이 많이 적혀 있으니 참고로만 보세요.

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 처음에 그린 전체 구조
- [`docs/EVALUATION.md`](docs/EVALUATION.md) — 처음에 세운 성능 측정 계획
- [`api/docs/AGENT_DESIGN.md`](api/docs/AGENT_DESIGN.md) — AI가 여러 번 나눠 찾게 하려던 계획

### 자료를 다루는 규칙

규정 원문과 실제 학생의 학적 자료는 어떤 모양으로도 저장소에 올리지 않습니다. 검사에 쓰는 규정과 학생 기록은 모두 지어낸 것입니다.

## 저작권

이 저장소는 2026학년도 「AX 기반 역량 강화 프로젝트」(국립금오공과대학교 AX교수학습센터)의 산출물입니다.
저작재산권은 국립금오공과대학교에 귀속됩니다. 그래서 누구나 가져다 쓸 수 있게 하는 라이선스는 붙이지 않았습니다.
자세한 내용은 [`docs/DATA_POLICY.md`](docs/DATA_POLICY.md) 3절에 있습니다.

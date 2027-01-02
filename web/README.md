# web — 웹 화면 설계 기록

이 폴더에는 웹 화면을 어떻게 만들었는지 적은 문서만 있습니다.
화면 코드는 [`api/app/chat_web/`](../api/app/chat_web)에 있고, 서버가 그 파일을 브라우저로 보내 줍니다.

---

## 화면 파일

모두 `api/app/chat_web/` 안에 있습니다. 화면 제작 도구나 밖에서 받아 오는 코드 없이, 웹의 기본 언어(HTML, CSS, 자바스크립트)만 씁니다.

| 파일 | 하는 일 |
|---|---|
| `index.html` | 화면의 뼈대 |
| `assets/chat.js`, `assets/chat.css` | 로그인, 첫 화면, 대화, 지난 대화, 여섯 가지 기능, 화면을 오가는 움직임, 언어, 밝고 어두운 화면, 사용법 안내 |
| `assets/lang-hi.js` | 화면 글의 힌디어 번역 표 |
| `assets/question-picks.js` | 질문 칸 앞의 「질문 추천」 버튼과, 누르면 뜨는 질문 목록 |
| `assets/handwriting.js`, `assets/handwriting.css` | 마우스나 손가락으로 쓰는 손글씨 창. 글씨를 그림 한 장으로 만들어 서버에 보내고, 읽은 글을 질문 칸에 적습니다. |
| `assets/composer.css` | 질문을 적는 줄의 모양: 질문 추천, 사진, 손글씨, 질문 칸, 답변 모드, 보내기 |
| `assets/rich-text.js` | 답의 굵은 글씨와 목록을 그리고, 규정 조문을 항과 호로 나눠 보여 주기 |
| `assets/related-notices.js` | 답 아래에 붙는 관련 공지 |
| `assets/student-record.js` | 로그인한 학생에게 부족한 졸업 요건, 바로 가기 버튼, 관심 있는 비교과를 보여 주기 |
| `assets/student-panel.js`, `assets/student.css` | 오른쪽에 여는 학적 정보: 육각형 그래프, 학기별 성적, 졸업 요건, 비교과 성향, 즐겨찾기한 공지 |
| `assets/student-ring.js` | 위쪽의 동그란 프로필 버튼과, 누르면 둘레에 뜨는 아이콘들 |
| `assets/campus-map.js`, `assets/campus-map.css` | 첫 화면 아래의 캠퍼스 지도와 공지 |
| `assets/campus-map-seats.js` | 지도의 말풍선이 서로 겹치지 않게 자리를 고르는 계산 |
| `assets/campus-map-soft.js` | 그래픽 기능을 쓸 수 없는 기기에서 지도를 대신 그리는 코드 |
| `assets/campus-map-menus.js` | 지도에서 여는 식단 표 |
| `assets/campus-map-data.json` | 지도에 그릴 건물과 길, 건물 이름의 영어, 중국어, 힌디어 |
| `assets/favicon.svg` | 브라우저 탭에 보이는 작은 그림 |
| `assets/link-cover.jpg` | 카카오톡 같은 곳에 사이트 주소를 보내면 카드에 뜨는 표지 그림 |
| `how.html`, `assets/how.js`, `assets/how.css` | 답이 나오는 일곱 걸음을 입체 모형으로 보여 주는 화면. `/how` 주소에서 열립니다. `/api/v1` 주소를 부르지 않고, 화면 파일을 받은 뒤에는 브라우저 안에서만 그립니다. |
| `art/` | 로고, 캐릭터, 배경 사진, 링크 표지의 원본 |
| `techmo_layout.json` | 캐릭터 테크모의 움직임 그림을 자르는 자리 |

지도의 건물과 길은 여러 사람이 함께 만드는 공개 지도 OpenStreetMap에서 가져왔습니다.
땅 높이는 우주왕복선이 재어 공개한 자료(SRTM, Shuttle Radar Topography Mission)를 씁니다.
건물 높이와 지붕, 창은 공개 자료가 없어 짐작해서 그렸습니다.

## 화면을 고칠 때

1. [맨 앞 안내](../README.md)의 순서대로 서버를 켜고 <http://127.0.0.1:8000/>을 엽니다.
2. 파일을 고친 뒤 서버를 껐다 켜고 화면을 새로 고칩니다.
3. 화면에 새 글을 넣으면 `chat.js` 맨 앞의 번역 표에 영어와 중국어를, `lang-hi.js`에 힌디어를 함께 적습니다. 번역이 없으면 그 글만 한국어로 남습니다.
4. 저장소 맨 위 폴더에서 화면 검사를 실행합니다. 자바스크립트를 실행하는 프로그램인 Node.js가 필요합니다.

```powershell
node --test "api/tests/web/*.test.mjs"
```

[`docs/UI_NOTES.md`](docs/UI_NOTES.md)의 문장이 화면과 맞는지 보는 검사도 있습니다. 이 문서를 고쳤으면 서버 검사도 함께 실행합니다.

```powershell
python -B -m unittest discover -s api/tests
```

## 지키는 원칙

- **근거를 숨기지 않습니다.** 답 아래의 근거 조문은 접지 않고 늘 펼쳐 둡니다. 학생이 규정 글을 직접 읽어 볼 수 있어야 답을 믿을 수 있기 때문입니다.
- **답을 찾지 못한 것은 고장이 아닙니다.** 오류처럼 꾸미지 않고, 어떻게 다시 물으면 좋을지 알려 줍니다.
- **대화는 브라우저에만 둡니다.** 지난 대화는 학생이 쓰는 브라우저에만 남습니다.
- **화면이 바뀔 때 움직이는 것은 하나뿐입니다.** 누른 카드가 커져 화면이 되고, 뒤로 가면 그 카드로 줄어듭니다. 질문을 보내 대화로 넘어갈 때는 질문 칸만 자리를 옮깁니다. 컴퓨터나 휴대전화에서 「동작 줄이기」를 켜 두면 움직이지 않고 바로 바뀝니다.

## 문서

[`docs/UI_NOTES.md`](docs/UI_NOTES.md)에 화면마다 왜 그렇게 만들었는지와 바꾼 날짜가 있습니다.
맨 앞의 「화면 구성」 그림과 「학적 연동 토글」, 「상태 관리 방침」 장은 처음 계획이고, 지금 화면에는 없습니다.

`src/`와 `public/` 폴더는 비어 있습니다. 처음에 React라는 화면 제작 도구로 만들려고 만들어 둔 자리입니다.

# core — 규정에서 조문을 찾는 코드

이 폴더는 규정 글을 조문으로 나누고, 질문에 맞는 조문을 순위대로 돌려줍니다.
답을 쓰는 AI와 웹 화면은 여기에 없습니다. 그 일은 [`api/`](../api/README.md)가 합니다.

---

## 하는 일

책에 찾아보기표를 만들어 두고, 물어본 낱말이 있는 쪽을 펴 주는 것과 같습니다.

| 순서 | 위치 | 하는 일 |
|---|---|---|
| 1 | `src/kumoh_rag_core/parsing/` | 줄 맨 앞에 있는 `제1조(제목)`, `①`, `1.` 같은 표시를 찾아 규정 글을 조, 항, 호로 나눕니다. |
| 2 | `src/kumoh_rag_core/chunking/` | 검색에 쓸 조각을 만듭니다. 조 하나가 조각 하나입니다. 1,000자를 넘는 조는 항마다 나눕니다. |
| 3 | `src/kumoh_rag_core/retrieval/` | 질문과 낱말이 많이 겹치는 조각을 순위대로 돌려줍니다. |

조각마다 원래 글의 몇 번째 글자에서 시작하고 끝나는지 적어 둡니다. 그래서 화면에 규정 글을 고치지 않고 그대로 보여 줄 수 있습니다.
조문이 놓인 장과 절의 이름도 조각에 적어 둡니다(`headings`). 서랍에 붙인 이름표와 같습니다. 「수강신청 및 변경」이라는
제목만 봐서는 보통 학기의 조문인지 계절학기의 조문인지 알 수 없기 때문입니다.

## 순위를 정하는 방법

낱말이 겹치는 정도로 점수를 매깁니다. 이 방식의 이름은 BM25입니다.

- 여러 조문에 흔히 나오는 낱말보다 드문 낱말이 겹칠 때 점수가 높습니다.
- 낱말을 두 글자씩 나눈 조각으로도 견줍니다. 그래서 「휴학은」이라고 물어도 「휴학」이 든 조문을 찾습니다.
- 조문의 제목과 겹치면 점수를 더합니다.
- 질문에 `제30조`처럼 번호가 있으면 그 조문을 맨 앞에 둡니다.
- 대학원을 묻지 않으면 대학원 조문의 점수를 낮추고, 물으면 조금 앞당깁니다. 계절수업 절의 조문도 계절학기를 묻지 않으면 낮춥니다.
- 계절학기를 물으면 계절수업 절의 조문을 앞에 둡니다. 다른 절에 있어도 글 안에 계절수업을 적은 조문은 조금 앞당깁니다.
- 장과 절의 이름은 이 두 곳을 가리는 데만 씁니다. 조문에 나온 낱말로 세지는 않습니다.
- 맨 앞에 온 조가 항마다 나뉘어 있으면, 질문의 낱말을 더 많이 담은 항을 먼저 싣습니다. 똑같이 담았으면 앞의 항이 먼저입니다.
  점수는 짧은 글에 후해서, 큰 원칙을 길게 적은 제1항이 곁가지를 짧게 적은 뒤 항에 밀리기 때문입니다.

뜻이 비슷한 문장을 찾는 기능은 없습니다. 그래서 규정에 없는 낱말로 물으면 못 찾을 수 있습니다.
서버가 질문에 비슷한말을 더해 이 점을 조금 메웁니다. 그 목록은 [`api/docs/PROMPTING.md`](../api/docs/PROMPTING.md)의 「동의어 표」에 있습니다.

## 써 보기

저장소 맨 위 폴더에서 아래 내용을 파이썬으로 실행합니다. 규정은 지어낸 것입니다.

```python
import sys

sys.path.insert(0, "core/src")

from kumoh_rag_core.chunking import chunk_articles
from kumoh_rag_core.retrieval import BM25Retriever

source = """제1조(달빛 열람) 달빛열람증은 구름사서가 내준다.
제2조(구름 대출) 구름책은 이레 동안 빌린다.
"""

chunks = chunk_articles(source)
best = BM25Retriever(chunks).retrieve("구름책은 며칠 동안 빌리나요", top_k=1)[0]

print(best.chunk.article_path)
print(source[best.chunk.start:best.chunk.end])
```

결과는 두 줄입니다.

```
제2조(구름 대출)
제2조(구름 대출) 구름책은 이레 동안 빌린다.
```

## 검사하기

저장소 맨 위 폴더에서 실행합니다. 파이썬만 있으면 되고, 따로 설치할 것은 없습니다.

```powershell
python -B -m unittest discover -s core/tests
```

실제 규정에서 맞는 조문을 찾는지 세는 도구는 `api/scripts/eval_retrieval.py`입니다. 질문 목록은
[`api/docs/retrieval_questions.json`](../api/docs/retrieval_questions.json)에 있습니다.

## 아직 없는 것

- PDF나 한글(HWP) 파일을 읽는 기능은 없습니다. 글자만 담은 텍스트 파일을 받습니다.
- 표는 따로 나누지 않고 글자 그대로 둡니다. `가.`, `나.` 같은 목도 나누지 않고 호 안에 함께 둡니다.
- `embedding`, `indexing`, `reranking`, `schemas`, `configs`, `scripts`, `notebooks`, `data` 폴더는 비어 있습니다.
  처음 계획할 때 만들어 둔 자리입니다. 계획은 [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md)와
  [`docs/EVALUATION.md`](../docs/EVALUATION.md)에 있습니다.

## 자료를 다루는 규칙

- 규정 원문은 학교의 저작물입니다. 저장소에 올리지 않습니다. `data` 안의 `raw`, `interim`, `processed` 폴더는
  실수로 파일을 넣어도 올라가지 않게 막아 두었습니다.
- 학번, 이수 학점, 성적 같은 학적 자료는 어떤 모양으로도 올리지 않습니다. 검사에는 지어낸 자료만 씁니다.
- 자세한 내용은 [`docs/DATA_POLICY.md`](../docs/DATA_POLICY.md)에 있습니다.

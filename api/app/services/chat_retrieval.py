"""앱에 전달한 검색 함수와 원문으로 채팅 인용을 만든다."""

import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol, TypedDict

from app.services.applies_to import card_notes
from app.services.chat_relevance import ai_candidate_test, by_the_rulebook, halves_of_the_answer, needed_article
from app.services.chat_stub import UNANSWERABLE_TEXT, ZERO_LATENCY, refusal_text
from app.services.retake_question import seats_beside_season
from app.services.word_spacing import with_spaces

# AI에 보낼 후보 수의 상한. 본문 합계 제한(3000자)에 걸리면 낮은 순위부터 더 뺀다.
AI_CANDIDATE_LIMIT = 5
_ARTICLE_NUMBER = re.compile(r"제\d+조(?:의\d+)?")


class _SkipSearch:
    """검색을 건너뛰라는 표지. 사용자 글은 문자열이라 이 객체와 같을 수 없다."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "SKIP_SEARCH"


# 외국어 인사·잡담처럼 검색어가 없는 질문에 쓴다. 검색 함수에 질의 대신 넘기면
# `build_result`가 검색기를 부르지 않고 근거 없는 결과(받은 session_id 유지)를 돌려준다.
SKIP_SEARCH = _SkipSearch()


class RegulationDocument(TypedDict):
    source: str
    document_title: str
    effective_date: date
    source_url: str | None


class SearchChunk(Protocol):
    @property
    def text(self) -> str: ...

    @property
    def article_path(self) -> str: ...

    @property
    def start(self) -> int: ...

    @property
    def end(self) -> int: ...

    @property
    def headings(self) -> tuple[str, ...]: ...


class SearchHit(Protocol):
    @property
    def chunk(self) -> SearchChunk: ...


def section_name(headings: Sequence[str]) -> str | None:
    """조가 놓인 장·절을 「제13장 제2절 계절수업」처럼 적는다. 장·절이 없는 문서의 조는 None이다.

    바깥 장은 번호만 적는다. 장의 이름에는 「공개강좌․시간제등록 및 계절수업」처럼 옆 절의 주제까지 들어 있다.
    """

    if not headings:
        return None
    *outer, inner = headings
    return " ".join([*(re.sub(r"^(제\d+장(?:의\d+)?).*", r"\1", name) for name in outer), inner])


def _is_seasonal(chunk: SearchChunk) -> bool:
    return "계절수업" in "".join("".join(chunk.headings[-1:]).split())


def _is_season_article(hit: SearchHit, title: str) -> bool:
    """계절수업 절에서 제목에 `title`이 든 조인지."""

    return title in hit.chunk.article_path and _is_seasonal(hit.chunk)


def _ai_candidates(hits: Sequence[SearchHit], beside: int) -> list[SearchHit]:
    """앞에서부터 정한 수만큼 고른다. 모두 계절수업 절의 조면 마지막 `beside` 자리는 그 밖에서 가장 앞선 조에 준다.

    계절학기를 물으면 검색기가 계절수업 절의 조를 앞세우는데, 답이 그 절에 없는 물음도 있다. 다른 대학에서 딴
    학점이나 예비군 공결은 다른 절에 적혀 있다. 자리는 보통 하나이고, 재수강해서 받을 성적을 물었으면 둘이다.
    """

    chosen = list(hits[:AI_CANDIDATE_LIMIT])
    if all(_is_seasonal(hit.chunk) for hit in chosen):
        outside = [hit for hit in hits[AI_CANDIDATE_LIMIT:] if not _is_seasonal(hit.chunk)][:beside]
        chosen[len(chosen) - len(outside):] = outside
    return chosen


@dataclass(frozen=True)
class ChatRetrieval:
    """검색 함수와 인용에 쓸 원문, 출처 정보를 보관한다."""

    search: Callable[[str], Sequence[SearchHit]]
    source: str
    document_title: str
    effective_date: date
    source_url: str | None
    document_for_chunk: Callable[[SearchChunk], RegulationDocument] | None = field(
        default=None, kw_only=True
    )

    raw_search: Callable[[str], Sequence[SearchHit]] | None = field(default=None, kw_only=True)
    # 학생이 쓰는 말을 보태지 않고, 조문의 글과 질문의 낱말만으로 찾는 검색
    text_search: Callable[[str], Sequence[SearchHit]] | None = field(default=None, kw_only=True)

    def _citation(self, chunk: SearchChunk, *, question: str = "", lang: str = "ko") -> dict:
        document = (
            self.document_for_chunk(chunk)
            if self.document_for_chunk is not None
            else RegulationDocument(
                source=self.source,
                document_title=self.document_title,
                effective_date=self.effective_date,
                source_url=self.source_url,
            )
        )
        citation = {
            "article_path": chunk.article_path,
            "section": section_name(chunk.headings),
            "document": document["document_title"],
            "effective_date": document["effective_date"],
            "snippet": document["source"][chunk.start:chunk.end],
            "source_url": document["source_url"],
        }
        # 누구부터 적용되는지 정해진 기준이 든 조각에만 붙인다. 없으면 응답은 예전과 똑같다.
        if notes := card_notes(citation, document["source"], question, lang):
            citation["applies_to"] = notes
        return citation

    def _candidates(self, asked: str, seats: int, halves: Sequence[str] = ()) -> list[SearchHit]:
        """AI에 보낼 조문 다섯까지를 순위대로 고른다. `seats`는 계절수업이 아닌 조에 남겨 둘 자리다.

        `halves`는 답을 나누어 적은 두 조의 제목이다. 받았으면 조문의 글만으로 먼저 찾고, 두 조가 그것만으로 다 오면 그 차례를 그대로 쓴다.
        학생이 쓰는 말까지 보태면 두 조는 그대로 있는데 차례만 바뀌고, 그러면 답이 조금 나빠진다(2027-01-01 실제 모델).
        """

        is_candidate = ai_candidate_test(asked)

        def picked(search: Callable[[str], Sequence[SearchHit]]) -> list[SearchHit]:
            return _ai_candidates([hit for hit in search(asked) if is_candidate(hit.chunk)], seats)

        if self.text_search and halves:
            hits = picked(self.text_search)
            if all(any(_is_season_article(hit, title) for hit in hits) for title in halves):
                return hits
        return picked(self.raw_search or self.search)

    def _with_needed(self, hits: list[SearchHit], title: str) -> list[SearchHit]:
        """꼭 있어야 하는 계절수업의 조가 다섯 자리에 들지 못했으면 따로 찾아 맨 앞에 두고 맨 뒤의 조를 뺀다. 이미 들었으면 그대로 둔다."""

        def is_needed(hit: SearchHit) -> bool:
            return _is_season_article(hit, title)

        if not title or any(map(is_needed, hits)):
            return hits
        found = next(filter(is_needed, (self.raw_search or self.search)(f"계절수업 {title}")), None)
        return hits if found is None else [found, *hits][:AI_CANDIDATE_LIMIT]

    def find_article(
        self, document: str, article: str, title: str, paragraph: str = "", *, lang: str = "ko",
    ) -> dict | None:
        """번호를 아는 조문 하나를 인용으로 만든다. 색인에 없으면 None이다.

        document는 문서 이름의 끝(학칙), article은 조 번호(제57조), title은 검색에 함께 쓰는 조 제목, paragraph는 항(⑤)이다.
        학칙과 학사운영 규정에는 번호가 같은 다른 조가 있어서 문서와 번호가 모두 맞는 조각만 쓴다. 긴 조는 항마다 나뉘어 있으므로
        바라는 항이 있으면 그 조각을, 없으면 그 조의 첫 조각을 쓴다.
        """

        found = []
        for hit in (self.raw_search or self.search)(f"{article} {title}"):
            number = _ARTICLE_NUMBER.match(hit.chunk.article_path)
            if number is None or number.group() != article:
                continue
            citation = self._citation(hit.chunk, lang=lang)
            if citation["document"].endswith(document):
                found.append(citation)
        exact = [citation for citation in found if paragraph and citation["article_path"].endswith(paragraph)]
        return next(iter(exact or sorted(found, key=lambda citation: len(citation["article_path"]))), None)

    def build_result(
        self, message: str, session_id: str | None, *, relaxed: bool = False, lang: str = "ko", translated: bool = False,
    ) -> dict:
        """엄격한 검사는 첫 조각을 인용하고 AI 후보는 순위와 본문 길이로 제한한다.

        `translated`는 `message`가 외국어 질문을 옮긴 글이라는 표시다. 옮긴 글은 조문의 글만으로 찾아도 차례가 나아지지 않아 늘 하던 대로 찾는다.
        """

        if message is SKIP_SEARCH:
            hits = []  # 검색기를 부르지 않고, 받은 대화 번호만 담은 근거 없는 결과를 만든다.
        elif relaxed:
            asked = with_spaces(by_the_rulebook(message))
            halves = () if translated else halves_of_the_answer(asked)
            hits = self._with_needed(self._candidates(asked, seats_beside_season(message), halves), needed_article(asked))
        else:
            # 사진 질문은 아래 줄에 사진에서 읽은 글을 잇는다. 「휴학신청서」 같은 서식의 이름까지 띄우면 그 낱말이 든 조를 답으로 보인다.
            question, line_break, rest = message.partition("\n")
            hits = self.search(with_spaces(question) + line_break + rest)[:1]
        answer = refusal_text(lang)
        citations = []
        for hit in hits:
            citation = self._citation(hit.chunk, question=message, lang=lang)
            if not citations:
                answer = citation["snippet"]
            citations.append(citation)

        while relaxed and len(citations) > 1 and sum(len(c["snippet"]) for c in citations) > 3000:
            citations.pop()

        return {
            "session_id": session_id or str(uuid.uuid4()),
            "answer": answer,
            "citations": citations,
            "answered": bool(citations),
            "personalized": False,
            "latency_ms": ZERO_LATENCY,
        }

"""규정 원문을 검색하고 인용하는 앱을 만든다."""

import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from functools import partial
from pathlib import Path

from fastapi import FastAPI


API_DIR = Path(__file__).resolve().parent
# 기존 앱과 검색 모듈을 저장소 루트에서 불러올 수 있게 한다.
sys.path[:0] = [str(API_DIR), str(API_DIR.parent / "core" / "src")]

from app.main import create_app
from app.services.chat_relevance import cleaned_search, keep_supported
from app.services.chat_retrieval import (
    AI_CANDIDATE_LIMIT,
    ChatRetrieval,
    RegulationDocument,
    SearchChunk,
)
from app.services.graduate_entry import asks_in_college, asks_in_graduate_school
from app.services.student_words import rules_for_graduates, with_student_words
from kumoh_rag_core.chunking import ArticleChunk, chunk_articles
from kumoh_rag_core.retrieval import BM25Retriever


@dataclass(frozen=True)
class _DocumentChunk(ArticleChunk):
    document: RegulationDocument


@dataclass(frozen=True)
class RegulationsRetrieval:
    """여러 문서 검색기와 검색 목록의 조각 수. 앱과 평가 도구가 함께 쓴다."""

    chat_retrieval: ChatRetrieval
    chunk_count: int


def _owning_document(chunk: SearchChunk) -> RegulationDocument:
    assert isinstance(chunk, _DocumentChunk)
    return chunk.document


# 긴 조는 항마다 조각이 된다. 한 조가 AI 후보 다섯 자리를 다 차지하지 않게 한다.
_CHUNKS_PER_ARTICLE = 2


def _searches(chunks: Sequence[ArticleChunk]) -> dict:
    # 검색기에는 서술 어미를 덜어 낸 질의를 넘기고, 근거 판정은 원래 질문으로 한다.
    everyone, graduates = (BM25Retriever(found).retrieve for found in (chunks, rules_for_graduates(chunks)))

    def ranked(**options) -> Callable[[str], Sequence]:
        def over(retrieve: Callable, **more) -> Callable[[str], Sequence]:
            return cleaned_search(partial(retrieve, per_article=_CHUNKS_PER_ARTICLE, **options, **more))

        for_graduates, for_college, for_everyone = over(graduates), over(everyone, favour_graduate=False), over(everyone)

        def search(question: str) -> Sequence:
            asker = for_graduates if asks_in_graduate_school(question) else for_college if asks_in_college(question) else for_everyone
            return asker(question)

        return search

    in_the_text = partial(
        BM25Retriever([replace(chunk, student_words=()) for chunk in chunks]).retrieve, per_article=_CHUNKS_PER_ARTICLE,
    )
    first_only = keep_supported(ranked(top_k=1))
    in_rank_order = keep_supported(ranked())

    def supported_search(query: str) -> list:
        # AI 없이 조문을 그대로 인용하는 길이다. 질문 한 줄은 1위가 근거 판정을 통과할 때만 쓴다.
        # 아래 순위까지 내려가면 낱말만 우연히 다 든 다른 조를 인용한다(휴학 신청 → 수강신청 취소).
        # 사진 질문은 질문과 판독문을 여러 줄로 이어 보내 1위가 다른 줄의 것일 수 있어 순위대로 본다.
        return (in_rank_order if len(query.splitlines()) > 1 else first_only)(query)

    return {
        "search": supported_search,
        # AI 후보는 핵심 낱말이 없는 조각을 한 번 더 걸러 내므로 넉넉히 받는다. 계절학기를 물으면 계절수업 절의
        # 조각(지금 규정에서 열두 개)이 모두 앞에 올 때가 많으므로, 그 밖의 조까지 닿게 더 받는다.
        "raw_search": ranked(top_k=AI_CANDIDATE_LIMIT * 6),
        "text_search": cleaned_search(partial(in_the_text, top_k=AI_CANDIDATE_LIMIT * 6), spoken=False),
    }


def build_regulations_retrieval(
    documents: Sequence[RegulationDocument], *, max_chars: int = 1000
) -> RegulationsRetrieval:
    """문서마다 조문을 나누고 검색 목록 하나에 모은다."""
    if not documents:
        raise ValueError("documents: 문서가 없습니다.")

    indexed_chunks = []
    for index, entry in enumerate(documents):
        document = entry.copy()
        chunks = chunk_articles(document["source"], max_chars=max_chars)
        if not chunks:
            raise ValueError(f"documents[{index}]: 검색할 조각을 찾지 못했습니다.")
        indexed_chunks.extend(
            _DocumentChunk(
                chunk.text, chunk.article_path, chunk.start, chunk.end, document,
                headings=chunk.headings, student_words=chunk.student_words,
            )
            for chunk in with_student_words(chunks, document["document_title"])
        )

    chat_retrieval = ChatRetrieval(
        **_searches(indexed_chunks),
        document_for_chunk=_owning_document,
        **documents[0],
    )
    return RegulationsRetrieval(chat_retrieval, len(indexed_chunks))


def create_regulations_app(
    documents: Sequence[RegulationDocument], *, max_chars: int = 1000
) -> FastAPI:
    built = build_regulations_retrieval(documents, max_chars=max_chars)
    return create_app(chat_retrieval=built.chat_retrieval, chunk_count=built.chunk_count)


def create_regulation_app(
    source: str,
    *,
    document_title: str,
    effective_date: date,
    source_url: str | None,
    max_chars: int = 1000,
) -> FastAPI:
    chunks = chunk_articles(source, max_chars=max_chars)
    if not chunks:
        raise ValueError("검색할 조각을 찾지 못했습니다.")

    chat_retrieval = ChatRetrieval(
        **_searches(with_student_words(chunks, document_title)),
        source=source,
        document_title=document_title,
        effective_date=effective_date,
        source_url=source_url,
    )
    return create_app(chat_retrieval=chat_retrieval, chunk_count=len(chunks))

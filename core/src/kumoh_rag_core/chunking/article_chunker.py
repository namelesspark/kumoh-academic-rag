"""조문과 항을 기준으로 규정의 검색 문단을 만든다."""

from dataclasses import dataclass, field

from ..parsing import parse_articles


@dataclass(frozen=True)
class ArticleChunk:
    """검색용 문장, 조문 경로, 원문의 시작과 끝 글자 위치, 조가 놓인 장·절의 이름을 담는다."""

    text: str
    article_path: str
    start: int
    end: int
    # 「제13장 …」, 「제2절 …」처럼 바깥부터 적는다. 원문 위치(start, end)와 text에는 들어 있지 않다.
    headings: tuple[str, ...] = field(default=(), kw_only=True)
    # 학생이 이 조각의 내용을 물을 때 쓰는 말들. 조각을 만든 뒤에 부르는 쪽이 채운다. 순위를 매길 때만 text와 함께 센다.
    student_words: tuple[str, ...] = field(default=(), kw_only=True)


def chunk_articles(source: str, max_chars: int = 1000) -> list[ArticleChunk]:
    """긴 조를 항 경계에서 나눈다. 인용에는 source[start:end]를 쓴다."""
    if max_chars < 1:
        raise ValueError("max_chars must be at least 1")

    chunks: list[ArticleChunk] = []
    for article in parse_articles(source):
        start, end, headings = article.start, article.end, article.headings
        paragraphs = [node for node in article.children if node.level == "paragraph"]
        if end - start <= max_chars or not paragraphs:
            chunks.append(ArticleChunk(source[start:end], article.article_path, start, end, headings=headings))
            continue

        intro = source[start:paragraphs[0].start].rstrip()
        if len(intro) > len(article.label):
            chunks.append(ArticleChunk(intro, article.article_path, start, start + len(intro), headings=headings))

        for paragraph in paragraphs:
            paragraph_text = source[paragraph.start:paragraph.end]
            chunks.append(
                ArticleChunk(
                    f"{article.label}\n{paragraph_text}",
                    paragraph.article_path,
                    paragraph.start,
                    paragraph.end,
                    headings=headings,
                )
            )

    return chunks

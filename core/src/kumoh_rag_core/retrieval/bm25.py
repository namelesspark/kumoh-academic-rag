"""낱말 빈도와 글 길이를 반영해 규정 조각의 관련도를 매긴다 (BM25)."""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from math import log1p
from unicodedata import normalize

from ..chunking import ArticleChunk


_ARTICLE_NUMBER = re.compile(r"제[0-9]+조(?:의[0-9]+)?")
# 제목 전체가 질문 낱말과 같을 때 더하는 몫(최고점 기준). '신청 및 선발절차'처럼 흔한 낱말로
# 줄어드는 제목이 주제가 맞는 조문을 밀어내지 않게 작게 둔다.
_EXACT_TITLE_SHARE = 0.25
# 주제가 겹치는 제목에 물음의 종류(시기, 절차 등)까지 나올 때 더하는 몫.
_TITLE_HINT_SHARE = 0.3
_HEADING_NUMBER = re.compile(r"^제[0-9]+[장절]\s*")
# 장·절 이름에서 낱말을 잇는 부호. 띄어쓰기로 바꿔야 '복수전공․연계전공'이 두 낱말로 세어진다.
_NAME_JOINERS = re.compile(r"[․·ㆍ‧・,]")
# 절 이름의 낱말은 그 조에 적어도 이만큼 나온 것으로 센다. 이미 더 나온 낱말에는 보태지 않는다.
# 보태면 절 하나의 조들이 후보를 다 차지해, 다른 절에 있는 답을 밀어낸다.
_PLACE_COUNT = 2
# 계절학기를 가리키는 말. 규정은 '계절수업'이라고만 적지만 학생은 '하계학기', '여름 수업', '여름방학에 듣는
# 과목'이라고도 한다. 방학이라는 말만으로는 고르지 않는다.
_SEASON_WORDS = re.compile(
    r"(?:여름|겨울|하계|동계)?\s*계절(?:\s*(?:수업|학기))?"
    r"|(?:여름|겨울|하계|동계)\s*"
    r"(?:학기|수업|방학(?:\s*(?:때|에|중|동안))*\s*(?=듣|들|수강|수업|과목|강의|학점))"
)
# 계절학기를 물었을 때 계절수업 절의 모든 조에 더하는 몫(최고점 기준).
_SEASON_SHARE = 1.5
# 다른 절에 있으면서 본문에 계절수업을 적은 조에 더하는 몫. 질문의 나머지 낱말이 이미 걸린 조에만 더한다.
# 순위를 매길 때 계절학기라는 말을 빼므로, 이 몫이 없으면 '겨울 계절을 들어 평점을 올리면 학사경고를 안 받나'의
# 답을 적은 학사경고 조를 놓친다.
_SEASON_MENTION_SHARE = 0.3
# 대학원을 물었을 때 대학원의 조에 더하는 몫. 질문의 낱말이 하나라도 걸린 조에만 더한다. 이 몫이 없으면
# '석사 졸업하려면 평점은 얼마 이상이어야 해'에 학사과정의 졸업 조들이 다섯 자리를 채운다.
_GRADUATE_SHARE = 0.3


@dataclass(frozen=True)
class RetrievedChunk:
    """입력 조각과 검색 점수, 1부터 시작하는 순위를 담는다."""

    chunk: ArticleChunk
    score: float
    rank: int


def _search_text(text: str) -> str:
    return normalize("NFKC", text).casefold()


def _place_name(chunk: ArticleChunk) -> str:
    """조가 놓인 절의 이름에서 번호를 뗀 검색용 글. 절이 없으면 장의 이름을 쓴다.

    절이 있으면 장의 이름은 쓰지 않는다. '공개강좌․특별과정․시간제등록 및 계절수업'처럼 옆 절의 주제까지 들어 있다.
    """
    if not chunk.headings:
        return ""
    return _search_text(_NAME_JOINERS.sub(" ", _HEADING_NUMBER.sub("", chunk.headings[-1])))


def _term_counts(text: str) -> Counter[tuple[int, str]]:
    counts = Counter()
    for word in text.split():
        # 두 글자 낱말과 더 긴 낱말에서 나온 두 글자를 따로 센다.
        counts[1, word] += 1
        for start in range(len(word) - 1):
            counts[2, word[start:start + 2]] += 1
    return counts


class BM25Retriever:
    """원문 한 건에서 나온 조각을 관련도 순으로 찾는다."""

    def __init__(self, chunks: Iterable[ArticleChunk]) -> None:
        self._chunks = tuple(chunks)
        self._article_numbers = []
        self._title_units = []
        self._exact_titles = []
        self._graduate = []
        self._seasonal = []
        self._mentions_season = []
        self._articles = []
        self._lengths = []
        self._postings = defaultdict(list)
        for index, chunk in enumerate(self._chunks):
            article = _ARTICLE_NUMBER.match(_search_text(chunk.article_path))
            self._article_numbers.append(article.group() if article else None)
            title_match = re.search(r"[（(]([^）)]+)[）)]", _search_text(chunk.article_path))
            title = title_match.group(1) if title_match else ""
            compact_title = "".join(title.split())
            self._exact_titles.append(re.sub(r"(?:등|및.*|에관한.*)$", "", compact_title))
            # 한 조에서 나뉜 항 조각은 이어서 들어온다. 조 이름이 바뀌거나 원문 위치가 앞으로
            # 돌아가면(다음 문서) 다른 조로 센다.
            previous = self._chunks[index - 1] if index else None
            same_article = (
                previous is not None
                and article is not None
                and chunk.start > previous.start
                and self._article_numbers[index - 1] == self._article_numbers[index]
                and self._exact_titles[index - 1] == self._exact_titles[index]
            )
            self._articles.append(self._articles[-1] if same_article else index)
            self._title_units.append({
                compact_title[start:start + 2]
                for start in range(len(compact_title) - 1)
            })
            body = _search_text(chunk.text).lstrip()
            # 항 조각에도 붙는 조 제목을 걷어낸 뒤 첫 문장만 확인한다.
            heading = re.match(r"제[0-9]+조(?:의[0-9]+)?\s*[（(][^）)]+[）)]", body)
            if heading:
                body = body[heading.end():].lstrip()
            first_sentence = re.split(r"[.!?。\n]", body, maxsplit=1)[0]
            place = _place_name(chunk)
            self._graduate.append(any("대학원" in part for part in (title, first_sentence, place)))
            self._seasonal.append("계절수업" in "".join(place.split()))
            self._mentions_season.append(_SEASON_WORDS.search(_search_text(chunk.text)) is not None)
            counts = _term_counts(_search_text(chunk.text))
            # 절 이름도 조의 낱말로 센다. '수강신청 및 변경'은 계절수업 절에 있어도 본문에 그 말이 없다.
            for term in _term_counts(place):
                counts[term] = max(counts[term], _PLACE_COUNT)
            self._lengths.append(sum(counts.values()))
            for term, count in counts.items():
                self._postings[term].append((index, count))

        size = len(self._chunks)
        self._average_length = sum(self._lengths) / size if size else 0.0
        self._weights = {
            term: log1p((size - len(postings) + 0.5) / (len(postings) + 0.5))
            for term, postings in self._postings.items()
        }

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        *,
        title_hints: Collection[str] = (),
        per_article: int | None = None,
    ) -> list[RetrievedChunk]:
        """여러 조각은 일부에만 있는 검색 단위나 일치하는 조 번호로 찾는다.

        조각이 하나면 겹치는 검색 단위만으로 찾는다. `title_hints`는 물음의 종류를 나타내는 두 글자
        낱말('시기', '절차')이다. 질문의 주제와 이미 겹치는 제목에만 조금 더한다. `per_article`을
        주면 한 조에서 나온 항 조각을 그 수까지만 싣는다. 질문이 번호로 짚은 조는 제한하지 않는다.

        대학원과 계절수업의 조는 보통 학기의 학사과정과 제목이 같고 규칙이 다르다('성적평가', '수강신청
        및 변경'). 질문이 그곳을 말하지 않으면 점수를 절반으로 낮추고, 대학원을 말하면 대학원의 조를
        조금 앞당긴다. 계절학기를 물으면 그 말로는 계절수업 절을 고르기만 하고, 절 안의 순위는 나머지
        낱말로 매긴다.
        """
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        if per_article is not None and per_article < 1:
            raise ValueError("per_article must be at least 1")

        text = _search_text(query)
        article_numbers = set(_ARTICLE_NUMBER.findall(text))
        in_season = any(self._seasonal) and _SEASON_WORDS.search(text) is not None
        if in_season:
            text = _SEASON_WORDS.sub(" ", text)
        terms = _term_counts(text)
        size = len(self._chunks)
        if (
            size > 1
            and not in_season
            and not any(0 < len(self._postings.get(term, ())) < size for term in terms)
            and article_numbers.isdisjoint(self._article_numbers)
        ):
            return []

        scores = defaultdict(float)
        k1, b = 1.2, 0.75
        for term in terms:
            for index, count in self._postings.get(term, ()):
                length_ratio = self._lengths[index] / self._average_length
                denominator = count + k1 * (1 - b + b * length_ratio)
                scores[index] += self._weights[term] * count * (k1 + 1) / denominator

        query_units = {unit for (length, unit) in terms if length == 2}
        words = text.split()
        exact_queries = set(words)
        exact_queries.update(left + right for left, right in zip(words, words[1:]))
        graduate_query = any(word in text for word in ("대학원", "석사", "박사"))
        # 이미 찾은 후보 안에서만 제목의 주제 일치도를 반영한다.
        score_scale = max(scores.values(), default=0.0)
        if in_season:
            for index, seasonal in enumerate(self._seasonal):
                if seasonal:
                    scores[index] += score_scale * _SEASON_SHARE
                elif self._mentions_season[index] and index in scores:
                    scores[index] += score_scale * _SEASON_MENTION_SHARE
        for index in scores:
            overlap = query_units & self._title_units[index]
            if overlap:
                coverage = len(overlap) / len(query_units)
                scores[index] += score_scale * coverage
                if query_units <= self._title_units[index]:
                    scores[index] += score_scale
                if not self._title_units[index].isdisjoint(title_hints):
                    scores[index] += score_scale * _TITLE_HINT_SHARE
            if self._exact_titles[index] and self._exact_titles[index] in exact_queries:
                scores[index] += score_scale * _EXACT_TITLE_SHARE
            if self._graduate[index] and graduate_query:
                scores[index] += score_scale * _GRADUATE_SHARE
            elif self._graduate[index] or (self._seasonal[index] and not in_season):
                scores[index] *= 0.5

        ranked = sorted(
            scores,
            key=lambda index: (
                self._article_numbers[index] not in article_numbers,
                -scores[index],
                self._chunks[index].start,
            ),
        )
        if per_article is not None:
            taken = Counter()
            kept = []
            for index in ranked:
                asked = self._article_numbers[index] in article_numbers
                if asked or taken[self._articles[index]] < per_article:
                    taken[self._articles[index]] += 1
                    kept.append(index)
            ranked = kept
        return [
            RetrievedChunk(self._chunks[index], scores[index], rank)
            for rank, index in enumerate(ranked[:top_k], start=1)
        ]

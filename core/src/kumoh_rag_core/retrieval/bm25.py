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
# 계절학기를 가리키는 말. 규정은 '계절수업'이라고만 적지만 학생은 '하계학기', '여름 수업'이라고도 한다.
# 방학이라는 말로는 고르지 않는다.
_SEASON_WORDS = re.compile(
    r"(?:여름|겨울|하계|동계)?\s*계절(?:\s*(?:수업|학기))?"
    r"|(?:여름|겨울|하계|동계)\s*(?:학기|수업)"
)
# 계절학기를 물었을 때 계절수업 절의 모든 조에 더하는 몫(최고점 기준). 다른 절의 조가 제목까지 다 맞아도 받지
# 못하는 크기라서, 계절수업 절의 조가 늘 앞에 온다. 작게 두면 '대학원 계절학기'에 대학원의 조가 다섯 자리를 채운다.
_SEASON_SHARE = 4.0
# 다른 절에 있으면서 본문에 계절수업을 적은 조에 더하는 몫. 질문의 나머지 낱말이 이미 걸린 조에만 더한다.
# 순위를 매길 때 계절학기라는 말을 빼므로, 이 몫이 없으면 '겨울 계절을 들어 평점을 올리면 학사경고를 안 받나'의
# 답을 적은 학사경고 조를 놓친다.
_SEASON_MENTION_SHARE = 0.3
# 한 조에서 점수가 두 번째인 항이 이 자리 안에 있을 때만 그 조에서 먼저 실을 항을 다시 고른다. AI가 받는 후보의 수와 같다.
_PARAGRAPH_REACH = 5
# 대학원을 가리키는 말.
_GRADUATE_WORDS = re.compile(r"(?:대학원|석사|박사)(?:생|과정)*")
# 대학원을 물었을 때 대학원의 조에 더하는 몫. 이 몫이 없으면 '석사 졸업하려면 평점은 얼마 이상이어야 해'에
# 학사과정의 졸업 조들이 다섯 자리를 채운다. 질문의 나머지 낱말이 하나라도 걸린 조에만 더한다. 대학원이라는
# 말만 맞은 조에도 더하면 '대학원생 제적 기준'에서 제적을 적은 조를 밀어낸다.
_GRADUATE_SHARE = 0.3


@dataclass(frozen=True)
class RetrievedChunk:
    """입력 조각과 검색 점수, 1부터 시작하는 순위를 담는다."""

    chunk: ArticleChunk
    score: float
    rank: int


def _search_text(text: str) -> str:
    return normalize("NFKC", text).casefold()


def _term_counts(text: str) -> Counter[tuple[int, str]]:
    counts = Counter()
    for word in text.split():
        # 두 글자 낱말과 더 긴 낱말에서 나온 두 글자를 따로 센다.
        counts[1, word] += 1
        for start in range(len(word) - 1):
            counts[2, word[start:start + 2]] += 1
    return counts


def _two_letters(text: str) -> frozenset[str]:
    return frozenset(word[start:start + 2] for word in text.split() for start in range(len(word) - 1))


class BM25Retriever:
    """원문 한 건에서 나온 조각을 관련도 순으로 찾는다."""

    def __init__(self, chunks: Iterable[ArticleChunk]) -> None:
        self._chunks = tuple(chunks)
        self._article_numbers = []
        self._title_units = []
        self._student_units = []
        self._paragraph_units = []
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
            # 조가 놓인 절의 이름. 절이 없으면 장의 이름이다. 바깥 장의 이름에는 옆 절의 주제까지 들어 있어 보지 않는다.
            place = "".join(_search_text("".join(chunk.headings[-1:])).split())
            self._graduate.append(any("대학원" in part for part in (title, first_sentence, place)))
            self._seasonal.append("계절수업" in place)
            self._mentions_season.append(_SEASON_WORDS.search(_search_text(chunk.text)) is not None)
            self._student_units.append([_two_letters(_search_text(words)) for words in chunk.student_words])
            # 나뉜 조의 첫 조각에 적어 둔 말은 조 전체를 가리킨다. 어느 항에 답이 있는지 말해 주지 않으므로 여기서는 뺀다.
            paragraph_words = chunk.student_words if same_article else ()
            self._paragraph_units.append(_two_letters(_search_text("\n".join((chunk.text, *paragraph_words)))))
            counts = _term_counts(_search_text("\n".join((chunk.text, *chunk.student_words))))
            self._lengths.append(sum(counts.values()))
            for term, count in counts.items():
                self._postings[term].append((index, count))

        self._known_units = frozenset().union(
            *self._title_units, *(units for phrases in self._student_units for units in phrases)
        )
        size = len(self._chunks)
        self._average_length = sum(self._lengths) / size if size else 0.0
        self._weights = {
            term: log1p((size - len(postings) + 0.5) / (len(postings) + 0.5))
            for term, postings in self._postings.items()
        }

    def _lead_paragraph_first(self, ranked: list[int], query_units: Collection[str]) -> None:
        """가장 앞선 조가 항마다 나뉘어 있으면 그 조의 맨 앞자리에 실을 항을 다시 고른다. 다른 조의 자리는 그대로다.

        점수는 짧은 글에 후해서, 큰 원칙을 길게 적은 항이 곁가지를 적은 짧은 항에 밀린다. 「복수전공은 몇 학점」에
        이수학점을 적은 제1항이 아니라 겹치는 과목을 적은 제3항과 제4항이 실렸다. 한 조 안에서는 질문의 글자쌍을 더 많이
        담은 항을, 똑같이 담았으면 앞의 항을 먼저 싣고, 밀려난 항은 바로 다음 자리에 둔다. 학생이 쓰는 말은 둘째 항부터
        그 항에 적어 둔 것만 함께 센다. 첫 항에 적어 둔 말까지 세면 '상대평가 비율'에 비율을 적은 제2항이 밀린다.

        그 조에서 점수가 두 번째인 항이 앞쪽 `_PARAGRAPH_REACH`자리에 들지 못했으면, 점수가 가장 높은 항이 뚜렷이 앞선 것이라 그대로 둔다.
        """

        if not ranked:
            return
        article = self._articles[ranked[0]]
        places = [place for place, index in enumerate(ranked) if self._articles[index] == article]
        if len(places) < 2 or places[1] >= _PARAGRAPH_REACH:
            return
        held = {
            ranked[place]: sum(self._weights[2, unit] for unit in sorted(query_units & self._paragraph_units[ranked[place]]))
            for place in places
        }
        # 더하는 차례에 따라 끝자리가 달라져도 똑같이 담은 항은 같게 본다.
        lead = min(held, key=lambda index: (-round(held[index], 6), self._chunks[index].start))
        for place, index in zip(places, [lead, *(index for index in held if index != lead)]):
            ranked[place] = index

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        *,
        title_hints: Collection[str] = (),
        asked_words: Collection[Collection[str]] = (),
        per_article: int | None = None,
        favour_graduate: bool = True,
    ) -> list[RetrievedChunk]:
        """여러 조각은 일부에만 있는 검색 단위나 일치하는 조 번호로 찾는다.

        조각이 하나면 겹치는 검색 단위만으로 찾는다. `title_hints`는 물음의 종류를 나타내는 두 글자
        낱말('시기', '절차')이다. 질문의 주제와 이미 겹치는 제목에만 조금 더한다. `per_article`을
        주면 한 조에서 나온 항 조각을 그 수까지만 싣는다. 질문이 번호로 짚은 조는 제한하지 않는다.

        `asked_words`는 질문의 줄마다 있던 낱말이다. 비슷한말처럼 부르는 쪽이 `query`에 더한 말은 넣지 않는다. 한 줄의
        낱말이 둘 이상이고 조각에 적어 둔 학생의 말(`student_words`) 하나에 모두 들어 있으면 그 조각을 앞에 둔다. 조 제목도
        그런 말 하나로 센다. 세지 않으면 '졸업 요건'에 제목이 '졸업요건'인 조가 '졸업요건 확인'이라고 적은 조에 밀린다. 본문만
        겹친 것으로 세면 '수강신청 최대 학점'에 제목이 '수강신청 …'인 조들이 다섯 자리를 채운다. 그 말이 질문과 같으면
        제목이 질문과 같은 조만큼 더하고, 질문에 없던 말이 섞여 있을수록 덜 더한다. '재수강 취소'를 물었는데 '재수강해서
        학고 취소'라고 적은 조가 '재수강 신청 취소'라고 적은 조보다 앞에 오지 않게 한다.

        대학원과 계절수업의 조는 보통 학기의 학사과정과 제목이 같고 규칙이 다르다('성적평가', '수강신청
        및 변경'). 질문이 그곳을 말하지 않으면 점수를 절반으로 낮추고, 대학원을 말하면 대학원의 조를
        조금 앞당긴다. 학부생이 대학원을 함께 말한 질문이면 부르는 쪽이 `favour_graduate`를 거짓으로 주고, 그때는 앞당기지도
        낮추지도 않는다. 계절학기를 물으면 그 말로는 계절수업 절을 고르기만 하고, 절 안의 순위는 나머지
        낱말로 매긴다.

        가장 앞선 조가 항마다 나뉘어 있으면 그 조에서 먼저 실을 항을 다시 고른다(`_lead_paragraph_first`).

        장·절의 이름은 이 두 곳을 가리는 데만 쓰고 조의 낱말로 세지 않는다. 세면 이름이 '휴학'인 절의
        짧은 조들이 한꺼번에 올라와, 휴학을 자세히 적은 학칙의 조를 다섯 자리 밖으로 밀어낸다.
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
        # 대학원을 가리키는 말을 뺀 나머지 낱말이 걸린 조.
        beyond_graduate = set()
        other_terms = _term_counts(_GRADUATE_WORDS.sub(" ", text))
        k1, b = 1.2, 0.75
        for term in terms:
            if term in other_terms:
                beyond_graduate.update(index for index, _ in self._postings.get(term, ()))
            for index, count in self._postings.get(term, ()):
                length_ratio = self._lengths[index] / self._average_length
                denominator = count + k1 * (1 - b + b * length_ratio)
                scores[index] += self._weights[term] * count * (k1 + 1) / denominator

        query_units = {unit for (length, unit) in terms if length == 2}
        asked_lines = []
        for line in asked_words:
            asked = _search_text(" ".join(line))
            if in_season:
                asked = _SEASON_WORDS.sub(" ", asked)
            units = _two_letters(asked)
            # 어느 말에도 없는 글자가 있는 줄은 여기서 뺀다. 줄이 많은 글에서 조각마다 다시 견주지 않게 한다.
            if units and len(set(asked.split())) > 1 and units <= self._known_units:
                asked_lines.append(units)
        words = text.split()
        exact_queries = set(words)
        exact_queries.update(left + right for left, right in zip(words, words[1:]))
        graduate_query = _GRADUATE_WORDS.search(text) is not None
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
            said = max((
                len(asked) / len(units)
                for asked in asked_lines
                for units in (self._title_units[index], *self._student_units[index])
                if asked <= units
            ), default=0.0)
            if overlap and query_units <= self._title_units[index]:
                scores[index] += score_scale * 2
            elif said:
                scores[index] += score_scale * (1 + said)
            elif overlap:
                scores[index] += score_scale * len(overlap) / len(query_units)
            if overlap and not self._title_units[index].isdisjoint(title_hints):
                scores[index] += score_scale * _TITLE_HINT_SHARE
            if self._exact_titles[index] and self._exact_titles[index] in exact_queries:
                scores[index] += score_scale * _EXACT_TITLE_SHARE
            if self._graduate[index] and graduate_query:
                if favour_graduate and index in beyond_graduate:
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
            self._lead_paragraph_first(ranked, query_units)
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

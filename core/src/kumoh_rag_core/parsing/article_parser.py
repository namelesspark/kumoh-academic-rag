"""Parse regulation markers without changing source offsets."""

import re
from dataclasses import dataclass, field


@dataclass
class ArticleNode:
    level: str
    label: str
    article_path: str
    start: int
    end: int
    children: list["ArticleNode"] = field(default_factory=list)
    # 조가 놓인 장과 절의 이름. 바깥 장부터 적는다. 장·절이 없는 문서와 부칙의 조는 비어 있다.
    headings: tuple[str, ...] = ()


# 조 제목 바로 뒤에는 빈칸이나 줄 끝이 온다. 「제5조(별빛 반납)에 따라」처럼 다른 조를 가리키는 줄을 제목으로 읽지 않기 위해서다.
# 법 이름을 여는 낫표(「)만은 빈칸 없이 붙어도 받는다. 받지 않으면 그 조가 앞 조에 묻혀, 물어도 찾지 못한다.
_MARKER = re.compile(
    r"^(?:\A\ufeff)?[^\S\r\n]*(?:"
    r"(?P<heading>"
    r"제[0-9]+[장절](?:의[0-9]+)?(?=\s|\(|$)"
    r"|(?:"
    r"부[^\S\r\n]*칙(?:[^\S\r\n]*(?:<[^<>\r\n]+>|\([^()\r\n]+\)))?"
    r"|제[0-9]+조(?:의[0-9]+)?[^\S\r\n]+삭제(?:[^\S\r\n]*<[^<>\r\n]+>)?"
    r")[^\S\r\n]*(?=\r?\n|\Z)"
    r")"
    r"|(?P<article>제[0-9]+조(?:의[0-9]+)?\([^()\r\n]+\))(?=\s|「|$)"
    r"|(?P<paragraph>[①-⑳])"
    r"|(?P<item>[1-9][0-9]{0,2}\.)(?![0-9])"
    r")",
    re.MULTILINE,
)
_DEPTH = {"heading": 0, "article": 1, "paragraph": 2, "item": 3}
_LINE = re.compile(r"[^\r\n]*")
# 장·절 제목 줄의 끝에 붙는 개정 표시. 이름이 아니므로 뗀다.
_REVISION_MARKS = re.compile(r"(?:\s*(?:<[^<>]*>|\([^()]*[0-9]{4}\.[^()]*\)))+\s*$")


def _headings_after(line: str, current: tuple[str, ...]) -> tuple[str, ...]:
    """경계 줄 하나를 지난 뒤의 장·절 이름을 돌려준다.

    장은 앞의 장과 절을 모두 바꾸고, 절은 같은 장 안에서 절만 바꾼다. 부칙은 장·절 밖이다.
    삭제된 조의 줄과, 「제2절에 따른다.」처럼 마침표로 끝나는 본문 줄은 자리를 바꾸지 않는다.
    """
    name = " ".join(_REVISION_MARKS.sub("", line).split())
    if name.startswith("부"):
        return ()
    kind = re.match(r"제[0-9]+([장절])", name)
    if kind is None or name.endswith("."):
        return current
    if kind.group(1) == "장":
        return (name,)
    return (*(place for place in current if re.match(r"제[0-9]+장", place)), name)


def parse_articles(text: str) -> list[ArticleNode]:
    """Return article trees whose spans are half-open character offsets."""
    articles: list[ArticleNode] = []
    opened: list[ArticleNode] = []
    headings: tuple[str, ...] = ()

    def close_nodes(depth: int, boundary: int) -> None:
        if not opened or _DEPTH[opened[-1].level] < depth:
            return
        # All nodes closed here share the same last non-whitespace character.
        while boundary > opened[-1].start and text[boundary - 1].isspace():
            boundary -= 1
        while opened and _DEPTH[opened[-1].level] >= depth:
            opened.pop().end = boundary

    for marker in _MARKER.finditer(text):
        level = marker.lastgroup
        start = marker.start(level)
        close_nodes(_DEPTH[level], start)
        if level == "heading":
            headings = _headings_after(_LINE.match(text, start).group(), headings)
            continue
        if level != "article" and not opened:
            continue

        label = marker.group(level)
        parent = opened[-1] if opened else None
        path = f"{parent.article_path} {label}" if parent else label
        node = ArticleNode(level, label, path, start, start + len(label), headings=headings)
        (parent.children if parent else articles).append(node)
        opened.append(node)

    close_nodes(0, len(text))
    return articles

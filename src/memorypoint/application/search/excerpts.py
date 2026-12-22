"""Locate search evidence without synthesizing or rewriting source text."""

import re
from bisect import bisect_left, bisect_right

from memorypoint.domain.lexical import folded, identifiers, terms

from .config import EXCERPT_CHARS
from .hybrid import Query
from .passages import BOUNDARY

LINE_BREAK = re.compile(r"\n")
WORD_BREAK = re.compile(r"\s+")
LIST_ITEM = re.compile(r"[ \t]*(?:[-*+]|\d+[.)])[ \t]+")


def heading_end(text: str, section: str) -> int:
    """Skip a leading Markdown or Word heading only when its label survives."""
    if not section:
        return 0
    line, _, rest = text.lstrip().partition("\n")
    title = re.sub(r"^#{1,6}[ \t]+", "", line.strip())
    title = re.sub(r"[ \t]+#+$", "", title)
    if not title or not (section == title or section.endswith(" / " + title)):
        return 0
    underline, _, following = rest.partition("\n")
    if re.fullmatch(r"=+|-+", underline.strip()):
        rest = following
    return len(text) - len(rest.lstrip("\r\n"))


def table_body_start(text: str, section: str) -> int:
    """Markdown stores column names in the section, including on later windows."""
    columns, _, rest = text.lstrip().partition("\n")
    if not columns or not section.endswith(columns.strip()):
        return 0
    separator, _, rows = rest.partition("\n")
    if not rows or not re.fullmatch(r"[|:\s-]+", separator):
        return 0
    return len(text) - len(rows)


def anchor(text: str, query: Query) -> range | None:
    """Locate the evidence in original source coordinates, before cropping."""
    normalized = folded(text)
    literals = (query.exact, *query.phrases, *identifiers(folded(query.text)))
    span: range | None
    for phrase in literals:
        if phrase and (position := normalized.find(phrase)) >= 0:
            span = range(position, position + len(phrase))
            break
    else:
        span = _term_span(normalized, query)
        if span is None:
            return None
    if folded(text[span.start : span.stop]) == normalized[span.start : span.stop]:
        return span

    # Case folding and NFKC can change the length of a source prefix.
    def prefix_length(end: int) -> int:
        return len(folded(text[:end]))

    offsets = range(len(text) + 1)
    start = bisect_right(offsets, span.start, key=prefix_length) - 1
    end = bisect_left(offsets, span.stop, key=prefix_length)
    return range(start, end)


def _term_span(text: str, query: Query) -> range | None:
    """Break equal coverage in favor of query terms inside technical names."""
    best: range | None = None
    score = (0, False)
    start = 0
    for end in [*(m.end() for m in BOUNDARY.finditer(text)), len(text)]:
        sentence = text[start:end]
        words = {w for w in terms(sentence) if w in query.words and w in sentence}
        if words:
            technical = any(
                words.intersection(terms(name)) for name in identifiers(sentence)
            )
            rank = len(words), technical
            if rank > score:
                positions = [(sentence.index(w), len(w)) for w in words]
                best = range(
                    start + min(pos for pos, _ in positions),
                    start + max(pos + size for pos, size in positions),
                )
                score = rank
        start = end
    return best


def _whole_units(
    text: str, match: range, breaks: re.Pattern[str], limit: int
) -> tuple[int, int] | None:
    """Start with the complete matching unit, then add contiguous context."""
    cuts = [0, *(m.end() for m in breaks.finditer(text)), len(text)]
    first = bisect_right(cuts, match.start) - 1
    last = bisect_left(cuts, match.stop)
    if cuts[last] - cuts[first] > limit:
        return None
    while last + 1 < len(cuts) and cuts[last + 1] - cuts[first] <= limit:
        last += 1
    while first and cuts[last] - cuts[first - 1] <= limit:
        first -= 1
    return cuts[first], cuts[last]


def excerpt(
    text: str,
    match: range,
    limit: int = EXCERPT_CHARS,
    *,
    by_line: bool = False,
) -> str:
    """Keep matching text inside a verbatim quotation, marking omitted edges."""
    if len(text) <= limit:
        return text
    width = limit - 2
    if len(match) > width:
        if len(match) <= limit:
            # The document header already marks a partial read. A literal
            # filling the entire allowance takes priority over edge markers.
            return text[match.start : match.stop]
        match = range(match.start, match.start + 1)
    line_start = text.rfind("\n", 0, match.start) + 1
    units: tuple[re.Pattern[str], ...]
    if by_line:
        units = (LINE_BREAK, WORD_BREAK)
    elif LIST_ITEM.match(text, line_start):
        units = (LINE_BREAK, BOUNDARY, WORD_BREAK)
    else:
        units = (BOUNDARY, WORD_BREAK)
    for breaks in units:
        window = _whole_units(text, match, breaks, width)
        if window is not None:
            start, end = window
            break
    else:
        # A single identifier or unbroken sequence can exceed the allowance.
        start = min(match.start, len(text) - width)
        end = start + width
    fragment = text[start:end]
    fragment = fragment.strip("\r\n") if by_line else fragment.strip()
    return ("…" if start else "") + fragment + ("…" if end < len(text) else "")

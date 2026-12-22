"""Share one response budget across the ranked knowledge and evidence lists."""

from collections.abc import Callable

from memorypoint.application.search import EXCERPT_CHARS, Hit, RecordMatches, Results

from .archive import quotation_cost

COMPACT_EXCERPT_CHARS = 160
# Compare shorter ranked pages when references cost more than the quotes.
ARCHIVE_CONTENT_TARGET = 0.50
RESPONSE_CHARS = 5_000


def fit_response(
    records: RecordMatches,
    archive: Results,
    render: Callable[[int, list[str]], str],
) -> str:
    """Trade breadth for longer top quotations only when they add evidence."""
    knowledge = len(records.hits)
    previews: list[str] = []
    for hit in archive.hits:
        match_size = len(hit.match) if hit.match else 0
        limit = min(EXCERPT_CHARS, max(COMPACT_EXCERPT_CHARS, match_size + 2))
        previews.append(hit.preview(limit))
    while True:
        page = render(knowledge, previews)
        if len(page) <= RESPONSE_CHARS:
            break
        # Reserve one result from each channel when both are present.
        if len(previews) <= 1:
            if not knowledge:
                raise ValueError("An archive excerpt exceeds the search page limit.")
            knowledge -= 1
        elif knowledge <= 1:
            previews.pop()
        else:
            record = records.hits[knowledge - 1]
            hit = archive.hits[len(previews) - 1]
            if record.topic or record.score >= hit.score + int(hit.exact):
                previews.pop()
            else:
                knowledge -= 1
    if not previews:
        return page

    fixed_chars = len(render(knowledge, []))
    best = previews
    most_text = -1
    while previews:
        # Removing an entry can add a continuation or change shared headers.
        if len(page) <= RESPONSE_CHARS:
            expanded = previews.copy()
            spare = _expand(archive.hits, expanded, RESPONSE_CHARS - len(page))
            quoted = sum(len(quote.strip("…")) for quote in expanded)
            if quoted > most_text:
                most_text = quoted
                best = expanded
            archive_chars = RESPONSE_CHARS - spare - fixed_chars
            if quoted >= ARCHIVE_CONTENT_TARGET * archive_chars:
                break
        previews = previews[:-1]
        page = render(knowledge, previews)
    return render(knowledge, best)


def _expand(
    hits: list[Hit],
    previews: list[str],
    spare: int,
) -> int:
    """Grow previews in rank order and return the unused character budget."""
    for index, current in enumerate(previews):
        if not spare:
            break
        hit = hits[index]
        limit = min(EXCERPT_CHARS, len(current) + spare)
        cost = quotation_cost(hit, current)
        while limit > COMPACT_EXCERPT_CHARS:
            longer = hit.preview(limit)
            if len(longer) <= len(current):
                break
            growth = quotation_cost(hit, longer) - cost
            if growth <= spare:
                previews[index] = longer
                spare -= growth
                break
            limit = min(len(longer) - 1, limit - (growth - spare))
    return spare

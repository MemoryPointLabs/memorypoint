"""Page verified sources and build navigation independently of the index format."""

from memorypoint.application.archive_models import OutlineEntry, Reading
from memorypoint.interfaces.search_index.reading import IndexedReading, open_readings
from memorypoint.interfaces.search_index.source import Source

PAGE_CHARS = 32_000


def read_many(sources: list[Source], identities: list[str]) -> dict[str, Reading]:
    with open_readings(sources, identities) as documents:
        return {identity: _reading(doc) for identity, doc in documents.items()}


def _outline(doc: IndexedReading) -> tuple[OutlineEntry, ...]:
    """Group adjacent blocks under one heading and retain connector offsets."""
    sections: list[tuple[int, str]] = []
    offset = 0
    for size, section in doc.sections():
        if not sections or sections[-1][1] != section:
            sections.append((offset, section))
        offset += size
    entries = []
    for i, (position, title) in enumerate(sections):
        end = sections[i + 1][0] if i + 1 < len(sections) else offset
        if end > position:
            entries.append(
                OutlineEntry(reference=doc.citation.span(position, end), title=title)
            )
    return tuple(entries)


def _reading(doc: IndexedReading) -> Reading:
    citation = doc.citation
    if doc.outline:
        return Reading(
            citation=citation,
            path=doc.path,
            modified=doc.modified,
            metadata=doc.metadata,
            text="",
            section="",
            location="outline",
            navigation={},
            links=(),
            outline=_outline(doc),
        )
    start = doc.start
    total = doc.length()
    stop = doc.end or total
    if not 0 <= start < stop <= total:
        raise ValueError(
            f"Invalid text coordinates for {citation.path}: {start}–{stop}"
        )
    finish = min(stop, start + PAGE_CHARS)
    page = doc.read(start, finish)
    refs = {}
    if finish < stop:
        refs["continue"] = citation.span(finish, doc.end)
    if doc.end and page.section:
        a, b = doc.section_bounds(start, total, page.section)
        if (a, b) != (start, stop) and (a, b) != (0, total) and b >= stop:
            refs["section"] = citation.span(a, b)
    if total > PAGE_CHARS and any(section for _, section in doc.sections()):
        refs["outline"] = citation.handle + ".toc"
    return Reading(
        citation=citation,
        path=doc.path,
        modified=doc.modified,
        metadata=doc.metadata,
        text=page.text,
        section=page.section if doc.end else "",
        location=page.location,
        navigation=refs,
        links=doc.links_in(page.text),
    )

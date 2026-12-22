"""Project stored knowledge onto the same passage and term indexes as documents."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from memorypoint.domain.lexical import folded, projection
from memorypoint.domain.records.models import Record
from memorypoint.interfaces.search_index.passages import PassageIndex
from memorypoint.interfaces.search_index.records import (
    pending_passages,
    record_passages,
)
from memorypoint.interfaces.search_index.source import RecordSource

from .excerpts import anchor, excerpt
from .hybrid import Query, scores
from .passages import INDEXING
from .record_fields import (
    body,
    content,
    metadata_fields,
    project_record,
    revision,
    strings,
)


@dataclass(frozen=True)
class Evidence:
    """An excerpt of a public field addressable by get_record."""

    pointer: str
    text: str


@dataclass(frozen=True)
class PassageMatch:
    """Coordinates in the same revision and content projection as the index."""

    score: float
    start: int
    end: int

    def evidence(self, record: Record, query: Query) -> Evidence | None:
        """Prefer a literal or well-covered field, then the strongest semantic span."""
        best = (False, 0, 0)
        selected: tuple[str, str, int] | None = None
        for pointer, text, overlap, offset in self._fields(record):
            literal = query.matches_exactly(text) or any(
                phrase in folded(text) for phrase in query.phrases
            )
            coverage = len(query.words.intersection(projection(text).split()))
            rank = literal, coverage, overlap
            if rank > best:
                best = rank
                selected = pointer, text, offset
        if selected is None:
            return None
        pointer, text, offset = selected
        if pointer in {"/statement", "/title"}:
            return None
        match = anchor(text, query) or range(offset, offset + 1)
        return Evidence(pointer, excerpt(text, match))

    def _fields(self, record: Record) -> Iterator[tuple[str, str, int, int]]:
        # The title and metadata are indexed on every span. Body fields are
        # separated by one newline and can extend across multiple spans.
        yield "/title", record["title"], 0, 0
        start = 0
        for pointer, text in content(record):
            end = start + len(text)
            overlap = min(self.end, end) - max(self.start, start)
            if overlap > 0:
                yield pointer, text, overlap, max(0, self.start - start)
            start = end + 1
        for pointer, text in metadata_fields(record):
            yield pointer, text, 0, 0


def record_scores(
    source: RecordSource,
    records: Mapping[str, Record],
    query: Query,
    warnings: list[str],
) -> dict[str, PassageMatch]:
    """Never serve a removed or changed record from a previous checkout."""
    if query.phrases == (query.exact,):
        # A pasted quote can span index windows or start mid-token. The live
        # snapshot already contains every eligible field, including metadata.
        return {
            key: PassageMatch(1.0, 0, len(body(record)))
            for key, record in records.items()
            if any(query.exact in folded(text) for text in strings(record))
        }
    if not query.words:
        return {}
    current = {key: revision(record) for key, record in records.items()}
    ranked: dict[str, PassageMatch] = {}
    previous_warnings = len(warnings)
    if source.indexed():
        try:
            with record_passages(
                source, current, warnings, semantic=not query.phrases
            ) as (db, indexed):
                ranked = _best_passages(db, query, indexed, source.store, warnings)
                for key, _, _ in indexed.values():
                    current.pop(key, None)
        except OSError as error:
            warnings.append(f"{source.store}: {error}")

    # A save, checkout or first search can precede the background writer.
    # Search just the missing revisions with the same FTS projection, without
    # waiting for inference or writing to the background worker's index.
    if current:
        if not query.phrases and len(warnings) == previous_warnings:
            warnings.append(
                f"{source.store}: recent records awaiting semantic indexing"
            )
        pending = (
            (key, project_record(records[key], stamp)) for key, stamp in current.items()
        )
        with pending_passages(pending, INDEXING) as (db, indexed):
            ranked.update(_best_passages(db, query, indexed, source.store, warnings))
    return ranked


def _best_passages(
    db: PassageIndex,
    query: Query,
    indexed: dict[int, tuple[str, int, int]],
    store: str,
    warnings: list[str],
) -> dict[str, PassageMatch]:
    """One long procedure consumes just one slot regardless of matching steps."""
    if not indexed:
        return {}
    matches = scores(
        db,
        query,
        len(indexed),
        store,
        warnings,
        eligible=set(indexed),
    )
    best: dict[str, PassageMatch] = {}
    for row, (score, _) in matches.items():
        key, start, end = indexed[row]
        previous = best.get(key)
        if previous is None or (score, -start) > (previous.score, -previous.start):
            best[key] = PassageMatch(score, start, end)
    return best

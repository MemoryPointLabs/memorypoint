"""Filter current versions and group hybrid hits by exact topic membership."""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from memorypoint.domain.knowledge import Lifecycle
from memorypoint.domain.knowledge.warnings import RecordWarning
from memorypoint.domain.lexical import folded
from memorypoint.domain.records.ids import short_id
from memorypoint.domain.records.models import Record
from memorypoint.domain.records.topics import topic_key, topics
from memorypoint.interfaces.search_index.source import RecordSource

from .config import RECORD_LIMIT
from .hybrid import Query
from .record_fields import strings
from .record_index import Evidence, PassageMatch, record_scores


@dataclass(frozen=True)
class RecordHit:
    """One eligible knowledge record with its best independent evidence."""

    record: Record
    score: float
    topic: bool = False
    evidence: Evidence | None = None
    warnings: tuple[RecordWarning, ...] = ()
    expired: bool = False


@dataclass(frozen=True)
class RecordMatches:
    """Relevance order determines admission before display grouping by kind."""

    hits: list[RecordHit]
    filenames: set[str]
    total: int


def _eligible(
    lifecycle: Lifecycle, kinds: list[str], states: list[str]
) -> list[Record]:
    return [
        record
        for record in lifecycle.records
        if (not kinds or record["kind"] in kinds)
        and lifecycle.states[record["id"]] in (states or ["active"])
    ]


def _newest(records: list[Record]) -> list[Record]:
    return sorted(
        records,
        key=lambda record: (record["created_at"], record["id"]),
        reverse=True,
    )


def topic_matches(
    lifecycle: Lifecycle,
    query: Query,
    kinds: list[str],
    states: list[str],
    sources: Iterable[RecordSource],
    warnings: list[str],
) -> RecordMatches:
    """Apply the shared record budget across stores, kinds and topic groups."""
    candidates = _eligible(lifecycle, kinds, states)
    if not query.text:
        recent = _newest(candidates)[:RECORD_LIMIT]
        return RecordMatches(
            [RecordHit(record, 0.0) for record in recent], set(), len(candidates)
        )

    by_store: dict[str, dict[str, Record]] = defaultdict(dict)
    for record in candidates:
        identity = record["id"]
        by_store[identity.partition("~")[0]][identity] = record

    passages: dict[str, PassageMatch] = {}
    for source in sources:
        if store_records := by_store.get(source.store):
            passages.update(record_scores(source, store_records, query, warnings))

    scores = {identity: match.score for identity, match in passages.items()}
    literal = query.text.strip('"')
    key = topic_key(literal)
    tagged: set[str] = set()
    exact: set[str] = set()
    for record in candidates:
        identity = record["id"]
        if key and key in topics(record):
            tagged.add(identity)
        if literal in (identity, short_id(identity)):
            scores[identity] = 4.0
        elif folded(record["title"]) == query.exact:
            scores[identity] = 3.0
        elif identity in scores and query.matches_exactly(*strings(record)):
            scores[identity] += 1.0
        elif (
            not query.phrases
            and len(query.words) > 1
            and query.matches_exactly(record["statement"])
        ):
            scores[identity] = 1.0
        elif identity in tagged:
            scores.setdefault(identity, 1.0)
        else:
            continue
        exact.add(identity)

    # Links support a match, never introduce an unverified or hidden record.
    linked = {
        other
        for identity in exact
        for other in lifecycle.by_id[identity].get("related") or []
    }
    for identity in scores:
        record = lifecycle.by_id[identity]
        if identity in linked or exact.intersection(record.get("related") or []):
            scores[identity] += 0.10
    ranked = sorted(
        scores,
        key=lambda identity: (
            identity in tagged,
            scores[identity],
            lifecycle.by_id[identity]["created_at"],
            identity,
        ),
        reverse=True,
    )
    selected: list[RecordHit] = []
    for identity in ranked[:RECORD_LIMIT]:
        record = lifecycle.by_id[identity]
        passage = passages.get(identity)
        evidence = passage.evidence(record, query) if passage else None
        selected.append(
            RecordHit(record, scores[identity], identity in tagged, evidence)
        )
    filenames = _exact_filename_matches(literal, [hit.record for hit in selected])
    return RecordMatches(selected, filenames, len(ranked))


def _exact_filename_matches(query: str, shown: list[Record]) -> set[str]:
    """Mark literal basenames when other visible records match only query words."""
    if len(shown) < 2 or not re.fullmatch(r"[\w+-]*(?:\.[\w+-]+)+", query):
        return set()
    # A path separator can precede the basename. A sentence-ending period can
    # follow it, whereas another extension or a child path continues the name.
    basename = re.compile(
        r"(?<![\w.+-])" + re.escape(query) + r"(?![\w+/\\-]|\.[\w.+-])"
    )
    matches = {
        record["id"]
        for record in shown
        if any(basename.search(text) for text in strings(record))
    }
    return matches if len(matches) < len(shown) else set()

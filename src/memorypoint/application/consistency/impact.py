"""Find records to review and explain each match without deciding validity."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from memorypoint.domain.knowledge import Lifecycle
from memorypoint.domain.knowledge.related import incoming_citations
from memorypoint.domain.lexical import folded, normalize_text, terms
from memorypoint.domain.records.models import Record, RecordContent
from memorypoint.domain.records.profile import same_entity
from memorypoint.domain.records.scope import applies
from memorypoint.domain.records.time import boundary


@dataclass(frozen=True)
class Reason:
    """First review trigger, with the matching terms or cited version IDs."""

    label: Literal[
        "cites a changed version",
        "same entity",
        "same fact key",
        "same title",
        "mentioned entity",
        "similar wording",
    ]
    evidence: tuple[str, ...] = ()
    citations: tuple[tuple[str, str], ...] = ()


def _shares_scope(a: RecordContent, b: RecordContent) -> bool:
    return any(
        applies(left["scopes"], left.get("exclusions") or [], path.removeprefix("./"))
        for left, right in ((a, b), (b, a))
        for path in right["scopes"]
    )


def _text(record: RecordContent) -> str:
    return " ".join(
        [record["title"], record["statement"], *(record.get("steps") or [])]
    )


def candidate_reasons(
    lifecycle: Lifecycle,
    changes: Iterable[RecordContent],
    targets: list[Record],
    entities: list[str],
) -> dict[str, Reason]:
    """Match explicit dependencies even across scopes, and subjects within scopes."""
    excluded = {record["id"] for record in targets}
    # A scheduled chain may deliver both the current and the pending version.
    # Only its latest version can accept another replacement.
    incoming: dict[str, list[tuple[str, str]]] = {}
    for key, cited in incoming_citations(lifecycle, targets).items():
        record = lifecycle.by_id[key]
        for successor in lifecycle.successors(record):
            record = successor
        if record["state"] == "active" and record["id"] not in excluded:
            incoming.setdefault(record["id"], []).extend(
                (key, other) for other in cited
            )
    found = {
        key: Reason("cites a changed version", citations=tuple(citations))
        for key, citations in incoming.items()
    }
    hints = sorted({folded(entity.strip()) for entity in entities if entity.strip()})
    proposed = list(changes)
    for subject in [*targets, *proposed]:
        end = subject.get("effective_until")
        if end and boundary(end, end=True) <= lifecycle.at:
            continue
        title = normalize_text(subject["title"])
        words = set(terms(_text(subject)))
        for candidate in lifecycle.delivered:
            key = candidate["id"]
            if candidate["state"] != "active" or key in excluded or key in found:
                continue
            if not _shares_scope(subject, candidate):
                continue
            if same_entity(subject, candidate):
                found[key] = Reason(
                    "same entity", (subject["entity_type"], subject["entity_name"])
                )
            elif (
                (subject_key := subject.get("key"))
                and (candidate_key := candidate.get("key"))
                and normalize_text(subject_key) == normalize_text(candidate_key)
            ):
                found[key] = Reason("same fact key", (subject_key,))
            elif title == normalize_text(candidate["title"]):
                found[key] = Reason("same title", (subject["title"],))
            else:
                text = _text(candidate)
                if hints:
                    haystack = folded(text)
                    mentioned = tuple(h for h in hints if h in haystack)
                    if mentioned:
                        found[key] = Reason("mentioned entity", mentioned)
                        continue
                other = set(terms(text))
                common = words & other
                if len(common) >= 3 and 2 * len(common) >= len(words | other):
                    # Search also indexes encoded identifiers; show readable terms.
                    visible = folded(text)
                    evidence = tuple(w for w in sorted(common) if w in visible)
                    found[key] = Reason("similar wording", evidence)
    return found

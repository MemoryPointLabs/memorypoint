"""Review the versions named by related without treating them as dependencies."""

import hashlib
import json

from memorypoint.domain.records.integrity import knowledge_hash
from memorypoint.domain.records.models import Record

from .lifecycle import Lifecycle


def with_initial_review(record: Record, lifecycle: Lifecycle) -> Record:
    """Creation establishes the initial link baseline without a metadata edit."""
    return {
        **record,
        "marks": {"related_review": dict(related_snapshot(record, lifecycle))},
    }


def related_snapshot(record: Record, lifecycle: Lifecycle) -> dict[str, str]:
    """Fingerprint linked knowledge and its successors, excluding review metadata.

    Confirming either record must not cause another review by itself. Knowledge,
    replacement and validity changes do; links keep their original version IDs.
    """
    return {
        identity: linked_fingerprint(identity, lifecycle)
        for identity in record.get("related") or []
    }


def linked_fingerprint(identity: str, lifecycle: Lifecycle) -> str:
    target = lifecycle.by_id.get(identity)
    versions = [] if target is None else [target, *lifecycle.successors(target)]
    contents = [
        {
            "id": version["id"],
            "knowledge": knowledge_hash(version),
            "state": lifecycle.states[version["id"]],
            "in_effect": version["id"] in lifecycle.in_effect,
        }
        for version in versions
    ]
    text = json.dumps(contents, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def related_changes(record: Record, lifecycle: Lifecycle) -> list[str]:
    """Linked IDs needing a review, never a verdict that this record is invalid."""
    previous = (record.get("marks") or {}).get("related_review")
    if previous is not None and (
        not isinstance(previous, dict)
        or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in previous.items()
        )
    ):
        raise ValueError(
            f"{record['id']}: marks.related_review must map IDs to fingerprints."
        )
    changed = []
    for identity, digest in related_snapshot(record, lifecycle).items():
        # Migrated links need an initial review: the originally reviewed
        # contents were not recorded.
        if previous is None or previous.get(identity) != digest:
            changed.append(identity)
    return changed


def incoming_links(lifecycle: Lifecycle, targets: list[Record]) -> list[str]:
    """Find visible records citing any original in the affected version chains."""
    return list(incoming_citations(lifecycle, targets))


def incoming_citations(
    lifecycle: Lifecycle, targets: list[Record]
) -> dict[str, tuple[str, ...]]:
    """Map visible citing versions to the exact affected IDs in their links."""
    affected = {record["id"] for record in targets}
    pending = list(targets)
    while pending:
        for previous in pending.pop().get("replaces") or []:
            if previous in lifecycle.by_id and previous not in affected:
                affected.add(previous)
                pending.append(lifecycle.by_id[previous])
    citations = {
        record["id"]: tuple(sorted(cited))
        for record in lifecycle.delivered
        if record["id"] not in affected
        and (cited := affected.intersection(record.get("related") or []))
    }
    return dict(sorted(citations.items()))

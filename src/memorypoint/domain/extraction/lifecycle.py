"""Reconcile a live archive inventory with active and completed assignments."""

from collections.abc import Iterable
from dataclasses import dataclass

from .models import ArchiveRevision, Manifest


@dataclass(frozen=True)
class Reconciliation:
    pending: Manifest
    completed: set[str]
    changed_or_removed: int


def reconcile(
    current: Iterable[ArchiveRevision],
    previous: Manifest,
    completed: set[str],
    active: Iterable[Manifest],
    finishing: Manifest | None,
) -> Reconciliation:
    """Acknowledge only the exact versions still present in the archive."""
    claimed = {doc.key for manifest in active for doc in manifest.files}
    added = {doc.key: doc.added for doc in previous.files}
    documents = {doc.key: doc for doc in current}
    accepted = completed.intersection(documents)
    changed = 0
    if finishing:
        for doc in finishing.files:
            if doc.key in documents:
                accepted.add(doc.key)
            else:
                changed += 1
    pending = Manifest(
        store=previous.store,
        files=tuple(
            doc.model_copy(update={"added": added[key]}) if key in added else doc
            for key, doc in documents.items()
            if key not in accepted and key not in claimed
        ),
    )
    return Reconciliation(pending, accepted, changed)

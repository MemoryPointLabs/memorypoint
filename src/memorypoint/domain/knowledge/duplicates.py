"""Duplicates: the same essence in the same place, whatever the kind."""

from collections.abc import Iterable
from dataclasses import dataclass

from memorypoint.domain.lexical import normalize_text
from memorypoint.domain.records.models import (
    LEGACY_FIELDS,
    SERVICE_FIELDS,
    Record,
    RecordContent,
)
from memorypoint.domain.records.profile import properties, same_entity
from memorypoint.domain.records.time import boundary

from .lifecycle import Lifecycle

# Strongest first: of two duplicates the stronger kind stays.
WEIGHT = (
    "rule",
    "adr",
    "decision",
    "recommendation",
    "procedure",
    "fact",
    "risk",
    "question",
)

# Not details: set by Memory Point, kept from earlier versions, or not knowledge
# (the title).
NOT_DETAILS = SERVICE_FIELDS | set(LEGACY_FIELDS) | {"kind", "title"}


@dataclass(frozen=True)
class Duplicate:
    """The saved record a new one repeats, the kind to keep, and whether the new
    record adds anything."""

    record: Record
    kind: str
    news: bool


def duplicate_of(
    new: RecordContent, records: Iterable[Record], today: str
) -> Duplicate | None:
    """The active record that `new` duplicates, from the same storage."""
    lifecycle = Lifecycle(records, today)
    for record in lifecycle.records:
        if lifecycle.states[record["id"]] != "active" or not repeats(new, record):
            continue
        if new["kind"] == "profile":
            return Duplicate(record, "profile", _new_properties(new, record))
        kind = min(new["kind"], record["kind"], key=WEIGHT.index)
        return Duplicate(record, kind, _has_details(new, record))
    return None


def repeats(new: RecordContent, other: RecordContent) -> bool:
    """Apply the same comparison to simultaneous drafts and existing versions."""
    if not _same_place(new, other) or not _periods_overlap(new, other):
        return False
    if new["kind"] == "profile" or other["kind"] == "profile":
        return same_entity(new, other)
    return _same_essence(new, other)


def _same_place(a: RecordContent, b: RecordContent) -> bool:
    same_scopes = set(a["scopes"]) == set(b["scopes"])
    same_exclusions = set(a.get("exclusions") or []) == set(b.get("exclusions") or [])
    return same_scopes and same_exclusions


def _periods_overlap(a: RecordContent, b: RecordContent) -> bool:
    for first, second in ((a, b), (b, a)):
        start, end = first.get("effective_from"), second.get("effective_until")
        if start and end and boundary(start) >= boundary(end, end=True):
            return False
    return True


def _same_essence(a: RecordContent, b: RecordContent) -> bool:
    return normalize_text(a["statement"]) == normalize_text(b["statement"])


def _has_details(new: RecordContent, saved: RecordContent) -> bool:
    """True if `new` has a filled field that `saved` lacks or states differently."""
    for name, value in new.items():
        if name in NOT_DETAILS:
            continue
        if value in (None, "", []):
            continue
        if not _same_value(value, saved.get(name)):
            return True
    return False


def _same_value(a: object, b: object) -> bool:
    if isinstance(a, str) and isinstance(b, str):
        return normalize_text(a) == normalize_text(b)
    if isinstance(a, list) and isinstance(b, list):
        if all(isinstance(item, str) for item in a + b):
            return {normalize_text(x) for x in a} == {normalize_text(x) for x in b}
    return a == b


def _new_properties(new: RecordContent, saved: RecordContent) -> bool:
    saved_properties = properties(saved)
    for name, value in properties(new).items():
        if saved_properties.get(name) != value:
            return True
    return False

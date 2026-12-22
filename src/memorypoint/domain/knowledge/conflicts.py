"""Mechanical conflicts between records in effect."""

from dataclasses import dataclass
from itertools import combinations
from typing import Literal

from memorypoint.domain.lexical import normalize_text
from memorypoint.domain.records.models import Record, RecordContent, is_saved
from memorypoint.domain.records.profile import properties, same_entity

from .lifecycle import Lifecycle


@dataclass(frozen=True)
class Conflict:
    """The shared predecessor IDs, fact key or differing property names."""

    kind: Literal["replacement", "fact", "property"]
    evidence: tuple[str, ...]


def conflicts(lifecycle: Lifecycle) -> dict[str, set[str]]:
    """Active records marked as conflicting, each with the ids it conflicts with."""
    active = [
        record
        for record in lifecycle.records
        if record["id"] in lifecycle.in_effect
        and (
            record.get("replaces")
            or record["kind"] == "profile"
            or (record["kind"] == "fact" and record.get("key"))
        )
    ]
    found: dict[str, set[str]] = {}
    for a, b in combinations(active, 2):
        if conflict_reason(a, b) is None:
            continue
        found.setdefault(a["id"], set()).add(b["id"])
        found.setdefault(b["id"], set()).add(a["id"])
    return found


def conflict_reason(a: RecordContent, b: Record) -> Conflict | None:
    """Explain an effective pair. Only saved versions can have a dismissal."""
    if is_saved(a):
        if _cleared(a, b):
            return None
        # A shared predecessor matters regardless of scope.
        shared = set(a.get("replaces") or []) & set(b.get("replaces") or [])
        if shared:
            return Conflict("replacement", tuple(sorted(shared)))
    # A deeper scope overrides a broader one, so only a shared scope conflicts.
    if not set(a["scopes"]) & set(b["scopes"]):
        return None
    if a["kind"] == "fact" and b["kind"] == "fact":
        left_key, right_key = a.get("key"), b.get("key")
        if (
            left_key
            and right_key
            and normalize_text(left_key) == normalize_text(right_key)
            and normalize_text(a.get("value") or "")
            != normalize_text(b.get("value") or "")
        ):
            return Conflict("fact", (left_key,))
    if same_entity(a, b):
        left, right = properties(a), properties(b)
        differing = sorted(k for k in left.keys() & right if left[k] != right[k])
        if differing:
            return Conflict("property", tuple(differing))
    return None


def _cleared(a: Record, b: Record) -> bool:
    """The user said the pair does not conflict, on either record."""
    a_cleared = (a.get("marks") or {}).get("not_conflict") or []
    b_cleared = (b.get("marks") or {}).get("not_conflict") or []
    return b["id"] in a_cleared or a["id"] in b_cleared

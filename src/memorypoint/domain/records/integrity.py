"""Detect hand edits using the stored version's immutable fields."""

import hashlib
import json
from collections.abc import Mapping

# Changed in place by Memory Point, so not part of the fingerprint.
NOT_HASHED = frozenset(
    {
        "state",
        "replaced_by",
        "replaces",
        "answered_by",
        "marks",
        "state_changed",
        "metadata_history",
        "knowledge_hash",
        "format_version",
        "areas",
        "related",
    }
)


def knowledge_hash(record: Mapping[str, object]) -> str:
    """sha256 of everything written once at save, as canonical JSON."""
    payload = {key: value for key, value in record.items() if key not in NOT_HASHED}
    text = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(text.encode()).hexdigest()


def edited(record: Mapping[str, object]) -> bool:
    """True when the knowledge was changed by hand outside Memory Point."""
    return bool(record["knowledge_hash"] != knowledge_hash(record))

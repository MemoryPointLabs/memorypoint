"""Profile properties, including the string pairs stored by Memory Point 1.x."""

import json

from memorypoint.domain.lexical import normalize_text

from .json import JSONValue, json_value
from .models import RecordContent


def profile_properties(stored: object) -> dict[str, JSONValue]:
    """Read properties without rewriting legacy records or their fingerprints."""
    if isinstance(stored, dict):
        properties = json_value(stored, "properties")
        assert isinstance(properties, dict)
        return properties
    if not isinstance(stored, list):
        raise ValueError(
            "properties: expected a JSON object or legacy name/value pairs."
        )
    properties = {}
    for entry in stored:
        if not isinstance(entry, dict) or set(entry) != {"name", "value"}:
            raise ValueError("properties: malformed legacy name/value pair.")
        name, value = entry["name"], entry["value"]
        if not isinstance(name, str) or not isinstance(value, str):
            raise ValueError("properties: legacy names and values must be strings.")
        if name in properties:
            raise ValueError(f"properties: duplicate legacy name {name!r}.")
        properties[name] = value
    return properties


def same_entity(a: RecordContent, b: RecordContent) -> bool:
    """Two profiles of one entity: same type and name."""
    if a["kind"] != "profile" or b["kind"] != "profile":
        return False
    same_type = normalize_text(a["entity_type"]) == normalize_text(b["entity_type"])
    same_name = normalize_text(a["entity_name"]) == normalize_text(b["entity_name"])
    return same_type and same_name


def properties(record: RecordContent) -> dict[str, str]:
    """Canonical JSON values: keys, scalar types and nested structure matter."""
    return {
        name: json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
        for name, value in profile_properties(record["properties"]).items()
    }

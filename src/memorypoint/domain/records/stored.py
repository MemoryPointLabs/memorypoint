"""Validate complete versions, preserving original legacy data and fingerprints."""

from collections.abc import Mapping

from pydantic import ValidationError

from .form import form_errors, object_errors
from .models import (
    FORMAT_VERSION,
    LEGACY_FIELDS,
    SERVICE_FIELDS,
    SERVICE_ORDER,
    SERVICE_SCHEMA,
)
from .profile import profile_properties
from .provenance import Provenance
from .transitions import HISTORY_FIELDS


def stored_errors(record: Mapping[str, object]) -> list[str]:
    """Validate stored knowledge and service fields without changing fingerprints."""
    knowledge = {
        name: value
        for name, value in record.items()
        if name not in SERVICE_FIELDS and name not in LEGACY_FIELDS
    }
    if record.get("kind") == "profile":
        try:
            knowledge["properties"] = profile_properties(record.get("properties"))
        except ValueError as error:
            return [str(error)]
    errors = form_errors(knowledge)
    service = {name: record[name] for name in SERVICE_ORDER if name in record}
    service["id"] = record.get("id")
    service.pop("format_version", None)
    errors += object_errors(service, SERVICE_SCHEMA, "", "stored record")
    history = service.get("metadata_history")
    if not errors and isinstance(history, list):
        for event in history:
            if set(event["before"]) - HISTORY_FIELDS:
                errors.append("metadata_history: cannot overwrite immutable fields.")
    for owner in (record, record.get("state_changed")):
        if isinstance(owner, Mapping) and "provenance" in owner:
            try:
                evidence = Provenance.model_validate(owner["provenance"])
            except ValidationError as exc:
                errors.append(
                    "provenance: " + exc.errors(include_input=False)[0]["msg"]
                )
            else:
                if set(evidence.fields) - knowledge.keys():
                    errors.append("provenance: unknown record fields.")
    version = record.get("format_version")
    if type(version) is not int or version != FORMAT_VERSION:
        errors.append(f"format_version: expected {FORMAT_VERSION}, got {version!r}.")
    if record.get("state") == "replaced" and not record.get("replaced_by"):
        errors.append("replaced_by: a replaced record must name its successor.")
    return errors

"""MCP receipts for proposed records, replacements and metadata changes."""

from typing import assert_never

from memorypoint.application.records.results import (
    ChangesRequested,
    DraftResult,
    DuplicateFound,
    MetadataResult,
    PendingReview,
    Published,
    Questions,
    Skipped,
    Unchanged,
)
from memorypoint.application.request import CommandError, ConfirmationError
from memorypoint.domain.records.ids import short_id


def write_receipt(result: DraftResult | MetadataResult) -> dict[str, object]:
    """Report the primary outcome and every committed ID in publication order."""
    if isinstance(result, Published):
        status = "replaced" if result.versions[0].replaces else "saved"
        return {
            "status": status,
            "applied": True,
            "id": result.saved_id,
            "ids": [version.record["id"] for version in result.versions],
        }
    if isinstance(result, MetadataResult):
        return {
            "status": "edited" if result.applied else "skipped",
            "applied": result.applied,
            "action": result.action,
            "ids": list(result.targets),
        }
    if isinstance(result, Unchanged):
        return {"status": "unchanged", "applied": False, "existing_id": result.identity}
    if isinstance(result, DuplicateFound):
        return {
            "status": "duplicate",
            "applied": False,
            "existing_id": result.duplicate.record["id"],
        }
    if isinstance(result, PendingReview):
        return {
            "status": "review_required",
            "applied": False,
            "candidate_ids": [item.identity for item in result.candidates],
        }
    if isinstance(result, Questions):
        return {"status": "questions_required", "applied": False}
    if isinstance(result, ChangesRequested):
        return {"status": "changes_requested", "applied": False}
    if isinstance(result, Skipped):
        return {"status": "skipped", "applied": False}
    assert_never(result)


def failure_receipt(tool: str, error: Exception) -> dict[str, object] | None:
    if tool not in ("save_record", "edit_record"):
        return None
    if isinstance(error, ConfirmationError):
        return {"status": error.status, "applied": False}
    if isinstance(error, CommandError):
        return {"status": "validation_error", "applied": False}
    # An I/O or unexpected failure can occur after publication, e.g. in logging.
    return {"status": "unknown", "applied": None}


def metadata_text(result: MetadataResult) -> str:
    """Report the applied action and any records whose links need review."""
    action = result.action
    if not result.applied:
        return f"Not changed: Skip selected for {action}.\n"
    fields = result.fields
    identity = result.targets[0]
    match action:
        case "rename_area":
            message = (
                f"Renamed area {fields['area']!r} to {fields['new_area']!r} "
                f"in {len(result.targets)} records."
            )
        case "delete":
            message = f"Deleted: {identity} is outdated and no longer delivered."
        case "restore":
            message = f"Restored: {identity} is delivered again."
        case "close":
            message = f"Closed: {identity} is answered by {fields['answer_id']}."
        case "link":
            message = f"Linked: {identity} → {fields['other_id']}."
        case "not_conflict":
            message = f"Not conflicting: {identity} and {fields['other_id']}."
        case "confirm":
            message = f"Confirmed: {identity} is correct as it is."
        case _:
            raise ValueError(f"Unknown metadata action {action!r} for {identity}")
    if result.incoming:
        message += (
            "\nReview records citing this version or its predecessors: "
            + ", ".join(short_id(key) for key in result.incoming)
        )
    return message + "\n"

"""MCP receipts for edits to existing record metadata."""

from memorypoint.application.records.results import MetadataResult
from memorypoint.domain.records.ids import short_id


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

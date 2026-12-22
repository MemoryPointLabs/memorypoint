"""Select project and path records using their portable scope keys."""

from memorypoint.domain.records.models import RecordContent
from memorypoint.domain.records.scope import STORE_WIDE, applies


def whole_project(record: RecordContent, scope_keys: tuple[str, ...]) -> bool:
    """Only unconditional project-wide knowledge belongs in the start context."""
    return not record.get("exclusions") and (
        STORE_WIDE in record["scopes"]
        or any(f"./{key}/" in record["scopes"] for key in scope_keys)
    )


def scoped_in_project(record: RecordContent, scope_keys: tuple[str, ...]) -> bool:
    return not whole_project(record, scope_keys) and any(
        scope == STORE_WIDE
        or scope.startswith(tuple(f"./{key}/" for key in scope_keys))
        for scope in record["scopes"]
    )


def applies_to_paths(
    record: RecordContent, paths: list[str], scope_keys: tuple[str, ...]
) -> bool:
    if whole_project(record, scope_keys):
        return False
    for path in paths:
        candidates = [f"{key}/{path}" for key in scope_keys]
        if any(
            applies(record["scopes"], [], target) for target in candidates
        ) and not any(
            applies(record.get("exclusions") or [], [], target) for target in candidates
        ):
            return True
    return False

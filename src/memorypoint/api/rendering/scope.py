"""Describe the scope of one record in the current workspace."""

from collections.abc import Sequence

from memorypoint.domain.records.scope import display_path


def scopes_text(
    scopes: Sequence[str], exclusions: Sequence[str] | None, *, local_key: str = ""
) -> str:
    """Where a record applies, as the user and the agent read it."""
    text = ", ".join(display_path(path, local_key) for path in scopes)
    if exclusions:
        text += "; not in " + ", ".join(display_path(p, local_key) for p in exclusions)
    return text

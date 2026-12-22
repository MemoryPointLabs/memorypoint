"""Translate structured change outcomes to agent and editor messages."""

from memorypoint.api.rendering.scope import scopes_text
from memorypoint.application.records.results import (
    ChangesRequested,
    DraftResult,
    DuplicateFound,
    PendingReview,
    Questions,
    Skipped,
    Unchanged,
)
from memorypoint.domain.knowledge import Duplicate
from memorypoint.domain.records.ids import short_id

from .window import RecordReview, card


def change_text(result: DraftResult) -> str:
    """Present the exact published IDs, decision or outstanding review."""
    if isinstance(result, PendingReview):
        records = {c.identity: c.view.record for c in result.candidates}
        reasons = {c.identity: c.reason for c in result.candidates}
        return RecordReview(result.scope_keys, records).candidates(
            reasons, result.local_key
        )
    if isinstance(result, DuplicateFound):
        prefix = "No changes saved. " if result.batch else ""
        return prefix + _repeat(result.proposed_kind, result.duplicate)
    if isinstance(result, Unchanged):
        return f"Unchanged: {result.identity}; supplied fields already match.\n"
    if isinstance(result, Skipped):
        return f"Not saved: Skip selected for {result.title}.\n"
    if isinstance(result, Questions):
        return "Not saved. Resolve these questions with the user first:\n" + "\n".join(
            f"[{short_id(key)}] {question}" for key, question in result.held.items()
        )
    if isinstance(result, ChangesRequested):
        return (
            f"Not saved. Requested changes: {result.instructions!r}. "
            "Revise the proposal and request confirmation again.\n"
        )
    lines = []
    for version in result.versions:
        saved = version.record
        if version.replaces:
            ids = ", ".join(version.replaces)
            lines.append(f"Replaced: {ids} → {saved['id']}.")
        else:
            lines.append(f"Saved as {saved['id']}.")
        if result.corrected or (not version.replaces and len(result.versions) == 1):
            lines.append(card(saved, result.local_key))
    if result.kept:
        lines.append("Kept: " + ", ".join(short_id(key) for key in result.kept))
    return "\n".join(lines) + "\n"


def _repeat(proposed_kind: str, duplicate: Duplicate) -> str:
    saved = duplicate.record
    if duplicate.kind == proposed_kind == saved["kind"] and not duplicate.news:
        return (
            f"Already recorded: {saved['id']} {saved['title']!r}, applies to "
            f"{scopes_text(saved['scopes'], saved.get('exclusions'))}.\n"
        )
    if duplicate.kind == "profile":
        return (
            f"Same entity as {saved['id']}. "
            f'Read it with get_record(ids=["{saved["id"]}"]) before '
            "proposing edit_record with action replace. Send the complete "
            "properties object, preserving unchanged properties.\n"
        )
    return (
        f"Same knowledge and scope as {saved['id']}. "
        f'Read it with get_record(ids=["{saved["id"]}"]) before '
        "proposing edit_record with action replace and "
        f"kind {duplicate.kind!r} to combine the confirmed details.\n"
    )

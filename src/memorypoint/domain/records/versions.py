"""Construct a single version and reconstruct it at an earlier registration time."""

from dataclasses import dataclass
from typing import cast

from .form import normalized
from .integrity import knowledge_hash
from .json import JSONValue, same_json
from .models import Record, RecordContent
from .stored import stored_errors
from .time import boundary
from .transitions import Transition


@dataclass(frozen=True)
class Revision:
    """A complete proposal and the exact versions it supersedes."""

    contents: RecordContent
    targets: tuple[Record, ...] = ()

    def scheduled_start(self, at: str) -> str | None:
        start = self.contents.get("effective_from")
        return start if self.targets and start and boundary(start) > at else None

    def create(
        self,
        identity: str,
        producer: str | None,
        change: Transition,
        evidence: dict[str, JSONValue] | None,
    ) -> Record:
        saved = dict(normalized(self.contents))
        saved.update(
            id=identity,
            author=change.author,
            producer=producer,
            confirmation=change.confirmation,
            created_at=change.at,
            state="active",
            replaces=[r["id"] for r in self.targets] or None,
        )
        if evidence:
            saved["provenance"] = evidence
        saved["knowledge_hash"] = knowledge_hash(saved)
        return cast(Record, saved)


def replacement_start(
    base: Record, replacement: RecordContent, *, explicit: bool, at: str
) -> RecordContent:
    """Retain an inherited start only for unchanged or still scheduled versions."""
    start = base.get("effective_from")
    if (
        start
        and not explicit
        and boundary(start) <= at
        and not same_json(normalized(replacement), normalized(base))
    ):
        replacement = replacement.copy()
        replacement.pop("effective_from", None)
    return replacement


def as_known(record: Record, at: str, known_at: str) -> Record:
    """Undo later service edits. A replacement has its own effective time."""
    history = list(record.get("metadata_history") or [])
    projected = dict(record)
    while history:
        event = history[-1]
        limit = known_at if projected["state"] == "replaced" else min(at, known_at)
        if event["at"] <= limit:
            break
        projected.update(event["before"])
        history.pop()
    projected["metadata_history"] = history
    if errors := stored_errors(projected):
        raise ValueError(f"{record['id']}: invalid historical record: {errors[0]}")
    version = cast(Record, projected)
    change = version.get("state_changed")
    if change and change["at"] > known_at:
        # Older files carry the retirement time but no prior metadata.
        if version["state"] in ("replaced", "outdated"):
            version["state"] = "active"
            version["replaced_by"] = None
        version["state_changed"] = None
    return version

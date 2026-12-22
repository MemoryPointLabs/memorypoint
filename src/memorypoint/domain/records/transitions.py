"""Allowed changes to one version and the previous values needed for history."""

from dataclasses import dataclass

from typing_extensions import TypedDict, Unpack

from .integrity import knowledge_hash
from .json import JSONValue, json_value
from .models import Confirmation, HistoryEvent, Marks, Record, StateChange, StoredState


def state_problem(
    record: Record, action: str, *, effective: str | None = None
) -> str | None:
    """Restore and replace use stored state.

    Other edits also allow a predecessor with a scheduled replacement.
    """
    state = record["state"]
    allowed = ("outdated", "replaced") if action == "restore" else ("active",)
    if state in allowed or (
        action not in {"restore", "replace"} and effective == "active"
    ):
        return None
    return f"{action}: {record['id']} is {state}; expected {', '.join(allowed)}."


class MetadataPatch(TypedDict, total=False):
    state: StoredState
    replaced_by: str | None
    answered_by: str | None
    marks: Marks
    areas: list[str]
    related: list[str]
    knowledge_hash: str


HISTORY_FIELDS = frozenset(MetadataPatch.__annotations__) | {"state_changed"}


@dataclass(frozen=True)
class Transition:
    """All metadata changes in a publication share one time, author and approval."""

    author: dict[str, str | None]
    at: str
    confirmation: Confirmation

    def _update(
        self,
        record: Record,
        *,
        evidence: dict[str, JSONValue] | None = None,
        **changes: Unpack[MetadataPatch],
    ) -> Record:
        event = HistoryEvent(
            at=self.at,
            before={
                key: json_value(record.get(key), key)
                for key in (*changes, "state_changed")
            },
        )
        change = StateChange(by=self.author, at=self.at, confirmation=self.confirmation)
        if evidence:
            change["provenance"] = evidence
        updated: Record = {**record, **changes}
        updated["metadata_history"] = [*(record.get("metadata_history") or []), event]
        updated["state_changed"] = change
        return updated

    def replace(self, record: Record, successor: str) -> Record:
        return self._update(
            record, state="replaced", replaced_by=successor, answered_by=None
        )

    def set_active(
        self,
        record: Record,
        *,
        active: bool,
        evidence: dict[str, JSONValue] | None = None,
    ) -> Record:
        return self._update(
            record,
            evidence=evidence,
            state="active" if active else "outdated",
            replaced_by=None,
            answered_by=None,
        )

    def close(self, record: Record, answer: str) -> Record:
        return self._update(record, answered_by=answer)

    def dismiss_conflict(self, record: Record, other: str) -> Record:
        marks: Marks = {**(record.get("marks") or {})}
        marks["not_conflict"] = [*(marks.get("not_conflict") or []), other]
        return self._update(record, marks=marks)

    def link(self, record: Record, other: str, fingerprint: str) -> Record:
        marks: Marks = {**(record.get("marks") or {})}
        marks["related_review"] = {
            **(marks.get("related_review") or {}),
            other: fingerprint,
        }
        return self._update(
            record, related=[*(record.get("related") or []), other], marks=marks
        )

    def confirm(self, record: Record, review: dict[str, str]) -> Record:
        marks: Marks = {**(record.get("marks") or {})}
        marks["checked"] = self.at
        marks["related_review"] = dict(review)
        return self._update(record, knowledge_hash=knowledge_hash(record), marks=marks)

    def rename_area(self, record: Record, old: str, new: str) -> Record:
        areas = (new if area == old else area for area in record.get("areas") or [])
        return self._update(record, areas=list(dict.fromkeys(areas)))

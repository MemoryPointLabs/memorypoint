"""Facts about trust, unresolved links and the effective period of a version."""

from dataclasses import dataclass
from typing import Literal

from memorypoint.domain.records.integrity import edited
from memorypoint.domain.records.models import Record

from .lifecycle import Lifecycle


@dataclass(frozen=True)
class RecordWarning:
    kind: Literal[
        "conflict",
        "question",
        "related",
        "edited",
        "replaced",
        "outdated",
        "closed",
        "future",
        "expired",
    ]
    reference: str = ""
    date: str = ""


def summary_marks(
    record: Record,
    conflicting: set[str],
    questions: list[str],
    lifecycle: Lifecycle,
) -> list[RecordWarning]:
    return [
        *(RecordWarning("conflict", other) for other in sorted(conflicting)),
        *(RecordWarning("question", question) for question in questions),
        *record_marks(record, lifecycle),
    ]


def record_marks(record: Record, lifecycle: Lifecycle) -> list[RecordWarning]:
    """Every reader receives the same warnings, including historical versions."""
    marks = []
    if edited(record):
        marks.append(RecordWarning("edited"))
    if record["state"] == "replaced":
        starts = lifecycle.replacement_dates.get(record["id"])
        scheduled = starts if starts and starts > lifecycle.at else ""
        successor = record["replaced_by"]
        assert successor
        marks.append(RecordWarning("replaced", successor, scheduled))
    elif record["state"] == "outdated":
        marks.append(RecordWarning("outdated"))
    if record["id"] in lifecycle.closed:
        marks.append(RecordWarning("closed"))
    start = record.get("effective_from")
    if start and lifecycle.starts[record["id"]] > lifecycle.at:
        marks.append(RecordWarning("future", date=start))
    until = record.get("effective_until")
    if until and record["id"] in lifecycle.expired:
        marks.append(RecordWarning("expired", date=until))
    return marks

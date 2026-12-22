"""Present the same trust and lifecycle information across entry points."""

from collections.abc import Iterable
from typing import assert_never

from memorypoint.domain.knowledge.warnings import RecordWarning
from memorypoint.domain.records.ids import short_id


def warning_texts(marks: Iterable[RecordWarning]) -> list[str]:
    return [_text(mark) for mark in marks]


def _text(mark: RecordWarning) -> str:
    match mark.kind:
        case "conflict":
            return f"Conflicts with {short_id(mark.reference)}."
        case "question":
            return f"Open question: {short_id(mark.reference)}."
        case "related":
            return f"Related: {short_id(mark.reference)}."
        case "edited":
            return "DO NOT TRUST: this record was edited by hand outside Memory Point."
        case "replaced":
            if mark.date:
                return (
                    f"Current until replacement takes effect on {mark.date}; "
                    f"next version: {mark.reference}."
                )
            return f"Replaced by {mark.reference}."
        case "outdated":
            return "Outdated."
        case "closed":
            return "Closed."
        case "future":
            return f"Effective from {mark.date}."
        case "expired":
            return f"Expired on {mark.date}: not delivered."
    assert_never(mark.kind)

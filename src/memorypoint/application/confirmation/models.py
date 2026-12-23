"""Decisions bound to a proposal and the exact snapshot shown for review."""

from collections.abc import Callable, Mapping
from dataclasses import field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field
from pydantic.dataclasses import dataclass

from memorypoint.application.request import ConfirmationError
from memorypoint.application.request.contract import STRICT_CONTRACT
from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.records.models import Confirmation, Record
from memorypoint.domain.records.versions import Revision
from memorypoint.domain.workspace.preferences import (
    DEFAULT_WINDOW_SCALE as DEFAULT_WINDOW_SCALE,
)
from memorypoint.domain.workspace.preferences import (
    ConfirmationMode as ConfirmationMode,
)
from memorypoint.interfaces.desktop import X11Display

Corrections = tuple[dict[str, JSONValue], ...]


@dataclass(frozen=True, config=STRICT_CONTRACT)
class Change:
    """The exact source records and proposed contents covered by one confirmation."""

    action: str
    targets: Annotated[list[Record], Field(min_length=1)]
    fields: dict[str, str] = field(default_factory=dict)
    related_review: dict[str, str] | None = None


@dataclass(frozen=True, config=STRICT_CONTRACT)
class RevisionReview:
    """Proposed versions and the records used to resolve their references."""

    revisions: Annotated[tuple[Revision, ...], Field(min_length=1)]
    kept: tuple[Record, ...]
    at: str


@dataclass(frozen=True, config=STRICT_CONTRACT)
class ConfirmationRequest:
    """A reviewable plan or a follow-up request for correction instructions."""

    change: RevisionReview | Change | None
    records: Mapping[str, Record] = field(default_factory=dict)
    scope_keys: tuple[str, ...] = ()
    project_key: str = ""
    project: str = ""
    root: Path | None = None
    store: str = ""
    language: str = ""
    stores: tuple[str, ...] = ()
    evidence: str = ""
    scale: int = DEFAULT_WINDOW_SCALE
    revise: Callable[[str, Corrections], "ConfirmationRequest"] | None = None
    x11_display: X11Display | None = None

    @property
    def choices(self) -> tuple[str, ...]:
        if self.change is None:
            return ("other",)
        if (
            isinstance(self.change, RevisionReview)
            and self.revise
            and (len(self.change.revisions) > 1 or not self.change.revisions[0].targets)
        ):
            return ("approve", "change", "cancel")
        return ("approve", "cancel")


class RejectedConfirmation(ConfirmationError):
    """Retain the rejected proposal for the caller's failure report."""

    def __init__(
        self,
        request: ConfirmationRequest,
        mode: ConfirmationMode,
        status: Literal[
            "unavailable", "timeout", "declined", "cancelled", "invalid_confirmation"
        ],
        detail: str = "",
    ) -> None:
        super().__init__(f"Confirmation for {request.store!r} failed: {status}", status)
        self.request = request
        self.mode = mode
        self.detail = detail


@dataclass(frozen=True, config=STRICT_CONTRACT)
class Answer:
    """Decision and its source for the exact proposal and destination."""

    option: str
    text: str = ""
    require_active: bool = False
    checkout: list[str] | None = None
    confirmation: Confirmation = "elicitation"


Channels = Mapping[ConfirmationMode, Callable[[ConfirmationRequest], Answer | None]]

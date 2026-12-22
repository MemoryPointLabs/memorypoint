"""Distinct outcomes of a version proposal or a metadata change."""

from typing import Annotated, TypeAlias

from pydantic import Field

from memorypoint.application.request import CommandError
from memorypoint.application.request.contract import Contract
from memorypoint.domain.knowledge import Duplicate
from memorypoint.domain.records.models import Record

from .models import RecordView


class ReviewCandidate(Contract):
    identity: str
    reason: str
    view: RecordView


class PendingReview(Contract):
    candidates: tuple[ReviewCandidate, ...]
    local_key: str
    scope_keys: tuple[str, ...]


class SavedVersion(Contract):
    record: Record
    replaces: tuple[str, ...]


class Published(Contract):
    versions: Annotated[tuple[SavedVersion, ...], Field(min_length=1)]
    kept: tuple[str, ...]
    corrected: bool
    local_key: str

    @property
    def saved_id(self) -> str:
        return str(self.versions[0].record["id"])


class Unchanged(Contract):
    identity: str


class Skipped(Contract):
    title: str


class Questions(Contract):
    held: dict[str, str]


class ChangesRequested(Contract):
    instructions: str


class DuplicateFound(Contract):
    proposed_kind: str
    duplicate: Duplicate
    batch: bool


class InvalidRevision(CommandError):
    """A correction still requires a decision about another record."""

    def __init__(self, issue: DuplicateFound | PendingReview) -> None:
        super().__init__("The revised proposal requires another decision.")
        self.issue = issue


class MetadataResult(Contract):
    action: str
    targets: tuple[str, ...]
    fields: dict[str, str]
    applied: bool
    incoming: tuple[str, ...] = ()


DraftResult: TypeAlias = (
    Published
    | Unchanged
    | Skipped
    | Questions
    | ChangesRequested
    | DuplicateFound
    | PendingReview
)

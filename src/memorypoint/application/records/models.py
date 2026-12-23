"""Input and result contracts for records operations."""

from typing import Self

from pydantic import model_validator

from memorypoint.application.archive_models import Reading
from memorypoint.application.request import CommandError, errors_text
from memorypoint.application.request.contract import Contract
from memorypoint.application.request.parameters import StoreSelection, unknown_entries
from memorypoint.domain.knowledge.warnings import RecordWarning
from memorypoint.domain.records.form import KINDS
from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.records.models import Record
from memorypoint.domain.records.time import instant

MAX_RECORDS = 20


class GetRecordParams(StoreSelection):
    ids: tuple[str, ...]
    details: bool = False
    history: bool = False
    fields: tuple[str, ...] | None = None
    as_of: str | None = None
    known_at: str | None = None

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if self.known_at is not None and self.as_of is None:
            raise CommandError("known_at requires as_of.")
        for name, stamp in (("as_of", self.as_of), ("known_at", self.known_at)):
            if stamp is not None:
                try:
                    object.__setattr__(self, name, instant(stamp))
                except ValueError as exc:
                    raise CommandError(f"{name}: {exc}") from exc
        if not self.ids:
            raise CommandError("ids: at least 1 needed. Fix: add ids.")
        if len(self.ids) > MAX_RECORDS:
            raise CommandError(
                f"ids: {len(self.ids)} items, limit {MAX_RECORDS}. "
                f"Fix: split the IDs into batches of at most {MAX_RECORDS}."
            )
        if self.fields is not None:
            if not self.fields:
                raise CommandError(
                    "fields: expected a non-empty list of JSON Pointer strings."
                )
            if self.details or self.history:
                raise CommandError(
                    "fields: select fields or request details/history, not both."
                )
        return self


class GetRecordFormParams(StoreSelection):
    kinds: tuple[str, ...]

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if not self.kinds:
            raise CommandError("kinds: at least 1 needed. Fix: add kinds.")
        errors = unknown_entries("kinds", self.kinds, KINDS)
        if errors:
            raise CommandError(errors_text(errors))
        return self


class SaveRecordParams(StoreSelection):
    """An owned JSON proposal. Scope and link checks require its destination."""

    record: dict[str, JSONValue]


class EditRecordParams(StoreSelection):
    """The edit plan is validated against the current versions of its targets."""

    edit: dict[str, JSONValue]


class Version(Contract):
    """One stored version at the requested effective and registration dates."""

    record: Record
    state: str
    warnings: tuple[RecordWarning, ...]


class RelatedVersion(Contract):
    original: Version
    successors: tuple[Version, ...]
    effective: bool
    needs_review: bool


class RecordView(Version):
    """Resolved navigation, related versions and requested history."""

    related: tuple[RelatedVersion, ...]
    question_known: bool
    earlier: bool
    history: tuple[Version, ...]


class RecordResult(Contract):
    records: tuple[RecordView, ...]
    readings: dict[str, Reading]
    problems: tuple[str, ...]
    local_key: str
    details: bool


class SelectedFields(Contract):
    id: str
    fields: dict[str, JSONValue]
    warnings: list[RecordWarning]


class FieldResult(Contract):
    records: tuple[SelectedFields, ...]
    problems: tuple[str, ...]


class RecordForm(Contract):
    kinds: tuple[str, ...]
    language: str

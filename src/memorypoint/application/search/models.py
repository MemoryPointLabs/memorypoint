"""Input and result contracts for search operations."""

from typing import Self

from pydantic import model_validator

from memorypoint.application.archive_models import ArchiveOverview
from memorypoint.application.request import CommandError, errors_text
from memorypoint.application.request.contract import Contract
from memorypoint.application.request.parameters import StoreSelection, unknown_entries
from memorypoint.domain.records.form import KINDS
from memorypoint.domain.records.models import STATES

from .ranking import Results
from .records import RecordMatches

SEARCH_KINDS = (*KINDS, "archive")
MAX_QUERY_CHARS = 512


class SearchRecordsParams(StoreSelection):
    query: str
    kinds: tuple[str, ...]
    states: tuple[str, ...]
    archive_offset: int = 0

    @property
    def includes_records(self) -> bool:
        return not self.kinds or any(kind != "archive" for kind in self.kinds)

    @property
    def includes_archive(self) -> bool:
        return not self.kinds or "archive" in self.kinds

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if len(self.query) > MAX_QUERY_CHARS:
            raise CommandError(
                f"query: {len(self.query)} characters, limit {MAX_QUERY_CHARS}. "
                "Shorten the query and try again."
            )
        if self.archive_offset < 0:
            raise CommandError("archive_offset must be non-negative")
        errors = unknown_entries("kinds", self.kinds, SEARCH_KINDS) + unknown_entries(
            "states", self.states, STATES
        )
        if errors:
            raise CommandError(errors_text(errors))
        return self


class SearchResult(Contract):
    """Ranked records and archive evidence before client-specific page limits."""

    records: RecordMatches
    archive: Results
    query: str
    quoted: bool
    has_records: bool
    local_key: str
    problems: tuple[str, ...]
    overview: ArchiveOverview | None

"""Input and result contracts for context operations."""

from pathlib import Path
from typing import Self

from pydantic import model_validator

from memorypoint.application.archive_models import ArchiveOverview
from memorypoint.application.request import CommandError
from memorypoint.application.request.contract import Contract
from memorypoint.domain.knowledge.warnings import RecordWarning
from memorypoint.domain.records.models import Record

MAX_PATHS = 10


class GetContextParams(Contract):
    """Empty paths request the starting context."""

    paths: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if len(self.paths) > MAX_PATHS:
            raise CommandError(
                f"paths: expected at most {MAX_PATHS} file or folder paths."
            )
        for path in self.paths:
            if "\x00" in path or ".." in Path(path).parts:
                raise CommandError(
                    f"Invalid file path {path!r}: use a path within a project."
                )
        return self


FULL_IN_CORE = frozenset({"rule", "risk", "question"})


class ContextEntry(Contract):
    """One applicable version with the warnings that must accompany it."""

    record: Record
    marks: list[RecordWarning]


class StartSelection(Contract):
    """Start records, additional discoverable groups and counts for one project."""

    core: list[ContextEntry]
    folders: list[ContextEntry]
    shared: list[ContextEntry]
    counts: dict[str, int]
    problems: list[str]
    archive: ArchiveOverview | None = None


class PathSelection(Contract):
    paths: list[str]
    entries: list[ContextEntry]
    problems: list[str]


class ContextResult(Contract):
    """Ordered selections from one or more projects."""

    groups: tuple[StartSelection | PathSelection, ...]

    @property
    def counts(self) -> dict[str, int]:
        if len(self.groups) == 1 and isinstance(self.groups[0], StartSelection):
            return self.groups[0].counts
        return {}

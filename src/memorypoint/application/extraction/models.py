"""Input and result contracts for extraction operations."""

import re
from typing import Self

from pydantic import model_validator

from memorypoint.application.request import CommandError
from memorypoint.application.request.contract import Contract
from memorypoint.application.request.parameters import StoreSelection
from memorypoint.domain.extraction.models import JOB_ID


class ExtractionParams(StoreSelection):
    """Resume or finish a specific local manifest, or claim pending documents."""

    job: str | None = None

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if self.job is not None and not re.fullmatch(JOB_ID, self.job):
            raise CommandError("Expected the extraction ID from the manifest name.")
        return self


class Assignment(Contract):
    instructions: str
    documents: str


class EmptyQueue(Contract):
    store: str
    documents: None = None
    unfinished: tuple[str, ...]


class Completion(Contract):
    completed: str
    changed_or_removed: int

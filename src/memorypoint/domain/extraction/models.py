"""Revision and manifest contracts for archive extraction."""

import hashlib
from datetime import datetime
from functools import cached_property
from pathlib import Path

from pydantic import BaseModel, ConfigDict, model_validator

from memorypoint.domain.documents.citations import Digest

JOB_ID = r"[0-9a-f]{32}"


class ArchiveRevision(BaseModel):
    """One revision in a particular archive binding, with a local file URL."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    source: str
    path: str
    url: str
    hash: Digest
    added: datetime
    text_url: str | None = None
    warning: str | None = None

    @model_validator(mode="after")
    def local(self) -> "ArchiveRevision":
        path = Path(self.path)
        if (
            not path.parts
            or path.is_absolute()
            or any(part.startswith(".") for part in path.parts)
            or not self.url.startswith("file:///")
            or (self.text_url is not None and not self.text_url.startswith("file:///"))
            or not self.source
            or self.added.tzinfo is None
        ):
            raise ValueError(
                "Expected a local archive path, URL, source and zoned date"
            )
        return self

    @cached_property
    def key(self) -> str:
        identity = f"{self.source}\0{self.url}\0{self.hash}"
        return hashlib.sha256(identity.encode()).hexdigest()


class Manifest(BaseModel):
    """Immutable list for the agent. Positions in files are one-based citations."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    store: str
    files: tuple[ArchiveRevision, ...]

    @model_validator(mode="after")
    def unique(self) -> "Manifest":
        if not self.store or len({(f.source, f.path) for f in self.files}) != len(
            self.files
        ):
            raise ValueError("Expected a named store and distinct archive paths")
        return self

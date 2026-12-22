"""Store-visible bindings and local cache locations have different identities."""

import hashlib
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from memorypoint.domain.documents.citations import ArchiveOrigin, Citation, digest
from memorypoint.domain.documents.models import Document, Passage
from memorypoint.interfaces.embeddings import encoder_version

# Bump for changes to extraction, token projections or the serialized index.
INDEX_VERSION = "4"


@dataclass(frozen=True)
class Source:
    store: str
    alias: str
    root: Path
    index: Path

    @classmethod
    def bind(cls, store: str, alias: str, root: Path, cache: Path) -> "Source":
        directory = cache / digest(os.path.normcase(str(root)))
        return cls(
            store,
            alias,
            root,
            directory / f"{INDEX_VERSION}-{encoder_version()}.sqlite3",
        )

    def indexed(self) -> bool:
        return self.index.is_file()

    def available(self) -> bool:
        return self.root.is_dir() and not self.root.is_symlink()

    def has_entries(self) -> bool:
        """Check availability without enumerating a potentially large archive."""
        with os.scandir(self.root) as entries:
            return next(entries, None) is not None

    @cached_property
    def origin(self) -> ArchiveOrigin:
        return ArchiveOrigin(self.store, self.alias)

    def verify(self, citation: Citation) -> None:
        path = self.checked_file(citation.path)
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != citation.revision:
                raise ValueError(
                    f"{citation.path} changed since indexing. Search again."
                )

    def checked_file(self, relative: str) -> Path:
        path = self.root / relative
        if (
            self.root.is_symlink()
            or not path.is_relative_to(self.root)
            or ".." in Path(relative).parts
            or path.resolve(strict=True) != path
            or not path.is_file()
        ):
            raise OSError(f"Unavailable archive file {self.alias}/{relative}")
        return path


class IndexDocument(BaseModel):
    """A title and extracted content bound to a single revision for indexing."""

    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", hide_input_in_errors=True
    )

    revision: str
    title: str
    document: Document


@dataclass(frozen=True)
class RecordSource:
    """A store's validated records have their own cache, never an archive binding."""

    store: str
    root: Path
    index: Path
    read: Callable[[Path], IndexDocument | None]
    alias: ClassVar[str] = "records"

    def indexed(self) -> bool:
        return self.index.is_file()

    @classmethod
    def bind(
        cls,
        store: str,
        root: Path,
        cache: Path,
        read: Callable[[Path], IndexDocument | None],
    ) -> "RecordSource":
        directory = cache / digest(os.path.normcase(str(root)))
        return cls(
            store,
            root,
            directory / f"records-{INDEX_VERSION}-{encoder_version()}.sqlite3",
            read,
        )


@dataclass(frozen=True)
class IndexingPolicy:
    """Use identical passage boundaries and encoder inputs on every index path."""

    split: Callable[[Document], Iterator[Passage]]
    encoder_input: Callable[[str, str], str]

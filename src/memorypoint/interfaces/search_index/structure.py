"""Ordered connector output for extraction, independent of search ranking."""

import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from memorypoint.domain.documents.citations import Citation
from memorypoint.domain.documents.models import Block, Document
from memorypoint.interfaces.documents import extract, needs_text_view

from .database import File, snapshot
from .indexing import inventory
from .source import Source


@dataclass(frozen=True)
class Material:
    source: Source
    path: str
    revision: str

    @cached_property
    def citation(self) -> Citation:
        return Citation(self.source.origin, self.path, self.revision)

    @cached_property
    def document(self) -> Document:
        """Read only the selected revision when an operation needs its content."""
        if (document := _cached(self.source, self.citation)) is not None:
            return document
        path = self.source.checked_file(self.path)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != self.revision:
            raise ValueError(f"Archive file {self.path} changed during reading")
        return extract(path, raw)

    def text_view(self) -> tuple[str, tuple[str, ...]] | None:
        """Only formats transformed by the connector need a separate text file."""
        if needs_text_view(self.source.root / self.path):
            return self.text, self.document.warnings
        return None

    @cached_property
    def text(self) -> str:
        return "".join(block.text for block in self.document.blocks)


def _cached(source: Source, citation: Citation) -> Document | None:
    if not source.index.exists():
        return None
    with snapshot(source) as db:
        # The index writer creates the file before it publishes the schema.
        if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='spans'").fetchone():
            return None
        row = db.execute(
            "SELECT structure,metadata,links,warning FROM files "
            "WHERE path=? AND revision=?",
            (citation.path, citation.revision),
        ).fetchone()
        if not row:
            return None
        text = "".join(
            r[0]
            for r in db.execute(
                "SELECT body FROM spans WHERE path=? ORDER BY start", (citation.path,)
            )
        )
        blocks = []
        cursor = 0
        for size, location, section, kind in json.loads(row["structure"]):
            blocks.append(Block(text[cursor : cursor + size], location, section, kind))
            cursor += size
        if cursor != len(text):
            raise ValueError(f"Inconsistent indexed structure for {citation.path}")
        warnings = (row["warning"],) if row["warning"] else ()
        return Document(
            blocks, row["metadata"], tuple(json.loads(row["links"])), warnings
        )


def archive_files(source: Source) -> Iterator[Citation]:
    """Reuse indexed byte hashes, including when the CLI overtakes the watcher."""
    cached: dict[str, tuple[str, str]] = {}
    if source.index.exists():
        with snapshot(source) as db:
            if db.execute("SELECT 1 FROM sqlite_schema WHERE name='files'").fetchone():
                cached = {
                    name: (stamp, revision)
                    for name, stamp, revision in db.execute(
                        "SELECT path, stamp, revision FROM files"
                    )
                }
    for file in inventory(source.root):
        previous = cached.get(file.name)
        if previous and file.stamp == previous[0]:
            revision = previous[1]
        else:
            path = source.checked_file(file.name)
            with path.open("rb") as stream:
                revision = hashlib.file_digest(stream, "sha256").hexdigest()
            if file != File.inspect(source.root, path):
                raise OSError(f"Archive file changed while reading {file.name}")
        yield Citation(source.origin, file.name, revision)

"""Resolve verified archive references and read their indexed text in one snapshot."""

import json
import posixpath
import re
import sqlite3
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from memorypoint.domain.documents.citations import (
    Citation,
    CompactReference,
    parse_reference,
)

from .database import snapshot
from .source import Source

COMPACT = re.compile(r"a:([A-Za-z0-9_-]{16})(?:\.(?:(toc)|(\d{1,15})\.(\d{1,15})))?")


def resolve_links(
    db: sqlite3.Connection, doc: Citation, links: list[str]
) -> list[tuple[str, str]]:
    """Resolve unique local wiki names and paths using the index alone."""
    resolved: list[tuple[str, str]] = []
    for name in links:
        target = unquote(name.split("#", 1)[0])
        if not target or "://" in target:
            continue
        path = Path(target)
        if path.is_absolute():
            continue
        relative = Path(doc.path).parent / path
        variants = {path.as_posix(), posixpath.normpath(relative.as_posix())}
        if not path.suffix:
            variants |= {p + ".md" for p in variants}
        placeholders = ",".join("?" for _ in variants)
        hits = db.execute(
            f"SELECT path,revision FROM files WHERE path IN ({placeholders})",
            tuple(variants),
        ).fetchall()
        if not hits and len(path.parts) == 1:
            hits = db.execute(
                "SELECT path,revision FROM files WHERE "
                "substr(path,-length(?))=? LIMIT 2",
                ("/" + path.stem + ".md", "/" + path.stem + ".md"),
            ).fetchall()
        if len(hits) == 1:
            destination = Citation(doc.source, *hits[0])
            resolved.append((name, destination.handle))
    return resolved


@dataclass(frozen=True)
class TextRange:
    text: str
    section: str
    location: str


@dataclass(frozen=True)
class IndexedReading:
    """A verified file and requested coordinates within an open transaction."""

    citation: Citation
    path: Path
    start: int
    end: int
    outline: bool
    modified: int
    metadata: str
    _structure: str
    _links: str
    _db: sqlite3.Connection

    def sections(self) -> Iterator[tuple[int, str]]:
        """Decode block lengths and headings only when navigation needs them."""
        for size, _, section, _ in json.loads(self._structure):
            yield size, section

    def length(self) -> int:
        row = self._db.execute(
            "SELECT start+length(body) FROM spans "
            "WHERE path=? ORDER BY start DESC LIMIT 1",
            (self.citation.path,),
        ).fetchone()
        return row[0] if row else 0

    def read(self, start: int, finish: int) -> TextRange:
        db, doc = self._db, self.citation
        rows = db.execute(
            "SELECT start,body,section,location FROM spans "
            "WHERE path=? AND start<? AND start+length(body)>? ORDER BY start",
            (doc.path, finish, start),
        ).fetchall()
        if not rows:
            raise ValueError(f"Missing indexed text for {doc.path} at {start}")
        first = rows[0]
        offset = start - first["start"]
        text = "".join(row["body"] for row in rows)[offset : offset + finish - start]
        if len(text) != finish - start:
            raise ValueError(f"Incomplete text for {doc.path}: {start}–{finish}")
        return TextRange(text, first["section"], first["location"])

    def section_bounds(self, start: int, total: int, section: str) -> tuple[int, int]:
        left, right = self._db.execute(
            """SELECT coalesce(max(start+length(body)) FILTER (WHERE start<?),0),
                      coalesce(min(start) FILTER (WHERE start>?),?)
               FROM spans WHERE path=? AND section<>?""",
            (start, start, total, self.citation.path, section),
        ).fetchone()
        return left, right

    def links_in(self, text: str) -> tuple[tuple[str, str], ...]:
        links = [name for name in json.loads(self._links) if name in text]
        return tuple(resolve_links(self._db, self.citation, links))


@contextmanager
def open_readings(
    sources: list[Source], identities: list[str]
) -> Iterator[dict[str, IndexedReading]]:
    """Pin a single index snapshot per source and verify each requested file once."""
    readings: dict[str, IndexedReading] = {}
    verified: set[Citation] = set()
    with ExitStack() as stack:
        snapshots = {
            source: stack.enter_context(snapshot(source))
            for source in sources
            if source.indexed()
        }
        for identity in identities:
            reference = parse_reference(identity)
            matches: list[tuple[Source, sqlite3.Row]] = []
            for source, db in snapshots.items():
                if isinstance(reference, CompactReference):
                    key = reference.document(source.origin)
                    row = db.execute(
                        "SELECT * FROM files WHERE document=?", (key,)
                    ).fetchone()
                elif reference.matches(source.origin):
                    row = db.execute(
                        "SELECT * FROM files WHERE key=? AND substr(revision,1,24)=?",
                        (reference.key, reference.revision),
                    ).fetchone()
                else:
                    continue
                if row:
                    matches.append((source, row))
            if len(matches) > 1:
                raise ValueError(
                    f"Ambiguous archive reference {identity}. Select a store."
                )
            if not matches:
                raise ValueError(
                    f"Archive revision unavailable for {identity}. Search again."
                )
            source, file = matches[0]
            citation = Citation(source.origin, file["path"], file["revision"])
            if citation not in verified:
                source.verify(citation)
                verified.add(citation)
            readings[identity] = IndexedReading(
                citation=citation,
                path=source.root / citation.path,
                start=reference.start,
                end=reference.end,
                outline=reference.outline,
                modified=file["modified"],
                metadata=file["metadata"],
                _structure=file["structure"],
                _links=file["links"],
                _db=snapshots[source],
            )
        yield readings

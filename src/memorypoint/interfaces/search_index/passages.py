"""Typed reads from one stable index snapshot."""

import json
import sqlite3
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from memorypoint.interfaces.embeddings import Vector

from memorypoint.domain.lexical import folded

from .database import searchable, snapshot
from .source import RecordSource, Source

IndexReadError = sqlite3.Error


@dataclass(frozen=True)
class VectorBatch:
    """Rows of a decoded matrix in the same order as their passage IDs."""

    ids: tuple[int, ...]
    vectors: "Vector"


class Span(NamedTuple):
    """Indexed passage with the file version that produced it."""

    id: int
    path: str
    start: int
    body: str
    location: str
    section: str
    kind: str
    revision: str
    modified: int
    metadata: str


_SPANS = """SELECT spans.id,path,start,body,location,section,kind,
            revision,modified,metadata
            FROM spans JOIN files USING(path)"""


@dataclass(frozen=True)
class PassageIndex:
    """Read metadata, candidates and evidence from the same transaction."""

    _db: sqlite3.Connection

    def available(self, label: str, warnings: list[str], *, semantic: bool) -> bool:
        return searchable(self._db, label, warnings, semantic=semantic)

    def issues(self) -> Iterator[tuple[str, str]]:
        rows = self._db.execute(
            "SELECT path,warning FROM files WHERE warning<>'' ORDER BY path"
        )
        yield from map(tuple, rows)

    def newest(self, limit: int) -> Iterator[Span]:
        rows = self._db.execute(
            _SPANS + " WHERE start=0 ORDER BY modified DESC,path LIMIT ?", (limit,)
        )
        for row in rows:
            yield Span(*row)

    def matching(self, matches: Collection[int]) -> Iterator[Span]:
        rows = self._db.execute(
            _SPANS + " WHERE spans.id IN (SELECT value FROM json_each(?)) "
            "ORDER BY spans.path, spans.start",
            (json.dumps(sorted(matches)),),
        )
        for row in rows:
            yield Span(*row)

    def following(self, path: str, start: int) -> Span | None:
        row = self._db.execute(
            _SPANS + " WHERE path=? AND start=?", (path, start)
        ).fetchone()
        return Span(*row) if row is not None else None

    def neighbors(
        self, path: str, start: int, end: int, section: str, location: str, window: int
    ) -> Iterator[tuple[int, str]]:
        rows = self._db.execute(
            """SELECT start,body FROM spans WHERE path=? AND start BETWEEN ? AND ?
               AND start<>? AND section=? AND location=? AND kind='text'""",
            (path, start - window, end, start, section, location),
        )
        yield from map(tuple, rows)

    def structure(self, path: str) -> list[tuple[int, str, str, str]]:
        row = self._db.execute(
            "SELECT structure FROM files WHERE path=?", (path,)
        ).fetchone()
        return [
            (length, location, section, kind)
            for length, location, section, kind in json.loads(row[0])
        ]

    def lexical(
        self,
        alternatives: tuple[str, ...],
        phrases: tuple[str, ...],
        weights: tuple[float, float, float, float],
        limit: int | None,
    ) -> dict[int, float]:
        """Verify literal phrases before limiting the candidate set."""
        if not alternatives:
            return {}
        expression = " OR ".join(f'"{term}"' for term in alternatives)
        params = (*weights, expression, -1 if limit is None else limit)
        if phrases:

            def contains(path: str, metadata: str, section: str, body: str) -> bool:
                fields = [folded(field) for field in (path, metadata, section, body)]
                return all(any(p in field for field in fields) for p in phrases)

            self._db.create_function(
                "contains_phrases", 4, contains, deterministic=True
            )
            rows = self._db.execute(
                """SELECT terms.rowid, -bm25(terms,?,?,?,?) AS score
                   FROM terms JOIN spans ON terms.rowid=spans.id JOIN files USING(path)
                   WHERE terms MATCH ? AND
                      contains_phrases(path,metadata,spans.section,spans.body)
                   ORDER BY score DESC,terms.rowid LIMIT ?""",
                params,
            )
        else:
            rows = self._db.execute(
                """SELECT rowid,-bm25(terms,?,?,?,?) AS score FROM terms
                   WHERE terms MATCH ? ORDER BY score DESC,rowid LIMIT ?""",
                params,
            )
        return dict(rows)

    def embeddings(self, eligible: set[int] | None) -> Iterator[VectorBatch]:
        statement = (
            "SELECT spans.id,embedding FROM spans JOIN vectors USING(input_hash) "
            "WHERE embedding IS NOT NULL"
        )
        params: tuple[str, ...] = ()
        if eligible is not None:
            statement += " AND spans.id IN (SELECT value FROM json_each(?))"
            params = (json.dumps(list(eligible)),)
        rows = self._db.execute(statement + " ORDER BY spans.id", params)
        while batch := rows.fetchmany(512):
            import numpy as np

            vectors = np.frombuffer(
                b"".join(row[1] for row in batch), dtype=np.float32
            ).reshape(len(batch), -1)
            yield VectorBatch(tuple(row[0] for row in batch), vectors)

    def text_fields(
        self, keywords: Collection[int]
    ) -> Iterator[tuple[int, str, str, str, str]]:
        rows = self._db.execute(
            "SELECT rowid,body,section,title,properties FROM terms "
            "WHERE rowid IN (SELECT value FROM json_each(?))",
            (json.dumps(list(keywords)),),
        )
        yield from map(tuple, rows)


@contextmanager
def open_index(source: Source | RecordSource) -> Iterator[PassageIndex]:
    """Keep a read transaction alive throughout ranking and excerpt selection."""
    with snapshot(source) as db:
        yield PassageIndex(db)

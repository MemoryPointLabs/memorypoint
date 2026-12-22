"""Keep durable and temporary record indexes tied to the selected revisions."""

import sqlite3
from collections.abc import Iterable, Iterator, Mapping
from contextlib import closing, contextmanager
from pathlib import Path
from threading import Event

from .database import (
    SCHEMA,
    File,
    finish_scan,
    replace,
    searchable,
    snapshot,
)
from .passages import PassageIndex
from .source import IndexDocument, IndexingPolicy, RecordSource


def reconcile_records(
    db: sqlite3.Connection, source: RecordSource, stop: Event, policy: IndexingPolicy
) -> None:
    """Only parse changed files. Damaged or removed revisions lose their postings."""
    existing = dict(db.execute("SELECT path, stamp FROM files"))
    for path in sorted(source.root.glob("*/*.json")):
        if stop.is_set():
            return
        if path.is_symlink() or path.parent.is_symlink():
            continue
        file = File.inspect(source.root, path)
        if existing.get(file.name) == file.stamp:
            del existing[file.name]
            continue
        record = source.read(path)
        if record is None:
            continue
        existing.pop(file.name, None)
        replace(db, file, record, policy)
    finish_scan(db, existing.keys())


def indexed_passages(
    db: sqlite3.Connection, current: Mapping[str, str]
) -> dict[int, tuple[str, int, int]]:
    """Only a live revision may contribute evidence, even during a branch switch."""
    indexed: dict[int, tuple[str, int, int]] = {}
    for row, path, saved, start, length in db.execute(
        "SELECT spans.id,path,revision,start,length(body) "
        "FROM spans JOIN files USING(path)"
    ):
        identity = Path(path).stem
        if current.get(identity) == saved:
            indexed[row] = identity, start, start + length
    return indexed


@contextmanager
def record_passages(
    source: RecordSource,
    current: Mapping[str, str],
    warnings: list[str],
    *,
    semantic: bool,
) -> Iterator[tuple[PassageIndex, dict[int, tuple[str, int, int]]]]:
    """Reject stale revisions while retaining a stable transaction for scoring."""
    with snapshot(source) as db:
        indexed = (
            indexed_passages(db, current)
            if searchable(db, source.store, warnings, semantic=semantic)
            else {}
        )
        yield PassageIndex(db), indexed


@contextmanager
def pending_passages(
    records: Iterable[tuple[str, IndexDocument]], policy: IndexingPolicy
) -> Iterator[tuple[PassageIndex, dict[int, tuple[str, int, int]]]]:
    """Index unsynchronized revisions in memory for this search only."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SCHEMA)
        current = {}
        for identity, record in records:
            current[identity] = record.revision
            file = File(f"{identity}.json", record.revision, 0)
            replace(db, file, record, policy)
        yield PassageIndex(db), indexed_passages(db, current)

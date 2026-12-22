"""Schema, snapshots and passage storage for each disposable SQLite index."""

import hashlib
import json
import sqlite3
import stat
from collections.abc import Collection, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from memorypoint.domain.documents.citations import digest, document_key
from memorypoint.domain.lexical import projection

from .source import IndexDocument, IndexingPolicy, RecordSource, Source

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS files(
    path TEXT PRIMARY KEY, key TEXT NOT NULL UNIQUE, document BLOB UNIQUE NOT NULL,
    stamp TEXT NOT NULL,
    modified INTEGER NOT NULL, revision TEXT NOT NULL, metadata TEXT NOT NULL,
    links TEXT NOT NULL, warning TEXT NOT NULL, structure TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS spans(
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, start INTEGER NOT NULL,
    body TEXT NOT NULL, location TEXT NOT NULL, section TEXT NOT NULL,
    kind TEXT NOT NULL, input_hash BLOB NOT NULL, UNIQUE(path,start));
CREATE INDEX IF NOT EXISTS by_input ON spans(input_hash);
CREATE TABLE IF NOT EXISTS vectors(
    id INTEGER PRIMARY KEY, input_hash BLOB UNIQUE NOT NULL, embedding BLOB);
CREATE INDEX IF NOT EXISTS pending ON vectors(id) WHERE embedding IS NULL;
CREATE TABLE IF NOT EXISTS removed(input_hash BLOB PRIMARY KEY);
CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(body,section,title,properties);
CREATE TRIGGER IF NOT EXISTS remove_terms AFTER DELETE ON spans BEGIN
    DELETE FROM terms WHERE rowid=old.id;
    INSERT OR IGNORE INTO removed VALUES(old.input_hash);
END;
CREATE TABLE IF NOT EXISTS status(
    id INTEGER PRIMARY KEY CHECK(id=1), scanning INTEGER NOT NULL,
    error TEXT NOT NULL);
INSERT OR IGNORE INTO status VALUES(1,1,'');
"""


@contextmanager
def snapshot(source: Source | RecordSource) -> Iterator[sqlite3.Connection]:
    try:
        with closing(
            sqlite3.connect(source.index.as_uri() + "?mode=ro", uri=True)
        ) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            yield db
    except sqlite3.Error as exc:
        raise OSError(f"Cannot read index for {source.alias}: {exc}") from exc


def searchable(
    db: sqlite3.Connection, label: str, warnings: list[str], *, semantic: bool
) -> bool:
    """Keep committed passages searchable while reporting incomplete coverage."""
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='status'").fetchone():
        warnings.append(f"{label}: indexing pending")
        return False
    state = db.execute("SELECT scanning,error FROM status").fetchone()
    if state and state["error"]:
        warnings.append(f"{label}: {state['error']}")
    elif not state or state["scanning"]:
        warnings.append(f"{label}: scanning")
    elif (
        semantic
        and db.execute(
            "SELECT 1 FROM vectors WHERE embedding IS NULL LIMIT 1"
        ).fetchone()
    ):
        warnings.append(f"{label}: semantic indexing pending")
    return True


@dataclass(frozen=True)
class File:
    name: str
    stamp: str
    modified: int

    @classmethod
    def inspect(cls, root: Path, path: Path) -> "File":
        info = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Not a regular archive file: {path}")
        stamp = f"{info.st_ino}:{info.st_size}:{info.st_mtime_ns}:{info.st_ctime_ns}"
        return cls(path.relative_to(root).as_posix(), stamp, info.st_mtime_ns)


def replace(
    db: sqlite3.Connection,
    file: File,
    entry: IndexDocument,
    policy: IndexingPolicy,
) -> None:
    """Readers see either the previous document or all new searchable spans."""
    doc = entry.document
    with db:
        db.execute("DELETE FROM spans WHERE path=?", (file.name,))
        db.execute("DELETE FROM files WHERE path=?", (file.name,))
        db.execute(
            "INSERT INTO files VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                file.name,
                digest(file.name),
                document_key(file.name, entry.revision),
                file.stamp,
                file.modified,
                entry.revision,
                doc.metadata,
                json.dumps(doc.links, ensure_ascii=False),
                ", ".join(doc.warnings),
                json.dumps(
                    [
                        [len(block.text), block.location, block.section, block.kind]
                        for block in doc.blocks
                    ],
                    ensure_ascii=False,
                ),
            ),
        )
        title = projection(entry.title)
        properties = projection(doc.metadata + " " + " ".join(doc.links))
        for part in policy.split(doc):
            text = policy.encoder_input(part.section, part.text)
            fingerprint = hashlib.sha256(text.encode()).digest()
            db.execute(
                "INSERT OR IGNORE INTO vectors(input_hash) VALUES(?)", (fingerprint,)
            )
            cursor = db.execute(
                "INSERT INTO "
                "spans(path,start,body,location,section,kind,input_hash) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    file.name,
                    part.start,
                    part.text,
                    part.location,
                    part.section,
                    part.kind,
                    fingerprint,
                ),
            )
            db.execute(
                "INSERT INTO "
                "terms(rowid,body,section,title,properties) VALUES(?,?,?,?,?)",
                (
                    cursor.lastrowid,
                    projection(part.text),
                    projection(part.section),
                    title,
                    properties,
                ),
            )


def finish_scan(db: sqlite3.Connection, deleted: Collection[str]) -> None:
    """Remove orphaned vectors only after copies and renames have claimed them."""
    with db:
        if deleted:
            db.executemany("DELETE FROM spans WHERE path=?", ((p,) for p in deleted))
            db.executemany("DELETE FROM files WHERE path=?", ((p,) for p in deleted))
        db.execute(
            "DELETE FROM vectors WHERE input_hash IN (SELECT input_hash FROM removed) "
            "AND NOT EXISTS (SELECT 1 FROM spans "
            "WHERE spans.input_hash=vectors.input_hash)"
        )
        db.execute("DELETE FROM removed")
        db.execute("UPDATE status SET scanning=0,error=''")

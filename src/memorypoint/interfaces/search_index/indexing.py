"""Scan archive files and prepare complete revisions and vector batches."""

import hashlib
import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from threading import Event

from memorypoint.interfaces.documents import extract, supported

from .database import File, finish_scan, replace
from .source import IndexDocument, IndexingPolicy, Source


def walk_error(error: OSError) -> None:
    raise error


def inventory(root: Path) -> Iterator[File]:
    for name, folders, files in os.walk(root, onerror=walk_error):
        directory = Path(name)
        folders[:] = [
            f
            for f in folders
            if not f.startswith(".") and not (directory / f).is_symlink()
        ]
        for filename in sorted(files):
            path = directory / filename
            if filename.startswith((".", "~$")) or not supported(path):
                continue
            if path.is_file() and not path.is_symlink():
                yield File.inspect(root, path)


def reconcile(
    db: sqlite3.Connection, source: Source, stop: Event, policy: IndexingPolicy
) -> None:
    """Refresh changed archive files and publish complete revisions under lock."""
    existing = {
        name: (stamp, revision)
        for name, stamp, revision in db.execute("SELECT path,stamp,revision FROM files")
    }
    changed: list[tuple[File, str | None]] = []
    for file in inventory(source.root):
        if stop.is_set():
            return
        previous = existing.pop(file.name, None)
        if previous is None or previous[0] != file.stamp:
            changed.append((file, previous[1] if previous else None))
    if (
        not changed
        and not existing
        and not db.execute("SELECT 1 FROM removed LIMIT 1").fetchone()
    ):
        with db:
            db.execute("UPDATE status SET scanning=0,error='' WHERE scanning=1")
        return
    with db:
        db.execute("UPDATE status SET scanning=1,error=''")
    for file, previous_revision in changed:
        if stop.is_set():
            return
        path = source.checked_file(file.name)
        raw = path.read_bytes()
        revision = hashlib.sha256(raw).hexdigest()
        document = None
        if revision != previous_revision:
            document = extract(path, raw)
        if file != File.inspect(source.root, path):
            raise OSError(f"Archive file changed during indexing: {file.name}")
        if document is None:
            with db:
                db.execute(
                    "UPDATE files SET stamp=?,modified=? WHERE path=?",
                    (file.stamp, file.modified, file.name),
                )
            continue
        entry = IndexDocument(revision=revision, title=file.name, document=document)
        replace(db, file, entry, policy)
    if not source.available():
        raise OSError(f"Unavailable archive source: {source.alias}")
    finish_scan(db, existing.keys())


def embed_batch(db: sqlite3.Connection, policy: IndexingPolicy) -> bool:
    """Only the source owner consumes the durable set of unembedded passages."""
    # Dynamic INT8 inference is sensitive to batch composition. Preserve the
    # original passage order on a fresh build, including across restarts.
    rows = db.execute(
        """SELECT v.input_hash,s.section,s.body FROM vectors v JOIN spans s
           ON s.id=(SELECT id FROM spans WHERE input_hash=v.input_hash LIMIT 1)
           WHERE v.embedding IS NULL ORDER BY v.id LIMIT 12"""
    ).fetchall()
    if not rows:
        return False
    from memorypoint.interfaces.embeddings import encoder

    texts = [policy.encoder_input(section, body) for _, section, body in rows]
    vectors = encoder().encode(texts)
    with db:
        db.executemany(
            "UPDATE vectors SET embedding=? WHERE input_hash=?",
            (
                (vector.tobytes(), row[0])
                for row, vector in zip(rows, vectors, strict=True)
            ),
        )
        db.execute("UPDATE status SET error='' WHERE error<>''")
    return True

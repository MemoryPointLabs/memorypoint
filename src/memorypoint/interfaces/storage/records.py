"""Record persistence and recovery of interrupted publications."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from memorypoint.domain.records.form import FORM, normalized
from memorypoint.domain.records.json import JSONValue, json_value, same_json
from memorypoint.domain.records.models import (
    FORMAT_VERSION,
    LEGACY_FIELDS,
    SERVICE_ORDER,
    Record,
)
from memorypoint.domain.records.stored import stored_errors
from memorypoint.domain.workspace.models import Store

from .filesystem import SettingsError, directory_lock, write_json
from .stores import records_folder, store_checkout

CONFLICT_MARKERS = ("<<<<<<< ", "=======", ">>>>>>> ")


class RecoveryError(Exception):
    """An interrupted approved write needs the user's original checkout or files."""


def publish_records(
    store: Store, records: Sequence[Record], *, as_batch: bool = False
) -> None:
    """Validate the entire approved set before publishing any file or journal."""
    documents = []
    for record in records:
        data = _stored(record)
        if errors := stored_errors(data):
            raise SettingsError(f"{record['id']}: invalid record: {' '.join(errors)}")
        identity = _checked_id(store, data)
        path = records_folder(store) / record["kind"] / f"{identity}.json"
        documents.append((path, data))
    if len(documents) == 1 and not as_batch:
        path, data = documents[0]
        write_json(path, data)
    elif documents:
        _publish_batch(store, documents)


def _checked_id(store: Store, record: Mapping[str, object]) -> str:
    identity = record.get("id")
    if (
        not isinstance(identity, str)
        or not identity.startswith(store.name + "~")
        or "/" in identity
        or "\\" in identity
    ):
        raise SettingsError(f"invalid record id {identity!r}.")
    return identity


def _stored(record: Record) -> dict[str, object]:
    known = {"id", "kind", *(field.name for field in FORM[record["kind"]])}
    unknown = set(record) - known - set(LEGACY_FIELDS) - set(SERVICE_ORDER)
    if unknown:
        raise ValueError(f"{record['id']}: unknown fields {sorted(unknown)}")
    data = {"id": record["id"], **normalized(record)}
    for name in LEGACY_FIELDS:
        if name in record:
            data[name] = record.get(name)
    for name in SERVICE_ORDER:
        if name not in ("provenance", "metadata_history") or name in record:
            data[name] = record.get(name)
    data["format_version"] = record.get("format_version", FORMAT_VERSION)
    return data


def _journal(store: Store) -> Path:
    return store.directory / ".pending-write.json"


def _publish_batch(
    store: Store, documents: list[tuple[Path, dict[str, object]]]
) -> None:
    """Publish an approved batch under the session lock, resumable after a crash."""
    journal = _journal(store)
    if journal.exists():
        raise RecoveryError(
            f"Cannot start another record write: recover {journal} first."
        )
    changes = [{"before": _file_hash(path), "after": data} for path, data in documents]
    write_json(
        journal,
        {
            "base": str(store.directory),
            "checkout": store_checkout(store),
            "records": changes,
        },
    )
    recover_records(store)


def recover_records(store: Store) -> None:
    """Finish an interrupted approved batch under the session lock.

    A changed checkout or an external file edit blocks recovery rather than
    overwriting the new state. The journal remains available for explicit repair.
    """
    journal = _journal(store)
    if not journal.exists():
        return
    pending, problem = _read_json(journal)
    if problem:
        raise RecoveryError(f"Cannot recover approved record write: {problem}")
    assert pending is not None
    checkout = store_checkout(store)
    if (
        pending.get("base") != str(store.directory)
        or pending.get("checkout") != checkout
    ):
        raise RecoveryError(
            f"Cannot recover {journal}: the storage location, branch or commit "
            "changed. Return to the original checkout before reading or writing."
        )
    changes = pending.get("records")
    if not isinstance(changes, list) or not changes:
        raise RecoveryError(
            f"Cannot recover {journal}: records must be a non-empty list."
        )
    writes: list[tuple[Path, dict[str, JSONValue]]] = []
    for change in changes:
        if not isinstance(change, dict) or not isinstance(change.get("after"), dict):
            raise RecoveryError(
                f"Cannot recover {journal}: each change needs a record."
            )
        record = change["after"]
        assert isinstance(record, dict)
        errors = stored_errors(record)
        identity = record.get("id")
        kind = record.get("kind")
        if errors or not isinstance(identity, str) or kind not in FORM:
            raise RecoveryError(f"Cannot recover {journal}: invalid record: {errors}.")
        assert isinstance(kind, str)
        try:
            _checked_id(store, record)
        except SettingsError as error:
            raise RecoveryError(f"Cannot recover {journal}: {error}") from error
        path = records_folder(store) / kind / f"{identity}.json"
        before = change.get("before")
        if before is not None and not isinstance(before, str):
            raise RecoveryError(f"Cannot recover {journal}: invalid prior file hash.")
        current_hash = _file_hash(path)
        if current_hash == before:
            writes.append((path, record))
            continue
        current, read_error = _read_json(path) if path.exists() else (None, None)
        if read_error or not same_json(current, record):
            raise RecoveryError(
                f"Cannot recover {journal}: {path} changed outside the approved "
                "write. Restore its original or approved contents before recovery."
            )
    for path, record in writes:
        write_json(path, record)
    journal.unlink()


def _file_hash(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def read_record(store: Store, path: Path) -> tuple[Record | None, str | None]:
    """Check the same record format and file identity for reads and indexing."""
    data, problem = _read_json(path)
    if problem:
        return None, problem
    assert data is not None
    if "see_also" in data:
        return None, (
            f"{path} uses the old see_also field. "
            "Migrate this project's record files to related "
            "before using Memory Point 3."
        )
    violations = stored_errors(data)
    if (
        data.get("id") != path.stem
        or data.get("kind") != path.parent.name
        or not path.stem.startswith(store.name + "~")
    ):
        violations.append("Record id or kind does not match its file path.")
    if violations:
        return None, f"{path} is invalid: {' '.join(violations)}"
    return cast(Record, data), None


def read_records(store: Store) -> tuple[list[Record], list[str]]:
    """All readable records of a folder, and a line for each damaged file."""
    records: list[Record] = []
    problems = []
    for path in sorted(records_folder(store).glob("*/*.json")):
        record, problem = read_record(store, path)
        if problem:
            problems.append(problem)
            continue
        assert record is not None
        records.append(record)
    return records, problems


def snapshot(store: Store) -> tuple[list[Record], list[str]]:
    """Read a coherent store after completing any interrupted write."""
    with directory_lock(store.directory):
        recover_records(store)
        return read_records(store)


def _read_json(path: Path) -> tuple[dict[str, JSONValue] | None, str | None]:
    shown = str(path)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        return None, (
            f"{shown} is not valid UTF-8 (byte {error.start}). "
            "Fix: restore or correct the file."
        )
    if any(line.startswith(CONFLICT_MARKERS) for line in text.splitlines()):
        return None, (
            f"{shown} has Git merge conflict markers. "
            "Fix: resolve the merge conflict in this file."
        )
    try:
        data = json_value(json.loads(text), shown)
    except json.JSONDecodeError as error:
        fix = "correct the file"
        return None, f"{shown} is not valid JSON (line {error.lineno}). Fix: {fix}."
    except ValueError as error:
        return None, str(error)
    if not isinstance(data, dict):
        return (
            None,
            f"{shown} must contain a JSON object. Fix: restore or correct the file.",
        )
    return data, None

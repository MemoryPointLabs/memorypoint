"""Atomic JSON documents and locks shared by the local stores."""

import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock

from memorypoint.domain.records.json import JSONValue, json_value

FOLDER = ".memorypoint"
SETTINGS = "settings.json"


class SettingsError(ValueError):
    """An invalid descriptor or conflicting registration needs attention."""


def read_settings(path: Path) -> dict[str, JSONValue]:
    try:
        document = json_value(json.loads(path.read_text(encoding="utf-8")), str(path))
    except (OSError, ValueError) as error:
        raise SettingsError(f"Cannot read settings {path}: {error}") from error
    if not isinstance(document, dict):
        raise SettingsError(f"Expected a JSON object in {path}")
    return document


def write_json(path: Path, document: object) -> None:
    """Publish one complete JSON document in its destination directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            json.dump(document, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def directory_lock(directory: Path) -> Iterator[None]:
    """Serialize record and manifest operations in this directory."""
    if os.name == "posix":
        import fcntl

        descriptor = os.open(directory, os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)
    else:
        with FileLock(directory / ".write.lock"):
            yield

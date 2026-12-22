"""Opt-in local JSON diagnostics. stdout belongs to the calling protocol."""

import json
import os
import sys
from collections.abc import Callable, Mapping
from enum import IntEnum


class LogConfigurationError(ValueError):
    """An invalid output policy must be reported before the operation runs."""


class Level(IntEnum):
    DEBUG = 10
    INFO = 20
    WARNING = 30
    ERROR = 40


def threshold() -> Level | None:
    """Resolve the local output policy once per operation."""
    output = os.environ.get("MEMORYPOINT_LOG_OUTPUT", "off")
    if output == "off":
        return None
    if output != "stderr":
        raise LogConfigurationError("MEMORYPOINT_LOG_OUTPUT must be off or stderr")
    level = os.environ.get("MEMORYPOINT_LOG_LEVEL", "INFO").upper()
    if level not in Level.__members__:
        raise LogConfigurationError(
            "MEMORYPOINT_LOG_LEVEL must be DEBUG, INFO, WARNING or ERROR"
        )
    return Level[level]


def emit(entry: Mapping[str, object], diagnostic: Callable[[str], None] | None) -> None:
    """Publish one complete JSON line without touching the response stream."""
    line = json.dumps(entry, separators=(",", ":")) + "\n"
    if diagnostic is not None:
        diagnostic(line)
        return
    sys.stderr.write(line)
    sys.stderr.flush()

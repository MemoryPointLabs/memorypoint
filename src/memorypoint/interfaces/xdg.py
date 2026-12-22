"""Resolve Memory Point's per-user directories for settings and integrations."""

import os
from pathlib import Path


def _directory(variable: str, fallback: Path) -> Path:
    configured = Path(os.environ.get(variable, ""))
    return (configured if configured.is_absolute() else fallback) / "memorypoint"


def config_directory(home: Path) -> Path:
    return _directory("XDG_CONFIG_HOME", home / ".config")


def data_directory(home: Path) -> Path:
    return _directory("XDG_DATA_HOME", home / ".local/share")

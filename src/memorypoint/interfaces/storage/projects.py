"""Find the nearest project descriptor in the local checkout."""

import hashlib
import os
import re
from collections.abc import Iterator
from pathlib import Path

from memorypoint.domain.records.scope import STORE_WIDE, is_pattern
from memorypoint.domain.workspace.models import Project
from memorypoint.domain.workspace.selectors import PROJECT_NAME

from .filesystem import FOLDER, SETTINGS, SettingsError, read_settings
from .stores import from_descriptor

PROJECT_MARKER = Path(FOLDER) / SETTINGS


def discover_project(start: Path) -> Project:
    start = start.resolve()
    for root in (start, *start.parents):
        directory = root / FOLDER
        if not (directory / SETTINGS).is_file():
            continue
        settings = read_settings(directory / SETTINGS)
        name = settings.get("project")
        if not isinstance(name, str) or not re.fullmatch(PROJECT_NAME, name):
            raise SettingsError(f"{directory}: expected a portable project name")
        embedded = from_descriptor(directory, settings) if "store" in settings else None
        return Project(root, name, folder_key(root), embedded)
    return Project(start, None, folder_key(start), None)


def folder_key(root: Path) -> str:
    return "@local/" + hashlib.sha256(os.fsencode(root)).hexdigest()


def missing_paths(project: Project, scopes: list[str]) -> Iterator[tuple[int, str]]:
    """Check only literal paths in this checkout and preserve their form positions."""
    for number, scope in enumerate(scopes, start=1):
        if scope == STORE_WIDE or is_pattern(scope):
            continue
        local = project.local_path(scope)
        if local is not None and not local.exists():
            yield number, scope

"""Archive bindings in user settings. Validate only the requested store."""

import re
from dataclasses import dataclass
from pathlib import Path

from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.workspace.selectors import NAME

from .filesystem import SettingsError


@dataclass(frozen=True)
class ArchiveBindings:
    """A malformed archive entry must not block unrelated record requests."""

    _configured: JSONValue

    def for_store(self, store: str) -> dict[str, str]:
        if not isinstance(self._configured, dict):
            raise SettingsError("archive_sources must map store names to local folders")
        paths = self._configured.get(store, {})
        if not isinstance(paths, dict):
            raise SettingsError(
                f"archive_sources.{store} must map source names to paths"
            )
        entries = {}
        for alias, location in paths.items():
            if (
                not re.fullmatch(NAME, alias)
                or alias == "archive"
                or not isinstance(location, str)
                or not Path(location).is_absolute()
            ):
                raise SettingsError(f"Invalid archive binding {store}/{alias}")
            entries[alias] = location
        return entries

"""Per-user XDG configuration and store registration."""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from filelock import FileLock

from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.workspace.models import (
    DEFAULT,
    PersonalScope,
    Store,
    StoreConnection,
)
from memorypoint.domain.workspace.preferences import (
    DEFAULT_WINDOW_SCALE,
    ConfirmationMode,
)
from memorypoint.domain.workspace.selectors import NAME
from memorypoint.interfaces.xdg import config_directory, data_directory

from .archive import ArchiveBindings
from .filesystem import SETTINGS, SettingsError, read_settings, write_json
from .stores import read_store


@dataclass(frozen=True)
class SettingsSnapshot:
    connections: dict[str, StoreConnection]
    personal_scope: PersonalScope
    archives: ArchiveBindings
    confirmation: ConfirmationMode
    confirmation_window_scale: int


@dataclass(frozen=True)
class UserSettings:
    """XDG configuration and the user's built-in store."""

    settings: Path
    data: Path

    @classmethod
    def for_home(cls, home: Path) -> "UserSettings":
        return cls(config_directory(home) / SETTINGS, data_directory(home))

    @property
    def indexes(self) -> Path:
        return self.data / ".indexes"

    @property
    def extractions(self) -> Path:
        return self.data / ".extractions"

    @property
    def personal(self) -> Path:
        return self.data / DEFAULT

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.settings.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(self.settings.with_suffix(".lock"), is_singleton=True):
            yield

    def install(self) -> None:
        with self.locked():
            settings: dict[str, JSONValue]
            if self.settings.exists():
                settings = read_settings(self.settings)
            else:
                settings = {
                    "stores": {},
                    "exclude_paths": [],
                    "confirmation": ConfirmationMode.AUTO.value,
                }
            if "confirmation_window_scale" not in settings:
                settings["confirmation_window_scale"] = DEFAULT_WINDOW_SCALE
                write_json(self.settings, settings)
            if not (self.personal / SETTINGS).exists():
                write_json(self.personal / SETTINGS, {"store": DEFAULT})
            self.personal.joinpath("records").mkdir(exist_ok=True)
            (self.personal / "archive").mkdir(exist_ok=True)

    def snapshot(self) -> SettingsSnapshot:
        """Read the initial user preferences and registrations together."""
        if not self.settings.exists() or not (self.personal / SETTINGS).exists():
            self.install()
        settings = read_settings(self.settings)
        return SettingsSnapshot(
            connections=self._connections(settings),
            personal_scope=self._personal_scope(settings),
            archives=ArchiveBindings(settings.get("archive_sources", {})),
            confirmation=self._confirmation(settings),
            confirmation_window_scale=self._confirmation_window_scale(settings),
        )

    def registry(self) -> tuple[dict[str, StoreConnection], ArchiveBindings]:
        """Background discovery must not create settings or open a workspace."""
        settings = read_settings(self.settings) if self.settings.is_file() else {}
        return self._connections(settings), ArchiveBindings(
            settings.get("archive_sources", {})
        )

    @contextmanager
    def edit_bindings(self, store: str) -> Iterator[dict[str, str]]:
        """Read, validate and replace a single store's bindings under one lock."""
        with self.locked():
            settings = read_settings(self.settings)
            configured = settings.setdefault("archive_sources", {})
            entries = ArchiveBindings(configured).for_store(store)
            yield entries
            assert isinstance(configured, dict)
            configured[store] = dict(entries)
            write_json(self.settings, settings)

    def _confirmation(self, settings: dict[str, JSONValue]) -> ConfirmationMode:
        """A local user preference, overridable for a single server process."""
        mode = os.environ.get(
            "MEMORYPOINT_CONFIRMATION",
            settings.get("confirmation", ConfirmationMode.AUTO),
        )
        try:
            if not isinstance(mode, str):
                raise ValueError("expected a confirmation mode name")
            return ConfirmationMode(mode)
        except ValueError as exc:
            raise SettingsError(
                f"{self.settings}: invalid confirmation mode {mode!r}. "
                "Use auto, gui, elicitation or agent."
            ) from exc

    def _confirmation_window_scale(self, settings: dict[str, JSONValue]) -> int:
        """Return the desktop zoom as a percentage of the system scale."""
        scale = settings.get("confirmation_window_scale", DEFAULT_WINDOW_SCALE)
        if type(scale) is not int or not 85 <= scale <= 150:
            raise SettingsError(
                f"{self.settings}: confirmation_window_scale must be an integer "
                f"from 85 to 150, got {scale!r}."
            )
        return scale

    def _connections(
        self, settings: dict[str, JSONValue]
    ) -> dict[str, StoreConnection]:
        """Known local copies, including stores the user explicitly disconnected."""
        entries = settings.get("stores", {})
        if not isinstance(entries, dict):
            raise SettingsError(f"{self.settings}: stores must map names to paths")
        detached = settings.get("disconnected_stores", [])
        if not isinstance(detached, list) or not all(
            isinstance(n, str) and n in entries for n in detached
        ):
            raise SettingsError(
                f"{self.settings}: disconnected_stores must list known stores"
            )
        connections = {DEFAULT: StoreConnection(self.personal)}
        for name, location in entries.items():
            if (
                name == DEFAULT
                or not re.fullmatch(NAME, name)
                or not isinstance(location, str)
                or not Path(location).expanduser().is_absolute()
            ):
                raise SettingsError(
                    f"{self.settings}: invalid store {name!r}: {location!r}"
                )
            connections[name] = StoreConnection(
                Path(location).expanduser().resolve(), name not in detached
            )
        return connections

    def _save_connection(
        self, settings: dict[str, JSONValue], name: str, connection: StoreConnection
    ) -> None:
        connections = self._connections(settings)
        connections[name] = connection
        settings["stores"] = {
            n: str(c.directory) for n, c in connections.items() if n != DEFAULT
        }
        settings["disconnected_stores"] = list[JSONValue](
            sorted(n for n, c in connections.items() if not c.connected)
        )
        write_json(self.settings, settings)

    def discover(self, store: Store) -> StoreConnection:
        """Register a first checkout without overriding an explicit local choice."""
        with self.locked():
            settings = read_settings(self.settings)
            known = self._connections(settings).get(store.name)
            if known is not None:
                return known
            if read_store(store.directory) != store:
                raise SettingsError(f"Store descriptor changed at {store.directory}")
            connection = StoreConnection(store.directory)
            self._save_connection(settings, store.name, connection)
            return connection

    @contextmanager
    def changing_connection(
        self, name: str, previous: StoreConnection | None, desired: StoreConnection
    ) -> Iterator[None]:
        """Publish only the approved transition, after its descriptor is ready."""
        with self.locked():
            settings = read_settings(self.settings)
            if self._connections(settings).get(name) != previous:
                raise SettingsError(f"Connection to {name!r} changed before the update")
            yield
            if previous != desired:
                self._save_connection(settings, name, desired)

    def _personal_scope(self, settings: dict[str, JSONValue]) -> PersonalScope:
        entries = settings.get("exclude_paths", [])
        if not isinstance(entries, list):
            raise SettingsError(
                f"{self.settings}: exclude_paths must be a list of directories"
            )
        paths: list[Path] = []
        for entry in entries:
            if not isinstance(entry, str) or not Path(entry).expanduser().is_absolute():
                raise SettingsError(
                    f"{self.settings}: exclude_paths needs an absolute directory, "
                    f"got {entry!r}"
                )
            paths.append(Path(entry).expanduser().resolve())
        return PersonalScope(tuple(paths))

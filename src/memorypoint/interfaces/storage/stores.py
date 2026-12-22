"""Read and publish store descriptors while preserving unrelated fields."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.workspace.models import Store
from memorypoint.domain.workspace.selectors import NAME, SELECTOR
from memorypoint.interfaces.git.checkout import revision

from .filesystem import (
    SETTINGS,
    SettingsError,
    directory_lock,
    read_settings,
    write_json,
)


def read_store(directory: Path) -> Store:
    return from_descriptor(directory, read_settings(directory / SETTINGS))


def from_descriptor(directory: Path, descriptor: dict[str, JSONValue]) -> "Store":
    name = descriptor.get("store")
    selectors = descriptor.get("applies_to", [])
    language = descriptor.get("language", "English")
    if not isinstance(name, str) or not re.fullmatch(NAME, name):
        raise SettingsError(f"{directory}: invalid store name {name!r}")
    if not isinstance(selectors, list) or not all(
        isinstance(entry, str) and re.fullmatch(SELECTOR, entry) for entry in selectors
    ):
        raise SettingsError(f"{directory}: invalid applies_to {selectors!r}")
    if not isinstance(language, str) or not language.strip():
        raise SettingsError(f"{directory}: invalid record language {language!r}")
    return Store(name, directory, tuple(str(entry) for entry in selectors), language)


def records_folder(store: Store) -> Path:
    return store.directory / "records"


def archive_folder(store: Store) -> Path:
    return store.directory / "archive"


def store_checkout(store: Store) -> list[str]:
    """Also bind approvals to the Git revision when this is a checkout."""
    identity = [
        str(store.directory),
        str(store.directory.stat().st_ino),
        hashlib.sha256((store.directory / SETTINGS).read_bytes()).hexdigest(),
    ]
    return identity + revision(store.directory)


@dataclass(frozen=True)
class Descriptor:
    """A descriptor snapshot used to detect concurrent changes on publication."""

    directory: Path
    _original: dict[str, JSONValue] | None

    @classmethod
    def read(cls, directory: Path, *, creating: bool = False) -> "Descriptor":
        path = directory / SETTINGS
        if creating and not path.exists():
            return cls(directory, None)
        return cls(directory, read_settings(path))

    @property
    def path(self) -> Path:
        return self.directory / SETTINGS

    @property
    def name(self) -> str | None:
        name = self._original.get("store") if self._original else None
        return name if isinstance(name, str) else None

    @property
    def project(self) -> str | None:
        name = self._original.get("project") if self._original else None
        if name is not None and not isinstance(name, str):
            raise SettingsError(f"{self.path}: invalid portable project name {name!r}")
        return name

    @property
    def exists(self) -> bool:
        return self._original is not None

    @property
    def project_only(self) -> bool:
        return (
            self._original is not None
            and "project" in self._original
            and "store" not in self._original
        )

    def prepare(
        self,
        name: str,
        project: str | None,
        language: str | None,
        applies_to: tuple[str, ...] | None,
    ) -> "DescriptorUpdate":
        data = dict(self._original or {})
        if project is not None:
            data["project"] = project
        data["store"] = name
        if language is not None:
            data["language"] = language
        if applies_to is not None:
            data["applies_to"] = list(applies_to)
        store = from_descriptor(self.directory, data)
        return DescriptorUpdate(store, self._original, data)


@dataclass(frozen=True)
class DescriptorUpdate:
    store: Store
    _original: dict[str, JSONValue] | None
    _settings: dict[str, JSONValue]

    @property
    def path(self) -> Path:
        return self.store.directory / SETTINGS

    @property
    def changed(self) -> bool:
        return self._original != self._settings

    def publish(self) -> bool:
        original = self._original
        directory = self.store.directory
        manifest = self.path
        creating = original is None or "store" not in original
        if creating:
            directory.mkdir(parents=True, exist_ok=True)
        with directory_lock(directory):
            if (read_settings(manifest) if manifest.exists() else None) != original:
                return False
            if creating:
                records_folder(self.store).mkdir(exist_ok=True)
                archive_folder(self.store).mkdir(exist_ok=True)
            write_json(manifest, self._settings)
        return True

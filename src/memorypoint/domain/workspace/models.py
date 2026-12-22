"""Workspace values independent of local discovery and persistence."""

from dataclasses import dataclass
from pathlib import Path

from . import selectors

DEFAULT = "default"


@dataclass(frozen=True)
class StoreConnection:
    directory: Path
    connected: bool = True


@dataclass(frozen=True)
class PersonalScope:
    """Local directory trees in which the personal store does not participate."""

    excluded_paths: tuple[Path, ...]

    def includes(self, path: Path) -> bool:
        return not any(
            path.is_relative_to(directory) for directory in self.excluded_paths
        )


@dataclass(frozen=True)
class Store:
    """One named record collection with an optional set of project selectors."""

    name: str
    directory: Path
    applies_to: tuple[str, ...]
    language: str

    def scope_family(self, project: str | None) -> str | None:
        return selectors.scope_family(self.applies_to, project)

    def matches(self, project: str | None) -> bool:
        return selectors.matches(self.applies_to, project)


@dataclass(frozen=True)
class Project:
    """The nearest marked directory, or the client's working directory."""

    root: Path
    name: str | None
    local_key: str
    embedded: Store | None

    @property
    def key(self) -> str:
        return self.name or self.local_key

    @property
    def scope_keys(self) -> tuple[str, ...]:
        """Earlier personal scopes in this folder survive declaring its project name."""
        return (self.name, self.local_key) if self.name else (self.local_key,)

    def local_path(self, scope: str) -> Path | None:
        """Resolve only scopes belonging to the current logical project."""
        for key in self.scope_keys:
            prefix = f"./{key}/"
            if scope.startswith(prefix):
                return self.root / scope.removeprefix(prefix)
        return None

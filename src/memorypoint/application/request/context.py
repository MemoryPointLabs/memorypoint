"""Per-operation identity, input and resolved project state."""

from functools import cached_property
from pathlib import Path
from typing import Generic, TypeVar

from pydantic.dataclasses import dataclass

from memorypoint.application.confirmation.models import Channels
from memorypoint.application.request.contract import STRICT_CONTRACT
from memorypoint.application.request.parameters import StoreSelection
from memorypoint.application.workspace.models import Workspace
from memorypoint.application.workspace.resolution import resolve_workspace
from memorypoint.domain.records.author import Author
from memorypoint.domain.workspace.models import DEFAULT, Project, Store
from memorypoint.interfaces.logging import Source
from memorypoint.interfaces.storage import UserSettings

from . import CommandError

P = TypeVar("P", covariant=True)


@dataclass(frozen=True, config=STRICT_CONTRACT)
class RequestContext(Generic[P]):
    """Stable request identity with a workspace resolved only for project operations."""

    request_id: str
    source: Source
    operation: str
    client: str | None
    cwd: Path
    home: Path
    author: Author
    params: P
    channels: Channels

    @cached_property
    def user(self) -> UserSettings:
        return UserSettings.for_home(self.home)

    @cached_property
    def workspace(self) -> Workspace:
        return self.open_workspace()

    @property
    def project(self) -> Project:
        return self.workspace.project

    def open_workspace(self) -> Workspace:
        """Resolve from disk, including when rechecking a confirmed destination."""
        selected = (
            self.params.store if isinstance(self.params, StoreSelection) else None
        )
        return resolve_workspace(self.cwd, self.user, selected=selected)

    def store(self, name: str = DEFAULT) -> Store:
        """Require an active store with this exact owner."""
        if name not in self.workspace.stores:
            raise CommandError(
                f"Store {name!r} unavailable here. "
                f"Available: {', '.join(self.workspace.stores)}"
            )
        return self.workspace.stores[name]

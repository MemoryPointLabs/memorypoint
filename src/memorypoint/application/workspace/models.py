"""The project and selection seen by a single request."""

from dataclasses import dataclass

from memorypoint.domain.workspace.models import (
    PersonalScope,
    Project,
    Store,
    StoreConnection,
)
from memorypoint.domain.workspace.preferences import ConfirmationMode
from memorypoint.interfaces.storage.archive import ArchiveBindings


@dataclass(frozen=True)
class Workspace:
    project: Project
    stores: dict[str, Store]
    available: dict[str, Store]
    connections: dict[str, StoreConnection]
    problems: list[str]
    personal_scope: PersonalScope
    confirmation: ConfirmationMode
    confirmation_window_scale: int
    archives: ArchiveBindings

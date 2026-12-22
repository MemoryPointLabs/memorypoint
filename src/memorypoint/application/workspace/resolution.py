"""Resolve visible stores separately from the background indexing inventory."""

from collections.abc import Iterable
from pathlib import Path

from memorypoint.application.request import CommandError
from memorypoint.domain.workspace.models import DEFAULT, Project, Store, StoreConnection
from memorypoint.interfaces.storage import SettingsError, UserSettings
from memorypoint.interfaces.storage.projects import discover_project
from memorypoint.interfaces.storage.stores import read_store

from .models import Workspace


def resolve_workspace(
    start: Path,
    user: UserSettings,
    *,
    project: Project | None = None,
    selected: str | None = None,
) -> Workspace:
    project = project or discover_project(start)
    settings = user.snapshot()
    personal_scope = settings.personal_scope
    stores: dict[str, Store] = {}
    available: dict[str, Store] = {}
    problems: list[str] = []
    connections = settings.connections.copy()
    embedded = project.embedded
    if embedded is not None:
        if embedded.name == DEFAULT:
            raise SettingsError(f"{embedded.directory}: reserved store name {DEFAULT}")
        if embedded.name not in connections:
            connections[embedded.name] = user.discover(embedded)

    for name, connection in connections.items():
        if not connection.connected or (
            name == DEFAULT and not personal_scope.includes(start)
        ):
            continue
        try:
            # Prefer the embedded checkout to a different registered copy.
            store = (
                embedded
                if embedded and name == embedded.name
                else read_store(connection.directory)
            )
            if store.name != name:
                if name == selected:
                    raise CommandError(
                        f"Expected store {name!r} at {store.directory}, "
                        f"got {store.name!r}."
                    )
                raise SettingsError(
                    f"Registered {name!r} at {connection.directory}, "
                    f"found {store.name!r}"
                )
        except SettingsError as error:
            if name == selected:
                raise
            problems.append(str(error))
            continue
        available[name] = store
        if name == DEFAULT or store == embedded or store.matches(project.name):
            stores[name] = store

    if selected is not None:
        if selected == DEFAULT and selected not in available:
            raise CommandError(
                f"Personal store excluded at {start}. "
                "Select an active store explicitly."
            )
        if selected not in available:
            raise CommandError(f"Unknown registered store {selected!r}.")
        stores = {selected: available[selected]}
    return Workspace(
        project,
        stores,
        available,
        connections,
        problems,
        personal_scope,
        settings.confirmation,
        settings.confirmation_window_scale,
        settings.archives,
    )


def indexing_locations(
    registered: dict[str, StoreConnection], roots: Iterable[Path]
) -> dict[Path, str]:
    """Track all connected copies, including each observed embedded checkout."""
    stores = {
        conn.directory: name for name, conn in registered.items() if conn.connected
    }
    for root in roots:
        try:
            embedded = discover_project(root).embedded
        except SettingsError:
            # Requests report a bad descriptor. Other indexes remain available.
            continue
        if embedded and (
            embedded.name not in registered or registered[embedded.name].connected
        ):
            stores[embedded.directory] = embedded.name
    return stores

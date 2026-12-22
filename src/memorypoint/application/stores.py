"""Manage store descriptors and their per-user connections for this user."""

import re

from memorypoint.application.request.context import RequestContext
from memorypoint.application.stores_models import (
    ConnectStoreParams,
    CreateStoreParams,
    DisconnectStoreParams,
    StoreChange,
    StoreInventory,
    StoreStatus,
    UpdateStoreParams,
)
from memorypoint.domain.workspace.models import DEFAULT, StoreConnection
from memorypoint.domain.workspace.selectors import NAME, PROJECT_NAME
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage.filesystem import FOLDER, directory_lock
from memorypoint.interfaces.storage.settings import UserSettings
from memorypoint.interfaces.storage.stores import (
    Descriptor,
    DescriptorUpdate,
    read_store,
)

from .request import CommandError, ParameterError


def list_stores(ctx: RequestContext[None], log: LogCollector) -> StoreInventory:
    """Return the local inventory and activation in this directory."""
    log.bind(known_stores=len(ctx.workspace.connections))
    stores = []
    for name, connection in ctx.workspace.connections.items():
        active = ctx.workspace.stores.get(name)
        stores.append(
            StoreStatus(
                store=name,
                path=connection.directory,
                connected=connection.connected,
                active=active is not None,
                archive_sources=ctx.workspace.archives.for_store(name),
                active_path=active.directory
                if active and active.directory != connection.directory
                else None,
            )
        )
    return StoreInventory(
        project=ctx.workspace.project.name or str(ctx.workspace.project.root),
        stores=tuple(stores),
        problems=tuple(ctx.workspace.problems),
    )


def connect_store(
    ctx: RequestContext[ConnectStoreParams], log: LogCollector
) -> StoreChange:
    """Register a descriptor or reconnect a moved store."""
    directory = ctx.params.path
    store = read_store(directory)
    if store.name == DEFAULT or directory == ctx.user.personal:
        raise CommandError("The personal default store is built in.")
    known = ctx.workspace.connections.get(store.name)
    desired = StoreConnection(directory)
    if known == desired:
        log.result("unchanged")
        return StoreChange(
            action="connected", store=store.name, path=directory, changed=False
        )
    with (
        ctx.user.changing_connection(store.name, known, desired),
        directory_lock(directory),
    ):
        if read_store(directory) != store:
            raise CommandError(
                f"Store descriptor changed before the update: {directory}"
            )
    log.result("connected")
    return StoreChange(
        action="connected", store=store.name, path=directory, changed=True
    )


def disconnect_store(
    ctx: RequestContext[DisconnectStoreParams], log: LogCollector
) -> StoreChange:
    """Disable a local connection while keeping its records."""
    name = ctx.params.name
    if name == DEFAULT:
        raise CommandError("The personal default store is always connected.")
    known = ctx.workspace.connections.get(name)
    if known is None:
        raise CommandError(f"Unknown store {name!r}.")
    if not known.connected:
        log.result("unchanged")
        return StoreChange(
            action="disconnected", store=name, path=known.directory, changed=False
        )
    with ctx.user.changing_connection(
        name, known, StoreConnection(known.directory, connected=False)
    ):
        log.result("disconnected")
        return StoreChange(
            action="disconnected", store=name, path=known.directory, changed=True
        )


def create_store(
    ctx: RequestContext[CreateStoreParams], log: LogCollector
) -> StoreChange:
    """Create an embedded or standalone store and connect it locally."""
    name, path, project_name = ctx.params.name, ctx.params.path, ctx.params.project
    options = ctx.params.options
    log.parameters(
        explicit_path=path is not None, explicit_project=project_name is not None
    )
    directory = path if path is not None else ctx.workspace.project.root / FOLDER
    embedded = directory.name == FOLDER
    folder_name = (
        re.sub(r"[^\w.-]+", "-", directory.parent.name).strip(".-") or "project"
    )
    if name is None:
        if not embedded:
            raise CommandError("Provide a name for a standalone store.")
        name = folder_name
    if name == DEFAULT or not re.fullmatch(NAME, name):
        raise CommandError(f"Invalid or reserved store name {name!r}.")
    if project_name is not None and not embedded:
        raise ParameterError(
            "Only an embedded store can declare a project.",
            "project_requires_embedded_store",
        )
    known = ctx.workspace.connections.get(name)
    desired = StoreConnection(directory)
    if known is not None and known != desired:
        raise CommandError(
            f"Store {name!r} is already known at {known.directory}. "
            "Reconnect the store or update its settings."
        )
    if directory == ctx.user.personal:
        raise CommandError(f"{directory} is the personal store.")
    descriptor = Descriptor.read(directory, creating=True)
    if descriptor.exists and not (embedded and descriptor.project_only):
        raise CommandError(
            f"{descriptor.path} already exists. Connect the existing store."
        )
    project = None
    if embedded:
        declared = descriptor.project
        if (
            project_name is not None
            and declared is not None
            and project_name != declared
        ):
            raise CommandError(
                f"{descriptor.path} already declares project {declared!r}."
            )
        marker = declared if declared is not None else project_name or folder_name
        if not re.fullmatch(PROJECT_NAME, marker):
            raise CommandError(
                f"{descriptor.path}: invalid portable project name {marker!r}"
            )
        project = marker
    update = descriptor.prepare(name, project, options.language, options.applies_to)
    return _configure(ctx.user, log, update, known, desired)


def update_store(
    ctx: RequestContext[UpdateStoreParams], log: LogCollector
) -> StoreChange:
    """Change only the supplied settings of a connected store."""
    name = ctx.params.name
    options = ctx.params.options
    log.parameters(
        language=options.language is not None, selectors=options.applies_to is not None
    )
    if options.language is None and options.applies_to is None:
        raise ParameterError(
            "Specify a language or project selectors to update.", "empty_store_update"
        )
    if name == DEFAULT and options.applies_to is not None:
        raise CommandError("The personal store uses exclude_paths in user settings.")
    known = ctx.workspace.connections.get(name)
    if known is None or not known.connected:
        raise CommandError(
            f"Store {name!r} is not connected. Connect its directory first."
        )
    active = ctx.workspace.stores.get(name)
    directory = active.directory if active else known.directory
    descriptor = Descriptor.read(directory)
    if descriptor.name != name:
        raise CommandError(f"Expected store {name!r} at {directory}")
    update = descriptor.prepare(name, None, options.language, options.applies_to)
    return _configure(ctx.user, log, update, known, known)


def _configure(
    user: UserSettings,
    log: LogCollector,
    update: DescriptorUpdate,
    previous: StoreConnection | None,
    desired: StoreConnection,
) -> StoreChange:
    store = update.store
    changed = update.changed
    if changed:
        with user.changing_connection(store.name, previous, desired):
            if not update.publish():
                raise CommandError(f"Settings changed before the update: {update.path}")
    log.result("configured" if changed else "unchanged")
    return StoreChange(
        action="configured", store=store.name, path=update.path, changed=changed
    )

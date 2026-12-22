"""Local source bindings and the shared index monitor."""

import logging
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from memorypoint.application.archive_models import (
    ArchiveBinding,
    ArchiveOverview,
    ConnectArchiveParams,
    DisconnectArchiveParams,
)
from memorypoint.application.request.context import RequestContext
from memorypoint.application.search.models import SearchRecordsParams
from memorypoint.application.workspace.models import Workspace
from memorypoint.application.workspace.resolution import indexing_locations
from memorypoint.domain.extraction.models import ArchiveRevision
from memorypoint.domain.workspace.models import Store
from memorypoint.domain.workspace.selectors import NAME
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.search_index.monitor import Monitor
from memorypoint.interfaces.search_index.source import (
    IndexDocument,
    RecordSource,
    Source,
)
from memorypoint.interfaces.search_index.structure import Material, archive_files
from memorypoint.interfaces.storage import SettingsError
from memorypoint.interfaces.storage.extraction import ExtractionQueue
from memorypoint.interfaces.storage.records import read_record
from memorypoint.interfaces.storage.settings import UserSettings
from memorypoint.interfaces.storage.stores import (
    archive_folder,
    read_store,
    records_folder,
)

from .request import CommandError, ParameterError
from .search.passages import INDEXING
from .search.record_fields import project_record, revision


def record_source(user: UserSettings, store: Store) -> RecordSource:
    """Only validated records are supplied to the local indexer."""

    def read(path: Path) -> IndexDocument | None:
        # Workspace reads report damaged files. The index must drop their postings.
        record, _ = read_record(store, path)
        if record is None:
            return None
        return project_record(record, revision(record))

    return RecordSource.bind(store.name, records_folder(store), user.indexes, read)


def sources(
    user: UserSettings, entries: dict[str, str], store: Store
) -> Iterator[Source]:
    cache_root = user.indexes
    root = archive_folder(store)
    if root.exists() or root.is_symlink():
        yield Source.bind(store.name, "archive", root, cache_root)
    for alias, path in entries.items():
        directory = Path(path)
        for private in (cache_root, user.extractions):
            if private.is_relative_to(directory) or directory.is_relative_to(private):
                raise SettingsError(f"Source {alias} overlaps {private.name}")
        yield Source.bind(store.name, alias, directory, cache_root)


def visible_sources(user: UserSettings, workspace: Workspace) -> list[Source]:
    return [
        source
        for store in workspace.stores.values()
        for source in sources(user, workspace.archives.for_store(store.name), store)
    ]


def archive_overview(sources: list[Source]) -> ArchiveOverview:
    """Report visible roots without scanning trees or guessing index coverage."""
    external = sum(source.alias != "archive" for source in sources)
    nonempty = False
    for source in sources:
        if source.root.is_symlink():
            return ArchiveOverview(
                roots=len(sources), external=external, unavailable=True
            )
        try:
            if source.has_entries():
                nonempty = True
        except OSError as error:
            return ArchiveOverview(
                roots=len(sources),
                external=external,
                unavailable=True,
                error=type(error).__name__,
            )
    return ArchiveOverview(roots=len(sources), external=external, nonempty=nonempty)


def connect_archive(
    ctx: RequestContext[ConnectArchiveParams], log: LogCollector
) -> ArchiveBinding:
    """Register a local source without writing to the source directory."""
    store = ctx.store(ctx.params.store)
    root = ctx.params.path
    alias = ctx.params.alias or re.sub(r"[^\w.-]+", "-", root.name).strip(".-")
    with _edit_bindings(ctx.user, store, alias) as entries:
        if not root.is_dir() or root.is_symlink():
            raise CommandError(f"Select an existing, non-symlink folder: {root}")
        root = root.resolve(strict=True)
        if alias in entries and entries[alias] != str(root):
            raise CommandError(f"Source {alias} already exists. Disconnect it first.")
        if any(
            k != alias and p == str(root) for k, p in entries.items()
        ) or root == archive_folder(store):
            raise CommandError(f"Folder already connected to {store.name}: {root}")
        entries[alias] = str(root)
    log.result("connected")
    return ArchiveBinding(store=store.name, alias=alias, connected=True)


def disconnect_archive(
    ctx: RequestContext[DisconnectArchiveParams], log: LogCollector
) -> ArchiveBinding:
    """Remove only the named user-local binding."""
    store = ctx.store(ctx.params.store)
    alias = ctx.params.alias
    with _edit_bindings(ctx.user, store, alias) as entries:
        if alias not in entries:
            raise CommandError(f"Unknown archive source {store.name}/{alias}.")
        del entries[alias]
    log.result("disconnected")
    return ArchiveBinding(store=store.name, alias=alias, connected=False)


@contextmanager
def _edit_bindings(
    user: UserSettings, store: Store, alias: str
) -> Iterator[dict[str, str]]:
    """Validate and publish the changed bindings under the same settings lock."""
    if not re.fullmatch(NAME, alias) or alias == "archive":
        raise ParameterError(
            f"Invalid or reserved archive source name {alias!r}.",
            "invalid_archive_alias",
        )
    with user.edit_bindings(store.name) as entries:
        yield entries
        # Confirm the entire updated set is usable before publishing.
        list(sources(user, entries, store))


def material_for(doc: ArchiveRevision, bindings: dict[str, Source]) -> Material:
    """A local manifest never grants access outside the store's current sources."""
    source = bindings.get(doc.source)
    if source is None or (source.root / doc.path).as_uri() != doc.url:
        raise ValueError(f"Archive binding {doc.source} changed")
    return Material(source, doc.path, doc.hash)


def inventory(archives: tuple[Source, ...]) -> Iterator[ArchiveRevision]:
    """Capture file revisions while holding the destination queue lock."""
    added = datetime.now(UTC)
    for source in archives:
        if not source.available():
            raise ValueError(
                f"Archive source {source.store}/{source.alias} unavailable"
            )
        for citation in archive_files(source):
            yield ArchiveRevision(
                source=source.alias,
                path=citation.path,
                url=(source.root / citation.path).as_uri(),
                hash=citation.revision,
                added=added,
            )


class ArchiveSession:
    """Observe connected stores and additional checkouts encountered by this server."""

    def __init__(self, home: Path) -> None:
        self.user = UserSettings.for_home(home)
        self.roots: dict[object, set[Path]] = {}
        self.lock = Lock()
        self.monitor = Monitor(self.resolve, INDEXING)
        self.scans: dict[Path, dict[Source, object | None]] = {}

    def start(self) -> None:
        self.monitor.start()

    def close(self) -> None:
        self.monitor.close()

    @contextmanager
    def watch(self, start: Path) -> Iterator[Callable[[RequestContext[object]], None]]:
        """Keep embedded sources active while a connection uses them."""
        connection = object()
        roots = {start}

        def observe(ctx: RequestContext[object]) -> None:
            if ctx.workspace.project.embedded:
                with self.lock:
                    roots.add(ctx.workspace.project.root)
            self._report_errors(ctx)

        with self.lock:
            self.roots[connection] = roots
        try:
            yield observe
        finally:
            with self.lock:
                del self.roots[connection]

    def _report_errors(self, ctx: RequestContext[object]) -> None:
        workspace = ctx.workspace
        # Background index health must not change record delivery.
        if not isinstance(ctx.params, SearchRecordsParams):
            return
        if self.monitor.problem:
            workspace.problems.append(self.monitor.problem)
        if self.monitor.has_errors():
            selected: list[Source | RecordSource] = []
            if ctx.params.includes_records:
                selected.extend(
                    record_source(self.user, store)
                    for store in workspace.stores.values()
                )
            if ctx.params.includes_archive:
                selected.extend(visible_sources(self.user, workspace))
            for source in selected:
                if error := self.monitor.error(source):
                    workspace.problems.append(f"{source.store}/{source.alias}: {error}")

    def resolve(self) -> Iterator[Source | RecordSource]:
        registered, bindings = self.user.registry()
        with self.lock:
            roots = {path for group in self.roots.values() for path in group}
        stores = indexing_locations(registered, roots)
        for path in self.scans.keys() - stores.keys():
            del self.scans[path]
        for path, name in stores.items():
            try:
                store = read_store(path)
                if store.name == name:
                    yield record_source(self.user, store)
                    archives = tuple(
                        sources(self.user, bindings.for_store(name), store)
                    )
                    yield from archives
                    self._refresh_queue(store, archives)
            except SettingsError:
                # Requests validate the same bindings before using this source.
                continue

    def _refresh_queue(self, store: Store, archives: tuple[Source, ...]) -> None:
        """Refresh once per published inventory. Keep other sources available."""
        scans = {s: self.monitor.generation(s) for s in archives}
        previous = self.scans.get(store.directory)
        if scans == previous or (previous is None and not any(scans.values())):
            return
        self.scans[store.directory] = scans
        queue = ExtractionQueue(self.user.extractions, store)
        try:
            with queue.locked():
                queue.refresh(inventory(archives))
        except (OSError, ValueError) as error:
            logging.getLogger(__name__).warning(
                "Cannot update archive queue for %s (%s)",
                store.name,
                type(error).__name__,
            )

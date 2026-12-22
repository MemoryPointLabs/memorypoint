"""Give a local agent a private work list without placing documents in MCP."""

from memorypoint.application.archive import inventory, material_for, sources
from memorypoint.application.extraction.models import (
    Assignment,
    Completion,
    EmptyQueue,
    ExtractionParams,
)
from memorypoint.application.request import CommandError, ParameterError
from memorypoint.application.request.context import RequestContext
from memorypoint.domain.extraction.models import ArchiveRevision
from memorypoint.domain.workspace.models import DEFAULT, Store
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage.extraction import ExtractionQueue

from . import INSTRUCTIONS

Context = RequestContext[ExtractionParams]


def _destination(ctx: Context) -> Store:
    if ctx.params.store:
        return ctx.store(ctx.params.store)
    if ctx.params.job:
        for store in ctx.workspace.stores.values():
            queue = ExtractionQueue(ctx.user.extractions, store)
            if queue.path(ctx.params.job).is_file():
                return store
        raise CommandError(f"No active extraction {ctx.params.job} in this workspace")
    embedded = ctx.project.embedded
    if embedded:
        return ctx.store(embedded.name)
    shared = [s for name, s in ctx.workspace.stores.items() if name != DEFAULT]
    if len(shared) > 1:
        raise ParameterError(
            "Several project stores are available. Select one.", "ambiguous_store"
        )
    return shared[0] if shared else ctx.store(DEFAULT)


def extract_archive(ctx: Context, log: LogCollector) -> Assignment | EmptyQueue:
    """Claim new revisions once or resume a named unfinished manifest."""
    store = _destination(ctx)
    queue = ExtractionQueue(ctx.user.extractions, store)
    job = ctx.params.job
    try:
        archives = tuple(
            sources(ctx.user, ctx.workspace.archives.for_store(store.name), store)
        )
        bindings = {s.alias: s for s in archives}

        def read_view(doc: ArchiveRevision) -> tuple[str, tuple[str, ...]] | None:
            return material_for(doc, bindings).text_view()

        with queue.locked():
            if job:
                manifest = queue.read(queue.path(job))
                if not queue.instructions(job).is_file():
                    raise ValueError(f"Missing instructions for {job}")
                for doc in manifest.files:
                    material_for(doc, bindings)
            else:
                queue.refresh(inventory(archives))
                job = queue.claim(INSTRUCTIONS, read_view)
                if job is None:
                    return EmptyQueue(store=store.name, unfinished=tuple(queue.jobs()))
    except ValueError as error:
        raise CommandError(f"Cannot extract from {store.name}: {error}") from error
    return Assignment(
        instructions=queue.instructions(job).as_uri(),
        documents=queue.path(job).as_uri(),
    )


def complete_archive(ctx: Context, log: LogCollector) -> Completion:
    """Acknowledge only the claimed versions still present in their source."""
    job = ctx.params.job
    if not job:
        raise CommandError("Completing archive work requires an extraction ID")
    store = _destination(ctx)
    queue = ExtractionQueue(ctx.user.extractions, store)
    try:
        with ctx.user.locked(), queue.locked():
            _, bindings = ctx.user.registry()
            archives = tuple(sources(ctx.user, bindings.for_store(store.name), store))
            changed = queue.refresh(inventory(archives), finish=job)
    except ValueError as error:
        raise CommandError(f"Cannot finish extraction {job}: {error}") from error
    return Completion(completed=job, changed_or_removed=changed)

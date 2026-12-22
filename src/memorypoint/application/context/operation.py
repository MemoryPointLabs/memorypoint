"""One context operation for tools, terminal commands and start events."""

from collections.abc import Sequence
from dataclasses import dataclass

from memorypoint.application.archive import archive_overview, visible_sources
from memorypoint.application.archive_models import ArchiveOverview
from memorypoint.application.context.models import GetContextParams
from memorypoint.application.records.read import read_workspace
from memorypoint.application.request.context import RequestContext
from memorypoint.application.workspace.models import Workspace
from memorypoint.application.workspace.resolution import resolve_workspace
from memorypoint.domain.knowledge import Lifecycle, conflicts, open_questions
from memorypoint.domain.knowledge.scope import (
    applies_to_paths,
    scoped_in_project,
    whole_project,
)
from memorypoint.domain.knowledge.warnings import RecordWarning, summary_marks
from memorypoint.domain.records.models import Record
from memorypoint.domain.workspace.models import DEFAULT, Project
from memorypoint.interfaces.clock import now
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage import SettingsError
from memorypoint.interfaces.storage.projects import discover_project

from .models import (
    FULL_IN_CORE,
    ContextEntry,
    ContextResult,
    PathSelection,
    StartSelection,
)


@dataclass(frozen=True)
class Context:
    """What the answers are built from; the caller reads the files."""

    records: Sequence[Record]
    at: str
    problems: list[str]
    scope_keys: tuple[str, ...]
    stores: tuple[str, ...]
    index_stores: tuple[str, ...]


def get_context(
    ctx: RequestContext[GetContextParams], log: LogCollector
) -> ContextResult:
    """Select the starting knowledge or the knowledge applicable to each path."""
    paths = ctx.params.paths
    log.parameters(paths=len(paths))
    if not paths:
        knowledge = _knowledge(ctx.workspace, log)
        try:
            archive = archive_overview(visible_sources(ctx.user, ctx.workspace))
        except (SettingsError, OSError) as error:
            # Invalid archive settings must not suppress applicable rules.
            archive = ArchiveOverview(error=type(error).__name__)
        delivery = _start(knowledge, archive=archive)
        log.bind(records_delivered=sum(delivery.counts.values()))
        return ContextResult(groups=(delivery,))

    groups: dict[tuple[Project, bool], list[str]] = {}
    for raw in paths:
        path = (ctx.project.root / raw).resolve()
        parent = path if path.is_dir() else path.parent
        target = discover_project(parent)
        if target.name is None and path.is_relative_to(ctx.project.root):
            target = ctx.project
        relative = path.relative_to(target.root).as_posix()
        if relative != "." and (raw.endswith("/") or path.is_dir()):
            relative += "/"
        personal = ctx.workspace.personal_scope.includes(path)
        groups.setdefault((target, personal), []).append(relative)

    blocks: list[StartSelection | PathSelection] = []
    for (target, personal), relative_paths in groups.items():
        workspace = ctx.workspace
        if target != ctx.project or personal != workspace.personal_scope.includes(
            ctx.cwd
        ):
            workspace = resolve_workspace(
                target.root / relative_paths[0], ctx.user, project=target
            )
        context = _knowledge(workspace, log)
        if target != ctx.project or "." in relative_paths:
            blocks.append(_start(context))
        files = [path for path in relative_paths if path != "."]
        if files:
            found = [
                entry
                for entry in _items(context)
                if applies_to_paths(entry.record, files, context.scope_keys)
            ]
            blocks.append(
                PathSelection(paths=files, entries=found, problems=context.problems)
            )
    log.bind(path_groups=len(groups))
    return ContextResult(groups=tuple(blocks))


def _knowledge(workspace: Workspace, log: LogCollector) -> Context:
    records, problems = read_workspace(workspace, log)
    embedded = workspace.project.embedded
    return Context(
        records,
        now(),
        problems,
        workspace.project.scope_keys,
        tuple(workspace.stores),
        (DEFAULT, embedded.name) if embedded else (DEFAULT,),
    )


def _items(ctx: Context, *, include_links: bool = True) -> list[ContextEntry]:
    """Records to show: active, in effect, not answered questions; with their
    marks."""
    lifecycle = Lifecycle(ctx.records, ctx.at)
    found = conflicts(lifecycle)
    doubts = open_questions(lifecycle)
    known = lifecycle.by_id.keys() if include_links else set()
    items = []
    for record in lifecycle.delivered:
        conflicting = found.get(record["id"], set())
        questions = doubts.get(record["id"], [])
        marks = summary_marks(record, conflicting, questions, lifecycle)
        for other in record.get("related") or []:
            if other in known and other not in questions:
                marks.append(RecordWarning("related", other))
        items.append(ContextEntry(record=record, marks=marks))
    return items


def _start(ctx: Context, archive: ArchiveOverview | None = None) -> StartSelection:
    items = _items(ctx, include_links=False)
    core = []
    counts = dict.fromkeys(ctx.stores, 0)
    folders = []
    indexed_elsewhere = []
    for item in items:
        record = item.record
        if whole_project(record, ctx.scope_keys):
            owner = record["id"].partition("~")[0]
            if record["kind"] in FULL_IN_CORE or owner in ctx.index_stores:
                core.append(item)
                counts[owner] += 1
            else:
                indexed_elsewhere.append(item)
        elif scoped_in_project(record, ctx.scope_keys):
            folders.append(item)
    return StartSelection(
        core=core,
        folders=folders,
        shared=indexed_elsewhere,
        counts=counts,
        problems=ctx.problems,
        archive=archive,
    )

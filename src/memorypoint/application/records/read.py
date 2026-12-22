"""Read knowledge across the active stores with lifecycle and trust warnings."""

from memorypoint.application.archive import visible_sources
from memorypoint.application.records.models import GetRecordFormParams, GetRecordParams
from memorypoint.application.request import CommandError, errors_text
from memorypoint.application.request.context import RequestContext
from memorypoint.application.workspace.models import Workspace
from memorypoint.domain.documents.citations import is_archive
from memorypoint.domain.knowledge import Lifecycle, broken_links
from memorypoint.domain.knowledge.related import related_changes
from memorypoint.domain.knowledge.warnings import record_marks
from memorypoint.domain.records.integrity import edited
from memorypoint.domain.records.json import at_pointer
from memorypoint.domain.records.models import Record
from memorypoint.domain.workspace.models import DEFAULT
from memorypoint.interfaces.clock import now
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage.records import RecoveryError, snapshot

from .archive import read_many
from .identities import RecordIds
from .models import (
    FieldResult,
    RecordForm,
    RecordResult,
    RecordView,
    RelatedVersion,
    SelectedFields,
    Version,
)


def read_workspace(
    workspace: Workspace, log: LogCollector
) -> tuple[list[Record], list[str]]:
    """Read a fresh snapshot and report damaged records alongside readable ones."""
    records: list[Record] = []
    problems = list(workspace.problems)
    for store in workspace.stores.values():
        try:
            stored, damaged = snapshot(store)
            records.extend(stored)
            problems.extend(damaged)
        except (OSError, RecoveryError) as error:
            problems.append(
                f"Cannot read store {store.name} at {store.directory}: {error}"
            )
    problems.extend(broken_links(records, records))
    log.count(records_loaded=len(records), read_problems=len(problems))
    if problems:
        log.warning("Incomplete knowledge snapshot")
    return records, problems


def get_record(
    ctx: RequestContext[GetRecordParams], log: LogCollector
) -> RecordResult | FieldResult:
    """Resolve requested versions or select fields with their original JSON types."""
    params = ctx.params
    log.parameters(
        ids=len(params.ids),
        fields=len(params.fields or ()),
        details=params.details,
        history=params.history,
    )
    archive_ids = [key for key in params.ids if is_archive(key)]
    if archive_ids and (params.history or params.fields is not None or params.as_of):
        raise CommandError("fields, history and as_of apply to confirmed records only.")
    sources = visible_sources(ctx.user, ctx.workspace) if archive_ids else []
    records, problems = (
        read_workspace(ctx.workspace, log)
        if len(archive_ids) < len(params.ids)
        else ([], list(ctx.workspace.problems))
    )
    by_id = {record["id"]: record for record in records}
    aliases = RecordIds(by_id)
    ids = [aliases.resolve(key) for key in params.ids]
    errors = [
        f'ids[{number}]: record "{identity}" does not exist. '
        "Fix: use an id from get_context or search_records."
        for number, identity in enumerate(ids, start=1)
        if identity not in by_id and identity not in archive_ids
    ]
    if errors:
        raise CommandError(errors_text(errors))
    try:
        lifecycle = Lifecycle(
            records,
            params.as_of or now(),
            known_at=(params.known_at or now()) if params.as_of else None,
        )
    except ValueError as error:
        raise CommandError(f"Cannot resolve record history: {error}") from error
    if params.as_of:
        selected_ids: dict[str, None] = {}
        for key in ids:
            versions = lifecycle.applicable(key)
            if not versions:
                raise CommandError(
                    f"{key}: no known applicable version at {params.as_of}."
                )
            for version in versions:
                selected_ids[version["id"]] = None
        by_id = lifecycle.by_id
        ids = list(selected_ids)
    log.bind(records_found=len(params.ids))
    if params.fields is None:
        selected_records = tuple(
            record_view(by_id[key], lifecycle, history=params.history)
            for key in ids
            if key in by_id
        )
        readings = {}
        if archive_ids:
            try:
                readings = read_many(sources, archive_ids)
            except (OSError, ValueError) as exc:
                raise CommandError(f"Cannot read archive reference: {exc}") from exc
        return RecordResult(
            records=selected_records,
            readings=readings,
            problems=tuple(problems),
            local_key=ctx.project.local_key,
            details=params.details,
        )
    selected = []
    for identity in ids:
        values = {}
        for pointer in params.fields:
            try:
                values[pointer] = at_pointer(by_id[identity], pointer)
            except ValueError as error:
                errors.append(f"{identity}: {error}")
        selected.append(
            SelectedFields(
                id=identity,
                fields=values,
                warnings=record_marks(by_id[identity], lifecycle),
            )
        )
    if errors:
        raise CommandError(errors_text(errors))
    return FieldResult(records=tuple(selected), problems=tuple(problems))


def get_record_form(
    ctx: RequestContext[GetRecordFormParams], log: LogCollector
) -> RecordForm:
    """Select forms in the language of the selected destination."""
    log.parameters(kinds=len(ctx.params.kinds))
    store = ctx.store(ctx.params.store or DEFAULT)
    return RecordForm(kinds=ctx.params.kinds, language=store.language)


def record_view(
    record: Record, lifecycle: Lifecycle, *, history: bool = False
) -> RecordView:
    """Resolve links and warnings against the same snapshot as the selected version."""

    def version(entry: Record) -> Version:
        return Version(
            record=entry,
            state=lifecycle.states[entry["id"]],
            warnings=tuple(record_marks(entry, lifecycle)),
        )

    links = []
    related = record.get("related") or []
    changed = set(related_changes(record, lifecycle)) if related else set()
    for identity in related:
        original = lifecycle.by_id.get(identity)
        if original is None:
            continue
        current = tuple(
            version(v)
            for v in lifecycle.successors(original)
            if v["id"] in lifecycle.in_effect
        )
        links.append(
            RelatedVersion(
                original=version(original),
                successors=current,
                effective=identity in lifecycle.in_effect,
                needs_review=identity in changed or edited(original),
            )
        )
    return RecordView(
        record=record,
        state=lifecycle.states[record["id"]],
        warnings=tuple(record_marks(record, lifecycle)),
        related=tuple(links),
        question_known=record.get("question_id") in lifecycle.by_id,
        earlier=any(
            lifecycle.states.get(previous) == "replaced"
            for previous in record.get("replaces") or []
        ),
        history=tuple(version(v) for v in _versions(record, lifecycle))
        if history
        else (),
    )


def _versions(record: Record, lifecycle: Lifecycle) -> list[Record]:
    """All earlier versions through replaces (a merge replaces several), the record,
    then later ones through replaced_by; oldest first. A version that is not a
    project record (earlier versions kept personal records) is left out."""
    by_id = lifecycle.by_id
    found = {record["id"]: record}
    waiting = [record]
    while waiting:
        current = waiting.pop()
        linked = list(current.get("replaces") or [])
        if successor := current.get("replaced_by"):
            linked.append(successor)
        for other in linked:
            if other in by_id and other not in found:
                found[other] = by_id[other]
                waiting.append(by_id[other])
    return sorted(
        found.values(),
        key=lambda version: (
            version["created_at"],
            -len(lifecycle.successors(version)),
            version["id"],
        ),
    )

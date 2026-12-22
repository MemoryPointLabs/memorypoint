"""Approve and publish a complete change to one knowledge store."""

from memorypoint.application.confirmation.models import (
    ConfirmationRequest,
    Corrections,
    RevisionReview,
)
from memorypoint.application.confirmation.policy import confirm, writing
from memorypoint.application.extraction.publication import publication_for
from memorypoint.application.records.models import EditRecordParams, SaveRecordParams
from memorypoint.application.request import CommandError, errors_text
from memorypoint.application.request.context import RequestContext
from memorypoint.domain.knowledge import Lifecycle, duplicate_of
from memorypoint.domain.knowledge.duplicates import repeats
from memorypoint.domain.records import normalized
from memorypoint.domain.records.json import JSONValue, same_json
from memorypoint.domain.records.models import Record, RecordContent
from memorypoint.domain.records.transitions import Transition
from memorypoint.domain.workspace.models import DEFAULT, Store
from memorypoint.interfaces.clock import now
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage.records import snapshot

from .read import record_view
from .results import (
    ChangesRequested,
    DraftResult,
    DuplicateFound,
    InvalidRevision,
    PendingReview,
    Published,
    Questions,
    ReviewCandidate,
    SavedVersion,
    Skipped,
    Unchanged,
)
from .revisions import Proposal, plan
from .versions import publish


def _pending(
    ctx: RequestContext[object], records: list[Record], reasons: dict[str, str], at: str
) -> PendingReview:
    memory = Lifecycle(records, at)
    return PendingReview(
        candidates=tuple(
            ReviewCandidate(
                identity=key, reason=reason, view=record_view(memory.by_id[key], memory)
            )
            for key, reason in reasons.items()
        ),
        local_key=ctx.project.local_key,
        scope_keys=ctx.project.scope_keys,
    )


def save_record(
    ctx: RequestContext[SaveRecordParams],
    log: LogCollector,
) -> DraftResult:
    """Validate new knowledge and any accompanying review in its destination."""
    log.parameters(record_fields=len(ctx.params.record))
    return propose(ctx, log, ctx.store(ctx.params.store or DEFAULT))


def writable_records(store: Store) -> list[Record]:
    """Reject partial snapshots before planning a store mutation."""
    records, damaged = snapshot(store)
    if damaged:
        raise CommandError(errors_text(damaged))
    return records


def propose(
    ctx: RequestContext[SaveRecordParams | EditRecordParams],
    log: LogCollector,
    store: Store,
) -> DraftResult:
    """Ask for missing decisions first. Only a complete plan can reach the user."""
    fields = (
        ctx.params.edit
        if isinstance(ctx.params, EditRecordParams)
        else ctx.params.record
    )
    return submit(
        ctx,
        log,
        store,
        writable_records(store),
        fields,
        editing=isinstance(ctx.params, EditRecordParams),
    )


def submit(
    ctx: RequestContext[object],
    log: LogCollector,
    store: Store,
    records: list[Record],
    fields: dict[str, JSONValue],
    *,
    editing: bool,
    expected_checkout: list[str] | None = None,
) -> DraftResult:
    """Review, confirm and publish against the caller's fresh store snapshot."""
    log.bind(records_loaded=len(records))
    reviewed_at = now()
    request = plan(ctx, store, records, fields, editing=editing, at=reviewed_at)
    primary = request.revisions[0]
    if len(primary.targets) == 1 and same_json(
        normalized(primary.contents), normalized(primary.targets[0])
    ):
        if len(request.revisions) > 1:
            raise CommandError(
                "Primary proposal is unchanged. Submit the affected record as primary."
            )
        log.result("unchanged")
        return Unchanged(identity=primary.targets[0]["id"])
    if request.held:
        return Questions(held=request.held)
    if duplicate := _duplicate(request, records, reviewed_at):
        log.result("duplicate")
        return duplicate
    if pending := request.pending:
        return _pending(ctx, records, pending, reviewed_at)
    publication = publication_for(ctx, store, fields, primary.contents)
    corrections: Corrections = ()
    origin = store
    destinations: tuple[str, ...] = (origin.name,)
    if (
        expected_checkout is None
        and not editing
        and not any(
            fields.get(key) for key in ("review", "related", "question_id", "archive")
        )
    ):
        destinations = tuple(ctx.workspace.available)

    def revise(name: str, changes: Corrections) -> ConfirmationRequest:
        """Rebuild against the selected store before replacing the reviewed plan."""
        nonlocal store, records, request, corrections, reviewed_at
        target = ctx.workspace.available[name]
        if target != origin and any(
            change.get("related") or change.get("question_id") for change in changes
        ):
            raise CommandError("Keep linked records in their original store.")
        selected = records if target == store else writable_records(target)
        at = now()
        revised = plan(
            ctx, target, selected, fields, editing=editing, corrections=changes, at=at
        )
        if repeated := _duplicate(revised, selected, at):
            raise InvalidRevision(repeated)
        if outstanding := revised.pending:
            raise InvalidRevision(_pending(ctx, selected, outstanding, at))
        if (
            publication
            and publication_for(ctx, store, fields, revised.revisions[0].contents)
            != publication
        ):
            raise CommandError("Archive evidence changed during editing.")
        reviewed_at = at
        store, records = target, selected
        request, corrections = revised, changes
        return review()

    def review() -> ConfirmationRequest:
        return ConfirmationRequest(
            RevisionReview(tuple(request.revisions), tuple(request.kept), reviewed_at),
            records={r["id"]: r for r in records},
            stores=destinations,
            revise=revise if expected_checkout is None else None,
        )

    answer = confirm(
        ctx, log, review(), store, publication, expected_checkout=expected_checkout
    )
    if answer.option == "cancel":
        log.result("skipped")
        return Skipped(title=primary.contents["title"])
    if answer.option == "change":
        correction = confirm(ctx, log, ConfirmationRequest(None))
        log.result("changes_requested")
        return ChangesRequested(instructions=correction.text)
    with writing(ctx, log, answer, store, publication) as current:
        stamp = now()
        checked = plan(
            ctx,
            store,
            current,
            fields,
            editing=editing,
            corrections=corrections,
            at=stamp,
        )
        if not checked.matches(request):
            raise CommandError(
                "Records changed during confirmation. Read and review again."
            )
        if duplicate := _duplicate(checked, current, stamp):
            log.result("duplicate")
            return duplicate
        stored = publish(
            store,
            current,
            checked.revisions,
            ctx.client,
            Transition(ctx.author.as_record(store), stamp, answer.confirmation),
            publication.provenance if publication else None,
        )
    log.bind(records_created=len(stored))
    log.result("edited" if editing else "saved")
    return Published(
        versions=tuple(
            SavedVersion(
                record=saved, replaces=tuple(r["id"] for r in revision.targets)
            )
            for revision, saved in zip(request.revisions, stored, strict=True)
        ),
        kept=tuple(r["id"] for r in request.kept),
        corrected=any(corrections),
        local_key=ctx.project.local_key,
    )


def _duplicate(
    request: Proposal, records: list[Record], stamp: str
) -> DuplicateFound | None:
    reviewed: list[RecordContent] = []
    replaced = {r["id"] for change in request.revisions for r in change.targets}
    active = [record for record in records if record["id"] not in replaced]
    for revision in request.revisions:
        record = revision.contents
        if not revision.targets:
            duplicate = duplicate_of(record, active, stamp)
            if duplicate:
                return DuplicateFound(
                    proposed_kind=record["kind"],
                    duplicate=duplicate,
                    batch=len(request.revisions) > 1,
                )
        if any(repeats(record, other) for other in reviewed):
            raise CommandError(f"Duplicate proposal in batch: {record['title']}.")
        reviewed.append(record)
    return None

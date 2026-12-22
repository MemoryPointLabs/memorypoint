"""edit_record: plan one change, confirm its contents, then persist it."""

from memorypoint.application.confirmation.models import Change, ConfirmationRequest
from memorypoint.application.confirmation.policy import confirm, writing
from memorypoint.application.extraction.publication import publication_for
from memorypoint.application.records.models import EditRecordParams
from memorypoint.application.request import CommandError, errors_text
from memorypoint.application.request.context import RequestContext
from memorypoint.domain.knowledge import Lifecycle, secrets_in
from memorypoint.domain.knowledge.links import checked_reference, is_link_action
from memorypoint.domain.knowledge.related import (
    incoming_links,
    linked_fingerprint,
    related_snapshot,
)
from memorypoint.domain.records.json import JSONValue, same_json
from memorypoint.domain.records.kinds.common import TAIL
from memorypoint.domain.records.models import Record
from memorypoint.domain.records.transitions import Transition, state_problem
from memorypoint.interfaces.clock import now
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage.records import publish_records

from .identities import RecordIds
from .results import DraftResult, MetadataResult
from .save import propose, writable_records

ACTIONS = (
    "replace",
    "delete",
    "restore",
    "confirm",
    "close",
    "not_conflict",
    "link",
    "rename_area",
)


def edit_record(
    ctx: RequestContext[EditRecordParams],
    log: LogCollector,
) -> MetadataResult | DraftResult:
    """Confirm an exact change, then compare the locked targets before writing."""
    proposal = ctx.params.edit
    destination = ctx.params.store
    log.parameters(edit_fields=len(proposal))
    ids = proposal.get("ids", [proposal.get("id")])
    if proposal.get("action") != "rename_area":
        if not isinstance(ids, list) or not ids or not isinstance(ids[0], str):
            raise CommandError("edit: supply an id from context or search.")
        owner = ids[0].partition("~")[0]
        if destination is not None and destination != owner:
            raise CommandError(
                f"Record {ids[0]} belongs to {owner}, not {destination}."
            )
        destination = owner
    if destination is None:
        raise CommandError("rename_area: specify the store whose tags should change.")
    store = ctx.store(destination)
    if proposal.get("action") == "replace":
        return propose(ctx, log, store)
    records = writable_records(store)
    every = {record["id"]: record for record in records}
    change = _plan(ctx, every, now())
    log.bind(records_loaded=len(records), targets=len(change.targets))
    log.info("Proposed change validated")
    review = ConfirmationRequest(change, records=every)
    targets = tuple(r["id"] for r in change.targets)
    publication = publication_for(ctx, store, proposal, change.targets[0])
    answer = confirm(ctx, log, review, store, publication)
    if answer.option == "cancel":
        log.result("skipped")
        return MetadataResult(
            action=change.action, targets=targets, fields=change.fields, applied=False
        )
    with writing(ctx, log, answer, store, publication) as records:
        current = {record["id"]: record for record in records}
        for target in change.targets:
            if not same_json(current.get(target["id"]), target):
                raise CommandError(
                    f"Not changed: {target['id']} changed "
                    "after confirmation began. "
                    "Read it again and propose a new edit.\n"
                )
        stamp = now()
        if _plan(ctx, current, stamp) != change:
            raise CommandError(
                f"Not applied: targets or related knowledge for {change.action} "
                f"in {store.name} changed during confirmation."
            )
        incoming = []
        if change.action in {"delete", "restore", "close"}:
            incoming = incoming_links(Lifecycle(records, stamp), change.targets)
        transition = Transition(ctx.author.as_record(store), stamp, answer.confirmation)
        changes = _updated_records(
            change, records, transition, publication.provenance if publication else None
        )
        publish_records(store, changes, as_batch=change.action == "rename_area")
        log.bind(records_changed=len(change.targets))
        log.result("edited")
        return MetadataResult(
            action=change.action,
            targets=targets,
            fields=change.fields,
            applied=True,
            incoming=tuple(incoming),
        )


def _updated_records(
    change: Change,
    records: list[Record],
    transition: Transition,
    provenance: dict[str, JSONValue] | None,
) -> list[Record]:
    fields = change.fields
    if change.action == "rename_area":
        return [
            transition.rename_area(record, fields["area"], fields["new_area"])
            for record in change.targets
        ]
    target = change.targets[0]
    if change.action in {"delete", "restore"}:
        return [
            transition.set_active(
                target, active=change.action == "restore", evidence=provenance
            )
        ]
    if change.action == "close":
        return [transition.close(target, fields["answer_id"])]
    if change.action == "not_conflict":
        return [transition.dismiss_conflict(target, fields["other_id"])]
    if change.action == "link":
        other = fields["other_id"]
        snapshot = linked_fingerprint(other, Lifecycle(records, transition.at))
        return [transition.link(target, other, snapshot)]
    assert change.related_review is not None
    return [transition.confirm(target, change.related_review)]


def _plan(
    ctx: RequestContext[EditRecordParams], every: dict[str, Record], at: str
) -> Change:
    proposal = RecordIds(every).proposal(ctx.params.edit)
    if "archive" in proposal:
        if proposal.get("action") != "delete":
            raise CommandError("Archive citations require replace or delete")
        del proposal["archive"]
    action = proposal.get("action")
    if not isinstance(action, str) or action not in ACTIONS:
        raise CommandError(f"edit.action: expected one of {', '.join(ACTIONS)}.\n")
    if action == "rename_area":
        if set(proposal) - {"action", "area", "new_area"}:
            raise CommandError("rename_area: use only action, area and new_area.\n")
        old, new = proposal.get("area"), proposal.get("new_area")
        if not isinstance(old, str) or not old or not isinstance(new, str) or not new:
            raise CommandError(
                "rename_area: area and new_area must be non-empty strings.\n"
            )
        limit = next(field.limit for field in TAIL if field.name == "areas")
        if len(new) > limit:
            raise CommandError(
                f"rename_area: new_area has {len(new)} chars, limit {limit}."
            )
        if errors := secrets_in({"new_area": new}):
            raise CommandError(errors_text(errors))
        targets = [
            record for record in every.values() if old in (record.get("areas") or [])
        ]
        if not targets:
            raise CommandError(f"rename_area: no record has area {old!r}.\n")
        return Change(action, targets, {"area": old, "new_area": new})
    identity = proposal.get("id")
    if not isinstance(identity, str) or identity not in every:
        raise CommandError(
            f"edit.id: expected an existing record id, got {identity!r}."
        )
    target = every[identity]
    lifecycle = Lifecycle(every.values(), at) if action != "restore" else None
    effective = lifecycle.states[identity] if lifecycle else None
    if problem := state_problem(target, action, effective=effective):
        raise CommandError(problem)
    link_action = action if is_link_action(action) else None
    reference = "answer_id" if action == "close" else "other_id"
    allowed = {"id", "action"}
    if link_action:
        allowed.add(reference)
    if unknown := set(proposal) - allowed:
        raise CommandError(f"{action}: unknown fields: {', '.join(sorted(unknown))}.\n")
    fields: dict[str, str] = {}
    if link_action:
        try:
            fields[reference] = checked_reference(
                target, link_action, proposal.get(reference), every
            )
        except ValueError as error:
            raise CommandError(str(error)) from error
    review = None
    if action == "confirm":
        assert lifecycle is not None
        review = related_snapshot(target, lifecycle)
    return Change(action, [target], fields, related_review=review)

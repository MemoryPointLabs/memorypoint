"""Materialize complete revisions from confirmed-store proposals."""

from dataclasses import asdict, dataclass
from typing import cast

from pydantic import ValidationError

from memorypoint.application.confirmation.models import Corrections
from memorypoint.application.consistency import (
    Reason,
    Review,
    candidate_reasons,
    patched_fields,
)
from memorypoint.application.request import CommandError, CorrectionError, errors_text
from memorypoint.application.request.context import RequestContext
from memorypoint.domain.knowledge import Lifecycle
from memorypoint.domain.records import FORM, form_errors, normalized
from memorypoint.domain.records.json import JSONValue, same_json
from memorypoint.domain.records.models import Record, RecordContent
from memorypoint.domain.records.profile import profile_properties
from memorypoint.domain.records.scope import with_stored_paths
from memorypoint.domain.records.transitions import state_problem
from memorypoint.domain.records.versions import Revision, replacement_start
from memorypoint.domain.workspace.models import Store

from .checks import record_problems
from .identities import RecordIds
from .models import EditRecordParams, SaveRecordParams


@dataclass(frozen=True)
class Proposal:
    """All revisions and the candidate decisions covered by one approval."""

    revisions: list[Revision]
    kept: list[Record]
    held: dict[str, str]
    reasons: dict[str, Reason]

    @property
    def pending(self) -> dict[str, str]:
        """Labels exposed to callers for the candidates still awaiting a decision."""
        return {key: reason.label for key, reason in self.reasons.items()}

    def matches(self, other: "Proposal") -> bool:
        """Retain exact JSON types for every target, profile and review decision."""
        return same_json(asdict(self), asdict(other))


def _validate(
    ctx: RequestContext[object], record: dict[str, object], every: dict[str, Record]
) -> RecordContent:
    if errors := form_errors(record):
        raise CommandError(errors_text(errors))
    contents = cast(RecordContent, record)
    if errors := record_problems(ctx.project, contents, every):
        raise CommandError(errors_text(errors))
    return contents


def _active(every: dict[str, Record], identity: str) -> Record:
    if identity not in every:
        raise CommandError(f"edit.id: record does not exist in this store: {identity}.")
    record = every[identity]
    if problem := state_problem(record, "replace"):
        raise CommandError(problem)
    return record


def _targets(proposal: dict[str, JSONValue], every: dict[str, Record]) -> list[Record]:
    if "ids" not in proposal:
        identity = proposal.get("id")
        if not isinstance(identity, str):
            raise CommandError("edit.id: expected a record id.")
        return [_active(every, identity)]
    ids = proposal["ids"]
    if "id" in proposal or not isinstance(ids, list) or len(ids) < 2:
        raise CommandError("replace.ids: supply at least two IDs instead of id.")
    targets = []
    for key in ids:
        if not isinstance(key, str):
            raise CommandError("replace.ids: expected string record ids.")
        targets.append(_active(every, key))
    if len(set(ids)) != len(ids):
        raise CommandError("replace.ids: record ids must be distinct.")
    return targets


def _replacement(
    ctx: RequestContext[object],
    targets: list[Record],
    every: dict[str, Record],
    proposal: dict[str, JSONValue],
    at: str,
    family: str | None,
) -> RecordContent:
    base = targets[0]
    updates = with_stored_paths(
        {
            name: value
            for name, value in proposal.items()
            if name not in {"id", "ids", "action", "clear", "patches"}
        },
        ctx.project.key,
        family,
    )
    cleared = proposal.get("clear", [])
    if not isinstance(cleared, list):
        raise CommandError("replace.clear: expected a list of field names.\n")
    clear = []
    for name in cleared:
        if not isinstance(name, str):
            raise CommandError("replace.clear: expected a list of field names.\n")
        clear.append(name)
    if "patches" in proposal:
        if len(targets) != 1:
            raise CommandError("patches require exactly one source version.")
        try:
            patched = patched_fields(base, proposal["patches"])
        except ValidationError as error:
            raise CommandError(
                f"Invalid patches: {error.errors(include_input=False)[0]['msg']}. "
                "Use field/old/new or step/op/text."
            ) from error
        except ValueError as error:
            raise CommandError(f"Cannot patch {base['id']}: {error}") from error
        if patched.keys() & updates.keys():
            raise CommandError("replace: cannot patch and replace the same field.")
        updates.update(patched)
    if updates.keys() & set(clear):
        raise CommandError("replace: cannot change and clear the same field.")
    if not updates and not clear and len(targets) == 1:
        raise CommandError("replace: no changed fields supplied.\n")
    kind = updates.get("kind", base["kind"])
    if not isinstance(kind, str) or kind not in FORM:
        raise CommandError(f"replace.kind: unknown kind {kind!r}.\n")
    names = {"kind", *(field.name for field in FORM[kind])}
    unknown = set(clear) - (names - {"kind"})
    if unknown:
        raise CommandError(
            f"replace.clear: unknown fields: {', '.join(sorted(unknown))}.\n"
        )
    replacement = {name: value for name, value in base.items() if name in names}
    if kind == "profile" and base["kind"] == "profile":
        replacement["properties"] = profile_properties(base["properties"])
    replacement.update(updates)
    for name in clear:
        replacement.pop(name, None)
    contents = _validate(ctx, replacement, every)
    return replacement_start(
        base, contents, explicit="effective_from" in updates, at=at
    )


def _corrected(
    ctx: RequestContext[object],
    store: Store,
    every: dict[str, Record],
    original: Revision,
    changes: dict[str, JSONValue],
) -> Revision:
    """Apply direct user edits without changing the operation or its targets."""
    contents = dict(original.contents)
    editable = {field.name for field in FORM[original.contents["kind"]]}
    if unknown := changes.keys() - editable:
        raise CommandError(f"Cannot edit {sorted(unknown)}.")
    updates = with_stored_paths(
        dict(changes), ctx.project.key, store.scope_family(ctx.project.name)
    )
    for name, value in updates.items():
        if value is None:
            contents.pop(name, None)
        else:
            contents[name] = value
    validated = _validate(ctx, contents, every)
    if len(original.targets) == 1 and same_json(
        normalized(contents), normalized(original.targets[0])
    ):
        raise CommandError("The card now matches the stored version.")
    return Revision(validated, original.targets)


def plan(
    ctx: RequestContext[object],
    store: Store,
    records: list[Record],
    fields: dict[str, JSONValue],
    *,
    editing: bool,
    at: str,
    corrections: Corrections = (),
) -> Proposal:
    """Resolve all identities against one snapshot before any user interaction."""
    every = {record["id"]: record for record in records}
    aliases = RecordIds(every)
    proposal = aliases.proposal(fields)
    raw = proposal.pop("review", {})
    proposal.pop("archive", None)
    try:
        review = Review.model_validate(raw)
    except ValidationError as exc:
        issue = exc.errors(include_input=False)[0]
        raise CommandError(f"review {issue['loc']}: {issue['msg']}") from exc

    targets = _targets(proposal, every) if editing else []
    assigned = {r["id"] for r in targets}

    def assign(reference: str) -> Record:
        key = aliases.resolve(reference)
        if key in assigned:
            raise CommandError(
                f"Review {key} only once. Use exactly one action per version."
            )
        assigned.add(key)
        return _active(every, key)

    kept = [assign(key) for key in review.keep]
    held = {assign(key)["id"]: question for key, question in review.hold.items()}
    primary_targets = targets + [assign(key) for key in review.replace]
    # Manual drafts already contain full project names, including other families.
    family = (
        store.scope_family(ctx.project.name)
        if isinstance(ctx.params, (SaveRecordParams, EditRecordParams))
        else None
    )

    def new_record(fields: dict[str, JSONValue]) -> RecordContent:
        body = with_stored_paths(dict(fields), ctx.project.key, family)
        return _validate(ctx, body, every)

    body = (
        _replacement(ctx, targets, every, proposal, at, family)
        if editing
        else new_record(proposal)
    )
    revisions = [Revision(body, tuple(primary_targets))]
    for key, update in review.edit.items():
        target = assign(key)
        if not update or {"id", "ids", "action", "review"} & update.keys():
            raise CommandError(
                f"review.edit[{key}]: supply changed fields or patches only."
            )
        revised = _replacement(
            ctx, [target], every, aliases.proposal(update), at, family
        )
        if same_json(normalized(revised), normalized(target)):
            raise CommandError(f"review.edit[{key}] is unchanged. Use keep.")
        revisions.append(Revision(revised, (target,)))
    for addition in review.add:
        revisions.append(Revision(new_record(aliases.proposal(addition))))

    if "archive" in fields and len(revisions) != 1:
        raise CommandError("Cite each independent archive change separately.")
    if corrections:
        if len(corrections) != len(revisions):
            raise CommandError("The editor must return one set of changes per card.")
        for index, changes in enumerate(corrections):
            if not changes:
                continue
            try:
                revisions[index] = _corrected(
                    ctx, store, every, revisions[index], aliases.proposal(changes)
                )
            except CommandError as exc:
                raise CorrectionError(index, str(exc)) from exc
    memory = Lifecycle(records, at)
    affected = candidate_reasons(
        memory,
        (r.contents for r in revisions),
        [target for r in revisions for target in r.targets],
        review.entities,
    )
    pending = {key: reason for key, reason in affected.items() if key not in assigned}
    return Proposal(revisions, kept, held, pending)

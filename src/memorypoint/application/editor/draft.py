"""Validate a manual draft against the opened versions before review."""

from memorypoint.application.confirmation.models import (
    ConfirmationRequest,
    RevisionReview,
)
from memorypoint.application.consistency import candidate_reasons
from memorypoint.application.records.identities import RecordIds
from memorypoint.application.records.results import (
    DraftResult,
    PendingReview,
    Unchanged,
)
from memorypoint.application.records.revisions import Proposal, plan
from memorypoint.application.records.save import submit, writable_records
from memorypoint.application.request import CommandError
from memorypoint.application.request.context import RequestContext
from memorypoint.application.request.parameters import StoreSelection
from memorypoint.domain.knowledge import Lifecycle
from memorypoint.domain.records import FORM
from memorypoint.domain.records.form import normalized
from memorypoint.domain.records.json import JSONValue, same_json
from memorypoint.domain.records.models import Record
from memorypoint.domain.records.scope import with_stored_paths
from memorypoint.domain.records.versions import Revision
from memorypoint.interfaces.clock import now
from memorypoint.interfaces.logging import LogCollector

from .catalog import EditorCatalog


class EditorDraft(StoreSelection):
    """Select the draft's store explicitly for analysis, review and locked save."""

    catalog: EditorCatalog
    store: str
    identity: str | None
    fields: dict[str, JSONValue]
    keep: tuple[str, ...] = ()
    edits: dict[str, dict[str, JSONValue]] = {}

    def matches(self, request: ConfirmationRequest) -> bool:
        """Bind the Save click to every displayed form and its original target."""
        change = request.change
        if not isinstance(change, RevisionReview) or request.revise is not None:
            return False
        if request.root != self.catalog.root or request.store != self.store:
            return False
        if tuple(record["id"] for record in change.kept) != self.keep:
            return False
        forms = [(self.identity, self.fields), *self.edits.items()]
        if len(forms) != len(change.revisions):
            return False
        aliases = RecordIds(request.records)
        for (key, values), revision in zip(forms, change.revisions, strict=True):
            targets = (key,) if key else ()
            if tuple(record["id"] for record in revision.targets) != targets:
                return False
            expected = with_stored_paths(
                dict(aliases.proposal(values)), request.project_key, None
            )
            if not same_json(normalized(expected), normalized(revision.contents)):
                return False
        return True

    def proposal(self, records: list[Record]) -> dict[str, JSONValue] | None:
        """Return changed fields, or None for the exact version already on file."""
        kind = self.fields.get("kind")
        if not isinstance(kind, str) or kind not in FORM:
            raise CommandError(f"Unknown record kind {kind!r}.")
        allowed = {"kind", *(field.name for field in FORM[kind])}
        if unknown := self.fields.keys() - allowed:
            raise CommandError(f"Unknown fields for {kind}: {sorted(unknown)}.")
        targets = (self.identity,) if self.identity is not None else ()
        self.catalog.verify(records, targets + self.keep + tuple(self.edits))
        if self.identity is None:
            fields: dict[str, JSONValue] = {
                name: value for name, value in self.fields.items() if value is not None
            }
        else:
            fields = self._changes(self.identity, self.fields)
            if not fields:
                return None
            fields.update(id=self.identity, action="replace")
        if self.keep or self.edits:
            edits: dict[str, JSONValue] = {}
            for identity, values in self.edits.items():
                edits[identity] = self._changes(identity, values)
            fields["review"] = {"keep": list(self.keep), "edit": edits}
        return fields

    def _changes(
        self, identity: str, values: dict[str, JSONValue]
    ) -> dict[str, JSONValue]:
        entry = next(
            (row for row in self.catalog.entries if row.identity == identity), None
        )
        if not entry or entry.store != self.store:
            raise CommandError(f"Cannot find {identity} in {self.store}.")
        if values.get("kind") != entry.kind:
            raise CommandError(f"Cannot change the kind of {identity}.")
        changes: dict[str, JSONValue] = {}
        clear: list[JSONValue] = []
        for name, value in values.items():
            if same_json(value, entry.values.get(name)):
                continue
            if value is None:
                clear.append(name)
            else:
                changes[name] = value
        if clear:
            changes["clear"] = clear
        # The manual form shows an explicit date, even when only the title
        # changed. Omitting it would make the new version start at publication.
        if changes and values.get("effective_from"):
            changes["effective_from"] = values["effective_from"]
        if changes and not entry.editable:
            raise CommandError(f"Record {identity} is read-only.")
        return changes


def draft_plan(
    ctx: RequestContext[EditorDraft], log: LogCollector
) -> tuple[Lifecycle, Proposal]:
    """Inspect a validated draft without requesting confirmation or publishing."""
    draft = ctx.params
    store = ctx.store(draft.store)
    draft.catalog.checkout(ctx.project, store)
    records = writable_records(store)
    log.bind(records_loaded=len(records))
    fields = draft.proposal(records)
    memory = Lifecycle(records, now())
    if fields is None:
        # A stored version can still be inspected if a scoped path has vanished.
        assert draft.identity is not None
        record = memory.by_id[draft.identity]
        reasons = candidate_reasons(memory, (), [record], [])
        return memory, Proposal([Revision(record, (record,))], [], {}, reasons)
    proposal = plan(
        ctx, store, records, fields, editing=draft.identity is not None, at=memory.at
    )
    return memory, proposal


def save_draft(ctx: RequestContext[EditorDraft], log: LogCollector) -> DraftResult:
    """Send the desktop proposal through normal review and direct confirmation."""
    draft = ctx.params
    store = ctx.store(draft.store)
    checkout = draft.catalog.checkout(ctx.project, store)
    records = writable_records(store)
    fields = draft.proposal(records)
    if fields is None:
        log.result("unchanged")
        assert draft.identity is not None
        return Unchanged(identity=draft.identity)
    result = submit(
        ctx,
        log,
        store,
        records,
        fields,
        editing=draft.identity is not None,
        expected_checkout=checkout,
    )
    if isinstance(result, PendingReview):
        draft.catalog.verify(records, tuple(row.identity for row in result.candidates))
    return result

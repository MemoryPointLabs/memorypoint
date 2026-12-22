"""Knowledge from connected stores and its version snapshot for manual editing."""

from dataclasses import replace
from pathlib import Path

from pydantic.dataclasses import dataclass

from memorypoint.application.records.models import RecordView
from memorypoint.application.records.read import read_workspace, record_view
from memorypoint.application.request import CommandError
from memorypoint.application.request.context import RequestContext
from memorypoint.application.request.contract import STRICT_CONTRACT
from memorypoint.domain.knowledge import Lifecycle, conflicts, open_questions
from memorypoint.domain.knowledge.warnings import RecordWarning, summary_marks
from memorypoint.domain.records.form import editable_card
from memorypoint.domain.records.json import JSONValue, json_value, same_json
from memorypoint.domain.records.models import Record
from memorypoint.domain.records.profile import profile_properties
from memorypoint.domain.records.time import boundary
from memorypoint.domain.workspace.models import Project, Store
from memorypoint.interfaces.clock import now
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage.stores import store_checkout


@dataclass(frozen=True, config=STRICT_CONTRACT)
class CatalogEntry:
    """A form and navigation targets for a single visible record version."""

    identity: str
    store: str
    kind: str
    title: str
    values: dict[str, JSONValue]
    warnings: tuple[RecordWarning, ...]
    state: str
    modified: str
    valid_from: str
    valid_until: str | None
    editable: bool
    view: RecordView
    links: dict[str, str]


@dataclass(frozen=True, config=STRICT_CONTRACT)
class EditorCatalog:
    """All projects, bound to the working folder and the stores read at opening."""

    entries: tuple[CatalogEntry, ...]
    problems: tuple[str, ...]
    scale: int
    project_selectors: frozenset[str]
    _project: Project
    _checkouts: dict[str, list[str]]
    _originals: dict[str, Record]

    @property
    def project(self) -> str:
        return self._project.name or self.root.name or self.root.anchor

    @property
    def root(self) -> Path:
        return self._project.root

    @property
    def scope_keys(self) -> tuple[str, ...]:
        return self._project.scope_keys

    @property
    def stores(self) -> tuple[str, ...]:
        return tuple(self._checkouts)

    def checkout(self, project: Project, store: Store) -> list[str]:
        """Bind a proposal to the project and destination seen by the user."""
        expected = self._checkouts.get(store.name)
        if self._project != project or expected != store_checkout(store):
            raise CommandError(
                f"Project or store {store.name} changed. Reload the catalog."
            )
        return expected

    def verify(self, records: list[Record], identities: tuple[str, ...]) -> None:
        """The knowledge hash alone does not cover links, areas or lifecycle state."""
        current = {record["id"]: record for record in records}
        for identity in identities:
            if identity not in current or not same_json(
                current[identity], self._originals.get(identity)
            ):
                raise CommandError(
                    f"Record {identity} changed. Reload the catalog before saving."
                )


def _form(record: Record, project: Project) -> dict[str, JSONValue]:
    fields = {
        name: json_value(value, name)
        for name, value in editable_card(record, project.key).items()
    }
    if record["kind"] == "profile":
        fields["properties"] = profile_properties(record["properties"])
    return fields


def editor_catalog(ctx: RequestContext[None], log: LogCollector) -> EditorCatalog:
    """List active or still effective versions across all accessible stores."""
    workspace = replace(ctx.workspace, stores=ctx.workspace.available)
    project = workspace.project
    checkouts = {}
    unavailable = []
    for store in workspace.stores.values():
        try:
            checkouts[store.name] = store_checkout(store)
        except OSError as error:
            unavailable.append(f"Cannot identify store {store.name}: {error}")
    records, problems = read_workspace(workspace, log)
    memory = Lifecycle(records, now())
    clashes = conflicts(memory)
    questions = open_questions(memory)
    visible = {
        record["id"]: record
        for record in records
        if record["state"] == "active" or record["id"] in memory.in_effect
    }
    entries = []
    for identity, record in visible.items():
        owner = identity.partition("~")[0]
        links = {}
        references = list(record.get("related") or ())
        if question := record.get("question_id"):
            references.append(question)
        for reference in references:
            versions = memory.applicable(reference)
            if len(versions) == 1 and versions[0]["id"] in visible:
                links[reference] = versions[0]["id"]
            elif reference in visible:
                links[reference] = reference
        warnings = summary_marks(
            record, clashes.get(identity, set()), questions.get(identity, []), memory
        )
        change = record.get("state_changed")
        ends = memory.replacement_dates.get(identity)
        if until := record.get("effective_until"):
            expiry = boundary(until, end=True)
            ends = min(expiry, ends) if ends else expiry
        entries.append(
            CatalogEntry(
                identity=identity,
                store=owner,
                kind=record["kind"],
                title=record["title"],
                values=_form(record, project),
                warnings=tuple(warnings),
                state=memory.states[identity],
                valid_from=memory.starts[identity],
                valid_until=ends,
                modified=change["at"] if change else record["created_at"],
                editable=record["state"] == "active" and owner in checkouts,
                view=record_view(record, memory),
                links=links,
            )
        )
    entries.sort(key=lambda entry: entry.modified, reverse=True)
    log.bind(records_found=len(entries))
    return EditorCatalog(
        tuple(entries),
        tuple(problems + unavailable),
        workspace.confirmation_window_scale,
        frozenset(
            selector
            for store in workspace.stores.values()
            for selector in store.applies_to
            if "/" in selector
        ),
        project,
        checkouts,
        memory.by_id,
    )

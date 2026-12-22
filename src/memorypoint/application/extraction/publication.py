"""Join explicit archive citations to the current store and its live bindings."""

from dataclasses import dataclass

from pydantic import ValidationError

from memorypoint.application import extraction
from memorypoint.application.archive import material_for, sources
from memorypoint.application.request import CommandError
from memorypoint.application.request.context import RequestContext
from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.records.models import RecordContent
from memorypoint.domain.workspace.models import Store
from memorypoint.interfaces.search_index.structure import Material
from memorypoint.interfaces.storage.extraction import ExtractionQueue


@dataclass(frozen=True)
class Publication:
    """The exact sources presented for approval, rechecked before publication."""

    refs: extraction.References
    evidence: extraction.Evidence

    @property
    def provenance(self) -> dict[str, JSONValue]:
        return self.evidence.provenance.model_dump(mode="json", exclude_none=True)

    def verify(
        self, ctx: RequestContext[object], store: Store, entries: dict[str, str]
    ) -> None:
        if _resolve(ctx, store, self.refs, entries) != self.evidence:
            raise CommandError("Archive evidence changed during confirmation.")


def publication_for(
    ctx: RequestContext[object],
    store: Store,
    proposal: dict[str, JSONValue],
    contents: RecordContent,
) -> Publication | None:
    if "archive" not in proposal:
        return None
    try:
        refs = extraction.References.model_validate(proposal["archive"])
    except ValidationError as error:
        issue = error.errors(include_input=False)[0]
        raise CommandError(f"archive {issue['loc']}: {issue['msg']}") from error
    evidence = _resolve(ctx, store, refs, ctx.workspace.archives.for_store(store.name))
    missing = evidence.provenance.fields.keys() - contents.keys()
    if missing:
        raise CommandError(f"Evidence for absent fields: {', '.join(sorted(missing))}")
    if (
        proposal.get("action") != "delete"
        and contents["kind"] == "fact"
        and contents.get("known_how") != "source-stated"
    ):
        raise CommandError("Archive facts require known_how=source-stated")
    return Publication(refs, evidence)


def _resolve(
    ctx: RequestContext[object],
    store: Store,
    refs: extraction.References,
    entries: dict[str, str],
) -> extraction.Evidence:
    queue = ExtractionQueue(ctx.user.extractions, store)
    try:
        manifest = queue.read(queue.path(refs.job))
        bindings = {s.alias: s for s in sources(ctx.user, entries, store)}
        documents: dict[int, Material] = {}
        for number in {q.file for q in refs.quotes}:
            if number > len(manifest.files):
                raise ValueError(f"Unknown file {number} in extraction {refs.job}")
            doc = manifest.files[number - 1]
            material = material_for(doc, bindings)
            material.source.verify(material.citation)
            documents[number] = material
        return extraction.resolve(refs, documents)
    except ValueError as error:
        raise CommandError(f"Cannot cite extraction {refs.job}: {error}") from error

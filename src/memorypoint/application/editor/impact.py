"""On-demand evidence for an editor draft in one store and checkout."""

import re
from pathlib import Path

from pydantic.dataclasses import dataclass

from memorypoint.application.request.context import RequestContext
from memorypoint.application.request.contract import STRICT_CONTRACT
from memorypoint.domain.knowledge import Lifecycle
from memorypoint.domain.knowledge.conflicts import conflict_reason
from memorypoint.domain.knowledge.scope import (
    applies_to_paths,
    scoped_in_project,
    whole_project,
)
from memorypoint.domain.records import FORM
from memorypoint.domain.records.models import Record, RecordContent, is_saved
from memorypoint.domain.records.scope import is_pattern
from memorypoint.domain.records.time import boundary
from memorypoint.domain.workspace.models import DEFAULT, Project
from memorypoint.interfaces.git.references import References, git_references
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage import SettingsError
from memorypoint.interfaces.storage.projects import PROJECT_MARKER

from .draft import EditorDraft, draft_plan


@dataclass(frozen=True, config=STRICT_CONTRACT)
class Finding:
    """A record, its visibility and the exact basis for including it."""

    identity: str
    title: str
    scopes: tuple[str, ...]
    exclusions: tuple[str, ...]
    local: bool
    reason: str
    evidence: tuple[str, ...]
    starts: str | None
    citations: tuple[tuple[str, str], ...]


@dataclass(frozen=True, config=STRICT_CONTRACT)
class ImpactReport:
    """Keep mechanical conflicts, explicit links and tentative matches separate."""

    title: str
    draft: bool
    store: str
    local_key: str
    at: str
    effective: bool
    conflicts: tuple[Finding, ...]
    links: tuple[Finding, ...]
    matches: tuple[Finding, ...]
    sources: dict[Path, tuple[str, ...]]
    files: References


def inspect_impact(ctx: RequestContext[EditorDraft], log: LogCollector) -> ImpactReport:
    """Explain one validated draft without publishing or changing its review."""
    memory, proposal = draft_plan(ctx, log)
    revision = proposal.revisions[0]
    draft = revision.contents
    targets = {record["id"] for record in revision.targets}
    project = ctx.project
    store = ctx.params.store
    start = draft.get("effective_from")
    end = draft.get("effective_until")
    at = max(memory.at, boundary(start)) if start else memory.at
    if at > memory.at:
        memory = Lifecycle(memory.records, at)
    effective = (
        draft["id"] in memory.in_effect
        if is_saved(draft)
        else not end or boundary(end, end=True) > at
    )

    def local(record: RecordContent) -> bool:
        return whole_project(record, project.scope_keys) or scoped_in_project(
            record, project.scope_keys
        )

    def finding(
        record: Record,
        reason: str,
        evidence: tuple[str, ...] = (),
        *,
        citations: tuple[tuple[str, str], ...] = (),
    ) -> Finding:
        key = record["id"]
        return Finding(
            identity=key,
            title=record["title"],
            scopes=tuple(record["scopes"]),
            exclusions=tuple(record.get("exclusions") or []),
            local=local(record),
            reason=reason,
            evidence=evidence,
            starts=memory.starts[key] if memory.starts[key] > memory.at else None,
            citations=citations,
        )

    conflicts: dict[str, Finding] = {}
    if effective:
        for key in sorted(memory.in_effect - targets):
            other = memory.by_id[key]
            if conflict := conflict_reason(draft, other):
                conflicts[key] = finding(other, conflict.kind, conflict.evidence)

    links: list[Finding] = []
    matches: list[Finding] = []
    procedures: dict[str, Record] = {}
    for key, reason in proposal.reasons.items():
        candidate = memory.by_id[key]
        if reason.citations:
            for citing, _ in reason.citations:
                source = memory.by_id[citing]
                if source["kind"] == "procedure" and citing in memory.in_effect:
                    procedures[citing] = source
            links.append(finding(candidate, reason.label, citations=reason.citations))
        elif key not in conflicts:
            matches.append(finding(candidate, reason.label, reason.evidence))

    records: list[RecordContent] = [
        r for r in revision.targets if r["id"] in memory.in_effect
    ]
    if effective and not is_saved(draft):
        records.append(draft)
    outgoing = {key for record in records for key in record.get("related") or []}
    resolved: dict[str, list[str]] = {}
    for key in sorted(outgoing):
        for related in memory.applicable(key):
            if related["id"] in targets:
                continue
            resolved.setdefault(related["id"], []).append(key)
            if related["kind"] == "procedure":
                procedures[related["id"]] = related
    for key, citations in resolved.items():
        links.append(finding(memory.by_id[key], "related", tuple(citations)))

    # A question may already be closed, so it has no applicable version.
    questions = {qid for r in records if (qid := r.get("question_id"))}
    for key in sorted(questions):
        if question := memory.by_id.get(key):
            relation = "answers" if draft.get("question_id") == key else "was answering"
            links.append(finding(question, relation, (key,)))

    mentions: dict[Path, set[str]] = {}
    for record in [*records, *procedures.values()]:
        if local(record):
            for path in _paths(record, project):
                mentions.setdefault(path, set()).add(record["title"])
    files = _references(ctx, set(mentions)) if mentions else References()
    sources = {path: tuple(sorted(mentions[path])) for path in files.targets}
    log.bind(
        impact_candidates=len(proposal.reasons),
        impact_conflicts=len(conflicts),
        impact_references=len(files.locations),
        impact_unavailable=files.unavailable,
        impact_skipped=files.skipped,
    )
    return ImpactReport(
        title=draft["title"],
        draft=not is_saved(draft),
        store=store,
        local_key=project.local_key,
        at=memory.at,
        effective=effective,
        conflicts=tuple(conflicts.values()),
        links=tuple(links),
        matches=tuple(matches),
        sources=sources,
        files=files,
    )


def _references(ctx: RequestContext[EditorDraft], mentions: set[Path]) -> References:
    """Configured archives and store contents are outside the checkout search."""
    excluded = {s.directory for s in ctx.workspace.connections.values()}
    excluded.update((ctx.user.indexes, ctx.user.extractions))
    if ctx.params.store == DEFAULT:
        excluded.update(ctx.workspace.personal_scope.excluded_paths)
    try:
        for store in ctx.workspace.connections:
            excluded.update(
                Path(path).resolve()
                for path in ctx.workspace.archives.for_store(store).values()
            )
    except (SettingsError, OSError, RuntimeError):
        return References(unavailable=True)
    return git_references(ctx.project.root, mentions, excluded, PROJECT_MARKER)


_PATH = re.compile(
    r"(?<![\w./:@\\-])(?:\./)?(?:[\w.-]+/)*[\w.-]+\.[a-zA-Z][\w-]*(?![\w/\\-])"
)


def _paths(record: RecordContent, project: Project) -> set[Path]:
    """Take explicit local file scopes and path tokens from human text fields."""
    paths = set()
    for scope in record["scopes"]:
        if not is_pattern(scope) and not scope.endswith("/"):
            path = project.local_path(scope)
            if path is not None and path.is_relative_to(project.root):
                paths.add(path.relative_to(project.root))
    for field in FORM[record["kind"]]:
        if field.type not in ("line", "text", "texts") or field.name == "related":
            continue
        contents = record.get(field.name)
        if not contents:
            continue
        for text in contents if isinstance(contents, list) else [contents]:
            if isinstance(text, str):
                paths.update(Path(token) for token in _PATH.findall(text))
    return {
        path
        for path in paths
        if ".." not in path.parts
        and (
            whole_project(record, project.scope_keys)
            or applies_to_paths(record, [path.as_posix()], project.scope_keys)
        )
    }

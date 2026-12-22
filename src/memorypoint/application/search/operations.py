"""Coordinate ranking across the visible record and archive sources."""

from dataclasses import replace

from memorypoint.application.archive import (
    archive_overview,
    record_source,
    visible_sources,
)
from memorypoint.application.records.read import read_workspace
from memorypoint.application.request.context import RequestContext
from memorypoint.domain.knowledge import Lifecycle, conflicts, open_questions
from memorypoint.domain.knowledge.warnings import summary_marks
from memorypoint.interfaces.clock import now
from memorypoint.interfaces.logging import LogCollector

from .hybrid import Query
from .models import SearchRecordsParams, SearchResult
from .ranking import Results, search
from .records import RecordMatches, topic_matches


def search_records(
    ctx: RequestContext[SearchRecordsParams], log: LogCollector
) -> SearchResult:
    """Search current knowledge using the supplied kind and state filters."""
    params = ctx.params
    log.parameters(
        has_query=bool(params.query), kinds=len(params.kinds), states=len(params.states)
    )
    records, problems = (
        read_workspace(ctx.workspace, log)
        if params.includes_records
        else ([], list(ctx.workspace.problems))
    )
    lifecycle = Lifecycle(records, now())
    query = Query(params.query.strip())
    matches = RecordMatches([], set(), 0)
    found = Results([], [])
    if params.includes_records:
        matches = topic_matches(
            lifecycle,
            query,
            list(params.kinds),
            list(params.states),
            (record_source(ctx.user, store) for store in ctx.workspace.stores.values()),
            problems,
        )
    archive = None
    if params.includes_archive:
        sources = visible_sources(ctx.user, ctx.workspace)
        found = search(sources, query, params.archive_offset)
        if not params.includes_records and not found.hits and not found.warnings:
            archive = archive_overview(sources)
    if matches.hits:
        doubts = open_questions(lifecycle)
        conflicting = conflicts(lifecycle)
        hits = []
        for hit in matches.hits:
            key = hit.record["id"]
            warnings = summary_marks(
                hit.record, conflicting.get(key, set()), doubts.get(key, []), lifecycle
            )
            hits.append(
                replace(hit, warnings=tuple(warnings), expired=key in lifecycle.expired)
            )
        matches = replace(matches, hits=hits)
    return SearchResult(
        records=matches,
        archive=found,
        query=query.text,
        quoted=bool(query.phrases),
        has_records=bool(records),
        local_key=ctx.project.local_key,
        problems=tuple(problems),
        overview=archive,
    )

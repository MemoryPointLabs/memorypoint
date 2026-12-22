"""Hybrid retrieval over disposable indexes. Only selected sources are searched."""

import re
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path

from memorypoint.domain.documents.citations import ArchiveOrigin, Citation
from memorypoint.interfaces.search_index.passages import (
    IndexReadError,
    PassageIndex,
    Span,
    open_index,
)
from memorypoint.interfaces.search_index.source import Source

from .config import ARCHIVE_LIMIT, EXCERPT_CHARS
from .excerpts import anchor, excerpt, heading_end, table_body_start
from .hybrid import Query, scores
from .passages import WINDOW

POOL = 100
VERSION = re.compile(r"(?<![\d.])v?(\d+\.\d+(?:\.\d+)*)(?!\w|\.\d)", re.I)


@dataclass(frozen=True)
class Hit:
    citation: Citation
    start: int
    body: str
    section: str
    location: str
    score: float
    matching: bool
    modified: int
    metadata: str
    kind: str
    exact: bool = False
    content_start: int = 0
    match_bounds: tuple[int, int] | None = None
    ordinal: int = 0
    document_chars: int = 0

    @property
    def match(self) -> range | None:
        return range(*self.match_bounds) if self.match_bounds else None

    @property
    def heading_only(self) -> bool:
        return self.kind == "text" and self.content_start == len(self.body)

    def join(self, following: "Hit") -> "Hit | None":
        """Combine contiguous evidence only when one citation can cover both."""
        if self.citation != following.citation:
            return None
        if self.start + len(self.body) != following.start:
            return None
        if self.heading_only and following.kind in ("table", "row"):
            # Table connectors append the column names to the owning section.
            if not following.section.startswith(self.section + " / "):
                return None
        elif following.section != self.section or following.content_start:
            return None
        elif not self.heading_only and (
            self.kind != "text"
            or following.kind != "text"
            or len(self.body) + len(following.body) > EXCERPT_CHARS
        ):
            return None
        return replace(
            self,
            body=self.body + following.body,
            content_start=self.content_start + following.content_start,
            kind=following.kind,
            section=following.section,
            score=max(self.score, following.score),
            exact=self.exact or following.exact,
            matching=self.matching or following.matching,
        )

    def preview(self, limit: int) -> str:
        """The full citation retains headings even when the label shows them."""
        text = self.body[self.content_start :].rstrip()
        match = self.match
        if match is None:
            start = len(text) - len(text.lstrip())
            match = range(start, start + 1)
        return excerpt(
            text, match, limit, by_line=self.kind in ("table", "row", "code")
        )

    @property
    def identity(self) -> str:
        return self.citation.span(self.start, self.start + len(self.body))


@dataclass(frozen=True)
class Results:
    hits: list[Hit]
    warnings: list[str]
    more: bool = False


def versions(text: str) -> set[str]:
    return set(VERSION.findall(text.replace("_", " ")))


def search_source(
    source: Source,
    db: PassageIndex,
    query: Query,
    limit: int,
    warnings: list[str],
) -> list[Hit]:
    if not db.available(
        f"{source.store}/{source.alias}", warnings, semantic=not query.phrases
    ):
        return []
    for path, warning in db.issues():
        warnings.append(f"{source.alias}/{path}: {warning}")
    if not query.text:
        return [
            _hit(source.origin, row, row.modified, True, False)
            for row in db.newest(limit)
        ]

    matches = scores(db, query, limit, source.alias, warnings)
    if not matches:
        return []
    hits: list[Hit] = []
    requested = versions(query.text)
    for r in db.matching(matches):
        path = r.path
        declared: set[str] = set()
        if requested:
            declared = versions(Path(path).stem)
            if not declared:
                edition = re.findall(
                    r"^(?:version|edition|title):[ \t]*(.*)$",
                    r.metadata,
                    re.I | re.M,
                )
                declared = versions(" ".join(edition) or r.section.split(" / ")[0])
            if declared and requested.isdisjoint(declared):
                continue
        score, matching = matches[r.id]
        exact = query.matches_exactly(path, r.metadata, r.section, r.body)
        if requested & declared:
            score += 0.30
        hit = _hit(source.origin, r, score, matching, exact)
        # Combine before assigning ranks so a continuation cannot repeat a row.
        if hits and (joined := hits[-1].join(hit)) is not None:
            hits[-1] = joined
        else:
            hits.append(hit)
    return hits


def _hit(
    source: ArchiveOrigin, row: Span, score: float, matching: bool, exact: bool
) -> Hit:
    body: str = row.body
    section: str = row.section
    kind: str = row.kind
    content_start = 0
    if kind == "text":
        content_start = heading_end(body, section)
    elif kind == "table":
        content_start = table_body_start(body, section)
    return Hit(
        citation=Citation(source, row.path, row.revision),
        start=row.start,
        body=body,
        section=section,
        location=row.location,
        score=score,
        matching=matching,
        modified=row.modified,
        metadata=row.metadata,
        kind=kind,
        exact=exact,
        content_start=content_start,
    )


def _excerpt(hit: Hit, query: Query, structure: list[tuple[int, str, str, str]]) -> Hit:
    """Choose whole connector blocks at the match. Do not cross a section or row."""
    content = hit.body[hit.content_start :].rstrip()
    match = anchor(content, query)
    if match is None:
        return hit
    hit = replace(hit, match_bounds=(match.start, match.stop))
    if (
        hit.content_start
        or hit.kind != "text"
        or len(hit.body) <= EXCERPT_CHARS
        or query.matches_exactly(hit.section, Path(hit.citation.path).name)
    ):
        return hit
    offset = hit.start + match.start
    start = 0
    for i, (length, location, section, kind) in enumerate(structure):
        if start + length <= offset:
            start += length
            continue
        end = start + length
        if kind == "text" and length < 180:
            for neighbor in (i - 1, i + 1):
                if not 0 <= neighbor < len(structure):
                    continue
                size, _, heading, category = structure[neighbor]
                if (
                    category != "text"
                    or heading != section
                    or end - start + size > EXCERPT_CHARS
                ):
                    continue
                if neighbor < i:
                    start -= size
                else:
                    end += size
        # Connector blocks spanning multiple search windows keep the matched window.
        if (
            start < hit.start
            or end > hit.start + len(hit.body)
            or end < hit.start + match.stop
        ):
            return hit
        return replace(
            hit,
            start=start,
            match_bounds=(offset - start, offset - start + len(match)),
            body=hit.body[start - hit.start : end - hit.start],
            location=location,
            section=section,
        )
    raise ValueError(f"Inconsistent archive coordinates for {hit.citation.path}")


def _complete_lines(db: PassageIndex, hit: Hit) -> Hit:
    """Recover split lines only within the same connector block and revision."""
    if hit.kind != "text" or hit.content_start or "\n" not in hit.body:
        return hit
    end = hit.start + len(hit.body)
    before = after = ""
    for start, body in db.neighbors(
        hit.citation.path, hit.start, end, hit.section, hit.location, WINDOW
    ):
        if start + len(body) == hit.start:
            before = body.rpartition("\n")[2]
        elif start == end and not hit.body.endswith("\n"):
            after = body.partition("\n")[0]
    if not before and not after:
        return hit
    return replace(hit, start=hit.start - len(before), body=before + hit.body + after)


def _with_heading_content(db: PassageIndex, hit: Hit) -> Hit:
    """Read the adjoining window from the ranked snapshot if only the title hit."""
    row = db.following(hit.citation.path, hit.start + len(hit.body))
    if row is None:
        return hit
    following = _hit(hit.citation.source, row, hit.score, False, False)
    return hit.join(following) or hit


def search(sources: list[Source], query: Query, offset: int = 0) -> Results:
    """Reserve early slots for independent documents and retain each origin."""
    if query.text and not query.words:
        return Results([], [])
    warnings: list[str] = []
    found: list[Hit] = []
    indexes: dict[ArchiveOrigin, tuple[Source, PassageIndex]] = {}
    with ExitStack() as stack:
        for source in sources:
            if not source.available():
                warnings.append(f"{source.alias}: source unavailable")
                continue
            if not source.indexed():
                warnings.append(f"{source.store}/{source.alias}: indexing pending")
                continue
            try:
                db = stack.enter_context(open_index(source))
                # Rank a stable candidate set across pages. Browsing has no
                # reranking pool and can advance through the whole inventory.
                limit = POOL if query.text else offset + ARCHIVE_LIMIT + 1
                found.extend(search_source(source, db, query, limit, warnings))
                indexes[source.origin] = source, db
            except (OSError, IndexReadError) as error:
                warnings.append(f"{source.alias}: index unavailable ({error})")
        return _ranked_page(found, indexes, query, offset, warnings)


def _ranked_page(
    found: list[Hit],
    indexes: dict[ArchiveOrigin, tuple[Source, PassageIndex]],
    request: Query,
    offset: int,
    warnings: list[str],
) -> Results:
    """Select excerpts from exactly the index revisions used to rank the hits."""
    found.sort(
        key=lambda h: (
            not h.exact,
            -h.score,
            h.citation.source.store,
            h.citation.source.alias,
            h.citation.path,
            h.start,
        )
    )
    count: dict[Citation, int] = defaultdict(int)
    ranked: list[tuple[float, Hit]] = []
    seen: set[tuple[Citation, str, str]] = set()
    for hit in found:
        key = hit.citation, hit.section, hit.body
        if key in seen:
            continue
        seen.add(key)
        ranked.append((hit.score / (1 + 0.4 * count[hit.citation]), hit))
        count[hit.citation] += 1
    ranked.sort(key=lambda pair: (not pair[1].exact, -pair[0]))
    shown: list[Hit] = []
    structures: dict[Citation, tuple[list[tuple[int, str, str, str]], int]] = {}
    for ordinal, (score, hit) in enumerate(ranked[offset:], start=offset + 1):
        if len(shown) == ARCHIVE_LIMIT:
            return Results(shown, warnings, more=True)
        source, db = indexes[hit.citation.source]
        try:
            if hit.citation not in structures:
                source.verify(hit.citation)
                blocks = db.structure(hit.citation.path)
                structures[hit.citation] = blocks, sum(block[0] for block in blocks)
            if hit.heading_only:
                hit = _with_heading_content(db, hit)
            elif request.text:
                hit = _complete_lines(db, hit)
        except (OSError, ValueError, IndexReadError) as error:
            warnings.append(f"{hit.citation.path}: cannot verify excerpt ({error})")
            continue
        structure, document_chars = structures[hit.citation]
        shown.append(
            _excerpt(
                replace(
                    hit, ordinal=ordinal, score=score, document_chars=document_chars
                ),
                request,
                structure,
            )
        )
    return Results(shown, warnings)

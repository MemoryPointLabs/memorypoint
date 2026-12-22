"""Query interpretation, candidate selection and fusion shared by both indexes."""

import math
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from itertools import chain
from typing import TYPE_CHECKING

from memorypoint.domain.lexical import folded, identifiers, terms
from memorypoint.interfaces.search_index.passages import PassageIndex, VectorBatch

from .config import (
    KEYWORD_WINDOW,
    MIN_RELEVANCE,
    NEUTRAL_BASELINE,
    QUESTION_CORRECTION,
    QUESTION_WINDOW,
    SEMANTIC_ONLY_LIMIT,
    STRICT_WINDOW,
    STRONG_MATCH,
    SemanticWindow,
)
from .topics import document_phrases

if TYPE_CHECKING:
    from memorypoint.interfaces.embeddings import Vector

QUOTED = re.compile(r'"([^"]+)"')
# Body, section, title and properties, in index field order.
BM25_WEIGHTS = (1.0, 1.6, 2.0, 0.6)
BM25_PIVOT = 3.0
RANK_OFFSET = 3
TERM_WEIGHT = 0.55
PROXIMITY_WEIGHT = 0.25


@dataclass(frozen=True)
class Query:
    """Share lazy query and reference vectors across the visible stores."""

    text: str

    @cached_property
    def phrases(self) -> tuple[str, ...]:
        return tuple(folded(p) for p in QUOTED.findall(self.text))

    @cached_property
    def exact(self) -> str:
        return folded(self.text.strip('"'))

    def matches_exactly(self, *fields: str) -> bool:
        """Preserve punctuation and never manufacture a phrase across fields."""
        return bool(self.exact) and any(self.exact in folded(text) for text in fields)

    @cached_property
    def words(self) -> set[str]:
        return set(terms(self.text))

    @cached_property
    def document_type(self) -> tuple[str, ...]:
        return () if self.phrases else document_phrases(self.exact)

    @cached_property
    def alternatives(self) -> tuple[str, ...]:
        return self.document_type or tuple(sorted(self.words))

    @cached_property
    def keyword(self) -> bool:
        return self.text.isalpha() and len(self.words) == 1 and not self.document_type

    @cached_property
    def window(self) -> SemanticWindow:
        """Require strong evidence for identifiers and unsegmented text."""
        if self.keyword:
            return KEYWORD_WINDOW
        if self.document_type or len(self.words) < 2 or any(identifiers(self.text)):
            return STRICT_WINDOW
        if len(self.text.split()) > 1:
            return QUESTION_WINDOW
        # Many overlapping CJK n-grams may still represent a single word.
        return SemanticWindow(
            STRONG_MATCH, QUESTION_WINDOW.margin, QUESTION_WINDOW.limit
        )

    @cached_property
    def vector(self) -> "Vector":
        from memorypoint.interfaces.embeddings import encoder

        return encoder().query(self.text)

    @cached_property
    def neutral_vector(self) -> "Vector":
        """Measure each passage's affinity for a prompt with no subject."""
        from memorypoint.interfaces.embeddings import encoder

        return encoder().query("" if self.keyword else "?")

    def similarities(self, passages: "Vector", *, calibrate: bool) -> "Vector":
        """Calibrate generic matches in sources with no shared terms."""
        import numpy as np

        scores: Vector = np.einsum("ij,j->i", passages, self.vector)
        if not calibrate:
            return scores
        neutral = np.einsum("ij,j->i", passages, self.neutral_vector)
        correction = NEUTRAL_BASELINE - neutral
        if self.keyword:
            # Preserve the raw score and cap the boost at one keyword window.
            scores += np.clip(correction, 0, self.window.margin)
        else:
            scores += QUESTION_CORRECTION * correction
        return scores


def semantic(
    db: PassageIndex,
    query: Query,
    limit: int,
    eligible: set[int] | None,
    *,
    shared_terms: bool,
) -> dict[int, float]:
    """Keep strong matches and a small neighborhood of a credible peak."""
    if query.phrases or not query.words:
        return {}
    window = query.window
    calibrate = not shared_terms and window != STRICT_WINDOW
    ranked = _nearest(db.embeddings(eligible), query, limit, calibrate=calibrate)
    if not ranked or ranked[0][1] < window.minimum_peak:
        return {}
    cutoff = ranked[0][1] - window.margin
    weak_limit = SEMANTIC_ONLY_LIMIT if calibrate else window.limit
    return {
        row: score
        for rank, (row, score) in enumerate(ranked)
        if score >= STRONG_MATCH or (rank < weak_limit and score >= cutoff)
    }


def _nearest(
    batches: Iterator[VectorBatch],
    query: Query,
    limit: int,
    *,
    calibrate: bool,
) -> list[tuple[int, float]]:
    """Scan unit passages in blocks. Break score ties by ascending passage ID."""
    window = query.window
    floor = window.minimum_peak - window.margin
    ranked: list[tuple[int, float]] = []
    for batch in batches:
        import numpy as np

        similarities = query.similarities(batch.vectors, calibrate=calibrate)
        above = np.flatnonzero(similarities >= floor)
        # Outside the first window only strong matches can survive the merge.
        strong = int(np.count_nonzero(similarities >= STRONG_MATCH))
        keep = min(limit, max(strong, window.limit))
        if len(above) > keep:
            above = above[np.argsort(-similarities[above], kind="stable")[:keep]]
        ranked.extend((batch.ids[i], float(similarities[i])) for i in above)
        if len(ranked) > limit:
            ranked.sort(key=lambda pair: -pair[1])
            del ranked[limit:]
            floor = ranked[-1][1]
    ranked.sort(key=lambda pair: -pair[1])
    return ranked


def scores(
    db: PassageIndex,
    query: Query,
    limit: int,
    source: str,
    warnings: list[str],
    *,
    eligible: set[int] | None = None,
) -> dict[int, tuple[float, bool]]:
    """Map passage IDs to a hybrid score and whether the text itself matched."""
    keywords = db.lexical(
        query.alternatives,
        query.phrases,
        BM25_WEIGHTS,
        limit if eligible is None else None,
    )
    if eligible is not None:
        keywords = {row: score for row, score in keywords.items() if row in eligible}
    if query.document_type and keywords:
        # A full phrase in any supported language has complete term coverage.
        return {
            row: (_lexical_score(TERM_WEIGHT + PROXIMITY_WEIGHT, weight), True)
            for row, weight in keywords.items()
        }
    try:
        dense = semantic(db, query, limit, eligible, shared_terms=bool(keywords))
    except Exception as exc:
        warnings.append(f"{source}: semantic search unavailable ({type(exc).__name__})")
        dense = {}

    text = _text_scores(db, keywords, query)
    # A stray word in a translation must not switch on relative ranking.
    rerank = query.window == QUESTION_WINDOW and bool(text) and bool(dense)
    if rerank:
        peak = max(keywords.values())
        rank_support = {
            row: RANK_OFFSET / (RANK_OFFSET + rank) for rank, row in enumerate(dense)
        }
    combined: dict[int, tuple[float, bool]] = {}
    for row in text.keys() | dense.keys():
        lexical_score = text.get(row, 0.0)
        similarity = dense.get(row, 0.0)
        strongest = max(lexical_score, similarity)
        if rerank:
            relative = (
                keywords.get(row, 0.0) + BM25_PIVOT * rank_support.get(row, 0.0)
            ) / (peak + BM25_PIVOT)
            score = 0.25 * strongest + 0.75 * relative
        else:
            score = strongest + 0.10 * min(lexical_score, similarity)
        combined[row] = score, row in text
    return combined


def _lexical_score(coverage: float, bm25: float) -> float:
    return coverage + 0.20 * bm25 / (bm25 + BM25_PIVOT)


def _text_scores(
    db: PassageIndex, keywords: dict[int, float], query: Query
) -> dict[int, float]:
    """Measure coverage in the same Unicode and identifier projection as FTS."""
    if not keywords:
        return {}
    frequencies: Counter[str] = Counter()
    occurrences: dict[int, tuple[tuple[str, ...], set[str]]] = {}
    query_tokens = " " + " ".join(terms(query.text)) + " "
    complete_titles: set[int] = set()
    for row, body, section, title, properties in db.text_fields(keywords):
        # A question may contain a complete multi-word title even when the
        # fresh index has too few records for BM25 to distinguish rare words.
        title = title.strip()
        if " " in title and f" {title} " in query_tokens:
            complete_titles.add(row)
        fields: tuple[str, ...] = body, section, title, properties
        matched = query.words.intersection(
            chain.from_iterable(field.split() for field in fields)
        )
        occurrences[row] = (fields if len(matched) > 1 else ()), matched
        frequencies.update(matched)

    # Estimate rarity within eligible candidates. Missing terms cost one unit
    # of coverage, without the rarity bonus of a distinctive term we did find.
    weights = {
        word: 1 + math.log((len(keywords) + 1) / (count + 1))
        for word, count in frequencies.items()
    }
    total = math.fsum(weights.get(word, 1.0) for word in query.words)
    scores: dict[int, float] = {}
    for row, (fields, matched) in occurrences.items():
        bm25 = keywords[row]
        mass = math.fsum(weights[word] for word in matched)
        # Even a perfect window cannot contain more than all matched terms.
        term_score = TERM_WEIGHT * mass
        coverage = (term_score + PROXIMITY_WEIGHT * mass) / total
        if fields:
            if (
                not query.phrases
                and row not in complete_titles
                and _lexical_score(coverage, bm25) < MIN_RELEVANCE
            ):
                continue
            closest = _closest_weight(fields, weights)
            coverage = (term_score + PROXIMITY_WEIGHT * closest) / total
        if row in complete_titles:
            coverage = max(coverage, MIN_RELEVANCE)
        score = _lexical_score(coverage, bm25)
        # Incidental words from a question must not boost an unrelated passage.
        if query.phrases or score >= MIN_RELEVANCE:
            scores[row] = score
    return scores


def _closest_weight(fields: tuple[str, ...], weights: dict[str, float]) -> float:
    """Find the heaviest set of distinct query terms in one 24-token window."""
    closest = 0.0
    for field in fields:
        window: dict[str, int] = {}
        for index, word in enumerate(field.split()):
            if word not in weights:
                continue
            window = {w: i for w, i in window.items() if index - i < 24}
            window[word] = index
            closest = max(closest, math.fsum(weights[w] for w in window))
    return closest

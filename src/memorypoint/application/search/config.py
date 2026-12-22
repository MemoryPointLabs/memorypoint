"""Retrieval thresholds and excerpt limits."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SemanticWindow:
    """Bound weaker suggestions by peak score, relative distance and rank."""

    minimum_peak: float
    margin: float
    limit: int


STRONG_MATCH = 0.85
STRICT_WINDOW = SemanticWindow(minimum_peak=STRONG_MATCH, margin=0, limit=0)
KEYWORD_WINDOW = SemanticWindow(minimum_peak=0.835, margin=0.02, limit=5)
QUESTION_WINDOW = SemanticWindow(minimum_peak=0.80, margin=0.08, limit=8)
NEUTRAL_BASELINE = 0.82
QUESTION_CORRECTION = 0.5
SEMANTIC_ONLY_LIMIT = 5

RECORD_LIMIT = 25
ARCHIVE_LIMIT = 10
MIN_RELEVANCE = 0.50
EXCERPT_CHARS = 600

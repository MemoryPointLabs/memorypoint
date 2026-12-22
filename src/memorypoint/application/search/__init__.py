"""Public evidence types and maximum excerpt size."""

from .config import EXCERPT_CHARS
from .ranking import Hit, Results
from .records import RecordMatches

__all__ = [
    "EXCERPT_CHARS",
    "Hit",
    "RecordMatches",
    "Results",
]

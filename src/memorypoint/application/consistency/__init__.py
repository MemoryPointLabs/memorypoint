"""Candidate discovery and exact, version-relative knowledge edits."""

from .changes import Review, patched_fields
from .impact import Reason, candidate_reasons

__all__ = ["Reason", "Review", "candidate_reasons", "patched_fields"]

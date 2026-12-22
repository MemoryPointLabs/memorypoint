"""Archive instructions and revision-bound evidence for normal record changes."""

from pathlib import Path

from .evidence import Evidence, References, resolve

INSTRUCTIONS = Path(__file__).with_name("instructions.md").resolve()

__all__ = ["INSTRUCTIONS", "Evidence", "References", "resolve"]

"""Decode an immutable file snapshot into ordered document blocks."""

from collections.abc import Callable
from pathlib import Path

from memorypoint.domain.documents.models import Document

from .docx import read_docx
from .markdown import read_markdown
from .pdf import read_pdf
from .tables import csv_document, spreadsheet
from .text import CODE_TYPES, code, plain_text

__all__ = ["supported", "extract", "needs_text_view"]

TEXT_VIEWS: dict[str, Callable[[bytes], Document]] = {
    ".pdf": read_pdf,
    ".docx": read_docx,
    ".xls": spreadsheet,
    ".xlsx": spreadsheet,
    ".csv": csv_document,
}
READERS: dict[str, Callable[[bytes], Document]] = {
    **TEXT_VIEWS,
    ".md": read_markdown,
    ".markdown": read_markdown,
    ".txt": plain_text,
}


def needs_text_view(path: Path) -> bool:
    return path.suffix.lower() in TEXT_VIEWS


def supported(path: Path) -> bool:
    ext = path.suffix.lower()
    return (
        ext in CODE_TYPES or ext in READERS or path.name in {"Dockerfile", "Makefile"}
    )


def extract(path: Path, raw: bytes) -> Document:
    """Report unreadable sources consistently on cold and indexed reads."""
    try:
        reader = READERS.get(path.suffix.lower())
        if reader:
            return reader(raw)
        if supported(path):
            return code(raw)
    except Exception as error:
        # Parser exceptions may include private source text.
        return Document([], warnings=(f"Extraction failed ({type(error).__name__})",))
    raise ValueError(f"Unsupported archive document {path}")

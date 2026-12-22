"""Group search quotations and account for source labels in the MCP page."""

from os.path import commonpath
from pathlib import Path

from memorypoint.api.rendering.archive import LABEL, display, source_text
from memorypoint.application.search import EXCERPT_CHARS, Hit

LABEL_CHARS = 200


def _common_section(passages: list[tuple[Hit, str]]) -> str:
    """Lift only complete shared heading components into the document label."""
    if len(passages) == 1:
        return ""
    paths = [hit.section.split(" / ") for hit, _ in passages]
    common: list[str] = []
    for names in zip(*paths, strict=False):
        if len(set(names)) != 1:
            break
        common.append(names[0])
    return " / ".join(common)


def _coverage(hit: Hit, preview: str) -> str:
    if len(hit.body) == hit.document_chars and preview == hit.body.rstrip():
        return ""
    return f" · partial {hit.document_chars}"


def _quotation(preview: str) -> str:
    return "".join("\n> " + line for line in preview.splitlines())


def quotation_cost(hit: Hit, preview: str) -> int:
    """Count only fields that can change when a quotation grows."""
    return len(_quotation(preview)) + len(_coverage(hit, preview))


def _archive_header(path: Path, hit: Hit, common: str, preview: str) -> str:
    summary = _coverage(hit, preview)
    if common:
        summary += " · " + display(common)[-LABEL_CHARS:]
    source = source_text(path, hit.modified, hit.metadata, summary)
    if len(source) > EXCERPT_CHARS + len(summary):
        return source_text(Path("…") / path.name, hit.modified, "", summary)
    return source


def _shared_directory(paths: list[Path]) -> Path:
    """Factor out whole path components only when the page gets shorter."""
    if len(paths) < 2:
        return Path()
    shared = Path(commonpath([path.parent for path in paths]))
    length = len(display(str(shared))) + 1
    header = len("Source: \n") + length
    if shared.parts and header < len(paths) * length and header <= EXCERPT_CHARS:
        return shared
    return Path()


def archive_text(hits: list[Hit], previews: list[str]) -> str:
    """Show one source per document in order of its strongest match."""
    lines = [LABEL]
    documents: dict[tuple[Path, str], list[tuple[Hit, str]]] = {}
    for hit, preview in zip(hits, previews, strict=True):
        doc = hit.citation
        path = Path(doc.source.store) / doc.source.alias / doc.path
        documents.setdefault((path, doc.handle), []).append((hit, preview))
    base = _shared_directory([path for path, _ in documents])
    if base.parts:
        lines.append(f"Source: {display(str(base))}/")
    for (path, handle), passages in documents.items():
        first, preview = passages[0]
        common = _common_section(passages)
        lines.append(_archive_header(path.relative_to(base), first, common, preview))
        lines.append(f"document: {handle}")
        previous_section = ""
        for hit, preview in passages:
            label = display(hit.location)[:LABEL_CHARS]
            if label.startswith("line "):
                label = "L" + label[5:]
            if hit.section not in ("", common, hit.location, previous_section):
                relative = hit.section.removeprefix(common + " / ")
                label += " · " + display(relative)[-LABEL_CHARS:]
            previous_section = hit.section
            if not hit.matching:
                label += " (semantic suggestion)"
            lines.append(f"[{hit.identity}] {label}{_quotation(preview)}")
    return "\n".join(lines)

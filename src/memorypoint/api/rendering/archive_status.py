"""Shared archive status for search and context."""

from memorypoint.application.archive_models import ArchiveOverview


def overview_text(archive: ArchiveOverview) -> str:
    if archive.error and not archive.roots:
        return f"Archive status unavailable ({archive.error})."
    if not archive.roots:
        return "No archive sources."
    label = f"Archive roots: {archive.roots}"
    if archive.external:
        label += f" ({archive.external} external)"
    if archive.unavailable:
        reason = f" ({archive.error})" if archive.error else ""
        return f"{label}. Source unavailable{reason}."
    if not archive.nonempty and not archive.external:
        return "Archive empty."
    return f"{label}." if archive.nonempty else f"{label}. Archive empty."

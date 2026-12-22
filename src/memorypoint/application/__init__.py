"""Public operations. All caller-specific protocol code belongs in api."""

from .archive import ArchiveSession, connect_archive, disconnect_archive
from .context.operation import get_context
from .editor.catalog import CatalogEntry, EditorCatalog, editor_catalog
from .editor.draft import EditorDraft, save_draft
from .editor.impact import Finding, ImpactReport, inspect_impact
from .extraction.operations import (
    complete_archive,
    extract_archive,
)
from .plugins import SUPPORTED_CLIENTS, install, uninstall
from .records.edit import ACTIONS as EDIT_ACTIONS
from .records.edit import edit_record
from .records.read import (
    get_record,
    get_record_form,
)
from .records.results import DraftResult, ReviewCandidate
from .records.save import save_record
from .search.operations import search_records
from .stores import (
    connect_store,
    create_store,
    disconnect_store,
    list_stores,
    update_store,
)

__all__ = [
    "EDIT_ACTIONS",
    "ArchiveSession",
    "CatalogEntry",
    "EditorCatalog",
    "EditorDraft",
    "DraftResult",
    "ReviewCandidate",
    "Finding",
    "ImpactReport",
    "inspect_impact",
    "editor_catalog",
    "save_draft",
    "extract_archive",
    "complete_archive",
    "connect_archive",
    "disconnect_archive",
    "get_context",
    "get_record",
    "get_record_form",
    "search_records",
    "save_record",
    "edit_record",
    "list_stores",
    "create_store",
    "connect_store",
    "disconnect_store",
    "update_store",
    "install",
    "uninstall",
    "SUPPORTED_CLIENTS",
]

"""Local archive binding and availability contracts."""

from pathlib import Path

from memorypoint.application.request.contract import Contract
from memorypoint.application.request.parameters import StoreSelection
from memorypoint.domain.documents.citations import Citation


class ConnectArchiveParams(StoreSelection):
    store: str
    path: Path
    alias: str | None = None


class DisconnectArchiveParams(StoreSelection):
    store: str
    alias: str


class ArchiveOverview(Contract):
    """Availability observed without scanning the contents of source trees."""

    roots: int = 0
    external: int = 0
    nonempty: bool = False
    unavailable: bool = False
    error: str | None = None


class ArchiveBinding(Contract):
    store: str
    alias: str
    connected: bool


class OutlineEntry(Contract):
    reference: str
    title: str


class Reading(Contract):
    """Verified archive content and navigation for one requested reference."""

    citation: Citation
    path: Path
    modified: int
    metadata: str
    text: str
    section: str
    location: str
    navigation: dict[str, str]
    links: tuple[tuple[str, str], ...]
    outline: tuple[OutlineEntry, ...] | None = None

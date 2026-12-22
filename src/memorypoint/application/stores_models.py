"""Store administration contracts."""

from pathlib import Path
from typing import Literal

from memorypoint.application.request.contract import Contract


class StoreOptions(Contract):
    """None preserves existing selectors. An empty tuple clears them."""

    language: str | None
    applies_to: tuple[str, ...] | None


class CreateStoreParams(Contract):
    name: str | None
    path: Path | None
    project: str | None
    options: StoreOptions


class UpdateStoreParams(Contract):
    name: str
    options: StoreOptions


class ConnectStoreParams(Contract):
    path: Path


class DisconnectStoreParams(Contract):
    name: str


class StoreStatus(Contract):
    store: str
    path: Path
    connected: bool
    active: bool
    archive_sources: dict[str, str]
    active_path: Path | None = None


class StoreInventory(Contract):
    project: str
    stores: tuple[StoreStatus, ...]
    problems: tuple[str, ...]


class StoreChange(Contract):
    action: Literal["connected", "disconnected", "configured"]
    store: str
    path: Path
    changed: bool

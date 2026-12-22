"""Terminal text, JSON and actionable diagnostics for local commands."""

import json

from memorypoint.application import SUPPORTED_CLIENTS
from memorypoint.application.archive_models import ArchiveBinding
from memorypoint.application.extraction.models import Assignment, Completion, EmptyQueue
from memorypoint.application.plugins import MissingClient, PluginChange
from memorypoint.application.request import ParameterError
from memorypoint.application.stores_models import StoreChange, StoreInventory


def plugin_text(change: PluginChange) -> str:
    title = SUPPORTED_CLIENTS[change.client]
    if change.action == "removed":
        return (
            f"Memory Point removed from {title}. "
            "Your records in .memorypoint/ are kept."
        )
    if change.action == "updated":
        status = f"Memory Point is already installed for {title}; plugin files updated."
    else:
        status = f"Memory Point installed for {title}."
    restart = f"Restart {title} to load it"
    if change.client == "codex":
        # Codex runs no hook until the user trusts it (learn.chatgpt.com/docs/hooks).
        restart += ", then trust its hooks with /hooks"
    return f"{status} Executable: {change.executable}\n{restart}."


def store_text(change: StoreChange) -> str:
    if change.action == "connected":
        prefix = "Connected" if change.changed else "Already connected:"
        return f"{prefix} {change.store} at {change.path}."
    if change.action == "disconnected":
        prefix = "Disconnected" if change.changed else "Already disconnected:"
        return f"{prefix} {change.store}. Files: {change.path}."
    prefix = "Configured" if change.changed else "Already configured:"
    return f"{prefix} {change.path}."


def archive_text(binding: ArchiveBinding) -> str:
    action = "Connected" if binding.connected else "Disconnected"
    return f"{action} archive source {binding.store}/{binding.alias}."


def inventory_json(inventory: StoreInventory) -> str:
    return json.dumps(
        inventory.model_dump(mode="json", exclude_none=True),
        ensure_ascii=False,
        indent=2,
    )


def extraction_json(result: Assignment | EmptyQueue | Completion) -> str:
    # An empty queue explicitly reports "documents": null.
    return json.dumps(result.model_dump(mode="json"), ensure_ascii=False)


def error_text(error: Exception, action: str | None) -> str:
    if isinstance(error, MissingClient):
        title = SUPPORTED_CLIENTS[error.client]
        name = f"{title} CLI" if error.client == "codex" else title
        return (
            f"{name} ({error.program}) not found. "
            f"Install {title} first, then run this again."
        )
    if isinstance(error, ParameterError):
        if error.reason == "project_requires_embedded_store":
            return "--project requires an embedded store."
        if error.reason == "empty_store_update":
            return "store update: supply --language or --applies-to"
        if error.reason == "ambiguous_store":
            return "Several project stores are available. Choose --store NAME."
        if error.reason == "invalid_archive_alias" and action == "connect":
            return f"{error} Choose an alias other than 'archive' with --name."
    return str(error)

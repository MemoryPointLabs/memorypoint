"""Shared constraints on the destination of an operation."""

from .contract import Contract


class StoreSelection(Contract):
    """An explicit selection restricts the read or change to one connected store."""

    store: str | None = None


def unknown_entries(
    name: str, entries: tuple[str, ...], allowed: tuple[str, ...]
) -> list[str]:
    return [
        f'{name}[{number}]: "{entry}" is not allowed. Fix: use {", ".join(allowed)}.'
        for number, entry in enumerate(entries, start=1)
        if entry not in allowed
    ]

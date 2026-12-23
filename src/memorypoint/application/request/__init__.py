"""Contracts shared by application operations and their callers."""

from typing import Literal


class CommandError(Exception):
    """Expected rejection. The message can be presented to the caller."""


class ParameterError(CommandError):
    """An adapter can offer a specific remedy without parsing the message."""

    def __init__(
        self,
        message: str,
        reason: Literal[
            "project_requires_embedded_store",
            "empty_store_update",
            "invalid_archive_alias",
            "ambiguous_store",
        ],
    ) -> None:
        super().__init__(message)
        self.reason = reason


class CorrectionError(CommandError):
    """A rejected edit with the zero-based index of its card in this proposal."""

    def __init__(self, index: int, message: str) -> None:
        super().__init__(f"Card {index + 1}: {message}")
        self.index = index


class ConfirmationError(CommandError):
    """A required decision was declined, cancelled, invalid or unavailable."""

    def __init__(self, message: str, status: str) -> None:
        super().__init__(message)
        self.status = status


def errors_text(errors: list[str]) -> str:
    """Summarize invalid input without requesting an unconditional retry."""
    count = f"{len(errors)} errors"
    if len(errors) == 1:
        count = "1 error"
    return "\n".join([f"{count}. Correct the input before retrying.", *errors]) + "\n"

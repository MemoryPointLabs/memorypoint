"""Validate low-level MCP values before constructing request models."""

from collections.abc import Mapping

from memorypoint.application.request import CommandError, errors_text
from memorypoint.domain.records.json import JSONValue, json_value

from .schemas import SCHEMAS


class Arguments:
    """Narrow the untyped tool arguments supplied by the low-level MCP server."""

    def __init__(self, tool: str, raw: Mapping[str, object]) -> None:
        allowed = SCHEMAS[tool]["properties"]
        errors = []
        for key in raw:
            if key in allowed:
                continue
            hint = f"use {', '.join(allowed)}."
            if tool == "get_context" and key == "store":
                hint = "omit store. get_context uses the project's active stores."
            elif key == "review" and tool in ("save_record", "edit_record"):
                parent = "record" if tool == "save_record" else "edit"
                hint = f"put review inside {parent} as {parent}.review."
            errors.append(f"{key}: unknown argument. Fix: {hint}")
        if errors:
            raise CommandError(errors_text(errors))
        self.raw = raw

    def text(self, key: str, default: str = "") -> str:
        value = self.raw.get(key, default)
        if not isinstance(value, str):
            raise CommandError(f"{key}: expected a string.")
        return value

    def strings(self, key: str) -> tuple[str, ...]:
        entries = self.raw.get(key, [])
        if not isinstance(entries, list) or not all(
            isinstance(entry, str) for entry in entries
        ):
            raise CommandError(f"{key}: expected an array of strings.")
        return tuple(entries)

    def flag(self, key: str) -> bool:
        value = self.raw.get(key, False)
        if not isinstance(value, bool):
            raise CommandError(f"{key}: expected a boolean.")
        return value

    def proposal(self, key: str) -> dict[str, JSONValue]:
        try:
            proposal = json_value(self.raw.get(key), key)
        except ValueError as error:
            raise CommandError(str(error)) from error
        if not isinstance(proposal, dict):
            raise CommandError(f"{key}: expected one JSON object.")
        return proposal

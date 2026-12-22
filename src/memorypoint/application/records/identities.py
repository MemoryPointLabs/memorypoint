"""Allocate version IDs and resolve handles against one store snapshot."""

import secrets
from collections.abc import Container, Iterable

from memorypoint.application.request import CommandError
from memorypoint.domain.records.ids import ALPHABET, id_parts, short_id
from memorypoint.domain.records.json import JSONValue


class RecordIds:
    def __init__(self, identities: Iterable[str]) -> None:
        self.aliases: dict[str, str | None] = {}
        for identity in identities:
            alias = short_id(identity)
            self.aliases[alias] = None if alias in self.aliases else identity

    def resolve(self, reference: str) -> str:
        identity = self.aliases.get(reference, reference)
        if identity is None:
            raise CommandError(f"Ambiguous short id {reference}. Use the full id.")
        return identity

    def proposal(self, fields: dict[str, JSONValue]) -> dict[str, JSONValue]:
        """Expand only reference fields, leaving validation to the form or edit."""
        expanded = fields.copy()
        for key in ("id", "answer_id", "other_id", "question_id"):
            reference = fields.get(key)
            if isinstance(reference, str):
                expanded[key] = self.resolve(reference)
        for key in ("ids", "related"):
            refs = fields.get(key)
            if isinstance(refs, list):
                expanded[key] = [
                    self.resolve(ref) if isinstance(ref, str) else ref for ref in refs
                ]
        return expanded


def new_id(kind: str, title: str, taken: Container[str]) -> str:
    prefix, length = id_parts(kind, title)
    while True:
        suffix = "".join(secrets.choice(ALPHABET) for _ in range(length))
        identity = f"{prefix}-{suffix}"
        if identity not in taken:
            return identity

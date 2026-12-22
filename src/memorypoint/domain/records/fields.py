"""Record vocabulary shared by validation, storage and human and agent forms."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

DEFAULT_TEXT_LIMIT = 1000


@dataclass(frozen=True)
class Field:
    """One field in storage order. Limits on a list apply to each string."""

    name: str
    type: Literal[
        "line",
        "text",
        "boundary",
        "enum",
        "texts",
        "paths",
        "objects",
        "object",
        "json_object",
        "timestamp",
        "author",
    ]
    label: str = ""
    required: bool = False
    limit: int = DEFAULT_TEXT_LIMIT
    choices: Mapping[str, str] = field(default_factory=dict)
    min_items: int = 0
    max_items: int | None = None
    fields: tuple["Field", ...] = ()
    hint: str = ""
    review_label: str = ""
    action: str = ""
    group: Literal["main", "details", "validity", "scope"] = "main"
    required_when: tuple[str, str] | None = None

    @property
    def values(self) -> tuple[str, ...]:
        return tuple(self.choices)

    @property
    def english(self) -> str:
        return self.review_label or self.name.replace("_", " ").capitalize()

    def needs_value(self, record: Mapping[str, object]) -> bool:
        """Match a conditional requirement in both the validator and the editor."""
        if self.required_when is None:
            return self.required
        key, value = self.required_when
        return record.get(key) == value


@dataclass(frozen=True)
class Kind:
    """One kind's specific fields, prompts and constraints on the entire record."""

    name: str
    label: str
    meaning: str
    new: str
    edit: str
    save: str
    fields: tuple[Field, ...]
    example: Mapping[str, object]
    instructions: str = ""
    check: Callable[[Mapping[str, object]], list[str]] | None = None

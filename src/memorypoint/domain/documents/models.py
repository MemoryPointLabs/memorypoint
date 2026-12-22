"""Document contracts shared by readers, search and citation retrieval."""

from typing import Annotated

from pydantic import ConfigDict, Field
from pydantic.dataclasses import dataclass

_STRICT = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


@dataclass(frozen=True, config=_STRICT)
class Block:
    """A structural unit with its source location and section heading."""

    text: str
    location: str
    section: str = ""
    kind: str = "text"


@dataclass(frozen=True, config=_STRICT)
class Document:
    """Ordered text blocks and source information for one revision."""

    blocks: list[Block]
    metadata: str = ""
    links: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, config=_STRICT)
class Passage:
    """Text at an absolute character offset in the concatenated blocks."""

    start: Annotated[int, Field(ge=0)]
    text: str
    location: str
    section: str
    kind: str

    @property
    def end(self) -> int:
        return self.start + len(self.text)

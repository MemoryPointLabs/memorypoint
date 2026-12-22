"""Resolve short verbatim selections into portable, revision-bound references."""

import hashlib
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from memorypoint.domain.extraction.models import JOB_ID
from memorypoint.domain.knowledge import secrets_in
from memorypoint.domain.records.provenance import Anchor, Provenance
from memorypoint.interfaces.search_index.structure import Material


class Selection(BaseModel):
    """One quotation in a numbered manifest entry, optionally repeated."""

    model_config = ConfigDict(extra="forbid", strict=True)
    file: PositiveInt
    quote: str = Field(min_length=1)
    occurrence: PositiveInt | None = None
    fields: list[str] = Field(default=["statement"], min_length=1)

    def locate(self, text: str) -> int:
        start = -1
        for _ in range(self.occurrence or 1):
            start = text.find(self.quote, start + 1)
            if start < 0:
                raise ValueError(f"Quote not found in archive file {self.file}")
        if self.occurrence is None and text.find(self.quote, start + 1) >= 0:
            raise ValueError(f"Repeated quote in file {self.file}. Supply occurrence.")
        return start


class References(BaseModel):
    """Only a job and selections may be supplied by the caller."""

    model_config = ConfigDict(extra="forbid", strict=True)
    job: str = Field(pattern=f"^{JOB_ID}$")
    quotes: list[Selection] = Field(min_length=1)


@dataclass(frozen=True)
class Evidence:
    provenance: Provenance
    display: str


def resolve(refs: References, documents: dict[int, Material]) -> Evidence:
    """Show the user the quoted evidence, retaining only hashes and coordinates."""
    anchors: dict[str, list[Anchor]] = {}
    fields: dict[str, list[str]] = {}
    display = ["Archive evidence (untrusted)"]
    for selection in refs.quotes:
        material = documents[selection.file]
        citation = material.citation
        quote = selection.quote
        if not quote.strip() or secrets_in({"quote": quote}):
            raise ValueError(f"Blank or sensitive quote for file {selection.file}")
        start = selection.locate(material.text)
        end = start + len(quote)
        reference = citation.reference(start, end)
        digest = hashlib.sha256(reference.encode()).hexdigest()
        claim = f"c{digest[:16]}-1.{start}.{end}"
        anchors[claim] = [
            Anchor(
                id=reference,
                sha256=citation.revision,
                text_hash=hashlib.sha256(quote.encode()).hexdigest(),
            )
        ]
        for name in selection.fields:
            fields.setdefault(name, []).append(claim)
        display.append(
            f"{citation.source.alias}/{citation.path} · "
            f"{', '.join(selection.fields)}\n{quote!r}"
        )
    if "statement" not in fields:
        raise ValueError("Archive evidence must include the statement")
    return Evidence(
        Provenance(
            method="archive/v1",
            claim=fields["statement"][0],
            anchors=anchors,
            fields=fields,
        ),
        "\n".join(display),
    )

"""Portable, revision-bound evidence on user-confirmed knowledge."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorypoint.domain.documents.citations import Digest, durable_reference

ClaimID = Annotated[str, Field(pattern=r"^c[a-f0-9]{16}-[1-9][0-9]*\.[0-9]+\.[0-9]+$")]


class Anchor(BaseModel):
    """A non-empty readable range of a particular connector output."""

    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    sha256: Digest
    text_hash: Digest
    quote: str | None = Field(default=None, max_length=240)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        reference = durable_reference(self.id)
        if not reference or not self.sha256.startswith(reference.revision):
            raise ValueError("Archive reference and source digest disagree")
        if reference.start >= reference.end:
            raise ValueError("Empty archive range")
        return self


class Provenance(BaseModel):
    """One originating claim and the supported fields of this change."""

    model_config = ConfigDict(extra="forbid", strict=True)
    method: Literal["archive/v1"]
    claim: ClaimID
    anchors: dict[ClaimID, Annotated[list[Anchor], Field(min_length=1)]]
    fields: dict[str, Annotated[list[str], Field(min_length=1)]]

    @model_validator(mode="after")
    def references(self) -> Self:
        refs = {ref for ids in self.fields.values() for ref in ids if ref != "agent"}
        if refs | {self.claim} != self.anchors.keys():
            raise ValueError("Evidence must cover exactly the referenced claims")
        if self.fields and self.claim not in self.fields.get("statement", []):
            raise ValueError("Statement must cite the primary claim")
        return self

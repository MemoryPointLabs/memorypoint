"""Stable archive identifiers and exact ranges, independent of any index."""

import hashlib
import re
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import dataclass
from functools import cached_property
from typing import Annotated, ClassVar

from pydantic import Field

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_DURABLE = re.compile(
    r"(?P<store>[\w.-]+)~archive-(?P<alias>[a-f0-9]{16})\.(?P<key>[a-f0-9]{24})\."
    r"(?P<revision>[a-f0-9]{24})\.(?P<start>\d{1,15})\.(?P<end>\d{1,15})"
)
_COMPACT = re.compile(r"a:([A-Za-z0-9_-]{16})(?:\.(?:(toc)|(\d{1,15})\.(\d{1,15})))?")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def document_key(path: str, revision: str) -> bytes:
    """A document can be cited across rebuilds independently of window sizes."""
    return hashlib.sha256(f"{path}\0{revision}".encode()).digest()[:12]


def is_archive(identity: str) -> bool:
    return identity.startswith("a:") or "~archive-" in identity


@dataclass(frozen=True)
class ArchiveOrigin:
    store: str
    alias: str

    def identity(self, relative: str) -> str:
        return f"{self.store}~archive-{digest(self.alias)[:16]}.{digest(relative)}"


def namespace(source: ArchiveOrigin, key: bytes) -> bytes:
    """Reversible namespace for indexed lookups in a cache shared by store aliases.

    This disambiguates sources, never grants access. Only visible sources are tried.
    """
    mask = hashlib.sha256(f"{source.store}\0{source.alias}".encode()).digest()
    return bytes(
        left ^ right for left, right in zip(key, mask[: len(key)], strict=True)
    )


@dataclass(frozen=True)
class Citation:
    source: ArchiveOrigin
    path: str
    revision: str

    @cached_property
    def handle(self) -> str:
        key = namespace(self.source, document_key(self.path, self.revision))
        return "a:" + urlsafe_b64encode(key).decode("ascii")

    def span(self, start: int, end: int) -> str:
        return f"{self.handle}.{start}.{end}"

    def reference(self, start: int, end: int) -> str:
        """Durable evidence references retain the explicit revision prefix."""
        return f"{self.source.identity(self.path)}.{self.revision[:24]}.{start}.{end}"


@dataclass(frozen=True)
class CompactReference:
    handle: bytes
    start: int
    end: int
    outline: bool

    def document(self, source: ArchiveOrigin) -> bytes:
        return namespace(source, self.handle)


@dataclass(frozen=True)
class DurableReference:
    store: str
    alias: str
    key: str
    revision: str
    start: int
    end: int
    outline: ClassVar[bool] = False

    def matches(self, source: ArchiveOrigin) -> bool:
        return self.store == source.store and self.alias == digest(source.alias)[:16]


def durable_reference(identity: str) -> DurableReference | None:
    """Evidence requires an explicit revision, even when a compact handle exists."""
    match = _DURABLE.fullmatch(identity)
    if not match:
        return None
    return DurableReference(
        match["store"],
        match["alias"],
        match["key"],
        match["revision"],
        int(match["start"]),
        int(match["end"]),
    )


def parse_reference(identity: str) -> CompactReference | DurableReference:
    if short := _COMPACT.fullmatch(identity):
        return CompactReference(
            urlsafe_b64decode(short[1]),
            int(short[3] or 0),
            int(short[4] or 0),
            bool(short[2]),
        )
    if durable := durable_reference(identity):
        return durable
    raise ValueError(f"Invalid archive reference {identity}")

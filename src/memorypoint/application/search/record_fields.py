"""Select public record fields for lexical search, embeddings and evidence."""

import json
from collections.abc import Iterator

from memorypoint.domain.documents.citations import digest
from memorypoint.domain.documents.models import Block, Document
from memorypoint.domain.records.form import FORM
from memorypoint.domain.records.models import Record
from memorypoint.interfaces.search_index.source import IndexDocument

CONTENT_FIELDS = ("statement", "areas", "steps", "entity_name")


def _texts(pointer: str, value: object) -> Iterator[tuple[str, str]]:
    """Keep a JSON Pointer for each searchable string, including nested fields."""
    if isinstance(value, str):
        yield pointer, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _texts(f"{pointer}/{index}", item)
    elif isinstance(value, dict):
        for name, item in value.items():
            key = name.replace("~", "~0").replace("/", "~1")
            yield from _texts(f"{pointer}/{key}", item)


def content(record: Record) -> Iterator[tuple[str, str]]:
    """Yield body fields in index order with their original JSON pointers."""
    for name in CONTENT_FIELDS:
        yield from _texts(f"/{name}", record.get(name))


def metadata_fields(record: Record) -> Iterator[tuple[str, str]]:
    """Select the remaining public fields for lexical matching."""
    for field in FORM[record["kind"]]:
        if field.name != "title" and field.name not in CONTENT_FIELDS:
            yield from _texts(f"/{field.name}", record.get(field.name))


def strings(record: Record) -> Iterator[str]:
    """Only values from the public form participate in text search."""
    yield record["title"]
    for _, text in content(record):
        yield text
    for _, text in metadata_fields(record):
        yield text


def revision(record: Record) -> str:
    """Include editable tags and links, which the approval fingerprint excludes."""
    fields = [record.get(field.name) for field in FORM[record["kind"]]]
    return digest(json.dumps(fields, ensure_ascii=False, sort_keys=True))


def body(record: Record) -> str:
    """Separate fields by one character to preserve evidence offsets."""
    return "\n".join(text for _, text in content(record))


def project_record(record: Record, fingerprint: str) -> IndexDocument:
    """Embed the substance of a record. Keep other form values lexical only."""
    metadata = "\n".join(text for _, text in metadata_fields(record))
    title = record["title"]
    document = Document([Block(body(record), "", title)], metadata)
    return IndexDocument(revision=fingerprint, title=title, document=document)

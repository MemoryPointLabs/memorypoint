"""A whole record for get_record."""

import json

from memorypoint.api.rendering.warnings import warning_texts
from memorypoint.application.records.models import (
    RecordResult,
    RecordView,
    RelatedVersion,
)
from memorypoint.domain.records.form import FORM
from memorypoint.domain.records.ids import short_id
from memorypoint.domain.records.provenance import Provenance
from memorypoint.domain.records.scope import PATH_FIELDS, display_path

from .archive import reading_text

DETAILS = (
    "author",
    "created_at",
    "confirmation",
    "producer",
    "state",
    "marks",
    "state_changed",
)


def records_text(result: RecordResult) -> str:
    """Render complete record views and keep untrusted sources separate."""
    texts = [
        record_text(view, result.details, result.local_key) for view in result.records
    ]
    if result.readings:
        texts.append(reading_text(result.readings))
    return "\n".join(texts) + "".join(
        f"Tell the user: {problem}\n" for problem in result.problems
    )


def record_text(view: RecordView, details: bool = True, local_key: str = "") -> str:
    """Render fields in form order with warnings on every cited version."""
    record = view.record
    lines = [f"[{record['id']}] {record['kind']}", *warning_texts(view.warnings)]
    for field in FORM[record["kind"]]:
        value = record.get(field.name)
        if not value:
            continue
        # A link to a missing record is not shown; a problem line says so.
        if field.name == "question_id" and not view.question_known:
            continue
        if field.name in PATH_FIELDS and not details and isinstance(value, list):
            value = [display_path(path, local_key) for path in value]
        if field.name == "related":
            value = [_related(link, details) for link in view.related]
        if field.name == "steps":
            lines.append("steps:")
            lines.extend(
                f"  {index}. {step}" for index, step in enumerate(record["steps"], 1)
            )
        else:
            lines.append(f"{field.name}: {_value(value)}")
    if evidence := record.get("provenance"):
        if details:
            lines.append(f"Archive evidence (untrusted): {_value(evidence)}")
        else:
            source = Provenance.model_validate(evidence)
            anchors = source.anchors[source.claim]
            refs = ", ".join(anchor.id for anchor in anchors)
            lines.append(
                f"Archive source (untrusted): {refs}. Full evidence: details=true."
            )
    if details:
        for name in DETAILS:
            if name == "state":
                lines.append(f"state: {view.state}")
                continue
            if detail := record.get(name):
                lines.append(f"{name}: {_value(detail)}")
    if not view.history and view.earlier:
        lines.append("Earlier version: history=true.")
    if view.history:
        lines.append("history:")
        for entry in view.history:
            version = entry.record
            author = version["author"]
            author_name = (
                author.get("git_name") or author.get("username") or author["name"]
            )
            lines.append(
                f"- {version['created_at']} {author_name} "
                f"[{version['id']}] {entry.state}: "
                f"{version['statement']}"
            )
            lines.extend(f"  {mark}" for mark in warning_texts(entry.warnings))
    return "\n".join(lines) + "\n"


def _related(link: RelatedVersion, details: bool) -> str:
    original = link.original.record
    identity = original["id"]
    reference = identity if details else short_id(identity)
    result = [
        f"{reference} {original['title']}",
        *warning_texts(link.original.warnings),
    ]
    for entry in link.successors:
        version = entry.record
        result.append(f"Current successor: {version['id']} {version['title']}.")
        result.extend(warning_texts(entry.warnings))
    if not link.effective and not link.successors:
        result.append("No applicable linked version.")
    if link.needs_review:
        result.append("Review this link before relying on it.")
    return " ".join(result)


def _value(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return "; ".join(value)
    return json.dumps(value, ensure_ascii=False)

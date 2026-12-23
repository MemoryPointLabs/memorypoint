"""Compact agent forms derived from the record validator's field definitions."""

import json

from memorypoint.application.records.models import RecordForm
from memorypoint.domain.records.fields import DEFAULT_TEXT_LIMIT, Field
from memorypoint.domain.records.kinds import CATALOG
from memorypoint.domain.records.kinds.common import HEAD, TAIL


def form_text(form: RecordForm) -> str:
    """Share the common contract across all requested kinds."""
    lines = [
        "One primary record with kind. Extra records go in record.review.add "
        "(save_record) or edit.review.add (edit_record replace). "
        "Classify each point. Distinguish proposals, approvals and activation.",
        f"* required. Text ≤{DEFAULT_TEXT_LIMIT} chars per value unless shown. "
        "Dates YYYY-MM-DD or timestamps with seconds and Z or UTC offset.",
    ]
    if form.language:
        lines.append(f"Write records in {form.language}.")
    lines.extend(_field_line(field) for field in HEAD + TAIL)
    for kind in dict.fromkeys(form.kinds):
        definition = CATALOG[kind]
        lines.append(f"\nkind: {kind} — {definition.meaning}")
        lines.extend(_field_line(field) for field in definition.fields)
        if definition.instructions:
            lines.append(definition.instructions)
        example = {"kind": kind, **definition.example, "scopes": ["."]}
        lines.append("Example: " + json.dumps(example, ensure_ascii=False))
    return "\n".join(lines) + "\n"


def _field_line(field: Field) -> str:
    name = field.name + ("*" if field.required else "")
    shape: str = field.type
    if field.values:
        shape = "|".join(field.values)
    elif field.fields:
        shape = "{" + ", ".join(_field_line(f) for f in field.fields) + "}"
    elif field.type == "boundary":
        shape = "date/time"
    elif field.type in ("texts", "paths"):
        shape = "text" if field.type == "texts" else "path"
    if field.type in ("texts", "paths", "objects"):
        shape = f"[{shape}]"
    if field.max_items is not None:
        shape += f" {field.min_items}–{field.max_items}"
    elif field.min_items:
        shape += f" ≥{field.min_items}"
    if field.limit != DEFAULT_TEXT_LIMIT:
        shape += f" ≤{field.limit} chars"
    hint = field.hint
    return f"{name} {shape}" + (f" — {hint}" if hint else "")

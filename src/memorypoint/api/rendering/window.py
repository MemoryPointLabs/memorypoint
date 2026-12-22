"""Human-readable proposals for direct confirmation and saved record receipts."""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from difflib import ndiff

from memorypoint.api.rendering.scope import scopes_text
from memorypoint.domain.records.form import FORM, normalized
from memorypoint.domain.records.ids import short_id
from memorypoint.domain.records.kinds.common import TAIL
from memorypoint.domain.records.models import Record, RecordContent
from memorypoint.domain.records.scope import PATH_FIELDS, STORE_WIDE

OWN_LINES = frozenset(
    {"title", "statement", "scopes", "exclusions", "areas", "question_id"}
)
REVIEW_LABELS = {field.name: field.english for field in TAIL}


def noun(kind: str) -> str:
    if kind == "adr":
        return "ADR"
    return kind


class RecordReview:
    """Display the validated proposal in the context of its original snapshot."""

    def __init__(
        self, scope_keys: tuple[str, ...], records: Mapping[str, Record]
    ) -> None:
        self.project_roots = tuple(f"./{key}/" for key in scope_keys)
        self.records = records
        self.active_titles = Counter(
            record["title"]
            for record in records.values()
            if record["state"] == "active"
        )

    def title(self, identity: str) -> str:
        """Disambiguate same-name records and historical versions when needed."""
        record = self.records.get(identity)
        if record is None:
            return f"Missing record ({short_id(identity)})"
        title = str(record["title"])
        if record["state"] != "active" or self.active_titles[title] > 1:
            return f"{title} ({short_id(identity)})"
        return title

    def targets(self, records: Sequence[Record]) -> str:
        """Identify each record covered by a merge or tag rename."""
        return "\n".join(
            f"  • {noun(record['kind'])}  {self.title(record['id'])}"
            for record in records
        )

    def candidates(self, pending: Mapping[str, str], local_key: str) -> str:
        """Put every version ID ahead of the bodies, even for long procedures."""
        lines = [f"Not saved. Review candidates ({len(pending)})"]
        groups: dict[tuple[str, str], list[str]] = {}
        for number, (identity, reason) in enumerate(pending.items(), 1):
            record = self.records[identity]
            lines.append(
                f"[{short_id(identity)}] {number}. {record['kind']} · {record['title']}"
            )
            scope = scopes_text(
                record["scopes"], record.get("exclusions"), local_key=local_key
            )
            body = [f"{number}. {record['statement']}"]
            for field in FORM[record["kind"]]:
                name = field.name
                if name in OWN_LINES or name in ("related", "additions"):
                    continue
                if record.get(name) is not None:
                    body.append(_block(name, self._value(name, record)))
            groups.setdefault((scope, reason), []).append("\n".join(body))
        for (scope, reason), bodies in groups.items():
            lines.append(f"\nScope {scope} · {reason}")
            lines.extend(bodies)
        lines.append(
            "\nUse get_record for missing details. Resubmit with review inside "
            "record or edit. Each ID once: keep [IDs], replace [fully superseded "
            "IDs], edit {ID: fields or patches}, hold {ID: question} if unclear."
        )
        return "\n".join(lines) + "\n"

    def contents(self, record: RecordContent) -> str:
        """Show the body below the title, ending with scope and exclusions."""
        fields = normalized(record)
        blocks: list[str] = []
        if record["statement"] != record["title"]:
            blocks.append(record["statement"])
        details = [
            _block(name, self._value(name, record))
            for name, value in fields.items()
            if name not in ("kind", "title", "statement", *PATH_FIELDS)
            and value is not None
        ]
        if details:
            blocks.append("\n".join(details))
        paths = [
            _block(name, self._value(name, record))
            for name in PATH_FIELDS
            if fields.get(name)
        ]
        blocks.append("\n".join(paths))
        return "\n\n".join(blocks)

    def changes(self, before: Record, after: RecordContent) -> str:
        """Show both sides of changed fields and keep the applicable paths visible."""
        old, new = normalized(before), normalized(after)
        blocks: list[str] = []
        names = [name for name in old | new if name not in PATH_FIELDS]
        for name in (*names, *PATH_FIELDS):
            previous = self._value(name, before) if old.get(name) is not None else ""
            proposed = self._value(name, after) if new.get(name) is not None else ""
            if previous == proposed:
                if name in PATH_FIELDS and proposed:
                    blocks.append(_block(name, proposed))
                continue
            if name == "title":
                blocks.append(f"New title  {after['title']}")
                continue
            # ndiff's character guides assume a fixed width and break on wrapped lines.
            diff = ndiff(previous.splitlines(), proposed.splitlines())
            lines = "\n".join(line for line in diff if not line.startswith("? "))
            blocks.append(f"{field_label(name)}\n{lines}")
        return "\n\n".join(blocks)

    def _value(self, name: str, record: RecordContent) -> str:
        value = record.get(name)
        if name == "properties":
            return json.dumps(value, ensure_ascii=False, indent=2)
        if name == "question_id" and isinstance(value, str):
            return self.title(value)
        if name == "related" and isinstance(value, list):
            return _entries([self.title(identity) for identity in value])
        if name in PATH_FIELDS and isinstance(value, list):
            return _entries([self._scope(path) for path in value])
        if name == "steps" and isinstance(value, list):
            return "\n".join(f"  {i}. {step}" for i, step in enumerate(value, 1))
        if name == "options" and isinstance(value, list):
            return "\n".join(
                f"  {i}. {option['name']}\n"
                + _tradeoffs(option["pros"], option["cons"])
                for i, option in enumerate(value, 1)
            )
        if name == "consequences" and isinstance(value, dict):
            return _tradeoffs(value["positive"], value["negative"])
        if name == "areas" and isinstance(value, list):
            return ", ".join(value)
        if isinstance(value, list):
            return _entries(value)
        return str(value)

    def _scope(self, path: str) -> str:
        if path == STORE_WIDE:
            return "All projects"
        if path in self.project_roots:
            return "Entire project"
        if path.startswith("./@local/") and path.startswith(self.project_roots):
            return path.split("/", 3)[-1]
        return path.removeprefix("./")


def _block(name: str, text: str) -> str:
    separator = "\n" if "\n" in text or name == "steps" else "  "
    return f"{field_label(name)}{separator}{text}"


def _entries(entries: list[str]) -> str:
    if len(entries) == 1:
        return entries[0]
    return "\n".join(f"  • {entry}" for entry in entries)


def _tradeoffs(positive: list[str], negative: list[str]) -> str:
    return "\n".join(
        [*(f"     + {pro}" for pro in positive), *(f"     - {con}" for con in negative)]
    )


def card(record: RecordContent, local_key: str) -> str:
    """The whole record: the head, the other fields named in words and the tags."""
    scope = scopes_text(record["scopes"], record.get("exclusions"), local_key=local_key)
    lines = [
        f"{noun(record['kind'])}: {record['title']}",
        f"Applies to: {scope}",
        record["statement"],
    ]
    for field in FORM[record["kind"]]:
        value = record.get(field.name)
        if value is None or value == "" or value == [] or field.name in OWN_LINES:
            continue
        if field.name == "related":
            value = [short_id(identity) for identity in record.get("related") or []]
        shown = (
            json.dumps(value, ensure_ascii=False, indent=2)
            if field.name == "properties"
            else value_text(value)
        )
        lines.append(f"{field_label(field.name)}: {shown}")
    if question := record.get("question_id"):
        lines.append(f"Answers the question {short_id(question)}.")
    if areas := record.get("areas"):
        lines.append(f"Tags (for search): {', '.join(areas)}")
    return "\n".join(lines)


def field_label(name: str) -> str:
    return REVIEW_LABELS.get(name, name.replace("_", " ").capitalize())


def value_text(value: object) -> str:
    """Lists by semicolons, objects as `name: value`; a profile property as
    `address: dev-1`."""
    if isinstance(value, list):
        return "; ".join(value_text(item) for item in value)
    if isinstance(value, dict) and set(value) == {"name", "value"}:
        return f"{value['name']}: {value_text(value['value'])}"
    if isinstance(value, dict):
        return ", ".join(f"{name}: {value_text(item)}" for name, item in value.items())
    return str(value)

"""Validate and normalize user-editable fields using the record catalog."""

import difflib
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import cast

from .fields import Field
from .json import json_value
from .kinds import CATALOG
from .kinds import FORM as FORM
from .models import SERVICE_FIELDS, RecordContent
from .scope import STORE_WIDE, display_path
from .time import boundary

KINDS = tuple(CATALOG)


def form_errors(record: Mapping[str, object]) -> list[str]:
    """All form errors of one record, as `<field>: <problem>. Fix: <what to do>.`"""
    kind = record.get("kind")
    if kind is None:
        return [f"kind: required field is missing. Fix: add kind ({_or(KINDS)})."]
    if not isinstance(kind, str) or kind not in FORM:
        return [f'kind: "{kind}" is not allowed. Fix: use {_or(KINDS)}.']
    fields = {name: value for name, value in record.items() if name != "kind"}
    errors = object_errors(fields, FORM[kind], "", kind)
    errors += _validity_errors(record)
    if check := CATALOG[kind].check:
        errors += check(record)
    return errors


def normalized(record: Mapping[str, object]) -> RecordContent:
    """The record in form order, empty values as null. Only for a valid record."""
    kind = str(record["kind"])
    result: dict[str, object] = {"kind": kind}
    for field in FORM[kind]:
        value = record.get(field.name)
        if value == "" or value == []:
            value = None
        result[field.name] = value
    return cast(RecordContent, result)


def editable_card(contents: RecordContent, local_key: str) -> dict[str, object]:
    """Show paths as form inputs so editing a list preserves its other entries."""
    card = dict(normalized(contents))
    for field, paths in (
        ("scopes", contents["scopes"]),
        ("exclusions", contents.get("exclusions")),
    ):
        if paths:
            card[field] = [display_path(path, local_key) for path in paths]
    return card


def object_errors(
    value: Mapping[str, object], fields: tuple[Field, ...], prefix: str, owner: str
) -> list[str]:
    names = [field.name for field in fields]
    errors = []
    unknown = []
    for key in value:
        if key in names:
            continue
        if key in SERVICE_FIELDS:
            errors.append(
                f"{prefix}{key}: set by Memory Point. Fix: remove this field."
            )
            continue
        close = difflib.get_close_matches(key, names, n=1)
        hint = f" or use {close[0]}" if close else ""
        unknown.append(
            f"{prefix}{key}: unknown field for {owner}. Fix: remove it{hint}."
        )
    if unknown:
        unknown[-1] += f" Allowed fields for {owner}: {', '.join(names)}."
        errors.extend(unknown)
    for field in fields:
        errors += _value_errors(field, value.get(field.name), prefix + field.name)
    return errors


def _value_errors(field: Field, value: object, name: str) -> list[str]:
    if value is None or value == "":
        if not field.required:
            return []
        hint = f" ({_or(field.values)})" if field.values else ""
        return [f"{name}: required field is missing. Fix: add {field.name}{hint}."]
    return _CHECKS[field.type](field, value, name)


def text_errors(field: Field, value: object, name: str) -> list[str]:
    """Validate one string, including a single item of a text list."""
    if not isinstance(value, str):
        return [_type_error(field, name, "a string")]
    if len(value) <= field.limit:
        return []
    problem = f"{name}: {len(value)} chars, limit {field.limit}."
    if field.type == "paths" or field.name in ("related", "question_id"):
        return [f"{problem} Fix: use a valid reference within the limit."]
    target = field.limit * 9 // 10
    hint = f"Rewrite concisely. Aim for {target} chars or fewer."
    if field.name == "statement":
        hint += (
            " Preserve essential facts, conditions and exceptions."
            " Move only background to additions. Split independent knowledge"
            " if still too long. Avoid trimming a few characters at a time."
        )
    return [f"{problem} Fix: {hint}"]


def _line(field: Field, value: object, name: str) -> list[str]:
    errors = text_errors(field, value, name)
    if isinstance(value, str) and "\n" in value:
        errors.append(f"{name}: must be one line. Fix: remove the line breaks.")
    return errors


def _boundary(field: Field, value: object, name: str) -> list[str]:
    if isinstance(value, str):
        try:
            boundary(value, end=field.name == "effective_until")
        except (ValueError, OverflowError):
            pass
        else:
            return []
    return [f"{name}: expected YYYY-MM-DD or a timestamp with seconds and UTC offset."]


def _timestamp(field: Field, value: object, name: str) -> list[str]:
    if isinstance(value, str):
        try:
            datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            pass
        else:
            return []
    return [f"{name}: expected a UTC timestamp YYYY-MM-DDTHH:MM:SSZ."]


def _enum(field: Field, value: object, name: str) -> list[str]:
    if value not in field.values:
        return [f'{name}: "{value}" is not allowed. Fix: use {_or(field.values)}.']
    return []


def _texts(field: Field, value: object, name: str) -> list[str]:
    return _string_list(field, value, name, text_errors)


def _paths(field: Field, value: object, name: str) -> list[str]:
    return _string_list(field, value, name, _scope_path)


def _scope_path(field: Field, value: str, name: str) -> list[str]:
    errors = text_errors(field, value, name)
    if _outside_project(value):
        errors.append(
            f'{name}: path "{value}" is outside the project. '
            "Fix: use a path from the project root."
        )
    # Negation would hide where a record does not apply; exclusions say it.
    if value.startswith("!"):
        errors.append(f'{name}: "!" is not allowed. Fix: use exclusions instead.')
    if value != STORE_WIDE and (
        not value.startswith("./")
        or "//" in value
        or "\\" in value
        or ":" in value
        or "/./" in value
    ):
        errors.append(f"{name}: expected a project-qualified file or folder scope.")
    return errors


def _string_list(
    field: Field,
    value: object,
    name: str,
    check: Callable[[Field, str, str], list[str]],
) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return [_type_error(field, name, "a list of strings")]
    errors = _count_errors(field, len(value), name)
    for number, item in enumerate(value, start=1):
        errors += check(field, item, f"{name}[{number}]")
    return errors


def _outside_project(path: str) -> bool:
    """True for an absolute path (POSIX or Windows) or a path climbing out with ..."""
    return (
        PurePosixPath(path).is_absolute()
        or PureWindowsPath(path).is_absolute()
        or ".." in PurePosixPath(path).parts
    )


def _object(field: Field, value: object, name: str) -> list[str]:
    if not isinstance(value, dict):
        return [_type_error(field, name, "an object")]
    return object_errors(value, field.fields, f"{name}.", field.name)


def _author(field: Field, value: object, name: str) -> list[str]:
    if not isinstance(value, dict):
        return [_type_error(field, name, "an object")]
    # A historical author can coexist with a new state_changed.by on the same record.
    fields: tuple[Field, ...]
    if "name" in value:
        fields = (Field("name", "text", required=True), Field("email", "text"))
    else:
        fields = (
            Field("username", "text", required=True),
            Field("git_name", "text"),
            Field("git_email", "text"),
        )
    return object_errors(value, fields, f"{name}.", field.name)


def _objects(field: Field, value: object, name: str) -> list[str]:
    if not isinstance(value, list):
        return [_type_error(field, name, "a list of objects")]
    errors = _count_errors(field, len(value), name)
    for number, item in enumerate(value, start=1):
        errors += _object(field, item, f"{name}[{number}]")
    return errors


def _json_object(field: Field, value: object, name: str) -> list[str]:
    if not isinstance(value, dict):
        return [
            _type_error(field, name, "a JSON object with keys chosen for this entity")
        ]
    try:
        json_value(value, name)
    except ValueError as error:
        return [str(error)]
    return _count_errors(field, len(value), name)


_CHECKS: dict[str, Callable[[Field, object, str], list[str]]] = {
    "text": text_errors,
    "line": _line,
    "boundary": _boundary,
    "timestamp": _timestamp,
    "enum": _enum,
    "texts": _texts,
    "paths": _paths,
    "object": _object,
    "author": _author,
    "objects": _objects,
    "json_object": _json_object,
}


def _validity_errors(record: Mapping[str, object]) -> list[str]:
    """Rules that span several fields."""
    errors = []
    start, end = record.get("effective_from"), record.get("effective_until")
    if isinstance(start, str) and isinstance(end, str) and start and end:
        try:
            ordered = boundary(start) < boundary(end, end=True)
        except (ValueError, OverflowError):
            pass  # Individual field errors already identify invalid bounds.
        else:
            if not ordered:
                errors.append("effective_from: must precede the end of validity.")
    return errors


def _count_errors(field: Field, count: int, name: str) -> list[str]:
    if count < field.min_items:
        return [f"{name}: at least {field.min_items} needed. Fix: add {field.name}."]
    if field.max_items is not None and count > field.max_items:
        return [
            f"{name}: {count} items, limit {field.max_items}. "
            f"Fix: keep {field.max_items} or fewer."
        ]
    return []


def _type_error(field: Field, name: str, expected: str) -> str:
    return f"{name}: must be {expected}. Fix: send {field.name} as {expected}."


def _or(values: tuple[str, ...]) -> str:
    return ", ".join(values[:-1]) + " or " + values[-1]

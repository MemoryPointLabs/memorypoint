"""Recognize known secret formats in knowledge and supporting evidence."""

import re
from collections.abc import Iterator, Mapping

# Known formats only: hashes, ids and random strings are not secrets.
SECRET_PATTERNS = (
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\bghp_[A-Za-z0-9]{36}\b|\bgithub_pat_\w{22,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("password or token", re.compile(r"(?i)\b(password|secret|token)\s*[=:]\s*\S")),
)


def secrets_in(record: Mapping[str, object]) -> list[str]:
    """Form errors for fields that hold a secret."""
    errors = []
    for name, text in _strings(record, ""):
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(
                    f"{name}: looks like a secret ({kind}). "
                    "Fix: remove it and write where to get access instead."
                )
                break
    return errors


def _strings(value: object, name: str) -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield name, value
    if isinstance(value, dict):
        for key, item in value.items():
            if name:
                yield from _strings(item, f"{name}.{key}")
            else:
                yield from _strings(item, key)
    if isinstance(value, list):
        for number, item in enumerate(value, start=1):
            yield from _strings(item, f"{name}[{number}]")

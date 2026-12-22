"""Links and open questions across the visible records."""

from collections.abc import Iterable, Mapping
from typing import Literal, TypeGuard, get_args

from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.records.kinds.common import MAX_RELATED
from memorypoint.domain.records.models import Record, RecordContent

from .lifecycle import Lifecycle


def open_questions(lifecycle: Lifecycle) -> dict[str, list[str]]:
    """For each record, the open questions linked to it by related, either way:
    a doubt about it that the user has not resolved yet."""
    records = lifecycle.records
    questions = set()
    for record in records:
        if record["kind"] != "question" or record["id"] not in lifecycle.in_effect:
            continue
        questions.add(record["id"])
    found: dict[str, set[str]] = {}
    for record in records:
        for other in record.get("related") or []:
            if record["id"] in questions:
                found.setdefault(other, set()).add(record["id"])
            if other in questions:
                found.setdefault(record["id"], set()).add(other)
    return {record_id: sorted(ids) for record_id, ids in found.items()}


def broken_links(checked: Iterable[Record], everything: Iterable[Record]) -> list[str]:
    """Links of active `checked` records to records not in `everything`."""
    known = {record["id"] for record in everything}
    problems = []
    for record in checked:
        for other in [*(record.get("replaces") or []), record.get("replaced_by")]:
            if other and other not in known:
                problems.append(
                    f"{record['id']} has a missing version {other}. "
                    "Fix: restore the missing record from your backup or Git."
                )
        if record.get("state") != "active":
            continue
        links = [("question_id", record.get("question_id"))]
        links += [("related", other) for other in record.get("related") or []]
        for field, other in links:
            if other is None or other in known:
                continue
            problems.append(
                f"{record['id']} links to {other}, which does not exist. Fix: "
                "restore that record, or remove the link with edit_record replace "
                f'and clear: ["{field}"].'
            )
    return problems


def link_problems(record: RecordContent, every: dict[str, Record]) -> list[str]:
    problems = []
    question = record.get("question_id")
    if question and (question not in every or every[question]["kind"] != "question"):
        problems.append(
            f'question_id: "{question}" is not a question. '
            "Fix: use the id of a question from search_records."
        )
    for number, other in enumerate(record.get("related") or [], start=1):
        if other not in every:
            problems.append(
                f'related[{number}]: record "{other}" does not exist. '
                "Fix: use an existing id."
            )
    return problems


LinkAction = Literal["close", "link", "not_conflict"]


def is_link_action(action: str) -> TypeGuard[LinkAction]:
    return action in get_args(LinkAction)


def checked_reference(
    target: Record,
    action: LinkAction,
    other: JSONValue,
    records: Mapping[str, Record],
) -> str:
    """Resolve a metadata edit against the versions visible in the same store."""
    if action == "close":
        if target["kind"] != "question":
            raise ValueError(f"close: {target['id']} is not a question.\n")
        if not isinstance(other, str) or other not in records:
            raise ValueError(f"close.answer_id: {other!r} is not an existing record.\n")
        return other
    if not isinstance(other, str) or other not in records or other == target["id"]:
        raise ValueError(f"{action}.other_id: expected another existing record.\n")
    if action == "link":
        links = target.get("related") or []
        if other in links or len(links) >= MAX_RELATED:
            raise ValueError(
                f"link: {target['id']} already links to {other} "
                f"or has {MAX_RELATED} links.\n"
            )
    return other

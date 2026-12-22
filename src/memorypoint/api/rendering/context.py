"""The context an agent gets: the start context and the answer by paths."""

from collections import Counter
from collections.abc import Iterable

from memorypoint.api.rendering.scope import scopes_text
from memorypoint.api.rendering.warnings import warning_texts
from memorypoint.application.context.models import (
    FULL_IN_CORE,
    ContextEntry,
    ContextResult,
    PathSelection,
    StartSelection,
)
from memorypoint.domain.knowledge.warnings import RecordWarning
from memorypoint.domain.records.ids import short_id
from memorypoint.domain.records.models import Record
from memorypoint.domain.records.topics import topics

from .archive_status import overview_text

TOPIC_CHARS = 500
HEADINGS = (
    ("RULES", ("rule",)),
    ("RISKS", ("risk",)),
    ("QUESTIONS", ("question",)),
    ("ADR & DECISIONS", ("adr", "decision")),
    ("RECOMMENDATIONS", ("recommendation",)),
    ("PROCEDURES", ("procedure",)),
    ("FACTS & PROFILES", ("fact", "profile")),
)
NOUNS = {
    "rule": "rule",
    "risk": "risk",
    "question": "question",
    "adr": "ADR",
    "decision": "decision",
    "recommendation": "recommendation",
    "procedure": "procedure",
    "fact": "fact",
    "profile": "profile",
}
KIND_ORDER = tuple(kind for _, kinds in HEADINGS for kind in kinds)
# How the scope "project" is shown: the project root, never a word to guess.
PROJECT_SCOPE = "./ (the whole project)"

START = "Memory Point context for the project"
PRECEDENCE = (
    'Deeper scope overrides broader. Read IDs via get_record(ids=["<id>"]). '
    "After user corrections or completed approved changes, read outdated records "
    "and propose edit_record for MCP confirmation before finishing. "
    "Clarify uncertain changes or code discrepancies first."
)
NO_RECORDS = "No records yet."
PATH_CONTEXT_GUIDANCE = (
    "Reuse current context. Before editing or creating files, call get_context "
    "only for paths lacking current context."
)
FOLDER_RECORDS = (
    "Records for folders and files: {counts}. "
    f"{PATH_CONTEXT_GUIDANCE} Topic or entity lookup, including resource, "
    "server, service, environment and database profiles: search_records."
)
# A folder's path gives what applies to the folder, never what lies inside it.
NOT_INSIDE = (
    "A folder gets only the records that apply to the folder itself, not those of "
    "the files inside it: ask for the paths you will change. To find records about "
    "a topic or a file anywhere in the project, use search_records with words, "
    'such as "epg" or the folder path.'
)


def context_text(selection: ContextResult) -> str:
    """Render the selected groups without repeating scope or counting decisions."""
    return "\n".join(
        _start(group) if isinstance(group, StartSelection) else _paths(group)
        for group in selection.groups
    )


def _start(ctx: StartSelection) -> str:
    core, folders, indexed_elsewhere = ctx.core, ctx.folders, ctx.shared
    blocks = []
    if not core and not folders and not indexed_elsewhere:
        blocks.append([NO_RECORDS])
    if indexed_elsewhere:
        blocks.append(
            [
                "Search shared knowledge with search_records: "
                f"{_counts(indexed_elsewhere)}."
            ]
        )
    if core:
        blocks.append([f"Scope: {PROJECT_SCOPE}", *_core_lines(core)])
    if folders:
        blocks.append([FOLDER_RECORDS.format(counts=_counts(folders))])
    if folders or indexed_elsewhere:
        blocks.append(_topic_index([*folders, *indexed_elsewhere]))
    blocks.append(_problems(ctx))
    header = [START, "Stores: " + (", ".join(ctx.counts) or "none")]
    if ctx.archive:
        header.append(overview_text(ctx.archive))
    header.append(PRECEDENCE)
    return _join(header, blocks)


def _topic_index(hidden: list[ContextEntry]) -> list[str]:
    """Summarize only the records that were not already individually listed."""
    counts: Counter[str] = Counter()
    labels: dict[str, str] = {}
    untagged = 0
    for item in hidden:
        tagged = topics(item.record)
        if not tagged:
            untagged += 1
        for key, label in tagged.items():
            labels.setdefault(key, label)
            counts[key] += 1
    lines = []
    if counts:
        names = sorted(counts, key=lambda key: (-counts[key], key))
        listed: list[str] = []
        for key in names:
            name = labels[key]
            entry = f"{name} ({counts[key]})" if counts[key] > 1 else name
            if len(", ".join([*listed, entry])) > TOPIC_CHARS:
                break
            listed.append(entry)
        if len(listed) < len(names):
            while True:
                suffix = f"… {len(names) - len(listed)} more topics"
                if len(", ".join([*listed, suffix])) <= TOPIC_CHARS:
                    listed.append(suffix)
                    break
                listed.pop()
        lines.append("Knowledge topics: " + ", ".join(listed))
    if untagged:
        lines.append(f"Records without topic labels: {untagged}.")
    return lines


def _paths(ctx: PathSelection) -> str:
    found, paths = ctx.entries, ctx.paths
    listed = ", ".join(paths)
    header = [
        f"Memory Point records for {listed}",
        "Project-wide records are in the start context; if it is missing, call "
        f"get_context() without paths. {PRECEDENCE}",
    ]
    if not found:
        empty = f"No records apply to {listed} beyond those for the whole project."
        return _join(header, [[empty + _folder_note(paths)], _problems(ctx)])
    lines = []
    for heading, kinds in HEADINGS:
        members = _ordered([item for item in found if item.record["kind"] in kinds])
        if members:
            lines.append(heading)
            lines += [scoped_line(item.record, item.marks) for item in members]
    return _join(header, [lines, _problems(ctx)])


def _folder_note(paths: list[str]) -> str:
    """For an empty answer: why a requested folder got nothing although files
    inside it may have records. A file needs no such note."""
    if any(path.endswith("/") for path in paths):
        return f" {NOT_INSIDE}"
    return ""


def scoped_line(record: Record, marks: list[RecordWarning]) -> str:
    """The record line and where it applies."""
    where = scopes_text(record["scopes"], record.get("exclusions"))
    return f"{record_line(record, marks)} Applies to: {where}"


def _problems(ctx: StartSelection | PathSelection) -> list[str]:
    return [f"Tell the user: {problem}" for problem in ctx.problems]


def _core_lines(items: list[ContextEntry]) -> list[str]:
    lines: list[str] = []
    indexed = False
    for heading, kinds in HEADINGS:
        members = _ordered([item for item in items if item.record["kind"] in kinds])
        if not members:
            continue
        full = kinds[0] in FULL_IN_CORE
        if not full and not indexed:
            lines.append(
                "INDEX (titles only; get_record for details, search_records for topics)"
            )
            indexed = True
        lines.append(heading)
        scopes: dict[str, list[ContextEntry]] = {}
        for item in members:
            where = scopes_text(item.record["scopes"], None)
            scopes.setdefault(where, []).append(item)
        for where, scoped in scopes.items():
            lines.append(f"Applies to: {where}")
            for item in scoped:
                if full:
                    lines.append(record_line(item.record, item.marks))
                else:
                    lines.append(title_line(item.record, item.marks))
    return lines


def title_line(record: Record, marks: list[RecordWarning]) -> str:
    """A navigation entry carries the same warnings as the knowledge itself."""
    return " ".join(
        [f"[{short_id(record['id'])}]", record["title"], *warning_texts(marks)]
    )


def _ordered(items: list[ContextEntry]) -> list[ContextEntry]:
    """Marked records first, then newest first."""
    items = sorted(items, key=lambda item: item.record["created_at"], reverse=True)
    return sorted(items, key=lambda item: not item.marks)


def record_line(record: Record, marks: list[RecordWarning]) -> str:
    """`[id]`, the essence and what the agent needs to act."""
    return " ".join(
        [f"[{short_id(record['id'])}]", record_summary(record), *warning_texts(marks)]
    )


def record_summary(record: Record) -> str:
    """Keep the actionable text with its prohibitions and conditions."""
    kind = record["kind"]
    identity = short_id(record["id"])
    parts: list[str] = []
    if kind == "procedure":
        parts.append(_sentence(record["title"]))
        if trigger := record.get("trigger"):
            parts.append(f"Run when: {_sentence(trigger)}")
        parts.append(f'Steps and conditions: get_record(ids=["{identity}"]).')
    elif kind == "profile":
        parts.append(
            f"{record['entity_type']} {record['entity_name']}. "
            f'Parameters and restrictions: get_record(ids=["{identity}"]).'
        )
    elif kind == "rule" and record["type"] == "forbidden":
        # The statement names the forbidden action; the line must say it is one.
        parts.append(f"Forbidden: {_sentence(record['statement'])}")
    else:
        parts.append(_sentence(record["statement"]))
    if kind == "rule" and (when := record.get("when")):
        parts.append(f"When: {_sentence(when)}")
    if kind == "risk" and (mitigation := record.get("mitigation")):
        parts.append(f"Mitigation: {_sentence(mitigation)}")
    if kind == "question" and (until_answered := record.get("until_answered")):
        parts.append(f"Until answered: {_sentence(until_answered)}")
    return " ".join(parts)


def _counts(items: list[ContextEntry]) -> str:
    """`3 rules, 1 decision`, in the order of the headings."""
    counts = Counter(item.record["kind"] for item in items)
    return ", ".join(_count(kind, counts[kind]) for kind in KIND_ORDER if counts[kind])


def _count(kind: str, count: int) -> str:
    noun = NOUNS[kind]
    if count != 1:
        noun += "s"
    return f"{count} {noun}"


def _sentence(text: str) -> str:
    text = text.strip()
    if text.endswith((".", "!", "?")):
        return text
    return text + "."


def _join(header: list[str], blocks: Iterable[list[str]]) -> str:
    parts = ["\n".join(header)]
    parts += ["\n".join(block) for block in blocks if block]
    return "\n\n".join(parts) + "\n"

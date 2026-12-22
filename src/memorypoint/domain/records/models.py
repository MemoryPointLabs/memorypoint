"""Validated record shapes. The kind catalog owns all kind-specific fields."""

from typing import Literal, NotRequired, TypeGuard, get_args

from pydantic import ConfigDict, with_config
from typing_extensions import TypedDict

from .fields import Field
from .json import JSONValue

# The states of a record; "closed" is computed for questions.
StoredState = Literal["active", "outdated", "replaced"]
STATES = (*get_args(StoredState), "closed")
Confirmation = Literal["agent", "elicitation"]
CONFIRMATIONS = dict.fromkeys(get_args(Confirmation), "")
FORMAT_VERSION = 4

# An omitted optional value can also arrive as an empty string. Preserve
# the original representation for existing files and their fingerprints.
Empty = Literal[""] | None


# The id precedes knowledge in a file. The format version has its own integer check.
SERVICE_SCHEMA = (
    Field("id", "text", required=True),
    Field("author", "author", required=True),
    Field("producer", "text"),
    Field("confirmation", "enum", required=True, choices=CONFIRMATIONS),
    Field("created_at", "timestamp", required=True),
    Field(
        "state",
        "enum",
        required=True,
        choices=dict.fromkeys(("active", "replaced", "outdated"), ""),
    ),
    Field("replaced_by", "text"),
    Field("replaces", "texts"),
    Field("answered_by", "text"),
    Field(
        "marks",
        "object",
        fields=(
            Field("checked", "timestamp"),
            Field("not_conflict", "texts"),
            Field("related_review", "json_object"),
        ),
    ),
    Field(
        "state_changed",
        "object",
        fields=(
            Field("by", "author", required=True),
            Field("provenance", "json_object"),
            Field("at", "timestamp", required=True),
            Field(
                "confirmation",
                "enum",
                required=True,
                choices=CONFIRMATIONS,
            ),
        ),
    ),
    Field(
        "metadata_history",
        "objects",
        fields=(
            Field("at", "timestamp", required=True),
            Field("before", "json_object", required=True, min_items=1),
        ),
    ),
    Field("provenance", "json_object"),
    Field("knowledge_hash", "text", required=True),
)
SERVICE_ORDER = tuple(f.name for f in SERVICE_SCHEMA if f.name != "id") + (
    "format_version",
)
SERVICE_FIELDS = frozenset({"id", *SERVICE_ORDER})
# Fields of records saved by earlier versions: kept as they are, never read.
LEGACY_FIELDS = ("source",)


# Preserve kind-specific and legacy keys when a record crosses a Pydantic
# boundary. The catalog checks their names and values before construction.
@with_config(ConfigDict(strict=True, extra="allow"))
class RecordContent(TypedDict):
    kind: str
    title: str
    statement: str
    scopes: list[str]
    exclusions: NotRequired[list[str] | Empty]
    areas: NotRequired[list[str] | Empty]
    additions: NotRequired[str | None]
    related: NotRequired[list[str] | Empty]
    question_id: NotRequired[str | None]
    effective_from: NotRequired[str | None]
    effective_until: NotRequired[str | None]

    # Typed access to fields used outside the catalog. Their presence and
    # constraints depend on the selected kind and are checked by form_errors.
    entity_type: NotRequired[str]
    entity_name: NotRequired[str]
    properties: NotRequired[JSONValue]
    key: NotRequired[str | None]
    value: NotRequired[str | None]
    known_how: NotRequired[str]
    observed_at: NotRequired[str | None]
    steps: NotRequired[list[str]]
    trigger: NotRequired[str | None]
    type: NotRequired[str]
    when: NotRequired[str | None]
    mitigation: NotRequired[str | None]
    until_answered: NotRequired[str | None]


class StateChange(TypedDict):
    by: dict[str, str | None]
    at: str
    confirmation: Confirmation
    provenance: NotRequired[dict[str, JSONValue]]


class HistoryEvent(TypedDict):
    at: str
    before: dict[str, JSONValue]


class Marks(TypedDict, total=False):
    checked: str | None
    not_conflict: list[str] | Empty
    related_review: dict[str, JSONValue] | Empty


class RecordMetadata(TypedDict):
    id: str
    author: dict[str, str | None]
    producer: NotRequired[str | None]
    confirmation: Confirmation
    created_at: str
    state: StoredState
    replaced_by: NotRequired[str | None]
    replaces: NotRequired[list[str] | Empty]
    answered_by: NotRequired[str | None]
    marks: NotRequired[Marks | Empty]
    state_changed: NotRequired[StateChange | Empty]
    metadata_history: NotRequired[list[HistoryEvent] | Empty]
    provenance: NotRequired[dict[str, JSONValue]]
    knowledge_hash: str
    format_version: NotRequired[int]


@with_config(ConfigDict(strict=True, extra="allow"))
class Record(RecordContent, RecordMetadata):
    """A complete version, including the service data used for history."""


def is_saved(record: RecordContent) -> TypeGuard[Record]:
    """Of validated drafts and versions, only versions carry an ID."""
    return "id" in record

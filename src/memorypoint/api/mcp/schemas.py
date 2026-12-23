"""Public tool schemas and behavioral annotations."""

from typing import Any

import mcp_types as types

from memorypoint import application
from memorypoint.application.context.models import MAX_PATHS
from memorypoint.application.records.models import MAX_RECORDS
from memorypoint.application.search.models import MAX_QUERY_CHARS, SEARCH_KINDS
from memorypoint.domain.records.form import KINDS
from memorypoint.domain.records.kinds import FORM
from memorypoint.domain.records.models import STATES

TEXTS = {"type": "array", "items": {"type": "string"}}

# Common fields plus the fact-specific source. Other fields stay open for
# kind-specific forms and the server's full diagnostic on the final record.
_FIELDS = {field.name: field for field in FORM["fact"]}
_STATEMENT = {"type": "string", "maxLength": _FIELDS["statement"].limit}
_REVIEW = {
    "type": "object",
    "properties": {
        "keep": TEXTS,
        "replace": TEXTS,
        "edit": {"type": "object", "additionalProperties": {"type": "object"}},
        "hold": {"type": "object", "additionalProperties": {"type": "string"}},
        "add": {"type": "array", "items": {"type": "object"}},
        "entities": TEXTS,
    },
    "additionalProperties": False,
}
SCHEMAS: dict[str, dict[str, Any]] = {
    "get_context": {
        "properties": {
            "paths": {
                **TEXTS,
                "description": (
                    f"Up to {MAX_PATHS} project-relative paths. End folders with /. "
                    "Omit or [] for start context."
                ),
            }
        }
    },
    "get_record": {
        "properties": {
            "ids": {
                **TEXTS,
                "minItems": 1,
                "maxItems": MAX_RECORDS,
                "description": (
                    f"Required list of 1–{MAX_RECORDS} record or archive ids "
                    "from context or search results."
                ),
            },
            "details": {
                "type": "boolean",
                "description": (
                    "Include author, timestamps, confirmation, client and lifecycle "
                    "metadata. Defaults to false; cannot be true with fields."
                ),
            },
            "history": {
                "type": "boolean",
                "description": (
                    "Show earlier and later versions. Read a version by ID for "
                    "details. Past versions are not current instructions."
                ),
            },
            "as_of": {
                "type": "string",
                "description": "Effective version at YYYY-MM-DDTHH:MM:SSZ or offset.",
            },
            "known_at": {
                "type": "string",
                "description": "Registration cutoff with as_of. Defaults to now.",
            },
            "fields": {
                **TEXTS,
                "minItems": 1,
                "description": (
                    'RFC 6901 JSON Pointers, e.g. ["/statement", "/title"] or '
                    '["/properties/memory/bytes"]. Array indexes start at 0. Escape ~ '
                    "as ~0 and / as ~1 in keys. Missing paths are errors. Do not "
                    "combine with details/history. Omit for full records."
                ),
            },
        },
        "required": ["ids"],
    },
    "search_records": {
        "properties": {
            "query": {
                "type": "string",
                "maxLength": MAX_QUERY_CHARS,
                "description": (
                    f"Topic, question, entity or alias, up to {MAX_QUERY_CHARS} "
                    "characters. Omit or leave empty "
                    "to list the newest entries within the selected filters."
                ),
            },
            "kinds": {
                "type": "array",
                "items": {"enum": list(SEARCH_KINDS)},
                "description": (
                    "Omit or [] for both. ['archive'] restricts to source files."
                ),
            },
            "archive_offset": {
                "type": "integer",
                "minimum": 0,
                "description": "Number of ranked archive excerpts to skip.",
            },
            "states": {
                "type": "array",
                "items": {"enum": list(STATES)},
                "description": (
                    "Record states only. Omit or pass [] for active. "
                    "Active results may include future or expired knowledge with "
                    "warnings. Use replaced, outdated or closed when needed."
                ),
            },
        }
    },
    "get_record_form": {
        "properties": {
            "kinds": {
                "type": "array",
                "items": {"enum": list(KINDS)},
                "description": (
                    "Required non-empty list of record kinds whose forms are needed."
                ),
            }
        },
        "required": ["kinds"],
    },
    "save_record": {
        "properties": {
            "record": {
                "type": "object",
                "description": (
                    "Include kind-specific fields from get_record_form. "
                    "Put related changes in record.review."
                ),
                "required": ["kind", "title", "statement", "scopes"],
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "title": {"type": "string", "maxLength": _FIELDS["title"].limit},
                    "statement": _STATEMENT,
                    "review": _REVIEW,
                    "scopes": {
                        **TEXTS,
                        "minItems": _FIELDS["scopes"].min_items,
                        "maxItems": _FIELDS["scopes"].max_items,
                    },
                    "known_how": {
                        "type": "string",
                        "enum": list(_FIELDS["known_how"].values),
                        "description": (
                            "Required for fact only. verified needs observed_at."
                        ),
                    },
                    "areas": {**TEXTS, "maxItems": _FIELDS["areas"].max_items},
                },
            }
        },
        "required": ["record"],
    },
    "edit_record": {
        "properties": {
            "edit": {
                "type": "object",
                "required": ["action"],
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": list(application.EDIT_ACTIONS),
                    },
                    "id": {"type": "string"},
                    "statement": _STATEMENT,
                    "review": _REVIEW,
                },
                "description": (
                    "Use id except for merges (ids, at least two) and rename_area. "
                    "replace: put changed fields directly in edit and related "
                    "changes in edit.review. List fields "
                    "to remove in clear. For exact edits use patches: "
                    '[{"field":"statement","old":"unique fragment","new":"new text"}] '
                    'or [{"step":2,"op":"before","text":"new step"}] '
                    "(original 1-based steps, before/after/replace/remove). "
                    f"Final statement ≤{_FIELDS['statement'].limit} chars. "
                    "delete retires, restore reactivates, confirm requests review. "
                    "close a question with answer_id. link or not_conflict needs "
                    "other_id. rename_area changes area to new_area store-wide."
                ),
            }
        },
        "required": ["edit"],
    },
}
for tool in (
    "save_record",
    "edit_record",
    "get_record_form",
    "search_records",
    "get_record",
):
    SCHEMAS[tool]["properties"]["store"] = {
        "type": "string",
        "description": "Store name",
    }
for schema in SCHEMAS.values():
    schema["properties"]["cwd"] = {
        "type": "string",
        "description": (
            "Omit for the current project. Both '.' and './' use the connection's "
            "starting directory. For another project use its existing absolute "
            "directory. Never guess a path."
        ),
    }
READ_ONLY = types.ToolAnnotations(read_only_hint=True, open_world_hint=False)
# Promises of Memory Point: a repeated call changes nothing more.
CHANGES = types.ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)
ANNOTATIONS = {
    "get_context": READ_ONLY,
    "get_record": READ_ONLY,
    "search_records": READ_ONLY,
    "get_record_form": READ_ONLY,
    "save_record": CHANGES,
    "edit_record": CHANGES,
}

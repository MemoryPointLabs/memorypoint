# Memory Point reference

What Memory Point stores, which tools it offers and what the agent receives. For
installation and everyday use see the [README](../README.md); for the code see
[ARCHITECTURE](ARCHITECTURE.md).

## 1. Records

Each record version lives in its own JSON file. The agent proposes the content.
Memory Point supplies service metadata. The user can approve related changes
in the same store together.

### 1.1. Fields of every record

| Field | Value |
|---|---|
| `kind` | `rule`, `recommendation`, `decision`, `adr`, `fact`, `risk`, `procedure`, `question`, `profile` |
| `title` | one line, up to 120 characters: the knowledge in a few words, with its key value (indexes show only the title) |
| `statement` | one requirement or piece of confirmed knowledge, including essential conditions and exceptions, up to 2,000 characters |
| `scopes` | 1–32: `.` (the current project), `./` (the whole store), a folder (`app/`, everything inside it), a file (`app/pay.py`) or a `.gitignore`-style pattern (`**/docs/`, `**/*_test.py`) |
| `exclusions` | 0–32 paths or patterns where the record does not apply |
| `areas` | 0–5 topic tags; they help search and never change where a record applies |
| `additions` | supporting context and examples, up to 20,000 characters. Search can show a matching excerpt |
| `effective_from`, `effective_until` | inclusive start and exclusive timestamp end, or local calendar dates with an inclusive final day |
| `question_id` | the open question this record answers; the question counts as closed while the answer is in effect |
| `related` | 0–10 ids of related records |

Unless a field states another limit, each text value or list item holds up to 1,000 characters. Open profile JSON values are exempt. Concrete paths in the current project must exist when saved. Patterns and paths in another project can be declared before that project is downloaded. Records store portable project-qualified paths. The store-wide scope is written as the literal `./`.

**Shared stores.** Upgrade all readers before saving statements longer than
1,000 characters. Older versions validate stored records against their original
limit and may reject further writes to a store containing a longer statement.
Existing records require no conversion.

### 1.2. Fields of each kind

| Kind | Required | Optional |
|---|---|---|
| `rule` | `type`: `required` or `forbidden` | `when`, `why`, `how_to_verify` |
| `recommendation` | — | `when`, `why`, `when_to_deviate` |
| `decision` | — | `decided_by` |
| `adr` | `context`, `decision_drivers` (1+), `chosen_option`, `rationale`, `consequences` (`positive` 1+, `negative` 1+); `options` (2+, each `name`, `pros` 1+, `cons` 1+) or `no_alternatives_because` | `decided_by` |
| `fact` | `known_how`: `verified`, `user-stated`, `source-stated`, `agent-inferred` or `assumption`; `observed_at` date or zoned timestamp when `verified` | `observed_at`, `key`, `value` |
| `risk` | — | `likelihood`, `impact` (low, medium or high), `mitigation` |
| `procedure` | `steps` (1–50, up to 500 characters each) | `trigger`, `expected_result`, `preconditions`, `abort_when`, `must_not`, `rollback` |
| `question` | — | `until_answered`, `resolution_criteria`, `ask` |
| `profile` | `entity_type` in lower case (`person`, `server`, `environment`, `service`, `site` or your own), `entity_name`, `properties` (a non-empty JSON object; the agent chooses keys and nesting) | — |

`get_record_form` lists common fields once, then the fields and example for
each requested kind. An asterisk marks required fields. Brackets denote arrays,
with counts for the array and character limits per element. Request missing
kinds together and reuse their forms for the same store. Follow its language
setting. Include known details without inventing missing
estimates or interim instructions. An open question grants no permission.
Ask when progress depends on its answer. A choice can be a `decision` even
when it affects architecture. Reserve `adr` for a documented rationale with
the required supporting fields. Separate independently useful knowledge.
If a decision simply states an obligation, a single rule suffices.

Classify each point independently. One meeting can report higher load
(`fact`), approve a database change (`decision`) and require new modules
to use that database (`rule`). The fact's `source-stated` label describes
how it is known. A requested review can also propose explicit agreements
for confirmation. A suggestion alone does not establish approval.

When a change takes effect, update the `statement` and any applicable
`when` or effective dates. Keep exceptions that still apply. Leave pending
activation conditional until the team confirms it.

Reuse relevant topic labels in `areas`. Choose the smallest scope that covers
every use of the knowledge. A shared test environment used throughout one
project belongs to `.` even if you discovered it while editing a single file.
A measurement specific to one worker belongs to that worker. A label helps
find records regardless of which files are open. It has no authority to extend
a rule to other files.

### Profile values and field selection

`properties` is an open JSON object. Memory Point defines no CPU, RAM, server or
service schema: the agent chooses keys and nesting for the entity. JSON values
retain their types; non-finite numbers are rejected. Put measurable values and
their dates or caveats in separate keys, without encoding JSON inside strings.

A profile describes one identifiable person, organization or resource.
Use it for stable identity, confirmed aliases, current properties and
restrictions. Keep independent events as dated facts linked by `related`.
A shared name alone does not establish identity. Search for the entity before
creating a profile. To extend an existing entity, read its current record
with `get_record`, then propose `edit_record`. A supplied `properties` object
replaces the whole object, so preserve unchanged properties. Include the
entity name or alias in the title because the start index shows titles only.
Store access instructions, never passwords or tokens.

The form's server example includes the address, environment, SSH alias, CPU,
memory and a restriction. A database connection can use `entity_type: service`:

```json
{
  "kind": "profile",
  "title": "Staging database connection orders-stage",
  "statement": "The orders-stage connection accesses the staging orders database.",
  "entity_type": "service",
  "entity_name": "orders-stage",
  "properties": {
    "engine": "PostgreSQL",
    "environment": "stage",
    "database": "orders",
    "access": {
      "method": "IDE data source",
      "name": "orders-stage"
    },
    "restrictions": ["Read-only queries."]
  },
  "scopes": ["./"]
}
```

These keys and values are illustrative, not a required database schema. Recording
this knowledge does not establish a connection or authorize infrastructure work.
Profiles can also describe people, resources, environments, other services and
sites; custom lower-case entity types remain allowed.

Measurements retain JSON number types, for example:

```json
{"properties": {"cpu": {"cores": 48, "threads": 96}, "memory": {"bytes": 134721630208}}}
```

Optional `get_record.fields` is a non-empty list of RFC 6901 JSON Pointers:

```json
{"ids": ["<profile-id>"], "fields": ["/properties/cpu", "/properties/memory/bytes"]}
```

The result has `records: [{id, fields: {"/requested/path": <JSON value>}, warnings}]` and
`problems`, in both MCP structured content and JSON text. Numbers, false, zero
and null are retained. Array indexes start at 0; keys escape `~` as `~0` and `/`
as `~1`. A missing path is an error. Do not combine fields with details/history;
omit fields to read the usual full record.
`warnings` is a list of strings about trust, lifecycle and effective dates,
present even when those fields were not requested; an empty list means no such
warnings. Full records and history retain these warnings too.

### 1.3. Service fields

Memory Point sets `id`, `author`,
`producer` (the client's name), `confirmation` (`agent` for automatic acceptance,
`elicitation` for a direct answer in either interface), `created_at`, `state`, `replaced_by`,
`replaces`, `answered_by`, `marks`, `state_changed` (who, when, how),
optional `provenance` for archive-derived knowledge, `knowledge_hash` (the fingerprint of the knowledge) and `format_version`.

**Authorship.** Each new version records its creator in `author`. An in-place
change records the caller in `state_changed.by` and preserves the creator.
Both use the same fields.

| Field | Source | When stored |
|---|---|---|
| `username` | OS account running Memory Point | Always |
| `git_name` | Effective Git `user.name` in the request's working tree | When set, outside `default` |
| `git_email` | Effective Git `user.email` in the same working tree | When set, outside `default` |

Two projects writing to the same store can supply different Git identities.
The store's own checkout has no role in that choice. In `default` or outside
a Git working tree the result is just `{"username":"alex"}`. Git settings
describe local attribution and do not verify a GitHub account.
Older `name` and `email` fields remain readable without migration.
History shows the Git name when available, otherwise the OS username or the
original name on an older record.

**Id:** `<kind>-<first words of the title>-<4 random characters>`, for example
`rule-run-tests-with-make-1a2b`; a title with no Latin letters or digits gives
`<kind>-<6 random characters>`.

**States** in the file: `active`; `replaced` (a newer version exists); `outdated`
(deleted — not delivered, the file stays). A question is **closed** while an
record in effect answers it — through that record's `question_id` or the question's
`answered_by` (`edit_record close`); if the answer stops being in effect, the
question is open again. Future and expired answers do not close it.

**Effective time and registration time.** Each approved version has its own
ID, complete contents, UTC registration timestamp and predecessor links.
A replacement starts at registration unless the proposal specifies a different
start or revises a still-scheduled version. To correct the past, give the actual
start explicitly. A later edit does not inherit a start that has already passed.

Use seconds and a zone, e.g. `2026-02-03T09:00:00Z` or
`2026-02-03T12:00:00+03:00`. The start is inclusive and an end timestamp is
exclusive. Calendar dates use local midnight. An end date includes that entire
day. Legacy files retain their original precision.

A scheduled replacement leaves its predecessor current until the first
successor takes effect, subject to the predecessor's own expiry. Future
knowledge carries an explicit warning. A deletion does not reactivate an
earlier version. Restoration follows the configured edit policy.

**Historical reads.** Suppose a morning decision changed again at 14:00
and the new terms were registered at 15:20. To reconstruct the information
available at 14:30, send the following arguments to `get_record`.

```json
{
  "ids": ["team~<version>"],
  "as_of": "2026-02-03T14:30:00Z",
  "known_at": "2026-02-03T14:30:00Z"
}
```

Omitting `known_at` uses current information about the same moment and
returns the correction. Omitting both times reads the exact version named
by each ID. A read before a merge can return multiple predecessors. A request
with no applicable version reports the missing interval. Timestamps resolve
to seconds. Read by exact ID to distinguish registrations within one second.
Service edits record prior metadata going forward. Old files cannot recover
metadata overwritten before this history was available.

### 1.4. Where a record applies

A record applies to a path when the path is in one of its scopes and in none of
its exclusions: a folder scope covers everything inside it, a file scope that
file, a pattern follows `.gitignore` rules. For a path the agent gets the records
that apply to it — those of the file and of every folder above it; a deeper scope
overrides a broader one. A record of a file does not apply to its folder.

### 1.5. Repeats and conflicts

Within one store, a **repeat** is a record with the same essence, the same scopes and exclusions and
overlapping periods in effect, whatever the kind; case, spaces and a final dot do
not matter. A repeat is not saved: either `already recorded`, or the agent is asked
to merge both into one version through `edit_record replace`, keeping the stronger
kind: rule, ADR, decision, recommendation, procedure, fact, risk, question. A
profile repeats one with the same type and name.

A **conflict mark** is put mechanically: two facts currently in effect with one `key` and
different values, or two profiles of one entity with different values of a
property, sharing a scope; or two versions replacing the same record. Memory Point
asks the user to resolve it (`not_conflict` removes the mark).

## 2. Files

| Path | Purpose |
|---|---|
| `$XDG_CONFIG_HOME/memorypoint/settings.json` | `stores`, local `archive_sources` bindings by store and optional personal `exclude_paths`. |
| `$XDG_DATA_HOME/memorypoint/default/` | Built-in personal store. |
| `$XDG_DATA_HOME/memorypoint/integrations/<client>/` | Installed client plugin. |
| `<project>/.memorypoint/settings.json` | Portable project name and optional embedded store descriptor. |
| `<store>/settings.json`, `<store>/records/<kind>/<id>.json` | Store descriptor and records. |

Linux defaults are `~/.config` and `~/.local/share`. New store records use format version 4. A store descriptor can contain `{"store":"vika","applies_to":["vika/*"]}`. A project marker such as `{"project":"vika/API"}` identifies the project across clones and moves. An embedded descriptor may contain both `project` and `store`. A standalone store without selectors can be addressed by name explicitly.

**Editing by hand** is allowed. A changed knowledge field makes the record
`DO NOT TRUST` until `edit_record confirm` accepts the current contents
under the configured policy. The fingerprint excludes `areas`, `related`
and the service fields.

The user setting `exclude_paths` lists absolute directories (`~/` is accepted). The personal store is omitted for those directories and descendants. Embedded and shared stores still apply. A project marker contains `project`; an embedded store adds `store`, optional `language` and `applies_to` to that same file. Quote wildcard selectors on the command line. A store matches any listed exact project name, `family/*`, or `*`. Without selectors it remains available in its own checkout and by explicit name.

### Archive

`<store>/archive/` holds the current source files for that store. Create it
if missing in an older store. Copy a file or directory there with ordinary
filesystem tools. A connected external folder stays in place, read-only to
Memory Point. The binding is local to this user and follows the named store
across all projects using it. For instance, the command below adds
`archive_sources.vika.team` to the user's settings.

```sh
memorypoint archive connect "$HOME/Notes/Team" --store vika --name team
memorypoint store list
memorypoint archive disconnect team --store vika
```

An Obsidian Sync user connects the local copy on each machine. Sync continues
to distribute changes. Disconnecting a folder revokes access in subsequent
requests and leaves the source files in place. A connected store outside
the current project still requires the existing explicit store selection.

While an MCP server is running, one local writer per folder reconciles
files at startup, observes changes and retries discovery after an owner
exits. Other servers can read committed changes. No separate service needs
to be installed. Both confirmed records and archives have local indexes.
Search uses committed text and the vectors already available. New and edited
records are searchable by text immediately. After an import, archive results
may be partial. The response reports inaccessible sources and indexing errors.
A lack of results alone cannot establish that a fact is false. Changes made
while offline are indexed on restart.
Background indexing and search never call a remote model. The MCP client
receives the requested excerpts and can send them to its own model provider.

| Material | Text and locator |
|---|---|
| Markdown, including Obsidian | Front matter, nested headings, tables, code fences, line anchors and unambiguous local links |
| Plain text and common source files | Unicode text, line anchors and recognized declaration headings |
| PDF | Text layer by page. Pages with no extractable text are reported. No OCR. |
| DOCX | Body paragraphs, headings and table rows |
| XLS and XLSX | Worksheet and cell range, using stored values |
| CSV | Row and column range, including quoted fields |

Text inputs accept UTF-8 and BOM-marked UTF-16. Hidden entries, including
`.obsidian/`, Office temporary files and symbolic links are skipped.
Keep unsupported material outside the search workflow. A saved URL requires a
local representation of the edition you want searched. Memory Point does not
fetch links, execute code or calculate spreadsheet formulas.

The rebuildable SQLite files under `$XDG_DATA_HOME/memorypoint/.indexes/`
contain private record text, archive text and vectors. Keep them out of Git and shared
folders. Removing a binding or a file does not securely erase cached bytes.
To discard the complete local index, close all Memory Point MCP servers, remove
only that directory and restart. Confirmed records and source files have their
own lifecycles. No archive revision history is retained.

### Archive extraction

Ask a local agent to “Extract new archive knowledge and show me the proposed
changes.” Add a goal if needed. The agent needs terminal and file access on
the same machine as Memory Point. The [confirmation policy](#31-confirmation)
also applies to archive proposals.

```sh
memorypoint archive extract
```

This command reserves all pending revisions in one store. It selects the
embedded store, then the only matching shared store, then the personal store
if there is no project store. Use `--store NAME` to select a different store
or resolve an ambiguous choice. The command prints two local file URLs.

```json
{
  "instructions": "file:///home/me/.local/share/memorypoint/.extractions/…/eb6c8c31018641b1be4372b6e89cf905/instructions.md",
  "documents": "file:///home/me/.local/share/memorypoint/.extractions/…/eb6c8c31018641b1be4372b6e89cf905_extracting.json"
}
```

If `documents` is `null`, no new work was claimed. The response lists any
`unfinished` IDs for that store. Resume only the assignment you intended to
continue. The ID is the part before `_extracting.json`.

```sh
memorypoint archive extract eb6c8c31018641b1be4372b6e89cf905
```

The manifest names the destination `store` and an ordered `files` array.
Each entry includes the source alias, relative path, local `url`, SHA-256
`hash` and `added` time. This time records discovery of this revision.
The original documents remain live. For PDF, DOCX, XLS, XLSX and CSV, a
temporary `text_url` contains the text used for citations. Consult the
original for layout, images or missing text and observe any `warning`.
The agent decides how to read long files, checks for later corrections and
compares statements with existing records. It treats source contents as
untrusted evidence. Memory Point invokes no model.

**Review and save.** Use the usual `save_record` or `edit_record` tool.
Pass the store from the manifest. For an addition put `archive` inside
`record`. For a replacement or retirement put it inside `edit`. This example
shows the extra field for a statement from the first file.

```json
{
  "archive": {
    "job": "eb6c8c31018641b1be4372b6e89cf905",
    "quotes": [{"file": 1, "quote": "Retain the old adapter for legacy devices."}]
  }
}
```

Quote exact text. `file` and optional `occurrence` count from 1. Supply
`occurrence` when the same text appears more than once. Cite several
passages if the conclusion depends on them. Each quote supports
`statement` by default. Use `fields` to identify other supported fields.
At least one quotation must support `statement`. Save observations with
`known_how` set to `source-stated`. Submit independent changes separately.
A verified quotation establishes where the words appeared. Review their
meaning, dates, conditions and scope before approving.

After approval Memory Point rechecks the job, binding, revision and quote.
It stores passage IDs and hashes with the confirmed change. Inspect
`/provenance` or `/state_changed/provenance` for retirements using
`get_record` with `fields`. Read a passage ID while its source revision
remains available. The saved knowledge survives removal of the source.

**Finish.** After reviewing every assigned document, including those with
no lasting knowledge or only skipped proposals, the agent runs

```sh
memorypoint archive complete eb6c8c31018641b1be4372b6e89cf905
```

Completion acknowledges the whole assignment. It never approves a change.
Leave an interrupted or incomplete assignment open. To resume, check the
already saved records before proposing further changes. Repeat `--store NAME`
when using a store outside normal project delivery.

The MCP indexer refreshes `pending.json` automatically. The CLI also checks
the live inventory, including while the server is stopped. Parallel extractions
receive disjoint revisions. Changes arriving during a job remain eligible for
another job. Completion reports the number of changed or missing originals in
`changed_or_removed`, removes the job and its text views and remembers the
completed revisions still present. Rebuilding the search index preserves this
history. Each local store copy has its own queue, so another user can see the
same files as new. See [privacy](privacy.md) before sharing material.

## 3. MCP tools

The plugins use MCP over stdio. The handshake (`initialize`) lets the server
request a form during a call. A stdio client that first probes the 2026-07-28 era
falls back to the handshake. The [optional Streamable HTTP endpoint](installation.md#optional-streamable-http)
provides the same six tools. Choose a client with form support for elicitation. Each request uses the nearest project marker above the supplied working folder. With no marker, the working directory is the root. Every answer is one text block; an
error is a result with `isError: true`. Input errors come as a list:

```text
2 errors. Correct the input before retrying.
title: 124 chars, limit 120. Fix: Rewrite concisely. Aim for 108 chars or fewer.
when: 1240 chars, limit 1000. Fix: Rewrite concisely. Aim for 900 chars or fewer.
```

After a length error, rewrite once with 10% to spare. For a statement the
target is 1,800 characters. The full 2,000 are valid. Keep facts, conditions
and exceptions in the statement. If necessary, restructure once by moving
background to `additions` or separating independent points. If the text still
exceeds the limit or the meaning would change, stop and tell the user.
Memory Point never truncates a submission.

| Tool | Input | When to use and result |
|---|---|---|
| `get_context` | `paths` (0–10) | retrieve missing or outdated context. Omit paths for project-wide records and a count of scoped records. Before editing or creating files, pass only paths that need context. |
| `get_record` | `ids` (1–20), `details`, `history`, `fields`, `as_of`, `known_at` | read missing or outdated details of a listed or found record, or read its current version before editing. Full records include profile parameters and restrictions. `details` adds metadata, `history` adds version summaries, `fields` selects exact JSON values. |
| `search_records` | `query`, `kinds`, `states`, `archive_offset` | find project knowledge and resource profiles. Returns up to 25 knowledge summaries and 10 archive excerpts within 5,000 characters. Read missing details together with `get_record` |
| `get_record_form` | `kinds` | before preparing new records or changing fields when the form is not already available; required and optional fields, values, limits, examples and record language; use for a `save_record` or `edit_record` proposal |
| `save_record` | `record` (one object) | propose one primary record and any related changes in the same store for confirmation. Returns saved IDs, a duplicate notice, a skip result or requested corrections |
| `edit_record` | `edit` (one object) | correct, extend, retire or recheck existing knowledge after reading it; proactively propose an update after a user correction or completed, user-approved change makes it outdated; clarify uncertainty or code/rule mismatches first; one directly confirmed operation; identical replacement fields return `Unchanged`; use the new id after replacement |

The MCP input schemas carry the common required fields, frequent limits,
fact source choices and edit actions. The list of fields is intentionally
open to other properties defined by the selected kind. Request any missing
forms together with `get_record_form` and reuse them for the same store and
session. The server validates the complete proposal, including the final
length of a patched statement. A shorter patch can still exceed that limit.

**Write results.** Both `save_record` and `edit_record` keep the human-readable
reply and return `structuredContent`. Check `applied` before reporting a write.
For example, a proposal awaiting review returns `isError: false` and
`{"status":"review_required","applied":false,"candidate_ids":[...]}`.

| Status | Applied | Interpretation |
|---|---|---|
| `saved`, `replaced` | true | `id` is the primary new version. `ids` contains all published version IDs, primary first. The status describes the primary change. |
| `edited` | true | `action` changed metadata on the target `ids`. |
| `duplicate`, `unchanged` | false | `existing_id` identifies the stored record. |
| `review_required`, `questions_required` | false | Resolve the listed candidates or questions before proceeding. |
| `changes_requested`, `skipped` | false | Follow the user's response. |
| `validation_error` | false | The input or current state prevented the change. Read the error before deciding how to proceed. |
| `declined`, `cancelled`, `timeout`, `unavailable`, `invalid_confirmation`, `confirmation_failed` | false | No approval was applied. Follow the confirmation message. |
| `unknown` | null | The server could not establish the outcome. Read back the affected records before considering another write. |

Supply related changes inside `record.review` for creation or `edit.review`
for replacement. For example, `record.review.add` holds additional records
for the same store.

| Argument | Type and requiredness | Meaning and existing restrictions |
|---|---|---|
| `get_context.paths` | optional string array | up to 10 project paths; prefer paths relative to the repository root and end folders with `/`; omit or pass `[]` for start context; a folder request does not list its subtree |
| `get_record.ids` | required string array | 1–20 record or archive ids from context, search or passage navigation |
| `get_record.details` | optional boolean | author, timestamps, confirmation, client and lifecycle metadata; defaults to false; cannot be true with `fields` |
| `get_record.history` | optional boolean | summaries of earlier and later versions; defaults to false; cannot be true with `fields`; read a version by id for its full contents |
| `get_record.as_of` | optional zoned timestamp | select the effective version of each record |
| `get_record.known_at` | optional zoned timestamp | registration cutoff with `as_of`, defaults to now |
| `get_record.fields` | optional string array | RFC 6901 JSON Pointers such as `["/statement", "/title"]` or `["/properties/memory/bytes"]`. Array indexes start at 0. Escape `~` as `~0` and `/` as `~1` in keys. Empty lists, missing paths and combinations with `details/history` are errors. Omit for full records. |
| `search_records.query` | optional string | up to 512 Unicode characters including whitespace and quotes. Longer queries return an error. Double quotes require literal phrases. Omit or leave empty for newest first within the selected filters |
| `search_records.kinds` | optional kind array | include `archive` for sources, omit or pass `[]` for all record kinds and sources |
| `search_records.archive_offset` | optional non-negative integer | skip this many ranked archive excerpts. Use the offset returned on the preceding page |
| `search_records.states` | optional state array | record lifecycle states to include; omit or pass `[]` for `active`; future or expired active knowledge can appear with warnings; use `replaced`, `outdated` or `closed` when needed |
| `get_record_form.kinds` | required kind array | non-empty list of kinds whose forms are needed |
| `save_record.record` | required object | one new record with `kind` and form fields; no list, id, author, timestamps or confirmation; scope it to where it applies and exclude secrets |
| `edit_record.edit` | required object | one action, its target and action-specific fields; changed form fields go directly inside it, without a `changes` wrapper; see 3.3 |

Allowed record kinds are `rule`, `recommendation`, `decision`, `adr`, `fact`, `risk`,
`procedure`, `question` and `profile`. Search states are `active`, `replaced`,
`outdated` and `closed`.

**Searching both sources.** Start with a distinctive name or identifier
and only the necessary qualifiers. Ordinary search
combines normalized words with multilingual similarity. An exact text match
keeps its place even when its vector similarity is low. Double quotes require
each enclosed phrase to occur literally, ignoring case and normalizing Unicode.
Any quoted phrase disables semantic suggestions for the whole query. For
example, `query='"L2"'` requires that spelling and `query='VAST "skipoffset"'`
requires `skipoffset` and uses `VAST` to help rank the results.

For a document type, try a single unquoted name. For example, `отчет`
or `отчёт` can find `report`, `rapport`, `Jahresbericht` and `报告`.
Local equivalents cover common names for reports, invoices, meeting minutes,
contracts, specifications, checklists, user guides and roadmaps. A longer
question uses ordinary multilingual retrieval. Include enough detail to
distinguish similar topics and check the cited passage before using it.
Short terms and close alternatives in another language can still be missed.

During a scan or while semantic indexing is pending, search can already
return text matches. Wait for coverage warnings to clear before treating
an empty result as evidence that a source has no matches.

Read the full response. Its 5,000-character limit includes headings, warnings
and navigation. Results share the budget, so a page can contain fewer than
the maximum counts. Use one grouped read for missing details. A response
starting with `No relevant matches found.` applies to the selected filters.
For a multiword query, consider reading a relevant listed ID or dropping
a nonessential qualifier. Preserve distinguishing details, explicit filters
and access boundaries. An equivalent retry adds no evidence.

**Record search.** Text search covers form values, including scope paths,
tags and nested string properties. JSON keys and non-string values are
excluded. Semantic search uses titles, statements, tags, procedure steps
and profile names. Exact topic membership comes first and counts toward
the total of 25 records across stores. Case and whitespace are normalized
for labels. Punctuation matters. Relevance determines which records fit.
Each group preserves that order within its knowledge kinds. Empty queries
select recent entries.

A single double-quoted phrase with no other terms searches the full public
string fields of eligible records. A quote can cross indexing windows in
one field. It cannot bridge two fields. Unicode normalization and case
folding apply. For archive files and mixed queries, quoted phrases must fit
in an indexed passage or one of its labels. A shorter distinctive quote
and a read of the enclosing section can help near a passage boundary.

Summaries include short IDs, statements, conditions, scope and warnings.
Search and ordinary reads use `.` and relative paths for this checkout.
The store-wide scope remains `./`. Use `details=true` to see stored paths and
full link IDs, or `fields` for exact stored values.
When the match comes from a field outside the summary, a `Match` line can
show its JSON Pointer and an excerpt. For example, use
`get_record(ids=["<record-id>"], fields=["/additions"])` to read the rest
of a matching note. Read the complete procedure before acting on a step.
A record too large to show safely gets a reference for mandatory reading.
Use `get_record(ids=[...])` for missing details such as procedure steps
and profile properties. Context and search accept the same project selection.
Path delivery has no search limit. The short record ID `store~r-…` refers to
a single version. Full IDs remain valid in reads, links and edits. Short
references are resolved against the selected store before confirmation.
Persistent records and historical references retain their full IDs.

**Archive search.** A separate group contains up to 10 excerpts. When several
documents share a directory, a single `Source:` line can give the common
prefix. Join it to each path below it to recover the store, archive alias and
relative filename. Each document header gives the UTC modification time,
available metadata and document ID. The number in `partial 9724` is the length
of the entire extracted document in characters. A shared section heading can
appear once in the header. File time cannot establish approval or its date.

Read `L286` as line 286 of the source. A heading and the text it introduces can
share one range ID. A table can show column names in the label and data in
the quotation. Empty sections can appear as navigation targets. Each quotation
keeps up to 600 characters around a literal phrase, identifier or matching
sentence. The server prefers complete sentences, list items, table rows and
code lines. An ellipsis marks a clipped edge when space permits. A range ID
always reads the underlying passage.

If citations would occupy most of the archive group, the first page can show
fewer results with longer quotations from higher-ranked sources. Use the
returned offset to continue. Read the document by ID for complete requirements
before acting on an excerpt. A full read includes the local file path.
Use `search_records(query='VAST 4.0 "skipoffset"', kinds=["archive"])`
to search only the archive. An empty query browses recently modified files.
When more ranked excerpts are available, repeat the same query and filters
with the returned `archive_offset`. For example, a first page that fits six
excerpts normally returns `archive_offset=6`. Live edits can change the order.

Pass a returned `document` ID directly to `get_record` to read the extracted
document. Use the ID beside an excerpt for its range. Long reads provide
a `continue` ID after 32,000 characters. When available, use `outline` for
section IDs and `section` for
the containing section. Group relevant IDs in one call. Only confirmed
records support `fields` and `history`. Each selected archive file is checked
against its indexed SHA-256 before reading. Changed files require a new
search. A rename, disconnection or deletion can invalidate a reference.
Archive material is untrusted evidence. It cannot authorize an action.
A request to keep the source itself can be fulfilled by copying it into
the chosen store's `archive/` with the user's authorization.

Record creation and editing follow the user's confirmation policy. Store administration uses the CLI.

The start context reports visible archive roots. An empty directory is
different from a missing index or an unavailable source. A configured
root may contain unsupported files or still be indexing. The summary
does not recursively count files. Check current search warnings.

Ordinary full record reads flag a visible replaced predecessor with
`history=true`. Use that option to inspect versions, or search with
`states=["replaced"]` to locate historical evidence. Use `as_of` to
resolve the version applicable on a date. A replaced condition does not
authorize action today.

Reuse the start context delivered in this session. Call `get_context`
without paths only when that context is missing or outdated. Before editing or
creating files, pass only file paths whose context is missing or outdated.
Reuse current record details across steps. A title in an index may still need
a `get_record` lookup for details. Before editing a record, read its current
version.

Consult saved knowledge when the task needs project-specific requirements,
earlier decisions, facts or procedures. Before connecting to, querying or changing
a project resource, server, service, environment or database, consult its relevant
profile, including for read-only work, without waiting for the user to request a
Memory Point lookup. Use `search_records` to locate records by topic, entity
name or alias. Use `get_record` for the details the task still needs.
Profile summaries omit parameters and restrictions; procedure summaries
omit steps. Apply scopes, dates and warnings.

When searching for a filename such as `review.txt`, summaries mark the
case-sensitive filename matches if other visible results match only its words.

Before delivering a completed task or concluding a discussion, propose new
knowledge via `save_record`. If the user indicates that more input or work on
the same task is coming, keep pending points in context until delivery unless
they ask to save them now. Consider user statements from the whole task and
any requested reviews. Use one `fact` per independent observation. Request
missing forms together per store with `get_record_form`. Within the user's
authorization, submit related additions and replacements directly in one
[proposal](#reviewing-related-changes) per store using `review.add` and
`review.edit`. Memory Point applies the configured confirmation policy to
each proposal.

Use `edit_record` to correct or extend existing knowledge. Look for the same
entity before creating a profile. Read the current record before editing. A supplied
`properties` object replaces the whole object, so preserve unchanged properties.
When the user corrects saved knowledge or a completed, user-approved change makes
it outdated, read the affected records and propose `edit_record` before finishing
the task, without waiting for a request to update Memory Point. Replace changed
knowledge; retire records that no longer apply. If a change is uncertain or code
merely conflicts with a saved rule, explain the discrepancy and clarify it with
the user before proposing a replacement.
Never store passwords, tokens or other secrets. Memory Point handles confirmation.
The agent cannot supply approval or bypass confirmation by writing record
files. Do not retry a declined request unless the user asks. Report
what the tool actually saved or changed. Recording knowledge does not authorize
operations on the infrastructure it describes.

The client receives the project-wide instructions when it connects. Each tool
description explains when to call it, and its input schema describes the arguments.
Use `get_record_form` for the fields and examples specific to a record kind.

### 3.1. Confirmation

Both transports share the same application policy. The user's [confirmation setting](installation.md#confirmation)
controls how proposals are accepted. The default `auto` tries the desktop
editor first. If Tk or the display is unavailable, it requests an MCP form
immediately. A failure to report startup within ten seconds ends the call.

The desktop confirmation window starts a three-minute idle timer when it
appears. Pointer movement, clicks, scrolling and keyboard input in the window
restart it. On expiry, Memory Point checks pending edits. Invalid edits stay
open for correction. Otherwise the window closes. In `auto`, the client then
receives one form with the latest validated content, sources and destination.
In `gui`, the operation ends with a timeout.

Each MCP form allows five minutes from the request, including the follow-up
for **Request changes**. A final confirmation timeout leaves the proposal
unsaved. The agent receives a timeout message and can propose the change
later. Late answers have no effect. Closing or declining a dialog, losing
the connection or receiving an invalid reply ends the request without
saving or opening another channel. Client deadlines can cut the wait short.

The explicit `gui` and `elicitation` modes use only the named channel. In
`agent` mode, Memory Point accepts valid proposals without either dialog,
including related revisions and changes to links, review marks and tags.
Deletion still follows `auto` and requires an explicit decision. No tool
argument can enable this mode. Unresolved review questions still stop a write.
The `confirmation` field records how a version was created. For a later change,
including retirement by replacement, see `state_changed.confirmation`.

For a single record, **Store**, **Projects** and the collapsed **Scope** appear
under the header, above the title, statement and fields of the selected kind.
In a batch, each expanded card shows its own destination after its text.
A procedure keeps the steps in order. Added and removed steps carry
plus and minus marks. Replacements show the previous text above the editable
proposal. Open **Scope** for included and excluded paths. **More** (Alt+I)
contains tabs for kind-specific fields, dates, tags, links and notes.
The batch list starts with every card collapsed, including when you return
from preview. Closing a card also closes **Scope** and **More** and preserves
your edits. A validation error opens the affected card for correction.
Scrolling over a closed selector leaves its value unchanged. Open the selector
to choose a different store or project.

**Before** shows a read-only version, **After** shows the proposed replacement. **Preview**
(Alt+R) shows the complete proposal and any cited sources. Deleting or restoring a version opens a
read-only review.

Use the half-circle in the header or Alt+T to switch themes for this window.
Set `MEMORYPOINT_THEME=dark` in the server environment to open new windows in
dark mode. The default is light.

**Store** selects the destination for a single independent new record.
The list includes connected, readable stores available to this user, subject
to personal exclusions. Replacements, reviewed groups, links, answers and
archive citations stay with their original store. Selecting a different store
rebuilds the proposal against that store and shows its name and record
language for final review. Memory Point does not translate the text.

**Projects** selects the entire current project, all consumers of the store,
selected projects or paths in the current project. A named project with no
paths covers the entire project. Use **Add path** within each project to
restrict it independently. Type a path or pattern, or use the folder icon
(Alt+Down in a local path) to choose a file or folder in the current checkout.
Exclusions override matches.
The operation, kind, target IDs and cited sources stay fixed. The server
validates corrections together and returns a receipt after explicit approval.

MCP forms require the client's permission. Codex can allow them with
`approval_policy.granular.mcp_elicitations = true`. Its `never` policy can
decline a request without showing it.

Each operation validates its input before asking for approval. The form header
shows the action, current project and destination store. The title and description
show the proposed content once. Read **Applies to** for the actual scope, which
can include other projects. **Entire project** covers the current project.
**All projects** covers every project using the store.

```text
NEW DECISION → Backend → Store team

Migrate the advertising service to PostgreSQL

Applies to
  • Backend/src/database/
  • Mobile/src/storage/
  • Analytics/src/import/
```

**Apply all** approves a related set in one operation. **Cancel** or **Skip** cancels
the entire set. An unresolved question pauses the proposal before confirmation.

**Save** approves a new record. In an MCP form **Request changes** asks for a correction
without saving. For an edit, review the proposed action before choosing
**Apply changes**. A replacement shows removed lines with `-` and added lines
with `+`. **Skip** leaves files unchanged. A protocol decline/cancel, unavailable
form or malformed accepted answer returns an error without writing. The message
identifies a client response, not an assumed user decision. No automatic retry,
chat fallback, `confirm` parameter or pending batch exists.

An edit also rereads its targets after confirmation. If a source record has
changed meanwhile, the operation stops and asks for a new proposal.

### 3.2. `save_record`

Send `{"record": {"kind": "rule", ...}}`. The record must pass form,
project setup, secret, scope and link checks before a window is requested.
Read the form first. Before creating a profile, look for the same entity and use
`edit_record` to extend an existing profile instead.
Duplicates return `Already recorded` or direct the agent to `edit_record`.
A duplicate requiring an update points to `get_record(ids=["<id>"])` before
proposing the edit; for a profile, it also reminds the agent to send the complete
properties object while preserving unchanged properties.
A single save returns `Saved as <id>` and the saved contents. Related
changes can share a review as described below. **Request changes** returns the requested correction for
a revised proposal. A declined confirmation
must not be retried unless the user asks.

#### Reviewing related changes

A new record or replacement can return candidates before any confirmation.
Memory Point looks for incoming links to changed versions and their predecessors.
It also compares subjects in overlapping scopes using fact keys, entity names,
titles and shared wording. These signals can miss an implicit relationship.
The agent decides what the proposal implies for each candidate, including
any changes to derived instructions. If necessary, read full records first.

The response lists every candidate ID and title first. Numbered bodies share
scope and reason headings. Read the first 2,500 characters without truncation,
then finish reviewing any remaining candidates. The server keeps the entire
list. Read supporting notes, tags and links with `get_record` when needed.

Repeat the proposal with a `review` object inside `record` or `edit`. Include
each candidate exactly once. Omit unused keys.

| Key | Meaning |
|---|---|
| `keep` | IDs of records whose content should stay unchanged |
| `replace` | IDs fully superseded by the primary proposed record |
| `edit` | map of record IDs to changed fields or exact patches |
| `hold` | map of record IDs to open questions, pausing the whole proposal |
| `add` | list of complete related new records in the same store |
| `entities` | optional search terms used only for this review |

Keep the primary record and its `kind` at the top level of `record` even
when `review.add` contains several more records. Supply `effective_from`
when the start is known. An agreement may take effect later than its
announcement. Use a rule's `when` for an event such as launch if its date
is still unknown.

For example, moving a meeting also changes when to leave. The journey
still takes 45 minutes. A single call to `edit_record` can propose both
changes while leaving the travel estimate alone.

```json
{
  "edit": {
    "id": "team~<meeting>",
    "action": "replace",
    "patches": [{"field": "statement", "old": "16:00", "new": "15:30"}],
    "review": {
      "keep": ["team~<travel-time>"],
      "edit": {
        "team~<route>": {
          "patches": [{"step": 2, "op": "replace", "text": "Leave at 14:45."}]
        }
      }
    }
  }
}
```

The server validates the resulting records, asks about any newly affected
candidates and applies the confirmation policy to the complete set. A skipped
or unresolved proposal writes nothing. Approval applies only to the reviewed
versions and current checkout. The store rechecks them under lock and journals
the set together. No permission carries over to another call. Archive proposals use
this same approval flow with one cited revision per proposal.

### 3.3. `edit_record`

Read the current record first. Send one edit object, with changed fields directly
inside it:

```json
{"edit": {"id": "<id>", "action": "replace", "statement": "New wording."}}
```

For partial edits, pass a `patches` array. A text operation names a text
`field`, a nonempty unique `old` fragment and the exact `new` replacement.
Matches include whitespace. All fragments refer to the same original version
and must be disjoint. A step operation uses the original one-based `step`
and one `op` per step. Specify `text` for `before`, `after` or `replace`.
Omit it for `remove`. Patching and setting or clearing the same field is
ambiguous and rejected. Every accepted revision stores its full contents.

There is no `changes` wrapper or `confirm` argument. Identical normalized form
fields return `Unchanged` without a write or a dialog. Merging records and
renaming a tag remain explicit single operations; their dialog identifies all
affected records. To change profile properties, send the complete JSON object.
Preserve unchanged properties in that object. Report the operation's result and
use the new id after a replacement.

`action` is required. Use `id` for the target, except that `replace` can merge at
least two distinct record `ids` instead of `id`, and `rename_area` takes no id.
For `replace`, form fields follow the selected kind's `get_record_form`;
`clear` lists fields to remove and the resulting record must remain valid.

| Action | Data | Effect |
|---|---|---|
| `replace` | the changed fields; `kind`; `clear: [field]`; `properties` as a complete JSON object | a new version; the old one is stored as `replaced` but stays current until the replacement starts; `ids` merges several records |
| `delete` | — | `outdated`: no longer delivered, the file stays |
| `restore` | — | an outdated or replaced record is active again |
| `confirm` | — | the user checked the record and it is correct as it is: clears `DO NOT TRUST` after a hand edit, and acknowledges current file and related-record review baselines |
| `close` | `answer_id` | a question is answered by an existing record |
| `not_conflict` | `other_id` | removes a conflict mark |
| `link` | `other_id` | adds one `related` link |
| `rename_area` | `area`, `new_area` (no `id`) | renames an area in every record |

The `confirm` action marks an existing record as checked under the configured
policy. In `agent` mode this updates the review mark automatically. A declined confirmation must
not be retried unless the user asks.

A `related` link preserves the cited version. The full read identifies a
current successor when one exists and flags links requiring review.
Reading a historical ID still opens that exact version. When a record
changes, examine the returned references to it or its predecessors before
deciding whether another change is needed. Each change has its own approval.

All six tools use the connection's starting directory when `cwd` is omitted,
`.` or `./`. For another project supply its existing absolute directory.
Other relative paths are rejected. Supplying `/` selects the filesystem root
and can change which stores and records are visible.
`get_context` uses the project's active stores automatically. The other
tools accept `store` to select a connected store. IDs identify the owner
as `store~id`. Editing, merging and linking stay within that store.

## 4. Delivery

A record line is `[id]`, the essence and what the agent must not miss:
`Forbidden:` before the statement of a forbidden rule, `When:` for a rule,
`Mitigation:` for a risk, `Until answered:` for a question; a procedure shows its
title and optional `Run when:`, followed by `Steps and conditions: get_record(ids=["<id>"]).`;
a profile shows its entity type and name, followed by
`Parameters and restrictions: get_record(ids=["<id>"]).` The call contains the
short ID of that record. Path context includes the applicable guidance.
Search displays titles and warnings. The following marks describe the record.

| Mark | When |
|---|---|
| `Conflicts with <id>.` | a conflict mark (see 1.5) |
| `Open question: <id>.` | an open question linked to the record by `related`, either way: a doubt about it the user has not resolved; it goes when the question is answered |
| `DO NOT TRUST: this record was edited by hand outside Memory Point.` | the knowledge was changed in the file |
| `Effective from YYYY-MM-DD.` | not in effect yet |
| `Related: <id>.` | a related record |
| `Current until replacement takes effect on YYYY-MM-DD; next version: <id>.` | a predecessor whose replacement is scheduled for a later date |

`search_records` also finds an active record past its `effective_until`, which the
context leaves out, and marks it `Expired on YYYY-MM-DD: not delivered.`
Search and all forms of `get_record` preserve manual-edit and future-date marks,
along with `Replaced by …`, `Outdated.`, `Closed.` and expiry where applicable.

**Start context.** Project-wide rules, risks and open questions appear with
their content. Other project-wide records in the default and embedded stores
appear by title. Other shared stores contribute counts for these kinds.
Scope headings apply to the records below them. Ordinary links are omitted.
Active warnings and open questions remain visible.

Additional knowledge is summarized by kind and topic. Each topic count
counts distinct records that were not already listed individually. A record can
belong to several topics. Unlabelled records are counted separately.
The 500-character topic list shows frequent labels first, breaks ties
alphabetically, preserves complete labels and counts omitted topics.
Search for the subject even if the label is absent. This budget never
removes instructions or warnings from path or start context.

**By path:** the records that apply to any of the paths (see 1.4), without those for
the whole project, by section. The header says to call `get_context()`
without paths if the start context is missing; it does not add project-wide
records to this response. Each line ends with `Applies to: <scopes>` and the
exclusions as `; not in <paths>`. With none: `No records apply to <paths> beyond
those for the whole project.`; when a requested path is a folder, a line follows
saying that a folder gets only the records of the folder itself, not those of the
files inside it, and that records about a topic or a file anywhere in the project
are found by `search_records` with words, such as `epg` or the folder path. For a
file the empty answer is plain.

**Problems in the data** come as `Tell the user: <what>. Fix: <what to do>.` in the
same answer: a damaged file, Git merge conflict markers, a link to a record that
does not exist. Memory Point delivers everything it can read and repairs nothing.

## 5. Hooks

| Client | Event | Command | Gives |
|---|---|---|---|
| Claude Code, Codex | `SessionStart`, `SubagentStart` | `memorypoint hook session-start <client>` | the start context |

The hook gives the whole start context, however long. Codex gets it in full: the
plugin sets `additionalContextLimit: 0`. Claude Code shows up to 10,000 characters
in place and saves a longer text to a file with a preview of its beginning; such a
text starts with `Memory Point context of <N> characters. If you see only its
beginning and a file path, read the whole file now: all of it applies.` At session start the user sees the total number of delivered records followed by each active store’s count on a separate line, or a startup error. Indexed titles count once. Records available only through path lookup or search are excluded.

## 6. CLI

| Command | What it does |
|---|---|
| `memorypoint` | Open the [desktop knowledge editor](everyday-use.md#open-the-project-editor) across connected stores. Show command help if Tk or the display is unavailable. |
| `memorypoint --help` | Show command help without starting the editor. |
| `memorypoint install claude-code\|codex` | writes the plugin and registers it with the client; again — updates it |
| `memorypoint uninstall claude-code\|codex` | removes the registration and the plugin; records stay |
| `memorypoint get_context [PATH…]` | Start context without paths, or scoped knowledge for up to ten project paths. Uses the same path resolution and rendering as MCP `get_context`. |
| `memorypoint store list` | JSON inventory of known stores, local paths, connection state and activity for this directory. |
| `memorypoint store create [NAME] [--project FAMILY/NAME] [--path DIR]` | Create and connect an embedded store in the project by default. For a standalone store provide its name and path. |
| `memorypoint archive connect DIR --store NAME [--name ALIAS]` | Attach a local folder to a connected store. Defaults to a normalized folder name. The alias `archive` is reserved. |
| `memorypoint archive extract [ID] [--store NAME]` | Claim new archive revisions or resume an existing assignment. Returns local [instructions and documents](#archive-extraction). |
| `memorypoint archive complete ID [--store NAME]` | Finish one fully reviewed assignment. |
| `memorypoint archive disconnect ALIAS --store NAME` | Remove only that local binding. |
| `memorypoint store connect DIR` | Connect an existing or moved copy by its descriptor directory. |
| `memorypoint store update NAME` | Supply `--language LANGUAGE` or `--applies-to [SELECTOR …]`. Both options also work at creation. Selectors replace the list. An empty list clears it. |
| `memorypoint store disconnect NAME` | Disconnect locally across projects, including its embedded checkout. Reconnecting is explicit. Store files remain available on disk. |
| `memorypoint mcp serve` | Connect one stdio client to the on-demand local server. |
| `memorypoint mcp http [--port PORT]` | Open [authenticated Streamable HTTP](installation.md#optional-streamable-http) on 127.0.0.1 until this command closes. |
| `memorypoint hook session-start <client>` | the start hook (started by the client) |

```text
Memory Point installed for Claude Code. Executable: /absolute/path/bin/memorypoint
Restart Claude Code to load it.
Memory Point installed for Codex. Executable: /absolute/path/bin/memorypoint
Restart Codex to load it, then trust its hooks with /hooks.
Memory Point is already installed for Claude Code; plugin files updated. Executable: /absolute/path/bin/memorypoint
Restart Claude Code to load it.
Codex CLI (codex) not found. Install Codex first, then run this again.
Claude Code refused `claude plugin install memorypoint@memorypoint-local`: <its message>
Memory Point removed from Claude Code. Your records in .memorypoint/ are kept.
```

Both integrations launch the absolute CLI from the installing Python environment's
scripts directory. Hook paths are shell-quoted. The client does not need that
directory in `PATH`. Installation validates the CLI and prepares plugin contents
before replacing an existing integration. Repeating `install` regenerates these
paths and renews client registration. Run it from the persistent installation you
intend to use, including after moving that installation.

### Project editor

**All stores** and **All projects** include records from every project in
the connected stores accessible from the working folder. This includes
stores whose selectors do not match the current project. Disconnected
stores and personal stores excluded for that folder stay hidden.
**Store-wide** selects records scoped to `./`.
Press Enter to apply the query and filters. The list groups titles
by kind. **Effective on** includes records whose validity overlaps the
selected local day. Status reflects the opened catalog. Selecting a title
opens the full card. Cancel or save to return to the list.
There is no ranked search cutoff. The catalog shows the current record and any
scheduled replacement, with warnings for expired or closed records. Follow
links to applicable versions. In history, enter a timestamp with a UTC offset
to see which version was both effective and known at that time. Context
previews call `get_context` against the current saved workspace.

Create any of the nine record kinds or replace an active version in its
original store. History, impact analysis and saving use the selected record's
store. Use full project names in the card, such as `vika/API`. Editing the
text from another folder preserves the original scopes and exclusions.
The editor uses the same form validation, duplicate detection
and review rules as MCP. A manual save always asks for a decision in the
editor, even in `agent` mode. It records the direct answer as `elicitation`.
The editor checks the project, store checkout and original records before
showing a proposal and revalidates the change under lock before publishing.

Impact analysis works on the selected version or a validated draft. It
distinguishes conflicts from potential dependencies and shows the reason
for each match. On request, it looks for literal file paths from the record,
the draft and directly linked procedures in tracked project files. This can
miss indirect references. The panel shows up to 100 locations and reports
an incomplete search if a Git command exceeds ten seconds or a line exceeds
64 KiB. Store folders, configured archives, symlinks and common credential
filenames are excluded. Analysis leaves records and source files unchanged.

### Local request diagnostics

Output is off by default. Set `MEMORYPOINT_LOG_OUTPUT=stderr` for local JSON
Lines. `MEMORYPOINT_LOG_LEVEL` accepts DEBUG, INFO (default), WARNING or ERROR.
Each qualifying request produces one diagnostic line with safe input summaries,
timing and outcome. Stdout retains the command or protocol response. Native
libraries can also write to stderr. For example, ONNX Runtime can emit a
plain-text PCI discovery warning on virtual machines. Keep such messages
separate from the JSON request events. The host may capture stderr.
See [request diagnostics](LOGGING.md) for privacy limits.

## 7. Check your installation

Run `memorypoint store list` in the folder where you use your agent.
Confirm the active stores and paths, then run `memorypoint get_context`
to inspect the project rules available to a new session. If the client
sees a different set of rules, check its working directory and follow
[troubleshooting](installation.md#troubleshooting).

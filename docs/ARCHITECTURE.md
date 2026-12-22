# How Memory Point works

Memory Point keeps project knowledge in files on your machine. The CLI,
desktop editor, MCP server and client hooks use the same store and record
format. The [reference](REFERENCE.md) describes the commands, file layout
and MCP tools.

## What an agent sees

When a client connects, Memory Point resolves the project from the working
directory and its parents. The project marker identifies the project.
Your user settings identify the stores available on this machine.
Two checkouts can therefore use the same store and receive different rules.

Project-wide records apply at session start. For a particular file, the
client can request context for its path. Scope, exclusions, version state
and effective dates determine which records apply. Run
`memorypoint get_context path/to/file` to inspect the result locally.

## How a change becomes knowledge

An agent proposes a new record or a revision. Memory Point validates its
fields and relationships and applies the configured [confirmation policy](installation.md#confirmation).
When the change is accepted, the store retains the earlier version and its
link to the replacement. You can inspect and edit the records in the
[desktop editor](everyday-use.md#open-the-project-editor).

## Where searches run

Search indexes and embeddings are computed locally. The separate
[model package](https://pypi.org/project/memorypoint-embeddings/) supplies
the tokenizer and ONNX weights. Matching passages from an archive are
source material. Importing a document does not automatically turn its
contents into approved project rules.

## Sharing and privacy

Share a store through a repository with the appropriate access controls.
Scopes select guidance for a task. Anyone who can read the repository
can also read its files and history. Keep credentials and restricted
documents out of shared stores. An AI client may forward retrieved text
to its model provider. See [team setup](team-setup.md),
[privacy](privacy.md) and [local diagnostics](LOGGING.md).

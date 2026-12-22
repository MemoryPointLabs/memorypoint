# Privacy and context

## Desktop confirmation

The editor opens only for a proposal. Memory Point passes the card and any
source excerpts to a local child process over private pipes. The editor
does not create draft files, open a network listener or write to a store.
Unsaved corrections remain local. Approved contents are returned to the
requesting client. On a remote server, check which desktop the server can
access before choosing [a confirmation channel](installation.md#confirmation).

With `confirmation` set to `agent`, clients can change accessible personal
and shared knowledge without showing you a proposal. This includes edits
based on archive material. Deletion still requires your approval. Keep
`auto` when you want to review each write.

## Local MCP connections

The default transport uses a user-private Unix socket or an authenticated
Windows named pipe. Compatible clients run with the same OS account's access.
Their tool responses and form replies travel on separate sessions. Each search
checks the current stores. Up to 256 query vectors and their input digests are
reused in memory until eviction or process exit. The cache retains no raw query
strings or result pages. Treat these derived vectors as sensitive.

[Loopback HTTP](installation.md#optional-streamable-http) requires explicit
startup and a secret bearer token. A holder can choose a working directory and
request knowledge available to the operator. Use separate OS accounts to
isolate untrusted clients. Never expose this local endpoint through a public proxy.

## What can other people see?

| Where you save something | Who can see it |
| --- | --- |
| Personal `default` store | It stays outside the project repository. Your connected clients can receive applicable records. |
| Team store in `.memorypoint/` | People who receive the files through Git or another sharing method can read the records and their history. |
| Separate shared store | Access follows the permissions and distribution of the folder containing it. |
| Connected archive | The connection is local. Clients can request passages from the sources available to that store. |

Memory Point stores records locally. Your client can send the context it
receives to its model provider and may retain it in session logs. Keep
passwords, access tokens and other secrets out of records and source
folders. Use project scopes to select relevant knowledge. Use file and
repository permissions to control access.

On Linux, personal records normally live under
`~/.local/share/memorypoint/default/`. To omit them from a work directory
and its children, add `exclude_paths` to your existing user settings,
normally `~/.config/memorypoint/settings.json`. Preserve the other keys.
For example, the field can be `"exclude_paths": ["/home/alex/work"]`.
Shared stores still apply. Name a destination explicitly when saving there.

Archive indexing and search run locally. The index contains source text
and vectors. Archive results can include the absolute path on the machine
running the server, file modification time and declared front matter such
as an author or date. These details can reach the client and its model provider.
Disconnecting a source leaves its original files in place and
does not securely erase cached data. See [archive storage](REFERENCE.md#archive)
for index locations and removal.

When you ask for [archive extraction](REFERENCE.md#archive-extraction), the
agent reads assigned files locally. Its model provider may receive complete
documents, file names, quotations and proposals. Check the provider's data
policy before you start. Only assign sources the agent is allowed to read.

Keep `$XDG_DATA_HOME/memorypoint/.extractions/` private. Each local store
copy has its own manifests with absolute file URLs, hashes and discovery
times, temporary text views for converted formats and a list of completed
revision fingerprints. Completion removes the assignment and its text
views. Deleting the whole directory loses the history and makes existing
files eligible again. File removal cannot guarantee secure erasure.
New archive citations retain identifiers and hashes. Check the text of
confirmed records before sharing them.

## Who recorded a change?

By default, Memory Point asks you directly before saving or editing a record.
Changes accepted automatically carry the marker `confirmation: agent`.
Ask the agent to show its history, including the author, timestamps and
confirmation details. A replacement preserves the earlier record. A manual
change to a knowledge field triggers a warning until reviewed and confirmed.

Author details come from the local OS account and, for non-personal records,
available Git name and email settings. These fields provide attribution.
They do not authenticate a person or prove team approval. Use your normal
repository review process for shared decisions.

## How can I inspect applicable guidance?

Run `memorypoint get_context path/to/file` in the intended checkout.
Review project-wide requirements with `memorypoint get_context`. The result
describes the current selection. Compare it with the implementation before
accepting a change. No separate delivery journal is created.

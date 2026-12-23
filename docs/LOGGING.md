# Request diagnostics

Output is **off by default**. To diagnose a command locally, enable stderr for
the process. MCP clients must pass the variables to the server. Hook launchers
must pass them to the hook process.

```sh
MEMORYPOINT_LOG_OUTPUT=stderr MEMORYPOINT_LOG_LEVEL=DEBUG memorypoint get_context
```

| Setting | Values | Effect |
|---|---|---|
| `MEMORYPOINT_LOG_OUTPUT` | `off` (default), `stderr` | Enables local JSON Lines on the standard error stream |
| `MEMORYPOINT_LOG_LEVEL` | `DEBUG`, `INFO` (default), `WARNING`, `ERROR` | Filters both events and final observations when output is enabled |

The level is case-insensitive. Invalid active settings produce a configuration
error before execution. A successful request has at least INFO severity.
DEBUG adds details to qualifying records. WARNING includes rejections and
incomplete reads. ERROR covers operational failures and unexpected exceptions.
A warning can accompany a successful response.

For stdio the runtime routes a line back to the requesting launcher only.
For HTTP, the operator's `mcp http` process receives diagnostics for that
endpoint on stderr. HTTP clients receive only their protocol responses.

## What one line means

[LogCollector](../src/memorypoint/interfaces/logging/collector.py) combines safe input
characteristics, events and the final status for one invocation. The
[output module](../src/memorypoint/interfaces/logging/output.py) writes one JSON object
followed by a newline if the request meets the threshold.

| Fields | Meaning |
|---|---|
| `request_id`, `source`, `operation`, `client` | Generated ID, cli / mcp / hook / editor, application operation or unknown, known client label, other or null |
| `started_at`, `finished_at` | UTC timestamps |
| `duration_ms`, `confirmation_ms`, `processing_ms` | Monotonic elapsed time, total time in direct confirmation including desktop lookup, elapsed time outside confirmation. Processing includes any wait for the MCP call lock. |
| `params` | Counts and flags such as path count, requested fields, explicit store selection and presence of a query |
| `context` | Resolved observations such as active store count, loaded records, scoped versions and write counts |
| `events`, `level` | Ordered level/message pairs passing the filter and the highest request severity |
| `result` | Operation outcome such as `success`, `saved`, `edited`, `unchanged`, `duplicate`, `skipped`, `changes_requested`, `declined`, `cancelled`, `timeout`, `rejected`, `failed` or `internal_error` |

For example, `result=skipped` after a confirmation means the user chose Skip.
A client declining the form yields `result=declined`. A final confirmation
deadline expiring without an answer yields `result=timeout`. All three leave
records unchanged. When a desktop wait continues in an MCP form, both waits
contribute to `confirmation_ms` and the form determines the final outcome.

## Desktop confirmation

On Linux, `context.gui_discovery_ms` measures the desktop lookup when the
server started without `DISPLAY`. It contributes to `confirmation_ms` and
precedes the editor startup timer. Display names, paths and command output
stay out of the log.

For MCP desktop requests, `context.gui_cards` counts the proposed cards.
`context.gui_startup_ms` measures the exchange from sending the proposal
until the window appears, the desktop reports unavailability or startup fails.
It is part of `confirmation_ms`. DEBUG shows Tk initialization, editor
construction, layout and the first display in the same request.

At WARNING level, `context.gui_input_errors` counts attempts blocked by the
form before submission, such as a missing project name. The separate
`context.gui_revision_errors` count covers edits rejected by the host.
Both counts can appear on a successful request after the user corrects the
draft. Neither the field values nor the validation messages are logged.

The child reports progress over its private pipe so the parent can diagnose
a timeout even after killing the editor. After 64 layout changes to the
scrolling content before first display, the child reports that activity once.
This does not extend the ten-second deadline. A startup timeout produces
`confirmation_failed` and identifies the last stage in both the ERROR event
and the MCP response. The response includes the stage even with logging off.
For example, `repeated layout changes` points to resizing before first display.

## Privacy and delivery evidence

Use fixed messages and code-owned field names. Supply counts and flags to
`parameters`, `bind` and `count`. Keep raw arguments, working paths, store
names, record IDs and contents, search text, profile values, answers, error
messages, tracebacks and credentials out of diagnostics. Unknown client names
are grouped as `other`. Debug output follows the same rules.

The application creates no diagnostic file, database or telemetry connection.
A host or shell may retain stderr, including ordinary CLI error text that can
identify local paths. Treat captured stderr as private. Stdout carries only
the CLI response, MCP frames or hook JSON.

A killed process may leave no final line. Use store recovery for interrupted
writes. Request diagnostics cannot establish delivery or compliance.

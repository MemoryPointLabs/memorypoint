# Install and manage Memory Point

Start with the [quick start](../README.md#quick-start). Once your client is connected, [save a decision](everyday-use.md) or [join your team's project](team-setup.md#join-an-existing-project).

The CLI requires Python 3.11 or newer. Keep the Python environment you install into. The client plugins use the absolute path of its executable.

## Install the latest release

For a fresh installation, run `uv tool install memorypoint`.
The package requires `memorypoint-embeddings==1.0.0`. Both packages
come from PyPI. The model and tokenizer ship together, so local search
does not require a separate model download or an API key.

## Moving an existing installation

Close the clients and remove their old plugins with the previous CLI.
Keep the previous installer and a copy of the existing stores and settings
until you have confirmed access from the new installation.
Check where each project's `settings.json` points before moving any data.
If your project uses a shared store, keep that store in one place and
update its registered path if it moved.

If a project's hidden store directory already has the name `.memorypoint/`,
leave it in place. Otherwise, move the old store directory to that path.
Keep its contents, project and store identifiers, and record IDs intact.
Move personal configuration and data into the corresponding `memorypoint`
directories under the two XDG locations below. Preserve exclusions and update
absolute store and archive paths. If a destination already exists, inspect
both directories before proceeding. Never overwrite an existing store.

Use the `MEMORYPOINT_` prefix for environment variables. After installation,
run `memorypoint store list` from each project and check the active stores
before reconnecting clients.

To roll back, close the clients and disconnect the new plugins. Restore
the original paths and settings, then reconnect the previous installation.
Keep any records created since the move separate until you have reconciled them.

## Install the Python tool

| Method | In your terminal |
| --- | --- |
| uv | Run `uv tool install memorypoint`. If your shell cannot find the command afterward, run `uv tool update-shell` and open a new terminal. |
| pip | Activate a persistent virtual environment, then run `python -m pip install memorypoint`. Activate the same environment whenever you manage this installation. |
| Release wheel | Download the wheel, source archive and `SHA256SUMS` into one folder. On Linux, run `sha256sum -c SHA256SUMS` there. In a persistent virtual environment, run `python -m pip install ./FILENAME.whl`, substituting the downloaded wheel name. [GitHub releases](https://github.com/MemoryPointLabs/memorypoint/releases/latest) |

Run [the connection step](../README.md#quick-start) for each client you want to use. The installer registers the MCP server and project-context hooks with that client. If you move the Python environment, run the connection step again from its new location.

### User settings and personal storage

Connecting a client or making a first request initializes the personal store. On Linux the configuration file is `$XDG_CONFIG_HOME/memorypoint/settings.json` (default `~/.config/memorypoint/settings.json`). The default store lives in `$XDG_DATA_HOME/memorypoint/default/` (default `~/.local/share/memorypoint/default/`). Registered stores may live anywhere.

Personal records use your OS username. In other stores Memory Point also saves the Git name and email configured for the project you are working in, when available. The old `author` setting is ignored. [How authorship works](REFERENCE.md#13-service-fields).

### Confirmation

New installations write `"confirmation": "auto"` in your **user**
`settings.json`. Omitting the key gives the same behavior. A running server
reads this file on its next request. To override it for one server, pass
`MEMORYPOINT_CONFIRMATION` in the environment of `memorypoint mcp serve`.

| Value | How Memory Point asks |
| --- | --- |
| `auto` | Open the desktop editor. After three idle minutes, close it and ask once in the client. If Tk or the display is unavailable, go straight to the MCP form. |
| `gui` | Use only the desktop editor. Three idle minutes end the request without saving. |
| `elicitation` | Use only MCP forms. Each form allows five minutes for an answer. |
| `agent` | Save new knowledge and edits without a prompt. For deletion, use the same confirmation sequence as `auto`. |

Choose `agent` only for clients you trust with every connected store. To
limit it to one process, set `MEMORYPOINT_CONFIRMATION=agent` in that
server's environment. Projects and tool arguments cannot enable it.
Validation, duplicate detection and checks for changes during the request
still apply. The agent cannot delete a record without a direct decision.

The editor runs on the machine hosting Memory Point. It needs Tkinter and
Tcl/Tk for that Python installation and access to your graphical session.
On Linux, the Codex and Claude Code plugins forward `DISPLAY` and `XAUTHORITY`
from the client's session. After upgrading, reconnect each plugin and restart
the client from your desktop session. For other Linux clients, allow these
variables in the MCP server configuration. A supplied `DISPLAY` takes precedence.
Setting it to an empty string disables the desktop window.

If a background server starts on Linux with `DISPLAY` absent, Memory Point
checks for a desktop each time it needs a window. Discovery uses `loginctl`
and the JSON output of `systemctl --user show-environment` (systemd 250 or
later). It requires one active, unlocked local desktop for the server user
and an X11 or Xwayland display with a user-owned `XAUTHORITY` file. Only the
editor process receives the discovered settings. If the desktop cannot be
identified or accessed, `auto` uses the client form and `gui` leaves the
change unapplied.

If you work from a phone, enable MCP forms in the client. Choose `elicitation`
to skip the desktop step. In `auto`, the form shows the latest validated
edits and selected store. Moving the pointer, clicking, scrolling or typing
in the window restarts the three minutes. Invalid edits keep the window open
for correction.

Each MCP form expires after five minutes, including after a desktop handoff.
If no answer arrives, the agent learns that confirmation timed out and can
propose the change later. Allow for both waits in the client's tool timeout
if it counts time spent answering forms. A client that ends the call early
can prevent delivery of the form or the final message.

If the confirmation window fails to report that it opened within ten seconds,
Memory Point stops the request. That startup deadline ends when the window opens.
The standalone [project editor](everyday-use.md#open-the-project-editor) uses
the same desktop requirements. Manual saves always require confirmation there,
including when the server accepts agent proposals automatically.

When a decision is required, closing or declining a dialog, an invalid reply
or the lack of a usable channel leaves the proposal unapplied. `auto` never
switches to `agent`. See [how to edit a card](everyday-use.md#capture-the-reason-while-you-have-it).

### Desktop size and fonts

Set `"confirmation_window_scale": 100` in your user `settings.json` to use the
system scale. Choose an integer from 85 to 150. For example, 90 makes the
window and controls smaller, and 125 enlarges them by 25%. The next dialog
uses the new setting. Reinstalling preserves your choice.

At 100%, the editor aims for 60% of the available width, normally 720–1040
logical pixels. The opening size stays within 90% of the work area's width
and 80% of its height. Long cards scroll between the header and actions.
You can resize the window manually.

On Linux, use Python with Xft-enabled Tk for scalable, antialiased fonts.
[Astral's Linux builds from 20261208](https://github.com/astral-sh/python-build-standalone/releases/tag/20261208)
include Xft. On older X11 builds without Xft, Memory Point uses the Unicode
Fixed bitmap font to keep Latin and Cyrillic letters aligned. If the display
lacks that font, `auto` falls back to an MCP form and `gui` leaves the change
unapplied. To restore smooth text, reinstall Memory Point with an Xft-enabled
Python, reconnect the client plugins and restart the clients.

### Other MCP clients

For a client that supports MCP over standard input and output, configure the absolute path to the installed `memorypoint` executable and pass `mcp` and `serve` as two arguments. Supply the working directory through the client or the tool’s `cwd` argument. The client can request project-wide context with `get_context`. The same [confirmation policy](#confirmation) applies to every client. The packaged client plugins provide automatic session-start context for Codex CLI and Claude Code.

### Running several clients

Leave the existing plugin commands in place. The first `memorypoint mcp serve`
starts the local server. Further launches forward standard input and output.
Sessions keep independent working directories and confirmation dialogs. The
server shares its search model and file watchers across compatible clients.
Different installations, user homes, Git environments, display, confirmation
or logging settings can start separate servers.

The shared process keeps the model warm for 10 minutes (600 seconds) after
the last connection closes. The HTTP command keeps a connection open even
between requests. Stopping that command closes its port immediately. Set
`MEMORYPOINT_IDLE_SECONDS` to a positive integer to change that delay.
An active session waiting for confirmation counts as connected. If the
server fails, reconnect the client. Check the destination before resubmitting
a write whose result was lost. Memory Point never replays it automatically.

### Optional Streamable HTTP

Use this only for trusted local clients. The normal stdio command opens no
TCP port. To start an endpoint on the same machine, set a fresh secret in the
launching shell and keep the command running.

```sh
export MEMORYPOINT_HTTP_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
memorypoint mcp http --port 8765
```

Configure the client with `http://127.0.0.1:8765/mcp` and an
`Authorization: Bearer <token>` header using the same secret. Use the client's
secret settings. Keep the token out of command arguments, repositories and
logs. The default port is 8765. Only URL-safe letters, digits, underscores
and hyphens are accepted, with a minimum length of 32.

The endpoint uses the launching directory when the caller omits `cwd` or
passes `.` or `./`. Clients can supply a different existing absolute
directory. **The token grants the
operator's Memory Point access**, including the active confirmation policy.
Keep the endpoint private. Stop the command to close the listener and unset
`MEMORYPOINT_HTTP_TOKEN` when finished. To rotate access, start it again with
a new token.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The installer cannot find the client | Run the connection command from a terminal where the client's own command (`codex` or `claude`) is on `PATH`. |
| A shared source is missing | Check the portable project name, the store’s selectors and the registered local path in `memorypoint store list`. |
| A new session misses a rule | Run `memorypoint store list` to see active stores and paths. Run `memorypoint get_context` to inspect the stored context. Check the branch and scope. In Codex, review hook trust in `/hooks`, then start a new session to check delivery. |
| Saving is declined without a dialog | Check [desktop access](#confirmation) or allow MCP forms. In Codex, an active granular policy needs `mcp_elicitations = true`. A launcher or managed policy can override local settings. |
| A record shows `DO NOT TRUST` | Read the full record. A stored knowledge field changed outside the confirmation flow. Ask the agent to review the record and propose confirmation or correction. |

If you want MCP forms and use a granular policy in `~/.codex/config.toml`, enable its `mcp_elicitations` field and preserve your other choices. This complete top-level example enables MCP dialogs as the sole approval category.

```toml
approval_policy = { granular = { sandbox_approval = false, rules = false, mcp_elicitations = true, request_permissions = false, skill_approval = false } }
```

Restart Codex after changing the policy. When reporting a problem, include the operating system, client, Memory Point version, command and error message. Remove personal or project information from the output before posting. [Report an issue](https://github.com/MemoryPointLabs/memorypoint/issues)

## Existing projects

### From 2026.12.3

This release keeps record format 4. The contents of existing stores and
archives stay in place. If the installation uses a different directory name,
follow [Moving an existing installation](#moving-an-existing-installation)
first. The first search may take longer while the local index updates.
Repeat saved archive searches to obtain fresh references. Full record IDs remain valid.

The `memorypoint report` command and delivery receipts have been removed. Use
`memorypoint get_context path/to/file` to inspect current guidance. This cannot
reconstruct what a previous session received.

Upgrade everyone sharing a store before saving records with extraction evidence,
facts marked `source-stated`, or risks and procedures that omit previously
required fields. Older clients may reject these records. For a rollback, stop
the clients, preserve a copy of any newer work and restore the compatible store
snapshot if necessary.
Reinstall the original distribution from its saved installer and reconnect the
clients. Keep unfinished extraction work private until you resume on a compatible version.

## Update or uninstall

| Installation | Upgrade | Remove the Python tool |
| --- | --- | --- |
| uv | `uv tool upgrade memorypoint` | `uv tool uninstall memorypoint` |
| pip | `python -m pip install --upgrade memorypoint` | `python -m pip uninstall memorypoint` |

**After upgrading**, run the original connection command for each client, then start a new session. In Codex, review any changed hooks in `/hooks`.

**Before uninstalling**, run `memorypoint uninstall codex` or `memorypoint uninstall claude-code` for each client you connected. Then remove the Python tool using the matching command above. The user configuration and the records in each store stay on disk.

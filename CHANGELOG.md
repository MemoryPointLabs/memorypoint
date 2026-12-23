# Changelog

## 2026.12.10 · 2026-12-23

- Fix broken Cyrillic text in Linux confirmation windows and the desktop editor. On legacy X11 displays without Unicode fonts, automatic confirmation uses the client form.

## 2026.12.9 · 2026-12-23

- Add the Memory Point icon to the editor and confirmation windows, keep navigation visible on narrow screens and update the product description across packages and MCP.

## 2026.12.8 · 2026-12-23

- Save statements up to 2,000 characters long. **Upgrade all readers of a shared
  store before saving statements over 1,000 characters.** Older versions can
  reject further writes. Existing records need no conversion.
- Check the status and `applied` flag in MCP write results. Use `.` or `./`
  to refer to the project where the connection started.
- Review the destination of a change before editing. Batch cards start collapsed
  and open when a field needs correction. Scrolling preserves the selected store.
- Open confirmation windows from background Linux clients when Memory Point
  can identify the user's active desktop.
- Add [server.json](server.json) for clients that launch the local MCP server
  from PyPI over stdio.

## 2026.12.7 · 2026-12-22

This is the first public release of Memory Point.

- Save versioned decisions and rules in personal and shared stores.
- Apply project and file scopes across Codex CLI, Claude Code and MCP clients.
- Review proposals and compare record versions in the desktop editor.
- Search local documents with the multilingual model in `memorypoint-embeddings==1.0.0`.

See the [installation guide](docs/installation.md) for setup and migration.

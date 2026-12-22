"use strict";

// The Python distribution provides the CLI. This module exports installation details.
module.exports = Object.freeze({
  name: "memorypoint",
  description: "User-confirmed project rules and decisions for Codex CLI and Claude Code.",
  tagline: "Agents propose. Humans confirm. Git remembers.",
  distribution: "https://pypi.org/project/memorypoint/",
  install: "uv tool install memorypoint",
});

"use strict";

// The Python distribution provides the CLI. This module exports installation details.
module.exports = Object.freeze({
  name: "memorypoint",
  description: require("./package.json").description,
  tagline: "Long-term memory.",
  distribution: "https://pypi.org/project/memorypoint/",
  install: "uv tool install memorypoint",
});

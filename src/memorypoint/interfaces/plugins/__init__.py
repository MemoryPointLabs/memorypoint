"""Integrations with Claude Code and Codex: the plugin files."""

from .install import (
    CLIENT_TITLES,
    InstallError,
    MissingClient,
    PluginChange,
    files_version,
    install,
    prepare_install,
    uninstall,
    up_to_date,
)
from .plugin import plugin_files

__all__ = [
    "CLIENT_TITLES",
    "InstallError",
    "MissingClient",
    "PluginChange",
    "files_version",
    "install",
    "prepare_install",
    "plugin_files",
    "uninstall",
    "up_to_date",
]

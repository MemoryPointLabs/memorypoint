"""Resolve the caller's identity in the request directory."""

import getpass
import os
import shutil
import subprocess
from pathlib import Path

from memorypoint.domain.records.author import Author


def resolve_author(cwd: Path) -> Author:
    """Read effective Git settings only inside the caller's working tree."""
    username = getpass.getuser()
    git = shutil.which("git")
    if not git:
        return Author(username)
    repository = subprocess.run(
        [git, "rev-parse", "--is-inside-work-tree"],
        cwd=cwd,
        env={**os.environ, "LC_ALL": "C"},
        capture_output=True,
    )
    if repository.returncode:
        if repository.stderr.startswith(b"fatal: not a git repository"):
            return Author(username)
        raise ValueError(
            f"Cannot identify Git work tree at {cwd}: Git exited with "
            f"status {repository.returncode}."
        )
    if repository.stdout.strip() != b"true":
        return Author(username)

    config = subprocess.run(
        [git, "config", "--null", "--get-regexp", r"^user\.(name|email)$"],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
    )
    if config.returncode == 1:
        return Author(username)
    if config.returncode:
        raise ValueError(
            f"Cannot read Git author at {cwd}: Git exited with "
            f"status {config.returncode}."
        )
    # Git lists values in precedence order, with the effective value last.
    identity: dict[str, str | None] = {}
    for entry in config.stdout.removesuffix("\0").split("\0"):
        key, _, value = entry.partition("\n")
        identity[key] = value.strip() or None
    return Author(
        username,
        git_name=identity.get("user.name"),
        git_email=identity.get("user.email"),
    )

"""Track both branch and revision while a proposal awaits approval."""

import shutil
import subprocess
from pathlib import Path


def revision(directory: Path) -> list[str]:
    """Return an empty identity when Git or the checkout is absent."""
    identity: list[str] = []
    if not shutil.which("git"):
        return identity
    repository = subprocess.run(
        ["git", "-C", str(directory), "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
    )
    if repository.returncode:
        return identity
    for args in (
        ("symbolic-ref", "-q", "HEAD"),
        ("rev-parse", "--verify", "-q", "HEAD"),
    ):
        done = subprocess.run(
            ["git", "-C", str(directory), *args],
            capture_output=True,
            text=True,
        )
        if done.returncode not in (0, 1):
            done.check_returncode()
        identity.append(done.stdout.strip())
    return identity

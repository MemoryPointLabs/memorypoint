"""Find local X11 access for a Linux process started before desktop login."""

import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel, ConfigDict, ValidationError

from memorypoint.interfaces.logging import LogCollector

SESSION_FIELDS = (
    "Id",
    "User",
    "Class",
    "Type",
    "Seat",
    "Active",
    "Remote",
    "LockedHint",
    "Display",
)


@dataclass(frozen=True)
class X11Display:
    name: str
    authority: str


class _DesktopEnvironment(BaseModel):
    """Keep only the display fields from the user manager's JSON response."""

    model_config = ConfigDict(
        strict=True, cache_strings=False, hide_input_in_errors=True
    )

    DISPLAY: str
    XAUTHORITY: str
    XDG_SESSION_ID: str | None = None
    XDG_SESSION_TYPE: str | None = None


def discover_display(log: LogCollector) -> X11Display | None:
    """Respect an inherited DISPLAY, even one explicitly cleared for headless use."""
    if not sys.platform.startswith("linux") or "DISPLAY" in os.environ:
        return None

    started = perf_counter()
    try:
        return _local_display(os.getuid(), started + 1)
    except (OSError, subprocess.SubprocessError, UnicodeError, ValidationError):
        log.info("Desktop session lookup unavailable")
        return None
    finally:
        log.bind(gui_discovery_ms=round((perf_counter() - started) * 1000))


def _local_display(uid: int, deadline: float) -> X11Display | None:
    user = _properties(
        _run(
            deadline,
            "/usr/bin/loginctl",
            "show-user",
            str(uid),
            "--property=Sessions",
            "--property=Display",
            "--property=RuntimePath",
        )
    )
    sessions = user.get("Sessions", "").split()
    preferred = user.get("Display")
    runtime = user.get("RuntimePath", "")
    if not preferred or preferred not in sessions or not runtime.startswith("/"):
        return None

    session = _active_desktop(uid, sessions, deadline)
    if session is None or session["Id"] != preferred:
        return None

    # Text output quotes file names for a shell. JSON preserves the exact path.
    values = _DesktopEnvironment.model_validate_json(
        _run(
            deadline,
            "/usr/bin/systemctl",
            "--user",
            "--output=json",
            "show-environment",
            env={"XDG_RUNTIME_DIR": runtime},
        )
    )
    display = values.DISPLAY
    authority = values.XAUTHORITY
    # Wayland sessions can leave logind's Display empty while Xwayland serves Tk.
    if (
        not re.fullmatch(r":[0-9]+(?:\.[0-9]+)?", display)
        or session.get("Display") not in (None, "", display)
        or values.XDG_SESSION_ID not in (None, preferred)
        or values.XDG_SESSION_TYPE not in (None, session["Type"])
        or os.environ.get("XAUTHORITY", authority) != authority
        or not authority.startswith("/")
    ):
        return None
    info = Path(authority).stat()
    if info.st_uid != uid or not stat.S_ISREG(info.st_mode):
        return None
    return X11Display(display, authority)


def _active_desktop(
    uid: int, sessions: list[str], deadline: float
) -> dict[str, str] | None:
    # The manager's environment is shared, even with inactive desktops.
    output = _run(
        deadline,
        "/usr/bin/loginctl",
        "show-session",
        *sessions,
        *(f"--property={name}" for name in SESSION_FIELDS),
    )
    details = [_properties(block) for block in output.strip().split("\n\n")]
    if {item.get("Id") for item in details if item.get("Type")} != set(sessions):
        return None
    desktops = [item for item in details if item.get("Type") in ("x11", "wayland")]
    if len(desktops) != 1:
        return None
    session = desktops[0]
    if (
        session.get("User") != str(uid)
        or session.get("Class") != "user"
        or not session.get("Seat")
        or session.get("Active") != "yes"
        or session.get("Remote") != "no"
        or session.get("LockedHint") != "no"
    ):
        return None
    return session


def _run(deadline: float, *args: str, env: dict[str, str] | None = None) -> str:
    remaining = deadline - perf_counter()
    if remaining <= 0:
        raise TimeoutError
    result = subprocess.run(
        args,
        env=env or {},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=remaining,
        check=True,
    )
    return result.stdout.decode()


def _properties(output: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in output.splitlines() if "=" in line)

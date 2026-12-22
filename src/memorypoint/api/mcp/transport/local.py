"""Discover one user-local MCP runtime without importing MCP or the search stack."""

import getpass
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Connection
from pathlib import Path
from threading import Thread

from filelock import FileLock

from memorypoint import __version__

READY = b"ready"
DIAGNOSTIC = b"\x1e"
RUNTIME = "memorypoint.api.mcp.transport.runtime"
LOOPBACK = "127.0.0.1"
HTTP_PATH = "/mcp"
CONNECTION_ERRORS = (EOFError, AuthenticationError, OSError, RuntimeError, ValueError)


@dataclass(frozen=True)
class Opening:
    """Bind a transport to its own default directory before forwarding MCP frames."""

    cwd: str
    port: int | None = None
    token: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.cwd, str) or not Path(self.cwd).is_absolute():
            raise ValueError("MCP requires an absolute working directory")
        if self.port is None and self.token is None:
            return
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("MCP HTTP port must be between 1 and 65535")
        if not isinstance(self.token, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{32,}", self.token
        ):
            raise ValueError(
                "Set MEMORYPOINT_HTTP_TOKEN to a random URL-safe token "
                "of at least 32 characters"
            )


class Endpoint:
    """Separate incompatible installs, user settings and authorship environments."""

    def __init__(self) -> None:
        settings = {
            "XDG_CONFIG_HOME",
            "XDG_DATA_HOME",
            "XDG_CACHE_HOME",
            "DISPLAY",
            "XAUTHORITY",
            "WAYLAND_DISPLAY",
            "LANGUAGE",
            "LANG",
            "LOCALAPPDATA",
        }
        environment = {
            key: text
            for key, text in os.environ.items()
            if key in settings or key.startswith(("GIT_", "MEMORYPOINT_"))
        }
        identity = json.dumps(
            [
                __version__,
                __file__,
                sys.executable,
                str(Path.home()),
                getpass.getuser(),
                shutil.which("git"),
                environment,
            ],
            sort_keys=True,
        )
        profile = hashlib.sha256(identity.encode()).hexdigest()[:32]
        self.idle_seconds = int(os.environ.get("MEMORYPOINT_IDLE_SECONDS", "600"))
        if self.idle_seconds < 1:
            raise ValueError("MEMORYPOINT_IDLE_SECONDS must be a positive integer")
        self.key: bytes | None = None
        if sys.platform == "win32":
            directory = Path(os.environ["LOCALAPPDATA"]) / "MemoryPoint" / "runtime"
            directory.mkdir(parents=True, exist_ok=True)
            self.address = rf"\\.\pipe\memorypoint-{profile}"
        else:
            directory = Path("/tmp") / f"memorypoint-{os.getuid()}"
            directory.mkdir(mode=0o700, exist_ok=True)
            info = directory.lstat()
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
            ):
                raise PermissionError(
                    f"Expected a private user directory at {directory}"
                )
            self.address = str(directory / f"{profile}.sock")
        self.lock = FileLock(directory / f"{profile}.lock")
        if sys.platform == "win32":
            # A Windows pipe name alone is not scoped to the account.
            secret = directory / "pipe.key"
            with FileLock(directory / "pipe.lock"):
                if not secret.exists():
                    secret.write_bytes(os.urandom(32))
                self.key = secret.read_bytes()
                if len(self.key) != 32:
                    raise ValueError(f"Invalid local MCP key at {secret}")

    def attach(self, opening: Opening) -> Connection:
        """Coordinate startup with idle shutdown. Never replay an MCP request."""
        with self.lock:
            try:
                channel = Client(self.address, authkey=self.key)
            except (FileNotFoundError, ConnectionRefusedError):
                if sys.platform != "win32":
                    Path(self.address).unlink(missing_ok=True)
                self._start()
                channel = Client(self.address, authkey=self.key)
            try:
                channel.send_bytes(json.dumps(asdict(opening)).encode())
                status = channel.recv_bytes()
                if status != READY:
                    raise RuntimeError(status.removeprefix(DIAGNOSTIC).decode().strip())
                return channel
            except BaseException:
                channel.close()
                raise

    def _start(self) -> None:
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.DETACHED_PROCESS
        child = subprocess.Popen(
            [sys.executable, "-I", "-m", RUNTIME],
            cwd=Path(sys.executable).parent,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            creationflags=flags,
        )
        assert child.stdout
        with child.stdout:
            if child.stdout.readline().strip() != READY:
                raise RuntimeError(
                    f"Could not start Memory Point MCP runtime (exit {child.wait()})"
                )


def _forward_input(channel: Connection) -> None:
    # A blocked reader must not hold the interpreter's stdin lock during exit.
    with os.fdopen(os.dup(0), "rb") as stream:
        for line in stream:
            channel.send_bytes(line)
        channel.send_bytes(b"")


def connect(*, port: int | None) -> None:
    """Forward stdio frames or hold a local HTTP listener open on the given port."""
    token = os.environ.pop("MEMORYPOINT_HTTP_TOKEN", None)
    opening = Opening(str(Path.cwd()), port, token if port is not None else None)
    with Endpoint().attach(opening) as channel:
        if opening.port is None:
            Thread(target=_forward_input, args=(channel,), daemon=True).start()
        else:
            print(
                f"Memory Point MCP listening on "
                f"http://{LOOPBACK}:{opening.port}{HTTP_PATH}",
                file=sys.stderr,
                flush=True,
            )
        while frame := channel.recv_bytes():
            if frame.startswith(DIAGNOSTIC):
                sys.stderr.buffer.write(frame[len(DIAGNOSTIC) :])
                sys.stderr.buffer.flush()
            else:
                sys.stdout.buffer.write(frame)
                sys.stdout.buffer.flush()

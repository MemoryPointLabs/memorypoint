"""Own one search runtime and a separate MCP session for each local connection."""

import io
import json
from multiprocessing import AuthenticationError
from multiprocessing.connection import Connection, Listener
from pathlib import Path
from queue import Empty, Queue
from threading import Lock, Thread

import anyio
from filelock import Timeout
from mcp.server.runner import serve_loop
from mcp.server.stdio import stdio_server

from memorypoint import application
from memorypoint.api.mcp.server import create_server

from .local import DIAGNOSTIC, READY, Endpoint, Opening


class Wire(io.StringIO):
    """Expose byte frames as explicit SDK streams, leaving process stdio untouched."""

    def __init__(self, channel: Connection) -> None:
        super().__init__()
        self.channel = channel
        self.sending = Lock()

    def readline(self, size: int | None = -1) -> str:  # type: ignore[override]
        try:
            return self.channel.recv_bytes().decode(errors="replace")
        except (EOFError, ConnectionResetError):
            return ""

    def write(self, text: str, /) -> int:
        self._send(text.encode())
        return len(text)

    def diagnostic(self, line: str) -> None:
        self._send(DIAGNOSTIC + line.encode())

    def _send(self, frame: bytes) -> None:
        # The SDK writer and the request pipeline run on different threads.
        with self.sending:
            self.channel.send_bytes(frame)


async def serve(channel: Connection, archives: application.ArchiveSession) -> None:
    """Bind defaults only for this connection. The protocol owns client identity."""
    fields: object = json.loads(channel.recv_bytes())
    if not isinstance(fields, dict):
        raise ValueError("Expected an MCP connection description")
    opening = Opening(**fields)
    start = Path(opening.cwd)
    wire = Wire(channel)
    with archives.watch(start) as observe:
        server = create_server(start, Path.home(), observe, wire.diagnostic)
        if opening.port is not None:
            from .http import serve_http

            assert opening.token is not None
            await serve_http(server, channel, opening.port, opening.token)
            return
        stream = anyio.wrap_file(wire)
        async with stdio_server(stdin=stream, stdout=stream) as (read, write):
            channel.send_bytes(READY)
            await serve_loop(
                server,
                read,
                write,
                lifespan_state={},
                init_options=server.create_initialization_options(),
            )


class Runtime:
    """Count accepted connections until their last operation finishes."""

    def __init__(self) -> None:
        self.archives = application.ArchiveSession(Path.home())
        self.events: Queue[Connection | OSError | None] = Queue()

    def accept(self, listener: Listener) -> None:
        while True:
            try:
                channel = listener.accept()
            except (EOFError, AuthenticationError, ConnectionResetError):
                continue
            except OSError as error:
                self.events.put(error)
                return
            self.events.put(channel)

    def session(self, channel: Connection) -> None:
        try:
            with channel:
                try:
                    anyio.run(serve, channel, self.archives)
                except Exception as error:
                    message = f"MCP session failed ({type(error).__name__})"
                    if isinstance(error, OSError):
                        message += f": {error}"
                    channel.send_bytes(DIAGNOSTIC + (message + "\n").encode())
                else:
                    channel.send_bytes(b"")
        except (BrokenPipeError, ConnectionResetError, EOFError):
            # A client may close its pipes instead of waiting for the final frame.
            return
        finally:
            self.events.put(None)

    def run(self, endpoint: Endpoint) -> None:
        """Release the listener under the same lock used by arriving clients."""
        with Listener(endpoint.address, authkey=endpoint.key) as listener:
            Thread(target=self.accept, args=(listener,), daemon=True).start()
            print(READY.decode(), flush=True)
            active = 0
            while True:
                try:
                    event = self.events.get(
                        timeout=None if active else endpoint.idle_seconds
                    )
                except Empty:
                    try:
                        with endpoint.lock.acquire(timeout=0):
                            if self.events.empty():
                                listener.close()
                                return
                    except Timeout:
                        # An opener holds the lock until its session is ready.
                        continue
                else:
                    if isinstance(event, OSError):
                        raise event
                    if event is None:
                        active -= 1
                    else:
                        active += 1
                        Thread(target=self.session, args=(event,), daemon=True).start()


if __name__ == "__main__":
    runtime = Runtime()
    runtime.archives.start()
    try:
        runtime.run(Endpoint())
    finally:
        runtime.archives.close()

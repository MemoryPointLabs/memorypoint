"""Opt-in, authenticated loopback access to the shared MCP runtime."""

import secrets
import socket
from multiprocessing.connection import Connection
from typing import Any

import anyio
import uvicorn
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import Receive, Scope, Send

from .local import HTTP_PATH, LOOPBACK, READY


async def serve_http(
    server: Server[Any], channel: Connection, port: int, token: str
) -> None:
    """Serve independent MCP sessions only while the local operator stays connected."""
    authority = f"{LOOPBACK}:{port}"
    security = TransportSecuritySettings(
        allowed_hosts=[authority], allowed_origins=[f"http://{authority}"]
    )
    sessions = StreamableHTTPSessionManager(app=server, security_settings=security)
    bearer = f"Bearer {token}".encode()

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        headers = Headers(scope=scope)
        origins = headers.getlist("origin")
        credentials = headers.getlist("authorization")
        if scope["path"] != HTTP_PATH:
            response = Response(status_code=404)
        elif headers.getlist("host") != security.allowed_hosts or (
            origins and origins != security.allowed_origins
        ):
            response = Response(status_code=403)
        elif len(credentials) != 1 or not secrets.compare_digest(
            credentials[0].encode("latin-1"), bearer
        ):
            response = Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
        else:
            await sessions.handle_request(scope, receive, send)
            return
        await response(scope, receive, send)

    config = uvicorn.Config(
        app,
        host=LOOPBACK,
        port=port,
        http="h11",
        ws="none",
        lifespan="off",
        log_config=None,
        access_log=False,
        proxy_headers=False,
    )
    http = uvicorn.Server(config)
    # Bind explicitly so a port conflict cannot terminate other MCP sessions.
    with socket.socket() as listener:
        listener.bind((LOOPBACK, port))
        async with sessions.run(), anyio.create_task_group() as tasks:
            tasks.start_soon(http.serve, [listener])
            while not http.started:
                await anyio.sleep(0.01)
            channel.send_bytes(READY)
            while not channel.poll():
                await anyio.sleep(0.25)
            http.should_exit = True

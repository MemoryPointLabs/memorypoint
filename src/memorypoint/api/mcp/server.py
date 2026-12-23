"""Register tools and serialize calls per MCP session."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

import anyio
import mcp_types as types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.session import ServerSession

from memorypoint import __version__
from memorypoint.api.rendering.changes import change_text
from memorypoint.api.rendering.confirmation import rejection_text
from memorypoint.application.confirmation.models import RejectedConfirmation
from memorypoint.application.records.results import DraftResult, MetadataResult
from memorypoint.application.request.context import RequestContext
from memorypoint.application.request.pipeline import EXPECTED_ERRORS, RequestPipeline

from .rendering.changes import failure_receipt, metadata_text, write_receipt
from .schemas import ANNOTATIONS, SCHEMAS
from .texts import DESCRIPTIONS, INSTRUCTIONS
from .tools import call_tool

Context = ServerRequestContext[Any]


class Adapter:
    """Serialize tool calls while binding each confirmation to its own MCP request."""

    def __init__(
        self,
        start: Path,
        home: Path,
        observe: Callable[[RequestContext[object]], None],
        diagnostic: Callable[[str], None],
    ) -> None:
        self.observe = observe
        self.diagnostic = diagnostic
        self.start = start
        self.home = home
        self.locks: WeakKeyDictionary[ServerSession, anyio.Lock] = WeakKeyDictionary()

    async def list_tools(
        self, ctx: Context, params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        tools = []
        for name, description in DESCRIPTIONS.items():
            meta = None
            # Loaded at once in Claude Code, without a tool search.
            if name == "get_context":
                meta = {"anthropic/alwaysLoad": True}
            schema = {"type": "object", **SCHEMAS[name]}
            tools.append(
                types.Tool(
                    name=name,
                    description=description,
                    input_schema=schema,
                    annotations=ANNOTATIONS[name],
                    _meta=meta,
                )
            )
        return types.ListToolsResult(tools=tools)

    async def call_tool(
        self, ctx: Context, params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        client_params = ctx.session.client_params
        client = client_params.client_info.name if client_params else None
        try:
            with RequestPipeline("mcp", client, self.observe, self.diagnostic) as call:
                if ctx.session not in self.locks:
                    self.locks[ctx.session] = anyio.Lock()
                async with self.locks[ctx.session]:
                    body = await anyio.to_thread.run_sync(
                        call_tool, self.start, self.home, call, ctx, params
                    )
                return _result(body)
        except Exception as error:
            if isinstance(error, RejectedConfirmation):
                message = rejection_text(error)
            elif isinstance(error, EXPECTED_ERRORS):
                message = str(error)
            else:
                message = (
                    f"Internal error: {type(error).__name__}: {error}. "
                    "This is a Memory Point bug; tell the user.\n"
                )
            return types.CallToolResult(
                content=[types.TextContent(text=message)],
                structured_content=failure_receipt(params.name, error),
                is_error=True,
            )


def create_server(
    start: Path,
    home: Path,
    observe: Callable[[RequestContext[object]], None],
    diagnostic: Callable[[str], None],
) -> Server[Any]:
    adapter = Adapter(start, home, observe, diagnostic)
    return Server(
        "memorypoint",
        version=__version__,
        instructions=INSTRUCTIONS,
        on_list_tools=adapter.list_tools,
        on_call_tool=adapter.call_tool,
    )


def _result(
    body: str | dict[str, object] | DraftResult | MetadataResult,
) -> types.CallToolResult:
    if isinstance(body, str):
        return types.CallToolResult(
            content=[types.TextContent(text=body)], is_error=False
        )
    if isinstance(body, dict):
        text = json.dumps(body, ensure_ascii=False)
        structured = body
    else:
        text = (
            metadata_text(body)
            if isinstance(body, MetadataResult)
            else change_text(body)
        )
        structured = write_receipt(body)
    return types.CallToolResult(
        content=[types.TextContent(text=text)],
        structured_content=structured,
        is_error=False,
    )

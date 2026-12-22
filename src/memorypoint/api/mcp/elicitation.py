"""Send a confirmation form on the current client session."""

from typing import Any

import anyio
from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp_types import REQUEST_TIMEOUT

from memorypoint.api.rendering.confirmation import Window
from memorypoint.application.confirmation.models import Answer
from memorypoint.application.request import ConfirmationError

Context = ServerRequestContext[Any]
FORM_TIMEOUT = 300


async def elicit(request: Context, window: Window) -> Answer:
    """Request one decision on this session. A form without options asks for text."""
    try:
        with anyio.move_on_after(FORM_TIMEOUT) as wait:
            result = await request.session.elicit_form(
                window.heading, _schema(window), request.request_id
            )
    except (MCPError, TimeoutError) as error:
        if isinstance(error, MCPError) and error.code == REQUEST_TIMEOUT:
            return Answer("timeout")
        raise ConfirmationError(
            f"Not applied: {window.heading.splitlines()[0].rstrip('.')}. "
            "The MCP confirmation request failed; no approval was received. "
            "Check the client elicitation settings before trying again.\n",
            "confirmation_failed",
        ) from error
    if wait.cancel_called or anyio.current_time() >= wait.deadline:
        return Answer("timeout")
    # Clients can decline automatically without showing the question to anyone.
    if result.action == "decline":
        return Answer("decline")
    if result.action == "cancel":
        return Answer("close")
    content = result.content
    if content is None:
        return Answer("invalid", "the client accepted the form without content")
    option = content.get("answer") if window.options else "other"
    allowed = window.options or ("other",)
    if not isinstance(option, str) or option not in allowed:
        return Answer(
            "invalid",
            f"the client returned answer {option!r}; expected {', '.join(allowed)}",
        )
    text = content.get("text", "")
    if not isinstance(text, str) or (not window.options and "text" not in content):
        return Answer("invalid", "the client did not return the required text string")
    return Answer(option, text)


def _schema(window: Window) -> dict[str, Any]:
    """Encode the proposal once across the message, field title and description."""
    name = "answer" if window.options else "text"
    field: dict[str, object] = {"type": "string", "title": window.title}
    details = "\n\n".join(filter(None, (window.details, window.evidence)))
    if details:
        field["description"] = "\n" + details
    if window.options:
        field["oneOf"] = [
            {"const": option, "title": label}
            for option, label in window.options.items()
        ]
    return {"type": "object", "properties": {name: field}, "required": [name]}

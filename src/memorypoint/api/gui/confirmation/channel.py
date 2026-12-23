"""One private, short-lived desktop editor per direct confirmation."""

import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from subprocess import DEVNULL
from time import perf_counter
from typing import LiteralString

import anyio
from anyio.abc import Process
from anyio.streams.buffered import BufferedByteReceiveStream

from memorypoint.api.rendering.changes import change_text
from memorypoint.api.rendering.confirmation import Window, window_for
from memorypoint.application.confirmation.models import (
    Answer,
    ConfirmationRequest,
)
from memorypoint.application.records.results import InvalidRevision
from memorypoint.application.request import (
    CommandError,
    ConfirmationError,
    CorrectionError,
)
from memorypoint.application.request.pipeline import RequestPipeline
from memorypoint.domain.records.json import JSONValue, json_value

STARTUP_TIMEOUT = 10
# Only these fixed descriptions may reach diagnostics or the MCP error.
STARTUP_STAGES: dict[str, LiteralString] = {
    "tk": "initializing Tk",
    "building": "building the editor",
    "layout": "waiting for the window to appear",
    "layout_busy": "waiting for the window to appear (repeated layout changes)",
}


def ask_gui(call: RequestPipeline, request: ConfirmationRequest) -> Answer | None:
    """Return None only when the desktop was unavailable before presentation."""
    env = None
    if display := request.x11_display:
        env = {**os.environ, "DISPLAY": display.name, "XAUTHORITY": display.authority}
    elif sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        call.log.info("Desktop unavailable without DISPLAY")
        return None
    answer = anyio.from_thread.run(_dialog, call, window_for(request), env)
    anyio.from_thread.check_cancelled()
    return answer


def _failure(call: RequestPipeline, reason: LiteralString) -> ConfirmationError:
    call.log.error(reason)
    return ConfirmationError(f"{reason}. Nothing saved.", "confirmation_failed")


async def _message(
    call: RequestPipeline,
    stream: BufferedByteReceiveStream,
    stage: LiteralString = "waiting for a decision",
) -> JSONValue:
    """Preserve any decision that arrives in the same read as the ready signal."""
    try:
        line = await stream.receive_until(b"\n", sys.maxsize)
        reply = json_value(json.loads(line), "desktop reply")
    except (ValueError, anyio.IncompleteRead) as exc:
        raise _failure(
            call, "Incomplete or invalid desktop reply while " + stage
        ) from exc
    if reply == "callback_failed":
        raise _failure(call, "A Tk callback failed while " + stage)
    if reply == "tk_error":
        raise _failure(call, "Tcl/Tk error while " + stage)
    return reply


async def _dialog(
    call: RequestPipeline, window: Window, env: dict[str, str] | None
) -> Answer | None:
    # Isolate Python imports from the opened project. Card contents travel only
    # over these pipes, never as command arguments or diagnostic output.
    call.log.bind(gui_cards=len(window.cards))
    call.log.debug("Starting desktop editor")
    async with await anyio.open_process(
        [sys.executable, "-I", "-m", "memorypoint.api.gui.confirmation"],
        cwd=Path(sys.executable).parent,
        env=env,
        stderr=DEVNULL,
    ) as child:
        try:
            return await _exchange(call, window, child)
        except (anyio.BrokenResourceError, ConnectionError) as exc:
            raise _failure(call, "The Memory Point editor connection broke") from exc
        finally:
            # Closing the pipes alone cannot stop a blocked Tk event loop.
            if child.returncode is None:
                child.kill()


async def _start(
    call: RequestPipeline,
    child: Process,
    messages: BufferedByteReceiveStream,
    prompt: bytes,
) -> bool:
    """Keep one deadline for sending the proposal and receiving the first map."""
    assert child.stdin
    stage: LiteralString = "sending the proposal"
    started = perf_counter()
    try:
        with anyio.fail_after(STARTUP_TIMEOUT):
            await child.stdin.send(prompt)
            stage = "waiting for the editor process"
            while True:
                status = await _message(call, messages, stage)
                if status == "ready":
                    call.log.debug("Desktop window displayed")
                    return True
                if status == "unavailable" and await child.wait() == 0:
                    call.log.info("Desktop unavailable while " + stage)
                    return False
                if not isinstance(status, str) or status not in STARTUP_STAGES:
                    raise _failure(call, "Invalid desktop startup reply while " + stage)
                stage = STARTUP_STAGES[status]
                call.log.debug("Desktop editor: " + stage)
    except TimeoutError as exc:
        call.log.error("Desktop startup timed out while " + stage)
        raise ConfirmationError(
            f"The Memory Point editor did not open within {STARTUP_TIMEOUT} seconds. "
            f"Timed out while {stage}. "
            "Nothing saved. Do not retry unless the user asks.",
            "confirmation_failed",
        ) from exc
    finally:
        call.log.bind(gui_startup_ms=round((perf_counter() - started) * 1000))


async def _exchange(
    call: RequestPipeline, window: Window, child: Process
) -> Answer | None:
    assert child.stdin and child.stdout
    messages = BufferedByteReceiveStream(child.stdout)
    prompt = {
        "scale": window.scale,
        "action": window.text,
        "destination": window.destination,
        "button": window.options["approve"],
        "summary": window.summary,
        "evidence": window.evidence,
        "project": window.project,
        "root": window.root,
        "store": window.store,
        "stores": window.stores,
        "cards": [asdict(card) for card in window.cards],
    }
    if not await _start(call, child, messages, (json.dumps(prompt) + "\n").encode()):
        return None

    valid = True
    while True:
        reply = await _message(call, messages)
        if not window.revise:
            break
        if reply == "invalid_input":
            valid = False
            call.log.count(gui_input_errors=1)
            call.log.warning("Desktop form contains invalid input")
            continue
        if not isinstance(reply, dict):
            break
        store, edits = reply.get("store"), reply.get("edits")
        if not isinstance(store, str) or not isinstance(edits, list):
            return Answer("invalid", "expected destination and edits")
        changes = tuple(card for card in edits if isinstance(card, dict))
        if len(changes) != len(edits) or len(edits) != len(window.cards):
            return Answer("invalid", "expected changed fields per card")
        try:
            preview = await anyio.to_thread.run_sync(window.revise, store, changes)
        except CommandError as exc:
            call.log.count(gui_revision_errors=1)
            call.log.warning("Desktop revision rejected during validation")
            valid = False
            response: dict[str, object] = {
                "error": change_text(exc.issue)
                if isinstance(exc, InvalidRevision)
                else str(exc)
            }
            if isinstance(exc, CorrectionError):
                response["index"] = exc.index
        else:
            valid = True
            response = {"summary": preview}
        await child.stdin.send((json.dumps(response) + "\n").encode())

    if reply in ("approve", "timeout") and not valid:
        return Answer("invalid", "corrections were not validated")
    if reply not in ("approve", "cancel", "timeout") or await child.wait() != 0:
        return Answer("invalid", "the editor did not finish a valid decision")
    return Answer(str(reply))

"""User confirmation policy and locked revalidation for record changes."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from time import perf_counter

from memorypoint.application.extraction.publication import Publication
from memorypoint.application.request import CommandError, errors_text
from memorypoint.application.request.context import RequestContext
from memorypoint.domain.records.models import Record
from memorypoint.domain.workspace.models import Store
from memorypoint.domain.workspace.preferences import ConfirmationMode
from memorypoint.interfaces.desktop import discover_display
from memorypoint.interfaces.logging import LogCollector
from memorypoint.interfaces.storage.filesystem import directory_lock
from memorypoint.interfaces.storage.records import read_records, recover_records
from memorypoint.interfaces.storage.stores import store_checkout

from .models import (
    Answer,
    Change,
    ConfirmationRequest,
    Corrections,
    RejectedConfirmation,
)


def confirm(
    ctx: RequestContext[object],
    log: LogCollector,
    request: ConfirmationRequest,
    store: Store | None = None,
    publication: Publication | None = None,
    *,
    expected_checkout: list[str] | None = None,
) -> Answer:
    """Accept only an offered choice for this exact proposal and destination."""
    checkout = store_checkout(store) if store else None
    if expected_checkout is not None and checkout != expected_checkout:
        raise CommandError("The destination changed. Reload the editor catalog.")
    mode = ctx.workspace.confirmation
    if expected_checkout is not None:
        mode = ConfirmationMode.GUI
    elif request.change is None:
        # The follow-up to "Request changes" needs free text from the user.
        mode = ConfirmationMode.ELICITATION
    elif mode == ConfirmationMode.AGENT:
        deleting = (
            isinstance(request.change, Change) and request.change.action == "delete"
        )
        if not deleting and "approve" in request.choices:
            log.info("Accepted by agent policy")
            return Answer("approve", checkout=checkout, confirmation="agent")
        mode = ConfirmationMode.AUTO
    if store:
        project = ctx.project.name or ctx.project.root.name or ctx.project.root.anchor
        request = replace(
            request,
            scope_keys=ctx.project.scope_keys,
            project_key=ctx.project.key,
            project=project,
            root=ctx.project.root,
            store=store.name,
            stores=request.stores or (store.name,),
        )
        if request.revise:
            revise = request.revise

            def preview(name: str, changes: Corrections) -> ConfirmationRequest:
                """Keep the validated proposal and checkout together across channels."""
                nonlocal checkout, request
                if name not in request.stores:
                    raise CommandError(
                        f"Cannot select store {name!r} for this operation."
                    )
                target = ctx.workspace.available[name]
                identity = checkout if name == request.store else store_checkout(target)
                revised = revise(name, changes)
                request = replace(
                    request,
                    change=revised.change,
                    records=revised.records,
                    store=name,
                    language=target.language,
                )
                checkout = identity
                return request

            request = replace(request, revise=preview)
    if publication:
        request = replace(request, evidence=publication.evidence.display)
    choices = (
        (ConfirmationMode.GUI, ConfirmationMode.ELICITATION)
        if mode == ConfirmationMode.AUTO
        else (mode,)
    )
    log.info("Direct confirmation requested")
    started = perf_counter()
    try:
        answer = None
        for channel in choices:
            ask = ctx.channels.get(channel)
            if ask is None:
                continue
            prompt = request
            if channel == ConfirmationMode.GUI:
                prompt = replace(
                    request,
                    scale=ctx.workspace.confirmation_window_scale,
                    x11_display=discover_display(log) if ctx.source == "mcp" else None,
                )
            reply = ask(prompt)
            if reply is None:
                continue
            answer = reply
            if answer.option != "timeout":
                break
    finally:
        log.confirmation_wait(perf_counter() - started)

    if answer is None:
        raise RejectedConfirmation(request, mode, "unavailable")
    if answer.option == "timeout":
        raise RejectedConfirmation(request, mode, "timeout")
    if answer.option == "decline":
        raise RejectedConfirmation(request, mode, "declined")
    if answer.option == "close":
        raise RejectedConfirmation(request, mode, "cancelled")
    if answer.option not in request.choices:
        detail = answer.text if answer.option == "invalid" else ""
        raise RejectedConfirmation(request, mode, "invalid_confirmation", detail)
    log.info("Direct answer received")
    return replace(
        answer, checkout=checkout, require_active=expected_checkout is not None
    )


@contextmanager
def writing(
    ctx: RequestContext[object],
    log: LogCollector,
    answer: Answer,
    store: Store,
    publication: Publication | None = None,
) -> Iterator[list[Record]]:
    """Recheck authorization and destination while holding both write locks."""
    if answer.option != "approve":
        raise CommandError(f"Write to {store.name} requires approval.")
    with ctx.user.locked(), directory_lock(store.directory):
        current = ctx.open_workspace()
        if (
            answer.confirmation == "agent"
            and current.confirmation != ConfirmationMode.AGENT
        ):
            raise CommandError(
                f"Not applied: agent mode was disabled before writing to {store.name}."
            )
        if (
            current.available.get(store.name) != store
            or (answer.require_active and current.stores.get(store.name) != store)
            or current.project != ctx.project
            or answer.checkout != store_checkout(store)
        ):
            raise CommandError(
                f"Not applied: destination {store.name}, project or checkout "
                "changed during confirmation."
            )
        recover_records(store)
        records, damaged = read_records(store)
        if damaged:
            raise CommandError(errors_text(damaged))
        log.info("Confirmed destination rechecked under lock")
        if publication:
            publication.verify(ctx, store, current.archives.for_store(store.name))
        yield records

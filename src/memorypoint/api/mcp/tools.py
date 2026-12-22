"""Map each tool to one operation and encode the returned value."""

from functools import partial
from pathlib import Path

import anyio
import mcp_types as types

from memorypoint import application
from memorypoint.api.gui.confirmation.channel import ask_gui
from memorypoint.api.rendering.changes import change_text
from memorypoint.api.rendering.confirmation import window_for
from memorypoint.api.rendering.context import context_text
from memorypoint.api.rendering.record import records_text
from memorypoint.api.rendering.warnings import warning_texts
from memorypoint.application.confirmation.models import (
    Answer,
    Channels,
    ConfirmationMode,
    ConfirmationRequest,
)
from memorypoint.application.context.models import GetContextParams
from memorypoint.application.records.models import (
    EditRecordParams,
    FieldResult,
    GetRecordFormParams,
    GetRecordParams,
    SaveRecordParams,
)
from memorypoint.application.records.results import MetadataResult
from memorypoint.application.request import CommandError
from memorypoint.application.request.pipeline import RequestPipeline
from memorypoint.application.search.models import SearchRecordsParams

from .arguments import Arguments
from .elicitation import Context, elicit
from .rendering.changes import metadata_text
from .rendering.form import form_text
from .rendering.search import search_text
from .schemas import SCHEMAS


def call_tool(
    start: Path,
    home: Path,
    call: RequestPipeline,
    request: Context,
    params: types.CallToolRequestParams,
) -> str | dict[str, object]:
    raw = params.arguments or {}
    call.log.parameters(argument_count=len(raw))
    name = params.name
    if name not in SCHEMAS:
        raise CommandError(f"Unknown tool: {name}.\n")
    call.log.operation = name
    args = Arguments(name, raw)
    cwd = Path(args.text("cwd", str(start)))
    if name == "get_context":
        delivery = call.run(
            application.get_context,
            GetContextParams(paths=args.strings("paths")),
            cwd=cwd,
            home=home,
        )
        return context_text(delivery)

    store = args.text("store") if "store" in raw else None
    if name == "get_record":
        selection = GetRecordParams(
            ids=args.strings("ids"),
            details=args.flag("details"),
            history=args.flag("history"),
            as_of=args.text("as_of") if "as_of" in raw else None,
            known_at=args.text("known_at") if "known_at" in raw else None,
            fields=args.strings("fields") if "fields" in raw else None,
            store=store,
        )
        records = call.run(application.get_record, selection, cwd=cwd, home=home)
        if isinstance(records, FieldResult):
            return {
                "records": [
                    {
                        "id": item.id,
                        "fields": item.fields,
                        "warnings": warning_texts(item.warnings),
                    }
                    for item in records.records
                ],
                "problems": list(records.problems),
            }
        return records_text(records)
    if name == "search_records":
        offset = raw.get("archive_offset", 0)
        if type(offset) is not int:
            raise CommandError("archive_offset must be an integer.")
        search = SearchRecordsParams(
            query=args.text("query"),
            kinds=args.strings("kinds"),
            states=args.strings("states"),
            archive_offset=offset,
            store=store,
        )
        return search_text(
            call.run(application.search_records, search, cwd=cwd, home=home)
        )
    if name == "get_record_form":
        forms = GetRecordFormParams(kinds=args.strings("kinds"), store=store)
        form = call.run(application.get_record_form, forms, cwd=cwd, home=home)
        return form_text(form)

    def ask_mcp(proposal: ConfirmationRequest) -> Answer | None:
        capabilities = request.session.client_capabilities
        if capabilities is None or capabilities.elicitation is None:
            return None
        answer = anyio.from_thread.run(elicit, request, window_for(proposal))
        anyio.from_thread.check_cancelled()
        return answer

    channels: Channels = {
        ConfirmationMode.GUI: partial(ask_gui, call),
        ConfirmationMode.ELICITATION: ask_mcp,
    }
    if name == "save_record":
        proposal = SaveRecordParams(record=args.proposal("record"), store=store)
        return change_text(
            call.run(
                application.save_record,
                proposal,
                cwd=cwd,
                home=home,
                channels=channels,
            )
        )
    if name == "edit_record":
        edit = EditRecordParams(edit=args.proposal("edit"), store=store)
        edit_result = call.run(
            application.edit_record, edit, cwd=cwd, home=home, channels=channels
        )
        if isinstance(edit_result, MetadataResult):
            return metadata_text(edit_result)
        return change_text(edit_result)
    raise AssertionError(f"Unhandled tool {name}")

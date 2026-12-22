"""Archive bindings and extraction commands."""

import argparse
from pathlib import Path

from memorypoint import application
from memorypoint.application.archive_models import (
    ConnectArchiveParams,
    DisconnectArchiveParams,
)
from memorypoint.application.extraction.models import ExtractionParams
from memorypoint.application.request.pipeline import RequestPipeline

from .output import archive_text, extraction_json


def register(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    extract = actions.add_parser(
        "extract", help="Get local instructions and new archive files, or resume by ID"
    )
    extract.add_argument("job", nargs="?", help="Existing extraction ID")
    complete = actions.add_parser("complete", help="Finish one archive extraction")
    complete.add_argument("job", help="Extraction ID from the manifest filename")
    for command in (extract, complete):
        command.add_argument("--store", help="Select a specific store")
    attach = actions.add_parser("connect")
    attach.add_argument("path", type=Path)
    attach.add_argument("--name", help="Stable local name, defaults to the folder name")
    detach = actions.add_parser("disconnect")
    detach.add_argument("name")
    for action in (attach, detach):
        action.add_argument("--store", required=True)


def run(call: RequestPipeline, args: argparse.Namespace) -> str:
    if args.action == "connect":
        # Preserve symlinks for the application's source check.
        connection = ConnectArchiveParams(
            store=args.store, path=args.path.expanduser().absolute(), alias=args.name
        )
        return archive_text(call.run(application.connect_archive, connection))
    if args.action == "disconnect":
        removal = DisconnectArchiveParams(store=args.store, alias=args.name)
        return archive_text(call.run(application.disconnect_archive, removal))
    if args.action in ("extract", "complete"):
        operation = (
            application.extract_archive
            if args.action == "extract"
            else application.complete_archive
        )
        call.log.operation = operation.__name__
        params = ExtractionParams(job=args.job, store=args.store)
        return extraction_json(call.run(operation, params))
    raise AssertionError(f"Unhandled archive action {args.action}")

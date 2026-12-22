"""Store subcommands and their application inputs."""

import argparse
from pathlib import Path

from memorypoint import application
from memorypoint.application.request.pipeline import RequestPipeline
from memorypoint.application.stores_models import (
    ConnectStoreParams,
    CreateStoreParams,
    DisconnectStoreParams,
    StoreOptions,
    UpdateStoreParams,
)

from .output import inventory_json, store_text


def register(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser(
        "list", help="List known stores and their status in this directory"
    )
    create = actions.add_parser("create", help="Create and connect a store")
    create.add_argument(
        "name",
        nargs="?",
        help="Defaults to the project folder name for an embedded store",
    )
    create.add_argument(
        "--path",
        type=Path,
        help="Standalone store directory (default: the project's .memorypoint/)",
    )
    create.add_argument(
        "--project", help="Portable name for an embedded store's project, e.g. vika/API"
    )
    connect = actions.add_parser("connect", help="Connect an existing or moved store")
    connect.add_argument(
        "path", type=Path, help="Directory containing the store's settings.json"
    )
    update = actions.add_parser("update", help="Change settings of a connected store")
    update.add_argument("name")
    for command in (create, update):
        command.add_argument("--language", help="Language for new records")
        command.add_argument(
            "--applies-to",
            nargs="*",
            metavar="SELECTOR",
            help="Replace project selectors. Quote wildcards. Omit values to clear.",
        )
    disconnect = actions.add_parser(
        "disconnect", help="Disconnect a store locally and keep its files"
    )
    disconnect.add_argument("name")


def run(call: RequestPipeline, args: argparse.Namespace) -> str:
    if args.action == "list":
        return inventory_json(call.run(application.list_stores, None))
    if args.action == "connect":
        connection = ConnectStoreParams(path=args.path.expanduser().resolve())
        change = call.run(application.connect_store, connection)
    elif args.action == "disconnect":
        change = call.run(
            application.disconnect_store, DisconnectStoreParams(name=args.name)
        )
    elif args.action == "create":
        directory = args.path.expanduser().resolve() if args.path is not None else None
        creation = CreateStoreParams(
            name=args.name, path=directory, project=args.project, options=_options(args)
        )
        change = call.run(application.create_store, creation)
    elif args.action == "update":
        update = UpdateStoreParams(name=args.name, options=_options(args))
        change = call.run(application.update_store, update)
    else:
        raise AssertionError(f"Unhandled store action {args.action}")
    return store_text(change)


def _options(args: argparse.Namespace) -> StoreOptions:
    return StoreOptions(
        language=args.language,
        applies_to=None if args.applies_to is None else tuple(args.applies_to),
    )

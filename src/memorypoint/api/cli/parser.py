"""Top-level terminal commands and client choices."""

import argparse

from memorypoint import application

from . import archive, store


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="memorypoint",
        description="Run memorypoint without arguments to open the project editor.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("install", "uninstall"):
        commands.add_parser(name).add_argument(
            "client", choices=application.SUPPORTED_CLIENTS
        )
    archive.register(
        commands.add_parser("archive", help="Manage local archive sources")
    )
    store.register(commands.add_parser("store", help="Manage local store connections"))
    commands.add_parser(
        "get_context", help="Get start context or scoped knowledge for project paths"
    ).add_argument("paths", nargs="*")
    # Advertise MCP here. Its startup parser runs before the application loads.
    commands.add_parser("mcp", help="Connect over stdio or authenticated local HTTP")
    hook = commands.add_parser("hook")
    hook.add_argument("event", choices=("session-start",))
    hook.add_argument("client", choices=application.SUPPORTED_CLIENTS)
    return parser

"""Parse the MCP startup command without loading the application or MCP SDK."""

import argparse
import sys

from memorypoint.api.mcp.transport import local


def run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="memorypoint mcp")
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("serve", help="Connect one stdio client").set_defaults(port=None)
    http = modes.add_parser("http", help="Start authenticated loopback HTTP")
    http.add_argument(
        "--port",
        type=int,
        default=8765,
        help=f"Listen on {local.LOOPBACK} (default: %(default)s)",
    )
    args = parser.parse_args(argv)
    try:
        local.connect(port=args.port)
    except KeyboardInterrupt:
        return 130
    except local.CONNECTION_ERRORS as error:
        print(
            f"Memory Point MCP {args.mode} failed: "
            f"{str(error) or type(error).__name__}",
            file=sys.stderr,
        )
        return 1
    return 0

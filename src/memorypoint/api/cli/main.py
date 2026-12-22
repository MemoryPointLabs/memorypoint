"""Launch the project editor, a local MCP connection or one terminal command."""

import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Launch the editor or MCP server, or execute a single CLI request."""
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments:
        from memorypoint.api.gui.desktop import EditorUnavailable, open_editor

        try:
            return open_editor(Path.cwd())
        except EditorUnavailable as error:
            print(error, file=sys.stderr)

    if arguments[:1] == ["mcp"]:
        from . import mcp

        return mcp.run(arguments[1:])

    from .commands import run

    return run(arguments)

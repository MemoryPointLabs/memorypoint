"""Desktop entry point, importable on systems without Tk."""

from pathlib import Path


class EditorUnavailable(Exception):
    """Tk or the display is unavailable before the editor starts."""


def open_editor(cwd: Path) -> int:
    """Start the desktop only after Tk can open the initial window."""
    try:
        import tkinter
    except ImportError as error:
        raise EditorUnavailable(
            "Memory Point editor requires Python with Tk support."
        ) from error
    try:
        root = tkinter.Tk(className="MemoryPoint")
    except tkinter.TclError as error:
        raise EditorUnavailable(f"Cannot open Memory Point editor: {error}") from error

    from ..theme.style import desktop_fonts_available
    from .main import run_editor

    if not desktop_fonts_available(root):
        root.destroy()
        raise EditorUnavailable(
            "The X11 display lacks Unicode fonts. Install X11 fixed Unicode fonts "
            "or use Python with Xft-enabled Tk."
        )
    return run_editor(root, cwd)

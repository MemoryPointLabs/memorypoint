"""Serve a single request on private stdin/stdout pipes."""

from __future__ import annotations

import json
import sys
from types import TracebackType


def main() -> None:
    proposal = sys.stdin.buffer.readline()
    print('"tk"', flush=True)
    try:
        import tkinter as tk
    except ImportError:
        print('"unavailable"')
        return

    class Dialog(tk.Tk):
        def report_callback_exception(
            self,
            exc: type[BaseException],
            val: BaseException,
            tb: TracebackType | None,
        ) -> None:
            # Tk normally resumes the event loop after a broken callback. A
            # failed exchange must close the editor without issuing a decision.
            code = "tk_error" if isinstance(val, tk.TclError) else "callback_failed"
            print(json.dumps(code), flush=True)
            raise SystemExit(1) from val

    try:
        root = Dialog(className="MemoryPoint")
    except tk.TclError:
        print('"unavailable"')
        return

    print('"building"', flush=True)
    root.withdraw()
    from ..theme.style import desktop_fonts_available
    from .dialog import Editor

    if not desktop_fonts_available(root):
        root.destroy()
        print('"unavailable"')
        return

    try:
        editor = Editor(root, json.loads(proposal))
    except tk.TclError:
        print('"tk_error"', flush=True)
        raise

    layouts: int | None = 0

    def observe_layout(event: tk.Event[tk.Misc]) -> None:
        # Report sustained layout activity once, even if Tk never becomes idle.
        nonlocal layouts
        if layouts is None:
            return
        layouts += 1
        if layouts == 64:
            print('"layout_busy"', flush=True)

    def ready(event: tk.Event[tk.Misc]) -> None:
        nonlocal layouts
        if event.widget is root:
            root.unbind("<Map>", binding)
            layouts = None
            editor.reset_idle_timer()
            print('"ready"', flush=True)

    def disconnected(fd: int, mask: int) -> None:
        # Validation reads its reply synchronously on this same thread.
        # Between callbacks the host can only close the private pipe.
        root.destroy()
        raise SystemExit(1)

    # Unbinding this shared sequence can remove the scroll and fit handlers
    # on older Tkinter versions.
    editor.area.body.bind("<Configure>", observe_layout, add="+")
    binding = root.bind("<Map>", ready)
    print('"layout"', flush=True)
    editor.prepare_layout()
    if sys.platform != "win32":
        root.tk.createfilehandler(sys.stdin.fileno(), tk.READABLE, disconnected)
    root.deiconify()
    root.mainloop()
    print(json.dumps(editor.decision))


if __name__ == "__main__":
    main()

"""One desktop process owns one display, zoom level and confirmation window."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .display import work_area

_scale: float


def pixels(size: int) -> int:
    """Convert a design distance at 96 dpi to Tk coordinates once."""
    return round(size * _scale)


def visible_text_height(text: tk.Text) -> int | None:
    """Return the padded height in pixels when the whole text is in view."""
    # Counting all wrapped lines can stall Tk during initial layout. Only
    # inspect the viewport, including the final empty line after a newline.
    if text.yview() != (0.0, 1.0):
        return None
    last = text.dlineinfo("end-1c")
    if last is None:
        return None
    _, y, _, height, _ = last
    return y + height + text.winfo_pixels(text.cget("pady"))


def scale_spacing(frame: ttk.Frame) -> None:
    """Scale the Pygubu frame's design-time spacing before its first layout."""
    insets = frame.tk.splitlist(frame.cget("padding") or "")
    if insets:
        frame.configure(padding=" ".join(str(pixels(int(str(n)))) for n in insets))
    for widget in frame.grid_slaves() + frame.pack_slaves():
        manager = widget.winfo_manager()
        layout = frame.tk.call(manager, "info", widget)
        for option in ("padx", "pady"):
            raw = frame.tk.call("dict", "get", layout, "-" + option)
            if raw:
                parts = raw if isinstance(raw, tuple) else str(raw).split()
                padding = tuple(pixels(int(str(n))) for n in parts)
                frame.tk.call(manager, "configure", widget, "-" + option, padding)


class WindowGeometry:
    """Fit the initial content to the work area until the user resizes it."""

    def __init__(self, root: tk.Tk, percent: int) -> None:
        global _scale
        self.root = root
        self.area = work_area(root)
        if root.tk.call("info", "exists", "::tk::scalingPct"):
            system = float(root.getvar("::tk::scalingPct")) / 100
        elif root.tk.call("tk", "windowingsystem") == "aqua":
            system = 1.0
        else:
            system = float(root.tk.call("tk", "scaling")) * 72 / 96
        zoom = percent / 100
        _scale = system * zoom
        preferred = round(self.area.width * 0.60 * zoom)
        self.width = min(
            round(self.area.width * 0.90),
            max(pixels(720), min(pixels(1040), preferred)),
        )
        self.maximum_height = round(self.area.height * 0.80)
        self.minimum_height = min(pixels(240), self.maximum_height)
        self.height = min(pixels(520), self.maximum_height)
        self.automatic = True
        root.minsize(min(pixels(460), self.width), self.minimum_height)
        self._center()
        root.bind("<Configure>", self._resized, add="+")

    def _resized(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is not self.root or not self.root.winfo_ismapped():
            return
        # The window manager can round either dimension by one pixel on HiDPI.
        if abs(event.width - self.width) > 1 or abs(event.height - self.height) > 1:
            self.automatic = False

    def _center(self) -> None:
        x = self.area.x + (self.area.width - self.width) // 2
        y = self.area.y + (self.area.height - self.height) // 2
        self.root.geometry(f"{self.width}x{self.height}+{x}+{y}")

    def fit(self, required: int) -> None:
        if not self.automatic or not self.root.winfo_ismapped():
            return
        height = max(self.minimum_height, min(required, self.maximum_height))
        if height != self.height:
            self.height = height
            self._center()

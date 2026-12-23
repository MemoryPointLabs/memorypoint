"""The Memory Point mark and outline icons for both themes."""

from __future__ import annotations

import tkinter as tk
from functools import cache
from pathlib import Path
from tkinter import ttk
from typing import Literal

from . import style
from .geometry import pixels

Symbol = Literal[
    "calendar",
    "link",
    "match",
    "copy",
    "file",
    "folder",
    "project",
    "pencil",
    "lock",
    "search",
    "filters",
    "eye",
    "rule",
    "decision",
    "adr",
    "fact",
    "note",
]


@cache
def _logo(size: int, gap: int = 0) -> tk.PhotoImage:
    """Keep the packaged image alive for the lifetime of the Tk process."""
    path = Path(__file__).with_name("icons") / f"memory-point-{size}.png"
    return tk.PhotoImage(file=str(path), width=size + gap)


def brand(label: ttk.Label) -> None:
    """Keep the name as text and leave a transparent gap after the mark."""
    target = pixels(24)
    size = min((20, 24, 32, 40, 48, 64, 96), key=lambda n: abs(n - target))
    label.configure(image=_logo(size, pixels(8)), compound="left")
    label.winfo_toplevel().iconphoto(True, _logo(64))


def draw(
    canvas: tk.Canvas, symbol: Symbol, *, size: int = 20, tone: str = "icon"
) -> None:
    """Draw one icon at display scale and keep it in the current palette."""
    scale = pixels(size) / 24
    canvas.configure(width=pixels(size), height=pixels(size), highlightthickness=0)

    def stroke(*points: float) -> None:
        canvas.create_line(
            *(n * scale for n in points),
            width=2 * scale,
            capstyle="round",
            joinstyle="round",
        )

    if symbol == "calendar":
        stroke(3, 5, 21, 5, 21, 21, 3, 21, 3, 5)
        stroke(3, 10, 21, 10)
        for x in (8, 16):
            stroke(x, 2, x, 7)
            stroke(x, 15, x + 1, 15)
    elif symbol == "link":
        stroke(9, 14, 12, 16, 15, 15, 21, 9, 21, 5, 18, 2, 14, 2, 10, 6)
        stroke(15, 10, 12, 8, 9, 9, 3, 15, 3, 19, 6, 22, 10, 22, 14, 18)
    elif symbol == "match":
        for x in (2, 9):
            canvas.create_oval(
                x * scale,
                5 * scale,
                (x + 13) * scale,
                19 * scale,
                width=2 * scale,
                tags="ring",
            )
    elif symbol == "copy":
        stroke(6, 16, 2, 16, 2, 2, 16, 2, 16, 5)
        stroke(8, 8, 21, 8, 21, 21, 8, 21, 8, 8)
    elif symbol == "file":
        stroke(19, 8, 19, 22, 5, 22, 5, 2, 13, 2, 19, 8, 13, 8, 13, 2)
    elif symbol == "folder":
        stroke(2, 5, 9, 5, 12, 8, 22, 8, 22, 20, 2, 20, 2, 5)
    elif symbol == "project":
        canvas.create_oval(
            4 * scale, 4 * scale, 20 * scale, 20 * scale, width=2 * scale, tags="ring"
        )
        for start, end in ((1, 5), (19, 23)):
            stroke(start, 12, end, 12)
            stroke(12, start, 12, end)
    elif symbol == "search":
        canvas.create_oval(
            3 * scale, 3 * scale, 17 * scale, 17 * scale, width=2 * scale, tags="ring"
        )
        stroke(15, 15, 22, 22)
    elif symbol == "lock":
        stroke(5, 10, 19, 10, 19, 21, 5, 21, 5, 10)
        stroke(8, 10, 8, 6, 10, 3, 14, 3, 16, 6, 16, 10)
        stroke(12, 15, 12, 17)
    elif symbol == "rule":
        for y in (6, 16):
            stroke(2, y, 5, y + 2, 9, y - 3)
            stroke(13, y, 22, y)
    elif symbol == "decision":
        stroke(4, 3, 4, 12, 8, 16, 20, 16)
        stroke(15, 11, 20, 16, 15, 21)
    elif symbol == "adr":
        stroke(2, 3, 22, 3, 22, 21, 2, 21, 2, 3)
        stroke(2, 9, 22, 9)
        stroke(10, 3, 10, 21)
    elif symbol == "fact":
        canvas.create_oval(
            2 * scale, 2 * scale, 22 * scale, 22 * scale, width=2 * scale, tags="ring"
        )
        stroke(7, 12, 11, 16, 17, 8)
    elif symbol == "note":
        stroke(4, 2, 20, 2, 20, 15, 14, 21, 4, 21, 4, 2)
        stroke(8, 7, 16, 7)
        stroke(8, 11, 13, 11)
        stroke(14, 21, 14, 15, 20, 15)
    elif symbol == "eye":
        stroke(2, 12, 7, 6, 12, 4, 17, 6, 22, 12, 17, 18, 12, 20, 7, 18, 2, 12)
        canvas.create_oval(
            9 * scale, 9 * scale, 15 * scale, 15 * scale, width=2 * scale, tags="ring"
        )
    elif symbol == "filters":
        for y, x in ((7, 9), (17, 15)):
            stroke(2, y, x - 3, y)
            stroke(x + 3, y, 22, y)
            canvas.create_oval(
                (x - 3) * scale,
                (y - 3) * scale,
                (x + 3) * scale,
                (y + 3) * scale,
                width=2 * scale,
                tags="ring",
            )
    else:
        stroke(3, 21, 4, 16, 17, 3, 21, 7, 8, 20, 3, 21)
        stroke(14, 6, 18, 10)

    def paint(event: tk.Event[tk.Misc] | None = None) -> None:
        background = style.colors.paper
        if isinstance(canvas.master, ttk.Frame):
            background = ttk.Style().lookup(
                canvas.master.cget("style") or "TFrame", "background"
            )
        color = getattr(style.colors, tone)
        if isinstance(canvas.master, ttk.Button):
            name = canvas.master.cget("style")
            background = ttk.Style().lookup(name, "background")
            color = ttk.Style().lookup(name, "foreground")
        canvas.configure(background=background)
        canvas.itemconfigure("all", fill=color)
        canvas.itemconfigure("ring", fill="", outline=color)

    canvas.bind("<<ThemeChanged>>", paint)
    paint()


def kind(parent: ttk.Frame, name: str) -> tk.Canvas:
    icon = tk.Canvas(parent)
    symbols: dict[str, Symbol] = {
        "rule": "rule",
        "decision": "decision",
        "adr": "adr",
        "fact": "fact",
        "file": "file",
    }
    symbol = symbols.get(name, "note")
    draw(icon, symbol, size=16, tone="accent")
    return icon


def attach(button: ttk.Button, symbol: Symbol, *, primary: bool = False) -> None:
    """Put a scale-aware line icon inside the button's leading padding."""
    button.configure(
        padding=(
            pixels(37 if primary else 28),
            pixels(8 if primary else 6),
            pixels(14 if primary else 9),
            pixels(8 if primary else 6),
        )
    )
    icon = tk.Canvas(button)
    draw(icon, symbol, size=15)
    icon.place(x=pixels(14 if primary else 7), rely=0.5, anchor="w")
    icon.bind("<Button-1>", lambda e: button.invoke())
    button.bind("<<IconChanged>>", lambda e: icon.event_generate("<<ThemeChanged>>"))

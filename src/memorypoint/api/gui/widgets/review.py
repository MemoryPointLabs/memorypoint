"""Shared read-only display for text and changes."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from memorypoint.api.gui.theme import style
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import scroll_on_overflow


class Review(ttk.Frame):
    """Selectable, wrapped text for full proposals, diffs and evidence."""

    def __init__(self, pages: ttk.Frame) -> None:
        super().__init__(pages)
        self.text = tk.Text(
            self,
            width=1,
            height=1,
            wrap="word",
            borderwidth=0,
            highlightthickness=0,
            font=ttk.Style().lookup(".", "font"),
            padx=pixels(18),
            pady=pixels(14),
            spacing3=pixels(4),
        )
        scroll_on_overflow(self, self.text)
        self.text.pack(fill="both", expand=True)
        self.text.bind("<<ThemeChanged>>", self.paint)
        self.paint()

    def paint(self, event: tk.Event[tk.Misc] | None = None) -> None:
        p = style.colors
        self.text.configure(
            background=p.paper,
            foreground=p.ink,
            selectbackground=p.accent,
            selectforeground=p.on_accent,
        )
        self.text.tag_configure("added", foreground=p.accent, background=p.added)
        self.text.tag_configure("removed", foreground=p.error, background=p.removed)

    def show(self, body: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for line in body.splitlines(keepends=True):
            tag = {"+ ": "added", "- ": "removed"}.get(line[:2], "")
            self.text.insert("end", line, tag)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

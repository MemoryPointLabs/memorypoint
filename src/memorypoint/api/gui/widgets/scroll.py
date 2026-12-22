"""One scrolling document between a fixed header and action row."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from memorypoint.api.gui.theme import style
from memorypoint.api.gui.theme.geometry import pixels


class ScrollArea(ttk.Frame):
    def __init__(self, parent: ttk.Frame) -> None:
        super().__init__(parent)
        self.canvas = tk.Canvas(
            self, width=1, height=1, highlightthickness=0, background=style.colors.paper
        )
        self.canvas.bind(
            "<<ThemeChanged>>",
            lambda e: self.canvas.configure(background=style.colors.paper),
        )
        # Reserve the gutter even for short lists so disclosures stay under the pointer.
        gutter = ttk.Frame(self, width=pixels(12))
        gutter.pack(side="right", fill="y")
        gutter.pack_propagate(False)
        bar = ttk.Scrollbar(gutter, command=self.canvas.yview)

        def update(first: float, last: float) -> None:
            if float(first) == 0 and float(last) == 1:
                bar.pack_forget()
            elif not bar.winfo_manager():
                bar.pack(side="right", fill="both", expand=True)
            bar.set(float(first), float(last))

        self.canvas.configure(yscrollcommand=update)
        self.canvas.pack(fill="both", expand=True)
        self.body = ttk.Frame(self.canvas, padding=(pixels(2), 0, pixels(4), pixels(4)))
        # Until the canvas gets its first width, wrapped labels must not size
        # their own container. Otherwise layout can loop before the window maps.
        panel = self.canvas.create_window(0, 0, anchor="nw", window=self.body, width=1)
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(panel, width=e.width)
        )
        self.body.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )

    def reveal(self, widget: tk.Widget, margin: int = 0) -> None:
        self.body.update_idletasks()
        top = widget.winfo_rooty() - self.body.winfo_rooty()
        self.canvas.yview_moveto(
            max(0, top - pixels(margin)) / max(1, self.body.winfo_height())
        )

    def scroll(self, event: tk.Event[tk.Misc]) -> None:
        if isinstance(event.widget, tk.Text) and event.widget.yview() != (0.0, 1.0):
            return
        if isinstance(event.widget, ttk.Combobox):
            return
        upwards = event.num == 4 or event.delta > 0
        self.canvas.yview_scroll(-1 if upwards else 1, "units")

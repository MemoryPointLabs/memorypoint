"""Shared, keyboard-accessible rows for the desktop journals."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from memorypoint.api.gui.theme import icons
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import panel
from memorypoint.api.gui.widgets.card import wrapped

from .viewer import kind_label


def search_field(parent: ttk.Frame, query: tk.StringVar, prompt: str) -> ttk.Entry:
    box = ttk.Frame(parent, style="Text.TFrame", padding=(pixels(10), pixels(7)))
    box.pack(side="left", fill="both", expand=True)
    icon = tk.Canvas(box)
    icons.draw(icon, "search", size=17, tone="muted")
    icon.pack(side="left", padx=(0, pixels(8)))
    field = ttk.Entry(box, textvariable=query, width=10, style="Search.TEntry")
    field.pack(side="left", fill="both", expand=True)
    hint = ttk.Label(field, text=prompt, style="Note.TLabel")
    hint.bind("<Button-1>", lambda e: field.focus_set())

    def placeholder(event: tk.Event[tk.Misc] | None = None) -> None:
        if query.get() or field.instate(["focus"]):
            hint.place_forget()
        else:
            hint.place(x=pixels(2), rely=0.5, anchor="w")

    query.trace_add("write", lambda *_: placeholder())
    field.bind("<FocusIn>", placeholder)
    field.bind("<FocusOut>", placeholder)
    placeholder()
    return field


def clickable(row: ttk.Frame, action: Callable[[], None]) -> None:
    row.configure(takefocus=True, cursor="hand2")
    for child in (row, *row.winfo_children()):
        child.bind("<Button-1>", lambda e: action())

    def enter(event: tk.Event[tk.Misc]) -> str | None:
        if int(event.state) & 0x4:
            return None
        action()
        return "break"

    row.bind("<Return>", enter)
    row.bind("<space>", lambda e: action())


def group(
    parent: ttk.Frame,
    title: str,
    symbol: icons.Symbol,
    count: int | None = None,
    *,
    collapsible: bool = False,
    journal: bool = False,
) -> ttk.Frame:
    frame = ttk.Frame(parent, style="Group.TFrame", padding=0 if journal else pixels(1))
    frame.pack(fill="x", pady=(0, pixels(14)))
    head = panel(frame)
    head.pack(fill="x")
    if journal:
        ttk.Frame(head, style="Stripe.TFrame", width=pixels(3)).pack(
            side="left", fill="y"
        )
    icon = tk.Canvas(head)
    icons.draw(icon, symbol, size=16, tone="accent")
    icon.pack(side="left", padx=(pixels(14), pixels(8)))
    ttk.Label(head, text=title, style="Card.Accent.TLabel").pack(
        side="left", pady=pixels(7), fill="x", expand=True
    )
    body = ttk.Frame(frame)
    body.pack(fill="x")
    if count is not None:
        ttk.Label(head, text=str(count), style="Card.Note.TLabel").pack(
            side="right", padx=pixels(10)
        )
    if collapsible:
        arrow = ttk.Label(head, text="⌃", style="Card.Accent.TLabel")
        arrow.pack(side="right", padx=pixels(12))

        def toggle() -> None:
            if body.winfo_manager():
                body.pack_forget()
                arrow.configure(text="⌄")
            else:
                body.pack(fill="x")
                arrow.configure(text="⌃")

        clickable(head, toggle)
    return body


def kind_heading(parent: ttk.Frame, kind: str) -> None:
    icons.kind(parent, kind).pack(side="left", padx=(0, pixels(6)))
    ttk.Label(parent, text=kind_label(kind), style="Accent.TLabel").pack(side="left")
    ttk.Separator(parent, orient="vertical").pack(
        side="left", fill="y", padx=pixels(12)
    )


def heading(parent: ttk.Frame, kind: str, title: str) -> None:
    kind_heading(parent, kind)
    ttk.Label(parent, text=title, style="ListTitle.TLabel").pack(
        side="left", fill="x", expand=True
    )


def disclosure(
    parent: ttk.Frame,
    title: str,
    note: str,
    content: str | Callable[[ttk.Frame], None],
    *,
    kind: str = "",
    prefix: str = "",
    badge: str = "",
    source: bool = False,
) -> ttk.Frame:
    """Keep the header in place and create details only on first use."""
    row = ttk.Frame(parent, padding=(pixels(10), pixels(7)))
    row.pack(fill="x")
    body = panel(parent)
    body.configure(padding=(pixels(14), pixels(6), pixels(14), pixels(12)))
    ttk.Separator(parent).pack(fill="x")
    arrow = ttk.Label(row, text="⌄", style="Note.TLabel")
    arrow.pack(side="right", padx=(pixels(12), 0))
    if note:
        ttk.Label(row, text=note, style="Note.TLabel").pack(side="right")
    if source:
        kind_heading(row, kind)
    elif kind:
        icons.kind(row, kind).pack(side="left", padx=(0, pixels(8)))
    if prefix:
        ttk.Label(row, text=prefix, style="Note.TLabel").pack(
            side="left", padx=(0, pixels(14))
        )
    if badge:
        ttk.Label(row, text="✓  " + badge, style="State.TLabel").pack(
            side="right", padx=pixels(10)
        )
    label = ttk.Label(row, text=title, style="ListTitle.TLabel", wraplength=pixels(500))
    label.pack(side="left", expand=True, fill="x")
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(1, e.width)))

    def toggle() -> None:
        nonlocal content
        if body.winfo_manager():
            body.pack_forget()
            arrow.configure(text="⌄")
        else:
            if content:
                if isinstance(content, str):
                    wrapped(body, content)
                else:
                    content(body)
                content = ""
            body.pack(after=row, fill="x")
            arrow.configure(text="⌃")

    clickable(row, toggle)
    return body

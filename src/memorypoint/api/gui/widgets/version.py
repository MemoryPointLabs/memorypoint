"""Shared version selector for a saved card and a persistent draft."""

from __future__ import annotations

from collections.abc import Callable
from tkinter import ttk

from memorypoint.api.gui.theme import icons
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import panel, ui

from .card import Card


class VersionSwitch:
    def __init__(
        self,
        parent: ttk.Frame,
        stripe: ttk.Frame,
        select: Callable[[bool], None],
    ) -> None:
        self.stripe = stripe
        self.before = False
        bar = panel(parent)
        bar.pack(fill="x", padx=pixels(14), pady=(pixels(10), 0))
        switch = ttk.Frame(bar, padding=pixels(2))
        switch.pack(side="left")
        self.was = ttk.Button(
            switch,
            text=ui("Before", "Было"),
            style="Version.Details.TButton",
            command=lambda: select(True),
        )
        self.now = ttk.Button(
            switch,
            text=ui("After", "Стало"),
            style="After.Link.TButton",
            command=lambda: select(False),
        )
        icons.attach(self.was, "lock")
        icons.attach(self.now, "pencil")
        self.was.pack(side="left")
        self.now.pack(side="left")
        ttk.Separator(parent).pack(fill="x", padx=pixels(14), pady=(pixels(8), 0))

    def show(self, before: bool, draft: Card, original: Card | None) -> None:
        """Match the visible sections while keeping each version's values intact."""
        if before != self.before and original:
            source, target = (draft, original) if before else (original, draft)
            if target.scope.open != source.scope.open:
                target.scope.toggle()
            if target.details.open != source.details.open:
                target.details.toggle()
            if source.details.current in target.details.pages:
                target.details.select(source.details.current)
        self.before = before
        self.stripe.configure(style="Before.TFrame" if before else "Stripe.TFrame")
        self.was.configure(
            style="Before.Link.TButton" if before else "Version.Details.TButton"
        )
        self.now.configure(
            style="Version.Details.TButton" if before else "After.Link.TButton"
        )
        for button in (self.was, self.now):
            button.event_generate("<<IconChanged>>")
        if before:
            assert original
            draft.pack_forget()
            original.pack(fill="x")
        else:
            if original:
                original.pack_forget()
            draft.pack(fill="x")

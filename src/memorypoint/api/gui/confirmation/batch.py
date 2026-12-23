"""A summary and two independent, persistent versions of one proposal."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import ttk

from memorypoint.api.gui.theme import icons
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import panel, ui
from memorypoint.api.gui.widgets.card import Card, kind_badge, wrapped
from memorypoint.api.gui.widgets.scope import project_names
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.gui.widgets.version import VersionSwitch
from memorypoint.domain.records.json import JSONValue


class Proposal(ttk.Frame):
    """Create large forms only on first expansion. Never submit the old version."""

    def __init__(
        self,
        area: ScrollArea,
        data: dict[str, JSONValue],
        *,
        project: str,
        root: Path,
        store: str,
        stores: tuple[str, ...],
        batch: bool,
        activate: Callable[[], None],
    ) -> None:
        super().__init__(area.body, style="Card.TFrame")
        self.area = area
        self.project = project
        self.root = root
        self.store = store
        self.stores = stores
        self.batch = batch
        self.activate = activate
        self.data = data
        self.draft: Card | None = None
        self.original: Card | None = None
        self.stripe = ttk.Frame(self, style="Stripe.TFrame", width=pixels(3))
        self.stripe.pack(side="left", fill="y")
        self.content = panel(self)
        self.summary = panel(self)
        self.summary.configure(padding=(pixels(14), pixels(10), pixels(48), pixels(10)))
        self.open = False
        targets = data["previous"]
        self.versions = None
        if batch and isinstance(targets, list) and len(targets) == 1:
            self.versions = VersionSwitch(self.content, self.stripe, self.version)
        if batch:
            self.arrow = ttk.Button(
                self, style="Card.Icon.TButton", command=self.toggle
            )
            self.arrow.place(relx=1, x=-pixels(6), y=pixels(7), anchor="ne")
            self.collapse()

    @property
    def before(self) -> bool:
        return self.versions is not None and self.versions.before

    def collapse(self) -> None:
        self.content.pack_forget()
        self.open = False
        for card in (self.draft, self.original):
            if card:
                if card.scope.open:
                    card.scope.toggle()
                if card.details.open:
                    card.details.toggle()
        self.arrow.configure(text="⌄")
        for widget in self.summary.winfo_children():
            widget.destroy()
        self.summary.pack(fill="x", expand=True)
        form = self.original if self.before else self.draft
        record = self.data["proposed"]
        assert isinstance(record, dict)
        title, body, kind = (
            str(record["title"]),
            str(record["statement"]),
            str(record["kind"]),
        )
        store = self.store
        names = project_names(self.project, record["scopes"])
        if form:
            title = form.title.get("1.0", "end-1c")
            body = form.statement.get("1.0", "end-1c")
            kind = form.kind
            store = form.scope.store.get()
            if form.scope.mode.current() == 2:
                names = tuple(dict.fromkeys(g.project.get() for g in form.scope.groups))
            elif form.scope.mode.current() == 1:
                names = (ui("All projects", "Все проекты"),)
            else:
                names = (self.project,)
        top = panel(self.summary)
        top.pack(fill="x")
        badge = panel(top)
        badge.pack(side="left", padx=(0, pixels(18)))
        kind_badge(badge, kind)
        info = panel(top)
        folder = tk.Canvas(info)
        icons.draw(folder, "folder", size=16, tone="muted")
        folder.pack(side="left", padx=pixels(6))
        ttk.Label(info, text=store, style="Card.Note.TLabel").pack(side="left")
        if names and names != (store,):
            target = tk.Canvas(info)
            icons.draw(target, "project", size=16, tone="muted")
            target.pack(side="left", padx=pixels(6))
            ttk.Label(
                info,
                text=", ".join(names),
                style="Card.Note.TLabel",
            ).pack(side="left")
        heading = ttk.Label(
            top, text=title, style="Card.Title.TLabel", wraplength=pixels(480)
        )
        heading.pack(side="left", fill="x", expand=True)
        heading.bind(
            "<Configure>", lambda e: heading.configure(wraplength=max(1, e.width))
        )

        def arrange(event: tk.Event[tk.Misc]) -> None:
            if event.width > badge.winfo_reqwidth() + info.winfo_reqwidth() + pixels(
                220
            ):
                info.pack(side="right", before=heading, padx=(pixels(8), 0))
            else:
                info.pack_forget()

        top.bind("<Configure>", arrange)
        wrapped(self.summary, body)
        self.clickable(self.summary)

    def clickable(self, widget: tk.Widget) -> None:
        if isinstance(widget, (ttk.Label, ttk.Frame, tk.Canvas)):
            widget.configure(cursor="hand2")
        widget.bind("<Button-1>", lambda e: self.toggle())
        for child in widget.winfo_children():
            if isinstance(child, tk.Widget):
                self.clickable(child)

    def toggle(self) -> None:
        self.activate()
        if self.open:
            self.collapse()
        else:
            self.expand()

    def expand(self) -> Card:
        self.summary.pack_forget()
        if not self.draft:
            self.draft = Card(
                self.content,
                self.data,
                scroll=self.area,
                project=self.project,
                root=self.root,
                store=self.store,
                stores=self.stores,
                compact=self.batch,
            )
            self.draft.pack(fill="x")
        self.content.pack(fill="x", expand=True)
        self.open = True
        if self.batch:
            self.arrow.configure(text="⌃")
            self.arrow.lift()
        if self.versions:
            self.version(self.before)
        return self.draft

    def version(self, before: bool) -> None:
        self.activate()
        assert self.draft and self.versions
        if before and not self.original:
            targets = self.data["previous"]
            assert isinstance(targets, list)
            self.original = Card(
                self.content,
                {"proposed": targets[0], "previous": []},
                scroll=self.area,
                project=self.project,
                root=self.root,
                store=self.store,
                stores=(self.store,),
                compact=True,
                readonly=True,
            )
        self.versions.show(before, self.draft, self.original)
        self.event_generate("<<VersionChanged>>")

"""A single pending transaction, with one interruptible card editor at a time."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk

from memorypoint import application
from memorypoint.api.gui.theme import icons
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import panel, ui
from memorypoint.api.gui.widgets.card import Card
from memorypoint.api.gui.widgets.scope import count_label
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.rendering.warnings import warning_texts
from memorypoint.domain.records.json import JSONValue, same_json
from memorypoint.domain.records.kinds import CATALOG

from .impact import REASONS
from .sections import clickable, group, heading
from .viewer import kind_label


class Related(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Frame,
        proposal: application.EditorDraft,
        entries: dict[str, application.CatalogEntry],
        back: Callable[[], None],
        save: Callable[[application.EditorDraft], None],
    ) -> None:
        super().__init__(parent)
        self.entries = entries
        self.candidates: dict[str, application.ReviewCandidate] = {}
        self.edits: dict[str, dict[str, JSONValue]] = {}
        self.save = save
        self.source = ttk.Frame(self)
        self.source.pack(fill="x", pady=pixels(12))
        self.update_source(proposal)
        actions = ttk.Frame(self)
        actions.pack(side="bottom", fill="x", pady=(pixels(12), 0))
        ttk.Button(
            actions,
            text=ui("←  Back to draft", "←  К черновику"),
            style="Details.TButton",
            command=back,
        ).pack(side="left")
        ttk.Button(
            actions,
            text=ui("Save changes", "Сохранить изменения"),
            style="Primary.TButton",
            command=self.submit,
        ).pack(side="right")
        self.summary = ttk.Label(actions, style="Note.TLabel")
        self.summary.pack(side="right", padx=pixels(10))
        ttk.Separator(self).pack(side="bottom", fill="x")
        self.error = ttk.Label(self, style="Error.TLabel")
        self.error.pack(side="bottom", fill="x")
        self.error.bind(
            "<Configure>", lambda e: self.error.configure(wraplength=max(1, e.width))
        )
        self.area = ScrollArea(self)
        self.area.pack(fill="both", expand=True)

    def update_source(self, proposal: application.EditorDraft) -> None:
        self.proposal = proposal
        for child in self.source.winfo_children():
            child.destroy()
        ttk.Label(self.source, text=proposal.store, style="Note.TLabel").pack(
            side="right"
        )
        heading(
            self.source, str(proposal.fields["kind"]), str(proposal.fields["title"])
        )

    def display(self, candidates: tuple[application.ReviewCandidate, ...]) -> None:
        self.candidates.update((c.identity, c) for c in candidates)
        for child in self.area.body.winfo_children():
            child.destroy()
        for direct in (True, False):
            ids = [
                key
                for key, candidate in self.candidates.items()
                if (candidate.reason == "cites a changed version") == direct
            ]
            if not ids:
                continue
            label = (
                ui("Direct links", "Прямые связи")
                if direct
                else ui("Possible matches", "Возможные совпадения")
            )
            body = group(
                self.area.body,
                label,
                "link" if direct else "match",
                len(ids),
                collapsible=True,
            )
            for key in ids:
                self.row(body, self.entries[key])
        self.update_count()

    def update_count(self) -> None:
        summary = ui(
            "Only the original record will be saved",
            "Сохранится только исходная запись",
        )
        if self.edits:
            summary = ui("Saving ", "Сохранится ") + count_label(
                1 + len(self.edits), "record", ("запись", "записи", "записей")
            )
        self.summary.configure(text=summary)

    def row(self, parent: ttk.Frame, entry: application.CatalogEntry) -> None:
        key = entry.identity
        ttk.Separator(parent).pack(fill="x")
        row = ttk.Frame(parent, padding=(pixels(12), pixels(9)))
        row.pack(fill="x")
        row.columnconfigure(0, weight=1)
        label = ttk.Label(row, style="ListTitle.TLabel")
        label.grid(row=0, column=0, sticky="ew")
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(1, e.width)))
        icons.kind(row, entry.kind).grid(row=0, column=1, padx=pixels(5))
        ttk.Label(
            row, text=kind_label(entry.kind), style="State.TLabel", width=22
        ).grid(row=0, column=2, sticky="w")
        reason = self.candidates[key].reason
        ttk.Label(
            row, text=REASONS.get(reason, reason), style="Note.TLabel", width=19
        ).grid(row=0, column=3)
        folder = tk.Canvas(row)
        icons.draw(folder, "folder", size=15, tone="muted")
        folder.grid(row=0, column=4, padx=pixels(4))
        store = ttk.Label(row, text=entry.store, style="Note.TLabel")
        store.grid(row=0, column=5)
        ttk.Label(row, text="›", style="Note.TLabel").grid(
            row=0, column=6, padx=pixels(8)
        )

        def arrange(event: tk.Event[tk.Misc]) -> None:
            for widget in (folder, store):
                if event.width < pixels(855):
                    widget.grid_remove()
                else:
                    widget.grid()

        row.bind("<Configure>", arrange)

        def refresh() -> None:
            text = entry.title
            if key in self.edits:
                text = "✎  " + str(self.edits[key]["title"])
            label.configure(
                text=("!  " if self.candidates[key].view.warnings else "") + text,
                style="Accent.TLabel" if key in self.edits else "ListTitle.TLabel",
            )
            self.update_count()

        refresh()
        clickable(row, partial(self.open, entry, refresh))

    def open(
        self, entry: application.CatalogEntry, refresh: Callable[[], None]
    ) -> None:
        key = entry.identity
        top = tk.Toplevel(self)
        window = self.winfo_toplevel()
        top.title("Memory Point   ·   " + entry.title)
        top.transient(window)
        top.geometry(
            f"{window.winfo_width()}x{window.winfo_height()}+{window.winfo_rootx()}+{window.winfo_rooty()}"
        )
        pane = ttk.Frame(top, padding=pixels(18))
        pane.pack(fill="both", expand=True)
        header = ttk.Frame(pane)
        header.pack(fill="x", pady=(0, pixels(12)))
        brand = ttk.Label(header, text="Memory Point", style="Brand.TLabel")
        icons.brand(brand)
        brand.pack(side="left")
        ttk.Separator(header, orient="vertical").pack(
            side="left", fill="y", padx=pixels(12), pady=pixels(3)
        )
        ttk.Label(
            header,
            text=ui("Edit " + entry.kind, CATALOG[entry.kind].edit),
            style="Operation.TLabel",
        ).pack(side="left")
        actions = ttk.Frame(pane)
        actions.pack(side="bottom", fill="x", pady=(pixels(10), 0))
        area = ScrollArea(pane)
        area.pack(fill="both", expand=True)
        body = panel(area.body)
        body.pack(fill="x")
        catalog = self.proposal.catalog
        card = Card(
            body,
            {
                "proposed": self.edits.get(key, entry.values),
                "previous": [],
                "notice": "\n".join(
                    [key, *warning_texts(self.candidates[key].view.warnings)]
                ),
            },
            scroll=area,
            project=catalog.project,
            root=catalog.root,
            store=entry.store,
            stores=(entry.store,),
            selectors=catalog.project_selectors,
        )
        card.pack(fill="x")

        def apply() -> None:
            try:
                fields = card.read()
            except ValueError as error:
                card.show_error(error)
                return
            if any(
                not same_json(value, entry.values.get(name))
                for name, value in fields.items()
            ):
                self.edits[key] = fields
            else:
                self.edits.pop(key, None)
            self.error.configure(text="")
            refresh()
            top.destroy()

        ttk.Button(
            actions,
            text=ui("Apply", "Применить"),
            style="Primary.TButton",
            command=apply,
        ).pack(side="right")
        ttk.Button(actions, text=ui("Cancel", "Отмена"), command=top.destroy).pack(
            side="right", padx=pixels(10)
        )
        top.bind("<Escape>", lambda e: top.destroy())
        top.bind("<Control-Return>", lambda e: apply())
        top.bind("<<ReviewOrSave>>", lambda e: apply())
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            top.bind(sequence, area.scroll)
        top.grab_set()
        card.title.focus_set()

    def submit(self) -> None:
        self.error.configure(text="")
        keep = tuple(key for key in self.candidates if key not in self.edits)
        self.save(
            self.proposal.model_copy(update={"keep": keep, "edits": dict(self.edits)})
        )

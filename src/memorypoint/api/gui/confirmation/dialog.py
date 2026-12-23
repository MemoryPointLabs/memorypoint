"""Editable cards with host validation and optional source evidence."""

from __future__ import annotations

import json
import sys
import tkinter as tk
from functools import partial
from pathlib import Path
from tkinter import ttk

from memorypoint.api.gui.theme import icons, style
from memorypoint.api.gui.theme.geometry import (
    WindowGeometry,
    pixels,
    scale_spacing,
    visible_text_height,
)
from memorypoint.api.gui.theme.style import ui
from memorypoint.api.gui.widgets.card import Card
from memorypoint.api.gui.widgets.review import Review
from memorypoint.api.gui.widgets.scope import count_label
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.domain.records.json import JSONValue, json_value
from memorypoint.domain.records.kinds import CATALOG

from .batch import Proposal
from .layout import Layout

IDLE_TIMEOUT_MS = 180_000


class Editor:
    """Only the host can validate a revision and publish the confirmed plan."""

    def __init__(self, root: tk.Tk, prompt: object) -> None:
        proposal = json_value(prompt, "proposal")
        if not isinstance(proposal, dict):
            raise ValueError("Expected a desktop proposal")
        scale = proposal["scale"]
        if type(scale) is not int:
            raise ValueError("Expected the desktop scale in percent")
        self.geometry = WindowGeometry(root, scale)
        stores = proposal["stores"]
        cards = proposal["cards"]
        if not isinstance(stores, list) or not isinstance(cards, list):
            raise ValueError("Expected stores and cards")
        self.project = str(proposal["project"])
        self.folder = Path(str(proposal["root"]))
        self.stores = tuple(str(s) for s in stores)
        self.store = str(proposal["store"])
        self.records: list[dict[str, JSONValue]] = []
        titles: list[str] = []
        for index, card in enumerate(cards, 1):
            if not isinstance(card, dict):
                raise ValueError("Invalid desktop card")
            record = card.get("proposed")
            if not isinstance(record, dict) or record.get("kind") not in CATALOG:
                raise ValueError("Invalid proposed record")
            self.records.append(card)
            titles.append(f"{index}.   {record['title']}")
        self.root = root
        self.decision = "cancel"
        self.idle_timer: str | None = None
        root.bind_all("<Map>", self.watch_input, add="+")
        inputs = ["<Motion>", "<ButtonPress>", "<MouseWheel>", "<KeyPress>"]
        if tk.TkVersion >= 9:
            inputs.append("<TouchpadScroll>")
        for sequence in inputs:
            root.bind_class("ConfirmationInput", sequence, self.reset_idle_timer)
        root.title("Memory Point")
        root.rowconfigure(0, weight=1)
        root.columnconfigure(0, weight=1)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.bind("<Escape>", lambda event: root.destroy())
        root.bind("<Control-Return>", self.submit)
        root.bind("<<ReviewOrSave>>", self.submit)
        if sys.platform == "darwin":
            root.bind("<Command-Return>", self.submit)
        self.ui = Layout(root)
        scale_spacing(self.ui.panel)
        scale_spacing(self.ui.header)
        icons.brand(self.ui.brand)
        self.ui.close.configure(text="×", command=root.destroy)
        self.ui.theme.configure(text="◐", command=self.toggle_theme)
        root.bind("<Alt-t>", self.toggle_theme)
        root.bind("<Alt-i>", lambda event: self.details())
        self.ui.cancel.configure(text=ui("Cancel", "Отмена"), command=root.destroy)
        self.ui.save.configure(command=self.submit)
        self.ui.details.configure(command=self.sources)
        icons.attach(self.ui.details, "eye")
        self.ui.panel.bind("<Configure>", self.arrange_actions)
        self.ui.header.bind("<Configure>", self.wrap_heading)
        self.area = ScrollArea(self.ui.pages)
        self.items: list[Proposal] = []
        self.review = Review(self.ui.pages)
        self.pending_fit: str | None = None
        self.evidence = str(proposal["evidence"])
        self.summary = str(proposal["destination"]) + "\n\n" + str(proposal["summary"])
        self.reviewed: tuple[str, list[dict[str, JSONValue]]] | None = (
            self.store,
            [{} for _ in self.records],
        )
        self.action = str(proposal["action"])
        self.button = str(proposal["button"])
        self.batch = len(self.records) > 1
        self.editing = any(data["previous"] for data in self.records)
        self.has_details = bool(self.evidence) or any(
            isinstance(previous, list) and len(previous) > 1
            for previous in (data["previous"] for data in self.records)
        )
        self.ui.selector.grid_remove()
        if self.batch:
            self.ui.selector.configure(values=titles)
            self.ui.selector.current(0)
            self.ui.selector.bind("<<ComboboxSelected>>", self.switch)
            root.bind("<Alt-b>", self.choose)
            root.bind("<<VersionChanged>>", self.version_changed)
            root.bind("<FocusIn>", self.track_card, add="+")
            root.bind("<ButtonPress-1>", self.track_card, add="+")
        if self.records:
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                root.bind(sequence, self.scroll)
            root.bind("<Alt-c>", self.edit_card)
            if self.has_details:
                root.bind("<Alt-r>", lambda event: self.sources())
            root.bind("<Alt-s>", self.focus_scope)
            root.bind("<Alt-d>", self.focus_store)
            root.bind("<<DraftChanged>>", self.modified)
            root.bind("<<ComboboxSelected>>", self.modified)
            root.bind("<KeyRelease>", self.typed)
            for index, data in enumerate(self.records):
                item = Proposal(
                    self.area,
                    data,
                    project=self.project,
                    root=self.folder,
                    store=self.store,
                    stores=(self.store,) if self.batch else self.stores,
                    batch=self.batch,
                    activate=partial(self.activate, index),
                )
                self.items.append(item)
                item.pack(fill="x", pady=(0, pixels(8) if self.batch else 0))
            self.show_cards()
            if self.has_details:
                self.show_review()
        else:
            self.show_review()

    def prepare_layout(self) -> None:
        """Measure at the final width while the root is still withdrawn."""
        # A withdrawn root can be 1x1. Give its panel the available space so
        # Tk can wrap the text and arrange the controls before the first map.
        panel = self.ui.panel
        panel.grid_remove()
        panel.place(width=self.geometry.width, height=self.geometry.maximum_height)
        self.root.update_idletasks()
        self.fit()
        panel.grid()
        for content in (self.area.body, self.review.text):
            for sequence in ("<Map>", "<Configure>"):
                content.bind(sequence, self.fit_on_layout, add="+")

    def watch_input(self, event: tk.Event[tk.Misc]) -> None:
        """Observe input before a widget or shortcut consumes the event."""
        # Tk creates combobox popups in Tcl, without a Python widget object.
        widget = str(event.widget)
        tags = self.root.tk.splitlist(self.root.tk.call("bindtags", widget))
        if "ConfirmationInput" not in tags:
            self.root.tk.call("bindtags", widget, ("ConfirmationInput", *tags))

    def reset_idle_timer(self, event: tk.Event[tk.Misc] | None = None) -> None:
        if self.idle_timer is not None:
            self.root.after_cancel(self.idle_timer)
        self.idle_timer = self.root.after(IDLE_TIMEOUT_MS, self.timed_out)

    def timed_out(self) -> None:
        self.idle_timer = None
        if self.validate_edits():
            self.decision = "timeout"
            self.root.destroy()

    def wrap_heading(self, event: tk.Event[tk.Misc]) -> None:
        """Leave room for the product name and window actions."""
        fixed = (
            self.ui.brand,
            self.ui.divider,
            self.ui.theme,
            self.ui.close,
        )
        available = event.width - sum(w.winfo_reqwidth() for w in fixed) - pixels(28)
        self.ui.heading.configure(wraplength=max(1, available))

    def arrange_actions(self, event: tk.Event[tk.Misc]) -> None:
        """Keep both decisions accessible when the footer needs two rows."""
        controls = [self.ui.cancel, self.ui.save]
        if self.has_details:
            controls.append(self.ui.details)
        required = sum(b.winfo_reqwidth() for b in controls) + pixels(70)
        compact = bool(self.records) and event.width < required
        if self.records and self.has_details:
            self.ui.details.grid_configure(columnspan=3 if compact else 1)
        self.ui.cancel.grid_configure(row=6 if compact else 5)
        self.ui.save.grid_configure(row=6 if compact else 5)

    def fit_on_layout(self, event: tk.Event[tk.Misc]) -> None:
        """Coalesce layout changes, including a previously hidden page reappearing."""
        if self.pending_fit is None and self.geometry.automatic:
            self.pending_fit = self.root.after_idle(self.fit)

    def fit(self) -> None:
        """Fit the visible card after layout, until the user resizes the window."""
        self.pending_fit = None
        if not self.geometry.automatic:
            return
        if self.review.winfo_manager():
            content = visible_text_height(self.review.text)
            if content is None:
                self.geometry.fit(self.geometry.maximum_height)
                return
        elif self.batch:
            self.geometry.fit(self.geometry.maximum_height)
            return
        else:
            content = self.area.body.winfo_reqheight()
        # During a resize Tk can report the new window height and the old
        # canvas height in the same callback. The fixed rows size independently.
        chrome = self.ui.panel.winfo_reqheight() - self.ui.pages.winfo_reqheight()
        self.geometry.fit(content + chrome + pixels(8))

    def toggle_theme(self, event: tk.Event[tk.Misc] | None = None) -> None:
        palette = style.LIGHT if style.colors is style.DARK else style.DARK
        style.apply_theme(self.ui.panel, palette)

    @property
    def index(self) -> int:
        return max(0, self.ui.selector.current())

    def choose(self, event: tk.Event[tk.Misc]) -> None:
        self.ui.selector.grid()
        self.ui.selector.focus_set()

    def activate(self, index: int) -> None:
        if self.batch:
            self.ui.selector.current(index)

    def track_card(self, event: tk.Event[tk.Misc]) -> None:
        widget = event.widget
        while isinstance(widget, tk.Widget):
            if isinstance(widget, Proposal):
                widget.activate()
                return
            widget = widget.master

    def edit_card(self, event: tk.Event[tk.Misc]) -> None:
        card = self.switch()
        self.area.reveal(card)
        card.title.focus_set()

    def focus_scope(self, event: tk.Event[tk.Misc]) -> None:
        card = self.switch()
        self.area.reveal(card.scope.frame, 60)
        card.scope.mode.focus_set()

    def focus_store(self, event: tk.Event[tk.Misc]) -> None:
        card = self.switch()
        self.area.reveal(card.scope.frame, 60)
        card.scope.store.focus_set()

    def show_cards(self) -> None:
        if self.batch:
            for item in self.items:
                if item.open:
                    item.collapse()
        else:
            self.items[0].expand()
        self.show_editor()

    def switch(self, event: tk.Event[tk.Misc] | None = None) -> Card:
        item = self.items[self.index]
        card = item.expand()
        if item.before:
            item.version(False)
        self.show_editor()
        if event:
            self.area.reveal(item)
            card.title.focus_set()
        return card

    def show_editor(self) -> None:
        self.review.pack_forget()
        self.ui.selector.grid_remove()
        self.area.pack(fill="both", expand=True)
        if self.batch:
            heading = (
                ui("Edit records", "Исправление записей")
                if self.editing
                else ui("New records", "Новые записи")
            )
            heading += f" · {len(self.records)}"
        else:
            draft = self.items[0].draft
            assert draft
            heading = draft.heading
        self.ui.heading.configure(text=heading)
        if self.has_details:
            label = (
                ui("Sources", "Источники")
                if self.evidence
                else ui("Merge", "Объединение")
            )
            self.ui.details.configure(text=label)
            self.ui.details.grid()
        else:
            self.ui.details.grid_remove()
        self.ui.save.configure(text=self.save_label())

    def save_label(self) -> str:
        if not self.records:
            return self.button
        if self.batch:
            if self.editing:
                return ui("Save changes", "Сохранить изменения")
            return ui("Save ", "Сохранить ") + count_label(
                len(self.records), "record", ("запись", "записи", "записей")
            )
        draft = self.items[0].draft
        assert draft
        return draft.save

    def typed(self, event: tk.Event[tk.Misc]) -> None:
        if isinstance(event.widget, ttk.Entry) and not isinstance(
            event.widget, ttk.Combobox
        ):
            if (event.char and event.char.isprintable()) or event.keysym in (
                "BackSpace",
                "Delete",
                "v",
                "x",
            ):
                self.modified()

    def modified(self, event: tk.Event[tk.Misc] | None = None) -> None:
        if event and event.widget == self.ui.selector:
            return
        if not self.review.winfo_manager():
            draft = self.items[self.index].draft
            if draft:
                draft.error.pack_forget()
                draft.scope.summary()

    def scroll(self, event: tk.Event[tk.Misc]) -> None:
        if self.area.winfo_ismapped():
            self.area.scroll(event)

    def sources(self) -> None:
        if self.review.winfo_manager():
            self.show_cards()
        elif self.validate_edits():
            self.show_review()

    def details(self) -> None:
        if not self.records:
            return
        if self.review.winfo_manager():
            self.show_cards()
            return
        self.switch().toggle_details()

    def show_review(self) -> None:
        content = self.summary
        if self.evidence:
            content += "\n\n" + ui("Sources", "Источники") + "\n" + self.evidence
        if self.records:
            self.area.pack_forget()
            self.ui.selector.grid_remove()
            self.ui.details.configure(text=ui("‹  Edit", "‹  К редактированию"))
            heading = ui("Review", "Проверка изменений")
            if len(self.records) > 1:
                heading += f" · {len(self.records)}"
        else:
            self.ui.details.grid_remove()
            heading = self.action.capitalize()
        self.ui.heading.configure(text=heading)
        self.ui.save.configure(text=self.save_label())
        self.review.show(content)
        self.review.pack(fill="both", expand=True)

    def version_changed(self, event: tk.Event[tk.Misc]) -> None:
        before = any(item.before for item in self.items)
        self.ui.save.state(["disabled" if before else "!disabled"])

    def submit(self, event: tk.Event[tk.Misc] | None = None) -> str:
        for item in self.items:
            if item.before:
                item.expand()
                self.area.reveal(item)
                return "break"
        if self.validate_edits():
            self.decision = "approve"
            self.root.destroy()
        return "break"

    def validate_edits(self) -> bool:
        """Keep invalid input in the editor. Only the host can validate a new plan."""
        edits: list[dict[str, JSONValue]] = []
        for index, item in enumerate(self.items):
            try:
                edits.append(item.draft.changes() if item.draft else {})
            except ValueError as exc:
                print('"invalid_input"', flush=True)
                self.show_error(index, exc)
                return False
        first = self.items[0].draft if self.items else None
        store = first.scope.store.get() if first else self.store
        if json.dumps((store, edits)) == json.dumps(self.reviewed):
            return True
        print(json.dumps({"store": store, "edits": edits}), flush=True)
        response = json_value(json.loads(sys.stdin.buffer.readline()), "editor review")
        if isinstance(response, dict) and isinstance(response.get("summary"), str):
            self.reviewed = (store, edits)
            self.summary = str(response["summary"])
            return True
        if isinstance(response, dict) and "error" in response:
            rejected = response.get("index", self.index)
            if type(rejected) is not int or not 0 <= rejected < len(self.records):
                raise ValueError("Invalid card index in the response to an edit")
            self.show_error(rejected, str(response["error"]))
            return False
        raise ValueError("Invalid reply to a desktop revision")

    def show_error(self, index: int, message: str | ValueError) -> None:
        self.reviewed = None
        if len(self.records) > 1:
            self.ui.selector.current(index)
        self.switch().show_error(message)

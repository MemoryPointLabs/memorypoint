"""Placement of the catalog's fields in the shared knowledge card."""

from __future__ import annotations

import tkinter as tk
from functools import partial
from tkinter import ttk

from memorypoint.api.gui.theme import style
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import Flow, ui
from memorypoint.domain.records.fields import Field
from memorypoint.domain.records.json import JSONValue

from .fields import Fields

VALIDITY = ui("Validity", "Срок действия")
LINKS = ui("Tags and links", "Теги и связи")
NOTES = ui("Notes", "Примечания")


def tab_for(kind: str, field: Field) -> str:
    """An empty tab name keeps the field in the main body."""
    if field.group == "validity":
        return VALIDITY
    if field.name in ("areas", "related", "question_id"):
        return LINKS
    if field.name == "additions":
        return NOTES
    if kind == "rule":
        return ui("Conditions and checks", "Условия и проверка")
    if kind == "recommendation":
        return ui("Conditions and exceptions", "Условия и исключения")
    if kind == "fact" and field.name in ("key", "value"):
        return ui("Key and value", "Ключ и значение")
    if kind == "adr":
        if field.name in ("options", "no_alternatives_because", "chosen_option"):
            return ui("Options", "Варианты")
        if field.name == "consequences":
            return ui("Consequences", "Последствия")
        if field.name == "decision_drivers":
            return ui("Criteria", "Критерии выбора")
    if field.group == "details":
        return ui("Conditions", "Условия")
    return ""


class Sections:
    """Keep every tab alive while the user edits other parts of the card."""

    def __init__(
        self,
        parent: ttk.Frame,
        groups: dict[str, list[Field]],
        record: dict[str, JSONValue],
        old: dict[str, JSONValue],
    ) -> None:
        self.toggle_button = ttk.Button(
            parent, style="Card.Details.TButton", command=self.toggle
        )
        self.toggle_button.pack(anchor="w")
        self.body = style.panel(parent)
        self.tabs = Flow(self.body)
        self.tabs.pack(fill="x")
        ttk.Separator(self.body).pack(fill="x")
        self.buttons: dict[str, ttk.Button] = {}
        self.pages: dict[str, ttk.Frame] = {}
        self.fields: dict[str, Fields] = {}
        self.open = False
        self.current = ""
        self.lines: dict[str, ttk.Frame] = {}
        order = {VALIDITY: 1, LINKS: 2, NOTES: 3}
        for label in sorted(groups, key=lambda name: order.get(name, 0)):
            definitions = groups[label]
            self.buttons[label] = ttk.Button(
                self.tabs, text=label, command=partial(self.select, label)
            )
            self.lines[label] = ttk.Frame(
                self.buttons[label], style="Stripe.TFrame", height=pixels(2)
            )
            page = style.panel(self.body)
            self.pages[label] = page
            self.fields[label] = Fields(page, tuple(definitions), record, old)
        self.select(next(iter(self.pages)))
        self.label()

    def select(self, label: str) -> None:
        if self.current:
            self.pages[self.current].pack_forget()
            self.lines[self.current].place_forget()
        self.current = label
        for name, button in self.buttons.items():
            button.configure(
                style="Active.Link.TButton" if name == label else "Tab.Link.TButton"
            )
        self.lines[label].place(x=0, rely=1, relwidth=1, anchor="sw")
        self.tabs.arrange()
        self.pages[label].pack(fill="x")

    def label(self) -> None:
        self.toggle_button.configure(
            text=("⌃" if self.open else "⌄") + "  " + ui("More", "Дополнительно")
        )

    def toggle(self) -> None:
        self.open = not self.open
        if self.open:
            self.body.pack(fill="x")
        else:
            self.body.pack_forget()
        self.label()

    def show_field(self, name: str) -> tk.Widget | None:
        for label, fields in self.fields.items():
            if any(field.name == name for field in fields.fields):
                if not self.open:
                    self.toggle()
                self.select(label)
                return fields.panels.get(name) or fields.actions
        return None

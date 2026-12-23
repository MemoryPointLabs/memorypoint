"""One knowledge form, shared by the desktop and proposal windows."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from memorypoint.api.gui.theme import icons
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import panel, ui
from memorypoint.domain.records.fields import Field
from memorypoint.domain.records.json import JSONValue, same_json
from memorypoint.domain.records.kinds import CATALOG, FORM

from .fields import Fields, Reader, previous, scalar, text_editor
from .scope import Scope, ScopeInputError
from .scroll import ScrollArea
from .sections import Sections, tab_for


def kind_badge(parent: ttk.Frame, name: str) -> None:
    icons.kind(parent, name).pack(side="left", padx=(0, pixels(6)))
    text = ui(name.upper() if name == "adr" else name.capitalize(), CATALOG[name].label)
    ttk.Label(parent, text=text, style="Card.Accent.TLabel").pack(side="left")


def divider(parent: ttk.Frame) -> None:
    ttk.Separator(parent).pack(fill="x", pady=pixels(10))


def wrapped(parent: ttk.Frame, text: str, role: str = "Card.TLabel") -> ttk.Label:
    label = ttk.Label(parent, text=text, style=role, wraplength=pixels(540))
    label.pack(fill="x", pady=(pixels(6), 0))
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(1, e.width)))
    return label


class Card(ttk.Frame):
    """Only editable form controls contribute values to a revision."""

    def __init__(
        self,
        parent: ttk.Frame,
        card: dict[str, JSONValue],
        *,
        scroll: ScrollArea,
        project: str,
        root: Path,
        store: str,
        stores: tuple[str, ...],
        selectors: frozenset[str] = frozenset(),
        compact: bool = False,
        readonly: bool = False,
    ) -> None:
        super().__init__(parent, style="Card.TFrame", padding=(pixels(14), pixels(10)))
        self.scroll_area = scroll
        record, targets = card["proposed"], card["previous"]
        if not isinstance(record, dict) or not isinstance(targets, list):
            raise ValueError("Expected a proposed record and its previous versions")
        self.record = record
        self.kind = str(record["kind"])
        kind = CATALOG[self.kind]
        self.heading = ui("New " + self.kind, kind.new)
        self.save = ui("Save " + self.kind, kind.save)
        self.scope = Scope(
            self,
            project,
            root,
            store,
            stores,
            record,
            selectors=selectors,
            compact=compact,
        )
        if not compact:
            self.scope.frame.pack(fill="x")
            divider(self)
        old: dict[str, JSONValue] = {}
        if targets:
            self.heading = ui("Edit " + self.kind, kind.edit)
            self.save = ui("Save changes", "Сохранить изменения")
            if len(targets) > 1:
                self.heading = ui("Merge records", "Объединение записей")
                previous(
                    self,
                    "\n".join(
                        "• " + str(t["title"]) for t in targets if isinstance(t, dict)
                    ),
                )
            elif not compact and isinstance(targets[0], dict):
                old = targets[0]
                if old["kind"] != self.kind:
                    previous(self, old)
                    old = {}
        if old and any(old[k] != record[k] for k in ("scopes", "exclusions")):
            previous(self.scope.frame, old["scopes"])
            if old["exclusions"]:
                previous(self.scope.frame, old["exclusions"])
        if old and old["title"] != record["title"]:
            previous(self, old["title"])
        if not record["title"]:
            ttk.Label(
                self, text=ui("Title", "Заголовок"), style="Card.Field.TLabel"
            ).pack(anchor="w")
        self.title_bar = panel(self)
        self.title_bar.pack(fill="x", padx=(0, pixels(32) if compact else 0))
        kind_badge(self.title_bar, self.kind)
        ttk.Separator(self.title_bar, orient="vertical").pack(
            side="left", fill="y", padx=pixels(12), pady=pixels(3)
        )
        title_box = panel(self.title_bar)
        self.title = text_editor(
            title_box, str(record["title"]), "Title", inline=bool(record["title"])
        )
        self.title.pack(fill="x")
        self.subtype: Reader | None = None
        if self.kind == "rule":
            field = next(f for f in kind.fields if f.name == "type")
            subtype = panel(self.title_bar)
            subtype.pack(side="right", padx=(pixels(6), 0))
            self.subtype = scalar(subtype, field, record.get("type"))
            if old and old.get("type") != record.get("type"):
                key = str(old["type"])
                previous(self, ui(key, field.choices[key]))
        title_box.pack(side="left", fill="x", expand=True)
        self.error = ttk.Label(self, style="Card.Error.TLabel", wraplength=pixels(500))
        self.error.bind(
            "<Configure>", lambda e: self.error.configure(wraplength=max(1, e.width))
        )
        main: list[Field] = []
        groups: dict[str, list[Field]] = {}
        for field in FORM[self.kind]:
            if field.name in ("title", "statement", "type") or field.group == "scope":
                continue
            label = tab_for(self.kind, field)
            if label:
                groups.setdefault(label, []).append(field)
            else:
                main.append(field)
        self.context: Fields | None = None
        if self.kind == "adr":
            context = next(f for f in main if f.name == "context")
            main.remove(context)
            self.context = Fields(self, (context,), record, old)
        if old and old["statement"] != record["statement"]:
            previous(self, old["statement"])
        self.statement_bar = panel(self)
        self.statement_bar.pack(fill="x", pady=(pixels(10), pixels(2)))
        if self.kind in ("adr", "fact"):
            label = (
                ui("Decision", "Решение") if self.kind == "adr" else ui("Fact", "Факт")
            )
            caption = panel(self.statement_bar)
            caption.configure(width=pixels(152), height=pixels(24))
            caption.pack_propagate(False)
            caption.pack(side="left", anchor="n")
            ttk.Label(caption, text=label, style="Card.Accent.TLabel").pack(anchor="w")
        elif not record["statement"]:
            ttk.Label(
                self.statement_bar,
                text=ui("Statement", "Основной текст"),
                style="Card.Field.TLabel",
            ).pack(anchor="w", pady=(0, pixels(4)))
        self.statement = text_editor(
            self.statement_bar,
            str(record["statement"]),
            inline=bool(record["statement"]),
        )
        self.statement.pack(fill="x", expand=True)
        if card.get("notice"):
            wrapped(self, str(card["notice"]), "Card.Note.TLabel")
        self.fields = Fields(self, tuple(main), record, old)
        divider(self)
        if compact:
            self.scope.frame.pack(fill="x")
            divider(self)
        self.details = Sections(self, groups, record, old)
        if readonly:
            self.lock(self)

    def lock(self, parent: tk.Misc) -> None:
        """Allow inspecting any tab or path without mutating the original."""
        for widget in parent.winfo_children():
            if isinstance(widget, tk.Text):
                widget.configure(state="disabled")
            elif isinstance(widget, tk.Canvas):
                widget.unbind("<Button-1>")
                widget.configure(cursor="")
            elif isinstance(widget, ttk.Button):
                if widget not in (
                    self.scope.disclosure,
                    self.details.toggle_button,
                    *self.details.buttons.values(),
                ):
                    widget.state(["disabled"])
            elif isinstance(widget, (ttk.Entry, ttk.Menubutton)):
                widget.state(["disabled"])
                widget.unbind("<Alt-Down>")
            self.lock(widget)

    def toggle_details(self) -> None:
        self.details.toggle()
        self.scroll_area.reveal(
            self.details.toggle_button if self.details.open else self
        )

        if self.details.open:
            first = self.details.pages[self.details.current].tk_focusNext()
            if first:
                first.focus_set()
        else:
            self.details.toggle_button.focus_set()

    def read(self) -> dict[str, JSONValue]:
        """Return the entire form, including cleared and unrevealed fields."""
        current: dict[str, JSONValue] = {
            "kind": self.kind,
            **self.scope.read(),
            "title": self.title.get("1.0", "end-1c"),
            "statement": self.statement.get("1.0", "end-1c"),
        }
        if self.subtype:
            current["type"] = self.subtype()
        for fields in (self.context, self.fields, *self.details.fields.values()):
            if fields:
                values = fields.read()
                current.update({f.name: values.get(f.name) for f in fields.fields})
        return current

    def changes(self) -> dict[str, JSONValue]:
        return {
            key: value
            for key, value in self.read().items()
            if not same_json(self.record.get(key), value)
        }

    def show_error(self, error: str | ValueError) -> None:
        """Reveal the field that blocked local or host validation."""
        if isinstance(error, ScopeInputError):
            if not self.scope.open:
                self.scope.toggle()
            row = error.entry.master
            assert isinstance(row, ttk.Frame)
            self.place_error(str(error), row)
            self.scroll_area.reveal(error.entry, 100)
            error.entry.focus_set()
            return
        message = str(error)
        after: tk.Widget = self.title_bar
        for field in FORM[self.kind]:
            issue = next(
                (
                    line
                    for line in message.splitlines()
                    if line.startswith(
                        (field.name + ":", field.name + ".", field.name + "[")
                    )
                ),
                "",
            )
            if not issue:
                continue
            if field.group == "scope":
                if not self.scope.open:
                    self.scope.toggle()
                after = self.scope.frame
            elif field.name == "statement":
                after = self.statement_bar
            elif self.context and field.name in self.context.panels:
                after = self.context.panels[field.name]
            else:
                after = (
                    self.fields.panels.get(field.name)
                    or self.details.show_field(field.name)
                    or self.title_bar
                )
            if field.needs_value(self.record) and "required field is missing" in issue:
                message = ui(
                    f"Fill in “{field.english}”.", f"Заполните поле «{field.label}»."
                )
            break
        self.place_error(message, after)
        self.scroll_area.reveal(self.error, 120)

    def place_error(self, message: str, after: tk.Widget) -> None:
        self.error.configure(text=message.strip())
        self.error.pack_forget()
        self.error.pack(fill="x", in_=after.master, after=after, pady=pixels(6))
        self.error.lift()

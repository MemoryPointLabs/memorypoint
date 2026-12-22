"""Dense grouped knowledge list with filters and keyboard navigation."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox, ttk

from memorypoint import application
from memorypoint.api.gui.theme import icons, style
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import ui
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.domain.records.kinds import CATALOG

from .filters import Filters, Selection, period
from .viewer import kind_label, state_label

GROUPS = {
    "rule": ui("Rules", "Правила"),
    "recommendation": ui("Recommendations", "Рекомендации"),
    "decision": ui("Decisions", "Решения"),
    "adr": ui("Architecture decisions", "Архитектурные решения"),
    "fact": ui("Facts", "Факты"),
    "risk": ui("Risks", "Риски"),
    "procedure": ui("Procedures", "Процедуры"),
    "question": ui("Questions", "Вопросы"),
    "profile": ui("Profiles", "Профили"),
}


def search_text(entry: application.CatalogEntry) -> str:
    """Index the record's own text and tags without matching linked titles."""
    parts = [entry.identity]
    for name, value in entry.values.items():
        if value and name not in ("related", "question_id"):
            parts.append(str(value))
    return "\n".join(parts).casefold()


class Library(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Frame,
        catalog: application.EditorCatalog,
        create: Callable[[str, str], None],
        open_entry: Callable[[application.CatalogEntry], None],
        count: ttk.Label,
        selected: str | None,
        selection: Selection,
    ) -> None:
        super().__init__(parent)
        self.entries = {e.identity: e for e in catalog.entries}
        self.searchable = {e.identity: search_text(e) for e in catalog.entries}
        self.selected = selected
        self.open_entry = open_entry
        self.count = count
        self.filters = Filters(self, catalog, self.filter)
        self.filters.pack(fill="x", pady=(0, pixels(12)))
        self.search = self.filters.search
        footer = ttk.Frame(self)
        footer.pack(side="bottom", fill="x", pady=(pixels(4), 0))
        if catalog.problems:
            ttk.Button(
                footer,
                text=ui("Catalog warnings", "Проблемы чтения")
                + f" ({len(catalog.problems)})",
                style="Link.TButton",
                command=lambda: messagebox.showwarning(
                    "Memory Point", "\n\n".join(catalog.problems), parent=self
                ),
            ).pack(side="left")
        new = ttk.Menubutton(
            footer, text=ui("+  Create", "+  Создать"), direction="above"
        )
        new.pack(side="right")
        menu = tk.Menu(new, tearoff=False)

        def start(name: str) -> None:
            create(name, self.filters.selection.store or catalog.stores[0])

        for name in CATALOG:
            menu.add_command(label=kind_label(name), command=partial(start, name))
        new.configure(menu=menu)
        if not catalog.stores:
            new.state(["disabled"])
        self.area = ScrollArea(self)
        self.area.pack(fill="both", expand=True)
        self.rows: dict[str, ttk.Frame] = {}
        self.filters.restore(selection)

    def return_to_list(self) -> None:
        if self.selected in self.rows:
            self.rows[self.selected].focus_set()
        else:
            self.search.focus_set()

    def open(self, entry: application.CatalogEntry) -> None:
        self.selected = entry.identity
        self.open_entry(entry)

    def filter(self) -> None:
        for widget in self.area.body.winfo_children():
            widget.destroy()
        self.rows.clear()
        grouped: dict[str, list[application.CatalogEntry]] = {
            kind: [] for kind in CATALOG
        }
        for key, entry in self.entries.items():
            if self.filters.selection.matches(
                entry, self.searchable[key], self.filters.projects[key]
            ):
                grouped[entry.kind].append(entry)
        for name, entries in grouped.items():
            if entries:
                self.group(name, entries)
        self.count.configure(
            text=f"{len(self.rows)}" + ui(" of ", " из ") + str(len(self.entries))
        )
        self.area.canvas.yview_moveto(0)
        if self.selected not in self.rows:
            self.selected = None
        if not self.rows:
            message = (
                ui("No matching records.", "Поиск не дал результатов.")
                if self.entries
                else ui("No records yet.", "Здесь пока нет записей.")
            )
            ttk.Label(self.area.body, text=message, style="Note.TLabel").pack(
                pady=pixels(16)
            )

    def group(self, name: str, entries: list[application.CatalogEntry]) -> None:
        frame = ttk.Frame(self.area.body, style="Group.TFrame", padding=pixels(1))
        frame.pack(fill="x", pady=(0, pixels(10)))
        heading = style.panel(frame)
        heading.configure(padding=(pixels(12), pixels(5)))
        heading.pack(fill="x")
        icons.kind(heading, name).pack(side="left", padx=(0, pixels(6)))
        ttk.Label(heading, text=GROUPS[name], style="Card.Accent.TLabel").pack(
            side="left"
        )
        ttk.Label(heading, text=str(len(entries)), style="Card.Note.TLabel").pack(
            side="right"
        )
        for entry in entries:
            self.row(frame, entry)

    def row(self, frame: ttk.Frame, entry: application.CatalogEntry) -> None:
        row = ttk.Frame(
            frame, padding=(pixels(12), pixels(1)), takefocus=True, cursor="hand2"
        )
        row.pack(fill="x", pady=(pixels(1), 0))
        self.rows[entry.identity] = row
        title = ("!  " if entry.warnings else "") + entry.title
        chevron = ttk.Label(row, text="›", style="Note.TLabel")
        chevron.pack(side="right")
        status = ttk.Label(
            row,
            text=state_label(entry.state),
            style="State.TLabel" if entry.state == "active" else "Note.TLabel",
            width=10,
        )
        status.pack(side="right", padx=(pixels(12), 0))
        separator = ttk.Separator(row, orient="vertical")
        separator.pack(side="right", fill="y", padx=(pixels(14), 0))
        dates = ttk.Label(
            row, text=period(entry), style="Note.TLabel", font=style.fonts["Note"]
        )
        label = ttk.Label(row, text=title, style="ListTitle.TLabel")
        label.pack(side="left", fill="x", expand=True)

        def resize(event: tk.Event[tk.Misc]) -> None:
            if event.width > pixels(580):
                dates.pack(side="right", before=label, padx=(pixels(8), 0))
            else:
                dates.pack_forget()

        row.bind("<Configure>", resize)

        def highlight(event: tk.Event[tk.Misc]) -> None:
            active = row.instate(["focus"]) or event.type in (
                tk.EventType.Enter,
                tk.EventType.FocusIn,
            )
            prefix = "Selected." if active else ""
            row.configure(style=prefix + "TFrame")
            for child in (label, dates, status, chevron):
                child.configure(
                    style=prefix + str(child.cget("style")).removeprefix("Selected.")
                )

        for event in ("<FocusIn>", "<FocusOut>", "<Enter>", "<Leave>"):
            row.bind(event, highlight)
        for widget in (row, *row.winfo_children()):
            widget.bind("<Button-1>", lambda e: self.open(entry))
        row.bind("<Return>", lambda e: self.open(entry))
        row.bind("<Up>", lambda e: self.move(entry.identity, -1))
        row.bind("<Down>", lambda e: self.move(entry.identity, 1))
        row.bind("<FocusIn>", lambda e: self.focus_row(entry.identity), add="+")

    def focus_row(self, identity: str) -> None:
        self.selected = identity
        row = self.rows[identity]
        y = row.winfo_rooty() - self.area.canvas.winfo_rooty()
        if y < 0 or y + row.winfo_height() > self.area.canvas.winfo_height():
            self.area.reveal(row, 60)

    def move(self, identity: str, step: int) -> None:
        keys = list(self.rows)
        index = keys.index(identity) + step
        if 0 <= index < len(keys):
            self.rows[keys[index]].focus_set()

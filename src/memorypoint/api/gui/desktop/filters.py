"""Search and validity filters across the connected knowledge stores."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from tkinter import messagebox, ttk

from memorypoint import application
from memorypoint.api.gui.theme import icons, style
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import ui
from memorypoint.api.gui.widgets.scope import destination, project_names
from memorypoint.domain.records.kinds import CATALOG
from memorypoint.domain.records.time import boundary

from .sections import search_field
from .viewer import kind_label, state_label


def author(entry: application.CatalogEntry) -> str:
    user = entry.view.record["author"]
    return user.get("git_name") or user.get("username") or user.get("name") or "—"


def period(entry: application.CatalogEntry) -> str:
    def day(stamp: str, *, end: bool = False) -> str:
        instant = datetime.fromisoformat(stamp)
        if end:
            instant -= timedelta(seconds=1)
        return instant.astimezone().strftime(ui("%Y-%m-%d", "%d.%m.%Y"))

    start = ui("from ", "с ") + day(entry.valid_from)
    end = ui("no end date", "бессрочно")
    if entry.valid_until:
        end = ui("to ", "до ") + day(entry.valid_until, end=True)
    return start + "  ·  " + end


@dataclass(frozen=True)
class Selection:
    store: str = ""
    project: str = ""
    query: str = ""
    kind: str = ""
    status: str = ""
    date: str = ""
    author: str = ""

    def matches(
        self, entry: application.CatalogEntry, text: str, projects: tuple[str, ...]
    ) -> bool:
        if self.store and self.store != entry.store:
            return False
        if self.project and self.project not in projects:
            return False
        if self.kind and self.kind != kind_label(entry.kind):
            return False
        if self.status and self.status != state_label(entry.state):
            return False
        if self.author and self.author != author(entry):
            return False
        if self.date:
            if entry.valid_from >= boundary(self.date, end=True):
                return False
            if entry.valid_until and entry.valid_until <= boundary(self.date):
                return False
        return self.query.strip().casefold() in text


class Filters(ttk.Frame):
    """Keep the applied search separate from controls currently being edited."""

    def __init__(
        self,
        parent: ttk.Frame,
        catalog: application.EditorCatalog,
        refresh: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.refresh = refresh
        self.selection = Selection()
        self.projects = {
            entry.identity: project_names(
                catalog.project,
                entry.values["scopes"],
                catalog.project_selectors,
            )
            for entry in catalog.entries
        }
        names = {name for group in self.projects.values() for name in group}
        self.store, self.project = destination(
            self,
            (ui("All stores", "Все хранилища"), *catalog.stores),
            (ui("All projects", "Все проекты"), *sorted(names)),
        )
        for box in (self.store, self.project):
            box.bind("<<ComboboxSelected>>", self.apply)
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(pixels(12), 0))
        self.toggle = ttk.Button(row, style="Primary.TButton", command=self.disclose)
        icons.attach(self.toggle, "filters", primary=True)
        self.toggle.pack(side="right", padx=(pixels(10), 0))
        self.query = tk.StringVar(self)
        self.search = search_field(
            row,
            self.query,
            ui("Search titles, text and tags", "Поиск по заголовку, тексту и тегам"),
        )
        self.search.bind("<Return>", self.apply)

        self.bar = style.panel(self)
        ttk.Frame(self.bar, width=pixels(3), style="Stripe.TFrame").pack(
            side="left", fill="y"
        )
        fields = style.panel(self.bar)
        fields.pack(fill="x", padx=pixels(10), pady=pixels(10))

        def control(label: str, choices: tuple[str, ...] = ()) -> ttk.Entry:
            box = style.panel(fields)
            ttk.Label(box, text=label, style="Card.Field.TLabel").pack(
                anchor="w", pady=(0, pixels(4))
            )
            widget: ttk.Entry
            if choices:
                widget = ttk.Combobox(
                    box,
                    values=choices,
                    state="readonly",
                    width=9,
                    font=style.fonts["Note"],
                )
            else:
                widget = ttk.Entry(box, width=10, font=style.fonts["Note"])
            widget.pack(fill="x")
            widget.bind("<Return>", self.apply)
            return widget

        self.kind = control(
            ui("Knowledge type", "Тип знания"),
            (ui("All types", "Все типы"), *map(kind_label, CATALOG)),
        )
        self.status = control(
            ui("Status", "Статус"),
            (
                ui("All statuses", "Все статусы"),
                *sorted({state_label(e.state) for e in catalog.entries}),
            ),
        )
        self.date = control(ui("Effective on", "Действует на дату"))
        self.author = control(
            ui("Author", "Автор"),
            (
                ui("All authors", "Все авторы"),
                *sorted({author(e) for e in catalog.entries}),
            ),
        )
        buttons = style.panel(fields)
        ttk.Button(
            buttons,
            text=ui("Reset", "Сбросить"),
            style="Card.Details.TButton",
            command=self.reset,
        ).pack(side="left")
        ttk.Button(
            buttons,
            text=ui("Apply", "Применить"),
            style="Apply.TButton",
            command=self.apply,
        ).pack(side="left", padx=(pixels(6), 0))

        def arrange(event: tk.Event[tk.Misc] | None = None) -> None:
            n = 5 if fields.winfo_width() >= pixels(875) else 2
            for i, group in enumerate(fields.winfo_children()):
                assert isinstance(group, ttk.Frame)
                fields.columnconfigure(i, weight=int(i < min(n, 4)))
                group.grid(
                    row=i // n,
                    column=i % n,
                    sticky="sew",
                    columnspan=2 if i == 4 and n == 2 else 1,
                    padx=pixels(4),
                    pady=pixels(3),
                )

        fields.bind("<Configure>", arrange)
        arrange()

    def disclose(self) -> None:
        if self.bar.winfo_manager():
            self.bar.pack_forget()
        else:
            self.bar.pack(fill="x", pady=(pixels(12), 0))

    def restore(self, selection: Selection) -> None:
        self.query.set(selection.query)
        for widget, value in (
            (self.store, selection.store),
            (self.project, selection.project),
            (self.kind, selection.kind),
            (self.status, selection.status),
            (self.author, selection.author),
        ):
            assert isinstance(widget, ttk.Combobox)
            widget.set(value)
            if widget.current() < 0:
                widget.current(0)
        self.date.delete(0, "end")
        self.date.insert(0, selection.date)
        self.apply()

    def reset(self) -> None:
        self.restore(Selection())

    def apply(self, event: tk.Event[tk.Misc] | None = None) -> None:
        def choice(box: ttk.Entry) -> str:
            assert isinstance(box, ttk.Combobox)
            return box.get() if box.current() > 0 else ""

        date = self.date.get().strip()
        if date:
            try:
                date = (
                    datetime.strptime(date, "%d.%m.%Y" if "." in date else "%Y-%m-%d")
                    .date()
                    .isoformat()
                )
                boundary(date)
            except (ValueError, OverflowError):
                messagebox.showerror(
                    "Memory Point",
                    ui(
                        "Enter a date as YYYY-MM-DD.",
                        "Введите дату в формате ДД.ММ.ГГГГ.",
                    ),
                    parent=self,
                )
                self.date.focus_set()
                return
        selection = Selection(
            choice(self.store),
            choice(self.project),
            self.query.get(),
            choice(self.kind),
            choice(self.status),
            date,
            choice(self.author),
        )
        self.selection = selection
        active = sum(
            bool(v)
            for v in (
                selection.kind,
                selection.status,
                selection.date,
                selection.author,
            )
        )
        self.toggle.configure(
            text=ui("Filters", "Фильтры") + (f" · {active}" if active else "")
        )
        self.refresh()

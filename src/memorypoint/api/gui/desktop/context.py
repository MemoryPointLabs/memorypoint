"""Browse the same start and path snapshots delivered to an agent."""

from __future__ import annotations

import tkinter as tk
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from functools import partial
from pathlib import Path
from tkinter import ttk

from memorypoint import application
from memorypoint.api.gui.theme import icons
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import ui
from memorypoint.api.gui.widgets.card import wrapped
from memorypoint.api.gui.widgets.review import Review
from memorypoint.api.gui.widgets.scope import destination
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.rendering.context import (
    context_text,
    record_line,
    scoped_line,
    title_line,
)
from memorypoint.application.context.models import (
    FULL_IN_CORE,
    ContextEntry,
    ContextResult,
    GetContextParams,
    StartSelection,
)
from memorypoint.application.request.pipeline import RequestPipeline

from .paths import START, Paths, scope_tree
from .sections import disclosure, group
from .tasks import Requests
from .viewer import kind_label


class Context(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Frame,
        requests: Requests,
        cwd: Path,
        catalog: application.EditorCatalog,
        choose_project: Callable[[], None],
    ) -> None:
        super().__init__(parent, padding=(0, pixels(14), 0, 0))
        self.requests = requests
        self.cwd = cwd
        self.catalog = catalog
        self.result: ContextResult | None = None
        self.start: StartSelection | None = None
        self.path = ""
        self.last_store = ""
        self.text = ""
        self.tab = 0
        self.all_stores = ui("All stores", "Все хранилища")
        self.store, self.project = destination(
            self,
            (self.all_stores,),
            (catalog.project, ui("Open folder…", "Открыть папку…")),
        )
        self.store.current(0)
        self.project.current(0)
        self.store.bind("<<ComboboxSelected>>", lambda e: self.filter())

        def choose(event: tk.Event[tk.Misc]) -> None:
            if self.project.current():
                self.project.current(0)
                choose_project()

        self.project.bind("<<ComboboxSelected>>", choose)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=pixels(8))
        self.copy_button = ttk.Button(bar, style="Details.TButton", command=self.copy)
        self.copy_button.pack(side="right")
        icons.attach(self.copy_button, "copy")
        self.raw_button = ttk.Button(bar, style="Link.TButton", command=self.toggle)
        self.raw_button.pack(side="right")
        eye = tk.Canvas(bar)
        icons.draw(eye, "eye", size=17, tone="muted")
        eye.pack(side="left", padx=(0, pixels(6)))
        self.caption = ttk.Label(bar, style="Note.TLabel")
        self.caption.pack(side="left", fill="x", expand=True)
        self.raw = Review(self)
        self.columns = ttk.Frame(self)
        self.columns.pack(fill="both", expand=True)
        self.columns.columnconfigure(0, weight=3, uniform="pane")
        self.columns.columnconfigure(1, weight=7, uniform="pane")
        self.columns.rowconfigure(0, weight=1)
        border = ttk.Frame(self.columns, style="Group.TFrame", padding=pixels(1))
        border.grid(row=0, column=0, sticky="nsew", padx=(0, pixels(12)))
        left = ttk.Frame(border, padding=pixels(4))
        left.pack(fill="both", expand=True)
        self.scopes = ttk.Button(
            left,
            text=ui("Scopes", "Области действия") + "   ⌃",
            command=self.toggle_paths,
            style="Link.TButton",
        )
        self.scopes.pack(fill="x")
        self.paths = Paths(left, catalog.root, self.fetch)
        self.paths.pack(fill="both", expand=True)
        right = ttk.Frame(self.columns)
        right.grid(row=0, column=1, sticky="nsew")
        head = ttk.Frame(right)
        head.pack(fill="x")
        self.total = ttk.Label(head, style="Note.TLabel")
        self.total.pack(side="right")
        self.heading = ttk.Label(head, style="ListTitle.TLabel", wraplength=pixels(450))
        self.heading.bind(
            "<Configure>", lambda e: self.heading.configure(wraplength=max(1, e.width))
        )
        self.heading.pack(fill="x", pady=pixels(5))
        tabs = ttk.Frame(right)
        tabs.pack(fill="x")
        self.tabs = []
        for index in range(3):
            tab = ttk.Frame(tabs, padding=(0, 0, 0, pixels(2)))
            tab.pack(side="left", padx=(0, pixels(6)))
            button = ttk.Button(
                tab,
                command=partial(self.render, index),
                padding=(pixels(6), pixels(6)),
            )
            button.pack(side="left")
            self.tabs.append((tab, button))
        ttk.Separator(right).pack(fill="x", pady=(0, pixels(8)))
        self.area = ScrollArea(right)
        self.area.pack(fill="both", expand=True)

    def toggle_paths(self) -> None:
        collapse = bool(self.paths.winfo_manager())
        self.scopes.configure(
            text=ui("Scopes", "Области действия") + ("   ⌄" if collapse else "   ⌃")
        )
        if collapse:
            self.paths.pack_forget()
        else:
            self.paths.pack(fill="both", expand=True)

    def toggle(self) -> None:
        if self.raw.winfo_manager():
            self.raw.pack_forget()
            self.columns.pack(fill="both", expand=True)
            self.raw_button.configure(
                text="</>  " + ui("get_context response", "Ответ get_context")
            )
        else:
            self.columns.pack_forget()
            self.raw.pack(fill="both", expand=True)
            self.raw_button.configure(text=ui("←  List", "←  К списку"))

    def copy(self) -> None:
        if self.text:
            self.clipboard_clear()
            self.clipboard_append(self.text)
            self.copy_button.configure(text=ui("Copied", "Скопировано"))

    def fetch(self, path: str = "") -> None:
        if self.requests.busy:
            return
        self.path = path
        self.result = None
        self.text = ""
        self.raw.show("")
        if self.raw.winfo_manager():
            self.toggle()
        self.raw_button.configure(
            text="</>  " + ui("get_context response", "Ответ get_context")
        )
        self.copy_button.state(["disabled"])
        self.raw_button.state(["disabled"])

        def read() -> tuple[ContextResult, dict[str, list[str]]]:
            with RequestPipeline("editor") as request:
                result = request.run(
                    application.get_context,
                    GetContextParams(paths=(path,) if path else ()),
                    cwd=self.cwd,
                )
            snapshot = result.groups[0]
            nodes = (
                scope_tree(snapshot, self.catalog.scope_keys)
                if not path and isinstance(snapshot, StartSelection)
                else {}
            )
            return result, nodes

        def show(data: tuple[ContextResult, dict[str, list[str]]]) -> None:
            self.result, nodes = data
            snapshot = self.result.groups[0]
            if not path and isinstance(snapshot, StartSelection):
                self.start = snapshot
                self.paths.nodes = nodes
                self.store.configure(values=(self.all_stores, *snapshot.counts))
                if self.store.current() < 0:
                    self.store.current(0)
                self.paths.search.delete(0, "end")
            self.text = context_text(self.result)
            self.raw.show(self.text)
            self.caption.configure(
                text=ui("Preview", "Предпросмотр")
                + "  ·  "
                + datetime.now().strftime("%d.%m.%Y")
            )
            self.copy_button.state(["!disabled"])
            self.raw_button.state(["!disabled"])
            self.tab = 0
            self.filter()

        def error(message: str) -> None:
            self.caption.configure(
                text=ui("Context unavailable", "Контекст недоступен")
            )
            self.render(0)
            wrapped(self.area.body, message, "Error.TLabel")

        self.requests.run(ui("Reading context", "Чтение контекста"), read, show, error)

    def filter(self) -> None:
        self.paths.store = self.store.get() if self.store.current() > 0 else ""
        if self.start:
            count = (
                len(self.start.core)
                if not self.paths.store
                else self.start.counts.get(self.paths.store, 0)
            )
            self.paths.start.configure(
                text=f"./  {START}    {count}",
                style="Session.Link.TButton" if not self.path else "Link.TButton",
            )
        if not self.path or self.paths.store != self.last_store:
            self.paths.populate()
        self.last_store = self.paths.store
        self.render(self.tab)

    def render(self, tab: int) -> None:
        self.tab = tab
        selected = self.paths.store
        self.copy_button.configure(
            text=ui("Copy full response", "Копировать весь ответ")
            if selected or tab
            else ui("Copy", "Копировать")
        )
        for child in self.area.body.winfo_children():
            child.destroy()
        self.area.canvas.yview_moveto(0)
        self.heading.configure(text=self.path or START)
        rows: dict[str, list[tuple[ContextEntry, str]]] = defaultdict(list)
        counts = [0, 0, 0]
        if self.result:
            for snapshot in self.result.groups:
                for problem in snapshot.problems:
                    wrapped(self.area.body, problem, "Error.TLabel")
                start = isinstance(snapshot, StartSelection)
                entries = (
                    snapshot.core
                    if isinstance(snapshot, StartSelection)
                    else snapshot.entries
                )
                for item in entries:
                    record = item.record
                    store = record["id"].partition("~")[0]
                    if selected and selected != store:
                        continue
                    full = not start or record["kind"] in FULL_IN_CORE
                    counts[0] += 1
                    counts[1 if full else 2] += 1
                    if tab and (tab == 1) != full:
                        continue
                    line = (
                        scoped_line
                        if not start
                        else record_line
                        if full
                        else title_line
                    )
                    rows[store].append((item, line(record, item.marks)))
        labels = (
            ui("All", "Все"),
            ui("With text", "С текстом"),
            ui("Titles only", "Только заголовки"),
        )
        self.total.configure(text=ui("Records", "Записей") + f" · {counts[0]}")
        for i, (frame, button) in enumerate(self.tabs):
            frame.configure(style="Stripe.TFrame" if i == tab else "TFrame")
            button.configure(
                text=f"{labels[i]}  {counts[i]}",
                style="Link.TButton" if i == tab else "Details.TButton",
            )
        for store, items in sorted(rows.items()):
            section = group(self.area.body, store, "folder", len(items))
            for item, content in items:
                kind = item.record["kind"]
                title = ("!  " if item.marks else "") + item.record["title"]
                disclosure(section, title, kind_label(kind), content, kind=kind)
        if not rows and self.result:
            wrapped(
                self.area.body,
                ui("No entries in this selection.", "В этой выборке нет записей."),
                "Note.TLabel",
            )

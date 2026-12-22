"""Navigate concrete paths in the starting snapshot or choose another path."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from pathlib import Path
from tkinter import filedialog, ttk

from memorypoint.api.gui.theme import style
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import ui
from memorypoint.application.context.models import StartSelection
from memorypoint.domain.knowledge.scope import applies_to_paths
from memorypoint.domain.records.scope import is_pattern

from .sections import search_field

START = ui("Session start", "Начало сессии")


def scope_tree(start: StartSelection, keys: tuple[str, ...]) -> dict[str, list[str]]:
    """Count applicable records on known scopes without a request per node."""
    paths: set[str] = set()
    for item in start.folders:
        for scope in item.record["scopes"]:
            for key in keys:
                prefix = f"./{key}/"
                if not scope.startswith(prefix):
                    continue
                path = scope.removeprefix(prefix)
                if path and not is_pattern(path):
                    paths.add(path)
                paths.update(
                    f"{parent}/"
                    for parent in Path(path).parents
                    if parent != Path(".") and not is_pattern(str(parent))
                )
    return {
        path: [
            item.record["id"].partition("~")[0]
            for item in start.folders
            if applies_to_paths(item.record, [path], keys)
        ]
        for path in sorted(paths)
    }


class Paths(ttk.Frame):
    def __init__(
        self, parent: ttk.Frame, root: Path, select: Callable[[str], None]
    ) -> None:
        super().__init__(parent, padding=pixels(6))
        self.root = root
        self.select = select
        self.store = ""
        self.nodes: dict[str, list[str]] = {}
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, pixels(10)))
        self.query = tk.StringVar(self)
        self.search = search_field(
            bar, self.query, ui("Find a file or folder", "Найти файл или папку")
        )
        self.search.bind("<Return>", lambda e: self.enter())
        self.start = ttk.Button(
            self, style="Link.TButton", command=lambda: self.select("")
        )
        self.start.pack(fill="x")
        ttk.Label(
            self,
            text=ui("Additional paths", "Дополнительно для путей"),
            style="Note.TLabel",
        ).pack(anchor="w", pady=pixels(5))
        buttons = ttk.Frame(self)
        buttons.pack(side="bottom", fill="x")
        for label, folder in (
            (ui("File…", "Файл…"), False),
            (ui("Folder…", "Папка…"), True),
        ):
            ttk.Button(
                buttons,
                text=label,
                style="Link.TButton",
                command=partial(self.pick, folder),
            ).pack(side="left")
        self.tree = ttk.Treeview(
            self, columns=("count",), show="tree", selectmode="browse", height=2
        )
        self.tree.column("#0", width=pixels(80), minwidth=1)
        self.tree.column("count", width=pixels(35), anchor="e", stretch=False)
        style.scroll_on_overflow(self, self.tree)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.chosen)
        self.query.trace_add("write", lambda *_: self.populate())

    def populate(self) -> None:
        self.tree.delete(*self.tree.get_children())
        query = self.query.get().strip().casefold()
        for path, stores in self.nodes.items():
            if query and query not in path.casefold():
                continue
            parent = Path(path).parent
            parent_id = f"{parent}/" if not query and parent != Path(".") else ""
            text = (
                path if query else Path(path).name + ("/" if path.endswith("/") else "")
            )
            count = stores.count(self.store) if self.store else len(stores)
            self.tree.insert(
                parent_id, "end", iid=path, text=text, open=True, values=(count,)
            )

    def enter(self) -> None:
        path = self.query.get().strip()
        if path:
            self.select(path)

    def chosen(self, event: tk.Event[tk.Misc]) -> None:
        if selected := self.tree.selection():
            self.select(selected[0])

    def pick(self, folder: bool) -> None:
        choose = filedialog.askdirectory if folder else filedialog.askopenfilename
        selected = choose(parent=self, initialdir=str(self.root))
        if selected:
            path = Path(selected)
            if path.is_relative_to(self.root):
                path = path.relative_to(self.root)
            self.select("" if path == Path(".") else path.as_posix())

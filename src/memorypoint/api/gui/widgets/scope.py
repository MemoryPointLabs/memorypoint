"""Destination, project selection and independently editable scope paths."""

from __future__ import annotations

import re
import tkinter as tk
from functools import partial
from pathlib import Path
from tkinter import ttk

from memorypoint.api.gui.theme import icons, style
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import fonts, paired_fields, ui
from memorypoint.domain.records.json import JSONValue
from memorypoint.domain.records.kinds.common import EXCLUSIONS, SCOPES
from memorypoint.domain.records.scope import STORE_WIDE
from memorypoint.domain.workspace.selectors import NAME, PROJECT_NAME


def _named(path: str) -> bool:
    """A qualified scope outside the project-relative paths of this form."""
    head, slash, _ = path[2:].partition("/")
    return path.startswith("./") and bool(
        slash and (head == "@local" or re.fullmatch(PROJECT_NAME, head))
    )


def split_project(
    project: str, path: str, selectors: frozenset[str]
) -> tuple[str, str]:
    """Keep a store family or local folder key together in project selectors."""
    name, _, relative = path[2:].partition("/")
    member, slash, rest = relative.partition("/")
    if not slash or not re.fullmatch(NAME, member):
        return name, relative
    full_name = f"{name}/{member}"
    if (
        name == "@local"
        or full_name in selectors
        or f"{name}/*" in selectors
        or project.startswith(name + "/")
    ):
        return full_name, rest
    return name, relative


def project_names(
    project: str, scopes: JSONValue, selectors: frozenset[str] = frozenset()
) -> tuple[str, ...]:
    if not isinstance(scopes, list):
        return ()
    names = []
    for path in map(str, scopes):
        name = project
        if path == STORE_WIDE:
            name = ui("Store-wide", "На все проекты")
        elif _named(path):
            name, _ = split_project(project, path, selectors)
        if name not in names:
            names.append(name)
    return tuple(names)


def destination(
    parent: ttk.Frame,
    stores: tuple[str, ...],
    projects: tuple[str, ...],
    *,
    compact: bool = False,
    locked: bool = False,
) -> tuple[ttk.Combobox, ttk.Combobox]:
    """The same store and project row in the catalog and individual forms."""
    background = parent.cget("style") or "TFrame"
    bar = ttk.Frame(parent, style=background)
    bar.pack(fill="x")
    storage = ttk.Frame(bar, style=background)
    scope = ttk.Frame(bar, style=background)
    for group, caption in (
        (storage, ui("Store", "Хранилище")),
        (scope, ui("Projects", "Проекты")),
    ):
        icon = tk.Canvas(group)
        icons.draw(
            icon,
            "folder" if group is storage else "project",
            size=16 if compact else 20,
        )
        icon.pack(side="left", padx=(0, pixels(6)))
        ttk.Label(
            group,
            text=caption,
            style="Card.Field.TLabel"
            if background == "Card.TFrame"
            else "Field.TLabel",
            font=fonts["Row" if compact else "Label"],
        ).pack(side="left", padx=(0, pixels(8)))
    if locked:
        lock = tk.Canvas(storage)
        icons.draw(lock, "lock", size=15, tone="muted")
        lock.pack(side="right", padx=pixels(4))
    store = ttk.Combobox(storage, values=stores, state="readonly", width=8)
    project = ttk.Combobox(scope, values=projects, state="readonly", width=12)
    for box in (store, project):
        if compact:
            box.configure(style="Compact.TCombobox", font=fonts["Note"])
        box.pack(side="left", fill="x", expand=True)
    if locked:
        store.state(["disabled"])
    if compact:
        bar.columnconfigure(0, weight=3, uniform="destination")
        bar.columnconfigure(1, weight=4, uniform="destination")

        def arrange(event: tk.Event[tk.Misc]) -> None:
            if event.width >= pixels(670):
                storage.grid(
                    row=0, column=0, columnspan=1, sticky="ew", padx=(0, pixels(16))
                )
                scope.grid(row=0, column=1, columnspan=1, sticky="ew", pady=0)
                bar.columnconfigure(
                    2, weight=0, minsize=max(0, event.width - pixels(740))
                )
            else:
                bar.columnconfigure(2, minsize=0)
                storage.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0)
                scope.grid(
                    row=1, column=0, columnspan=2, sticky="ew", pady=(pixels(6), 0)
                )

        bar.bind("<Configure>", arrange)
        storage.grid(row=0, column=0, sticky="ew")
        scope.grid(row=0, column=1, sticky="ew")
    else:
        paired_fields(bar, storage, scope)
    return store, project


def count_label(n: int, english: str, russian: tuple[str, str, str]) -> str:
    form = 2
    if not 11 <= n % 100 <= 14:
        if n % 10 == 1:
            form = 0
        elif 2 <= n % 10 <= 4:
            form = 1
    return f"{n} " + ui(english if n == 1 else english + "s", russian[form])


class Paths(ttk.Frame):
    """One editable row per path. Only local paths have a picker."""

    def __init__(
        self,
        parent: ttk.Frame,
        root: Path | None,
        initial: list[str],
        *,
        excluded: bool = False,
    ) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.root = root
        self.entries: list[ttk.Entry] = []
        self.excluded = excluded
        for path in initial:
            self.add(path)

    def add(self, path: str = "") -> None:
        row = style.panel(self)
        row.pack(fill="x", pady=pixels(2))
        entry = ttk.Entry(row, width=10, font=fonts["Code"], style="Path.TEntry")
        entry.insert(0, path)
        self.entries.append(entry)
        picker = tk.Canvas(row)
        icons.draw(
            picker, "folder", size=16, tone="error" if self.excluded else "muted"
        )
        picker.pack(side="left", padx=(0, pixels(6)))
        if self.root:
            picker.configure(cursor="hand2")
            menu = tk.Menu(row, tearoff=False)
            for folder, label in (
                (False, ui("File…", "Файл…")),
                (True, ui("Folder…", "Папка…")),
            ):
                menu.add_command(
                    label=label, command=partial(self.browse, entry, folder)
                )
            picker.bind("<Button-1>", lambda e: menu.tk_popup(e.x_root, e.y_root))
            entry.bind(
                "<Alt-Down>",
                lambda e: menu.tk_popup(
                    entry.winfo_rootx(), entry.winfo_rooty() + entry.winfo_height()
                ),
            )

        def remove() -> None:
            self.entries.remove(entry)
            row.destroy()
            self.event_generate("<<DraftChanged>>")

        ttk.Button(row, text="×", style="Card.Icon.TButton", command=remove).pack(
            side="right"
        )
        entry.pack(side="left", fill="x", expand=True)
        if not path:
            entry.focus_set()
            self.event_generate("<<DraftChanged>>")

    def browse(self, entry: ttk.Entry, folder: bool) -> None:
        """Resolve the selection against this checkout, including symlinks."""
        from tkinter import filedialog, messagebox

        assert self.root
        choose = filedialog.askdirectory if folder else filedialog.askopenfilename
        selected = choose(parent=entry, initialdir=str(self.root))
        if not selected:
            return
        try:
            relative = Path(selected).resolve().relative_to(self.root)
        except ValueError:
            messagebox.showerror(
                "Memory Point",
                ui("Choose a path inside", "Выберите путь внутри") + f" {self.root}",
                parent=entry,
            )
            return
        path = relative.as_posix()
        if folder and path != ".":
            path += "/"
        entry.delete(0, "end")
        entry.insert(0, path)
        entry.event_generate("<<DraftChanged>>")


class ScopeInputError(ValueError):
    """Identify the exact entry to reveal when a project or path is invalid."""

    def __init__(self, entry: ttk.Entry, message: str) -> None:
        super().__init__(message)
        self.entry = entry


class ProjectGroup(ttk.Frame):
    """A single project and its own paths. A project alone covers its root."""

    def __init__(
        self, parent: ttk.Frame, project: str, paths: list[str], root: Path | None
    ) -> None:
        super().__init__(parent, style="Card.TFrame")
        self.project = ttk.Entry(self, width=18)
        self.project.insert(0, project)
        self.folder_key = project if project.startswith("@local/") else None
        if root or self.folder_key:
            self.project.state(["readonly"])
        self.project.pack(side="left", anchor="n", pady=pixels(2))
        ttk.Button(
            self,
            text="+ " + ui("Path", "Путь"),
            command=lambda: self.paths.add(),
            style="Card.Link.TButton",
        ).pack(side="right")
        self.paths = Paths(self, root, paths)
        self.paths.pack(side="left", fill="x", expand=True, padx=(pixels(12), 0))

    def read(self) -> list[str]:
        paths = [entry.get() for entry in self.paths.entries]
        if self.paths.root:
            return paths or ["."]
        name = self.folder_key or self.project.get().removeprefix("./").rstrip("/")
        if not self.folder_key and not re.fullmatch(PROJECT_NAME, name):
            raise ScopeInputError(
                self.project, ui("Enter a project name.", "Укажите имя проекта.")
            )
        prefix = f"./{name}/"
        if not paths:
            return [prefix]
        for entry, path in zip(self.paths.entries, paths, strict=True):
            if not path.strip() or path.startswith("./"):
                raise ScopeInputError(
                    entry, ui("Enter a relative path.", "Укажите относительный путь.")
                )
        return [prefix + path for path in paths]


class Scope:
    """Preserve independent drafts for each selection and all exclusions."""

    def __init__(
        self,
        parent: ttk.Frame,
        project: str,
        root: Path,
        store: str,
        stores: tuple[str, ...],
        initial: dict[str, JSONValue],
        *,
        selectors: frozenset[str] = frozenset(),
        compact: bool = False,
    ) -> None:
        self.frame = style.panel(parent)
        self.store, self.mode = destination(
            self.frame,
            stores,
            (
                project,
                ui("All projects", "Все проекты"),
                ui("Selected projects", "Выбранные проекты"),
                project + ui(" · Paths", " · Пути"),
            ),
            compact=compact,
            locked=len(stores) == 1,
        )
        self.store.set(store)
        self.disclosure = ttk.Button(
            self.frame, command=self.toggle, style="Card.Details.TButton"
        )
        self.disclosure.pack(anchor="w", pady=(pixels(4), 0))
        self.content = style.panel(self.frame)
        if compact and len(stores) == 1:
            ttk.Label(
                self.content,
                text=ui(
                    "Linked records stay in their original store.",
                    "Связанные записи сохраняются в исходном хранилище.",
                ),
                style="Card.Note.TLabel",
            ).pack(anchor="w", pady=(pixels(4), 0))
        self.open = False
        self.include = self.section("✓  " + ui("Included", "Включено"))
        self.exclusions = self.section("⊖  " + ui("Excluded", "Исключено"))
        self.mode.bind("<<ComboboxSelected>>", self.select)
        scopes = initial["scopes"]
        exclusions = initial.get("exclusions") or []
        if not isinstance(scopes, list) or not isinstance(exclusions, list):
            raise ValueError("Expected lists of scope paths")
        paths = [str(p) for p in scopes]
        self.whole = ttk.Label(
            self.include, style="Card.Note.TLabel", text=ui("All paths", "Все пути")
        )
        self.projects = style.panel(self.include)
        self.groups: list[ProjectGroup] = []
        self.add_project = ttk.Button(
            self.projects,
            text=ui("+  Add project", "+  Добавить проект"),
            style="Card.Link.TButton",
            command=self.add_group,
        )
        self.add_project.pack(anchor="w")
        if paths == ["."]:
            self.mode.current(0)
        elif paths == [STORE_WIDE]:
            self.mode.current(1)
        elif any(_named(p) for p in paths):
            self.mode.current(2)
            self.load_groups(project, root, paths, selectors)
        else:
            self.mode.current(3)
        self.files = Paths(
            self.include, root, paths if self.mode.current() == 3 else []
        )
        self.exclude = Paths(
            self.exclusions, root, [str(p) for p in exclusions], excluded=True
        )
        self.exclude.pack(fill="x")
        actions = style.panel(self.content)
        actions.pack(fill="x")
        self.add_path = ttk.Button(
            actions,
            text="+ " + ui("Add path", SCOPES.action),
            style="Card.Link.TButton",
            command=self.append_path,
        )
        self.add_path.pack(side="left")
        ttk.Button(
            actions,
            text="+ " + ui("Add exclusion", EXCLUSIONS.action),
            style="Card.Link.TButton",
            command=self.exclude.add,
        ).pack(side="left", padx=pixels(10))
        self.select()
        self.content.bind("<Configure>", lambda event: self.summary())

    def section(self, text: str) -> ttk.Frame:
        row = style.panel(self.content)
        row.pack(fill="x", pady=pixels(3))
        ttk.Label(row, text=text, width=14, style="Card.Hint.TLabel").pack(
            side="left", anchor="n", pady=pixels(4)
        )
        body = style.panel(row)
        body.pack(side="left", fill="x", expand=True)
        return body

    def append_path(self) -> None:
        if self.mode.current() == 2:
            if not self.groups:
                self.add_group()
            self.groups[-1].paths.add()
        else:
            self.mode.current(3)
            self.files.add()
            self.select()

    def toggle(self) -> None:
        self.open = not self.open
        if self.open:
            self.content.pack(fill="x", padx=(pixels(16), 0))
        else:
            self.content.pack_forget()
        self.summary()

    def summary(self) -> None:
        mode = self.mode.current()
        if mode == 2:
            n = sum(max(1, len(g.paths.entries)) for g in self.groups)
        elif mode == 3:
            n = len(self.files.entries)
        else:
            n = 0
        label = (
            count_label(n, "path", ("путь", "пути", "путей"))
            if n
            else ui("All paths", "Все пути")
        )
        if self.exclude.entries:
            label += ", " + count_label(
                len(self.exclude.entries),
                "exclusion",
                ("исключение", "исключения", "исключений"),
            )
        self.disclosure.configure(
            text=("⌃" if self.open else "⌄")
            + "  "
            + ui("Scope", "Область действия")
            + "  ·  "
            + label
        )

    def load_groups(
        self, project: str, root: Path, paths: list[str], selectors: frozenset[str]
    ) -> None:
        """Keep adjacent paths together without reordering the stored scopes."""
        previous: tuple[str, Path | None] | None = None
        for path in paths:
            name = project
            local: Path | None = root
            if _named(path):
                name, path = split_project(project, path, selectors)
                local = None
            if path and (name, local) == previous and self.groups[-1].paths.entries:
                self.groups[-1].paths.add(path)
            else:
                self.add_group(name, [path] if path else [], local)
            previous = (name, local)

    def add_group(
        self, name: str = "", paths: list[str] | None = None, root: Path | None = None
    ) -> None:
        group = ProjectGroup(self.projects, name, paths or [], root)
        self.groups.append(group)
        group.pack(before=self.add_project, fill="x", pady=pixels(2))

        def remove() -> None:
            self.groups.remove(group)
            group.destroy()
            self.projects.event_generate("<<DraftChanged>>")

        ttk.Button(group, text="×", command=remove, style="Card.Icon.TButton").pack(
            side="right"
        )
        if not name:
            group.project.focus_set()
            self.projects.event_generate("<<DraftChanged>>")

    def select(self, event: tk.Event[tk.Misc] | None = None) -> None:
        self.whole.pack_forget()
        self.projects.pack_forget()
        self.files.pack_forget()
        mode = self.mode.current()
        if mode in (0, 1):
            self.whole.pack(anchor="w", pady=pixels(4))
        if event and mode in (2, 3) and not self.open:
            self.toggle()
        if mode == 2:
            self.projects.pack(fill="x")
            if not self.groups:
                self.add_group()
        if mode == 3:
            self.files.pack(fill="x")
            if not self.files.entries and event:
                self.files.add()
        self.summary()

    def read(self) -> dict[str, JSONValue]:
        mode = self.mode.current()
        scopes: list[JSONValue]
        if mode == 0:
            scopes = ["."]
        elif mode == 1:
            scopes = [STORE_WIDE]
        elif mode == 2:
            scopes = [p for group in self.groups for p in group.read()]
        else:
            scopes = [entry.get() for entry in self.files.entries]
        excluded: list[JSONValue] = [e.get() for e in self.exclude.entries]
        return {"scopes": scopes, "exclusions": excluded or None}

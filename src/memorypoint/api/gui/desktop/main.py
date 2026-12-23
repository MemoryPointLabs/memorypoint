"""Native knowledge editor. All project operations go through the public API."""

from __future__ import annotations

import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from memorypoint import application
from memorypoint.api.gui.theme import icons, style
from memorypoint.api.gui.theme.geometry import WindowGeometry, pixels
from memorypoint.api.gui.theme.style import ui
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.rendering.changes import change_text
from memorypoint.application.confirmation.models import (
    Answer,
    ConfirmationMode,
    ConfirmationRequest,
)
from memorypoint.application.records.results import PendingReview, Published, Unchanged
from memorypoint.application.request.pipeline import RequestPipeline

from .context import Context
from .draft import Draft
from .filters import Selection
from .history import History
from .impact import ImpactPanel
from .library import Library
from .tasks import Requests
from .viewer import Viewer


def run_editor(root: tk.Tk, cwd: Path) -> int:
    """Run one Tk desktop and wait for any submitted operation on shutdown."""
    with ThreadPoolExecutor(max_workers=1) as worker:
        desktop = Desktop(root, worker)
        desktop.load(cwd)
        root.mainloop()
        return desktop.exit_code


class Desktop:
    """Own the current project, navigation and lifetime of its one live draft."""

    def __init__(self, root: tk.Tk, worker: ThreadPoolExecutor) -> None:
        self.root = root
        self.workspace = ttk.Frame(root)
        self.requests = Requests(root, self.workspace, worker)
        self.cwd: Path
        self.context: Context
        self.count: ttk.Label
        self.exit_code = 0
        self.library: Library | None = None
        self.draft: Draft | None = None
        self.views: list[Viewer] = []
        self.overlay: ttk.Frame | None = None
        root.title("Memory Point")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda e: self.back())
        root.bind("<Control-f>", lambda e: self.search())
        root.bind("<Control-Return>", lambda e: self.submit())
        if sys.platform == "darwin":
            root.bind("<Command-f>", lambda e: self.search())
            root.bind("<Command-Return>", lambda e: self.submit())
        root.bind("<<ReviewOrSave>>", lambda e: self.submit())
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            root.bind(sequence, self.scroll)

    def load(self, cwd: Path, saved: str | None = None) -> None:
        """Replace the current project only when the new snapshot is available."""

        def read() -> application.EditorCatalog:
            with RequestPipeline("editor") as request:
                return request.run(application.editor_catalog, None, cwd=cwd)

        def failed(message: str) -> None:
            if saved:
                message = (
                    ui(
                        f"Saved {saved}. Catalog refresh failed.",
                        f"Запись {saved} сохранена. Обновить каталог не удалось.",
                    )
                    + "\n\n"
                    + message
                )
            messagebox.showerror("Memory Point", message, parent=self.root)
            if self.library is None:
                self.exit_code = 1
                self.root.destroy()

        self.requests.run(
            ui("Opening project", "Открытие проекта"),
            read,
            lambda catalog: self.install(cwd, catalog, saved),
            failed,
        )

    def install(
        self, cwd: Path, catalog: application.EditorCatalog, saved: str | None
    ) -> None:
        show_context = self.library is not None and bool(self.context.winfo_manager())
        selected = saved
        selection = Selection()
        scroll = 0.0
        filters_open = False
        if self.library is None:
            geometry = WindowGeometry(self.root, catalog.scale)
            style.setup_ttk_styles(self.workspace)
            self.workspace.config(padding=(pixels(24), pixels(16)))
            self.root.after_idle(geometry.fit, geometry.maximum_height)
        else:
            if self.cwd == cwd:
                selected = saved or self.library.selected
                selection = self.library.filters.selection
                filters_open = bool(self.library.filters.bar.winfo_manager())
                scroll = self.library.area.canvas.yview()[0]
            for widget in self.workspace.winfo_children():
                widget.destroy()
        self.cwd = cwd
        self.catalog = catalog
        self.draft = None
        self.views.clear()
        self.overlay = None
        self.root.title(f"Memory Point   ·   {catalog.project}   ·   {catalog.root}")
        self.header()
        self.library = Library(
            self.workspace,
            catalog,
            self.create,
            self.open_entry,
            self.count,
            selected,
            selection,
        )
        if filters_open:
            self.library.filters.disclose()
        self.context = Context(
            self.workspace, self.requests, cwd, catalog, self.choose_project
        )
        self.knowledge()
        if show_context:
            self.preview()
        elif selected or scroll:
            self.library.area.update_idletasks()
            self.library.area.canvas.yview_moveto(scroll)
            self.library.return_to_list()
        else:
            self.library.search.focus_set()
        if saved and saved not in self.library.entries:
            messagebox.showinfo(
                "Memory Point",
                ui(
                    f"Saved {saved}. It is missing from the refreshed catalog.",
                    f"Запись {saved} сохранена. В обновлённом каталоге её нет.",
                ),
                parent=self.root,
            )

    def header(self) -> None:
        bar = ttk.Frame(self.workspace)
        bar.pack(fill="x", pady=(0, pixels(12)))
        brand = ttk.Label(bar, text="Memory Point", style="Brand.TLabel")
        icons.brand(brand)
        brand.grid(row=0, column=0, sticky="w", padx=(0, pixels(12)))
        divider = ttk.Separator(bar, orient="vertical")
        divider.grid(row=0, column=1, sticky="ns", pady=pixels(3))
        bar.columnconfigure(2, weight=1)
        navigation = ttk.Frame(bar)
        navigation.grid(row=0, column=2, sticky="ew")
        navigation.columnconfigure(1, weight=1)
        project = ttk.Menubutton(
            navigation, text=self.catalog.project + "  ▾", width=0, direction="below"
        )
        menu = tk.Menu(project, tearoff=False)
        menu.add_command(label=str(self.catalog.root), state="disabled")
        menu.add_command(
            label=ui("Open folder…", "Открыть папку…"), command=self.choose_project
        )
        menu.add_command(label=ui("Refresh", "Обновить"), command=self.refresh)
        project.config(menu=menu)
        self.project = project
        project.grid(row=0, column=1, sticky="e")
        self.operation = ttk.Label(navigation, style="Operation.TLabel")
        self.meta = ttk.Label(navigation, style="Note.TLabel")
        self.previous = ttk.Button(navigation, style="Link.TButton", command=self.back)
        self.library_tab = ttk.Button(
            navigation, text=ui("Knowledge", "Знания"), command=self.knowledge
        )
        self.context_tab = ttk.Button(
            navigation, text=ui("Context", "Контекст"), command=self.preview
        )
        self.library_tab.grid(row=0, column=0, padx=pixels(8))
        self.context_tab.grid(row=0, column=2, padx=pixels(8))
        self.count = ttk.Label(bar, style="Note.TLabel")
        self.count.grid(row=0, column=3, padx=pixels(10))
        ttk.Button(bar, text="◐", command=self.theme, style="Icon.TButton").grid(
            row=0, column=4
        )
        ttk.Button(bar, text="×", command=self.close, style="Icon.TButton").grid(
            row=0, column=5
        )

        def resize(event: tk.Event[tk.Misc]) -> None:
            project.configure(
                width=min(len(self.catalog.project) + 3, 22)
                if event.width >= pixels(820)
                else 10
            )
            if event.width < pixels(760) or self.operation.winfo_manager():
                self.count.grid_remove()
            else:
                self.count.grid()
            if event.width < pixels(670):
                divider.grid_remove()
                navigation.grid(row=1, column=0, columnspan=6, pady=(pixels(6), 0))
            else:
                divider.grid()
                navigation.grid(row=0, column=2, columnspan=1, pady=0)

        bar.bind("<Configure>", resize)
        ttk.Separator(self.workspace).pack(fill="x")

    def page(self, title: str = "", back: str = "", details: str = "") -> None:
        """Use the brand row for the active operation and its own metadata."""
        for control in (self.operation, self.meta, self.previous):
            control.grid_remove()
        if not title:
            self.library_tab.grid()
            self.context_tab.grid()
            self.project.grid()
            if self.count.master.winfo_width() >= pixels(760):
                self.count.grid()
            return
        for item in (self.library_tab, self.context_tab, self.project, self.count):
            item.grid_remove()
        self.operation.configure(text=title)
        self.operation.grid(row=0, column=0, sticky="w", padx=pixels(12))
        self.meta.configure(text=details)
        self.meta.grid(row=0, column=1, sticky="e")
        if back:
            self.previous.configure(text="←  " + back)
            self.previous.grid(row=0, column=2, padx=pixels(10))

    def theme(self) -> None:
        palette = style.LIGHT if style.colors is style.DARK else style.DARK
        style.apply_theme(self.workspace, palette)

    def choose_project(self) -> None:
        folder = filedialog.askdirectory(
            parent=self.root, initialdir=str(self.catalog.root), mustexist=True
        )
        if folder and self.may_leave():
            self.load(Path(folder))

    def refresh(self) -> None:
        if self.may_leave():
            self.load(self.cwd)

    def may_leave(self) -> bool:
        if self.requests.busy:
            return False
        return (
            not self.draft
            or not self.draft.dirty()
            or messagebox.askyesno(
                "Memory Point",
                ui("Discard unsaved changes?", "Отменить несохранённые изменения?"),
                parent=self.root,
                default="no",
            )
        )

    def close(self) -> None:
        if self.requests.busy:
            return
        elif self.may_leave():
            self.root.destroy()

    def current_page(self) -> ttk.Frame:
        if self.views:
            return self.views[-1]
        assert self.library is not None
        return self.draft or self.library

    def back(self) -> None:
        if self.requests.busy:
            return
        elif self.overlay:
            self.overlay.destroy()
            self.overlay = None
            self.page()
            self.current_page().pack(fill="both", expand=True)
        elif self.views:
            self.views.pop().destroy()
            self.current_page().pack(fill="both", expand=True)
            if not self.views and not self.draft and self.library:
                self.library.return_to_list()
        elif self.draft and self.draft.review:
            self.draft.resume()
        elif self.draft or self.context.winfo_manager():
            self.knowledge()
        elif self.library:
            self.library.return_to_list()

    def knowledge(self) -> None:
        if not self.may_leave():
            return
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None
        returning = self.draft is not None or bool(self.views)
        self.close_views()
        if self.draft:
            self.draft.destroy()
            self.draft = None
        self.context.pack_forget()
        self.page()
        self.context_tab.configure(style="Details.TButton")
        self.library_tab.configure(style="Heading.Details.TButton")
        assert self.library is not None
        self.library.pack(fill="both", expand=True)
        if returning:
            self.library.return_to_list()

    def preview(self) -> None:
        self.knowledge()
        if self.draft:
            return
        assert self.library is not None
        self.library.pack_forget()
        self.page(ui("Context", "Контекст"), ui("Knowledge", "Знания"))
        self.context.pack(fill="both", expand=True)
        self.context.fetch()

    def search(self) -> None:
        if self.requests.busy or not self.library or self.draft or self.overlay:
            return
        if self.views:
            self.knowledge()
        if self.library.winfo_manager():
            self.library.search.focus_set()
            self.library.search.selection_range(0, "end")

    def scroll(self, event: tk.Event[tk.Misc]) -> None:
        widget: tk.Misc | None = event.widget
        while widget is not None:
            if isinstance(widget, ScrollArea):
                widget.scroll(event)
                return
            widget = widget.master

    def submit(self) -> None:
        if (
            self.root.tk.call("grab", "current", self.root)
            or self.requests.busy
            or not self.draft
            or self.views
            or self.overlay
        ):
            return
        if self.draft.review:
            self.draft.review.submit()
        elif self.draft.form.winfo_ismapped():
            self.draft.submit()

    def create(self, kind: str, store: str) -> None:
        self.start(
            application.EditorDraft(
                catalog=self.catalog,
                store=store,
                identity=None,
                fields={
                    "kind": kind,
                    "title": "",
                    "statement": "",
                    "scopes": ["."],
                },
            )
        )

    def original(self, entry: application.CatalogEntry) -> application.EditorDraft:
        return application.EditorDraft(
            catalog=self.catalog,
            store=entry.store,
            identity=entry.identity,
            fields=entry.values,
        )

    def open_entry(self, entry: application.CatalogEntry) -> None:
        if entry.editable:
            self.start(self.original(entry))
        else:
            self.follow(entry)

    def follow(self, entry: application.CatalogEntry) -> None:
        """Open a saved card without changing the catalog selection or draft."""
        assert self.library is not None
        page = Viewer(
            self.workspace,
            self.catalog,
            entry,
            self.library.entries,
            follow=self.follow,
            back=self.back,
            history=lambda: self.history(entry),
            impact=lambda: self.inspect(self.original(entry)),
            edit=None if self.draft else lambda: self.open_entry(entry),
        )
        self.current_page().pack_forget()
        self.views.append(page)
        page.pack(fill="both", expand=True)
        page.card.title.focus_set()

    def close_views(self) -> None:
        while self.views:
            self.views.pop().destroy()

    def start(self, initial: application.EditorDraft) -> None:
        assert self.library is not None
        self.close_views()
        self.library.pack_forget()
        library = self.library
        identity = initial.identity

        def history() -> None:
            assert identity
            self.history(library.entries[identity])

        self.draft = Draft(
            self.workspace,
            initial,
            discard=self.knowledge,
            history=history,
            entries=library.entries,
            follow=self.follow,
            check=self.check,
            page=self.page,
            impact=self.inspect,
        )
        self.draft.pack(fill="both", expand=True)
        self.draft.card.title.focus_set()

    def detail(self, heading: str) -> ttk.Frame:
        assert self.library is not None
        self.current_page().pack_forget()
        self.overlay = ttk.Frame(self.workspace)
        self.overlay.pack(fill="both", expand=True)
        self.page(heading, ui("Back", "Назад"))
        return self.overlay

    def history(self, entry: application.CatalogEntry) -> None:
        parent = self.detail(ui("History", "История"))
        History(parent, self.requests, self.cwd, entry, self.catalog, self.meta).pack(
            fill="both", expand=True
        )

    def inspect(self, proposal: application.EditorDraft) -> None:
        heading = ui("Impact", "Что затронуто")

        def read() -> application.ImpactReport:
            with RequestPipeline("editor") as request:
                return request.run(application.inspect_impact, proposal, cwd=self.cwd)

        def show(report: application.ImpactReport) -> None:
            panel = ImpactPanel(self.detail(heading), report, proposal)
            source = (
                ui("Draft", "Черновик") if report.draft else ui("Saved", "Сохранено")
            )
            self.meta.configure(text=f"{source} · {report.store}")
            panel.pack(fill="both", expand=True, pady=(pixels(12), 0))

        self.requests.run(heading, read, show, self.problem)

    def problem(self, message: str) -> None:
        if self.draft and self.draft.review:
            self.draft.review.error.configure(text=message)
        elif self.draft and not self.views:
            self.draft.card.show_error(message)
        else:
            messagebox.showerror("Memory Point", message, parent=self.root)

    def check(self, proposal: application.EditorDraft) -> None:
        # Save is the user's decision on this immutable form snapshot. The
        # channel is local to this call and accepts only the displayed batch.
        decision = Answer("approve")

        def confirm(request: ConfirmationRequest) -> Answer | None:
            return decision if proposal.matches(request) else None

        def save() -> application.DraftResult:
            with RequestPipeline("editor") as request:
                return request.run(
                    application.save_draft,
                    proposal,
                    cwd=self.cwd,
                    channels={ConfirmationMode.GUI: confirm},
                )

        def finish(receipt: application.DraftResult) -> None:
            assert self.draft is not None
            if isinstance(receipt, Published):
                self.draft.destroy()
                self.draft = None
                self.knowledge()
                self.load(self.cwd, receipt.saved_id)
            elif isinstance(receipt, PendingReview):
                self.draft.review_candidates(proposal, receipt.candidates)
            elif isinstance(receipt, Unchanged):
                self.problem(f"Unchanged: {receipt.identity}.")
            else:
                self.problem(change_text(receipt))

        self.requests.run(ui("Review", "Проверка"), save, finish, self.problem)

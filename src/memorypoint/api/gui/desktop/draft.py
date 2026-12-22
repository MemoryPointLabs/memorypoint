"""An in-memory desktop draft, including the decisions needed before review."""

from __future__ import annotations

from collections.abc import Callable
from tkinter import messagebox, ttk

from memorypoint import application
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import Flow, panel, ui
from memorypoint.api.gui.widgets.card import Card
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.gui.widgets.version import VersionSwitch
from memorypoint.api.rendering.warnings import warning_texts
from memorypoint.domain.records.json import same_json
from memorypoint.domain.records.kinds import CATALOG

from .related import Related
from .viewer import saved_card


class Draft(ttk.Frame):
    """Own the form and preserve it through analysis and explicit review."""

    def __init__(
        self,
        parent: ttk.Frame,
        initial: application.EditorDraft,
        *,
        discard: Callable[[], None],
        page: Callable[[str], None],
        history: Callable[[], None],
        entries: dict[str, application.CatalogEntry],
        follow: Callable[[application.CatalogEntry], None],
        check: Callable[[application.EditorDraft], None],
        impact: Callable[[application.EditorDraft], None],
    ) -> None:
        super().__init__(parent, padding=(0, pixels(12), 0, 0))
        self.initial = initial
        self.page = page
        self.check = check
        self.form = ttk.Frame(self)
        self.form.pack(fill="both", expand=True)
        self.pending: Related | None = None
        self.area = ScrollArea(self.form)
        body = panel(self.area.body)
        body.pack(fill="x")
        stripe = ttk.Frame(body, width=pixels(3), style="Stripe.TFrame")
        stripe.pack(side="left", fill="y")
        self.content = panel(body)
        self.content.pack(fill="x", expand=True)
        self.entries = entries
        self.follow = follow
        self.original: Card | None = None
        self.versions = None
        notice = ""
        if initial.identity:
            self.versions = VersionSwitch(self.content, stripe, self.version)
            notice = "\n".join(warning_texts(entries[initial.identity].warnings))
        self.card = Card(
            self.content,
            {"proposed": initial.fields, "previous": [], "notice": notice},
            scroll=self.area,
            project=initial.catalog.project,
            root=initial.catalog.root,
            store=initial.store,
            stores=(initial.store,) if initial.identity else initial.catalog.stores,
            selectors=initial.catalog.project_selectors,
        )
        self.untouched = self.card.read()
        heading = self.card.heading
        if initial.identity:
            heading = ui("Edit " + self.card.kind, CATALOG[self.card.kind].edit)
        ttk.Label(self.form, text=heading, style="Brand.TLabel").pack(
            anchor="w", pady=(0, pixels(10))
        )
        actions = ttk.Frame(self.form)
        actions.pack(side="bottom", fill="x", pady=(pixels(10), 0))
        primary = ttk.Frame(actions)
        primary.pack(side="right")
        ttk.Button(primary, text=ui("Cancel", "Отмена"), command=discard).pack(
            side="left", padx=pixels(8)
        )
        self.save = ttk.Button(
            primary,
            text=ui("Save", "Сохранить"),
            style="Primary.TButton",
            command=self.submit,
        )
        self.save.pack(side="left")
        links = Flow(actions)
        links.pack(side="left", fill="x", expand=True)
        if initial.identity:
            ttk.Button(
                links,
                text=ui("History", "История"),
                style="Details.TButton",
                command=history,
            )
        self.impact = ttk.Button(
            links,
            text=ui("Impact", "Что затронуто"),
            style="Details.TButton",
            command=lambda: self.read(impact),
        )
        links.arrange()
        ttk.Separator(self.form).pack(side="bottom", fill="x", pady=(pixels(8), 0))
        self.card.pack(fill="x", expand=True)
        self.area.pack(fill="both", expand=True)

    def version(self, before: bool) -> None:
        assert self.versions and self.initial.identity
        if before and self.original is None:
            self.original = saved_card(
                self.content,
                self.area,
                self.initial.catalog,
                self.entries[self.initial.identity],
                self.entries,
                self.follow,
            )
        self.versions.show(before, self.card, self.original)
        for button in (self.save, self.impact):
            button.state(["disabled" if before else "!disabled"])

    def dirty(self) -> bool:
        if self.pending and self.pending.edits:
            return True
        try:
            fields = self.card.read()
        except ValueError:
            return True
        return self.initial.store != self.card.scope.store.get() or not same_json(
            fields, self.untouched
        )

    def read(self, action: Callable[[application.EditorDraft], None]) -> None:
        self.card.error.pack_forget()
        try:
            fields = self.card.read()
        except ValueError as error:
            self.card.show_error(str(error))
        else:
            action(
                application.EditorDraft(
                    catalog=self.initial.catalog,
                    store=self.card.scope.store.get(),
                    identity=self.initial.identity,
                    fields=fields,
                )
            )

    @property
    def review(self) -> Related | None:
        return self.pending if self.pending and self.pending.winfo_manager() else None

    def submit(self) -> None:
        if not self.review and not (self.versions and self.versions.before):
            self.read(self.save_form)

    def save_form(self, proposal: application.EditorDraft) -> None:
        if self.pending and self.pending.edits:
            if self.pending.proposal.store == proposal.store:
                self.pending.update_source(proposal)
                self.show_related()
                return
            if not messagebox.askyesno(
                "Memory Point",
                ui(
                    "Discard related edits in the previous store?",
                    "Отменить правки связанных записей в прежнем хранилище?",
                ),
                parent=self,
                default="no",
            ):
                return
        if self.pending:
            self.pending.destroy()
            self.pending = None
        self.check(proposal)

    def resume(self) -> None:
        if self.pending:
            self.pending.pack_forget()
            self.page("")
            self.form.pack(fill="both", expand=True)

    def show_related(self) -> None:
        assert self.pending
        self.form.pack_forget()
        title = ui("Related records", "Связанные записи")
        self.page(f"{title} · {len(self.pending.candidates)}")
        self.pending.pack(fill="both", expand=True)

    def review_candidates(
        self,
        proposal: application.EditorDraft,
        candidates: tuple[application.ReviewCandidate, ...],
    ) -> None:
        """New dependencies extend the visible batch before any write."""
        if not self.pending:
            self.pending = Related(
                self, proposal, self.entries, self.resume, self.check
            )
        self.pending.display(candidates)
        self.show_related()

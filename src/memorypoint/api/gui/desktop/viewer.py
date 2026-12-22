"""Read saved knowledge with the same card and scopes as the draft editor."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from tkinter import ttk

from memorypoint import application
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import Flow, panel, ui
from memorypoint.api.gui.widgets.card import Card, wrapped
from memorypoint.api.gui.widgets.fields import text_editor
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.gui.widgets.sections import LINKS
from memorypoint.api.rendering.warnings import warning_texts
from memorypoint.domain.records.kinds import CATALOG


def kind_label(name: str) -> str:
    """Name a record type in the desktop language."""
    return ui(name.upper() if name == "adr" else name.capitalize(), CATALOG[name].label)


def state_label(name: str) -> str:
    return {
        "active": ui("Active", "Активна"),
        "outdated": ui("Outdated", "Устарела"),
        "closed": ui("Closed", "Закрыта"),
        "replaced": ui("Replaced", "Заменена"),
    }.get(name, name)


def saved_card(
    parent: ttk.Frame,
    area: ScrollArea,
    catalog: application.EditorCatalog,
    entry: application.CatalogEntry,
    entries: dict[str, application.CatalogEntry],
    follow: Callable[[application.CatalogEntry], None],
) -> Card:
    """Use the catalog snapshot for both Before and linked read-only cards."""
    card = Card(
        parent,
        {
            "proposed": entry.values,
            "previous": [],
            "notice": f"{state_label(entry.state)}   ·   {entry.modified}",
        },
        scroll=area,
        project=catalog.project,
        root=catalog.root,
        store=entry.store,
        stores=(entry.store,),
        selectors=catalog.project_selectors,
        readonly=True,
    )
    for warning in warning_texts(entry.warnings):
        wrapped(card.statement_bar, warning, "Card.Error.TLabel")
    links = card.details.fields[LINKS]
    for name in ("related", "question_id"):
        value = entry.values.get(name)
        if not value:
            continue
        for source in value if isinstance(value, list) else [value]:
            target = entries.get(entry.links.get(str(source), str(source)))
            if target:
                ttk.Button(
                    links.controls[name],
                    text=target.title + "  ›",
                    style="Card.Link.TButton",
                    command=partial(follow, target),
                ).pack(fill="x")
    page = card.details.pages[LINKS]
    wrapped(page, ui("Record ID", "Идентификатор записи"), "Card.Field.TLabel")
    identity = text_editor(page, entry.identity, "Code", inline=True)
    identity.configure(state="disabled")
    identity.pack(fill="x")
    return card


class Viewer(ttk.Frame):
    """Navigation and actions around one read-only card."""

    def __init__(
        self,
        parent: ttk.Frame,
        catalog: application.EditorCatalog,
        entry: application.CatalogEntry,
        entries: dict[str, application.CatalogEntry],
        *,
        follow: Callable[[application.CatalogEntry], None],
        back: Callable[[], None],
        history: Callable[[], None],
        impact: Callable[[], None],
        edit: Callable[[], None] | None,
    ) -> None:
        super().__init__(parent)
        ttk.Button(
            self, text=ui("←  Back", "←  Назад"), style="Link.TButton", command=back
        ).pack(anchor="w", pady=pixels(8))
        actions = Flow(self)
        actions.pack(side="bottom", fill="x", pady=(pixels(8), 0))
        for label, action in (
            (ui("History", "История"), history),
            (ui("Impact", "Что затронуто"), impact),
        ):
            ttk.Button(actions, text=label, style="Link.TButton", command=action)
        if edit and entry.editable:
            ttk.Button(actions, text=ui("Edit", "Изменить"), command=edit)
        actions.arrange()
        self.area = ScrollArea(self)
        self.area.pack(fill="both", expand=True)
        body = panel(self.area.body)
        body.pack(fill="x")
        ttk.Frame(body, width=pixels(3), style="Stripe.TFrame").pack(
            side="left", fill="y"
        )
        self.card = saved_card(body, self.area, catalog, entry, entries, follow)
        self.card.pack(fill="x", expand=True)

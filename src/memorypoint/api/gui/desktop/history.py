"""Chronological versions of a knowledge card, including merged histories."""

from __future__ import annotations

from datetime import datetime
from functools import partial
from pathlib import Path
from tkinter import ttk

from memorypoint import application
from memorypoint.api.gui.theme import icons
from memorypoint.api.gui.theme.geometry import pixels
from memorypoint.api.gui.theme.style import fonts, ui
from memorypoint.api.gui.widgets.card import Card, wrapped
from memorypoint.api.gui.widgets.scope import count_label
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.rendering.warnings import warning_texts
from memorypoint.application.records.models import (
    GetRecordParams,
    RecordResult,
    Version,
)
from memorypoint.application.request.pipeline import RequestPipeline
from memorypoint.domain.records.form import FORM, editable_card
from memorypoint.domain.records.json import json_value, same_json
from memorypoint.domain.records.profile import profile_properties

from .sections import disclosure, group, heading
from .tasks import Requests
from .viewer import state_label


def change_label(version: Version, versions: dict[str, Version]) -> str:
    record = version.record
    parents = record.get("replaces") or []
    if not parents:
        return ui("Created", "Запись создана")
    if len(parents) > 1:
        return ui("Merged", "Объединение записей")
    previous = versions.get(parents[0])
    if not previous or previous.record["kind"] != record["kind"]:
        return record["title"]
    changes = [
        ui(field.english, field.label)
        for field in FORM[record["kind"]]
        if not same_json(record.get(field.name), previous.record.get(field.name))
    ]
    return ", ".join(changes) or record["title"]


class History(ttk.Frame):
    def __init__(
        self,
        parent: ttk.Frame,
        requests: Requests,
        cwd: Path,
        entry: application.CatalogEntry,
        catalog: application.EditorCatalog,
        meta: ttk.Label,
    ) -> None:
        super().__init__(parent)
        self.requests = requests
        self.cwd = cwd
        self.entry = entry
        self.catalog = catalog
        self.meta = meta
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=pixels(10))
        choose = ttk.Button(
            bar,
            text=ui("At that time", "На этот момент") + "  ⌄",
            style="Apply.TButton",
            command=self.toggle,
        )
        choose.pack(side="right")
        icons.attach(choose, "calendar")
        heading(bar, entry.kind, entry.title)
        self.controls = ttk.Frame(self)
        self.when = ttk.Entry(self.controls, font=fonts["Code"], width=26)
        self.when.insert(0, datetime.now().astimezone().isoformat(timespec="seconds"))
        self.when.bind("<Return>", lambda e: self.fetch(self.when.get()))
        self.when.pack(side="left")
        ttk.Button(
            self.controls,
            text=ui("Show", "Показать"),
            command=lambda: self.fetch(self.when.get()),
        ).pack(side="left", padx=pixels(8))
        ttk.Button(
            self.controls,
            text=ui("All history", "Вся история"),
            command=self.fetch,
            style="Link.TButton",
        ).pack(side="left")
        self.area = ScrollArea(self)
        self.area.pack(fill="both", expand=True)
        self.fetch()

    def toggle(self) -> None:
        if self.controls.winfo_manager():
            self.controls.pack_forget()
            self.fetch()
        else:
            self.controls.pack(before=self.area, fill="x", pady=pixels(6))
            self.when.focus_set()

    def fetch(self, when: str | None = None) -> None:
        def read() -> RecordResult:
            with RequestPipeline("editor") as request:
                params = GetRecordParams(
                    store=self.entry.store,
                    ids=(self.entry.identity,),
                    details=True,
                    history=when is None,
                    as_of=when,
                    known_at=when,
                )
                result = request.run(application.get_record, params, cwd=self.cwd)
                if not isinstance(result, RecordResult):
                    raise ValueError(f"Expected history of {self.entry.identity}")
                return result

        self.meta.configure(text="")
        for child in self.area.body.winfo_children():
            child.destroy()
        self.area.canvas.yview_moveto(0)

        def failed(message: str) -> None:
            wrapped(self.area.body, message, "Error.TLabel")

        self.requests.run(
            ui("Reading history", "Чтение истории"),
            read,
            lambda result: self.show(result, when),
            failed,
        )

    def show(self, result: RecordResult, when: str | None) -> None:
        for problem in result.problems:
            wrapped(self.area.body, problem, "Error.TLabel")
        for view in result.records:
            if when:
                wrapped(self.area.body, when, "Note.TLabel")
                self.card(view, result.local_key, self.area.body)
                continue
            versions = {v.record["id"]: v for v in view.history}
            self.meta.configure(
                text=count_label(
                    len(versions), "version", ("версия", "версии", "версий")
                )
            )
            day = ""
            rows = self.area.body
            for index, version in enumerate(reversed(view.history)):
                record = version.record
                date = datetime.fromisoformat(record["created_at"]).astimezone()
                if day != date.strftime("%d.%m.%Y"):
                    day = date.strftime("%d.%m.%Y")
                    rows = group(self.area.body, day, "calendar", journal=True)
                author = record["author"]
                name = (
                    author.get("git_name")
                    or author.get("username")
                    or author["name"]
                    or "—"
                )
                number = len(versions) - index
                current = version.state == "active" and not any(
                    mark.kind in ("future", "expired") for mark in version.warnings
                )
                disclosure(
                    rows,
                    ui(f"Version {number}", f"Версия {number}")
                    + "      "
                    + change_label(version, versions),
                    name,
                    partial(self.card, version, result.local_key),
                    prefix=date.strftime("%H:%M"),
                    badge=ui("Current", "Текущая") if current else "",
                )

    def card(self, version: Version, key: str, parent: ttk.Frame) -> None:
        record = version.record
        values = editable_card(record, key)
        if record["kind"] == "profile":
            values["properties"] = profile_properties(record["properties"])
        notice = "\n".join(
            [
                f"{state_label(version.state)}  ·  {record['id']}",
                *warning_texts(version.warnings),
            ]
        )
        Card(
            parent,
            {
                "proposed": json_value(values, "history"),
                "previous": [],
                "notice": notice,
            },
            scroll=self.area,
            project=self.catalog.project,
            root=self.catalog.root,
            store=self.entry.store,
            stores=(self.entry.store,),
            selectors=self.catalog.project_selectors,
            readonly=True,
        ).pack(fill="x")

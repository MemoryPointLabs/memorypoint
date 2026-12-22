"""Read-only evidence for a selected record or an unsaved draft."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from tkinter import ttk

from memorypoint import application
from memorypoint.api.gui.theme.icons import Symbol
from memorypoint.api.gui.theme.style import ui
from memorypoint.api.gui.widgets.card import wrapped
from memorypoint.api.gui.widgets.scroll import ScrollArea
from memorypoint.api.rendering.scope import scopes_text
from memorypoint.domain.records.ids import short_id

from .sections import disclosure, group

REASONS = {
    "replacement": ui("Both replace", "Обе версии заменяют"),
    "fact": ui("Different values for key", "Разные значения ключа"),
    "property": ui("Different properties", "Разные значения свойств"),
    "cites a changed version": ui("Incoming link", "Входящая ссылка"),
    "related": ui("Outgoing link", "Исходящая ссылка"),
    "answers": ui("Answers question", "Ответ на вопрос"),
    "was answering": ui("Previous answer to", "Прежняя связь с вопросом"),
    "same entity": ui("Same entity", "Тот же объект"),
    "same fact key": ui("Same fact key", "Тот же ключ факта"),
    "same title": ui("Same title", "Одинаковый заголовок"),
    "mentioned entity": ui("Mentioned entity", "Упоминание объекта"),
    "similar wording": ui("Shared terms", "Общие слова"),
}


class ImpactPanel(ScrollArea):
    """Inspect evidence without opening files or modifying decisions."""

    def __init__(
        self,
        master: ttk.Frame,
        report: application.ImpactReport,
        draft: application.EditorDraft,
    ) -> None:
        super().__init__(master)
        source = ui("Draft", "Черновик") if report.draft else ui("Saved", "Сохранено")
        status = ""
        if not report.effective:
            status = ui(
                "Outside effective period. Conflicts not checked.",
                "Вне срока действия. Конфликты не проверялись.",
            )
        elif report.conflicts:
            status = (
                ui("Formal conflicts", "Формальные конфликты")
                + f" · {len(report.conflicts)}"
            )
        disclosure(
            self.body,
            report.title,
            status,
            f"{source} · {report.store} · {report.at}\n"
            f"{draft.fields.get('statement') or ''}",
            kind=str(draft.fields["kind"]),
            source=True,
            badge=""
            if status
            else ui("No formal conflicts", "Формальных конфликтов нет"),
        )
        entries = {e.identity: e for e in draft.catalog.entries}
        sections: tuple[tuple[str, Symbol, tuple[application.Finding, ...]], ...] = (
            (ui("Formal conflicts", "Формальные конфликты"), "note", report.conflicts),
            (ui("Direct links", "Прямые связи"), "link", report.links),
            (ui("Possible matches", "Возможные совпадения"), "match", report.matches),
        )
        for title, symbol, rows in sections:
            if not rows:
                continue
            section = group(self.body, title, symbol, len(rows), journal=True)
            for row in rows:
                evidence = row.evidence
                if row.citations:
                    evidence = tuple(
                        f"{short_id(citing)} → {short_id(cited)}"
                        for citing, cited in row.citations
                    )
                elif row.reason in {
                    "replacement",
                    "related",
                    "answers",
                    "was answering",
                }:
                    evidence = tuple(map(short_id, evidence))
                details = [", ".join(evidence)]
                if not row.local:
                    details.append(ui("Other project", "Другой проект"))
                if row.starts:
                    details.append(ui("From ", "С ") + row.starts)
                scope = scopes_text(
                    row.scopes, row.exclusions, local_key=report.local_key
                )
                details.append(f"{scope}   ·   {short_id(row.identity)}")
                entry = entries.get(row.identity)
                if entry and entry.values.get("statement"):
                    details.append(str(entry.values["statement"]))
                disclosure(
                    section,
                    row.title,
                    REASONS[row.reason],
                    "\n".join(filter(None, details)),
                    kind=entry.kind if entry else "note",
                )
        if not (report.conflicts or report.links or report.matches):
            wrapped(
                self.body,
                ui(
                    "No links or matches in this store.",
                    "В хранилище нет связей или совпадений.",
                ),
                "Note.TLabel",
            )
        self.files(report)

    def files(self, report: application.ImpactReport) -> None:
        files = report.files
        section = group(
            self.body,
            ui("Project files", "Файлы проекта"),
            "folder",
            len(files.targets),
            journal=True,
        )
        if files.unavailable:
            wrapped(
                section,
                ui(
                    "File search unavailable or interrupted. Results are incomplete.",
                    "Поиск по файлам недоступен или прерван. Результат неполный.",
                ),
                "Error.TLabel",
            )
        if files.skipped:
            wrapped(
                section,
                ui(
                    f"Skipped or partially read · {files.skipped}",
                    f"Пропущено или прочитано частично · {files.skipped}",
                ),
                "Error.TLabel",
            )
        if files.truncated:
            wrapped(
                section,
                ui(
                    f"First {len(files.locations)} references only.",
                    f"Показаны первые {len(files.locations)} ссылок.",
                ),
                "Error.TLabel",
            )
        if not files.targets and not files.unavailable:
            wrapped(
                section,
                ui(
                    "No explicit path to a tracked file.",
                    "Не найдено явных путей к отслеживаемым файлам.",
                ),
                "Note.TLabel",
            )
        locations: dict[Path, list[str]] = {}
        for ref in files.locations:
            locations.setdefault(ref.target, []).append(
                f"{ref.path.as_posix()}:{ref.line}"
            )
        for path, sources in report.sources.items():
            refs = locations.get(path, [])
            disclosure(
                section,
                path.name,
                ui("References", "Упоминания") + f" · {len(refs)}",
                partial(self.references, path, sources, refs),
                kind="file",
            )
        wrapped(
            section,
            ui(
                "Only literal paths in tracked files. Click a location to copy it.",
                "Точные пути в Git. Нажмите на ссылку, чтобы её скопировать.",
            ),
            "Note.TLabel",
        )

    def references(
        self, path: Path, sources: tuple[str, ...], refs: list[str], parent: ttk.Frame
    ) -> None:
        wrapped(parent, path.as_posix() + "  ·  " + " · ".join(sources))
        for location in refs:
            ttk.Button(
                parent,
                text=location,
                style="Card.Link.TButton",
                command=partial(self.copy, location),
            ).pack(anchor="w")

    def copy(self, location: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(location)

"""Build editors from the same field definitions used by Memory Point."""

from __future__ import annotations

import json
import sys
import tkinter as tk
from collections.abc import Callable
from difflib import SequenceMatcher
from functools import partial
from math import ceil
from tkinter import font, ttk
from typing import Literal

from memorypoint.api.gui.theme import style
from memorypoint.api.gui.theme.geometry import pixels, visible_text_height
from memorypoint.api.gui.theme.style import (
    RUSSIAN,
    Flow,
    paired_fields,
    scroll_on_overflow,
    ui,
)
from memorypoint.domain.records.fields import Field
from memorypoint.domain.records.json import JSONValue, json_value, same_json

Reader = Callable[[], JSONValue]


def _unique_properties(pairs: list[tuple[str, object]]) -> dict[str, object]:
    properties: dict[str, object] = {}
    for key, value in pairs:
        if key in properties:
            raise ValueError(f"Properties contain the same key twice: {key!r}.")
        properties[key] = value
    return properties


def text_editor(
    parent: ttk.Frame,
    initial: str,
    role: Literal["Body", "Code", "Title"] = "Body",
    *,
    inline: bool = False,
) -> tk.Text:
    """Fit the wrapped text to its actual column, then scroll long drafts."""
    if not inline:
        parent.configure(
            style="Text.TFrame",
            borderwidth=pixels(1),
            padding=ttk.Style().lookup("TEntry", "padding"),
        )
    editor = tk.Text(
        parent,
        width=1,
        height=1,
        wrap="word",
        undo=True,
        font=style.fonts[role],
        borderwidth=0,
        highlightthickness=0,
        insertwidth=pixels(2),
        padx=0,
        pady=0,
    )

    def paint(event: tk.Event[tk.Misc] | None = None) -> None:
        p = style.colors
        editor.configure(
            foreground=p.ink,
            insertbackground=p.ink,
            selectbackground=p.accent,
            selectforeground=p.on_accent,
            background=p.panel if inline and not parent.instate(["focus"]) else p.field,
        )

    editor.bind("<FocusIn>", lambda event: parent.state(["focus"]))
    editor.bind("<FocusOut>", lambda event: parent.state(["!focus"]))
    editor.bind("<FocusIn>", paint, add="+")
    editor.bind("<FocusOut>", paint, add="+")
    editor.bind("<<ThemeChanged>>", paint)
    paint()
    editor.insert("1.0", initial)
    editor.edit_reset()
    if role == "Title":
        editor.bind("<Return>", lambda event: "break")
    else:
        scroll_on_overflow(parent, editor)

    line_height = font.nametofont(style.fonts[role]).metrics("linespace")

    def fit_lines(event: tk.Event[tk.Misc]) -> None:
        if not editor.winfo_ismapped() or editor.winfo_width() <= 1:
            return
        height = visible_text_height(editor)
        if height is None:
            # Several events can arrive before Tk applies a requested height.
            # Grow from the actual viewport so they all request the same size.
            lines = 2 * max(1, editor.winfo_height() // line_height)
        else:
            lines = ceil(height / line_height)
        if role != "Title":
            lines = min(lines, 12 if role == "Code" else 10)
        if lines != int(editor.cget("height")):
            editor.configure(height=lines)

    editor.bind("<Map>", fit_lines)
    editor.bind("<Configure>", fit_lines)

    def modified(event: tk.Event[tk.Text]) -> None:
        if editor.edit_modified():
            editor.edit_modified(False)
            fit_lines(event)
            editor.event_generate("<<DraftChanged>>")

    editor.edit_modified(False)
    editor.bind("<<Modified>>", modified)

    def advance(event: tk.Event[tk.Text]) -> str:
        following = event.widget.tk_focusNext()
        if following is not None:
            following.focus_set()
        return "break"

    editor.bind("<Tab>", advance)

    def submit(event: tk.Event[tk.Text]) -> str:
        # Text's class binding otherwise inserts a newline before the toplevel
        # receives the shortcut.
        editor.winfo_toplevel().event_generate("<<ReviewOrSave>>")
        return "break"

    editor.bind("<Control-Return>", submit)
    if sys.platform == "darwin":
        editor.bind("<Command-Return>", submit)
    return editor


def scalar(parent: ttk.Frame, field: Field, initial: JSONValue) -> Reader:
    """Return a reader for one input, preserving JSON types and enum keys."""
    if field.type == "json_object":
        body = json.dumps(
            initial if initial is not None else {}, indent=2, ensure_ascii=False
        )
        editor = text_editor(parent, body, "Code")
        editor.pack(fill="x", expand=True)

        def properties() -> JSONValue:
            try:
                raw = json.loads(
                    editor.get("1.0", "end-1c"), object_pairs_hook=_unique_properties
                )
                return json_value(raw, field.name)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{field.name}, line {exc.lineno}: {exc.msg}") from exc

        return properties

    text = str(initial) if initial is not None else ""
    if field.type == "text" or field.name == "steps" or "\n" in text:
        inline = field.name in ("decided_by", "rationale", "context") and bool(text)
        editor = text_editor(parent, text, inline=inline)
        editor.pack(fill="x", expand=True)
        return lambda: editor.get("1.0", "end-1c")

    if field.type == "enum":
        choices = field.values if field.required else ("", *field.values)
        labels = tuple(v.capitalize().replace("-", " ") for v in field.values)
        if RUSSIAN:
            labels = tuple(field.choices.values())
        if not field.required:
            labels = ("", *labels)
        subtype = field.name == "type"
        box = ttk.Combobox(
            parent,
            values=labels,
            state="readonly",
            width=max(map(len, labels)) if subtype else 12,
            style="Type.TCombobox" if subtype else "TCombobox",
            font=style.fonts["Row" if subtype else "Body"],
        )
        if text or not field.required:
            box.current(choices.index(text))
        box.pack(fill="x")
        return lambda: choices[box.current()] if box.get() else None
    entry = ttk.Entry(parent)
    entry.insert(0, text)
    entry.pack(fill="x", expand=True)
    return entry.get


def _add(field: Field) -> str:
    return "+  " + ui(
        "Add " + field.english.lower().removesuffix("s"), field.action or field.label
    )


def previous(
    parent: ttk.Frame, value: JSONValue, *, removed: bool = False, inline: bool = False
) -> None:
    """Wrap the entire previous value without restricting long lines."""
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        text = "\n".join(str(v) for v in value)
    elif isinstance(value, str):
        text = value
    else:
        text = json.dumps(value, indent=2, ensure_ascii=False)
    label = ttk.Label(
        parent,
        text=(ui("−  Removed", "−  Удалено") if removed else ui("Before", "Было"))
        + "     "
        + text,
        style="Removed.TLabel" if removed else "Card.Note.TLabel",
        wraplength=pixels(500),
    )
    if inline:
        label.pack(side="left", fill="x", expand=True, padx=(pixels(10), 0))
    else:
        label.pack(fill="x", pady=(pixels(4), pixels(6)))
    label.bind(
        "<Configure>",
        lambda event: label.configure(wraplength=max(1, event.width - pixels(20))),
    )


class Rows:
    """An ordered list with insertions, replacements and deletions in context."""

    def __init__(
        self,
        parent: ttk.Frame,
        field: Field,
        initial: JSONValue,
        old: JSONValue,
        actions: Flow,
        heading: ttk.Frame,
    ) -> None:
        self.field = field
        self.frame = style.panel(parent)
        self.frame.pack(fill="x")
        self.rows: list[tuple[ttk.Frame, ttk.Label, Reader]] = []
        if field.name == "steps":
            ttk.Button(
                actions, text=_add(field), command=self.add, style="Card.Link.TButton"
            )
        else:
            ttk.Button(
                parent, text=_add(field), command=self.add, style="Card.Link.TButton"
            ).pack(anchor="w", pady=(pixels(4), 0))
        values = initial if isinstance(initial, list) else []
        if field.name == "steps" and isinstance(old, list):
            self.steps(heading, list(map(str, old)), list(map(str, values)))
        else:
            for element in values:
                self.add(element)
        if initial is None and old is None:
            self.add()

    def steps(self, heading: ttk.Frame, before: list[str], after: list[str]) -> None:
        """Pair replacements only within a changed run between unchanged steps."""
        added = removed = changed = 0
        for op, i, j, start, end in SequenceMatcher(
            None, before, after, autojunk=False
        ).get_opcodes():
            if op == "equal":
                for text in after[start:end]:
                    self.add(text)
                continue
            pairs = min(j - i, end - start)
            for offset in range(pairs):
                self.add(after[start + offset], before=before[i + offset])
            for text in before[i + pairs : j]:
                previous(self.frame, text, removed=True)
            for text in after[start + pairs : end]:
                self.add(text, added=True)
            changed += pairs
            removed += j - i - pairs
            added += end - start - pairs
        labels = []
        for count, single, plural in (
            (added, ui("1 step added", "Добавлен 1 шаг"), ui("Added", "Добавлено")),
            (changed, ui("1 step changed", "Изменён 1 шаг"), ui("Changed", "Изменено")),
            (removed, ui("1 step removed", "Удалён 1 шаг"), ui("Removed", "Удалено")),
        ):
            if count:
                labels.append(single if count == 1 else f"{plural} {count}")
        if labels:
            ttk.Label(
                heading, text="  ·  ".join(labels), style="Card.Accent.TLabel"
            ).pack(side="right")

    def add(
        self,
        initial: JSONValue = None,
        *,
        before: str | None = None,
        added: bool = False,
    ) -> None:
        row = style.panel(self.frame)
        row.pack(fill="x", pady=pixels(3))
        changed = before is not None or added
        number = ttk.Label(
            row,
            text=str(len(self.rows) + 1),
            anchor="center",
            width=3,
            style="Card.Accent.TLabel" if changed else "Card.Note.TLabel",
        )
        number.pack(side="left", anchor="n", pady=pixels(7))
        menu = ttk.Menubutton(
            row, style="Card.TMenubutton", text="···", direction="below", cursor="hand2"
        )
        options = tk.Menu(menu, tearoff=False)
        for label, offset in (
            (ui("Move up", "Выше"), -1),
            (ui("Move down", "Ниже"), 1),
            (ui("Remove", "Удалить"), 0),
        ):
            options.add_command(label=label, command=partial(self.move, row, offset))
        menu.configure(menu=options)
        menu.pack(side="right", anchor="n", padx=(pixels(6), 0))
        if added:
            ttk.Label(row, text="+  ", style="Card.Accent.TLabel").pack(side="left")
        content = style.panel(row)
        content.pack(fill="x", expand=True)
        if before is not None:
            previous(content, before)
            ttk.Label(
                content, text=ui("After", "Станет"), style="Card.Accent.TLabel"
            ).pack(anchor="w", pady=(0, pixels(4)))
            content = style.panel(content)
            content.pack(fill="x")
        if self.field.fields:
            values = initial if isinstance(initial, dict) else {}
            read: Reader = Fields(content, self.field.fields, values).read
        else:
            read = scalar(content, self.field, initial)
        self.rows.append((row, number, read))
        if initial is None:
            content.winfo_children()[0].focus_set()
            self.frame.event_generate("<<DraftChanged>>")

    def move(self, row: ttk.Frame, offset: int) -> None:
        index = next(i for i, (frame, _, _) in enumerate(self.rows) if frame == row)
        if offset == 0:
            self.rows.pop(index)
            row.destroy()
        elif 0 <= index + offset < len(self.rows):
            neighbour = self.rows[index + offset][0]
            if offset < 0:
                row.pack_configure(before=neighbour)
            else:
                row.pack_configure(after=neighbour)
            self.rows.insert(index + offset, self.rows.pop(index))
        else:
            return
        for position, (_, number, _) in enumerate(self.rows, 1):
            number.configure(text=str(position))
        self.frame.event_generate("<<DraftChanged>>")

    def read(self) -> list[JSONValue]:
        return [read() for _, _, read in self.rows]


class Fields:
    """One editor per field, including nested objects and optional controls."""

    def __init__(
        self,
        parent: ttk.Frame,
        definitions: tuple[Field, ...],
        initial: dict[str, JSONValue],
        old: dict[str, JSONValue] | None = None,
    ) -> None:
        self.readers: dict[str, Reader] = {}
        self.controls: dict[str, ttk.Frame] = {}
        self.panels: dict[str, ttk.Frame] = {}
        self.optional: dict[str, ttk.Button] = {}
        self.fields = definitions
        self.main = style.panel(parent)
        self.main.pack(fill="x")
        self.actions = Flow(parent)
        self.actions.pack(fill="x", pady=(pixels(6), 0))
        for field in definitions:
            value = initial.get(field.name)
            before = old.get(field.name) if old else None
            if (
                field.needs_value(initial)
                or value is not None
                or before is not None
                or field.type in ("text", "boundary", "enum")
            ):
                self.add(
                    field,
                    value,
                    before,
                    changed=bool(old) and not same_json(value, before),
                )
        for field in definitions:
            if field.name not in self.readers:
                self.optional[field.name] = ttk.Button(
                    self.actions,
                    text=_add(field),
                    style="Card.Link.TButton",
                    command=partial(self.reveal, field),
                )
        self.actions.arrange()

    def reveal(self, field: Field) -> None:
        self.optional.pop(field.name).destroy()
        self.add(field, None)
        self.actions.arrange()
        self.controls[field.name].winfo_children()[0].focus_set()

    def field_panel(self, field: Field) -> ttk.Frame:
        """Place a conditional input beside its selector, sharing the error row."""
        pairs = {
            "why": "when",
            "effective_until": "effective_from",
            "value": "key",
            "observed_at": "known_how",
        }
        first = pairs.get(field.name, "")
        if first in self.panels:
            row = self.panels[first]
            panel = style.panel(row)
            selector = self.controls[first].master
            assert isinstance(selector, ttk.Frame)
            paired_fields(row, selector, panel)
        else:
            row = style.panel(self.main)
            row.pack(fill="x", pady=(pixels(12), 0))
            if field.type == "enum" or field.name in pairs.values():
                panel = style.panel(row)
                paired_fields(row, panel)
            else:
                panel = row
        self.panels[field.name] = row
        return panel

    def add(
        self,
        field: Field,
        value: JSONValue,
        before: JSONValue = None,
        *,
        changed: bool = False,
    ) -> None:
        name = field.name
        panel = self.field_panel(field)
        heading = style.panel(panel)
        if name in ("decided_by", "context", "rationale") and not changed:
            heading.configure(width=pixels(152), height=pixels(24))
            heading.pack_propagate(False)
            heading.pack(side="left", anchor="n")
        else:
            heading.pack(fill="x", pady=(0, pixels(5)))
        ttk.Label(
            heading,
            text=ui("Tags", "Теги")
            if name == "areas"
            else ui(field.english, field.label),
            style="Brand.TLabel" if name == "steps" else "Card.Field.TLabel",
        ).pack(side="left")
        if field.type == "boundary" and not value:
            ttk.Label(
                heading,
                text=ui("YYYY-MM-DD or ISO 8601", "ГГГГ-ММ-ДД или ISO 8601"),
                style="Card.Note.TLabel",
            ).pack(side="left", padx=(pixels(10), 0))
        if changed and field.type == "boundary" and value is not None:
            ttk.Label(
                heading, text=ui("After", "Станет"), style="Card.Accent.TLabel"
            ).pack(side="right")
            if before is not None:
                previous(heading, before, inline=True)
        elif changed and name != "steps":
            if before is not None:
                previous(panel, before, removed=value is None)
            if value is not None:
                ttk.Label(
                    panel, text=ui("After", "Станет"), style="Card.Accent.TLabel"
                ).pack(anchor="w", pady=(0, pixels(4)))
        area = style.panel(panel)
        area.pack(fill="x", expand=True)
        self.controls[name] = area
        if field.type in ("texts", "objects"):
            read: Reader = Rows(area, field, value, before, self.actions, heading).read
        elif field.type == "object":
            nested = value if isinstance(value, dict) else {}
            read = Fields(area, field.fields, nested).read
        else:
            read = scalar(area, field, value)
        self.readers[name] = read

    def read(self) -> dict[str, JSONValue]:
        return {
            name: value
            for name, read in self.readers.items()
            if (value := read()) not in ("", [], {})
        }

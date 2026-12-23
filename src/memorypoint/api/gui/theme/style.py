"""Shared palette, typography and control geometry of the desktop editor."""

from __future__ import annotations

import locale
import os
import tkinter as tk
from dataclasses import dataclass
from functools import cache
from math import sqrt
from tkinter import font, ttk

from .geometry import pixels

_LANGUAGE = os.environ.get("LANGUAGE") or locale.getlocale()[0] or "en"
RUSSIAN = _LANGUAGE.lower().startswith(("ru", "russian"))


def ui(english: str, russian: str) -> str:
    """Use the desktop language independently of the record language."""
    return russian if RUSSIAN else english


@dataclass(frozen=True)
class Palette:
    paper: str
    panel: str
    field: str
    ink: str
    muted: str
    icon: str
    accent: str
    line: str
    border: str
    added: str
    removed: str
    error: str
    on_accent: str
    hover: str


LIGHT = Palette(
    paper="#FFFFFF",
    panel="#F4F6F8",
    field="#FFFFFF",
    ink="#111827",
    muted="#526072",
    icon="#009688",
    accent="#007662",
    line="#DCE1E7",
    border="#8A94A3",
    added="#E6F6F0",
    removed="#FDECEF",
    error="#9B2535",
    on_accent="#FFFFFF",
    hover="#005D4E",
)
DARK = Palette(
    paper="#161A22",
    panel="#0E1219",
    field="#20252E",
    ink="#F8FAFC",
    muted="#B3BDCD",
    icon="#72F2CB",
    accent="#72F2CB",
    line="#424B58",
    border="#6E798B",
    added="#1B302E",
    removed="#382329",
    error="#FFACB7",
    on_accent="#101820",
    hover="#50DAB0",
)

# Each desktop process owns a single Tk interpreter and palette.
colors = DARK if os.getenv("MEMORYPOINT_THEME") == "dark" else LIGHT


def text_cursor(widget: tk.Misc) -> str:
    return "" if widget.tk.call("tk", "windowingsystem") == "x11" else "xterm"


def scroll_on_overflow(
    parent: ttk.Frame, view: tk.Text | tk.Canvas | ttk.Treeview
) -> None:
    """Give a packed view a scrollbar only while its content overflows."""
    scroll = ttk.Scrollbar(parent, command=view.yview)

    def scrolled(first: float, last: float) -> None:
        if float(first) == 0 and float(last) == 1:
            if scroll.winfo_manager():
                scroll.pack_forget()
        elif not scroll.winfo_manager():
            scroll.pack(side="right", fill="y", before=view)
        scroll.set(float(first), float(last))

    view.configure(yscrollcommand=scrolled)


def paired_fields(
    row: ttk.Frame, first: ttk.Frame, second: ttk.Frame | None = None
) -> None:
    """Keep both controls and their drafts when switching between one and two rows."""
    row.columnconfigure(0, weight=1, uniform="pair")
    row.columnconfigure(1, weight=1, uniform="pair")

    def arrange(event: tk.Event[tk.Misc] | None = None) -> None:
        gap = pixels(8)
        half = row.winfo_width() // 2 - gap
        required = max(first.winfo_reqwidth(), pixels(280))
        if second:
            required = max(required, second.winfo_reqwidth())
        if half < required:
            first.grid(row=0, column=0, columnspan=2, sticky="new", padx=0)
            if second:
                second.grid(
                    row=1, column=0, columnspan=2, sticky="new", padx=0, pady=(gap, 0)
                )
        else:
            first.grid(row=0, column=0, columnspan=1, sticky="new", padx=(0, gap))
            if second:
                second.grid(
                    row=0, column=1, columnspan=1, sticky="new", padx=(gap, 0), pady=0
                )

    row.bind("<Configure>", arrange)
    arrange()


def panel(parent: tk.Misc) -> ttk.Frame:
    return ttk.Frame(parent, style="Card.TFrame")


class Flow(ttk.Frame):
    """Place controls in reading order, wrapping at the available width."""

    def __init__(self, parent: ttk.Frame) -> None:
        super().__init__(parent, style=parent.cget("style") or "TFrame")
        self.bind("<Configure>", self.arrange)

    def arrange(self, event: tk.Event[tk.Misc] | None = None) -> None:
        width = self.winfo_width()
        if width <= 1:
            width = pixels(760)
        children = self.winfo_children()
        height = max((w.winfo_reqheight() for w in children), default=0)
        x = y = 0
        for child in children:
            assert isinstance(child, tk.Widget)
            size = min(width, child.winfo_reqwidth())
            if x and x + size > width:
                y += height + pixels(4)
                x = 0
            child.place(x=x, y=y + height // 2, anchor="w", width=size)
            x += size + pixels(12)
        self.configure(height=y + height)


fonts: dict[str, str] = {}


def line_height(widget: tk.Misc, role: str) -> int:
    return int(widget.tk.call("font", "metrics", fonts[role], "-linespace"))


def _core_x11(widget: tk.Misc) -> bool:
    if widget.tk.call("tk", "windowingsystem") != "x11":
        return False
    try:
        return str(widget.tk.call("tk::pkgconfig", "get", "fontsystem")) != "xft"
    except tk.TclError:
        # Tk 8.6 registers this command only when built with Xft.
        return True


def _unicode_font(height: int, weight: str) -> str:
    # X11 core Helvetica lacks Cyrillic. Pin the Unicode encoding and a half-em
    # cell (XLFD widths are in tenths of a pixel) to avoid double-width fallback.
    stroke = "bold" if weight == "bold" else "medium"
    return f"-misc-fixed-{stroke}-r-normal--{height}-*-*-*-c-{height * 5}-iso10646-1"


def desktop_fonts_available(root: tk.Tk) -> bool:
    """X servers with only built-in fonts can silently omit Cyrillic text."""
    if not _core_x11(root):
        return True
    body = _unicode_font(16, "normal")
    latin = root.tk.call("font", "measure", body, "A")
    cyrillic = root.tk.call("font", "measure", body, "Я")
    return int(latin) == int(cyrillic) > 0


def _typography(master: ttk.Frame) -> None:
    families = set(font.families(master))
    system = font.nametofont("TkDefaultFont").actual("family")
    face = next(
        (f for f in ("Inter", "Segoe UI", "Noto Sans") if f in families), system
    )
    mono = font.nametofont("TkFixedFont").actual("family")
    core_x11 = _core_x11(master)
    for role, size, weight in (
        ("Body", 16, "normal"),
        ("Label", 15, "bold"),
        ("Button", 16, "bold"),
        ("Title", 19, "bold"),
        ("Small", 13, "bold"),
        ("Row", 14, "bold"),
        ("Brand", 20, "bold"),
        ("Operation", 19, "bold"),
        ("Note", 14, "normal"),
        ("Code", 15, "normal"),
    ):
        height = pixels(size)
        if core_x11:
            fonts[role] = _unicode_font(height, weight)
            continue
        fonts[role] = "MemoryPoint" + role
        # Negative font sizes are Tk pixels, already scaled for this display.
        master.tk.call(
            "font",
            "create",
            fonts[role],
            "-family",
            mono if role == "Code" else face,
            "-size",
            -height,
            "-weight",
            weight,
        )
    # X11's core xterm cursor has a fixed size even on scaled displays.
    for widget in ("Text", "TEntry"):
        master.option_add(f"*{widget}.cursor", text_cursor(master))
    for widget in ("TEntry", "TCombobox", "Listbox", "Menu", "Text"):
        master.option_add(f"*{widget}.font", fonts["Body"])


@cache
def _rounded(fill: str, edge: str) -> tk.PhotoImage:
    """Keep the rounded corners fixed when ttk tiles the field interior."""
    # A one-pixel centre requires a separate copy for every pixel on X11.
    width, height = pixels(78), pixels(30)
    radius = pixels(6)
    image = tk.PhotoImage(width=width, height=height)
    for inset, color in ((0, edge), (pixels(1), fill)):
        r = radius - inset
        for y in range(inset, radius + 1):
            left = radius - round(sqrt(r * r - (radius - y) ** 2))
            image.put(color, to=(left, y, width - left, height - y))
    return image


def _surfaces(style: ttk.Style, p: Palette) -> None:
    for name, fill, edge, hover in (
        ("Primary.TButton", p.accent, p.accent, p.hover),
        ("TButton", p.paper, p.border, p.added),
        ("TEntry", p.field, p.border, None),
        ("TCombobox", p.field, p.border, None),
        ("Type.TCombobox", p.added, p.added, None),
    ):
        element = ("Night" if p is DARK else "Day") + name + ".surface"
        if element not in style.element_names():
            focus = p.ink if fill == p.accent else p.accent
            states = [("focus", _rounded(fill, focus))]
            if hover is not None:
                states.insert(0, ("pressed", _rounded(hover, p.ink)))
                states.append(("active", _rounded(hover, p.accent)))
            style.element_create(
                element,
                "image",
                _rounded(fill, edge),
                *states,
                border=pixels(7),
                padding=(
                    (pixels(1), pixels(1), pixels(5), pixels(1))
                    if name == "TCombobox"
                    else pixels(1)
                ),
            )
        control = name.split(".")[-1][1:]
        content = "label" if control == "Button" else "textarea"
        style.layout(
            name,
            [
                (
                    element,
                    {
                        "sticky": "nsew",
                        "children": [
                            (
                                f"{control}.padding",
                                {
                                    "sticky": "nsew",
                                    "children": [
                                        (f"{control}.{content}", {"sticky": "nsew"})
                                    ],
                                },
                            )
                        ],
                    },
                )
            ],
        )
        if control == "Entry":
            style.layout("Text.TFrame", [(element, {"sticky": "nsew"})])
        elif control == "Combobox":
            layout = style.layout(name)
            surface = layout[0][1]
            assert surface is not None
            surface["children"].insert(
                0, ("Combobox.downarrow", {"side": "right", "sticky": ""})
            )
            style.layout(name, layout)


def setup_ttk_styles(master: ttk.Frame) -> None:
    """Initialise the shared style once before the designer creates controls."""
    style = ttk.Style(master)
    style.theme_use("clam")
    # Tk changes even readonly selections before the window receives the wheel.
    # The open popup uses a separate listbox with its own scrolling bindings.
    for sequence in master.bind_class("TCombobox"):
        if sequence.endswith(
            ("MouseWheel>", "TouchpadScroll>", "Button-4>", "Button-5>")
        ):
            master.unbind_class("TCombobox", sequence)
    _typography(master)
    for name in ("Link.TButton", "Icon.TButton", "Details.TButton", "TMenubutton"):
        style.layout(
            name,
            [
                (
                    "Button.padding",
                    {
                        "sticky": "nsew",
                        "children": [("Button.label", {"sticky": "nsew"})],
                    },
                )
            ],
        )
    apply_theme(master, colors)


def apply_theme(master: ttk.Frame, palette: Palette) -> None:
    """Recolour existing controls without recreating drafts or changing focus."""
    global colors
    colors = p = palette
    style = ttk.Style(master)
    master.winfo_toplevel().configure(background=p.paper)
    style.configure(
        ".",
        background=p.paper,
        foreground=p.ink,
        font=fonts["Body"],
        selectbackground=p.accent,
        selectforeground=p.on_accent,
        bordercolor=p.line,
        lightcolor=p.paper,
        darkcolor=p.paper,
    )
    style.map(".", background=[("disabled", p.paper)], foreground=[("disabled", p.ink)])
    style.configure(
        "Treeview",
        font=fonts["Code"],
        rowheight=pixels(32),
        background=p.paper,
        fieldbackground=p.paper,
        foreground=p.ink,
        borderwidth=0,
    )
    style.map(
        "Treeview",
        background=[("selected", p.added)],
        foreground=[("selected", p.accent)],
    )

    style.configure("Card.TFrame", background=p.panel)
    style.configure("ListTitle.TLabel", font=fonts["Row"])
    style.configure("State.TLabel", font=fonts["Note"], foreground=p.accent)
    style.configure("Selected.TFrame", background=p.added)
    for label in ("ListTitle.TLabel", "State.TLabel", "Note.TLabel"):
        style.configure("Selected." + label, background=p.added)
    style.configure("Stripe.TFrame", background=p.accent)
    style.configure("Before.TFrame", background=p.error)
    for base in (
        "TLabel",
        "Note.TLabel",
        "Accent.TLabel",
        "Field.TLabel",
        "Error.TLabel",
        "Link.TButton",
        "Details.TButton",
        "Icon.TButton",
        "TMenubutton",
    ):
        style.configure("Card." + base, background=p.panel)
    style.configure("Card.Title.TLabel", font=fonts["Button"], background=p.panel)
    style.configure("Card.Details.TButton", font=fonts["Note"])
    style.configure("Card.Link.TButton", font=fonts["Small"])
    style.configure(
        "Card.Hint.TLabel", font=fonts["Small"], foreground=p.muted, background=p.panel
    )
    style.configure("Card.Field.TLabel", font=fonts["Small"])
    style.configure(
        "Active.Link.TButton",
        font=fonts["Small"],
        foreground=p.accent,
        background=p.panel,
    )
    style.configure(
        "Tab.Link.TButton", font=fonts["Small"], foreground=p.muted, background=p.panel
    )
    for name, ink, fill in (
        ("Session.Link.TButton", p.accent, p.added),
        ("Before.Link.TButton", p.error, p.removed),
        ("After.Link.TButton", p.accent, p.added),
    ):
        style.configure(name, foreground=ink, background=fill, font=fonts["Small"])
        style.map(
            name,
            background=[("active", fill), ("focus", fill)],
            foreground=[("focus", ink)],
        )
    style.configure("Version.Details.TButton", font=fonts["Small"])
    style.configure(
        "Path.TEntry", padding=(pixels(4), pixels(2)), fieldbackground=p.panel
    )
    style.map("Path.TEntry", fieldbackground=[("focus", p.field), ("active", p.field)])
    style.layout(
        "Path.TEntry",
        [
            (
                "Entry.padding",
                {
                    "sticky": "nswe",
                    "children": [("Entry.textarea", {"sticky": "nswe"})],
                },
            )
        ],
    )
    style.configure(
        "Heading.Details.TButton", font=fonts["Operation"], foreground=p.muted
    )
    style.configure("Brand.TLabel", font=fonts["Brand"])
    style.configure("Operation.TLabel", font=fonts["Operation"], foreground=p.muted)
    style.configure("Field.TLabel", font=fonts["Label"])
    style.configure("Accent.TLabel", foreground=p.accent, font=fonts["Label"])
    style.configure("Note.TLabel", foreground=p.muted, font=fonts["Note"])
    style.configure("Error.TLabel", foreground=p.error)
    style.configure(
        "Removed.TLabel",
        foreground=p.error,
        background=p.removed,
        padding=(pixels(8), pixels(6)),
    )
    style.configure(
        "TSeparator",
        background=p.line,
        bordercolor=p.line,
        lightcolor=p.line,
        darkcolor=p.line,
    )
    style.layout(
        "Vertical.TScrollbar",
        [
            (
                "Vertical.Scrollbar.trough",
                {
                    "sticky": "ns",
                    "children": [("Vertical.Scrollbar.thumb", {"sticky": "nswe"})],
                },
            )
        ],
    )
    style.configure(
        "Vertical.TScrollbar",
        arrowsize=pixels(10),
        width=pixels(10),
        gripcount=0,
        bordercolor=p.paper,
        troughcolor=p.paper,
        background=p.border,
        lightcolor=p.border,
        darkcolor=p.border,
        arrowcolor=p.muted,
    )
    style.map("Vertical.TScrollbar", background=[("active", p.muted)])
    body = line_height(master, "Body")
    button = line_height(master, "Button")
    style.layout("Search.TEntry", [("Entry.textarea", {"sticky": "nsew"})])
    style.configure(
        "Apply.TButton",
        foreground=p.accent,
        font=fonts["Row"],
        padding=(pixels(10), pixels(6)),
    )
    style.configure("Group.TFrame", background=p.line)
    for widget in ("TEntry", "TCombobox"):
        style.configure(
            widget,
            padding=(pixels(10), max(pixels(3), (pixels(36) - body) // 2)),
            fieldbackground=p.field,
            insertcolor=p.ink,
            arrowcolor=p.ink,
            background=p.field,
            bordercolor=p.field,
            lightcolor=p.field,
            darkcolor=p.field,
            arrowsize=pixels(16),
        )
        style.map(
            widget,
            fieldbackground=[("readonly", p.field)],
            foreground=[("disabled", p.ink)],
            background=[("active", p.field)],
            selectbackground=[("readonly", "!focus", p.field)],
            selectforeground=[("readonly", "!focus", p.ink)],
        )
    style.configure(
        "TButton",
        width=0,
        padding=(pixels(16), max(pixels(4), (pixels(38) - button) // 2)),
        font=fonts["Button"],
    )
    style.configure("Primary.TButton", foreground=p.on_accent, background=p.accent)
    style.configure("Compact.TCombobox", padding=(pixels(7), pixels(2)))
    style.configure("Type.TCombobox", padding=(pixels(10), pixels(5)))
    style.map(
        "Type.TCombobox",
        fieldbackground=[("readonly", p.added)],
        selectbackground=[("readonly", p.added)],
        selectforeground=[("readonly", p.accent)],
        foreground=[("readonly", p.accent)],
    )
    link_padding = (pixels(3), pixels(5))
    style.configure(
        "Link.TButton", padding=link_padding, foreground=p.accent, anchor="w"
    )
    style.configure(
        "Details.TButton", padding=link_padding, foreground=p.muted, font=fonts["Body"]
    )
    style.configure(
        "Icon.TButton",
        padding=(pixels(6), pixels(2)),
        foreground=p.muted,
        font=fonts["Brand"],
    )
    style.configure(
        "TMenubutton", padding=(pixels(6), pixels(3)), foreground=p.muted, width=0
    )
    for name in ("Link.TButton", "Icon.TButton", "Details.TButton", "TMenubutton"):
        style.map(
            name,
            background=[("active", p.added), ("focus", p.added)],
            foreground=[("focus", p.accent)],
        )
    for widget in ("Listbox", "Menu"):
        for option, color in (
            ("background", p.field),
            ("foreground", p.ink),
            ("selectBackground", p.accent),
            ("selectForeground", p.on_accent),
        ):
            master.option_add(f"*{widget}.{option}", color)
    _surfaces(style, p)

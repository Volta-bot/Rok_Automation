"""Shared dark workspace styles for the desktop controllers."""

from __future__ import annotations

import tkinter as tk
from itertools import count
from math import hypot
from tkinter import ttk
from typing import Any

from rok_automation.ui.rounded import round_corners


BODY_FONT = ("Segoe UI", 11)
BOLD_FONT = (*BODY_FONT, "bold")
SECTION_FONT = ("Segoe UI", 12, "bold")
TITLE_FONT = ("Segoe UI", 22, "bold")
_primary_styles = count()
_WHEEL_EVENTS = ("<MouseWheel>", "<Button-4>", "<Button-5>")

class ModernColors:
    """Dark palette theme colors for the UI."""

    BG_DARK = "#0b0812"
    BG_CARD = "#15101f"
    BG_CARD_LIGHT = "#251a33"
    BG_BORDER = "#483354"
    BG_CONSOLE = "#0d0915"
    BG_FOCUS = "#532a70"

    TEXT_PRIMARY = "#faf6ff"
    TEXT_SECONDARY = "#d2c5e0"
    TEXT_MUTED = "#b0a0c0"

    ACCENT_GREEN = "#77efb2"
    ACCENT_RED = "#ffa2b2"
    ACCENT_BLUE = "#76aaff"
    ACCENT_BLUE_HOVER = "#a2c3ff"
    ACCENT_AMBER = "#ffd27d"
    ACCENT_PURPLE = "#dfaaff"
    ACCENT_PINK = "#ff83c3"

    FADE_VIOLET = "#b470ff"
    FADE_PINK = "#ff58af"
    FADE_VIOLET_HOVER = "#ca8aff"
    FADE_PINK_HOVER = "#ff83c4"
    HEADER_VIOLET = "#ad58ff"
    HEADER_PINK = "#ff4ea7"
    ACTION_TEXT = "#12081c"
    BG_SUCCESS = "#152b22"
    BG_DANGER = "#331b27"
    BG_DANGER_HOVER = "#502739"

    # Console syntax coloring
    LOG_NORMAL = "#e5e7eb"
    LOG_SUCCESS = "#34d399"
    LOG_ERROR = "#f87171"
    LOG_WARNING = "#fbbf24"
    LOG_INFO = "#60a5fa"
    LOG_TIMESTAMP = TEXT_MUTED
    LOG_PLANNED = "#c084fc"


def _fill_gradient(image: tk.PhotoImage, width: int, height: int, left: str, right: str) -> None:
    first, last = (tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) for color in (left, right))
    colors = []
    for x in range(width):
        fraction = x / max(width - 1, 1)
        channels = (round(start + fraction * (end - start)) for start, end in zip(first, last))
        colors.append("#" + "".join(f"{channel:02x}" for channel in channels))
    image.configure(width=width, height=height)
    image.put("{" + " ".join(colors) + "}", to=(0, 0, width, height))


def _gradient(master: tk.Misc, width: int, height: int, left: str, right: str) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master)
    _fill_gradient(image, width, height, left, right)
    return image


def add_header_accent(parent: tk.Misc) -> None:
    colors = ModernColors
    strip = tk.Canvas(parent, height=3, bg=colors.BG_DARK, highlightthickness=0)
    strip.pack(fill=tk.X, pady=(10, 0))
    image = None
    item = strip.create_image(0, 0, anchor="nw")

    def resize(event: tk.Event) -> None:
        nonlocal image
        if image is None or image.width() != event.width:
            image = _gradient(strip, event.width, event.height, colors.HEADER_VIOLET, colors.HEADER_PINK)
            strip.itemconfigure(item, image=image)

    strip.bind("<Configure>", resize)


def style_primary_button(button: ttk.Button, radius: int) -> None:
    """Fit a single continuous gradient to the native button's actual width."""
    colors = ModernColors
    style = ttk.Style(button)
    identifier = f"Primary{next(_primary_styles)}"
    element = f"{identifier}.fade"
    style_name = f"{identifier}.Start.TButton"
    fades = (
        (colors.FADE_VIOLET, colors.FADE_PINK),
        (colors.FADE_VIOLET_HOVER, colors.FADE_PINK_HOVER),
        (colors.BG_CARD_LIGHT, colors.BG_CARD_LIGHT),
    )
    images = [_gradient(button, 1, 1, *fade) for fade in fades]
    normal, hover, disabled = images
    style.element_create(element, "image", normal, ("disabled", disabled), ("active", hover), width=1, height=1, sticky="nsew")
    style.layout(style_name, [(element, {"sticky": "nsew", "children": [
        ("Button.focus", {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
        ]}),
    ]})])
    button.configure(style=style_name)

    def resize(event: tk.Event) -> None:
        for image, fade in zip(images, fades):
            if image.width() != event.width or image.height() != event.height:
                _fill_gradient(image, event.width, event.height, *fade)

    button.bind("<Configure>", resize, add=True)
    round_corners(button, radius)


def add_workspace_tab(notebook: ttk.Notebook, pane: tk.Misc, *, text: str, image: tk.PhotoImage) -> None:
    """Keep the Alt mnemonic available without underlining the tab label."""
    notebook.add(pane, text=text, image=image, compound=tk.LEFT)

    def activate(_event: tk.Event) -> str:
        notebook.select(pane)
        notebook.focus_set()
        return "break"

    notebook.winfo_toplevel().bind(f"<Alt-Key-{text[0].lower()}>", activate, add=True)


def embed_scrollable_content(canvas: tk.Canvas, content: tk.Widget) -> None:
    window = canvas.create_window(0, 0, window=content, anchor="nw")
    width = 0
    size = (0, 0)

    def resize_view(event: tk.Event) -> None:
        nonlocal width
        if width != event.width:
            width = event.width
            canvas.itemconfigure(window, width=width)

    def resize_content(event: tk.Event) -> None:
        nonlocal size
        # Tk sends Configure when scrolling moves the embedded window as well.
        if size != (event.width, event.height):
            size = (event.width, event.height)
            canvas.configure(scrollregion=(0, 0, *size))

    canvas.bind("<Configure>", resize_view)
    content.bind("<Configure>", resize_content)


def _scroll_workspace_canvas(canvas: tk.Canvas, event: tk.Event) -> str:
    step = canvas.winfo_pixels("30p")
    if event.num == 4:
        pixels = -step
    elif event.num == 5:
        pixels = step
    else:
        pixels = round(-event.delta * step / 120)
    if pixels:
        canvas.yview_scroll(pixels, "units")
    return "break"


def workspace_combobox(
    parent: tk.Misc, *, scroll_target: tk.Canvas | None = None, **options: Any,
) -> ttk.Combobox:
    """Let the option panel scroll while the pointer is over a dropdown."""
    combo = ttk.Combobox(parent, **options)
    viewport = scroll_target if scroll_target is not None else parent
    while viewport is not None and not isinstance(viewport, tk.Canvas):
        viewport = viewport.master
    if viewport is not None:
        for sequence in _WHEEL_EVENTS:
            combo.bind(sequence, lambda event: _scroll_workspace_canvas(viewport, event))
    return combo


def scrollable_workspace(parent: ttk.Frame, *, padding: int) -> ttk.Frame:
    """Fit a scrolling body below the workspace's fixed header row."""
    canvas = tk.Canvas(parent, bg=ModernColors.BG_CARD, highlightthickness=0, yscrollincrement=1)
    scroll = ttk.Scrollbar(parent, command=canvas.yview, style="Workspace.Vertical.TScrollbar")
    parent.columnconfigure(0, weight=1)
    parent.rowconfigure(1, weight=1)
    scroll.grid(row=1, column=1, sticky="ns")
    canvas.grid(row=1, column=0, sticky="nsew")
    canvas.config(yscrollcommand=scroll.set)
    content = ttk.Frame(canvas, style="Card.TFrame", padding=(padding, 0, padding, padding))
    embed_scrollable_content(canvas, content)

    def scroll_options(event: tk.Event) -> str | None:
        widget = event.widget
        while isinstance(widget, tk.Misc) and widget is not parent:
            widget = widget.master
        if widget is parent:
            return _scroll_workspace_canvas(canvas, event)
        return None

    def reveal_focused_option(event: tk.Event) -> None:
        widget = event.widget
        while isinstance(widget, tk.Misc) and widget is not content:
            widget = widget.master
        if widget is content:
            top = event.widget.winfo_rooty() - content.winfo_rooty()
            bottom = top + event.widget.winfo_height()
            height = content.winfo_height()
            if height > 1 and top < canvas.canvasy(0):
                canvas.yview_moveto(top / height)
            elif height > 1 and bottom > canvas.canvasy(canvas.winfo_height()):
                canvas.yview_moveto((bottom - canvas.winfo_height()) / height)

    owner = parent.winfo_toplevel()
    for sequence in _WHEEL_EVENTS:
        owner.bind(sequence, scroll_options, add=True)
    owner.bind("<FocusIn>", reveal_focused_option, add=True)
    return content


def _rounded_button_fill(owner: tk.Misc, color: str, radius: int) -> tk.PhotoImage:
    background, foreground = (
        tuple(int(value[i:i + 2], 16) for i in (1, 3, 5)) for value in (ModernColors.BG_CARD, color)
    )
    size = radius * 2 + 1
    rows = []
    for y in range(size):
        pixels = []
        for x in range(size):
            coverage = min(1, max(0, radius + 1 - hypot(x - radius, y - radius)))
            rgb = (round(base + coverage * (fill - base)) for base, fill in zip(background, foreground))
            pixels.append("#" + "".join(f"{channel:02x}" for channel in rgb))
        rows.append("{" + " ".join(pixels) + "}")
    image = tk.PhotoImage(master=owner, width=size, height=size)
    image.put(" ".join(rows))
    return image


def configure_workspace_styles(root: tk.Misc, style: ttk.Style) -> None:
    colors = ModernColors
    style.configure(
        "Workspace.TNotebook", background=colors.BG_DARK, borderwidth=0, tabmargins=(0, 0, 0, 3),
        bordercolor=colors.BG_BORDER, lightcolor=colors.BG_DARK, darkcolor=colors.BG_DARK,
    )
    style.configure(
        "Workspace.TNotebook.Tab", background=colors.BG_DARK, foreground=colors.TEXT_SECONDARY,
        bordercolor=colors.BG_DARK, lightcolor=colors.BG_DARK, darkcolor=colors.BG_DARK,
        font=BOLD_FONT, padding=(13, 7),
    )
    style.layout("Workspace.TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [
        ("Notebook.padding", {"sticky": "nswe", "children": [("Notebook.label", {"sticky": ""})]}),
    ]})])
    style.map(
        "Workspace.TNotebook.Tab",
        background=[("selected", "focus", colors.BG_FOCUS), ("selected", colors.BG_CARD_LIGHT), ("active", colors.BG_CARD)],
        foreground=[("selected", colors.ACCENT_PURPLE)],
        lightcolor=[("selected", "focus", colors.BG_FOCUS), ("selected", colors.BG_CARD_LIGHT), ("!selected", colors.BG_DARK)],
        padding=[("selected", (13, 7))],
    )
    style.configure("Workspace.TButton", foreground=colors.TEXT_PRIMARY, font=BODY_FONT, padding=(10, 4))
    style.configure("Stop.TButton", foreground=colors.ACCENT_RED, font=BODY_FONT, padding=(10, 4))
    for name in ("Workspace.TButton", "Stop.TButton"):
        style.map(name, foreground=[("disabled", colors.TEXT_MUTED)])
    if "Workspace.trough" not in style.element_names():
        # Keep the images alive for all windows sharing the Tk interpreter.
        owner = root._root()
        trough = _gradient(owner, 8, 12, colors.BG_DARK, colors.BG_DARK)
        thumb = _gradient(owner, 8, 24, colors.BG_BORDER, colors.BG_BORDER)
        thumb_hover = _gradient(owner, 8, 24, colors.TEXT_MUTED, colors.TEXT_MUTED)
        owner._rokauto_style_images = (trough, thumb, thumb_hover)
        style.element_create("Workspace.trough", "image", trough, sticky="nsew")
        style.element_create("Workspace.thumb", "image", thumb, ("active", thumb_hover), sticky="nsew")
        style.layout("Workspace.Vertical.TScrollbar", [("Workspace.trough", {"sticky": "ns", "children": [
            ("Workspace.thumb", {"sticky": "nswe", "expand": 1}),
        ]})])
        radius = 7
        fills = {color: _rounded_button_fill(owner, color, radius) for color in (
            colors.BG_CARD_LIGHT, colors.BG_BORDER, colors.BG_FOCUS, colors.BG_DANGER, colors.BG_DANGER_HOVER,
        )}
        owner._rokauto_button_fills = fills
        for name, normal, active in (
            ("Workspace", colors.BG_CARD_LIGHT, colors.BG_BORDER),
            ("Stop", colors.BG_DANGER, colors.BG_DANGER_HOVER),
        ):
            element = f"{name}.surface"
            style.element_create(
                element, "image", fills[normal], ("disabled", fills[colors.BG_CARD_LIGHT]),
                ("focus", fills[colors.BG_FOCUS]), ("active", fills[active]), border=radius, sticky="nsew",
            )
            style.layout(f"{name}.TButton", [(element, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
            ]})])
    style.configure(
        "Start.TButton", font=SECTION_FONT, foreground=colors.ACTION_TEXT,
        focuscolor=colors.ACTION_TEXT, anchor="center", padding=(16, 7),
    )
    style.map("Start.TButton", foreground=[("disabled", colors.TEXT_MUTED)])

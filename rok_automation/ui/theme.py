"""Shared dark workspace styles for the desktop controllers."""

from __future__ import annotations

import tkinter as tk
from itertools import count
from math import hypot
from tkinter import ttk
from typing import Any

import numpy as np

from rok_automation.ui.rounded import round_corners


BODY_FONT = ("Segoe UI", 11)
BOLD_FONT = (*BODY_FONT, "bold")
SECTION_FONT = ("Segoe UI", 12, "bold")
TITLE_FONT = ("Segoe UI", 22, "bold")
_primary_styles = count()
_WHEEL_EVENTS = ("<MouseWheel>", "<Button-4>", "<Button-5>")

class ModernColors:
    """Dark palette theme colors for the UI."""

    BG_DARK = "#0c1015"
    BG_CARD = "#151b23"
    BG_CARD_LIGHT = "#222c37"
    BG_BORDER = "#3b4958"
    BG_CONSOLE = "#0f151d"
    BG_FOCUS = "#24495a"

    TEXT_PRIMARY = "#f2f6fa"
    TEXT_SECONDARY = "#c6d2de"
    TEXT_MUTED = "#a8b5c4"

    ACCENT_GREEN = "#77efb2"
    ACCENT_RED = "#ffa2b2"
    ACCENT_BLUE = "#79b9fb"
    ACCENT_BLUE_HOVER = "#a3d0ff"
    ACCENT_AMBER = "#ffd27d"
    ACCENT_TEAL = "#74dec9"

    START_BLUE = "#72b9fb"
    START_TEAL = "#56ddbd"
    START_BLUE_HOVER = "#98ceff"
    START_TEAL_HOVER = "#86ebd2"
    HEADER_BLUE = "#548ec3"
    HEADER_TEAL = "#4aa994"
    ACTION_TEXT = "#0d151d"
    BG_SUCCESS = "#152d27"
    BG_DANGER = "#381f25"
    BG_WARNING = "#382d19"
    PAUSE_FILL = "#ffd34e"
    PAUSE_HOVER = "#ffe27c"
    PAUSE_FOCUS = "#ffba32"
    STOP_FILL = "#ff5364"
    STOP_HOVER = "#ff7483"
    STOP_FOCUS = "#ff8e99"

    # Console syntax coloring
    LOG_NORMAL = "#e5e7eb"
    LOG_SUCCESS = "#34d399"
    LOG_ERROR = "#f87171"
    LOG_WARNING = "#fbbf24"
    LOG_INFO = "#60a5fa"
    LOG_TIMESTAMP = TEXT_MUTED
    LOG_PLANNED = "#8dd5dc"


def _fill_gradient(image: tk.PhotoImage, width: int, height: int, left: str, right: str) -> None:
    first, last = (tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) for color in (left, right))
    row = np.rint(np.linspace(first, last, width)).astype(np.uint8).tobytes()
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    image.configure(width=width, height=height, data=header + row * height, format="PPM")


def _gradient(master: tk.Misc, width: int, height: int, left: str, right: str) -> tk.PhotoImage:
    image = tk.PhotoImage(master=master)
    _fill_gradient(image, width, height, left, right)
    return image


def add_header_accent(parent: tk.Misc) -> None:
    colors = ModernColors
    strip = tk.Canvas(parent, height=3, bg=colors.BG_DARK, highlightthickness=0)
    strip.pack(fill=tk.X, pady=(10, 0))
    image = _gradient(strip, 1, 3, colors.HEADER_BLUE, colors.HEADER_TEAL)
    strip.create_image(0, 0, image=image, anchor="nw")

    def resize(event: tk.Event) -> None:
        if image.width() != event.width:
            _fill_gradient(image, event.width, event.height, colors.HEADER_BLUE, colors.HEADER_TEAL)

    strip.bind("<Configure>", resize)


def style_primary_button(button: ttk.Button, radius: int) -> None:
    """Fit a single continuous gradient to the native button's actual width."""
    colors = ModernColors
    style = ttk.Style(button)
    identifier = f"Primary{next(_primary_styles)}"
    element = f"{identifier}.fade"
    style_name = f"{identifier}.Start.TButton"
    fades = (
        (colors.START_BLUE, colors.START_TEAL),
        (colors.START_BLUE_HOVER, colors.START_TEAL_HOVER),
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
        foreground=[("selected", colors.ACCENT_TEAL)],
        lightcolor=[("selected", "focus", colors.BG_FOCUS), ("selected", colors.BG_CARD_LIGHT), ("!selected", colors.BG_DARK)],
        padding=[("selected", (13, 7))],
    )
    style.configure("Workspace.TButton", foreground=colors.TEXT_PRIMARY, font=BODY_FONT, padding=(10, 4))
    # Use a solid surface for the three adjacent preset buttons. The stretched
    # image elements make this toolbar expensive to repaint during a resize.
    style.configure(
        "Preset.TButton", background=colors.BG_CARD_LIGHT, foreground=colors.TEXT_PRIMARY,
        font=BODY_FONT, padding=(10, 4), borderwidth=0, relief=tk.FLAT,
        focuscolor=colors.ACCENT_TEAL,
    )
    style.map(
        "Preset.TButton",
        background=[("disabled", colors.BG_CARD_LIGHT), ("pressed", colors.BG_FOCUS), ("active", colors.BG_BORDER)],
        foreground=[("disabled", colors.TEXT_MUTED)],
    )
    for name in ("Pause.TButton", "Stop.TButton"):
        style.configure(name, foreground=colors.ACTION_TEXT, font=BODY_FONT, padding=(10, 4))
    for name in ("Workspace.TButton", "Pause.TButton", "Stop.TButton"):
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
        button_colors = (
            ("Workspace", colors.BG_CARD_LIGHT, colors.BG_BORDER, colors.BG_FOCUS, colors.BG_CARD_LIGHT),
            ("Pause", colors.PAUSE_FILL, colors.PAUSE_HOVER, colors.PAUSE_FOCUS, colors.BG_WARNING),
            ("Stop", colors.STOP_FILL, colors.STOP_HOVER, colors.STOP_FOCUS, colors.BG_DANGER),
        )
        surface_colors = {color for _, *palette in button_colors for color in palette}
        fills = {color: _rounded_button_fill(owner, color, radius) for color in surface_colors}
        owner._rokauto_button_fills = fills
        for name, normal, active, focus, disabled in button_colors:
            element = f"{name}.surface"
            style.element_create(
                element, "image", fills[normal], ("disabled", fills[disabled]),
                ("focus", fills[focus]), ("active", fills[active]), border=radius, sticky="nsew",
            )
            style.layout(f"{name}.TButton", [(element, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
            ]})])
    style.configure(
        "Start.TButton", font=SECTION_FONT, foreground=colors.ACTION_TEXT,
        focuscolor=colors.ACTION_TEXT, anchor="center", padding=(16, 7),
    )
    style.map("Start.TButton", foreground=[("disabled", colors.TEXT_MUTED)])

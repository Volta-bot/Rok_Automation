"""Shared dark workspace styles for the desktop controllers."""

from __future__ import annotations

import tkinter as tk
from itertools import count
from tkinter import ttk

from rok_automation.ui.rounded import round_corners


_primary_styles = count()

class ModernColors:
    """Dark palette theme colors for the UI."""

    BG_DARK = "#15121e"
    BG_CARD = "#201b2c"
    BG_CARD_LIGHT = "#2e263c"
    BG_BORDER = "#493953"
    BG_CONSOLE = "#15111f"

    TEXT_PRIMARY = "#f3f4f6"
    TEXT_SECONDARY = "#b5bdcc"
    TEXT_MUTED = "#9ca6b7"

    ACCENT_GREEN = "#6cd6a8"
    ACCENT_RED = "#f9a5ad"
    ACCENT_BLUE = "#3b82f6"
    ACCENT_BLUE_HOVER = "#2563eb"
    ACCENT_AMBER = "#edc27c"
    ACCENT_PURPLE = "#d1b0ff"
    ACCENT_PINK = "#ff8fc7"

    FADE_VIOLET = "#ad86ff"
    FADE_PINK = "#ff72b5"
    FADE_VIOLET_HOVER = "#c29cff"
    FADE_PINK_HOVER = "#ff9acb"
    HEADER_VIOLET = "#a170ff"
    HEADER_PINK = "#f568b1"
    ACTION_TEXT = "#170d25"
    BG_SUCCESS = "#20342f"
    BG_DANGER = "#39262f"
    BG_DANGER_HOVER = "#502f3a"

    # Console syntax coloring
    LOG_NORMAL = "#e5e7eb"
    LOG_SUCCESS = "#34d399"
    LOG_ERROR = "#f87171"
    LOG_WARNING = "#fbbf24"
    LOG_INFO = "#60a5fa"
    LOG_TIMESTAMP = "#9ca6b7"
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


def configure_workspace_styles(root: tk.Misc, style: ttk.Style) -> None:
    colors = ModernColors
    style.configure(
        "Workspace.TNotebook", background=colors.BG_DARK, borderwidth=0, tabmargins=(0, 0, 0, 3),
        bordercolor=colors.BG_BORDER, lightcolor=colors.BG_DARK, darkcolor=colors.BG_DARK,
    )
    style.configure(
        "Workspace.TNotebook.Tab", background=colors.BG_DARK, foreground=colors.TEXT_SECONDARY,
        bordercolor=colors.BG_DARK, lightcolor=colors.BG_DARK, darkcolor=colors.BG_DARK,
        focuscolor=colors.ACCENT_PURPLE, font=("Segoe UI", 10, "bold"), padding=(13, 7),
    )
    style.map(
        "Workspace.TNotebook.Tab",
        background=[("selected", colors.BG_CARD_LIGHT), ("active", colors.BG_CARD)],
        foreground=[("selected", colors.ACCENT_PURPLE)],
        lightcolor=[("selected", colors.BG_CARD_LIGHT), ("!selected", colors.BG_DARK)],
        padding=[("selected", (13, 7))],
    )
    style.configure(
        "Workspace.TButton", background=colors.BG_CARD_LIGHT,
        foreground=colors.TEXT_PRIMARY, bordercolor=colors.BG_BORDER,
        lightcolor=colors.BG_CARD_LIGHT, darkcolor=colors.BG_CARD_LIGHT,
        focuscolor=colors.ACCENT_PURPLE, padding=(10, 4),
    )
    style.map("Workspace.TButton", background=[("active", colors.BG_BORDER)], foreground=[("disabled", colors.TEXT_MUTED)])
    style.configure(
        "Stop.TButton", background=colors.BG_DANGER, foreground=colors.ACCENT_RED,
        bordercolor=colors.BG_BORDER, lightcolor=colors.BG_DANGER, darkcolor=colors.BG_DANGER,
        focuscolor=colors.ACCENT_PURPLE, padding=(10, 4),
    )
    style.map(
        "Stop.TButton", background=[("disabled", colors.BG_CARD_LIGHT), ("active", colors.BG_DANGER_HOVER)],
        foreground=[("disabled", colors.TEXT_MUTED)],
    )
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
    style.configure(
        "Start.TButton", font=("Segoe UI", 11, "bold"), foreground=colors.ACTION_TEXT,
        focuscolor=colors.ACTION_TEXT, anchor="center", padding=(16, 7),
    )
    style.map("Start.TButton", foreground=[("disabled", colors.TEXT_MUTED)])

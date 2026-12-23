"""Shared dark workspace styles for the desktop controllers."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class ModernColors:
    """Dark palette theme colors for the UI."""

    BG_DARK = "#15171c"
    BG_CARD = "#1d2028"
    BG_CARD_LIGHT = "#292d38"
    BG_BORDER = "#373d4b"
    BG_CONSOLE = "#101217"

    TEXT_PRIMARY = "#f3f4f6"
    TEXT_SECONDARY = "#b5bdcc"
    TEXT_MUTED = "#9ca6b7"

    ACCENT_GREEN = "#6cd6a8"
    ACCENT_RED = "#f9a5ad"
    ACCENT_BLUE = "#3b82f6"
    ACCENT_BLUE_HOVER = "#2563eb"
    ACCENT_AMBER = "#edc27c"
    ACCENT_PURPLE = "#c3b1f4"

    FADE_VIOLET = "#ad95e4"
    FADE_PINK = "#db9abd"
    FADE_VIOLET_HOVER = "#bea7f2"
    FADE_PINK_HOVER = "#e7adcb"
    HEADER_VIOLET = "#695590"
    HEADER_PINK = "#905b7b"
    ACTION_TEXT = "#211828"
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


def _gradient(master: tk.Misc, width: int, height: int, left: str, right: str) -> tk.PhotoImage:
    first, last = (tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) for color in (left, right))
    colors = []
    for x in range(width):
        fraction = x / max(width - 1, 1)
        channels = (round(start + fraction * (end - start)) for start, end in zip(first, last))
        colors.append("#" + "".join(f"{channel:02x}" for channel in channels))
    image = tk.PhotoImage(master=master, width=width, height=height)
    image.put("{" + " ".join(colors) + "}", to=(0, 0, width, height))
    return image


def add_header_accent(parent: tk.Misc) -> None:
    colors = ModernColors
    strip = tk.Canvas(parent, height=2, bg=colors.BG_DARK, highlightthickness=0)
    strip.pack(fill=tk.X, pady=(10, 0))
    image = None
    item = strip.create_image(0, 0, anchor="nw")

    def resize(event: tk.Event) -> None:
        nonlocal image
        if image is None or image.width() != event.width:
            image = _gradient(strip, event.width, 2, colors.HEADER_VIOLET, colors.HEADER_PINK)
            strip.itemconfigure(item, image=image)

    strip.bind("<Configure>", resize)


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
    if "Start.fade" not in style.element_names():
        # Keep the images alive for all windows sharing the Tk interpreter.
        owner = root._root()
        normal = _gradient(owner, 144, 4, colors.FADE_VIOLET, colors.FADE_PINK)
        hover = _gradient(owner, 144, 4, colors.FADE_VIOLET_HOVER, colors.FADE_PINK_HOVER)
        disabled = _gradient(owner, 144, 4, colors.BG_CARD_LIGHT, colors.BG_CARD_LIGHT)
        trough = _gradient(owner, 8, 12, colors.BG_DARK, colors.BG_DARK)
        thumb = _gradient(owner, 8, 24, colors.BG_BORDER, colors.BG_BORDER)
        thumb_hover = _gradient(owner, 8, 24, colors.TEXT_MUTED, colors.TEXT_MUTED)
        owner._rokauto_style_images = (normal, hover, disabled, trough, thumb, thumb_hover)
        style.element_create("Start.fade", "image", normal, ("disabled", disabled), ("active", hover), sticky="nsew")
        style.layout("Start.TButton", [("Start.fade", {"sticky": "nsew", "children": [
            ("Button.focus", {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]}),
            ]}),
        ]})])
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

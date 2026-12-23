"""ROKauto identity shared by the source launchers and Windows bundle."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from tkinter import ttk


_ASSETS = Path(__file__).with_name("assets")
_GA_ROOT = 2
_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_CAPTION_COLOR = 35
_DWMWA_TEXT_COLOR = 36


def _bind_black_caption(window: tk.Tk | tk.Toplevel) -> None:
    if sys.getwindowsversion().build < 22000:
        return

    get_ancestor = ctypes.windll.user32.GetAncestor
    get_ancestor.argtypes = (wintypes.HWND, wintypes.UINT)
    get_ancestor.restype = wintypes.HWND
    set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    set_attribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    set_attribute.restype = ctypes.c_long

    def apply_caption(event: tk.Event) -> None:
        if event.widget is not window:
            return
        # Tk's widget ID belongs to the client window, inside the native frame.
        frame = get_ancestor(window.winfo_id(), _GA_ROOT)
        if frame:
            for attribute, value in (
                (_DWMWA_USE_IMMERSIVE_DARK_MODE, wintypes.BOOL(True)),
                (_DWMWA_CAPTION_COLOR, wintypes.DWORD(0x000000)),
                (_DWMWA_TEXT_COLOR, wintypes.DWORD(0xFFFFFF)),
            ):
                set_attribute(frame, attribute, ctypes.byref(value), ctypes.sizeof(value))

    window.bind("<Map>", apply_caption, add=True)


def add_window_brand(window: tk.Tk | tk.Toplevel, header: tk.Misc, title: str, scale: float) -> None:
    photo = tk.PhotoImage(master=window, file=_ASSETS / "rokauto.png")
    if sys.platform == "win32":
        window.iconbitmap(str(_ASSETS / "rokauto.ico"))
        _bind_black_caption(window)
    else:
        window.iconphoto(False, photo)

    mark = photo.subsample(max(1, round(photo.width() / (32 * scale))))
    title_label = ttk.Label(header, text=f"  {title}", style="Title.TLabel", image=mark, compound=tk.LEFT)
    title_label._rokauto_mark = mark
    title_label.pack(side=tk.LEFT)

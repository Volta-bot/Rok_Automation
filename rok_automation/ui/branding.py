"""ROKauto identity shared by the source launchers and Windows bundle."""

from __future__ import annotations

import base64
import ctypes
import sys
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from tkinter import ttk

import cv2
import numpy as np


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


def _header_mark(window: tk.Misc, size: int) -> tk.PhotoImage:
    source = np.frombuffer((_ASSETS / "rokauto-header.png").read_bytes(), dtype=np.uint8)
    pixels = cv2.imdecode(source, cv2.IMREAD_UNCHANGED).astype(np.float32)
    # Premultiply alpha so transparent edge pixels blend cleanly during resizing.
    pixels[:, :, :3] *= pixels[:, :, 3:] / 255
    scaled = cv2.resize(pixels, (size, size), interpolation=cv2.INTER_AREA)
    alpha = scaled[:, :, 3:]
    np.divide(scaled[:, :, :3] * 255, alpha, out=scaled[:, :, :3], where=alpha > 0)
    _, png = cv2.imencode(".png", np.rint(scaled).clip(0, 255).astype(np.uint8))
    return tk.PhotoImage(master=window, data=base64.b64encode(png).decode("ascii"), format="png")


def brand_window(window: tk.Tk | tk.Toplevel) -> None:
    if sys.platform == "win32":
        window.iconbitmap(str(_ASSETS / "rokauto.ico"))
        _bind_black_caption(window)
    else:
        window.iconphoto(False, tk.PhotoImage(master=window, file=_ASSETS / "rokauto.png"))


def add_window_brand(window: tk.Tk | tk.Toplevel, header: tk.Misc, title: str, scale: float) -> None:
    brand_window(window)
    mark = _header_mark(window, max(1, round(36 * scale)))
    title_label = ttk.Label(header, text=f"  {title}", style="Title.TLabel", image=mark, compound=tk.LEFT)
    title_label._rokauto_mark = mark
    title_label.pack(side=tk.LEFT)

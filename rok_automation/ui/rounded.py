"""Native rounded corners for Tk widgets on Windows."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from ctypes import wintypes


if sys.platform == "win32":
    _gdi = ctypes.WinDLL("gdi32")
    _user = ctypes.WinDLL("user32")

    _gdi.CreateRoundRectRgn.argtypes = (ctypes.c_int,) * 6
    _gdi.CreateRoundRectRgn.restype = wintypes.HRGN
    _gdi.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
    _gdi.DeleteObject.restype = wintypes.BOOL
    _user.SetWindowRgn.argtypes = (wintypes.HWND, wintypes.HRGN, wintypes.BOOL)
    _user.SetWindowRgn.restype = ctypes.c_int


def round_corners(widget: tk.Widget, radius: int) -> None:
    """Apply a rounded window region while keeping the native widget intact."""
    if sys.platform != "win32" or radius <= 0:
        return

    size = None

    def resize(event: tk.Event) -> None:
        nonlocal size
        width, height = event.width, event.height
        if size == (width, height):
            return

        size = width, height
        diameter = min(2 * radius, width, height)
        region = _gdi.CreateRoundRectRgn(0, 0, width + 1, height + 1, diameter, diameter)
        if region and not _user.SetWindowRgn(widget.winfo_id(), region, True):
            # Windows takes ownership only when SetWindowRgn succeeds.
            _gdi.DeleteObject(region)
            size = None

    widget.bind("<Configure>", resize, add=True)

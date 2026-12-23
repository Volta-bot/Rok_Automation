"""ROKauto identity shared by the source launchers and Windows bundle."""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk


_ASSETS = Path(__file__).with_name("assets")


def add_window_brand(window: tk.Tk | tk.Toplevel, header: tk.Misc, title: str, scale: float) -> None:
    photo = tk.PhotoImage(master=window, file=_ASSETS / "rokauto.png")
    if sys.platform == "win32":
        window.iconbitmap(str(_ASSETS / "rokauto.ico"))
    else:
        window.iconphoto(False, photo)

    mark = photo.subsample(max(1, round(photo.width() / (32 * scale))))
    title_label = ttk.Label(header, text=f"  {title}", style="Title.TLabel", image=mark, compound=tk.LEFT)
    title_label._rokauto_mark = mark
    title_label.pack(side=tk.LEFT)

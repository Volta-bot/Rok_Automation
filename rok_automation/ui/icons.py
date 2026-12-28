"""Small, consistent line icons for labeled Tk controls and resource cards."""

from __future__ import annotations

import base64
import tkinter as tk
from tkinter import ttk

import cv2
import numpy as np


# Paths are drawn in a 20-by-20 view box. Icons sit alongside visible labels.
_PATHS = {
    "add": (((10, 4), (10, 16)), ((4, 10), (16, 10))),
    "edit": (((4, 13), (13, 4), (16, 7), (7, 16), (4, 16), (4, 13)), ((11, 6), (14, 9))),
    "delete": (((3, 6), (17, 6)), ((7, 6), (7, 3), (13, 3), (13, 6)),
               ((5, 6), (6, 17), (14, 17), (15, 6)), ((9, 9), (9, 14)), ((11, 9), (11, 14))),
    "play": (((6, 4), (16, 10), (6, 16), (6, 4)),),
    "pause": (((7, 4), (7, 16)), ((13, 4), (13, 16))),
    "stop": (((5, 5), (15, 5), (15, 15), (5, 15), (5, 5)),),
    "refresh": (((16, 8), (15, 5), (12, 3), (8, 3), (5, 5), (4, 8)), ((13, 8), (16, 8), (17, 5)),
                ((4, 12), (5, 15), (8, 17), (12, 17), (15, 15), (16, 12)), ((3, 15), (4, 12), (7, 12))),
    "log": (((3, 5), (17, 5), (17, 16), (3, 16), (3, 5)), ((6, 8), (9, 11), (6, 13)), ((11, 13), (14, 13))),
    "options": (((3, 5), (17, 5)), ((3, 10), (17, 10)), ((3, 15), (17, 15)),
                ((7, 3), (7, 7)), ((13, 8), (13, 12)), ((9, 13), (9, 17))),
    "instances": (((4, 3), (16, 3), (16, 8), (4, 8), (4, 3)),
                  ((4, 12), (16, 12), (16, 17), (4, 17), (4, 12)), ((7, 6), (8, 6)), ((7, 15), (8, 15))),
    "totals": (((4, 15), (4, 10), (7, 10), (7, 15)), ((9, 15), (9, 7), (12, 7), (12, 15)),
               ((14, 15), (14, 4), (17, 4), (17, 15)), ((3, 16), (18, 16))),
    "food": (((10, 17), (10, 7), (12, 4), (16, 3), (16, 7), (14, 10), (10, 11)),
             ((10, 14), (7, 14), (4, 11), (4, 7), (7, 8), (10, 11))),
    "wood": (((4, 9), (10, 3), (16, 9), (13, 9), (17, 14), (3, 14), (7, 9), (4, 9)), ((10, 14), (10, 17))),
    "stone": (((3, 13), (6, 5), (13, 4), (17, 11), (15, 16), (6, 16), (3, 13)), ((6, 5), (10, 9), (17, 11))),
    "gold": (((4, 14), (7, 7), (14, 7), (17, 14), (4, 14)), ((7, 7), (9, 4), (14, 4), (16, 8))),
}


def icon_image(widget: tk.Misc, name: str, color: str, size: int = 16) -> tk.PhotoImage:
    owner = widget._root()
    if not hasattr(owner, "_rokauto_line_icons"):
        owner._rokauto_line_icons = {}
    cache = owner._rokauto_line_icons
    key = (name, color, size)
    if key not in cache:
        mask = np.zeros((80, 80), dtype=np.uint8)
        for path in _PATHS[name]:
            cv2.polylines(mask, [np.asarray(path, dtype=np.int32) * 4], False, 255, 6, cv2.LINE_AA)
        rgba = np.empty((size, size, 4), dtype=np.uint8)
        rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
        rgba[:, :, :3] = rgb[::-1]
        rgba[:, :, 3] = cv2.resize(mask, (size, size), interpolation=cv2.INTER_AREA)
        _, png = cv2.imencode(".png", rgba)
        cache[key] = tk.PhotoImage(master=owner, data=base64.b64encode(png).decode("ascii"), format="png")
    return cache[key]


def set_button_icon(button: ttk.Button, name: str, color: str, disabled_color: str) -> None:
    normal = icon_image(button, name, color)
    disabled = icon_image(button, name, disabled_color)
    button.configure(image=(normal, "disabled", disabled), compound=tk.LEFT)

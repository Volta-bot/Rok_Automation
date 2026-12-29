"""Read gathering inputs from the verified node card and troop composition."""

from __future__ import annotations

import re
from decimal import Decimal

import cv2
import numpy as np

from rok_automation.vision.account_label import fold_account_text, read_text_detections, read_text_region


_RESERVE_LABEL = re.compile(r"d(?:u)?\s*t(?:ru?)?\b\s*:?[ \t]*")
_RESERVE_AMOUNT = re.compile(r"(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)")
_SPEED_BONUS = re.compile(r"[+＋]\s*([0-9]+(?:[.,][0-9]+)?)\s*[%％]")
_OCR_SCALES = (2.0, 2.8, 3.5)


def _parse_reserve(text: str) -> int | None:
    amount = text.strip()
    if _RESERVE_AMOUNT.fullmatch(amount):
        return int(amount.replace(".", ""))
    return None


def _reserve_from_detections(
    detections: tuple[tuple[str, tuple[int, int, int, int], float], ...],
    gather_button: tuple[int, int, int, int],
) -> int | None:
    x, y, width, height = gather_button
    for text, (left, top, box_width, box_height), _ in detections:
        center_y = top + box_height / 2
        if not y - 1.62 * height <= center_y <= y - 1.18 * height:
            continue
        folded = fold_account_text(text).strip()
        label = _RESERVE_LABEL.match(folded)
        if label is None:
            continue
        amount = _parse_reserve(folded[label.end():])
        if amount is not None:
            return amount
        for value, (value_x, value_y, _, value_height), _ in detections:
            if (value_x >= max(left + box_width, x + 0.56 * width)
                    and abs(value_y + value_height / 2 - center_y) <= height * 0.13):
                amount = _parse_reserve(value)
                if amount is not None:
                    return amount
    return None


def read_node_reserve(
    frame: np.ndarray, gather_button: tuple[int, int, int, int],
) -> int | None:
    """Read the amount on the node card's Dự trữ row."""
    x, y, width, height = gather_button
    bounds = (round(x + 0.08 * width), round(y - 1.73 * height),
              round(1.38 * width), round(0.64 * height))
    for upscale in _OCR_SCALES:
        try:
            detections = read_text_detections(frame, bounds, upscale=upscale)
        except Exception:
            continue
        amount = _reserve_from_detections(detections, gather_button)
        if amount is not None:
            return amount
    return None


def _gathering_speed_bounds(
    frame: np.ndarray, march_button: tuple[int, int, int, int], saturation: int,
) -> tuple[int, int, int, int] | None:
    x, y, width, height = march_button
    # The verified March control anchors the first bonus chip in the lower-left panel.
    left = max(0, round(x - 2.22 * width))
    right = min(frame.shape[1], round(x - 1.66 * width))
    top = max(0, round(y + 0.35 * height))
    bottom = min(frame.shape[0], round(y + 0.91 * height))
    if right <= left or bottom <= top:
        return None
    hsv = cv2.cvtColor(frame[top:bottom, left:right], cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (35, saturation, 75), (86, 255, 255))
    _, _, stats, _ = cv2.connectedComponentsWithStats(green)
    icons = [
        (ix, iy, iw, ih)
        for ix, iy, iw, ih, area in stats[1:]
        if (0.06 * width <= iw <= 0.12 * width and 0.06 * width <= ih <= 0.12 * width
            and area >= 0.40 * iw * ih)
    ]
    if not icons:
        return None
    ix, iy, iw, ih = min(icons)
    padding = round(0.04 * width)
    return left + ix + iw - 1, top + iy - padding, round(0.26 * width), ih + 2 * padding


def read_gathering_bonus(
    frame: np.ndarray, march_button: tuple[int, int, int, int],
) -> Decimal | None:
    """Read the first bonus slot, using its pickaxe when visible."""
    x, y, width, height = march_button
    # The first chip keeps its position when the layout omits the icon.
    first_slot = (round(x - 2.09 * width), round(y + 0.45 * height),
                  round(0.43 * width), round(0.40 * height))
    for upscale, saturation in zip(_OCR_SCALES, (105, 85, 65)):
        bounds = _gathering_speed_bounds(frame, march_button, saturation) or first_slot
        try:
            lines = read_text_region(frame, bounds, upscale=upscale, detect_text=False)
        except Exception:
            continue
        for line in lines:
            match = _SPEED_BONUS.fullmatch(line.strip())
            if match is not None:
                return Decimal(match[1].replace(",", "."))
    return None

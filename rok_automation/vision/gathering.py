"""Read gathering inputs from the verified node card and troop composition."""

from __future__ import annotations

import re
from decimal import Decimal

import cv2
import numpy as np

from rok_automation.vision.account_label import fold_account_text, read_text_detections, read_text_region
from rok_automation.vision.feature_pixels import mask_components, pixel_mask, strongest_match


_RESERVE_LABEL = re.compile(r"d(?:u)?\s*t(?:ru?)?\b\s*:?[ \t]*")
_RESERVE_AMOUNT = re.compile(r"(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)")
_SPEED_BONUS = re.compile(r"[+＋]\s*([0-9]+(?:[.,][0-9]+)?)\s*[%％]")
_MARCH_TIMER = re.compile(r"([0-9]{2})\s*:\s*([0-5][0-9])\s*:\s*([0-5][0-9])")
_OCR_SCALES = (2.0, 2.8, 3.5)


def _parse_reserve(text: str) -> int | None:
    amount = text.strip()
    if _RESERVE_AMOUNT.fullmatch(amount):
        return int(amount.replace(".", ""))
    return None


def reserve_blocked_by_marker(frame: np.ndarray, gather_button: tuple[int, int, int, int]) -> bool:
    """Check whether a green map marker or its distance badge overlaps the reserve."""
    x, y, width, height = gather_button
    left = max(0, round(x + 0.84 * width))
    right = min(frame.shape[1], round(x + 1.58 * width))
    top = max(0, round(y - 2.55 * height))
    bottom = min(frame.shape[0], round(y - 1.08 * height))
    if right <= left or bottom <= top:
        return False

    green = pixel_mask(frame[top:bottom, left:right], (35, 115, 110), (86, 255, 255), hsv=True)
    reserve_top = y - 1.63 * height
    reserve_bottom = y - 1.18 * height
    for sx, sy, sw, sh, area, _, _ in mask_components(green):
        if not (0.07 * width <= sw <= 0.18 * width and 0.22 * height <= sh <= 0.55 * height
                and left + sx <= x + 1.50 * width and area >= 0.45 * sw * sh):
            continue
        marker_top = top + sy
        marker_bottom = marker_top + sh
        icon = (marker_top - 0.07 * height, marker_bottom + 0.10 * height)
        badge = (marker_bottom + 0.18 * height, marker_bottom + 0.51 * height)
        if any(start < reserve_bottom and end > reserve_top for start, end in (icon, badge)):
            return True
    return False


def locate_node_after_pan(
    before: np.ndarray, after: np.ndarray, center: tuple[int, int] | None = None, *, leftward: bool = False,
) -> tuple[int, int] | None:
    """Track the verified node through an upward or leftward map drag."""
    if before.shape != after.shape:
        return None
    height, width = before.shape[:2]
    cx, cy = center if center is not None else (width // 2, height // 2)
    half_width, half_height = round(width * 0.035), round(height * 0.055)
    if not (half_width <= cx <= width - half_width and half_height <= cy <= height - half_height):
        return None
    patch = before[cy - half_height:cy + half_height, cx - half_width:cx + half_width]
    if not patch.size or patch.std() < 4:
        return None

    if leftward:
        x_min, x_max = cx - round(width * 0.32), cx - round(width * 0.04)
        y_min, y_max = cy - round(height * 0.035), cy + round(height * 0.035)
    else:
        x_min, x_max = cx - round(width * 0.025), cx + round(width * 0.025)
        y_min, y_max = cy - round(height * 0.38), cy - round(height * 0.05)
    # The map's perspective changes the node's apparent size as it moves up.
    best_score = 0.72
    best_point = None
    for scale in (0.80, 0.85, 0.90, 0.95, 1.0, 1.05):
        template = cv2.resize(patch, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
        th, tw = template.shape
        left = max(0, x_min - tw // 2)
        right = min(width, x_max + tw - tw // 2)
        top = max(0, y_min - th // 2)
        bottom = min(height, y_max + th - th // 2)
        if right - left < tw or bottom - top < th:
            continue
        score, (mx, my) = strongest_match(after[top:bottom, left:right], template)
        if score >= best_score:
            best_score = score
            best_point = left + mx + tw // 2, top + my + th // 2
    return best_point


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
    *, earlier: tuple[np.ndarray, tuple[int, int, int, int]] | None = None,
) -> int | None:
    """Retry on an earlier view of the same card when one is available."""
    latest = (frame, gather_button)
    for (image, button), upscale in zip((latest, earlier or latest, latest), _OCR_SCALES):
        x, y, width, height = button
        bounds = (round(x + 0.08 * width), round(y - 1.73 * height),
                  round(1.38 * width), round(0.64 * height))
        try:
            detections = read_text_detections(image, bounds, upscale=upscale)
        except Exception:
            continue
        amount = _reserve_from_detections(detections, button)
        if amount is not None:
            return amount
    return None


def _first_bonus_slot(
    frame: np.ndarray, march_button: tuple[int, int, int, int],
) -> tuple[int, int, int, int] | None:
    x, y, width, height = march_button
    # Find the pale-blue first slot even when the March template match is padded.
    left = max(0, round(x - 2.43 * width))
    right = min(frame.shape[1], round(x - 1.55 * width))
    top = max(0, round(y + 0.42 * height))
    bottom = min(frame.shape[0], round(y + 0.94 * height))
    if right <= left or bottom <= top:
        return None
    pale_blue = pixel_mask(frame[top:bottom, left:right], (218, 194, 145), (255, 255, 247))
    slots = [
        (sx, sy, sw, sh)
        for sx, sy, sw, sh, area, _, _ in mask_components(pale_blue)
        if (0.20 * width <= sw <= 0.40 * width and 0.15 * height <= sh <= 0.35 * height
            and sx + sw < right - left and area >= 0.45 * sw * sh)
    ]
    if not slots:
        return None
    sx, sy, sw, sh = min(slots)
    padding = round(0.04 * height)
    return left + sx - padding, top + sy - padding, sw + 2 * padding, sh + 2 * padding


def read_gathering_bonus(
    frame: np.ndarray, march_button: tuple[int, int, int, int],
) -> Decimal | None:
    """Read only the percentage in the first gathering bonus slot."""
    bounds = _first_bonus_slot(frame, march_button)
    if bounds is None:
        return None
    for upscale in _OCR_SCALES:
        try:
            lines = read_text_region(frame, bounds, upscale=upscale, detect_text=False)
        except Exception:
            continue
        for line in lines:
            match = _SPEED_BONUS.fullmatch(line.strip())
            if match is not None:
                return Decimal(match[1].replace(",", "."))
    return None


def read_march_seconds(frame: np.ndarray, march_button: tuple[int, int, int, int]) -> int | None:
    """Read the one-way timer beneath the label on the March button."""
    x, y, width, height = march_button
    bounds = (round(x + 0.29 * width), round(y + 0.58 * height),
              round(0.46 * width), round(0.27 * height))
    for upscale in _OCR_SCALES:
        try:
            lines = read_text_region(frame, bounds, upscale=upscale, detect_text=False)
        except Exception:
            continue
        for line in lines:
            match = _MARCH_TIMER.fullmatch(line.strip())
            if match is not None:
                hours, minutes, seconds = map(int, match.groups())
                return 3600 * hours + 60 * minutes + seconds
    return None

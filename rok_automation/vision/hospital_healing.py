"""Recognize the hospital red-cross healing bubble in a City frame."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from rok_automation.vision.screen import TemplateHit, load_color_frame


_TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "templates" / "city" / "hospital_heal_icon.png"
_CITY_SCAN_AREA = (0.072, 0.143, 0.978, 0.892)
_CHAT_HUD_RIGHT = 0.45
_CHAT_HUD_TOP = 0.84
_MIN_CONFIDENCE = 0.86
_MIN_RED_FRACTION = 0.08
_MIN_WHITE_FRACTION = 0.45
_REFERENCE_CROSS_SIZE = 18.0
_SCALE_MULTIPLIERS = (0.85, 0.95, 1.0, 1.05, 1.15)


@lru_cache(maxsize=1)
def _load_template() -> np.ndarray:
    template = cv2.imread(str(_TEMPLATE_PATH), cv2.IMREAD_COLOR)
    if template is None:
        raise FileNotFoundError(f"Missing UI template: {_TEMPLATE_PATH}")
    return template


def _red_mask(hsv: np.ndarray) -> np.ndarray:
    return (
        ((hsv[:, :, 0] <= 10) | (hsv[:, :, 0] >= 170))
        & (hsv[:, :, 1] >= 120)
        & (hsv[:, :, 2] >= 90)
    )


def _white_mask(hsv: np.ndarray) -> np.ndarray:
    return (hsv[:, :, 1] <= 55) & (hsv[:, :, 2] >= 125)


def locate_hospital_healing(screenshot: Path) -> TemplateHit | None:
    """Return the best matching hospital healing bubble in a City frame."""
    frame = load_color_frame(screenshot)
    if frame is None:
        raise FileNotFoundError(f"Could not read screenshot: {screenshot}")
    template = _load_template()
    frame_height, frame_width = frame.shape[:2]
    left, top, right, bottom = (
        round(value * dimension)
        for value, dimension in zip(
            _CITY_SCAN_AREA,
            (frame_width, frame_height, frame_width, frame_height),
        )
    )
    area = frame[top:bottom, left:right]
    if area.size == 0:
        return None
    chat_right = round(frame_width * _CHAT_HUD_RIGHT) - left
    chat_top = round(frame_height * _CHAT_HUD_TOP) - top
    hsv = cv2.cvtColor(area, cv2.COLOR_BGR2HSV)
    mask = _red_mask(hsv).astype(np.uint8)
    if chat_top < mask.shape[0] and chat_right > 0:
        mask[max(0, chat_top):, :chat_right] = 0

    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    base_height, base_width = template.shape[:2]
    best: TemplateHit | None = None
    for index in range(1, count):
        rx, ry, rw, rh, _ = stats[index]
        if rw < 6 or rh < 6 or rw > 42 or rh > 42:
            continue
        if not 0.65 <= rw / rh <= 1.5:
            continue
        scale_est = (rw + rh) / (2.0 * _REFERENCE_CROSS_SIZE)
        pad_x = round(base_width * scale_est * 0.75)
        pad_y = round(base_height * scale_est * 0.75)
        cx, cy = rx + rw // 2, ry + rh // 2
        x1, y1 = max(0, cx - pad_x), max(0, cy - pad_y)
        x2, y2 = min(area.shape[1], cx + pad_x), min(area.shape[0], cy + pad_y)
        roi = area[y1:y2, x1:x2]
        for multiplier in _SCALE_MULTIPLIERS:
            scale = scale_est * multiplier
            width, height = round(base_width * scale), round(base_height * scale)
            if width < 14 or height < 10 or width > roi.shape[1] or height > roi.shape[0]:
                continue
            interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
            resized = cv2.resize(template, (width, height), interpolation=interpolation)
            scores = cv2.matchTemplate(roi, resized, cv2.TM_CCOEFF_NORMED)
            _, score, _, (mx, my) = cv2.minMaxLoc(scores)
            if score < _MIN_CONFIDENCE:
                continue
            patch_hsv = cv2.cvtColor(roi[my:my + height, mx:mx + width], cv2.COLOR_BGR2HSV)
            if (
                _red_mask(patch_hsv).mean() < _MIN_RED_FRACTION
                or _white_mask(patch_hsv).mean() < _MIN_WHITE_FRACTION
            ):
                continue
            hit = TemplateHit(
                confidence=float(score),
                bounds=(left + x1 + mx, top + y1 + my, width, height),
            )
            if best is None or hit.confidence > best.confidence:
                best = hit
    return best

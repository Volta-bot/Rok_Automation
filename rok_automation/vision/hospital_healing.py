"""Recognize the hospital healing bubble and healing dialog."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from rok_automation.logic.resource_selector import Resource
from rok_automation.vision.account_label import fold_account_text, read_text_detections, read_text_region
from rok_automation.vision.resource_bar import parse_resource_amount
from rok_automation.vision.screen import ScreenDetector, TemplateHit, load_color_frame, load_gray_frame


_TEMPLATES = Path(__file__).resolve().parents[2] / "templates" / "city"
_TEMPLATE_PATH = _TEMPLATES / "hospital_heal_icon.png"
_TITLE_TEMPLATE = _TEMPLATES / "hospital_heal_title.png"
_CONFIRM_TEMPLATE = _TEMPLATES / "hospital_heal_confirm.png"
_CLOSE_TEMPLATE = _TEMPLATES / "hospital_heal_close.png"
_CITY_SCAN_AREA = (0.072, 0.143, 0.978, 0.892)
_CHAT_HUD_RIGHT = 0.45
_CHAT_HUD_TOP = 0.84
_MIN_CONFIDENCE = 0.86
_MIN_RED_FRACTION = 0.08
_MIN_WHITE_FRACTION = 0.45
_REFERENCE_CROSS_SIZE = 18.0
_SCALE_MULTIPLIERS = (0.85, 0.95, 1.0, 1.05, 1.15)
_HEALING_TEMPLATE_CONFIDENCE = 0.78
_ACTION_LABEL_AREA = (0.673, 0.758, 0.824, 0.842)
_COUNTDOWN = re.compile(r"(?<![\d:])(?:(\d{1,3})\s*:\s*)?([0-5]?\d)\s*:\s*([0-5]\d)(?![\d:])")
# Ratios of the canonical frame around the four cost amounts in the healing
# dialog. Each crop starts just right of its resource icon and includes room
# for larger values while leaving the neighbouring column outside.
_COST_CROPS: dict[Resource, tuple[float, float, float, float]] = {
    Resource.FOOD: (0.462, 0.670, 0.542, 0.724),
    Resource.WOOD: (0.568, 0.670, 0.648, 0.724),
    Resource.STONE: (0.674, 0.670, 0.754, 0.724),
    Resource.GOLD: (0.778, 0.670, 0.858, 0.724),
}


@dataclass(frozen=True)
class TroopHealingScreen:
    """Located controls on the hospital troop-healing dialog."""

    title: TemplateHit
    confirm: TemplateHit | None
    close: TemplateHit | None
    in_progress: bool = False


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


def locate_troop_healing_screen(screenshot: Path) -> TroopHealingScreen | None:
    """Identify the dialog by its heading, even when its Heal button is unavailable."""
    frame = load_gray_frame(screenshot)
    if frame is None:
        raise FileNotFoundError(f"Could not read screenshot: {screenshot}")
    height, width = frame.shape[:2]

    def area_pixels(area: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        left, top, right, bottom = (
            round(value * size) for value, size in zip(area, (width, height, width, height))
        )
        return left, top, right, bottom

    def locate(template: Path, area: tuple[float, float, float, float]) -> TemplateHit | None:
        left, top, right, bottom = area_pixels(area)
        hit = ScreenDetector._locate_in_frame(
            frame[top:bottom, left:right], template,
            confidence_threshold=_HEALING_TEMPLATE_CONFIDENCE, minimum_scale=0.55, refine_scale=True,
        )
        if hit is None:
            return None
        x, y, w, h = hit.bounds
        return TemplateHit(hit.confidence, (left + x, top + y, w, h))

    title = locate(_TITLE_TEMPLATE, (0.23, 0.025, 0.78, 0.17))
    if title is None:
        return None
    color = load_color_frame(screenshot)
    if color is None:
        raise FileNotFoundError(f"Could not read screenshot: {screenshot}")
    left, top, right, bottom = area_pixels(_ACTION_LABEL_AREA)
    action_text = read_text_region(color, (left, top, right - left, bottom - top), upscale=3.0, detect_text=False)
    labels = {"".join(fold_account_text(text).split()) for text in action_text}
    in_progress = "tangtoc" in labels
    # Tăng tốc uses the same blue button and can match the timed Heal template.
    confirm = None
    if "chualanh" in labels and not in_progress:
        confirm = locate(_CONFIRM_TEMPLATE, (0.65, 0.73, 0.87, 0.86))
    close = locate(_CLOSE_TEMPLATE, (0.82, 0.055, 0.90, 0.15))
    return TroopHealingScreen(title=title, confirm=confirm, close=close, in_progress=in_progress)


def _countdown_seconds(text: str) -> int | None:
    match = _COUNTDOWN.search(text)
    if match is None:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)


def read_healing_duration(frame: np.ndarray, button: TemplateHit) -> int | None:
    x, y, width, height = button.bounds
    # The template covers the button label. The projected duration is below it.
    bounds = (x + width // 4, y + height * 3 // 4, width // 2, height)
    for text in read_text_region(frame, bounds, upscale=3.0):
        if (seconds := _countdown_seconds(text)) is not None:
            return seconds
    return None


def read_hospital_countdowns(
    frame: np.ndarray, marker: TemplateHit,
) -> dict[tuple[int, int], int]:
    """Read timers in the city near the hospital that had the red cross."""
    x, y, width, height = marker.bounds
    region = (x - 2 * width, y - height, 5 * width, 5 * height)
    return {
        (left + w // 2, top + h // 2): seconds
        for text, (left, top, w, h), _ in read_text_detections(frame, region, upscale=3.0)
        if (seconds := _countdown_seconds(text)) is not None
    }


def read_troop_healing_cost(frame: Any) -> dict[Resource, int] | None:
    """Read the Food, Wood, Stone, and Gold cost from a healing dialog frame."""

    if frame is None:
        return None
    frame_height, frame_width = frame.shape[:2]
    costs: dict[Resource, int] = {}
    for resource, (left_ratio, top_ratio, right_ratio, bottom_ratio) in _COST_CROPS.items():
        bounds = (
            round(frame_width * left_ratio),
            round(frame_height * top_ratio),
            round(frame_width * (right_ratio - left_ratio)),
            round(frame_height * (bottom_ratio - top_ratio)),
        )
        amount = None
        for line in read_text_region(frame, bounds, upscale=3.0):
            amount = parse_resource_amount(line)
            if amount is not None:
                break
        if amount is None:
            return None
        costs[resource] = amount
    return costs

"""Recognize the MuMu ad controls independently of the ad artwork."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from rok_automation.game.frame import CANONICAL_CAPTURE_SIZE

_TEMPLATES = Path(__file__).resolve().parents[2] / "templates" / "navigation"


@lru_cache(maxsize=3)
def _controls(scale: float) -> tuple[np.ndarray, np.ndarray]:
    controls = []
    for name in ("mumu_remove_ads", "mumu_ad_close"):
        path = _TEMPLATES / f"{name}.png"
        template = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if template is None:
            raise FileNotFoundError(f"Missing UI template: {path}")
        if scale != 1.0:
            template = cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
        controls.append(template)
    return controls[0], controls[1]


def locate_mumu_ad_close(frame: np.ndarray) -> tuple[int, int] | None:
    """Return the X center on a canonical frame only if its ad label also matches."""
    if frame.shape[:2][::-1] != CANONICAL_CAPTURE_SIZE:
        return None
    left, top = 880, 38
    roi = cv2.cvtColor(frame[top:145, left:1195], cv2.COLOR_BGR2GRAY)
    for scale in (1.0, 0.85, 1.15):
        label, close = _controls(scale)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(roi, label, cv2.TM_CCOEFF_NORMED))
        if score < 0.88:
            continue
        # Search beside the verified label. The template includes the X
        # glyph and its dark button, separate from the Remove Ads control.
        close_left = x + label.shape[1] + round(7 * scale)
        close_top = max(0, y - 5)
        height, width = close.shape
        neighbor = roi[close_top:y + height + 7, close_left:close_left + width + round(20 * scale)]
        if neighbor.shape[0] < height or neighbor.shape[1] < width:
            continue
        _, score, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(neighbor, close, cv2.TM_CCOEFF_NORMED))
        if score >= 0.88:
            return left + close_left + dx + width // 2, top + close_top + dy + height // 2
    return None

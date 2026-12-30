"""Read alliance membership and construction status from the alliance menus."""

import re
from functools import lru_cache
from pathlib import Path

import cv2

from rok_automation.vision.account_label import read_text_detections
from rok_automation.vision.feature_pixels import native_feature_pixels, pixel_mask
from rok_automation.vision.image_pixels import read_image

_CONSTRUCTION_MARKER = (
    Path(__file__).resolve().parents[2] / "templates" / "alliance" / "resource_construction.png"
)
_TAG = re.compile(r"^\s*[\[［]([^\[\]［］]{1,12})[\]］]")


def read_alliance_tag(frame) -> str | None:
    """Read the bracketed tag in the Alliance menu's left summary panel."""
    h, w = frame.shape[:2]
    region = (round(w * .04), round(h * .58), round(w * .35), round(h * .15))
    tags = set()
    for text, _, score in read_text_detections(frame, region):
        match = _TAG.match(text)
        if match and score >= .7 and (tag := match[1].strip()):
            tags.add(tag.upper())
    return tags.pop() if len(tags) == 1 else None


@lru_cache(maxsize=1)
def _construction_template():
    return read_image(_CONSTRUCTION_MARKER)


def _green_pixels(image):
    return pixel_mask(image, (42, 120, 135), (85, 255, 255), hsv=True)


def resource_center_is_building(frame) -> bool:
    """Match the green XÂY DỰNG label and adjacent plus as a single marker."""
    h, w = frame.shape[:2]
    cards = frame[round(h * .25):round(h * .95), round(w * .09):round(w * .88)]
    mask = _green_pixels(cards)
    template = _construction_template()
    if template is None or cv2.countNonZero(mask) < 35:
        return False
    native = native_feature_pixels()
    matcher = native.FrameMatcher(mask) if native is not None else None
    # The source capture is 622px tall. Allow for changes in UI scale and cropping.
    for factor in (1, 1.05, .95, 1.1, .9, 1.15, .85, 1.2, .8):
        scale = h / 622 * factor
        marker = _green_pixels(cv2.resize(template, None, fx=scale, fy=scale))
        if matcher is None:
            scores = cv2.matchTemplate(mask, marker, cv2.TM_CCORR_NORMED)
            score = cv2.minMaxLoc(scores)[1]
        else:
            score, _ = matcher.strongest_correlation(marker)
        if score >= .84:
            return True
    return False

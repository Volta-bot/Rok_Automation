"""Read the governor name and civilization from the Vietnamese profile."""

import unicodedata
from pathlib import Path

import cv2

from rok_automation.vision.account_label import _get_ocr_engine, read_text_detections
from rok_automation.vision.screen import ScreenDetector, load_gray_frame


_GERMANY_TEXT = Path(__file__).resolve().parents[2] / "templates/profile/civilization_germany.png"


def civilization_key(text: str) -> str:
    letters = unicodedata.normalize("NFD", text.casefold()).replace("đ", "d")
    return "".join(letter for letter in letters if letter.isalpha())


def read_governor_profile(frame) -> tuple[str, str | None]:
    """Read the value beside Nền văn minh while ignoring the emblem and arrows."""
    height, width = frame.shape[:2]
    profile = (round(width * .32), round(height * .16), round(width * .34), round(height * .31))
    detections = read_text_detections(frame, profile, upscale=2.5)
    name = next((text for text, (_, y, _, _), score in detections
                 if .198 * height <= y <= .252 * height and score >= .65), "")
    field = next((bounds for text, bounds, score in detections
                  if civilization_key(text).endswith("vanminh") and score >= .65), None)
    if field is None:
        return name, None

    x, y, _, h = field
    top = y + round(h * .70)
    bottom = min(height, y + h + round(height * .053))
    text_left = x + round(height * .046)
    text_right = round(width * .54)
    if text_left >= text_right or top >= bottom:
        return name, None
    value = frame[top:bottom, text_left:text_right]

    # The very short Đức label is frequently read as ĐC, even in a clean crop.
    germany = load_gray_frame(_GERMANY_TEXT)
    if germany is not None:
        gray = cv2.cvtColor(frame[top:bottom, max(0, text_left - 7):text_right], cv2.COLOR_BGR2GRAY)
        score, _ = ScreenDetector._best_scale_match(gray, germany, minimum_scale=.72, maximum_scale=1.15)
        if score >= .90:
            return name, "Đức"

    white_text = cv2.inRange(value, (150, 150, 150), (255, 255, 255))
    points = cv2.findNonZero(white_text)
    if points is None:
        return name, None
    bx, by, bw, bh = cv2.boundingRect(points)
    crop = cv2.copyMakeBorder(white_text[by:by + bh, bx:bx + bw], 4, 4, 6, 6, cv2.BORDER_CONSTANT)
    crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    result = _get_ocr_engine()(cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR),
                               use_det=False, use_cls=False, use_rec=True)
    if result is None or not result.txts or not result.scores or result.scores[0] < .72:
        return name, None
    text = " ".join(result.txts[0].split())
    return name, text if text and all(char.isalpha() or char in " -’'" for char in text) else None

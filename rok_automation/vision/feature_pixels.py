"""Pixel operations shared by workflow detectors and their OpenCV references."""

from functools import lru_cache
import os

import cv2
import numpy as np

from rok_automation.vision.image_pixels import to_grayscale


FEATURE_PIXELS_ENV = "ROK_FEATURE_PIXELS"


def native_feature_pixels(*, default="opencv"):
    backend = os.environ.get(FEATURE_PIXELS_ENV, "auto")
    return _feature_pixels(default if backend == "auto" else backend)


@lru_cache(maxsize=3)
def _feature_pixels(backend):
    if backend == "opencv":
        return None
    if backend not in {"auto", "rust"}:
        raise ValueError(f"Invalid {FEATURE_PIXELS_ENV} {backend!r}. Use auto, rust, or opencv.")
    try:
        from _rok_vision import _rok_vision

        if not hasattr(_rok_vision, "viewport_card_shifts"):
            raise ImportError("Missing native feature pixel operations")
    except ImportError as exc:
        if backend == "rust":
            raise RuntimeError("The Rust feature detectors require the current native vision wheel") from exc
        return None
    return _rok_vision


def strongest_match(image, template, *, default="opencv"):
    return frame_match(image, default=default)(template)


def frame_match(image, *, default="opencv"):
    native = native_feature_pixels(default=default)
    if native is not None:
        matcher = native.ColorFrameMatcher if image.ndim == 3 else native.FrameMatcher
        return matcher(image).strongest_match

    def match(template):
        scores = cv2.matchTemplate(image, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, point = cv2.minMaxLoc(scores)
        return score, point

    return match


def pixel_difference(before, after, threshold=0, *, default="opencv"):
    native = native_feature_pixels(default=default)
    if native is not None:
        return native.pixel_difference(before, after, threshold)
    difference = cv2.absdiff(before, after)
    return float(difference.mean()), float((difference > threshold).mean())


def pixel_mask(image, lower, upper, *, hsv=False, second_range=None):
    native = native_feature_pixels()
    if native is not None:
        ranges = [(lower, upper)]
        if second_range is not None:
            ranges.append(second_range)
        pixels = native.pixel_mask(image, ranges, hsv)
        return np.frombuffer(pixels, dtype=np.uint8).reshape(image.shape[:2])
    color = cv2.cvtColor(image, cv2.COLOR_BGR2HSV) if hsv else image
    mask = cv2.inRange(color, lower, upper)
    if second_range is not None:
        mask |= cv2.inRange(color, *second_range)
    return mask


def mask_components(mask):
    native = native_feature_pixels()
    if native is not None:
        return native.mask_components(mask)
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return [(*row, *center) for row, center in zip(stats[1:], centers[1:])]


def mask_lines(mask, close_size, threshold, min_length, max_gap):
    native = native_feature_pixels()
    if native is not None:
        closed = np.frombuffer(native.close_mask(mask, close_size), dtype=np.uint8).reshape(mask.shape)
        return native.line_segments(closed, threshold, min_length, max_gap)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_size, close_size))
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    lines = cv2.HoughLinesP(closed, 1, np.pi / 180, threshold, minLineLength=min_length, maxLineGap=max_gap)
    return [] if lines is None else lines[:, 0, :].tolist()


def feature_gray(image, *, blur=False):
    if image.ndim == 2 and not blur:
        return image
    native = native_feature_pixels()
    if native is not None:
        data = native.gray_feature(image, image.ndim == 3, blur)
        return np.frombuffer(data, dtype=np.uint8).reshape(image.shape[:2])
    gray = to_grayscale(image)
    return cv2.GaussianBlur(gray, (5, 5), 0) if blur else gray


def external_contours(mask):
    native = native_feature_pixels()
    if native is not None:
        return native.external_contours(mask)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return [(*cv2.boundingRect(contour), cv2.contourArea(contour)) for contour in contours]

"""Main-screen pixel operations with an OpenCV comparison path."""

from functools import lru_cache
import os

import cv2
import numpy as np


SCREEN_PIXELS_ENV = "ROK_SCREEN_PIXELS"


def native_screen_pixels():
    return _screen_pixels(os.environ.get(SCREEN_PIXELS_ENV, "auto"))


@lru_cache(maxsize=3)
def _screen_pixels(backend):
    if backend == "opencv":
        return None
    if backend not in {"rust", "auto"}:
        raise ValueError(f"Invalid {SCREEN_PIXELS_ENV} {backend!r}. Use rust, opencv, or auto.")
    try:
        from _rok_vision import _rok_vision

        if not all(hasattr(_rok_vision, name) for name in ("color_row_counts", "hsv_components", "close_edges")):
            raise ImportError("Missing native screen pixel operations")
    except ImportError as exc:
        if backend == "rust":
            raise RuntimeError("The Rust screen pixel operations require the current native vision wheel") from exc
        return None
    return _rok_vision


def color_row_counts(image, lower, upper):
    native = native_screen_pixels()
    if native is not None:
        return native.color_row_counts(image, lower, upper)
    return np.count_nonzero(cv2.inRange(image, lower, upper), axis=1)


def hsv_components(image, lower, upper):
    native = native_screen_pixels()
    if native is not None:
        return native.hsv_components(image, lower, upper)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, lower, upper)
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask)
    return [(*row[2:], *center) for row, center in zip(stats[1:], centers[1:])]


def close_edges(gray):
    native = native_screen_pixels()
    if native is not None:
        return np.frombuffer(native.close_edges(gray), dtype=np.uint8).reshape(gray.shape)
    # The absolute gradient gives a light or dark X the same profile.
    blurred = cv2.GaussianBlur(gray, (3, 3), 0.65)
    dx = cv2.Sobel(blurred, cv2.CV_32F, 1, 0)
    dy = cv2.Sobel(blurred, cv2.CV_32F, 0, 1)
    return cv2.convertScaleAbs(cv2.magnitude(dx, dy), alpha=0.25)

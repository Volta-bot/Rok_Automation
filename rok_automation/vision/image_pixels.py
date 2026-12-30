"""Decode, convert, and write frames across the Python and Rust boundary."""

from functools import lru_cache
import os
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray


Frame = NDArray[np.uint8]
CAPTURE_PIXELS_ENV = "ROK_CAPTURE_PIXELS"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class ImageProcessingError(ValueError):
    """A frame could not be converted or encoded."""


def native_capture_pixels(*, default="auto"):
    backend = os.environ.get(CAPTURE_PIXELS_ENV, "auto")
    return _capture_pixels(default if backend == "auto" else backend)


@lru_cache(maxsize=3)
def _capture_pixels(backend):
    if backend == "opencv":
        return None
    if backend not in {"auto", "rust"}:
        raise ValueError(f"Invalid {CAPTURE_PIXELS_ENV} {backend!r}. Use auto, rust, or opencv.")
    try:
        from _rok_vision import _rok_vision

        if not hasattr(_rok_vision, "diagnostic_png"):
            raise ImportError("Missing native capture pixel operations")
    except ImportError as exc:
        if backend == "rust":
            raise RuntimeError("The Rust capture path requires the current native vision wheel") from exc
        return None
    return _rok_vision


def decode_image(data: bytes, *, grayscale: bool = False) -> Frame | None:
    if not data:
        return None
    native = native_capture_pixels()
    if native is not None and data.startswith(_PNG_SIGNATURE):
        try:
            decoded = native.decode_png(data, grayscale)
        except ValueError:
            return None
        if decoded is not None:
            pixels, width, height = decoded
            shape = (height, width) if grayscale else (height, width, 3)
            return np.frombuffer(pixels, dtype=np.uint8).reshape(shape)
    mode = cv2.IMREAD_GRAYSCALE if grayscale else cv2.IMREAD_COLOR
    try:
        return cv2.imdecode(np.frombuffer(data, dtype=np.uint8), mode)
    except cv2.error:
        return None


def read_image(path: Path, *, grayscale: bool = False) -> Frame | None:
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    return decode_image(data, grayscale=grayscale)


def to_grayscale(frame: Frame) -> Frame:
    if frame.ndim == 2:
        return frame
    native = native_capture_pixels(default="opencv")
    if native is not None and frame.dtype == np.uint8 and frame.shape[2] == 3:
        pixels = native.capture_gray(frame)
        return np.frombuffer(pixels, dtype=np.uint8).reshape(frame.shape[:2])
    try:
        return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    except cv2.error as exc:
        raise ImageProcessingError(str(exc)) from exc


def encode_png(frame: Frame) -> bytes:
    native = native_capture_pixels()
    if native is not None and frame.dtype == np.uint8:
        return native.encode_png(frame)
    try:
        ok, encoded = cv2.imencode(".png", frame)
    except cv2.error as exc:
        raise ImageProcessingError(str(exc)) from exc
    if not ok:
        raise OSError("PNG encoding failed")
    return encoded.tobytes()


def write_image(path: Path, frame: Frame) -> bool:
    path = Path(path)
    if path.suffix.casefold() == ".png":
        path.write_bytes(encode_png(frame))
        return True
    try:
        return bool(cv2.imwrite(str(path), frame))
    except cv2.error as exc:
        raise ImageProcessingError(str(exc)) from exc


def upright_renderer_frame(rgba: memoryview) -> Frame:
    height, width, _ = rgba.shape
    native = native_capture_pixels()
    if native is not None:
        data = native.flip_renderer_frame(rgba)
        return np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
    try:
        return cv2.cvtColor(cv2.flip(np.asarray(rgba), 0), cv2.COLOR_RGBA2BGR)
    except cv2.error as exc:
        raise ImageProcessingError(str(exc)) from exc


def resize_capture_pixels(frame: Frame, width: int, height: int, *, area: bool) -> Frame:
    native = native_capture_pixels(default="opencv")
    if native is not None and frame.dtype == np.uint8:
        data = native.resize_capture(frame, width, height, area)
        shape = (height, width, *frame.shape[2:])
        return np.frombuffer(data, dtype=np.uint8).reshape(shape)
    try:
        return cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA if area else cv2.INTER_LINEAR)
    except cv2.error as exc:
        raise ImageProcessingError(str(exc)) from exc


def display_pixel_difference(first: Frame, second: Frame) -> float:
    native = native_capture_pixels(default="opencv")
    if native is not None:
        return native.display_difference(first, second)
    first_small = resize_capture_pixels(first, 160, 90, area=True)
    second_small = resize_capture_pixels(second, 160, 90, area=True)
    try:
        return float(cv2.absdiff(first_small, second_small).mean())
    except cv2.error as exc:
        raise ImageProcessingError(str(exc)) from exc


def diagnostic_png(width: int, height: int, lines: list[str]) -> bytes:
    native = native_capture_pixels()
    if native is not None:
        return native.diagnostic_png(width, height, lines)
    frame = np.full((height, width, 3), 28, dtype=np.uint8)
    for row, line in enumerate(lines):
        cv2.putText(frame, line, (48, 66 + row * 38), cv2.FONT_HERSHEY_SIMPLEX,
                    0.75, (235, 235, 235), 1, cv2.LINE_AA)
    return encode_png(frame)

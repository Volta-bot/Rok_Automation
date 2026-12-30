"""Read the player's visible city label from a world-map screenshot."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import re
import sys
import unicodedata
from threading import Lock
from typing import Any

import cv2
from rok_automation.game.console import safe_print
from rok_automation.performance import timed

from rok_automation.logic.resource_selector import (
    Resource,
    account_name_without_guild,
    resource_for_account,
)
from rok_automation.runtime import CUDA_OCR_ENV, DIRECTML_OCR_ENV
from rok_automation.vision.native_bundle import NativeCpuOcr

_OCR_ENGINE: Any | None = None
_OCR_GPU_BACKEND: str | None = None
_OCR_LOCK = Lock()
VISION_ASSETS_ENV = "ROK_VISION_ASSETS"
OCR_BACKEND_ENV = "ROK_OCR_BACKEND"
_SOURCE_VISION_ASSETS = Path(__file__).resolve().parents[2] / "build" / "vision-assets"


def fold_account_text(text: str) -> str:
    """Remove accents and case differences in account menu OCR."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(
        char for char in decomposed if not unicodedata.category(char).startswith("M")
    ).replace("đ", "d")


def _get_ocr_engine() -> Any:
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        if getattr(sys, "frozen", False):
            _OCR_ENGINE = NativeCpuOcr(Path(sys._MEIPASS) / "vision_assets")
            return _OCR_ENGINE
        gpu_backend = None
        if os.environ.get(DIRECTML_OCR_ENV) == "1":
            gpu_backend = "DirectML"
        elif os.environ.get(CUDA_OCR_ENV) == "1":
            gpu_backend = "CUDA"
        if gpu_backend or os.environ.get(OCR_BACKEND_ENV) == "rapidocr":
            _OCR_ENGINE = _create_ocr_engine(gpu_backend=gpu_backend)
        else:
            _OCR_ENGINE = NativeCpuOcr(Path(os.environ.get(VISION_ASSETS_ENV) or _SOURCE_VISION_ASSETS))
    return _OCR_ENGINE


def _create_ocr_engine(*, gpu_backend: str | None = None) -> Any:
    global _OCR_GPU_BACKEND
    _OCR_GPU_BACKEND = None
    try:
        from rapidocr import OCRVersion, RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "RapidOCR is unavailable. Install the optional comparison dependencies with: "
            "python -m pip install -e '.[reference-ocr]'"
        ) from exc

    logging.getLogger("RapidOCR").disabled = True
    params = {
        "Global.log_level": "critical",
        "Det.lang_type": "ch",
        "Det.ocr_version": OCRVersion.PPOCRV6,
        # UI text crops are already enlarged by their readers.
        "Det.limit_side_len": 576,
        "Rec.lang_type": "vi",
        "Rec.ocr_version": OCRVersion.PPOCRV6,
    }
    if gpu_backend:
        try:
            engine = _initialize_gpu_ocr(RapidOCR, params, gpu_backend)
        except Exception as exc:
            safe_print(f"[Warning] {gpu_backend} OCR unavailable ({exc}). Using CPU OCR.")
        else:
            _OCR_GPU_BACKEND = gpu_backend
            name = "NVIDIA CUDA" if gpu_backend == "CUDA" else gpu_backend
            safe_print(f"[Info] Using {name} for OCR.")
            return engine
    return RapidOCR(params=params)


def _initialize_gpu_ocr(rapid_ocr, params: dict, backend: str) -> Any:
    import onnxruntime

    provider = "CUDAExecutionProvider" if backend == "CUDA" else "DmlExecutionProvider"
    if provider not in onnxruntime.get_available_providers():
        raise RuntimeError(f"the {backend}-enabled ONNX Runtime is required")
    if backend == "CUDA":
        onnxruntime.preload_dlls(directory="")
        # ONNX Runtime can warn about its plugin probe while using the bundled CUDA provider.
        onnxruntime.set_default_logger_severity(3)
        options = {
            "EngineConfig.onnxruntime.use_cuda": True,
            "EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_algo_search": "HEURISTIC",
        }
    else:
        options = {
            "EngineConfig.onnxruntime.use_dml": True,
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        }
    engine = rapid_ocr(params={**params, **options})
    for stage in (engine.text_det, engine.text_cls, engine.text_rec):
        if stage.session.session.get_providers()[:1] != [provider]:
            raise RuntimeError(f"ONNX Runtime could not activate {backend} for all OCR stages")
    return engine


def run_ocr(image: Any, *, detect_text: bool = True) -> Any:
    """Select each OCR stage explicitly because RapidOCR retains its call options."""
    global _OCR_ENGINE
    options = dict(use_det=detect_text, use_cls=detect_text, use_rec=True)
    with _OCR_LOCK:
        try:
            return _get_ocr_engine()(image, **options)
        except Exception as exc:
            if not _OCR_GPU_BACKEND:
                raise
            safe_print(f"[Warning] {_OCR_GPU_BACKEND} OCR failed ({exc}). Retrying with CPU OCR.")
        _OCR_ENGINE = None
        _OCR_ENGINE = _create_ocr_engine()
        return _OCR_ENGINE(image, **options)


@timed("ocr")
def read_text_region(
    frame: Any,
    bounds: tuple[int, int, int, int],
    *,
    upscale: float = 2.0,
    detect_text: bool = True,
) -> tuple[str, ...]:
    """Read OCR lines from a selected screenshot region after enlarging it."""

    x, y, width, height = bounds
    frame_height, frame_width = frame.shape[:2]
    left = max(0, x)
    top = max(0, y)
    right = min(frame_width, x + width)
    bottom = min(frame_height, y + height)
    if right <= left or bottom <= top:
        return ()

    region = frame[top:bottom, left:right]
    if region.ndim == 2:
        region = cv2.cvtColor(region, cv2.COLOR_GRAY2BGR)
    enlarged = cv2.resize(
        region,
        None,
        fx=upscale,
        fy=upscale,
        interpolation=cv2.INTER_CUBIC,
    )
    result = run_ocr(enlarged, detect_text=detect_text)
    return tuple(result.txts or ()) if result is not None else ()


@timed("ocr")
def read_text_detections(
    frame: Any,
    bounds: tuple[int, int, int, int],
    *,
    upscale: float = 2.0,
) -> tuple[tuple[str, tuple[int, int, int, int], float], ...]:
    """Read OCR strings with their boxes in full-frame coordinates."""

    x, y, width, height = bounds
    frame_height, frame_width = frame.shape[:2]
    left, top = max(0, x), max(0, y)
    right, bottom = min(frame_width, x + width), min(frame_height, y + height)
    if right <= left or bottom <= top:
        return ()

    region = frame[top:bottom, left:right]
    if region.ndim == 2:
        region = cv2.cvtColor(region, cv2.COLOR_GRAY2BGR)
    enlarged = cv2.resize(
        region,
        None,
        fx=upscale,
        fy=upscale,
        interpolation=cv2.INTER_CUBIC,
    )
    result = run_ocr(enlarged)
    texts = getattr(result, "txts", None)
    boxes = getattr(result, "boxes", None)
    if texts is None or boxes is None:
        return ()

    detections = []
    scores = (
        result.scores
        if result.scores is not None
        else [0.0] * len(texts)
    )
    for text, box, score in zip(texts, boxes, scores):
        x1 = left + int(float(box[:, 0].min()) / upscale)
        y1 = top + int(float(box[:, 1].min()) / upscale)
        x2 = left + int(float(box[:, 0].max()) / upscale)
        y2 = top + int(float(box[:, 1].max()) / upscale)
        detections.append((text, (x1, y1, max(1, x2 - x1), max(1, y2 - y1)), float(score)))
    return tuple(detections)


def read_army_count(frame: Any) -> int | None:
    """Read the right-side march counter (for example, ``3/5``)."""

    frame_height, frame_width = frame.shape[:2]
    lines = read_text_region(
        frame,
        (
            round(frame_width * 0.90),
            round(frame_height * 0.15),
            round(frame_width * 0.10),
            round(frame_height * 0.22),
        ),
        upscale=3.0,
    )
    return _parse_army_count(lines)


def read_march_queue_count(frame: Any) -> int | None:
    """Read the count on the top-right Hàng đợi header of the troop picker."""

    height, width = frame.shape[:2]
    left = round(width * .90)
    lines = read_text_region(frame, (left, 0, width - left, round(height * .06)), upscale=3.0)
    return _parse_army_count(lines)


def _parse_army_count(lines: tuple[str, ...]) -> int | None:
    text = " ".join(lines).replace("／", "/").replace("|", "/")
    match = re.search(r"(?<!\d)([0-5])\s*/\s*5(?!\d)", text)
    return int(match.group(1)) if match else None


@timed("ocr")
def read_account_label(
    frame: Any,
) -> tuple[str | None, Resource | None]:
    """Return the centered account label and its keyword-selected resource.

    The player's city is centered on the world map. Search that area for an
    OCR line containing one of the supported resource keywords, then remove
    bracketed guild text from the displayed account name.
    """

    frame_height, frame_width = frame.shape[:2]
    left = round(frame_width * 0.10)
    right = round(frame_width * 0.90)
    top = round(frame_height * 0.10)
    bottom = round(frame_height * 0.84)
    map_crop = frame[top:bottom, left:right]
    if map_crop.size == 0:
        return None, None

    enlarged = cv2.resize(
        map_crop,
        None,
        fx=1.7,
        fy=1.7,
        interpolation=cv2.INTER_CUBIC,
    )
    result = run_ocr(enlarged)
    texts = getattr(result, "txts", None)
    boxes = getattr(result, "boxes", None)
    if texts is None or boxes is None:
        return None, None

    candidates: list[tuple[float, str, Resource]] = []
    fallback_candidates: list[tuple[float, str]] = []
    scores = result.scores if result.scores is not None else ()
    for text, confidence, box in zip(texts, scores, boxes):
        account_name = account_name_without_guild(text)
        if not account_name:
            continue

        center_x = left + float(box[:, 0].mean()) / 1.7
        center_y = top + float(box[:, 1].mean()) / 1.7
        normalized_x = center_x / frame_width
        normalized_y = center_y / frame_height
        # Own-city labels are close to the camera's map center. The mild
        # location weight breaks ties when another city label is also visible.
        distance = abs(normalized_x - 0.5) + abs(normalized_y - 0.42)
        rank = float(confidence) - 0.20 * distance

        resource = resource_for_account(text)
        if resource is not None:
            candidates.append((rank, account_name, resource))
        elif (
            len(account_name) >= 3
            and re.search(r"[A-Za-zÀ-ỹ]", account_name)
            and 0.30 <= normalized_x <= 0.72
            and 0.30 <= normalized_y <= 0.65
        ):
            has_guild_tag = "[" in text or "]" in text
            fallback_rank = rank + (0.25 if has_guild_tag else 0.0) - 0.40 * distance
            fallback_candidates.append((fallback_rank, account_name))

    if candidates:
        _rank, account_name, resource = max(candidates, key=lambda item: item[0])
        return account_name, resource
    if fallback_candidates:
        _rank, account_name = max(fallback_candidates, key=lambda item: item[0])
        return account_name, None
    return None, None

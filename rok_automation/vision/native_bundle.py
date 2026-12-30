"""Load the native CPU OCR engine and adapt its results for the vision callers."""

from dataclasses import dataclass
import importlib
import json
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class NativeOcrResult:
    txts: tuple[str, ...]
    scores: tuple[float, ...]
    boxes: np.ndarray | None


class NativeCpuOcr:
    backend = "rust-cpu"

    def __init__(self, assets: Path) -> None:
        extension, manifest, self.runtime_version = _load_bundle(assets)
        models = manifest["models"]
        self._engine = extension.CpuOcr(
            assets / manifest["runtime"], assets / models["detection"],
            assets / models["recognition"], assets / models["orientation"],
            assets / manifest["dictionary"],
        )

    def __call__(self, image: np.ndarray, *, use_det: bool = True,
                 use_cls: bool = True, use_rec: bool = True) -> NativeOcrResult:
        if not use_rec or use_det != use_cls:
            raise ValueError("CPU OCR supports full recognition or recognition of a pre-cropped line")
        rows = self._engine.read_regions(image) if use_det else self._engine.read_line(image)
        if not rows:
            return NativeOcrResult((), (), None)
        texts, scores, boxes = zip(*rows)
        return NativeOcrResult(texts, scores, np.asarray(boxes, dtype=np.float32) if use_det else None)


def _load_bundle(assets: Path):
    assets = assets.resolve()
    try:
        manifest = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Cannot read native vision manifest in {assets}: {exc}") from exc
    try:
        extension = importlib.import_module("_rok_vision._rok_vision")
    except ImportError as exc:
        raise RuntimeError(f"Cannot import packaged native vision extension: {exc}") from exc
    files = [assets / name for name in manifest["files"]]
    runtime = extension.probe_cpu_bundle(assets / manifest["runtime"], files)
    expected = manifest["versions"]["onnxruntime"]
    if runtime != expected:
        raise RuntimeError(f"Packaged CPU ONNX Runtime is {runtime}, expected {expected}")
    return extension, manifest, runtime


def probe_packaged_vision(bundle_root: Path) -> dict:
    extension, manifest, runtime = _load_bundle(bundle_root / "vision_assets")
    return {"ok": True, "extension": extension.__version__, "cpu_onnxruntime": runtime,
            "assets": list(manifest["files"])}

"""Verify the packaged Windows CPU vision files before switching OCR backends."""

import importlib
import json
from pathlib import Path


def probe_packaged_vision(bundle_root: Path) -> dict:
    assets = bundle_root / "vision_assets"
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
    return {"ok": True, "extension": extension.__version__, "cpu_onnxruntime": runtime,
            "assets": [path.name for path in files]}

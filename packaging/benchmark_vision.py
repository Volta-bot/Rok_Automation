"""Measure the Windows CPU vision reference in a fresh process per case."""

import argparse
import ctypes
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "line_amount": ("line", None, (-4, 0, 264, 80), 2.0),
    "line_vip_price": ("line", "vip_shop_quick_buy.png", (347, 96, 101, 38), 2.0),
    "line_outside": ("line", None, (260, 80, 10, 10), 2.0),
    "full_queue": ("full", "full_march_queue.png", (1152, 0, 128, 43), 3.0),
    "full_healing": ("full", "troop_healing_active_dialog.png", (410, 360, 320, 135), 1.0),
    "focused_dispatch": ("focused", "troop_healing.png", "TROOP_COMPOSITION", None),
    "focused_moved": ("focused", None, "TROOP_COMPOSITION", None),
    "broad_city": ("broad", "forge_bone_stacked.png", None, None),
    "broad_search": ("broad", "barbarian_search.png", None, None),
    "broad_queue": ("broad", "full_march_queue.png", None, None),
    "broad_blank": ("broad", None, None, None),
}


def memory_bytes():
    # PROCESS_MEMORY_COUNTERS_EX exposes working set and private commit separately.
    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong),
                    ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                    ("pool", ctypes.c_size_t * 4), ("pagefile", ctypes.c_size_t),
                    ("peak_pagefile", ctypes.c_size_t), ("private_usage", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    get_memory = kernel.K32GetProcessMemoryInfo
    get_memory.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    counters = Counters()
    if not get_memory(kernel.GetCurrentProcess(), ctypes.byref(counters), ctypes.sizeof(counters)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {"physical_working_set": counters.working_set, "private_commit": counters.private_usage}


def sha256_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_case(name, samples, work):
    import cv2
    import numpy as np
    import onnxruntime
    from rok_automation.vision.account_label import (
        _get_ocr_engine, _parse_army_count, read_text_detections, read_text_region,
    )
    from rok_automation.vision.resource_bar import parse_resource_amount
    from rok_automation.vision.screen import ScreenDetector, ScreenState

    kind, fixture, bounds, upscale = CASES[name]
    detector = ScreenDetector()
    expected = (ScreenState[bounds],) if kind == "focused" else ()
    candidates = frozenset(expected) if expected else None
    if expected:
        dispatch_fixture = ROOT / "tests" / "fixtures" / "troop_healing.png"
        seeded = detector.detect(dispatch_fixture, candidate_states=candidates,
                                 expected_states=expected, read_account=False)
        if seeded.state is not expected[0] or seeded.bounds is None:
            raise RuntimeError("Could not seed the focused dispatch position from the fixture")
    path = ROOT / "tests" / "fixtures" / fixture if fixture else None
    if path:
        frame = cv2.imread(str(path))
        if frame is None:
            raise RuntimeError(f"Unreadable benchmark fixture {path}")
    elif kind == "line":
        frame = np.full((80, 260), 255, np.uint8)
        cv2.putText(frame, "17.7M", (7, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.6, 0, 3)
    else:
        frame = np.zeros((720, 1280, 3), np.uint8)
        if name == "focused_moved":
            dispatch_frame = cv2.imread(str(dispatch_fixture))
            x, y, width, height = seeded.bounds
            shifted = x - 100
            frame[y:y + height, shifted:shifted + width] = dispatch_frame[y:y + height, x:x + width]
        path = work / f"{name}.png"
        if not cv2.imwrite(str(path), frame):
            raise RuntimeError(f"Could not write benchmark frame {path}")

    def measure():
        if kind == "line":
            lines = read_text_region(frame, bounds, upscale=upscale, detect_text=False)
            return {"text": lines, "parsed_amount": [parse_resource_amount(text) for text in lines]}
        if kind == "full":
            rows = read_text_detections(frame, bounds, upscale=upscale)
            return {"detections": rows, "queue_count": _parse_army_count(tuple(row[0] for row in rows))}
        result = detector.detect(path, read_account=False, resource_details=frozenset(),
                                 candidate_states=candidates, expected_states=expected, fast_only=bool(expected))
        return {"state": result.state.name, "click_bounds": result.bounds,
                "queue_count": result.armies_out, "confidence": result.confidence}

    def timed_measure():
        start = perf_counter_ns()
        result = measure()
        return result, (perf_counter_ns() - start) / 1_000_000

    before = memory_bytes()
    reference, cold_ms = timed_measure()
    after_cold = memory_bytes()
    warm_ms = []
    for _ in range(samples):
        result, elapsed = timed_measure()
        if result != reference:
            raise RuntimeError(f"{name} changed between cold and warmed calls: {reference!r} != {result!r}")
        warm_ms.append(elapsed)
    after_warm = memory_bytes()
    providers = None
    if (kind in {"line", "full"} and name != "line_outside") or name == "broad_queue":
        engine = _get_ocr_engine()
        providers = [stage.session.session.get_providers()
                     for stage in (engine.text_det, engine.text_cls, engine.text_rec)]
        if any(stage != ["CPUExecutionProvider"] for stage in providers):
            raise RuntimeError(f"{name} did not use CPU-only OCR: {providers}")
    return {"input_sha256": sha256_file(path) if fixture else hashlib.sha256(frame).hexdigest(),
            "opencv_threads": cv2.getNumThreads(), "onnxruntime": onnxruntime.__version__,
            "ocr_providers": providers, "result": reference,
            "cold_ms": cold_ms, "median_ms": statistics.median(warm_ms),
            "p95_ms": sorted(warm_ms)[math.ceil(0.95 * samples) - 1],
            "memory_bytes": {"before": before, "after_cold": after_cold, "after_warm": after_warm}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=12, help="Warm samples per case")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare-with", type=Path, help="Require matching inputs, settings, and evidence")
    parser.add_argument("--case", choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "win32" or args.samples < 1:
        parser.error("Run on Windows with at least one warm sample.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT))
    if args.case:
        report = run_case(args.case, args.samples, args.output.parent)
    else:
        env = dict(os.environ, ROK_DIRECTML_OCR="0", ROK_CUDA_OCR="0", ROK_OCR_BACKEND="rapidocr",
                   ROK_TEMPLATE_MATCHER="opencv")
        templates = dict((p.relative_to(ROOT).as_posix(), sha256_file(p))
                         for p in sorted((ROOT / "templates").rglob("*.png")))
        report = {"settings": {"platform": platform.platform(), "machine": platform.machine(),
                               "python": platform.python_version(), "samples": args.samples,
                               "versions": {name: importlib.metadata.version(name) for name in
                                            ("opencv-python", "numpy", "onnxruntime", "rapidocr")},
                               "templates": templates, "cases": CASES}, "cases": {}}
        for name in CASES:
            path = args.output.with_suffix(f".{name}.json")
            subprocess.run([sys.executable, __file__, "--case", name, "--samples", str(args.samples),
                            "--output", str(path)], env=env, check=True)
            report["cases"][name] = json.loads(path.read_text(encoding="utf-8"))
            path.unlink()
        if args.compare_with:
            previous = json.loads(args.compare_with.read_text(encoding="utf-8"))
            if previous["settings"] != json.loads(json.dumps(report["settings"])):
                raise RuntimeError("Benchmark settings differ from the previous run")
            for name, case in report["cases"].items():
                for key in ("input_sha256", "opencv_threads", "ocr_providers", "result"):
                    if case[key] != previous["cases"][name][key]:
                        raise RuntimeError(f"Benchmark {name} differs in {key}")
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

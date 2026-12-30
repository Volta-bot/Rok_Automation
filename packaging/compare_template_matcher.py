"""Compare complete screen and template searches using OpenCV and Rust."""

import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter_ns

from benchmark_vision import memory_bytes, sha256_file

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
BROAD = {
    "city": "forge_bone_stacked.png",
    "search": "barbarian_search.png",
    "dispatch": "troop_healing.png",
    "gather": "alliance_gather_popup.png",
    "unknown": "reward_city_menu_open.png",
    "queue": "full_march_queue.png",
}
CASES = (*BROAD, "focused", "moved", "scale_search")


def load_case(case):
    import cv2
    import numpy as np
    from rok_automation.vision import screen

    detector = screen.ScreenDetector()
    if case in BROAD:
        path = FIXTURES / BROAD[case]

        def scan():
            result = detector.detect(path, read_account=False, resource_details=frozenset())
            return (result.state.name, result.bounds, result.resource_level, result.armies_out), result.confidence

        return scan, sha256_file(path)

    path = ROOT / "templates" / "navigation" / "world_search_button.png"
    template = screen._load_gray_template(path)
    scaled = cv2.resize(template, None, fx=0.65, fy=0.65, interpolation=cv2.INTER_AREA)
    height, width = scaled.shape
    search = np.zeros((720, 1280), dtype=np.uint8)
    search[486:486 + height, 34:34 + width] = scaled

    if case == "scale_search":
        def scale_search():
            screen._SCALE_CACHE.clear()
            score, position = detector._best_scale_match(search[430:650, :180], template)
            return position, score

        return scale_search, sha256_file(path)

    def locate(frame, *, fast=False):
        return detector._locate_in_frame(frame, path, confidence_threshold=0.78, fast_only=fast)

    initial = locate(search)
    if initial is None or locate(search, fast=True) is None:
        raise RuntimeError("Could not seed the focus position")
    if case == "focused":
        def focused():
            hit = locate(search, fast=True)
            return hit.bounds, hit.confidence

        return focused, sha256_file(path)

    moved = np.zeros_like(search)
    moved[523:523 + height, 92:92 + width] = scaled
    positions = screen._POSITION_CACHE.copy()

    def recover():
        screen._POSITION_CACHE.clear()
        screen._POSITION_CACHE.update(positions)
        stale = locate(moved, fast=True)
        recovered = locate(moved)
        pinned = locate(moved, fast=True)
        if stale is not None or recovered is None or pinned is None:
            raise RuntimeError("Moved control did not miss the stale position and recover")
        return (initial.bounds, recovered.bounds, pinned.bounds), recovered.confidence

    return recover, sha256_file(path)


def measure(case, count):
    scan, input_hash = load_case(case)
    before = memory_bytes()
    times = []
    scores = []
    decisions = []
    for _ in range(count + 1):
        start = perf_counter_ns()
        result, score = scan()
        times.append((perf_counter_ns() - start) / 1_000_000)
        decisions.append(result)
        scores.append(score)
    return {"decisions": decisions, "scores": scores, "input_sha256": input_hash,
            "cold_ms": times[0], "median_ms": statistics.median(times[1:]), "slowest_ms": max(times[1:]),
            "memory_before": before, "memory_after": memory_bytes()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True, help="Directory containing the unpacked wheel")
    parser.add_argument("--assets", type=Path, required=True, help="Prepared CPU OCR asset directory")
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--case", choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be at least one")
    sys.path.insert(0, str(ROOT))
    if args.case:
        print(json.dumps(measure(args.case, args.samples)))
        return

    results = {}
    for case in CASES:
        results[case] = {}
        for backend in ("opencv", "rust"):
            with tempfile.TemporaryDirectory(prefix="rok-template-comparison-") as state:
                env = dict(os.environ, PYTHONPATH=str(args.wheel.resolve()), ROK_VISION_ASSETS=str(args.assets.resolve()),
                           ROK_OCR_BACKEND="rust", ROK_STATE_DIR=state, ROK_CUDA_OCR="0", ROK_DIRECTML_OCR="0",
                           ROK_TEMPLATE_MATCHER=backend)
                command = [sys.executable, __file__, "--output", str(args.output), "--case", case,
                           "--wheel", str(args.wheel), "--assets", str(args.assets), "--samples", str(args.samples)]
                results[case][backend] = json.loads(subprocess.check_output(command, env=env, text=True))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    for case, backends in results.items():
        reference, rust = backends["opencv"], backends["rust"]
        if reference["input_sha256"] != rust["input_sha256"] or reference["decisions"] != rust["decisions"]:
            raise SystemExit(f"Template matcher decision differs for {case}")
        if any(abs(a - b) > 0.0001 for a, b in zip(reference["scores"], rust["scores"])):
            raise SystemExit(f"Template matcher score differs for {case}")
        print(f"{case}: {reference['median_ms']:.3f} ms OpenCV, {rust['median_ms']:.3f} ms Rust")


if __name__ == "__main__":
    main()

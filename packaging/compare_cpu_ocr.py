"""Compare the reference and native CPU OCR backends on the same inputs."""

import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
CASES = ("vietnamese", "march_queue", "stockpiles", "account_dialog", "healing",
         "quick_purchase", "line_amount", "line_coordinates", "line_countdown", "line_price")


def scenario(name):
    import cv2
    import numpy as np
    from rok_automation.automation.account_switcher import AccountSwitcher
    from rok_automation.vision.account_label import read_text_detections, read_text_region
    from rok_automation.vision.hospital_healing import _countdown_seconds
    from rok_automation.vision.resource_bar import read_resource_bar
    from rok_automation.vision.screen import ScreenDetector
    from rok_automation.vision import vip_shop

    def fixture(filename):
        path = ROOT / "tests" / "fixtures" / filename
        frame = cv2.imread(str(path))
        if frame is None:
            raise RuntimeError(f"Could not read {path}")
        return frame

    if name == "vietnamese":
        frame = fixture("vietnamese_ocr.png")
        return lambda: read_text_detections(frame, (0, 0, 380, 136), upscale=1)
    if name == "march_queue":
        path = ROOT / "tests" / "fixtures" / "full_march_queue.png"
        detector = ScreenDetector()

        def queue():
            result = detector.detect(path, read_account=False, resource_details=frozenset())
            return {"state": result.state.name, "count": result.armies_out, "bounds": result.bounds}

        return queue
    if name == "stockpiles":
        frame = fixture("forge_bone_stacked.png")
        return lambda: {resource.value: value for resource, value in read_resource_bar(frame).items()}
    if name == "account_dialog":
        frame = np.zeros((720, 1280, 3), np.uint8)
        frame[165:555, 329:950] = fixture("unknown_menu_confirmation.png")
        return lambda: AccountSwitcher._find_dialog_confirmation(frame)
    if name == "healing":
        frame = fixture("troop_healing_active_dialog.png")

        def healing():
            rows = read_text_detections(frame, (410, 360, 320, 135), upscale=1)
            return {"seconds": [_countdown_seconds(text) for text, _, _ in rows
                                if _countdown_seconds(text) is not None], "rows": rows}

        return healing
    if name == "quick_purchase":
        frame = np.full((720, 1280, 3), 95, np.uint8)
        for filename, x, y in (("header.png", 521, 27), ("close.png", 1124, 21)):
            template = cv2.imread(str(vip_shop._TEMPLATES / filename))
            height, width = template.shape[:2]
            frame[y:y + height, x:x + width] = template
        frame[349:504, 256:753] = fixture("vip_shop_quick_buy.png")

        def purchase():
            shop = vip_shop.find_shop(frame)
            offer = vip_shop.find_offer(frame, shop)
            return {"confirm": vip_shop.read_quick_buy(frame, shop, offer),
                    "rejected": vip_shop.purchase_rejected(frame)}

        return purchase
    if name == "line_price":
        frame = fixture("vip_shop_quick_buy.png")
        return lambda: read_text_region(frame, (347, 96, 101, 38), detect_text=False)
    text = {"line_amount": "17.7M", "line_coordinates": "X:123 Y:456",
            "line_countdown": "00:20:13"}[name]
    frame = np.full((70, 340, 3), 255, np.uint8)
    cv2.putText(frame, text, (9, 47), cv2.FONT_HERSHEY_SIMPLEX, 1.25, (0, 0, 0), 2)
    return lambda: read_text_region(frame, (0, 0, 340, 70), detect_text=False)


def run_case(name, samples):
    action = scenario(name)
    start = perf_counter()
    result = action()
    cold_ms = (perf_counter() - start) * 1000
    warm_ms = []
    for _ in range(samples):
        start = perf_counter()
        repeat = action()
        warm_ms.append((perf_counter() - start) * 1000)
        if repeat != result:
            raise RuntimeError(f"{name} changed during the benchmark")
    return {"result": result, "cold_ms": cold_ms, "median_ms": statistics.median(warm_ms),
            "slowest_ms": max(warm_ms)}


def same_decision(case, reference, native):
    if case == "account_dialog":
        return (reference is not None and native is not None
                and all(abs(a - b) <= 3 for a, b in zip(reference, native)))
    if case == "healing":
        return reference["seconds"] == native["seconds"] == [1213]
    if case == "vietnamese":
        return ([row[0] for row in reference] == [row[0] for row in native]
                and any(row[0] == "Tài nguyên" for row in native))
    return reference == native


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True, help="Directory containing the unpacked wheel")
    parser.add_argument("--assets", type=Path, required=True, help="Directory containing manifest.json")
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--case", choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be at least one")
    sys.path.insert(0, str(ROOT))
    if args.case:
        print(json.dumps(run_case(args.case, args.samples), ensure_ascii=True))
        return
    env = dict(os.environ, ROK_CUDA_OCR="0", ROK_DIRECTML_OCR="0", ROK_OCR_BACKEND="rapidocr",
               ROK_TEMPLATE_MATCHER="opencv")
    env.pop("ROK_VISION_ASSETS", None)
    native = dict(env, ROK_OCR_BACKEND="rust", ROK_VISION_ASSETS=str(args.assets.resolve()),
                  PYTHONPATH=str(args.wheel.resolve()))
    report = {}
    for case in CASES:
        command = [sys.executable, __file__, "--wheel", str(args.wheel), "--assets", str(args.assets),
                   "--samples", str(args.samples), "--case", case]
        report[case] = {backend: json.loads(subprocess.check_output(command, env=settings, text=True))
                        for backend, settings in (("rapidocr", env), ("rust", native))}
    print(json.dumps(report, indent=2, ensure_ascii=True))
    for case, results in report.items():
        if not same_decision(case, results["rapidocr"]["result"], results["rust"]["result"]):
            raise SystemExit(f"OCR parity failed for {case}")


if __name__ == "__main__":
    main()

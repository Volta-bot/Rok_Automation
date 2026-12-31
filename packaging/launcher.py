"""Shared entry point for the windowed launcher and console worker."""

import sys
from pathlib import Path


def main() -> int:
    from rok_automation.runtime import data_root

    root = data_root()
    root.mkdir(parents=True, exist_ok=True)
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8", errors="replace", write_through=True, line_buffering=True)

    if sys.argv[1:] == ["--vision-package-self-test"]:
        import json
        from rok_automation.vision.native_bundle import probe_packaged_vision

        if not getattr(sys, "frozen", False):
            raise RuntimeError("Run the native vision package self-test from the extracted portable worker")
        print(json.dumps(probe_packaged_vision(Path(sys._MEIPASS))))
        return 0

    if sys.argv[1:] == ["--self-test"]:
        import json
        import importlib.util
        import tkinter as tk
        from _rok_vision._rok_vision import ColorFrameMatcher, match_template, viewport_card_shifts
        from rok_automation.automation.session_summary import SessionSummary, worker_summary_path
        from rok_automation.settings import farming_restart_threshold
        from rok_automation.vision.account_label import _get_ocr_engine, read_text_detections, run_ocr
        from rok_automation.vision.screen import _PROJECT_ROOT
        from rok_automation.vision.screen_pixels import native_screen_pixels
        from rok_automation.vision.image_pixels import decode_image, diagnostic_png, native_capture_pixels, read_image, to_grayscale
        from rok_automation.ui.app import ROKAutomationApp

        if not getattr(sys, "frozen", False):
            raise RuntimeError("Run the self-test from the extracted portable worker")
        for dependency in ("rapidocr", "onnxruntime"):
            if importlib.util.find_spec(dependency) is not None:
                raise RuntimeError(f"Unexpected Python OCR dependency in the portable worker: {dependency}")
        engine = _get_ocr_engine()
        if getattr(engine, "backend", None) != "rust-cpu":
            raise RuntimeError("The portable worker requires the Rust CPU OCR backend")
        fixture = _PROJECT_ROOT / "vision_assets" / "vietnamese_ocr.png"
        frame = read_image(fixture)
        if frame is None:
            raise RuntimeError(f"Missing or unreadable OCR self-test fixture {fixture}")
        height, width = frame.shape[:2]
        rows = read_text_detections(frame, (0, 0, width, height), upscale=1.0)
        expected = "Tài nguyên"
        lines = [text for text, _, _ in rows]
        single = run_ocr(frame[7:62, 20:250], detect_text=False)
        if expected not in lines or single.txts != (expected,):
            raise RuntimeError(f"OCR self-test expected {expected!r}, got full {lines!r} and line {single.txts!r}")
        gray = to_grayscale(frame)
        score, location = match_template(gray, gray[16:51, 27:165])
        if score < 0.999 or location != (27, 16):
            raise RuntimeError(f"Rust template matcher self-test returned {score:.4f} at {location}")
        pixels = native_screen_pixels()
        if pixels is None or not any(pixels.close_edges(gray[:20, ::2])):
            raise RuntimeError("Rust screen pixel operations self-test failed")
        color_score, color_location = ColorFrameMatcher(frame).strongest_match(frame[16:51, 27:165])
        if color_score < 0.999 or color_location != (27, 16) or viewport_card_shifts([("card", 20)], [("card", 15)], 720) != [(0, 5)]:
            raise RuntimeError("Rust feature pixel operations self-test failed")
        capture = native_capture_pixels()
        diagnostic = decode_image(diagnostic_png(240, 100, ["Capture unavailable"]))
        if capture is None or diagnostic is None or diagnostic.shape != (100, 240, 3) or diagnostic.max() <= diagnostic.min():
            raise RuntimeError("Rust capture diagnostics self-test failed")
        templates = list((_PROJECT_ROOT / "templates").rglob("*.png"))
        if not templates or any(read_image(path, grayscale=True) is None for path in templates):
            raise RuntimeError("Missing or unreadable templates")
        window = tk.Tk()
        window.withdraw()
        app = ROKAutomationApp(window)
        window.update_idletasks()
        from rok_automation.runtime import worker_command
        process = app._spawn_process([*worker_command(), "--help"])
        output, _ = process.communicate(timeout=30)
        if process.returncode != 0 or "--farm" not in output:
            raise RuntimeError("GUI could not launch its bundled worker")
        summary = SessionSummary.load(worker_summary_path())
        profile = {
            "restart_threshold": farming_restart_threshold(),
            "last_run_marches": len(summary.dashboard_last_targets),
        }
        window.destroy()
        print(json.dumps({"ok": True, "templates": len(templates), "ocr": lines,
                          "backend": engine.backend, "cpu_onnxruntime": engine.runtime_version,
                          "template_matcher": "rust", "screen_pixels": "rust", "feature_pixels": "available",
                          "capture_pixels": "rust", "profile": profile}))
        return 0

    if not sys.argv[1:] and Path(sys.executable).stem.lower() != "rokauto-worker":
        sys.argv.append("--gui")
    from rok_automation.__main__ import main as run
    return run()


if __name__ == "__main__":
    raise SystemExit(main())

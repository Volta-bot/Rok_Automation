# Proposal

## Why

ROKauto can move image recognition into Rust in stages while preserving the Vietnamese workflows users rely on. The first milestone is CPU-only Rust OCR using the existing models, delivered in the same offline Windows x64 portable ZIP.

## What Changes

- Prove the portable build early. Bundle the compiled Rust extension, CPU inference dependencies, OCR models and dictionary, and recognition templates. Keep the windowed launcher, companion worker, ZIP, and checksum.
- Replace RapidOCR with a CPU-only Rust OCR backend behind the existing Python recognition interfaces. Use the same PP-OCR model files and dictionary for the first comparison, including line-only reads and full detection with text boxes.
- Port the shared template matcher, then screen guards and feature detectors. Promote each Rust path after checking recognition decisions, click bounds, and elapsed time against the current implementation.
- Move capture-side pixel processing and diagnostic image encoding after the detector ports. Python continues to orchestrate MuMu, ADB, automation, CLI commands, and the desktop app.
- Build the release on Windows x64 and smoke-test the extracted ZIP offline without relying on an installed Python interpreter, Rust toolchain, model cache, or GPU runtime.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- **`screen-recognition`** gains a CPU-only OCR path with explicit support for full-frame text boxes and recognition of pre-cropped lines.
- **`portable-release`** requires self-contained Rust OCR assets and inference dependencies and verifies that the extracted worker uses that CPU backend offline.

## Impact

The staged work touches `rok_automation/vision/`, image helpers in `rok_automation/game/` and `rok_automation/automation/`, Python and Rust build configuration, PyInstaller packaging, and recognition fixtures. The existing CPU implementation provides the comparison baseline. GPU acceleration, a replacement for native ONNX Runtime, and the frontend rebuild are deferred.

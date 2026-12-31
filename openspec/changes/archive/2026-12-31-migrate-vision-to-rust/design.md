# Design

## Context

The first delivery is CPU-only Rust OCR in the existing Windows x64 portable ZIP. `account_label.py` owns the current OCR engine and shared text readers. VIP shop also consumes the raw OCR result for pre-cropped lines. `screen.py` applies screen rules around a shared OpenCV matcher. The portable build currently collects RapidOCR assets in one PyInstaller bundle shared by the windowed launcher and companion worker.

The earlier fixture measurements put template matching at about 40% of broad-scan wall time. Several focused scans took about 1–7 ms, while the march-queue case took about 194 ms on warmed-up CPU OCR. These are local fixture measurements. The implementation will measure the current CPU baseline again with pinned inputs before comparing backends.

## Goals / Non-Goals

**Goals**

- Compile and bundle the Rust extension on the Windows build machine. The extracted worker loads its CPU inference library and model assets from the bundle.
- Preserve Python callers' results and error handling, including screenshot coordinates, uncertainty, and retries. Change one vision path at a time so its output and timing can be compared.
- Prove the ZIP with OCR and the launcher before expanding the detector rewrite.

**Deferred work**

- GPU OCR and template matching, a replacement for native ONNX Runtime, and the frontend rebuild.
- A separate installer, a single-file executable, and moving user data inside the extracted folder.

## Decisions

### Package one native extension and reuse the existing entry points

Create a PyO3 extension under `native/vision/` and build a Windows x64 wheel with maturin for the Python interpreter used by PyInstaller. Keep the Python bridge under `rok_automation/vision/` and keep MuMu, ADB input, retry schedules, screen state, farming, and Tkinter orchestration in Python. An external OCR executable would introduce another process and an image-transfer protocol. The extension can receive a frame view and return ordinary Python values in the existing worker process.

Use `packaging/build_portable.py`, `packaging/ROKauto.spec`, and `packaging/launcher.py` for assembly and verification. Include the `.pyd`, its CPU inference library if dynamically linked, the exact models and dictionary, license notices, templates, and the current runtime files. Resolve assets from the bundle or an explicit source-development location. The portable worker uses the CPU Rust path and reports an actionable error if a required asset is missing. Source comparisons can still select the existing CPU backend explicitly.

### Replace the OCR pipeline before changing the models

Start with `oar-ocr` backed by native CPU ONNX Runtime. Use the existing PP-OCRv6 small detector and recognizer, line-orientation model, and matching character dictionary. Record the exact model versions and redistribution notices when preparing bundle inputs. Map preprocessing and decoding against the current RapidOCR output, including crop scaling, orientation, recognition confidence, and result order. Disable model auto-download in the packaged path.

Supply two Rust entry points or two explicit modes. Full recognition returns text, confidence, and text quadrilaterals that the adapter maps to the Python caller's full-frame bounds. Recognition-only takes a pre-cropped line and bypasses detection and orientation. Keep `read_text_region`, `read_text_detections`, and `read_account_label` stable for callers. Normalize engine-specific output at the bridge, including the direct VIP shop line reader. Distinguish empty text from a missing model or an inference failure. Initialize the model sessions once per worker, then tune threading only if the CPU benchmarks justify it.

Using the same model files isolates backend differences. Retraining or changing model families would make failures harder to attribute. Direct Rust bindings to native ONNX Runtime remain a narrower implementation option if the high-level library cannot load the pinned models or reproduce the recognition-only path.

### Port pixel operations behind the Python detector

Start at `ScreenDetector._match_at_scale` with normalized mean-centered template correlation equivalent to `TM_CCOEFF_NORMED`. Preserve scale rounding, interpolation, search order, tie behavior, and the existing `UNKNOWN` decision rules. Keep resize in the reference path until matching is verified. `imageproc`'s normalized cross-correlation uses a different score formula, so replacing the scorer with it would require revalidating decision thresholds. Use the alliance marker's existing `TM_CCORR_NORMED` mode where that detector calls for it.

Pass validated grayscale or BGR frame views with dimensions and row strides. Borrow data when the caller keeps it stable and copy only the necessary crop when the layout or lifetime requires it. Keep reusable templates and per-frame conversions close to the matching code. Return scores, locations, and compact evidence instead of copying full score maps across the Python boundary when callers only need the winning result.

Move search-slider, signature, color-mask, edge, contour, and geometry work in feature-sized groups. Keep thresholds, template lookups, expected-state ordering, cache invalidation, and click sequencing in the existing Python callers. Later the same bridge can handle decode, normalization, frame comparison, and diagnostic encoding while retaining Python capture and ADB recovery.

### Compare behavior and performance before each cutover

Reuse the existing fixtures, synthetic images, and scrubbed local MuMu screenshots. Compare state, bounds, score, confidence, and accepted/rejected decisions. Require exact interpreted values for resource amounts, coordinates, account selections, and prices in accepted cases. Include near-threshold positives, negatives, moved controls, empty crops, and strided views. Record any score differences and verify the resulting decisions and actions.

Measure cold initialization and warmed median and slow-case latency for OCR-only work, focused detection, and broad detection. Include the Python–Rust transfer time and report physical RAM separately from private committed memory. Run a live MuMu check for the affected workflow before using its Rust detector by default. A detector that regresses keeps its reference path while its benchmark or parity issue is resolved.

## Risks / Trade-offs

- Model or dictionary mismatch → Pin the existing model set and check text, Vietnamese diacritics, box placement, and parsed values together.
- Changed matching scores or color rounding → Compare at decision boundaries and verify the clicked control, especially for confirmations, account selection, and purchases.
- Startup cost or CPU contention with MuMu → Reuse sessions, benchmark with normal MuMu load, and include cold startup in the report. The OCR milestone preserves accuracy and functionality with CPU timing checked against the CPU reference.
- Missing DLL or accidental reliance on local files → Smoke-test an extracted ZIP in an isolated Windows x64 environment with empty profile/cache directories and network blocked at the environment level. A Python socket patch alone would not cover Rust networking.
- Dependency removal affects other callers → Remove RapidOCR and the Python `onnxruntime` dependency after the replacement passes. Audit NumPy and OpenCV imports separately because capture, diagnostics, and Tkinter assets have their own dependencies.

## Migration Plan

1. Capture the current CPU baseline and assemble a candidate ZIP containing the extension and OCR assets.
2. Compare CPU OCR with RapidOCR, switch the OCR entry points after parity, and verify the extracted ZIP. Remove superseded OCR dependencies when the supported entry points have migrated. This is the first deliverable and can be verified with the existing detector.
3. Port the shared matcher, then the screen guards and feature detectors. Verify and promote them in small groups.
4. Move capture-side pixel operations, image caching, and diagnostic encoding. Recheck fallback and screenshot paths.
5. Audit remaining vision dependencies and verify the final ZIP on a clean Windows x64 profile. Keep the previous known-good bundle available for rollback. Both bundles use the existing `%LOCALAPPDATA%/ROKauto` state layout.

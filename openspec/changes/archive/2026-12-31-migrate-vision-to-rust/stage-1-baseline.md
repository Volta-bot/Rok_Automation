# Stage 1 Windows x64 baseline

## Portable build

Built on Windows x64 with `.venv-build\Scripts\python.exe packaging\build_portable.py` before any native changes.

- `ROKauto-windows-x64.zip` was 133,342,772 bytes (127.2 MiB) and contained 1,279 files. Its SHA-256 was `1cab267ecb3a141b63c7cee974faf30d750e408d768bb06399d57fba27e82e00`.
- The `ROKauto/` archive root contained `ROKauto.exe`, `ROKauto-worker.exe`, `README.txt`, `build-environment.txt`, and the shared `_internal/` runtime with `python311.dll`, 113 template PNGs under `templates/`, UI assets under `rok_automation/ui/assets/`, and Tcl/Tk data.
- The version report included ROKauto 0.1.0, PyInstaller 6.22.3 and hooks 2026.10, RapidOCR 3.9.2, ONNX Runtime 1.30.0, NumPy 1.26.4, and OpenCV 4.11.0.86. The full package list is in the ZIP's `build-environment.txt`.
- The worker loaded three models from `_internal/rapidocr/models/`. The CPU ONNX Runtime DLLs were under `_internal/onnxruntime/capi/`. Portable user data resolves to `%LOCALAPPDATA%\ROKauto`. State defaults to its `state/` subfolder unless `ROK_STATE_DIR` is set. The builder used `build/smoke-user` and `build/smoke-state` for the test.
- The worker self-test returned `{"ok": true, "templates": 113, "ocr": ["123456"]}` after OCR, template reads, Tk initialization, and launching the worker's CLI help. The separate worker `--help` command also exited successfully.

## CPU vision comparison

Run the reference twice with the same CPU dependencies and machine settings.

```powershell
.\.venv-build\Scripts\python.exe packaging\benchmark_vision.py --output build/vision-stage1/baseline-cpu.json
.\.venv-build\Scripts\python.exe packaging\benchmark_vision.py --output build/vision-stage1/baseline-cpu-repeat.json --compare-with build/vision-stage1/baseline-cpu.json
```

Both runs used CPython 3.11.8 on Windows x64, OpenCV with 12 threads, and ONNX Runtime's `CPUExecutionProvider` for the detector, orientation classifier, and recognizer. The second run matched the first run's input and template hashes, settings, and recognition evidence. Each case runs in a separate process. The first timed call includes lazy initialization, and the median and nearest-rank p95 use 12 following calls. The two focused cases seed the dispatch position from the fixture before measuring the first fast scan, as the application does when polling a transition. Memory columns show process working set and private committed bytes converted to MiB after the warm calls.

| Case | Cold ms | Median ms | p95 ms | Repeat median ms | Working set MiB | Private commit MiB | Reference evidence |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `line_amount` | 1279.00 | 13.47 | 20.28 | 11.87 | 136.9 | 463.9 | Clipped grayscale crop read `17.7M` as 17,700,000 |
| `line_vip_price` | 974.97 | 10.48 | 17.19 | 10.66 | 137.1 | 463.7 | `20.000` parsed as 20,000 |
| `line_outside` | 0.01 | 0.00 | 0.01 | 0.00 | 62.8 | 396.5 | Empty recognition result |
| `full_queue` | 1391.97 | 341.26 | 446.83 | 330.25 | 138.6 | 465.3 | `Hàng đi 5/5` at `(1162, 5, 110, 30)`, confidence 0.95011, count 5 |
| `full_healing` | 1451.33 | 288.53 | 343.07 | 276.99 | 140.3 | 466.7 | `00:20:13` at `(571, 386, 62, 15)`, confidence 0.99995 |
| `focused_dispatch` | 73.95 | 83.85 | 94.37 | 79.50 | 73.2 | 405.1 | `TROOP_COMPOSITION`, `(829, 541, 249, 81)` |
| `focused_moved` | 15.83 | 2.57 | 2.86 | 2.49 | 78.7 | 410.4 | `UNKNOWN` with no click bounds after moving the control 100 pixels |
| `broad_city` | 2452.41 | 916.49 | 1137.56 | 934.73 | 150.0 | 475.6 | `CITY`, `(34, 518, 51, 44)` |
| `broad_search` | 2130.16 | 729.90 | 807.17 | 762.39 | 146.2 | 472.5 | `RESOURCE_SEARCH`, `(172, 430, 200, 94)` |
| `broad_queue` | 1423.79 | 387.00 | 462.17 | 328.53 | 143.4 | 469.5 | `MARCH_QUEUE_FULL`, count 5, no click bounds |
| `broad_blank` | 2274.84 | 869.08 | 922.07 | 840.99 | 145.4 | 471.6 | `UNKNOWN` with no click bounds |

The measurements use the existing Vietnamese fixtures and synthetic frames. The queue label and healing text include RapidOCR's observed spelling and confidence so later comparisons can distinguish OCR changes from differences in interpreted values.

## Native packaging candidate

- Maturin 1.10.2 and Rust 1.90.0 built the `cp311-cp311-win_amd64` wheel. It imported in an isolated process using the same interpreter that supplied `python311.dll` to PyInstaller.
- The 167,714,846-byte candidate ZIP has SHA-256 `ed7753c47f679a97a49ead37c28865f03e26ac737a5b39cb1121901188dd19a2`. It contains the extension, the pinned PP-OCRv6 small detector and recognizer, the current line classifier, the recognizer's verbatim 18,708-entry character dictionary, the two CPU ONNX Runtime DLLs, and their notices. The ZIP checksum and each pinned file hash matched.
- From a fresh extraction, with an outside working directory, empty profile and cache paths, and a system-only `PATH`, the worker loaded extension 0.1.0 and CPU ONNX Runtime 1.30.0 and opened the eight pinned files. The existing OCR, template, Tk, and CLI help checks also passed.
- A build with a simulated missing detector file failed before PyInstaller. The extracted worker returned exit code 1 when either the dictionary or its native runtime DLL was withheld.
- The candidate places the native assets alongside the current RapidOCR backend. The Rust package self-test exercises loading and file access. Rust OCR inference is Stage 2.

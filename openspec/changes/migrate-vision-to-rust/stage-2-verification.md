# Stage 2 verification

## CPU OCR parity

The PyO3 extension loads the three Stage 1 models through native ONNX Runtime 1.30.0. It uses `oar-ocr` for detection geometry and crop rectification. Detection and line orientation initialize lazily on the first full OCR request. The recognition-only test passed with both files unavailable and failed when the same engine attempted full OCR.

Run the comparison with the wheel unpacked into a directory and the Stage 1 asset manifest in `build/vision-assets`.

```powershell
.\.venv-build\Scripts\python.exe packaging\compare_cpu_ocr.py --wheel build/vision-stage2/wheel --assets build/vision-assets
```

Each case uses a fresh CPython 3.11 process per backend and reports the first call, median, and slowest of eight warm calls. Both engines used the same CPU models. The reference used RapidOCR 3.9.2. Rust used four intra-op threads per ONNX Runtime session. The source workflow suite passed 217 tests against the native assets and wheel in an isolated checkout, including account rotation, Gmail, stockpiles, march queue, gathering, healing, VIP purchases, rewards, and the legacy backend mocks.

| Case | Cold ms, reference / Rust | Median ms, reference / Rust | Slowest ms, reference / Rust |
| --- | ---: | ---: | ---: |
| Vietnamese two-line crop | 1305.61 / 531.50 | 226.92 / 208.71 | 275.50 / 261.98 |
| Full march queue | 1387.45 / 677.43 | 268.03 / 213.32 | 325.10 / 267.47 |
| Top-bar stockpiles | 2050.64 / 1000.69 | 826.48 / 715.84 | 913.09 / 765.01 |
| Account confirmation | 1639.11 / 474.95 | 186.25 / 183.89 | 198.72 / 217.20 |
| Healing dialog | 1232.29 / 500.03 | 208.92 / 187.87 | 216.31 / 202.10 |
| VIP purchase confirmation | 1417.86 / 635.15 | 335.24 / 325.48 | 358.35 / 338.57 |
| Line stockpile amount | 903.41 / 158.82 | 9.67 / 10.79 | 10.05 / 12.23 |
| Line coordinates | 936.37 / 153.37 | 9.69 / 11.03 | 10.00 / 13.06 |
| Line countdown | 938.28 / 154.39 | 9.48 / 11.82 | 9.91 / 11.99 |
| Line VIP price | 926.55 / 156.38 | 9.39 / 9.08 | 9.75 / 12.16 |

Both backends reported a full march queue with count 5, the same four top-bar amounts, 1,213 seconds for healing, and the VIP purchase quantity 14 with click bounds `(414, 442, 109, 43)`. The account confirmation bounds changed from `(753, 458, 42, 37)` to `(752, 457, 43, 38)` and selected the same `Có` control. Its confidence changed from 0.88720 to 0.90086. The healing countdown confidence stayed at 0.99995, and the other healing rows differed by up to 0.04646. The synthetic `Tài nguyên` row remained at approximately 0.999 confidence. Full OCR also restored row text when the entire synthetic frame was rotated 180 degrees.

## Local portable proof

- Rust 1.95.0 and maturin 1.10.2 built the `cp311-cp311-win_amd64` wheel. The release-format ZIP contains 121,169,157 bytes and has SHA-256 `ed10697ddc2c9e69fda5a1fcd36264092e94274f4be602a3aa746d55c830ab44`.
- A fresh extraction with an outside working directory, isolated profile and cache paths, and a system-only `PATH` passed both worker smoke tests. The worker reported `rust-cpu`, recognized `Tài nguyên` through full OCR and line recognition, checked 113 templates, and launched CLI help from Tk. `ROKauto.exe` also opened its window from the isolated extraction.
- The archive checksum and all pinned OCR file hashes matched. The frozen worker found neither Python `rapidocr` nor Python `onnxruntime`. The extracted worker rejected a missing dictionary, CPU DLL, and recognition model. The builder's extraction gate also rejected a ZIP with its dictionary removed.
- Task 2.6 still requires a clean Windows x64 environment with networking disabled and no installed Python, Rust, GPU inference runtime, or OCR cache. The local Windows host has Python installed and provides no accessible Windows Sandbox or clean VM.

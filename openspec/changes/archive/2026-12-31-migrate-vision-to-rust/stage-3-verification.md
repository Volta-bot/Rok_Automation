# Stage 3 verification

The shared Rust matcher computes normalized mean-centered correlation. It reads the logical pixels of cropped or strided grayscale regions and returns a score and position. Large searches reuse summed-area tables and the frame's frequency transform across scales. Near the strongest peaks, the matcher recomputes correlation with an integer dot product to maintain row-major tie order. Screen detection keeps its OpenCV resize interpolation, scale order, and existing template and position caches. A 16-scan profile measured 152 ms of template resize in 9,590 ms of reference scan time, so this stage does not change the resize or add a resize cache. [OpenCV 4.11 reference implementation](https://github.com/opencv/opencv/blob/4.11.0/modules/imgproc/src/templmatch.cpp)

## Recognition parity

- All 17 repository fixtures with 1280×720 frames matched on state, click bounds, resource level, and march count. The focused test retained `(34, 486, 58, 56)`. When that control moved, the fast scan rejected the stale location and the broad scan recovered `(92, 523, 58, 56)`. The scale-search fixture selected scale `0.65` and location `(34, 56)` with both matchers.
- The final wheel passed 47 tests in an isolated checkout. This included native matching and OCR, screen retries, the search-position cache, exact and moved button positions, farming performance, and march queue recognition.
- A read-only 1280×720 capture from MuMu #0 produced `CITY` and bounds `(34, 516, 51, 44)` with both matchers. Both scores rounded to `0.995341`. The live check used the same frame for both backends and sent no game inputs.

## CPU timing

Each comparison uses a separate process for each case and backend, the same Rust CPU OCR engine, and 12 warm calls after the first call. Scan timings include Python calls, frame transfer, resizing, and the detector's usual checks. The pinned case is primed before its first timed scan. Set `ROK_TEMPLATE_MATCHER=opencv` to select the reference in a source checkout.

```powershell
.\.venv-build\Scripts\python.exe packaging\compare_template_matcher.py --wheel build/vision-stage3/wheel --assets build/vision-assets --output build/vision-stage3/final-comparison.json
```

| Case | First call ms, OpenCV / Rust | Median ms, OpenCV / Rust | Slowest warm ms, OpenCV / Rust |
| --- | ---: | ---: | ---: |
| City | 970.141 / 842.466 | 638.240 / 507.529 | 710.156 / 557.500 |
| Resource search | 862.510 / 686.822 | 529.835 / 394.635 | 595.603 / 512.448 |
| Dispatch | 952.319 / 909.423 | 580.977 / 519.423 | 634.987 / 572.346 |
| Gather | 748.786 / 726.890 | 324.224 / 317.686 | 360.207 / 351.304 |
| Unknown | 867.019 / 582.544 | 570.630 / 278.471 | 639.097 / 295.420 |
| March queue | 485.134 / 509.580 | 195.777 / 200.420 | 203.380 / 228.143 |
| Focused position | 1.073 / 0.056 | 0.082 / 0.030 | 0.249 / 0.061 |
| Moved control recovery | 1.116 / 1.105 | 0.835 / 0.908 | 0.966 / 0.969 |
| Isolated scale search | 14.550 / 15.189 | 3.313 / 3.673 | 3.386 / 4.123 |

The sum of the six broad-case medians fell by 21.9%. The largest score difference across the comparison was 0.00000316. The final City case used 123.11 MiB of physical working set and 450.66 MiB of private commit with OpenCV. Rust used 124.05 MiB of physical working set and 452.43 MiB of private commit.

## Portable proof

The rebuilt Windows x64 archive is 121,607,003 bytes and has SHA-256 `ed17a2bf8fb6b260e61a9d0bf3170ab036ea3fc116f7da307315b6c59f6e496c`. Both worker checks passed from a fresh extraction. The worker matched a known strided grayscale crop at `(27, 16)`, reported `template_matcher` as `rust`, and passed the existing CPU OCR, template, Tk, and worker startup checks.

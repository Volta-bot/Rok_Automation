# Rust vision release verification

## Tests and CPU benchmarks

The full Python suite passed all 754 tests from a clean source extraction with the required local image fixtures. The Rust release tests passed PNG round-trip and truncated-input handling, weighted area resize, and centered landscape crop. The Python suite covered screen recognition, dispatch, account and Gmail rotation, city and alliance features, capture fallback, and OCR.

The OCR comparison passed all 10 fixture groups. These covered Vietnamese text, march queues, stockpiles, account menus, healing, quick-buy confirmation, amounts, coordinates, countdowns, and prices. The matcher comparison passed City, search, dispatch, gather, unknown, and queue decisions, plus focused scans, moved controls, and scale search. Both matcher runs used Rust OCR.

Timings are in milliseconds. Each pair shows the reference followed by Rust. The reference is RapidOCR for OCR rows and OpenCV for matcher rows.

| Check | Cold | Warm median | Slowest warm |
| --- | ---: | ---: | ---: |
| Vietnamese full OCR | 1,133.740 / 457.011 | 205.240 / 202.424 | 219.688 / 209.362 |
| Stockpile OCR | 1,481.219 / 825.813 | 579.282 / 525.119 | 617.751 / 533.686 |
| Quick-buy confirmation OCR | 1,269.912 / 615.940 | 298.979 / 312.987 | 325.290 / 323.454 |
| Coordinate line OCR | 833.689 / 133.723 | 8.490 / 12.832 | 8.777 / 14.064 |
| City broad scan | 1,021.747 / 881.608 | 681.824 / 553.531 | 701.853 / 569.910 |
| Search broad scan | 852.193 / 718.178 | 558.491 / 418.218 | 571.741 / 441.178 |
| Queue broad scan | 480.574 / 528.495 | 203.942 / 204.700 | 220.912 / 219.240 |
| Focused matcher | 0.073 / 0.041 | 0.048 / 0.023 | 0.083 / 0.029 |
| Isolated scale search | 12.263 / 13.395 | 3.411 / 3.928 | 3.636 / 5.508 |

The sum of the six broad-scan medians fell 20.5%. The City benchmark's warm working set was 122.98 MiB with OpenCV and 123.05 MiB with Rust. Its private committed memory was 450.80 MiB with OpenCV and 451.73 MiB with Rust. The focused run used 49.55 and 48.38 MiB of physical memory and 386.96 and 386.29 MiB of private committed memory, respectively. These values cover the benchmark worker process.

The benchmarks used the Stage 6 Windows x64 wheel, which has the same runtime vision code as the candidate. Full local reports are under `build/vision-stage7/` in `ocr-comparison.json` and `template-comparison.json`.

```powershell
python packaging/compare_cpu_ocr.py --wheel build/vision-stage6/wheel --assets build/vision-assets --samples 8
python packaging/compare_template_matcher.py --wheel build/vision-stage6/wheel --assets build/vision-assets --samples 12 --output build/vision-stage7/template-comparison.json
```

## Offline Windows x64 package

`ROKauto-vision-candidate-windows-x64.zip` is 121,742,319 bytes. The independently calculated SHA-256 matched the builder's checksum, `ae8da85fbd5ac530c53018bc606689e78eee320bd879e6c11a7788efd3a0dea4`.

The candidate passed the portable builder smoke test and a separate disposable Windows x64 AppContainer verification. The isolated process had a fresh Windows profile and OCR cache. Host development tool paths were inaccessible, and Windows denied an outbound TCP probe with error 10013. The self-test opened Tk, started the bundled worker CLI, loaded 113 templates, and recognized `Tài nguyên` and `Hàng đi` using Rust CPU OCR with bundled ONNX Runtime 1.30.0. [Microsoft AppContainer documentation](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer)

The first extraction read the default restart threshold of 90 and zero saved marches. After seeding a restart threshold of 63 and one saved march in the isolated Windows profile, a separate extraction reported both saved values. The disposable verification profile was removed. The portable builder now repeats the profile reuse check for each build.

## Live MuMu verification

Both MuMu instances reported five active marches and zero free slots. The worker read the live City and World Map, used Vietnamese resource OCR, selected the lowest stockpile, and completed with zero new marches. Both backends agreed on the City and World Map targets from the same frames. The user later confirmed the Rust vision migration works and asked to close task 7.3 before archiving. The tested ZIP is retained as a release candidate.

The Stage 6 portable ZIP and the Stage 7 candidate both classified a live MuMu frame as City, exited successfully, and wrote a screenshot. MuMu #0 was closed after testing. MuMu #1 was already running when verification started.

### Stage 5 feature promotion gate

The current release uses Rust for the cached-button pixel check. The remaining Stage 5 detectors retain their reference defaults. Fresh MuMu frames extended the comparisons recorded in [Stage 5 verification](stage-5-verification.md).

| Workflow | Fresh live result |
| --- | --- |
| Cached button and gathering | City and World Map targets matched in the worker. The earlier live Food search matched the resource card and Gather target. The Stage 5 map-change samples favored the reference path. |
| Alliance | Both paths recovered the shield after the menu settled and clicked the same territory and resource-center targets in order. Both detected a ready claim, read one resource center, and rejected the construction marker and resource-card controls on that frame. The claim was left untouched. Positive construction and troop-preset cases have fixture coverage. |
| Account and Lilith | Both paths agreed on the governor and settings navigation order. Their Settings account bounds differed by one pixel per side and produced the same tap at `(538, 372)`. The user center switch link, user center close button, switch dialog close button, and login target matched. The dialog was closed without a login or account change. |
| Hospital and MuMu ads | Both paths returned no target on the live City frame. The hospital bubble and ad close button each have positive fixture coverage. |
| VIP shop | Both paths found the City building at `(701, 173, 88, 81)`, recovered the entry at `(710, 258, 68, 74)` on a later frame, and agreed on the catalog header and close target. After two scrolls, both found the same chest title at `(633, 542, 163, 40)` with no verified price, and the catalog was closed. |

The cached-button pixel check passed the promotion gate. The remaining gathering checks retain OpenCV based on the measured map-change cost. The alliance, account, VIP, hospital, and ad detectors retain OpenCV because the live checks covered navigation or only part of the action path. The gate review is complete for the candidate. Positive healing, ad dismissal, purchase confirmation, preset dispatch, and account change rely on fixture evidence for this build.

# Tasks

The first deliverable is the existing Windows x64 portable ZIP with offline CPU-only Rust OCR. Complete stages 1 and 2 before switching any template matcher. The CPU detector and OCR comparisons use the existing portable CPU behavior as the reference.

## 1. Establish the baseline and prove Windows x64 packaging

- [ ] 1.1 Run the current Windows x64 portable build and its worker self-test. Record the archive layout, version report, ZIP size, bundled executables, data paths, and self-test result as the packaging baseline.
- [ ] 1.2 Build a repeatable CPU comparison using the existing PNG fixtures, synthetic edge cases, and scrubbed Vietnamese screenshots as needed. Record expected state, click bounds, parsed OCR values, and baseline cold, median, and slow-case timings for line OCR, full OCR, focused scans, and broad scans. Record physical RAM and private committed memory separately. Verify repeated runs use the same inputs and settings.
- [ ] 1.3 Set up `native/vision/` as a CPU-only PyO3 extension and add the Windows x64 maturin build step. Verify the resulting wheel imports using the same Python ABI that PyInstaller bundles.
- [ ] 1.4 Prepare the current PP-OCRv6 detection and recognition files, line-orientation model, exact character dictionary, required CPU inference library, and notices. Pin the bundle inputs and verify the build fails clearly if a file cannot be resolved.
- [ ] 1.5 Extend `packaging/ROKauto.spec` and `packaging/build_portable.py` to collect the extension, CPU library when needed, assets, and their version information. Build a candidate archive and verify that the extracted worker loads the extension and opens the packaged assets without the development working directory or model cache.

## 2. Ship CPU-only Rust OCR in the portable ZIP

- [ ] 2.1 Implement full OCR in the Rust extension with the pinned model set and reusable CPU sessions. Port image normalization, text-region detection and rectification, orientation, and recognition as required by the selected library. Verify Vietnamese text, row order, confidence, and bounds against annotated crops and the RapidOCR baseline.
- [ ] 2.2 Implement recognition-only for a pre-cropped line. Verify resource amounts, coordinate strings, countdowns, and VIP prices against the CPU baseline and confirm the detector and orientation stages are bypassed.
- [ ] 2.3 Connect `account_label.py` and the direct VIP shop OCR caller to the Rust bridge. Preserve full-frame bounds after clipping and resizing, empty-result handling, OCR timing labels, and useful errors for missing assets. Run the OCR backend, resource bar, account rotation, Gmail switching, march queue, gathering, healing, VIP shop, and daily reward tests with the corresponding Rust paths exercised.
- [ ] 2.4 Run a side-by-side CPU comparison for the march queue, top-bar amounts, account dialogs, healing, and purchase confirmation. Verify matching interpreted values and click decisions on the regression inputs. Record any confidence differences and cold and warm timing changes before promoting the backend.
- [ ] 2.5 Make the portable worker select the CPU-only Rust backend and resolve OCR files from the extracted bundle with auto-download disabled. Make `ROKauto-worker.exe --self-test` verify the backend identity and a known Vietnamese OCR result, then retain the template-read, Tk, worker-launch, and CLI-help checks. Verify the build rejects a candidate with a missing OCR dependency.
- [ ] 2.6 Verify the first milestone by unpacking the ZIP on a clean Windows x64 environment with networking blocked, empty OCR caches, and no installed Python, Rust toolchain, or GPU inference runtime. Launch the GUI, run the packaged worker self-test, and confirm the ZIP and checksum match the current release format. Update the portable build instructions and validate the documented build and extract-and-run steps.
- [ ] 2.7 Remove RapidOCR collection hooks and the Python `onnxruntime` runtime dependency when no supported entry point uses them. If RapidOCR is still used for source comparisons, keep it in the explicit development comparison environment. Verify the released worker imports neither Python package and rerun the offline self-test.

## 3. Port the main template matcher

- [ ] 3.1 Implement normalized mean-centered template matching with a stride-aware grayscale frame view and return the winning score and location. Verify OpenCV parity for contiguous and cropped views, small and exact-size images, oversized templates, uniform images, ties, and scores near existing thresholds.
- [ ] 3.2 Route `ScreenDetector._match_at_scale` through the Rust path with the existing resize behavior first. Compare selected scale, location, and decision for the current fixtures and moved-control cases. Run the screen-retry, search-position-cache, button-position, and farming-performance tests.
- [ ] 3.3 Profile scale search with the Python–Rust transfer included. Port or cache resize work only where measurements support it. Verify a faster broad-scan path, preserved focused-scan latency and decisions, and template cache behavior before enabling it by default. Smoke-test the portable extension after the matcher changes.

## 4. Port the remaining main-screen pixel operations

- [ ] 4.1 Migrate loading logos, march-queue signatures, and cyan-button text matching in `screen.py`. Verify loading precedence, queue and dispatch detection, and `UNKNOWN` behavior on ambiguous and negative cases.
- [ ] 4.2 Port search-slider component detection, VIP reward color masks, confirmation-dialog masks, and close-control edge images. Run the search, VIP, mailbox, scout popup, and unknown-menu tests. Verify level, bounds, positive and negative cases, and equivalent click decisions.
- [ ] 4.3 Verify broad, targeted, and fast-only scans together on local MuMu using Vietnamese text and normalized 1280×720 landscape captures. Confirm delayed-menu rescans, stale-position fallback, and dispatch confirmation from fresh frames.

## 5. Port feature detectors by workflow

- [ ] 5.1 Move button-cache pixel comparison, reserve markers, node matching after a pan, bonus-slot detection, map-change comparison, and green-route masks, morphology, components, and line geometry. Verify cached position recovery, expected node coordinates, reserve decisions, and route evidence. Run `test_button_positions`, `test_gathering_estimate`, and the dispatch tests.
- [ ] 5.2 Port hospital button matching, red and white masks, VIP shop layout and offer matching, blue-tier detection, and MuMu ad-close recognition. Run healing, VIP, city-task, event-pumpkin, mailbox, ads, and launch tests. Verify that an unconfirmed action never produces a new click during parity checks.
- [ ] 5.3 Port alliance construction marker matching, alliance-menu controls, preset icons, and claim-ready color checks in both vision and automation modules. Verify `TM_CCORR_NORMED` decisions, construction state, and dispatch or claim control bounds with alliance and alliance-help tests.
- [ ] 5.4 Port account-list viewport comparison, headers, selected-character and confirmation controls, and the Gmail/Lilith color, contour, and close-button locators. Verify the expected account and confirmation bounds with account-login recovery, account scan, Gmail switching, and independent-rotation tests.
- [ ] 5.5 Run affected workflows against fresh MuMu frames with the selected backends. Compare recovery paths and the order of click targets against the reference and record which paths passed the promotion gate.

## 6. Port capture-side pixel work and diagnostics

- [ ] 6.1 Move screenshot and template PNG decoding, shared grayscale conversion, and PNG writing behind the Rust bridge. Verify cache lifetime, bounded file-frame retention, memory-only captures, and screenshot export with the memory-capture and screen tests.
- [ ] 6.2 Port MuMu frame conversion and vertical flip, ADB PNG decoding, landscape crop and resize, and native-versus-ADB display comparison. Preserve buffer ownership and fallback behavior. Run capture-normalization, ADB, and native capture regression checks against matching and mismatched displays.
- [ ] 6.3 Port diagnostic screenshot encoding and placeholder frames, then update remaining vision-level exception and type boundaries. Audit direct NumPy and OpenCV imports across vision, game, automation, and the launcher. Only remove dependencies whose required callers have migrated. Verify error images, launch diagnostics, and error recovery with the existing tests.

## 7. Verify the final release

- [ ] 7.1 Run Rust tests, `python -m unittest discover -s tests`, and the CPU parity benchmarks on the final build. Record the passed fixture groups, timing changes, memory figures, and Windows x64 artifact size.
- [ ] 7.2 Build with `python packaging/build_portable.py`, verify the SHA-256 checksum, and launch and smoke-test a freshly extracted ZIP on Windows x64 with no development tools or OCR cache and with network access blocked. Confirm the bundled worker uses CPU Rust OCR and a fresh extraction can reuse settings and progress from the same Windows profile.
- [ ] 7.3 Run a normal live MuMu cycle covering capture, screen detection, OCR, at least one dispatch, and worker completion. Check relevant recovery paths and compare the final portable build with the previous known-good ZIP before making the new bundle the default.

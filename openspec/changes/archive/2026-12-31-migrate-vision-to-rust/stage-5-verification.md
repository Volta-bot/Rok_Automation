# Stage 5 verification

Tasks 5.1 through 5.4 have Rust implementations and OpenCV comparison paths. The cached-button check uses Rust by default when the current wheel is available. Other Stage 5 detectors use OpenCV by default while their live checks continue. `ROK_FEATURE_PIXELS=rust` selects the Stage 5 candidates, and `ROK_FEATURE_PIXELS=opencv` selects their reference paths. The Stage 3 template matcher and Stage 4 screen-pixel settings stay independent.

## Regression checks

The same 321 tests passed in the Rust and OpenCV comparisons. This includes 56 gathering, search, cache and dispatch tests, 128 city, VIP, healing, mailbox, ad and launch tests, 55 alliance tests, 66 account and Gmail tests, and 16 primitive tests. Tests cover missed confirmations, stale click positions, absent controls, and bounded retries. The cached-button regression also confirmed that checking a label uses only one scale-search call for an already verified position.

The feature tests compare BGR and grayscale matching, the VIP non-overlapping runner-up, non-centered construction-marker matching, viewport shifts with duplicate names, strided grayscale conversion, external contours with holes, and positive and negative route evidence. The route port follows the existing angle grid, sample order and line-gap behavior. The synthetic comparison also matched 125 contour masks. [OpenCV probabilistic Hough reference](https://github.com/opencv/opencv/blob/4.11.0/modules/imgproc/src/hough.cpp)

## Live MuMu checks

MuMu #0 supplied fresh 1920×1080 landscape frames that the program normalized to 1280×720.

| Workflow | Result | Default |
| --- | --- | --- |
| Cached button | Both paths recovered the World Map search button at `(36, 518, 49, 47)` on a fresh frame. The Rust check was faster in the live sample and passed the moved and absent-control tests. | Rust when the wheel is available |
| Gathering | Both paths agreed on the Food tab, search control, resource coordinates, Gather bounds, reserve-marker decision, and camera-movement decision. The local map-change samples were slower with Rust. The route check agreed on the live map and on synthetic trails. | OpenCV for the remaining gathering checks |
| Hospital and MuMu ads | Both paths rejected City frames without a healing bubble or an ad. Positive controls came from regression fixtures. | OpenCV |
| VIP shop | Both paths found the same building candidate. After opening its City interaction panel, neither path verified a shop entry, so the live catalog and offer checks remain open. | OpenCV |
| Alliance | Both paths missed the shield on the collapsed menu, then identified it at `(907, 653, 38, 40)` on a fresh frame after the menu settled. Construction and preset cases ran on fixtures. | OpenCV for alliance-specific detectors |
| Characters and Gmail | Both paths found the same governor, settings, and character-list targets in order. Both found the same highlighted character and close controls. Gmail/Lilith login and confirmation cases ran on fixtures. | OpenCV for Stage 5 account-specific detectors |

The live checks navigated menus and opened a resource card. Purchase, healing, march, claim, and character-change confirmations were exercised through regression tests. The live resource search selected Food and the emulator returned to City. The later [release verification](stage-7-verification.md#stage-5-feature-promotion-gate) records the completed promotion review.

## Portable package

The verified Windows x64 ZIP is 121,674,025 bytes with SHA-256 `235d72bc55e0f61187e0d4c27b3cbda32818ac68d48e0d05a5218840e11a5704`. The extracted worker loaded CPU OCR, recognized Vietnamese text, verified the Stage 4 operations, matched a BGR crop with Rust, exercised account viewport matching, and started the bundled CLI from the GUI.

# Stage 4 verification

Loading and march signatures use the shared Rust matcher. The normalized march crops bypass identity resizes and reuse the same matcher for both march-list styles. Cyan button labels now use the same correlation path. Signature and label crops still use the existing OpenCV interpolation when they need resizing.

Rust computes the slider's 8-connected HSV components, counts the matching pixels in each sampled VIP and confirmation row, and builds the grayscale edge image for close controls. The caller keeps the existing thresholds and screen order. `ROK_SCREEN_PIXELS=opencv` selects the comparison implementation for these operations. `ROK_TEMPLATE_MATCHER=opencv` selects OpenCV correlation.

## Recognition

- Compared 17 repository frames and six synthetic menu cases at 1280×720. Both paths agreed on screen state, click bounds, interpreted level and march count where present, and whether to click a recovery control. The largest state score difference was `0.00000316`.
- The same 157 tests passed with Rust and OpenCV selected. They covered loading precedence, both march-list icons, queue count, all eight slider levels, VIP and mailbox guards, scout popups, and confirmation and unknown-menu recovery. Two additional dispatch tests exercised the ambiguous label fallback and the alliance gather control.
- Color row counts and slider component geometry matched exactly on the tested strided crops. Close-control magnitude differed by at most one grayscale value at half-step rounding boundaries in the random crop test. The recovery decisions and bounds matched in the fixture comparison.

## MuMu and fresh frames

MuMu #0 ran the Vietnamese game at 1920×1080. The application normalized captures to 1280×720. Both backends agreed on the same captures.

| Screen | Broad and targeted bounds | Fast-only result |
| --- | --- | --- |
| City | `(34, 516, 51, 44)` | `UNKNOWN` |
| World Map | `(36, 518, 49, 47)` | `UNKNOWN` |
| Resource search | `(171, 430, 200, 94)` | `RESOURCE_SEARCH` at the same bounds |

The live check opened and closed the search panel and returned to City. Delayed-menu and dispatch transitions ran through the production polling and recognition code with replayed frames. Both backends recovered a delayed search panel after a fast scan missed it. Both kept waiting through two frames with a visible march button and accepted the next frame once it showed the world map. The moved-control test verified that a stale cached position misses in fast mode, full detection recovers the moved control, and the next fast scan uses the refreshed position. The live session sent no march.

## Portable package

The Windows x64 ZIP is 121,624,697 bytes with SHA-256 `a635387186d11d98c38d924a3a2b47a0807d01c44499faca455708c7838a86d3`. The extracted worker loaded the pinned CPU OCR runtime, recognized Vietnamese sample text, matched a strided grayscale crop, ran the Rust screen edge check, and started its bundled CLI from the GUI.

# Tasks

## 1. Recognize the shop and its VIP button

- [x] 1.1 Apply the `0.80` cutoff to the gold button only in the verified `Cửa hàng` action row. Replay a scrubbed crop of the saved selected-shop frame and verify that a gold icon without the matching title or outside the row is rejected.
- [x] 1.2 Add the floating VIP badge template and the building-under-badge fallback. Replay scrubbed badge-present frames and verify the fallback locates the shop. Verify that the fixed HUD VIP shield, other gold icons, and ambiguous badge or building candidates yield no actionable fallback.

## 2. Recover navigation before catalog entry

- [x] 2.1 Recover from an unexpected menu with a verified X or Back control and resume shop navigation once after confirming City. Use mocked frames to verify the event panel closes, the building search restarts with fresh bounds, and a recurring overlay exhausts the retry.
- [x] 2.2 Re-detect and tap the verified gold button once more if the catalog is still missing. Verify that an already open catalog, a missing or moved selection, and an exhausted retry only advance or exit as appropriate. Verify that an unconfirmed purchase result never re-enters the navigation retry path.

## 3. Limit City zoom recovery

- [x] 3.1 Preserve the shared initial pinch and verify the settled view immediately afterward, including for standalone VIP Shop testing. Verify one shared initial pinch when VIP buying runs with pumpkin collection, resource collection, or forge work.
- [x] 3.2 Use stable City landmarks to allow one short recovery pinch only when both locators miss and the view still appears close. Use close, wide, and ambiguous captures to verify that only the confident close case qualifies and that no visit sends a second recovery pinch.
- [x] 3.3 Verify World View after either pinch and use the recognized map/city toggle to return to City. Test overshoot during the shared initial pinch and during the recovery pinch. Verify City before rescanning, no further pinch after overshoot, and no blind toggle tap when the view or control cannot be verified.

## 4. Continue farming after a VIP failure

- [x] 4.1 Preserve the failed stage and its useful frame through bounded cleanup. Verify that failure logging and the existing Save Error PNGs preference work for both navigation failures and unresolved exits, including after a confirmed purchase.
- [x] 4.2 Replace the VIP-specific fatal exit branch with a handoff to normal navigation recovery. Update expectations in `tests/test_vip_shop.py` and verify the next scheduled character or Gmail action proceeds after recovery, respects normal screen verification, and retains any recorded VIP failure and successful purchases.

## 5. Verify the integrated workflow

- [x] 5.1 Run `python -m unittest discover -s tests` and verify ordinary purchases, sold-out offers, failed purchases, and the relevant City checkpoint combinations.
- [x] 5.2 Exercise the VIP navigation on MuMu at 1280×720 with Vietnamese UI. Verify a badge-marked shop, an interrupted selection, a close City view, recovery if the pinch enters World View, and continuation to the next normal farming or rotation step after a VIP failure. Use a navigation-only harness or an already sold-out offer when checking navigation.

MuMu confirmed the catalog opens from City, normal World View navigation resumes after a simulated VIP failure, and the verified toggle returns to City from the simulated post-pinch World View. The badge fallback passed replay on three saved MuMu captures. The active character had no floating badge, and the live interruption check was still pending when that MuMu session closed. Mocked screen tests cover the interruption and bounded retry. The user later confirmed VIP shop recovery works and asked to close task 5.2 before archiving.

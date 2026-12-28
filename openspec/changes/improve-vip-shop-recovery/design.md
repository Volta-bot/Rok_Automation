# Design

## Context

The farming controller shares a pinch among City chores and then calls `VipShopRunner.run(zoom_out=False)`. It currently treats the gesture being sent as proof of zoom. The runner polls for the building, entry button, and catalog, but a failed transition leads to end-of-visit cleanup. The controller raises if the runner reports an unverified exit. See the [proposal](proposal.md) and [City Tasks delta](specs/city-tasks/spec.md).

## Goals / Non-Goals

- Keep recognition in `vision/vip_shop.py`, navigation in `automation/vip_shop.py`, and the best-effort handoff in the farming controller.
- Limit the work to the existing VIP Shop entry points and their shared City checkpoint. Once the catalog is verified, the existing chest, price, stock, and purchase checks govern the transaction.

## Decisions

### Anchor the relaxed match to the shop title

Route gold-button detection through `find_selected_entry`. Require the `Cửa hàng` title at its existing confidence and apply the `0.80` cutoff only in the title-relative button row. The saved selected-shop frame scores about `0.8591`, so the existing button template is sufficient for that frame. The current building-relative search covers a larger area that can include other controls.

### Use the badge to guide building selection

Add a cropped, multiscale badge template for the City playfield, excluding fixed HUD areas such as the portrait and VIP level. Use this only after the regular building detector misses. Reject ambiguous badge matches. Use the badge bounds to constrain a search for the building immediately below, giving preference to visible building features. Confirm the shop title and entry button on a fresh capture after selection. The supplied badge matched three missed City frames, which supports this fallback. Any direct badge interaction would need separate live evidence of what it opens.

### Bound retries across the entire visit

Keep the existing bounded screenshot polling for UI animation. If polling shows an unexpected menu before catalog entry, use the runner's verified X or Back recovery, confirm City, and restart shop detection once. If the catalog has yet to open and the verified entry button is still visible, use its new bounds for one repeat tap. Track these allowances per visit so restarting shop detection does not replenish them. After catalog entry, purchase outcome verification and cleanup handle failures.

### Check the view around each pinch

Use one shared helper to check City, issue the pinch, verify the settled view, and return from World View. The checkpoint shares one result among pumpkin collection, resource collection, forge work, and VIP buying. Standalone chore and VIP Shop entry points use the same helper. A failed result skips the tasks that depend on the pinch and returns control to normal farming. Preserve whether the shared gesture entered World View until the VIP visit ends.

For a possible recovery pinch, first scan the current verified City with both locators. Use visible metrics from the city scene to decide whether it still appears close. For example, compare the spacing or scale of stable wall and roof landmarks across the available settled frames and against labeled close and wide captures. Exclude fixed HUD, moving units, and transient icons. Treat an unchanged, poorly matched, or obstructed view as insufficient evidence of closeness by itself. Use at most one short additional pinch if the City view is confidently close, then classify the settled frame. If either pinch entered World View, use `locate_view_toggle` to find the bottom-left control, verify the return to City, and exhaust the pinch allowance for that visit. This avoids repeated gestures when the camera is already close to the City-to-World transition.

### Finish the optional action and resume the normal checkpoint

Log the phase that exhausted its attempts and preserve its last useful frame before cleanup can replace it. Use the existing error PNG preference and character attribution. Keep purchase completion and exit readiness distinct, including when a verified purchase is followed by an unverified exit. Remove the VIP-specific fatal exit branch from the farming controller. For an unverified exit, hand off to the worker's existing screen recovery and the character or Gmail switcher's verified navigation controls. Use the normal recovery and restart settings. The optional task's failure status does not decide the farming outcome or account scope.

## Risks / Trade-offs

- Similar gold icons can match at a lower threshold. Limit the match to the verified action row and test other building menus and HUD icons as negative examples.
- A close view may lack stable landmarks. In that case the worker skips the recovery pinch and can still scan, recover navigation, or finish the optional task.
- A menu can reappear or the game can enter a loading transition. Reclassify a fresh frame before clicking and enforce the visit-wide retry limits.

## Migration Plan

The change uses the existing VIP Shop option, diagnostic setting, and controller state. It requires no configuration or saved-state migration.

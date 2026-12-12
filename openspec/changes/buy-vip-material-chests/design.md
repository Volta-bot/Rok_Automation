# Design

## Context

`FarmingController` already returns to City at the post-farming checkpoint and calls `CityTaskRunner` for resource collection and forge work. That runner uses a slight city zoom-out. The separate daily reward routine opens the VIP rewards screen, whose markers describe the daily gifts. The building popup, shop catalog, and material chest purchase states require their own visual evidence.

## Goals / Non-Goals

- Reuse the canonical 1280×720 capture, template matching, game input, and per-instance setting patterns.
- Limit the operation to the user-identified offer in the building-based VIP Shop. The entry point is the existing farming workflow.

## Decisions

1. **Run VIP buying at the existing checkpoint.** Read the per-instance opt-in alongside the other city settings and include it in the controller's City-entry decision. Run the shop routine after the resource and forge runner returns, then check its cleanup result before rotation. This covers VIP-only runs with farming enabled and the existing checkpoint paths for full marches and exhausted gathering searches. Reverify City after forge work because an unsuccessful forge exit may leave a panel open.
2. **Match the visible building variants.** Collect templates under `templates/city/` and use canonical captures and the established template-matching utilities. Search the City image for supported variants and use the building popup as the next verification step. Include samples from the post-chores zoom and check the ordinary City view for the VIP-only path. Start with captures from one civilization to verify the whole sequence before tuning recognition for additional variants.
3. **Advance through observed shop states.** Wait for the catalog after tapping the verified popup button. Scan the initial viewport, then use `GameInterface.drag` within the catalog, wait for settling, and rescan. Pick a gesture with enough overlap to cover adjacent viewports. Stop at a verified end, repeated catalog view, or bounded scroll limit. Use the offer's visible name or other distinctive details together with its price currency to identify it among similar chest listings.
4. **Verify purchase and cleanup from fresh captures.** Bind every purchase action to the verified offer. Use the remaining stock and any per-order limit to select the quantity, and corroborate any quantity or confirmation screen with the order shown. Use visible stock changes, sold-out state, or an explicit purchase result to confirm progress. End buying if the game rejects an order or the result remains unclear. Close verified overlays and the shop using recognized controls. Use the existing navigation recovery path if direct cleanup fails, and return a result the controller can use to decide whether rotation may proceed.

## Risks / Trade-offs

- City scale, foreground indicators, or a building outside the viewport can reduce match confidence. Capture each supported civilization at the zoom used by the routine, and verify the popup before advancing.
- Similar chest listings can share artwork. Collect a full view of the target listing with its title, currency, price, stock, and adjacent listings so the matching criteria can distinguish the exact offer.
- Catalog positions and scroll distance can vary. Use overlapping scans after each settled scroll and tune the gesture and limit on MuMu with the supplied captures.

## Open Questions

- Record the target offer's Vietnamese label, currency, and distinguishing details from the exact offer screenshot, and confirm how the shop exposes quantity, success, and sold-out state.
- Record the initial supported civilization variants and tune the scroll distance and cap from representative shop views.

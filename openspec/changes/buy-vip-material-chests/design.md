# Design

## Context

`FarmingController` already returns to City at the post-farming checkpoint and calls `CityTaskRunner` for resource collection and forge work. That runner uses a slight city zoom-out. The separate daily reward routine opens the VIP rewards screen, whose markers describe the daily gifts. The building popup, shop catalog, and material chest purchase states require their own visual evidence.

## Goals / Non-Goals

- Reuse the canonical 1280×720 capture, template matching, game input, and per-instance setting patterns.
- Limit the operation to the user-identified offer in the building-based VIP Shop. The entry point is the existing farming workflow.

## Decisions

1. **Run VIP buying at the existing checkpoint.** Read the per-instance opt-in alongside the other city settings and include it in the controller's City-entry decision. Share one `GameInterface.zoom_out_city()` call as the City preparation for resource collection, forge work, and VIP buying. Apply it before the first enabled action that needs it and reuse that view for the rest of the checkpoint. Keep the existing zoom behavior for standalone resource and forge work. Run the shop routine after the resource and forge runner returns, and reverify City before scanning because an unsuccessful forge exit may leave a panel open. Check the shop cleanup result before rotation.
2. **Match the visible building variants.** Collect templates under `templates/city/` and use canonical captures and the established template-matching utilities. Germany is the first reference, with a blue-roofed building and a gold VIP emblem on the popup button. Search the slightly zoomed-out City view for supported variants and verify the building popup before opening the shop. Pan the City view upward once and recheck the match if the building is so low that its button row would be clipped. Use the same zoom for captures taken after other chores and with VIP buying as the only enabled city action.
3. **Advance through observed shop states.** Verify the **Cửa hàng VIP** header after tapping the popup button. Anchor the scroll area and close button to the verified header position and scale. Scan the initial viewport, then use `GameInterface.drag` within the scrolling product catalog, wait for settling, and rescan. Use an overlapping swipe from four-fifths to one-third of the catalog height, with at most 14 swipes. Stop sooner if two consecutive swipes leave the catalog unchanged. Match the **Rương Mảnh Bản Vẽ Tự Chọn** title and verify its own **20.000** food price and currency icon. The shop entry shows a similar-looking **Rương Tự Chọn Vật Liệu Trang Bị** chest for **10.000** food, and the quick-buy capture shows a neighboring blueprint chest.
4. **Read the stock after the first tap.** The screenshots show stock **15** before the price-button tap and stock **14** with quick-buy choices **x5** and **x14** afterward. Re-read the designated card after the first tap and associate the adjacent quick-buy popup with that card. Select the quantity matching its current **Tồn Kho**. Verify **Đã bán hết** on that same card after purchase. Keep the initial and post-tap stock values dynamic across accounts.
5. **Close the verified shop.** Once the designated card shows **Đã bán hết** in place of the price, use the X in the verified shop header. Follow the same cleanup path for unverified or rejected purchases and use the existing navigation recovery path if direct cleanup fails. Return an outcome the controller can use to decide whether rotation may proceed.

## Risks / Trade-offs

- City scale, lighting, foreground indicators, or a building outside the viewport can reduce match confidence. The Germany building has day and night templates. Capture supported buildings at the zoom used by the routine and verify the popup before advancing.
- More than one item can have the exact same title. On the verified VIP 16 catalog, the other **Rương Mảnh Bản Vẽ Tự Chọn** card has a green-backed chest and costs **10.000** food. Require a blue tile and matching chest artwork, then use the card boundaries to verify the title, price, quick-buy popup, or sold-out label.
- Catalog positions and scroll distance can vary. Use overlapping scans after each settled scroll and tune the gesture and limit on MuMu with the supplied captures.

## Open Questions

- Use full emulator frames to confirm the Germany building's scale in City, the popup button's surroundings, the scrolling product area, and its position relative to the shop's X.
- Tune the scroll distance and cap on MuMu and add other civilization variants as their building captures arrive.

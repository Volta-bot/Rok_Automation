# Design

## Context

`FarmingController._dispatch_army` recognizes the node card and final troop composition before tapping their controls. A recognized World Map confirms the March and produces the existing `[Troops]` log entry. The controller can also resume in the middle of a gathering flow. The capture path normalizes game frames to 1280×720, and `vision/account_label.py` exposes OCR for cropped regions and for text with bounding boxes.

## Goals / Non-Goals

Use the frames that the dispatch loop already captured and emit the result through the existing log callback. The duration models gathering the entire observed reserve at the given rate. March travel and troop load capacity fall outside that calculation.

## Decisions

- Read the resource title and the `Dự trữ` row from a small area above the verified `Thu thập` button. Using the button as the anchor accounts for card placement. Associate the reserve with its row and apply integer grouping rules specific to the card. The nominal resource yield used by reporting describes a full node and cannot represent a partially gathered reserve.
- If the reserve is readable for the current march, locate the green pickaxe on the final verified `Quân Mới` frame and read its percentage field. The adjacent percentage, march timer, and troop load are close enough that OCR over the whole panel could pick up the wrong value. Use the existing OCR backend with a crop enlarged for the small label.
- Keep both readings local to the current `_dispatch_army` call. For each numeric field, try OCR up to three times on the verified capture, varying crop enlargement or contrast on retries. Stop on the first valid value. Use these pre-click reads only at the relevant steps so navigation polling stays fast. Append the estimate to the existing dispatch entry after confirmation.
- Put the rate table and duration calculation in `logic/`. Format the nearest whole second as `HH:MM:SS`, with hours allowed to exceed 24. The log can be produced using only the dispatch-local values and the existing logging callback.
- Use the existing `[Warning]` log category for an unavailable estimate so the desktop Live Log renders it in yellow. For example, `[Warning] Army 3/5 gathering time unavailable (could not read node reserve)`. Leave dispatch confirmation and account rotation on their normal paths.
- Use the existing error PNG reporter only after the third failed attempt for a reserve or bonus read. Pass it the screenshot handle used for that attempt before tapping the next control or capturing another frame. Native capture reuses its screenshot handle, so saving after March confirmation could export the World Map. Keep the exhausted field for the warning and skip later OCR needed only for that estimate.

## Risks / Trade-offs

- Small fonts or UI variants can make a field unavailable. Use the localized region and visible label or icon to select it, and name the unreadable field in the warning when the estimate is unavailable.
- A resumed flow may begin without the node card on screen. Report the missing card in the warning for that dispatch. An export requires an observed frame where the worker attempted the read.
- The reserve is sampled before dispatch, and effective gathering conditions can change while the troop travels. Label the result as an estimate.

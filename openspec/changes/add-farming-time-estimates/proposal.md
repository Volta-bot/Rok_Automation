# Proposal

## Why

The dispatch log tells players when each gathering march is sent. An estimated gathering duration would help players plan when to check on each troop.

## What Changes

- Add an off-by-default **Estimate Farming Time** checkbox to the shared preferences in Master and Single Controller. Skip estimate work when it is off.
- Use the resource from the dispatch target and read the current `Dự trữ` amount from the Vietnamese node details.
- If a map marker covers `Dự trữ` on a node opened by Search, close the card, zoom out once around the map center, and reopen the node. Verify the original coordinates before gathering.
- Read the first gathering speed percentage on `Quân Mới` only after successfully reading the node reserve. Use the first bonus slot in both icon layouts.
- Try each numeric read up to three times and stop retrying when it succeeds. Skip the estimate when all three attempts fail.
- Reuse the screenshots already captured by the dispatch flow, including an earlier view of the same node for reserve retries when available. Process one estimate job at a time in the background for each emulator so farming can continue while OCR runs.
- Log the observed reserve, bonus, and estimated gathering duration for each confirmed normal march when the estimate is ready. Identify the account and march in the entry.
- Show a yellow warning in the desktop Live Log when an estimate is unavailable, then continue farming and processing the remaining accounts.
- When **Save Error PNGs** is enabled, save the full screen used for the final failed reserve or gathering-speed read for each affected march.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` exposes the shared **Estimate Farming Time** preference in both controllers.
- `resource-farming` adds a log estimate for each confirmed normal gathering march.

## Impact

The normal dispatch controller will use targeted OCR and a calculation based on the resource's hourly rate. The output appears in the existing CLI and desktop logs. The first version covers regular world-map nodes, with their `Dự trữ` cards. Alliance resource centers use a separate flow and a shared reserve.

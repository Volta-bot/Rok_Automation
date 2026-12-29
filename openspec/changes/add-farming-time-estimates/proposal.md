# Proposal

## Why

The dispatch log tells players when each gathering march is sent. An estimated gathering duration would help players plan when to check on each troop.

## What Changes

- Read the resource type and current `Dự trữ` amount from the Vietnamese world-map node details.
- Read the departing troop's gathering speed bonus beside the green pickaxe on `Quân Mới` only after successfully reading the node reserve.
- Try each numeric read up to three times and stop retrying when it succeeds. Skip the estimate when all three attempts fail.
- Add the observed reserve, bonus, and estimated gathering duration to each confirmed normal march's dispatch log when the estimate can be calculated.
- Show a yellow warning in the desktop Live Log when an estimate is unavailable, then continue farming and processing the remaining accounts.
- When **Save Error PNGs** is enabled, save only the full screen used for the final failed reserve or gathering-speed read.

## Capabilities

### New Capabilities

### Modified Capabilities

- `resource-farming` adds a log estimate for each confirmed normal gathering march.

## Impact

The normal dispatch controller will use targeted OCR and a calculation based on the resource's hourly rate. The output appears in the existing CLI and desktop logs. The first version covers regular world-map nodes, with their `Dự trữ` cards. Alliance resource centers use a separate flow and a shared reserve.

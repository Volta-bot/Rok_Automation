# Proposal

## Why

Seven saved VIP material chest failures occurred before the catalog opened. City scans missed the shop, a visible gold VIP button scored just below the cutoff, and an event panel was closed after the runner had already given up.

## What Changes

- Verify the `Cửa hàng` title and accept the gold VIP button at a match score of `0.80` within its button row. Allow one fresh, verified button tap if the catalog fails to open.
- Use the floating gold VIP badge to locate the building below it when the regular building match fails.
- Resume shop navigation once after closing an unexpected menu and confirming City.
- Share the initial slight City zoom with other chores. Scan for the shop before any additional pinch and allow at most one short recovery pinch when the view still appears close. If the pinch enters World View, use the map/city toggle to return to City and rescan.
- Log a failed stage and record a diagnostic PNG through the existing reporter when enabled. Return control to normal farming and rotation even if the VIP runner cannot verify the exit.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `city-tasks` covers VIP Shop detection, bounded recovery, and the handoff to normal farming and rotation.

## Impact

The change affects VIP Shop vision templates, the shop runner, and the post-farming City checkpoint. The catalog continues to use the existing checks for the designated blue-tier chest, its food price, and remaining stock.

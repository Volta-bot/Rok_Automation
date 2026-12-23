## Why

The seasonal pumpkin marker moves around the city with its carrier and can be collected with a single tap when visible. An optional city task can collect it during the normal post-farming visit.

## What Changes

- Add an initially unchecked **Collect Event Pumpkin** option to the Single Controller and Master Controller.
- Scan the current City view for either supplied marker variant, tap a confident match once, and continue when the carrier is offscreen.
- Use **Save Error PNGs** for capture, recognition, navigation, or tap errors during the task.

## Capabilities

### New Capabilities

### Modified Capabilities

- `city-tasks` adds optional collection of the visible pumpkin marker during City chores.
- `desktop-control-center` adds the per-instance pumpkin option shared by both controller windows.

## Impact

The change touches city-task scheduling, image templates, per-instance worker settings, and error screenshot reporting. It uses the existing OpenCV matcher and emulator input interface.

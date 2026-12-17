# Proposal

## Why

ROKauto already returns to City for post-farming chores, but its Alliance Help menu option and test button are placeholders. A single verified tap on the in-game handshake lets the worker handle pending alliance help during that visit.

## What Changes

- Recognize the handshake beside the in-game menu in City and World Map. Verify a cached position against the latest frame before using it and search the menu area when the cached match is missing or stale.
- When Alliance Help is enabled, attempt one tap after farming and a verified return to City, before resource collection or forge work. A missing icon or action error is a local outcome and is omitted from the end-of-run character failure report.
- Replace the desktop placeholder with an optional Alliance Help setting, and connect the existing test button to a dedicated action on the current City or World Map view.

## Capabilities

### New Capabilities

- `alliance-help` covers handshake recognition, verified cache reuse, single-tap behavior, and outcome handling.

### Modified Capabilities

- `city-tasks` runs enabled Alliance Help at the post-farming City checkpoint, including when it is the only enabled action in that phase.
- `desktop-control-center` exposes the operational Alliance Help option and test button for the selected MuMu instance.
- `command-line` exposes the focused `--test-alliance-help` diagnostic.

## Impact

The change touches the post-farming controller, the template matcher and assets, the per-instance option path, the desktop test action, and CLI dispatch. It also updates in-app Help and the README. The feature covers the handshake action. Technology donations and alliance resource marches are outside its scope.

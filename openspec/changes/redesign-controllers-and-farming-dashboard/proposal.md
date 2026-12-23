# Proposal

## Why

The Single and Master Controllers give run controls, settings, and status similar visual weight. Farming reports also cover one run at a time, which makes it difficult to see what the automation has farmed across longer periods.

## What Changes

- Give both Tkinter controllers a shared dark graphite theme with a soft violet-to-dusty-pink fade, readable status labels, and clearer separation between monitoring and configuration.
- Keep the Single Controller's run controls and live log easy to find. Group farming options, account scope, and account management in a dedicated view.
- Make the Master Controller's MuMu instance list and launch status the main view, with shared launch settings in a dedicated view.
- Add an estimated farming dashboard to both controllers with Food, Wood, Stone, Gold, and a combined total for the active or latest run, past week, past month, past year, and all recorded time.
- Save confirmed regular gathering estimates as dated records so history survives subsequent runs, restarts, and account progress resets.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` — Reorganize the Single Controller and show run and historical estimates for its selected emulator.
- `master-controller` — Reorganize launch controls and show combined MuMu farming estimates.
- `session-reporting` — Persist dated gathering estimates and define rolling reporting windows.

## Impact

Changes affect the two Tkinter controllers, the GUI and CLI farming worker's reporting path, local runtime storage, and related tests and help text. Existing session reports remain usable for run recovery and summaries.

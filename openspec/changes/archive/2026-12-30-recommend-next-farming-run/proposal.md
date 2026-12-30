# Proposal

## Why

A farming run takes about 30–40 minutes, and individual troops can spend two to three hours or more gathering. A run-wide recommendation gives the user a time to start the next run based on when enough troops are expected to be available again.

## What Changes

- Read the one-way march timer beneath the **HÀNH QUÂN** label on the final **Quân Mới** screen. Combine two legs of travel with the existing farming-duration estimate and the dispatch timestamp for each confirmed regular march.
- Add a shared percentage setting under **Settings → Preferences** alongside **Estimate Farming Time**, with a 90% default.
- Report the earliest time when strictly more than that percentage of confirmed regular troops are expected to be back across the accounts and emulator instances in the run. Keep unreadable estimates in the dispatch count, exclude alliance marches, and report estimate coverage if a time cannot be calculated.

## Capabilities

### New Capabilities

### Modified Capabilities

- `resource-farming` gains expected return estimates for confirmed regular dispatches.
- `desktop-control-center` exposes the shared return threshold.
- `session-reporting` reports a restart time and estimate coverage for the current run.
- `master-controller` combines the participating workers' results into one run-wide recommendation.

## Impact

The change builds on the implemented `add-farming-time-estimates` change. It touches gathering recognition, the estimate worker, session reports, shared Settings, and Master and Single Controller run completion.

# Tasks

## 1. Schedule storage and rules

- [ ] 1.1 Add the shared multi-window format to `FarmingPresetStore` and migrate older libraries. Test that version 2 retains a valid window, preset, and mode, and that older startup choices still load.
- [ ] 1.2 Validate preset references, time values, and overlaps, then persist the schedule in ascending start-time order. Test equal times, duplicate or intersecting ranges, adjacent ranges, overnight conflicts, a default-only schedule, and failed saves.
- [ ] 1.3 Save schedules and mode switches under the existing lock. Test that rename updates the default, startup, and matching windows, that stale editor saves preserve the latest data, and that only one automatic mode can be enabled.

## 2. Schedule editor

- [ ] 2.1 Replace the timed section's dropdowns in `PresetLoadingControls` with **Edit time window** and open the shared dark-themed dialog from either controller. Verify both entry points and that opening the editor works while startup loading is enabled.
- [ ] 2.2 Implement sorted window rows, accessible icon actions for add/edit/delete, and a permanent default selector using saved presets. Test adding, editing, reordering, deleting, the empty library, and changing the default after deleting all windows.
- [ ] 2.3 Wire the draft's **Save** and **Cancel**, including first-time timed setup and clear validation errors. Test failed and cancelled saves, overlap feedback, and the successful switch from startup to timed loading after setup.

## 3. Automatic preset resolution

- [ ] 3.1 Resolve one window or the default from a local timestamp. Test inclusive starts, exclusive ends, overnight dates, multiple gaps, and a schedule with no timed windows.
- [ ] 3.2 Apply the result at the existing Single Controller open/start checkpoints. Test in-window edits, progression to a different window or the default, legacy restoration without a default, and unchanged settings in active workers.
- [ ] 3.3 Resolve once for Master and preserve its option snapshot in the launched Single Controllers. Test that all checked instances receive the same options when a boundary falls during boot.

## 4. Integration review

- [ ] 4.1 Exercise the shared schedule from both Settings windows on Windows. Verify dark-theme consistency, icon discoverability and keyboard operation, scroll behavior, validation feedback, and persisted selections after reopening. Run the preset, desktop UI, and Master Controller tests.

## Workflow follow-up

- Incorporate the completed `add-settings-presets` deltas into the main specs before merging these follow-up deltas.

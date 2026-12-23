# Design

## Context

`ROKAutomationApp._build_options_view` places the two option panels in a scrollable grid. `create_farming_options` also creates preferences used elsewhere in the app. The two farming option definitions enumerate the checkboxes, and `opt_override_resource_choice` and `opt_forge_material` hold the dropdown values. Core controls include quick-start actions and an instance account panel. The worker consumes some options at launch and reads other options from per-instance state during a run.

## Design goals

Keep the preset snapshot tied to the existing farming variables and reuse the current worker option paths. Keep the saved library independent of the emulator and store it with other local application data.

## Decisions

### Add one preset row to the Automation Options grid

Place the preset row across all three grid columns above both panels. Use the existing dark, read-only combobox and button styles. Let the name field resize within the row and verify the action labels at supported display scales. Bind `<<ComboboxSelected>>` to apply the chosen snapshot. Use name dialogs for **Save as New** and **Rename**. **Overwrite** acts on the selected preset. Keep the selection in the current window so edits can be saved back to it. Switching names replaces the form values, and saving or renaming updates the selected name without replaying those values into the form.

### Derive a snapshot from the farming controls

Use the keys in `CORE_FARMING_OPTIONS` and `ADDITIONAL_FARMING_OPTIONS` plus the two choice variables. Validate booleans and supported dropdown choices before applying any saved value. Set all snapshot variables first, then refresh the signed-in account display once when farming or rotation options changed. Reuse the existing per-instance option writers for changed live settings. Resolve the forge toggle and material together into one worker update, keeping the startup forge preference separate. Use the existing start path for start-only flags and for applying settings when a worker starts. Leave Master startup's options snapshot as the initial form in windows it opens.

### Keep a shared library in local application state

Store the named snapshots in `data_root() / "state" / "farming_presets.json"`, following the existing application preference location. A single file lets a rename publish in one operation. Use `storage.write_json` for atomic replacement and serialize the read, validate, and write operations across windows using the existing platform file-locking pattern. Refresh the name list before opening the dropdown and after a successful write. Trim names and compare them case-insensitively while retaining their display spelling. Validate names and the selected target against the latest saved data before mutating it.

## Risks and trade-offs

- Atomic replacement protects the previous library on a failed write. The UI reports read and write errors and updates its selected name only after a successful operation. A malformed library should be surfaced as an error and preserved for recovery.
- Worker flags are individual updates with existing error reporting. Apply the form as one snapshot and retain the worker's established handling for each option. Report any flag update error so the user can see that some changes need to be retried or picked up on restart.
- Existing installations start with an empty library until a preset is created. Presets do not need a migration from emulator state.

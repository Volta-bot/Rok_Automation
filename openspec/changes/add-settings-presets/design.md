# Design

## Context

`ROKAutomationApp._build_options_view` places the two option panels in a scrollable grid. `create_farming_options` also creates preferences used elsewhere in the app. The two farming option definitions enumerate the checkboxes, and `opt_override_resource_choice` and `opt_forge_material` hold the dropdown values. Core controls include quick-start actions and an instance account panel. The worker consumes some options at launch and reads other options from per-instance state during a run.

## Design goals

Keep the preset snapshot tied to the existing farming variables and reuse the current worker option paths. Keep the saved library independent of the emulator and store it with other local application data.

## Decisions

### Share the preset row across both controllers

Keep the preset row fixed above the two scrolling panels in Automation Options and Launch Options. Use the same dark combobox, buttons, divider, and name dialogs in both controllers. Let the name field resize and let Master use the button labels' natural widths to fit its compact layout. Bind `<<ComboboxSelected>>` to apply the snapshot in the current window. Keep the selection in that window so edits can be saved back to it. Saving and renaming update the selected name without replaying its saved values into the form.

### Derive a snapshot from the farming controls

Use the keys in `CORE_FARMING_OPTIONS` and `ADDITIONAL_FARMING_OPTIONS` plus the two choice variables. Validate booleans and supported dropdown choices before applying any saved value. Set all snapshot variables first. In Single Controller, refresh the signed-in account display once when farming or rotation options changed and reuse the existing per-instance writers for changed live settings. Resolve the forge toggle and material together into one worker update, keeping the startup forge preference separate. In Master, applying a preset edits the launch form. Start selected takes its usual launch snapshot and copies the form into each selected idle Single Controller, clearing the child's preset selection when replacing its form.

### Keep a shared library in local application state

Store the named snapshots in `data_root() / "state" / "farming_presets.json"`, following the existing application preference location. A single file lets a rename publish in one operation. Use `storage.write_json` for atomic replacement and serialize the read, validate, and write operations across windows using the existing platform file-locking pattern. Refresh the name list before opening the dropdown and after a successful write. Trim names and compare them case-insensitively while retaining their display spelling. Validate names and the selected target against the latest saved data before mutating it.

Store one shared startup preference and timed preference alongside the presets so a rename can update both selected names in the same write. Migrate files from the previous per-controller format using an enabled preset that still exists, with Master taking precedence when both choices are enabled. An older library with no startup preferences starts with both modes off. Enabling either mode turns the other off in the same write. Both presets and the time window stay editable.

### Check local time before preparing farming options

Check the timed setting when a controller opens and before it starts farming. Match from the selected start minute up to the selected end minute. A range ending earlier than it starts crosses midnight, and equal times match no minutes. Retain manual edits during the same window. When a later start falls outside the window, restore the pre-window values for options the user has left at the timed preset's values. A manual preset selection takes over the form. Prepare the options without updating the flags of existing workers. Master checks the clock once and passes the same snapshot to every checked Single Controller.

## Risks and trade-offs

- Atomic replacement protects the previous library on a failed write. The UI reports read and write errors and updates its selected name only after a successful operation. A malformed library should be surfaced as an error and preserved for recovery.
- Worker flags are individual updates with existing error reporting. Apply the form as one snapshot and retain the worker's established handling for each option. Report any flag update error so the user can see that some changes need to be retried or picked up on restart.
- Existing installations start with an empty library until a preset is created. Presets do not need a migration from emulator state.

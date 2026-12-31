# Spec Delta

## ADDED Requirements

### Requirement: Apply a named farming preset from Automation Options

The Single Controller SHALL place a read-only **Settings Preset** dropdown above **Core Farming Options** and **Additional Automation Options**. Selecting a saved name SHALL apply its saved options immediately. Presets SHALL contain only the checkboxes in those sections and the selected Override Resource and Auto Forge Material values, including when those checkboxes are off.

#### Scenario: Switch between different farming setups

- **GIVEN** two presets with different farming options and dropdown values
- **WHEN** the user selects a different preset using the mouse or keyboard
- **THEN** both sections immediately show the selected preset's values, replacing unsaved edits to those options
- **AND** emulator selection, account data and progress, and preferences outside those sections retain their current values
- **AND** the selection starts no run and invokes no quick farming action

#### Scenario: Select a preset during a run

- **WHEN** the user selects a preset in the Single Controller during a run
- **THEN** the changed options take effect at the same checkpoints or next start as equivalent manual edits

#### Scenario: Open a Single Controller with saved presets available

- **WHEN** the user opens a Single Controller with automatic startup loading off or without a saved startup choice
- **THEN** the saved names are available for selection and the form starts with its regular initial or launch-provided options

### Requirement: Configure automatic preset loading

Settings SHALL expose startup and timed loading in a **Preset Loading** tab that shares preferences with Master. The timed option SHALL provide a saved preset and local 24-hour start and end times. Enabling either mode SHALL turn the other off. Both modes' controls SHALL stay available when a saved preset exists. Both modes SHALL follow their selected presets through a rename.

#### Scenario: Open a standalone Single Controller with startup loading enabled

- **WHEN** the user opens a standalone Single Controller with an available startup preset selected and automatic loading enabled
- **THEN** the form shows that preset and its saved farming options before the user starts automation

#### Scenario: Open a Single Controller from Master

- **WHEN** Master opens a Single Controller and passes it launch options
- **THEN** the Single Controller starts with the options passed by Master

#### Scenario: Start within a time window

- **WHEN** timed loading is enabled and a standalone Single Controller opens or the user starts farming within the time window
- **THEN** the controller loads the timed preset for that window and preserves subsequent form edits until the window changes
- **AND** the controller treats the start time as inclusive and the end time as exclusive, including for ranges across midnight

#### Scenario: Start after the time window ends

- **WHEN** the user starts a later farm after an automatically loaded time window has ended
- **THEN** the controller restores untouched values from the pre-window form and preserves manual edits or a manually selected preset

### Requirement: Save and rename named farming presets

The Single Controller SHALL let users save the current options as a new named preset, explicitly overwrite the selected preset with the current options, and rename the selected preset while keeping its saved options. Saved presets SHALL remain available across app restarts and in other Single and Master Controller windows in the same installation.

#### Scenario: Save current options as a new preset

- **WHEN** the user enters a valid, unused name in **Save as New**
- **THEN** the current farming options are saved under that name and the new preset is selected
- **AND** any previously selected preset retains its saved values

#### Scenario: Edit a selected preset and overwrite it

- **WHEN** the user changes farming options after selecting a preset
- **THEN** the form shows the edits and the selected preset keeps its saved values until the user chooses **Overwrite**
- **AND** after a successful overwrite, selecting that preset restores the newly saved values

#### Scenario: Rename a preset while the form has unsaved edits

- **WHEN** the user renames the selected preset to a valid, unused name while the form differs from the saved options
- **THEN** the dropdown shows the new name as selected and the current form edits stay visible
- **AND** the renamed preset retains the values that were saved before the rename

#### Scenario: Start with no saved presets or no selection

- **WHEN** the preset library is empty or no saved preset is selected
- **THEN** the user can use **Save as New** and the **Overwrite** and **Rename** actions are unavailable

#### Scenario: Reject an invalid name or a failed save

- **WHEN** the user enters a blank name, enters a name already used by another preset after trimming and case-insensitive comparison, or the app cannot persist a change
- **THEN** the app reports the issue and preserves the previous saved presets and current form values

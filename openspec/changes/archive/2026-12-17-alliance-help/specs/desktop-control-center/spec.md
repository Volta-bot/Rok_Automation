# Desktop Control Center Spec Delta

## ADDED Requirements

### Requirement: Expose the Alliance Help setting

The desktop app SHALL provide a working, initially unchecked Alliance Help option in Additional Automation Options and pass its value to the worker for the selected instance.

#### Scenario: The user enables Alliance Help for farming

- **WHEN** the user selects a MuMu instance, checks Alliance Help, and starts a farming scope
- **THEN** the worker for that instance enables Alliance Help at the post-farming City checkpoint

#### Scenario: The user changes the setting during farming

- **WHEN** the user toggles Alliance Help while farming for the selected instance
- **THEN** the worker reads the updated setting the next time it enters the post-farming phase

### Requirement: Run an Alliance Help test from the desktop

The desktop app SHALL provide an Alliance Help test action that uses the selected instance and displays the worker's result in the console.

#### Scenario: The user tests while the app is idle

- **WHEN** the user invokes the Alliance Help test with an idle selected instance
- **THEN** the app starts the standalone test even if the farming option is unchecked
- **AND** the test leaves the checkbox setting unchanged

#### Scenario: A worker is already active

- **WHEN** the app is busy or another window holds the selected instance's worker lock
- **THEN** the app reports the active worker and declines to start a second one

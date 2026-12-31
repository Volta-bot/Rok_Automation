## MODIFIED Requirements

### Requirement: Keep secondary actions in Settings

Both controllers SHALL open Settings from the gear button and group preferences, preset loading, and secondary actions with clear labels. They SHALL use one configuration file for global preferences, preset loading, and saved farming presets. Diagnostics, tests, and account skips SHALL act on the selected instance.

#### Scenario: The user opens Settings in the Single Controller

- **WHEN** the user clicks the gear button in the Single Controller header
- **THEN** Preferences includes automatic game restart, Save Error PNGs, the CUDA OCR preference, and Link with emulator
- **AND** Link with emulator is off until the user enables it
- **AND** Quick Tools & Diagnostics includes screenshots, screen detection, stockpile checks, and account skips
- **AND** Test Actions includes the standalone tests for supported optional routines

#### Scenario: The user opens Settings in the Master Controller

- **WHEN** the user clicks the gear button in the Master Controller header
- **THEN** Preferences exposes the shared settings, including Save Error PNGs and Link with emulator

#### Scenario: The Settings window is already open

- **WHEN** the user clicks the controller's gear button again
- **THEN** the existing Settings window comes to the front

#### Scenario: The user changes automatic game restart

- **WHEN** the user switches automatic game restart on or off in Settings
- **THEN** the app saves the global preference and all farming workers use it at their next recovery decision

#### Scenario: The user changes Save Error PNGs

- **WHEN** the user switches Save Error PNGs on or off in Settings in either controller
- **THEN** the app saves the global preference and every instance's worker uses the updated value

#### Scenario: The user changes preset loading

- **WHEN** the user changes preset loading in Settings in either controller
- **THEN** the app saves the global setting and both controllers use it for startup and timed preset loading

#### Scenario: The user changes Link with emulator

- **WHEN** the user enables or disables Link with emulator in either controller
- **THEN** the shared preference is persisted and applies to open and future Single Controllers and their respective MuMu instances

#### Scenario: The user upgrades with existing settings

- **WHEN** an installation with saved presets, preset loading options, or legacy preference flags opens Settings
- **THEN** both controllers use the existing values
- **AND** the next save stores those values in the shared configuration file

## ADDED Requirements

### Requirement: Link a Single Controller to its emulator

With Link with emulator enabled, a Single Controller SHALL link only to its selected MuMu instance. The Master Controller SHALL retain its independent close behavior.

#### Scenario: The user closes a linked controller

- **WHEN** the user closes a Single Controller with an emulator selected and accepts any active-run confirmation
- **THEN** the controller stops its active worker and shuts down only the selected emulator if it is running
- **AND** it reports any emulator shutdown failure before exiting

#### Scenario: The user closes a linked emulator

- **WHEN** an enabled Single Controller observes its selected emulator transition from running to stopped
- **THEN** it closes automatically and runs the worker and session cleanup

#### Scenario: A selected emulator has yet to start or its state is unavailable

- **WHEN** a Single Controller selects a stopped emulator or MuMu Manager cannot determine its state
- **THEN** the controller stays open

#### Scenario: The link is disabled or no emulator is selected

- **WHEN** either window closes and the link is disabled or the Single Controller has no selection
- **THEN** the windows close independently

#### Scenario: The Master Controller closes

- **WHEN** the Master Controller closes manually or after starting its Single Controllers
- **THEN** it leaves those controllers and their emulators running

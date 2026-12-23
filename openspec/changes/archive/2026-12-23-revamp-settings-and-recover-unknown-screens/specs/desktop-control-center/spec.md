## MODIFIED Requirements

### Requirement: Keep secondary actions in Settings

The Single and Master Controllers SHALL open a dedicated Settings window from the gear button. Settings SHALL group preferences and available secondary actions with clear labels.

#### Scenario: The user opens Settings in the Single Controller

- **WHEN** the user clicks the gear button in the Single Controller header
- **THEN** Preferences includes automatic game restart and the CUDA OCR preference
- **AND** Quick Tools & Diagnostics includes screenshots, screen detection, stockpile checks, and account skips
- **AND** Test Actions includes the standalone tests for supported optional routines

#### Scenario: The user opens Settings in the Master Controller

- **WHEN** the user clicks the gear button in the Master Controller header
- **THEN** Preferences exposes the shared settings for its farming workers

#### Scenario: The Settings window is already open

- **WHEN** the user clicks the controller's gear button again
- **THEN** the existing Settings window comes to the front

#### Scenario: The user changes automatic game restart

- **WHEN** the user switches automatic game restart on or off in Settings
- **THEN** the app saves the preference and farming workers use it at their next recovery decision

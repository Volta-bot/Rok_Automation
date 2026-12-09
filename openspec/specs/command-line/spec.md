# Command Line Specification

## Purpose

Run automation, account utilities, and diagnostics from the command line or launch the desktop app.

## Requirements

### Requirement: Route work to the selected operation

The CLI SHALL accept emulator selection options and provide farming, Gmail-only visits, reward and city actions, skip and city tests, and a GUI launch option.

#### Scenario: Farming receives a scope flag

- **WHEN** `--farm` is combined with `--no-switch-gmail` or `--current-rok-only`
- **THEN** the worker disables Gmail switching or RoK character switching respectively
- **AND** using both flags limits farming to the active character

#### Scenario: A Gmail-only cycle has conflicting options

- **WHEN** `--cycle-gmail-only` is combined with `--farm`, `--no-switch-gmail`, or `--current-rok-only`
- **THEN** argument validation rejects the command before connecting to the emulator

### Requirement: Test Alliance Help directly

The CLI SHALL expose `--test-alliance-help` to attempt Alliance Help once on the current screen of the selected emulator, using the same recognition and tap behavior as farming.

#### Scenario: The direct test runs on the current view

- **WHEN** the CLI receives `--test-alliance-help`
- **THEN** it attempts Alliance Help on the current City or World Map without navigating between views, farming, or switching accounts

#### Scenario: The test finds or skips the handshake

- **WHEN** the test completes without an emulator or input error
- **THEN** it reports whether it tapped the handshake or skipped the action and returns exit status 0

#### Scenario: The test encounters an operation error

- **WHEN** emulator connection, capture, recognition, or input fails during the test
- **THEN** the CLI reports the error and returns a nonzero exit status

#### Scenario: A GUI launch is requested

- **WHEN** the CLI receives `--gui`
- **THEN** it opens the desktop app and hides the terminal window unless `--show-console` is supplied

### Requirement: Export screenshots and describe the current screen

The CLI SHALL allow a normalized PNG export and report classification evidence for screen detection without dismissing game overlays.

#### Scenario: A screenshot path is supplied

- **WHEN** the CLI receives `--screenshot PATH`
- **THEN** it writes the normalized capture to that path and reports the saved file

#### Scenario: Screen detection is requested

- **WHEN** the CLI receives `--detect-screen`
- **THEN** it exports a screenshot and reports the detected state, confidence, and available evidence
- **AND** it can report detected overlay controls or an Extended View popup without clicking them

### Requirement: Report stockpiles and the resource choice

The CLI SHALL show the four top-bar stockpiles and explain the resource that the farming policy would choose, without issuing farming actions.

#### Scenario: The stockpile check completes

- **WHEN** the CLI receives `--check-stockpiles` and captures a frame
- **THEN** it reports readable amounts, marks missing amounts as unreadable, and shows whether the choice came from a name keyword, the lowest stockpile, or the weighted fallback

### Requirement: Report operation failures

The CLI SHALL report connection failures, screenshot or detection errors, and terminal farming errors with a nonzero status.

#### Scenario: The current character's standalone rewards remain unverified

- **WHEN** `--daily-reward-only` finishes
- **THEN** the CLI returns 0 if all daily rewards were confirmed and 1 otherwise

# Command Line Specification

## Purpose

Run automation, account utilities, and diagnostics from the command line or launch the desktop app.

## Requirements

### Requirement: Route work to the selected operation

The CLI SHALL accept emulator selection options and provide farming, Gmail-only visits, reward and city actions, skip and city tests, and a GUI launch option.

#### Scenario: Farming receives a scope flag

- **WHEN** `--farm` is combined with `--no-switch-gmail` or `--current-rok-only`
- **THEN** the worker disables Gmail rotation or RoK character traversal respectively
- **AND** `--current-rok-only` by itself limits farming to the first starred character per Gmail
- **AND** using both flags limits farming to the active character

#### Scenario: A Gmail-only cycle has conflicting options

- **WHEN** `--cycle-gmail-only` is combined with `--farm`, `--account-tasks-only`, `--no-switch-gmail`, or `--current-rok-only`
- **THEN** argument validation rejects the command before connecting to the emulator

#### Scenario: Account routines are requested without resource searches

- **WHEN** the CLI receives `--account-tasks-only`
- **THEN** the worker runs enabled optional routines in the selected account scope and skips normal resource searches
- **AND** a march can be dispatched only when `--alliance-resource` is explicitly supplied
- **AND** saved farming progress and reports remain available for the next farming run

### Requirement: Test Alliance Help directly

The CLI SHALL expose `--test-alliance-help` to attempt Alliance Help once on the current screen of the selected emulator. The test SHALL use the same handshake recognition and tap behavior as farming.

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

### Requirement: Use state for the selected instance

A direct CLI worker SHALL default to the same per-instance state directory as the desktop worker. It SHALL honor explicit state overrides.

#### Scenario: A CLI command targets a nonzero instance

- **WHEN** the CLI resolves an instance other than instance 0 by index, serial, saved selection, or discovery
- **THEN** the default account registry, Gmail progress, run summary, and runtime flags and caches use that instance's state directory

#### Scenario: A CLI command targets instance 0

- **WHEN** the CLI resolves instance 0
- **THEN** it uses the existing base state directory by default

#### Scenario: The caller supplies state paths

- **WHEN** the caller supplies `ROK_STATE_DIR`, `--gmail-state`, or `ROK_SESSION_SUMMARY_PATH`
- **THEN** the supplied value takes precedence for the corresponding directory or file, including paths supplied by the desktop launcher

### Requirement: Accept a resource override for farming

The CLI SHALL accept `--resource-override` with `gold`, `stone`, `food`, or `wood` when normal farming is requested with `--farm`.

#### Scenario: The worker receives a valid override

- **WHEN** the CLI receives `--farm --resource-override food`
- **THEN** the worker searches Food first for every character visited by the requested farming scope

#### Scenario: The worker receives an invalid override

- **WHEN** the CLI receives an unsupported resource or `--resource-override` without `--farm`
- **THEN** argument validation rejects the command before connecting to the emulator

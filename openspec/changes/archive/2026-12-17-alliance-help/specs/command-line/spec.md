# Command Line Spec Delta

## ADDED Requirements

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

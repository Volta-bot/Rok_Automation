## ADDED Requirements

### Requirement: Report characters that required a game restart

The worker SHALL record automatic restarts against the current character and display them with the same name, Gmail, and starred position format used for character action failures.

#### Scenario: Farming resumes after a restart

- **WHEN** an unrecognized screen triggers a game restart
- **THEN** the run summary lists the affected character and its restart count using the identity already available in the run
- **AND** confirmed farming totals and action failures remain in the report

#### Scenario: A run is stopped during recovery

- **WHEN** the worker already recorded a restart request and the run is interrupted
- **THEN** the saved summary includes the restart record for that character
- **AND** a completed run's restart records stay out of the next run's current totals

#### Scenario: Save Error PNGs is enabled before automatic restart

- **WHEN** an unrecognized screen triggers a game restart with **Save Error PNGs** enabled
- **THEN** the worker saves the frame that triggered the restart before closing the game
- **AND** the PNG uses the existing instance and run folder with the available character details in its file name

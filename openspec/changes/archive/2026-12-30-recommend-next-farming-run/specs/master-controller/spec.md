# Master Controller Spec Delta

## ADDED Requirements

### Requirement: Report one restart recommendation for a Master launch

The application SHALL combine confirmed regular dispatch counts and valid return timestamps across all participating emulator workers started by the same Master Controller launch. It SHALL report one combined result in the participating Single Controllers' Live Logs after the launched workers have finished and their estimates have been collected.

#### Scenario: Two workers finish at different times

- **WHEN** one emulator finishes while another is still farming accounts for the same launch
- **THEN** the restart result waits for the later worker and uses both workers' regular dispatches to calculate the threshold
- **AND** any participating Single Controller still open shows the combined result, even if Master has closed its window

#### Scenario: An unrelated report exists on the same machine

- **WHEN** a saved report belongs to an earlier run or to a Single Controller started independently of this launch
- **THEN** the unrelated report contributes neither dispatches nor timestamps to the combined result

#### Scenario: An emulator fails before its worker starts

- **WHEN** a selected emulator fails to start a worker and other selected emulators finish farming
- **THEN** the calculation uses the workers that started and includes no dispatches for the emulator that failed to start

#### Scenario: A started worker's confirmed dispatch count is unavailable

- **WHEN** the application cannot establish a participating worker's regular dispatch count for this launch
- **THEN** it reports that a restart time could not be calculated and identifies the unavailable worker report

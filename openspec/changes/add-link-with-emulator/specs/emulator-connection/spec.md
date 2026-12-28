## ADDED Requirements

### Requirement: Query and shut down the paired emulator by index

MuMu lifecycle operations SHALL use the explicitly selected instance index. Lifecycle monitoring SHALL distinguish a stopped process from an unavailable status query.

#### Scenario: The emulator loses ADB connectivity

- **WHEN** the selected MuMu process is still running but the device cannot be reached over ADB
- **THEN** lifecycle monitoring reports that the process is running

#### Scenario: MuMu Manager reports an unavailable or invalid status

- **WHEN** a lifecycle query fails or lacks a valid process state for the selected instance
- **THEN** the controller has no evidence that the emulator stopped

#### Scenario: The controller requests shutdown

- **WHEN** a linked controller closes with a running emulator selected
- **THEN** MuMu Manager receives a shutdown request for that instance index

# Desktop Control Center Delta

## ADDED Requirements

### Requirement: Present a dedicated monitoring workspace

The Single Controller SHALL use dark surfaces with bright violet-to-pink accents, rounded surfaces, labeled icons, and a persistent run toolbar. It SHALL open to Automation Options when launched directly and to Live Log when opened by Master. The interface SHALL convey status with readable text and support keyboard navigation between views and controls.

#### Scenario: The user opens the Single Controller directly

- **WHEN** the user opens the Single Controller directly
- **THEN** Automation Options is selected and emulator status, run controls, and the farming dashboard are visible
- **AND** Help and Settings remain accessible from the header

#### Scenario: The user starts automation or launches from Master

- **WHEN** the user invokes Start in Single Controller or Master opens a Single Controller to start farming
- **THEN** Single Controller selects Live Log so startup output is visible

#### Scenario: The user configures a run

- **WHEN** the user opens Automation Options with the keyboard or mouse
- **THEN** core options, additional routines, quick farming scopes, and signed-in account controls are available
- **AND** switching views preserves option values, the live log, and any active run

### Requirement: Show estimated farming totals for the selected instance

The Single Controller SHALL display Food, Wood, Stone, Gold, and combined estimated yield for the selected emulator. The user SHALL be able to select Current Run, Last Run, past week, past month, past year, or all recorded time. Current Run SHALL be selected by default.

#### Scenario: The user selects a reporting period

- **WHEN** the user selects a reporting period with an emulator selected
- **THEN** the dashboard shows the selected emulator's totals for that period and names the active period
- **AND** historical views show the date from which local history is available, or an empty state if recording has yet to begin

#### Scenario: The user changes the selected emulator

- **WHEN** the user selects a different emulator while idle
- **THEN** the dashboard updates to that emulator's totals for the active period

#### Scenario: A new run starts or resumes a checkpoint

- **WHEN** a farming worker starts from either a fresh run or a saved account checkpoint
- **THEN** Current Run starts at zero and increases with new confirmed dispatches
- **AND** Last Run continues showing the previous run's figures while the worker is active

#### Scenario: The current run ends

- **WHEN** a farming run finishes or is stopped after it began
- **THEN** Last Run shows the finished run's result and Current Run returns to zero

## MODIFIED Requirements

### Requirement: Control and monitor an active run

The desktop app SHALL offer cooperative pause and resume, enabled account skips, and a force stop. It SHALL update the console as worker output arrives and refresh the selected farming dashboard view as new estimates are recorded.

#### Scenario: The user pauses and resumes

- **WHEN** the user pauses a running worker
- **THEN** the worker blocks at a pause-aware boundary until resumed

#### Scenario: The user requests an allowed skip while paused

- **WHEN** the user requests a skip supported by the active farming scope
- **THEN** the app posts the request and resumes the worker so it can switch at a safe checkpoint

#### Scenario: The user stops an active farming worker

- **WHEN** the user stops farming and the worker exits
- **THEN** the app clears any pause flag, restores idle controls, shows the ended run's estimates in Last Run, and displays recorded character failures in the log where available

### Requirement: Manage the local Gmail list and progress

The desktop app SHALL show the local signed-in Gmail registry, support adding and removing entries, and let the user change completion marks or reset progress while idle.

#### Scenario: The user selects an instance with an empty registry

- **WHEN** the selected instance has no locally recorded accounts
- **THEN** the app displays the empty registry until the user adds entries or the worker learns identities during account rotation

#### Scenario: The user edits a completion mark

- **WHEN** the user toggles a saved Gmail's farming status while idle
- **THEN** the app saves the farmed or pending status for that instance and refreshes the account list

#### Scenario: The account list shows a shortened Gmail address

- **WHEN** the local registry has a shortened Gmail address linked to a UID
- **THEN** the app displays the address with its trailing `...` and shows the progress associated with that UID
- **AND** the row's displayed position follows the registry's order

#### Scenario: The user resets progress

- **WHEN** the user resets the selected instance's Gmail run while idle
- **THEN** the app clears active run progress, removes the saved run report, clears Current Run and Last Run, and marks accounts pending
- **AND** dated historical estimates remain available

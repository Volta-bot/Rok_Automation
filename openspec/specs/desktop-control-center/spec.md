# Desktop Control Center Specification

## Purpose

Let users select a MuMu instance, configure work, supervise the worker, and manage per-instance account progress.

## Requirements

### Requirement: Select and isolate the instance

The desktop app SHALL list discovered MuMu instances by name and index, require a selected instance for worker actions, and use that instance's account, progress, and report files.

#### Scenario: The user selects another instance while idle

- **WHEN** the user refreshes discovery and selects a different instance
- **THEN** the app checks the connection and refreshes the account list and farming report for that instance
- **AND** instance 0 uses the existing base state paths while other instances use separate directories

#### Scenario: Two windows select the same instance

- **WHEN** one window holds the worker lock and another attempts to start a worker for that instance
- **THEN** the second window reports that the instance is already controlled and declines to start

### Requirement: Start the configured workflow

The desktop app SHALL launch a subprocess for the selected account actions, Gmail-only visit cycle, or diagnostic and display its status and output.

#### Scenario: Farming and Gmail-only cycling are disabled

- **WHEN** Auto Farm Resources and Farm Alliance Resource Node are off and at least one supported optional routine is enabled
- **THEN** the worker runs those routines on the characters in the selected Gmail and RoK scope
- **AND** the worker skips resource searches and all march dispatches

#### Scenario: Farming is disabled and full Gmail switching is selected

- **WHEN** the user starts with Gmail switching enabled and all farming and supported optional routines disabled
- **THEN** the app starts a Gmail-only visit cycle

#### Scenario: A diagnostic is requested while a worker is active

- **WHEN** the user requests a screenshot, screen detection, or a stockpile check during an active run
- **THEN** the app warns the user and declines to start a diagnostic subprocess

### Requirement: Control and monitor an active run

The desktop app SHALL offer cooperative pause and resume, enabled account skips, and a force stop. It SHALL update the console and farming badge as worker output arrives.

#### Scenario: The user pauses and resumes

- **WHEN** the user pauses a running worker
- **THEN** the worker blocks at a pause-aware boundary until resumed

#### Scenario: The user requests an allowed skip while paused

- **WHEN** the user requests a skip supported by the active farming scope
- **THEN** the app posts the request and resumes the worker so it can switch at a safe checkpoint

#### Scenario: The user stops an active farming worker

- **WHEN** the user stops farming and the worker exits
- **THEN** the app clears any pause flag, restores idle controls, and displays the current run's estimated totals and recorded character failures where available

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
- **THEN** the app clears active run progress and removes the saved farming report, clearing the totals badge and marking accounts pending

### Requirement: Expose in-app help

The desktop app SHALL make its built-in help available from the Help control and the F1 key.

#### Scenario: The user requests help

- **WHEN** the user clicks Help or presses F1
- **THEN** the app opens its topic-based guide from the current window

### Requirement: Keep secondary actions in Settings

The Single and Master Controllers SHALL provide a gear Settings menu with the CUDA OCR preference.

#### Scenario: The user opens Settings in the Single Controller

- **WHEN** the user opens the gear Settings menu from the Single Controller header
- **THEN** Quick Tools & Diagnostics contains screenshots, screen detection, stockpile checks, and account skips
- **AND** Test Actions contains the standalone tests for supported optional routines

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

### Requirement: Select Gmail and RoK rotation independently

The desktop app SHALL offer checked-by-default **Switch Gmail Accounts** and **Switch RoK Accounts** options and use both to select the farming scope for Start Automation.

#### Scenario: The user starts farming

- **WHEN** the user starts farming with any combination of the switches
- **THEN** the worker receives that combination and active skip controls use the selected scope

#### Scenario: The user starts with a quick farming action

- **WHEN** the user chooses Farm This Gmail Only or Farm This RoK Account Only
- **THEN** the worker uses the scope named on the button and the checkbox selections stay in place

#### Scenario: The user reviews saved Gmail farming progress

- **WHEN** the user selects only Gmail switching for farming or runs that scope
- **THEN** the account list shows the Gmail completion marks for that scope

### Requirement: Expose the VIP material chest purchase option

The desktop app SHALL offer an initially unchecked Buy VIP Material Chests option in Additional Automation Options and pass its value to the farming worker for the selected MuMu instance.

#### Scenario: The user enables buying for one instance

- **WHEN** the user checks Buy VIP Material Chests and starts farming on the selected instance
- **THEN** its worker enables purchases at the post-farming City checkpoint
- **AND** workers for other instances use their own settings

#### Scenario: The user leaves buying unchecked

- **WHEN** the user starts farming with Buy VIP Material Chests unchecked
- **THEN** the worker leaves the VIP purchase routine disabled

### Requirement: Test the VIP Shop on the current character

The desktop app SHALL provide a Test VIP Shop action that runs the actual purchase routine for the current character on the selected MuMu instance.

#### Scenario: The selected instance is idle

- **WHEN** the user selects an idle MuMu instance and clicks Test VIP Shop
- **THEN** the worker runs the purchase and shop cleanup for the current character even with the farming option unchecked
- **AND** the app reports the outcome without running farming or switching accounts

#### Scenario: A worker is already active

- **WHEN** an active worker already controls the selected instance
- **THEN** the app reports that the instance is busy and starts no second worker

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

### Requirement: Expose in-app help

The desktop app SHALL make its built-in help available from the Help control and the F1 key.

#### Scenario: The user requests help

- **WHEN** the user clicks Help or presses F1
- **THEN** the app opens its topic-based guide from the current window

### Requirement: Keep secondary actions in Settings

The Single and Master Controllers SHALL open a dedicated Settings window from the gear button. Settings SHALL group global preferences, preset loading, and available secondary actions with clear labels. Preferences and preset loading SHALL be global settings shared across all instances and both controllers, while actions such as diagnostics, tests, and account skips SHALL act on the selected instance.

#### Scenario: The user opens Settings in the Single Controller

- **WHEN** the user clicks the gear button in the Single Controller header
- **THEN** Preferences includes automatic game restart, Save Error PNGs, and the CUDA OCR preference
- **AND** those preferences are global settings shared across all instances
- **AND** Quick Tools & Diagnostics includes screenshots, screen detection, stockpile checks, and account skips
- **AND** Test Actions includes the standalone tests for supported optional routines

#### Scenario: The user opens Settings in the Master Controller

- **WHEN** the user clicks the gear button in the Master Controller header
- **THEN** Preferences exposes the same global settings for all farming workers, including Save Error PNGs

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

The desktop app SHALL provide a VIP Shop action in Settings → Test Actions that runs the actual purchase routine for the current character on the selected MuMu instance.

#### Scenario: The selected instance is idle

- **WHEN** the user selects an idle MuMu instance and clicks VIP Shop in Test Actions
- **THEN** the worker runs the purchase and shop cleanup for the current character even with the farming option unchecked
- **AND** the app reports the outcome without running farming or switching accounts

#### Scenario: A worker is already active

- **WHEN** an active worker already controls the selected instance
- **THEN** the app reports that the instance is busy and starts no second worker

### Requirement: Configure a resource override in the Single Controller

The Single Controller SHALL show an initially unchecked **Override Resource** checkbox and a dropdown for Gold, Stone, Food, and Wood under **Core Farming Options**.

#### Scenario: Start with an active override

- **WHEN** the user checks Override Resource, selects Wood, and starts with Auto Farm Resources enabled
- **THEN** the worker searches Wood first for each character in the scope of the chosen start action and uses the stockpile-based fallback if no usable Wood node is available
- **AND** the same override applies to Start Automation and both quick farming actions

#### Scenario: Start with Override Resource unchecked

- **WHEN** the user starts with Override Resource unchecked
- **THEN** normal farming uses automatic resource selection regardless of the value in the dropdown

#### Scenario: Start with Auto Farm Resources disabled

- **WHEN** the user starts with Auto Farm Resources disabled and Override Resource checked
- **THEN** the override does not enable normal resource farming

#### Scenario: Edit the selection after startup

- **WHEN** the user changes the override checkbox or dropdown after starting a run
- **THEN** the change applies from the next start

### Requirement: Expose the event pumpkin collection option

The Single Controller and Master Controller SHALL offer an initially unchecked Collect Event Pumpkin checkbox in Additional Automation Options. The Single Controller SHALL pass the setting to its own worker, and the Master Controller SHALL apply its selected value to each selected instance.

#### Scenario: Start with pumpkin collection enabled

- **WHEN** the user enables Collect Event Pumpkin and starts either controller
- **THEN** the worker for each selected instance receives the enabled setting, including when farming is disabled

#### Scenario: Change pumpkin collection during a run

- **WHEN** the user toggles Collect Event Pumpkin in an instance's Single Controller
- **THEN** that instance uses the updated setting at its next City chores checkpoint

### Requirement: Present a dedicated monitoring workspace

The Single Controller SHALL use dark graphite surfaces with blue and teal accents, rounded surfaces, labeled icons, and a persistent run toolbar. The toolbar SHALL distinguish its enabled Pause and Stop actions with yellow and red fills respectively. It SHALL open to Automation Options when launched directly and to Live Log when opened by Master. The interface SHALL convey status with readable text and support keyboard navigation between views and controls.

#### Scenario: The user opens the Single Controller directly

- **WHEN** the user opens the Single Controller directly
- **THEN** Automation Options is selected and emulator status, run controls, and the farming dashboard are visible
- **AND** Help and Settings remain accessible from the header

#### Scenario: The user starts automation or launches from Master

- **WHEN** the user invokes Start in Single Controller or Master opens a Single Controller to start farming
- **THEN** Single Controller selects Live Log so startup output is visible

#### Scenario: The user views the Live Log at the startup window size

- **WHEN** the Single Controller opens directly or through Master
- **THEN** it requests a 1280×900 window at standard DPI and scales it for the display, capping it at 90% of the screen width and height
- **AND** the Live Log uses 14-point monospace text for the output

#### Scenario: The user configures a run

- **WHEN** the user opens Automation Options with the keyboard or mouse
- **THEN** core options, additional routines, and quick farming scopes are available
- **AND** switching views preserves option values, the live log, and any active run

#### Scenario: The user checks signed-in accounts

- **WHEN** the user opens Live Log
- **THEN** a collapsible Signed-in accounts panel appears above the log and provides the selected instance's account list and progress controls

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

### Requirement: Configure the farming restart threshold

The Master and Single Controllers SHALL expose a **Farming Restart Threshold (%)** beside **Estimate Farming Time** under **Settings → Preferences**. The controllers SHALL share the saved setting, accept whole percentages from 0 to 99, and default to 90% when the setting is missing.

#### Scenario: The user saves the threshold in either controller

- **WHEN** the user saves 75% in one controller and opens or refocuses Settings in the other
- **THEN** both controllers display 75%, including after the app is restarted

#### Scenario: The user enters an invalid threshold

- **WHEN** the user enters text, a fraction, or a value outside the allowed range
- **THEN** Settings explains the accepted range and preserves the previous saved value

#### Scenario: The threshold changes during farming

- **WHEN** the user changes the threshold after a run starts
- **THEN** that run uses the threshold saved at launch and the next run uses the new value

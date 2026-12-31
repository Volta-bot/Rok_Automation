# Master Controller Specification

## Purpose

Start automation on a chosen set of MuMu instances with shared options while keeping each instance's worker and account state isolated.

## Requirements

### Requirement: Select instances and shared farming options

The Master Controller SHALL open on Launch Options in a window that uses the Single Controller's dark theme. Its Instances view SHALL show a MuMu checklist and startup status. Start remains accessible in both views. Account lists and worker consoles SHALL remain in the Single Controllers.

#### Scenario: Discover configured instances

- **WHEN** the Master Controller discovers MuMu instances
- **THEN** it lists running and stopped instances by name and index, with each newly discovered instance checked by default

#### Scenario: Start with customized options

- **WHEN** the user changes options and clicks Start
- **THEN** every selected instance receives the same snapshot of those options, including the forge material and Buy VIP Material Chests
- **AND** unchecked instances are left alone

#### Scenario: Review instances while changing launch settings

- **WHEN** the user switches between the instance list and Launch Options with the keyboard or mouse
- **THEN** instance selections and option values remain in place, and startup status continues to update

### Requirement: Launch and start the selected controllers

The Master Controller SHALL open and bind a Single Controller to each selected MuMu instance and start stopped emulators. It SHALL launch Rise of Kingdoms after Android boots and invoke the Single Controller's normal Start action once a fresh frame confirms the City or World Map view.

#### Scenario: Start two selected instances

- **WHEN** two selected instances complete Android and game startup
- **THEN** each has a Single Controller connected to its own instance and running with the selected settings
- **AND** Master closes after both workers confirm startup and their Single Controllers stay open

#### Scenario: Start an already running instance

- **WHEN** a selected emulator is already running
- **THEN** startup uses that emulator without restarting it

#### Scenario: A MuMu ad blocks startup

- **WHEN** the Android launcher or game shows a recognized MuMu ad during startup
- **THEN** startup taps the verified close control and checks a fresh frame before continuing

#### Scenario: The game is still loading

- **WHEN** the game opens but the City or World Map view is unavailable
- **THEN** startup checks fresh frames up to a deadline and reports a game readiness timeout if the view stays unavailable

#### Scenario: Startup fails for one instance

- **WHEN** an instance is busy, times out, cannot open the game, or its worker fails to confirm startup
- **THEN** the Master Controller reports the issue beside that instance and continues starting the other selected instances
- **AND** Master stays open so the user can review startup status

#### Scenario: MuMuManager temporarily fails to initialize

- **WHEN** MuMuManager reports an emulator API initialization failure
- **THEN** the Master Controller retries the affected instance with bounded backoff
- **AND** other selected instances can continue booting during the retry delays

#### Scenario: Close the Master Controller

- **WHEN** the user closes the Master Controller with launched Single Controllers open
- **THEN** the Single Controllers continue and close independently

### Requirement: Provide a Windows batch launcher

The application SHALL provide a batch file that starts the Master Controller from the source checkout.

#### Scenario: Launch by double-clicking

- **WHEN** the user opens the master batch file
- **THEN** the Master Controller opens on Launch Options and discovers the MuMu instances for the Instances checklist

### Requirement: Share the resource override across selected instances

The Master Controller SHALL show the **Override Resource** checkbox and resource dropdown under **Core Farming Options**, with the same choices and defaults as the Single Controller.

#### Scenario: Start multiple selected controllers with an override

- **WHEN** the user enables Auto Farm Resources and Override Resource, selects Stone, and clicks Start
- **THEN** the Master Controller snapshots both override controls and each checked instance searches Stone first, using its own character's stockpiles if no usable Stone node is available
- **AND** unchecked instances are left alone

#### Scenario: Start with Override Resource unchecked

- **WHEN** the user starts selected instances with Override Resource unchecked
- **THEN** each selected instance starts with automatic resource selection regardless of prior Single Controller settings

### Requirement: Show combined MuMu farming estimates

The Master Controller SHALL show a dashboard with combined Food, Wood, Stone, Gold, and total estimated yield. It SHALL provide Current Run, Last Run, past week, past month, past year, and all recorded time as selectable views. Current Run SHALL be selected by default.

#### Scenario: Multiple MuMu instances farm concurrently

- **WHEN** multiple discovered MuMu instances have farming reports
- **THEN** Current Run combines the active runs' new dispatches and Last Run combines the latest ended runs
- **AND** each instance's saved report contributes once

#### Scenario: The user views historical totals

- **WHEN** the user selects past week, past month, past year, or all recorded time
- **THEN** the dashboard combines qualifying records from all locally tracked MuMu instances, including stopped and previously discovered instances
- **AND** the dashboard shows the date from which local history is available, or an empty state if recording has yet to begin
- **AND** checking or unchecking a MuMu instance changes launch selection while its dashboard contribution stays the same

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

### Requirement: Apply farming presets to Master launch options

The Master Controller SHALL show a **Settings Preset** dropdown above both farming option sections in Launch Options. It SHALL use the Single Controller's preset library and support the same save, overwrite, and rename actions. Selecting a preset SHALL immediately fill the Master launch form with its saved farming options.

#### Scenario: Reuse a preset from either controller

- **WHEN** the user opens the dropdown after saving or renaming a preset in another controller window
- **THEN** the dropdown reflects the shared library and the launch form retains its current options until the user chooses a preset

#### Scenario: Launch selected instances with a preset

- **WHEN** the user applies a preset in Master and then clicks **Start selected**
- **THEN** the selected instances receive the current launch options, including any edits made after applying the preset
- **AND** applying the preset itself preserves instance selections, general preferences, and options in already running Single Controllers

### Requirement: Use shared automatic loading in Master Controller

Master Controller Settings SHALL use the same **Preset Loading** configuration and schedule editor as Single Controller. Scheduled loading SHALL use the shared weekly windows, default preset, and mutual exclusion with startup loading. Master SHALL snapshot the resolved options once for the checked instances.

#### Scenario: Open Master Controller with startup loading enabled

- **WHEN** the user opens Master with an available startup preset selected and automatic loading enabled
- **THEN** Launch Options shows that preset and its saved farming options for the next explicit start

#### Scenario: Use the time window when starting checked instances

- **WHEN** timed loading is enabled and the user clicks **Start selected** during a saved window
- **THEN** Master uses that window's preset for the launch and every checked instance receives the same snapshot even if it finishes booting after the window ends

#### Scenario: Start checked instances outside the schedule windows

- **WHEN** timed loading is enabled with a saved default preset and the user clicks **Start selected** outside every configured window
- **THEN** Master uses the default preset for the launch and every checked instance receives the same snapshot even if a window starts during boot

#### Scenario: Open Master Controller with timed loading enabled

- **WHEN** the user opens Master with timed loading enabled and a saved schedule
- **THEN** Launch Options shows the preset for the current window or the default preset outside every window

#### Scenario: Reopen the schedule editor in another controller

- **WHEN** the user saves the schedule from Master or Single Controller and opens the editor from the other controller
- **THEN** it shows the same sorted windows and default selection

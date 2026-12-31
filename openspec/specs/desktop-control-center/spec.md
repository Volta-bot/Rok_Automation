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

Both controllers SHALL open Settings from the gear button and group preferences, preset loading, and secondary actions with clear labels. They SHALL use one configuration file for global preferences, preset loading, and saved farming presets. Diagnostics, tests, and account skips SHALL act on the selected instance.

#### Scenario: The user opens Settings in the Single Controller

- **WHEN** the user clicks the gear button in the Single Controller header
- **THEN** Preferences includes automatic game restart, Save Error PNGs, the CUDA OCR preference, and Link with emulator
- **AND** Link with emulator is off until the user enables it
- **AND** Quick Tools & Diagnostics includes screenshots, screen detection, stockpile checks, and account skips
- **AND** Test Actions includes the standalone tests for supported optional routines

#### Scenario: The user opens Settings in the Master Controller

- **WHEN** the user clicks the gear button in the Master Controller header
- **THEN** Preferences exposes the shared settings, including Save Error PNGs and Link with emulator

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

#### Scenario: The user changes Link with emulator

- **WHEN** the user enables or disables Link with emulator in either controller
- **THEN** the shared preference is persisted and applies to open and future Single Controllers and their respective MuMu instances

#### Scenario: The user upgrades with existing settings

- **WHEN** an installation with saved presets, preset loading options, or legacy preference flags opens Settings
- **THEN** both controllers use the existing values
- **AND** the next save stores those values in the shared configuration file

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

### Requirement: Apply a named farming preset from Automation Options

The Single Controller SHALL place a read-only **Settings Preset** dropdown above **Core Farming Options** and **Additional Automation Options**. Selecting a saved name SHALL apply its saved options immediately. Presets SHALL contain only the checkboxes in those sections and the selected Override Resource and Auto Forge Material values, including when those checkboxes are off.

#### Scenario: Switch between different farming setups

- **GIVEN** two presets with different farming options and dropdown values
- **WHEN** the user selects a different preset using the mouse or keyboard
- **THEN** both sections immediately show the selected preset's values, replacing unsaved edits to those options
- **AND** emulator selection, account data and progress, and preferences outside those sections retain their current values
- **AND** the selection starts no run and invokes no quick farming action

#### Scenario: Select a preset during a run

- **WHEN** the user selects a preset in the Single Controller during a run
- **THEN** the changed options take effect at the same checkpoints or next start as equivalent manual edits

#### Scenario: Open a Single Controller with saved presets available

- **WHEN** the user opens a Single Controller with automatic startup loading off or without a saved startup choice
- **THEN** the saved names are available for selection and the form starts with its regular initial or launch-provided options

### Requirement: Configure automatic preset loading

Settings SHALL expose mutually exclusive startup and timed loading in a **Preset Loading** tab shared with Master. The timed section SHALL provide an **Edit time window** button as its only schedule editor control. Both modes SHALL remain selectable when a saved preset exists, and their assigned presets SHALL follow renames.

#### Scenario: Open a standalone Single Controller with startup loading enabled

- **WHEN** the user opens a standalone Single Controller with an available startup preset selected and automatic loading enabled
- **THEN** the form shows that preset and its saved farming options before the user starts automation

#### Scenario: Open a Single Controller from Master

- **WHEN** Master opens a Single Controller and passes it launch options
- **THEN** the Single Controller starts with the options passed by Master

#### Scenario: Start within a time window

- **WHEN** timed loading is enabled and a standalone Single Controller opens or the user starts farming within a saved window
- **THEN** the controller loads that window's preset and preserves subsequent form edits on starts within the same occurrence
- **AND** the controller treats the start time as inclusive and the end time as exclusive, including for ranges across midnight
- **AND** an overnight window continues into the next day based on its selected start day

#### Scenario: Start after the time window ends

- **GIVEN** a schedule with a saved default preset
- **WHEN** a later farm starts in a different window or outside every window
- **THEN** the controller loads the preset for the new window or the default preset, respectively
- **AND** an in-progress farm continues with its current settings

#### Scenario: Enable timed loading for a new schedule

- **WHEN** the user enables timed loading before selecting a default preset
- **THEN** Settings opens the schedule editor and enables timed loading only after a valid save
- **AND** a successful enable turns startup loading off, while cancellation preserves the previous mode

#### Scenario: Open or start outside every window

- **WHEN** timed loading is enabled with a saved default and a standalone Single Controller opens or a farm starts outside every window
- **THEN** the controller uses the default preset, including when there are zero windows
- **AND** subsequent starts in the same uninterrupted gap preserve edits to the form

#### Scenario: Open an installation with the previous timed setting

- **WHEN** the app reads an existing single-window timed setting
- **THEN** a valid saved window is available in the editor with its original times, preset, and enabled state
- **AND** existing automatic behavior continues until the user chooses and saves a default preset

### Requirement: Save and rename named farming presets

The Single Controller SHALL let users save the current options as a new named preset, explicitly overwrite the selected preset with the current options, and rename the selected preset while keeping its saved options. Saved presets SHALL remain available across app restarts and in other Single and Master Controller windows in the same installation.

#### Scenario: Save current options as a new preset

- **WHEN** the user enters a valid, unused name in **Save as New**
- **THEN** the current farming options are saved under that name and the new preset is selected
- **AND** any previously selected preset retains its saved values

#### Scenario: Edit a selected preset and overwrite it

- **WHEN** the user changes farming options after selecting a preset
- **THEN** the form shows the edits and the selected preset keeps its saved values until the user chooses **Overwrite**
- **AND** after a successful overwrite, selecting that preset restores the newly saved values

#### Scenario: Rename a preset while the form has unsaved edits

- **WHEN** the user renames the selected preset to a valid, unused name while the form differs from the saved options
- **THEN** the dropdown shows the new name as selected and the current form edits stay visible
- **AND** the renamed preset retains the values that were saved before the rename

#### Scenario: Start with no saved presets or no selection

- **WHEN** the preset library is empty or no saved preset is selected
- **THEN** the user can use **Save as New** and the **Overwrite** and **Rename** actions are unavailable

#### Scenario: Reject an invalid name or a failed save

- **WHEN** the user enters a blank name, enters a name already used by another preset after trimming and case-insensitive comparison, or the app cannot persist a change
- **THEN** the app reports the issue and preserves the previous saved presets and current form values

### Requirement: Edit a timed preset schedule

The **Edit time window** button SHALL open an editor styled like the rest of Settings. The editor SHALL support adding, editing, and deleting windows with local 24-hour hour and minute dropdowns, one or more selected weekdays, and an existing preset. It SHALL display windows in ascending start-time order and provide a permanent **Default preset** selector.

#### Scenario: Add, edit, and remove schedule entries

- **WHEN** the user adds a window, edits its times, days, or preset, or removes it and saves a valid schedule
- **THEN** the changed entries are saved for both controllers and rows are displayed from earliest to latest start time
- **AND** deleting a row removes its schedule entry and leaves the saved farming preset available in the library

#### Scenario: Choose multiple weekdays

- **WHEN** the user saves a window with multiple days selected
- **THEN** that window starts on each selected day and the editor shows those days on the same row
- **AND** existing windows without a saved day selection repeat every day

#### Scenario: Change the default selection

- **WHEN** the user selects a different saved preset in the **Default preset** row and saves
- **THEN** that preset becomes the fallback for uncovered times
- **AND** the default row has no delete action and remains present even when all timed rows have been removed

#### Scenario: Use the editor with the mouse or keyboard

- **WHEN** the user opens the editor
- **THEN** common actions use recognizable add, edit, and delete icons with keyboard focus and discoverable names
- **AND** actions that need a clear label, including **Save** and **Cancel**, have visible text

#### Scenario: Cancel or fail to save

- **WHEN** the user cancels the editor or the app cannot persist a change
- **THEN** the last saved schedule remains in effect
- **AND** on a save failure the editor reports the problem and keeps the draft available

### Requirement: Validate timed preset schedules

A schedule saved in the editor SHALL contain a default preset from the existing library and valid windows of nonzero duration on at least one weekday. Scheduled occurrences SHALL NOT overlap. A window SHALL reference an existing saved preset. A window ending earlier than it starts SHALL continue into the next day.

#### Scenario: Reject intersecting windows

- **WHEN** a new or edited window overlaps an existing occurrence, including after midnight or across the week boundary
- **THEN** the editor identifies the conflict and keeps the last saved schedule in effect

#### Scenario: Accept adjacent windows

- **WHEN** one window ends exactly when another starts
- **THEN** the editor accepts both and the latter window applies at the shared boundary

#### Scenario: Use the same hours on different days

- **WHEN** two windows use the same time range on different weekdays and their occurrences do not intersect
- **THEN** the editor accepts both windows

#### Scenario: Reject incomplete or invalid input

- **WHEN** a time is incomplete, a window's start and end are equal, no day is selected, or a selected preset is unavailable
- **THEN** the editor identifies the affected selection or window and the saved schedule is preserved

### Requirement: Link a Single Controller to its emulator

With Link with emulator enabled, a Single Controller SHALL link only to its selected MuMu instance. The Master Controller SHALL retain its independent close behavior.

#### Scenario: The user closes a linked controller

- **WHEN** the user closes a Single Controller with an emulator selected and accepts any active-run confirmation
- **THEN** the controller stops its active worker and shuts down only the selected emulator if it is running
- **AND** it reports any emulator shutdown failure before exiting

#### Scenario: The user closes a linked emulator

- **WHEN** an enabled Single Controller observes its selected emulator transition from running to stopped
- **THEN** it closes automatically and runs the worker and session cleanup

#### Scenario: A selected emulator has yet to start or its state is unavailable

- **WHEN** a Single Controller selects a stopped emulator or MuMu Manager cannot determine its state
- **THEN** the controller stays open

#### Scenario: The link is disabled or no emulator is selected

- **WHEN** either window closes and the link is disabled or the Single Controller has no selection
- **THEN** the windows close independently

#### Scenario: The Master Controller closes

- **WHEN** the Master Controller closes manually or after starting its Single Controllers
- **THEN** it leaves those controllers and their emulators running

### Requirement: Arm a one-shot Auto Farm Timer

The standalone Single Controller SHALL offer one countdown for the selected MuMu instance while the controller is idle. Its persistent run controls SHALL show the timer in `HH:MM:SS` with adjacent **Start** and **Set timer** buttons. **Start** SHALL be greyed out until a duration is set and SHALL change to **Stop** while the countdown is active.

#### Scenario: Show the timer when no duration is set

- **WHEN** the standalone controller opens with no duration set or the user clears the timer
- **THEN** the display reads `00:00:00`, **Start** is greyed out, and **Set timer** can open the timer editor

#### Scenario: Start a configured countdown

- **WHEN** the user starts a timer with a positive duration and an idle, selected instance
- **THEN** the display counts down from that duration in `HH:MM:SS` and the toggle reads **Stop**
- **AND** expiry makes one launch attempt and returns the toggle to **Start**

#### Scenario: Stop and restart a countdown

- **WHEN** the user presses **Stop** during the countdown
- **THEN** the timer cancels its launch attempt, shows the configured duration, and returns to **Start**
- **AND** pressing **Start** again begins a full countdown from the configured duration

#### Scenario: View Master or a Single Controller opened by Master

- **WHEN** the user opens Master Controller or a Single Controller launched by Master
- **THEN** its run controls omit the Auto Farm Timer

### Requirement: Edit an Auto Farm Timer duration

**Set timer** SHALL open a compact dialog styled like the Single Controller, with labeled **Hours**, **Minutes**, and **Seconds** inputs and a single action button below them. The button SHALL show **Start timer** for a new or edited duration and **Clear timer** when the inputs match a configured duration.

#### Scenario: Set or replace a countdown

- **WHEN** the user chooses hours, minutes, and seconds and clicks **Start timer** with a positive valid duration and an idle, selected instance
- **THEN** the dialog closes and the selected duration starts immediately as the only active countdown

#### Scenario: Clear a configured timer

- **WHEN** the user opens **Set timer** with a duration configured and clicks **Clear timer**
- **THEN** the dialog closes, any pending countdown is canceled, and the configured duration is removed

#### Scenario: Reject an invalid duration or unavailable start

- **WHEN** the user clicks **Start timer** with blank or malformed input, a zero duration, minutes or seconds outside `00`–`59`, an active worker, or no selected instance
- **THEN** the dialog stays open and identifies the problem beside the inputs or action
- **AND** any previously configured or pending timer is preserved

#### Scenario: Use or dismiss the editor with the keyboard

- **WHEN** the user opens **Set timer** and navigates with the keyboard
- **THEN** focus starts in **Hours** and moves through **Minutes**, **Seconds**, and the action in that order with visible focus indicators
- **AND** Escape closes the dialog, discards unsubmitted edits, and returns focus to **Set timer**

### Requirement: Cancel a pending Auto Farm Timer

The standalone Single Controller SHALL cancel an armed timer immediately when the user stops or clears it, invokes a manual automation start, changes the selected instance, or closes the controller. A canceled countdown SHALL never launch a worker.

#### Scenario: Start manually before expiry

- **WHEN** the countdown is active and the user invokes **Start automation**, **Farm This Gmail Only**, or **Farm This RoK Account Only**
- **THEN** the countdown cancels before the manual launch checks begin
- **AND** the manual start follows its usual workflow

#### Scenario: Cancel, change instance, or close

- **WHEN** the user stops or clears the timer, selects a different MuMu instance, or closes the controller
- **THEN** neither the original instance nor another instance starts from the old timer
- **AND** changing the selected instance or reopening the controller leaves the timer with no duration set

### Requirement: Resolve the saved preset at timer expiry

Immediately before a timed launch, the controller SHALL resolve the current local time using the latest saved weekly preset windows and their default. It SHALL load the resolved preset's saved options and launch through the normal **Start automation** workflow for the armed instance. Arming the timer authorizes this lookup independently of the preset loading mode for manual starts.

#### Scenario: The countdown crosses a window boundary

- **WHEN** the timer is armed in one window and expires at or after the start of another window
- **THEN** the run uses the preset for the window active when the launch is processed, including at an adjacent boundary or inside an overnight window

#### Scenario: No window matches the current time

- **WHEN** the timer expires outside all saved windows and a default preset is configured
- **THEN** the run uses that saved default preset

#### Scenario: Saved settings change during the countdown

- **WHEN** the schedule or the matching preset is saved again after the timer is armed
- **THEN** the timed run uses the current saved schedule and preset values even if the form shows unsaved edits or already displays the same preset name

#### Scenario: The preset cannot be resolved

- **WHEN** the timer expires and the schedule cannot be read or no saved preset resolves for the current time
- **THEN** the controller reports why the timed run could not start and leaves the timer idle

#### Scenario: The instance cannot start a worker

- **WHEN** the timer expires and the instance is unavailable, the controller is busy, the instance lock is held, or startup fails
- **THEN** the controller reports the issue through its usual run feedback and the timer ends after one attempt

### Requirement: Expose the Estimate Farming Time preference

The Master and Single Controllers SHALL display an **Estimate Farming Time** checkbox under **Settings → Preferences**. It SHALL default to off and use one saved global preference shared by all emulator instances and both controllers.

#### Scenario: The user opens either controller's preferences

- **WHEN** no value has been saved for **Estimate Farming Time**
- **THEN** the checkbox is unchecked

#### Scenario: The user changes the preference in one controller

- **WHEN** the user toggles **Estimate Farming Time** in either controller
- **THEN** the other controller shows the saved value when its Settings window next opens or regains focus
- **AND** the saved value persists after closing and reopening the app

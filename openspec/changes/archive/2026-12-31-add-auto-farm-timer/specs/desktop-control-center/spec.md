# Spec Delta

## ADDED Requirements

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

# Spec Delta

## ADDED Requirements

### Requirement: Arm a one-shot Auto Farm Timer

The standalone Single Controller SHALL let the user arm a single countdown for the selected MuMu instance while the controller is idle. The run controls SHALL display the remaining duration and offer cancellation while the timer is armed.

#### Scenario: Set a countdown

- **WHEN** the user arms the timer with a positive `HH:MM:SS` duration and an idle, selected instance
- **THEN** the timer counts down from that duration and makes one launch attempt at expiry
- **AND** a later launch requires the user to arm another timer

#### Scenario: Invalid duration or unavailable run controls

- **WHEN** the duration is empty, malformed, or zero, or the controller has an active worker or no selected instance
- **THEN** the timer cannot be armed and the controller indicates why

#### Scenario: View Master or a Single Controller opened by Master

- **WHEN** the user opens Master Controller or a Single Controller launched by Master
- **THEN** its run controls omit the Auto Farm Timer

### Requirement: Cancel a pending Auto Farm Timer

The standalone Single Controller SHALL cancel an armed timer when the user cancels it, invokes a manual automation start, changes the selected instance, or closes the controller. A canceled timer SHALL be cleared immediately and SHALL never launch a worker.

#### Scenario: Start manually before expiry

- **WHEN** the countdown is active and the user invokes **Start automation**, **Farm This Gmail Only**, or **Farm This RoK Account Only**
- **THEN** the countdown cancels before the manual launch checks begin
- **AND** the manual start follows its usual workflow

#### Scenario: Cancel, change instance, or close

- **WHEN** the user cancels the timer, selects a different MuMu instance, or closes the controller
- **THEN** neither the original instance nor another instance starts from the old timer
- **AND** reopening the controller starts with the timer idle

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

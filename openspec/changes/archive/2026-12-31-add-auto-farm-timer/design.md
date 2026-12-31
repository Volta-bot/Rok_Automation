# Design

## Context

The standalone Single Controller sends **Start automation** and both quick farming actions through `ROKAutomationApp.start_automation`. The shared preset store holds a weekly `TimedSchedule`, and `occurrence_at` already handles day selection, overnight windows, adjacent boundaries, and the default. For manual starts, `FarmingPresetControls.load_automatically` honors the configured loading mode and preserves edits within the same schedule occurrence. Timer starts need a fresh application of the saved preset even in that occurrence.

## Goals / Non-Goals

- Keep one pending countdown tied to the standalone window and the selected emulator instance.
- Reuse schedule resolution, preset application, and the normal worker launch and log paths.

## Layout and interaction

Place a compact second row inside the existing run-control card so the timer stays visible in **Automation Options** and **Live Log**. Group the readout with its controls and reserve space for both toggle labels so ticking and state changes keep the buttons in place.

```text
[ Start automation ]  [ Pause ]  [ Stop ]              Idle
Auto Farm Timer   00:00:00   [ Start ]  [ Set timer ]
```

Reuse the workspace button style for the timer actions and the app's muted disabled state for **Start**. The **Start** and **Stop** labels convey the timer state directly. The normal run controls keep their existing visual hierarchy. Use the app's body font across the timer row, center the readout in a fixed-width column, and show the configured duration whenever the countdown is idle.

Open a small branded dialog titled **Set timer**. Use the same dark card surface, text styles, spacing, and focus treatment as the preset schedule editor. Set **Hours**, **Minutes**, and **Seconds** side by side above the dialog's single action. Prefill the configured duration or zeros. Focus **Hours** on opening, follow visual order with Tab, and restore focus to **Set timer** when the dialog closes. Show input feedback beside the fields and keep the draft available for correction.

```text
Set timer

Hours       Minutes     Seconds
[ 00  ↕ ]   [ 30  ↕ ]   [ 00  ↕ ]

                        [ Start timer ]
```

Show **Clear timer** in the same button position when the fields match a configured duration. Editing a value brings back **Start timer**. Starting a valid edit replaces the current countdown. **Stop** keeps the configured duration for a later restart, and **Clear timer** resets the readout and disables **Start**. A successful edit or clear closes the dialog.

## Decisions

- **Use the Tk event loop for countdown and launch.** Keep the configured duration separate from the active deadline. Use an elapsed-time clock and recompute `HH:MM:SS` from the deadline on each update to avoid drift. Use the current local wall clock when processing expiry to resolve the preset.
- **Order expiry and manual starts on the same event loop.** Manual farming actions cancel the countdown before their usual launch checks. Use the cancellation path when the instance changes or the window commits to closing and discard the configured duration in those cases. Clear the active deadline before attempting the timed start and check that each callback still belongs to the armed countdown. Dismiss an open editor at expiry so the normal launch can show Live Log.
- **Resolve a fresh preset through the existing controls.** Add a timer-specific path in `FarmingPresetControls` that reads the store at expiry, calls `TimedSchedule.occurrence_at`, and applies the saved options via the existing preset application code. An explicit timer start uses the saved schedule regardless of which loading mode is enabled for ordinary starts. Route timer and manual launches through distinct preset preparation steps in `start_automation` so the regular loader's same-occurrence optimization cannot override timed settings.
- **Use the standalone launch path.** A timer launch uses the ordinary full run action and lets the resolved preset select account switching and enabled routines. Instance validation, lock checks, startup, Live Log, and session reporting follow the existing workflow. Report the resolved preset name when starting and surface lookup and startup failures in the timer status or Live Log.

## Risks / Trade-offs

- **The preset store changes or becomes unreadable during the delay** → Read one current snapshot at expiry and report any lookup failure before launching a worker. A legacy window without a default can still resolve within that window.
- **Another operation is active at expiry** → Check the controller's run state and use the existing instance lock. End the one-shot timer and leave the user with the normal busy or startup diagnostic.
- **The window is minimized or delayed by Tk** → Process expiry on the next available callback and choose the schedule for the local time at that callback.

## Migration Plan

The timer's state lives in the standalone controller window. Existing installations use their saved presets and windows through the current store reader.

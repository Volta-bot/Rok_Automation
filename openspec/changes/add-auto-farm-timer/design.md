# Design

## Context

The standalone Single Controller sends **Start automation** and both quick farming actions through `ROKAutomationApp.start_automation`. The shared preset store holds a weekly `TimedSchedule`, and `occurrence_at` already handles day selection, overnight windows, adjacent boundaries, and the default. For manual starts, `FarmingPresetControls.load_automatically` honors the configured loading mode and preserves edits within the same schedule occurrence. Timer starts need a fresh application of the saved preset even in that occurrence.

## Goals / Non-Goals

- Keep one pending countdown tied to the standalone window and the selected emulator instance.
- Reuse schedule resolution, preset application, and the normal worker launch and log paths.

## Decisions

- **Use the Tk event loop for countdown and launch.** A timer control in the persistent run controls accepts a positive duration and displays the remaining time alongside **Cancel timer**. Store the deadline using an elapsed-time clock and recompute the remaining time on each update so UI delays and wall-clock changes do not accumulate drift. Use the current local wall clock when processing expiry to resolve the preset.
- **Order expiry and manual starts on the same event loop.** Manual farming actions clear the countdown before their usual launch checks. Use the same cancellation path when the instance changes or the window commits to closing. Clear the current timer before attempting the timed start and check that each callback still belongs to the armed countdown. This keeps an old callback from affecting a newly armed timer.
- **Resolve a fresh preset through the existing controls.** Add a timer-specific path in `FarmingPresetControls` that reads the store at expiry, calls `TimedSchedule.occurrence_at`, and applies the saved options via the existing preset application code. An explicit timer start uses the saved schedule regardless of which loading mode is enabled for ordinary starts. Route timer and manual launches through distinct preset preparation steps in `start_automation` so the regular loader's same-occurrence optimization cannot override timed settings.
- **Use the standalone launch path.** A timer launch uses the ordinary full run action and lets the resolved preset select account switching and enabled routines. Instance validation, lock checks, startup, Live Log, and session reporting follow the existing workflow. Report the resolved preset name when starting and surface lookup and startup failures in the timer status or Live Log.

## Risks / Trade-offs

- **The preset store changes or becomes unreadable during the delay** → Read one current snapshot at expiry and report any lookup failure before launching a worker. A legacy window without a default can still resolve within that window.
- **Another operation is active at expiry** → Check the controller's run state and use the existing instance lock. End the one-shot timer and leave the user with the normal busy or startup diagnostic.
- **The window is minimized or delayed by Tk** → Process expiry on the next available callback and choose the schedule for the local time at that callback.

## Migration Plan

The timer's state lives in the standalone controller window. Existing installations use their saved presets and windows through the current store reader.

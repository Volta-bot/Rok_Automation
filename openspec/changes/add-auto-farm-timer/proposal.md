# Proposal

## Why

Users who want to farm again after a delay currently have to return to ROKauto and start the run themselves. The correct preset may change during that delay as the local time crosses into a different preset window.

## What Changes

- Add a one-shot **Auto Farm Timer** to the standalone Single Controller with an `HH:MM:SS` display and a **Start** button that becomes **Stop** during the countdown. **Start** is greyed out until a duration is set.
- Place **Set timer** next to the toggle. It opens a compact dialog in the app's dark theme with **Hours**, **Minutes**, and **Seconds** fields and one action beneath them that shows **Start timer** or **Clear timer**.
- At expiry, resolve the current local time against the latest saved preset schedule and load the matching preset or its saved default. Use those saved options for the normal **Start automation** workflow.
- Cancel the countdown immediately when the user manually starts automation, including from either quick farming action. Cancel it when the controller closes or the selected emulator changes.
- If the run cannot start, show the reason and let the user decide whether to arm another timer.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` gains a one-shot start timer that resolves the scheduled preset at launch.

## Impact

The timer uses the Single Controller run controls, the shared preset store and weekly schedule implemented by `add-settings-presets` and `add-multiple-preset-time-windows`, and the existing standalone worker launch and emulator lock. The farming restart recommendation can inform the duration the user enters.

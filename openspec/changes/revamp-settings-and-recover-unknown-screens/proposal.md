# Proposal

## Why

The Settings dropdown makes preferences and tools hard to scan. Farming can also stop when a menu remains open and its close control cannot be recognized.

## What Changes

- Open Settings in a separate desktop window with clear groups for preferences, diagnostics, and test actions.
- Enable automatic game restart by default when farming stays on an unrecognized screen after normal recovery.
- Resume on the same character after City or World Map is verified and report affected characters in the run summary.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` — present preferences and secondary actions in a dedicated Settings window.
- `resource-farming` — recover a persistent unrecognized screen on the active emulator.
- `session-reporting` — persist and display per-character restart events.

## Impact

Both desktop controllers share the Settings window. The farming worker, ADB game launch, and session report handle recovery on the selected instance.

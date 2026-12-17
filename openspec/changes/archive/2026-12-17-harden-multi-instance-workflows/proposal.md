# Proposal

## Why

Conflicting emulator selections can send taps to a different guest from the captured screen. Direct CLI runs also share saved state, and Master startup can hand off before the game is usable.

## What Changes

- Resolve capture and input to the same MuMu guest and reject conflicting explicit selections.
- Use instance-specific default state for CLI workers and keep the existing paths for instance 0.
- Wait for a verified game HUD before Master startup hands off, and keep ADB fallback available after a renderer cleanup error.
- Consolidate repeated search completion, GUI connection checks, account capture and OCR cleanup, and boolean flags.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `emulator-connection` — consistent instance resolution and startup capture fallback.
- `command-line` — default worker state follows the selected instance.
- `master-controller` — wait for a verified game view before starting a worker.

## Impact

The change affects MuMu selection, CLI state defaults, Master startup, and a few internal helpers. It adds no dependencies or state file migrations.

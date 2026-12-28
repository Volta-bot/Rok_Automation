# Design

## Context

Both desktop modes use the same Settings builder. The Master hosts each Single Controller in a separate Tk window and withdraws its own window after successful startup. The Single Controller already owns worker termination, session cleanup, and cancellation of its Tk callbacks.

## Goals / Non-Goals

Provide a persistent, opt-in preference for Single Controllers and use MuMu Manager to link shutdown in both directions. The link is scoped to desktop window closure. The existing Start and Stop controls continue to operate on automation.

## Decisions

- Store the preference alongside existing global flags. Show the checkbox in the Single Controller's Preferences tab and read the saved value during monitoring and when the window closes.
- Query `MuMuManager.exe info -v <index>` on a background thread and use `is_process_started` as the lifecycle signal. A stopped instance must first be observed running before it can trigger controller closure. Discard pending results when the selection or preference changes.
- Route both close directions through Single Controller cleanup. Manual closure retains the active-run confirmation. Emulator-initiated closure bypasses the confirmation and skips the reciprocal shutdown command.
- After worker cleanup, run `MuMuManager.exe control -v <index> shutdown` through the emulator adapter for a linked manual exit. Keep Tk responsive while the command runs and report failures from the controller before closing it.

## Risks / Trade-offs

Polling introduces a short delay. A failed status query leaves the controller open until MuMu Manager can confirm the process has stopped. The preference defaults to off for existing and new installations.

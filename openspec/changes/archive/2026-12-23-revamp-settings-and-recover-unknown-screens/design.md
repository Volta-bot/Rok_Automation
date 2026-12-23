# Design

## Context

Both Tk controllers currently build a gear menu. The farming worker already rescans for transient screens and tries verified Back and X controls. Game startup is bound to an emulator over ADB, and the session summary persists character action rows for the console and force-stop reporting.

## Goals / Non-Goals

**Goals**
- Share a themed, keyboard-accessible Settings window between the controllers.
- Recover in place so the active farming plan, character identity, and confirmed marches stay in the current worker.

**Non-Goals**
- Keep account rotation and the existing unconfirmed-march handling outside automatic farming-screen recovery.

## Decisions

- Use a nonmodal Tk window with tabs for Preferences, Quick Tools & Diagnostics, and Test Actions. Instance-specific tools belong to the Single Controller. Account-skip and test buttons continue to call the existing handlers.
- Persist the default-on preference with a disable flag. Desktop workers receive its shared path so they can read the current setting even when their normal state directory is instance-specific.
- Extend the existing farming screen observation loop. After normal recovery expires on an unknown screen, restart the game on the worker's bound ADB serial and discard cached screen observations. Verify a fresh City or World Map before returning to the existing farming flow.
- Resolve the active RoK package on the selected device before a force-stop. Reuse the existing launch command and retry behavior without clearing Android app data.
- Extend the existing per-character row with a restart count. Update the interrupted-run report before restarting and use the same character identifiers and console position format as action failures.

## Risks / Trade-offs

- Startup may fail or remain unrecognized. Bound the wait with the existing startup timeout and report the failure with saved progress.
- A scan can briefly be unknown during loading. Keep ordinary rescans, popup dismissal, and the loading wait ahead of a restart.
- Older summaries omit restart counts. Read an absent count as zero.

## Migration Plan

Existing installations enable automatic restart until the user switches it off. There is no manual state migration.

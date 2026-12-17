# Proposal

## Why

Starting several farming sessions requires opening MuMu, launching Rise of Kingdoms, and repeating the same setup in each ROKauto window. The Master Controller should run that startup sequence from one compact window.

## What Changes

- Add a Master Controller with a checked-by-default MuMu instance list, shared farming options, and one Start action.
- Open a Single Controller per selected instance and apply the selected settings before starting its normal automation workflow.
- Add a Windows batch launcher for the Master Controller.

## Capabilities

### New Capabilities

- `master-controller` covers multi-instance selection, emulator and game startup, and handoff to Single Controllers.

### Modified Capabilities

## Impact

The change touches the Tkinter application, MuMu discovery and startup, and the Windows source launchers. Single Controllers use their existing per-instance state and worker lifecycle.

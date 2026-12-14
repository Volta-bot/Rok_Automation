# Design

## Context

The existing single-instance UI owns worker startup, account paths, farming options, and per-instance worker locks. MuMu discovery already reads instance metadata and ADB ports from the installation.

## Decisions

- Open each Single Controller as a separate Tk window with its own instance binding and the existing worker subprocess. A shared event loop lets the Master Controller report startup results and keeps the launched windows usable after the master window closes.
- Share option labels and defaults, capture the master settings once per Start, and copy the values into each Single Controller. The existing normal Start action applies those values to the worker.
- Acquire the existing instance lock before launching the emulator or game. Boot and app launch run in background threads, and the GUI thread handles widgets and worker handoff.
- Serialize MuMuManager launch commands within a batch. Retry emulator API initialization failures with bounded backoff, leaving the launch slot available to other instances between attempts.
- Wait for boot completion on the instance's own loopback ADB endpoint, then resolve and launch the installed Vietnamese or global Rise of Kingdoms activity. Use a short loading delay and the existing farming startup recovery.

## Risks

- Android or the game can take longer to start on some instances. Use a bounded boot wait and report failures by instance.
- A selected instance may already have an active worker. Use the same lock as the Single Controller to protect the active session.

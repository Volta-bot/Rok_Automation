## 1. Settings and lifecycle

- [x] 1.1 Add a persisted Link with emulator preference in Single Controller Settings, disabled by default.
- [x] 1.2 Add MuMu Manager status and shutdown operations for a single instance index.
- [x] 1.3 Link Single Controller shutdown and emulator shutdown in both directions through existing cleanup, preserving Master Controller lifecycle.

## 2. Verification

- [x] 2.1 Add regression coverage for persisted settings, both close directions, instance changes, failed probes, and Master Controller isolation. Run the test suite and validate the OpenSpec change.

## 3. Shared controller configuration

- [x] 3.1 Expose Link with emulator in Master Controller Settings and use one config file for both controllers' preferences, preset loading, and presets. Preserve existing values and verify the shared behavior.

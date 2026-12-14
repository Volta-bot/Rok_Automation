## ADDED Requirements

### Requirement: Use state for the selected instance

A direct CLI worker SHALL default to the same per-instance state directory as the desktop worker. It SHALL honor explicit state overrides.

#### Scenario: A CLI command targets a nonzero instance

- **WHEN** the CLI resolves an instance other than instance 0 by index, serial, saved selection, or discovery
- **THEN** the default account registry, Gmail progress, run summary, and runtime flags and caches use that instance's state directory

#### Scenario: A CLI command targets instance 0

- **WHEN** the CLI resolves instance 0
- **THEN** it uses the existing base state directory by default

#### Scenario: The caller supplies state paths

- **WHEN** the caller supplies `ROK_STATE_DIR`, `--gmail-state`, or `ROK_SESSION_SUMMARY_PATH`
- **THEN** the supplied value takes precedence for the corresponding directory or file, including paths supplied by the desktop launcher

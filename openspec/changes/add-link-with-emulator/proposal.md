# Proposal

## Why

A Single Controller and its MuMu instance currently have to be closed separately. Linking them lets users end the session from either window.

## What Changes

- Add an optional **Link with emulator** preference in both controllers' Settings.
- Store global preferences, preset loading, and saved farming presets in one shared `settings.json` file, carrying over existing values.
- When enabled, closing a Single Controller shuts down its selected MuMu instance. Closing that instance automatically closes the corresponding Single Controller and stops its worker if active.
- Apply the preference to standalone Single Controllers and those opened by the Master Controller. The Master's automatic close remains independent.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` gains the persisted preference and paired shutdown behavior.
- `emulator-connection` gains instance-specific lifecycle queries and shutdown through MuMu Manager.

## Impact

Desktop settings, worker cleanup, and the MuMu adapter are affected. The link defaults to off.

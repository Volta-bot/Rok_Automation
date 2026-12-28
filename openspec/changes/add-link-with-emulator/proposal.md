# Proposal

## Why

A Single Controller and its MuMu instance currently have to be closed separately. Linking them lets users end the session from either window.

## What Changes

- Add an optional **Link with emulator** preference under Single Controller Settings.
- When enabled, closing a Single Controller shuts down its selected MuMu instance. Closing that instance automatically closes the corresponding Single Controller and stops its worker if active.
- Apply the preference to standalone Single Controllers and those opened by the Master Controller. The Master's automatic close remains independent.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` gains the persisted preference and paired shutdown behavior.
- `emulator-connection` gains instance-specific lifecycle queries and shutdown through MuMu Manager.

## Impact

Single Controller settings, worker cleanup, and the MuMu adapter are affected. Existing installations start with the preference off.

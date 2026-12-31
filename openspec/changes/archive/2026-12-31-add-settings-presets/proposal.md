# Proposal

## Why

Switching between farming setups currently means reselecting the same checkboxes and dropdown values by hand. Named presets let users reuse those combinations and intentionally update them as their routines change.

## What Changes

- Add a **Settings Preset** dropdown above both option sections in the Single Controller and Master Controller. Selecting a saved preset immediately fills the current form.
- Provide **Save as New**, **Overwrite**, and **Rename** actions. Edits to the form stay separate from the saved preset until an explicit save.
- Save the farming checkboxes and both material and resource dropdown values in a local library shared by both controllers across app restarts.
- Let both controllers share a **Preset Loading** tab with mutually exclusive options to load a preset at startup or for one local time window.
- Limit saved data to the configurable farming options. Run buttons, the signed-in account list, account progress, emulator selection, and general preferences are outside the preset scope.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` gains named presets for Single Controller automation options.
- `master-controller` gains access to the same presets for configuring the next launch across selected instances.

## Impact

- Single Controller Automation Options and Master Controller Launch Options layouts and option change handling.
- Local preset storage for source and portable launches.
- Regression coverage for storage, immediate selection, and the existing farming option paths.

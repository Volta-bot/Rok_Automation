# Proposal

## Why

The main Start button lets users control Gmail rotation, but RoK character rotation is implicit. Users need independent switches to control which characters receive farming actions.

## What Changes

- Add a checked-by-default **Switch RoK Accounts** option alongside **Switch Gmail Accounts**.
- Support all four combinations when farming is enabled. Gmail-only switching farms the first starred RoK character per Gmail. RoK-only switching farms the starred characters in the current Gmail. With both switches off, the worker farms the active character once.
- Apply the selected account scope to optional routines when resource farming is off. Keep the two quick farm buttons as direct scope overrides and the Gmail visit cycle for runs with no account actions enabled.

## Capabilities

### New Capabilities

### Modified Capabilities

- `account-rotation` covers the four farming scopes and how Gmail-first progress is stored.
- `desktop-control-center` exposes the independent controls and applies them to the worker and skip buttons.
- `command-line` specifies how the existing scope flags combine.

## Impact

The change affects desktop and master-controller options, CLI help, character selection, and Gmail rotation progress. It uses existing game menus and recognition.

# Proposal

## Why

Normal farming uses the governor name and stockpiles to choose a resource. Users who want to farm one specific resource need a way to select it directly and skip reading the governor name for farming.

## What Changes

- Add an **Override Resource** checkbox and resource dropdown under **Core Farming Options** in the Single and Master Controllers.
- When the override is enabled for normal farming, search only the selected resource from level 8 down to level 5 while still checking available march slots.
- Apply the resource selected at startup to every character in the chosen farming scope. Master passes the same selection to each checked instance.
- Skip alliance-node dispatch while the override is active so every gathering march targets the selected resource.

## Capabilities

### New Capabilities

### Modified Capabilities

- `resource-farming` gains exclusive resource selection and safe handling of gathering screens already open at startup.
- `desktop-control-center` gains the checkbox and dropdown in the Single Controller.
- `master-controller` gains the same controls and shares their values with selected instances.
- `command-line` gains the validated worker argument used by both controllers.

## Impact

The change affects the Tkinter farming options, the worker command, and farming startup and search. It uses the existing resource enum, screen recognition, normal march flow, and per-instance worker isolation.

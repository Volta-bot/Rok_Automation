# Proposal

## Why

A single time window can cover only one scheduled preset. A weekly schedule lets users choose different farming settings at different times and define what loads between windows.

## What Changes

- Replace the timed-loading dropdowns in Settings with an **Edit time window** button that opens a shared, dark-themed editor.
- Let users add, edit, and delete windows. Each window has local 24-hour start and end dropdowns, one or more weekdays, and a preset from the existing library.
- Show windows in ascending start-time order and reject overlaps, including overlaps across midnight.
- Keep a permanent **Default preset** row whose selection applies outside every window. Users can change its selection.
- Use icon buttons for common row actions, with clear labels for actions such as **Edit time window** and **Save**.
- Carry existing single-window settings forward and keep timed and startup loading mutually exclusive.

## Capabilities

### New Capabilities

### Modified Capabilities

- `desktop-control-center` covers editing the shared schedule, validating windows, and applying the matching or default preset when timed loading is enabled.
- `master-controller` covers the shared editor and the scheduled preset snapshot used for selected instances.

## Impact

The Tkinter Settings UI, shared farming preset storage, and automatic loading in both controllers change. The current implementation and the completed `add-settings-presets` change provide the baseline. Its deltas need to be incorporated into the main specs before this follow-up's deltas are merged.

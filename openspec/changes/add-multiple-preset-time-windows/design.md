# Design

## Context

Both controllers use `PresetLoadingControls` and `FarmingPresetStore`. The store has one timed rule and uses a shared file lock and atomic JSON replacement. `FarmingPresetControls.load_automatically` resolves the preset when a controller opens and before farming starts. Master already takes a single launch snapshot for the checked instances.

## Goals / Non-Goals

**Goals**

- Keep schedule validation and time resolution shared by the editor, Single Controller, and Master.
- Preserve the existing preset library, startup preference, and active single-window configuration through upgrade.
- Keep schedule edits transactional so partial input and failed saves cannot change what loads.

**Non-Goals**

- Saved preset creation, modification, and renaming stay in the existing Automation Options or Launch Options controls.
- Schedules repeat weekly. Active workers continue using their launch options.

## Decisions

### Use a shared editor with a saved draft

Open a branded Tkinter dialog from **Edit time window** in the shared Settings panel. Reuse the Settings colors, fonts, themed dropdowns, and line icons. Pin the **Default preset** dropdown above a scrollable list with Start, End, Days, and Preset columns. Use plus, pencil, and trash icons with action names on hover and keyboard focus. Keep **Save** and **Cancel** labeled. Use hour and minute dropdowns and weekday checkboxes in the row editor. Select all seven weekdays for a new row. Mark overnight rows so their end date is clear.

Stage changes until **Save** so users can adjust several neighboring windows as one operation. Sort the displayed rows after an add or edit. Use only saved names in the selectors. When the library is empty, explain how to create a preset and keep save actions unavailable. Opening the editor directly can configure the schedule with either loading mode selected. If the timed checkbox opens the editor for setup, saving the complete schedule enables timed loading and clears startup loading in the same write.

### Store weekly rules and the default with the existing preset library

Store the enabled flag, default preset name, and sorted windows in the shared library. Each window stores its selected weekdays and its times as integer minutes after midnight. Update the startup selection, the default, and every matching window when a preset is renamed under the store's file lock.

Validate the entire draft against the latest library inside the locked edit before writing. Compare the saved schedule to the one the draft opened from and report a conflict if another controller saved a different schedule in the meantime. Preserve the latest startup and timed mode flags unless the user explicitly requested a mode change. These checks keep the schedule shared without silently losing a recent edit.

### Use half-open intervals on a weekly clock

Expand each rule into one interval per selected starting weekday. For overlap validation, split intervals that continue from Sunday into Monday at the week boundary, sort the pieces, and reject any start earlier than the preceding end. Reject equal start and end inputs. The same minute boundaries determine selection, so adjacent windows are allowed and any instant resolves to at most one window. Sort the editor by each rule's start time.

### Resolve the preset at the existing launch checkpoints

Resolve the preset from the matching window or the explicit default using one local timestamp. Track the selected window occurrence by rule and start date, or the continuous uncovered period in which the default applies. A schedule with no windows has one continuous default period. Reuse that identity to preserve form edits within the same period and apply the next preset when the period changes. Preserve the existing restoration behavior when timed loading is disabled or an uncovered time has no default in a migrated legacy schedule.

Apply through the current launch preparation path so a schedule change affects the next eligible start and avoids writing live worker flags. Master resolves once before taking its snapshot. A Single Controller launched by Master uses those passed options without resolving the schedule again.

## Risks / Trade-offs

- An automatic default on upgrade could unexpectedly change farming options. Keep the legacy behavior in gaps until the user selects and saves a default.
- Overnight validation can miss overlap after midnight. Use split intervals for validation and test both sides of midnight and exact boundaries.
- A controller can keep an editor open while another window saves or renames a preset. Revalidate references and detect stale schedule drafts at save time using the shared lock.

## Migration Plan

Read the unversioned and version 1 libraries as today. Read a version 2 timed setting as zero or one window and retain a valid preset assignment, times, and enablement. Treat version 2 and 3 windows without weekdays as running every day. A legacy enabled rule remains usable without a default until the first complete schedule is saved. An unavailable preset or zero-length legacy rule keeps its current no-match behavior. A newly configured schedule requires an explicit default before timed loading can be enabled.

Use the current atomic file replacement for writes to the new format. Previous app builds need a pre-upgrade copy of the library if the user rolls back after saving in the new format. Incorporate the completed `add-settings-presets` deltas into the main specs before merging the deltas for this follow-up.

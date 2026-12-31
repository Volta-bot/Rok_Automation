# Spec Delta

## MODIFIED Requirements

### Requirement: Configure automatic preset loading

Settings SHALL expose mutually exclusive startup and timed loading in a **Preset Loading** tab shared with Master. The timed section SHALL provide an **Edit time window** button as its only schedule editor control. Both modes SHALL remain selectable when a saved preset exists, and their assigned presets SHALL follow renames.

#### Scenario: Open a standalone Single Controller with startup loading enabled

- **WHEN** the user opens a standalone Single Controller with an available startup preset selected and automatic loading enabled
- **THEN** the form shows that preset and its saved farming options before the user starts automation

#### Scenario: Open a Single Controller from Master

- **WHEN** Master opens a Single Controller and passes it launch options
- **THEN** the Single Controller starts with the options passed by Master

#### Scenario: Start within a time window

- **WHEN** timed loading is enabled and a standalone Single Controller opens or the user starts farming within a saved window
- **THEN** the controller loads that window's preset and preserves subsequent form edits on starts within the same occurrence
- **AND** the controller treats the start time as inclusive and the end time as exclusive, including for ranges across midnight
- **AND** an overnight window continues into the next day based on its selected start day

#### Scenario: Start after the time window ends

- **GIVEN** a schedule with a saved default preset
- **WHEN** a later farm starts in a different window or outside every window
- **THEN** the controller loads the preset for the new window or the default preset, respectively
- **AND** an in-progress farm continues with its current settings

#### Scenario: Enable timed loading for a new schedule

- **WHEN** the user enables timed loading before selecting a default preset
- **THEN** Settings opens the schedule editor and enables timed loading only after a valid save
- **AND** a successful enable turns startup loading off, while cancellation preserves the previous mode

#### Scenario: Open or start outside every window

- **WHEN** timed loading is enabled with a saved default and a standalone Single Controller opens or a farm starts outside every window
- **THEN** the controller uses the default preset, including when there are zero windows
- **AND** subsequent starts in the same uninterrupted gap preserve edits to the form

#### Scenario: Open an installation with the previous timed setting

- **WHEN** the app reads an existing single-window timed setting
- **THEN** a valid saved window is available in the editor with its original times, preset, and enabled state
- **AND** existing automatic behavior continues until the user chooses and saves a default preset

## ADDED Requirements

### Requirement: Edit a timed preset schedule

The **Edit time window** button SHALL open an editor styled like the rest of Settings. The editor SHALL support adding, editing, and deleting windows with local 24-hour hour and minute dropdowns, one or more selected weekdays, and an existing preset. It SHALL display windows in ascending start-time order and provide a permanent **Default preset** selector.

#### Scenario: Add, edit, and remove schedule entries

- **WHEN** the user adds a window, edits its times, days, or preset, or removes it and saves a valid schedule
- **THEN** the changed entries are saved for both controllers and rows are displayed from earliest to latest start time
- **AND** deleting a row removes its schedule entry and leaves the saved farming preset available in the library

#### Scenario: Choose multiple weekdays

- **WHEN** the user saves a window with multiple days selected
- **THEN** that window starts on each selected day and the editor shows those days on the same row
- **AND** existing windows without a saved day selection repeat every day

#### Scenario: Change the default selection

- **WHEN** the user selects a different saved preset in the **Default preset** row and saves
- **THEN** that preset becomes the fallback for uncovered times
- **AND** the default row has no delete action and remains present even when all timed rows have been removed

#### Scenario: Use the editor with the mouse or keyboard

- **WHEN** the user opens the editor
- **THEN** common actions use recognizable add, edit, and delete icons with keyboard focus and discoverable names
- **AND** actions that need a clear label, including **Save** and **Cancel**, have visible text

#### Scenario: Cancel or fail to save

- **WHEN** the user cancels the editor or the app cannot persist a change
- **THEN** the last saved schedule remains in effect
- **AND** on a save failure the editor reports the problem and keeps the draft available

### Requirement: Validate timed preset schedules

A schedule saved in the editor SHALL contain a default preset from the existing library and valid windows of nonzero duration on at least one weekday. Scheduled occurrences SHALL NOT overlap. A window SHALL reference an existing saved preset. A window ending earlier than it starts SHALL continue into the next day.

#### Scenario: Reject intersecting windows

- **WHEN** a new or edited window overlaps an existing occurrence, including after midnight or across the week boundary
- **THEN** the editor identifies the conflict and keeps the last saved schedule in effect

#### Scenario: Accept adjacent windows

- **WHEN** one window ends exactly when another starts
- **THEN** the editor accepts both and the latter window applies at the shared boundary

#### Scenario: Use the same hours on different days

- **WHEN** two windows use the same time range on different weekdays and their occurrences do not intersect
- **THEN** the editor accepts both windows

#### Scenario: Reject incomplete or invalid input

- **WHEN** a time is incomplete, a window's start and end are equal, no day is selected, or a selected preset is unavailable
- **THEN** the editor identifies the affected selection or window and the saved schedule is preserved

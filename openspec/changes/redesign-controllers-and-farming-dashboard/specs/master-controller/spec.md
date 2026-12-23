# Master Controller Delta

## ADDED Requirements

### Requirement: Show combined MuMu farming estimates

The Master Controller SHALL show a dashboard with combined Food, Wood, Stone, Gold, and total estimated yield. It SHALL provide the current or latest run, past week, past month, past year, and all recorded time as selectable views and display the scope of the selected view.

#### Scenario: Multiple MuMu instances farm concurrently

- **WHEN** multiple discovered MuMu instances have current or latest run reports
- **THEN** the run view shows the combined estimated totals and refreshes as those reports change
- **AND** each instance's saved report contributes once

#### Scenario: The user views historical totals

- **WHEN** the user selects past week, past month, past year, or all recorded time
- **THEN** the dashboard combines qualifying records from all locally tracked MuMu instances, including stopped and previously discovered instances
- **AND** the dashboard shows the date from which local history is available, or an empty state if recording has yet to begin
- **AND** checking or unchecking a MuMu instance changes launch selection while its dashboard contribution stays the same

## MODIFIED Requirements

### Requirement: Select instances and shared farming options

The Master Controller SHALL provide a compact window with the Single Controller's dark theme, a default MuMu instance view with a checklist and startup status, and a dedicated Launch Options view. Start remains accessible in both views. Account lists and worker consoles SHALL remain in the Single Controllers.

#### Scenario: Discover configured instances

- **WHEN** the Master Controller discovers MuMu instances
- **THEN** it lists running and stopped instances by name and index, with each newly discovered instance checked by default

#### Scenario: Start with customized options

- **WHEN** the user changes options and clicks Start
- **THEN** every selected instance receives the same snapshot of those options, including the forge material and Buy VIP Material Chests
- **AND** unchecked instances are left alone

#### Scenario: Review instances while changing launch settings

- **WHEN** the user switches between the instance list and Launch Options with the keyboard or mouse
- **THEN** instance selections and option values remain in place, and startup status continues to update

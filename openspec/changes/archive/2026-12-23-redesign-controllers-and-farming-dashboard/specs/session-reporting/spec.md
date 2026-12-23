# Session Reporting Delta

## ADDED Requirements

### Requirement: Distinguish an execution from its saved recovery targets

The worker SHALL publish a separate start boundary for each farming execution and preserve the previous execution's result while the new one is running. Resumed recovery targets SHALL remain available to automation without contributing to the new execution's dashboard total.

#### Scenario: A new worker resumes a force-stopped checkpoint

- **WHEN** a worker resumes from a prior farming checkpoint
- **THEN** Current Run counts dispatches confirmed since the new worker started
- **AND** Last Run continues to show the previous execution's result until the new execution ends

#### Scenario: The GUI force stops the worker

- **WHEN** the worker process has exited after a force stop
- **THEN** the matching run report records the execution as ended and makes its newly confirmed dispatches available in Last Run

### Requirement: Keep dated estimates for confirmed gathering marches

The farming worker SHALL persist each newly confirmed normal gathering march with its dispatch time, emulator identity, resource, and estimated yield. Dated history SHALL survive worker and controller restarts and be maintained independently of the current run report.

#### Scenario: Two workers confirm marches at the same time

- **WHEN** normal gathering marches are confirmed on different emulator instances at the same time
- **THEN** each march contributes once to its own instance's history and once to the combined history

#### Scenario: A worker resumes or retries reporting

- **WHEN** the worker resumes from a saved run or retries persisting a recorded march
- **THEN** previously recorded marches contribute only once

#### Scenario: An action has no normal gathering yield

- **WHEN** only an alliance march or city task completes, or a normal march fails to dispatch
- **THEN** the action contributes no dated gathering estimate

#### Scenario: An installation already has legacy run reports

- **WHEN** dated recording is introduced on an installation with existing session reports
- **THEN** existing reports remain usable for active or latest run totals and interrupted run recovery
- **AND** only dispatches with a recorded confirmation time contribute to historical periods

### Requirement: Calculate totals for rolling farming periods

Historical reporting SHALL sum recorded estimated yield by resource and in total for the requested emulator scope and period. Past week, past month, and past year SHALL represent rolling 7-, 30-, and 365-day windows. All time SHALL cover all available history in the requested scope.

#### Scenario: Recorded marches span a period boundary

- **WHEN** the user requests a rolling period and there are dispatches at, before, and after its starting boundary
- **THEN** totals include dispatches at or after the boundary through the current time
- **AND** each period uses the same dispatch timestamp regardless of the controller displaying it

#### Scenario: History exists outside the selected window

- **WHEN** the selected scope has recorded history and no dispatch qualifies for the selected period
- **THEN** the dashboard shows zero for each resource and for the total

#### Scenario: History cannot be read

- **WHEN** the local history is temporarily inaccessible or invalid
- **THEN** the dashboard identifies the historical data as unavailable and keeps run controls usable

# Session Reporting Specification

## Purpose

Show run progress and persist estimated farming yields, character action failures, and timing information so runs can be supervised and interrupted runs can be reported.

## Requirements

### Requirement: Save confirmed normal gathering results

The worker SHALL update the session report after a confirmed normal march and calculate estimated yields from each target's resource and level.

#### Scenario: A normal Gold level 8 march is confirmed

- **WHEN** the worker confirms a normal gathering march to a level 8 Gold node
- **THEN** it records the target and adds an estimated 525,000 Gold to the report

#### Scenario: Only an alliance march or city chore completes

- **WHEN** an alliance march is confirmed or a city chore succeeds without a normal gathering target
- **THEN** that action contributes no estimated normal-node yield

### Requirement: Preserve current-run progress across an interruption

The worker SHALL carry forward confirmed targets and character failures for recovery from an interrupted run. After a completed run, the worker SHALL start with fresh recovery totals and failures.

#### Scenario: A new worker starts after a force stop

- **WHEN** the saved report contains confirmed targets and failures from the unfinished run
- **THEN** the worker uses those records to resume recovery progress and report failures without recording those marches again

#### Scenario: A new run follows a completed one

- **WHEN** the saved report is marked complete
- **THEN** its targets and failures are excluded from the new run's recovery totals and failures

### Requirement: Identify unverified character actions

The worker SHALL record failed enabled daily reward, city resource, and forge actions against the current character when those actions cannot be confirmed.

#### Scenario: A failure is reported for a known character

- **WHEN** an enabled action has failed and the character's name, Gmail identity, and starred position are known
- **THEN** the report associates the failed action with those identifiers and displays the starred position using one-based numbering

### Requirement: Report timings and failure evidence

The worker SHALL record per-character elapsed time and measured operation timings in the structured session report. **Save Error PNGs** SHALL be a global preference shared by all instances and SHALL default to off. When enabled, the worker SHALL save failure evidence for Additional Automation Options.

#### Scenario: OCR runs inside detection

- **WHEN** both detection and nested OCR are timed
- **THEN** the component timing for detection excludes the time assigned to OCR

#### Scenario: An additional automation action fails

- **WHEN** a failure occurs in an additional automation action and **Save Error PNGs** is enabled
- **THEN** the worker saves the latest available frame, or a diagnostic image when it has no frame, under `error/<instance>/<run-start>/`

#### Scenario: Error PNGs are disabled

- **WHEN** **Save Error PNGs** is disabled
- **THEN** the worker reports failures in the log without exporting an error PNG

### Requirement: Show concise run progress with action tags

The Single Controller SHALL show timestamped progress entries in Live Log. The worker SHALL assign tags according to the action being reported. Run logs SHALL omit elapsed timing breakdowns, internal state labels, and routine button clicks and match scores. They SHALL include meaningful retries, failures, and run totals when available.

#### Scenario: A resource search leads to a gathering march

- **WHEN** the worker searches for a resource node and confirms a gathering march
- **THEN** it uses `[Search]` for the search attempt and any search misses or skipped nodes
- **AND** it uses `[Troops]` for the confirmed dispatch, including the estimated yield and any readable coordinates

#### Scenario: The worker finishes a farming run

- **WHEN** the worker reports aggregate farming totals
- **THEN** the totals use `[Farm]`
- **AND** matching lines of `=` appear above and below the report

#### Scenario: Save Logs is enabled

- **WHEN** the Single Controller writes Live Log output to `error/<instance>/<run-start>/run.log`
- **THEN** the saved entries carry the same timestamps and action tags as Live Log

### Requirement: Publish complete JSON saves

The JSON state writer SHALL publish a complete replacement after staging it and retry temporary access denials.

#### Scenario: A state file is temporarily locked

- **WHEN** replacement encounters a transient permission error
- **THEN** the writer retries the replacement with the staged contents

#### Scenario: A save cannot be published

- **WHEN** staging or replacement fails permanently
- **THEN** the writer reports the error and preserves the previous file

### Requirement: Report characters that required a game restart

The worker SHALL record automatic restarts against the current character and display them with the same name, Gmail, and starred position format used for character action failures.

#### Scenario: Farming resumes after a restart

- **WHEN** an unrecognized screen triggers a game restart
- **THEN** the run summary lists the affected character and its restart count using the identity already available in the run
- **AND** confirmed farming totals and action failures remain in the report

#### Scenario: A run is stopped during recovery

- **WHEN** the worker already recorded a restart request and the run is interrupted
- **THEN** the saved summary includes the restart record for that character
- **AND** a completed run's restart records stay out of the next run's current totals

#### Scenario: Save Error PNGs is enabled before automatic restart

- **WHEN** an unrecognized screen triggers a game restart with **Save Error PNGs** enabled
- **THEN** the worker saves the frame that triggered the restart before closing the game
- **AND** the PNG uses the existing instance and run folder with the available character details in its file name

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

### Requirement: Recommend when to start the next farming run

With **Estimate Farming Time** enabled for the run or for a confirmed dispatch, the report SHALL sort valid return times and use their count as the denominator. It SHALL display the first time the return share exceeds the threshold in local 12-hour time with AM or PM, followed by the wait in parentheses. Both round up to whole minutes. If no estimates are valid, it SHALL give the dispatch count and state that a restart time could not be calculated.

#### Scenario: The percentage is reached exactly before it is exceeded

- **WHEN** five regular marches have valid estimates and the threshold is 60%
- **THEN** the fourth earliest expected return is the recommendation, because three returning troops are exactly 60%

#### Scenario: Some dispatches have no estimate

- **WHEN** 164 regular marches were confirmed, 163 have valid estimates, and the threshold is 90%
- **THEN** the recommendation uses the 147th earliest estimated return and reports that 147 of 163 estimated returns are needed, with 164 regular dispatches total

#### Scenario: No dispatches have valid estimates

- **WHEN** regular marches were confirmed but none have valid estimates
- **THEN** the report gives the dispatch count and states that a restart time could not be calculated

#### Scenario: Several troops return at the same time

- **WHEN** enough valid return timestamps share the same time to take the share of returned troops above the threshold
- **THEN** that shared time is the recommendation

#### Scenario: The report includes the wait until the recommended time

- **WHEN** the threshold is exceeded at 16:00:01 and the report is produced at 14:46:59 local time
- **THEN** it displays `4:01 PM (wait 01:15)`

#### Scenario: The recommended time has already passed

- **WHEN** the report is produced after the recommended time
- **THEN** it displays the recommended time followed by `(wait 00:00)`

#### Scenario: The worker resumes an older checkpoint

- **WHEN** a run starts with saved dispatches from an earlier execution
- **THEN** only dispatches confirmed in the current execution contribute to its count and return times

#### Scenario: A regular farming run dispatches no troops

- **WHEN** a regular farming run starts with estimation enabled and confirms no regular dispatches
- **THEN** the report states that there are no valid estimates, zero troops were sent to regular nodes, and a restart time could not be calculated

#### Scenario: Estimation stays off

- **WHEN** **Estimate Farming Time** stays off for the whole run
- **THEN** the report omits the restart recommendation

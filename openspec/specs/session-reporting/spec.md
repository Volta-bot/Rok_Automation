# Session Reporting Specification

## Purpose

Persist estimated farming yields, character action failures, and timing information so runs can be supervised and interrupted runs can be reported.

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

The worker SHALL carry forward confirmed targets and character failures from an interrupted run, and start the next run with fresh current-run totals after a completed run.

#### Scenario: A new worker starts after a force stop

- **WHEN** the saved report contains confirmed targets and failures from the unfinished run
- **THEN** the worker uses those records as the starting totals and failures without recording those marches again

#### Scenario: A new run follows a completed one

- **WHEN** the saved report is marked complete
- **THEN** its targets and failures are excluded from the new run's current totals

### Requirement: Identify unverified character actions

The worker SHALL record failed enabled daily reward, city resource, and forge actions against the current character when those actions cannot be confirmed.

#### Scenario: A failure is reported for a known character

- **WHEN** an enabled action has failed and the character's name, Gmail identity, and starred position are known
- **THEN** the report associates the failed action with those identifiers and displays the starred position using one-based numbering

### Requirement: Report timings and failure evidence

The worker SHALL record per-character elapsed time and measured operation timings. **Save Error PNGs** SHALL default to off. When enabled, the worker SHALL save failure evidence for Additional Automation Options.

#### Scenario: OCR runs inside detection

- **WHEN** both detection and nested OCR are timed
- **THEN** the component timing for detection excludes the time assigned to OCR

#### Scenario: An additional automation action fails

- **WHEN** a failure occurs in an additional automation action and **Save Error PNGs** is enabled
- **THEN** the worker saves the latest available frame, or a diagnostic image when it has no frame, under `error/<instance>/<run-start>/`

#### Scenario: Error PNGs are disabled

- **WHEN** **Save Error PNGs** is disabled for an instance
- **THEN** the worker reports failures in the log without exporting an error PNG

### Requirement: Publish complete JSON saves

The JSON state writer SHALL publish a complete replacement after staging it and retry temporary access denials.

#### Scenario: A state file is temporarily locked

- **WHEN** replacement encounters a transient permission error
- **THEN** the writer retries the replacement with the staged contents

#### Scenario: A save cannot be published

- **WHEN** staging or replacement fails permanently
- **THEN** the writer reports the error and preserves the previous file

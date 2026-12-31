# Spec Delta

## MODIFIED Requirements

### Requirement: Use shared automatic loading in Master Controller

Master Controller Settings SHALL use the same **Preset Loading** configuration and schedule editor as Single Controller. Scheduled loading SHALL use the shared weekly windows, default preset, and mutual exclusion with startup loading. Master SHALL snapshot the resolved options once for the checked instances.

#### Scenario: Open Master Controller with startup loading enabled

- **WHEN** the user opens Master with an available startup preset selected and automatic loading enabled
- **THEN** Launch Options shows that preset and its saved farming options for the next explicit start

#### Scenario: Use the time window when starting checked instances

- **WHEN** timed loading is enabled and the user clicks **Start selected** during a saved window
- **THEN** Master uses that window's preset for the launch and every checked instance receives the same snapshot even if it finishes booting after the window ends

#### Scenario: Start checked instances outside the schedule windows

- **WHEN** timed loading is enabled with a saved default preset and the user clicks **Start selected** outside every configured window
- **THEN** Master uses the default preset for the launch and every checked instance receives the same snapshot even if a window starts during boot

#### Scenario: Open Master Controller with timed loading enabled

- **WHEN** the user opens Master with timed loading enabled and a saved schedule
- **THEN** Launch Options shows the preset for the current window or the default preset outside every window

#### Scenario: Reopen the schedule editor in another controller

- **WHEN** the user saves the schedule from Master or Single Controller and opens the editor from the other controller
- **THEN** it shows the same sorted windows and default selection

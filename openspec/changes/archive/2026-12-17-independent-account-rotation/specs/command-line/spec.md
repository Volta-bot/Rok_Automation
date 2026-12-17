## MODIFIED Requirements

### Requirement: Route work to the selected operation

The CLI SHALL accept emulator selection options and provide farming, Gmail-only visits, reward and city actions, skip and city tests, and a GUI launch option.

#### Scenario: Farming receives a scope flag

- **WHEN** `--farm` is combined with `--no-switch-gmail` or `--current-rok-only`
- **THEN** the worker disables Gmail rotation or RoK character traversal respectively
- **AND** `--current-rok-only` by itself limits farming to the first starred character per Gmail
- **AND** using both flags limits farming to the active character

#### Scenario: A Gmail-only cycle has conflicting options

- **WHEN** `--cycle-gmail-only` is combined with `--farm`, `--account-tasks-only`, `--no-switch-gmail`, or `--current-rok-only`
- **THEN** argument validation rejects the command before connecting to the emulator

#### Scenario: Account routines are requested without resource searches

- **WHEN** the CLI receives `--account-tasks-only`
- **THEN** the worker runs enabled optional routines in the selected account scope and skips normal resource searches
- **AND** a march can be dispatched only when `--alliance-resource` is explicitly supplied
- **AND** saved farming progress and reports remain available for the next farming run

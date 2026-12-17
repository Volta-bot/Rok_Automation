## MODIFIED Requirements

### Requirement: Start the configured workflow

The desktop app SHALL launch a subprocess for the selected account actions, Gmail-only visit cycle, or diagnostic and display its status and output.

#### Scenario: Farming and Gmail-only cycling are disabled

- **WHEN** Auto Farm Resources and Farm Alliance Resource Node are off and at least one supported optional routine is enabled
- **THEN** the worker runs those routines on the characters in the selected Gmail and RoK scope
- **AND** the worker skips resource searches and all march dispatches

#### Scenario: Farming is disabled and full Gmail switching is selected

- **WHEN** the user starts with Gmail switching enabled and all farming and supported optional routines disabled
- **THEN** the app starts a Gmail-only visit cycle

#### Scenario: A diagnostic is requested while a worker is active

- **WHEN** the user requests a screenshot, screen detection, or a stockpile check during an active run
- **THEN** the app warns the user and declines to start a diagnostic subprocess

## ADDED Requirements

### Requirement: Select Gmail and RoK rotation independently

The desktop app SHALL offer checked-by-default **Switch Gmail Accounts** and **Switch RoK Accounts** options and use both to select the farming scope for Start Automation.

#### Scenario: The user starts farming

- **WHEN** the user starts farming with any combination of the switches
- **THEN** the worker receives that combination and active skip controls use the selected scope

#### Scenario: The user starts with a quick farming action

- **WHEN** the user chooses Farm This Gmail Only or Farm This RoK Account Only
- **THEN** the worker uses the scope named on the button and the checkbox selections stay in place

#### Scenario: The user reviews saved Gmail farming progress

- **WHEN** the user selects only Gmail switching for farming or runs that scope
- **THEN** the account list shows the Gmail completion marks for that scope

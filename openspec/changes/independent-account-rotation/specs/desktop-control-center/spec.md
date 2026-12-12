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

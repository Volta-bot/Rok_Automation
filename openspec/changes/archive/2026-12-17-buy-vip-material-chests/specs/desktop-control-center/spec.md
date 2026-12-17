# Desktop Control Center Spec Delta

## ADDED Requirements

### Requirement: Expose the VIP material chest purchase option

The desktop app SHALL offer an initially unchecked Buy VIP Material Chests option in Additional Automation Options and pass its value to the farming worker for the selected MuMu instance.

#### Scenario: The user enables buying for one instance

- **WHEN** the user checks Buy VIP Material Chests and starts farming on the selected instance
- **THEN** its worker enables purchases at the post-farming City checkpoint
- **AND** workers for other instances use their own settings

#### Scenario: The user leaves buying unchecked

- **WHEN** the user starts farming with Buy VIP Material Chests unchecked
- **THEN** the worker leaves the VIP purchase routine disabled

### Requirement: Test the VIP Shop on the current character

The desktop app SHALL provide a Test VIP Shop action that runs the actual purchase routine for the current character on the selected MuMu instance.

#### Scenario: The selected instance is idle

- **WHEN** the user selects an idle MuMu instance and clicks Test VIP Shop
- **THEN** the worker runs the purchase and shop cleanup for the current character even with the farming option unchecked
- **AND** the app reports the outcome without running farming or switching accounts

#### Scenario: A worker is already active

- **WHEN** an active worker already controls the selected instance
- **THEN** the app reports that the instance is busy and starts no second worker

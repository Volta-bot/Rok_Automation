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

## ADDED Requirements

### Requirement: Collect a visible event pumpkin

When enabled, the worker SHALL scan the current verified City view for either event pumpkin marker variant at the post-farming City checkpoint or during a run of enabled City chores without farming. It SHALL tap the center of a confidently matched marker once before continuing the account workflow.

#### Scenario: The carrier is visible after farming

- **WHEN** the character reaches the post-farming checkpoint and either pumpkin variant appears over the carrier in City
- **THEN** the worker taps the matched marker once and continues the remaining City chores before any account switch

#### Scenario: Pumpkin collection is the only enabled City chore

- **WHEN** the worker reaches the City chores checkpoint with only Collect Event Pumpkin enabled
- **THEN** it still attempts to reach City and scan for the marker

#### Scenario: The carrier is offscreen

- **WHEN** the verified City capture has no confident pumpkin match
- **THEN** the worker skips collection and continues without moving the camera or reporting an error

#### Scenario: Pumpkin collection encounters an error

- **WHEN** City cannot be verified or the capture, image processing, or tap fails
- **THEN** the worker logs the error and uses the existing error screenshot reporter to save a pumpkin PNG when Save Error PNGs is enabled
- **AND** it allows any remaining City chores to proceed when City is available

#### Scenario: Pumpkin collection is disabled

- **WHEN** Collect Event Pumpkin is disabled for the instance
- **THEN** the worker performs no pumpkin scan or click

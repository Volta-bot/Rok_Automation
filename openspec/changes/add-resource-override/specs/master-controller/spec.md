# Master Controller Delta

## ADDED Requirements

### Requirement: Share the resource override across selected instances

The Master Controller SHALL show the **Override Resource** checkbox and resource dropdown under **Core Farming Options**, with the same choices and defaults as the Single Controller.

#### Scenario: Start multiple selected controllers with an override

- **WHEN** the user enables Auto Farm Resources and Override Resource, selects Stone, and clicks Start
- **THEN** the Master Controller snapshots both override controls and each checked instance searches Stone first, using its own character's stockpiles if no usable Stone node is available
- **AND** unchecked instances are left alone

#### Scenario: Start with Override Resource unchecked

- **WHEN** the user starts selected instances with Override Resource unchecked
- **THEN** each selected instance starts with automatic resource selection regardless of prior Single Controller settings

# City Tasks Specification

## Purpose

Collect ready production in the city and optionally start forge material production.

## Requirements

### Requirement: Run enabled chores from City

The worker SHALL confirm City view before acting and support enabled city tasks both after normal gathering and as a standalone action on the current character. During farming, it SHALL attempt enabled Alliance Help once at this checkpoint, before resource collection or forge work.

#### Scenario: Both farming and city chores are enabled

- **WHEN** the character's normal gathering finishes, all march slots are already occupied, or the search plan is exhausted
- **THEN** the worker attempts to return to City and run the enabled chores before switching accounts
- **AND** if Alliance Help is enabled and City is confirmed, the worker attempts Alliance Help before resource collection or forge work

#### Scenario: Alliance Help is the only enabled post-farming action

- **WHEN** the character reaches the post-farming checkpoint with Alliance Help enabled and resource collection and forge disabled
- **THEN** the worker still attempts to return to City and run Alliance Help once before switching accounts

#### Scenario: City cannot be reached

- **WHEN** the worker cannot verify City before the chores
- **THEN** it skips the chores and logs the reason
- **AND** it skips the automatic Alliance Help attempt even if the handshake is visible on World Map

#### Scenario: No post-farming help is scheduled

- **WHEN** Alliance Help is disabled or the worker runs standalone city chores without farming
- **THEN** the worker runs the applicable resource collection or forge work without attempting automatic Alliance Help

### Requirement: Collect visible ready production

The worker SHALL attempt a slight zoom out and scan for ready Food, Wood, Stone, and Gold markers.

#### Scenario: Ready markers are visible

- **WHEN** the city capture contains ready production icons
- **THEN** the worker taps the detected markers and checks a fresh capture for remaining icons

#### Scenario: Chat or Mailbox interrupts collection

- **WHEN** a recognized Chat or Mailbox overlay opens during the city scans
- **THEN** the worker attempts to dismiss it and recaptures the city
- **AND** it stops the chores if the interruption persists

### Requirement: Collect forge output and choose a material

The worker SHALL support Leather, Iron, Wood, and Bone and use visible forge markers to open the Materials menu.

#### Scenario: A finished material marker is visible

- **WHEN** the worker finds a ready forge marker
- **THEN** it taps below the marker to collect the output and follows with another tap to open the forge if the view is uninterrupted

#### Scenario: The forge is idle

- **WHEN** the idle forge marker is visible and a supported material is configured
- **THEN** the worker opens the forge and can select a material without a finished output

#### Scenario: The configured card is located

- **WHEN** the Materials menu displays the chosen material card
- **THEN** the worker taps it five times and attempts to dismiss the menu

#### Scenario: The card cannot be located

- **WHEN** the chosen card remains missing after the menu scans
- **THEN** the worker logs that production was skipped and attempts to dismiss the menu

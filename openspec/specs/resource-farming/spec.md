# Resource Farming Specification

## Purpose

Fill available march slots with normal gathering marches on the current Rise of Kingdoms character.

## Requirements

### Requirement: Determine available march slots

The farming worker SHALL use the world-map troop counter to determine how many of the five march slots are free.

#### Scenario: Some troops are already marching

- **WHEN** the world map reports three of five marches in use
- **THEN** normal gathering can dispatch up to two additional marches

#### Scenario: The world-map counter is absent or unreadable

- **WHEN** the current screen is confirmed as the world map but the troop count cannot be read
- **THEN** the detector supplies an assumed count of zero and the worker uses that starting count

#### Scenario: Farming starts inside the gathering flow

- **WHEN** farming starts on a recognized search, resource result, new-troops, or troop-composition screen and cannot obtain a world-map troop count
- **THEN** the worker can resume from that screen and uses zero as the starting march count if no count is readable

### Requirement: Choose a preferred resource

The worker SHALL prefer a recognized Vietnamese or English resource keyword in the governor's name, then the lowest readable stockpile, then a weighted random choice.

#### Scenario: The governor name identifies food

- **WHEN** the governor name is `[Gold] Ngô8`
- **THEN** Food is preferred because the bracketed alliance tag is excluded from matching

#### Scenario: Only some stockpiles can be read

- **WHEN** the name has no recognized resource keyword and some stockpiles are readable
- **THEN** the worker chooses the smallest readable amount, favoring Gold when it shares the minimum

#### Scenario: No stockpile can be read

- **WHEN** both name matching and stockpile reading produce no choice
- **THEN** the worker randomly chooses Gold with 40% weight and Stone, Food, and Wood with 20% each

### Requirement: Search and reject unavailable nodes

The worker SHALL search the preferred resource from level 8 down to 5, then search the other resources in shuffled order using the same descending levels.

#### Scenario: The search panel needs adjustment

- **WHEN** the selected resource or slider level differs from the current target
- **THEN** the worker changes the selection and verifies the active level before submitting the search

#### Scenario: The search returns a contested or repeated node

- **WHEN** a node has a visible green incoming route or is within two coordinate units on both axes of a previously handled node
- **THEN** the worker skips that node and lowers the candidate level for that resource

#### Scenario: Mailbox interrupts a search

- **WHEN** a recognized Mailbox opens while the worker waits for a search result and can be closed
- **THEN** the worker reads a fresh screen and retries the same target

#### Scenario: A worker starts another farming cycle

- **WHEN** the same character previously dispatched to known coordinates within the last 30 minutes
- **THEN** those coordinates are loaded from the recent-node history for duplicate detection

#### Scenario: No supported target remains

- **WHEN** the search plan is exhausted
- **THEN** the worker finishes normal gathering for that character, runs enabled city tasks, and continues to the next character if the scope permits

### Requirement: Confirm each normal march

The worker SHALL use the visible gathering controls and wait for the game to confirm a submitted march before counting it.

#### Scenario: A march is confirmed

- **WHEN** the worker proceeds through Gather, New Troops, and March and confirms the result
- **THEN** it records the dispatched resource and level and reads a fresh screen before the next army

#### Scenario: A submitted march cannot be confirmed

- **WHEN** the March action has been issued and the confirmation cannot be obtained
- **THEN** the worker stops with an unconfirmed-march error, preserves saved account progress, and leaves the original submission as the only March attempt

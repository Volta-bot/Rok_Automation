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

The worker SHALL use the selected override resource as the preferred resource when an override is active. Without an active override, it SHALL prefer a recognized Vietnamese or English resource keyword in the governor's name, then the lowest readable stockpile, then a weighted random choice.

#### Scenario: A resource override is active

- **WHEN** normal farming starts for a character with a resource override
- **THEN** the worker starts with the selected resource and skips the governor-name and stockpile reads for the initial choice
- **AND** it still checks how many march slots are free

#### Scenario: The governor name identifies food

- **WHEN** no override is active and the governor name is `[Gold] Ngô8`
- **THEN** Food is preferred because the bracketed alliance tag is excluded from matching

#### Scenario: Only some stockpiles can be read

- **WHEN** no override is active, the name has no recognized resource keyword, and some stockpiles are readable
- **THEN** the worker chooses the smallest readable amount, favoring Gold when it shares the minimum

#### Scenario: No stockpile can be read

- **WHEN** no override is active and both name matching and stockpile reading produce no choice
- **THEN** the worker randomly chooses Gold with 40% weight and Stone, Food, and Wood with 20% each

### Requirement: Search and reject unavailable nodes

The worker SHALL search the preferred resource from level 8 down to 5. When the preferred resource has no usable node, it SHALL search the remaining resources using the same descending levels, starting with the lowest readable stockpile among resources with levels left to try.

#### Scenario: The preferred resource has no usable node

- **WHEN** the worker runs out of usable levels for the preferred resource, including a resource chosen by the override
- **THEN** it uses the current character's top-bar stockpiles to try remaining resources with readable amounts from lowest to highest
- **AND** it tries resources with unreadable amounts after those with readable amounts
- **AND** an active override still skips reading the governor name for resource selection

#### Scenario: Fallback stockpiles cannot determine the search order

- **WHEN** the worker cannot read any remaining stockpiles or two remaining resources have equal amounts
- **THEN** it uses the existing shuffled order for resources with unreadable or tied amounts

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

- **WHEN** the worker knows the character's name and that character previously dispatched to known coordinates within the last 30 minutes
- **THEN** those coordinates are loaded from the recent-node history for duplicate detection

#### Scenario: The character has no known name during override farming

- **WHEN** the character's name is unavailable because the worker skipped the governor-name read
- **THEN** duplicate detection uses coordinates handled during that character's current farming cycle
- **AND** a generic account label is never used to share recent-node history across characters

#### Scenario: No supported target remains

- **WHEN** the search plan is exhausted after searching the preferred resource and any remaining fallback targets
- **THEN** the worker finishes normal gathering for that character, runs enabled city tasks, and continues to the next character if the scope permits

#### Scenario: A gathering flow is already open for an unverified resource

- **WHEN** an override is active and the worker encounters a pending gather or march that it cannot link to a search it submitted for the current target
- **THEN** the worker returns to a verified search flow before sending a march
- **AND** it stops safely if it cannot return to that flow

#### Scenario: Alliance gathering is also enabled

- **WHEN** normal farming starts with an active override and alliance gathering is enabled
- **THEN** the worker skips the alliance-node march and starts its normal search with the selected resource

### Requirement: Confirm each normal march

The worker SHALL use the visible gathering controls and wait for the game to confirm a submitted march before counting it.

#### Scenario: A march is confirmed

- **WHEN** the worker proceeds through Gather, New Troops, and March and confirms the result
- **THEN** it records the dispatched resource and level and reads a fresh screen before the next army

#### Scenario: A submitted march cannot be confirmed

- **WHEN** the March action has been issued and the confirmation cannot be obtained
- **THEN** the worker stops with an unconfirmed-march error, preserves saved account progress, and leaves the original submission as the only March attempt

### Requirement: Restart the game on a persistent unrecognized screen

Automatic restart SHALL default to enabled for resource farming. After the normal rescans and popup recovery leave the screen unrecognized, the worker SHALL restart only Rise of Kingdoms on its selected emulator and wait for City or World Map before resuming the current character's farming.

#### Scenario: A popup stays open

- **WHEN** the farming worker has exhausted its ordinary screen recovery and the screen is still unrecognized with automatic restart enabled
- **THEN** it closes and relaunches the game on the current emulator
- **AND** it resumes the existing character's work after a fresh City or World Map capture, preserving confirmed marches and other run progress

#### Scenario: The screen becomes recognizable during normal recovery

- **WHEN** a rescan or a verified popup dismissal identifies the screen
- **THEN** the worker continues without a game restart

#### Scenario: A confirmation dialog interrupts farming

- **WHEN** a dialog with a verified **Không** and **Có** pair covers the game
- **THEN** the detector treats the dialog as an unrecognized screen for recovery
- **AND** recovery taps **Không** and checks a fresh screenshot before considering a restart

#### Scenario: Automatic restart is disabled

- **WHEN** the user disables automatic restart
- **THEN** normal screen recovery and failure handling continue

#### Scenario: The game fails to return to City or World Map

- **WHEN** the game cannot be relaunched or a verified gameplay view does not appear within the startup timeout
- **THEN** the worker reports the interruption and preserves existing progress

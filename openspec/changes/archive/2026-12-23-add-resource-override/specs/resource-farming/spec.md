# Resource Farming Delta

## MODIFIED Requirements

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

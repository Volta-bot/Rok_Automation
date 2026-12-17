# City Tasks Spec Delta

## MODIFIED Requirements

### Requirement: Run enabled chores from City

The worker SHALL confirm City view before acting and support enabled city tasks both after normal gathering and as a standalone action on the current character. During farming, the worker SHALL attempt enabled Alliance Help once at this checkpoint, before resource collection or forge work.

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

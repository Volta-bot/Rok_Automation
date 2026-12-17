## MODIFIED Requirements

### Requirement: Apply the requested account scope

The farming worker SHALL support character traversal within a Gmail account and Gmail rotation as separate controls.

#### Scenario: Both forms of switching are enabled

- **WHEN** a full farming run starts
- **THEN** the worker handles the active Gmail's starred character work before switching Gmail accounts

#### Scenario: Only Gmail switching is enabled

- **WHEN** the worker farms a signed-in Gmail with RoK switching disabled
- **THEN** it farms only the first starred RoK character in that Gmail
- **AND** it selects the first character only if a different character is loaded
- **AND** it continues to the next Gmail without traversing the character list

#### Scenario: The first starred character cannot be established

- **WHEN** the worker cannot verify the first starred character in a Gmail-only farming run
- **THEN** it stops before farming that Gmail

#### Scenario: Only RoK switching is enabled

- **WHEN** a farming run starts with Gmail switching disabled and RoK switching enabled
- **THEN** the worker handles the starred characters in the signed-in Gmail and stops

#### Scenario: Neither form of switching is enabled

- **WHEN** a farming run starts with both forms of switching disabled
- **THEN** the worker farms the active RoK character once and stops

#### Scenario: Only the active character is requested in the desktop app

- **WHEN** the user starts the current-RoK action with farming enabled
- **THEN** the app starts the worker with both character switching and Gmail switching disabled

## ADDED Requirements

### Requirement: Keep first-character Gmail progress independent

The worker SHALL persist Gmail-only farming progress independently of full character rotations.

#### Scenario: The user changes farming scope after an interruption

- **WHEN** a resumed Gmail run uses a different character scope from a previous run
- **THEN** Gmail completion marks and character positions from the other scope do not cause work to be skipped

#### Scenario: The user resumes a Gmail-only farming run

- **WHEN** a previous Gmail-only farming run has completed some Gmails
- **THEN** the worker skips the completed Gmails and farms the first starred character in each pending Gmail

# Account Rotation Specification

## Purpose

Traverse starred RoK characters and signed-in Gmail accounts within the requested scope and resume interrupted farming.

## Requirements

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

#### Scenario: The initial Gmail lookup leaves Settings visible before first-character farming

- **WHEN** the worker reads a pending Gmail at startup with RoK switching disabled and the User Center closes to Settings
- **THEN** it opens the character list directly from that Settings screen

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

### Requirement: Traverse starred characters by position

The worker SHALL use the starred list and its selected marker to traverse character positions within the current Gmail. It SHALL keep the initial character's position so it can pass over that character during the ordered traversal.

#### Scenario: The active character is in the middle of the starred list

- **WHEN** the active character has been handled and its position and list size are known
- **THEN** the worker selects the nearest end, traverses toward the other end, and passes over the already-handled position

#### Scenario: Saved character progress is available

- **WHEN** an unfinished rotation contains a valid next character position
- **THEN** the worker selects that position before farming, including when the last completed character is still active

#### Scenario: A saved position is beyond the current starred list

- **WHEN** the visible list shows that there are no remaining characters for the saved traversal
- **THEN** the worker completes the character traversal and proceeds with the configured Gmail workflow

### Requirement: Verify login transitions

The worker SHALL verify the selected account using the exact Lilith account ID (UID) when available, or a complete normalized Gmail address when the UID is unavailable. It SHALL observe a loaded City or World Map before declaring the switch complete.

#### Scenario: The Gmail address is shortened in the switch menu

- **WHEN** the target row shows a shortened address ending in `...` and a readable UID
- **THEN** the worker selects the row by its exact UID and uses the visible label to check the selection in the login field
- **AND** rows with different UIDs remain distinct when their shortened labels are identical

#### Scenario: The switch target cannot be identified

- **WHEN** the worker can read neither the target row's UID nor a complete Gmail address
- **THEN** it stops the switch and reports the account it could not verify

#### Scenario: The User Center closes automatically after login

- **WHEN** the selected Gmail login closes the User Center and City or World Map loads
- **THEN** the worker continues from the game without reopening the User Center to verify the account

#### Scenario: The UID cannot be confirmed in the User Center after login

- **WHEN** the worker chose a target with a known UID and the User Center remains open after login but shows a different UID or the expected UID cannot be read after retries
- **THEN** the worker stops before farming the destination account or recording a successful switch

#### Scenario: The Gmail field changes during login

- **WHEN** a login retry is needed and the field no longer matches the chosen Gmail
- **THEN** the worker reports the mismatch and stops the switch

#### Scenario: The chosen account has moved out of view

- **WHEN** the dropdown is open but the previously chosen Gmail is no longer visible
- **THEN** the worker looks for that same account toward the top and, if needed, toward the bottom
- **AND** if neither direction reveals the chosen account, it reports the missing target and stops the switch with saved progress available

#### Scenario: The game is still loading

- **WHEN** the game shows the loading logo or the character list is still open
- **THEN** the worker keeps observing for the loaded view, handles verified confirmation dialogs if they appear, and reports a timeout if City or World Map cannot be reached

### Requirement: Persist Gmail run progress

The worker SHALL use the bottom-most available non-current account in the signed-in list for Gmail rotation and persist the starting, current, and completed identities with character progress.

#### Scenario: A known UID is shown with a shortened address

- **WHEN** the UID matches a saved Gmail identity even though the displayed address has changed or is shortened
- **THEN** the worker uses that account's saved completion mark, starred character position and total, and farmed character count for the requested scope

#### Scenario: A pending run is resumed

- **WHEN** the worker encounters a Gmail already marked complete in the saved run
- **THEN** it skips that Gmail's farming work and continues rotation

#### Scenario: A full farming rotation finishes

- **WHEN** the full rotation returns to its starting Gmail or finds there is no other Gmail to visit
- **THEN** the worker attempts to reset current run marks and character traversal for the next run, retaining character history used for display

#### Scenario: The completed run has readable Gmail addresses

- **WHEN** a successful full farming rotation has a complete readable email address for each completed identity
- **THEN** the worker attempts to remove unmatched verified entries from the local registry and keeps unmatched manual entries that have not been verified

#### Scenario: A run is stopped or fails

- **WHEN** a full rotation ends before successful completion
- **THEN** saved progress remains available for a later run

#### Scenario: The saved rotation is damaged

- **WHEN** the stored Gmail rotation is unreadable or invalid
- **THEN** the worker reports a restore-or-reset error and preserves the file until an explicit reset or restoration

### Requirement: Support visits and skips

The application SHALL support a Gmail-only visit cycle, cooperative skips during farming, and standalone skip tests.

#### Scenario: A Gmail-only cycle is requested

- **WHEN** the worker runs the Gmail-only cycle
- **THEN** it visits signed-in Gmail accounts, returns to the starting account, and leaves farming progress and march counts untouched

#### Scenario: A user skips during farming

- **WHEN** an eligible RoK or Gmail skip is read at a safe checkpoint
- **THEN** the worker uses the normal switching flow, passing over the current character or the remaining characters of the current Gmail respectively

#### Scenario: An idle skip test is requested

- **WHEN** the worker runs a standalone RoK or Gmail skip test
- **THEN** it updates the regular progress state and performs the corresponding selection without dispatching armies

### Requirement: Keep first-character Gmail progress independent

The worker SHALL persist Gmail-only farming progress independently of full character rotations.

#### Scenario: The user changes farming scope after an interruption

- **WHEN** a resumed Gmail run uses a different character scope from a previous run
- **THEN** Gmail completion marks and character positions from the other scope do not cause work to be skipped

#### Scenario: The user resumes a Gmail-only farming run

- **WHEN** a previous Gmail-only farming run has completed some Gmails
- **THEN** the worker skips the completed Gmails and farms the first starred character in each pending Gmail

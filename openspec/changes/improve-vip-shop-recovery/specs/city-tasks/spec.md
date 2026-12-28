# Spec Delta

## MODIFIED Requirements

### Requirement: Share the slight City zoom-out before VIP Shop detection

The worker SHALL share one initial slight zoom-out among the City tasks that need it and verify City after the gesture. VIP Shop navigation SHALL scan for both the building and its badge before any additional gesture. The worker SHALL allow at most one short recovery pinch per visit when the shop is still unlocated and the confirmed City view appears too close.

#### Scenario: Resource collection or forge already zoomed out

- **WHEN** resource collection, forge work, or another enabled City chore has already used the shared slight zoom-out at the current checkpoint
- **THEN** the worker verifies City and searches the current view for the building and its badge before considering a recovery pinch

#### Scenario: VIP buying needs the City zoom-out

- **WHEN** VIP buying reaches a verified City view and the shared zoom-out has yet to run at the current checkpoint
- **THEN** the worker applies the same slight zoom-out used for resource collection and forge work and verifies City again before searching for the shop

#### Scenario: The current City view is usable or the zoom is unclear

- **WHEN** the shop can be located, the view appears wide enough, or the worker cannot confidently establish that the City view is too close
- **THEN** the worker uses the current view and issues no recovery pinch

#### Scenario: The shop is unlocated in a close City view

- **WHEN** the building and badge searches both miss in a verified City view that appears too close
- **THEN** the worker may use its single short recovery pinch, wait for the view to settle, and classify the resulting screen before any further input
- **AND** if City is verified, it searches the fresh view again

#### Scenario: A pinch enters World View

- **WHEN** the settled view after an initial or recovery pinch is verified as World View
- **THEN** the worker uses the verified bottom-left map/city toggle to return to City and confirms City before searching again
- **AND** the worker issues no further pinch during that visit

#### Scenario: The shared pinch or recovery fails

- **WHEN** the initial pinch fails, bounded checks cannot establish City or World View, or the worker cannot verify its return to City
- **THEN** the worker records the zoom failure and skips the tasks that depend on it
- **AND** the worker returns control to the normal farming and account rotation flow

### Requirement: Open the VIP Shop from the City building

The worker SHALL locate the VIP Shop using supported building appearances or the floating VIP badge as a building locator. Before tapping the gold VIP entry button, the worker SHALL confirm the `Cửa hàng` selection and verify the button in its action row. The worker SHALL verify the catalog before searching it.

#### Scenario: A supported building is visible

- **WHEN** a City capture shows a confidently identified variant of the VIP Shop building
- **THEN** the worker taps the building and uses the verified gold VIP button in the resulting shop selection

#### Scenario: The floating badge identifies the shop

- **WHEN** a City capture has no confident building match but shows a single credible floating VIP badge over a building
- **THEN** the worker uses the badge to locate and select the building directly below it
- **AND** it proceeds only after verifying the `Cửa hàng` title and its gold VIP button

#### Scenario: An unexpected menu interrupts navigation

- **WHEN** an unexpected menu interrupts shop navigation before the catalog is verified
- **THEN** the worker uses a recognized X or Back control and verifies its return to City
- **AND** after recovery the worker may resume shop navigation once from a fresh capture

#### Scenario: A verified gold button remains visible after tapping

- **WHEN** the catalog does not open and a fresh City capture still verifies the `Cửa hàng` selection and its gold VIP button
- **THEN** the worker may tap the newly verified button once more and check again for the catalog

#### Scenario: The building or shop transition is unverified

- **WHEN** City, the building, the popup button, or the shop screen cannot be verified within the applicable attempt limit
- **THEN** the worker reports the missed step and ends the purchase attempt without tapping an unverified control

### Requirement: Close the shop before account rotation

The worker SHALL use bounded cleanup to dismiss recognized purchase popups and close the VIP Shop with its detected X. The worker SHALL hand control back to normal farming and account rotation after the optional VIP attempt. An incomplete VIP purchase or an unverified VIP exit SHALL NOT itself terminate the run.

#### Scenario: The shop is open when the attempt ends

- **WHEN** the purchase attempt finishes or exits early while the shop is open
- **THEN** the worker locates and taps the shop's X after dismissing any recognized popup that blocks it
- **AND** the worker resumes the normal farming scope after verifying that the shop has closed and the screen is ready for navigation

#### Scenario: The shop cannot be closed through its X

- **WHEN** the shop's exit cannot be verified after bounded cleanup attempts
- **THEN** the worker logs the exit failure, records a diagnostic screenshot when error PNGs are enabled, and hands control back to normal navigation recovery
- **AND** character or Gmail switching still requires its usual verified controls

#### Scenario: The optional VIP attempt fails

- **WHEN** the worker cannot complete the optional VIP task
- **THEN** it logs the failed stage, records a diagnostic screenshot when error PNGs are enabled, and continues the selected farming scope

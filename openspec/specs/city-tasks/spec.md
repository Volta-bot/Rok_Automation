# City Tasks Specification

## Purpose

Collect ready production in the city and optionally start forge material production.

## Requirements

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

### Requirement: Schedule VIP material chest buying after farming

When enabled, the worker SHALL attempt the VIP material chest routine once per character at the post-farming City checkpoint, after any enabled resource collection and forge attempts and before normal account rotation. The routine SHALL begin from a verified City view.

#### Scenario: Farming, city resources, forge, and VIP buying are enabled

- **WHEN** the current character reaches the normal post-farming checkpoint
- **THEN** the worker runs VIP buying after the resource and forge attempts and waits for its outcome before starting any scheduled character or Gmail switch

#### Scenario: VIP buying is the only enabled city action

- **WHEN** the current character reaches the normal post-farming checkpoint with VIP buying enabled and resource collection and forge disabled
- **THEN** the worker still attempts to reach City and run VIP buying once
- **AND** the worker follows the selected farming scope when the routine finishes

#### Scenario: A run has no eligible checkpoint

- **WHEN** VIP buying is disabled or the worker is running standalone chores, a Gmail-only visit, or a skip that bypasses the current character's post-farming checkpoint
- **THEN** the worker performs no VIP purchase actions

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

### Requirement: Buy the designated material chest offer

The worker SHALL search the VIP Shop with bounded downward scrolling for the blue-tier **Rương Mảnh Bản Vẽ Tự Chọn**, verifying the blue tile, artwork, and title. It SHALL use that offer's **20.000** food button and adjacent quick-buy menu to buy the full remaining stock and verify the result.

#### Scenario: The target offer is already visible or revealed by scrolling

- **WHEN** the verified shop shows the designated chest with its **20.000** price and corn icon at entry or after a scroll
- **THEN** the worker taps that price button once and checks a fresh capture for the quick-buy menu next to the offer
- **AND** if the offer remains in stock, the worker taps the quick-buy quantity that matches the remaining stock shown after the first tap, such as **x14** for **Tồn Kho: 14**
- **AND** the worker verifies that the offer sold out before treating the purchase as complete

#### Scenario: The offer is sold out

- **WHEN** the designated card shows **Đã bán hết** in place of the **20.000** food button, either before buying or after a purchase
- **THEN** the worker reports the outcome and any confirmed purchases and closes the VIP Shop

#### Scenario: The green-tier chest has the same title

- **WHEN** the catalog shows the green-tier **Rương Mảnh Bản Vẽ Tự Chọn** offer
- **THEN** the worker skips that listing and continues searching for the blue-tier offer

#### Scenario: The game rejects an order

- **WHEN** the game displays an explicit purchase rejection
- **THEN** the worker reports the rejection, ends the buying step, and proceeds to shop cleanup

#### Scenario: The offer or purchase result is unclear

- **WHEN** the worker reaches the scroll limit without finding the designated offer, cannot verify the offer or its purchase controls, cannot identify a quick-buy quantity that matches the remaining stock, or cannot tell whether a submitted purchase completed
- **THEN** the worker ends the attempt and reports the reason without submitting an unverified or duplicate purchase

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

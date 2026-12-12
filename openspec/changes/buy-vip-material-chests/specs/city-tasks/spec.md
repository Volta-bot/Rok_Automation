# City Tasks Spec Delta

## ADDED Requirements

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

The worker SHALL use the same slight City zoom-out as resource collection and forge work before scanning for the VIP Shop building. The worker SHALL apply that gesture once for the enabled city actions at the checkpoint.

#### Scenario: Resource collection or forge already zoomed out

- **WHEN** resource collection, forge work, or both have already performed the City's slight zoom-out at the current checkpoint
- **THEN** the worker scans for the VIP Shop building in the resulting City view without issuing another zoom gesture

#### Scenario: VIP buying needs the City zoom-out

- **WHEN** VIP buying reaches a verified City view and the slight zoom-out has yet to run at the current checkpoint
- **THEN** the worker applies the same slight zoom-out used for resource collection and forge work and verifies City again before scanning for the VIP Shop building

### Requirement: Open the VIP Shop from the City building

The worker SHALL locate the VIP Shop building by matching its appearance against supported civilization templates. It SHALL verify the building popup's VIP Shop button before tapping it and verify the shop screen before searching its catalog.

#### Scenario: A supported building is visible

- **WHEN** a City capture shows a confidently identified variant of the VIP Shop building
- **THEN** the worker taps the building and uses the VIP Shop button detected in the resulting popup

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

The worker SHALL attempt to dismiss any recognized purchase popup, close the VIP Shop with its detected X, and verify that normal account navigation can resume before switching.

#### Scenario: The shop is open when the attempt ends

- **WHEN** the purchase attempt finishes or exits early while the shop is open
- **THEN** the worker locates and taps the shop's X after dismissing any recognized popup that blocks it
- **AND** the worker resumes the normal farming scope after verifying that the shop has closed and the screen is ready for navigation

#### Scenario: The shop cannot be closed through its X

- **WHEN** the shop's exit cannot be verified after bounded cleanup attempts
- **THEN** the worker reports the exit failure and invokes existing screen recovery before handing control back to account rotation
- **AND** if recovery cannot establish a screen usable for account navigation, no account switch starts from the unresolved shop

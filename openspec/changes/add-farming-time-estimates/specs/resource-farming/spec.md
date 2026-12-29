# Resource Farming Spec Delta

## ADDED Requirements

### Requirement: Run estimates only when enabled

The farming worker SHALL check the shared **Estimate Farming Time** preference when starting each normal march dispatch. When it is off, the worker SHALL proceed without retaining frames for estimating, scheduling a job, running estimate OCR, logging an estimate or warning, or saving an estimate error PNG.

#### Scenario: Estimation is off while error PNGs are enabled

- **WHEN** the worker dispatches a normal march with **Estimate Farming Time** off and **Save Error PNGs** on
- **THEN** the march proceeds and no estimate job or estimate error PNG is produced

#### Scenario: The preference changes during a run

- **WHEN** the user toggles **Estimate Farming Time** during farming
- **THEN** the new value applies from the next dispatch started by each worker, and already queued jobs can finish

### Requirement: Estimate gathering time for confirmed normal marches

When enabled, the worker SHALL estimate gathering the full node reserve using the node resource type, `Dự trữ` amount, and troop gathering bonus. It SHALL calculate seconds as `3600 × reserve / (hourly base rate × (1 + bonus / 100))` using rates of 138,600 for Food and Wood, 103,950 for Stone, and 46,200 for Gold. When the estimate is available, it SHALL log the reserve, bonus, and duration once after confirming the march.

#### Scenario: Both Vietnamese screens are readable

- **WHEN** the node details title identifies Gold and its `Dự trữ` row shows `373.897`
- **AND** the final `Quân Mới` screen shows `+269.5%` beside the leftmost green pickaxe and `+85%` beside the next icon
- **AND** the March is confirmed
- **THEN** the dispatch log shows a reserve of `373,897`, a bonus of `+269.5%`, and an estimated gathering time of `02:11:25` rounded to the nearest second

#### Scenario: The node card shows multiple numbers

- **WHEN** the node details card shows the resource title or icon, map coordinates, the level, and a reserve with Vietnamese thousands separators
- **THEN** the worker uses the resource shown on the card and reads the amount on the `Dự trữ` row as an integer with dots as grouping separators

#### Scenario: A reading is unavailable

- **WHEN** the worker confirms a March but the current node type, reserve, or green-pickaxe bonus was unavailable, including when automation starts after the node card was closed
- **THEN** the worker logs one warning for that march identifying the unreadable input, and the desktop Live Log displays the warning in yellow
- **AND** farming continues for the current account and the remaining accounts in the selected run

#### Scenario: A march cannot be confirmed

- **WHEN** the worker cannot confirm a submitted March
- **THEN** it does not log a gathering estimate for that submission

### Requirement: Retry reads and save failure screenshots

The worker SHALL make up to three attempts per numeric input and stop on success. It SHALL attempt the gathering speed bonus only after reading the node reserve. After three failed attempts, it SHALL skip the estimate and, when **Save Error PNGs** is enabled, save only the full game frame used for the final failed attempt in the existing per-instance run folder.

#### Scenario: The reserve cannot be read

- **WHEN** all three attempts to read `Dự trữ` on the node details screen fail
- **THEN** the worker skips the gathering speed read for that march
- **AND** if **Save Error PNGs** is enabled, it saves only the node details frame used for the third attempt

#### Scenario: The gathering speed bonus cannot be read

- **WHEN** the worker reads the reserve successfully, all three attempts to read the green-pickaxe percentage on `Quân Mới` fail, and **Save Error PNGs** is enabled
- **THEN** the worker saves only the troop composition frame used for the third attempt

#### Scenario: A retry succeeds

- **WHEN** either numeric input is unreadable on an earlier attempt but readable on a later attempt
- **THEN** the worker uses that value and exports no error PNG for that input

#### Scenario: The node details screen was never observed

- **WHEN** the worker starts the dispatch flow after the node details screen has closed and has no reserve reading for the march
- **THEN** the worker skips the gathering speed read and exports no gathering estimate PNG

#### Scenario: Screenshot saving is disabled or unavailable

- **WHEN** a reserve or bonus read fails and **Save Error PNGs** is disabled or writing the PNG fails
- **THEN** farming and account rotation continue without an exported PNG for that read

### Requirement: Process gathering estimates in the background

When estimation is enabled, each emulator SHALL process gathering estimates one at a time in the background using the frames already captured during dispatch. The dispatch flow SHALL preserve those frames for estimate processing and continue normally while the estimate is pending.

#### Scenario: An estimate finishes after farming has moved on

- **WHEN** a march is confirmed and the estimate is still being processed as farming advances to another march or account
- **THEN** farming continues without waiting for the estimate
- **AND** the estimate or warning identifies the original account and march when it is logged

#### Scenario: A newer capture replaces the live screenshot

- **WHEN** farming captures another screen before background processing finishes
- **THEN** the estimate and any error PNG use the original frame from the affected dispatch

#### Scenario: The run finishes with pending estimates

- **WHEN** the run completes normally while confirmed marches still have pending estimates
- **THEN** the worker finishes their estimate jobs and logs the result or warning for each march before exiting

# Resource Farming Spec Delta

## ADDED Requirements

### Requirement: Estimate gathering time for confirmed normal marches

The worker SHALL use the node's resource type, its current `Dự trữ` amount, and the departing troop's gathering speed bonus to estimate the time to gather the full reserve. It SHALL calculate seconds as `3600 × reserve / (hourly base rate × (1 + bonus / 100))` using rates of 138,600 for Food and Wood, 103,950 for Stone, and 46,200 for Gold. It SHALL include the reserve, bonus, and duration once in the dispatch log after confirming each normal march.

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
- **THEN** the dispatch log reports the estimate as unavailable and includes whatever reserve and bonus values were readable for that march
- **AND** the dispatch proceeds without waiting for a replacement reading

#### Scenario: A march cannot be confirmed

- **WHEN** the worker cannot confirm a submitted March
- **THEN** it does not log a gathering estimate for that submission

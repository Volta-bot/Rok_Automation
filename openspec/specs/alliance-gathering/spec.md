# Alliance Gathering Specification

## Purpose

Optionally send one gathering march to an eligible alliance resource center before normal gathering.

## Requirements

### Requirement: Gate alliance gathering by character and march count

The farming worker SHALL attempt alliance gathering only when enabled and a confirmed World Map reports zero of five marches in use. The worker SHALL match an alliance tag to the current governor before reading or updating the alliance cache.

#### Scenario: A march is already out

- **WHEN** the World Map reports one or more troops already marching
- **THEN** the worker skips the alliance stage and proceeds with normal farming

#### Scenario: The current alliance tag cannot be read

- **WHEN** the worker cannot match a visible alliance tag to the current governor
- **THEN** the worker checks the current governor's Alliance Resource Center and attempts the march if the node meets the usual eligibility checks

### Requirement: Check node eligibility and cache unavailable results

The worker SHALL require readable coordinates and more than 50 million remaining resources on a node whose card shows it is available and out of construction.

#### Scenario: The node was found unavailable in this run

- **WHEN** the verified alliance has a result from this worker run showing construction or at most 50 million remaining
- **THEN** the worker skips another node lookup for that character

#### Scenario: A new worker starts

- **WHEN** the first eligible character in an alliance is reached in a new worker run
- **THEN** the worker checks the node's current status, even if the previous worker found it unavailable

#### Scenario: The resource center shows zero nodes

- **WHEN** the resource-center counter shows `0/4` for a verified alliance tag
- **THEN** the worker records the empty result for that alliance and skips node lookup for matching characters during the same worker run

#### Scenario: A previously eligible node is cached

- **WHEN** the worker finds remembered coordinates for a previously eligible node
- **THEN** it uses them to help locate the card and checks the node's current status before gathering

### Requirement: Submit at most one alliance march

The worker SHALL use preset number 1, submit March at most once, and attempt to return to World Map for normal farming.

#### Scenario: The preset and march are confirmed

- **WHEN** preset number 1 is verified, March is tapped, and World Map returns
- **THEN** the alliance stage reports one confirmed march and normal gathering reserves its slot while retaining the earlier resource preference

#### Scenario: The submitted march remains unconfirmed

- **WHEN** the alliance March tap has been sent but World Map cannot be confirmed in the observation window
- **THEN** the worker leaves the march unconfirmed, reserves the attempted slot for normal farming, and does not tap March again

#### Scenario: The preset reports an error

- **WHEN** preset number 1 cannot be verified or the game reports a missing commander
- **THEN** the worker skips the alliance march and attempts to close the alliance menus

### Requirement: Run alliance gathering on the current character

Settings → Test Actions SHALL offer Farm Alliance Node on the selected idle instance. The action SHALL require a confirmed free march slot and use the standard resource-node eligibility checks and preset.

#### Scenario: The farming option is unchecked

- **WHEN** the user clicks Farm Alliance Node while the selected instance is idle
- **THEN** the worker attempts an eligible alliance march for the current character without changing farming options, running other routines, or switching accounts

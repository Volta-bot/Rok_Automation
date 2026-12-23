## ADDED Requirements

### Requirement: Expose the event pumpkin collection option

The Single Controller and Master Controller SHALL offer an initially unchecked Collect Event Pumpkin checkbox in Additional Automation Options. The Single Controller SHALL pass the setting to its own worker, and the Master Controller SHALL apply its selected value to each selected instance.

#### Scenario: Start with pumpkin collection enabled

- **WHEN** the user enables Collect Event Pumpkin and starts either controller
- **THEN** the worker for each selected instance receives the enabled setting, including when farming is disabled

#### Scenario: Change pumpkin collection during a run

- **WHEN** the user toggles Collect Event Pumpkin in an instance's Single Controller
- **THEN** that instance uses the updated setting at its next City chores checkpoint

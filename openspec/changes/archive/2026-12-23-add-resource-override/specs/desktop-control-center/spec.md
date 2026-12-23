# Desktop Control Center Delta

## ADDED Requirements

### Requirement: Configure a resource override in the Single Controller

The Single Controller SHALL show an initially unchecked **Override Resource** checkbox and a dropdown for Gold, Stone, Food, and Wood under **Core Farming Options**.

#### Scenario: Start with an active override

- **WHEN** the user checks Override Resource, selects Wood, and starts with Auto Farm Resources enabled
- **THEN** the worker searches Wood first for each character in the scope of the chosen start action and uses the stockpile-based fallback if no usable Wood node is available
- **AND** the same override applies to Start Automation and both quick farming actions

#### Scenario: Start with Override Resource unchecked

- **WHEN** the user starts with Override Resource unchecked
- **THEN** normal farming uses automatic resource selection regardless of the value in the dropdown

#### Scenario: Start with Auto Farm Resources disabled

- **WHEN** the user starts with Auto Farm Resources disabled and Override Resource checked
- **THEN** the override does not enable normal resource farming

#### Scenario: Edit the selection after startup

- **WHEN** the user changes the override checkbox or dropdown after starting a run
- **THEN** the change applies from the next start

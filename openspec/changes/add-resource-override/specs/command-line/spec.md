# Command Line Delta

## ADDED Requirements

### Requirement: Accept a resource override for farming

The CLI SHALL accept `--resource-override` with `gold`, `stone`, `food`, or `wood` when normal farming is requested with `--farm`.

#### Scenario: The worker receives a valid override

- **WHEN** the CLI receives `--farm --resource-override food`
- **THEN** the worker applies the Food override to every character visited by the requested farming scope

#### Scenario: The worker receives an invalid override

- **WHEN** the CLI receives an unsupported resource or `--resource-override` without `--farm`
- **THEN** argument validation rejects the command before connecting to the emulator

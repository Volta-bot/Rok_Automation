# Daily Rewards Specification

## Purpose

Collect or verify the three supported daily rewards for the active RoK character.

## Requirements

### Requirement: Run the enabled daily reward routine

The worker SHALL support daily rewards on the active character as a standalone action and as a pre-farming step.

#### Scenario: The desktop option changes during farming

- **WHEN** the desktop app enables or disables daily rewards during a farming run with no explicit CLI override
- **THEN** the worker uses the updated preference when it checks the next character

#### Scenario: The character is already in a campaign menu

- **WHEN** the routine starts on a recognized Chiến Dịch or Chinh Phạt screen
- **THEN** it handles Campaign before VIP

#### Scenario: A reward step cannot be verified

- **WHEN** a VIP or Campaign step fails on its first attempt
- **THEN** the routine tries that step again from the latest screen
- **AND** it reports failure and attempts City recovery if either step remains unverified

### Requirement: Verify the VIP points and free gift

The worker SHALL check the wooden chest for daily VIP points and the metal chest for the daily free VIP gift.

#### Scenario: The VIP chests have already been collected

- **WHEN** the VIP menu shows collected markers for both chests
- **THEN** the worker treats both rewards as confirmed and closes the menu

#### Scenario: A VIP reward overlay appears

- **WHEN** a chest tap opens the corresponding reward overlay
- **THEN** the worker dismisses it and continues verifying the remaining chest and the VIP menu

### Requirement: Verify the Campaign golden chest

The worker SHALL use the Chiến Dịch menu and Chinh Phạt screen to locate and verify the daily golden chest.

#### Scenario: The golden chest is available

- **WHEN** the worker detects the unclaimed chest on Chinh Phạt
- **THEN** it attempts to claim the chest, handles the confirmation popup, and looks for collection evidence

#### Scenario: Campaign navigation cannot be confirmed

- **WHEN** an expected Campaign screen is still missing after rescanning
- **THEN** the worker reports the failed step instead of proceeding to the next control blindly

### Requirement: Report reward failures during farming

The worker SHALL record an unverified reward routine against the current character.

#### Scenario: The game can recover after a reward failure

- **WHEN** the reward routine fails but the worker can return to the farming view
- **THEN** it records the daily reward failure and continues farming that character

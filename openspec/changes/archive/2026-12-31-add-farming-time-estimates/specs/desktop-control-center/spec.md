# Desktop Control Center Spec Delta

## ADDED Requirements

### Requirement: Expose the Estimate Farming Time preference

The Master and Single Controllers SHALL display an **Estimate Farming Time** checkbox under **Settings → Preferences**. It SHALL default to off and use one saved global preference shared by all emulator instances and both controllers.

#### Scenario: The user opens either controller's preferences

- **WHEN** no value has been saved for **Estimate Farming Time**
- **THEN** the checkbox is unchecked

#### Scenario: The user changes the preference in one controller

- **WHEN** the user toggles **Estimate Farming Time** in either controller
- **THEN** the other controller shows the saved value when its Settings window next opens or regains focus
- **AND** the saved value persists after closing and reopening the app

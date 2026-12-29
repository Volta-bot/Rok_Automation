# Desktop Control Center Spec Delta

## ADDED Requirements

### Requirement: Configure the farming restart threshold

The Master and Single Controllers SHALL expose a **Farming Restart Threshold (%)** beside **Estimate Farming Time** under **Settings → Preferences**. The controllers SHALL share the saved setting, accept whole percentages from 0 to 99, and default to 80% when the setting is missing.

#### Scenario: The user saves the threshold in either controller

- **WHEN** the user saves 75% in one controller and opens or refocuses Settings in the other
- **THEN** both controllers display 75%, including after the app is restarted

#### Scenario: The user enters an invalid threshold

- **WHEN** the user enters text, a fraction, or a value outside the allowed range
- **THEN** Settings explains the accepted range and preserves the previous saved value

#### Scenario: The threshold changes during farming

- **WHEN** the user changes the threshold after a run starts
- **THEN** that run uses the threshold saved at launch and the next run uses the new value

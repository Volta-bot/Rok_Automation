## ADDED Requirements

### Requirement: Restart the game on a persistent unrecognized screen

Automatic restart SHALL default to enabled for resource farming. After the normal rescans and popup recovery leave the screen unrecognized, the worker SHALL restart only Rise of Kingdoms on its selected emulator and wait for City or World Map before resuming the current character's farming.

#### Scenario: A popup stays open

- **WHEN** the farming worker has exhausted its ordinary screen recovery and the screen is still unrecognized with automatic restart enabled
- **THEN** it closes and relaunches the game on the current emulator
- **AND** it resumes the existing character's work after a fresh City or World Map capture, preserving confirmed marches and other run progress

#### Scenario: The screen becomes recognizable during normal recovery

- **WHEN** a rescan or a verified popup dismissal identifies the screen
- **THEN** the worker continues without a game restart

#### Scenario: A confirmation dialog interrupts farming

- **WHEN** a dialog with a verified **Không** and **Có** pair covers the game
- **THEN** the detector treats the dialog as an unrecognized screen for recovery
- **AND** recovery taps **Không** and checks a fresh screenshot before considering a restart

#### Scenario: Automatic restart is disabled

- **WHEN** the user disables automatic restart
- **THEN** normal screen recovery and failure handling continue

#### Scenario: The game fails to return to City or World Map

- **WHEN** the game cannot be relaunched or a verified gameplay view does not appear within the startup timeout
- **THEN** the worker reports the interruption and preserves existing progress

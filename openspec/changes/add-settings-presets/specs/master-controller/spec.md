# Spec Delta

## ADDED Requirements

### Requirement: Apply farming presets to Master launch options

The Master Controller SHALL show a **Settings Preset** dropdown above both farming option sections in Launch Options. It SHALL use the Single Controller's preset library and support the same save, overwrite, and rename actions. Selecting a preset SHALL immediately fill the Master launch form with its saved farming options.

#### Scenario: Reuse a preset from either controller

- **WHEN** the user opens the dropdown after saving or renaming a preset in another controller window
- **THEN** the dropdown reflects the shared library and the launch form retains its current options until the user chooses a preset

#### Scenario: Launch selected instances with a preset

- **WHEN** the user applies a preset in Master and then clicks **Start selected**
- **THEN** the selected instances receive the current launch options, including any edits made after applying the preset
- **AND** applying the preset itself preserves instance selections, general preferences, and options in already running Single Controllers

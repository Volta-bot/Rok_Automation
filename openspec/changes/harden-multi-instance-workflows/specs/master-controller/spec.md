## MODIFIED Requirements

### Requirement: Launch and start the selected controllers

The Master Controller SHALL open a Single Controller for each selected instance and start stopped emulators. It SHALL invoke the Single Controller's normal Start action after Android boots and a fresh frame confirms the City or World Map view.

#### Scenario: Start two selected instances

- **WHEN** two selected instances complete Android and game startup
- **THEN** each has a Single Controller connected to its own instance and running with the selected settings

#### Scenario: Start an already running instance

- **WHEN** a selected emulator is already running
- **THEN** startup uses that emulator without restarting it

#### Scenario: A MuMu ad blocks startup

- **WHEN** the Android launcher or game shows a recognized MuMu ad during startup
- **THEN** startup taps the verified close control and checks a fresh frame before continuing

#### Scenario: The game is still loading

- **WHEN** the game opens but the City or World Map view is unavailable
- **THEN** startup checks fresh frames up to a deadline and reports a game readiness timeout if the view stays unavailable

#### Scenario: Startup fails for one instance

- **WHEN** an instance is busy, times out, or cannot open the game
- **THEN** the Master Controller reports the issue beside that instance and continues starting the other selected instances

#### Scenario: MuMuManager temporarily fails to initialize

- **WHEN** MuMuManager reports an emulator API initialization failure
- **THEN** the Master Controller retries the affected instance with bounded backoff
- **AND** other selected instances can continue booting during the retry delays

#### Scenario: Close the Master Controller

- **WHEN** the user closes the Master Controller with launched Single Controllers open
- **THEN** the Single Controllers continue and close independently

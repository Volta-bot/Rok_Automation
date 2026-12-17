# Master Controller Specification

## Purpose

Start automation on a chosen set of MuMu instances with shared options while keeping each instance's worker and account state isolated.

## Requirements

### Requirement: Select instances and shared farming options

The Master Controller SHALL provide a compact desktop window with a MuMu checklist, the Single Controller's shared farming and optional automation settings, and per-instance startup status. Account lists and worker consoles SHALL remain in the Single Controllers.

#### Scenario: Discover configured instances

- **WHEN** the Master Controller discovers MuMu instances
- **THEN** it lists running and stopped instances by name and index, with each newly discovered instance checked by default

#### Scenario: Start with customized options

- **WHEN** the user changes options and clicks Start
- **THEN** every selected instance receives the same snapshot of those options, including the forge material and Buy VIP Material Chests
- **AND** unchecked instances are left alone

### Requirement: Launch and start the selected controllers

The Master Controller SHALL open and bind a Single Controller to each selected MuMu instance and start stopped emulators. It SHALL launch Rise of Kingdoms after Android boots and invoke the Single Controller's normal Start action once a fresh frame confirms the City or World Map view.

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

### Requirement: Provide a Windows batch launcher

The application SHALL provide a batch file that starts the Master Controller from the source checkout.

#### Scenario: Launch by double-clicking

- **WHEN** the user opens the master batch file
- **THEN** the Master Controller opens with the MuMu checklist

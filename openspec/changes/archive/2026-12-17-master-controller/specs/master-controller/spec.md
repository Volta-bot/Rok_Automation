# Master Controller

## Purpose

Start farming on a chosen set of MuMu instances with one set of options and one action.

## ADDED Requirements

### Requirement: Select instances and shared farming options

The Master Controller SHALL provide a compact desktop window with a MuMu checklist, the Single Controller's farming and optional automation settings, and startup status. Account lists and consoles SHALL appear only in the Single Controllers.

#### Scenario: Discover configured instances

- **WHEN** the Master Controller discovers MuMu instances
- **THEN** it lists running and stopped instances by name and index, with each newly discovered instance checked by default

#### Scenario: Start with customized options

- **WHEN** the user changes options and clicks Start
- **THEN** every selected instance receives the same snapshot of those options, including the forge material
- **AND** unchecked instances are left alone

### Requirement: Launch and start the selected controllers

The Master Controller SHALL open a Single Controller for each selected MuMu instance. It SHALL bind that window to its instance, start the emulator if stopped, wait for Android to boot, launch Rise of Kingdoms, and allow it time to load before invoking the Single Controller's normal Start action.

#### Scenario: Start two selected instances

- **WHEN** two selected instances complete Android and game startup
- **THEN** each has a Single Controller connected to its own instance and running with the selected settings

#### Scenario: Start an already running instance

- **WHEN** a selected emulator is already running
- **THEN** startup uses that emulator without restarting it

#### Scenario: A MuMu ad blocks startup

- **WHEN** the Android launcher or game shows a recognized MuMu ad during startup
- **THEN** startup taps the verified X and checks a fresh frame before continuing

#### Scenario: Startup fails for one instance

- **WHEN** an instance is busy, times out, or cannot open the game
- **THEN** the Master Controller reports the issue beside that instance and continues starting the other selected instances

#### Scenario: MuMuManager temporarily fails to initialize

- **WHEN** MuMuManager reports an emulator API initialization failure
- **THEN** the Master Controller retries the affected instance with bounded backoff
- **AND** other selected instances can continue booting during the retry delays

#### Scenario: Close the Master Controller

- **WHEN** the user closes the Master Controller with launched Single Controllers open
- **THEN** the Single Controllers can continue and close independently

### Requirement: Provide a Windows batch launcher

The application SHALL provide a batch file that starts the Master Controller from the source checkout.

#### Scenario: Launch by double-clicking

- **WHEN** the user opens the master batch file
- **THEN** the Master Controller opens with the MuMu checklist

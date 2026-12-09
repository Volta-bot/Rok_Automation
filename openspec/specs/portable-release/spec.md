# Portable Windows Release Specification

## Purpose

Build and verify a Windows x64 distribution that can run on a machine without Python installed.

## Requirements

### Requirement: Produce the portable release

The Windows build SHALL use PyInstaller to collect the windowed launcher, console worker, shared runtime, recognition templates, and OCR dependencies in a portable bundle.

#### Scenario: The Windows build succeeds

- **WHEN** the build runs in the prepared Windows environment and completes its smoke checks
- **THEN** it writes `dist/ROKauto-windows-x64.zip` and a matching `.zip.sha256` file
- **AND** the bundle includes portable setup instructions and the build environment's dependency versions

#### Scenario: The build runs on another operating system

- **WHEN** the portable build script is invoked on a non-Windows host
- **THEN** it exits with a Windows build requirement

### Requirement: Verify the packaged worker

The build SHALL check offline OCR inference, readability of bundled PNG templates, Tk initialization, and CLI help from the bundled worker before publishing the archive.

#### Scenario: The built-in smoke test runs

- **WHEN** the packaged worker is given `--self-test`
- **THEN** it tests OCR while socket connections are blocked and verifies that a Tk app can launch the bundled worker and read its CLI help

### Requirement: Launch from a full extraction and keep runtime data outside it

The portable app SHALL start the GUI from the windowed launcher and use the companion worker for subprocesses. It SHALL store runtime data under `%LOCALAPPDATA%/ROKauto` by default.

#### Scenario: The user launches from an extracted release folder

- **WHEN** the user opens `ROKauto.exe` with no arguments and the worker and `_internal/` are alongside it
- **THEN** the launcher starts the desktop app using the included Python runtime
- **AND** emulator operations connect to the separately installed MuMu and game

#### Scenario: The user extracts a replacement release

- **WHEN** the user starts the app from a newly extracted folder under the same Windows profile
- **THEN** it can reuse the saved progress and settings in the user's data directory

#### Scenario: The app runs from source

- **WHEN** a developer launches the application with an unfrozen Python interpreter
- **THEN** it uses project-local runtime paths by default and launches workers with the Python module entry point

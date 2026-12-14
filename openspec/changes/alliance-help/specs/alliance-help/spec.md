# Alliance Help Spec Delta

## Purpose

Handle pending alliance help with a single tap on the visible handshake in the game's City or World Map HUD.

## ADDED Requirements

### Requirement: Recognize and tap the Alliance Help handshake

The worker SHALL identify the handshake near the in-game three-dots menu on a confirmed City or World Map view and tap it at most once per action invocation.

#### Scenario: A handshake is visible in City

- **WHEN** the Alliance Help action runs on a confirmed City frame with a matching handshake
- **THEN** it taps the detected handshake once

#### Scenario: A handshake is visible in World Map

- **WHEN** the Alliance Help action runs on a confirmed World Map frame with a matching handshake
- **THEN** it taps the detected handshake once without changing views

#### Scenario: The handshake remains visible after the tap

- **WHEN** the first tap has already been issued for this invocation
- **THEN** the action ends without issuing another tap

#### Scenario: The view or icon is unavailable

- **WHEN** the frame is outside the supported views or contains no verified handshake
- **THEN** the action skips the tap

### Requirement: Verify cached positions before reuse

The worker SHALL reuse a cached handshake position only after visual verification in the current frame and SHALL check the menu area once when the cache lookup does not verify the icon.

#### Scenario: The cached handshake is still visible

- **WHEN** the current frame verifies the handshake at or near its cached position
- **THEN** the action uses that position without searching the broader menu area or requesting another screenshot

#### Scenario: The handshake has moved or disappeared

- **WHEN** the cached position no longer matches
- **THEN** the action searches the menu area on the same frame and taps only if that search finds a verified handshake
- **AND** it saves a newly verified position for later use in the worker

### Requirement: Keep skipped help actions local

During farming, the worker SHALL treat a missing handshake or a recoverable Alliance Help action error as a local outcome and SHALL omit it from saved and displayed character failure summaries.

#### Scenario: The handshake cannot be tapped

- **WHEN** the handshake is absent or the help attempt encounters a recoverable error
- **THEN** the worker continues with any enabled city chores and account progression
- **AND** it leaves the Alliance Help outcome out of the end-of-run and force-stop character failure reports

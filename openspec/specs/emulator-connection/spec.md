# Emulator Connection Specification

## Purpose

Discover the selected MuMu instance and deliver screenshots and Android input from the same connection.

## Requirements

### Requirement: Resolve the emulator and device

The application SHALL resolve the emulator family in order from the explicit selection, environment, saved selection, and the default MuMu family. It SHALL honor an explicit instance index and ADB executable or serial.

#### Scenario: More than one instance is running

- **WHEN** connection has neither an effective instance index nor an explicit ADB serial and multiple instances are running
- **THEN** connection fails with a request to select an instance index

#### Scenario: A running instance is selected without a serial

- **WHEN** discovery supplies the chosen instance's local ADB port
- **THEN** the application connects to that loopback endpoint

#### Scenario: There is no usable instance

- **WHEN** no discovered running instance matches the selection
- **THEN** connection fails and reports that MuMu must be running with ADB enabled

### Requirement: Validate native capture and fall back to ADB

The connection SHALL prefer MuMu renderer frames when they agree with an ADB screenshot from the chosen device. It SHALL measure capture latency to scale screen timeouts.

#### Scenario: Native capture fails validation

- **WHEN** the native frame is invalid, unavailable, or inconsistent with the ADB screenshot
- **THEN** the connection uses ADB screenshots

#### Scenario: The verified native renderer fails later

- **WHEN** an active renderer fails during capture
- **THEN** the connection switches to ADB screenshots and updates timing for the slower capture path

### Requirement: Publish normalized captures and map input

The connection SHALL normalize screenshots to 1280×720 and use the corresponding crop and scale to map tap and drag coordinates to the guest display.

#### Scenario: Two connections capture frames

- **WHEN** independent sessions capture screenshots, even for the same emulator instance
- **THEN** each writes its current PNG under its own `artifacts/<family>-<index>/<session>/` directory

#### Scenario: A click is requested on a detected control

- **WHEN** the worker receives a control's bounds in a normalized screenshot
- **THEN** it sends an Android ADB tap at the mapped center without moving the host pointer

### Requirement: Distinguish capture recovery from input recovery

The connection SHALL reconnect and retry a failed capture once. It SHALL replay input only when ADB reports that the device was unavailable before delivery.

#### Scenario: A read-only screenshot fails

- **WHEN** the active capture path cannot return a valid frame
- **THEN** the connection reconnects to the same device and attempts one fresh capture

#### Scenario: An input command times out

- **WHEN** ADB cannot confirm whether an input reached the device
- **THEN** the connection reports the failure without replaying the input

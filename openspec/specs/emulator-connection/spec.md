# Emulator Connection Specification

## Purpose

Discover the selected MuMu instance and deliver screenshots and Android input from the same connection.

## Requirements

### Requirement: Resolve the emulator and device

The application SHALL resolve the emulator family in order from the explicit selection, environment, saved selection, and the default MuMu family. The selected running instance and ADB serial SHALL identify the same guest for capture and input. The application SHALL honor an explicit ADB executable. An explicit serial takes precedence over an inferred instance index.

#### Scenario: More than one instance is running

- **WHEN** connection has neither an effective instance index nor an explicit ADB serial and multiple instances are running
- **THEN** connection fails with a request to select an instance index

#### Scenario: A running instance is selected without a serial

- **WHEN** discovery supplies the chosen instance's local ADB port
- **THEN** the application connects to that loopback endpoint

#### Scenario: There is no usable instance

- **WHEN** no discovered running instance matches the selection
- **THEN** connection fails and reports that MuMu must be running with ADB enabled

#### Scenario: An explicit serial differs from the remembered instance

- **WHEN** the user supplies only a serial that identifies a discovered running instance different from the remembered or environment-selected instance
- **THEN** capture and input use the instance identified by the serial

#### Scenario: The index and serial conflict or the serial is unknown

- **WHEN** an explicit serial belongs to a different instance than the explicit index, or the serial identifies no discovered running instance
- **THEN** the application reports the invalid selection before opening capture or sending input

### Requirement: Validate native capture and fall back to ADB

The connection SHALL prefer MuMu renderer frames when they agree with an ADB screenshot from the chosen device. It SHALL measure capture latency to scale screen timeouts.

#### Scenario: Native capture fails validation

- **WHEN** the native frame is invalid, unavailable, or inconsistent with the ADB screenshot
- **THEN** the connection uses ADB screenshots

#### Scenario: Releasing the rejected renderer also fails

- **WHEN** closing a renderer rejected at startup raises a cleanup error
- **THEN** the application logs that error and continues through ADB capture

#### Scenario: The verified native renderer fails later

- **WHEN** an active renderer fails during capture
- **THEN** the connection switches to ADB screenshots and updates timing for the slower capture path

### Requirement: Publish normalized captures and map input

The connection SHALL normalize screenshots to 1280×720 and use the corresponding crop and scale to map tap and drag coordinates to the guest display.

#### Scenario: Two connections capture frames

- **WHEN** independent sessions capture screenshots, even for the same emulator instance
- **THEN** each keeps its latest normalized frame in memory under a distinct handle without writing a routine PNG

#### Scenario: A diagnostic exports a capture

- **WHEN** a screenshot diagnostic requests a PNG
- **THEN** it writes the captured frame to the requested path or the session's default `artifacts/<family>-<index>/<session>/` directory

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

### Requirement: Query and shut down the paired emulator by index

MuMu lifecycle operations SHALL use the explicitly selected instance index. Lifecycle monitoring SHALL distinguish a stopped process from an unavailable status query.

#### Scenario: The emulator loses ADB connectivity

- **WHEN** the selected MuMu process is still running but the device cannot be reached over ADB
- **THEN** lifecycle monitoring reports that the process is running

#### Scenario: MuMu Manager reports an unavailable or invalid status

- **WHEN** a lifecycle query fails or lacks a valid process state for the selected instance
- **THEN** the controller has no evidence that the emulator stopped

#### Scenario: The controller requests shutdown

- **WHEN** a linked controller closes with a running emulator selected
- **THEN** MuMu Manager receives a shutdown request for that instance index

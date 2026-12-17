## MODIFIED Requirements

### Requirement: Resolve the emulator and device

The application SHALL resolve the emulator family in order from the explicit selection, environment, saved selection, and the default MuMu family. The selected running instance and ADB serial SHALL identify the same guest for capture and input. An explicit serial takes precedence over an inferred instance index.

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

# Screen Recognition Specification

## Purpose

Interpret Vietnamese game screens and supply actionable control locations and diagnostic evidence.

## Requirements

### Requirement: Classify screens using visual evidence

The detector SHALL use game templates and OCR to classify City, World Map, loading, chat, mailbox, resource search and dispatch screens, and supported VIP and Campaign screens.

#### Scenario: Loading overlays a visible HUD

- **WHEN** the loading logo appears over City or World Map controls
- **THEN** the detector returns Loading if requested among the candidate states, or Unknown if excluded

#### Scenario: A network disconnect dialog overlays a game screen

- **WHEN** the detector verifies both the **Đã ngắt kết nối mạng** title and its **Xác nhận** button
- **THEN** it reports the network disconnect with the button location when requested among the candidate states, or Unknown if excluded

#### Scenario: Similar dispatch controls are ambiguous

- **WHEN** template evidence does not clearly distinguish competing dispatch controls
- **THEN** the detector checks the text label and returns Unknown if the label cannot verify a candidate

#### Scenario: A previously learned button moves

- **WHEN** a cached button position fails visual verification on the current frame
- **THEN** the detector falls back to template search

### Requirement: Read details appropriate to the detected screen

The detector SHALL provide search slider level and active tab on a supported search panel and report route and coordinate evidence for a resource result when those details are requested.

#### Scenario: Coordinates and a green route are visible

- **WHEN** a resource result supplies readable map coordinates and a detected green incoming route
- **THEN** the result contains the coordinates and route evidence

#### Scenario: The World Map omits the march counter

- **WHEN** World Map is recognized and its march counter cannot be read
- **THEN** the account read reports zero armies and identifies the assumption in its evidence

#### Scenario: An amount is unreadable

- **WHEN** OCR cannot read one of the four top-bar resource amounts
- **THEN** that resource remains unknown while the other amounts can still be used

### Requirement: Observe delayed menus before failing

The shared menu wait SHALL allow an initial scan plus at least five fresh rescans when an expected screen remains missing, even after the nominal deadline.

#### Scenario: The last minimum rescan reveals the menu

- **WHEN** a control transition becomes visible on the fifth rescan
- **THEN** the wait succeeds without requiring another tap

#### Scenario: A known interruption covers farming controls

- **WHEN** the farming worker detects an actionable Mailbox, Chat, or supported popup
- **THEN** it attempts to close the interruption and reclassifies from a fresh frame

### Requirement: Recognize screenshot text on the CPU

The portable worker SHALL recognize Vietnamese screenshot text using CPU inference. Region detection SHALL return recognized text, confidence, and bounds in full-frame coordinates. A pre-cropped line SHALL support recognition without running text detection.

#### Scenario: A cropped region contains a Vietnamese control label

- **WHEN** the caller requests detection on an enlarged crop taken from a screenshot
- **THEN** recognized labels retain their Vietnamese characters and the returned boxes map back to the original screenshot positions
- **AND** the caller receives a confidence for each returned label

#### Scenario: The caller already knows the line bounds

- **WHEN** the caller requests recognition only for a crop containing a resource amount, coordinate, or price
- **THEN** the worker returns the recognized line without running text detection or line orientation

#### Scenario: A crop has no reliable text

- **WHEN** the crop is empty, falls outside the frame, or yields no usable recognition
- **THEN** the OCR helper returns an empty result and the caller can use its existing unknown or retry behavior

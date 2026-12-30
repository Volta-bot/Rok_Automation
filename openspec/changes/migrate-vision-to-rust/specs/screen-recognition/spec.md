# Screen recognition spec delta

## ADDED Requirements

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

## Context

The farming worker already reaches City for enabled account chores after dispatch and before rotation. The controller windows share their checkbox definitions, and Single Controllers pass live options through per-instance flag files.

## Goals / Non-Goals

### Goals

- Tap either pumpkin marker from a fresh City screenshot and support pumpkin collection as the sole City chore.
- Route genuine failures through the existing conditional PNG reporter.
- Preserve the normal account workflow when the carrier is offscreen.

### Non-Goals

- Camera movement, waiting for the carrier, or tracking it across frames.
- Verifying an event reward after the tap.

## Decisions

- Run the scan after City entry and before chores that can change the camera or open menus. Verify the same capture used to locate and tap the marker.
- Match tight crops of both supplied variants across scales with the existing template matcher so that the click lands on the marker and does not depend on its position.
- Treat a successful scan with no match as a completed check. Log capture, City verification, template processing, and input failures and preserve the last available frame through the existing reporter.
- Store the setting in a per-instance flag and read it at each eligible City checkpoint.

## Risks / Trade-offs

- The carrier can move between capture and tap, so use the newest screenshot and send one click without retrying stale coordinates.
- The supplied screenshots show different marker scales, so check both captures and unrelated City markers to calibrate the match threshold.

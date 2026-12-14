# Design

## Context

Native capture, desktop workers, and CLI workers already share MuMu discovery. The desktop supplies a worker state directory, the capture layer has limited ADB recovery, and the recognizer already knows the City and World Map HUDs.

## Goals / Non-Goals

Keep capture, input, and worker state bound to the selected guest. Preserve current file formats, command options, and city task order. Emulator manager behavior and account traversal rules are outside this change.

## Decisions

- Resolve serials against discovered running guests before opening capture. An explicit index must agree with a supplied serial. Frame similarity alone cannot establish guest identity.
- Use the existing desktop directory layout from the resolved instance. Apply an explicit worker directory or file override as supplied. Existing state for instance 0 stays in the base directory.
- Check normalized startup captures for the existing City and World Map recognition signals. A bounded wait accommodates slow guests. Startup ad dismissal still verifies a fresh frame before recognizing the view.
- Use the existing renderer cleanup policy at startup and during capture. Keep failures to release a renderer out of the fallback path.
- Treat an empty resource search as normal account completion at the search loop. Share repeated operations at their current layer and preserve each caller's public entry point.

## Risks / Trade-offs

- Existing automation that deliberately used a serial outside the selected MuMu guest now receives a connection error. The error identifies the conflicting selection.
- Files previously written to the base directory by a different CLI instance stay where they are. They cannot be attributed to an instance reliably, so this change leaves migration to explicit file selection.

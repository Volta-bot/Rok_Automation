# Design

## Context

`FarmingController` uses a common city-task path after filling march slots, finding every slot occupied, or exhausting the search plan. The path verifies City and then runs collection and forging. The CLI also uses it for standalone city tasks. The desktop already has an Alliance Help & Tech placeholder and a handshake test button. Its worker launcher supplies `ROK_STATE_DIR` and locks the selected instance.

## Goals / Non-Goals

### Goals

- Share one handshake action between post-farming execution and the diagnostic.
- Keep the common case to one current screenshot for the action and a small visual check around the learned position.

### Non-Goals

- Technology selection and donations.
- Changes to alliance resource gathering, reward flow, or general screen recovery.

## Decisions

### Reuse the static template matcher

Add a handshake template under `templates/alliance/` based on the supplied HUD reference, which shows the handshake immediately left of the three-dots menu. Crop around the hand emblem to exclude the red notification count and adjacent menu. Use the existing normalized frames and `ScreenDetector.locate_template` with a lower-right menu region. Use the detector's worker-local pinned position and small nearby search first. A failed cache check falls through to one region search on the same frame. A fixed coordinate was considered and would be sensitive to UI movement and missing icons.

### Use one shared action with caller-specific view checks

Keep the action in the automation layer, use the same snapshot to verify supported HUD and locate the icon, and issue one `game.click` on the verified bounds. Disallow World Map for automatic calls and allow it for diagnostic calls. The action returns whether it tapped or skipped, with operational errors available for the caller to handle. City recovery is already handled by the post-farming path. A separate diagnostic matcher would make test results less representative of the farming behavior.

### Attempt help before any city zoom or menu opens

Pass an explicit post-farming setting through the existing city-task path. A help-only run still enters the verified City path, and the standalone city-task entry point keeps its current scope. Catch recoverable help errors around the help call so collection and forging can still run. Keep help outside `failed_actions` and the city chore success callbacks. Running help after the forge was considered. Running before it gives detection the normal City HUD before zooming or opening menus.

### Route the option and test through the selected worker

Replace the existing placeholder checkbox with Alliance Help and use a dedicated `alliance_help.flag` in the selected instance's state directory. Write the setting at farming startup and on a live toggle, using the same instance routing as the other options. Read it when the farming worker reaches each city-task checkpoint. Wire the existing test button to `--test-alliance-help` through the locked utility launcher. The test reports tapped, skipped, or an operation error in the console. A startup-only CLI switch was considered. The flag fits the existing pattern for options that can change while a worker runs.

## Risks / Trade-offs

- Badge text, nearby icons, and changes in menu arrangement can reduce match quality. Verify the hand artwork on the current frame and exercise badge variations, stale positions, and menu lookalikes in tests.
- The City view can change after recovery reports success. Check the same frame used for handshake detection and skip automatic help if City can no longer be verified.
- A tap confirms that input was sent. The diagnostic reports the tap itself because the feature does not verify the game's help response.

## Migration Plan

The worker treats a missing Alliance Help flag as disabled. Existing settings and progress files require no migration. Standard portable builds already bundle the templates directory.

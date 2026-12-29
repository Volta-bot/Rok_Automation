# Design

## Context

`FarmingController._dispatch_army` recognizes the node card and final troop composition before tapping their controls. A recognized World Map confirms the March and produces the existing `[Troops]` log entry. The controller can also resume in the middle of a gathering flow. The capture path normalizes game frames to 1280×720, and `vision/account_label.py` exposes OCR for cropped regions and for text with bounding boxes.

## Goals / Non-Goals

Use the frames that the dispatch loop already captured and emit the result through the existing log callback. Keep estimate OCR and PNG writes off the dispatch loop. The duration models gathering the entire observed reserve at the given rate. March travel and troop load capacity fall outside that calculation.

## Decisions

- Add **Estimate Farming Time** to the shared Preferences panel built by `build_settings_button`. Read, save, and refresh it through the existing global settings store. A missing value defaults to off, including in settings files from older versions.
- Check the preference as each dispatch begins. When it is off, bypass frame retention and job submission for that march. Start the estimate worker only when a job is needed. Allow existing jobs to finish if the preference changes during a run.
- Carry the dispatched search target's resource into the estimate job. Read the `Dự trữ` row from a narrow area above the verified `Thu thập` button, whose position accounts for card placement. Associate the reserve with its row and apply integer grouping rules specific to the card. The nominal yield describes a full node, so a partially gathered node still needs its observed reserve.
- Check for a map marker over the reserve before Gather using the node frame that Search already captured. If the coordinates are known, dismiss the card and capture the centered node on the verified World Map. Drag upward briefly at a fixed X coordinate. Match the captured map patch above the old center at nearby scales to account for perspective, then tap the match. Locate X/Y relative to Gather on the moved card and verify the exact original coordinates before running the normal duplicate and incoming-route checks. Require a fresh Search result if the reopen cannot be verified.
- If the reserve is readable for the current march, locate the first pale-blue bonus slot in a bounded region to the left of the verified March button on `Quân Mới`. The slot is visible across both icon layouts. Use its edges to crop the entire percentage even if the matched March control includes extra padding. Keep the crop clear of the adjacent slot, march timer, and troop load.
- Keep emulator capture, screen recognition for navigation, input, and confirmation on the farming worker. At the verified node and troop steps, retain independent snapshots and the corresponding control locations before advancing the screen. The capture cache replaces the frame at the live screenshot handle on each capture.
- Give a single background thread per emulator a queue of estimate jobs. Submit the captured frames, account identity, march number, and confirmation outcome as each dispatch attempt finishes. Process jobs in order and release their frames when done. Try each numeric read up to three times and stop at the first valid value. For reserves, use the latest frame first and last. Use the earlier verified search-result frame on the middle attempt when available.
- Put the rate table and duration calculation in `logic/`. Format the nearest whole second as `HH:MM:SS`, with hours allowed to exceed 24. The log can be produced using only the dispatch-local values and the existing logging callback.
- Emit a separate estimate entry after confirmation once the result is ready, with the account and march from the job so the entry stays attributable after account rotation. Use the existing `[Warning]` category for an unavailable estimate so the desktop Live Log renders it in yellow. Finish pending jobs on normal completion. An unconfirmed attempt can still supply failure evidence while producing no estimate.
- Save through the existing error PNG flow after the third failed attempt for a reserve or bonus read. Each job writes its own full snapshot immediately when the read fails. Use the instance, run, and account attribution carried with the job and the existing unique filenames for repeated failures on the same account.

## Risks / Trade-offs

- Small fonts, UI variants, or a map marker that covers the reserve in both captured frames can make a field unavailable. Name the unreadable field in the warning.
- A resumed flow may begin without the node card on screen. Report the missing card in the warning for that dispatch. An export requires an observed frame where the worker attempted the read.
- The reserve is sampled before dispatch, and effective gathering conditions can change while the troop travels. Label the result as an estimate.
- The OCR engine serializes calls within each emulator process, so background reads may still contend with navigation OCR. Measure dispatch timing and estimate queue backlog under the usual emulator load before changing concurrency or retry behavior.

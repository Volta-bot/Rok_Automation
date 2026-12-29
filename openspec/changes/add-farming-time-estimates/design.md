# Design

## Context

`FarmingController._dispatch_army` recognizes the node card and final troop composition before tapping their controls. A recognized World Map confirms the March and produces the existing `[Troops]` log entry. The controller can also resume in the middle of a gathering flow. The capture path normalizes game frames to 1280×720, and `vision/account_label.py` exposes OCR for cropped regions and for text with bounding boxes.

## Goals / Non-Goals

Use the frames that the dispatch loop already captured and emit the result through the existing log callback. Keep estimate OCR and PNG writes off the dispatch loop. The duration models gathering the entire observed reserve at the given rate. March travel and troop load capacity fall outside that calculation.

## Decisions

- Add **Estimate Farming Time** to the shared Preferences panel built by `build_settings_button`. Read, save, and refresh it through the existing global settings store. A missing value defaults to off, including in settings files from older versions.
- Check the preference as each dispatch begins. When it is off, bypass frame retention and job submission for that march. Start the estimate worker only when a job is needed. Allow existing jobs to finish if the preference changes during a run.
- Carry the dispatched search target's resource into the estimate job. Read the `Dự trữ` row from a narrow area above the verified `Thu thập` button, whose position accounts for card placement. Associate the reserve with its row and apply integer grouping rules specific to the card. The nominal yield describes a full node, so a partially gathered node still needs its observed reserve.
- If the reserve is readable for the current march, OCR the first bonus slot on the final verified `Quân Mới` frame. Use the green pickaxe to locate the value when visible. Otherwise, use the first slot's position relative to the verified March button. Keep the crop clear of the adjacent percentage, march timer, and troop load.
- Keep emulator capture, screen recognition for navigation, input, and confirmation on the farming worker. At the verified node and troop steps, retain independent snapshots and the corresponding control locations before advancing the screen. The capture cache replaces the frame at the live screenshot handle on each capture.
- Give a single background thread per emulator a queue of estimate jobs. Submit the captured frames, account identity, march number, and confirmation outcome as each dispatch attempt finishes. Process jobs in order and release their frames when done. Try each numeric read up to three times on its verified snapshot, varying crop enlargement or contrast on retries and stopping at the first valid value.
- Put the rate table and duration calculation in `logic/`. Format the nearest whole second as `HH:MM:SS`, with hours allowed to exceed 24. The log can be produced using only the dispatch-local values and the existing logging callback.
- Emit a separate estimate entry after confirmation once the result is ready, with the account and march from the job so the entry stays attributable after account rotation. Use the existing `[Warning]` category for an unavailable estimate so the desktop Live Log renders it in yellow. Finish pending jobs on normal completion. An unconfirmed attempt can still supply failure evidence while producing no estimate.
- Save through the existing error PNG flow after the third failed attempt for a reserve or bonus read. Each job writes its own full snapshot immediately when the read fails. Use the instance, run, and account attribution carried with the job and the existing unique filenames for repeated failures on the same account.

## Risks / Trade-offs

- Small fonts or UI variants can make a field unavailable. Use the localized region and visible label or icon to select it, and name the unreadable field in the warning when the estimate is unavailable.
- A resumed flow may begin without the node card on screen. Report the missing card in the warning for that dispatch. An export requires an observed frame where the worker attempted the read.
- The reserve is sampled before dispatch, and effective gathering conditions can change while the troop travels. Label the result as an estimate.
- The OCR engine serializes calls within each emulator process, so background reads may still contend with navigation OCR. Measure dispatch timing and estimate queue backlog under the usual emulator load before changing concurrency or retry behavior.

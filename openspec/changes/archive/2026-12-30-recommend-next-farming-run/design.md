# Design

## Context

The regular dispatch flow in `automation/controller.py` already keeps the final node and troop frames when estimation is enabled. A single background executor per worker runs reserve and bonus OCR through `automation/gathering_estimate.py`. `logic/gathering_time.py` calculates and formats the duration in one function. The worker checkpoints confirmed regular targets in its session summary, while the Master Controller starts separate workers through Single Controllers and can hide its window before they finish.

## Goals / Non-Goals

Keep OCR off the dispatch path, preserve per-march estimate logging, and show a local date and time the user can use to plan the next start. Scope the calculation to one execution or one Master launch. The recommendation represents when the configured share is expected to be available. The 30–40 minute runtime is planning context.

## Decisions

- **Recognize the travel timer.** Use the verified March button bounds and the already retained `Quân Mới` frame for a narrow crop inside the yellow button, beneath its label and around the time next to the hourglass. The supplied screen shows `00:00:05`. Reuse region OCR and bounded retry scales from `vision/gathering.py`. Parse a complete duration with valid minutes and seconds. A targeted crop keeps troop counts and bonuses outside the OCR input. Log a travel-read warning if needed and use the existing error PNG flow for the retained failed frame.
- **Keep the arithmetic typed.** Expose the existing rounded gathering seconds from `logic/gathering_time.py` for both the formatter and return calculation. Capture an aware UTC timestamp at the March click and retain it for the report only after World Map confirmation. Add both march legs and the gathering seconds to that timestamp. Convert to local time when formatting the recommendation.
- **Checkpoint confirmed marches before starting estimate work.** Add optional dispatch and expected return timestamps to the current execution's session report. Keep a confirmed march entry even if estimation was disabled for that march or a frame read fails. Use the existing per-worker serial queue and associate each result with its original record. Collect pending results before publishing the final report and signaling completion. Keep report writes on the worker thread so background results and regular dispatch checkpoints cannot overwrite each other.
- **Reuse the worker completion handoff.** Each Single Controller already creates an execution ID and reads the matching summary after process exit. For a Master launch, track the participating execution IDs and keep the completion callbacks alive through Master window close. Finish grouping after startup has settled and all started workers have delivered their outcomes. Accumulate the current-run reports as workers finish, so a later independent launch on the same instance cannot replace a result already collected. A standalone Single Controller uses its own report. A Master launch sends one combined result to the participating Live Logs.
- **Use one threshold per run.** Save the whole percentage via the shared settings lock and snapshot it when starting the run or Master launch. Default to 90% and accept 0–99%. With a strict greater-than comparison, 100% would always be unreachable. Retain the current per-dispatch behavior of the estimation checkbox. A confirmed dispatch with estimation disabled still contributes to the denominator when the run is reporting a recommendation.
- **Select by rank.** For `N` confirmed regular dispatches and whole percentage `P`, compute the required count as `N * P // 100 + 1`. Sort valid return timestamps and select that rank using one-based indexing. Counting all confirmed dispatches before considering estimate coverage prevents an unreadable timer or gathering duration from advancing the recommendation. Round the recommended time up to a whole minute and display it in local 12-hour time with AM or PM. Show the wait until that displayed time in parentheses, rounded up to a whole minute with a minimum of zero.

## Risks / Trade-offs

- Small timer digits or OCR errors can make a return time unavailable. Bound retries and treat unavailable or malformed readings as missing while leaving the confirmed dispatch in the count.
- Worker results may arrive in a different order from dispatches. Associate each result with its dispatch record and complete aggregation only after worker finalization.
- A failed or stale summary can hide a worker's count. Require the same execution ID and a trustworthy dispatch total for every started worker before calculating a recommendation. Report the unavailable input if the total is unknown.

## Migration Plan

Load older settings with the 90% default threshold. Accept older session reports without return data for their existing dashboard and recovery uses. Build each recommendation from the current execution's confirmed regular dispatches.

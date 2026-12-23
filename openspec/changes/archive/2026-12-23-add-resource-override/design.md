# Design

## Context

Both controllers already use a shared farming-options factory. Master snapshots those values into each selected Single Controller before that controller builds the worker command. The worker's startup reads the governor label and march count together on the World Map. Its search loop can also resume a gathering screen that was already open before the worker started.

## Goals

Use one override value per worker run across all account scopes. Keep the existing march-slot, retry, duplicate-node, and dispatch-confirmation checks available during override farming.

## Decisions

- Store the checkbox and dropdown as shared Tkinter variables with unchecked and Gold defaults, and present them as a row under Core Farming Options. Use the existing resource enum for the dropdown and make it read-only. Master can transfer both values through its existing options snapshot, including a cleared checkbox on a subsequent launch.
- Pass the selected value through `--resource-override` only when Auto Farm Resources and Override Resource are enabled. Parse it before connecting to the emulator and pass the typed value to the farming controller. The worker command fixes the selection at startup and requires no new persistent flags or state migration.
- Set the override as the preferred resource before any resource-selection fallbacks. Request march-counter details without account-label OCR on the main World Map read and its retries. For startup inside the gathering flow, use only the march-count read. Use a known name from account rotation where available for reporting and recent-node history. If no name was supplied, display the generic current-account label and keep coordinate deduplication local to that character's farming cycle.
- Keep the existing search plan and stockpile-based fallback. Try the selected resource from level 8 down to level 5 first. When it has no usable node, reuse the fallback search ordering to prioritize the lowest readable stockpile among remaining candidates. Bypass the optional alliance-node stage while the override is active so normal search starts with the selected resource.
- Verify the selected tab and level before submitting a search. For a result or troop screen that was already open, require evidence that it came from the worker's search for the current target before continuing. Otherwise recover to the search flow or stop safely. Account rotation may read names to identify characters for login and progress.

## Risks / Trade-offs

- A result or troop screen left over from a previous session can contain a different resource. Exercise startup and recovery from each such screen so the worker never submits the stale march under the override.
- A character without a known name cannot safely use recent-node history from an earlier run. Keep in-cycle duplicate detection active and use persistent history only with a known character name.

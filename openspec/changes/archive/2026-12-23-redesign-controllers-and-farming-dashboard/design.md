# Design

## Context

Both controllers use the same Tkinter styling, while workers persist separate JSON reports per emulator. A report stores the estimate for each recorded target and the time of the latest save. It does not store a timestamp for each march and is replaced as runs change. The worker already confirms normal march dispatches at a single point before updating its report and emitting the console line.

## Goals / Non-Goals

**Goals**

- Use shared styles and a shared resource dashboard across both Tkinter windows.
- Keep historical totals durable across normal multi-instance operation, force stops, and report resets.
- Keep dashboard reads responsive, with the existing session files available for active and latest run totals.

**Non-Goals**

- Verify resources delivered to the in-game stockpile.
- Import older run estimates into dated history or maintain a per-account historical report.

## Decisions

### Keep monitoring visible and put configuration in a dedicated view

Use near-black violet surfaces, bright resource accents, and a saturated violet-to-pink fade on Start and the header accent. Match the ROKauto monogram in the window header and Windows application icon. Use the native black caption with white text on supported Windows versions. Use rounded controls and tinted resource tiles with consistent line icons and visible labels. Preserve clear keyboard focus and check Start text contrast across the full fade. [Geist colors](https://vercel.com/geist/colors) · [Tremor Dashboard](https://dashboard.tremor.so/details)

Use 11-point body text, 22-point window headings, and a 12-point live log. Adjust dashboard number sizes to fit their tiles. Render an outline-free version of the ROKauto header mark with antialiased edges at the display's DPI.

Place the Single Controller's persistent run toolbar and dashboard above its workspace. A directly opened Single Controller begins in Automation Options, which contains farming options, quick farming scopes, and signed-in accounts. Starting automation selects Live Log. Master-opened Single Controllers begin in Live Log. Place the Master Controller's dashboard above a workspace that opens to the instance list with startup status. Put shared controls in Launch Options and keep Start visible in both views.

### Record confirmed marches once in a shared local database

Store a row per newly confirmed normal gathering march in a SQLite database under the shared local state directory. Use the standard library and keep the existing JSON format for run recovery, reports, and compatibility. A shared database allows independent worker processes to append without one worker overwriting another's history. Date the row at confirmation, use the existing resource and level yield calculation, and store the resulting estimated amount with the row so earlier estimates stay stable.

Use emulator family and instance index for reporting scope. Resolve one history path before launching GUI workers and pass it to the subprocesses alongside their separate session paths. Direct CLI workers use the same shared default for that installation. Give each new confirmation a unique event ID and reuse it for write retries. Insert with a uniqueness constraint on that ID. Loading old checkpoints, displaying saved totals, and refreshing a dashboard never insert a march.

Use short write transactions, a bounded wait for temporary database locks, and indexes for timestamp range queries by emulator scope. If history cannot be saved, report the failure through the worker log and continue the existing session reporting path. Query failures surface an unavailable state in the history view.

### Use the data source that matches the selected period

Current Run defaults to zero and counts dispatches after each new launch. The per-instance session report carries a run identifier, an offset separating new dispatches from resumed checkpoint targets, and the prior run's targets. This leaves the account recovery checkpoint usable and lets Last Run show the prior result while a new run is active. When the worker exits, the result becomes Last Run and Current Run returns to zero. On force stop, the GUI marks the matching report ended after the worker exits. Legacy reports can supply Last Run before the first new launch. Master combines the selected run view across discovered instances.

The four historical views read dated records only. Single filters by its selected instance. Master includes all locally recorded MuMu instances, regardless of their launch selection or current discovery state. Compute the rolling cutoff from one UTC reference time, aggregate by resource, and show the earliest recorded dispatch date in scope as the start of available history. Use the existing Tkinter event loop to apply results and keep history reads off the UI thread. Discard stale results if the user changes period or emulator before a read finishes.

## Risks / Trade-offs

- **Older reports have incomplete timestamps.** Keep their run totals available through the existing report format. Display the history start date so historical periods are easy to interpret during rollout.
- **Several workers can write at once.** Verify concurrent inserts and a single contribution per event with an isolated database shared by multiple workers.
- **The worker can stop between updating history and publishing its session report.** Persist a confirmation promptly in the history and publish the existing run checkpoint independently. Test interruption and retry with persisted confirmation IDs and avoid reconstructing dated history from run snapshots.
- **Totals are estimates.** Label both dashboards as estimated yields from dispatched normal gathering marches.

## Migration Plan

Create the history database on first recorded dispatch and open existing JSON reports as before. Restarting an existing installation leaves its saved reports available. An older application build can still use its JSON reports and the history file remains available if the update is reapplied.

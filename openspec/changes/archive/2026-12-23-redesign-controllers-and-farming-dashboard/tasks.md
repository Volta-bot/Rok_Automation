# Tasks

## 1. Farming history and report integration

- [x] 1.1 Add shared local history storage and period queries. Test rolling cutoffs, per-instance and MuMu-wide aggregation, empty and unreadable history, concurrent writes, and idempotent event retries.
- [x] 1.2 Record confirmed normal marches from the worker and resolve the shared path for GUI and CLI runs. Test qualifying and excluded actions, checkpoint resume, and legacy JSON compatibility.

## 2. Shared dashboard and Single Controller

- [x] 2.1 Build shared dark styles, the violet-to-dusty-pink Start and header accents, and the estimated resource dashboard with a keyboard-accessible period selector. Verify Start text contrast across the fade, focus visibility, status text, and legibility at the minimum supported window size.
- [x] 2.2 Reorganize the Single Controller around the persistent run toolbar, Live Log, and Automation Options. Exercise start, pause, resume, stop, account controls, Help, and Settings through the normal GUI paths.
- [x] 2.3 Connect Single Controller totals to the selected instance's live and historical data. Test instance and period changes, completed and interrupted runs, and a progress reset that preserves dated history. Update in-app Help to explain the estimates and history start date.

## 3. Master Controller

- [x] 3.1 Reorganize the Master Controller around its instance list, startup statuses, and Launch Options. Test that changing views preserves selections and that the existing launch handoff still applies the chosen options only to selected instances.
- [x] 3.2 Connect combined run and historical totals to the Master dashboard. Test refresh across two instances, inclusion of stopped or previously discovered instances in history, and independence from launch selection. Document both dashboard scopes in the README.

## 4. Integration verification

- [ ] 4.1 Run `python -m unittest discover -s tests` and verify both windows on Windows with local MuMu and ADB. Check live dashboard updates during a normal march, period switching, and layout at default and minimum sizes.
  - Both layouts passed default and minimum size checks on Windows with simulated dispatch data. ADB was available and no MuMu instance was running during verification, leaving the live march check pending.

## 5. Run selector and branding refinements

- [x] 5.1 Separate Current Run and Last Run in both dashboards. Verify that fresh and resumed runs start at zero, prior results stay visible, and a force stop promotes only the ended run's dispatches.
- [x] 5.2 Add vibrant violet-to-pink accents, rounded surfaces, labeled icons, and the ROKauto application icon. Verify the source launchers, Windows bundle, and layouts at normal and scaled sizes.

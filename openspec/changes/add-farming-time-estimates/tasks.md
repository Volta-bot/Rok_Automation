# Tasks

## 1. Read the gathering inputs

- [ ] 1.1 Read the resource type and `Dự trữ` amount from the verified node card. Verify that the Vietnamese Gold example produces `373897` and that coordinates or level text cannot supply the reserve.
- [ ] 1.2 Read the bonus beside the green pickaxe from the final `Quân Mới` frame. Verify that the supplied composition yields `269.5` when `+85%` is adjacent and that a missing pickaxe field yields no bonus.

## 2. Calculate and log the estimate

- [ ] 2.1 Implement the calculation for all four hourly rates and format the duration to the nearest second. Verify the Gold example yields `02:11:25` and that an estimate can exceed 24 hours.
- [ ] 2.2 Add reserve, bonus, and duration to the normal march confirmation log. Verify that a confirmed dispatch with an unreadable field logs one yellow warning in the desktop Live Log and that an unconfirmed dispatch produces no estimate. Exercise consecutive marches to verify readings stay tied to the current dispatch.
- [ ] 2.3 Save the full failing frame through the error PNG reporter when the reserve or gathering speed bonus cannot be read. Verify each PNG matches the frame used for the attempted read even when captures reuse a handle. Verify that a disabled setting or absent screen produces no PNG and that a write failure allows farming to continue.

## 3. Verify the dispatch flow

- [ ] 3.1 Run `python -m unittest discover -s tests` and verify the two Vietnamese screens with the provided captures and, when available, a local MuMu farming run in 16:9. Verify that an unreadable estimate on one account allows the run to finish that account's farming and continue to the remaining accounts.

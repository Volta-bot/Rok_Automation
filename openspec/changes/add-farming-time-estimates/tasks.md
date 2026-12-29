# Tasks

## 1. Read the gathering inputs

- [ ] 1.1 Read the resource type and `Dự trữ` amount from the verified node card. Verify that the Vietnamese Gold example produces `373897` and that coordinates or level text cannot supply the reserve.
- [ ] 1.2 Read the bonus beside the green pickaxe from the final `Quân Mới` frame only when the current reserve is known. Verify that the supplied composition yields `269.5` when `+85%` is adjacent, that a missing pickaxe field yields no bonus, and that a failed or absent reserve read skips bonus OCR.
- [ ] 1.3 Try each numeric read up to three times on its captured frame. Verify that a success on the second or third attempt uses that value, and that three failed reserve attempts skip the bonus read.

## 2. Process and report estimates in the background

- [ ] 2.1 Implement the calculation for all four hourly rates and format the duration to the nearest second. Verify the Gold example yields `02:11:25` and that an estimate can exceed 24 hours.
- [ ] 2.2 Pass independent frame snapshots and dispatch identity to one background worker per emulator. Verify an intentionally delayed estimate allows the next dispatch or account to proceed and that normal completion finishes pending jobs.
- [ ] 2.3 Log reserve, bonus, and duration for each confirmed march once its estimate is available. Verify that delayed results show the original account and march, that an unreadable field logs one yellow warning in the desktop Live Log, and that an unconfirmed dispatch produces no estimate.
- [ ] 2.4 After three failed attempts, save only the full frame used for the final attempt through the error PNG reporter. Verify the correct frame and account after subsequent captures or rotation. Verify that a successful retry, disabled setting, or absent node card produces no PNG for that read and that a write failure allows farming to continue.

## 3. Add the shared preference

- [ ] 3.1 Add the **Estimate Farming Time** checkbox to both controllers through the shared Preferences panel. Verify that it defaults to off, persists after restart, and reflects changes made in the other controller.
- [ ] 3.2 Check the shared setting at the start of each dispatch. Verify that the disabled path retains no estimate frames and starts no jobs, reads, warnings, or estimate PNGs, even when **Save Error PNGs** is on. Verify that changing the setting takes effect on the next dispatch.

## 4. Verify the dispatch flow

- [ ] 4.1 Run `python -m unittest discover -s tests` and verify the two Vietnamese screens with the provided captures and, when available, a local MuMu farming run in 16:9. Verify that an unreadable estimate on one account allows the run to finish that account's farming and continue to the remaining accounts.
- [ ] 4.2 When a local MuMu setup is available, measure dispatch timing and estimate queue backlog with one emulator and with the usual number of running instances. Record the measurements for review.

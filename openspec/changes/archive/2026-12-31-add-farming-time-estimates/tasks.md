# Tasks

## 1. Read the gathering inputs

- [x] 1.1 Use the resource from the dispatch target and read `Dự trữ` from the verified node card. Verify that the supplied node produces `373897` and that coordinates or level text cannot supply the reserve.
- [x] 1.2 Read the bonus from the first slot on the final `Quân Mới` frame only when the current reserve is known. Verify both icon layouts, that a readable adjacent bonus cannot supply a missing first value, and that a failed or absent reserve read skips bonus OCR.
- [x] 1.3 Try each numeric read up to three times. Verify that the reserve retry can use an already captured earlier frame of the same node, and that three failed reserve attempts skip the bonus read.

## 2. Process and report estimates in the background

- [x] 2.1 Implement the calculation for all four hourly rates and format the duration to the nearest second. Verify the Gold example yields `02:11:25` and that an estimate can exceed 24 hours.
- [x] 2.2 Pass independent frame snapshots and dispatch identity to one background worker per emulator. Verify an intentionally delayed estimate allows the next dispatch or account to proceed and that normal completion finishes pending jobs.
- [x] 2.3 Log reserve, bonus, and duration for each confirmed march once its estimate is available. Verify that delayed results show the original account and march, that an unreadable field logs one yellow warning in the desktop Live Log, and that an unconfirmed dispatch produces no estimate.
- [x] 2.4 After three failed attempts, save only the full frame used for the final attempt through the error PNG reporter. Verify the correct frame and account after subsequent captures or rotation. Verify that a successful retry, disabled setting, or absent node card produces no PNG for that read and that a write failure allows farming to continue.

## 3. Add the shared preference

- [x] 3.1 Add the **Estimate Farming Time** checkbox to both controllers through the shared Preferences panel. Verify that it defaults to off, persists after restart, and reflects changes made in the other controller.
- [x] 3.2 Check the shared setting at the start of each dispatch. Verify that the disabled path retains no estimate frames and starts no jobs, reads, warnings, or estimate PNGs, even when **Save Error PNGs** is on. Verify that changing the setting takes effect on the next dispatch.

## 4. Verify the dispatch flow

- [x] 4.1 Run `python -m unittest discover -s tests` and verify the two Vietnamese screens with the provided captures and, when available, a local MuMu farming run in 16:9. Verify that an unreadable estimate on one account allows the run to finish that account's farming and continue to the remaining accounts.
- [x] 4.2 When a local MuMu setup is available, measure dispatch timing and estimate queue backlog with one emulator and with the usual number of running instances. Record the measurements for review.

The live 1280×720 MuMu probe stopped at the March button. From navigation start to troop composition, it took 5.47 s with one emulator running and 6.65 s with two. The estimate handoff took 0.3 ms and 0.5 ms, and the background estimate took 391 ms and 502 ms respectively. Both reads gave 373,897 Gold at +269.5%, for 02:11:25. The second emulator's march queue was full, so simultaneous estimate work was checked by replaying the supplied screenshots with both emulators running. At one replay job per second per worker, no submissions encountered pending work. Median processing was 269 ms for one worker and 462–473 ms for two workers.

All 691 tests passed with an isolated state directory. The dispatch regression exercises delayed OCR output across account rotation and verifies that the saved PNG belongs to the original account and frame.

The follow-up replay read `+219%` from the saved iconless troop screen. The dispatch regression also verifies that two failed bonus reads on the same account produce two distinct PNGs from their respective marches. All 694 tests passed with an isolated state directory after this follow-up.

The slot-based reader recovered `+219%` and `+298.7%` from the two saved iconless screens at both observed March match sizes. Replaying the reference node with the amount obscured in its latest frame recovered `373897` from the earlier clear frame. The 76 targeted tests passed with isolated state and cover reusing existing captures.

On MuMu #0 at 2400×1080 and 270 DPI, the standard center crop hid the City-to-World control. A full-width probe opened a Gold level 8 node and used the normal dispatch and estimate code. One march was confirmed, taking the counter from 4/5 to 5/5, and the estimate logged `03:04:31` for `525,000` Gold at `+269.5%`.

## 5. Reopen a node when a marker covers its reserve

- [x] 5.1 Detect the overlap before Gather, close the node card, pan vertically once, and tap the shifted node tracked from the original center. Verify reports from the four saved blocked captures and the clear reference. Test the same-coordinate path, missing or different coordinates, and the verified Search fallback.

All 101 focused tests passed with isolated settings. The marker check flagged all four saved blocked frames and accepted the clear reference. On live MuMu #0 at 1920×1080, the close, zoom, and reopen sequence verified the same Gold node at X:1072 Y:797 and read `525000` from `Dự trữ`. The live card was clear and the test stopped before Gather.

After replacing the zoom with a vertical pan, all 103 focused tests passed with isolated settings. The updated matcher tracked the blocked node in captured before-and-after frames. A separate live close, pan, and reopen test on MuMu #0 at 1920×1080 verified the original Gold node at X:1038 Y:373 and read `525000` from its clear reserve. The live test stopped before Gather.

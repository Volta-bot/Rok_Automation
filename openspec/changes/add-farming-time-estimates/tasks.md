# Tasks

## 1. Read the gathering inputs

- [ ] 1.1 Read the resource type and `Dự trữ` amount from the verified node card. Verify that the Vietnamese Gold example produces `373897` and that coordinates or level text cannot supply the reserve.
- [ ] 1.2 Read the bonus beside the green pickaxe from the final `Quân Mới` frame only when the current reserve is known. Verify that the supplied composition yields `269.5` when `+85%` is adjacent, that a missing pickaxe field yields no bonus, and that a failed or absent reserve read skips bonus OCR.
- [ ] 1.3 Try each numeric read up to three times with bounded OCR retries before advancing the screen. Verify that a success on the second or third attempt uses that value, and that three failed reserve attempts skip the bonus read.

## 2. Calculate and log the estimate

- [ ] 2.1 Implement the calculation for all four hourly rates and format the duration to the nearest second. Verify the Gold example yields `02:11:25` and that an estimate can exceed 24 hours.
- [ ] 2.2 Add reserve, bonus, and duration to the normal march confirmation log. Verify that a confirmed dispatch with an unreadable field logs one yellow warning in the desktop Live Log and that an unconfirmed dispatch produces no estimate. Exercise consecutive marches to verify readings stay tied to the current dispatch.
- [ ] 2.3 After three failed attempts, save only the full frame used for the final attempt through the error PNG reporter. Verify that reserve failure saves just the node screen and bonus failure saves just the troop screen, including when captures reuse a handle. Verify that a successful retry, disabled setting, or absent node card produces no PNG for that read and that a write failure allows farming to continue.

## 3. Verify the dispatch flow

- [ ] 3.1 Run `python -m unittest discover -s tests` and verify the two Vietnamese screens with the provided captures and, when available, a local MuMu farming run in 16:9. Verify that an unreadable estimate on one account allows the run to finish that account's farming and continue to the remaining accounts.

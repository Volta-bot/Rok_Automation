# Tasks

## 1. March recognition and return estimation

- [x] 1.1 Read and parse the timer next to the hourglass under **HÀNH QUÂN** using the retained troop frame. Verify that `00:00:05` yields five seconds, nearby numbers are ignored, and malformed or unreadable timers are skipped after bounded retries.
- [x] 1.2 Reuse the existing gathering calculation as numeric seconds for return arithmetic while preserving the duration log. Verify the five-second one-way example, a failed timer with a successful gathering estimate, and an unreadable gathering input in `tests.test_gathering_estimate`.
- [x] 1.3 Record the March-click timestamp when a normal dispatch is confirmed and associate its optional return result with that execution's report. Drain outstanding jobs before final publication. Verify alliance and unconfirmed exclusions, preference-off and failed-read dispatch counts, and pending results through the regular dispatch flow.

## 2. Threshold and run reporting

- [x] 2.1 Add and persist the shared threshold in both controllers' Preferences. Verify the 90% default, invalid values, reopening Settings, and the threshold snapshot for an active run.
- [x] 2.2 Calculate the recommendation from the sorted UTC timestamps and format it in local time. Verify an exact percentage tie, tied timestamps, missing estimates, zero dispatches, and an all-disabled run.
- [x] 2.3 Report the standalone result at completion using the current execution's summary. Verify that older reports load and resumed recovery targets do not change the recommendation or estimate coverage.
- [x] 2.4 Collect started workers' results under each Master launch and report the combined result once in the participating Live Logs. Verify staggered completion, interleaved return times from different emulators, a closed Master window, a startup failure, an unavailable worker count, and an unrelated report.

## 3. Integration verification

- [x] 3.1 Run `python -m unittest discover -s tests` and verify the OpenSpec change with `openspec validate recommend-next-farming-run --strict`.
- [ ] 3.2 With Vietnamese MuMu, verify the timer read against the displayed **Quân Mới** value and check that the final Live Log recommendation uses the combined dispatch count when using a multi-instance launch.

Live verification is pending. OCR read five seconds from the supplied Vietnamese screenshot at its original size and at 1280×720. The desktop integration test verified the combined Live Log using mocked workers.

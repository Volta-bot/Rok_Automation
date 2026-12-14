# Tasks

## 1. Handshake Detection and Action

- [x] 1.1 Add the handshake template and lower-right menu search region. Verify recognition with City and World Map samples, different badge counts, and a menu-only frame.
- [x] 1.2 Implement the shared action using the existing verified position cache. Test cache hits, moved and absent icons, unsupported views, and at most one tap per invocation. Check that a valid cache hit needs neither the broader region search nor another screenshot.

## 2. Farming and City Tasks

- [x] 2.1 Add the per-instance Alliance Help flag and read it at the post-farming City checkpoint. Test enabled and disabled settings, an option change during a run, help-only runs, and all three existing post-farming paths.
- [x] 2.2 Attempt help after City verification and before collection or forging. Test that a failed return to City prevents the tap, that standalone city tasks omit the automatic action, and that a help miss or error allows later chores to run without adding a character failure.

## 3. Desktop Option and Diagnostic

- [x] 3.1 Add `--test-alliance-help` with the shared action. Test tapped, skipped, and error outcomes and verify that the command performs no farming, account switching, or view navigation.
- [x] 3.2 Replace the desktop placeholder with the working checkbox and connect its Test Action to the selected-instance utility worker. Test that the selected instance receives option updates and the diagnostic, that the test works with the checkbox off, and that busy safeguards reject a second worker.
- [x] 3.3 Update in-app Help and `README.md` to describe the checkbox, post-farming order, and test action. Check that the documentation matches the desktop labels and the CLI help output.

## 4. Integration Verification

- [ ] 4.1 Run `python -m unittest discover -s tests`. On MuMu, verify the desktop test from City and World Map and an enabled farming run that attempts one handshake tap after returning to City, before any enabled collection or forge action. Check the missing-icon case and the end-of-run report.

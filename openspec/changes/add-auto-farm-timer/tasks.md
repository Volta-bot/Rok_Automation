# Tasks

## 1. Countdown controls

- [ ] 1.1 Add duration entry, remaining-time display, and cancellation to the standalone Single Controller's run controls. Verify a positive duration starts one countdown and zero or malformed durations are rejected. Check that Master and its Single Controllers omit the timer control.
- [ ] 1.2 Clear the countdown on any manual automation start, instance change, or controller close. Test all three manual start actions and confirm that a canceled callback cannot start a worker or consume a newly armed timer.

## 2. Timed preset and launch

- [ ] 2.1 Resolve and apply the latest saved window or default preset at expiry using the shared preset store and schedule. Test an adjacent boundary, an overnight window, a default gap, a preset edited while the clock counts down, and an unreadable or unresolved schedule.
- [ ] 2.2 Route the timed start through the ordinary standalone start workflow. Verify the worker receives the resolved options for the armed instance, existing manual preset behavior still works, and a busy controller, held instance lock, or startup error produces feedback with no second attempt.
- [ ] 2.3 Add the duration, preset lookup, and cancellation behavior to the Single Controller Help guide. Confirm the instructions match the labels and workflow in the running app.

## 3. Integration checks

- [ ] 3.1 Run `python -m unittest discover -s tests`. On a connected MuMu instance with the Vietnamese game UI at 16:9, arm a short timer that crosses a preset boundary and verify the expected settings and one worker start. Arm another timer and use a manual start before expiry to verify cancellation.

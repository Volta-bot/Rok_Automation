# Tasks

## 1. Countdown controls

- [x] 1.1 Add the `HH:MM:SS` display, **Start**/**Stop** toggle, and adjacent **Set timer** button in a dedicated row of the standalone Single Controller's run-control card. Verify the empty, active, and stopped states, a restart from the full configured duration, and that Master and its Single Controllers omit the feature.
- [x] 1.2 Build the themed **Set timer** dialog with labeled hour, minute, and second fields and a single **Start timer**/**Clear timer** action. Verify start, replacement, clear, input validation, Tab order, Escape, and focus restoration. Check the row and popup at the minimum window width and with Windows display scaling.
- [x] 1.3 Cancel the active countdown on any manual automation start, instance change, or controller close. Test all three manual start actions and confirm that a canceled callback cannot start a worker or consume a newly armed timer.

## 2. Timed preset and launch

- [x] 2.1 Resolve and apply the latest saved window or default preset at expiry using the shared preset store and schedule. Test an adjacent boundary, an overnight window, a default gap, a preset edited while the clock counts down, and an unreadable or unresolved schedule.
- [x] 2.2 Route the timed start through the ordinary standalone start workflow. Verify the worker receives the resolved options for the armed instance, existing manual preset behavior still works, and a busy controller, held instance lock, or startup error produces feedback with no second attempt.
- [x] 2.3 Add timer setup, stop and clear behavior, and preset lookup to the Single Controller Help guide. Confirm the instructions match the labels and workflow in the running app.

## 3. Integration checks

- [x] 3.1 Run `python -m unittest discover -s tests`. On a connected MuMu instance with the Vietnamese game UI at 16:9, arm a short timer that crosses a preset boundary and verify the expected settings and one worker start. Arm another timer and use a manual start before expiry to verify cancellation.

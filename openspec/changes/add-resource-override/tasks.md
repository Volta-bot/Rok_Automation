# Tasks

## 1. Worker and command line

- [x] 1.1 Wire the validated `--resource-override` value into farming and verify that invalid values and non-farming use are rejected before emulator connection.
- [x] 1.2 Use the override without account-label or initial stockpile reads for farming, keep march-count detection active, and skip alliance-node dispatch. Verify World Map startup and its retry, startup within the gathering flow, behavior with both farming options enabled, and recent-node history with and without a known character name.
- [x] 1.3 Search levels 8 through 5 for the selected resource first and reuse the existing stockpile-based fallback. Test preference order, exhaustion of the selected resource with readable and unreadable stockpiles, a stale result or troop screen at startup, and normal march confirmation after a verified search.

## 2. Single and Master Controllers

- [x] 2.1 Add the shared **Override Resource** checkbox and dropdown under **Core Farming Options** in both controllers. Verify the unchecked default, the four choices, and the Master snapshot across checked instances.
- [x] 2.2 Pass the override from the Single Controller's main and quick farming actions only when normal farming and the override are enabled. Verify that the existing account scope flags are passed and that unchecked and tasks-only runs omit the argument.

## 3. Integration

- [x] 3.1 Run `python -m unittest discover -s tests` and `openspec validate add-resource-override --strict`.
- [x] 3.2 Verify on MuMu that both controllers show the controls under Core Farming Options and that an overridden run on the Vietnamese 16:9 game view starts with the selected resource without farming's governor-name read. Check the fallback order when the selected resource has no usable node.

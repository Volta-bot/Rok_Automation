# Tasks

## 1. Preset storage and snapshots

- [x] 1.1 Add a local preset store with serialized writes and explicit create, overwrite, and rename operations. Verify persistence, name collisions, rename without replacing values, and failed writes with temporary state directories.
- [x] 1.2 Connect preset snapshots to the existing farming option definitions and the two dropdowns. Verify a round trip preserves dropdown values when their checkboxes are off and excludes preferences outside the two sections.

## 2. Single Controller controls

- [x] 2.1 Build the preset row above both panels and wire the dropdown and save actions. Verify empty state, mouse and keyboard selection, immediate form updates, overwrite, and rename with unsaved form edits.
- [x] 2.2 Pass changed options through the existing live and start paths. Verify account display refresh, forge state, instance isolation, and next-start values through the desktop tests, including a launch handed off from Master.

## 3. Integration checks

- [x] 3.1 Run `python -m unittest discover -s tests`. Open the Single Controller to check row placement and keyboard interaction. With MuMu available, verify an applied preset reaches the selected worker through its normal start and live update paths.

## 4. Master Controller controls

- [x] 4.1 Share the preset controls and library between both controllers. Verify save, overwrite, rename, and immediate selection across windows, and check that the row fits the compact Launch Options layout.
- [x] 4.2 Apply Master presets through the existing launch snapshot. Verify the expected options reach checked instances and that selecting a preset leaves other preferences, checked rows, and running workers alone.

## 5. Startup presets

- [x] 5.1 Add an opt-in startup preset in both Settings windows. Verify independent saved choices, rename and legacy file compatibility, loading on the next launch, and Master precedence when opening Single Controllers.

## 6. Timed presets

- [x] 6.1 Move both modes into a shared Preset Loading tab. Verify the two modes are mutually exclusive, previous preferences migrate, and renames preserve both saved choices.
- [x] 6.2 Apply timed presets on launch and before farming. Verify local-time boundaries, overnight windows, option restoration, and Master launch snapshot behavior.

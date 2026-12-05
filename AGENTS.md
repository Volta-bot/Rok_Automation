# Repository Guidelines

## Project Structure & Module Organization

- `rok_automation/__main__.py` is the CLI entry point. Under `rok_automation/`, `automation/` runs farming, account rotation, and city and reward tasks. `game/` handles MuMu discovery, ADB input, and capture. `vision/` handles template matching and OCR, `logic/` handles resource selection, and `ui/` houses the Tkinter desktop app.
- `templates/` holds PNGs for the Vietnamese game UI, grouped by screen or feature. `tests/fixtures/` holds screenshots for regression tests. `packaging/` contains the PyInstaller spec, launcher, and release builder.

## Build, Test, and Development Commands

Run these commands from the repository root on Windows with Python 3.11 or newer.

- `python -m pip install -e .` installs the package and dependencies in editable mode.
- `.\run_gui.bat` opens the desktop app. `python -m rok_automation --help` lists CLI options, and `python -m rok_automation --detect-screen` checks recognition on a connected emulator.
- `python -m unittest discover -s tests` runs the test suite.
- `python packaging/build_portable.py` builds and smoke-tests the Windows x64 ZIP and writes its SHA-256 checksum in `dist/`. Install PyInstaller in the build environment first using the setup in `README.md`.

## Coding Style & Naming Conventions

Use four-space indentation, `snake_case` for modules and functions, `PascalCase` for classes, and `UPPER_SNAKE_CASE` for constants. Follow nearby type hints. Keep emulator I/O in `game/` and recognition in `vision/`. No formatter or linter is configured.

## Testing Guidelines

Use `unittest.TestCase` in `tests/test_*.py` with descriptive `test_*` method names. Mock emulator interactions with `unittest.mock` and use synthetic images or scrubbed PNG fixtures for recognition regressions. Run a single module with `python -m unittest tests.test_screen_retry`. There is no configured coverage threshold. Verify live behavior on MuMu with local ADB, Vietnamese game text, and a landscape 16:9 display. Captures normalize to 1280×720.

## Commit & Pull Request Guidelines

After verifying each completed task that changes the repository, create a local Git commit before reporting completion unless the user asks to skip or defer it. Include only changes made for that task and leave unrelated working-tree and staged changes alone. Report the commit hash in the handoff. Push only when the user asks.

Use short, imperative commit subjects such as `Add in-app Help guide to ROKauto`. In PRs, explain the behavior change, link any related issue, report tests and emulator checks, and include scrubbed screenshots for visible UI changes. Keep `state/`, `artifacts/`, and generated release files out of Git.

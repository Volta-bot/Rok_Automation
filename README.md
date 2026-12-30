# ROKauto

ROKauto is a Windows desktop automation tool for **Rise of Kingdoms** on **MuMu Player**. It uses screen recognition and ADB to farm resources across characters and signed-in Gmail accounts, with optional daily and city tasks. The game UI templates are designed for the **Vietnamese** in-game language.

## Features

- **State-driven farming:** Detects the current screen, navigates between the city, map, search, resource node and troop screens, and recovers from missed actions or unexpected dialogs. It reads the march counter and fills available slots, up to five armies.
- **Menu rescans:** When an expected screen is missing, allow an initial scan plus at least five fresh rescans before giving up, even if capture/OCR has exhausted the timeout. This applies to farming, daily rewards, account/Gmail navigation, alliance navigation and forge menus. Rescans do not mean repeating a click. Recognized accidental mailboxes are closed before retrying the interrupted resource search.
- **MuMu ads:** Startup and automation close recognized MuMu ads by matching the **Remove Ads** label and tapping the adjacent **X**. The worker captures the screen again before continuing.
- **Resource selection:** Recognizes Vietnamese and English resource keywords in governor names. Without a keyword it selects the lowest readable top-bar stockpile; if none are readable, it uses a weighted random choice favoring gold.
- **Node search:** Searches levels 8 down to 5, falls back to other resources, avoids green incoming routes and duplicate coordinates, and remembers recently farmed nodes across cycles for 30 minutes. Run summaries estimate yields from dispatched resource types and levels.
- **Character and Gmail rotation:** Traverses starred characters and switches through signed-in Gmail accounts. Rotation progress is saved and can be resumed after interruption. A successfully completed full Gmail run automatically resets its run and character progress for the next run; stopped or failed runs retain their progress. The GUI can maintain a signed-in account list, mark accounts complete, remove entries and reset run progress.
- **Daily rewards:** Optionally claims available VIP points, the free VIP chest and the campaign chest, handling already-claimed rewards and common dialogs.
- **City tasks:** The GUI can collect visible ready Food, Wood, Stone and Gold icons after a small zoom out. It can also claim a ready forge output and select Leather, Iron, Wood or Bone for production, whether or not an output was ready. Enabled city tasks run after farming each account, or immediately on the current account when farming is disabled.
- **Automatic Troop Healing:** Enable this under **Settings → Preferences** in either controller. The shared setting applies to all instances. During City tasks, the bot checks the hospital cost against the character's first stockpile reading. It confirms healing from the hospital's **Tăng tốc** button or a new hospital countdown in City View.
- **Collect Event Pumpkin:** Enable this under **Additional Automation Options** in either controller. During City tasks, it taps the pumpkin carrier's marker once if visible and moves on if the carrier is offscreen.
- **Alliance Help:** Enable the checkbox in **Additional Automation Options** to tap the handshake once after farming returns to City, before resource collection or forging. The **Alliance Help** test action checks the current City or World Map view while idle, even with the checkbox off, and skips the tap if the icon is absent.
- **Background operation:** Screenshots use MuMu's native renderer when available, checked against an ADB screenshot at startup; capture falls back to ADB if necessary. Taps use MuMu's local ADB connection, so the host mouse is not moved and the emulator can be covered. Captures are normalized to 1280×720, with corresponding coordinate mapping for input. Capture latency is measured to scale timeouts, and ADB input retries after reconnection.
- **Farming capture and recognition:** Each capture keeps a normalized frame in memory, and every new army reads a fresh screen. Search levels are read from the active resource slider and verified after each adjustment.
- **Control center:** Start, pause and stop a run, choose the account scope and optional tasks, and view logs and resource totals. The Single Controller's **⚙ Settings** menu contains **Quick Tools & Diagnostics** and **Test Actions**.

## Requirements and setup

- Windows, Python 3.11 or later, and MuMu Player with Rise of Kingdoms installed and signed in.
- Set the game's language to Vietnamese. Use a landscape 16:9 emulator display; the project normalizes screenshots to 1280×720.
- Enable local ADB debugging in MuMu and restart the instance if necessary. MuMu's bundled ADB is discovered automatically; alternatively put `adb` on PATH or set `ROK_ADB_PATH` to its executable.

For a source checkout, put a Windows x64 Rust toolchain (Rust 1.95 or newer) on
`PATH`. Build the CPU OCR extension for the same Python you use to run ROKauto.
Prepare the pinned models and runtime in the separate build environment.

```powershell
python -m pip install -e .
python -m pip install .\native\vision
python -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -e '.[reference-ocr]'
.\.venv-build\Scripts\python.exe packaging\build_vision_assets.py build\vision-assets
```

Source runs look for prepared assets in `build/vision-assets`. Set `ROK_VISION_ASSETS`
to use another prepared directory. In a development environment with the `reference-ocr`
extra installed, set `ROK_OCR_BACKEND=rapidocr` to run the CPU reference.

Start MuMu and open the game, then launch `run_gui.vbs` or `run_gui.bat`. Select a MuMu instance in the GUI before running a task. Instance names are read from MuMu; Refresh rediscovers instances. Each instance has its own saved account list and progress. The previous list and progress remain with instance #0. Open another GUI window to run a different instance; an instance can only have one active GUI worker at a time. Accounts are added manually or learned during rotation, not automatically read from Android on selection. `run.bat` offers a menu for the GUI or CLI farming.

Click **Help** in the header, or press **F1**, to open the in-app guide. It covers setup, run controls, account rotation, optional tasks, diagnostics, and less obvious actions such as the Gmail-only cycle and the idle Skip tests.

The Single Controller opens to **Automation Options**. **Start automation** switches to **Live Log** so you can follow startup and farming.

### Master Controller

Double-click `run_master.bat` to open **Launch Options**. All discovered MuMu instances are checked initially. Uncheck any you want to skip in **Instances**, adjust the shared settings, then click **Start selected**. Master opens the selected emulators as needed, waits for Android, opens Rise of Kingdoms, and starts automation in a separate Single Controller for each instance.

Each Single Controller opened by Master starts on **Live Log** and has its own controls and account list. When exactly two instances are selected, Master closes automatically after both workers confirm startup. The Single Controllers keep running independently. A failed or skipped start keeps Master open with details in **Instances**. When Rise of Kingdoms is installed in both editions, startup opens the Vietnamese Gamota edition.

### Farming dashboard

Both controllers show estimated Food, Wood, Stone, Gold, and total yields from confirmed regular gathering dispatches. **Current Run** is selected by default. It starts at zero for each launch, including when automation resumes a saved account checkpoint. **Last Run** keeps the previous result while farming and updates when the current run ends. The period selector also offers the past 7, 30, or 365 days and all recorded time. Single follows the selected emulator. Master combines run figures for discovered MuMu instances and history for all locally recorded MuMu instances.

History begins with the first recorded dated dispatch. Earlier run reports are available in **Last Run**. Resetting Gmail run progress clears the run report and keeps dated history.

### Optional DirectML OCR

DirectML runs the existing OCR models on a DirectX 12 GPU in the Windows source app. From the repository root, install the worker's ONNX Runtime package separately from the CPU runtime:

```powershell
python -m pip install -e '.[reference-ocr]'
python -m pip install --no-deps --target .\state\directml-ort onnxruntime-directml==1.24.4
```

Select **⚙ Settings → Preferences → Use DirectML for OCR** in either controller. The preference applies to the next run or diagnostic. **Check Stockpiles** exercises OCR, and Live Log shows whether the worker uses DirectML or falls back to CPU. The portable release uses CPU OCR.

### Optional NVIDIA CUDA OCR

CPU OCR is the default. To enable CUDA on a Windows source checkout, install the optional worker in a separate Python environment from the repository root. It requires a compatible NVIDIA GPU and driver.

```powershell
python -m venv .\state\cuda-venv
.\state\cuda-venv\Scripts\python.exe -m pip install 'numpy==1.26.4' 'opencv-python==4.11.0.86' 'rapidocr==3.9.2' 'onnxruntime-gpu[cuda,cudnn]==1.30.0'
```

Open the app as usual and choose **⚙ Settings → Preferences → Use NVIDIA CUDA for OCR** in either controller. The preference is saved for future launches and applies to the next run or diagnostic. **Check Stockpiles** exercises OCR, and Live Log reports when CUDA is active or the worker falls back to CPU. Each CUDA worker uses additional system RAM and GPU memory. The portable release uses CPU OCR.

## Portable Windows release

Extract the release ZIP completely, then run `ROKauto.exe`. Python, OCR models,
and dependencies are included. Keep `ROKauto-worker.exe` and `_internal/` alongside
the launcher. MuMu and the game still need the setup described above.

Packaged builds save settings, account progress, and screenshots under
`%LOCALAPPDATA%\ROKauto`; updating the extracted application preserves that data.
Source runs retain their existing project-local data paths. Personal state and
screenshots are never copied into the release.

To build on Windows x64 with CPython 3.11 or newer and Rust 1.95 or newer on `PATH`:

```powershell
python -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -e '.[reference-ocr]' pyinstaller maturin==1.10.2
.\.venv-build\Scripts\python.exe packaging\build_portable.py
```

The build verifies the pinned model and CPU runtime files from the build environment,
compiles the Rust wheel for the interpreter used by PyInstaller, and runs the
packaged worker from a fresh extraction with isolated profile and cache paths.
It writes `dist/ROKauto-windows-x64.zip` and its SHA-256 file after the smoke tests pass.
Use `--native-vision-candidate` for a separately named test archive.

For the offline release check, extract the ZIP on a clean Windows x64 system with
networking disabled and without Python, Rust, GPU inference runtimes, or OCR caches.
Run `ROKauto-worker.exe --self-test` and launch `ROKauto.exe`. The self-test checks
the Rust CPU backend, Vietnamese text, template reads, Tk, and worker CLI startup.
`ROKauto-worker.exe --help` exposes the existing CLI.

## Command line usage

Command-line runs use the same per-instance state folders as the desktop. Instance #0 uses `state/` and other instances use `state/instances/<index>/`. `ROK_STATE_DIR` and `--gmail-state` can override these defaults.

```powershell
# Farm all available characters and signed-in Gmail accounts
python -m rok_automation --farm

# Farm starred characters in the current Gmail
python -m rok_automation --farm --no-switch-gmail

# Farm the first starred character in each signed-in Gmail
python -m rok_automation --farm --current-rok-only

# Farm the active character once
python -m rok_automation --farm --no-switch-gmail --current-rok-only

# Run enabled optional routines with the same account scope and no marches
python -m rok_automation --account-tasks-only

# Cycle signed-in Gmail accounts once without farming, then return to the start
python -m rok_automation --cycle-gmail-only

# Claim daily rewards before farming, or claim them on the current account only
python -m rok_automation --farm --daily-reward
python -m rok_automation --daily-reward-only

# Run city tasks previously enabled in the GUI on the current account
python -m rok_automation --city-tasks-only

# Diagnostics
python -m rok_automation --screenshot artifacts/mumu.png
python -m rok_automation --detect-screen
python -m rok_automation --check-stockpiles
python -m rok_automation --test-alliance-help

# Select a MuMu instance or specify an ADB client/device
python -m rok_automation --farm --emulator-index 0
python -m rok_automation --farm --adb-path C:\path\to\adb.exe --adb-serial 127.0.0.1:16384
python -m rok_automation --help
```

`--emulator mumu` can be supplied explicitly. `ROK_EMULATOR` selects the registered emulator family; when set, `ROK_EMULATOR_INDEX` can also select an instance. An explicit CLI selection takes precedence over environment and saved settings. `--gmail-state PATH` changes the rotation progress file, and `--search-level` supplies a known resource level to screen detection. `--gui --show-console` launches the GUI with its console visible.

## Runtime files

Screenshot recovery reconnects to the selected emulator and tries a fresh capture once. Input is retried only when ADB confirms the device was unavailable before delivery. If a march cannot be confirmed, farming stops and leaves saved account progress available for resuming. Damaged Gmail progress is reported and preserved until you restore it or explicitly reset it in the GUI.

Static button positions are learned during each worker session and reused across characters. Each reused position is visually checked in a small local region; changed or missing buttons trigger normal detection, and different frame sizes use separate cache entries. Alliance screenshots run OCR only when a step needs text. Position caches reset when the worker restarts.

Enable **Farm Alliance Resource Node** under **Core Farming Options** to attempt one preset #1 march after daily rewards and before normal gathering. The world-map troop counter must show **0/5**. The node must have more than 50 million resources and must not be under construction. A missing commander, unreadable node, or unavailable node skips this step. Normal gathering continues from the world map using the character's previously identified resource preference. The alliance march uses one of the five available march slots.

The CLI equivalent is `python -m rok_automation --farm --alliance-resource`. Alliance tags, node coordinates, remaining resources, construction status, and check times are saved in `state/alliance_nodes.json` (or the selected instance's state directory). When the tag is unreadable, the worker checks the current account's Alliance Resource Center directly. Only verified tags update the shared cache. Each new worker checks the node on the first eligible character in each alliance. A node under construction or at or below 50 million is skipped by later characters from the same alliance for the rest of the worker run. Eligible nodes are checked again before dispatch.

A **0/4** counter beside the alliance resource-center header means no node exists. This result is saved by alliance tag and skips alliance gathering for all remaining matching accounts in that worker run, without coordinate searches or scroll retries. A new worker run checks again so newly built nodes can be detected.

The `state/` directory stores emulator selection, Gmail rotation and account records, feature flags, and recently farmed nodes. `artifacts/` holds screenshots and run output. Both directories are ignored by Git. The GUI's **Reset Gmail Run Progress** control resets rotation progress; use it when starting a fresh rotation. Treat account records and screenshots as private.

Screenshot, screen-detection and stockpile diagnostics export PNG files under `artifacts/<emulator>-<index>/<session>/` by default. An explicit `--screenshot PATH` writes to the requested path. **Save Error PNGs** is off by default. Turn it on under **Settings → Preferences** in either controller to save City task failures, the troop-healing dialog whenever it opens, and the unrecognized screen before an automatic game restart under `error/<instance>/<run-start>/`. The preference is global and shared across all instances and both controllers.

**Save Logs** is a separate preference beside **Save Error PNGs**. Enable it to write the Live Log to `run.log` in the same per-instance run folder, even for runs with no PNGs. It applies to new runs in both controllers.

Logs report elapsed seconds per successful army dispatch and per account, along with capture, detection, OCR, ADB input, wait and retry statistics. Completed account measurements are also stored under `performance` in `state/session_summary.json`. Component timings exclude nested measured work (for example, OCR is not counted twice inside detection); dispatch and account durations are overall wall-clock measurements, including pauses. Compare dispatch times and retry counts across similar runs when tuning performance.

## Development

The `rok_automation/automation` package contains the farming controller, account switching, daily rewards and city tasks; `game` contains ADB, capture and emulator discovery; `vision` handles screen and text recognition; `logic` contains resource selection and yield calculations; and `ui` contains the desktop control center. Templates are in `templates/`.

```powershell
python -m unittest discover -s tests
```

Most tests use mocks or synthetic images and do not require a running emulator. Actual game operation still depends on MuMu, ADB, the game UI and matching templates.


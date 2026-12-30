"""User-facing guide for the desktop controls and their secondary actions."""

HELP_TOPICS = (
    (
        "Setup",
        (
            (
                "Connect to MuMu Player",
                "Open Rise of Kingdoms in a running MuMu instance with local ADB debugging enabled. "
                "Set the game language to Vietnamese and use a landscape 16:9 display.",
            ),
            (
                "Emulator, instance and Refresh",
                "Select the emulator and the named instance you want to control. Refresh rediscovers "
                "instances and checks the selected connection. If the instance is unavailable, "
                "ROKauto retries the connection automatically.",
            ),
            (
                "Multiple instances",
                "Each instance has its own saved account list and progress. Open a separate ROKauto "
                "window for each instance you want to run simultaneously. Each instance supports one "
                "active worker.",
            ),
            (
                "Background operation",
                "ROKauto captures the emulator in the background, using ADB as a fallback. It sends "
                "taps through ADB, so you can cover the emulator window and keep using your mouse.",
            ),
            (
                "Use DirectML for OCR",
                "DirectML uses a DirectX 12 GPU for OCR in the Windows source app. Install the "
                "DirectML package described in README.md and enable the option in Settings → Preferences. "
                "Live Log reports the OCR backend on the next run or diagnostic.",
            ),
            (
                "Use NVIDIA CUDA for OCR",
                "The source app can use a compatible NVIDIA GPU for OCR. Set up the separate CUDA "
                "worker described in README.md, then check the option in Settings → Preferences. "
                "It applies to the next run or diagnostic. Live Log reports the active "
                "backend, and ROKauto uses CPU OCR if CUDA is unavailable.",
            ),
        ),
    ),
    (
        "Run Controls",
        (
            (
                "Restart game on unrecognized screens",
                "This is on by default in Settings → Preferences. If farming stays stuck after "
                "rescanning and trying to close the popup, ROKauto restarts the game on that "
                "emulator and resumes on the same character once City or World Map returns. "
                "The run summary lists the characters that required a restart.",
            ),
            (
                "Start Automation (F5)",
                "The two switching options set the scope for farming and optional routines. "
                "Both on farms starred RoK characters across signed-in Gmails. Gmail switching alone "
                "farms the first starred character in each Gmail. RoK switching alone farms the "
                "starred characters in the current Gmail. Both off farms the active character once.",
            ),
            (
                "Auto Farm Timer",
                "In the standalone Single Controller, select a MuMu instance, click Set timer, "
                "and choose Hours, Minutes, and Seconds. Start timer begins one countdown. "
                "Stop cancels it and keeps the duration for Start. To remove the duration, "
                "open Set timer and click Clear timer. A manual automation start cancels the countdown. "
                "When the timer expires, the app checks local time and starts with the saved "
                "preset for that window or the default in Settings → Preset Loading. "
                "The timer uses that schedule even when timed loading for manual starts is off.",
            ),
            (
                "Gmail-only cycle",
                "Turn off both farming options and all optional routines, leave Switch Gmail Accounts checked, "
                "and press Start. "
                "ROKauto cycles through the signed-in Gmails once and returns to the starting Gmail. "
                "This mode skips farming, character switching, rewards and city tasks.",
            ),
            (
                "Farm This Gmail Only / Farm This RoK Account Only",
                "The Gmail button farms within the current Gmail, including its starred RoK characters. "
                "The RoK button limits farming to the current character. Both buttons override "
                "the switching options for that run and use the same scope for enabled rewards and city tasks.",
            ),
            (
                "Pause / Resume and Stop (Esc)",
                "Pause holds the worker at a safe checkpoint and changes the button to Resume. "
                "Stop ends the worker and prints estimated farming totals in Live Log. "
                "Saved rotation progress is available when you restart after a stop or failure.",
            ),
            (
                "Help (F1)",
                "Opens this guide in a separate window while the main controls remain available. "
                "Press Esc while the guide has focus to close it.",
            ),
        ),
    ),
    (
        "Farming",
        (
            (
                "Estimated resources",
                "The dashboard uses estimated yields from confirmed regular gathering marches. "
                "Current Run starts at zero and updates after each confirmed dispatch. Last Run shows "
                "the result of the most recently ended run. The selector also offers the past 7, 30, "
                "or 365 days and all recorded time. Older run reports can appear in Last Run.",
            ),
            (
                "Auto Farm Resources",
                "Fills available march slots, up to five. Searches from level 8 down to level 5 "
                "and falls back to other resource types. It avoids nodes with green incoming "
                "routes and remembers recently dispatched coordinates for about 30 minutes.",
            ),
            (
                "Override Resource",
                "Pick Gold, Stone, Food, or Wood to search first when Auto Farm Resources is enabled. "
                "ROKauto skips reading the governor name and tries the lowest readable remaining "
                "stockpile if it finds no usable node for your choice. Takes effect the next time "
                "you start farming.",
            ),
            (
                "How ROKauto picks a resource",
                "With Override Resource off, ROKauto checks the governor name for a Vietnamese or "
                "English resource keyword. If it finds no keyword, it chooses the lowest readable "
                "top-bar stockpile. If none can be read, it chooses randomly with extra weight for Gold.",
            ),
            (
                "Farm Alliance Resource Node",
                "Only attempts to farm the alliance node when no troops are out (0/5 on the "
                "world-map march counter). The character must start in World View and the node "
                "must be usable with more than 50 million resources remaining. This sends one "
                "march with preset #1 before regular gathering and uses one march slot. "
                "You can toggle this option during a run for the next character. Farm Alliance Node in "
                "Settings → Test Actions attempts one march on the current character whenever a march slot is free.",
            ),
            (
                "Farmed total",
                "The badge accumulates dispatch counts and estimated yields across runs in this window. "
                "Yields are calculated from the resource and node level when a march is dispatched.",
            ),
        ),
    ),
    (
        "Accounts",
        (
            (
                "Signed-in accounts",
                "In Live Log, expand Signed-in accounts above the log to see the selected instance's "
                "saved Gmail list. Enter an address "
                "and click Add or press Enter. Added accounts show as unknown until verified in-game. "
                "Rotation can also learn accounts it encounters. Remove deletes the saved entry "
                "from this list while leaving the Android sign-in intact.",
            ),
            (
                "Position, arrows and ✓/✕",
                "Each row shows the character's saved position, traversal direction (↓ or ↑), "
                "and how many characters have been farmed. While idle, click ✕ to mark a Gmail "
                "complete for the rotation or click ✓ to make it pending again.",
            ),
            (
                "Reset Gmail Run Progress",
                "While idle, reset Gmail and character progress and clear the current run totals "
                "and character action failures. Dated history and the account list stay saved. A full Gmail farming "
                "run automatically resets rotation progress and keeps the farming report.",
            ),
            (
                "Skip RoK account / Skip Gmail account",
                "In Settings, open Quick Tools & Diagnostics. During farming, a skip requests a switch "
                "at the next safe checkpoint if that kind of switching is enabled. A paused run resumes "
                "to process the skip. While idle, these actions can switch accounts and update saved "
                "rotation progress, including Gmail completion marks.",
            ),
        ),
    ),
    (
        "Optional Tasks",
        (
            (
                "Collect Daily Rewards",
                "Claims available VIP points, the free VIP chest and the Campaign golden chest "
                "before farming. Changes during a run apply from the next character.",
            ),
            (
                "Collect City Resources",
                "After farming, zooms out slightly and collects ready Food, Wood, Stone and Gold "
                "production icons in the city. Changes during a run apply from the next character.",
            ),
            (
                "Auto Forge Material",
                "After farming, claims finished forge output if available and starts the selected "
                "Leather, Iron, Wood or Bone production. The material choice is remembered even "
                "when the checkbox is off. Changes during a run apply from the next character.",
            ),
            (
                "Alliance Help",
                "Enable Alliance Help to tap the handshake once after farming returns to City, "
                "before collecting resources or using the forge. To test it, pick Alliance Help from "
                "Settings → Test Actions while idle. It checks the current City or World "
                "Map view and taps only if the handshake is visible, even with the checkbox off.",
            ),
            (
                "Collect Event Pumpkin",
                "Open City view on the intended character. While the Single Controller is idle, choose "
                "Settings → Test Actions → Test Collect Event Pumpkin. It scans the current view and taps a "
                "visible marker once, even with the automation checkbox off. The result appears in Live Log.",
            ),
            (
                "Buy VIP Material Chests",
                "After farming and any enabled city or forge work, buys the remaining "
                "blue-tier Rương Mảnh Bản Vẽ Tự Chọn stock and closes the VIP Shop. "
                "With the intended character open, pick VIP Shop from Settings → Test Actions "
                "to run the purchase immediately, even when the farming option is off.",
            ),
            (
                "Run optional tasks on the current character",
                "Turn off Auto Farm Resources, Farm Alliance Resource Node, and both account switches. "
                "Select the tasks you want and press Start. For a single task while idle, select Daily Rewards, "
                "City Resources, or Forge Material in Settings → Test Actions. They perform real in-game actions on "
                "the current character even when the corresponding checkbox is off.",
            ),
        ),
    ),
    (
        "Diagnostics",
        (
            (
                "Screenshot",
                "Open Settings → Quick Tools & Diagnostics for Screenshot, Detect Screen, and Check Stockpiles. "
                "Screenshot captures the selected emulator screen and saves a PNG. Live Log shows "
                "where the capture was saved.",
            ),
            (
                "Detect Screen",
                "Captures the screen and reports what ROKauto recognizes, such as the city, world map "
                "or a resource search screen.",
            ),
            (
                "Check Stockpiles",
                "Reads the visible Food, Wood, Stone and Gold amounts and reports the stockpile-based "
                "farming choice. Use it with the game's resource bar visible.",
            ),
            (
                "Live Log",
                "Shows progress, diagnostic results, warnings and errors. Copy Log copies the entire "
                "visible log to the clipboard. Clear empties the console display. Turn Auto-scroll "
                "off to read older lines while new output arrives.",
            ),
        ),
    ),
)

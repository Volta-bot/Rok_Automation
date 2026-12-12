import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from rok_automation.automation.account_switcher import AccountSwitcher
from rok_automation.automation.civilization_log import CivilizationLog
from rok_automation.automation.context import FarmContext
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import GmailIdentity, GmailRotation, GmailSwitchResult
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.flags import (
    CIVILIZATION_LOG_FLAG_FILENAME,
    civilization_logging_enabled,
    set_civilization_logging,
)
from rok_automation.ui.app import ROKAutomationApp
from rok_automation.vision.account_label import read_text_detections
from rok_automation.vision.civilization import read_governor_profile
from rok_automation.vision.screen import ScreenDetection, ScreenState, TemplateHit


class TestCivilizationLog(unittest.TestCase):
    def test_maya_profile_ocr_leaves_character_list_boxes_available(self):
        profile = np.zeros((720, 1280, 3), dtype=np.uint8)
        profile[:] = (160, 105, 25)
        cv2.putText(profile, "Maya", (477, 332), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2)
        fields = (
            ("Farm Governor", (435, 162, 180, 24), .99),
            ("Nen van minh", (442, 278, 123, 21), .99),
        )
        with patch("rok_automation.vision.civilization.read_text_detections", return_value=fields):
            self.assertEqual(read_governor_profile(profile), ("Farm Governor", "Maya"))

        cards = np.full((90, 320, 3), 255, dtype=np.uint8)
        cv2.putText(cards, "Maya Farm", (12, 62), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (10, 10, 10), 3)
        detections = read_text_detections(cards, (0, 0, 320, 90), upscale=1)
        self.assertEqual(" ".join(text for text, _, _ in detections), "Maya Farm")
        self.assertTrue(all(w > 0 and h > 0 for _, (_, _, w, h), _ in detections))

    def test_flag_controls_ocr_for_each_completed_character(self):
        lines = []
        log = CivilizationLog(lines.append)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / CIVILIZATION_LOG_FLAG_FILENAME
            with patch("rok_automation.automation.civilization_log.civilization_logging_enabled",
                       side_effect=lambda: civilization_logging_enabled(path)), \
                 patch("rok_automation.automation.civilization_log.read_governor_profile",
                       return_value=("Farm", "Đức")) as read:
                log.finish_character("First", 0, "farms@example.test")
                log.observe_profile("unchecked")
                log.log_summary()
                self.assertEqual(lines, [])
                read.assert_not_called()

                set_civilization_logging(True, path)
                log.finish_character("Second", 1, "farms@example.test")
                log.observe_profile("checked")
                set_civilization_logging(False, path)
                log.finish_character("Third", 2, "farms@example.test")
                log.observe_profile("unchecked again")
                read.assert_called_once_with("checked")
                log.log_summary()
        self.assertIn("[Civilization] Đức | Farm | starred position 2 | farms@example.test", lines)

    def test_existing_profile_detector_notifies_observer_before_settings(self):
        game = Mock()
        detector = Mock()
        detector.detect.return_value = ScreenDetection(ScreenState.UNKNOWN, 0.0, ())
        settings = TemplateHit(0.95, (1100, 620, 65, 65))
        detector.locate_template.side_effect = [None, settings]
        switcher = AccountSwitcher(game, detector)
        switcher.on_governor_profile = Mock()
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        with patch.object(switcher, "_find_login_confirmation_yes", return_value=None), \
             patch.object(switcher, "_starred_accounts_header_bounds", return_value=None), \
             patch.object(switcher, "_regular_accounts_header_bounds", return_value=None):
            self.assertEqual(
                switcher._detect_menu_state(Path("profile.png"), frame),
                ("governor_profile", settings.bounds, settings.confidence),
            )
        self.assertIs(switcher.on_governor_profile.call_args.args[0], frame)
        game.click.assert_not_called()

    def test_farming_summary_keeps_first_starred_example_and_observes_gmail_switch(self):
        identity = GmailIdentity(email="farms@example.test")
        profiles = {
            "starting": ("Farms Middle", "Đức"),
            "left": ("Farms Left", "Duc"),
            "right": ("Farms Right", "Pháp"),
        }
        logs = []
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            controller = FarmingController(
                Mock(), detector=Mock(), log=logs.append,
                gmail_state_path=root / "gmail.json", signed_in_accounts_path=root / "accounts.json",
                session_summary_path=root / "summary.json",
            )
            gmail = Mock()
            characters = Mock()
            gmail._register_current.side_effect = GmailRotation.mark_farmed

            def switch_gmail(_rotation, **kwargs):
                if kwargs.get("observe_only"):
                    self.assertIsInstance(gmail.rok_menus.on_governor_profile, Mock)
                    return GmailSwitchResult(identity, False)
                gmail.rok_menus.on_governor_profile("right")
                return GmailSwitchResult(identity, True)

            def switch_character(traversal, *, on_initialized):
                if traversal.direction is None:
                    characters.on_governor_profile("starting")
                    characters.on_governor_profile("starting")
                    traversal.current_index = traversal.skipped_index = 1
                    traversal.direction, traversal.total_accounts, traversal.anchored_to_top = 1, 3, True
                    on_initialized(1, 3, 1)
                    traversal.current_index = 0
                    return "Farms Left"
                characters.on_governor_profile("left")
                traversal.current_index = 2
                return "Farms Right"

            gmail.switch_to_next.side_effect = switch_gmail
            characters.switch_to_next.side_effect = switch_character
            contexts = [(FarmContext(account_name=name), None) for name, _ in profiles.values()]
            with patch("rok_automation.automation.controller.GmailSwitcher", return_value=gmail), \
                 patch("rok_automation.automation.controller.AccountSwitcher", return_value=characters), \
                 patch.object(controller, "_run_account_with_skip", side_effect=contexts), \
                 patch("rok_automation.automation.civilization_log.civilization_logging_enabled", return_value=True), \
                 patch("rok_automation.automation.civilization_log.read_governor_profile", side_effect=profiles.__getitem__):
                controller.run()

        civilization = [line for line in logs if line.startswith("[Civilization]")]
        self.assertEqual(civilization, [
            "[Civilization] Farms Middle | Đức",
            "[Civilization] Farms Left | Duc",
            "[Civilization] Farms Right | Pháp",
            "[Civilization] First character per civilization",
            "[Civilization] Đức | Farms Middle | starred position 2 | farms@example.test",
            "[Civilization] Pháp | Farms Right | starred position 3 | farms@example.test",
        ])

    def test_checkbox_loads_and_saves_the_selected_instances_flag(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Tk display unavailable")
        self.addCleanup(root.destroy)
        root.withdraw()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        app = ROKAutomationApp(
            root, session_summary_path=None, daily_reward_flag_path=path / "daily_reward.flag",
            gmail_state_path=path / "gmail.json", signed_in_accounts_path=path / "accounts.json",
        )

        def select(index):
            label = f"Instance #{index}"
            app._instances = {label: EmulatorInstance(index, label)}
            app.instance_choice.set(label)
            with patch.object(app, "check_emulator_connection"):
                app._select_instance()

        widgets = [root]
        checkbox = None
        while widgets and checkbox is None:
            widget = widgets.pop()
            if isinstance(widget, tk.Checkbutton) and widget.cget("text") == "Log Civilizations":
                checkbox = widget
            widgets.extend(widget.winfo_children())
        self.assertIsNotNone(checkbox)

        select(1)
        first = app._state_path(CIVILIZATION_LOG_FLAG_FILENAME)
        self.assertFalse(app.opt_log_civilizations.get())
        checkbox.invoke()
        self.assertTrue(civilization_logging_enabled(first))
        select(2)
        self.assertFalse(app.opt_log_civilizations.get())
        self.assertFalse(civilization_logging_enabled(app._state_path(CIVILIZATION_LOG_FLAG_FILENAME)))
        select(1)
        self.assertTrue(app.opt_log_civilizations.get())
        checkbox.invoke()
        self.assertFalse(civilization_logging_enabled(first))

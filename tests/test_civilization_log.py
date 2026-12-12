import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from rok_automation.automation.account_switcher import AccountSwitcher
from rok_automation.automation.context import FarmContext
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import GmailIdentity, GmailRotation, GmailSwitchResult
from rok_automation.vision.screen import ScreenDetection, ScreenState, TemplateHit


class TestCivilizationLog(unittest.TestCase):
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

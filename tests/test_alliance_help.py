import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from rok_automation.__main__ import main
from rok_automation.automation.alliance_help import _HANDSHAKE_TEMPLATE, run_alliance_help
from rok_automation.vision.screen import ScreenDetection, ScreenDetector, ScreenState


_FIXTURES = Path(__file__).parent / "fixtures"
_TEMPLATES = _HANDSHAKE_TEMPLATE.parents[1]


class AllianceHelpTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.frame_path = Path(directory.name) / "frame.png"
        self.game = MagicMock()
        self.game.screenshot.return_value = self.frame_path
        self.detector = ScreenDetector()
        self.detector.invalidate_position(_HANDSHAKE_TEMPLATE)
        self.addCleanup(self.detector.invalidate_position, _HANDSHAKE_TEMPLATE)
        self.logs = []

    def save_frame(self, frame):
        self.assertTrue(cv2.imwrite(str(self.frame_path), frame))

    def assert_tapped_center(self, x, y):
        self.game.click.assert_called_once()
        (left, top, width, height), path = self.game.click.call_args.args
        self.assertAlmostEqual(left + width / 2, x, delta=2)
        self.assertAlmostEqual(top + height / 2, y, delta=2)
        self.assertEqual(path, self.frame_path)

    def world_frame(self):
        frame = np.zeros((720, 1280, 3), np.uint8)
        search = cv2.imread(str(_TEMPLATES / "navigation/world_search_button.png"))
        h, w = search.shape[:2]
        frame[500:500 + h, 30:30 + w] = search
        menu = cv2.imread(str(_TEMPLATES / "daily_reward/menu_dots.png"))
        h, w = menu.shape[:2]
        frame[710 - h:710, 1260 - w:1260] = menu
        return frame

    def test_city_capture_finds_the_handshake(self):
        self.game.screenshot.return_value = _FIXTURES / "forge_zoomed_out.png"
        self.assertTrue(run_alliance_help(self.game, self.detector, log=self.logs.append))
        self.game.screenshot.assert_called_once_with()
        self.game.click.assert_called_once()
        bounds, path = self.game.click.call_args.args
        self.assertLess(abs(bounds[0] - 1141), 5)
        self.assertLess(abs(bounds[1] - 666), 5)
        self.assertEqual(path, self.game.screenshot.return_value)

    def test_world_view_matches_with_different_badge_counts(self):
        handshake = cv2.imread(str(_HANDSHAKE_TEMPLATE))
        h, w = handshake.shape[:2]
        for count in ("1", "9"):
            with self.subTest(count=count):
                frame = self.world_frame()
                frame[660:660 + h, 1120:1120 + w] = handshake
                cv2.circle(frame, (1164, 645), 10, (0, 0, 230), -1)
                cv2.putText(frame, count, (1160, 649), cv2.FONT_HERSHEY_SIMPLEX, .35, (255, 255, 255), 1)
                self.save_frame(frame)
                self.game.reset_mock()
                self.assertTrue(run_alliance_help(self.game, self.detector, allow_world_map=True, log=self.logs.append))
                self.assert_tapped_center(1120 + w / 2, 660 + h / 2)
                self.game.screenshot.assert_called_once_with()

    def test_world_menu_without_handshake_is_not_tapped(self):
        self.save_frame(self.world_frame())
        self.assertFalse(run_alliance_help(self.game, self.detector, allow_world_map=True, log=self.logs.append))
        self.assertIn("handshake not visible", self.logs[-1])
        self.game.click.assert_not_called()

    def test_cached_match_reuses_frame_and_avoids_menu_search(self):
        self.game.screenshot.return_value = _FIXTURES / "forge_zoomed_out.png"
        self.assertTrue(run_alliance_help(self.game, self.detector, log=self.logs.append))
        first_click = self.game.click.call_args
        self.game.reset_mock()
        with patch.object(self.detector, "detect", return_value=ScreenDetection(ScreenState.CITY, 1.0, "City")), \
             patch.object(ScreenDetector, "_best_scale_match", side_effect=AssertionError("Unexpected menu search")):
            self.assertTrue(run_alliance_help(self.game, self.detector, log=self.logs.append))
        self.game.screenshot.assert_called_once_with()
        self.game.click.assert_called_once_with(*first_click.args)

    def test_stale_position_falls_back_and_never_taps_an_absent_icon(self):
        handshake = cv2.imread(str(_HANDSHAKE_TEMPLATE))
        h, w = handshake.shape[:2]
        for x in (1120, 1030):
            frame = self.world_frame()
            frame[660:660 + h, x:x + w] = handshake
            self.save_frame(frame)
            self.game.reset_mock()
            self.assertTrue(run_alliance_help(self.game, self.detector, allow_world_map=True, log=self.logs.append))
            self.assert_tapped_center(x + w / 2, 660 + h / 2)
        self.save_frame(self.world_frame())
        self.game.reset_mock()
        self.assertFalse(run_alliance_help(self.game, self.detector, allow_world_map=True, log=self.logs.append))
        self.game.click.assert_not_called()

    def test_unsupported_views_do_not_search_or_tap(self):
        for state, allow_world_map in ((ScreenState.WORLD_MAP, False), (ScreenState.MAILBOX, True)):
            with self.subTest(state=state), \
                 patch.object(self.detector, "detect", return_value=ScreenDetection(state, 1.0, "HUD")), \
                 patch.object(self.detector, "locate_template") as locate:
                self.assertFalse(run_alliance_help(self.game, self.detector, allow_world_map=allow_world_map, log=self.logs.append))
                locate.assert_not_called()
        self.game.click.assert_not_called()


class AllianceHelpCLITests(unittest.TestCase):
    def test_cli_runs_the_direct_action_without_starting_farming(self):
        game = MagicMock()
        for tapped in (True, False):
            with self.subTest(tapped=tapped), \
                 patch.object(sys, "argv", ["rok_automation", "--test-alliance-help", "--farm"]), \
                 patch("rok_automation.__main__._build_game", return_value=game), \
                 patch("rok_automation.__main__.clear_paused"), \
                 patch("rok_automation.__main__.FarmingController") as controller, \
                 patch("rok_automation.automation.alliance_help.run_alliance_help", return_value=tapped) as help_action:
                self.assertEqual(main(), 0)
                help_action.assert_called_once()
                self.assertIs(help_action.call_args.args[0], game)
                self.assertTrue(help_action.call_args.kwargs["allow_world_map"])
                controller.assert_not_called()
        self.assertEqual(game.mock_calls, [])

    def test_cli_reports_input_errors_as_failure(self):
        with patch.object(sys, "argv", ["rok_automation", "--test-alliance-help"]), \
             patch("rok_automation.__main__._build_game", return_value=MagicMock()), \
             patch("rok_automation.__main__.clear_paused"), \
             patch("rok_automation.__main__.print") as console, \
             patch("rok_automation.automation.alliance_help.run_alliance_help", side_effect=RuntimeError("input failed")):
            self.assertEqual(main(), 1)
        console.assert_called_once_with("[Error] Alliance Help test stopped: input failed")

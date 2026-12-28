import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from rok_automation.automation.city_tasks import run_event_pumpkin
from rok_automation.automation.controller import FarmingController
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.error_screenshots import ERROR_PNG_FLAG_FILENAME, set_error_png_enabled
from rok_automation.game.flags import set_event_pumpkin
from rok_automation.runtime import use_worker_state
from rok_automation.vision.screen import ScreenDetection, ScreenDetector, ScreenState


_CITY = Path(__file__).parent / "fixtures" / "event_pumpkin_city.png"
_WHITE_MARKER = Path(__file__).resolve().parents[1] / "templates" / "city" / "event_pumpkin_white.png"


class TestEventPumpkin(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / "state"
        self.error_flag = self.state / ERROR_PNG_FLAG_FILENAME
        self.enterContext(patch.dict(os.environ, {"ROK_STATE_DIR": str(self.state)}))
        self.enterContext(use_worker_state(0))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.root))
        self.game = Mock(instance=EmulatorInstance(0, "Test"))
        self.game.screenshot.return_value = _CITY
        self.detector = ScreenDetector()
        self.log = Mock()

    def _frame_without_marker(self):
        frame = cv2.imread(str(_CITY))
        frame[98:142, 455:500] = frame[185:229, 455:500]
        return frame

    def _assert_tap_near(self, path, x, y, *, zoomed_out: bool = False):
        self.game.click.assert_called_once()
        (left, top, width, height), clicked_frame = self.game.click.call_args.args
        self.assertEqual(clicked_frame, path)
        self.assertAlmostEqual(left + width / 2, x, delta=3)
        self.assertAlmostEqual(top + height / 2, y, delta=3)
        if zoomed_out:
            self.game.zoom_out_city.assert_called_once_with()
        else:
            self.game.zoom_out_city.assert_not_called()

    def test_pumpkin_only_city_tasks_zoom_out_and_tap_the_supplied_marker_when_enabled(self):
        events = []
        self.game.zoom_out_city.side_effect = lambda: events.append("zoom")
        self.game.click.side_effect = lambda *_: events.append("click")
        controller = FarmingController(self.game, detector=self.detector, farm_resources=False, log=self.log)
        controller._run_enabled_city_tasks()
        self.game.screenshot.assert_not_called()
        self.game.zoom_out_city.assert_not_called()

        set_event_pumpkin(True)
        controller._run_enabled_city_tasks()

        self._assert_tap_near(_CITY, 475, 119, zoomed_out=True)
        self.assertEqual(events, ["zoom", "click"])
        self.assertEqual(controller.context.failed_actions, [])

    def test_pumpkin_shares_one_zoom_out_with_city_chores_and_vip_shop(self):
        events = []
        self.game.zoom_out_city.side_effect = lambda: events.append("zoom")
        controller = FarmingController(self.game, detector=self.detector, log=self.log)
        with patch("rok_automation.automation.controller.event_pumpkin_enabled", return_value=True), \
             patch("rok_automation.automation.controller.city_resources_enabled", return_value=True), \
             patch("rok_automation.automation.controller.vip_shop_enabled", return_value=True), \
             patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
             patch("rok_automation.automation.controller.run_event_pumpkin", side_effect=lambda *_, **__: events.append("pumpkin") or True), \
             patch.object(controller, "_run_city_tasks", side_effect=lambda **kw: events.append(("chores", kw["zoom_out"]))), \
             patch("rok_automation.automation.controller.VipShopRunner") as shop:
            shop.return_value.verify_shared_zoom.side_effect = lambda: events.append("verify zoom") or True
            shop.return_value.run.side_effect = lambda **kw: events.append(("shop", kw["zoom_out"])) or Mock(completed=True, navigation_ready=True)
            controller._run_enabled_city_tasks(post_farming=True)

        self.assertEqual(events, ["zoom", "verify zoom", "pumpkin", ("chores", False), ("shop", False)])
        self.game.zoom_out_city.assert_called_once_with()

    def test_taps_the_white_marker_at_a_different_position_and_scale(self):
        screenshot = self.root / "white-marker.png"
        frame = self._frame_without_marker()
        marker = cv2.imread(str(_WHITE_MARKER))
        marker = cv2.resize(marker, (21, 20), interpolation=cv2.INTER_AREA)
        frame[295:315, 771:792] = marker
        self.assertTrue(cv2.imwrite(str(screenshot), frame))
        self.game.screenshot.return_value = screenshot

        self.assertTrue(run_event_pumpkin(self.game, self.detector, log=self.log))

        self._assert_tap_near(screenshot, 782, 305)

    def test_offscreen_carrier_is_skipped_without_an_error_png(self):
        screenshot = self.root / "offscreen.png"
        self.assertTrue(cv2.imwrite(str(screenshot), self._frame_without_marker()))
        self.game.screenshot.return_value = screenshot
        set_error_png_enabled(True, self.error_flag)

        self.assertTrue(run_event_pumpkin(self.game, self.detector, log=self.log))

        self.game.screenshot.assert_called_once()
        self.game.click.assert_not_called()
        self.game.zoom_out_city.assert_not_called()
        self.assertFalse((self.root / "error").exists())

    def test_tap_failure_saves_the_failed_frame_only_when_enabled(self):
        self.game.click.side_effect = RuntimeError("Emulator input unavailable")
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                set_error_png_enabled(enabled, self.error_flag)
                self.assertFalse(run_event_pumpkin(self.game, self.detector, log=self.log))
                files = list(self.root.glob("error/*/*/event pumpkin - *.png"))
                self.assertEqual(len(files), int(enabled))
                if enabled:
                    np.testing.assert_array_equal(cv2.imread(str(files[0])), cv2.imread(str(_CITY)))

    def test_a_new_non_city_frame_is_never_tapped(self):
        detector = Mock()
        detector.detect.return_value = ScreenDetection(ScreenState.WORLD_MAP, 1.0, "HUD")
        set_error_png_enabled(True, self.error_flag)

        self.assertFalse(run_event_pumpkin(self.game, detector, log=self.log))

        self.game.click.assert_not_called()
        self.assertEqual(len(list(self.root.glob("error/*/*/event pumpkin - *.png"))), 1)

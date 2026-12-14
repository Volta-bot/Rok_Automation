"""MuMu ads can obscure a recognized game screen or the Android launcher."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np

from rok_automation.game.adb import AdbError
from rok_automation.game.mumu_ads import capture_without_mumu_ad
from rok_automation.game.native import NativeInterface
from rok_automation.vision.mumu_ads import locate_mumu_ad_close
from rok_automation.vision.screen import load_color_frame


class TestMuMuAds(unittest.TestCase):
    def setUp(self):
        controls = cv2.imread(str(Path(__file__).parent / "fixtures" / "mumu_ad_controls.png"))
        self.ad = np.zeros((720, 1280, 3), dtype=np.uint8)
        self.ad[80:120, 974:1129] = controls
        self.clear = np.full_like(self.ad, 50)

    def test_recognizes_x_next_to_remove_ads(self):
        point = locate_mumu_ad_close(self.ad)
        self.assertIsNotNone(point)
        self.assertLessEqual(abs(point[0] - 1109), 2)
        self.assertLessEqual(abs(point[1] - 101), 2)

    def test_does_not_tap_a_standalone_x_or_remove_ads_control(self):
        for x_slice in (slice(974, 1093), slice(1093, 1129)):
            with self.subTest(x_slice=x_slice):
                incomplete = self.clear.copy()
                incomplete[:, x_slice] = self.ad[:, x_slice]
                tap = Mock()
                self.assertIs(capture_without_mumu_ad(lambda: incomplete, tap, Mock()), incomplete)
                tap.assert_not_called()

    def test_rechecks_after_each_tap_and_stops_if_ad_remains(self):
        capture, tap, wait = Mock(return_value=self.ad), Mock(), Mock()
        with self.assertRaisesRegex(AdbError, "still open"):
            capture_without_mumu_ad(capture, tap, wait)
        self.assertEqual(tap.call_count, 3)
        self.assertEqual(capture.call_count, 4)

    def test_worker_screenshot_returns_the_post_ad_frame_and_diagnostics_stay_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            game = NativeInterface.__new__(NativeInterface)
            game.source = Mock()
            game.screenshot_path = Path(folder) / "frame.png"
            game.tap, game.wait, game.log = Mock(), Mock(), Mock()
            game._capture_with_recovery = Mock(side_effect=[self.ad, self.ad, self.clear])
            np.testing.assert_array_equal(load_color_frame(game.screenshot()), self.ad)
            game.tap.assert_not_called()

            game.dismiss_mumu_ads = True
            np.testing.assert_array_equal(load_color_frame(game.screenshot()), self.clear)
            game.tap.assert_called_once_with(*locate_mumu_ad_close(self.ad))

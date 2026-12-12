import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from rok_automation.__main__ import main
from rok_automation.automation.city_tasks import CityTaskRunner
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.error_screenshots import (
    RUN_STARTED_AT_ENV, ErrorScreenshots, error_screenshot_run, report_failure,
)
from rok_automation.vision.screen import TemplateHit, cache_captured_frame


class TestErrorScreenshots(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.root))
        self.log = Mock()
        self.started_at = datetime(2026, 12, 12, 18, 19, 53)
        self.folder_name = "2026-12-12_18-19-53"

    def test_updates_unknown_identity_and_preserves_original_frame(self):
        game = Mock(instance=EmulatorInstance(2, "Test"), screenshot_path=self.root / "live.png")
        frame = np.full((8, 10, 3), 88, dtype=np.uint8)
        cache_captured_frame(game.screenshot_path, frame, memory_only=True)
        with error_screenshot_run(self.started_at):
            errors = ErrorScreenshots(game, self.log)
            with errors.activate():
                initial = report_failure(game, "forge")
                errors.identify(account="vàng/8", index=3, gmail="farm@example.test")

        expected = (self.root / "error" / "emulator-2" / self.folder_name
                    / "forge - vàng_8 - 4 - farm@example.test.png")
        self.assertFalse(initial.exists())
        decoded = cv2.imdecode(np.frombuffer(expected.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
        np.testing.assert_array_equal(decoded, frame)

    def test_separates_instances_when_no_game_frame_exists(self):
        with error_screenshot_run(self.started_at):
            for index in (0, 1):
                instance = f"mumu-{index}"
                path = report_failure(None, "connection", instance=instance, reason="ADB disconnected", log=self.log)
                self.assertEqual(path.parent, self.root / "error" / instance / self.folder_name)
                self.assertEqual(path.name, "connection - unknown account - unknown position - unknown Gmail.png")
                image = cv2.imread(str(path))
                self.assertEqual(image.shape, (720, 1280, 3))
                self.assertGreater(int(image.max()), int(image.min()))

    def test_run_folders_are_lazy_and_unique_even_with_the_same_start_time(self):
        with error_screenshot_run(self.started_at):
            pass
        self.assertFalse((self.root / "error").exists())

        with patch("rok_automation.game.error_screenshots.datetime") as clock:
            clock.now.return_value = self.started_at
            with error_screenshot_run():
                clock.now.return_value = datetime(2026, 12, 13, 0, 1)
                first = report_failure(None, "forge", instance="mumu-0", log=self.log)
                with error_screenshot_run():
                    second = report_failure(None, "farm", instance="mumu-0", log=self.log)
            clock.now.assert_called_once_with()
        self.assertEqual(first.parent.name, self.folder_name)
        self.assertEqual(first.parent, second.parent)

        with error_screenshot_run(self.started_at):
            later_run = report_failure(None, "forge", instance="mumu-0", log=self.log)
        self.assertEqual(later_run.parent.name, f"{self.folder_name} (2)")

    def test_worker_uses_the_start_time_passed_by_the_gui(self):
        with patch.dict(os.environ, {RUN_STARTED_AT_ENV: self.started_at.isoformat(), "ROK_GUI_WORKER": "1"}), \
             patch("sys.argv", ["rok_automation", "--farm", "--emulator", "mumu", "--emulator-index", "3"]), \
             patch("rok_automation.__main__.create_native_interface", side_effect=OSError("ADB unavailable")):
            self.assertEqual(main(), 1)

        folder = self.root / "error" / "mumu-3" / self.folder_name
        self.assertEqual(len(list(folder.glob("connection - *.png"))), 1)

    def test_city_and_forge_failures_keep_their_own_frames(self):
        live = self.root / "emulator_native.png"
        game = Mock(instance=EmulatorInstance(0, "Test"), screenshot_path=live)
        detector = Mock()
        runner = CityTaskRunner(game, detector, log=self.log)
        city = np.full((8, 10, 3), 61, dtype=np.uint8)
        forge = np.full_like(city, 112)

        def scan_resources(_):
            cache_captured_frame(live, city, memory_only=True)
            return True

        def scan_forge(*args, **kwargs):
            cache_captured_frame(live, forge, memory_only=True)
            return live, None

        with error_screenshot_run(self.started_at), \
             patch.object(runner, "_capture_without_interruptions", return_value=(live, False)), \
             patch.object(runner, "_is_still_in_city", return_value=True), \
             patch.object(runner, "_collect_visible_resources", side_effect=scan_resources), \
             patch.object(runner, "_open_forge", return_value=(live, TemplateHit(1.0, (0, 0, 10, 8)))), \
             patch.object(runner, "_wait_for_menu_control", side_effect=scan_forge), \
             patch.object(runner, "_dismiss_material_menu", side_effect=lambda: cache_captured_frame(live, city, memory_only=True)):
            runner.run(collect_resources=True, forge_material="wood", zoom_out=False)

        folder = self.root / "error" / "emulator-0" / self.folder_name
        for name, frame in (("city res", city), ("forge", forge)):
            path, = folder.glob(f"{name} - *.png")
            np.testing.assert_array_equal(cv2.imread(str(path)), frame)

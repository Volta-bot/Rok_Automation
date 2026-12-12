import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from rok_automation.automation.city_tasks import CityTaskRunner
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.error_screenshots import ErrorScreenshots, report_failure
from rok_automation.vision.screen import TemplateHit, cache_captured_frame


class TestErrorScreenshots(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.root))
        self.log = Mock()

    def test_updates_unknown_identity_and_preserves_original_frame(self):
        game = Mock(instance=EmulatorInstance(2, "Test"), screenshot_path=self.root / "live.png")
        frame = np.full((8, 10, 3), 88, dtype=np.uint8)
        cache_captured_frame(game.screenshot_path, frame, memory_only=True)
        errors = ErrorScreenshots(game, self.log)
        with errors.activate():
            initial = report_failure(game, "forge")
            errors.identify(account="vàng/8", index=3, gmail="farm@example.test")

        expected = (self.root / "error" / "emulator-2" / date.today().isoformat()
                    / "forge - vàng_8 - 4 - farm@example.test.png")
        self.assertFalse(initial.exists())
        decoded = cv2.imdecode(np.frombuffer(expected.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
        np.testing.assert_array_equal(decoded, frame)

    def test_separates_instances_when_no_game_frame_exists(self):
        for index in (0, 1):
            instance = f"mumu-{index}"
            path = report_failure(None, "connection", instance=instance, reason="ADB disconnected", log=self.log)
            self.assertEqual(path.parent.parent.name, instance)
            self.assertEqual(path.name, "connection - unknown account - unknown position - unknown Gmail.png")
            image = cv2.imread(str(path))
            self.assertEqual(image.shape, (720, 1280, 3))
            self.assertGreater(int(image.max()), int(image.min()))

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

        with patch.object(runner, "_capture_without_interruptions", return_value=(live, False)), \
             patch.object(runner, "_is_still_in_city", return_value=True), \
             patch.object(runner, "_collect_visible_resources", side_effect=scan_resources), \
             patch.object(runner, "_open_forge", return_value=(live, TemplateHit(1.0, (0, 0, 10, 8)))), \
             patch.object(runner, "_wait_for_menu_control", side_effect=scan_forge), \
             patch.object(runner, "_dismiss_material_menu", side_effect=lambda: cache_captured_frame(live, city, memory_only=True)):
            runner.run(collect_resources=True, forge_material="wood", zoom_out=False)

        folder = self.root / "error" / "emulator-0" / date.today().isoformat()
        for name, frame in (("city res", city), ("forge", forge)):
            path, = folder.glob(f"{name} - *.png")
            np.testing.assert_array_equal(cv2.imread(str(path)), frame)

import os
import tempfile
import tkinter as tk
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from rok_automation.__main__ import main
from rok_automation.automation.city_tasks import CityTaskRunner
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.vip_shop import VipShopResult
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.error_screenshots import (
    ERROR_PNG_FLAG_FILENAME, RUN_STARTED_AT_ENV, ErrorScreenshots,
    error_png_enabled, error_screenshot_run, report_failure, set_error_png_enabled,
)
from rok_automation.game.interface import TimingConfig
from rok_automation.settings import SETTINGS_PATH_ENV
from rok_automation.ui.app import ADDITIONAL_FARMING_OPTIONS, ROKAutomationApp, create_farming_options
from rok_automation.vision.screen import ScreenDetection, ScreenState, TemplateHit, cache_captured_frame


class TestErrorScreenshots(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.root))
        self.state = self.root / "state"
        self.flag = self.state / ERROR_PNG_FLAG_FILENAME
        self.enterContext(patch.dict(os.environ, {"ROK_STATE_DIR": str(self.state)}))
        self.log = Mock()
        self.started_at = datetime(2026, 12, 12, 18, 19, 53)
        self.folder_name = "2026-12-12_18-19-53"

    def test_updates_unknown_identity_and_preserves_original_frame(self):
        set_error_png_enabled(True, self.flag)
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
        set_error_png_enabled(True, self.flag)
        with error_screenshot_run(self.started_at):
            for index in (0, 1):
                instance = f"mumu-{index}"
                path = report_failure(None, "vip shop", instance=instance, reason="No frame available", log=self.log)
                self.assertEqual(path.parent, self.root / "error" / instance / self.folder_name)
                self.assertEqual(path.name, "vip shop - unknown account - unknown position - unknown Gmail.png")
                image = cv2.imread(str(path))
                self.assertEqual(image.shape, (720, 1280, 3))
                self.assertGreater(int(image.max()), int(image.min()))

    def test_run_folders_are_lazy_and_unique_even_with_the_same_start_time(self):
        set_error_png_enabled(True, self.flag)
        with error_screenshot_run(self.started_at):
            pass
        self.assertFalse((self.root / "error").exists())

        with patch("rok_automation.game.error_screenshots.datetime") as clock:
            clock.now.return_value = self.started_at
            with error_screenshot_run():
                clock.now.return_value = datetime(2026, 12, 13, 0, 1)
                first = report_failure(None, "forge", instance="mumu-0", log=self.log)
                with error_screenshot_run():
                    second = report_failure(None, "city res", instance="mumu-0", log=self.log)
            clock.now.assert_called_once_with()
        self.assertEqual(first.parent.name, self.folder_name)
        self.assertEqual(first.parent, second.parent)

        with error_screenshot_run(self.started_at):
            later_run = report_failure(None, "forge", instance="mumu-0", log=self.log)
        self.assertEqual(later_run.parent.name, f"{self.folder_name} (2)")

    def test_worker_uses_the_start_time_passed_by_the_gui(self):
        set_error_png_enabled(True, self.flag)
        game = Mock(instance=EmulatorInstance(3, "Test"))

        def fail_vip_purchase(runner):
            runner.save_failure_frame()
            return VipShopResult(False, True)

        with patch.dict(os.environ, {RUN_STARTED_AT_ENV: self.started_at.isoformat(), "ROK_GUI_WORKER": "1"}), \
             patch("sys.argv", ["rok_automation", "--test-vip-shop"]), \
             patch("rok_automation.__main__._build_game", return_value=game), \
             patch("rok_automation.automation.vip_shop.VipShopRunner.run", autospec=True, side_effect=fail_vip_purchase):
            self.assertEqual(main(), 1)

        folder = self.root / "error" / "emulator-3" / self.folder_name
        self.assertEqual(len(list(folder.glob("vip shop - *.png"))), 1)

    def test_failed_first_write_removes_the_empty_run_folder_and_can_retry(self):
        set_error_png_enabled(True, self.flag)
        folder = self.root / "error" / "mumu-0" / self.folder_name
        with error_screenshot_run(self.started_at):
            with patch("rok_automation.game.error_screenshots._write_unique", side_effect=OSError("disk full")):
                self.assertIsNone(report_failure(None, "forge", instance="mumu-0", log=self.log))
            self.assertFalse(folder.exists())

            saved = report_failure(None, "forge", instance="mumu-0", log=self.log)
            self.assertEqual(saved.parent, folder)
            with patch("rok_automation.game.error_screenshots._write_unique", side_effect=OSError("disk full")):
                self.assertIsNone(report_failure(None, "city res", instance="mumu-0", log=self.log))
            self.assertEqual(list(folder.iterdir()), [saved])

    def test_errors_without_an_instance_do_not_create_an_error_directory(self):
        set_error_png_enabled(True, self.flag)
        with error_screenshot_run(self.started_at):
            self.assertIsNone(report_failure(None, "forge", log=self.log))
            self.assertIsNone(report_failure(Mock(), "forge", log=self.log))
        self.assertFalse((self.root / "error").exists())

    def test_core_errors_do_not_create_an_error_directory(self):
        set_error_png_enabled(True, self.flag)
        errors = ErrorScreenshots(None, self.log, instance="mumu-0")
        for kind in ("alliance res", "connection", "farm", "march", "gmail", "rok switch", "ui"):
            with self.subTest(kind=kind):
                self.assertIsNone(errors.save(kind))
        self.assertFalse((self.root / "error").exists())

    @patch("rok_automation.game.popups.close_extended_view", return_value=False)
    @patch("rok_automation.game.popups.close_scout_manager", return_value=False)
    @patch("rok_automation.game.popups.back_out_of_unknown_menu", return_value=False)
    def test_automatic_restart_saves_the_original_frame_only_when_enabled(self, *_):
        live = self.root / "live.png"
        game = Mock(instance=EmulatorInstance(2, "Test"), screenshot_path=live, timing=TimingConfig())
        game.screenshot.return_value = live
        frame = np.full((8, 10, 3), 88, dtype=np.uint8)
        city = ScreenDetection(ScreenState.CITY, 0.99, "HUD")
        path = (self.root / "error" / "emulator-2" / self.folder_name
                / "unknown screen restart - Farm - 3 - farm@example.test.png")

        for enabled in (False, True):
            with self.subTest(save_error_pngs=enabled):
                set_error_png_enabled(enabled, self.flag)
                cache_captured_frame(live, frame, memory_only=True)
                detector = Mock()
                detector.detect.return_value = ScreenDetection(ScreenState.UNKNOWN, 0, "unrecognized")

                def restart():
                    self.assertEqual(path.is_file(), enabled)
                    cache_captured_frame(live, np.zeros_like(frame), memory_only=True)
                    detector.detect.return_value = city

                controller = FarmingController(game, detector=detector, restart_game=Mock(side_effect=restart),
                                               log=self.log)
                with error_screenshot_run(self.started_at), \
                     patch("rok_automation.automation.controller.restart_rok_enabled", return_value=True), \
                     patch("rok_automation.automation.controller.time.monotonic", side_effect=range(0, 1000, 10)):
                    errors = ErrorScreenshots(game, self.log)
                    errors.identify(account="Farm", index=2, gmail="farm@example.test")
                    with errors.activate():
                        self.assertEqual(controller._read_screen(), (live, city))

                if enabled:
                    self.assertEqual(list(path.parent.glob("*.png")), [path])
                    np.testing.assert_array_equal(cv2.imread(str(path)), frame)
                else:
                    self.assertFalse((self.root / "error").exists())

    def test_controller_toggle_changes_what_the_running_worker_saves(self):
        options = create_farming_options(tk.Tcl())
        self.assertFalse(options["opt_error_png"].get())
        self.assertNotIn("opt_error_png", {name for name, _, _ in ADDITIONAL_FARMING_OPTIONS})
        controller = Mock(_instance_index=0)
        controller.opt_error_png = options["opt_error_png"]
        with error_screenshot_run(self.started_at):
            self.assertIsNone(report_failure(None, "forge", instance="mumu-0", log=self.log))
            self.assertFalse((self.root / "error").exists())

            controller.opt_error_png.set(True)
            ROKAutomationApp._on_error_png_toggled(controller)
            self.assertTrue(error_png_enabled())
            self.assertFalse(self.flag.exists())
            saved = report_failure(None, "forge", instance="mumu-0", log=self.log)
            self.assertTrue(saved.is_file())

            controller.opt_error_png.set(False)
            ROKAutomationApp._on_error_png_toggled(controller)
            self.assertFalse(error_png_enabled())
            self.assertIsNone(report_failure(None, "city res", instance="mumu-0", log=self.log))
            self.assertEqual(list(saved.parent.glob("*.png")), [saved])

    def test_error_png_preference_is_global_and_used_by_other_instances(self):
        set_error_png_enabled(True)
        config = self.state / "settings.json"
        self.assertTrue(config.is_file())
        self.assertFalse(self.flag.exists())
        with patch.dict(os.environ, {
            "ROK_STATE_DIR": str(self.state / "instances" / "1"),
            SETTINGS_PATH_ENV: str(config),
        }):
            self.assertTrue(error_png_enabled())
            set_error_png_enabled(False)
        self.assertFalse(error_png_enabled())

    def test_city_and_forge_failures_keep_their_own_frames(self):
        set_error_png_enabled(True, self.flag)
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

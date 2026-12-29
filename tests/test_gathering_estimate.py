import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import cv2
import numpy as np

from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gathering_estimate import GatheringScreen, log_gathering_estimate
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.emulators.mumu import mumu
from rok_automation.game.error_screenshots import set_error_png_enabled
from rok_automation.game.interface import TimingConfig
from rok_automation.logic.gathering_time import gathering_duration
from rok_automation.logic.resource_selector import Resource, SearchTarget
from rok_automation.settings import SETTINGS_PATH_ENV, set_preference
from rok_automation.vision.gathering import read_gathering_bonus, read_node_reserve
from rok_automation.vision.screen import ScreenDetection, ScreenState, cache_captured_frame


class TestGatheringInputReads(unittest.TestCase):
    def test_reserve_comes_from_the_labelled_row_and_retries_stop_on_success(self):
        frame = np.zeros((642, 1137, 3), dtype=np.uint8)
        button = (715, 381, 219, 90)
        label = ("D tr", (765, 243, 55, 26), .93)
        reserve = ("373.897", (944, 242, 73, 26), .99)
        coordinate = ("1036.816", (944, 214, 73, 26), .99)
        other_row = ("450.000", (944, 271, 73, 26), .99)
        with patch("rok_automation.vision.gathering.read_text_detections", return_value=(
            label, coordinate, other_row,
        )) as ocr:
            self.assertIsNone(read_node_reserve(frame, button))
            self.assertEqual(ocr.call_count, 3)
        with patch("rok_automation.vision.gathering.read_text_detections", side_effect=(
            (), (reserve, label, coordinate),
        )) as ocr:
            self.assertEqual(read_node_reserve(frame, button), 373_897)
            self.assertEqual(ocr.call_count, 2)

    def test_retries_ocr_inside_the_first_bonus_slot(self):
        frame = np.zeros((620, 1025, 3), dtype=np.uint8)
        button = (585, 502, 249, 81)
        frame[545:565, 99:168] = (248, 230, 193)
        frame[545:565, 194:263] = (248, 230, 193)
        with patch("rok_automation.vision.gathering.read_text_region", side_effect=(
            RuntimeError("OCR unavailable"), (), ("+269,5%",),
        )) as ocr:
            self.assertEqual(read_gathering_bonus(frame, button), Decimal("269.5"))
            self.assertEqual(ocr.call_count, 3)
            for call in ocr.call_args_list:
                left, _, width, _ = call.args[1]
                self.assertTrue(92 < left < left + width < 177)

    def test_first_bonus_slot_works_with_padded_march_bounds_and_excludes_second_slot(self):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[634:656, 237:324] = (248, 230, 193)
        frame[634:656, 344:430] = (248, 230, 193)
        for button in ((793, 587, 270, 88), (783, 584, 290, 94)):
            with self.subTest(button=button), patch(
                "rok_automation.vision.gathering.read_text_region", return_value=("+219%",),
            ) as ocr:
                self.assertEqual(read_gathering_bonus(frame, button), Decimal("219"))
                left, top, width, height = ocr.call_args.args[1]
                self.assertLessEqual(left, 255)
                self.assertTrue(318 <= left + width < 344)
                self.assertTrue(top <= 634 and 655 <= top + height)

        frame[634:656, 237:324] = 0
        with patch("rok_automation.vision.gathering.read_text_region") as ocr:
            self.assertIsNone(read_gathering_bonus(frame, (793, 587, 270, 88)))
            ocr.assert_not_called()

    def test_reserve_retries_with_a_clearer_earlier_frame(self):
        current = np.zeros((642, 1137, 3), dtype=np.uint8)
        earlier = np.ones_like(current)
        button = (715, 381, 219, 90)
        label = ("D tr", (765, 243, 55, 26), .93)
        obscured = ("373.8KM", (944, 242, 73, 26), .99)
        clear = ("373.897", (944, 242, 73, 26), .99)
        with patch("rok_automation.vision.gathering.read_text_detections", side_effect=(
            (label, obscured), (label, clear),
        )) as ocr:
            self.assertEqual(read_node_reserve(current, button, earlier=(earlier, button)), 373_897)
            self.assertEqual(ocr.call_count, 2)
            self.assertIs(ocr.call_args_list[0].args[0], current)
            self.assertIs(ocr.call_args_list[1].args[0], earlier)

    def test_gathering_duration_uses_resource_rate_and_allows_long_durations(self):
        self.assertEqual(gathering_duration(Resource.GOLD, 373_897, Decimal("269.5")), "02:11:25")
        for resource, hourly in ((Resource.FOOD, 138600), (Resource.WOOD, 138600),
                                 (Resource.STONE, 103950), (Resource.GOLD, 46200)):
            with self.subTest(resource=resource):
                self.assertEqual(gathering_duration(resource, 25 * hourly, Decimal(0)), "25:00:00")


class TestGatheringEstimateDispatch(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {SETTINGS_PATH_ENV: str(self.folder / "settings.json")}))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.folder))
        self.live = self.folder / "live.png"
        self.log = []
        self.game = Mock(instance=EmulatorInstance(3, "Test"), emulator=mumu, timing=TimingConfig())
        self.detector = Mock()
        self.controller = FarmingController(self.game, detector=self.detector, log=self.log.append)
        self.enterContext(patch.object(self.controller, "_save_session_summary"))
        self.enterContext(patch.object(self.controller, "_save_gathering_history"))
        self.target = SearchTarget(Resource.GOLD, 8)

    def _mock_dispatch_frames(self, base):
        states = iter((ScreenState.RESOURCE_FOUND, ScreenState.NEW_TROOPS_PROMPT,
                       ScreenState.TROOP_COMPOSITION, ScreenState.WORLD_MAP))
        current = next(states)

        def capture():
            value = base + {ScreenState.RESOURCE_FOUND: 1, ScreenState.NEW_TROOPS_PROMPT: 2,
                            ScreenState.TROOP_COMPOSITION: 3, ScreenState.WORLD_MAP: 4}[current]
            cache_captured_frame(self.live, np.full((8, 10, 3), value, dtype=np.uint8), memory_only=True)
            return self.live

        def click(*_):
            nonlocal current
            current = next(states)

        self.game.screenshot.side_effect = capture
        self.game.click.side_effect = click
        self.detector.detect.side_effect = lambda *_, **__: ScreenDetection(current, 1.0, "test", (1, 1, 4, 4))

    def test_disabled_dispatch_uses_no_estimate_frames_even_if_error_pngs_are_on(self):
        set_error_png_enabled(True)
        self._mock_dispatch_frames(0)
        with patch.object(self.controller, "_snapshot_gathering_screen") as snapshot:
            self.assertTrue(self.controller._dispatch_army(self.target, 1, initial_node=(self.live, (1, 1, 4, 4))))
        snapshot.assert_not_called()
        self.assertIsNone(self.controller._estimate_executor)
        self.assertFalse((self.folder / "error").exists())
        self.assertFalse(any("gathering time" in line for line in self.log))

    def test_slow_read_does_not_block_dispatch_and_png_uses_original_frame_and_account(self):
        set_preference("estimate_farming_time", True)
        set_error_png_enabled(True)
        first_started = Event()
        allow_first_to_finish = Event()

        def read_node(frame, _, *, earlier):
            if frame[0, 0, 0] == 11:
                first_started.set()
                allow_first_to_finish.wait(5)
                return None
            return 373_897

        def run_session():
            try:
                self.controller.context.account_name = "Old Farm"
                self._mock_dispatch_frames(10)
                self.assertTrue(self.controller._dispatch_army(self.target, 1))
                self.assertTrue(first_started.wait(3))
                self.controller.context.account_name = "New Farm"
                self.controller.context.preferred_resource = Resource.GOLD
                self._mock_dispatch_frames(20)
                self.assertTrue(self.controller._dispatch_army(SearchTarget(Resource.FOOD, 7), 2))
                self.assertFalse(any("gathering time" in line for line in self.log))
                return self.controller.context
            finally:
                allow_first_to_finish.set()

        with patch.object(self.controller, "_run_session", side_effect=run_session), patch(
            "rok_automation.automation.gathering_estimate.read_node_reserve", side_effect=read_node,
        ) as read_reserve, patch(
            "rok_automation.automation.gathering_estimate.read_gathering_bonus", return_value=Decimal("269.5"),
        ) as read_bonus:
            self.controller.run()

        self.assertEqual(read_reserve.call_count, 2)
        read_bonus.assert_called_once()
        self.assertEqual(read_bonus.call_args.args[0][0, 0, 0], 23)
        self.assertEqual(self.log.count("[Warning] Old Farm | Army 1/5 gathering time unavailable (could not read node reserve)"), 1)
        self.assertIn("[Troops] New Farm | Army 2/5 estimated farming time 00:43:48 "
                      "(373,897 Food remaining, +269.5% gathering speed)", self.log)
        (png,) = (self.folder / "error").rglob("*.png")
        self.assertIn("gathering reserve - Old Farm", png.name)
        frame = cv2.imdecode(np.frombuffer(png.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
        np.testing.assert_array_equal(frame, np.full((8, 10, 3), 11, dtype=np.uint8))

    def test_dispatch_retains_search_result_before_reusing_the_capture_handle(self):
        set_preference("estimate_farming_time", True)
        button = (1, 1, 4, 4)

        def run_session():
            cache_captured_frame(self.live, np.full((8, 10, 3), 10, dtype=np.uint8), memory_only=True)
            self._mock_dispatch_frames(10)
            self.assertTrue(self.controller._dispatch_army(self.target, 1, initial_node=(self.live, button)))
            return self.controller.context

        with patch.object(self.controller, "_run_session", side_effect=run_session), patch(
            "rok_automation.automation.gathering_estimate.read_node_reserve", return_value=373_897,
        ) as read_reserve, patch(
            "rok_automation.automation.gathering_estimate.read_gathering_bonus", return_value=Decimal("269.5"),
        ):
            self.controller.run()

        latest = read_reserve.call_args.args[0]
        earlier = read_reserve.call_args.kwargs["earlier"][0]
        self.assertEqual(latest[0, 0, 0], 11)
        self.assertEqual(earlier[0, 0, 0], 10)
        self.assertEqual(self.game.screenshot.call_count, 4)

    def test_each_unreadable_march_saves_its_own_troop_png(self):
        set_preference("estimate_farming_time", True)
        set_error_png_enabled(True)
        first_saved = Event()

        def log(line):
            self.log.append(line)
            if "Saved gathering speed bonus screenshot" in line:
                first_saved.set()

        def run_session():
            self.controller.context.account_name = "Farm"
            self._mock_dispatch_frames(10)
            self.assertTrue(self.controller._dispatch_army(self.target, 1))
            self.assertTrue(first_saved.wait(3))
            self._mock_dispatch_frames(20)
            self.assertTrue(self.controller._dispatch_army(self.target, 2))
            return self.controller.context

        self.controller.log = log
        with patch.object(self.controller, "_run_session", side_effect=run_session), patch(
            "rok_automation.automation.gathering_estimate.read_node_reserve", return_value=315_000,
        ), patch("rok_automation.automation.gathering_estimate.read_gathering_bonus", return_value=None):
            self.controller.run()

        captures = list((self.folder / "error").rglob("gathering speed bonus - *.png"))
        self.assertEqual(len(captures), 2)
        frames = [cv2.imdecode(np.frombuffer(capture.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
                  for capture in captures]
        self.assertCountEqual([frame[0, 0, 0] for frame in frames], [13, 23])
        for army in (1, 2):
            self.assertIn(f"[Warning] Farm | Army {army}/5 gathering time unavailable "
                          "(could not read gathering speed bonus)", self.log)

    def test_setting_change_is_read_at_the_next_dispatch(self):
        with patch.object(self.controller, "_queue_gathering_estimate") as queue:
            self._mock_dispatch_frames(0)
            self.assertTrue(self.controller._dispatch_army(self.target, 1))
            queue.assert_not_called()
            set_preference("estimate_farming_time", True)
            self._mock_dispatch_frames(10)
            self.assertTrue(self.controller._dispatch_army(self.target, 2))
            queue.assert_called_once()
            set_preference("estimate_farming_time", False)
            self._mock_dispatch_frames(20)
            self.assertTrue(self.controller._dispatch_army(self.target, 3))
            queue.assert_called_once()

    def test_bonus_failure_saves_only_troop_frame_and_unconfirmed_march_logs_no_estimate(self):
        node = GatheringScreen(np.full((8, 10, 3), 11, dtype=np.uint8), (1, 1, 4, 4))
        troops = GatheringScreen(np.full((8, 10, 3), 13, dtype=np.uint8), (1, 1, 4, 4))
        errors = Mock()
        with patch("rok_automation.automation.gathering_estimate.read_node_reserve", return_value=40), \
             patch("rok_automation.automation.gathering_estimate.read_gathering_bonus", return_value=None):
            log_gathering_estimate("Farm", 1, Resource.GOLD, node, troops,
                                   confirmed=True, errors=errors, log=self.log.append)
            errors.save.assert_called_once()
            self.assertEqual(errors.save.call_args.args, ("gathering speed bonus",))
            self.assertIs(errors.save.call_args.kwargs["frame"], troops.frame)
            self.assertEqual(len(self.log), 1)
            self.log.clear()
            log_gathering_estimate("Farm", 2, Resource.GOLD, node, troops,
                                   confirmed=False, errors=errors, log=self.log.append)
            self.assertEqual(self.log, [])
        errors.reset_mock()
        log_gathering_estimate("Farm", 3, Resource.GOLD, None, troops,
                               confirmed=True, errors=errors, log=self.log.append)
        errors.save.assert_not_called()
        self.assertIn("node details screen unavailable", self.log[0])

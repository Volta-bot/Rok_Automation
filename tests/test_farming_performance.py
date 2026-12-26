import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from rok_automation.automation.controller import FarmingController, FarmingError, UnconfirmedMarchError
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.emulators.mumu import mumu
from rok_automation.game.interface import TimingConfig
from rok_automation.logic.resource_selector import Resource, SearchTarget
from rok_automation.performance import PerformanceStats, collect_performance, timed
from rok_automation.vision.screen import (
    FARMING_SCREEN_STATES, ScreenDetection, ScreenDetector, ScreenState, TemplateHit,
    _POSITION_CACHE, _SCALE_CACHE,
)


class DispatchRecoveryTests(unittest.TestCase):
    def test_a_persistent_march_button_does_not_cause_a_second_dispatch(self):
        game = MagicMock(timing=TimingConfig(), emulator=mumu, instance=EmulatorInstance(0, "Farm"))
        screenshot = Path("march.png")
        game.screenshot.return_value = screenshot
        controller = FarmingController(game, log=lambda _: None)
        bounds = (800, 490, 160, 70)
        march = ScreenDetection(ScreenState.TROOP_COMPOSITION, 0.98, "march", bounds)
        with patch.object(controller.detector, "detect", return_value=march), \
             patch.object(controller, "_wait_for_dispatch_change", return_value=None), \
             patch("rok_automation.automation.controller.screen_scan_attempts", return_value=range(8)), \
             patch("rok_automation.automation.controller.record_dispatch") as record_dispatch:
            with self.assertRaises(UnconfirmedMarchError):
                controller._dispatch_army(SearchTarget(Resource.GOLD, 8), 1)
        game.click.assert_called_once_with(bounds, screenshot)
        self.assertEqual(controller.context.armies_dispatched, 0)
        record_dispatch.assert_not_called()


class ReadingCacheTests(unittest.TestCase):
    def test_stockpiles_refresh_between_accounts_and_on_recovery(self):
        controller = FarmingController(MagicMock(), detector=ScreenDetector(), log=lambda _: None)
        amounts = {Resource.GOLD: 10, Resource.WOOD: 20}
        def farm(**kwargs):
            self.assertEqual(controller._read_stockpiles(Path("frame")), amounts)
            self.assertEqual(controller._read_stockpiles(Path("frame")), amounts)
            return controller.context
        with patch("rok_automation.automation.controller.load_color_frame", return_value=np.zeros((1, 1, 3))), \
             patch("rok_automation.automation.controller.read_resource_bar", return_value=amounts) as ocr, \
             patch.object(controller, "_save_session_summary"), \
             patch.object(controller, "_farm_account", side_effect=farm):
            controller._run_one_account()
            controller._run_one_account()
            self.assertEqual(ocr.call_count, 2)
            controller._read_stockpiles(Path("frame"))
            controller._invalidate_observations()
            controller._read_stockpiles(Path("frame"))
            self.assertEqual(ocr.call_count, 4)
            controller._stockpile_cache = (time.monotonic() - 31, amounts)
            controller._read_stockpiles(Path("frame"))
            self.assertEqual(ocr.call_count, 5)


class FastDetectionTests(unittest.TestCase):
    def test_strong_expected_button_skips_other_screen_checks(self):
        detector = ScreenDetector()
        frame = np.zeros((720, 1280), np.uint8)
        with patch("rok_automation.vision.screen.load_gray_frame", return_value=frame), \
             patch.object(detector, "_locate_in_frame", return_value=TemplateHit(.95, (800, 490, 160, 70))) as locate:
            result = detector.detect(
                "frame", candidate_states=FARMING_SCREEN_STATES,
                expected_states=(ScreenState.TROOP_COMPOSITION,), read_account=False,
                resource_details=frozenset(),
            )
        self.assertEqual(result.state, ScreenState.TROOP_COMPOSITION)
        locate.assert_called_once()
        self.assertEqual(locate.call_args.args[1].name, "march_button.png")

    def tearDown(self):
        _POSITION_CACHE.clear()
        _SCALE_CACHE.clear()

    def test_moved_control_falls_back_to_full_detection(self):
        _POSITION_CACHE.clear()
        _SCALE_CACHE.clear()
        path = Path("templates/navigation/world_search_button.png")
        template = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        h, w = template.shape
        frame = np.zeros((720, 1280), np.uint8)
        frame[450:450+h, 10:10+w] = template
        detector = ScreenDetector()
        def locate(image, fast=False):
            return detector._locate_in_frame(image, path, confidence_threshold=0.78, fast_only=fast)
        self.assertIsNotNone(locate(frame))
        self.assertIsNotNone(locate(frame, fast=True))
        moved = np.zeros_like(frame)
        moved[530:530+h, 100:100+w] = template
        with patch.object(detector.__class__, "_best_scale_match", wraps=detector._best_scale_match) as broad:
            self.assertIsNone(locate(moved, fast=True))
            broad.assert_not_called()
        self.assertIsNotNone(locate(moved))
        self.assertIsNotNone(locate(moved, fast=True))

    def test_fast_scan_miss_skips_other_buttons(self):
        detector = ScreenDetector()
        frame = np.zeros((720, 1280), np.uint8)
        with patch("rok_automation.vision.screen.load_gray_frame", return_value=frame), \
             patch.object(detector, "_locate_in_frame", return_value=None) as locate:
            result = detector.detect(
                "frame", candidate_states={ScreenState.CHAT, ScreenState.NEW_TROOPS_PROMPT},
                expected_states=(ScreenState.NEW_TROOPS_PROMPT,), fast_only=True,
            )
        self.assertEqual(result.state, ScreenState.UNKNOWN)
        locate.assert_called_once()
        self.assertEqual(locate.call_args.args[1].name, "new_troops_button.png")
        self.assertTrue(locate.call_args.kwargs["fast_only"])

    def test_transition_rescans_before_recovering_an_unexpected_screen(self):
        game = MagicMock()
        game.timing = TimingConfig()
        controller = FarmingController(game, detector=MagicMock(), log=lambda _: None)
        city = ScreenDetection(ScreenState.CITY, 0.95, "unexpected city")
        ticks = iter(index * 0.04 for index in range(100))
        with patch("rok_automation.automation.controller.time.monotonic", side_effect=lambda: next(ticks)), \
             patch.object(controller.detector, "detect", return_value=city) as check:
            result = controller._wait_for_dispatch_change(
                ScreenState.RESOURCE_FOUND, timeout=0,
                expected_states=(ScreenState.NEW_TROOPS_PROMPT,),
            )
        self.assertEqual(result[1].state, ScreenState.CITY)
        self.assertEqual(game.screenshot.call_count, 6)
        self.assertEqual([call.kwargs["fast_only"] for call in check.call_args_list],
                         [False, True, False, True, True, False])
        self.assertGreater(game.wait.call_args.args[0], game.timing.poll_interval)

    def test_march_confirmation_keeps_full_screen_checks(self):
        game = MagicMock(timing=TimingConfig())
        detector = MagicMock()
        controller = FarmingController(game, detector=detector, log=lambda _: None)
        troops = ScreenDetection(ScreenState.TROOP_COMPOSITION, 0.95, "march button still visible")
        world = ScreenDetection(ScreenState.WORLD_MAP, 0.95, "world map")
        detector.detect.side_effect = [troops, troops, troops, world]
        _, result = controller._wait_for_dispatch_change(
            ScreenState.TROOP_COMPOSITION, timeout=2, expected_states=(ScreenState.WORLD_MAP,),
        )
        self.assertEqual(result.state, ScreenState.WORLD_MAP)
        for call in detector.detect.call_args_list:
            self.assertIn(ScreenState.TROOP_COMPOSITION, call.kwargs["candidate_states"])
            self.assertFalse(call.kwargs["fast_only"])

    def test_each_army_reads_a_fresh_screen_even_with_a_recent_world_frame(self):
        for age in (0.0, 2.0):
            with self.subTest(age=age):
                detector = MagicMock()
                controller = FarmingController(MagicMock(), detector=detector, log=lambda _: None)
                controller.context.preferred_resource = Resource.FOOD
                world = ScreenDetection(ScreenState.WORLD_MAP, 0.95, "map")
                found = ScreenDetection(ScreenState.RESOURCE_FOUND, 0.95, "node", resource_coordinates=(10, 20))
                controller._next_world_screen = (Path("map"), world, time.monotonic() - age)
                detector.detect.return_value = found
                with patch.object(controller, "_read_screen", return_value=(Path("fresh"), world)) as read, \
                     patch.object(controller, "_press_and_wait", return_value=(Path("node"), found)), \
                     patch.object(controller, "_dispatch_army", return_value=True), \
                     patch.object(controller, "_remember_farmed_node"):
                    self.assertTrue(controller._farm_one_army(2, {r: 8 for r in Resource}, set()))
                read.assert_called_once_with()


class PerformanceStatsTests(unittest.TestCase):
    def test_nested_measurements_do_not_double_count_ocr(self):
        @timed("ocr")
        def ocr():
            return 8
        @timed("detection")
        def detect():
            return ocr()
        stats = PerformanceStats()
        with collect_performance(stats), \
             patch("rok_automation.performance.perf_counter", side_effect=[0, 1, 3, 5]):
            self.assertEqual(detect(), 8)
        self.assertEqual(stats.totals, {"ocr": 2, "detection": 3})
        detect()  # Collector is no longer active.
        self.assertEqual(stats.counts, {"ocr": 1, "detection": 1})

    def test_account_failure_keeps_timings_and_clears_observations(self):
        logs = []
        controller = FarmingController(MagicMock(), detector=ScreenDetector(), log=logs.append)
        @timed("capture")
        def fail(**kwargs):
            controller._stockpile_cache = (0, {Resource.GOLD: 1})
            raise FarmingError("missing screen")
        with patch.object(controller, "_farm_account", side_effect=fail), \
             patch.object(controller, "_save_session_summary"):
            with self.assertRaises(FarmingError):
                controller._run_one_account()
        self.assertIsNone(controller._stockpile_cache)
        self.assertEqual(controller.session_performance[0]["operations"]["capture"]["calls"], 1)
        self.assertFalse(any("timing:" in line.lower() for line in logs))

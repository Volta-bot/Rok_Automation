import os
import tempfile
import unittest
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from threading import Event
from unittest.mock import Mock, call, patch

import cv2
import numpy as np

from rok_automation.automation.controller import FarmingController, FarmingError, UnconfirmedMarchError
from rok_automation.automation.gathering_estimate import GatheringScreen, log_gathering_estimate
from rok_automation.automation.session_summary import SessionSummary
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.emulators.mumu import mumu
from rok_automation.game.error_screenshots import set_error_png_enabled
from rok_automation.game.interface import TimingConfig
from rok_automation.logic.gathering_time import gathering_duration
from rok_automation.logic.resource_selector import Resource, SearchTarget
from rok_automation.settings import SETTINGS_PATH_ENV, set_preference
from rok_automation.vision.gathering import (
    locate_node_after_pan, read_gathering_bonus, read_march_seconds, read_node_reserve,
    reserve_blocked_by_marker,
)
from rok_automation.vision.screen import ScreenDetection, ScreenState, cache_captured_frame


class TestGatheringInputReads(unittest.TestCase):
    def test_march_timer_reads_only_the_row_beneath_the_button_label(self):
        frame = np.zeros((642, 952, 3), dtype=np.uint8)
        button = (612, 532, 270, 88)
        with patch("rok_automation.vision.gathering.read_text_region", side_effect=(
            ("24.022", "00:01:60"), ("00:00:05",),
        )) as ocr:
            self.assertEqual(read_march_seconds(frame, button), 5)
            self.assertEqual(ocr.call_count, 2)
            left, top, width, height = ocr.call_args.args[1]
            self.assertTrue(left <= 726 and left + width >= 802)
            self.assertTrue(577 < top <= 585 and 601 <= top + height < 610)
        with patch("rok_automation.vision.gathering.read_text_region", side_effect=(
            RuntimeError("OCR unavailable"), ("00:60:07",), (),
        )) as ocr:
            self.assertIsNone(read_march_seconds(frame, button))
            self.assertEqual(ocr.call_count, 3)

    def test_matches_the_centered_patch_after_an_upward_pan(self):
        before = np.random.default_rng(42).integers(0, 255, (720, 1280), dtype=np.uint8)
        after = np.zeros_like(before)
        after[:590, 7:] = before[130:, :-7]
        self.assertEqual(locate_node_after_pan(before, after), (647, 230))
        self.assertIsNone(locate_node_after_pan(before, before))
        self.assertIsNone(locate_node_after_pan(before, after[:, :1200]))

        smaller = cv2.resize(before[320:400, 595:685], None, fx=.9, fy=.9)
        after.fill(0)
        y, x = 214 - smaller.shape[0] // 2, 620 - smaller.shape[1] // 2
        after[y:y + smaller.shape[0], x:x + smaller.shape[1]] = smaller
        self.assertEqual(locate_node_after_pan(before, after), (620, 214))

    def test_detects_marker_icon_and_distance_badge_over_reserve(self):
        button = (802, 430, 237, 98)
        for marker_top, blocked in ((213, True), (276, True), (318, False)):
            with self.subTest(marker_top=marker_top):
                frame = np.zeros((720, 1280, 3), dtype=np.uint8)
                frame[180:329, 1164:1175] = (5, 200, 15)  # Territory border to the right.
                frame[marker_top:marker_top + 39, 1113:1140] = (5, 200, 15)
                self.assertEqual(reserve_blocked_by_marker(frame, button), blocked)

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

    def test_return_uses_two_travel_legs_and_keeps_the_gathering_log_on_timer_failure(self):
        screen = GatheringScreen(np.zeros((8, 10, 3), dtype=np.uint8), (1, 1, 4, 4))
        dispatched_at = datetime(2026, 1, 1, 9, tzinfo=UTC)
        errors = Mock()
        with patch("rok_automation.automation.gathering_estimate.read_node_reserve", return_value=373_897), patch(
            "rok_automation.automation.gathering_estimate.read_gathering_bonus", return_value=Decimal("269.5"),
        ), patch("rok_automation.automation.gathering_estimate.read_march_seconds", side_effect=(5, None)):
            for expected in (datetime(2026, 1, 1, 11, 11, 35, tzinfo=UTC), None):
                result = log_gathering_estimate(
                    "Farm", 1, Resource.GOLD, screen, screen, dispatched_at=dispatched_at,
                    confirmed=True, errors=errors, log=self.log.append,
                )
                self.assertEqual(result, expected)
        self.assertEqual(sum("02:11:25" in line for line in self.log), 2)
        self.assertIn("could not read march timer", self.log[-1])
        self.assertEqual(errors.save.call_args.args, ("march timer",))

        with patch("rok_automation.automation.gathering_estimate.read_node_reserve", return_value=None), patch(
            "rok_automation.automation.gathering_estimate.read_march_seconds",
        ) as read_timer:
            self.assertIsNone(log_gathering_estimate(
                "Farm", 2, Resource.GOLD, screen, screen, dispatched_at=dispatched_at,
                confirmed=True, errors=errors, log=self.log.append,
            ))
            read_timer.assert_not_called()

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

    def test_longer_upward_pan_reopens_only_a_node_with_matching_coordinates(self):
        button = (802, 430, 237, 98)
        world = ScreenDetection(ScreenState.WORLD_MAP, .99, "world")
        self.game.screenshot.return_value = self.live
        before = np.random.default_rng(42).integers(0, 255, (720, 1280), dtype=np.uint8)
        after = np.zeros_like(before)
        after[:525] = before[195:]
        for reopened_coords in ((1040, 812), (1041, 812), None):
            with self.subTest(reopened_coords=reopened_coords):
                self.game.reset_mock()
                self.detector.detect.return_value = world
                reopened = (self.live, ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "gather", button,
                                                       resource_coordinates=reopened_coords))
                with patch.object(self.controller, "_wait_for_dispatch_change", side_effect=(
                    (self.live, world), reopened,
                )) as wait, patch("rok_automation.automation.controller.load_gray_frame", side_effect=(before, after)), \
                     patch("rok_automation.automation.controller.load_color_frame", return_value=None):
                    result = self.controller._reopen_node_after_pan((1040, 812), 1280, 720)
                self.game.drag.assert_called_once_with((426, 475), (426, 281), self.live, duration=0.55)
                self.assertEqual(self.game.tap.call_args_list, [call(320, 432), call(640, 165)])
                self.assertTrue(wait.call_args.kwargs["read_found_details"])
                self.assertEqual(result, reopened if reopened_coords == (1040, 812) else None)

    def test_reopen_pans_left_if_reserve_is_still_covered_after_the_first_pan(self):
        coords = (1040, 812)
        world = ScreenDetection(ScreenState.WORLD_MAP, .99, "world")
        first = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "first", (802, 330, 237, 98),
                                resource_coordinates=coords)
        second = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "second", (561, 330, 237, 98),
                                 resource_coordinates=coords)
        before = np.random.default_rng(42).integers(0, 255, (720, 1280), dtype=np.uint8)
        after_up = np.zeros_like(before)
        after_up[:525] = before[195:]
        after_left = np.zeros_like(before)
        after_left[:, :1040] = after_up[:, 240:]
        self.game.screenshot.return_value = self.live
        self.detector.detect.return_value = world
        with patch.object(self.controller, "_wait_for_dispatch_change", side_effect=(
            (self.live, world), (self.live, first), (self.live, world), (self.live, second),
        )), patch("rok_automation.automation.controller.load_gray_frame", side_effect=(
            before, after_up, after_up, after_left,
        )), patch("rok_automation.automation.controller.load_color_frame", return_value=Mock()), patch(
            "rok_automation.automation.controller.reserve_blocked_by_marker", return_value=True,
        ) as covered:
            self.assertEqual(self.controller._reopen_node_after_pan(coords, 1280, 720), (self.live, second))

        covered.assert_called_once()
        self.assertEqual(self.game.tap.call_args_list, [call(320, 432), call(640, 165), call(320, 432), call(400, 165)])
        self.assertEqual(self.game.drag.call_args_list, [
            call((426, 475), (426, 281), self.live, duration=0.55),
            call((538, 475), (294, 475), self.live, duration=0.55),
        ])

    def test_disconnect_after_march_never_confirms_or_retries_the_submission(self):
        disconnect = ScreenDetection(ScreenState.NETWORK_DISCONNECTED, .99, "network", (541, 451, 198, 46))
        world = ScreenDetection(ScreenState.WORLD_MAP, .99, "world")

        def transition(clicked_state, **_):
            if clicked_state is ScreenState.TROOP_COMPOSITION:
                return self.live, disconnect
            return None

        for result in ((self.live, world), FarmingError("Could not reconnect")):
            with self.subTest(result=result):
                self.game.reset_mock()
                self._mock_dispatch_frames(0)
                with patch.object(self.controller, "_wait_for_dispatch_change", side_effect=transition), patch.object(
                    self.controller, "_read_screen", side_effect=[result],
                ) as recover, self.assertRaises(UnconfirmedMarchError):
                    self.controller._dispatch_army(self.target, 1)

                self.assertEqual(self.game.click.call_count, 3)
                self.assertEqual(self.controller.session_targets, [])
                recover.assert_called_once_with(initial_screenshot=self.live)

    def test_farming_reopens_a_blocked_search_result_once_before_dispatch(self):
        set_preference("estimate_farming_time", True)
        self.controller.context.preferred_resource = Resource.GOLD
        viewport = np.zeros((720, 1280, 3), dtype=np.uint8)
        cache_captured_frame(self.live, viewport, memory_only=True)
        coords = (1040, 812)
        node = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "gather", (802, 430, 237, 98),
                               resource_coordinates=coords)
        panel = ScreenDetection(ScreenState.RESOURCE_SEARCH, .99, "search", (351, 419, 173, 75),
                                preferred_resource=Resource.GOLD)
        with patch.object(self.controller, "_read_screen", return_value=(self.live, panel)), patch.object(
            self.controller, "_set_search_level", return_value=(self.live, panel),
        ), patch.object(self.controller, "_wait_for_search_result", return_value=(self.live, node)), patch(
            "rok_automation.automation.controller.reserve_blocked_by_marker", return_value=True,
        ), patch.object(self.controller, "_reopen_node_after_pan", return_value=(self.live, node)) as reopen, \
             patch.object(self.controller, "_dispatch_army", return_value=True) as dispatch, \
             patch.object(self.controller, "_remember_farmed_node"):
            self.assertTrue(self.controller._farm_one_army(1, dict.fromkeys(Resource, 8), set()))

        reopen.assert_called_once_with(coords, 1280, 720)
        dispatch.assert_called_once_with(self.target, 1, coordinates=coords, initial_node=(self.live, node.bounds))

    def test_farming_searches_again_when_reopened_node_cannot_be_verified(self):
        set_preference("estimate_farming_time", True)
        self.controller.context.preferred_resource = Resource.GOLD
        cache_captured_frame(self.live, np.zeros((720, 1280, 3), dtype=np.uint8), memory_only=True)
        button = (802, 430, 237, 98)
        node = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "first", button, resource_coordinates=(1040, 812))
        other = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "unverified", button, resource_coordinates=(1041, 812))
        verified = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "new search", button, resource_coordinates=(1050, 813))
        panel = ScreenDetection(ScreenState.RESOURCE_SEARCH, .99, "search", (351, 419, 173, 75),
                                preferred_resource=Resource.GOLD)
        self.game.screenshot.return_value = self.live
        with patch.object(self.controller, "_read_screen", side_effect=((self.live, panel), (self.live, other))), \
             patch.object(self.controller, "_press_and_wait", return_value=(self.live, panel)) as open_search, \
             patch.object(self.controller, "_set_search_level", return_value=(self.live, panel)), \
             patch.object(self.controller, "_wait_for_search_result", side_effect=(
                 (self.live, node), (self.live, verified),
             )), patch("rok_automation.automation.controller.reserve_blocked_by_marker", side_effect=(True, False)), \
             patch.object(self.controller, "_reopen_node_after_pan", return_value=None) as reopen, \
             patch.object(self.controller, "_dispatch_army", return_value=True) as dispatch, \
             patch.object(self.controller, "_remember_farmed_node"):
            self.assertTrue(self.controller._farm_one_army(1, dict.fromkeys(Resource, 8), set()))

        reopen.assert_called_once()
        self.assertIs(open_search.call_args.args[1], other)
        dispatch.assert_called_once_with(self.target, 1, coordinates=verified.resource_coordinates,
                                         initial_node=(self.live, button))

    def test_disabled_dispatch_uses_no_estimate_frames_even_if_error_pngs_are_on(self):
        set_error_png_enabled(True)
        self._mock_dispatch_frames(0)
        with patch.object(self.controller, "_snapshot_gathering_screen") as snapshot:
            self.assertTrue(self.controller._dispatch_army(self.target, 1, initial_node=(self.live, (1, 1, 4, 4))))
        snapshot.assert_not_called()
        self.assertIsNone(self.controller._estimate_executor)
        self.assertEqual(len(self.controller._regular_dispatches), 1)
        self.assertIsNone(self.controller._regular_dispatches[0].expected_return_at)
        self.assertFalse((self.folder / "error").exists())
        self.assertFalse(any("gathering time" in line for line in self.log))

    def test_final_report_drains_estimates_and_counts_regular_dispatches_since_run_start(self):
        controller = self.controller
        controller.session_summary_path = self.folder / "report.json"
        controller._report_run_id = "new run"
        controller._report_run_start = 1
        controller.session_targets = [self.target]
        self._mock_dispatch_frames(0)
        self.assertTrue(controller._dispatch_army(self.target, 1))
        set_preference("estimate_farming_time", True)
        dispatched_at = datetime(2026, 1, 1, 9, tzinfo=UTC)
        with patch("rok_automation.automation.controller.datetime", wraps=datetime) as clock, patch(
            "rok_automation.automation.gathering_estimate.read_node_reserve", side_effect=(373_897, None, None),
        ), patch("rok_automation.automation.gathering_estimate.read_gathering_bonus", return_value=Decimal("269.5")), patch(
            "rok_automation.automation.gathering_estimate.read_march_seconds", return_value=5,
        ):
            clock.now.return_value = dispatched_at
            self._mock_dispatch_frames(10)
            self.assertTrue(controller._dispatch_army(self.target, 2))
            self._mock_dispatch_frames(20)
            self.assertTrue(controller._dispatch_army(self.target, 3))
            self._mock_dispatch_frames(30)
            with patch.object(controller, "_wait_for_dispatch_change", return_value=None), patch(
                "rok_automation.automation.controller.screen_scan_attempts", return_value=range(3),
            ), self.assertRaises(UnconfirmedMarchError):
                controller._dispatch_army(self.target, 4)
            FarmingController._save_session_summary(controller, status="complete")

        summary = SessionSummary.load(controller.session_summary_path)
        self.assertEqual(len(summary.targets), 4)
        self.assertTrue(summary.gathering_returns.enabled)
        self.assertTrue(summary.gathering_returns.finalized)
        self.assertEqual(summary.gathering_returns.dispatch_count, 3)
        self.assertEqual(summary.gathering_returns.return_times, [datetime(2026, 1, 1, 11, 11, 35, tzinfo=UTC)])
        self.assertIsNone(controller._estimate_executor)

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

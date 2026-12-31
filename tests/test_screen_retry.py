import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch

import cv2
import numpy as np

from rok_automation.game.screen_retry import screen_scan_attempts
from rok_automation.game.interface import TimingConfig
from rok_automation.game.emulators import EmulatorError
from rok_automation.automation.controller import FarmingController, FarmingError
from rok_automation.automation.daily_reward import DailyRewardClaimer
from rok_automation.automation.gmail_switcher import GmailIdentity
from rok_automation.automation.session_summary import SessionSummary
from rok_automation.vision.screen import (
    ScreenDetection, ScreenDetector, ScreenState, cache_captured_frame, load_color_frame,
)


class ScreenRetryTests(unittest.TestCase):
    def test_expired_deadline_still_allows_initial_scan_plus_five_rescans(self):
        self.assertEqual(list(screen_scan_attempts(0, clock=lambda: 1)), list(range(1, 7)))

    def test_deadline_can_allow_more_than_five_rescans(self):
        clock = iter([0] * 8 + [10])
        self.assertEqual(len(list(screen_scan_attempts(5, clock=lambda: next(clock)))), 8)

    def test_daily_rewards_can_find_menu_on_fifth_rescan_after_timeout(self):
        game = MagicMock()
        claimer = DailyRewardClaimer(game, detector=MagicMock(), log=lambda _: None)
        frames = [object() for _ in range(6)]
        condition = MagicMock(side_effect=[False] * 5 + [True])
        with patch.object(claimer, "_capture", side_effect=[(Path(str(i)), f, (1280, 720)) for i, f in enumerate(frames)]), \
             patch("rok_automation.automation.daily_reward.time.monotonic", side_effect=range(100)), \
             patch("rok_automation.game.popups.close_mailbox", return_value=False):
            self.assertTrue(claimer._wait_for_condition(condition, timeout=0))
        self.assertEqual([call.args[1] for call in condition.call_args_list], frames)
        game.click.assert_not_called()

    def test_daily_rewards_failure_rescans_without_repeating_clicks(self):
        game = MagicMock()
        claimer = DailyRewardClaimer(game, detector=MagicMock(), log=lambda _: None)
        with patch.object(claimer, "_capture", return_value=(Path("frame"), np.zeros((1, 1, 3)), (1, 1))) as capture, \
             patch("rok_automation.automation.daily_reward.time.monotonic", side_effect=range(100)), \
             patch("rok_automation.game.popups.close_mailbox", return_value=False):
            self.assertFalse(claimer._wait_for_condition(lambda *_: False, timeout=0))
        self.assertEqual(capture.call_count, 6)
        game.click.assert_not_called()

    def test_farming_wait_rescans_even_when_capture_exceeds_timeout(self):
        game = MagicMock(timing=TimingConfig())
        detector = MagicMock()
        detector.detect.return_value = ScreenDetection(ScreenState.UNKNOWN, 0, "loading")
        controller = FarmingController(game, detector=detector, log=lambda _: None)
        with patch("rok_automation.automation.controller.time.monotonic", side_effect=range(0, 1000, 100)):
            with self.assertRaises(FarmingError):
                controller._wait_for_states({ScreenState.RESOURCE_SEARCH})
        self.assertEqual(game.screenshot.call_count, 6)

    def test_farming_waits_for_city_when_loading_logo_covers_the_hud(self):
        city = Path(__file__).parent / "fixtures" / "forge_bone_stacked.png"
        logo = cv2.imread(str(city.parents[2] / "templates/navigation/loading_logo.png"))
        frame = load_color_frame(city).copy()
        frame[20:212, 332:948] = cv2.resize(logo, (616, 192))
        loading = Path("loading.png")
        cache_captured_frame(loading, frame, memory_only=True)

        game = MagicMock(timing=TimingConfig())
        detector = ScreenDetector()
        controller = FarmingController(game, detector=detector, log=lambda _: None)
        elapsed = 0.0

        def wait(seconds):
            nonlocal elapsed
            elapsed += seconds

        game.wait.side_effect = wait
        game.screenshot.side_effect = lambda: loading if elapsed < 8 else city
        with patch("rok_automation.automation.controller.time.monotonic", side_effect=lambda: elapsed), \
             patch.object(controller, "_wait_for_dispatch_change", return_value=(
                 Path("world.png"), ScreenDetection(ScreenState.WORLD_MAP, 0.99, "search button"),
             )):
            _, detection = controller._open_world_map_directly()

        self.assertIs(detection.state, ScreenState.WORLD_MAP)
        self.assertGreaterEqual(elapsed, 8)
        self.assertEqual(game.click.call_count, 1)
        self.assertEqual(game.click.call_args.args[1], city)
        self.assertIs(detector.detect(
            loading, read_account=False, candidate_states={ScreenState.CITY},
        ).state, ScreenState.UNKNOWN)

    def test_network_dialog_requires_both_title_and_reconnect_button_and_masks_city(self):
        city = Path(__file__).parent / "fixtures" / "forge_bone_stacked.png"
        templates = city.parents[2] / "templates/navigation"
        frame = load_color_frame(city).copy()
        frame[451:497, 541:739] = cv2.imread(str(templates / "network_reconnect_button.png"))
        popup = Path("network-dialog.png")
        detector = ScreenDetector()
        cache_captured_frame(popup, frame.copy(), memory_only=True)
        self.assertIs(detector.detect(popup, read_account=False).state, ScreenState.CITY)

        frame[177:215, 462:818] = cv2.imread(str(templates / "network_disconnected_title.png"))
        for width, height in ((1280, 720), (960, 540)):
            with self.subTest(width=width):
                cache_captured_frame(popup, cv2.resize(frame, (width, height)), memory_only=True)
                hit = detector.detect(popup, read_account=False)
                self.assertIs(hit.state, ScreenState.NETWORK_DISCONNECTED)
                x, y, w, h = hit.bounds
                self.assertAlmostEqual((x + w / 2) / width, .5, delta=.01)
                self.assertAlmostEqual((y + h / 2) / height, .66, delta=.01)
                self.assertIs(detector.detect(
                    popup, read_account=False, candidate_states={ScreenState.CITY},
                ).state, ScreenState.UNKNOWN)

    @patch("rok_automation.game.popups.close_extended_view", return_value=False)
    @patch("rok_automation.game.popups.close_scout_manager", return_value=False)
    @patch("rok_automation.game.popups.back_out_of_unknown_menu", return_value=False)
    def test_farming_reconnects_before_restart_and_waits_for_a_fresh_view(self, *_):
        game = Mock(timing=TimingConfig())
        detector, restart = Mock(), Mock()
        controller = FarmingController(game, detector=detector, restart_game=restart, log=Mock())
        popup, loading, world = Path("disconnect"), Path("reloading"), Path("world")
        disconnect = ScreenDetection(ScreenState.NETWORK_DISCONNECTED, .99, "network", (541, 451, 198, 46))
        ready = ScreenDetection(ScreenState.WORLD_MAP, .99, "world map")
        screens = {
            popup: disconnect, loading: ScreenDetection(ScreenState.UNKNOWN, 0, "reconnecting"), world: ready,
        }
        detector.detect.side_effect = lambda screenshot, **_: screens[screenshot]
        elapsed = 0.0
        capture_times = []

        def wait(seconds):
            nonlocal elapsed
            elapsed += seconds

        def capture():
            capture_times.append(elapsed)
            return loading if elapsed < 7 else world

        game.wait.side_effect = wait
        game.screenshot.side_effect = capture
        with patch("rok_automation.automation.controller.restart_rok_enabled", return_value=True), \
             patch("rok_automation.automation.controller.time.monotonic", side_effect=lambda: elapsed):
            self.assertEqual(controller._read_screen(initial_screenshot=popup), (world, ready))

        game.click.assert_called_once_with(disconnect.bounds, popup)
        self.assertGreaterEqual(capture_times[0], 3)
        self.assertGreaterEqual(elapsed, 7)
        restart.assert_not_called()
        self.assertEqual(controller.context.restart_count, 0)

    def test_search_surfaces_the_disconnect_dialog_without_waiting_for_a_search_result(self):
        game = Mock(timing=TimingConfig())
        game.screenshot.return_value = Path("disconnect")
        detector = Mock()
        detector.detect.return_value = ScreenDetection(ScreenState.NETWORK_DISCONNECTED, .99, "network")
        controller = FarmingController(game, detector=detector, log=Mock())

        self.assertEqual(controller._wait_for_search_result(None), (Path("disconnect"), detector.detect.return_value))
        self.assertIn(ScreenState.NETWORK_DISCONNECTED, detector.detect.call_args.kwargs["candidate_states"])
        game.wait.assert_not_called()

    def test_persistent_disconnect_does_not_restart_the_game(self):
        game = Mock(timing=TimingConfig())
        popup = Path("disconnect")
        game.screenshot.return_value = popup
        detector, restart = Mock(), Mock()
        detector.detect.return_value = ScreenDetection(ScreenState.NETWORK_DISCONNECTED, .99, "network", (541, 451, 198, 46))
        controller = FarmingController(game, detector=detector, restart_game=restart, log=Mock())

        with self.assertRaisesRegex(FarmingError, "could not reconnect"):
            controller._read_screen()

        self.assertEqual(game.click.call_count, 2)
        self.assertEqual(game.wait.call_count, 2)
        restart.assert_not_called()

    @patch("rok_automation.game.popups.close_extended_view", return_value=False)
    @patch("rok_automation.game.popups.close_scout_manager", return_value=False)
    @patch("rok_automation.game.popups.back_out_of_unknown_menu", return_value=False)
    def test_restart_preserves_the_active_character_and_reports_before_relaunch(
        self, back, _scout, _extended,
    ):
        game = MagicMock(timing=TimingConfig())
        game.screenshot.side_effect = [Path("unknown")] * 6 + [Path("loading"), Path("city")]
        unknown = ScreenDetection(ScreenState.UNKNOWN, 0, "unrecognized")
        loading = ScreenDetection(ScreenState.LOADING, 0.99, "startup")
        city = ScreenDetection(ScreenState.CITY, 0.99, "HUD")
        detector = Mock()
        detector.detect.side_effect = [unknown] * 6 + [loading, city]
        with TemporaryDirectory() as directory:
            summary = Path(directory) / "summary.json"
            restart = Mock()
            controller = FarmingController(
                game, detector=detector, restart_game=restart, session_summary_path=summary,
                log=Mock(),
            )
            controller._current_gmail_for_progress = GmailIdentity(email="farm@example.com")
            controller.context.account_name = "Farm"
            controller.context.armies_dispatched = 2

            def check_before_relaunch():
                saved = SessionSummary.load(summary).current_run_failures[0]
                self.assertEqual((saved.name, saved.index, saved.restart_count), ("Farm", 2, 1))
                self.assertEqual(saved.gmail.email, "farm@example.com")
                self.assertEqual(game.screenshot.call_count, 6)

            def farm(**_):
                self.assertEqual(controller._read_screen(), (Path("city"), city))
                return controller.context

            restart.side_effect = check_before_relaunch
            with patch.object(controller, "_farm_account", side_effect=farm), \
                 patch("rok_automation.automation.controller.restart_rok_enabled", return_value=True), \
                 patch("rok_automation.automation.controller.time.monotonic", side_effect=range(0, 1000, 10)):
                context, skip = controller._run_account_with_skip(expected_account_name="Farm", index=2)

            self.assertIsNone(skip)
            self.assertEqual(context.armies_dispatched, 2)
            self.assertEqual(context.restart_count, 1)
            self.assertEqual(back.call_count, 6)
            restart.assert_called_once()
            self.assertTrue(all(not call.kwargs["read_account"] for call in detector.detect.call_args_list))
            controller._log_character_failures()
            controller.log.assert_any_call(
                "[Error] 1. Farm - farm@example.com - position 3 - "
                "Game restart required 1 time after an unrecognized screen"
            )

    @patch("rok_automation.game.popups.close_extended_view", return_value=False)
    @patch("rok_automation.game.popups.close_scout_manager", return_value=False)
    @patch("rok_automation.game.popups.back_out_of_unknown_menu", return_value=False)
    def test_restart_respects_the_preference_and_times_out_after_one_relaunch(self, *_):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                game = MagicMock(timing=TimingConfig())
                game.screenshot.return_value = Path("unknown")
                detector, restart = Mock(), Mock()
                unknown = ScreenDetection(ScreenState.UNKNOWN, 0, "unrecognized")
                detector.detect.return_value = unknown
                controller = FarmingController(game, detector=detector, restart_game=restart, log=lambda _: None)
                with patch("rok_automation.automation.controller.restart_rok_enabled", return_value=enabled), \
                     patch("rok_automation.automation.controller.time.monotonic", side_effect=range(0, 5000, 100)):
                    if enabled:
                        with self.assertRaisesRegex(EmulatorError, "after restarting Rise of Kingdoms"):
                            controller._read_screen()
                        restart.assert_called_once()
                    else:
                        self.assertEqual(controller._read_screen(), (Path("unknown"), unknown))
                        restart.assert_not_called()

    def test_failed_campaign_menu_does_not_proceed_to_next_step(self):
        claimer = DailyRewardClaimer(MagicMock(), detector=MagicMock(), log=lambda _: None)
        with patch.object(claimer, "_capture", return_value=(Path("frame"), np.zeros((720, 1280, 3)), (1280, 720))), \
             patch.object(claimer, "_is_screen", return_value=False), \
             patch.object(claimer, "_find_chien_dich", return_value=(1, 2, 3, 4)), \
             patch.object(claimer, "_wait_for_condition", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "Chiến dịch menu did not open"):
                claimer._open_chien_dich_menu()

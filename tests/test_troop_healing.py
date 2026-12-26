import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import cv2
import numpy as np

from rok_automation.automation.context import FarmContext
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import GmailIdentity, GmailSwitchResult
from rok_automation.automation.session_summary import (
    CharacterFailure,
    SessionSummary,
    character_failure_lines,
)
from rok_automation.automation.troop_healing import TroopHealResult, TroopHealer
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.error_screenshots import error_screenshot_run, set_error_png_enabled
from rok_automation.game.flags import auto_heal_enabled, set_auto_heal
from rok_automation.logic.resource_selector import Resource
from rok_automation.vision.hospital_healing import (
    locate_hospital_healing,
    locate_troop_healing_screen,
    read_healing_duration,
    read_troop_healing_cost,
)
from rok_automation.vision.screen import ScreenDetection, ScreenState, cache_captured_frame, load_color_frame


_FIXTURES = Path(__file__).parent / "fixtures"
_HEAL_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "city" / "hospital_heal_icon.png"
_HEALING_SCREEN = _FIXTURES / "troop_healing.png"
_ACTIVE_HEALING_DIALOG = _FIXTURES / "troop_healing_active_dialog.png"
_CITY = _FIXTURES / "event_pumpkin_city.png"


def _active_healing_frame():
    # The active fixture is a dialog crop. Place it in the game's 1280×720 frame.
    frame = cv2.imread(str(_HEALING_SCREEN))
    dialog = cv2.imread(str(_ACTIVE_HEALING_DIALOG))
    frame[55:670, 151:1127] = cv2.resize(dialog, (976, 615))
    return frame


class TestTroopHealingVision(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def _city_with_heal_icon(self) -> Path:
        frame = cv2.imread(str(_CITY))
        icon = cv2.imread(str(_HEAL_TEMPLATE))
        height, width = icon.shape[:2]
        frame[300:300 + height, 600:600 + width] = icon
        path = self.root / "city_heal.png"
        self.assertTrue(cv2.imwrite(str(path), frame))
        return path

    def test_detects_healing_dialog_and_reads_cost_at_multiple_sizes(self):
        source = cv2.imread(str(_HEALING_SCREEN))
        for name, frame in (
            ("canonical", source),
            ("small", cv2.resize(source, (960, 540), interpolation=cv2.INTER_AREA)),
        ):
            with self.subTest(size=name):
                path = self.root / f"{name}.png"
                self.assertTrue(cv2.imwrite(str(path), frame))
                screen = locate_troop_healing_screen(path)
                self.assertIsNotNone(screen)
                self.assertIsNotNone(screen.close)
                self.assertIsNotNone(screen.confirm)
                costs = read_troop_healing_cost(frame)
                self.assertEqual(costs, {
                    Resource.FOOD: 34_800,
                    Resource.WOOD: 31_800,
                    Resource.STONE: 19_800,
                    Resource.GOLD: 2_600,
                })

    def test_city_frame_is_not_mistaken_for_the_healing_dialog(self):
        self.assertIsNone(locate_troop_healing_screen(_CITY))

    def test_speed_up_label_identifies_active_healing_at_multiple_sizes(self):
        source = _active_healing_frame()
        for name, frame in (
            ("canonical", source),
            ("small", cv2.resize(source, (960, 540), interpolation=cv2.INTER_AREA)),
        ):
            with self.subTest(size=name):
                path = self.root / f"active_{name}.png"
                cache_captured_frame(path, frame, memory_only=True)
                screen = locate_troop_healing_screen(path)
                self.assertIsNotNone(screen)
                self.assertTrue(screen.in_progress)
                self.assertIsNone(screen.confirm)
                self.assertIsNotNone(screen.close)

    def test_dialog_stays_identifiable_when_timed_heal_button_is_hidden(self):
        frame = cv2.imread(str(_HEALING_SCREEN))
        button = locate_troop_healing_screen(_HEALING_SCREEN).confirm
        self.assertEqual(read_healing_duration(frame, button), 821)
        frame[530:626, 832:1113] = 0
        path = self.root / "dialog_without_button.png"
        cache_captured_frame(path, frame, memory_only=True)
        screen = locate_troop_healing_screen(path)
        self.assertIsNotNone(screen)
        self.assertIsNone(screen.confirm)
        self.assertIsNotNone(screen.close)


class TestTroopHealer(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / "state"
        self.enterContext(patch.dict(os.environ, {"ROK_STATE_DIR": str(self.state)}))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.root))
        self.error_flag = self.state / "error_png.flag"
        set_error_png_enabled(True, self.error_flag)
        self.city = self._city_with_icon()
        self.log = Mock()

    def _city_with_icon(self) -> Path:
        frame = cv2.imread(str(_CITY))
        icon = cv2.imread(str(_HEAL_TEMPLATE))
        height, width = icon.shape[:2]
        frame[300:300 + height, 600:600 + width] = icon
        path = self.root / "city_heal.png"
        self.assertTrue(cv2.imwrite(str(path), frame))
        return path

    def _game(self, *screenshots: Path) -> Mock:
        game = Mock(instance=EmulatorInstance(0, "Test"))
        game.screenshot.side_effect = list(screenshots)
        return game

    def _affordable_stockpiles(self):
        return {
            Resource.FOOD: 100_000,
            Resource.WOOD: 100_000,
            Resource.STONE: 100_000,
            Resource.GOLD: 50_000,
        }

    def _city_with_countdown(self, text="00:13:40", *, with_marker=False) -> Path:
        frame = cv2.imread(str(self.city if with_marker else _CITY))
        cv2.rectangle(frame, (578, 334), (649, 352), (97, 66, 42), -1)
        cv2.putText(frame, text, (584, 347), cv2.FONT_HERSHEY_SIMPLEX,
                    0.47, (255, 255, 255), 1, cv2.LINE_AA)
        path = self.root / f"timer_{text.replace(':', '_')}_{with_marker}.png"
        self.assertTrue(cv2.imwrite(str(path), frame))
        return path

    def _saved_healing_pngs(self):
        return list((self.root / "error").glob("*/*/troop healing screen - *.png"))

    def _active_healing_screen(self):
        path = self.root / "active_healing.png"
        cache_captured_frame(path, _active_healing_frame(), memory_only=True)
        return path

    def test_speed_up_confirms_healing_when_the_dialog_stays_open(self):
        active = self._active_healing_screen()
        game = self._game(_HEALING_SCREEN, active)
        result = TroopHealer(
            game, log=self.log, read_stockpiles=Mock(return_value=self._affordable_stockpiles()),
        ).heal(self.city)

        self.assertEqual(result.status, "healed")
        self.assertEqual(game.screenshot.call_count, 2)
        self.assertEqual(game.click.call_count, 3)
        self.assertEqual(game.click.call_args.args, (locate_troop_healing_screen(active).close.bounds, active))

    def test_active_healing_before_the_tap_is_reported_as_already_in_progress(self):
        active = self._active_healing_screen()
        game = self._game(active)
        result = TroopHealer(game, log=self.log).heal(self.city)

        self.assertEqual(result.status, "in_progress")
        self.assertEqual(game.click.call_count, 2)
        self.assertEqual(game.click.call_args.args, (locate_troop_healing_screen(active).close.bounds, active))

    def test_heals_when_affordable_and_saves_dialog_before_capture_path_is_reused(self):
        path = self.root / "capture.png"
        sources = iter((self.city, _HEALING_SCREEN, self._city_with_countdown()))

        def capture():
            cache_captured_frame(path, load_color_frame(next(sources)), memory_only=True)
            return path

        def read_stockpiles(screenshot):
            self.assertIsNotNone(locate_hospital_healing(screenshot))
            return self._affordable_stockpiles()

        game = Mock(instance=EmulatorInstance(0, "Test"))
        game.screenshot.side_effect = capture
        reader = Mock(side_effect=read_stockpiles)
        result = TroopHealer(game, log=self.log, read_stockpiles=reader).heal()

        self.assertTrue(result.healed)
        self.assertEqual(result.status, "healed")
        self.assertEqual(result.costs[Resource.FOOD], 34_800)
        reader.assert_called_once_with(path)
        self.assertEqual(game.click.call_count, 2)
        icon = locate_hospital_healing(self.city)
        first_bounds, first_frame = game.click.call_args_list[0].args
        self.assertEqual(first_bounds, icon.bounds)
        self.assertEqual(first_frame, path)
        confirm_bounds, confirm_frame = game.click.call_args_list[1].args
        self.assertEqual(confirm_frame, path)
        self.assertAlmostEqual(confirm_bounds[0] + confirm_bounds[2] / 2, 958, delta=4)
        self.assertAlmostEqual(confirm_bounds[1] + confirm_bounds[3] / 2, 567, delta=4)
        saved, = self._saved_healing_pngs()
        np.testing.assert_array_equal(cv2.imread(str(saved)), cv2.imread(str(_HEALING_SCREEN)))

    def test_missing_timer_reports_unverified_and_saves_the_post_tap_frame(self):
        game = self._game(_HEALING_SCREEN, *([_CITY] * 10))
        with error_screenshot_run():
            result = TroopHealer(
                game, log=self.log, read_stockpiles=Mock(return_value=self._affordable_stockpiles()),
            ).heal(self.city)
        self.assertFalse(result.healed)
        self.assertEqual(result.status, "unverified")
        self.assertIn("countdown", result.reason)
        self.assertEqual(game.click.call_count, 2)
        dialog, = self._saved_healing_pngs()
        check, = dialog.parent.glob("troop heal unverified - *.png")
        np.testing.assert_array_equal(cv2.imread(str(check)), cv2.imread(str(_CITY)))
        self.assertIn("Could not verify", self.log.call_args.args[0])

    def test_input_error_during_heal_is_unverified(self):
        game = self._game(_HEALING_SCREEN, _CITY)
        game.click.side_effect = [None, OSError("Input connection lost")]
        result = TroopHealer(
            game, log=self.log, read_stockpiles=Mock(return_value=self._affordable_stockpiles()),
        ).heal(self.city)
        self.assertEqual(result.status, "unverified")
        self.assertIn("Input connection lost", result.reason)
        self.assertEqual(game.click.call_count, 2)

    def test_existing_timer_does_not_confirm_a_new_heal(self):
        set_error_png_enabled(False, self.error_flag)
        before = self._city_with_countdown("00:13:41", with_marker=True)
        after = self._city_with_countdown()
        game = Mock()
        game.screenshot.side_effect = iter([_HEALING_SCREEN] + [after] * 10)
        result = TroopHealer(
            game, log=self.log, read_stockpiles=Mock(return_value=self._affordable_stockpiles()),
        ).heal(before)
        self.assertFalse(result.healed)
        self.assertEqual(result.status, "unverified")
        self.assertFalse((self.root / "error").exists())

    def test_new_timer_must_count_down_if_the_projected_duration_is_unreadable(self):
        game = self._game(_HEALING_SCREEN, self._city_with_countdown(), self._city_with_countdown("00:13:39"))
        with patch("rok_automation.automation.troop_healing.read_healing_duration", return_value=None):
            result = TroopHealer(
                game, log=self.log, read_stockpiles=Mock(return_value=self._affordable_stockpiles()),
            ).heal(self.city)
        self.assertTrue(result.healed)
        self.assertEqual(game.screenshot.call_count, 3)

    def test_skips_when_a_resource_is_too_low_and_saves_healing_screen_png(self):
        game = self._game(_HEALING_SCREEN)
        stockpiles = {
            Resource.FOOD: 100_000,
            Resource.WOOD: 31_799,
            Resource.STONE: 100_000,
            Resource.GOLD: 50_000,
        }
        result = TroopHealer(
            game, log=self.log, read_stockpiles=Mock(return_value=stockpiles),
        ).heal(self.city)

        self.assertFalse(result.healed)
        self.assertEqual(result.status, "failed")
        self.assertIn("not enough resources", result.reason)
        self.assertEqual(game.click.call_count, 2)
        close_bounds, close_frame = game.click.call_args_list[1].args
        self.assertEqual(close_frame, _HEALING_SCREEN)
        screen = locate_troop_healing_screen(_HEALING_SCREEN)
        self.assertEqual(close_bounds, screen.close.bounds)
        files = self._saved_healing_pngs()
        self.assertEqual(len(files), 1)
        self.assertTrue(any("Skipping troop healing: not enough resources" in call.args[0]
                            for call in self.log.call_args_list))

    def test_unreadable_stockpiles_do_not_confirm_healing(self):
        game = self._game(_HEALING_SCREEN)
        stockpiles = {
            Resource.FOOD: 100_000,
            Resource.WOOD: None,
            Resource.STONE: 100_000,
            Resource.GOLD: 50_000,
        }
        result = TroopHealer(
            game, log=self.log, read_stockpiles=Mock(return_value=stockpiles),
        ).heal(self.city)

        self.assertFalse(result.healed)
        self.assertIn("could not read stockpiles", result.reason)
        self.assertEqual(game.click.call_count, 2)
        close_bounds, _ = game.click.call_args_list[1].args
        self.assertEqual(close_bounds, locate_troop_healing_screen(_HEALING_SCREEN).close.bounds)


class TestTroopHealingReportingAndFlags(unittest.TestCase):
    def test_auto_heal_flag_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            flag = Path(folder) / "auto_heal.flag"
            self.assertFalse(auto_heal_enabled(flag))
            set_auto_heal(True, flag)
            self.assertTrue(auto_heal_enabled(flag))
            set_auto_heal(False, flag)
            self.assertFalse(auto_heal_enabled(flag))

    def test_failure_lines_and_summary_keep_healing_outcome(self):
        gmail = GmailIdentity(email="farm@example.com")
        failures = [
            CharacterFailure("Healed", gmail, 0, [], needs_healing=True, healing_result="healed"),
            CharacterFailure("Failed", gmail, 1, [], needs_healing=True, healing_result="failed"),
            CharacterFailure("Legacy", gmail, 2, [], needs_healing=True),
            CharacterFailure("Unverified", gmail, 3, [], needs_healing=True, healing_result="unverified"),
            CharacterFailure("Active", gmail, 4, [], needs_healing=True, healing_result="in_progress"),
        ]
        self.assertEqual(list(character_failure_lines(failures)), [
            "[Info] RoK character action results",
            "[Info] 1. Healed - farm@example.com - position 1 - Troop healing started successfully",
            "[Error] 2. Failed - farm@example.com - position 2 - Troop needs healing - Failed to heal",
            "[Error] 3. Legacy - farm@example.com - position 3 - Troop needs healing",
            "[Warning] 4. Unverified - farm@example.com - position 4 - Troop healing start could not be verified",
            "[Info] 5. Active - farm@example.com - position 5 - Troop healing already in progress",
        ])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.json"
            import json
            path.write_text(json.dumps({
                "status": "running",
                "character_failures": [failure.to_dict() for failure in failures],
            }), encoding="utf-8")
            loaded = SessionSummary.load(path)
        self.assertEqual([failure.healing_result for failure in loaded.character_failures],
                         ["healed", "failed", None, "unverified", "in_progress"])

    def test_auto_heal_alone_opens_the_city_task_checkpoint(self):
        controller = FarmingController(
            MagicMock(), detector=MagicMock(), log=Mock(), farm_resources=True,
        )
        with patch("rok_automation.automation.controller.auto_heal_enabled", return_value=True), \
             patch("rok_automation.automation.controller.city_resources_enabled", return_value=False), \
             patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
             patch("rok_automation.automation.controller.event_pumpkin_enabled", return_value=False), \
             patch("rok_automation.automation.controller.alliance_help_enabled", return_value=False), \
             patch("rok_automation.automation.controller.vip_shop_enabled", return_value=False), \
             patch.object(controller, "_run_city_tasks_from_current_screen") as run:
            controller._run_enabled_city_tasks(post_farming=True)
        run.assert_called_once()
        self.assertTrue(run.call_args.kwargs["auto_heal"])

    def test_controller_attempts_healing_and_reports_success_at_end_of_run(self):
        with tempfile.TemporaryDirectory() as folder:
            logs = []
            game = MagicMock()
            detector = MagicMock()
            detector.detect.return_value = ScreenDetection(ScreenState.CITY, 1.0, "city")
            controller = FarmingController(
                game, detector=detector, log=logs.append,
                farm_resources=False, switch_gmail=False, switch_rok_accounts=False,
                session_summary_path=Path(folder) / "summary.json",
            )

            def read_position(traversal, *, observe_only):
                traversal.current_index = 2
                traversal.initial_account_name = "[TAG] Main"

            def trigger_healing(*args, **kwargs):
                kwargs["on_needs_healing"]()
                return True

            with patch("rok_automation.automation.controller.auto_heal_enabled", return_value=True), \
                 patch("rok_automation.automation.controller.event_pumpkin_enabled", return_value=True), \
                 patch("rok_automation.automation.controller.city_resources_enabled", return_value=False), \
                 patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
                 patch("rok_automation.automation.controller.alliance_help_enabled", return_value=False), \
                 patch("rok_automation.automation.controller.vip_shop_enabled", return_value=False), \
                 patch.object(controller, "_should_claim_daily_rewards", return_value=False), \
                 patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
                 patch("rok_automation.automation.controller.run_event_pumpkin", side_effect=trigger_healing), \
                 patch("rok_automation.automation.controller.TroopHealer") as healer, \
                 patch("rok_automation.automation.controller.AccountSwitcher") as characters, \
                 patch("rok_automation.automation.controller.GmailSwitcher") as gmail:
                healer.return_value.heal.return_value = TroopHealResult("healed")
                characters.return_value.switch_to_next.side_effect = read_position
                gmail.return_value.switch_to_next.return_value = GmailSwitchResult(
                    GmailIdentity(email="main@example.com"), False,
                )
                controller.run()

            self.assertEqual(controller.context.healing_result, "healed")
            healer.return_value.heal.assert_called_once_with()
            self.assertEqual(logs[-2:], [
                "[Info] RoK character action results",
                "[Info] 1. Main - main@example.com - position 3 - "
                "Troop healing started successfully",
            ])

    def test_healing_reuses_first_read_after_farming_refreshes_the_cache(self):
        controller = FarmingController(Mock(), detector=Mock(), log=Mock())
        first_amounts = {Resource.FOOD: 100_000}
        updated_amounts = {Resource.FOOD: 20_000}
        with patch("rok_automation.automation.controller.load_color_frame", return_value=object()), \
             patch("rok_automation.automation.controller.read_resource_bar",
                   side_effect=[first_amounts, updated_amounts, updated_amounts]) as reader:
            self.assertEqual(controller._read_stockpiles(Path("first_world.png")), first_amounts)
            controller._stockpile_cache = (time.monotonic() - 31, first_amounts)
            self.assertEqual(controller._read_stockpiles(Path("later_world.png")), updated_amounts)
            self.assertEqual(controller._read_first_stockpiles(Path("first_city.png")), first_amounts)
            self.assertEqual(reader.call_count, 2)

            controller.context = FarmContext()
            controller._invalidate_observations()
            self.assertEqual(controller._read_first_stockpiles(Path("next_character.png")), updated_amounts)
            self.assertEqual(reader.call_count, 3)

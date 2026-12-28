import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from rok_automation.automation.city_tasks import CityZoomResult
from rok_automation.automation.context import FarmContext
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import GmailIdentity, GmailRotation, GmailSwitchResult
from rok_automation.automation.session_summary import SessionSummary
from rok_automation.automation.states import FarmState
from rok_automation.game.flags import alliance_help_enabled, set_alliance_help
from rok_automation.logic.resource_selector import Resource
from rok_automation.vision.screen import ScreenDetection, ScreenState


class TestPostFarmingCityTasks(unittest.TestCase):
    def setUp(self):
        self.prepare_zoom = self.enterContext(
            patch("rok_automation.automation.controller.prepare_city_zoom",
                  return_value=CityZoomResult(True, Path("city.png")))
        )

    def test_failed_zoom_skips_dependent_chores_and_returns_to_farming(self):
        controller = FarmingController(MagicMock(), detector=MagicMock(), log=lambda _: None)
        self.prepare_zoom.return_value = CityZoomResult(False, Path("world.png"))
        with patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
             patch("rok_automation.automation.controller.run_event_pumpkin") as pumpkin, \
             patch("rok_automation.automation.controller.run_alliance_help") as help_action, \
             patch("rok_automation.automation.controller.report_failure") as report, \
             patch.object(controller, "_run_city_tasks") as chores, \
             patch.object(controller, "_read_screen", side_effect=RuntimeError("Offline")) as recovery:
            controller._run_city_tasks_from_current_screen(
                collect_resources=True, forge_material="wood", collect_pumpkin=True, alliance_help=True,
            )
        self.prepare_zoom.assert_called_once()
        pumpkin.assert_not_called()
        chores.assert_not_called()
        help_action.assert_called_once()
        recovery.assert_called_once()
        self.assertEqual([call.args[1] for call in report.call_args_list], ["event pumpkin", "city res", "forge"])

    def test_report_uses_each_characters_gmail_and_starred_position(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            logs = []
            controller = FarmingController(
                MagicMock(), detector=MagicMock(), log=logs.append,
                gmail_state_path=state / "gmail.json", signed_in_accounts_path=state / "accounts.json",
                session_summary_path=state / "summary.json",
            )
            first = GmailIdentity(email="first@example.com")
            second = GmailIdentity(email="second@example.com")
            gmail = MagicMock()
            gmail.switch_to_next.side_effect = [
                GmailSwitchResult(first, False), GmailSwitchResult(second, False), GmailSwitchResult(first, True),
            ]
            gmail._register_current.side_effect = GmailRotation.mark_farmed

            def switch(traversal, *, on_initialized):
                traversal.direction = 1
                traversal.anchored_to_top = True
                if controller._current_gmail_for_progress == second:
                    traversal.initial_account_name = "[TAG] Shared"
                    traversal.current_index, traversal.total_accounts = 0, 1
                    on_initialized(0, 1, 1)
                    return None
                if traversal.current_index is None:
                    traversal.initial_account_name = "[TAG] Đá 6 m ml"
                    traversal.current_index = traversal.skipped_index = 1
                    traversal.total_accounts = 3
                    on_initialized(1, 3, 1)
                    traversal.current_index = 0
                    return "Success"
                traversal.current_index = 2
                return "Third"

            switcher = MagicMock()
            switcher.switch_to_next.side_effect = switch
            with patch("rok_automation.automation.controller.GmailSwitcher", return_value=gmail), \
                 patch("rok_automation.automation.controller.AccountSwitcher", return_value=switcher), \
                 patch.object(controller, "_run_one_account", side_effect=[
                     FarmContext(account_name="current account", failed_actions=["Collect Daily Rewards"]),
                     FarmContext(account_name="Success"),
                     FarmContext(account_name="Third", failed_actions=["Auto Forge Material"]),
                     FarmContext(account_name="Shared", failed_actions=["Collect Daily Rewards", "Collect City Resources"]),
                 ]):
                controller.run()

            self.assertEqual(logs[-4:], [
                "[Error] RoK character action failures:",
                "[Error] 1. Đá 6 m ml - first@example.com - position 2 - Failed to Collect Daily Rewards",
                "[Error] 2. Third - first@example.com - position 3 - Failed to Auto Forge Material",
                "[Error] 3. Shared - second@example.com - position 1 - Failed to Collect Daily Rewards, Collect City Resources",
            ])
            saved = SessionSummary.load(state / "summary.json")
            self.assertEqual([failure.name for failure in saved.character_failures], ["Đá 6 m ml", "Third", "Shared"])

    def test_only_the_unsuccessful_city_task_is_reported(self):
        controller = FarmingController(MagicMock(), detector=MagicMock(), log=lambda _: None)
        with patch("rok_automation.automation.controller.city_resources_enabled", return_value=True), \
             patch("rok_automation.automation.controller.forge_material_to_produce", return_value="leather"), \
             patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
             patch("rok_automation.automation.city_tasks.CityTaskRunner.run") as run:
            run.side_effect = lambda **kwargs: kwargs["on_success"]("Collect City Resources")
            controller._run_enabled_city_tasks()
        self.assertEqual(controller.context.failed_actions, ["Auto Forge Material"])

    def test_current_character_report_reads_name_gmail_and_position_after_daily_reward_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            logs = []
            world = ScreenDetection(state=ScreenState.WORLD_MAP, confidence=1,
                                    evidence="map", armies_out=5,
                                    account_name="Active", preferred_resource=Resource.FOOD)
            detector = MagicMock()
            detector.detect.return_value = world
            controller = FarmingController(
                MagicMock(), detector=detector, log=logs.append, daily_rewards=True,
                switch_gmail=False, switch_rok_accounts=False,
                resource_override=Resource.FOOD,
                session_summary_path=Path(folder) / "summary.json",
            )

            def read_position(traversal, *, observe_only):
                self.assertTrue(observe_only)
                traversal.current_index = 4
                traversal.initial_account_name = "[TAG] Active"

            with patch.object(controller, "_open_world_map_directly", return_value=("frame", world)), \
                 patch.object(controller, "_run_enabled_city_tasks"), \
                 patch("rok_automation.automation.daily_reward.DailyRewardClaimer.claim_all", return_value=False), \
                 patch("rok_automation.automation.controller.AccountSwitcher") as characters, \
                 patch("rok_automation.automation.controller.GmailSwitcher") as gmail:
                characters.return_value.switch_to_next.side_effect = read_position
                gmail.return_value.switch_to_next.return_value = GmailSwitchResult(GmailIdentity(email="active@example.com"), False)
                controller.run()

            self.assertTrue(gmail.return_value.switch_to_next.call_args.kwargs["observe_only"])
            self.assertEqual(logs[-1], "[Error] 1. Active - active@example.com - position 5 - Failed to Collect Daily Rewards")

    def test_city_tasks_follow_dispatch_and_return_to_city(self):
        events = []
        game, detector = MagicMock(), MagicMock()
        world = ScreenDetection(state=ScreenState.WORLD_MAP, confidence=1,
                                evidence="map", armies_out=4,
                                account_name="test", preferred_resource=Resource.FOOD)
        detector.detect.return_value = world
        controller = FarmingController(game, detector=detector, daily_rewards_flag_path=None,
                                       max_armies=1, log=lambda _: None)
        with patch.object(controller, "_open_world_map_directly", return_value=("frame", world)), \
             patch.object(controller, "_farm_one_army", side_effect=lambda *args: events.append("farm") or True), \
             patch("rok_automation.automation.controller.load_recent_farmed_nodes", return_value=[]), \
             patch("rok_automation.automation.controller.city_resources_enabled", return_value=True), \
             patch("rok_automation.automation.controller.event_pumpkin_enabled", return_value=True), \
             patch("rok_automation.automation.controller.forge_material_to_produce", return_value="leather"), \
             patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", side_effect=lambda **kwargs: events.append("city") or True), \
             patch("rok_automation.automation.controller.run_event_pumpkin", side_effect=lambda *args, **kwargs: events.append("pumpkin") or True), \
             patch.object(controller, "_save_session_summary"), \
             patch.object(controller, "_run_city_tasks", side_effect=lambda **kwargs: events.append("chores")):
            controller._run_one_account()
        self.assertEqual(events, ["farm", "city", "pumpkin", "chores"])

    def test_no_city_tasks_if_return_fails(self):
        controller = FarmingController(MagicMock(), detector=MagicMock(), log=lambda _: None)
        with patch("rok_automation.automation.controller.city_resources_enabled", return_value=True), \
             patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
             patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=False), \
             patch.object(controller, "_run_city_tasks") as chores:
            controller._run_enabled_city_tasks()
        chores.assert_not_called()

    def test_exhausted_search_runs_chores_and_advances_to_the_next_character(self):
        events = []
        world = ScreenDetection(ScreenState.WORLD_MAP, 1, "map", armies_out=3,
                                account_name="test", preferred_resource=Resource.FOOD)
        detector = MagicMock()
        detector.detect.return_value = world
        controller = FarmingController(MagicMock(), detector=detector, daily_rewards_flag_path=None,
                                       switch_gmail=False, log=lambda _: None)

        def switch(traversal, **_):
            events.append("switch")
            traversal.current_index, traversal.total_accounts, traversal.direction = 1, 2, 1
            return "Second"

        with patch.object(controller, "_read_screen", return_value=("frame", world)), \
             patch.object(controller, "_check_skip_request"), \
             patch.object(controller, "_save_session_summary"), \
             patch.object(controller, "_farm_one_army", side_effect=lambda *_: events.append("search") or False), \
             patch.object(controller, "_run_enabled_city_tasks", side_effect=lambda **_: events.append("chores")), \
             patch("rok_automation.automation.controller.load_recent_farmed_nodes", return_value={}), \
             patch("rok_automation.automation.controller.alliance_resource_enabled", return_value=False), \
             patch("rok_automation.automation.controller.AccountSwitcher") as switcher:
            switcher.return_value.switch_to_next.side_effect = switch
            context, characters, dispatched = controller._farm_linked_characters()

        self.assertEqual(events, ["search", "chores", "switch", "search", "chores"])
        self.assertEqual((characters, dispatched), (2, 0))
        self.assertIsNone(context.last_error)
        self.assertIs(context.current_state, FarmState.COMPLETE)

    def test_alliance_help_runs_at_each_post_farming_exit(self):
        for armies, dispatch_result in ((5, None), (4, True), (4, False)):
            with self.subTest(armies=armies, dispatch_result=dispatch_result):
                world = ScreenDetection(ScreenState.WORLD_MAP, 1, "map", armies_out=armies,
                                        account_name="test", preferred_resource=Resource.FOOD)
                detector = MagicMock()
                detector.detect.return_value = world
                controller = FarmingController(MagicMock(), detector=detector, max_armies=1,
                                               daily_rewards_flag_path=None, log=lambda _: None)
                with patch.object(controller, "_open_world_map_directly", return_value=("frame", world)), \
                     patch.object(controller, "_farm_one_army", return_value=dispatch_result) as dispatch, \
                     patch.object(controller, "_save_session_summary"), \
                     patch("rok_automation.automation.controller.load_recent_farmed_nodes", return_value=[]), \
                     patch("rok_automation.automation.controller.alliance_resource_enabled", return_value=False), \
                     patch("rok_automation.automation.controller.alliance_help_enabled", return_value=True), \
                     patch("rok_automation.automation.controller.city_resources_enabled", return_value=False), \
                     patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
                     patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True) as city, \
                     patch("rok_automation.automation.controller.run_alliance_help") as help_action, \
                     patch.object(controller, "_run_city_tasks") as chores:
                    controller._run_one_account()
                self.assertEqual(dispatch.call_count, int(dispatch_result is not None))
                city.assert_called_once()
                help_action.assert_called_once()
                chores.assert_not_called()

    def test_alliance_help_reloads_the_flag_and_requires_a_farming_checkpoint(self):
        controller = FarmingController(MagicMock(), detector=MagicMock(), log=lambda _: None)
        with tempfile.TemporaryDirectory() as folder:
            flag = Path(folder) / "instances" / "1" / "alliance_help.flag"
            with patch("rok_automation.automation.controller.alliance_help_enabled", side_effect=lambda: alliance_help_enabled(flag)), \
                 patch("rok_automation.automation.controller.city_resources_enabled", return_value=False), \
                 patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
                 patch.object(controller, "_run_city_tasks_from_current_screen") as city:
                controller._run_enabled_city_tasks(post_farming=True)
                city.assert_not_called()
                set_alliance_help(True, flag)
                controller._run_enabled_city_tasks()
                city.assert_not_called()
                controller._run_enabled_city_tasks(post_farming=True)
                self.assertTrue(city.call_args.kwargs["alliance_help"])
                set_alliance_help(False, flag)
                controller._run_enabled_city_tasks(post_farming=True)
                self.assertEqual(city.call_count, 1)

    def test_alliance_help_miss_or_error_runs_before_chores_and_stays_out_of_report(self):
        for error in (None, OSError("capture unavailable")):
            with self.subTest(error=error):
                events = []
                controller = FarmingController(MagicMock(), detector=MagicMock(), log=lambda _: None)

                def help_action(*args, **kwargs):
                    events.append("help")
                    if error is not None:
                        raise error
                    return False

                def collect_and_forge(*, on_success, **kwargs):
                    events.append("chores")
                    on_success("Collect City Resources")
                    on_success("Auto Forge Material")

                with patch("rok_automation.automation.controller.alliance_help_enabled", return_value=True), \
                     patch("rok_automation.automation.controller.city_resources_enabled", return_value=True), \
                     patch("rok_automation.automation.controller.forge_material_to_produce", return_value="wood"), \
                     patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", side_effect=lambda **kwargs: events.append("city") or True), \
                     patch("rok_automation.automation.controller.run_alliance_help", side_effect=help_action), \
                     patch.object(controller, "_run_city_tasks", side_effect=collect_and_forge):
                    controller._run_enabled_city_tasks(post_farming=True)
                self.assertEqual(events, ["city", "help", "chores"])
                self.assertEqual(controller.context.failed_actions, [])

    def test_failed_city_return_skips_alliance_help(self):
        controller = FarmingController(MagicMock(), detector=MagicMock(), log=lambda _: None)
        with patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=False), \
             patch("rok_automation.automation.controller.run_alliance_help") as help_action:
            controller._run_city_tasks_from_current_screen(collect_resources=False, forge_material=None, alliance_help=True)
        help_action.assert_not_called()

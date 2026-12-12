import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rok_automation.__main__ import main
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import GmailIdentity, GmailRotation, GmailSwitchResult


class OptionalAccountTasksTests(unittest.TestCase):
    def test_cli_routes_optional_actions_to_the_selected_account_scope(self):
        game = Mock()
        with patch.object(sys, "argv", ["rok", "--account-tasks-only", "--no-switch-gmail"]), \
             patch("rok_automation.__main__._build_game", return_value=game), \
             patch("rok_automation.__main__.clear_paused"), \
             patch("rok_automation.__main__.FarmingController") as controller:
            controller.return_value.run.return_value.last_error = None
            self.assertEqual(main(), 0)
        self.assertFalse(controller.call_args.kwargs["farm_resources"])
        self.assertFalse(controller.call_args.kwargs["alliance_resource"])
        self.assertFalse(controller.call_args.kwargs["switch_gmail"])
        self.assertTrue(controller.call_args.kwargs["switch_rok_accounts"])
        controller.return_value.run.assert_called_once_with()

    def test_chores_run_for_each_gmail_without_marches_or_farming_progress_changes(self):
        first = GmailIdentity(email="first@example.com")
        second = GmailIdentity(email="second@example.com")
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "gmail.json"
            summary = Path(folder) / "summary.json"
            GmailRotation.load(state).mark_farmed(first)
            summary.write_text('{"status": "running", "targets": [{"resource": "Food", "level": 6}]}')
            saved_progress = state.read_bytes()
            saved_summary = summary.read_bytes()
            controller = FarmingController(
                Mock(), detector=Mock(), log=Mock(), daily_rewards=True, farm_resources=False,
                switch_rok_accounts=False, gmail_state_path=state, signed_in_accounts_path=None,
                session_summary_path=summary,
            )
            visited = iter((first, second))

            def switch(rotation, *, observe_only=False, visit_only=False, **_):
                if observe_only:
                    return GmailSwitchResult(first, False)
                self.assertTrue(visit_only)
                self.assertIsNone(rotation.path)
                rotation.mark_farmed(next(visited))
                if len(rotation.farmed) == 1:
                    return GmailSwitchResult(second, False)
                return GmailSwitchResult(first, True)

            with patch("rok_automation.automation.controller.GmailSwitcher") as gmail, \
                 patch("rok_automation.automation.controller.AccountSwitcher") as characters, \
                 patch("rok_automation.automation.daily_reward.DailyRewardClaimer") as rewards, \
                 patch("rok_automation.automation.controller.city_resources_enabled", return_value=True), \
                 patch("rok_automation.automation.controller.forge_material_to_produce", return_value="iron"), \
                 patch("rok_automation.automation.controller.vip_shop_enabled", return_value=True), \
                 patch("rok_automation.automation.controller.alliance_resource_enabled") as alliance_flag, \
                 patch.object(controller, "_check_skip_request"), \
                 patch.object(controller, "_run_city_tasks_from_current_screen") as city, \
                 patch.object(controller, "_open_world_map_directly") as world, \
                 patch.object(controller, "_farm_one_army") as march:
                gmail.return_value.switch_to_next.side_effect = switch
                characters.return_value.select_first_starred.return_value = "First"
                rewards.return_value.claim_all.return_value = True
                result = controller.run()

            self.assertIsNone(result.last_error)
            self.assertEqual(result.armies_dispatched, 0)
            self.assertEqual(characters.return_value.select_first_starred.call_count, 2)
            self.assertEqual(rewards.return_value.claim_all.call_count, 2)
            self.assertEqual(city.call_count, 2)
            for call in city.call_args_list:
                self.assertTrue(call.kwargs["collect_resources"])
                self.assertTrue(call.kwargs["buy_vip"])
                self.assertEqual(call.kwargs["forge_material"], "iron")
            alliance_flag.assert_not_called()
            world.assert_not_called()
            march.assert_not_called()
            self.assertEqual(state.read_bytes(), saved_progress)
            self.assertEqual(summary.read_bytes(), saved_summary)

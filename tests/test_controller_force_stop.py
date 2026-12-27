"""Unit tests for force stop and resource summary handling in FarmingController."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from rok_automation.automation.controller import FarmingController
from rok_automation.automation.session_summary import CharacterFailure, SessionSummary, close_interrupted_run
from rok_automation.automation.states import FarmState
from rok_automation.logic.resource_selector import Resource, SearchTarget


class TestControllerForceStop(unittest.TestCase):
    """Test suite for force stop resource tracking and summaries."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.summary_path = Path(self.tmp_dir.name) / "state" / "session_summary.json"
        self.mock_game = MagicMock()
        self.mock_detector = MagicMock()
        self.controller = FarmingController(
            self.mock_game,
            detector=self.mock_detector,
            switch_gmail=False,
            gmail_state_path=Path(self.tmp_dir.name) / "gmail_rotation.json",
            signed_in_accounts_path=Path(self.tmp_dir.name) / "signed_in_gmail_accounts.json",
            session_summary_path=self.summary_path,
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_save_session_summary_creates_valid_json(self) -> None:
        """Verify _save_session_summary persists accurate target and yield data."""
        self.controller.session_targets = [
            SearchTarget(resource=Resource.FOOD, level=6),
            SearchTarget(resource=Resource.WOOD, level=7),
        ]
        self.controller._save_session_summary(status="running")

        self.assertTrue(self.summary_path.is_file())
        data = json.loads(self.summary_path.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "running")
        self.assertEqual(data["armies_dispatched"], 2)
        self.assertEqual(data["totals"]["Food"], 1_260_000)
        self.assertEqual(data["totals"]["Wood"], 1_417_500)
        self.assertEqual(data["grand_total"], 2_677_500)

    def test_log_resource_summary_stopped_early_header(self) -> None:
        """Verify _log_resource_summary with stopped_early uses force-stop banner."""
        logged_lines: list[str] = []
        self.controller.log = logged_lines.append
        self.controller.session_targets = [
            SearchTarget(resource=Resource.GOLD, level=8),
        ]

        self.controller._log_resource_summary(
            total_characters=1,
            gmail_accounts=1,
            stopped_early=True,
        )

        full_log = "\n".join(logged_lines)
        separator = "[Farm] " + "=" * 62
        self.assertEqual(logged_lines[0], separator)
        self.assertEqual(logged_lines[-1], separator)
        self.assertIn("TOTAL RESOURCES FARMED BEFORE FORCE STOP", full_log)
        self.assertIn("Gold (Vàng)", full_log)
        self.assertIn("GRAND TOTAL", full_log)
        self.assertIn("Force stopped by user after 1 RoK character(s)", full_log)

    def test_run_catches_keyboard_interrupt(self) -> None:
        """Verify run() catches KeyboardInterrupt, saves state, and outputs summary."""
        logged_lines: list[str] = []
        self.controller.log = logged_lines.append

        def dispatch_then_interrupt():
            self.controller.session_targets.append(SearchTarget(Resource.STONE, 6))
            raise KeyboardInterrupt

        with patch("rok_automation.automation.controller.GmailSwitcher"), patch.object(
            self.controller,
            "_farm_linked_characters",
            side_effect=dispatch_then_interrupt,
        ):
            context = self.controller.run()

        self.assertEqual(context.last_error, "Force stopped by user")
        self.assertEqual(context.armies_dispatched, 1)
        self.assertEqual(len(context.dispatched_targets), 1)

        # Check session file was saved with stopped status
        data = json.loads(self.summary_path.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "stopped_by_user")
        self.assertEqual(data["grand_total"], 945_000)

        # Check summary was logged
        full_log = "\n".join(logged_lines)
        self.assertIn("TOTAL RESOURCES FARMED BEFORE FORCE STOP", full_log)

    def test_new_worker_reports_marches_and_failures_saved_before_stop(self) -> None:
        def check_interim_save(_delay):
            saved = SessionSummary.load(self.summary_path)
            self.assertEqual(saved.targets, [SearchTarget(Resource.FOOD, 6)])
            self.assertEqual(saved.character_failures[0].actions, ["Collect Daily Rewards"])
            # The checkpoint must already exist while the character is still running.
            raise SystemExit

        first = self.controller
        first.switch_rok_accounts = False
        food = SearchTarget(Resource.FOOD, 6)
        self.summary_path.parent.mkdir()
        self.summary_path.write_text(json.dumps({
            "status": "running",
            "completed_target_count": 1,
            "targets": [
                {"resource": "Stone", "level": 6},
                {"resource": "Food", "level": 6},
            ],
        }), encoding="utf-8")
        self.mock_game.wait.side_effect = check_interim_save
        with patch.object(first, "_should_claim_daily_rewards", return_value=True), patch(
            "rok_automation.automation.daily_reward.DailyRewardClaimer.claim_all", return_value=False,
        ), self.assertRaises(SystemExit):
            first.run()

        lines = []
        next_worker = FarmingController(
            self.mock_game, detector=self.mock_detector, log=lines.append,
            switch_gmail=False, switch_rok_accounts=False,
            session_summary_path=self.summary_path,
        )
        gold = SearchTarget(Resource.GOLD, 8)

        def dispatch_on_resume():
            self.assertEqual(next_worker.session_targets, [food])
            running = SessionSummary.load(self.summary_path)
            self.assertEqual(running.dashboard_current_targets, [])
            self.assertEqual(running.dashboard_last_targets, [])
            next_worker.session_targets.append(gold)
            return next_worker.context, 1, 1

        with patch.object(next_worker, "_farm_linked_characters", side_effect=dispatch_on_resume):
            result = next_worker.run()

        saved = SessionSummary.load(self.summary_path)
        self.assertEqual(saved.targets, [food, gold])
        self.assertEqual(saved.dashboard_current_targets, [])
        self.assertEqual(saved.dashboard_last_targets, [gold])
        self.assertEqual(result.dispatched_targets, [gold])
        self.assertTrue(any("1,785,000" in line and "across 2 armies" in line for line in lines))
        self.assertTrue(any("Failed to Collect Daily Rewards" in line for line in lines))
        self.assertEqual(saved.character_failures[0].actions, ["Collect Daily Rewards"])

    def test_force_stopped_run_moves_only_new_dispatches_to_last_run(self) -> None:
        food = SearchTarget(Resource.FOOD, 6)
        gold = SearchTarget(Resource.GOLD, 8)
        self.controller.session_targets = [food, gold]
        self.controller._report_run_id = "run-in-progress"
        self.controller._report_run_start = 1
        self.controller._previous_run_targets = [food]
        self.controller._save_session_summary(status="running")

        close_interrupted_run(self.summary_path, "different-run")
        active = SessionSummary.load(self.summary_path)
        self.assertEqual(active.dashboard_current_targets, [gold])
        self.assertEqual(active.dashboard_last_targets, [food])

        close_interrupted_run(self.summary_path, "run-in-progress")
        ended = SessionSummary.load(self.summary_path)
        self.assertEqual(ended.dashboard_current_targets, [])
        self.assertEqual(ended.dashboard_last_targets, [gold])
        self.assertEqual(ended.current_run_targets, [food, gold])

    def test_run_reports_confirmed_override_marches_when_account_switch_raises(self) -> None:
        gold = SearchTarget(Resource.GOLD, 8)
        lines: list[str] = []
        self.controller.log = lines.append
        self.controller.resource_override = Resource.GOLD

        def dispatch_then_fail_switch():
            self.controller.session_targets.append(gold)
            raise RuntimeError("Could not determine the starred account count")

        with patch("rok_automation.automation.controller.GmailSwitcher"), patch.object(
            self.controller, "_farm_linked_characters", side_effect=dispatch_then_fail_switch,
        ):
            with self.assertRaisesRegex(RuntimeError, "starred account count"):
                self.controller.run()
        data = json.loads(self.summary_path.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["grand_total"], 525_000)
        self.assertTrue(any("GRAND TOTAL" in line and "525,000" in line for line in lines))
        self.assertTrue(any("Run interrupted" in line for line in lines))

    def test_completed_run_explains_zero_when_no_new_marches_were_confirmed(self) -> None:
        lines: list[str] = []
        self.controller.log = lines.append
        self.controller.switch_rok_accounts = False
        with patch.object(
            self.controller, "_farm_linked_characters", return_value=(self.controller.context, 1, 0),
        ):
            self.controller.run()
        self.assertTrue(any("GRAND TOTAL" in line and "across 0 armies" in line for line in lines))
        self.assertTrue(any("No new gathering marches were confirmed" in line for line in lines))

    def test_force_stop_counts_only_marches_since_the_last_completed_run(self) -> None:
        food = SearchTarget(Resource.FOOD, 6)
        gold = SearchTarget(Resource.GOLD, 8)
        previous_targets = [food] * 728
        self.controller.session_targets = previous_targets
        self.controller._save_session_summary(status="complete")
        prior_report = SessionSummary.load(self.summary_path)
        self.assertEqual(prior_report.targets, previous_targets)
        self.assertEqual(prior_report.current_run_targets, [])
        lines: list[str] = []
        self.controller.log = lines.append

        def dispatch_then_interrupt():
            self.controller.session_targets.append(gold)
            raise KeyboardInterrupt

        with patch("rok_automation.automation.controller.GmailSwitcher"), patch.object(
            self.controller, "_farm_linked_characters", side_effect=dispatch_then_interrupt,
        ):
            context = self.controller.run()

        saved = SessionSummary.load(self.summary_path)
        self.assertEqual(saved.targets, [gold])
        self.assertEqual(saved.current_run_targets, [gold])
        self.assertEqual(context.armies_dispatched, 1)
        self.assertEqual(context.dispatched_targets, [gold])
        report = json.loads(self.summary_path.read_text(encoding="utf-8"))
        self.assertEqual(report["armies_dispatched"], 1)
        self.assertEqual(report["grand_total"], 525_000)
        self.assertTrue(any("525,000" in line and "across 1 armies" in line
                            for line in lines if "GRAND TOTAL" in line))

    def test_new_run_with_forge_off_does_not_repeat_a_completed_runs_failure(self) -> None:
        self.controller._character_failures = [
            CharacterFailure("Farm", None, 4, ["Auto Forge Material"]),
        ]
        self.controller._save_session_summary(status="complete")
        lines = []
        self.controller.log = lines.append
        self.controller.switch_rok_accounts = False

        def farm_with_forge_off():
            self.controller._run_enabled_city_tasks()
            return self.controller.context, 1, 0

        with patch.object(self.controller, "_farm_linked_characters", side_effect=farm_with_forge_off), \
             patch("rok_automation.automation.controller.city_resources_enabled", return_value=False), \
             patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
             patch.object(self.controller, "_run_city_tasks_from_current_screen") as city_tasks:
            self.controller.run()

        city_tasks.assert_not_called()
        self.assertFalse(any("RoK character action failures" in line for line in lines))
        self.assertEqual(SessionSummary.load(self.summary_path).character_failures, [])


if __name__ == "__main__":
    unittest.main()

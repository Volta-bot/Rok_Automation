import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import cv2
import numpy as np

from rok_automation.automation.city_tasks import CityTaskRunner, run_event_pumpkin
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import GmailIdentity, GmailSwitchResult
from rok_automation.automation.session_summary import (
    CharacterFailure,
    SessionSummary,
    character_failure_lines,
)
from rok_automation.vision.hospital_healing import locate_hospital_healing
from rok_automation.vision.screen import ScreenDetection, ScreenDetector, ScreenState


_FIXTURES = Path(__file__).parent / "fixtures"
_HEAL_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "city" / "hospital_heal_icon.png"


class TestHospitalHealingDetection(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.bg = cv2.imread(str(_FIXTURES / "forge_zoomed_out.png"))
        self.template = cv2.imread(str(_HEAL_TEMPLATE))

    def _save(self, name: str, image: np.ndarray) -> Path:
        path = self.root / name
        self.assertTrue(cv2.imwrite(str(path), image))
        return path

    def test_real_city_fixtures_have_no_false_positives(self):
        for name in (
            "event_pumpkin_city.png",
            "forge_zoomed_out.png",
            "forge_bone_zoomed_out.png",
            "forge_bone_stacked.png",
        ):
            with self.subTest(fixture=name):
                self.assertIsNone(locate_hospital_healing(_FIXTURES / name))

    def test_detects_healing_bubble_across_scales_and_night_brightness(self):
        for scale in (0.5, 0.7, 1.0, 1.25, 1.45):
            with self.subTest(scale=scale):
                frame = self.bg.copy()
                width = round(self.template.shape[1] * scale)
                height = round(self.template.shape[0] * scale)
                resized = cv2.resize(
                    self.template, (width, height),
                    interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR,
                )
                frame[300:300 + height, 500:500 + width] = resized
                hit = locate_hospital_healing(self._save(f"scale_{scale}.png", frame))
                self.assertIsNotNone(hit)
                self.assertGreaterEqual(hit.confidence, 0.86)
                self.assertLessEqual(abs(hit.bounds[0] - 500), 2)
                self.assertLessEqual(abs(hit.bounds[1] - 300), 2)

        night = (self.bg.astype(np.float32) * 0.65).clip(0, 255).astype(np.uint8)
        night_icon = (self.template.astype(np.float32) * 0.65).clip(0, 255).astype(np.uint8)
        h, w = night_icon.shape[:2]
        night[320:320 + h, 520:520 + w] = night_icon
        self.assertIsNotNone(locate_hospital_healing(self._save("night.png", night)))

    def test_rejects_red_dot_exclamation_and_green_cross(self):
        frame = np.full((720, 1280, 3), 240, dtype=np.uint8)
        cv2.circle(frame, (500, 300), 10, (0, 0, 255), -1)
        cv2.rectangle(frame, (607, 288), (613, 304), (0, 0, 255), -1)
        cv2.circle(frame, (610, 310), 3, (0, 0, 255), -1)
        cv2.rectangle(frame, (707, 290), (713, 310), (0, 200, 0), -1)
        cv2.rectangle(frame, (700, 297), (720, 303), (0, 200, 0), -1)
        self.assertIsNone(locate_hospital_healing(self._save("distractors.png", frame)))

    def test_ignores_icon_inside_chat_region(self):
        frame = self.bg.copy()
        h, w = self.template.shape[:2]
        frame[610:610 + h, 200:200 + w] = self.template
        self.assertIsNone(locate_hospital_healing(self._save("chat.png", frame)))


class TestHospitalHealingReporting(unittest.TestCase):
    def test_failure_lines_and_summary_round_trip(self):
        gmail = GmailIdentity(email="farm@example.com")
        failures = [
            CharacterFailure("HealOnly", gmail, 1, [], needs_healing=True),
            CharacterFailure("Both", gmail, 2, ["Auto Forge Material"], restart_count=1, needs_healing=True),
        ]
        self.assertEqual(list(character_failure_lines(failures)), [
            "[Error] RoK character action failures and restarts:",
            "[Error] 1. HealOnly - farm@example.com - position 2 - Troop needs healing",
            "[Error] 2. Both - farm@example.com - position 3 - Failed to Auto Forge Material - "
            "Game restart required 1 time after an unrecognized screen - Troop needs healing",
        ])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.json"
            path.write_text(json.dumps({
                "status": "running",
                "character_failures": [
                    f.to_dict() for f in failures
                ] + [{"name": "Legacy", "actions": ["Collect City Resources"]}],
            }), encoding="utf-8")
            loaded = SessionSummary.load(path)
            self.assertEqual([f.needs_healing for f in loaded.character_failures], [True, True, False])

    def test_city_tasks_and_pumpkin_trigger_callback(self):
        with tempfile.TemporaryDirectory() as folder:
            shot = Path(folder) / "city_heal.png"
            frame = cv2.imread(str(_FIXTURES / "event_pumpkin_city.png"))
            icon = cv2.imread(str(_HEAL_TEMPLATE))
            h, w = icon.shape[:2]
            frame[300:300 + h, 600:600 + w] = icon
            self.assertTrue(cv2.imwrite(str(shot), frame))

            game = Mock()
            game.screenshot.return_value = shot
            called = []
            self.assertTrue(run_event_pumpkin(
                game, ScreenDetector(), log=Mock(), on_needs_healing=lambda: called.append("pumpkin"),
            ))
            self.assertEqual(called, ["pumpkin"])

            runner = CityTaskRunner(game, ScreenDetector(), log=Mock())
            with patch.object(runner, "_is_still_in_city", return_value=True), \
                 patch.object(runner, "_collect_visible_resources", return_value=True):
                runner.run(
                    collect_resources=True, forge_material=None, zoom_out=False,
                    on_needs_healing=lambda: called.append("city"),
                )
            self.assertEqual(called, ["pumpkin", "city"])

    def test_single_account_reports_needs_healing_at_end_of_run(self):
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

            with patch("rok_automation.automation.controller.event_pumpkin_enabled", return_value=True), \
                 patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
                 patch("rok_automation.automation.controller.run_event_pumpkin", side_effect=trigger_healing), \
                 patch("rok_automation.automation.controller.AccountSwitcher") as characters, \
                 patch("rok_automation.automation.controller.GmailSwitcher") as gmail:
                characters.return_value.switch_to_next.side_effect = read_position
                gmail.return_value.switch_to_next.return_value = GmailSwitchResult(
                    GmailIdentity(email="main@example.com"), False,
                )
                controller.run()

            self.assertEqual(logs[-2:], [
                "[Error] RoK character action failures:",
                "[Error] 1. Main - main@example.com - position 3 - Troop needs healing",
            ])

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from rok_automation.automation.controller import FarmingController
from rok_automation.automation.farming_history import FARMING_HISTORY_ENV, FarmingPeriod, read_farming_history
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.emulators.mumu import mumu
from rok_automation.logic.resource_selector import Resource, SearchTarget
from rok_automation.vision.screen import ScreenDetection, ScreenState


class TestDispatchCoordinates(unittest.TestCase):
    def test_dispatch_logs_read_coordinates_or_explicitly_reports_failure(self):
        for coordinates, expected in (((1082, 194), "X:1082 Y:194"),
                                      (None, "unreadable; duplicate check unavailable")):
            with self.subTest(coordinates=coordinates):
                logs = []
                game = MagicMock()
                game.timing.scaled.return_value = 20
                game.emulator = mumu
                game.instance = EmulatorInstance(3, "Farm")
                history = Path(self.enterContext(tempfile.TemporaryDirectory())) / "history.sqlite3"
                controller = FarmingController(game, detector=MagicMock(), log=logs.append)
                troop = ScreenDetection(ScreenState.TROOP_COMPOSITION, 0.95, "march", (1, 2, 3, 4))
                world = ScreenDetection(ScreenState.WORLD_MAP, 0.95, "world")
                with patch.object(controller.detector, "detect", return_value=troop), \
                     patch.object(controller, "_wait_for_dispatch_change", return_value=(Path("map.png"), world)), \
                     patch.object(controller, "_save_session_summary"), \
                     patch.dict("os.environ", {FARMING_HISTORY_ENV: str(history)}):
                    self.assertTrue(controller._dispatch_army(SearchTarget(Resource.GOLD, 7), 3,
                                                              coordinates=coordinates))
                dispatch = next(line for line in logs if "dispatched to" in line)
                self.assertTrue(dispatch.startswith("[Troops] Army 3/5 dispatched to Gold Lv7"))
                self.assertIn("node coordinates: " + expected, dispatch)
                totals = read_farming_history(history, FarmingPeriod.ALL, emulator="mumu", instance_index=3)
                self.assertEqual(totals.resources, {Resource.GOLD: 472_500})
                self.assertEqual(totals.marches, 1)

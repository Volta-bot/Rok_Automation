import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

from rok_automation.automation.controller import FarmingController
from rok_automation.automation.states import FarmState
from rok_automation.game.interface import TimingConfig
from rok_automation.logic.resource_selector import Resource, SearchTarget
from rok_automation.vision.screen import ScreenDetection, ScreenDetector, ScreenState


class MarchQueueRecognitionTests(unittest.TestCase):
    def test_full_queue_header_has_priority_over_world_map(self):
        fixture = Path(__file__).parent / 'fixtures/full_march_queue.png'
        detector = ScreenDetector()
        with patch.object(detector, '_match_screen_button', return_value=ScreenDetection(
            ScreenState.WORLD_MAP, .99, 'map behind the troop picker',
        )):
            full = detector.detect(fixture, read_account=False)
            self.assertIs(full.state, ScreenState.MARCH_QUEUE_FULL)
            self.assertEqual(full.armies_out, 5)
            with patch('rok_automation.vision.screen.read_march_queue_count', return_value=2):
                self.assertIsNot(detector.detect(fixture, read_account=False).state, ScreenState.MARCH_QUEUE_FULL)

    def test_unreadable_visible_march_list_is_distinct_from_no_march_list(self):
        detector = ScreenDetector()
        world = ScreenDetection(ScreenState.WORLD_MAP, .99, 'map')
        templates = Path(__file__).resolve().parents[1] / 'templates/gathering'
        for marker in ('march_list_blue.png', 'march_list_gold.png', None):
            with self.subTest(marker=marker):
                frame = np.zeros((720, 1280), np.uint8)
                if marker:
                    toggle = cv2.imread(str(templates / marker), cv2.IMREAD_GRAYSCALE)
                    frame[136:160, 1169:1192] = toggle
                with patch.object(detector, '_classify_screen', return_value=world), \
                     patch('rok_automation.vision.screen.load_gray_frame', return_value=frame), \
                     patch('rok_automation.vision.screen.load_color_frame', return_value=frame), \
                     patch('rok_automation.vision.screen.read_army_count', return_value=None):
                    result = detector.detect('frame', read_account=False, read_armies=True)
                self.assertEqual(result.armies_out, None if marker else 0)


class FullMarchQueueWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.game = MagicMock(timing=TimingConfig())
        self.detector = MagicMock()
        self.controller = FarmingController(
            self.game, detector=self.detector, daily_rewards_flag_path=None, log=lambda _: None,
        )
        self.target = SearchTarget(Resource.GOLD, 7)
        self.world = ScreenDetection(
            ScreenState.WORLD_MAP, .99, 'map', account_name='Vàng', preferred_resource=Resource.GOLD, armies_out=0,
        )
        self.full = ScreenDetection(ScreenState.MARCH_QUEUE_FULL, .99, 'Hàng đợi 5/5', armies_out=5)

    def test_rechecks_zero_after_opening_map_and_skips_alliance_if_one_slot_is_used(self):
        self.controller.alliance_resource = True
        one = ScreenDetection(
            ScreenState.WORLD_MAP, .99, 'map', armies_out=1,
        )
        self.detector.detect.side_effect = [self.world, one]
        with patch.object(self.controller, '_open_world_map_directly', return_value=('map.png', self.world)), \
             patch.object(self.controller, '_farm_one_army', return_value=True) as farm, \
             patch.object(self.controller, '_run_enabled_city_tasks'), \
             patch('rok_automation.automation.controller.load_recent_farmed_nodes', return_value=[]), \
             patch('rok_automation.automation.alliance_resource.AllianceResourceFarmer') as alliance:
            context = self.controller._farm_account()
        self.assertEqual(context.starting_armies_out, 1)
        self.assertEqual(context.account_name, 'Vàng')
        self.assertIs(context.preferred_resource, Resource.GOLD)
        self.assertFalse(self.detector.detect.call_args_list[1].kwargs['read_account'])
        alliance.assert_not_called()
        self.assertEqual([call.args[0] for call in farm.call_args_list], [2, 3, 4, 5])

    def test_full_queue_after_gather_closes_and_finishes_the_account(self):
        gather = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, 'gather', (1, 2, 3, 4))
        self.game.screenshot.return_value = Path('target.png')
        self.detector.detect.side_effect = [self.world, self.world, gather]
        with patch.object(self.controller, '_open_world_map_directly', return_value=('map.png', self.world)), \
             patch.object(self.controller, '_farm_one_army', side_effect=lambda slot, *_: (
                 self.controller._dispatch_army(self.target, slot)
             )) as farm, \
             patch.object(self.controller, '_wait_for_dispatch_change', return_value=(Path('pool.png'), self.full)), \
             patch.object(self.controller, '_read_screen', return_value=(Path('map.png'), self.world)), \
             patch.object(self.controller, '_run_enabled_city_tasks') as chores, \
             patch('rok_automation.automation.controller.alliance_resource_enabled', return_value=False), \
             patch('rok_automation.automation.controller.load_recent_farmed_nodes', return_value=[]):
            context = self.controller._farm_account()
        self.assertIs(context.current_state, FarmState.COMPLETE)
        self.assertIsNone(context.last_error)
        self.assertEqual(context.armies_dispatched, 0)
        self.game.click.assert_called_once_with(gather.bounds, Path('target.png'))
        self.game.tap.assert_called_once_with(384, 252)
        farm.assert_called_once()
        chores.assert_called_once()

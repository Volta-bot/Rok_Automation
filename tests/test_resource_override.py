import io
import random
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch

from rok_automation.__main__ import main
from rok_automation.automation.controller import FarmingController, FarmingError
from rok_automation.game.interface import TimingConfig
from rok_automation.logic.resource_selector import RESOURCE_LEVELS, Resource, SearchTarget, search_plan
from rok_automation.vision.screen import ScreenDetection, ScreenState


class ResourceOverrideCLITests(unittest.TestCase):
    def test_farming_worker_receives_the_selected_resource(self):
        game = Mock()
        with patch.object(sys, "argv", ["rok", "--farm", "--resource-override", "food"]), \
             patch("rok_automation.__main__._build_game", return_value=game), \
             patch("rok_automation.__main__.FarmingController") as controller:
            controller.return_value.run.return_value.last_error = None
            self.assertEqual(main(), 0)

        self.assertIs(controller.call_args.kwargs["resource_override"], Resource.FOOD)

    def test_invalid_override_is_rejected_before_connecting(self):
        for arguments in (["--farm", "--resource-override", "gems"], ["--resource-override", "wood"]):
            with self.subTest(arguments=arguments), patch.object(sys, "argv", ["rok", *arguments]), \
                 patch("rok_automation.__main__._build_game") as build_game, redirect_stderr(io.StringIO()), \
                 self.assertRaises(SystemExit) as exit_status:
                main()
            self.assertEqual(exit_status.exception.code, 2)
            build_game.assert_not_called()


class ResourceOverrideFarmingTests(unittest.TestCase):
    def setUp(self):
        self.game = Mock(timing=TimingConfig())
        self.shot = Path("world.png")
        self.game.screenshot.return_value = self.shot
        self.detector = Mock()
        self.controller = FarmingController(
            self.game, detector=self.detector, log=Mock(), daily_rewards_flag_path=None,
            resource_override=Resource.WOOD, alliance_resource=True,
        )

    def test_world_map_and_retry_read_marches_without_account_or_stockpiles(self):
        world = ScreenDetection(ScreenState.WORLD_MAP, .99, "map", armies_out=0)
        self.detector.detect.return_value = world
        with patch.object(self.controller, "_open_world_map_directly", return_value=(self.shot, world)), \
             patch.object(self.controller, "_check_skip_request"), \
             patch.object(self.controller, "_farm_one_army", return_value=False) as farm, \
             patch.object(self.controller, "_run_enabled_city_tasks"), \
             patch.object(self.controller, "_read_stockpiles") as read_stockpiles, \
             patch("rok_automation.automation.alliance_resource.AllianceResourceFarmer") as alliance, \
             patch("rok_automation.automation.controller.load_recent_farmed_nodes") as load_nodes, \
             patch("rok_automation.automation.controller.remember_farmed_node") as save_node:
            alliance.return_value.run.return_value = 0
            alliance.return_value.march_attempted = False
            context = self.controller._farm_account()
            self.controller._remember_farmed_node((1, 2))

        self.assertEqual(context.starting_armies_out, 0)
        self.assertEqual(context.account_name, "current account")
        self.assertIs(context.preferred_resource, Resource.WOOD)
        self.assertEqual(self.detector.detect.call_count, 3)
        for detection in self.detector.detect.call_args_list:
            self.assertFalse(detection.kwargs["read_account"])
            self.assertTrue(detection.kwargs["read_armies"])
        self.assertEqual(farm.call_args.args[2], set())
        alliance.return_value.run.assert_called_once_with("current account")
        read_stockpiles.assert_not_called()
        load_nodes.assert_not_called()
        save_node.assert_not_called()

    def test_mid_flow_keeps_known_identity_and_reads_the_troop_queue(self):
        new_troops = ScreenDetection(ScreenState.NEW_TROOPS_PROMPT, .99, "new troops")
        self.detector.detect.return_value = ScreenDetection(ScreenState.UNKNOWN, 0, "not the map")
        with patch.object(self.controller, "_read_screen", return_value=(self.shot, new_troops)), \
             patch.object(self.controller, "_farm_one_army", return_value=False) as farm, \
             patch.object(self.controller, "_run_enabled_city_tasks"), \
             patch("rok_automation.automation.controller.load_color_frame"), \
             patch("rok_automation.vision.account_label.read_account_label") as account_label, \
             patch("rok_automation.vision.account_label.read_march_queue_count", return_value=2), \
             patch("rok_automation.automation.controller.load_recent_farmed_nodes", return_value={(1, 2): 1}) as load_nodes, \
             patch("rok_automation.automation.controller.remember_farmed_node") as save_node:
            context = self.controller._farm_account(expected_account_name="[Tag] Gold 1")
            self.controller._remember_farmed_node((3, 4))

        self.assertEqual(context.starting_armies_out, 2)
        self.assertEqual(context.account_name, "Gold 1")
        self.assertIs(context.preferred_resource, Resource.WOOD)
        self.assertEqual((farm.call_args.args[0], farm.call_args.args[2]), (3, {(1, 2)}))
        account_label.assert_not_called()
        load_nodes.assert_called_once_with("Gold 1")
        save_node.assert_called_once_with("Gold 1", (3, 4))

    def test_exhausted_override_uses_stockpiles_then_shuffled_order_if_unreadable(self):
        self.controller.context.preferred_resource = Resource.WOOD
        self.controller.rng = random.Random(1)
        shuffled = list(search_plan(Resource.WOOD, rng=random.Random(1)))[len(RESOURCE_LEVELS)].resource
        lowest = next(resource for resource in Resource if resource not in {Resource.WOOD, shuffled})
        panel = ScreenDetection(ScreenState.RESOURCE_SEARCH, .99, "search", (1, 2, 3, 4),
                                preferred_resource=Resource.WOOD)
        no_result = ScreenDetection(ScreenState.NO_RESULT, .99, "no result")
        found = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "gather", (9, 10, 11, 12),
                                resource_coordinates=(3, 4))
        for stockpiles, fallback in (({shuffled: 40, lowest: 20}, lowest), ({}, shuffled)):
            with self.subTest(stockpiles=stockpiles):
                self.controller.rng = random.Random(1)
                searched = []
                results = [(self.shot, no_result)] * len(RESOURCE_LEVELS) + [(self.shot, found)]

                def set_level(level, **_):
                    searched.append(SearchTarget(self.controller._selected_resource, level))
                    return self.shot, panel

                with patch.object(self.controller, "_read_screen", return_value=(self.shot, panel)), \
                     patch.object(self.controller, "_click_template"), \
                     patch.object(self.controller, "_read_stockpiles", return_value=stockpiles) as read_stockpiles, \
                     patch.object(self.controller, "_set_search_level", side_effect=set_level), \
                     patch.object(self.controller, "_wait_for_search_result", side_effect=results), \
                     patch("rok_automation.automation.controller.load_color_frame"), \
                     patch.object(self.controller, "_dispatch_army", return_value=True) as dispatch, \
                     patch.object(self.controller, "_remember_farmed_node"):
                    self.assertTrue(self.controller._farm_one_army(1, dict.fromkeys(Resource, 8), set()))

                read_stockpiles.assert_called_once_with(self.shot)
                self.assertEqual(searched[:-1], [SearchTarget(Resource.WOOD, level) for level in RESOURCE_LEVELS])
                self.assertEqual(searched[-1], SearchTarget(fallback, 8))
                dispatch.assert_called_once_with(SearchTarget(fallback, 8), 1, coordinates=(3, 4),
                                                 initial_node=(self.shot, found.bounds))

    def test_reopens_search_from_a_stale_result_and_confirms_only_the_verified_march(self):
        self.controller.context.preferred_resource = Resource.WOOD
        stale = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "stale gather", (1, 2, 3, 4))
        panel = ScreenDetection(ScreenState.RESOURCE_SEARCH, .99, "search", (5, 6, 7, 8),
                                preferred_resource=Resource.WOOD)
        found = ScreenDetection(ScreenState.RESOURCE_FOUND, .99, "gather", (9, 10, 11, 12),
                                resource_coordinates=(3, 4))
        new_troops = ScreenDetection(ScreenState.NEW_TROOPS_PROMPT, .99, "new troops", (13, 14, 15, 16))
        march = ScreenDetection(ScreenState.TROOP_COMPOSITION, .99, "march", (17, 18, 19, 20))
        world = ScreenDetection(ScreenState.WORLD_MAP, .99, "map")
        self.detector.detect.return_value = found
        with patch.object(self.controller, "_read_screen", return_value=(self.shot, stale)), \
             patch.object(self.controller, "_press_and_wait", return_value=(self.shot, panel)) as open_search, \
             patch.object(self.controller, "_set_search_level", return_value=(self.shot, panel)), \
             patch.object(self.controller, "_wait_for_search_result", return_value=(self.shot, found)), \
             patch("rok_automation.automation.controller.load_color_frame"), \
             patch.object(self.controller, "_wait_for_dispatch_change", side_effect=[
                 (self.shot, new_troops), (self.shot, march), (self.shot, world),
             ]), \
             patch.object(self.controller, "_save_session_summary"), \
             patch.object(self.controller, "_remember_farmed_node"):
            self.assertTrue(self.controller._farm_one_army(1, dict.fromkeys(Resource, 8), set()))

        self.assertIs(open_search.call_args.args[1], stale)
        self.assertEqual(self.controller.context.dispatched_targets, [SearchTarget(Resource.WOOD, 8)])
        self.assertEqual([call.args[0] for call in self.game.click.call_args_list],
                         [panel.bounds, found.bounds, new_troops.bounds, march.bounds])

    def test_cannot_dispatch_from_unverified_troops_if_no_back_control_is_found(self):
        self.controller.context.preferred_resource = Resource.WOOD
        for state in (ScreenState.NEW_TROOPS_PROMPT, ScreenState.TROOP_COMPOSITION):
            with self.subTest(state=state):
                stale = ScreenDetection(state, .99, "stale troops", (1, 2, 3, 4))
                with patch.object(self.controller, "_read_screen", return_value=(self.shot, stale)), \
                     patch("rok_automation.game.popups.back_out_of_unknown_menu", return_value=False), \
                     self.assertRaisesRegex(FarmingError, "Unverified gather flow"):
                    self.controller._farm_one_army(1, dict.fromkeys(Resource, 8), set())

                self.game.click.assert_not_called()

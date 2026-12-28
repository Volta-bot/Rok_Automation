import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

import cv2
import numpy as np

from rok_automation.__main__ import main
from rok_automation.automation.city_tasks import CityZoomResult, prepare_city_zoom
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import GmailIdentity, GmailSwitchResult
from rok_automation.automation.vip_shop import BUY_VIP_MATERIAL_CHESTS, VipShopResult, VipShopRunner
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.error_screenshots import ErrorScreenshots
from rok_automation.game.flags import vip_shop_enabled
from rok_automation.ui.app import ROKAutomationApp
from rok_automation.vision import vip_shop as vision
from rok_automation.vision.account_label import read_text_detections
from rok_automation.vision.screen import ScreenDetection, ScreenState, TemplateHit, cache_captured_frame


def paste(frame, image, x, y):
    h, w = image.shape[:2]
    frame[y:y + h, x:x + w] = image


def template(name):
    return cv2.imread(str(vision._TEMPLATES / f"{name}.png"), cv2.IMREAD_COLOR)


class TestVipShop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        city = np.full((720, 1280, 3), 80, np.uint8)
        paste(city, template("building_germany"), 630, 300)
        city_edge = np.full_like(city, 80)
        paste(city_edge, template("building_germany"), 685, 622)
        building_popup = city.copy()
        paste(building_popup, template("building_popup_title"), 610, 280)
        paste(building_popup, template("entry_button"), 620, 398)
        moved_popup = city.copy()
        paste(moved_popup, template("building_popup_title"), 760, 280)
        paste(moved_popup, template("entry_button"), 770, 398)

        shop = np.full_like(city, 95)
        paste(shop, template("header"), 521, 27)
        paste(shop, template("close"), 1124, 21)
        stocked = shop.copy()
        paste(stocked, template("offer_title"), 550, 361)
        paste(stocked, template("offer_art"), 438, 385)
        paste(stocked, template("food_price"), 567, 439)
        sold_out = shop.copy()
        paste(sold_out, template("offer_title"), 550, 361)
        paste(sold_out, template("offer_art"), 438, 385)
        paste(sold_out, template("sold_out"), 571, 459)

        quick_crop = cv2.imread(str(Path(__file__).parent / "fixtures/vip_shop_quick_buy.png"))
        quick = shop.copy()
        paste(quick, quick_crop, 256, 349)
        cls.frames = dict(city=city, city_edge=city_edge, map=np.full_like(city, 80),
                          city_unlocated=np.full_like(city, 85),
                          event=np.full_like(city, 90), popup=building_popup, moved_popup=moved_popup,
                          shop=shop, stocked=stocked,
                          quick=quick, sold_out=sold_out)

    def test_building_match_requires_one_credible_location(self):
        blank = np.full_like(self.frames["city"], 80)
        self.assertIsNone(vision.find_building(blank))
        building = vision.find_building(self.frames["city"])
        self.assertEqual(building.bounds[:2], (630, 300))
        bottom = blank.copy()
        paste(bottom, template("building_germany"), 685, 622)
        self.assertEqual(vision.find_building(bottom).bounds[:2], (685, 622))
        ambiguous = self.frames["city"].copy()
        paste(ambiguous, template("building_germany"), 360, 235)
        self.assertIsNone(vision.find_building(ambiguous))

    def test_germany_building_is_detected_at_night(self):
        frame = np.full_like(self.frames["city"], 58)
        paste(frame, template("building_germany_night"), 676, 363)
        self.assertEqual(vision.find_building(frame).bounds[:2], (676, 363))

    def test_japan_building_is_detected_among_trees_and_neighboring_buildings(self):
        frame = cv2.imread(str(Path(__file__).parent / "fixtures/forge_bone_stacked.png"))
        self.assertEqual(vision.find_building(frame).bounds, (701, 174, 88, 81))

    def test_maya_building_is_detected_among_trees_and_neighboring_buildings(self):
        scene = cv2.imread(str(Path(__file__).parent / "fixtures/vip_shop_maya_in_city.png"))
        frame = np.full_like(self.frames["city"], 80)
        paste(frame, scene, 600, 300)
        building = vision.find_building(frame)
        self.assertIsNotNone(building)
        self.assertEqual(building.bounds, (628, 326, 46, 53))

    def test_popup_title_does_not_match_as_a_building(self):
        frame = np.full_like(self.frames["city"], 80)
        paste(frame, template("building_popup_title"), 610, 280)
        self.assertIsNone(vision.find_building(frame))

    def test_relaxed_entry_cutoff_is_limited_to_the_selected_shop_row(self):
        crop = cv2.imread(str(Path(__file__).parent / "fixtures/vip_shop_selected.png"))
        frame = np.full_like(self.frames["city"], 80)
        paste(frame, crop, 645, 225)
        entry = vision.find_selected_entry(frame)
        self.assertEqual(entry.bounds[:2], (685, 358))
        self.assertGreaterEqual(entry.confidence, 0.80)
        self.assertLess(entry.confidence, 0.86)

        frame[225:266, 645:798] = 80
        self.assertIsNone(vision.find_selected_entry(frame))
        paste(frame, crop[:41], 645, 225)
        frame[350:450, 645:798] = 80
        paste(frame, crop[125:], 830, 350)
        self.assertIsNone(vision.find_selected_entry(frame))

    def test_floating_badge_locates_the_shop_roof_below_it(self):
        fixtures = Path(__file__).parent / "fixtures"
        for name, origin in (("badge_night", (685, 125)), ("badge_night_variant", (687, 126))):
            with self.subTest(name=name):
                crop = cv2.imread(str(fixtures / f"vip_shop_{name}.png"))
                frame = np.full_like(self.frames["city"], 80)
                paste(frame, crop, *origin)
                building = vision.find_badged_building(frame)
                self.assertEqual(building.bounds[:2], (722, 197))

    def test_badged_building_requires_a_city_badge_and_a_single_roof(self):
        fixtures = Path(__file__).parent / "fixtures"
        crop = cv2.imread(str(fixtures / "vip_shop_badge_night.png"))
        frame = np.full_like(self.frames["city"], 80)
        paste(frame, template("floating_badge"), 100, 43)
        paste(frame, template("badge_shop_roof"), 118, 91)
        self.assertIsNone(vision.find_badged_building(frame))

        paste(frame, crop[:67], 685, 125)
        self.assertIsNone(vision.find_badged_building(frame))
        paste(frame, crop, 685, 125)
        paste(frame, crop, 350, 275)
        self.assertIsNone(vision.find_badged_building(frame))

        frame.fill(80)
        badge = cv2.resize(template("floating_badge"), (37, 40))
        roof = cv2.resize(template("badge_shop_roof"), (36, 30))
        paste(frame, badge, 722, 150)
        paste(frame, roof, 704, 194)
        self.assertIsNotNone(vision.find_badged_building(frame))
        paste(frame, roof, 741, 194)
        self.assertIsNone(vision.find_badged_building(frame))

    def test_close_zoom_requires_two_large_city_landmarks(self):
        fixtures = Path(__file__).parent / "fixtures"
        frame = np.full_like(self.frames["city"], 80)
        crop = cv2.imread(str(fixtures / "vip_shop_close_landmarks.png"))
        paste(frame, crop, 914, 193)
        self.assertTrue(vision.is_close_city_view(frame))
        frame[320:375, 1096:1145] = 80
        self.assertFalse(vision.is_close_city_view(frame))

        wide = cv2.imread(str(fixtures / "forge_bone_zoomed_out.png"))
        self.assertFalse(vision.is_close_city_view(wide))
        frame.fill(80)
        smaller = cv2.resize(crop, None, fx=0.76, fy=0.76, interpolation=cv2.INTER_AREA)
        paste(frame, smaller, 914, 193)
        self.assertFalse(vision.is_close_city_view(frame))

    def test_building_templates_match_at_city_zoom_scales(self):
        for civilization in ("japan", "maya", "spain"):
            for scale in (0.90, 1.05):
                with self.subTest(civilization=civilization, scale=scale):
                    frame = np.full_like(self.frames["city"], 62)
                    crop = template(f"building_{civilization}")
                    scaled = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
                    paste(frame, scaled, 610, 420)
                    hit = vision.find_building(frame)
                    self.assertIsNotNone(hit)
                    self.assertEqual(hit.bounds, (610, 420, scaled.shape[1], scaled.shape[0]))

    def test_price_alone_does_not_match_the_offer(self):
        frame = self.frames["shop"].copy()
        paste(frame, template("food_price"), 567, 439)
        self.assertIsNone(vision.find_offer(frame, vision.find_shop(frame)))

    def test_sold_out_chest_is_found_next_to_an_offer_with_the_same_title(self):
        frame = self.frames["sold_out"].copy()
        paste(frame, template("offer_title"), 550, 180)
        paste(frame, template("food_price"), 567, 258)
        offer = vision.find_offer(frame, vision.find_shop(frame))
        self.assertIsNotNone(offer)
        self.assertEqual(offer.title.bounds[:2], (550, 361))
        self.assertTrue(offer.sold_out)
        self.assertIsNone(offer.price)

    def test_green_tier_is_rejected_even_with_matching_artwork_title_and_price(self):
        frame = self.frames["stocked"].copy()
        tint = frame[385:396, 506:521]
        hsv = cv2.cvtColor(tint, cv2.COLOR_BGR2HSV)
        hsv[:, :, 0] = 60
        tint[:] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        shop = vision.find_shop(frame)
        self.assertIsNotNone(vision._find(frame, vision._TEMPLATES / "offer_art.png", shop.catalog, shop.scales))
        self.assertIsNone(vision.find_offer(frame, shop))

    def test_inexact_food_price_is_rejected_even_when_button_looks_similar(self):
        frame = self.frames["stocked"]
        shop = vision.find_shop(frame)
        offer = vision.find_offer(frame, shop)
        self.assertTrue(vision.verify_price(frame, shop, offer.price))
        with patch.object(vision, "_read_line", return_value="60.000"):
            self.assertFalse(vision.verify_price(frame, shop, offer.price))

    def test_boxed_ocr_still_works_after_vip_price_ocr(self):
        frame = self.frames["stocked"]
        shop = vision.find_shop(frame)
        offer = vision.find_offer(frame, shop)
        self.assertTrue(vision.verify_price(frame, shop, offer.price))

        text_frame = np.full((90, 320, 3), 255, np.uint8)
        cv2.putText(text_frame, "VIP Shop", (12, 62), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (10, 10, 10), 3)
        detections = read_text_detections(text_frame, (0, 0, 320, 90), upscale=1)
        self.assertEqual(" ".join(text for text, _, _ in detections), "VIP Shop")

    def test_live_panel_scale_still_recognizes_close_and_offer(self):
        frame = np.full_like(self.frames["shop"], 80)
        panel = self.frames["stocked"][16:703, 80:1182]
        smaller = cv2.resize(panel, None, fx=0.88, fy=0.88, interpolation=cv2.INTER_AREA)
        paste(frame, smaller, 152, 57)
        shop = vision.find_shop(frame)
        self.assertIsNotNone(shop)
        self.assertIsNotNone(vision.find_close(frame, shop))
        offer = vision.find_offer(frame, shop)
        self.assertIsNotNone(offer)
        self.assertTrue(vision.verify_price(frame, shop, offer.price))

    def test_quick_buy_requires_the_quantity_on_the_same_card(self):
        frame = self.frames["quick"]
        shop = vision.find_shop(frame)
        offer = vision.find_offer(frame, shop)
        bounds, quantity = vision.read_quick_buy(frame, shop, offer)
        self.assertEqual(quantity, 14)
        self.assertGreater(bounds[0], 400)
        with patch.object(vision, "_read_line", side_effect=["tồn kho: 7", "x7", "x5"]):
            self.assertEqual(vision.read_quick_buy(frame, shop, offer), (bounds, 7))
        with patch.object(vision, "_read_line", side_effect=["tồn kho: 7", "x14", "x5"]):
            self.assertIsNone(vision.read_quick_buy(frame, shop, offer))

    def test_quick_buy_checks_stock_digits_when_the_label_is_misread(self):
        frame = cv2.resize(self.frames["quick"], None, fx=0.96, fy=0.96, interpolation=cv2.INTER_AREA)
        shop = vision.find_shop(frame)
        offer = vision.find_offer(frame, shop)
        bounds, quantity = vision.read_quick_buy(frame, shop, offer)
        self.assertEqual(quantity, 14)
        self.assertGreater(bounds[0], 380)
        with patch.object(vision, "_read_line", side_effect=["tồn ho: 7", "7", "x14", "x5"]):
            self.assertIsNone(vision.read_quick_buy(frame, shop, offer))

    def _run_shop(self, initial, *, scroll_views=(), after_price="quick", can_close=True,
                  initial_city="city", zoom_exits_city=False, building_interruptions=0,
                  entry_views=(), zoom_views=(), shared_zoom=False, can_find_toggle=True,
                  city_after_toggle="city", log=lambda _: None):
        screen = initial_city
        actions = []
        catalog_views = iter(scroll_views)
        entry_views = iter(entry_views)
        zoom_views = iter(zoom_views)
        shop_states = ("shop", "stocked", "quick", "sold_out", *scroll_views)
        game = Mock()
        detector = Mock()
        states = dict.fromkeys(("city", "city_unlocated", "city_edge", "popup", "moved_popup"), ScreenState.CITY)
        states["map"] = ScreenState.WORLD_MAP
        detector.detect.side_effect = lambda path, **_: ScreenDetection(
            state=states.get(path.name, ScreenState.UNKNOWN),
            confidence=1.0,
            evidence=(),
        )
        game.screenshot.side_effect = lambda: Path(screen)

        def zoom():
            nonlocal screen
            actions.append("zoom")
            if zoom_exits_city:
                screen = "map"
            else:
                screen = next(zoom_views, screen)

        game.zoom_out_city.side_effect = zoom

        def click(bounds, screenshot):
            nonlocal screen, building_interruptions
            self.assertEqual(screenshot.name, screen)
            x, y, w, h = bounds
            center = (x + w // 2, y + h // 2)
            if screen == "map":
                actions.append("return to City")
                screen = city_after_toggle
            elif screen == "event":
                self.assertEqual(bounds, (1095, 25, 33, 33))
                actions.append("close event")
                screen = "city"
            elif screen == "city":
                self.assertEqual(center, (682, 349))
                actions.append("building")
                if building_interruptions:
                    building_interruptions -= 1
                    screen = "event"
                else:
                    screen = "popup"
            elif screen in ("popup", "moved_popup"):
                self.assertEqual(center, (658 if screen == "popup" else 808, 439))
                actions.append("entry")
                screen = next(entry_views, initial)
            elif screen in shop_states and x > 1100:
                actions.append("close")
                if can_close:
                    screen = "city"
            elif screen == "stocked":
                self.assertEqual(center, (641, 463))
                actions.append("price")
                screen = after_price
            elif screen == "quick" and y > 400:
                self.assertGreater(center[0], 450)
                actions.append("quick-buy")
                screen = "sold_out"
            elif screen == "quick" and y < 50:
                actions.append("dismiss")
                screen = "stocked"
            else:
                self.fail(f"Unexpected click {screen} {bounds}")

        def scroll(start, end, screenshot, *, duration=None):
            nonlocal screen
            self.assertEqual(screenshot.name, screen)
            self.assertGreater(start[1], end[1])
            if screen == "city_edge":
                self.assertIsNone(duration)
                actions.append("pan")
                screen = "city"
                return
            self.assertEqual(duration, 0.80)
            _, top, _, height = vision.find_shop(self.frames[screen]).catalog
            self.assertEqual(end[1], top + height // 5)
            actions.append("scroll")
            screen = next(catalog_views, screen)

        game.click.side_effect = click
        game.drag.side_effect = scroll
        with patch("rok_automation.automation.vip_shop.load_color_frame",
                   side_effect=lambda path: self.frames[path.name]), \
             patch("rok_automation.automation.vip_shop.report_failure"), \
             patch("rok_automation.automation.city_tasks.locate_view_toggle",
                   return_value=(Path("city.png"), TemplateHit(1.0, (30, 600, 50, 50)))
                   if can_find_toggle else None), \
             patch("rok_automation.automation.vip_shop.locate_unknown_menu_control",
                   side_effect=lambda _, path: ("X button", TemplateHit(1.0, (1095, 25, 33, 33)))
                   if path.name == "event" else None):
            runner = VipShopRunner(game, detector, log=log)
            allow_zoom_retry = True
            if shared_zoom:
                prepared = prepare_city_zoom(game, detector, log=log)
                self.assertTrue(prepared.ready)
                allow_zoom_retry = not prepared.returned_from_world
            result = runner.run(zoom_out=not shared_zoom, allow_zoom_retry=allow_zoom_retry)
        return result, actions

    def test_scans_after_scroll_buys_once_and_closes(self):
        result, actions = self._run_shop("shop", scroll_views=("stocked",))
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "building", "entry", "scroll", "price", "quick-buy", "close"])

    def test_scans_the_second_scroll_before_moving_on(self):
        find_offer = vision.find_offer
        scans = 0

        def find_after_animation_settles(frame, shop):
            nonlocal scans
            if frame is self.frames["stocked"]:
                scans += 1
                if scans < 5:
                    return None
            return find_offer(frame, shop)

        with patch.object(vision, "find_offer", side_effect=find_after_animation_settles):
            result, actions = self._run_shop("shop", scroll_views=("shop", "stocked"))
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(scans, 5)
        self.assertEqual(actions.count("scroll"), 2)
        self.assertEqual(actions[-3:], ["price", "quick-buy", "close"])

    def test_stops_after_two_scrolls_even_if_the_catalog_is_still_moving(self):
        views = {f"shop_{i}": self.frames["shop"].copy() for i in range(2)}
        for i, frame in enumerate(views.values()):
            frame[200, 300] = i
        with patch.dict(self.frames, views):
            result, actions = self._run_shop("shop", scroll_views=(*views, "stocked"))
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions.count("scroll"), 2)
        self.assertEqual(actions[-1], "close")

    def test_finds_available_offer_at_entry_without_scrolling(self):
        result, actions = self._run_shop("stocked", after_price="sold_out")
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "building", "entry", "price", "close"])

    def test_already_sold_out_closes_without_buying(self):
        result, actions = self._run_shop("sold_out")
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "building", "entry", "close"])

    def test_uses_a_verified_existing_building_popup_without_zooming_again(self):
        result, actions = self._run_shop("sold_out", initial_city="popup")
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["entry", "close"])

    def test_closing_an_event_panel_restarts_shop_navigation_once(self):
        result, actions = self._run_shop("sold_out", building_interruptions=1)
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "building", "close event", "building", "entry", "close"])

        result, actions = self._run_shop("sold_out", building_interruptions=2)
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom", "building", "close event", "building", "close event"])

    def test_entry_retry_uses_fresh_button_bounds_and_is_bounded(self):
        result, actions = self._run_shop("sold_out", entry_views=("moved_popup",))
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "building", "entry", "entry", "close"])

        result, actions = self._run_shop("sold_out", entry_views=("popup", "popup"))
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom", "building", "entry", "entry"])

        result, actions = self._run_shop("sold_out", entry_views=("city",))
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom", "building", "entry"])

    def test_retries_if_the_city_building_is_missing_in_the_first_frame(self):
        building = vision.find_building(self.frames["city"])
        with patch.object(vision, "find_building", side_effect=[None, building]) as find:
            result, actions = self._run_shop("sold_out")
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(find.call_count, 2)
        self.assertEqual(actions, ["zoom", "building", "entry", "close"])

    def test_pans_before_tapping_a_building_near_the_bottom(self):
        result, actions = self._run_shop("sold_out", initial_city="city_edge")
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "pan", "building", "entry", "close"])

    def test_recovers_when_the_zoom_moves_to_world_map_without_zooming_twice(self):
        result, actions = self._run_shop("sold_out", zoom_exits_city=True)
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "return to City", "building", "entry", "close"])

    def test_only_one_recovery_pinch_when_the_city_still_appears_close(self):
        with patch.object(vision, "is_close_city_view", return_value=True):
            result, actions = self._run_shop("sold_out", zoom_views=("city_unlocated", "city"))
            self.assertEqual(result, VipShopResult(True, True))
            self.assertEqual(actions, ["zoom", "zoom", "building", "entry", "close"])

            result, actions = self._run_shop("sold_out", zoom_views=("city_unlocated", "city_unlocated"))
            self.assertEqual(result, VipShopResult(False, True))
            self.assertEqual(actions, ["zoom", "zoom"])

        result, actions = self._run_shop("sold_out", zoom_views=("city_unlocated",))
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom"])

    def test_recovers_from_world_view_after_the_extra_pinch(self):
        with patch.object(vision, "is_close_city_view", return_value=True):
            result, actions = self._run_shop("sold_out", zoom_views=("city_unlocated", "map"))
        self.assertEqual(result, VipShopResult(True, True))
        self.assertEqual(actions, ["zoom", "zoom", "return to City", "building", "entry", "close"])

    def test_shared_pinch_into_world_view_consumes_the_recovery_gesture(self):
        with patch.object(vision, "is_close_city_view", return_value=True) as close_view:
            result, actions = self._run_shop("sold_out", shared_zoom=True, zoom_views=("map",),
                                             city_after_toggle="city_unlocated")
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom", "return to City"])
        close_view.assert_not_called()

    def test_pinch_with_unverified_view_or_toggle_makes_no_navigation_tap(self):
        result, actions = self._run_shop("sold_out", zoom_views=("map",), can_find_toggle=False)
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom"])

        result, actions = self._run_shop("sold_out", zoom_views=("event",))
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom", "close event"])

    def test_stops_when_catalog_keeps_showing_the_same_view(self):
        result, actions = self._run_shop("shop")
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom", "building", "entry", "scroll", "scroll", "close"])

    def test_unreadable_quick_buy_never_repeats_the_price_tap(self):
        with patch.object(vision, "read_quick_buy", return_value=None), \
             patch.object(vision, "purchase_rejected", return_value=False):
            result, actions = self._run_shop("stocked")
        self.assertEqual(result, VipShopResult(False, True))
        self.assertEqual(actions, ["zoom", "building", "entry", "price", "dismiss", "close"])

    def test_unclosed_shop_reports_navigation_failure(self):
        result, actions = self._run_shop("sold_out", can_close=False)
        self.assertEqual(result, VipShopResult(True, False))
        self.assertEqual(actions[:3], ["zoom", "building", "entry"])
        self.assertTrue(all(action == "close" for action in actions[3:]))

    def test_each_failed_purchase_preserves_the_frame_before_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            live = Path(directory) / "emulator_native.png"
            game = Mock()
            game.instance = EmulatorInstance(3, "Test")
            game.screenshot.return_value = live
            log = Mock()
            runner = VipShopRunner(game, Mock(), log=log)
            errors = ErrorScreenshots(game, log)
            errors.identify(account="Farm", index=0, gmail="farms@example.test")

            def fail_purchase(*, zoom_out):
                cache_captured_frame(live, self.frames["quick"], memory_only=True)
                runner._capture()
                return False

            def close_shop():
                cache_captured_frame(live, self.frames["city"], memory_only=True)
                runner._capture()
                return True

            with patch.object(runner, "_recover_navigation", return_value=True), \
                 patch.object(runner, "_visit_shop", side_effect=fail_purchase), \
                 patch.object(runner, "_close_shop", side_effect=close_shop), \
                 patch("rok_automation.game.error_screenshots.data_root", return_value=Path(directory)), \
                 patch("rok_automation.game.error_screenshots.error_png_enabled", return_value=True), \
                 errors.activate():
                for _ in range(2):
                    self.assertEqual(runner.run(), VipShopResult(False, True))

            folder, = (Path(directory) / "error" / "emulator-3").iterdir()
            saved_frames = list(folder.glob("*.png"))
            self.assertEqual({path.name for path in saved_frames}, {
                "vip shop - Farm - 1 - farms@example.test.png",
                "vip shop - Farm - 1 - farms@example.test (2).png",
            })
            for saved in saved_frames:
                np.testing.assert_array_equal(cv2.imread(str(saved)), self.frames["quick"])
                log.assert_any_call(f"[Error] Saved vip shop screenshot to {saved}")

    def test_unverified_exit_after_a_confirmed_purchase_respects_error_png_preference(self):
        for save_png in (False, True):
            with self.subTest(save_png=save_png), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                live = root / "emulator_native.png"
                game = Mock(instance=EmulatorInstance(3, "Test"))
                game.screenshot.return_value = live
                log = Mock()
                runner = VipShopRunner(game, Mock(), log=log)

                def exit_unverified():
                    cache_captured_frame(live, self.frames["sold_out"], memory_only=True)
                    runner._capture()
                    return False

                with patch.object(runner, "_recover_navigation", side_effect=[True, False]), \
                     patch.object(runner, "_visit_shop", return_value=True), \
                     patch.object(runner, "_scan_catalog", return_value=True), \
                     patch.object(runner, "_close_shop", side_effect=exit_unverified), \
                     patch("rok_automation.game.error_screenshots.data_root", return_value=root), \
                     patch("rok_automation.game.error_screenshots.error_png_enabled", return_value=save_png):
                    self.assertEqual(runner.run(), VipShopResult(True, False))

                log.assert_any_call("[VIP Shop] Shop exit could not be verified")
                captures = list((root / "error").rglob("vip shop*.png"))
                self.assertEqual(len(captures), int(save_png))
                if save_png:
                    np.testing.assert_array_equal(cv2.imread(str(captures[0])), self.frames["sold_out"])

    def test_screenshot_write_failure_does_not_block_shop_exit(self):
        game = Mock(instance=EmulatorInstance(3, "Test"))
        game.screenshot.return_value = Path("emulator_native.png")
        log = Mock()
        runner = VipShopRunner(game, Mock(), log=log)
        with tempfile.TemporaryDirectory() as directory, \
             patch("rok_automation.game.error_screenshots.data_root", return_value=Path(directory)), \
             patch.object(runner, "_recover_navigation", return_value=True), \
             patch.object(runner, "_visit_shop", return_value=False), \
             patch.object(runner, "_close_shop", return_value=True) as close_shop, \
             patch("rok_automation.game.error_screenshots.error_png_enabled", return_value=True), \
             patch("rok_automation.game.error_screenshots._write_unique", side_effect=OSError("disk full")):
            self.assertEqual(runner.run(), VipShopResult(False, True))
        close_shop.assert_called_once_with()
        log.assert_any_call("[Error] Could not write vip shop error PNG (disk full)")


class TestVipShopEntryPoints(unittest.TestCase):
    def setUp(self):
        self.zoom_result = CityZoomResult(True, Path("city.png"))
        self.prepare_zoom = self.enterContext(
            patch("rok_automation.automation.controller.prepare_city_zoom", return_value=self.zoom_result)
        )

    def test_farming_shares_zoom_with_each_combination_of_chores(self):
        for collect, material in ((False, None), (True, None), (False, "wood"), (True, "wood")):
            with self.subTest(collect=collect, material=material):
                events = []
                game = Mock()
                game.zoom_out_city.side_effect = lambda: events.append("zoom")
                self.prepare_zoom.side_effect = lambda *_, **__: game.zoom_out_city() or self.zoom_result
                controller = FarmingController(game, detector=Mock(), log=lambda _: None)
                with patch("rok_automation.automation.controller.city_resources_enabled", return_value=collect), \
                     patch("rok_automation.automation.controller.forge_material_to_produce", return_value=material), \
                     patch("rok_automation.automation.controller.vip_shop_enabled", return_value=True), \
                     patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
                     patch.object(controller, "_run_city_tasks", side_effect=lambda **_: events.append("chores")) as chores, \
                     patch("rok_automation.automation.controller.VipShopRunner") as shop:
                    shop.return_value.run.side_effect = lambda **_: events.append("shop") or VipShopResult(True, True)
                    controller._run_enabled_city_tasks(post_farming=True)
                self.assertEqual(events, ["zoom", *(["chores"] if collect or material else []), "shop"])
                game.zoom_out_city.assert_called_once_with()
                shop.return_value.run.assert_called_once_with(zoom_out=False, allow_zoom_retry=True)
                if chores.called:
                    self.assertFalse(chores.call_args.kwargs["zoom_out"])

    def test_standalone_city_chores_do_not_trigger_buying(self):
        controller = FarmingController(Mock(), detector=Mock(), log=lambda _: None)
        with patch("rok_automation.automation.controller.city_resources_enabled", return_value=False), \
             patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
             patch("rok_automation.automation.controller.vip_shop_enabled", return_value=True), \
             patch("rok_automation.automation.controller.VipShopRunner") as shop:
            controller._run_enabled_city_tasks()
        shop.assert_not_called()

    def test_session_summary_lists_the_character_when_vip_buying_fails(self):
        cases = (
            (True, False, VipShopResult(False, True), True),
            (True, True, VipShopResult(False, True), True),
            (True, True, VipShopResult(False, False), True),
            (True, True, VipShopResult(True, False), False),
            (True, True, VipShopResult(True, True), False),
            (False, True, VipShopResult(False, True), False),
        )
        for enabled, city_reached, result, failed in cases:
            with self.subTest(enabled=enabled, city_reached=city_reached, result=result), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                summary = root / "summary.json"
                logs = []
                controller = FarmingController(
                    Mock(), detector=Mock(), log=logs.append, switch_gmail=False,
                    gmail_state_path=root / "progress.json", signed_in_accounts_path=root / "accounts.json",
                    session_summary_path=summary,
                )
                identity = GmailIdentity(email="farms@example.test")

                def farm_character(**_):
                    controller.context.account_name = "Farm"
                    controller._run_enabled_city_tasks(post_farming=True)
                    return controller.context

                def finish_traversal(traversal, *, on_initialized):
                    traversal.current_index, traversal.total_accounts, traversal.direction = 0, 1, 1
                    on_initialized(0, 1, 1)
                    return None

                with patch("rok_automation.automation.controller.GmailSwitcher") as gmail, \
                     patch("rok_automation.automation.controller.AccountSwitcher") as characters, \
                     patch("rok_automation.automation.controller.city_resources_enabled", return_value=False), \
                     patch("rok_automation.automation.controller.forge_material_to_produce", return_value=None), \
                     patch("rok_automation.automation.controller.vip_shop_enabled", return_value=enabled), \
                     patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=city_reached), \
                     patch("rok_automation.automation.controller.VipShopRunner") as vip, \
                     patch.object(controller, "_read_screen") as recover, \
                     patch.object(controller, "_check_skip_request"), \
                     patch.object(controller, "_run_one_account", side_effect=farm_character):
                    gmail.return_value.switch_to_next.return_value = GmailSwitchResult(identity, False)
                    characters.return_value.switch_to_next.side_effect = finish_traversal
                    vip.return_value.run.return_value = result
                    controller.run()

                if enabled and city_reached and not result.navigation_ready:
                    recover.assert_called_once_with()
                else:
                    recover.assert_not_called()

                if enabled and not city_reached:
                    vip.return_value.save_failure_frame.assert_called_once_with()
                    vip.return_value.run.assert_not_called()
                else:
                    vip.return_value.save_failure_frame.assert_not_called()

                rows = json.loads(summary.read_text(encoding="utf-8"))["character_failures"]
                if failed:
                    self.assertEqual(rows, [{
                        "name": "Farm", "gmail": identity.to_dict(), "index": 0,
                        "actions": [BUY_VIP_MATERIAL_CHESTS],
                    }])
                    self.assertIn(
                        "[Error] 1. Farm - farms@example.test - position 1 - Failed to Buy VIP Material Chests",
                        logs,
                    )
                else:
                    self.assertEqual(rows, [])

    def test_unresolved_shop_and_failed_recovery_are_nonfatal(self):
        controller = FarmingController(Mock(), detector=Mock(), log=lambda _: None)
        with patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
             patch("rok_automation.automation.controller.VipShopRunner") as shop, \
             patch.object(controller, "_read_screen", side_effect=RuntimeError("No usable screen")) as recover:
            shop.return_value.run.return_value = VipShopResult(True, False)
            on_success = Mock()
            controller._run_city_tasks_from_current_screen(
                collect_resources=False, forge_material=None, buy_vip=True, on_success=on_success,
            )
        recover.assert_called_once_with()
        on_success.assert_called_once_with(BUY_VIP_MATERIAL_CHESTS)

    def test_farms_and_switches_after_recovering_from_an_unverified_shop_exit(self):
        for shop_closed in (True, False):
            with self.subTest(shop_closed=shop_closed), tempfile.TemporaryDirectory() as folder:
                events = []
                path = Path(folder)
                controller = FarmingController(
                    Mock(), detector=Mock(), log=lambda _: None, session_summary_path=None,
                    gmail_state_path=path / "gmail.json", signed_in_accounts_path=path / "accounts.json",
                )

                def finish_character(**_):
                    controller._run_city_tasks_from_current_screen(
                        collect_resources=False, forge_material=None, buy_vip=True,
                    )
                    return controller.context, None

                def switch_gmail(_, **kwargs):
                    if kwargs.get("observe_only"):
                        return GmailSwitchResult(None, False)
                    events.append("switch Gmail")
                    return GmailSwitchResult(None, True)

                with patch.object(controller, "_run_account_with_skip", side_effect=finish_character), \
                     patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
                     patch("rok_automation.automation.controller.VipShopRunner") as shop, \
                     patch.object(controller, "_read_screen", side_effect=lambda: events.append("recover navigation")), \
                     patch("rok_automation.automation.controller.AccountSwitcher") as accounts, \
                     patch("rok_automation.automation.controller.GmailSwitcher") as gmail:
                    shop.return_value.run.side_effect = lambda **_: events.append("shop exit checked") or VipShopResult(True, shop_closed)
                    accounts.return_value.switch_to_next.side_effect = lambda *_, **__: events.append("switch RoK")
                    gmail.return_value.switch_to_next.side_effect = switch_gmail
                    controller.run()
                expected = ["shop exit checked"]
                if not shop_closed:
                    expected.append("recover navigation")
                expected.extend(["switch RoK", "switch Gmail"])
                self.assertEqual(events, expected)

    def test_failed_shared_zoom_skips_vip_and_hands_back_to_recovery(self):
        controller = FarmingController(Mock(), detector=Mock(), log=lambda _: None)
        with patch("rok_automation.automation.daily_reward.DailyRewardClaimer.ensure_city_view", return_value=True), \
             patch("rok_automation.automation.controller.VipShopRunner") as shop, \
             patch.object(controller, "_read_screen") as recover:
            self.prepare_zoom.return_value = CityZoomResult(False, Path("world.png"))
            controller._run_city_tasks_from_current_screen(
                collect_resources=False, forge_material=None, buy_vip=True,
            )
        shop.return_value.run.assert_not_called()
        recover.assert_called_once_with()

    def test_cli_runs_only_the_current_character_vip_action(self):
        with patch.object(sys, "argv", ["rok-automation", "--test-vip-shop", "--emulator-index", "2"]), \
             patch("rok_automation.__main__.clear_paused"), \
             patch("rok_automation.__main__._build_game", return_value=Mock()) as build, \
             patch("rok_automation.automation.vip_shop.VipShopRunner") as shop, \
             patch("rok_automation.__main__.FarmingController") as farm:
            shop.return_value.run.return_value = VipShopResult(True, True)
            self.assertEqual(main(), 0)
        self.assertEqual(build.call_args.args[0].emulator_index, 2)
        shop.return_value.run.assert_called_once_with()
        farm.assert_not_called()


class TestVipShopDesktop(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Tk display unavailable")
        self.addCleanup(root.destroy)
        root.withdraw()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name)
        self.enterContext(patch("rok_automation.game.error_screenshots.base_state_dir", return_value=path))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=path))
        with patch("rok_automation.ui.app.FARMING_PRESETS_PATH", path / "farming_presets.json"):
            self.app = ROKAutomationApp(
                root, session_summary_path=None, daily_reward_flag_path=path / "daily_reward.flag",
                gmail_state_path=path / "gmail.json", signed_in_accounts_path=path / "accounts.json",
            )
        self.addCleanup(self.app._release_instance_lock)
        self.addCleanup(self.app._close_run_log)

    def _select(self, index):
        label = f"Instance #{index}"
        self.app._instances = {label: EmulatorInstance(index, label)}
        self.app.instance_choice.set(label)
        with patch.object(self.app, "check_emulator_connection"):
            self.app._select_instance()

    def test_vip_option_follows_selected_instance(self):
        self._select(1)
        shared_option = self.app.farming_options["opt_vip_shop"]
        self.assertIs(shared_option, self.app.opt_vip_shop)
        self.assertFalse(shared_option.get())
        shared_option.set(True)
        self.app._on_optional_option_toggled("Buy VIP Material Chests", self.app.opt_vip_shop)
        self.assertTrue(vip_shop_enabled(self.app._state_path("vip_shop.flag")))
        self._select(2)
        self.assertFalse(self.app.opt_vip_shop.get())
        self.assertFalse(vip_shop_enabled(self.app._state_path("vip_shop.flag")))
        self._select(1)
        self.assertTrue(self.app.opt_vip_shop.get())

    def test_settings_test_runs_purchase_on_the_selected_instance_with_option_off(self):
        self._select(2)
        self.app.settings_button.invoke()
        settings = next(widget for widget in self.app.root.winfo_children() if isinstance(widget, tk.Toplevel))
        tabs = next(widget for widget in settings.winfo_children() if isinstance(widget, ttk.Notebook))
        actions = settings.nametowidget(next(tab for tab in tabs.tabs() if tabs.tab(tab, "text") == "Test Actions"))
        button = next(widget for widget in actions.winfo_children() if widget.cget("text") == "VIP Shop")
        with patch.object(self.app, "_spawn_process") as spawn, \
             patch.object(self.app, "_run_subprocess_worker"):
            button.invoke()
        command = spawn.call_args.args[0]
        self.assertIn("--test-vip-shop", command)
        self.assertEqual(command[-2:], ["--emulator-index", "2"])
        self.assertNotIn("--farm", command)
        self.assertFalse(vip_shop_enabled(self.app._state_path("vip_shop.flag")))

    def test_vip_test_obeys_the_active_worker_and_instance_lock(self):
        self._select(2)
        with patch.object(self.app, "_spawn_process") as spawn, \
             patch.object(self.app, "_acquire_instance_lock", return_value=False) as lock:
            self.app._is_running = True
            self.app._test_vip_shop()
            lock.assert_not_called()
            self.app._is_running = False
            self.app._test_vip_shop()
            lock.assert_called_once_with()
        spawn.assert_not_called()

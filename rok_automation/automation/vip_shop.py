"""Buy the designated blueprint chest on the currently open character."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2

from rok_automation.automation.city_tasks import prepare_city_zoom
from rok_automation.game.console import safe_print
from rok_automation.game.error_screenshots import report_failure
from rok_automation.game.interface import GameInterface
from rok_automation.game.popups import locate_unknown_menu_control, locate_view_toggle
from rok_automation.vision import vip_shop as vision
from rok_automation.vision.screen import ScreenDetector, ScreenState, TemplateHit, load_color_frame


BUY_VIP_MATERIAL_CHESTS = "Buy VIP Material Chests"
_MAX_SCROLLS = 2
_SCROLL_DURATION = 0.80
_SCROLL_SCAN_ATTEMPTS = 5
_SCROLL_SCAN_INTERVAL = 0.25
_SCAN_ATTEMPTS = 7
_VIEW_SCAN_ATTEMPTS = 4
_ACTION_ERRORS = (OSError, RuntimeError, ValueError, cv2.error)


@dataclass(frozen=True)
class VipShopResult:
    completed: bool
    navigation_ready: bool


class VipShopRunner:
    def __init__(
        self, game: GameInterface, detector: ScreenDetector, *, log: Callable[[str], None] = safe_print,
    ) -> None:
        self.game = game
        self.detector = detector
        self.log = log
        self._last_capture: Path | None = None
        self._entry_taps_left = 2
        self._can_retry_zoom = True
        self._zoom_view_unverified = False

    def run(self, *, zoom_out: bool = True) -> VipShopResult:
        self._last_capture = None
        self._entry_taps_left = 2
        completed = False
        stage = "City navigation"
        try:
            if self._recover_navigation(require_city=True):
                stage = "VIP Shop entry"
                if self._visit_shop(zoom_out=zoom_out):
                    stage = "Catalog scan or purchase"
                    completed = self._scan_catalog()
            else:
                self._log("Could not verify City before searching for the shop")
        except _ACTION_ERRORS as exc:
            self._log(f"{stage} failed: {exc}")
        if not completed:
            self.save_failure_frame()
        ready = False
        try:
            ready = self._close_shop()
        except _ACTION_ERRORS as exc:
            self._log(f"Could not close the shop: {exc}")
        if not ready:
            try:
                ready = self._recover_navigation()
            except _ACTION_ERRORS as exc:
                self._log(f"Could not recover navigation: {exc}")
        if not ready:
            self._log("Shop exit could not be verified")
            if completed:
                self.save_failure_frame()
        self._can_retry_zoom = True
        self._zoom_view_unverified = False
        return VipShopResult(completed, ready)

    def save_failure_frame(self) -> None:
        """Preserve the last scan before navigation can replace it."""
        report_failure(self.game, "vip shop", screenshot=self._last_capture, log=self.log)

    def verify_shared_zoom(self) -> bool:
        """Check the City's shared pinch before any enabled action uses the view."""
        try:
            if self._verify_pinch_view():
                return True
        except _ACTION_ERRORS as exc:
            self._log(f"Could not check the city after zooming: {exc}")
        self.save_failure_frame()
        return False

    def _visit_shop(self, *, zoom_out: bool) -> bool:
        for attempt in range(2):
            screenshot, frame = self._capture()
            if (zoom_out and self._state(screenshot) is ScreenState.CITY
                    and vision.find_selected_entry(frame) is None):
                zoom_out = False
                prepare_city_zoom(self.game, self._log)
                if not self._verify_pinch_view():
                    return False
                screenshot, frame = self._capture()
            if self._enter_catalog(screenshot, frame):
                return True
            if self._zoom_view_unverified:
                return False

            # A catalog can finish opening as the last poll expires.
            screenshot, frame = self._capture()
            if vision.find_shop(frame) is not None:
                return True
            if attempt == 1 or self._state(screenshot) in (ScreenState.CITY, ScreenState.WORLD_MAP):
                break
            if not self._recover_navigation(require_city=True):
                break
            self._log("Returned to City after an interruption; retrying shop navigation")
        return False

    def _enter_catalog(self, screenshot: Path, frame) -> bool:
        if vision.find_shop(frame) is not None:
            return True
        if self._state(screenshot) is not ScreenState.CITY:
            self._log("City view changed before building detection")
            return False
        selected = vision.find_selected_entry(frame)
        if selected is not None:
            return self._open_shop(screenshot, selected)
        building = self._find_building(frame)
        if building is None:
            retry = self._wait_for(self._find_building)
            if retry is None and self._can_retry_zoom:
                retry = self._retry_building_after_zoom()
            if retry is None:
                self._log("VIP Shop building missing or ambiguous in City after rescanning")
                return False
            screenshot, building = retry
            if self._state(screenshot) is not ScreenState.CITY:
                self._log("City view changed before selecting the VIP Shop building")
                return False
        if self._near_bottom(frame, building):
            # Leave room under the building for its row of action buttons.
            height, width = frame.shape[:2]
            self.game.drag((width // 2, height * 3 // 4), (width // 2, height * 2 // 5), screenshot)
            self.game.wait(0.5)
            screenshot, frame = self._capture()
            building = self._find_building(frame) if self._state(screenshot) is ScreenState.CITY else None
            if building is None or self._near_bottom(frame, building):
                self._log("Could not bring the VIP Shop building far enough into the City view")
                return False
        self.game.click(building.bounds, screenshot)
        self.game.wait(0.4)
        entry = self._wait_for(vision.find_selected_entry)
        if entry is None or self._state(entry[0]) is not ScreenState.CITY:
            self._log("VIP Shop button was not verified after tapping the building")
            return False
        return self._open_shop(*entry)

    def _open_shop(self, screenshot: Path, entry: TemplateHit) -> bool:
        while self._entry_taps_left:
            self._entry_taps_left -= 1
            self.game.click(entry.bounds, screenshot)
            self.game.wait(0.5)
            if self._wait_for(vision.find_shop) is not None:
                return True
            screenshot, frame = self._capture()
            if vision.find_shop(frame) is not None:
                return True
            fresh_entry = vision.find_selected_entry(frame) if self._state(screenshot) is ScreenState.CITY else None
            if fresh_entry is None:
                break
            entry = fresh_entry
        self._log("VIP Shop catalog did not open")
        return False

    @staticmethod
    def _find_building(frame) -> TemplateHit | None:
        return vision.find_building(frame) or vision.find_badged_building(frame)

    def _retry_building_after_zoom(self) -> tuple[Path, TemplateHit] | None:
        screenshot, frame = self._capture()
        if self._state(screenshot) is not ScreenState.CITY:
            return None
        building = self._find_building(frame)
        if building is not None:
            return screenshot, building
        if not vision.is_close_city_view(frame):
            return None

        self._can_retry_zoom = False
        self._log("The City view still appears close; retrying one short zoom-out")
        prepare_city_zoom(self.game, self._log)
        if not self._verify_pinch_view():
            return None
        return self._wait_for(self._find_building)

    def _verify_pinch_view(self) -> bool:
        settled = self._wait_for_settled_view()
        if settled is not None:
            screenshot, state = settled
            if state is ScreenState.CITY:
                return True
            self._can_retry_zoom = False
            toggle = locate_view_toggle(self.detector, screenshot)
            if toggle is not None:
                self._log("Zoom entered World View; returning to City")
                self.game.click(toggle[1].bounds, screenshot)
                self.game.wait(0.5)
                if self._wait_for_settled_view(require_city=True) is not None:
                    return True
            else:
                self._log("Could not locate the map/city toggle after zooming")
        self._zoom_view_unverified = True
        self._log("Could not confirm City after the zoom-out")
        return False

    def _wait_for_settled_view(self, *, require_city: bool = False) -> tuple[Path, ScreenState] | None:
        previous = None
        allowed = (ScreenState.CITY,) if require_city else (ScreenState.CITY, ScreenState.WORLD_MAP)
        for attempt in range(_VIEW_SCAN_ATTEMPTS):
            screenshot, _ = self._capture()
            state = self._state(screenshot)
            if state in allowed and state is previous:
                return screenshot, state
            previous = state
            if attempt < _VIEW_SCAN_ATTEMPTS - 1:
                self.game.wait(0.25)
        return None

    @staticmethod
    def _near_bottom(frame, building) -> bool:
        _, y, _, height = building.bounds
        return y + height > frame.shape[0] * 0.82

    def _scan_catalog(self) -> bool:
        for scrolls in range(_MAX_SCROLLS + 1):
            screenshot, shop, offer = self._scan_catalog_view(scrolls > 0)
            if shop is None:
                self._log("Lost the VIP Shop while scanning")
                return False
            if offer is not None:
                if offer.sold_out:
                    self._log("Blue-tier Rương Mảnh Bản Vẽ Tự Chọn already sold out")
                    return True
                return self._buy(screenshot, offer)
            if scrolls == _MAX_SCROLLS:
                break
            x, y, w, h = shop.catalog
            start, end = (x + w // 2, y + h * 17 // 20), (x + w // 2, y + h // 5)
            self.game.drag(start, end, screenshot, duration=_SCROLL_DURATION)
        self._log(f"Target chest with its price or sold-out marker was not found after {scrolls} scrolls")
        return False

    def _scan_catalog_view(
        self, after_scroll: bool,
    ) -> tuple[Path, vision.ShopLayout | None, vision.Offer | None]:
        previous_price_bounds = None
        attempts = _SCROLL_SCAN_ATTEMPTS if after_scroll else 1
        for attempt in range(attempts):
            screenshot, frame = self._capture()
            shop = vision.find_shop(frame)
            offer = vision.find_offer(frame, shop) if shop is not None else None
            if offer is not None and offer.sold_out:
                return screenshot, shop, offer

            price = offer.price if offer is not None else None
            final_scan = attempt == attempts - 1
            # During the settling window, wait for the price to stop moving before clicking.
            if price is not None and (final_scan or price.bounds == previous_price_bounds):
                if vision.verify_price(frame, shop, price):
                    return screenshot, shop, offer
            if not final_scan:
                previous_price_bounds = price.bounds if price is not None else None
                self.game.wait(_SCROLL_SCAN_INTERVAL)
        return screenshot, shop, None

    def _buy(self, screenshot: Path, offer: vision.Offer) -> bool:
        assert offer.price is not None
        self.game.click(offer.price.bounds, screenshot)
        self.game.wait(0.4)

        def read_order(frame):
            shop = vision.find_shop(frame)
            current = vision.find_offer(frame, shop) if shop else None
            if current is None:
                return None
            if current.sold_out:
                return (None, 0)
            return vision.read_quick_buy(frame, shop, current)

        order = self._wait_for(read_order)
        if order is None:
            self._report_unverified_order(self._capture()[1], "Remaining quick-buy quantity could not be verified")
            return False
        bounds, quantity = order[1]
        if bounds is None:
            self._log("Chest sold out after the first purchase")
            return True
        self.game.click(bounds, order[0])
        self.game.wait(0.45)

        def sold_out(frame):
            shop = vision.find_shop(frame)
            current = vision.find_offer(frame, shop) if shop else None
            return current is not None and current.sold_out

        if self._wait_for(sold_out) is None:
            self._report_unverified_order(self._capture()[1], f"Could not verify x{quantity} purchase")
            return False
        self._log(f"Bought the remaining {quantity} chest(s). Offer sold out")
        return True

    def _report_unverified_order(self, frame, reason: str) -> None:
        self._log("The game rejected the purchase" if vision.purchase_rejected(frame) else reason)

    def _close_shop(self) -> bool:
        for _ in range(3):
            screenshot, frame = self._capture()
            shop = vision.find_shop(frame)
            if shop is None:
                return self._state(screenshot) in (ScreenState.CITY, ScreenState.WORLD_MAP)
            offer = vision.find_offer(frame, shop)
            if offer is not None and vision.find_quick_buy_popup(frame, shop, offer) is not None:
                self.game.click(shop.header.bounds, screenshot)
            elif (close := vision.find_close(frame, shop)) is not None:
                self.game.click(close.bounds, screenshot)
            else:
                return False
            self.game.wait(0.4)
        return False

    def _recover_navigation(self, *, require_city: bool = False) -> bool:
        # Use only known navigation or close controls. A generic confirmation
        # button may still be part of a purchase.
        for attempt in range(4):
            screenshot, frame = self._capture()
            shop = vision.find_shop(frame)
            state = self._state(screenshot) if shop is None else None
            if state is ScreenState.CITY or (state is ScreenState.WORLD_MAP and not require_city):
                return True
            if attempt == 3:
                break
            if state is ScreenState.WORLD_MAP:
                control = locate_view_toggle(self.detector, screenshot)
            elif shop is not None and (close := vision.find_close(frame, shop)) is not None:
                control = ("VIP Shop X", close)
            else:
                control = locate_unknown_menu_control(self.detector, screenshot)
                if control is not None:
                    self._log(f"Unexpected screen: tapping the {control[0]} and checking navigation again")
            if control is not None:
                self.game.click(control[1].bounds, screenshot)
            self.game.wait(0.4)
        return False

    def _capture(self):
        screenshot = self.game.screenshot()
        frame = load_color_frame(screenshot)
        if frame is None:
            raise FileNotFoundError(f"Could not read screenshot: {screenshot}")
        self._last_capture = screenshot
        return screenshot, frame

    def _wait_for(self, read):
        for attempt in range(_SCAN_ATTEMPTS):
            screenshot, frame = self._capture()
            result = read(frame)
            if result:
                return screenshot, result
            if attempt < _SCAN_ATTEMPTS - 1:
                self.game.wait(0.25)
        return None

    def _state(self, screenshot: Path) -> ScreenState:
        return self.detector.detect(screenshot, read_account=False, resource_details=frozenset()).state

    def _log(self, message: str) -> None:
        self.log(f"[VIP Shop] {message}")

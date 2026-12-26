"""Open the hospital healing dialog, check its cost, and heal affordable troops."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

import cv2

from rok_automation.game.console import safe_print
from rok_automation.game.error_screenshots import report_failure, save_diagnostic_screenshot
from rok_automation.game.interface import GameInterface
from rok_automation.logic.resource_selector import Resource, format_resource_amount
from rok_automation.vision.hospital_healing import (
    TroopHealingScreen,
    locate_hospital_healing,
    locate_troop_healing_screen,
    read_healing_duration,
    read_hospital_countdowns,
    read_troop_healing_cost,
)
from rok_automation.vision.screen import ScreenDetector, ScreenState, TemplateHit, load_color_frame


AUTO_HEAL_TROOPS = "Automatic Troop Healing"
_ACTION_ERRORS = (OSError, RuntimeError, ValueError, cv2.error)
_DIALOG_WAIT_SECONDS = 0.6
_DIALOG_POLL_ATTEMPTS = 4
_DIALOG_POLL_INTERVAL = 0.35
_HEALING_POLL_ATTEMPTS = 6
_HEALING_POLL_INTERVAL = 0.55
_CLOSE_WAIT_SECONDS = 0.45


@dataclass(frozen=True)
class TroopHealResult:
    status: Literal["healed", "failed", "unverified", "in_progress"]
    reason: str = ""
    costs: dict[Resource, int] | None = None

    @property
    def healed(self) -> bool:
        return self.status == "healed"


class TroopHealer:
    """Handle one detected hospital red-cross marker in the City."""

    def __init__(
        self,
        game: GameInterface,
        detector: ScreenDetector | None = None,
        *,
        log: Callable[[str], None] = safe_print,
        read_stockpiles: Callable[[Path], dict[Resource, int | None]] | None = None,
    ) -> None:
        self.game = game
        self.detector = detector if detector is not None else ScreenDetector()
        self.log = log
        self._read_stockpiles = read_stockpiles

    def heal(self, screenshot: Path | None = None) -> TroopHealResult:
        city_shot = screenshot
        opened = None
        heal_attempted = False
        try:
            if city_shot is None:
                city_shot = self.game.screenshot()
            hit = locate_hospital_healing(city_shot)
            if hit is None:
                return self._fail("hospital healing icon is no longer visible", city_shot)
            city_frame = load_color_frame(city_shot)
            if city_frame is None:
                raise FileNotFoundError(f"Could not read screenshot: {city_shot}")
            stockpiles = self._read_stockpiles(city_shot) if self._read_stockpiles is not None else {}
            self.game.click(hit.bounds, city_shot)
            self.game.wait(_DIALOG_WAIT_SECONDS)

            opened = self._wait_for_healing_screen()
            if opened is None:
                return self._fail("troop healing dialog did not open", city_shot)
            healing_shot, controls = opened
            # Native capture reuses the same path. Save the dialog before polling or closing it.
            save_diagnostic_screenshot(
                self.game, "troop healing screen", screenshot=healing_shot,
                log=self.log, log_prefix="[Troop Healing]",
            )

            if controls.in_progress:
                self._log("Troop healing is already in progress")
                self._close_dialog(healing_shot, controls)
                return TroopHealResult("in_progress")
            if controls.confirm is None:
                self._close_dialog(healing_shot, controls)
                return self._fail("timed Heal button was unavailable")
            frame = load_color_frame(healing_shot)
            if frame is None:
                raise FileNotFoundError(f"Could not read screenshot: {healing_shot}")
            costs = read_troop_healing_cost(frame)
            if costs is None:
                self._close_dialog(healing_shot, controls)
                return self._fail("could not read the troop healing cost")
            self._log(
                "Troop healing cost: "
                + ", ".join(
                    f"{resource.value} {format_resource_amount(costs[resource])}"
                    for resource in Resource
                )
            )

            unaffordable = []
            unreadable = []
            for resource, cost in costs.items():
                if cost == 0:
                    continue
                amount = stockpiles.get(resource)
                if amount is None:
                    unreadable.append(resource.value)
                elif amount < cost:
                    unaffordable.append(
                        f"{resource.value} needs {format_resource_amount(cost)} "
                        f"but has {format_resource_amount(amount)}"
                    )
            if unreadable:
                self._close_dialog(healing_shot, controls)
                return self._fail(f"could not read stockpiles for {', '.join(unreadable)}")
            if unaffordable:
                self._close_dialog(healing_shot, controls)
                reason = f"not enough resources to heal troops ({', '.join(unaffordable)})"
                self._log(f"Skipping troop healing: {reason}")
                return TroopHealResult("failed", reason)

            original_timers = read_hospital_countdowns(city_frame, hit)
            expected_duration = read_healing_duration(frame, controls.confirm)
            self._log("Tapping timed Heal")
            heal_attempted = True
            self.game.click(controls.confirm.bounds, healing_shot)
            if self._wait_for_healing_start(hit, original_timers, expected_duration):
                self._log("Troop healing started successfully")
                return TroopHealResult("healed", costs=costs)
            return self._unverified("no active healing dialog or matching hospital countdown was detected")
        except _ACTION_ERRORS as exc:
            if opened is not None:
                try:
                    current = self.game.screenshot()
                    if heal_attempted:
                        self._save_healing_check(current)
                    if (controls := locate_troop_healing_screen(current)) is not None:
                        self._close_dialog(current, controls)
                except _ACTION_ERRORS as cleanup_error:
                    self._log(f"Could not check the healing dialog after the failure: {cleanup_error}")
            if heal_attempted:
                return self._unverified(str(exc))
            return self._fail(str(exc), city_shot if opened is None else None)

    def _wait_for_healing_screen(self) -> tuple[Path, TroopHealingScreen] | None:
        for attempt in range(_DIALOG_POLL_ATTEMPTS):
            screenshot = self.game.screenshot()
            controls = locate_troop_healing_screen(screenshot)
            if controls is not None:
                return screenshot, controls
            if attempt < _DIALOG_POLL_ATTEMPTS - 1:
                self.game.wait(_DIALOG_POLL_INTERVAL)
        return None

    def _wait_for_healing_start(
        self, marker: TemplateHit, original_timers: dict[tuple[int, int], int], duration: int | None,
    ) -> bool:
        started = time.monotonic()
        previous_timers: dict[tuple[int, int], int] = {}
        tolerance = max(5, marker.bounds[3] // 2)

        def nearby(a: tuple[int, int], b: tuple[int, int]) -> bool:
            return abs(a[0] - b[0]) <= tolerance and abs(a[1] - b[1]) <= tolerance

        for _ in range(_HEALING_POLL_ATTEMPTS):
            self.game.wait(_HEALING_POLL_INTERVAL)
            screenshot = self.game.screenshot()
            dialog = locate_troop_healing_screen(screenshot)
            if dialog is not None:
                if dialog.in_progress:
                    self._log("Detected Tăng tốc on the hospital dialog")
                    self._close_dialog(screenshot, dialog)
                    return True
                continue
            if self.detector.detect(
                screenshot, read_account=False, candidate_states={ScreenState.CITY},
            ).state is not ScreenState.CITY:
                continue
            frame = load_color_frame(screenshot)
            if frame is None:
                continue
            timers = read_hospital_countdowns(frame, marker)
            for center, seconds in timers.items():
                if seconds <= 0 or any(nearby(center, old) for old in original_timers):
                    continue
                elapsed = time.monotonic() - started
                if duration is not None and 0 <= duration - seconds <= elapsed + 3:
                    return True
                if duration is None and any(
                    nearby(center, old) and 0 < prior - seconds <= elapsed + 3
                    for old, prior in previous_timers.items()
                ):
                    return True
            previous_timers = timers
        self._save_healing_check(screenshot)
        if dialog is not None:
            self._close_dialog(screenshot, dialog)
        return False

    def _save_healing_check(self, screenshot: Path) -> None:
        save_diagnostic_screenshot(
            self.game, "troop heal unverified", screenshot=screenshot,
            log=self.log, log_prefix="[Troop Healing]",
        )

    def _unverified(self, reason: str) -> TroopHealResult:
        self._log(f"Could not verify that troop healing started ({reason})")
        return TroopHealResult("unverified", reason)

    def _close_dialog(self, screenshot: Path, controls: TroopHealingScreen) -> None:
        close = controls.close
        if close is None:
            self._log("Healing dialog close button was not found")
            return
        try:
            self.game.click(close.bounds, screenshot)
            self.game.wait(_CLOSE_WAIT_SECONDS)
        except _ACTION_ERRORS as exc:
            self._log(f"Could not close the healing dialog: {exc}")

    def _fail(self, reason: str, screenshot: Path | None = None) -> TroopHealResult:
        self._log(f"Failed to heal troops: {reason}")
        if screenshot is not None:
            report_failure(self.game, "troop heal", screenshot=screenshot, reason=reason, log=self.log)
        return TroopHealResult("failed", reason)

    def _log(self, message: str) -> None:
        self.log(f"[Troop Healing] {message}")

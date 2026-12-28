"""Collect city resources and event pumpkins, and manage the forge queue.

City buildings sometimes hide their ready icons. Zoom out slightly before
scanning and return to City if the gesture opens the world map.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2

from rok_automation.game.console import safe_print
from rok_automation.game.error_screenshots import report_failure
from rok_automation.game.interface import GameInterface
from rok_automation.game.popups import back_out_of_unknown_menu, close_chat, close_mailbox, locate_view_toggle
from rok_automation.game.screen_retry import MIN_SCREEN_SCANS
from rok_automation.vision.event_pumpkin import locate_event_pumpkin
from rok_automation.vision.hospital_healing import locate_hospital_healing
from rok_automation.vision.screen import ScreenDetector, ScreenState, TemplateHit, load_gray_frame


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_CITY_TEMPLATES = _PROJECT_ROOT / "templates" / "city"
COLLECT_CITY_RESOURCES = "Collect City Resources"
AUTO_FORGE_MATERIAL = "Auto Forge Material"
COLLECT_EVENT_PUMPKIN = "Collect Event Pumpkin"

_RESOURCE_TEMPLATES = {
    resource: tuple(_CITY_TEMPLATES / f"resource_{resource.lower()}_{suffix}.png"
                    for suffix in ("icon", "white"))
    for resource in ("Food", "Wood", "Stone", "Gold")
}
_FORGE_ICON_TEMPLATE = _CITY_TEMPLATES / "forge_icon.png"
_FORGE_MATERIALS_BUTTON_TEMPLATE = _CITY_TEMPLATES / "forge_materials_button.png"
_FORGE_MATERIALS_CLOSE_TEMPLATE = _CITY_TEMPLATES / "forge_materials_close.png"
_MATERIAL_TEMPLATES = {
    "leather": _CITY_TEMPLATES / "material_leather.png",
    "iron": _CITY_TEMPLATES / "material_iron.png",
    "wood": _CITY_TEMPLATES / "material_wood.png",
    "bone": _CITY_TEMPLATES / "material_bone.png",
}

# Ready material icons sit higher above the building's tappable area.
_IDLE_FORGE_TAP_OFFSETS = (1.0, 1.4, 0.65)
_READY_FORGE_TAP_OFFSETS = (1.4, 1.0, 0.65)
_MENU_WAIT_SECONDS = 1.0
# Fractions of the canonical frame that avoid the top bar, side controls and
# bottom chat overlay while retaining the visible city buildings.
_RESOURCE_SCAN_AREA = (0.072, 0.143, 0.978, 0.892)
# Keep the lower-left chat feed and its interaction area out of resource clicks.
_CHAT_HUD_RIGHT = 0.45
_CHAT_HUD_TOP = 0.84
# The right commander portrait strip can resemble small material cards.
_FORGE_MATERIAL_SCAN_AREA = (0.072, 0.143, 0.90, 0.892)
_ZOOM_ERRORS = (OSError, RuntimeError, ValueError, cv2.error)


def check_hospital_healing(screenshot: Path, *, log: Callable[[str], None]) -> bool:
    """Return True if the hospital healing bubble is visible in a City frame."""
    try:
        hit = locate_hospital_healing(screenshot)
    except (OSError, ValueError, cv2.error):
        return False
    if hit is None:
        return False
    log("[Troop Healing] Troops need healing")
    return True


def run_event_pumpkin(
    game: GameInterface, detector: ScreenDetector, *, log: Callable[[str], None],
    on_needs_healing: Callable[[], bool | None] | None = None,
) -> bool:
    """Scan one City frame and return whether the check completed."""
    screenshot = None
    try:
        screenshot = game.screenshot()
        screen = detector.detect(screenshot, read_account=False, resource_details=frozenset())
        if screen.state is not ScreenState.CITY:
            raise RuntimeError(f"Expected City, found {screen.state.value}")
        if on_needs_healing is not None and check_hospital_healing(screenshot, log=log):
            if on_needs_healing():
                screenshot = game.screenshot()
                screen = detector.detect(screenshot, read_account=False, resource_details=frozenset())
                if screen.state is not ScreenState.CITY:
                    raise RuntimeError("City View unavailable after troop healing")
        hit = locate_event_pumpkin(screenshot)
        if hit is None:
            log("[Event Pumpkin] Skipped: pumpkin not visible")
            return True
        game.click(hit.bounds, screenshot)
    except (OSError, RuntimeError, ValueError, cv2.error) as exc:
        log(f"[Event Pumpkin] Check failed: {exc}")
        report_failure(game, "event pumpkin", screenshot=screenshot, reason=str(exc), log=log)
        return False
    log("[Event Pumpkin] Tapped the pumpkin marker")
    return True


@dataclass(frozen=True)
class CityZoomResult:
    ready: bool
    screenshot: Path | None
    returned_from_world: bool = False


def prepare_city_zoom(
    game: GameInterface, detector: ScreenDetector, *, log: Callable[[str], None],
) -> CityZoomResult:
    """Send one City pinch and verify the view, returning from World View if needed."""
    screenshot = None
    returned_from_world = False

    def read_view() -> ScreenState:
        nonlocal screenshot
        screenshot = game.screenshot()
        return detector.detect(screenshot, read_account=False, resource_details=frozenset()).state

    def settled_view(*allowed: ScreenState) -> ScreenState:
        previous = None
        for attempt in range(4):
            state = read_view()
            if state in allowed and state is previous:
                return state
            previous = state
            if attempt < 3:
                game.wait(0.25)
        return ScreenState.UNKNOWN

    reason = "Could not verify City before zooming"
    try:
        if read_view() is ScreenState.CITY:
            gesture_error = None
            try:
                game.zoom_out_city()
            except _ZOOM_ERRORS as exc:
                # An input timeout can still deliver the gesture. Check the resulting view.
                gesture_error = str(exc) or type(exc).__name__
            game.wait(0.5)
            state = settled_view(ScreenState.CITY, ScreenState.WORLD_MAP)
            reason = "Could not verify City after zooming"
            if state is ScreenState.WORLD_MAP and screenshot is not None:
                toggle = locate_view_toggle(detector, screenshot)
                if toggle is not None:
                    log("[City] Zoom entered World View; returning to City")
                    game.click(toggle[1].bounds, screenshot)
                    game.wait(0.5)
                    state = settled_view(ScreenState.CITY)
                    returned_from_world = state is ScreenState.CITY
                else:
                    reason = "Could not locate the map/city toggle after zooming"
            if gesture_error is not None:
                reason = f"Could not zoom out: {gesture_error}" + (f". {reason}" if state is not ScreenState.CITY else "")
            elif state is ScreenState.CITY:
                return CityZoomResult(True, screenshot, returned_from_world)
    except _ZOOM_ERRORS as exc:
        reason = f"Could not check or recover City zoom: {exc}"
    log(f"[City] {reason}")
    report_failure(game, "city zoom", screenshot=screenshot, reason=reason, log=log)
    return CityZoomResult(False, screenshot, returned_from_world)


class CityTaskRunner:
    """Perform the enabled city actions once after a farming pass."""

    def __init__(
        self,
        game: GameInterface,
        detector: ScreenDetector,
        *,
        log: Callable[[str], None] = safe_print,
    ) -> None:
        self.game = game
        self.detector = detector
        self.log = log
        self._last_capture: Path | None = None

    def run(
        self,
        *,
        collect_resources: bool,
        forge_material: str | None,
        zoom_out: bool = True,
        on_success: Callable[[str], None] | None = None,
        on_needs_healing: Callable[[], bool | None] | None = None,
    ) -> None:
        """Collect each visible resource type and optionally refill the forge.

        Claim a completed forge output if present, then open the forge and
        select the requested material regardless of output readiness.
        """

        material = (forge_material or "").casefold()
        if material not in _MATERIAL_TEMPLATES:
            material = ""
        if not collect_resources and not material:
            return

        remaining_resources = set(_RESOURCE_TEMPLATES) if collect_resources else set()
        pending = (["city res"] if collect_resources else []) + (["forge"] if material else [])
        self._last_capture = None
        try:
            screenshot, _ = self._capture_without_interruptions(expect_city=True)
            if screenshot is None:
                return
            if not self._is_still_in_city(screenshot):
                self._log("City view changed; skipping city tasks")
                return
            if zoom_out:
                zoom = prepare_city_zoom(self.game, self.detector, log=self._log)
                self._last_capture = zoom.screenshot
                if not zoom.ready or zoom.screenshot is None:
                    self._log("Skipping city tasks after the zoom failed")
                    return
                screenshot = zoom.screenshot
            if on_needs_healing is not None and check_hospital_healing(screenshot, log=self._log):
                on_needs_healing()
            if remaining_resources:
                scan_completed = False
                try:
                    scan_completed = self._collect_visible_resources(remaining_resources)
                    if not scan_completed:
                        return
                finally:
                    pending.remove("city res")
                    collected = len(remaining_resources) < len(_RESOURCE_TEMPLATES)
                    if not scan_completed or not collected:
                        self._report_failure("city res")
                    if collected and on_success is not None:
                        on_success(COLLECT_CITY_RESOURCES)
            if material:
                pending.remove("forge")
                if self._claim_and_start_forge(material):
                    if on_success is not None:
                        on_success(AUTO_FORGE_MATERIAL)
                else:
                    self._log("Forge task could not be started; skipped")

            if remaining_resources:
                self._log("No ready city icon found for " + ", ".join(sorted(remaining_resources)))
        finally:
            for kind in pending:
                self._report_failure(kind)

    def _report_failure(self, kind: str) -> None:
        report_failure(self.game, kind, screenshot=self._last_capture, log=self.log)

    def _scan_resource_markers(
        self, frame, resources: set[str],
    ) -> list[tuple[str, tuple[int, int, int, int]]]:
        """Find all visible ready markers in one screenshot."""
        frame_height, frame_width = frame.shape[:2]
        left, top, right, bottom = (
            round(value * dimension)
            for value, dimension in zip(
                _RESOURCE_SCAN_AREA,
                (frame_width, frame_height, frame_width, frame_height),
            )
        )
        area = frame[top:bottom, left:right]
        chat_right = round(frame_width * _CHAT_HUD_RIGHT) - left
        chat_top = round(frame_height * _CHAT_HUD_TOP) - top
        markers: list[tuple[str, tuple[int, int, int, int]]] = []
        for resource, templates in _RESOURCE_TEMPLATES.items():
            if resource not in resources:
                continue
            search_area = area.copy()
            search_area[chat_top:, :chat_right] = 0
            for _ in range(24):
                hits = [
                    hit for template in templates
                    if (hit := self.detector._locate_in_frame(
                        search_area, template, confidence_threshold=0.82,
                        context_key=f"city-resource-{resource}", maximum_scale=1.35,
                    )) is not None
                ]
                hit = max(hits, key=lambda candidate: candidate.confidence, default=None)
                if hit is None:
                    break
                x, y, width, height = hit.bounds
                bounds = (left + x, top + y, width, height)
                cx, cy = bounds[0] + width / 2, bounds[1] + height / 2
                # Both templates, or different resource templates, can match
                # the same bubble. Keep only one click for each position.
                overlaps_chat = x < chat_right and y + height > chat_top
                if not overlaps_chat and not any(
                    abs(cx - (bx + bw / 2)) < max(width, bw) * 0.7
                    and abs(cy - (by + bh / 2)) < max(height, bh) * 0.7
                    for _, (bx, by, bw, bh) in markers
                ):
                    markers.append((resource, bounds))
                pad = max(8, round(max(width, height) * 0.5))
                search_area[max(0, y - pad):y + height + pad,
                            max(0, x - pad):x + width + pad] = 0
        return markers

    def _capture_without_interruptions(self, *, expect_city: bool = False) -> tuple[Path | None, bool]:
        """Close an accidental game overlay and capture the view underneath."""
        candidates = {ScreenState.CHAT, ScreenState.MAILBOX}
        if expect_city:
            candidates.update({ScreenState.CITY, ScreenState.WORLD_MAP})
        for attempt in range(4):
            screenshot = self.game.screenshot()
            self._last_capture = screenshot
            detection = self.detector.detect(
                screenshot, read_account=False,
                candidate_states=candidates,
            )
            if expect_city and detection.state is ScreenState.UNKNOWN and attempt < 3:
                if back_out_of_unknown_menu(self.game, self.detector, screenshot, log=self._log):
                    continue
            if detection.state not in {ScreenState.CHAT, ScreenState.MAILBOX}:
                return screenshot, attempt > 0
            if attempt == 3:
                break
            if detection.state is ScreenState.CHAT:
                close_chat(self.game, screenshot, detection, log=self._log)
            elif not close_mailbox(self.game, self.detector, screenshot, log=self._log):
                self.game.wait(0.25)
        self._log(f"{detection.state.value.capitalize()} stayed open; stopping city tasks")
        return None, True

    def _collect_visible_resources(self, remaining_resources: set[str]) -> bool:
        resources = set(remaining_resources)
        screenshot, _ = self._capture_without_interruptions(expect_city=True)
        # An overlay interruption on the double-check gets one fresh scan.
        for pass_number in (1, 2, 3):
            if screenshot is None:
                return False
            frame = load_gray_frame(screenshot)
            if frame is None:
                self._log("Could not read the city view; skipping resource collection")
                return True
            markers = self._scan_resource_markers(frame, resources)
            if pass_number == 2:
                self._log(f"Double-check found {len(markers)} remaining resource marker(s)")
            for resource, bounds in markers:
                self.game.click(bounds, screenshot)
                remaining_resources.discard(resource)
            if markers:
                self._log(f"Clicked {len(markers)} resource marker(s) on pass {pass_number}")
            elif pass_number >= 2:
                break
            self.game.wait(0.50)
            screenshot, recovered = self._capture_without_interruptions(expect_city=True)
            if screenshot is None:
                return False
            if pass_number >= 2 and not recovered:
                break
        return True

    def _locate_forge_material(self, frame, template: Path, kind: str):
        """Find a material inside an overhead bubble, excluding recipe labels."""
        frame_height, frame_width = frame.shape[:2]
        left, top, right, bottom = (
            round(value * dimension)
            for value, dimension in zip(
                _FORGE_MATERIAL_SCAN_AREA,
                (frame_width, frame_height, frame_width, frame_height),
            )
        )
        area = frame[top:bottom, left:right].copy()
        for _ in range(8):
            hit = self.detector._locate_in_frame(
                area, template, confidence_threshold=0.70,
                context_key=f"forge-overhead-{kind}",
                minimum_scale=0.15, refine_scale=True,
            )
            if hit is None:
                return None
            x, y, width, height = hit.bounds
            # Menu templates contain the material card, not the surrounding
            # white speech bubble. Recipe labels have no white base below them.
            pad = round(width * 0.25)
            base_left = max(0, x - pad)
            base = area[y + height:y + height + round(width * 0.6),
                        base_left:x + width + pad] >= 200
            # Stacked reward cards obscure more of the white bubble base.
            if base.size and base.mean() >= 0.15:
                # Weaker matches need the bright rim across the card's width.
                rim = base[:, x - base_left:x - base_left + width]
                if hit.confidence >= 0.80 or rim.mean(axis=1).max() >= 0.80:
                    return TemplateHit(hit.confidence, (left + x, top + y, width, height))
            area[y:y + height, x:x + width] = 0
        return None

    def _find_forge_marker(self, screenshot: Path, frame) -> tuple[str, TemplateHit] | None:
        # Output can be any material, independent of the next requested recipe.
        idle = self.detector.locate_template(
            screenshot, _FORGE_ICON_TEMPLATE, confidence_threshold=0.72,
            context_key="forge-overhead-idle", minimum_scale=0.15, refine_scale=True,
        )
        if idle is not None:
            return "idle", idle
        hits = [
            (kind, hit) for kind, template in _MATERIAL_TEMPLATES.items()
            if (hit := self._locate_forge_material(frame, template, kind)) is not None
        ]
        return max(hits, key=lambda candidate: candidate[1].confidence, default=None)

    def _open_forge(self) -> tuple[Path, TemplateHit] | None:
        screenshot, _ = self._capture_without_interruptions(expect_city=True)
        if screenshot is None:
            return None
        taps = 0
        for attempt in range(1, len(_IDLE_FORGE_TAP_OFFSETS) + 1):
            if attempt > 1:
                self.game.wait(0.35)
                screenshot, _ = self._capture_without_interruptions(expect_city=True)
                if screenshot is None or not self._is_still_in_city(screenshot):
                    self._log("City view unavailable; stopping forge retries")
                    return None

            frame = load_gray_frame(screenshot)
            if frame is None:
                self._log(f"Forge attempt {attempt}: could not read the city view")
                continue
            marker = self._find_forge_marker(screenshot, frame)
            if marker is None:
                self._log(f"Forge attempt {attempt}: no forge marker visible")
                continue

            kind, icon = marker
            x, y, width, height = icon.bounds
            frame_height, frame_width = frame.shape[:2]
            click_x = round(x + width / 2)
            target_height = height if kind == "idle" else max(width, height)
            offsets = _IDLE_FORGE_TAP_OFFSETS if kind == "idle" else _READY_FORGE_TAP_OFFSETS
            click_y = round(y + target_height * (1 + offsets[taps]))
            if not (0 <= click_x < frame_width and 0 <= click_y < frame_height):
                self._log(f"Forge attempt {attempt}: target is outside the city view")
                continue

            forge_bounds = (click_x, click_y, 1, 1)
            self.game.click(forge_bounds, screenshot)
            taps += 1
            button = None
            if kind != "idle":
                self.game.wait(_MENU_WAIT_SECONDS)
                screenshot, interrupted = self._capture_without_interruptions()
                if screenshot is None:
                    return None
                if interrupted:
                    continue
                # The first tap can open the forge if the output has already cleared.
                button = self._locate_menu_control(
                    screenshot, _FORGE_MATERIALS_BUTTON_TEMPLATE, "forge-materials-button",
                )
                if button is None:
                    self.game.click(forge_bounds, screenshot)
            if button is None:
                self.game.wait(_MENU_WAIT_SECONDS)
                screenshot, button = self._wait_for_menu_control(
                    _FORGE_MATERIALS_BUTTON_TEMPLATE, context_key="forge-materials-button",
                )
            if button is not None:
                self._log("Opened forge building")
                return screenshot, button
            self._log(f"Forge attempt {attempt}: Materials button missing after {kind} marker tap at ({click_x}, {click_y})")
        return None

    def _claim_and_start_forge(self, material: str) -> bool:
        """Claim any completed output and select the requested material."""
        completed = False
        dismiss_on_failure = False
        try:
            opened = self._open_forge()
            if opened is None:
                return False
            screenshot, materials_button = opened
            self.game.click(materials_button.bounds, screenshot)
            self.game.wait(_MENU_WAIT_SECONDS)

            screenshot, material_hit = self._wait_for_menu_control(
                _MATERIAL_TEMPLATES[material],
                context_key=f"forge-material-{material}",
            )
            if material_hit is None:
                self._log(f"Could not find the {material} material card; skipped")
                dismiss_on_failure = True
                return False
            for selection in range(5):
                self.game.click(material_hit.bounds, screenshot)
                if selection < 4:
                    self.game.wait(0.08)
            self.game.wait(0.50)
            self._dismiss_material_menu()
            self._log(f"Selected forge material five times: {material.title()}")
            completed = True
            return True
        finally:
            if not completed:
                self._report_failure("forge")
            if dismiss_on_failure:
                self._dismiss_material_menu()

    def _wait_for_menu_control(self, template: Path, *, context_key: str):
        for _scan in range(MIN_SCREEN_SCANS):
            screenshot, _ = self._capture_without_interruptions()
            if screenshot is None:
                return None, None
            hit = self._locate_menu_control(screenshot, template, context_key)
            if hit is not None:
                return screenshot, hit
            self.game.wait(0.25)
        return screenshot, None

    def _locate_menu_control(self, screenshot: Path, template: Path, context_key: str) -> TemplateHit | None:
        return self.detector.locate_template(
            screenshot, template, confidence_threshold=0.64, context_key=context_key,
        )

    def _dismiss_material_menu(self) -> None:
        """Close the material dialog when choosing a card leaves it open."""

        screenshot, _ = self._capture_without_interruptions()
        if screenshot is None:
            return
        close = self.detector.locate_template(
            screenshot,
            _FORGE_MATERIALS_CLOSE_TEMPLATE,
            confidence_threshold=0.64,
            context_key="forge-materials-close",
        )
        if close is None:
            return
        self.game.click(close.bounds, screenshot)
        self.game.wait(0.35)

    def _is_still_in_city(self, screenshot: Path) -> bool:
        detection = self.detector.detect(
            screenshot,
            read_account=False,
            candidate_states={ScreenState.CITY, ScreenState.WORLD_MAP, ScreenState.MAILBOX},
            context_key="city-tasks",
        )
        return detection.state is ScreenState.CITY

    def _log(self, message: str) -> None:
        self.log(f"[City Tasks] {message}")

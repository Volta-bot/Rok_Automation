"""Tap the Alliance Help handshake on the current game view."""

from pathlib import Path
from typing import Callable

import cv2

from rok_automation.game.error_screenshots import report_failure
from rok_automation.game.interface import GameInterface
from rok_automation.vision.screen import ScreenDetector, ScreenState


_HANDSHAKE_TEMPLATE = Path(__file__).resolve().parents[2] / "templates/alliance/alliance_help_handshake.png"
_SUPPORTED_VIEWS = {ScreenState.CITY, ScreenState.WORLD_MAP}


def run_alliance_help(
    game: GameInterface,
    detector: ScreenDetector,
    *,
    log: Callable[[str], None],
    allow_world_map: bool = False,
) -> bool:
    """Verify the current frame, then click the visible handshake once."""
    try:
        screenshot = game.screenshot()
        screen = detector.detect(screenshot, read_account=False, resource_details=frozenset())
        supported = screen.state in _SUPPORTED_VIEWS if allow_world_map else screen.state is ScreenState.CITY
        if not supported:
            report_failure(game, "alliance help", screenshot=screenshot, reason=f"Unexpected {screen.state.value} view", log=log)
            log(f"[Alliance Help] Skipped on {screen.state.value}")
            return False

        hit = detector.locate_template(
            screenshot, _HANDSHAKE_TEMPLATE, confidence_threshold=0.85, minimum_scale=0.60,
        )
        if hit is None:
            log("[Alliance Help] Skipped: handshake not visible")
            return False

        game.click(hit.bounds, screenshot)
    except cv2.error as exc:
        raise RuntimeError(f"Could not process the Alliance Help frame: {exc}") from exc
    log(f"[Alliance Help] Tapped handshake in {screen.state.value} (match={hit.confidence:.3f})")
    return True

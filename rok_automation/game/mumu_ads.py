"""Clear confirmed MuMu ads before an automation action reads the screen."""

from collections.abc import Callable

from rok_automation.game.adb import AdbError
from rok_automation.vision.image_pixels import Frame
from rok_automation.vision.mumu_ads import locate_mumu_ad_close

_MAX_CLOSE_ATTEMPTS = 3


def capture_without_mumu_ad(
    capture: Callable[[], Frame],
    tap: Callable[[int, int], None],
    wait: Callable[[float], None],
    log: Callable[[str], None] | None = None,
) -> Frame:
    """Tap only a verified X and return a fresh frame after it disappears."""
    for attempt in range(_MAX_CLOSE_ATTEMPTS + 1):
        frame = capture()
        close = locate_mumu_ad_close(frame)
        if close is None:
            return frame
        if attempt == _MAX_CLOSE_ATTEMPTS:
            break
        if log is not None:
            log("MuMu ad detected. Closing it with the X.")
        tap(*close)
        wait(0.5)
    raise AdbError("The MuMu ad is still open after three verified close attempts.")

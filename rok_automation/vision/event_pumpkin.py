"""Recognize the moving event pumpkin marker in a City frame."""

from pathlib import Path

from rok_automation.vision.screen import ScreenDetector, TemplateHit, load_gray_frame


_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates" / "city"
_PUMPKIN_TEMPLATES = (
    _TEMPLATE_DIR / "event_pumpkin_white.png",
    _TEMPLATE_DIR / "event_pumpkin_gold.png",
)


def locate_event_pumpkin(screenshot: Path) -> TemplateHit | None:
    frame = load_gray_frame(screenshot)
    if frame is None:
        raise FileNotFoundError(f"Could not read screenshot: {screenshot}")
    hits = (
        ScreenDetector._locate_in_frame(
            frame, template, confidence_threshold=0.86,
            minimum_scale=0.60, maximum_scale=1.60,
        )
        for template in _PUMPKIN_TEMPLATES
    )
    return max((hit for hit in hits if hit is not None), key=lambda hit: hit.confidence, default=None)

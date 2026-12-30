"""Recognize the building, catalog, and controls for the VIP blueprint chest."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import cv2

from rok_automation.vision.account_label import read_text_region, run_ocr
from rok_automation.vision.feature_pixels import native_feature_pixels, pixel_mask
from rok_automation.vision.image_pixels import to_grayscale
from rok_automation.vision.screen import TemplateHit, _load_gray_template


_TEMPLATES = Path(__file__).resolve().parents[2] / "templates" / "city" / "vip_shop"
_BUILDING_POPUP_TITLE = _TEMPLATES / "building_popup_title.png"
_FLOATING_BADGE = _TEMPLATES / "floating_badge.png"
_BADGE_SHOP_ROOF = _TEMPLATES / "badge_shop_roof.png"
_BADGE_SCALES = tuple(step / 100 for step in range(29, 56, 2))
_BUILDINGS = tuple(sorted(path for path in _TEMPLATES.glob("building_*.png") if path != _BUILDING_POPUP_TITLE))
# Trees and neighboring buildings can cover parts of a shop in a dense city.
_BUILDING_MIN_CONFIDENCE = 0.64
# The tighter Maya crop also resembles parts of other city buildings at low scores.
_BUILDING_CONFIDENCE_OVERRIDES = {"building_maya_in_city.png": 0.75}
_CITY_SCALES = (0.65, 0.75, 0.85, 0.90, 0.95, 1.0, 1.05, 1.10, 1.20, 1.30, 1.40, 1.45, 1.50)
# The live panel can occupy 88% of the reference crop's scale.
_SHOP_SCALES = (1.0, 0.88, *(step / 100 for step in range(75, 121, 2)))
Bounds = tuple[int, int, int, int]


def _find(
    frame, template: Path, area: Bounds, scales: tuple[float, ...], *, threshold: float = 0.86,
) -> TemplateHit | None:
    height, width = frame.shape[:2]
    x, y, w, h = area
    left, top = max(0, x), max(0, y)
    roi = frame[top:min(height, y + h), left:min(width, x + w)]
    if roi.size == 0 or y + h <= 0 or x + w <= 0:
        return None
    roi = to_grayscale(roi)
    native = native_feature_pixels()
    matcher = native.FrameMatcher(roi) if native is not None else None
    image = _load_gray_template(template)
    best = None
    candidates = []
    for scale in scales:
        tw, th = round(image.shape[1] * scale), round(image.shape[0] * scale)
        if tw > roi.shape[1] or th > roi.shape[0]:
            continue
        scaled = image if scale == 1.0 else cv2.resize(image, (tw, th), interpolation=cv2.INTER_LINEAR)
        if matcher is None:
            scores = cv2.matchTemplate(roi, scaled, cv2.TM_CCOEFF_NORMED)
            _, score, _, (px, py) = cv2.minMaxLoc(scores)
        else:
            score, (px, py) = matcher.strongest_match(scaled)
        if score < threshold:
            continue
        hit = TemplateHit(score, (left + px, top + py, tw, th))
        candidates.append(hit)
        if best is None or score > best.confidence:
            best = hit
        # Remove overlapping placements and check for a second credible control.
        if matcher is None:
            scores[max(0, py - th + 1):py + th, max(0, px - tw + 1):px + tw] = -1
            _, score, _, (px, py) = cv2.minMaxLoc(scores)
        else:
            score, (px, py) = matcher.strongest_separate_match(scaled, (px, py))
        if score >= threshold:
            candidates.append(TemplateHit(score, (left + px, top + py, tw, th)))
    if best is None or any(_separate(best, hit) and hit.confidence >= best.confidence - 0.04
                           for hit in candidates):
        return None
    return best


def _separate(first: TemplateHit, second: TemplateHit) -> bool:
    x, y, w, h = first.bounds
    sx, sy, sw, sh = second.bounds
    return abs(x + w / 2 - sx - sw / 2) >= max(w, sw) / 2 or (
        abs(y + h / 2 - sy - sh / 2) >= max(h, sh) / 2
    )


def find_building(frame) -> TemplateHit | None:
    height, width = frame.shape[:2]
    # The slight zoom can leave a building flush with the bottom of the map.
    area = (round(width * 0.04), round(height * 0.12), round(width * 0.93), round(height * 0.88))
    hits = [
        hit for template in _BUILDINGS
        if (hit := _find(
            frame, template, area, _CITY_SCALES,
            threshold=_BUILDING_CONFIDENCE_OVERRIDES.get(template.name, _BUILDING_MIN_CONFIDENCE),
        )) is not None
    ]
    best = max(hits, key=lambda hit: hit.confidence, default=None)
    if best is None or any(_separate(best, hit) for hit in hits):
        return None
    return best


def find_badged_building(frame) -> TemplateHit | None:
    height, width = frame.shape[:2]
    # Avoid the HUD VIP shield, event carousel, and controls on the sides.
    playfield = (round(width * 0.11), round(height * 0.14), round(width * 0.78), round(height * 0.72))
    badge = _find(frame, _FLOATING_BADGE, playfield, _BADGE_SCALES, threshold=0.86)
    if badge is None:
        return None
    scale = badge.bounds[2] / 37
    below = _near(badge, scale, -18, 34, 73, 65)
    # Confirm the roof below the badge to keep the tap off the badge itself.
    return _find(frame, _BADGE_SHOP_ROOF, below, (scale * 0.95, scale, scale * 1.05), threshold=0.84)


def is_close_city_view(frame) -> bool:
    height, width = frame.shape[:2]
    playfield = (round(width * 0.11), round(height * 0.15), round(width * 0.79), round(height * 0.68))
    # Require two distinct landmarks at the large scale seen in close City views.
    # A different city skin or an obscured landmark is inconclusive.
    return all(
        _find(frame, _TEMPLATES / name, playfield, (0.96, 1.0, 1.04, 1.08), threshold=0.88) is not None
        for name in ("close_zoom_roof.png", "close_zoom_monument.png")
    )


def find_selected_entry(frame) -> TemplateHit | None:
    height, width = frame.shape[:2]
    title = _find(frame, _BUILDING_POPUP_TITLE, (0, 0, width, height),
                  (1.0, 0.90, 0.95, 1.05, 1.10), threshold=0.90)
    if title is None:
        return None
    scale = title.bounds[2] / 101
    button_area = _near(title, scale, -16, 102, 136, 112)
    return _find(frame, _TEMPLATES / "entry_button.png", button_area, _CITY_SCALES, threshold=0.80)


@dataclass(frozen=True)
class ShopLayout:
    header: TemplateHit

    @property
    def scale(self) -> float:
        return self.header.bounds[2] / 219

    def area(self, x: int, y: int, w: int, h: int) -> Bounds:
        left, top, _, _ = self.header.bounds
        return (
            left + round((x - 441) * self.scale),
            top + round((y - 11) * self.scale),
            round(w * self.scale),
            round(h * self.scale),
        )

    @property
    def catalog(self) -> Bounds:
        return self.area(32, 112, 711, 538)

    @property
    def scales(self) -> tuple[float, ...]:
        return (self.scale, self.scale * 0.97, self.scale * 1.03)


def find_shop(frame) -> ShopLayout | None:
    height, width = frame.shape[:2]
    area = (width // 4, 0, width // 2, height // 5)
    hit = _find(frame, _TEMPLATES / "header.png", area, _SHOP_SCALES)
    return ShopLayout(hit) if hit else None


def find_close(frame, shop: ShopLayout) -> TemplateHit | None:
    return _find(frame, _TEMPLATES / "close.png", shop.area(1024, -6, 82, 70), shop.scales)


@dataclass(frozen=True)
class Offer:
    title: TemplateHit
    price: TemplateHit | None
    sold_out: bool


def _near(anchor: TemplateHit, scale: float, x: int, y: int, w: int, h: int) -> Bounds:
    left, top, _, _ = anchor.bounds
    return (left + round(x * scale), top + round(y * scale), round(w * scale), round(h * scale))


def find_offer(frame, shop: ShopLayout) -> Offer | None:
    # Both tiers can share the same name, even after the price disappears.
    artwork = _find(frame, _TEMPLATES / "offer_art.png", shop.catalog, shop.scales, threshold=0.86)
    if artwork is None or not _is_blue_tier(frame, shop, artwork):
        return None
    title_area = _near(artwork, shop.scale, 103, -30, 206, 65)
    title = _find(frame, _TEMPLATES / "offer_title.png", title_area, shop.scales, threshold=0.90)
    if title is None:
        return None
    price_area = _near(title, shop.scale, 5, 66, 171, 66)
    sold_out_area = _near(title, shop.scale, 7, 86, 172, 47)
    price = _find(frame, _TEMPLATES / "food_price.png", price_area, shop.scales, threshold=0.90)
    sold_out = _find(frame, _TEMPLATES / "sold_out.png", sold_out_area, shop.scales)
    return Offer(title, price if sold_out is None else None, sold_out is not None and price is None)


def _is_blue_tier(frame, shop: ShopLayout, artwork: TemplateHit) -> bool:
    if frame.ndim != 3:
        return False
    # Sample the colored tile above and to the right of the chest, outside
    # the discount ribbon and the quick-buy popup.
    x, y, w, h = _near(artwork, shop.scale, 68, 0, 15, 11)
    height, width = frame.shape[:2]
    if x < 0 or y < 0 or x + w > width or y + h > height:
        return False
    blue = pixel_mask(frame[y:y + h, x:x + w], (86, 110, 52), (120, 255, 255), hsv=True)
    return cv2.countNonZero(blue) >= w * h * 0.72


def find_quick_buy_popup(frame, shop: ShopLayout, offer: Offer) -> TemplateHit | None:
    tip_area = _near(offer.title, shop.scale, -35, 76, 52, 51)
    return _find(frame, _TEMPLATES / "quick_buy_tip.png", tip_area, shop.scales, threshold=0.82)


def verify_price(frame, shop: ShopLayout, price: TemplateHit) -> bool:
    icon_area = _near(price, shop.scale, 4, 4, 38, 42)
    if _find(frame, _TEMPLATES / "food_icon.png", icon_area, shop.scales) is None:
        return False
    amount_area = _near(price, shop.scale, 34, 6, 105, 35)
    return re.fullmatch(r"20[., ]?000", _read_line(frame, amount_area)) is not None


def _read_line(frame, area: Bounds) -> str:
    x, y, w, h = area
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > frame.shape[1] or y + h > frame.shape[0]:
        return ""
    enlarged = cv2.resize(frame[y:y + h, x:x + w], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    color = cv2.cvtColor(enlarged, cv2.COLOR_GRAY2BGR) if enlarged.ndim == 2 else enlarged
    result = run_ocr(color, detect_text=False)
    if result.txts and result.scores and result.scores[0] >= 0.80:
        return result.txts[0].casefold().strip()
    return ""


def _unaccent(text: str) -> str:
    return "".join(character for character in unicodedata.normalize("NFD", text)
                   if unicodedata.category(character) != "Mn").replace("đ", "d")


def read_quick_buy(frame, shop: ShopLayout, offer: Offer) -> tuple[Bounds, int] | None:
    if offer.price is None:
        return None
    popup = find_quick_buy_popup(frame, shop, offer)
    if popup is None:
        return None
    stock_text = _read_line(frame, _near(offer.title, shop.scale, 0, 43, 193, 32))
    stock = re.fullmatch(r"ton\s*kho\s*[:.]?\s*(\d+)", _unaccent(stock_text))
    if stock is None:
        # The counter stays legible when OCR misses letters in the stock label.
        stock_digits = _read_line(frame, _near(offer.title, shop.scale, 124, 43, 46, 32))
        stock = re.fullmatch(r"(\d+)", stock_digits)
    if stock is None or int(stock[1]) <= 0:
        return None
    quantity = int(stock[1])
    matches = []
    for offset in (-117, -253):
        button = _near(popup, shop.scale, offset, -6, 109, 43)
        label = re.fullmatch(r"[x×]\s*(\d+)", _read_line(frame, button))
        if label and int(label[1]) == quantity:
            matches.append(button)
    return (matches[0], quantity) if len(matches) == 1 else None


def purchase_rejected(frame) -> bool:
    height, width = frame.shape[:2]
    lines = read_text_region(frame, (width // 4, height // 4, width // 2, height // 2), upscale=1)
    text = _unaccent(" ".join(lines).casefold())
    return any(message in text for message in ("khong du tai nguyen", "mua that bai", "khong the mua"))

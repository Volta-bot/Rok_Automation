import importlib
import os
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from rok_automation.vision import feature_pixels
from rok_automation.vision.green_route import detect_green_incoming_route
from rok_automation.automation.account_switcher import AccountSwitcher


try:
    native = importlib.import_module("_rok_vision._rok_vision")
except ImportError:
    native = None


@unittest.skipUnless(hasattr(native, "external_contours"), "requires the native feature detectors")
class NativeFeaturePixelTests(unittest.TestCase):
    def test_color_match_preserves_each_channel_and_padded_crop_bounds(self):
        rng = np.random.default_rng(38)
        for shape in ((36, 90, 3), (130, 330, 3)):
            frame = rng.integers(0, 256, shape, dtype=np.uint8)[:, 1::2]
            template = frame[8:29, 4:32].copy()
            template[7:9, 3:17, 2] = 0
            reference = cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED)
            _, score, _, bounds = cv2.minMaxLoc(reference)
            actual_score, actual_bounds = native.ColorFrameMatcher(frame).strongest_match(template)
            self.assertEqual(actual_bounds, bounds)
            self.assertAlmostEqual(actual_score, score, delta=0.00003)

    def test_vip_separate_peak_excludes_overlapping_matches_and_retains_a_second_control(self):
        frame = np.zeros((150, 230), dtype=np.uint8)
        template = np.random.default_rng(43).integers(0, 256, (24, 36), dtype=np.uint8)
        frame[13:37, 33:69] = template
        frame[74:98, 126:162] = template
        matcher = native.FrameMatcher(frame)
        score, first = matcher.strongest_match(template)
        self.assertAlmostEqual(score, 1.0)
        self.assertEqual(first, (33, 13))
        self.assertEqual(matcher.strongest_separate_match(template, first), (1.0, (126, 74)))

    def test_noncentered_marker_match_uses_square_energy_for_normalization(self):
        rng = np.random.default_rng(85)
        frame = rng.integers(0, 256, (131, 227), dtype=np.uint8)
        template = rng.integers(0, 256, (24, 33), dtype=np.uint8)
        frame[40:64, 49:82] = template // 2
        _, expected, _, location = cv2.minMaxLoc(cv2.matchTemplate(frame, template, cv2.TM_CCORR_NORMED))
        scorer = native.FrameMatcher(frame)
        score, bounds = scorer.strongest_correlation(template)
        self.assertEqual(bounds, location)
        self.assertAlmostEqual(score, expected, delta=0.00003)

    def test_feature_gray_and_contours_match_on_strided_views_and_holes(self):
        rgb = np.random.default_rng(6).integers(0, 256, (71, 120, 3), dtype=np.uint8)[::2, ::3]
        mask = np.zeros((50, 100), dtype=np.uint8)
        cv2.rectangle(mask, (4, 3), (70, 27), 255, -1)
        cv2.rectangle(mask, (12, 5), (61, 24), 0, -1)
        cv2.circle(mask, (29, 18), 4, 255, -1)
        cv2.circle(mask, (84, 44), 5, 255, -1)
        with patch.dict(os.environ, ROK_FEATURE_PIXELS="opencv"):
            expected_gray = feature_pixels.feature_gray(rgb, blur=True)
            expected_contours = feature_pixels.external_contours(mask)
        with patch.dict(os.environ, ROK_FEATURE_PIXELS="rust"):
            np.testing.assert_array_equal(feature_pixels.feature_gray(rgb, blur=True), expected_gray)
            self.assertEqual(feature_pixels.external_contours(mask), expected_contours)

    def test_route_evidence_matches_for_aligned_and_off_axis_trails(self):
        for slope, detected in ((0.12, True), (-0.25, True), (1.4, False)):
            frame = np.zeros((720, 1280, 3), dtype=np.uint8)
            cv2.rectangle(frame, (583, 353), (597, 367), (0, 225, 0), -1)
            for x in range(180, 579, 18):
                cv2.circle(frame, (x, round(360 + (590 - x) * slope)), 3, (0, 225, 0), -1)
            with self.subTest(slope=slope):
                with patch.dict(os.environ, ROK_FEATURE_PIXELS="opencv"):
                    expected = detect_green_incoming_route(frame)
                with patch.dict(os.environ, ROK_FEATURE_PIXELS="rust"):
                    actual = detect_green_incoming_route(frame)
                self.assertEqual(actual.detected, detected)
                self.assertEqual(actual.evidence, expected.evidence)
                self.assertAlmostEqual(actual.confidence, expected.confidence, places=5)

    def test_viewport_keeps_same_column_matches_when_character_names_repeat(self):
        before = [("same", 200.5), ("right", 200.0), ("same", 335.5), ("other", 335.0)]
        after = [("same", 199.0), ("other", 199.0), ("same", 334.0), ("right", 334.0)]
        expected = AccountSwitcher._reference_viewport_card_shifts(before, after, 720)
        self.assertEqual(native.viewport_card_shifts(before, after, 720), expected)

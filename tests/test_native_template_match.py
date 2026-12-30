import importlib
import os
import unittest
from unittest.mock import patch

import cv2
import numpy as np


try:
    native = importlib.import_module("_rok_vision._rok_vision")
except ImportError:
    native = None


@unittest.skipUnless(hasattr(native, "match_template"), "requires the native template matcher")
class NativeTemplateMatchTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(142)

    def pixels(self, shape):
        return self.rng.integers(0, 256, shape, dtype=np.uint8)

    def assert_matches_opencv(self, frame, template, *, matcher=None):
        scores = cv2.matchTemplate(frame, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, position = cv2.minMaxLoc(scores)
        if matcher is not None:
            actual_score, actual_position = matcher.strongest_match(template)
        else:
            actual_score, actual_position = native.match_template(frame, template)
        self.assertEqual(actual_position, position)
        self.assertAlmostEqual(actual_score, score, delta=0.00003)
        return actual_score, score

    def test_small_and_exact_size_images(self):
        frame = self.pixels((8, 11))
        self.assert_matches_opencv(frame, frame[2:5, 6:10])
        self.assert_matches_opencv(frame, 255 - frame)
        for template in (self.pixels((9, 11)), self.pixels((8, 12)), frame[:0]):
            self.assertEqual(native.match_template(frame, template), (-1.0, (0, 0)))

    def test_uniform_images_and_first_position_on_ties(self):
        constant = np.full((7, 12), 45, np.uint8)
        self.assert_matches_opencv(self.pixels((9, 15)), constant)
        self.assert_matches_opencv(constant, self.pixels((2, 3)))
        self.assert_matches_opencv(self.pixels((200, 220)), np.full((185, 201), 251, np.uint8))
        frame = np.zeros((4, 10), np.uint8)
        pattern = np.array([[0, 255], [255, 0]], dtype=np.uint8)
        frame[:2, 1:3] = frame[:2, 7:9] = pattern
        self.assert_matches_opencv(frame, pattern)
        self.assertEqual(native.match_template(frame, pattern), (1.0, (1, 0)))

    def test_cropped_and_noncontiguous_views(self):
        backing = self.pixels((260, 360))
        for frame in (backing[8:250, 13:330], backing[8:250, 13:330].copy(), backing[250:8:-1, 13:330:2]):
            with self.subTest(strides=frame.strides):
                template = frame[101:142, 48:111:2]
                self.assert_matches_opencv(frame, template)

    def test_reusing_a_frame_for_different_template_sizes(self):
        frame = self.pixels((241, 349))
        matcher = native.FrameMatcher(frame)
        for template in (frame[70:109, 47:108], frame[30:121, 11:123], self.pixels((45, 112))):
            with self.subTest(template_shape=template.shape):
                self.assert_matches_opencv(frame, template, matcher=matcher)

    def test_match_decisions_on_both_sides_of_screen_thresholds(self):
        template = self.pixels((36, 46))
        centered = template.astype(float) - template.mean()
        centered /= np.linalg.norm(centered)
        noise = self.rng.standard_normal(template.shape)
        noise -= noise.mean()
        noise -= np.sum(centered * noise) * centered
        noise /= np.linalg.norm(noise)
        frame = self.pixels((186, 235))
        for threshold in (0.72, 0.78, 0.85, 0.88):
            for accepted in (False, True):
                target_score = threshold + (0.002 if accepted else -0.002)
                mixed = target_score * centered + (1 - target_score ** 2) ** 0.5 * noise
                mixed = np.rint(128 + 126 * mixed / np.max(np.abs(mixed))).astype(np.uint8)
                frame[61:97, 80:126] = mixed
                with self.subTest(threshold=threshold, above=accepted):
                    score, reference = self.assert_matches_opencv(frame, template)
                    self.assertLess(abs(reference - threshold), 0.005)
                    self.assertEqual(reference >= threshold, accepted)
                    self.assertEqual(score >= threshold, accepted)

    def test_default_uses_native_extension_and_reference_is_selectable(self):
        from rok_automation.vision.template_match import TEMPLATE_MATCHER_ENV, native_frame_matcher

        with patch.dict(os.environ):
            os.environ.pop(TEMPLATE_MATCHER_ENV, None)
            self.assertIs(native_frame_matcher(), native.FrameMatcher)
            os.environ[TEMPLATE_MATCHER_ENV] = "opencv"
            self.assertIsNone(native_frame_matcher())

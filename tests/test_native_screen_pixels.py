import os
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from rok_automation.vision import screen_pixels
from rok_automation.vision.screen import ScreenDetector


@unittest.skipUnless(screen_pixels._screen_pixels("auto"), "requires the native screen pixel operations")
class NativeScreenPixelTests(unittest.TestCase):
    def test_color_counts_include_endpoints_in_sparse_rows(self):
        colors = np.array([
            [[0, 120, 210], [155, 220, 255], [156, 220, 255]],
            [[0, 119, 210], [155, 221, 255], [0, 120, 209]],
        ], dtype=np.uint8)
        backing = np.zeros((4, 12, 3), dtype=np.uint8)
        backing[::2, ::4] = colors
        for backend in ("opencv", "rust"):
            with self.subTest(backend=backend), patch.dict(os.environ, ROK_SCREEN_PIXELS=backend):
                counts = screen_pixels.color_row_counts(backing[2::-2, ::4], (0, 120, 210), (155, 220, 255))
                self.assertEqual(list(counts), [0, 2])

    def test_slider_components_preserve_hsv_thresholds_and_diagonal_connections(self):
        rng = np.random.default_rng(84)
        frame = rng.integers(0, 256, (64, 160, 3), dtype=np.uint8)
        region = frame[::-2, 1::3]
        region[0:4, 0:4] = [0, 0, 0]
        region[0:3, 0:3][np.diag_indices(3)] = [230, 200, 102]
        thresholds = ((80, 38, 135), (114, 255, 255))
        with patch.dict(os.environ, ROK_SCREEN_PIXELS="opencv"):
            expected = sorted(screen_pixels.hsv_components(region, *thresholds))
        with patch.dict(os.environ, ROK_SCREEN_PIXELS="rust"):
            actual = sorted(screen_pixels.hsv_components(region, *thresholds))
        self.assertIn((3, 3, 3, 1.0, 1.0), expected)
        self.assertEqual(actual, expected)

    def test_close_edge_image_matches_opencv_on_strided_and_single_pixel_axes(self):
        frame = np.random.default_rng(42).integers(0, 256, (173, 515), dtype=np.uint8)
        for region in (frame[:-1:2, 3::2], frame[:1, :], frame[:, :1]):
            with self.subTest(shape=region.shape):
                with patch.dict(os.environ, ROK_SCREEN_PIXELS="opencv"):
                    expected = screen_pixels.close_edges(region)
                with patch.dict(os.environ, ROK_SCREEN_PIXELS="rust"):
                    actual = screen_pixels.close_edges(region)
                # OpenCV's optimized magnitude can round exact half steps either way.
                np.testing.assert_allclose(actual, expected, atol=1, rtol=0)

    def test_cyan_button_requires_matching_label_at_native_and_scaled_sizes(self):
        template = np.full((40, 100), 180, dtype=np.uint8)
        cv2.putText(template, "TIM KIEM", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, 235, 2)
        similar = np.full_like(template, 180)
        cv2.putText(similar, "DIEU DONG", (8, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.50, 235, 2)
        for backend in ("opencv", "rust"):
            with patch.dict(os.environ, ROK_TEMPLATE_MATCHER=backend):
                for size in ((100, 40), (80, 32), (118, 47)):
                    with self.subTest(backend=backend, size=size):
                        for label, accepted in ((template, True), (similar, False)):
                            image = cv2.resize(label, size)
                            self.assertEqual(
                                ScreenDetector._verify_blue_button_text(image, template, (0, 0, *size)),
                                accepted,
                            )

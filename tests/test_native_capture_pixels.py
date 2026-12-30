import ctypes
import importlib
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zlib import crc32

import cv2
import numpy as np

from rok_automation.game.frame import normalize_capture
from rok_automation.vision.image_pixels import (
    decode_image, diagnostic_png, display_pixel_difference, encode_png, read_image,
    to_grayscale, upright_renderer_frame,
)


try:
    native = importlib.import_module("_rok_vision._rok_vision")
except ImportError:
    native = None


@unittest.skipUnless(hasattr(native, "diagnostic_png"), "requires the native capture operations")
class NativeCapturePixelTests(unittest.TestCase):
    def test_png_color_and_grayscale_match_for_gamma_alpha_and_16_bit_samples(self):
        rng = np.random.default_rng(33)
        alpha = rng.integers(0, 256, (59, 97, 4), dtype=np.uint8)
        deep_color = rng.integers(0, 65536, (29, 30, 3), dtype=np.uint16)
        for frame in (alpha, deep_color):
            _, data = cv2.imencode(".png", frame)
            variants = [data.tobytes()]
            if frame.dtype == np.uint8:
                gamma = b"gAMA" + struct.pack(">I", 45455)
                chunk = struct.pack(">I", 4) + gamma + struct.pack(">I", crc32(gamma))
                variants.append(variants[0][:33] + chunk + variants[0][33:])
            for png in variants:
                for grayscale in (False, True):
                    with self.subTest(dtype=frame.dtype, grayscale=grayscale, gamma=len(variants) > 1), \
                         patch.dict(os.environ, ROK_CAPTURE_PIXELS="rust"):
                        expected = cv2.imdecode(np.frombuffer(png, np.uint8), 0 if grayscale else 1)
                        np.testing.assert_array_equal(decode_image(png, grayscale=grayscale), expected)

    def test_unicode_path_strided_png_data_and_shared_grayscale_round_trip(self):
        pixels = np.random.default_rng(49).integers(0, 256, (43, 120, 3), dtype=np.uint8)[::-2, ::3]
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, ROK_CAPTURE_PIXELS="rust"):
            path = Path(directory) / "chụp ảnh.png"
            path.write_bytes(encode_png(pixels))
            decoded = read_image(path)
            self.assertTrue(decoded.flags.writeable)
            np.testing.assert_array_equal(decoded, pixels)
            np.testing.assert_array_equal(to_grayscale(pixels), cv2.cvtColor(pixels, cv2.COLOR_BGR2GRAY))
            self.assertIsNone(decode_image(b"\x89PNG\r\n\x1a\ntruncated"))

    def test_renderer_conversion_flips_bgra_order_and_owns_its_output(self):
        rgba = np.arange(2 * 3 * 4, dtype=np.uint8).reshape(2, 3, 4)
        pixels = (ctypes.c_ubyte * rgba.size).from_buffer_copy(rgba)
        buffer = memoryview(pixels).cast("B", rgba.shape)
        with patch.dict(os.environ, ROK_CAPTURE_PIXELS="rust"):
            result = upright_renderer_frame(buffer)
        pixels[:] = [0] * rgba.size
        np.testing.assert_array_equal(result, rgba[::-1, :, 2::-1])

    def test_native_crop_resize_and_display_comparison_match_reference(self):
        rng = np.random.default_rng(61)
        for width, height in ((1920, 1080), (1600, 900), (1920, 1200), (640, 360), (1281, 719)):
            frame = rng.integers(0, 256, (height, width, 3), dtype=np.uint8)
            with self.subTest(width=width, height=height):
                with patch.dict(os.environ, ROK_CAPTURE_PIXELS="opencv"):
                    expected = normalize_capture(frame)
                with patch.dict(os.environ, ROK_CAPTURE_PIXELS="rust"):
                    actual = normalize_capture(frame)
                np.testing.assert_allclose(actual, expected, rtol=0, atol=1)
        before = np.full((720, 1280, 3), 100, np.uint8)
        for amount in (0, 24, 25, 26):
            after = np.full_like(before, 100 + amount)
            with patch.dict(os.environ, ROK_CAPTURE_PIXELS="rust"):
                self.assertEqual(display_pixel_difference(before, after), amount)

    def test_diagnostic_contains_text_pixels_and_decodes(self):
        with patch.dict(os.environ, ROK_CAPTURE_PIXELS="rust"):
            frame = decode_image(diagnostic_png(400, 120, ["ROKauto: unavailable", "Error 103"]), grayscale=True)
        self.assertEqual(frame.shape, (120, 400))
        self.assertEqual(int(frame[0, 0]), 28)
        self.assertEqual(int(frame.max()), 235)
        self.assertGreater(np.count_nonzero(frame[88:102] == 235), 0)

import importlib
import os
from pathlib import Path
import unittest

import cv2
import numpy as np

from rok_automation.vision import account_label
from rok_automation.vision.resource_bar import parse_resource_amount
from rok_automation.vision.vip_shop import _read_line


FIXTURES = Path(__file__).with_name("fixtures")


@unittest.skipUnless(os.environ.get(account_label.VISION_ASSETS_ENV), "requires the native OCR wheel and assets")
class NativeOcrTests(unittest.TestCase):
    def test_vietnamese_rows_and_full_frame_coordinates_after_clipping(self):
        image = cv2.imread(str(FIXTURES / "vietnamese_ocr.png"))
        canvas = np.full((136, 420, 3), 255, np.uint8)
        canvas[:, 20:400] = image
        self.assertEqual(account_label._get_ocr_engine().backend, "rust-cpu")
        rows = account_label.read_text_detections(canvas, (10, -6, 400, 142), upscale=1)
        self.assertEqual([text for text, _, _ in rows], ["Tài nguyên", "Hàng đi"])
        for (_, bounds, confidence), expected in zip(rows, ((34, 2, 227, 65), (35, 73, 189, 60))):
            self.assertTrue(all(abs(a - b) <= 4 for a, b in zip(bounds, expected)), bounds)
            self.assertGreater(confidence, 0.95)
        upside_down = cv2.rotate(image, cv2.ROTATE_180)
        rows = account_label.read_text_detections(upside_down, (0, 0, 380, 136), upscale=1)
        self.assertEqual([text for text, _, _ in rows], ["Hàng đi", "Tài nguyên"])

    def test_line_recognition_does_not_open_detection_or_orientation_models(self):
        assets = Path(os.environ[account_label.VISION_ASSETS_ENV])
        native = importlib.import_module("_rok_vision._rok_vision")
        engine = native.CpuOcr(assets / "onnxruntime.dll", assets / "missing-detector.onnx",
                               assets / "PP-OCRv6_rec_small.onnx", assets / "missing-orientation.onnx",
                               assets / "ppocrv6_dict.txt")
        for expected in ("17.7M", "X:123 Y:456", "00:20:13"):
            with self.subTest(expected=expected):
                backing = np.full((70, 680, 3), 255, np.uint8)
                crop = backing[:, ::2]
                line = crop.copy()
                cv2.putText(line, expected, (9, 47), cv2.FONT_HERSHEY_SIMPLEX, 1.25, (0, 0, 0), 2)
                crop[:] = line
                [(actual, score, bounds)] = engine.read_line(crop)
                self.assertEqual(actual, expected)
                self.assertGreater(score, 0.9)
                self.assertIsNone(bounds)
        with self.assertRaisesRegex(RuntimeError, "missing-detector.onnx"):
            engine.read_regions(crop)

    def test_vip_line_amount_and_empty_crop(self):
        image = cv2.imread(str(FIXTURES / "vip_shop_quick_buy.png"))
        self.assertEqual(parse_resource_amount(_read_line(image, (347, 96, 101, 38))), 20_000)
        self.assertEqual(_read_line(image, (1, 1, 0, 10)), "")
        self.assertEqual(account_label.read_text_detections(image, (600, 0, 20, 20)), ())

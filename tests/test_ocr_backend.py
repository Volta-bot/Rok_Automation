import os
import unittest
from unittest.mock import MagicMock, patch

import onnxruntime

from rok_automation.runtime import CUDA_OCR_ENV, DIRECTML_OCR_ENV
from rok_automation.vision import account_label


class TestOcrBackend(unittest.TestCase):
    def setUp(self):
        self.env = self.enterContext(patch.dict(os.environ, {
            CUDA_OCR_ENV: "0", DIRECTML_OCR_ENV: "0", "ROK_OCR_BACKEND": "rapidocr",
            account_label.VISION_ASSETS_ENV: "",
        }))
        self.enterContext(patch.multiple(account_label, _OCR_ENGINE=None, _OCR_GPU_BACKEND=None))
        self.factory = self.enterContext(patch("rapidocr.RapidOCR"))
        self.log = self.enterContext(patch.object(account_label, "safe_print"))

    def _cuda_available(self):
        self.env[CUDA_OCR_ENV] = "1"
        self.enterContext(patch.object(onnxruntime, "get_available_providers", return_value=["CUDAExecutionProvider"]))
        self.enterContext(patch.object(onnxruntime, "set_default_logger_severity"))
        return self.enterContext(patch.object(onnxruntime, "preload_dlls", create=True))

    def _cuda_engine(self):
        engine = MagicMock()
        for stage in (engine.text_det, engine.text_cls, engine.text_rec):
            stage.session.session.get_providers.return_value = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        return engine

    def test_cpu_is_the_default(self):
        with patch.object(onnxruntime, "get_available_providers") as providers:
            self.assertIs(account_label._get_ocr_engine(), self.factory.return_value)
        providers.assert_not_called()
        self.assertNotIn("EngineConfig.onnxruntime.use_cuda", self.factory.call_args.kwargs["params"])
        self.log.assert_not_called()

    def test_opt_in_loads_cuda_and_checks_all_three_sessions(self):
        preload = self._cuda_available()
        engine = self._cuda_engine()
        self.factory.return_value = engine
        self.assertIs(account_label._get_ocr_engine(), engine)
        preload.assert_called_once_with(directory="")
        self.assertTrue(self.factory.call_args.kwargs["params"]["EngineConfig.onnxruntime.use_cuda"])
        for stage in (engine.text_det, engine.text_cls, engine.text_rec):
            stage.session.session.get_providers.assert_called_once_with()
        self.log.assert_called_once_with("[Info] Using NVIDIA CUDA for OCR.")

    def test_missing_or_inactive_cuda_uses_cpu(self):
        self.env[CUDA_OCR_ENV] = "1"
        with patch.object(onnxruntime, "get_available_providers", return_value=["CPUExecutionProvider"]):
            account_label._get_ocr_engine()
        self.assertNotIn("EngineConfig.onnxruntime.use_cuda", self.factory.call_args.kwargs["params"])
        self.assertIn("Using CPU OCR", self.log.call_args.args[0])

        self._cuda_available()
        partial_engine = self._cuda_engine()
        partial_engine.text_rec.session.session.get_providers.return_value = ["CPUExecutionProvider"]
        cpu = MagicMock()
        self.factory.side_effect = [partial_engine, cpu]
        with patch.object(account_label, "_OCR_ENGINE", None):
            self.assertIs(account_label._get_ocr_engine(), cpu)
        self.assertNotIn("EngineConfig.onnxruntime.use_cuda", self.factory.call_args.kwargs["params"])
        self.assertIn("Using CPU OCR", self.log.call_args.args[0])

    def test_cuda_inference_failure_retries_once_and_keeps_cpu_for_later_reads(self):
        self._cuda_available()
        gpu = self._cuda_engine()
        gpu.side_effect = RuntimeError("out of memory")
        cpu = MagicMock()
        self.factory.side_effect = [gpu, cpu]
        image = object()
        self.assertIs(account_label.run_ocr(image, detect_text=False), cpu.return_value)
        cpu.assert_called_once_with(image, use_det=False, use_cls=False, use_rec=True)
        account_label.run_ocr(image)
        self.assertEqual(self.factory.call_count, 2)
        self.assertEqual(gpu.call_count, 1)
        self.assertIn("Retrying with CPU OCR", self.log.call_args.args[0])

    def test_directml_uses_the_gpu_and_retries_failed_inference_with_cpu(self):
        self.env[DIRECTML_OCR_ENV] = "1"
        gpu, cpu = MagicMock(), MagicMock()
        for stage in (gpu.text_det, gpu.text_cls, gpu.text_rec):
            stage.session.session.get_providers.return_value = ["DmlExecutionProvider", "CPUExecutionProvider"]
        self.factory.side_effect = [gpu, cpu]
        with patch.object(onnxruntime, "get_available_providers", return_value=["DmlExecutionProvider"]):
            self.assertIs(account_label._get_ocr_engine(), gpu)
        params = self.factory.call_args.kwargs["params"]
        self.assertTrue(params["EngineConfig.onnxruntime.use_dml"])
        self.assertNotIn("EngineConfig.onnxruntime.use_cuda", params)
        self.log.assert_called_once_with("[Info] Using DirectML for OCR.")

        gpu.side_effect = RuntimeError("device unavailable")
        image = object()
        self.assertIs(account_label.run_ocr(image), cpu.return_value)
        self.assertIs(account_label.run_ocr(image), cpu.return_value)
        self.assertEqual(gpu.call_count, 1)
        self.assertNotIn("EngineConfig.onnxruntime.use_dml", self.factory.call_args.kwargs["params"])

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rok_automation.runtime import data_root, worker_command


class PortableRuntimeTests(unittest.TestCase):
    def test_frozen_worker_uses_sibling_executable_without_python_flags(self):
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", str(Path("release with spaces") / "ROKauto.exe")
        ):
            self.assertEqual(worker_command(), [str(Path("release with spaces") / "ROKauto-worker.exe")])
            self.assertEqual(worker_command(cuda_ocr=True), worker_command())

    def test_frozen_data_is_outside_installation(self):
        with patch.object(sys, "frozen", True, create=True), patch.dict(
            "os.environ", {"LOCALAPPDATA": str(Path("user data"))}
        ):
            self.assertEqual(data_root(), Path("user data") / "ROKauto")

    def test_source_worker_uses_python_module(self):
        with patch.object(sys, "frozen", False, create=True):
            self.assertEqual(worker_command()[1:], ["-u", "-m", "rok_automation"])

    def test_source_worker_uses_separate_python_only_when_cuda_is_requested(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sys, "frozen", False, create=True), \
             patch("rok_automation.runtime.data_root", return_value=Path(directory)):
            self.assertEqual(worker_command(cuda_ocr=True), worker_command())
            cuda_env = Path(directory) / "state" / "cuda-venv"
            cuda_python = cuda_env / "Scripts" / "python.exe"
            cuda_python.parent.mkdir(parents=True)
            cuda_python.touch()
            self.assertEqual(worker_command(cuda_ocr=True), worker_command())
            packages = cuda_env / "Lib" / "site-packages"
            for package_file in ("onnxruntime/capi/onnxruntime_providers_cuda.dll", "rapidocr/__init__.py"):
                path = packages / package_file
                path.parent.mkdir(parents=True)
                path.touch()
            self.assertEqual(worker_command(cuda_ocr=True), [str(cuda_python), "-u", "-m", "rok_automation"])
            self.assertNotEqual(worker_command()[0], str(cuda_python))

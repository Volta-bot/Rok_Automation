import os
from pathlib import Path

root = Path(SPECPATH).parent
assets = root / "rok_automation" / "ui" / "assets"
native_stage = Path(os.environ["ROK_NATIVE_VISION_BUILD_DIR"])
vision_files = sorted((native_stage / "vision_assets").iterdir())
a = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root), str(native_stage / "wheel")],
    binaries=[(str(path), "vision_assets") for path in vision_files if path.suffix == ".dll"],
    datas=[(str(root / "templates"), "templates"), (str(assets), "rok_automation/ui/assets"),
           (str(root / "tests" / "fixtures" / "vietnamese_ocr.png"), "vision_assets")]
    + [(str(path), "vision_assets") for path in vision_files if path.suffix != ".dll"],
    hiddenimports=["_rok_vision"],
    excludes=["rapidocr", "onnxruntime", "torch", "tensorflow", "paddle", "openvino", "tensorrt",
              "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ROKauto", console=False, icon=str(assets / "rokauto.ico"))
worker = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ROKauto-worker", console=True, icon=str(assets / "rokauto.ico"))
coll = COLLECT(gui, worker, a.binaries, a.datas, name="ROKauto")

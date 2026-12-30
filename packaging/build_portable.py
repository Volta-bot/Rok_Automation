"""Build and verify a portable ZIP using the current Windows Python environment."""

import argparse
import hashlib
import importlib.metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def assemble(output: Path, native_stage: Path | None = None) -> Path:
    # Resolve/cache precisely the models used by this application before bundling.
    sys.path.insert(0, str(ROOT))
    from rok_automation.vision.account_label import _get_ocr_engine
    _get_ocr_engine()
    env = os.environ.copy()
    env.pop("ROK_NATIVE_VISION_BUILD_DIR", None)
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(output)]
    if native_stage:
        env["ROK_NATIVE_VISION_BUILD_DIR"] = str(native_stage)
        command.extend(["--workpath", str(native_stage / "pyinstaller")])
    command.append(str(ROOT / "packaging" / "ROKauto.spec"))
    subprocess.run(command, cwd=ROOT, env=env, check=True)
    return output / "ROKauto"


def smoke_worker(folder: Path, cwd: Path, env: dict[str, str], *, native: bool = False) -> None:
    if native:
        subprocess.run([str(folder / "ROKauto-worker.exe"), "--vision-package-self-test"],
                       cwd=cwd, env=env, check=True, timeout=30)
    subprocess.run([str(folder / "ROKauto-worker.exe"), "--self-test"],
                   cwd=cwd, env=env, check=True, timeout=120)
    subprocess.run([str(folder / "ROKauto-worker.exe"), "--help"],
                   cwd=cwd, env=env, check=True, timeout=30, stdout=subprocess.DEVNULL)


def write_release_info(folder: Path, native_info: dict[str, str] | None = None) -> None:
    shutil.copy2(ROOT / "packaging" / "README-portable.txt", folder / "README.txt")
    versions = sorted(f"{d.metadata['Name']}=={d.version}" for d in importlib.metadata.distributions()
                      if d.metadata.get("Name"))
    if native_info:
        versions.extend(f"Native vision {key}: {value}" for key, value in native_info.items())
    (folder / "build-environment.txt").write_text("\n".join(versions) + "\n", encoding="utf-8")


def verify_extracted_candidate(archive: Path, smoke: Path) -> None:
    cwd = smoke / "cwd"
    profile = smoke / "profile"
    cwd.mkdir(parents=True)
    profile.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(smoke / "extracted")
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    env.update(USERPROFILE=str(profile), HOME=str(profile), APPDATA=str(profile / "roaming"),
               LOCALAPPDATA=str(profile / "local"), XDG_CACHE_HOME=str(profile / "cache"),
               ROK_STATE_DIR=str(profile / "state"), ROK_CUDA_OCR="0", ROK_DIRECTML_OCR="0",
               PATH=os.pathsep.join((str(Path(os.environ["SystemRoot"]) / "System32"), os.environ["SystemRoot"])))
    smoke_worker(smoke / "extracted" / "ROKauto", cwd, env, native=True)


def build_candidate(dist: Path) -> Path:
    from build_native_vision import build_native_vision
    from build_vision_assets import stage_vision_assets

    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    name = "ROKauto-vision-candidate-windows-x64"
    with tempfile.TemporaryDirectory(prefix="native-vision-", dir=build) as staging, \
         tempfile.TemporaryDirectory(prefix="rok-vision-smoke-") as smoke:
        stage = Path(staging)
        manifest = stage_vision_assets(stage / "vision_assets")
        native_info = build_native_vision(stage / "wheel")
        native_info["models"] = f"RapidOCR {manifest['versions']['rapidocr']} pinned ONNX files"
        native_info["CPU runtime"] = f"ONNX Runtime {manifest['versions']['onnxruntime']}"
        folder = assemble(stage / "bundle", stage)
        write_release_info(folder, native_info)
        candidate = Path(shutil.make_archive(str(stage / name), "zip", folder.parent, folder.name))
        verify_extracted_candidate(candidate, Path(smoke))
        archive = dist / candidate.name
        dist.mkdir(exist_ok=True)
        candidate.replace(archive)
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-vision-candidate", action="store_true",
                        help="Bundle and verify the Stage 1 Rust vision packaging candidate")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Build this Windows release on Windows.")
    dist = ROOT / "dist"
    if args.native_vision_candidate:
        archive = build_candidate(dist)
    else:
        folder = assemble(dist)
        env = dict(os.environ, ROK_STATE_DIR=str(ROOT / "build" / "smoke-state"),
                   LOCALAPPDATA=str(ROOT / "build" / "smoke-user"))
        smoke_worker(folder, ROOT / "build", env)
        write_release_info(folder)
        archive = Path(shutil.make_archive(str(dist / "ROKauto-windows-x64"), "zip", dist, folder.name))
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    build_type = "candidate" if args.native_vision_candidate else "release"
    print(f"Portable {build_type}: {archive} ({archive.stat().st_size / 1024 / 1024:.1f} MiB)")


if __name__ == "__main__":
    main()

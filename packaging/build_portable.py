"""Build and verify a portable ZIP using the current Windows Python environment."""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def assemble(output: Path, native_stage: Path) -> Path:
    env = dict(os.environ, ROK_NATIVE_VISION_BUILD_DIR=str(native_stage))
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(output),
               "--workpath", str(native_stage / "pyinstaller"), str(ROOT / "packaging" / "ROKauto.spec")]
    subprocess.run(command, cwd=ROOT, env=env, check=True)
    return output / "ROKauto"


def smoke_worker(folder: Path, cwd: Path, env: dict[str, str]) -> None:
    subprocess.run([str(folder / "ROKauto-worker.exe"), "--vision-package-self-test"],
                   cwd=cwd, env=env, check=True, timeout=30)
    subprocess.run([str(folder / "ROKauto-worker.exe"), "--self-test"],
                   cwd=cwd, env=env, check=True, timeout=120)
    subprocess.run([str(folder / "ROKauto-worker.exe"), "--help"],
                   cwd=cwd, env=env, check=True, timeout=30, stdout=subprocess.DEVNULL)


def write_release_info(folder: Path, native_info: dict[str, str]) -> None:
    shutil.copy2(ROOT / "packaging" / "README-portable.txt", folder / "README.txt")
    versions = sorted(f"{d.metadata['Name']}=={d.version}" for d in importlib.metadata.distributions()
                      if d.metadata.get("Name"))
    versions.extend(f"Native vision {key}: {value}" for key, value in native_info.items())
    (folder / "build-environment.txt").write_text("\n".join(versions) + "\n", encoding="utf-8")


def verify_extracted_candidate(archive: Path, smoke: Path) -> None:
    cwd = smoke / "cwd"
    profile = smoke / "profile"
    cwd.mkdir(parents=True)
    profile.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(smoke / "extracted")
    env = {key: value for key, value in os.environ.items() if not key.startswith(("PYTHON", "ROK_"))}
    env.update(USERPROFILE=str(profile), HOME=str(profile), APPDATA=str(profile / "roaming"),
               LOCALAPPDATA=str(profile / "local"), XDG_CACHE_HOME=str(profile / "cache"),
               ROK_CUDA_OCR="0", ROK_DIRECTML_OCR="0",
               ROK_SCREEN_PIXELS="rust",
               ROK_CAPTURE_PIXELS="rust",
               PATH=os.pathsep.join((str(Path(os.environ["SystemRoot"]) / "System32"), os.environ["SystemRoot"])))
    smoke_worker(smoke / "extracted" / "ROKauto", cwd, env)

    # A new extraction must read state from the same Windows profile.
    state = profile / "local" / "ROKauto" / "state"
    state.mkdir(parents=True, exist_ok=True)
    settings = {"version": 4, "presets": {}, "preferences": {"farming_restart_threshold": 63}}
    summary = {"status": "complete", "targets": [{"resource": "Food", "level": 6}]}
    (state / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    (state / "session_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    fresh = smoke / "fresh-extraction"
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(fresh)
    result = subprocess.check_output([str(fresh / "ROKauto" / "ROKauto-worker.exe"), "--self-test"],
                                     cwd=cwd, env=env, timeout=120)
    expected = {"restart_threshold": 63, "last_run_marches": 1}
    if json.loads(result).get("profile") != expected:
        raise RuntimeError("Fresh extraction could not read the saved profile settings and progress")
    print("Fresh extraction reused the saved Windows profile settings and progress")


def build_archive(dist: Path, *, candidate: bool) -> Path:
    from build_native_vision import build_native_vision
    from build_vision_assets import stage_vision_assets

    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    name = "ROKauto-vision-candidate-windows-x64" if candidate else "ROKauto-windows-x64"
    with tempfile.TemporaryDirectory(prefix="native-vision-", dir=build) as staging, \
         tempfile.TemporaryDirectory(prefix="rok-vision-smoke-") as smoke:
        stage = Path(staging)
        manifest = stage_vision_assets(stage / "vision_assets")
        native_info = build_native_vision(stage / "wheel")
        native_info["models"] = f"RapidOCR {manifest['versions']['rapidocr']} pinned ONNX files"
        native_info["CPU runtime"] = f"ONNX Runtime {manifest['versions']['onnxruntime']}"
        folder = assemble(stage / "bundle", stage)
        write_release_info(folder, native_info)
        pending = Path(shutil.make_archive(str(stage / name), "zip", folder.parent, folder.name))
        verify_extracted_candidate(pending, Path(smoke))
        dist.mkdir(parents=True, exist_ok=True)
        archive = dist / pending.name
        pending.replace(archive)
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-vision-candidate", action="store_true",
                        help="Write the verified archive under the candidate name")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist",
                        help="Directory for the verified ZIP and checksum")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Build this Windows release on Windows.")
    archive = build_archive(args.output_dir.resolve(), candidate=args.native_vision_candidate)
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    build_type = "candidate" if args.native_vision_candidate else "release"
    print(f"Portable {build_type}: {archive} ({archive.stat().st_size / 1024 / 1024:.1f} MiB)")


if __name__ == "__main__":
    main()

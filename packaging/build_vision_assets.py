"""Stage the exact CPU OCR files from the current Windows reference build."""

import argparse
import hashlib
from importlib import metadata
import json
from pathlib import Path
import shutil

SOURCE = Path(__file__).resolve().parents[1] / "native" / "vision" / "assets"


def verify_file(path: Path, expected: str) -> None:
    try:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError as exc:
        raise RuntimeError(f"Cannot resolve pinned vision input {path}: {exc}") from exc
    if digest != expected:
        raise RuntimeError(f"Pinned vision input {path} has SHA-256 {digest}, expected {expected}")


def stage_vision_assets(destination: Path) -> dict:
    manifest_path = SOURCE / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    packages = {}
    for name, version in manifest["versions"].items():
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError as exc:
            raise RuntimeError(f"Missing pinned vision dependency {name}=={version}") from exc
        if dist.version != version:
            raise RuntimeError(f"Install {name}=={version} for the pinned vision inputs (found {dist.version})")
        packages[name] = Path(dist.locate_file(name))

    files = {name: packages["rapidocr"] / "models" / name for name in manifest["models"].values()}
    runtime_dir = packages["onnxruntime"]
    files.update({name: runtime_dir / "capi" / name for name in manifest["files"] if name.endswith(".dll")})
    files["ONNX-Runtime-LICENSE.txt"] = runtime_dir / "LICENSE"
    files["ONNX-Runtime-ThirdPartyNotices.txt"] = runtime_dir / "ThirdPartyNotices.txt"
    for name, source in files.items():
        verify_file(source, manifest["files"][name])

    from onnxruntime import InferenceSession

    recognition = files[manifest["models"]["recognition"]]
    try:
        session = InferenceSession(str(recognition), providers=["CPUExecutionProvider"])
        dictionary = session.get_modelmeta().custom_metadata_map["character"].encode("utf-8")
    except Exception as exc:
        raise RuntimeError(f"Cannot extract the character dictionary from {recognition}: {exc}") from exc

    destination.mkdir(parents=True, exist_ok=True)
    dictionary_path = destination / manifest["dictionary"]
    dictionary_path.write_bytes(dictionary)
    verify_file(dictionary_path, manifest["files"][manifest["dictionary"]])
    for name, source in files.items():
        shutil.copyfile(source, destination / name)
    for name in ("manifest.json", "Apache-2.0.txt", "NOTICE.txt"):
        shutil.copyfile(SOURCE / name, destination / name)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    stage_vision_assets(args.destination)

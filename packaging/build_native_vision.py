"""Build a native vision wheel for the Python interpreter running PyInstaller."""

import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "native" / "vision"


def build_native_vision(output: Path) -> dict[str, str]:
    if sysconfig.get_platform() != "win-amd64" or sys.implementation.name != "cpython":
        raise RuntimeError("Native vision requires Windows x64 CPython.")
    env = os.environ.copy()
    env.setdefault("CARGO_TARGET_DIR", str(ROOT / "build" / "native-vision-target"))
    subprocess.run([sys.executable, "-m", "maturin", "build", "--locked", "--release",
                    "--interpreter", sys.executable, "--out", str(output)],
                   cwd=NATIVE, env=env, check=True)
    wheel, = output.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(output)
    probe = subprocess.run([sys.executable, "-I", "-c", """
import importlib
import json
from pathlib import Path
import sys
import sysconfig

wheel_dir = Path(sys.argv[1])
sys.path.insert(0, str(wheel_dir))
import _rok_vision

extension = importlib.import_module(_rok_vision.probe_cpu_bundle.__module__)
if not Path(extension.__file__).resolve().is_relative_to(wheel_dir.resolve()):
    raise RuntimeError(f'Native vision loaded from outside the wheel: {extension.__file__}')
print(json.dumps({'extension': extension.__version__, 'abi': sysconfig.get_config_var('EXT_SUFFIX')}))
""", str(output)], check=True, stdout=subprocess.PIPE, text=True)
    info = json.loads(probe.stdout)
    info["wheel"] = wheel.name
    info["rustc"] = subprocess.check_output(["rustc", "--version"], text=True).strip()
    return info

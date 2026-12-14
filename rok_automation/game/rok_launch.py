"""Prepare a selected MuMu instance for the desktop farming worker."""

from __future__ import annotations

import time
from collections.abc import Callable
from threading import Lock

from rok_automation.game.adb import AdbError, AdbInput, _run, _run_global, find_adb_executable
from rok_automation.game.emulators import EmulatorError, EmulatorInstance
from rok_automation.game.emulators.mumu import MuMuFamily, MuMuInitializationError
from rok_automation.game.frame import normalize_capture
from rok_automation.game.mumu_ads import capture_without_mumu_ad
from rok_automation.game.native import AdbFrameSource

_ROK_PACKAGES = ("com.rok.gp.vn", "com.lilithgame.roc.gp")
_LAUNCHER = ["-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER"]
_BOOT_TIMEOUT = 180.0
_GAME_LOAD_DELAY = 10.0
_MUMU_LAUNCH_LOCK = Lock()
_MUMU_RETRY_DELAYS = (2, 4, 8)


def prepare_rok_instance(
    family: MuMuFamily, instance: EmulatorInstance, report: Callable[[str], None],
) -> str:
    """Open MuMu if needed, wait for Android, then launch RoK on its own ADB serial."""
    if not instance.details.get("adb_port"):
        raise EmulatorError("No local ADB port. Enable ADB debugging in MuMu and refresh.")
    port = int(instance.details["adb_port"])
    adb = find_adb_executable(family)
    serial = f"127.0.0.1:{port}"
    _launch_mumu(family, instance.index, port, report)

    report("Waiting for Android…")
    deadline = time.monotonic() + _BOOT_TIMEOUT
    while time.monotonic() < deadline:
        if family._port_is_open(port):
            try:
                _run_global(adb, ["connect", serial], timeout=5)
                boot = _run(adb, serial, ["shell", "getprop", "sys.boot_completed"], timeout=5)
                if boot.strip() == b"1":
                    break
            except AdbError:
                pass
        time.sleep(2)
    else:
        raise EmulatorError("Android startup timed out. Check that local ADB debugging is enabled.")

    _clear_launch_ad(adb, serial, report)
    report("Opening Rise of Kingdoms…")
    _start_rok(adb, serial)
    report("Waiting for the game…")
    time.sleep(_GAME_LOAD_DELAY)
    _clear_launch_ad(adb, serial, report)
    return serial


def _launch_mumu(family: MuMuFamily, index: int, port: int, report: Callable[[str], None]) -> None:
    if family._port_is_open(port):
        return
    report("Waiting to open MuMu…")
    for delay in (*_MUMU_RETRY_DELAYS, None):
        try:
            # The manager shares a host API across instances. Give each launch
            # command exclusive access while other Android guests can keep booting.
            with _MUMU_LAUNCH_LOCK:
                if family._port_is_open(port):
                    return
                report("Opening MuMu…")
                family.launch_instance(index)
            return
        except MuMuInitializationError:
            if delay is None:
                raise
            report(f"MuMu initialization failed. Retrying in {delay}s…")
            time.sleep(delay)


def _clear_launch_ad(adb: str, serial: str, report: Callable[[str], None]) -> None:
    source = AdbFrameSource(adb, serial)
    guest_size = (0, 0)

    def capture():
        frame = source.capture()
        height, width = frame.shape[:2]
        nonlocal guest_size
        guest_size = (width, height)
        return normalize_capture(frame)

    def tap(x: int, y: int) -> None:
        AdbInput(adb_path=adb, serial=serial, guest_size=guest_size).tap(x, y)

    capture_without_mumu_ad(capture, tap, time.sleep, report)


def _start_rok(adb: str, serial: str) -> None:
    for package in _ROK_PACKAGES:
        result = _run(
            adb, serial, ["shell", "cmd", "package", "resolve-activity", "--brief", *_LAUNCHER, package],
            timeout=10,
        )
        component = next(
            (line for line in result.decode("utf-8", "replace").splitlines()
             if line.startswith(f"{package}/")),
            None,
        )
        if component:
            result = _run(
                adb, serial, ["shell", "am", "start", "-W", *_LAUNCHER, "-n", component],
                timeout=45,
            )
            output = result.decode("utf-8", "replace").strip()
            if "Status: ok" not in output.splitlines():
                raise EmulatorError(f"Rise of Kingdoms did not open: {output or 'no Android response'}")
            return
    raise EmulatorError("Rise of Kingdoms was not found on this emulator.")

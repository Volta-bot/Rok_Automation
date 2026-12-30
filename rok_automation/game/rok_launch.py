"""Prepare a selected MuMu instance for the desktop farming worker."""

from __future__ import annotations

import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from rok_automation.game.adb import AdbError, AdbInput, _run, _run_global, find_adb_executable
from rok_automation.game.emulators import EmulatorError, EmulatorInstance
from rok_automation.game.emulators.mumu import MuMuFamily, MuMuInitializationError
from rok_automation.game.frame import normalize_capture
from rok_automation.game.mumu_ads import capture_without_mumu_ad
from rok_automation.game.mumu_windows import close_new_manager_windows, manager_windows
from rok_automation.game.native import AdbFrameSource, NativeInterface
from rok_automation.game.screen_retry import ACCOUNT_LOAD_TIMEOUT
from rok_automation.vision.image_pixels import Frame, write_image
from rok_automation.vision.screen import ScreenDetector, ScreenState

_ROK_PACKAGES = ("com.rok.gp.vn", "com.lilithgame.roc.gp")
_LAUNCHER = ["-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER"]
_BOOT_TIMEOUT = 180.0
_READY_VIEWS = {ScreenState.CITY, ScreenState.WORLD_MAP}
_MUMU_LAUNCH_LOCK = Lock()
_MUMU_RETRY_DELAYS = (2, 4, 8)
_ROK_RETRY_DELAYS = (2, 4, 8)


def prepare_rok_instance(
    family: MuMuFamily, instance: EmulatorInstance, report: Callable[[str], None],
) -> str:
    """Open MuMu if needed, wait for Android, then launch RoK on its own ADB serial."""
    if not instance.details.get("adb_port"):
        raise EmulatorError("No local ADB port. Enable ADB debugging in MuMu and refresh.")
    port = int(instance.details["adb_port"])
    adb = find_adb_executable(family)
    serial = f"127.0.0.1:{port}"
    existing_manager_windows = _launch_mumu(family, instance.index, port, report)

    try:
        _wait_for_android(family, adb, serial, port, report)
    finally:
        if existing_manager_windows is not None:
            close_new_manager_windows(existing_manager_windows)

    with TemporaryDirectory() as folder:
        startup_dir = Path(folder)
        capture = partial(_clear_launch_ad, adb, serial, report, startup_dir / "pause.flag")
        capture()
        report("Opening Rise of Kingdoms…")
        _retry_rok_launch(partial(_start_rok, adb, serial), time.sleep, report)
        report("Waiting for the game…")
        _wait_for_rok_view(capture, startup_dir / "startup.png")
    return serial


def _wait_for_android(
    family: MuMuFamily, adb: str, serial: str, port: int, report: Callable[[str], None],
) -> None:
    report("Waiting for Android…")
    deadline = time.monotonic() + _BOOT_TIMEOUT
    while time.monotonic() < deadline:
        if family._port_is_open(port):
            try:
                _run_global(adb, ["connect", serial], timeout=5)
                boot = _run(adb, serial, ["shell", "getprop", "sys.boot_completed"], timeout=5)
                if boot.strip() == b"1":
                    return
            except AdbError:
                pass
        time.sleep(2)
    raise EmulatorError("Android startup timed out. Check that local ADB debugging is enabled.")


def restart_rok(game: NativeInterface) -> None:
    """Relaunch the active game edition on the worker's existing ADB connection."""
    adb, serial = game.adb_path, game.serial
    game.wait(0)
    activities = _run(adb, serial, ["shell", "dumpsys", "activity", "activities"], timeout=10)
    resumed = [line for line in activities.decode("utf-8", "replace").splitlines()
               if "ResumedActivity" in line]
    foreground = next((line for line in resumed if "topResumedActivity" in line), None)
    if foreground:
        resumed = [foreground]
    active = tuple(package for package in _ROK_PACKAGES if any(f"{package}/" in line for line in resumed))
    packages = active or _ROK_PACKAGES
    components = [component for package in packages
                  if (component := _resolve_rok_activity(adb, serial, package))]
    if len(components) != 1:
        raise EmulatorError("Could not identify which Rise of Kingdoms edition to restart on this emulator.")

    component = components[0]
    game.wait(0)
    _run(adb, serial, ["shell", "am", "force-stop", component.split("/", 1)[0]], timeout=10)
    _retry_rok_launch(partial(_open_rok_activity, adb, serial, component), game.wait, game.log)


def _retry_rok_launch(
    launch: Callable[[], None], wait: Callable[[float], None], report: Callable[[str], None] | None,
) -> None:
    for delay in (*_ROK_RETRY_DELAYS, None):
        try:
            launch()
            return
        except (AdbError, EmulatorError):
            if delay is None:
                raise
            if report is not None:
                report(f"Rise of Kingdoms launch failed. Retrying in {delay}s…")
            wait(delay)


def _launch_mumu(
    family: MuMuFamily, index: int, port: int, report: Callable[[str], None],
) -> set[tuple[int, int]] | None:
    """Launch MuMu if needed and return the manager windows visible before launch."""
    if family._port_is_open(port):
        return None
    report("Waiting to open MuMu…")
    existing_manager_windows = None
    for delay in (*_MUMU_RETRY_DELAYS, None):
        try:
            # The manager shares a host API across instances. Give each launch
            # command exclusive access while other Android guests can keep booting.
            with _MUMU_LAUNCH_LOCK:
                if family._port_is_open(port):
                    return existing_manager_windows
                report("Opening MuMu…")
                if existing_manager_windows is None:
                    existing_manager_windows = manager_windows()
                family.launch_instance(index)
            return existing_manager_windows
        except MuMuInitializationError:
            if delay is None:
                raise
            report(f"MuMu initialization failed. Retrying in {delay}s…")
            time.sleep(delay)


def _clear_launch_ad(
    adb: str, serial: str, report: Callable[[str], None], pause_flag_path: Path,
) -> Frame:
    source = AdbFrameSource(adb, serial)
    guest_size = (0, 0)

    def capture():
        frame = source.capture()
        height, width = frame.shape[:2]
        nonlocal guest_size
        guest_size = (width, height)
        return normalize_capture(frame)

    def tap(x: int, y: int) -> None:
        AdbInput(adb_path=adb, serial=serial, guest_size=guest_size, pause_flag_path=pause_flag_path).tap(x, y)

    return capture_without_mumu_ad(capture, tap, time.sleep, report)


def _wait_for_rok_view(capture: Callable[[], Frame], screenshot: Path) -> None:
    detector = ScreenDetector()
    deadline = time.monotonic() + ACCOUNT_LOAD_TIMEOUT
    while time.monotonic() < deadline:
        if not write_image(screenshot, capture()):
            raise EmulatorError("Could not save the Rise of Kingdoms startup screenshot.")
        detected = detector.detect(screenshot, candidate_states=_READY_VIEWS, read_account=False)
        if detected.state in _READY_VIEWS:
            return
        time.sleep(1)
    raise EmulatorError("Timed out waiting for Rise of Kingdoms to show City or World Map.")


def _start_rok(adb: str, serial: str) -> None:
    for package in _ROK_PACKAGES:
        component = _resolve_rok_activity(adb, serial, package)
        if component:
            _open_rok_activity(adb, serial, component)
            return
    raise EmulatorError("Rise of Kingdoms was not found on this emulator.")


def _resolve_rok_activity(adb: str, serial: str, package: str) -> str | None:
    result = _run(
        adb, serial, ["shell", "cmd", "package", "resolve-activity", "--brief", *_LAUNCHER, package],
        timeout=10,
    )
    return next((line for line in result.decode("utf-8", "replace").splitlines()
                 if line.startswith(f"{package}/")), None)


def _open_rok_activity(adb: str, serial: str, component: str) -> None:
    result = _run(adb, serial, ["shell", "am", "start", "-W", *_LAUNCHER, "-n", component], timeout=45)
    output = result.decode("utf-8", "replace").strip()
    if "Status: ok" not in output.splitlines():
        raise EmulatorError(f"Rise of Kingdoms did not open: {output or 'no Android response'}")

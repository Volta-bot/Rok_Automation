"""Capture MuMu frames and send input over ADB."""

from __future__ import annotations

import statistics
import time
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from rok_automation.game.adb import AdbError, AdbInput, _run, _run_global, find_adb_executable
from rok_automation.game.emulators import (
    EmulatorError,
    EmulatorFamily,
    EmulatorInstance,
    select_family,
)
from rok_automation.game.frame import normalize_capture
from rok_automation.game.interface import TimingConfig
from rok_automation.game.mumu_ads import capture_without_mumu_ad
from rok_automation.vision.screen import cache_captured_frame
from rok_automation.performance import timed
from rok_automation.runtime import data_root
from rok_automation.game.pause import wait_while_paused


def _validate_frame(frame):
    if (not isinstance(frame, np.ndarray) or frame.ndim != 3
            or frame.shape[2] != 3 or min(frame.shape[:2]) <= 0
            or frame.dtype != np.uint8):
        raise AdbError("Capture returned an invalid BGR frame")
    return frame


def _screenshot_path(instance: EmulatorInstance, emulator: EmulatorFamily | None) -> Path:
    """Give every connection its own directory, including direct callers."""
    family = emulator.key if emulator is not None else "emulator"
    return (data_root() / "artifacts"
            / f"{family}-{instance.index}" / uuid.uuid4().hex / "emulator_native.png")


class AdbFrameSource:
    """Capture the Android display through the selected ADB device."""

    def __init__(self, adb_path: str, serial: str) -> None:
        self.adb_path = adb_path
        self.serial = serial

    def capture(self):
        data = _run(self.adb_path, self.serial, ["exec-out", "screencap", "-p"], timeout=25)
        if not data:
            raise AdbError("ADB returned an empty screenshot")
        frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise AdbError("ADB returned an invalid screenshot. Check that MuMu is running.")
        return frame


_NATIVE_VERIFY_ATTEMPTS = 3
_NATIVE_VERIFY_DELAY = 0.25
_NATIVE_RECOVERY_INTERVAL = 30.0


class _AdbVerificationError(AdbError):
    """ADB could not provide a frame to verify the native renderer against."""


def _close_native_capture(source, log: Callable[[str], None] | None) -> None:
    try:
        source.close()
    except (EmulatorError, OSError, ValueError) as exc:
        if log is not None:
            log(f"Could not close failed native capture: {exc}")


class FallbackFrameSource:
    """Use the verified renderer, retrying after temporary failures."""

    def __init__(
        self,
        primary,
        fallback: AdbFrameSource,
        log=None,
        *,
        reopen: Callable[[], object] | None = None,
        verify: Callable[[object], bool] | None = None,
        recovery_interval: float = _NATIVE_RECOVERY_INTERVAL,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.log = log
        self._reopen = reopen
        self._verify = verify
        self._recovery_interval = recovery_interval
        self._next_recovery = time.monotonic() + recovery_interval

    def capture(self):
        if self.primary is None:
            self._recover_primary()
        if self.primary is not None:
            try:
                return _validate_frame(self.primary.capture())
            except (AdbError, EmulatorError, OSError, ValueError, cv2.error) as exc:
                if self.log is not None:
                    self.log(f"Native capture failed ({exc}); switching to ADB screenshots")
                failed_source = self.primary
                self.primary = None
                self._next_recovery = time.monotonic() + self._recovery_interval
                _close_native_capture(failed_source, self.log)
        return _validate_frame(self.fallback.capture())

    def _recover_primary(self) -> None:
        if self._reopen is None or time.monotonic() < self._next_recovery:
            return
        self._next_recovery = time.monotonic() + self._recovery_interval
        try:
            candidate = self._reopen()
        except (AdbError, EmulatorError, OSError, ValueError, cv2.error) as exc:
            if self.log is not None:
                self.log(f"Native capture retry failed ({exc}); continuing with ADB screenshots")
            return
        if self._verify is not None:
            try:
                verified = bool(self._verify(candidate))
            except (AdbError, EmulatorError, OSError, ValueError, cv2.error) as exc:
                if self.log is not None:
                    self.log(
                        f"Recovered native capture could not be verified ({exc}); "
                        "continuing with ADB screenshots"
                    )
                _close_native_capture(candidate, self.log)
                return
            if not verified:
                if self.log is not None:
                    self.log(
                        "Recovered native capture did not match ADB; "
                        "continuing with ADB screenshots"
                    )
                _close_native_capture(candidate, self.log)
                return
        self.primary = candidate
        if self.log is not None:
            self.log("Recovered MuMu native renderer capture")


def _matching_displays(native_frame, adb_frame) -> bool:
    """Reject a different display, orientation or colour order before tapping."""
    if native_frame.shape != adb_frame.shape or native_frame.ndim != 3:
        return False
    native_small = cv2.resize(native_frame, (160, 90), interpolation=cv2.INTER_AREA)
    adb_small = cv2.resize(adb_frame, (160, 90), interpolation=cv2.INTER_AREA)
    return float(np.mean(cv2.absdiff(native_small, adb_small))) < 25.0


def _verify_native_capture(native_source, adb_source) -> None:
    """Confirm the renderer frame matches the display ADB will tap."""
    native_frame = _validate_frame(native_source.capture())
    try:
        adb_frame = _validate_frame(adb_source.capture())
    except (AdbError, EmulatorError, OSError, ValueError, cv2.error) as exc:
        raise _AdbVerificationError(str(exc)) from exc
    if not _matching_displays(native_frame, adb_frame):
        raise EmulatorError("native and ADB frames do not match")


def _native_capture_matches_adb(native_source, adb_source) -> bool:
    try:
        _verify_native_capture(native_source, adb_source)
    except (AdbError, EmulatorError, OSError, ValueError, cv2.error):
        return False
    return True


class NativeInterface(AdbInput):
    """Capture frames and send input over ADB."""

    dismiss_mumu_ads = False

    def __init__(
        self,
        *,
        source,
        instance: EmulatorInstance,
        emulator: EmulatorFamily | None = None,
        adb_path: str | None = None,
        serial: str | None = None,
        screenshot_path: Path | None = None,
        timing: TimingConfig = TimingConfig(),
        pause_flag_path: Path | None = None,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.source = source
        self.instance = instance
        super().__init__(
            emulator=emulator,
            adb_path=adb_path,
            serial=serial,
            timing=timing,
            pause_flag_path=pause_flag_path,
            log=log,
        )
        self.screenshot_path = (screenshot_path or _screenshot_path(instance, emulator)).expanduser().resolve()
        if self.log is not None:
            self.log(f"ADB device {self.serial}")
        self._measure_latency()

    def _measure_latency(self) -> None:
        """Time a few captures so the timeouts match the real speed."""

        samples = []
        for _ in range(3):
            started = time.perf_counter()
            self._capture_with_recovery()
            samples.append(time.perf_counter() - started)
        latency = statistics.median(samples)
        self.timing = replace(self.timing, capture_latency=latency)
        if self.log is not None:
            self.log(
                f"Capture latency {latency * 1000:.0f} ms; "
                f"screen timeouts scaled {self.timeout_scale:.1f}x"
            )

    def _capture_with_recovery(self):
        """Retry read-only capture once after reconnecting the selected device."""
        for attempt in range(2):
            wait_while_paused(getattr(self, "pause_flag_path", None), getattr(self, "log", None))
            try:
                frame = _validate_frame(self.source.capture())
                # The renderer gives the display orientation used by ADB taps.
                # Startup samples establish it before the first screenshot.
                height, width = frame.shape[:2]
                self._guest_size = (width, height)
                return frame
            except (AdbError, EmulatorError, OSError, ValueError, cv2.error) as exc:
                if attempt:
                    raise AdbError(f"Screenshot still unavailable after recovery: {exc}") from exc
                if getattr(self, "log", None) is not None:
                    self.log(f"Screenshot failed ({exc}); reconnecting and capturing again")
                self.reconnect()

    @timed("capture")
    def screenshot(self) -> Path:
        """Capture a fresh 1280x720 frame and return its in-memory handle."""

        was_native = isinstance(self.source, FallbackFrameSource) and self.source.primary is not None
        started = time.perf_counter()
        normalized = (
            capture_without_mumu_ad(self._capture_normalized, self.tap, self.wait, self.log)
            if self.dismiss_mumu_ads else self._capture_normalized()
        )
        if was_native and self.source.primary is None:
            self.timing = replace(self.timing, capture_latency=time.perf_counter() - started)
            if self.log is not None:
                self.log(f"Screen timeouts scaled {self.timeout_scale:.1f}x for ADB capture")
        resolved = self.screenshot_path.expanduser().resolve()
        cache_captured_frame(resolved, normalized, memory_only=True)
        return resolved

    def _capture_normalized(self):
        return normalize_capture(self._capture_with_recovery())


def create_native_interface(
    *,
    emulator: str | None = None,
    index: int | None = None,
    adb_path: str | None = None,
    serial: str | None = None,
    timing: TimingConfig | None = None,
    pause_flag_path: Path | None = None,
    log: Callable[[str], None] | None = None,
) -> NativeInterface:
    """Resolve the emulator and open capture and input for the selected guest."""
    family, instance, serial = resolve_native_target(emulator, index, serial)
    return open_native_interface(
        family, instance, serial, adb_path=adb_path, timing=timing,
        pause_flag_path=pause_flag_path, log=log,
    )


def resolve_native_target(
    emulator: str | None, index: int | None, serial: str | None,
) -> tuple[EmulatorFamily, EmulatorInstance, str | None]:
    family, saved_index = select_family(emulator)
    instances = [item for item in family.discover() if item.running]
    if serial is not None:
        host, _, port = serial.rpartition(":")
        matching = [item for item in instances if host.casefold() in {"127.0.0.1", "localhost"}
                    and port == str(item.details.get("adb_port", "")) and port.isdecimal()]
        if len(matching) != 1:
            raise AdbError(f"ADB serial {serial!r} does not identify a running MuMu instance. "
                           "Start MuMu and check its local ADB port.")
        instance = matching[0]
        if index is not None and instance.index != index:
            raise AdbError(f"ADB serial {serial!r} belongs to MuMu #{instance.index}, but MuMu #{index} was requested.")
    else:
        index = index if index is not None else saved_index
        if index is None and len(instances) > 1:
            raise AdbError("Multiple MuMu instances are running. Select an emulator instance index explicitly.")
        instance = next((item for item in instances if index is None or item.index == index), None)
    if instance is None:
        raise AdbError("No matching running MuMu instance was found. Start MuMu and enable ADB.")
    return family, instance, serial


def open_native_interface(
    family: EmulatorFamily,
    instance: EmulatorInstance,
    serial: str | None,
    *,
    adb_path: str | None = None,
    timing: TimingConfig | None = None,
    pause_flag_path: Path | None = None,
    log: Callable[[str], None] | None = None,
) -> NativeInterface:
    adb_path = adb_path or find_adb_executable(family)
    if serial is None:
        serial = f"127.0.0.1:{instance.details['adb_port']}"
        _run_global(adb_path, ["connect", serial], timeout=25)
    adb_source = AdbFrameSource(adb_path, serial)
    native_source = None
    last_error: Exception | None = None
    verified = False
    adb_verification_failed = False
    for attempt in range(_NATIVE_VERIFY_ATTEMPTS):
        try:
            native_source = family.open_capture(instance)
            _verify_native_capture(native_source, adb_source)
        except _AdbVerificationError as exc:
            last_error = exc
            adb_verification_failed = True
        except (AdbError, EmulatorError, OSError, ValueError, cv2.error) as exc:
            last_error = exc
            adb_verification_failed = False
        else:
            verified = True
            break
        if native_source is not None:
            _close_native_capture(native_source, log)
            native_source = None
        if attempt + 1 < _NATIVE_VERIFY_ATTEMPTS:
            time.sleep(_NATIVE_VERIFY_DELAY)

    if not verified and adb_verification_failed:
        # ADB could not supply a verification frame; the renderer itself
        # worked, so keep it instead of degrading to ADB capture as well.
        try:
            native_source = family.open_capture(instance)
        except (AdbError, EmulatorError, OSError, ValueError, cv2.error) as exc:
            last_error = exc
            native_source = None
        else:
            if log is not None:
                log(
                    f"Could not verify MuMu native capture against ADB "
                    f"({last_error}); using native capture"
                )

    if native_source is not None:
        source = FallbackFrameSource(
            native_source,
            adb_source,
            log,
            reopen=lambda: family.open_capture(instance),
            verify=lambda candidate: _native_capture_matches_adb(candidate, adb_source),
        )
        if log is not None and verified:
            log("Using verified MuMu native renderer capture")
    else:
        if log is not None:
            reason = last_error or "MuMu renderer connection failed"
            log(f"MuMu native capture unavailable ({reason}); using ADB screenshots")
        source = FallbackFrameSource(
            None,
            adb_source,
            log,
            reopen=lambda: family.open_capture(instance),
            verify=lambda candidate: _native_capture_matches_adb(candidate, adb_source),
        )

    if log is not None:
        log(
            f"Capture attached to {family.label} '{instance.name}' "
            f"(index {instance.index}, {instance.width}x{instance.height})"
        )

    return NativeInterface(
        source=source,
        instance=instance,
        emulator=family,
        adb_path=adb_path,
        serial=serial,
        screenshot_path=_screenshot_path(instance, family),
        timing=timing or TimingConfig(),
        pause_flag_path=pause_flag_path,
        log=log,
    )

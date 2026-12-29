"""Store screenshots and logs together for each emulator run."""

from __future__ import annotations

import os
import re
import textwrap
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from itertools import count
from pathlib import Path
from threading import Lock
from typing import TextIO

import cv2
import numpy as np

from rok_automation.game.console import safe_print
from rok_automation.game.emulators import EmulatorFamily, EmulatorInstance
from rok_automation.game.frame import CANONICAL_CAPTURE_SIZE
from rok_automation.game.interface import GameInterface
from rok_automation.runtime import data_root
from rok_automation.settings import preference_enabled, set_preference
from rok_automation.vision.screen import load_color_frame


_INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DEVICE_NAMES = re.compile(r'(?i)^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)')
_active: ContextVar[ErrorScreenshots | None] = ContextVar("error_screenshots", default=None)
_run: ContextVar[_ErrorRun | None] = ContextVar("error_screenshot_run", default=None)
RUN_STARTED_AT_ENV = "ROK_RUN_STARTED_AT"
RUN_FOLDER_ENV = "ROK_RUN_FOLDER"
ERROR_PNG_FLAG_FILENAME = "error_png.flag"
ERROR_PNG_PREFERENCE_ENV = "ROK_ERROR_PNG_PREFERENCE"
SAVE_LOGS_FLAG_FILENAME = "save_logs.flag"
_ERROR_PNG_KINDS = frozenset({
    "daily rewards", "vip rewards", "campaign rewards", "reward exit",
    "city res", "city zoom", "forge", "vip shop", "alliance help", "event pumpkin",
    "troop heal", "troop healing screen", "troop heal unverified", "unknown screen restart",
    "gathering reserve", "gathering speed bonus",
})


def _preference_enabled(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _set_preference(enabled: bool, path: Path) -> None:
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
    else:
        path.unlink(missing_ok=True)


def error_png_enabled(path: Path | None = None) -> bool:
    if path is not None:
        return _preference_enabled(path)
    override = os.environ.get(ERROR_PNG_PREFERENCE_ENV)
    return _preference_enabled(Path(override)) if override else preference_enabled("error_png")


def set_error_png_enabled(enabled: bool, path: Path | None = None) -> None:
    if path is not None:
        _set_preference(enabled, path)
    elif override := os.environ.get(ERROR_PNG_PREFERENCE_ENV):
        _set_preference(enabled, Path(override))
    else:
        set_preference("error_png", enabled)


def save_logs_enabled() -> bool:
    return preference_enabled("save_logs")


def set_save_logs_enabled(enabled: bool) -> None:
    set_preference("save_logs", enabled)


def _filename_part(value: str, limit: int) -> str:
    part = _INVALID_FILENAME.sub("_", value).strip(" .")[:limit].rstrip(" .") or "unknown"
    return f"_{part}" if _DEVICE_NAMES.match(part) else part


def _write_unique(folder: Path, stem: str, png: bytes) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for number in count(1):
        suffix = "" if number == 1 else f" ({number})"
        path = folder / f"{stem}{suffix}.png"
        try:
            stream = path.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write(png)
        except OSError:
            path.unlink(missing_ok=True)
            raise
        return path


def _unavailable_frame(kind: str, reason: str | None) -> np.ndarray:
    width, height = CANONICAL_CAPTURE_SIZE
    frame = np.full((height, width, 3), 28, dtype=np.uint8)
    detail = (reason or "No frame was captured before this failure.").encode("ascii", "replace").decode()
    lines = [f"ROKauto: {kind}", "Emulator screenshot unavailable", *textwrap.wrap(detail, width=91)[:12]]
    for row, line in enumerate(lines):
        cv2.putText(frame, line, (48, 66 + row * 38), cv2.FONT_HERSHEY_SIMPLEX,
                    0.75, (235, 235, 235), 1, cv2.LINE_AA)
    return frame


class _ErrorRun:
    def __init__(self, started_at: datetime | None = None, shared_folder: Path | None = None) -> None:
        self.started_at = started_at or datetime.now()
        self._shared_folder = shared_folder
        self._folders: dict[str, Path] = {}
        self._write_lock = Lock()

    def folder_for(self, instance: str) -> Path:
        folder = self._folders.get(instance)
        if folder is not None:
            return folder

        parent = data_root() / "error" / _filename_part(instance, 64)
        shared = self._shared_folder
        if shared is not None and shared.parent == parent and shared.is_dir():
            self._folders[instance] = shared
            return shared
        parent.mkdir(parents=True, exist_ok=True)
        stamp = self.started_at.strftime("%Y-%m-%d_%H-%M-%S")
        for number in count(1):
            folder = parent / (stamp if number == 1 else f"{stamp} ({number})")
            try:
                folder.mkdir()
            except FileExistsError:
                continue
            self._folders[instance] = folder
            return folder

    def write_png(self, instance: str, stem: str, png: bytes) -> Path:
        with self._write_lock:
            first_write = instance not in self._folders
            folder = self.folder_for(instance)
            try:
                return _write_unique(folder, stem, png)
            except OSError:
                if first_write and folder != self._shared_folder:
                    try:
                        folder.rmdir()
                    except OSError:
                        pass
                    else:
                        del self._folders[instance]
                raise


@contextmanager
def error_screenshot_run(
    started_at: datetime | None = None, *, shared_folder: Path | None = None,
) -> Iterator[None]:
    """Group diagnostics by run without creating a folder until needed."""
    if _run.get() is not None:
        yield
        return
    token = _run.set(_ErrorRun(started_at, shared_folder))
    try:
        yield
    finally:
        _run.reset(token)


def error_run_start_time() -> datetime:
    run = _run.get()
    return run.started_at if run is not None else datetime.now()


def open_run_log(instance: str) -> TextIO:
    run = _run.get() or _ErrorRun()
    return (run.folder_for(instance) / "run.log").open("x", encoding="utf-8", buffering=1)


class ErrorScreenshots:
    def __init__(
        self, game: GameInterface | None, log: Callable[[str], None], *, instance: str | None = None,
    ) -> None:
        self.game = game
        self.log = log
        self._run = _run.get() or _ErrorRun()
        emulator = getattr(game, "emulator", None)
        selected = getattr(game, "instance", None)
        family = emulator.key if isinstance(emulator, EmulatorFamily) else "emulator"
        self.instance = instance or (f"{family}-{selected.index}" if isinstance(selected, EmulatorInstance) else None)
        self.account = "unknown account"
        self.position = "unknown position"
        self.gmail = "unknown Gmail"
        self._files: list[tuple[str, Path]] = []

    @contextmanager
    def activate(self) -> Iterator[None]:
        token = _active.set(self)
        try:
            yield
        finally:
            _active.reset(token)

    def _stem(self, kind: str) -> str:
        return " - ".join((_filename_part(kind, 24), _filename_part(self.account, 55),
                           self.position, _filename_part(self.gmail, 65)))

    def identify(self, *, account: str | None = None, index: int | None = None, gmail: str | None = None) -> None:
        """Complete filenames when the character list reveals the account position."""
        old = (self.account, self.position, self.gmail)
        if isinstance(account, str) and account:
            self.account = account
        if type(index) is int and index >= 0:
            self.position = str(index + 1)
        if isinstance(gmail, str) and gmail:
            self.gmail = gmail
        if old == (self.account, self.position, self.gmail) or not self._files or not error_png_enabled():
            return
        for i, (kind, path) in enumerate(self._files):
            try:
                updated = _write_unique(path.parent, self._stem(kind), path.read_bytes())
                self._files[i] = kind, updated
                path.unlink()
                self.log(f"[Error] Updated error PNG path to {updated}")
            except OSError as exc:
                self.log(f"[Error] Could not update error PNG name ({exc})")

    def save(
        self, kind: str, screenshot: Path | None = None, *, reason: str | None = None,
        log_prefix: str = "[Error]", frame: np.ndarray | None = None,
    ) -> Path | None:
        if self.instance is None or kind not in _ERROR_PNG_KINDS or not error_png_enabled():
            return None
        if frame is None:
            for source in (screenshot, getattr(self.game, "screenshot_path", None)):
                if isinstance(source, (Path, str)):
                    try:
                        frame = load_color_frame(source)
                    except (OSError, ValueError, cv2.error):
                        continue
                    if frame is not None:
                        break
        has_frame = frame is not None
        try:
            if not has_frame:
                frame = _unavailable_frame(kind, reason)
            ok, image = cv2.imencode(".png", frame)
            if not ok:
                raise OSError("PNG encoding failed")
            path = self._run.write_png(self.instance, self._stem(kind), image.tobytes())
            self._files.append((kind, path))
        except (OSError, ValueError, cv2.error) as exc:
            self.log(f"[Error] Could not write {kind} error PNG ({exc})")
            return None
        description = "screenshot" if has_frame else "diagnostic (no frame available)"
        self.log(f"{log_prefix} Saved {kind} {description} to {path}")
        return path


def save_diagnostic_screenshot(
    game: GameInterface | None, kind: str, *, screenshot: Path | None = None,
    reason: str | None = None, log: Callable[[str], None] = safe_print, instance: str | None = None,
    log_prefix: str = "[Error]",
) -> Path | None:
    active = _active.get()
    reporter = active if active is not None and active.game is game else ErrorScreenshots(game, log, instance=instance)
    return reporter.save(kind, screenshot, reason=reason, log_prefix=log_prefix)


report_failure = save_diagnostic_screenshot

"""Shared desktop settings and migration from older preference files."""

import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from rok_automation.runtime import base_state_dir
from rok_automation.storage import write_json

SETTINGS_PATH_ENV = "ROK_SETTINGS_PATH"
DEFAULT_FARMING_RESTART_THRESHOLD = 90
_FARMING_RESTART_THRESHOLD = "farming_restart_threshold"
_SETTINGS_FILENAME = "settings.json"
_LEGACY_PRESET_FILENAME = "farming_presets.json"
_PREFERENCES = {
    "restart_rok": ("restart_rok_disabled.flag", True),
    "error_png": ("error_png.flag", False),
    "save_logs": ("save_logs.flag", False),
    "auto_heal": ("auto_heal.flag", False),
    "cuda_ocr": ("cuda_ocr.flag", False),
    "directml_ocr": (None, False),
    "link_with_emulator": ("link_with_emulator.flag", False),
    "estimate_farming_time": (None, False),
}


def settings_path() -> Path:
    override = os.environ.get(SETTINGS_PATH_ENV)
    return Path(override) if override else base_state_dir() / _SETTINGS_FILENAME


def read_settings_document(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as stream:
            document = json.load(stream)
    except FileNotFoundError:
        if path.name == _SETTINGS_FILENAME:
            return read_settings_document(path.with_name(_LEGACY_PRESET_FILENAME))
        document = {}
    except ValueError as exc:
        raise ValueError("The saved settings could not be read.") from exc

    if not isinstance(document, dict):
        raise ValueError("The saved settings have an invalid format.")
    version = document.get("version")
    if type(version) is int:
        if version not in (1, 2, 3, 4) or not isinstance(document.get("presets"), dict):
            raise ValueError("The saved settings have an unsupported format.")
        return document
    return {
        "version": 4,
        "presets": document,
        "loading": {
            "startup": {"enabled": False, "name": None},
            "timed": {"enabled": False, "schedule": {"default_name": None, "windows": []}},
        },
    }


def _read_preferences(path: Path, document: dict) -> dict:
    if "preferences" not in document:
        return {
            name: not default if filename is not None and path.with_name(filename).is_file() else default
            for name, (filename, default) in _PREFERENCES.items()
        }
    preferences = document["preferences"]
    if not isinstance(preferences, dict):
        raise ValueError("The saved preferences have an invalid format.")
    return preferences


def preference_enabled(name: str) -> bool:
    _, default = _PREFERENCES[name]
    path = settings_path()
    try:
        value = _read_preferences(path, read_settings_document(path)).get(name, default)
    except (OSError, ValueError):
        return default
    return value if isinstance(value, bool) else default


def farming_restart_threshold() -> int:
    path = settings_path()
    try:
        value = _read_preferences(path, read_settings_document(path)).get(_FARMING_RESTART_THRESHOLD)
    except (OSError, ValueError):
        return DEFAULT_FARMING_RESTART_THRESHOLD
    return value if type(value) is int and 0 <= value <= 99 else DEFAULT_FARMING_RESTART_THRESHOLD


def set_farming_restart_threshold(value: int) -> None:
    if type(value) is not int or not 0 <= value <= 99:
        raise ValueError("Enter a whole percentage from 0 to 99.")
    try:
        with edit_settings(settings_path()) as document:
            document["preferences"][_FARMING_RESTART_THRESHOLD] = value
    except ValueError as exc:
        raise OSError(str(exc)) from exc


@contextmanager
def edit_settings(path: Path) -> Iterator[dict]:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Lock a separate file so replacing the settings document preserves the lock.
    with path.with_suffix(".lock").open("a+b") as lock:
        try:
            if sys.platform == "win32":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise OSError("Another window is updating Settings. Try again.") from exc
        document = read_settings_document(path)
        document["preferences"] = _read_preferences(path, document)
        yield document
        write_json(path, document)


def set_preference(name: str, enabled: bool) -> None:
    try:
        with edit_settings(settings_path()) as document:
            preferences = document["preferences"]
            preferences[name] = enabled
            if enabled and name == "directml_ocr":
                preferences["cuda_ocr"] = False
            elif enabled and name == "cuda_ocr":
                preferences["directml_ocr"] = False
    except ValueError as exc:
        raise OSError(str(exc)) from exc

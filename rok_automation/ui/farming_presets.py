"""Local library of named farming options shared by controller windows."""

from __future__ import annotations

import json
import sys
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path

from rok_automation.storage import write_json

FarmingPreset = dict[str, bool | str]


@dataclass(frozen=True)
class StartupPreset:
    enabled: bool = False
    name: str | None = None


@dataclass(frozen=True)
class TimedPreset:
    enabled: bool = False
    name: str | None = None
    start: int = 6 * 60
    end: int = 7 * 60

    def window_day(self, now: datetime) -> date | None:
        minute = now.hour * 60 + now.minute
        if self.start <= self.end:
            return now.date() if self.start <= minute < self.end else None
        if minute >= self.start:
            return now.date()
        if minute < self.end:
            return now.date() - timedelta(days=1)
        return None


@dataclass(frozen=True)
class PresetLoading:
    startup: StartupPreset = StartupPreset()
    timed: TimedPreset = TimedPreset()


@dataclass
class _PresetLibrary:
    presets: dict[str, FarmingPreset] = field(default_factory=dict)
    loading: PresetLoading = PresetLoading()


class FarmingPresetStore:
    def __init__(
        self,
        path: Path,
        boolean_options: Collection[str],
        choices: Mapping[str, tuple[str, ...]],
    ) -> None:
        self.path = path
        self.boolean_options = frozenset(boolean_options)
        self.choices = dict(choices)

    def read(self) -> dict[str, FarmingPreset]:
        return self._read_library().presets

    def read_loading(self) -> tuple[PresetLoading, dict[str, FarmingPreset]]:
        library = self._read_library()
        return library.loading, library.presets

    def _read_library(self) -> _PresetLibrary:
        try:
            with self.path.open(encoding="utf-8") as stream:
                library = json.load(stream)
        except FileNotFoundError:
            return _PresetLibrary()
        except ValueError as exc:
            raise ValueError("The saved preset library could not be read.") from exc

        if not isinstance(library, dict):
            raise ValueError("The saved preset library has an invalid format.")
        loading = PresetLoading()
        presets = library
        version = library.get("version")
        if type(version) is int:
            presets = library.get("presets")
            if version not in (1, 2) or not isinstance(presets, dict):
                raise ValueError("The saved preset library has an unsupported format.")
            if version == 1:
                loading = PresetLoading(startup=self._migrate_startup(library.get("startup"), presets))
            else:
                raw_loading = library.get("loading")
                if not isinstance(raw_loading, dict):
                    raise ValueError("The saved preset loading preferences are invalid.")
                startup = self._read_preference(raw_loading.get("startup"))
                raw_timed = raw_loading.get("timed")
                timed = self._read_preference(raw_timed)
                start, end = raw_timed.get("start"), raw_timed.get("end")
                if any(type(value) is not int or not 0 <= value < 24 * 60 for value in (start, end)):
                    raise ValueError("The saved preset time window is invalid.")
                if startup.enabled and timed.enabled:
                    raise ValueError("Only one automatic preset loading option can be enabled.")
                loading = PresetLoading(startup, TimedPreset(timed.enabled, timed.name, start, end))
        names = set()
        for name, options in presets.items():
            if not name or name != name.strip() or name.casefold() in names:
                raise ValueError("The saved preset library contains invalid or duplicate names.")
            names.add(name.casefold())
            if isinstance(options, dict) and "opt_auto_heal" in options and "opt_auto_heal" not in self.boolean_options:
                # Early healing builds stored this preference in farming presets.
                options = dict(options)
                options.pop("opt_auto_heal")
                presets[name] = options
            self._validate_options(options)
        return _PresetLibrary(presets, loading)

    @staticmethod
    def _read_preference(preference: dict) -> StartupPreset:
        if not isinstance(preference, dict) or not isinstance(preference.get("enabled"), bool):
            raise ValueError("The saved preset loading preferences are invalid.")
        name = preference.get("name")
        if name is not None and not isinstance(name, str):
            raise ValueError("The saved preset loading preferences are invalid.")
        return StartupPreset(preference["enabled"], name)

    def _migrate_startup(self, startup: object, presets: dict[str, FarmingPreset]) -> StartupPreset:
        if not isinstance(startup, dict):
            raise ValueError("The saved startup preset preferences are invalid.")
        choices = [self._read_preference(startup[key]) for key in ("master", "single") if key in startup]
        choices = [choice for choice in choices if choice.name in presets]
        return next((choice for choice in choices if choice.enabled), choices[0] if choices else StartupPreset())

    def create(self, name: str, options: FarmingPreset) -> str:
        self._validate_options(options)
        with self._edit() as library:
            name = self._available_name(name, library.presets)
            library.presets[name] = options
        return name

    def overwrite(self, name: str, options: FarmingPreset) -> None:
        self._validate_options(options)
        with self._edit() as library:
            self._require_preset(name, library.presets)
            library.presets[name] = options

    def rename(self, name: str, new_name: str) -> str:
        with self._edit() as library:
            presets = library.presets
            self._require_preset(name, presets)
            options = presets.pop(name)
            new_name = self._available_name(new_name, presets)
            presets[new_name] = options
            startup, timed = library.loading.startup, library.loading.timed
            library.loading = PresetLoading(
                replace(startup, name=new_name) if startup.name == name else startup,
                replace(timed, name=new_name) if timed.name == name else timed,
            )
        return new_name

    def set_startup(self, *, enabled: bool | None = None, name: str | None = None) -> None:
        with self._edit() as library:
            startup, timed = library.loading.startup, library.loading.timed
            if name is not None:
                self._require_preset(name, library.presets)
            library.loading = PresetLoading(
                StartupPreset(startup.enabled if enabled is None else enabled, startup.name if name is None else name),
                replace(timed, enabled=False) if enabled else timed,
            )

    def set_timed(
        self, *, enabled: bool | None = None, name: str | None = None,
        start: int | None = None, end: int | None = None,
    ) -> None:
        if any(value is not None and (type(value) is not int or not 0 <= value < 24 * 60) for value in (start, end)):
            raise ValueError("Choose a valid 24-hour time.")
        with self._edit() as library:
            startup, timed = library.loading.startup, library.loading.timed
            if startup.enabled:
                raise ValueError("Turn off startup preset loading to change the time window.")
            if name is not None:
                self._require_preset(name, library.presets)
            library.loading = PresetLoading(startup, TimedPreset(
                timed.enabled if enabled is None else enabled,
                timed.name if name is None else name,
                timed.start if start is None else start,
                timed.end if end is None else end,
            ))

    def _validate_options(self, options: object) -> None:
        if (
            not isinstance(options, dict)
            or options.keys() != self.boolean_options | self.choices.keys()
            or any(not isinstance(options[key], bool) for key in self.boolean_options)
            or any(options[key] not in values for key, values in self.choices.items())
        ):
            raise ValueError("A preset contains invalid farming option values.")

    @staticmethod
    def _require_preset(name: str, presets: dict[str, FarmingPreset]) -> None:
        if name not in presets:
            raise ValueError(f'The preset "{name}" is no longer available.')

    @staticmethod
    def _available_name(name: str, presets: dict[str, FarmingPreset]) -> str:
        name = name.strip()
        if not name:
            raise ValueError("Enter a name for the preset.")
        if any(saved.casefold() == name.casefold() for saved in presets):
            raise ValueError(f'A preset named "{name}" already exists.')
        return name

    @contextmanager
    def _edit(self) -> Iterator[_PresetLibrary]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Keep the lock on a separate file so replacing the JSON cannot release it.
        with self.path.with_suffix(".lock").open("a+b") as lock:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise OSError("Another window is updating the preset library. Try again.") from exc
            library = self._read_library()
            yield library
            if library.loading != PresetLoading():
                write_json(self.path, {
                    "version": 2,
                    "presets": library.presets,
                    "loading": asdict(library.loading),
                })
            else:
                write_json(self.path, library.presets)

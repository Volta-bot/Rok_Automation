"""Local library of named farming options shared by controller windows."""

from __future__ import annotations

import json
import sys
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

from rok_automation.storage import write_json

FarmingPreset = dict[str, bool | str]
MINUTES_PER_DAY = 24 * 60
WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
EVERY_DAY = tuple(range(len(WEEKDAY_LABELS)))
MINUTES_PER_WEEK = len(EVERY_DAY) * MINUTES_PER_DAY


def format_schedule_time(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


@dataclass(frozen=True)
class StartupPreset:
    enabled: bool = False
    name: str | None = None


@dataclass(frozen=True)
class PresetWindow:
    name: str
    start: int
    end: int
    days: tuple[int, ...] = EVERY_DAY

    def window_day(self, now: datetime) -> date | None:
        minute = now.hour * 60 + now.minute
        day = now.date()
        if self.start <= self.end:
            if not self.start <= minute < self.end:
                return None
        elif minute < self.end:
            day -= timedelta(days=1)
        elif minute < self.start:
            return None
        return day if day.weekday() in self.days else None

    def weekly_spans(self) -> Iterator[tuple[int, int]]:
        end = self.end + MINUTES_PER_DAY if self.end < self.start else self.end
        for day in self.days:
            offset = day * MINUTES_PER_DAY
            yield offset + self.start, offset + end


@dataclass(frozen=True)
class PresetOccurrence:
    name: str
    starts_at: datetime | None = None
    window: PresetWindow | None = None


@dataclass(frozen=True)
class TimedSchedule:
    default_name: str | None = None
    windows: tuple[PresetWindow, ...] = ()

    def occurrence_at(self, now: datetime) -> PresetOccurrence | None:
        for window in self.windows:
            day = window.window_day(now)
            if day is not None:
                start = time(window.start // 60, window.start % 60)
                return PresetOccurrence(window.name, datetime.combine(day, start, now.tzinfo), window)
        if self.default_name is None:
            return None
        if not self.windows:
            return PresetOccurrence(self.default_name)
        minute = now.weekday() * MINUTES_PER_DAY + now.hour * 60 + now.minute
        since_last_end = min(
            (minute - end) % MINUTES_PER_WEEK for window in self.windows for _, end in window.weekly_spans()
        )
        return PresetOccurrence(
            self.default_name, now.replace(second=0, microsecond=0) - timedelta(minutes=since_last_end),
        )


@dataclass(frozen=True)
class TimedPreset:
    enabled: bool = False
    schedule: TimedSchedule = TimedSchedule()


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
            if version not in (1, 2, 3, 4) or not isinstance(presets, dict):
                raise ValueError("The saved preset library has an unsupported format.")
            if version == 1:
                loading = PresetLoading(startup=self._migrate_startup(library.get("startup"), presets))
            else:
                raw_loading = library.get("loading")
                if not isinstance(raw_loading, dict):
                    raise ValueError("The saved preset loading preferences are invalid.")
                startup = self._read_preference(raw_loading.get("startup"))
                raw_timed = raw_loading.get("timed")
                if version == 2:
                    timed = self._migrate_timed(raw_timed, presets)
                else:
                    timed = self._read_timed(raw_timed, presets)
                if startup.enabled and timed.enabled:
                    raise ValueError("Only one automatic preset loading option can be enabled.")
                loading = PresetLoading(startup, timed)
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

    def _migrate_timed(self, raw: dict, presets: dict[str, FarmingPreset]) -> TimedPreset:
        preference = self._read_preference(raw)
        start, end = raw.get("start"), raw.get("end")
        if not all(self._valid_minute(value) for value in (start, end)):
            raise ValueError("The saved preset time window is invalid.")
        windows = ()
        if preference.name in presets and start != end:
            windows = (PresetWindow(preference.name, start, end),)
        return TimedPreset(preference.enabled, TimedSchedule(windows=windows))

    def _read_timed(self, raw: object, presets: dict[str, FarmingPreset]) -> TimedPreset:
        if not isinstance(raw, dict) or not isinstance(raw.get("enabled"), bool):
            raise ValueError("The saved timed preset settings are invalid.")
        schedule = raw.get("schedule")
        if not isinstance(schedule, dict) or not isinstance(schedule.get("windows"), list):
            raise ValueError("The saved preset schedule is invalid.")
        windows = []
        for window in schedule["windows"]:
            if not isinstance(window, dict):
                raise ValueError("The saved preset time window is invalid.")
            days = window.get("days", EVERY_DAY)
            if not isinstance(days, (list, tuple)):
                raise ValueError("The saved preset window days are invalid.")
            windows.append(PresetWindow(window.get("name"), window.get("start"), window.get("end"), tuple(days)))
        return TimedPreset(raw["enabled"], self._validate_schedule(
            TimedSchedule(schedule.get("default_name"), tuple(windows)), presets, require_default=False,
        ))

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
            schedule = timed.schedule
            library.loading = PresetLoading(
                replace(startup, name=new_name) if startup.name == name else startup,
                replace(timed, schedule=TimedSchedule(
                    new_name if schedule.default_name == name else schedule.default_name,
                    tuple(replace(window, name=new_name) if window.name == name else window
                          for window in schedule.windows),
                )),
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

    def set_timed(self, *, enabled: bool) -> None:
        with self._edit() as library:
            startup, timed = library.loading.startup, library.loading.timed
            if enabled and not timed.enabled and timed.schedule.default_name is None:
                raise ValueError("Choose a default preset before enabling timed loading.")
            library.loading = PresetLoading(
                replace(startup, enabled=False) if enabled else startup,
                replace(timed, enabled=enabled),
            )

    def save_schedule(
        self, schedule: TimedSchedule, *, expected: TimedSchedule, enable: bool = False,
    ) -> None:
        with self._edit() as library:
            startup, timed = library.loading.startup, library.loading.timed
            if timed.schedule != expected:
                raise ValueError("The schedule changed in another window. Reopen the editor to see the latest schedule.")
            schedule = self._validate_schedule(schedule, library.presets)
            library.loading = PresetLoading(
                replace(startup, enabled=False) if enable else startup,
                TimedPreset(timed.enabled or enable, schedule),
            )

    @staticmethod
    def _valid_minute(value: object) -> bool:
        return type(value) is int and 0 <= value < MINUTES_PER_DAY

    def _validate_schedule(
        self, schedule: TimedSchedule, presets: dict[str, FarmingPreset], *, require_default: bool = True,
    ) -> TimedSchedule:
        if require_default or schedule.default_name is not None:
            if not isinstance(schedule.default_name, str) or not schedule.default_name:
                raise ValueError("Choose a default preset.")
            self._require_preset(schedule.default_name, presets)
        segments: list[tuple[int, int, PresetWindow]] = []
        windows = []
        for window in schedule.windows:
            start, end = window.start, window.end
            if not self._valid_minute(start) or not self._valid_minute(end):
                raise ValueError("Choose a valid 24-hour start and end time.")
            if start == end:
                raise ValueError(f"A window starting at {format_schedule_time(start)} needs a different end time.")
            if not isinstance(window.name, str) or not window.name:
                raise ValueError(f"Choose a preset for the window starting at {format_schedule_time(start)}.")
            self._require_preset(window.name, presets)
            if not window.days or any(type(day) is not int or day not in EVERY_DAY for day in window.days):
                raise ValueError(
                    f"Choose at least one valid day for the window starting at {format_schedule_time(start)}."
                )
            window = replace(window, days=tuple(sorted(set(window.days))))
            windows.append(window)
            for first, last in window.weekly_spans():
                segments.append((first, min(last, MINUTES_PER_WEEK), window))
                if last > MINUTES_PER_WEEK:
                    segments.append((0, last - MINUTES_PER_WEEK, window))
        segments.sort(key=lambda segment: segment[0])
        for (_, previous_end, previous), (start, _, window) in zip(segments, segments[1:]):
            if start < previous_end:
                raise ValueError(
                    f"The windows starting at {format_schedule_time(previous.start)} and "
                    f"{format_schedule_time(window.start)} overlap on {WEEKDAY_LABELS[start // MINUTES_PER_DAY]}."
                )
        return replace(schedule, windows=tuple(sorted(windows, key=lambda window: window.start)))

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
                    "version": 4,
                    "presets": library.presets,
                    "loading": asdict(library.loading),
                })
            else:
                write_json(self.path, library.presets)

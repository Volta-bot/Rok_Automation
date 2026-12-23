"""Local library of named farming options shared by controller windows."""

from __future__ import annotations

import json
import sys
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from rok_automation.storage import write_json

FarmingPreset = dict[str, bool | str]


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
        try:
            with self.path.open(encoding="utf-8") as stream:
                presets = json.load(stream)
        except FileNotFoundError:
            return {}
        except ValueError as exc:
            raise ValueError("The saved preset library could not be read.") from exc

        if not isinstance(presets, dict):
            raise ValueError("The saved preset library has an invalid format.")
        names = set()
        for name, options in presets.items():
            if not name or name != name.strip() or name.casefold() in names:
                raise ValueError("The saved preset library contains invalid or duplicate names.")
            names.add(name.casefold())
            self._validate_options(options)
        return presets

    def create(self, name: str, options: FarmingPreset) -> str:
        self._validate_options(options)
        with self._edit() as presets:
            name = self._available_name(name, presets)
            presets[name] = options
        return name

    def overwrite(self, name: str, options: FarmingPreset) -> None:
        self._validate_options(options)
        with self._edit() as presets:
            self._require_preset(name, presets)
            presets[name] = options

    def rename(self, name: str, new_name: str) -> str:
        with self._edit() as presets:
            self._require_preset(name, presets)
            options = presets.pop(name)
            new_name = self._available_name(new_name, presets)
            presets[new_name] = options
        return new_name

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
    def _edit(self) -> Iterator[dict[str, FarmingPreset]]:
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
            presets = self.read()
            yield presets
            write_json(self.path, presets)

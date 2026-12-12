"""Collect template sources from governor profiles seen during farming."""

from dataclasses import dataclass

import cv2

from rok_automation.game.flags import civilization_logging_enabled
from rok_automation.vision.civilization import civilization_key, read_governor_profile


@dataclass
class _Profile:
    name: str
    index: int | None
    email: str | None
    civilization: str = ""
    reads: int = 0


class CivilizationLog:
    def __init__(self, log):
        self._log = log
        self._current: _Profile | None = None
        self._first: dict[str, _Profile] = {}

    def reset(self) -> None:
        self._first.clear()
        self.clear_character()

    def clear_character(self) -> None:
        self._current = None

    def finish_character(self, name: str, index: int | None, email: str | None) -> None:
        self._current = _Profile(name, index, email) if civilization_logging_enabled() else None

    def set_position(self, index: int | None) -> None:
        if self._current is not None and index is not None:
            self._current.index = index

    def observe_profile(self, frame) -> None:
        profile = self._current
        if profile is None or profile.civilization or profile.reads >= 2:
            return
        profile.reads += 1
        try:
            name, civilization = read_governor_profile(frame)
        except (OSError, RuntimeError, ValueError, cv2.error):
            return
        if not civilization:
            return
        profile.name = name or profile.name or "unknown character"
        profile.civilization = civilization
        self._log(f"[Civilization] {profile.name} | {civilization}")
        self._first.setdefault(civilization_key(civilization), profile)

    def log_summary(self) -> None:
        if not self._first:
            return
        self._log("[Civilization] First character per civilization")
        for profile in self._first.values():
            position = str(profile.index + 1) if profile.index is not None else "unknown"
            email = profile.email or "email unknown"
            self._log(f"[Civilization] {profile.civilization} | {profile.name} | starred position {position} | {email}")

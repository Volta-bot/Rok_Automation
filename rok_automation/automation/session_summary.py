"""Saved farming totals and character reports shared by the worker and UI."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from rok_automation.automation.gmail_switcher import GmailIdentity
from rok_automation.logic.resource_selector import Resource, SearchTarget
from rok_automation.runtime import base_state_dir, instance_state_dir, worker_state_file


SESSION_SUMMARY_PATH_ENV = "ROK_SESSION_SUMMARY_PATH"
DEFAULT_SESSION_SUMMARY_PATH = Path(
    os.environ.get(SESSION_SUMMARY_PATH_ENV) or base_state_dir() / "session_summary.json"
)


def worker_summary_path() -> Path:
    override = os.environ.get(SESSION_SUMMARY_PATH_ENV)
    return Path(override) if override else worker_state_file(DEFAULT_SESSION_SUMMARY_PATH)


def gui_summary_path(index: int, primary: Path | None, state_dir: Path) -> Path | None:
    return primary if index == 0 else instance_state_dir(state_dir, index) / "session_summary.json"


@dataclass
class CharacterFailure:
    name: str
    gmail: GmailIdentity | None
    index: int | None
    actions: list[str]
    restart_count: int = 0

    def to_dict(self) -> dict:
        data = {
            "name": self.name,
            "gmail": self.gmail.to_dict() if self.gmail else None,
            "index": self.index,
            "actions": self.actions,
        }
        if self.restart_count:
            data["restart_count"] = self.restart_count
        return data


@dataclass
class SessionSummary:
    targets: list[SearchTarget] = field(default_factory=list)
    character_failures: list[CharacterFailure] = field(default_factory=list)
    status: str | None = None
    completed_target_count: int = 0

    @property
    def current_run_targets(self) -> list[SearchTarget]:
        return self.targets[self.completed_target_count:]

    @property
    def latest_run_targets(self) -> list[SearchTarget]:
        return self.targets if self.status == "complete" else self.current_run_targets

    @property
    def current_run_failures(self) -> list[CharacterFailure]:
        return [] if self.status == "complete" else self.character_failures

    @classmethod
    def load(cls, path: Path | None) -> SessionSummary:
        if path is None:
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        try:
            targets = [
                SearchTarget(Resource(entry["resource"]), entry["level"])
                for entry in data.get("targets", [])
            ]
            failures = [
                CharacterFailure(
                    name=entry["name"],
                    gmail=GmailIdentity.from_dict(entry.get("gmail")),
                    index=entry.get("index"),
                    actions=entry["actions"],
                    restart_count=entry.get("restart_count", 0),
                )
                for entry in data.get("character_failures", [])
            ]
            status = data.get("status")
            # Older reports may include a prefix of marches from completed runs.
            completed_target_count = (
                len(targets) if status == "complete" else data.get("completed_target_count", 0)
            )
            if type(completed_target_count) is not int or not 0 <= completed_target_count <= len(targets):
                raise ValueError("Invalid completed target count")
            if any(type(target.level) is not int for target in targets) or any(
                not isinstance(failure.name, str)
                or (failure.index is not None and type(failure.index) is not int)
                or not isinstance(failure.actions, list)
                or not all(isinstance(action, str) for action in failure.actions)
                or type(failure.restart_count) is not int
                or failure.restart_count < 0
                for failure in failures
            ):
                raise ValueError("Invalid target or character failure")
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid farming summary in {path}") from exc
        return cls(targets, failures, status, completed_target_count)


def character_failure_lines(failures: list[CharacterFailure]) -> Iterator[str]:
    if failures:
        if any(failure.restart_count for failure in failures):
            yield "[Error] RoK character action failures and restarts:"
        else:
            yield "[Error] RoK character action failures:"
    for number, failure in enumerate(failures, start=1):
        gmail = "unknown Gmail"
        if failure.gmail is not None:
            gmail = failure.gmail.email or failure.gmail.label()
        position = failure.index + 1 if failure.index is not None else "?"
        details = []
        if failure.actions:
            details.append(f"Failed to {', '.join(failure.actions)}")
        if failure.restart_count:
            times = "time" if failure.restart_count == 1 else "times"
            details.append(f"Game restart required {failure.restart_count} {times} after an unrecognized screen")
        yield f"[Error] {number}. {failure.name} - {gmail} - position {position} - {' - '.join(details)}"

"""Saved farming totals and character reports shared by the worker and UI."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from typing import Iterator

from rok_automation.automation.gmail_switcher import GmailIdentity
from rok_automation.logic.resource_selector import Resource, SearchTarget
from rok_automation.runtime import base_state_dir, instance_state_dir, worker_state_file
from rok_automation.storage import write_json


SESSION_SUMMARY_PATH_ENV = "ROK_SESSION_SUMMARY_PATH"
FARMING_RUN_ID_ENV = "ROK_FARMING_RUN_ID"
DEFAULT_SESSION_SUMMARY_PATH = Path(
    os.environ.get(SESSION_SUMMARY_PATH_ENV) or base_state_dir() / "session_summary.json"
)


def worker_summary_path() -> Path:
    override = os.environ.get(SESSION_SUMMARY_PATH_ENV)
    return Path(override) if override else worker_state_file(DEFAULT_SESSION_SUMMARY_PATH)


def gui_summary_path(index: int, primary: Path | None, state_dir: Path) -> Path | None:
    return primary if index == 0 else instance_state_dir(state_dir, index) / "session_summary.json"


def close_interrupted_run(path: Path, run_id: str) -> None:
    """Mark the worker's last checkpoint ended after its process has exited."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    if isinstance(data, dict) and data.get("run_id") == run_id and data.get("status") == "running":
        data["status"] = "stopped_by_user"
        write_json(path, data)


@dataclass
class CharacterFailure:
    name: str
    gmail: GmailIdentity | None
    index: int | None
    actions: list[str]
    restart_count: int = 0
    needs_healing: bool = False
    healing_result: str | None = None

    def to_dict(self) -> dict:
        data = {
            "name": self.name,
            "gmail": self.gmail.to_dict() if self.gmail else None,
            "index": self.index,
            "actions": self.actions,
        }
        if self.restart_count:
            data["restart_count"] = self.restart_count
        if self.needs_healing:
            data["needs_healing"] = True
        if self.healing_result is not None:
            data["healing_result"] = self.healing_result
        return data


@dataclass
class RegularDispatch:
    dispatched_at: datetime
    expected_return_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "dispatched_at": self.dispatched_at.isoformat(),
            "expected_return_at": self.expected_return_at.isoformat() if self.expected_return_at else None,
        }


@dataclass
class FarmingReturnReport:
    enabled: bool
    finalized: bool
    dispatch_count: int
    return_times: list[datetime]

    @classmethod
    def from_dict(cls, data: object, dispatch_count: int) -> FarmingReturnReport | None:
        if not isinstance(data, dict):
            return None
        records = data.get("dispatches")
        enabled, finalized = data.get("enabled"), data.get("finalized")
        if not isinstance(records, list) or len(records) != dispatch_count:
            return None
        if type(enabled) is not bool or type(finalized) is not bool:
            return None
        return_times = []
        for record in records:
            if not isinstance(record, dict) or record.get("expected_return_at") is None:
                continue
            try:
                dispatch = datetime.fromisoformat(record["dispatched_at"])
                expected = datetime.fromisoformat(record["expected_return_at"])
                if dispatch.utcoffset() is not None and expected.utcoffset() is not None and expected >= dispatch:
                    return_times.append(expected.astimezone(UTC))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
        return cls(enabled, finalized, dispatch_count, return_times)


def farming_restart_message(
    threshold: int, reports: dict[str, FarmingReturnReport | None], *, enabled_at_launch: bool,
) -> str | None:
    available = [report for report in reports.values() if report is not None]
    if not reports or not (enabled_at_launch or any(report.enabled for report in available)):
        return None
    times = sorted(time for report in available for time in report.return_times)
    missing = [name for name, report in reports.items() if report is None or not report.finalized]
    if missing:
        return (f"[Warning] A farming restart time could not be calculated. "
                f"{len(times)} valid estimates available. Missing final dispatch count for {', '.join(missing)}.")
    total = sum(report.dispatch_count for report in available)
    estimate_count = len(times)
    if not estimate_count:
        return (f"[Warning] A farming restart time could not be calculated. "
                f"No valid return estimates ({total} sent to regular nodes).")
    required = estimate_count * threshold // 100 + 1
    expected = times[required - 1]
    if expected.second or expected.microsecond:
        expected = (expected + timedelta(minutes=1)).replace(second=0, microsecond=0)
    local = expected.astimezone()
    local_hour = local.hour % 12 or 12
    period = "AM" if local.hour < 12 else "PM"
    wait_minutes = max(0, ceil((expected - datetime.now(UTC)).total_seconds() / 60))
    hours, minutes = divmod(wait_minutes, 60)
    return (f"[Farm] Recommended next farming start at {local_hour}:{local.minute:02d} {period} "
            f"(wait {hours:02d}:{minutes:02d}). "
            f"Need {required} of {estimate_count} estimated returns to exceed {threshold}% "
            f"({total} sent to regular nodes).")


@dataclass
class SessionSummary:
    targets: list[SearchTarget] = field(default_factory=list)
    character_failures: list[CharacterFailure] = field(default_factory=list)
    status: str | None = None
    completed_target_count: int = 0
    run_id: str | None = None
    run_start_target_count: int = 0
    previous_run_targets: list[SearchTarget] = field(default_factory=list)
    gathering_returns: FarmingReturnReport | None = None

    @property
    def current_run_targets(self) -> list[SearchTarget]:
        return self.targets[self.completed_target_count:]

    @property
    def dispatched_this_run(self) -> list[SearchTarget]:
        if self.run_id is None:
            return self.targets if self.status == "complete" else self.current_run_targets
        return self.targets[self.run_start_target_count:]

    @property
    def dashboard_current_targets(self) -> list[SearchTarget]:
        return self.dispatched_this_run if self.run_id and self.status == "running" else []

    @property
    def dashboard_last_targets(self) -> list[SearchTarget]:
        return self.previous_run_targets if self.run_id and self.status == "running" else self.dispatched_this_run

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
                    needs_healing=entry.get("needs_healing", False),
                    healing_result=entry.get("healing_result"),
                )
                for entry in data.get("character_failures", [])
            ]
            status = data.get("status")
            run_id = data.get("run_id")
            run_start = data.get("run_start_target_count", 0)
            previous_targets = [
                SearchTarget(Resource(entry["resource"]), entry["level"])
                for entry in data.get("previous_run_targets", [])
            ]
            # Older reports may include a prefix of marches from completed runs.
            completed_target_count = (
                len(targets) if status == "complete" else data.get("completed_target_count", 0)
            )
            if type(completed_target_count) is not int or not 0 <= completed_target_count <= len(targets):
                raise ValueError("Invalid completed target count")
            if (run_id is not None and not isinstance(run_id, str)) or type(run_start) is not int or not 0 <= run_start <= len(targets):
                raise ValueError("Invalid dashboard run checkpoint")
            if any(type(target.level) is not int for target in (*targets, *previous_targets)) or any(
                not isinstance(failure.name, str)
                or (failure.index is not None and type(failure.index) is not int)
                or not isinstance(failure.actions, list)
                or not all(isinstance(action, str) for action in failure.actions)
                or type(failure.restart_count) is not int
                or failure.restart_count < 0
                or type(failure.needs_healing) is not bool
                or failure.healing_result not in (None, "healed", "failed", "unverified", "in_progress")
                for failure in failures
            ):
                raise ValueError("Invalid target or character failure")
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid farming summary in {path}") from exc
        gathering_returns = (
            FarmingReturnReport.from_dict(data.get("gathering_returns"), len(targets) - run_start)
            if run_id is not None else None
        )
        return cls(targets, failures, status, completed_target_count, run_id, run_start, previous_targets,
                   gathering_returns)


def character_failure_lines(failures: list[CharacterFailure]) -> Iterator[str]:
    if failures:
        if any(failure.healing_result in ("healed", "unverified", "in_progress") for failure in failures):
            yield "[Info] RoK character action results"
        elif any(failure.restart_count for failure in failures):
            yield "[Error] RoK character action failures and restarts:"
        else:
            yield "[Error] RoK character action failures:"
    for number, failure in enumerate(failures, start=1):
        gmail = "unknown Gmail"
        if failure.gmail is not None:
            gmail = failure.gmail.email or failure.gmail.label()
        position = failure.index + 1 if failure.index is not None else "?"
        details = []
        healing_started = failure.healing_result == "healed"
        healing_in_progress = failure.healing_result == "in_progress"
        healing_unverified = failure.healing_result == "unverified"
        if failure.actions:
            details.append(f"Failed to {', '.join(failure.actions)}")
        if failure.restart_count:
            times = "time" if failure.restart_count == 1 else "times"
            details.append(f"Game restart required {failure.restart_count} {times} after an unrecognized screen")
        if failure.needs_healing:
            if healing_started:
                details.append("Troop healing started successfully")
            elif healing_in_progress:
                details.append("Troop healing already in progress")
            elif healing_unverified:
                details.append("Troop healing start could not be verified")
            else:
                details.append("Troop needs healing")
                if failure.healing_result == "failed":
                    details.append("Failed to heal")
        level = "Error"
        if not failure.actions and not failure.restart_count:
            if healing_started or healing_in_progress:
                level = "Info"
            elif healing_unverified:
                level = "Warning"
        yield f"[{level}] {number}. {failure.name} - {gmail} - position {position} - {' - '.join(details)}"

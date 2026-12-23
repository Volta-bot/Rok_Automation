"""Local history of estimated yields from confirmed gathering dispatches."""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum
from pathlib import Path

from rok_automation.logic.resource_selector import Resource
from rok_automation.runtime import base_state_dir


FARMING_HISTORY_ENV = "ROK_FARMING_HISTORY_PATH"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS gathering_dispatches (
    event_id TEXT PRIMARY KEY,
    dispatched_at REAL NOT NULL,
    emulator TEXT NOT NULL,
    instance_index INTEGER NOT NULL,
    resource TEXT NOT NULL,
    amount INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS gathering_by_emulator_time
    ON gathering_dispatches (emulator, dispatched_at);
CREATE INDEX IF NOT EXISTS gathering_by_instance_time
    ON gathering_dispatches (emulator, instance_index, dispatched_at);
"""


class FarmingPeriod(Enum):
    RUN = "Current Run", None
    LAST_RUN = "Last Run", None
    WEEK = "Past week", 7
    MONTH = "Past month", 30
    YEAR = "Past year", 365
    ALL = "All time", None

    def __init__(self, label: str, days: int | None) -> None:
        self.label = label
        self.days = days

    @property
    def is_run(self) -> bool:
        return self in (FarmingPeriod.RUN, FarmingPeriod.LAST_RUN)


@dataclass(frozen=True)
class GatheringDispatch:
    event_id: str
    dispatched_at: datetime
    emulator: str
    instance_index: int
    resource: Resource
    amount: int


@dataclass(frozen=True)
class FarmingTotals:
    resources: dict[Resource, int] = field(default_factory=dict)
    marches: int = 0
    recorded_since: datetime | None = None


def farming_history_path() -> Path:
    override = os.environ.get(FARMING_HISTORY_ENV)
    return Path(override) if override else base_state_dir() / "farming_history.sqlite3"


def record_dispatch(path: Path, dispatch: GatheringDispatch) -> None:
    """Commit a confirmed dispatch once, even if the same write is retried."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=2.0)) as connection:
        connection.executescript(_SCHEMA)
        with connection:
            connection.execute(
                """INSERT INTO gathering_dispatches VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(event_id) DO NOTHING""",
                (
                    dispatch.event_id, dispatch.dispatched_at.timestamp(), dispatch.emulator,
                    dispatch.instance_index, dispatch.resource.value, dispatch.amount,
                ),
            )


def read_farming_history(
    path: Path, period: FarmingPeriod, *, emulator: str, instance_index: int | None = None,
    now: datetime | None = None,
) -> FarmingTotals:
    """Read a consistent summary for a single instance or an emulator family."""
    if period.is_run:
        raise ValueError("Run totals come from the session report")
    try:
        path.stat()
    except FileNotFoundError:
        return FarmingTotals()

    end = now if now is not None else datetime.now(UTC)
    scope = "emulator = ?"
    parameters: tuple[str | int | float, ...] = (emulator,)
    if instance_index is not None:
        scope += " AND instance_index = ?"
        parameters += (instance_index,)
    scope += " AND dispatched_at <= ?"
    parameters += (end.timestamp(),)

    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=1.0)) as connection:
        connection.execute("BEGIN")
        recorded_since = connection.execute(
            f"SELECT MIN(dispatched_at) FROM gathering_dispatches WHERE {scope}", parameters,
        ).fetchone()[0]
        if period.days is not None:
            scope += " AND dispatched_at >= ?"
            parameters += ((end - timedelta(days=period.days)).timestamp(),)
        rows = connection.execute(
            f"""SELECT resource, SUM(amount), COUNT(*) FROM gathering_dispatches
                WHERE {scope} GROUP BY resource""", parameters,
        ).fetchall()

    return FarmingTotals(
        {Resource(resource): amount for resource, amount, _ in rows},
        sum(count for _, _, count in rows),
        datetime.fromtimestamp(recorded_since, UTC) if recorded_since is not None else None,
    )

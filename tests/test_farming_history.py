import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rok_automation.automation.farming_history import (
    FarmingPeriod,
    FarmingTotals,
    GatheringDispatch,
    read_farming_history,
    record_dispatch,
)
from rok_automation.logic.resource_selector import Resource


class TestFarmingHistory(unittest.TestCase):
    def setUp(self) -> None:
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "farming.sqlite3"
        self.now = datetime(2026, 3, 9, 12, tzinfo=UTC)

    def test_rolling_periods_include_the_cutoff_and_exclude_future_dispatches(self) -> None:
        for days in (-1, 0, 7, 8, 30, 31, 365, 366):
            record_dispatch(self.path, GatheringDispatch(
                str(days), self.now - timedelta(days=days), "mumu", 0, Resource.WOOD, 1,
            ))
        for period, expected in (
            (FarmingPeriod.WEEK, 2), (FarmingPeriod.MONTH, 4),
            (FarmingPeriod.YEAR, 6), (FarmingPeriod.ALL, 7),
        ):
            with self.subTest(period=period):
                result = read_farming_history(self.path, period, emulator="mumu", now=self.now)
                self.assertEqual(result.resources, {Resource.WOOD: expected})
                self.assertEqual(result.marches, expected)
                self.assertEqual(result.recorded_since, self.now - timedelta(days=366))

    def test_concurrent_writes_are_scoped_and_retries_are_counted_once(self) -> None:
        dispatches = [
            GatheringDispatch(f"{family}-{index}", self.now, family, index, resource, amount)
            for family, index, resource, amount in (
                ("mumu", 0, Resource.FOOD, 100), ("mumu", 1, Resource.GOLD, 50),
                ("other", 0, Resource.FOOD, 10),
            )
        ]
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda event: record_dispatch(self.path, event), dispatches * 2))
        combined = read_farming_history(self.path, FarmingPeriod.ALL, emulator="mumu", now=self.now)
        self.assertEqual(combined.resources, {Resource.FOOD: 100, Resource.GOLD: 50})
        self.assertEqual(combined.marches, 2)
        single = read_farming_history(self.path, FarmingPeriod.ALL, emulator="mumu", instance_index=0, now=self.now)
        self.assertEqual(single.resources, {Resource.FOOD: 100})
        self.assertEqual(single.marches, 1)

    def test_missing_and_invalid_history_have_distinct_outcomes(self) -> None:
        self.assertEqual(read_farming_history(self.path, FarmingPeriod.ALL, emulator="mumu"), FarmingTotals())
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"damaged")
        with self.assertRaises(sqlite3.DatabaseError):
            read_farming_history(self.path, FarmingPeriod.ALL, emulator="mumu")

    def test_empty_period_keeps_the_start_of_available_history(self) -> None:
        first = self.now - timedelta(days=9)
        record_dispatch(self.path, GatheringDispatch("old", first, "mumu", 0, Resource.STONE, 50))
        result = read_farming_history(self.path, FarmingPeriod.WEEK, emulator="mumu", now=self.now)
        self.assertEqual(result, FarmingTotals(recorded_since=first))

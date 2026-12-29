import unittest
from datetime import UTC, datetime, timedelta

from rok_automation.automation.session_summary import FarmingReturnReport, farming_restart_message


class TestFarmingRestart(unittest.TestCase):
    def test_exact_threshold_uses_next_sorted_time_and_handles_ties(self):
        start = datetime(2026, 12, 29, 12, tzinfo=UTC)
        tied = start + timedelta(hours=1)
        reports = {"MuMu 0": FarmingReturnReport(True, True, 5, [tied, start, tied, start])}
        line = farming_restart_message(60, reports, enabled_at_launch=False)
        self.assertIn(f"{tied.astimezone():%Y-%m-%d %H:%M:%S %Z}", line)
        self.assertIn("4 of 5", line)

        # Exactly 90% returning before the last timestamp does not qualify.
        reports = {"MuMu 0": FarmingReturnReport(True, True, 10, [start] * 9 + [tied])}
        line = farming_restart_message(90, reports, enabled_at_launch=True)
        self.assertIn(f"{tied.astimezone():%Y-%m-%d %H:%M:%S %Z}", line)

    def test_insufficient_coverage_and_zero_dispatches_report_valid_count(self):
        start = datetime(2026, 12, 29, 12, tzinfo=UTC)
        for count, times in ((5, [start] * 3), (0, [])):
            with self.subTest(count=count):
                reports = {"MuMu 0": FarmingReturnReport(True, True, count, times)}
                line = farming_restart_message(60, reports, enabled_at_launch=True)
                self.assertIn("restart time could not be calculated", line)
                self.assertIn(f"{len(times)} of {count}", line)

    def test_estimation_off_for_entire_run_produces_no_message(self):
        reports = {"MuMu 0": FarmingReturnReport(False, True, 5, [])}
        self.assertIsNone(farming_restart_message(90, reports, enabled_at_launch=False))

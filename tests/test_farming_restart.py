import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from rok_automation.automation.session_summary import FarmingReturnReport, farming_restart_message


class TestFarmingRestart(unittest.TestCase):
    def test_exact_threshold_uses_next_sorted_time_and_handles_ties(self):
        start = datetime(2026, 12, 29, 12, tzinfo=UTC)
        tied = start + timedelta(hours=1)
        local_time = tied.astimezone().strftime("%I:%M %p").lstrip("0")
        reports = {"MuMu 0": FarmingReturnReport(True, True, 5, [tied, start, tied, start])}
        line = farming_restart_message(60, reports, enabled_at_launch=False)
        self.assertIn(f"start at {local_time} (wait ", line)
        self.assertIn("Need 3 of 4 estimated returns to exceed 60% (5 sent to regular nodes)", line)

        # Exactly 90% returning before the last timestamp does not qualify.
        reports = {"MuMu 0": FarmingReturnReport(True, True, 10, [start] * 9 + [tied])}
        line = farming_restart_message(90, reports, enabled_at_launch=True)
        self.assertIn(f"start at {local_time} (wait ", line)

    def test_missing_estimates_do_not_raise_the_required_return_count(self):
        start = datetime(2026, 12, 29, 12, tzinfo=UTC)
        times = [start + timedelta(minutes=offset) for offset in range(163)]
        reports = {"MuMu 0": FarmingReturnReport(True, True, 164, list(reversed(times)))}
        line = farming_restart_message(90, reports, enabled_at_launch=True)
        expected = times[146].astimezone().strftime("%I:%M %p").lstrip("0")
        self.assertIn(f"start at {expected} (wait ", line)
        self.assertIn("Need 147 of 163 estimated returns to exceed 90% (164 sent to regular nodes)", line)

    def test_recommendation_rounds_the_time_and_wait_up_to_whole_minutes(self):
        expected = datetime(2026, 12, 29, 13, tzinfo=UTC)
        local_time = expected.astimezone().strftime("%I:%M %p").lstrip("0")
        return_time = expected - timedelta(seconds=59)
        reports = {"MuMu 0": FarmingReturnReport(True, True, 1, [return_time])}
        with patch("rok_automation.automation.session_summary.datetime") as clock:
            for now, wait in ((expected - timedelta(seconds=4441), "01:15"),
                              (expected + timedelta(minutes=1), "00:00")):
                with self.subTest(now=now):
                    clock.now.return_value = now
                    line = farming_restart_message(90, reports, enabled_at_launch=True)
                    self.assertIn(f"start at {local_time} (wait {wait})", line)

    def test_midnight_and_noon_have_distinct_twelve_hour_labels(self):
        for hour, label in ((0, "12:00 AM"), (12, "12:00 PM")):
            with self.subTest(hour=hour):
                expected = datetime(2026, 12, 29, hour).astimezone(UTC)
                reports = {"MuMu 0": FarmingReturnReport(True, True, 1, [expected])}
                line = farming_restart_message(90, reports, enabled_at_launch=True)
                self.assertIn(f"start at {label} (wait ", line)

    def test_no_valid_estimates_reports_dispatch_count_without_recommending_a_time(self):
        for count in (5, 0):
            with self.subTest(count=count):
                reports = {"MuMu 0": FarmingReturnReport(True, True, count, [])}
                line = farming_restart_message(60, reports, enabled_at_launch=True)
                self.assertIn("restart time could not be calculated", line)
                self.assertIn(f"No valid return estimates ({count} sent to regular nodes)", line)
                self.assertNotIn("(wait", line)

    def test_estimation_off_for_entire_run_produces_no_message(self):
        reports = {"MuMu 0": FarmingReturnReport(False, True, 5, [])}
        self.assertIsNone(farming_restart_message(90, reports, enabled_at_launch=False))

"""Collect the worker reports for a standalone run or one Master launch."""

from collections.abc import Callable

from rok_automation.automation.session_summary import FarmingReturnReport, SessionSummary, farming_restart_message
from rok_automation.settings import farming_restart_threshold, preference_enabled


class FarmingRestartRun:
    def __init__(self) -> None:
        self.threshold = farming_restart_threshold()
        self.enabled_at_launch = preference_enabled("estimate_farming_time")
        self._workers: dict[str, tuple[str, Callable[[str], None]]] = {}
        self._reports: dict[str, FarmingReturnReport | None] = {}
        self._launch_finished = False

    def register(self, run_id: str, label: str, log: Callable[[str], None]) -> None:
        self._workers[run_id] = label, log

    def finish_worker(self, run_id: str, summary: SessionSummary | None, *, started: bool) -> None:
        if run_id not in self._workers or run_id in self._reports:
            return
        if summary is not None and summary.run_id == run_id:
            self._reports[run_id] = summary.gathering_returns
        elif started:
            self._reports[run_id] = None
        else:
            del self._workers[run_id]
        self._report_if_finished()

    def finish_launch(self) -> None:
        self._launch_finished = True
        self._report_if_finished()

    def _report_if_finished(self) -> None:
        if not self._launch_finished or len(self._reports) != len(self._workers):
            return
        workers, self._workers = self._workers, {}
        reports = {label: self._reports[run_id] for run_id, (label, _) in workers.items()}
        message = farming_restart_message(self.threshold, reports, enabled_at_launch=self.enabled_at_launch)
        self._reports.clear()
        if message is not None:
            for _, log in workers.values():
                log(message)

"""Shared live and historical resource totals for the desktop controllers."""

from __future__ import annotations

import queue
import sqlite3
import threading
import tkinter as tk
from functools import partial
from pathlib import Path
from tkinter import ttk

from rok_automation.automation.farming_history import (
    FarmingPeriod, FarmingTotals, farming_history_path, read_farming_history,
)
from rok_automation.automation.session_summary import SessionSummary
from rok_automation.logic.resource_selector import Resource, SearchTarget, calculate_farmed_resources
from rok_automation.ui.theme import ModernColors


def _sum_run_reports(paths: tuple[Path, ...]) -> FarmingTotals:
    totals = dict.fromkeys(Resource, 0)
    marches = 0
    for path in paths:
        report = SessionSummary.load(path)
        targets = report.latest_run_targets
        marches += len(targets)
        for resource, amount in calculate_farmed_resources(targets).items():
            totals[resource] += amount
    return FarmingTotals(totals, marches)


class ResourceDashboard(tk.Frame):
    """Display estimated dispatch yields, querying local reports off the UI thread."""

    def __init__(self, parent: tk.Misc, scope_text: str, *, history_scope_text: str | None = None) -> None:
        colors = ModernColors
        super().__init__(
            parent, bg=colors.BG_CARD, padx=14, pady=9,
            highlightthickness=1, highlightbackground=colors.BG_BORDER,
        )
        self._scope_text = scope_text
        self._history_scope_text = history_scope_text or scope_text
        self._history_scope: tuple[str, int | None] | None = None
        self._report_paths: tuple[Path, ...] | None = None
        self._run_totals = FarmingTotals()
        self._generation = 0
        self._pending = False
        self._results: queue.SimpleQueue[tuple[int, FarmingTotals | None]] = queue.SimpleQueue()

        heading = tk.Frame(self, bg=colors.BG_CARD)
        heading.pack(fill=tk.X)
        ttk.Label(heading, text="Estimated resources", style="CardTitle.TLabel").pack(side=tk.LEFT)
        self.period_selector = ttk.Combobox(
            heading, values=tuple(period.label for period in FarmingPeriod), width=20,
            state="readonly", style="Dark.TCombobox",
        )
        self.period_selector.current(0)
        self.period_selector.pack(side=tk.RIGHT)
        self.period_selector.bind("<<ComboboxSelected>>", self._on_period_change)
        tk.Frame(self, height=1, bg=colors.BG_BORDER).pack(fill=tk.X, pady=(8, 6))

        metrics = tk.Frame(self, bg=colors.BG_CARD)
        metrics.pack(fill=tk.X)
        metrics.columnconfigure(tuple(range(5)), weight=1, uniform="resource")
        self.amounts: dict[Resource | None, tk.Label] = {}
        for column, resource in enumerate((None, Resource.FOOD, Resource.WOOD, Resource.STONE, Resource.GOLD)):
            ttk.Label(metrics, text=resource.value if resource else "Total", style="CardDesc.TLabel").grid(
                row=0, column=column, sticky="w",
            )
            value = tk.Label(
                metrics, bg=colors.BG_CARD, anchor="w", padx=0, width=1,
                fg=colors.TEXT_PRIMARY if resource else colors.ACCENT_PURPLE,
            )
            value.grid(row=1, column=column, sticky="ew", padx=(0, 4))
            self.amounts[resource] = value
        self.details = ttk.Label(self, style="CardDesc.TLabel")
        self.details.pack(anchor="w", pady=(4, 0))
        self._show(self._run_totals)
        self._poll_id = self.after(500, self._poll)
        self.bind("<Destroy>", lambda _event: self.after_cancel(self._poll_id))

    @property
    def period(self) -> FarmingPeriod:
        return tuple(FarmingPeriod)[self.period_selector.current()]

    def set_history_scope(self, emulator: str, instance_index: int | None = None) -> None:
        if self._history_scope != (emulator, instance_index):
            self._history_scope = emulator, instance_index
            self._generation += 1
            if self.period is not FarmingPeriod.RUN:
                self._loading()
                self._request()

    def set_run_reports(self, paths: tuple[Path, ...]) -> None:
        if self._report_paths != paths:
            self._report_paths = paths
            self._generation += 1
            if not paths:
                self._run_totals = FarmingTotals()
                if self.period is FarmingPeriod.RUN:
                    self._show(self._run_totals)
            self._request()

    def set_run_targets(self, targets: list[SearchTarget]) -> None:
        self._run_totals = FarmingTotals(calculate_farmed_resources(targets), len(targets))
        if self.period is FarmingPeriod.RUN:
            self._show(self._run_totals)

    def _on_period_change(self, _event: tk.Event) -> None:
        self._generation += 1
        if self.period is FarmingPeriod.RUN:
            self._show(self._run_totals)
        else:
            self._loading()
        self._request()

    def _loading(self) -> None:
        self._show(None, "Loading history…" if self._history_scope else "Select an emulator to view history")

    def _show(self, totals: FarmingTotals | None, message: str = "") -> None:
        for resource, widget in self.amounts.items():
            text = "—"
            if totals is not None:
                amount = totals.resources.get(resource, 0) if resource else sum(totals.resources.values())
                text = f"{amount:,}"
            widget.config(text=text, font=("Segoe UI", 11 if len(text) > 11 else 15, "bold"))

        scope = self._scope_text if self.period is FarmingPeriod.RUN else self._history_scope_text
        if totals is not None:
            if self.period is FarmingPeriod.RUN:
                message = f"{totals.marches:,} {'march' if totals.marches == 1 else 'marches'} dispatched"
            elif totals.recorded_since is None:
                message = "No history recorded yet"
            else:
                first_day = totals.recorded_since.astimezone().strftime("%d %b %Y")
                message = f"History since {first_day}"
        if self.period.days is not None:
            message = f"Last {self.period.days} days  ·  {message}"
        self.details.config(text=f"{scope}  ·  {message}")

    def _request(self) -> None:
        if self._pending:
            return
        period = self.period
        if period is FarmingPeriod.RUN and self._report_paths:
            query = partial(_sum_run_reports, self._report_paths)
        elif period is not FarmingPeriod.RUN and self._history_scope is not None:
            emulator, index = self._history_scope
            query = partial(read_farming_history, farming_history_path(), period, emulator=emulator, instance_index=index)
        else:
            return
        self._pending = True
        generation = self._generation

        def read() -> None:
            try:
                totals = query()
            except (OSError, ValueError, sqlite3.Error):
                totals = None
            self._results.put((generation, totals))

        threading.Thread(target=read, daemon=True).start()

    def _poll(self) -> None:
        if not self._results.empty():
            generation, totals = self._results.get_nowait()
            self._pending = False
            if generation == self._generation:
                if self.period is FarmingPeriod.RUN:
                    if totals is not None:
                        self._run_totals = totals
                    self._show(totals, "Run totals unavailable")
                else:
                    self._show(totals, "History unavailable")
        self._request()
        self._poll_id = self.after(500, self._poll)

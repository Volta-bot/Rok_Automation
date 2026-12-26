"""Shared live and historical resource totals for the desktop controllers."""

from __future__ import annotations

import queue
import sqlite3
import threading
import tkinter as tk
from functools import partial
from pathlib import Path
from tkinter import font as tkfont, ttk

from rok_automation.automation.farming_history import (
    FarmingPeriod, FarmingTotals, farming_history_path, read_farming_history,
)
from rok_automation.automation.session_summary import SessionSummary
from rok_automation.logic.resource_selector import Resource, SearchTarget, calculate_farmed_resources
from rok_automation.ui.icons import icon_image
from rok_automation.ui.rounded import round_corners
from rok_automation.ui.theme import BODY_FONT, BOLD_FONT, ModernColors


def _sum_run_reports(paths: tuple[Path, ...], period: FarmingPeriod) -> FarmingTotals:
    totals = dict.fromkeys(Resource, 0)
    marches = 0
    for path in paths:
        report = SessionSummary.load(path)
        targets = report.dashboard_current_targets if period is FarmingPeriod.RUN else report.dashboard_last_targets
        marches += len(targets)
        for resource, amount in calculate_farmed_resources(targets).items():
            totals[resource] += amount
    return FarmingTotals(totals, marches)


class ResourceDashboard(tk.Frame):
    """Display estimated dispatch yields, querying local reports off the UI thread."""

    def __init__(
        self, parent: tk.Misc, scope_text: str, *, history_scope_text: str | None = None, scale: float = 1.0,
    ) -> None:
        colors = ModernColors
        super().__init__(
            parent, bg=colors.BG_CARD, padx=14, pady=9,
            highlightthickness=1, highlightbackground=colors.BG_BORDER,
        )
        round_corners(self, round(13 * scale))
        self._scope_text = scope_text
        self._history_scope_text = history_scope_text or scope_text
        self._history_scope: tuple[str, int | None] | None = None
        self._report_paths: tuple[Path, ...] | None = None
        self._run_totals = dict.fromkeys((FarmingPeriod.RUN, FarmingPeriod.LAST_RUN), FarmingTotals())
        self._generation = 0
        self._pending = False
        self._results: queue.SimpleQueue[tuple[int, FarmingTotals | None]] = queue.SimpleQueue()
        self._value_fonts = tuple(tkfont.Font(root=self, family=BODY_FONT[0], size=size, weight="bold") for size in (17, 14, 12, 10))
        self._value_text: dict[tk.Label, str] = {}

        heading = tk.Frame(self, bg=colors.BG_CARD)
        heading.pack(fill=tk.X)
        ttk.Label(heading, text="Estimated resources", style="CardTitle.TLabel").pack(side=tk.LEFT)
        self.period_selector = ttk.Combobox(
            heading, values=tuple(period.label for period in FarmingPeriod), width=14,
            state="readonly", style="Dark.TCombobox", font=BODY_FONT,
        )
        self.period_selector.current(0)
        self.period_selector.pack(side=tk.RIGHT)
        self.period_selector.bind("<<ComboboxSelected>>", self._on_period_change)
        metrics = tk.Frame(self, bg=colors.BG_CARD)
        metrics.pack(fill=tk.X, pady=(9, 0))
        metrics.columnconfigure(tuple(range(5)), weight=1, uniform="resource")
        self.amounts: dict[Resource | None, tk.Label] = {}
        tiles = (
            (None, "totals", "#1a353b", colors.ACCENT_TEAL),
            (Resource.FOOD, "food", "#192d27", "#92e1b5"),
            (Resource.WOOD, "wood", "#302822", "#edba94"),
            (Resource.STONE, "stone", "#252e38", "#c4d4e3"),
            (Resource.GOLD, "gold", "#312b1c", "#f3d182"),
        )
        for column, (resource, icon, background, foreground) in enumerate(tiles):
            tile = tk.Frame(metrics, bg=background, padx=round(8 * scale), pady=round(6 * scale))
            tile.grid(row=0, column=column, sticky="nsew", padx=(0, 6) if column < 4 else 0)
            round_corners(tile, round(9 * scale))
            label = tk.Label(
                tile, text=resource.value if resource else "Total", image=icon_image(tile, icon, foreground),
                compound=tk.LEFT, bg=background, fg=foreground, font=BOLD_FONT, padx=0, pady=0,
            )
            label.pack(anchor="w")
            value = tk.Label(
                tile, bg=background, anchor="w", padx=0, width=1,
                fg=foreground if resource is None else colors.TEXT_PRIMARY,
            )
            value.pack(fill=tk.X)
            value.bind("<Configure>", lambda event: self._fit_amount(event.widget))
            self.amounts[resource] = value
        self.details = ttk.Label(self, style="CardDesc.TLabel")
        self.details.pack(anchor="w", pady=(4, 0))
        self._show(self._run_totals[self.period])
        self._poll_id = self.after(500, self._poll)
        self.bind("<Destroy>", lambda _event: self.after_cancel(self._poll_id))

    @property
    def period(self) -> FarmingPeriod:
        return tuple(FarmingPeriod)[self.period_selector.current()]

    def set_history_scope(self, emulator: str, instance_index: int | None = None) -> None:
        if self._history_scope != (emulator, instance_index):
            self._history_scope = emulator, instance_index
            self._generation += 1
            if not self.period.is_run:
                self._loading()
                self._request()

    def set_run_reports(self, paths: tuple[Path, ...]) -> None:
        if self._report_paths != paths:
            self._report_paths = paths
            self._generation += 1
            if not paths:
                self._run_totals = dict.fromkeys(self._run_totals, FarmingTotals())
                if self.period.is_run:
                    self._show(self._run_totals[self.period])
            self._request()

    def set_run_targets(self, period: FarmingPeriod, targets: list[SearchTarget]) -> None:
        self._run_totals[period] = FarmingTotals(calculate_farmed_resources(targets), len(targets))
        if self.period is period:
            self._show(self._run_totals[period])

    def _on_period_change(self, _event: tk.Event) -> None:
        self._generation += 1
        if self.period.is_run:
            self._show(self._run_totals[self.period])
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
            self._value_text[widget] = text
            self._fit_amount(widget)

        scope = self._scope_text if self.period.is_run else self._history_scope_text
        if totals is not None:
            if self.period.is_run:
                message = f"{totals.marches:,} {'march' if totals.marches == 1 else 'marches'} dispatched"
            elif totals.recorded_since is None:
                message = "No history recorded yet"
            else:
                first_day = totals.recorded_since.astimezone().strftime("%d %b %Y")
                message = f"History since {first_day}"
        if self.period.days is not None:
            message = f"Last {self.period.days} days  ·  {message}"
        self.details.config(text=f"{scope}  ·  {message}")

    def _fit_amount(self, widget: tk.Label) -> None:
        text = self._value_text.get(widget, "0")
        width = widget.winfo_width()
        font = self._value_fonts[0]
        if width > 20:
            font = next((candidate for candidate in self._value_fonts if candidate.measure(text) <= width), None)
            if font is None:
                amount = int(text.replace(",", "")) if text != "—" else 0
                for divisor, suffix in ((10**12, "T"), (10**9, "B"), (10**6, "M")):
                    if amount >= divisor:
                        text = f"{amount / divisor:.2f}{suffix}"
                        break
                font = self._value_fonts[-1]
        if widget.cget("text") != text or widget.cget("font") != str(font):
            widget.configure(text=text, font=font)

    def _request(self) -> None:
        if self._pending:
            return
        period = self.period
        if period.is_run and self._report_paths:
            query = partial(_sum_run_reports, self._report_paths, period)
        elif not period.is_run and self._history_scope is not None:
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
                if self.period.is_run:
                    if totals is not None:
                        self._run_totals[self.period] = totals
                    self._show(totals, "Run totals unavailable")
                else:
                    self._show(totals, "History unavailable")
        self._request()
        self._poll_id = self.after(500, self._poll)

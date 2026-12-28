"""Editor for the shared timed preset schedule."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from rok_automation.ui.branding import brand_window
from rok_automation.ui.farming_presets import (
    EVERY_DAY, WEEKDAY_LABELS, FarmingPresetStore, PresetWindow, TimedSchedule, format_schedule_time,
)
from rok_automation.ui.icons import set_button_icon
from rok_automation.ui.theme import BODY_FONT, ModernColors, scrollable_workspace


class PresetScheduleDialog(tk.Toplevel):
    def __init__(
        self, parent: tk.Misc, store: FarmingPresetStore, schedule: TimedSchedule, names: list[str], *,
        enable_on_save: bool, on_save: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.withdraw()
        self.title("Edit time window")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=ModernColors.BG_CARD)
        brand_window(self)
        self.bind("<Escape>", lambda _event: self.destroy())

        self._store = store
        self._original = schedule
        self._windows = list(schedule.windows)
        self._names = names
        self.enable_on_save = enable_on_save
        self._on_save = on_save
        self._editing: int | None = None
        self._row_buttons: list[ttk.Button] = []
        self._error = tk.StringVar(self)
        self._hint = tk.StringVar(self)
        self._default = tk.StringVar(self, value=schedule.default_name or "")
        self._days = tuple(tk.BooleanVar(self) for _ in EVERY_DAY)
        self._preset = tk.StringVar(self)

        panel = ttk.Frame(self, style="Card.TFrame", padding=16)
        panel.pack(fill=tk.BOTH, expand=True)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        default = ttk.Frame(panel, style="Card.TFrame")
        default.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ttk.Label(default, text="Default preset", style="CardTitle.TLabel").pack(side=tk.LEFT, padx=(0, 12))
        self.default_selector = self._preset_selector(default, self._default)
        self.default_selector.pack(side=tk.LEFT, fill=tk.X, expand=True)

        windows = ttk.Frame(panel, style="Card.TFrame")
        windows.grid(row=1, column=0, sticky="nsew")
        toolbar = ttk.Frame(windows, style="Card.TFrame")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(toolbar, text="Local time (24-hour)", style="Settings.Description.TLabel").pack(side=tk.LEFT)
        self.add_button = self._icon_button(toolbar, "add", "Add time window", self._begin_edit)
        self.add_button.pack(side=tk.RIGHT)
        self._rows = scrollable_workspace(windows, padding=0)

        self._form = ttk.Frame(panel, style="Card.TFrame", padding=(0, 8))
        self._form.grid(row=2, column=0, sticky="ew")
        self._form.columnconfigure(2, weight=1)
        for column, text in enumerate(("Start (HH:MM)", "End (HH:MM)", "Preset")):
            ttk.Label(self._form, text=text, style="Settings.Description.TLabel").grid(
                row=0, column=column, sticky="w", padx=(0, 8),
            )
        self.start_hour, self.start_minute = self._time_selectors(0)
        self.end_hour, self.end_minute = self._time_selectors(1)
        self._preset_selector(self._form, self._preset).grid(row=1, column=2, sticky="ew", pady=(4, 0))
        days = ttk.Frame(self._form, style="Card.TFrame")
        days.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(days, text="Days", style="Settings.Description.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        for label, selected in zip(WEEKDAY_LABELS, self._days):
            ttk.Checkbutton(days, text=label, variable=selected, style="Settings.TCheckbutton").pack(side=tk.LEFT)
        self.apply_button = ttk.Button(self._form, style="Workspace.TButton", command=self._apply_row)
        self.apply_button.grid(row=3, column=2, sticky="e", pady=(6, 0))
        ttk.Button(self._form, text="Cancel edit", style="Workspace.TButton", command=self._end_edit).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 0),
        )
        self._form.grid_remove()

        feedback = ttk.Frame(panel, style="Card.TFrame")
        feedback.grid(row=3, column=0, sticky="ew")
        ttk.Label(feedback, textvariable=self._error, style="Settings.Description.TLabel",
                  foreground=ModernColors.ACCENT_RED, wraplength=self.winfo_pixels("320p")).pack(anchor="w")
        ttk.Label(feedback, textvariable=self._hint, style="Settings.Description.TLabel").pack(anchor="w")

        actions = ttk.Frame(panel, style="Card.TFrame")
        actions.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(actions, text="Cancel", style="Workspace.TButton", command=self.destroy).pack(side=tk.RIGHT)
        self.save_button = ttk.Button(actions, text="Save", style="Workspace.TButton", command=self._save)
        self.save_button.pack(side=tk.RIGHT, padx=(0, 8))
        if not names:
            self.add_button.state(["disabled"])
            self.save_button.state(["disabled"])
            self._error.set("Save a farming preset in Automation Options or Launch Options first.")
        self._draw_windows()
        self.geometry(f"{self.winfo_pixels('440p')}x{self.winfo_pixels('350p')}")
        self.minsize(self.winfo_pixels("345p"), self.winfo_pixels("330p"))
        self.deiconify()
        self.default_selector.focus_set()

    def _preset_selector(self, parent: ttk.Frame, value: tk.StringVar) -> ttk.Combobox:
        return ttk.Combobox(
            parent, textvariable=value, values=self._names, state="readonly" if self._names else tk.DISABLED,
            font=BODY_FONT, style="Preset.Dark.TCombobox", width=20,
        )

    def _time_selectors(self, column: int) -> tuple[ttk.Combobox, ttk.Combobox]:
        fields = ttk.Frame(self._form, style="Card.TFrame")
        fields.grid(row=1, column=column, sticky="w", padx=(0, 8), pady=(4, 0))
        hour, minute = (
            ttk.Combobox(fields, values=tuple(f"{value:02d}" for value in range(limit)), width=2,
                         state="readonly", font=BODY_FONT, style="Preset.Dark.TCombobox")
            for limit in (24, 60)
        )
        hour.pack(side=tk.LEFT)
        ttk.Label(fields, text=":", style="Settings.Description.TLabel").pack(side=tk.LEFT, padx=3)
        minute.pack(side=tk.LEFT)
        return hour, minute

    def _icon_button(
        self, parent: ttk.Frame, icon: str, label: str, command: Callable[[], None],
    ) -> ttk.Button:
        button = ttk.Button(parent, text=label, style="Workspace.TButton", command=command, takefocus=True)
        set_button_icon(button, icon, ModernColors.TEXT_PRIMARY, ModernColors.TEXT_MUTED)
        button.configure(compound="image")
        for event in ("<Enter>", "<FocusIn>"):
            button.bind(event, lambda _event: self._hint.set(label), add=True)
        for event in ("<Leave>", "<FocusOut>"):
            button.bind(event, lambda _event: self._hint.set(""), add=True)
        return button

    def _draw_windows(self) -> None:
        for child in self._rows.winfo_children():
            child.destroy()
        self._row_buttons.clear()
        self._rows.columnconfigure(6, weight=1)
        for column, text in enumerate(("Start", "End", "Days", "Preset")):
            ttk.Label(self._rows, text=text, style="CardTitle.TLabel").grid(
                row=0, column=2 * column, sticky="w", padx=8, pady=(0, 5),
            )
        if self._windows:
            for column in (1, 3, 5, 7):
                tk.Frame(self._rows, bg=ModernColors.BG_BORDER, width=1).grid(
                    row=0, column=column, rowspan=2 * len(self._windows) + 1, sticky="ns",
                )
        for index, window in enumerate(self._windows):
            row = 2 * (index + 1)
            tk.Frame(self._rows, bg=ModernColors.BG_BORDER, height=1).grid(
                row=row - 1, column=0, columnspan=9, sticky="ew",
            )
            days = "Every day" if window.days == EVERY_DAY else ", ".join(WEEKDAY_LABELS[day] for day in window.days)
            values = (format_schedule_time(window.start), format_schedule_time(window.end), days, window.name)
            for column, text in enumerate(values):
                ttk.Label(
                    self._rows, text=text, style="Settings.Description.TLabel",
                    wraplength=self.winfo_pixels("90p") if column == 2 else 0,
                ).grid(row=row, column=2 * column, sticky="w", padx=8, pady=2)
            actions = ttk.Frame(self._rows, style="Card.TFrame")
            actions.grid(row=row, column=8, padx=6, pady=2)
            edit = self._icon_button(
                actions, "edit", f"Edit {format_schedule_time(window.start)} window",
                lambda row=index: self._begin_edit(row),
            )
            delete = self._icon_button(
                actions, "delete", f"Delete {format_schedule_time(window.start)} window",
                lambda row=index: self._delete_row(row),
            )
            edit.pack(side=tk.LEFT, padx=(0, 4))
            delete.pack(side=tk.LEFT)
            self._row_buttons.extend((edit, delete))
        if not self._windows:
            ttk.Label(self._rows, text="No time windows", style="Settings.Description.TLabel").grid(
                row=1, column=0, columnspan=9, sticky="w", padx=8, pady=4,
            )

    def _begin_edit(self, index: int | None = None) -> None:
        self._editing = index
        window = self._windows[index] if index is not None else None
        for hour, minute, value in (
            (self.start_hour, self.start_minute, window.start if window else None),
            (self.end_hour, self.end_minute, window.end if window else None),
        ):
            if value is None:
                hour.set("")
                minute.set("")
            else:
                hour.current(value // 60)
                minute.current(value % 60)
        days = window.days if window else EVERY_DAY
        for day, selected in enumerate(self._days):
            selected.set(day in days)
        self._preset.set(window.name if window else self._default.get())
        self.apply_button.configure(text="Update window" if window else "Add window")
        self._error.set("")
        for button in (self.add_button, *self._row_buttons):
            button.state(["disabled"])
        self._form.grid()
        self.start_hour.focus_set()

    def _end_edit(self) -> None:
        self._form.grid_remove()
        self._editing = None
        self._error.set("")
        for button in (self.add_button, *self._row_buttons):
            button.state(["!disabled"])
        self.add_button.focus_set()

    @staticmethod
    def _selected_time(hour: ttk.Combobox, minute: ttk.Combobox, label: str) -> int:
        hours, minutes = hour.current(), minute.current()
        if hours < 0 or minutes < 0:
            raise ValueError(f"Choose an hour and minute for the {label} time.")
        return hours * 60 + minutes

    def _apply_row(self) -> bool:
        try:
            start = self._selected_time(self.start_hour, self.start_minute, "start")
            end = self._selected_time(self.end_hour, self.end_minute, "end")
            if start == end:
                raise ValueError("Choose different start and end times.")
            days = tuple(day for day, selected in enumerate(self._days) if selected.get())
            if not days:
                raise ValueError("Choose at least one day for this window.")
            name = self._preset.get()
            if name not in self._names:
                raise ValueError("Choose a saved preset for this window.")
        except ValueError as exc:
            self._error.set(str(exc))
            return False
        window = PresetWindow(name, start, end, days)
        if self._editing is None:
            self._windows.append(window)
        else:
            self._windows[self._editing] = window
        self._windows.sort(key=lambda item: item.start)
        self._end_edit()
        self._draw_windows()
        return True

    def _delete_row(self, index: int) -> None:
        del self._windows[index]
        self._error.set("")
        self._hint.set("")
        self._draw_windows()
        self.add_button.focus_set()

    def _save(self) -> None:
        if self._form.winfo_manager() and not self._apply_row():
            return
        try:
            self._store.save_schedule(
                TimedSchedule(self._default.get() or None, tuple(self._windows)),
                expected=self._original, enable=self.enable_on_save,
            )
        except (OSError, ValueError) as exc:
            self._error.set(str(exc))
            return
        self.destroy()
        self._on_save()

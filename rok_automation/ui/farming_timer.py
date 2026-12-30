"""One-shot countdown controls for the standalone Single Controller."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from time import monotonic_ns
from tkinter import ttk

from rok_automation.ui.branding import brand_window
from rok_automation.ui.theme import BODY_FONT, BOLD_FONT, ModernColors


_SECOND_NS = 1_000_000_000
_MAX_HOURS = 9999


def _duration_parts(seconds: int) -> tuple[int, int, int]:
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return hours, minutes, seconds


class FarmingTimerControls(ttk.Frame):
    def __init__(
        self, parent: tk.Misc, *, start_error: Callable[[], str], on_expire: Callable[[], None],
    ) -> None:
        super().__init__(parent, style="Card.TFrame")
        self._start_error = start_error
        self._on_expire = on_expire
        self._duration = 0
        self._deadline: int | None = None
        self._generation = 0
        self._tick_id: str | None = None
        self._editor: tk.Toplevel | None = None

        ttk.Label(self, text="Auto Farm Timer", style="CardTitle.TLabel", font=BOLD_FONT).grid(
            row=0, column=0, padx=(0, 8),
        )
        self.readout = ttk.Label(
            self, style="CardDesc.TLabel", foreground=ModernColors.TEXT_PRIMARY,
            width=len(f"{_MAX_HOURS}:59:59"), anchor="center",
        )
        self.readout.grid(row=0, column=1, padx=(0, 8))
        self.toggle_button = ttk.Button(
            self, style="Workspace.TButton", width=7, command=self._toggle,
        )
        self.toggle_button.grid(row=0, column=2, padx=(0, 8))
        self.set_button = ttk.Button(self, text="Set timer", style="Workspace.TButton", command=self._open_editor)
        self.set_button.grid(row=0, column=3)
        self.refresh()

    def refresh(self) -> None:
        active = self._deadline is not None
        remaining = self._duration
        if self._deadline is not None:
            remaining = max(0, (self._deadline - monotonic_ns() + _SECOND_NS - 1) // _SECOND_NS)
        hours, minutes, seconds = _duration_parts(remaining)
        self.readout.configure(text=f"{hours:02d}:{minutes:02d}:{seconds:02d}")
        self.toggle_button.configure(text="Stop" if active else "Start")
        self.toggle_button.state(["!disabled" if active or (self._duration and not self._start_error()) else "disabled"])

    def stop(self) -> None:
        if self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None
        self._generation += 1
        self._deadline = None
        self.refresh()

    def clear(self, *, restore_focus: bool = True) -> None:
        self._duration = 0
        self.stop()
        self._close_editor(restore_focus=restore_focus)

    def _toggle(self) -> None:
        if self._deadline is not None:
            self.stop()
        elif self._duration and not self._start_error():
            self._start(self._duration)

    def _start(self, duration: int) -> None:
        self.stop()
        self._duration = duration
        self._deadline = monotonic_ns() + duration * _SECOND_NS
        self._tick(self._generation)

    def _tick(self, generation: int) -> None:
        if generation != self._generation or self._deadline is None:
            return
        self._tick_id = None
        remaining = self._deadline - monotonic_ns()
        if remaining <= 0:
            self.stop()
            self._close_editor(restore_focus=False)
            self._on_expire()
            return
        self.refresh()
        to_next_second = (remaining - 1) % _SECOND_NS + 1
        self._tick_id = self.after((to_next_second + 999_999) // 1_000_000, self._tick, generation)

    def _close_editor(self, *, restore_focus: bool = True) -> None:
        if self._editor is not None:
            self._editor.destroy()
            self._editor = None
            if restore_focus:
                self.set_button.focus_set()

    def _open_editor(self) -> None:
        if self._editor is not None:
            self._editor.lift()
            return
        owner = self.winfo_toplevel()
        dialog = self._editor = tk.Toplevel(owner)
        dialog.withdraw()
        dialog.title("Set timer")
        dialog.transient(owner)
        dialog.resizable(False, False)
        dialog.configure(bg=ModernColors.BG_CARD)
        brand_window(dialog)
        dialog.protocol("WM_DELETE_WINDOW", self._close_editor)
        dialog.bind("<Escape>", lambda _event: self._close_editor())

        panel = ttk.Frame(dialog, padding=16, style="Card.TFrame")
        panel.pack(fill=tk.BOTH, expand=True)
        style = ttk.Style(dialog)
        style.configure(
            "Timer.TSpinbox", padding=(6, 4), fieldbackground=ModernColors.BG_DARK,
            background=ModernColors.BG_CARD_LIGHT, foreground=ModernColors.TEXT_PRIMARY,
            bordercolor=ModernColors.BG_BORDER, lightcolor=ModernColors.BG_DARK, darkcolor=ModernColors.BG_DARK,
            arrowcolor=ModernColors.TEXT_PRIMARY, insertcolor=ModernColors.TEXT_PRIMARY,
            selectbackground=ModernColors.BG_FOCUS, selectforeground=ModernColors.TEXT_PRIMARY,
        )
        style.map("Timer.TSpinbox", bordercolor=[("focus", ModernColors.ACCENT_TEAL)])
        values = tuple(tk.StringVar(dialog, value=f"{part:02d}") for part in _duration_parts(self._duration))
        fields = []
        limits = (_MAX_HOURS, 59, 59)
        for column, (label, value, upper) in enumerate(zip(("Hours", "Minutes", "Seconds"), values, limits)):
            ttk.Label(panel, text=label, style="CardTitle.TLabel").grid(row=0, column=column, sticky="w", padx=6)
            field = ttk.Spinbox(
                panel, textvariable=value, from_=0, to=upper, width=7, format="%02.0f",
                font=BODY_FONT, style="Timer.TSpinbox",
            )
            field.grid(row=1, column=column, sticky="ew", padx=6, pady=(4, 0))
            fields.append(field)

        error = tk.StringVar(dialog)
        ttk.Label(panel, style="CardDesc.TLabel", textvariable=error, foreground=ModernColors.ACCENT_RED,
                  wraplength=dialog.winfo_pixels("200p")).grid(row=2, column=0, columnspan=3, sticky="w", padx=6)

        def duration() -> int:
            parts = [value.get().strip() for value in values]
            if not all(part.isascii() and part.isdecimal() for part in parts):
                raise ValueError("Enter whole numbers for hours, minutes, and seconds.")
            hours, minutes, seconds = map(int, parts)
            if hours > _MAX_HOURS or minutes > 59 or seconds > 59:
                raise ValueError(f"Enter 0–{_MAX_HOURS} hours and 0–59 minutes and seconds.")
            return hours * 3600 + minutes * 60 + seconds

        def submit() -> None:
            try:
                seconds = duration()
                if seconds == self._duration and self._duration:
                    self.clear()
                    return
                problem = "Set a duration greater than zero." if not seconds else self._start_error()
                if problem:
                    raise ValueError(problem)
            except ValueError as exc:
                error.set(str(exc))
                return
            self._close_editor()
            self._start(seconds)

        action = ttk.Button(panel, style="Workspace.TButton", width=13, command=submit)
        action.grid(row=3, column=0, columnspan=3, sticky="e", padx=6, pady=(8, 0))

        def update_action(*_args: str) -> None:
            error.set("")
            try:
                clear = bool(self._duration and duration() == self._duration)
            except ValueError:
                clear = False
            action.configure(text="Clear timer" if clear else "Start timer")

        traces = [(value, value.trace_add("write", update_action)) for value in values]

        def remove_traces(event: tk.Event) -> None:
            if event.widget == dialog:
                for value, trace_id in traces:
                    value.trace_remove("write", trace_id)

        dialog.bind("<Destroy>", remove_traces)
        update_action()
        dialog.deiconify()
        dialog.update_idletasks()
        dialog.grab_set()
        fields[0].focus_set()

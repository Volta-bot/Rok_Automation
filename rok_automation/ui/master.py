"""Compact launcher for a group of MuMu-bound Single Controllers."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime
from tkinter import ttk

from rok_automation.game.display import enable_dpi_awareness
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.emulators.mumu import mumu
from rok_automation.game.error_screenshots import error_run_start_time, error_screenshot_run
from rok_automation.game.rok_launch import prepare_rok_instance
from rok_automation.ui.app import (
    ADDITIONAL_FARMING_OPTIONS,
    CORE_FARMING_OPTIONS,
    ERROR_PNG_LABEL,
    FORGE_MATERIALS,
    ModernColors as Colors,
    ROKAutomationApp,
    build_resource_override_dropdown,
    create_farming_options,
    hide_console_window,
    save_cuda_ocr_option,
)
from rok_automation.ui.rounded import round_corners


@dataclass
class InstanceRow:
    instance: EmulatorInstance
    selected: tk.BooleanVar
    status: ttk.Label


class MasterController:
    def __init__(self, root: tk.Tk, *, display_scale: float = 1.0) -> None:
        self.root = root
        self.display_scale = display_scale
        self.options = create_farming_options(root)
        self.rows: dict[int, InstanceRow] = {}
        self.controllers: dict[int, ROKAutomationApp] = {}
        self.pending: set[int] = set()
        self.events = queue.SimpleQueue()
        self.refreshing = False
        self.closed = False

        root.title("ROKauto — Master Controller")
        root.configure(bg=Colors.BG_DARK, padx=16, pady=12)
        root.geometry(f"{round(560 * display_scale)}x{round(464 * display_scale)}")
        root.minsize(round(510 * display_scale), round(430 * display_scale))
        root.protocol("WM_DELETE_WINDOW", self.close)
        ROKAutomationApp.setup_styles(root)
        self._build()
        self.refresh()
        self._poll_id = root.after(50, self._poll_events)

    def _build(self) -> None:
        ttk.Label(self.root, text="Master Controller", style="Title.TLabel").pack(anchor="w")

        instances = self._card(expand=True)
        header = ttk.Frame(instances, style="Card.TFrame")
        header.pack(fill=tk.X)
        ttk.Label(header, text="MuMu instances", style="CardTitle.TLabel").pack(side=tk.LEFT)
        self.refresh_button = ttk.Button(header, text="Refresh", command=self.refresh)
        self.refresh_button.pack(side=tk.RIGHT)

        body = ttk.Frame(instances, style="Card.TFrame")
        body.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.instance_canvas = tk.Canvas(body, bg=Colors.BG_CARD, highlightthickness=0, height=70)
        self.instance_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll = ttk.Scrollbar(body, orient=tk.VERTICAL, command=self.instance_canvas.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.instance_canvas.configure(yscrollcommand=scroll.set)
        self.instance_list = ttk.Frame(self.instance_canvas, style="Card.TFrame")
        self.instance_list.columnconfigure(0, weight=1)
        content = self.instance_canvas.create_window(0, 0, anchor="nw", window=self.instance_list)
        self.instance_canvas.bind("<Configure>", lambda e: self.instance_canvas.itemconfigure(content, width=e.width))
        self.instance_list.bind(
            "<Configure>", lambda e: self.instance_canvas.configure(scrollregion=self.instance_canvas.bbox("all")),
        )
        self.instance_canvas.bind("<MouseWheel>", self._scroll_instances)

        options = self._card()
        columns = ttk.Frame(options, style="Card.TFrame")
        columns.pack(fill=tk.X)
        columns.columnconfigure((0, 1), weight=1)
        groups = (
            ("Core Farming Options", CORE_FARMING_OPTIONS),
            ("Additional Automation Options", ADDITIONAL_FARMING_OPTIONS),
        )
        for column, (title, group) in enumerate(groups):
            panel = ttk.Frame(columns, style="Card.TFrame")
            panel.grid(row=0, column=column, sticky="nw")
            ttk.Label(panel, text=title, style="CardTitle.TLabel").pack(anchor="w", pady=(0, 5))
            for name, label, _ in group:
                row = ttk.Frame(panel, style="Card.TFrame")
                row.pack(fill=tk.X, pady=2)
                checkbox = ttk.Checkbutton(
                    row, text=f"{label} (planned)" if name == "opt_train_troops" else label,
                    variable=self.options[name], style="Dark.TCheckbutton",
                )
                checkbox.pack(side=tk.LEFT)
                if name == "opt_cuda_ocr":
                    checkbox.config(command=lambda: save_cuda_ocr_option(self.options["opt_cuda_ocr"], self.root))
                    if getattr(sys, "frozen", False):
                        checkbox.state(["disabled"])
                if name == "opt_override_resource":
                    build_resource_override_dropdown(row, self.options["opt_override_resource_choice"]).pack(
                        side=tk.LEFT, padx=(5, 0),
                    )
                elif name == "opt_auto_forge":
                    ttk.Combobox(
                        row, textvariable=self.options["opt_forge_material"], values=FORGE_MATERIALS,
                        state="readonly", width=8, style="Dark.TCombobox", font=("Segoe UI", 9),
                    ).pack(side=tk.LEFT, padx=(5, 0))

        footer = tk.Frame(self.root, bg=Colors.BG_DARK)
        footer.pack(fill=tk.X, pady=(10, 0))
        self.start_button = tk.Button(
            footer, text="Start", command=self.start, font=("Segoe UI", 10, "bold"),
            bg=Colors.ACCENT_GREEN, fg=Colors.BG_DARK, activebackground=Colors.ACCENT_GREEN_HOVER,
            activeforeground=Colors.BG_DARK, disabledforeground=Colors.TEXT_SECONDARY,
            relief=tk.FLAT, padx=22, pady=7,
        )
        self.start_button.pack(side=tk.RIGHT)
        round_corners(self.start_button, round(6 * self.display_scale))
        footer_info = tk.Frame(footer, bg=Colors.BG_DARK)
        footer_info.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.status = tk.Label(
            footer_info, bg=Colors.BG_DARK, fg=Colors.TEXT_SECONDARY, anchor="w", justify=tk.LEFT,
            font=("Segoe UI", 9), wraplength=round(380 * self.display_scale),
        )
        self.status.pack(fill=tk.X)
        tk.Checkbutton(
            footer_info, text=ERROR_PNG_LABEL, variable=self.options["opt_error_png"],
            font=("Segoe UI", 9), bg=Colors.BG_DARK, fg=Colors.TEXT_SECONDARY,
            selectcolor=Colors.BG_CARD, activebackground=Colors.BG_DARK,
            activeforeground=Colors.TEXT_PRIMARY,
        ).pack(anchor="w")

    def _card(self, *, expand: bool = False) -> tk.Frame:
        card = tk.Frame(
            self.root, bg=Colors.BG_CARD, highlightthickness=1, highlightbackground=Colors.BG_BORDER,
            padx=12, pady=9,
        )
        card.pack(fill=tk.BOTH, expand=expand, pady=(9, 0))
        round_corners(card, round(10 * self.display_scale))
        return card

    def _scroll_instances(self, event: tk.Event) -> str:
        self.instance_canvas.yview_scroll(-event.delta // 120, "units")
        return "break"

    def refresh(self) -> None:
        if self.refreshing or self.pending:
            return
        self.refreshing = True
        self._update_controls()
        threading.Thread(target=self._discover, daemon=True).start()

    def _discover(self) -> None:
        try:
            instances = mumu.discover()
        except Exception as exc:
            self.events.put((self._finish_refresh, ([], str(exc))))
        else:
            self.events.put((self._finish_refresh, (instances,)))

    def _finish_refresh(self, instances: list[EmulatorInstance], error: str = "") -> None:
        self.refreshing = False
        if error:
            self._update_controls()
            self.status.config(text=error)
            return
        checked = {index: row.selected.get() for index, row in self.rows.items()}
        for widget in self.instance_list.winfo_children():
            widget.destroy()
        self.rows.clear()
        for instance in instances:
            index = instance.index
            if index in self.rows:
                continue
            row = len(self.rows)
            selected = tk.BooleanVar(self.root, value=checked.get(index, True))
            checkbox = ttk.Checkbutton(
                self.instance_list, text=f"{instance.name} (#{index})", variable=selected,
                style="Dark.TCheckbutton", command=self._update_controls,
            )
            checkbox.grid(row=row, column=0, sticky="w", pady=3)
            checkbox.bind("<FocusIn>", self._show_focused_row)
            checkbox.bind("<MouseWheel>", self._scroll_instances)
            status = ttk.Label(
                self.instance_list, style="CardDesc.TLabel", foreground=Colors.TEXT_SECONDARY,
                wraplength=round(205 * self.display_scale),
            )
            status.grid(row=row, column=1, sticky="e", padx=(10, 4), pady=3)
            status.bind("<MouseWheel>", self._scroll_instances)
            self.rows[index] = InstanceRow(instance, selected, status)
            self._show_status(index, "Running" if instance.running else "Stopped")
        self._update_controls()

    def _show_focused_row(self, event: tk.Event) -> None:
        canvas = self.instance_canvas
        height = self.instance_list.winfo_height()
        top = event.widget.winfo_y()
        bottom = top + event.widget.winfo_height()
        if top < canvas.canvasy(0):
            canvas.yview_moveto(top / height)
        elif bottom > canvas.canvasy(canvas.winfo_height()):
            canvas.yview_moveto((bottom - canvas.winfo_height()) / height)

    def _show_status(self, index: int, status: str, *, error: bool = False) -> None:
        self.rows[index].status.config(
            text=status, foreground=Colors.LOG_ERROR if error else Colors.TEXT_SECONDARY,
        )

    def _update_controls(self) -> None:
        selected = sum(row.selected.get() for row in self.rows.values())
        busy = self.refreshing or bool(self.pending)
        self.start_button.config(state=tk.NORMAL if selected and not busy else tk.DISABLED)
        self.refresh_button.config(state=tk.DISABLED if busy else tk.NORMAL)
        if self.refreshing:
            status = "Finding MuMu instances…"
        elif self.pending:
            status = f"Starting {len(self.pending)} MuMu instance(s)…"
        elif self.rows:
            status = f"{selected} selected"
        else:
            status = "No MuMu instances found"
        self.status.config(text=status)

    @error_screenshot_run()
    def start(self) -> None:
        if self.refreshing or self.pending:
            return
        options = {name: variable.get() for name, variable in self.options.items()}
        for row in self.rows.values():
            if row.selected.get():
                self._open_controller(row.instance, options)
        self._update_controls()

    def _open_controller(self, instance: EmulatorInstance, options: dict[str, bool | str]) -> None:
        index = instance.index
        controller = self.controllers.get(index)
        if controller is None:
            window = tk.Toplevel(self.root)
            window.withdraw()
            controller = ROKAutomationApp(window, display_scale=self.display_scale, bound_instance=instance)
            self.controllers[index] = controller
            window.bind("<Destroy>", lambda event: self._controller_closed(event, index))
        elif controller._is_running:
            self._show_status(index, "Automation already running")
            return

        for name, value in options.items():
            controller.farming_options[name].set(value)
        if not controller._acquire_instance_lock():
            self._show_status(index, "Instance busy or lock unavailable", error=True)
            controller.root.deiconify()
            return

        controller.root.withdraw()
        self.pending.add(index)
        self._show_status(index, "Starting…")
        threading.Thread(target=self._prepare, args=(instance, error_run_start_time()), daemon=True).start()

    def _prepare(self, instance: EmulatorInstance, started_at: datetime) -> None:
        index = instance.index

        def report(status: str) -> None:
            self.events.put((self._show_status, (index, status)))

        try:
            serial = prepare_rok_instance(mumu, instance, report)
        except Exception as exc:
            self.events.put((self._finish_start, (index, started_at, None, str(exc))))
        else:
            self.events.put((self._finish_start, (index, started_at, serial)))

    def _finish_start(self, index: int, started_at: datetime, serial: str | None, error: str = "") -> None:
        controller = self.controllers[index]
        try:
            with error_screenshot_run(started_at):
                if serial:
                    controller.show_connected(serial)
                    controller.start_automation()
                    if controller._is_running:
                        self._show_status(index, "Automation started")
                    else:
                        self._show_status(index, "Automation idle. See Single Controller.")
                else:
                    controller.log_error(error)
                    self._show_status(index, error, error=True)
                    controller.emulator_status_badge.config(text="Startup failed", fg=Colors.LOG_ERROR)
        finally:
            if not controller._is_running:
                controller._release_instance_lock()
            controller.root.deiconify()
            self.pending.remove(index)
            self._update_controls()

    def _poll_events(self) -> None:
        while not self.events.empty():
            callback, args = self.events.get_nowait()
            callback(*args)
        self._poll_id = self.root.after(50, self._poll_events)

    def _controller_closed(self, event: tk.Event, index: int) -> None:
        if event.widget is self.controllers[index].root:
            del self.controllers[index]
            if self.closed and not self.controllers:
                self.root.after_idle(self._destroy)

    def close(self) -> None:
        self.closed = True
        if self.controllers:
            self.root.withdraw()
        else:
            self._destroy()

    def _destroy(self) -> None:
        self.root.after_cancel(self._poll_id)
        self.root.destroy()


def launch_master() -> int:
    hide_console_window()
    scale = enable_dpi_awareness()
    root = tk.Tk()
    MasterController(root, display_scale=scale)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(launch_master())

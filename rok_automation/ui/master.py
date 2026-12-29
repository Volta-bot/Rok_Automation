"""Compact launcher for a group of MuMu-bound Single Controllers."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime
from subprocess import Popen
from tkinter import ttk

from rok_automation.automation.gmail_switcher import DEFAULT_SIGNED_IN_ACCOUNTS_PATH
from rok_automation.automation.session_summary import DEFAULT_SESSION_SUMMARY_PATH, gui_summary_path
from rok_automation.game.display import enable_dpi_awareness
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.emulators.mumu import mumu
from rok_automation.game.error_screenshots import (
    error_png_enabled,
    error_run_start_time,
    error_screenshot_run,
    set_error_png_enabled,
)
from rok_automation.game.rok_launch import prepare_rok_instance
from rok_automation.ui.app import (
    ADDITIONAL_FARMING_OPTIONS,
    CORE_FARMING_OPTIONS,
    FORGE_MATERIALS,
    ROKAutomationApp,
    build_resource_override_dropdown,
    build_settings_button,
    create_farming_options,
    create_farming_preset_store,
    hide_console_window,
)
from rok_automation.ui.branding import add_window_brand
from rok_automation.ui.preset_controls import FarmingPresetControls
from rok_automation.ui.farming_restart import FarmingRestartRun
from rok_automation.ui.resource_dashboard import ResourceDashboard
from rok_automation.ui.icons import icon_image, set_button_icon
from rok_automation.ui.rounded import round_corners
from rok_automation.ui.theme import ModernColors as Colors
from rok_automation.ui.theme import (
    BODY_FONT, add_header_accent, add_workspace_tab, embed_scrollable_content, scrollable_workspace,
    style_primary_button, workspace_combobox,
)


_WORKER_START_TIMEOUT = 60.0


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
        self._preset_store = create_farming_preset_store()
        self.rows: dict[int, InstanceRow] = {}
        self.controllers: dict[int, ROKAutomationApp] = {}
        self.pending: set[int] = set()
        self._pair_workers: dict[int, tuple[Popen[str], float]] | None = None
        self._launch_failed = False
        self._farming_restart_launch: FarmingRestartRun | None = None
        self.events = queue.SimpleQueue()
        self.refreshing = False
        self.closed = False

        root.title("ROKauto — Master Controller")
        root.configure(bg=Colors.BG_DARK)
        root.geometry(f"{round(820 * display_scale)}x{round(640 * display_scale)}")
        root.minsize(round(592 * display_scale), round(460 * display_scale))
        root.protocol("WM_DELETE_WINDOW", self.close)
        ROKAutomationApp.setup_styles(root)
        self._build()
        self.preset_controls.load_automatically(startup=True)
        self.refresh()
        self._poll_id = root.after(50, self._poll_events)

    def _build(self) -> None:
        shell = ttk.Frame(self.root, style="Dark.TFrame", padding=(18, 14))
        shell.pack(fill=tk.BOTH, expand=True)
        title_row = ttk.Frame(shell, style="Dark.TFrame")
        title_row.pack(fill=tk.X)
        add_window_brand(self.root, title_row, "Master Controller", self.display_scale)
        self.settings_button = build_settings_button(
            title_row, self.options["opt_cuda_ocr"], display_scale=self.display_scale,
            preset_store=self._preset_store, error_png_option=self.options["opt_error_png"],
            on_error_png_toggled=self._on_error_png_toggled,
        )
        self.settings_button.pack(side=tk.RIGHT)
        add_header_accent(shell)

        self.resource_dashboard = ResourceDashboard(
            shell, "Discovered MuMu instances", history_scope_text="All recorded MuMu instances", scale=self.display_scale,
        )
        self.resource_dashboard.set_history_scope("mumu")
        self.resource_dashboard.set_run_reports(())
        self.resource_dashboard.pack(fill=tk.X, pady=(10, 10))

        footer = ttk.Frame(shell, style="Dark.TFrame")
        footer.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))
        self._build_launch_controls(footer)

        self.workspace = ttk.Notebook(shell, style="Workspace.TNotebook")
        self.workspace.pack(fill=tk.BOTH, expand=True)
        self.workspace.enable_traversal()
        instances = ttk.Frame(self.workspace, style="Card.TFrame", padding=12)
        add_workspace_tab(
            self.workspace, instances, text="Instances",
            image=icon_image(self.workspace, "instances", Colors.ACCENT_TEAL),
        )
        round_corners(instances, round(10 * self.display_scale))
        self._build_instances(instances)
        self.options_view = ttk.Frame(self.workspace, style="Card.TFrame")
        add_workspace_tab(
            self.workspace, self.options_view, text="Launch Options",
            image=icon_image(self.workspace, "options", Colors.ACCENT_TEAL),
        )
        round_corners(self.options_view, round(10 * self.display_scale))
        self._build_options(self.options_view)
        self.workspace.select(self.options_view)

    def _build_instances(self, instances: ttk.Frame) -> None:
        header = ttk.Frame(instances, style="Card.TFrame")
        header.pack(fill=tk.X)
        ttk.Label(header, text="MuMu instances", style="CardTitle.TLabel").pack(side=tk.LEFT)
        self.refresh_button = ttk.Button(header, text="Refresh", style="Workspace.TButton", command=self.refresh)
        set_button_icon(self.refresh_button, "refresh", Colors.ACCENT_TEAL, Colors.TEXT_MUTED)
        self.refresh_button.pack(side=tk.RIGHT)

        body = ttk.Frame(instances, style="Card.TFrame")
        body.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.instance_canvas = tk.Canvas(body, bg=Colors.BG_CARD, highlightthickness=0, height=70)
        self.instance_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll = ttk.Scrollbar(
            body, orient=tk.VERTICAL, command=self.instance_canvas.yview, style="Workspace.Vertical.TScrollbar",
        )
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.instance_canvas.configure(yscrollcommand=scroll.set)
        self.instance_list = ttk.Frame(self.instance_canvas, style="Card.TFrame")
        self.instance_list.columnconfigure(0, weight=1)
        embed_scrollable_content(self.instance_canvas, self.instance_list)
        self.instance_canvas.bind("<MouseWheel>", self._scroll_instances)

    def _build_options(self, parent: ttk.Frame) -> None:
        padding = 12
        options = scrollable_workspace(parent, padding=padding)
        options.columnconfigure((0, 2), weight=1)
        self.preset_controls = FarmingPresetControls(
            parent, self._preset_store, self.options, scroll_target=options.master,
            warn=lambda message: self.status.configure(text=message), compact=True,
        )
        self.preset_controls.grid(row=0, column=0, sticky="ew", padx=padding, pady=(padding, 0))
        tk.Frame(options, width=1, bg=Colors.BG_BORDER).grid(
            row=0, column=1, sticky="ns", padx=14,
        )
        groups = (
            ("Core Farming Options", CORE_FARMING_OPTIONS),
            ("Additional Automation Options", ADDITIONAL_FARMING_OPTIONS),
        )
        for column, (title, group) in enumerate(groups):
            panel = ttk.Frame(options, style="Card.TFrame")
            panel.grid(row=0, column=column * 2, sticky="nw")
            ttk.Label(panel, text=title, style="CardTitle.TLabel").pack(anchor="w", pady=(0, 5))
            for name, label, _ in group:
                row = ttk.Frame(panel, style="Card.TFrame")
                row.pack(fill=tk.X, pady=2)
                ttk.Checkbutton(
                    row, text=label,
                    variable=self.options[name], style="Dark.TCheckbutton",
                ).pack(side=tk.LEFT)
                if name == "opt_override_resource":
                    build_resource_override_dropdown(row, self.options["opt_override_resource_choice"]).pack(
                        side=tk.LEFT, padx=(5, 0),
                    )
                elif name == "opt_auto_forge":
                    workspace_combobox(
                        row, textvariable=self.options["opt_forge_material"], values=FORGE_MATERIALS,
                        state="readonly", width=8, style="Dark.TCombobox", font=BODY_FONT,
                    ).pack(side=tk.LEFT, padx=(5, 0))

    def _build_launch_controls(self, footer: ttk.Frame) -> None:
        self.start_button = ttk.Button(footer, text="Start selected", style="Start.TButton", command=self.start)
        style_primary_button(self.start_button, round(8 * self.display_scale))
        set_button_icon(self.start_button, "play", Colors.ACTION_TEXT, Colors.TEXT_MUTED)
        self.start_button.pack(side=tk.RIGHT)
        self.status = tk.Label(
            footer, bg=Colors.BG_DARK, fg=Colors.TEXT_SECONDARY, anchor="w", justify=tk.LEFT,
            font=BODY_FONT, wraplength=round(380 * self.display_scale),
        )
        self.status.pack(side=tk.LEFT, fill=tk.X, expand=True)

    def _on_error_png_toggled(self) -> None:
        enabled = bool(self.options["opt_error_png"].get())
        try:
            set_error_png_enabled(enabled)
        except OSError as exc:
            self.options["opt_error_png"].set(error_png_enabled())
            self.status.config(text=f"Could not save Save Error PNGs: {exc}")

    def _scroll_instances(self, event: tk.Event) -> str:
        self.instance_canvas.yview_scroll(-event.delta // 120, "units")
        return "break"

    def refresh(self) -> None:
        if self.refreshing or self.pending or self._pair_workers is not None:
            return
        self.refreshing = True
        self._launch_failed = False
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
        if instances:
            ttk.Label(self.instance_list, text="Instance", style="CardDesc.TLabel").grid(
                row=0, column=0, sticky="w", pady=(0, 4),
            )
            ttk.Label(self.instance_list, text="Startup status", style="CardDesc.TLabel").grid(
                row=0, column=1, sticky="e", padx=(10, 8), pady=(0, 4),
            )
        for instance in instances:
            index = instance.index
            if index in self.rows:
                continue
            divider = len(self.rows) * 2 + 1
            tk.Frame(self.instance_list, height=1, bg=Colors.BG_BORDER).grid(
                row=divider, column=0, columnspan=2, sticky="ew", padx=(0, 6),
            )
            row = divider + 1
            selected = tk.BooleanVar(self.root, value=checked.get(index, True))
            checkbox = ttk.Checkbutton(
                self.instance_list, text=f"{instance.name} (#{index})", variable=selected,
                style="Dark.TCheckbutton", command=self._update_controls,
            )
            checkbox.grid(row=row, column=0, sticky="w", pady=6)
            checkbox.bind("<FocusIn>", self._show_focused_row)
            checkbox.bind("<MouseWheel>", self._scroll_instances)
            status = ttk.Label(
                self.instance_list, style="CardDesc.TLabel", foreground=Colors.TEXT_SECONDARY,
                wraplength=round(205 * self.display_scale),
            )
            status.grid(row=row, column=1, sticky="e", padx=(10, 8), pady=6)
            status.bind("<MouseWheel>", self._scroll_instances)
            self.rows[index] = InstanceRow(instance, selected, status)
            self._show_status(index, "Running" if instance.running else "Stopped")
        paths = tuple(dict.fromkeys(
            path for index in self.rows
            if (path := gui_summary_path(index, DEFAULT_SESSION_SUMMARY_PATH, DEFAULT_SIGNED_IN_ACCOUNTS_PATH.parent)) is not None
        ))
        self.resource_dashboard.set_run_reports(paths)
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
        if error:
            color = Colors.ACCENT_RED
        elif status in {"Running", "Automation started"}:
            color = Colors.ACCENT_GREEN
        elif index in self.pending:
            color = Colors.ACCENT_AMBER
        else:
            color = Colors.TEXT_SECONDARY
        self.rows[index].status.config(text=status, foreground=color)

    def _update_controls(self) -> None:
        selected = sum(row.selected.get() for row in self.rows.values())
        busy = self.refreshing or bool(self.pending) or self._pair_workers is not None
        self.start_button.config(state=tk.NORMAL if selected and not busy else tk.DISABLED)
        self.refresh_button.config(state=tk.DISABLED if busy else tk.NORMAL)
        if self.refreshing:
            status = "Finding MuMu instances…"
        elif self.pending:
            status = f"Starting {len(self.pending)} MuMu instance(s)…"
        elif self._pair_workers is not None:
            status = "Confirming automation startup…"
        elif self._launch_failed:
            status = "Startup incomplete. See Instances."
        elif self.rows:
            status = f"{selected} selected"
        else:
            status = "No MuMu instances found"
        self.status.config(text=status)

    @error_screenshot_run()
    def start(self) -> None:
        if self.closed or self.refreshing or self.pending or self._pair_workers is not None:
            return
        selected = [row.instance for row in self.rows.values() if row.selected.get()]
        self._pair_workers = {} if len(selected) == 2 else None
        self._launch_failed = False
        self.preset_controls.load_automatically()
        options = self.preset_controls.capture()
        self._farming_restart_launch = FarmingRestartRun() if options["opt_farm"] else None
        for instance in selected:
            try:
                self._open_controller(instance, options)
            except Exception as exc:
                self._mark_launch_failed()
                self._show_status(instance.index, f"Could not start Single Controller: {exc}", error=True)
        self._finish_farming_restart_launch()
        self._update_controls()

    def _finish_farming_restart_launch(self) -> None:
        if not self.pending and self._farming_restart_launch is not None:
            launch, self._farming_restart_launch = self._farming_restart_launch, None
            launch.finish_launch()

    def _mark_launch_failed(self) -> None:
        self._pair_workers = None
        self._launch_failed = True

    def _open_controller(self, instance: EmulatorInstance, options: dict[str, bool | str]) -> None:
        index = instance.index
        controller = self.controllers.get(index)
        if controller is None:
            window = tk.Toplevel(self.root)
            window.withdraw()
            try:
                controller = ROKAutomationApp(window, display_scale=self.display_scale, bound_instance=instance)
            except Exception:
                window.destroy()
                raise
            self.controllers[index] = controller
            window.bind("<Destroy>", lambda event: self._controller_closed(event, index))
        elif controller._is_running:
            self._mark_launch_failed()
            self._show_status(index, "Automation already running")
            return

        for name, value in options.items():
            controller.farming_options[name].set(value)
        controller.preset_controls.clear_selection()
        if not controller._acquire_instance_lock():
            self._mark_launch_failed()
            self._show_status(index, "Instance busy or lock unavailable", error=True)
            controller.root.deiconify()
            return

        controller.root.withdraw()
        self.pending.add(index)
        self._show_status(index, "Starting…")
        try:
            threading.Thread(target=self._prepare, args=(instance, error_run_start_time()), daemon=True).start()
        except RuntimeError:
            self.pending.remove(index)
            controller._release_instance_lock()
            controller.root.deiconify()
            raise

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
        controller = self.controllers.get(index)
        if controller is None:
            self.pending.discard(index)
            self._mark_launch_failed()
            self._finish_farming_restart_launch()
            self._update_controls()
            return
        with error_screenshot_run(started_at):
            try:
                if not serial:
                    controller.emulator_status_badge.config(text="Startup failed", fg=Colors.LOG_ERROR)
                    raise RuntimeError(error or "Could not connect to MuMu.")
                controller.show_connected(serial)
                controller.start_automation(from_master=True, restart_run=self._farming_restart_launch)
                process = controller._current_process
                if not controller._is_running or process is None:
                    self._mark_launch_failed()
                    self._show_status(index, "Automation did not start. See Single Controller.", error=True)
                else:
                    self._show_status(index, "Automation started")
                    if self._pair_workers is not None:
                        self._pair_workers[index] = (process, time.monotonic() + _WORKER_START_TIMEOUT)
            except Exception as exc:
                self._mark_launch_failed()
                controller.log_error(str(exc))
                self._show_status(index, str(exc), error=True)
            finally:
                if not controller._is_running:
                    controller._release_instance_lock()
                controller.root.deiconify()
                self.pending.remove(index)
                self._finish_farming_restart_launch()
                self._update_controls()

    def _check_pair_startup(self) -> None:
        workers = self._pair_workers
        if workers is None:
            return
        ready = 0
        now = time.monotonic()
        for index, (process, deadline) in workers.items():
            controller = self.controllers[index]
            if controller._current_process is not process or process.poll() is not None:
                error = "Automation stopped during startup. See Single Controller."
            elif controller._worker_ready:
                ready += 1
                continue
            elif now >= deadline:
                error = "Automation startup could not be confirmed. See Single Controller."
            else:
                continue
            self._mark_launch_failed()
            self._show_status(index, error, error=True)
            self._update_controls()
            return
        if ready == 2 and not self.pending:
            self.close()

    def _poll_events(self) -> None:
        while not self.events.empty():
            callback, args = self.events.get_nowait()
            callback(*args)
        self._check_pair_startup()
        self._poll_id = self.root.after(50, self._poll_events)

    def _controller_closed(self, event: tk.Event, index: int) -> None:
        if event.widget is self.controllers[index].root:
            del self.controllers[index]
            if self._pair_workers is not None and (index in self._pair_workers or index in self.pending):
                self._mark_launch_failed()
                self._show_status(index, "Single Controller closed during startup", error=True)
                self._update_controls()
            if self.closed and not self.controllers:
                self.root.after_idle(self._destroy)

    def close(self) -> None:
        self.closed = True
        self._pair_workers = None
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

"""Desktop GUI for Rise of Kingdoms Farming Automation.

Provides controls to launch automation routines, configure options, trigger
test actions, and monitor live log output in an integrated console.
"""

from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, simpledialog, ttk
from typing import Any, Callable
from uuid import uuid4

from rok_automation.automation.city_tasks import COLLECT_EVENT_PUMPKIN
from rok_automation.automation.farming_history import FARMING_HISTORY_ENV, FarmingPeriod, farming_history_path
from rok_automation.automation.gmail_switcher import (
    GMAIL_PROGRESS_UPDATED,
    DEFAULT_GMAIL_STATE_PATH,
    DEFAULT_SIGNED_IN_ACCOUNTS_PATH,
    GmailAccountRegistry,
    GmailIdentity,
    GmailRotation,
    first_character_gmail_state_path,
)
from rok_automation.automation.session_summary import (
    DEFAULT_SESSION_SUMMARY_PATH,
    FARMING_RUN_ID_ENV,
    SESSION_SUMMARY_PATH_ENV,
    SessionSummary,
    character_failure_lines,
    close_interrupted_run,
    gui_summary_path,
)
from rok_automation.runtime import CUDA_OCR_ENV, data_root, instance_state_dir, worker_command
from rok_automation.game.display import enable_dpi_awareness
from rok_automation.game.console import TAG_COLORS, split_log
from rok_automation.game.emulators import EmulatorInstance, families, get_family, select_family
from rok_automation.game.error_screenshots import (
    ERROR_PNG_FLAG_FILENAME,
    RUN_STARTED_AT_ENV,
    error_png_enabled,
    error_run_start_time,
    error_screenshot_run,
    report_failure,
    set_error_png_enabled,
)
from rok_automation.game.flags import (
    DEFAULT_DAILY_REWARD_FLAG_PATH,
    EVENT_PUMPKIN_FLAG_FILENAME,
    RESTART_ROK_PREFERENCE_ENV,
    VIP_SHOP_FLAG_FILENAME,
    cuda_ocr_enabled,
    event_pumpkin_enabled,
    restart_rok_enabled,
    restart_rok_preference_path,
    set_alliance_help,
    set_city_resources,
    set_cuda_ocr_enabled,
    set_daily_rewards,
    set_event_pumpkin,
    set_forge_material,
    set_restart_rok_enabled,
    set_vip_shop,
    vip_shop_enabled,
    set_alliance_resource,
)
from rok_automation.game.pause import clear_paused, set_paused
from rok_automation.game.skip import clear_skip, request_skip
from rok_automation.game.process import run_hidden
from rok_automation.logic.resource_selector import (
    Resource,
    SearchTarget,
    calculate_farmed_resources,
    format_resource_amount,
)
from rok_automation.ui.branding import add_window_brand, brand_window
from rok_automation.ui.farming_presets import FarmingPreset, FarmingPresetStore
from rok_automation.ui.help_topics import HELP_TOPICS
from rok_automation.ui.icons import icon_image, set_button_icon
from rok_automation.ui.resource_dashboard import ResourceDashboard
from rok_automation.ui.rounded import round_corners
from rok_automation.ui.theme import (
    BODY_FONT, BOLD_FONT, SECTION_FONT, TITLE_FONT, ModernColors,
    add_header_accent, add_workspace_tab, configure_workspace_styles, scrollable_workspace, style_primary_button,
)


FORGE_PREFERENCE_PATH = data_root() / "state" / "forge_preference.txt"
FARMING_PRESETS_PATH = data_root() / "state" / "farming_presets.json"
FORGE_MATERIALS = ("Leather", "Iron", "Wood", "Bone")
RESOURCE_OVERRIDE_CHOICES = tuple(resource.value for resource in Resource)
_VIP_SHOP_LABEL = "Buy VIP Material Chests"
ERROR_PNG_LABEL = "Save Error PNGs"
CORE_FARMING_OPTIONS = (
    ("opt_farm", "Auto Farm Resources", True),
    ("opt_alliance_resource", "Farm Alliance Resource Node", True),
    ("opt_switch_gmail", "Switch Gmail Accounts", True),
    ("opt_switch_rok", "Switch RoK Accounts", True),
    ("opt_override_resource", "Override Resource", False),
)
ADDITIONAL_FARMING_OPTIONS = (
    ("opt_daily_reward", "Collect Daily Rewards", False),
    ("opt_collect_city_resources", "Collect City Resources", False),
    ("opt_event_pumpkin", COLLECT_EVENT_PUMPKIN, False),
    ("opt_auto_forge", "Auto Forge Material", False),
    ("opt_vip_shop", _VIP_SHOP_LABEL, False),
    ("opt_alliance", "Alliance Help", False),
)
FARMING_OPTION_LABELS = {
    name: label for name, label, _ in (*CORE_FARMING_OPTIONS, *ADDITIONAL_FARMING_OPTIONS)
}
FARMING_PRESET_CHOICES = {
    "opt_override_resource_choice": RESOURCE_OVERRIDE_CHOICES,
    "opt_forge_material": FORGE_MATERIALS,
}


def _load_forge_preference() -> str:
    try:
        material = FORGE_PREFERENCE_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return "Leather"
    return material if material in FORGE_MATERIALS else "Leather"


def create_farming_options(parent: tk.Misc) -> dict[str, tk.Variable]:
    options: dict[str, tk.Variable] = {
        name: tk.BooleanVar(parent, value=default)
        for name, _, default in (*CORE_FARMING_OPTIONS, *ADDITIONAL_FARMING_OPTIONS)
    }
    options["opt_forge_material"] = tk.StringVar(parent, value=_load_forge_preference())
    options["opt_override_resource_choice"] = tk.StringVar(parent, value=Resource.GOLD.value)
    options["opt_error_png"] = tk.BooleanVar(parent, value=False)
    options["opt_cuda_ocr"] = tk.BooleanVar(
        parent, value=not getattr(sys, "frozen", False) and cuda_ocr_enabled(),
    )
    return options


def save_cuda_ocr_option(option: tk.Variable, parent: tk.Misc) -> None:
    try:
        set_cuda_ocr_enabled(bool(option.get()))
    except OSError as exc:
        option.set(cuda_ocr_enabled())
        messagebox.showerror("OCR settings", f"Could not save the OCR preference. {exc}", parent=parent)


def build_resource_override_dropdown(parent: tk.Misc, choice: tk.Variable) -> ttk.Combobox:
    return ttk.Combobox(
        parent, textvariable=choice,
        values=RESOURCE_OVERRIDE_CHOICES,
        state="readonly", width=8, style="Dark.TCombobox", font=BODY_FONT,
    )


class _PresetNameDialog(simpledialog.Dialog):
    def __init__(
        self, parent: tk.Misc, title: str, confirm_label: str, *, initial_name: str = "",
    ) -> None:
        self._confirm_label = confirm_label
        self._initial_name = initial_name
        self.result: str | None
        super().__init__(parent, title)

    def body(self, master: tk.Frame) -> ttk.Entry:
        brand_window(self)
        self.configure(bg=ModernColors.BG_CARD)
        self.resizable(False, False)
        master.configure(bg=ModernColors.BG_CARD, padx=13, pady=11)
        ttk.Label(master, text="Preset name", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 6))
        self.entry = ttk.Entry(master, width=30, font=BODY_FONT, style="Dark.TEntry")
        self.entry.pack(fill=tk.X)
        self.entry.insert(0, self._initial_name)
        self.entry.selection_range(0, tk.END)
        return self.entry

    def buttonbox(self) -> None:
        actions = ttk.Frame(self, style="Card.TFrame", padding=(18, 0, 18, 16))
        actions.pack(fill=tk.X)
        confirm = ttk.Button(actions, text=self._confirm_label, style="Workspace.TButton", command=self.ok)
        cancel = ttk.Button(actions, text="Cancel", style="Workspace.TButton", command=self.cancel)
        cancel.pack(side=tk.RIGHT)
        confirm.pack(side=tk.RIGHT, padx=(0, 8))
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def apply(self) -> None:
        self.result = self.entry.get()


def hide_console_window() -> None:
    """Hide the Windows console window if one is attached to this process."""
    if os.environ.get("ROK_SHOW_CONSOLE") == "1":
        return
    if sys.platform == "win32":
        try:
            import ctypes

            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                # SW_HIDE = 0
                ctypes.windll.user32.ShowWindow(hwnd, 0)
        except Exception:
            pass


def _get_python_cli_executable() -> str:
    """Return path to python.exe (rather than pythonw.exe) for worker subprocesses."""
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        candidate = exe[:-9] + "python.exe"
        if os.path.isfile(candidate):
            return candidate
    return exe


def build_settings_button(
    parent: tk.Misc, cuda_option: tk.Variable, *, display_scale: float,
    action_tabs: tuple[tuple[str, tuple[tuple[str, Callable[[], None]], ...]], ...] = (),
) -> tk.Button:
    window: tk.Toplevel | None = None

    def open_settings() -> None:
        nonlocal window
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_set()
            return

        owner = parent.winfo_toplevel()
        window = tk.Toplevel(owner)
        window.title("ROKauto Settings")
        window.transient(owner)
        window.configure(bg=ModernColors.BG_DARK, padx=18, pady=16)
        window.bind("<Escape>", lambda _event: window.destroy())

        style = ttk.Style(window)
        border = ModernColors.BG_BORDER
        style.configure(
            "Settings.TNotebook", background=ModernColors.BG_DARK, borderwidth=1,
            bordercolor=border, lightcolor=border, darkcolor=border, tabmargins=(0, 0, 0, 0),
        )
        style.configure(
            "Settings.TNotebook.Tab", background=ModernColors.BG_CARD_LIGHT,
            foreground=ModernColors.TEXT_SECONDARY, font=BODY_FONT, padding=(11, 7),
            bordercolor=border, lightcolor=border, darkcolor=border,
        )
        style.map(
            "Settings.TNotebook.Tab",
            background=[("selected", ModernColors.BG_CARD)],
            foreground=[("selected", ModernColors.TEXT_PRIMARY)],
            lightcolor=[("selected", border), ("!selected", border)],
            padding=[("selected", (11, 7))],
            expand=[("selected", (0, 0, 0, 0))],
        )
        style.configure(
            "Settings.TButton", background=ModernColors.BG_CARD_LIGHT, foreground=ModernColors.TEXT_PRIMARY,
            bordercolor=border, lightcolor=border, darkcolor=border, padding=(12, 8), relief=tk.FLAT,
            focuscolor=ModernColors.ACCENT_BLUE, font=BODY_FONT,
        )
        style.map("Settings.TButton", background=[("active", ModernColors.BG_BORDER)])
        style.configure(
            "Settings.TCheckbutton", background=ModernColors.BG_CARD, foreground=ModernColors.TEXT_PRIMARY,
            indicatorbackground=ModernColors.BG_CARD_LIGHT, indicatorforeground=ModernColors.TEXT_PRIMARY,
            upperbordercolor=ModernColors.TEXT_MUTED, lowerbordercolor=ModernColors.TEXT_MUTED,
            focuscolor=ModernColors.ACCENT_BLUE, font=BODY_FONT,
        )
        style.map(
            "Settings.TCheckbutton", background=[("active", ModernColors.BG_CARD)],
            indicatorbackground=[("selected", ModernColors.ACCENT_BLUE_HOVER)],
            indicatorforeground=[("selected", ModernColors.ACTION_TEXT)],
            foreground=[("disabled", ModernColors.TEXT_MUTED)],
        )
        style.configure(
            "Settings.Description.TLabel", background=ModernColors.BG_CARD,
            foreground=ModernColors.TEXT_SECONDARY, font=BODY_FONT,
        )
        tabs = ttk.Notebook(window, style="Settings.TNotebook")
        tabs.pack(fill=tk.BOTH, expand=True)
        tabs.enable_traversal()

        preferences = ttk.Frame(tabs, style="Card.TFrame", padding=(16, 16))
        tabs.add(preferences, text="Preferences")
        restart_option = tk.BooleanVar(window, value=restart_rok_enabled())
        window.bind("<FocusIn>", lambda _event: restart_option.set(restart_rok_enabled()))

        def save_restart_option() -> None:
            try:
                set_restart_rok_enabled(bool(restart_option.get()))
            except OSError as exc:
                restart_option.set(restart_rok_enabled())
                messagebox.showerror("Farming recovery", str(exc), parent=window)

        ttk.Checkbutton(
            preferences, text="Restart game on unrecognized screens", variable=restart_option,
            command=save_restart_option, style="Settings.TCheckbutton",
        ).pack(anchor="w")
        ttk.Label(
            preferences, text="Resume farming on the same character after the game reloads.",
            style="Settings.Description.TLabel",
        ).pack(anchor="w", padx=(22, 0), pady=(3, 15))
        tk.Frame(preferences, bg=border, height=1).pack(fill=tk.X, pady=(0, 12))
        portable = getattr(sys, "frozen", False)
        ttk.Checkbutton(
            preferences, text="Use NVIDIA CUDA for OCR", variable=cuda_option,
            state=tk.DISABLED if portable else tk.NORMAL, style="Settings.TCheckbutton",
            command=lambda: save_cuda_ocr_option(cuda_option, window),
        ).pack(anchor="w")
        ttk.Label(
            preferences, text="The portable build uses CPU OCR." if portable else "Applies to the next run or diagnostic.",
            style="Settings.Description.TLabel",
        ).pack(anchor="w", padx=(22, 0), pady=(3, 0))

        for tab_label, actions in action_tabs:
            panel = ttk.Frame(tabs, style="Card.TFrame", padding=(16, 16))
            tabs.add(panel, text=tab_label)
            panel.columnconfigure((0, 1), weight=1, uniform="actions")
            for index, (label, command) in enumerate(actions):
                ttk.Button(panel, text=label, command=command, style="Settings.TButton").grid(
                    row=index // 2, column=index % 2, sticky="ew", padx=4, pady=4,
                )

        ttk.Button(window, text="Close", command=window.destroy, style="Settings.TButton").pack(anchor="e", pady=(14, 0))
        window.update_idletasks()
        window.minsize(max(window.winfo_reqwidth(), round(470 * display_scale)), window.winfo_reqheight())
        window.lift()
        window.focus_set()

    return tk.Button(
        parent, text="⚙ Settings", font=BOLD_FONT, takefocus=True,
        bg=ModernColors.BG_CARD_LIGHT, fg=ModernColors.TEXT_PRIMARY,
        activebackground=ModernColors.BG_BORDER, activeforeground=ModernColors.TEXT_PRIMARY,
        bd=0, relief=tk.FLAT, cursor="hand2", padx=10, pady=2, command=open_settings,
    )


def _emulator_label(key: str) -> str:
    """Return the display label of an emulator family."""

    try:
        family = get_family(key)
    except Exception:
        return key
    return family.label or family.key


def _default_emulator_key() -> str:
    """Return the key of the emulator family that is installed."""

    try:
        family, _ = select_family()
    except Exception:
        return "mumu"
    return family.key


class ROKAutomationApp:
    """Main Application Window for ROKauto."""

    def __init__(
        self,
        root: tk.Tk | tk.Toplevel,
        session_summary_path: Path | None = DEFAULT_SESSION_SUMMARY_PATH,
        display_scale: float = 1.0,
        daily_reward_flag_path: Path | None = DEFAULT_DAILY_REWARD_FLAG_PATH,
        gmail_state_path: Path | None = DEFAULT_GMAIL_STATE_PATH,
        signed_in_accounts_path: Path | None = DEFAULT_SIGNED_IN_ACCOUNTS_PATH,
        *,
        bound_instance: EmulatorInstance | None = None,
    ) -> None:
        hide_console_window()
        self.root = root
        self.session_summary_path = session_summary_path
        self.display_scale = display_scale
        self.daily_reward_flag_path = daily_reward_flag_path
        self.gmail_state_path = gmail_state_path
        self.signed_in_accounts = GmailAccountRegistry(signed_in_accounts_path)
        self._base_gmail_state_path = gmail_state_path
        self._base_accounts_path = signed_in_accounts_path
        self._base_summary_path = session_summary_path
        self._base_daily_path = daily_reward_flag_path
        self._bound_instance = bound_instance
        self._instance_index = None
        self._instances = {}
        self._instance_lock = None
        self._connection_retry_id = None
        self._initial_refresh_id = None
        self._help_window: tk.Toplevel | None = None
        self.root.title("Rise of Kingdoms Automation — ROKauto")
        width = round(1060 * display_scale)
        height = round(740 * display_scale)
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(round(880 * display_scale), round(640 * display_scale))
        self.root.configure(bg=ModernColors.BG_DARK)

        # Process & Thread state
        self._current_process: subprocess.Popen[str] | None = None
        self._worker_thread: threading.Thread | None = None
        self._output_queue: queue.Queue[str | None] = queue.Queue()
        self._is_running = False
        self._is_paused = False
        self._active_farm_scope = None
        self._active_gmail_switch = False
        self._active_account_tasks_only = False
        self._session_targets: list[SearchTarget] = []
        self._dashboard_run_id: str | None = None
        self._dashboard_targets: list[SearchTarget] = []

        # Options state
        self.farming_options = create_farming_options(root)
        self._preset_store = FarmingPresetStore(FARMING_PRESETS_PATH, FARMING_OPTION_LABELS, FARMING_PRESET_CHOICES)
        self._selected_preset = ""
        for option, variable in self.farming_options.items():
            setattr(self, option, variable)
        self.gmail_account_entry = tk.StringVar(root)
        # Which emulator family to drive.
        self.opt_emulator = tk.StringVar(root, value="mumu" if bound_instance else _default_emulator_key())
        self.instance_choice = tk.StringVar(root, value="Select instance")

        # Console controls
        self.opt_autoscroll = tk.BooleanVar(root, value=True)

        self.setup_styles(root)
        self._build_ui()
        self._poll_output_queue()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<F5>", lambda event: self.start_automation())
        self.root.bind("<Escape>", lambda event: self.stop_automation())
        self.root.bind("<F1>", self.open_help)

        # Check emulator status initially
        if bound_instance is None:
            self._initial_refresh_id = self.root.after(200, self._refresh_at_startup)
        else:
            label = f"{bound_instance.name} (#{bound_instance.index})"
            self.instance_selector.config(values=(label,), state="disabled")
            self.combo_emulator.config(state="disabled")
            self.instance_choice.set(label)
            self._bind_instance(bound_instance)

    @staticmethod
    def setup_styles(root: tk.Misc) -> None:
        """Configure ttk styles with a clean dark theme."""
        style = ttk.Style(root)
        try:
            if style.theme_use() != "clam":
                style.theme_use("clam")
        except tk.TclError:
            pass

        configure_workspace_styles(root, style)

        # Frame styles
        style.configure("Dark.TFrame", background=ModernColors.BG_DARK)
        style.configure("Card.TFrame", background=ModernColors.BG_CARD)

        # Label styles
        style.configure(
            "Title.TLabel",
            background=ModernColors.BG_DARK,
            foreground=ModernColors.TEXT_PRIMARY,
            font=TITLE_FONT,
        )
        style.configure(
            "Subtitle.TLabel",
            background=ModernColors.BG_DARK,
            foreground=ModernColors.TEXT_MUTED,
            font=BODY_FONT,
        )
        style.configure(
            "CardTitle.TLabel",
            background=ModernColors.BG_CARD,
            foreground=ModernColors.TEXT_PRIMARY,
            font=SECTION_FONT,
        )
        style.configure(
            "CardDesc.TLabel",
            background=ModernColors.BG_CARD,
            foreground=ModernColors.TEXT_MUTED,
            font=BODY_FONT,
        )

        # Checkbutton styles
        style.configure(
            "Dark.TCheckbutton",
            background=ModernColors.BG_CARD,
            foreground=ModernColors.TEXT_PRIMARY,
            font=BODY_FONT,
        )
        style.map(
            "Dark.TCheckbutton",
            background=[("active", ModernColors.BG_CARD)],
            foreground=[("active", ModernColors.TEXT_PRIMARY)],
        )

        # Combobox styles (the emulator picker)
        style.configure(
            "Dark.TCombobox",
            background=ModernColors.BG_CARD_LIGHT,
            fieldbackground=ModernColors.BG_CARD_LIGHT,
            foreground=ModernColors.TEXT_PRIMARY,
            arrowcolor=ModernColors.TEXT_PRIMARY,
            bordercolor=ModernColors.BG_BORDER,
            lightcolor=ModernColors.BG_CARD_LIGHT,
            darkcolor=ModernColors.BG_CARD_LIGHT,
            font=BODY_FONT,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", ModernColors.BG_CARD_LIGHT)],
            background=[("readonly", ModernColors.BG_CARD_LIGHT)],
            foreground=[("readonly", ModernColors.TEXT_PRIMARY)],
            bordercolor=[("focus", ModernColors.ACCENT_PURPLE)],
        )
        style.configure(
            "Preset.Dark.TCombobox", padding=("5p", 0), arrowsize="9p",
            selectbackground=ModernColors.BG_FOCUS, selectforeground=ModernColors.TEXT_PRIMARY,
        )
        style.configure(
            "Dark.TEntry", fieldbackground=ModernColors.BG_DARK, foreground=ModernColors.TEXT_PRIMARY,
            insertcolor=ModernColors.TEXT_PRIMARY, selectbackground=ModernColors.BG_FOCUS,
            selectforeground=ModernColors.TEXT_PRIMARY, bordercolor=ModernColors.BG_BORDER,
            lightcolor=ModernColors.BG_DARK, darkcolor=ModernColors.BG_DARK, padding=(8, 5),
        )
        style.map("Dark.TEntry", bordercolor=[("focus", ModernColors.ACCENT_PURPLE)])

    def _rounded_panel(self, parent: tk.Widget, **options: Any) -> tk.Frame:
        panel = tk.Frame(parent, **options)
        round_corners(panel, round(10 * self.display_scale))
        return panel

    def _rounded_button(self, parent: tk.Widget, **options: Any) -> tk.Button:
        button = tk.Button(parent, **options)
        round_corners(button, round(6 * self.display_scale))
        return button

    def _build_ui(self) -> None:
        shell = ttk.Frame(self.root, style="Dark.TFrame", padding=(20, 15))
        shell.pack(fill=tk.BOTH, expand=True)
        self._build_header(shell)
        add_header_accent(shell)

        actions = ttk.Frame(shell, style="Card.TFrame", padding=(12, 7))
        actions.pack(fill=tk.X, pady=(9, 8))
        round_corners(actions, round(10 * self.display_scale))
        self._build_run_controls(actions)
        self.resource_dashboard = ResourceDashboard(shell, "Selected emulator", scale=self.display_scale)
        self.resource_dashboard.pack(fill=tk.X, pady=(0, 10))

        self.workspace = ttk.Notebook(shell, style="Workspace.TNotebook")
        self.workspace.pack(fill=tk.BOTH, expand=True)
        self.workspace.enable_traversal()
        self.live_log_view = ttk.Frame(self.workspace, style="Dark.TFrame", padding=(0, 6, 0, 0))
        add_workspace_tab(
            self.workspace, self.live_log_view, text="Live Log",
            image=icon_image(self.workspace, "log", ModernColors.ACCENT_PURPLE),
        )
        self._build_console(self.live_log_view)
        self.options_view = ttk.Frame(self.workspace, style="Card.TFrame")
        add_workspace_tab(
            self.workspace, self.options_view, text="Automation Options",
            image=icon_image(self.workspace, "options", ModernColors.ACCENT_PURPLE),
        )
        round_corners(self.options_view, round(10 * self.display_scale))
        self._build_options_view(self.options_view)
        self.workspace.select(self.options_view if self._bound_instance is None else self.live_log_view)

    def _capture_farming_preset(self) -> FarmingPreset:
        return {
            name: self.farming_options[name].get()
            for name in (*FARMING_OPTION_LABELS, *FARMING_PRESET_CHOICES)
        }

    def _apply_farming_preset(self, preset: FarmingPreset) -> None:
        changed = {name for name, value in preset.items() if self.farming_options[name].get() != value}
        for name, value in preset.items():
            self.farming_options[name].set(value)
        if changed & {"opt_farm", "opt_switch_gmail", "opt_switch_rok"}:
            self.refresh_signed_in_accounts()
        if "opt_alliance_resource" in changed:
            self._on_alliance_resource_toggled()
        for name, title, _ in ADDITIONAL_FARMING_OPTIONS:
            if name != "opt_auto_forge" and name in changed:
                self._on_optional_option_toggled(title, self.farming_options[name])
        if "opt_auto_forge" in changed or ("opt_forge_material" in changed and self.opt_auto_forge.get()):
            self._on_auto_forge_toggled()

    def _build_options_view(self, parent: ttk.Frame) -> None:
        content = scrollable_workspace(parent, padding=14)
        content.columnconfigure(0, weight=3)
        content.columnconfigure(2, weight=2)
        self._build_farming_preset_row(content)
        tk.Frame(content, height=1, bg=ModernColors.BG_BORDER).grid(
            row=1, column=0, columnspan=3, sticky="ew", pady=7,
        )
        core = ttk.Frame(content, style="Card.TFrame")
        core.grid(row=2, column=0, sticky="nsew", padx=(0, 14))
        tk.Frame(content, width=1, bg=ModernColors.BG_BORDER).grid(row=2, column=1, sticky="ns")
        additional = ttk.Frame(content, style="Card.TFrame")
        additional.grid(row=2, column=2, sticky="nsew", padx=(14, 0))
        self._build_farming_options(core)
        self._build_optional_options_card(additional)

    def _build_farming_preset_row(self, parent: ttk.Frame) -> None:
        row = ttk.Frame(parent, style="Card.TFrame")
        row.grid(row=0, column=0, columnspan=3, sticky="ew")
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text="Settings Preset", style="CardTitle.TLabel").grid(row=0, column=0, padx=(0, 10))
        # Tk creates the dropdown list separately from the combobox field.
        row.option_add("*farming_preset*Listbox.font", BODY_FONT)
        row.option_add("*farming_preset*Listbox.background", ModernColors.BG_CARD_LIGHT)
        row.option_add("*farming_preset*Listbox.foreground", ModernColors.TEXT_PRIMARY)
        row.option_add("*farming_preset*Listbox.selectBackground", ModernColors.BG_FOCUS)
        row.option_add("*farming_preset*Listbox.selectForeground", ModernColors.TEXT_PRIMARY)
        self.preset_selector = ttk.Combobox(
            row, name="farming_preset", state="readonly", style="Preset.Dark.TCombobox", font=BODY_FONT, width=22,
            postcommand=self._refresh_preset_choices,
        )
        self.preset_selector.grid(row=0, column=1, sticky="nsew")
        self.preset_selector.bind("<<ComboboxSelected>>", self._select_farming_preset)

        self.btn_save_new_preset = ttk.Button(
            row, text="Save as New", style="Workspace.TButton",
            command=lambda: self._save_farming_preset(as_new=True),
        )
        self.btn_overwrite_preset = ttk.Button(
            row, text="Overwrite", style="Workspace.TButton", command=self._save_farming_preset,
        )
        self.btn_rename_preset = ttk.Button(
            row, text="Rename", style="Workspace.TButton", command=self._rename_farming_preset,
        )
        for column, button in enumerate(
            (self.btn_save_new_preset, self.btn_overwrite_preset, self.btn_rename_preset), start=2,
        ):
            button.grid(row=0, column=column, padx=(6, 0))
        self._show_selected_preset("")
        self._refresh_preset_choices()

    def _show_selected_preset(self, name: str) -> None:
        self._selected_preset = name
        self.preset_selector.set(name)
        state = tk.NORMAL if name else tk.DISABLED
        self.btn_overwrite_preset.configure(state=state)
        self.btn_rename_preset.configure(state=state)

    def _refresh_preset_choices(self) -> None:
        try:
            presets = self._preset_store.read()
        except (OSError, ValueError) as exc:
            self.log_warning(f"Could not read settings presets. {exc}")
            return
        self.preset_selector.configure(values=sorted(presets, key=str.casefold))
        if self._selected_preset and self._selected_preset not in presets:
            self._show_selected_preset("")

    def _select_farming_preset(self, _event: object = None) -> None:
        name = self.preset_selector.get()
        try:
            preset = self._preset_store.read().get(name)
            if preset is None:
                raise ValueError(f'The preset "{name}" is no longer available.')
        except (OSError, ValueError) as exc:
            self.preset_selector.set(self._selected_preset)
            messagebox.showerror("Settings Preset", str(exc), parent=self.root)
            return
        self._apply_farming_preset(preset)
        self._show_selected_preset(name)

    def _save_farming_preset(self, *, as_new: bool = False) -> None:
        name = self._selected_preset
        if as_new:
            name = _PresetNameDialog(self.root, "Save as New", "Save").result
            if name is None:
                return
        elif not name:
            return

        try:
            preset = self._capture_farming_preset()
            if as_new:
                name = self._preset_store.create(name, preset)
            else:
                self._preset_store.overwrite(name, preset)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Settings Preset", str(exc), parent=self.root)
            return
        self._show_selected_preset(name)
        self._refresh_preset_choices()

    def _rename_farming_preset(self) -> None:
        name = self._selected_preset
        if not name:
            return
        new_name = _PresetNameDialog(self.root, "Rename Preset", "Rename", initial_name=name).result
        if new_name is None:
            return
        try:
            new_name = self._preset_store.rename(name, new_name)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Settings Preset", str(exc), parent=self.root)
            return
        self._show_selected_preset(new_name)
        self._refresh_preset_choices()

    def _build_header(self, parent: tk.Widget) -> None:
        """Build top application header with title and emulator status."""
        title_row = ttk.Frame(parent, style="Dark.TFrame")
        title_row.pack(fill=tk.X)
        add_window_brand(self.root, title_row, "Single Controller", self.display_scale)
        header_actions = ttk.Frame(title_row, style="Dark.TFrame")
        header_actions.pack(side=tk.RIGHT)

        self.btn_help = self._rounded_button(
            header_actions,
            text="Help",
            font=BOLD_FONT,
            bg=ModernColors.BG_CARD_LIGHT,
            fg=ModernColors.TEXT_PRIMARY,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.TEXT_PRIMARY,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=self.open_help,
            padx=10,
            pady=2,
        )
        self.btn_help.pack(side=tk.LEFT)
        self.settings_button = build_settings_button(
            header_actions, self.opt_cuda_ocr, display_scale=self.display_scale,
            action_tabs=(
                ("Quick Tools & Diagnostics", (
                    ("Screenshot", self.run_screenshot_test),
                    ("Detect Screen", self.run_detect_screen_test),
                    ("Check Stockpiles", self.run_check_stockpiles),
                    ("Skip RoK account", lambda: self.request_account_skip("rok")),
                    ("Skip Gmail account", lambda: self.request_account_skip("gmail")),
                )),
                ("Test Actions", (
                    ("Daily Rewards", self._test_daily_rewards),
                    ("Alliance Help", self._test_alliance_help),
                    ("City Resources", lambda: self._test_city_task(False)),
                    ("Forge Material", lambda: self._test_city_task(True)),
                    ("Test VIP Shop", self._test_vip_shop),
                )),
            ),
        )
        self.settings_button.pack(side=tk.LEFT, padx=(6, 0))

        status_box = ttk.Frame(parent, style="Dark.TFrame")
        status_box.pack(fill=tk.X, pady=(7, 0))

        self.emulator_display = tk.StringVar(self.root, value=_emulator_label(self.opt_emulator.get()))
        self.combo_emulator = ttk.Combobox(
            status_box,
            textvariable=self.emulator_display,
            state="readonly",
            values=[_emulator_label(family.key) for family in families()],
            width=15,
            style="Dark.TCombobox",
            font=BODY_FONT,
        )
        self.combo_emulator.pack(side=tk.LEFT, padx=(0, 6))
        self.combo_emulator.bind("<<ComboboxSelected>>", self._on_emulator_changed)

        self.instance_selector = ttk.Combobox(
            status_box, textvariable=self.instance_choice, state="readonly", width=22,
            style="Dark.TCombobox", font=BODY_FONT,
        )
        self.instance_selector.pack(side=tk.LEFT, padx=(0, 6))
        self.instance_selector.bind("<<ComboboxSelected>>", self._select_instance)

        self.emulator_status_badge = tk.Label(
            status_box,
            text="Emulator: Checking...",
            font=BOLD_FONT,
            bg=ModernColors.BG_CARD_LIGHT,
            fg=ModernColors.TEXT_SECONDARY,
            padx=10,
            pady=4,
            relief=tk.FLAT,
        )
        self.emulator_status_badge.pack(side=tk.LEFT, padx=(0, 6))

        check_btn = self._rounded_button(
            status_box,
            text="Refresh",
            font=BODY_FONT,
            bg=ModernColors.BG_CARD,
            fg=ModernColors.TEXT_SECONDARY,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.TEXT_PRIMARY,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=self._refresh_instances,
            padx=8,
            pady=2,
        )
        check_btn.pack(side=tk.LEFT)

    def open_help(self, _event: tk.Event | None = None) -> None:
        """Open the guide without taking control away from the main window."""
        window = self._help_window
        if window is not None and window.winfo_exists():
            window.deiconify()
            window.lift()
            window.focus_set()
            return

        window = self._help_window = tk.Toplevel(self.root)
        window.title("ROKauto Help")
        window.configure(bg=ModernColors.BG_DARK)
        scale = self.display_scale
        width = min(round(760 * scale), window.winfo_screenwidth() * 9 // 10)
        height = min(round(540 * scale), window.winfo_screenheight() * 9 // 10)
        window.geometry(f"{width}x{height}")
        window.bind("<Escape>", lambda _event: window.destroy())

        style = ttk.Style(window)
        style.configure("Help.TNotebook", background=ModernColors.BG_DARK, borderwidth=0)
        style.configure(
            "Help.TNotebook.Tab",
            background=ModernColors.BG_CARD,
            foreground=ModernColors.TEXT_SECONDARY,
            font=BODY_FONT,
            padding=(10, 6),
        )
        style.map(
            "Help.TNotebook.Tab",
            background=[("selected", ModernColors.BG_CARD_LIGHT)],
            foreground=[("selected", ModernColors.TEXT_PRIMARY)],
        )

        ttk.Label(window, text="ROKauto Help", style="Title.TLabel").pack(
            anchor="w", padx=16, pady=(12, 8)
        )
        notebook = ttk.Notebook(window, style="Help.TNotebook")
        notebook.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 12))
        notebook.enable_traversal()
        for tab, entries in HELP_TOPICS:
            page = ttk.Frame(notebook, style="Card.TFrame")
            notebook.add(page, text=tab)
            guide = tk.Text(
                page, wrap=tk.WORD, font=BODY_FONT,
                bg=ModernColors.BG_CARD, fg=ModernColors.TEXT_PRIMARY,
                padx=14, pady=10, spacing2=3, relief=tk.FLAT, borderwidth=0,
            )
            scrollbar = ttk.Scrollbar(page, orient=tk.VERTICAL, command=guide.yview)
            scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
            guide.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            guide.configure(yscrollcommand=scrollbar.set)
            guide.tag_configure("heading", font=BOLD_FONT)
            for heading, description in entries:
                guide.insert(tk.END, heading + "\n", "heading")
                guide.insert(tk.END, description + "\n\n")
            guide.configure(state=tk.DISABLED)
        notebook.focus_set()

    def _build_run_controls(self, parent: tk.Widget) -> None:
        self.lbl_run_state = tk.Label(
            parent, text="● Idle", font=BOLD_FONT,
            bg=ModernColors.BG_CARD_LIGHT, fg=ModernColors.TEXT_MUTED, padx=10, pady=5,
        )
        self.lbl_run_state.pack(side=tk.RIGHT)
        btn_box = ttk.Frame(parent, style="Card.TFrame")
        btn_box.pack(side=tk.LEFT)
        self.btn_box = btn_box
        btn_box.columnconfigure(0, weight=2)
        btn_box.columnconfigure((1, 2), weight=1, uniform="action_button")
        self.btn_start = ttk.Button(btn_box, text="Start automation", style="Start.TButton", command=self.start_automation)
        style_primary_button(self.btn_start, round(8 * self.display_scale))
        set_button_icon(self.btn_start, "play", ModernColors.ACTION_TEXT, ModernColors.TEXT_MUTED)
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.btn_pause = ttk.Button(
            btn_box, text="Pause", style="Workspace.TButton", state=tk.DISABLED, command=self.toggle_pause,
        )
        self.btn_pause.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        set_button_icon(self.btn_pause, "pause", ModernColors.ACCENT_PURPLE, ModernColors.TEXT_MUTED)
        self.btn_stop = ttk.Button(
            btn_box, text="Stop", style="Stop.TButton", state=tk.DISABLED, command=self.stop_automation,
        )
        self.btn_stop.grid(row=0, column=2, sticky="ew", padx=(0, 8))
        set_button_icon(self.btn_stop, "stop", ModernColors.ACCENT_RED, ModernColors.TEXT_MUTED)

    def _build_farming_options(self, parent: tk.Widget) -> None:
        ttk.Label(parent, text="Core Farming Options", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 8))
        scope_box = tk.Frame(parent, bg=ModernColors.BG_CARD)
        scope_box.pack(fill=tk.X, pady=(0, 8))

        tk.Label(
            scope_box,
            text="Run scope",
            font=BOLD_FONT,
            bg=ModernColors.BG_CARD,
            fg=ModernColors.TEXT_MUTED,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.btn_farm_current_gmail = self._rounded_button(
            scope_box,
            text="Farm This Gmail Only",
            font=BOLD_FONT,
            bg=ModernColors.BG_CARD_LIGHT,
            fg=ModernColors.TEXT_PRIMARY,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.TEXT_PRIMARY,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=lambda: self.start_automation(scope="gmail"),
            padx=7,
            pady=3,
        )
        self.btn_farm_current_gmail.pack(side=tk.LEFT, padx=(0, 4))

        self.btn_farm_current_rok = self._rounded_button(
            scope_box,
            text="Farm This RoK Account Only",
            font=BOLD_FONT,
            bg=ModernColors.BG_CARD_LIGHT,
            fg=ModernColors.TEXT_PRIMARY,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.TEXT_PRIMARY,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=lambda: self.start_automation(scope="rok"),
            padx=7,
            pady=3,
        )
        self.btn_farm_current_rok.pack(side=tk.LEFT)

        checkbutton_style = dict(
            font=BODY_FONT,
            bg=ModernColors.BG_CARD,
            fg=ModernColors.TEXT_PRIMARY,
            selectcolor=ModernColors.BG_DARK,
            activebackground=ModernColors.BG_CARD,
            activeforeground=ModernColors.TEXT_PRIMARY,
            anchor="w",
        )
        tk.Checkbutton(
            parent,
            text=f"{FARMING_OPTION_LABELS['opt_farm']} (Find nodes Lv8→Lv5 & dispatch 5 armies)",
            variable=self.opt_farm,
            command=self.refresh_signed_in_accounts,
            **checkbutton_style,
        ).pack(fill=tk.X, pady=1)

        tk.Checkbutton(
            parent, text=f"{FARMING_OPTION_LABELS['opt_alliance_resource']} (1 march using preset #1)",
            variable=self.opt_alliance_resource,
            command=self._on_alliance_resource_toggled,
            **checkbutton_style,
        ).pack(fill=tk.X, pady=1)

        tk.Checkbutton(
            parent,
            text=f"{FARMING_OPTION_LABELS['opt_switch_gmail']} (Rotate across all signed-in Gmails)",
            variable=self.opt_switch_gmail,
            command=self.refresh_signed_in_accounts,
            **checkbutton_style,
        ).pack(fill=tk.X, pady=1)

        tk.Checkbutton(
            parent,
            text=f"{FARMING_OPTION_LABELS['opt_switch_rok']} (Cycle starred characters within each Gmail)",
            variable=self.opt_switch_rok,
            command=self.refresh_signed_in_accounts,
            **checkbutton_style,
        ).pack(fill=tk.X, pady=1)

        row = tk.Frame(parent, bg=ModernColors.BG_CARD)
        row.pack(fill=tk.X, pady=1)
        tk.Checkbutton(
            row, text=FARMING_OPTION_LABELS["opt_override_resource"],
            variable=self.opt_override_resource, **checkbutton_style,
        ).pack(side=tk.LEFT)
        build_resource_override_dropdown(row, self.opt_override_resource_choice).pack(side=tk.LEFT, padx=(4, 0))

        self._build_signed_in_accounts_panel(parent)

    def request_account_skip(self, kind: str) -> None:
        if not self._is_running:
            cmd = [*worker_command(),
                   "--test-skip-account", kind, "--emulator", self.selected_emulator()]
            if self.gmail_state_path is not None:
                cmd.extend(["--gmail-state", str(self.gmail_state_path)])
            self.log_info(f"Testing {kind.upper()} account skip.")
            self._launch_utility_command(cmd)
            return
        if not self._active_farm_scope:
            self.log_warning("Wait for the current diagnostic to finish before skipping an account.")
            return
        if kind == "rok" and self._active_farm_scope in {"rok", "first"}:
            self.log_warning("RoK account switching is disabled for this run.")
            return
        if kind == "gmail" and not self._active_gmail_switch:
            self.log_warning("Gmail switching is disabled for this run.")
            return
        try:
            request_skip(kind, self._state_path("skip_account.flag"))
        except OSError as exc:
            self.log_error(f"Could not request account skip: {exc}")
            return
        if self._is_paused:
            self.toggle_pause()
        self.log_info(f"Skip {kind.upper()} requested; switching at the next safe farming checkpoint.")

    def _build_signed_in_accounts_panel(self, parent: tk.Widget) -> None:
        """Build the persistent Gmail account list and progress controls."""

        panel = self._rounded_panel(
            parent,
            bg=ModernColors.BG_CARD_LIGHT,
            highlightthickness=1,
            highlightbackground=ModernColors.BG_BORDER,
            padx=8,
            pady=7,
        )
        panel.pack(fill=tk.X, pady=(8, 6))

        self.btn_toggle_accounts = self._rounded_button(
            panel,
            text="▸ Signed-in accounts",
            font=BOLD_FONT,
            bg=ModernColors.BG_CARD_LIGHT,
            fg=ModernColors.TEXT_PRIMARY,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.TEXT_PRIMARY,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            anchor="w",
            command=self._toggle_signed_in_accounts,
        )
        self.btn_toggle_accounts.pack(fill=tk.X)
        self.signed_in_accounts_details = tk.Frame(panel, bg=ModernColors.BG_CARD_LIGHT)

        add_row = tk.Frame(self.signed_in_accounts_details, bg=ModernColors.BG_CARD_LIGHT)
        add_row.pack(fill=tk.X, pady=(5, 6))
        self.entry_gmail_account = tk.Entry(
            add_row,
            textvariable=self.gmail_account_entry,
            width=20,
            font=BODY_FONT,
            bg=ModernColors.BG_DARK,
            fg=ModernColors.TEXT_PRIMARY,
            insertbackground=ModernColors.TEXT_PRIMARY,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=ModernColors.BG_BORDER,
            highlightcolor=ModernColors.ACCENT_BLUE,
        )
        self.entry_gmail_account.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.entry_gmail_account.bind("<Return>", self._add_signed_in_account)
        self.btn_add_gmail_account = self._rounded_button(
            add_row,
            text="Add",
            font=BOLD_FONT,
            bg=ModernColors.ACCENT_BLUE,
            fg=ModernColors.ACTION_TEXT,
            activebackground=ModernColors.ACCENT_BLUE_HOVER,
            activeforeground=ModernColors.ACTION_TEXT,
            disabledforeground=ModernColors.BG_FOCUS,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=self._add_signed_in_account,
            padx=10,
            pady=3,
        )
        self.btn_add_gmail_account.pack(side=tk.RIGHT, before=self.entry_gmail_account, padx=(5, 0))

        self.btn_reset_gmail_progress = self._rounded_button(
            add_row,
            text="Reset Gmail Run Progress",
            font=BOLD_FONT,
            bg=ModernColors.BG_CARD,
            fg=ModernColors.ACCENT_AMBER,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.ACCENT_AMBER,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=self.reset_gmail_run_progress,
            padx=6,
            pady=2,
        )
        self.btn_reset_gmail_progress.pack(
            side=tk.RIGHT, before=self.btn_add_gmail_account, padx=(5, 0), fill=tk.Y,
        )

        list_box = tk.Frame(self.signed_in_accounts_details, bg=ModernColors.BG_CARD_LIGHT)
        list_box.pack(fill=tk.X)
        self.signed_in_accounts_canvas = tk.Canvas(
            list_box,
            height=112,
            bg=ModernColors.BG_CARD_LIGHT,
            highlightthickness=0,
            bd=0,
        )
        scrollbar = tk.Scrollbar(
            list_box,
            orient=tk.VERTICAL,
            command=self.signed_in_accounts_canvas.yview,
        )
        self.signed_in_accounts_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.signed_in_accounts_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.signed_in_accounts_rows = tk.Frame(
            self.signed_in_accounts_canvas,
            bg=ModernColors.BG_CARD_LIGHT,
        )
        self._signed_in_accounts_window = self.signed_in_accounts_canvas.create_window(
            (0, 0),
            anchor="nw",
            window=self.signed_in_accounts_rows,
        )
        self.signed_in_accounts_rows.bind(
            "<Configure>", self._resize_signed_in_accounts_scroll_region
        )
        self.signed_in_accounts_canvas.bind(
            "<Configure>", self._resize_signed_in_accounts_rows
        )
        for widget in (list_box, self.signed_in_accounts_canvas, self.signed_in_accounts_rows, scrollbar):
            self._bind_account_scroll(widget)
        self.refresh_signed_in_accounts()

    def _bind_account_scroll(self, widget: tk.Widget) -> None:
        widget.bind("<MouseWheel>", self._scroll_signed_in_accounts)
        widget.bind("<Button-4>", self._scroll_signed_in_accounts)
        widget.bind("<Button-5>", self._scroll_signed_in_accounts)

    def _scroll_signed_in_accounts(self, event: tk.Event) -> str:
        if event.num == 4:
            units = -1
        elif event.num == 5:
            units = 1
        else:
            units = -int(event.delta / 120) if abs(event.delta) >= 120 else (-1 if event.delta > 0 else 1)
        self.signed_in_accounts_canvas.yview_scroll(units, "units")
        return "break"

    def _toggle_signed_in_accounts(self) -> None:
        if self.signed_in_accounts_details.winfo_manager():
            self.signed_in_accounts_details.pack_forget()
            self.btn_toggle_accounts.config(text="▸ Signed-in accounts")
        else:
            self.signed_in_accounts_details.pack(fill=tk.X)
            self.btn_toggle_accounts.config(text="▾ Signed-in accounts")

    def _state_path(self, name: str) -> Path:
        base = self._base_accounts_path or DEFAULT_SIGNED_IN_ACCOUNTS_PATH
        return instance_state_dir(Path(base).parent, self._instance_index) / name

    def _refresh_at_startup(self) -> None:
        self._initial_refresh_id = None
        self._refresh_instances()

    def _refresh_instances(self) -> None:
        if self._bound_instance is not None:
            self.check_emulator_connection()
            return
        try:
            instances = get_family(self.selected_emulator()).discover()
            self._instances = {f"{item.name} (#{item.index})": item for item in instances}
            self.instance_selector["values"] = list(self._instances)
        except Exception as exc:
            self._instances = {}
            self.instance_selector["values"] = []
            self.log_warning(f"Could not discover MuMu instances: {exc}")
        if self._instance_index is not None:
            match = next((label for label, item in self._instances.items() if item.index == self._instance_index), None)
            if match:
                self.instance_choice.set(match)
            self.check_emulator_connection()
        else:
            self.emulator_status_badge.config(text="Select an instance", fg=ModernColors.TEXT_SECONDARY, bg=ModernColors.BG_CARD_LIGHT)

    def _select_instance(self, _event: object = None) -> None:
        instance = self._instances.get(self.instance_choice.get())
        if instance is None or self._is_running or self._bound_instance is not None:
            return
        self._bind_instance(instance)
        self.check_emulator_connection()

    def _bind_instance(self, instance: EmulatorInstance) -> None:
        self._instance_index = instance.index
        if not self._selected_preset:
            self.opt_vip_shop.set(vip_shop_enabled(self._state_path(VIP_SHOP_FLAG_FILENAME)))
            self.opt_event_pumpkin.set(event_pumpkin_enabled(self._state_path(EVENT_PUMPKIN_FLAG_FILENAME)))
        self.opt_error_png.set(error_png_enabled(self._state_path(ERROR_PNG_FLAG_FILENAME)))
        self.gmail_state_path = self._base_gmail_state_path if instance.index == 0 else self._state_path("gmail_rotation.json")
        account_base = self._base_accounts_path or DEFAULT_SIGNED_IN_ACCOUNTS_PATH
        self.session_summary_path = gui_summary_path(instance.index, self._base_summary_path, account_base.parent)
        self.daily_reward_flag_path = self._base_daily_path if instance.index == 0 else self._state_path("daily_reward.flag")
        self.signed_in_accounts = GmailAccountRegistry(self._base_accounts_path if instance.index == 0 else self._state_path("signed_in_gmail_accounts.json"))
        saved = self._read_saved_farming_summary()
        self._session_targets = saved.current_run_targets if saved else []
        self.resource_dashboard.set_history_scope(self.selected_emulator(), instance.index)
        self._dashboard_targets.clear()
        self.resource_dashboard.set_run_targets(FarmingPeriod.RUN, [])
        self.resource_dashboard.set_run_targets(FarmingPeriod.LAST_RUN, saved.dashboard_last_targets if saved else [])
        self.root.title(f"ROKauto — {instance.name} (#{instance.index})")
        self.refresh_signed_in_accounts()

    def _require_instance(self) -> bool:
        if self._instance_index is None:
            self.log_warning("Select a MuMu instance first.")
            return False
        return True

    def _resize_signed_in_accounts_scroll_region(self, _event: object = None) -> None:
        self.signed_in_accounts_canvas.configure(
            scrollregion=self.signed_in_accounts_canvas.bbox("all")
        )

    def _resize_signed_in_accounts_rows(self, event: tk.Event[tk.Misc]) -> None:
        self.signed_in_accounts_canvas.itemconfigure(
            self._signed_in_accounts_window,
            width=event.width,
        )

    def _add_signed_in_account(self, _event: object = None) -> None:
        """Save a manually supplied Gmail address as an unverified account."""

        if not self._require_instance():
            return
        value = self.gmail_account_entry.get()
        try:
            account = self.signed_in_accounts.add_manual(value)
        except OSError as exc:
            self.log_error(f"Could not save the signed-in Gmail list: {exc}")
            return
        if account is None:
            self.log_warning("Enter a Gmail address before adding it.")
            return
        self.gmail_account_entry.set("")
        self.refresh_signed_in_accounts()
        self.log_info(
            f"Added {account.identity.label()} as unknown until verified in-game."
        )

    def _remove_signed_in_account(self, identity: GmailIdentity) -> None:
        try:
            removed = self.signed_in_accounts.remove(identity)
        except OSError as exc:
            self.log_error(f"Could not update the signed-in Gmail list: {exc}")
            return
        if removed:
            self.refresh_signed_in_accounts()
            self.log_info(f"Removed {identity.label()} from the signed-in list.")

    def reset_gmail_run_progress(self) -> None:
        """Clear Gmail progress and the saved farming report."""

        if not self._require_instance():
            return
        if self._is_running:
            self.log_warning("Stop the automation before resetting Gmail progress.")
            return
        if not self._acquire_instance_lock():
            return
        try:
            GmailRotation.reset_progress(self.gmail_state_path)
            first_character_path = first_character_gmail_state_path(self.gmail_state_path)
            if first_character_path is not None and first_character_path.exists():
                GmailRotation.reset_progress(first_character_path)
            if self.session_summary_path is not None:
                self.session_summary_path.unlink(missing_ok=True)
        except OSError as exc:
            self.log_error(f"Could not reset Gmail run progress: {exc}")
            return
        finally:
            self._release_instance_lock()
        self._session_targets.clear()
        self._dashboard_targets.clear()
        self.resource_dashboard.set_run_targets(FarmingPeriod.RUN, [])
        self.resource_dashboard.set_run_targets(FarmingPeriod.LAST_RUN, [])
        self.refresh_signed_in_accounts()
        self.log_info("Gmail run progress reset. All signed-in accounts are pending.")
        self.log_info("Current run totals and character action failures cleared.")

    def _toggle_gmail_progress(self, identity: GmailIdentity) -> None:
        """Toggle the saved completion mark while automation is stopped."""
        if self._is_running:
            return
        try:
            rotation = GmailRotation.load(self._displayed_gmail_state_path(), include_completed=True)
            completed = not rotation.is_farmed(identity)
            rotation.set_manual_farmed(identity, completed)
        except OSError as exc:
            self.log_error(f"Could not update Gmail account progress: {exc}")
            return
        self.refresh_signed_in_accounts()
        self.log_info(f"Marked {identity.label()} as {'farmed' if completed else 'pending'}.")

    def _displayed_gmail_state_path(self) -> Path | None:
        if self._is_running:
            first_character = self._active_farm_scope == "first"
        else:
            first_character = (
                self.opt_farm.get() and self.opt_switch_gmail.get() and not self.opt_switch_rok.get()
            )
        if first_character:
            return first_character_gmail_state_path(self.gmail_state_path)
        return self.gmail_state_path

    def refresh_signed_in_accounts(self) -> None:
        """Render saved accounts with their verification and run-progress state."""

        for child in self.signed_in_accounts_rows.winfo_children():
            child.destroy()
        if self._instance_index is None:
            tk.Label(
                self.signed_in_accounts_rows, text="Select an instance to view accounts",
                bg=ModernColors.BG_CARD_LIGHT, fg=ModernColors.TEXT_MUTED, font=BODY_FONT, anchor="w",
            ).pack(fill=tk.X, padx=3, pady=4)
            return
        state_path = self._displayed_gmail_state_path()
        try:
            accounts = self.signed_in_accounts.load()
            farmed = GmailRotation.farmed_from_path(state_path)
            rotation = GmailRotation.load(state_path, include_completed=True)
        except OSError as exc:
            self.log_error(f"Could not read Gmail account progress: {exc}")
            accounts, farmed = [], []
            rotation = GmailRotation()

        if not accounts:
            tk.Label(
                self.signed_in_accounts_rows,
                text="(empty)",
                font=(*BODY_FONT, "italic"),
                bg=ModernColors.BG_CARD_LIGHT,
                fg=ModernColors.TEXT_MUTED,
                anchor="w",
            ).pack(fill=tk.X, padx=3, pady=4)
            self._resize_signed_in_accounts_scroll_region()
            return

        for position, account in enumerate(accounts, start=1):
            row = tk.Frame(
                self.signed_in_accounts_rows,
                bg=ModernColors.BG_CARD_LIGHT,
            )
            row.pack(fill=tk.X, pady=1)
            completed = any(account.identity.matches(identity) for identity in farmed)
            tk.Button(
                row,
                text="✓" if completed else "✕",
                font=BOLD_FONT,
                bg=ModernColors.BG_CARD_LIGHT,
                fg=(
                    ModernColors.ACCENT_GREEN
                    if completed
                    else ModernColors.ACCENT_RED
                ),
                width=2,
                bd=0,
                relief=tk.FLAT,
                activebackground=ModernColors.BG_CARD_LIGHT,
                cursor="hand2",
                state=tk.DISABLED if self._is_running else tk.NORMAL,
                disabledforeground=(ModernColors.ACCENT_GREEN if completed else ModernColors.ACCENT_RED),
                command=lambda identity=account.identity: self._toggle_gmail_progress(identity),
            ).pack(side=tk.LEFT)
            account_text = f"{position}. " + (account.identity.email or (f"UID {account.identity.uid}" if account.identity.uid else "unknown Gmail"))
            if state_path != self.gmail_state_path:
                account_text += f" - first starred character - farmed {int(completed)}/1"
            else:
                progress = rotation.get_character_display_progress(account.identity) or {}
                index = progress.get("current_index", progress.get("selected_index", progress.get("index")))
                rok_position = index + 1 if isinstance(index, int) and index >= 0 else "?"
                arrow = {1: "↓", -1: "↑"}.get(progress.get("direction"), "")
                total = progress.get("total")
                total_text = total if isinstance(total, int) and total > 0 else "?"
                count = rotation.character_farmed_count(account.identity)
                account_text += f" - position {rok_position}{arrow} - farmed {count}/{total_text}"
            tk.Button(
                row,
                text="Remove",
                font=BODY_FONT,
                bg=ModernColors.BG_CARD,
                fg=ModernColors.TEXT_SECONDARY,
                activebackground=ModernColors.BG_BORDER,
                activeforeground=ModernColors.TEXT_PRIMARY,
                bd=0,
                relief=tk.FLAT,
                cursor="hand2",
                command=lambda identity=account.identity: self._remove_signed_in_account(
                    identity
                ),
                padx=4,
                pady=1,
                state=(tk.DISABLED if self._is_running else tk.NORMAL),
            ).pack(side=tk.RIGHT)
            tk.Label(
                row,
                text="verified" if account.verified else "unknown",
                font=BOLD_FONT,
                bg=(ModernColors.BG_SUCCESS if account.verified else ModernColors.BG_BORDER),
                fg=(ModernColors.ACCENT_GREEN if account.verified else ModernColors.TEXT_SECONDARY),
                padx=4,
                pady=1,
            ).pack(side=tk.RIGHT, padx=4)
            account_label = tk.Label(
                row, text=account_text, font=BODY_FONT, bg=ModernColors.BG_CARD_LIGHT,
                fg=ModernColors.TEXT_PRIMARY, anchor="w", justify=tk.LEFT, width=1,
            )
            account_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
            account_label.bind("<Configure>", lambda event: event.widget.configure(wraplength=event.width - 2))
        for row in self.signed_in_accounts_rows.winfo_children():
            self._bind_account_scroll(row)
            for widget in row.winfo_children():
                self._bind_account_scroll(widget)
        self._resize_signed_in_accounts_scroll_region()

    def _build_optional_options_card(self, parent: tk.Widget) -> None:
        """Build the optional automation controls."""
        ttk.Label(parent, text="Additional Automation Options", style="CardTitle.TLabel").pack(
            anchor="w", pady=(0, 8),
        )

        for name, title, _ in ADDITIONAL_FARMING_OPTIONS:
            var = self.farming_options[name]
            row = tk.Frame(parent, bg=ModernColors.BG_CARD)
            row.pack(fill=tk.X, pady=1)

            cb = tk.Checkbutton(
                row,
                text=title,
                variable=var,
                font=BODY_FONT,
                bg=ModernColors.BG_CARD,
                fg=ModernColors.TEXT_PRIMARY,
                selectcolor=ModernColors.BG_DARK,
                activebackground=ModernColors.BG_CARD,
                activeforeground=ModernColors.TEXT_PRIMARY,
                command=(self._on_auto_forge_toggled if title == "Auto Forge Material"
                         else lambda t=title, v=var: self._on_optional_option_toggled(t, v)),
                anchor="w",
            )
            cb.pack(side=tk.LEFT)

            if title == "Auto Forge Material":
                self.combo_forge_material = ttk.Combobox(
                    row,
                    textvariable=self.opt_forge_material,
                    values=FORGE_MATERIALS,
                    state="readonly",
                    width=8,
                    style="Dark.TCombobox",
                    font=BODY_FONT,
                )
                self.combo_forge_material.pack(side=tk.LEFT, padx=(4, 0))
                self.combo_forge_material.bind(
                    "<<ComboboxSelected>>", self._on_forge_material_changed
                )


    def _build_console(self, parent: tk.Widget) -> None:
        """Build the bottom console area showing live application output."""
        header_bar = tk.Frame(parent, bg=ModernColors.BG_DARK)
        header_bar.pack(fill=tk.X, pady=(0, 4))

        self.console_line_count = tk.Label(
            header_bar,
            text="(Ready)",
            font=BODY_FONT,
            bg=ModernColors.BG_DARK,
            fg=ModernColors.TEXT_MUTED,
        )
        self.console_line_count.pack(side=tk.LEFT, padx=6)

        # Right-side console toolbar buttons
        btn_copy = self._rounded_button(
            header_bar,
            text="Copy Log",
            font=BODY_FONT,
            bg=ModernColors.BG_CARD,
            fg=ModernColors.TEXT_SECONDARY,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.TEXT_PRIMARY,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=self.copy_console_log,
            padx=6,
            pady=1,
        )
        btn_copy.pack(side=tk.RIGHT, padx=(4, 0))

        btn_clear = self._rounded_button(
            header_bar,
            text="Clear",
            font=BODY_FONT,
            bg=ModernColors.BG_CARD,
            fg=ModernColors.TEXT_SECONDARY,
            activebackground=ModernColors.BG_BORDER,
            activeforeground=ModernColors.TEXT_PRIMARY,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
            command=self.clear_console,
            padx=6,
            pady=1,
        )
        btn_clear.pack(side=tk.RIGHT, padx=(4, 0))

        cb_scroll = tk.Checkbutton(
            header_bar,
            text="Auto-scroll",
            variable=self.opt_autoscroll,
            font=BODY_FONT,
            bg=ModernColors.BG_DARK,
            fg=ModernColors.TEXT_SECONDARY,
            selectcolor=ModernColors.BG_CARD,
            activebackground=ModernColors.BG_DARK,
            activeforeground=ModernColors.TEXT_PRIMARY,
        )
        cb_scroll.pack(side=tk.RIGHT, padx=(4, 6))

        tk.Checkbutton(
            header_bar,
            text=ERROR_PNG_LABEL,
            variable=self.opt_error_png,
            font=BODY_FONT,
            bg=ModernColors.BG_DARK,
            fg=ModernColors.TEXT_SECONDARY,
            selectcolor=ModernColors.BG_CARD,
            activebackground=ModernColors.BG_DARK,
            activeforeground=ModernColors.TEXT_PRIMARY,
            command=self._on_error_png_toggled,
        ).pack(side=tk.RIGHT, padx=(4, 6))

        # Console Text Box with Scrollbar
        console_container = self._rounded_panel(
            parent,
            bg=ModernColors.BG_CONSOLE,
            highlightthickness=1,
            highlightbackground=ModernColors.BG_BORDER,
        )
        console_container.pack(fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(console_container, orient=tk.VERTICAL, style="Workspace.Vertical.TScrollbar")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        console_font = self._pick_console_font()

        self.txt_console = tk.Text(
            console_container,
            bg=ModernColors.BG_CONSOLE,
            fg=ModernColors.LOG_NORMAL,
            insertbackground=ModernColors.TEXT_PRIMARY,
            font=console_font,
            wrap=tk.WORD,
            yscrollcommand=scrollbar.set,
            padx=10,
            pady=8,
            bd=0,
            highlightthickness=1,
            highlightbackground=ModernColors.BG_CONSOLE,
            highlightcolor=ModernColors.ACCENT_PURPLE,
            relief=tk.FLAT,
        )
        self.txt_console.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.txt_console.yview)

        # Configure color highlight tags for the console
        self.txt_console.tag_configure("normal", foreground=ModernColors.LOG_NORMAL)
        self.txt_console.tag_configure(
            "timestamp", foreground=ModernColors.LOG_TIMESTAMP
        )
        self.txt_console.tag_configure(
            "success", foreground=ModernColors.LOG_SUCCESS, font=(console_font[0], console_font[1], "bold")
        )
        self.txt_console.tag_configure(
            "error", foreground=ModernColors.LOG_ERROR, font=(console_font[0], console_font[1], "bold")
        )
        self.txt_console.tag_configure(
            "warning", foreground=ModernColors.LOG_WARNING
        )
        self.txt_console.tag_configure("info", foreground=ModernColors.LOG_INFO)
        self.txt_console.tag_configure(
            "planned", foreground=ModernColors.LOG_PLANNED
        )

        for label, color in TAG_COLORS.items():
            self.txt_console.tag_configure(
                f"label_{label}", foreground=color,
                font=(console_font[0], console_font[1], "bold"),
            )

    def _pick_console_font(self) -> tuple[str, int]:
        """Return available monospace font for console."""
        available = tkfont.families(self.root)
        for preferred in ("Cascadia Code", "Consolas", "Courier New"):
            if preferred in available:
                return (preferred, 12)
        return ("Courier", 12)

    def log_raw(self, message: str, tag: str | None = None) -> None:
        """Append raw line to console text widget."""
        self.txt_console.insert(tk.END, message, tag if tag else "normal")
        if self.opt_autoscroll.get():
            self.txt_console.see(tk.END)

    def log(self, message: str, tag: str | None = None) -> None:
        """Render a muted time, colored category and readable action text."""
        timestamp = datetime.now().strftime("%H:%M:%S  ")
        self.txt_console.insert(tk.END, timestamp, "timestamp")

        # Automatic tag detection if not explicitly given
        if not tag:
            lower = message.lower()
            if any(k in lower for k in ("error", "failed", "exception", "traceback")):
                tag = "error"
            elif any(k in lower for k in ("connected", "success", "completed", "saved")):
                tag = "success"
            elif any(k in lower for k in ("warning", "stopped safely", "contested", "skip")):
                tag = "warning"
            elif any(k in lower for k in ("[planned", "[notice", "future", "upcoming")):
                tag = "planned"
            elif any(k in lower for k in ("emulator:", "screen:", "account:", "starting")):
                tag = "info"
            else:
                tag = "normal"

        label, action = split_log(message, tag if tag != "normal" else "Info")
        self.txt_console.insert(tk.END, f"[{label}] ", f"label_{label}")
        body_tag = tag if tag in {"error", "warning"} else "normal"
        self.txt_console.insert(tk.END, action + "\n", body_tag)
        if self.opt_autoscroll.get():
            self.txt_console.see(tk.END)

    def log_info(self, message: str) -> None:
        self.log(f"[INFO] {message}", tag="info")

    def log_success(self, message: str) -> None:
        self.log(f"[SUCCESS] {message}", tag="success")

    def log_warning(self, message: str) -> None:
        self.log(f"[WARNING] {message}", tag="warning")

    def log_error(self, message: str, *, kind: str = "ui") -> None:
        self.log(f"[ERROR] {message}", tag="error")
        instance = f"{self.opt_emulator.get()}-{self._instance_index}" if self._instance_index is not None else None
        report_failure(None, kind, reason=message, log=self.log, instance=instance)

    def clear_console(self) -> None:
        """Clear all console text."""
        self.txt_console.delete("1.0", tk.END)
        self.log_info("Console cleared.")

    def copy_console_log(self) -> None:
        """Copy all console text to Windows clipboard."""
        content = self.txt_console.get("1.0", tk.END)
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        self.log_info("Full console output copied to clipboard.")

    def selected_emulator(self) -> str:
        """Return the emulator family key behind the displayed label."""

        display = self.emulator_display.get()
        for family in families():
            if _emulator_label(family.key) == display:
                return family.key
        return self.opt_emulator.get()

    def _on_emulator_changed(self, _event: object = None) -> None:
        """Explain the selected emulator and check that it is installed."""

        key = self.selected_emulator()
        self.opt_emulator.set(key)
        try:
            family = get_family(key)
        except Exception as exc:
            self.log_error(f"Unknown emulator: {exc}")
            return

        if family.is_installed():
            self.log_success(f"Emulator ready: {family.label} ({', '.join(str(f) for f in family.install_folders())})")
        else:
            self.log_warning(
                f"{family.label} does not look installed on this machine. "
                "Install it, or pick another emulator."
            )

        self._check_adb_ready()

    def _connected_adb(self) -> tuple[str, str]:
        from rok_automation.game.adb import _run_global, find_adb_device, find_adb_executable

        family = get_family(self.selected_emulator())
        adb_path = find_adb_executable(family)
        preferred = [
            f"127.0.0.1:{item.details['adb_port']}" for item in family.discover()
            if item.index == self._instance_index and item.running and item.details.get("adb_port")
        ]
        if family.key == "mumu":
            if not preferred:
                raise RuntimeError("No running MuMu instance was found")
            _run_global(adb_path, ["connect", preferred[0]], timeout=25)
        device = find_adb_device(adb_path, preferred=preferred)
        if family.key == "mumu" and device not in preferred:
            raise RuntimeError("MuMu is not connected to ADB")
        return device, adb_path

    def _check_adb_ready(self) -> None:
        """Report whether the emulator accepts input over ADB."""

        if not self._require_instance():
            return
        self.log_info("MuMu uses native capture when available and ADB for input.")

        try:
            device, adb_path = self._connected_adb()
        except Exception as exc:
            self.log_error(
                f"Input over ADB is not available: {exc}. Enable 'ADB "
                "debugging' with a local connection in the emulator settings "
                "and restart the emulator."
            )
            return
        self.log_success(f"ADB ready: {device} via {adb_path}")

    def _cancel_connection_retry(self) -> None:
        if self._connection_retry_id is not None:
            self.root.after_cancel(self._connection_retry_id)
            self._connection_retry_id = None

    def _retry_emulator_connection(self) -> None:
        self._connection_retry_id = None
        self.check_emulator_connection()

    def check_emulator_connection(self) -> bool:
        """Check if the emulator is reachable and update the status badge.

        MuMu uses native capture when available and ADB for input.
        """

        if self._instance_index is None:
            self._cancel_connection_retry()
            self.emulator_status_badge.config(text="Select an instance", fg=ModernColors.TEXT_SECONDARY, bg=ModernColors.BG_CARD_LIGHT)
            return False
        try:
            device, _ = self._connected_adb()
        except Exception:
            self.emulator_status_badge.config(
                text="Instance not opened",
                fg=ModernColors.ACCENT_RED,
                bg=ModernColors.BG_DANGER,
            )
            if self._connection_retry_id is None:
                self._connection_retry_id = self.root.after(5000, self._retry_emulator_connection)
            return False
        self.show_connected(device)
        return True

    def show_connected(self, device: str) -> None:
        self._cancel_connection_retry()
        self.emulator_status_badge.config(
            text=f"Emulator: Connected ({device})",
            fg=ModernColors.ACCENT_GREEN,
            bg=ModernColors.BG_SUCCESS,
        )

    def _on_alliance_resource_toggled(self) -> None:
        if self._instance_index is None:
            return
        try:
            set_alliance_resource(bool(self.opt_alliance_resource.get()), self._state_path("alliance_resource.flag"))
        except OSError as exc:
            self.log_error(f"Could not update alliance resource farming: {exc}")
            return
        self.log_info("Alliance resource option updated; takes effect from the next character.")

    def _on_error_png_toggled(self) -> None:
        if self._instance_index is None:
            return
        flag = self._state_path(ERROR_PNG_FLAG_FILENAME)
        try:
            set_error_png_enabled(self.opt_error_png.get(), flag)
        except OSError as exc:
            self.opt_error_png.set(error_png_enabled(flag))
            self.log_error(f"Could not update Save Error PNGs: {exc}")

    def _on_optional_option_toggled(self, title: str, var: tk.Variable) -> None:
        """Save changes to the worker's optional routines."""
        if self._instance_index is None:
            return
        state_str = "ENABLED" if var.get() else "DISABLED"
        if title == COLLECT_EVENT_PUMPKIN:
            flag = self._state_path(EVENT_PUMPKIN_FLAG_FILENAME)
            try:
                set_event_pumpkin(bool(var.get()), flag)
            except OSError as exc:
                var.set(event_pumpkin_enabled(flag))
                self.log_error(f"Could not update {title}: {exc}")
                return
            self.log_info(f"{title} {state_str.lower()} for the next City chores check.")
            return
        if title == _VIP_SHOP_LABEL:
            try:
                set_vip_shop(bool(var.get()), self._state_path(VIP_SHOP_FLAG_FILENAME))
            except OSError as exc:
                self.log_error(f"Could not update {_VIP_SHOP_LABEL}: {exc}")
                return
            self.log_info(f"VIP Shop buying {state_str.lower()} for this instance.")
            return
        if title == "Alliance Help":
            try:
                set_alliance_help(bool(var.get()), self._state_path("alliance_help.flag"))
            except OSError as exc:
                self.log_error(f"Could not update Alliance Help: {exc}")
                return
            self.log_info(f"Alliance Help {state_str.lower()}. Applies on the next post-farming return to City.")
            return
        if title == "Collect Daily Rewards":
            # The automation runs in its own process, so the option is
            # handed over through a flag file that is read before every
            # account. Switching it on therefore takes effect from the
            # next account, even in the middle of a run.
            enabled = bool(var.get())
            try:
                set_daily_rewards(enabled, self.daily_reward_flag_path)
            except OSError as exc:
                self.log_error(f"Could not update the daily reward option: {exc}")
                return
            self.log(
                f"[Option] {title} set to {state_str}. "
                + (
                    "Rewards will be claimed from the next account "
                    "(daily VIP points, VIP free chest and the Campaign "
                    "golden chest)."
                    if enabled
                    else "No more rewards will be claimed."
                ),
                tag="info" if enabled else "warning",
            )
            return

        if title == "Collect City Resources":
            enabled = bool(var.get())
            try:
                set_city_resources(enabled, self._state_path("city_resources.flag"))
            except OSError as exc:
                self.log_error(f"Could not update city resource collection: {exc}")
                return
            self.log(
                f"[Option] {title} set to {state_str}. "
                + (
                    "Ready city icons will be collected from the next account."
                    if enabled
                    else "No more city resources will be collected."
                ),
                tag="info" if enabled else "warning",
            )
            return

    def _on_auto_forge_toggled(self) -> None:
        """Persist the selected forge material for the worker process."""

        if self._instance_index is None:
            return
        enabled = bool(self.opt_auto_forge.get())
        try:
            set_forge_material(self.opt_forge_material.get() if enabled else None, self._state_path("forge_material.txt"))
        except OSError as exc:
            self.log_error(f"Could not update the forge option: {exc}")
            return
        state = "ENABLED" if enabled else "DISABLED"
        detail = (
            f"The forge will select {self.opt_forge_material.get()}."
            if enabled
            else "No more forge production will be started."
        )
        self.log(f"[Option] Auto Forge Material set to {state}. {detail}")

    def _on_forge_material_changed(self, _event: object = None) -> None:
        """Remember the material and update a running forge when enabled."""

        try:
            FORGE_PREFERENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
            FORGE_PREFERENCE_PATH.write_text(self.opt_forge_material.get(), encoding="utf-8")
        except OSError as exc:
            self.log_error(f"Could not save the forge material preference: {exc}")
        if self._instance_index is None or not self.opt_auto_forge.get():
            return
        try:
            set_forge_material(self.opt_forge_material.get(), self._state_path("forge_material.txt"))
        except OSError as exc:
            self.log_error(f"Could not select forge material: {exc}")
            return
        self.log_info(
            f"Forge material changed to {self.opt_forge_material.get()}; "
            "it takes effect from the next account."
        )

    def _test_vip_shop(self) -> None:
        """Run the real purchase routine on the currently open character."""
        if self._is_running:
            self.log_warning("Cannot run test while automation is active.")
            return
        if not self._require_instance():
            return
        self.log_info("Testing VIP Shop on the current character. The test buys the chest if in stock.")
        self._launch_utility_command(
            [*worker_command(), "--test-vip-shop", "--emulator", self.selected_emulator()],
        )

    def _test_city_task(self, forge: bool) -> None:
        """Run one city action on the current account without changing options."""
        if self._is_running:
            self.log_warning("Cannot run test while automation is active.")
            return
        cmd = [*worker_command(),
               "--emulator", self.selected_emulator()]
        if forge:
            material = self.opt_forge_material.get()
            cmd.extend(["--test-forge-material", material])
            self.log_info(f"Testing forge production: {material}.")
        else:
            cmd.append("--test-city-resources")
            self.log_info("Testing city resource collection.")
        self._launch_utility_command(cmd)

    def _test_alliance_help(self) -> None:
        if self._is_running:
            self.log_warning("Cannot run test while automation is active.")
            return
        self.log_info("Testing Alliance Help on the current view.")
        self._launch_utility_command(
            [*worker_command(), "--test-alliance-help", "--emulator", self.selected_emulator()],
        )

    def _test_daily_rewards(self) -> None:
        if self._is_running:
            self.log_warning("Cannot run test while automation is active.")
            return
        self.log_info("Testing Daily Rewards collection (VIP & Campaign).")
        self._launch_utility_command([*worker_command(), "--daily-reward-only"])

    @error_screenshot_run()
    def start_automation(self, scope: str = "all") -> None:
        """Compile selected options and launch the automation worker subprocess."""
        self.workspace.select(self.live_log_view)
        if self._is_running:
            self.log_warning("Automation is already running.")
            return

        if not self._require_instance():
            return
        if scope not in {"all", "gmail", "rok"}:
            raise ValueError(f"Unsupported farm scope: {scope}")

        # Check options
        farm_enabled = bool(self.opt_farm.get())
        alliance_enabled = bool(self.opt_alliance_resource.get())
        daily_rewards = bool(self.opt_daily_reward.get())
        city_tasks_enabled = (
            self.opt_collect_city_resources.get() or self.opt_auto_forge.get()
            or self.opt_vip_shop.get() or self.opt_alliance.get() or self.opt_event_pumpkin.get()
        )
        account_actions = farm_enabled or alliance_enabled or daily_rewards or city_tasks_enabled
        switch_gmail = scope == "all" and self.opt_switch_gmail.get()
        switch_rok = scope == "gmail" or (scope == "all" and self.opt_switch_rok.get())
        cycle_only = not account_actions and switch_gmail
        farm_scope, target = {
            (True, True): ("all", "all starred RoK characters across signed-in Gmail accounts"),
            (True, False): ("first", "the first starred RoK character in each signed-in Gmail"),
            (False, True): ("gmail", "all starred RoK characters in the current Gmail"),
            (False, False): ("rok", "the current RoK character"),
        }[switch_gmail, switch_rok]
        options = {
            "Auto Farm Resources": farm_enabled,
            "Farm Alliance Resource Node": alliance_enabled,
            "Switch Gmail Accounts": switch_gmail,
            "Switch RoK Accounts": account_actions and switch_rok,
            "Daily Rewards": daily_rewards,
            "City Resources": bool(self.opt_collect_city_resources.get()),
            COLLECT_EVENT_PUMPKIN: bool(self.opt_event_pumpkin.get()),
            "Forge Material": bool(self.opt_auto_forge.get()),
            "Alliance Help": bool(self.opt_alliance.get()),
        }
        for name, enabled in options.items():
            detail = f" ({self.opt_forge_material.get()})" if name == "Forge Material" and enabled else ""
            self.log(f"[Option] {name}: {'Enabled' if enabled else 'Disabled'}{detail}")
        if cycle_only:
            self.log_info("Plan: cycle through signed-in Gmail accounts and return to the starting Gmail. No farming, character switching, rewards or city tasks will run.")
        elif farm_enabled:
            self.log_info(f"Plan: farm {target}, with enabled rewards and city tasks.")
        elif alliance_enabled:
            self.log_info(f"Plan: farm the alliance node and run enabled routines for {target}.")
        elif account_actions:
            self.log_info(f"Plan: run enabled rewards and city tasks for {target}.")
        else:
            self.log_info("Plan: no executable actions enabled for this scope; nothing to run.")
            return
        if daily_rewards:
            self.log_info(
                "Daily Rewards active: VIP points, free VIP chest, and Campaign golden chest will be claimed."
            )

        if not self._acquire_instance_lock():
            return
        cmd = worker_command()
        cmd.extend(["--emulator", self.selected_emulator()])
        if self.gmail_state_path is not None:
            cmd.extend(["--gmail-state", str(self.gmail_state_path)])
        if cycle_only:
            cmd.append("--cycle-gmail-only")
        else:
            if farm_enabled:
                cmd.append("--farm")
                if self.opt_override_resource.get():
                    cmd.extend(["--resource-override", self.opt_override_resource_choice.get().lower()])
            else:
                cmd.append("--account-tasks-only")
                if alliance_enabled:
                    cmd.append("--alliance-resource")
            try:
                set_daily_rewards(daily_rewards, self.daily_reward_flag_path)
                set_city_resources(bool(self.opt_collect_city_resources.get()), self._state_path("city_resources.flag"))
                set_event_pumpkin(bool(self.opt_event_pumpkin.get()), self._state_path(EVENT_PUMPKIN_FLAG_FILENAME))
                set_alliance_resource(alliance_enabled, self._state_path("alliance_resource.flag"))
                set_alliance_help(bool(self.opt_alliance.get()), self._state_path("alliance_help.flag"))
                set_vip_shop(bool(self.opt_vip_shop.get()), self._state_path(VIP_SHOP_FLAG_FILENAME))
                set_forge_material(
                    self.opt_forge_material.get()
                    if self.opt_auto_forge.get()
                    else None,
                    self._state_path("forge_material.txt"),
                )
            except OSError as exc:
                self.log_error(f"Could not apply automation options: {exc}")
                self._release_instance_lock()
                return
        if account_actions and not switch_gmail:
            cmd.append("--no-switch-gmail")
        if account_actions and not switch_rok:
            cmd.append("--current-rok-only")

        try:
            clear_skip(self._state_path("skip_account.flag"))
        except OSError as exc:
            self.log_error(f"Could not clear a previous skip request: {exc}")
            self._release_instance_lock()
            return
        self._active_farm_scope = farm_scope if account_actions else None
        self._active_gmail_switch = account_actions and switch_gmail
        self._active_account_tasks_only = account_actions and not farm_enabled
        if farm_enabled:
            saved = self._read_saved_farming_summary()
            if saved is not None:
                self._session_targets = saved.current_run_targets
                previous = saved.dispatched_this_run if saved.status == "running" else saved.dashboard_last_targets
                self.resource_dashboard.set_run_targets(FarmingPeriod.LAST_RUN, previous)
            self._dashboard_run_id = uuid4().hex
            self._dashboard_targets.clear()
            self.resource_dashboard.set_run_targets(FarmingPeriod.RUN, [])
        self.log_info(f"Starting automation with command: {' '.join(cmd)}")
        self._start_worker(cmd)

    def _spawn_process(self, cmd: list[str]) -> subprocess.Popen[str]:
        """Start the worker subprocess and return its handle.

        The process is created on the calling thread so the handle exists
        immediately. Creating it inside the reader thread left STOP with
        nothing to kill when the user clicked straight after START.
        """

        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONUTF8"] = "1"
        env["ROK_STATE_DIR"] = str(self._state_path(".").resolve())
        env[FARMING_HISTORY_ENV] = str(farming_history_path().resolve())
        env["ROK_GUI_WORKER"] = "1"
        env[RESTART_ROK_PREFERENCE_ENV] = str(restart_rok_preference_path().resolve())
        use_cuda = bool(self.opt_cuda_ocr.get())
        env[CUDA_OCR_ENV] = "1" if use_cuda else "0"
        if use_cuda:
            cmd = [worker_command(cuda_ocr=True)[0], *cmd[1:]]
        env[RUN_STARTED_AT_ENV] = error_run_start_time().isoformat()
        if getattr(self, "_dashboard_run_id", None):
            env[FARMING_RUN_ID_ENV] = self._dashboard_run_id
        if self.session_summary_path is not None:
            env[SESSION_SUMMARY_PATH_ENV] = str(self.session_summary_path.resolve())

        creationflags = 0
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        return subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creationflags,
            cwd=data_root() if use_cuda and not getattr(sys, "frozen", False) else None,
            env=env,
        )

    def _acquire_instance_lock(self) -> bool:
        if self._instance_lock is not None:
            return True
        path = self._state_path("instance.lock")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle = open(path, "a+b")
        except OSError as exc:
            self.log_error(f"Could not open the instance lock: {exc}")
            return False
        try:
            if sys.platform == "win32":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            self.log_warning("This MuMu instance is already controlled by another ROKauto window.")
            return False
        self._instance_lock = handle
        return True

    def _release_instance_lock(self) -> None:
        if self._instance_lock is not None:
            self._instance_lock.close()
            self._instance_lock = None

    @error_screenshot_run()
    def _start_worker(self, cmd: list[str]) -> None:
        """Spawn the worker process and start streaming its output."""

        if not self._require_instance():
            return
        if not self._acquire_instance_lock():
            return
        cmd.extend(["--emulator-index", str(self._instance_index)])
        try:
            set_error_png_enabled(self.opt_error_png.get(), self._state_path(ERROR_PNG_FLAG_FILENAME))
            clear_paused(self._state_path("pause.flag"))
            process = self._spawn_process(cmd)
        except Exception as exc:
            self.log_error(f"Failed to start the automation process: {exc}", kind="worker startup")
            self._dashboard_run_id = None
            self._release_instance_lock()
            self._set_running_state(False)
            return

        self._current_process = process
        self._set_running_state(True)
        self._worker_thread = threading.Thread(
            target=self._run_subprocess_worker,
            args=(process,),
            daemon=True,
        )
        self._worker_thread.start()

    def run_screenshot_test(self) -> None:
        """Run quick screenshot diagnostic command."""
        if self._is_running:
            self.log_warning("Cannot run test while automation is active.")
            return
        cmd = [
            *worker_command(),
            "--screenshot",
            "--emulator",
            self.selected_emulator(),
        ]
        self.log_info("Executing screenshot test...")
        self._launch_utility_command(cmd)

    def run_detect_screen_test(self) -> None:
        """Run quick screen classification diagnostic command."""
        if self._is_running:
            self.log_warning("Cannot run test while automation is active.")
            return
        cmd = [
            *worker_command(),
            "--detect-screen",
            "--emulator",
            self.selected_emulator(),
        ]
        self.log_info("Executing screen detection diagnostic...")
        self._launch_utility_command(cmd)

    def run_check_stockpiles(self) -> None:
        """Run the stockpile diagnostic: top-bar amounts + farming choice."""
        if self._is_running:
            self.log_warning("Cannot run test while automation is active.")
            return
        cmd = [
            *worker_command(),
            "--check-stockpiles",
            "--emulator",
            self.selected_emulator(),
        ]
        self.log_info("Reading the top-bar stockpiles...")
        self._launch_utility_command(cmd)

    def _launch_utility_command(self, cmd: list[str]) -> None:
        """Run a short utility command in background."""
        self._active_farm_scope = None
        self._start_worker(cmd)

    def _run_subprocess_worker(self, process: subprocess.Popen[str]) -> None:
        """Background worker thread that streams a subprocess's output."""
        try:
            if process.stdout is not None:
                with process.stdout as stream:
                    for line in iter(stream.readline, ""):
                        # Native Windows libraries can write UTF-16 to the merged worker stream.
                        self._output_queue.put(line.replace("\x00", "").rstrip("\r\n"))

            process.wait()
            return_code = process.returncode

            if return_code == 0:
                self._output_queue.put("[SUCCESS] Process completed successfully.")
            else:
                self._output_queue.put(
                    f"[ERROR] Process exited with return code {return_code}."
                )

        except Exception as exc:
            self._output_queue.put(f"[ERROR] Failed to execute process: {exc}")
        finally:
            self._current_process = None
            self._output_queue.put(None)  # Sentinel for completion

    def _poll_output_queue(self) -> None:
        """Drain lines from background worker queue into the console."""
        self._drain_output_queue()
        self._output_poll_id = self.root.after(50, self._poll_output_queue)

    def _drain_output_queue(self) -> None:
        """Process queued worker output without scheduling another poll."""
        try:
            while True:
                line = self._output_queue.get_nowait()
                if line is None:
                    # Sentinel received: process finished
                    if self._active_farm_scope is not None and not self._active_account_tasks_only:
                        self._sync_farming_report(self._finish_dashboard_run())
                    self._release_instance_lock()
                    self._set_running_state(False)
                    self.refresh_signed_in_accounts()
                    self.check_emulator_connection()
                else:
                    if GMAIL_PROGRESS_UPDATED in line:
                        self.refresh_signed_in_accounts()
                        continue
                    self.log(line)
                    # Live tracking of dispatched resource armies
                    match = re.search(
                        r"Army\s+(\d+)/5\s+dispatched\s+to\s+(Food|Wood|Stone|Gold)\s+Lv(\d+)",
                        line,
                        re.IGNORECASE,
                    )
                    if match:
                        target = SearchTarget(Resource(match.group(2).capitalize()), int(match.group(3)))
                        self._session_targets.append(target)
                        self._dashboard_targets.append(target)
                        self.resource_dashboard.set_run_targets(FarmingPeriod.RUN, self._dashboard_targets)
        except queue.Empty:
            pass

    def toggle_pause(self) -> None:
        """Pause the running automation, or resume it when already paused."""

        if not self._is_running:
            return

        if self._is_paused:
            clear_paused(self._state_path("pause.flag"))
            self._is_paused = False
            self.log_info("Resuming automation.")
            self.lbl_run_state.config(
                text="● Running...", fg=ModernColors.ACCENT_GREEN
            )
            self.btn_pause.config(text="Pause")
            set_button_icon(self.btn_pause, "pause", ModernColors.ACCENT_PURPLE, ModernColors.TEXT_MUTED)
        else:
            set_paused(self._state_path("pause.flag"))
            self._is_paused = True
            self.log_warning("Pausing automation — the game will be left untouched.")
            self.lbl_run_state.config(
                text="● Paused", fg=ModernColors.ACCENT_AMBER
            )
            self.btn_pause.config(text="Resume")
            set_button_icon(self.btn_pause, "play", ModernColors.ACCENT_PURPLE, ModernColors.TEXT_MUTED)

    def stop_automation(self) -> None:
        """Stop the running automation process and show the resources farmed."""

        proc = self._current_process
        if not self._is_running and proc is None:
            return

        self.log_warning("Stopping automation requested by user (force stop)...")
        self.lbl_run_state.config(text="● Stopping...", fg=ModernColors.ACCENT_AMBER)

        # A paused run is blocked in its wait loop; make sure the pause flag
        # is cleared so nothing is left half-paused for the next run.
        if self._is_paused:
            clear_paused(self._state_path("pause.flag"))
            self._is_paused = False

        self._terminate_process(proc)
        if proc is not None and proc.poll() is None:
            return
        if self._worker_thread is not None:
            self._worker_thread.join(timeout=2)
        self._drain_output_queue()

        self.log_info("Automation stopped.")
        self._set_running_state(False)

        if self._active_farm_scope is not None and not self._active_account_tasks_only:
            if self._dashboard_run_id is not None:
                self._finish_dashboard_run()
            self._display_farmed_resources_summary(stopped_early=True)

    def _terminate_process(self, proc: subprocess.Popen[str] | None) -> None:
        """Terminate the worker process and wait until it is really gone.

        ``taskkill /T`` handles helper processes, but it can silently fail
        (for example while the process is still starting up), so the exit
        is confirmed and a direct kill is used as a fallback. This is what
        made STOP occasionally need several presses.
        """

        if proc is None:
            return

        if proc.poll() is not None:
            return

        if sys.platform == "win32":
            try:
                run_hidden(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True,
                    check=False,
                    timeout=20,
                )
            except Exception as exc:
                self.log_warning(f"taskkill could not run ({exc}); killing directly")
        else:
            try:
                proc.terminate()
            except Exception as exc:
                self.log_warning(f"terminate failed ({exc}); killing directly")

        # Confirm the process really exited before reporting "stopped".
        try:
            proc.wait(timeout=5)
            return
        except subprocess.TimeoutExpired:
            pass
        except Exception:
            pass

        try:
            proc.kill()
        except Exception:
            pass

        try:
            proc.wait(timeout=5)
        except Exception:
            self.log_error("The automation process could not be terminated.")

    def _read_saved_farming_summary(self) -> SessionSummary | None:
        if self.session_summary_path is None:
            return None
        try:
            return SessionSummary.load(self.session_summary_path)
        except (OSError, ValueError) as exc:
            self.log_warning(f"Could not read the saved farming report: {exc}")
            return None

    def _finish_dashboard_run(self) -> SessionSummary | None:
        run_id = self._dashboard_run_id
        if run_id is not None and self.session_summary_path is not None:
            try:
                close_interrupted_run(self.session_summary_path, run_id)
            except (OSError, ValueError) as exc:
                self.log_warning(f"Could not close the dashboard run report: {exc}")
        saved = self._read_saved_farming_summary()
        if saved is not None and (run_id is None or saved.run_id == run_id):
            targets = saved.dispatched_this_run if run_id is not None else saved.dashboard_last_targets
            if len(targets) >= len(self._dashboard_targets):
                self._dashboard_targets = targets
            self.resource_dashboard.set_run_targets(FarmingPeriod.LAST_RUN, self._dashboard_targets)
        elif self._dashboard_targets:
            self.resource_dashboard.set_run_targets(FarmingPeriod.LAST_RUN, self._dashboard_targets)
        self._dashboard_run_id = None
        self._dashboard_targets = []
        self.resource_dashboard.set_run_targets(FarmingPeriod.RUN, [])
        return saved

    def _sync_farming_report(self, saved: SessionSummary | None) -> None:
        if saved is not None:
            current_targets = saved.current_run_targets
            if saved.status == "complete" or len(current_targets) >= len(self._session_targets):
                self._session_targets = current_targets

    def _display_farmed_resources_summary(self, *, stopped_early: bool = True) -> None:
        """Show the saved report after a forced stop."""
        saved = self._read_saved_farming_summary()
        self._sync_farming_report(saved)
        if self._session_targets:
            self._log_farmed_resources_summary(self._session_targets, stopped_early=stopped_early)
        else:
            self.log_info("Force stop completed. No resource nodes were gathered before stopping.")
        if saved is not None:
            for line in character_failure_lines(saved.current_run_failures):
                self.log(line)

    def _log_farmed_resources_summary(self, targets: list[SearchTarget], *, stopped_early: bool) -> None:
        totals = calculate_farmed_resources(targets)
        grand_total = sum(totals.values())
        army_counts = {
            r: sum(1 for t in targets if t.resource == r)
            for r in Resource
        }

        resource_labels = {
            Resource.FOOD: "Food (Ngô)",
            Resource.WOOD: "Wood (Gỗ)",
            Resource.STONE: "Stone (Đá)",
            Resource.GOLD: "Gold (Vàng)",
        }

        title = (
            "TOTAL RESOURCES FARMED BEFORE FORCE STOP"
            if stopped_early
            else "TOTAL RESOURCES FARMED THIS RUN"
        )

        self.log_raw("\n")
        self.log_raw("=" * 66 + "\n", tag="warning")
        self.log_raw(f"  {title}\n", tag="warning")
        self.log_raw("=" * 66 + "\n", tag="warning")
        for resource in (Resource.FOOD, Resource.WOOD, Resource.STONE, Resource.GOLD):
            amount = totals[resource]
            armies = army_counts[resource]
            formatted = format_resource_amount(amount)
            self.log_raw(
                f"  • {resource_labels[resource]:<14}: {formatted:<18} "
                f"across {armies} arm{'y' if armies == 1 else 'ies'}\n",
                tag="normal",
            )
        self.log_raw("-" * 66 + "\n", tag="warning")
        self.log_raw(
            f"  GRAND TOTAL    : {format_resource_amount(grand_total)} "
            f"gathered across {len(targets)} armies\n",
            tag="success",
        )
        if stopped_early:
            self.log_raw(
                f"  Status         : Force stopped by user after {len(targets)} armies\n",
                tag="warning",
            )
        self.log_raw("=" * 66 + "\n\n", tag="warning")

    def _set_running_state(self, is_running: bool) -> None:
        """Toggle UI controls based on active running state."""
        self._is_running = is_running
        self.instance_selector.config(state="disabled" if is_running or self._bound_instance else "readonly")
        if is_running:
            self.btn_start.config(state=tk.DISABLED)
            self.btn_farm_current_gmail.config(state=tk.DISABLED)
            self.btn_farm_current_rok.config(state=tk.DISABLED)
            self.btn_reset_gmail_progress.config(state=tk.DISABLED)
            self.btn_add_gmail_account.config(state=tk.DISABLED)
            self.entry_gmail_account.config(state=tk.DISABLED)
            self.btn_stop.config(state=tk.NORMAL)
            self.btn_pause.config(state=tk.NORMAL)
            self.lbl_run_state.config(
                text="● Running...", fg=ModernColors.ACCENT_GREEN
            )
            self.console_line_count.config(text="(Active)", fg=ModernColors.ACCENT_GREEN)
        else:
            self.btn_start.config(state=tk.NORMAL)
            self.btn_farm_current_gmail.config(state=tk.NORMAL)
            self.btn_farm_current_rok.config(state=tk.NORMAL)
            self.btn_reset_gmail_progress.config(state=tk.NORMAL)
            self.btn_add_gmail_account.config(state=tk.NORMAL)
            self.entry_gmail_account.config(state=tk.NORMAL)
            self.btn_stop.config(state=tk.DISABLED)
            self.btn_pause.config(state=tk.DISABLED)
            # Reset the pause button so the next run starts unpaused.
            self._is_paused = False
            self.btn_pause.config(text="Pause")
            set_button_icon(self.btn_pause, "pause", ModernColors.ACCENT_PURPLE, ModernColors.TEXT_MUTED)
            self.lbl_run_state.config(text="● Idle", fg=ModernColors.TEXT_MUTED)
            self.console_line_count.config(text="(Ready)", fg=ModernColors.TEXT_MUTED)
        self.refresh_signed_in_accounts()

    def on_close(self) -> None:
        """Handle application close event."""
        if self._is_running and self._current_process is not None:
            if not messagebox.askyesno(
                "Exit ROKauto",
                "Automation is currently active. Do you want to stop it and exit?",
                parent=self.root,
            ):
                return
            self.stop_automation()
        self._cancel_connection_retry()
        if self._initial_refresh_id is not None:
            self.root.after_cancel(self._initial_refresh_id)
        self.root.after_cancel(self._output_poll_id)
        self._release_instance_lock()
        self.root.destroy()


def launch_gui(hide_console: bool = True) -> int:
    """Entry point to launch the graphical user interface."""
    if hide_console:
        hide_console_window()
    # The toolkit has to know about the display scaling before the first
    # window is created, otherwise Windows stretches the whole interface.
    scale = enable_dpi_awareness()
    root = tk.Tk()
    app = ROKAutomationApp(root, display_scale=scale)
    root.mainloop()
    return 0

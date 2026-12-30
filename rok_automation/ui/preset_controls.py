"""Shared settings preset controls for the desktop controllers."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from tkinter import messagebox, simpledialog, ttk

from rok_automation.ui.branding import brand_window
from rok_automation.ui.farming_presets import FarmingPreset, FarmingPresetStore, PresetOccurrence, TimedSchedule
from rok_automation.ui.preset_schedule import PresetScheduleDialog
from rok_automation.ui.rounded import round_corners
from rok_automation.ui.theme import BODY_FONT, ModernColors, workspace_combobox


def _style_preset_popdowns(widget: tk.Misc, scope: str) -> None:
    widget.option_add(f"*{scope}*Listbox.font", BODY_FONT)
    widget.option_add(f"*{scope}*Listbox.background", ModernColors.BG_CARD_LIGHT)
    widget.option_add(f"*{scope}*Listbox.foreground", ModernColors.TEXT_PRIMARY)
    widget.option_add(f"*{scope}*Listbox.selectBackground", ModernColors.BG_FOCUS)
    widget.option_add(f"*{scope}*Listbox.selectForeground", ModernColors.TEXT_PRIMARY)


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


class PresetLoadingControls(ttk.Frame):
    def __init__(self, parent: ttk.Frame, store: FarmingPresetStore) -> None:
        super().__init__(parent, name="preset_loading", style="Card.TFrame")
        _style_preset_popdowns(self, "preset_loading")
        self._store = store
        self._startup_enabled = tk.BooleanVar(self)
        self._timed_enabled = tk.BooleanVar(self)
        self._editor: PresetScheduleDialog | None = None
        self.startup_toggle = ttk.Checkbutton(
            self, text="Load a preset on startup", variable=self._startup_enabled,
            command=lambda: self._save(self._store.set_startup, enabled=self._startup_enabled.get()),
            style="Settings.TCheckbutton",
        )
        self.startup_toggle.pack(anchor="w")
        self.startup_selector = self._preset_picker("Startup preset", self._store.set_startup)

        tk.Frame(self, bg=ModernColors.BG_BORDER, height=1).pack(fill=tk.X, pady=12)
        self.timed_toggle = ttk.Checkbutton(
            self, text="Load a preset during a time window", variable=self._timed_enabled,
            command=self._toggle_timed,
            style="Settings.TCheckbutton",
        )
        self.timed_toggle.pack(anchor="w")
        self.edit_schedule_button = ttk.Button(
            self, text="Edit time window", command=self._open_schedule, style="Workspace.TButton",
        )
        self.edit_schedule_button.pack(anchor="w", padx=(22, 0), pady=(5, 0))
        self._read_error = ttk.Label(
            self, text="Could not read the preset loading settings.", style="Settings.Description.TLabel",
            foreground=ModernColors.ACCENT_RED,
        )
        self.refresh()

    def _preset_picker(self, text: str, save: Callable[..., None]) -> ttk.Combobox:
        row = ttk.Frame(self, style="Card.TFrame")
        row.pack(fill=tk.X, padx=(22, 0), pady=(5, 0))
        label = ttk.Label(row, text=text, style="Settings.Description.TLabel")
        label.pack(side=tk.LEFT, padx=(0, 8))
        selector = ttk.Combobox(
            row, name="farming_preset", style="Preset.Dark.TCombobox",
            font=BODY_FONT, width=18, postcommand=self.refresh,
        )
        selector.pack(side=tk.LEFT, fill=tk.X, expand=True)
        selector.bind("<<ComboboxSelected>>", lambda _event: self._save(save, name=selector.get()))
        return selector

    def _toggle_timed(self) -> None:
        enabled = self._timed_enabled.get()
        if enabled:
            try:
                loading, presets = self._store.read_loading()
            except (OSError, ValueError) as exc:
                messagebox.showerror("Preset Loading", str(exc), parent=self.winfo_toplevel())
                self.refresh()
                return
            if loading.timed.schedule.default_name is None:
                self.refresh()
                self._show_schedule(loading.timed.schedule, sorted(presets, key=str.casefold), enable=True)
                return
        self._save(self._store.set_timed, enabled=enabled)

    def _open_schedule(self) -> None:
        try:
            loading, presets = self._store.read_loading()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Preset Loading", str(exc), parent=self.winfo_toplevel())
            return
        self._show_schedule(loading.timed.schedule, sorted(presets, key=str.casefold))

    def _show_schedule(self, schedule: TimedSchedule, names: list[str], *, enable: bool = False) -> None:
        if self._editor is not None and self._editor.winfo_exists():
            self._editor.enable_on_save = self._editor.enable_on_save or enable
            self._editor.deiconify()
            self._editor.lift()
            self._editor.focus_set()
            return
        self._editor = PresetScheduleDialog(
            self, self._store, schedule, names, enable_on_save=enable, on_save=self.refresh,
        )

    def refresh(self) -> None:
        try:
            loading, presets = self._store.read_loading()
        except (OSError, ValueError):
            for widget in (self.startup_toggle, self.startup_selector, self.timed_toggle, self.edit_schedule_button):
                widget.configure(state=tk.DISABLED)
            self._read_error.pack(anchor="w", pady=(5, 0))
            return
        self._read_error.pack_forget()
        startup, timed = loading.startup, loading.timed
        self._startup_enabled.set(startup.enabled)
        self._timed_enabled.set(timed.enabled)
        self.startup_toggle.configure(state=tk.NORMAL if presets or startup.enabled else tk.DISABLED)
        self.timed_toggle.configure(state=tk.NORMAL if presets or timed.enabled else tk.DISABLED)
        names = sorted(presets, key=str.casefold)
        self._update_picker(self.startup_selector, names, startup.name)
        self.edit_schedule_button.configure(state=tk.NORMAL)

    @staticmethod
    def _update_picker(widget: ttk.Combobox, names: list[str], name: str | None) -> None:
        widget.configure(values=names, state="readonly" if names else tk.DISABLED)
        if name in names:
            widget.set(name)
        else:
            widget.set("" if names else "No saved presets")

    def _save(self, save: Callable[..., None], **changes: str | bool) -> None:
        try:
            save(**changes)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Preset Loading", str(exc), parent=self.winfo_toplevel())
        self.refresh()


@dataclass(frozen=True)
class _TimedLoad:
    occurrence: PresetOccurrence
    previous_name: str | None
    previous_options: FarmingPreset
    loaded_options: FarmingPreset


class FarmingPresetControls(ttk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        store: FarmingPresetStore,
        options: Mapping[str, tk.Variable],
        *,
        scroll_target: tk.Canvas,
        warn: Callable[[str], None],
        on_apply: Callable[[set[str], bool], None] | None = None,
        compact: bool = False,
    ) -> None:
        super().__init__(parent, style="Card.TFrame")
        self._owner = self.winfo_toplevel()
        self.store = store
        self._option_vars = {
            name: variable for name, variable in options.items()
            if name in store.boolean_options or name in store.choices
        }
        self._warn = warn
        self._on_apply = on_apply
        self._timed_load: _TimedLoad | None = None
        self.selected_name = ""

        self.columnconfigure(1, weight=1)
        ttk.Label(self, text="Settings Preset", style="CardTitle.TLabel").grid(row=0, column=0, padx=(0, 10))
        # Tk creates the dropdown list separately from the combobox field.
        _style_preset_popdowns(self, "farming_preset")
        self.selector = workspace_combobox(
            self, scroll_target=scroll_target, name="farming_preset", state="readonly", style="Preset.Dark.TCombobox",
            font=BODY_FONT, width=1 if compact else 22, postcommand=self._refresh_choices,
        )
        self.selector.grid(row=0, column=1, sticky="nsew")
        self.selector.bind("<<ComboboxSelected>>", self._select)

        actions = (
            ("Save as New", lambda: self._save(as_new=True)),
            ("Overwrite", self._save),
            ("Rename", self._rename),
        )
        button_options = {"width": 0} if compact else {}
        buttons = [
            ttk.Button(self, text=label, style="Preset.TButton", command=command, **button_options)
            for label, command in actions
        ]
        self.save_new_button, self.overwrite_button, self.rename_button = buttons
        for column, button in enumerate(buttons, start=2):
            button.grid(row=0, column=column, padx=(6, 0))
            round_corners(button, self.winfo_pixels("4p"))
        tk.Frame(self, height=1, bg=ModernColors.BG_BORDER).grid(
            row=1, column=0, columnspan=5, sticky="ew", pady=7,
        )
        self.clear_selection()
        self._refresh_choices()

    def capture(self) -> FarmingPreset:
        return {name: variable.get() for name, variable in self._option_vars.items()}

    def load_automatically(self, *, startup: bool = False, now: datetime | None = None) -> None:
        try:
            loading, presets = self.store.read_loading()
        except (OSError, ValueError) as exc:
            self._warn(f"Could not load automatic preset. {exc}")
            return
        timed = loading.timed
        occurrence = timed.schedule.occurrence_at(now or datetime.now()) if timed.enabled else None
        self._load_occurrence(occurrence, presets)
        if occurrence is None and startup and loading.startup.enabled:
            name = loading.startup.name
            if name is not None and name in presets:
                self._load_saved(name, presets)

    def load_for_timer(self) -> str:
        loading, presets = self.store.read_loading()
        occurrence = loading.timed.schedule.occurrence_at(datetime.now())
        if occurrence is None or occurrence.name not in presets:
            raise ValueError("Set a preset for the current time or choose a default in Settings → Preset Loading.")
        if loading.timed.enabled:
            self._load_occurrence(occurrence, presets, reload=True)
        else:
            self._load_occurrence(None, presets)
            self._load_saved(occurrence.name, presets)
        return occurrence.name

    def _load_occurrence(
        self, occurrence: PresetOccurrence | None, presets: dict[str, FarmingPreset], *, reload: bool = False,
    ) -> None:
        previous = self._timed_load
        if previous is not None:
            if previous.occurrence == occurrence:
                if reload:
                    name = previous.occurrence.name
                    self._timed_load = replace(previous, loaded_options=presets[name])
                    self._load_saved(name, presets)
                return
            self._timed_load = None
            if previous.previous_name is not None:
                current = self.capture()
                restored = {
                    key: previous.previous_options[key] if value == previous.loaded_options[key] else value
                    for key, value in current.items()
                }
                self._apply(restored, live=False)
                self._show_selected(previous.previous_name if previous.previous_name in presets else "")

        if occurrence is not None:
            name = occurrence.name
            self._timed_load = _TimedLoad(occurrence, self.selected_name, self.capture(), presets[name])
            self._load_saved(name, presets)

    def _load_saved(self, name: str, presets: dict[str, FarmingPreset]) -> None:
        self.selector.configure(values=sorted(presets, key=str.casefold))
        self._apply(presets[name], live=False)
        self._show_selected(name)

    def clear_selection(self) -> None:
        self._timed_load = None
        self._show_selected("")

    def _show_selected(self, name: str) -> None:
        self.selected_name = name
        self.selector.set(name)
        state = tk.NORMAL if name else tk.DISABLED
        self.overwrite_button.configure(state=state)
        self.rename_button.configure(state=state)

    def _refresh_choices(self) -> None:
        try:
            presets = self.store.read()
        except (OSError, ValueError) as exc:
            self._warn(f"Could not read settings presets. {exc}")
            return
        self.selector.configure(values=sorted(presets, key=str.casefold))
        if self.selected_name and self.selected_name not in presets:
            self._show_selected("")

    def _apply(self, preset: FarmingPreset, *, live: bool = True) -> None:
        changed = {name for name, value in preset.items() if self._option_vars[name].get() != value}
        for name, value in preset.items():
            self._option_vars[name].set(value)
        if self._on_apply is not None:
            self._on_apply(changed, live)

    def _select(self, _event: object = None) -> None:
        name = self.selector.get()
        try:
            preset = self.store.read().get(name)
            if preset is None:
                raise ValueError(f'The preset "{name}" is no longer available.')
        except (OSError, ValueError) as exc:
            self.selector.set(self.selected_name)
            messagebox.showerror("Settings Preset", str(exc), parent=self._owner)
            return
        self._apply(preset)
        self._show_selected(name)
        if self._timed_load is not None:
            self._timed_load = replace(self._timed_load, previous_name=None)

    def _save(self, *, as_new: bool = False) -> None:
        name = self.selected_name
        if as_new:
            name = _PresetNameDialog(self._owner, "Save as New", "Save").result
            if name is None:
                return
        elif not name:
            return

        try:
            preset = self.capture()
            if as_new:
                name = self.store.create(name, preset)
            else:
                self.store.overwrite(name, preset)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Settings Preset", str(exc), parent=self._owner)
            return
        self._show_selected(name)
        if as_new and self._timed_load is not None:
            self._timed_load = replace(self._timed_load, previous_name=None)
        self._refresh_choices()

    def _rename(self) -> None:
        name = self.selected_name
        if not name:
            return
        new_name = _PresetNameDialog(self._owner, "Rename Preset", "Rename", initial_name=name).result
        if new_name is None:
            return
        try:
            new_name = self.store.rename(name, new_name)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Settings Preset", str(exc), parent=self._owner)
            return
        self._show_selected(new_name)
        self._refresh_choices()

"""Shared settings preset controls for the desktop controllers."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import messagebox, simpledialog, ttk

from rok_automation.ui.branding import brand_window
from rok_automation.ui.farming_presets import FarmingPreset, FarmingPresetStore, PresetController
from rok_automation.ui.theme import BODY_FONT, ModernColors, workspace_combobox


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


class StartupPresetControls(ttk.Frame):
    def __init__(self, parent: ttk.Frame, store: FarmingPresetStore, controller: PresetController) -> None:
        super().__init__(parent, style="Card.TFrame")
        self._store = store
        self._controller = controller
        self._enabled = tk.BooleanVar(self)
        self.toggle = ttk.Checkbutton(
            self, text="Load a preset on startup", variable=self._enabled,
            command=lambda: self._save(enabled=self._enabled.get()), style="Settings.TCheckbutton",
        )
        self.toggle.pack(anchor="w")
        row = ttk.Frame(self, style="Card.TFrame")
        row.pack(fill=tk.X, padx=(22, 0), pady=(5, 0))
        ttk.Label(row, text="Startup preset", style="Settings.Description.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        self.selector = ttk.Combobox(
            row, name="farming_preset", state="readonly", style="Preset.Dark.TCombobox",
            font=BODY_FONT, width=18, postcommand=self.refresh,
        )
        self.selector.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.selector.bind("<<ComboboxSelected>>", lambda _event: self._save(name=self.selector.get()))
        self._read_error = ttk.Label(
            self, text="Could not read the startup preset settings.", style="Settings.Description.TLabel",
            foreground=ModernColors.ACCENT_RED,
        )
        self.refresh()

    def refresh(self) -> None:
        try:
            preference, presets = self._store.read_startup(self._controller)
        except (OSError, ValueError):
            self.toggle.configure(state=tk.DISABLED)
            self.selector.configure(state=tk.DISABLED)
            self._read_error.pack(anchor="w", pady=(5, 0))
            return
        self._read_error.pack_forget()
        self._enabled.set(preference.enabled)
        self.toggle.configure(state=tk.NORMAL if presets or preference.enabled else tk.DISABLED)
        self.selector.configure(values=sorted(presets, key=str.casefold), state="readonly" if presets else tk.DISABLED)
        if presets:
            self.selector.set(preference.name if preference.name in presets else "")
        else:
            self.selector.set("No saved presets")

    def _save(self, *, enabled: bool | None = None, name: str | None = None) -> None:
        try:
            self._store.set_startup(self._controller, enabled=enabled, name=name)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Startup Preset", str(exc), parent=self.winfo_toplevel())
        self.refresh()


class FarmingPresetControls(ttk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        store: FarmingPresetStore,
        options: Mapping[str, tk.Variable],
        *,
        scroll_target: tk.Canvas,
        warn: Callable[[str], None],
        on_apply: Callable[[set[str]], None] | None = None,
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
        self.selected_name = ""

        self.columnconfigure(1, weight=1)
        ttk.Label(self, text="Settings Preset", style="CardTitle.TLabel").grid(row=0, column=0, padx=(0, 10))
        # Tk creates the dropdown list separately from the combobox field.
        self.option_add("*farming_preset*Listbox.font", BODY_FONT)
        self.option_add("*farming_preset*Listbox.background", ModernColors.BG_CARD_LIGHT)
        self.option_add("*farming_preset*Listbox.foreground", ModernColors.TEXT_PRIMARY)
        self.option_add("*farming_preset*Listbox.selectBackground", ModernColors.BG_FOCUS)
        self.option_add("*farming_preset*Listbox.selectForeground", ModernColors.TEXT_PRIMARY)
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
            ttk.Button(self, text=label, style="Workspace.TButton", command=command, **button_options)
            for label, command in actions
        ]
        self.save_new_button, self.overwrite_button, self.rename_button = buttons
        for column, button in enumerate(buttons, start=2):
            button.grid(row=0, column=column, padx=(6, 0))
        tk.Frame(self, height=1, bg=ModernColors.BG_BORDER).grid(
            row=1, column=0, columnspan=5, sticky="ew", pady=7,
        )
        self.clear_selection()
        self._refresh_choices()

    def capture(self) -> FarmingPreset:
        return {name: variable.get() for name, variable in self._option_vars.items()}

    def load_on_startup(self, controller: PresetController) -> None:
        try:
            preference, presets = self.store.read_startup(controller)
        except (OSError, ValueError) as exc:
            self._warn(f"Could not load startup preset. {exc}")
            return
        name = preference.name
        if preference.enabled and name is not None and name in presets:
            self.selector.configure(values=sorted(presets, key=str.casefold))
            self._apply(presets[name])
            self._show_selected(name)

    def clear_selection(self) -> None:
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
            self.clear_selection()

    def _apply(self, preset: FarmingPreset) -> None:
        changed = {name for name, value in preset.items() if self._option_vars[name].get() != value}
        for name, value in preset.items():
            self._option_vars[name].set(value)
        if self._on_apply is not None:
            self._on_apply(changed)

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

"""Test the standalone countdown with real Tk controls and mocked emulator I/O."""

import os
import tempfile
import tkinter as tk
import unittest
from datetime import datetime
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from rok_automation.game.emulators import EmulatorInstance
from rok_automation.settings import SETTINGS_PATH_ENV
from rok_automation.ui.app import ROKAutomationApp
from rok_automation.ui.farming_presets import PresetWindow, TimedSchedule
from rok_automation.ui.help_topics import HELP_TOPICS


class TestFarmingTimer(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Tkinter display not available")
        self.root.withdraw()
        self.state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {SETTINGS_PATH_ENV: str(self.state / "settings.json")}))
        self.enterContext(patch("rok_automation.ui.app.hide_console_window"))
        self.enterContext(patch.object(ROKAutomationApp, "_refresh_at_startup"))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.state))
        self.clock = self.enterContext(patch("rok_automation.ui.farming_timer.monotonic_ns", return_value=0))
        self.local_time = self.enterContext(patch("rok_automation.ui.preset_controls.datetime"))
        self.local_time.now.return_value = datetime(2026, 12, 28, 8, 59, 58)
        self.app = self._new_app(self.root)
        self.addCleanup(self._close_app)
        self.instance = EmulatorInstance(0, "Farm")
        self.app._bind_instance(self.instance)
        self.timer = self.app.farming_timer

    def _new_app(self, window, **options):
        return ROKAutomationApp(
            window, session_summary_path=self.state / "summary.json",
            daily_reward_flag_path=self.state / "daily_reward.flag",
            gmail_state_path=self.state / "gmail_rotation.json",
            signed_in_accounts_path=self.state / "accounts.json", **options,
        )

    def _close_app(self):
        if self.app is not None:
            self.app.on_close()

    def _open_editor(self):
        self.timer.set_button.invoke()
        panel = self.timer._editor.winfo_children()[0]
        fields = [widget for widget in panel.winfo_children() if isinstance(widget, ttk.Spinbox)]
        action = next(widget for widget in panel.winfo_children() if isinstance(widget, ttk.Button))
        return fields, action

    def _arm(self, seconds):
        fields, action = self._open_editor()
        fields[2].set(str(seconds))
        action.invoke()
        self.assertIsNone(self.timer._editor)

    def _tick_after(self, seconds):
        self.clock.return_value += seconds * 1_000_000_000
        self.timer.after_cancel(self.timer._tick_id)
        self.timer._tick(self.timer._generation)

    def _save_schedule(self, *, enabled=False):
        controls = self.app.preset_controls
        store = controls.store
        options = {
            **controls.capture(), "opt_farm": True, "opt_override_resource": True,
            "opt_switch_gmail": False, "opt_switch_rok": False,
        }
        for name, resource in (("Default", "Gold"), ("Morning", "Wood"), ("Day", "Stone"), ("Night", "Food")):
            store.create(name, {**options, "opt_override_resource_choice": resource})
        store.save_schedule(
            TimedSchedule("Default", (
                PresetWindow("Morning", 480, 540), PresetWindow("Day", 540, 660),
                PresetWindow("Night", 1380, 90, (0,)),
            )), expected=TimedSchedule(), enable=enabled,
        )
        return store

    def test_timer_display_stops_and_restarts_from_full_duration(self):
        self.assertEqual(self.timer.readout.cget("text"), "00:00:00")
        self.assertTrue(self.timer.toggle_button.instate(["disabled"]))
        fields, action = self._open_editor()
        for field, value in zip(fields, ("1", "02", "03")):
            field.set(value)
        action.invoke()
        self.assertEqual(self.timer.readout.cget("text"), "01:02:03")
        self.assertEqual(self.timer.toggle_button.cget("text"), "Stop")
        self._tick_after(4)
        self.assertEqual(self.timer.readout.cget("text"), "01:01:59")
        self.timer.toggle_button.invoke()
        self.assertEqual(self.timer.readout.cget("text"), "01:02:03")
        self.assertEqual(self.timer.toggle_button.cget("text"), "Start")
        self.timer.toggle_button.invoke()
        self.assertEqual(self.timer.toggle_button.cget("text"), "Stop")
        self._tick_after(1)
        self.assertEqual(self.timer.readout.cget("text"), "01:02:02")

    def test_master_bound_controller_omits_timer(self):
        window = tk.Toplevel(self.root)
        window.withdraw()
        bound = self._new_app(window, bound_instance=self.instance)
        try:
            self.assertIsNone(bound.farming_timer)
        finally:
            bound.on_close()

    def test_editor_validates_replaces_and_clears_timer(self):
        self._arm(30)
        fields, action = self._open_editor()
        self.assertEqual(action.cget("text"), "Clear timer")
        original_deadline = self.timer._deadline
        for value in ("", "60", "00", "abc"):
            with self.subTest(value=value):
                fields[2].set(value)
                self.assertEqual(action.cget("text"), "Start timer")
                action.invoke()
                self.assertIsNotNone(self.timer._editor)
                self.assertEqual(self.timer._deadline, original_deadline)
        fields[2].set("45")
        action.invoke()
        self.assertEqual(self.timer.readout.cget("text"), "00:00:45")
        fields, action = self._open_editor()
        self.assertEqual(fields[2].get(), "45")
        action.invoke()
        self.assertIsNone(self.timer._deadline)
        self.assertEqual(self.timer.readout.cget("text"), "00:00:00")
        self.assertTrue(self.timer.toggle_button.instate(["disabled"]))

    def test_dialog_fits_minimum_size_and_restores_keyboard_focus(self):
        width, height = self.root.minsize()
        self.root.geometry(f"{width}x{height}")
        self.root.deiconify()
        self.root.update()
        self.root.focus_force()
        fields, action = self._open_editor()
        dialog = self.timer._editor
        self.root.update()
        self.assertEqual(dialog.focus_get(), fields[0])
        for previous, following in zip(fields, (*fields[1:], action)):
            self.assertEqual(previous.tk_focusNext(), following)
        self.assertLessEqual(self.timer.winfo_reqwidth(), self.timer.master.winfo_width())
        self.assertGreaterEqual(dialog.winfo_width(), dialog.winfo_reqwidth())
        fields[2].set("30")
        fields[0].event_generate("<Escape>")
        self.root.update()
        self.assertIsNone(self.timer._editor)
        self.assertEqual(self.root.focus_get(), self.timer.set_button)
        self.assertTrue(self.timer.toggle_button.instate(["disabled"]))

    def test_manual_action_cancels_before_launch_checks(self):
        for button in (self.app.btn_start, self.app.btn_farm_current_gmail, self.app.btn_farm_current_rok):
            with self.subTest(button=button.cget("text")):
                self.timer.clear()
                self._arm(30)
                obsolete = self.timer._generation

                def require_instance():
                    self.assertIsNone(self.timer._deadline)
                    return False

                with patch.object(self.app, "_require_instance", side_effect=require_instance) as check:
                    button.invoke()
                    check.assert_called_once()
                self.timer.toggle_button.invoke()
                with patch.object(self.app, "start_automation") as start:
                    self.timer._tick(obsolete)
                    start.assert_not_called()
                self.assertIsNotNone(self.timer._deadline)

    def test_instance_change_and_close_discard_pending_timer(self):
        self._arm(30)
        obsolete = self.timer._generation
        self.app._bind_instance(EmulatorInstance(1, "Other farm"))
        self.assertEqual(self.timer.readout.cget("text"), "00:00:00")
        self._arm(30)
        with patch.object(self.app, "start_automation") as start:
            self.timer._tick(obsolete)
            self.app.on_close()
            self.app = None
            start.assert_not_called()
        self.assertIsNone(self.timer._tick_id)

    def test_expiry_uses_latest_preset_at_boundary_even_with_timed_loading_off(self):
        store = self._save_schedule()
        self._arm(2)
        store.overwrite("Day", {**store.read()["Day"], "opt_override_resource_choice": "Food"})
        self.app.opt_override_resource_choice.set("Wood")
        self.local_time.now.return_value = datetime(2026, 12, 28, 9, 0)
        with patch.object(self.app, "_start_worker") as launch:
            self._tick_after(2)
            launch.assert_called_once()
        command = launch.call_args.args[0]
        self.assertEqual(command[command.index("--resource-override") + 1], "food")
        self.assertEqual(self.app.preset_controls.selected_name, "Day")
        self.assertIsNone(self.timer._deadline)

    def test_overnight_and_default_reapply_saved_options_after_manual_edits(self):
        self._save_schedule(enabled=True)
        controls = self.app.preset_controls
        for local_time, name, resource in (
            (datetime(2026, 12, 29, 1, 29), "Night", "Food"),
            (datetime(2026, 12, 29, 1, 30), "Default", "Gold"),
        ):
            with self.subTest(name=name):
                self.local_time.now.return_value = local_time
                controls.load_automatically()
                self.app.opt_override_resource_choice.set("Stone")
                controls.load_automatically()
                self.assertEqual(self.app.opt_override_resource_choice.get(), "Stone")
                self.assertEqual(controls.load_for_timer(), name)
                self.assertEqual(self.app.opt_override_resource_choice.get(), resource)

    def test_busy_locked_and_failed_worker_expires_once(self):
        self._save_schedule()
        for problem, message in (
            ("busy", "already running"), ("locked", "already controlled"), ("spawn", "Failed to start"),
        ):
            with self.subTest(problem=problem):
                self.timer.clear()
                self._arm(1)
                generation = self.timer._generation
                self.app._is_running = problem == "busy"
                with patch.object(self.app, "_spawn_process", side_effect=OSError("worker unavailable")) as spawn:
                    if problem == "locked":
                        other = self._new_app(tk.Toplevel(self.root), bound_instance=self.instance)
                        self.assertTrue(other._acquire_instance_lock())
                        try:
                            self._tick_after(1)
                        finally:
                            other.on_close()
                    else:
                        self._tick_after(1)
                    self.app._is_running = False
                    self.timer._tick(generation)
                    self.assertEqual(spawn.call_count, int(problem == "spawn"))
                self.assertIsNone(self.timer._deadline)
                self.assertIn(message, self.app.txt_console.get("1.0", tk.END))

    def test_unavailable_schedule_prevents_launch(self):
        for corrupt in (False, True):
            with self.subTest(corrupt=corrupt):
                self.timer.clear()
                self._arm(1)
                if corrupt:
                    (self.state / "settings.json").write_text("{", encoding="utf-8")
                with patch.object(self.app, "_start_worker") as launch:
                    self._tick_after(1)
                    launch.assert_not_called()
                self.assertIn("Auto Farm Timer could not start", self.app.txt_console.get("1.0", tk.END))

    def test_help_shows_timer_and_preset_instructions(self):
        self.app.open_help()
        notebook = next(widget for widget in self.app._help_window.winfo_children() if isinstance(widget, ttk.Notebook))
        run_controls = next(notebook.nametowidget(tab) for tab in notebook.tabs() if notebook.tab(tab, "text") == "Run Controls")
        guide = next(widget for widget in run_controls.winfo_children() if isinstance(widget, tk.Text))
        self.assertIn("Set timer", guide.get("1.0", tk.END))
        self.assertIn("Preset Loading", guide.get("1.0", tk.END))

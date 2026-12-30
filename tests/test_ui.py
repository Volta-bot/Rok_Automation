"""Unit tests for the ROKauto Graphical User Interface."""

import json
import os
from contextvars import Context
from io import StringIO
import queue
import subprocess
import tempfile
import time
import tkinter as tk
import unittest
from concurrent.futures import Future, wait
from datetime import UTC, datetime
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from rok_automation.game.flags import (
    EVENT_PUMPKIN_FLAG_FILENAME,
    VIP_SHOP_FLAG_FILENAME,
    auto_heal_enabled,
    restart_rok_enabled,
)
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.error_screenshots import (
    ERROR_PNG_FLAG_FILENAME, RUN_FOLDER_ENV, RUN_STARTED_AT_ENV,
    error_png_enabled, report_failure, save_logs_enabled, set_error_png_enabled,
)
from rok_automation.game.pause import clear_paused, set_paused
from rok_automation.game.display import display_scale
from rok_automation.logic.resource_selector import Resource
from rok_automation.runtime import CUDA_OCR_ENV, DIRECTML_OCR_ENV
from rok_automation.settings import SETTINGS_PATH_ENV, settings_path
from rok_automation.ui.app import ModernColors, ROKAutomationApp, create_farming_options
from rok_automation.ui.farming_presets import PresetWindow, TimedSchedule
from rok_automation.ui.preset_controls import PresetLoadingControls, _PresetNameDialog
from rok_automation.automation.gmail_switcher import GMAIL_PROGRESS_UPDATED
from rok_automation.automation.farming_history import FarmingPeriod, GatheringDispatch, record_dispatch


def _close_test_app(app: ROKAutomationApp) -> None:
    app._current_process = None
    app.root.update_idletasks()
    app.on_close()


class TestLiveGmailProgress(unittest.TestCase):
    def test_account_rows_show_current_position_direction_and_completed_count(self):
        from rok_automation.automation.gmail_switcher import GmailAccountRegistry, GmailIdentity, GmailRotation

        with tempfile.TemporaryDirectory() as folder:
            app = ROKAutomationApp.__new__(ROKAutomationApp)
            app._instance_index = 0
            app._is_running = True
            app._active_farm_scope = "all"
            app.signed_in_accounts_rows = MagicMock()
            app.signed_in_accounts_rows.winfo_children.return_value = []
            app.signed_in_accounts = GmailAccountRegistry(Path(folder) / 'accounts.json')
            app.signed_in_accounts.add_manual('sduy@gmail.com')
            app.gmail_state_path = Path(folder) / 'progress.json'
            identity = GmailIdentity(email='sduy@gmail.com')
            rotation = GmailRotation.load(app.gmail_state_path)
            for index, direction, count, current, expected in [
                (0, 1, 1, 0, 'position 1↓ - farmed 1/12'),
                (11, -1, 1, 10, 'position 11↑ - farmed 1/12'),
                (10, -1, 2, 10, 'position 11↑ - farmed 2/12'),
            ]:
                rotation.set_character_progress(identity, index, 12, direction)
                rotation.get_character_progress(identity).update(farmed_count=count, current_index=current)
                rotation.save()
                with patch('rok_automation.ui.app.tk.Frame'), patch('rok_automation.ui.app.tk.Button'), \
                     patch('rok_automation.ui.app.tk.Label') as label:
                    app.refresh_signed_in_accounts()
                texts = [call.kwargs.get('text', '') for call in label.call_args_list]
                self.assertIn(f'1. sduy@gmail.com - {expected}', texts)
                GmailRotation.reset_progress(app.gmail_state_path)
                with patch('rok_automation.ui.app.tk.Frame'), patch('rok_automation.ui.app.tk.Button'), \
                     patch('rok_automation.ui.app.tk.Label') as label:
                    app.refresh_signed_in_accounts()
                texts = [call.kwargs.get('text', '') for call in label.call_args_list]
                reset_expected = expected.replace(f'farmed {count}/12', 'farmed 0/12').replace('↑', '').replace('↓', '')
                self.assertIn(f'1. sduy@gmail.com - {reset_expected}', texts)

    def test_progress_notification_refreshes_before_process_exit(self):
        app = ROKAutomationApp.__new__(ROKAutomationApp)
        app.root = MagicMock()
        app._output_queue = queue.Queue()
        app._instance_discovery = None
        app._connection_probe = None
        app.refresh_signed_in_accounts = MagicMock()
        app.log = MagicMock()
        app._output_queue.put(f"[12:00:00] {GMAIL_PROGRESS_UPDATED}")

        app._poll_output_queue()

        app.refresh_signed_in_accounts.assert_called_once_with()
        app.log.assert_not_called()


class TestForgePreference(unittest.TestCase):
    def test_selection_persists_even_when_forging_is_disabled(self):
        from rok_automation.ui.app import _load_forge_preference

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "forge_preference.txt"
            app = ROKAutomationApp.__new__(ROKAutomationApp)
            app.opt_forge_material = MagicMock()
            app.opt_forge_material.get.return_value = "Iron"
            app.opt_auto_forge = MagicMock()
            app.opt_auto_forge.get.return_value = False
            app._instance_index = 0
            with patch("rok_automation.ui.app.FORGE_PREFERENCE_PATH", path):
                app._on_forge_material_changed()
                self.assertEqual(_load_forge_preference(), "Iron")
                path.write_text("invalid", encoding="utf-8")
                self.assertEqual(_load_forge_preference(), "Leather")


class TestCudaOcrPreference(unittest.TestCase):
    def test_worker_uses_cuda_python_and_environment_only_when_selected(self):
        app = ROKAutomationApp.__new__(ROKAutomationApp)
        app.root = tk.Tcl()
        app.opt_cuda_ocr = tk.BooleanVar(app.root, False)
        app.session_summary_path = None
        app._state_path = lambda name: Path(name)
        command = ["python.exe", "-u", "-m", "rok_automation", "--check-stockpiles"]
        with patch("rok_automation.ui.app.subprocess.Popen") as popen, \
             patch("rok_automation.ui.app.worker_command", return_value=["cuda-python.exe"]) as worker, \
             patch("rok_automation.ui.app.preference_enabled", return_value=False), \
             patch("rok_automation.ui.app.cuda_ocr_enabled", side_effect=[False, True]):
            app._spawn_process(command)
            self.assertEqual(popen.call_args.args[0], command)
            self.assertEqual(popen.call_args.kwargs["env"][CUDA_OCR_ENV], "0")
            worker.assert_not_called()

            app._spawn_process(command)
            self.assertEqual(popen.call_args.args[0], ["cuda-python.exe", *command[1:]])
            self.assertEqual(popen.call_args.kwargs["env"][CUDA_OCR_ENV], "1")
            worker.assert_called_once_with(cuda_ocr=True)

    def test_worker_passes_directml_packages_only_to_its_subprocess(self):
        app = ROKAutomationApp.__new__(ROKAutomationApp)
        app.session_summary_path = None
        app._state_path = Path
        packages = Path("directml-ort").resolve()
        command = ["python.exe", "-u", "-m", "rok_automation", "--check-stockpiles"]
        with patch.dict("os.environ", {"PYTHONPATH": "existing"}), \
             patch("rok_automation.ui.app.subprocess.Popen") as popen, \
             patch("rok_automation.ui.app.preference_enabled", return_value=True), \
             patch("rok_automation.ui.app.directml_package_dir", return_value=packages):
            app._spawn_process(command)

        self.assertEqual(popen.call_args.args[0], command)
        env = popen.call_args.kwargs["env"]
        self.assertEqual(env[DIRECTML_OCR_ENV], "1")
        self.assertEqual(env[CUDA_OCR_ENV], "0")
        self.assertEqual(env["PYTHONPATH"].split(os.pathsep), [str(packages), "existing"])

    def test_native_output_cannot_hide_the_backend_message(self):
        app = ROKAutomationApp.__new__(ROKAutomationApp)
        app._output_queue = queue.Queue()
        process = MagicMock(stdout=StringIO("\x00[Info] Using NVIDIA CUDA for OCR.\n"), returncode=0)
        app._run_subprocess_worker(process)
        self.assertEqual(app._output_queue.get_nowait(), "[Info] Using NVIDIA CUDA for OCR.")


class TestConnectionRetry(unittest.TestCase):
    def setUp(self):
        self.app = ROKAutomationApp.__new__(ROKAutomationApp)
        self.app.root = MagicMock()
        self.app.root.after.return_value = "retry-1"
        self.app.emulator_status_badge = MagicMock()
        self.app._instance_index = 1
        self.app._connection_retry_id = None
        self.app._instance_discovery = None
        self.app._connection_probe = None
        self.app.selected_emulator = MagicMock(return_value="mumu")

    def test_retries_once_every_five_seconds_until_connected(self):
        from rok_automation.game.emulators import EmulatorInstance

        family = MagicMock()
        family.key = "mumu"
        family.discover.return_value = []
        with patch("rok_automation.ui.app.get_family", return_value=family), \
             patch("rok_automation.game.adb.find_adb_executable", return_value="adb"), \
             patch("rok_automation.game.adb._run_global"), \
             patch("rok_automation.game.adb.find_adb_device", return_value="127.0.0.1:16416"):
            self.app.check_emulator_connection()
            failed_probe = self.app._connection_probe[-1]
            self.app.check_emulator_connection()
            self.assertIs(self.app._connection_probe[-1], failed_probe)
            self.app.root.after.assert_not_called()
            wait([failed_probe], timeout=2)
            self.app._poll_emulator_checks()
            self.app.root.after.assert_called_once_with(5000, self.app._retry_emulator_connection)
            family.discover.return_value = [EmulatorInstance(1, "farm2", running=True, details={"adb_port": "16416"})]
            self.app._retry_emulator_connection()
            wait([self.app._connection_probe[-1]], timeout=2)
            self.app._poll_emulator_checks()
            self.assertIsNone(self.app._connection_retry_id)
            self.assertIn("Connected", self.app.emulator_status_badge.config.call_args.kwargs["text"])
            self.app.root.after.assert_called_once()

    def test_no_selection_cancels_pending_retry(self):
        self.app._connection_retry_id = "retry-1"
        self.app._instance_index = None
        self.app.check_emulator_connection()
        self.app.root.after_cancel.assert_called_once_with("retry-1")
        self.assertIsNone(self.app._connection_retry_id)

    def test_pending_probe_does_not_block_ui_and_a_changed_selection_ignores_old_result(self):
        first, second = Future(), Future()
        with patch("rok_automation.ui.app._query_emulator", side_effect=[first, second]):
            self.app.check_emulator_connection()
            self.app._poll_emulator_checks()
            self.app._instance_index = 2
            self.app.check_emulator_connection()

        first.set_result(("127.0.0.1:16416", "adb"))
        self.app._poll_emulator_checks()
        self.assertIn("Checking", self.app.emulator_status_badge.config.call_args.kwargs["text"])
        second.set_result(("127.0.0.1:16448", "adb"))
        self.app._poll_emulator_checks()
        self.assertIn("16448", self.app.emulator_status_badge.config.call_args.kwargs["text"])


class TestROKAutomationApp(unittest.TestCase):
    """Test suite for the ROKAutomationApp UI."""

    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except tk.TclError:
            raise unittest.SkipTest("Tkinter display not available in this environment")

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "root") and cls.root:
            cls.root.destroy()

    def setUp(self) -> None:
        self.root = tk.Toplevel(self.root)
        self.root.withdraw()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        state = Path(directory.name)
        self.state = state
        self.enterContext(patch.dict(os.environ, {SETTINGS_PATH_ENV: str(state / "settings.json")}))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=state))
        self.flag_path = state / "daily_reward.flag"
        self.app = ROKAutomationApp(
            self.root,
            session_summary_path=None,
            display_scale=display_scale(),
            daily_reward_flag_path=self.flag_path,
            gmail_state_path=state / "gmail_rotation.json",
            signed_in_accounts_path=state / "signed_in_gmail_accounts.json",
        )
        self.addCleanup(_close_test_app, self.app)

    def tearDown(self) -> None:
        self.app._release_instance_lock()
        if self.app._is_running:
            self.app._set_running_state(False)

    def test_initial_state_defaults(self) -> None:
        """Verify default option toggles and idle status."""
        self.assertTrue(self.app.opt_farm.get())
        self.assertTrue(self.app.opt_switch_gmail.get())
        self.assertFalse(self.app.opt_override_resource.get())
        self.assertEqual(self.app.opt_override_resource_choice.get(), "Gold")

        # Optional routines should default to False.
        self.assertFalse(self.app.opt_daily_reward.get())
        self.assertFalse(self.app.opt_alliance.get())

        self.assertFalse(self.app._is_running)
        self.assertEqual(self.app.workspace.select(), str(self.app.options_view))
        self.assertEqual(str(self.app.btn_start.cget("state")), tk.NORMAL)
        self.assertEqual(str(self.app.btn_stop.cget("state")), tk.DISABLED)

    def test_single_controller_starts_larger_with_more_readable_live_log_text(self) -> None:
        self.root.deiconify()
        self.app.workspace.select(self.app.live_log_view)
        self.root.update_idletasks()
        scale = self.app.display_scale
        self.assertEqual(self.root.winfo_width(), min(round(1280 * scale), self.root.winfo_screenwidth() * 9 // 10))
        self.assertEqual(self.root.winfo_height(), min(round(900 * scale), self.root.winfo_screenheight() * 9 // 10))
        self.assertTrue(self.app.txt_console.winfo_viewable())
        console_font = tkfont.Font(root=self.root, font=self.app.txt_console.cget("font"))
        self.assertEqual(console_font.cget("size"), 14)

    def test_preset_round_trip_captures_only_farming_options(self) -> None:
        app = self.app
        app.opt_override_resource.set(False)
        app.opt_override_resource_choice.set("Wood")
        app.opt_auto_forge.set(False)
        app.opt_forge_material.set("Bone")

        snapshot = app.preset_controls.capture()
        self.assertEqual(snapshot.keys(), app.farming_options.keys() - {"opt_error_png", "opt_cuda_ocr"})
        app.preset_controls.store.create("Daily", snapshot)

        app.opt_error_png.set(True)
        app.opt_cuda_ocr.set(True)
        app.opt_override_resource_choice.set("Gold")
        app.opt_forge_material.set("Iron")
        app.preset_controls._apply(app.preset_controls.store.read()["Daily"])

        self.assertEqual(app.preset_controls.capture(), snapshot)
        self.assertEqual(app.opt_override_resource_choice.get(), "Wood")
        self.assertEqual(app.opt_forge_material.get(), "Bone")
        self.assertTrue(app.opt_error_png.get())
        self.assertTrue(app.opt_cuda_ocr.get())

    def test_preset_controls_save_switch_overwrite_and_rename(self) -> None:
        app = self.app
        selector = app.preset_controls.selector
        self.assertEqual(str(selector.cget("state")), "readonly")
        self.assertEqual(selector.get(), "")
        self.assertTrue(app.preset_controls.overwrite_button.instate(["disabled"]))
        self.assertTrue(app.preset_controls.rename_button.instate(["disabled"]))

        with patch("rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result="City")):
            app.preset_controls.save_new_button.invoke()
        app.opt_daily_reward.set(True)
        app.opt_forge_material.set("Bone")
        with patch("rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result="Daily")):
            app.preset_controls.save_new_button.invoke()
        self.assertEqual(selector.get(), "Daily")
        self.assertEqual(tuple(selector.cget("values")), ("City", "Daily"))

        selector.current(0)
        selector.event_generate("<<ComboboxSelected>>")
        self.assertFalse(app.opt_daily_reward.get())
        self.assertFalse(app.preset_controls.overwrite_button.instate(["disabled"]))
        app.opt_override_resource_choice.set("Stone")
        app.preset_controls.overwrite_button.invoke()

        app.opt_override_resource_choice.set("Wood")
        with patch("rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result="City Chores")):
            app.preset_controls.rename_button.invoke()
        self.assertEqual(selector.get(), "City Chores")
        self.assertEqual(app.opt_override_resource_choice.get(), "Wood")
        self.assertEqual(tuple(selector.cget("values")), ("City Chores", "Daily"))

        selector.current(1)
        selector.event_generate("<<ComboboxSelected>>")
        self.assertTrue(app.opt_daily_reward.get())
        self.assertEqual(app.opt_forge_material.get(), "Bone")
        selector.current(0)
        selector.event_generate("<<ComboboxSelected>>")
        self.assertEqual(app.opt_override_resource_choice.get(), "Stone")

    def test_preset_selector_refreshes_shared_names_without_applying_them(self) -> None:
        app = self.app
        preset = app.preset_controls.capture()
        preset["opt_daily_reward"] = True
        app.preset_controls.store.create("Daily", preset)
        self.assertFalse(app.opt_daily_reward.get())

        selector = app.preset_controls.selector
        self.root.tk.call(selector.cget("postcommand"))
        self.assertEqual(tuple(selector.cget("values")), ("Daily",))
        self.assertEqual(selector.get(), "")
        self.assertFalse(app.opt_daily_reward.get())

    def test_scrolling_over_preset_field_moves_options_without_switching_presets(self) -> None:
        app = self.app
        controls = app.preset_controls
        options = controls.capture()
        controls.store.create("First", options)
        controls.store.create("Second", {**options, "opt_daily_reward": True})
        controls._refresh_choices()
        controls.selector.current(0)
        controls.selector.event_generate("<<ComboboxSelected>>")
        width, height = self.root.minsize()
        # Exercise wheel forwarding even when the options fit at the normal minimum size.
        height = height * 3 // 4
        self.root.minsize(width, height)
        self.root.geometry(f"{width}x{height}")
        self.root.deiconify()
        self.root.update_idletasks()
        canvas, = app.options_view.grid_slaves(row=1, column=0)
        top, bottom = canvas.yview()
        self.assertLess(bottom, 1.0)
        header_y = controls.winfo_y()

        with patch.object(canvas, "configure", wraps=canvas.configure) as configure:
            controls.selector.event_generate("<MouseWheel>", delta=-30)
            self.root.update_idletasks()
            self.assertGreater(canvas.yview()[0], top)
            controls.selector.event_generate("<MouseWheel>", delta=-120)
            self.root.update_idletasks()
            configure.assert_not_called()

        self.assertEqual(controls.selector.get(), "First")
        self.assertFalse(app.opt_daily_reward.get())
        self.assertEqual(controls.winfo_y(), header_y)

    def test_duplicate_preset_name_preserves_form_and_selection(self) -> None:
        app = self.app
        with patch("rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result="Daily")):
            app.preset_controls.save_new_button.invoke()
        app.opt_daily_reward.set(True)
        with patch("rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result=" daily ")), patch(
            "rok_automation.ui.preset_controls.messagebox.showerror",
        ) as error:
            app.preset_controls.save_new_button.invoke()
        error.assert_called_once()
        self.assertEqual(app.preset_controls.selector.get(), "Daily")
        self.assertTrue(app.opt_daily_reward.get())
        self.assertFalse(app.preset_controls.store.read()["Daily"]["opt_daily_reward"])

    def test_preset_name_dialog_uses_workspace_theme_and_preserves_cancel(self) -> None:
        app = self.app

        def save(dialog, _window):
            self.assertEqual(dialog.title(), "Save as New")
            self.assertIs(dialog.grab_current(), dialog)
            self.assertEqual(dialog.cget("bg"), ModernColors.BG_CARD)
            self.assertEqual(dialog.entry.cget("style"), "Dark.TEntry")
            self.assertEqual(ttk.Style(dialog).lookup("Dark.TEntry", "fieldbackground"), ModernColors.BG_DARK)
            actions = next(child for child in dialog.winfo_children() if isinstance(child, ttk.Frame))
            save_button = next(button for button in actions.winfo_children() if button.cget("text") == "Save")
            self.assertEqual(save_button.cget("style"), "Workspace.TButton")
            dialog.entry.insert(0, "Daily")
            save_button.invoke()

        def cancel_rename(dialog, _window):
            self.assertEqual(dialog.title(), "Rename Preset")
            self.assertEqual(dialog.entry.get(), "Daily")
            self.assertTrue(dialog.entry.selection_present())
            dialog.entry.delete(0, tk.END)
            dialog.entry.insert(0, "Unsaved")
            dialog.cancel()

        with patch.object(_PresetNameDialog, "wait_window", autospec=True, side_effect=save) as wait:
            app.preset_controls._save(as_new=True)
        wait.assert_called_once()
        self.assertEqual(app.preset_controls.selector.get(), "Daily")

        with patch.object(_PresetNameDialog, "wait_window", autospec=True, side_effect=cancel_rename) as wait:
            app.preset_controls._rename()
        wait.assert_called_once()
        self.assertEqual(tuple(app.preset_controls.store.read()), ("Daily",))

    def test_selected_preset_reaches_next_start_after_binding_an_instance(self) -> None:
        app = self.app
        preset = app.preset_controls.capture()
        preset.update({
            "opt_override_resource": True,
            "opt_override_resource_choice": "Wood",
            "opt_switch_gmail": False,
            "opt_switch_rok": False,
            "opt_vip_shop": True,
            "opt_event_pumpkin": True,
        })
        app.preset_controls.store.create("Farming", preset)
        app.preset_controls._refresh_choices()
        app.preset_controls.selector.current(0)
        with patch.object(app, "_start_worker") as start:
            app.preset_controls.selector.event_generate("<<ComboboxSelected>>")
            start.assert_not_called()
            app._bind_instance(EmulatorInstance(1, "Farm 1"))
            app.btn_start.invoke()

        command = start.call_args.args[0]
        self.assertIn("--farm", command)
        self.assertEqual(command[command.index("--resource-override") + 1], "wood")
        self.assertIn("--no-switch-gmail", command)
        self.assertIn("--current-rok-only", command)
        self.assertTrue(app._state_path(VIP_SHOP_FLAG_FILENAME).is_file())
        self.assertTrue(app._state_path(EVENT_PUMPKIN_FLAG_FILENAME).is_file())

    def test_selecting_preset_updates_live_options_only_for_selected_instance(self) -> None:
        app = self.app
        app._bind_instance(EmulatorInstance(1, "Farm 1"))
        app._set_running_state(True)
        preset = app.preset_controls.capture()
        preset.update({
            "opt_farm": False,
            "opt_switch_gmail": False,
            "opt_switch_rok": False,
            "opt_alliance_resource": False,
            "opt_daily_reward": True,
            "opt_collect_city_resources": True,
            "opt_event_pumpkin": True,
            "opt_auto_forge": True,
            "opt_forge_material": "Bone",
            "opt_vip_shop": True,
            "opt_alliance": True,
        })
        app.preset_controls.store.create("Chores", preset)
        app.preset_controls._refresh_choices()
        app.preset_controls.selector.current(0)

        preference = self.flag_path.parent / "forge_preference.txt"
        preference.write_text("Leather", encoding="utf-8")
        with patch("rok_automation.ui.app.FORGE_PREFERENCE_PATH", preference), patch.object(
            app, "refresh_signed_in_accounts", wraps=app.refresh_signed_in_accounts,
        ) as refresh:
            app.preset_controls.selector.event_generate("<<ComboboxSelected>>")
        refresh.assert_called_once_with()
        self.assertTrue(app._is_running)
        self.assertEqual(app.preset_controls.capture(), preset)
        self.assertEqual(app._state_path("forge_material.txt").read_text(encoding="utf-8"), "bone")
        self.assertEqual(preference.read_text(encoding="utf-8"), "Leather")
        for flag in (
            "daily_reward.flag", "city_resources.flag", "alliance_help.flag",
            EVENT_PUMPKIN_FLAG_FILENAME, VIP_SHOP_FLAG_FILENAME,
        ):
            with self.subTest(flag=flag):
                self.assertTrue(app._state_path(flag).is_file())
                self.assertFalse((self.flag_path.parent / flag).exists())

    def _settings_window(self):
        button = self.app.settings_button
        button.invoke()
        window = next(widget for widget in self.root.winfo_children()
                      if isinstance(widget, tk.Toplevel) and widget.title() == "ROKauto Settings")
        self.addCleanup(lambda: window.destroy() if window.winfo_exists() else None)
        return window

    def _settings_tab(self, label):
        window = self._settings_window()
        tabs = next(widget for widget in window.winfo_children() if isinstance(widget, ttk.Notebook))
        return window.nametowidget(next(tab for tab in tabs.tabs() if tabs.tab(tab, "text") == label))

    def _settings_control(self, tab, label):
        return next(widget for widget in self._settings_tab(tab).winfo_children()
                    if isinstance(widget, (ttk.Button, ttk.Checkbutton)) and widget.cget("text") == label)

    def test_single_startup_preset_is_opt_in_and_applies_on_reopen(self):
        app = self.app
        store = app.preset_controls.store
        preset = {**app.preset_controls.capture(), "opt_daily_reward": True, "opt_event_pumpkin": True}
        store.create("Rewards", preset)
        store.save_schedule(TimedSchedule("Rewards"), expected=TimedSchedule(), enable=True)
        settings = next(widget for widget in self._settings_tab("Preset Loading").winfo_children()
                        if isinstance(widget, PresetLoadingControls))
        self.assertFalse(settings.startup_toggle.instate(["selected"]))
        self.assertTrue(settings.timed_toggle.instate(["selected"]))
        settings.startup_selector.current(0)
        settings.startup_selector.event_generate("<<ComboboxSelected>>")
        settings.startup_toggle.invoke()
        self.assertTrue(settings.startup_toggle.instate(["selected", "!disabled"]))
        self.assertTrue(settings.timed_toggle.instate(["!selected", "!disabled"]))
        self.assertTrue(settings.startup_selector.instate(["readonly", "!disabled"]))
        settings.edit_schedule_button.invoke()
        editor = settings._editor
        self.assertEqual(editor.title(), "Edit time window")
        self.assertEqual(editor.default_selector.get(), "Rewards")
        editor.add_button.invoke()
        editor.start_hour.current(6)
        editor.start_minute.current(15)
        editor.end_hour.current(7)
        editor.end_minute.current(0)
        editor.apply_button.invoke()
        editor.save_button.invoke()
        self.assertEqual(store.read_loading()[0].timed.schedule.windows, (PresetWindow("Rewards", 375, 420),))
        self.assertTrue(settings.startup_toggle.instate(["selected"]))
        self.assertEqual(app.preset_controls.selected_name, "")
        self.assertFalse(app.opt_daily_reward.get())

        def reopen():
            window = tk.Toplevel(self.root)
            window.withdraw()
            with patch.dict(os.environ, {SETTINGS_PATH_ENV: str(store.path)}):
                controller = ROKAutomationApp(
                    window, session_summary_path=None, signed_in_accounts_path=app._base_accounts_path,
                    gmail_state_path=app.gmail_state_path, daily_reward_flag_path=self.flag_path,
                )
            self.addCleanup(_close_test_app, controller)
            return controller

        reopened = reopen()
        self.assertEqual(reopened.preset_controls.capture(), preset)
        self.assertEqual(reopened.preset_controls.selector.get(), "Rewards")
        self.assertFalse(reopened._is_running)
        reopened._bind_instance(EmulatorInstance(0, "Farm 0"))
        self.assertTrue(reopened.opt_event_pumpkin.get())

        settings.timed_toggle.invoke()
        self.assertTrue(settings.startup_toggle.instate(["!selected", "!disabled"]))
        self.assertTrue(settings.timed_toggle.instate(["selected", "!disabled"]))
        self.assertEqual(settings.startup_selector.get(), "Rewards")
        self.assertEqual(store.read_loading()[0].timed.schedule.default_name, "Rewards")
        active = store.read_loading()[0]
        self.assertFalse(active.startup.enabled)
        self.assertTrue(active.timed.enabled)

        settings.timed_toggle.invoke()
        self.assertTrue(settings.startup_toggle.instate(["!selected", "!disabled"]))
        self.assertTrue(settings.timed_toggle.instate(["!selected", "!disabled"]))
        disabled = reopen()
        self.assertEqual(disabled.preset_controls.selector.get(), "")
        self.assertFalse(disabled.opt_daily_reward.get())

    def test_timed_preset_loads_for_a_farm_in_its_window_and_restores_options_afterward(self):
        app = self.app
        app._bind_instance(EmulatorInstance(0, "Farm 0"))
        presets = app.preset_controls
        presets.store.create("Morning", {
            **presets.capture(), "opt_override_resource": True,
            "opt_override_resource_choice": "Wood", "opt_forge_material": "Bone",
        })
        presets.store.path.write_text(json.dumps({
            "version": 2,
            "presets": presets.store.read(),
            "loading": {
                "startup": {"enabled": False, "name": None},
                "timed": {"enabled": True, "name": "Morning", "start": 360, "end": 420},
            },
        }), encoding="utf-8")
        with patch("rok_automation.ui.preset_controls.datetime") as clock, patch.object(app, "_start_worker") as start:
            clock.now.return_value = datetime(2026, 12, 24, 6, 45)
            app.btn_farm_current_rok.invoke()
            self.assertIn("--resource-override", start.call_args.args[0])
            self.assertEqual(presets.selector.get(), "Morning")

            app.opt_forge_material.set("Iron")
            app.btn_farm_current_rok.invoke()
            self.assertEqual(app.opt_forge_material.get(), "Iron")
            presets.store.rename("Morning", "Early Farm")
            presets._refresh_choices()
            clock.now.return_value = datetime(2026, 12, 24, 7, 0)
            app.btn_farm_current_rok.invoke()
            self.assertNotIn("--resource-override", start.call_args.args[0])
        self.assertEqual(presets.selector.get(), "")
        self.assertEqual(app.opt_forge_material.get(), "Iron")

    def test_schedule_editor_sorts_edits_and_preserves_the_default_row(self):
        store = self.app.preset_controls.store
        settings = next(widget for widget in self._settings_tab("Preset Loading").winfo_children()
                        if isinstance(widget, PresetLoadingControls))
        settings.edit_schedule_button.invoke()
        empty = settings._editor
        self.assertTrue(empty.save_button.instate(["disabled"]))
        self.assertTrue(empty.add_button.instate(["disabled"]))
        self.assertIn("Save a farming preset", empty._error.get())
        empty.destroy()

        for name in ("Default", "Other"):
            store.create(name, self.app.preset_controls.capture())
        settings.refresh()
        settings.edit_schedule_button.invoke()
        editor = settings._editor
        self.assertEqual(editor.cget("background"), ModernColors.BG_CARD)
        editor.default_selector.current(0)

        def add_window(start_hour, end_hour):
            editor.add_button.invoke()
            editor.start_hour.current(start_hour)
            editor.start_minute.current(0)
            editor.end_hour.current(end_hour)
            editor.end_minute.current(0)
            editor.apply_button.invoke()

        self.assertTrue(editor.start_hour.instate(["readonly"]))
        self.assertTrue(editor.end_minute.instate(["readonly"]))
        self.assertEqual(tuple(editor.start_hour.cget("values")), tuple(f"{hour:02d}" for hour in range(24)))
        self.assertEqual(tuple(editor.end_minute.cget("values")), tuple(f"{minute:02d}" for minute in range(60)))
        add_window(22, 1)
        add_window(6, 7)
        self.assertEqual([row.start for row in editor._windows], [360, 1320])
        self.assertIn("22:00", editor._row_buttons[2].cget("text"))
        editor._row_buttons[2].invoke()
        self.assertEqual(editor.start_hour.get(), "22")
        self.assertEqual(editor.end_hour.get(), "01")
        editor.start_hour.current(4)
        editor.end_hour.current(5)
        editor._preset.set("Other")
        editor.apply_button.invoke()
        self.assertEqual(editor._windows[0], PresetWindow("Other", 240, 300))
        editor._row_buttons[1].invoke()
        editor._row_buttons[1].invoke()
        editor.default_selector.current(1)
        editor.save_button.invoke()
        self.assertEqual(store.read_loading()[0].timed.schedule, TimedSchedule("Other"))
        self.assertEqual(set(store.read()), {"Default", "Other"})

    def test_first_time_timed_setup_is_saved_only_when_the_draft_is_valid(self):
        store = self.app.preset_controls.store
        store.create("Farm", self.app.preset_controls.capture())
        store.set_startup(enabled=True, name="Farm")
        settings = next(widget for widget in self._settings_tab("Preset Loading").winfo_children()
                        if isinstance(widget, PresetLoadingControls))
        settings.timed_toggle.invoke()
        cancelled = settings._editor
        self.assertTrue(cancelled.enable_on_save)
        cancelled.default_selector.current(0)
        cancelled.destroy()
        self.assertTrue(settings.startup_toggle.instate(["selected"]))
        self.assertFalse(settings.timed_toggle.instate(["selected"]))
        self.assertEqual(store.read_loading()[0].timed.schedule, TimedSchedule())

        settings.timed_toggle.invoke()
        editor = settings._editor
        editor.save_button.invoke()
        self.assertIn("default preset", editor._error.get())
        editor.default_selector.current(0)
        for start, end in ((1320, 60), (30, 120)):
            editor.add_button.invoke()
            editor.start_hour.current(start // 60)
            editor.start_minute.current(start % 60)
            editor.end_hour.current(end // 60)
            editor.end_minute.current(end % 60)
            editor.apply_button.invoke()
        editor.save_button.invoke()
        self.assertIn("overlap", editor._error.get())
        self.assertTrue(store.read_loading()[0].startup.enabled)
        editor._row_buttons[1].invoke()
        editor._row_buttons[0].invoke()
        day_buttons = [
            widget for row in editor._form.winfo_children() for widget in row.winfo_children()
            if isinstance(widget, ttk.Checkbutton)
        ]
        self.assertEqual(
            [button.cget("text") for button in day_buttons], ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        )
        for button in day_buttons:
            button.invoke()
        editor.apply_button.invoke()
        self.assertIn("at least one day", editor._error.get())
        for day in (0, 2):
            day_buttons[day].invoke()
        editor.apply_button.invoke()
        with patch("rok_automation.storage.os.fsync", side_effect=OSError("write failed")):
            editor.save_button.invoke()
        self.assertIn("write failed", editor._error.get())
        self.assertEqual(len(editor._windows), 1)
        self.assertTrue(store.read_loading()[0].startup.enabled)
        editor.save_button.invoke()
        self.assertFalse(editor.winfo_exists())
        loading, _ = store.read_loading()
        self.assertFalse(loading.startup.enabled)
        self.assertTrue(loading.timed.enabled)
        self.assertEqual(loading.timed.schedule, TimedSchedule("Farm", (PresetWindow("Farm", 1320, 60, (0, 2)),)))
        self.assertTrue(settings.timed_toggle.instate(["selected"]))

    def test_timed_presets_switch_between_windows_and_default_on_starts(self):
        app = self.app
        app._bind_instance(EmulatorInstance(0, "Farm 0"))
        presets = app.preset_controls
        for name, material in (("Default", "Wood"), ("Morning", "Bone"), ("Evening", "Iron")):
            presets.store.create(name, {**presets.capture(), "opt_auto_forge": True, "opt_forge_material": material})
        presets.store.save_schedule(TimedSchedule("Default", (
            PresetWindow("Morning", 360, 420, (3, 5)), PresetWindow("Evening", 1140, 1200),
        )), expected=TimedSchedule(), enable=True)
        with patch("rok_automation.ui.preset_controls.datetime") as clock, patch.object(app, "_start_worker") as start:
            clock.now.return_value = datetime(2026, 12, 24, 6)
            app.btn_farm_current_rok.invoke()
            self.assertEqual(presets.selected_name, "Morning")
            self.assertEqual(app.opt_forge_material.get(), "Bone")

            app.opt_forge_material.set("Iron")
            clock.now.return_value = datetime(2026, 12, 24, 6, 59)
            app.btn_farm_current_rok.invoke()
            self.assertEqual(app.opt_forge_material.get(), "Iron")

            clock.now.return_value = datetime(2026, 12, 24, 7)
            app.btn_farm_current_rok.invoke()
            self.assertEqual(presets.selected_name, "Default")
            self.assertEqual(app.opt_forge_material.get(), "Wood")

            app.opt_forge_material.set("Bone")
            clock.now.return_value = datetime(2026, 12, 24, 12)
            app.btn_farm_current_rok.invoke()
            self.assertEqual(app.opt_forge_material.get(), "Bone")

            clock.now.return_value = datetime(2026, 12, 24, 19)
            with patch.object(app, "_is_running", True):
                app.btn_farm_current_rok.invoke()
            self.assertEqual(presets.selected_name, "Default")
            self.assertEqual(start.call_count, 4)
            app.btn_farm_current_rok.invoke()
            self.assertEqual(presets.selected_name, "Evening")
            self.assertEqual(app.opt_forge_material.get(), "Iron")

            clock.now.return_value = datetime(2026, 12, 25, 6)
            app.btn_farm_current_rok.invoke()
            self.assertEqual(presets.selected_name, "Default")
            clock.now.return_value = datetime(2026, 12, 26, 6)
            app.btn_farm_current_rok.invoke()
            self.assertEqual(presets.selected_name, "Morning")

    def test_settings_window_saves_and_clears_the_cuda_preference(self):
        button = self.app.settings_button
        self.assertEqual(button.cget("text"), "⚙ Settings")
        self.assertIs(button.master, self.app.btn_help.master)
        window = self._settings_window()
        self.assertIs(self._settings_window(), window)
        self.assertEqual(str(window.transient()), str(self.root))
        self.assertTrue(window.bind("<Escape>"))
        option = self._settings_control("Preferences", "Use NVIDIA CUDA for OCR")
        self.app.opt_cuda_ocr.set(False)
        option.invoke()
        self.assertTrue(self.app.opt_cuda_ocr.get())
        self.assertTrue(create_farming_options(self.root)["opt_cuda_ocr"].get())
        option.invoke()
        self.assertFalse(self.app.opt_cuda_ocr.get())
        self.assertFalse(create_farming_options(self.root)["opt_cuda_ocr"].get())

    def test_settings_only_selects_one_gpu_ocr_backend(self):
        directml = self._settings_control("Preferences", "Use DirectML for OCR")
        cuda = self._settings_control("Preferences", "Use NVIDIA CUDA for OCR")
        directml.invoke()
        self.assertIn("selected", directml.state())
        self.assertNotIn("selected", cuda.state())

        cuda.invoke()
        self.assertIn("selected", cuda.state())
        self.assertNotIn("selected", directml.state())

    def test_restart_preference_defaults_on_and_is_shared_with_the_worker(self):
        self.app._instance_index = 1
        self.assertTrue(restart_rok_enabled())
        option = self._settings_control("Preferences", "Restart game on unrecognized screens")
        self.assertIn("selected", option.state())
        option.invoke()
        self.assertFalse(restart_rok_enabled())
        with patch("rok_automation.ui.app.subprocess.Popen") as spawn:
            self.app._spawn_process(["worker.exe", "--farm"])
        self.assertEqual(spawn.call_args.kwargs["env"][SETTINGS_PATH_ENV], str(settings_path().resolve()))
        self._settings_window().destroy()
        option = self._settings_control("Preferences", "Restart game on unrecognized screens")
        self.assertNotIn("selected", option.state())
        option.invoke()
        self.assertTrue(restart_rok_enabled())

    def test_save_error_pngs_in_preferences_is_global_across_instances(self):
        self.app._bind_instance(EmulatorInstance(1, "Farm 1"))
        option = self._settings_control("Preferences", "Save Error PNGs")
        self.assertFalse(option.instate(["selected"]))
        option.invoke()
        self.assertTrue(self.app.opt_error_png.get())
        self.assertTrue(error_png_enabled())
        self.assertFalse((self.state / ERROR_PNG_FLAG_FILENAME).exists())
        self.assertFalse((self.state / "instances" / "1" / ERROR_PNG_FLAG_FILENAME).exists())
        self.app._bind_instance(EmulatorInstance(2, "Farm 2"))
        self.assertTrue(self.app.opt_error_png.get())
        option.invoke()
        self.assertFalse(error_png_enabled())

    def test_save_error_pngs_preference_survives_reopen(self):
        app = self.app
        app._bind_instance(EmulatorInstance(0, "Farm 0"))
        self._settings_control("Preferences", "Save Error PNGs").invoke()
        self.assertTrue(app.opt_error_png.get())
        self.assertTrue(error_png_enabled())

        window = tk.Toplevel(self.root)
        window.withdraw()
        with patch.dict(os.environ, {SETTINGS_PATH_ENV: str(app._preset_store.path)}):
            reopened = ROKAutomationApp(
                window, session_summary_path=None, signed_in_accounts_path=app._base_accounts_path,
                gmail_state_path=app.gmail_state_path, daily_reward_flag_path=self.flag_path,
            )
        self.addCleanup(_close_test_app, reopened)
        self.assertTrue(reopened.opt_error_png.get())
        reopened._bind_instance(EmulatorInstance(1, "Farm 1"))
        self.assertTrue(reopened.opt_error_png.get())

    def test_save_error_pngs_worker_receives_the_global_preference_path(self):
        self.app._bind_instance(EmulatorInstance(1, "Farm 1"))
        self.app.opt_cuda_ocr.set(False)
        self._settings_control("Preferences", "Save Error PNGs").invoke()
        with patch("rok_automation.ui.app.subprocess.Popen") as spawn:
            self.app._spawn_process(["worker.exe", "--farm"])
        env = spawn.call_args.kwargs["env"]
        self.assertEqual(env[SETTINGS_PATH_ENV], str(settings_path().resolve()))
        self.assertEqual(Path(env["ROK_STATE_DIR"]), (self.state / "instances" / "1").resolve())

    def test_farming_logs_and_error_pngs_share_the_farming_start_folder(self):
        from rok_automation.__main__ import main

        app = self.app
        app._bind_instance(EmulatorInstance(1, "Farm 1"))
        app.opt_cuda_ocr.set(False)
        option = self._settings_control("Preferences", "Save Logs")
        self.assertFalse(option.instate(["selected"]))
        option.invoke()
        self.assertTrue(save_logs_enabled())
        self.assertFalse(error_png_enabled())

        started_at = datetime(2026, 12, 12, 18, 19, 53)
        instance_dir = self.state / "error" / f"{app.selected_emulator()}-1"
        saved_pngs = []

        def run_worker(_args):
            saved_pngs.append(report_failure(None, "forge", instance=instance_dir.name, log=lambda _: None))
            return 0

        def spawn(cmd, *, env, **_kwargs):
            with patch.dict(os.environ, env, clear=True), \
                 patch("sys.argv", ["rok_automation", *cmd[cmd.index("--emulator"):]]), \
                 patch("rok_automation.__main__._run_worker", side_effect=run_worker):
                self.assertEqual(Context().run(main), 0)
            return MagicMock(stdout=StringIO("[City] Đã chữa lành\n"), returncode=0)

        with patch("rok_automation.game.error_screenshots.datetime") as clock, \
             patch("rok_automation.ui.app.subprocess.Popen", side_effect=spawn) as popen:
            for save_pngs, suffix in ((False, ""), (True, " (2)")):
                with self.subTest(save_pngs=save_pngs):
                    clock.now.return_value = started_at
                    set_error_png_enabled(save_pngs)
                    app.start_automation()
                    app._worker_thread.join(timeout=5)
                    self.assertFalse(app._worker_thread.is_alive())
                    self.assertIn("--farm", popen.call_args.args[0])
                    self.assertEqual(popen.call_args.kwargs["env"][RUN_STARTED_AT_ENV], started_at.isoformat())
                    if save_pngs:
                        app.stop_automation()
                    else:
                        app._drain_output_queue()
                    folder = instance_dir / f"2026-12-12_18-19-53{suffix}"
                    self.assertEqual(Path(popen.call_args.kwargs["env"][RUN_FOLDER_ENV]), folder)
                    log = (folder / "run.log").read_text(encoding="utf-8")
                    self.assertIn("[City] Đã chữa lành", log)
                    self.assertIn("Process completed successfully", log)
                    if save_pngs:
                        self.assertEqual(saved_pngs[-1].parent, folder)
                        self.assertIn("Automation stopped", log)
                    else:
                        self.assertIsNone(saved_pngs[-1])
                    self.assertIsNone(app._run_log)
            self.assertCountEqual(
                [folder.name for folder in instance_dir.iterdir()],
                ["2026-12-12_18-19-53", "2026-12-12_18-19-53 (2)"],
            )
        option.invoke()
        self.assertFalse(save_logs_enabled())
        self.assertTrue(error_png_enabled())

    def test_settings_lists_the_quick_tools_and_test_actions(self):
        cases = (
            ("Quick Tools & Diagnostics", (
                "Screenshot", "Detect Screen", "Check Stockpiles", "Skip RoK account", "Skip Gmail account",
            )),
            ("Test Actions", (
                "Daily Rewards", "Alliance Help", "City Resources", "Forge Material", "VIP Shop", "Farm Alliance Node",
                "Test Collect Event Pumpkin",
            )),
        )
        for label, expected in cases:
            panel = self._settings_tab(label)
            self.assertEqual(tuple(widget.cget("text") for widget in panel.winfo_children()), expected)
        self.assertFalse(hasattr(self.app, "opt_train_troops"))

    def test_resource_override_is_last_and_matches_the_other_core_checkboxes(self):
        card = self.app.btn_farm_current_rok.master.master
        rows = card.pack_slaves()
        previous = next(widget for widget in rows if isinstance(widget, tk.Checkbutton)
                        and widget.cget("text").startswith("Switch RoK Accounts"))
        checkbox = next(widget for row in rows for widget in row.winfo_children()
                        if isinstance(widget, tk.Checkbutton) and widget.cget("text") == "Override Resource")
        self.assertIs(rows[rows.index(previous) + 1], checkbox.master)
        for option in ("font", "background", "foreground", "selectcolor", "activebackground", "activeforeground"):
            self.assertEqual(checkbox.cget(option), previous.cget(option))
        dropdown = next(widget for widget in checkbox.master.pack_slaves() if isinstance(widget, ttk.Combobox))
        self.assertEqual(tuple(dropdown.cget("values")), ("Gold", "Stone", "Food", "Wood"))
        self.assertEqual(str(dropdown.cget("state")), "readonly")

    def test_instance_selection_scopes_accounts_and_blocks_duplicate_workers(self) -> None:
        from rok_automation.game.emulators import EmulatorInstance
        from rok_automation.automation.gmail_switcher import GmailAccountRegistry

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            self.app._base_accounts_path = base / "signed_in_gmail_accounts.json"
            self.app._base_gmail_state_path = base / "gmail_rotation.json"
            self.app._base_summary_path = base / "session_summary.json"
            self.app._base_daily_path = base / "daily_reward.flag"
            GmailAccountRegistry(self.app._base_accounts_path).add_manual("first@example.com")
            self.assertIsNone(self.app._instance_index)
            self.app._instances = {
                "farm1 (#0)": EmulatorInstance(0, "farm1"),
                "farm2 (#1)": EmulatorInstance(1, "farm2"),
            }
            with patch.object(self.app, "check_emulator_connection"):
                self.app.instance_choice.set("farm1 (#0)")
                self.app._select_instance()
                self.assertEqual(self.app.signed_in_accounts.load()[0].identity.email, "first@example.com")
                self.app.instance_choice.set("farm2 (#1)")
                self.app._select_instance()
                self.assertEqual(self.app.signed_in_accounts.load(), [])
                self.app.signed_in_accounts.add_manual("second@example.com")
                self.assertTrue(self.app._acquire_instance_lock())
                other = ROKAutomationApp.__new__(ROKAutomationApp)
                other._base_accounts_path = self.app._base_accounts_path
                other._instance_index = 1
                other._instance_lock = None
                other.log_warning = MagicMock()
                self.assertFalse(other._acquire_instance_lock())
                self.app._release_instance_lock()
                self.assertTrue(other._acquire_instance_lock())
                other._release_instance_lock()
                self.app.instance_choice.set("farm1 (#0)")
                self.app._select_instance()
                self.assertEqual(self.app.signed_in_accounts.load()[0].identity.email, "first@example.com")

    def test_default_window_fits_the_content(self) -> None:
        """The default window must be wide enough to show every control.

        The option cards sit side by side and need about 1160px, so a
        narrower window cuts off the right-hand card.
        """
        self.app.root.update_idletasks()
        geometry = self.app.root.geometry()
        width = int(geometry.split("x")[0])
        self.assertGreaterEqual(
            width,
            self.app.root.winfo_reqwidth(),
            f"default window is {width}px but the content needs "
            f"{self.app.root.winfo_reqwidth()}px",
        )

    def test_running_state_toggle(self) -> None:
        """Verify widget states switch correctly between idle and running."""
        self.app._set_running_state(True)
        self.assertTrue(self.app._is_running)
        self.assertEqual(str(self.app.btn_start.cget("state")), tk.DISABLED)
        self.assertEqual(str(self.app.btn_stop.cget("state")), tk.NORMAL)

        self.app._set_running_state(False)
        self.assertFalse(self.app._is_running)
        self.assertEqual(str(self.app.btn_start.cget("state")), tk.NORMAL)
        self.assertEqual(str(self.app.btn_stop.cget("state")), tk.DISABLED)

    def test_console_logging(self) -> None:
        """Verify logging writes text into the console widget."""
        self.app.clear_console()
        self.app.log_info("Testing info log message")
        self.app.log_success("Testing success log message")
        self.app.log_warning("Testing warning log message")
        self.app.log_error("Testing error log message")

        content = self.app.txt_console.get("1.0", tk.END)
        self.assertIn("Testing info log message", content)
        self.assertIn("Testing success log message", content)
        self.assertIn("Testing warning log message", content)
        self.assertIn("Testing error log message", content)

    def test_daily_rewards_option_and_settings_test(self) -> None:
        self.app._instance_index = 0
        self.app.clear_console()
        self.app.opt_daily_reward.set(True)
        self.app._on_optional_option_toggled("Collect Daily Rewards", self.app.opt_daily_reward)

        content = self.app.txt_console.get("1.0", tk.END)
        self.assertIn("Collect Daily Rewards set to ENABLED", content)

        with patch.object(self.app, "_launch_utility_command") as start:
            self._settings_control("Test Actions", "Daily Rewards").invoke()
        self.assertIn("--daily-reward-only", start.call_args.args[0])

    def test_the_daily_reward_toggle_never_touches_the_real_flag(self) -> None:
        """A test toggling the option must not enable it for real runs."""
        self.app._instance_index = 0

        from rok_automation.game.flags import DEFAULT_DAILY_REWARD_FLAG_PATH

        before = DEFAULT_DAILY_REWARD_FLAG_PATH.stat() if DEFAULT_DAILY_REWARD_FLAG_PATH.is_file() else None
        self.app.opt_daily_reward.set(True)
        self.app._on_optional_option_toggled("Collect Daily Rewards", self.app.opt_daily_reward)
        after = DEFAULT_DAILY_REWARD_FLAG_PATH.stat() if DEFAULT_DAILY_REWARD_FLAG_PATH.is_file() else None
        self.assertEqual(before, after)
        self.assertTrue(self.flag_path.is_file())

    def test_copy_console_log(self) -> None:
        """Verify copying console log content to clipboard."""
        self.app.clear_console()
        self.app.log_info("Sample copy text")
        self.app.copy_console_log()
        clipboard_content = self.root.clipboard_get()
        self.assertIn("Sample copy text", clipboard_content)

    def test_queue_polling_drains_output(self) -> None:
        """Verify output queue messages are safely consumed and displayed."""
        self.app.clear_console()
        self.app._output_queue.put("Subprocess output line 1")
        self.app._output_queue.put("Subprocess output line 2")
        self.app._output_queue.put(None)  # Sentinel

        self.app._drain_output_queue()
        content = self.app.txt_console.get("1.0", tk.END)
        self.assertIn("Subprocess output line 1", content)
        self.assertIn("Subprocess output line 2", content)
        self.assertFalse(self.app._is_running)

    def test_force_stop_summary_with_farmed_resources(self) -> None:
        """Verify force stop displays the detailed resource summary table."""
        from rok_automation.logic.resource_selector import Resource, SearchTarget

        self.app.clear_console()
        self.app._session_targets = [
            SearchTarget(resource=Resource.FOOD, level=6),
            SearchTarget(resource=Resource.GOLD, level=8),
        ]
        self.app._display_farmed_resources_summary(stopped_early=True)

        content = self.app.txt_console.get("1.0", tk.END)
        self.assertIn("TOTAL RESOURCES FARMED BEFORE FORCE STOP", content)
        self.assertIn("Food (Ngô)", content)
        self.assertIn("Gold (Vàng)", content)
        self.assertIn("GRAND TOTAL", content)
        self.assertIn("Force stopped by user after 2 armies", content)

    def test_force_stop_summary_with_zero_armies(self) -> None:
        """Verify force stop with zero armies logs clear informative message."""
        self.app.clear_console()
        self.app._session_targets.clear()
        self.app._display_farmed_resources_summary(stopped_early=True)

        content = self.app.txt_console.get("1.0", tk.END)
        self.assertIn("No resource nodes were gathered", content)

    def test_queue_parses_dispatched_armies(self) -> None:
        """Verify output queue lines update session targets and dashboard totals."""
        self.app.clear_console()
        self.app._session_targets.clear()
        self.app._output_queue.put(
            "[19:50:12] Army 1/5 dispatched to Food Lv6 (+1,260,000 resources)"
        )
        self.app._output_queue.put(
            "[19:50:30] Army 2/5 dispatched to Gold Lv8 (+525,000 resources)"
        )

        self.app._drain_output_queue()
        self.assertEqual(len(self.app._session_targets), 2)
        dashboard = self.app.resource_dashboard
        self.assertEqual(dashboard.amounts[Resource.FOOD].cget("text"), "1,260,000")
        self.assertEqual(dashboard.amounts[Resource.GOLD].cget("text"), "525,000")
        self.assertEqual(dashboard.amounts[None].cget("text"), "1,785,000")

    def test_current_run_restarts_at_zero_while_last_run_keeps_its_result(self) -> None:
        self.app._instance_index = 0
        dashboard = self.app.resource_dashboard
        self.assertIs(dashboard.period, FarmingPeriod.RUN)
        with patch.object(self.app, "_start_worker"), \
             patch("rok_automation.ui.app.set_daily_rewards"), \
             patch("rok_automation.ui.app.set_city_resources"), \
             patch("rok_automation.ui.app.set_forge_material"):
            self.app.start_automation()
            self.assertEqual(dashboard.amounts[None].cget("text"), "0")
            self.app._output_queue.put("Army 1/5 dispatched to Food Lv6")
            self.app._drain_output_queue()
            self.app._set_running_state(True)
            self.app.stop_automation()
            self.app.start_automation()
            self.assertEqual(dashboard.amounts[None].cget("text"), "0")
            dashboard.period_selector.current(1)
            dashboard.period_selector.event_generate("<<ComboboxSelected>>")
            self.assertEqual(dashboard.amounts[None].cget("text"), "1,260,000")
            self.app._output_queue.put("Army 1/5 dispatched to Gold Lv8")
            self.app._drain_output_queue()
            self.assertEqual(dashboard.amounts[None].cget("text"), "1,260,000")
            dashboard.period_selector.current(0)
            dashboard.period_selector.event_generate("<<ComboboxSelected>>")
        self.assertEqual(len(self.app._session_targets), 2)
        self.assertEqual(dashboard.amounts[None].cget("text"), "525,000")
        self.assertIn("1 march dispatched", dashboard.details.cget("text"))

    def test_dashboard_keeps_completed_run_totals(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            self.app.session_summary_path = path
            self.app._active_farm_scope = "all"
            self.app._output_queue.put("Army 1/5 dispatched to Food Lv6")
            self.app._drain_output_queue()
            self.assertEqual(self.app.resource_dashboard.amounts[Resource.FOOD].cget("text"), "1,260,000")

            path.write_text(json.dumps({
                "status": "complete",
                "targets": [{"resource": "Food", "level": 6}],
            }), encoding="utf-8")
            self.app._output_queue.put(None)
            with patch.object(self.app, "check_emulator_connection"):
                self.app._drain_output_queue()

            dashboard = self.app.resource_dashboard
            self.assertEqual(dashboard.amounts[None].cget("text"), "0")
            dashboard.period_selector.current(1)
            dashboard.period_selector.event_generate("<<ComboboxSelected>>")
            self.assertEqual(dashboard.amounts[None].cget("text"), "1,260,000")
            self.assertEqual(len(json.loads(path.read_text(encoding="utf-8"))["targets"]), 1)

    def test_dashboard_history_switches_instances_and_survives_progress_reset(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "farming.sqlite3"
            now = datetime.now(UTC)
            record_dispatch(history, GatheringDispatch("first", now, "mumu", 0, Resource.FOOD, 10))
            record_dispatch(history, GatheringDispatch("second", now, "mumu", 1, Resource.GOLD, 20))
            dashboard = self.app.resource_dashboard

            def wait_for_total(expected: str) -> None:
                deadline = time.monotonic() + 3
                while dashboard.amounts[None].cget("text") != expected and time.monotonic() < deadline:
                    self.root.update()
                    time.sleep(0.01)
                self.assertEqual(dashboard.amounts[None].cget("text"), expected)

            with patch("rok_automation.ui.resource_dashboard.farming_history_path", return_value=history):
                self.app._bind_instance(EmulatorInstance(0, "Farm 0"))
                dashboard.period_selector.current(list(FarmingPeriod).index(FarmingPeriod.WEEK))
                dashboard.period_selector.event_generate("<<ComboboxSelected>>")
                wait_for_total("10")
                self.assertIn("Last 7 days", dashboard.details.cget("text"))
                self.app._bind_instance(EmulatorInstance(1, "Farm 1"))
                wait_for_total("20")
                self.app.reset_gmail_run_progress()
                dashboard.period_selector.current(list(FarmingPeriod).index(FarmingPeriod.ALL))
                dashboard.period_selector.event_generate("<<ComboboxSelected>>")
                wait_for_total("20")
                self.assertIn("History since", dashboard.details.cget("text"))

    def test_signed_in_accounts_expand_above_live_log(self) -> None:
        app = self.app
        width, height = self.root.minsize()
        self.root.geometry(f"{width}x{height}")
        self.root.deiconify()
        self.root.update_idletasks()
        self.assertFalse(app.btn_toggle_accounts.winfo_viewable())

        app.workspace.select(app.live_log_view)
        self.root.update_idletasks()
        self.assertTrue(app.btn_toggle_accounts.winfo_viewable())
        self.assertFalse(app.signed_in_accounts_details.winfo_viewable())
        app.btn_toggle_accounts.invoke()
        self.root.update_idletasks()

        self.assertTrue(app.txt_console.winfo_viewable())
        panel = app.btn_toggle_accounts.master
        self.assertLessEqual(panel.winfo_rooty() + panel.winfo_height(), app.txt_console.winfo_rooty())
        self.assertTrue(app.signed_in_accounts_canvas.winfo_viewable())
        self.assertTrue(app.btn_reset_gmail_progress.winfo_viewable())

    def test_reset_gmail_progress_button_stays_at_right_edge(self) -> None:
        button = self.app.btn_reset_gmail_progress
        self.assertEqual(button.pack_info()["side"], "right")
        self.assertIs(button.master.pack_slaves()[0], button)

    def test_resource_override_passes_through_all_farming_start_actions(self) -> None:
        self.app._instance_index = 0
        self.app.opt_override_resource.set(True)
        self.app.opt_override_resource_choice.set("Wood")
        cases = (
            (self.app.btn_start, False, False),
            (self.app.btn_farm_current_gmail, True, False),
            (self.app.btn_farm_current_rok, True, True),
        )
        for button, no_gmail_switch, current_rok_only in cases:
            with self.subTest(button=button.cget("text")), patch.object(self.app, "_start_worker") as start:
                self.app.workspace.select(self.app.options_view)
                button.invoke()
                command = start.call_args.args[0]
                self.assertEqual(self.app.workspace.select(), str(self.app.live_log_view))
            self.assertIn("--farm", command)
            self.assertEqual(command[command.index("--resource-override") + 1], "wood")
            self.assertEqual("--no-switch-gmail" in command, no_gmail_switch)
            self.assertEqual("--current-rok-only" in command, current_rok_only)

        self.app.opt_override_resource.set(False)
        with patch.object(self.app, "_start_worker") as start:
            self.app.btn_start.invoke()
        self.assertNotIn("--resource-override", start.call_args.args[0])

    def test_city_tasks_run_without_farming(self) -> None:
        self.app._instance_index = 0
        self.app.opt_farm.set(False)
        self.app.opt_alliance_resource.set(False)
        self.app.opt_collect_city_resources.set(True)
        self.app.opt_daily_reward.set(True)
        self.app.opt_override_resource.set(True)
        with patch.object(self.app, "_start_worker") as start, \
             patch("rok_automation.ui.app.set_daily_rewards"), \
             patch("rok_automation.ui.app.set_city_resources") as resources, \
             patch("rok_automation.ui.app.set_forge_material"):
            self.app.start_automation(scope="rok")
        command = start.call_args.args[0]
        self.assertIn("--account-tasks-only", command)
        self.assertIn("--no-switch-gmail", command)
        self.assertIn("--current-rok-only", command)
        self.assertNotIn("--farm", command)
        self.assertNotIn("--resource-override", command)
        resources.assert_called_once_with(True, self.app._state_path("city_resources.flag"))

    def test_city_task_settings_buttons_run_independently(self) -> None:
        self.app.opt_forge_material.set("Iron")
        with patch.object(self.app, "_launch_utility_command") as launch:
            self._settings_control("Test Actions", "City Resources").invoke()
            self._settings_control("Test Actions", "Forge Material").invoke()
        self.assertIn("--test-city-resources", launch.call_args_list[0].args[0])
        forge_command = launch.call_args_list[1].args[0]
        self.assertEqual(forge_command[-2:], ["--test-forge-material", "Iron"])

    def test_pumpkin_test_uses_selected_instance_with_option_off(self) -> None:
        self.app._instance_index = 1
        self.app.opt_event_pumpkin.set(False)
        with patch.object(self.app, "_spawn_process") as spawn, \
             patch.object(self.app, "_run_subprocess_worker"):
            button = self._settings_control("Test Actions", "Test Collect Event Pumpkin")
            button.invoke()
            button.invoke()
        spawn.assert_called_once()
        command = spawn.call_args.args[0]
        self.assertIn("--test-event-pumpkin", command)
        self.assertEqual(command[-2:], ["--emulator-index", "1"])
        self.assertFalse(self.app.opt_event_pumpkin.get())
        self.assertFalse(self.app._state_path(EVENT_PUMPKIN_FLAG_FILENAME).exists())

    def test_alliance_help_option_is_written_for_the_selected_instance(self) -> None:
        self.app._instance_index = 1
        self.app.opt_alliance.set(True)
        flag = self.app._base_accounts_path.parent / "instances" / "1" / "alliance_help.flag"
        with patch.object(self.app, "_start_worker") as start:
            self.app.start_automation(scope="rok")
        self.assertIn("--farm", start.call_args.args[0])
        self.assertTrue(flag.is_file())
        self.assertFalse(flag.parents[2].joinpath(flag.name).exists())

        self.app._set_running_state(True)
        self.app.opt_alliance.set(False)
        self.app._on_optional_option_toggled("Alliance Help", self.app.opt_alliance)
        self.assertFalse(flag.exists())

    def test_auto_heal_settings_preference_launches_account_tasks_and_is_shared(self) -> None:
        self.app._instance_index = 1
        self.app.opt_farm.set(False)
        self.app.opt_switch_gmail.set(False)
        option = self._settings_control("Preferences", "Automatic Troop Healing")
        option.invoke()
        self.assertTrue(auto_heal_enabled())
        self.assertNotIn("opt_auto_heal", self.app.preset_controls.capture())
        with patch.object(self.app, "_start_worker") as start, \
             patch("rok_automation.ui.app.set_forge_material"), \
             patch("rok_automation.ui.app.set_city_resources"), \
             patch("rok_automation.ui.app.set_event_pumpkin"), \
             patch("rok_automation.ui.app.set_alliance_resource"), \
             patch("rok_automation.ui.app.set_alliance_help"), \
             patch("rok_automation.ui.app.set_vip_shop"), \
             patch("rok_automation.ui.app.set_daily_rewards"):
            self.app.start_automation(scope="rok")
        command = start.call_args.args[0]
        self.assertIn("--account-tasks-only", command)
        self.assertNotIn("--farm", command)
        self.assertNotIn("--cycle-gmail-only", command)
        self.assertTrue(auto_heal_enabled())

        self.app.opt_cuda_ocr.set(False)
        with patch("rok_automation.ui.app.subprocess.Popen") as spawn:
            self.app._spawn_process(command)
        env = spawn.call_args.kwargs["env"]
        self.assertEqual(env[SETTINGS_PATH_ENV], str(settings_path().resolve()))
        self.assertEqual(Path(env["ROK_STATE_DIR"]), (self.state / "instances" / "1").resolve())

        self.app._set_running_state(True)
        option.invoke()
        self.assertFalse(auto_heal_enabled())

    def test_alliance_help_test_uses_selected_index_with_option_off(self) -> None:
        self.app._instance_index = 1
        with patch.object(self.app, "_spawn_process") as spawn, \
             patch.object(self.app, "_run_subprocess_worker"):
            self._settings_control("Test Actions", "Alliance Help").invoke()
        command = spawn.call_args.args[0]
        self.assertIn("--test-alliance-help", command)
        self.assertEqual(command[-2:], ["--emulator-index", "1"])
        self.assertNotIn("--farm", command)
        self.assertFalse(self.app.opt_alliance.get())
        self.assertFalse(self.app._state_path("alliance_help.flag").exists())

    def test_alliance_help_test_respects_busy_and_instance_lock(self) -> None:
        self.app._instance_index = 1
        with patch.object(self.app, "_spawn_process") as spawn, \
             patch.object(self.app, "_acquire_instance_lock", return_value=False) as lock:
            self.app._set_running_state(True)
            self.app._test_alliance_help()
            lock.assert_not_called()
            self.app._set_running_state(False)
            self.app._test_alliance_help()
            lock.assert_called_once_with()
        spawn.assert_not_called()

    def test_alliance_node_action_uses_selected_instance_with_option_off(self) -> None:
        self.app._instance_index = 1
        self.app.opt_alliance_resource.set(False)
        with patch.object(self.app, "_spawn_process") as spawn, \
             patch.object(self.app, "_run_subprocess_worker"):
            self._settings_control("Test Actions", "Farm Alliance Node").invoke()
        command = spawn.call_args.args[0]
        self.assertIn("--test-alliance-resource", command)
        self.assertEqual(command[-2:], ["--emulator-index", "1"])
        self.assertNotIn("--farm", command)
        self.assertNotIn("--account-tasks-only", command)
        self.assertFalse(self.app.opt_alliance_resource.get())
        self.assertFalse(self.app._state_path("alliance_resource.flag").exists())

    def test_stop_reports_saved_marches_and_failures_without_double_counting(self) -> None:
        from rok_automation.logic.resource_selector import Resource, SearchTarget

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text(json.dumps({
                "status": "running",
                "completed_target_count": 1,
                "targets": [
                    {"resource": "Food", "level": 6},
                    {"resource": "Gold", "level": 8},
                    {"resource": "Wood", "level": 6},
                ],
                "character_failures": [{
                    "name": "Farm",
                    "gmail": {"email": "farm@example.com"},
                    "index": 1,
                    "actions": ["Auto Forge Material", "Collect City Resources"],
                    "restart_count": 2,
                }],
            }), encoding="utf-8")
            self.app.session_summary_path = path
            self.app._session_targets = [
                SearchTarget(resource=Resource.GOLD, level=8),
            ]
            self.app._display_farmed_resources_summary()
            self.assertEqual([target.resource for target in self.app._session_targets],
                              [Resource.GOLD, Resource.WOOD])
            self.assertIn("gathered across 2 armies", self.app.txt_console.get("1.0", tk.END))
            self.assertIn(
                "Farm - farm@example.com - position 2 - Failed to Auto Forge Material, Collect City Resources",
                self.app.txt_console.get("1.0", tk.END),
            )
            self.assertIn("Game restart required 2 times", self.app.txt_console.get("1.0", tk.END))

    def test_stop_does_not_show_marches_or_failures_from_a_completed_run(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.json"
            path.write_text(json.dumps({
                "status": "complete",
                "targets": [{"resource": "Food", "level": 6}],
                "character_failures": [{"name": "Farm", "actions": ["Auto Forge Material"]}],
            }), encoding="utf-8")
            self.app.session_summary_path = path
            self.app._display_farmed_resources_summary()

        console = self.app.txt_console.get("1.0", tk.END)
        self.assertIn("No resource nodes were gathered", console)
        self.assertNotIn("GRAND TOTAL", console)
        self.assertNotIn("RoK character action failures", console)

    def test_gmail_reset_clears_saved_report_and_current_run(self) -> None:
        from rok_automation.automation.gmail_switcher import GmailIdentity, GmailRotation
        from rok_automation.logic.resource_selector import Resource, SearchTarget

        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            self.app._instance_index = 0
            self.app._base_accounts_path = state / "accounts.json"
            self.app.gmail_state_path = state / "gmail_rotation.json"
            self.app.session_summary_path = state / "session_summary.json"
            rotation = GmailRotation(path=self.app.gmail_state_path)
            identity = GmailIdentity(email="farm@example.com")
            rotation.mark_farmed(identity)
            self.app.session_summary_path.write_text(json.dumps({
                "targets": [{"resource": "Food", "level": 6}],
                "character_failures": [{"name": "Farm", "actions": ["Collect Daily Rewards"]}],
            }), encoding="utf-8")
            self.app._session_targets = [SearchTarget(Resource.FOOD, 6)]
            self.app.resource_dashboard.set_run_targets(FarmingPeriod.LAST_RUN, self.app._session_targets)

            self.app.reset_gmail_run_progress()

            self.assertFalse(self.app.session_summary_path.exists())
            self.assertFalse(GmailRotation.load(self.app.gmail_state_path).is_farmed(identity))
            self.assertEqual(self.app._session_targets, [])
            self.assertEqual(self.app.resource_dashboard.amounts[None].cget("text"), "0")

    def test_get_python_cli_executable(self) -> None:
        """Verify _get_python_cli_executable returns python.exe."""
        from rok_automation.ui.app import _get_python_cli_executable
        exe = _get_python_cli_executable()
        self.assertTrue(exe.lower().endswith("python.exe") or "python" in exe.lower())

    def test_hide_console_window_does_not_crash(self) -> None:
        """Verify hide_console_window runs safely without exception."""
        from rok_automation.ui.app import hide_console_window
        hide_console_window()  # Should not raise

    def test_check_stockpiles_settings_button_launches_the_cli(self) -> None:
        self.app.clear_console()
        with patch.object(self.app, "_start_worker") as mock_start:
            self._settings_control("Quick Tools & Diagnostics", "Check Stockpiles").invoke()

        mock_start.assert_called_once()
        cmd = mock_start.call_args[0][0]
        self.assertIn("--check-stockpiles", cmd)
        self.assertIn("--emulator", cmd)
        content = self.app.txt_console.get("1.0", tk.END)
        self.assertIn("top-bar stockpiles", content)

    def test_check_stockpiles_is_blocked_while_running(self) -> None:
        """The stockpile diagnostic must not run during automation."""
        self.app._set_running_state(True)
        with patch.object(self.app, "_start_worker") as mock_start:
            self.app.run_check_stockpiles()
        mock_start.assert_not_called()

    def test_settings_skip_resumes_a_paused_run(self) -> None:
        self.app._instance_index = 0
        self.app._is_running = True
        self.app._is_paused = True
        self.app._active_farm_scope = "all"
        self.app._active_gmail_switch = True
        with patch("rok_automation.ui.app.request_skip") as skip, \
             patch.object(self.app, "toggle_pause") as resume:
            self._settings_control("Quick Tools & Diagnostics", "Skip Gmail account").invoke()
        skip.assert_called_once_with("gmail", self.app._state_path("skip_account.flag"))
        resume.assert_called_once_with()


class TestPauseButton(unittest.TestCase):
    """Verify the pause button toggles between PAUSE and PLAY."""

    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except tk.TclError:
            raise unittest.SkipTest("Tkinter display not available in this environment")

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "root") and cls.root:
            cls.root.destroy()

    def setUp(self) -> None:
        self.root = tk.Toplevel(self.root)
        self.root.withdraw()
        # The daily-reward flag must never be written to the real state
        # file by a test.
        self.flag_path = Path(tempfile.gettempdir()) / "rokauto_test_daily.flag"
        try:
            self.flag_path.unlink()
        except FileNotFoundError:
            pass
        self.app = ROKAutomationApp(
            self.root,
            session_summary_path=None,
            display_scale=display_scale(),
            daily_reward_flag_path=self.flag_path,
        )
        self.addCleanup(_close_test_app, self.app)
        self.flag = Path("state/_test_pause.flag")
        clear_paused(self.flag)

    def tearDown(self) -> None:
        clear_paused(self.flag)
        if self.app._is_running:
            self.app._set_running_state(False)

    def test_pause_button_disabled_while_idle(self) -> None:
        self.assertEqual(str(self.app.btn_pause.cget("state")), tk.DISABLED)
        self.assertEqual(self.app.btn_pause.cget("text"), "Pause")

    def test_action_buttons_are_evenly_sized_and_spaced(self) -> None:
        """START keeps the most room; PAUSE and STOP share the rest evenly.

        They used to be packed by hand, which left START absorbing all
        the spare width and the gaps between the buttons unequal. PAUSE
        and STOP are narrower on purpose: START is the button people
        look for, the other two are secondary controls.
        """
        self.app.root.update_idletasks()
        buttons = [self.app.btn_pause, self.app.btn_stop]
        widths = {w.winfo_width() for w in buttons}
        self.assertEqual(
            len(widths),
            1,
            f"pause/stop buttons have different widths: "
            f"{[w.winfo_width() for w in buttons]}",
        )
        self.assertTrue(self.app.btn_start.cget("style").endswith(".Start.TButton"))
        self.assertEqual(self.app.btn_pause.cget("style"), "Pause.TButton")
        self.assertEqual(self.app.btn_stop.cget("style"), "Stop.TButton")
        # The order must read START, PAUSE, STOP from left to right.
        columns = [int(w.grid_info()["column"]) for w in buttons]
        columns.insert(0, int(self.app.btn_start.grid_info()["column"]))
        self.assertEqual(columns, [0, 1, 2])

        # START takes twice the room of the two equal secondary columns.
        start = self.app.btn_box.grid_columnconfigure(0)
        self.assertEqual(start["weight"], 2)
        for column in (1, 2):
            settings = self.app.btn_box.grid_columnconfigure(column)
            self.assertEqual(settings["weight"], 1)
            self.assertEqual(settings["uniform"], "action_button")

    def test_pause_button_enabled_while_running(self) -> None:
        self.app._set_running_state(True)
        self.assertEqual(str(self.app.btn_pause.cget("state")), tk.NORMAL)

    def test_toggle_pause_switches_button_to_resume(self) -> None:
        self.app._set_running_state(True)
        with patch("rok_automation.ui.app.set_paused") as mock_pause:
            self.app.toggle_pause()
            mock_pause.assert_called_once()

        self.assertTrue(self.app._is_paused)
        self.assertEqual(self.app.btn_pause.cget("text"), "Resume")
        self.assertIn("Paused", self.app.lbl_run_state.cget("text"))

    def test_toggle_pause_again_resumes(self) -> None:
        self.app._set_running_state(True)
        with patch("rok_automation.ui.app.set_paused"), \
             patch("rok_automation.ui.app.clear_paused") as mock_clear:
            self.app.toggle_pause()
            self.app.toggle_pause()
            mock_clear.assert_called_once()

        self.assertFalse(self.app._is_paused)
        self.assertEqual(self.app.btn_pause.cget("text"), "Pause")
        self.assertIn("Running", self.app.lbl_run_state.cget("text"))

    def test_pause_does_nothing_when_not_running(self) -> None:
        self.app.toggle_pause()
        self.assertFalse(self.app._is_paused)

    def test_stopping_a_paused_run_clears_the_flag(self) -> None:
        self.app._set_running_state(True)
        set_paused(self.flag)
        self.app._is_paused = True
        with patch("rok_automation.ui.app.clear_paused") as mock_clear:
            self.app.stop_automation()
            mock_clear.assert_called()
        self.assertFalse(self.app._is_paused)


class TestStopReliability(unittest.TestCase):
    """Verify STOP always terminates the worker, even on the first press."""

    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except tk.TclError:
            raise unittest.SkipTest("Tkinter display not available in this environment")

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "root") and cls.root:
            cls.root.destroy()

    def setUp(self) -> None:
        self.root = tk.Toplevel(self.root)
        self.root.withdraw()
        state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {SETTINGS_PATH_ENV: str(state / "settings.json")}))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=state))
        self.app = ROKAutomationApp(
            self.root,
            session_summary_path=None,
            display_scale=display_scale(),
            daily_reward_flag_path=state / "daily_reward.flag",
            gmail_state_path=state / "gmail_rotation.json",
            signed_in_accounts_path=state / "signed_in_gmail_accounts.json",
        )
        self.addCleanup(_close_test_app, self.app)

    def test_process_handle_is_available_before_the_worker_thread_starts(self) -> None:
        """The handle must exist as soon as START returns.

        Creating the process inside the reader thread left STOP with no
        handle to kill when the user clicked straight after START.
        """
        self.app._instance_index = 0
        spawned = MagicMock()
        spawned.stdout = None
        spawned.poll.return_value = None
        with patch.object(self.app, "_spawn_process", return_value=spawned) as mock_spawn:
            with patch("rok_automation.ui.app.threading.Thread") as mock_thread:
                mock_thread.return_value.start = MagicMock()
                self.app._start_worker(["python", "-c", "pass"])

            mock_spawn.assert_called_once()
            self.assertIs(self.app._current_process, spawned)
            self.app._release_instance_lock()

    def test_terminate_confirms_the_process_exited(self) -> None:
        """STOP must wait for the exit instead of assuming it happened."""
        proc = MagicMock()
        proc.poll.return_value = None
        # The first wait times out, so the direct-kill fallback is used.
        proc.wait.side_effect = [subprocess.TimeoutExpired("cmd", 5), None]

        self.app._terminate_process(proc)

        proc.kill.assert_called_once()

    def test_terminate_returns_early_for_a_finished_process(self) -> None:
        proc = MagicMock()
        proc.poll.return_value = 0
        self.app._terminate_process(proc)
        proc.kill.assert_not_called()

    def test_terminate_tolerates_a_missing_process(self) -> None:
        self.app._terminate_process(None)


if __name__ == "__main__":
    unittest.main()

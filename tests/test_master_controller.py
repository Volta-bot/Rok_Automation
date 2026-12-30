"""Exercise the desktop handoff with the real Single Controller and mocked I/O."""

import os
import tempfile
import time
import tkinter as tk
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from rok_automation.automation.farming_history import FarmingPeriod, GatheringDispatch, record_dispatch
from rok_automation.game.console import WORKER_READY
from rok_automation.game.emulators import EmulatorError, EmulatorInstance
from rok_automation.game.error_screenshots import ERROR_PNG_FLAG_FILENAME, error_png_enabled
from rok_automation.game.flags import EVENT_PUMPKIN_FLAG_FILENAME, cuda_ocr_enabled
from rok_automation.logic.resource_selector import Resource
from rok_automation.settings import (
    SETTINGS_PATH_ENV, farming_restart_threshold, preference_enabled, set_farming_restart_threshold,
    set_preference,
)
from rok_automation.storage import write_json
from rok_automation.ui.app import ROKAutomationApp
from rok_automation.ui.farming_presets import PresetWindow, TimedSchedule
from rok_automation.ui.master import MasterController
from rok_automation.ui.preset_controls import PresetLoadingControls


class TestMasterController(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
            self.root.withdraw()
        except tk.TclError:
            self.skipTest("Tkinter display not available")
        self.state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {SETTINGS_PATH_ENV: str(self.state / "settings.json")}))
        self.enterContext(patch("rok_automation.game.error_screenshots.data_root", return_value=self.state))
        self.instances = [EmulatorInstance(index, f"Farm {index}") for index in (0, 1, 9, 12)]
        with patch("rok_automation.ui.master.mumu.discover", return_value=self.instances):
            self.master = MasterController(self.root)
            self._wait_until(lambda: not self.master.refreshing)
        self.addCleanup(self._close_windows)

    def _close_windows(self):
        for controller in list(self.master.controllers.values()):
            controller._current_process = None
            controller.on_close()
        if not self.master.closed:
            self.master.close()
        else:
            self.root.update_idletasks()

    def _wait_until(self, condition):
        deadline = time.monotonic() + 4
        while not condition() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(condition())

    def _create_single(self, window, **options):
        return ROKAutomationApp(
            window,
            session_summary_path=self.state / "session_summary.json",
            daily_reward_flag_path=self.state / "daily_reward.flag",
            gmail_state_path=self.state / "gmail_rotation.json",
            signed_in_accounts_path=self.state / "signed_in_gmail_accounts.json",
            **options,
        )

    def test_estimate_farming_time_preference_is_shared_and_warning_is_yellow(self):
        def open_estimate_preference(controller):
            controller.settings_button.invoke()
            window = next(widget for widget in controller.root.winfo_children()
                          if isinstance(widget, tk.Toplevel) and widget.title() == "ROKauto Settings")
            notebook = next(widget for widget in window.winfo_children() if isinstance(widget, ttk.Notebook))
            preferences = window.nametowidget(notebook.tabs()[0])
            return next(widget for widget in preferences.winfo_children()
                        if isinstance(widget, ttk.Checkbutton) and widget.cget("text") == "Estimate Farming Time")

        master_option = open_estimate_preference(self.master)
        self.assertFalse(master_option.instate(["selected"]))
        master_option.invoke()
        self.assertTrue(preference_enabled("estimate_farming_time"))

        single_window = tk.Toplevel(self.root)
        single_window.withdraw()
        single = self._create_single(single_window)
        self.addCleanup(single.on_close)
        single_option = open_estimate_preference(single)
        self.assertTrue(single_option.instate(["selected"]))
        single_option.invoke()
        self.assertFalse(open_estimate_preference(self.master).instate(["selected"]))
        self.assertFalse(preference_enabled("estimate_farming_time"))

        single.log("[Warning] Error Farm | Army 1/5 gathering time unavailable (could not read node reserve)")
        self.assertTrue(single.txt_console.tag_ranges("warning"))

    def test_restart_threshold_is_shared_validated_and_defaults_to_ninety(self):
        def open_threshold(controller):
            controller.settings_button.invoke()
            window = next(widget for widget in controller.root.winfo_children()
                          if isinstance(widget, tk.Toplevel) and widget.title() == "ROKauto Settings")
            notebook = next(widget for widget in window.winfo_children() if isinstance(widget, ttk.Notebook))
            preferences = window.nametowidget(notebook.tabs()[0])
            row = next(widget for widget in preferences.winfo_children() if isinstance(widget, ttk.Frame))
            return tuple(widget for widget in row.winfo_children() if isinstance(widget, (ttk.Entry, ttk.Button)))

        entry, save = open_threshold(self.master)
        self.assertEqual(entry.get(), "90")
        entry.delete(0, tk.END)
        entry.insert(0, "75")
        save.invoke()

        single = self._create_single(tk.Toplevel(self.root), bound_instance=self.instances[0])
        self.addCleanup(single.on_close)
        entry, save = open_threshold(single)
        self.assertEqual(entry.get(), "75")
        with patch("rok_automation.ui.app.messagebox.showerror") as error:
            for invalid in ("100", "-1", "50.5", "abc"):
                entry.delete(0, tk.END)
                entry.insert(0, invalid)
                save.invoke()
                self.assertEqual(entry.get(), "75")
            self.assertEqual(error.call_count, 4)
        self.assertEqual(farming_restart_threshold(), 75)

    def _write_return_report(self, controller, offsets, *, run_id=None, prior_targets=0):
        dispatched = datetime(2026, 12, 29, 9, tzinfo=UTC)
        targets = [{"resource": "Gold", "level": 8}] * (prior_targets + len(offsets))
        write_json(controller.session_summary_path, {
            "status": "complete", "run_id": run_id or controller._dashboard_run_id,
            "run_start_target_count": prior_targets, "targets": targets,
            "gathering_returns": {
                "enabled": True, "finalized": True,
                "dispatches": [{
                    "dispatched_at": dispatched.isoformat(),
                    "expected_return_at": (dispatched + timedelta(minutes=offset)).isoformat()
                    if offset is not None else None,
                } for offset in offsets],
            },
        })
        return dispatched

    def test_standalone_restart_result_uses_the_launch_threshold_and_ignores_old_targets(self):
        single = self._create_single(tk.Toplevel(self.root), bound_instance=self.instances[0])
        self.addCleanup(single.on_close)
        write_json(single.session_summary_path, {"targets": [{"resource": "Gold", "level": 8}], "status": "running"})
        set_preference("estimate_farming_time", True)
        set_farming_restart_threshold(50)
        with patch.object(single, "_spawn_process", return_value=MagicMock()), patch.object(single, "_run_subprocess_worker"):
            single.start_automation(scope="rok")
        set_farming_restart_threshold(0)
        started = self._write_return_report(single, (120, 140, None), prior_targets=1)
        single._current_process = None
        single._output_queue.put(None)
        single._drain_output_queue()
        line = single.txt_console.get("1.0", tk.END)
        expected = (started + timedelta(minutes=140)).astimezone()
        local_time = expected.strftime("%I:%M %p").lstrip("0")
        self.assertIn(f"Recommended next farming start at {local_time} (wait ", line)
        self.assertIn("Need 2 of 2 estimated returns to exceed 50% (3 sent to regular nodes)", line)

    def test_dashboard_combines_live_reports_and_history_independently_of_launch_selection(self):
        first = self.state / "session_summary.json"
        second = self.state / "instances" / "1" / "session_summary.json"
        write_json(first, {"status": "running", "run_id": "active", "targets": [{"resource": "Food", "level": 6}]})
        write_json(second, {"status": "complete", "targets": [{"resource": "Gold", "level": 8}]})
        history = self.state / "history.sqlite3"
        now = datetime.now(UTC)
        record_dispatch(history, GatheringDispatch("known", now, "mumu", 0, Resource.FOOD, 100))
        record_dispatch(history, GatheringDispatch("offline", now, "mumu", 42, Resource.WOOD, 25))
        dashboard = self.master.resource_dashboard
        with patch("rok_automation.ui.master.DEFAULT_SESSION_SUMMARY_PATH", first), patch(
            "rok_automation.ui.master.DEFAULT_SIGNED_IN_ACCOUNTS_PATH", self.state / "accounts.json",
        ), patch("rok_automation.ui.resource_dashboard.farming_history_path", return_value=history):
            self.master._finish_refresh(self.instances)
            self._wait_until(lambda: dashboard.amounts[None].cget("text") == "1,260,000")
            dashboard.period_selector.current(list(FarmingPeriod).index(FarmingPeriod.LAST_RUN))
            dashboard.period_selector.event_generate("<<ComboboxSelected>>")
            self._wait_until(lambda: dashboard.amounts[None].cget("text") == "525,000")
            write_json(second, {
                "status": "running", "run_id": "second", "targets": [{"resource": "Stone", "level": 6}],
                "previous_run_targets": [{"resource": "Gold", "level": 8}],
            })
            dashboard.period_selector.current(list(FarmingPeriod).index(FarmingPeriod.RUN))
            dashboard.period_selector.event_generate("<<ComboboxSelected>>")
            self._wait_until(lambda: dashboard.amounts[None].cget("text") == "2,205,000")
            self.master.rows[0].selected.set(False)
            self.master._update_controls()
            dashboard.period_selector.current(list(FarmingPeriod).index(FarmingPeriod.ALL))
            dashboard.period_selector.event_generate("<<ComboboxSelected>>")
            self._wait_until(lambda: dashboard.amounts[None].cget("text") == "125")
            self.assertEqual(dashboard.amounts[Resource.WOOD].cget("text"), "25")
            self.assertIn("All recorded MuMu instances", dashboard.details.cget("text"))

    def test_launches_selected_instances_and_copies_options_before_start(self):
        self.assertEqual(list(self.master.rows), [0, 1, 9, 12])
        self.assertEqual(self.master.workspace.select(), str(self.master.options_view))
        self.assertTrue(all(row.selected.get() for row in self.master.rows.values()))
        presets = self.master.preset_controls
        presets.store.create("Existing", presets.capture())
        presets.store.set_startup(enabled=True, name="Existing")
        self.master.rows[1].selected.set(False)
        self.master.options["opt_switch_gmail"].set(False)
        self.master.options["opt_daily_reward"].set(True)
        self.master.options["opt_auto_forge"].set(True)
        self.master.options["opt_forge_material"].set("Iron")
        self.assertFalse(self.master.options["opt_event_pumpkin"].get())
        self.master.options["opt_event_pumpkin"].set(True)
        self.master.workspace.select(self.master.options_view)
        self.master.workspace.select(0)
        self.assertFalse(self.master.rows[1].selected.get())
        self.assertEqual(self.master.options["opt_forge_material"].get(), "Iron")
        button = self.master.settings_button
        self.assertEqual(button.cget("text"), "⚙ Settings")
        button.invoke()
        settings = next(widget for widget in self.root.winfo_children() if isinstance(widget, tk.Toplevel))
        notebook = next(widget for widget in settings.winfo_children() if isinstance(widget, ttk.Notebook))
        self.assertEqual(tuple(notebook.tab(tab, "text") for tab in notebook.tabs()), ("Preferences", "Preset Loading"))
        options = settings.nametowidget(notebook.tabs()[0]).winfo_children()
        labels = {widget.cget("text"): widget for widget in options if isinstance(widget, ttk.Checkbutton)}
        self.assertIn("Restart game on unrecognized screens", labels)
        self.assertFalse(labels["Save Error PNGs"].instate(["selected"]))
        labels["Save Error PNGs"].invoke()
        self.assertTrue(self.master.options["opt_error_png"].get())
        self.assertTrue(error_png_enabled())
        self.master.options["opt_cuda_ocr"].set(False)
        labels["Use NVIDIA CUDA for OCR"].invoke()
        settings.destroy()
        self.assertTrue(cuda_ocr_enabled())
        self.master.options["opt_override_resource"].set(True)
        self.master.options["opt_override_resource_choice"].set("Stone")
        with patch(
            "rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result="Launch"),
        ):
            presets.save_new_button.invoke()
        presets.selector.current(0)
        presets.selector.event_generate("<<ComboboxSelected>>")
        self.assertFalse(self.master.options["opt_override_resource"].get())
        presets.selector.current(1)
        presets.selector.event_generate("<<ComboboxSelected>>")
        self.assertTrue(self.master.options["opt_override_resource"].get())
        self.assertFalse(self.master.rows[1].selected.get())
        self.assertTrue(self.master.options["opt_cuda_ocr"].get())
        self.assertFalse(self.master.controllers)
        presets.store.set_startup(enabled=False)
        presets.store.save_schedule(
            TimedSchedule("Existing", (PresetWindow("Launch", 360, 420),)),
            expected=TimedSchedule(), enable=True,
        )
        presets.selector.current(0)
        presets.selector.event_generate("<<ComboboxSelected>>")
        self.assertFalse(self.master.options["opt_override_resource"].get())

        def prepare(family, instance, report):
            if instance.index == 9:
                raise EmulatorError("Rise of Kingdoms was not found on this emulator.")
            return f"127.0.0.1:{16384 + instance.index}"

        with patch("rok_automation.ui.master.ROKAutomationApp", side_effect=self._create_single), \
             patch("rok_automation.ui.master.prepare_rok_instance", side_effect=prepare) as prep, \
             patch.object(ROKAutomationApp, "_spawn_process", return_value=MagicMock()) as spawn, \
             patch.object(ROKAutomationApp, "_run_subprocess_worker"), \
             patch("rok_automation.ui.preset_controls.datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 24, 6, 59)
            self.master.start()
            clock.now.return_value = datetime(2026, 12, 24, 7, 0)
            for controller in self.master.controllers.values():
                self.assertEqual(controller.workspace.select(), str(controller.live_log_view))
            self.master.options["opt_forge_material"].set("Wood")
            self.master.options["opt_event_pumpkin"].set(False)
            self.master.options["opt_cuda_ocr"].set(False)
            self.master.options["opt_override_resource"].set(False)
            self.master.options["opt_override_resource_choice"].set("Wood")
            self.master.start()
            self._wait_until(lambda: not self.master.pending)
            presets.selector.current(0)
            presets.selector.event_generate("<<ComboboxSelected>>")
            self.assertFalse(self.master.options["opt_daily_reward"].get())

        self.assertEqual({call.args[1].index for call in prep.call_args_list}, {0, 9, 12})
        self.assertEqual(prep.call_count, 3)
        self.assertEqual(sorted(call.args[0][-1] for call in spawn.call_args_list), ["0", "12"])
        self.assertTrue(all("--no-switch-gmail" in call.args[0] for call in spawn.call_args_list))
        for call in spawn.call_args_list:
            command = call.args[0]
            self.assertEqual(command[command.index("--resource-override") + 1], "stone")
        for index in (0, 12):
            controller = self.master.controllers[index]
            self.assertEqual(controller._instance_index, index)
            self.assertEqual(controller.preset_controls.selector.get(), "")
            self.assertEqual(tuple(controller.preset_controls.selector.cget("values")), ("Existing", "Launch"))
            self.assertEqual(str(controller.instance_selector.cget("state")), "disabled")
            self.assertEqual(controller.opt_forge_material.get(), "Iron")
            self.assertTrue(controller.opt_cuda_ocr.get())
            self.assertTrue(error_png_enabled())
            if index:
                self.assertFalse(controller._state_path(ERROR_PNG_FLAG_FILENAME).exists())
            self.assertTrue(controller.opt_override_resource.get())
            self.assertEqual(controller.opt_override_resource_choice.get(), "Stone")
            self.assertTrue(controller.opt_daily_reward.get())
            self.assertEqual(controller._state_path("forge_material.txt").read_text(), "iron")
            self.assertTrue(controller.opt_event_pumpkin.get())
            self.assertTrue(controller._state_path(EVENT_PUMPKIN_FLAG_FILENAME).is_file())
            self.assertIn(f"127.0.0.1:{16384 + index}", controller.emulator_status_badge.cget("text"))
        self.assertIn("was not found", self.master.rows[9].status.cget("text"))
        self.assertIsNone(self.master.controllers[9]._instance_lock)
        self.assertFalse(self.master.closed)

        self.master.close()
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertTrue(self.master.controllers[0].root.winfo_exists())

    def test_launch_uses_one_default_snapshot_when_a_window_opens_during_handoff(self):
        master = self.master
        presets = master.preset_controls
        original = presets.capture()
        presets.store.create("Default", {**original, "opt_override_resource_choice": "Wood"})
        presets.store.create("Window", {**original, "opt_override_resource_choice": "Stone"})
        presets.store.save_schedule(
            TimedSchedule("Default", (PresetWindow("Window", 360, 420),)),
            expected=TimedSchedule(), enable=True,
        )
        for index, row in master.rows.items():
            row.selected.set(index in (0, 1))
        snapshots = []

        def handoff(_instance, options):
            snapshots.append(options)
            clock.now.return_value = datetime(2026, 12, 24, 6)

        with patch("rok_automation.ui.preset_controls.datetime") as clock, patch.object(
            master, "_open_controller", side_effect=handoff,
        ):
            clock.now.return_value = datetime(2026, 12, 24, 5, 59)
            master.start()
            clock.now.assert_called_once_with()
        self.assertEqual(presets.selected_name, "Default")
        self.assertEqual([snapshot["opt_override_resource_choice"] for snapshot in snapshots], ["Wood", "Wood"])

    def test_save_error_pngs_preference_survives_reopen(self):
        self.master.options["opt_error_png"].set(True)
        self.master._on_error_png_toggled()

        reopened_root = tk.Toplevel(self.root)
        reopened_root.withdraw()
        with patch("rok_automation.ui.master.mumu.discover", return_value=self.instances):
            reopened = MasterController(reopened_root)
            self._wait_until(lambda: not reopened.refreshing)
            self.addCleanup(reopened.close)
        self.assertTrue(reopened.options["opt_error_png"].get())

    def _start_pair(self):
        master = self.master
        processes = {index: MagicMock(poll=MagicMock(return_value=None)) for index in (0, 1)}
        for index, row in master.rows.items():
            row.selected.set(index in processes)

        def prepare(_family, instance, _report):
            return f"127.0.0.1:{16416 + instance.index}"

        self.root.deiconify()
        with patch("rok_automation.ui.master.ROKAutomationApp", side_effect=self._create_single), \
             patch("rok_automation.ui.master.prepare_rok_instance", side_effect=prepare), \
             patch.object(ROKAutomationApp, "_spawn_process", side_effect=lambda cmd: processes[int(cmd[-1])]), \
             patch.object(ROKAutomationApp, "_run_subprocess_worker"):
            master.start()
            self._wait_until(lambda: not master.pending)
        return processes

    def test_closes_master_only_after_both_workers_report_ready(self):
        master = self.master
        processes = self._start_pair()
        first, second = (master.controllers[index] for index in processes)
        self.assertFalse(master.closed)
        self.assertTrue(master.start_button.instate(["disabled"]))
        first._output_queue.put(WORKER_READY)
        self._wait_until(lambda: first._worker_ready)
        self.assertFalse(master.closed)
        second._output_queue.put(WORKER_READY)
        self._wait_until(lambda: master.closed)
        self.assertEqual(self.root.state(), "withdrawn")
        for index, controller in master.controllers.items():
            self.assertTrue(controller.root.winfo_viewable())
            self.assertIs(controller._current_process, processes[index])
            self.assertIn(f"127.0.0.1:{16416 + index}", controller.emulator_status_badge.cget("text"))

    def test_keeps_master_open_if_one_worker_exits_during_startup(self):
        master = self.master
        processes = self._start_pair()
        master.controllers[0]._output_queue.put(WORKER_READY)
        processes[1].poll.return_value = 1
        self._wait_until(lambda: master._launch_failed)
        self.assertFalse(master.closed)
        self.assertEqual(self.root.state(), "normal")
        self.assertIn("stopped during startup", master.rows[1].status.cget("text"))
        self.assertTrue(master.start_button.instate(["!disabled"]))

    def test_master_restart_result_waits_for_both_reports_after_master_closes(self):
        set_preference("estimate_farming_time", True)
        set_farming_restart_threshold(60)
        self._start_pair()
        first, second = (self.master.controllers[index] for index in (0, 1))
        for controller in (first, second):
            controller._output_queue.put(WORKER_READY)
        self._wait_until(lambda: self.master.closed)

        started = self._write_return_report(first, (220, None, 80))
        first._current_process = None
        first._output_queue.put(None)
        first._drain_output_queue()
        self.assertNotIn("Recommended next farming start", first.txt_console.get("1.0", tk.END))
        self._write_return_report(first, (1, 2, 3, 4), run_id="unrelated")
        set_farming_restart_threshold(0)
        self._write_return_report(second, (175, 100))
        second._current_process = None
        second._output_queue.put(None)
        second._drain_output_queue()
        expected = (started + timedelta(minutes=175)).astimezone()
        local_time = expected.strftime("%I:%M %p").lstrip("0")
        for controller in (first, second):
            line = controller.txt_console.get("1.0", tk.END)
            self.assertEqual(line.count(f"Recommended next farming start at {local_time} (wait "), 1)
            self.assertIn("Need 3 of 4 estimated returns to exceed 60% (5 sent to regular nodes)", line)

    def test_master_restart_result_distinguishes_startup_failure_from_missing_report(self):
        set_preference("estimate_farming_time", True)
        for started in (False, True):
            with self.subTest(started=started):
                self._start_pair()
                first, second = (self.master.controllers[index] for index in (0, 1))
                self._write_return_report(first, (120,))
                self._write_return_report(second, (1,), run_id="unrelated")
                if started:
                    second._output_queue.put(WORKER_READY)
                for controller in (second, first):
                    controller._current_process = None
                    controller._output_queue.put(None)
                    controller._drain_output_queue()
                line = first.txt_console.get("1.0", tk.END)
                if started:
                    self.assertIn("Missing final dispatch count for MuMu Player instance 1", line)
                else:
                    self.assertIn("Need 1 of 1 estimated returns to exceed 90% (1 sent to regular nodes)", line)
                self.master._check_pair_startup()

    def test_preset_library_is_shared_with_single_controller(self):
        window = tk.Toplevel(self.root)
        window.withdraw()
        single = self._create_single(window, bound_instance=self.instances[0])
        self.addCleanup(single.on_close)
        single.opt_forge_material.set("Bone")
        with patch(
            "rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result="Forge"),
        ):
            single.preset_controls.save_new_button.invoke()
        presets = self.master.preset_controls
        self.root.tk.call(presets.selector.cget("postcommand"))
        presets.selector.current(0)
        presets.selector.event_generate("<<ComboboxSelected>>")
        self.assertEqual(self.master.options["opt_forge_material"].get(), "Bone")
        self.assertFalse(self.master.options["opt_auto_forge"].get())

        self.master.options["opt_forge_material"].set("Iron")
        presets.overwrite_button.invoke()
        with patch(
            "rok_automation.ui.preset_controls._PresetNameDialog", return_value=SimpleNamespace(result="Materials"),
        ):
            presets.rename_button.invoke()
        selector = single.preset_controls.selector
        self.root.tk.call(selector.cget("postcommand"))
        self.assertEqual(tuple(selector.cget("values")), ("Materials",))
        self.assertEqual(single.opt_forge_material.get(), "Bone")
        selector.current(0)
        selector.event_generate("<<ComboboxSelected>>")
        self.assertEqual(single.opt_forge_material.get(), "Iron")

    def test_timed_settings_are_shared_across_both_controller_launches(self):
        master = self.master
        store = master.preset_controls.store
        store.create("Night", {**master.preset_controls.capture(), "opt_override_resource_choice": "Stone"})

        master.settings_button.invoke()
        window = next(widget for widget in self.root.winfo_children() if isinstance(widget, tk.Toplevel))
        notebook = next(widget for widget in window.winfo_children() if isinstance(widget, ttk.Notebook))
        tab = window.nametowidget(notebook.tabs()[1])
        settings = next(widget for widget in tab.winfo_children() if isinstance(widget, PresetLoadingControls))
        settings.edit_schedule_button.invoke()
        editor = settings._editor
        editor.default_selector.current(0)
        editor.add_button.invoke()
        editor.start_hour.current(23)
        editor.start_minute.current(0)
        editor.end_hour.current(1)
        editor.end_minute.current(0)
        for day, selected in enumerate(editor._days):
            selected.set(day in (0, 2))
        editor.apply_button.invoke()
        editor.save_button.invoke()
        settings.timed_toggle.invoke()
        self.assertTrue(settings.timed_toggle.instate(["selected"]))
        self.assertEqual(master.options["opt_override_resource_choice"].get(), "Gold")
        window.destroy()
        store.rename("Night", "Launch")

        new_window = tk.Toplevel(self.root)
        new_window.withdraw()
        with patch("rok_automation.ui.master.mumu.discover", return_value=self.instances), patch(
            "rok_automation.ui.preset_controls.datetime",
        ) as clock:
            clock.now.return_value = datetime(2026, 12, 24, 0, 30)
            reopened = MasterController(new_window)
            self.addCleanup(reopened.close)
            self._wait_until(lambda: not reopened.refreshing)
            single_window = tk.Toplevel(self.root)
            single_window.withdraw()
            single = self._create_single(single_window)
            self.addCleanup(single.on_close)
        self.assertEqual(reopened.preset_controls.selector.get(), "Launch")
        self.assertEqual(reopened.options["opt_override_resource_choice"].get(), "Stone")
        self.assertFalse(reopened.controllers)
        self.assertEqual(single.preset_controls.selector.get(), "Launch")
        self.assertEqual(single.opt_override_resource_choice.get(), "Stone")
        single.settings_button.invoke()
        single_settings = next(child for child in single.root.winfo_children() if isinstance(child, tk.Toplevel))
        tabs = next(child for child in single_settings.winfo_children() if isinstance(child, ttk.Notebook))
        preset_tab = single_settings.nametowidget(tabs.tabs()[1])
        controls = next(child for child in preset_tab.winfo_children() if isinstance(child, PresetLoadingControls))
        controls.edit_schedule_button.invoke()
        editor = controls._editor
        self.assertEqual(editor.default_selector.get(), "Launch")
        self.assertEqual(editor._windows, [PresetWindow("Launch", 1380, 60, (0, 2))])

    def test_refresh_preserves_selection_and_checks_new_instances(self):
        self.master.rows[1].selected.set(False)
        added = EmulatorInstance(42, "New farm")
        self.master._finish_refresh([*self.instances, added])
        self.assertFalse(self.master.rows[1].selected.get())
        self.assertTrue(self.master.rows[42].selected.get())

    def test_busy_instance_is_not_booted_or_relaunched(self):
        for index, row in self.master.rows.items():
            row.selected.set(index == 0)
        other_window = tk.Toplevel(self.root)
        other_window.withdraw()
        other = self._create_single(other_window, bound_instance=self.instances[0])
        self.assertTrue(other._acquire_instance_lock())
        try:
            with patch("rok_automation.ui.master.ROKAutomationApp", side_effect=self._create_single), \
                 patch("rok_automation.ui.master.prepare_rok_instance") as prepare:
                self.master.start()
            prepare.assert_not_called()
            self.assertIn("Instance busy", self.master.rows[0].status.cget("text"))
        finally:
            other.on_close()

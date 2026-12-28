"""Regression tests for linked Single Controller and MuMu shutdown."""

import json
import os
import subprocess
import tempfile
import tkinter as tk
import unittest
from concurrent.futures import Future
from pathlib import Path
from tkinter import ttk
from unittest.mock import MagicMock, call, patch

from rok_automation.game.emulators import EmulatorError, EmulatorInstance
from rok_automation.game.emulators.mumu import MuMuFamily
from rok_automation.game.flags import link_with_emulator_enabled, set_link_with_emulator_enabled
from rok_automation.settings import SETTINGS_PATH_ENV
from rok_automation.ui.app import LINK_WITH_EMULATOR_LABEL, ROKAutomationApp
from rok_automation.ui.master import MasterController


class TestMuMuLifecycle(unittest.TestCase):
    def setUp(self):
        self.family = MuMuFamily()
        self.manager_dir = Path("MuMu")
        self.enterContext(patch.object(self.family, "manager_path", return_value=self.manager_dir))
        self.run = self.enterContext(patch("rok_automation.game.emulators.mumu.run_hidden"))

    def _info(self, index, running):
        payload = {"index": str(index), "is_process_started": running, "is_android_started": False}
        return subprocess.CompletedProcess([], 0, json.dumps(payload).encode(), b"")

    def test_process_state_is_independent_of_adb_and_android(self):
        self.run.return_value = self._info(7, True)

        self.assertTrue(self.family.instance_running(7))
        self.assertEqual(self.run.call_args.args[0][1:], ["info", "-v", "7"])

    def test_invalid_manager_output_is_not_a_stopped_instance(self):
        for result in (self._info(3, False), self._info(7, "false"), subprocess.CompletedProcess([], 0, b"", b"")):
            with self.subTest(result=result):
                self.run.return_value = result
                with self.assertRaises(EmulatorError):
                    self.family.instance_running(7)

    def test_shutdown_targets_and_verifies_only_the_paired_instance(self):
        self.run.side_effect = [self._info(7, True), subprocess.CompletedProcess([], 0, b"", b""), self._info(7, False)]

        self.family.shutdown_instance(7)

        self.assertEqual([entry.args[0][1:] for entry in self.run.call_args_list], [
            ["info", "-v", "7"], ["control", "-v", "7", "shutdown"], ["info", "-v", "7"],
        ])

    def test_shutdown_accepts_already_stopped_instance(self):
        self.run.return_value = self._info(7, False)

        self.family.shutdown_instance(7)

        self.assertEqual(self.run.call_count, 1)


class TestSingleControllerLink(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.tk_root = tk.Tk()
            cls.tk_root.withdraw()
        except tk.TclError as exc:
            raise unittest.SkipTest("Tkinter display not available") from exc
        cls.addClassCleanup(cls.tk_root.destroy)

    def setUp(self):
        self.root = tk.Toplevel(self.tk_root)
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {SETTINGS_PATH_ENV: str(self.state / "settings.json")}))
        self.manager = MagicMock(spec=MuMuFamily)
        self.enterContext(patch("rok_automation.ui.app.get_family", return_value=self.manager))
        self.query = self.enterContext(patch("rok_automation.ui.app._query_emulator", side_effect=self._query_now))
        self.confirm = self.enterContext(patch("rok_automation.ui.app.messagebox.askyesno"))
        self.warn = self.enterContext(patch("rok_automation.ui.app.messagebox.showwarning"))
        self.app = self._new_controller(EmulatorInstance(0, "Farm 0"))

    def _new_controller(self, instance):
        controller = ROKAutomationApp(
            tk.Toplevel(self.root), session_summary_path=None, gmail_state_path=None,
            signed_in_accounts_path=self.state / "accounts.json", bound_instance=instance,
        )
        self.addCleanup(self._close_controller, controller)
        return controller

    @staticmethod
    def _close_controller(controller):
        if controller.root.winfo_exists():
            controller._current_process = None
            controller.on_close(emulator_closed=True)

    @staticmethod
    def _query_now(query):
        result = Future()
        try:
            result.set_result(query())
        except EmulatorError as exc:
            result.set_exception(exc)
        return result

    def _poll(self):
        self.app.root.after_cancel(self.app._emulator_link_poll_id)
        self.app._poll_emulator_link()

    def _preferences(self, controller):
        controller.settings_button.invoke()
        settings = next(
            child for child in controller.root.winfo_children()
            if isinstance(child, tk.Toplevel) and child.title() == "ROKauto Settings"
        )
        notebook = next(child for child in settings.winfo_children() if isinstance(child, ttk.Notebook))
        return settings.nametowidget(notebook.tabs()[0]).winfo_children()

    def _checkbox(self, controller):
        return next(child for child in self._preferences(controller)
                    if isinstance(child, ttk.Checkbutton) and child.cget("text") == LINK_WITH_EMULATOR_LABEL)

    def test_preference_defaults_off_and_is_shared_by_single_controllers(self):
        option = self._checkbox(self.app)
        self.assertTrue(option.instate(["!selected"]))
        option.invoke()
        self.assertTrue(link_with_emulator_enabled())
        other = self._new_controller(EmulatorInstance(1, "Farm 1"))

        other_option = self._checkbox(other)
        self.assertTrue(other_option.instate(["selected"]))
        other_option.invoke()
        self.assertFalse(link_with_emulator_enabled())

    def test_manual_close_with_disabled_link_leaves_emulator_running(self):
        self.app.on_close()

        self.assertFalse(self.app.root.winfo_exists())
        self.query.assert_not_called()

    def test_confirmed_manual_close_stops_worker_before_paired_emulator(self):
        set_link_with_emulator_enabled(True)
        self.app._is_running = True
        self.app._current_process = MagicMock()
        self.app._current_process.poll.return_value = None
        self.confirm.side_effect = [False, True]

        def stop_worker():
            self.app._current_process = None

        def shutdown(index):
            self.assertIsNone(self.app._current_process)
            self.assertEqual(index, 0)

        with patch.object(self.app, "stop_automation", side_effect=stop_worker) as stop:
            self.manager.shutdown_instance.side_effect = shutdown
            self.app.on_close()
            self.assertTrue(self.app.root.winfo_exists())
            stop.assert_not_called()
            self.manager.shutdown_instance.assert_not_called()
            self.app.on_close()
            stop.assert_called_once_with()

        self.manager.shutdown_instance.assert_called_once_with(0)
        self.assertFalse(self.app.root.winfo_exists())

    def test_manual_close_reports_shutdown_failure(self):
        set_link_with_emulator_enabled(True)
        self.manager.shutdown_instance.side_effect = EmulatorError("MuMu Manager timed out")

        self.app.on_close()

        self.warn.assert_called_once_with(LINK_WITH_EMULATOR_LABEL, "MuMu Manager timed out", parent=self.app.root)
        self.assertFalse(self.app.root.winfo_exists())

    def test_monitor_closes_only_after_running_instance_stops(self):
        set_link_with_emulator_enabled(True)
        self.manager.instance_running.side_effect = [False, True, EmulatorError("Unavailable"), False]
        for _ in range(4):
            self._poll()
            self.assertTrue(self.app.root.winfo_exists())

        self.app._is_running = True
        self.app._current_process = MagicMock()
        with patch.object(self.app, "stop_automation") as stop:
            self._poll()
            stop.assert_called_once_with()

        self.assertFalse(self.app.root.winfo_exists())
        self.confirm.assert_not_called()
        self.manager.shutdown_instance.assert_not_called()

    def test_switching_instance_discards_a_pending_stop_result(self):
        set_link_with_emulator_enabled(True)
        self.manager.instance_running.side_effect = [True, False, False, False]
        self._poll()
        self._poll()
        self.app._bind_instance(EmulatorInstance(1, "Farm 1"))
        self._poll()
        self._poll()

        self.assertTrue(self.app.root.winfo_exists())
        self.assertEqual(self.manager.instance_running.call_args_list, [call(0), call(0), call(1), call(1)])

    def test_master_automatic_close_leaves_its_single_controllers_and_emulators_open(self):
        with patch.object(MasterController, "refresh"):
            master = MasterController(self.root)
        other = self._new_controller(EmulatorInstance(1, "Farm 1"))
        master.controllers = {0: self.app, 1: other}
        self.addCleanup(self.root.after_cancel, master._poll_id)
        master_option = self._checkbox(master)
        self.assertTrue(master_option.instate(["!selected"]))
        self.assertTrue(self._checkbox(self.app).instate(["!selected"]))
        master_option.invoke()
        self.assertTrue(link_with_emulator_enabled())
        self.assertTrue(self._checkbox(self.app).instate(["selected"]))
        self.assertTrue(self._checkbox(other).instate(["selected"]))
        self.assertEqual(self.app._linked_emulator_index(), 0)
        self.assertEqual(other._linked_emulator_index(), 1)
        self._checkbox(other).invoke()
        self.assertTrue(self._checkbox(master).instate(["!selected"]))
        self.assertIsNone(self.app._linked_emulator_index())
        master_option.invoke()
        master._pair_workers = {}
        for index, controller in master.controllers.items():
            process = MagicMock()
            process.poll.return_value = None
            controller._current_process = process
            controller._worker_ready = True
            master._pair_workers[index] = (process, 0)

        master._check_pair_startup()

        self.assertTrue(master.closed)
        self.assertTrue(self.app.root.winfo_exists())
        self.assertTrue(other.root.winfo_exists())
        self.manager.shutdown_instance.assert_not_called()


if __name__ == "__main__":
    unittest.main()

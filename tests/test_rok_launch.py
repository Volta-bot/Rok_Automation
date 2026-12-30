"""Verify the Master Controller startup sequence without a running emulator."""

import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock, call, patch

from rok_automation.game.adb import AdbError
from rok_automation.game.emulators import EmulatorError, EmulatorInstance
from rok_automation.game.emulators.mumu import MuMuFamily, MuMuInitializationError
from rok_automation.game.mumu_windows import close_new_manager_windows
from rok_automation.game.rok_launch import _launch_mumu, prepare_rok_instance, restart_rok
from rok_automation.vision.screen import ScreenDetection, ScreenState


class TestRoKLaunch(unittest.TestCase):
    def setUp(self):
        self.family = Mock(spec=MuMuFamily)
        self.instance = EmulatorInstance(12, "Farm", details={"adb_port": "16768"})
        self.report = Mock()
        self.manager_windows = self.enterContext(
            patch("rok_automation.game.rok_launch.manager_windows", return_value={(100, 200)})
        )
        self.close_manager = self.enterContext(patch("rok_automation.game.rok_launch.close_new_manager_windows"))

    @patch("rok_automation.game.rok_launch.ScreenDetector")
    @patch("rok_automation.game.rok_launch.write_image", return_value=True)
    @patch("rok_automation.game.rok_launch._clear_launch_ad")
    @patch("rok_automation.game.rok_launch.time.sleep")
    @patch("rok_automation.game.rok_launch.find_adb_executable", return_value="adb")
    @patch("rok_automation.game.rok_launch._run_global")
    @patch("rok_automation.game.rok_launch._run")
    def test_boot_then_launches_vietnamese_game_on_selected_device(
        self, run, connect, find_adb, sleep, clear_ad, save, detector,
    ):
        self.family._port_is_open.side_effect = [False, False, False, True, True]
        component = "com.rok.gp.vn/com.lilithgame.roc.MainActivity"
        run.side_effect = [b"0\n", b"1\n", component.encode(), b"Status: ok\n"]
        detector.return_value.detect.side_effect = [
            ScreenDetection(ScreenState.UNKNOWN, 0, "loading"),
            ScreenDetection(ScreenState.CITY, 0.95, "city HUD"),
        ]

        def launch(index):
            self.manager_windows.assert_called_once_with()

        def close(existing):
            self.assertEqual(run.call_args.args[2], ["shell", "getprop", "sys.boot_completed"])
            self.assertEqual(run.call_count, 2)

        self.family.launch_instance.side_effect = launch
        self.close_manager.side_effect = close
        self.assertEqual(prepare_rok_instance(self.family, self.instance, self.report), "127.0.0.1:16768")
        self.family.launch_instance.assert_called_once_with(12)
        self.close_manager.assert_called_once_with({(100, 200)})
        find_adb.assert_called_once_with(self.family)
        self.assertEqual(connect.call_args_list, [call("adb", ["connect", "127.0.0.1:16768"], timeout=5)] * 2)
        self.assertTrue(all(command.args[1] == "127.0.0.1:16768" for command in run.call_args_list))
        self.assertEqual(run.call_args_list[0].args[2], ["shell", "getprop", "sys.boot_completed"])
        self.assertEqual(run.call_args.args[2][-2:], ["-n", component])
        self.assertEqual(sleep.call_args_list, [call(2), call(2), call(1)])
        screenshot = detector.return_value.detect.call_args.args[0]
        pause = screenshot.with_name("pause.flag")
        self.assertEqual(clear_ad.call_args_list, [call("adb", "127.0.0.1:16768", self.report, pause)] * 3)
        self.assertFalse(screenshot.parent.exists())
        self.assertEqual(detector.return_value.detect.call_count, 2)
        self.assertEqual(save.call_count, 2)

    @patch("rok_automation.game.rok_launch.time.monotonic", side_effect=[0, 0, 0, 1, 180])
    @patch("rok_automation.game.rok_launch.time.sleep")
    @patch("rok_automation.game.rok_launch.find_adb_executable", return_value="adb")
    @patch("rok_automation.game.rok_launch._run_global")
    @patch("rok_automation.game.rok_launch._run", return_value=b"1\n")
    @patch("rok_automation.game.rok_launch._start_rok")
    @patch("rok_automation.game.rok_launch._clear_launch_ad")
    @patch("rok_automation.game.rok_launch.write_image", return_value=True)
    @patch("rok_automation.game.rok_launch.ScreenDetector")
    def test_game_readiness_timeout_prevents_handoff(self, detector, save, clear, start, run, connect, adb, sleep, clock):
        self.family._port_is_open.return_value = True
        detector.return_value.detect.return_value = ScreenDetection(ScreenState.UNKNOWN, 0, "loading")

        with self.assertRaisesRegex(EmulatorError, "Timed out waiting for Rise of Kingdoms"):
            prepare_rok_instance(self.family, self.instance, self.report)

        self.manager_windows.assert_not_called()
        self.close_manager.assert_not_called()
        self.assertEqual(detector.return_value.detect.call_count, 1)
        sleep.assert_called_once_with(1)

    @patch("rok_automation.game.rok_launch._clear_launch_ad")
    @patch("rok_automation.game.rok_launch.time.sleep")
    @patch("rok_automation.game.rok_launch.find_adb_executable", return_value="adb")
    @patch("rok_automation.game.rok_launch._run_global")
    @patch("rok_automation.game.rok_launch._run")
    @patch("rok_automation.game.rok_launch._wait_for_rok_view")
    def test_game_launch_recovers_after_adb_error_and_android_timeout(
        self, wait_for_view, run, connect, find_adb, sleep, clear_ad,
    ):
        self.family._port_is_open.return_value = True
        component = b"com.rok.gp.vn/com.harry.engine.MainActivity"
        run.side_effect = [
            b"1\n",
            component, AdbError("adb shell am start failed: exit code 1"),
            component, b"Status: timeout\n",
            component, b"Status: ok\n",
        ]

        self.assertEqual(prepare_rok_instance(self.family, self.instance, self.report), "127.0.0.1:16768")

        launch_calls = [
            command for command in run.call_args_list if command.args[2][:3] == ["shell", "am", "start"]
        ]
        self.assertEqual(len(launch_calls), 3)
        self.assertTrue(all(command.args[1] == "127.0.0.1:16768" for command in launch_calls))
        self.assertEqual(sleep.call_args_list, [call(2), call(4)])
        self.report.assert_any_call("Rise of Kingdoms launch failed. Retrying in 2s…")
        wait_for_view.assert_called_once()

    @patch("rok_automation.game.rok_launch._clear_launch_ad")
    @patch("rok_automation.game.rok_launch.time.sleep")
    @patch("rok_automation.game.rok_launch.find_adb_executable", return_value="adb")
    @patch("rok_automation.game.rok_launch._run_global")
    @patch("rok_automation.game.rok_launch._run")
    def test_running_emulator_is_reused_and_last_game_launch_error_is_reported(
        self, run, connect, find_adb, sleep, clear_ad,
    ):
        self.family._port_is_open.return_value = True
        component = "com.lilithgame.roc.gp/com.lilithgame.roc.MainActivity"
        resolve = [b"No activity found\n", component.encode()]
        failed_attempt = [*resolve, b"Status: timeout\n"]
        run.side_effect = [b"1\n", *(failed_attempt * 3), *resolve, b"Error: Activity not started"]

        with self.assertRaisesRegex(EmulatorError, "Activity not started"):
            prepare_rok_instance(self.family, self.instance, self.report)
        self.family.launch_instance.assert_not_called()
        self.assertEqual(run.call_args.args[2][-1], component)
        self.assertEqual(run.call_count, 13)
        self.assertEqual(sleep.call_args_list, [call(2), call(4), call(8)])

    @patch("rok_automation.game.rok_launch.time.monotonic", side_effect=[0, 180])
    @patch("rok_automation.game.rok_launch.find_adb_executable", return_value="adb")
    @patch("rok_automation.game.rok_launch._run")
    def test_boot_timeout_prevents_game_launch(self, run, find_adb, clock):
        self.family._port_is_open.return_value = False
        with self.assertRaisesRegex(EmulatorError, "Android startup timed out"):
            prepare_rok_instance(self.family, self.instance, self.report)
        run.assert_not_called()
        self.close_manager.assert_called_once_with({(100, 200)})

    def test_close_only_new_manager_windows(self):
        with patch("rok_automation.game.mumu_windows.manager_windows", return_value={(100, 200), (101, 200)}), \
             patch("rok_automation.game.mumu_windows.ctypes.WinDLL", create=True) as dll:
            close_new_manager_windows({(100, 200)})
        dll.return_value.PostMessageW.assert_called_once_with(101, 0x0010, 0, 0)

    def test_restart_force_stops_only_the_active_edition_on_the_bound_device(self):
        package = "com.lilithgame.roc.gp"
        component = f"{package}/.MainActivity"
        game = Mock(adb_path="adb", serial="127.0.0.1:16768")
        with patch("rok_automation.game.rok_launch._run", side_effect=[
            f"topResumedActivity=ActivityRecord{{123 u0 {component} t56}}".encode(),
            component.encode(), b"", b"Status: timeout\n", b"Status: ok\n",
        ]) as run:
            restart_rok(game)

        self.assertTrue(all(command.args[1] == game.serial for command in run.call_args_list))
        self.assertEqual(run.call_args_list[1].args[2][-1], package)
        self.assertEqual(run.call_args_list[2].args[2], ["shell", "am", "force-stop", package])
        self.assertEqual([command.args[2][-1] for command in run.call_args_list[3:]], [component] * 2)
        self.assertEqual(game.wait.call_args_list, [call(0), call(0), call(2)])

    def test_restart_requires_an_unambiguous_edition_from_outside_the_game(self):
        game = Mock(adb_path="adb", serial="127.0.0.1:16768")
        with patch("rok_automation.game.rok_launch._run", side_effect=[
            b"topResumedActivity=ActivityRecord{123 u0 com.android.launcher/.Home t56}",
            b"com.rok.gp.vn/.MainActivity", b"com.lilithgame.roc.gp/.MainActivity",
        ]) as run:
            with self.assertRaisesRegex(EmulatorError, "which Rise of Kingdoms edition"):
                restart_rok(game)
        self.assertEqual(run.call_count, 3)

    def test_mumu_manager_targets_requested_index(self):
        manager_dir = Path("mumu") / "nx_main"
        with patch.object(MuMuFamily, "manager_path", return_value=manager_dir), \
             patch("rok_automation.game.emulators.mumu.run_hidden") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b"", b"")
            MuMuFamily().launch_instance(12)
        run.assert_called_once_with(
            [str(manager_dir / "MuMuManager.exe"), "control", "-v", "12", "launch"],
            cwd=manager_dir, capture_output=True, timeout=30,
        )

    def test_manager_error_without_nonzero_exit_is_reported(self):
        with patch.object(MuMuFamily, "manager_path", return_value=Path("mumu")), \
             patch("rok_automation.game.emulators.mumu.run_hidden") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b'{"errcode": 1, "errmsg": "unavailable"}', b"")
            with self.assertRaisesRegex(EmulatorError, "Could not start MuMu #12: unavailable"):
                MuMuFamily().launch_instance(12)
        run.assert_called_once()

    def test_manager_recognizes_initialization_failure_in_json_and_stderr(self):
        for result in (
            subprocess.CompletedProcess([], 0, b'{"errcode": 1, "errmsg": "nemu-api init failed"}', b""),
            subprocess.CompletedProcess([], 1, b"", b"nemu-api init failed"),
        ):
            with self.subTest(result=result), \
                 patch.object(MuMuFamily, "manager_path", return_value=Path("mumu")), \
                 patch("rok_automation.game.emulators.mumu.run_hidden", return_value=result):
                with self.assertRaisesRegex(MuMuInitializationError, "Could not start MuMu #0: nemu-api init failed"):
                    MuMuFamily().launch_instance(0)

    @patch("rok_automation.game.rok_launch.time.sleep")
    def test_initialization_failure_retries_with_bounded_backoff(self, sleep):
        self.family._port_is_open.return_value = False
        self.family.launch_instance.side_effect = MuMuInitializationError("nemu-api init failed")
        with self.assertRaisesRegex(MuMuInitializationError, "nemu-api init failed"):
            _launch_mumu(self.family, 0, 16384, self.report)
        self.assertEqual(self.family.launch_instance.call_args_list, [call(0)] * 4)
        self.assertEqual(sleep.call_args_list, [call(2), call(4), call(8)])

    @patch("rok_automation.game.rok_launch.time.sleep")
    def test_retry_recovers_and_skips_launch_when_instance_is_already_booting(self, sleep):
        for port_open_after_delay in (False, True):
            with self.subTest(port_open_after_delay=port_open_after_delay):
                sleep.reset_mock()
                self.family.launch_instance.reset_mock()
                self.family._port_is_open.side_effect = [False, False, port_open_after_delay]
                self.family.launch_instance.side_effect = [MuMuInitializationError("nemu-api init failed"), None]
                _launch_mumu(self.family, 0, 16384, self.report)
                expected = [call(0)] if port_open_after_delay else [call(0), call(0)]
                self.assertEqual(self.family.launch_instance.call_args_list, expected)
                sleep.assert_called_once_with(2)

    def test_launch_commands_for_different_instances_do_not_overlap(self):
        first_started, first_may_exit = Event(), Event()
        second_waiting, second_started = Event(), Event()
        self.family._port_is_open.return_value = False

        def launch(index):
            if index == 0:
                first_started.set()
                self.assertTrue(first_may_exit.wait(3))
            else:
                second_started.set()

        self.family.launch_instance.side_effect = launch
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(_launch_mumu, self.family, 0, 16384, self.report)
            try:
                self.assertTrue(first_started.wait(3))
                second = pool.submit(_launch_mumu, self.family, 1, 16416, lambda _: second_waiting.set())
                self.assertTrue(second_waiting.wait(3))
                self.assertFalse(second_started.wait(0.1))
            finally:
                first_may_exit.set()
            first.result(timeout=3)
            second.result(timeout=3)
        self.assertTrue(second_started.is_set())

"""Unit tests for the emulator registry and the native capture.

The emulator is not required: discovery and capture are tested with mocks.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

from rok_automation.game.emulators import (
    EmulatorError,
    EmulatorInstance,
    families,
    get_family,
    load_selection,
    save_selection,
    select_family,
    select_instance,
)
class TestSelectInstance(unittest.TestCase):
    """Verify the emulator instance to drive is picked correctly."""

    def _instances(self) -> list[EmulatorInstance]:
        return [
            EmulatorInstance(0, "A", running=False, pid=-1, width=1920, height=1080),
            EmulatorInstance(1, "B", running=True, pid=23400, width=1920, height=1080),
        ]

    def test_picks_the_running_instance(self) -> None:
        instance = select_instance(self._instances())
        self.assertEqual(instance.index, 1)

    def test_honours_an_explicit_index(self) -> None:
        instances = [
            EmulatorInstance(0, "A", running=True, pid=100, width=1920, height=1080),
            EmulatorInstance(1, "B", running=True, pid=300, width=1920, height=1080),
        ]
        instance = select_instance(instances, index=1)
        self.assertEqual(instance.index, 1)

    def test_rejects_an_index_that_does_not_exist(self) -> None:
        with self.assertRaises(EmulatorError):
            select_instance(self._instances(), index=7)

    def test_rejects_an_explicit_index_that_is_not_running(self) -> None:
        with self.assertRaises(EmulatorError):
            select_instance(self._instances(), index=0)

    def test_reports_when_nothing_is_running(self) -> None:
        with self.assertRaises(EmulatorError):
            select_instance(self._instances()[:1])


class TestEmulatorRegistry(unittest.TestCase):
    """Verify the emulator family registry behaves."""

    def test_the_built_in_families_are_registered(self) -> None:
        keys = {family.key for family in families()}
        self.assertEqual(keys, {"mumu"})

    def test_families_expose_a_label(self) -> None:
        for family in families():
            self.assertTrue(family.label, f"{family.key} has no label")

    def test_get_family_rejects_an_unknown_key(self) -> None:
        with self.assertRaises(EmulatorError):
            get_family("not-an-emulator")

    def test_get_family_returns_the_registered_family(self) -> None:
        self.assertEqual(get_family("mumu").key, "mumu")

    def test_mumu_supports_native_capture(self) -> None:
        self.assertTrue(get_family("mumu").has_native_capture)

    def test_selection_round_trips_through_the_state_file(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "emulator.json"
            save_selection("mumu", index=2, path=path)
            self.assertEqual(load_selection(path), ("mumu", 2))
            self.assertEqual(json.loads(path.read_text())["family"], "mumu")

    def test_a_missing_state_file_selects_nothing(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "emulator.json"
            self.assertEqual(load_selection(path), (None, None))

    def test_select_family_prefers_the_requested_family(self) -> None:
        family, _ = select_family("mumu")
        self.assertEqual(family.key, "mumu")


class TestMuMuAdbCapture(unittest.TestCase):
    def test_discovers_current_mumu_install_and_instance_ports(self) -> None:
        import tempfile

        family = get_family("mumu")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manager = root / "nx_main" / "MuMuManager.exe"
            adb = root / "nx_main" / "adb.exe"
            manager.parent.mkdir(parents=True)
            manager.touch()
            adb.touch()
            for index, port in ((0, 16384), (1, 16416)):
                config = root / "vms" / f"MuMuPlayerGlobal-15.0-{index}" / "configs" / "vm_config.json"
                config.parent.mkdir(parents=True)
                config.write_text(json.dumps({"vm": {"nat": {"port_forward": {"adb": {"host_port": str(port)}}}}}))
                (config.parent / "extra_config.json").write_text(json.dumps({"playerName": f"farm{index + 1}"}))
            with patch.object(type(family), "install_folders", return_value=[root]), \
                 patch.object(type(family), "_port_is_open", side_effect=lambda port: port == 16416):
                self.assertEqual(family.manager_path(), manager.parent)
                self.assertIn(adb, family.adb_executables())
                instances = family.discover()
            self.assertEqual([item.index for item in instances], [0, 1])
            self.assertEqual([item.name for item in instances], ["farm1", "farm2"])
            self.assertEqual([item.running for item in instances], [False, True])
            self.assertEqual(instances[1].details["adb_port"], "16416")

    def test_decodes_adb_screenshot(self) -> None:
        import cv2
        from rok_automation.game.native import AdbFrameSource

        original = np.full((10, 20, 3), 42, dtype=np.uint8)
        ok, encoded = cv2.imencode(".png", original)
        self.assertTrue(ok)
        with patch("rok_automation.game.native._run", return_value=encoded.tobytes()) as run:
            result = AdbFrameSource("adb", "127.0.0.1:16384").capture()
        np.testing.assert_array_equal(result, original)
        self.assertEqual(run.call_args.args[2], ["exec-out", "screencap", "-p"])

    def test_landscape_screenshot_sets_touch_dimensions(self) -> None:
        import tempfile
        from rok_automation.game.native import AdbFrameSource, NativeInterface

        interface = NativeInterface.__new__(NativeInterface)
        interface.source = AdbFrameSource("adb", "127.0.0.1:16384")
        interface._guest_size = (1080, 1920)  # wm size in natural orientation
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(interface.source, "capture", return_value=np.zeros((1080, 1920, 3), dtype=np.uint8)):
            interface.screenshot_path = Path(folder) / "frame.png"
            interface.screenshot()
            self.assertEqual(interface._guest_size, (1920, 1080))
            x, y = interface._to_guest(50, 50)
            self.assertAlmostEqual(x, 75, delta=1)
            self.assertAlmostEqual(y, 75, delta=1)

    def test_startup_samples_set_touch_dimensions_before_first_screenshot(self) -> None:
        from rok_automation.game.interface import TimingConfig
        from rok_automation.game.native import AdbFrameSource, NativeInterface

        interface = NativeInterface.__new__(NativeInterface)
        interface.source = AdbFrameSource("adb", "127.0.0.1:16384")
        interface._guest_size = (720, 1280)
        interface.timing = TimingConfig()
        interface.log = None
        with patch.object(interface.source, "capture", return_value=np.zeros((720, 1280, 3), dtype=np.uint8)), \
             patch.object(interface, "_input") as send, patch.object(interface, "wait"):
            interface._measure_latency()
            interface.tap(110, 60)
        send.assert_called_once_with(["shell", "input", "tap", "110", "60"])

    def test_connects_to_the_selected_mumu_instance(self) -> None:
        from rok_automation.game.native import create_native_interface

        instance = EmulatorInstance(2, "MuMu 2", running=True, details={"adb_port": "16416"})
        family = get_family("mumu")
        with patch("rok_automation.game.native.select_family", return_value=(family, None)), \
             patch.object(type(family), "discover", return_value=[instance]), \
             patch.object(type(family), "open_capture", side_effect=EmulatorError("unavailable")), \
             patch("rok_automation.game.native._run_global") as connect, \
             patch("rok_automation.game.native.time.sleep"), \
             patch("rok_automation.game.native.NativeInterface") as interface:
            create_native_interface(emulator="mumu", index=2, adb_path="adb")
        connect.assert_called_once_with("adb", ["connect", "127.0.0.1:16416"], timeout=25)
        self.assertEqual(interface.call_args.kwargs["serial"], "127.0.0.1:16416")
        self.assertEqual(interface.call_args.kwargs["screenshot_path"].parent.parent.name, "mumu-2")

    def test_connections_get_distinct_screenshot_paths(self) -> None:
        from rok_automation.game.native import create_native_interface

        instances = [EmulatorInstance(i, f"MuMu {i}", running=True,
                                      details={"adb_port": str(16400 + i)}) for i in (1, 2)]
        family = get_family("mumu")
        with patch("rok_automation.game.native.select_family", return_value=(family, None)), \
             patch.object(type(family), "discover", return_value=instances), \
             patch.object(type(family), "open_capture", side_effect=EmulatorError("unavailable")), \
             patch("rok_automation.game.native._run_global"), \
             patch("rok_automation.game.native.time.sleep"), \
             patch("rok_automation.game.native.NativeInterface") as interface:
            for index in (1, 2, 1):
                create_native_interface(emulator="mumu", index=index, adb_path="adb")
        paths = [call.kwargs["screenshot_path"] for call in interface.call_args_list]
        self.assertEqual(len(set(paths)), 3)
        self.assertEqual([path.parent.parent.name for path in paths], ["mumu-1", "mumu-2", "mumu-1"])

    def test_explicit_serial_selects_the_guest_before_opening_capture(self) -> None:
        from rok_automation.game.adb import AdbError
        from rok_automation.game.native import create_native_interface

        first = EmulatorInstance(0, "MuMu 0", running=True, details={"adb_port": "16384"})
        second = EmulatorInstance(1, "MuMu 1", running=True, details={"adb_port": "16416"})
        family = get_family("mumu")
        with patch("rok_automation.game.native.select_family", return_value=(family, 0)), \
             patch.object(type(family), "discover", return_value=[first, second]), \
             patch.object(type(family), "open_capture", side_effect=EmulatorError("unavailable")) as capture, \
             patch("rok_automation.game.native.time.sleep"), \
             patch("rok_automation.game.native.NativeInterface") as interface:
            for index, serial, error in (
                (0, "127.0.0.1:16416", "belongs to MuMu #1"),
                (None, "127.0.0.1:16500", "does not identify"),
            ):
                with self.subTest(index=index, serial=serial), self.assertRaisesRegex(AdbError, error):
                    create_native_interface(index=index, serial=serial, adb_path="adb")
            capture.assert_not_called()
            interface.assert_not_called()

            create_native_interface(serial="127.0.0.1:16416", adb_path="adb")
            self.assertEqual([call.args for call in capture.call_args_list], [(second,)] * 3)
            self.assertIs(interface.call_args.kwargs["instance"], second)
            self.assertEqual(interface.call_args.kwargs["serial"], "127.0.0.1:16416")

    def test_multiple_running_instances_require_selection(self) -> None:
        from rok_automation.game.native import create_native_interface
        from rok_automation.game.adb import AdbError

        instances = [EmulatorInstance(i, f"MuMu {i}", running=True,
                                      details={"adb_port": str(16400 + i)}) for i in (1, 2)]
        family = get_family("mumu")
        with patch("rok_automation.game.native.select_family", return_value=(family, None)), \
             patch.object(type(family), "discover", return_value=instances):
            with self.assertRaisesRegex(AdbError, "Multiple MuMu"):
                create_native_interface(emulator="mumu", adb_path="adb")

    def test_native_capture_is_verified_and_falls_back_on_error(self) -> None:
        from rok_automation.game.native import FallbackFrameSource, _matching_displays

        original = np.full((90, 160, 3), 64, dtype=np.uint8)
        self.assertTrue(_matching_displays(original, original.copy()))
        self.assertFalse(_matching_displays(original, np.zeros_like(original)))
        self.assertFalse(_matching_displays(original, original[:80]))
        primary = MagicMock()
        primary.capture.side_effect = [original, EmulatorError("disconnected")]
        fallback = MagicMock()
        fallback.capture.return_value = np.zeros_like(original)
        source = FallbackFrameSource(primary, fallback)
        np.testing.assert_array_equal(source.capture(), original)
        np.testing.assert_array_equal(source.capture(), np.zeros_like(original))
        np.testing.assert_array_equal(source.capture(), np.zeros_like(original))
        primary.close.assert_called_once()
        self.assertEqual(fallback.capture.call_count, 2)

    def test_factory_rejects_a_different_native_display(self) -> None:
        from rok_automation.game.native import (
            AdbFrameSource,
            FallbackFrameSource,
            create_native_interface,
        )

        instance = EmulatorInstance(0, "MuMu", running=True, details={"adb_port": "16384"})
        family = get_family("mumu")
        primary = MagicMock()
        primary.capture.return_value = np.zeros((90, 160, 3), dtype=np.uint8)
        with patch("rok_automation.game.native.select_family", return_value=(family, None)), \
             patch.object(type(family), "discover", return_value=[instance]), \
             patch.object(type(family), "open_capture", return_value=primary), \
             patch("rok_automation.game.native._run_global"), \
             patch("rok_automation.game.native.time.sleep"), \
             patch.object(AdbFrameSource, "capture", return_value=np.full((90, 160, 3), 100, dtype=np.uint8)), \
             patch("rok_automation.game.native.NativeInterface") as interface:
            create_native_interface(emulator="mumu", adb_path="adb")
        source = interface.call_args.kwargs["source"]
        self.assertIsInstance(source, FallbackFrameSource)
        self.assertIsNone(source.primary)
        self.assertIsInstance(source.fallback, AdbFrameSource)
        self.assertEqual(primary.close.call_count, 3)

    def test_factory_retries_a_transient_native_display_mismatch(self) -> None:
        from rok_automation.game.native import (
            AdbFrameSource,
            FallbackFrameSource,
            create_native_interface,
        )

        instance = EmulatorInstance(0, "MuMu", running=True, details={"adb_port": "16384"})
        family = get_family("mumu")
        good_frame = np.full((90, 160, 3), 100, dtype=np.uint8)
        primary = MagicMock()
        primary.capture.side_effect = [
            np.zeros((90, 160, 3), dtype=np.uint8),
            good_frame,
        ]
        with patch("rok_automation.game.native.select_family", return_value=(family, None)), \
             patch.object(type(family), "discover", return_value=[instance]), \
             patch.object(type(family), "open_capture", return_value=primary) as open_capture, \
             patch("rok_automation.game.native._run_global"), \
             patch("rok_automation.game.native.time.sleep") as sleep, \
             patch.object(AdbFrameSource, "capture", return_value=good_frame), \
             patch("rok_automation.game.native.NativeInterface") as interface:
            create_native_interface(emulator="mumu", adb_path="adb")
        source = interface.call_args.kwargs["source"]
        self.assertIsInstance(source, FallbackFrameSource)
        self.assertIs(source.primary, primary)
        self.assertEqual(open_capture.call_count, 2)
        sleep.assert_called_once_with(0.25)

    def test_factory_keeps_native_when_only_adb_verification_fails(self) -> None:
        from rok_automation.game.adb import AdbError
        from rok_automation.game.native import FallbackFrameSource, open_native_interface

        instance = EmulatorInstance(0, "MuMu", running=True)
        family = get_family("mumu")
        primary = MagicMock()
        primary.capture.return_value = np.full((90, 160, 3), 64, dtype=np.uint8)
        log = MagicMock()
        with patch.object(type(family), "open_capture", return_value=primary) as open_capture, \
             patch("rok_automation.game.native.time.sleep"), \
             patch("rok_automation.game.native.AdbFrameSource.capture",
                   side_effect=AdbError("adb busy")), \
             patch("rok_automation.game.native.NativeInterface") as interface:
            open_native_interface(family, instance, "127.0.0.1:16384", adb_path="adb", log=log)

        source = interface.call_args.kwargs["source"]
        self.assertIsInstance(source, FallbackFrameSource)
        self.assertIs(source.primary, primary)
        self.assertEqual(open_capture.call_count, 4)
        self.assertEqual(primary.close.call_count, 3)
        log.assert_any_call(
            "Could not verify MuMu native capture against ADB (adb busy); using native capture"
        )
        self.assertFalse(any(
            "MuMu native capture unavailable" in call.args[0]
            for call in log.call_args_list
        ))

    def test_fallback_source_recovers_native_after_transient_failure(self) -> None:
        from rok_automation.game.native import FallbackFrameSource

        native_frame = np.full((90, 160, 3), 80, dtype=np.uint8)
        adb_frame = np.full((90, 160, 3), 20, dtype=np.uint8)
        failed = MagicMock()
        failed.capture.side_effect = EmulatorError("busy")
        recovered = MagicMock()
        recovered.capture.return_value = native_frame
        fallback = MagicMock()
        fallback.capture.return_value = adb_frame
        log = MagicMock()
        source = FallbackFrameSource(
            failed, fallback, log,
            reopen=lambda: recovered,
            verify=lambda candidate: True,
            recovery_interval=0.0,
        )
        np.testing.assert_array_equal(source.capture(), adb_frame)
        failed.close.assert_called_once_with()
        self.assertIsNone(source.primary)
        source._next_recovery = 0.0
        np.testing.assert_array_equal(source.capture(), native_frame)
        self.assertIs(source.primary, recovered)
        self.assertEqual(fallback.capture.call_count, 1)
        log.assert_any_call("Recovered MuMu native renderer capture")

    def test_fallback_source_keeps_adb_when_recovered_display_does_not_match(self) -> None:
        from rok_automation.game.native import FallbackFrameSource

        adb_frame = np.full((90, 160, 3), 20, dtype=np.uint8)
        recovered = MagicMock()
        recovered.capture.return_value = np.zeros((90, 160, 3), dtype=np.uint8)
        fallback = MagicMock()
        fallback.capture.return_value = adb_frame
        log = MagicMock()
        source = FallbackFrameSource(
            None, fallback, log,
            reopen=lambda: recovered,
            verify=lambda candidate: False,
            recovery_interval=0.0,
        )
        source._next_recovery = 0.0
        np.testing.assert_array_equal(source.capture(), adb_frame)
        self.assertIsNone(source.primary)
        recovered.close.assert_called_once_with()
        log.assert_any_call(
            "Recovered native capture did not match ADB; continuing with ADB screenshots"
        )

    def test_factory_uses_adb_even_if_rejected_renderer_fails_to_close(self) -> None:
        from rok_automation.game.native import AdbFrameSource, FallbackFrameSource, open_native_interface

        instance = EmulatorInstance(0, "MuMu", running=True)
        family = get_family("mumu")
        primary = MagicMock()
        primary.capture.side_effect = EmulatorError("invalid renderer")
        primary.close.side_effect = OSError("renderer release failed")
        log = MagicMock()
        with patch.object(type(family), "open_capture", return_value=primary), \
             patch("rok_automation.game.native.time.sleep"), \
             patch("rok_automation.game.native.NativeInterface") as interface:
            open_native_interface(family, instance, "127.0.0.1:16384", adb_path="adb", log=log)

        self.assertEqual(primary.close.call_count, 3)
        log.assert_any_call("Could not close failed native capture: renderer release failed")
        source = interface.call_args.kwargs["source"]
        self.assertIsInstance(source, FallbackFrameSource)
        self.assertIsNone(source.primary)
        self.assertIsInstance(source.fallback, AdbFrameSource)

    def test_unsupported_saved_selection_falls_back_to_mumu(self) -> None:
        with patch("rok_automation.game.emulators.load_selection", return_value=("obsolete", 2)), \
             patch("rok_automation.game.emulators.selection_from_environment", return_value=(None, None)):
            self.assertEqual(select_family(), (get_family("mumu"), None))

    def test_default_is_mumu_without_a_saved_selection(self) -> None:
        with patch("rok_automation.game.emulators.load_selection", return_value=(None, None)), \
             patch("rok_automation.game.emulators.selection_from_environment", return_value=(None, None)):
            self.assertEqual(select_family()[0].key, "mumu")


if __name__ == "__main__":
    unittest.main()
